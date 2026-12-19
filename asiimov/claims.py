"""relay-1 (plan/relay-1-spec.md): claims, what a villager holds of what someone said or did.

A claim is a record in its holder's own state (a["claims"]), never a fact of the world: the log holds what
happened, and a claim only what this villager was told of it (R1). The two never merge, and in relay-1 a claim
moves nothing: no affinity, no belief. Only the minds read it (R4).

This module is the claims' words and nothing else: what a claim says at each hop, the cut its quote takes on the
way, and the lines a prompt shows. Sim makes, passes and delivers claims, each change inside an event.

A claim (ints and strings only):
  id      the event that gave it to this holder: the line, receipt or deal it saw, or the talk or `told` it heard in
  origin  the first cause event's id. A holder keeps one claim per origin: fewer hops, then the fresher (R9)
  by      whose line or act it is about
  to      the villager it was said or done to, who held it first
  k, x    its kind (a key of WORDS) and the kind's own detail ("1 food", "2 coin for a flower")
  quote   the words said, where there are any, cut for its hop; a cut quote ends with CUT
  about   the ids it is about: `by`, then the villagers its words name
  from    who told the holder (`by` itself at hop 0)
  tick    when the holder got it
  hops    0 as seen or heard first-hand; 1 as told by the one who was; 2 as told on from there
  what    the engine's sentence for it, as this holder has it (words(), below)
  relay   1 on a claim delivered for a held `tell`: carried on purpose, whole
"""

RELAY = {"step_ticks": 18, "quote": [120, 60, 30], "keep": 12, "a_day": 3, "open": 6}
"""The stake (stakes["relay"]), recorded in genesis. step_ticks: how long a tell's errand may take to reach its
target (a supply run's 18). quote: the most of the quoted words a claim keeps at hop 0, 1 and 2, cut at a word; a
claim on the last hop isn't passed on. keep: the most claims one villager holds (the oldest goes first, never one
held for an open tell). a_day: the most tells of one villager's for one player that have one errand day; a tell
taken past it waits for the next day with room (relay-1b, F-e: the day's limit and the queue are this one number).
open: the most tells one villager holds open for one player; past it, it takes no more (R10)."""
# relay-1b (F-c, as the words read B4-2 left it; Steering 2026-12-03 08:16Z): whether an answer's `tell` field, and
# its sentence in the tail, come before `says` (True) or after it (False), where the answer has one. One place sets
# it: the prompt's schema line, the tail and the reply's grammar all read it here. The words read B4-3 asks both.
TELL_BEFORE_SAYS = False
# relay-1b (F-a): a tell's true state, as an answer's first fields state it: still open, delivered, or lapsed
TELL_STATES = {"open": "not yet told", "told": "told", "lapsed": "never got to"}
# relay-2b (plan/relay-2b-notes.md; Steering 2026-12-03 08:44Z): the stake's own part, stakes["relay"]["voice"], for a
# world where a claim that passes is said aloud and its listener answers in words. a_day: the most passes one villager
# words in a day, as the teller; the rest pass silently, as they do without it. A world without it is relay-2a's.
# The kind order (Steering 2026-12-03 11:03Z; Voice._voice_room): a claim that is neither a theft nor a refusal
# (RANK over 1) uses only the lines before the day's last, which is kept for a theft or a refusal.
VOICE = {"a_day": 3}
# relay-3 (plan/relay-3-spec.md; Steering 2026-12-04, adopted for its $0 sizing): the stake's part
# stakes["relay"]["come"], for a world where a request a tell carries ("tell Lenri to come find me") is held on the
# tell and, when it reaches its hearer, the engine draws whether the hearer comes. base: the draw's limit out of 1000
# before the hearer's nature (half its agreeableness, a quarter of its affinity toward the asker). A relay world
# without it is engine 55's.
COME = {"base": 250}
# relay-4 (Steering 2026-12-08 00:03Z; results/raw/realness/c3-ripple/read.md): the stake's part
# stakes["relay"]["hearsay"], for a world where a claim passes on past its last quoted hop as hearsay: from hop
# len(quote) on, it keeps no teller's name ("People say") and no quote, but a `said` claim keeps its last hop's cut
# words, which are all it carries. hops: the last hop a claim reaches; one held there isn't passed on. A hearsay
# claim keeps its origin, carries no tell and is never voiced. unmet: the kinds that pass the met-gate at every hop
# (Steering 2026-12-08 00:36Z, the one registered try after the 48% read): news of a theft or a broken word may reach
# someone who has never met the one it is about; every other kind, and a `said` line above all, keeps the gate.
# A relay world without the part is engine 73's.
HEARSAY = {"hops": 7, "unmet": ["stole", "rob_tried", "broke"]}
COME_ASK = "come"  # the one request a tell can hold, as the log has it (the `tell` event's `ask`)
# An answer's `asks` field: the plain case first, said as what it is, and the visit named with whom it is to. It is
# no word of the villager's (Steering 2026-12-04 02:04Z, after two words reads: asked of the villager in its own
# answer, the field said the visit on 42 of 120 lines that ask none, and reworded on 37 of 54): its prompt and its
# reply's grammar hold nothing of it. Where the answer takes a tell, the mind reads the player's line alone, in a
# call apart with nothing of the villager (llm.asks_prompt: 72 of 72 visits, 0 of 120 others), and puts the field
# into the reply after `tell`. The engine holds what the reply says.
ASKS_HEAR = "only to hear it"


