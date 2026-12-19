"""Opt-in episodic recall from the villager's own prompt. No world or model access."""
import json
import re
import threading
from dataclasses import replace
from typing import NamedTuple

from .llm import MemoryLLMMind, route_key
from .sim_base import TICKS_PER_DAY as DAY


# Separate byte allocations prevent even an unlimited stream of reports displacing
# a receipt. Includes pending promotions. Leave room for the JSON envelope.
_BUDGET = {"rumor": 800, "talk": 3000, "witnessed": 2800, "ledger": 5300}
_TRUST = {"rumor": (0, "[rumor: unverified]"), "talk": (1, "[talk detail]"),
          "witnessed": (2, "[witnessed]"), "ledger": (3, "[ledger]")}
_NAME = r"[A-Z][a-z]+ [A-Z][a-z]+"
_SPEECH = re.compile(rf'({_NAME})(?: (?:just )?said to (?:you|me))?: "([^"]*)"')
_STAMP = re.compile(r"^(?:(day (\d+)|today|yesterday):? )?(?:(\d\d):(\d\d) )?", re.I)
_ITEM = re.compile(r"\b(food|coin|tool|wood|remedy|flower|bread|axe|hoe)s?\b", re.I)
_REPORT = re.compile(r"\b(people say|told me|they say|I heard|rumou?rs?|apparently|someone said|claims?)\b", re.I)
_TRANSACTION = re.compile(
    r"\b(owes?|owed|debt|promis\w*|gives?|gave|given|gifts?|paid|pay\w*|handed|lent|borrow\w*|"
    r"settled|refused|changed hands|loans?|ledger|receipt|coins?|witnessed)\b", re.I)
_BREACH = re.compile(r"broke (?:my|their) word|didn't (?:hand|come|go)|not handed|and did not|breach")
_SHIFT = re.compile(r"you (?:don't trust|trust them\.|are close to|dislike)", re.I)
_BALANCES = ("debt", "owe_nothing", "partial")
_UPDATES = (*_BALANCES, "settled")
# The engine's own trade notes (sim_economy, sim_choose, sim_talk): the seller's "sold N good to NAME for C coin" and
# the buyer's "got (or bought) N good from NAME for C coin". Each side is a ledger fact like a gift or a payment.
_SALE = re.compile(rf"(?:I )?sold (.+?) to ({_NAME}) for (\d+) coin")
_PURCHASE = re.compile(rf"(?:I )?(?:got|bought) (.+?) from ({_NAME}) for (\d+) coin")
_STOP = set("the this that your with from have about them here there what when where will today "
            "hello morning evening good again just said people they still please bring".split())


def _terms(text):
    return set(re.findall(r"[^\W\d_]{4,}", text.casefold())) - _STOP


