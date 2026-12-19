"""two-way, step 1 (plan/interpret-design.md, "What the engine books"; Steering 2026-12-11 06:22Z, point 3): the engine
side of the player's own word, at clock hours. Behind the talk key `twoway` (off by default, outside --sandbox; it
needs `interpret` and the `contracts` stake), a reading of a line the player's body said to a villager that is sure the
line promises, on the speaker's own word, to come or to bring a good (interpret: act `promises`, by `speaker`)
opens a contract the body owes that villager.

Step 2 (talk.sayback, off): read the player's line in the typed round. The engine echoes a promise, a proposed
meeting (both go), or a visit (the listener goes). Only a typed yes to that ask can book it, exactly as heard.
With acts too, a request for a future delivery goes to the villager's private decision instead. Only its yes
books the villager's word. The answer that follows can word that choice but cannot change it.

The engine resolves every slot and checks it against the world:
- the place: a place of the map or either of the two homes, or none named (then it is kept with the villager,
  wherever they are);
- the day: the day word the line says, or, for a bare clock time, its next occurrence (interpret.resolve_day), at
  most the stake's `max_days` on;
- the window it holds: a clock hour holds that hour (`at` to `at` + PLAN_WAIT), in the doer's waking day and, for a
  visit with no place, the villager's; a day with no hour holds that day's waking hours; neither holds G2's window, by
  the doer's bedtime tomorrow.
A come is kept only by being there within its window: at the place, or beside the villager, awake (Contracts.
_contracts_due); an early walk-up is not a kept word. A promise to bring is kept by the player's `settle`, as any word
of its own; one to bring to a place that the body waits out there with the goods, the other never coming, is no fault
of the body's: owed past its hour (`missed`, why "alone", as plans-2b's), handed over when the two next meet, while if
the other came and nothing was handed over by the hour's end it is broken. A slot the world can't hold books nothing,
and is never dropped silently: an `unheld` event says why, and the villager's answers to the body within the hour say
so in their tail (TW_UNHELD), so it can answer in its own words. The same promise said again books nothing new. Nor
does a reading that lands once the hold its line was said under is over (the player let the body go, or took another,
in the two ticks): `unheld`, why `released`, never said, as no act of a hold goes on after its release (the release
fault, 109). The reading of a player's line waits for its reply at its landing tick, as G2's vow reading does
(Interpret._interp_fly): a slow server holds that tick, and never loses the player's word to `late`.
"""
import re

from .contracts import COUNTS, Contracts, PLAN_PLACES, PLAN_WAIT, due_said, due_words
from .facts import Between, comes_owed, unheld_within
from .interpret import (DEAL_ACTS, GOODS as TW_GOODS, NO_PLACE, OFF_LIST, PLACE_WORDS, home, reciprocal_meeting,
                        resolve_day)
from .lexicon import accepts, day_carried, home_carried, hours_carried, named_day_rel, place_carried
from .claims import day_number
from .sim_base import ASK_WAIT_TICKS, TICKS_PER_DAY
from .sim_talk import LINE_ATTEMPTS, is_price_inquiry, is_trade_payment

TW_WINDOWS = ("hour", "day", "soon")  # a clause's window: a clock hour, a day's waking hours, or G2's
TW_DAYS = {"today": 0, "tomorrow": 1, "day after tomorrow": 2}
TW_WHY = {"unsure": None, "terms": None, "shape": None, "request": None, "busy": None, "duplicate": None,
          "repayment": None,
          "place": "the place they named isn't one in the village",
          "day": "that day is too far off to hold them to",
          "past": "that hour has already passed",
          "late": "it is too late in the day for it",
          "asleep": "they are asleep at that hour",
          "away": "you are asleep at that hour",
          "count": "it is more than anyone can be held to",
          "goods": None,  # a good no promise holds yet: logged, never said (nothing in the world says why)
          "released": None}  # the hold the line was said under ended before its reading landed: logged, never said
# (no one holds the body to be told; the release fault, 109: nothing a hold's act starts goes on after its release)
# Engine 154: "mixed" (TW_MIXED_WHY, tw_mixed) is an `unheld` reason too, logged and never in a tail, kept out of TW_WHY:
# TW_WHY is also the declarations' slot vocabulary (invariants' D7 `slot:` refusals), and no slot ever solves to mixed.
TW_MIXED_WHY = "mixed"
TW_UNHELD = (" That visit or promise with {who} holds nothing ({why}); do not agree or promise to meet "
             "or bring anything.")
_UNHELD_SLOT = (" No promise or meeting holds from that line; tell them plainly you cannot hold them to it, "
                "and do not accept it or say you expect or will wait for it. Nothing was booked or recorded from it.")
# Engine 154 (playtest p3 t92, t106): unheld turns answered "I'll think about the wood and food deal." and "I'll expect
# that remedy by bedtime tomorrow, then." Notes that hold nothing now say so outright and forbid expecting it or putting
# it off; every phrase earlier engines assert on stays.
_NOT_BOOKED = (" Nothing was booked or recorded: never say you will expect it, look forward to it, or count on it,"
               " and do not say you will think it over or decide later; if they want a promise or deal, they must"
               " say it plainly again.")
# Engine 156 (P0-1; plan 02 F4: the minds said "Please, say one thing at a time." because the note told them to, and the
# fallbacks said it too): a note scripts no words. "request" and "mixed" end by asking the villager to say, in its own
# words, what it would need to go ahead; nothing in them is a line to repeat. conftest's `no_engine_156` sets 155's
# words back, item by item, on these very dicts (UNHELD_ANSWER, UNHELD_SAY), so a test holding them reads what is in force.
UNHELD_ASK = (" Say in your own words what you'd need to know to go ahead (which thing, what price, when). Don't accept,"
              " thank, or promise anything for it.")
