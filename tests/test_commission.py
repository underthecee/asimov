"""Engine 157 K3 (--market-commission; plan/aorangi-progression-and-refinement.md §3, 02-engine-157-blueprint.md §2.1,
§2.3, §2.5, §2.9 #6).

A trader's bench wage is gone. Each meal sold at the market pays the stake's commission to the traders on duty as the
tick began (awake, standing at the market, at work there, in their own hours), the buyer aside: split evenly, the
remainder a coin each to the lowest ids, in one `commission` event citing the buy. With nobody on duty the meals were
unattended and nothing is paid. The duty set is read when the tick opens (Sim._begin), so the Checker can read it again
from the state before the step. Off by default: a world without the key is the world it was.
"""
import pytest

from asiimov import persist
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import MARKET, TICKS_PER_DAY, WORK_WAGE
from asiimov.world import core_v2_stakes
from keyed_ledger import keyed_world, on_duty as duty_by_the_plan, resumed_matches, run_checked

TRADERS = (1, 13, 23)  # seed 31's traders
BUYER = 0  # a farmer of a household of one: its buy wants only what it asks for


def at_work(sim, *ids):
    """The villagers `ids` awake at the market, standing there, at work."""
    for i in ids:
        sim.state["agents"][i].update(place="market", asleep=False, route=None, activity="work",
                                      sleep_tick=sim.state["tick"] + 60)


def open_tick(sim) -> list:
    """Open the tick as step() or the first take() does (Sim._begin), here once more, so the duty set is read from the
    state the test just set. Returns it."""
    sim._window = None
    sim._begin()
    return sim._duty


def buy(sim, meals, who=BUYER, eid=0):
    """`who` buys `meals` at a stocked stall (an explicit buy of at least that many, holding enough already that it
    wants no more), for act `eid` (genesis stands in). Returns the receipt and any commission."""
    a = sim.state["agents"][who]
    a.update(place="market", asleep=False, route=None, sleep_tick=sim.state["tick"] + 60)
    a["inv"]["food"], a["inv"]["coin"], a["needs"]["hunger"] = 20, 200, 0
    sim.state["market_food"] = max(sim.state["market_food"], meals + 5)
    n = len(sim.events)
    sim._buy(a, eid, minimum=meals)
    (r,) = [e for e in sim.events[n:] if e.kind == "receipt"]
    return r, [e for e in sim.events[n:] if e.kind == "commission"]


@pytest.fixture
def market(tmp_path):
    return keyed_world(tmp_path, market_commission=True)


# ------------------------------------------------------------------ no wage
def test_a_trader_has_no_wage_under_market(market, tmp_path):
    trader = market.state["agents"][TRADERS[0]]
    trader["plan_event"] = 0
    coin, n = trader["inv"]["coin"], len(market.events)
    market._wage(trader)
    assert len(market.events) == n and trader["inv"]["coin"] == coin
    plain = keyed_world(tmp_path / "plain")
    for sim, role in ((market, "crafter"), (market, "guard"), (plain, "trader")):  # every other wage is as it was
        a = next(x for x in sim.state["agents"] if x["role"] == role)
        a["plan_event"], coin, n = 0, a["inv"]["coin"], len(sim.events)
        sim._wage(a)
        (p,) = sim.events[n:]
        assert (p.kind, p.data, a["inv"]["coin"]) == ("produce", {"coin": WORK_WAGE}, coin + WORK_WAGE)


# ------------------------------------------------------------------ on duty
def test_on_duty_is_a_trader_awake_standing_at_the_market_at_work_in_its_own_hours(market, monkeypatch):
    sim = market
    at_work(sim, *TRADERS, 2)  # and a guard (2) at work there: no trader
    assert open_tick(sim) == list(TRADERS) == duty_by_the_plan(sim)
    one, two, three = (sim.state["agents"][i] for i in TRADERS)
    for change in ({"asleep": True}, {"place": "plaza"}, {"route": [["market", 1]]}, {"activity": "socialize"},
                   {"activity": "eat"}):
        was = {k: one[k] for k in change}
        one.update(change)
        assert open_tick(sim) == list(TRADERS[1:]) == duty_by_the_plan(sim), change
        one.update(was)
    monkeypatch.setattr(sim, "_own_hours", lambda a: a["id"] != TRADERS[2])  # a body held free, past its own day
    assert open_tick(sim) == list(TRADERS[:2])


# ------------------------------------------------------------------ the split
@pytest.mark.parametrize("duty, meals, who, to", [
    (TRADERS, 1, BUYER, [[1, 1], [13, 1], [23, 0]]),  # 2 coin among three: the lowest ids first
    (TRADERS, 3, BUYER, [[1, 2], [13, 2], [23, 2]]),
    (TRADERS, 4, BUYER, [[1, 3], [13, 3], [23, 2]]),
    (TRADERS, 3, 13, [[1, 3], [23, 3]]),  # a trader buying pays no commission to itself
    ((23,), 2, BUYER, [[23, 4]]),
])
def test_a_meal_sold_pays_the_traders_on_duty(market, duty, meals, who, to):
    sim = market
    at_work(sim, *duty)
    assert open_tick(sim) == list(duty)
    coin = {i: sim.state["agents"][i]["inv"]["coin"] for i in TRADERS}
    if who in coin:
        coin[who] = 200 - meals * sim._price()  # (buy() hands the buyer 200 coin first)
    r, (c,) = buy(sim, meals, who)
    assert (r.data["ok"], r.data["food"]) == (True, meals)
    assert (c.kind, c.origin, c.actor, c.parents) == ("commission", "rule", None, [r.id])
    assert c.data == {"coin": MARKET["commission"] * meals, "meals": meals, "to": to}
    paid = dict(map(tuple, to))
    assert {i: sim.state["agents"][i]["inv"]["coin"] for i in TRADERS} == {i: coin[i] + paid.get(i, 0) for i in TRADERS}


