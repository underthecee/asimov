"""Agenda policy, writer shapes and independent failure witnesses."""
from dataclasses import replace
from itertools import product

import pytest

from asiimov import agenda as ag, invariants, lint, propagation, scorecard, verbs
from asiimov.events import Event
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, Sim
from test_intents import Scripted, awake, deliberate_now


def test_registry():
    assert "agenda.py" in lint.SIM_CORE and "agenda.py" in lint.PURE
    for name in ("ACTIVITIES", "PERSON_STEPS", "GIFTS", "PLAYER_STEPS"):
        assert getattr(ag, name) == getattr(verbs, name)
    assert ag.ACTIVITIES == invariants.ACTIVITIES
    assert ag.MARKS == invariants.MARKS
    assert ag.problems() == ()
    assert {k.name: k.legacy for k in ag.KINDS if k.legacy} == {"neighbor": "B5"}
    assert ag.KIND["neighbor"].reach == ag.ABSOLUTE
    stock = ag.KIND["winter_stock"]
    assert (stock.reach, stock.preempts, stock.displaced, stock.legacy) == (ag.DISCRETIONARY, 1, "refile", "")
    assert "count" in ag.KIND["oneoff"].opt
    assert {(h, do, k.mark) for k in ag.KINDS if k.origin == "rule" for h in k.holders for do in k.dos} == {
        (h, do, mark) for h, shapes in invariants.RULE_HOLDERS.items() for do, mark in shapes.items()}


def test_registry_rejects_bad_policy_and_dead_writers(monkeypatch):
    stock = replace(ag.KIND["winter_stock"], reach=ag.ABSOLUTE, displaced="lost", mark=None, opt=("left",), holds=1)
    monkeypatch.setattr(ag, "KINDS", (stock,))
    monkeypatch.setattr(ag, "KIND", {stock.name: stock})
    assert {p[1] for p in ag.problems(set())} == {f"P{i}" for i in range(1, 8)}


def test_admit_exhaustive():
    for g, reach, preempts, holds in product(range(5), range(6), range(2), range(2)):
        v = ag.admit(g, reach, preempts, holds)
        if v in (ag.PREEMPT, ag.DISPLACE):  # AG1
            assert g <= reach
        if v == ag.REPLACE:
            assert g == ag.HOLD and holds
        assert (v == ag.PREEMPT) == (g == ag.DISCRETIONARY and reach >= ag.DISCRETIONARY and preempts == 1)  # AG2
        assert (v == ag.TAKE) == (g == ag.FREE)  # AG3
        assert (v != ag.REFUSE) == (g <= reach or (g == ag.HOLD and holds == 1))
        if v != ag.REFUSE:
            assert all(ag.admit(g, r, preempts, holds) != ag.REFUSE for r in range(reach, 6))  # AG4
            if not holds:
                assert all(ag.admit(x, reach, preempts, holds) != ag.REFUSE for x in range(g))  # AG5
        assert v in range(5)  # AG6


def test_guards_match_legacy_predicate():
    # All fixture verbs with and without every binding mark, including genesis-held stays without talk.
    dos = verbs.STEP_DOS + verbs.RULE_STEPS + verbs.PLAYER_STEPS + ("stay",)
    for do, mark in product(dos, (None, *invariants.MARKS)):
        ov = {"do": do, "target": None, "left": 5, "event": 0}
        if mark:
            ov[mark] = 0  # presence, even for a false value
        old = do in verbs.ACTIVITIES and not any(key in ov for key in invariants.MARKS)
        assert (ag.guard_of(ov) == ag.DISCRETIONARY) == old
        assert ag.kind_of(ov, "genesis", "chance") == "fixture"
    assert ag.guard_of(None) == ag.FREE
    assert ag.guard_of({"do": "give_food", "count": 2}) == ag.BINDING
    assert ag.guard_of({"do": "shop", "stock": 1}) == ag.BINDING
    assert ag.guard_of({"do": "shop", "good": "remedy"}) == ag.ROUTINE
    assert ag.guard_of({"do": "trade", "need": "crafter"}) == ag.ROUTINE
    assert ag.guard_of({"do": "stay", "place": "market", "talk": True}) == ag.HOLD


