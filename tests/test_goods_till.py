"""make-work-real step 5b (plan/economy-work-real-plan.md, "Steps": close the coin loop): no coin from nowhere once
genesis is done. Behind `till`, an optional key of the goods stake in a world with side work: the market keeps a till
that takes what the stalls are paid and pays their sellers out of it, only while it holds the coin; no work mints a
wage (a maker lives by what it sells, a guard is paid by the chest, a trader by the till above its float); the chest
hands what it holds above its keep to the till each night; a household evens out a day's meals of coin at midnight and
its purse pays toward a meal; and anyone but a farmer or a guard whose household can't eat grows food on a plot. The
Checker proves that coin in hand, in the chest and in the till together never changes on a tick."""
import json

import pytest

from asiimov import goods as G
from asiimov.events import Event
from asiimov.invariants import Checker
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from asiimov.sim_economy import SHARE_MEALS, WORK_WAGE
from test_goods import saved


def world(seed=1, agents=25, till=True):
    g = G.stake(True, True, work=True, wear=True, split=True, side=True, till=till)
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": g}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def total(sim):
    return sum(a["inv"]["coin"] for a in sim.state["agents"]) + sim.state["chest"] + sim.state.get("till", 0)


def one(sim, role, k=0):
    return [a for a in sim.state["agents"] if a["role"] == role][k]


# ------------------------------------------------------------------ the stake
def test_till_is_an_optional_key_that_needs_side_work():
    assert "till" not in G.stake(True, True, work=True, side=True)
    st = G.stake(True, True, work=True, side=True, till=True)
    assert st["till"] == G.TILL_DEFAULTS and G.check(st) is None
    assert "till needs" in G.check({**G.stake(True, True, work=True), "till": dict(G.TILL_DEFAULTS)})  # no side
    assert "till needs" in G.check({**st, "till": {"start": 10}})
    assert "till needs" in G.check({**st, "till": {**G.TILL_DEFAULTS, "float": -1}})


def test_a_world_without_the_key_keeps_its_minted_wage():
    sim = world(till=False)
    sim.run_until(2 * TICKS_PER_DAY)
    assert "till" not in sim.state and not sim._till()
    paid = [e for e in sim.events if e.kind == "produce" and "coin" in e.data]
    assert paid and all(e.data == {"coin": WORK_WAGE} for e in paid)
    assert not [e for e in sim.events if e.kind == "share"]


# ------------------------------------------------------------------ no coin from nowhere
def test_coin_in_hand_chest_and_till_never_changes_and_the_log_replays():
    sim = world()
    assert sim.state["till"] == G.TILL_DEFAULTS["start"] * 25
    c, bad, start = Checker(sim), [], None
    while sim.state["tick"] < 4 * TICKS_PER_DAY:
        bad += c.step()
        start = total(sim) if start is None else start
        assert total(sim) == start
    assert bad == []
    paid = [e for e in sim.events if e.kind == "produce" and "coin" in e.data]
    assert paid and {e.data["from"] for e in paid} <= {"chest", "till"}
    makers = {r for g, row in sim._goods()["items"].items() for r in [row["maker"]]}
    assert not any(sim.state["agents"][e.actor]["role"] in makers for e in paid)  # a maker lives by what it sells
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_at_the_days_end_the_chest_hands_what_it_holds_above_its_keep_to_the_till():
    sim = world()
    sim.run_until(TICKS_PER_DAY - 1)
    keep = G.TILL_DEFAULTS["chest"] * 25
    sim.state["chest"], till = keep + 30, sim.state["till"]
    c = Checker(sim)
    n = len(sim.events)
    assert c.step() == []
    e = next(e for e in sim.events[n:] if e.kind == "chest_spent")
    assert e.data["coin"] == 30 and e.data["chest"] == keep and sim.state["chest"] == keep
    assert sim.state["till"] == e.data["till"] and e.data["till"] >= till  # it adds 30; the tick's sales move it too


def test_the_checker_finds_a_wage_from_nowhere():
    sim = world()
    sim.run_until(TICKS_PER_DAY)
    c = Checker(sim)
    c.before()
    a = one(sim, "guard")
    a["inv"]["coin"] += WORK_WAGE
    sim._emit("produce", "rule", a["id"], {"coin": WORK_WAGE}, [])
    sim.step()
    bad = c.after()
    assert any("a wage from nowhere" in v for v in bad) and any("coin from nowhere" in v for v in bad), bad


# ------------------------------------------------------------------ the till pays only what it holds
def test_a_dry_till_buys_no_food_and_the_farmer_keeps_it():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    a = one(sim, "farmer")
    sim.state["till"] = 0
    a["inv"]["food"], n = 20, len(sim.events)
    sim._farmer_sells(a)
    assert a["inv"]["food"] == 20 and not [e for e in sim.events[n:] if e.kind == "sell"]
    sim.state["till"] = 3 * sim._sell_price() + 1  # enough for three
    sim._farmer_sells(a)
    e = sim.events[-1]
    assert e.kind == "sell" and e.data["food"] == 3 and sim.state["till"] == 1