def asks_come(who: str) -> str:
    """The `asks` value that holds a request to come to `who`, the one whose line it is."""
    return f"to come to {who}"


# R3: what the hearer does about a request it is told of is drawn by the engine before it speaks, and its turn states
# it first, as a listener's turn states that nothing is done (HEARD_STATE): a field with one value, the true one.
COME_STATE = "you go to them"
# The no is final (Steering 2026-12-04 02:10Z, after the first words read: 26 of 72 answers to a plain "no" promised
# to come later anyway). It is the engine's truth: a no writes nothing, and the same line told again draws nothing new.
# And it is said in the hearer's own voice, naming the asker (Steering 03:13Z, after the second read: 8 of 72
# answers to "no, not now and not later" still said "I'll come when I have time, not before"): the reply has said
# the no itself before it writes `says`. The third words read: 0 of 72 against it.
COME_STATES = {"yes": "yes, when you have time of your own", "no": "no: I am not going to {asker}, now or later"}


def come_state(drawn: str, asker: str) -> str:
    """The one value of a hearer's COME_STATE field: what the engine drew ("yes" or "no") about `asker`'s request."""
    return COME_STATES[drawn].format(asker=asker)


# How a recorded voice call is found beside its villager's own request of the tick (0), a reflection's retry (1)
# and a private decision (2): the teller's line, and the listener's turn.
PASS_ATTEMPT, HEARD_ATTEMPT = 3, 4
# contract-3: a plea said aloud (the asker's line) and the asked one's answer, after contracts.VOW_ATTEMPT's 5
PLEA_ATTEMPT, PLEA_BACK_ATTEMPT = 6, 7
# relay-2b (Steering 2026-12-03 11:26Z, after the words read): a listener's turn is words only, and the engine holds
# no act for it. The turn says so, state first, as an answer states a message's (F-a): the tail says "You do nothing
# more about it now." with the facts, before the ask, and the reply opens with HEARD_STATE, a field with one value. The
# second words read (2026-12-03, research/relay2/words-registration.md) passed this form on every bar, with 7 of 216
# answers promising an act nothing holds; the plain turn, {says} (False), failed with 35 of 216. The plain form stays
# behind the switch so that read's bank can be rebuilt.
HEARD_STATES_NOTHING = True
HEARD_STATE = ("you do now", "nothing")
CUT = "…"  # how a cut quote ends, so a mind reads it as partial (Steering 2026-12-03 03:58Z)
CLEAN_CUT = True
_DANGLING_WORDS = frozenset((
    "a", "an", "the", "and", "or", "but", "if", "so", "to", "of", "in", "on", "at", "by", "for", "with",
    "from", "into", "about", "as", "that", "which", "who", "whom", "whose", "when", "where", "why", "how",
    "is", "are", "was", "were", "be", "been", "being", "am", "do", "does", "did", "has", "have", "had",
    "can", "could", "will", "would", "shall", "should", "may", "might", "must", "my", "your", "our", "their",
    "his", "her", "its", "this", "these", "those", "any", "some", "than", "until",
))
HEADING = "# What I've been told"
SHOWN_ANSWER, SHOWN_DAY = 3, 2  # R7: the most claims an answer's prompt shows, and a plan's or a reflection's
ANSWER_ABOUT = True  # answer-about (76): an answer shows claims about the people its line names first; False is 73's rule
ANSWER_NAMED = 2  # answer-about: how many of the people a line names have their claims shown first in its answer, before the speaker's

