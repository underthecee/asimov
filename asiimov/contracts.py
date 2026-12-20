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
import re

from . import agenda, calls
from .claims import day_name, day_number
from .facts import Between, Breach, OwnWord, between, comes_owed, freeze, goods_owed, owed, owed_all, own_word, wronged
from .lexicon import day_carried, hours_carried, unclip

# core-outcome (Steering 2026-12-11 04:52Z): a core memory speaks of a promise between its author and someone it names
# when it has one of these words, and isn't word of what someone said (a tell, a claim: never the pair's own ledger)
CORE_PROMISE = re.compile(r"\b(owes?|owed|owing|promis\w*|borrow\w*|lent|lend\w*|loan\w*|repa\w*|pay|paid|pays|"
                          r"debts?)\b", re.I)
CORE_HEARSAY = re.compile(r"\b(told|tell|tells|heard|said|says)\b", re.I)
CORE_END = {"kept": "kept", "breach": "broke", "mended": "mended"}
# Engine 156 (F1, sim.NOTE_WEIGHTS): what a deed's note weighs at bedtime, before any keyword's (Sim._note_weighed):
# a trade, sale, purchase, loan, borrowing or repayment as a gift does (IMPORTANT_WORDS "gave"), a mended word more.
DEED_WEIGHT = 4
MENDED_WEIGHT = 5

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
    "vows": 0,            # G2 (engine 67): 1, a villager's reply that promises to come to the player later is read
                          # (llm.vow_prompt) and held as a `come` clause (_vow_land); needs `propose` and relay's `come`
    "propose_base": 350,  # contract-2: of 1000, T1's yes drawn on the villager's nature before its agreeableness and
                          # affinity (_t1_limit; Steering 2026-12-05 05:30Z, from the $0 sizing on 40 seeds)
    "between": 0,         # contract-3 (plan/contract-3-design.md): 1, a villager short of today's meals asks the one it
                          # talks with, by rule, and that one's nature answers: a loan (1 food now for the price by the
                          # next slot) or food later (1 food by the next slot); needs `propose`
    "between_base": 350,  # contract-3: of 1000, the yes drawn on the asked one's nature before its agreeableness and
                          # affinity (_between_limit; Steering 2026-12-07 23:59Z: 350, once to 450 if the stub arm's
                          # after-measure is under 1 per 10 villager-days)
    "plans_bring": 0,     # plans-2b (engine 87): 1, a reply to a line, either naming a good, is read (bring_prompt) for a promise to
                          # bring the player food or coin later, held as a `hand` clause with plans' place and time;
                          # needs `plans`
    "plans_mine": 0,      # plans-2a (engine 86): 1, a meeting at a place the player's own line names is the player's word too
    "plans": 0,           # plans-1 (engine 83; plan/plans-from-words.md): 1, the `vow` reading sees the player's line too
                          # and fills a promise to come's place and time (plan_prompt); the engine checks each slot and
                          # holds them on the `come` clause (`place`, `at`); needs `vows`
    "cause": 0,           # Phase 4 step 1 (Steering 2026-12-11 13:49Z, joon's 13:49:46Z yes): 1, whether a villager means
                          # to keep a due promise comes from a cause, never contract-1's keep roll (_keep_decide): a living
                          # villager under triggers "wants" decides on its own turn, any other by its rule (_keep_cause)
    "plea_words": 0,      # plea-lines (Steering 2026-12-08 14:55Z; model gate A13): 0, a plea and its answer are the
                          # engine's own lines (sim_voice.plea_says, plea_back_says), no voice call; 1, each worded by
                          # the villager's mind on a voice turn (`plea`, `plea_back`), as engines 77 to 80 did
    "work": 0,            # Engine 158 (F-B): 0, an offer's promised part names no work (later_ok refuses it, as 157);
                          # 1 or "hirer", it may name work the receiver owes (a `work` clause), whose food goes to the
                          # hirer after; "for", to whom the work was for (PC-4b). See WORK_ROUTES
}
SLOTS = {72: "noon", 108: "dusk"}  # the ticks of a day a promise may fall due at: 12:00 and 18:00
DUE_MIN = 6            # a due time is at least an hour off when the offer lands
LAST_HOUR = 6          # ticks before a clause falls due from which its errand outranks the villager's work
COUNTS = ("food", "coin")
GIVE_GOOD = {"give_food": "food", "give_coin": "coin"}  # part B: the good a give hands over
COUNT_MAX = 999
# Engine 157 (seams, each patchable back to 156 in conftest's `no_engine_157`). LATER_GOODS (P1-2, plan 02 F22: "coin
# now, wood later" had no reading): an offer's promised part (`later`) may hold the world's goods too (later_ok's
# `goods`, the world's counts: Deals._counts), as a two-way side may. RECIPIENT_WALKS (P1-5, plan 02 F30: the player
# waited at the plaza at 16:00 with the hoe and Ande never came, since only the one who owes walks): the one owed a
# confirmed hand or come at a place and an hour means to be there by one keyed roll on its nature (_meet_due: a
# `weighed` "as" "recipient", stream meet:), and if it does sets out as the one who owes does (_plan_go) and waits
# its hour there; a body a player holds is never walked to be owed. MISSED_OTHER: a `missed` of a clause whose hour
# has passed ("alone", "held", "sick") says where the other side was then and what it was doing (`other`). False for
# 156.
LATER_GOODS = True
RECIPIENT_WALKS = True
MISSED_OTHER = True
# Engine 157 (R0 gate bug B1, on Engine 156's F1): a promise of goods kept in full ("handed X the 6 coin I owed", "X
# handed me the 6 coin they owed me", and a give that paid the last of it) is a repayment, and its two notes weigh
# DEED_WEIGHT as a loan's and a part payment's do (Sim._note_weighed), so a lender's next day keeps the repayment beside
# the loan instead of losing it to talk. A promise to come or to meet is no deed of goods and keeps its keywords'
# weight. A seam: False for 156 (the notes as plain notes).
KEPT_WEIGHT = True
# Phase 4 step 1 (key `cause`): what a `resolved` event may give as the cause of a villager's keeping or letting go
# of a promise. "chose": its own turn's `keep`; by its rule (_keep_cause) "word" (it keeps it), "clash" (an earlier
# promise of its own holds it elsewhere at that hour), "hungry" (it owes food, has none, is hungry, and it
# can't buy more: less coin than the stall's food price, or no food on the stall; Steering 2026-12-12 02:41Z) and
# "grudge" (it can't stand the one it owes: Sim._notice's line). A word let go for a need or another promise is made
# good after (_mend_will); one it chose to let go, or a grudge, is not made good by rule
RESOLVED = ("chose", "word", "clash", "hungry", "grudge")
LETS_GO = ("clash", "hungry", "grudge")
MENDS = ("clash", "hungry")
DROP_REASON = {
    "hungry": "I was hungry and had no food and no way to buy any",
    "clash": "I had already made another promise for that hour",
    "grudge": "I held a grudge against them",
}
GRUDGE = -600
KEPT_WARMS = 50        # a kept word warms the one it was kept to, as a yes to an offer does
BREACH_BASE = 100      # a broken word costs this much affinity, plus as much again per meal's price the wronged
BREACH_MAX = 400       # side had already handed over, up to a theft's 400
BREACH_HEARD = 100     # what a broken word costs its breaker with someone who hears of it (a thief: 150)
# record-lines (b; r013, Steering 2026-12-08 17:08Z): a heard broken word's belief, and the one it becomes when the
# repair is heard of, name whom the word was broken to (Contracts._heard_word). Until 82 they named no one: "X broke
# their word (people say)" beside "Y paid me late" read to 32B as a wrong to the holder
HEARD_BROKE = "{name} broke their word to {to} ({heard})"
HEARD_LATE = "{name} broke their word to {to} and paid late ({heard})"
# Engine 157 K2 (--standing): a kept word heard of (Contracts._heard_kept), named as a broken one is
HEARD_KEPT = "{name} kept their word to {to} ({heard})"
KINDS = {"hand": {"breach": "didn't hand over"},  # the clause kinds the engine understands
         "come": {"breach": "didn't come"},  # G2: a villager's spoken promise to come to the player's body later
         "work": {"breach": "didn't do the work"}}  # Engine 158 (F-B): units of farm work at a plot, for someone
# Engine 158 (F-B; Wave D 02 §3.2, Wave F 01 §1.1): a promise of work, behind the contracts stake's `work` key (off: an
# offer's `later` that names work is refused, as Engine 157 refuses it). The player's offer may promise coin for work
# the receiver owes it (`later.work`: a plot's source id, the units of farm work, and whom the work is for, of the
# offerer's household). On a yes it is a `work` clause owed by the receiver: it hands nothing over (`what` {}), names its
# source, the source's place, its units and whom it is for, and is kept by working those units there by its due time,
# each a `produce` naming the clause (`done`, Contracts._work_did). The food stays with the worker, as all work's does;
# the clause kept, or made good, opens a dated promise of that food (its own `contract`, `follows` the work clause),
# handed over by rule in its window: to the hirer (`work` 1 or "hirer") or to whom the work was for (`work` "for",
# PC-4b). With `later.pay_after` 1, the coin promised for it falls due a slot after the work and is void if the work is
# broken (PC-5: the pay clause's `after`). Whether the worker means to keep it is one keyed roll on its nature (stream
# work:{a}:{contract}:{clause}, index its due time), or its rule where causes decide.
WORK_UNITS_MAX = 3
WORK_ROUTES = {1: "hirer", "hirer": "hirer", "for": "for"}
WORK_WINDOW = 18  # ticks before it must set out from which the worker weighs whether it means to keep the work
# G2 (engine 67; Steering 2026-12-05 15:03Z, 15:14Z and 15:27Z, plan/contract-1-spec.md "G2"; read
# results/raw/g2-vow/read-1.md): a villager's own reply, said face to face to a player's body, is read apart from it
# (llm.vow_prompt, a call of kind `vow`) after the reply is shown, off the answer's path. A yes with nothing standing
# between the two becomes a `come` clause the villager owes, due at its bedtime tomorrow (a day or more on), kept by
# contract-1's keyed keep roll (weighed at once) and walked as relay-3's come errand (a `seek`); a break is a breach
# with its usual claims, made good by one more walk the next day.
VOW_ATTEMPT = 5  # the reading's mind event, found by the villager, the reply's tick and this (minds.mind_key)
VOW_KEY = "come"  # the reading's one field, in llm.asks_prompt's form (ASKS_HEAD)
VOW_WHAT = "a visit"  # a come clause's goods in the words that name goods (occasions)
# contract-2 (Steering 2026-12-03 08:25Z and 08:35Z, plan/contract-1-spec.md V1 to V4): a villager proposes. The one
# term built is T1, food later for nothing: a villager whose held decision about the player today is yes, asked by a
# typed line while it has no food to spare, but with food coming by the due time (a farmer with work left, or the
# stall's price in hand: the widened T1), promises 1 food by the next slot at least PROPOSE_LEAST off. T2 and T3 are
# parked until a world makes coin scarce. The mind proposes nothing of its own: the decision was made apart from the
# words (text-1), and the answer's `gives` field reads only whether the words ask for food, as on a held yes.
BETWEEN_RULES = ("lend", "later")  # contract-3: the two promises a plea can open (Contracts._between_ask)
PLEA_STATE = "you answer"  # contract-3: the asked one's turn states the drawn answer first, as a come's (claims.COME_STATE)
PROPOSE_LEAST = DUE_MIN + 2  # ticks: the sizing's (research/contract2/sizing.py, scripts/contract_sizing.slot)
T1_FOOD = 1
# Why a clause was broken, as the log keeps it. The wronged side's belief never says why: it can't see it.
WHYS = ("wouldn't", "couldn't", "late")
# Why an offer with a promise in it can't be put or settled, to the words after "as" in the receiver's prompt.
LATER_WHY = {"broke word": "they have broken their word before",
             "already promised": "a promise between you two is still open",
             "too much to promise": "that is more than can be promised",
             "bad terms": "you are on bad terms with them"}
# record-lines (c), engine 82 (Steering 2026-12-08 17:08Z, on L50): the answer tail's own words for a pair that owes
# each other nothing. "Every yes of yours was handed over at once" read to 32B as a deal it had paid off (23 of 72,
# I7) and stood in plain tails on main until 81 (r056: "as we had arranged", with no yes at all); the pair-record
# wording L50 confirmed (0 of 72) says only what the record holds between the two. Where the speaker broke its word
# to the listener and hasn't made good, a promise is still owed between them, and _standing names only the side that owes nothing.
OWE_NOTHING = " No promise stands between you and them, so you owe them nothing."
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
# own-promises (Steering 2026-12-08 08:15Z): an answer's section of the listener's own word to anyone (_own_promises)
PROMISES_SHOWN = 3


def paid_ahead(held, why, give: dict, want: dict) -> bool:
    """An agreed offer in which the listener is handed something now and hands over nothing now (what it gives is
    only promised): the one answer that opens with HAND_NOW."""
    from .sim import offer_empty
    return why is None and held == "yes" and offer_empty(want) and not offer_empty(give)
CLOSE = " Nothing else changes hands in this talk."


def _is_int(v) -> bool:
    return type(v) is int


def counts_ok(side, goods=COUNTS) -> bool:
    """A promised side holds counts only. Two-way can also name the active craft goods."""
    return isinstance(side, dict) and set(side) <= set(goods) and all(
        _is_int(v) and 1 <= v <= COUNT_MAX for v in side.values())


def later_ok(later, ticks_per_day: int, goods=COUNTS, work=0) -> bool:
    """Whether `later` is the promised part of an offer as an act may carry it: {"give": side, "want": side,
    "due": tick}, the sides counts only (of `goods`: food and coin, or Engine 157's (P1-2, LATER_GOODS) the world's
    counts) and not both empty, the due time one of a day's SLOTS. Engine 158 (F-B): where `work` (the contracts
    stake's `work` key) is on (WORK_ROUTES), it may also name work the receiver owes, `work` {"source", "units", "for"}
    of whole numbers (1 to WORK_UNITS_MAX units), with nothing else wanted of the receiver and only coin given, and
    `pay_after` 1 where coin is promised for it. The state judges the rest (Contracts._work_limit). Off, a `later`
    that names work or pay_after is refused, as Engine 157's."""
    if not isinstance(later, dict):
        return False
    hire = type(work) in (int, str) and work in WORK_ROUTES and "work" in later
    keys = {"give", "want", "due"} | (({"work"} | ({"pay_after"} & set(later))) if hire else set())
    if set(later) != keys or not _is_int(later["due"]) or later["due"] < 0 or later["due"] % ticks_per_day not in SLOTS \
            or not counts_ok(later["give"], goods) or not counts_ok(later["want"], goods):
        return False
    if not hire:
        return bool(later["give"] or later["want"])
    w, pay = later["work"], later.get("pay_after")
    return isinstance(w, dict) and set(w) == {"source", "units", "for"} and all(_is_int(v) and v >= 0 for v in w.values()) \
        and 1 <= w["units"] <= WORK_UNITS_MAX and later["want"] == {} and set(later["give"]) <= {"coin"} \
        and ("pay_after" not in later or (_is_int(pay) and pay == 1 and later["give"].get("coin", 0) >= 1))


def due_words(due: int, ticks_per_day: int) -> str:
    """A due time as every prompt and note says it: "by noon on Day 3" (claims.day_name: days count from 1)."""
    return f"by {SLOTS.get(due % ticks_per_day, 'bedtime')} on {day_name(due, ticks_per_day)}"  # G2: a come's bedtime


def breach_note(who: str, due: str, terms: dict, left: dict, cause: str | None) -> str:
    """The actor's own account. Only a rule that actually broke the promise gives a private reason."""
    from .sim_base import offer_side
    if terms:
        rest = f"{offer_side(left)} I still owed of the " if left != {k: v for k, v in terms.items() if v} else ""
        text = f"didn't hand {who} the {rest}{offer_side(terms)} I promised {due}"
    else:
        text = f"didn't go to find {who} as I promised {due}"
    return f"{text} because {DROP_REASON[cause]}" if cause in LETS_GO else text


def work_act(kind: str, c: dict, who: str, due: str) -> str:
    """Engine 158 (F-B): the worker's own act (own_acts) for its promise of work `c` (the clause as made) to `who`,
    `kind` "kept", "breach" (by `due`, its due time in words) or "mended". A promise of work hands nothing over, so
    neither a hand-over's words nor breach_note's fit it."""
    x = f"{c['units']} stretch{'' if c['units'] == 1 else 'es'} of work"
    return {"kept": f"did the {x} I promised {who}", "breach": f"didn't do the {x} I promised {who} {due}",
            "mended": f"did the {x} I had promised {who}, late"}[kind]


def plan_x(c: dict, now: int, said: bool = False, agents: list | None = None) -> str:
    """Contracts._plan_x at tick `now`: a clause's place and time in words (its due time where it has no `at`). A
    two-way clause (`tw`) is worded by sim_twoway.tw_x: its hour, its day or G2's window, at a place or a home (a home
    is named from `agents`)."""
    from .sim_base import TICKS_PER_DAY
    if c.get("tw") is not None:
        from .sim_twoway import tw_x
        return tw_x(c, now, agents, said)
    if "at" not in c:
        return due_said(c["due"], now, TICKS_PER_DAY) if said else due_words(c["due"], TICKS_PER_DAY)
    days = c["at"] // TICKS_PER_DAY - now // TICKS_PER_DAY
    day = "today" if said and days == 0 else "tomorrow" if said and days == 1 else f"on {day_name(c['at'], TICKS_PER_DAY)}"
    time = PLAN_SAID.get(c.get("time"))
    return " ".join(x for x in (PLAN_PLACES.get(c.get("place")), f"{time} {day}" if time else day) if x)


def due_said(due: int, now: int, ticks_per_day: int) -> str:
    """A due time as it is said to someone at tick `now`, in the words of the moment: "by dusk today", "by noon
    tomorrow", and the day's name only further off. Notes and claims outlive the day and keep due_words."""
    days = due // ticks_per_day - now // ticks_per_day
    slot = SLOTS.get(due % ticks_per_day, "bedtime")  # G2: a come clause falls due at the villager's bedtime
    return f"by {slot} today" if days == 0 else f"by {slot} tomorrow" if days == 1 else due_words(due, ticks_per_day)


# R4, say it back (core 2; Steering 2026-12-11 14:49Z, plan/three-cores-steering.md "R4"; design cause 4: a booking
# made in silence shows a misread only hours later, as a wrong "kept" or a breach nobody saw coming). When a reading
# books a villager's promise to the player, the villager says it back in one line of the engine's words, as a villager
# would say it: a part of the day, never a clock. It is said only while the two are still face to face and before
# either has said another line (never stale); otherwise nothing is said and the booking waits for the client's cue
# (t3 #247). No call. It retires when Phase 4 step 2's meets voice their own clause.
SAYBACK_TURN = "sayback"
SAYBACK_PART = {"morning": ("this morning", "tomorrow morning"), "noon": ("at noon today", "at noon tomorrow"),
                "afternoon": ("this afternoon", "tomorrow afternoon"), "dusk": ("at dusk today", "at dusk tomorrow"),
                "night": ("tonight", "tomorrow night")}
SAYBACK_DAY = ("today", "tomorrow", "the day after tomorrow")


def sayback_intervenes(e) -> bool:
    """A reply can be silent. Only a line said aloud makes the booking stale."""
    return bool(e.data.get("says")) if e.kind == "reply" else e.kind in ("said", "voiced", "spoke")


def sayback_when(c: dict, now: int, ticks_per_day: int) -> str:
    """R4: when villager's clause `c` falls, as said at tick `now`: its part of the day ("at dusk today", "tomorrow
    morning"), "right away" for a place with no time of day (plans: gone to at once), else its due time ("by bedtime
    tomorrow"). A day past the day after tomorrow is named as the clock names it."""
    if "at" in c:
        days = c["at"] // ticks_per_day - now // ticks_per_day
        if c.get("time") not in SAYBACK_PART:
            return "right away"
        if days in (0, 1):
            return SAYBACK_PART[c["time"]][days]
        return f"{PLAN_SAID[c['time']]} on {day_name(c['at'], ticks_per_day)}"
    days = c["due"] // ticks_per_day - now // ticks_per_day
    slot = SLOTS.get(c["due"] % ticks_per_day, "bedtime")  # G2: a come falls due at the villager's bedtime
    return f"by {slot} {SAYBACK_DAY[days]}" if 0 <= days < len(SAYBACK_DAY) else due_words(c["due"], ticks_per_day)


def sayback_says(c: dict, now: int, ticks_per_day: int, agents=None) -> str:
    """R4: the line a villager says back to the player as a reading books its clause `c` at tick `now`: "Then I'll
    meet you at the plaza at dusk today.", "Then I'll come and find you by bedtime tomorrow.", "Then I'll bring you
    1 food by dusk tomorrow." Every byte is the engine's: the clause's kind, goods, place and time."""
    from .sim_base import offer_side
    if c.get("tw"):
        from .sim_twoway import tw_x
        return f"Then I'll come and see you {tw_x(c, now, agents, True)}."
    place = PLAN_PLACES.get(c.get("place"))
    if c["kind"] == "come":
        do = f"meet you {place}" if place else "come and find you"
    else:
        do = f"bring you {offer_side(c['what'])}" + (f" {place}" if place else "")
    return f"Then I'll {do} {sayback_when(c, now, ticks_per_day)}."


