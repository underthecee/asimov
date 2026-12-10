"""make-work-real step 2 (plan/economy-work-real-plan.md): sources and timed work. Behind `work`, an optional key of
the goods stake: a new trade (the woodcutter, a keyed share of the crafters), trees that hold wood and regrow at
dawn, field plots, a unit of work done by standing at a source for its `effort`, and the player's own act work_at.
A world without the key is 95's."""
import json

import pytest

from asiimov import goods as G
from asiimov.inhabitant import view, welcome_world
from asiimov.invariants import (Checker, goods_log_violations, source_log_violations, source_violations,
                                state_violations)
from asiimov.live import LiveRunner
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.rng import Rng
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from asiimov.sim_base import WORKPLACE
from asiimov.verbs import GOODS_ACTS, PLAYER_ACTIONS, VERBS, WORK_ACTS
from asiimov.worldmap import REACH, near, place_at
from test_goods import saved

TREE, PLOT = G.WORK_DEFAULTS["sources"]["tree"], G.WORK_DEFAULTS["sources"]["plot"]
NOON = TICKS_PER_DAY // 2 + 6


def world(seed=1, agents=100, work=True, stall=True):
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(stall, stall, work=work)}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def checked(sim, until):
    c, bad = Checker(sim), []
    while sim.state["tick"] < until:
        bad += c.step()
    return bad


def trees(sim):
    return [r for r in sim.state["sources"]["list"] if r["kind"] == "tree"]


def played(seed=1, agents=25, role="guard"):
    """A work world at midday with a `role`'s body held by a player. (sim, the body)."""
    sim = world(seed, agents)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"])
    sim.step([{"kind": "possess", "agent": me["id"]}])
    me["sleep_tick"] = sim.state["tick"] + 600
    return sim, me


def walk_to(sim, me, r, steps=300):
    """Walk the body to source `r` and empty it of other workers' places, so the next act finds it free."""
    for _ in range(steps):
        if near(sim.tile(me), r["at"], REACH) and me["route"] is None:
            return
        sim.step([{"kind": "act", "action": "walk", "to": r["at"]}])
    raise AssertionError(f"{me['name']} never reached source {r['id']}")


