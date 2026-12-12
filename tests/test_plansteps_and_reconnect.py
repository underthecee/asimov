"""Zero-cost encounter decisions with real deliberations, receipts and delayed turns."""
import hashlib
import json
from dataclasses import replace

import pytest

from asiimov import persist
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, wants_violations
from asiimov.llm import schema_for
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, Sim, TICKS_PER_DAY as DAY
from asiimov.sim_living import living_stake


def reply(**fields):
    return MindReply(json.dumps(fields), "script", {}, "stop")


class Encounter(StubMind):
    def __init__(self, verb, delayed, **changes):
        self.delayed = delayed
        self.verb, self.changes = verb, changes

    def decide(self, req):
        if req.kind == "plan":
            return reply(plan=[dict(activity="shop", start_h=0, end_h=23)])
        if req.kind == "deliberate":
            if req.view["occasion"]["why"] == "fire":
                if req.agent_id == 0:
                    action = "rest" if self.delayed and req.tick == 60 else "buy_food"
                    return reply(action=action, goal="visit family", then=[
                        dict(do=self.verb, target=1), dict(do="rest")])
                return reply(action="buy_food")
            return reply(action="wait")
        if req.kind == "turn":
            lf = req.view["life"]
            if lf["why"] == "step":
                name = lf["who_name"]
                assert schema_for(req)["properties"]["action"]["enum"] == ["proceed", "decline"]
                assert lf["say_to"] == [name]
                return reply(**{"action": "proceed", "target": name, "say_to": name, "say": "Hello.",
                                "aim_who": name, "aim": "visit again", **self.changes})
            return reply(action="wait", keep="yes")
        return super().decide(req)


def encounter(verb, *, budget=20, due=None, delayed=False, **changes):
    pop = generate_population(1, 10)
    for a in pop["agents"]:
        a["cognition"]["deliberation_threshold"] = 800
        a["start"].update(coin=40, food=10)
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
    cfg = living_stake(pop, 1, [0], "wants", plan_steps=True)
    pop["stakes"] = {**DEFAULT_STAKES, "living": dict(cfg, max_turns=budget)}
    acts = {60: [dict(kind="fire", family=0)]}
    if due:
        pop["stakes"]["contracts"] = {"cause": 1, "window": 11}
        acts[49] = [dict(kind="possess", agent=0)]
        acts[50] = [dict(kind="act", action="offer", target=1, give={}, want={},
                         later=dict(give={"coin": 6}, want={}, due=due))]
        acts[51] = [dict(kind="release")]
    sim = Sim(1, 10, Encounter(verb, delayed, **changes), genesis=pop)
    check = Checker(sim)
    for tick in range(80 if delayed else 62):
        assert check.step(acts.get(tick, [])) == []
    return sim, check


def of(sim, kind):
    return [e for e in sim.events if e.kind == kind and e.actor == 0]


def exact(sim, tmp_path):
    sim.finish()
    assert not wants_violations(sim)
    path = tmp_path / "source.jsonl"
    write_jsonl(sim.events, path)
    back = replay(list(read_jsonl(path)))
    write_jsonl(back.events, tmp_path / "copy.jsonl")
    assert back.state_hash() == sim.state_hash()
    assert (tmp_path / "copy.jsonl").read_bytes() == path.read_bytes()


@pytest.mark.parametrize("verb", ["seek", "ask_kin", "ask_food", "buy_from", "steal", "give_coin", "give_food"])
def test_step_goes_through_one_ordered_turn(verb, tmp_path):
    sim, check = encounter(verb)
    intent, = of(sim, "intent_set")
    res, = of(sim, "step_reserved")
    assert res.parents == [intent.id] and res.data["do"] == verb
    assert not of(sim, "intent_step")
    assert check.step() == []
    turn, = [e for e in of(sim, "mind_turn") if sim.events[e.parents[0]].data["when"] == "step"]
    assert sim.events[turn.parents[0]].parents == [intent.id, res.id]
    outcome, = [e for e in sim.events if e.kind in ("receipt", "meet") and e.parents[:1] == [turn.id]]
    assert outcome.kind == "meet" if verb == "seek" else outcome.data["action"] == verb
    assert outcome.data.get("ok", True) and len(of(sim, "spoke")) == 1
    end, = of(sim, "intent_step") + of(sim, "intent_failed")
    assert end.parents == [intent.id, res.id]
    exact(sim, tmp_path)