UNHELD_ANSWER = {
    "request": " That request or trade cannot be settled from those words alone; nothing changes hands and no deal or promise was made. You did NOT hand over any food, coin, or goods (regardless of anything said earlier): say plainly that nothing changed hands, and do not claim a trade or handover happened, or say you are handing anything over, lending, or agreeing to a deal." + UNHELD_ASK,
    "goods": " No promise for that item was recorded; nothing changes hands and do not promise to bring it.",
    "terms": " No visit or meeting was scheduled from that line; do not agree to meet, promise to come, or claim a meeting is set.",
    "unsure": " Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made. You did NOT hand over any food, coin, or goods: tell them nothing is set yet, and do not accept a promise, say you will wait for it, or say you are handing anything over, lending, or agreeing to a deal." + _NOT_BOOKED,
    "shape": (
        " Nothing binding was recorded from that line; nothing changes hands and no deal or promise was made."
        " Tell them plainly nothing is set yet: do not agree to a trade, accept a promise, say you will wait for it,"
        " or hand anything over; settle priced trades now in person, or state a simple delivery or meeting with a clear time and place."
    ) + _NOT_BOOKED,
    # Engine 154 (playtest p1 t94): "Want to meet at the plaza tomorrow morning at 9? I will bring you 2 food" read only
    # the meeting, so the goods half was silently dropped and the answer thanked them for it. Neither half is held.
    "mixed": (
        " That line asked for, offered or promised two different things in one breath; nothing was booked or recorded"
        " from it, neither of them, and nothing changed hands for it: you did NOT hand over, sell, buy or trade"
        " anything, and no deal was made. Tell them plainly nothing is set yet and nothing has changed hands: do not"
        " agree to either, quote a price, thank them for anything, or say you will expect it."
    ) + UNHELD_ASK,
    "busy": " Nothing could be booked or agreed right now; nothing changes hands and no deal or new promise was made. Do not agree to a trade, accept a future promise, say you will wait for it, or say you are handing anything over.",
    "repayment": " No new promise was recorded from that line; nothing changed hands. Do not claim a debt was paid, or agree to a new deal or promise.",
    "duplicate": " That promise already stands between you; no new promise was added.",
    "place": _UNHELD_SLOT,
    "day": _UNHELD_SLOT,
    "past": _UNHELD_SLOT,
    "late": _UNHELD_SLOT,
    "asleep": _UNHELD_SLOT,
    "away": _UNHELD_SLOT,
    "count": _UNHELD_SLOT,
}
HOUR_TICKS = TICKS_PER_DAY // 24
# Engine 154 (playtest p3 t99-105): a say-back ask stood only ASK_WAIT_TICKS (one game hour), and the player's typed
# "Yes. I promise to bring you 1 remedy by bedtime tomorrow." landed on the tick it expired. It now stands two game
# hours, still capped by the clause's own due tick, and still closes at once when the two part or either sleeps
# (_tw_due). The villager stands waiting for it only the first ASK_WAIT_TICKS (Talk._awaits_reply, _halt): after that
# it goes on with its day, and a yes still counts while the two remain together. A seam: patch it back to
# ASK_WAIT_TICKS for 153's window (invariants read it through sayback_until).
SAYBACK_WAIT_TICKS = 2 * HOUR_TICKS
# Engine 154 (review of round 12): a line that held nothing is never relayed, on any later turn either
# (TwoWay._tw_relays_unheld). A reply whose `tell` names someone for such a line takes nothing on and says why in its
# `tell_no`, as any tell the engine refuses (Claims._tell_no's reasons): no tell, relay, claim delivery or note follows.
TW_RELAY_NO = "unheld"
# Engine 154 (playtest p1 t94; reviews of rounds 2 and 3): "Want to meet at the plaza tomorrow morning at 9? I will
# bring you 2 food for your family." was read as the meeting alone, and the goods half was silently dropped. A line
# that promises, proposes, offers or asks for a second, different thing besides the one its reading describes holds
# neither (unheld "mixed"), whichever half was read. That is the reading's own typed field (interpret.ALSO: `also`
# "more"), never a reading of the words by the engine: no list of words caught every such line, nor spared every other
# one. Say-back worlds only (talk.sayback, the product's): a legacy reading (sayback 0) has no `also`, so a world
# without say-back keeps 153's rule for such a line by design (its own promise is booked as read). The engine
# (TwoWay._tw_land, before any draft, so no route books either half: a sayback ask or its confirmation, a declared
# come, a delivery decision) and invariants (_tw_mixed) read only tw_mixed. The seam is interpret.ALSO (None for 153).
#
# Review of round 5: a two-part line that sells, trades, asks or hands over now ("I'll sell you 2 wood for 4 coin now.
# I'll bring you 1 food tomorrow at noon.") still executed its first half: a quote, and 2 wood moved for 4 coin on the
# yes. Every sure act that can move goods or book anything (TW_MIXED_ACTS) holds neither half when its line says more:
# in a world with acts (unified), TwoWay._tw_land makes it unheld "mixed" before any immediate dispatch (Interpret.
# _interp_act's gift, ask, sale, buy and trade paths, a price inquiry, a trade payment), so nothing changes hands and
# nothing is booked. Without acts a reading dispatches nothing but a draft (its gifts are the `hands` reader's), so only
# a promise or a proposal reaches the check there. Chat, tells and answers are never mixed.
TW_DRAFTS = ("promises", "proposes")  # the acts a two-way line drafts from (tw_draft); a mixed line drafts neither half
TW_MIXED_ACTS = (*TW_DRAFTS, "asks", "gives", *DEAL_ACTS)  # every act a reading books or moves goods by
# Engine 155 (Track A, live playtest 20261217T034545Z-4b00eb30e33ace84): seams, each patchable back to 154 (conftest's
# `no_engine_155`; invariants read each through this module, so one patch moves the engine and its checks together).
# UNHELD_USE_MIND_SAYS: an answer to a line that held nothing speaks the villager's own words (Talk._reply's cleaned
# `says`); only an empty or failed one falls back to the engine's line (UNHELD_SAY, `held` "unheld"). Every ledger guard
# stays: the turn's note (UNHELD_ANSWER), no fresh or changed aim, no agenda, no vow, bring reading or relay.
UNHELD_USE_MIND_SAYS = True
# CONTEXT_RELAY: a line that asks the listener to pass something on to someone it names, or refers to by "him", "her"
# or "them" right after the listener's own reply named them (Claims._line_people), is a relay request, never a promise
# held to the two-way ledger: TwoWay._tw_land sends it to the answer's `tell` instead of unheld "shape".
CONTEXT_RELAY = True
# SAYBACK_CHIP_OK: a standing say-back ask may be answered with the `agree` / `decline` chip as well as in words
# (Talk._answer, TwoWay._tw_finish); with it off, a chip is refused "answer in words" (154).
SAYBACK_CHIP_OK = True
# Engine 156 (P0-1, honest unheld replies; blind playtest p1#871 "I'll take that. 4 coin and 1 food for the hoe sounds
# fair." on a line that held nothing): every reply on a turn that answers such a line carries `held` "unheld", its own
# words too, so a client can say nothing was agreed; a reply whose own words accept or hand over something
# (lexicon.ACCEPTS) is said in the engine's line instead, with `guard` "accept"; and that line names the one good a
# request or a mixed line asked of the listener, at its price (UNHELD_SELLS). A seam: False for 155 (own words with no
# `held`, said as they are; the engine's lines without a price). Invariants read it through this module.
UNHELD_HONEST = True
TW_RELAY_WHAT = ("visit", "meeting")  # what a relay request to come reads as (CONTEXT_RELAY)


def tw_mixed(read: dict | None) -> bool:
    """Engine 154: whether a reading `read` (a `mind_interpret` event's `read`) is of a line that holds neither of its
    two things: sure, an act that books or moves anything (TW_MIXED_ACTS), whose line also asks, offers, promises or
    hands over something more (its `also`, interpret.ALSO read at call time: always False with the seam off, whatever a
    log's reading carries)."""
    from . import interpret
    return bool(interpret.ALSO is not None and isinstance(read, dict) and read.get(interpret.ALSO_FIELD) == "more"
                and read.get("sure") == "clear" and read.get("act") in TW_MIXED_ACTS)


REPAYMENT = re.compile(r"\b(?:repay(?:ing)?|pay(?:ing)?\s+(?:\w+\s+){0,3}back|i\s+(?:owe|borrowed)|settle\s+up)\b", re.I)
REVERSE_ASK = re.compile(r"^\s*(?:(?:can|could|will|would)\s+(?:you|u)\s+)?(?:please\s+)?"
                         r"(?:bring|give|lend|send|pass|drop|spare)\s+(?:me|us)\b", re.I)
