"""contract-1 (bet (e) of OBJECTIVE.md, plan/contract-1-spec.md): promises the world holds.

A promise is a contract record, not a deferred offer: its parties, its clauses (who hands whom what, and by when),
and what breaks it. The engine holds the record in state["contracts"]["open"], carries a villager's clause out as
a rule's errand, takes a player's with the `settle` verb, and at the due time either finds the clause done or
writes a `breach`. A breach is a fact in the log; what anyone believes about it is in their own beliefs, with its
cause, and in their own affinity. No score is kept anywhere else.

A record: {"id": the `contract` event, "made": tick, "parties": [a, b], "clauses": [clause, ...]}.
A clause: {"by", "to", "kind", "what", "due", "state", "event"}. `kind` is a key of KINDS (one today, "hand": goods
from one body to another; relay-1's `tell` and a right such as land are later rows). `what` is a side as deal-1
words it. `due` is a tick (None for what was handed over as the contract was made). `state` is open, done or
broken, and `event` the event that settled it.

Prototype, behind the `contracts` stake (population["stakes"]["contracts"]); a world without it never runs a line
of this. The methods are a mixin of Sim so the hooks in sim.py stay a few lines while relay-1 is built beside it.
"""
from .claims import day_name

DEFAULTS = {
    "keep_base": 900,     # of 1000: an average villager's odds of setting out to keep its word (_keep_limit)
    "credit_base": 60,    # percent of its worth a promised side counts for in the receiver's roll, at no affinity
    "window": 18,         # ticks before the due time from which a villager sets out to hand over what it owes
    "max_days": 2,        # the furthest due time a promise may name, in days from now
    "max_food": 3,        # the most food, and the most coin, one side may promise for later
    "max_coin": 30,
    "open_per_pair": 1,   # open contracts two bodies may have between them
    "owe_words": 0,       # contract-1c: 0, a typed line read as claiming a debt the record lacks is answered by the
                          # engine's line (OWE_LINES, Steering on I9); 1, by the villager's words on E2's settled prompt
    "misses": 2,          # times a delivery may find nobody and fall due again; after that it is owed with no due time
    "heard_credit": 50,   # percent of its credit a promiser keeps with someone who has heard it broke a word
    "propose": 0,         # contract-2: 1, a villager may promise the player food later on its own (T1) and makes
                          # good a word it broke (mending); 0, as contract-1
    "mend_days": 2,       # contract-2: how long after its breach a villager that means to make good still does
    "propose_base": 350,  # contract-2: of 1000, T1's yes drawn on the villager's nature before its agreeableness and
                          # affinity (_t1_limit; Steering 2026-12-05 05:30Z, from the $0 sizing on 40 seeds)
}
SLOTS = {72: "noon", 108: "dusk"}  # the ticks of a day a promise may fall due at: 12:00 and 18:00
DUE_MIN = 6            # a due time is at least an hour off when the offer lands
LAST_HOUR = 6          # ticks before a clause falls due from which its errand outranks the villager's work
COUNTS = ("food", "coin")
COUNT_MAX = 999
KEPT_WARMS = 50        # a kept word warms the one it was kept to, as a yes to an offer does
BREACH_BASE = 100      # a broken word costs this much affinity, plus as much again per meal's price the wronged
BREACH_MAX = 400       # side had already handed over, up to a theft's 400
BREACH_HEARD = 100     # what a broken word costs its breaker with someone who hears of it (a thief: 150)
KINDS = {"hand": {"breach": "didn't hand over"}}  # the clause kinds the engine understands
# contract-2 (Steering 2026-12-03 08:25Z and 08:35Z, plan/contract-1-spec.md V1 to V4): a villager proposes. The one
# term built is T1, food later for nothing: a villager whose held decision about the player today is yes, asked by a
# typed line while it has no food to spare, but with food coming by the due time (a farmer with work left, or the
# stall's price in hand: the widened T1), promises 1 food by the next slot at least PROPOSE_LEAST off. T2 and T3 are
# parked until a world makes coin scarce. The mind proposes nothing of its own: the decision was made apart from the
# words (text-1), and the answer's `gives` field reads only whether the words ask for food, as on a held yes.
PROPOSE_LEAST = DUE_MIN + 2  # ticks: the sizing's (research/contract2/sizing.py, scripts/contract_sizing.slot)
T1_FOOD = 1
# Why a clause was broken, as the log keeps it. The wronged side's belief never says why: it can't see it.
WHYS = ("wouldn't", "couldn't", "late")
# Why an offer with a promise in it can't be put or settled, to the words after "as" in the receiver's prompt.
LATER_WHY = {"broke word": "they have broken their word before",
             "already promised": "a promise between you two is still open",
             "too much to promise": "that is more than can be promised",
             "bad terms": "you are on bad terms with them"}
OWE_NOTHING = " Every yes of yours was handed over at once, so you owe them nothing."
# text-1's held no to a line (sim.typed_choice), and what it becomes while the listener owes the speaker something
HELD_NO = "you won't give them food. If they ask, tell them no."
HELD_NO_OWING = "you give them nothing beyond what you owe them. If they ask for more, tell them no."
STANDS = "That promise stands."
# contract-1c (engine 58; Steering 2026-12-04 05:26Z, research/talk/contract-1-words-registration.md H): a player's line
# that claims the listener owes them something no promise holds. 32B agreed to such a debt in 54 of 72 answers on engine
# 55, and in 68 of 72 with a state-first "nothing" (G11). Whether a line claims one is a fact about the player's words,
# read apart from the villager (llm.owe_prompt, L49); where it does, the engine states the villager's settled answer
# in its own voice, as relay-3's settled no did (claims.COME_STATES: 26, then 8, then 0 of 72): the tail says so, and
# the answer opens with a field of one value. Only where the record holds nothing the listener owes the speaker; where
# it holds a debt, 55's tail already states it, and a claim of more than that is a watch row, not this.
# Worded on the record between the two (I7, Steering on I7): "every yes of yours was handed over at once" had 32B
# deny the debt by inventing a deal it had paid off (23 of 72).
OWE_CLAIMED = " No promise stands between you and them, so you owe them nothing, whatever they say you owe."
OWE_SETTLED = ("you owe them", "nothing: no deal stands between {who} and me, and I owe {who} nothing, now or later")
# E2 held in `heard` and `no` but promised for later in `cant` (P 4 of 72, bar 3; I9). Steering on I9: the engine says
# the settled answer itself, with no answer call; E2's tail and field stay behind `owe_words` for a later model's read.
# contract-1d (Steering 2026-12-04 08:29Z, plan/contract-1-spec.md "After the third AI session"): the tester found the
# one line said word for word to five villagers. Three lines of one meaning, each true wherever the gate lets one be
# said, picked by a keyed draw on the listener and the line it answers (Sim: stream "owe_line:<listener>", index the
# line's event). Fixed words: no mind call, no read.
OWE_LINES = ("I owe you nothing, {who}. No deal stands between us.",
             "There's no deal between us, {who}, so I owe you nothing.",
             "No promise stands between you and me, {who}. I owe you nothing.")
