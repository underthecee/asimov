"""The count approved on a real turn follows its holder through travel and payment."""
import json

import pytest

from asiimov import live
from asiimov.invariants import Checker, declared_violations
from asiimov.llm import schema_for
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, Sim
from asiimov.sim_living import living_stake
from test_core_v2_unified import population, reply


def turn_world(action, count, *, walk=False, enabled=True):
    pop = population(5, 12)
    pop["stakes"] = {**DEFAULT_STAKES, "contracts": {}, "talk": live.core_v2_stakes(talk_declare=enabled)["talk"],
                     "living": dict(living_stake(pop, 5, [3], "clock"), beat=1, turn_gap=0, max_turns=999)}
    target = pop["agents"][4]["name"]
    filed = []

    class Giver(StubMind):
        def decide(self, req):
            if req.kind == "plan":
                activity = "home" if walk and req.agent_id == 4 else "socialize"
                return reply(plan=[dict(activity=activity, start_h=0, end_h=24)])
            if req.kind == "deliberate":
                return reply(action="wait")
            if req.kind == "turn":
                if req.tick >= 60 and req.agent_id == 3 and not filed and action in req.view["life"]["offer"]:
                    filed.append(req)
                    return reply(action=action, target=target, **({"count": count} if count is not None else {}))
                return reply(action="wait")
            return super().decide(req)

    sim = Sim(5, 12, Giver(), genesis=pop)
    checker = Checker(sim)
    for _ in range(80):
        assert checker.step() == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
    req, = filed
    ev, = [e for e in sim.events if e.actor == 3 and e.kind == "mind_turn" and e.data["filed"] == req.tick]
    receipts = [e for e in sim.events if e.kind == "receipt" and e.parents[0] == ev.id]
    assert json.loads(ev.mind["raw_output"]).get("count") == count
    return sim, req, receipts


@pytest.mark.parametrize("action,n,walk", [("give_food", 2, False), ("give_food", 2, True), ("give_coin", 7, False)])
def test_deliver_exactly(action, n, walk):
    sim, req, receipts = turn_world(action, n, walk=walk)
    assert schema_for(req)["properties"]["count"] == {"type": "integer", "minimum": 1, "maximum": 30}
    assert "count" in schema_for(req)["required"]
    start, gift = receipts
    assert start.data["why"] == "started" and gift.data["why"] == "gave"
    assert gift.data[action[5:]] == n and gift.data["to"] == 4
    assert (gift.tick > start.tick + 1) == walk
    gift.data[action[5:]] += 1
    assert any("D8" in err for err in declared_violations(sim.events))


@pytest.mark.parametrize("count", [5, 0, -1, True, "2"])
def test_invalid_counts_do_not_start_a_step(count):
    _, _, receipts = turn_world("give_food", count)
    refused, = receipts
    assert refused.data == {"action": "give_food", "ok": False, "why": "count"}


def test_absent_field_uses_existing_amounts():
    for enabled in (False, True):
        _, req, receipts = turn_world("give_food", None if enabled else 2, enabled=enabled)
        assert ("count" in schema_for(req)["properties"]) == enabled
        assert receipts[-1].data["food"] == 1
