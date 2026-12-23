"""R3 (engine 120; core 2, Steering 2026-12-11 13:33Z): a reading's slots are held only where the words carry them.
A place, a day or an hour a reading fills that the line (and, for a villager's promise, its reply) doesn't carry is
dropped to unset and logged (`unsaid`); nothing a reading left unset is ever filled; and the invariant recomputes the
drop from the words, so a booking that holds a slot its words don't carry is a breach."""
import json

import pytest

from asiimov import claims, contracts, sim_twoway
from asiimov.contracts import PLAN_LATER, PLAN_NO_TIME, PLAN_NOW, plan_anchor
from asiimov.interpret import NO_PLACE, OFF_LIST, home
from asiimov.invariants import promise_violations
from asiimov.sim_twoway import tw_anchor
import test_bring as B
import test_plans as P
import test_twoway as TW


# ---- plans: the villager's promise to come (and to bring), read from the player's line and its reply

@pytest.mark.parametrize("line,says,read,held,unsaid", [
    ("Meet me in the woods tomorrow at dusk.", "Aye.", ("tomorrow", "dusk"), ("tomorrow", "dusk"), []),
    # joon's play 2: "6pm in the woods" read as a later day; the words say no later day, so it is today's dusk
    ("Meet me later. 6pm in the woods.", "I'll be there.", (PLAN_LATER, "dusk"), ("today", "dusk"), ["day"]),
    ("Come by tomorrow evening.", "Sure.", ("tomorrow", "night"), ("tomorrow", PLAN_NO_TIME), ["time"]),
    ("Come by tomorrow.", "Sure, see you at noon.", ("tomorrow", "noon"), ("tomorrow", "noon"), []),  # the reply's
    ("Come by later?", "Aye.", (PLAN_LATER, "morning"), ("today", PLAN_NO_TIME), ["day", "time"]),
    ("Come by now?", "Coming.", ("today", PLAN_NOW), ("today", PLAN_NOW), []),  # now is no clock hour: never dropped
    ("Come by?", "Aye.", ("today", PLAN_NO_TIME), ("today", PLAN_NO_TIME), []),  # unset stays unset
    ("Meet me at the plaza at 7.", "I will be there.", ("today", "dusk"), ("today", "dusk"), []),  # 7 is 7 or 19
])
def test_plan_anchor_drops_a_day_or_time_the_two_lines_dont_carry(line, says, read, held, unsaid):
    out = {"come": "yes", "where": "woods", "day": read[0], "time": read[1]}
    got, dropped = plan_anchor(out, line, says, 10)
    assert (got["day"], got["time"]) == held and dropped == unsaid
    assert (got["come"], got["where"]) == ("yes", "woods") and out["day"] == read[0]  # the reading itself untouched


def test_plan_anchor_leaves_a_reading_that_isnt_a_dict():
    assert plan_anchor("not json", "Meet me at dusk", "Aye", 10) == ("not json", [])


def test_a_later_day_the_words_dont_say_is_todays_time_at_the_place_and_says_what_it_dropped():
    # play 2's date, end to end: the reading says a later day at dusk in the woods; the words carry dusk and the woods
    sim, me, t, mind = P.planning(P.Plans("woods", "a later day at dusk", line="Meet me later. 6pm in the woods."))
    c = P.planned(sim, me, t)
    (r,) = [e for e in sim.events if e.kind == "mind_vow"]
    assert json.loads(r.mind["raw_output"])["day"] == PLAN_LATER and r.data["unsaid"] == ["day"]
    assert "unheld" not in r.data and c["place"] == "woods" and c["at"] // P.TICKS_PER_DAY == 0
    assert c["time"] == "dusk" and P.contracts.PLAN_WINDOW["dusk"][0] <= c["at"] % P.TICKS_PER_DAY


@pytest.mark.parametrize("where,line", [(None, "Come and find me tomorrow evening."),
                                        ("woods", "Meet me in the woods tomorrow evening.")])