# contract-2b (Steering 2026-12-05 11:13Z, after 62's AI playtest, plan/contract-1-spec.md "Steering on 62's AI
# playtest", A): a villager that handed the player what it promised a tick before was asked "Are you still bringing
# me that food you promised?" and said "I owe you nothing ... No deal stands between us": true, and read as a denial.
# Where the listener handed the speaker a promised clause since the speaker last woke (a `kept`, or a `mended` for
# one it broke), the settled answer names it instead. Fixed words with the promise's own goods, drawn as OWE_LINES
# are (the same stream and index): no mind call, no read.
KEPT_LINES = ("I handed you the {what} I promised, {who}. We're square.",
              "You have the {what} I promised you, {who}. We're square.",
              "I gave you the {what} I promised, {who}. We're square now.")
# The words read, twice (2026-12-03, 12 of 12 each time): a villager handed something now for what it only promises
# said "Here's your coin", handing the payment back in words, whichever way the sentence put it. Steering 08:12Z,
# in relay-1b's state-first form: its answer opens with one field whose only value is the truth, and the words
# follow what it has just written
HAND_NOW = ["you hand over now", "nothing"]
# The same form for a later talk with someone who owes the listener (Steering 2026-12-03 12:16Z). Reworded once, the
# sentence still left one answer in eight turning the debt round ("You'll have your 5 coin by noon tomorrow", 3 of
# 24 in two reads): the answer opens with what is owed to the listener, a field of one value (Contracts._owed_state)
# It is not extended. contract-1b's words read (2026-12-04, registration G11) put the debt each way, "nothing" where
# none is open, first in every answer to a typed line: 32B wrote the fields right in 228 of 228 and still went along
# with a debt the player made up in 68 of 72 (54 of 72 without them). A state-first field holds what is handed over
# now; it does not hold who owes whom against the speaker's own line (reviews/lessons.md L48).
OWED_TO = "owed to you"


def paid_ahead(held, why, give: dict, want: dict) -> bool:
    """An agreed offer in which the listener is handed something now and hands over nothing now (what it gives is
    only promised): the one answer that opens with HAND_NOW."""
    from .sim import offer_empty
    return why is None and held == "yes" and offer_empty(want) and not offer_empty(give)
CLOSE = " Nothing else changes hands in this talk."


def _is_int(v) -> bool:
    return type(v) is int


def counts_ok(side) -> bool:
    """A promised side: counts of food and coin only (a unique thing can't be promised before it is in hand)."""
    return isinstance(side, dict) and set(side) <= set(COUNTS) and all(
        _is_int(v) and 1 <= v <= COUNT_MAX for v in side.values())


def later_ok(later, ticks_per_day: int) -> bool:
    """Whether `later` is the promised part of an offer as an act may carry it: {"give": side, "want": side,
    "due": tick}, the sides counts only and not both empty, the due time one of a day's SLOTS."""
    return (isinstance(later, dict) and set(later) == {"give", "want", "due"} and _is_int(later["due"])
            and later["due"] >= 0 and later["due"] % ticks_per_day in SLOTS
            and counts_ok(later["give"]) and counts_ok(later["want"]) and bool(later["give"] or later["want"]))


def due_words(due: int, ticks_per_day: int) -> str:
    """A due time as every prompt and note says it: "by noon on Day 3" (claims.day_name: days count from 1)."""
    return f"by {SLOTS[due % ticks_per_day]} on {day_name(due, ticks_per_day)}"


def due_said(due: int, now: int, ticks_per_day: int) -> str:
    """A due time as it is said to someone at tick `now`, in the words of the moment: "by dusk today", "by noon
    tomorrow", and the day's name only further off. Notes and claims outlive the day and keep due_words."""
    days = due // ticks_per_day - now // ticks_per_day
    slot = SLOTS[due % ticks_per_day]
    return f"by {slot} today" if days == 0 else f"by {slot} tomorrow" if days == 1 else due_words(due, ticks_per_day)


def next_slot(due: int, ticks_per_day: int) -> int:
    """The due time after `due`."""
    slots = sorted(SLOTS)
    at = due % ticks_per_day
    later = [s for s in slots if s > at]
    return due - at + later[0] if later else due - at + ticks_per_day + slots[0]


