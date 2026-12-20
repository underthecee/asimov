"""Engine 157 K1 (--civic; plan/aorangi-progression-and-refinement.md §3, 02-engine-157-blueprint.md §2.1, §2.3, §2.5).

The village chest opens with an endowment and pays the guards' bench wage; alms and the granary spend only what it holds
above a float; at night a village granary buys the stall's rot, up to a day of the village's meals, and feeds an unfed
child or elder and a buyer the empty stall turned away. Off by default and in no preset, so a world without the key is
the world it was (test_world.py's goldens). The keys' shared plumbing (flags, genesis, aim_trade) is tested here too.
"""
import argparse
import json

import pytest

from asiimov import persist, run as run_cli, world
from asiimov.events import read_jsonl
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import CIVIC, CIVIC_ENDOW, DEFAULT_STAKES, MARKET, STANDING, TICKS_PER_DAY, WORK_WAGE, Sim, keyed_check
from asiimov.sim_living import living_check, living_stake
from asiimov.world import CORE_V2, SANDBOX, WorldSpec, core_v2_stakes
from keyed_ledger import KeyLedger, keyed_world, resumed_matches, run_checked

FLAGS = ("civic", "standing", "market_commission", "living_aim_trade")
STAKES = ("civic", "standing", "market")
LAST = TICKS_PER_DAY - 1  # 23:50: the granary buys, then the stall spoils, then the chest burns what is over


def civic_world(out, **civic):
    """A core-v2 world whose civic stake differs from the plan's in `civic` (granary: its own dict, whole)."""
    run = persist.start(str(out), 31, 25, StubMind(), **{**core_v2_stakes(), "civic": {**CIVIC, **civic}})
    run.log.close()
    return run.sim


def checked(sim, move, *args):
    """`move(*args)`, one of the keys' rules called alone, under the keyed ledgers (keyed_ledger.py): its coin, food,
    chest and store must balance and its events keep their rules, as a whole tick's must. Returns what it returns."""
    led = KeyLedger(sim)
    led.before()
    out = move(*args)
    bad = led.after()
    assert not bad, bad
    return out


# ------------------------------------------------------------------ the keys: off unless a new world asks
def test_the_keys_are_off_unless_a_new_world_asks_for_them(tmp_path):
    for preset in (SANDBOX, CORE_V2):
        assert not set(FLAGS) & set(preset)
    assert not any(getattr(WorldSpec(), k) for k in FLAGS)
    opts = core_v2_stakes()
    assert (opts["civic"], opts["standing"], opts["market"]) == (None, None, None) and "aim_trade" not in opts["living"]
    sim = keyed_world(tmp_path / "plain")
    assert not set(STAKES) & set(sim.state["stakes"]) and "store" not in sim.state
    assert sim.state["chest"] == 0 and "aim_trade" not in sim._life()
    for flag, stake in zip(FLAGS[:3], STAKES):  # each asked for alone records its own stake, as genesis holds it
        s = keyed_world(tmp_path / flag, **{flag: True})
        assert set(STAKES) & set(s.state["stakes"]) == {stake}
        assert s.events[0].data["population"]["stakes"][stake] == s.state["stakes"][stake]
        assert ("store" in s.state) == (stake == "civic")


def test_the_flags_reach_genesis_through_the_launcher(tmp_path):
    ap = argparse.ArgumentParser()
    world.add_flags(ap)
    args = ap.parse_args(["--core-v2", "--civic", "--standing", "--market-commission", "--living-aim-trade"])
    spec = WorldSpec.from_args(args)
    assert not spec.problems() and (spec.civic, spec.standing, spec.market_commission, spec.living_aim_trade) == (True,) * 4
    opts = spec.start_kwargs()
    assert opts["civic"] == CIVIC and opts["standing"] == STANDING and opts["market"] == MARKET
    assert opts["living"]["aim_trade"] is True
    out = tmp_path / "w"
    run_cli.main(["--core-v2", "--civic", "--standing", "--market-commission", "--living-aim-trade", "--agents", "25",
                  "--seed", "31", "--days", "1", "--out", str(out)])
    g = read_jsonl(str(out / "events.jsonl"))[0].data["population"]["stakes"]
    assert g["civic"] == {**CIVIC, "endow": 400} and g["standing"] == STANDING and g["market"] == MARKET
    assert g["living"]["aim_trade"] == 1
    assert json.loads((out / "run.json").read_text())["civic"] == CIVIC  # run.json: the inputs, as asked


