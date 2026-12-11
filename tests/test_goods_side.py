"""make-work-real step 5a (plan/economy-work-real-plan.md, "Step 5a: side work"; Steering 2026-12-10 22:29Z and
23:45Z): labour follows what the village is short of. Behind `side`, an optional key of the goods stake in a world
with work and the goods stall: any working adult may work another trade's source by work_at's rules, paid only by
what the unit makes; the source's own trade comes first, and a held body is never moved by rule. Until minds choose
it, a rule takes it up for an idle maker, and for anyone short of an input it can't pay for. Every source worker logs
the source it takes up, and the Checker binds where it stands and what it makes to that source."""
import json

import pytest

from asiimov import goods as G
from asiimov.events import Event
from asiimov.invariants import Bodies, Checker, goods_log_violations, source_log_violations, state_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from asiimov.sim_base import WORKPLACE
from test_goods import saved

NOON = TICKS_PER_DAY // 2 + 6
SIDE_KINDS = ("side", "took_up", "left")


def world(seed=1, agents=25, side=True, **row):
    """A goods world with work, wear, each trade's own tool and the stall; `side` on unless asked. `row`: settings of
    the tree's row (a scarcer wood, for a world where it runs short)."""
    g = G.stake(True, True, work=True, wear=True, split=True, side=side)
    g["work"]["sources"]["tree"].update(row)
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": g}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def checked(sim, until, acts=None):
    c, bad = Checker(sim), []
    while sim.state["tick"] < until:
        bad += c.step(acts(sim) if acts else [])
    return bad


def one(sim, role, k=0):
    return [a for a in sim.state["agents"] if a["role"] == role][k]


def at_work(sim, role):
    """Step until a villager of `role` is at work at its workplace (not walking), and return it."""
    for _ in range(TICKS_PER_DAY):
        for a in sim.state["agents"]:
            if a["role"] == role and a["activity"] == "work" and a["place"] == WORKPLACE[role] and a["route"] is None:
                return a
        sim.step()
    raise AssertionError(f"no {role} at work")


def trees(sim):
    return [r for r in sim.state["sources"]["list"] if r["kind"] == "tree"]


# ------------------------------------------------------------------ the stake
def test_side_is_an_optional_key_that_needs_work_and_the_stall():
    assert "side" not in G.stake(True, True, work=True)
    st = G.stake(True, True, work=True, side=True)
    assert st["side"] == 1 and G.check(st) is None
    assert "side is 1" in G.check({**G.stake(True, True), "side": 1})  # no work
    assert "side is 1" in G.check({**G.stake(False, True, work=True), "side": 1})  # no stall
    assert "side is 1" in G.check({**st, "side": 2})


def test_a_world_without_the_key_logs_no_side_work():
    sim = world(side=False)
    sim.run_until(3 * TICKS_PER_DAY)
    assert not sim._side() and not [e for e in sim.events if e.kind in SIDE_KINDS]
    assert all("side" not in a for a in sim.state["agents"])
    for kind in ("took_up", "left"):  # and the log check refuses one there
        sim._emit(kind, "rule", 0, {"source": 0}, [])
        assert any(kind in b for b in source_log_violations(sim.events))


# ------------------------------------------------------------------ the rule's fallback
def idle_maker(sim, wood_short=True):
    """A toolmaker at work, stopped at a full hold with a full stall, the wood stall empty (dear) when `wood_short`."""
    c = at_work(sim, "crafter")
    items, stall = sim._goods()["items"], sim.state["goods_stall"]
    for g in sim._goods_made("crafter"):
        c["inv"][g] = items[g]["hold"]
        stall[g]["stock"] = sim._stall_cap(g)[0]
    if wood_short:
        stall["wood"]["stock"] = 0
    return c