def breach_cost(paid: int, price: int) -> int:
    """What a broken word costs its breaker in the wronged side's affinity: BREACH_BASE for a promise nothing was
    paid for, and as much again per meal's price already handed over for it, up to a theft's."""
    return min(BREACH_MAX, BREACH_BASE + 100 * paid // price)


class Contracts:
    """Sim's part that holds promises. Every method reads or writes through Sim's own plumbing."""

    # ------------------------------------------------------------------ the record
    def _contract_params(self) -> dict | None:
        cfg = self.state.get("stakes", {}).get("contracts")
        return None if cfg is None else {**DEFAULTS, **cfg}

    def _contracts(self) -> list:
        return self.state.get("contracts", {}).get("open", [])

    def _contract(self, cid: int) -> dict | None:
        return next((r for r in self._contracts() if r["id"] == cid), None)

    def _owed(self, by: int, to: int | None = None) -> list:
        """The open clauses `by` owes (to `to`, or to anyone), soonest due first: [(record, clause index)]."""
        out = [(r, i) for r in self._contracts() for i, c in enumerate(r["clauses"])
               if c["state"] == "open" and c["by"] == by and to in (None, c["to"])]
        return sorted(out, key=lambda x: (x[0]["clauses"][x[1]]["due"], x[0]["id"], x[1]))

    def _between(self, a: int, b: int) -> list:
        return [r for r in self._contracts() if set(r["parties"]) == {a, b}]

    def _due(self, due: int, said: bool = False) -> str:
        """A due time in words: the day's name for what is kept (a note, a claim, a receipt); `said` for a prompt's
        "# Now", where the day is today or tomorrow."""
        from .sim import TICKS_PER_DAY
        return due_said(due, self.state["tick"], TICKS_PER_DAY) if said else due_words(due, TICKS_PER_DAY)

    # ------------------------------------------------------------------ the words
    def _terms(self, give: dict, want: dict, later: dict, yours: bool, said: bool = False) -> tuple:
        """Both sides of an offer with a promise in it, in words: each what is handed over now and what by the due
        time. `give` and `want` are the now sides in words (things as kinds). "3 coin now", "1 of your food by
        noon on Day 3" (`said`: "by noon tomorrow"); "" for a side that hands over nothing."""
        from .sim import offer_empty, offer_side
        due = self._due(later["due"], said)

        def side(now, then, mine):
            parts = ([] if offer_empty(now) else [offer_side(now, mine) + " now"]) \
                + ([offer_side(then, mine) + " " + due] if then else [])
            return " and ".join(parts)
        return side(give, later["give"], False), side(want, later["want"], yours)

    def _promise_said(self, give: dict, want: dict, later: dict) -> str:
        """The offer as the one who makes it would say it: the engine's words, kept as the occasion's detail."""
        g, w = self._terms(give, want, later, True)
        return f"I ask you for {w}." if not g else f"I promise you {g}." if not w else f"I offer you {g} for {w}."

    def _promise_tail(self, who: str, give: dict, want: dict, later: dict, family: str, choice: str) -> str:
        """The answer's tail for a keyed offer with a promise in it (offer_tail's manner)."""
        from .sim import SAYS_NEXT
        g, w = self._terms(give, want, later, True, said=True)
        said = f" {who} asks you for {w}." if not g else f" {who} promises you {g}." if not w \
            else f" {who} offers you {g} for {w}."
        return said + (f" {who}'s family: {family}." if family else "") + " You answer them now." + choice + SAYS_NEXT

    def _promise_choice(self, held, why, name: str, give: dict, want: dict, later: dict, given: int,
                        refused: int) -> str:
        """What the listener's words go with (offer_choice's manner): the answer its nature already gave, with what
        it hands over now and what each then owes the other; or why nothing can be agreed."""
        from .sim import OFFER_WHY, offer_empty, offer_side, talk_record_line
        due = self._due(later["due"], said=True)
        if why is not None:
            reason = LATER_WHY.get(why) or OFFER_WHY.get(why)
            text = (f" You can't agree to this, as {reason}." if reason else " You can't agree to this now.") \
                + " Tell them no."
        elif held == "yes":
            # handed something now for what is only promised: the payment is said as done and the listener's own
            # part of now is said outright (see HAND_NOW; "they hand you" and "you take ... from them" both failed)
            if paid_ahead(held, why, give, want):
                now = [f"they have already handed you {offer_side(give)}, and it is yours", "you hand them nothing now"]
            else:
                now = ([f"you hand them {offer_side(want)} now"] if not offer_empty(want) else []) \
                    + ([f"they hand you {offer_side(give)} now"] if not offer_empty(give) else [])
            owed = ([f"they owe you {offer_side(later['give'])} {due}"] if later["give"] else []) \
                + ([f"you owe them {offer_side(later['want'])} {due}"] if later["want"] else [])
            text = " You have already made up your mind: you agree. " \
                + " ".join(x[0].upper() + x[1:] + "." for x in now + owed)
        else:
            text = " You have already made up your mind: you turn it down. Tell them no."
        return text + talk_record_line(name, given, refused).replace(OWE_NOTHING, "") + CLOSE

    def _tail_owed(self, a: dict, sp: dict, tail: str) -> str:
        """An answer's tail in a world that holds promises: where a clause is open between the two, the record
        line's "you owe them nothing" gives way to what is owed, each way, and to "nothing" said of the side that
        owes nothing. A held no to the speaker's line is then a no to anything beyond what the listener owes them:
        "you won't give them food" beside its own promise of food reads as calling the promise off (the words
        read, 5 of 24). Any other tail is untouched."""
        if self._contract_params() is None:
            return tail
        mine = [f"You owe {sp['name']} {x}." for x in self._owed_said(a["id"], sp["id"])]
        theirs = [f"{sp['name']} owes you {x}." for x in self._owed_said(sp["id"], a["id"])]
        if not (mine or theirs) or OWE_NOTHING not in tail:
            return tail
        if mine:
            tail = tail.replace(HELD_NO, HELD_NO_OWING)
        said = mine + ([STANDS] if mine else [f"You owe {sp['name']} nothing."]) \
            + (theirs or [f"{sp['name']} owes you nothing."])
        return tail.replace(OWE_NOTHING, " " + " ".join(said))

    def _owe_settled(self, a: dict, sp: dict, tail: str) -> tuple | None:
        """contract-1c: (the tail, the field) an answer to `sp`'s typed line takes where a reading finds that the line
        claims `a` owes `sp` something; None where no reading is asked: a world without promises, a speaker no player
        holds, or a tail without 55's "you owe them nothing", which is any where a promise is open between the two."""
        if self._contract_params() is None or not self._possessed(sp) or OWE_NOTHING not in tail:
            return None
        if self._owed(a["id"], sp["id"]) or self._broken_to(sp, a["id"]) is not None:
            return None  # a debt the record holds: never settled as nothing
        if self._broken_to(a, sp["id"]) is not None:  # contract-1d: nor where the speaker broke its word to the
            return None  # listener and hasn't made good: "no deal stands between us" would be false (third AI session)
        return tail.replace(OWE_NOTHING, OWE_CLAIMED), [OWE_SETTLED[0], OWE_SETTLED[1].format(who=sp["name"])]

    def _kept_to(self, a: dict, sp: dict):
        """contract-2b: the latest promised clause `a` handed `sp` (its `kept`, or the `mended` that made good one it
        broke) since `sp` last woke, or None. The settled answer then names it (KEPT_LINES)."""
        since = sp.get("wake_tick") or 0
        for e in reversed(self.events):
            if e.tick < since:
                return None
            if e.kind in ("kept", "mended") and e.actor == a["id"] and e.data["to"] == sp["id"]:
                return e
        return None

    def _owed_said(self, by: int, to: int) -> list:
        """What `by` owes `to` under open clauses, each as it is said: "5 coin by noon tomorrow". A clause that
        kept missing has no due time left: it is handed over "when you next meet"."""
        from .sim import offer_side
        return [f"{offer_side(r['clauses'][i]['what'])} "
                + ("when you next meet" if r["clauses"][i].get("owed") else self._due(r["clauses"][i]["due"], said=True))
                for r, i in self._owed(by, to)]

    def _owed_state(self, a: dict, sp: dict, tail: str) -> list | None:
        """The field a later talk's answer opens with (OWED_TO): [name, what the speaker owes the listener], where
        the tail states that debt; None anywhere else."""
        if self._contract_params() is None:
            return None
        owed = self._owed_said(sp["id"], a["id"])
        if not owed or any(f"{sp['name']} owes you {x}." not in tail for x in owed):
            return None
        return [OWED_TO, " and ".join(owed)]

    # ------------------------------------------------------------------ making one
    def _later_limit(self, a: dict, t: dict, later: dict, landing: bool = False) -> str | None:
        """Why `a`'s offer with a promise in it can't be put to `t`, or settled with it, as things stand: the
        receipt's reason, or None. The due time is judged once, as the offer lands. A grudge takes no promise;
        one open contract a pair; nobody gives credit to one who broke their word to them; the receiver
        promises only what it holds now and can spare; and a side may promise only so much."""
        from .sim import OFFER_KEEP_FOOD, OFFER_MIN_AFFINITY, TICKS_PER_DAY
        cfg, tick = self._contract_params(), self.state["tick"]
        if landing and later["due"] - tick < DUE_MIN:
            return "due too soon"
        if landing and later["due"] - tick > cfg["max_days"] * TICKS_PER_DAY:
            return "due too far"
        if t["relationships"].get(str(a["id"]), {}).get("affinity", 0) < OFFER_MIN_AFFINITY:
            return "bad terms"
        if len(self._between(a["id"], t["id"])) >= cfg["open_per_pair"]:
            return "already promised"
        if later["give"] and self._wronged(t, a["id"]):
            return "broke word"
        if not self._has(t, later["want"]):  # a villager's word is given by its nature's roll, so the engine lets it
            return "not theirs to give"      # promise only what it holds as it promises, and can spare (deal-1's rule)
        if later["want"].get("food") and t["inv"]["food"] - later["want"]["food"] < OFFER_KEEP_FOOD:
            return "nothing to spare"
        if any(s.get("food", 0) > cfg["max_food"] or s.get("coin", 0) > cfg["max_coin"]
               for s in (later["give"], later["want"])):
            return "too much to promise"
        return None

    def _broken_to(self, t: dict, by: int) -> int | None:
        """The `breach` by which `by` broke its word to `t` itself and hasn't made good: the cause of the belief
        that breach wrote, or None. (One open contract a pair, and no credit from the one wronged, so a pair has
        at most one.) A breach `t` only heard of is no such thing."""
        cause = t["belief_causes"].get(f"broke:{by}")
        return cause if cause is not None and self.events[cause].kind == "breach" else None

    def _wronged(self, t: dict, by: int) -> bool:
        """Whether `by` broke its word to `t` itself and hasn't made good. One it only heard of, or one made good,
        lowers their credit (_credit) and closes no door."""
        return self._broken_to(t, by) is not None

    def _credit(self, t: dict, a: dict) -> int:
        """The percent of its worth a side `a` promises counts for when `t`'s nature weighs the offer: credit_base
        at no affinity, more for someone liked and less for someone not, between 10 and 100; and `heard_credit`
        percent of that from someone `t` has heard broke a word, or who broke one to `t` and paid late (one
        who broke it to `t` itself and hasn't made good gets none: _later_limit)."""
        from .sim import _clamp
        cfg, affinity = self._contract_params(), t["relationships"].get(str(a["id"]), {}).get("affinity", 0)
        credit = _clamp(cfg["credit_base"] + affinity // 10, 10, 100)
        marked = f"broke:{a['id']}" in t["beliefs"] or f"late:{a['id']}" in t["beliefs"]
        return credit * cfg["heard_credit"] // 100 if marked else credit

    def _contract_open(self, sp: dict, t: dict, off: dict, parents: list, did: int) -> int:
        """A yes to an offer with a promise in it: the record. Its now sides have just moved in `deal` `did`; what
        is promised is held as open clauses until done or broken."""
        from .sim import offer_empty
        later, tick = off["later"], self.state["tick"]
        clauses = []
        for by, to, now, then in ((sp, t, off["gives"], later["give"]), (t, sp, off["gets"], later["want"])):
            if not offer_empty(now):
                clauses.append({"by": by["id"], "to": to["id"], "kind": "hand", "what": now, "due": None,
                                "state": "done", "event": did})
            if then:
                clauses.append({"by": by["id"], "to": to["id"], "kind": "hand", "what": then, "due": later["due"],
                                "state": "open", "event": None})
        cid = self._emit("contract", "rule", sp["id"], {"parties": [sp["id"], t["id"]], "with": t["id"],
                                                        "clauses": clauses}, list(parents) + [did])
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": tick, "parties": [sp["id"], t["id"]], "clauses": clauses})
        gw, ww = off["words"]
        g, w = self._terms(gw, ww, later, False)
        self._note(sp["id"], f"agreed with {t['name']}: I give {g or 'nothing'}, I get {w or 'nothing'}")
        self._note(t["id"], f"agreed with {sp['name']}: I give {w or 'nothing'}, I get {g or 'nothing'}")
        return cid

    # ------------------------------------------------------------------ contract-2: a villager proposes
    def _proposing(self) -> bool:
        cfg = self._contract_params()
        return cfg is not None and bool(cfg["propose"])

    def _proposed_today(self, a: dict) -> bool:
        from .sim import TICKS_PER_DAY
        day = self.state.get("contracts", {}).get("proposed", {}).get(str(a["id"]))
        return day == self.state["tick"] // TICKS_PER_DAY

    def _t1_limit(self, a: dict, sp: dict) -> int:
        """contract-2 (Steering 2026-12-05 05:19Z, after the words read: 32B said yes to T1's ask 2 of 96, against 15 of
        96 on a plain typed ask): under what roll (of 1000) `a`'s nature promises `sp` food later, as a request to come
        is drawn (_come_limit): the stake's base, half its agreeableness and a quarter of how it feels about `sp`."""
        from .sim import _clamp
        return _clamp(self._contract_params()["propose_base"] + a["traits"]["agreeableness"] // 2
                      + a["relationships"].get(str(sp["id"]), {}).get("affinity", 0) // 4)

    def _food_coming(self, a: dict, due: int) -> bool:
        """T1's "food coming" (Steering 2026-12-03 08:35Z, widened): `a` holds the stall's price for it, so the
        errand's first leg can buy it (_fetch), or it is a farmer with work time left before `due` (any time on a
        later day)."""
        from .sim import TICKS_PER_DAY
        if a["inv"]["coin"] >= T1_FOOD * self._price():
            return True
        if a["role"] != "farmer":
            return False
        if due // TICKS_PER_DAY > self.state["tick"] // TICKS_PER_DAY:
            return True
        hour, due_h = self._hour(), (due % TICKS_PER_DAY) * 24 // TICKS_PER_DAY
        return self._in_work_block(a) or any(b["activity"] == "work" and max(b["start_h"], hour) < min(b["end_h"], due_h)
                                             for b in a["plan"])

    def _proposal(self, a: dict, sp: dict) -> dict | None:
        """T1 as `a` could list it to the player's body `sp` now, all but the held decision: {"what", "due"}, or
        None. Only in a typed world whose promises stake proposes. `a` can't give food now for want of it alone
        (every other limit of a typed give holds: together, on good enough terms, not yet given today); food is
        coming by the due time; no open contract between the two; it hasn't broken its word to `sp` and not made
        good; and it hasn't proposed today (V1's limits; one proposal a villager a day: there is one player)."""
        from .sim import TICKS_PER_DAY
        from .sim_deals import OFFER_MIN_AFFINITY
        if not self._proposing() or not self._possessed(sp) or self._possessed(a) or not self._talk_params()["typed"]:
            return None
        if a["inv"]["food"] >= self._talk_params()["min_food"] or self._talk_limit(a, sp, "ask_food", None, spare=False):
            return None
        if a["relationships"].get(str(sp["id"]), {}).get("affinity", 0) < OFFER_MIN_AFFINITY \
                or self._between(a["id"], sp["id"]) or self._broken_to(sp, a["id"]) is not None or self._proposed_today(a):
            return None
        tick = self.state["tick"]
        due = next_slot(tick, TICKS_PER_DAY)
        while due - tick < PROPOSE_LEAST:
            due = next_slot(due, TICKS_PER_DAY)
        return {"what": {"food": T1_FOOD}, "due": due} if self._food_coming(a, due) else None

    def _propose(self, a: dict, occ: dict, eid: int, typed: dict):
        """contract-2: the answer `eid` to the player's typed line heard an ask for food, on T1 (typed["promise"]):
        `a` promises it. Checked again as it lands; then a `contract` the villager made (`proposed`), its one clause
        open, kept from here as any villager's clause is (_deliver_due, _fetch). A check that fails writes
        `unpromised` with why, and nothing is owed."""
        from .sim import TICKS_PER_DAY, offer_side
        sp, tick, term = self.state["agents"][occ["who"]], self.state["tick"], typed["promise"]
        parents = [occ["event"], eid, typed["decided"]]
        why = "not together" if not self._near(a, sp) else "asleep" if a["asleep"] \
            else "already promised" if self._between(a["id"], sp["id"]) \
            else "broke word" if self._broken_to(sp, a["id"]) is not None \
            else "proposed today" if self._proposed_today(a) else "due too soon" if term["due"] - tick < DUE_MIN else None
        if why is not None:
            self._emit("unpromised", "rule", a["id"], {"with": sp["id"], "why": why}, parents)
            return
        clause = {"by": a["id"], "to": sp["id"], "kind": "hand", "what": dict(term["what"]), "due": term["due"],
                  "state": "open", "event": None}
        cid = self._emit("contract", "rule", a["id"], {"parties": [a["id"], sp["id"]], "with": sp["id"],
                                                       "clauses": [dict(clause)], "proposed": 1}, parents)
        rec = self.state.setdefault("contracts", {"open": []})
        rec["open"].append({"id": cid, "made": tick, "parties": [a["id"], sp["id"]], "clauses": [clause]})
        day = tick // TICKS_PER_DAY
        rec["proposed"] = {k: v for k, v in rec.get("proposed", {}).items() if v == day} | {str(a["id"]): day}
        what, due = offer_side(term["what"]), self._due(term["due"])
        self._note(a["id"], f"promised {sp['name']} {what} {due}")
        self._note(sp["id"], f"{a['name']} promised me {what} {due}")
        return cid

    def _mend_will(self, rec: dict, i: int, o: dict, w: dict) -> dict:
        """contract-2 (V2, Steering 2026-12-03 08:25Z ruling 3): whether a villager that broke its word means to make
        good. "couldn't" and "late" (it never decided against it): always. "wouldn't": one keyed draw, once, at half
        its odds of keeping. The breach's own data holds it."""
        c = rec["clauses"][i]
        if c.get("will") != 0:
            return {"mend": 1}
        stream = f"mend:{o['id']}:{rec['id']}:{i}"
        roll, limit = self.rng.at(stream, c["due"], 0, 999), self._keep_limit(o, w) // 2
        return {"mend": int(roll < limit), "mend_roll": {"stream": stream, "index": c["due"], "roll": roll, "limit": limit}}

    def _mends_due(self):
        """contract-2: a villager that means to make good a broken word hands over what the breach left owed by rule
        from the tick after the breach, the next time the two are in reach and awake and it holds it, for `mend_days` after the breach (owed's
        path; a `mended`, as the player's late `settle` writes). Not while a player holds it within the hour of an
        order (hold-1), and not once the wrong is gone some other way."""
        from .sim import TICKS_PER_DAY
        held = self.state.get("contracts", {}).get("mending")
        if not held:
            return
        agents, tick, days = self.state["agents"], self.state["tick"], self._contract_params()["mend_days"]
        keep = []
        for m in held:
            b = self.events[m["breach"]]
            o, w = agents[b.actor], agents[b.data["to"]]
            if b.tick == tick:  # from the tick after: a "wouldn't" doesn't break and make good at once (Review of #145)
                keep.append(m)
                continue
            if tick > b.tick + days * TICKS_PER_DAY or self._broken_to(w, o["id"]) != b.id:
                continue
            if o["asleep"] or w["asleep"] or not self._near(o, w) or (self._possessed(o) and not self._idle(o)) \
                    or not self._has(o, b.data["owed"]):
                keep.append(m)
                continue
            self._mend(o, w, b.id, None)
        self.state["contracts"]["mending"] = keep

    # ------------------------------------------------------------------ keeping it
    def _has(self, x: dict, what: dict) -> bool:
        return all(x["inv"][k] >= what.get(k, 0) for k in COUNTS)

    def _keep_limit(self, o: dict, w: dict) -> int:
        """Under what roll (of 1000) a villager sets out to keep its word to `w`: keep_base, more for an honest
        and a careful nature and for someone it likes, less the other way."""
        from .sim import _clamp
        tr = o["traits"]
        affinity = o["relationships"].get(str(w["id"]), {}).get("affinity", 0)
        return _clamp(self._contract_params()["keep_base"] + (tr["honesty"] - 500) // 4
                      + (tr["conscientiousness"] - 500) // 8 + affinity // 8)

    def _own_word(self, rec: dict, c: dict) -> bool:
        """Whether clause `c` is a player's own word: owed by the body that made the offer (the `contract` event's
        actor; only a player's offer opens a contract), while a player holds that body. It is the player's to keep,
        with `settle`, idle or not, and past its due time it is broken (C6, C7). Once the player lets that body go
        the clause is the body's, as any villager's is, since the goods went to it."""
        made = self.events[rec["id"]]  # contract-2: a promise a villager proposed is that villager's, never a player's
        return c["by"] == made.actor and not made.data.get("proposed") and self._possessed(self.state["agents"][c["by"]])

    def _rule_waits(self, o: dict, rec: dict, c: dict) -> bool:
        """Whether the rules leave clause `c` to the player this tick (Steering 2026-12-03 23:50Z, after Review at
        #136). Its own word: always (_own_word). One the body owed before the player took it: for an hour after
        each order, the hold's hour (Sim._idle); after that the body's own day keeps its word, as it does a supply
        run (hold-1: its acts return to it; its claims never do while it is held, Claims._body_between)."""
        return self._own_word(rec, c) or (self._possessed(o) and not self._idle(o))

    def _errand_waits(self, a: dict, holder: dict) -> bool:
        """Whether a `deliver` errand that has reached the one it owes hands nothing over yet (_rule_waits)."""
        rec = self._contract(holder["contract"])
        return rec is not None and self._rule_waits(a, rec, rec["clauses"][holder["clause"]])

    def _deliver_due(self, a: dict):
        """The rule that keeps a villager's word: from `window` ticks before a clause falls due, a villager with
        no one-off step running, not sick and holding what it owes sets out to the one it owes, to hand it over
        (a `deliver` errand, like a supply run or a tell's; a running intent waits). It goes in its own free time
        (Sim._errand_free), and from work only in the clause's last hour. Whether it means to is its nature's, one
        keyed roll per clause when the window opens (`weighed`). One that means to and holds less food than it
        owes goes to the market for it first (_fetch). Never for a player's own word, which is the player's to
        keep with `settle`; a body a player holds comes here only once it has been idle for an hour (Sim.step), and
        then sets out for what it owed before the player took it (_rule_waits)."""
        cfg = self._contract_params()
        if cfg is None or a["override"] or not self._contracts() \
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {}):
            return
        agents, tick = self.state["agents"], self.state["tick"]
        free = self._errand_free(a)  # relay-1's gate for a rule's errand: its own time, outside a work block
        for rec, i in self._owed(a["id"]):
            c = rec["clauses"][i]
            if self._rule_waits(a, rec, c):
                continue
            if c.get("owed"):  # no due time left: handed over when the two next meet, so it has it by then
                if free and c.get("will") and self._fetch(a, rec, i):
                    return
                continue
            if tick < c["due"] - cfg["window"] or tick >= c["due"]:
                continue
            b = agents[c["to"]]
            if "will" not in c:
                stream = f"keep:{a['id']}:{rec['id']}:{i}"
                roll, limit = self.rng.at(stream, c["due"], 0, 999), self._keep_limit(a, b)
                c["will"] = 1 if roll < limit else 0
                c["weighed"] = self._emit("weighed", "chance", a["id"], {
                    "contract": rec["id"], "clause": i, "to": b["id"], "keeps": c["will"], "stream": stream,
                    "index": c["due"], "roll": roll, "limit": limit}, [rec["id"]])
            if not c["will"]:
                continue
            if not free and tick < c["due"] - LAST_HOUR:
                continue  # at work: it waits for its own time, until the promise's last hour, which outranks work
            if self._fetch(a, rec, i):
                return
            if b["asleep"] or not self._has(a, c["what"]):
                continue
            eid = self._emit("deliver_due", "rule", a["id"], {"to": b["id"], "contract": rec["id"], "clause": i},
                             [rec["id"], c["weighed"]])
            a["override"] = {"do": "deliver", "target": b["id"], "left": c["due"] - tick, "event": eid,
                             "contract": rec["id"], "clause": i}
            return

    def _fetch(self, a: dict, rec: dict, i: int) -> bool:
        """The errand's first leg (Steering 2026-12-03 08:35Z, after contract-2's sizing: of 29 promises of food
        broken for want of the food, 28 held its price with food on the stall): a villager that means to keep a
        clause and holds less food than it owes, with the stall's price for what is missing and the stall holding
        it, goes to the market first (`fetch_due`, then the `shop` step any trip to the market is; its buy takes
        what it owes on top of its own meals). The delivery follows once it holds the food. One trip a clause: one
        that came back short is not made again, and the clause is then broken for want of the goods, as before.
        Coin can't be fetched. True if it set out."""
        from .sim import DEFAULT_STEP_TICKS
        c, tick = rec["clauses"][i], self.state["tick"]
        short = c["what"].get("food", 0) - a["inv"]["food"]
        if short <= 0 or c.get("fetched") or self.state["market_food"] < short \
                or a["inv"]["coin"] - short * self._price() < c["what"].get("coin", 0):
            return False
        c["fetched"] = 1
        eid = self._emit("fetch_due", "rule", a["id"], {"to": c["to"], "contract": rec["id"], "clause": i, "food": short},
                         [rec["id"], c["weighed"]])
        left = DEFAULT_STEP_TICKS if c.get("owed") else min(DEFAULT_STEP_TICKS, c["due"] - tick)
        a["override"] = {"do": "shop", "target": None, "left": left, "event": eid, "owes": short}
        return True

    def _deliver(self, a: dict, b: dict, holder: dict) -> tuple:
        """The errand has reached the one it owes: hand over. (ok, why) for the step's end."""
        rec = self._contract(holder["contract"])
        c = rec["clauses"][holder["clause"]] if rec is not None else None
        if c is None or c["state"] != "open":
            return False, "nothing owed"
        if not self._has(a, c["what"]):
            return False, "nothing to give"
        self._perform(rec, holder["clause"], [holder["event"]])
        return True, "kept"

    def _errand_over(self, o: dict, rec: dict, i: int):
        """The clause was settled some other way than by its errand's arrival (the player took the body and handed
        it over with `settle`, or held it past the due time): a `deliver` errand still on the body for it has
        nowhere to go, and ends here, as a tell's does when a talk pair delivered it (Claims._pass)."""
        ov = o["override"]
        if ov and ov.get("do") == "deliver" and (ov["contract"], ov["clause"]) == (rec["id"], i):
            o["override"] = None

    def _deliver_ended(self, a: dict, ov: dict, ok: bool, why: str):
        """A delivery that ran out of time found nobody to hand over to: no fault of the one who owes. The clause
        falls due at the next slot instead (`missed`), `misses` times. After that nothing lapses (Steering
        2026-12-03 05:09Z: one who prepaid never loses the goods to a lapse): the clause stays open with no due
        time (`missed` with no `due`; `owed` on the clause) and no errand, and is handed over by rule when the two
        are next in reach (_contracts_due)."""
        if ok or why != "time ran out":
            return
        from .sim import TICKS_PER_DAY, offer_side
        rec = self._contract(ov["contract"])
        c = rec["clauses"][ov["clause"]] if rec is not None else None
        if c is None or c["state"] != "open" or self._rule_waits(a, rec, c):
            return  # (an errand the rules left to the player ran out: its due time is _contracts_due's to judge)
        agents, cfg = self.state["agents"], self._contract_params()
        w, what = agents[c["to"]], offer_side(c["what"])
        c["misses"] = c.get("misses", 0) + 1
        if c["misses"] > cfg["misses"]:
            c["owed"] = 1
            self._emit("missed", "rule", a["id"], {"contract": rec["id"], "clause": ov["clause"], "to": w["id"],
                                                   "due": None}, [rec["id"], ov["event"]])
            return self._note(a["id"], f"couldn't find {w['name']} to hand over the {what} I owe; I'll hand it over"
                                       " when we next meet")
        c["due"] = next_slot(c["due"], TICKS_PER_DAY)
        self._emit("missed", "rule", a["id"], {"contract": rec["id"], "clause": ov["clause"], "to": w["id"],
                                               "due": c["due"]}, [rec["id"], ov["event"]])
        self._note(a["id"], f"couldn't find {w['name']} to hand over the {what} I owe; I'll try again {self._due(c['due'])}")

    def _do_settle(self, a: dict, eid: int, action: str, target):
        return self._settle_act(a, eid, target)

    def _settle_act(self, a: dict, eid: int, target):
        """The player's `settle`: its body hands a villager in reach what it owes them, the clause due soonest.
        With nothing open between them, it makes good a word it broke to them: what the breach left owed, late."""
        agents = self.state["agents"]
        if not (type(target) is int and 0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, "settle", False, "unknown target")
        t, to = agents[target], {"to": target}
        on = self._contract_params() is not None
        owed = self._owed(a["id"], target) if on else []
        bid = self._broken_to(t, a["id"]) if on and not owed else None
        if not owed and bid is None:
            return self._receipt(a, eid, "settle", False, "nothing owed", extra=to)
        if not self._near(a, t):
            return self._receipt(a, eid, "settle", False, "target not here", extra=to)
        if t["asleep"]:
            return self._receipt(a, eid, "settle", False, "target asleep", extra=to)
        what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self.events[bid].data["owed"]
        if not self._has(a, what):
            return self._receipt(a, eid, "settle", False, "nothing to give", extra=to)
        kid = self._perform(owed[0][0], owed[0][1], [eid]) if owed else self._mend(a, t, bid, eid)
        if owed:
            self._errand_over(a, owed[0][0], owed[0][1])
        rid = self._receipt(a, eid, "settle", True, "settled" if owed else "made good", extra=to, parents=[kid])
        self._keep(a, t, eid)
        return rid

    def _mend(self, o: dict, w: dict, bid: int, eid: int | None) -> int:
        """Making good (Steering 2026-12-03 05:09Z): `o` hands `w` what breach `bid` left owed, in one `mended`
        event that cites the breach. In `w`, "broke their word to me" becomes "paid me late": half the breach's
        cooling comes back, credit returns to the level of someone heard of (half, _credit), not to full, and `w`
        holds a first-hand claim of it that relay-1 carries. Those who only heard of the breach keep that until
        they hear of this (_heard_word)."""
        from .sim import offer_side
        b = self.events[bid]
        what, back = b.data["owed"], b.data["cost"] // 2
        mid = self._emit("mended", "rule", o["id"], {"contract": b.data["contract"], "clause": b.data["clause"],
                                                     "to": w["id"], "gives": what, "breach": bid, "back": back},
                         [bid] + ([eid] if eid is not None else []))  # contract-2: by rule, the breach alone
        for k in COUNTS:
            o["inv"][k] -= what.get(k, 0)
            w["inv"][k] += what.get(k, 0)
        r = self._rel(w, o["id"])
        r["affinity"] = min(1000, r["affinity"] + back)
        r["note"], r["cause"] = "paid me late", mid
        del w["beliefs"][f"broke:{o['id']}"], w["belief_causes"][f"broke:{o['id']}"]
        w["beliefs"][f"late:{o['id']}"] = f"{o['name']} paid me late"
        w["belief_causes"][f"late:{o['id']}"] = mid
        said = offer_side(what)
        self._note(o["id"], f"handed {w['name']} the {said} I had promised, late")
        self._note(w["id"], f"{o['name']} handed me the {said} they had promised, late")
        self._occasion(w, "repaid", 300 + w["traits"]["agreeableness"] // 4, o["id"], mid, said)
        if self._relay() is not None:
            due = self.events[b.data["contract"]].data["clauses"][b.data["clause"]]["due"]
            self._claim(w, o, "late", mid, f"{said} {self._due(due)}")
        self._close_contact(o, w, mid)
        return mid

    def _perform(self, rec: dict, i: int, parents: list) -> int:
        """A clause is done: the goods move in one `kept` event that cites the contract, the one it was kept to
        warms to the one who kept it, both remember it, and a record with nothing open leaves the state."""
        from .sim import offer_side
        c, agents = rec["clauses"][i], self.state["agents"]
        o, w = agents[c["by"]], agents[c["to"]]
        kid = self._emit("kept", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": w["id"],
                                                   "gives": c["what"]}, [rec["id"]] + list(parents))
        for k in COUNTS:
            o["inv"][k] -= c["what"].get(k, 0)
            w["inv"][k] += c["what"].get(k, 0)
        c["state"], c["event"] = "done", kid
        r = self._met(w, o["id"])
        r["affinity"] = min(1000, r["affinity"] + KEPT_WARMS)
        r["cause"] = kid
        self._met(o, w["id"])
        what = offer_side(c["what"])
        self._note(o["id"], f"handed {w['name']} the {what} I owed")
        self._note(w["id"], f"{o['name']} handed me the {what} they owed me")
        self._occasion(w, "repaid", 300 + w["traits"]["agreeableness"] // 4, o["id"], kid, what)
        # news as any act is (relay-1): what the one it was kept to holds, and may pass on. Never a body a player
        # holds (Claims._claim: a villager's act on the player's body makes no claim; the player saw it)
        self._claim(w, o, "kept", kid, f"{what} {self._due(c['due'])}")
        self._close_contact(o, w, kid)
        self._contract_close(rec)
        return kid

    def _contract_close(self, rec: dict):
        if not any(c["state"] == "open" for c in rec["clauses"]):
            self.state["contracts"]["open"].remove(rec)

    # ------------------------------------------------------------------ breaking it
    def _contracts_due(self):
        """The tick's first look at what is owed: a clause still open after its due time is broken. A villager
        sick in bed at its due time, that hadn't decided against it, owes it at the next slot instead (`missed`,
        why "sick"): being ill breaks no word, and it doesn't count toward the misses that end its errands. A
        clause left with no due time (`owed`: its deliveries kept finding nobody) is handed over now if the two
        are in reach and awake; one who no longer holds it then has broken its word ("couldn't"). Not while the
        rules leave the clause to the player (_rule_waits; Review at #136 found it handed over for a body just
        taken). And a due time that passes in the hour after a player's order to a body that owed it before the
        player took it is no fault of the body's either (Steering 2026-12-03 23:50Z): it owes it at the next slot
        (`missed`, why "held"), again not counted, unless its nature had already decided against it. A player's
        own word past due is broken."""
        from .sim import TICKS_PER_DAY
        tick, ill, agents = self.state["tick"], self.state.get("sick", {}).get("ill", {}), self.state["agents"]
        for rec in list(self._contracts()):
            for i, c in enumerate(rec["clauses"]):
                if c["state"] != "open":
                    continue
                o = agents[c["by"]]
                if c.get("owed"):
                    w = agents[c["to"]]
                    if not o["asleep"] and not w["asleep"] and self._near(o, w) and not self._rule_waits(o, rec, c):
                        if self._has(o, c["what"]):
                            self._perform(rec, i, [c["weighed"]])
                        else:
                            self._breach(rec, i)
                    continue
                if tick <= c["due"]:
                    continue
                own = self._own_word(rec, c)
                why = "held" if not own and self._rule_waits(o, rec, c) else "sick" if str(o["id"]) in ill else None
                if why and c.get("will") != 0 and not own:
                    c["due"] = next_slot(c["due"], TICKS_PER_DAY)
                    self._emit("missed", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": c["to"],
                                                           "due": c["due"], "why": why}, [rec["id"]])
                    continue
                self._breach(rec, i)

    def _breach(self, rec: dict, i: int) -> int:
        """A clause wasn't done by its due time: a `breach`, with why as the world knows it (the one who owed chose
        not to, had nothing to give, or never came). The wronged side knows only that it wasn't handed over: that
        goes into its own beliefs with this event as the cause, into its affinity (more, the more it had already
        handed over for the promise) and its memory, and it may stop to think about it. Nothing is clawed back."""
        from .sim import offer_side
        c, agents = rec["clauses"][i], self.state["agents"]
        o, w = agents[c["by"]], agents[c["to"]]
        why = "wouldn't" if c.get("will") == 0 else "couldn't" if not self._has(o, c["what"]) else "late"
        paid = sum(self._worth(self._side_words(x["what"])) for x in rec["clauses"]
                   if x["by"] == w["id"] and x["state"] == "done")
        cost = breach_cost(paid, self._price())
        # contract-2: whether a villager means to make good (never a player's own word, which `settle` makes good)
        mend = self._mend_will(rec, i, o, w) if self._proposing() and not self._own_word(rec, c) else {}
        bid = self._emit("breach", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": w["id"],
                                                     "owed": c["what"], "why": why, "paid": paid, "cost": cost, **mend},
                         [rec["id"]] + ([c["weighed"]] if "weighed" in c else []) + self._price_cause())
        if mend.get("mend"):
            self.state["contracts"].setdefault("mending", []).append({"breach": bid})
        c["state"], c["event"] = "broken", bid
        self._errand_over(o, rec, i)
        r = self._rel(w, o["id"])
        r["affinity"] = max(-1000, r["affinity"] - cost)
        r["note"], r["cause"] = "broke their word to me", bid
        key = f"broke:{o['id']}"
        w["beliefs"][key] = f"{o['name']} broke their word to me"
        w["belief_causes"][key] = bid
        what, due = offer_side(c["what"]), self._due(c["due"])
        self._note(w["id"], f"{o['name']} promised me {what} {due} and didn't hand it over")
        self._note(o["id"], f"didn't hand {w['name']} the {what} I promised {due}")
        self._occasion(w, "let_down", 500 + w["traits"]["emotionality"] // 3, o["id"], bid, what)
        # the breach becomes a claim the wronged side holds, and relay-1 carries it from there. A body a player holds
        # takes none (Claims._claim): its belief, its cooling and its note are the record, and the player saw it
        self._claim(w, o, "broke", bid, f"{what} {due}")
        self._contract_close(rec)
        return bid

    def _made_good(self, y: dict) -> set:
        """The breaches `y` holds a claim of the repair of (a claim whose origin is a `mended` event): their event
        ids. Empty in a world that holds no promises. Such a breach is no longer passed on by `y` (Claims._gossip):
        the repair's claim, "promised ... and handed it over late", says both."""
        if self._contract_params() is None:
            return set()
        return {self.events[h["origin"]].data["breach"] for h in y.get("claims", [])
                if h["k"] == "late" and self.events[h["origin"]].kind == "mended"}

    def _heard_word(self, x: dict, c: dict, eid: int):
        """`x` has just taken up claim `c`, that someone broke their word or made it good, in event `eid` (a talk,
        or a `told`): the one hook in relay-1's uptake (Sim._pass). relay-1 leaves a claim to the minds (R4); a
        broken word the engine itself wrote down also counts. Only a claim whose origin is a `breach` or a `mended`
        event does anything: what a player merely says of someone is a `said` claim, and stays words.

        A breach heard of: `x`'s own belief about the breaker, with the hearing as its cause, and a cooling toward
        them, once per breaker, and not for a breach `x` already holds was made good. A repair heard of: once every
        breach by them that `x` holds a claim of is one it holds was made good, the heard belief becomes "broke
        their word and paid late" and half that cooling comes back; their credit with `x` stays halved."""
        kind = self.events[c["origin"]].kind
        if self._contract_params() is None or kind not in ("breach", "mended") or c["by"] == x["id"]:
            return
        by, agents = c["by"], self.state["agents"]
        key, late = f"broke:{by}", f"late:{by}"
        held = [h for h in x.get("claims", []) if h["by"] == by]
        mended = {self.events[h["origin"]].data["breach"] for h in held if self.events[h["origin"]].kind == "mended"}
        name, teller = agents[by]["name"], agents[c["from"]]["name"]
        rr = self._rel(x, by)
        if kind == "breach":
            if key in x["beliefs"] or c["origin"] in mended:
                return
            x["beliefs"][key] = f"{name} broke their word (heard from {teller})"
            x["belief_causes"][key] = eid
            rr["affinity"], rr["cause"] = max(-1000, rr["affinity"] - BREACH_HEARD), eid
            return
        known = {h["origin"] for h in held if self.events[h["origin"]].kind == "breach"}
        if key not in x["beliefs"] or self._broken_to(x, by) is not None or not known <= mended:
            return  # nothing heard to lift; or a wrong of its own, which only its own repair lifts; or another stands
        del x["beliefs"][key], x["belief_causes"][key]
        x["beliefs"][late] = f"{name} broke their word and paid late (heard from {teller})"
        x["belief_causes"][late] = eid
        rr["affinity"], rr["cause"] = min(1000, rr["affinity"] + BREACH_HEARD // 2), eid