def test_all_registered_shapes_round_trip():
    for k in ag.KINDS:
        for do, holder in product(k.dos, k.holders):
            if k.name == "act" and do in verbs.PLAYER_STEPS:
                continue  # these have dedicated writers
            step = {"do": do, "target": None, "left": 1, "event": 1, **dict.fromkeys(k.keys, 1)}
            if k.mark:
                step[k.mark] = 1
            if do in ("stay", "go"):
                step["place"] = "market"
            if do == "go":
                step["arrived"] = 0
            if k.name == "choose_trade":
                step["how"] = "buy"
            assert ag.check(k.name, step) is None
            assert ag.kind_of(step, holder, k.origin) == k.name
            for field in (*ag.BASE, *k.keys, *((k.mark,) if k.mark else ())):
                assert ag.check(k.name, {key: v for key, v in step.items() if key != field})


def test_scorecard_writes(monkeypatch):
    put = Sim._agenda_put
    seen = set()

    def observe(sim, a, grant, step):
        event = sim.events[step["event"]]
        assert grant.agent == a["id"]
        assert ag.check(grant.kind, step) is None
        assert ag.kind_of(step, event.kind, event.origin) == grant.kind
        seen.add(grant.kind)
        put(sim, a, grant, step)
        assert a["override"] is step

    monkeypatch.setattr(Sim, "_agenda_put", observe)
    thresholds, _ = scorecard.load_thresholds()
    scorecard.run_arm("full", StubMind(), thresholds["protocol"])
    assert {"oneoff", "supply", "winter_stock"} <= seen


def test_bad_step_rejected_before_write():
    sim = Sim(1, 2, StubMind())
    a, b = sim.state["agents"]
    grant = sim._agenda_take(a, "winter_stock")
    step = {"do": "shop", "target": None, "event": 0, "left": 1}
    with pytest.raises(ValueError, match="agenda winter_stock: missing stock"):
        sim._agenda_put(a, grant, step)
    with pytest.raises(ValueError, match="grant for another agent"):
        sim._agenda_put(b, grant, {**step, "stock": 1})
    assert a["override"] is b["override"] is None


def _finish_stock(sim, aid, tick):
    sim.run_until(5 * TICKS_PER_DAY)
    mine = [e for e in sim.events if e.actor == aid and e.tick >= tick]
    stock, = [e for e in mine if e.kind == "stock"]
    buy, = [e for e in mine if e.kind == "receipt" and e.parents[0] == stock.id]
    assert stock.tick == tick and buy.tick // TICKS_PER_DAY == 4
    assert buy.data["action"] == "buy_food" and buy.data["ok"] and buy.data["stock"] and buy.data["food"] > 0
    assert str(aid) not in sim.state["stall"]["orders"]
    assert sim.state["stall"]["stocked"][str(aid)] == 4


@pytest.mark.parametrize("guard,seed,n,aid,tick,retry", [
    (ag.HOLD, 9, 1, 0, 615, 616),
    (ag.ROUTINE, 22, 5, 1, 630, 631),
    (ag.BINDING, 21, 4, 3, 576, 627),  # avoids a sick neighbor, then sleeps until morning
])
def test_winter_stock_waits_for_the_first_eligible_tick(guard, seed, n, aid, tick, retry):
    sim = Sim(seed, n, StubMind())
    sim.run_until(tick)
    a, stall = sim.state["agents"][aid], sim.state["stall"]
    if guard == ag.HOLD:
        a["override"] = dict(do="stay", target=None, place=a["place"], event=0, left=1, talk=True)
    if guard == ag.BINDING:
        sim.state["market_food"] = 200  # this village has no farmers
    before, old = len(sim.events), a["override"]
    assert ag.guard_of(old) == guard
    sim._stock_for_winter(a)
    assert len(sim.events) == before and a["override"] is old
    assert str(aid) not in stall["orders"] and str(aid) not in stall.get("stocked", {})
    sim.run_until(retry)
    assert not any(e.kind == "stock" and e.actor == aid for e in sim.events[before:])
    _finish_stock(sim, aid, retry)


