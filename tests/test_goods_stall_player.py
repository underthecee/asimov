"""economy-1 step 3a, the player's side (plan/economy-1-design.md): the body a player holds buys at the goods stall and
sells to it, one unit an act, at the market, by the good's id. A buy is a villager's fallback buy by hand, at today's
price; a sale pays the price less one, never under one, while the stall is under its cap."""
import pytest

from asiimov import goods as G
from asiimov.inhabitant import view
from asiimov.invariants import Checker, goods_log_violations, goods_violations, state_violations
from asiimov.live import LiveRunner
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from asiimov.verbs import GOODS_ACTS, PLAYER_ACTIONS, STALL_ACTS, VERBS
from test_goods_stall import ITEMS, dear, held, saved, world

NOON = TICKS_PER_DAY // 2 + 6


def market(role="farmer", seed=1, agents=100, stall=True):
    """A goods world at midday, the body of a `role` held by a player and kept at the market. (sim, the body)."""
    sim = world(seed, agents, stall)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"] and a["override"] is None)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": "market", "event": 0, "left": 400}
    for _ in range(40):
        if me["place"] == "market" and me["route"] is None:
            return sim, me
        sim.step()
    raise AssertionError(f"{me['name']} never reached the market")


def do(sim, action, good=None, **more):
    """Step once with the act. Returns its receipt."""
    n = len(sim.events)
    h0 = held(sim) if "goods_stall" in sim.state else ()
    sim.step([{"kind": "act", "action": action, **({} if good is None else {"good": good}), **more}])
    bad = state_violations(sim) + goods_violations(sim) + goods_log_violations(sim.events, n, *h0)
    assert not bad, bad
    return next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == action)


# ------------------------------------------------------------------ the verbs and the view
def test_the_stall_acts_are_the_players_alone_and_name_a_good():
    assert STALL_ACTS == ("buy_at_stall", "sell_at_stall")
    assert all(VERBS[v]["who"] == ("player",) and VERBS[v]["takes"] == "good" for v in STALL_ACTS)
    assert set(STALL_ACTS) <= set(GOODS_ACTS) <= set(PLAYER_ACTIONS)


def test_the_view_offers_the_stall_acts_only_at_the_market_of_a_stall_world():
    sim, me = market("farmer")
    me["inv"].update(wood=2, tools=0, remedy=0)
    v = view(sim, me["id"])
    assert v["offer"]["buy_at_stall"] == [g for g in ITEMS if v["stall"][g] > 0] and v["offer"]["buy_at_stall"]
    assert v["offer"]["sell_at_stall"] == ["wood"]  # what it holds, where the stall has room
    sim.state["goods_stall"]["wood"]["stock"] = sim._stall_cap("wood")[0]
    sim.state["goods_stall"]["tools"]["stock"] = 0
    v = view(sim, me["id"])
    assert "sell_at_stall" not in v["offer"] and "tools" not in v["offer"]["buy_at_stall"]
    me["place"] = "plaza"
    v = view(sim, me["id"])
    assert "buy_at_stall" not in v["offer"] and "sell_at_stall" not in v["offer"] and "stall" not in v
    sim2, me2 = market("farmer", stall=False)
    v = view(sim2, me2["id"])
    assert "buy_at_stall" not in v["offer"] and "sell_at_stall" not in v["offer"]


# ------------------------------------------------------------------ buying
def test_a_buy_at_the_stall_is_one_unit_at_todays_price_and_the_coin_leaves_the_world():
    sim, me = market("farmer")
    st = dear(sim, "tools", 2)
    me["inv"].update(coin=10, tools=0)
    stock, total = st["stock"], sum(a["inv"]["coin"] for a in sim.state["agents"])
    ck = Checker(sim)
    assert ck.step([{"kind": "act", "action": "buy_at_stall", "good": "tools"}]) == []
    r = next(e for e in sim.events if e.kind == "receipt" and e.data["action"] == "buy_at_stall")
    assert r.data["ok"] and r.data["why"] == "bought good" and "to" not in r.data
    assert r.data["goods"] == {"tools": 1} and r.data["coin"] == ITEMS["tools"]["price"] + 2 == 3
    assert me["inv"]["tools"] == 1 and me["inv"]["coin"] == 7 and st["stock"] <= stock - 1
    act = sim.events[r.parents[0]]
    assert act.kind == "act" and act.data == {"action": "buy_at_stall", "good": "tools"}
    assert any(m.endswith("bought 1 tool at the market for 3 coin") for m in me["recent"]), me["recent"][-3:]


@pytest.mark.parametrize("setup, why", [
    (lambda sim, me: me.update(place="plaza"), "not at market"),
    (lambda sim, me: me["inv"].update(coin=0), "no coin"),
    (lambda sim, me: sim.state["goods_stall"]["tools"].update(stock=0), "none to sell"),
])
def test_a_buy_at_the_stall_fails_in_words(setup, why):
    sim, me = market("farmer")
    me["inv"].update(coin=10)
    setup(sim, me)
    have = dict(me["inv"])
    r = do(sim, "buy_at_stall", "tools")
    assert not r.data["ok"] and r.data["why"] == why and "goods" not in r.data
    assert me["inv"]["tools"] == have["tools"] and me["inv"]["coin"] == have["coin"]