def test_aim_trade_is_a_living_row_that_rides_aim_on(tmp_path):
    sim = keyed_world(tmp_path, living_aim_trade=True)
    cfg = sim._life()
    assert cfg["aim_trade"] == 1 and cfg["aim_on"] == 1 and living_check(cfg) is None
    why = "living: aim_trade requires aim_on and a value of 1"
    assert living_check({**cfg, "aim_trade": 2}) == why
    assert living_check({**cfg, "aim_trade": True}) is not None  # (a bool is no count: the whole-number check's)
    pop = generate_population(31, 25)
    no_aim = living_stake(pop, 31, triggers="wants", aim_trade=True)
    assert "aim_trade" not in no_aim and living_check({**no_aim, "aim_trade": 1}) == why
    assert living_stake(pop, 31, triggers="wants", aim_on=True, aim_trade=True)["aim_trade"] == 1
    assert "aim_trade" not in living_stake(pop, 31, triggers="self", aim_on=True, aim_trade=True)


def test_the_chest_opens_with_its_endowment_resolved_into_genesis(tmp_path):
    floor, per = CIVIC_ENDOW
    pop = generate_population(31, 25)
    guards = sum(1 for p in pop["agents"] if p["role"] == "guard")
    assert (floor, per, guards) == (400, 36, 4)
    assert persist.civic_stake(pop, CIVIC)["endow"] == max(floor, per * guards) == 400  # the floor binds
    many = {"agents": [{"role": "guard"}] * 12 + [{"role": "farmer"}] * 3}
    assert persist.civic_stake(many, CIVIC)["endow"] == 432 and "endow" not in CIVIC  # a number, never the rule
    assert persist.civic_stake(many, {**CIVIC, "endow": 7})["endow"] == 7  # an endowment given is kept
    sim = keyed_world(tmp_path, civic=True)
    g = sim.events[0].data["population"]["stakes"]["civic"]
    assert g == {**CIVIC, "endow": 400} and sim._civic() == g
    assert sim.state["chest"] == 400 and sim.state["store"] == {"food": 0}
    assert sim._granary_target() == CIVIC["granary"]["days"] * sim._day_need() == sim._market_cap() // 2 == 66


BAD = [
    {"civic": dict(CIVIC)},  # no endowment: genesis holds the number
    {"civic": {**CIVIC, "endow": 400, "tax": 1}},
    {"civic": {**CIVIC, "endow": 400, "float": -1}},
    {"civic": {**CIVIC, "endow": 400, "float": "60"}},
    {"civic": {**CIVIC, "endow": 4.5}},
    {"civic": {**CIVIC, "endow": True}},
    {"civic": {**CIVIC, "endow": 400, "watch": 2}},
    {"civic": {**CIVIC, "endow": 400, "gift": -1}},
    {"civic": {**CIVIC, "endow": 400, "granary": {"days": 1, "kin": 1}}},
    {"civic": {**CIVIC, "endow": 400, "granary": {"days": 1, "kin": 2, "alms": 1}}},
    {"civic": {**CIVIC, "endow": 400, "granary": {"days": -1, "kin": 1, "alms": 1}}},
    {"civic": {**CIVIC, "endow": 400, "granary": [1, 1, 1]}},
    {"civic": 1},
    {"standing": {**STANDING, "kept_heard": -25}},
    {"standing": {"kept_heard": 25, "vouch_credit": 125}},
    {"standing": {**STANDING, "aid_need": 600.0}},
    {"standing": {**STANDING, "vouch_credit": 99}},  # a vouch raises credit and a plea's odds, never lowers them
    {"standing": {**STANDING, "vouch_credit": 0}},   # (E2A review: at 0 a vouched-for borrower's credit would be 0)
    {"standing": 25},
    {"market": {"commission": -2}},
    {"market": {"commission": 2, "wage": 0}},
    {"market": {}},
]


