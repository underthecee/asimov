"""R4, say it back (core 2; Steering 2026-12-11 14:49Z, plan/three-cores-steering.md "R4"): when a reading books a
villager's promise to the player, the villager says it back in one engine-written line, said as speech (a part of
the day, never a clock), while the two are still face to face and before either has said another line. The line is
noted in both memories as a reply is, the player sees it, and the invariant re-derives it from the log."""
import dataclasses
import re

import pytest

from asiimov import inhabitant
from asiimov.contracts import PLAN_PLACES, SAYBACK_PART, SAYBACK_TURN, sayback_says
from asiimov.invariants import living_violations, promise_violations, sayback_violations, voice_violations
from asiimov.sim import TICKS_PER_DAY
import test_bring as B
import test_plans as P

D = TICKS_PER_DAY
CLOCK = re.compile(r"\d{1,2}[:.]\d\d|\b\d{1,2}\s*(am|pm)\b", re.I)


# ---- the line ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("c,line", [
    ({"kind": "come", "what": {}, "due": D + 130}, "Then I'll come and find you by bedtime tomorrow."),
    ({"kind": "come", "what": {}, "due": 130}, "Then I'll come and find you by bedtime today."),
    ({"kind": "come", "what": {}, "due": 2 * D + 108}, "Then I'll come and find you by dusk the day after tomorrow."),
    ({"kind": "come", "what": {}, "due": 3 * D + 130}, "Then I'll come and find you by bedtime on Day 4."),
    ({"kind": "come", "what": {}, "at": 108, "time": "dusk", "place": "plaza", "due": 114},
     "Then I'll meet you at the plaza at dusk today."),
    ({"kind": "come", "what": {}, "at": D + 48, "time": "morning", "place": "woods", "due": D + 54},
     "Then I'll meet you in the woods tomorrow morning."),
    ({"kind": "come", "what": {}, "at": 120, "time": "night", "due": 126}, "Then I'll come and find you tonight."),
    ({"kind": "come", "what": {}, "at": D + 72, "time": "noon", "due": D + 78},
     "Then I'll come and find you at noon tomorrow."),
    ({"kind": "come", "what": {}, "at": 84, "place": "market", "due": 90},  # a place with no time: gone to at once
     "Then I'll meet you at the market right away."),
    ({"kind": "hand", "what": {"food": 1}, "due": D + 108}, "Then I'll bring you 1 food by dusk tomorrow."),
    ({"kind": "hand", "what": {"coin": 2}, "at": 90, "time": "afternoon", "place": "field", "due": 96},
     "Then I'll bring you 2 coin at the field this afternoon."),
])
def test_the_line_is_the_clause_said_as_speech(c, line):
    assert sayback_says(c, 76, D) == line


def test_no_line_says_a_clock():
    lines = [sayback_says({"kind": k, "what": {"food": 1} if k == "hand" else {}, "at": day * D + 50, "time": part,
                           "due": day * D + 56, **({"place": p} if p else {})}, 40, D)
             for k in ("come", "hand") for day in (0, 1) for part in SAYBACK_PART for p in (None, *PLAN_PLACES)]
    lines += [sayback_says({"kind": "come", "what": {}, "due": due}, 40, D) for due in range(0, 4 * D, 7)]
    assert len(set(lines)) > 100 and not [x for x in lines if CLOCK.search(x)]


# ---- in a world -----------------------------------------------------------------------------------------------------

def _saidback(sim, n=0):
    return [e for e in sim.events[n:] if e.kind == "voiced" and e.data.get("turn") == SAYBACK_TURN]


def _booked(sim, n=0):
    return [e for e in sim.events[n:] if e.kind == "contract"]


def test_a_booked_meeting_is_said_back_at_once_and_kept_in_both_memories():
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk"))
    n = len(sim.events)
    c = P.planned(sim, me, t)
    (con,), (v,) = _booked(sim, n), _saidback(sim, n)
    says = "Then I'll meet you in the woods at dusk today."
    assert (c["place"], c["time"]) == ("woods", "dusk")
    assert v.id == con.id + 1 and v.parents == [con.id] and v.actor == t["id"] and v.tick == con.tick
    assert v.data == {"to": me["id"], "says": says, "contract": con.id, "turn": SAYBACK_TURN}
    assert t["recent"][-1].endswith(f'I told {me["name"]}: "{says}"')
    assert me["recent"][-1].endswith(f'{t["name"]} said to me: "{says}"')
    assert t["talks"][str(me["id"])][-1] == [v.tick, t["id"], says] == me["talks"][str(t["id"])][-1]
    e = {"id": v.id, "tick": v.tick, "kind": v.kind, "origin": v.origin, "actor": v.actor, "data": v.data,
         "parents": v.parents}
    assert inhabitant.scrub(e, me["id"])["data"] == {"to": me["id"], "says": says, "turn": SAYBACK_TURN}
    assert sayback_violations(sim.events) == [] and voice_violations(sim) == [] and living_violations(sim) == []


