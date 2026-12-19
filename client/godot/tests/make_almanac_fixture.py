"""Write what the almanac reads, from the engine itself, for test_almanac.gd.

    python client/godot/tests/make_almanac_fixture.py [client/godot/tests/fixtures/almanac.json]

Every number in the fixture is an answer the engine gave by running its own code, never this script's arithmetic:
- years: for every day of two years of the default year (and of four other shapes: a one-day winter, a long
  winter, a year with no winter, a year all winter), narrate.season()'s words, Economy._winter, and the food a unit
  of farm work makes that day (Economy._food_yield);
- tithe: for coin 0 to 120, for two adult trades, a child and an elder, what Economy._tithe takes at midnight,
  under the default tithe and two others;
- families: for seeds 1 to 3 (25 villagers each), every household, and for each of its members the order
  Economy._stock_for_winter writes for an unpossessed twin of that member on each day of two years (0 where it
  writes none: any day but harvest day, and every child and elder); seed 1's again under a three-day winter.
The default output is fixtures/almanac.json beside this script. Run from anywhere; it imports the repo's engine.
"""
import copy
import json
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
from asiimov import narrate  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.sim import DEFAULT_STAKES, ENGINE_VERSION, TICKS_PER_DAY, Sim  # noqa: E402

AGENTS = 25                       # the hosted world's size
SEEDS = (1, 2, 3)
COINS = range(0, 121)
TITHE_ROLES = ("farmer", "trader", "child", "elder")
TITHES = (DEFAULT_STAKES["tithe"], {"rate_pct": 20, "free": 0, "reserve": 400}, {"rate_pct": 7, "free": 25, "reserve": 400})
PRICES = DEFAULT_STAKES["year"]["prices"]
LONG_WINTER = [3, 3, 3, 5, 0, 0, 0]
YEARS = (DEFAULT_STAKES["year"]["yields"], [4, 5, 0], LONG_WINTER, [4, 4, 4], [0, 0])


def _year_days(yields: list) -> dict:
    """Two years of days of a year of these yields, as the engine reads each."""
    sim = Sim(1, 8, StubMind())
    sim.state["stakes"]["year"] = {"yields": list(yields), "prices": list(PRICES)}
    a = sim.state["agents"][0]
    days = []
    for day in range(2 * len(yields)):
        sim.state["tick"] = day * TICKS_PER_DAY + 60
        days.append({"day": day, "season": narrate.season(sim, day), "winter": sim._winter(day),
                     "yield": sim._food_yield(a)})
    assert narrate.season(SimpleNamespace(state={"stakes": {}}), 3) == ""  # a world with no year has none
    return {"year": {"yields": list(yields), "prices": list(PRICES)}, "days": days}


def _tithes(cfg: dict) -> dict:
    """What Economy._tithe takes from one villager of each role, for each coin it could carry at midnight."""
    sim = Sim(1, 8, StubMind())
    sim.state["stakes"]["tithe"] = dict(cfg)
    for b in sim.state["agents"]:
        b["inv"]["coin"] = 0  # nobody else carries any, so only villager 0 tithes
    a = sim.state["agents"][0]
    out = {}
    for role in TITHE_ROLES:
        a["role"] = role
        ks = []
        for coin in COINS:
            a["inv"]["coin"] = coin
            sim._tithe()
            ks.append(coin - a["inv"]["coin"])
        out[role] = ks
    return {"tithe": {"rate_pct": cfg["rate_pct"], "free": cfg["free"]}, "roles": out}


def _order(sim: Sim, aid: int, day: int) -> tuple[int, int]:
    """The order (and its winter days) _stock_for_winter writes for a twin of villager `aid` at noon on `day`: one
    awake two hours and more, with a meal's coin, not stocked yet today, its agenda free and no player in it."""
    twin = copy.deepcopy(sim)
    tick = day * TICKS_PER_DAY + 72
    twin.state["tick"] = tick
    a = twin.state["agents"][aid]
    a["asleep"] = False
    a["sleep_tick"] = tick + (1440 - a["rhythm"]["sleep_need_min"]) // 10 - 24  # up 24 ticks (4 hours) by noon
    a["inv"]["coin"] = max(a["inv"]["coin"], twin._price())
    a["override"] = None
    twin.state["stall"]["stocked"] = {}
    twin.state["stall"]["orders"] = {}
    before = len(twin.events)
    twin._stock_for_winter(a)
    got = [e for e in twin.events[before:] if e.kind == "stock" and e.actor == aid]
    assert len(got) <= 1, got
    return (got[0].data["order"], got[0].data["winter_days"]) if got else (0, 0)


def _families(seed: int, yields: list) -> list:
    sim = Sim(seed, AGENTS, StubMind())
    sim.state["stakes"]["year"] = {"yields": list(yields), "prices": list(PRICES)}
    ags, n = sim.state["agents"], len(yields)
    harvest = [d for d in range(2 * n) if yields[d % n] and not yields[(d + 1) % n]]
    out = []
    for fid, fam in enumerate(sim.state["families"]):
        members = [{"id": m, "name": ags[m]["name"], "role": ags[m]["role"]} for m in sorted(fam["members"])]
        orders = []
        for m in members:
            got = [_order(sim, m["id"], day) for day in range(2 * n)]
            orders.append({"id": m["id"], "order": [o for o, _ in got], "winter_days": [w for _, w in got]})
            if m["role"] not in ("child", "elder"):  # every worker lays in on each harvest day, and on no other
                assert [day for day in range(2 * n) if got[day][0] > 0] == harvest, (seed, fid, m, got)
        out.append({"seed": seed, "agents": AGENTS, "family": fid, "year": {"yields": list(yields), "prices": list(PRICES)},
                    "members": members, "orders": orders})
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "fixtures", "almanac.json")
    fixture = {"engine_version": ENGINE_VERSION, "ticks_per_day": TICKS_PER_DAY,
               "default_year": DEFAULT_STAKES["year"],
               "default_tithe": {k: DEFAULT_STAKES["tithe"][k] for k in ("rate_pct", "free")},
               "years": [_year_days(y) for y in YEARS],
               "tithe": [_tithes(cfg) for cfg in TITHES],
               "families": [f for seed in SEEDS for f in _families(seed, DEFAULT_STAKES["year"]["yields"])]
               + _families(1, LONG_WINTER)}
    with open(path, "w") as f:
        json.dump(fixture, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    workers = sum(1 for f in fixture["families"] for m in f["members"] if m["role"] not in ("child", "elder"))
    print(f"almanac fixture: {len(fixture['years'])} years, {len(TITHES)} tithes x {len(TITHE_ROLES)} roles x "
          f"{len(COINS)} coins, {len(fixture['families'])} households ({workers} workers) -> {path}")


if __name__ == "__main__":
    main()