@pytest.mark.parametrize("stake", BAD, ids=[f"{next(iter(s))}{i}" for i, s in enumerate(BAD)])
def test_a_keyed_stake_that_cant_be_its_own_is_refused(stake):
    why = keyed_check(stake)
    assert why is not None and why.startswith(f"{next(iter(stake))}:")
    pop = generate_population(31, 25)
    pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)), **stake}
    with pytest.raises(ValueError, match=f"^{next(iter(stake))}:"):
        Sim(31, 25, StubMind(), genesis=pop)


def test_a_keyed_stake_as_genesis_holds_it_is_its_own():
    assert keyed_check({}) is None and keyed_check(DEFAULT_STAKES) is None
    assert keyed_check({"civic": {**CIVIC, "endow": 400}, "standing": dict(STANDING), "market": dict(MARKET)}) is None
    nothing = {"float": 0, "endow": 0, "watch": 0, "gift": 0, "granary": {"days": 0, "kin": 0, "alms": 0}}
    # standing's least: a heard kept word warms by nothing, any need is met, and a vouch leaves credit as it was (100%)
    least = {**dict.fromkeys(STANDING, 0), "vouch_credit": 100}
    assert keyed_check({"civic": nothing, "standing": least, "market": {"commission": 0}}) is None


# ------------------------------------------------------------------ the watch: a guard's wage out of the chest
def guard(sim):
    g = next(a for a in sim.state["agents"] if a["role"] == "guard")
    g["plan_event"] = 0  # the wage cites the plan its work is under; genesis stands in for one here
    return g


@pytest.mark.parametrize("chest, paid", [(100, 6), (6, 6), (4, 4), (0, 0)])
def test_the_chest_pays_a_guards_wage_as_far_as_it_holds(tmp_path, chest, paid):
    sim = keyed_world(tmp_path, civic=True)
    g = guard(sim)
    sim.state["chest"], coin, n = chest, g["inv"]["coin"], len(sim.events)
    checked(sim, sim._wage, g)
    p, *rest = sim.events[n:]
    assert (sim.state["chest"], g["inv"]["coin"]) == (chest - paid, coin + paid)
    assert (p.kind, p.origin, p.actor, p.data, p.parents) == ("produce", "rule", g["id"], {"coin": paid, "from": "chest"},
                                                               [0])
    short = [e for e in rest if e.kind == "receipt"]  # (a failed receipt is an occasion too: its mood moves follow)
    if paid == WORK_WAGE:
        assert not rest
    else:
        (r,) = short
        assert (r.actor, r.parents) == (g["id"], [p.id])
        assert r.data == {"action": "watch", "ok": False, "why": "chest short", "short": WORK_WAGE - paid}


def test_a_wage_the_chest_doesnt_pay_is_minted_as_before(tmp_path):
    civic = keyed_world(tmp_path / "c", civic=True)  # any trade but the guard's
    plain = keyed_world(tmp_path / "p")  # a guard without civic
    off = civic_world(tmp_path / "w", watch=0)  # a guard under civic with the watch off
    for sim, role in ((civic, "crafter"), (civic, "healer"), (plain, "guard"), (off, "guard")):
        a = next(x for x in sim.state["agents"] if x["role"] == role)
        a["plan_event"] = 0
        chest, coin, n = sim.state["chest"], a["inv"]["coin"], len(sim.events)
        checked(sim, sim._wage, a)
        (p,) = sim.events[n:]
        assert (p.kind, p.data, p.parents) == ("produce", {"coin": WORK_WAGE}, [0])
        assert (sim.state["chest"], a["inv"]["coin"]) == (chest, coin + WORK_WAGE)


