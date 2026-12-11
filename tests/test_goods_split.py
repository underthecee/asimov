"""make-work-real step 3b (plan/economy-work-real-plan.md): each trade's own tool. Behind `split`, an optional key
of the goods stake in a world with `wear`: the one tools good gives way to the hoe a farmer works with and the axe a
woodcutter cuts with, both made of wood at the toolmaker's bench. A trade then makes two goods, so the rules go by
the good: a need is the good's own name, a buyer buys that good of a maker of it, and a maker's unit goes to the
good it holds fewest of. A world without the key is step 3a's."""
import json

import pytest

from asiimov import goods as G
from asiimov.inhabitant import view, welcome_world
from asiimov.invariants import Checker, goods_log_violations, state_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from test_goods import saved

HOE, AXE = G.SPLIT_WEAR["hoe"], G.SPLIT_WEAR["axe"]
NOON = TICKS_PER_DAY // 2 + 6


def world(seed=1, agents=25, split=True, choose=False):
    st = {**json.loads(json.dumps(DEFAULT_STAKES)),
          "goods": G.stake(True, True, choose, work=True, wear=True, split=split)}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def checked(sim, until):
    c, bad = Checker(sim), []
    while sim.state["tick"] < until:
        bad += c.step()
    return bad


def one(sim, role):
    return next(a for a in sim.state["agents"] if a["role"] == role)


def bought(sim, n, a):
    return [e.data["goods"] for e in sim.events[n:] if e.kind == "receipt" and e.actor == a["id"] and e.data.get("ok")
            and e.data.get("goods") and e.data.get("action") in ("trade", "stall_buy", "buy_good")]


# ------------------------------------------------------------------ the stake
def test_split_is_an_optional_key_of_the_goods_stake_and_needs_wear():
    assert "split" not in G.stake(True, True, work=True, wear=True)
    st = G.stake(True, True, work=True, wear=True, split=True)
    assert G.check(st) is None and st["split"] == G.SPLIT_DEFAULTS and st["wear"] == G.SPLIT_WEAR
    assert list(st["items"]) == ["wood", "hoe", "axe", "remedy"]  # the table's order; tools is gone
    assert st["items"]["hoe"]["users"] == ["farmer"] and st["items"]["axe"]["users"] == ["woodcutter"]
    assert st["items"]["hoe"]["maker"] == st["items"]["axe"]["maker"] == "crafter"
    for g in ("hoe", "axe"):  # worth making: the price is above the wood it takes
        assert st["items"][g]["price"] > st["items"]["wood"]["price"] * st["wear"][g]["takes"]["wood"]
    plain = G.stake(True, True, work=True, wear=True)
    assert {g: r for g, r in st["items"].items() if g in ("wood", "remedy")} == \
        {g: r for g, r in plain["items"].items() if g != "tools"}
    assert "split needs wear" in G.check({**G.stake(True, True, work=True), "split": {"tools": ["hoe", "axe"]}})


def test_a_split_that_is_not_the_tables_is_refused():
    st = G.stake(True, True, work=True, wear=True, split=True)
    assert "split is rows" in G.check({**st, "split": {}})
    assert "split is rows" in G.check({**st, "split": {"wood": ["hoe", "axe"]}})
    assert "split is rows" in G.check({**st, "split": {"tools": ["hoe"]}})
    both = {**st, "items": {**st["items"], "tools": G.stake(True, True, work=True, wear=True)["items"]["tools"]}}
    assert "split is rows" in G.check(both)  # the split good is no item of the world
    other = json.loads(json.dumps(st))
    other["items"]["axe"]["maker"] = "trader"
    assert "split is rows" in G.check(other)  # the parts are one maker's
    two = json.loads(json.dumps(G.stake(True, True, work=True, wear=True)))
    two["items"]["remedy"]["maker"] = "crafter"
    assert "at most one good" in G.check(two)  # outside a split a trade still makes one good


def test_the_stake_and_a_world_started_from_it_do_not_share_their_rows():
    a, b = G.stake(True, True, work=True, wear=True, split=True), G.stake(True, True, work=True, wear=True, split=True)
    a["wear"]["axe"]["takes"]["wood"] = 9
    a["split"]["tools"].append("spade")
    a["items"]["hoe"]["users"].append("guard")
    assert b["wear"] == G.SPLIT_WEAR and b["split"] == G.SPLIT_DEFAULTS == {"tools": ["hoe", "axe"]}
    assert G.GOODS["hoe"]["users"] == ("farmer",) and b["items"]["hoe"]["users"] == ["farmer"]


