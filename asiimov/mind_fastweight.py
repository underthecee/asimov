"""Associative memory for LLMMind. Only the mind's wire prompt changes."""
import hashlib
import json
import re
import threading
from copy import copy
from typing import NamedTuple

from .llm import LLMMind, READING_KINDS, route_key
from .minds import MindReply, MindRequest
from .sim import TICKS_PER_DAY


_GREETING = re.compile(r"(hi|hello|hey|good (morning|day))[!. ]*", re.I)
_MOOD_LINE = re.compile(r"^You feel [^.]+\.$", re.I)
_NEUTRAL_FEEL = re.compile(r"no strong feeling about them.*no reason yet to trust", re.I)
_SELF_QUOTE = re.compile(r"^(?:I:|I told |I said )", re.I)
_CONTENT_STOP = frozenset({
    "what", "that", "this", "with", "from", "have", "been", "your", "about", "there", "they", "them",
    "were", "when", "then", "than", "into", "just", "some", "more", "very", "also", "still", "here",
    "does", "did", "dont", "cant", "wont", "you", "and", "the", "for", "are", "but", "not", "all",
    "can", "had", "her", "was", "one", "our", "out", "day", "days", "ago", "today", "yesterday",
    "tomorrow", "morning", "evening", "night", "said", "told", "tell", "say", "says", "talk",
    "talked", "between", "remember", "remind", "happened", "going", "how", "who", "why", "will",
    "would", "could", "should", "actually", "ever", "around", "back", "now", "well", "please",
    "thanks", "thank", "hello", "hey",
})
_NAME = r"[A-Z][a-z]+(?: [A-Z][a-z]+)?"
_SPOKEN = re.compile(rf'({_NAME})(?: (?:said|says)(?: to you| to me)?)?[:,]? +"([^"]*)"')
_STAMP = re.compile(r"^(?:(?:day \d+|today|yesterday)[: ]+)?(?:\d\d:\d\d )?", re.I)
_GOOD = re.compile(r"\b(food|coin|wood|tool|hoe|axe|remedy|flower|bread)s?\b", re.I)
_REFUSED = re.compile(r"nothing changed hands|didn't have", re.I)
_ZERO = re.compile(rf"no promise stands|open promises between you and {_NAME}: none|"
                   rf"\bowes? (?:you|them|me|{_NAME}) nothing|\bsettled\b", re.I)
_TRANSFER = re.compile(r"\b(?:owe[sd]?|promised?|gave|handed|paid|lent|borrowed|broke (?:my|their) word)\b", re.I)
_THEIRS = re.compile(r"\b(?:owes|owe me|owe you|promised me|promised you|paid me|paid you|handed me|handed you|lent)\b")
_PARTY = re.compile(rf"\b(?!(?:You|They)\b)({_NAME}) (?:has just |still )?(?:owe[s]?|gave|offered|paid|handed|promised|said|"
                    rf"didn't have|broke|told|settled)\b|"
                    rf"\b(?:owe|promised|gave|handed|paid|find|to|from|with|between you and) ({_NAME})\b")
_TAG = {"ledger": "[ledger]", "refused": "[refused — nothing changed hands]",
        "owe_nothing": "[owe nothing]", "talk": "[talk detail]"}


class _Fact(NamedTuple):
    person: str
    item: str
    polarity: str
    side: str  # debt owed by me / them, gift, or no transfer
    text: str

    def detail(self):
        return (self.polarity == "talk" and not self.side and not _GREETING.fullmatch(self.text)
                and not self.text.startswith(("About ", "Why:")))

    def key(self):
        return _features(self.person + " " + self.text)


def _party(text):
    m = _PARTY.search(text)
    return (m[1] or m[2]) if m else ""


