"""Cause planted v2 registration ($0). Run with python3 -m pytest -q -s tests/test_cause_planted_v2.py.

Seed 3, same timed handover: no coin and no stock must each produce a hunger breach and its private note.
With money and stock require a purchase and actual delivery. For each clash seed, book two different places
at one hour. Count the second decision only if the first promise still holds then. Require a rule clash each
seed and nonzero own-turn exposure across seeds. Every world must pass Checker every tick and replay exactly.
These controlled counts measure exposure, not how often unplanted villagers make conflicting promises.
"""
import json

import pytest

from asiimov.invariants import Checker, cause_note_violations, cause_violations
from asiimov.memory import MEMORY_TODAY
from asiimov.minds import MindReply
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import Sim
from asiimov.sim_living import living_stake
from test_twoway import Reader, of, promise, stakes

SEEDS = (3, 5, 7, 11, 17, 37, 41, 43, 47, 53, 61, 67, 71, 73, 79)


class PlantedMind(Reader):
    """Meet in the plaza. In the empty twin other shoppers buy out the market before the decision."""

    def __init__(self, clash, empty):
        super().__init__([promise("meeting", where="the plaza", hour="16"),
                          promise("meeting", where="the woods", hour="16")] if clash else promise("food", hour="14"))
        self.empty = empty

    def decide(self, req):
        if req.kind != "plan":
            return super().decide(req)
        activity = "shop" if self.empty and req.agent_id >= 3 else "socialize"
        plan = [{"activity": activity, "start_h": 0, "end_h": 24}]
        return MindReply(json.dumps({"plan": plan}), self.model, {"temperature": 0}, "stop")

    def _deliberate(self, v):
        return {"action": "wait", "target": None, "reason": "waiting"}


def planted(seed, coin=50, empty=False, clash=False, living=False):
    pop = generate_population(seed, 12)
    cfg = stakes(cause=1, propose=1, vows=1)
    pop["stakes"] = {k: cfg[k] for k in ("talk", "contracts", "hold", "year")}
    pop["stakes"]["memory"] = MEMORY_TODAY
    if living:
        pop["stakes"]["living"] = living_stake(pop, seed, [0], "wants")
    for a in pop["agents"]:
        a["start"].update(food=10 if clash else 0, coin=50)
    actor = pop["agents"][0]
    actor["start"]["coin"] = coin
    actor["body"]["metabolism"] = 1300
    actor["cognition"]["deliberation_threshold"] = 400
    sim = Sim(seed, 12, PlantedMind(clash, empty), genesis=pop)
    check = Checker(sim)
    line = "I'll meet you in the plaza today at 4 pm" if clash else "I'll bring you 1 food today at 2 pm"
    acts = {70: [{"kind": "possess", "agent": 0}],
            71: [{"kind": "act", "action": "say", "target": 1, "text": line}],
            80: [{"kind": "release"}]}
    if clash:
        acts[75] = [{"kind": "act", "action": "say", "target": 2, "text": "I'll meet you in the woods today at 4 pm"}]
    for tick in range(104 if clash else 92):
        if tick == 80 and not clash:
            a = sim.state["agents"][0]
            assert a["needs"]["hunger"] >= 550 + a["cognition"]["deliberation_threshold"] // 3
            assert a["inv"] == {"food": 0, "coin": coin}
            assert (sim.state["market_food"] == 0) == empty and (not coin or coin >= sim._price())
        assert check.step(acts.get(tick, [])) == []
    sim.finish()
    assert cause_violations(sim.events) == cause_note_violations(sim) == []
    back = replay(sim.events)
    assert back.events == sim.events and back.state_hash() == sim.state_hash()
    return sim


@pytest.mark.parametrize("case, coin, empty", [("hungry", 0, False), ("rich", 50, False), ("empty", 50, True)])
def test_food_twins(case, coin, empty):
    sim = planted(3, coin, empty)
    (r,) = of(sim.events, "resolved")
    assert r.tick == 80 and r.actor == 0
    if case == "rich":
        assert r.data["cause"] == "word" and not of(sim.events, "breach")
        assert any(e.actor == 0 and e.data["action"] == "buy_food" and e.data["ok"] for e in of(sim.events, "receipt"))
        (kept,) = of(sim.events, "kept")
        (delivery,) = of(sim.events, "deliver_due")
        assert kept.data["gives"] == {"food": 1} and delivery.id in kept.parents and r.id in delivery.parents
    else:
        (b,) = of(sim.events, "breach")
        assert b.data["cause"] == r.data["cause"] == "hungry" and r.id in b.parents
        assert "because I was hungry" in b.data["actor_note"]
        assert any(line.endswith(b.data["actor_note"]) for line in sim.state["agents"][0]["recent"])
    print(f"{case} seed=3 cause={r.data['cause']} kept={r.data['keeps']} violations=0 replay=exact hash={sim.state_hash()}")


def test_clash_dry_run():
    for living in (False, True):
        exposed, choices, fallback = [], 0, []
        for seed in SEEDS:
            sim = planted(seed, clash=True, living=living)
            first, second = of(sim.events, "contract")
            x, y = first.data["clauses"][0], second.data["clauses"][0]
            assert x["by"] == y["by"] and x["at"] == y["at"] and x["place"] != y["place"]
            one, two = of(sim.events, "resolved")
            assert (one.data["contract"], two.data["contract"]) == (first.id, second.id)
            assert two.tick < x["at"]
            choices += sum(r.data["cause"] == "chose" for r in (one, two))
            if one.data["keeps"]:
                exposed.append(seed)
            if living and two.data["cause"] == "chose":
                assert sim.events[two.parents[-1]].kind == "mind_turn"
                assert not any("actor_note" in e.data for e in of(sim.events, "breach"))
            else:
                if living:  # A turn can leave a promise undecided until the rule takes over.
                    fallback.append(seed)
                    assert two.tick >= sim.events[two.parents[1]].data["until"]
                if not one.data["keeps"]:
                    assert two.data["cause"] == "word"
                    continue
                assert two.data["cause"] == "clash" and two.data["with"] == first.id in two.parents
                (b,) = of(sim.events, "breach")
                assert two.id in b.parents and "another promise for that hour" in b.data["actor_note"]
        if living:
            assert set(exposed) - set(fallback)
        else:
            assert exposed == list(SEEDS) and choices == 0
        print(f"{'stub turns' if living else 'rule'} seeds={SEEDS} decisions={2 * len(SEEDS)} "
              f"own-turn={choices} clash-bearing={len(exposed)} exposed={exposed} second-rule-fallback={fallback} "
              f"violations=0 exact_replays={len(SEEDS)}")