def test_a_world_without_the_key_has_tools_and_needs_by_trade():
    sim = world(split=False)
    f = one(sim, "farmer")
    assert "tools" in f["inv"] and "hoe" not in f["inv"]
    assert sim._trade_needs(f) == ["crafter"] and sim._need_of("tools") == "crafter"
    assert sim._goods_made("crafter") == ["tools"] and sim._good_of("crafter") == "tools"


# ------------------------------------------------------------------ needs go by the good
def test_a_need_is_the_goods_own_name():
    sim = world()
    f, w, c, g = (one(sim, r) for r in ("farmer", "woodcutter", "crafter", "guard"))
    assert sim._trade_needs(f) == ["hoe"] and sim._trade_needs(w) == ["axe"]
    assert sim._trade_needs(c) == ["wood"] and sim._trade_needs(g) == ["wood"]
    assert sim._good_of("hoe") == "hoe" and sim._maker_of("hoe") == "crafter" and sim._need_of("axe") == "axe"
    assert sim._maker_of("wood") == "woodcutter" and sim._goods_made("crafter") == ["hoe", "axe"]
    assert f["inv"]["hoe"] == 1 and f["inv"]["axe"] == 0 and w["inv"]["axe"] == 1 and w["inv"]["hoe"] == 0
    assert c["inv"]["hoe"] == 2 and c["inv"]["axe"] == 2  # a maker's opening stock of each (its hold if less)


def test_a_farmer_buys_a_hoe_and_a_woodcutter_an_axe_of_the_same_maker():
    sim = world(1, 25)
    f, w = one(sim, "farmer"), one(sim, "woodcutter")
    sim.run_until(NOON)
    for a, g in ((f, "hoe"), (w, "axe")):
        a["inv"][g] = 0
        a["inv"]["coin"] = max(a["inv"]["coin"], 20)
    n = len(sim.events)
    sim.run_until(sim.state["tick"] + 2 * TICKS_PER_DAY)
    assert bought(sim, n, f)[0] == {"hoe": 1} and not [b for b in bought(sim, n, f) if "axe" in b]
    assert bought(sim, n, w)[0] == {"axe": 1} and not [b for b in bought(sim, n, w) if "hoe" in b]
    due = [e.data["need"] for e in sim.events[n:] if e.kind == "trade_due" and e.actor in (f["id"], w["id"])]
    assert set(due) <= {"hoe", "axe"} and due
    assert f["beliefs"]["supplier:hoe"].startswith("I get my hoes from ")
    assert w["beliefs"]["supplier:axe"].startswith("I get my axes from ")
    assert sim.state["agents"][f["suppliers"]["hoe"]]["role"] == "crafter"


def test_a_makers_unit_goes_to_the_good_it_holds_fewest_of():
    sim = world()
    c = one(sim, "crafter")
    c["inv"].update(wood=9, hoe=3, axe=1)
    n = len(sim.events)
    sim._make_good(c)
    assert [e.data["goods"] for e in sim.events[n:] if e.kind == "made"] == [{"axe": 1}]
    sim._make_good(c)  # 3 hoes, 2 axes: the axe is at its hold of 2, so the unit is a hoe
    assert [e.data["goods"] for e in sim.events[n:] if e.kind == "made"] == [{"axe": 1}, {"hoe": 1}]
    assert c["inv"]["wood"] == 7  # each took its wood
    c["inv"].update(hoe=1, axe=1)
    sim._make_good(c)  # a tie goes to the table's first
    assert [e.data["goods"] for e in sim.events[n:] if e.kind == "made"][-1] == {"hoe": 1}


def test_with_both_at_their_hold_the_unit_goes_to_the_stall_that_is_shortest():
    sim = world()
    c = one(sim, "crafter")
    hold = {g: sim.state["stakes"]["goods"]["items"][g]["hold"] for g in ("hoe", "axe")}
    c["inv"].update(wood=9, **hold)
    st = sim.state["goods_stall"]
    st["hoe"]["stock"], st["axe"]["stock"] = sim._stall_cap("hoe")[0], 0
    n = len(sim.events)
    sim._make_good(c)
    assert [e.data["goods"] for e in sim.events[n:] if e.kind in ("made", "sell_good")] == [{"axe": 1}, {"axe": 1}]
    st["hoe"]["stock"], st["axe"]["stock"] = 0, sim._stall_cap("axe")[0]
    sim._make_good(c)
    assert [e.data["goods"] for e in sim.events[n:] if e.kind == "made"][-1] == {"hoe": 1}
    st["hoe"]["stock"] = sim._stall_cap("hoe")[0]
    n = len(sim.events)
    sim._make_good(c)  # nowhere for either to go
    assert not [e for e in sim.events[n:] if e.kind == "made"]