def _fact(text, person, *, talk=False, quote=""):
    """Only unquoted engine outcomes can verify a transfer or revoke one."""
    good = _GOOD.search(text)
    refused = not talk and _REFUSED.search(text)
    if refused and not good and (good := _GOOD.search(quote)):
        text = f"{person} mentioned {good[1]}. Nothing changed hands."
    item = good[1].lower() if good else ""
    if refused:
        return _Fact(person, item, "refused", "gift", text)
    if talk:
        claim = _TRANSFER.search(text) or re.search(r"\bgive\b", text, re.I)
        return _Fact(person, item, "talk", "claim" if claim else "", text[:160])
    side = ""
    if _TRANSFER.search(text):
        if re.search(r"\b(?:gave|handed)\b", text, re.I) and not re.search(r"owed|promised", text):
            side = "given" if re.match(r"(?:I |You )?(?:gave|handed) ", text) else "gift"
        else:
            side = "them" if _THEIRS.search(text) and not text.startswith("I owe you") else "me"
    if _ZERO.search(text) or (re.search(r"\b(?:paid|handed)\b", text) and
                              re.search(r"\b(?:owed|had promised|last of)\b", text) and "still owe" not in text):
        if re.search("no promise stands|open promises|settled", text, re.I):
            side = ""
        return _Fact(person, item, "owe_nothing", side, text)
    return _Fact(person, item, "ledger" if side else "talk", side, text)


def _now(prompt):
    return prompt.rsplit("# Now (", 1)[-1].partition("\n")[2] if "# Now (" in prompt else prompt


def _facts(prompt, view):
    for section in prompt.split("\n\n"):
        head, _, body = section.lstrip().partition("\n")
        if head.startswith("# Now ("):
            speech = _SPOKEN.search(body)
            person = (view.get("life") or {}).get("who_name", "")
            if speech:
                person = speech[1]
                yield _fact(speech[2], person, talk=True)
            # A turn can list several people's balances before the speaker's line.
            plain = re.sub(r'"[^"]*"', "", body)
            for line in re.split(r"(?<=\.)\s+(?!Nothing changed hands)|\n", plain):
                who = _party(line) or person
                if who and (_REFUSED.search(line) or _ZERO.search(line) or
                            re.match(rf"(?:You|{_NAME}) (?:has just |still )?(?:owes?|promised|paid|handed|gave)\b", line)):
                    yield _fact(line, who, quote=speech[2] if speech else "")
            continue
        lately = head.startswith("# Lately with ")
        if not lately and head not in ("# Earlier", "# Today", "# My promises", "# What I've been told", "# How I feel"):
            continue
        person = head.removeprefix("# Lately with ") if lately else ""
        for raw in body.splitlines():
            line = _STAMP.sub("", raw.removeprefix("- ")).strip()
            if not line or line.startswith("And ") and line.endswith(" more."):
                continue
            if head == "# How I feel":
                if _MOOD_LINE.match(line) or _NEUTRAL_FEEL.search(line):
                    continue
                if line.startswith("About "):
                    person = line[6:].partition(":")[0]
            lead, quoted, rest = line.partition('"')
            who = person or _party(lead.rstrip(": ").rsplit(": ", 1)[-1]) or _party(lead)
            if head == "# How I feel":
                yield _fact(line, who, talk=True)
            elif lately:
                if quoted:
                    words, end, _ = rest.partition('"')
                    if end and words.strip() and who:
                        if not _SELF_QUOTE.match(lead.strip()):
                            yield _fact(words.strip(), who, talk=True)
                        continue
                yield _fact(line, who, talk=True)
            elif quoted or head == "# What I've been told":
                # Claims and dialogue are hearsay, even if the quote says "I paid".
                # A refused gift can carry the engine's outcome after its quote.
                words, end, after = rest.partition('"')
                if end and _REFUSED.search(after):
                    yield _fact(who + after, who, quote=words)
                elif end and _SELF_QUOTE.match(lead.strip()):
                    continue
                elif end and words.strip() and who and (head in ("# Today", "# Earlier") or (
                        head == "# What I've been told" and re.search(r"\bsaid to me:\s*$", lead))):
                    yield _fact(words.strip(), who, talk=True)
                else:
                    yield _fact(line, who, talk=True)
            else:
                yield _fact(line, who)


def _content_words(text, exclude=()):
    return {w for w in re.findall(r"[a-z]{3,}", text.casefold()) if w not in _CONTENT_STOP and w not in exclude}


def _features(text):
    """Signed feature hashing. Each coordinate is in {-1, 0, 1}."""
    x = {}
    for word in re.findall(r"\w+", text.casefold()):
        b = hashlib.blake2b(word.encode(), digest_size=1).digest()[0]
        i = b % 64
        x[i] = x.get(i, 0) + (1 if b & 64 else -1)
    return {i: 1 if v > 0 else -1 for i, v in x.items() if v}


