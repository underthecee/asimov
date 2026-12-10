"""make-work-real step 3a (plan/economy-work-real-plan.md): tools wear out and are made of wood. Behind `wear`, an
optional key of the goods stake in a world with `work`: a tool wears with every finished unit of its holder's work
and breaks at `lasts`; work with none in hand runs at the bare-hand pace; a toolmaker's unit takes wood from its own
stock. A world without the key is 96's."""
import json

import pytest

from asiimov import goods as G
from asiimov.inhabitant import view, welcome_world
from asiimov.invariants import Checker, goods_log_violations, state_violations, wear_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from test_goods import saved

TOOLS = G.WEAR_DEFAULTS["tools"]
LIFE = TOOLS["lasts"] * G.EFFORT
TREE = G.WORK_DEFAULTS["sources"]["tree"]
NOON = TICKS_PER_DAY // 2 + 6


def world(seed=1, agents=25, wear=True, choose=False):
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(True, True, choose, work=True, wear=wear)}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def checked(sim, until):
    c, bad = Checker(sim), []
    while sim.state["tick"] < until:
        bad += c.step()
    return bad


def one(sim, role):
    return next(a for a in sim.state["agents"] if a["role"] == role)


def since(sim, n, kind, **data):
    return [e for e in sim.events[n:] if e.kind == kind and all(e.data.get(k) == v for k, v in data.items())]


# ------------------------------------------------------------------ the stake
def test_wear_is_an_optional_key_of_the_goods_stake_and_needs_work():
    assert "wear" not in G.stake(True, True, work=True)
    st = G.stake(True, True, work=True, wear=True)
    assert G.check(st) is None and st["wear"] == G.WEAR_DEFAULTS
    assert st["items"]["tools"]["users"] == ["farmer", "woodcutter"] and st["items"]["tools"]["price"] == 5
    assert st["items"]["tools"]["price"] > st["items"]["wood"]["price"] * TOOLS["takes"]["wood"]  # worth making
    assert {g: row for g, row in st["items"].items() if g != "tools"} == \
        {g: row for g, row in G.stake(True, True, work=True)["items"].items() if g != "tools"}
    assert "needs work" in G.check(G.stake(True, True, wear=True))
    st["wear"]["tools"]["takes"] = {"wood": 1}
    for bad in ({"lasts": 0}, {"stock": 0}, {"takes": {"wood": 0}}, {"takes": {"tools": 1}}, {"takes": {"remedy": 1}},
                {"takes": {"stone": 1}}):
        assert "wear's tools" in G.check({**st, "wear": {"tools": {**st["wear"]["tools"], **bad}}}), bad
    assert "wear is rows" in G.check({**st, "wear": {"remedy": dict(TOOLS)}})
    assert "wear is rows" in G.check({**st, "wear": {}})


def test_the_stake_and_a_world_started_from_it_do_not_share_their_rows():
    a, b = G.stake(True, True, work=True, wear=True), G.stake(True, True, work=True, wear=True)
    a["wear"]["tools"]["takes"]["wood"] = 9
    assert b["wear"] == G.WEAR_DEFAULTS and G.WEAR_DEFAULTS["tools"]["takes"] == {"wood": 1}


