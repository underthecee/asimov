"""living-1 (joon 2026-12-10 16:23Z, P0 of the living plan: "build now", on main behind a key): a villager's own turn.

Behind the `living` stake (--living; off by default, outside --sandbox). A world without it never has a field, an
event or a call of this module. It is the research layer of 2026-12-10 (branch claude/project-thread-ma680f; tier-1
read results/raw/living/tier1/read.md: a villager's own turn is what read as alive, 70 of 84 blind pairs against 15
of 36 for the arms without one) brought into the engine with what the loop analysis measured taken out or fixed
(results/raw/living/latent-state/read.md):

  turn      The one new way to act. A living villager gets a turn of its own when a moment it set for itself arrives
            (triggers "self": seeing a person, noon, dusk, hungry, its work done; set at dawn and in any turn), or
            every `beat` ticks (triggers "clock"). It may say one line to someone here and awake (`spoke`; a
            villager spoken to gets a turn to answer while the exchange is short, a player's body is answered by
            its player) and take one action from the engine's own menu, which the engine settles or refuses with a
            receipt as ever. Words move nothing.
  dawn      One call as it wakes (triggers "self"): up to three moments of the day it wants a turn at.
  talk      A turn's menu has `talk`, which only says the turn's words, and `remind`, offered only when the ledger
            holds something a person here owes the villager (an open clause, or a broken word not made good): the
            words go to that person and the `spoke` event cites what is owed. Without them a follow-up on coin
            borrowed the menu's one ask, ask_food (51 of 121 own turns in joon's play world, 4 about food).
  lock      One writer a body. No rule talk draws a villager within `lock` ticks of a line said to it or by it
            (the dice chatted for Karone at the ticks she told the player she was busy).
  once      One responder a line. A villager's own turn waits `once` ticks after a line said to it or by it, and
            while its answer is owed; and a turn filed before a line reached the villager that same tick lands
            silent (receipt "spoken to first", its moment kept), so a line is answered by the answer alone, never
            by the answer and an own turn a tick apart. A turn that answers another villager's line is that
            exchange's own.
  ledger    A turn's prompt states what the ledger holds between the villager and whoever the turn is about, each
            way, as plain lines; where nothing is open it says "Open promises between you and X: none."

living-2 (Steering 2026-12-10 17:58Z, plan/living-2-design.md; rows of LIVING_MORE, which a living-1 world lacks
and then reads exactly as before):

  settle    The player's own hand-over (Contracts._settle_act) on a villager's turn, offered only where the ledger
            holds something the villager owes someone it can speak to and it holds the goods. The engine picks what
            moves (the promise due soonest, else the latest broken word) and reads the ledger again as the reply
            lands; it is done on the spot, with the turn's words. A gift never counts against a debt. Before it a
            pressed villager said "Here's the 3 coin I promised you", picked give_coin, and nothing moved; whether
            a broken word was ever made good was one roll at the breach (results/raw/living/latent-state/read-2.md,
            section 3: 19 of 19 marked "will" made good by rule, 0 of 9 marked "won't"). The roll stays as the
            fallback for a villager whose mind never gets the turn.
  tension   triggers "both": beside the moments a villager sets, the ledger wakes it for two things it states
            itself. Someone awake broke a word to it and has not made good, or is late with what they owe it; or
            a promise of goods of its own falls due within `soon` ticks and it does not hold them. The same
            tension wakes it at most once in `press` ticks (read-2, section 2: the wronged villager pressed for 11
            of 13 broken promises in villages with tensions, 1 of 17 without). No reading of anyone's words is a
            tension. The `trigger` event (when "tension") cites the ledger event and carries the write to `raised`.

mind-wants (Core 1, joon 2026-12-11 12:40Z: "the mind of the agent (intentions, true agentic actions based on wants
needs and impulses, persistent identity and state)"; Steering 12:53Z; plan/mind-wants-design.md; the row of
LIVING_WANTS, which a world made before it lacks and then reads exactly as before):

  wants     triggers "wants": a living villager's own turn comes only from something it holds, each a `trigger`
            event the turn cites. No dawn call and no clock moments (the diagnosis, results/raw/mind/diagnosis.md:
            38 to 52% of own turns fired at noon, dusk or "free", and the moments it set were mostly chores). What
            wakes it, the most pressing first, someone here before someone elsewhere: the ledger's tensions (as under
            "both"); an intention it holds about someone (below); what someone just did to it (the engine's own
            occasions of MOOD_BY's whys, at the occasion's own salience, which no longer asks a deliberation); a
            need past its line, weighted by its own need weights (hunger at the hunger occasion's line, fatigue,
            loneliness). The prompt says only what is true; traits and weights set the pressure and the order.
  aims      Its turn may set an intention about one person (aim_who, aim: its own words). It is held, shown in
            "# What I mean to do" and wakes it about that person, until it writes "done" or "drop: why", writes
            another for them ("changed"), holds it `keep` days ("lapsed") or sets one past `waits` ("crowded");
            each a `life` event. None ends unlogged (invariants.wants_violations re-derives them).
  aim_on    (Steering 2026-12-11 17:33Z, plan/three-cores-steering.md; LIVING_AIM_ON, which a world made before it lacks
            and then reads exactly as before) An intention may name the side of the ledger it is about, by the mind's
            choice and never by its words: where the ledger holds a debt of goods between it and someone it may name,
            the turn offers "what I owe NAME" or "what NAME owes me" (aim_on). Once nothing is owed on that side (no
            open clause of goods, no word of goods broken and not made good, whatever closed it), the engine ends the
            intention at the tick's end ("settled", citing the `kept` or `mended` that cleared it) and notes it in the
            holder's day, so it is never silent: an intention about a debt no longer outlives the debt (paid run 1's
            wants worlds: 9 of 15 did, and 5 gives to the one paid followed; results/raw/mind/aims-outlive-debts/).
            A part payment or a breach ends nothing: the debt still stands.
  aim_comes (Steering 2026-12-12 00:04Z, plan/three-cores-steering.md point 3b; LIVING_AIM_COMES, which rides aim_on's
            key and which a world made before it lacks, and then reads exactly as before) aim_on extends to comes:
            where the ledger holds an open promise to come between it and someone it may name, the turn also offers
            "my promise to come to NAME" or "NAME's promise to come to me". Once no such promise is open on that side
            (each kept or broken), the engine ends the intention at the tick's end ("settled", citing the `kept` or
            `breach` that ended the last of them) and notes it in the holder's day, so a meeting intention no longer
            outlives the meeting (paid run 2: in the arm with `cause`, 16 of 26 comes kept left one open an hour or
            more, 22 of 44 written by the turn that asked about the come; results/raw/mind/paid-run-2/README.md).

Not brought over: the feeling call (`appraise`: 36 feelings about the player, none warm, each pasted into the next
prompt as fact; dropping it was the one change blind readers preferred, 12 of 15), the self document and the night
rewrite, the memory stream, and the second-brain hook (no small model takes a turn). A moment a villager set is
shown in its own turn and dawn prompts only: it is the villager's own words and may be wrong (a wait read "collect
the 4 coin he promised" where no amount was ever said), so it is never pasted into an answer.

Private state is in a["life"]; every write is in a `life` event. Events: mind_turn, mind_dawn, life, trigger,
spoke. Both calls are filed for the commit's second round (Sim._commit, as a choice's is), asked there with the
tick's decisions and applied after them in _order, never where they are filed; replay finds each by its own attempt
number. A turn is filed only for a villager with no request of its own that tick.
"""
import json
import re
from bisect import bisect_left

from . import calls, claims as claim_rules
from .goods import bare as goods_bare, carried as goods_carried, count_words
from .memory import _fit_lines, core_section, days_named, name_days, prompt_hash, recall_slot, render_files, shown_relationships, tokens
from .contracts import GIVE_GOOD, T1_FOOD
from .facts import Between, broken, comes_owed
from .minds import MindRequest
from .rng import Rng
from .sim_base import LISTEN_TICKS, OCCASION_TICKS, TICKS_PER_DAY, WORKPLACE, _clamp, _is_int, _quotable, offer_side
from .verbs import DELIBERATE_ACTIONS, INSTANT_STEPS, VERBS

LIVING_DEFAULTS = {
    "who": "all",       # "all", or the ids of the villagers that have turns of their own
    "triggers": "self",  # "self": moments the villager sets; "clock": a turn every `beat` ticks; "none"
    "beat": 18,         # triggers "clock": ticks between turns (18 = 3 hours)
    "max_turns": 6,     # own turns per villager and day
    "max_replies": 6,   # turns set off by another villager's line, per villager and day
    "max_depth": 3,     # a line that answers a line that answers a line ... is heard, and gets no turn past this
    "turn_gap": 3,      # ticks between a villager's own turns
    "waits": 4,         # moments a villager may hold at once
    "lock": LISTEN_TICKS,  # ticks after a line said to or by a villager in which no rule talk draws it
    "once": LISTEN_TICKS,  # and in which its own turn waits: a line is answered once
}
# living-2's rows. A world made under living-1 holds none of them and reads as before: no settle, no tension
LIVING_MORE = {
    "settle": 1,        # 1: a turn's menu has `settle` where the ledger holds something the villager owes someone here
    "soon": 18,         # triggers "both": a word of its own is a tension from this many ticks before it falls due
    "press": 18,        # and the same tension wakes a villager at most once in this many ticks
}
# living-3's row. A world made under living-1 or living-2 holds none and reads as before: no feelings kept or shown
LIVING_FEEL = {
    "feel": 1,          # 1: trust, familiarity and mood are kept by the ledger's own events and shown as "# How I feel"
}
# mind-wants' row. A world made before it holds none and reads as before: no wants, no intentions
LIVING_WANTS = {
    "keep": 2,          # triggers "wants": days an intention is held from when it was set, unless it is done or dropped
}
# aim_on's row (Steering 2026-12-11 17:33Z). A world made before it holds none and reads as before: no side named
LIVING_AIM_ON = {
    "aim_on": 1,        # triggers "wants": an intention may name its side of the ledger, and ends once that side is clear
}
# aim_comes' row (Steering 2026-12-12 00:04Z point 3b). It rides aim_on's key: a world made before it holds none and
# reads as before, no promise to come named
LIVING_AIM_COMES = {
    "aim_comes": 1,     # with aim_on: an intention may name a promise to come between the two, and ends once it is over
}
# Engine 157 (F3b; plan 02 P1-3d: a villager pitched the player the same hoe three times, since an intention to sell had
# no end the ledger could see): aim_trade's row. It rides aim_on's key, and only with aim_on: a world made before it
# holds none and reads as before, no trade named
LIVING_AIM_TRADE = {
    "aim_trade": 1,     # with aim_on: an intention may name a trade of a good with someone here, and ends once it moved
}
SELL, BUY = "sell", "buy"  # aim_trade: a side "sell:GOOD" (it means to sell them that good) or "buy:GOOD" (to buy it)
TRADE_SIDES = 6  # aim_trade: the most trades a turn offers, the people here by id and the goods in the table's order
MINE, THEIRS = "mine", "theirs"  # aim_on: an intention about what it owes them, or about what they owe it
COME_MINE, COME_THEIRS = "come_mine", "come_theirs"  # aim_comes: about its promise to come to them, or theirs to it
COME_SIDES = (COME_MINE, COME_THEIRS)
TRIGGERS = ("self", "clock", "none", "both", "wants")
SELF_SET = ("self", "both")  # triggers under which a villager sets its own moments ("both": and the ledger's tensions)
TENSE = ("both", "wants")  # triggers under which the ledger's tensions wake a villager
WANTS = "wants"  # its own turns come only from what it holds: wants, needs, what was done to it, intentions
ATTEMPT = {"dawn": 12, "turn": 13}  # how replay finds the round's calls beside the villager's own request of the tick (minds.mind_key)
WAITS = ("see", "noon", "dusk", "hungry", "free")
WAIT_AT = {"noon": 72, "dusk": 108}
WAIT_WORDS = {"noon": "at noon", "dusk": "at dusk", "hungry": "when I am hungry", "free": "when my work is done"}
SAY_CHARS, DO_CHARS = 240, 120
NOBODY = "nobody"
NONE_SIDE = "none"  # aim_on: the intention is about no side of the ledger
TALK, REMIND, SETTLE = "talk", "remind", "settle"
# a turn's actions that are done on the spot: one who speaks stays to hear the answer, so any other is not taken
STAYS = ("wait", TALK, REMIND, SETTLE, "buy_food", "ask_kin", "ask_food", "buy_from", "steal")
GIVES = ("give_food", "give_coin")  # handed to the one it speaks to, a gift goes with its words
LEAVES = ("home", "avoid")  # a turn that says goodbye and heads off does not stay to listen
TURN_TOKENS = {"turn": 260, "dawn": 220}  # the room a life call's reply needs (llm.LLMMind.body)
LIFE_KINDS = tuple(TURN_TOKENS)
TURN_CLAUSES = {"wait": "wait carries on with what you are doing",
                "seek": "seek goes to find a person, wherever they are, so you can speak with them",
                TALK: "talk only says your words to the person in say_to, and nothing else happens",
                REMIND: "remind asks the person in target, who is here, for what they owe you (say it in your words)",
                SETTLE: "settle hands the person in target, who is here, what you promised them and still owe, now: it "
                        "is the only way to pay what you owe or to make good a promise you broke"}
NO_OPEN = "Open promises between you and {who}: none."
# living-3 (Steering 2026-12-10 17:58Z, plan/living-2-design.md items 4 to 7): what a villager feels, kept by the engine
# and moved only by the ledger's own events, each move a `life` event citing its event. Warmth is main's `affinity`.
FEEL_STATE = {"mood": 0}
FEEL_MAX = 1000
MOOD_BY = {"gift": 1, "repaid": 1, "came": 1, "came_late": 1, "refused": -1, "let_down": -1, "no_show": -1,
           "robbed": -2, "rob_tried": -1}  # an occasion's sign on the mood (Sim._occasion's whys), times the step below
TRUST_BY = {"kept": 1, "mended": 1, "breach": -1}
TRUST_BY_WHY = ("repaid", "came", "came_late", "let_down", "no_show")  # the occasions that cite such an event  # trust moves only on these (Steering: kept, came, breach, no_show,
# mended: a coming kept is a `kept`, a no-show a `breach`), when the occasion cites one of them
FEEL_TALK = ("talk", "said", "reply", "spoke")  # a day the two spoke: familiarity counts such days, once a pair-day
HISTORY_CAUSES = 4  # with persistence
CAUSES = 2  # the causes shown a person: the latest moves of trust or mood about them
IMPULSES = tuple(MOOD_BY)  # mind-wants: the occasions that are a wanting villager's own turn, at their own salience
NEEDS = ("hungry", "hungry_coin", "tired", "lonely")  # and its needs past their lines
WANT_SAID = {"tired": "you are tired", "lonely": "you feel lonely"}  # (hunger is said as the occasion says it)
KIN = "kin"  # and an adult of its family hungry with no food, while it has food to spare (a dependant the household
KIN_MEAL, KIN_LINE, KIN_SPARE = 500, 700, 2  # feeds by rule): from the meal line (Economy._eat) up, by its kin_care
AIM_ENDS = ("done", "dropped", "changed", "lapsed", "crowded", "settled")  # settled: aim_on, its side clear
PROMISE, PROMISE_PRESSURE = "promise", 1000  # Phase 4 step 1 (contracts key `cause`): a promise of its own the rule
# asks it about (Contracts._keep_decide) wakes it first, and its turn's `keep` decides whether it keeps its word
SICK_KIN = "sick_kin"
LACK_GOOD = "lack_good"
TURN_HOOK_NOTE = ("- If someone here can help with a real concern (sickness, missing tools or wood,"
                  " a trade, or gossip you heard), bring it up directly in say."
                  " Only credit or thank someone for gifts or help shown in your notes, never for mere offers;"
                  " if an intention was already settled in your notes, end it as done."
                  " Check Here with you before speaking: anyone listed there is right here now, so never say you haven't seen them."
                  " Share gossip naturally in plain words without robotic forwarding.")