def do(sim, source, **more):
    """Step once with a work_at on `source`. Returns its receipt."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "work_at", "source": source, **more}])
    assert not state_violations(sim) + source_violations(sim)
    return next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "work_at")


# ------------------------------------------------------------------ the stake
def test_work_is_an_optional_key_of_the_goods_stake():
    assert G.stake() == G.DEFAULTS and "work" not in G.stake(True, True, True)
    st = G.stake(True, True, work=True)
    assert G.check(st) is None and st["work"] == G.WORK_DEFAULTS
    wood = st["items"]["wood"]
    assert wood["maker"] == "woodcutter" and wood["price"] == G.WORK_PRICE["wood"] == 3
    # it buys remedies as every trade does; its own tool (the axe) comes with step 3, so it needs no tools yet
    assert "woodcutter" not in st["items"]["tools"]["users"] and "woodcutter" in st["items"]["remedy"]["users"]
    assert "woodcutter" not in wood["users"] and G.DEFAULTS["items"]["wood"]["maker"] == "farmer"  # the table is whole
    assert WORKPLACE["woodcutter"] == "woods"


@pytest.mark.parametrize("path, value", [
    (("jobs", "woodcutter", "pct"), 0), (("jobs", "woodcutter", "pct"), 101), (("jobs", "woodcutter", "of"), 3),
    (("sources", "tree", "effort"), 0), (("sources", "tree", "room"), "2"), (("sources", "tree", "regrow"), -1),
    (("sources", "tree", "gives"), 0), (("sources", "tree", "good"), "tools"), (("sources", "plot", "job"), "woodcutter"),
    (("sources", "tree", "more"), 1)])
def test_a_bad_work_row_is_refused(path, value):
    st = json.loads(json.dumps(G.stake(True, work=True)))
    row = st["work"]
    for k in path[:-1]:
        row = row[k]
    row[path[-1]] = value
    assert G.check(st) is not None and G.check(st).startswith("goods: ")


def test_a_bad_work_key_is_refused():
    for bad in ({}, {"jobs": {}}, {"jobs": {}, "sources": {}}, 1,
                {"jobs": {"miner": {"of": "crafter", "pct": 5}}, "sources": G.WORK_DEFAULTS["sources"]}):
        assert G.check({**G.stake(True, work=True), "work": bad}) is not None


# ------------------------------------------------------------------ who takes the new trade
def test_woodcutters_are_a_keyed_share_of_the_crafters_and_nobody_else_moves():
    off, on = world(work=False), world()
    before = {a["id"]: a["role"] for a in off.state["agents"]}
    after = {a["id"]: a["role"] for a in on.state["agents"]}
    moved = {i for i in before if before[i] != after[i]}
    assert moved and all(before[i] == "crafter" and after[i] == "woodcutter" for i in moved)
    at = Rng(1).at
    crafters = [i for i, r in before.items() if r == "crafter"]
    want = -(-len(crafters) * G.WORK_DEFAULTS["jobs"]["woodcutter"]["pct"] // 100)  # the share, rounded up
    assert moved == set(sorted(crafters, key=lambda i: (at("jobs:woodcutter", i, 0, 999999), i))[:want])
    # everything else about the people is the world's without the key
    strip = lambda a: {k: v for k, v in a.items() if k not in ("role", "inv", "src")}  # noqa: E731
    assert [strip(a) for a in off.events[0].data["population"]["agents"]] == \
           [strip(a) for a in on.events[0].data["population"]["agents"]]


@pytest.mark.parametrize("agents", [12, 25, 50, 100])
def test_a_village_is_born_with_its_share_of_woodcutters_one_at_least_and_never_its_last_crafter(agents):
    pct = G.WORK_DEFAULTS["jobs"]["woodcutter"]["pct"]
    for seed in range(1, 9):
        was = sum(a["role"] == "crafter" for a in world(seed, agents, work=False).state["agents"])
        sim = world(seed, agents)
        cut = sum(a["role"] == "woodcutter" for a in sim.state["agents"])
        left = sum(a["role"] == "crafter" for a in sim.state["agents"])
        assert cut + left == was
        assert cut == (min(was - 1, max(1, -(-was * pct // 100))) if was >= 2 else 0), (seed, was, cut)
        assert left >= 1 or was == 0


def test_a_lone_woodcutter_is_gone_to_again_after_it_once_had_none():
    """The step 2 measure: in a 25-villager world a buyer whose only maker once had none to sell never tried again,
    and so never reached the stall either. No wood moved after the first days."""
    sim = world(3, 25)
    assert sum(a["role"] == "woodcutter" for a in sim.state["agents"]) == 1
    assert checked(sim, 12 * TICKS_PER_DAY) == []
    late = [e for e in sim.events if e.tick >= 8 * TICKS_PER_DAY and e.kind == "receipt" and e.data.get("ok")
            and "wood" in (e.data.get("goods") or {})]
    assert len(late) >= 4, len(late)
    assert any(a.get("supply_failed", {}).get("woodcutter") for a in sim.state["agents"])  # and one did fail first


def test_the_draw_is_made_once_and_genesis_records_it():
    sim = world()
    pop = sim.events[0].data["population"]
    assert [a["role"] for a in pop["agents"]] == [a["role"] for a in sim.state["agents"]]
    assert G.assign_jobs(pop, sim.rng.at) == pop  # a replay or a resume that goes through it again changes nothing
    again = Sim(1, 100, StubMind(), genesis=json.loads(json.dumps(pop)))
    assert again.events[0].to_json() == sim.events[0].to_json()


def test_a_world_without_the_key_has_no_sources_and_nobody_of_the_new_trade():
    sim = world(work=False)
    bad = checked(sim, TICKS_PER_DAY)
    assert bad == [] and "sources" not in sim.state
    assert all(a["role"] != "woodcutter" and "src" not in a for a in sim.state["agents"])
    assert not [e for e in sim.events if e.kind in ("sources", "regrew") or "source" in e.data]
    assert sim.events[0].data["population"]["agents"] == \
        Sim(1, 100, StubMind(), genesis={**generate_population(1, 100), "stakes": sim.state["stakes"]}).events[0].data["population"]["agents"]


# ------------------------------------------------------------------ the sources
@pytest.mark.parametrize("seed, agents", [(1, 100), (3, 25), (2, 12)])
def test_each_kind_has_one_source_for_every_per_of_its_trade_on_its_own_tile(seed, agents):
    sim = world(seed, agents)
    ls = sim.state["sources"]["list"]
    assert sim.events[1].kind == "sources" and sim.events[1].parents == [0]
    assert [{k: v for k, v in r.items() if k != "by"} for r in ls] == sim.events[1].data["sources"]
    for kind, row in G.WORK_DEFAULTS["sources"].items():
        n = sum(a["role"] == row["job"] for a in sim.state["agents"])
        mine = [r for r in ls if r["kind"] == kind]
        assert len(mine) == max(1, -(-n // row["per"]))
        assert all(place_at(sim.map, r["at"]) == row["place"] for r in mine)
        assert all(("stock" in r) == ("good" in row) and r.get("stock", row.get("stock")) == row.get("stock") for r in mine)
    assert len({tuple(r["at"]) for r in ls}) == len(ls) and [r["id"] for r in ls] == list(range(len(ls)))
    assert source_violations(sim) == [] and source_log_violations(sim.events) == []


def test_the_same_seed_puts_the_sources_on_the_same_tiles():
    assert world(4, 50).events[1].to_json() == world(4, 50).events[1].to_json()
    assert world(4, 50).events[1].data != world(5, 50).events[1].data


# ------------------------------------------------------------------ timed work
def test_wood_comes_only_from_a_tree_at_the_trees_pace():
    sim = world()
    assert checked(sim, 3 * TICKS_PER_DAY) == []
    roles = {a["id"]: a["role"] for a in sim.state["agents"]}
    made = [e for e in sim.events if e.kind == "made" and "wood" in e.data["goods"]]
    assert len(made) > 20
    assert all("source" in e.data and roles[e.actor] == "woodcutter" and list(e.data["goods"]) == ["wood"]
               and 1 <= e.data["goods"]["wood"] <= TREE["gives"] for e in made)  # fewer where its hands or the tree hold less
    assert any(e.data["goods"]["wood"] == TREE["gives"] for e in made)
    kinds = {r["id"]: r["kind"] for r in sim.state["sources"]["list"]}
    assert all(kinds[e.data["source"]] == "tree" for e in made)
    # nobody finishes a unit faster than its effort at the fastest pace a body has (a tick's rate is 600 at most)
    by = {}
    for e in made:
        by.setdefault(e.actor, []).append(e.tick)
    assert all(b - a >= 1 for ticks in by.values() for a, b in zip(ticks, ticks[1:]))
    days = 3
    assert max(len(t) for t in by.values()) <= days * TICKS_PER_DAY * 600 // TREE["effort"]


def test_a_woodcutter_earns_no_wage_and_lives_by_selling_its_wood():
    sim = world()
    assert checked(sim, 3 * TICKS_PER_DAY) == []
    cutters = {a["id"] for a in sim.state["agents"] if a["role"] == "woodcutter"}
    assert not [e for e in sim.events if e.kind == "produce" and e.actor in cutters]
    sold = [e for e in sim.events if e.kind == "sell_good" and e.actor in cutters]
    assert sold and all("wood" in e.data["goods"] and e.data["coin"] >= 1 for e in sold)
    crafters = {a["id"] for a in sim.state["agents"] if a["role"] == "crafter"}
    assert [e for e in sim.events if e.kind == "produce" and e.actor in crafters and e.data.get("coin")]


def test_a_farmers_food_names_its_plot():
    sim = world()
    assert checked(sim, 2 * TICKS_PER_DAY) == []
    roles = {a["id"]: a["role"] for a in sim.state["agents"]}
    kinds = {r["id"]: r["kind"] for r in sim.state["sources"]["list"]}
    food = [e for e in sim.events if e.kind == "produce" and "food" in e.data and roles[e.actor] == "farmer"]
    assert len(food) > 20 and all(kinds[e.data["source"]] == "plot" for e in food)


def test_a_source_takes_no_more_bodies_than_its_room_and_a_body_keeps_its_place():
    sim = world()
    c, bad, most, kept = Checker(sim), [], 0, 0
    last = {}
    while sim.state["tick"] < 2 * TICKS_PER_DAY:
        bad += c.step()
        for r in sim.state["sources"]["list"]:
            now = sim.working_at(r)
            most = max(most, len(now))
            assert len(now) <= G.WORK_DEFAULTS["sources"][r["kind"]]["room"]
            kept += sum(i in last.get(r["id"], ()) for i in now)
            last[r["id"]] = now
    assert bad == [] and most == 2 and kept > 100


def test_a_villager_at_work_on_a_source_stands_beside_it():
    sim = world()
    sim.run_until(NOON)
    seen = 0
    for _ in range(30):
        sim.step()
        people = {a["id"]: a for a in sim.state["agents"]}
        for r in sim.state["sources"]["list"]:
            spots = []
            for i in sim.working_at(r):
                a = people[i]
                if a["activity"] == "work" and a["route"] is None and a["src"] == r["id"]:
                    assert near(sim.tile(a), r["at"], REACH), (a["id"], sim.tile(a), r)
                    assert place_at(sim.map, sim.tile(a)) == a["place"]
                    spots.append(tuple(sim.tile(a)))
                    seen += 1
            assert len(spots) == len(set(spots)) or tuple(r["at"]) in spots  # each its own tile, where the place has one
    assert seen > 200
    cutter = next(a for a in sim.state["agents"] if a["role"] == "woodcutter")
    sim.run_until(TICKS_PER_DAY + 10)  # asleep at home, it is on its slot there
    assert not any(near(sim.tile(cutter), r["at"], REACH) for r in trees(sim))


def test_a_tree_runs_out_and_grows_back_at_dawn():
    sim = world()
    t = trees(sim)[0]
    t["stock"] = 1
    sim.run_until(TICKS_PER_DAY - 1)
    assert t["stock"] == 0  # cut once, and nobody cuts an empty tree
    n = len(sim.events)
    sim.run_until(TICKS_PER_DAY + 40)
    grew = [e for e in sim.events[n:] if e.kind == "regrew"]
    assert len(grew) == 1 and grew[0].data["sources"][str(t["id"])] == TREE["regrow"]
    assert all(v <= TREE["stock"] for v in grew[0].data["sources"].values())
    assert source_violations(sim) == []


def test_a_full_tree_does_not_grow_and_no_event_says_it_did():
    sim = world(agents=12)
    for a in sim.state["agents"]:
        if a["role"] == "woodcutter":
            a["role"] = "guard"  # nobody cuts
    sim.run_until(2 * TICKS_PER_DAY)
    assert not [e for e in sim.events if e.kind == "regrew"]
    assert all(t["stock"] == TREE["stock"] for t in trees(sim))


# ------------------------------------------------------------------ the player's act
def test_work_at_is_the_players_alone_and_names_a_source():
    assert WORK_ACTS == ("work_at",) and set(WORK_ACTS) <= set(GOODS_ACTS) <= set(PLAYER_ACTIONS)
    assert VERBS["work_at"]["who"] == ("player",) and VERBS["work_at"]["takes"] == "source"


def test_the_view_shows_the_sources_in_sight_and_offers_those_in_reach():
    sim, me = played()
    w = welcome_world(sim, me["id"])
    assert {r["kind"] for r in w["sources"]} == {"tree", "plot"} and w["jobs"][0]["role"] == "woodcutter"
    tree = next(r for r in w["sources"] if r["kind"] == "tree")
    assert tree["label"] == "Cut wood from this tree" and tree["effort"] == TREE["effort"] and tree["good"] == "wood"
    t = trees(sim)[-1]
    assert "work_at" not in view(sim, me["id"])["offer"]
    walk_to(sim, me, t)
    t.pop("by", None)
    v = view(sim, me["id"])
    row = next(r for r in v["sources"] if r["id"] == t["id"])
    assert row == {"id": t["id"], "kind": "tree", "pos": t["at"], "room": TREE["room"], "working": 0, "stock": t["stock"]}
    assert t["id"] in v["offer"]["work_at"] and "work" not in v
    off = world(work=False)
    off.run_until(NOON)
    v0 = view(off, 0)
    assert "sources" not in v0 and "work" not in v0 and "work_at" not in v0["offer"]
    assert "sources" not in welcome_world(off, 0)


def test_a_played_body_cuts_wood_at_the_trees_pace_whatever_its_trade():
    sim, me = played(role="guard")
    t = trees(sim)[-1]
    walk_to(sim, me, t)
    t.pop("by", None)
    had, stock = me["inv"].get("wood", 0), t["stock"]
    r = do(sim, t["id"])
    assert r.data["ok"] and r.data["why"] == "started" and r.data["source"] == t["id"] and r.data["effort"] == TREE["effort"]
    ticks = 0
    while me["inv"].get("wood", 0) == had:
        v = view(sim, me["id"])
        assert v["work"]["source"] == t["id"] and v["work"]["of"] == TREE["effort"] and 0 <= v["work"]["progress"] < TREE["effort"]
        sim.step()
        ticks += 1
        assert ticks < 40
    assert me["inv"]["wood"] == had + TREE["gives"] and t["stock"] == stock - TREE["gives"]
    assert ticks >= TREE["effort"] // 600  # never faster than the fastest pace a body has
    made = [e for e in sim.events if e.kind == "made" and e.actor == me["id"]][-1]
    assert made.data == {"goods": {"wood": TREE["gives"]}, "source": t["id"]}
    assert source_log_violations(sim.events) == [] and goods_log_violations(sim.events) == []


def test_sending_the_act_every_tick_cuts_no_more_than_sending_it_once_an_hour():
    def cut(every):
        sim, me = played(role="guard")
        t = trees(sim)[-1]
        walk_to(sim, me, t)
        start = me["inv"].get("wood", 0)
        t["by"] = []
        for k in range(36):
            t["by"] = [x for x in t["by"] if x[0] == me["id"]]  # the tree is the body's alone for the count
            sim.step([{"kind": "act", "action": "work_at", "source": t["id"]}] if k % every == 0 else [])
        return me["inv"].get("wood", 0) - start
    spam, hourly = cut(1), cut(6)
    assert hourly > 0 and spam <= hourly


@pytest.mark.parametrize("why", ["nothing there", "not in reach", "nothing left", "no room", "all you can carry"])
def test_work_at_is_refused_with_its_reason(why):
    sim, me = played(role="guard")
    t = trees(sim)[-1]
    sid = t["id"]
    if why == "nothing there":
        sid = len(sim.state["sources"]["list"])
    elif why != "not in reach":
        walk_to(sim, me, t)
        t.pop("by", None)
    if why == "nothing left":
        t["stock"] = 0
    elif why == "no room":
        others = [a["id"] for a in sim.state["agents"] if a["id"] != me["id"]][:TREE["room"]]
        t["by"] = [[i, sim.state["tick"]] for i in others]
    elif why == "all you can carry":
        me["inv"]["wood"] = sim._goods()["items"]["wood"]["hold"]
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "work_at", "source": sid}])
    r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "work_at")
    assert not r.data["ok"] and r.data["why"] == why and r.data["source"] == sid
    assert me["override"] is None or me["override"]["do"] != "work_at"
    assert why in VERBS["work_at"]["reasons"]


def test_the_work_ends_with_a_receipt_when_the_tree_runs_out():
    sim, me = played(role="guard")
    t = trees(sim)[-1]
    walk_to(sim, me, t)
    t.pop("by", None)
    t["stock"] = 1
    assert do(sim, t["id"]).data["ok"]
    n = len(sim.events)
    for _ in range(40):
        t["by"] = [x for x in t.get("by", []) if x[0] == me["id"]]
        sim.step()
        if t["stock"] == 0 and (me["override"] is None or me["override"]["do"] != "work_at"):
            break
    ends = [e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "work_at"]
    assert t["stock"] == 0 and ends and not ends[-1].data["ok"] and ends[-1].data["why"] == "nothing left"


@pytest.mark.parametrize("how", ["release", "possess another"])
def test_the_work_ends_when_the_player_lets_go_of_the_body(how):
    """Review of #210 (F1): a freed villager went on cutting by the player's order, and the Checker flagged its
    step every tick. A player-only step never outlives the player (verbs.PLAYER_STEPS)."""
    from asiimov.verbs import PLAYER_STEPS
    assert set(WORK_ACTS) <= set(PLAYER_STEPS)
    sim, me = played(role="guard")
    t = trees(sim)[-1]
    walk_to(sim, me, t)
    t.pop("by", None)
    assert do(sim, t["id"]).data["ok"]
    ck = Checker(sim)
    assert ck.step() == [] and me["override"]["do"] == "work_at"
    other = next(a for a in sim.state["agents"] if a["id"] != me["id"] and not a["asleep"])
    bad = ck.step([{"kind": "release"}] if how == "release" else [{"kind": "possess", "agent": other["id"]}])
    assert me["override"] is None or me["override"]["do"] != "work_at"
    had, n = me["inv"].get("wood", 0), len(sim.events)
    for _ in range(12):
        bad += ck.step()
    assert bad == []
    assert me["inv"].get("wood", 0) == had  # a guard, freed, cuts no wood
    assert not [e for e in sim.events[n:] if e.kind == "made" and e.actor == me["id"]]


def test_a_world_where_the_player_lets_go_mid_work_replays_from_its_saved_log():
    """Nothing set by hand: a body walks to a tree, starts work, and is let go two ticks later."""
    sim = world(3, 25)
    ck = Checker(sim)
    bad = []
    while sim.state["tick"] < NOON:
        bad += ck.step()
    me = next(a for a in sim.state["agents"] if a["role"] == "trader" and not a["asleep"])
    bad += ck.step([{"kind": "possess", "agent": me["id"]}])
    t = trees(sim)[0]
    for _ in range(300):
        if t["id"] in view(sim, me["id"])["offer"].get("work_at", []):
            break
        bad += ck.step([{"kind": "act", "action": "walk", "to": t["at"]}])
    bad += ck.step([{"kind": "act", "action": "work_at", "source": t["id"]}])
    bad += ck.step()
    assert me["override"]["do"] == "work_at"
    bad += ck.step([{"kind": "release"}])
    for _ in range(24):
        bad += ck.step()
    assert bad == [] and me["override"] is None or me["override"]["do"] != "work_at"
    assert bad == []
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_a_goods_world_without_the_key_refuses_the_act():
    sim = world(work=False)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "guard" and not a["asleep"])
    sim.step([{"kind": "possess", "agent": me["id"]}])
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "work_at", "source": 0}])
    r = next(e for e in sim.events[n:] if e.kind == "receipt")
    assert not r.data["ok"] and r.data["why"] == "nothing there"


def test_only_work_at_names_a_source():
    sim, me = played()
    for act in ({"action": "work_at"}, {"action": "work_at", "source": "tree"}, {"action": "work_at", "source": -1},
                {"action": "work_at", "source": 0, "target": 2}, {"action": "work", "source": 0},
                {"action": "work_at", "source": True}):
        with pytest.raises(ValueError):
            sim.step([{"kind": "act", **act}])


def test_the_live_server_takes_a_source_on_work_at_and_on_nothing_else(tmp_path):
    r = LiveRunner(str(tmp_path / "w"), StubMind(), 3, 25, goods=G.stake(True, work=True))
    assert r.verbs()["act"]["source"] == [0, len(r.sim.state["sources"]["list"]) - 1]
    assert "source" not in LiveRunner(str(tmp_path / "x"), StubMind(), 3, 25, goods=G.stake(True)).verbs()["act"]
    why = lambda args: r._check({"verb": "act", "args": args, "seen_tick": r.sim.state["tick"]}, "god")[1]  # noqa: E731
    assert why({"action": "work_at", "source": 0}) != "bad_args"
    for args in ({"action": "work_at"}, {"action": "work_at", "source": "0"}, {"action": "work_at", "source": -1},
                 {"action": "work_at", "source": 0, "target": 2}, {"action": "work", "source": 0}):
        assert why(args) == "bad_args", args


# ------------------------------------------------------------------ a world stays whole
@pytest.mark.parametrize("seed, agents, days", [(1, 100, 4), (3, 25, 6), (2, 12, 4)])
def test_a_work_world_runs_clean_and_replays_from_its_saved_log(seed, agents, days):
    sim = world(seed, agents)
    assert checked(sim, days * TICKS_PER_DAY) == []
    sim.finish()
    assert source_log_violations(sim.events) == [] and goods_log_violations(sim.events) == []
    assert [e for e in sim.events if e.kind == "made" and "source" in e.data]
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it


@pytest.mark.parametrize("seed, agents", [(2, 100), (3, 25)])
def test_a_work_world_with_a_player_working_every_source_it_can_runs_clean_and_replays(seed, agents):
    """Nothing set by hand: a body is taken at midday and, for two days, walks between a tree and a plot and works
    whichever its view offers, sending the act every third tick. The Checker reads every tick; the log replays."""
    sim = world(seed, agents)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "trader" and not a["asleep"])
    ck = Checker(sim)
    bad = ck.step([{"kind": "possess", "agent": me["id"]}])
    ls = sim.state["sources"]["list"]
    goals = [next(r for r in ls if r["kind"] == "tree"), next(r for r in ls if r["kind"] == "plot")]
    sent = 0
    while sim.state["tick"] < NOON + 2 * TICKS_PER_DAY:
        v, act = view(sim, me["id"]), None
        goal = goals[(sim.state["tick"] // 72) % 2]
        can = v["offer"].get("work_at", [])
        if v["asleep"]:
            pass
        elif can and sim.state["tick"] % 3 == 0:
            act = {"action": "work_at", "source": goal["id"] if goal["id"] in can else can[0]}
            sent += 1
        elif not near(sim.tile(me), goal["at"], REACH) and "work" not in v:
            act = {"action": "walk", "to": goal["at"]}
        bad += ck.step([{"kind": "act", **act}] if act else [])
    assert bad == [] and sent > 20, (bad[:3], sent)
    mine = [e for e in sim.events if e.actor == me["id"] and "source" in e.data and e.kind in ("made", "produce")]
    assert {e.kind for e in mine} == {"made", "produce"}, [e.kind for e in mine]
    assert source_log_violations(sim.events) == [] and goods_log_violations(sim.events) == []
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


# ------------------------------------------------------------------ the checks catch a broken ledger
def test_the_checks_catch_wood_from_nowhere_and_a_stock_that_moved_unseen():
    sim = world(3, 25)
    assert checked(sim, TICKS_PER_DAY + 60) == []
    c = Checker(sim)
    t = trees(sim)[0]
    t["stock"] = TREE["stock"] + 1
    assert any("source" in b for b in c.step())
    t["stock"] = TREE["stock"]
    cutter = next(a for a in sim.state["agents"] if a["role"] == "woodcutter")
    n = len(sim.events)
    cutter["inv"]["wood"] = cutter["inv"].get("wood", 0) + 1
    sim._emit("made", "rule", cutter["id"], {"goods": {"wood": 1}}, [cutter["plan_event"]])
    assert any("made" in b for b in goods_log_violations(sim.events, n))
    held = {r["id"]: r.get("stock") for r in sim.state["sources"]["list"]}
    sim._emit("made", "rule", cutter["id"], {"goods": {"wood": 5}, "source": t["id"]}, [cutter["plan_event"]])
    assert any("made" in b for b in source_log_violations(sim.events, n, held))
    sim._emit("regrew", "rule", None, {"sources": {str(t["id"]): TREE["stock"]}}, [1])
    assert any("regrew" in b for b in source_log_violations(sim.events, n, held))


# ------------------------------------------------------------------ the live server's flags
def test_the_flag_starts_a_work_world_and_stays_out_of_the_preset(monkeypatch, tmp_path):
    from asiimov import live
    from test_sandbox_preset import started
    seen = started(monkeypatch, tmp_path / "w", ["--goods", "--goods-stall", "--goods-work"])
    assert seen["stakes"]["goods"]["work"] == G.WORK_DEFAULTS and "goods_work" not in live.SANDBOX
    assert "work" not in started(monkeypatch, tmp_path / "s", ["--sandbox"])["stakes"]["goods"]
    with pytest.raises(SystemExit, match="started without --goods --goods-work"):
        started(monkeypatch, tmp_path / "s", ["--sandbox", "--goods-work"])


@pytest.mark.parametrize("part", ["stall", "purse", "choose", "work"])
def test_a_goods_part_without_goods_is_refused_before_a_world_is_made(monkeypatch, tmp_path, part):
    from test_sandbox_preset import started
    with pytest.raises(SystemExit, match=f"--goods-{part} goes with --goods"):
        started(monkeypatch, tmp_path / "w", [f"--goods-{part}"])
    assert not (tmp_path / "w").exists()