# ------------------------------------------------------------------ alms keep the float
@pytest.mark.parametrize("civic", [True, False], ids=["civic", "tithe"])
def test_alms_give_only_what_the_chest_holds_above_its_floor(tmp_path, civic):
    sim = keyed_world(tmp_path, civic=civic)
    floor = CIVIC["float"] if civic else sim.state["stakes"]["tithe"]["reserve"]
    a = next(x for x in sim.state["agents"] if x["role"] == "farmer")
    price = sim._price()
    a["inv"]["coin"], sim.state["market_food"] = price - 2, 10
    sim.state["chest"] = floor + 1  # short by 2, and only 1 above the floor
    assert checked(sim, sim._alms, a, price, 0) is None
    assert sim.state["chest"] == floor + 1 and a["inv"]["coin"] == price - 2
    sim.state["chest"] = floor + 2
    e = sim.events[checked(sim, sim._alms, a, price, 0)]
    assert (e.kind, e.data, e.parents) == ("alms", {"coin": 2, "chest": floor}, [0])
    assert sim.state["chest"] == floor and a["inv"]["coin"] == price


# ------------------------------------------------------------------ the granary: the night's rot, bought
def night(sim, day=0):
    sim.state["tick"] = day * TICKS_PER_DAY + LAST


def stall(sim, rot, chest=400, store=0) -> int:
    """The stall `rot` meals over its cap, the chest and the granary as given. Returns the cap."""
    cap = sim._market_cap()
    sim.state["market_food"], sim.state["chest"], sim.state["store"]["food"] = cap + rot, chest, store
    return cap


def test_the_granary_buys_the_nights_rot_at_the_price_in_force(tmp_path):
    sim = keyed_world(tmp_path, civic=True)
    night(sim)
    cap = stall(sim, rot=5)
    price, cause, target = sim._price(), sim._price_cause(), sim._granary_target()
    buys, n = list(sim.state["stall"]["buys"]), len(sim.events)
    checked(sim, sim._granary_buy)
    (e,) = sim.events[n:]
    assert (e.kind, e.origin, e.actor, e.parents) == ("store_in", "rule", None, cause)
    assert e.data == {"food": 5, "coin": 5 * price, "price": price, "rot": 5, "room": target, "chest": 400 - 5 * price,
                      "store": 5}
    assert (sim.state["market_food"], sim.state["store"]["food"], sim.state["chest"]) == (cap, 5, 400 - 5 * price)
    assert sim.state["stall"]["buys"] == buys  # no villager's buy: no later price step or failed buy cites it
    checked(sim, sim._spoil)
    assert len(sim.events) == n + 1  # nothing left to rot


def test_the_granary_buys_no_more_than_the_rot_its_room_or_the_chest_above_its_float(tmp_path):
    sim = keyed_world(tmp_path, civic=True)
    night(sim)
    price, target, fl = sim._price(), sim._granary_target(), CIVIC["float"]
    cases = [(5, 0, 400, 5),  # the rot binds
             (10, target - 3, 400, 3),  # the room
             (10, 0, fl + 3 * price - 1, 2),  # the chest above its float: two meals' price and change
             (10, 0, fl, 0), (10, 0, fl - 1, 0), (10, 0, 0, 0),  # a chest at or under its float buys nothing
             (0, 0, 400, 0), (-3, 0, 400, 0),  # nothing over the cap
             (10, target, 400, 0)]  # a full granary
    for rot, store, chest, bought in cases:
        cap = stall(sim, rot, chest, store)
        n = len(sim.events)
        checked(sim, sim._granary_buy)
        assert [e.data["food"] for e in sim.events[n:]] == ([bought] if bought else []), (rot, store, chest)
        assert (sim.state["market_food"], sim.state["store"]["food"], sim.state["chest"]) == \
            (cap + rot - bought, store + bought, chest - bought * price)
        if bought:
            assert sim.state["chest"] >= fl and sim.state["store"]["food"] <= target