# ------------------------------------------------------------------ selling
def test_a_sale_to_the_stall_is_one_unit_for_the_price_less_one_never_under_one_and_the_coin_is_new():
    sim, me = market("farmer")
    for good, over, pays in (("wood", 0, 1), ("tools", 3, 3), ("remedy", 1, 3)):  # its own good or anyone's
        st = dear(sim, good, over)
        me["inv"][good], coin, stock = 2, me["inv"]["coin"], st["stock"]
        ck = Checker(sim)
        n = len(sim.events)
        assert ck.step([{"kind": "act", "action": "sell_at_stall", "good": good}]) == []
        r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "sell_at_stall")
        assert r.data["ok"] and r.data["why"] == "sold good" and "to" not in r.data
        assert r.data["goods"] == {good: 1} and r.data["coin"] == pays == max(1, ITEMS[good]["price"] + over - 1)
        assert me["inv"][good] == 1 and me["inv"]["coin"] == coin + pays and st["stock"] >= stock + 1
        assert st["sells"] and st["sells"][-1] >= r.id  # the stall's latest sale is this one, or a maker's after it


@pytest.mark.parametrize("setup, why", [
    (lambda sim, me: me.update(place="plaza"), "not at market"),
    (lambda sim, me: me["inv"].update(tools=0), "nothing to sell"),
    (lambda sim, me: sim.state["goods_stall"]["tools"].update(stock=sim._stall_cap("tools")[0]), "stall full"),
])
def test_a_sale_to_the_stall_fails_in_words(setup, why):
    sim, me = market("crafter")
    me["inv"].update(tools=3)
    setup(sim, me)
    have = dict(me["inv"])
    r = do(sim, "sell_at_stall", "tools")
    assert not r.data["ok"] and r.data["why"] == why and "goods" not in r.data
    assert me["inv"]["tools"] == have["tools"] and me["inv"]["coin"] == have["coin"]


@pytest.mark.parametrize("agents", [25, 100])
def test_a_unit_bought_and_sold_back_never_gains_at_any_stock(agents):
    """The stall pays one less than it will ask for the unit. A thin stall would otherwise be a pump: 25 villagers'
    remedy stall holds a day's use of 1, so with its one unit bought at 3 the price in force is 6, and today's
    price less one would pay 5 for the same unit, again and again."""
    sim, me = market("farmer", 3, agents)
    for good in ITEMS:
        st, cap = sim.state["goods_stall"][good], sim._stall_cap(good)[0]
        for s in range(1, cap + 1):
            st["stock"] = s
            st["price"] = paid = sim._good_price_now(good)       # the buy, at the price that stock calls for
            st["stock"] = s - 1
            st["price"] = sim._good_price_now(good)              # the tick's end reprices
            me["inv"][good], coin = 1, me["inv"]["coin"]
            eid = sim._emit("act", "player", me["id"], {"action": "sell_at_stall", "good": good}, [])
            r = sim.events[sim._do_sell_at_stall(me, eid, "sell_at_stall", good)]
            got = me["inv"]["coin"] - coin
            assert r.data["ok"] and r.data["coin"] == got and 1 <= got <= paid and (got < paid or paid == 1), (good, s)
            assert st["stock"] == s


def test_the_pump_case_by_acts_a_small_villages_one_remedy():
    sim, me = market("farmer", 3, 25)
    st = sim.state["goods_stall"]["remedy"]
    assert sim._stall_cap("remedy") == (3, 1)
    st["stock"], st["price"] = 1, 3
    me["inv"].update(coin=20, remedy=0)
    b = do(sim, "buy_at_stall", "remedy")
    assert b.data["coin"] == 3 and st["stock"] == 0 and st["price"] == 6  # empty: three steps up at the tick's end
    s = do(sim, "sell_at_stall", "remedy")
    assert s.data["ok"] and s.data["coin"] == 2 and me["inv"]["coin"] == 19  # not 5: it loses a coin


# ------------------------------------------------------------------ what an act may carry
def test_only_a_stall_act_names_a_good_and_only_one_of_the_worlds():
    sim, me = market("farmer")
    for act in ({"action": "buy_at_stall"}, {"action": "sell_at_stall", "good": "bread"},
                {"action": "buy_at_stall", "good": 3}, {"action": "buy_at_stall", "good": "tools", "target": 2},
                {"action": "work", "good": "tools"}, {"action": "buy_good", "target": 2, "good": "tools"}):
        with pytest.raises(ValueError):
            sim.step([{"kind": "act", **act}])


def test_a_goods_world_without_the_stall_says_not_offered():
    sim, me = market("farmer", stall=False)
    for action in STALL_ACTS:
        r = do(sim, action, "tools")
        assert not r.data["ok"] and r.data["why"] == "not offered"