# Engine 154 (playtest p3 t92, t106, t118; p1 t94; review of round 2): a note cannot make a reply true, and no list of
# affirming words catches every one ("Tomorrow at nine works for me. It's booked."). On every turn that answers a line
# that held nothing (TwoWay._tw_unheld_turn) the reply's words are the engine's, by the reason the villager was told
# (UNHELD_ANSWER's note, or BRING_UNHELD's for a delivery request), and its reply event carries `held: "unheld"`; the
# mind's own words stay verbatim only in its mind event. Every reason that reaches an occasion is said: each of TW_WHY
# but "released" (no hold is left to be told; _tw_unheld attaches none), "goods" included (its note is said, though no
# tail names why), and TW_MIXED_WHY. "bring" is the request for a delivery that held nothing (tw_unheld_bring),
# whatever its reason, as its note is one. Each line says only what is true (nothing was booked, nothing changed
# hands) and what to say instead.
#
# Review of round 3: each line is true for every cause of its reason, whoever would have been held and whichever of
# the two would be the doer. "duplicate": the same clause already stands between the two, either one's (an open clause
# of _between). "place": none named for a meeting, one off the list, one not on this map, or one the words don't carry.
# "terms": a day or hour the words don't carry, or a meeting with neither. "asleep" / "away": by the hour, the doer or
# the other can't be up and there; by the day, too short a waking span the two share. "goods": a thing no promise holds
# (something else, nothing), the player's own or the villager's to bring. "bring": any reason, on a delivery request.
#
# Review of round 4: the engine's reckoning of a waking span is an estimate (tw_span: the latest wake, the earliest
# bed), so "asleep" / "away" never claim anyone will be asleep (both stayed up past a refused 23:00): they say only that
# nothing can be set for that time, true by the hour (tw_slots' _awake, either party, a proposal's swap) and by the day
# (a shared span too short). "day": a day past the contract window or "another day" (later, or none the clock can
# name), so never "too far off". "count": "all" (no plain number) or more than a clause may hold (max_<good>), the
# player's or the villager's. "past": an hour named for today whose window is over. "late": a day named today, no hour,
# whose waking span left is too short. Every line is tabled against each of its causes in the tests.
#
# Review of round 5: "mixed" is said for a sale, buy, trade, ask or gift too, so it says nothing changed hands for that
# line (none of its halves is dispatched; a chip's earlier gift is no part of it) and claims no meeting either way.
UNHELD_FOLLOW = "I don't follow. What are you offering, and for what?"  # Engine 156 (P0-1): in character, no script
UNHELD_SAY = {
    "": UNHELD_FOLLOW,
    "unsure": UNHELD_FOLLOW,
    "terms": "Nothing's set between us from that. Name the day, the hour and the place plainly.",
    "shape": "Nothing's set between us from that. Tell me plainly what you'll bring or where we'll meet, and when.",
    "mixed": UNHELD_FOLLOW,
    "request": UNHELD_FOLLOW,
    "busy": "I can't settle anything new just now, so nothing's set from that.",
    "duplicate": "That's already promised between us; nothing new is set.",
    "repayment": "No new promise is set from that, and nothing has changed hands.",
    "goods": "Nothing's set between us from that; it isn't something anyone can be held to.",
    "place": "Nothing's set between us from that; it needs a place in the village we both know.",
    "day": "Nothing's set between us from that; it can't be set for that day.",
    "past": "Nothing's set between us from that; that hour has already passed.",
    "late": "Nothing's set between us from that; it's too late in the day for it.",
    "asleep": "Nothing's set between us from that; it can't be set for that time.",
    "away": "Nothing's set between us from that; it can't be set for that time.",
    "count": "Nothing's set between us from that; it needs a plain number, no more than can be promised.",
    "bring": "I'm not promising anything from that, and nothing has changed hands.",
}
# Engine 156 (P0-1): a request or a mixed line that names one good the listener makes is answered with what the ledger
# says of it, its price now (Economy._good_price): "I sell the hoe for 5 coin." (tw_unheld_line, unheld_sells)
UNHELD_SELLS = "I sell the {good} for {price} coin."
UNHELD_PRICED = ("request", TW_MIXED_WHY)


def sayback_until(due: int, now: int) -> int:
    """The tick a say-back ask asked at `now` for a clause due at `due` stands until (SAYBACK_WAIT_TICKS)."""
    return min(due, now + SAYBACK_WAIT_TICKS)


def tw_answer_shape(read: dict) -> bool:
    """Whether a reading's `answer` alone makes its line no promise ("shape"). Engine 154 (playtest p3 t105): a sure,
    complete promise of the speaker's own (to come, or to bring a good) that opens with a yes ("Yes. I promise to bring
    you 1 remedy by bedtime tomorrow.") is still that promise. A yes to a standing say-back ask never reaches here: a
    line said to a villager whose ask stands is read only as that ask's answer (Interpret._interp_line), and one that
    lands while an ask stands is "busy" (_tw_land), so this yes answers nothing the engine holds. A seam: patch it to
    `lambda read: read["answer"] != "none"` for 153's rule. Only a "yes" is exempt: an own promise read with answer
    "no" or "neither" also refuses or hedges something, and stays shape."""
    return read["answer"] != "none" and not (
        read["answer"] == "yes" and read["act"] == "promises" and read["by"] == "speaker"
        and read["what"] != "meeting" and read["sure"] == "clear")


def tw_unheld_say(why: str) -> str:
    """The engine's words for an answer to a line that held nothing (UNHELD_SAY), by what the villager was told: "bring"
    for a request for a delivery that held nothing (tw_unheld_bring), else the `unheld` event's reason."""
    return UNHELD_SAY.get(why, UNHELD_SAY[""])


def unheld_sells(read, made) -> str | None:
    """Engine 156 (P0-1): the one good a reading (`read`, a `mind_interpret`'s `read`) names that the listener makes
    (`made`, the goods of its trade), in its `what` or `back_what`; None for none or for two."""
    if not isinstance(read, dict):
        return None
    named = {g for g in (read.get("what"), read.get("back_what")) if isinstance(g, str) and g in made}
    return min(named) if len(named) == 1 else None


def tw_unheld_line(why: str, good: str | None = None, price: int | None = None) -> str:
    """Engine 156 (P0-1): the engine's line for an answer to a line that held nothing: tw_unheld_say's, but for a request
    or a mixed line naming one good the listener makes (`good`, unheld_sells), what it sells it for (UNHELD_SELLS, at
    `price`). tw_unheld_say's alone with the seam off (UNHELD_HONEST)."""
    if UNHELD_HONEST and good is not None and price is not None and why in UNHELD_PRICED:
        from .goods import GOODS
        return UNHELD_SELLS.format(good=GOODS[good]["words"]["one"][2:], price=price)
    return tw_unheld_say(why)