def test_a_time_the_words_dont_carry_is_dropped_a_lost_time(where, line):
    # the reading reads the evening as night (plans' prompt says evening is dusk): the time is dropped, never moved
    sim, me, t, mind = P.planning(P.Plans(where, "tomorrow", line=line))
    mind.time = "night"
    c = P.planned(sim, me, t)
    (r,) = [e for e in sim.events if e.kind == "mind_vow"]
    assert r.data["unsaid"] == ["time"]
    if where is None:  # tomorrow with no time and no place: 67's promise, by bedtime tomorrow (G2's window)
        assert "at" not in c and "place" not in c and c["due"] == t["sleep_tick"] + P.TICKS_PER_DAY
    else:  # tomorrow at a named place with no time: words only (vow-hold's no_time)
        assert c is None and r.data["unheld"] == "no_time"


def test_tomorrow_said_by_its_day_name_is_tomorrow():
    # Review on #249 (F1): "on Day 2", said on Day 1 as the clock names it, carries tomorrow; nothing is dropped
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk", line=None))
    mind.day = "tomorrow"
    day = sim.state["tick"] // P.TICKS_PER_DAY
    mind.line = f"Meet me in the woods on Day {claims.day_number(sim.state['tick'], P.TICKS_PER_DAY) + 1} at dusk."
    c = P.planned(sim, me, t)
    (r,) = [e for e in sim.events if e.kind == "mind_vow"]
    assert "unsaid" not in r.data and c["place"] == "woods" and c["time"] == "dusk"
    assert c["at"] // P.TICKS_PER_DAY == day + 1  # at the bring-up of bce43b3 it was today's dusk, unsaid ["day"]
    assert promise_violations(sim.events, 0) == []


def test_a_day_name_counts_from_the_first_day_the_words_give(monkeypatch):
    monkeypatch.setattr(claims, "FIRST_DAY", 0)  # the engine's words once named the first day 0
    assert claims.day_number(144, 144) == 1 and contracts.day_number is claims.day_number
    assert sim_twoway.day_number is claims.day_number


def test_a_plan_booked_with_a_day_its_words_dont_carry_is_a_breach(monkeypatch):
    monkeypatch.setattr(contracts, "plan_anchor", lambda out, *a: (out, []))  # the engine's only, not the invariant's
    sim, me, t, mind = P.planning(P.Plans("woods", "tomorrow at noon", line="Meet me in the woods at noon."))
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": mind.line}])
    for _ in range(4):
        sim.step([])
    bad = promise_violations(sim.events, n)
    assert len(bad) == 1 and bad[0].endswith("a promise to come that holds a day or a time its words don't carry"), bad


def test_a_bring_reading_is_held_to_its_words_too():
    sim, me, t, mind = B.bringing(B.Brings(when="tomorrow at noon"))
    (rec,) = B.asked(sim, me, t, "Can you bring me some bread to the plaza?")
    (c,) = rec["clauses"]
    (r,) = [e for e in sim.events if e.kind == "mind_bring"]
    assert r.data["unsaid"] == ["day", "time"] and "time" not in c  # neither tomorrow nor noon was said


# ---- two-way: the player's own promise, read by interpret from the player's line alone

@pytest.mark.parametrize("text,read,unsaid", [
    ("I'll meet you in the woods at two today", dict(where="the woods", day="today", hour="14"), []),
    # the promise read's three slot misses (results/raw/interpret/promise-read/read.md)
    ("I'll come over later", dict(where=home("Rine Oakes"), day="not said", hour="not said"), ["where"]),
    ("I'll bring some food over", dict(where=home("Rine Oakes"), day="not said", hour="not said"), ["where"]),
    ("I'll bring you some food when I next see you", dict(where=NO_PLACE, day="another day", hour="not said"),
     ["day"]),
    ("I'll come to yours at dusk", dict(where=home("Rine Oakes"), day="not said", hour="18"), []),
    ("Come to my place at noon", dict(where=home("Pell Marsh"), day="not said", hour="12"), []),
    ("I'll come by later", dict(where=NO_PLACE, day="today", hour="18"), ["day", "hour"]),
    ("I'll come by the mill at two", dict(where=OFF_LIST, day="not said", hour="14"), []),  # off the list stays off
    ("I'll come by right away", dict(where=NO_PLACE, day="not said", hour="9"), []),  # now is the clock's hour
])
def test_tw_anchor_drops_a_slot_the_line_doesnt_carry(text, read, unsaid):
    full = {**TW.promise(), **read}
    held, dropped = tw_anchor(full, text, "Pell Marsh", "Rine Oakes", 9)
    assert dropped == unsaid
    for k in ("where", "day", "hour"):
        assert held[k] == (NO_PLACE if k in unsaid else full[k]), k