def test_a_dry_till_takes_no_unit_to_the_goods_stall():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    good = "hoe"
    sim.state["goods_stall"][good]["stock"] = 0
    assert sim._stall_takes(good)
    sim.state["till"] = sim._stall_pays(good) - 1
    assert not sim._stall_takes(good)


def test_a_guard_is_paid_by_the_chest_or_else_by_the_till_above_its_float():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    g = one(sim, "guard")
    sim.state["chest"], coin, n = WORK_WAGE - 1, g["inv"]["coin"], len(sim.events)
    sim.state["till"] = G.TILL_DEFAULTS["float"] * 25 + WORK_WAGE - 1  # nor the till above its float
    sim._wage(g)
    assert g["inv"]["coin"] == coin and len(sim.events) == n
    sim.state["till"] += 1  # the till pays what the chest can't
    sim._wage(g)
    assert g["inv"]["coin"] == coin + WORK_WAGE and sim.events[-1].data == {"coin": WORK_WAGE, "from": "till"}
    coin = g["inv"]["coin"]
    sim.state["chest"] = WORK_WAGE
    sim._wage(g)
    assert g["inv"]["coin"] == coin + WORK_WAGE and sim.state["chest"] == 0
    assert sim.events[-1].data == {"coin": WORK_WAGE, "from": "chest"}


def test_a_trader_is_paid_by_the_till_above_its_float():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    t = one(sim, "trader")
    floor = G.TILL_DEFAULTS["float"] * 25
    sim.state["till"], coin = floor + WORK_WAGE - 1, t["inv"]["coin"]
    sim._wage(t)
    assert t["inv"]["coin"] == coin
    sim.state["till"] = floor + WORK_WAGE
    sim._wage(t)
    assert t["inv"]["coin"] == coin + WORK_WAGE and sim.state["till"] == floor
    assert sim.events[-1].data == {"coin": WORK_WAGE, "from": "till"}


# ------------------------------------------------------------------ a household keeps its own
def family_of_two(sim):
    """A family with two grown members, neither held: (its grown members)."""
    ag = sim.state["agents"]
    for f in sim.state["families"]:
        grown = [ag[m] for m in f["members"] if ag[m]["role"] != "child"]
        if len(grown) >= 2:
            return grown
    raise AssertionError("no family of two grown")


def test_at_midnight_the_richest_member_tops_a_poor_one_up_to_a_days_meals():
    sim = world()
    sim.run_until(TICKS_PER_DAY)
    grown = family_of_two(sim)
    for m in grown:
        m["inv"]["coin"] = 100
    poor, rich = grown[0], grown[1]
    poor["inv"]["coin"], rich["inv"]["coin"] = 1, 500
    price = sim._price()
    c = Checker(sim)
    n = len(sim.events)
    assert c.step() == []
    day = SHARE_MEALS * price
    e = next(e for e in sim.events[n:] if e.kind == "share" and e.actor == poor["id"])
    assert e.data["from"] == rich["id"] and e.data["coin"] == day - 1 and e.data["keep"] == day


def test_a_forged_share_is_found():
    sim = world()
    sim.run_until(TICKS_PER_DAY - 1)
    grown = family_of_two(sim)
    c = Checker(sim)
    c.before()
    a, b = grown[:2]
    sim._emit("share", "rule", a["id"], {"from": b["id"], "coin": 5, "had": 0, "keep": 4, "house": [[b["id"], 50]]}, [])
    sim.step()
    assert any("share" in v for v in c.after())


def test_a_meal_short_of_its_price_is_paid_toward_by_the_household_purse():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    grown = family_of_two(sim)
    a, b = grown[0], grown[1]
    a.update(place="market")
    a["inv"].update(coin=1, food=0)
    b["inv"]["coin"] = 50
    sim.state["market_food"] = 20
    c = Checker(sim)
    c.before()
    eid = sim._emit("act", "rule", a["id"], {"action": "buy_food"}, [])
    sim._buy(a, eid)
    sim.step()
    assert c.after() == []
    p = next(e for e in sim.events if e.kind == "purse" and e.actor == a["id"])
    r = sim.events[p.id + 1]
    assert p.data["good"] == "food" and p.data["from"] == b["id"] and r.data["action"] == "buy_food"
    assert r.data["food"] == 1 and p.id in r.parents


# ------------------------------------------------------------------ labour follows what the household lacks
def test_a_trader_whose_household_cant_eat_grows_food_and_a_guard_stays_at_its_post():
    sim = world()
    sim.run_until(TICKS_PER_DAY // 2)
    for role in ("trader", "guard"):
        a = one(sim, role)
        for m in sim.state["families"][a["family"]]["members"]:
            sim.state["agents"][m]["inv"].update(coin=0, food=0)
        a.update(activity="work", place="workplace")
        from asiimov.sim_base import WORKPLACE
        got = sim._side_pick(a, "work", WORKPLACE[role], None)
        assert got == ("plot" if role == "trader" else None), (role, got)
