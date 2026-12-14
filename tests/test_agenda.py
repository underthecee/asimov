"""Engine 138 agenda policy, writer shapes and independent failure witnesses."""
from dataclasses import replace
from itertools import product

import pytest

from asiimov import agenda as ag, invariants, lint, scorecard, verbs
from asiimov.events import Event
from asiimov.minds import StubMind
from asiimov.sim import Sim


def test_registry():
    assert "agenda.py" in lint.SIM_CORE and "agenda.py" in lint.PURE
    for name in ("ACTIVITIES", "PERSON_STEPS", "GIFTS", "PLAYER_STEPS"):
        assert getattr(ag, name) == getattr(verbs, name)
    assert ag.ACTIVITIES == invariants.ACTIVITIES
    assert ag.MARKS == invariants.MARKS
    assert ag.problems() == ()
    assert {k.name: k.legacy for k in ag.KINDS if k.legacy} == {"winter_stock": "F3/F4", "neighbor": "B5"}
    assert ag.KIND["winter_stock"].reach == ag.KIND["neighbor"].reach == ag.ABSOLUTE
    assert "count" in ag.KIND["oneoff"].opt
    assert {(h, do, k.mark) for k in ag.KINDS if k.origin == "rule" for h in k.holders for do in k.dos} == {
        (h, do, mark) for h, shapes in invariants.RULE_HOLDERS.items() for do, mark in shapes.items()}


def test_registry_rejects_bad_policy_and_dead_writers(monkeypatch):
    stock = replace(ag.KIND["winter_stock"], legacy="", mark=None, opt=("left",), holds=1)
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
