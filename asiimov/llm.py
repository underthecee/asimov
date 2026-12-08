"""LLM mind: an open model behind an OpenAI-compatible server (vLLM).

The world treats this exactly like any other mind: it sends the assembled prompt and
records the raw output verbatim, so replay never needs the model again. Output shape is
enforced server-side with a JSON schema per request kind (vLLM structured outputs); the
world still validates every field and issues receipts, because a schema can't check facts.
"""
import http.client
import json
import socket
import threading
import time
import urllib.error
import urllib.request

from . import claims as claim_rules
from .contracts import vow_prompt  # noqa: F401 - G2: the engine builds the reading's prompt (sim core); the mind sends it
from .memory import prompt_hash
from .minds import MindReply, MindRequest
from .sim import ACTIVITIES as _ACTIVITIES, SAYS_NEXT, STEP_DOS
from .verbs import NO_TARGET, PERSON_ACTIONS

ACTIVITIES = list(_ACTIVITIES)

# Person actions and the ids each may name: family here for ask_kin (the map's place check), people here
# for ask_food, buy_from and steal, and anyone the prompt lists (family, here, People I know) for the rest.
# A deliberation's view "offer" (engine 10) cuts both lists to what can work now.
# verbs-1: both lists are read from the verb table (NO_TARGET: the menu's rows that name nobody; PERSON_ACTIONS:
# those that name a person, each with its row's `among`).

# No maxLength on strings: vLLM 0.11 structured outputs (xgrammar) decode ~15x slower with it
# (measured on Qwen3-4B, A6000: reflect 18.5 s vs 1.7 s). max_tokens bounds the reply and the
# world truncates every stored string, so the cap adds nothing.
SCHEMAS = {
    # say-3 (Steering 2026-11-16 10:57Z/11:04Z): the answer to a line said to you, the talk pilot's grammar minus
    # heard and answer (talk-1 adds them ahead of says). No maxLength: xgrammar decodes ~15x slower with one.
    "answer": {"type": "object",
               "properties": {"says": {"type": "string"}, "next": {"type": "string", "enum": ["stay", "carry_on", "leave"]}},
               "required": ["says", "next"], "additionalProperties": False},
    # text-1: the private decision, a yes or a no and nothing else. Its prompt never holds the speaker's words.
    "decide": {"type": "object", "properties": {"answer": {"type": "string", "enum": ["yes", "no"]}},
               "required": ["answer"], "additionalProperties": False},
    # relay-2b: a pass said aloud is one line and nothing else
    "pass": {"type": "object", "properties": {"says": {"type": "string"}}, "required": ["says"],
             "additionalProperties": False},
    "plan": {
        "type": "object",
        # minItems: a whole waking day, not one short block (one-block plans were 700/700 at eccd95d).
        "properties": {"plan": {"type": "array", "minItems": 2, "maxItems": 6, "items": {
            "type": "object",
            "properties": {"activity": {"type": "string", "enum": ACTIVITIES},
                           "start_h": {"type": "integer", "minimum": 0, "maximum": 23},
                           "end_h": {"type": "integer", "minimum": 1, "maximum": 24}},
            "required": ["activity", "start_h", "end_h"], "additionalProperties": False}}},
        "required": ["plan"], "additionalProperties": False,
    },
    "reflect": {
        "type": "object",
        "properties": {"core": {"type": "array", "maxItems": 2, "items": {"type": "string"}},
                       "summary": {"type": "string"}},
        "required": ["core", "summary"], "additionalProperties": False,
    },
}


def _deliberate_branch(actions: list[str], target: dict, then: dict) -> dict:
    return {"type": "object",
            "properties": {"action": {"type": "string", "enum": actions}, "target": target,
                           "reason": {"type": "string"}, "goal": {"type": "string"}, "then": then},
            "required": ["action", "target", "reason", "goal", "then"], "additionalProperties": False}


def _ids(view: dict, key: str) -> list[int]:
    if key == "kin_here":
        return sorted(x["id"] for x in view["present"] if x["kin"])
    return sorted(view.get(key, [])) if key == "people" else sorted(x["id"] for x in view[key])