def _dot(x, y):
    return sum(v * y.get(i, 0) for i, v in x.items())


def _strength(fact, trace, tick):
    seen, weight, _ = trace
    days = max(0, tick // TICKS_PER_DAY - seen // TICKS_PER_DAY)
    return weight >> (days // 2 if fact.detail() else days)


def _read(slots, tick, cue):
    """W = sum(weight * x x^T). Apply W without materializing 4096 entries.
    Deleting a factor subtracts exactly its contribution, including after decay.
    """
    y = {}
    for fact, trace in slots.items():
        x = trace[2]
        scale = _strength(fact, trace, tick) * _dot(x, cue)
        for i, value in x.items():
            y[i] = y.get(i, 0) + scale * value
    return y


def _rows(slots):
    return [[*fact, seen, weight] for fact, (seen, weight, _) in slots.items()]


def _size(slots):
    return len(json.dumps(_rows(slots)))  # ensure_ascii, so characters == bytes


class FastWeightMemory:
    """Per-villager bounded rank-one factors. The lock never spans network I/O."""

    def __init__(self, max_slots=64, enable_unlearn=True):
        if not 1 <= max_slots <= 64:
            raise ValueError("max_slots must be between 1 and 64")
        self.max_slots = max_slots
        self.enable_unlearn = enable_unlearn
        self._agents = {}
        self._lock = threading.RLock()

    def snapshot(self) -> dict:
        with self._lock:
            return {"max_slots": self.max_slots, "enable_unlearn": self.enable_unlearn,
                    "agents": {str(i): _rows(s) for i, s in sorted(self._agents.items())}}

    def restore(self, data: dict):
        with self._lock:
            self.max_slots = data["max_slots"]
            self.enable_unlearn = data["enable_unlearn"]
            self._agents = {}
            for i, rows in data["agents"].items():
                slots = self._agents[int(i)] = {}
                for *fields, seen, weight in rows:
                    fact = _Fact(*fields)
                    slots[fact] = (seen, weight, fact.key())

    def unlearn(self, agent_id, person=None, item=None, reason="") -> int:
        """Remove matching positive transfers, never unrelated conversation."""
        with self._lock:
            slots = self._agents.get(agent_id, {})
            remove = [f for f in slots if f.side and f.polarity in ("ledger", "talk")
                      and (person is None or f.person.casefold() == person.casefold())
                      and (item is None or f.item == item.casefold())
                      and (reason not in ("me", "them", "gift") or f.side in (reason, "claim"))
                      and (reason != "debt" or f.side in ("me", "them", "claim"))]
            for f in remove:
                del slots[f]
            return len(remove)

    def observe_prompt(self, agent_id, tick, prompt, view) -> int:
        with self._lock:
            slots = self._agents.setdefault(agent_id, {})
            removed = 0
            for fact in _facts(prompt, view):
                # A later retelling cannot reinstate a claim the ledger already cleared.
                if self.enable_unlearn and fact.side == "claim" and fact.person and any(
                        f.polarity in ("refused", "owe_nothing") and f.person == fact.person
                        and (not f.item or f.item == fact.item) for f in slots):
                    continue
                negative = fact.polarity == "owe_nothing" or (fact.polarity == "refused" and fact.item)
                if self.enable_unlearn and fact.person and negative:
                    removed += self.unlearn(agent_id, fact.person, fact.item or None, fact.side or "debt")
                old = slots.get(fact)
                if old and old[0] >= tick:
                    continue
                x = fact.key()
                # Normalize x^T W x so an isolated identical trace reads its weight.
                familiarity = abs(_dot(x, _read(slots, tick, x))) // max(1, len(x) * len(x))
                base = 32
                if fact.polarity == "talk":
                    base = 12 if fact.side else 20 if fact.detail() else 2
                delta = base * 16 // (16 + familiarity)
                weight = min(base * 2, (_strength(fact, old, tick) if old else 0) + delta)
                slots[fact] = (tick, max(1, weight), x)
                if len(slots) > self.max_slots:
                    self._evict(slots, tick)
            while _size(slots) > 8000:
                self._evict(slots, tick)
            return removed

    @staticmethod
    def _evict(slots, tick):
        # Keep a small reserve of distinct conversations amid frequent ledger updates.
        details = {f for f in slots if f.detail()}
        candidates = slots
        if len(details) <= 12 and len(details) < len(slots):
            candidates = (f for f in slots if f not in details)
        del slots[min(candidates, key=lambda f: (_strength(f, slots[f], tick), slots[f][0]))]

    def recall(self, agent_id, tick, prompt, k=8) -> list[dict]:
        now = _now(prompt)
        speech = _SPOKEN.search(now)
        speaker = speech[1] if speech else _party(now)
        query_text = speech[2] if speech else now
        speaker_words = set(re.findall(r"[a-z]{3,}", speaker.casefold()))
        qwords = _content_words(query_text, speaker_words)
        cue = _features(speaker + " " + query_text)
        with self._lock:
            slots = self._agents.get(agent_id, {})
            y = _read(slots, tick, cue)
            hits = []
            for fact, trace in slots.items():
                x = trace[2]
                overlap = len(qwords & _content_words(fact.text, speaker_words))
                # Normalize overlap so long notes don't win on hash collisions.
                score = (128 if speaker and speaker == fact.person else 0) + 128 * _dot(x, cue) // max(1, len(x), len(cue))
                score += 96 * min(4, overlap) + _dot(x, y) // max(1, len(x) * len(cue)) + _strength(fact, trace, tick)
                if speech and fact.polarity == "talk" and fact.text == speech[2][:160] and trace[0] == tick and len(slots) > 1:
                    score -= 1024
                hits.append({**fact._asdict(), "tag": _TAG[fact.polarity], "score": score, "tick": trace[0]})
            return sorted(hits, key=lambda h: (-h["score"], -h["tick"]))[:max(0, k)]

    def prepare(self, req, k):
        with self._lock:
            removed = self.observe_prompt(req.agent_id, req.tick, req.prompt, req.view)
            hits = self.recall(req.agent_id, req.tick, req.prompt, k)
            slots = self._agents[req.agent_id]
            return hits, {"slots": len(slots), "bytes": _size(slots), "recall_k": len(hits),
                          "top_scores": [h["score"] for h in hits], "unlearned": removed}


def _messages(prompt, hits):
    parts = prompt.split("\n\n")
    messages = []
    if len(parts) >= 3 and parts[0].startswith("# How you act\n") and parts[2].startswith("# How you tend to act\n"):
        messages.append({"role": "system", "content": "\n\n".join(parts[1:3])})
        del parts[1:3]
    block = ["# Associative recall (verified)",
             "Past memories you recall from earlier days. [talk detail] is what someone actually said to you in conversation, though spoken claims of debts or gifts never override the current ledger."]
    for h in hits:
        who = h["person"]
        label = f"{who}: " if who and who not in h["text"] else ""
        block.append(f"- {h['tag']} {label}{h['text']}")
    pos = next((i for i, s in enumerate(parts) if s.startswith("# Now (")), len(parts))
    parts.insert(pos, "\n".join(block))
    return [*messages, {"role": "user", "content": "\n\n".join(parts)}]


class FastWeightLLMMind(LLMMind):
    def __init__(self, *args, enable_unlearn: bool = True, top_k: int = 8, max_slots: int = 64, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory = FastWeightMemory(max_slots, enable_unlearn)
        self.top_k = top_k

    def _ask(self, req: MindRequest) -> MindReply:
        if req.kind in (*READING_KINDS, "decide", "hear"):
            return super()._ask(req)
        routed = (self.routes or {}).get(route_key(req))
        if routed is not None and routed is not self:
            return routed._ask(req)

        hits, metrics = self.memory.prepare(req, self.top_k)

        def post(path, body):
            body["messages"] = _messages(req.prompt, hits)
            response = self.post(path, body)
            usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
            metrics["cached_tokens"] = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
            return response

        # Keep the base routing, sampling, lane and shared hold state. A private
        # call list lets concurrent completions attach usage to their own row.
        call = copy(self)
        call.calls = []
        call.post = post
        reply = LLMMind._ask(call, req)
        self.calls.append({**call.calls[0], "cached_tokens": metrics["cached_tokens"]})
        reply.sampling["fastweight"] = metrics
        return reply