@pytest.mark.parametrize("changes, acts", [
    (dict(target="someone else"), []), (dict(say_to="someone else"), []),
    (dict(action="settle"), []), ({}, [dict(kind="possess", agent=0)]),
    ({}, [dict(kind="possess", agent=1), dict(kind="act", action="say", target=0, text="Wait.")]),
    ({}, [dict(kind="possess", agent=1), dict(kind="act", action="walk", to=[0, 0])]),
    ({}, [dict(kind="fire", family=0)]),
])
def test_lost_or_invalid_turn_cannot_speak_write_or_give(changes, acts, tmp_path):
    sim, check = encounter("give_food", **changes)
    assert check.step(acts) == []
    assert len(of(sim, "intent_failed")) == 1 and not of(sim, "spoke")
    assert not [e for e in of(sim, "life") if "aim" in e.data]
    assert not [e for e in of(sim, "receipt") if e.data["action"] == "give_food" and e.data["ok"]]
    exact(sim, tmp_path)


@pytest.mark.parametrize("answer", ["agree", "decline"])
def test_held_ask_has_no_second_execution_and_refusal_continues(answer, tmp_path):
    sim, check = encounter("ask_food")
    assert check.step([dict(kind="possess", agent=1)]) == []
    ask, = of(sim, "ask")
    assert check.step() == [] and not of(sim, "intent_step")
    assert check.step([dict(kind="act", action=answer, target=0)]) == []
    receipt, = [e for e in of(sim, "receipt") if ask.id in e.parents]
    assert receipt.data["ok"] == (answer == "agree")
    assert len(of(sim, "intent_step")) == len(of(sim, "step_reserved")) == 1
    assert sim.state["agents"][0]["intent"]["i"] == 1
    exact(sim, tmp_path)


@pytest.mark.parametrize("settled", [False, True])
def test_step_payment_cannot_turn_into_a_second_transfer(settled, tmp_path):
    sim, check = encounter("give_coin", due=108)
    assert of(sim, "step_reserved")[0].data["debt"]
    acts = [dict(kind="possess", agent=0), dict(kind="act", action="settle", target=1), dict(kind="release")]
    assert check.step(acts if settled else []) == []
    assert len(of(sim, "kept")) == 1
    assert len([e for e in of(sim, "receipt") if e.data["action"] == "give_coin"]) == int(not settled)
    assert len(of(sim, "intent_failed")) == int(settled)
    exact(sim, tmp_path)


@pytest.mark.parametrize("budget", [0, 20])
def test_promise_priority_and_cutoff_while_step_waits(budget, tmp_path):
    sim, check = encounter("give_coin", due=72, budget=budget)
    for _ in range(19):
        assert check.step() == []
    decision, = of(sim, "deciding")
    result, = of(sim, "resolved")
    res, = of(sim, "step_reserved")
    assert decision.tick == res.tick
    if budget:
        assert result.data["cause"] == "chose" and result.tick == decision.tick + 1
        assert of(sim, "intent_failed")[0].data["why"] == "encounter lost"
    else:
        assert result.tick == decision.data["until"] and result.data["cause"] != "chose"
        failed, = of(sim, "intent_failed")
        assert failed.tick == res.data["until"] and failed.data["why"] == "time ran out"
    exact(sim, tmp_path)


def test_checker_rejects_forged_reservations_turns_and_transfers():
    sim, check = encounter("give_food")
    assert check.step() == []
    res, = of(sim, "step_reserved")
    turn = of(sim, "mind_turn")[-1]
    paid = of(sim, "receipt")[-1]
    for e in (res, turn, paid, of(sim, "intent_step")[0]):
        sim.events.append(replace(e, id=len(sim.events)))
        assert wants_violations(sim)
        sim.events.pop()
    for e, fields in [(res, dict(parents=[])), (res, dict(data={**res.data, "i": 1})),
                      (turn, dict(tick=turn.tick + 1)), (turn, dict(parents=[])),
                      (paid, dict(data={**paid.data, "to": 2}))]:
        sim.events[e.id] = replace(e, **fields)
        assert wants_violations(sim)
        sim.events[e.id] = e
    assert not wants_violations(sim)


