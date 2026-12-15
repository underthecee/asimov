"""Zero-cost encounter decisions with real deliberations, receipts and delayed turns."""
import json
from collections import Counter
from dataclasses import replace

import pytest

from asiimov import persist
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, wants_violations
from asiimov.llm import schema_for
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.rng import Rng
from asiimov.sim import DEFAULT_STAKES, Sim, TICKS_PER_DAY as DAY
from asiimov.sim_living import FEEL_TALK, living_check, living_stake
from test_world import log_digest_as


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


def trial(path, seed, order, workers=1, **flags):
    fires = {day * DAY + 52: [dict(kind="fire", family=i) for i in (0, 1)] for day in range(4)}
    return persist.start(str(path), seed, 20, Trial(), order=order, workers=workers, days=4, player=fires, meet=True,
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
    other = trial(restart, seed, order, workers=4, **flags)
    cut = next((e.tick + 1 for e in run.sim.events if e.kind == "trigger" and e.tick >= DAY
                and (e.data["when"] == "step" if flags.get("plan_steps") else e.data.get("kind") == "reconnect")), 2 * DAY + 3)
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


def test_reserved_pair_waits_only_for_the_filed_turn(tmp_path):
    pop = generate_population(1, 16)
    for a in pop["agents"]:
        a["start"].update(coin=40, food=40)
        a["cognition"]["deliberation_threshold"] = 800
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
    by_fam = {}
    for a in pop["agents"]:
        by_fam.setdefault(a["family"], a["id"])
    a0, a1, a2 = [by_fam[f] for f in sorted(by_fam)[:3]]
    cfg = living_stake(pop, 1, [a0, a1, a2], "wants", plan_steps=True)
    pop["stakes"] = {**DEFAULT_STAKES, "living": dict(cfg, max_turns=20)}

    class PairMind(StubMind):
        def decide(self, req):
            if req.kind == "plan":
                if req.agent_id == a1:
                    return reply(plan=[dict(activity="socialize", start_h=0, end_h=11),
                                       dict(activity="home", start_h=11, end_h=24)])
                return reply(plan=[dict(activity="socialize", start_h=0, end_h=24)])
            if req.kind == "deliberate" and req.view["occasion"]["why"] == "fire":
                if req.agent_id == a2:
                    return reply(action="wait", goal="check in", then=[dict(do="seek", target=a0)])
                if req.agent_id == a0:
                    return reply(action="wait", goal="check in", then=[dict(do="seek", target=a1)])
                return reply(action="wait")
            if req.kind == "turn" and req.view["life"]["why"] == "step":
                name = req.view["life"]["who_name"]
                return reply(action="proceed", target=name, say_to=name, say="How are you?")
            return super().decide(req)

    sim = Sim(1, 16, PairMind(), genesis=pop)
    check = Checker(sim)
    # 63: a2 gets fire (seek a0 -> reserve/trigger at 64, lands 65). 64: a0 gets fire (seek a1 -> trigger at 65, lands 66).
    acts = {
        63: [dict(kind="fire", family=pop["agents"][a2]["family"])],
        64: [dict(kind="fire", family=pop["agents"][a0]["family"])],
    }
    for tick in range(66):
        assert check.step(acts.get(tick, [])) == []
    trigger = next(e for e in sim.events if e.kind == "trigger" and e.data["when"] == "step" and e.tick == 65 and e.actor == a0)
    busy, = [e for e in sim.events if e.kind == "receipt" and e.parents[1:] == [trigger.id]]
    assert busy.data == dict(action="say", ok=False, why="busy", to=trigger.actor)
    it = sim.state["agents"][trigger.actor]["intent"]
    assert it.pop("step_turn") == trigger.id
    assert wants_violations(sim)
    it["step_turn"] = trigger.id
    assert check.step([]) == []
    wait, = [e for e in sim.events if e.kind == "step_wait"]
    assert wait.parents == [trigger.id] and wait.tick == trigger.tick + 1 and wait.actor == trigger.data["who"]
    assert any(e.kind == "intent_step" and e.parents == trigger.parents for e in sim.events)
    assert not wants_violations(sim)
    for e in (busy, wait):
        sim.events[e.id] = replace(e, parents=e.parents[:-1])
        assert wants_violations(sim)
        sim.events[e.id] = e
    sim.events.append(replace(wait, id=len(sim.events)))
    assert wants_violations(sim)
    sim.events.pop()
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_replaced_plan_cannot_be_completed_by_an_old_turn(tmp_path):
    sim, check = encounter("give_coin", delayed=True)
    assert check.step([dict(kind="fire", family=0)]) == []
    old, new = of(sim, "intent_set")
    assert of(sim, "intent_dropped")[-1].parents == [old.id]
    assert sim.state["agents"][0]["intent"]["event"] == new.id
    assert not of(sim, "spoke") and not [e for e in of(sim, "receipt") if e.data["action"] == "give_coin"]
    exact(sim, tmp_path)


def measures(events):
    # Follow-through counts completed seeks from the scripted intents, never a separate turn's walk.
    steps = sum(step["do"] == "seek" for e in events if e.kind == "intent_set" for step in e.data["steps"])
    done = sum(e.kind == "intent_step" and e.data["do"] == "seek" for e in events)
    pairs = Counter((e.actor, e.data["to"]) for e in events if e.kind == "spoke" and not e.data["depth"])
    return dict(planned=steps, completed=done, pairs=len(pairs), repeats=sum(pairs.values()) - len(pairs),
                calls=sum(e.origin == "mind" for e in events),
                reserved=sum(e.kind == "step_reserved" for e in events),
                served=sum(e.kind == "mind_turn" and "reserved" in e.data for e in events),
                reconnect=sum(e.kind == "trigger" and e.data.get("kind") == "reconnect" for e in events),
                timeouts=sum(e.kind == "intent_failed" and e.data["why"] == "time ran out" for e in events),
                missed=sum(e.kind == "missed" for e in events), breaches=sum(e.kind == "breach" for e in events),
                cutoff=sum(e.kind == "resolved" and e.data["cause"] != "chose" and
                           any(events[p].kind == "deciding" for p in e.parents) for e in events))


@pytest.mark.parametrize("seed", [17, 18, 42])
@pytest.mark.parametrize("order", ["id", "shuffle"])
@pytest.mark.parametrize("steps", [False, True])
@pytest.mark.parametrize("proactive", [False, True])
def test_four_days(tmp_path, seed, order, steps, proactive):
    events = verify_trial(tmp_path, seed, order, plan_steps=steps, proactive=proactive)
    row = measures(events)
    print(json.dumps(dict(seed=seed, order=order, steps=steps, proactive=proactive, **row)))
    assert row["planned"] and row["completed"] <= row["planned"]
    assert bool(row["reconnect"]) == proactive
    assert row["served"] <= row["reserved"] <= row["planned"]
    assert any(e.kind == "intent_set" for e in events)
    assert any(e.kind == "trigger" and e.data.get("when") == "step" for e in events) == steps
    if (seed, order, steps, proactive) == (17, "id", False, False):
        assert log_digest_as((tmp_path / "full/events.jsonl").read_bytes(), "135") == (
            "cf903a4b872db37624d178d742d6eaa397c43ec46071b1710590e4ac4d458afe")


@pytest.mark.usefixtures("no_displaced", "no_engine_143", "no_engine_147")
def test_engine_135_both_keys_off(tmp_path):
    # Engine 135: fetching promised food preempts a discretionary step at tick 354 with both keys off.
    verify_trial(tmp_path, 17, "id", plan_steps=False, proactive=False)
    assert log_digest_as((tmp_path / "full/events.jsonl").read_bytes(), "135") == (
        "35c2fb1f17b7f58ab867be4e4eaf4061b9d7eea3c7e4632685b1e821cf1dcc2d")


def test_decline_speaks_without_moving_goods(tmp_path):
    sim, check = encounter("give_food", action="decline", target="nobody")
    assert check.step() == []
    assert of(sim, "intent_failed")[-1].data["why"] == "declined"
    assert len(of(sim, "spoke")) == 1
    assert not [e for e in of(sim, "receipt") if e.data["action"] == "give_food"]
    exact(sim, tmp_path)


class Quiet(StubMind):
    """No unsolicited speech. Stay home unless the second day has a work block."""
    def __init__(self, work):
        self.work = work

    def decide(self, req):
        if req.kind == "plan":
            if self.work and req.tick >= DAY:
                return reply(plan=[dict(activity="work", start_h=0, end_h=12),
                                   dict(activity="home", start_h=12, end_h=24)])
            return reply(plan=[dict(activity="home", start_h=0, end_h=24)])
        if req.kind == "turn":
            return reply(action="wait")
        return super().decide(req)


def at_home(pressure=300, speakers=(1,), until=4 * DAY, everyone=False, work=False, promise=False):
    pop = generate_population(1, 4)
    for a in pop["agents"]:
        a["start"]["food"] = 40
        a["cognition"]["deliberation_threshold"] = 1000
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
        a["need_weights"]["belonging"] = pressure - 100
        a["traits"]["extraversion"] = 400
    cfg = living_stake(pop, 1, 0 if everyone else [0], "wants", proactive=True)
    pop["stakes"] = {**DEFAULT_STAKES, "living": cfg}
    if promise:
        pop["stakes"]["contracts"] = {"cause": 1, "window": 11}
    sim = Sim(1, 4, Quiet(work), genesis=pop)
    check = Checker(sim)
    acts = {}
    for i, speaker in enumerate(speakers):
        acts[50 + 4 * i] = [dict(kind="possess", agent=speaker), dict(kind="act", action="say", target=0, text="Hi.")]
        acts[52 + 4 * i] = [dict(kind="release")]
    if promise:
        acts[186] = [dict(kind="possess", agent=0)]
        acts[187] = [dict(kind="act", action="offer", target=2, give={}, want={},
                          later=dict(give={"coin": 1}, want={}, due=216))]
        acts[188] = [dict(kind="release")]
    for tick in range(until):
        assert check.step(acts.get(tick, [])) == []
    return sim


def reconnects(sim):
    return [e for e in sim.events if e.kind == "trigger" and e.data.get("kind") == "reconnect"]


def test_healthy_reconnect_is_one_turn_per_exchange_at_a_full_day(tmp_path):
    sim = at_home(everyone=True)
    trigger, = reconnects(sim)
    last = sim.events[trigger.data["cites"]]
    assert last.kind == "reply" and trigger.parents == [0, last.id]
    assert trigger.tick == last.tick + DAY and trigger.data["pressure"] == 300
    assert not [e for e in sim.events if e.kind in ("contract", "spoke") or "aim" in e.data]
    assert all(a["inv"]["food"] and not a["life"]["aims"] for a in sim.state["agents"])
    exact(sim, tmp_path)


def test_reconnect_waits_for_a_funded_promise_before_the_delivery_window(tmp_path):
    sim = at_home(speakers=(1, 1), until=220, promise=True)
    trigger, = reconnects(sim)
    kept, = of(sim, "kept")
    first = sim.events[trigger.data["cites"]].tick + DAY
    assert 216 - sim._life()["soon"] <= first < of(sim, "deciding")[0].tick
    assert kept.id < trigger.id and kept.tick == trigger.tick
    exact(sim, tmp_path)


def test_drive_threshold_freshness_and_cooldown(tmp_path):
    assert not reconnects(at_home(299))
    assert not reconnects(at_home(speakers=()))
    sim = at_home(550, speakers=(1, 1, 2))
    first, second = reconnects(sim)
    assert first.tick == 55 + DAY and first.data["pressure"] == 499
    assert {first.data["who"], second.data["who"]} == {1, 2}
    assert second.tick // DAY > first.tick // DAY
    exact(sim, tmp_path)


def test_reconnect_forgeries_and_superseded_parents():
    sim = at_home(speakers=(1, 1, 2), until=2 * DAY)
    trigger, = reconnects(sim)
    old = next(e for e in sim.events if e.kind in FEEL_TALK)
    for fields in (dict(parents=[old.id]), dict(parents=[0, old.id], data={**trigger.data, "cites": old.id}),
                   dict(tick=trigger.tick - 1), dict(data={**trigger.data, "pressure": 301}),
                   dict(data={**trigger.data, "who": 0}), dict(data={**trigger.data, "who": 2})):
        sim.events[trigger.id] = replace(trigger, **fields)
        assert any(f"event {trigger.id}:" in row for row in wants_violations(sim))
        sim.events[trigger.id] = trigger
    sim.events.append(replace(trigger, id=len(sim.events)))
    assert wants_violations(sim)
    sim.events.pop()
    assert not wants_violations(sim)


def test_both_experiments_require_wants_and_are_independent(tmp_path, monkeypatch):
    from test_mind_stack_composition import stack
    sim = stack(tmp_path, monkeypatch, 1, "--living-plan-steps", "--living-proactive")
    cfg = sim._life()
    assert cfg["plan_steps"] == cfg["proactive"] == 1 and "persistence" not in cfg
    for key in ("plan_steps", "proactive"):
        assert living_check({**cfg, key: 2})
        assert living_check({**living_stake({}, 1), key: 1})


def test_reconnect_waits_for_idle_and_picks_by_candidate_score():
    busy = at_home(work=True, until=2 * DAY)
    first, = reconnects(busy)
    assert first.tick >= DAY + 72
    sim = at_home(speakers=(1, 2, 3))
    _, choice, later = reconnects(sim)
    # Both remaining contacts are old enough on the next day.
    candidates = (2, 3)
    winner = min(candidates, key=lambda y: (Rng(1).at(f"reconnect:0:{y}", choice.tick, 0, 2**63 - 1), y))
    assert choice.data["who"] == winner
    # Even a genuine old exchange with the other person cannot win this draw.
    sim.events[choice.id] = replace(choice, parents=later.parents, data={**later.data, "index": choice.tick})
    assert any(f"event {choice.id}:" in row for row in wants_violations(sim))