def test_a_bench_with_no_wood_makes_neither():
    sim = world()
    c = one(sim, "crafter")
    c["inv"].update(wood=0, hoe=0, axe=0)
    n = len(sim.events)
    sim._make_good(c)
    assert not sim.events[n:] and sim._lacks(c, "wood")
    assert sim._floor(c, "wood") == 1 and sim._target(c, "wood") == max(HOE["stock"], AXE["stock"])


def test_each_tool_wears_by_its_own_row():
    sim = world()
    f, w = one(sim, "farmer"), one(sim, "woodcutter")
    sim._wear_unit(f, G.EFFORT)
    sim._wear_unit(w, G.WORK_DEFAULTS["sources"]["tree"]["effort"])
    assert f["wear"] == {"hoe": G.EFFORT} and w["wear"] == {"axe": G.WORK_DEFAULTS["sources"]["tree"]["effort"]}
    w["wear"]["axe"] = AXE["lasts"] * G.EFFORT - 1
    n = len(sim.events)
    sim._wear_unit(w, G.WORK_DEFAULTS["sources"]["tree"]["effort"])
    assert w["inv"]["axe"] == 0 and [e.data for e in sim.events[n:]] == [{"goods": {"axe": 1}, "on": "worn"}]


def test_a_sick_house_still_sends_for_a_remedy_by_its_name():
    sim = world(1, 25)
    sim.run_until(NOON)
    f = one(sim, "farmer")
    sim.state.setdefault("sick", {"ill": {}}).setdefault("ill", {})[str(f["id"])] = sim.state["tick"] + 3 * TICKS_PER_DAY
    for m in sim.state["families"][f["family"]]["members"]:
        sim.state["agents"][m]["inv"]["remedy"] = 0
    kin = [sim.state["agents"][m] for m in sim.state["families"][f["family"]]["members"]
           if sim.state["agents"][m]["role"] not in ("child", "elder", "healer")]
    assert any(sim._sick_needs(a) == ["remedy"] for a in kin)


# ------------------------------------------------------------------ the player's hand
def test_a_player_buys_of_a_toolmaker_the_tool_its_own_trade_uses():
    sim = world(1, 25)
    sim.run_until(NOON)
    for role, good in (("woodcutter", "axe"), ("farmer", "hoe")):
        me, c = one(sim, role), one(sim, "crafter")
        c["inv"].update(hoe=3, axe=2)
        me["inv"]["coin"] = 20
        assert sim._sold_to(me, c) == good
        c["inv"][good] = 0
        assert sim._sold_to(me, c) == good  # none to sell is said of the good its trade uses, not the other
    t = one(sim, "trader")
    c["inv"].update(hoe=0, axe=2)
    assert sim._sold_to(t, c) == "axe"  # a trade that uses neither: the first the maker has to sell
    c["inv"].update(hoe=1)
    assert sim._sold_to(t, c) == "hoe"


def test_the_tool_follows_the_work_an_axe_at_a_tree_and_a_hoe_at_a_plot():
    """Step 3a's rule for a held body at another trade's source (Review of #216, F1), by the good: a farmer's hoe is
    no use at a tree."""
    sim = world(1, 25)
    sim.run_until(NOON)
    f, t = one(sim, "farmer"), one(sim, "trader")
    tree = next(r for r in sim.state["sources"]["list"] if r["kind"] == "tree")
    plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
    assert sim._job_tools(f, "woodcutter") == ["axe"] and sim._job_tools(t, "farmer") == ["hoe"]
    assert sim._job_tools(f, "farmer") is None
    assert f["inv"]["hoe"] == 1 and f["inv"]["axe"] == 0
    bare = sim._work_rate(f, "woodcutter")
    f["inv"]["axe"] = 1
    assert sim._work_rate(f, "woodcutter") > bare
    n, f["wear"] = len(sim.events), {}
    sim._wear_unit(f, 1500, tree)
    assert f["wear"] == {"axe": 1500}  # the axe wears, the hoe in its other hand does not
    sim._wear_unit(f, 3000, plot)
    assert f["wear"] == {"axe": 1500, "hoe": 3000} and not sim.events[n:]
    t["inv"]["hoe"] = 1
    t["wear"] = {"hoe": HOE["lasts"] * G.EFFORT - 1}
    sim._wear_unit(t, 3000, plot)
    assert t["inv"]["hoe"] == 0 and sim.events[-1].data == {"goods": {"hoe": 1}, "on": "worn", "source": plot["id"]}


