"""Lane 2. A villager's private thread lives only on this client, never in world state."""
import json
import re
import threading
from copy import copy

from .llm import HEAR_KINDS, READING_KINDS, TURN_TOKENS, LLMMind, route_key, schema_for
from .memory import ANCHORS_HEADING, PROMISES_HEADING
from .minds import MindReply, MindRequest
from .sim_base import TICKS_PER_DAY

_STATELESS = (*READING_KINDS, "decide", *HEAR_KINDS)
_LIMITS = {"inner_thought": 160, "inner_stance": 100}
_RULES = """You are one person living in a village. Reply with JSON only.
Use the latest user message's reply format, adding two private strings to the same object:
inner_thought (at most 160 characters): what matters to you now.
inner_stance (at most 100 characters): how you feel or intend to act.
Keep both out of spoken words. Past replies are impressions, never proof of an action.
Only the current engine records establish what happened or is owed."""
_CORRECTION = ("[LEDGER CORRECTION: Engine records override prior private thought; "
               "discard unverified gift/debt assumptions.]")
_SCRUBBED = "[scrubbed unverified ledger claim]"
_LEDGER = (PROMISES_HEADING, "# Earlier", "# Today")


def _augment(schema: dict) -> dict:
    if "anyOf" in schema:
        return {"anyOf": [_augment(branch) for branch in schema["anyOf"]]}
    # Copy only the outer object. Plans, intent steps and the shared LLMMind schemas stay untouched.
    return {**schema, "properties": {**schema["properties"], **{k: {"type": "string"} for k in _LIMITS}},
            "required": [*schema["required"], *_LIMITS]}


def thought_schema_for(req: MindRequest) -> dict:
    schema = schema_for(req)
    return schema if req.kind in _STATELESS else _augment(schema)


def _object(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _private(out: dict) -> dict:
    return {k: out[k] if isinstance(out.get(k), str) else "" for k in _LIMITS}


_DEBT = re.compile(r"\b(?:owe[ds]?|debts?|indebted|repay|pay back)\b", re.I)
_GIFT = re.compile(r"\b(?:gave|given|gifts?|gifted|handed|received|lent|loaned|paid|got|donated|shared|transferred|passed)\b", re.I)
_GOODS = re.compile(r"\b(?:\d+ )?(?:coins?|food|bread|loaf|meal)\b", re.I)
_REFUSED = re.compile(r"nothing changed hands|didn['’]t have|had none to hand over", re.I)
_CLEAR = re.compile(r"owe[ds]? (?:you|them|me) nothing|no promise stands|no debt", re.I)
_PARTY = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?) (?=gave|handed|paid|lent|owes?)"
                    r"|\b(?:to|from|owe|gave|paid|handed|lent) ([A-Z][a-z]+(?: [A-Z][a-z]+)?)\b")


def _supports(clause: str, records: list[str], claim: re.Pattern, denial: re.Pattern) -> bool:
    # Compare explicit names, amounts and direction when present. A receipt for Jo cannot
    # confirm a gift from Kai, and "gave food to Jo" cannot confirm "Jo gave me food".
    names = [a or b for a, b in _PARTY.findall(clause) if (a or b) not in ("They", "He", "She", "You")]
    terms = [*names, *(g.lower().replace("coins", "coin") for g in _GOODS.findall(clause))]
    incoming = re.search(r"\b(?:gave|handed|lent|paid|owes?) me\b", clause, re.I)
    outgoing = re.search(r"\bI (?:still )?(?:gave|handed|lent|paid|owe)\b", clause, re.I)
    for line in records:
        if not claim.search(line) or denial.search(line):
            continue
        to_me = re.search(r"\b(?:gave|handed|lent|paid|owes?) me\b", line, re.I)
        if (incoming and not to_me) or (outgoing and to_me):
            continue
        if all(re.search(rf"\b{term}\b", line.lower().replace("coins", "coin"), re.I) for term in terms):
            return True
    return False


def _unverified(text: str, records: list[str], now: str) -> bool:
    """A conservative text check, not a second ledger. A gift is not evidence of a debt."""
    if not text or text == _SCRUBBED:
        return False
    for clause in re.split(r"[.;!?]|\b(?:and|so)\b", text):
        if re.search(r"\b(?:never|not|no|nothing|didn't|don't|didn’t|don’t)\b", clause, re.I):
            continue
        for claim, denial in ((_DEBT, _CLEAR), (_GIFT, _REFUSED)):
            if not claim.search(clause):
                continue
            if claim is _GIFT and not (_GOODS.search(clause) or re.search(r"\bgift", clause, re.I)):
                continue
            if denial.search(now) or not _supports(clause, records, claim, denial):
                return True
    return False


