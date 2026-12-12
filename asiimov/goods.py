"""economy-1 (plan/economy-1-design.md): the kinds of counted goods, one table.

Food and coin are the counts every rule already knows. A good here is one more count in a villager's `inv`: made
at one trade's work, held, sold from the maker's own stock, and used up. A new good is a row here; the rules
(sim_economy.py: Economy._make_good, _use_inputs, _goods_due, _goods_trade; sim_sickness.py: the dose) read the
row and never name a good.

  maker   the trade whose finished work makes the good. A trade makes at most one good, but where a good is split
          (step 3b, below): then the rules go by the good and not by its maker.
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
    "hoe": {"maker": "crafter", "work": 1, "hold": 6, "use": "work", "users": ("farmer",), "price": 5,
            "words": {"one": "1 hoe", "many": "%d hoes", "bare": "hoes"}},
    "axe": {"maker": "crafter", "work": 1, "hold": 2, "use": "work", "users": ("woodcutter",), "price": 5,
            "words": {"one": "1 axe", "many": "%d axes", "bare": "axes"}},
    "remedy": {"maker": "healer", "work": 1, "hold": 3, "use": "sick",
               "users": ("farmer", "crafter", "trader", "healer", "guard"), "price": 3,
               "words": {"one": "1 remedy", "many": "%d remedies", "bare": "remedies"}},
}
USES = ("work", "sick")
RULE_FIELDS = ("maker", "work", "hold", "use", "users", "price")
BASE = ("wood", "tools", "remedy")  # a new world's goods; the hoe and the axe come with the split key (step 3b)
assert len({GOODS[g]["maker"] for g in BASE}) == len(BASE), "a trade makes at most one good"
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
            "items": {g: {k: list(GOODS[g][k]) if k == "users" else GOODS[g][k] for k in RULE_FIELDS} for g in BASE}}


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
        if good in cfg.get("wear", {}):  # a good that wears: a day's use is its users' day of work over what one lasts
            n = max(1, -(-n * DAY_WORK // cfg["wear"][good]["lasts"]))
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
#            them that do, rounded up and one at least: those with the lowest keyed scores (assign_jobs)
#   sources  a kind of thing work is done at, by name: `job` the trade that works it by rule, `place` where they
#            stand, `per` workers of that trade to one of them (rounded up, one at least), `room` bodies it takes at
#            once, `effort` the work a unit takes there (a unit at a bench takes EFFORT). A source with a stock:
#            `good` what a unit gives, `gives` how many, `stock` what it holds at most and at first, `regrow` what
#            comes back each dawn. One without (a field plot) gives what its trade's work gives.
# With the key the items change too (work_items): the new trade makes the good its source gives and sells it for its
# living (no wage: Work._paid), and buys the goods its JOBS row names.
# First settings, from a small sweep (8 settings x 9 stub worlds; results/raw/economy-1/balance/step2/read.md): a
# fifth of the crafters cut wood (4 to 7 of a hundred villagers, 1 or 2 of twenty-five), a unit at a tree gives 2
# wood. At 100 villagers hunger stays within a point and a half of today's and under 5% of work is done without its input; at
# 25 one slow woodcutter can still leave a village short. The balance search (plan step 4) sets them for good.
EFFORT = 3000
# Where a new trade works and the goods it buys. The woodcutter needs no tools as a day's stamp: that would close a
# loop (no wood, so no tools, so slower wood) with no way out. With the wear key (below) it uses the tools that wear,
# and its own tool, the axe, comes with step 3b.
JOBS = {"woodcutter": {"place": "woods", "uses": ("remedy",)}}
WORK_DEFAULTS = {
    "jobs": {"woodcutter": {"of": "crafter", "pct": 20}},
    "sources": {"tree": {"job": "woodcutter", "place": "woods", "per": 2, "room": 2, "effort": 1500,
                         "good": "wood", "gives": 2, "stock": 20, "regrow": 12},
                "plot": {"job": "farmer", "place": "field", "per": 2, "room": 2, "effort": EFFORT}},
}
WORK_PRICE = {"wood": 3}  # a good a source gives is its maker's whole living: 2 a unit of bench work, at 3 coin
SOURCE_FIELDS = ("job", "place", "per", "room", "effort")
STOCK_FIELDS = ("good", "gives", "stock", "regrow")

# make-work-real step 3a: tools wear out and are made of wood. An optional key of the goods stake (`wear`), in a world
# with `work`; a world without it uses a unit of each input a working day, as before. A row for each good that wears:
#   lasts  the work one unit does before it breaks, in units of bench work (EFFORT; a unit at a tree is half of one).
#          Every finished unit of its holder's work wears it by that unit's effort, and at `lasts` it is gone (`spent`,
#          on "worn"). With none in hand the work runs at the trade stake's slow_pct: bare hands.
#   takes  the goods one unit takes from its maker's own stock when it is made (`spent`, on "made"). A maker short of
#          them makes nothing, and its bench work runs at slow_pct.
#   stock  the units' worth of those goods a maker's run buys up to, dear or not: about a day's making.
# A user buys the next one when it has none in hand. With the key the items change too (wear_items): the trades of
# WEAR_USERS use the good, at WEAR_PRICE.
# First settings, guesses for the balance search (plan step 4, after step 3b): a farmer finishes 2.4 to 3.4 units of
# bench work a day on the stub, so a tool that lasts 12 is about four working days. It takes 1 wood, so at 5 coin it
# leaves its maker 2 over wood at 3. A tool that lasts 6 was tried: it doubles the wood tools take, and the village
# was slower back from a cold start (results/raw/economy-1/balance/step3a/read.md).
WEAR_DEFAULTS = {"tools": {"lasts": 12, "takes": {"wood": 1}, "stock": 4}}
WEAR_USERS = {"tools": ("farmer", "woodcutter")}
WEAR_PRICE = {"tools": 5}
DAY_WORK = 5  # units of bench work a working day is taken to hold, for the size of a wearing good's stall only

# make-work-real step 3b: each trade's own tool. An optional key of the goods stake (`split`), in a world with `wear`:
# a row for each good that is split, naming the goods that take its place (genesis records it; the items and the wear
# rows then hold those goods and not the one they replace). Here the one `tools` good becomes the hoe a farmer works
# with and the axe a woodcutter cuts with, both made at the toolmaker's bench, each of wood. So a trade makes more
# than one good, and in a split world the rules go by the good: a villager's need is the good's own name (in a world
# without the key it is the maker's trade, as before), a buyer goes to a maker of that good and buys that good, and a
# maker's finished unit goes to the good of its own it holds fewest of (then the one its stall is shortest of).
# First settings, for the balance search: a hoe is 3a's tool (12 plot units); an axe lasts 8 units of bench work,
# which is 16 units at a tree: about four days of a woodcutter cutting all day, and two weeks and more on the stub's
# settled village, where a woodcutter cuts what sells (9 axes worn by 7 woodcutters in 24 days at 100 villagers); a
# maker holds 2 axes, since a village has few woodcutters and each axe held is a wood out of use.
SPLIT_DEFAULTS = {"tools": ["hoe", "axe"]}
SPLIT_WEAR = {"hoe": {"lasts": 12, "takes": {"wood": 1}, "stock": 4}, "axe": {"lasts": 8, "takes": {"wood": 1}, "stock": 4}}
# make-work-real step 5a (Steering 2026-12-10 22:29Z and 23:45Z, plan "Step 5a: side work"): labour follows what the
# village is short of. An optional key of the goods stake (`side`: 1), in a world with `work` and a goods stall: any
# working adult may work any source by work_at's rules (reach, stock, room, the effort at its own pace, the bare-hand
# pace without that work's tool), the source's own trade first, paid only by what the unit makes. Until minds choose
# it (a menu act, step 8) a rule takes it up for an idle maker (sim_work.Work._side_kind), and every source worker logs
# the source it takes up (`took_up`), so the log names where each body works.
# make-work-real step 5b (plan "Steps": close the coin loop): no coin from nowhere once genesis is done. An optional
# key of the goods stake (`till`), in a world with side work. The market keeps a till: what is paid for food and goods
# at the stalls goes into it, and a farmer's food and a maker's goods sold to the stalls are paid out of it, only while
# it holds the coin (a dry till buys nothing). No work mints a wage: a maker lives by what it sells; a guard's unit is
# paid by the village chest (or the till, where the chest is short) and a trader's by the till above its float; the chest keeps
# its tithe and at the day's end hands what it holds above its reserve to the till, so that coin goes round again.
#   start  coin a villager the till holds at genesis
#   float  coin a villager the till keeps back for the stalls' sellers: a trader is paid only out of what is above it
#   chest  coin a villager the chest keeps for its guards; above it, at the day's end, it goes to the till (the tithe
#          stake's reserve is not read)
TILL_DEFAULTS = {"start": 10, "float": 2, "chest": 2}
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


def wear_items(items: dict, wear: dict) -> dict:
    """The goods' rows in a world where tools wear: a good that wears is used by the trades of WEAR_USERS that the
    world has a maker or a job for, at WEAR_PRICE."""
    out = {g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in items.items()}
    for g in wear:
        out[g].update(users=[u for u in WEAR_USERS[g] if u != out[g]["maker"]], price=WEAR_PRICE.get(g, out[g]["price"]))
    return out


def split_items(cfg: dict, split: dict) -> dict:
    """The goods stake in a world where a good is split: its row and its wear row give way to the rows of the goods
    that take its place (GOODS and SPLIT_WEAR), used by the trades the world has, in the table's order."""
    trades = {row["maker"] for row in cfg["items"].values()} | {u for row in cfg["items"].values() for u in row["users"]}
    items = {g: row for g, row in cfg["items"].items() if g not in split}
    wear = {g: row for g, row in cfg["wear"].items() if g not in split}
    for parts in split.values():
        for g in parts:
            items[g] = {k: [u for u in GOODS[g][k] if u in trades] if k == "users" else GOODS[g][k] for k in RULE_FIELDS}
            wear[g] = {**SPLIT_WEAR[g], "takes": dict(SPLIT_WEAR[g]["takes"])}
    return ordered({**cfg, "items": items, "wear": {g: wear[g] for g in GOODS if g in wear},
                    "split": {g: list(parts) for g, parts in split.items()}})