def test_come_over_read_as_their_home_books_a_come_with_no_place_and_logs_the_drop():
    sim, me, t = TW.pair(TW.Reader())
    sim.mind.line = TW.promise(where=home(t["name"]), day="today", hour="14")
    evs, said = TW.line(sim, t, "I'll come over at two today")
    (con,) = TW.of(evs, "contract")
    c = con.data["clauses"][0]
    assert con.data["unsaid"] == ["where"] and "place" not in c and c["tw"] == "hour"


def test_when_i_next_see_you_read_as_another_day_holds_g2s_window():
    sim, me, t = TW.pair(TW.Reader())
    sim.mind.line = TW.promise("food", day="another day", hour="not said")
    evs, said = TW.line(sim, t, "I'll bring you some food when I next see you")
    (con,) = TW.of(evs, "contract")
    assert con.data["unsaid"] == ["day"] and con.data["clauses"][0]["tw"] == "soon"


def test_a_two_way_promise_for_tomorrow_said_by_its_day_name_holds_tomorrow():
    # Review on #249 (F1): "on Day 2 at two", said on Day 1 and read tomorrow at 14, is booked tomorrow at 14
    sim, me, t = TW.pair(TW.Reader())
    sim.mind.line = TW.promise(where="the woods", day="tomorrow", hour="14")
    today = claims.day_number(sim.state["tick"], TW.TICKS_PER_DAY)
    evs, said = TW.line(sim, t, f"I'll meet you in the woods on Day {today + 1} at two")
    (con,) = TW.of(evs, "contract")
    c = con.data["clauses"][0]
    assert "unsaid" not in con.data and c["tw"] == "hour" and c["place"] == "woods"
    assert c["at"] // TW.TICKS_PER_DAY == said.tick // TW.TICKS_PER_DAY + 1
    assert c["at"] % TW.TICKS_PER_DAY == 14 * sim_twoway.HOUR_TICKS
    assert promise_violations(sim.events, 0) == []


def test_a_two_way_promise_booked_with_a_slot_its_line_doesnt_carry_is_a_breach(monkeypatch):
    monkeypatch.setattr(sim_twoway, "tw_anchor", lambda read, *a: (dict(read), []))  # the engine's only
    sim, me, t = TW.pair(TW.Reader())
    sim.mind.line = TW.promise(where=home(t["name"]), day="today", hour="14")
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": "I'll come over at two today"}])
    said = next(e for e in sim.events[n:] if e.kind == "said")
    while not any(e.kind == "mind_interpret" and e.data["line"] == said.id for e in sim.events[n:]):
        sim.step([])
    bad = promise_violations(sim.events, n)
    assert any("holds a slot its line doesn't carry" in b for b in bad), bad


@pytest.mark.parametrize("delay", ["two days", "48 hours", "72 hours"])
def test_future_visit_never_becomes_a_walk_right_now(delay):
    line = f"Meet me in the woods in {delay}."
    sim, me, t, _ = P.planning(P.Plans("woods", "a later day", line=line))
    assert P.planned(sim, me, t) is None
    reading, = (e for e in sim.events if e.kind == "mind_vow")
    assert reading.data["unheld"] == "later_day"


def test_relative_hours_keep_the_day_across_midnight():
    for now in range(24):
        for delay in (1, 4, 12, 23, 24, 36, 48, 72):
            days, hour = divmod(now + delay, 24)
            day = ("today", "tomorrow", "day after tomorrow", "another day")[days]
            read = dict(where=NO_PLACE, day=day, hour=str(hour))
            assert tw_anchor(read, f"I'll visit in {delay} hours", "A", "B", now) == (read, [])