def kin_line(weights: dict) -> int:
    """The hunger from which a family member in need is a want (mind-wants' kin): KIN_LINE less half the kin_care
    weight, never under the meal line."""
    return max(KIN_MEAL, KIN_LINE - weights["kin_care"] // 2)


AIM_END = re.compile(r"(?i)(done|drop(?:ped)?)(?:(?:\s*[:,;.!]+|\s+[-–—]+)\s*(.*)|\s*)$")  # an aim that is "done" or
# "drop" alone, or followed by a colon (or a stop, or a spaced dash) and the why, ends the one held; "drop by her
# house", "drop off some bread", "done with the chores, then ..." are intentions (Review of #248, F1)
AIM_CHARS = DO_CHARS
DAWN_ABOUT = 3  # core-outcome: the people a dawn's "# How I feel" speaks of, by their latest cause


def mood_step(a: dict, sign: int) -> int:
    """How far one occasion moves a villager's mood: its emotionality sets the size, both ways."""
    e = a["traits"]["emotionality"]
    return sign * (100 + e // 10) if sign > 0 else sign * (150 + e // 5)


def trust_step(a: dict, sign: int) -> int:
    """How far a kept, made-good or broken word moves its trust: agreeableness gives more and takes less."""
    g = a["traits"]["agreeableness"]
    return sign * (100 + g // 10) if sign > 0 else sign * (200 + (1000 - g) // 5)


def mood_words(m: int) -> str:
    return ("You feel low." if m <= -300 else "You feel a little low." if m < -100 else "You feel steady." if m <= 100
            else "You feel good." if m < 300 else "You feel very good.")


def trust_words(t: int | None) -> str:
    return ("You have no reason yet to trust them or not." if t is None else "You don't trust them." if t <= -300
            else "You are not sure you can count on them." if t < 0 else "You trust them a little." if t < 300
            else "You trust them.")


def known_words(n: int, kin: bool = False) -> str:
    """Familiarity words, grounding household kinship so family never reads as a stranger."""
    if kin:
        return ("They are your family and you share a home." if not n
                else "They are your family and you share a home; you have talked on one day." if n == 1
                else f"They are your family and you share a home; you have talked on {n} days.")
    return ("You have hardly talked with them." if not n else "You have talked with them on one day." if n == 1
            else f"You have talked with them on {n} days.")


def warmth_words(aff: int) -> str:
    """main's affinity, in sim_choose._feel's words."""
    from .sim_choose import _feel
    w = _feel(aff)
    return w[0].upper() + w[1:] + "."


def when_words(tick: int, now: int, relative: bool = False) -> str:
    d, nd = tick // TICKS_PER_DAY, now // TICKS_PER_DAY
    m = (tick % TICKS_PER_DAY) * 10
    return (f"today at {m // 60:02d}:{m % 60:02d}" if d == nd else "yesterday" if d == nd - 1
            else f"{nd - d} days ago" if relative else f"on {claim_rules.day_name(tick, TICKS_PER_DAY)}")


def clock_words(tick: int) -> str:
    """The hour of a tick, as the clock names it: "09:40"."""
    m = (tick % TICKS_PER_DAY) * 10
    return f"{m // 60:02d}:{m % 60:02d}"


# Engine 156 (F3a, F4; plan 05 §5.1 and its wording rules W1-W9): what changed hands between two villagers, read from
# the ledger's own transfers (handed_between) and said as facts beside what they correct: an aim's "since then"
# (Living._since_aim: on the aims block, the aim's trigger and an arrival it set out for) and the pair's "between you"
# sentence before the ledger's own line in an answer and a turn (Living._between_said; the ledger's line itself is
# never reworded, W7). At most HANDED_SHOWN transfers are named, the latest, then "and N more" (W9). Seams: False for
# 155 (AIM_SINCE, BETWEEN_SAID).
AIM_SINCE = True
BETWEEN_SAID = True
HANDED_SHOWN = 2
# Engine 156 (plan 05 §5.4 point 2, the audit of `_life_head` it asks for): a living turn's head has no room to fit
# (it names the first HERE_SHOWN people here whatever else "# Now" says, and life_prompt never clips "# Now"), so 156's
# lines leave it as it was; past HERE_SHOWN it now says how many it leaves out, as `Sim._situation`'s "Here:" does, so
# nobody present is dropped unsaid (155 named twelve and stopped). Seam: False for 155 (HERE_SAID).
HERE_SHOWN = 12
HERE_SAID = True
HANDED_FOOD_ASKS = {"ask_food": "gave", "ask_kin": "kin gave food"}  # a food ask's yes: one food to the asker
HANDED_BUYS = ("trade", "buy_good", "haggle", "barter", "kin_good")  # a buy from a maker or a supplier


def _side_counts(side) -> dict:
    """A deal side's counts of one or more, and its things (their ids) under "things"."""
    if not isinstance(side, dict):
        return {}
    out = {k: v for k, v in side.items() if k != "things" and type(v) is int and v > 0}
    if side.get("things"):
        out["things"] = list(side["things"])
    return out


def handed(events, e) -> tuple | None:
    """Engine 156 (F3a, F4): the transfer event `e` made between two villagers, as (from, to, what `from` handed `to`,
    what `to` handed back, how), or None. The ledger's own: a `deal` that moved (an offer, a dialogue deal, a gift, a
    talk's food and its coin); a `kept` or `mended` that handed goods itself; the ok receipt of a give (give_food,
    give_coin, paid or gave), of a food ask's yes (ask_food, ask_kin, buy_from), of a buy from a maker or a supplier
    (HANDED_BUYS) or of a theft; a lend's `plea`; and a household's `purse`. A `settle` or `offer` receipt moves
    nothing of its own: the words and deal it cites do."""
    d = e.data
    if e.kind == "deal":
        if not d.get("ok") or type(d.get("from")) is not int or type(d.get("to")) is not int:
            return None
        if "gives" in d:
            g, w = _side_counts(d.get("gives")), _side_counts(d.get("gets"))
        else:  # a talk's deal (Talk._settle_talk): food from `from`, and its coin back on a sale
            g = {"food": d["food"]} if type(d.get("food")) is int and d["food"] > 0 else {}
            w = {"coin": d["coin"]} if type(d.get("coin")) is int and d["coin"] > 0 else {}
        return (d["from"], d["to"], g, w, "deal") if g or w else None
    if e.kind in ("kept", "mended"):
        moved = {k: v for k, v in (d.get("gives") or {}).items() if type(v) is int}
        for r in d.get("payments", ()):  # what gives paid toward it moved in those gives
            x = events[r].data if type(r) is int and 0 <= r < len(events) else {}
            g = GIVE_GOOD.get(x.get("action"))
            if g is not None and type(x.get("pays")) is int:
                moved[g] = moved.get(g, 0) - x["pays"]
        moved = {k: v for k, v in moved.items() if v > 0}
        to = d.get("to")
        if to is None and type(d.get("breach")) is int and 0 <= d["breach"] < len(events):
            to = events[d["breach"]].data.get("to")
        return (e.actor, to, moved, {}, e.kind) if moved and type(to) is int else None
    if e.kind == "plea":
        return (d["to"], e.actor, {"food": T1_FOOD}, {}, "lent") \
            if d.get("yes") and d.get("rule") == "lend" and type(d.get("to")) is int else None
    if e.kind == "purse":
        return (d["from"], e.actor, {"coin": d["coin"]}, {}, "gift") \
            if type(d.get("from")) is int and type(d.get("coin")) is int and d["coin"] > 0 else None
    if e.kind != "receipt" or not d.get("ok"):
        return None
    act, why, to = d.get("action"), d.get("why"), d.get("to")
    if act == "steal":
        return (d["victim"], e.actor, {"food": 1}, {}, "stole") if type(d.get("victim")) is int else None
    if type(to) is not int:
        return None
    if act in GIVE_GOOD and why in ("gave", "paid"):
        g = GIVE_GOOD[act]
        return (e.actor, to, {g: d[g]}, {}, "gift") if type(d.get(g)) is int and d[g] > 0 else None
    if HANDED_FOOD_ASKS.get(act) == why:
        return to, e.actor, {"food": 1}, {}, "gift"
    if act == "buy_from" and why == "sold":  # its coin is the price in force, not on the receipt
        return to, e.actor, {"food": 1}, {}, "sold"
    if act in HANDED_BUYS and why in ("supplied", "bought good", "bought"):
        goods = _side_counts(d.get("goods"))
        back = {"coin": d["coin"]} if type(d.get("coin")) is int and d["coin"] > 0 else \
            {"food": d["food"]} if act == "barter" and type(d.get("food")) is int and d["food"] > 0 else {}
        if not goods:  # trade-1's supply buy: coin for an input the ledger doesn't count
            return (e.actor, to, back, {}, "supply") if back else None
        return to, e.actor, goods, back, "deal"
    return None


def handed_between(events, me: int, other: int, after: int = -1, since: int = 0) -> list:
    """Engine 156 (F3a, F4): what changed hands between `me` and `other` in the events after id `after` and at tick
    `since` or later, oldest first: (event id, tick, what `me` handed, what `other` handed, how, whether `me` is the
    transfer's `from`). A theft `me` suffered unseen is left out: it is no part of what `me` knows. It reads every
    event back to `after` or `since`; a world asks its HandedIndex instead (Living._handed_between), whose answers
    are this scan's."""
    out = []
    for i in range(len(events) - 1, after, -1):
        e = events[i]
        if e.tick < since:
            break
        x = _handed_to(events, e, me, other)
        if x is not None:
            out.append(x)
    return out[::-1]


def _handed_to(events, e, me: int, other: int) -> tuple | None:
    """One event's part of handed_between: the transfer `e` made between `me` and `other`, as said to `me`, or None."""
    x = handed(events, e)
    if x is None or x[0] == x[1] or {x[0], x[1]} != {me, other}:
        return None
    frm, _, gives, back, how = x
    if how == "stole" and frm == me and not e.data.get("noticed"):
        return None
    return e.id, e.tick, gives if frm == me else back, back if frm == me else gives, how, frm == me


class HandedIndex:
    """handed_between's answers from an index of the log's transfers by pair (the E156 R0 gate's A7: F3a's and F4's
    scans back to an aim or to yesterday called `handed` on about 6,000 events each and doubled the engine's time a
    day at 100 villagers). The Sim keeps it beside its log (Living._handed_between), as Contracts._unmended's index
    is kept; it is not world state, so no snapshot, hash or event holds it and a world restored, replayed or resumed
    builds its own from its log. It is built forward from the last event read: each event is read once by `handed`,
    and a transfer is filed under its two ids. It starts again from the first event when the list it read is
    replaced, is shorter, or no longer holds the last event it read at that place (a test that cuts the log and
    appends to it again). An answer takes the scan's window (after `after`, and from the first event of tick `since`)
    and reads each transfer of the pair in it live, as the scan does, with every `kept` and `mended` that reads other
    events (the gives that paid toward it, or the party of the breach it mends), so it is the scan's answer element
    for element. A log whose ticks ever fall, and an argument the scan reads its own way (`after` below -1, an id or
    tick that isn't an int), are answered by the scan itself. The log is append-only: of an event edited in place
    inside a list already read, the index sees the edit only when the event was a transfer of the pair asked about."""

    def __init__(self):
        self._start(None)

    def _start(self, events):
        self.events = events  # the list read
        self.last = None  # the last event read: events[len(ticks) - 1] while the list is the one read
        self.ticks = []  # the tick of each event read, by its place in the list
        self.rising = True  # whether those ticks never fall, so that `since` is a bisect
        self.pairs = {}  # (lower id, higher id) -> the places of the transfers between the two, oldest first
        self.loose = []  # places read on every answer: a kept or mended that reads other events, or ends not both ints

    def _read(self, events):
        n = len(self.ticks)
        if events is not self.events or len(events) < n or (n and events[n - 1] is not self.last):
            self._start(events)
            n = 0
        for i in range(n, len(events)):
            e = events[i]
            if self.rising and (type(e.tick) is not int or (self.ticks and e.tick < self.ticks[-1])):
                self.rising = False
            self.ticks.append(e.tick)
            if e.kind in ("kept", "mended") and (e.data.get("payments") or e.data.get("to") is None):
                self.loose.append(i)
                continue
            x = handed(events, e)
            if x is None:
                continue
            if type(x[0]) is not int or type(x[1]) is not int:
                self.loose.append(i)
            elif x[0] != x[1]:
                self.pairs.setdefault((min(x[0], x[1]), max(x[0], x[1])), []).append(i)
        if len(events) > n:
            self.last = events[-1]

    def between(self, events, me: int, other: int, after: int = -1, since: int = 0) -> list:
        """handed_between(events, me, other, after, since), from the index."""
        self._read(events)
        if not (self.rising and type(me) is int and type(other) is int and type(after) is int and after >= -1
                and type(since) is int):
            return handed_between(events, me, other, after, since)
        lo = max(after + 1, bisect_left(self.ticks, since))
        mine = self.pairs.get((min(me, other), max(me, other)), [])
        out = []
        for i in sorted(mine[bisect_left(mine, lo):] + self.loose[bisect_left(self.loose, lo):], reverse=True):
            x = _handed_to(events, events[i], me, other)
            if x is not None:
                out.append(x)
        return out[::-1]


def _handed_side(side: dict, kind_of) -> str:
    words = {k: v for k, v in side.items() if k != "things"}
    if side.get("things"):
        words["things"] = [kind_of(i) for i in side["things"]]
    return offer_side(words)


def handed_words(x: tuple, kind_of=lambda i: "thing") -> str:
    """Engine 156 (F3a, F4): one transfer of handed_between's, as said to its `me`: "they gave you 1 food", "you sold
    them 1 hoe for 5 coin", "they handed you 2 wood as promised". `kind_of`: a thing's kind, by its id."""
    _, _, mine, theirs, how, first = x
    m = _handed_side(mine, kind_of) if mine else ""
    t = _handed_side(theirs, kind_of) if theirs else ""
    if how in ("kept", "mended"):
        tail = " as promised" if how == "kept" else " you owed them" if first else " they owed you"
        return f"you handed them {m}{tail}" if first else f"they handed you {t}{tail}"
    if how == "lent":
        return f"you lent them {m}" if first else f"they lent you {t}"
    if how == "stole":
        return f"they took {m} from you" if first else f"you took {t} from them"
    if how == "sold":
        return f"you sold them {m}" if first else f"they sold you {t}"
    if how == "supply":
        return f"you paid them {m} for supplies" if first else f"they paid you {t} for supplies"
    if m and t:
        if set(theirs) == {"coin"}:
            return f"you sold them {m} for {t}"
        if set(mine) == {"coin"}:
            return f"you bought {t} from them for {m}"
        return f"you traded them {m} for {t}"
    return f"you gave them {m}" if m else f"they gave you {t}"


def new_life(cfg: dict | None = None) -> dict:
    """A villager's private state as a world begins. `raised` (living-2: the tick each tension last woke it, by
    tension and person) only in a world whose stake has living-2's rows; `aims` (mind-wants: the intentions it holds,
    one a person) only in one with mind-wants' row."""
    return {"triggers": [], "heard": None, "arrived": None, "seeking": None, "day": -1, "turns": 0, "replies": 0,
            "next_turn": 0, "spoke_at": -TICKS_PER_DAY, **({"raised": {}} if cfg is not None and "press" in cfg else {}),
            **(dict(FEEL_STATE, trust={}, known={}, met={}, causes={}) if cfg is not None and cfg.get("feel") else {}),
            **({"step_wait": -TICKS_PER_DAY} if cfg and cfg.get("plan_steps") else {}),
            **({"reconnectable": {}, "reconnect_day": -1} if cfg and cfg.get("proactive") else {}),
            **({"aims": []} if cfg is not None and "keep" in cfg else {})}


def living_check(cfg) -> str | None:
    """Why a `living` stake can't be a world's, or None."""
    full = set(LIVING_DEFAULTS) | set(LIVING_MORE) | set(LIVING_FEEL)
    experiments = {"persistence", "plan_steps", "proactive"}
    rides = set(LIVING_AIM_TRADE)  # Engine 157 (F3b): with aim_on only (checked below)
    if not isinstance(cfg, dict) or set(cfg) - experiments - rides not in (set(LIVING_DEFAULTS), set(LIVING_DEFAULTS) | set(LIVING_MORE),
                                                     full, full | set(LIVING_WANTS),
                                                     full | set(LIVING_WANTS) | set(LIVING_AIM_ON),
                                                     full | set(LIVING_WANTS) | set(LIVING_AIM_ON) | set(LIVING_AIM_COMES)):
        return (f"living: the stake's keys are {sorted(LIVING_DEFAULTS)}, with or without {sorted(LIVING_MORE)}, "
                f"and with those, {sorted(LIVING_FEEL)} or not, and with all of those, {sorted(LIVING_WANTS)} or not, "
                f"and with all of those, {sorted(LIVING_AIM_ON)} or not, and with all of those, "
                f"{sorted(LIVING_AIM_COMES)} or not")
    for key in sorted(experiments.intersection(cfg)):
        if cfg["triggers"] != WANTS or cfg[key] != 1:
            return f"living: {key} requires wants and a value of 1"
    for key in sorted(rides.intersection(cfg)):
        if cfg.get("aim_on") != 1 or cfg[key] != 1:
            return f"living: {key} requires aim_on and a value of 1"
    who = cfg["who"]
    if who != "all" and not (isinstance(who, list) and all(_is_int(i) and i >= 0 for i in who)
                             and who == sorted(set(who))):
        return 'living: who is "all" or a sorted list of villager ids'
    if cfg["triggers"] not in TRIGGERS or (cfg["triggers"] == "both" and "press" not in cfg) \
            or (cfg["triggers"] == WANTS) != ("keep" in cfg):
        return (f"living: triggers is one of {TRIGGERS}, both only with {sorted(LIVING_MORE)}, wants with "
                f"{sorted(LIVING_WANTS)} and only then")
    if not all(_is_int(cfg[k]) and cfg[k] >= 0 for k in cfg if k not in ("who", "triggers")) \
            or cfg["beat"] < 1 or cfg["waits"] < 1 or cfg.get("settle", 0) > 1 or cfg.get("press", 1) < 1 \
            or cfg.get("feel", 0) > 1 or cfg.get("keep", 1) < 1 or ("keep" in cfg and cfg["feel"] != 1) \
            or cfg.get("aim_on", 1) != 1 or cfg.get("aim_comes", 1) != 1:
        return ("living: every count is a whole number, beat, waits, press and keep at least 1, settle and feel 0 or 1, "
                "feel 1 with keep, aim_on 1, aim_comes 1")
    return None


def living_stake(pop: dict, seed: int, who=0, triggers: str = "self", feel: bool = True, aim_on: bool = False,
                 persistence: bool = False, plan_steps: bool = False, proactive: bool = False,
                 aim_trade: bool = False) -> dict:
    """The stake a new world records: the defaults, with `who` a number of villagers (that many working adults, one a
    household, those with the lowest scores on the world's own keyed stream `living:who`; 0 is everyone) or a list
    of ids. `feel` (living-3): with the row that keeps and shows what villagers feel; without it, a living-2 world.
    triggers "wants" (mind-wants) brings its own row, and feel with it; `aim_on` its own row too, only with wants, and
    aim_comes' with it (the same key); `aim_trade` (Engine 157, F3b) its row too, only with aim_on. With wants,
    persistence lets answers update the speaker's entry and shows the lifetime record with that person."""
    wants = triggers == WANTS
    cfg = {**LIVING_DEFAULTS, **LIVING_MORE, **(LIVING_FEEL if feel or wants else {}), **(LIVING_WANTS if wants else {}),
           **({**LIVING_AIM_ON, **LIVING_AIM_COMES} if wants and aim_on else {}),
           **(LIVING_AIM_TRADE if wants and aim_on and aim_trade else {}), "triggers": triggers}
    if wants and persistence:  # answers write intentions and both calls show the pair's history
        cfg["persistence"] = 1
    if wants and plan_steps:
        cfg["plan_steps"] = 1
    if wants and proactive:
        cfg["proactive"] = 1
    if isinstance(who, list):
        cfg["who"] = sorted(set(who))
    elif who:
        rng, picked, fams = Rng(seed), [], set()
        for a in sorted((a for a in pop["agents"] if a["role"] in WORKPLACE),
                        key=lambda a: (rng.raw("living:who", a["id"]), a["id"])):
            if a["family"] not in fams and len(picked) < who:
                picked.append(a["id"])
                fams.add(a["family"])
        cfg["who"] = sorted(picked)
    return cfg


# ---------------------------------------------------------------------- prompts
def come_said(side: str, name: str) -> str:
    """aim_comes: how a turn offers a promise to come between it and NAME."""
    return f"my promise to come to {name}" if side == COME_MINE else f"{name}'s promise to come to me"


def trade_said(side: str, name: str) -> str:
    """aim_trade (Engine 157, F3b): how a turn offers a trade with NAME: "selling NAME hoes", "buying wood from NAME"."""
    how, _, good = side.partition(":")
    return f"selling {name} {goods_bare(good)}" if how == SELL else f"buying {goods_bare(good)} from {name}"


def trade_side(side) -> tuple | None:
    """aim_trade: a side's (how, good) where it names a trade ("sell:hoe" is ("sell", "hoe")), or None."""
    how, _, good = side.partition(":") if isinstance(side, str) else ("", "", "")
    return (how, good) if how in (SELL, BUY) and good else None


TRADE_TAIL = " Once that good has changed hands between you that way, an aim about a trade ends."


def aim_on_line(on) -> str:
    """aim_on's line in "How you act", as the sides offered are (`on`, as said): of goods (aim_on's own line, as it
    was), promises to come (aim_comes), or both; and Engine 157's trades (aim_trade, F3b), with a tail of their own."""
    comes = any(x.startswith("my promise to come to ") or x.endswith("'s promise to come to me") for x in on)  # lint: allow prose -- A4 owns aim-side templates
    goods = any(x.startswith("what I owe ") or x.endswith(" owes me") for x in on)  # lint: allow prose -- A4 owns aim-side templates
    trade = TRADE_TAIL if any(x.startswith(("selling ", "buying ")) for x in on) else ""  # trade_said's templates
    if trade and not comes and not goods:
        return "- aim_on: if that aim is about a trade with them listed here, which one it is about; else none." + trade
    if not comes:
        return ("- aim_on: if that aim is about what is owed between you and them, which side it is about; else none. "
                "Once nothing is owed on that side, the aim ends." + trade)
    if not goods:
        return ("- aim_on: if that aim is about a promise to come between you and them, which one it is about; else "
                "none. Once that promise is over, kept or broken, the aim ends." + trade)
    return ("- aim_on: if that aim is about what is owed between you and them, or about a promise to come between you, "
            "which one it is about; else none. Once nothing is owed on that side, or that promise is over, kept or "
            "broken, the aim ends." + trade)


def how(kind: str, wait: bool, aims: bool = False, keep: bool = False, on=(), count=None) -> str:
    """A life call's "How you act": the reply's shape. `wait`: the villager sets its own moments (triggers self);
    `aims` (mind-wants): it holds intentions instead; `keep` (Phase 4 step 1): the turn is about a promise of its own,
    and it says whether it keeps it; `on` (aim_on): the sides of the ledger an intention may name, as said."""
    lines = ["# How you act",
             "You are one person living in a village. This is your own life: what you want, and what you do about it, "
             "is up to you."]
    if kind == "turn":
        shape = ['"thought":"..."', '"say_to":"NAME or nobody"', '"say":"..."', '"action":"..."',
                 '"target":"NAME or nobody"'] \
            + (['"wait_for":"see|noon|dusk|hungry|free|nothing"', '"wait_who":"NAME or nobody"', '"wait_do":"..."']
               if wait else []) + (['"aim_who":"NAME or nobody"', '"aim":"..."'] if aims else []) \
            + (['"aim_on":"' + "|".join([*on, NONE_SIDE]) + '"'] if aims and on else []) \
            + (['"keep":"yes|no"'] if keep else [])
        if count:
            shape.insert(5, '"count":1')
        lines += ["Reply with JSON only: {" + ",".join(shape) + "}",
                  "- say_to and say: to speak, name one person who is here and awake, and put your words in say. They "
                  'hear exactly those words and may answer. To say nothing, use nobody and "".',
                  "- action: the one thing you do now, from the list under Now. target names a person, or nobody. "
                  "The world tells you what came of it.",
                  "- Words move nothing: food and coin change hands only through an action. Speak only of things that "
                  "happened; how you feel about them is yours to say."]
        if TURN_HOOK_NOTE:
            lines.append(TURN_HOOK_NOTE)
        if wait:
            lines.append("- wait_for: a moment you want a turn at, to act on this: see (when wait_who is where you "
                         "are), noon, dusk, hungry, free (when your work is done), or nothing. wait_do: what you mean "
                         "to do then.")
        if aims:
            lines.append('- aim_who and aim: someone you now mean to do something about, and what, in a few words. '
                         'It stays with you until you write "done" or "drop: why" as your aim for them. To change '
                         'nothing, use nobody and "".')
            if on:
                lines.append(aim_on_line(on))
        if keep:
            lines.append("- keep: yes if you will keep the promise this turn is about, no if you will not.")
    else:
        lines += ['Reply with JSON only: {"waits":[{"for":"see|noon|dusk|hungry|free","who":"NAME or nobody","do":"..."}]}',
                  "- waits: up to 3 moments today when you want to stop what you are doing and decide for yourself "
                  "what to do. [] if there is none."]
    lines.append("You only know what is written below. What people tell you may be true or not.")
    return "\n".join(lines)


def life_prompt(agent: dict, state: dict, kind: str, wait: bool, situation: str, block: str, told=(),
                promises=None, feel: str = "", lately: str = "", aims: bool = False, keep: bool = False,
                on=(), recall: str = "", count=None) -> tuple[str, dict]:
    """A life call's prompt: the engine's sections with people by name, the moments it waits for (or, mind-wants, the
    intentions it holds), then "# Now". Remembered days (memory.name_days): each remembered line's day as the clock line
    names it, and "# Earlier" in time order, in a world whose `memory` stake has `days`."""
    files = render_files(agent, state, named=True)
    eps = sorted(agent["episodes"], key=lambda e: (-e["importance"], -e["tick"]))[:8]
    now = state["tick"] if days_named(state) else None
    sections = {
        "schema": how(kind, wait, aims, keep, on, count),
        "soul": files["soul.md"],
        "core": files["core.md"] if now is None else core_section(agent, state, now=now),
        "goals": files["goals.md"],
        "relationships": _fit_lines("# People I know", [x for x in files["relationships.md"].split("\n")[1:] if x], 150),
        "beliefs": files["beliefs.md"],
        "episodes": "# Earlier\n" + "\n".join(f"- {e['text']}" for e in eps),
        "recent": files["recent.md"],
        **({"promises": "\n".join(["# My promises"] + [f"- {x}" for x in promises])} if promises else {}),
        **({"told": _fit_lines("# What I've been told", list(told), 200)} if told else {}),
        **({"lately": lately} if lately else {}),
        **({"feel": feel} if feel else {}),
        **({"life": block} if block else {}),
        **({"recall": recall} if recall else {}),
        "situation": f"# Now ({kind})\n{situation}",
    }
    if now is not None:
        sections = {name: name_days(name, text, now) for name, text in sections.items()}
    prompt = "\n\n".join(sections.values())
    return prompt, {name: tokens(text) for name, text in sections.items()}


def shown(e: dict, log=None) -> dict:
    """A villager's own line as an inhabitant's client gets it: in the shape of a line said aloud (`voiced`: to, says,
    and turn "heard" for an answer), which a client already draws. The log keeps `spoke`. Engine 158 (P2): given the
    `log`, an answer is turn "heard" only where the line it answers (`re`) was its listener's (`to`): a reply turn
    may say its line to anyone here, and one said to the player about another's line answers the player nothing."""
    if e["kind"] != "spoke":
        return e
    d = e["data"]
    heard = d.get("depth") and (log is None or (type(d.get("re")) is int and 0 <= d["re"] < len(log)
                                                and log[d["re"]].actor == d["to"]))
    return {**e, "kind": "voiced", "data": {"to": d["to"], "says": d["text"], **({"turn": "heard"} if heard else {})}}


# ---------------------------------------------------------------------- the layer
class Living:
    def _life(self) -> dict | None:
        return self.state.get("stakes", {}).get("living")

    def _persistent(self) -> bool:
        return bool((self._life() or {}).get("persistence"))

    def _alive(self, a: dict) -> bool:
        """Whether `a` has turns of its own: named by the stake, and not a body a player holds."""
        cfg = self._life()
        return cfg is not None and (cfg["who"] == "all" or a["id"] in cfg["who"]) and not self._possessed(a)

    def _self_set(self, a: dict) -> bool:
        return self._life()["triggers"] in SELF_SET and self._alive(a)

    def _wanting(self, a: dict) -> bool:
        """mind-wants: whether `a`'s own turns come from what it holds (triggers "wants"), its needs and what was done
        to it with them; a body a player holds is not."""
        cfg = self._life()
        return cfg is not None and cfg["triggers"] == WANTS and self._alive(a)

    def _name_ids(self, ids) -> dict:
        return {self.state["agents"][i]["name"]: i for i in ids}

    # ------------------------------------------------------------------ one writer a body
    def _exchange(self, *bodies):
        """A line was just said to or by each of `bodies`: the dice and their own turns leave them be for `lock`."""
        if self._life() is not None:
            for a in bodies:
                a["life"]["spoke_at"] = self.state["tick"]

    def _in_exchange(self, a: dict, row: str = "lock") -> bool:
        """Whether a line was said to or by `a` within the stake's `row` ticks (lock: the dice; once: its own turn)."""
        cfg = self._life()
        return cfg is not None and self.state["tick"] - a["life"]["spoke_at"] <= cfg[row]

    # ------------------------------------------------------------------ private state, and its log
    def _trigger(self, a: dict, when: str, who, do, eid: int) -> dict | None:
        if when == "see" and (who is None or who == a["id"]):
            return None
        tr = {"when": when, "who": who if when == "see" else None,
              "do": " ".join(do.split())[:DO_CHARS] if isinstance(do, str) else "", "tick": self.state["tick"],
              "event": eid}
        lf = a["life"]
        lf["triggers"] = [t for t in lf["triggers"] if (t["when"], t["who"]) != (tr["when"], tr["who"])]
        lf["triggers"] = (lf["triggers"] + [tr])[-self._life()["waits"]:]
        return tr

    def _fired(self, a: dict, tr: dict) -> bool:
        tick, agents = self.state["tick"], self.state["agents"]
        t, set_t = tick % TICKS_PER_DAY, tr["tick"]
        if tr["when"] == "see":
            o = agents[tr["who"]]
            return not o["asleep"] and self._near(a, o)
        if tr["when"] in WAIT_AT:
            at = WAIT_AT[tr["when"]]
            return t >= at and (tick // TICKS_PER_DAY > set_t // TICKS_PER_DAY or set_t % TICKS_PER_DAY < at)
        if tr["when"] == "hungry":
            return a["needs"]["hunger"] >= 600
        return tick - set_t >= 6 and a["activity"] != "work" and a["override"] is None and a["intent"] is None

    def _life_wake(self, a: dict):
        """A new day: moments waited for two days lapse; and (mind-wants) an intention held `keep` days."""
        cfg = self._life()
        if cfg is None:
            return
        lf, tick = a["life"], self.state["tick"]
        lapsed = [t["event"] for t in lf["triggers"] if tick - t["tick"] > 2 * TICKS_PER_DAY]
        if lapsed:
            lf["triggers"] = [t for t in lf["triggers"] if tick - t["tick"] <= 2 * TICKS_PER_DAY]
            self._emit("life", "rule", a["id"], {"lapsed": lapsed}, lapsed)
        for aim in [x for x in lf.get("aims", ()) if tick - x["since"] > cfg["keep"] * TICKS_PER_DAY]:
            self._aim_end(a, aim, "lapsed", [aim["event"]])

    # ------------------------------------------------------------------ mind-wants: the intentions it holds
    def _aim_end(self, a: dict, aim: dict, why: str, parents, words: str = ""):
        """An intention ends, as a `life` event citing why: the turn that wrote it done, dropped or changed, or set
        one too many (crowded), or the intention itself (lapsed)."""
        a["life"]["aims"].remove(aim)
        self._emit("life", "rule", a["id"], {"aim_end": {"who": aim["who"], "why": why, "set": aim["event"],
                                                         **({"words": words} if words else {}),
                                                         **({"on": aim["on"]} if why == "settled" else {})}}, parents)

    def _keep_reply(self, a: dict, eid: int, promise: list, keep) -> None:
        """Phase 4 step 1: a turn about a promise of its own lands: "yes" or "no" decides whether it keeps it (a
        `resolved` of cause "chose", citing the turn), while the clause is still open and asked. Any other reply leaves
        it asked, and its rule decides at the hour (Contracts._keep_decide)."""
        rec = self._contract(promise[0])
        c = rec["clauses"][promise[1]] if rec is not None else None
        if keep not in ("yes", "no") or c is None or c["state"] != "open" or "ask" not in c or "will" in c:
            return
        self._resolved(a, rec, promise[1], int(keep == "yes"), "chose", [c["ask"], eid], {})

    def _aim_reply(self, a: dict, eid: int, who, text, on=None, sides=None):
        """A turn's aim_who and aim: an intention about that person in its own words, set (or changed: the one held
        for them ends "changed"), or the one held ended "done" or "dropped" (the words after `drop` its why). aim_on:
        `on`, the side of the ledger it names from those the turn offered (`sides`), kept with it where it is a side
        between it and that person that the ledger still holds as the reply lands (_side_open); a side named anew for
        the same words changes it."""
        if who is None or who == a["id"] or not isinstance(text, str) or not text.split():
            return
        words, lf = " ".join(text.split()), a["life"]
        held = next((x for x in lf["aims"] if x["who"] == who), None)
        end = AIM_END.match(words)
        if end:
            if held is not None:
                self._aim_end(a, held, "done" if end.group(1).lower() == "done" else "dropped", [eid],
                              (end.group(2) or "")[:AIM_CHARS])
            return
        do = words[:AIM_CHARS]
        if self._persistent():
            do = do.rstrip()  # a cut at a word boundary must still be normalized
        pick = (sides or {}).get(on) if isinstance(on, str) else None
        side = pick[1] if pick is not None and pick[0] == who and self._side_open(a["id"], who, pick[1]) else None
        if held is not None:
            if held["do"] == do and held.get("on") == side:
                return
            self._aim_end(a, held, "changed", [eid])
        aim = {"who": who, "do": do, "since": self.state["tick"], **({"on": side} if side is not None else {})}
        aim["event"] = self._emit("life", "rule", a["id"], {"aim": dict(aim)}, [eid])
        lf["aims"].append(aim)
        if len(lf["aims"]) > self._life()["waits"]:
            self._aim_end(a, lf["aims"][0], "crowded", [eid])

    # ------------------------------------------------------------------ aim_on: an intention's side of the ledger
    def _aim_on(self) -> bool:
        cfg = self._life()
        return cfg is not None and cfg.get("aim_on") == 1

    def _aim_comes(self) -> bool:
        """aim_comes: whether an intention may name a promise to come (the row rides aim_on's key)."""
        cfg = self._life()
        return self._aim_on() and cfg.get("aim_comes") == 1

    def _aim_trade(self) -> bool:
        """aim_trade (Engine 157, F3b): whether an intention may name a trade (the row rides aim_on's key)."""
        cfg = self._life()
        return self._aim_on() and cfg.get("aim_trade") == 1

    def _trade_open(self, me: int, other: int, side: str) -> list:
        """aim_trade: [`other`] where the trade `side` can be had between `me` and `other` as things stand: to sell
        ("sell:GOOD"), `me` holds some of the good and `other`'s trade uses it; to buy ("buy:GOOD"), `other`'s trade
        makes it and `me`'s uses it. [] otherwise, and in a world without the row or the good."""
        how, good = trade_side(side) or ("", "")
        items = (self._goods() or {}).get("items", {})
        if not self._aim_trade() or good not in items:
            return []
        a, o = self.state["agents"][me], self.state["agents"][other]
        seller, buyer = (a, o) if how == SELL else (o, a)
        if buyer["role"] not in items[good]["users"]:
            return []
        ok = seller["inv"].get(good, 0) >= 1 if how == SELL else good in self._goods_made(seller["role"])
        return [other] if ok else []

    def _side_open(self, me: int, other: int, side: str) -> list:
        """aim_on: what the ledger holds on one side between `me` and `other`, as event ids: on MINE what `me` owes
        `other`, on THEIRS what `other` owes `me`; each the contract of an open clause of goods, and each word of goods
        broken and not made good. [] when the side is clear (or in a world without promises). A trade (Engine 157,
        aim_trade) is open while it can be had (_trade_open), promises or none."""
        if trade_side(side) is not None:
            return self._trade_open(me, other, side)
        if self._contract_params() is None:
            return []
        if side in COME_SIDES:  # aim_comes: each contract with an open promise to come that way
            by, to = (me, other) if side == COME_MINE else (other, me)
            return sorted({r["id"] for r, i in self._owed(by, to) if r["clauses"][i]["kind"] == "come"})
        by, to = (me, other) if side == MINE else (other, me)
        return sorted({r["id"] for r, i in self._owed(by, to) if r["clauses"][i]["kind"] not in ("come", "work")}) \
            + [b for b in self._unmended(by, to) if self.events[b].data.get("owed")]

    def _aim_sides(self, a: dict, people: dict) -> dict:
        """aim_on: the sides a turn offers, as said, each [the person's id, the side]: what it owes, and is owed by,
        each person it may name (`people`, name -> id) with whom the ledger holds that side."""
        out, comes = {}, self._aim_comes()
        for name, i in sorted(people.items(), key=lambda x: x[1]):
            if i != a["id"]:
                for side, said in ((MINE, f"what I owe {name}"), (THEIRS, f"what {name} owes me"),
                                   *(((s, come_said(s, name)) for s in COME_SIDES) if comes else ())):
                    if self._side_open(a["id"], i, side):
                        out[said] = [i, side]
        if self._aim_trade():  # Engine 157 (F3b): the trades it could make with someone here and awake, a few at most
            agents, n = self.state["agents"], 0
            for name, i in sorted(people.items(), key=lambda x: x[1]):
                o = agents[i]
                if i == a["id"] or o["asleep"] or not self._near(a, o):
                    continue
                for good in (self._goods() or {}).get("items", {}):
                    for how in (SELL, BUY):
                        side = f"{how}:{good}"
                        if n < TRADE_SIDES and self._trade_open(a["id"], i, side):
                            out[trade_said(side, name)] = [i, side]
                            n += 1
        return out

    def _side_cleared(self, me: int, other: int, side: str, since: int):
        """aim_on: the latest `kept` or `mended` on that side after event `since`: what cleared it (aim_comes, for a
        promise to come: the latest that ended one that way). None where there is none, which the ledger should never
        leave (invariants.wants_violations reports it)."""
        if side in COME_SIDES:  # aim_comes: what ended the last promise to come that way: its own `kept` or `breach`,
            # or, for a meeting's other half, the `breach` of the clause it hung on, with which it fell away (void, no
            # event of its own: Contracts._mine_after; where it was kept alone instead, that `kept` comes later)
            by, to = (me, other) if side == COME_MINE else (other, me)
            for e in reversed(self.events[since + 1:]):
                if e.kind not in ("kept", "breach"):
                    continue
                cl = self.events[e.data["contract"]].data["clauses"]
                if e.actor == by and e.data.get("to") == to and cl[e.data["clause"]]["kind"] == "come" \
                        or e.kind == "breach" and e.actor == to and e.data.get("to") == by \
                        and any(c.get("mine") and c["kind"] == "come" and (c["by"], c["to"]) == (by, to) for c in cl):
                    return e.id
            return None
        by, to = (me, other) if side == MINE else (other, me)
        for e in reversed(self.events[since + 1:]):
            if e.actor == by and (e.kind == "kept" and e.data.get("to") == to
                                  and self.events[e.data["contract"]].data["clauses"][e.data["clause"]].get("kind") != "work"
                                  or e.kind == "mended" and self.events[e.data["breach"]].data.get("to") == to):
                return e.id
            if e.kind == "breach" and type(e.data.get("pay_void")) is int:  # Engine 158 (F-B): broken work voided pay_after
                cl = self.events[e.data["contract"]].data["clauses"]
                pv = e.data["pay_void"]
                if 0 <= pv < len(cl) and (cl[pv]["by"], cl[pv]["to"]) == (by, to):
                    return e.id
        return None

    def _aims_scan(self):
        """aim_on, at the tick's end: each intention that names a side of the ledger now clear ends "settled", citing
        what cleared it, with a note in the holder's day (Steering 17:33Z: the end is never silent; the ledger aim
        ends, not the feeling, and its next turn may set another)."""
        if not self._aim_on():
            return
        agents = self.state["agents"]
        for a in agents:
            for aim in [x for x in (a.get("life") or {}).get("aims", ()) if "on" in x]:
                if trade_side(aim["on"]) is not None:  # Engine 157 (F3b): a trade ends on its good's moving only
                    self._trade_scan(a, aim)
                    continue
                if self._side_open(a["id"], aim["who"], aim["on"]):
                    continue
                cite = self._side_cleared(a["id"], aim["who"], aim["on"], aim["event"])
                self._aim_end(a, aim, "settled", [aim["event"] if cite is None else cite])
                n = agents[aim["who"]]["name"]
                self._note(a["id"], {MINE: f"I owe {n} nothing now", THEIRS: f"{n} owes me nothing now",
                                     COME_MINE: f"my promise to come to {n} is over",  # aim_comes
                                     COME_THEIRS: f"{n}'s promise to come to me is over"}[aim["on"]]
                           + f"; I no longer mean to: {aim['do']}")

    def _trade_scan(self, a: dict, aim: dict):
        """aim_trade (Engine 157, F3b): an intention naming a trade ends "settled" once that good has moved that way
        between the two since it was set: the first such transfer of handed_between's (a theft is none), in this
        tick or the last (the scan runs every tick's end, and a transfer may follow it in its tick), cited, with a
        note in the holder's day. A trade that can't be had any more ends only as any intention does. Read from the
        HandedIndex kept beside the log (_handed_between), whose answers are handed_between's."""
        how, good = trade_side(aim["on"])
        for eid, _, mine, theirs, kind, _ in self._handed_between(a["id"], aim["who"], after=aim["event"],
                                                                  since=self.state["tick"] - 1):  # PR #300's index
            moved = (mine if how == SELL else theirs).get(good, 0)
            if kind == "stole" or type(moved) is not int or moved < 1:
                continue
            self._aim_end(a, aim, "settled", [eid])
            n, words = self.state["agents"][aim["who"]]["name"], count_words(good, moved)
            said = ((f"I sold {n} {words}" if theirs else f"I gave {n} {words}") if how == SELL
                    else f"I bought {words} from {n}" if mine else f"{n} gave me {words}")
            self._note(a["id"], f"{said}; I no longer mean to: {aim['do']}")
            return

    def _aims_block(self, a: dict) -> str:
        """ "# What I mean to do": the intentions it holds, each with the one it is about and when it was set, and
        (Engine 156, F3a) what changed hands between them since."""
        agents, tick = self.state["agents"], self.state["tick"]
        return "\n".join(["# What I mean to do"] + [f"- {agents[x['who']]['name']}: {x['do']} (set {when_words(x['since'], tick)})"
                                                    + self._since_aim(a, x)
                                                    for x in a["life"]["aims"]]) if a["life"]["aims"] else ""

    def _handed_list(self, moved: list, clock, head: str) -> str:
        """Engine 156 (F3a, F4): transfers of handed_between's in words, the latest HANDED_SHOWN of them with their
        time (`clock` of the tick), after `head`; then "and N more". Empty for none."""
        if not moved:
            return ""
        shown = moved[-HANDED_SHOWN:]
        kind_of = lambda i: (self.thing(i) or {}).get("kind", "thing")  # noqa: E731
        words = "; ".join(f"{handed_words(x, kind_of)} ({clock(x[1])})" for x in shown)
        more = len(moved) - len(shown)
        return head + words + (f", and {more} more" if more else "")

    def _handed_between(self, me: int, other: int, after: int = -1, since: int = 0) -> list:
        """handed_between over this world's log, from the HandedIndex kept beside it (not world state)."""
        ix = self.__dict__.get("_handed_ix")
        if ix is None:
            ix = self.__dict__["_handed_ix"] = HandedIndex()
        return ix.between(self.events, me, other, after, since)

    def _since_aim(self, a: dict, aim: dict) -> str:
        """Engine 156 (F3a; plan 05 §2.1: Vonene re-offered Oror the hoe Oror had bought, as its aim and its trigger
        still said "you meant to: sell a hoe"): what changed hands between `a` and the one its aim is about after the
        `life` event that set it, as a clause for the aim's line: "; since then: you sold them 1 hoe for 5 coin
        (yesterday)". Empty where nothing did, or with AIM_SINCE off."""
        if not AIM_SINCE:
            return ""
        moved = self._handed_between(a["id"], aim["who"], after=aim["event"])
        return self._handed_list(moved, lambda t: when_words(t, self.state["tick"]), "; since then: ")

    def _since_detail(self, a: dict, who, detail: str) -> str:
        """Engine 156 (F3a): an arrival's or a moment's "you meant to" detail, where it is an aim `a` holds about `who`:
        what changed hands between them since it was set (_since_aim)."""
        aim = next((x for x in (a.get("life") or {}).get("aims", ()) if x["who"] == who and x["do"] == detail), None) \
            if who is not None and detail else None
        return self._since_aim(a, aim) if aim is not None else ""

    def _between_said(self, a: dict, o: dict) -> str:
        """Engine 156 (F4; plan 05 §2.2: Rodelu thanked Rode for covering a field nobody covered): what changed hands
        between `a` and `o` on the later of today and yesterday that saw anything, from the ledger, as one sentence
        said before the ledger's own line: "Today between you: they gave you 1 food (09:40); nothing else changed
        hands." Its negative is over the ledger's transfers alone (W3). Empty where nothing did, or with BETWEEN_SAID
        off."""
        if not BETWEEN_SAID:
            return ""
        day = self.state["tick"] // TICKS_PER_DAY
        moved = self._handed_between(a["id"], o["id"], since=max(0, day - 1) * TICKS_PER_DAY)
        if not moved:
            return ""
        last = moved[-1][1] // TICKS_PER_DAY
        moved = [x for x in moved if x[1] // TICKS_PER_DAY == last]
        head = "Today" if last == day else "Yesterday"
        return self._handed_list(moved, clock_words, f"{head} between you: ") + "; nothing else changed hands."

    # ------------------------------------------------------------------ living-3: what it feels, kept by the ledger
    def _feels(self, a: dict) -> bool:
        """Whether `a`'s trust, familiarity and mood are kept: a villager the stake names, in a world with `feel`
        (a body a player holds keeps its own too: it is the same villager when released)."""
        cfg = self._life()
        return cfg is not None and bool(cfg.get("feel")) and (cfg["who"] == "all" or a["id"] in cfg["who"])

    def _feel_move(self, a: dict, field: str, who, by: int, why: str, eid: int, detail: str = "",
                   extra: dict | None = None):
        """One write to what `a` feels, as a `life` event that cites the ledger event behind it. `extra`: more the
        event says of why (Engine 157's aid: the need it met, _aid)."""
        lf = a["life"]
        if field == "mood":
            new = max(-FEEL_MAX, min(FEEL_MAX, lf["mood"] + by))
            by, lf["mood"] = new - lf["mood"], new
        else:
            row = lf[field]
            old = row.get(str(who), 0)
            new = max(-FEEL_MAX, min(FEEL_MAX, old + by)) if field == "trust" else old + by
            by, row[str(who)] = new - old, new
        if who is not None and why in MOOD_BY:  # a cause it can name: the latest few about that person
            cs = lf["causes"].setdefault(str(who), [])
            if not cs or cs[-1][2] != eid:
                cs.append([self.state["tick"], why, eid, detail])
                del cs[:-(HISTORY_CAUSES if self._persistent() else CAUSES)]
        self._emit("life", "rule", a["id"], {"feel": field, "who": who, "by": by, "why": why, **(extra or {})},
                   [eid] if eid is not None else [])

    def _aid(self, b: dict, giver: int, rid: int):
        """Engine 157 K2 (--standing): a gift of food (give_food's, or an offer's) or of a remedy that met `b`'s need,
        its hunger at the stake's aid_need or more or `b` sick, moves `b`'s trust in the giver by one kept word's step
        (trust_step(+1)): a `life` event, why "aided", citing the gift's receipt `rid` and saying the need (its hunger,
        or "ill"). Once a giver a day (life["aided"]: the day each giver last moved it, today's kept), and only where `b`'s
        feelings are kept (_feels). Not one of TRUST_BY_WHY: the gift's own occasion moves only the mood."""
        st = self._standing_stake()
        if st is None or giver == b["id"] or not self._feels(b):
            return
        hunger, ill = b["needs"]["hunger"], str(b["id"]) in self.state.get("sick", {}).get("ill", {})
        if hunger < st["aid_need"] and not ill:
            return
        day, aided = self.state["tick"] // TICKS_PER_DAY, b["life"].get("aided", {})
        if aided.get(str(giver)) == day:
            return
        b["life"]["aided"] = {k: v for k, v in aided.items() if v == day} | {str(giver): day}
        self._feel_move(b, "trust", giver, trust_step(b, 1), "aided", rid,
                        extra={"need": hunger if hunger >= st["aid_need"] else "ill"})

    def _feel_occasion(self, a: dict, why: str, who, event, detail: str):
        """Sim._occasion's hook: what happened to `a` moves its mood, and a word kept, made good or broken to it, its
        trust in the one who gave it. Nothing else moves either; no reading of words does."""
        if not self._feels(a) or who is None or event is None or who == a["id"]:
            return
        kind = self.events[event].kind
        if why in TRUST_BY_WHY and kind in TRUST_BY:
            self._feel_move(a, "trust", who, trust_step(a, TRUST_BY[kind]), why, event, detail)
        if why in MOOD_BY:
            self._feel_move(a, "mood", who, mood_step(a, MOOD_BY[why]), why, event, detail)

    def _feel_night(self, a: dict):
        """A night's sleep halves the mood (toward 0); the wake's own rule, logged as a move with no ledger event."""
        if self._feels(a) and a["life"]["mood"]:
            m = a["life"]["mood"]
            self._feel_move(a, "mood", None, (abs(m) // 2) * (1 if m > 0 else -1) - m, "night", None)

    def _feel_scan(self):
        """At the tick's end: each pair that spoke this tick (a rule talk, a line said or answered, an own turn's
        line) counts a day of talking, once a pair-day, for each of the two whose feelings are kept."""
        if self._life() is None or not self._life().get("feel"):
            return
        st, agents, day = self.state, self.state["agents"], self.state["tick"] // TICKS_PER_DAY
        n0, st["living_seen"] = st.get("living_seen", 0), len(self.events)
        for e in self.events[n0:]:
            if e.kind not in FEEL_TALK:
                continue
            o = e.data.get("to", e.data.get("with"))
            if not isinstance(o, int) or o == e.actor:
                continue
            for x, y in ((e.actor, o), (o, e.actor)):
                a = agents[x]
                if not self._feels(a):
                    continue
                if "reconnectable" in a["life"] and (e.kind != "reply" or e.data.get("says") and not e.data.get("apart")):
                    a["life"]["reconnectable"][str(y)] = e.id  # latest direct line, even on the same day
                if a["life"]["met"].get(str(y)) != day:
                    a["life"]["met"][str(y)] = day
                    self._feel_move(a, "known", y, 1, e.kind, e.id)
        st["living_seen"] = len(self.events)

    def _feel_block(self, a: dict, who) -> str:
        """ "# How I feel": about `who` (warmth from affinity, trust, the days they talked, the latest causes with
        their time), then the mood. Empty where nothing is kept."""
        if not self._feels(a):
            return ""
        lf, lines = a["life"], ["# How I feel"]
        fam = self.state["families"][a["family"]]["members"]
        for w in (who if isinstance(who, list) else [who]):
            if w is None or w == a["id"]:
                continue
            o, k = self.state["agents"][w], str(w)
            rel = a["relationships"].get(k, {})
            lines.append(f"About {o['name']}: {warmth_words(rel.get('affinity', 0))} "
                         f"{trust_words(lf['trust'].get(k))} {known_words(lf['known'].get(k, 0), w in fam)}")
            if self._persistent():
                lines.extend(self._act_index().history(a["id"], w, o["name"]))
            from .sim import OCCASIONS
            cs = [f"{OCCASIONS[why].format(who=o['name'], detail=d)} ({when_words(t, self.state['tick'], self._persistent())})"
                  for t, why, _, d in lf["causes"].get(k, [])]
            if cs:
                lines.append("Why: " + "; ".join(cs) + ".")
        lines.append(mood_words(lf["mood"]))
        return "\n".join(lines)

    def _act_mind(self, a: dict, sp: dict) -> str:
        """acts (Phase 4 step 2; plan/phase4-reading-fields.md §2 and §6): what `a` holds of its own, for its decision
        on `sp`'s act, in engine facts alone: how it feels about `sp` and its mood where living-3 keeps them (the head
        line of "# How I feel", never its causes); a need past its line, as _want reads fatigue and loneliness; an
        adult of its family with no food and hungry past the kin line while `a` holds KIN_SPARE food or more; and each
        intention it holds, as whom it is about and when it was set, never its words (a turn's words may quote a line,
        so they could carry one a hop on). Each a sentence with a space before it; empty where it holds none."""
        out, agents, tick = [], self.state["agents"], self.state["tick"]
        lf, k = a.get("life") or {}, str(sp["id"])
        if self._feels(a):
            rel = a["relationships"].get(k, {})
            kin = sp["id"] in self.state["families"][a["family"]]["members"]
            out.append(f"About {sp['name']}: {warmth_words(rel.get('affinity', 0))} {trust_words(lf['trust'].get(k))} "
                       f"{known_words(lf['known'].get(k, 0), kin)} {mood_words(lf['mood'])}")
        t, w, n = a["traits"], a["need_weights"], a["needs"]
        if n["fatigue"] >= 800 - w["rest"]:
            out.append("You are tired.")
        if n["loneliness"] >= 600 - t["extraversion"] // 3 - w["belonging"] // 2:
            out.append("You feel lonely.")
        if a["inv"]["food"] >= KIN_SPARE:
            for m in self.state["families"][a["family"]]["members"]:
                o = agents[m]
                if m not in (a["id"], sp["id"]) and not o["inv"]["food"] and o["role"] not in ("child", "elder") \
                        and o["needs"]["hunger"] >= kin_line(w):
                    out.append(f"{o['name']} of your family is hungry and has no food.")
        for aim in lf.get("aims", ()):
            out.append(f"You mean to do something about {agents[aim['who']]['name']} "
                       f"(set {when_words(aim['since'], tick)}).")
        return "".join(" " + x for x in out)

    def _dawn_about(self, a: dict) -> list:
        """The people a dawn's "# How I feel" speaks of: those its kept causes name, the latest cause first, at most
        DAWN_ABOUT. A turn's says why it feels as it does about the one the turn is about; a dawn is about no one, and
        without the causes it showed a loan its core memory kept and not the payment that ended it (Ritaro, seed 18
        t184: the turn the day before had "Why: Sami Lenneor handed you the 6 coin")."""
        cs = a["life"]["causes"] if self._feels(a) else {}
        return [int(k) for k, _ in sorted(((k, max(x[0] for x in v)) for k, v in cs.items() if v),
                                          key=lambda kv: (-kv[1], int(kv[0])))][:DAWN_ABOUT]

    def _waits_block(self, a: dict) -> str:
        agents, trs = self.state["agents"], a["life"]["triggers"]
        if not trs or not self._self_set(a):
            return ""
        moment = lambda t: f"when I see {agents[t['who']]['name']}" if t["when"] == "see" else WAIT_WORDS[t["when"]]  # noqa: E731
        return "\n".join(["# What I am waiting for"] + [f"- {moment(t)}{': ' + t['do'] if t['do'] else ''}" for t in trs])

    # ------------------------------------------------------------------ what a call is shown
    def _ledger_said(self, f: Between, a: dict, o: dict) -> list:
        """What the ledger holds between `a` and `o`, each way, as it is said to `a`: open clauses, words broken and
        not made good, and where there is neither, that nothing is open. Empty in a world without promises."""
        if not f.contracts:
            return []
        n = o["name"]
        out = [f"{n} owes you {x}." for x in self._owed_said(f, o["id"], a["id"])]
        out += [f"You owe {n} {x}." for x in self._owed_said(f, a["id"], o["id"])]
        out += [f"{n} promised to come and find you {self._plan_x(c.terms, True)}." for c in comes_owed(f, o["id"], a["id"])]
        out += [f"You promised to come and find {n} {self._plan_x(c.terms, True)}." for c in comes_owed(f, a["id"], o["id"])]
        for by, to in ((o, a), (a, o)):
            for b in broken(f, by["id"], to["id"])[-2:]:
                if b.goods:
                    out.append(self._unpaid_said(n, b.promised, b.left, by is a) + ".")
                else:
                    out.append(f"{n} promised to come and find you, and did not." if by is o else
                               f"You promised to come and find {n}, and did not.")
        return out or [NO_OPEN.format(who=n)]

    def _unpaid_said(self, n: str, promised, left, mine: bool) -> str:
        """part B (Steering 2026-12-11 15:35Z): a promise of goods not handed over, as said to one of its sides: what
        it promised, and where gives paid part of it, what is still owed of it."""
        full = left == {k: v for k, v in promised.items() if v}
        if mine:
            return f"You promised {n} {offer_side(promised)} and have not handed it over" if full else \
                f"You promised {n} {offer_side(promised)} and still owe them {offer_side(left)} of it"
        return f"{n} promised you {offer_side(promised)} and has not handed it over" if full else \
            f"{n} promised you {offer_side(promised)} and still owes you {offer_side(left)} of it"

    def _owes_me(self, a: dict, o: dict) -> list:
        """What a `remind` to `o` rests on: the open clauses under which `o` owes `a` goods, and the `breach` events
        by which `o` broke its word to `a` and hasn't made good, as event ids (contract events first)."""
        if self._contract_params() is None:
            return []
        return sorted({r["id"] for r, i in self._owed(o["id"], a["id"]) if r["clauses"][i]["kind"] != "come"}) \
            + self._unmended(o["id"], a["id"])

    def _owes(self, a: dict, i: int) -> bool:
        """Whether a `settle` by `a` toward villager `i` would hand something over now, by _settle_act's own reading:
        the open promise of goods due soonest, or with none open the latest word broken and not made good, and `a`
        holds it."""
        if self._contract_params() is None:
            return False
        owed = [(r, k) for r, k in self._owed(a["id"], i) if r["clauses"][k]["kind"] != "come"]
        held = [b for b in self._unmended(a["id"], i) if not self._breach_clause(b).get("mine")] if not owed else []
        what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self._still_owed(held[-1]) if held else None
        return bool(what) and any(what.values()) and self._has(a, what)

    def _here(self, a: dict, o: dict, occupancy: dict) -> bool:
        """Whether `o` is here as `a`'s turn will list them: the tick's perception of its place, or a player's body
        in reach."""
        return o["id"] in occupancy.get(a["place"], ()) \
            or (o["id"] == self.state.get("player", {}).get("agent") and self._near(a, o))

    def _where(self, a: dict, o: dict, occupancy: dict) -> str:
        n = o["name"]
        return f", and {n} is here with you" if self._here(a, o, occupancy) else f". {n} is not here; you could go and find them"

    def _tension(self, a: dict, occupancy: dict) -> dict | None:
        """triggers "both": what the ledger wakes this villager for now, or None: the first of _tension_cands not
        pressed within `press` ticks."""
        cfg, raised, tick = self._life(), a["life"]["raised"], self.state["tick"]
        for _, who, key, text, cites in self._tension_cands(a, occupancy):
            if tick - raised.get(key, -cfg["press"]) >= cfg["press"]:
                return {"who": who, "key": key, "text": text, "cites": cites}
        return None

    def _tension_cands(self, a: dict, occupancy: dict) -> list:
        """What the ledger wakes this villager for now, as (rank, who, key, words, cited event), the most pressing
        first. Two tensions, each read off the ledger alone: someone awake broke a word to it and has not made good,
        or is late with what they owe it; a promise of goods of its own to someone awake falls due within `soon`
        ticks and it does not hold them. Someone here goes first (_here); for someone elsewhere it is woken only when
        nothing holds it, so it could go and find them. The same tension wakes it at most once in `press` ticks."""
        if self._contract_params() is None:
            return []
        agents, tick, cfg = self.state["agents"], self.state["tick"], self._life()
        idle = a["activity"] != "work" and a["override"] is None and a["intent"] is None
        cands = []
        for o in agents:
            if o["id"] == a["id"] or o["asleep"]:
                continue
            n = o["name"]
            here = self._here(a, o, occupancy)
            if not here and not idle:
                continue
            where = self._where(a, o, occupancy)
            broken = self._unmended(o["id"], a["id"])
            late = [(r, i) for r, i in self._owed(o["id"], a["id"])
                    if r["clauses"][i]["due"] < tick and r["clauses"][i]["kind"] != "come"]
            if broken or late:  # part B: what is still owed of it, where gives paid part of it (_unpaid_said)
                if broken:
                    bid = broken[-1]
                    said = self._unpaid_said(n, self._breach_clause(bid)["what"], self._still_owed(bid), False) \
                        if self.events[bid].data.get("owed") else f"{n} promised to come and find you, and did not"
                else:
                    rec, i = late[0]
                    promised = self.events[rec["id"]].data["clauses"][i]["what"]
                    said = self._unpaid_said(n, promised, rec["clauses"][i]["what"], False)
                cands.append((0 if here else 2, o["id"], f"owed:{o['id']}", said + where,
                              broken[-1] if broken else late[0][0]["id"]))
            mine = [(r, i) for r, i in self._owed(a["id"], o["id"])
                    if r["clauses"][i]["kind"] != "come" and 0 <= r["clauses"][i]["due"] - tick <= cfg["soon"]
                    and not r["clauses"][i].get("owed") and not self._has(a, r["clauses"][i]["what"])]
            if mine:
                c = mine[0][0]["clauses"][mine[0][1]]
                cands.append((1 if here else 3, o["id"], f"owing:{o['id']}",
                              f"you owe {n} {offer_side(c['what'])} {self._plan_x(c, True)}, and you do not have it"
                              + where, mine[0][0]["id"]))
        return sorted(cands)

    def _want(self, a: dict, occupancy: dict) -> dict | None:
        """mind-wants: what a wanting villager's own turn is for now, or None. Each is something it holds, an engine
        fact with a pressure its own traits and need weights set: a tension of the ledger's (owed: 600 + (1000 -
        agreeableness) / 4; owing: 600 + conscientiousness / 4); an intention it holds about someone awake (500 +
        conscientiousness / 4); what someone just did to it (an occasion of IMPULSES not yet taken up, at its own
        salience, gated as every occasion is); someone it feels strongly about here (Sim._notice, at its salience,
        once a person a day); a need past its line (hunger at the hunger occasion's line, 550 +
        deliberation_threshold / 3, with no food: its value / 2 + the hunger weight; fatigue from 800 - the rest
        weight: its value / 2 + the rest weight; loneliness from the social habit's line, 600 - extraversion / 3,
        less half the belonging weight: its value / 2 + the belonging weight); an adult of its family awake, with no
        food and hungry from KIN_LINE - kin_care / 2 (never under the meal line), while it holds KIN_SPARE food or
        more (its hunger / 2 + the kin_care weight; a child or elder the household feeds by rule from that food).
        Before all of them, a promise of its own that its rule put to it (Contracts._keep_decide), at PROMISE_PRESSURE,
        until the hour it was put to it for (Contracts._keep_until). Someone here (or no one: a need) goes before someone
        elsewhere; then the most pressing. A tension, an intention or a need wakes it at most once in
        `press` ticks (an intention not within `press` of being set); an occasion once, as it is taken up. An
        intention about someone elsewhere wakes it only when nothing holds it, as a tension does; what someone did
        wakes it wherever they are."""
        from .sim import OCCASIONS
        cfg, lf, tick, agents = self._life(), a["life"], self.state["tick"], self.state["agents"]
        t, w, n, raised = a["traits"], a["need_weights"], a["needs"], lf["raised"]
        pressed = lambda key, since=None: tick - max(raised.get(key, -cfg["press"]),  # noqa: E731
                                                       -cfg["press"] if since is None else since) >= cfg["press"]
        idle = a["activity"] != "work" and a["override"] is None and a["intent"] is None
        cands = []  # (rank, -pressure, key, the want)
        for rec, i in self._owed(a["id"]) if self._contract_params() is not None else ():
            c = rec["clauses"][i]  # Phase 4 step 1: a promise of its own its rule asked it about (Contracts._keep_decide)
            key = f"{PROMISE}:{rec['id']}:{i}"
            if "ask" in c and "will" not in c and tick < self._keep_until(c) and pressed(key):
                o = agents[c["to"]]
                cands.append((0, -PROMISE_PRESSURE, key, {
                    "when": "want", "kind": PROMISE, "who": o["id"], "key": key, "cites": c["ask"],
                    "pressure": PROMISE_PRESSURE, "promise": [rec["id"], i],
                    "text": self._promise_words(c, o["name"]) + ", and whether you keep your word is up to you"}))
        it = a["intent"]
        if cfg.get("plan_steps") and it and "asked" not in it and not a["override"] \
                and ("reserved" in it or it["steps"][it["i"]]["do"] == "seek"):
            # Don't file a competing turn on approach. Promise decisions still go first.
            if cands:
                return min(cands, key=lambda c: c[:3])[3]
            if "reserved" not in it:
                return None
            res = self.events[it["reserved"]]
            if res.data["do"] == "seek" and not self._near(a, agents[res.data["target"]]):
                return None  # keep following until the original deadline
            if tick < res.data["until"]:
                return {"when": "step", "who": res.data["target"], "do": res.data["do"], "cites": res.id}
            return None
        for rank, who, key, text, cites in self._tension_cands(a, occupancy):
            if pressed(key):
                p = 600 + ((1000 - t["agreeableness"]) if key.startswith("owed:") else t["conscientiousness"]) // 4
                cands.append((int(rank >= 2), -p, key, {"when": "tension", "who": who, "key": key, "cites": cites,
                                                        "pressure": p, "text": text}))
        for aim in lf["aims"]:
            if "on" in aim and not self._side_open(a["id"], aim["who"], aim["on"]):
                continue  # aim_on: its side of the ledger is clear, and it ends at the tick's end (_aims_scan)
            o, key = agents[aim["who"]], f"aim:{aim['who']}"
            here = self._here(a, o, occupancy)
            if not o["asleep"] and (here or idle) and pressed(key, aim["since"]):
                p = 500 + t["conscientiousness"] // 4
                cands.append((int(not here), -p, key, {
                    "when": "aim", "who": o["id"], "key": key, "cites": aim["event"], "pressure": p, "do": aim["do"],
                    "text": f"about {o['name']}, you meant to: {aim['do']} (set {when_words(aim['since'], tick)})"
                            + self._since_aim(a, aim) + self._where(a, o, occupancy)}))
        occ = a["occasion"]
        if occ and occ["why"] in IMPULSES and occ["who"] not in (None, a["id"]) and tick - occ["tick"] < OCCASION_TICKS:
            o = agents[occ["who"]]
            cands.append((int(not self._here(a, o, occupancy)), -occ["salience"], f"{occ['why']}:{o['id']}", {
                "when": "want", "kind": occ["why"], "who": o["id"], "key": f"{occ['why']}:{o['id']}",
                "cites": occ["event"], "pressure": occ["salience"],
                "text": OCCASIONS[occ["why"]].format(who=o["name"], detail=occ["detail"]) + self._where(a, o, occupancy)}))
        seen = self._notice(a, occupancy, mark=False)  # someone it feels strongly about is here, once a day each
        if seen is not None:
            o = agents[seen["who"]]
            cands.append((0, -seen["salience"], f"person:{o['id']}", {
                "when": "want", "kind": "person", "who": o["id"], "key": f"person:{o['id']}", "cites": seen["event"],
                "pressure": seen["salience"], "text": OCCASIONS["person"].format(who=o["name"], detail=seen["detail"])}))
        needs = []
        if a["inv"]["food"] == 0 and n["hunger"] >= 550 + a["cognition"]["deliberation_threshold"] // 3:
            needs.append(("hunger", "hungry_coin" if a["inv"]["coin"] >= self._price() else "hungry", w["hunger"],
                          a["last_food_loss_event"]))
        if n["fatigue"] >= 800 - w["rest"]:
            needs.append(("fatigue", "tired", w["rest"], None))
        if n["loneliness"] >= 600 - t["extraversion"] // 3 - w["belonging"] // 2:
            needs.append(("loneliness", "lonely", w["belonging"], None))
        for need, kind, weight, cites in needs:
            key = "hungry" if need == "hunger" else kind
            if pressed(key):
                p = n[need] // 2 + weight
                cands.append((0, -p, key, {"when": "want", "kind": kind, "who": None, "key": key, "cites": cites,
                                           "pressure": p, "need": n[need],
                                           "text": WANT_SAID.get(kind) or OCCASIONS[kind]}))
        if a["inv"]["food"] >= KIN_SPARE:  # kin in need (Neon's agency read, 2026-12-11 13:24Z: kin_care moved nothing)
            for m in self.state["families"][a["family"]]["members"]:
                o, key = agents[m], f"{KIN}:{m}"
                if m == a["id"] or o["asleep"] or o["inv"]["food"] or o["role"] in ("child", "elder") \
                        or o["needs"]["hunger"] < kin_line(w):
                    continue
                here = self._here(a, o, occupancy)
                if (here or idle) and pressed(key):
                    p = o["needs"]["hunger"] // 2 + w["kin_care"]
                    cands.append((int(not here), -p, key, {
                        "when": "want", "kind": KIN, "who": m, "key": key, "cites": None, "pressure": p,
                        "need": o["needs"]["hunger"],
                        "text": f"{o['name']} of your family is hungry and has no food" + self._where(a, o, occupancy)}))
        cands.extend(self._want_hooks(a, occupancy, pressed, idle))
        if cands:
            return min(cands, key=lambda c: c[:3])[3]
        if cfg.get("proactive") and idle and not self._due_soon(a):
            return self._reconnect(a)
        return None

    def _want_hooks(self, a: dict, occupancy: dict, pressed, idle: bool) -> list:
        """Proactive Day-1 social hooks: a sick relative with no remedy, or company while short on work goods."""
        hooks = []
        if not self._goods() or a["role"] in ("child", "elder"):
            return hooks
        agents = self.state["agents"]
        if "sick" in self.state:
            sk = self.state["sick"]
            fam = self.state["families"][a["family"]]["members"]
            rem_goods = [g for g, r in self._goods()["items"].items() if r["use"] == "sick"]
            has_rem = any(agents[x]["inv"].get(g, 0) > 0 for x in fam for g in rem_goods)
            if rem_goods and not has_rem:
                for m in fam:
                    if m != a["id"] and str(m) in sk["ill"] and str(m) not in sk.get("dosed", {}):
                        o, key = agents[m], f"{SICK_KIN}:{m}"
                        here = self._here(a, o, occupancy)
                        if (here or idle) and pressed(key):
                            p = 550 + a["need_weights"]["kin_care"]
                            hooks.append((int(not here), -p, key, {
                                "when": "want", "kind": SICK_KIN, "who": m, "key": key,
                                "cites": sk["src"][str(m)], "pressure": p,
                                "text": f"{o['name']} of your family is sick and your household has no remedy"
                                        + self._where(a, o, occupancy),
                            }))
        held = self.state.get("player", {}).get("agent")
        has_company = (any(o != a["id"] and not agents[o]["asleep"] for o in occupancy.get(a["place"], ()))
                       or (held is not None and held != a["id"] and not agents[held]["asleep"]
                           and self._near(a, agents[held])))
        if has_company:
            seen_g = set()
            for need in self._trade_needs(a):
                good = self._good_of(need)
                if good not in seen_g and self._lacks(a, need):
                    seen_g.add(good)
                    key = f"{LACK_GOOD}:{good}"
                    if pressed(key):
                        p = 450 + a["need_weights"]["wealth"]
                        hooks.append((0, -p, key, {
                            "when": "want", "kind": LACK_GOOD, "who": None, "key": key,
                            "cites": None, "pressure": p,
                            "text": f"you lack {goods_bare(good)} for work and are working at half pace;"
                                    " people here may help or trade",
                        }))
        return hooks

    def _due_soon(self, a):
        """Leave both sides of an imminent handover or meeting free to keep it."""
        horizon = self.state["tick"] + max(self._life()["soon"], (self._contract_params() or {}).get("window", 0))
        return any(c["state"] == "open" and a["id"] in (c["by"], c["to"]) and not c.get("owed")
                   and c.get("at", c["due"]) <= horizon for r in self._contracts() for c in r["clauses"])

    def _reconnect(self, a):
        """One last reason for a turn. Neither an intention nor an instruction to seek."""
        tick, lf, me = self.state["tick"], a["life"], a["id"]
        pressure = min(499, a["need_weights"]["belonging"] + a["traits"]["extraversion"] // 4)
        if pressure < 300 or lf["reconnect_day"] == tick // TICKS_PER_DAY:
            return None
        # Reconnect in passing. A low-priority social turn should not send someone across town.
        agents = self.state["agents"]
        eligible = [int(y) for y, eid in lf["reconnectable"].items()
                    if lf["known"].get(y) and tick - self.events[eid].tick >= TICKS_PER_DAY
                    and not (b := agents[int(y)])["asleep"] and self._near(a, b) and not self._due_soon(b)]
        if not eligible:
            return None
        who = min(eligible, key=lambda y: (self.rng.at(f"reconnect:{me}:{y}", tick, 0, 2**63 - 1), y))
        eid = lf["reconnectable"][str(who)]
        name = agents[who]["name"]
        return {"when": "want", "kind": "reconnect", "who": who, "key": f"reconnect:{who}", "cites": eid,
                "pressure": pressure, "text": f"you last spoke with {name} at least a day ago"}

    def _view_life(self, a: dict, occupancy: dict, extra=()) -> tuple[dict, dict]:
        """A life call's view: the engine's, with the people it may name (by name) and the layer's own state."""
        agents = self.state["agents"]
        view = self._view(a, occupancy)
        lf = a["life"]
        ids = {k["id"] for k in view["kin"]} | {p["id"] for p in view["present"]} \
            | set(shown_relationships(a, self.state, True)) \
            | {t["who"] for t in lf["triggers"] if t["who"] is not None} | {i for i in extra if i is not None} \
            | {x["who"] for x in lf.get("aims", ())}
        held = self.state.get("player", {}).get("agent")
        if held is not None and self._near(a, agents[held]):
            ids.add(held)
        ids.discard(a["id"])
        people = self._name_ids(sorted(ids))
        view["people"] = sorted(ids)
        view["life"] = {"wait": int(self._self_set(a)), "people": list(people),
                        "triggers": json.loads(json.dumps(lf["triggers"])), "turns": lf["turns"],
                        "alive": int(self._alive(a)), **({"aims": 1} if self._wanting(a) else {})}
        return view, people

    def _life_file(self, a: dict, kind: str, view: dict, situation: str, parents, spec: dict):
        told = self._told_lines(a, "plan") if self._relay() is not None else ()
        mine = self._own_promises(self._own_facts(a["id"]), a) if "contracts" in self.state else None
        about = self._dawn_about(a) if kind == "dawn" else view["life"].get("who")  # living-3: about whom the turn is;
        # core-outcome (Steering 2026-12-11 04:52Z): a dawn, about those its latest causes name, with their Why lines
        wanting = self._wanting(a)  # mind-wants: the intentions it holds where the moments it waits for were
        prompt, counts = life_prompt(a, self.state, kind, self._self_set(a), situation,
                                     self._aims_block(a) if wanting else self._waits_block(a), told, mine,
                                     self._feel_block(a, about), self._lately(a, view["life"].get("who")), wanting,
                                     kind == "turn" and view["life"].get("kind") == PROMISE,
                                     view["life"].get("aim_on", ()) if kind == "turn" else (),
                                     recall=recall_slot(a, self.state, self.events, kind, view),
                                     count=view["life"].get("count"))
        req = MindRequest(kind, a["id"], self.state["tick"], prompt, prompt_hash(prompt),
                          json.loads(json.dumps(view)), attempt=ATTEMPT[kind])
        return req, list(parents), sum(counts.values()), spec

    # ------------------------------------------------------------------ turns-later: off the reply's path
    def _life_out(self, a: dict) -> bool:
        """turns-later: whether a life call of `a`'s is out (filed, not landed): it files no other turn till it lands."""
        return any(k.split(":")[0] == str(a["id"]) for k in self.state.get("living_out", {}))

    def _turn_pending(self, a: dict) -> bool:
        """turns-later: a living turn of `a`'s lands at this tick's commit; hold routine departures and bedtime
        for this tick so `a` doesn't walk away or fall asleep before its own turn lands."""
        if self._possessed(a):
            return False
        f = self.state.get("living_out", {}).get(f"{a['id']}:{ATTEMPT['turn']}")
        return bool(f) and f.get("due") == self.state["tick"]

    def _life_fly(self) -> list:
        """turns-later (Steering 2026-12-11 04:52Z, plan/living-turns-off-path-design.md; PR B of the split): called only
        by Sim._commit. Sends this tick's turn and dawn calls at once and keeps each in state["living_out"] (its
        request, its parents and what its landing needs, all JSON), due the next tick; returns those due now as
        [(villager, flight, request, reply)], unapplied. A tick's step never waits on a call filed in it: the living
        speed run found every one of the slowest 10% of replies in a tick with a turn or dawn call (results/raw/living/
        speed-105/). A call a restart lost is asked again; replay serves each from the record by its filing tick."""
        from dataclasses import asdict
        from .events import canonical
        from .minds import due_reply
        st, tick = self.state, self.state["tick"]
        lives, self.lives = self.lives, []
        for aid, req, parents, prompt_tokens, spec in lives:
            key = f"{aid}:{req.attempt}"
            spec = json.loads(json.dumps({**spec, **({"ctx": {**spec["ctx"], "owing": sorted(spec["ctx"]["owing"].items())}}
                                                      if "ctx" in spec else {})}))
            fields = calls.frozen(asdict(req), "living_out")
            st.setdefault("living_out", {})[key] = {"req": canonical(fields), "parents": list(parents),
                                                   "prompt_tokens": prompt_tokens, "due": tick + 1, **spec}
            self._lfut[key] = self._send(req)
        due = []
        for key in sorted((k for k, f in st.get("living_out", {}).items() if f["due"] <= tick),
                          key=lambda k: tuple(map(int, k.split(":")))):
            f = st["living_out"].pop(key)
            req = MindRequest(**json.loads(f["req"]))
            fut = self._lfut.pop(key, None)
            # turns-later: how often a landing tick still waited on its call (timing only, never in the log)
            waits = self.metrics.setdefault("life_landing", {"landed": 0, "waited": 0})
            waits["landed"] += 1
            waits["waited"] += int(fut is None or not fut.done())
            reply = due_reply(self.mind, req, fut, replaying=self.expected is not None)
            due.append((req.agent_id, f, req, reply))
        if not st.get("living_out", True):
            del st["living_out"]
        return due

    def _life_land(self, aid: int, f: dict, req, reply, out, acted: bool):
        """turns-later: a life call lands a tick after it was filed: its mind event (found by its filing tick), then
        what it comes to, read again now. A dawn only sets moments. A turn whose villager has since been taken by a
        player does nothing (as before); one that fell asleep, or whose own call of this tick landed (it answered or
        acted), does nothing, with a receipt saying why, and the moment it was for is kept; the rest is read again as
        before (one responder a line, the one spoken to still here and awake, a debt still owed)."""
        a = self.state["agents"][aid]
        data = {"kind": req.kind, "attempt": req.attempt, "filed": req.tick}
        if "count" in req.view["life"]:
            data["count"] = req.view["life"]["count"]
        if "reserved" in f.get("ctx", {}):
            data["reserved"] = f["ctx"]["reserved"]
        eid = self._emit_mind(req, reply, data, f["parents"], f["prompt_tokens"])
        if req.kind == "dawn":
            return self._dawn_apply(a, eid, out, f["people"])
        ctx = {**f["ctx"], "owing": {int(i): ids for i, ids in f["ctx"]["owing"]}}
        spoken = ctx["re"] is None and a["life"]["spoke_at"] >= ctx["tick"]  # one responder a line reads it first
        if "reserved" in ctx:
            return self._land_step(a, eid, out or {}, ctx, acted or spoken)
        if not self._possessed(a) and not spoken and (a["asleep"] or acted):
            if ctx["fired"] is not None:
                a["life"]["triggers"] = (a["life"]["triggers"] + [ctx["fired"]])[-self._life()["waits"]:]
            return self._receipt(a, eid, "turn", False, "asleep" if a["asleep"] else "acted first",
                                 extra={"kept": ctx["fired"]["event"]} if ctx["fired"] is not None else None)
        self._turn_apply(a, eid, out, ctx)

    def _life_goods(self, a: dict) -> list:
        """Goods words shown in `_life_head` when carried."""
        return goods_carried(a["inv"])

    def _life_kin_tag(self, p: dict) -> str:
        """Family tag appended to present villagers in `_life_head`."""
        return ", your family" if p.get("kin") else ""

    def _life_kin_line(self, view: dict) -> str:
        """Household family line shown in `_life_head`."""
        agents = self.state["agents"]
        kin = ", ".join(agents[k["id"]]["name"] for k in view.get("kin", ()))
        return f"\nYour family: {kin or 'none'}."

    def _life_head(self, a: dict, view: dict) -> str:
        from .sim import carry_words
        agents, tick = self.state["agents"], self.state["tick"]
        m = (tick % TICKS_PER_DAY) * 10
        where = f"You are at {a['place']}." if a["place"] else \
            f"You are on your way to the {a['route']['to']}." if a["route"] else "You are out in the open, between places."
        here = ", ".join(f"{agents[p['id']]['name']} ({p['role']}{self._life_kin_tag(p)}"
                         + (", asleep" if agents[p["id"]]["asleep"] else "") + ")"
                         for p in view["present"][:HERE_SHOWN])
        more = len(view["present"]) - HERE_SHOWN if HERE_SAID else 0
        if more > 0:  # Engine 156: the people past the first HERE_SHOWN are said, not dropped
            here += f" and {more} other" + ("s" if more > 1 else "")
        return (f"{claim_rules.day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}. {where} "
                f"Hunger {a['needs']['hunger']}/1000. You carry {carry_words(a['inv']['food'], a['inv']['coin'], goods=self._life_goods(a))}.\n"
                f"Here with you: {here or 'nobody'}." + self._life_kin_line(view))

    # ------------------------------------------------------------------ dawn
    def _dawn_request(self, a: dict, occupancy: dict):
        """As a living villager's plan is asked for: which moments of the day it wants a turn at (triggers self)."""
        if self._life() is None or not self._self_set(a):
            return
        view, people = self._view_life(a, occupancy)
        situation = self._life_head(a, view) + ("\nYou just woke. Which moments today do you want to stop at and "
                                                "decide for yourself what to do? Name a person only if you have a "
                                                "reason to see them.")
        self.lives.append((a["id"], *self._life_file(a, "dawn", view, situation, [a["rhythm_event"]],
                                                     {"people": people})))

    def _dawn_apply(self, a: dict, eid: int, out: dict | None, people: dict):
        set_ = []
        waits = (out or {}).get("waits")
        for w in (waits if isinstance(waits, list) else [])[:3]:
            if isinstance(w, dict) and w.get("for") in WAITS:
                who = people.get(w["who"]) if isinstance(w.get("who"), str) else None
                tr = self._trigger(a, w["for"], who, w.get("do"), eid)
                if tr is not None:
                    set_.append(tr)
        if set_:
            self._emit("life", "rule", a["id"], {"waits": set_}, [eid])

    # ------------------------------------------------------------------ the turn
    @staticmethod
    def _step_held(a):
        it = a["intent"]
        return it and "reserved" in it and "asked" in it

    def _step_debt(self, a, do, target):
        """A planned payment must not become a gift, or pay a different balance."""
        if do in GIVES:
            debt = self._pay_pick(a, target, do.removeprefix("give_"))
            if debt:
                return list(debt[1:])  # contract, clause, breach, remaining goods
        return None

    def _reserve_step(self, a, author, step, holder):
        if author != "intent" or not (self._life() or {}).get("plan_steps") or not self._wanting(a) \
                or self.events[holder["event"]].kind != "intent_set":
            return False
        holder["reserved"] = self._emit("step_reserved", "rule", a["id"], {
            **step, "i": holder["i"], "until": self.state["tick"] + holder["left"],
            "debt": self._step_debt(a, step["do"], step["target"])}, [holder["event"]])
        return True

    def _wait_for_step(self, a):
        """Defer an idle departure for one landing only. Never chain waits or interrupt work or a promise."""
        tick = self.state["tick"]
        if "step_wait" not in a.get("life", {}) or tick - a["life"]["step_wait"] <= LISTEN_TICKS \
                or self._possessed(a) or a["activity"] == "work" or self._due_soon(a):
            return False
        # Several seekers may arrive together. Snapshot key order must not choose the parent.
        for f in sorted(self.state.get("living_out", {}).values(), key=lambda f: f["parents"]):
            rid = f.get("ctx", {}).get("reserved")
            if rid is None or f["due"] != tick or self.events[rid].data["target"] != a["id"]:
                continue
            seeker = self.state["agents"][self.events[rid].actor]
            if self._step_here(seeker, self.events[rid]):
                self._emit("step_wait", "rule", a["id"], {}, f["parents"])
                a["life"]["step_wait"] = tick
                return True
        return False

    def _step_here(self, a, res):
        from .sim import TALK_BARRED
        author, step, it = self._running(a)
        d = res.data
        if author != "intent" or not self._wanting(a) or a["asleep"] or "asked" in it \
                or res.actor != a["id"] or res.parents != [it["event"]] or it["i"] != d["i"] \
                or step != {"target": d["target"], "do": d["do"]} or it.get("reserved") != res.id:
            return False
        b = self.state["agents"][d["target"]]
        return not b["asleep"] and self._near(a, b) and not self._asking(a, b["id"]) \
            and not (d["do"] in TALK_BARRED and b["id"] in self._talk_guard(a)) \
            and d["debt"] == self._step_debt(a, d["do"], b["id"])

    def _fail_step(self, a, res, why, eid=None):
        self._receipt(a, eid if eid is not None else res.parents[0], "turn", False, why, parents=[res.id])
        self._end_step(a, "intent", False, why)

    def _land_step(self, a, eid, out, ctx, interrupted):
        """Only the step whose turn this was can finish. A replacement already ended it."""
        it, res = a["intent"], self.events[ctx["reserved"]]
        if not it or it.get("reserved") != res.id or "asked" in it or res.parents != [it["event"]] \
                or it["i"] != res.data["i"] or res.actor != a["id"]:
            return
        del it["step_turn"]
        if interrupted or self.state["tick"] != ctx["tick"] + 1 or self.state["tick"] > res.data["until"] \
                or not self._step_here(a, res):
            return self._fail_step(a, res, "encounter lost", eid)
        do, target = res.data["do"], res.data["target"]
        b = self.state["agents"][target]
        action, says = out.get("action"), out.get("say")
        speak = isinstance(says, str) and says.strip()
        targets = (b["name"],) if action == "proceed" else (None, NOBODY, b["name"])
        if action not in ("proceed", "decline") or out.get("target") not in targets \
                or speak and out.get("say_to") != b["name"]:
            return self._fail_step(a, res, "invalid step reply", eid)
        if action == "decline":
            self._fail_step(a, res, "declined", eid)
        elif do == "seek":
            self._meet(a, b, eid)
            self._end_step(a, "intent", True, "met")
        else:
            # The original handlers recheck stock, kinship and price. Only a give can pay.
            rid = self._person_act(a, do, target, eid) if do in INSTANT_STEPS else self._give(a, b, do, eid, n=res.data.get("count"), pay=True)
            result = self.events[rid]
            if result.kind == "ask":
                it["asked"] = rid
            else:
                self._end_step(a, "intent", result.data["ok"], result.data["why"])
                if not result.data["ok"]:
                    return
        who = out.get("aim_who")
        if who == b["name"]:
            self._aim_reply(a, eid, target, out.get("aim"), out.get("aim_on"), ctx.get("aim_on"))
        if speak:
            self._spoke(a, eid, target, says, 0, None)

    @staticmethod
    def _give_cap(a, action):
        return min(3, a["inv"]["food"]) if action == "give_food" else min(30, a["inv"]["coin"])

    def _life_sick_status(self, a: dict) -> str:
        if not self._goods() or "sick" not in self.state:
            return ""
        sk, agents, bits = self.state["sick"], self.state["agents"], []
        ill = sk.get("ill", {})
        if str(a["id"]) in ill:
            st = self._sick_status(a["id"])
            if st:
                bits.append(f"Your recovery: {st}.")
        for m in self.state["families"][a["family"]]["members"]:
            if m != a["id"] and str(m) in ill:
                st = self._sick_status(m)
                if st:
                    bits.append(f"{agents[m]['name']} (your family): {st}.")
        return (" " + " ".join(bits)) if bits else ""

    def _maybe_turn(self, a: dict, occupancy: dict):
        """After the engine's own occasions had their chance at this villager's one request of the tick."""
        cfg = self._life()
        if cfg is None or a["id"] in self.pending or self._possessed(a) \
                or str(a["id"]) in self.state.get("inflight", {}) or self._life_out(a):
            return
        from .sim import action_clauses
        lf, tick, agents = a["life"], self.state["tick"], self.state["agents"]
        day = tick // TICKS_PER_DAY
        if lf["day"] != day:
            lf.update({"day": day, "turns": 0, "replies": 0})
        cause = who = detail = fired = wkind = promise = None
        parents, depth = [], 0
        heard = lf["heard"]
        if heard is not None:
            lf["heard"] = None
            if tick - heard["tick"] <= OCCASION_TICKS and lf["replies"] < cfg["max_replies"]:
                cause, who, detail, parents, depth = "spoken", heard["who"], heard["text"], [heard["event"]], heard["depth"] + 1
                lf["replies"] += 1
        alive = self._alive(a)
        # one responder a line: its own turn waits while a line said to it or by it is fresh, or its answer is owed
        if cause is None and alive and cfg["triggers"] != "none" and lf["turns"] < cfg["max_turns"] \
                and tick >= lf["next_turn"] and not self._in_exchange(a, "once") \
                and (a["occasion"] or {}).get("why") != "spoken" and not self._awaits_reply(a):
            if lf["arrived"] is not None:
                arr, lf["arrived"] = lf["arrived"], None
                held = self.state.get("player", {}).get("agent")  # living-3: "you are with them now" holds as said:
                here = arr["who"] in occupancy.get(a["place"], ()) \
                    or (arr["who"] == held and self._near(a, agents[held]))  # check 1 found one who had walked on
                if tick - arr["tick"] <= OCCASION_TICKS and here:
                    cause, who, parents = "arrived", arr["who"], [arr["event"]]
                    detail = arr["do"]
            if cause is None and cfg["triggers"] == "both":  # living-2: the ledger's own tension goes ahead of a
                tn = self._tension(a, occupancy)              # moment the villager set itself (a day has few turns)
                if tn is not None:
                    lf["raised"][tn["key"]] = tick
                    tid = self._emit("trigger", "rule", a["id"], {"when": "tension", "who": tn["who"], "do": "",
                                                                  "key": tn["key"], "cites": tn["cites"]}, [tn["cites"]])
                    cause, who, detail, parents = "tension", tn["who"], tn["text"], [tid]
            if cause is None and cfg["triggers"] == WANTS:  # mind-wants: only what it holds wakes it (_want)
                wn = self._want(a, occupancy)
                if wn is not None and wn["when"] == "step":
                    res = self.events[wn["cites"]]
                    if not self._step_here(a, res):
                        return self._fail_step(a, res, "encounter lost")
                    tid = self._emit("trigger", "rule", a["id"], wn, [res.parents[0], res.id])
                    a["intent"]["step_turn"] = tid
                    cause, who, parents = "step", wn["who"], [tid]
                    detail = f"your plan calls for {wn['do']} with {agents[who]['name']} now"
                elif wn is not None:
                    cites = [wn["cites"]] if wn["cites"] is not None else []
                    if wn.get("kind") == "reconnect":
                        cites = [0, wn["cites"]]  # the drive is fixed by genesis
                        # A direct exchange can wake either participant, once in all.
                        del lf["reconnectable"][str(wn["who"])]
                        agents[wn["who"]]["life"]["reconnectable"].pop(str(a["id"]), None)
                        lf["reconnect_day"] = day
                    elif wn["when"] == "want" and wn["kind"] in IMPULSES:
                        a["occasion"] = None  # what was done to it is taken up by its turn, as a deliberation's is
                    elif wn["when"] == "want" and wn["kind"] == "person":
                        a["noticed"]["ids"].append(wn["who"])  # noticed, as a deliberation notices them: once a day
                    else:
                        lf["raised"][wn["key"]] = tick
                    tid = self._emit("trigger", "rule", a["id"], {
                        "when": wn["when"], **({"kind": wn["kind"]} if "kind" in wn else {}), "who": wn["who"],
                        "do": wn.get("do", ""), "key": wn["key"], "cites": wn["cites"], "pressure": wn["pressure"],
                        **({"stream": f"reconnect:{a['id']}:{wn['who']}", "index": tick} if wn.get("kind") == "reconnect" else {}),
                        **({"need": wn["need"]} if "need" in wn else {})}, cites)
                    cause, who, detail, parents = wn["when"], wn["who"], wn["text"], [tid]
                    wkind, promise = wn.get("kind"), wn.get("promise")
            if cause is None and cfg["triggers"] in SELF_SET:
                fired = next((tr for tr in lf["triggers"] if self._fired(a, tr)), None)
                if fired is not None:
                    lf["triggers"] = [t for t in lf["triggers"] if t is not fired]
                    tid = self._emit("trigger", "rule", a["id"], {"when": fired["when"], "who": fired["who"],
                                                                  "do": fired["do"], "set": fired["event"]}, [fired["event"]])
                    cause, who, detail, parents = "trigger", fired["who"], fired["do"], [tid]
            if cause is None and cfg["triggers"] == "clock" and tick % cfg["beat"] == a["id"] % cfg["beat"]:
                cause = "beat"
            if cause is not None:
                lf["turns"] += 1
                lf["next_turn"] = tick + cfg["turn_gap"]
        if cause is None:
            return
        view, people = self._view_life(a, occupancy, [who])
        held = self.state.get("player", {}).get("agent")
        say_ids = [p["id"] for p in view["present"] if not agents[p["id"]]["asleep"]]
        if held is not None and held not in say_ids and held != a["id"] and self._near(a, agents[held]) and not agents[held]["asleep"]:
            say_ids.append(held)
        if not alive:
            say_ids = [i for i in say_ids if i == who]
        say_to = self._name_ids(say_ids)
        owing = {i: self._owes_me(a, agents[i]) for i in say_ids} if alive else {}
        owing = {i: ids for i, ids in owing.items() if ids}
        # living-2: `settle`, the hand-over the player has, where someone here is owed and the villager holds it
        owes = [i for i in say_ids if self._owes(a, i)] if alive and cfg.get("settle") else []
        if cause == "step":
            offer = ["proceed", "decline"]
            say_to = self._name_ids([who])
            owes = []
        elif alive:
            offer = [x for x in self._offer(a, view) if x in DELIBERATE_ACTIONS and x != "wait"]
            offer += ([TALK] if say_ids else []) + ([REMIND] if owing else []) + ([SETTLE] if owes else []) + ["wait"]
        else:
            offer = ["wait"]  # a called mind answers a line said to it, and no more
        name = agents[who]["name"] if who is not None else ""
        view["life"].update({"why": cause, "who": who, "detail": detail, "depth": depth, "offer": offer,
                             "say_to": list(say_to), **({"owes": [agents[i]["name"] for i in owes]} if owes else {}),
                             **({"who_name": name} if cause in ("tension", "want", "aim", "step") and who is not None else {}),
                             **({"kind": wkind} if wkind is not None else {})})
        when = {"noon": "it is noon", "dusk": "it is dusk", "hungry": "you are hungry", "free": "your work is done",
                "see": f"{name} is here with you"}
        reason = {"spoken": f'{name} said to you: "{detail}"',
                  "arrived": f"you set out to find {name}, and you are with them now"
                             + (f" (you meant to: {detail}{self._since_detail(a, who, detail)})" if detail else ""),
                  "trigger": (f"{when[fired['when']]}, a moment you were waiting for"
                              + (f" (you meant to: {detail}{self._since_detail(a, who, detail)})" if detail else ""))
                  if fired is not None else "",
                  "step": detail, "tension": detail or "", "want": detail or "", "aim": detail or "",
                  "beat": "time has passed, and it is your turn to decide what to do next"}[cause]
        doing = self._turn_doing(a, held, say_ids)
        clauses = {**action_clauses(self._price()), **TURN_CLAUSES}
        if self._declaring():
            limits = {k: self._give_cap(a, k) for k in GIVES if k in offer}
            cap = max(limits.values(), default=0)
            if cap >= 2:
                view["life"]["count"] = cap
                for k, n in limits.items():
                    clauses[k] = f"{k} hands them count {k[5:]} (1 to {n})"
        if cause == "step":
            clauses.update(proceed=f"proceed carries out {wn['do']} once, with target {name}",
                           decline="decline abandons this step. Speak only to the planned person or nobody")
        # the ledger's own word on what stands between it and whoever the turn is about, the player's body here, and
        # anyone here who owes it (the re-ask probe, 2026-12-10: without it 10 of 45 free turns handed food over on
        # an invented promise)
        about = dict.fromkeys(i for i in (who, held if held in say_ids else None, *sorted(owing), *owes) if i is not None)
        between = self._between_said(a, agents[who]) if who is not None and who != a["id"] else ""  # Engine 156 (F4):
        ledger = "".join("\n" + " ".join(([between] if i == who and between else [])  # before the ledger's own line
                                         + self._ledger_said(self._facts(a["id"], i), a, agents[i])) for i in about
                         if self._contract_params() is not None)
        if between and self._contract_params() is None:
            ledger = "\n" + between
        situation = (self._life_head(a, view) + f"\nRight now: {doing}. " + self._economy(a).strip()
                     + self._current_concerns(a) + self._life_sick_status(a) + ledger
                     + f"\nWhy it is your turn: {reason}.\nYour action happens now. "
                     + ". ".join(clauses[x] for x in offer) + ".")
        sides = self._aim_sides(a, people) if self._aim_on() and self._wanting(a) else {}
        if sides:  # aim_on: the sides of the ledger its intention may name, only where the ledger holds them
            view["life"]["aim_on"] = list(sides)
        ctx = {"people": people, "say_to": say_to, "offer": offer, "depth": depth, "owing": owing, "tick": tick,
               **({"promise": promise} if promise is not None else {}), **({"aim_on": sides} if sides else {}),
               "re": parents[0] if cause == "spoken" else None, "do": detail if cause == "trigger" else "",
               **({"reserved": res.id} if cause == "step" else {}), "fired": fired}
        self.lives.append((a["id"], *self._life_file(a, "turn", view, situation, parents, {"ctx": ctx})))

    def _turn_doing(self, a: dict, held: int | None, say_ids: list) -> str:
        """Current activity label for `turn` prompts; during talk stay-holds toward the player, say Talking with <name>."""
        if (a["override"] or {}).get("talk") and a["override"].get("do") == "stay" and held is not None and held in say_ids:
            return f"Talking with {self.state['agents'][held]['name']}"
        return VERBS.get(a["activity"], {}).get("words", {}).get("now", a["activity"].capitalize())

    def _turn_hand_ok(self, a: dict, eid: int, action: str, target, out: dict) -> bool:
        """Whether a spoken gift or settle aimed at the listener can land cleanly now."""
        agents = self.state["agents"]
        if action == SETTLE:
            if not _is_int(target) or not 0 <= target < len(agents) or target == a["id"]:
                return False
            t = agents[target]
            if t["asleep"] or (not self._near(a, t) and not self._inside(a, t)):
                return True  # _spoke itself emits the say refusal receipt and speaks nothing
            if not self._near(a, t):
                return False
            owed, bid = self._settle_pick(a, target)
            if not owed and bid is None:
                return False
            what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self._still_owed(bid)
            return self._has(a, what)
        if action in GIVES:
            from .sim import TALK_BARRED
            if self._target_error(a, target) is not None:
                return False
            t = agents[target]
            if t["asleep"] or (not self._near(a, t) and not self._inside(a, t)):
                return True  # _spoke itself emits the say refusal receipt and speaks nothing
            if (action in TALK_BARRED and target in self._talk_guard(a)) or not self._near(a, t):
                return False
            if "count" in out and self._declaring():
                n = out["count"]
                if not _is_int(n) or not 1 <= n <= min(self.events[eid].data.get("count", 0), self._give_cap(a, action)):
                    return False
                need = n
            else:
                need = 1 if action == "give_food" else self._gift_coin()
            return a["inv"]["food" if action == "give_food" else "coin"] >= need
        return True

    def _turn_departs(self, a: dict, action, target, ctx: dict, to: int) -> bool:
        """Whether a spoken turn ends the exchange rather than staying to listen: explicit departure
        (`home`, or `avoid` with a valid target) or an NPC-to-NPC final reply (`depth >= max_depth`)."""
        if action not in ctx["offer"]:
            return False
        if action in LEAVES and (action != "avoid" or self._target_error(a, target) is None):
            return True
        return ctx["depth"] >= self._life()["max_depth"] and not self._possessed(self.state["agents"][to])

    def _turn_apply(self, a: dict, eid: int, out: dict | None, ctx: dict):
        out = out or {}
        if self._possessed(a):  # a player took the body as the call was out: the turn is logged and nothing is done
            return
        if ctx["re"] is None and a["life"]["spoke_at"] >= ctx["tick"]:
            # one responder a line: a line reached it (or it answered one) after this turn was filed. The turn lands
            # silent and does nothing, and the moment it was for is kept for a later turn
            if ctx["fired"] is not None:
                a["life"]["triggers"] = (a["life"]["triggers"] + [ctx["fired"]])[-self._life()["waits"]:]
            return self._receipt(a, eid, "turn", False, "spoken to first",
                                 extra={"kept": ctx["fired"]["event"]} if ctx["fired"] is not None else None)
        name = lambda k: out[k] if isinstance(out.get(k), str) else None  # noqa: E731
        if self._self_set(a) and out.get("wait_for") in WAITS:
            tr = self._trigger(a, out["wait_for"], ctx["people"].get(name("wait_who")), out.get("wait_do"), eid)
            if tr is not None:
                self._emit("life", "rule", a["id"], {"wait": tr}, [eid])
        if self._wanting(a):  # mind-wants: an intention set, changed or ended in the turn's own words
            self._aim_reply(a, eid, ctx["people"].get(name("aim_who")), out.get("aim"), out.get("aim_on"),
                            ctx.get("aim_on"))
        if "promise" in ctx:  # Phase 4 step 1: whether it keeps the promise the turn is about, in its own reply
            self._keep_reply(a, eid, ctx["promise"], out.get("keep"))
        says, action = out.get("say"), out.get("action")
        says = says if isinstance(says, str) and says.strip() else None
        target = ctx["people"].get(name("target"))
        if action == REMIND and action in ctx["offer"]:  # the words go to the one who owes, and cite what is owed
            # read again as the reply lands: a debt paid or made good since the turn was filed (a player's late act
            # of this tick, a decision's or a choice's settle) is no longer owed (Review of #219, F1)
            owed = self._owes_me(a, self.state["agents"][target]) if target in ctx["owing"] else []
            if not owed:
                return self._receipt(a, eid, REMIND, False, "nothing owed by them")
            if says is None:
                return self._receipt(a, eid, REMIND, False, "no words")
            self._spoke(a, eid, target, says, ctx["depth"], ctx["re"], owed=owed)
            return
        to = ctx["say_to"].get(name("say_to"))
        if says is not None and to is not None:
            # one who speaks stays to hear the answer: an action that would walk it off is not taken (the first paid
            # world lost its answers to "target not here"); what it gives, asks or buys where it stands still is
            # (the latent-state read, 2026-12-10: 90 lines like "Here's the 3 coin I promised you" came with a gift
            # that was dropped). A gift to the one it speaks to walks nowhere, so it is made — unless its gate refuses it.
            coupled = action in ctx["offer"] and target == to and action in (*GIVES, SETTLE)
            if not coupled or self._turn_hand_ok(a, eid, action, target, out):
                departing = self._turn_departs(a, action, target, ctx, to)
                held = action if not departing and action in ctx["offer"] and action not in STAYS \
                    and not (action in GIVES and target == to) else None
                sid = self._spoke(a, eid, to, says, ctx["depth"], ctx["re"], held, departing=departing)
                if sid is not None and held is not None:  # the line was said: the act that would walk it off is not taken
                    return
        if action not in ctx["offer"]:
            self._receipt(a, eid, str(action), False, "unparseable or unknown action")
        elif action == TALK:
            if says is None or to is None:
                self._receipt(a, eid, TALK, False, "no words")
        elif action == SETTLE:  # the ledger's own hand-over, read again as the reply lands (Contracts._settle_act): the
            self._settle_act(a, eid, target)  # clause due soonest, or the latest broken word; a gift is never this
        elif action != "wait":  # a wait carries on: no receipt to read, and no step ends
            step = {"action": action, "target": target}
            if action in GIVES and "count" in out and self._declaring():
                n = out["count"]
                if not _is_int(n) or not 1 <= n <= min(self.events[eid].data.get("count", 0), self._give_cap(a, action)):
                    return self._receipt(a, eid, action, False, "count")
                step["count"] = n
            self._resolve(a, step, eid, no_gift=self._talk_guard(a))
            ov = a["override"]
            if action == "seek":  # living-3: a new seek ends any arrival not yet taken up
                a["life"]["arrived"] = None
            if action == "seek" and ov is not None and ov.get("event") == eid:
                a["life"]["seeking"] = {"who": target, "event": eid, "do": ctx["do"]}

    def _spoke(self, a: dict, eid: int, target: int, text: str, depth: int, re_: int | None, held: str | None = None,
               owed: list | None = None, departing: bool = False):
        """One villager's line to someone here and awake: the listener hears those words, keeps them in its day, and
        (but for a player's body, whose answer is the player's) gets a turn to answer while the exchange is short."""
        agents, cfg = self.state["agents"], self._life()
        t = agents[target]
        if not self._near(a, t) and not self._inside(a, t):  # one that set off as the call was out is still in the place
            self._receipt(a, eid, "say", False, "target not here", extra={"to": target})
            return None  # no line: the id of a line said, or None (Review of #219, F2: the receipt's id read as one)
        if t["asleep"]:
            self._receipt(a, eid, "say", False, "target asleep", extra={"to": target})
            return None
        # A filed step owns the speaker's attention until its ordered landing. Player lines still interrupt.
        busy = (t["intent"] or {}).get("step_turn")
        if busy is not None and not self._possessed(t):
            self._receipt(a, eid, "say", False, "busy", extra={"to": target}, parents=[busy])
            return None
        quoted = _quotable(" ".join(text.split()), SAY_CHARS)
        sid = self._emit("spoke", "rule", a["id"], {"to": target, "text": quoted, "place": a["place"], "depth": depth,
                                                     **({"re": re_} if re_ is not None else {}),
                                                     **({"held": held} if held is not None else {}),
                                                     **({"owed": list(owed)} if owed else {})},
                         [eid] + (list(owed) if owed else []))
        for x, y in ((a, t), (t, a)):
            self._met(x, y["id"])
            x["needs"]["loneliness"] = _clamp(x["needs"]["loneliness"] - 100)
        self._note(target, f'{a["name"]} said to me: "{quoted}"')
        self._note(a["id"], f'I said to {t["name"]}: "{quoted}"')
        self._said_to(a["id"], target, quoted)
        self._exchange(a, t)
        if departing:
            pass
        elif self._possessed(t):
            self._listen(a, sid)  # it spoke to a player: it stands there a while, so the player can answer it
        elif depth < cfg["max_depth"]:
            t["life"]["heard"] = {"who": a["id"], "text": quoted, "event": sid, "depth": depth,
                                  "tick": self.state["tick"]}
            # A living conversation must not pin either party through a delivery window.
            for x in (t, a):
                if not cfg.get("plan_steps") or not self._due_soon(x):
                    self._listen(x, sid)
        return sid

    def _seek_ended(self, a: dict, step: dict, ok: bool):
        """A deliberate step of a living villager has ended: where it is the seek its turn set out on and it found
        them, it gets a turn there."""
        if self._life() is None:
            return
        seek, a["life"]["seeking"] = a["life"]["seeking"], None
        if seek is not None and step.get("event") == seek["event"] and ok:
            a["life"]["arrived"] = {"who": seek["who"], "event": seek["event"], "do": seek["do"],
                                    "tick": self.state["tick"]}
