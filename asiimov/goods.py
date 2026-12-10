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


def stake(stall: bool = False) -> dict:
    """A new world's goods stake: DEFAULTS, with the goods stall's STALL_DEFAULTS when asked for."""
    cfg = {k: ({g: {f: list(v) if f == "users" else v for f, v in row.items()} for g, row in v.items()}
               if k == "items" else v) for k, v in DEFAULTS.items()}
    return {**cfg, "stall": dict(STALL_DEFAULTS)} if stall else cfg


def _is_int(v) -> bool:
    return type(v) is int


def check(cfg) -> str | None:
    """Why `cfg` can't be a world's goods stake, or None."""
    counts = (("start", 0), ("first", 0), ("ahead", 1), ("cure_days", 0), ("immune_days", 0))
    if not isinstance(cfg, dict) or set(cfg) - {"stall"} != {k for k, _ in counts} | {"items"}:
        return "goods: start, first, ahead, cure_days, immune_days and items"
    stall = cfg.get("stall")
    if "stall" in cfg and not (isinstance(stall, dict) and set(stall) == set(STALL_DEFAULTS)
                               and all(_is_int(v) and v >= 1 for v in stall.values())):
        return "goods: stall needs days and sick_per of 1 or more"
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
