"""make work real, bar 8 (plan "Registered bars"): a greedy scripted player in a checked world.

    PYTHONPATH=. python research/economy1/greedy.py cutter|buyer SEED [--agents 100] [--days 36] [--from-day 12]
                                                    [--point JSON] > world.json

cutter  holds a woodcutter's body from --from-day on and works a tree every waking hour: it walks to the nearest tree
        with stock, sends work_at whenever its body is not at work, and with all the wood it can carry walks to the
        market and sells to the goods stall, unit by unit, until its hands are empty or the stall is full; then back.
buyer   holds a trader's body and buys every hoe and axe on offer each day: at the goods stall while it will sell
        and the body can pay, then from each toolmaker in reach by name (buy_good with `good`).
The world is balance.py's (the same stakes, measures and Checker, replayed from its saved JSON log), with the player's
acts sent each tick. The output is that world's, with `player` (the body's own coin earned, hours at work, coin an
hour, receipts by outcome) and `pay_each` (each villager's coin an hour, by trade), and `bar8`:
  no_coin_from_nowhere  the Checker (its coin ledger among the rest) found nothing and the replay is equal
  pay_ratio             the worker's coin an hour over the median villager's of its trade (cutter; at most 2)
  bare_share            the village's share of work done without its input or tool (read against bar 1 beside its twin)
"""
from __future__ import annotations

import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import balance  # noqa: E402
from asiimov.sim import TICKS_PER_DAY  # noqa: E402
from asiimov.worldmap import REACH, near  # noqa: E402


def script(kind, from_day):
    st = {"me": None, "sell": False, "day": -1, "bought": 0}

    def act(action, **more):
        return [{"kind": "act", "action": action, **more}]

    def play(sim, t):
        ag, d = sim.state["agents"], t // TICKS_PER_DAY
        if d < from_day:
            return []
        if st["me"] is None:
            role = "woodcutter" if kind == "cutter" else "trader"
            me = next((a for a in ag if a["role"] == role and not a["asleep"]), None)
            if me is None:
                return []
            st["me"] = me["id"]
            return [{"kind": "possess", "agent": me["id"]}]
        b = ag[st["me"]]
        if b["asleep"] or b["route"] is not None:
            return []
        doing = (b.get("override") or {}).get("do")
        items, stalls = sim._goods()["items"], sim.state["goods_stall"]
        if kind == "cutter":
            wood, room = b["inv"]["wood"], stalls["wood"]["stock"] < sim._stall_cap("wood")[0]
            if st["sell"] and (wood == 0 or b["place"] == "market" and not room):
                st["sell"] = False
            if not st["sell"] and wood >= items["wood"]["hold"] and room:
                st["sell"] = True
            if st["sell"]:
                if b["place"] != "market":
                    return act("go_to", place="market") if doing is None else []
                return act("sell_at_stall", good="wood")
            if doing == "work_at":
                return []
            trees = [r for r in sim.state["sources"]["list"] if r.get("stock", 0) > 0]
            if not trees or wood >= items["wood"]["hold"]:
                return []
            here = sim.tile(b)
            r = min(trees, key=lambda r: (abs(r["at"][0] - here[0]) + abs(r["at"][1] - here[1]), r["id"]))
            if not near(here, r["at"], REACH):
                return act("walk", to=r["at"])
            return act("work_at", source=r["id"])
        tools = [g for g in items if g in sim._goods().get("wear", {})]
        if d != st["day"]:
            st["day"], st["stall_done"], st["makers_done"] = d, False, set()
        price = lambda g: sim._good_price(g)  # noqa: E731
        if not st["stall_done"]:
            if b["place"] != "market":
                return act("go_to", place="market") if doing is None else []
            can = [g for g in tools if stalls[g]["stock"] > 0 and b["inv"]["coin"] >= price(g)]
            if can:
                st["bought"] += 1
                return act("buy_at_stall", good=can[0])
            st["stall_done"] = True
        for o in ag:
            made = [g for g in sim._goods_made(o["role"]) if g in tools]
            if not made or o["id"] in st["makers_done"] or o["asleep"] or not sim.reach(b, o):
                continue
            can = [g for g in made if sim._sellable(o, g) >= 1 and b["inv"]["coin"] >= price(g)]
            if can:
                st["bought"] += 1
                return act("buy_good", target=o["id"], **({"good": can[0]} if "split" in sim._goods() else {}))
            st["makers_done"].add(o["id"])
        if b["place"] != "plaza" and doing is None:
            return act("go_to", place="plaza")
        return []
    return play


def main():
    a = sys.argv[1:]
    get = lambda flag, default: a[a.index(flag) + 1] if flag in a else default  # noqa: E731
    kind, seed = a[0], int(a[1])
    w = balance.run(seed, int(get("--agents", 100)), int(get("--days", 36)), point=json.loads(get("--point", "{}")),
                    check=True, player=script(kind, int(get("--from-day", 12))))
    mine, each = w["player"], w["pay_each"].get("woodcutter", [])
    w["bar8"] = {"kind": kind, "no_coin_from_nowhere": w["violations"] == 0 and w["replay_equal"] is True,
                 "pay_ratio": round(mine["coin_an_hour"] / max(0.01, statistics.median(each)), 2) if kind == "cutter" and each else None,
                 "median_villager_coin_an_hour": statistics.median(each) if each else None,
                 "bare_share": w["bare"]["share"]}
    json.dump(w, sys.stdout)


if __name__ == "__main__":
    main()
