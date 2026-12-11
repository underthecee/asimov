"""turns-later (Steering 2026-12-11 04:52Z, plan/living-turns-off-path-design.md, PR B): a living villager's own turn
and its dawn call are sent as they are filed and land the next tick, read again as they land, so a tick's step never
waits on them."""
import json

from asiimov.params import generate_population
from asiimov.sim import Sim, TICKS_PER_DAY
from asiimov.sim_living import living_stake

from test_living import Turns, played, speaks, stepped, through_json
from test_relay import stakes as relay_stakes


def test_a_turn_lands_a_tick_after_it_was_filed_and_a_restart_between_the_two_replays(tmp_path):
    pop = generate_population(5, 40)
    pop["stakes"] = {**relay_stakes(True), "contracts": {},
                     "living": {**living_stake(pop, 5, 0, "clock", feel=False), "beat": 1, "turn_gap": 0, "max_turns": 999}}
    sim = Sim(5, 40, Turns(speaks), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    out = sim.state.get("living_out")
    assert out and all(f["due"] == sim.state["tick"] for f in out.values()), "filed last tick, due this one"
    again = Sim.restore(json.loads(json.dumps(sim.snapshot())), list(sim.events), Turns(speaks))  # the calls out
    # are lost with the process, and asked again as they land
    for x in (sim, again):
        x.run_until(TICKS_PER_DAY // 2 + 12)
    assert [e.to_json() for e in again.events] == [e.to_json() for e in sim.events]
    lives = [e for e in sim.events if e.kind in ("mind_turn", "mind_dawn")]
    assert lives and all(e.data["filed"] == e.tick - 1 for e in lives)
    assert [e for e in sim.events if e.kind == "spoke"], "vacuous: no turn spoke"
    sim.finish()
    through_json(sim, tmp_path)


def test_a_turn_whose_villager_fell_asleep_as_it_was_out_lands_as_nothing():
    sim, me, t = played(mind=Turns(speaks))
    stepped(sim, n=3)
    key = next(k for k, f in sim.state["living_out"].items() if json.loads(f["req"])["kind"] == "turn")
    v = sim.state["agents"][int(key.split(":")[0])]
    land = sim._life_land

    def landing(aid, f, req, reply, out, acted):  # asleep as the reply lands, as its own day might have put it to bed
        v["asleep"] = aid == v["id"]
        try:
            return land(aid, f, req, reply, out, acted)
        finally:
            v["asleep"] = False
    sim._life_land = landing
    e0 = len(sim.events)
    sim.step([])
    turn = next(e for e in sim.events[e0:] if e.kind == "mind_turn" and e.actor == v["id"])
    after = [e for e in sim.events[e0:] if turn.id in e.parents]
    assert [(e.kind, e.data.get("why"), e.data.get("ok")) for e in after] == [("receipt", "asleep", False)], after
