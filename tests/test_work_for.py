"""Engine 157 (E2B), P1-1: `work_at` names whom its yield is for (`for`).

Plan 02 F2 and §3.1: Rodelu thanked the player for covering a field nobody covered, since no object said who had worked
for whom. Now a held body's work_at may carry `for` (another villager, by id): the agenda item and the receipt carry
it, each unit of food is a `produce {food, source, for}` citing the act, it stays in the worker's hands (no rule sells
it), and the worker notes it; the one it is for, there and awake, notes it too and holds it as a `worked_for` claim.
A give of that food the same day can cite it (`_worked_for_cite`, which lane I wires into Talk._give). No seam: an
input that names no `for` is Engine 156's.
"""
import dataclasses

import pytest

from asiimov import persist
from asiimov.claims import RANK, WORDS
from asiimov.inhabitant import view
from asiimov.invariants import Checker, source_log_violations, source_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim_base import TICKS_PER_DAY
from asiimov.world import core_v2_stakes

SEED, AGENTS, BODY, FOR, KIN = 4, 12, 3, 8, 5  # Volenne (farmer, family 1) at the field; Bademi (farmer, family 2)


def _at_the_plot(path, body=BODY):
    run = persist.start(str(path), SEED, AGENTS, StubMind(), "id", days=3, **core_v2_stakes(living_who=3))
    sim, check = run.sim, Checker(run.sim)
    for _ in range(48):
        assert check.step() == []
    me = sim.state["agents"][body]
    assert check.step([{"kind": "possess", "agent": body}]) == []
    plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
    while plot["id"] not in view(sim, body)["offer"].get("work_at", []):
        assert check.step([{"kind": "act", "action": "walk", "to": plot["at"]}] if me["route"] is None else []) == []
    return run, sim, check, me, plot


def _work_until_a_unit(sim, check, n0, ticks=60):
    for _ in range(ticks):
        assert check.step() == []
        made = [e for e in sim.events[n0:] if e.kind == "produce" and "for" in e.data]
        if made:
            return made[0]
    raise AssertionError("no unit worked for anyone")


def test_the_view_offers_whom_a_plots_work_may_be_for(tmp_path):
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    offer = view(sim, me["id"])["offer"]
    kin = {a["id"] for a in sim.state["agents"] if a["family"] == me["family"]} - {me["id"]}
    assert offer["work_at"] == [plot["id"]]
    assert set(offer["work_for"]) >= kin and me["id"] not in offer["work_for"] and FOR in offer["work_for"]
    assert offer["work_for"] == sorted(offer["work_for"])


def test_work_at_for_a_neighbour_is_produce_for_them(tmp_path):
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    b = sim.state["agents"][FOR]
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "work_at", "source": plot["id"], "for": FOR}]) == []
    act, = [e for e in sim.events[n0:] if e.kind == "act" and e.origin == "player"]
    assert act.data["for"] == FOR and act.data["source"] == plot["id"]
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.actor == me["id"]]
    assert r.data["ok"] and r.data["why"] == "started" and r.data["for"] == FOR and r.parents == [act.id]
    assert me["override"]["do"] == "work_at" and me["override"]["for"] == FOR
    food0 = me["inv"]["food"]
    p = _work_until_a_unit(sim, check, n0)
    assert p.actor == me["id"] and p.data == {"food": p.data["food"], "source": plot["id"], "for": FOR}
    assert p.parents == [act.id] and p.data["food"] >= 1
    assert me["inv"]["food"] >= food0 + p.data["food"] - 1  # in the worker's hands (it may have eaten one since)
    assert not [e for e in sim.events[p.id:] if e.kind == "sell" and e.actor == me["id"]]  # no rule sells it
    assert any(f"worked the field plot for {b['name']}: {p.data['food']} food" in x for x in me["recent"])
    assert sim._near(me, b) and not b["asleep"]
    assert any(f"{me['name']} worked the field plot for me" in x for x in b["recent"])
    if sim._relay() is not None:  # the one it was for holds it first-hand, the produce its cause
        c, = [c for c in b.get("claims", []) if c["k"] == "worked_for"]
        assert (c["by"], c["to"], c["origin"], c["x"]) == (me["id"], b["id"], p.id, "the field plot")
    assert b["worked_for_me"] == [p.id]
    assert sim._worked_for_cite(me, b) == [p.id] and sim._worked_for_cite(b, me) == []
    assert not source_violations(sim) and not source_log_violations(sim.events)
    for _ in range(4):
        assert check.step() == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_without_for_work_at_is_156s(tmp_path):
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "work_at", "source": plot["id"]}]) == []
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.actor == me["id"]]
    assert "for" not in r.data and "for" not in me["override"]
    for _ in range(60):
        assert check.step() == []
    made = [e for e in sim.events[n0:] if e.kind == "produce" and e.actor == me["id"]]
    assert made and all("for" not in e.data for e in made)