def vow_prompt(who: str, to: str, reply: str) -> str:
    """G2: the `vow` reading's whole prompt (words-registration-g2.md, byte for byte as read): the reply's form, the
    reply as it was said, and the one question. The engine builds it, so it lives here; llm asks it at T0."""
    return (f'Reply with JSON only: {{"{VOW_KEY}":"no|yes"}}\n\n{who} said to {to}: "{reply}"\n\n'
            f"Does this reply promise that {who} will come to {to} later? A promise to come is {who} saying that {who}"
            f" will come to {to}, find or visit {to}, stop by or drop by, or come and see {to}, later today, tomorrow"
            f" or at some other time, whether or not a reason or a time is given. That is yes. A refusal, or only a"
            f" maybe or a someday with no word that {who} will come, is no. {who} promising to do something else for"
            f" {to}, saying that someone else will come, asking {to} to come to {who}, or telling of a visit {who}"
            f" already made, is no.")


# vow-gate (engine 119; Steering 2026-12-11 12:43Z and 13:08Z, plan/three-cores-steering.md, core 2's first step): of
# the 13 comes the vow reading booked in the labelled play logs (play 1, play 2, the living speed worlds), 11 were
# false: replies to a greeting, to a gift, to "tell X to come find me", to the player's own "no", a date's "let's see
# how things go", and "Promise stamped" said to the player's own coin promise. The reading reads the reply
# alone, and the hosted model reads a friendly "I'll be around" as a promise; no reading the engine already made of
# the player's line told them apart. A reply is now read for a promise to come only where it answers a line of the
# player's that asks this villager to come or to meet (vow_asked), holds nothing back (vow_hedged), and takes no
# message for someone else. Over the labelled play logs that keeps both true comes and drops all 11 false ones; on
# unseen rows it opens 108 of 133 player lines that ask to meet and 35 of 1,007 that don't (results/raw/ledger-core/
# vow-gate/README.md; the rules frozen as research/ledger-core/vow-gate/asks_meet_v1.py and hedge_v1.py). A villager's
# promise that answers no ask, or a line that asks without these words ("Plaza at noon?"), books nothing: missed acts,
# counted, never false ones.
_VB, _VE = r"(?<![\w'])", r"(?![\w'])"
# "meet" in a greeting is no ask; nor "come on"
VOW_GREET = re.compile(_VB + r"(?:nice|good|great|glad|pleased|lovely|a pleasure)\s+(?:to\s+)?meet(?:ing)?\s+"
                       r"(?:you|ya|u)" + _VE, re.I)
VOW_INTERJECT = re.compile(_VB + r"(?:come\s+on|c'?mon|oh\s+come)" + _VE, re.I)
# a third person asked to come or meet (relay's ask): the whole clause is set aside
VOW_RELAY = (_VB + r"(?:tell|ask|have|get|send|let)\s+(?!me\b|us\b)[a-z]+(?:\s+[a-z]+)?\s+(?:to\s+)?"
             r"(?:come|meet|visit|find|see|stop|drop|swing)" + _VE + r"[^.,;!?]*")
# a question about a coming that already happened asks no one to come ("Did you come by to see me yesterday?": paid
# run 2's booked comes b014, b029, b053 and b069, and paid run 1's b006, all answered it): its whole clause is set
# aside. Only did/have/had you + a word for the coming itself: "Did you say you'd come tomorrow?" still asks. The clause
# ends at its own punctuation, or where a clause joined to it asks for itself (_VOW_JOIN; Review of #258, F1: "Did you
# find the axe and can you come by tomorrow" asks): with a "can/will/would you" (its joining word may be left out: "did
# u find it can u come by later"), an "I want you" or a "please", or after "so" or a dash with a bare word of coming
# ("did u see my goat so meet me at noon"). After "and", "or" or "but" a bare verb is still the past's own: "Did you
# come and see me yesterday?" asks nothing.
_VOW_JOIN = (r"\s+(?:(?:(?:and|or|but|so|then|because|cause|cuz|[-\u2013\u2014])\s+)?(?:(?:can|could|will|would|won'?t|"
             r"wouldn'?t|shall|should)\s+(?:you|ya|u)|i\s+(?:want|need|'?d\s+like|would\s+like)\s+(?:you|ya|u)|please)|"
             r"(?:so|[-\u2013\u2014])\s+(?:come|cmon|meet|visit|drop|stop|swing|pop|join|let'?s))" + _VE)
VOW_PAST = (_VB + r"(?:did|didn'?t|have|haven'?t|had|hadn'?t)\s+(?:you|ya|u)\s+(?:come|came|visit(?:ed)?|"
            r"drop(?:ped)?|stop(?:ped)?|swing|swung|pop(?:ped)?|find|found|see|seen|meet|met|wait(?:ed)?)" + _VE
            + r"(?:(?!" + _VOW_JOIN + r")[^.,;!?])*")
# the speaker's own coming ("I'll come by"): the player's promise, two-way's, never an ask of the listener
VOW_OWN = re.compile(_VB + r"(?:i'?ll|i\s+will|i'?m|i\s+am|i\s+can|i\s+could|i'?d|i\s+would|let\s+me|i\s+might|"
                     r"i\s+may)\s+(?:be\s+)?(?:come|coming|visit|visiting|drop|stop|swing|pop)" + _VE, re.I)
VOW_MEET = re.compile(_VB + r"(?:meet|meetup|meet-up|date|hang\s+out|get\s+together|catch\s+up)" + _VE, re.I)
VOW_COME = re.compile(_VB + r"(?:come|cmon|visit|drop\s+by|drop\s+in|stop\s+by|stop\s+in|swing\s+by|"
                      r"pop\s+(?:by|over|round|in)|join\s+(?:me|us)|find\s+me|see\s+me|wait\s+for\s+me|wait\s+at)"
                      + _VE, re.I)
# a reply that holds its word back by a condition or a hedge is no promise
VOW_HEDGE = re.compile(_VB + r"(?:if|unless|maybe|perhaps|might|possibly|probably|i suppose|we'?ll see|let'?s see|"
                       r"i'?ll see (?:how|if|what|about)|not sure|i'?ll think|i'?ll try|depends|could be|some ?day|"
                       r"someday|one day|sometime|we shall see)" + _VE, re.I)


def vow_asked(line: str) -> bool:
    """vow-gate: whether the player's line asks its listener to come or to meet: a word for coming or meeting is
    left once the greetings, the "come on"s, a relayed ask's whole clause, a question about the past's whole clause
    and the speaker's own coming are set aside (asks_meet_v1, 707689fd, with a typed curly apostrophe read as the
    plain one, and since R3 its long forms contracted, lexicon.unclip: Steering 2026-12-11 13:33Z, "I will" is
    "I'll"; the past set aside since 126, Steering 2026-12-11 23:55Z and 23:59Z)."""
    text = " " + unclip(line) + " "
    text = VOW_INTERJECT.sub(" ", VOW_GREET.sub(" ", text))
    text = re.sub(VOW_PAST, " ", re.sub(VOW_RELAY, " ", text, flags=re.I), flags=re.I)
    text = VOW_OWN.sub(" ", text)
    return bool(VOW_MEET.search(text) or VOW_COME.search(text))


def vow_hedged(says: str) -> bool:
    """vow-gate: whether a reply holds its word back: an if, a maybe, a "we'll see" (hedge_v1, 1fb6fe54, with a curly
    apostrophe read as the plain one, and since R3 its long forms contracted: "I will try" holds back as "I'll try"
    does, Review of #246)."""
    return bool(VOW_HEDGE.search(unclip(says)))


# plans-1 (engine 83; plan/plans-from-words.md, joon 2026-12-09 01:53Z): the mind fills a promise's slots from the
# words, the engine checks each against the world and carries it out. Step 1's slots are a promise to come's place and
# time. The reading's `where` is the first value below or a place of the map among PLAN_PLACES; its `when` a key of
# PLAN_WHEN: nothing said, at once, or (days from today, tick of the day). A slot that isn't real is dropped
# (Contracts._plan_slots); the clause is 67's `come` with `place` and `at`, due PLAN_WAIT after `at`.
PLAN_ANYWHERE = "wherever {to} is"
PLAN_PLACES = {"market": "at the market", "plaza": "at the plaza", "woods": "in the woods", "field": "at the field",
               "workshop": "at the workshop"}
PLAN_NO_TIME, PLAN_NOW = "no time said", "right away"
# The reading's way out (words read 1, Steering 2026-12-09 02:46Z: 5 of 20 off-map places were read as a listed one):
# a place the words name that the list lacks has a value of its own, which the engine holds as no place.
PLAN_ELSEWHERE = "somewhere not on this list"
# plans-1b (engine 84; words read 2, Steering 2026-12-09 03:06Z: 5 of 20 times between the listed ones were read as
# the nearest listed one): the time is two fields, a day and a time of day, on a grid fine enough that a time has a
# home. `day`: days from today, or None for a day the engine can't hold, which leaves no slot at all (the woods the
# day after tomorrow isn't the woods now). `time`: the tick of the day.
# plans-1c (engine 85; words read 3, Steering 2026-12-09 04:01Z: "this afternoon" and "tonight" were read as "another
# day" 9 times in 120, and 6 of 22 off-map places as a listed one): the day is today unless the words say tomorrow or
# name a later day, and a place is held only when the words name it (plan_named), a rule of the engine's, not of the
# prompt's: over the three reads' 540 rows all 234 right listed places were named in the two lines, and 11 of the 12
# wrong ones were not.
PLAN_LATER = "a later day"
PLAN_DAY = {"today": 0, "tomorrow": 1, PLAN_LATER: None}
PLAN_TIME = {PLAN_NO_TIME: None, PLAN_NOW: None, "morning": 48, "noon": 72, "afternoon": 90, "dusk": 108, "night": 120}
# plan-hours (engine 85; Steering 2026-12-09 03:46Z: night at 20:00 plus the hour's wait was slept through by 19 of 45
# villagers, morning at 08:00 by 13 of 53): a time of day is held in the villager's own day. PLAN_TIME is its usual
# hour; where the villager isn't up for that and the wait, the nearest hour of the time's window (ticks of the day,
# the end not in it) that it is up for. The clause keeps the word (`time`), since its `at` no longer names it.
PLAN_WINDOW = {"morning": (42, 66), "noon": (66, 78), "afternoon": (78, 102), "dusk": (102, 114), "night": (114, 132)}
PLAN_SAID = {"morning": "in the morning", "noon": "at noon", "afternoon": "in the afternoon", "dusk": "at dusk",
             "night": "at night"}
PLAN_WAIT = 6  # ticks past `at` the one who came waits, and the clause's due time: an hour


# plans-2b (engine 87; plan/plans-from-words.md "Step 2b design", Steering 2026-12-09 06:41Z): a villager's reply that
# promises to bring the player food or coin later is held as a `hand` clause with plans' place and time. B's one
# yes/no reading failed on false yeses (2026-12-05: someone else gives, the villager asks; results/raw/b-bring), so
# every slot is a listed field with a way out, and the engine checks each against the words (Contracts._bring_land).
# It is a second reading beside `vow`, whose prompt stays as words read 4 read it, asked only where the line or the
# reply names a good (bring_goods): each good's words are fixed here, and a good the lists lack is unheld.
BRING_ATTEMPT = 8  # the reading's mind event, beside the vow reading's (VOW_ATTEMPT) on the same reply
BRING_WORDS = {"food": ("food", "bread", "loaf", "loaves", "meal", "meals", "stew", "grain", "flour", "fish",
                        "something to eat"),
               "coin": ("coin", "coins", "money")}
BRING_ELSE = "something not on this list"
BRING_GIVER_ELSE = ("someone else", "nobody")
BRING_COUNT = ("1", "2", "3", "more")
BRING_COUNT_WORDS = {2: ("2", "two", "couple"), 3: ("3", "three")}
BRING_BACK = ("nothing asked back", "asks something back")
BRING_SLOT = 108  # with no time said it is owed by the next dusk a delivery's window off, as a promise of food is


def bring_goods(*lines: str) -> list:
    """plans-2b: the goods any of `lines` names, by BRING_WORDS, as whole words."""
    return [g for g, words in BRING_WORDS.items()
            if any(re.search(rf"\b{re.escape(w)}\b", x or "", re.I) for w in words for x in lines)]


def bring_named(line: str, reply: str) -> list:
    """plans-2b (Steering 2026-12-09 07:07Z): the goods a promise to bring may hold: those the reply names; where it
    names none, those the player's line names. A reply that names another good than the line wins."""
    return bring_goods(reply) or bring_goods(line)


def bring_count(count, *lines: str) -> int | None:
    """plans-2b: the count the engine holds for the reading's `count`: 1; 2 or 3 only where the lines say that
    number, else 1; None (nothing held) for "more" or anything unlisted."""
    if count not in BRING_COUNT[:3]:
        return None
    n = int(count)
    said = n > 1 and any(re.search(rf"\b{re.escape(w)}\b", x or "", re.I) for w in BRING_COUNT_WORDS[n] for x in lines)
    return n if said else 1


def bring_prompt(who: str, to: str, line: str, reply: str, where: list) -> str:
    """plans-2b: the `bring` reading's whole prompt: the player's line, the villager's reply to it, and one question
    a field. Who gives and what are fields of their own, each with a way out."""
    giver = [who, to, *BRING_GIVER_ELSE]
    return (f'Reply with JSON only: {{"giver":"{"|".join(giver)}","what":"{"|".join((*BRING_WORDS, BRING_ELSE))}",'
            f'"count":"{"|".join(BRING_COUNT)}","back":"{"|".join(BRING_BACK)}","where":"{"|".join(where)}",'
            f'"day":"{"|".join(PLAN_DAY)}","time":"{"|".join(PLAN_TIME)}"}}'
            f'\n\n{to} said to {who}: "{line}"\n{who} answered: "{reply}"\n\n'
            f"giver: in {who}'s answer, who is going to give, bring, fetch, hand over or pay something later? {who}"
            f" where {who} says that {who} will, or agrees to where {to} asked {who} to. {to} where {who} asks {to}"
            f" for something or says {to} owes it. \"someone else\" where {who} says another person will give it, or"
            f" only says where it can be had. \"nobody\" for a refusal, a maybe or a someday, for something {who}"
            f" hands over right now or already gave, and where nothing is to be given.\n"
            f"what: the thing to be given. food for anything to eat; coin for coin or money; \"{BRING_ELSE}\" for"
            f" anything else, for only a visit or a meeting, and where giver is nobody.\n"
            f"count: how many, 1 where no number is said, \"more\" for more than 3.\n"
            f"back: \"{BRING_BACK[1]}\" where it is given for a price, a payment, a trade or a favour in return, in"
            f" either line; else \"{BRING_BACK[0]}\".\n"
            f"where: the place the two lines settle for the handing over; \"{where[0]}\" where no place is named;"
            f" \"{PLAN_ELSEWHERE}\" for a place the list lacks.\n"
            f"day: today unless the words say tomorrow or name a later day.\n"
            f"time: the time of day the two lines settle; \"{PLAN_NO_TIME}\" where none is named.")


def plan_words(c: dict, at: int, ticks_per_day: int) -> str:
    """A clause's place and time as a note or a record line says them, `at` its time as it stands: "in the woods at
    dusk on Day 2"."""
    time, day = PLAN_SAID.get(c.get("time")), f"on {day_name(at, ticks_per_day)}"
    return " ".join(x for x in (PLAN_PLACES.get(c.get("place")), f"{time} {day}" if time else day) if x)


def plan_named(place: str, *lines: str) -> bool:
    """plans-1c: whether any of `lines` names `place` as a place: its name as a word ("the woods", "fields"), and not
    as a day's ("market day", "market-day")."""
    return any(re.search(rf"\b{re.escape(place)}s?\b(?![\s-]+day)", x or "", re.I) for x in lines)


def plan_unheld(out: dict, line: str, says: str, place: str | None, time: str | None) -> str | None:
    """vow-hold (Steering 2026-12-11 05:58Z, plan/living-main-steering.md "the vow fallback"; joon's play 2, a date
    "6pm in the woods" held as a plain come and "kept" five hours early elsewhere): why a promise to come whose
    reading said yes is words only, or None where it is held. The words name a place or a time of day the clause
    that would be made (`place`, `time`: what _plan_slots held) doesn't hold: a later day ("later_day"), tomorrow at
    a named place with no time of day ("no_time"), a time of day or a named place it isn't up for or can't reach
    ("unheld"). A place counts as named as plans-1c holds one (a listed place the two lines name); a come that names
    neither place nor time keeps G2's bedtime tomorrow."""
    def val(k):
        v = out.get(k) if isinstance(out, dict) else None
        return v if isinstance(v, str) else None
    where, day, word = val("where"), val("day"), val("time")
    named = where if where in PLAN_PLACES and plan_named(where, line, says) else None
    timed = word if PLAN_TIME.get(word) is not None else None
    if day == PLAN_LATER:
        return "later_day"
    if named and day == "tomorrow" and timed is None:
        return "no_time"
    if (named and place != named) or (timed and time != timed):
        return "unheld"
    return None


# R3 (core 2, slots anchored in the words; Steering 2026-12-11 13:33Z): the clock hours that carry each of plans' times
# of day (asiimov/lexicon). Broad, since a time is only ever dropped: a word for a near hour only fails to drop it.
PLAN_HOURS = {"morning": frozenset(range(4, 12)), "noon": frozenset(range(11, 14)), "afternoon": frozenset(range(12, 18)),
              "dusk": frozenset(range(16, 20)), "night": frozenset((*range(19, 24), *range(0, 4)))}


def plan_anchor(out, line: str, says: str, hour_now: int, day_now: int | None = None) -> tuple:
    """R3 (core 2; Steering 2026-12-11 13:33Z): a plan reading's fields as the engine holds them, and the slots it
    dropped (`unsaid`). A day (tomorrow or a later day) or a time of day that neither the player's line nor the reply
    carries (lexicon.day_carried, hours_carried) falls to plans' own unset: today, and no time said. Only ever a
    veto: nothing a reading left unset is filled. The place is plans-1c's already (plan_named). `hour_now`: the
    clock's hour as the reply was said, for "now"; `day_now`: its day as the clock names it, for "on Day 2"."""
    if not isinstance(out, dict):
        return out, []
    text, held, unsaid = f"{line}\n{says}", dict(out), []
    if out.get("day") in ("tomorrow", PLAN_LATER) and not day_carried(out["day"], text, day_now):
        held["day"] = "today"
        unsaid.append("day")
    time = out.get("time")
    if isinstance(time, str) and time in PLAN_HOURS and not hours_carried(text, hour_now) & PLAN_HOURS[time]:
        held["time"] = PLAN_NO_TIME
        unsaid.append("time")
    return held, unsaid


def plan_where(to: str, places) -> list:
    """The `where` values a plan reading may answer in a world with these places."""
    return [PLAN_ANYWHERE.format(to=to)] + [p for p in PLAN_PLACES if p in places] + [PLAN_ELSEWHERE]


