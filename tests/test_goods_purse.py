"""economy-1 step 3b (plan/economy-1-design.md "Step 3b measured"; Steering 2026-12-10 05:31Z): the household's
purse, behind the goods stake's `purse`. A villager on its own supply run that stands before a unit for sale and is
short of the price is handed the shortfall by the family member carrying the most coin, who keeps a meal's price.
Nothing is asked and nothing is owed; a child's coin and a held body's are never drawn, and a held body draws none."""
import json

import pytest

from asiimov import goods as G
from asiimov import persist
from asiimov.invariants import Checker, goods_log_violations, goods_violations, state_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from test_goods import saved
from test_goods_stall import held


def village(seed=2, n=25, purse=True, stall=True):
    st = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(stall, purse)}
    return Sim(seed, n, StubMind(), genesis={**generate_population(seed, n), "stakes": st})


def short(sim, coin=0, house=(9,), role=None):
    """A grown villager with family, in the morning of day 2, about to run to its maker: it holds `coin` and none of
    the good, its grown family `house` coin each (the rest of them none), the maker three units. (the buyer, the
    maker, the good, its grown family in the members' order)."""
    sim.run_until(TICKS_PER_DAY + 54)
    ag = sim.state["agents"]
    for x in ag:
        mates = [ag[m] for m in sim.state["families"][x["family"]]["members"] if m != x["id"] and ag[m]["role"] != "child"]
        if x["role"] in ("child", "elder") or (role and x["role"] != role) or x["asleep"] or x["override"] is not None \
                or str(x["id"]) in sim.state["sick"]["ill"] or len(mates) < len(house) or not sim._trade_needs(x):
            continue
        need = sim._trade_needs(x)[0]
        y, good = sim._supplier(x, need), sim._good_of(need)
        if y is None or y["family"] == x["family"]:
            continue
        x["inv"].update({"coin": coin, good: 0})
        x.get("trade_try", {}).pop(need, None)
        x.get("inuse", {}).pop(good, None)
        y["inv"][good] = 3
        y["asleep"], y["override"] = 0, None
        for m, c in zip(mates, list(house) + [0] * len(mates)):
            m["inv"]["coin"] = c
        return x, y, good, mates
    raise AssertionError("no such villager")


def run_to(sim, x, kind="receipt", ticks=60, **data):
    """Step until `x` writes an event of `kind` (with `data`); the state and the logs checked each tick. The new
    events."""
    n = len(sim.events)
    for _ in range(ticks):
        m, h0 = len(sim.events), held(sim)
        sim.step()
        bad = state_violations(sim) + goods_violations(sim) + goods_log_violations(sim.events, m, *h0)
        assert not bad, bad
        for e in sim.events[m:]:
            if e.kind == kind and e.actor == x["id"] and all(e.data.get(k) == v for k, v in data.items()):
                return sim.events[n:]
    raise AssertionError(f"no {kind} {data} by {x['name']} in {ticks} ticks")


def one(events, kind, who, **data):
    return next(e for e in events if e.kind == kind and e.actor == who["id"]
                and all(e.data.get(k) == v for k, v in data.items()))


def test_the_stake_takes_a_purse_of_one_and_nothing_else():
    assert "purse" not in G.stake() and G.stake(purse=True)["purse"] == 1 and G.check(G.stake(True, True)) is None
    for bad in (0, 2, True, {"on": 1}):
        assert "purse" in G.check({**G.stake(), "purse": bad})


def test_a_world_without_the_purse_fails_the_buy_as_before():
    sim = village(purse=False)
    x, y, good, mates = short(sim)
    new = run_to(sim, x, action="trade")
    r = one(new, "receipt", x, action="trade")
    assert (r.data["ok"], r.data["why"]) == (False, "no coin") and not any(e.kind == "purse" for e in sim.events)
    assert mates[0]["inv"]["coin"] >= 9 - 0 and x["inv"][good] == 0