def stake(stall: bool = False, purse: bool = False, choose: bool = False, work: bool = False,
          wear: bool = False, split: bool = False, side: bool = False, till: bool = False) -> dict:
    """A new world's goods stake: DEFAULTS, with the goods stall's STALL_DEFAULTS, the household purse (step 3b,
    `purse`: 1), work at sources (WORK_DEFAULTS, with the items work_items makes of them) and tools that wear
    (WEAR_DEFAULTS, with the items wear_items makes of them; it needs `work`) when asked for, and each trade's own
    tool (SPLIT_DEFAULTS, split_items; it needs `wear`), and side work (step 5a, `side`: 1; it needs `work` and the
    stall), and the till (step 5b, TILL_DEFAULTS; it needs `side`)."""
    cfg = {k: ({g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in v.items()}
               if k == "items" else v) for k, v in DEFAULTS.items()}
    if work:
        w = {k: {n: dict(row) for n, row in v.items()} for k, v in WORK_DEFAULTS.items()}
        cfg = {**cfg, "items": work_items(cfg["items"], w), "work": w}
    if wear:
        r = {g: {**row, "takes": dict(row["takes"])} for g, row in WEAR_DEFAULTS.items()}
        cfg = {**cfg, "items": wear_items(cfg["items"], r), "wear": r}
    if split:  # step 3b: the hoe and the axe in place of tools (it needs `wear`)
        cfg = split_items(cfg, SPLIT_DEFAULTS)
    return {**cfg, **({"stall": dict(STALL_DEFAULTS)} if stall else {}), **({"purse": 1} if purse else {}),
            **({"choose": 1} if choose else {}), **({"side": 1} if side else {}),
            **({"till": dict(TILL_DEFAULTS)} if till else {})}


