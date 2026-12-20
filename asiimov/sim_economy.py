"""Food and coin: work and its yield, the stall and its price, the year, supply runs, eating, buying, alms.

A part of Sim (asiimov/sim.py). The stakes it reads are genesis's (population["stakes"]: economy, year, trade). The
methods were moved here whole from sim.py on 2026-12-03; the log and every prompt are byte for byte what they were.
"""
from . import agenda
from .goods import EFFORT, GOODS, bare, count_words, stall_cap, stall_pays, stall_price
from .sim_base import DEFAULT_STEP_TICKS, TICKS_PER_DAY, TRADE_FAILS, TRADE_INPUT, WORKPLACE, _clamp
from .contracts import DEED_WEIGHT
from .sim_choose import KIN_ACTS

OPENING_FOOD = 10
FOOD_PRICE = 3
FARMER_SELL_PRICE = 2
# Food per completed unit of farm work. At 1, 33 farmers made about 100 food a day against about
# 267 meals of need (t1h-4b), so the plain world was a famine from day 2. At 3 the same work
# makes about 300.
FARM_YIELD = 3
# Coin per unit of non-farm work: what a farmer gets for the same unit's food, so a day's work buys
# a day's meals. At 2 (engine 1-4) a 4B guard earned about 3 coin a day against about 8 for meals.
WORK_WAGE = FARM_YIELD * FARMER_SELL_PRICE
MARKET_KEEP_DAYS = 2  # market stock above this many days of village need spoils each night

GIFT_COIN = FOOD_PRICE      # give_coin hands over one meal's price: Sim._gift_coin, which reads the live price

DEAR_PULL = 60  # _dear_pull: a wealth weight of 60 answers a good one coin dear
# Engine 156 (P0-4c/d, plan 02 F12, F13; seams, patchable back to 155 in conftest's `no_engine_156`). SUPPLY_WAITS:
# nobody comes to the player's body to buy supplies while it rests, or outside its own waking hours (a free body is
# never `asleep`, so 155's asleep test never held it back: two asks at 04:50 lapsed into refusals); a run already on
# its way waits there as for one asleep (Economy._supply_rests). And no villager comes to buy a good the one it would
# buy from already owes it in an open promise (Economy._owed_good: Deanba, owed 2 wood, asked to buy wood).
SUPPLY_WAITS = True
# Engine 156 (F5; plan 05 §2.3: asked who cuts wood, the elder could name none in a village with one woodcutter, as its
# prompt named trades, never people): who makes each good, by name (MAKERS_SHOWN a trade at most, by the holder's
# affinity then id, then "and N more"; the holder itself as "you"), and (P0-6's fact, for the minds) what the chest
# takes at midnight, said in `_economy` after the goods' roles. Sim._situation gives "Here:" their length back, so the
# people listed keep their room. A seam: False for 155 (MAKERS_LINE).
MAKERS_LINE = True
MAKERS_SHOWN = 2
STALL_PARENTS = 8  # a price step or failed buy cites at most this many of the latest stall buys (or sells)
# Engine 157 (seams, each patchable back to 156 in conftest's `no_engine_157`). HELD_NO_AUTOSELL (P1-4, plan 02 F24:
# a held farmer's surplus was sold for it as it worked): the farmer's rule sells no food of a body a player holds
# (_farmer_sells); the player sells it with `sell_food` (Economy._do_sell_food), offered at the market once the body
# holds more than the rule would keep. SEASON_LINE (F8a, plan 05 §3.2: no prompt said the season): in a year world,
# _economy ends with one sentence of the season and the villager's share of the winter's meals (_season_said), and
# Sim._situation gives "Here:" its length back, as it does F5's. False for 156.
HELD_NO_AUTOSELL = True
SEASON_LINE = True
# Engine 158 (F-C, Wave F blueprint F1.1b; a behavior seam, patchable back to 157 in conftest's `no_engine_158`):
# HELD_NOT_DONOR: a child or elder with no food of its own eats from its household's stock (_eat), but never from a
# body a player holds, as no rule spends what a held body has in hand (_dose, _purse_of, the hearth's payer).
HELD_NOT_DONOR = True
HEARTH_FROM = 102  # Engine 158 (F-C): 17:00, from when a held body at home may light its hearth on a winter day
STIPEND_AT = 108   # and dusk (contracts' "dusk" slot), when the chest pays a healer's stipend
SHELF_GOODS = ("wood", "remedy")  # the village shelf's goods (sim.HEARTH's `shelf`), in the order the chest buys them:
# a fixed order, as the log keeps a stake's keys sorted (a replay reads them so) and a run keeps them as written


def market_cap(agents: list) -> int:
    """MARKET_KEEP_DAYS of the village's meals, from each agent's metabolism and sleep."""
    rise = sum((1440 - a["rhythm"]["sleep_need_min"]) // 10 * (a["body"]["metabolism"] // 100)
               + a["rhythm"]["sleep_need_min"] // 10 * (a["body"]["metabolism"] // 200)
               for a in agents)
    return MARKET_KEEP_DAYS * rise // 450


def food_price(prices: list, stock: int, need: int) -> int:
    return prices[0] if stock >= need else prices[1] if 2 * stock >= need else prices[2] if 4 * stock >= need else prices[3]


