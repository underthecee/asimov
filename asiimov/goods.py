"""economy-1 (plan/economy-1-design.md): the kinds of counted goods, one table.

Food and coin are the counts every rule already knows. A good here is one more count in a villager's `inv`: made
at one trade's work, held, sold from the maker's own stock, and used up. A new good is a row here; the rules
(sim_economy.py: Economy._make_good, _use_inputs, _goods_due, _goods_trade; sim_sickness.py: the dose) read the
row and never name a good.

  maker   the trade whose finished work makes the good. A trade makes at most one good.
  work    finished units of the maker's work one unit takes.
  hold    the maker makes no more while it holds this many.
  use     what uses a unit up. "work": a working day of each trade in `users` uses one, and without one that day's
          work runs at the trade stake's slow_pct. "sick": a sick villager takes one from its household, once a
          sickness, and is well `cure_days` sooner; a household with someone sick and none in the house sends one
          of its working adults of a trade in `users` to buy it.
  users   the trades that buy it. A maker among them holds one of its own back from sale.
  price   coin a unit, posted: what a villager's run pays, and what a unit is worth.
  words   one unit, n units, and the good with no count ("Ari had no tools to sell", "I get my wood from Ari"), as
          notes and prompts say them.

The rule fields (all but words) are recorded in genesis under stakes["goods"]["items"], so a world keeps the economy
it was started with when a row here changes. Words are read from here.
"""

GOODS = {
    "wood": {"maker": "farmer", "work": 1, "hold": 6, "use": "work", "users": ("crafter", "guard"), "price": 1,
             "words": {"one": "1 wood", "many": "%d wood", "bare": "wood"}},
    "tools": {"maker": "crafter", "work": 1, "hold": 6, "use": "work", "users": ("farmer", "trader", "healer"),
              "price": 1, "words": {"one": "1 tool", "many": "%d tools", "bare": "tools"}},
    "remedy": {"maker": "healer", "work": 1, "hold": 3, "use": "sick",
               "users": ("farmer", "crafter", "trader", "healer", "guard"), "price": 3,
               "words": {"one": "1 remedy", "many": "%d remedies", "bare": "remedies"}},
}
USES = ("work", "sick")
RULE_FIELDS = ("maker", "work", "hold", "use", "users", "price")
assert len({row["maker"] for row in GOODS.values()}) == len(GOODS), "a trade makes at most one good"
assert all(row["use"] in USES for row in GOODS.values())

# The world's parameters for goods, as genesis records them under stakes["goods"] (a world without the key has
# none: an input is trade-1's day stamp, and nobody holds a good).
#   start      a maker's opening stock of its own good (its `hold` if that is less)
#   first      a user's opening units of each work good it uses
#   ahead      working days of a work good a run buys up to (today's counts once it is in use)
#   cure_days  days a taken remedy cuts from a sickness
#   immune_days  days after a recovery until the villager can fall sick again (0: never again, as without goods).
#              7 is the year: with a remedy to be had, a sickness that came once would leave healers with no trade
# Sized on the stub (results/raw/economy-1/step1/read.md: 6 seeds, 24 days, 100 villagers, against the world without
# goods): produce -0.4% to +4.4%, the food bar on every seed, the ledger balanced on every tick.
DEFAULTS = {"start": 2, "first": 1, "ahead": 2, "cure_days": 1, "immune_days": 7,
            "items": {g: {k: list(row[k]) if k == "users" else row[k] for k in RULE_FIELDS} for g, row in GOODS.items()}}


# economy-1 step 3a: the goods stall, an optional key of the goods stake (`stall`); a world without it has none, and
# every good keeps its posted price.
#   days      a work good's cap on the stall: this many days of its users' use (the food stall keeps 2 days of meals)
#   sick_per  a remedy's cap: one for every this many villagers
# A good's price follows its stall's stock on the food stall's ladder (Sim._good_price_now): the posted price while
# the stall holds a day's use or more (half its cap, for a remedy), and one coin more at each halving, three at most.
STALL_DEFAULTS = {"days": 2, "sick_per": 8}
STALL_STEPS = 3  # the most a good's price stands above its posted price