def tw_unheld_bring(reading: dict) -> bool:
    """Whether a line whose reading's mind event data is `reading` holds nothing as a request for a delivery
    (TwoWay._tw_unheld marks its occasion `bring` "unheld", and its answer is told BRING_UNHELD): a unified reading of
    a proposal that the listener bring a good."""
    rd = reading.get("read") or {}
    return "act" in reading and rd.get("act") == "proposes" and rd.get("by") == "listener" and rd.get("what") in TW_GOODS


def tw_attaches(talk: dict, reading: dict) -> bool:
    """Whether a line that held nothing (any reason but "released") marks the listener's occasion for it, so the answer
    cites the `unheld` event, is told why, opens no fresh aim and is said in the engine's words. Engine 154 (review of
    round 2): in every say-back world, the reading's unified `act` or not (talk sayback 1, acts 0 said a mind's "Yes,
    I'll be there." to a line that held nothing). There the reading lands in the line's own commit, before the listener
    can answer (Interpret._interp_file), so the answer to that line always cites it (invariants re-derive this). A seam:
    `lambda talk, reading: "act" in reading` for 153 (only a unified reading did)."""
    return "act" in reading or bool(talk.get("sayback"))


def tw_anchor(read: dict, text: str, speaker: str, listener: str, hour_now: int, day_now: int | None = None) -> tuple:
    """R3 (core 2, slots anchored in the words; Steering 2026-12-11 13:33Z): a reading's slots as two-way holds them,
    and those it dropped (`unsaid`). A place, a day or an hour that the line `text` doesn't carry (asiimov/lexicon)
    falls to unset, "not said": no place is kept with the other person wherever they are, and no day or hour widens
    the window to the day's waking hours or to G2's. Only ever a veto: nothing a reading left unset is filled, and a
    place not on the list stays one (it holds nothing). `speaker`, `listener`: the two names, whose homes the
    reading may name; `hour_now`: the clock's hour as the line was said, for "now"; `day_now`: its day as the clock
    names it, for "on Day 2"."""
    held, unsaid, where = dict(read), [], read["where"]
    key = next((k for k, v in PLACE_WORDS.items() if v == where), None)
    if (key is not None and not place_carried(key, text)) \
            or (where == home(speaker) and not home_carried("speaker", text, speaker)) \
            or (where == home(listener) and where != home(speaker) and not home_carried("listener", text, listener)):
        held["where"] = NO_PLACE
        unsaid.append("where")
    if read["day"] == "another day":
        rel = named_day_rel(text, day_now)
        if rel is not None:
            held["day"] = rel
    if held["day"] != NO_PLACE and not day_carried(held["day"], text, day_now):
        held["day"] = NO_PLACE
        unsaid.append("day")
    if read["hour"] != NO_PLACE and int(read["hour"]) not in hours_carried(text, hour_now):
        held["hour"] = NO_PLACE
        unsaid.append("hour")
    return held, unsaid