def test_a_wearing_goods_stall_is_sized_by_what_a_day_wears_out():
    st = G.stake(True, True, work=True, wear=True)
    roles = ["farmer"] * 45 + ["woodcutter"] * 5 + ["crafter"] * 15
    day = -(-50 * G.DAY_WORK // TOOLS["lasts"])
    assert G.stall_cap(st, roles, "tools") == (st["stall"]["days"] * day, day)
    assert G.stall_cap(G.stake(True, True, work=True), roles, "tools")[1] == 45 + 0  # a day's stamp: one a user (farmers)


# ------------------------------------------------------------------ wear
def test_a_tool_wears_with_each_finished_unit_and_breaks_at_what_it_lasts():
    sim = world()
    f = one(sim, "farmer")
    assert f["inv"]["tools"] == 1 and "wear" not in f
    n = len(sim.events)
    for i in range(TOOLS["lasts"] - 1):
        sim._wear_unit(f, G.EFFORT)
        assert f["wear"]["tools"] == (i + 1) * G.EFFORT and f["inv"]["tools"] == 1
    assert not since(sim, n, "spent")
    sim._wear_unit(f, G.EFFORT)
    assert f["inv"]["tools"] == 0 and f["wear"]["tools"] == 0
    (e,) = since(sim, n, "spent")
    assert e.actor == f["id"] and e.data == {"goods": {"tools": 1}, "on": "worn"}
    sim._wear_unit(f, G.EFFORT)  # bare hands wear nothing
    assert f["wear"]["tools"] == 0 and len(since(sim, n, "spent")) == 1


def test_wear_follows_the_units_effort_so_a_tool_lasts_a_woodcutter_twice_the_units():
    sim = world()
    w = one(sim, "woodcutter")
    w["inv"]["tools"] = 1
    units = 0
    while w["inv"]["tools"]:
        sim._wear_unit(w, TREE["effort"])
        units += 1
    assert units == LIFE // TREE["effort"] == 2 * TOOLS["lasts"]


def test_a_spare_is_worn_only_after_the_one_in_hand():
    sim = world()
    f = one(sim, "farmer")
    f["inv"]["tools"] = 2
    for _ in range(TOOLS["lasts"]):
        sim._wear_unit(f, G.EFFORT)
    assert f["inv"]["tools"] == 1 and f["wear"]["tools"] == 0


def test_a_trade_that_does_not_use_tools_wears_none():
    sim = world()
    g = one(sim, "guard")
    g["inv"]["tools"] = 1
    for _ in range(2 * TOOLS["lasts"]):
        sim._wear_unit(g, G.EFFORT)
    assert g["inv"]["tools"] == 1 and "wear" not in g


def test_a_world_without_the_key_wears_nothing():
    sim = world(wear=False)
    f = one(sim, "farmer")
    for _ in range(40):
        sim._wear_unit(f, G.EFFORT)
    assert "wear" not in f and sim._wear() == {}


# ------------------------------------------------------------------ pace and the day's stamp
def test_work_without_a_tool_in_hand_goes_at_the_bare_hand_pace():
    sim = world()
    f = one(sim, "farmer")
    tr = sim.state["stakes"]["trade"]
    with_tool = sim._work_rate(f)
    f["inv"]["tools"] = 0
    assert sim._lacks(f, "crafter") and not sim._supplied(f)
    bare = sim._work_rate(f)
    assert 0 < bare < with_tool
    assert bare * (100 + tr["gain_pct"]) // 100 <= with_tool * tr["slow_pct"] // 100 + 2  # the trade stake's two paces


def test_a_tool_is_no_days_stamp_and_a_guards_wood_still_is():
    sim = world()
    f, g = one(sim, "farmer"), one(sim, "guard")
    n = len(sim.events)
    sim._use_inputs(f)
    assert f["inv"]["tools"] == 1 and "inuse" not in f and not since(sim, n, "spent")
    g["inv"]["wood"] = 1
    sim._use_inputs(g)
    (e,) = since(sim, n, "spent")
    assert e.actor == g["id"] and e.data == {"goods": {"wood": 1}, "on": "work"} and g["inv"]["wood"] == 0


# ------------------------------------------------------------------ made of wood
def test_a_tool_takes_wood_from_its_makers_stock():
    sim = world()
    c = one(sim, "crafter")
    c["inv"].update(wood=2, tools=0)
    n = len(sim.events)
    sim._make_good(c)
    took, made = since(sim, n, "spent"), since(sim, n, "made")
    assert [e.data for e in took] == [{"goods": {"wood": 1}, "on": "made"}] and made[0].data == {"goods": {"tools": 1}}
    assert took[0].id in made[0].parents and took[0].id < made[0].id
    assert c["inv"]["wood"] == 1 and c["inv"]["tools"] == 1
    assert goods_log_violations(sim.events) == []


def test_a_bench_with_no_wood_makes_nothing_and_its_work_goes_slowly():
    sim = world()
    c = one(sim, "crafter")
    c["inv"].update(wood=1, tools=0)
    full = sim._work_rate(c)
    c["inv"]["wood"] = 0
    n = len(sim.events)
    for _ in range(5):
        sim._make_good(c)
    assert c["inv"]["tools"] == 0 and c.get("making", 0) == 0 and not since(sim, n, "made")
    assert sim._lacks(c, "woodcutter") and sim._work_rate(c) < full
    sim._use_inputs(c)  # and its wood is no day's stamp: none is used up by turning up
    c["inv"]["wood"] = 1
    sim._use_inputs(c)
    assert c["inv"]["wood"] == 1 and not since(sim, n, "spent")


def test_wood_from_a_tree_takes_nothing():
    sim = world()
    w, tree = one(sim, "woodcutter"), next(r for r in sim.state["sources"]["list"] if r["kind"] == "tree")
    w["inv"]["wood"] = 0
    n = len(sim.events)
    sim._make_good(w, tree)
    assert since(sim, n, "made") and not since(sim, n, "spent")


# ------------------------------------------------------------------ what a run buys
def test_a_user_buys_a_tool_when_it_has_none_and_a_maker_stocks_wood_for_several():
    sim = world()
    f, c = one(sim, "farmer"), one(sim, "crafter")
    assert sim._floor(f, "tools") == 1 and sim._target(f, "tools") == 1 and not sim._lacks(f, "crafter")
    f["inv"]["tools"] = 0
    assert sim._lacks(f, "crafter")
    assert sim._floor(c, "wood") == TOOLS["takes"]["wood"]
    assert sim._target(c, "wood") == TOOLS["takes"]["wood"] * TOOLS["stock"]
    g = one(sim, "guard")
    assert sim._floor(g, "wood") == 1 and sim._target(g, "wood") == sim.state["stakes"]["goods"]["ahead"]


def test_a_farmer_whose_tool_broke_goes_and_buys_another():
    sim = world(1, 25)
    f = one(sim, "farmer")
    sim.run_until(NOON)
    f["inv"]["tools"] = 0
    f["inv"]["coin"] = max(f["inv"]["coin"], 20)
    n = len(sim.events)
    sim.run_until(sim.state["tick"] + 2 * TICKS_PER_DAY)
    got = [e for e in sim.events[n:] if e.kind == "receipt" and e.actor == f["id"] and e.data.get("ok")
           and e.data.get("goods", {}).get("tools")]
    assert got and got[0].data["goods"] == {"tools": 1}  # one: it buys no spare


# ------------------------------------------------------------------ a world stays whole
@pytest.mark.parametrize("seed, agents, days", [(1, 100, 4), (3, 25, 8), (2, 12, 6)])
def test_a_wear_world_runs_clean_and_replays_from_its_saved_log(seed, agents, days):
    sim = world(seed, agents)
    assert checked(sim, days * TICKS_PER_DAY) == []
    sim.finish()
    assert goods_log_violations(sim.events) == [] and state_violations(sim) == []
    if agents > 12:
        assert since(sim, 0, "spent", on="worn") and since(sim, 0, "spent", on="made")
    assert not [e for e in since(sim, 0, "spent", on="work") if "tools" in e.data["goods"]]
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it


@pytest.mark.parametrize("seed, agents", [(1, 25), (2, 100)])
def test_a_village_with_every_tool_and_all_wood_gone_makes_both_again(seed, agents):
    """The loop wood, tools, wood must not lock (Steering 2026-12-10 14:21Z): bare hands still cut."""
    sim = world(seed, agents)
    sim.run_until(2 * TICKS_PER_DAY)
    for a in sim.state["agents"]:
        a["inv"]["wood"] = a["inv"]["tools"] = 0
    for g in ("wood", "tools"):
        sim.state["goods_stall"][g]["stock"] = 0
    n = len(sim.events)
    assert checked(sim, 8 * TICKS_PER_DAY) == []
    made = [g for e in sim.events[n:] if e.kind == "made" for g in e.data["goods"]]
    assert made.count("wood") > 0 and made.count("tools") > 0
    users = [a for a in sim.state["agents"] if a["role"] in ("farmer", "woodcutter")]
    assert 2 * sum(a["inv"]["tools"] > 0 for a in users) >= len(users), "half the users hold a tool again"


# ------------------------------------------------------------------ the tool follows the work (Review of #216, F1)
def held_at_a_tree(role, seed=1):
    """A wear world at midday, a `role`'s body held and walked to a tree by logged acts. (sim, body, tree, Checker,
    violations so far)."""
    from asiimov.worldmap import REACH, near
    sim = world(seed, 25)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"])
    ck = Checker(sim)
    bad = ck.step([{"kind": "possess", "agent": me["id"]}])
    tree = next(r for r in sim.state["sources"]["list"] if r["kind"] == "tree")
    for _ in range(300):
        if near(sim.tile(me), tree["at"], REACH) and me["route"] is None:
            return sim, me, tree, ck, bad
        bad += ck.step([{"kind": "act", "action": "walk", "to": tree["at"]}])
    raise AssertionError("never reached the tree")


@pytest.mark.parametrize("role", ["trader", "guard"])
def test_a_held_body_of_another_trade_cuts_wood_bare_handed(role):
    """Its own trade uses no tools, but the work at a tree does: with none in hand it goes at the bare-hand pace,
    as a woodcutter's with none; with one, at the pace of a held input."""
    sim, me, tree, ck, bad = held_at_a_tree(role)
    assert me["inv"]["tools"] == 0
    tr = sim.state["stakes"]["trade"]
    plain = sim._work_rate(me)
    assert sim._job_tools(me, "woodcutter") == ["tools"] and sim._job_tools(me, role) is None
    had = me["inv"]["wood"]
    me["inv"]["wood"] = 1  # a guard's own input in hand changes nothing at the tree
    bare = sim._work_rate(me, "woodcutter")
    me["inv"]["wood"] = 0
    assert bare == sim._work_rate(me, "woodcutter")
    me["inv"]["wood"] = had
    me["inv"]["tools"] = 1
    with_tool = sim._work_rate(me, "woodcutter")
    me["inv"]["tools"] = 0
    assert bare < with_tool
    if role == "trader":  # its own trade has no input, so its plain rate is the body's pulled speed
        assert bare == plain * tr["slow_pct"] // 100 and with_tool == plain * (100 + tr["gain_pct"]) // 100
    n, t0 = len(sim.events), sim.state["tick"]
    while sim.state["tick"] < t0 + 40:
        acts = [] if (me["override"] or {}).get("do") == "work_at" else \
            [{"kind": "act", "action": "work_at", "source": tree["id"]}]
        bad += ck.step(acts)
    assert bad == [] and not me.get("wear")
    assert not [e for e in sim.events[n:] if e.kind == "spent" and e.actor == me["id"]]  # nor its own trade's stamp
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_a_held_body_of_another_trade_wears_the_tool_it_cuts_with():
    sim, me, tree, ck, bad = held_at_a_tree("trader")
    me["inv"]["tools"] = 1
    me["wear"] = {"tools": LIFE - 1}
    n = len(sim.events)
    sim._wear_unit(me, TREE["effort"], tree)
    assert me["inv"]["tools"] == 0 and me["wear"] == {"tools": 0}
    assert [e.data for e in sim.events[n:]] == [{"goods": {"tools": 1}, "on": "worn", "source": tree["id"]}]
    assert view(sim, me["id"]).get("wear") is None  # none in hand
    me["inv"]["tools"] = 1
    sim._wear_unit(me, TREE["effort"], tree)
    assert me["wear"] == {"tools": TREE["effort"]} and view(sim, me["id"])["wear"] == {"tools": 100 - TREE["effort"] * 100 // LIFE}
    sim._wear_unit(me, G.EFFORT)  # its own trade's bench uses none
    assert me["wear"] == {"tools": TREE["effort"]}


def test_the_log_check_reads_a_worn_tool_against_the_source_it_names():
    sim, me, tree, ck, bad = held_at_a_tree("trader")
    sim.finish()
    ev = saved(sim.events)
    last = ev[-1]
    worn = type(last)(**{**json.loads(last.to_json()), "id": last.id, "kind": "spent", "actor": me["id"],
                         "data": {"goods": {"tools": 1}, "on": "worn", "source": tree["id"]}})
    assert goods_log_violations(ev[:-1] + [worn]) == []
    plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
    for data in ({"goods": {"tools": 1}, "on": "worn"},  # a trader's own work wears none
                 {"goods": {"tools": 1}, "on": "worn", "source": 9999},
                 {"goods": {"wood": 1}, "on": "worn", "source": tree["id"]}):
        w2 = type(last)(**{**json.loads(worn.to_json()), "data": data})
        assert goods_log_violations(ev[:-1] + [w2]), data
    at_plot = type(last)(**{**json.loads(worn.to_json()), "data": {"goods": {"tools": 1}, "on": "worn", "source": plot["id"]}})
    assert goods_log_violations(ev[:-1] + [at_plot]) == []  # a plot's work is a farmer's, done with tools too


# ------------------------------------------------------------------ the checks catch a broken ledger
def test_the_log_check_catches_a_tool_from_no_wood_and_wear_that_is_not_wear():
    sim = world(3, 25)
    assert checked(sim, TICKS_PER_DAY + 60) == []
    c, g, f = one(sim, "crafter"), one(sim, "guard"), one(sim, "farmer")
    n = len(sim.events)
    sim._emit("made", "rule", c["id"], {"goods": {"tools": 1}}, [])
    assert any("without what it is made of" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", c["id"], {"goods": {"wood": 2}, "on": "made"}, [])
    assert any("spent" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", c["id"], {"goods": {"wood": 1}, "on": "made"}, [])
    assert any("never made" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", g["id"], {"goods": {"wood": 1}, "on": "made"}, [])
    assert any("spent" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", g["id"], {"goods": {"tools": 1}, "on": "worn"}, [])
    assert any("spent" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", f["id"], {"goods": {"tools": 1}, "on": "work"}, [])
    assert any("spent" in b for b in goods_log_violations(sim.events, n))
    n = len(sim.events)
    sim._emit("spent", "rule", c["id"], {"goods": {"wood": 1}, "on": "work"}, [])
    assert any("spent" in b for b in goods_log_violations(sim.events, n))


def test_the_checker_catches_wear_that_jumped_fell_or_broke_nothing():
    sim = world(3, 25)
    f, g = one(sim, "farmer"), one(sim, "guard")
    f["wear"] = {"tools": G.EFFORT}
    before = {(f["id"], "tools"): G.EFFORT}
    assert wear_violations(sim, before, []) == []
    for worn in (G.EFFORT + 7, 0, LIFE, -1):
        f["wear"]["tools"] = worn
        assert wear_violations(sim, before, []), worn
    f["wear"]["tools"] = 2 * G.EFFORT
    assert wear_violations(sim, before, []) == []
    n = len(sim.events)
    sim._emit("spent", "rule", f["id"], {"goods": {"tools": 1}, "on": "worn"}, [])
    assert wear_violations(sim, before, sim.events[n:])  # a break with wear still on it
    f["wear"]["tools"] = 0
    assert wear_violations(sim, before, sim.events[n:])  # and one that came too soon
    assert wear_violations(sim, {(f["id"], "tools"): LIFE - G.EFFORT}, sim.events[n:]) == []
    f["wear"] = {}
    g["wear"] = {"tools": 0}
    assert wear_violations(sim, {}, []) == []  # a guard a player held may have cut wood with one (Review F1)
    g["wear"] = {"wood": 0}
    assert wear_violations(sim, {}, [])  # but only a good that wears carries wear
    g.pop("wear")
    sim2 = world(3, 25, wear=False)
    one(sim2, "farmer")["wear"] = {"tools": 0}
    assert wear_violations(sim2, {}, [])


# ------------------------------------------------------------------ what a player and a client see
def test_the_view_shows_the_life_left_in_the_tool_in_hand():
    sim = world()
    f = one(sim, "farmer")
    assert view(sim, f["id"])["wear"] == {"tools": 100} and view(sim, f["id"])["need"] == []
    sim._wear_unit(f, G.EFFORT)
    assert view(sim, f["id"])["wear"] == {"tools": 100 - 100 // TOOLS["lasts"]}
    f["inv"]["tools"] = 0
    v = view(sim, f["id"])
    assert "wear" not in v and v["need"] == ["tools"] and v["half_pace"]
    assert "wear" not in view(sim, one(sim, "guard")["id"])
    assert "wear" not in view(world(wear=False), f["id"])


def test_the_welcome_carries_the_wear_table():
    sim = world()
    w = welcome_world(sim, 0)
    assert w["wear"] == [{"good": "tools", "lasts": TOOLS["lasts"], "takes": {"wood": 1}}]
    assert next(g for g in w["goods"] if g["id"] == "tools")["user_roles"] == ["farmer", "woodcutter"]
    assert "wear" not in welcome_world(world(wear=False), 0)


def test_the_choose_menu_says_a_worn_out_tool_and_an_empty_wood_stock_in_their_own_words():
    sim = world(choose=True)
    f, c = one(sim, "farmer"), one(sim, "crafter")
    f["inv"]["tools"] = 0
    s = sim._choose_situation(f, "crafter", [c], [])
    assert "You have no tools in hand." in s and "for today only" not in s and "tomorrow" not in s
    c["inv"]["wood"] = 0
    w = one(sim, "woodcutter")
    s = sim._choose_situation(c, "woodcutter", [w], [])
    assert "You have no wood to make tools of." in s
    c["inv"]["wood"] = 1
    assert "running low on wood to make tools of" in sim._choose_situation(c, "woodcutter", [w], [])
    g = one(sim, "guard")
    g["inv"]["wood"] = 0
    assert "half pace" in sim._choose_situation(g, "woodcutter", [w], [])  # a day's stamp keeps its words


# ------------------------------------------------------------------ the live server's flags
def test_the_flag_starts_a_wear_world_and_stays_out_of_the_preset(monkeypatch, tmp_path):
    from asiimov import live
    from test_sandbox_preset import started
    seen = started(monkeypatch, tmp_path / "w", ["--goods", "--goods-stall", "--goods-work", "--goods-wear"])
    assert seen["stakes"]["goods"]["wear"] == G.WEAR_DEFAULTS and "goods_wear" not in live.SANDBOX
    assert "wear" not in started(monkeypatch, tmp_path / "s", ["--sandbox"])["stakes"]["goods"]
    started(monkeypatch, tmp_path / "w2", ["--goods", "--goods-work"])
    with pytest.raises(SystemExit, match="started without --goods --goods-wear"):
        started(monkeypatch, tmp_path / "w2", ["--goods", "--goods-work", "--goods-wear"])


def test_the_flag_without_goods_or_without_work_is_refused_before_a_world_is_made(monkeypatch, tmp_path):
    from test_sandbox_preset import started
    with pytest.raises(SystemExit, match="--goods-wear goes with --goods:"):
        started(monkeypatch, tmp_path / "a", ["--goods-wear"])
    with pytest.raises(SystemExit, match="--goods-wear goes with --goods-work"):
        started(monkeypatch, tmp_path / "b", ["--goods", "--goods-wear"])
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()