def test_a_stopped_maker_takes_up_a_tree_while_wood_is_short_and_lives_by_what_it_cuts():
    sim = world(seed=1)
    sim.run_until(NOON - 6)
    c = idle_maker(sim)
    n, coin = len(sim.events), c["inv"]["coin"]
    for _ in range(12):
        sim.state["goods_stall"]["wood"]["stock"] = 0
        for g in sim._goods_made("crafter"):  # still nothing to do at its bench
            sim.state["goods_stall"][g]["stock"] = sim._stall_cap(g)[0]
        sim.step()
    mine = [e for e in sim.events[n:] if e.actor == c["id"]]
    went = [e for e in mine if e.kind == "side"]
    assert went and went[0].data == {"kind": "tree"}, [e.kind for e in mine][:20]
    took = [e for e in mine if e.kind == "took_up"]
    assert took and sim.source(took[0].data["source"])["kind"] == "tree"
    assert c["place"] == "woods" or any(e.kind == "activity" and e.data["place"] == "woods" for e in mine)
    assert not [e for e in mine if e.kind == "produce" and "coin" in e.data]  # no wage away from its bench


def test_a_maker_with_work_at_its_bench_stays_there():
    sim = world(seed=1)
    sim.run_until(NOON - 6)
    c = one(sim, "crafter")
    items = sim._goods()["items"]
    for g in sim._goods_made("crafter"):
        c["inv"][g] = 0
    c["inv"]["wood"] = items["wood"]["hold"]
    n = len(sim.events)
    sim.run_until(NOON + 12)
    assert not [e for e in sim.events[n:] if e.actor == c["id"] and e.kind == "side"]


def short_of_wood_and_coin(sim, v, days=2):
    """Step `days` with villager `v` holding no wood it didn't cut itself and its household no coin (the purse's path)."""
    n = len(sim.events)
    kin = [a for a in sim.state["agents"] if a["family"] == v["family"]]
    for _ in range(days * TICKS_PER_DAY):
        if not v.get("side"):
            v["inv"]["wood"] = 0
            v.get("inuse", {}).pop("wood", None)
        for a in kin:
            a["inv"]["coin"] = 0
        sim.step()
    return [e for e in sim.events[n:] if e.actor == v["id"]]


def test_a_maker_short_of_an_input_it_cannot_pay_for_cuts_its_own():
    """The poor maker's path (plan 23:44Z): a starved maker takes up the input it lacks and can't pay for."""
    sim = world(seed=1, per=1)  # a tree for each woodcutter: room for one more beside them
    sim.run_until(NOON - 6)
    mine = short_of_wood_and_coin(sim, at_work(sim, "crafter"))
    assert {"kind": "tree"} in [e.data for e in mine if e.kind == "side"]
    took = [e.data["source"] for e in mine if e.kind == "took_up"]
    assert took and any(e.kind == "made" and e.data.get("source") in took for e in mine)  # it cut wood for itself


def test_a_guard_short_of_wood_it_cannot_pay_for_stays_at_its_post():
    """Steering 2026-12-11 02:32Z: makers only. The any-adult path (23:45Z Q3) made hunger worse; a guard's or a
    healer's input short of its price goes to 5b. Farmers, guards and traders never leave by rule."""
    sim = world(seed=1, per=1)
    assert "guard" in sim._goods()["items"]["wood"]["users"]  # a guard's watch burns wood
    sim.run_until(NOON - 6)
    mine = short_of_wood_and_coin(sim, at_work(sim, "guard"))
    assert not [e for e in mine if e.kind in SIDE_KINDS]
    for role in ("farmer", "trader"):
        v = one(sim, role)
        assert not [e for e in sim.events if e.actor == v["id"] and e.kind in SIDE_KINDS[:1]]


def test_nobody_goes_where_nothing_is_short():
    sim = world(seed=1)
    sim.run_until(NOON - 6)
    c = idle_maker(sim, wood_short=False)
    sim.state["goods_stall"]["wood"]["stock"] = sim._stall_cap("wood")[0]
    sim.state["market_food"] = 10 ** 4  # food cheap: no plot either
    n = len(sim.events)
    sim.step()
    assert not [e for e in sim.events[n:] if e.actor == c["id"] and e.kind == "side"]


# ------------------------------------------------------------------ own trade first; the held body
def full_tree(sim, *bodies):
    """One tree with `bodies` on it, in order, as the engine keeps them."""
    t = trees(sim)[0]
    t["by"] = [[b["id"], sim.state["tick"]] for b in bodies]
    t["stock"] = max(t["stock"], 5)
    return t


