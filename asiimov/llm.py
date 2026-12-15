"""LLM mind: an open model behind an OpenAI-compatible server (vLLM).

The world treats this exactly like any other mind: it sends the assembled prompt and
records the raw output verbatim, so replay never needs the model again. Output shape is
enforced server-side with a JSON schema per request kind (vLLM structured outputs); the
world still validates every field and issues receipts, because a schema can't check facts.
"""
import http.client
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from copy import copy
from functools import partial

from . import claims as claim_rules
from .contracts import vow_prompt  # noqa: F401 - G2: the engine builds the reading's prompt (sim core); the mind sends it
from .memory import prompt_hash
from .minds import MindReply, MindRequest
from .sim import ACTIVITIES as _ACTIVITIES, BUY_KEY, BUY_VALUES, SAYS_NEXT, STEP_DOS
from .sim_living import NOBODY as _NOBODY, TURN_TOKENS, WAITS as _WAITS
from .sim_typed import HANDS_ACTS, HANDS_COUNT, HANDS_OWED, HANDS_VALUES, YESNO_VALUES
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
    # contract-3: a plea said aloud is one line and nothing else, as a pass is
    "plea": {"type": "object", "properties": {"says": {"type": "string"}}, "required": ["says"],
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
    if req.kind == "choose":  # choose-1: the act from the offered menu, a person the prompt listed or nobody
        c = req.view["choose"]
        return {"type": "object",
                "properties": {"thought": {"type": "string"}, "act": {"type": "string", "enum": c["acts"]},
                               "who": {"type": "string", "enum": c["who"]}, "says": {"type": "string"}},
                "required": ["thought", "act", "who", "says"], "additionalProperties": False}
    if req.kind in TURN_TOKENS:  # living-1: a villager's own turn, and the moments it sets at dawn
        lf, s = req.view["life"], {"type": "string"}
        names = {"type": "string", "enum": [*lf["people"], _NOBODY]}
        if lf.get("why") == "step":
            names = {"type": "string", "enum": [lf["who_name"], _NOBODY]}
        if req.kind == "dawn":
            props = {"waits": {"type": "array", "maxItems": 3, "items": {
                "type": "object", "properties": {"for": {"type": "string", "enum": list(_WAITS)}, "who": names, "do": s},
                "required": ["for", "who", "do"], "additionalProperties": False}}}
        else:
            props = {"thought": s, "say_to": {"type": "string", "enum": [*lf["say_to"], _NOBODY]}, "say": s,
                     "action": {"type": "string", "enum": list(lf["offer"])}, "target": names,
                     **({"count": {"type": "integer", "minimum": 1, "maximum": lf["count"]}} if "count" in lf else {}),
                     **({"wait_for": {"type": "string", "enum": [*_WAITS, "nothing"]}, "wait_who": names, "wait_do": s}
                        if lf["wait"] else {}),
                     **({"aim_who": names, "aim": s} if lf.get("aims") else {}),  # mind-wants: an intention
                     **({"aim_on": {"type": "string", "enum": [*lf["aim_on"], "none"]}}  # aim_on: its side
                        if lf.get("aims") and lf.get("aim_on") else {}),
                     **({"keep": {"type": "string", "enum": ["yes", "no"]}} if lf.get("kind") == "promise" else {})}
                # (Phase 4 step 1: a turn about a promise of its own says whether it keeps it)
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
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
        menu = req.view.get("declare", {})
        if not menu and first is None and not tell and not states and not opens and "agenda" not in req.view:
            return base
        props = {k: {"type": "string", "enum": [v]} for k, v in [*opens, *req.view.get("tells", []), *states]}
        if first is not None:
            props[first] = {"type": "string", "enum": list(req.view["answers" if first == "answer" else "gives"])}
        if "count" in menu:
            props["count"] = {"type": "integer", "minimum": 1, "maximum": menu["count"]}
        if "actions" in menu:
            from .interpret import DAY, HOUR
            for k, values in (("action", menu["actions"]), ("day", DAY), ("hour", HOUR), ("where", menu["where"])):
                props[k] = {"type": "string", "enum": list(values)}
        if "settle" in menu:
            props["settle"] = {"type": "string", "enum": ["no", "yes"]}
        rest = list(base["required"])  # says, next
        if tell:  # relay-3: `asks` isn't the villager's to write; the mind puts it into the reply (LLMMind._asked)
            rest.insert(0 if menu or claim_rules.TELL_BEFORE_SAYS else rest.index("says") + 1, "tell")
        for key in rest:
            props[key] = {"type": "string", "enum": list(tell)} if key == "tell" else base["properties"][key]
        required = list(props)  # an answer may leave its intention alone by omitting the fields
        if "agenda" in req.view:
            props["aim"] = {"type": "string"}
            if req.view["agenda"]:
                props["aim_on"] = {"type": "string", "enum": [*req.view["agenda"], "none"]}
        return {"type": "object", "properties": props, "required": list(props) if menu else required, "additionalProperties": False}
    if req.kind in ("heard", "plea_back"):  # contract-3: the asked one's turn has the drawn answer's field first
        # relay-2b: a listener's turn is its words. Where its request carries the turn's state (claims.HEARD_STATE,
        # with claims.HEARD_STATES_NOTHING), that field opens the reply, with its one value.
        state = req.view["voice"].get("state")
        props = {**({state[0]: {"type": "string", "enum": [state[1]]}} if state else {}), "says": {"type": "string"}}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind == "interpret":  # interpret, step 1: every field a listed value, the place among this line's own
        from .interpret import interpret_schema
        v = req.view["interpret"]
        return interpret_schema(v["where"], legacy=not v.get("sayback"), deals=bool(v.get("deals")))
    if req.kind in ("asks", "vow"):  # relay-3: the reading of a player's line apart from any villager (asks_prompt);
        # G2: and of a villager's reply (vow_prompt), in the same form
        plan = req.view.get("vow", {}) if req.kind == "vow" else {}  # plans-1: and the promise's place and time
        props = {ASKS_KEY: {"type": "string", "enum": list(ASKS_VALUES)},
                 **({k: {"type": "string", "enum": list(plan[k])} for k in ("where", "day", "time")} if "where" in plan else {})}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind == "bring":  # plans-2b: the reading of a reply for a promise to bring goods, every field listed
        view = req.view["bring"]
        props = {k: {"type": "string", "enum": list(view[k])} for k in ("giver", "what", "count", "back", "where", "day", "time")}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind == "owe":  # contract-1c: the reading of a player's line apart from any villager (owe_prompt)
        return {"type": "object", "properties": {OWE_KEY: {"type": "string", "enum": list(OWE_VALUES)}},
                "required": [OWE_KEY], "additionalProperties": False}
    if req.kind == "yesno":  # typed-acts: the reading of a player's typed line as an answer to a standing ask
        return {"type": "object", "properties": {"answer": {"type": "string", "enum": list(YESNO_VALUES)}},
                "required": ["answer"], "additionalProperties": False}
    if req.kind == "hands":  # typed-acts: and as a gift made as it is said, every field listed, in the read's order
        props = {k: {"type": "string", "enum": list(v)} for k, v in
                 (("act", HANDS_ACTS), ("owed", HANDS_OWED), ("hands", HANDS_VALUES), ("count", HANDS_COUNT))}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if req.kind == "buy":  # buy-words: the reading of a player's typed line for a wish to buy food (buy_prompt)
        return {"type": "object", "properties": {k: {"type": "string", "enum": list(v)} for k, v in BUY_READ},
                "required": [k for k, _ in BUY_READ], "additionalProperties": False}
    if req.kind in HEAR_KINDS:  # text-1: the script arm's hearing call (Hearer)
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
# typed-acts (engine 100): `yesno` and `hands`, the readings of the player's own typed line, passed their blind reads at
# 0 (results/raw/typed-acts/read-1.md, read-2.md).
# buy-words: `buy`, the reading of the player's typed line for a wish to buy food, is asked at 0 as the others are.
# unasked food (Steering 2026-12-11 06:00Z and 06:04Z, plan/neon-audit-steering.md): `hearing`, the hearing of a world
# with `hands`, asked on the words alone (no "made up your mind" line) at 0. It runs only where `hands` read the line as
# asking for something, so it can only stop food moving, never start it; the day's paid run reports what it costs
# real asks. Worlds without `hands` keep `hear`, at the mind's temperature.
# interpret, step 1 (Steering 2026-12-11 06:22Z): the one reading of a line that sees the conversation, asked at 0 in the
# shadow (sim_interpret); it books nothing until its registered blind read passes.
READING_KINDS = ("asks", "owe", "vow", "bring", "yesno", "hands", "buy", "hearing", "interpret")  # plans-2b: `bring` at 0 too; it ships only if its read passes at 0

# The calls the plan lane holds back; the player's reply never waits on them. relay-2b: a pass said aloud and its
# listener's answer wait there too, behind an answer-first call as plans do.
LANE_KINDS = ("plan", "reflect", "pass", "heard", "plea", "plea_back", "dawn", "turn")  # turns-later: and a villager's own turn and dawn, which land a tick on

# The calls a reply to the player waits on: priority 0 under answer_first, and the ones answer-hold keeps the server
# clear for.
FIRST_KINDS = ("answer", "decide", "hear", "hearing", "asks", "owe", "yesno", "hands", "buy")  # typed-acts and buy-words: the tick waits on its readings
# answer-hold (Steering 2026-12-08 08:18Z, after the realness-78 latency note): every other call waits to be sent
# while one of these is at the server, and for HOLD_GRACE_S after the last one ends, so the decide -> answer gap
# doesn't let the burst in; it is sent anyway after HOLD_MAX_S, so a player who keeps talking delays the world's
# own calls by at most that. 78's answer decoded 41% slower per token beside the tick's background calls; the
# queue was not the cause (priority 0 already skips it). Timing only: the request text is unchanged and replies
# apply in the engine's order, so the world log is the same with or without it.
HOLD_GRACE_S, HOLD_MAX_S = 0.3, 4.0

# model gate (asiimov.gate; Steering 2026-12-08 00:14Z): the calls a profile may ask with thinking on, the voice: an
# answer, a pass said aloud and its listener's turn, a plea and its answer (contract-3), and a plan. Readings, the
# private decision and the hearing stay thinking off (Qwen4 with low thinking read owe's reminders 14 of 36, against
# 28 with it off).
VOICE_KINDS = ("answer", "pass", "heard", "plea", "plea_back", "plan")

# roles (thread "Make minds swappable for smarter models", 2026-12-11): every call kind belongs to one role, and a world
# may send a role to a model of its own (LLMMind.routes, asiimov.roles). A reading is a fact about words, asked apart
# from any villager; the private decision; the voice; and a villager's own turn. A kind in none (narration) stays on
# the world's own client. No routes: every call goes where it went before, byte for byte.
# "vow_plan" is a route key, not a request kind: the `vow` reading in a world with `plans` asks contracts.plan_prompt
# (place and time as well), a different prompt from vow_prompt, so a route earns the two apart (route_key).
ROLE_KINDS = {"reading": (*READING_KINDS, "vow_plan", "yesno_quote", "hear"), "decide": ("decide",), "voice": (*VOICE_KINDS, "reflect"),
              "turn": (*TURN_TOKENS, "choose", "deliberate")}
KIND_ROLE = {k: role for role, kinds in ROLE_KINDS.items() for k in kinds}

# The prompt, recorded sampling and vLLM fields a hosted server replaces.
LLM_BODY_OWN = {"model", "messages", "temperature", "top_p", "max_tokens", "seed", "frequency_penalty",
                "response_format", "chat_template_kwargs", "priority"}


def validate_server_body(body: dict) -> None:
    if not isinstance(body, dict):
        raise ValueError("body is an object")
    taken = sorted(body.keys() & LLM_BODY_OWN)
    if taken:
        raise ValueError(f"{', '.join(taken)}: the mind's own field(s), not a server's")
    provider = body.get("provider", {})
    if not isinstance(provider, dict):
        raise ValueError("provider is an object")
    only = provider.get("only", [])
    if not isinstance(only, list) or not all(isinstance(p, str) and p.strip() for p in only):
        raise ValueError("provider.only is a list of provider names")


def server_key(client) -> tuple:
    """One endpoint, model and provider pin share a warm-up, hold and plan lane."""
    provider = (getattr(client, "server", None) or {}).get("provider", {})
    return client.base_url, client.model, tuple(provider.get("only", ()))


def route_key(req: MindRequest) -> str:
    """The key a route is looked up by: the request's kind, except a plans-world `vow` reading (plan_prompt) and a
    `yesno` reading of the player's reply to a seller's quote (sim_typed.quote_prompt, the two-step buy): each is
    its own prompt, so a route earns it on its own bench (Steering 2026-12-11 03:35Z)."""
    if req.kind == "vow" and "where" in (req.view.get("vow") or {}):
        return "vow_plan"
    if req.kind == "yesno" and (req.view.get("read") or {}).get("ask") in ("sell_to", "deal_quote"):
        return "yesno_quote"
    return req.kind


_LEAKS = {
    "assistant_speak": re.compile(
        r"\b(?:how (?:can|may) i (?:help|assist) you|i(?: am|['’]m) here to (?:help|assist)"
        r"|is there anything else i can (?:help|assist)"
        r"|let me know if you (?:have any (?:other )?questions|need (?:anything else|further assistance)))\b", re.I),
    "identity_leak": re.compile(
        r"\b(?:as |i(?: am|['’]m) )(?:an? |your )?(?:(?:large )?language model|ai|virtual assistant|chatbot"
        r"|chatgpt|gemma|qwen|claude|gemini)\b|\b(?:system prompt|my programming)\b", re.I),
}


def leak_flags(text: str) -> list[str]:
    """Phrase matches, not a quality verdict. Ignore quoted player input in structured readings."""
    try:
        out = json.loads(text)
    except (ValueError, RecursionError):
        out = text
    if isinstance(out, dict):
        text = "\n".join(v for k, v in out.items() if k != "quote" and isinstance(v, str))
    return [name for name, pattern in _LEAKS.items() if pattern.search(text)]


def _tokens(value):
    return value if type(value) is int and value >= 0 else None


def _summary(calls: list[dict]) -> dict:
    lat = sorted(c["latency_s"] for c in calls)
    # Unknown cache usage must not count as a cache miss. Weight reported hits by prompt size.
    reported = [c for c in calls if c.get("cached_tokens") is not None and c.get("prompt_tokens")
                and c["cached_tokens"] <= c["prompt_tokens"]]
    cached = sum(c["cached_tokens"] for c in reported)
    known = sum(c["prompt_tokens"] for c in reported)
    return {"calls": len(lat), "latency_p50_s": lat[len(lat) // 2], "latency_p95_s": lat[int(len(lat) * .95)],
            "wall_s_in_model": round(sum(lat), 1), "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in calls),
            "completion_tokens": sum(c.get("completion_tokens") or 0 for c in calls),
            "cached_tokens": cached, "cache_reported_prompt_tokens": known,
            "cached_token_ratio": cached / known if known else None,
            "truncated": sum(c.get("finish_reason") == "length" for c in calls),
            "errors": sum(c.get("finish_reason") == "error" for c in calls),
            **{name: sum(name in c.get("leaks", ()) for c in calls) for name in _LEAKS}}


def role_stats(calls: list[dict]) -> dict:
    """Summarize one runner.jsonl calls batch or a whole run, including fallback calls."""
    groups = {}
    for c in calls:
        groups.setdefault(KIND_ROLE.get(c["kind"], "other"), []).append(c)
    return {role: _summary(rows) for role, rows in groups.items()}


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


class _HoldState:
    def __init__(self):
        self.cond = threading.Condition()
        self.first = 0  # FIRST_KINDS calls at the server now
        self.first_end = float("-inf")  # when the last of them ended (monotonic)


class LLMMind:
    """Calls /v1/chat/completions. Thread-safe; keeps simple per-call stats for cost reports."""

    def __init__(self, base_url: str, model: str, temperature: float = 0.7, top_p: float = 0.9,
                 max_tokens: int = 200, timeout: float = 120.0, retries: int = 3, structured: bool = True,
                 api_key: str | None = None, answer_first: bool = False, plan_lane: int = 0,
                 answer_hold: bool = False):
        self.base_url = base_url.rstrip("/")
        # pt11 (Steering 2026-11-18 23:52Z): a spoken answer waited behind the morning's plan calls. With a vLLM
        # server started with --scheduling-policy priority, answers go first (priority 0, the rest 1). The request
        # text is unchanged and this is not in `sampling`: the world log and replay don't see it.
        self.answer_first = answer_first
        # The plan lane (Steering 2026-11-25 03:56Z, after aipt4's dawn): at most `plan_lane` plan and reflect calls
        # are at the server at once; answer, decide and hear calls never wait for it. aipt4's dawn tail was 26
        # plans decoding beside the player's reply. Timing only: replies apply in the engine's order, at the tick
        # they are due, so the world log is the same with or without it. 0: no lane.
        self.plan_lane = plan_lane
        self._lane = threading.BoundedSemaphore(plan_lane) if plan_lane > 0 else None
        self.answer_hold = answer_hold
        # answer-hold's state, an object so routed clients (roles) share it with the world's own client: the hold
        # guards the player's reply against every background call, wherever each is served
        self._hs = _HoldState()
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
        self.calls: list[dict] = []  # append complete diagnostic rows only, never prompts or raw replies
        # text-1, after the first pilot (Steering 2026-11-19 12:36Z): hear(req) -> ("food" | "nothing" | None, how), a
        # Hearer on this same model. Set, an answer that offers a typed give is two calls: the hearing, with nothing of
        # the mind, and then the words, on the engine's prompt for what was heard (req.told). None: one call, `gives`
        # first in the answer's own reply.
        self.hear = None
        # model gate: what a profile this model earned sets for VOICE_KINDS calls, the chat template's arguments in
        # place of thinking off and the room for the thought. None: as every model before the gate. Client only: no
        # world rule reads it, and only such a call's `sampling` names it, so a world without a profile is unchanged.
        self.template: dict | None = None
        self.voice_tokens: int | None = None
        # A hosted API (live --llm-body): the body fields this server takes in place of vLLM's own two,
        # chat_template_kwargs and priority. OpenRouter ignores chat_template_kwargs, so Qwen3 thinks (150-230
        # tokens, 4-5 s on a 6-token reading, measured 2026-12-09); its thinking off is {"reasoning": {"enabled":
        # false}}. Client only, like answer_first: not in `sampling`, so the world log and replay don't see it.
        self.server: dict | None = None
        # roles: {kind: LLMMind}, the call kinds a route earned (asiimov.roles), each kind's client of its own (model,
        # server, sampling). A routed kind is asked of that client wherever it is asked, the readings inside an answer
        # (owe, buy, asks) included. None: no routes.
        self.routes: dict | None = None
        # roles: an unchecked route's chat template arguments for its calls (thinking on, say) in place of thinking off.
        # None: thinking off, as every call before. Recorded in `sampling` where set, so a world log names it.
        self.thinking: dict | None = None

    # answer-hold's state lives in self._hs (shared by routed clients on the same server); these names are the ones subclasses and tools
    # override (research/realness/tool/rw_world.py's broker hold), kept as they were before roles
    _hold = property(lambda s: s._hs.cond, lambda s, v: setattr(s._hs, "cond", v))
    _first = property(lambda s: s._hs.first, lambda s, v: setattr(s._hs, "first", v))
    _first_end = property(lambda s: s._hs.first_end, lambda s, v: setattr(s._hs, "first_end", v))

    def clients(self) -> list:
        """This client and every routed one, each once: what a live world bounds and warms up."""
        out = [self]
        for c in (self.routes or {}).values():
            if all(c is not o for o in out):
                out.append(c)
        return out

    def _voiced(self, req: MindRequest) -> bool:
        # a hosted server (`server`) takes no chat template arguments: no call is voiced there, so none records one
        return self.template is not None and self.server is None and req.kind in VOICE_KINDS

    def served(self, body: dict) -> dict:
        """The body as this server takes it: with `server` set, its fields stand in for vLLM's own two."""
        if self.server is None:
            return body
        # the body's own fields win: a server's can't restate the sampling the log records (live refuses them up front)
        return {**self.server, **{k: v for k, v in body.items() if k not in ("chat_template_kwargs", "priority")}}

    def body(self, req: MindRequest) -> dict:
        b = {
            "model": self.model,
            "messages": [{"role": "user", "content": req.prompt}],
            # relay-3c: a soul-free reading is a classification, not a voice, so it is asked at temperature 0.
            "temperature": 0 if req.kind in READING_KINDS else self.temperature, "top_p": self.top_p,
            "max_tokens": self.voice_tokens if self._voiced(req) and self.voice_tokens
            else TURN_TOKENS.get(req.kind, self.max_tokens),  # living-1: a turn's reply holds more fields
            # Per-request seed from the prompt. vLLM does not promise identical samples across different
            # batch compositions, so this is not a reproducibility guarantee; replay uses the recording.
            # asiimov.probe sets req.seed to re-ask one prompt with independent samples.
            "seed": req.seed if req.seed is not None else int(req.prompt_hash[:8], 16),
            # Qwen3 hybrid models: no <think> block; deliberation is the answer itself.
            "chat_template_kwargs": dict(self.template) if self._voiced(req)
            else dict(self.thinking) if self.thinking is not None else {"enable_thinking": False},
        }
        if self.answer_first:
            b["priority"] = 0 if req.kind in FIRST_KINDS else 1  # text-1: the decision the next answer waits on
        if req.frequency_penalty_milli:  # only the T21 reflect retry; every first ask is unchanged
            b["frequency_penalty"] = req.frequency_penalty_milli / 1000
        if self.structured:
            b["response_format"] = {"type": "json_schema", "json_schema": {
                "name": req.kind, "schema": schema_for(req), "strict": True}}
        return self.served(b)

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
        try:
            return self._decide(req)
        except RuntimeError as e:
            if not self.live:
                raise
            return MindReply("", self.model, {"error": f"{type(e).__name__}: {str(e)[:200]}"}, "error")

    def _decide(self, req: MindRequest) -> MindReply:
        if req.kind == "answer" and req.owe is not None:
            return self._owe_read(req)
        if req.kind == "answer" and req.buy is not None:
            return self._buy_read(req)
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
        else:  # buy-words: a line that claims no debt may still ask to buy food, which is read next
            ask = MindRequest("answer", req.agent_id, req.tick, req.prompt, req.prompt_hash, req.view, seed=req.seed,
                              told=req.told, buy=req.buy)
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

    def _buy_read(self, req: MindRequest) -> MindReply:
        """buy-words: read first whether the player's typed line asks to buy food (buy_prompt, no persona). On a yes
        the words are written on the engine's prompt for that sale, whose answer its nature already holds, and no
        hearing is asked: a line that asks to buy is no ask for a gift. On anything else the answer is asked as it
        would have been (its hearing too). The reading's value goes first in the reply, as one output. A dead server
        or a bad reading is a no."""
        line, value, how = req.buy["line"], BUY_VALUES[0], None
        try:
            prompt = buy_prompt(line["who"], line["to"], line["line"])
            got = self._ask(MindRequest("buy", req.agent_id, req.tick, prompt, prompt_hash(prompt), {}, seed=req.seed))
            how = {"model": got.model, **got.sampling}
            read = json.loads(got.raw_output)
            if isinstance(read, dict):  # kept with the answer, so a log shows why a line was or wasn't a buy
                how["read"] = {k: read.get(k) for k, _ in BUY_READ}
            if buy_reads(read):
                value = BUY_VALUES[1]
        except (RuntimeError, ValueError, RecursionError) as e:
            how = {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}
        if value == BUY_VALUES[1] and "says" in req.buy:  # two-step buy: the seller's yes is the engine's quote, with
            # no answer call; only the player's yes to it moves anything (Talk._quote)
            out = {BUY_KEY: value, "answer": "yes", "says": req.buy["says"], "next": "carry_on"}
            return MindReply(json.dumps(out), "engine", {"buy": how, "line": True}, "stop")
        if value == BUY_VALUES[1]:
            view = {**{k: v for k, v in req.view.items() if k != "gives"}, "answers": list(req.buy["answers"])}
            ask = MindRequest("answer", req.agent_id, req.tick, req.buy["prompt"], prompt_hash(req.buy["prompt"]), view,
                              seed=req.seed)
        else:
            ask = MindRequest("answer", req.agent_id, req.tick, req.prompt, req.prompt_hash, req.view, seed=req.seed,
                              told=req.told, hear=req.hear)
        reply = self.decide(ask)
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, RecursionError):  # JSONDecodeError, or nesting deep enough to blow the stack
            out = None
        sampling = {**reply.sampling, "buy": how}
        if not isinstance(out, dict):
            return MindReply(reply.raw_output, reply.model, sampling, reply.finish_reason)
        raw = json.dumps({BUY_KEY: value, **{k: v for k, v in out.items() if k != BUY_KEY}})  # only the reading's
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

    def _held(self) -> float:
        """answer-hold: wait while a FIRST_KINDS call is at the server (or ended under HOLD_GRACE_S ago), at most
        HOLD_MAX_S. Returns the seconds waited."""
        t = time.monotonic()
        end = t + HOLD_MAX_S
        with self._hold:
            while True:
                now = time.monotonic()
                calm = self._first_end + HOLD_GRACE_S
                if now >= end or (self._first == 0 and now >= calm):
                    break
                self._hold.wait(min(end, calm if self._first == 0 else end) - now)
        return time.monotonic() - t

    def _ask(self, req: MindRequest) -> MindReply:
        routed = self.routes.get(route_key(req)) if self.routes else None
        if routed is not None and routed is not self:
            return routed._ask(req)
        return self._complete(req, self.body(req))[0]

    def _complete(self, req: MindRequest, body: dict) -> tuple[MindReply, dict]:
        """Keep the reply paired with its diagnostic row even when completions overlap."""
        lane = self._lane if req.kind in LANE_KINDS else None
        first = self.answer_hold and req.kind in FIRST_KINDS
        held = self._held() if self.answer_hold and not first else None
        tq = time.monotonic()
        if lane is not None:
            lane.acquire()
        if first:
            with self._hold:
                self._first += 1
        try:
            t0 = time.monotonic()
            resp = self.post("/v1/chat/completions", body)
            dt = time.monotonic() - t0
        except RuntimeError:
            # Attribute a failed transport to the actual client, even for a reading inside an answer.
            if self.live:
                self.calls.append({"kind": req.kind, "latency_s": round(time.monotonic() - t0, 4),
                                   "prompt_tokens": None, "completion_tokens": None, "finish_reason": "error"})
            raise
        finally:
            if first:
                with self._hold:
                    self._first -= 1
                    self._first_end = time.monotonic()
                    self._hold.notify_all()
            if lane is not None:
                lane.release()
        choice = resp["choices"][0]
        text = choice["message"].get("content")
        text = text if isinstance(text, str) else ""  # null (or a non-string) content: no words, as None always was
        usage = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
        details = usage.get("prompt_tokens_details")
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        row = {"kind": req.kind, "latency_s": round(dt, 4),
               "prompt_tokens": _tokens(usage.get("prompt_tokens")),
               "completion_tokens": _tokens(usage.get("completion_tokens")),
               "cached_tokens": _tokens(cached if cached is not None else usage.get("cached_tokens")),
               "leaks": leak_flags(text),
               "finish_reason": choice.get("finish_reason"),
               **({"lane_wait_s": round(t0 - tq, 4)} if lane is not None else {}),
               **({"hold_s": round(held, 4)} if held is not None else {})}
        self.calls.append(row)
        sampling = {"temperature": body["temperature"], "top_p": self.top_p, "max_tokens": body["max_tokens"],
                    "seed": body["seed"], "structured": self.structured}
        if self._voiced(req):  # model gate: only a profile's voice calls carry it, so a world without one is unchanged
            sampling["template"] = dict(self.template)
        elif self.thinking is not None and self.server is None:  # roles: an unchecked route's own template
            sampling["template"] = dict(self.thinking)
        if "frequency_penalty" in body:
            sampling["frequency_penalty"] = body["frequency_penalty"]
        return MindReply(text.strip(), resp.get("model", self.model), sampling, choice.get("finish_reason")), row

    def stats(self) -> dict:
        # Take one snapshot per append-only client so concurrent completions cannot skew the counts.
        clients = [(client, client.calls.copy()) for client in self.clients()]
        calls = [c for _, rows in clients for c in rows]
        if not calls:
            return {"calls": 0}
        routes = {}
        for client, rows in clients[1:]:
            role = next(KIND_ROLE[k] for k, c in self.routes.items() if c is client)
            routes[role] = {"model": client.model, "calls": len(rows)}
        return {**_summary(calls), "by_role": role_stats(calls), **({"routes": routes} if routes else {})}


class MemoryLLMMind(LLMMind):
    """Workers recall from one villager's memory as filed. Only landed replies update shared memory."""

    _target = None

    def stage(self, req):
        if req.kind in (*READING_KINDS, "decide", "hear"):
            return partial(self.decide, req)
        local = copy(self)  # share transport, routes, lanes and call stats
        local.memory = self.memory.fork(req.agent_id)
        local._target = self.memory
        local._writes = []

        def call():
            reply = local.decide(req)
            # Replay observations, never replace the agent with a stale copy. An overlapping
            # call may already have landed. Attach after any nested readings wrap the reply.
            reply.on_commit = tuple(local._writes)
            return reply

        return call

    def _stage_prompt(self, req):
        # Use the actual prompt selected by the hearing, buy or debt reading.
        if self._target is not None:
            self._writes.append(partial(self._target.observe_prompt, req.agent_id, req.tick, req.prompt, req.view))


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


# buy-words (joon 2026-12-10 16:23Z): whether a player's typed line asks to buy food from the listener is a fact about
# the player's words too, read the same way: one small call on the line alone. Before it, a typed line could only be
# heard as asking for food or not (text-1's `gives`), so "can I buy food?" was an ask, and a held yes gave it for
# nothing.
# The reading is five small facts about the line, each one of a few values, and the line is a buy only where all five
# say so (BUY_IS). The dev passes on hosted Qwen3-32B (2026-12-10/11, never scored): one yes-or-no question read 25 of
# 30 buy lines and took 3 of 70 other lines for a buy ("sell me a loaf" was read as the speaker selling). Four facts
# (line, what, to, pays) read 29 of 30 and none of the 70, but blind read 1 (results/raw/buy-words/read.md) took 11 of
# 30 offers to SELL the player's food for buys: `to` came back "speaker" on them. The fifth fact, who would hand over
# the coin, is read the other way round on such a line; with it the spent read-1 rows' sell offers go from 19 to 29 of
# 30 read right, and buys stay 86 of 90 (dev lines and the spent buy rows).
BUY_READ = (("line", ("asks or offers", "only talks")), ("what", ("food", "something else", "nothing")),
            ("to", ("speaker", "listener", "nobody")), ("pays", ("nothing", "coin", "later or other")),
            ("coin_from", ("speaker", "listener", "nobody")))
BUY_IS = {"line": "asks or offers", "what": "food", "to": "speaker", "pays": "coin", "coin_from": "speaker"}
BUY_HEAD = "Reply with JSON only: {" + ",".join(f'"{k}":"' + "|".join(v) + '"' for k, v in BUY_READ) + "}"


def buy_reads(out) -> bool:
    """Whether a reading's parsed reply says the line asks to buy food from its listener: every fact, or it is no."""
    return isinstance(out, dict) and all(out.get(k) == v for k, v in BUY_IS.items())


def buy_prompt(who: str, to: str, line: str) -> str:
    """The reading's whole prompt: the reply's form, the line as it was said, and what each fact's values mean."""
    return (f'{BUY_HEAD}\n\n{who} (the speaker) said to {to} (the listener): "{line}"\n\n'
            f"line: asks or offers when {who} asks {to} for something, asks {to} to do something, or offers {to}"
            f" something, now. only talks when the line only tells or asks about how things are: prices, what food"
            f" costs, the market, what someone did, bought, sold or wants, news, a greeting.\n"
            f"what: the thing this line asks or offers to have handed over between these two, right now.\n"
            f"food: something to eat or drink (food, bread, a loaf, a meal, eggs, stew, ale).\n"
            f"something else: a thing that is not food (wood, a tool, a remedy, flowers), or coin alone.\n"
            f"nothing: the line asks for no hand-over between these two now: it talks of prices, of what food costs or"
            f" of the market, of what someone bought, sold or wants elsewhere or at another time, or it is plain talk.\n"
            f"to: who would be handed it.\n"
            f"speaker: {who} would get it from {to}: {who} asks for it, asks to buy it, asks {to} to sell it (\"sell me"
            f" a loaf\" hands the loaf to the speaker), or offers to pay for it (\"I'll pay you for a meal\" hands the"
            f" meal to the speaker).\n"
            f"listener: {to} would get it from {who}: it is {who}'s own (\"my\", \"mine\", \"from me\"), and {who}"
            f" offers, gives or sells it to {to} (\"I'll sell you a loaf\", \"want to buy my eggs?\").\n"
            f"nobody: what is nothing.\n"
            f"pays: what {who} would give for it, by the line's own words.\n"
            f"nothing: {who} asks, begs, tells or orders {to} to give it, or says they need it or are owed it, with no word"
            f" of buying, selling, paying, a price or coin (\"give me a loaf\", \"can I have some food?\", \"spare a"
            f" crust?\", \"hand it over\", \"let me have one\", \"I'm starving\").\n"
            f"coin: the line itself says buy, sell, purchase, pay, a price or coin, paid on the spot (\"can I buy"
            f" bread?\", \"buy a loaf?\", \"sell me a loaf\", \"I'll pay\", \"two coin for it\").\n"
            f"later or other: the payment comes at a later time, or is something other than coin: work, a favour,"
            f" another thing in trade, a promise, a tab (\"I'll pay you tomorrow\", \"I'll trade you a flower for it\").\n"
            f"coin_from: who would hand over coin, if what the line asks or offers were done.\n"
            f"speaker: {who} would pay {to}: {who} buys, or offers to pay (\"can I buy a loaf?\", \"I'll pay two coin\").\n"
            f"listener: {to} would pay {who}: {who} sells, names their own price, or asks what {to} would pay"
            f" (\"two coin and it's yours\", \"eggs for sale\", \"what will you give me for it?\").\n"
            f"nobody: no coin would change hands.")


# G2 (Steering 2026-12-05 15:03Z, plan/contract-1-spec.md "G2"): whether a villager's reply, said face to face to a
# player's body, promises that the villager will come to them later is a fact about the villager's words. It is read
# after the reply is shown, apart from the villager (no soul, no memory), in `asks`'s form and field, one small call.
HEAR_LINE = 'For kind=answer: {"gives":"food|nothing"}'
HEAR_KINDS = ("hear", "hearing")  # the hearing's request kinds: a world without `hands`, and one with it (unasked food)
ANSWER_FORM, GIVES_FIELD, TELL_SAYS = "For kind=answer: {", '"gives":"food|nothing"', " tell is "
NOW_ANSWER = "\n\n# Now (answer)\n"
_SAYS_LINE = re.compile(r" says is what you say back to [^,]+, aloud, in one line\.")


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
    rest = SAYS_NEXT[SAYS_NEXT.index(" next is"):]
    matches = list(_SAYS_LINE.finditer(now))
    if not matches or not now.endswith(rest) or claim_rules.TELL_BEFORE_SAYS:
        raise ValueError("not an answer prompt that offers a give")
    last = matches[-1]
    between = now[last.end():-len(rest)]
    if between == "" or between.startswith(TELL_SAYS):
        now = now[:last.start()]  # the last: the engine's, after the quoted line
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
            kind = "hearing" if "hearing" in (req.view.get("typed") or {}) else "hear"  # unasked food: at 0
            reply = self.client.decide(MindRequest(kind, req.agent_id, req.tick, prompt, prompt_hash(prompt),
                                                   {"gives": list(req.view["gives"])}))
            if reply.finish_reason == "error":  # 73: the server failed; its reason, not a parse error of no words
                return None, {"model": reply.model, **reply.sampling}
            out = json.loads(reply.raw_output)
            gives = out.get("gives") if isinstance(out, dict) else None
            return (gives if isinstance(gives, str) else None), {"model": reply.model, **reply.sampling}
        except (RuntimeError, ValueError, RecursionError) as e:  # a dead server or a bad reply: nothing is given
            return None, {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}