@pytest.mark.parametrize("day, buys", [(0, True), (3, True), (4, False), (5, False), (6, False), (7, True)])
def test_the_granary_buys_only_on_a_night_the_stall_would_rot(tmp_path, day, buys):
    """The year's yields are [4, 4, 4, 4, 5, 0, 0]: from the harvest night (day 4) through winter the stall keeps what it
    holds (_spoil), so there is no rot to buy; the year comes round on day 7."""
    sim = keyed_world(tmp_path, civic=True)
    night(sim, day)
    cap = stall(sim, rot=5)
    n = len(sim.events)
    checked(sim, sim._granary_buy)
    checked(sim, sim._spoil)
    assert [e.kind for e in sim.events[n:]] == (["store_in"] if buys else [])
    assert (sim.state["market_food"], sim.state["store"]["food"]) == ((cap, 5) if buys else (cap + 5, 0))


# ------------------------------------------------------------------ the granary feeds: kin
def unfed(sim, who="elder"):
    """A child or elder _eat leaves unfed: hungry and holding nothing, no one of its household holding more than a
    meal."""
    a = next(x for x in sim.state["agents"] if x["role"] == who)
    for m in sim.state["families"][a["family"]]["members"]:
        o = sim.state["agents"][m]
        o["inv"]["food"] = min(1, o["inv"]["food"])
    a["inv"]["food"], a["needs"]["hunger"] = 0, 700
    return a


@pytest.mark.parametrize("who", ["child", "elder"])
def test_the_granary_feeds_a_child_or_elder_its_household_cant(tmp_path, who):
    sim = keyed_world(tmp_path, civic=True)
    a = unfed(sim, who)
    sim.state["store"]["food"], n = 3, len(sim.events)
    checked(sim, sim._eat, a)
    s, e = sim.events[n:]
    assert (s.kind, s.origin, s.actor, s.data, s.parents) == ("store_out", "rule", a["id"],
                                                               {"food": 1, "why": "kin", "store": 2}, [])
    assert (e.kind, e.origin, e.actor, e.data, e.parents) == ("eat", "rule", a["id"], {"granary": 1}, [s.id])
    assert sim.state["store"]["food"] == 2 and a["needs"]["hunger"] == 250
    assert a["recent"][-1].endswith(" ate from the village granary")


def test_no_granary_meal_from_an_empty_granary_with_kin_off_or_for_one_its_household_feeds(tmp_path):
    for sim, store in ((keyed_world(tmp_path / "empty", civic=True), 0),
                       (civic_world(tmp_path / "off", granary={**CIVIC["granary"], "kin": 0}), 3),
                       (keyed_world(tmp_path / "plain"), None)):
        a = unfed(sim)
        if store is not None:
            sim.state["store"]["food"] = store
        n = len(sim.events)
        checked(sim, sim._eat, a)
        assert not sim.events[n:] and a["needs"]["hunger"] == 700
        assert sim.state.get("store", {}).get("food") == store
    sim = keyed_world(tmp_path / "fed", civic=True)
    a = unfed(sim)
    donor = next(m for m in sim.state["families"][a["family"]]["members"] if m != a["id"])
    sim.state["agents"][donor]["inv"]["food"], sim.state["store"]["food"], n = 2, 3, len(sim.events)
    checked(sim, sim._eat, a)
    (e,) = sim.events[n:]
    assert e.data == {"household": donor} and sim.state["store"]["food"] == 3


# ------------------------------------------------------------------ the granary feeds: a buyer the stall can't
def at_the_stall(sim, food=0, coin=30, stall_food=0):
    """A farmer awake at the market, hungry with `food`, and the stall holding `stall_food`."""
    a = next(x for x in sim.state["agents"] if x["role"] == "farmer")
    a.update(place="market", asleep=False, route=None, sleep_tick=sim.state["tick"] + 60)
    a["needs"]["hunger"], a["inv"]["food"], a["inv"]["coin"] = 700, food, coin
    sim.state["market_food"] = stall_food
    return a


