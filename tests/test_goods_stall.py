"""economy-1 step 3a (plan/economy-1-design.md, "Step 3 proposal"): the goods stall. One capped stock of each good at
the market, which makers fill from work that would be wasted at `hold` and a buyer falls back on when its maker has
none; each good's price follows that stock, a maker's own sale is at the same price, a dear good is bought for today
only and pulls its makers to work. Behind `stall`, an optional key of the goods stake: a world without it is 88's."""
import json
from dataclasses import replace

import pytest

from asiimov import goods as G
from asiimov import persist
from asiimov.inhabitant import view
from asiimov.invariants import Checker, goods_log_violations, goods_totals
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from test_goods import saved

ITEMS = G.DEFAULTS["items"]


def world(seed=1, agents=100, stall=True):
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(stall)}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})


def up(sim):
    sim.run_until(TICKS_PER_DAY + 60)
    return sim


def one(sim, role):
    return next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"] and a["override"] is None)


def held(sim):
    """(each good's price in force, the stall's stock of each): where the log check starts from after a test has set
    a stall by hand."""
    return ({g: sim._good_price(g) for g in ITEMS}, {g: sim.state["goods_stall"][g]["stock"] for g in ITEMS})


def dear(sim, good, over):
    """Put `good` `over` coins above its posted price, as a run-down stall would."""
    cap, n = sim._stall_cap(good)
    st = sim.state["goods_stall"][good]
    st["stock"] = {0: n, 1: -(-n // 2), 2: -(-n // 4), 3: 0}[over]
    st["price"] = sim._good_price_now(good)
    assert st["price"] == ITEMS[good]["price"] + over
    return st


# ------------------------------------------------------------------ the stake
def test_the_stall_is_an_optional_key_of_the_goods_stake():
    assert G.check(G.stake()) is None and G.stake() == G.DEFAULTS and "stall" not in G.stake()
    assert G.check(G.stake(True)) is None and G.stake(True)["stall"] == G.STALL_DEFAULTS == {"days": 2, "sick_per": 8}
    for bad in ({}, {"days": 2}, {"days": 0, "sick_per": 8}, {"days": 2, "sick_per": 8, "more": 1}, 1):
        assert G.check({**G.stake(), "stall": bad}) == "goods: stall needs days and sick_per of 1 or more"
    assert "goods_stall" not in world(stall=False).state


def test_a_new_world_puts_a_days_use_of_each_good_on_the_stall_at_its_posted_price():
    sim = world()
    ag = sim.state["agents"]
    users = {g: sum(a["role"] in row["users"] for a in ag) for g, row in ITEMS.items()}
    assert sim._stall_cap("tools") == (2 * users["tools"], users["tools"])
    assert sim._stall_cap("wood") == (2 * users["wood"], users["wood"])
    assert sim._stall_cap("remedy") == (len(ag) // 8, len(ag) // 16)
    for g, st in sim.state["goods_stall"].items():
        assert st == {"stock": sim._stall_cap(g)[1], "price": ITEMS[g]["price"], "step": None, "buys": [], "sells": []}
        assert not sim._good_dear(g)


# ------------------------------------------------------------------ makers fill it
def test_a_maker_at_hold_makes_for_the_stall_until_the_stall_is_full():
    sim = up(world())
    c = one(sim, "crafter")
    st, hold = sim.state["goods_stall"]["tools"], ITEMS["tools"]["hold"]
    c["inv"]["tools"], coin, stock, n0 = hold, c["inv"]["coin"], st["stock"], len(sim.events)
    sim._make_good(c)
    made, sold = sim.events[n0:]
    assert (made.kind, made.actor, made.data) == ("made", c["id"], {"goods": {"tools": 1}})
    assert (sold.kind, sold.actor, sold.data) == ("sell_good", c["id"], {"goods": {"tools": 1}, "coin": 1})
    assert made.id in sold.parents and st["sells"][-1] == sold.id
    assert (c["inv"]["tools"], c["inv"]["coin"], st["stock"]) == (hold, coin + 1, stock + 1)  # at posted 1 it pays 1
    c["inv"]["tools"], n0 = hold - 1, len(sim.events)  # under hold the unit is its own, as before
    sim._make_good(c)
    assert [e.kind for e in sim.events[n0:]] == ["made"] and c["inv"]["tools"] == hold and st["stock"] == stock + 1
    st["stock"], n0 = sim._stall_cap("tools")[0], len(sim.events)  # a full stall takes nothing: the work makes nothing
    sim._make_good(c)
    assert sim.events[n0:] == [] and c["inv"]["tools"] == hold
    assert goods_log_violations(sim.events) == []


def test_the_stall_pays_the_price_less_one_and_a_held_bodys_hands_sell_nothing_by_rule():
    sim = up(world())
    c = one(sim, "crafter")
    st = dear(sim, "tools", 2)
    c["inv"]["tools"], coin, n0 = ITEMS["tools"]["hold"], c["inv"]["coin"], len(sim.events)
    st["step"] = 7
    sim._make_good(c)
    sold = sim.events[-1]
    assert sold.data == {"goods": {"tools": 1}, "coin": 2} and c["inv"]["coin"] == coin + 2 and 7 in sold.parents
    sim.step([{"kind": "possess", "agent": c["id"]}])
    n0 = len(sim.events)
    sim._make_good(c)  # selling to the stall is the player's act, not a rule's
    assert not [e for e in sim.events[n0:] if e.kind in ("made", "sell_good")]


def test_the_stall_never_pays_for_a_unit_more_than_it_then_asks_for_it():
    """Steering 2026-12-10 02:35Z: coin enters the world as wages, never through the stall's own prices. 92 paid
    today's price less one: on a thin stall (25 villagers' remedies: a day's use is one unit) that was 5 for a unit
    the stall then asked 3 for. A sale pays one less than the ladder asks at the stock after it."""
    sim = up(world(3, 25))
    h = one(sim, "healer")
    st = sim.state["goods_stall"]["remedy"]
    assert sim._stall_cap("remedy") == (3, 1)
    st["stock"], st["price"] = 0, ITEMS["remedy"]["price"] + 3  # empty, three steps up
    h["inv"]["remedy"], h["making"], coin, n0 = ITEMS["remedy"]["hold"], 0, h["inv"]["coin"], len(sim.events)
    h0 = held(sim)
    sim._make_good(h)
    sold = sim.events[-1]
    assert sold.kind == "sell_good" and sold.data == {"goods": {"remedy": 1}, "coin": 2} and h["inv"]["coin"] == coin + 2
    assert st["stock"] == 1 and sim._good_price_now("remedy") == 3  # what it asks for the unit it now holds
    assert goods_log_violations(sim.events, n0, *h0) == []
    paid_more = sim.events[:sold.id] + [replace(sold, data={**sold.data, "coin": 5})]
    assert any(v.startswith(f"event {sold.id}: sale to the stall") for v in goods_log_violations(paid_more, n0, *h0))
    for agents in (25, 100):  # every stock of every good, at every price that can be in force
        roles = [a["role"] for a in world(3, agents).state["agents"]]
        for good, row in ITEMS.items():
            cap, day = G.stall_cap(G.stake(True), roles, good)
            for s in range(cap):
                asks = G.stall_price(row, s + 1, day)
                for price in range(row["price"], row["price"] + G.STALL_STEPS + 1):
                    pays = G.stall_pays(row, price, s, day)
                    assert 1 <= pays <= max(1, price - 1) and (pays < asks or pays == asks == 1), (agents, good, s, price)


# ------------------------------------------------------------------ the price
def test_a_goods_price_follows_its_stalls_stock_and_a_step_cites_what_moved_it():
    sim = up(world())
    st, base = sim.state["goods_stall"]["tools"], ITEMS["tools"]["price"]
    cap, n = sim._stall_cap("tools")
    for stock, over in ((cap, 0), (n, 0), (n - 1, 1), (-(-n // 2), 1), (n // 2 - 1, 2), (-(-n // 4), 2), (n // 4 - 1, 3),
                        (0, 3)):
        st["stock"] = stock
        assert sim._good_price_now("tools") == base + over, (stock, n)
    assert G.STALL_STEPS == 3
    st["stock"], st["buys"], n0 = n // 2 - 1, [3, 4], len(sim.events)
    h0 = held(sim)
    sim._goods_reprice()
    (step,) = sim.events[n0:]
    assert goods_log_violations(sim.events, n0, *h0) == []
    assert (step.kind, step.actor) == ("good_price", None) and step.parents == [3, 4]
    assert step.data == {"good": "tools", "price": base + 2, "was": base, "stock": n // 2 - 1}
    assert st["price"] == base + 2 and st["step"] == step.id and sim._good_dear("tools")
    assert sim._good_price_cause("tools") == [step.id] and sim._good_price_cause("wood") == []
    st["stock"], st["sells"], n0 = cap, [9], len(sim.events)
    h0 = held(sim)
    sim._goods_reprice()
    (fall,) = sim.events[n0:]
    assert fall.data["price"] == base and fall.parents == [9] and not sim._good_dear("tools")
    assert sim._price() == sim.state["stall"]["price"]  # the food stall's price is its own
    assert goods_log_violations(sim.events, n0, *h0) == []
    bad = goods_log_violations(sim.events)  # the log alone: a step for a stock no sale or buy in it accounts for
    assert any(v.startswith(f"event {step.id}: good_price") for v in bad), bad


def test_a_makers_own_sale_is_at_the_stalls_price_and_a_dear_good_is_bought_for_today_only():
    sim = up(world())
    f = one(sim, "farmer")
    b = next(a for a in sim.state["agents"] if a["role"] == "crafter" and a["family"] != f["family"])
    f["inv"]["tools"], f["inuse"], f["inv"]["coin"], b["inv"]["tools"] = 0, {}, 20, 5
    st = dear(sim, "tools", 2)
    st["step"] = 11
    r = sim.events[sim._trade(f, b, 0)]
    assert r.data == {"action": "trade", "ok": True, "why": "supplied", "to": b["id"], "coin": 3, "goods": {"tools": 1}}
    assert 11 in r.parents and f["recent"][-1].endswith(f"got 1 tool from {b['name']} for 3 coin")
    f["inv"]["tools"], f["inuse"], f["inv"]["coin"] = 0, {}, 2
    r = sim.events[sim._trade(f, b, 0)]
    assert (r.data["ok"], r.data["why"]) == (False, "no coin") and 11 in r.parents
    dear(sim, "tools", 0)
    f["inv"]["coin"] = 20
    assert sim.events[sim._trade(f, b, 0)].data["goods"] == {"tools": 2}  # at its posted price, two days as before
    f["inv"]["tools"], f["inuse"], f["trade_try"], f["override"] = 1, {}, {}, None
    f["plan"], f["habit"] = [], "home"  # outside a work block a villager buys ahead, but not a dear good
    n0 = len(sim.events)
    dear(sim, "tools", 1)
    sim._trade_due(f)
    assert not [e for e in sim.events[n0:] if e.kind == "trade_due"]
    dear(sim, "tools", 0)
    sim._trade_due(f)
    assert [e.data["need"] for e in sim.events[n0:] if e.kind == "trade_due"] == ["crafter"]


def test_an_offer_weighs_a_good_at_todays_price():
    sim = up(world())
    assert sim._worth({"tools": 2, "coin": 1}) == 3
    dear(sim, "tools", 2)
    assert sim._worth({"tools": 2, "coin": 1}) == 7


# ------------------------------------------------------------------ the fallback buy
def test_a_run_that_finds_none_to_sell_goes_on_to_the_market_and_buys_at_the_stall():
    sim = up(world())
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"], f["trade_try"], f["inv"]["coin"], f["occasion"] = 0, {}, {}, 20, None
    for c in sim.state["agents"]:
        if c["role"] == "crafter":
            c["inv"]["tools"] = 0
    st, day = sim.state["goods_stall"]["tools"], sim.state["tick"] // TICKS_PER_DAY
    sim._trade_due(f)
    b = sim.state["agents"][f["override"]["target"]]
    rid = sim._trade(f, b, f["override"]["event"])
    assert sim.events[rid].data["why"] == "none to sell" and f["stall_go"] == {"crafter": [day, rid]}
    sim._end_step(f, "deliberate", False, "none to sell")
    f["override"] = None
    sim._trade_due(f)
    assert f["override"]["do"] == "shop" and f["override"]["good"] == "tools" and f["override"]["event"] == rid
    assert f["stall_go"] == {}
    world_coin = sum(a["inv"]["coin"] for a in sim.state["agents"])
    held, stock = goods_totals(sim)["tools"], st["stock"]
    assert sim.events[sim._stall_buy(f, rid, "tools")].data == {"action": "stall_buy", "ok": False, "why": "not at market"}
    f["place"], f["occasion"] = "market", None
    r = sim.events[sim._stall_buy(f, rid, "tools")]
    assert r.data == {"action": "stall_buy", "ok": True, "why": "bought", "goods": {"tools": 2}, "coin": 2}
    assert rid in r.parents and st["buys"][-1] == r.id and st["stock"] == stock - 2 and f["inv"]["tools"] == 2
    assert f["recent"][-1].endswith("bought 2 tools at the market for 2 coin")
    assert sum(a["inv"]["coin"] for a in sim.state["agents"]) == world_coin - 2  # the coin leaves the world
    assert goods_totals(sim)["tools"] == held  # and the units only change hands
    st["stock"], f["inv"]["tools"], f["inuse"] = 0, 0, {}
    r = sim.events[sim._stall_buy(f, rid, "tools")]
    assert r.data == {"action": "stall_buy", "ok": False, "why": "none to sell"} and f["occasion"] is None
    f["override"] = None  # an empty stall is not walked to: the day's try is spent
    f["stall_go"] = {"crafter": [day, rid]}
    sim._trade_due(f)
    assert f["override"] is None and f["stall_go"] == {}
    assert goods_log_violations(sim.events) == []


def test_a_household_sends_no_second_adult_for_a_remedy_while_one_walks_to_the_stall():
    sim = up(world())
    fam = next(f for f in sim.state["families"]
               if sum(sim.state["agents"][m]["role"] in ("farmer", "crafter", "guard", "trader") for m in f["members"]) >= 2)
    a, b = [sim.state["agents"][m] for m in fam["members"]
            if sim.state["agents"][m]["role"] in ("farmer", "crafter", "guard", "trader")][:2]
    for m in fam["members"]:
        sim.state["agents"][m]["inv"]["remedy"] = 0
    sim._make_sick(a, [])
    assert "healer" in sim._sick_needs(b)
    b["override"] = {"do": "shop", "target": None, "left": 18, "event": 0, "good": "remedy"}
    assert "healer" not in sim._sick_needs(a) and "healer" not in sim._sick_needs(b)
    b["override"] = {"do": "shop", "target": None, "left": 18, "event": 0}  # a walk to the food stall is not one
    assert "healer" in sim._sick_needs(a)


def test_a_world_without_the_stall_sends_nobody_to_the_market_for_goods():
    sim = up(world(stall=False))
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"], f["trade_try"], f["inv"]["coin"] = 0, {}, {}, 20
    for c in sim.state["agents"]:
        if c["role"] == "crafter":
            c["inv"]["tools"] = 0
    sim._trade_due(f)
    sim._trade(f, sim.state["agents"][f["override"]["target"]], f["override"]["event"])
    assert "stall_go" not in f and sim._good_price("tools") == ITEMS["tools"]["price"] and not sim._good_dear("tools")
    c = one(sim, "crafter")
    c["inv"]["tools"], n0 = ITEMS["tools"]["hold"], len(sim.events)
    sim._make_good(c)
    assert sim.events[n0:] == [] and not sim._dear_pull(c)


# ------------------------------------------------------------------ supply answers the price
def test_a_dear_good_pulls_its_makers_to_work_by_how_much_they_care_for_wealth():
    sim = up(world())
    c, f = one(sim, "crafter"), one(sim, "farmer")
    c["needs"].update({"fatigue": 0, "loneliness": 0})
    c["need_weights"].update({"wealth": 30, "belonging": 500})
    c["inv"]["coin"] = 500  # rich, and caring more for company: nothing else would send it to work
    c["traits"]["openness"] = 0
    assert sim._habit(c) == "home" and not sim._dear_pull(c)
    dear(sim, "tools", 1)
    assert not sim._dear_pull(c) and sim._habit(c) == "home"  # 30 x 1 is under 60
    dear(sim, "tools", 2)
    assert sim._dear_pull(c) and sim._habit(c) == "work"  # 30 x 2
    c["need_weights"]["wealth"] = 60
    dear(sim, "tools", 1)
    assert sim._dear_pull(c)
    assert not sim._dear_pull(f)  # wood is not dear: a farmer is not pulled by the price of tools
    c["needs"]["fatigue"] = 800
    assert sim._habit(c) == "rest"  # a tired body rests first


# ------------------------------------------------------------------ the view
def test_the_view_shows_todays_prices_anywhere_and_the_stalls_stock_at_the_market():
    sim = up(world())
    f = one(sim, "farmer")
    dear(sim, "tools", 2)
    sim.step([{"kind": "possess", "agent": f["id"]}])
    v = view(sim, f["id"])
    assert v["prices"] == {"wood": 1, "tools": 3, "remedy": 3}
    assert ("stall" in v) == (f["place"] == "market")
    f["place"] = "market"
    assert view(sim, f["id"])["stall"] == {g: st["stock"] for g, st in sim.state["goods_stall"].items()}
    plain = up(world(stall=False))
    g = one(plain, "farmer")
    plain.step([{"kind": "possess", "agent": g["id"]}])
    assert "prices" not in view(plain, g["id"]) and "stall" not in view(plain, g["id"])


# ------------------------------------------------------------------ the ledgers
def test_the_checker_reads_the_stall_in_the_coin_and_goods_ledgers():
    sim = up(world())
    c = Checker(sim)
    assert c.step() == []
    crafter = one(sim, "crafter")
    c.before()
    sim.step([])
    crafter["inv"]["coin"] += 1  # coin from nowhere
    assert any(v.split(": ", 1)[1].startswith("coin ledger") for v in c.after())
    c.before()
    sim.step([])
    sim.state["goods_stall"]["tools"]["stock"] += 1  # a unit from nowhere
    assert any("tools ledger" in v for v in c.after())


def test_the_log_check_holds_a_stall_sale_and_a_stall_buy_to_the_price_in_force():
    sim = world(3, 25)
    c, bad = Checker(sim), []
    while sim.state["tick"] < 3 * TICKS_PER_DAY:
        bad += c.step()
    sim.finish()
    assert bad == [] and goods_log_violations(sim.events) == []
    ev = list(sim.events)
    buy = next(e for e in ev if e.kind == "receipt" and e.data["action"] == "stall_buy" and e.data["ok"])
    sale = next(e for e in ev if e.kind == "sell_good")
    step = next(e for e in ev if e.kind == "good_price")
    for e, data, what in ((buy, {**buy.data, "coin": buy.data["coin"] + 1}, "stall buy"),
                          (buy, {**buy.data, "to": 0}, "stall buy"),
                          (sale, {**sale.data, "coin": sale.data["coin"] + 1}, "sale to the stall"),
                          (step, {**step.data, "was": step.data["was"] + 1}, "good_price"),
                          (step, {**step.data, "price": ITEMS[step.data["good"]]["price"] + 4}, "good_price")):
        tampered = ev[:e.id] + [replace(e, data=data)] + ev[e.id + 1:]
        assert any(v.startswith(f"event {e.id}: {what}") for v in goods_log_violations(tampered)), what
    plain = world(3, 25, stall=False)
    plain.run_until(TICKS_PER_DAY)
    plain.finish()
    with_sale = list(plain.events) + [replace(sale, id=len(plain.events))]
    assert goods_log_violations(with_sale)  # a world with no stall has no sale to one


# ------------------------------------------------------------------ whole worlds
@pytest.mark.parametrize("seed,agents,days", [(1, 100, 4), (3, 25, 6)])
def test_a_stall_world_runs_clean_balances_coin_and_goods_and_replays(seed, agents, days):
    sim = world(seed, agents)
    c, bad = Checker(sim), []
    while sim.state["tick"] < days * TICKS_PER_DAY:
        bad += c.step()
    sim.finish()
    assert bad == []
    assert goods_log_violations(sim.events) == []  # the prices followed from the log alone
    sales = [e for e in sim.events if e.kind == "sell_good"]
    assert len(sales) > 5 and all(e.data["coin"] >= 1 for e in sales)
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it
    if agents == 25:  # seed 3's village is short of crafters: tools stay dear and buyers go on to the stall
        buys = [e for e in sim.events if e.kind == "receipt" and e.data["action"] == "stall_buy"]
        steps = [e for e in sim.events if e.kind == "good_price" and e.data["good"] == "tools"]
        assert any(e.data["ok"] for e in buys) and steps and sim._good_dear("tools")
        assert not [e for e in sim.events if e.kind == "price" and "good" in e.data]  # `price` stays the food stall's


def test_a_started_world_records_the_stall_and_resumes_to_the_same_bytes(tmp_path):
    def run(out, stop):
        r = persist.start(str(out), 3, 25, StubMind(), days=2, goods=G.stake(True))
        if stop:
            r.advance(TICKS_PER_DAY + 17)
            r = persist.resume(str(out), StubMind())
        r.advance(2 * TICKS_PER_DAY)
        r.finish()
        return (out / "events.jsonl").read_bytes()

    whole, resumed = run(tmp_path / "a", False), run(tmp_path / "b", True)
    assert whole == resumed and b'"sell_good"' in whole
    assert persist.config(str(tmp_path / "a"))["goods"]["stall"] == G.STALL_DEFAULTS