# The engine's sentence for each kind. {p}: who it is about. {w}, {W}, {wv}: the villager it was said or done to, as
# an object, at a sentence's start, and as a later subject: "me", "I", "I" to that villager itself; its name one hop
# on; "someone", "Someone", "they" after that (R3: detail is lost by rule, never invented). {x}: the kind's detail.
WORDS = {
    "said": "{p} said to {w}",
    "gave": "{p} gave {w} {x}",
    "offer_yes": "{p} offered {w} {x}, and {wv} said yes",
    "offer_no": "{p} offered {w} {x}, and {wv} said no",
    "offer_gone": "{p} offered {w} {x}, and left before {wv} answered",
    "want_yes": "{p} asked {w} for {x}, and {wv} gave it",
    "want_no": "{p} asked {w} for {x}, and {wv} said no",
    "want_gone": "{p} asked {w} for {x}, and left before {wv} answered",
    "stole": "{p} stole food from {w}",
    "rob_tried": "{p} tried to steal food from {w}",
    "asked_yes": "{p} asked {w} for food, and {wv} gave 1 food",
    "asked_yes_n": "{p} asked {w} for food, and {wv} gave {x} food",
    "asked_no": "{p} asked {w} for food, and {wv} said no",
    "bought_yes": "{p} bought 1 food from {w} for {x} coin",
    "bought_no": "{p} offered {w} {x} coin for 1 food, and {wv} said no",
    "ask_met": "{W} asked {p} for food, and {p} gave 1 food",
    "ask_refused": "{W} asked {p} for food, and {p} said no",
    "buy_met": "{W} asked to buy food from {p}, and {p} sold 1 food",
    "buy_refused": "{W} asked to buy food from {p}, and {p} said no",
    # relay-2a: an ask that met the engine's own no (the one asked keeps its last food). The sentence says what the
    # receipt says, "nothing to spare", and never that anyone said no
    "ask_none": "{W} asked {p} for food, and {p} had nothing to spare",
    "buy_none": "{W} asked to buy food from {p}, and {p} had nothing to spare",
    "trade_met": "{W} came to {p} for {x}, and {p} sold it",
    "trade_refused": "{W} came to {p} for {x}, and {p} said no",
    # contract-1 (asiimov/contracts.py): a promise the world held, broken or kept. Written by the engine from the
    # `breach` or `kept` event, about any body: a villager's word is news as a player's is.
    "broke": "{p} promised {w} {x} and didn't hand it over",
    "kept": "{p} promised {w} {x} and handed it over",
    "late": "{p} promised {w} {x} and handed it over late",
    # G2 (engine 67): a villager's spoken promise to come to a player's body later, held as a `come` clause
    "broke_come": "{p} promised to come to {w} {x} and didn't come",
    "kept_come": "{p} promised to come to {w} {x} and came",
    "late_come": "{p} promised to come to {w} {x} and came late",
    # Engine 157 (P1-1): a unit of work done for another (`produce` with `for`); and a gift to the village chest or
    # store (`chest_gift`), held by those who saw it: a gift to nobody in particular, so its sentence names the one
    # who saw it, as every claim's names its holder ("me" first-hand, "someone" two hops out)
    "worked_for": "{p} worked {x} for {w}",
    "gave_chest": "{p} gave {x} to the village in front of {w}",
}

# relay-2a (S2, S3; Steering 2026-12-03 08:00Z): what is news first. A theft, then a refusal of an ask, then a gift,
# a share, a met ask or words said, then a trade, a sale or its refusal. A talk pair passes the lowest number first,
# and a holder past its `keep` drops the highest first. The player's claims rank by kind like anyone's.
# contract-1 (Steering 2026-12-03 11:57Z): a broken word ranks with a theft, a wrong done to the one it was owed and
# the first news of a promise worth carrying; a word kept, or kept late, ranks with a gift.
RANK = {"stole": 0, "rob_tried": 0, "broke": 0, "broke_come": 0, "kept_come": 2, "late_come": 2,
        "asked_no": 1, "ask_refused": 1, "ask_none": 1, "want_no": 1,
        "said": 2, "gave": 2, "asked_yes": 2, "asked_yes_n": 2, "ask_met": 2, "want_yes": 2, "kept": 2, "late": 2,
        "offer_yes": 3, "offer_no": 3, "offer_gone": 3, "want_gone": 3, "bought_yes": 3, "bought_no": 3,
        "buy_met": 3, "buy_refused": 3, "buy_none": 3, "trade_met": 3, "trade_refused": 3,
        "worked_for": 2, "gave_chest": 2}  # Engine 157: with a gift
assert set(RANK) == set(WORDS)
# record-lines (b): the kinds that say a word was broken. To the one it was broken to, they say "me" at any hop
BROKEN = ("broke", "broke_come", "late", "late_come")


def words(k: str, x: str, by: str, to: str, hops: int) -> str:
    """A claim's sentence at `hops`: `by` and `to` are names."""
    w, big, later = ("me", "I", "I") if hops == 0 else (to, to, to) if hops == 1 else ("someone", "Someone", "they")
    return WORDS[k].format(p=by, w=w, W=big, wv=later, x=x)


def tell_key(asker: str, who: str) -> str:
    """relay-1b (F-a): the name of the answer's field for the message `asker` gave it for `who` (full names, as the
    `tell` field's own names are)."""
    return f"{asker}'s message to {who}"


