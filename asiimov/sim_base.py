"""What the parts of the engine share (asiimov/sim.py and the sim_*.py beside it).

The clock, the constants more than one part reads, and a few small pure helpers. Nothing here knows of Sim, and
this file imports no other part, so every part can import it. A name read by one part only lives in that part's
file; one read by sim.py alone lives there. Every name is still importable from asiimov.sim.
"""
from .goods import GOODS, JOBS, bare, count_words
from .verbs import REACH_STEPS

TICKS_PER_DAY = 144
SUB = 600  # time-1a (B2.1): an act's time inside its tick, f, counts 600ths of a tick, which are sim-seconds

WORKPLACE = {"farmer": "field", "crafter": "workshop", "trader": "market",
             "healer": "plaza", "guard": "plaza", "child": "plaza", "elder": "plaza",
             **{job: row["place"] for job, row in JOBS.items()}}  # make-work-real: a trade only a world with the work key has

# Intent steps (engine 7). Person steps name a target. seek, give_* and avoid move the agent; ask_kin,
# ask_food, buy_from and steal act on the tick the step starts, where the agent already is.
# (verbs.py: PERSON_STEPS, STEP_DOS, INSTANT_STEPS; ANSWER_ACTS, the player's answer to an ask aimed at its body
# (player-ask-1); RATED_ACTS, player acts that roll or buy, held to the deliberation cooldown; RULE_STEPS, person
# steps only a rule sets, never a mind (trade-1), so in no reply schema; REACH_STEPS, which go where the target
# is, then act when both are there.)
ASK_WAIT_TICKS = 6  # an unanswered ask is answered by the body's own nature after this many ticks (an hour)
WAIT_STEPS = REACH_STEPS + ("shop",)  # steps that wait to arrive somewhere, and fail if their time runs out
STEP_TICKS = {"avoid": 24}  # how long a step lasts (activities, avoid) or may take to get done (the rest)
DEFAULT_STEP_TICKS = 18     # 3 hours
MAX_STEPS = 4

IDLE_TICKS = 6              # a possessed body with no order for an hour deliberates with its own mind again

OCCASION_TICKS = 12         # an occasion the mind hasn't been asked about yet fades after 2 hours

# say-1 (joon 2026-11-16: "i should also be able to talk to the npcs"): the player says a line to a villager
# here and awake; it reaches that villager's memory and its next deliberation, which answers in words (the
# reply's reason, emitted as a `reply` event) and with an act. Spoken answers skip the deliberation cooldown
# and get SPOKEN_CALLS more calls a day than the usual cap, so a talk isn't met with silence.
SAY_MAX = 140  # (SAY_ACTS: verbs.py)

LISTEN_TICKS = 3  # say-3 (Steering 11:32Z): a listener stands still this long after a line lands, unless it leaves

# talk-1 (plan/talk-1-build-spec.md; Steering 2026-11-16 11:34Z/11:40Z): the player's line may carry a move, picked
# on a chip beside the say box. The villager's answer says yes or no first; an offered yes moves 1 food in that tick
# and logs a `deal`. Each move settles like the act named here. The engine never reads a move from the words.
TALK_MOVES = {"asks_food": "ask_food", "wants_to_buy_food": "buy_from"}

# deal-1 (plan/v0-contracts-spec.md B5; Steering 2026-11-25 03:56Z, 04:00Z, 04:06Z): the player's keyed offer. An offer
# is two sides, `give` (what the one who offers hands over) and `want` (what it asks of the other). A side holds
# counts under "food" and "coin" and, under "things", the ids of unique things; in words and in a held decision its
# things are their kinds. Nothing anyone typed is near it: the engine words both sides.
# The world's rule settles it, never a mind (32B said yes to nearly any keyed trade whatever its price:
# research/talk/deal-1-decide-registration.md): limits first, each a worded refusal with no roll and no call; nothing
# wanted is a gift and moves at once; anything else is one roll on the receiver's nature when the offer lands, held
# for the day per exact terms (a `decided` event). The receiver then answers aloud, its mind wording an answer that
# is already made, and a yes is checked again, live, and moves both sides at once in one `deal`.
OFFER_COUNTS = ("food", "coin")
OFFER_MAX = 999        # the most of a count one side may name
OFFER_THINGS = 8       # the most things one side may name


