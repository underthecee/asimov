"""deliberate-fly (L7; Steering 2026-12-05 11:34Z, plan/contract-1-spec.md "Steering on L7"; the read in
results/raw/l7-latency/read.md): in a held world with a player in it, a villager's `deliberate` call flies as pace-2's
plan and reflect calls do: filed at t, it lands at t+2's commit, so other villagers' deliberations no longer hold the
steps a typed line waits on. One call in flight per villager; the talk guard is read when it lands; the player's body,
answers, private decisions and readings never fly. A world with no player, or not held, logs what it did."""
import hashlib

import pytest

from asiimov import sim as S
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from test_pace2 import held_world, talker


def delibs(events):
    """(agent, filed, landed) for every deliberation."""
    return [(e.actor, e.data.get("filed", e.tick), e.tick) for e in events if e.kind == "mind_deliberate"]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_deliberation_lands_two_ticks_after_it_was_filed_and_replays_exactly(seed):
    sim, me = talker(seed, TICKS_PER_DAY + 30)
    held = next(e.tick for e in sim.events if e.kind == "possess")
    after = [d for d in delibs(sim.events) if d[0] != me and d[1] > held]
    assert len(after) > 20, "not vacuous: villagers deliberated with the player in the world"
    assert all(t == f + 2 for _, f, t in after), [d for d in after if d[2] != d[1] + 2]
    assert all(t == f for _, f, t in delibs(sim.events) if f < held)  # before the possess, nothing flies
    replay(sim.events)


def test_the_players_own_body_answers_and_decisions_never_fly():
    sim, me = talker(4, TICKS_PER_DAY + 30)
    assert all(f == t for a, f, t in delibs(sim.events) if a == me)
    for kind in ("mind_answer", "mind_decide", "mind_owe", "mind_hear", "mind_asks"):
        assert not any("filed" in e.data for e in sim.events if e.kind == kind), kind
    assert any(e.kind == "mind_answer" for e in sim.events), "not vacuous: answers were asked"


@pytest.mark.parametrize("seed", [1, 2])
def test_one_call_in_flight_per_villager(seed):
    """While a villager's deliberation is out it files no other deliberation, plan or reflection: its bedtime waits
    the two ticks at most, and an answer to a line said to it is the one call it may still be asked (blocking)."""
    sim, me = talker(seed, TICKS_PER_DAY + 30)
    out = {}
    for e in sim.events:
        if e.kind == "mind_deliberate" and "filed" in e.data:
            out.setdefault(e.actor, []).append((e.data["filed"], e.tick))
    assert out, "not vacuous"
    for e in sim.events:
        if e.kind in ("mind_deliberate", "mind_plan", "mind_reflect") and e.actor in out:
            f = e.data.get("filed", e.tick)
            assert not any(a < f <= b for a, b in out[e.actor]), (e.kind, e.actor, f, out[e.actor])


def test_the_talk_guard_is_read_as_the_deliberation_lands(monkeypatch):
    seen = []
    resolve = S.Sim._resolve

    def spy(self, a, out, eid, sick=False, no_gift=()):
        ev = self.events[eid]
        if "filed" in ev.data:
            seen.append((ev.data["filed"], self.state["tick"], no_gift == self._talk_guard(a)))
        return resolve(self, a, out, eid, sick, no_gift)

    monkeypatch.setattr(S.Sim, "_resolve", spy)
    talker(1, 60)
    assert seen, "not vacuous: flown deliberations were applied"
    assert all(t == f + 2 and same for f, t, same in seen), seen


def test_a_body_possessed_while_its_deliberation_is_out_does_nothing_when_it_lands():
    sim = held_world(1)
    sim.run_until(TICKS_PER_DAY + 40)
    first = next(a["id"] for a in sim.state["agents"] if a["role"] == "guard")
    sim.step([{"kind": "possess", "agent": first}])
    for _ in range(80):
        out = {int(k): f for k, f in sim.state.get("inflight", {}).items()
               if f["kind"] == "deliberate" and f["due"] > sim.state["tick"] and int(k) != first}
        if out:
            break
        sim.step([])
    assert out, "not vacuous: a deliberation was in flight"
    to, flight = min(out.items())
    sim.step([{"kind": "possess", "agent": to}, {"kind": "act", "action": "rest"}])
    sim.run_until(flight["due"] + 1)
    m = next(e for e in sim.events if e.kind == "mind_deliberate" and e.actor == to and e.tick == flight["due"])
    assert m.data["filed"] == flight["due"] - 2
    assert not any(e.parents and e.parents[0] == m.id for e in sim.events if e.kind in ("receipt", "intent_set"))
    sim.finish()
    replay(sim.events)


def test_a_world_with_no_player_logs_what_it_did():
    def log(flown, monkeypatch=None):
        old = S.FLOWN
        S.FLOWN = flown
        try:
            sim = held_world(2)
            sim.run_until(TICKS_PER_DAY + 40)
            sim.finish()
            return hashlib.sha256("\n".join(e.to_json() for e in sim.events).encode()).hexdigest()
        finally:
            S.FLOWN = old
    assert log(S.FLOWN) == log(("plan", "reflect"))