def plan_prompt(who: str, to: str, line: str, reply: str, where: list) -> str:
    """plans-1: the `vow` reading's whole prompt in a world with `plans`: the player's line, the villager's reply to
    it, and the questions. `come` is G2's question, with a meeting agreed to; `where`, `day` and `time` are read from
    both lines, since the place is often in the one the reply agrees to."""
    return (f'Reply with JSON only: {{"{VOW_KEY}":"no|yes","where":"{"|".join(where)}","day":"{"|".join(PLAN_DAY)}",'
            f'"time":"{"|".join(PLAN_TIME)}"}}'
            f'\n\n{to} said to {who}: "{line}"\n{who} answered: "{reply}"\n\n'
            f"{VOW_KEY}: does {who}'s answer promise that {who} will come to {to} or meet {to} later? A promise is"
            f" {who} saying that {who} will come to {to}, find, visit or meet {to}, be somewhere for {to}, stop by or"
            f" drop by, or agreeing to do so where {to} asked for it, whether or not a reason or a time is given. That"
            f" is yes. A refusal, or only a maybe or a someday with no word that {who} will come, is no. {who}"
            f" promising to do something else for {to}, saying that someone else will come, asking {to} to come to"
            f" {who} with no word of when {who} will be there, or telling of a visit {who} already made, is no.\n"
            f"where: the place {who} is to come to, as the two lines name it and {who}'s answer leaves it. With no"
            f" place named it is \"{where[0]}\". A place named that is none of the listed ones is"
            f" \"{PLAN_ELSEWHERE}\": never the nearest listed one.\n"
            f"day: the day {who} is to be there, as the two lines name it and {who}'s answer leaves it: \"tomorrow\""
            f" where the words say tomorrow, \"{PLAN_LATER}\" where they name a day after tomorrow, and otherwise"
            f" \"today\".\n"
            f"time: the time of day {who} is to be there, as the two lines name it and {who}'s answer leaves it. Now,"
            f" at once or straight away is \"{PLAN_NOW}\". Midday is noon; evening, sundown, sunset or nightfall is"
            f" dusk; tonight, after supper or after dark is night. With no time of day named it is"
            f" \"{PLAN_NO_TIME}\".\n"
            f"If {VOW_KEY} is no, where is \"{where[0]}\", day is \"today\" and time is \"{PLAN_NO_TIME}\".")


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

    # ------------------------------------------------------------------ Engine 158 (F-B): a promise of work
    def _work_route(self) -> str | None:
        """Where a kept work clause's food goes ("hirer" or "for"), or None in a world whose contracts stake has no
        `work` key on (WORK_ROUTES; a value it doesn't name is off)."""
        cfg = self._contract_params()
        v = cfg.get("work") if cfg is not None else None
        return WORK_ROUTES.get(v) if type(v) in (int, str) else None

    def _food_owed(self, a: dict) -> int:
        """Engine 158 (F-B, Wave F 01 F1.1c): the food `a` owes under its open promises of goods (hand clauses, a work
        clause's follow-on among them), which a farmer's sale should keep back (Economy._food_keep counts nothing owed,
        so a hired farmer sold the food it owed its hirer). 0 where the work key is off."""
        if self._work_route() is None:
            return 0
        return sum(r["clauses"][i]["what"].get("food", 0) for r, i in self._owed(a["id"])
                   if r["clauses"][i]["kind"] == "hand")

    def _hire_x(self, c: dict) -> str:
        """Engine 158: the work a work clause (or an offer's `later.work`) names, in words: "2 stretches of work at the
        field plot for Rodelu Isvone"."""
        from .goods import SOURCE_WORDS
        r, agents, n = self.source(c["source"]), self.state["agents"], c["units"]
        where = SOURCE_WORDS[r["kind"]]["name"] if r is not None else "a field plot"
        who = agents[c["for"]]["name"] if 0 <= c["for"] < len(agents) else "someone"
        return f"{n} stretch{'' if n == 1 else 'es'} of work at {where} for {who}"

    def _work_ticks(self, a: dict, sid: int, units: int) -> int:
        """Engine 158: the ticks `a` needs from where it stands to do `units` units of work at source `sid`: the walk
        there, and each unit at its pace now (Economy._work_rate, the source's trade's)."""
        from .worldmap import travel_ticks
        r = self.source(sid)
        row = self._work()["sources"][r["kind"]]
        return travel_ticks(self._pos(a), r["at"]) + units * -(-row["effort"] // max(1, self._work_rate(a, row["job"])))

    def _work_start(self, c: dict) -> int:
        """Engine 158: the tick from which the worker of open work clause `c` sets out, from work too: the units it
        still owes and the walk, an hour before its due time (LAST_HOUR)."""
        o = self.state["agents"][c["by"]]
        return c["due"] - LAST_HOUR - self._work_ticks(o, c["source"], c["units"] - len(c["done"]))

    def _work_limit(self, a: dict, t: dict, later: dict, landing: bool) -> str | None:
        """Engine 158: why work `t` would owe `a` (`later.work`) can't be promised, or None: the key is on, the source
        a plot (a kind of source with no good), the one it is for of `a`'s household and not `t`, `t` an adult with no
        other work owed; and as the offer lands, the plot yields today and the due time leaves `t` the walk and the
        units at its pace now, an hour before (the receipt's words, the offer's own reasons)."""
        w, agents, tick = later["work"], self.state["agents"], self.state["tick"]
        r = self.source(w["source"]) if self._work_route() is not None and self._work() else None
        if r is None or "good" in self._work()["sources"][r["kind"]] or not w["for"] < len(agents) \
                or w["for"] == t["id"] or w["for"] not in self.state["families"][a["family"]]["members"] \
                or t["role"] in ("child", "elder"):
            return "not theirs to give"
        if any(rr["clauses"][j]["kind"] == "work" for rr, j in self._owed(t["id"])):
            return "already promised"
        if landing and not self._food_yield(t):
            return "no use for it"
        if landing and later["due"] - tick < LAST_HOUR + self._work_ticks(t, w["source"], w["units"]):
            return "due too soon"
        return None

    def _hire_of(self, a: dict) -> tuple | None:
        """Engine 158: the work `a` is out to do now (`hired`: an open work clause it set out on, or a broken one it is
        making good), as (record or None, clause index, the clause as it stands, breach or None), or None."""
        h = a.get("hired")
        if h is None:
            return None
        if "breach" in h:
            m = next((m for m in self.state.get("contracts", {}).get("mending", []) if m["breach"] == h["breach"]), None)
            return None if m is None else (None, self.events[h["breach"]].data["clause"], m, h["breach"])
        rec = self._contract(h["contract"])
        c = rec["clauses"][h["clause"]] if rec is not None else None
        return None if c is None or c["state"] != "open" else (rec, h["clause"], c, None)

    def _breach_row(self, bid: int) -> Breach:
        b = self.events[bid]
        d, made = b.data, self._breach_clause(bid)
        return Breach(bid, b.actor, d["to"], d["contract"], d["clause"], made["kind"], bool(d.get("owed")),
                      freeze(d.get("owed") or {}), freeze(made.get("what") or {}),
                      freeze(self._still_owed(bid) if "owed" in d else {}),
                      bool(self._payments(d["contract"], d["clause"])), freeze(made))

    def _facts(self, a: int, b: int) -> Between:
        ids = self._unmended(a, b) + self._unmended(b, a)
        return between(self.state, tuple(self._breach_row(i) for i in ids), a, b)

    def _own_facts(self, a: int) -> OwnWord:
        return own_word(self.state, tuple(self._breach_row(i) for i in self._unmended(a)), a)

    def _core_link(self, a: dict, line: str, since: int) -> list:
        """core-outcome (Steering 2026-12-11 04:52Z, plan/living-main-steering.md): the clauses of promise a core line
        a reflection promotes speaks of. Steering found a loan remembered without its payment (Ritaro's dawn, seed
        18 t184, results/raw/living/speed-105/): the line lasts for days, and nothing beside it said the coin came.
        A line with a promise's words (CORE_PROMISE) that isn't word of what someone said (CORE_HEARSAY) speaks of
        every contract between its author and a person it names (one person a mention) that was made, kept, broken
        or made good since the author last slept: each clause with a due time, oldest first, with how it has ended
        so far (from the log). [] for any other line, and in a world without promises."""
        from .memory import named_people
        if "contracts" not in self.state or not CORE_PROMISE.search(line) or CORE_HEARSAY.search(line):
            return []
        agents = self.state["agents"]
        who = {next(iter(g)) for g in named_people(line, agents, a["id"]) if len(g) == 1}
        if not who:
            return []
        cids = set()
        for e in reversed(self.events):
            if e.tick <= since:
                break
            cid = e.id if e.kind == "contract" else e.data.get("contract") if e.kind in CORE_END else None
            if cid is not None:
                cids.add(cid)
        out = []
        for cid in sorted(cids):
            d = self.events[cid].data
            ps = d["parties"]
            if a["id"] not in ps or not ({p for p in ps if p != a["id"]} & who):
                continue
            for k, c in enumerate(d["clauses"]):
                if c["due"] is not None:
                    out.append({"c": cid, "k": k, "by": c["by"], "to": c["to"], "kind": c["kind"], "what": c["what"],
                                "end": None})
        if out:
            ends = {(x["c"], x["k"]): x for x in out}
            for e in self.events[min(ends)[0]:]:
                x = ends.get((e.data.get("contract"), e.data.get("clause"))) if e.kind in CORE_END else None
                if x is not None:
                    x["end"] = self._core_end_of(e)
        return out

    def _core_end_of(self, e) -> list:
        return [CORE_END[e.kind], e.tick] + ([1] if e.kind == "kept" and e.data.get("alone") else [])

    def _core_end(self, eid: int):
        """core-outcome: a clause a core memory speaks of has ended (kept, broke) or been made good: what came of it
        is kept beside the line (agent["core_refs"]), as the log says it."""
        e = self.events[eid]
        key = (e.data["contract"], e.data["clause"])
        for a in self.state["agents"]:
            for refs in a.get("core_refs", ()):
                for x in refs:
                    if (x["c"], x["k"]) == key:
                        x["end"] = self._core_end_of(e)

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
        from .sim import TICKS_PER_DAY, offer_empty, offer_side
        due = self._due(later["due"], said)
        # Engine 158 (F-B): work the receiver owes is on its side, by the due time; coin paid after it a slot later
        paid = self._due(next_slot(later["due"], TICKS_PER_DAY), said) if later.get("pay_after") else due
        work = [f"{self._hire_x(later['work'])} {due}"] if later.get("work") else []

        def side(now, then, mine, when, more=()):
            parts = ([] if offer_empty(now) else [offer_side(now, mine) + " now"]) \
                + ([offer_side(then, mine) + " " + when] if then else []) + list(more)
            return " and ".join(parts)
        return side(give, later["give"], False, paid), side(want, later["want"], yours, due, work)

    def _promise_said(self, give: dict, want: dict, later: dict) -> str:
        """The offer as the one who makes it would say it: the engine's words, kept as the occasion's detail."""
        g, w = self._terms(give, want, later, True)
        return f"I ask you for {w}." if not g else f"I promise you {g}." if not w else f"I offer you {g} for {w}."

    def _promise_tail(self, who: str, give: dict, want: dict, later: dict, family: str, choice: str,
                      between: str = "") -> str:
        """The answer's tail for a keyed offer with a promise in it (offer_tail's manner; Engine 156 (F4): `between`
        as there)."""
        from . import sim as S
        g, w = self._terms(give, want, later, True, said=True)
        said = f" {who} asks you for {w}." if not g else f" {who} promises you {g}." if not w \
            else f" {who} offers you {g} for {w}."
        to = S.answer_to(who)
        return (said + (f" {who}'s family: {family}." if family else "") + between + f" You answer {to} now." + choice
                + S.says_next(to))

    def _promise_choice(self, held, why, name: str, give: dict, want: dict, later: dict, given: int,
                        refused: int) -> str:
        """What the listener's words go with (offer_choice's manner): the answer its nature already gave, with what
        it hands over now and what each then owes the other; or why nothing can be agreed."""
        from .sim import OFFER_WHY, TICKS_PER_DAY, offer_empty, offer_side, talk_record_line
        due = self._due(later["due"], said=True)
        paid = self._due(next_slot(later["due"], TICKS_PER_DAY), said=True) if later.get("pay_after") else due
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
            owed = ([f"they owe you {offer_side(later['give'])} {paid}"] if later["give"] else []) \
                + ([f"you owe them {offer_side(later['want'])} {due}"] if later["want"] else []) \
                + ([f"you owe them {self._hire_x(later['work'])} {due}"] if later.get("work") else [])  # Engine 158
            text = " You have already made up your mind: you agree. " \
                + " ".join(x[0].upper() + x[1:] + "." for x in now + owed)
        else:
            text = " You have already made up your mind: you turn it down. Tell them no."
        return text + talk_record_line(name, given, refused, standing="") + CLOSE

    def _standing(self, f: Between, a: dict, sp: dict) -> tuple[str, str]:
        """The record's standing and its unheld suffix. Never deny an unmended breach."""
        if not f.contracts:
            return OWE_NOTHING, ""
        i, j = a["id"], sp["id"]
        mine = [f"You owe {sp['name']} {x}." for x in self._owed_said(f, i, j)]
        theirs = [f"{sp['name']} owes you {x}." for x in self._owed_said(f, j, i)] + self._tw_comes(f, sp, a)
        unheld = "".join(" " + x for x in self._tw_unheld_said(f, a, sp))
        i_broke, they_broke = wronged(f, j, i), wronged(f, i, j)
        if not (mine or theirs):
            nothing = "" if i_broke else f" You owe {sp['name']} nothing." if they_broke else OWE_NOTHING
            return nothing + unheld, unheld
        said = mine + ([STANDS] if mine else [] if i_broke else [f"You owe {sp['name']} nothing."]) \
            + (theirs or ([] if they_broke else [f"{sp['name']} owes you nothing."]))
        return " " + " ".join(said) + unheld, unheld

    def _nothing_stands(self, f: Between, a: dict, sp: dict) -> bool:
        i, j = a["id"], sp["id"]
        return not (goods_owed(f, i, j) or goods_owed(f, j, i) or any(c.tw for c in comes_owed(f, j, i))
                    or wronged(f, j, i) or wronged(f, i, j))

    def _own_promises(self, w: OwnWord, a: dict) -> list | None:
        """own-promises (Steering 2026-12-08 08:15Z, after the real-minds rerun on 78): the lines of an answer's
        "# My promises" section, what `a` itself owes anyone under open clauses and the words it broke to anyone and
        hasn't made good, newest first, up to PROMISES_SHOWN, in contract-1's words; empty where there is none, and
        the prompt then has no section (Steering 08:46Z: no new engine sentence in every answer, L50). None in a
        world without promises. The answer's tail states only what the listener and the speaker
        owe each other, so "Do you owe anyone anything?" got "no" beside a clause open to someone else (2 of the
        rerun's misses). No reading of the line."""
        from .sim import offer_side
        if not w.contracts:
            return None
        agents, items = self.state["agents"], []
        for c in owed_all(w):
            name = agents[c.to]["name"]
            due = "when we next meet" if c.carried else self._due(c.due, said=True)
            items.append((c.contract, f"I promised to {self._plan_verb(c.terms, name)} {self._plan_x(c.terms, True)}."
                          if c.timed and not c.carried else f"I promised to come and find {name} {due}."
                          if c.kind == "come" else f"I promised {name} {self._hire_x(c.terms)} {due}."
                          if c.kind == "work" else f"I owe {name} {offer_side(c.what)} {due}."))
        for b in w.breaches:
            name, due = agents[b.to]["name"], self._plan_x(b.terms)
            missed = (f"go to find them {due} as I promised" if b.kind == "come" else
                      f"do the {self._hire_x(b.terms)} I promised {due}" if b.kind == "work" else  # Engine 158
                      f"hand them the {offer_side(b.owed)} I promised {due}")
            end = f"I still owe them {offer_side(b.left)} of it." if b.paid else "I haven't made good."
            items.append((b.event, f"I broke my word to {name}: I didn't {missed}, and {end}"))
        items.sort(key=lambda x: -x[0])
        lines = [t for _, t in items[:PROMISES_SHOWN]]
        if len(items) > PROMISES_SHOWN:
            lines.append(f"And {len(items) - PROMISES_SHOWN} more.")
        return lines

    def _owe_settled(self, f: Between, a: dict, sp: dict) -> list | None:
        """The settled field for a typed claim only where the ledger can truthfully deny it."""
        if f.contracts and self._possessed(sp) and self._nothing_stands(f, a, sp) and not owed(f, a["id"], sp["id"]):
            return [OWE_SETTLED[0], OWE_SETTLED[1].format(who=sp["name"])]
        return None

    def _kept_to(self, a: dict, sp: dict):
        """contract-2b: the latest promised clause `a` handed `sp` (its `kept`, or the `mended` that made good one it
        broke) since `sp` last woke, or None. The settled answer then names it (KEPT_LINES)."""
        since = sp.get("wake_tick") or 0
        for e in reversed(self.events):
            if e.tick < since:
                return None
            if e.kind in ("kept", "mended") and e.actor == a["id"] and e.data["to"] == sp["id"] and e.data["gives"]:
                return e
        return None

    def _owed_said(self, f: Between, by: int, to: int) -> list:
        """What `by` owes `to` under open clauses, each as it is said: "5 coin by noon tomorrow". A clause that
        kept missing has no due time left: it is handed over "when you next meet"."""
        from .sim import offer_side
        return [(self._hire_x(c.terms) if c.kind == "work" else offer_side(c.what)) + " "  # Engine 158: work, in words
                + ("when you next meet" if c.carried else self._plan_x(c.terms, True)) for c in goods_owed(f, by, to)]

    def _owed_state(self, f: Between, a: dict, sp: dict, stated: bool) -> list | None:
        """Open with the speaker's debt only when the builder states it in the answer."""
        if not f.contracts or not stated:
            return None
        debts = self._owed_said(f, sp["id"], a["id"])
        return [OWED_TO, " and ".join(debts)] if debts else None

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
        if "work" in later:  # Engine 158 (F-B): work `t` would owe `a`
            return self._work_limit(a, t, later, landing)
        return None

    def _unmended(self, by: int, to: int | None = None) -> list[int]:
        """own-promises-2 (Steering 2026-12-09 13:54Z): every `breach` by which `by` broke its word (to `to`, or to
        anyone) that no `mended` cites, oldest first, read from the events. A pair may hold any number: contract-3's
        wronged villager may lend again (its yes halved, by nature), and the belief "broke:<by>" holds only the
        latest cause. Kept as an index over the log, built forward from the last event read; not world state."""
        ix = self.__dict__.get("_unmended_ix")
        if ix is None or ix[0] is not self.events or ix[1] > len(self.events):
            ix = self.__dict__["_unmended_ix"] = [self.events, 0, {}]
        held = ix[2]
        for e in self.events[ix[1]:]:
            if e.kind == "breach":
                held.setdefault(e.actor, []).append(e.id)
            elif e.kind == "mended":
                b = self.events[e.data["breach"]]
                if e.data["breach"] in held.get(b.actor, ()):
                    held[b.actor].remove(e.data["breach"])
        ix[1] = len(self.events)
        return [i for i in held.get(by, ()) if to is None or self.events[i].data["to"] == to]

    def _payments(self, cid: int, i: int, after: int = -1) -> list[int]:
        """part B (Steering 2026-12-11 15:35Z): the receipts of the gives that were paid toward clause `i` of contract
        `cid` (their `toward`), oldest first, those after event `after` only. Read from the events and kept as an
        index over the log, built forward from the last event read, as _unmended's is; not world state."""
        ix = self.__dict__.get("_paid_ix")
        if ix is None or ix[0] is not self.events or ix[1] > len(self.events):
            ix = self.__dict__["_paid_ix"] = [self.events, 0, {}]
        for e in self.events[ix[1]:]:
            if e.kind == "receipt" and "toward" in e.data:
                ix[2].setdefault(tuple(e.data["toward"]), []).append(e.id)
        ix[1] = len(self.events)
        return [r for r in ix[2].get((cid, i), ()) if r > after]

    def _left(self, terms: dict, paid: list) -> dict:
        """part B: what a clause made as `terms` still owes after the gives whose receipts are `paid`; a count paid in
        full is left out."""
        left = dict(terms)
        for r in paid:
            d = self.events[r].data
            g = GIVE_GOOD[d["action"]]
            left[g] = left.get(g, 0) - d["pays"]
        return {k: v for k, v in left.items() if v}

    def _still_owed(self, bid: int) -> dict:
        """part B: what the clause breach `bid` broke still owes: what it promised (the breach's `owed`) less what gives
        paid toward it, before the breach or since."""
        b = self.events[bid]
        return self._left(b.data["owed"], self._payments(b.data["contract"], b.data["clause"]))

    def _pay_pick(self, a: dict, to: int, g: str) -> tuple | None:
        """part B: the debt a give of good `g` by `a` to `to` is paid toward, in `settle`'s order but only among the
        debts that still owe some `g`. Settle itself may hand another good first: with food due before coin, a coin
        give pays the coin clause, where settle would hand the food. That is the open clause of goods `a` owes `to`,
        due soonest, that still owes some `g`; with none, the latest word `a` broke to `to` and hasn't made good that
        that still leaves some `g` owed (never the player's half of a missed meeting, as settle's rule, nor an open
        clause on the player's own word, two-way's, kept by its own rule). A promise to bring to a place and hour
        (plans-2b) or on the player's own word (two-way) is kept by its own rules while it stands; once broken, a
        clause of goods is a debt like any other. (record or None, contract, clause, breach or None, what is still
        owed), or None."""
        if self._contract_params() is None:
            return None
        for r, i in self._owed(a["id"], to):
            c = r["clauses"][i]
            if c["kind"] != "come" and "tw" not in c and "at" not in c and c["what"].get(g, 0) > 0:
                return r, r["id"], i, None, dict(c["what"])
        for bid in reversed(self._unmended(a["id"], to)):
            left, made = self._still_owed(bid), self._breach_clause(bid)
            if left.get(g, 0) > 0 and not made.get("mine"):
                b = self.events[bid]
                return None, b.data["contract"], b.data["clause"], bid, left
        return None

    def _breach_clause(self, bid: int) -> dict:
        """The clause that `breach` event `bid` broke, as the contract's own event made it."""
        d = self.events[bid].data
        return self.events[d["contract"]].data["clauses"][d["clause"]]

    def _broken_to(self, t: dict, by: int) -> int | None:
        """The latest `breach` by which `by` broke its word to `t` itself and hasn't made good, or None (_unmended:
        a pair may hold more than one). A breach `t` only heard of is no such thing."""
        held = self._unmended(by, t["id"])
        return held[-1] if held else None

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
        if not marked and self._vouched(t, a["id"]):  # Engine 157 K2: one `t` has heard kept its word
            return min(100, credit * self._standing_stake()["vouch_credit"] // 100)
        return credit * cfg["heard_credit"] // 100 if marked else credit

    def _vouched(self, t: dict, by: int) -> bool:
        """Engine 157 K2 (--standing): whether `t` vouches for `by`: it holds that `by` kept its word (kept:, heard of:
        _heard_kept) and neither that it broke one nor that it paid late. Then `by`'s credit with `t` (_credit) and its
        plea's odds (_between_limit) are the stake's vouch_credit percent of what they were, capped."""
        b = t["beliefs"]
        return self._standing_stake() is not None and f"kept:{by}" in b and f"broke:{by}" not in b \
            and f"late:{by}" not in b

    def _unkept(self, x: dict, by: int):
        """Engine 157 K2: `x` now holds that `by` broke its word, so no longer that `by` keeps it: kept: goes with its
        cause wherever broke: is written (a heard breach, a first-hand one, a mend that leaves another standing)."""
        x["beliefs"].pop(f"kept:{by}", None)
        x["belief_causes"].pop(f"kept:{by}", None)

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
        hire = later.get("work")
        if hire is not None:  # Engine 158 (F-B): the work the receiver owes, at its source's place, for whom it is for
            from .sim import TICKS_PER_DAY
            if later.get("pay_after"):  # PC-5: the coin promised for it falls due a slot after it (void if it breaks)
                pay = next(c for c in clauses if c["state"] == "open" and c["by"] == sp["id"])
                pay["due"], pay["after"] = next_slot(later["due"], TICKS_PER_DAY), len(clauses)
            clauses.append({"by": t["id"], "to": sp["id"], "kind": "work", "what": {}, "due": later["due"],
                            "state": "open", "event": None, "for": hire["for"], "source": hire["source"],
                            "place": self._work()["sources"][self.source(hire["source"])["kind"]]["place"],
                            "units": hire["units"], "done": []})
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

    # ------------------------------------------------------------------ contract-3: a promise between two villagers
    def _betweening(self) -> bool:
        cfg = self._contract_params()
        return cfg is not None and bool(cfg["between"])

    def _between_limit(self, y: dict, x: dict) -> int:
        """contract-3: under what roll (of 1000) `y`'s nature says yes to `x`'s plea, as T1 is drawn (_t1_limit): the
        stake's base, half its agreeableness and a quarter of how it feels about `x`; `heard_credit` percent of that
        where `y` holds that `x` broke a word (heard of it, or broke it to `y` and paid late), as _credit has it."""
        from .sim import _clamp
        cfg = self._contract_params()
        limit = _clamp(cfg["between_base"] + y["traits"]["agreeableness"] // 2
                       + y["relationships"].get(str(x["id"]), {}).get("affinity", 0) // 4)
        marked = f"broke:{x['id']}" in y["beliefs"] or f"late:{x['id']}" in y["beliefs"]
        if not marked and self._vouched(y, x["id"]):  # Engine 157 K2: one `y` has heard kept its word
            return min(1000, limit * self._standing_stake()["vouch_credit"] // 100)
        return limit * cfg["heard_credit"] // 100 if marked else limit

    def _between_talk(self, a: dict, b: dict, tid: int):
        """contract-3: the talk `tid` between `a` and `b` has just happened; each may plead with the other."""
        for x, y in ((a, b), (b, a)):
            self._between_ask(x, y, tid)

    def _between_ask(self, x: dict, y: dict, tid: int):
        """contract-3 (plan/contract-3-design.md; Steering 2026-12-07 23:59Z): `x`, short of food today, asks `y`, whom
        it is talking with, by rule. No mind is asked whether to ask or whether to agree. The need is the world's:
        `x` holds fewer meals than it will eat before bed (_meals_left_today), it has asked nobody today, and neither
        is a child or a body a player holds. The terms are contract-1's: `y` bears it no grudge and no promise is
        open between them. What is asked follows `y`'s goods: one that can spare food lends 1 now for the stall's
        price in coin by the next noon or dusk at least PROPOSE_LEAST off ("lend"); one with none to spare but food
        coming by then promises 1 food then ("later"); with neither, `x` asks nothing. The answer is one keyed draw
        on `y`'s nature (_between_limit), except to one that broke its word to `y` and hasn't made good: no. A
        `plea` event holds it all; a yes opens the record (`between`, a villager's own word on both sides), and its
        words are said after, by rule (Voice._plea_queue)."""
        from .sim import TICKS_PER_DAY, offer_side
        from .sim_deals import OFFER_KEEP_FOOD, OFFER_MIN_AFFINITY
        if "child" in (x["role"], y["role"]) or x["asleep"] or y["asleep"] or self._possessed(x) or self._possessed(y):
            return
        tick = self.state["tick"]
        day, rec = tick // TICKS_PER_DAY, self.state.setdefault("contracts", {"open": []})
        if rec.get("asked", {}).get(str(x["id"])) == day or x["inv"]["food"] >= self._meals_left_today(x):
            return
        if y["relationships"].get(str(x["id"]), {}).get("affinity", 0) < OFFER_MIN_AFFINITY \
                or self._between(x["id"], y["id"]):
            return
        due = next_slot(tick, TICKS_PER_DAY)
        while due - tick < PROPOSE_LEAST:
            due = next_slot(due, TICKS_PER_DAY)
        rule = "lend" if y["inv"]["food"] - T1_FOOD >= OFFER_KEEP_FOOD else "later" if self._food_coming(y, due) else None
        if rule is None:
            return
        rec["asked"] = {k: v for k, v in rec.get("asked", {}).items() if v == day} | {str(x["id"]): day}
        price = self._price()
        data = {"to": y["id"], "rule": rule, "due": due, "price": price}
        if self._wronged(y, x["id"]):
            data |= {"yes": 0, "why": "broke word"}
        else:
            stream = f"between:{y['id']}:{x['id']}"
            roll, limit = self.rng.at(stream, tick, 0, 999), self._between_limit(y, x)
            data |= {"yes": int(roll < limit), "stream": stream, "index": tick, "roll": roll, "limit": limit,
                     **({"vouch": 1} if self._vouched(y, x["id"]) else {})}  # Engine 157 K2: the limit was vouched up
        if data["yes"] and rule == "lend":
            y["inv"]["food"] -= T1_FOOD
            x["inv"]["food"] += T1_FOOD
        pid = self._emit("plea", "rule", x["id"], data, [tid])
        when = self._due(due)
        if not data["yes"]:
            self._note(x["id"], f"asked {y['name']} for food, and they said no")
            self._note(y["id"], f"{x['name']} asked me for food, and I said no")
            self._claim(x, y, "ask_refused", pid)
        else:
            food, coin = {"food": T1_FOOD}, {"coin": price}
            clauses = ([{"by": y["id"], "to": x["id"], "kind": "hand", "what": food, "due": None, "state": "done",
                         "event": pid},
                        {"by": x["id"], "to": y["id"], "kind": "hand", "what": coin, "due": due, "state": "open",
                         "event": None}] if rule == "lend"
                       else [{"by": y["id"], "to": x["id"], "kind": "hand", "what": food, "due": due, "state": "open",
                              "event": None}])
            cid = self._emit("contract", "rule", x["id"], {"parties": [x["id"], y["id"]], "with": y["id"],
                                                           "clauses": [dict(c) for c in clauses], "proposed": 1,
                                                           "between": pid}, [tid, pid])
            rec["open"].append({"id": cid, "made": tick, "parties": [x["id"], y["id"]], "clauses": clauses})
            if rule == "lend":
                self._note_weighed(x["id"], f"borrowed {offer_side(food)} from {y['name']}; I owe them {offer_side(coin)} {when}",
                                   DEED_WEIGHT)  # Engine 156 (F1): a loan weighs as a deed
                self._note_weighed(y["id"], f"lent {offer_side(food)} to {x['name']}; they owe me {offer_side(coin)} {when}",
                                   DEED_WEIGHT)
                self._claim(x, y, "ask_met", pid)
            else:
                self._note(x["id"], f"{y['name']} promised me {offer_side(food)} {when}")
                self._note(y["id"], f"promised {x['name']} {offer_side(food)} {when}")
        self._plea_queue(x, y, pid)

    def _mend_will(self, rec: dict, i: int, o: dict, w: dict) -> dict:
        """contract-2 (V2, Steering 2026-12-03 08:25Z ruling 3): whether a villager that broke its word means to make
        good. "couldn't" and "late" (it never decided against it): always. "wouldn't": one keyed draw, once, at half
        its odds of keeping. The breach's own data holds it."""
        c = rec["clauses"][i]
        if c.get("will") != 0:
            return {"mend": 1}
        if self._contract_params().get("cause"):  # Phase 4 step 1: from the cause it let the word go for, no roll
            return {"mend": int(c.get("cause") in MENDS)}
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
            if "walk" in m or "work" in m:  # G2: a broken come is made good by one more walk (_vow_due), not handed
                # over here; Engine 158: broken work by working what it left (_work_did), from the next day
                if tick <= b.tick + days * TICKS_PER_DAY and b.id in self._unmended(o["id"], w["id"]):
                    keep.append(m)
                elif "work" in m and (o.get("hired") or {}).get("breach") == b.id:
                    o.pop("hired")  # (its window is over: it is out to make it good no more)
                continue
            if b.tick == tick:  # from the tick after: a "wouldn't" doesn't break and make good at once (Review of #145)
                keep.append(m)
                continue
            if "mine" in m and tick >= (b.tick // TICKS_PER_DAY + 2) * TICKS_PER_DAY:
                continue  # plans-2a: the player's broken meeting is made good by the end of the next day, or not
            if tick > b.tick + days * TICKS_PER_DAY or b.id not in self._unmended(o["id"], w["id"]):
                continue
            if o["asleep"] or w["asleep"] or not self._near(o, w) \
                    or ("mine" not in m and self._possessed(o) and not self._idle(o)) \
                    or not self._has(o, self._still_owed(b.id)):  # (plans-2a: meeting them is the player's own act)
                keep.append(m)
                continue
            self._mend(o, w, b.id, None)
        self.state["contracts"]["mending"] = keep

    # ------------------------------------------------------------------ keeping it
    def _has(self, x: dict, what: dict) -> bool:
        return all(x["inv"].get(k, 0) >= n for k, n in what.items())

    def _will(self, a: dict, b: dict, rec: dict, i: int) -> int | None:
        """Whether `a` means to keep clause `i` it owes `b`, decided the first time a rule asks (contract-1: one keyed
        roll on its nature, `weighed`; Phase 4 step 1, key `cause`: from a cause, _keep_decide). None while a living
        villager's own decision is awaited."""
        c = rec["clauses"][i]
        if "will" in c:
            return c["will"]
        if self._contract_params().get("cause"):
            return self._keep_decide(a, b, rec, i)
        work = c.get("kind") == "work"  # Engine 158 (F-B): a worker's roll, on its own stream
        stream = f"{'work' if work else 'keep'}:{a['id']}:{rec['id']}:{i}"
        roll, limit = self.rng.at(stream, c["due"], 0, 999), self._keep_limit(a, b)
        c["will"] = 1 if roll < limit else 0
        c["weighed"] = self._emit("weighed", "chance", a["id"], {
            "contract": rec["id"], "clause": i, "to": b["id"], **({"as": "worker"} if work else {}), "keeps": c["will"],
            "stream": stream, "index": c["due"], "roll": roll, "limit": limit}, [rec["id"]])
        return c["will"]

    def _keep_decide(self, a: dict, b: dict, rec: dict, i: int) -> int | None:
        """Phase 4 step 1 (Steering 2026-12-11 13:49Z, plan/three-cores-steering.md; key `cause`): whether `a` means to
        keep clause `i`, at the moment contract-1 drew its roll, from a cause and never by chance. A living villager
        under triggers "wants" decides on its own turn: the clause is put to it (a `deciding` event, held as the
        clause's `ask`), its want `promise` wakes it (Living._want), and its reply's `keep` decides
        (Living._keep_reply, cause "chose"). Until then the clause waits, and from an hour before its hour (or its due
        time: `until`) its rule decides for it. Any other villager decides by its rule at once (_keep_cause). The
        decision is a `resolved` event, which every later step of the clause cites where contract-1's cited its
        `weighed`. Returns the will, or None while it is awaited."""
        c, tick = rec["clauses"][i], self.state["tick"]
        until = self._keep_until(c)
        if tick < until and ("ask" in c or self._wanting(a)):
            if "ask" not in c:
                c["ask"] = self._emit("deciding", "rule", a["id"], {"contract": rec["id"], "clause": i, "to": b["id"],
                                                                     "until": until}, [rec["id"]])
            return None
        cause, cites, detail = self._keep_cause(a, b, rec, i)
        return self._resolved(a, rec, i, int(cause not in LETS_GO), cause,
                              ([c["ask"]] if "ask" in c else []) + cites, detail)

    def _keep_until(self, c: dict) -> int:
        """Phase 4 step 1: until when a promise waits on its villager's own turn: an hour before its hour (or its due
        time), fixed when it is put to the villager (its `deciding`'s `until`), so a promise put off a day (held, sick)
        is still decided by its rule from then on. Its want wakes the villager only before it (Living._want)."""
        if "ask" in c:
            return self.events[c["ask"]].data["until"]
        return self._work_start(c) if c.get("kind") == "work" else c.get("at", c["due"]) - LAST_HOUR  # Engine 158: set out

    def _resolved(self, a: dict, rec: dict, i: int, will: int, cause: str, cites: list, detail: dict) -> int:
        """Phase 4 step 1: the clause's will and the `resolved` event that gives its cause."""
        c = rec["clauses"][i]
        c.pop("ask", None)
        c["will"], c["cause"] = will, cause
        c["weighed"] = self._emit("resolved", "rule", a["id"], {  # (the clause's decision, under contract-1's name)
            "contract": rec["id"], "clause": i, "to": c["to"], "keeps": will, "cause": cause, **detail},
            [rec["id"], *cites])
        return will

    def _keep_cause(self, a: dict, b: dict, rec: dict, i: int) -> tuple[str, list, dict]:
        """Phase 4 step 1: a villager's rule for a promise it owes `b`, from what it holds, as (cause, cited events,
        detail): an earlier promise of its own at the same hour somewhere else or to someone else holds it there
        ("clash", the other contract); it owes food, has none, is hungry past its line and can't buy a meal ("hungry").
        The single market is always reachable (worldmap), and _fetch uses its stock and current price.
        A "grudge" cites the last change in its feeling toward `b`. Otherwise it keeps its word ("word")."""
        c = rec["clauses"][i]
        if "at" in c:
            for r, j in self._owed(a["id"]):
                x = r["clauses"][j]
                if r["id"] < rec["id"] and "at" in x and abs(x["at"] - c["at"]) < LAST_HOUR and x.get("will", 1) \
                        and (x.get("place"), x["to"]) != (c.get("place"), c["to"]):
                    return "clash", [r["id"]], {"with": r["id"]}
        if c["what"].get("food", 0) and a["inv"]["food"] == 0 \
                and a["needs"]["hunger"] >= 550 + a["cognition"]["deliberation_threshold"] // 3:
            coin, price, stall = a["inv"]["coin"], self._price(), self.state["market_food"]
            if coin < price or stall == 0:
                return "hungry", [], {"hunger": a["needs"]["hunger"], "food": 0, "coin": coin, "price": price, "stall": stall}
        rel = a["relationships"].get(str(b["id"]), {})
        if rel.get("affinity", 0) <= GRUDGE:
            return "grudge", [rel["cause"]] if isinstance(rel.get("cause"), int) else [], {"affinity": rel["affinity"]}
        return "word", [], {}

    def _promise_words(self, c: dict, w: str) -> str:
        """Phase 4 step 1: a clause a villager owes `w`, as its own turn about it says it: "you promised ..."."""
        from .sim import offer_side
        if "at" in c or c["kind"] == "come":  # a come, or goods brought to a place and hour, in the ledger's own verb
            return f"you promised to {self._plan_verb(c, w)} {self._plan_x(c, True)}"
        if c["kind"] == "work":  # Engine 158 (F-B)
            return f"you promised {w} {self._hire_x(c)} {self._plan_x(c, True)}"
        return f"you promised {w} {offer_side(c['what'])} {self._plan_x(c, True)}"

    def _keep_limit(self, o: dict, w: dict) -> int:
        """Under what roll (of 1000) a villager sets out to keep its word to `w`: keep_base, more for an honest
        and a careful nature and for someone it likes, less the other way."""
        from .sim import _clamp
        tr = o["traits"]
        affinity = o["relationships"].get(str(w["id"]), {}).get("affinity", 0)
        return _clamp(self._contract_params()["keep_base"] + (tr["honesty"] - 500) // 4
                      + (tr["conscientiousness"] - 500) // 8 + affinity // 8)

    @staticmethod
    def _tw_come(c: dict) -> bool:
        """two-way: whether clause `c` is a come on the player's own word, which only the key `twoway` books."""
        return c.get("tw") is not None and c["kind"] == "come"

    def _own_word(self, rec: dict, c: dict) -> bool:
        """Whether clause `c` is a player's own word: owed by the body that made the offer (the `contract` event's
        actor; only a player's offer opens a contract), while a player holds that body. It is the player's to keep,
        with `settle`, idle or not, and past its due time it is broken (C6, C7). Once the player lets that body go
        the clause is the body's, as any villager's is, since the goods went to it."""
        made = self.events[rec["id"]]  # contract-2: a promise a villager proposed is that villager's, never a player's
        return (c["by"] == made.actor and not made.data.get("proposed") and "declared" not in made.data
                and self._possessed(self.state["agents"][c["by"]]))

    def _own_word_back(self, aid: int):
        """Phase 4 step 1 (Review of #251, F1): a player who takes a body back takes back its own word (_own_word). A
        decision the body's rule or its own turn made about such a promise while the player had let the body go falls
        away at the possess: the promise is the player's to keep again, and a no-show is the player's (never
        "wouldn't" with the body's cause). Let go again, the body decides afresh (_will). A promise put to the body and
        not yet decided stays put to it. Only under the key: without it a keep roll stands as contract-1's does."""
        if not (self._contract_params() or {}).get("cause"):
            return
        for rec, i in self._owed(aid):
            c = rec["clauses"][i]
            if "will" in c and self._own_word(rec, c):
                for k in ("will", "cause", "weighed"):
                    c.pop(k, None)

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
        no binding one-off step running, not sick and holding what it owes sets out to the one it owes, to hand it over
        (a `deliver` errand, like a supply run or a tell's; a running intent waits). It goes in its own free time
        (Sim._errand_free), and from work only in the clause's last hour. Whether it means to is its nature's, one
        keyed roll per clause when the window opens (`weighed`). One that means to and holds less food than it
        owes goes to the market for it first (_fetch). Never for a player's own word, which is the player's to
        keep with `settle`; a body a player holds comes here only once it has been idle for an hour (Sim.step), and
        then sets out for what it owed before the player took it (_rule_waits)."""
        cfg = self._contract_params()
        if cfg is None or self._guard(a) > agenda.DISCRETIONARY or not self._contracts() \
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {}):
            return
        agents, tick = self.state["agents"], self.state["tick"]
        free = self._errand_free(a)
        for rec, i in self._owed(a["id"]):
            c = rec["clauses"][i]
            if c["kind"] in ("come", "work") or self._rule_waits(a, rec, c):  # G2: a come is walked by _vow_due
                continue  # (Engine 158: and work by _work_due)
            if c.get("owed"):  # no due time left: handed over when the two next meet, so it has it by then
                if free and c.get("will") and self._fetch(a, rec, i):
                    return
                continue
            if "at" in c:  # plans-2b: a promise to bring with a time or a place is walked by _vow_due
                continue
            if tick < c["due"] - cfg["window"] or tick >= c["due"]:
                continue
            b = agents[c["to"]]
            if not self._will(a, b, rec, i):  # (or not yet: its own turn is to decide, _keep_decide)
                continue
            if not free and tick < c["due"] - LAST_HOUR:
                continue  # at work: it waits for its own time, until the promise's last hour, which outranks work
            if self._fetch(a, rec, i):
                return
            if b["asleep"] or not self._has(a, c["what"]):
                continue
            if (grant := self._agenda_take(a, "deliver")) is None:
                return
            eid = self._emit("deliver_due", "rule", a["id"], {"to": b["id"], "contract": rec["id"], "clause": i},
                             [rec["id"], c["weighed"]])
            self._agenda_put(a, grant, {"do": "deliver", "target": b["id"], "left": c["due"] - tick, "event": eid,
                                        "contract": rec["id"], "clause": i})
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
        if (grant := self._agenda_take(a, "fetch")) is None:
            return False
        eid = self._emit("fetch_due", "rule", a["id"], {"to": c["to"], "contract": rec["id"], "clause": i, "food": short},
                         [rec["id"], c["weighed"]])
        left = DEFAULT_STEP_TICKS if c.get("owed") else min(DEFAULT_STEP_TICKS, c["due"] - tick)
        self._agenda_put(a, grant, {"do": "shop", "target": None, "left": left, "event": eid, "owes": short,
                                    "contract": rec["id"], "clause": i})
        return True

    def _fetch_reached(self, holder: dict):
        """71 (Steering 2026-12-05 20:13Z): a fetch counts once it reaches the market, whether it buys or comes back
        short; one displaced before that (a deliberation's one-off took its place: the mind still may) is filed
        again by _fetch in the villager's next free time inside the window. Marked when it set out, a displaced
        fetch never went again, and its clause broke as "couldn't" (2 of 3 such breaches in the pre-play check
        on 70)."""
        rec = self._contract(holder["contract"]) if "contract" in holder else None
        if rec is not None:
            rec["clauses"][holder["clause"]]["fetched"] = 1

    def _fetch_left(self, a: dict, holder: dict):
        """A fetch's buy is done: if it left the villager without what it owes, the clause is short of it
        (`fetch_short`), and a breach of it is "couldn't" (_short), until it is seen holding what it owes
        (_contracts_due). One that bought it and lost it after (ate it, gave it away, a deliberation spent it)
        isn't, and breaks "late" (Steering's sign-off on #159)."""
        rec = self._contract(holder["contract"]) if "contract" in holder else None
        if rec is not None and not self._has(a, rec["clauses"][holder["clause"]]["what"]):
            rec["clauses"][holder["clause"]]["fetch_short"] = 1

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
            self._agenda_clear(o, "errand over")
        if ov and ov.get("do") == "go" and ov.get("vow") == [rec["id"], i]:  # plans-1: nor has its wait at the place
            self._agenda_clear(o, "errand over")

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

    def _settle_act(self, a: dict, eid: int, target, *, give: dict | None = None):
        """The player's `settle`: its body hands a villager in reach what it owes them, the clause due soonest.
        With nothing open between them, it makes good a word it broke to them: what the breach left owed, late.
        For a checked handover, settle every debt it covers in settle's order and gift only the surplus, or return
        None for a pure gift."""
        agents = self.state["agents"]
        if not (type(target) is int and 0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, "settle", False, "unknown target")
        t, to = agents[target], {"to": target}
        owed, bid = self._settle_pick(a, target, give=give)
        if not owed and bid is None:
            if give is not None:
                return None
            return self._receipt(a, eid, "settle", False, "nothing owed", extra=to)
        if not self._near(a, t):
            return self._receipt(a, eid, "settle", False, "target not here", extra=to)
        if t["asleep"]:
            return self._receipt(a, eid, "settle", False, "target asleep", extra=to)
        what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self._still_owed(bid)  # part B: what is left
        if not self._has(a, what):
            return self._receipt(a, eid, "settle", False, "nothing to give", extra=to)
        why = "settled" if owed else "made good"
        words, handed, rest = [], {}, give
        while True:  # a handover settles every debt it fully covers, in settle's order, and gifts only what is left
            words.append(self._perform(owed[0][0], owed[0][1], [eid]) if owed else self._mend(a, t, bid, eid))
            if owed:
                self._errand_over(a, owed[0][0], owed[0][1])
            handed = {k: handed.get(k, 0) + what.get(k, 0) for k in self._counts() if handed.get(k, 0) + what.get(k, 0)}
            rest = rest and {k: n - what.get(k, 0) for k, n in rest.items() if n > what.get(k, 0)}
            owed, bid = self._settle_pick(a, target, give=rest) if rest else ([], None)
            if not owed and bid is None:
                break
            what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self._still_owed(bid)
        surplus = rest or {}
        parents = list(words)
        if surplus:
            did = self._gift_deal(a, t, surplus, [eid, *words])
            parents += [did] + self._price_cause()
            # The word already counted the contact. Witnesses may first see a remedy in the gift.
            if not self._holds_remedy({"inv": handed}):
                self._note_remedy_deal(self.events[did])
        rid = self._receipt(a, eid, "settle", True, why, extra=to, parents=parents)
        if surplus:
            self._gift_received(a, t, surplus, rid)
        if self.events[eid].kind == "act":  # typed-acts: the player's own chip handed these over (Typed._tap)
            self._tap(a, target, [k for k in self._counts() if (give or handed).get(k, 0)])
        self._keep(a, t, eid)
        return rid

    def _settle_pick(self, a: dict, target: int, *, give: dict | None = None) -> tuple[list, int | None]:
        """What the player's `settle` would hand `target`: the open clauses it owes them that are handed over, soonest
        due first, and, with none, the breach it would make good (else None). A handover restricts both to debts
        fully covered by its counts. A broken visit has no goods and cannot be made good by a gift."""
        def covered(what):
            return any(what.values()) and all(give.get(k, 0) >= n for k, n in what.items())

        def ready(c):  # Engine 158 (F-B): work is handed over once its units are worked; settle then keeps it
            return c["kind"] != "work" or len(c["done"]) >= c["units"]

        if self._contract_params() is None:
            return [], None
        owed = [(r, i) for r, i in self._owed(a["id"], target) if r["clauses"][i]["kind"] != "come"
                and ready(r["clauses"][i]) and (give is None or covered(r["clauses"][i]["what"]))]
        if owed:
            return owed, None
        # plans-2a: a meeting isn't handed over, and neither is a missed one made good by a `settle` (Review of #192
        # at 6efae8d): the player's broken half of a meeting (`mine`) is made good by meeting within its window, or
        # not at all (_mends_due). So the word it makes good here is the latest unmended one that isn't such a half.
        # A held villager's own broken vow to come is still made good by being there (G2; Review of #200, F1)
        for bid in reversed(self._unmended(a["id"], target)):  # (Engine 158: broken work is made good by working it)
            made = self._breach_clause(bid)
            if not made.get("mine") and made["kind"] != "work" and (give is None or covered(self._still_owed(bid))):
                return [], bid
        return [], None

    def _settle_what(self, a: dict, target: int) -> dict | None:
        """typed-acts (Steering 2026-12-10 14:52Z): the goods `settle` would hand `target` now, zero counts
        left out, or None with nothing owed. A typed gift of exactly this is that settle (Typed._hands_land)."""
        owed, bid = self._settle_pick(a, target)
        if not owed and bid is None:
            return None
        what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self._still_owed(bid)  # part B: what is left
        return {k: n for k, n in what.items() if n}

    def _pay(self, a: dict, b: dict, do: str, n: int, eid: int, debt: tuple, cites=()) -> int:
        """part B (Steering 2026-12-11 15:35Z, plan/three-cores-steering.md "plan-step gives"): a villager's give of a
        good it owes `b` is paid toward that debt (_pay_pick), as the ledger keeps its own books. The `n` moves; the
        receipt says what it paid toward (`toward`, the clause) and how much of it counted (`pays`), and both minds
        note it. Partial payments add up: an open clause owes what is left, and a broken word what its breach left
        owed, less what was paid since (_still_owed). A debt met closes as kept, or made good if it was broken,
        citing the gives that paid it and moving nothing more. Anything past what is owed is a gift."""
        from .sim import offer_side
        g = GIVE_GOOD[do]
        rec, cid, i, bid, left = debt
        pays = min(n, left[g])
        rest = {k: v - (pays if k == g else 0) for k, v in left.items() if v - (pays if k == g else 0) > 0}
        terms = self.events[bid].data["owed"] if bid is not None else self.events[cid].data["clauses"][i]["what"]
        a["inv"][g] -= n
        b["inv"][g] += n
        rid = self._receipt(a, eid, do, True, "paid", extra={"to": b["id"], g: n, "toward": [cid, i], "pays": pays},
                            parents=[*cites, cid if bid is None else bid, *(self._price_cause() if g == "coin" else ())])
        self._met(b, a["id"])
        self._met(a, b["id"])
        if self.events[eid].kind == "act":  # player symmetry: the player's own chip handed it over (Typed._tap)
            self._tap(a, b["id"], [g])
        if rest:
            if rec is not None:
                rec["clauses"][i]["what"] = rest  # an open clause owes what is left
            whole, still = offer_side(terms), offer_side(rest)
            self._note_weighed(a["id"], f"paid {b['name']} {pays} {g} toward the {whole} I owe them; I still owe them {still}",
                               DEED_WEIGHT)  # Engine 156 (F1): a repayment weighs as a deed
            self._note_weighed(b["id"], f"{a['name']} paid me {pays} {g} toward the {whole} they owe me; they still owe me"
                               f" {still}", DEED_WEIGHT)
        elif rec is not None:
            self._perform(rec, i, [rid], by_give=True)
            self._errand_over(a, rec, i)
        else:
            self._mend(a, b, bid, rid, by_give=True)
        if n > pays:  # past what is owed: a gift, as _give's
            extra = n - pays
            r = self._met(b, a["id"])
            r["affinity"] = min(1000, r["affinity"] + self._gift_warmth(extra * self._price() if g == "food" else extra))
            r["cause"] = rid
            self._note(a["id"], f"gave {b['name']} {extra} {g} more")
            self._note(b["id"], f"{a['name']} gave me {extra} {g} more")
            self._claim(b, a, "gave", rid, f"{extra} {g}")
            self._occasion(b, "gift", 400 + b["traits"]["agreeableness"] // 4, a["id"], rid, f"{extra} {g}")
        self._close_contact(a, b, rid)
        return rid

    def _payment_detail(self, terms: str, paid: list, moved: dict) -> str:
        """The occasion names what moved now. The claim still names the original promise."""
        from .sim import offer_side
        if paid and self._persistent():
            return "remaining " + offer_side(moved) if moved else "last of the " + terms
        return terms

    def _mend(self, o: dict, w: dict, bid: int, eid: int | None, by_give: bool = False, done: list | None = None) -> int:
        """Making good (Steering 2026-12-03 05:09Z): `o` hands `w` what breach `bid` left owed, in one `mended`
        event that cites the breach. In `w`, "broke their word to me" becomes "paid me late": half the breach's
        cooling comes back, credit returns to the level of someone heard of (half, _credit), not to full, and `w`
        holds a first-hand claim of it that relay-1 carries. Those who only heard of the breach keep that until
        they hear of this (_heard_word)."""
        from .sim import offer_side
        b = self.events[bid]
        what, back = b.data["owed"], b.data["cost"] // 2
        # part B: the gives that paid part of it since the breach, and what they left; only that moves now
        left, paid = self._still_owed(bid), self._payments(b.data["contract"], b.data["clause"])
        work = {"units": b.data["units"], "produce": list(done)} if done is not None else {}  # Engine 158: worked
        mid = self._emit("mended", "rule", o["id"], {"contract": b.data["contract"], "clause": b.data["clause"],
                                                     "to": w["id"], "gives": what, "breach": bid, "back": back,
                                                     **({"payments": paid} if paid else {}), **work},
                         [bid] + ([eid] if eid is not None else []))  # contract-2: by rule, the breach alone
        self._core_end(mid)
        self._move(o, w, left)
        r = self._rel(w, o["id"])
        r["affinity"] = min(1000, r["affinity"] + back)
        r["note"], r["cause"] = "paid me late", mid
        rest = self._unmended(o["id"], w["id"])  # own-promises-2: another word it broke to `w` may still stand
        if rest:  # the belief stands, on the latest of them
            w["beliefs"][f"broke:{o['id']}"] = f"{o['name']} broke their word to me"
            w["belief_causes"][f"broke:{o['id']}"] = rest[-1]
            self._unkept(w, o["id"])  # Engine 157 K2: never both
        else:
            w["beliefs"].pop(f"broke:{o['id']}", None), w["belief_causes"].pop(f"broke:{o['id']}", None)
        w["beliefs"][f"late:{o['id']}"] = f"{o['name']} paid me late"
        w["belief_causes"][f"late:{o['id']}"] = mid
        clause = self.events[b.data["contract"]].data["clauses"][b.data["clause"]]
        come = clause["kind"] == "come"  # G2: a broken promise to come is made good by coming, late
        work = clause["kind"] == "work"  # Engine 158 (F-B): broken work, by working what it left, late
        said = VOW_WHAT if come else self._hire_x(clause) if work else offer_side(what)
        if come:
            w["beliefs"][f"late:{o['id']}"] = f"{o['name']} came round late"
        elif work:
            w["beliefs"][f"late:{o['id']}"] = f"{o['name']} did the work late"
        how = ("paid", "the last of the ") if by_give else ("handed", "the rest of the ") if paid else ("handed", "the ")
        # Engine 156 (F1): a mended word weighs MENDED_WEIGHT at bedtime (Sim._note_weighed)
        self._note_weighed(o["id"], f"went to find {w['name']} as I had promised, late" if come
                           else f"did the {said} I had promised {w['name']}, late" if work
                           else f"{how[0]} {w['name']} {how[1]}{said} I had promised, late", MENDED_WEIGHT)
        self._note_weighed(w["id"], f"{o['name']} came to find me as they had promised, late" if come
                           else f"{o['name']} did the {said} they had promised me, late" if work
                           else f"{o['name']} {how[0]} me {how[1]}{said} they had promised, late", MENDED_WEIGHT)
        self._occasion(w, "came_late" if come else "repaid", 300 + w["traits"]["agreeableness"] // 4, o["id"], mid,
                       "" if come else self._payment_detail(said, paid, left))
        if self._relay() is not None:
            due = clause["due"]  # (the due time the contract was made with: a missed one's later due isn't kept)
            # a clause with `at` (plans-1, two-way) is claimed at the place and hour promised, as its kept and broke
            # claims are (_plan_x); its due, an hour after `at`, is no slot of the day (check 1 v4-7, Steering 09:45Z)
            when = self._plan_x(clause) if "at" in clause else self._due(due)
            self._claim(w, o, "late_come" if come else "late", mid, when if come else f"{said} {when}")
        if not work:  # (Engine 158: work is made good where its source is, not face to face)
            self._close_contact(o, w, mid)
        return mid

    def _perform(self, rec: dict, i: int, parents: list, by_give: bool = False) -> int:
        """A clause is done: the goods move in one `kept` event that cites the contract, the one it was kept to
        warms to the one who kept it, both remember it, and a record with nothing open leaves the state. part B: the
        `kept` names the clause as it was made (`gives`) and the gives that paid part of it (`payments`); it moves
        only what is left (all of it, where none did; nothing, where a give paid the last of it: `by_give`)."""
        from .sim import offer_side
        c, agents = rec["clauses"][i], self.state["agents"]
        if c["kind"] == "work":  # Engine 158 (F-B): kept by its units, which hand nothing over
            return self._work_kept(rec, i, parents)
        o, w = agents[c["by"]], agents[c["to"]]
        terms, paid = self.events[rec["id"]].data["clauses"][i]["what"], self._payments(rec["id"], i)
        moved = self._left(terms, paid)  # part B: what the gives paid toward it moved with them
        alone = bool(c.get("alone"))  # plans-1: it was at the place for its hour, and the other never came
        kid = self._emit("kept", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": w["id"],
                                                   "gives": terms, **({"place": c["place"]} if "place" in c else {}),
                                                   **({"alone": 1} if alone else {}), **({"payments": paid} if paid else {})},
                         [rec["id"]] + list(parents))
        self._move(o, w, moved)
        c["state"], c["event"], c["what"] = "done", kid, dict(terms)  # (a clause done holds its terms again)
        self._core_end(kid)
        if alone:  # no warming, occasion or claim: the one it was kept to wasn't there (its cost is step 2's)
            x = self._plan_x(c)
            self._note(o["id"], f"waited for {w['name']} {x} as I promised, and {w['name']} didn't come")
            self._note(w["id"], f"{o['name']} waited for me {x} as they promised, and I didn't come")
            self._mine_after(rec, i, "alone")
            self._contract_close(rec)
            return kid
        r = self._met(w, o["id"])
        r["affinity"] = min(1000, r["affinity"] + KEPT_WARMS)
        r["cause"] = kid
        self._met(o, w["id"])
        come = c["kind"] == "come"  # G2: a promise to come is kept by coming
        what = VOW_WHAT if come else offer_side(terms)
        place = PLAN_PLACES.get(c.get("place")) if come else None  # plans-1: a promise to meet at a place is kept by meeting there
        # part B: a give paid the last of it, or this handed over the rest of what gives had paid part of
        how = ("paid", "the last of the ") if by_give else ("handed", "the rest of the ") if paid else ("handed", "the ")
        if KEPT_WEIGHT and not come:  # Engine 157 (R0 B1): goods handed over in full weigh as the loan did
            self._note_weighed(o["id"], f"{how[0]} {w['name']} {how[1]}{what} I owed", DEED_WEIGHT)
            self._note_weighed(w["id"], f"{o['name']} {how[0]} me {how[1]}{what} they owed me", DEED_WEIGHT)
        else:
            self._note(o["id"], f"met {w['name']} {place}, as I promised" if place
                       else f"went to find {w['name']}, as I promised" if come else f"{how[0]} {w['name']} {how[1]}{what} I owed")
            self._note(w["id"], f"{o['name']} met me {place}, as they promised" if place
                       else f"{o['name']} came to find me, as they promised" if come
                       else f"{o['name']} {how[0]} me {how[1]}{what} they owed me")
        self._occasion(w, "came" if come else "repaid", 300 + w["traits"]["agreeableness"] // 4, o["id"], kid,
                       "" if come else self._payment_detail(what, paid, moved))
        # news as any act is (relay-1): what the one it was kept to holds, and may pass on. Never a body a player
        # holds (Claims._claim: a villager's act on the player's body makes no claim; the player saw it)
        self._claim(w, o, "kept_come" if come else "kept", kid, self._plan_x(c) if come else f"{what} {self._plan_x(c)}")
        self._close_contact(o, w, kid)
        self._mine_after(rec, i, "met")
        self._contract_close(rec)
        return kid

    # ------------------------------------------------------------------ Engine 158 (F-B): keeping a promise of work
    def _work_kept(self, rec: dict, i: int, parents: list) -> int:
        """Work clause `i` is done: its units are worked (`done`). One `kept` names them (`units`, `produce`) and hands
        nothing over (`gives` {}); the one it was owed warms to the worker, as for any kept word, though the two
        needn't have met; the worker, the hirer and the one the work was for note it; the relay carries it as a kept
        word; and the food the units made, which the worker holds, is promised on (_follow_on)."""
        c, agents = rec["clauses"][i], self.state["agents"]
        o, w, f = agents[c["by"]], agents[c["to"]], agents[c["for"]]
        done = list(c["done"])
        kid = self._emit("kept", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": w["id"], "gives": {},
                                                   "units": c["units"], "produce": done}, [rec["id"]] + list(parents))
        c["state"], c["event"] = "done", kid
        if (o.get("hired") or {}).get("contract") == rec["id"]:
            o.pop("hired")
        self._errand_over(o, rec, i)
        self._core_end(kid)
        r = self._rel(w, o["id"])  # (not a meeting: the work was done where its source is)
        r["affinity"] = min(1000, r["affinity"] + KEPT_WARMS)
        r["cause"] = kid
        x, where = self._hire_x(c), self._source_name(c["source"])
        self._note_weighed(o["id"], f"worked {where} for {f['name']}, as I promised {w['name']}", DEED_WEIGHT)
        self._note_weighed(w["id"], f"{o['name']} worked {where} for {f['name']}, as they promised", DEED_WEIGHT)
        if f["id"] != w["id"]:
            self._note(f["id"], f"{o['name']} worked {where} for me, as {w['name']} asked")
        self._occasion(w, "repaid", 300 + w["traits"]["agreeableness"] // 4, o["id"], kid, x)
        self._claim(w, o, "kept", kid, f"{x} {self._plan_x(c)}")
        self._follow_on(rec["id"], i, kid, done)
        self._contract_close(rec)
        return kid

    def _source_name(self, sid: int) -> str:
        from .goods import SOURCE_WORDS
        r = self.source(sid)
        return SOURCE_WORDS[r["kind"]]["name"] if r is not None else "a field plot"

    def _follow_on(self, cid: int, i: int, eid: int, done: list) -> int | None:
        """Wave F 01 F1.1a and F1.1d: the food work clause `i` of contract `cid` made stays in its worker's hands (no
        food moves by itself), so a kept or made-good work clause (`eid`) promises it on: one more `contract` that
        `follows` the clause, a `hand` of that food the worker owes, due at the first slot at least `window` off, so
        that the worker's errand (_deliver_due) sets out within its window (a clause owed with no due time was never
        walked: F1.1d). It is owed to the hirer, or under `work` "for" to whom the work was for (PC-4b), and cites the
        hire's `decided` and `deal`, as every promise of the player's offer does, then `eid`. None where the units
        made no food."""
        from .sim import TICKS_PER_DAY
        food = sum(self.events[p].data["food"] for p in done)
        if not food:
            return None
        made = self.events[cid]
        c, agents, tick = made.data["clauses"][i], self.state["agents"], self.state["tick"]
        to = c["for"] if self._work_route() == "for" else c["to"]
        cites = [p for p in made.parents if self.events[p].kind in ("decided", "deal")]
        due = next_slot(tick + self._contract_params()["window"] - 1, TICKS_PER_DAY)
        clause = {"by": c["by"], "to": to, "kind": "hand", "what": {"food": food}, "due": due, "state": "open",
                  "event": None}
        fid = self._emit("contract", "rule", to, {"parties": [to, c["by"]], "with": c["by"], "clauses": [clause],
                                                  "follows": [cid, i]}, cites + [eid])
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": fid, "made": tick, "parties": [to, c["by"]], "clauses": [clause]})
        o, t = agents[c["by"]], agents[to]
        self._note(o["id"], f"the work made {food} food; I'll hand {t['name']} the {food} food {self._due(due)}")
        self._note(t["id"], f"{o['name']} will hand me the {food} food the work made {self._due(due)}")
        return fid

    def _work_did(self, a: dict, pid: int):
        """Produce `pid` is a unit of the work `a` is out to do (`hired`, Work._work_source): it counts toward the open
        clause (`done`), kept at its units unless the rules leave it to the player (`settle`); or toward making good the
        broken one, made good at what its breach left (`mended`, citing the breach and its `mend_due`). The food the
        units made is then promised on (_follow_on)."""
        hire = self._hire_of(a)
        if hire is None:
            return
        rec, i, c, bid = hire
        c["done"].append(pid)
        if bid is None:
            if len(c["done"]) >= c["units"] and not self._rule_waits(a, rec, c):
                self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])
            return
        if len(c["done"]) < c["work"]:
            return
        b = self.events[bid]
        mid = self._mend(a, self.state["agents"][b.data["to"]], bid, a["hired"]["event"], done=c["done"])
        self.state["contracts"]["mending"].remove(c)
        a.pop("hired")
        self._follow_on(b.data["contract"], b.data["clause"], mid, b.data["done"] + c["done"])

    def _work_counted(self, a: dict, r: dict, pid: int, fr: int):
        """Wave D 02 §3.2.4: the player's own `work_at` for `fr` (Work._worked_for's `produce` `pid`) counts toward an
        open work clause its body owes at that source for that one, while it has units left; the clause is then kept by
        the player's `settle` to the hirer while the player holds the body (_rule_waits), else by rule."""
        if self._work_route() is None:
            return
        for rec, i in self._owed(a["id"]):
            c = rec["clauses"][i]
            if c["kind"] == "work" and c["source"] == r["id"] and c["for"] == fr and len(c["done"]) < c["units"]:
                c["done"].append(pid)
                if len(c["done"]) >= c["units"] and not self._rule_waits(a, rec, c):
                    self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])
                return

    def _work_missed(self, rec: dict, i: int, why: str):
        """Work clause `i` is past its due time, not worked, and the one who owes it was sick in bed then, or held by a
        player (`why`): no fault of its, so it falls due at the next slot (`missed`), as a delivery does; and a pay
        clause dated after it (`after`, PC-5) moves with it, a slot after again (`pay_due`)."""
        from .sim import TICKS_PER_DAY
        c = rec["clauses"][i]
        c["due"] = next_slot(c["due"], TICKS_PER_DAY)
        pay = next((x for x in rec["clauses"] if x.get("after") == i and x["state"] == "open"), None)
        if pay is not None:
            pay["due"] = next_slot(c["due"], TICKS_PER_DAY)
        self._emit("missed", "rule", c["by"], {"contract": rec["id"], "clause": i, "to": c["to"], "due": c["due"],
                                               "why": why, **({"pay_due": pay["due"]} if pay is not None else {}),
                                               **self._missed_other(c)}, [rec["id"]])

    def _work_due(self, a: dict) -> bool:
        """Engine 158 (F-B; Wave D 02 §3.2.3): a villager's promised work, from the top of its turn's promise walks
        (_vow_due), not while it is sick or held to a binding step. For each open work clause it owes (soonest due
        first), from WORK_WINDOW before it must set out (_work_start: the units it still owes and the walk, an hour
        before its due time) it weighs whether it means to keep it: one keyed roll on its nature, as any promise's
        (_will, stream work:), or, where causes decide, its own turn or its rule. Meaning to, from the start it sets out
        to the source's place, from work too (a `go` its `deliver_due` names, citing the contract and that decision),
        and works the units there (Work._source_now), each one counting (_work_did). And a broken one it means to make
        good (`mending` with `work`): from the day after the breach, within mend_days, it is out to work what the
        breach left (a `mend_due`), at its work hours (Work._side_kind takes one of another trade to the source).
        Returns whether it set out on a step."""
        from .sim import TICKS_PER_DAY
        if self._work_route() is None or self._guard(a) > agenda.DISCRETIONARY \
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {}):
            return False
        agents, tick, day = self.state["agents"], self.state["tick"], self.state["tick"] // TICKS_PER_DAY
        for rec, i in self._owed(a["id"]):
            c = rec["clauses"][i]
            if c["kind"] != "work" or self._rule_waits(a, rec, c) or tick > c["due"] or len(c["done"]) >= c["units"]:
                continue
            start = self._work_start(c)
            if tick < start - WORK_WINDOW:
                continue
            b = agents[c["to"]]
            if self._will(a, b, rec, i) is None or not c["will"] or tick < start \
                    or (a.get("hired") or {}).get("contract") == rec["id"] and (a["override"] or {}).get("vow") == [rec["id"], i]:
                continue
            if self._plan_go(a, b, rec, i, worker=True):
                return True
            if self._guard(a) > agenda.DISCRETIONARY:
                return False
        if self._possessed(a) or a.get("hired") is not None:
            return False
        for m in self.state.get("contracts", {}).get("mending", []):
            b = self.events[m["breach"]]
            if "work" not in m or b.actor != a["id"] or b.tick // TICKS_PER_DAY >= day:
                continue
            made = self._breach_clause(b.id)
            eid = self._emit("mend_due", "rule", a["id"], {"to": b.data["to"], "breach": b.id}, [b.id])
            a["hired"] = {"breach": b.id, "source": made["source"], "for": made["for"], "event": eid}
            return False
        return False

    def _mine_open(self, rec: dict, i: int) -> int | None:
        """plans-2a: the player's half of a meeting that the villager's clause `i` settles, while it is open."""
        j = next((k for k, x in enumerate(rec["clauses"]) if x.get("mine") and x["state"] == "open"), None)
        return None if j == i else j

    def _mine_after(self, rec: dict, i: int, how: str, bid: int | None = None):
        """plans-2a (engine 86; Steering 2026-12-09 06:11Z): the villager's clause `i` of a meeting is settled, so the
        player's half is too, by what the villager saw. The two met: kept. The villager waited its hour alone
        ("alone"): kept, alone too, where the body stood at the place within the hour and the two missed each
        other; otherwise the player's word is broken, "late" where the body is at the place with the villager or on its
        way there as the hour ends (the verdict comes before the tick's steps, so a body that walks in on that tick
        is still on its way), and "wouldn't" for a no-show; it is made good by meeting the villager face to face before
        the end of the next day (_mends_due). The villager never came ("broke", its breach `bid`): kept, alone,
        where the body stood at the place within the hour; otherwise void, with no cost and no belief, since
        nobody saw it: the breach names it (`voids`, Steering 2026-12-11 15:14Z)."""
        j = self._mine_open(rec, i)
        if j is None:
            return
        c, agents = rec["clauses"][j], self.state["agents"]
        o, w = agents[c["by"]], agents[c["to"]]
        if how == "met":
            self._perform(rec, j, [])
        elif how == "alone" and c.get("there") is not None:
            # Review of #191, F1: the body stood at the place within the hour too, and the two missed each other
            # (the villager's own day took it off, as #183's F1 allows): both waited, so both words are kept, alone
            c["alone"] = 1
            self._perform(rec, j, [])
        elif how == "alone":
            go = o.get("override") or {}
            if not (o["place"] == c["place"] and not o["asleep"] and self._near(o, w)) \
                    and not (go.get("do") == "go" and go.get("place") == c["place"]):
                c["will"] = 0  # a no-show: "wouldn't". "late" is a body on its way there as the hour ends
            self._breach(rec, j)
        elif c.get("there") is not None:
            c["alone"] = 1
            self._perform(rec, j, [])
        else:
            c["state"], c["event"] = "void", bid

    def _contract_close(self, rec: dict):
        live = self.state["contracts"]["open"]
        if rec in live and not any(c["state"] == "open" for c in rec["clauses"]):
            live.remove(rec)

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
        from .sim import TICKS_PER_DAY, offer_side
        tick, ill, agents = self.state["tick"], self.state.get("sick", {}).get("ill", {}), self.state["agents"]
        window = self._contract_params()["window"]
        for rec in list(self._contracts()):
            for i, c in enumerate(rec["clauses"]):
                if c["state"] != "open":
                    continue
                o = agents[c["by"]]
                if c.get("mine"):
                    # plans-2a: the player's half waits on the villager's clause (_mine_after). It follows that one's
                    # hour when a miss moves it a day on, and marks the body standing at the place within the hour
                    v = rec["clauses"][0]
                    if v["state"] == "open":
                        if c["at"] != v["at"]:  # Review of #191, F2: the hour moved (a miss): standing there in
                            c.pop("there", None)  # the old one isn't standing there in the new
                        c["at"], c["due"] = v["at"], v["due"]
                        if "there" not in c and c["at"] <= tick <= c["due"] and o["place"] == c["place"] and not o["asleep"]:
                            c["there"] = tick
                    continue
                if c["kind"] == "work":  # Engine 158 (F-B): kept by its units as they are worked (_work_did)
                    if len(c["done"]) >= c["units"] and not self._rule_waits(o, rec, c):
                        self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])  # (worked while held)
                    elif tick > c["due"]:  # past its due time: no fault of one sick in bed or held then; else broken
                        why = None if self._own_word(rec, c) else "held" if self._rule_waits(o, rec, c) \
                            else "sick" if str(o["id"]) in ill and len(c["done"]) < c["units"] else None
                        if why and c.get("will") != 0:
                            self._work_missed(rec, i, why)
                        else:
                            self._breach(rec, i)
                    continue
                if c.get("fetch_short") and self._has(o, c["what"]):
                    del c["fetch_short"]  # 72: seen holding it after a short fetch: it could keep it (Review of #160)
                if not c.get("could") and not c.get("owed") and c["due"] - window <= tick <= c["due"] \
                        and self._could_have(o, c):
                    c["could"] = 1  # 71: it held or could buy it at some tick of its window (_short)
                if c.get("owed"):
                    w = agents[c["to"]]
                    if not o["asleep"] and not w["asleep"] and self._near(o, w) and not self._rule_waits(o, rec, c):
                        if self._has(o, c["what"]):
                            self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])  # Review of #192, F1: one that
                            # stood at the place on its own, before any draw to keep, has no `weighed`
                        else:
                            self._breach(rec, i)
                    continue
                if c.get("parted") == 0 and (o["asleep"] or agents[c["to"]]["asleep"] or not self._near(o, agents[c["to"]])):
                    c["parted"] = 1  # two-way: a visit with no place, promised for a window already begun, is kept by
                    # coming: only once the two have been apart since (a word said face to face isn't kept by staying)
                if "at" in c and c["at"] <= tick <= c["due"] and o["place"] == c.get("place", o["place"]) and not o["asleep"]:
                    # plans-1 (Review of #183, F3): the two at the place and awake within the hour have met, whatever
                    # step the one who promised is on: "alone" is only for one the other never came to. And so have
                    # the two together within the hour where no place was named (Review of #189, F2: its seek isn't
                    # the only way to keep a time)
                    w = agents[c["to"]]
                    if not w["asleep"] and self._near(o, w) and c.get("parted", 1) \
                            and (c["kind"] == "come" or not self._rule_waits(o, rec, c)):
                        # two-way: a come on the player's own word is kept by the body coming, as anyone's is: nothing
                        # in it is handed over, so nothing is left to the player's `settle`. held body (Steering
                        # 2026-12-12 00:58Z, 01:34Z): so is one its body owed before the player took it, whoever holds it
                        from .sim import LISTEN_TICKS
                        self._errand_over(o, rec, i)
                        self._meet(o, w, c.get("weighed", rec["id"]))
                        if not self._has(o, c["what"]):  # plans-2b: it met them without what it promised to
                            c["empty"] = 1  # bring: broken once the hour is over, unless it has it by then
                            continue
                        kid = self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])
                        if self._possessed(w) and (grant := self._agenda_take(o, "beside")) is not None:
                            self._agenda_put(o, grant, {"do": "stay", "target": None, "place": self._dest(o), "event": kid,
                                                        "left": LISTEN_TICKS, "talk": True})
                        continue
                    if c["kind"] == "hand" and "place" in c and not w["asleep"] and self._near(o, w) \
                            and self._has(o, c["what"]) and not c.get("met"):
                        c["met"] = 1  # two-way (check 1 v4-7): they came, and the body held what it promised to
                        # bring, which is the player's to hand over (`settle`): not handed over by the hour's end, the
                        # word is broken, never waited out "alone". held body (Steering 2026-12-12 01:34Z): so for one
                        # its body owed before the player took it, which the hour's end moves a day on (held, below);
                        # and the two met, so the player's half of the meeting is kept now (plans-2a)
                        self._mine_after(rec, i, "met")
                if "place" in c and "there" not in c and c["at"] <= tick <= c["due"] and o["place"] == c["place"] \
                        and (c["kind"] == "come" or self._has(o, c["what"])):
                    # plans-1: it stood at the place at or after the time. That is what keeps the word, whatever
                    # takes it away within the hour (its mind's own step, its bedtime; Review of #183, F1).
                    # plans-2b (Review of #192, F1, F2): one that promised to bring stood there only if it stood
                    # there with the goods; and standing there with them undoes an empty-handed meeting earlier in
                    # the hour ("unless it has it by then")
                    c["there"] = tick
                    c.pop("empty", None)
                if tick <= c["due"]:
                    continue
                if c.get("met") and c.get("tw") is None and not self._rule_waits(o, rec, c):
                    # held body (Review of the held-body PR, F1): a meeting seen while the rule waited for the holder
                    # stands at the hour's end only while it still waits (the held miss, below). A body let go, or
                    # idle, by then is its own, judged as standing there alone with the goods: owed, no fault
                    del c["met"]
                if c.get("there") is not None and c["kind"] != "come" and not c.get("empty") and not c.get("met"):
                    # plans-2b: it stood there with the hour gone and nobody came to take it: no fault of its, and
                    # nothing is lost to a lapse (55's rule): owed with no due time, handed over when the two next
                    # meet. The clause keeps the place and time it was promised for, which a later breach of it
                    # names. Under plans_mine that is the player's broken word (2a). two-way (check 1 v4-7): so is
                    # the player's own promise to bring there, owed by the body that stood there with the goods
                    # alone; the player hands it over (`settle`) when the two next meet
                    self._errand_over(o, rec, i)
                    x = self._plan_x(c)
                    del c["there"]
                    c["owed"] = 1
                    self._emit("missed", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": c["to"],
                                                           "due": None, "why": "alone", **self._missed_other(c)},
                               [rec["id"]] + ([c["weighed"]] if "weighed" in c else []))
                    w = agents[c["to"]]
                    self._note(o["id"], f"waited for {w['name']} {x} with the {offer_side(c['what'])} I promised, and"
                                        f" {w['name']} didn't come; I'll hand it over when we next meet")
                    self._mine_after(rec, i, "alone")
                    continue
                if c.get("there") is not None and c["kind"] == "come":
                    c["alone"] = 1  # plans-1: it came, and the other didn't within the hour: the word is kept, alone
                    self._errand_over(o, rec, i)
                    self._perform(rec, i, [c["weighed"]] if "weighed" in c else [])
                    continue
                own = self._own_word(rec, c)
                if own and self._tw_come(c):
                    c["will"] = 0  # two-way: the player's no-show, as plans-2a's half's ("wouldn't")
                why = "held" if not own and self._rule_waits(o, rec, c) else "sick" if str(o["id"]) in ill else None
                if why and c.get("will") != 0 and not own:  # G2: a come falls due at the next bedtime
                    c.pop("met", None), c.pop("there", None)  # held body (Steering 2026-12-12 01:34Z): the hour a day
                    # on is judged afresh (a bring met at its place and not handed over is owed then: 23:50Z's held miss)
                    c["due"] = c["due"] + TICKS_PER_DAY if c["kind"] == "come" or "at" in c \
                        else next_slot(c["due"], TICKS_PER_DAY)
                    if "at" in c:  # plans-1: the same hour, a day on
                        c["at"] += TICKS_PER_DAY
                    self._emit("missed", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": c["to"],
                                                           "due": c["due"], "why": why,
                                                           **({"come": 1} if c["kind"] == "come" else {}),
                                                           **self._missed_other(c)}, [rec["id"]])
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
        come = c["kind"] == "come"  # G2: a promise to come is broken by not coming (never "couldn't")
        work = c["kind"] == "work"  # Engine 158 (F-B): by not working its units by the due time
        # bring-fix (check 1 v4-4): a clause owed with no due time (plans-2b's wait alone with the goods) has no due
        # to refuse it by, whatever its nature drew before it stood there; it breaks as it stands when the two meet
        wont = c.get("will") == 0 and not c.get("owed")
        short = None if wont or self._has(o, c["what"]) else self._short(o, c)
        why = "wouldn't" if wont else "couldn't" if short else "late"
        paid = sum(self._worth(self._side_words(x["what"])) for x in rec["clauses"]
                   if x["by"] == w["id"] and x["state"] == "done")
        cost = breach_cost(paid, self._price())
        # contract-2: whether a villager means to make good (never a player's own word, which `settle` makes good)
        met = c.get("mine") or (self._tw_come(c) and self._own_word(rec, c))  # two-way: so is a come on its own word
        mend = {"mend": 1} if met else \
            self._mend_will(rec, i, o, w) if self._proposing() and not self._own_word(rec, c) else {}  # plans-2a: the
        # player's half is made good by meeting them, by the end of the next day (_mends_due)
        terms = self.events[rec["id"]].data["clauses"][i]["what"]  # part B: the breach names the clause as made
        # Steering 2026-12-11 15:14Z: every change of the ledger is legible in the log. The player's open half of a
        # meeting that this breach leaves void (_mine_after "broke": the body never stood at the place) is named on it
        j = self._mine_open(rec, i)
        voids = {"voids": j} if j is not None and rec["clauses"][j].get("there") is None else {}
        left, due = c["what"], self._plan_x(c)
        cause = c.get("cause") if wont and self._contract_params().get("cause") else None
        note = breach_note(w["name"], due, terms, left, cause)
        # Engine 158 (F-B): a broken promise of work names the units it left (`units`) and those it did (`done`), and
        # the coin promised after it that it leaves void (`pay_void`, PC-5)
        pay = next((j for j, x in enumerate(rec["clauses"]) if work and x.get("after") == i and x["state"] == "open"), None)
        worked = {"units": c["units"] - len(c["done"]), "done": list(c["done"]),
                  **({"pay_void": pay} if pay is not None else {})} if work else {}
        bid = self._emit("breach", "rule", o["id"], {"contract": rec["id"], "clause": i, "to": w["id"],
                                                     "owed": terms, "why": why, "paid": paid, "cost": cost,
                                                     **({"short": short} if short else {}), **mend, **voids, **worked,
                                                     **({"cause": cause} if cause else {}),
                                                     **({"actor_note": note} if cause in LETS_GO else {})},
                         [rec["id"]] + ([c["weighed"]] if "weighed" in c else []) + self._price_cause())
        if mend.get("mend"):  # G2: a come's mend is one more walk, from the next day (_vow_due); Engine 158: work's,
            self.state["contracts"].setdefault("mending", []).append(  # the units it left, worked from the next day
                {"breach": bid, **({"mine": 1} if met else {"walk": 1} if come else
                                   {"work": worked["units"], "done": []} if work else {})})
        c["state"], c["event"], c["what"] = "broken", bid, dict(terms)  # (a clause settled holds its terms again)
        if pay is not None:
            rec["clauses"][pay]["state"], rec["clauses"][pay]["event"] = "void", bid
        if work and (o.get("hired") or {}).get("contract") == rec["id"]:
            o.pop("hired")
        self._core_end(bid)
        self._errand_over(o, rec, i)
        r = self._rel(w, o["id"])
        r["affinity"] = max(-1000, r["affinity"] - cost)
        r["note"], r["cause"] = "broke their word to me", bid
        key = f"broke:{o['id']}"
        w["beliefs"][key] = f"{o['name']} broke their word to me"
        w["belief_causes"][key] = bid
        self._unkept(w, o["id"])  # Engine 157 K2: a first-hand breach ends a heard kept word too (blueprint §2.9 #2)
        what = VOW_WHAT if come else self._hire_x(c) if work else offer_side(terms)
        part = not come and left != {k: v for k, v in terms.items() if v}  # part B: gives paid part of it; what was left is said
        self._note(w["id"], f"{o['name']} promised to {self._plan_verb(c, 'me')} {due} and didn't"
                                + (" come" if come else "") if "at" in c
                   else f"{o['name']} promised to come and find me {due} and didn't come" if come
                   else f"{o['name']} promised me {what} {due} and didn't do it" if work
                   else f"{o['name']} promised me {what} {due} and didn't hand over the {offer_side(left)} still owed"
                   if part else f"{o['name']} promised me {what} {due} and didn't hand it over")
        # (Engine 158: the breach's actor_note keeps breach_note's words, which cause_violations recomputes)
        self._note(o["id"], f"didn't do the {what} I promised {w['name']} {due}"
                   + (f" because {DROP_REASON[cause]}" if cause in LETS_GO else "") if work else note)
        self._occasion(w, "no_show" if come else "let_down", 500 + w["traits"]["emotionality"] // 3, o["id"], bid,
                       "remaining " + offer_side(left) if part and self._persistent() else "" if come else what)
        # the breach becomes a claim the wronged side holds, and relay-1 carries it from there. A body a player holds
        # takes none (Claims._claim): its belief, its cooling and its note are the record, and the player saw it
        self._claim(w, o, "broke_come" if come else "broke", bid, due if come else f"{what} {due}")
        self._mine_after(rec, i, "broke", bid)
        self._contract_close(rec)
        return bid

    def _could_have(self, o: dict, c: dict) -> bool:
        """71: whether `o` holds what the clause owes, or could buy it now: the coin it owes is its, and the stall
        holds the food it lacks at a price it can pay on top (as _fetch asks)."""
        if any(k not in COUNTS for k in c["what"]):
            return self._has(o, c["what"])  # fetch only buys food
        food, coin = c["what"].get("food", 0), c["what"].get("coin", 0)
        short = food - o["inv"]["food"]
        return o["inv"]["coin"] >= coin and (short <= 0 or (self.state["market_food"] >= short
                                                            and o["inv"]["coin"] - short * self._price() >= coin))

    def _short(self, o: dict, c: dict) -> str | None:
        """71: why one that meant to keep a clause and doesn't hold what it owes couldn't, if it couldn't: its fetch's
        buy left it short ("fetched", `fetch_short`; one that bought it and lost it after is "late"), or at no tick
        of its window (`could`, Review of #159:
        the stall read at the breach alone could empty or fill just before) did it hold what it owes or could it
        buy it (a clause left with no due time has no window: as it stands when the two meet): the coin it owes isn't its ("coin"), else the stall lacked the food or it the price ("stall"). None
        otherwise: it could have, and didn't (a deliberation took its time, or it gave or ate the food), so the
        breach is "late", which it makes good."""
        if c.get("fetch_short"):
            return "fetched"
        if c.get("could") if not c.get("owed") else self._could_have(o, c):  # owed: no window, so as it stands
            return None
        if any(k not in COUNTS for k in c["what"]):
            return "goods"
        return "coin" if o["inv"]["coin"] < c["what"].get("coin", 0) else "stall"

    def _made_good(self, y: dict) -> set:
        """The breaches `y` holds a claim of the repair of (a claim whose origin is a `mended` event): their event
        ids. Empty in a world that holds no promises. Such a breach is no longer passed on by `y` (Claims._gossip):
        the repair's claim, "promised ... and handed it over late", says both."""
        if self._contract_params() is None:
            return set()
        return {self.events[h["origin"]].data["breach"] for h in y.get("claims", [])
                if h["k"] in ("late", "late_come") and self.events[h["origin"]].kind == "mended"}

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
        name = agents[by]["name"]
        heard = "people say" if c.get("hearsay") else f"heard from {agents[c['from']]['name']}"  # relay-4: no teller
        # record-lines (b): whom the word was broken to, never left out: "me" where `x` is the one it was broken to, at
        # any hop; else as the claim's hop has it (claims.words: the name one hop on, "someone" further out)
        to = "me" if c["to"] == x["id"] else agents[c["to"]]["name"] if c["hops"] <= 1 else "someone"
        rr = self._rel(x, by)
        if kind == "breach":
            if key in x["beliefs"] or c["origin"] in mended:
                return
            x["beliefs"][key] = HEARD_BROKE.format(name=name, to=to, heard=heard)
            x["belief_causes"][key] = eid
            self._unkept(x, by)  # Engine 157 K2: never both
            rr["affinity"], rr["cause"] = max(-1000, rr["affinity"] - BREACH_HEARD), eid
            return
        known = {h["origin"] for h in held if self.events[h["origin"]].kind == "breach"}
        if key not in x["beliefs"] or self._broken_to(x, by) is not None or not known <= mended:
            return  # nothing heard to lift; or a wrong of its own, which only its own repair lifts; or another stands
        del x["beliefs"][key], x["belief_causes"][key]
        x["beliefs"][late] = HEARD_LATE.format(name=name, to=to, heard=heard)
        x["belief_causes"][late] = eid
        rr["affinity"], rr["cause"] = min(1000, rr["affinity"] + BREACH_HEARD // 2), eid

    def _heard_kept(self, x: dict, c: dict, eid: int):
        """Engine 157 K2 (--standing): `x` has just taken up claim `c`, that someone kept their word (kind kept or
        kept_come), in event `eid` (a talk, or a `told`): relay-1's uptake (Sim._pass), as _heard_word is for a broken
        one. Only a claim whose origin is a `kept` event counts, never the keeper hearing of itself, and once a keeper:
        not while `x` holds that they kept it (kept:) or that they broke one (broke:; a breach heard or suffered later
        takes kept: away, _unkept). `x` then holds that they keep their word (HEARD_KEPT, worded as HEARD_BROKE is), with
        the hearing as its cause, and warms to them by the stake's kept_heard. No event of its own: the relay is it."""
        st = self._standing_stake()
        if st is None or self._contract_params() is None or c["by"] == x["id"] or self.events[c["origin"]].kind != "kept":
            return
        by, agents = c["by"], self.state["agents"]
        key = f"kept:{by}"
        if key in x["beliefs"] or f"broke:{by}" in x["beliefs"]:
            return
        heard = "people say" if c.get("hearsay") else f"heard from {agents[c['from']]['name']}"  # relay-4: no teller
        to = "me" if c["to"] == x["id"] else agents[c["to"]]["name"] if c["hops"] <= 1 else "someone"
        x["beliefs"][key] = HEARD_KEPT.format(name=agents[by]["name"], to=to, heard=heard)
        x["belief_causes"][key] = eid
        rr = self._rel(x, by)
        rr["affinity"], rr["cause"] = min(1000, rr["affinity"] + st["kept_heard"]), eid

    # ------------------------------------------------------------------ G2: a promise to come, said face to face
    def _vows(self) -> bool:
        """G2: whether this world reads a villager's replies for a promise to come (the contracts stake's `vows`,
        with `propose` and relay's `come`, whose walk keeps it)."""
        cfg = self._contract_params()
        return cfg is not None and bool(cfg["vows"]) and bool(cfg["propose"]) and self._come() is not None

    def _vow_standing(self, a: dict, sp: dict) -> bool:
        """Whether something already stands between villager `a` and the body `sp` that a promise to come would say
        again or say against (Steering 15:14Z): a draw about sp's request to come that still holds, yes or no; a yes
        of a's to come to sp still open; an open contract between the two (T1's, or a come already promised); or a
        word `a` broke to `sp` and hasn't made good. The record then says what happens, so nothing is read."""
        return (any(d["to"] == sp["id"] for d in a.get("drawn", []))
                or any(c["to"] == sp["id"] and "end" not in c for c in a.get("comes", []))
                or bool(self._between(a["id"], sp["id"])) or self._broken_to(sp, a["id"]) is not None)

    def _vow_open(self, a: dict, to: int) -> bool:
        """G2: whether `a` owes `to` an open come clause: a promise to come, said and held, not yet kept or broken."""
        return any(r["clauses"][i]["kind"] == "come" for r, i in self._owed(a["id"], to))

    def _vow_file(self, a: dict, sp: dict, rid: int, says: str, apart: bool, line: str = "", said: bool = False):
        """G2: villager `a` has just said `says` to the player's body `sp` (the `reply` event `rid`). Where nothing
        stands between them, its words are to be read for a promise to come, apart from it (vow_prompt, a call of kind
        `vow` at temperature 0), off the answer's path: filed here, sent by the next commit (_vow_fly) and landing two
        ticks on in a held world (pace-2), the next tick otherwise. It is keyed on the reply, so it takes no
        villager's one call. vow-gate (engine 119): only a reply to a line the player said (`said`: its occasion is a
        `said` event, whose words `line` quotes) that asks it to come or to meet (vow_asked) is read, and only where
        the reply holds nothing back (vow_hedged) and takes no message for someone else; any other reply books no
        come."""
        from dataclasses import asdict
        from .events import canonical
        from .memory import prompt_hash
        from .minds import MindRequest
        if not self._vows() or not says or apart or self._possessed(a) or not self._possessed(sp) \
                or self._vow_standing(a, sp):
            return
        tick, cfg = self.state["tick"], self._contract_params()
        where = plan_where(sp["name"], self.map["places"]) if cfg["plans"] else None
        if said and vow_asked(line) and not vow_hedged(says) and "tell" not in self.events[rid].data:
            view = {"reply": rid, "to": sp["id"]}
            prompt = vow_prompt(a["name"], sp["name"], says)
            if cfg["plans"]:  # plans-1: the line it answers is read too, for the place and the time
                view.update(where=where, day=list(PLAN_DAY), time=list(PLAN_TIME), line=line)
                prompt = plan_prompt(a["name"], sp["name"], line, says, where)
            req = MindRequest("vow", a["id"], tick, prompt, prompt_hash(prompt), {"vow": view}, attempt=VOW_ATTEMPT)
            fields = calls.frozen(asdict(req), "vowing")
            self.state.setdefault("vowing", {})[str(rid)] = {"req": canonical(fields),
                                                             "due": tick + (2 if self._pace2() else 1)}
        if cfg["plans"] and cfg["plans_bring"] and bring_goods(line, says) \
                and self.events[rid].data.get("gives", "nothing") == "nothing":
            # plans-2b: the line or the reply names a good (as a place is named: "Bring me bread." "Aye, I will.")
            # and the reply hands nothing over now: read too for a promise to bring it later.
            # Filed beside the vow reading under the reply's id, negated, so it flies with it and lands before it
            # (Sim._commit lands a villager's readings in key order): a held bring stands for the coming too. The
            # vow-gate doesn't hold it back: it reads a bring with or without a vow reading beside it, as before
            view = {"reply": rid, "to": sp["id"], "where": where, "day": list(PLAN_DAY), "time": list(PLAN_TIME),
                    "line": line, "giver": [a["name"], sp["name"], *BRING_GIVER_ELSE],
                    "what": [*BRING_WORDS, BRING_ELSE], "count": list(BRING_COUNT), "back": list(BRING_BACK)}
            prompt = bring_prompt(a["name"], sp["name"], line, says, where)
            req = MindRequest("bring", a["id"], tick, prompt, prompt_hash(prompt), {"bring": view}, attempt=BRING_ATTEMPT)
            fields = calls.frozen(asdict(req), "vowing")
            self.state.setdefault("vowing", {})[str(-rid)] = {"req": canonical(fields),
                                                              "due": tick + (2 if self._pace2() else 1)}

    def _vow_fly(self) -> dict:
        """G2: called only by Sim._commit, before any reply of the tick is applied. Sends every filed reading not out
        yet (those of the last tick's replies, and any a restart lost), and returns the readings due now as
        {reply event: (request, reply)}, unapplied: _commit lands them (_vow_land) after every other reply of the
        tick, in _order. Replay serves each from the record."""
        from .minds import MindRequest, due_reply
        import json
        st, tick = self.state, self.state["tick"]
        filed = st.get("vowing", {})
        for key in sorted((k for k in filed if int(k) not in self._wfut), key=int):
            self._wfut[int(key)] = self._send(MindRequest(**json.loads(filed[key]["req"])))
        due = {}
        for key in sorted((k for k, f in filed.items() if f["due"] <= tick), key=int):
            f, rid = filed.pop(key), int(key)
            req = MindRequest(**json.loads(f["req"]))
            reply = due_reply(self.mind, req, self._wfut.pop(rid), replaying=self.expected is not None)
            due[rid] = (req, reply)
        if not st.get("vowing", True):
            del st["vowing"]
        return due

    def _vow_land(self, req, reply, out):
        """G2: a reading lands, `out` its parsed reply: its mind event (found by the villager, the reply's tick and
        VOW_ATTEMPT), then, on a
        yes where nothing stands between the two now and no player has taken the villager, a `come` clause (_vow_made)."""
        from .memory import tokens
        if req.kind == "bring":
            return self._bring_land(req, reply, out)
        rid = req.view["vow"]["reply"]
        data = {"kind": req.kind, "attempt": req.attempt, "reply": rid}
        if req.tick != self.state["tick"]:
            data["filed"] = req.tick
        if "line" in req.view["vow"]:  # plans-1c: the line the reading read beside the reply, which the place guard reads
            data["line"] = req.view["vow"]["line"]
        a, sp = self.state["agents"][req.agent_id], self.state["agents"][req.view["vow"]["to"]]
        yes = isinstance(out, dict) and out.get(VOW_KEY) == "yes" and not self._possessed(a) \
            and not self._vow_standing(a, sp)
        if yes and "where" in req.view["vow"]:  # R3: a day or a time of day the two lines don't carry is unset
            out, unsaid = plan_anchor(out, data.get("line", ""), self.events[rid].data["says"], self._said_hour(rid),
                                      self._said_day(rid))
            if unsaid:
                data["unsaid"] = unsaid
        slots = self._plan_slots(a, sp, req.view["vow"], out) if yes and "where" in req.view["vow"] else ()
        unheld = plan_unheld(out, data.get("line", ""), self.events[rid].data["says"], slots[0], slots[2]) \
            if slots else None
        if unheld:
            # vow-hold (Steering 2026-12-11 05:58Z): words naming a place or a time of day the ledger can't hold as
            # said are words only, never a promise to come by bedtime tomorrow, kept by any walk-up; the reading's
            # event says why (later_day, no_time, unheld)
            data["unheld"] = unheld
        eid = self._emit_mind(req, reply, data, [rid], tokens(req.prompt))
        if yes and not unheld:
            # plans-2a: the meeting is the player's word too where the player's own line names the place
            mine = bool(slots and slots[0] and self._contract_params()["plans_mine"]
                        and plan_named(slots[0], req.view["vow"].get("line", "")))
            self._vow_made(a, sp, rid, eid, *slots, mine=mine)

    def _bring_land(self, req, reply, out):
        """plans-2b: a `bring` reading lands: its mind event, then, where every check passes and nothing stands
        between the two now, a `hand` clause (_bring_made). The checks, each on the reading's listed field and the
        words (a failed one holds nothing): the giver is the villager; the good is food or coin and the line or the
        reply names it (BRING_WORDS); the count is 1, or 2 or 3 where the lines say the number; nothing is asked back (a price is
        a deal, the typed offer's ground); the reply handed nothing over itself. Its place and time are plans' own
        slots (_plan_slots), with a day the engine can't hold holding nothing, since a promise for next week isn't
        one for today. A place with no time of day is gone to at once only by one that holds the goods; otherwise
        the place is dropped and the goods are owed by the next dusk, as any promise of food is."""
        from .memory import tokens
        from .sim import TICKS_PER_DAY
        view = req.view["bring"]
        rid = view["reply"]
        data = {"kind": req.kind, "attempt": req.attempt, "reply": rid, "line": view["line"]}
        if req.tick != self.state["tick"]:
            data["filed"] = req.tick
        # R3: a day or a time of day the two lines don't carry is unset, as for a come (plan_anchor)
        out, unsaid = plan_anchor(out, view["line"], self.events[rid].data["says"], self._said_hour(rid),
                                  self._said_day(rid))
        if unsaid:
            data["unsaid"] = unsaid
        eid = self._emit_mind(req, reply, data, [rid], tokens(req.prompt))
        a, sp = self.state["agents"][req.agent_id], self.state["agents"][view["to"]]
        if not isinstance(out, dict) or self._possessed(a) or self._vow_standing(a, sp):
            return
        what = self._bring_what(a, view, out)
        if what is None:
            return
        tick, cfg = self.state["tick"], self._contract_params()
        day, time = out.get("day"), out.get("time")
        days = PLAN_DAY.get(day) if isinstance(day, str) and day in view["day"] else 0
        timed = isinstance(time, str) and time in view["time"] and PLAN_TIME.get(time) is not None
        if days is None:
            return  # a later day: nothing the engine can hold
        place, at, word = self._plan_slots(a, sp, view, out)
        if timed and at is None:
            return  # a time of day it can't be up for: nothing held, not another time
        if at is not None and word is None and not self._has(a, what):
            place = at = None  # a place with no time, and the goods to fetch first: owed by dusk instead
        due = None
        if at is None:
            place = None
            due = (tick // TICKS_PER_DAY + days) * TICKS_PER_DAY + BRING_SLOT
            if due - tick < cfg["window"] + DUE_MIN:
                due += TICKS_PER_DAY
        mine = bool(place and cfg["plans_mine"] and plan_named(place, view["line"]))
        self._bring_made(a, sp, rid, eid, what, place, at, word, due, mine)

    def _said_hour(self, eid: int) -> int:
        """The clock's hour, 0 to 23, at event `eid` (R3: what "now" means in the words said then)."""
        from .sim import TICKS_PER_DAY
        return (self.events[eid].tick % TICKS_PER_DAY) * 24 // TICKS_PER_DAY

    def _said_day(self, eid: int) -> int:
        """The day of event `eid` as the clock names it (R3: what "on Day 2" means in the words said then)."""
        from .sim import TICKS_PER_DAY
        return day_number(self.events[eid].tick, TICKS_PER_DAY)

    def _bring_what(self, a: dict, view: dict, out: dict) -> dict | None:
        """plans-2b: the side a `bring` reading's fields hold, {good: count}, or None where a check fails (the giver,
        the good, named by the reply or else by the line (bring_named), the count, nothing asked back)."""
        says = self.events[view["reply"]].data["says"]
        good = out.get("what")
        if out.get("giver") != a["name"] or good not in BRING_WORDS or good not in bring_named(view["line"], says) \
                or out.get("back") != BRING_BACK[0]:
            return None
        n = bring_count(out.get("count"), view["line"], says)
        return None if n is None else {good: n}

    def _bring_made(self, a: dict, sp: dict, rid: int, eid: int, what: dict, place: str | None, at: int | None,
                    time: str | None, due: int | None, mine: bool) -> int:
        """plans-2b: `a` said (reply `rid`, read in `eid`) that it would bring `sp` `what` later: a `contract` the
        villager made (`proposed`, `bring`), its clause a `hand` of the goods, with plans' `at` (and `place`, `time`)
        and due an hour after it, or with no time due at `due`. Under `plans_mine`, at a place the player's own line
        names, the player's half is a clause too, as a meeting's is (2a)."""
        from .sim import offer_side
        clause = {"by": a["id"], "to": sp["id"], "kind": "hand", "what": dict(what),
                  "due": at + PLAN_WAIT if at is not None else due, "state": "open", "event": None,
                  **({"at": at} if at is not None else {}), **({"place": place} if place else {}),
                  **({"time": time} if time else {})}
        clauses = [clause]
        if mine and place and at is not None:
            clauses.append({"by": sp["id"], "to": a["id"], "kind": "come", "what": {}, "due": clause["due"],
                            "state": "open", "event": None, "at": at, "place": place,
                            **({"time": time} if time else {}), "mine": 1})
        cid = self._emit("contract", "rule", a["id"], {"parties": [a["id"], sp["id"]], "with": sp["id"],
                                                       "clauses": [dict(c) for c in clauses], "proposed": 1,
                                                       "bring": rid, "said": self.events[rid].data["says"]}, [rid, eid])
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": self.state["tick"], "parties": [a["id"], sp["id"]], "clauses": clauses})
        x = self._plan_x(clause)
        self._note(a["id"], f"promised {sp['name']} to {self._plan_verb(clause, 'them')} {x}")
        self._note(sp["id"], f"{a['name']} promised to {self._plan_verb(clause, 'me')} {x}")
        self._sayback(a, sp, rid, cid)  # R4: said back, if still face to face and nothing said since
        return cid

    def _plan_slots(self, a: dict, sp: dict, view: dict, out: dict) -> tuple:
        """plans-1: the reading's `where`, `day` and `time` as the world can hold them: (place or None, at or None,
        the time's word or None). A place is one the reading was offered other than the first ("wherever they are").
        A time of day is held in the villager's own day (plan-hours: _plan_hour), far enough off to walk there, at
        least a tick; "right away" at a place is the longer of the two walks there and a tick on. A slot that isn't
        real is dropped: a place alone is gone to at once, a time alone is when it comes to find them, and neither
        is 67's promise to come by bedtime tomorrow. A time of day whose usual hour has passed is tomorrow's
        (plan-hours, plans-1c). A place is held only when the two lines name it (plans-1c: plan_named)."""
        from .sim import TICKS_PER_DAY
        from .worldmap import travel_ticks
        tick, places = self.state["tick"], self.map["places"]
        where, day, time = out.get("where"), out.get("day"), out.get("time")
        days = PLAN_DAY.get(day, 0) if isinstance(day, str) and day in view["day"] else 0
        word = time if isinstance(time, str) and time in view["time"] and PLAN_TIME.get(time) is not None else None
        if days is None or (days and word is None):
            # a day the engine can't hold, or tomorrow with no time of day: no slot at all, 67's promise (the woods
            # tomorrow isn't the woods now)
            return None, None, None
        place = where if isinstance(where, str) and where in view["where"][1:] and where in places \
            and plan_named(where, view.get("line", ""), self.events[view["reply"]].data["says"]) else None
        walk = travel_ticks(self._pos(a), places[place]["anchor"]) if place else 0
        at, today = None, tick // TICKS_PER_DAY
        if word is not None:
            at = self._plan_hour(a, today + days, word, place, tick + walk + 1)
            if at is None and not days:
                # plans-1c: a time of day that has passed is tomorrow's. Passed is no hour of its window left to
                # reach and be up for today, not its usual hour gone by (Review of #189, F1: "tonight" said at
                # 20:40 is tonight)
                days = 1
                at = self._plan_hour(a, today + days, word, place, tick + walk + 1)
            if word is not None:
                if at is None and days:  # Review of #184, F1: a later day's time it sleeps through takes the place
                    return None, None, None  # with it: the woods tomorrow morning isn't the woods now
                word = word if at is not None else None
        if at is None and place:
            at = tick + max(walk, travel_ticks(self._pos(sp), places[place]["anchor"])) + 1
            if not self._plan_awake(a, at, place):  # too near its bedtime to go and wait: no place either
                place = at = None
        return place, at, word

    def _plan_hour(self, a: dict, day: int, word: str, place: str | None, soonest: int) -> int | None:
        """plan-hours: the tick `a` is to be there for a time of day on `day`: its usual hour, or the nearest tick of
        its window (the earlier of two as near) that `a` can reach and is up for through the wait; None with none."""
        from .sim import TICKS_PER_DAY
        lo, hi = PLAN_WINDOW[word]
        for t in sorted(range(lo, hi), key=lambda t: (abs(t - PLAN_TIME[word]), t)):
            at = day * TICKS_PER_DAY + t
            if at >= soonest and self._plan_awake(a, at, place):
                return at
        return None

    def _plan_awake(self, a: dict, at: int, place: str | None) -> bool:
        """plans-1 (Review of #183, F2): whether `a` is up to be there at `at` and through the hour after: today,
        before its bedtime; on a later day, after the latest it wakes (its rhythm's jitter) and the walk from its
        home, and before the earliest it goes to bed. A time it sleeps through isn't a real slot."""
        from .sim import TICKS_PER_DAY, VILLAGE_WAKE_MIN
        from .worldmap import travel_ticks
        if at // TICKS_PER_DAY == self.state["tick"] // TICKS_PER_DAY:
            return a["sleep_tick"] is None or at + PLAN_WAIT <= a["sleep_tick"]
        r, places = a["rhythm"], self.map["places"]
        wake = VILLAGE_WAKE_MIN + r["chronotype_min"]
        walk = travel_ticks(places[a["home"]]["anchor"], places[place]["anchor"]) if place else 0
        up = (wake + r["jitter_max_min"]) // 10 + 2 + walk
        down = (wake - r["jitter_max_min"]) // 10 + (1440 - r["sleep_need_min"]) // 10
        return up <= at % TICKS_PER_DAY and at % TICKS_PER_DAY + PLAN_WAIT <= down

    def _plan_state(self, a: dict, to: int) -> str | None:
        """plans-1: the one value of an answer's COME_STATE field while `a` owes `to` an open come with a time: what
        the clause holds, in place of H3's "when you have time of your own"."""
        c = next((r["clauses"][i] for r, i in self._owed(a["id"], to) if "at" in r["clauses"][i]), None)
        return None if c is None else f"yes: you {self._plan_verb(c, 'them')} {self._plan_x(c, True)}"

    def _plan_x(self, c: dict, said: bool = False) -> str:
        """A come clause's place and time in words, after "promised to come and find them" or "to meet them": 67's
        due time for one with no `at`; "in the woods at dusk on Day 2", "at dusk today" (`said`), or the place alone
        where `at` is no named time of day."""
        return plan_x(c, self.state["tick"], said, self.state["agents"])

    @staticmethod
    def _plan_verb(c: dict, whom: str) -> str:
        if c["kind"] != "come":  # plans-2b: a promise to bring goods
            from .sim import offer_side
            return f"bring {whom} {offer_side(c['what'])}"
        if c.get("tw") is not None:  # two-way: a meeting at a place of the map; a visit to them, or to a home
            return f"meet {whom}" if c.get("place") in PLAN_PLACES else f"come and see {whom}"
        return f"meet {whom}" if "place" in c else f"come and find {whom}"

    def _vow_made(self, a: dict, sp: dict, rid: int, eid: int, place: str | None = None, at: int | None = None,
                  time: str | None = None, mine: bool = False) -> int:
        """G2: `a` said (reply `rid`, read yes in `eid`) that it would come to `sp` later: a `contract` the villager
        made (`proposed`, `vow`), its one clause a `come` with nothing handed over, due at a's bedtime tomorrow, or the
        next one after it should that fall under a day after the reply (Steering 15:14Z: a "tomorrow" isn't broken tonight).
        come-2 (68): the contract carries the reply's words (`said`), so the player's list can quote the time the
        villager named beside the world's own, later, deadline (the 67 AI playtest: "this evening" read "by bedtime
        tomorrow")."""
        from .sim import TICKS_PER_DAY
        said = self.events[rid].tick
        due = a["sleep_tick"] + TICKS_PER_DAY
        while due - said < TICKS_PER_DAY:
            due += TICKS_PER_DAY
        if at is not None:  # plans-1: the time the words named, and an hour's wait
            due = at + PLAN_WAIT
        clause = {"by": a["id"], "to": sp["id"], "kind": "come", "what": {}, "due": due, "state": "open", "event": None,
                  **({"at": at} if at is not None else {}), **({"place": place} if place else {}),
                  **({"time": time} if time else {})}
        clauses = [clause]
        if mine and place and at is not None:
            # plans-2a (engine 86; Steering 2026-12-09 06:11Z): the player's half of the meeting, a `come` the body
            # owes the villager at the same place and time. It is judged by what the villager saw (_mine_after)
            clauses.append({"by": sp["id"], "to": a["id"], "kind": "come", "what": {}, "due": due, "state": "open",
                            "event": None, "at": at, "place": place, **({"time": time} if time else {}), "mine": 1})
        cid = self._emit("contract", "rule", a["id"], {"parties": [a["id"], sp["id"]], "with": sp["id"],
                                                       "clauses": [dict(c) for c in clauses], "proposed": 1, "vow": rid,
                                                       "said": self.events[rid].data["says"]}, [rid, eid])
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": self.state["tick"], "parties": [a["id"], sp["id"]], "clauses": clauses})
        x = self._plan_x(clause)
        self._note(a["id"], f"promised {sp['name']} to {self._plan_verb(clause, 'them')} {x}")
        self._note(sp["id"], f"{a['name']} promised to {self._plan_verb(clause, 'me')} {x}")
        self._sayback(a, sp, rid, cid)  # R4: said back, if still face to face and nothing said since
        return cid

    def _sayback(self, a: dict, sp: dict, rid: int, cid: int):
        """R4: the reading of `a`'s reply `rid` to the player's body `sp` booked contract `cid`. `a` says it back in one
        line (sayback_says), noted in both memories as a reply is, while the two are still face to face and neither
        has said another line since the reply; otherwise nothing is said, and the booking waits for the client's cue."""
        from .sim import TICKS_PER_DAY
        from .sim_base import _quotable
        if not self._possessed(sp) or a["asleep"] or sp["asleep"] or not self._near(a, sp) \
                or any(sayback_intervenes(e) and e.actor in (a["id"], sp["id"]) for e in self.events[rid + 1:cid]):
            return
        says = sayback_says(self.events[cid].data["clauses"][0], self.state["tick"], TICKS_PER_DAY, self.state["agents"])
        self._emit("voiced", "rule", a["id"], {"to": sp["id"], "says": says, "contract": cid, "turn": SAYBACK_TURN},
                   [cid])
        self._exchange(a)  # living-1: a line of the exchange, as its reply was
        quoted = _quotable(says, 200)
        self._note(a["id"], f'I told {sp["name"]}: "{quoted}"')
        self._note(sp["id"], f'{a["name"]} said to me: "{quoted}"')
        self._said_to(a["id"], sp["id"], quoted)

    def _vow_due(self, a: dict):
        """G2: a villager's promises to come, kept as relay-3's come is walked (Sim._come_due). Whether it means to
        is contract-1's keyed keep roll (`weighed`), drawn the first tick it can be, not 3 hours before due: a promise
        for later today has to be keepable today. One that means to goes to the body as a `seek` (a `deliver_due`
        names the clause) once the two have parted (`parted`), in its free time, once a day, not in the body's last
        waking hour, and from work only in the clause's last hour (LAST_HOUR). Reaching it keeps the word (Sim._progress: `kept`). And one more walk
        makes good a broken come (`mending` with `walk`): from the day after the breach, once, within mend_days.
        Engine 158 (F-B): promised work comes first (_work_due), from here, as sim.py has no hook of its own for it."""
        from .sim import TICKS_PER_DAY
        if self._work_due(a):
            return
        cfg = self._contract_params()
        if cfg is None or (not cfg["vows"] and not self._talk_params()["sayback"]) \
                or self._guard(a) > agenda.DISCRETIONARY \
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {}):
            return
        agents, tick, day = self.state["agents"], self.state["tick"], self.state["tick"] // TICKS_PER_DAY
        free, rl = self._errand_free(a), self._relay()
        for rec, i in self._owed(a["id"]):
            c = rec["clauses"][i]
            made = self.events[rec["id"]].data
            if not cfg["vows"] and not (self._tw_come(c) or "declared" in made or ("twoway" in made and made.get("proposed"))):
                continue
            if c.get("parted") == 0 and ("confirmed" in made or "declared" in made):
                continue
            if (c["kind"] != "come" and ("at" not in c or c.get("owed"))) or c.get("mine") \
                    or self._rule_waits(a, rec, c) or tick > c["due"]:
                continue  # (plans-2a: the player's half is the player's to keep, never walked by rule)
            b = agents[c["to"]]
            if self._will(a, b, rec, i) is None:  # Phase 4 step 1: its own turn is to decide, and hasn't yet
                continue
            if c["will"] and "at" in c:  # plans-1: it sets out in time to be there at `at`, from work too
                if c["kind"] != "come" and c["at"] - cfg["window"] <= tick < c["due"] and self._fetch(a, rec, i):
                    return  # plans-2b: short of the food it is to bring, it buys it first (71's leg); bring-fix
                    # (check 1 v4-4): never in the hour's last tick, which leaves the errand no tick to go
                self._plan_go(a, b, rec, i)
                if self._guard(a) > agenda.DISCRETIONARY:
                    return
                continue
            if c["will"] and not c.get("parted"):  # it goes to them only once the two have parted: a promise to
                if self._near(a, b):  # come later isn't kept by staying where it was said (the G2 play read, $0)
                    continue
                c["parted"] = 1
            if not c["will"] or c.get("tried") == day or b["asleep"] \
                    or (not free and tick < c["due"] - LAST_HOUR) \
                    or self._bed_near(b):
                continue
            if (grant := self._agenda_take(a, "vow_walk")) is None:
                return
            eid = self._emit("deliver_due", "rule", a["id"], {"to": b["id"], "contract": rec["id"], "clause": i},
                             [rec["id"], c["weighed"]])
            self._agenda_put(a, grant, {"do": "seek", "target": b["id"], "left": min(rl["step_ticks"], max(1, c["due"] - tick)),
                                        "event": eid, "vow": [rec["id"], i]})
            return
        if RECIPIENT_WALKS and self._meet_due(a):
            return  # Engine 157 (P1-5): it sets out to be where it is owed something, at its hour
        if not cfg["vows"] or (grant := self._agenda_take(a, "mend_walk")) is None:
            return  # relay's mend walks need a relay stake and do not preempt a running override
        for m in self.state.get("contracts", {}).get("mending", []):
            b = self.events[m["breach"]]
            if "walk" not in m or b.actor != a["id"] or b.tick // TICKS_PER_DAY >= day:
                continue
            w = agents[b.data["to"]]
            if not free or w["asleep"] or self._bed_near(w):
                continue
            eid = self._emit("mend_due", "rule", a["id"], {"to": w["id"], "breach": b.id}, [b.id])
            self._agenda_put(a, grant, {"do": "seek", "target": w["id"], "left": rl["step_ticks"], "event": eid, "mend": b.id})
            return

    def _plan_go(self, a: dict, b: dict, rec: dict, i: int, recipient: bool = False, worker: bool = False) -> bool:
        """plans-1: `a` means to keep a come with a time. A tick before it has to leave to be there at `at`, it sets
        out: to the clause's place, where it stays until the clause is settled (a `go` step; Sim._progress meets
        the body there, _contracts_due settles an hour's wait alone), or, with no place, to wherever the body is (a
        `seek`, as 67's). Its work and its day wait. Engine 157 (P1-5, `recipient`): `a` is the one clause `i` is owed
        to (`b` owes it) and means to be at its place at its hour (_meet_due): it sets out the same way, its
        `deliver_due` and step "as" "recipient", the step citing its own roll, and waits there until the clause is
        settled or its hour is over (_plan_met). Engine 158 (F-B, `worker`): `a` owes work clause `i` and sets out now
        to its source's place (the clause's `place`), its `deliver_due` citing the contract and its decision, and works
        the units there until the clause is settled (`hired`; _plan_met, Work._source_now). Returns whether it set out."""
        from .worldmap import travel_ticks
        c, tick, places = rec["clauses"][i], self.state["tick"], self.map["places"]
        if worker:
            if (grant := self._agenda_take(a, "vow_go")) is None:
                return False
            eid = self._emit("deliver_due", "rule", a["id"], {"to": b["id"], "contract": rec["id"], "clause": i,
                                                             "place": c["place"]}, [rec["id"], c["weighed"]])
            a["hired"] = {"contract": rec["id"], "clause": i, "source": c["source"], "for": c["for"]}
            self._agenda_put(a, grant, {"do": "go", "target": None, "place": c["place"], "arrived": 1, "event": eid,
                                        "left": max(1, c["due"] - tick + 2), "vow": [rec["id"], i]})
            return True
        to = c.get("place") or self._dest(b)
        if tick < c["at"] - (travel_ticks(self._pos(a), places[to]["anchor"]) if to else 0) - 1:
            return False
        if "place" not in c and (b["asleep"] or to is None):
            return False
        grant = self._agenda_take(a, "vow_go") if "place" in c else self._agenda_take(a, "vow_walk")
        if grant is None:
            return False
        mark = {"as": "recipient"} if recipient else {}
        eid = self._emit("deliver_due", "rule", a["id"], {"to": b["id"], "contract": rec["id"], "clause": i,
                                                         **({"place": c["place"]} if "place" in c else {}), **mark},
                         [rec["id"], c["meet_weighed"] if recipient else c["weighed"]])
        left = max(1, c["due"] - tick + 2)
        step = ({"do": "go", "target": None, "place": c["place"], "arrived": 1, "event": eid, "left": left,
                 "vow": [rec["id"], i], **mark} if "place" in c else
                {"do": "seek", "target": b["id"], "left": left, "event": eid, "vow": [rec["id"], i]})
        self._agenda_put(a, grant, step)
        return True

    def _meet_due(self, a: dict) -> bool:
        """Engine 157 (P1-5, plan 02 F30; RECIPIENT_WALKS): the other side of a meeting. For each open `hand` or `come`
        clause owed to `a` that names a place and an hour (`at`), in a contract the two confirmed (two-way's say-back:
        `confirmed`), not yet past its due time, not owed with no due time, and not the player's half of a meeting
        (`mine`: `a`'s own clause takes it there), whether `a` means to be there is one keyed roll on its nature, as
        contract-1's keep roll is (_will, _keep_limit toward the one who owes), drawn the first tick this asks: a
        `weighed` "as" "recipient" (stream meet:{a}:{contract}:{clause}, index the clause's `at`), held on the clause
        (`meet_will`, `meet_weighed`). In a world where causes decide (Phase 4 step 1, key `cause`; Steering S1(b)) it
        is no roll but its rule (_meet_cause), a `resolved` "as" "recipient", and nothing is drawn. If it means to, it
        sets out a tick before it must leave to be there at `at` (_plan_go). Returns whether it set out. A body a
        player holds, idle or not, is never walked here: where it goes to be owed is its player's, as the player's
        half of a meeting is (plans-2a), so the rule never weighs it."""
        if self._possessed(a):
            return False
        agents, tick = self.state["agents"], self.state["tick"]
        for rec in self._contracts():
            if "confirmed" not in self.events[rec["id"]].data:
                continue
            for i, c in enumerate(rec["clauses"]):
                if c["to"] != a["id"] or c["state"] != "open" or c["kind"] not in ("hand", "come") \
                        or "place" not in c or "at" not in c or c.get("mine") or c.get("owed") or tick > c["due"]:
                    continue
                b = agents[c["by"]]
                if "meet_will" not in c and self._contract_params().get("cause"):
                    cause, cites, detail = self._meet_cause(a, b, rec, i)
                    c["meet_will"] = int(cause not in LETS_GO)
                    c["meet_weighed"] = self._emit("resolved", "rule", a["id"], {
                        "contract": rec["id"], "clause": i, "to": b["id"], "as": "recipient", "keeps": c["meet_will"],
                        "cause": cause, **detail}, [rec["id"], *cites])
                elif "meet_will" not in c:
                    stream = f"meet:{a['id']}:{rec['id']}:{i}"
                    roll, limit = self.rng.at(stream, c["at"], 0, 999), self._keep_limit(a, b)
                    c["meet_will"] = 1 if roll < limit else 0
                    c["meet_weighed"] = self._emit("weighed", "chance", a["id"], {
                        "contract": rec["id"], "clause": i, "to": b["id"], "as": "recipient", "keeps": c["meet_will"],
                        "stream": stream, "index": c["at"], "roll": roll, "limit": limit}, [rec["id"]])
                if c["meet_will"] and self._plan_go(a, b, rec, i, recipient=True):
                    return True
        return False

    def _meet_cause(self, a: dict, b: dict, rec: dict, i: int) -> tuple[str, list, dict]:
        """Engine 157 (Steering S1(b)): in a world where causes decide, whether `a`, owed clause `i` by `b`, means to be
        at its place at its hour is its rule, as the one who owes decides its side (_keep_cause), never a roll: a
        promise of its own whose hour is within the hour of this one, somewhere else or to someone else, and that it
        has not given up, holds it there ("clash", that contract; a meeting is two people at one place, so its own
        half of this same meeting does not); a grudge against `b` keeps it away ("grudge", citing the last change in
        its feeling toward them); otherwise it goes ("word"). Nobody is hungry for being owed something, so there is
        no "hungry". Returns (cause, cited events, detail), as _keep_cause does."""
        c = rec["clauses"][i]
        for r, j in self._owed(a["id"]):
            x = r["clauses"][j]
            if "at" in x and abs(x["at"] - c["at"]) < LAST_HOUR and x.get("will", 1) \
                    and (x.get("place"), x["to"]) != (c["place"], c["by"]):
                return "clash", [r["id"]], {"with": r["id"]}
        rel = a["relationships"].get(str(b["id"]), {})
        if rel.get("affinity", 0) <= GRUDGE:
            return "grudge", [rel["cause"]] if isinstance(rel.get("cause"), int) else [], {"affinity": rel["affinity"]}
        return "word", [], {}

    def _missed_other(self, c: dict) -> dict:
        """Engine 157 (P1-5, MISSED_OTHER): for a `missed`, where the other side of clause `c` (the one it is owed to)
        was as its hour passed, and what it was doing: {"other": {"place", "activity"}}, the place None on the way
        between places, and `seen` 1 where the one who owes it saw them then (Movement.sees: at one place, or in sight
        across open ground). A client is sent `other` only with `seen` (inhabitant.scrub, Wave D G7): an out-of-sight
        villager's place and doing are no part of what the player's body knows. Empty with MISSED_OTHER off."""
        if not MISSED_OTHER:
            return {}
        o, w = self.state["agents"][c["by"]], self.state["agents"][c["to"]]
        return {"other": {"place": w["place"], "activity": w["activity"], **({"seen": 1} if self.sees(o, w) else {})}}

    def _plan_met(self, a: dict, holder: dict) -> bool:
        """plans-1: `a` stands at its clause's place on its `go` step. With the one it promised there too and awake,
        the two meet and the word is kept (as a seek that reached them). True once the step is over."""
        rec = self._contract(holder["vow"][0])
        c = rec["clauses"][holder["vow"][1]] if rec is not None else None
        if c is None or c["state"] != "open":
            self._agenda_clear(a, "plan met")
            return True
        if holder.get("as") == "recipient":  # Engine 157 (P1-5): the one owed waits out its hour there; the meeting
            return False                      # is the one who owes it's (_contracts_due), and the clause's end ends this
        if c.get("kind") == "work":  # Engine 158 (F-B): it works there until the clause is kept or broken (_errand_over)
            return False
        b = self.state["agents"][c["to"]]
        if a["place"] != c["place"] or b["asleep"] or not self._near(a, b):
            return False
        self._meet(a, b, holder["event"])
        self._agenda_clear(a, "plan met")
        self._vow_reached(a, b, holder)
        return True

    def _vow_reached(self, a: dict, b: dict, holder: dict):
        """G2: a walk of `a`'s has reached `b`. For a come clause still open: `kept` (nothing changes hands). For a
        broken one being made good: `mended`, and the walk is done."""
        from .sim import LISTEN_TICKS
        eid = None
        if holder.get("vow") is not None:
            rec = self._contract(holder["vow"][0])
            if rec is not None and rec["clauses"][holder["vow"][1]]["state"] == "open":
                c = rec["clauses"][holder["vow"][1]]
                made = self.events[rec["id"]].data
                if "tw" in c and ("confirmed" in made or made.get("proposed") or "declared" in made) and (
                        self.state["tick"] < c["at"] or not c.get("parted", 1)):
                    return  # arriving early cannot keep a timed visit or delivery
                if self._has(a, c["what"]):
                    eid = self._perform(rec, holder["vow"][1], [holder["event"]])
                else:  # plans-2b: it came without what it promised to bring: broken when the hour is over
                    rec["clauses"][holder["vow"][1]]["empty"] = 1
        elif holder.get("mend") is not None:
            held = self.state.get("contracts", {}).get("mending", [])
            m = next((m for m in held if m["breach"] == holder["mend"]), None)
            if m is not None:
                held.remove(m)
                if holder["mend"] in self._unmended(a["id"], b["id"]):
                    eid = self._mend(a, b, holder["mend"], holder["event"])
        if eid is not None and self._possessed(b) and (grant := self._agenda_take(a, "beside")) is not None:
            self._agenda_put(a, grant, {"do": "stay", "target": None, "place": self._dest(a), "event": eid, "left": LISTEN_TICKS,
                                        "talk": True})

    def _vow_walk_failed(self, a: dict, holder: dict):
        """G2: a walk that ran out without reaching the body: a come's is tried again tomorrow; a mend's is spent."""
        from .sim import TICKS_PER_DAY
        if holder.get("as") == "recipient":  # Engine 157 (P1-5): a wait for what it is owed marks nothing of the one
            return                            # who owes it
        if holder.get("vow") is not None:
            rec = self._contract(holder["vow"][0])
            if rec is not None and rec["clauses"][holder["vow"][1]].get("kind") != "work":  # (Engine 158: work's due judges it)
                rec["clauses"][holder["vow"][1]]["tried"] = self.state["tick"] // TICKS_PER_DAY
        elif holder.get("mend") is not None:
            held = self.state.get("contracts", {}).get("mending", [])
            self.state["contracts"]["mending"] = [m for m in held if m["breach"] != holder["mend"]]