def offer_side_ok(side, goods=()) -> bool:
    """Whether `side` is one side of an offer as an act may carry it: {"food": n, "coin": n, "things": [ids]},
    each part optional, a count from 1 to OFFER_MAX, the things distinct ids. {} is the empty side. economy-1:
    `goods` are the world's goods (its stake's items), each a count a side may also name: {"tools": 2}."""
    counts = (*OFFER_COUNTS, *goods)
    if not isinstance(side, dict) or not set(side) <= {*counts, "things"}:
        return False
    th = side.get("things")
    return all(_is_int(side[k]) and 1 <= side[k] <= OFFER_MAX for k in counts if k in side) and (
        th is None or isinstance(th, list) and 0 < len(th) <= OFFER_THINGS
        and all(_is_int(i) and i >= 0 for i in th) and len(set(th)) == len(th))


def _things_words(kinds, yours: bool) -> list:
    out = []
    for kind in sorted(set(kinds)):
        n = list(kinds).count(kind)
        if yours:
            out.append(f"your {kind}" if n == 1 else f"your {n} {kind}s")
        else:
            out.append(f"{'an' if kind[0] in 'aeiou' else 'a'} {kind}" if n == 1 else f"{n} {kind}s")
    return out


def offer_side(side: dict, yours: bool = False) -> str:
    """One side of an offer in words: "6 coin", "2 food and a flower"; the listener's own: "1 of your food".
    economy-1: a good after food and coin, in the table's words and order: "2 tools", "1 of your remedies"."""
    parts = [f"{side[k]} of your {k}" if yours else f"{side[k]} {k}" for k in OFFER_COUNTS if side.get(k)]
    parts += [f"{side[g]} of your {bare(g)}" if yours else count_words(g, side[g]) for g in GOODS if side.get(g)]
    parts += _things_words(side.get("things", ()), yours)
    assert parts, "an empty side has no words: a gift and a bare ask are worded by their own sentences"
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def offer_empty(side: dict) -> bool:
    return not any(side.get(k) for k in (*OFFER_COUNTS, *GOODS)) and not side.get("things")


# The sick ask's own clauses and tail, as piloted (B5, pack sha 163da069...c5b5): rewording needs a new pilot.
SICK_ACTIONS = ("work", "home")
SICK_CLAUSES = {"work": "work goes to your work today at half pace", "home": "home keeps you at home today, earning nothing"}
# DEP-a trade-1 (research): what each supplying trade sells another
TRADE_FAILS = ("time ran out", "no coin", "refused", "none to sell")  # a supply run's ends that count against the supplier (none to sell: economy-1)
TRADE_INPUT = {"farmer": "seed and feed", "crafter": "tools", "trader": "goods", "healer": "care", "guard": "watch"}

# Asking anyone here for food (engine 10, T19). Code decides, as for ask_kin, with a seeded draw: the
# asker is given food when the roll falls under this limit (out of 1000). The target must carry at least
# 2 food. Numbers proposed in the PR and checked by steering before any model run.
SHARE_BASE = {"ask_food": 100, "buy_from": 350}  # buy_from: the coin makes a yes likelier
SHARE_KIN = 200                                   # family are likelier to agree (buy_from; ask_food uses ask_kin's rule)
SHARE_MAX = 950


def _clamp(v, lo=0, hi=1000):
    return max(lo, min(hi, v))


def _is_int(v) -> bool:
    # JSON true/false parse to bool, which Python treats as int; a mind's hour or id never is one.
    return type(v) is int


def _quotable(text: str, n: int) -> str:
    """Words for inside one double-quoted prompt field (say-1): double quotes become single, clipped to n."""
    return text.replace('"', "'")[:n]