def test_the_live_server_takes_a_good_on_a_stall_act_and_on_nothing_else(tmp_path):
    r = LiveRunner(str(tmp_path / "w"), StubMind(), 3, 25, goods=G.stake(True))
    assert r.verbs()["act"]["good"] == sorted(ITEMS)
    assert "good" not in LiveRunner(str(tmp_path / "x"), StubMind(), 3, 25, goods=G.stake(False)).verbs()["act"]
    why = lambda args: r._check({"verb": "act", "args": args, "seen_tick": r.sim.state["tick"]}, "god")[1]  # noqa: E731
    assert why({"action": "buy_at_stall", "good": "tools"}) != "bad_args"
    assert why({"action": "sell_at_stall", "good": "wood"}) != "bad_args"
    for args in ({"action": "buy_at_stall"}, {"action": "buy_at_stall", "good": "bread"},
                 {"action": "buy_at_stall", "good": "tools", "target": 2}, {"action": "work", "good": "tools"}):
        assert why(args) == "bad_args", args


# ------------------------------------------------------------------ a played world stays whole
@pytest.mark.parametrize("seed, agents", [(2, 100), (3, 25)])
def test_a_stall_world_with_a_player_trading_at_the_stall_runs_clean_and_replays(seed, agents):
    """Nothing set by hand: a body is taken at midday, walks to the market and, for two days, does whatever its
    view offers of buying at the stall, selling to it and buying from makers. The Checker reads every tick, and the
    log replays."""
    sim = world(seed, agents)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "farmer" and not a["asleep"])
    ck = Checker(sim)
    bad = ck.step([{"kind": "possess", "agent": me["id"]}])
    done = {"buy_at_stall": 0, "sell_at_stall": 0, "buy_good": 0}
    while sim.state["tick"] < NOON + 2 * TICKS_PER_DAY:
        v, act = view(sim, me["id"]), None
        k = sim.state["tick"] % 3
        off = v["offer"]
        if not v["asleep"] and "stall" not in v and sim.state["tick"] % 12 == 0:
            act = {"action": "go_to", "place": "market"}
        elif k == 0 and off.get("buy_at_stall") and v["coin"] >= max(v["prices"].values()):
            act = {"action": "buy_at_stall", "good": off["buy_at_stall"][sim.state["tick"] % len(off["buy_at_stall"])]}
        elif k == 1 and off.get("sell_at_stall"):
            act = {"action": "sell_at_stall", "good": off["sell_at_stall"][-1]}
        elif k == 2 and off.get("buy_good") and v["coin"] > 0:
            act = {"action": "buy_good", "target": off["buy_good"][0]}
        if act is not None and act["action"] in done:
            done[act["action"]] += 1
        bad += ck.step([{"kind": "act", **act}] if act else [])
    assert bad == [] and done["buy_at_stall"] > 0 and done["sell_at_stall"] > 0, (bad[:3], done)
    kinds = {(e.data["action"], e.data["why"]) for e in sim.events if e.kind == "receipt" and e.actor == me["id"]}
    assert ("buy_at_stall", "bought good") in kinds and ("sell_at_stall", "sold good") in kinds, kinds
    assert goods_log_violations(sim.events) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it


def test_a_tick_with_two_price_steps_replays_from_the_saved_log():
    """Review's F1 on #202: the stall was built in the stake's own order live (wood, tools, remedy) and in the saved
    log's sorted order on replay, so two goods stepping in one tick were written in two orders and the replay of a
    saved log diverged. Genesis now holds the goods in the table's order, whatever order the stake came in."""
    sim = world(2, 20)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "farmer" and not a["asleep"])
    sim.step([{"kind": "possess", "agent": me["id"]}])
    while sim.state["tick"] < NOON + TICKS_PER_DAY:  # the body buys whatever is at its posted price
        if me["place"] != "market" and me["route"] is None and not me["asleep"]:
            sim.step([{"kind": "act", "action": "go_to", "place": "market"}])
            continue
        g = next((g for g in view(sim, me["id"])["offer"].get("buy_at_stall", [])
                  if sim._good_price(g) == ITEMS[g]["price"] <= me["inv"]["coin"]), None)
        sim.step([{"kind": "act", "action": "buy_at_stall", "good": g}] if g else [])
    sim.finish()
    steps = {}
    for e in sim.events:
        if e.kind == "good_price":
            steps.setdefault(e.tick, []).append(e.data["good"])
    two = [gs for gs in steps.values() if len(gs) > 1]
    assert two and all(gs == [g for g in G.GOODS if g in gs] for gs in two), steps
    log = saved(sim.events)  # the genesis a file holds has its keys sorted, so its goods come in another order
    assert list(log[0].data["population"]["stakes"]["goods"]["items"]) == sorted(ITEMS) != list(G.GOODS)
    back = replay(log)
    assert back.state_hash() == sim.state_hash() and goods_log_violations(log) == []
    for s in (sim, back):
        assert list(s.state["goods_stall"]) == list(s._goods()["items"]) == list(G.GOODS)


def test_the_stake_table_is_unchanged_by_the_players_acts():
    assert G.stake(True)["stall"] == G.STALL_DEFAULTS  # the acts add no parameter