class Economy:
    # ------------------------------------------------------------------ what a villager reads of the market
    def _market_belief(self, a: dict) -> str:
        """What the agent last saw of the market today, if it was empty (T16c's Y1). The latest look wins,
        so a market seen empty and then stocked again says nothing. Deliberations only, as A/B'd."""
        seen, tick = a["market_seen"], self.state["tick"]
        if not seen or seen["food"] > 0 or seen["tick"] >= tick or seen["tick"] // TICKS_PER_DAY != tick // TICKS_PER_DAY:
            return ""
        m = (seen["tick"] % TICKS_PER_DAY) * 10
        return f" When you were at the market at {m // 60:02d}:{m % 60:02d}, it had no food."

    def _goods_item_label(self, good: str, row: dict) -> str:
        """One village good's price, maker role, and user roles label in `_goods_prices_line`."""
        price = self._good_price(good)
        maker = f"by {row['maker']}s"
        if row.get("use") == "work" and row.get("users"):
            users = "/".join(f"{u}s" for u in sorted(row["users"]))
            return f"{good} {price} coin ({maker}; used by {users})"
        if row.get("use") == "sick":
            return f"{good} {price} coin ({maker}; cures fever)"
        return f"{good} {price} coin ({maker})"

    def _goods_role_line(self, a: dict | None = None) -> str:
        """Trade-grounded summary of allowed village goods and this villager's own role."""
        g = self._goods()
        if not g:
            return ""
        items = g["items"]
        line = "; no other goods or ingredients exist."
        wear = self._wear()
        if a is not None:
            role = a["role"]
            made = [k for k in sorted(items) if items[k]["maker"] == role]
            takes = [k for k in sorted(items) if self._takes(a, k) > 0] if wear else []
            used = [k for k in sorted(items) if items[k]["use"] == "work" and role in items[k]["users"]
                    and items[k]["maker"] != role and k not in takes]
            made_str = f"{'/'.join(made)} from {'/'.join(takes)}" if takes else "/".join(made)
            wear_used = bool(wear and used and all(k in wear for k in used))
            if made and used:
                note = "wears out with work, lasts several days" if wear_used else "used automatically at work"
                line += (f" As a {role}, you make {made_str}, not other trades' goods;"
                         f" you keep {'/'.join(used)} in your pack ({note}).")
            elif made:
                line += f" As a {role}, you make {made_str}, not other trades' goods."
            elif used:
                note = ("wears out with work, never handed to makers" if wear_used
                        else "used automatically at work, never handed to makers")
                line += (f" As a {role}, you make no goods;"
                         f" you keep {'/'.join(used)} in your pack ({note}).")
            elif role not in ("child", "elder"):
                line += f" As a {role}, you make no goods."
        return line

    def _stall_quotes(self, prices: str, a: dict | None) -> str:
        """Traders compare every good. Makers need the payout on their own wares."""
        goods = self._goods()
        if "stall" not in goods:
            return prices
        sells = goods["items"] if a is None or a["role"] == "trader" else self._goods_made(a["role"])
        if not sells:
            return prices
        stall = self.state.get("goods_stall", {})
        pays = ", ".join(f"{k} {self._stall_pays(k) if k in stall else '?'}" for k in sorted(sells))
        return f"buy or sell directly at {prices}. Stall pays (coin each): {pays}"

    def _goods_prices_line(self, a: dict | None = None) -> str:
        """Village goods prices, makers, and role truth shown in `_economy` when `--goods` is enabled."""
        g = self._goods()
        if not g:
            return ""
        prices = ", ".join(self._goods_item_label(k, g["items"][k]) for k in sorted(g["items"]))
        return f" Village goods prices: {self._stall_quotes(prices, a)}{self._goods_role_line(a)}"

    def _economy(self, a: dict) -> str:
        """What any villager knows about making a living: what this role's work pays, and where food is
        sold. Not in SCHEMA (L11). At engine 5, 4B planned no work on 39% of non-farm plan-days, hungry
        and broke, because nothing in the prompt said work earns coin."""
        rate = max(1, self._work_rate(a))
        hours = max(1, (-(-3000 // rate) * 10 + 30) // 60)  # ticks per unit of work, in whole hours
        where = WORKPLACE.get(a["role"])
        if a["role"] == "farmer" and self._food_yield(a) == 0:  # only a capped famine arm gets here
            s = f"The {where} will give no more food today."
        elif a["role"] == "farmer":
            s = (f"Working at the {where} yields {self._food_yield(a)} food about every {hours} hours; what you"
                 f" don't keep you sell at {self._sell_price()} coin each.")
        elif where is None or a["role"] in ("child", "elder"):
            s = "You don't work for pay; when you have no food you eat from your family's."
        elif self._work() and not self._paid(a):  # make-work-real: a trade that lives by what its source gives
            s = self._work_words(a, rate)
        elif a["role"] == "trader" and (market := self.state.get("stakes", {}).get("market")):
            # Engine 157 (blueprint §2.9 #4): under the key `market` a trader is paid a commission on the meals sold
            # while it is on duty, and no wage (Economy._commission), so the wage sentence would be false
            s = (f"At the market you get {market['commission']} coin for each meal sold while you are at work there;"
                 " there is no wage.")
        else:
            s = f"Working at the {where} pays {WORK_WAGE} coin about every {hours} hours."
        # "open at all hours": at engine 6, 4B answered "wait" to 0.195 of deliberations, some citing a
        # closed market, which never exists (T1j).
        return s + f" Food costs {self._price()} coin and is sold only at the market, which is open at all hours." \
            + self._goods_prices_line(a) + self._makers_said(a) + self._season_said(a)

    def _season_said(self, a: dict) -> str:
        """Engine 157 (F8a, plan 05 §3.2): in a year world, one sentence of the season: the day of the year; the days to
        the harvest (the last day with a yield before the fields yield nothing) and the winter after it, or in winter
        the days of it left, today's too; and for a working adult its share of the household's meals for that winter,
        as the harvest day's rule lays them in (_stock_for_winter: 3 a day for itself and its share of the family's
        children and elders, _stock_share). A year with no winter, or all winter, says only the day. Empty with
        SEASON_LINE off or without the year."""
        y = self._year()
        if not SEASON_LINE or not y:
            return ""
        n, day = len(y["yields"]), self.state["tick"] // TICKS_PER_DAY
        head = f" Season: day {day % n + 1} of {n} in the year"
        winters = sum(1 for k in range(n) if self._winter(day + k))
        if winters in (0, n):
            return head + "."
        if self._winter(day):
            left = next(k for k in range(1, n + 1) if not self._winter(day + k))  # today and the winter days after it
            s = head + ("; winter: the fields yield nothing today" if left == 1 else
                        f"; winter: the fields yield nothing today and for {left - 1} more day{'s' if left > 2 else ''}")
            share = "; your share of the household's meals for the rest of the winter is {}."
        else:
            h = next(k for k in range(n) if self._winter(day + k + 1))  # days to the harvest day
            left = next(k for k in range(1, n + 1) if not self._winter(day + h + k)) - 1
            when = "today" if h == 0 else "tomorrow" if h == 1 else f"in {h} days"
            s = head + (f"; the harvest is {when}, then {left} day{'s' if left != 1 else ''} of winter"
                        " (fields yield nothing)")
            share = "; your share of the household's winter meals is {}."
        if a["role"] in ("child", "elder"):
            return s + "."
        return s + share.format(3 * left * self._stock_share(a))

    def _makers_said(self, a: dict) -> str:
        """Engine 156 (F5): the Makers line and the tithe sentence `_economy` ends with; empty with MAKERS_LINE off."""
        return self._makers_line(a) + self._tithe_line(a) if MAKERS_LINE else ""

    def _makers_line(self, a: dict) -> str:
        """Engine 156 (F5): " Makers: crafters (you, Oror Isrine and 1 more), woodcutters (Anbalu Mika)." Each trade
        that makes a village good, by its role's name as the goods line says it, with the villagers of that trade now:
        `a` first as "you", then by `a`'s affinity with them (highest first) and id, MAKERS_SHOWN at most."""
        g = self._goods()
        if not g:
            return ""
        rel, parts = a["relationships"], []
        for role in sorted({row["maker"] for row in g["items"].values()}):
            who = sorted((b for b in self.state["agents"] if b["role"] == role),
                         key=lambda b: (b["id"] != a["id"], -rel.get(str(b["id"]), {}).get("affinity", 0), b["id"]))
            if not who:
                continue
            names = ["you" if b["id"] == a["id"] else b["name"] for b in who[:MAKERS_SHOWN]]
            more = len(who) - len(names)
            listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + (", " if more else " and ") + names[-1]
            parts.append(f"{role}s ({listed}" + (f" and {more} more" if more else "") + ")")
        return f" Makers: {', '.join(parts)}." if parts else ""

    def _tithe_line(self, a: dict) -> str:
        """Engine 156 (F5, P0-6's fact): what the village chest takes of `a`'s coin at midnight (Economy._tithe), for
        one who pays it (not a child or an elder)."""
        t = self.state.get("stakes", {}).get("tithe")
        if not t or a["role"] in ("child", "elder"):
            return ""
        return f" At midnight the village chest takes {t['rate_pct']} in 100 of the coin you hold over {t['free']}."

    # ------------------------------------------------------------------ work and its yield
    def _harvest(self, a: dict) -> int:
        """Food actually made by one completed unit of farm work. A hook so an arm can cap the day's
        total; the prompt reads the per-unit _food_yield, which has no side effects."""
        return self._food_yield(a)

    def _food_yield(self, a: dict) -> int:
        """Food from one completed unit of farm work. A hook so experiment arms can change it. Under the year
        (B5) it is the day of the year's yield."""
        y = self._year()
        if y:
            return y["yields"][self.state["tick"] // TICKS_PER_DAY % len(y["yields"])]
        return FARM_YIELD

    def _habit(self, a: dict) -> str:
        """No-LLM habit layer for hours the plan doesn't cover, driven by needs and traits."""
        n, t, w = a["needs"], a["traits"], a["need_weights"]
        if n["fatigue"] > 750:
            return "rest"
        if n["loneliness"] > 600 - t["extraversion"] // 3:
            return "socialize"
        if self._dear_pull(a):
            return "work"
        if (a["role"] not in ("child", "elder") and w["wealth"] >= w["belonging"]
                and a["inv"]["coin"] < 10 + w["wealth"] // 5):
            return "work"
        if t["openness"] > 600 and w["novelty"] >= 100:
            return "explore"
        return "home"

    def _dear_pull(self, a: dict) -> bool:
        """economy-1 step 3a, the answer of supply to a price: a maker whose good stands above its posted price takes
        its free hours to work, the more of them the dearer it is, by how much each cares for wealth (DEAR_PULL over
        the coins above posted: 60 at one, 30 at two, 20 at three)."""
        goods = self._goods_made(a["role"]) if "goods_stall" in self.state else []
        if not goods:
            return False  # step 3b: of the goods a maker makes, the one standing highest above its price pulls
        over = max(self._good_price(good) - self._goods()["items"][good]["price"] for good in goods)
        return over > 0 and a["need_weights"]["wealth"] * over >= DEAR_PULL

    def _farmer_sells(self, a: dict):
        if HELD_NO_AUTOSELL and self._possessed(a):  # Engine 157 (P1-4): what a held body sells is the player's to
            return                                    # sell (_do_sell_food)
        keep = self._food_keep(a)
        surplus = a["inv"]["food"] - keep
        if surplus > 0:
            a["inv"]["food"] -= surplus
            a["inv"]["coin"] += surplus * self._sell_price()
            self.state["market_food"] += surplus
            sid = self._emit("sell", "rule", a["id"], {"food": surplus},
                             [p for p in [a["plan_event"]] + self._price_cause() if p is not None])
            self._stall_moved("sells", sid)

    def _food_keep(self, a: dict) -> int:
        """The food the farmer's rule keeps back from a sale (_farmer_sells): 3, and half a day more for each day the
        villager plans ahead. Engine 157 (P1-4): a held body holding more is offered the rest to sell (sell_food).
        Engine 158 (F-B, Wave F 01 F1.1c): and the food it owes under its open promises of goods (Contracts._food_owed,
        a work clause's follow-on among them; 0 where the contracts key `work` is off), so a hired farmer keeps what
        it owes its hirer."""
        return 3 + a["cognition"]["planning_horizon_days"] // 2 + self._food_owed(a)

    def _do_sell_food(self, a: dict, eid: int, action: str, target):
        """Engine 157 (P1-4, plan 02 F24; blueprint §2.9 #3: with the rule's sale off, a held farmer's surplus had no
        way out): the player's body sells food it holds at the market, as the farmer's rule sells a surplus
        (_farmer_sells): the act's `count` of it, never more than it holds. The stall takes it
        at what it pays a farmer (_sell_price), and the coin is new. The sale is a `sell` as the rule's, citing the
        act and the price in force (so every ledger reads it as any sale), then the act's receipt; the stall's
        price reads the sale (_stall_moved). With no `count` it sells the surplus over what the farmer's rule keeps
        (_food_keep: what the view offers, "Sell N surplus food?"), or 1 where it holds no more than that."""
        n = self.events[eid].data.get("count", max(1, a["inv"]["food"] - self._food_keep(a)))
        if a["place"] != "market":
            return self._receipt(a, eid, action, False, "not at market")
        if a["inv"]["food"] <= 0:
            return self._receipt(a, eid, action, False, "nothing to sell")
        if n > a["inv"]["food"]:
            return self._receipt(a, eid, action, False, "not that much", extra={"food": a["inv"]["food"]})
        coin = n * self._sell_price()
        a["inv"]["food"] -= n
        a["inv"]["coin"] += coin
        self.state["market_food"] += n
        sid = self._emit("sell", "rule", a["id"], {"food": n}, [eid] + self._price_cause())
        rid = self._receipt(a, eid, action, True, "sold food", extra={"food": n, "coin": coin})
        self._stall_moved("sells", sid)
        self._note(a["id"], f"sold {n} food at the market for {coin} coin")
        return rid

    def _market_cap(self) -> int:
        return market_cap(self.state["agents"])

    def _work_rate(self, a: dict, job: str | None = None) -> int:
        """Work progress per tick: the body's own speed, pulled toward its trade's mean under pay (B5). The pull is
        to the trade's mean, not the village's, so each trade (and so food and coin made) keeps its capacity.
        Rounded to nearest from the trade's exact sum, so the trade's mean is kept to within rounding, unbiased.
        `job`: the trade whose source the body works at. Where tools wear and the source is another trade's (a body
        a player holds), the tools are that work's and not the body's own trade's (_job_tools; Review of #216, F1)."""
        r = a["body"]["strength"] * a["body"]["stamina"] // 1000
        p = self.state.get("stakes", {}).get("pay")
        if p and a["role"] not in ("child", "elder"):
            total, n = self._trade_speed(a["role"])
            pull = p["pull_pct"]
            r = (pull * total + (100 - pull) * n * r + 50 * n) // (100 * n)
        if str(a["id"]) in self.state.get("sick", {}).get("ill", {}):  # sick-1: half pace
            r //= 2
        tr = self.state.get("stakes", {}).get("trade")
        tools = self._job_tools(a, job)
        if tools is not None:  # another trade's source: bare hands without that work's tools, whatever its own trade
            r = r * (tr["slow_pct"] if any(a["inv"][g] < 1 for g in tools) else 100 + tr["gain_pct"]) // 100
        elif tr and not self._supplied(a):
            r = r * tr["slow_pct"] // 100  # DEP-a trade-1: without inputs from its suppliers held (today's or yesterday's, supply-1)
        elif tr and self._trade_needs(a) and (not self._possessed(a) or self._goods()):
            r = r * (100 + tr["gain_pct"]) // 100  # supply-1: a held input is worth something (steering 21:32Z)
        return r

    def _trade_speed(self, role: str) -> tuple[int, int]:
        """A trade's summed body speed and head count: fixed by genesis (bodies and roles never change), so cached."""
        cache = self.__dict__.setdefault("_trade_speed_cache", {})
        if role not in cache:
            xs = [b["body"]["strength"] * b["body"]["stamina"] // 1000 for b in self.state["agents"] if b["role"] == role]
            cache[role] = (sum(xs), max(1, len(xs)))
        return cache[role]

    def _tithe(self):
        """Midnight: each adult gives the chest its share of the coin it carries above the free amount (B5)."""
        t = self.state.get("stakes", {}).get("tithe")
        if not t:
            return
        for a in self.state["agents"]:
            if a["role"] in ("child", "elder"):
                continue
            k = max(0, a["inv"]["coin"] - t["free"]) * t["rate_pct"] // 100
            if k:
                a["inv"]["coin"] -= k
                self.state["chest"] += k
                self._emit("tithe", "rule", a["id"], {"coin": k})
                self._note(a["id"], f"paid {k} coin to the village chest")  # no IMPORTANT_WORDS key: not a gift (L27)

    def _spend_chest(self):
        """The day's end: the chest spends what it holds above its reserve on the village; that coin is gone."""
        t = self.state.get("stakes", {}).get("tithe")
        if t and self.state["chest"] > t["reserve"]:
            spent = self.state["chest"] - t["reserve"]
            self.state["chest"] = t["reserve"]
            # Engine 157 K1: under civic the chest also pays the watch and buys the granary, so its burn says what it is
            self._emit("chest_spent", "rule", None, {"coin": spent, "chest": t["reserve"],
                                                     **({"for": "upkeep"} if self._civic() is not None else {})})

    # ------------------------------------------------------------------ trade-1 (DEP-a)
    def _trade_needs(self, a: dict) -> list[str]:
        """The trades whose input a's work needs. economy-1: in a world with goods, the makers of the work goods
        a's trade uses (the goods stake's items, in their recorded order); the trade stake's `needs` are not read."""
        g = self._goods()
        if g:  # step 3b: in a split world a need is the good itself (_need_of)
            return [self._need_of(good) for good, row in g["items"].items()
                    if row["use"] == "work" and a["role"] in row["users"] and row["maker"] != a["role"]]
        return list(self.state.get("stakes", {}).get("trade", {}).get("needs", {}).get(a["role"], []))

    def _supplied(self, a: dict) -> bool:
        """Whether a holds every input its trade needs: one bought today or yesterday lasts (supply-1). The player's
        body is exempt: the rule sends it nowhere. economy-1: with goods, a unit in use today or one in hand, and the
        player's body needs its inputs as anyone does (step 2: it buys them itself, buy_good)."""
        if self._goods():
            return not any(self._lacks(a, n) for n in self._trade_needs(a))
        if self._possessed(a):
            return True
        day = self.state["tick"] // TICKS_PER_DAY
        return all(a.get("supplied", {}).get(n, 0) >= day - 1 for n in self._trade_needs(a))  # genesis stocks day 0's

    # ------------------------------------------------------------------ economy-1: goods (asiimov/goods.py)
    def _goods(self) -> dict | None:
        """The goods stake (plan/economy-1-design.md), or None: a world where an input is trade-1's day stamp."""
        return self.state.get("stakes", {}).get("goods")

    def _good_of(self, need: str) -> str | None:
        """The good a need stands for: the good a trade's work makes in this world (the first, where it makes more
        than one), or None; in a split world (step 3b) a need is a good's own name, and stands for itself."""
        g = self._goods()
        if not g:
            return None
        return need if need in g["items"] else next((k for k, row in g["items"].items() if row["maker"] == need), None)

    def _goods_made(self, role: str) -> list[str]:
        """The goods a trade's work makes in this world, in the table's order: one at most, but in a split world."""
        g = self._goods()
        return [k for k, row in g["items"].items() if row["maker"] == role] if g else []

    def _need_of(self, good: str) -> str:
        """What a villager short of `good` is in need of, as the rules key it (errands, suppliers, beliefs): the
        good's maker's trade, or in a split world (step 3b: a trade makes more than one good) the good itself."""
        g = self._goods()
        return good if "split" in g else g["items"][good]["maker"]

    def _maker_of(self, need: str) -> str:
        """The trade a need is bought from: the need itself, or the maker of the good it names (step 3b)."""
        g = self._goods()
        return g["items"][need]["maker"] if g and need in g["items"] else need

    # ------------------------------------------------------------------ the goods stall (economy-1 step 3a)
    def _stall_cap(self, good: str) -> tuple[int, int]:
        """(the most of `good` the stall holds, a day's use of it): a work good's day is one unit for each of its
        users and its cap `days` of those; a remedy's cap is one for every `sick_per` villagers and its "day" half
        of that. Fixed by genesis (roles never change), so cached."""
        cache = self.__dict__.setdefault("_stall_cap_cache", {})
        if good not in cache:
            cache[good] = stall_cap(self._goods(), [a["role"] for a in self.state["agents"]], good)
        return cache[good]

    def _good_price(self, good: str) -> int:
        """What a unit of `good` costs this tick, from its maker or at the stall: the stall's price, set at the end of
        the last tick, or the posted price in a world with no goods stall."""
        st = self.state.get("goods_stall")
        return st[good]["price"] if st else self._goods()["items"][good]["price"]

    def _good_dear(self, good: str) -> bool:
        """Whether `good` stands above its posted price: a buyer then buys for today only, and stocks nothing ahead."""
        return self._good_price(good) > self._goods()["items"][good]["price"]

    def _good_price_now(self, good: str) -> int:
        """The price `good`'s stall stock calls for, on the food stall's ladder (_price_now)."""
        return stall_price(self._goods()["items"][good], self.state["goods_stall"][good]["stock"], self._stall_cap(good)[1])

    def _stall_pays(self, good: str) -> int:
        """What the stall pays now for one more unit of `good` (goods.stall_pays), whoever sells it."""
        return stall_pays(self._goods()["items"][good], self._good_price(good), self.state["goods_stall"][good]["stock"],
                          self._stall_cap(good)[1])

    def _goods_stall_moved(self, good: str, side: str, eid: int):
        xs = self.state["goods_stall"][good][side]
        xs.append(eid)
        del xs[:-STALL_PARENTS]

    def _good_price_cause(self, good: str) -> list[int]:
        """The price step in force for `good`, when it stands off its posted price: a sale at that price cites it."""
        st = self.state.get("goods_stall")
        if not st or not self._good_dear(good) or st[good]["step"] is None:
            return []
        return [st[good]["step"]]

    def _goods_reprice(self):
        """The tick's end: each good's price follows its stall's stock. A step cites the latest buys that drew the
        stock down (a rise) or the latest sales to the stall that filled it (a fall)."""
        for good, st in self.state["goods_stall"].items():
            new = self._good_price_now(good)
            if new != st["price"]:
                st["step"] = self._emit("good_price", "rule", None,  # its own kind: `price` is the food stall's
                                        {"good": good, "price": new, "was": st["price"], "stock": st["stock"]},
                                        list(st["buys" if new > st["price"] else "sells"]))
                st["price"] = new

    def _stall_buy(self, a: dict, eid: int, good: str, units: int | None = None, action: str = "stall_buy") -> int:
        """A buy at the goods stall: as many units as bring a to `ahead` days of a work good (today's alone while it
        is dear; one remedy; `units` by a player's hand, or a household's winter wood: _hearth_buy), as a can pay for
        and the stall holds. The coin leaves the world, as at the food stall. Nobody is met. Its `why` is the row's of
        `action` (Wave F Trap 1): the player's buy_at_stall "bought good", the rule's stall_buy "bought"."""
        g, stall = self._goods(), self.state["goods_stall"][good]
        row, price = g["items"][good], self._good_price(good)
        if a["place"] != "market":
            return self._receipt(a, eid, action, False, "not at market")
        gift = self._purse(a, good, price, eid) if units is None and stall["stock"] > 0 else None
        if stall["stock"] <= 0 or a["inv"]["coin"] < price:
            why = "none to sell" if stall["stock"] <= 0 else "no coin"
            return self._receipt(a, eid, action, False, why,
                                 parents=list(stall["buys"]) if why == "none to sell" else self._good_price_cause(good))
        need = self._need_of(good)
        want = units if units is not None else max(1, self._target(a, good) - self._ahead(a, need)) if row["use"] == "work" else 1
        n = min(want, a["inv"]["coin"] // price, stall["stock"])
        stall["stock"] -= n
        a["inv"]["coin"] -= n * price
        a["inv"][good] += n
        self._note_weighed(a["id"], f"bought {count_words(good, n)} at the market for {n * price} coin",
                           DEED_WEIGHT)  # Engine 156 (F1): a purchase weighs as a deed
        rid = self._receipt(a, eid, action, True, "bought good" if action == "buy_at_stall" else "bought",
                            extra={"goods": {good: n}, "coin": n * price},
                            parents=self._good_price_cause(good) + ([gift] if gift is not None else []))
        self._goods_stall_moved(good, "buys", rid)
        return rid

    def _purse_of(self, a: dict, price: int) -> tuple[dict, list] | None:
        """Who of a's household pays what a lacks of `price`, and the grown family members the rule read: the one
        carrying the most coin, ties by id, among those who keep a meal's price after it. None when a holds the
        price, the world has no purse, a body is held (a's own: it draws nothing; a member's: its coin is the
        player's) or no one can."""
        short = price - a["inv"]["coin"]
        if "purse" not in self._goods() or short <= 0 or self._possessed(a):
            return None
        agents = self.state["agents"]
        house = [agents[m] for m in self.state["families"][a["family"]]["members"] if m != a["id"]]
        house = [m for m in house if m["role"] != "child" and not self._possessed(m)]
        able = [m for m in house if m["inv"]["coin"] >= short + self._price()]
        return (max(able, key=lambda m: (m["inv"]["coin"], -m["id"])), house) if able else None

    def _purse(self, a: dict, good: str, price: int, eid: int) -> int | None:
        """economy-1 step 3b, the household's purse (the goods stake's `purse`; Steering 2026-12-10 05:31Z): a
        villager on its own supply run that stands before a unit for sale, at its maker or at the goods stall, and
        is short of the price, is handed the shortfall by its household (_purse_of). Never a child's coin, and a
        held body neither gives nor draws. No one is asked and nothing is owed, as when a child eats from the
        household's food (_eat). The `purse` event is the buyer's and carries what the rule read: what the buyer
        held (`had`), the meal's price kept back (`keep`) and each grown family member's coin (`house`), so the log
        alone shows that the giver and the sum are the rule's. The event, or None when no coin moved."""
        found = self._purse_of(a, price)
        if found is None:
            return None
        (m, house), short = found, price - a["inv"]["coin"]
        data = {"from": m["id"], "coin": short, "good": good, "had": a["inv"]["coin"], "keep": self._price(),
                "house": [[h["id"], h["inv"]["coin"]] for h in house]}
        m["inv"]["coin"] -= short
        a["inv"]["coin"] += short
        pid = self._emit("purse", "rule", a["id"], data, [eid] + self._good_price_cause(good))
        self._note(a["id"], f"{m['name']} paid {short} coin toward my {bare(good)}")
        self._note(m["id"], f"paid {short} coin toward {a['name']}'s {bare(good)}")
        return pid

    def _do_buy_at_stall(self, a: dict, eid: int, action: str, target):
        """economy-1 step 3a, the player's side: the body buys one unit of the good it names (`target`, a good's id)
        at the goods stall, at today's price: a villager's fallback buy by hand (_stall_buy), with no roll and no
        words. A world whose goods have no stall offers no such act."""
        if target not in self.state.get("goods_stall", {}):
            return self._receipt(a, eid, action, False, "not offered")
        return self._stall_buy(a, eid, target, units=1, action=action)

    def _do_sell_at_stall(self, a: dict, eid: int, action: str, target):
        """economy-1 step 3a, the player's side: one unit the body holds of the good it names goes to the goods
        stall while it is under its cap, of any good, since what is in a held body's hands is the player's. The stall
        pays what it pays a maker (_stall_pays): one coin less than it will ask for the unit once it holds it, never
        more than today's price less one, never under one. The coin is new. So a unit bought and sold back with no
        one else's buy between loses a coin, or breaks even at a price of one: on a thin stall (a small village's
        remedies: one unit is a day's use) the price in force is three steps up with the stall empty, and today's
        price less one would pay 5 for the unit just bought at 3."""
        stall = self.state.get("goods_stall", {}).get(target)
        if stall is None:
            return self._receipt(a, eid, action, False, "not offered")
        if a["place"] != "market":
            return self._receipt(a, eid, action, False, "not at market")
        if a["inv"][target] <= 0:
            return self._receipt(a, eid, action, False, "nothing to sell")
        if stall["stock"] >= self._stall_cap(target)[0]:
            return self._receipt(a, eid, action, False, "stall full", parents=list(stall["sells"]))
        coin = self._stall_pays(target)
        a["inv"][target] -= 1
        a["inv"]["coin"] += coin
        stall["stock"] += 1
        rid = self._receipt(a, eid, action, True, "sold good", extra={"goods": {target: 1}, "coin": coin},
                            parents=self._good_price_cause(target))
        self._goods_stall_moved(target, "sells", rid)
        return rid

    def _input_words(self, role: str, a: dict | None = None, b: dict | None = None) -> str:
        """What a trade sells another, in words: its good in a world with goods (step 3b: of a maker of more than
        one, the one buyer a is at maker b for), else trade-1's name for it."""
        good = self._sold_to(a, b) if a is not None and self._goods() else self._good_of(role)
        return bare(good) if good is not None else TRADE_INPUT[role]

    def _sick_needs(self, a: dict) -> list[str]:
        """The makers of the remedies (goods whose use is "sick") a's household lacks: someone in it is sick and has
        taken none this sickness, nobody in it holds one (what a body a player holds has in hand is the player's,
        not the household's: _dose never takes it), a's trade buys it, and no one else of the household is on the
        way to buy it."""
        sk = self.state.get("sick")
        if not sk:
            return []
        ag, fam = self.state["agents"], self.state["families"][a["family"]]["members"]
        if not any(str(m) in sk["ill"] and str(m) not in sk.get("dosed", {}) for m in fam):
            return []
        out = []
        for good, row in self._goods()["items"].items():
            going = any((ag[m]["override"] or {}).get("do") == "trade" and ag[m]["override"]["need"] == self._need_of(good)
                        or (ag[m]["override"] or {}).get("good") == good  # step 3a: or on its way to the stall for one
                        for m in fam)
            if (row["use"] == "sick" and a["role"] in row["users"] and row["maker"] != a["role"] and not going
                    and not any(ag[m]["inv"][good] > 0 for m in fam if not self._possessed(ag[m]))):
                out.append(self._need_of(good))
        return out

    def _ahead(self, a: dict, need: str) -> int:
        """The working days of `need`'s good a has from today on: the units it holds, and today's once in use.
        step 3a: of a good that wears, or one its own good is made of, the units it holds (none is a day's stamp)."""
        good = self._good_of(need)
        return a["inv"][good] + (1 if a.get("inuse", {}).get(good) == self.state["tick"] // TICKS_PER_DAY else 0)

    # ------------------------------------------------------------------ step 3a: tools that wear (goods.py, `wear`)
    def _wear(self) -> dict:
        """The goods stake's wear rows, by good; none in a world whose tools are a day's stamp."""
        return (self._goods() or {}).get("wear") or {}

    def _takes(self, a: dict, good: str) -> int:
        """The units of `good` one unit of a's own good takes when it is made (0: none)."""
        return max((self._wear()[g]["takes"].get(good, 0) for g in self._goods_made(a["role"]) if g in self._wear()),
                   default=0)  # step 3b: of the goods it makes, the one that takes most

    def _floor(self, a: dict, good: str) -> int:
        """The units of an input a's work needs in hand: one, or what one unit of its own good takes."""
        return self._takes(a, good) or 1

    def _target(self, a: dict, good: str) -> int:
        """The units of an input a run brings a up to: `ahead` days of a day's stamp (today's alone while it is
        dear); one of a good that wears; `stock` units' worth of what its own good is made of, dear or not (a day's
        making: a maker that bought for one unit a day made one unit a day)."""
        if self._takes(a, good):  # step 3b: a maker of more than one good keeps wood for the one that takes most
            wear = self._wear()
            return max(wear[g]["takes"].get(good, 0) * wear[g]["stock"] for g in self._goods_made(a["role"]) if g in wear)
        return 1 if self._good_dear(good) or good in self._wear() else self._goods()["ahead"]

    def _lacks(self, a: dict, need: str) -> bool:
        """Whether a's work goes without `need`'s good now: fewer in hand than its work needs."""
        return self._ahead(a, need) < self._floor(a, self._good_of(need))

    def _job_tools(self, a: dict, job: str | None) -> list[str] | None:
        """The wearing goods the work at a source of trade `job` is done with, where that is not a's own trade and
        tools wear; None where the body's own trade's inputs set the pace (its own source or bench, or a world whose
        tools are a day's stamp). The tool follows the work: a held trader cuts wood with a tool or bare-handed, as
        a woodcutter does (Review of #216, F1)."""
        if job is None or job == a["role"] or not self._wear():
            return None
        items = self._goods()["items"]
        return [g for g in sorted(self._wear()) if job in items[g]["users"]]

    def _wear_unit(self, a: dict, effort: int, src: dict | None = None):
        """A finished unit of a's work, of `effort`, wears each wearing good that work is done with and a has in
        hand: its own trade's at its bench, the tools of the trade whose source `src` it was done at (a `spent` on
        "worn" there names the source). One worn through is gone, and the next unit is done bare-handed until it
        has another."""
        role = a["role"] if src is None else self._work()["sources"][src["kind"]]["job"]
        for good, row in sorted(self._wear().items()):
            if role in self._goods()["items"][good]["users"] and a["inv"][good] > 0:
                worn = a.setdefault("wear", {}).get(good, 0) + effort
                if worn >= row["lasts"] * EFFORT:
                    worn = 0
                    a["inv"][good] -= 1
                    self._emit("spent", "rule", a["id"], {"goods": {good: 1}, "on": "worn",
                                                          **({} if src is None else {"source": src["id"]})}, [])
                    self._note_tool_spent(a, good)
                a["wear"][good] = worn

    def _note_tool_spent(self, a: dict, good: str):
        """Record a concise memory note when a durable tool wears out at work."""
        self._note(a["id"], f"my {GOODS[good]['words']['one'][2:]} wore out while working")

    def _sellable(self, b: dict, good: str) -> int:
        """The units of its own good a maker sells: what it holds, less one held back where its trade uses it too."""
        return max(0, b["inv"][good] - (1 if b["role"] in self._goods()["items"][good]["users"] else 0))

    def _use_inputs(self, a: dict):
        """At a day's first tick of work, one unit of each input a holds is used up for the day (`spent`). A sick
        villager's unit is kept (it works at half pace and makes no runs, as under supply-1). The player's body uses
        its inputs as anyone does (step 2)."""
        if not self._goods() or str(a["id"]) in self.state.get("sick", {}).get("ill", {}):
            return
        day = self.state["tick"] // TICKS_PER_DAY
        for need in self._trade_needs(a):
            good = self._good_of(need)
            if good in self._wear() or self._takes(a, good):  # step 3a: it wears with the work, or goes into what is made
                continue
            if a.get("inuse", {}).get(good) != day and a["inv"][good] > 0:
                a["inv"][good] -= 1
                a.setdefault("inuse", {})[good] = day
                self._emit("spent", "rule", a["id"], {"goods": {good: 1}, "on": "work"}, [])

    def _make_good(self, a: dict, src: dict | None = None):
        """A finished unit of a maker's work goes toward its good while it holds fewer than the good's `hold`, and
        every `work` units make one (`made`). It follows the work, not the yield, so a farmer cuts wood in winter
        too. make-work-real: in a world with the work key, a unit done at source `src` makes the source's good, as
        many as its kind `gives` and it still holds, out of its stock, whatever the body's trade; a trade whose good
        a source gives makes none anywhere else."""
        made = self._goods_made(a["role"])
        work = self._work()
        if src is not None:
            made = [work["sources"][src["kind"]]["good"]]
        elif work and any(row.get("good") in made for row in work["sources"].values()):
            return
        # a held body's hands sell nothing by rule: selling to the stall is the player's act. step 3a: a bench with
        # nothing to make a good of makes none of it. step 3b: of the goods a trade makes, the unit goes to the one
        # it can make that it holds fewest of; with every one at its `hold`, to the one the stall is shortest of
        pick = None
        for i, g in enumerate(made):
            r, st = self._goods()["items"][g], self.state.get("goods_stall", {}).get(g)
            at_hold = a["inv"][g] >= r["hold"]
            if at_hold and (st is None or st["stock"] >= self._stall_cap(g)[0] or self._possessed(a)):
                continue
            tk = self._wear().get(g, {}).get("takes", {}) if src is None else {}
            if any(a["inv"][m] < n for m, n in tk.items()):
                continue
            key = (1, st["stock"] * 1000 // self._stall_cap(g)[0], i) if at_hold else (0, a["inv"][g], i)
            if pick is None or key < pick[0]:
                pick = (key, g, r, st, at_hold, tk)
        if pick is None:
            return
        _, good, row, stall, full, takes = pick
        a["making"] = a.get("making", 0) + 1
        if a["making"] >= row["work"]:
            a["making"] = 0
            k = 1
            if src is not None:  # as many as the source gives and holds, and as its hands or the stall have room for
                room = self._stall_cap(good)[0] - stall["stock"] if full else row["hold"] - a["inv"][good]
                k = max(1, min(work["sources"][src["kind"]]["gives"], src["stock"], room))
            a["inv"][good] += k
            if src is not None:
                src["stock"] -= k
            took = []
            for m, n in sorted(takes.items()):  # step 3a: what it is made of leaves the maker's stock
                a["inv"][m] -= n
                took.append(self._emit("spent", "rule", a["id"], {"goods": {m: n}, "on": "made"}, []))
            mid = self._emit("made", "rule", a["id"], {"goods": {good: k}, **({} if src is None else {"source": src["id"]})},
                             ([a["plan_event"]] if a.get("plan_event") is not None else []) + took)
            for _ in range(k if full else 0):  # step 3a: with its own stock at `hold`, a unit goes to the stall, for
                self._stall_sell(a, good, [mid])  # the price less one

    def _stall_sell(self, a: dict, good: str, parents) -> int:
        """One of a's units of `good` goes to the stall (`sell_good`; a farmer's `sell` is of food), which pays one
        coin less than it will ask for the unit once it holds it, never more than today's price less one, never
        under one (_stall_pays; 92 paid today's price less one, which on a thin stall was more than it then asked:
        Steering 2026-12-10 02:35Z). The coin is new, as a farmer's is at the food stall."""
        stall, n = self.state["goods_stall"][good], 1
        coin = self._stall_pays(good)
        a["inv"][good] -= n
        a["inv"]["coin"] += coin
        stall["stock"] += n
        sid = self._emit("sell_good", "rule", a["id"], {"goods": {good: n}, "coin": coin},
                         list(parents) + self._good_price_cause(good))
        self._goods_stall_moved(good, "sells", sid)
        return sid

    def _goods_due(self, a: dict):
        """trade-1's errand in a world with goods: a working adult with no one-off step running goes to its maker
        for the first good it is short of, once that maker is up. Short of a work good means none for today at any
        time, or fewer than `ahead` days' worth once outside a work block; a sick villager makes no run for its work
        (supply-1). Short of a remedy is its household's (_sick_needs), at any time, sick or well. One finished try
        per good a day; no mind is asked."""
        tr, g = self.state["stakes"]["trade"], self._goods()
        if self._guard(a) != agenda.FREE or self._possessed(a) or a["role"] in ("child", "elder"):
            return
        wants = []
        if str(a["id"]) not in self.state.get("sick", {}).get("ill", {}):
            block = self._in_work_block(a)
            wants += [n for n in self._trade_needs(a)
                      if self._ahead(a, n) < (self._floor(a, self._good_of(n)) if block
                                              else self._target(a, self._good_of(n)))]
        wants += self._sick_needs(a)
        day = self.state["tick"] // TICKS_PER_DAY
        tried = a.setdefault("trade_try", {})
        for need in [n for n, go in a.get("stall_go", {}).items() if go[0] != day]:
            del a["stall_go"][need]  # a day gone by: the errand was for that day (Review of #201, scored 0)
        for need in wants:
            go = a.get("stall_go", {}).get(need)
            if go is not None and go[0] == day:  # step 3a: its maker had none to sell today, so it goes on to the
                del a["stall_go"][need]            # market, once, if the stall holds any
                if self.state["goods_stall"][self._good_of(need)]["stock"] > 0 and \
                        (grant := self._agenda_take(a, "stall_buy")) is not None:
                    self._agenda_put(a, grant, {"do": "shop", "target": None, "left": DEFAULT_STEP_TICKS, "event": go[1],
                                                "good": self._good_of(need)})
                    return
            if tried.get(need) == day:
                continue
            if self._choosing():  # choose-1: the villager's mind picks the act; the rule only where it says nothing
                how = self._choose_due(a, need)
                if how == "go":
                    return
                if how in ("wait", "skip"):
                    continue
            b = self._supplier(a, need)
            if b is None or b["asleep"] or self._supply_rests(b) or self._owed_good(b, a, self._good_of(need)):
                continue
            if (grant := self._agenda_take(a, "supply")) is None:
                return
            eid = self._emit("trade_due", "rule", a["id"], {"to": b["id"], "need": need},
                             [a["plan_event"]] if a.get("plan_event") is not None else [])
            self._agenda_put(a, grant, {"do": "trade", "target": b["id"], "left": tr["step_ticks"], "event": eid, "need": need})
            return

    def _do_buy_good(self, a: dict, eid: int, action: str, target):
        """economy-1 step 2: the player's body buys one unit of a maker's own good at its posted price from a maker
        in reach. It settles as a villager's supply run does (_goods_trade): no roll, no words, the receipt carries
        the unit and the coin, and a maker with none to sell (it holds back one of a good its own trade uses) says
        so. A world without goods offers no such act."""
        agents = self.state["agents"]
        if not self._goods():
            return self._receipt(a, eid, action, False, "not offered")
        if not (type(target) is int and 0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, action, False, "unknown target")
        b, to = agents[target], {"to": target}
        if not self._near(a, b):
            return self._receipt(a, eid, action, False, "target not here", extra=to)
        if b["asleep"]:
            return self._receipt(a, eid, action, False, "target asleep", extra=to)
        if self._good_of(b["role"]) is None:
            return self._receipt(a, eid, action, False, "makes nothing", extra=to)
        good = self.events[eid].data.get("good")  # step 3b: the good the act names, of a maker of more than one
        if good is not None and good not in self._goods_made(b["role"]):
            return self._receipt(a, eid, action, False, "not their good", extra=to)
        rid = self._goods_trade(a, b, eid, action=action, units=1, good=good)
        self._keep(a, b, eid)
        return rid

    def _sold_to(self, a: dict, b: dict) -> str | None:
        """The good of maker b's that a buys from it: b's one good; where b's trade makes more than one (step 3b),
        the need a's run is on (a rule's errand names it), else the first b makes that a's trade uses and b has a
        unit of to sell, else the first such it makes, else the first b has to sell, else b's first."""
        made = self._goods_made(b["role"])
        if len(made) <= 1:
            return made[0] if made else None
        need = (a.get("override") or {}).get("need")
        if need in made:
            return need
        items = self._goods()["items"]
        mine = [g for g in made if a["role"] in items[g]["users"]]
        return next((g for g in mine if self._sellable(b, g) > 0), None) or (mine[0] if mine else None) \
            or next((g for g in made if self._sellable(b, g) > 0), made[0])

    def _goods_trade(self, a: dict, b: dict, eid: int, parents=(), action: str = "trade",
                     units: int | None = None, good: str | None = None) -> int:
        """trade-1's buy in a world with goods: a buys b's good from what b holds, at the good's posted price a
        unit: as many as bring a to `ahead` days of a work good (one remedy), as a can pay for and b sells
        (_sellable). The receipt carries the units (`goods`) and the coin; they meet (close contact). With none to
        sell the run fails "none to sell", which a remembers; while b is sick the receipt cites b's sickness, so a
        sickness can be traced into a shortage. Step 2: the player's buy_good is the same sale by hand (`action`), of
        `units` (one), its yes worded "bought good"."""
        held = a.get("override") or {}
        if action == "trade" and (held.get("how") in KIN_ACTS or held.get("how") in ("haggle", "barter")
                                  and not self._possessed(b)):  # choose-1: the mind's own act; a maker the player
            # took meanwhile sells at the posted price as the rule's run does (haggle and barter fall back to a buy),
            # an ask of kin the player took meanwhile ends unanswered (_choose_settle)
            return self._choose_settle(a, b, eid, parents, held["how"], held["need"], held.get("says"))
        if action == "trade" and held.get("says"):
            self._note(b["id"], f'{a["name"]} came to me and said: "{held["says"]}"')
            self._emit("said_choose", "rule", a["id"], {"to": b["id"], "says": held["says"], "act": held["how"]}, [eid])
        g = self._goods()
        good = good or self._sold_to(a, b)  # the one a player's buy names, else the one this buyer is here for
        need = self._need_of(good)  # b's trade, or in a split world the good itself (step 3b)
        row = g["items"][good]
        price = self._good_price(good)  # step 3a: the stall's price is the village's, a maker's own sale too
        # step 3b: a household that can pay draws its purse only before a unit for sale; where the maker has none,
        # the run fails for that ("none to sell") and goes on to the stall, where the purse pays
        mine = action == "trade"
        gift = self._purse(a, good, price, eid) if mine and self._sellable(b, good) >= 1 else None
        if a["inv"]["coin"] < price and not (mine and self._purse_of(a, price) is not None):
            return self._receipt(a, eid, action, False, "no coin", extra={"to": b["id"]},
                                 parents=list(parents) + self._good_price_cause(good))
        ahead = self._target(a, good)  # a dear good is bought for today only
        if action == "trade" and held.get("how") == "stock_up":  # choose-1: two days more than the rule buys
            ahead += 2
        want = units if units is not None else max(1, ahead - self._ahead(a, need)) if row["use"] == "work" else 1
        n = min(want, a["inv"]["coin"] // price, self._sellable(b, good))
        if n <= 0:
            sk = self.state.get("sick", {})
            src = sk.get("src", {}).get(str(b["id"])) if str(b["id"]) in sk.get("ill", {}) else None
            self._note(a["id"], f"{b['name']} had no {bare(good)} to sell")
            rid = self._receipt(a, eid, action, False, "none to sell", extra={"to": b["id"]},
                                parents=list(parents) + ([src] if src is not None else []))
            if action == "trade" and "goods_stall" in self.state:  # a villager's run goes on to the market (_goods_due)
                a.setdefault("stall_go", {})[need] = [self.state["tick"] // TICKS_PER_DAY, rid]
            return rid
        coin = n * price
        a["inv"]["coin"] -= coin
        b["inv"]["coin"] += coin
        a["inv"][good] += n
        b["inv"][good] -= n
        a.setdefault("supply_failed", {})[need] = 0
        rid = self._receipt(a, eid, action, True, "supplied" if action == "trade" else "bought good",
                            extra={"to": b["id"], "coin": coin, "goods": {good: n}},
                            parents=list(parents) + self._good_price_cause(good) + ([gift] if gift is not None else []))
        for x, y in ((a, b), (b, a)):
            r = self._met(x, y["id"])
            r["affinity"] = min(1000, r["affinity"] + 20)
        self._note_weighed(a["id"], f"got {count_words(good, n)} from {b['name']} for {coin} coin",
                           DEED_WEIGHT)  # Engine 156 (F1): a sale weighs as a deed, for both
        self._note_weighed(b["id"], f"sold {count_words(good, n)} to {a['name']} for {coin} coin", DEED_WEIGHT)
        a["beliefs"][f"supplier:{need}"] = f"I get my {bare(good)} from {b['name']}"
        a["belief_causes"][f"supplier:{need}"] = rid
        self._close_contact(a, b, rid)
        return rid

    def _in_work_block(self, a: dict) -> bool:
        """Whether what authors a's hour is work: the running intent step, else the plan block, else the habit."""
        _, step, _ = self._running(a)
        if step is not None:
            return step["do"] == "work"
        hour = self._hour()
        block = next((b for b in reversed(a["plan"]) if b["start_h"] <= hour < b["end_h"]), None)
        return (block["activity"] if block else a["habit"]) == "work"

    def _supplier(self, a: dict, need: str) -> dict | None:
        """Whom a gets a trade's input from: the one it last got it from, unless that failed; else, among that trade's
        working adults outside a's family, the one with the fewest customers (a lasting tie), then a keyed draw."""
        ag, sup = self.state["agents"], a.setdefault("suppliers", {})
        s = sup.get(need)
        if s is not None and not a.get("supply_failed", {}).get(need):
            return ag[s]
        load, role = self.state["trade_load"], self._maker_of(need)  # step 3b: a need may be a good's own name
        cands = [o["id"] for o in ag if o["role"] == role and o["family"] != a["family"] and o["id"] != s]
        if not cands and self._work():  # make-work-real: a trade of one or two (a small village's woodcutters) is
            # still gone to. Without this a buyer whose only maker once had none never tried again, and never
            # reached the stall either (a run that fails "none to sell" is what sends it there): the same maker
            # again, or one of its own family where there is no other.
            if s is not None:
                return ag[s]
            cands = [o["id"] for o in ag if o["role"] == role and o["id"] != a["id"]]
        if not cands:
            return None
        good = self._good_of(need)  # economy-1: makers with a unit to sell come first (at 8B some barely work)
        pick = min(cands, key=lambda o: (0 if good is None or self._sellable(ag[o], good) > 0 else 1,
                                         load.get(str(o), 0), self.rng.raw(f"supplier:{a['id']}:{need}", o), o))
        if s is not None and load.get(str(s), 0) > 0:
            load[str(s)] -= 1
        load[str(pick)] = load.get(str(pick), 0) + 1
        sup[need], a.setdefault("supply_failed", {})[need] = pick, 0
        return ag[pick]

    def _trade_due(self, a: dict):
        """trade-1's rule: a working adult whose trade needs others' inputs, with no one-off step running, goes to
        the supplier of the first input it hasn't bought today once that supplier is up, to buy it (price coin); a
        running intent pauses and resumes after. One finished try per input a day. No mind is asked. supply-1 (G1-r,
        research/g1r/diagnosis.md): the run waits until the villager is outside a work block, unless its input has
        lapsed, and a sick villager makes none."""
        tr = self.state.get("stakes", {}).get("trade")
        if tr and self._goods():
            return self._goods_due(a)
        if (not tr or (grant := self._agenda_take(a, "supply")) is None or self._possessed(a)
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {})
                or (self._supplied(a) and self._in_work_block(a))):
            return
        day = self.state["tick"] // TICKS_PER_DAY
        tried = a.setdefault("trade_try", {})
        for need in self._trade_needs(a):
            if a.get("supplied", {}).get(need) == day or tried.get(need) == day:
                continue
            b = self._supplier(a, need)
            if b is None or b["asleep"] or self._supply_rests(b):
                continue
            eid = self._emit("trade_due", "rule", a["id"], {"to": b["id"], "need": need},
                             [a["plan_event"]] if a.get("plan_event") is not None else [])
            # a running intent is paused, not dropped: the override takes precedence (_running) and the intent
            # resumes when the run ends (steering on #66, for minds' coherence)
            self._agenda_put(a, grant, {"do": "trade", "target": b["id"], "left": tr["step_ticks"], "event": eid, "need": need})
            return

    def _supply_rests(self, b: dict) -> bool:
        """Engine 156 (P0-4c, SUPPLY_WAITS): whether supplier `b` is the player's body at rest, or outside its own waking
        hours (Player._own_hours): nobody comes to it for supplies then, and a run that reaches it waits."""
        return SUPPLY_WAITS and self._possessed(b) and (b["activity"] == "rest" or not self._own_hours(b))

    def _owed_good(self, b: dict, a: dict, good: str | None) -> bool:
        """Engine 156 (P0-4d, SUPPLY_WAITS): whether `b` owes `a` some of `good` in an open promise, so `a` doesn't
        come to buy it from `b` as well."""
        return SUPPLY_WAITS and good is not None and any(
            (r["clauses"][i].get("what") or {}).get(good, 0) > 0 for r, i in self._owed(b["id"], a["id"]))

    def _trade_ended(self, a: dict, need: str, ok: bool, why: str):
        """A supply run ended: the day's try is used up, and only the supplier's own failure (no time to reach it,
        no coin for it, the player's no) re-chooses it. A run another step replaced before it ended is tried
        again later the same day (review on #66)."""
        a.setdefault("trade_try", {})[need] = self.state["tick"] // TICKS_PER_DAY
        if not ok and why in TRADE_FAILS:
            a.setdefault("supply_failed", {})[need] = 1  # ints: no bools in state

    def _trade(self, a: dict, b: dict, eid: int, parents=()) -> int:
        """trade-1: a buys an input from b, its supplier, for price coin; it lasts through tomorrow (supply-1); they
        meet (close contact). economy-1: in a world with goods, _goods_trade."""
        if self._goods():
            return self._goods_trade(a, b, eid, parents)
        price, need = self.state["stakes"]["trade"]["price"], b["role"]
        if a["inv"]["coin"] < price:
            return self._receipt(a, eid, "trade", False, "no coin", extra={"to": b["id"]}, parents=parents)
        a["inv"]["coin"] -= price
        b["inv"]["coin"] += price
        a.setdefault("supplied", {})[need] = self.state["tick"] // TICKS_PER_DAY
        a["supply_failed"][need] = 0
        rid = self._receipt(a, eid, "trade", True, "supplied", extra={"to": b["id"], "coin": price}, parents=parents)
        for x, y in ((a, b), (b, a)):
            r = self._met(x, y["id"])
            r["affinity"] = min(1000, r["affinity"] + 20)
        what = TRADE_INPUT[need]
        self._note_weighed(a["id"], f"got {what} from {b['name']} for {price} coin", DEED_WEIGHT)  # Engine 156 (F1)
        self._note_weighed(b["id"], f"sold {what} to {a['name']} for {price} coin", DEED_WEIGHT)
        a["beliefs"][f"supplier:{need}"] = f"I get my {what} from {b['name']}"
        a["belief_causes"][f"supplier:{need}"] = rid
        self._close_contact(a, b, rid)
        return rid

    # ------------------------------------------------------------------ the year and the stall (B5 year-1)
    def _year(self) -> dict | None:
        return self.state.get("stakes", {}).get("year")

    def _winter(self, day: int) -> bool:
        y = self._year()
        return bool(y) and y["yields"][day % len(y["yields"])] == 0

    def _price(self) -> int:
        """The food price in force this tick: the stall's, set at the end of the last tick, or FOOD_PRICE."""
        return self.state["stall"]["price"] if "stall" in self.state else FOOD_PRICE

    def _sell_price(self) -> int:
        return self._price() - 1 if "stall" in self.state else FARMER_SELL_PRICE

    def _gift_coin(self) -> int:
        """give_coin hands over one meal's price."""
        return self._price() if "stall" in self.state else GIFT_COIN

    def _day_need(self) -> int:
        """A day of the village's meals (fixed by genesis: metabolisms and sleep never change)."""
        return self._market_cap() // MARKET_KEEP_DAYS

    def _price_now(self) -> int:
        return food_price(self._year()["prices"], self.state["market_food"], self._day_need())

    def _stall_moved(self, side: str, eid: int):
        """Remember a buy or sell that moved the stall's stock, the cause a later price step or failed buy cites."""
        if "stall" in self.state:
            xs = self.state["stall"][side]
            xs.append(eid)
            del xs[:-STALL_PARENTS]

    def _stall_cause(self, side: str) -> list[int]:
        return list(self.state["stall"][side]) if "stall" in self.state else []

    def _failed_buy_cause(self, why: str) -> list[int]:
        """What else made a market buy fail (B5 year-1, review of #48): an empty stall cites the latest buys that
        emptied it; too little coin cites the price step that put the price above its base, if it is above."""
        if "stall" not in self.state:
            return []
        if why == "no stock":
            return self._stall_cause("buys")
        return self._price_cause()

    def _price_cause(self) -> list[int]:
        """The price step in force, when the price is off its base: a trade at that price cites it (steering on
        #48), so a raised price links a buy, a sell, a buy_from, a give_coin or a "no coin" failure to the buys
        that raised it."""
        st = self.state.get("stall")
        if not st or st["price"] == self._year()["prices"][0] or st["step"] is None:
            return []
        return [st["step"]]

    def _reprice(self):
        """The tick's end: the price follows the stall's stock. A step cites the latest buys that drew the stock
        down (a rise) or the latest sells that filled it (a fall)."""
        st = self.state["stall"]
        new = self._price_now()
        if new != st["price"]:
            side = "buys" if new > st["price"] else "sells"
            st["step"] = self._emit("price", "rule", None,
                                    {"price": new, "was": st["price"], "stock": self.state["market_food"]},
                                    self._stall_cause(side))
            st["price"] = new

    def _stock_for_winter(self, a: dict):
        """On the harvest day (the last day with a yield before winter), an awake working adult that has been up
        two hours and can pay a meal goes to the market and lays in its share of the household's winter meals:
        3 a day for itself and its share of the family's children and elders (_stock_share), over the winter.
        A rule, no ask. A possessed body is the player's to move, so it gets no order."""
        y = self._year()
        if not y or a["role"] in ("child", "elder") or self._possessed(a):
            return
        tick, n_days = self.state["tick"], len(y["yields"])
        day = tick // TICKS_PER_DAY
        if self._winter(day) or not self._winter(day + 1):
            return
        st = self.state["stall"]
        woke = tick - (a["sleep_tick"] - (1440 - a["rhythm"]["sleep_need_min"]) // 10)
        key = str(a["id"])
        if st.get("stocked", {}).get(key) == day or woke < 12 or a["inv"]["coin"] < self._price():
            return
        grant = self._agenda_take(a, "winter_stock")
        if grant is None:
            return
        winter = next(k for k in range(1, n_days + 1) if not self._winter(day + k)) - 1
        n = 3 * winter * self._stock_share(a)
        eid = self._emit("stock", "rule", a["id"], {"order": n, "winter_days": winter}, [])
        st.setdefault("stocked", {})[key] = day
        st["orders"][key] = {"n": n, "event": eid}  # filled only by this trip's buy, dropped at day's end
        self._agenda_put(a, grant, {"do": "shop", "target": None, "left": DEFAULT_STEP_TICKS, "event": eid, "stock": 1})

    def _stock_share(self, a: dict) -> int:
        """The people a worker stocks for: itself and its share of the family's children and elders, split among
        the family's workers, any remainder to the lowest ids (steering on #48: each person's meals once)."""
        ags, fam = self.state["agents"], self.state["families"][a["family"]]["members"]
        workers = sorted(m for m in fam if ags[m]["role"] not in ("child", "elder"))
        deps = sum(1 for m in fam if ags[m]["role"] in ("child", "elder"))
        i = workers.index(a["id"])
        return 1 + deps // len(workers) + (1 if i < deps % len(workers) else 0)

    def _spoil(self):
        """Food left on the stall past a cap rots overnight, so a fed village still needs its farmers. Under the
        year (B5) the stall keeps what it holds from the harvest night through winter."""
        day = self.state["tick"] // TICKS_PER_DAY
        if self._winter(day) or self._winter(day + 1):
            return
        cap = self._market_cap()
        if self.state["market_food"] > cap:
            lost = self.state["market_food"] - cap
            self.state["market_food"] = cap
            self._emit("spoil", "rule", None, {"market_food_lost": lost, "cap": cap})

    def _meals_left_today(self, a: dict) -> int:
        """Meals _eat will take before this agent's bedtime, counting the one due now (at least 1).
        buy_food buys this many, so one trip to the market feeds the rest of the day."""
        rise = max(0, self._bed_tick(a) - self.state["tick"]) * (a["body"]["metabolism"] // 100)
        h = a["needs"]["hunger"] + rise
        return max(1, (h - 500) // 450 + 1) if h >= 500 else 1

    def _eat(self, a: dict):
        if a["needs"]["hunger"] < 500:
            return
        if a["inv"]["food"] > 0:
            a["inv"]["food"] -= 1
            a["needs"]["hunger"] = _clamp(a["needs"]["hunger"] - 450)
            # hold-1: a held world tells the player what its body's meal left it (its own event, shown to no one else)
            self._emit("eat", "rule", a["id"], {"left": a["inv"]["food"]} if self._hold() and self._possessed(a) else {})
        elif a["role"] in ("child", "elder"):
            # Dependants eat from the household's stock: the family member carrying the most food,
            # ties by id, as long as they keep one for themselves.
            fam = self.state["families"][a["family"]]["members"]
            donor = max((m for m in fam if m != a["id"]
                         and not (HELD_NOT_DONOR and self._possessed(self.state["agents"][m]))), default=None,
                        key=lambda m: (self.state["agents"][m]["inv"]["food"], -m))
            if donor is None or self.state["agents"][donor]["inv"]["food"] <= 1:
                self._kin_draw(a)  # Engine 157 K1: the village granary feeds it (civic only)
                return
            d = self.state["agents"][donor]
            d["inv"]["food"] -= 1
            a["needs"]["hunger"] = _clamp(a["needs"]["hunger"] - 450)
            self._emit("eat", "rule", a["id"], {"household": donor})
            self._note(a["id"], f"ate from {d['name']}'s food")
            self._note(donor, f"{a['name']} ate from my food")

    # ------------------------------------------------------------------ buying and alms
    def _buy(self, a: dict, eid: int, owes: int = 0, minimum: int = 0) -> tuple[bool, str]:
        """Buy at the market: the meals left today that the agent doesn't carry, and a working adult
        also what the family's children and elders still lack, which they then eat from the household
        (see _eat). Capped by coin and stock. `owes` (contract-1, Contracts._fetch): food it has promised and
        doesn't hold, bought on top of those. `minimum`: explicit `buy_food` buys at least 1 even if held."""
        if a["place"] != "market":
            self._receipt(a, eid, "buy_food", False, "not at market")
            return False, "not at market"
        price = self._price()
        orders = self.state.get("stall", {}).get("orders", {})
        order = orders.get(str(a["id"]))
        if order is not None and (order["event"] == eid or self._possessed(a)):
            del orders[str(a["id"])]  # its own trip uses it up; a possessed body's never fills it
        if order is not None and (order["event"] != eid or self._possessed(a)):
            order = None  # any other buy (a plan's, a deliberation's, a player's) is an ordinary one
        need = self._buy_want(a) + owes if order is None else 0
        alms = self._alms(a, price, eid) if need > 0 else None  # only for a buy that would take food (review on #51)
        want = max(minimum, need) if order is None else 0
        if self.state["market_food"] <= 0 or a["inv"]["coin"] < price:
            why = "no stock" if self.state["market_food"] <= 0 else "no coin"  # both: the stock is what failed
            if why == "no stock":
                a["market_seen"] = {"tick": self.state["tick"], "food": 0}
            rid = self._receipt(a, eid, "buy_food", False, why, parents=self._failed_buy_cause(why))
            if why == "no stock" and order is None and need > 0:  # (need, not want: a fed body's explicit buy_food
                # wants its minimum of 1 and needs none, and must not draw the granary's meals; E2A review)
                self._food_alms(a, rid)  # Engine 157 K1: the granary hands it a meal the stall couldn't (civic only)
            return False, why
        if order is not None:  # the harvest day's winter stock (year-1)
            n = min(order["n"], a["inv"]["coin"] // price, self.state["market_food"])
            self.state["market_food"] -= n
            a["inv"]["coin"] -= n * price
            a["inv"]["food"] += n
            if n:
                self._note(a["id"], f"bought {n} food at the market for the winter")
            rid = self._receipt(a, eid, "buy_food", True, "bought" if n else "had enough", extra={"food": n, "stock": 1},
                                parents=self._price_cause() if n else ())
            if n:
                self._stall_moved("buys", rid)
                self._commission(a, rid, n)  # Engine 157 K3 (market only)
            return True, "bought"
        n = min(want, a["inv"]["coin"] // price, self.state["market_food"])
        self.state["market_food"] -= n
        a["inv"]["coin"] -= n * price
        a["inv"]["food"] += n
        if n:
            self._note(a["id"], "bought food at the market")
        rid = self._receipt(a, eid, "buy_food", True, "bought" if n else "had enough", extra={"food": n},
                            parents=(self._price_cause() if n else []) + ([alms] if alms is not None else []))
        if n:
            self._stall_moved("buys", rid)
            self._commission(a, rid, n)  # Engine 157 K3 (market only)
        return True, "bought"

    def _buy_want(self, a: dict) -> int:
        """The meals an ordinary buy wants: the agent's left today that it doesn't carry, and a working adult's
        also what the family's children and elders still lack."""
        want = max(0, self._meals_left_today(a) - a["inv"]["food"])
        if a["role"] not in ("child", "elder"):
            for m in self.state["families"][a["family"]]["members"]:
                d = self.state["agents"][m]
                if m != a["id"] and d["role"] in ("child", "elder") and d["sleep_tick"] is not None:
                    want += max(0, self._meals_left_today(d) - d["inv"]["food"])
        return want

    def _alms(self, a: dict, price: int, eid: int) -> int | None:
        """A market buy short of the price, with food on the stall: the chest gives the shortfall from what it holds
        above its reserve, per_day times a day at most (B5 alms-1). Returns the alms event, which the buy cites."""
        cfg, short = self.state.get("stakes", {}).get("alms"), price - a["inv"]["coin"]
        if not cfg or "tithe" not in self.state["stakes"] or short <= 0 or self.state["market_food"] <= 0:
            return None
        day, got = self.state["tick"] // TICKS_PER_DAY, self.state["alms"].get(str(a["id"]))
        n = got[1] if got and got[0] == day else 0
        civic = self._civic()  # Engine 157 K1: under civic alms keep the chest at its float, not the tithe's reserve
        floor = civic["float"] if civic is not None else self.state["stakes"]["tithe"]["reserve"]
        if n >= cfg["per_day"] or self.state["chest"] - floor < short:
            return None
        self.state["alms"][str(a["id"])] = [day, n + 1]
        self.state["chest"] -= short
        a["inv"]["coin"] += short
        self._note(a["id"], f"got {short} coin from the village chest for food")  # no IMPORTANT_WORDS key (L27)
        return self._emit("alms", "rule", a["id"], {"coin": short, "chest": self.state["chest"]}, [eid])

    # ------------------------------------------------------------------ Engine 157: civic (K1) and market (K3)
    # (plan/aorangi-progression-and-refinement.md §3; their stakes are sim.CIVIC, sim.STANDING and sim.MARKET)
    def _civic(self) -> dict | None:
        """K1's stake as genesis recorded it (its endowment resolved), or None: a world started without --civic."""
        return self.state.get("stakes", {}).get("civic")

    def _standing_stake(self) -> dict | None:
        """K2's stake, or None: a world started without --standing. (Contracts._standing is another thing: what stands
        between two, as a prompt says it.)"""
        return self.state.get("stakes", {}).get("standing")

    def _market(self) -> dict | None:
        """K3's stake, or None: a world started without --market-commission."""
        return self.state.get("stakes", {}).get("market")

    def _granary_target(self) -> int:
        """K1: what the granary fills to, `granary.days` of the village's meals (_day_need). Derived, never stored."""
        return self._civic()["granary"]["days"] * self._day_need()

    def _wage(self, a: dict):
        """A unit of non-farm bench work's pay (Sim._act): WORK_WAGE coin, minted. K1: under civic's `watch` a guard's
        comes out of the chest, as much of it as the chest holds (a `produce` from the chest, citing the plan as the
        wage does; a unit paid short also writes a failed `watch` receipt saying by how much). K3: under market a trader
        has none: its pay is the commission on the meals sold while it is on duty (_commission)."""
        if self._market() is not None and a["role"] == "trader":
            return
        civic = self._civic()
        if civic is not None and civic["watch"] and a["role"] == "guard":
            k = min(self.state["chest"], WORK_WAGE)
            self.state["chest"] -= k
            a["inv"]["coin"] += k
            pid = self._emit("produce", "rule", a["id"], {"coin": k, "from": "chest"}, [a["plan_event"]])
            if k < WORK_WAGE:
                self._receipt(a, pid, "watch", False, "chest short", extra={"short": WORK_WAGE - k})
            return
        a["inv"]["coin"] += WORK_WAGE
        self._emit("produce", "rule", a["id"], {"coin": WORK_WAGE}, [a["plan_event"]])

    def _on_duty(self) -> list[int]:
        """K3: the traders on duty, by id: awake, standing at the market (no walk under way), at work there and in their
        own waking hours (_own_hours: a body held free has no bedtime to end its day). Read as a tick opens (Sim._begin),
        from the state before any of its acts, so the Checker can read it again from a snapshot taken before the step."""
        return [a["id"] for a in self.state["agents"] if a["role"] == "trader" and not a["asleep"]
                and a["place"] == "market" and a["route"] is None and a["activity"] == "work" and self._own_hours(a)]

    def _commission(self, a: dict, rid: int, n: int):
        """K3 (--market-commission): `n` meals sold to `a` (its ok buy receipt `rid`) pay the stake's commission a meal
        to the traders on duty as the tick opened (Sim._duty), the buyer aside: split evenly, the remainder a coin each to
        the lowest ids, in one `commission` event that cites the buy. It is minted beside the price, which leaves the
        economy as before; with nobody on duty the meals were unattended and nothing is paid."""
        m = self._market()
        if m is None or n <= 0 or m["commission"] <= 0:
            return
        payees = [i for i in self._duty if i != a["id"]]
        if not payees:
            return
        coin = m["commission"] * n
        base, rem = divmod(coin, len(payees))
        to = [[i, base + (1 if k < rem else 0)] for k, i in enumerate(payees)]
        for i, share in to:
            self.state["agents"][i]["inv"]["coin"] += share
        self._emit("commission", "rule", None, {"coin": coin, "meals": n, "to": to}, [rid])

    def _granary_buy(self):
        """K1 (--civic): the day's last tick, before _spoil, on a night it spoils (not a winter day, nor the night before
        one): the chest buys what would rot (the stall above its cap) into the granary, at the price in force, as much as
        the granary has room for (_granary_target) and the chest can pay from what it holds above its float. One
        `store_in` event citing the price step in force. No _stall_moved: it is no villager's buy, and no later price step
        cites it."""
        civic = self._civic()
        if civic is None:
            return
        day = self.state["tick"] // TICKS_PER_DAY
        if self._winter(day) or self._winter(day + 1):
            return
        price, store = self._price(), self.state["store"]
        rot = self.state["market_food"] - self._market_cap()
        room = self._granary_target() - store["food"]
        b = min(rot, room, max(0, self.state["chest"] - civic["float"]) // price)
        if b <= 0:
            return
        self.state["chest"] -= b * price
        self.state["market_food"] -= b
        store["food"] += b
        self._emit("store_in", "rule", None, {"food": b, "coin": b * price, "price": price, "rot": rot, "room": room,
                                              "chest": self.state["chest"], "store": store["food"]}, self._price_cause())

    def _kin_draw(self, a: dict):
        """K1: a child or elder _eat left unfed (no one of its household holds more than a meal) eats a meal from the
        village granary, while it holds one: a `store_out` (kin), then its `eat`, which cites it."""
        civic = self._civic()
        if civic is None or not civic["granary"]["kin"] or self.state["store"]["food"] < 1:
            return
        self.state["store"]["food"] -= 1
        a["needs"]["hunger"] = _clamp(a["needs"]["hunger"] - 450)
        sid = self._emit("store_out", "rule", a["id"], {"food": 1, "why": "kin", "store": self.state["store"]["food"]})
        self._emit("eat", "rule", a["id"], {"granary": 1}, [sid])
        self._note(a["id"], "ate from the village granary")

    def _food_alms(self, a: dict, rid: int):
        """K1: a buy the stall couldn't fill (receipt `rid`, "no stock"; never a winter-stock trip, and only one that
        needed food: _buy_want's meals or what it owes, never an explicit buy's minimum alone) is handed a meal from the
        granary, while it holds one: a `store_out` (alms) citing the failed buy.
        It counts with the alms stake's per_day, as coin alms do (state["alms"])."""
        civic, cfg = self._civic(), self.state.get("stakes", {}).get("alms")
        if civic is None or not civic["granary"]["alms"] or not cfg or self.state["store"]["food"] < 1:
            return
        day, got = self.state["tick"] // TICKS_PER_DAY, self.state["alms"].get(str(a["id"]))
        n = got[1] if got and got[0] == day else 0
        if n >= cfg["per_day"]:
            return
        self.state["alms"][str(a["id"])] = [day, n + 1]
        self.state["store"]["food"] -= 1
        a["inv"]["food"] += 1
        self._emit("store_out", "rule", a["id"], {"food": 1, "why": "alms", "store": self.state["store"]["food"]}, [rid])
        self._note(a["id"], "got 1 food from the village granary")

    # ------------------------------------------------------------------ Engine 158 (F-C): the hearth and the shelf
    # (Wave D blueprint §3.3, Wave F §1.1b-§1.2; the stake is sim.HEARTH, recorded in genesis only with --hearth).
    # What it keeps, under state["hearth"] (made by the first event that writes it): `warm` and `cold`, each family's
    # last day its hearth was lit or went cold, and `stocked`, each family's last harvest day its wood was bought for.
    # The shelf is the village store's `wood` and `remedy` (state["store"], beside the granary's food).
    def _hearth_stake(self) -> dict | None:
        """The hearth stake as genesis recorded it, or None: a world started without --hearth."""
        return self.state.get("stakes", {}).get("hearth")

    def _hearth_lit(self, f: int) -> bool:
        """Whether family `f`'s hearth is lit tonight: wood burned for it today, by the night's rule or light_hearth."""
        return self.state.get("hearth", {}).get("warm", {}).get(str(f)) == self.state["tick"] // TICKS_PER_DAY

    def _hearth_mark(self, key: str, f: int, day: int):
        self.state.setdefault("hearth", {}).setdefault(key, {})[str(f)] = day

    def _hearth_offer(self, a: dict) -> bool:
        """Whether light_hearth is `a`'s to do now: a winter day from 17:00 (HEARTH_FROM) until the night's burn, at
        home, holding a wood, its family's hearth not lit yet."""
        h, tick = self._hearth_stake(), self.state["tick"]
        return (h is not None and self._winter(tick // TICKS_PER_DAY)
                and HEARTH_FROM <= tick % TICKS_PER_DAY < h["at"] and a["place"] == a["home"]
                and a["inv"]["wood"] > 0 and not self._hearth_lit(a["family"]))

    def _hearth_tick(self):
        """The tick's start, under the hearth stake: on a winter day at its `at`, the night's hearth (_hearth); at dusk
        (STIPEND_AT), with a `healer_stipend`, the healers' stipend (_stipend). After the step's player acts land (at
        its start, Sim._player) and before its sickness: light_hearth is offered only before `at`, so the burn finds
        a hearth it lit warm, and one it tries at `at` is refused, the night's rule having come."""
        h, tick = self._hearth_stake(), self.state["tick"]
        if h is None:
            return
        day = tick // TICKS_PER_DAY
        if tick % TICKS_PER_DAY == h["at"] and self._winter(day):
            self._hearth(day)
        if h["healer_stipend"] and tick % TICKS_PER_DAY == STIPEND_AT:
            self._stipend(h)

    def _hearth(self, day: int):
        """A winter night's hearth: each family whose hearth isn't lit yet burns one wood, in id order. It pays from its
        members not held by a player, the one with the most wood, ties by lowest id (no rule spends what a held body has
        in hand: its wood goes only by its player's light_hearth): a `spent` on "hearth" by the payer. With none, from
        the village shelf: a `store_out` (hearth) by the family's lowest-id grown member not held (or nobody), and the
        `spent` citing it, which is nobody's, as the wood was the village's. With neither, the hearth is cold (`cold`,
        citing the household's failed wood buys of the harvest day); at midnight its home's catch is the stake's
        `cold_home_pm` times the sick stake's (Sickness._sickness)."""
        ag, store, failed = self.state["agents"], self.state["store"], None
        for fam in self.state["families"]:
            f, members = fam["id"], fam["members"]
            if not members or self._hearth_lit(f):
                continue
            free = [m for m in members if not self._possessed(ag[m])]
            payer = max((m for m in free if ag[m]["inv"]["wood"] > 0), default=None,
                        key=lambda m: (ag[m]["inv"]["wood"], -m))
            if payer is not None:
                ag[payer]["inv"]["wood"] -= 1
                self._hearth_mark("warm", f, day)
                self._emit("spent", "rule", payer, {"goods": {"wood": 1}, "on": "hearth", "household": f})
                for m in members:
                    if ag[m]["place"] == fam["home"]:
                        self._note(m, "lit the hearth")
            elif store.get("wood", 0) >= 1:
                store["wood"] -= 1
                self._hearth_mark("warm", f, day)
                by = min((m for m in free if ag[m]["role"] not in ("child", "elder")), default=None)
                sid = self._emit("store_out", "rule", by, {"wood": 1, "why": "hearth", "household": f,
                                                          "store": store["wood"]})
                self._emit("spent", "rule", None, {"goods": {"wood": 1}, "on": "hearth", "household": f, "store": 1},
                           [sid])
                for m in members:
                    if ag[m]["place"] == fam["home"]:
                        self._note(m, "lit the hearth with wood from the village shelf")
            else:
                if failed is None:
                    failed = self._wood_failed(day)
                self._hearth_mark("cold", f, day)
                self._emit("cold", "rule", None, {"household": f, "members": list(members)}, failed.get(f, []))
                for m in members:
                    self._note(m, "the hearth was cold tonight")

    def _wood_failed(self, day: int) -> dict:
        """By family, the latest failed buy of a household's winter wood (a `stall_buy` receipt that failed, on its
        harvest trip: its first parent the `stock` event), from the last harvest day on: what a cold hearth cites."""
        n = len(self._year()["yields"])
        harvest = next((day - k for k in range(1, n + 1) if not self._winter(day - k)), day - 1)
        lo, out = harvest * TICKS_PER_DAY, {}
        for e in reversed(self.events):
            if e.tick < lo:
                break
            if e.kind == "receipt" and e.data["action"] == "stall_buy" and not e.data["ok"] and e.parents \
                    and self.events[e.parents[0]].kind == "stock":
                out.setdefault(self.state["agents"][e.actor]["family"], [e.id])
        return out

    def _hearth_want(self, a: dict) -> int:
        """The wood `a`'s winter stocking trip buys at the goods stall for its household's hearth (Wave F §1.2, Trap 3):
        one buyer a household and day, the lowest-id grown member not held by a player that has a winter-stock order
        today (`stocked`, Economy._stock_for_winter), and only before its household's wood is bought for today; it buys
        the winter's days of burning less the wood its household's members not held already have. 0 in a world
        without the hearth stake, and for anyone else."""
        if self._hearth_stake() is None or self._possessed(a):
            return 0
        ag, st = self.state["agents"], self.state["stall"]
        day, f = self.state["tick"] // TICKS_PER_DAY, a["family"]
        free = [m for m in self.state["families"][f]["members"] if not self._possessed(ag[m])]
        buyer = min((m for m in free if ag[m]["role"] not in ("child", "elder")
                     and st.get("stocked", {}).get(str(m)) == day), default=None)
        if buyer != a["id"] or self.state.get("hearth", {}).get("stocked", {}).get(str(f)) == day:
            return 0
        n = len(self._year()["yields"])
        winter = next(k for k in range(1, n + 1) if not self._winter(day + k)) - 1
        return max(0, winter - sum(ag[m]["inv"]["wood"] for m in free))

    def _hearth_buy(self, a: dict, eid: int, n: int) -> int:
        """The household's winter wood, `n` of it, bought on `a`'s winter-stock trip (`eid`, its `stock` event) at the
        goods stall (_stall_buy, with no purse: a household short of coin is the shelf's to warm). A second receipt of
        the trip's step, which ends on the food buy's."""
        rid = self._stall_buy(a, eid, "wood", units=n)
        self._hearth_mark("stocked", a["family"], self.state["tick"] // TICKS_PER_DAY)
        return rid

    def _shelf_day(self, day: int, h: dict) -> bool:
        """Whether the chest stocks the shelf tonight: winter is `lead_days` days off or less (today counts, so through
        winter), or it is winter tomorrow."""
        n = len(self._year()["yields"])
        ahead = next((k for k in range(n) if self._winter(day + k)), None)
        return ahead is not None and ahead <= h["lead_days"] or self._winter(day + 1)

    def _shelf_buy(self):
        """The day's last tick, after the granary's buy, under the hearth stake's `chest_buy` on a shelf day
        (_shelf_day): for each of the shelf's goods in turn, the chest buys off the goods stall, at the price in
        force, as much as the shelf has room for (`shelf`), the stall holds and the chest can pay from what it holds
        above its float. One `store_in` a good, keyed by the good as the granary's is by food, citing the price step
        in force; and (Wave F PC-7b) it is one of the stall's buys, which the price step its draw brings cites. The
        coin goes to the stall, which keeps it: it leaves the world, as at the food stall."""
        h, civic = self._hearth_stake(), self._civic()
        if h is None or not h["chest_buy"] or civic is None or not self._shelf_day(self.state["tick"] // TICKS_PER_DAY, h):
            return
        store = self.state["store"]
        for g in SHELF_GOODS:  # wood first: the hearth's want is the winter's
            price, stall = self._good_price(g), self.state["goods_stall"][g]
            room = h["shelf"][g] - store.get(g, 0)
            b = min(room, stall["stock"], max(0, self.state["chest"] - civic["float"]) // price)
            if b <= 0:
                continue
            self.state["chest"] -= b * price
            stall["stock"] -= b
            store[g] = store.get(g, 0) + b
            rid = self._emit("store_in", "rule", None, {g: b, "coin": b * price, "price": price, "room": room,
                                                       "chest": self.state["chest"], "store": store[g]},
                             self._good_price_cause(g))
            self._goods_stall_moved(g, "buys", rid)

    def _stipend(self, h: dict):
        """Dusk, under the hearth stake's `healer_stipend` (Wave A 04 §6.8's public healer): the chest pays each healer
        that isn't sick, in id order, the stipend from what it holds above its float, on top of its bench wage: a
        `produce` of coin "from" the chest "for" "healer", as the watch's wage is paid."""
        civic, ill = self._civic(), self.state.get("sick", {}).get("ill", {})
        for a in self.state["agents"]:
            if a["role"] != "healer" or str(a["id"]) in ill:
                continue
            k = min(h["healer_stipend"], max(0, self.state["chest"] - civic["float"]))
            if k <= 0:
                return
            self.state["chest"] -= k
            a["inv"]["coin"] += k
            self._emit("produce", "rule", a["id"], {"coin": k, "from": "chest", "for": "healer"})

    def _do_light_hearth(self, a: dict, eid: int, action: str, target):
        """Engine 158 (F-C): the player's body lights its family's hearth with one wood it holds, at home on a winter
        day from 17:00 until the night's burn: the `spent` on "hearth" cites the act, and the burn then finds the
        family warm. A prompt the client puts to the player (PD7), never a rule's."""
        h, tick = self._hearth_stake(), self.state["tick"]
        if h is None or not self._winter(tick // TICKS_PER_DAY) or not HEARTH_FROM <= tick % TICKS_PER_DAY < h["at"]:
            return self._receipt(a, eid, action, False, "not offered")
        if a["place"] != a["home"]:
            return self._receipt(a, eid, action, False, "not at home")
        if self._hearth_lit(a["family"]):
            return self._receipt(a, eid, action, False, "already lit")
        if a["inv"]["wood"] < 1:
            return self._receipt(a, eid, action, False, "no wood")
        f = a["family"]
        a["inv"]["wood"] -= 1
        self._hearth_mark("warm", f, tick // TICKS_PER_DAY)
        sid = self._emit("spent", "rule", a["id"], {"goods": {"wood": 1}, "on": "hearth", "household": f}, [eid])
        for m in self.state["families"][f]["members"]:
            if self.state["agents"][m]["place"] == a["home"]:
                self._note(m, "lit the hearth")
        return self._receipt(a, eid, action, True, "lit the hearth", parents=[sid])

    # verbs-1: the handlers the verb table names, each called as handler(body, act event, action, target). One
    # a mind may use returns the step it starts (an override, or an intent's first step), or None.
    def _do_buy(self, a: dict, eid: int, action: str, target):
        self._buy(a, eid, minimum=1)