def _messages(req: MindRequest, previous: tuple, scrub: bool) -> list[dict]:
    parts = req.prompt.split("\n\n")
    # Engine 131 puts the name and anchors immediately after the kind-specific format.
    system = _RULES
    if len(parts) >= 3 and parts[2].partition("\n")[0] == ANCHORS_HEADING:
        system += "\n\n" + "\n\n".join(parts[1:3])
        del parts[1:3]
    ledger = [p for p in parts if p.partition("\n")[0] in _LEDGER]
    day, history = previous
    history = list(history)
    if history and day != req.tick // TICKS_PER_DAY:
        # Keep only the last private impression alongside a fresh, engine-only digest.
        last = _private(_object(history[-1]["content"]) or {})
        digest = "\n".join(p for p in ledger if p.strip() not in _LEDGER)
        history = [{"role": "user", "content": "# Dawn digest\n" + (digest or "No recorded entries.")},
                   {"role": "assistant", "content": json.dumps(last)}]
    corrected = False
    if scrub and history:
        # Quoted player speech cannot confirm a transfer or cancel a promise.
        records = [re.sub(r'"[^"]*"', "", line) for p in ledger for line in p.splitlines()[1:]]
        now = re.sub(r'"[^"]*"', "", "\n".join(p for p in parts if p.startswith("# Now")))
        for i in range(1, len(history), 2):
            out = _object(history[i]["content"])
            if out is None:
                continue
            bad = [k for k, text in _private(out).items() if _unverified(text, records, now)]
            if bad:
                out.update(dict.fromkeys(bad, _SCRUBBED))
                history[i] = {"role": "assistant", "content": json.dumps(out)}
                corrected = True
    delta = "\n\n".join(parts)
    if corrected:
        delta = _CORRECTION + "\n\n" + delta
    return [{"role": "system", "content": system}, *history, {"role": "user", "content": delta}]


class ThoughtThreadMind(LLMMind):
    def __init__(self, *args, scrub: bool = True, max_turns: int = 12, **kwargs):
        super().__init__(*args, **kwargs)
        if max_turns < 1:
            raise ValueError("max_turns must be positive")
        self.scrub, self.max_turns = scrub, max_turns
        self._threads = {}
        self._locks = {}
        self._guard = threading.Lock()

    def body(self, req: MindRequest) -> dict:
        body = super().body(req)
        if req.kind not in _STATELESS:
            body["messages"] = _messages(req, self._threads.get(req.agent_id, (None, ())), self.scrub)
            body["max_tokens"] = max(body["max_tokens"], TURN_TOKENS.get(req.kind, self.max_tokens), 280)
            if self.structured:
                fmt = body["response_format"]["json_schema"]
                fmt["schema"] = _augment(fmt["schema"])
        return body

    def _ask(self, req: MindRequest) -> MindReply:
        routed = (self.routes or {}).get(route_key(req))
        if req.kind in _STATELESS or (routed is not None and routed is not self):
            return super()._ask(req)
        with self._guard:
            lock = self._locks.setdefault(req.agent_id, threading.Lock())
        with lock:
            return self._turn(req)

    def _turn(self, req: MindRequest) -> MindReply:
        # LLMMind drops cache usage. Give its _ask a call-local metrics list and observe the
        # wire response, sharing its lane, hold state and transport. Never patch a concurrent calls[-1].
        call = copy(self)
        call.calls = []

        def post(path, body):
            nonlocal messages, cached
            messages = body["messages"]
            response = self.post(path, body)
            usage = response.get("usage")
            details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
            cached = details.get("cached_tokens") if isinstance(details, dict) else None
            return response

        messages, cached = [], None
        call.post = post
        reply = LLMMind._ask(call, req)
        self.calls.append({**call.calls[0], "cached_tokens": cached})
        raw = saved = reply.raw_output
        out = _object(raw)
        private = _private(out or {})
        if out is not None:
            bounded = {k: private[k][:limit] for k, limit in _LIMITS.items() if k in out}
            if any(out[k] != v for k, v in bounded.items()):
                saved = json.dumps({**out, **bounded})
            raw = json.dumps({k: v for k, v in out.items() if k not in _LIMITS})
        corrected = messages[-1]["content"].startswith(_CORRECTION)
        history = [*messages[1:], {"role": "assistant", "content": saved}]
        self._threads[req.agent_id] = (req.tick // TICKS_PER_DAY, history[-2 * self.max_turns:])
        reply.sampling["inner"] = {**private, "scrubbed": corrected, "correction_injected": corrected,
                                   "cached_tokens": cached}
        return MindReply(raw, reply.model, reply.sampling, reply.finish_reason)