def test_a_short_buyer_is_handed_the_shortfall_by_its_family_and_buys_one_unit():
    sim = village()
    x, y, good, mates = short(sim, coin=0, house=(9,))
    price, was = sim._good_price(good), y["inv"]["coin"]
    new = run_to(sim, x, action="trade")
    p, r = one(new, "purse", x), one(new, "receipt", x, action="trade")
    giver = mates[0]
    assert p.actor == x["id"] and p.origin == "rule" and r.id == p.id + 1 and p.id in r.parents
    assert p.data == {"from": giver["id"], "coin": price, "good": good, "had": 0, "keep": sim._price(),
                      "house": [[m["id"], 9 if m is giver else 0] for m in mates]}
    assert (r.data["ok"], r.data["why"], r.data["goods"], r.data["coin"]) == (True, "supplied", {good: 1}, price)
    assert x["inv"]["coin"] == 0 and x["inv"][good] + sum(e.kind == "spent" and e.actor == x["id"] for e in new) == 1
    made = sum(e.kind == "made" and e.actor == y["id"] for e in new)
    assert y["inv"]["coin"] >= was + price and y["inv"][good] <= 2 + made
    assert any(f"{giver['name']} paid {price} coin toward my {G.bare(good)}" in n for n in map(str, x["recent"]))
    assert any(f"paid {price} coin toward {x['name']}'s {G.bare(good)}" in n for n in map(str, giver["recent"]))
    assert not sim.state.get("contracts", {}).get("open")  # nothing is owed


def test_only_the_shortfall_moves():
    sim = village()
    x, y, good, mates = short(sim, coin=3, house=(9,))
    pid = sim._purse(x, good, 5, len(sim.events) - 1)
    assert sim.events[pid].data["coin"] == 2 and sim.events[pid].data["had"] == 3
    assert (x["inv"]["coin"], mates[0]["inv"]["coin"]) == (5, 7)


def test_the_one_with_the_most_coin_gives_ties_by_id():
    sim = village(seed=3, n=100)
    x, y, good, mates = short(sim, house=(9, 12))
    new = run_to(sim, x, action="trade")
    assert one(new, "purse", x).data["from"] == mates[1]["id"]
    sim = village(seed=3, n=100)
    x, y, good, mates = short(sim, house=(12, 12))
    new = run_to(sim, x, action="trade")
    assert one(new, "purse", x).data["from"] == min(m["id"] for m in mates[:2])


def test_the_giver_keeps_a_meals_price():
    sim = village()
    x, y, good, mates = short(sim)
    price, meal = sim._good_price(good), sim._price()
    mates[0]["inv"]["coin"] = price + meal - 1
    new = run_to(sim, x, action="trade")
    assert not any(e.kind == "purse" for e in new) and one(new, "receipt", x, action="trade").data["why"] == "no coin"
    sim = village()
    x, y, good, mates = short(sim)
    mates[0]["inv"]["coin"] = price + meal
    new = run_to(sim, x, action="trade")
    assert one(new, "purse", x).data["coin"] == price and mates[0]["inv"]["coin"] <= meal + 1


def test_a_childs_coin_is_never_drawn():
    sim = village(seed=3, n=100)
    sim.run_until(TICKS_PER_DAY + 54)
    ag = sim.state["agents"]
    kids = [a for a in ag if a["role"] == "child"]
    assert kids
    x, y, good, mates = short(sim, house=())
    for k in kids:
        k["inv"]["coin"] = 50
    new = run_to(sim, x, action="trade")
    assert not any(e.kind == "purse" for e in new) and all(k["inv"]["coin"] == 50 for k in kids)


def test_where_the_maker_has_none_the_purse_stays_shut_and_the_run_goes_on_to_the_stall():
    sim = village()
    x, y, good, mates = short(sim)
    sim._sellable = lambda b, g: 0
    new = run_to(sim, x, action="trade")
    assert one(new, "receipt", x, action="trade").data["why"] == "none to sell"
    assert not any(e.kind == "purse" for e in new) and x["inv"]["coin"] == 0 and "stall_go" in x
    mates[0]["inv"]["coin"] = 0  # a household that can't pay fails for its coin, as in a world without the purse
    x.get("trade_try", {}).clear()
    n = len(sim.events)
    assert sim.events[sim._goods_trade(x, y, n - 1)].data["why"] == "no coin"