class Trial(StubMind):
    """Give villagers affected by a fire a person step. Other decisions stay with the stub."""
    def decide(self, req):
        if req.kind == "deliberate" and req.view["occasion"]["why"] == "fire":
            candidates = req.view["present"] or req.view["kin"]
            if candidates:
                target = min(p["id"] for p in candidates)
                return reply(action="wait", goal="check in", then=[dict(do="seek", target=target)])
        if req.kind == "turn" and req.view["life"]["why"] == "step":
            name = req.view["life"]["who_name"]
            return reply(action="proceed", target=name, say_to=name, say="How are you?")
        return super().decide(req)


def trial(path, seed, order, **flags):
    fires = {day * DAY + 52: [dict(kind="fire", family=i) for i in (0, 1)] for day in range(4)}
    return persist.start(str(path), seed, 20, Trial(), order=order, days=4, player=fires, meet=True,
                         contracts=True, cause=True, propose=True, between=True,
                         living=dict(triggers="wants", aim_on=True, **flags))


def checked(run):
    check = Checker(run.sim)
    while run.sim.state["tick"] < 4 * DAY:
        tick = run.sim.state["tick"]
        check.before(run.player.get(tick, []))
        run.advance(tick + 1)
        assert check.after() == []
    run.finish()
    assert wants_violations(run.sim) == []


def verify_trial(tmp_path, seed, order, **flags):
    path, restart = tmp_path / "full", tmp_path / "restart"
    run = trial(path, seed, order, **flags)
    checked(run)
    log = (path / "events.jsonl").read_bytes()
    back = replay(list(read_jsonl(path / "events.jsonl")))
    write_jsonl(back.events, tmp_path / "replay.jsonl")
    assert (tmp_path / "replay.jsonl").read_bytes() == log
    assert back.state_hash() == run.sim.state_hash()
    other = trial(restart, seed, order, **flags)
    cut = next((e.tick + 1 for e in run.sim.events if e.kind == "trigger" and e.data["when"] == "step"
                and e.tick >= DAY), 2 * DAY + 3)
    other.advance(cut)
    other._snapshot()  # restart with the request out, then recover an unsnapshotted tail
    if order == "shuffle":
        other.advance(cut + 7)
    other.log.close()
    resumed = persist.resume(str(restart), Trial(), workers=4)
    resumed.advance(4 * DAY)
    resumed.finish()
    assert (restart / "events.jsonl").read_bytes() == log
    return run.sim.events

def test_replaced_plan_cannot_be_completed_by_an_old_turn(tmp_path):
    sim, check = encounter("give_coin", delayed=True)
    assert check.step([dict(kind="fire", family=0)]) == []
    old, new = of(sim, "intent_set")
    assert of(sim, "intent_dropped")[-1].parents == [old.id]
    assert sim.state["agents"][0]["intent"]["event"] == new.id
    assert not of(sim, "spoke") and not [e for e in of(sim, "receipt") if e.data["action"] == "give_coin"]
    exact(sim, tmp_path)


@pytest.mark.parametrize("seed", [17, 18, 42])
@pytest.mark.parametrize("order", ["id", "shuffle"])
@pytest.mark.parametrize("steps", [False, True])
def test_four_days(tmp_path, seed, order, steps):
    events = verify_trial(tmp_path, seed, order, plan_steps=steps)
    assert any(e.kind == "intent_set" for e in events)
    assert any(e.kind == "trigger" and e.data.get("when") == "step" for e in events) == steps
    if (seed, order, steps) == (17, "id", False):
        # Complete JSONL generated independently from git archive dcb2c80.
        assert hashlib.sha256((tmp_path / "full/events.jsonl").read_bytes()).hexdigest() == (
            "6da3c9a5746d2e0e593ab726f26d27cbf3c1556fc16eb15ca83b941d0742b7c6")


def test_decline_speaks_without_moving_goods(tmp_path):
    sim, check = encounter("give_food", action="decline", target="nobody")
    assert check.step() == []
    assert of(sim, "intent_failed")[-1].data["why"] == "declined"
    assert len(of(sim, "spoke")) == 1
    assert not [e for e in of(sim, "receipt") if e.data["action"] == "give_food"]
    exact(sim, tmp_path)