def test_a_promise_to_come_with_no_time_is_said_back_with_its_due_time():
    sim, me, t, mind = P.planning(P.Plans(None, "tomorrow"))
    n = len(sim.events)
    c = P.planned(sim, me, t)
    (v,) = _saidback(sim, n)
    assert "at" not in c and v.data["says"] == sayback_says(c, v.tick, D)
    assert v.data["says"].startswith("Then I'll come and find you by bedtime")


def test_a_promise_to_bring_is_said_back():
    sim, me, t, mind = B.bringing()
    n = len(sim.events)
    (rec,) = B.asked(sim, me, t)
    (v,) = _saidback(sim, n)
    assert v.data["says"] == "Then I'll bring you 1 food at the plaza at dusk today."
    assert v.parents == [rec["id"]] and sayback_violations(sim.events) == []


def _ask(sim, me, t, line=P.LINE):
    """The body says `line`, and the villager answers it the next tick. Returns the event count before."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": line}])
    sim.step([])
    assert [e.kind for e in sim.events[n:] if e.kind in ("said", "reply")] == ["said", "reply"]
    return n


@pytest.mark.parametrize("says", ["", "Thank you."])
def test_only_a_spoken_reply_blocks_sayback(says):
    sim, me, t, _ = P.planning(P.Plans("woods", "today at dusk"))
    n = _ask(sim, me, t)
    sim._emit("reply", "rule", t["id"], {"with": me["id"], "says": says, "next": "carry_on"})
    sim.step([])
    sim.step([])
    assert _booked(sim, n)
    assert len(_saidback(sim, n)) == (0 if says else 1)
    assert sayback_violations(sim.events) == []


def test_a_line_said_before_the_reading_lands_means_nothing_is_said_back():
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk"))
    n = _ask(sim, me, t)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": "Thank you."}])
    sim.step([])
    (con,) = _booked(sim, n)
    assert not _saidback(sim, n) and promise_violations(sim.events, n) == []
    assert any(e.kind == "said" and e.actor == me["id"] for e in sim.events[con.data["vow"] + 1:con.id])
    assert sayback_violations(sim.events) == []


def test_a_reading_that_lands_once_the_two_are_apart_says_nothing(monkeypatch):
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk"))
    n = _ask(sim, me, t)
    near = type(sim)._near
    monkeypatch.setattr(type(sim), "_near", lambda self, a, b: False if {a["id"], b["id"]} == {t["id"], me["id"]}
                        else near(self, a, b))
    sim.step([])
    sim.step([])
    assert _booked(sim, n) and not _saidback(sim, n)


def test_no_line_is_said_back_to_a_body_the_player_has_left(monkeypatch):
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk"))
    n = _ask(sim, me, t)
    monkeypatch.setattr(type(sim), "_possessed", lambda self, a: False)
    sim.step([])
    sim.step([])
    assert not _saidback(sim, n)


# ---- the invariant ----------------------------------------------------------------------------------------------------

def test_the_invariant_re_derives_the_line_from_the_log():
    sim, me, t, mind = P.planning(P.Plans("woods", "today at dusk"))
    n = len(sim.events)
    P.planned(sim, me, t)
    (v,) = _saidback(sim, n)
    con = sim.events[v.id - 1]
    good = list(sim.events)
    assert sayback_violations(good) == []
    bad = [dataclasses.replace(v, data={**v.data, "says": "Then I'll meet you at the market at dusk today."}),
           dataclasses.replace(v, data={**v.data, "to": t["id"]}),
           dataclasses.replace(v, data={**v.data, "extra": 1}),
           dataclasses.replace(v, parents=[]),
           dataclasses.replace(v, actor=me["id"]),
           dataclasses.replace(v, tick=v.tick + 1)]
    for b in bad:
        assert sayback_violations(good[:v.id] + [b] + good[v.id + 1:]), b
    # stale: a line by either of the two between the reply and the booking
    x = next(e for e in good[con.data["vow"] + 1:con.id] if e.kind not in ("said", "reply", "voiced", "spoke"))
    stale = dataclasses.replace(x, kind="said", actor=me["id"], data={"with": t["id"], "text": "Thank you."})
    assert sayback_violations(good[:x.id] + [stale] + good[x.id + 1:])
    # said to a body no player held: the log's `possess` read as something else
    unheld = [dataclasses.replace(e, kind="wake") if e.kind == "possess" else e for e in good]
    assert sayback_violations(unheld)