def test_a_held_body_neither_gives_nor_draws():
    sim = village()
    x, y, good, mates = short(sim)
    price, eid = sim._good_price(good), len(sim.events) - 1
    for body in (mates[0], x):
        sim._possessed = lambda a: a["id"] == body["id"]
        assert sim._purse(x, good, price, eid) is None and (x["inv"]["coin"], mates[0]["inv"]["coin"]) == (0, 9)
    del sim._possessed
    assert sim._purse(x, good, price, eid) is not None and x["inv"]["coin"] == price


def test_the_players_own_buy_draws_nothing():
    sim = village()
    x, y, good, mates = short(sim)
    n = len(sim.events)
    rid = sim._goods_trade(x, y, n - 1, action="buy_good", units=1)
    assert sim.events[rid].data["why"] == "no coin" and not any(e.kind == "purse" for e in sim.events[n:])


def test_the_purse_pays_at_the_stall_too():
    sim = village()
    x, y, good, mates = short(sim)
    sim.state["goods_stall"][good]["stock"] = max(1, sim.state["goods_stall"][good]["stock"])
    x["place"] = "market"
    n, price = len(sim.events), sim._good_price(good)
    rid = sim._stall_buy(x, n - 1, good)
    p, r = sim.events[rid - 1], sim.events[rid]
    assert p.kind == "purse" and p.data["coin"] == price and p.id in r.parents
    assert (r.data["ok"], r.data["action"], r.data["goods"]) == (True, "stall_buy", {good: 1})
    sim.state["goods_stall"][good]["stock"] = 0
    x["inv"]["coin"], m = 0, len(sim.events)
    assert sim.events[sim._stall_buy(x, m - 1, good)].data["why"] == "none to sell"
    assert not any(e.kind == "purse" for e in sim.events[m:])


def _purse(sim, x):
    new = run_to(sim, x, action="trade")
    return one(new, "purse", x)


@pytest.mark.parametrize("field, value", [("coin", 1), ("from", None), ("keep", 0), ("house", []), ("good", "bread")])
def test_the_log_check_names_a_purse_that_is_not_the_rules(field, value):
    sim = village(seed=3, n=100)
    x, y, good, mates = short(sim, house=(9, 12))
    p = _purse(sim, x)
    if sim._good_price(good) == 1 and field == "coin":
        value = 2
    p.data[field] = mates[0]["id"] if field == "from" else value
    assert any(f"event {p.id}: purse" in v for v in goods_log_violations(sim.events))


def test_the_log_check_names_a_purse_with_no_buy_after_it_and_one_in_a_world_without_it():
    sim = village()
    x, y, good, mates = short(sim)
    p = _purse(sim, x)
    sim.events[p.id + 1].data["ok"] = False
    assert any("with no buy" in v for v in goods_log_violations(sim.events))
    sim.events[p.id + 1].data["ok"] = True
    del sim.events[0].data["population"]["stakes"]["goods"]["purse"]
    assert any("in a world without it" in v for v in goods_log_violations(sim.events))


def test_a_purse_world_replays_from_its_saved_log_and_resumes(tmp_path):
    sim = village(seed=1, n=40)
    chk = Checker(sim)
    days = 8
    while sim.state["tick"] < days * TICKS_PER_DAY:
        chk.before()
        sim.step()
        assert not chk.after()
    assert sum(e.kind == "purse" for e in sim.events) >= 3
    sim.finish()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_a_world_without_the_key_is_the_same_world_as_before():
    a, b = village(purse=False), village(purse=False)
    b.state["stakes"]["goods"].pop("purse", None)
    for s in (a, b):
        s.run_until(3 * TICKS_PER_DAY)
    assert a.state_hash() == b.state_hash() and not any(e.kind == "purse" for e in a.events)