def test_its_own_trade_takes_the_spot_of_the_side_worker_who_came_last():
    sim = world(seed=2, agents=100)
    sim.run_until(NOON)
    w0, w1, c = one(sim, "woodcutter", 0), one(sim, "woodcutter", 1), one(sim, "crafter")
    t = full_tree(sim, w0, c)
    room = sim._work()["sources"]["tree"]["room"]
    assert room == 2 and not sim._open(t, one(sim, "crafter", 1))  # full to anyone else of another trade
    assert sim._open(t, w1)  # but not to its own trade: the side worker doesn't count
    w1["activity"], w1["place"] = "work", "woods"
    sim._work_source(w1, t)
    assert [i for i, _ in t["by"]] == [w0["id"], w1["id"]]  # the crafter gave up its spot


def test_a_held_body_is_never_moved_by_rule():
    """Steering 23:45Z: own trade first must not take a player's held body's spot; a villager of the trade that finds
    the source full because of it waits or takes another (and that wait is not one behind a side worker)."""
    sim = world(seed=2, agents=100)
    sim.run_until(NOON)
    me, w0, w1 = one(sim, "trader"), one(sim, "woodcutter", 0), one(sim, "woodcutter", 1)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    t = full_tree(sim, me, w0)
    assert not sim._open(t, w1)  # the held body counts as much as its own trade does
    t = full_tree(sim, me, one(sim, "crafter"))
    assert sim._open(t, w1)
    sim._work_source(w1, t)
    assert [i for i, _ in t["by"]] == [me["id"], w1["id"]]  # the side worker went; the held body stayed


# ------------------------------------------------------------------ the log and the Checker
def side_world(seed=1, agents=25, days=6):
    """A world where wood runs short (one slow tree for every woodcutter), so side work happens."""
    sim = world(seed, agents, per=4, regrow=6)
    bad = checked(sim, days * TICKS_PER_DAY)
    return sim, bad


def test_a_side_world_runs_clean_and_replays_from_its_saved_log():
    sim, bad = side_world()
    assert bad == []
    sim.finish()
    assert source_log_violations(sim.events) == [] and goods_log_violations(sim.events) == [] and state_violations(sim) == []
    kinds = {e.kind for e in sim.events}
    assert {"side", "took_up"} <= kinds
    side = {e.actor for e in sim.events if e.kind == "side" and e.data["kind"]}
    assert any(e.kind == "made" and e.actor in side and "source" in e.data for e in sim.events)  # a side worker cut wood
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_every_unit_from_a_source_is_by_a_body_that_took_it_up():
    sim, _ = side_world(days=3)
    took = {}
    for e in sim.events:
        if e.kind == "took_up":
            took[e.actor] = e.data["source"]
        elif e.kind == "left":
            assert took.pop(e.actor) == e.data["source"]
        elif e.kind in ("made", "produce") and "source" in e.data:
            assert took[e.actor] == e.data["source"]


def test_a_unit_from_a_source_it_did_not_take_up_is_flagged():
    sim, _ = side_world(days=2)
    made = next(e for e in sim.events if e.kind == "made" and "source" in e.data)
    other = next(r["id"] for r in trees(sim) if r["id"] != made.data["source"]) if len(trees(sim)) > 1 else None
    events = list(sim.events)
    k = events.index(made)
    if other is not None:  # the same unit, said to be from another tree
        events[k] = Event(made.id, made.tick, "made", made.origin, made.actor, {**made.data, "source": other}, made.parents)
        assert any("who took up" in b for b in source_log_violations(events))
    events[k] = made  # and a left of a source it never took up
    events.append(Event(len(events), sim.state["tick"], "left", "rule", made.actor, {"source": -1}, []))
    assert any("not the source it took up" in b for b in source_log_violations(events))


def at_work_on_a_tree(sim):
    for _ in range(400):
        for a in sim.state["agents"]:
            if a["activity"] == "work" and a["route"] is None and a.get("src") is not None \
                    and sim._source_spot(a) is not None and sim.source(a["src"])["kind"] == "tree":
                return a
        sim.step()
    raise AssertionError("nobody at work on a tree")