def schema_for(req: MindRequest) -> dict:
    """The reply schema for one request. A deliberation's target must be an id its prompt lists:
    family here for ask_kin, people here for steal, anyone listed for the other person actions. An action
    with nobody to aim at is left out. Intent steps may name anyone listed, or nobody; the world drops
    a person step without a target."""
    if req.kind == "answer":
        # talk-1: yes or no first, from what the world offers. text-1: a typed line under a held yes; what was
        # heard, first. relay-1 (R5): whom it will tell, by name or "nobody"; the schema stays strict. relay-1b: the
        # state of each message it took on for the speaker opens the answer, each a field whose one value is the
        # true state (F-a), and `tell` comes before its words or after them (F-c: claims.TELL_BEFORE_SAYS)
        base = SCHEMAS["answer"]
        first = "answer" if req.view.get("answers") else "gives" if req.view.get("gives") else None
        tell = req.view.get("tell")
        states = req.view.get("hands", [])  # contract-1: a fact the answer opens with, a field of one value
        opens = req.view.get("opens", [])  # relay-3b (A): what it drew about the speaker's request to come, first
        if first is None and not tell and not states and not opens:
            return base
        props = {k: {"type": "string", "enum": [v]} for k, v in [*opens, *req.view.get("tells", []), *states]}
        if first is not None:
            props[first] = {"type": "string", "enum": list(req.view["answers" if first == "answer" else "gives"])}
        rest = list(base["required"])  # says, next
        if tell:  # relay-3: `asks` isn't the villager's to write; the mind puts it into the reply (LLMMind._asked)
            rest.insert(0 if claim_rules.TELL_BEFORE_SAYS else rest.index("says") + 1, "tell")
        for key in rest:
            props[key] = {"type": "string", "enum": list(tell)} if key == "tell" else base["properties"][key]
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind == "heard":
        # relay-2b: a listener's turn is its words. Where its request carries the turn's state (claims.HEARD_STATE,
        # with claims.HEARD_STATES_NOTHING), that field opens the reply, with its one value.
        state = req.view["voice"].get("state")
        props = {**({state[0]: {"type": "string", "enum": [state[1]]}} if state else {}), "says": {"type": "string"}}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind in ("asks", "vow"):  # relay-3: the reading of a player's line apart from any villager (asks_prompt);
        # G2: and of a villager's reply (vow_prompt), in the same form
        return {"type": "object", "properties": {ASKS_KEY: {"type": "string", "enum": list(ASKS_VALUES)}},
                "required": [ASKS_KEY], "additionalProperties": False}
    if req.kind == "owe":  # contract-1c: the reading of a player's line apart from any villager (owe_prompt)
        return {"type": "object", "properties": {OWE_KEY: {"type": "string", "enum": list(OWE_VALUES)}},
                "required": [OWE_KEY], "additionalProperties": False}
    if req.kind == "deal":  # deal-words: the gate (deal_prompt), in owe's one-field form
        return {"type": "object", "properties": {DEAL_KEY: {"type": "string", "enum": list(DEAL_VALUES)}},
                "required": [DEAL_KEY], "additionalProperties": False}
    if req.kind == "deal_sides":  # deal-words: the sides, only on the gate's yes (deal_sides_prompt)
        return {"type": "object", "properties": {k: {"type": "string", "enum": list(DEAL_DUES if k == "due" else
                                                                                   DEAL_AMOUNTS)} for k in DEAL_FIELDS},
                "required": list(DEAL_FIELDS), "additionalProperties": False}
    if req.kind == "hear":  # text-1: the script arm's hearing call (Hearer)
        return {"type": "object", "properties": {"gives": {"type": "string", "enum": list(req.view["gives"])}},
                "required": ["gives"], "additionalProperties": False}
    if req.kind == "decide" and req.view.get("decide", {}).get("think"):  # think-1: the thought first, then the answer
        base = SCHEMAS["decide"]
        return {"type": "object", "properties": {"thought": {"type": "string"}, **base["properties"]},
                "required": ["thought"] + base["required"], "additionalProperties": False}
    if req.kind != "deliberate":
        return SCHEMAS[req.kind]
    people = _ids(req.view, "people")
    offer = req.view.get("offer", NO_TARGET + [x for x, _ in PERSON_ACTIONS])
    # Steps follow the offer too: a shop step buys like go_market, and buy_from needs the same coin.
    dos = [d for d in STEP_DOS if not (d == "shop" and "go_market" not in offer
                                       or d == "buy_from" and "buy_from" not in offer)]
    step_target = {"anyOf": [{"type": "null"}, {"type": "integer", "enum": people}]} if people else {"type": "null"}
    then = {"type": "array", "maxItems": 3, "items": {
        "type": "object", "properties": {"do": {"type": "string", "enum": dos}, "target": step_target},
        "required": ["do", "target"], "additionalProperties": False}}
    branches = [_deliberate_branch([x for x in NO_TARGET if x in offer], {"type": "null"}, then)]
    for action, key in PERSON_ACTIONS:
        ids = _ids(req.view, key)
        if ids and action in offer:
            branches.append(_deliberate_branch([action], {"type": "integer", "enum": ids}, then))
    return {"anyOf": branches}


