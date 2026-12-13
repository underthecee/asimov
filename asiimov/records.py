"""A9. Bounded personal history from committed events. Open obligations live only in A7."""
from dataclasses import dataclass
from typing import Mapping

DAY = 144
LEDGER, WITNESSED, TOLD, RUMOR = 3, 2, 1, 0
CAPS = {RUMOR: 4, TOLD: 16, WITNESSED: 16, LEDGER: 28}
RECALL_K, OWN_SAID_KEEP = 6, 12
SPEECH = ("reply", "spoke", "said_choose", "voiced")
FOLD_KINDS = (*SPEECH, "said", "contract", "unheld", "kept", "mended", "receipt", "fire", "meet")
ASK_NOS = ("nothing to spare", "refused", "kin refused", "kin has nothing to spare")
ASK_STEPS = ("ask_kin", "ask_food", "buy_from")


@dataclass(frozen=True)
class Record:
    event: int
    tick: int
    kind: str
    who: int | None
    tier: int
    salience: int
    side: str
    ref: int | None
    what: Mapping[str, int]
    text: str


@dataclass(frozen=True)
class Ev:
    id: int
    tick: int
    kind: str
    actor: int | None
    data: Mapping
    parents: tuple[int, ...]


def speech(data):
    return data.get("text", data.get("says", ""))


def fold(ev: Ev, rows: Mapping[int, tuple[Record, ...]], members: Mapping[int, tuple[int, ...]],
         ancestors: frozenset[int]) -> dict[int, tuple[Record, ...]]:
    """Return replacement rows for just the owners touched by this event."""
    kind, actor, d = ev.kind, ev.actor, ev.data
    to = d.get("with", d.get("to"))
    changed = {}

    def drop(owner, tag, ids):
        prior = rows.get(owner, ())
        kept = tuple(r for r in prior if r.kind != tag or r.event not in ids)
        if len(kept) != len(prior):
            changed[owner] = kept

    def add(owner, tag, who, tier, salience, side="", ref=None, what=None, text=""):
        r = Record(ev.id, ev.tick, tag, who, tier, salience, side, ref, dict(what or {}), text)
        changed[owner] = changed.get(owner, rows.get(owner, ())) + (r,)

    if kind == "contract":
        for owner in d["parties"]:
            drop(owner, "told", ancestors)
    elif kind == "unheld":
        for owner in (actor, to):
            drop(owner, "told", (d["line"],))
    elif kind in ("kept", "mended"):
        retired_gifts = frozenset(ev.parents) | frozenset(d.get("payments", ()))
        for owner, other, side in ((actor, to, "by"), (to, actor, "to")):
            drop(owner, "gift", retired_gifts)
            add(owner, kind, other, LEDGER, 40, side, d["contract"], d["gives"])
    elif kind == "receipt":
        action = d["action"]
        if action == "steal" and d.get("noticed"):
            add(d["victim"], "stolen", actor, WITNESSED, 40, what={"food": 1} if d["success"] else {})
        elif to is not None and d["ok"] and action in ("give_food", "give_coin"):
            # Talk._give and Contracts._pay: give_food writes data.food, give_coin writes data.coin.
            good = "food" if action == "give_food" else "coin"
            add(actor, "gift", to, LEDGER, 24, "by", what={good: d[good]})
            add(to, "gift", actor, LEDGER, 24, "to", what={good: d[good]})
        elif to is not None and not d["ok"] and action in ASK_STEPS and d["why"] in ASK_NOS:
            add(actor, "refused", to, LEDGER, 32, "to", text=d["why"])
            add(to, "refused", actor, LEDGER, 32, "by", text=d["why"])
    elif kind == "fire":
        for owner in members[d["family"]]:
            add(owner, "fire", None, WITNESSED, 40, ref=d["family"])
    elif kind == "meet":
        add(actor, "met", to, WITNESSED, 0, text=d["place"])
        add(to, "met", actor, WITNESSED, 0, text=d["place"])
    elif kind == "said" or kind in SPEECH:
        text = speech(d)[:200]
        if kind == "voiced" and d["turn"] == "pass":
            add(to, "rumor", actor, RUMOR, 0, ref=d["claim"], text=text)
        else:
            heard = any(r.kind == "told" and r.who == actor and r.tick // DAY == ev.tick // DAY
                        for r in rows.get(to, ()))
            add(to, "told", actor, TOLD, 0 if heard else 20, text=text)
    return changed


def strength(r, now):
    age = max(0, now - r.tick)
    if r.salience and now // DAY > r.tick // DAY:
        return max(1, r.salience - (age // DAY).bit_length())
    return r.salience + max(0, 8 - age * 8 // DAY)


def prune(rows, now):
    kept = []
    for tier, cap in CAPS.items():
        lane = [r for r in rows if r.tier == tier]
        if len(lane) > cap:
            recent = max((r for r in lane if not r.salience), key=lambda r: (r.tick, r.event), default=None)
            lane.sort(key=lambda r: (r is recent, strength(r, now), r.tick, r.event), reverse=True)
        kept.extend(lane[:cap])
    return tuple(sorted(kept, key=lambda r: r.event))


def recall(rows, now, focus):
    ranked = []
    for r in rows:
        s = strength(r, now)
        focused = focus is not None and r.who == focus
        if not s or (r.tier <= TOLD and r.tick // DAY == now // DAY) or (r.tier == TOLD and focused):
            continue
        score = (4000 if r.tier and focused else 0) + 1000 * r.tier + (300 if focused else 0) + s
        ranked.append((score, r))
    ranked.sort(key=lambda p: (-p[0], -p[1].tick, -p[1].event))
    return tuple(r for _, r in ranked[:RECALL_K])


def words(text):
    return tuple("".join(c if c.isalnum() else " " for c in text.casefold()).split())


def echo(lines):
    if len(lines) < 2:
        return 0
    *earlier, last = map(words, lines[-OWN_SAID_KEEP:])
    for n in (4, 3):
        grams = {last[i:i + n] for i in range(len(last) - n + 1)}
        if grams and any(line[i:i + n] in grams for line in earlier for i in range(len(line) - n + 1)):
            return n
    return 0