@pytest.mark.parametrize("act, why", [
    ({"kind": "act", "action": "work_at", "source": 0, "for": BODY}, "for goes only on work_at"),  # the body itself
    ({"kind": "act", "action": "work_at", "source": 0, "for": AGENTS}, "for goes only on work_at"),  # nobody
    ({"kind": "act", "action": "work_at", "source": 0, "for": "8"}, "for goes only on work_at"),  # not an id
    ({"kind": "act", "action": "rest", "for": FOR}, "for goes only on work_at"),
])
def test_for_is_checked_where_the_act_lands(tmp_path, act, why):
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    with pytest.raises(ValueError, match=why):
        sim._player(dict(act))


def test_the_claim_kind_is_registered():
    assert WORDS["worked_for"] == "{p} worked {x} for {w}" and RANK["worked_for"] == 2
    assert WORDS["gave_chest"] == "{p} gave {x} to the village in front of {w}" and RANK["gave_chest"] == 2


def test_work_for_resumes_byte_identical(tmp_path):
    """A run with the act, cut mid-work and resumed, writes the bytes the run that never stopped wrote."""
    full = persist.start(str(tmp_path / "full"), SEED, AGENTS, StubMind(), "id", days=3, **core_v2_stakes(living_who=3))
    full.advance(48)
    sim = full.sim
    me = sim.state["agents"][BODY]

    def adv(acts):
        t = sim.state["tick"]
        full.player[t] = acts
        full.advance(t + 1)

    adv([{"kind": "possess", "agent": BODY}])
    plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
    while plot["id"] not in view(sim, BODY)["offer"].get("work_at", []):
        adv([{"kind": "act", "action": "walk", "to": plot["at"]}] if me["route"] is None else [])
    adv([{"kind": "act", "action": "work_at", "source": plot["id"], "for": FOR}])
    cut = sim.state["tick"] + 5
    end = sim.state["tick"] + 40
    full.advance(end)
    assert [e for e in sim.events if e.kind == "produce" and e.data.get("for") == FOR]
    sched = {k: list(v) for k, v in full.player.items()}
    full.finish()

    split = persist.start(str(tmp_path / "split"), SEED, AGENTS, StubMind(), "id", player=sched, days=3,
                          **core_v2_stakes(living_who=3))
    split.advance(cut)
    split._snapshot()
    split.log.close()
    resumed = persist.resume(str(tmp_path / "split"), StubMind())
    resumed.advance(end)
    resumed.finish()
    assert (tmp_path / "full" / "events.jsonl").read_bytes() == (tmp_path / "split" / "events.jsonl").read_bytes()
    assert resumed.sim.state_hash() == sim.state_hash()