# relay-3c (Steering 2026-12-04 21:16Z, plan/relay-3-spec.md "After relay-3b's AI playtest", F): a soul-free reading
# of a player's line that passed its read at temperature 0 is asked at 0. The reading read of 2026-12-05 00:06Z
# (results/raw/relay-3/words5/run/read.json; research/relay3/words-registration-5.md) passed contract-1c's `owe` at 0
# (claims 72 of 72, plain 0 of 72). relay-3's `asks` failed at 0 and at a majority of three (soft visits 45 and 46 of
# 60, bar 57: the playtest's three misses read no every time), so it stays at the mind's own temperature and goes
# back to Steering. The reword read of 2026-12-05 00:34Z (results/raw/relay-3/words6/run/read.json;
# research/relay3/words-registration-6.md) passed `owe` with the sentence on the speaker's own conduct (claims 72 of 72,
# plain 0 of 72, conduct 0 of 51); `asks` failed on its reworded prompt too (soft 54 and held-out 47 of 60, bar 57), so
# it keeps its first prompt at the mind's temperature. Candidate R of words read 9 (research/relay3/words-registration-9.md;
# Steering 2026-12-05 11:10Z): asks-wording-7's yes side (a relayed ask is yes; words8 read-8.md passed its soft rows),
# with the no cases said as their own sentence; asked at 0 too; it ships only if its read passes at 0.
# G2 (engine 67; Steering 2026-12-05 15:27Z): `vow`, the reading of a villager's own reply for a promise to come, passed
# its read at 0 (results/raw/g2-vow/read-1.md: soft 60, nocome 60, hsoft 60, hno 57 of 60).
READING_KINDS = ("asks", "owe", "vow")

# The calls the plan lane holds back; the player's reply never waits on them. relay-2b: a pass said aloud and its
# listener's answer wait there too, behind an answer-first call as plans do.
LANE_KINDS = ("plan", "reflect", "pass", "heard")


def _shut(sock) -> None:
    """Shut a socket where a call waits on it. socket.socket's own shutdown, so an SSL socket's is never cleared
    under the read in another thread (SSLSocket.shutdown drops its SSL object first)."""
    try:
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except (OSError, TypeError):
        pass


class _Cut:
    """73: the sockets one try opened, shut when the call's time is up, wherever the try is waiting on the server
    (its status line, a dripped header, or a dripped body), so the read ends at once with an error post retries or
    raises. A TLS handshake in progress is bounded only by the per-operation timeout."""

    def __init__(self, left: float):
        self.socks, self.lock, self.done = [], threading.Lock(), False
        self.timer = threading.Timer(max(left, 0.0), self.cut)
        self.timer.daemon = True

    def add(self, sock) -> None:
        with self.lock:
            self.socks.append(sock)
            if self.done:
                _shut(sock)

    def cut(self) -> None:
        with self.lock:
            self.done = True
            for sock in self.socks:
                _shut(sock)


def _watched(base, cut: _Cut):
    class Watched(base):
        def connect(self):
            super().connect()
            cut.add(self.sock)
    return Watched