def test_winter_stock_preempts_a_discretionary_step_through_its_end_hook(monkeypatch):
    sim = Sim(9, 1, StubMind())
    sim.run_until(615)
    a = sim.state["agents"][0]
    old = a["override"]
    assert ag.guard_of(old) == ag.DISCRETIONARY and sim.events[old["event"]].origin == "mind"
    ended, end = [], sim._end_step

    def observe(agent, author, ok, why):
        ended.append((agent["override"], author, ok, why))
        end(agent, author, ok, why)

    monkeypatch.setattr(sim, "_end_step", observe)
    sim.step()
    assert ended == [(old, "deliberate", False, "superseded")]
    assert a["override"]["stock"] and not any(e.kind == "displaced" for e in sim.events)
    _finish_stock(sim, 0, 615)


@pytest.mark.parametrize("by", ["oneoff", "act", "intent"])
def test_displaced_stock_refiles_and_replays_without_a_failed_occasion(by, monkeypatch):
    # A sick mind chooses home on the filing tick; a player acts during the walk; a fire triggers a new goal.
    if by == "oneoff":
        sim = Sim(5, 10, StubMind())
    elif by == "act":
        sim = Sim(9, 1, StubMind())
    else:
        sim = Sim(9, 1, Scripted(lambda req: {"action": "work", "goal": "earn for tomorrow", "then": []}
                                 if req.tick == 616 else None))
    sim.run_until(576 if by == "oneoff" else 616)
    a, stall = sim.state["agents"][0], sim.state["stall"]
    occasions, occasion = [], sim._occasion

    def observe(agent, why, *args, **kwargs):
        if agent is a:
            occasions.append(why)
        return occasion(agent, why, *args, **kwargs)

    monkeypatch.setattr(sim, "_occasion", observe)
    if by == "oneoff":
        sim.step([])
    elif by == "act":
        sim.step([dict(kind="possess", agent=0), dict(kind="act", action="home")])
    else:
        sim.step([dict(kind="fire", family=a["family"])])
    old, = [e for e in sim.events if e.actor == 0 and e.kind == "stock"]
    if by == "intent":
        assert a["override"] is None and a["intent"] is not None
        new = sim.events[a["intent"]["event"]]
        assert new.kind == "intent_set"
    else:
        new = sim.events[a["override"]["event"]]
        assert new.origin == ("mind" if by == "oneoff" else "player")
    ev, = [e for e in sim.events if e.actor == 0 and e.kind == "displaced" and old.id in e.parents]
    assert ev.origin == "rule" and ev.data == {"kind": "winter_stock", "by": by}
    assert ev.parents == [old.id, new.id] and "failed" not in occasions
    assert propagation._project(ev) is None
    assert "0" not in stall["orders"] and "0" not in stall["stocked"]
    if by == "act":
        sim.step([dict(kind="release", agent=0)])
    _finish_stock(sim, 0, ev.tick + 1)
    assert invariants.agenda_violations(sim) == []
    assert invariants.intent_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


@pytest.mark.parametrize("stage", ["planned", "reserved", "asked"])
def test_sick_home_closes_only_an_unheld_intent(stage):
    from test_plansteps_and_reconnect import encounter

    if stage == "planned":
        sim = Sim(1, 2, StubMind())
        a, = awake(sim, [0])
        deliberate_now(sim, a, dict(action="work", goal="earn"))
        check = invariants.Checker(sim)
    else:
        sim, check = encounter("ask_food")
        if stage == "asked":
            assert check.step([dict(kind="possess", agent=1)]) == []
        a = sim.state["agents"][0]
    it = a["intent"]
    assert ("reserved" in it) == (stage != "planned") and ("asked" in it) == (stage == "asked")
    eid = sim._emit("mind_deliberate", "mind", 0, {"kind": "deliberate"}, mind={})
    sim._sick_resolve(a, {"action": "home"}, eid)
    drops = [e for e in sim.events if e.kind == "intent_dropped"]
    assert a["override"]["do"] == "home"
    if stage == "asked":
        assert not drops and a["intent"] is it
    else:
        drop, = drops
        assert drop.actor == 0 and drop.origin == "rule" and drop.parents == [it["event"]]
        assert drop.data == {"i": it["i"], "why": "sick"} and a["intent"] is None
    assert invariants.intent_violations(sim) == []
    assert check.step() == []