def _bed_for(a: dict, now: int, free_id: int | None = None) -> int | None:
    """`a`'s bedtime for `now`, advancing a free-held body's past bedtime by whole days (as Sim._bed_tick)."""
    bed = a["sleep_tick"]
    if bed is not None and free_id is not None and a.get("id") == free_id and bed <= now:
        bed += ((now - bed) // TICKS_PER_DAY + 1) * TICKS_PER_DAY
    return bed


def tw_slots(o: dict, w: dict, read: dict, filed: int, now: int, places: dict, max_days: int, meeting=False,
             free_id: int | None = None):
    """The promise's place, window start, due tick and window kind as the world holds them, or why it can't
    (a key of TW_WHY). `filed`: the tick the line was said, whose day and hour the line's words count from."""
    where, place = read["where"], None
    if where == OFF_LIST or (meeting and where == NO_PLACE):
        return "place"
    if where != NO_PLACE:
        named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
        named.update({home(o["name"]): o["home"], home(w["name"]): w["home"]})
        place = named.get(where)
        if place is None or place not in places:
            return "place"
    day = resolve_day(read["day"], read["hour"], (filed % TICKS_PER_DAY) // HOUR_TICKS)
    if day == "another day" or TW_DAYS.get(day, 0) > max_days:
        return "day"
    today = filed // TICKS_PER_DAY
    if read["hour"] != NO_PLACE:  # a clock hour: that hour, kept only within it
        at = (today + TW_DAYS[day]) * TICKS_PER_DAY + int(read["hour"]) * HOUR_TICKS
        if at + PLAN_WAIT <= now:
            return "past"
        if not _awake(o, at, place, now, places, free_id=free_id):
            return "asleep"
        if (meeting or place is None) and not _awake(w, at, place, now, places, free_id=free_id):
            return "away"
        return place, at, at + PLAN_WAIT, "hour"
    if day != NO_PLACE:  # a day with no hour: its waking hours, there (Steering 2026-12-11 06:22Z, rule 3)
        lo, hi = tw_span(o, today + TW_DAYS[day], place, now, places, free_id=free_id)
        if meeting or place is None:
            wl, wh = tw_span(w, today + TW_DAYS[day], place, now, places, free_id=free_id)
            lo, hi = max(lo, wl), min(hi, wh)
        if hi - lo < PLAN_WAIT:
            return "late" if TW_DAYS[day] == 0 else "asleep"
        return place, lo, hi, "day"
    if meeting:
        return "terms"
    # no day and no hour: G2's window, by the doer's bedtime tomorrow (contracts._vow_made)
    bed = _bed_for(o, now, free_id)
    due = (bed if bed is not None else now) + TICKS_PER_DAY
    while due - filed < TICKS_PER_DAY:
        due += TICKS_PER_DAY
    return place, now, due, "soon"


def _awake(a, at, place, now, places, free_id: int | None = None):
    if at // TICKS_PER_DAY == now // TICKS_PER_DAY:
        bed = _bed_for(a, now, free_id)
        return bed is None or at + PLAN_WAIT <= bed
    lo, hi = tw_span(a, at // TICKS_PER_DAY, place, now, places, free_id=free_id)
    return lo <= at and at + PLAN_WAIT <= hi


def tw_span(a: dict, day: int, place: str | None, now: int, places: dict, free_id: int | None = None) -> tuple[int, int]:
    """The ticks of `day` that `a` is surely up for and can be at `place` in: today, from now to its bedtime; a
    later day, as plans-1 reckons one (Contracts._plan_awake): after the latest it wakes and the walk from
    home, before the earliest it goes to bed."""
    from .sim import VILLAGE_WAKE_MIN
    from .worldmap import travel_ticks
    if day == now // TICKS_PER_DAY:
        bed = _bed_for(a, now, free_id)
        return now, (bed if not a["asleep"] and bed is not None else now)
    r = a["rhythm"]
    wake = VILLAGE_WAKE_MIN + r["chronotype_min"]
    walk = travel_ticks(places[a["home"]]["anchor"], places[place]["anchor"]) if place else 0
    up = (wake + r["jitter_max_min"]) // 10 + 2 + walk
    down = (wake - r["jitter_max_min"]) // 10 + (1440 - r["sleep_need_min"]) // 10
    return day * TICKS_PER_DAY + up, day * TICKS_PER_DAY + down


def tw_waking_hours(o: dict, w: dict, place: str | None, day_num: int, now: int, places: dict,
                    both: bool = False, free_id: int | None = None) -> list[int]:
    """Clock hours (0..23) on `day_num` that pass tw_slots for `o` (and `w` when `both` or `place is None`),
    with at least one tick left when the listener's answer lands."""
    base = day_num * TICKS_PER_DAY
    return [h for h in range(24)
            if base + h * HOUR_TICKS + PLAN_WAIT > now + 1
            and _awake(o, base + h * HOUR_TICKS, place, now, places, free_id=free_id)
            and (not (both or place is None) or _awake(w, base + h * HOUR_TICKS, place, now, places, free_id=free_id))]


def tw_sleep_clash(villager: dict, player: dict, read: dict, text: str, filed: int, now: int,
                   places: dict, why: str, meeting: bool = False, free_id: int | None = None) -> dict | None:
    """When a proposed visit/meeting hour clashes with sleep, return the asked hour/day and valid waking range,
    or None when no clock hour was anchored or no waking hour remains on that day."""
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, _ = tw_anchor(read, text, player["name"], villager["name"], hour_now, day_number(filed, TICKS_PER_DAY))
    if held["hour"] == NO_PLACE:
        return None
    where, place = held["where"], None
    if where != NO_PLACE:
        named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
        named.update({home(villager["name"]): villager["home"], home(player["name"]): player["home"]})
        place = named.get(where)
        if place is None or place not in places:
            return None
    day = resolve_day(held["day"], held["hour"], hour_now)
    if day not in TW_DAYS:
        return None
    hours = tw_waking_hours(villager, player, place, filed // TICKS_PER_DAY + TW_DAYS[day],
                            now, places, both=meeting, free_id=free_id)
    if not hours:
        return None
    return {"why": why, "day": day, "hour": int(held["hour"]), "earliest": hours[0], "latest": hours[-1]}


def tw_untimed_meeting(villager: dict, player: dict, read: dict, text: str, filed: int, now: int,
                       places: dict, free_id: int | None = None) -> dict | None:
    """When a co-visit/meeting names a valid village place without day/hour, return its place words and valid waking hours."""
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, unsaid = tw_anchor(read, text, player["name"], villager["name"], hour_now, day_number(filed, TICKS_PER_DAY))
    if unsaid or held["where"] in (NO_PLACE, OFF_LIST) or held["day"] != NO_PLACE or held["hour"] != NO_PLACE:
        return None
    named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
    named.update({home(villager["name"]): villager["home"], home(player["name"]): player["home"]})
    place = named.get(held["where"])
    if place is None or place not in places:
        return None
    today_num = filed // TICKS_PER_DAY
    hours = [h for h in tw_waking_hours(villager, player, place, today_num, now, places, both=False, free_id=free_id)
             if (today_num * TICKS_PER_DAY + h * HOUR_TICKS + PLAN_WAIT) - now >= PLAN_WAIT + 1]
    if hours:
        day = "today"
    else:
        hours = tw_waking_hours(villager, player, place, today_num + 1, now, places, both=False, free_id=free_id)
        if not hours:
            return None
        day = "tomorrow"
    return {"where": held["where"], "day": day, "now_hour": hours[0], "earliest": hours[0], "latest": hours[-1]}


def tw_clause(o, w, kind, side, slots, now, where, confirm=True):
    place, at, due, window = slots
    clause = {"by": o["id"], "to": w["id"], "kind": kind, "what": side, "due": due, "state": "open",
              "event": None, "at": at, "tw": window, **({"place": place} if place else {}),
              **({"parted": 0} if kind == "come" and place is None and at <= now else {})}
    if confirm and place == o["home"] == w["home"]:
        # Family members can share the same map key. Keep whose home the line actually named.
        clause["owner"] = o["id"] if where == home(o["name"]) else w["id"]
    return clause


def tw_draft(speaker, listener, read, text, filed, now, places, cfg, confirm, goods=COUNTS, unified=False,
             free_id: int | None = None):
    """Derive the exact clause(s) or an unheld reason from the reading and world at filing.
    A meeting uses plans-2a's order: the villager goes first and the player's half follows it."""
    what = read["what"]
    meeting = confirm and reciprocal_meeting(read)
    proposal = meeting or (read["act"] == "proposes" and read["by"] == "listener"
                           and (what == "visit" or (unified and what in TW_GOODS)))
    if confirm and (tw_answer_shape(read) or
                    (not proposal and (read["act"] != "promises" or read["by"] != "speaker" or what == "meeting")) or
                    (what in ("visit", "meeting") and read["count"] != "1")):
        return "shape", {}
    o, w = (listener, speaker) if proposal else (speaker, listener)
    if what in ("visit", "meeting"):
        kind, side = "come", {}
    elif what in TW_GOODS and what in goods:
        if read["count"] == "all" or int(read["count"]) > cfg.get("max_" + what, 3):
            return "count", {}
        kind, side = "hand", {what: int(read["count"])}
    else:
        return "goods", {}
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, unsaid = tw_anchor(read, text, speaker["name"], listener["name"],
                             hour_now, day_number(filed, TICKS_PER_DAY))
    r3 = {"unsaid": unsaid} if unsaid else {}
    # A bare clock hour ("at dusk") resolves to its next occurrence; dropping a redundant day word
    # that equals resolve_day(not said, hour, hour_now) does not shift the requested slot.
    bad_unsaid = [k for k in unsaid if not (
        k == "day" and held["hour"] != NO_PLACE and resolve_day(NO_PLACE, held["hour"], hour_now) == read["day"])]
    if proposal and bad_unsaid:
        return "place" if "where" in bad_unsaid else "terms", r3
    slots = tw_slots(o, w, held, filed, now, places, cfg["max_days"], meeting, free_id=free_id)
    if isinstance(slots, str):
        if proposal and slots in ("asleep", "away"):
            slots = "away" if slots == "asleep" else "asleep"
        return slots, r3
    clause = tw_clause(o, w, kind, side, slots, now, held["where"], confirm)
    clauses = [clause]
    if meeting:
        clauses.append({**clause, "by": w["id"], "to": o["id"], "mine": 1})
    return clauses, r3


def tw_question(clause: dict, now: int, agents: list | dict, proposal=False, meeting=False) -> str:
    """Only the resolved terms, in the same words as the ledger."""
    action = "we should meet" if meeting else "I should come and see you" if proposal else \
        "you'll " + Contracts._plan_verb(clause, "me")
    return f"Do you mean {action} {tw_x(clause, now, agents, True)}?"


class TwoWay:
    def _twoway(self) -> bool:
        return bool(self._talk_params().get("twoway")) and self._contract_params() is not None

    def _tw_span(self, a: dict, day: int, place: str | None) -> tuple[int, int]:
        return tw_span(a, day, place, self.state["tick"], self.map["places"],
                       free_id=a["id"] if self._free(a) else None)

    def _tw_land(self, v: dict, read: dict | None, rid: int, filed: int, sale: bool = False):
        talk = self._talk_params()
        confirm, unified = talk["sayback"], talk["sayback"] and talk["acts"]
        agents, line, now = self.state["agents"], v["line"], self.state["tick"]
        o, w = agents[v["speaker"]], agents[v["listener"]]
        if confirm:
            if unified:
                if self.state.get("player", {}).get("event") != self._tw_hold(line):
                    return self._tw_unheld(o, w, "released", line, rid)
                if tw_mixed(read):  # Engine 154 (review of round 5): before any immediate act, so nothing moves
                    return self._tw_unheld(o, w, TW_MIXED_WHY, line, rid)
                if is_price_inquiry(read, self.events[line].data["text"]):
                    return
                if read and read["sure"] == "clear" and read["act"] == "gives":
                    what = read.get("what", "")
                    if what not in self.events[rid].data.get("tapped", ()):
                        owes_what = bool(what and (
                            any(r["clauses"][i]["what"].get(what) for r, i in self._owed(o["id"], w["id"]))
                            or any(self._still_owed(b).get(what) for b in self._unmended(o["id"], w["id"]))
                        ))
                        if is_trade_payment(read, self.events[line].data["text"], owes_what=owes_what):
                            return self._tw_unheld(o, w, "request", line, rid)
                if read and read["sure"] == "clear" and read["act"] in ("asks", "gives", *DEAL_ACTS):
                    return self._interp_act(o, w, rid, line, sale)
            elif self._gift_line(w, line):
                return
            if read is not None and read["act"] not in (
                    ("promises", "proposes", "asks", "gives", *DEAL_ACTS) if unified else ("promises", "proposes")):
                return
            if self._asking(w, o["id"]) or self._apart(w, o) or w["asleep"] or o["asleep"]:
                return self._tw_unheld(o, w, "busy", line, rid) if unified else None
            if not read or read["sure"] == "unsure":
                return self._tw_unheld(o, w, "unsure", line, rid)
        elif not read or read["sure"] != "clear" or read["act"] != "promises" or read["by"] != "speaker" \
                or read["what"] == "nothing":
            return
        if not unified and self.state.get("player", {}).get("event") != self._tw_hold(line):
            return self._tw_unheld(o, w, "released", line, rid)
        text = self.events[line].data["text"]
        own = read["act"] == "promises" and read["by"] == "speaker"
        if own and REPAYMENT.search(text):
            return self._tw_unheld(o, w, "repayment", line, rid)
        if own and REVERSE_ASK.match(text):
            return self._tw_unheld(o, w, "request", line, rid)
        if confirm and tw_mixed(read):  # Engine 154: never half of a two-part line, either half; say-back worlds only
            # (with acts, any such reading was made unheld above, before its dispatch; here a promise or proposal)
            return self._tw_unheld(o, w, TW_MIXED_WHY, line, rid)
        if confirm and self._tw_relay_request(o, w, read, text, line):  # Engine 155: a message for someone else, not a
            return  # promise: the answer's `tell` takes it on (Claims._line_people), and nothing is unheld
        free_id = o["id"] if self._free(o) else None
        clauses, r3 = tw_draft(o, w, read, text, filed, now, self.map["places"],
                               self._contract_params(), confirm, self._counts(), unified, free_id=free_id)
        visit_proposal = ((read["act"] == "proposes" and read["by"] == "listener" and read["what"] == "visit")
                          or reciprocal_meeting(read))
        if isinstance(clauses, str):
            if talk["declare"] and visit_proposal and clauses in ("asleep", "away"):
                clash = tw_sleep_clash(w, o, read, text, filed, now, self.map["places"],
                                       clauses, reciprocal_meeting(read), free_id=free_id)
                if clash is not None:
                    occ = w["occasion"]
                    if not occ or occ.get("event") != line:
                        return self._tw_unheld(o, w, "busy", line, rid)
                    occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")},
                               interpret=rid, sleep_clash=clash)
                    return
            if talk["declare"] and reciprocal_meeting(read) and clauses == "terms":
                untimed = tw_untimed_meeting(w, o, read, text, filed, now, self.map["places"], free_id=free_id)
                if untimed is not None:
                    occ = w["occasion"]
                    if not occ or occ.get("event") != line:
                        return self._tw_unheld(o, w, "busy", line, rid)
                    occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")},
                               interpret=rid, untimed=untimed)
                    return
            return self._tw_unheld(o, w, clauses, line, rid, r3)
        keys = ("by", "kind", "what", "place", "due", "tw")
        for rec in self._between(o["id"], w["id"]):
            if any(c["state"] == "open" and all(c.get(k) == new.get(k) for k in keys)
                   for c in rec["clauses"] for new in clauses):
                if unified:
                    return self._tw_unheld(o, w, "duplicate", line, rid)
                return  # already owed
        # A changed deadline or amount must not reopen a debt. Open two-way words still count as active debt here.
        good = read["what"]
        if own and good in TW_GOODS and (
                any(r["clauses"][i]["what"].get(good) for r, i in self._owed(o["id"], w["id"])) or
                any(self._still_owed(b).get(good) for b in self._unmended(o["id"], w["id"]))):
            return self._tw_unheld(o, w, "repayment", line, rid)
        if not confirm:
            return self._tw_book(clauses, [line, rid], r3)
        clause = clauses[0]
        if talk["declare"] and clause["kind"] == "come" and clause["by"] == w["id"]:
            occ = w["occasion"]
            if not occ or occ.get("event") != line:
                return self._tw_unheld(o, w, "busy", line, rid)
            occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")}, interpret=rid)
            return
        if clause["kind"] == "hand" and clause["by"] == w["id"]:
            occ, act = w["occasion"], self.events[rid].data["act"]
            if not occ or occ.get("event") != line or not act:
                return self._tw_unheld(o, w, "busy", line, rid)
            # No immediate food limit or cached food decision applies to a promise for these exact terms.
            facts = [int(o["inv"]["food"] > 0), int(o["needs"]["hunger"] >= talk["hungry_at"])]
            data = {"with": o["id"], "move": "asks_later", "facts": facts}
            if talk["think"]:
                data["think"] = talk["think"]

            def commit(did, out):
                yes = (out or {}).get("answer") == "yes" and self.events[did].mind["finish_reason"] not in (
                    "error", "late", "length")
                occ.update(bring="yes" if yes else "no", decision=did)
                if yes and talk["declare"] and int(act["count"]) >= 2:
                    occ["draft"] = {"clause": clause, "r3": r3}
                elif yes:
                    self._tw_book(clauses, [line, rid, did], r3, proposed=1)

            if not self._act_decide(w, o, act, [line, rid], data, facts, commit, LINE_ATTEMPTS):
                return self._tw_unheld(o, w, "busy", line, rid)
            return
        question = tw_question(clause, now, agents, read["act"] == "proposes", len(clauses) == 2)
        reply = self._tw_reply(w, o, line, rid, question)
        until = sayback_until(clause["due"], now)
        terms = {"clauses": clauses} if len(clauses) == 2 else {"clause": clause}
        ask = self._emit("ask", "rule", w["id"], {"action": "sayback", "to": o["id"], "question": question,
                                                   **terms, "until": until, **r3}, [line, rid, reply])
        self.state["player"].setdefault("asks", []).append(
            {"asker": w["id"], "action": "sayback", "event": ask, "until": until})
        if self._halted(w):
            self._halt(w, ASK_WAIT_TICKS, [ask])

    def _tw_relay_request(self, o: dict, w: dict, read: dict, text: str, line: int | None = None) -> bool:
        """Engine 155 (CONTEXT_RELAY; playtest: "can you tell her to come see me tomorrow?" read as a proposal that
        someone else visit, and refused unheld "shape"): whether the line `text` the player's body `o` said to `w` is a
        message for someone else to come, which `w` may pass on: its reading proposes a visit or meeting by "someone
        else", relay is on, and the line names (or, right after `w`'s own reply named them, refers to) someone `w` may
        be asked to tell (Claims._line_people, as the answer's prompt reads it)."""
        if not (CONTEXT_RELAY and read and read["act"] == "proposes" and read["by"] == "someone else"
                and read["what"] in TW_RELAY_WHAT and self._relay() is not None):
            return False
        agents = self.state["agents"]
        view = {"present": [p for p in agents if p["id"] != w["id"] and self._near(w, p)]}
        return bool(self._line_people(w, o, text, view, before_id=line)[0])

    def _tw_reply(self, w: dict, o: dict, line: int, cause: int, question: str) -> int:
        """The engine supplies this reply, including both memories, instead of a second answer next tick."""
        reply = self._reply(w, {"who": o["id"], "event": line}, cause, {"says": question})
        if (w["occasion"] or {}).get("event") == line:
            w["occasion"] = None
        return reply

    def _tw_finish(self, q: dict, cite: list) -> int:
        """A standing question ends here. No timeout, release or nature roll can confirm it; only a typed yes, or
        (Engine 155, SAYBACK_CHIP_OK) the player's own `agree` chip to it, while the two are together and awake."""
        ask = self.events[q["event"]]
        line, rid, _ = ask.parents
        o, w = (self.state["agents"][i] for i in (ask.data["to"], ask.actor))
        answer = self.events[cite[1]] if len(cite) > 1 else None
        typed = answer is not None and answer.kind == "mind_yesno" and answer.data["ask"] == ask.id
        chip = (SAYBACK_CHIP_OK and answer is not None and answer.kind == "act" and answer.actor == o["id"]
                and answer.data.get("action") in ("agree", "decline"))
        ok = ((chip or (typed and answer.mind["finish_reason"] not in ("error", "late", "length")))
              and self.state["player"]["event"] == self._tw_hold(line) and self._near(o, w)
              and not o["asleep"] and not w["asleep"] and self.state["tick"] < ask.data["until"])
        yes = (typed and answer.data["read"] == "yes") or (chip and answer.data["action"] == "agree")
        typed = typed or chip
        if ok and yes:
            r3 = {"unsaid": ask.data["unsaid"]} if "unsaid" in ask.data else {}
            draft = ask.data["clauses"] if "clauses" in ask.data else [ask.data["clause"]]
            result = self._tw_book([dict(c) for c in draft], [line, rid, *cite], r3, confirmed=answer.id)
        else:
            closure = "declined" if ok else "expired" if self.state["tick"] >= q["until"] else "dropped"
            result = self._emit("sayback_closed", "rule", w["id"], {"why": closure}, cite)
        if typed:
            return self._receipt(o, answer.id, "agree" if yes else "decline", ok,
                                 ("said yes" if yes else "said no") if ok else "no ask",
                                 extra={"to": w["id"]}, parents=[result])
        return result

    def _tw_book(self, clauses: list, parents: list, r3: dict, **consent) -> int:
        line, rid = parents[:2]
        clause = clauses[0]
        o, w = (self.state["agents"][clause[k]] for k in ("by", "to"))
        cid = self._emit("contract", "rule", o["id"], {"parties": [o["id"], w["id"]], "with": w["id"],
                                                       "clauses": clauses, "twoway": rid, **consent,
                                                       "said": self.events[line].data["text"], **r3}, parents)
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": self.state["tick"], "parties": [o["id"], w["id"]], "clauses": clauses})
        x = self._plan_x(clause)
        if len(clauses) == 2:
            for a, b in ((o, w), (w, o)):
                self._note(a["id"], f"agreed with {b['name']} to meet {x}")
        else:
            self._note(o["id"], f"promised {w['name']} to {self._plan_verb(clause, 'them')} {x}")
            self._note(w["id"], f"{o['name']} promised to {self._plan_verb(clause, 'me')} {x}")
        return cid

    def _tw_hold(self, line: int) -> int:
        """The possess the player's line `line` was said under: its `said` cites the act, and the act its hold."""
        return self.events[self.events[line].parents[0]].parents[0]

    def _tw_unheld_turn(self, view: dict) -> bool:
        """Engine 154 (playtest p3 t106; reviews of rounds 1 and 2): whether an answer answers a line that held nothing.
        Such a turn offers no fresh intention (Sim._answer_agenda) and sets, changes or replaces none (only ends one held:
        _tw_unheld_aim); its words are the engine's (_tw_unheld_says); and nothing its reply says files a vow or a bring
        reading (Talk._reply). A line holds nothing in either of the occasion's two forms _tw_unheld writes: its `unheld`
        (a reason), or `bring` "unheld" (a request for a delivery that held nothing). Either cites the `unheld` event
        among the answer's parents (Sim's answer request); invariants resolve it from the line itself and require that. A
        seam: patch it to `lambda self, view: False` for 153 (every rule above, and invariants' checks of them, go quiet)."""
        occ = view.get("occasion") or {}
        return bool(occ.get("unheld")) or occ.get("bring") == "unheld"

    def _tw_relays_unheld(self, claim: dict | None) -> bool:
        """Engine 154 (review of round 12): whether a relay of `claim` is refused because the line it holds held nothing
        (an `unheld` event names that line, for any reason, mixed included). Such a line holds nothing, so nothing of it
        is passed on as a message either: not on its own turn (_tw_unheld_turn) and not on any later one, whoever asks
        and whoever would be told. Talk._answer_line records the refusal as an engine-refused tell (TW_RELAY_NO). The
        `unheld` events are read off the log, kept as an index built forward from the last event read, as
        Contracts._unmended's is; not world state, so resume and replay read the same. A seam: patch it to
        `lambda self, claim: False` for 153 (a later turn's reply may relay such a line again; invariants' rule goes
        quiet with it)."""
        if claim is None:
            return False
        ix = self.__dict__.get("_tw_unheld_ix")
        if ix is None or ix[0] is not self.events or ix[1] > len(self.events):
            ix = self.__dict__["_tw_unheld_ix"] = [self.events, 0, set()]
        for e in self.events[ix[1]:]:
            if e.kind == "unheld":
                ix[2].add(e.data.get("line"))
        ix[1] = len(self.events)
        return claim["origin"] in ix[2]

    def _tw_unheld_says(self, occ: dict, eid: int, says: str) -> tuple[str, dict]:
        """Engine 154 (review of round 2): the words a spoken answer is said in, and the reply data that marks the
        engine's own (`held`). On a turn that answers a line that held nothing, always the engine's line for what the
        villager was told (tw_unheld_say: "bring" for a delivery request, else the reason), whatever the mind's words
        were, empty or failed ones too; they stay verbatim in its mind event. Every other reply passes as it is.
        Engine 155 (UNHELD_USE_MIND_SAYS; playtest: 7 of 7 sharp, true refusals thrown away): the mind's own words, as
        Talk._reply cleaned them, are said where there are any, and the engine's line only where there are none."""
        ev = self.events[eid]
        if ev.kind != "mind_answer" or not self._tw_unheld_turn({"occasion": occ}):
            return says, {}
        failed = (ev.mind or {}).get("finish_reason") in ("error", "late", "length")
        told = "bring" if occ.get("bring") == "unheld" else occ["unheld"]  # what it was told (not a receipt's why)
        if UNHELD_USE_MIND_SAYS and says and not failed:  # Engine 155: the villager's own words, cleaned (Talk._reply);
            if not UNHELD_HONEST:  # the turn's guards (no aim, agenda, vow, bring reading or relay) hold all the same
                return says, {}
            if not accepts(says):  # Engine 156 (P0-1): marked all the same; a yes isn't said (lexicon.ACCEPTS)
                return says, {"held": "unheld"}
            return self._tw_unheld_line(ev.actor, occ, told), {"held": "unheld", "guard": "accept"}
        return self._tw_unheld_line(ev.actor, occ, told), {"held": "unheld"}

    def _tw_unheld_line(self, aid: int, occ: dict, why: str) -> str:
        """Engine 156 (P0-1): the engine's line for villager `aid`'s answer to a line that held nothing (tw_unheld_line):
        for a request or a mixed line, the one good its reading names that `aid` makes, at its price now. The reading is
        the `unheld` event's second parent (TwoWay._tw_unheld)."""
        uid = occ.get("unheld_event") if why != "bring" else occ.get("decision")
        u = self.events[uid] if type(uid) is int and 0 <= uid < len(self.events) else None
        read = (self.events[u.parents[1]].data.get("read") if u is not None and u.kind == "unheld"
                and len(u.parents) == 2 else None)
        good = unheld_sells(read, self._goods_made(self.state["agents"][aid]["role"])) if self._goods() else None
        return tw_unheld_line(why, good, self._good_price(good) if good is not None else None)

    def _tw_unheld_aim(self, occ: dict, text):
        """Engine 154 (review of round 2): the aim an answer may write. On a turn that answers a line that held nothing,
        only the end of one held ("done" / "drop", sim_living.AIM_END): never a new one, and never one changed or replaced
        (an established aim ended "changed" for "meet them tomorrow at the plaza" after a refused meeting). Any other turn
        writes what it says. None writes nothing (Living._aim_reply)."""
        from .sim_living import AIM_END
        if not self._tw_unheld_turn({"occasion": occ}):
            return text
        return text if isinstance(text, str) and AIM_END.match(" ".join(text.split())) else None  # lint: allow speech -- an aim's own end words

    def _tw_unheld(self, o: dict, w: dict, why: str, line: int, rid: int, r3: dict | None = None):
        """The promise holds nothing, and the log says why. One the villager can be told of is said in its answers
        to the body for the hour after (_tw_unheld_said). `r3`: what R3 dropped from the reading, as on a contract.
        The listener's occasion for the line is marked (tw_unheld_bring, tw_attaches), and its answer cites `eid`."""
        eid = self._emit("unheld", "rule", o["id"], {"to": w["id"], "why": why, "line": line, **(r3 or {})}, [line, rid])
        reading = self.events[rid].data
        if tw_unheld_bring(reading):
            if (w["occasion"] or {}).get("event") == line:
                w["occasion"].update(bring="unheld", decision=eid)
            return
        if why != "released" and tw_attaches(self._talk_params(), reading) and (w["occasion"] or {}).get("event") == line:
            w["occasion"].update(unheld=why, unheld_event=eid)
        if TW_WHY.get(why):  # (TW_MIXED_WHY is no key of TW_WHY: never said in a tail)
            held = self.state.setdefault("contracts", {"open": []}).setdefault("unheld", [])
            held.append({"by": o["id"], "to": w["id"], "why": why, "tick": self.state["tick"], "event": eid})

    def _tw_unheld_said(self, f: Between, a: dict, sp: dict) -> list[str]:
        """The tail's lines for `sp`'s promises to `a` that held nothing, within the hour."""
        return [TW_UNHELD.format(who=sp["name"], why=TW_WHY[u.why]).strip()
                for u in unheld_within(f, sp["id"], a["id"], PLAN_WAIT)]

    def _tw_due(self):
        """Close separated drafts and forget unheld notices after an hour."""
        player = self.state.get("player", {})
        for q in list(player.get("asks", [])):
            if q["action"] == "sayback":
                a, b = (self.state["agents"][i] for i in (player["agent"], q["asker"]))
                if a["asleep"] or b["asleep"] or not self._near(a, b):
                    self._settle_ask(q, None)
        held = self.state.get("contracts", {}).get("unheld")
        if held:
            keep = [u for u in held if self.state["tick"] - u["tick"] <= PLAN_WAIT]
            if keep:
                self.state["contracts"]["unheld"] = keep
            else:
                del self.state["contracts"]["unheld"]

    def _tw_comes(self, f: Between, by: dict, to: dict) -> list[str]:
        """The tail's lines for the comes `by` owes `to` on its own word: "X promised to come and see you at 15:00
        tomorrow." (A promise to bring is said as what is owed: Contracts._owed_said.)"""
        return [f"{by['name']} promised to {self._plan_verb(c.terms, 'you')} {self._plan_x(c.terms, True)}."
                for c in comes_owed(f, by["id"], to["id"]) if c.tw]

    def _tw_x(self, c: dict, said: bool) -> str:
        """A two-way clause's place and window in words (tw_x)."""
        return tw_x(c, self.state["tick"], self.state["agents"], said)


def tw_x(c: dict, now: int, agents: list | dict | None, said: bool) -> str:
    """A two-way clause's place and window in words at tick `now`: "at the market at 15:00 tomorrow", "at Rine's home
    on Day 3", "by bedtime tomorrow". Contracts.plan_x words every two-way clause through this, a core memory's
    outcome (memory.core_outcome) too."""
    from .claims import day_name
    place = PLAN_PLACES.get(c.get("place"))
    if place is None and c.get("place") is not None and agents is not None:
        owner = agents[c["owner"]] if "owner" in c else next(
            (agents[i] for i in (c["to"], c["by"]) if agents[i]["home"] == c["place"]), None)
        place = f"at {home(owner['name'])}" if owner is not None else None
    if c["tw"] == "soon":
        when = due_said(c["due"], now, TICKS_PER_DAY) if said else due_words(c["due"], TICKS_PER_DAY)
    else:
        days = c["at"] // TICKS_PER_DAY - now // TICKS_PER_DAY
        day = "today" if said and days == 0 else "tomorrow" if said and days == 1 \
            else f"on {day_name(c['at'], TICKS_PER_DAY)}"
        when = f"at {(c['at'] % TICKS_PER_DAY) // HOUR_TICKS:02d}:00 {day}" if c["tw"] == "hour" else day
    return " ".join(x for x in (place, when) if x)