def test_a_give_of_the_food_cites_the_work_it_was_for(tmp_path):
    """Lane I (Talk._give): food the worker hands the one it worked for the same day cites that `produce`, and the
    Checker takes those parents on the give's receipt; the one it was for, who knew of it already, holds it once."""
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    b = sim.state["agents"][FOR]
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "work_at", "source": plot["id"], "for": FOR}]) == []
    p = _work_until_a_unit(sim, check, n0)
    assert b["worked_for_me"] == [p.id] and sim._near(me, b) and not b["asleep"]
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_food", "target": FOR}]) == []
    r, = [e for e in sim.events[n1:] if e.kind == "receipt" and e.actor == me["id"] and e.data["action"] == "give_food"
          and e.data["why"] != "started"]  # the chip's walk over starts it first
    worked = [e.id for e in sim.events[:r.id] if e.kind == "produce" and e.actor == me["id"] and e.data.get("for") == FOR
              and e.tick // TICKS_PER_DAY == r.tick // TICKS_PER_DAY]
    assert r.data["ok"] and r.data["why"] == "gave" and r.data["to"] == FOR and p.id in worked
    assert [i for i in r.parents if sim.events[i].kind == "produce"] == worked
    assert source_log_violations(sim.events) == []
    bad = [dataclasses.replace(e, parents=[i for i in e.parents if i != p.id]) if e.id == r.id else e for e in sim.events]
    assert any(f"event {r.id}: a give of food cites work" in v for v in source_log_violations(bad))
    assert b["worked_for_me"] == [p.id]  # told once a produce: no second note or claim
    assert len([c for c in b.get("claims", []) if c["k"] == "worked_for" and c["origin"] == p.id]) <= 1
    for _ in range(3):
        assert check.step() == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_give_with_no_work_that_day_cites_none(tmp_path):
    """The same give from a body that worked for nobody cites no produce."""
    run, sim, check, me, plot = _at_the_plot(tmp_path)
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_food", "target": FOR}]) == []
    rs = [e for e in sim.events[n1:] if e.kind == "receipt" and e.actor == me["id"] and e.data["action"] == "give_food"]
    assert rs and not any(sim.events[i].kind == "produce" for r in rs for i in r.parents)
    assert source_log_violations(sim.events) == []


def test_a_give_tells_recipient_who_missed_the_work_cleanly(tmp_path):
    """Engine 157: when the recipient missed the work (away or asleep) and learns at food hand-over, the claim's tick
    matches the produce event's tick (invariants.py:5355), so Checker stays clean and replay matches."""
    run, sim, check, me, plot = _at_the_plot(tmp_path / "run")
    fam = sim.state["families"][me["family"]]["members"]
    target = next(a["id"] for a in sim.state["agents"] if a["id"] not in fam and not sim._near(me, a))
    b = sim.state["agents"][target]
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "work_at", "source": plot["id"], "for": target}]) == []
    p = _work_until_a_unit(sim, check, n0, ticks=80)
    assert p.data["for"] == target
    assert b.get("worked_for_me", []) == []
    for _ in range(140):
        if target in view(sim, BODY)["offer"].get("give_food", []):
            break
        acts = []
        if me["route"] is None:
            acts = [{"kind": "act", "action": "go_to", "place": b["place"]}] if b.get("place") else \
                [{"kind": "act", "action": "walk", "to": b["pos"]}]
        assert check.step(acts) == []
    assert target in view(sim, BODY)["offer"].get("give_food", [])
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_food", "target": target}]) == []
    r = None
    for _ in range(120):
        found = [e for e in sim.events[n1:] if e.kind == "receipt" and e.actor == BODY
                 and e.data.get("action") == "give_food" and e.data.get("why") != "started"]
        if found:
            r = found[0]
            break
        assert check.step() == []
    assert r is not None and r.data["ok"] and r.data["why"] == "gave" and r.tick > p.tick
    assert b["worked_for_me"] == [p.id]
    cs = [c for c in b.get("claims", []) if c["k"] == "worked_for" and c["origin"] == p.id]
    assert len(cs) == 1
    assert cs[0]["id"] == p.id and cs[0]["origin"] == p.id and cs[0]["tick"] == p.tick and cs[0]["hops"] == 0
    for _ in range(5):
        assert check.step() == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