def buy(sim, a, eid=0):
    """`a` buys at the stall, for act `eid` (genesis stands in for one). Returns its receipt and any store_out."""
    n = len(sim.events)
    checked(sim, sim._buy, a, eid)
    (r,) = [e for e in sim.events[n:] if e.kind == "receipt"]
    return r, [e for e in sim.events[n:] if e.kind == "store_out"]


def test_the_granary_hands_a_meal_to_a_buyer_the_empty_stall_turns_away(tmp_path):
    sim = keyed_world(tmp_path, civic=True)
    a = at_the_stall(sim)
    sim.state["store"]["food"] = 2
    r, (s,) = buy(sim, a)
    assert r.data == {"action": "buy_food", "ok": False, "why": "no stock"}
    assert (s.origin, s.actor, s.data, s.parents) == ("rule", a["id"], {"food": 1, "why": "alms", "store": 1}, [r.id])
    assert a["inv"]["food"] == 1 and sim.state["store"]["food"] == 1 and sim.state["alms"][str(a["id"])] == [0, 1]
    assert a["recent"][-1].endswith(" got 1 food from the village granary")


def test_food_alms_count_with_coin_alms_against_the_days_limit(tmp_path):
    sim = keyed_world(tmp_path, civic=True)
    per_day = sim.state["stakes"]["alms"]["per_day"]
    a = at_the_stall(sim)
    sim.state["store"]["food"] = 10
    sim.state["alms"][str(a["id"])] = [0, per_day - 1]  # coin alms took all but one of today's
    assert len(buy(sim, a)[1]) == 1 and sim.state["alms"][str(a["id"])] == [0, per_day]
    assert not buy(sim, a)[1] and sim.state["store"]["food"] == 9
    sim.state["tick"] += TICKS_PER_DAY  # a new day: its own count
    a["sleep_tick"] = sim.state["tick"] + 60
    assert len(buy(sim, a)[1]) == 1 and sim.state["alms"][str(a["id"])] == [1, 1]


def test_no_food_alms_from_an_empty_granary_with_alms_off_or_for_a_buy_that_wanted_none(tmp_path):
    cases = {"empty": (keyed_world(tmp_path / "e", civic=True), 0, {}),
             "off": (civic_world(tmp_path / "o", granary={**CIVIC["granary"], "alms": 0}), 3, {}),
             "plain": (keyed_world(tmp_path / "p"), None, {}),
             "fed": (keyed_world(tmp_path / "f", civic=True), 3, {"food": 20}),  # wants nothing it doesn't hold
             "no coin": (keyed_world(tmp_path / "n", civic=True), 3, {"coin": 0, "stall_food": 10})}
    for name, (sim, store, at) in cases.items():
        a = at_the_stall(sim, **at)
        if store is not None:
            sim.state["store"]["food"] = store
        if name == "no coin":
            sim.state["chest"] = CIVIC["float"]  # (and no coin alms to buy with: the chest is at its float)
        food = a["inv"]["food"]
        r, out = buy(sim, a)
        assert not out and a["inv"]["food"] == food and sim.state.get("store", {}).get("food") == store, name
        assert r.data["why"] == ("no coin" if name == "no coin" else "no stock"), name


def test_a_fed_buyers_explicit_buy_draws_no_granary_meal(tmp_path):
    """E2A review: the player's buy_food (_do_buy, `minimum` 1) by a body that needs no food wants its one and needs
    none, so the empty stall turns it away with no meal from the granary: the gate is the buy's need, not its want.
    A hungry body's same explicit buy is handed one."""
    sim = keyed_world(tmp_path / "fed", civic=True)
    a = at_the_stall(sim, food=20)
    sim.state["store"]["food"] = 3
    n = len(sim.events)
    checked(sim, sim._buy, a, 0, 0, 1)  # (a, act, owes, minimum): an explicit buy of at least 1
    (r,) = [e for e in sim.events[n:] if e.kind == "receipt"]
    assert r.data["why"] == "no stock" and not [e for e in sim.events[n:] if e.kind == "store_out"]
    assert a["inv"]["food"] == 20 and sim.state["store"]["food"] == 3 and str(a["id"]) not in sim.state["alms"]
    sim = keyed_world(tmp_path / "hungry", civic=True)
    a = at_the_stall(sim)
    sim.state["store"]["food"] = 3
    n = len(sim.events)
    checked(sim, sim._buy, a, 0, 0, 1)
    (s,) = [e for e in sim.events[n:] if e.kind == "store_out"]
    assert s.data == {"food": 1, "why": "alms", "store": 2} and a["inv"]["food"] == 1