def test_checker_catches_a_silent_drop_even_when_replaced_in_the_same_tick():
    sim = Sim(1, 2, StubMind())
    a, = awake(sim, [0])
    check = invariants.Checker(sim)
    deliberate_now(sim, a, dict(action="work", goal="earn"))
    assert check.step() == []
    check.before()
    sim.step()
    deliberate_now(sim, a, dict(action="home", goal="return"))
    lost = a["intent"]["event"]
    a["intent"] = None
    deliberate_now(sim, a, dict(action="rest", goal="sleep"))
    assert any(f"A6 agent 0 lost intent_set {lost}" in v for v in check.after())
    assert invariants.intent_violations(sim) == [f"A6 agent 0 lost intent_set {lost} without an end"]


def test_checker_detects_agenda_corruption(monkeypatch):
    sim = Sim(1, 2, StubMind())
    a = sim.state["agents"][0]
    ov = a["override"] = {"do": "shop", "target": None, "event": 0, "left": 1}
    assert invariants.agenda_violations(sim) == []
    ov["event"] = len(sim.events)
    sim.events.append(Event(ov["event"], 1, "stock", "rule", 0, {}))
    # Even a broken classifier must not mask the two independent checks.
    monkeypatch.setattr(ag, "guard_of", lambda step: ag.BINDING)
    assert {v[:2] for v in invariants.agenda_violations(sim)} == {"A1", "A2", "A3"}
    ov["stock"] = 1
    assert invariants.agenda_violations(sim) == []
    for key, value in (("asked", 0), ("arrived", 2), ("count", 1), ("reserved", 0), ("step_turn", 1)):
        ov[key] = value
        assert any(v.startswith("A4") for v in invariants.agenda_violations(sim))
        del ov[key]
    a["intent"] = {"event": -1}
    assert any(v.startswith("A5") for v in invariants.agenda_violations(sim))


def test_checker_rejects_an_intent_assigned_during_the_tick_even_with_a_fixture_holder():
    sim = Sim(1, 2, StubMind())
    checker = invariants.Checker(sim)
    assert checker.step([{"kind": "possess", "agent": 0}]) == []
    a = sim.state["agents"][1]
    a["intent"] = {"event": next(e.id for e in sim.events if e.kind == "possess"), "tick": sim.state["tick"],
                   "steps": [{"do": "ask_food", "target": 0}], "i": 0, "left": 6, "goal": "eat"}
    assert any(v.startswith("A5") for v in invariants.agenda_violations(sim))
    checker.before()
    sim.step()
    a["intent"] = dict(a["intent"])
    assert any("A5" in v for v in checker.after())


@pytest.mark.parametrize("stmt", [
    'del a["override"]', 'a["override"] |= {}', 'x, a["override"] = pair', 'a.update(override=None)',
    'a.update({"override": None})', 'a.setdefault("override", None)', 'a["override"]["left"] += 1',
    'ov = a.get("override") or {}\n    other = ov\n    other["event"] = 2',
    'ov, it = a["override"], a["intent"]\n    ov["do"] = "home"',
    'ov = a["override"]\n    ov |= {"do": "home"}', 'a.update(dict(override=None))',
    'self._agenda_take(a, "tell")',
])
def test_agenda_lint_on_subclasses(stmt):
    src = "class Arm(Sim):\n  def change(self, a):\n    " + stmt
    assert lint.lint_source(src, "asiimov/arm.py", ("agenda",), classes={"Arm"})
