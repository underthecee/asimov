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


def stake(stall: bool = False, purse: bool = False, choose: bool = False) -> dict:
    """A new world's goods stake: DEFAULTS, with the goods stall's STALL_DEFAULTS and the household purse (step 3b,
    `purse`: 1) when asked for."""
    cfg = {k: ({g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in v.items()}
               if k == "items" else v) for k, v in DEFAULTS.items()}
    return {**cfg, **({"stall": dict(STALL_DEFAULTS)} if stall else {}), **({"purse": 1} if purse else {}),
            **({"choose": 1} if choose else {})}


def ordered(cfg: dict) -> dict:
    """A checked stake with its items in the table's order, whatever order it came in."""
    return {**cfg, "items": {g: cfg["items"][g] for g in GOODS if g in cfg["items"]}}


def _is_int(v) -> bool:
    return type(v) is int


def check(cfg) -> str | None:
    """Why `cfg` can't be a world's goods stake, or None."""
    counts = (("start", 0), ("first", 0), ("ahead", 1), ("cure_days", 0), ("immune_days", 0))
    if not isinstance(cfg, dict) or set(cfg) - {"stall", "purse", "choose", "coin_pct"} != {k for k, _ in counts} | {"items"}:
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