def test_meals_nobody_attends_pay_nothing(market):
    sim = market
    assert open_tick(sim) == []  # midnight: every trader asleep
    r, out = buy(sim, 2)
    assert r.data["ok"] and r.data["food"] == 2 and not out
    at_work(sim, 13)
    assert open_tick(sim) == [13]
    r, out = buy(sim, 2, who=13)  # the one trader on duty is the buyer
    assert r.data["ok"] and not out
    r, out = buy(sim, 0)  # a buy that takes nothing (it holds enough) pays nothing either
    assert r.data["why"] == "had enough" and not out


def test_the_winter_stock_pays_its_commission_too(market):
    sim = market
    at_work(sim, *TRADERS)
    open_tick(sim)
    a = sim.state["agents"][BUYER]
    sim.state["stall"]["orders"][str(BUYER)] = {"n": 5, "event": 0}  # the harvest day's order, this trip's
    r, (c,) = buy(sim, 0)
    assert r.data == {"action": "buy_food", "ok": True, "why": "bought", "food": 5, "stock": 1}
    assert c.data == {"coin": 10, "meals": 5, "to": [[1, 4], [13, 3], [23, 3]]} and c.parents == [r.id]
    assert a["inv"]["food"] == 25


def test_no_commission_at_a_rate_of_nothing_or_without_the_key(tmp_path):
    zero = persist.start(str(tmp_path / "zero"), 31, 25, StubMind(), **{**core_v2_stakes(), "market": {"commission": 0}})
    zero.log.close()
    plain = keyed_world(tmp_path / "plain")
    for sim in (zero.sim, plain):
        at_work(sim, *TRADERS)
        assert open_tick(sim) == (list(TRADERS) if sim is zero.sim else [])  # (read only under the key)
        coin = [sim.state["agents"][i]["inv"]["coin"] for i in TRADERS]
        r, out = buy(sim, 3)
        assert r.data["ok"] and not out and [sim.state["agents"][i]["inv"]["coin"] for i in TRADERS] == coin


# ------------------------------------------------------------------ the tick's start
def test_the_duty_set_is_the_ticks_start(market):
    """Who a meal pays is who was on duty as the tick opened: one that leaves during the tick is still paid for it,
    one that arrives is paid from the next. Scratch, never in the state."""
    sim = market
    at_work(sim, 1, 13)
    assert open_tick(sim) == [1, 13]
    sim.state["agents"][1]["place"] = "plaza"  # leaves during the tick
    at_work(sim, 23)  # arrives
    sim._begin()  # (a later take, or the step itself: the window is open, nothing is read again)
    assert sim._duty == [1, 13]
    _, (c,) = buy(sim, 2)
    assert c.data["to"] == [[1, 2], [13, 2]]
    sim.state["tick"] += 1
    sim._begin()  # the next tick opens
    assert sim._duty == [13, 23] == duty_by_the_plan(sim)
    _, (c,) = buy(sim, 2)
    assert c.data["to"] == [[13, 2], [23, 2]]
    assert not any("duty" in k for k in sim.state)


def test_a_take_reads_the_duty_set_before_its_act(market):
    """The live path (time-1a): the tick's first take() opens it, and reads the duty set before applying its act; the
    step that follows reads nothing again."""
    sim = market
    sim.run_until(TICKS_PER_DAY // 2)
    at_work(sim, *TRADERS)
    assert sim._window != sim.state["tick"]  # between ticks: this one not yet opened
    possess = {"kind": "possess", "agent": TRADERS[2]}
    sim.take(possess)
    assert sim._duty == list(TRADERS)
    sim.state["agents"][TRADERS[2]]["place"] = "plaza"  # the body walks off before the step runs
    sim.step([possess])
    assert sim._duty == list(TRADERS)


# ------------------------------------------------------------------ a week, every tick under the ledgers
def test_a_week_of_a_market_with_commission_keeps_every_ledger(market):
    """Seed 31, 25 villagers, 7 days: every commission is the rate times the meals of the ok buy it cites, split among
    the traders on duty as the plan words it (read here from the state before each step), the buyer aside; every buy
    with someone on duty pays one; no trader earns a wage; the coin and food ledgers hold; and the log replays."""
    sim = market
    led, bad = run_checked(sim, 7 * TICKS_PER_DAY)
    assert not bad, bad[:5]
    assert led.counts["commission"] and led.counts["unattended"]
    paid = {}
    for e in sim.events:
        if e.kind == "commission":
            for i, share in e.data["to"]:
                paid[i] = paid.get(i, 0) + share
        assert not (e.kind == "produce" and "coin" in e.data and sim.state["agents"][e.actor]["role"] == "trader")
    assert set(paid) <= set(TRADERS) and sum(paid.values()) > 0
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_market_world_resumes_bit_for_bit(tmp_path):
    """The crash lands on day 1 with commissions paid before its snapshot and after it."""
    sim = resumed_matches(tmp_path, 2 * TICKS_PER_DAY, TICKS_PER_DAY + 70, market_commission=True)
    ticks = [e.tick for e in sim.events if e.kind == "commission"]
    assert ticks and ticks[-1] > TICKS_PER_DAY + 70