def test_the_view_and_the_welcome_name_the_hoe_and_the_axe():
    sim = world()
    f = one(sim, "farmer")
    w = welcome_world(sim, f["id"])
    assert [g["id"] for g in w["goods"]] == ["wood", "hoe", "axe", "remedy"]
    assert {g["id"]: g["plural"] for g in w["goods"]}["axe"] == "axes"
    assert [r["good"] for r in w["wear"]] == ["axe", "hoe"]
    sim.run_until(NOON)
    sim.step([{"kind": "possess", "agent": f["id"]}])
    v = view(sim, f["id"])
    assert v["goods"]["hoe"] == 1 and v["wear"] == {"hoe": 100 - f.get("wear", {}).get("hoe", 0) * 100 // (HOE["lasts"] * G.EFFORT)}
    f["inv"]["hoe"] = 0
    assert view(sim, f["id"])["need"] == ["hoe"]


# ------------------------------------------------------------------ a world stays whole
@pytest.mark.parametrize("seed, agents, days", [(1, 100, 4), (3, 25, 8), (2, 12, 6)])
def test_a_split_world_runs_clean_and_replays_from_its_saved_log(seed, agents, days):
    sim = world(seed, agents)
    assert checked(sim, days * TICKS_PER_DAY) == []
    sim.finish()
    assert goods_log_violations(sim.events) == [] and state_violations(sim) == []
    made = {g for e in sim.events if e.kind == "made" for g in e.data["goods"]}
    if agents > 12:
        assert {"hoe", "wood"} <= made
    assert "tools" not in made and all("tools" not in a["inv"] for a in sim.state["agents"])
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it


@pytest.mark.parametrize("seed, agents", [(1, 25), (2, 100)])
def test_a_village_with_every_tool_and_all_wood_gone_makes_them_again(seed, agents):
    """The loop wood, tools, wood must not lock (Steering 2026-12-10 14:21Z and 16:39Z): bare hands still cut."""
    sim = world(seed, agents)
    sim.run_until(2 * TICKS_PER_DAY)
    for a in sim.state["agents"]:
        a["inv"]["wood"] = a["inv"]["hoe"] = a["inv"]["axe"] = 0
    for g in ("wood", "hoe", "axe"):
        sim.state["goods_stall"][g]["stock"] = 0
    n = len(sim.events)
    assert checked(sim, 8 * TICKS_PER_DAY) == []
    made = [g for e in sim.events[n:] if e.kind == "made" for g in e.data["goods"]]
    assert made.count("wood") > 0 and made.count("hoe") > 0 and made.count("axe") > 0
    ag = sim.state["agents"]
    farmers, cutters = [a for a in ag if a["role"] == "farmer"], [a for a in ag if a["role"] == "woodcutter"]
    assert 2 * sum(a["inv"]["hoe"] > 0 for a in farmers) >= len(farmers), "half the farmers hold a hoe again"
    assert any(a["inv"]["axe"] > 0 for a in cutters), "a woodcutter holds an axe again"


def test_the_log_check_catches_an_axe_made_of_no_wood_and_a_hoe_sold_by_a_woodcutter():
    sim = world(3, 25)
    sim.run_until(3 * TICKS_PER_DAY)
    sim.finish()
    assert goods_log_violations(sim.events) == []
    ev = saved(sim.events)
    i = next(i for i, e in enumerate(ev) if e.kind == "spent" and e.data.get("on") == "made")
    assert goods_log_violations(ev[:i] + ev[i + 1:])  # the unit made next has no wood behind it
    j = next(j for j, e in enumerate(ev) if e.kind == "made" and set(e.data["goods"]) <= {"hoe", "axe"})
    w = one(sim, "woodcutter")
    ev[j] = type(ev[j])(**{**json.loads(ev[j].to_json()), "actor": w["id"]})
    assert any("made" in b for b in goods_log_violations(ev))


# ------------------------------------------------------------------ choose-1's words
def test_the_choose_menu_names_the_tool_and_both_of_a_makers_goods():
    sim = world(choose=True)
    f, c, w = one(sim, "farmer"), one(sim, "crafter"), one(sim, "woodcutter")
    makers, kin, fed = sim._choose_menu(f, "hoe")
    assert makers and all(m["role"] == "crafter" for m in makers)
    f["inv"]["hoe"] = 0
    s = sim._choose_situation(f, "hoe", [c], [])
    assert "You have no hoes in hand." in s and "One unit of hoes costs" in s
    c["inv"]["wood"] = 0
    assert "You have no wood to make hoes and axes of." in sim._choose_situation(c, "wood", [w], [])


# ------------------------------------------------------------------ the live server's flags
def test_the_flag_starts_a_split_world_and_stays_out_of_the_preset(monkeypatch, tmp_path):
    from asiimov import live
    from test_sandbox_preset import started
    flags = ["--goods", "--goods-stall", "--goods-work", "--goods-wear"]
    seen = started(monkeypatch, tmp_path / "w", flags + ["--goods-split"])
    assert seen["stakes"]["goods"]["split"] == G.SPLIT_DEFAULTS and "goods_split" not in live.SANDBOX
    assert "split" not in started(monkeypatch, tmp_path / "s", ["--sandbox"])["stakes"]["goods"]
    started(monkeypatch, tmp_path / "w2", flags)
    with pytest.raises(SystemExit, match="started without --goods --goods-split"):
        started(monkeypatch, tmp_path / "w2", flags + ["--goods-split"])


def test_the_flag_without_goods_or_without_wear_is_refused_before_a_world_is_made(monkeypatch, tmp_path):
    from test_sandbox_preset import started
    with pytest.raises(SystemExit, match="--goods-split goes with --goods:"):
        started(monkeypatch, tmp_path / "a", ["--goods-split"])
    with pytest.raises(SystemExit, match="--goods-split goes with --goods-wear"):
        started(monkeypatch, tmp_path / "b", ["--goods", "--goods-work", "--goods-split"])
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


# ------------------------------------------------------------------ a buy that names its good (Review of 3b, F1)
def held_at_a_maker(role, seed=1, sells=None, day=0):
    """A split world at midday, a `role`'s body held and walked by logged acts to a toolmaker that is up (one with a
    unit of `sells` to sell, if named). (sim, body, maker, Checker, violations so far)."""
    sim = world(seed, 25)
    ck, bad = Checker(sim), []
    while sim.state["tick"] < NOON + day * TICKS_PER_DAY:
        bad += ck.step([])
    me = next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"])
    c = next(a for a in sim.state["agents"] if a["role"] == "crafter" and not a["asleep"]
             and (sells is None or sim._sellable(a, sells) > 0))
    bad += ck.step([{"kind": "possess", "agent": me["id"]}])
    for _ in range(300):
        if sim._near(me, c) and me["route"] is None:
            return sim, me, c, ck, bad
        bad += ck.step([{"kind": "act", "action": "walk", "to": list(sim.tile(c))}])
    raise AssertionError("never reached the toolmaker")


def last_receipt(sim, me):
    return next(e for e in reversed(sim.events) if e.kind == "receipt" and e.actor == me["id"])


def test_a_held_farmer_buys_an_axe_by_naming_it():
    """Review's repro (reviews/repros/work-3b/player_axe.py): a held farmer who means to cut wood needs an axe, and a
    buy with no good named asks the toolmaker for a hoe, its own trade's tool."""
    sim, me, c, _, _ = held_at_a_maker("farmer")
    c["inv"].update(hoe=0, axe=2)
    me["inv"].update(coin=20, axe=0)
    assert view(sim, me["id"])["offer"]["buy_goods"][str(c["id"])] == ["hoe", "axe"]
    sim.step([{"kind": "act", "action": "buy_good", "target": c["id"]}])
    assert last_receipt(sim, me).data["why"] == "none to sell"  # of hoes: the default is the body's own tool
    assert f"{c['name']} had no hoes to sell" in notes(sim, me)
    price = sim._good_price("axe")
    sim.step([{"kind": "act", "action": "buy_good", "target": c["id"], "good": "axe"}])
    r = last_receipt(sim, me)
    assert r.data["ok"] and r.data["goods"] == {"axe": 1} and r.data["coin"] == price and r.data["to"] == c["id"]
    assert me["inv"]["axe"] == 1 and c["inv"]["axe"] == 1 and me["inv"]["coin"] == 20 - price
    assert sim.events[r.parents[0]].data == {"action": "buy_good", "target": c["id"], "good": "axe"}
    assert me["beliefs"]["supplier:axe"] == f"I get my axes from {c['name']}"
    assert f"got 1 axe from {c['name']} for {price} coin" in notes(sim, me)
    assert sim._work_rate(me, "woodcutter") > sim._work_rate({**me, "inv": {**me["inv"], "axe": 0}}, "woodcutter")
    sim.step([{"kind": "act", "action": "buy_good", "target": c["id"], "good": "wood"}])  # a toolmaker makes no wood
    assert last_receipt(sim, me).data == {"action": "buy_good", "ok": False, "why": "not their good", "to": c["id"]}
    sim.step([{"kind": "act", "action": "buy_good", "target": c["id"], "good": "hoe"}])
    assert last_receipt(sim, me).data["why"] == "none to sell"


def notes(sim, a):
    """The texts of the villager's notes of today, without their times."""
    return [n.split(" ", 1)[1] for n in a["recent"]]


def test_a_good_rides_on_a_buy_from_a_maker_and_on_no_other_persons_act():
    sim, me, c, _, _ = held_at_a_maker("trader")
    for act in ({"action": "buy_good", "target": c["id"], "good": "bread"}, {"action": "buy_good", "good": "axe"},
                {"action": "ask_food", "target": c["id"], "good": "axe"},
                {"action": "buy_at_stall", "target": c["id"], "good": "axe"}):
        with pytest.raises(ValueError):
            sim.step([{"kind": "act", **act}])
    plain = world(1, 25, split=False)  # the argument belongs to a split world: a maker of one good has nothing to name
    plain.run_until(NOON)
    t, k = one(plain, "trader"), one(plain, "crafter")
    assert "buy_goods" not in view(plain, t["id"])["offer"]
    plain.step([{"kind": "possess", "agent": t["id"]}])
    with pytest.raises(ValueError):
        plain.step([{"kind": "act", "action": "buy_good", "target": k["id"], "good": "tools"}])


def test_a_played_buy_by_name_runs_clean_and_replays_from_the_saved_log():
    """Nothing set by hand: a held trader walks to a toolmaker with an axe to sell and buys it by name."""
    sim, me, c, ck, bad = held_at_a_maker("trader", seed=1, sells="axe", day=1)
    bad += ck.step([{"kind": "act", "action": "buy_good", "target": c["id"], "good": "axe"}])
    r = last_receipt(sim, me)
    assert r.data["ok"] and r.data["goods"] == {"axe": 1}, r.data
    for _ in range(30):
        bad += ck.step([])
    sim.finish()
    assert bad == [] and state_violations(sim) == []
    log = saved(sim.events)
    assert goods_log_violations(log) == [] and replay(log).state_hash() == sim.state_hash()


def test_the_live_server_takes_a_good_on_a_buy_from_a_maker(tmp_path):
    from asiimov.live import LiveRunner
    r = LiveRunner(str(tmp_path / "w"), StubMind(), 3, 25, goods=G.stake(True, True, work=True, wear=True, split=True))
    why = lambda args: r._check({"verb": "act", "args": args, "seen_tick": r.sim.state["tick"]}, "god")[1]  # noqa: E731
    assert why({"action": "buy_good", "target": 2, "good": "axe"}) != "bad_args"
    assert why({"action": "buy_good", "target": 2}) != "bad_args"
    assert why({"action": "buy_at_stall", "good": "axe"}) != "bad_args"
    for args in ({"action": "buy_good", "good": "axe"}, {"action": "buy_good", "target": 2, "good": "tools"},
                 {"action": "buy_at_stall", "good": "axe", "target": 2}, {"action": "ask_food", "target": 2, "good": "axe"}):
        assert why(args) == "bad_args", args
    r = LiveRunner(str(tmp_path / "p"), StubMind(), 3, 25, goods=G.stake(True, True, work=True, wear=True))
    assert why({"action": "buy_good", "target": 2, "good": "tools"}) == "bad_args"  # not without the split
    assert why({"action": "buy_good", "target": 2}) != "bad_args"
