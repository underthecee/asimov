"""heard-1 (Steering 2026-12-05 10:09Z, plan/relay-2b-notes.md; the count in results/raw/heard-across-town/read.md): a
line said aloud between two villagers that lands out of reach of its listener is written `apart`. It stays out of
the listener's view, as hold-2's answer to a body that walked off does, and a pass so said queues no answer turn. The
teller's share stays spent. The claim moved at the talk, in person, so news travels as before."""
import json

import pytest

from asiimov import inhabitant
from asiimov import sim as S
from asiimov.events import Event
from asiimov.replay import replay
from asiimov.invariants import state_violations, voice_violations
from test_relay import held, of
from test_relay2b import V, fly, play, scene


def elsewhere(sim, o):
    """A place that isn't `o`'s (a test's shortcut: `o` has walked there while the call was in the air)."""
    return next(p for p in sorted(sim.map["places"]) if p != o["place"])


def test_a_pass_that_lands_after_the_listener_walked_off_is_apart_and_gets_no_answer():
    sim, a, t, x, mind, talk = scene()
    c0 = held(t)[0]
    x["place"] = elsewhere(sim, t)
    assert not sim.reach(t, x)
    (m, v) = fly(sim)
    assert (m.kind, v.kind) == ("mind_pass", "voiced")
    assert v.data == {"to": x["id"], "says": json.loads(m.mind["raw_output"])["says"], "claim": c0["origin"],
                      "turn": "pass", "apart": True}
    assert "voice" not in sim.state  # no answer turn waits
    assert t["voiced"] == {"day": sim.state["tick"] // 144, "n": 1}  # the share stays spent
    assert not fly(sim) and not mind.of("heard")
    assert not voice_violations(sim) and not state_violations(sim)
    # the listener's view leaves the words out: it hears nothing, and sees the teller speak only if in sight
    e = json.loads(v.to_json())
    everyone = {o["id"] for o in sim.state["agents"]}
    assert not inhabitant.witnessed(e, x["id"], everyone - {t["id"]}, e["tick"])
    assert inhabitant.scrub(e, x["id"], sim.events, near=everyone)["data"] == {"to": x["id"]}


def test_a_pass_in_reach_is_heard_and_answered_as_before():
    sim, a, t, x, mind, talk = scene()
    assert sim.reach(t, x)
    (_, v) = fly(sim)
    assert "apart" not in v.data and sim.state["voice"][0]["k"] == "heard"
    (_, w) = fly(sim)
    assert w.data["turn"] == "heard" and "apart" not in w.data


def test_an_answer_that_lands_after_the_teller_walked_off_is_apart():
    sim, a, t, x, mind, talk = scene()
    fly(sim)
    t["place"] = elsewhere(sim, x)
    (h, w) = fly(sim)
    assert (h.kind, w.kind, w.data["turn"], w.data.get("apart")) == ("mind_heard", "voiced", "heard", True)
    assert "voice" not in sim.state
    assert not voice_violations(sim)


def test_the_invariant_catches_an_apart_pass_that_is_answered():
    sim, a, t, x, mind, talk = scene()
    (_, v) = fly(sim)
    n = len(sim.events)
    v.data["apart"] = True  # as if it had landed out of reach, and still queued an answer
    bad = voice_violations(sim)
    assert any("voice entry" in b for b in bad), bad
    due = sim._voice_fly()  # fly's own steps, without its check
    for aid in sim._order(sorted(due)):
        f, req, rep = due[aid]
        sim._voice_land(sim.state["agents"][aid], f, req, rep, S._parse(rep))
    assert any("mind_heard" in b for b in voice_violations(sim, n)), voice_violations(sim, n)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_in_a_played_world_no_line_said_aloud_lands_out_of_reach_unmarked(seed, monkeypatch):
    """Every `voiced` as it is written: out of reach of its listener exactly when it is marked `apart`; and the
    world holds every invariant and replays (test_relay2b.play)."""
    from asiimov.sim import Sim
    seen = []
    emit = Sim._emit

    def watched(self, kind, origin, actor, data, parents=(), mind=None):
        if kind == "voiced":
            ag = self.state["agents"]
            seen.append((bool(data.get("apart")), not self.reach(ag[actor], ag[data["to"]])))
        return emit(self, kind, origin, actor, data, parents, mind)

    monkeypatch.setattr(Sim, "_emit", watched)
    sim, me = play(seed)
    assert seen and all(m == far for m, far in seen), seen
    apart = {e.id for e in of(sim.events, "voiced") if e.data.get("apart") and e.data["turn"] == "pass"}
    assert not any(e.parents[0] in apart for e in of(sim.events, "mind_heard"))
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