def cut(quote: str, n: int) -> str:
    """Prefer a complete sentence within budget. Mark a partial sentence with CUT only once."""
    body = quote[:-len(CUT)] if quote.endswith(CUT) else quote
    if len(body) <= n:
        return quote
    if CLEAN_CUT:
        min_keep = (n * 2) // 5
        # A space after the stop excludes decimals and internal dots of an ellipsis.
        for end in range(n, max(1, min_keep) - 1, -1):
            if body[end - 1] not in ".!?" or body[end] != " ":
                continue
            if body[end - 2:end] == "..":
                continue
            if body[:end].rstrip(" ,;:.!?-"):
                return body[:end]
    head = body[:n + 1]
    at = head.rfind(" ")
    if at <= 0:
        return body[:n].rstrip(" ,;:.!?-") + CUT
    chunk = head[:at].rstrip(" ,;:.!?-")
    if CLEAN_CUT:
        while " " in chunk:
            lead, last = chunk.rsplit(" ", 1)
            if last.lower().strip("\"'(") not in _DANGLING_WORDS:
                break
            trimmed = lead.rstrip(" ,;:.!?-")
            if len(trimmed) < min_keep:
                break
            chunk = trimmed
    return chunk + CUT


def refused_x(why: str, g: str, count: str) -> str:
    """refused-gift memory (Steering 2026-12-12 00:23Z, plan/three-cores-steering.md): the `x` of a `said` claim
    whose line's gift the engine refused (Typed._gift_refused), from the refusal's why, the good read and the count
    read: what came of the words, in words that hold at any hop, hearsay included, said after the quote. Every other
    `said` claim's `x` is "" (the sentence, `what`, never holds it: WORDS["said"] has no {x})."""
    if why == f"no {g} to give":
        return (f"but had no {g} to hand over, so nothing changed hands" if count == "all"
                else f"but didn't have the {count} {g} to hand over, so nothing changed hands")
    return "but nothing changed hands"


def outcome(c: dict) -> str:
    """refused-gift memory: what a `said` claim's line came to, after its quote ("" for every other claim)."""
    return f", {c['x']}" if c.get("k") == "said" and c.get("x") else ""


def said(c: dict) -> str:
    """The claim as one sentence, with its quoted words where it has any, and, for a line whose gift was refused,
    what came of it (refused_x)."""
    return c["what"] + (f': "{c["quote"]}"' if c["quote"] else "") + outcome(c)


def yours(c: dict, by: str) -> str:
    """relay-2b: the claim as the engine says it to its holder, where a prompt speaks to "you" (the "# Now" of a
    pass or of a listener's turn). First-hand, the holder is "you"; further out it is the claim's own sentence,
    which names no "me". `by`: the name of the one it is about."""
    if c["hops"]:
        return said(c)
    return (WORDS[c["k"]].format(p=by, w="you", W="You", wv="you", x=c["x"]) + (f': "{c["quote"]}"' if c["quote"] else "")
            + outcome(c))


FIRST_DAY = 1  # the number the engine's words give the world's first day (0 until contract-1b; a test sets it back
# to show that nothing else moved the log)


def day_name(tick: int, ticks_per_day: int) -> str:
    """The day a tick falls on, as every word the engine writes names it: "Day 1" is the world's first day, as on
    the player's clock (contract-1b, Steering 2026-12-04 02:06Z: the engine counted from 0 and the client from 1,
    so a due day or the day of a piece of news, said aloud, was a day behind the screen; 25 of 240 spoken lines in
    contract-1's AI playtest). Ticks, and every `day` the state and the log keep, count from 0 as before."""
    return f"Day {day_number(tick, ticks_per_day)}"


def day_number(tick: int, ticks_per_day: int) -> int:
    """The number of the day a tick falls on, as day_name says it (R3: "on Day 2" is counted from it)."""
    return tick // ticks_per_day + FIRST_DAY


def line(c: dict, names: dict, ticks_per_day: int, stranger: bool = False) -> str:
    """One line of a prompt's "What I've been told": the day the holder got it, who told it, and the claim.
    `stranger`: the holder has never met the one it is about, and the line says so."""
    day = day_name(c["tick"], ticks_per_day)
    if c["hops"] == 0:
        return f"- {day}: {said(c)}"
    about = f" about {names[c['by']]}, whom I've never met" if stranger else ""
    if c.get("hearsay"):  # relay-4: no teller is named past the last quoted hop
        return f"- {day}: People say{about}: {said(c)}"
    asked = f", as {names[c['by']]} asked" if c.get("relay") else ""
    return f"- {day}: {names[c['from']]} told me{about}{asked}: {said(c)}"