def test_the_checker_binds_a_body_at_work_to_the_spots_of_the_source_it_took_up():
    sim, _ = side_world(days=1)
    a = at_work_on_a_tree(sim)
    bodies, where = Bodies(sim), {b["id"]: b["place"] for b in sim.state["agents"]}
    stands = bodies.stands(a["id"], where)
    assert sim.tile(a) in stands  # where the engine stands it
    mine = sim.source(a["src"])
    assert all(max(abs(s[0] - mine["at"][0]), abs(s[1] - mine["at"][1])) <= 1 for s in stands[1:])  # that tree's spots only
    other = next((r for r in trees(sim) if r["id"] != mine["id"] and r["at"] != mine["at"]), None)
    if other is not None:  # a body at another tree's spot is outside what it may stand on
        spots = bodies.src_spots[other["id"]][1]
        assert not [s for s in spots if s in stands and s not in bodies.src_spots[mine["id"]][1]]
    bodies.see(Event(0, sim.state["tick"], "left", "rule", a["id"], {"source": mine["id"]}, []), where)
    assert bodies.stands(a["id"], where) == [bodies.tile(a["id"], where)]  # left it: back to its slot alone


def test_a_newer_took_up_ends_the_old_one_and_the_checker_binds_to_the_new_source():
    """A took_up ends by left, by a newer took_up, or stays open (Steering 2026-12-11 02:25Z): after a newer one, the
    body stands only at the new source's spots and its units must name the new source. The loose per-kind bound of a
    world without side would have let it stand at any tree's spot: the planted error it missed."""
    sim = world(per=1)  # a tree for every woodcutter, so the woods hold more than one
    assert checked(sim, TICKS_PER_DAY) == []
    a = at_work_on_a_tree(sim)
    where = {b["id"]: b["place"] for b in sim.state["agents"]}
    mine = sim.source(a["src"])
    bodies = Bodies(sim)
    other = next(r for r in trees(sim) if r["id"] != mine["id"] and bodies.src_spots[r["id"]][0] == where[a["id"]]
                 and set(map(tuple, bodies.src_spots[r["id"]][1])) - set(map(tuple, bodies.src_spots[mine["id"]][1])))
    only_other = [s for s in bodies.src_spots[other["id"]][1] if s not in bodies.src_spots[mine["id"]][1]]
    only_mine = [s for s in bodies.src_spots[mine["id"]][1] if s not in bodies.src_spots[other["id"]][1]]
    loose = Bodies(sim)
    loose.side = False  # the bound of a world without side: every spot of its trade's kind at that place
    if sim.state["agents"][a["id"]]["role"] == "woodcutter":
        assert all(s in loose.stands(a["id"], where) for s in only_other)
    assert not [s for s in only_other if s in bodies.stands(a["id"], where)]  # not yet: it took up `mine`
    t = sim.state["tick"]
    took = Event(len(sim.events), t, "took_up", "rule", a["id"], {"source": other["id"]}, [])
    bodies.see(took, where)
    stands = bodies.stands(a["id"], where)
    assert all(s in stands for s in only_other) and not [s for s in only_mine if s in stands]
    unit = next(e for e in sim.events if e.kind == "made" and "source" in e.data)
    for src, flagged in ((mine["id"], True), (other["id"], False)):
        made = Event(len(sim.events) + 1, t, "made", unit.origin, a["id"], {**unit.data, "source": src, "n": 1}, [])
        bad = [b for b in source_log_violations(list(sim.events) + [took, made]) if "who took up" in b]
        assert bool(bad) is flagged, (src, bad)


@pytest.mark.parametrize("seed, agents", [(2, 100)])
def test_a_larger_side_world_runs_clean(seed, agents):
    sim, bad = side_world(seed, agents, days=3)
    assert bad == []
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_a_villager_away_on_side_work_is_at_work():
    sim, _ = side_world(days=2)
    away = [a for a in sim.state["agents"] if a.get("side")]
    for a in away:
        assert sim._work()["sources"][a["side"]]["place"] != WORKPLACE[a["role"]] or a["role"] == "farmer"