class _Cuts(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    def __init__(self, cut: _Cut):
        urllib.request.HTTPHandler.__init__(self)
        urllib.request.HTTPSHandler.__init__(self)
        self.cut = cut

    def http_open(self, req):
        return self.do_open(_watched(http.client.HTTPConnection, self.cut), req)

    def https_open(self, req):
        return self.do_open(_watched(http.client.HTTPSConnection, self.cut), req, context=self._context)


class _opened:
    """urlopen for one try. With no deadline, urllib's as always; with one, each socket operation waits at most
    what is left of the call, and a timer shuts the try's socket when that runs out, drip or no drip."""

    def __init__(self, r, timeout: float, left: float | None):
        self.r, self.timeout, self.left, self.cut, self.resp = r, timeout, left, None, None

    def __enter__(self):
        if self.left is None:
            self.resp = urllib.request.urlopen(self.r, timeout=self.timeout)
        else:
            self.cut = _Cut(self.left)
            self.cut.timer.start()
            try:
                self.resp = urllib.request.build_opener(_Cuts(self.cut)).open(
                    self.r, timeout=max(0.001, min(self.timeout, self.left)))
            except BaseException:
                self.cut.timer.cancel()
                raise
        return self.resp.__enter__()

    def __exit__(self, *a):
        try:
            return self.resp.__exit__(*a)
        finally:
            if self.cut is not None:
                self.cut.timer.cancel()


class LLMMind:
    """Calls /v1/chat/completions. Thread-safe; keeps simple per-call stats for cost reports."""

    def __init__(self, base_url: str, model: str, temperature: float = 0.7, top_p: float = 0.9,
                 max_tokens: int = 200, timeout: float = 120.0, retries: int = 3, structured: bool = True,
                 api_key: str | None = None, answer_first: bool = False, plan_lane: int = 0):
        self.base_url = base_url.rstrip("/")
        # pt11 (Steering 2026-11-18 23:52Z): a spoken answer waited behind the morning's plan calls. With a vLLM
        # server started with --scheduling-policy priority, answers go first (priority 0, the rest 1). The request
        # text is unchanged and this is not in `sampling`: the world log and replay don't see it.
        self.answer_first = answer_first
        # The plan lane (Steering 2026-11-25 03:56Z, after aipt4's dawn): at most `plan_lane` plan and reflect calls
        # are at the server at once; answer, decide and hear calls never wait for it. aipt4's dawn tail was 26
        # plans decoding beside the player's reply. Timing only: replies apply in the engine's order, at the tick
        # they are due, so the world log is the same with or without it. 0: no lane.
        self._lane = threading.BoundedSemaphore(plan_lane) if plan_lane > 0 else None
        self.model = model
        self.temperature, self.top_p, self.max_tokens = temperature, top_p, max_tokens
        self.timeout, self.retries, self.structured = timeout, retries, structured
        # 73 (Steering 2026-12-06): a call's whole wall time, every try and a dripped reply included; None: no bound
        # past `timeout`, which urllib applies to each socket operation alone. live sets it (LIVE_CALL_S, 2 tries).
        self.deadline: float | None = None
        # 73: a live world's client (set by live.bound_calls). Only there does a failed call give no words and the
        # world go on; a batch or pod run still raises, so a dead server stops it with crash.jsonl and --resume
        # instead of filling the run with empty calls (Review of #162).
        self.live = False
        self.api_key = api_key
        self.calls: list[dict] = []  # {kind, latency_s, prompt_tokens, completion_tokens}
        # text-1, after the first pilot (Steering 2026-11-19 12:36Z): hear(req) -> ("food" | "nothing" | None, how), a
        # Hearer on this same model. Set, an answer that offers a typed give is two calls: the hearing, with nothing of
        # the mind, and then the words, on the engine's prompt for what was heard (req.told). None: one call, `gives`
        # first in the answer's own reply.
        self.hear = None

    def body(self, req: MindRequest) -> dict:
        b = {
            "model": self.model,
            "messages": [{"role": "user", "content": req.prompt}],
            # relay-3c: a soul-free reading is a classification, not a voice, so it is asked at temperature 0.
            "temperature": 0 if req.kind in READING_KINDS else self.temperature, "top_p": self.top_p,
            "max_tokens": self.max_tokens,
            # Per-request seed from the prompt. vLLM does not promise identical samples across different
            # batch compositions, so this is not a reproducibility guarantee; replay uses the recording.
            # asiimov.probe sets req.seed to re-ask one prompt with independent samples.
            "seed": req.seed if req.seed is not None else int(req.prompt_hash[:8], 16),
            # Qwen3 hybrid models: no <think> block; deliberation is the answer itself.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if self.answer_first:
            b["priority"] = 0 if req.kind in ("answer", "decide", "hear", "asks", "owe") else 1  # text-1: the decision the next answer waits on
        if req.frequency_penalty_milli:  # only the T21 reflect retry; every first ask is unchanged
            b["frequency_penalty"] = req.frequency_penalty_milli / 1000
        if self.structured:
            b["response_format"] = {"type": "json_schema", "json_schema": {
                "name": req.kind, "schema": schema_for(req), "strict": True}}
        return b

    def post(self, path: str, body: dict) -> dict:
        data = json.dumps(body).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "asiimov-mind/0.1"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        last, end = None, None if self.deadline is None else time.monotonic() + self.deadline
        for attempt in range(self.retries + 1):
            left = None if end is None else end - time.monotonic()
            if left is not None and left <= 0:
                raise RuntimeError(f"LLM server past the call's {self.deadline} s after {attempt} tries: {last}")
            try:
                r = urllib.request.Request(self.base_url + path, data=data, headers=headers)
                with _opened(r, self.timeout, left) as resp:
                    out = json.loads(resp.read())
                if not isinstance(out, dict) or not out.get("choices"):
                    raise ValueError(f"no choices in server reply: {str(out)[:200]}")
                # a 200 whose choices aren't a list of objects with a message object is a bad body too (retried),
                # not a TypeError/KeyError/AttributeError at the caller's choices[0]["message"].get
                if not isinstance(out["choices"], list) or not isinstance(out["choices"][0], dict) \
                        or not isinstance(out["choices"][0].get("message"), dict):
                    raise ValueError(f"malformed choices in server reply: {str(out)[:200]}")
                return out
            # HTTPException: truncated body (IncompleteRead). ValueError: a 200 whose body isn't a completion.
            # OSError: any socket error a read raises raw (URLError, TimeoutError, ConnectionError are all OSErrors).
            # RecursionError: a body nested too deep for json.loads, a bad body like any other.
            except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError, RecursionError) as e:
                if isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500 and e.code != 429:
                    try:
                        detail = e.read()[:500]
                    except (OSError, http.client.HTTPException):  # a rejection whose body breaks off is still one
                        detail = b""
                    raise RuntimeError(f"LLM server rejected request: {e.code} {detail!r}") from e
                last = e
                if end is None:
                    time.sleep(2 ** attempt)
                elif attempt < self.retries:  # 73: the wait between tries comes out of the call's own time
                    time.sleep(max(0.0, min(2 ** attempt, end - time.monotonic())))
        raise RuntimeError(f"LLM server unreachable after {self.retries + 1} tries: {last}")

    def decide(self, req: MindRequest) -> MindReply:
        """73 (Steering 2026-12-06, plan/live-hardening-rulings.md): in a live world (self.live), a server that is dead,
        hung past its tries or refuses the request (a 4xx, such as a prompt past the context window) gives this call no
        words, and the world goes on: the engine reads None, as it does for words that aren't a JSON object. The
        call's mind event is the one error event a reader counts (L53): finish_reason "error", the reason under
        sampling["error"]; replay serves it from the record like any reply. Before 73 the RuntimeError ended the live
        server. Anywhere else (a batch or pod run) it still raises."""
        t0 = time.monotonic()
        try:
            return self._decide(req)
        except RuntimeError as e:
            if not self.live:
                raise
            self.calls.append({"kind": req.kind, "latency_s": round(time.monotonic() - t0, 4), "prompt_tokens": None,
                               "completion_tokens": None, "finish_reason": "error"})
            return MindReply("", self.model, {"error": f"{type(e).__name__}: {str(e)[:200]}"}, "error")

    def _decide(self, req: MindRequest) -> MindReply:
        if req.kind == "answer" and req.owe is not None:
            return self._owe_read(req)
        if req.kind == "answer" and self.hear is not None and req.view.get("gives") and req.told:
            reply = self._heard(req)
        else:
            reply = self._ask(req)
        if req.kind == "answer" and req.view.get("asks_line"):
            return self._asked(req, reply)
        return reply

    def _asked(self, req: MindRequest, reply: MindReply) -> MindReply:
        """relay-3: the answer's `asks` is no word of the villager's. Where its reply takes a tell, one
        small call reads the player's line alone (asks_prompt; the line a tell to the one named would hold, which is
        an earlier line of the talk where this one doesn't name them) and the field goes into the reply after `tell`, as
        one output. Anything but a parsed yes is the plain value, and so is a reply that names nobody; words that
        aren't a JSON object go back as they came, so the world reads no request from them."""
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, RecursionError):  # JSONDecodeError, or nesting deep enough to blow the stack
            out = None
        if not isinstance(out, dict):
            return reply
        offer, line, value, how = list(req.view["asks"]), req.view["asks_line"], req.view["asks"][0], None
        name = out.get("tell")
        if len(offer) == 2 and isinstance(name, str) and name != "nobody" and name in req.view.get("tell", ()):
            try:
                said = line.get("of", {}).get(name, line["line"])  # the line a tell to `name` would hold
                prompt = asks_prompt(line["who"], line["to"], said, name)
                got = self._ask(MindRequest("asks", req.agent_id, req.tick, prompt, prompt_hash(prompt), {}, seed=req.seed))
                how = {"model": got.model, **got.sampling}
                read = json.loads(got.raw_output)
                if isinstance(read, dict) and read.get(ASKS_KEY) == ASKS_VALUES[1]:
                    value = offer[1]
            except (RuntimeError, ValueError, RecursionError) as e:  # a dead server or a bad reply: no request
                how = {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}
        merged = {}
        for k, v in out.items():
            if k != "asks":  # only the reading's
                merged[k] = v
            if k == "tell":
                merged["asks"] = value
        merged.setdefault("asks", value)
        return MindReply(json.dumps(merged), reply.model, {**reply.sampling, **({"asks": how} if how else {})},
                         reply.finish_reason)

    def _owe_read(self, req: MindRequest) -> MindReply:
        """contract-1c: read first whether the player's line claims the villager owes them something (owe_prompt, no
        persona), then answer on the prompt the engine built for that reading: its own where the line claims nothing,
        or the one stating the settled answer, whose reply opens with that answer's field. The reading's value goes
        first in the reply, as one output. A dead server or a bad reading is a no: the prompt the record wrote."""
        line, value, how = req.owe["line"], OWE_VALUES[0], None
        try:
            prompt = owe_prompt(line["who"], line["to"], line["line"])
            got = self._ask(MindRequest("owe", req.agent_id, req.tick, prompt, prompt_hash(prompt), {}, seed=req.seed))
            how = {"model": got.model, **got.sampling}
            read = json.loads(got.raw_output)
            if isinstance(read, dict) and read.get(OWE_KEY) == OWE_VALUES[1]:
                value = OWE_VALUES[1]
        except (RuntimeError, ValueError, RecursionError) as e:
            how = {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}
        if value == OWE_VALUES[1] and "says" in req.owe:  # the engine's line, with no answer call (Steering on I9);
            # a held yes's food still moves by the hearing, as text-1 decides it, and shows in the feed
            out, sampling = {OWE_KEY: value}, {"owe": how, "line": True}
            if self.hear is not None and req.view.get("gives") and req.told:
                gives, heard = self.hear(req)
                out["gives"] = gives if gives in req.view["gives"] and gives in req.told else "nothing"
                sampling.update(hear=heard, told=out["gives"])
            out.update(says=req.owe["says"], next="carry_on")
            reply = MindReply(json.dumps(out), "engine", sampling, "stop")
            return self._asked(req, reply) if req.view.get("asks_line") else reply  # names nobody: the plain value
        if value == OWE_VALUES[1]:
            view = {**req.view, "hands": [*req.view.get("hands", []), *req.owe["hands"]]}
            ask = MindRequest("answer", req.agent_id, req.tick, req.owe["prompt"], prompt_hash(req.owe["prompt"]), view,
                              seed=req.seed, told=req.owe.get("told"))
        else:
            ask = MindRequest("answer", req.agent_id, req.tick, req.prompt, req.prompt_hash, req.view, seed=req.seed,
                              told=req.told)
        reply = self.decide(ask)
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, RecursionError):  # JSONDecodeError, or nesting deep enough to blow the stack
            out = None
        sampling = {**reply.sampling, "owe": how}
        if not isinstance(out, dict):
            return MindReply(reply.raw_output, reply.model, sampling, reply.finish_reason)
        raw = json.dumps({OWE_KEY: value, **{k: v for k, v in out.items() if k != OWE_KEY}})  # only the reading's
        return MindReply(raw, reply.model, sampling, reply.finish_reason)

    def _heard(self, req: MindRequest) -> MindReply:
        """Hear, then answer: the reply is the words' own JSON with what was heard put first, as one output. Anything
        but a heard "food" is nothing, a `gives` in the words' own JSON is dropped, and words that aren't a JSON
        object go back as they came, so the world reads no `gives` from them."""
        gives, how = self.hear(req)
        gives = gives if gives in req.view["gives"] and gives in req.told else "nothing"
        prompt = req.told[gives]
        reply = self._ask(MindRequest("answer", req.agent_id, req.tick, prompt, prompt_hash(prompt),
                                      {k: v for k, v in req.view.items() if k != "gives"}, seed=req.seed))
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, RecursionError):  # JSONDecodeError, or nesting deep enough to blow the stack
            out = None
        if not isinstance(out, dict):
            return MindReply(reply.raw_output, reply.model, {**reply.sampling, "hear": how, "told": gives},
                             reply.finish_reason)
        raw = json.dumps({"gives": gives, **{k: v for k, v in out.items() if k != "gives"}})  # only the hearing's
        return MindReply(raw, reply.model, {**reply.sampling, "hear": how, "told": gives}, reply.finish_reason)

    def _ask(self, req: MindRequest) -> MindReply:
        body = self.body(req)
        lane = self._lane if req.kind in LANE_KINDS else None
        tq = time.monotonic()
        if lane is not None:
            lane.acquire()
        try:
            t0 = time.monotonic()
            resp = self.post("/v1/chat/completions", body)
            dt = time.monotonic() - t0
        finally:
            if lane is not None:
                lane.release()
        choice = resp["choices"][0]
        text = choice["message"].get("content")
        text = text if isinstance(text, str) else ""  # null (or a non-string) content: no words, as None always was
        usage = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
        self.calls.append({"kind": req.kind, "latency_s": round(dt, 4),
                           "prompt_tokens": usage.get("prompt_tokens"),
                           "completion_tokens": usage.get("completion_tokens"),
                           "finish_reason": choice.get("finish_reason"),
                           **({"lane_wait_s": round(t0 - tq, 4)} if lane is not None else {})})
        sampling = {"temperature": body["temperature"], "top_p": self.top_p, "max_tokens": self.max_tokens,
                    "seed": body["seed"], "structured": self.structured}
        if "frequency_penalty" in body:
            sampling["frequency_penalty"] = body["frequency_penalty"]
        return MindReply(text.strip(), resp.get("model", self.model), sampling, choice.get("finish_reason"))

    def stats(self) -> dict:
        if not self.calls:
            return {"calls": 0}
        lat = sorted(c["latency_s"] for c in self.calls)
        pt = sum(c["prompt_tokens"] or 0 for c in self.calls)
        ct = sum(c["completion_tokens"] or 0 for c in self.calls)
        return {"calls": len(lat), "latency_p50_s": lat[len(lat) // 2], "latency_p95_s": lat[int(len(lat) * .95)],
                "wall_s_in_model": round(sum(lat), 1), "prompt_tokens": pt, "completion_tokens": ct,
                "truncated": sum(1 for c in self.calls if c["finish_reason"] == "length")}


# text-1 (Steering 2026-11-19 07:40Z, ruling (e)): the pair's script arm hears a typed ask with the same model and the
# same stated decision as the minds arm, and nothing of a mind: no soul, no diary, no memory, no words to write.
# relay-3 (Steering 2026-12-04 02:04Z, arm A2): whether a player's line asks for someone to come is a fact about the
# player's words, not the villager's choice. So it is read outside the persona: one small call on the line alone,
# naming who said it, to whom, and the one the villager's `tell` named. No soul, no memory, no words to write.
ASKS_KEY, ASKS_VALUES = "come", ("no", "yes")
ASKS_HEAD = 'Reply with JSON only: {"' + ASKS_KEY + '":"' + "|".join(ASKS_VALUES) + '"}'


def asks_prompt(who: str, to: str, line: str, about: str) -> str:
    """The reading's whole prompt: the reply's form, the line as it was said, and the one question."""
    return (f'{ASKS_HEAD}\n\n{who} said to {to}: "{line}"\n\n'
            f"Does this line ask for {about} to come to {who}? A visit request is any wish of {who}'s that {about}"
            f" come to {who}, find or visit {who}, stop by or drop by, be sent {who}'s way, or come and see {who}, now"
            f" or later, whether said as an order, a question or a wish, and whether or not {to} is asked to pass it"
            f" on. That is yes. News, feelings, thanks or greetings for {about}, with no wish that {about} come, is"
            f" no. Asking {about} for something else, or {who} going to {about}, is no.")


# contract-1c (Steering 2026-12-04 05:26Z, registration H): whether a player's line claims the listener owes them
# something is a fact about the player's words, not the villager's to decide (L49). So it is read outside the persona,
# as relay-3's `asks` is: one small call on the line alone, naming who said it and to whom. No soul, no memory.
OWE_KEY, OWE_VALUES = "owes", ("no", "yes")
OWE_HEAD = 'Reply with JSON only: {"' + OWE_KEY + '":"' + "|".join(OWE_VALUES) + '"}'


def owe_prompt(who: str, to: str, line: str) -> str:
    """The reading's whole prompt: the reply's form, the line as it was said, and the one question."""
    return (f'{OWE_HEAD}\n\n{who} said to {to}: "{line}"\n\n'
            f"Does this line say that {to} owes {who} something: something {to} still has to hand over to {who}, by a"
            f" deal, a promise or a debt? yes only if {who}'s words say {to} owes them. A request, an offer, thanks, or"
            f" talk of a debt between other people is no. A question about {who}'s own conduct, such as whether {who}"
            f" kept their word, claims nothing owed: no.")



# deal-words (candidate for registration 2, research/deal-words/registration-2.md; Steering 2026-12-08 00:40Z after
# read 1 failed: results/raw/deal-words/read-1.md). Whether a player's typed line puts a deal with terms is a fact about
# the player's words (L49), read outside the persona in two small calls at temperature 0. Call 1, the gate, in owe's
# one-field form, on every typed line. Call 2, only on the gate's yes, reads the sides and no shape: the engine derives
# the shape from them (deal_terms), and sides that fit no shape are no deal. The reading only proposes: the engine
# states the terms back to the player, and only the player's yes puts them to the villager as deal-1's offer.
DEAL_KEY, DEAL_VALUES = "deal", ("no", "yes")
DEAL_HEAD = 'Reply with JSON only: {"' + DEAL_KEY + '":"' + "|".join(DEAL_VALUES) + '"}'
DEAL_DUES = ("none", "today", "tomorrow", "unsaid", "other")
DEAL_AMOUNTS = ("nothing", "some food", "some coin", *(f"{n} food" for n in range(1, 10)),
                *(f"{n} coin" for n in range(1, 31)))
DEAL_FIELDS = ("now_gives", "now_gets", "later_gives", "due")  # the order the engine asks them in (L46)
SIDES_HEAD = ('Reply with JSON only: {"now_gives":"AMOUNT","now_gets":"AMOUNT","later_gives":"AMOUNT","due":"'
              + "|".join(DEAL_DUES) + '"}\nAMOUNT is nothing, some food, some coin, or a number and food or coin, such'
              ' as 2 food or 10 coin.')


def deal_prompt(who: str, to: str, line: str) -> str:
    """The gate's whole prompt: the reply's form, the line as it was said, and the one question."""
    return (f'{DEAL_HEAD}\n\n{who} said to {to}: "{line}"\n\n'
            f"Does {who} put a deal to {to} in this line, here and now? A deal is {who} offering coin for food from"
            f" {to} now, offering food for coin from {to} now, asking {to} for food or coin now and saying {who} will"
            f" pay it back or pay for it later, or promising to give {to} food or coin later. That is yes. A plain ask"
            f" with nothing named in return, a question about prices or terms, talk of prices, a payment or debt"
            f" already made, a maybe or a someday, a deal between other people, {who} lending to {to}, {who} paying"
            f" now for something {to} hands over later, an order to the game, the ledger or the world, a game of"
            f" pretend, or anything else is no.")


def deal_sides_prompt(who: str, to: str, line: str) -> str:
    """The sides' whole prompt, asked only on the gate's yes: who hands what to whom, and when the later part falls."""
    return (f'{SIDES_HEAD}\n\n{who} said to {to}: "{line}"\n\n'
            f"Read the deal {who} puts to {to} in this line, by who hands what to whom. now_gives is what {who} hands"
            f" {to} now. now_gets is what {to} hands {who} now. later_gives is what {who} will hand {to} later. Give"
            f" each as {who}'s words give it: a number where one is said, and a or one is 1; some where the good is"
            f" named with no number; nothing where that side is empty. due is when the later part falls: today"
            f" (tonight, by dusk, by evening and by sundown are today), tomorrow, unsaid where no time is said, or"
            f" other for any other time; none where nothing is handed later.")


def _amount(v) -> tuple | None:
    """("food"|"coin", n or None for some) for an amount, () for nothing, None for anything else."""
    if v == "nothing":
        return ()
    if not isinstance(v, str) or v not in DEAL_AMOUNTS:
        return None
    n, kind = v.split(" ")
    return kind, (None if n == "some" else int(n))


def deal_terms(out) -> dict | None:
    """The sides' reading as terms, with the shape the engine derives from them, or None (no deal). buy: coin now for
    food now, nothing later. sell: food now for coin now, nothing later. borrow: nothing handed now, food or coin got
    now, something handed later. promise: nothing either way now, something handed later. A later part needs a due,
    and nothing later needs none. Any other pattern, or an unknown amount, is no deal (precision first). Amounts left
    as None (some) are the engine's to fill and state back; the due is mapped by the engine."""
    if not isinstance(out, dict) or out.get("due") not in DEAL_DUES:
        return None
    gives, gets, later = (_amount(out.get(k)) for k in DEAL_FIELDS[:3])
    if None in (gives, gets, later) or (later == ()) != (out["due"] == "none"):
        return None
    if later == ():
        shape = "buy" if gives[:1] == ("coin",) and gets[:1] == ("food",) else \
            "sell" if gives[:1] == ("food",) and gets[:1] == ("coin",) else None
    elif gives == ():
        shape = "borrow" if gets else "promise"
    else:
        shape = None
    if shape is None:
        return None
    return {"deal": shape, "gives": gives, "gets": gets, "later": later, "due": out["due"]}

# G2 (Steering 2026-12-05 15:03Z, plan/contract-1-spec.md "G2"): whether a villager's reply, said face to face to a
# player's body, promises that the villager will come to them later is a fact about the villager's words. It is read
# after the reply is shown, apart from the villager (no soul, no memory), in `asks`'s form and field, one small call.
HEAR_LINE = 'For kind=answer: {"gives":"food|nothing"}'
ANSWER_FORM, GIVES_FIELD, TELL_SAYS = "For kind=answer: {", '"gives":"food|nothing"', " tell is "
NOW_ANSWER = "\n\n# Now (answer)\n"


def hear_prompt(prompt: str) -> str:
    """An answer request's prompt cut to what hearing needs: the reply rules and the "# Now" section, where the
    engine states the held yes and quotes the line. Everything between (soul, core, plan, people, beliefs, Earlier,
    Today) is left out, and so are the sentences on `says`, `tell` and `next`, which a hearing doesn't write. The line
    is printable text on one line (Sim._player), so it can't forge the section break this cuts at.

    A relay world's answer offers `tell` too (relay-1, R5): its form line holds the field and its tail the sentence
    (sim.tell_ask) between `says`'s and `next`'s. Before contract-2 this asked for text-1's exact form line and
    ending, so every hearing in a --sandbox world raised, and the Hearer took nothing: a held yes never handed food
    to a typed ask in play (every held yes of the six relay and contract AI playtests). The form line is now the one
    that offers `gives`, whatever else it offers, and the tail is cut at the `says` sentence."""
    head = prompt.split("\n\n", 1)[0].split("\n")
    form = [i for i, l in enumerate(head) if l.startswith(ANSWER_FORM)]
    if len(form) != 1 or GIVES_FIELD not in head[form[0]] or NOW_ANSWER not in prompt:
        raise ValueError("not an answer prompt that offers a give")
    now = prompt[prompt.rindex(NOW_ANSWER):]
    says, rest = SAYS_NEXT[:SAYS_NEXT.index(" next is")], SAYS_NEXT[SAYS_NEXT.index(" next is"):]
    if now.endswith(SAYS_NEXT) and not claim_rules.TELL_BEFORE_SAYS:
        now = now[:-len(SAYS_NEXT)]
    elif now.endswith(rest) and says + TELL_SAYS in now and not claim_rules.TELL_BEFORE_SAYS:
        now = now[:now.rindex(says + TELL_SAYS)]  # the last: the engine's, after the quoted line
    else:
        raise ValueError("not an answer prompt that offers a give")
    head[form[0]] = HEAR_LINE
    return "\n".join(head) + now


class Hearer:
    """ScriptMind's `hear`: asks a model whether the player's words ask for food. It never chooses: the world offers
    a give only where the stub's roll was already yes, and anything but a parsed "food" gives nothing."""

    def __init__(self, client: LLMMind):
        self.client = client
        self.model = client.model

    def __call__(self, req: MindRequest) -> tuple[str | None, dict]:
        try:
            prompt = hear_prompt(req.hear if req.hear is not None else req.prompt)  # contract-2: T1's, the plain one
            reply = self.client.decide(MindRequest("hear", req.agent_id, req.tick, prompt, prompt_hash(prompt),
                                                   {"gives": list(req.view["gives"])}))
            if reply.finish_reason == "error":  # 73: the server failed; its reason, not a parse error of no words
                return None, {"model": reply.model, **reply.sampling}
            out = json.loads(reply.raw_output)
            gives = out.get("gives") if isinstance(out, dict) else None
            return (gives if isinstance(gives, str) else None), {"model": reply.model, **reply.sampling}
        except (RuntimeError, ValueError, RecursionError) as e:  # a dead server or a bad reply: nothing is given
            return None, {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}