def test_no_food_alms_on_a_trip_for_the_winter_stock(tmp_path):
    sim = keyed_world(tmp_path, civic=True)
    a = at_the_stall(sim)
    sim.state["store"]["food"] = 3
    sim.state["stall"]["orders"][str(a["id"])] = {"n": 6, "event": 0}  # the harvest day's order, this trip's
    r, out = buy(sim, a)
    assert r.data["why"] == "no stock" and not out and sim.state["store"]["food"] == 3
    assert str(a["id"]) not in sim.state["stall"]["orders"]  # its own trip used it up


# ------------------------------------------------------------------ the burn
@pytest.mark.parametrize("civic", [True, False], ids=["civic", "plain"])
def test_the_chests_burn_says_it_is_upkeep_under_civic(tmp_path, civic):
    sim = keyed_world(tmp_path, civic=civic)
    sim.state["chest"], n = 450, len(sim.events)
    checked(sim, sim._spend_chest)
    (e,) = sim.events[n:]
    assert (e.kind, e.data) == ("chest_spent", {"coin": 50, "chest": 400, **({"for": "upkeep"} if civic else {})})
    assert sim.state["chest"] == 400


# ------------------------------------------------------------------ a week, every tick under the ledgers
@pytest.mark.parametrize("keys", [{"civic": True}, {"civic": True, "standing": True, "market_commission": True}],
                         ids=["civic", "all-keys"])
def test_a_week_of_a_civic_village_keeps_every_ledger(tmp_path, keys):
    """The blueprint's 25-villager, seed-31, 7-day check: no drift in the coin, food, chest or store ledgers on any
    tick, no wage unpaid, and the night's order (buy the rot, then spoil the rest, then burn)."""
    sim = keyed_world(tmp_path, **keys)
    led, bad = run_checked(sim, 7 * TICKS_PER_DAY)
    assert not bad, bad[:5]
    assert led.unpaid == 0 and led.low >= 0
    assert led.counts["store_in"] and led.counts["kin"] and led.counts["watch"]
    by_tick = {}
    for e in sim.events:
        if e.kind in ("store_in", "spoil", "chest_spent"):
            by_tick.setdefault(e.tick, []).append(e)
    for evs in by_tick.values():
        kinds = [e.kind for e in evs]
        assert kinds == sorted(kinds, key=("store_in", "spoil", "chest_spent").index)
        if kinds[0] == "store_in":
            s = evs[0].data
            assert [e.data["market_food_lost"] for e in evs if e.kind == "spoil"] == \
                ([s["rot"] - s["food"]] if s["rot"] > s["food"] else [])
    assert sim.state["store"]["food"] > 0
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


@pytest.mark.parametrize("keys", [{"civic": True}, {"civic": True, "standing": True, "market_commission": True}],
                         ids=["civic", "all-keys"])
def test_a_civic_world_resumes_bit_for_bit(tmp_path, keys):
    """The crash lands after the first night's buy and before the next: the snapshot it resumes from holds the store."""
    sim = resumed_matches(tmp_path, 2 * TICKS_PER_DAY, TICKS_PER_DAY + 70, **keys)
    ins = [e.tick for e in sim.events if e.kind == "store_in"]
    assert ins[0] < TICKS_PER_DAY + 50 < ins[-1]