class _Trace(NamedTuple):
    tick: int
    source: str
    person: str
    text: str
    polarity: str = ""
    side: str = ""
    salience: int = 0

    def item(self):
        match = _ITEM.search(self.text)
        return match[1].lower() if match else ""

    def strength(self, now):
        # Promotion is lazy on the first call of a new day (wants has no dawn
        # request). No second copy of a landmark or per-tick decay bookkeeping.
        age = max(0, now - self.tick)
        if self.salience and now // DAY > self.tick // DAY:
            return max(1, self.salience - (age // DAY).bit_length())
        return self.salience + max(0, 8 - age * 8 // DAY)

    def key(self):
        if self.polarity in ("feeling", "owe_nothing") or self.source == "rumor":
            return self.source, self.person, self.polarity, self.side
        # Collapse punctuation, counts and numeric variations of chatter only.
        if self.source == "talk":
            return self.source, self.person, tuple(re.findall(r"[^\W\d_]+", self.text.casefold()))
        return self.source, self.person, self.text


def _speech(tick, who, words, report=False):
    # Speech alone can never establish *or cancel* a transfer. Don't repeat
    # financial assertions even when nobody has yet shown this mind a balance.
    if not words or _TRANSACTION.search(words):
        return
    source = "rumor" if report or _REPORT.search(words) else "talk"
    yield _Trace(tick, source, who, words[:160])


def _balance(tick, line, speaker):
    if m := re.fullmatch(rf"Open promises between you and ({_NAME}): none\.", line):
        return _Trace(tick, "ledger", m[1], line, "owe_nothing", "both", 20)
    if speaker and line.startswith("No promise stands between you and them"):
        return _Trace(tick, "ledger", speaker, line, "owe_nothing", "both", 20)
    if m := re.match(rf"(?:You|I) (?:owe|promised(?: to come and find)?|broke my word to) ({_NAME})\b", line):
        side = "me"
    elif m := re.match(rf"({_NAME}) (?:owes|promised(?: to come and find)?) (?:you|me)\b", line):
        side = "them"
    else:
        return None
    zero = re.search(r"\bnothing\b", line)
    return _Trace(tick, "ledger", m[1], line, "owe_nothing" if zero else "debt", side, 20 if zero else 32)


def _receipt(tick, line):
    # Salience 32, as an open debt or a refused offer: above a gift (24) and a "nothing is owed" snapshot (20). Before,
    # a sale fell through to _witnessed (salience 0) and such snapshots buried it (E154: Vonene re-offered the hoe).
    if m := _SALE.match(line):
        return _Trace(tick, "ledger", m[2], line, "sale", "me", 32)
    if m := _PURCHASE.match(line):
        return _Trace(tick, "ledger", m[2], line, "purchase", "them", 32)
    if m := re.match(rf"({_NAME}) (?:has just )?(gave|offered|paid|handed) (?:you|me)\b", line):
        who, verb, side = m[1], m[2], "them"
    elif m := re.match(rf"(?:I )?(paid|handed|gave) (?:.*? to )?({_NAME})\b", line):
        who, verb, side = m[2], m[1], "me"
    else:
        return None
    if verb == "offered":
        if "nothing changed hands" in line.lower():
            return _Trace(tick, "ledger", who, line, "refused", side, 32)
        return None
    if "toward" in line:
        return _Trace(tick, "ledger", who, line, "partial", side, 28)
    if verb == "paid" or "owed" in line or "had promised" in line:
        return _Trace(tick, "ledger", who, line, "settled", side, 40)
    return _Trace(tick, "ledger", who, line, "gift", side, 24)


def _dated(raw, tick):
    line = raw.removeprefix("- ")
    stamp = _STAMP.match(line)
    day = int(stamp[2]) - 1 if stamp[2] else tick // DAY - ((stamp[1] or "").lower() == "yesterday")
    if stamp[3]:
        at = day * DAY + int(stamp[3]) * 6 + int(stamp[4]) // 10
    else:
        at = day * DAY if stamp[1] else tick
    return max(0, min(at, tick)), line[stamp.end():]


def _witnessed(at, line):
    """Build a low-trust firsthand observation trace, tagging salient breaches or crises."""
    name = re.search(_NAME, line)
    important = _BREACH.search(line) or re.search(
        r"\b(fire|burned|robbed|stole|mended|settled|had promised, late)\b", line)
    return _Trace(at, "witnessed", name[0] if name else "", line[:180], salience=40 if important else 0)


def _observations(prompt, tick, view):
    for section in re.split(r"\n\n+", prompt.lstrip("\n")):
        head, _, body = section.partition("\n")
        if head in ("# Now (answer)", "# Now (turn)"):
            speech = _SPEECH.search(body)
            speaker = speech[1] if speech else (view.get("life") or {}).get("who_name", "")
            if speech:
                yield from _speech(tick, speaker, speech[2])
            # Only engine text outside quotes. Stop before any unmatched quote.
            plain = re.sub(r'"[^"]*"', "", body).partition('"')[0]
            for line in re.split(r"(?<=\.) +(?!Nothing changed hands)|\n", plain):
                if fact := _balance(tick, line, speaker) or _receipt(tick, line):
                    yield fact
                elif speaker and line.endswith("Nothing changed hands."):
                    yield _Trace(tick, "ledger", speaker, "Nothing changed hands.", "refused", "them", 32)
            continue
        lately = head.startswith("# Lately with ")
        if not lately and head not in ("# Earlier", "# Today", "# My promises", "# What I've been told", "# How I feel"):
            continue
        for raw in body.splitlines():
            at, line = _dated(raw, tick)
            if head == "# How I feel":
                if m := re.match(rf"About ({_NAME}): ", line):
                    yield _Trace(at, "witnessed", m[1], line, "feeling", "", 32 if _SHIFT.search(line) else 0)
            elif head == "# My promises":
                if '"' not in line and (fact := _balance(at, line, "")):
                    yield fact
            elif _REPORT.search(line.partition('"')[0]):
                yield from _speech(at, "", line, report=True)
            elif head == "# What I've been told":
                # Hop-0 lines without a relay prefix are firsthand to this villager:
                # preserve direct talks as talk and firsthand receipts/actions rather
                # than downgrading them to [rumor: unverified].
                m = _SPEECH.match(line)
                if m and m[0].startswith(m[1] + " said to me:") and "nothing changed hands" in line[m.end():]:
                    yield _Trace(at, "ledger", m[1], m[1] + " offered a gift" + line[m.end():], "refused", "them", 32)
                elif m:
                    yield from _speech(at, m[1], m[2], report=False)
                elif fact := _receipt(at, line):
                    yield fact
                elif "nothing now" in line and (fact := _balance(at, line.partition(";")[0], "")):
                    yield fact
                elif re.search(r"^(?:I\b)|\b(?:me|my)\b", line.partition('"')[0]):
                    yield _witnessed(at, line)
                else:
                    yield from _speech(at, "", line, report=True)
            elif lately or '"' in line:
                if m := _SPEECH.match(line):
                    yield from _speech(at, m[1], m[2])
                elif m := re.fullmatch(rf'I(?: said to ({_NAME}))?: "([^"]*)"', line):
                    yield from _speech(at, m[1] or head.removeprefix("# Lately with "), "I said: " + m[2])
            elif fact := _receipt(at, line):
                yield fact
            elif "nothing now" in line and (fact := _balance(at, line.partition(";")[0], "")):
                yield fact
            elif line:
                yield _witnessed(at, line)


def _size(rows):
    return len(json.dumps(list(rows)))  # ensure_ascii=True, including non-BMP escapes


def _prune(rows, tick):
    # Within each source reserve the latest ordinary turn, then keep the
    # strongest candidates and landmarks. One escaped row plus ", " costs
    # exactly len(json.dumps([row])) in a nonempty JSON array.
    for source, budget in _BUDGET.items():
        lane = [r for r in rows.values() if r.source == source]
        if _size(lane) <= budget:
            continue
        recent = max((r for r in lane if not r.salience), key=lambda r: r.tick, default=None)
        for r in sorted(lane, key=lambda r: (r is recent, r.strength(tick), r.tick), reverse=True):
            size = _size([r])
            if size > budget:
                del rows[r.key()]
            else:
                budget -= size


def _supersedes(r, old):
    # A repeated # Earlier note must never clear a newer balance. Several
    # open clauses can be stated together on the same side of one ledger.
    if old.person != r.person or old.tick > r.tick or old.polarity not in _BALANCES:
        return False
    if old.side != r.side and "both" not in (old.side, r.side):
        return False
    if old.item() and r.item() and old.item() != r.item():
        return False
    return not (old.tick == r.tick and old.polarity == r.polarity == "debt")


class ConsolidatedMemory:
    """Bounded per-agent memory. The complete persisted state is snapshot()['agents'][id]."""

    def __init__(self):
        self._agents = {}
        self._lock = threading.RLock()

    def fork(self, i):
        with self._lock:
            local = type(self)()
            local._agents[i] = self._agents.get(i, {}).copy()
            return local

    def snapshot(self):
        with self._lock:
            return {"agents": {str(i): [list(r) for r in rows.values()] for i, rows in sorted(self._agents.items())}}

    def restore(self, data):
        with self._lock:
            self._agents = {int(i): {r.key(): r for r in map(_Trace._make, rows)}
                            for i, rows in data["agents"].items()}

    def unlearn(self, agent_id, person=None, item=None, reason=""):
        """Hard delete matching traces, optionally restricted to a polarity or debt direction."""
        with self._lock:
            rows = self._agents.get(agent_id, {})
            keys = [k for k, r in rows.items()
                    if (not person or r.person.casefold() == person.casefold())
                    and (not item or r.item() == item.casefold())
                    and (not reason or r.polarity == reason or reason == r.side and r.polarity == "debt")]
            for key in keys:
                del rows[key]
            return len(keys)

    def observe_prompt(self, agent_id, tick, prompt, view):
        with self._lock:
            rows = self._agents.setdefault(agent_id, {})
            for key, old in list(rows.items()):
                if not old.strength(tick):
                    del rows[key]
            removed = 0
            for r in _observations(prompt, tick, view):
                if not r.strength(tick) and r.source != "talk":
                    continue
                key = r.key()
                old = rows.get(key)
                if old and (old.tick >= r.tick or old.text == r.text and old.salience and r.source != "ledger"):
                    continue
                if r.polarity in _UPDATES:
                    if any(prev.tick > r.tick and prev.polarity in _UPDATES
                           and _supersedes(prev, r) for prev in rows.values()):
                        continue
                    for other, prev in list(rows.items()):
                        if other != key and _supersedes(r, prev):
                            del rows[other]
                            removed += 1
                if r.polarity == "owe_nothing":
                    # One "nothing is owed" snapshot a person, the latest, whichever way it was worded: stale
                    # copies only filled recall slots. What r cleared above stays cleared.
                    stale = [other for other, prev in rows.items()
                             if other != key and prev.polarity == "owe_nothing" and prev.person == r.person]
                    if any(rows[other].tick >= r.tick for other in stale):
                        continue
                    for other in stale:
                        del rows[other]
                        removed += 1
                if r.source == "talk":
                    words = _terms(r.text)
                    for prev in rows.values():
                        if prev.source == "talk":
                            words -= _terms(prev.text)
                    if len(words) >= 2 or words and re.search(r"\s[A-Z][a-z]{3,}", r.text):
                        r = r._replace(salience=20 + min(8, len(words)))
                if r.polarity == "gift" and old and old.salience:
                    continue  # retain the first receipt, with its original time
                if r.polarity == "gift" and r.item() and any(
                        p.polarity == "gift" and p.person == r.person and p.side == r.side and p.item() == r.item()
                        for p in rows.values()):
                    r = r._replace(salience=0)
                if r.strength(tick):
                    rows[key] = r
            _prune(rows, tick)
            return removed

    def recall(self, agent_id, tick, prompt, k=6, focus=None):
        """The k strongest hits (k None: every candidate, ranked). `focus`: the person the prompt is about, whose
        "nothing is owed" snapshots are left out because "# Now" states that person's current ledger line."""
        now = prompt.rsplit("\n\n# Now (", 1)[-1]
        visible = "\n".join(s for s in re.split(r"\n\n+", prompt.lstrip("\n")) if s.startswith(("# Today\n", "# Now (")))
        speech = _SPEECH.search(now)
        cue = _terms(speech[2] if speech else now)
        with self._lock:
            hits = []
            for r in self._agents.get(agent_id, {}).values():
                strength = r.strength(tick)
                if not strength or r.tick > tick:
                    continue
                if focus and r.polarity == "owe_nothing" and r.person == focus:
                    continue
                needle = r.text.removeprefix("I said: ")
                if r.source in ("talk", "rumor") and visible and needle and needle in visible:
                    continue
                about = bool(r.person and (r.person == speech[1] if speech else r.person in now))
                # A "nothing is owed" snapshot is the engine's template around a name. Its template words matched every
                # turn's "# Now" and outranked sales, and matching a single surname lifted every relative of a person
                # present or named. Match only the full name as a phrase in the speech (or "# Now" when there is no speech).
                if r.polarity == "owe_nothing":
                    hay = speech[2] if speech else now
                    overlap = len(_terms(r.person)) if r.person and re.search(rf"\b{re.escape(r.person)}\b", hay, re.I) else 0
                else:
                    overlap = len(cue & _terms(r.text))
                rank, tag = _TRUST[r.source]
                # Relevant evidence before unrelated history. Rumors never
                # enter that band, even on an exact match to the whole cue.
                relevant = rank > 0 and (about or overlap > 0)
                score = 4000 * relevant + 1000 * rank + 300 * about + 32 * min(12, overlap) + strength
                hits.append({**r._asdict(), "item": r.item(), "tag": tag, "score": score,
                             "tier": "landmark" if r.salience and r.tick // DAY < tick // DAY else "hot"})
            ranked = sorted(hits, key=lambda h: (-h["score"], -h["tick"]))
            return ranked if k is None else ranked[:max(k, 0)]

    def prepare(self, req, k, focus=None):
        with self._lock:
            removed = self.observe_prompt(req.agent_id, req.tick, req.prompt, req.view)
            hits = self.recall(req.agent_id, req.tick, req.prompt, k, focus=focus)
            rows = self._agents[req.agent_id]
            return hits, {"slots": len(rows), "bytes": _size(rows.values()), "recall_k": len(hits),
                          "unlearned": removed}


class ConsolidatedLLMMind(MemoryLLMMind):
    """Change only the local character call. Leave private readings and routing intact."""

    def __init__(self, *args, top_k=6, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory = ConsolidatedMemory()
        self.top_k = top_k

    def _ask(self, req):
        route = (self.routes or {}).get(route_key(req))
        # A bedtime reflection can race the previous living turn. Its own
        # instructions restrict evidence to Today and Earlier (REFLECT_ASK).
        if req.kind not in ("answer", "turn", "dawn", "plan", "deliberate") or (
                route is not None and route is not self):
            return super()._ask(req)
        self._stage_prompt(req)
        hits, metrics = self.memory.prepare(req, self.top_k)
        if hits:
            block = ["# Episodic recall", "Past only. Talk and rumors are unverified. Use the current ledger for debts."]
            for hit in hits:
                who = hit["person"]
                label = f"{who}: " if who and who not in hit["text"] else ""
                block.append(f"- {hit['tag']} Day {hit['tick'] // DAY + 1}: {label}{hit['text']}")
            before, sep, after = req.prompt.rpartition("\n\n# Now (")
            recall = "\n".join(block)
            prompt = before + "\n\n" + recall + sep + after if sep else recall + "\n\n" + after
            req = replace(req, prompt=prompt)
        reply = super()._ask(req)
        reply.sampling["consolidation"] = metrics
        return reply