def stall_cap(cfg: dict, roles: list, good: str) -> tuple[int, int]:
    """(the most of `good` the stall holds, a day's use of it), from the goods stake and every villager's role: a
    work good's day is one unit for each of its users and its cap `days` of those; a remedy's cap is one for every
    `sick_per` villagers and its "day" half of that."""
    row, st = cfg["items"][good], cfg["stall"]
    if row["use"] == "work":
        n = max(1, sum(1 for r in roles if r in row["users"]))
        return st["days"] * n, n
    cap = max(2, len(roles) // st["sick_per"])
    return cap, cap // 2


def stall_price(row: dict, stock: int, day: int) -> int:
    """The price a stall holding `stock` of a good calls for: posted with a day's use or more, one coin more at each
    halving, STALL_STEPS at most."""
    return row["price"] + (0 if stock >= day else 1 if 2 * stock >= day else 2 if 4 * stock >= day else STALL_STEPS)


def stall_pays(row: dict, price: int, stock: int, day: int) -> int:
    """What a stall holding `stock` pays for one more unit, with `price` in force: one coin less than it will ask for
    the unit once it holds it (the ladder's price at stock + 1), never more than the price in force less one, never
    under one. So the stall never pays for a unit more than its ladder then asks for it: it may take coin out of the
    world, and puts none in beyond what a unit is worth to the next buyer (Steering 2026-12-10 02:35Z)."""
    return max(1, min(price, stall_price(row, stock + 1, day)) - 1)


# make-work-real step 2 (plan/economy-work-real-plan.md): work is a timed act on a thing in the world. An optional
# key of the goods stake (`work`); a world without it works as before, a unit of work at the workplace.
#   jobs     a new trade, by name (a row of JOBS): `of` the trade whose villagers take it, and `pct` the share of
#            them that do, by a keyed draw a villager (stream "jobs:<job>", index the villager's id: assign_jobs)
#   sources  a kind of thing work is done at, by name: `job` the trade that works it by rule, `place` where they
#            stand, `per` workers of that trade to one of them (rounded up, one at least), `room` bodies it takes at
#            once, `effort` the work a unit takes there (a unit at a bench takes EFFORT). A source with a stock:
#            `good` what a unit gives, `gives` how many, `stock` what it holds at most and at first, `regrow` what
#            comes back each dawn. One without (a field plot) gives what its trade's work gives.
# With the key the items change too (work_items): the new trade makes the good its source gives and sells it for its
# living (no wage: Work._paid), and buys the goods its JOBS row names.
# First settings, by hand on two 100-villager stub worlds (results/raw/economy-1/balance/step2/read.md): about 30
# wood a day is used; 4 to 7 woodcutters at 2 to 4 trees give back 24 to 48 a day and earn 3 to 5 coin an hour beside
# the other trades' 3 to 6. The balance search (plan step 4) sets them for good.
EFFORT = 3000
JOBS = {"woodcutter": {"place": "woods", "uses": ("tools", "remedy")}}  # where a new trade works, the goods it buys
WORK_DEFAULTS = {
    "jobs": {"woodcutter": {"of": "crafter", "pct": 20}},
    "sources": {"tree": {"job": "woodcutter", "place": "woods", "per": 2, "room": 2, "effort": 1500,
                         "good": "wood", "gives": 1, "stock": 20, "regrow": 12},
                "plot": {"job": "farmer", "place": "field", "per": 2, "room": 2, "effort": EFFORT}},
}
WORK_PRICE = {"wood": 3}  # a good a source gives is its maker's whole living: 2 a unit of bench work, at 3 coin
SOURCE_FIELDS = ("job", "place", "per", "room", "effort")
STOCK_FIELDS = ("good", "gives", "stock", "regrow")
SOURCE_WORDS = {"tree": {"name": "the tree", "work": "Cut wood from this tree", "doing": "cutting wood"},
                "plot": {"name": "the field plot", "work": "Work this plot", "doing": "working the plot"}}


def work_items(items: dict, work: dict) -> dict:
    """The goods' rows in a world where work is done at sources: a good a source gives is made by that source's
    trade, at WORK_PRICE; a new trade buys the goods its JOBS row names."""
    out = {g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in items.items()}
    for src in work["sources"].values():
        if src.get("good") in out:
            out[src["good"]].update(maker=src["job"], price=WORK_PRICE.get(src["good"], out[src["good"]]["price"]))
    for job in work["jobs"]:
        for g in JOBS[job]["uses"]:
            if g in out and job not in out[g]["users"] and out[g]["maker"] != job:
                out[g]["users"].append(job)
    return out


def stake(stall: bool = False, purse: bool = False, choose: bool = False, work: bool = False) -> dict:
    """A new world's goods stake: DEFAULTS, with the goods stall's STALL_DEFAULTS, the household purse (step 3b,
    `purse`: 1) and work at sources (WORK_DEFAULTS, with the items work_items makes of them) when asked for."""
    cfg = {k: ({g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in v.items()}
               if k == "items" else v) for k, v in DEFAULTS.items()}
    if work:
        w = {k: {n: dict(row) for n, row in v.items()} for k, v in WORK_DEFAULTS.items()}
        cfg = {**cfg, "items": work_items(cfg["items"], w), "work": w}
    return {**cfg, **({"stall": dict(STALL_DEFAULTS)} if stall else {}), **({"purse": 1} if purse else {}),
            **({"choose": 1} if choose else {})}


def assign_jobs(pop: dict, at) -> dict:
    """The population with each new trade's villagers named (stakes.goods.work.jobs): a villager of the trade a job
    is drawn `of` takes it when its keyed draw (`at(stream, index, lo, hi)`: stream "jobs:<job>", index its id) falls
    under `pct`. Nobody else's draw is read and no other stream moves, so a world without the key is unchanged, and
    a population that went through here once comes out the same (genesis records it as it comes out)."""
    work = pop.get("stakes", {}).get("goods", {}).get("work") if isinstance(pop.get("stakes"), dict) else None
    if not work:
        return pop
    agents = [dict(a) for a in pop["agents"]]
    for job, row in work["jobs"].items():
        for a in agents:
            if a["role"] == row["of"] and at(f"jobs:{job}", a["id"], 0, 99) < row["pct"]:
                a["role"] = job
    return {**pop, "agents": agents}


def ordered(cfg: dict) -> dict:
    """A checked stake with its items in the table's order, whatever order it came in."""
    return {**cfg, "items": {g: cfg["items"][g] for g in GOODS if g in cfg["items"]}}


def _is_int(v) -> bool:
    return type(v) is int


def check(cfg) -> str | None:
    """Why `cfg` can't be a world's goods stake, or None."""
    counts = (("start", 0), ("first", 0), ("ahead", 1), ("cure_days", 0), ("immune_days", 0))
    if not isinstance(cfg, dict) or set(cfg) - {"stall", "purse", "choose", "coin_pct", "work"} != {k for k, _ in counts} | {"items"}:
        return "goods: start, first, ahead, cure_days, immune_days and items"
    stall = cfg.get("stall")
    if "stall" in cfg and not (isinstance(stall, dict) and set(stall) == set(STALL_DEFAULTS)
                               and all(_is_int(v) and v >= 1 for v in stall.values())):
        return "goods: stall needs days and sick_per of 1 or more"
    if "coin_pct" in cfg and not (_is_int(cfg["coin_pct"]) and 1 <= cfg["coin_pct"] <= 100):
        return "goods: coin_pct is 1 to 100, the share of starting coin each villager keeps (choose-1)"
    if "choose" in cfg and cfg["choose"] != 1:
        return "goods: choose is 1 where minds choose their economic acts (choose-1)"
    if "purse" in cfg and not (_is_int(cfg["purse"]) and cfg["purse"] == 1):
        return "goods: purse is 1 where a household shares its coin for goods"
    if not all(_is_int(cfg[k]) and cfg[k] >= lo for k, lo in counts) or cfg["first"] > cfg["ahead"]:
        return "goods: counts, with first within ahead"
    items = cfg["items"]
    if not isinstance(items, dict) or not items or not set(items) <= set(GOODS):
        return f"goods: items are rows of the table {tuple(GOODS)}"
    for g, row in items.items():
        if not (isinstance(row, dict) and set(row) == set(RULE_FIELDS) and isinstance(row["maker"], str)
                and row["use"] in USES and isinstance(row["users"], list) and row["users"]
                and all(isinstance(u, str) for u in row["users"]) and len(set(row["users"])) == len(row["users"])
                and all(_is_int(row[k]) and row[k] >= 1 for k in ("price", "work", "hold"))):
            return f"goods: {g} needs a maker, a use of {USES}, its users, and a price, work and hold of 1 or more"
    if len({row["maker"] for row in items.values()}) != len(items):
        return "goods: a trade makes at most one good"
    return _work_check(cfg["work"], items) if "work" in cfg else None


def _work_check(work, items) -> str | None:
    """Why `work` can't be the goods stake's work key, or None."""
    if not (isinstance(work, dict) and set(work) == {"jobs", "sources"} and isinstance(work["jobs"], dict)
            and isinstance(work["sources"], dict) and work["sources"]):
        return "goods: work needs jobs and sources"
    for job, row in work["jobs"].items():
        if not (job in JOBS and isinstance(row, dict) and set(row) == {"of", "pct"} and isinstance(row["of"], str)
                and row["of"] not in work["jobs"] and _is_int(row["pct"]) and 1 <= row["pct"] <= 100):
            return f"goods: work's job {job} is a row of {tuple(JOBS)} with the trade it is drawn of and a pct of 1 to 100"
    for name, row in work["sources"].items():
        if not (name in SOURCE_WORDS and isinstance(row, dict) and set(row) in (set(SOURCE_FIELDS), set(SOURCE_FIELDS + STOCK_FIELDS))
                and isinstance(row["job"], str) and isinstance(row["place"], str)
                and all(_is_int(row[k]) and row[k] >= 1 for k in ("per", "room", "effort"))):
            return f"goods: work's source {name} needs a job, a place, and a per, room and effort of 1 or more"
        if "good" in row and not (row["good"] in items and items[row["good"]]["maker"] == row["job"]
                                  and all(_is_int(row[k]) and row[k] >= lo for k, lo in (("gives", 1), ("stock", 1), ("regrow", 0)))):
            return f"goods: work's source {name} gives a good its own job makes, with gives and stock of 1 or more and a regrow"
    if len({row["job"] for row in work["sources"].values()}) != len(work["sources"]):
        return "goods: a trade works one kind of source"
    return None


def count_words(good: str, n: int) -> str:
    """n units in words: "1 tool", "2 tools", "3 wood"."""
    w = GOODS[good]["words"]
    return w["one"] if n == 1 else w["many"] % n


def bare(good: str) -> str:
    """The good with no count: "Ari had no tools to sell", "I get my wood from Ari"."""
    return GOODS[good]["words"]["bare"]


def carried(inv: dict) -> list:
    """The goods of `inv` a villager holds any of, in words and the table's order: ["2 tools", "1 remedy"]."""
    return [count_words(g, inv[g]) for g in GOODS if inv.get(g, 0) > 0]