def assign_jobs(pop: dict, at) -> dict:
    """The population with each new trade's villagers named (stakes.goods.work.jobs): of the villagers of the trade
    a job is drawn `of`, `pct` in a hundred take it, rounded up, one at least and never the last of them, and they
    are the ones with the lowest keyed scores (`at(stream, index, lo, hi)`: stream "jobs:<job>", index the
    villager's id; ties by id). A count and not a chance each, so no village is born with no woodcutter or with
    three times its share. No other stream moves, so a world without the key is unchanged, and a population that
    went through here once comes out the same (those who hold the job already are counted; genesis records it as
    it comes out)."""
    work = pop.get("stakes", {}).get("goods", {}).get("work") if isinstance(pop.get("stakes"), dict) else None
    if not work:
        return pop
    agents = [dict(a) for a in pop["agents"]]
    for job, row in sorted(work["jobs"].items()):
        have = sum(a["role"] == job for a in agents)
        rest = [a for a in agents if a["role"] == row["of"]]
        total = have + len(rest)
        want = min(total - 1, max(1, -(-total * row["pct"] // 100))) if total >= 2 else 0
        for a in sorted(rest, key=lambda a: (at(f"jobs:{job}", a["id"], 0, 999999), a["id"]))[:max(0, want - have)]:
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
    if not isinstance(cfg, dict) or set(cfg) - {"stall", "purse", "choose", "coin_pct", "work", "wear", "split", "side", "till"} != {k for k, _ in counts} | {"items"}:
        return "goods: start, first, ahead, cure_days, immune_days and items"
    stall = cfg.get("stall")
    if "stall" in cfg and not (isinstance(stall, dict) and set(stall) == set(STALL_DEFAULTS)
                               and all(_is_int(v) and v >= 1 for v in stall.values())):
        return "goods: stall needs days and sick_per of 1 or more"
    if "coin_pct" in cfg and not (_is_int(cfg["coin_pct"]) and 1 <= cfg["coin_pct"] <= 100):
        return "goods: coin_pct is 1 to 100, the share of starting coin each villager keeps (choose-1)"
    if "choose" in cfg and cfg["choose"] != 1:
        return "goods: choose is 1 where minds choose their economic acts (choose-1)"
    if "side" in cfg and not (_is_int(cfg["side"]) and cfg["side"] == 1 and "work" in cfg and "stall" in cfg):
        return "goods: side is 1, with work and the stall, where a villager may work another trade's source (step 5a)"
    till = cfg.get("till")
    if "till" in cfg and not (isinstance(till, dict) and set(till) == set(TILL_DEFAULTS) and "side" in cfg
                              and all(_is_int(v) and v >= 0 for v in till.values())):
        return "goods: till needs start, float and chest of 0 or more, with side work (step 5b)"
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
    why = _split_check(cfg, items) if "split" in cfg else None
    parts = {g for ps in cfg["split"].values() for g in ps} if "split" in cfg and why is None else set()
    if why is None and len({row["maker"] for g, row in items.items() if g not in parts}) != len(items) - len(parts):
        return "goods: a trade makes at most one good"
    why = why or (_work_check(cfg["work"], items) if "work" in cfg else None)
    return why or (_wear_check(cfg, items) if "wear" in cfg else None)


def _split_check(cfg, items) -> str | None:
    """Why `cfg["split"]` can't be the goods stake's split key, or None."""
    split = cfg["split"]
    if "wear" not in cfg:
        return "goods: split needs wear (each trade's tool is one that wears)"
    if not (isinstance(split, dict) and split and set(split) <= set(SPLIT_DEFAULTS) and not set(split) & set(items)
            and all(isinstance(ps, list) and ps == SPLIT_DEFAULTS[g] and set(ps) <= set(items) & set(cfg["wear"])
                    and len({(items[p]["maker"], items[p]["work"], items[p]["use"]) for p in ps}) == 1
                    for g, ps in split.items())):
        return (f"goods: split is rows of {SPLIT_DEFAULTS}: the goods in a split good's place are items that wear, of "
                f"one maker, and the split good is no item")
    return None


def _wear_check(cfg, items) -> str | None:
    """Why `cfg["wear"]` can't be the goods stake's wear key, or None."""
    wear = cfg["wear"]
    if "work" not in cfg:
        return "goods: wear needs work (tools are made of what the sources give)"
    if not (isinstance(wear, dict) and wear and set(wear) <= (set(WEAR_DEFAULTS) | set(SPLIT_WEAR)) & set(items)):
        return f"goods: wear is rows for the goods {tuple(WEAR_DEFAULTS) + tuple(SPLIT_WEAR)}"
    for g, row in wear.items():
        if not (isinstance(row, dict) and set(row) == {"lasts", "takes", "stock"} and items[g]["use"] == "work"
                and all(_is_int(row[k]) and row[k] >= 1 for k in ("lasts", "stock"))
                and isinstance(row["takes"], dict)
                and all(m in items and m != g and m not in wear and items[g]["maker"] in items[m]["users"]
                        and items[m]["use"] == "work" and _is_int(n) and n >= 1 for m, n in row["takes"].items())):
            return (f"goods: wear's {g} needs lasts and stock of 1 or more, and takes: other work goods its maker "
                    f"buys, 1 or more of each")
    return None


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
