"""The release fault (Steering 2026-12-11 02:23Z, research/typed-acts/registration.md "Steering on the release fault"),
found by Review's soak of #227 (reviews/repros/buy-words/README-taps-release.md): the player tapped give_coin toward
someone out of reach (receipt "started"), let go of the body and took it again; the started give walked on under the
new hold and handed the coin over, and the chip's mark it left disagreed with invariants.Taps. Every step an act of
the player's started now ends at the release of its hold, with a receipt "dropped at release" that cites the act, and
nothing moves; invariants.release_violations holds the log to it."""
import json

import pytest

from asiimov import sim_talk
from asiimov.invariants import Checker, release_violations
from asiimov.sim import Sim
from test_relay import of
from test_talk1 import hold
from test_typed_acts import BOTH, Reads, line, marks, pair

TALK_CHECK_TICKS = 12  # long enough for the started give to have reached its target and handed the coin over


def far(sim, me):
    """An awake villager at another place whom a gift from the body starts toward (one it knows of), kept there."""
    for o in sim.state["agents"]:
        if o["id"] == me["id"] or o["asleep"] or o["place"] is None or o["place"] == me["place"]:
            continue
        try_ = Sim.restore(json.loads(json.dumps(sim.snapshot())), list(sim.events), sim.mind)
        n = len(try_.events)
        try_.step([{"kind": "act", "action": "give_coin", "target": o["id"]}])
        if any(e.kind == "receipt" and e.data["why"] == "started" for e in try_.events[n:]):
            hold(sim, o["id"])
            return o
    raise AssertionError("no one out of reach to start toward")


def started(check, action, to):
    n = len(check.sim.events)
    assert check.step([{"kind": "act", "action": action, "target": to["id"]}]) == []
    (act,) = [e for e in check.sim.events[n:] if e.kind == "act"]
    (r,) = [e for e in check.sim.events[n:] if e.kind == "receipt" and e.parents[0] == act.id]
    assert r.data["why"] == "started", r
    return act


def gave(sim, act, me, t):
    """What the body handed `t` from the act on."""
    return [e for e in sim.events[act.id:] if e.kind == "receipt" and e.actor == me["id"] and e.data.get("to") == t["id"]
            and e.data["ok"] and e.data["why"] != "said"]


def after(sim, act):
    return [e for e in sim.events if act.id in e.parents]


def test_a_tap_a_release_and_a_possess_again_move_nothing_and_the_next_reading_holds_no_mark():
    """The repro's shape: give_coin toward one out of reach, the release in the same tick, the same body taken again
    in the next. Under the fault the give finished at its target under the new hold and marked the next line."""
    sim, me, _, check = pair(mind=Reads(hands={"act": "tells", "owed": "no", "hands": "none", "count": "0"}))
    t = far(sim, me)
    n = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_coin", "target": t["id"]}, {"kind": "release"}]) == []
    act = next(e for e in sim.events[n:] if e.kind == "act")
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    for _ in range(TALK_CHECK_TICKS):
        assert check.step([]) == []
    assert [e.data["why"] for e in after(sim, act) if e.kind == "receipt"] == ["started", "dropped at release"]
    (rel,) = [e for e in sim.events[n:] if e.kind == "release"]
    assert after(sim, act)[-1].id < rel.id  # it ends before the body is let go
    assert marks(sim) == {} and not gave(sim, act, me, t)
    hold(sim, t["id"], place=me["place"])  # it comes to the body, and the body talks to it
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for _ in range(60):
        if t["place"] == me["place"]:
            break
        assert check.step([]) == []
    evs = line(check, t, "Good to see you.")
    (m,) = of(evs, "mind_hands")
    assert "tapped" not in m.data


def test_a_tap_and_a_release_alone_leave_the_villager_with_what_it_held():
    """Released alone, the body's own villager keeps what it held: a tap and a release in one tick run as a release
    alone does, every villager's food and coin the same on both sides, but for the act's two receipts."""
    sim, me, _, check = pair()
    t = far(sim, me)
    twin = Sim.restore(json.loads(json.dumps(sim.snapshot())), list(sim.events), sim.mind)
    n = len(sim.events)
    for w, c, acts in ((sim, check, [{"kind": "act", "action": "give_coin", "target": t["id"]}]), (twin, Checker(twin), [])):
        assert c.step(acts + [{"kind": "release"}]) == []  # t is kept where it is (far)
        for _ in range(TALK_CHECK_TICKS):
            assert c.step([]) == []
    act = next(e for e in sim.events[n:] if e.kind == "act")
    assert [e.data["why"] for e in after(sim, act) if e.kind == "receipt"] == ["started", "dropped at release"]
    assert not gave(sim, act, me, t)
    assert [(a["inv"]["food"], a["inv"]["coin"]) for a in sim.state["agents"]] == \
        [(a["inv"]["food"], a["inv"]["coin"]) for a in twin.state["agents"]]
    assert me["override"] is None or me["override"]["event"] != act.id


@pytest.mark.parametrize("how", ["release", "possess another"])
@pytest.mark.parametrize("action", ["give_food", "give_coin", "go_to", "work"])
def test_every_step_the_player_started_ends_with_its_hold(action, how):
    """Not only give_coin: any act whose receipt says it started (a gift walking to its target, go_to, a step of the
    day) ends at the release, as at a possess that moves the player to another body; a walk's stand, which has no
    receipt, is cleared as before."""
    sim, me, other, check = pair()
    t = far(sim, me)
    n = len(sim.events)
    act = {"go_to": {"kind": "act", "action": "go_to", "place": t["place"]},
           "work": {"kind": "act", "action": "work"}}.get(action, {"kind": "act", "action": action, "target": t["id"]})
    assert check.step([act]) == []
    (a,) = [e for e in sim.events[n:] if e.kind == "act"]
    assert sim.events[a.id + 1].data["ok"] and me["override"]["event"] == a.id
    assert check.step([{"kind": "release"} if how == "release" else {"kind": "possess", "agent": other["id"]}]) == []
    for _ in range(TALK_CHECK_TICKS):
        assert check.step([]) == []
    rel = next(e.id for e in sim.events[a.id:] if e.kind == "release")
    assert after(sim, a)[-1].data["why"] == "dropped at release" and after(sim, a)[-1].id < rel
    assert [e.data["why"] for e in after(sim, a) if e.kind == "receipt"] == [sim.events[a.id + 1].data["why"],
                                                                             "dropped at release"]


def test_a_planted_engine_that_lets_the_act_finish_is_caught(monkeypatch):
    """The fault put back (the step outlives the release): the checker names the event that carries the act on."""
    real = sim_talk.Talk._release

    def planted(self):
        a = self.state["agents"][self.state["player"]["agent"]]
        ov = a["override"]
        eid = real(self)
        a["override"] = ov
        return eid

    monkeypatch.setattr(sim_talk.Talk, "_release", planted)
    sim, me, _, check = pair()
    t = far(sim, me)
    act = started(check, "give_coin", t)
    assert check.step([{"kind": "release"}]) == []
    bad = []
    for _ in range(TALK_CHECK_TICKS):
        bad += check.step([])
    assert bad and all(f"carries on act {act.id} after its hold's release" in v for v in bad), bad
    assert any(e.kind == "receipt" and e.data["why"] == "gave" for e in after(sim, act))
    assert release_violations(sim.events, 0, {}) != []
