"""make work real step 4: the driver of the first balance search (plan/economy-work-real-plan.md, section 7 and
"Registered bars"). It samples points of the work, wear and split settings, runs each point's worlds through
balance.py in parallel, and scores them against the registered bars beside the same seed's baseline world.

    PYTHONPATH=. python research/economy1/search.py points N [--seed 4] > points.jsonl
    PYTHONPATH=. python research/economy1/search.py run points.jsonl OUT --agents 25 --days 24 --seeds 1 2
                                                    [--procs 3] [--minutes 100] [--check | --replay] [--shock tools --shock-day 36]
    PYTHONPATH=. python research/economy1/search.py score OUT [--top 30] > scores.json
    PYTHONPATH=. python research/economy1/search.py shocks OUT > shocks.json
    PYTHONPATH=. python research/economy1/search.py rows scores.json [ID PREFIX]
    PYTHONPATH=. python research/economy1/search.py grid a2|a3 > points.jsonl

points  the first line is the baseline ("base": today's economy, no work key), the second today's settings of the
        three keys ("p0000"), the rest draws from SPACE, each setting uniform over its listed values (random.Random,
        seeded: the same N and seed give the same file).
run     one world a (point, seed), saved as OUT/<id>-w<agents>-<seed>[-<shock>].json; a saved world is skipped, so a
        stopped run is taken up by the same command. --check runs the Checker and replays the saved JSON log,
        --replay the replay alone. It starts no new world after --minutes. A point the engine's
        own check refuses is saved as {"error": ...} and scores as failed.
score   per point: every registered bar a plain world can be read on (1 no collapse, 2 every good clears, 5 pay of
        the trades that sell), on every seed and size found in OUT, each world beside the baseline world of its seed
        and size in the same OUT; `pass`, and `excess`: how far outside the bars the point is, summed (0 = passes).
        Bar 2 gates on the empty half alone; a stall at its cap is under `report` (Steering 2026-12-10 20:28Z).
        `by_world` holds each world's row for the read: pay of the selling trades over the median trade's with the
        share of their workplace hours stood stopped beside it, best over worst pay, woodcutters and wood users.
        Points are listed best first: by excess, then by the goods share of spending (bar 4's share, which ranks at
        this step). --top N prints the N best points as a points file for the next stage (the baseline line first).
        --skip WORDS leaves the rows whose name holds one of the words out of `pass` and `excess` (still shown).
rows    SCORES.json [ID PREFIX]: a score file's points one line each, for the read.
grid    a2 | a3: a designed grid's points file (GRIDS), every setting it doesn't name at today's value.
shocks  per point, shock and size: each seed's days to heal and its food made over the 3 days from the shock
        against its plain twin in the same OUT (bar 6; bar 4's tools part).
Research code: no engine rule, no number.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ON = {"work": 1, "wear": 1, "split": 1}
# The settings the search moves (plan section 7), by their path in the stakes, each with the values tried. Today's
# value is among them. Coin settings (tithe, pay, tills) are step 5's.
SPACE = {
    "goods.work.jobs.woodcutter.pct": [10, 15, 20, 25, 30, 40, 50],  # share of the crafters who cut wood
    "goods.work.sources.tree.per": [1, 2, 3, 4],  # woodcutters to a tree
    "goods.work.sources.tree.room": [1, 2, 3],  # bodies a tree takes at once
    "goods.work.sources.tree.effort": [750, 1000, 1500, 2000, 3000],  # the work a unit at a tree takes
    "goods.work.sources.tree.gives": [1, 2, 3],  # wood a unit gives
    "goods.work.sources.tree.stock": [8, 12, 20, 30, 40],
    "goods.work.sources.tree.regrow": [4, 8, 12, 16, 24],
    "goods.work.sources.plot.per": [1, 2, 3],  # farmers to a plot
    "goods.work.sources.plot.room": [1, 2, 3],
    "goods.wear.hoe.lasts": [6, 9, 12, 18, 24],
    "goods.wear.axe.lasts": [4, 6, 8, 12, 16],
    "goods.wear.hoe.takes.wood": [1, 2],
    "goods.wear.axe.takes.wood": [1, 2],
    "goods.wear.hoe.stock": [2, 4, 6],  # the units' worth of wood a toolmaker's run buys up to
    "goods.wear.axe.stock": [2, 4, 6],
    "goods.items.wood.price": [2, 3, 4],
    "goods.items.hoe.price": [4, 5, 6, 8],
    "goods.items.axe.price": [4, 5, 6, 8],
    "goods.items.wood.hold": [4, 6, 8, 10],  # what a maker holds before it stops making
    "goods.items.hoe.hold": [3, 6, 8],
    "goods.items.axe.hold": [1, 2, 4],
    "trade.slow_pct": [25, 50, 75],  # the pace of work with bare hands
    "goods.items.wood.users": [["crafter", "guard"], ["crafter"]],  # Steering 14:18Z: guards' wood use, 1 or 0 a day
}
SELLERS = ("woodcutter", "crafter")  # bar 5 at step 4: the trades that live by what they sell


def points(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    out = [{"id": "base", "point": {}}, {"id": "p0000", "point": dict(ON)}]
    for i in range(1, n):
        out.append({"id": f"p{i:04d}", "point": {**ON, **{k: rng.choice(v) for k, v in SPACE.items()}}})
    return out


def name(pid, agents, seed, shock):
    return f"{pid}-w{agents}-{seed}" + (f"-{shock}" if shock else "") + ".json"


def one(job):
    out, pid, point, seed, agents, days, shock, shock_day, check = job
    path = os.path.join(out, name(pid, agents, seed, shock))
    import balance
    began = time.time()
    try:
        w = balance.run(seed, agents, days, point=point, shock=shock, shock_day=shock_day, check=check)
    except (AssertionError, ValueError, KeyError) as e:  # a point the engine's own check of its stakes refuses
        w = {"seed": seed, "agents": agents, "days": days, "point": point, "shock": shock, "error": repr(e)[:300]}
    w["id"], w["wall_s"] = pid, round(time.time() - began, 1)
    with open(path + ".tmp", "w") as f:
        json.dump(w, f)
    os.replace(path + ".tmp", path)
    return path


def run(points_file, out, agents, days, seeds, procs, minutes, check, shock, shock_day):
    os.makedirs(out, exist_ok=True)
    pts = [json.loads(ln) for ln in open(points_file) if ln.strip()]
    jobs = [(out, p["id"], p["point"], s, agents, days, shock, shock_day, False if shock else check)
            for p in pts for s in seeds if not os.path.exists(os.path.join(out, name(p["id"], agents, s, shock)))]
    began, done = time.time(), 0
    print(f"{len(jobs)} worlds to run, {len(pts) * len(seeds) - len(jobs)} saved", file=sys.stderr, flush=True)
    with multiprocessing.Pool(procs, maxtasksperchild=8) as pool:
        waiting, sent = [], []
        for job in jobs:
            while len(waiting) >= procs:  # one at a time a free worker, so the clock is read before each start
                waiting = [r for r in waiting if not r.ready()]
                if len(waiting) >= procs:
                    time.sleep(0.2)
            if minutes and time.time() - began > minutes * 60:
                break
            waiting.append(pool.apply_async(one, (job,)))
            sent.append(waiting[-1])
            done += 1
        pool.close()
        pool.join()  # the last ones finish; each has saved its own world
        for r in sent:
            try:
                r.get()
            except Exception as e:  # a world that fell over outside the engine's own checks: say so, save nothing
                print("failed:", repr(e)[:300], file=sys.stderr, flush=True)
    left = sum(1 for j in jobs if not os.path.exists(os.path.join(out, name(j[1], j[4], j[3], j[6]))))
    print(f"ran {done}, {left} left, {round((time.time() - began) / 60, 1)} min", file=sys.stderr, flush=True)
    return left


def fed(w):
    return w["hungry"]["food_made"] / max(1, w["hungry"]["meals"])


def read(w, b):
    """One plain world beside its baseline twin: {bar: [(what, value, limit, over)]}, over = how far outside, as a
    share of the limit's own scale (0 = inside)."""
    big = w["agents"] >= 100
    work_goods = [g for g in w["goods"] if g != "remedy"]
    rows = {"1": [], "2": [], "5": [], "report": []}

    def row(bar, what, v, lim, over):
        rows[bar].append((what, round(v, 4), round(lim, 4), round(max(0.0, over), 4)))
    h, h0 = w["hungry"]["share"], b["hungry"]["share"] + 0.02
    row("1", "hungry", h, h0, (h - h0) / 0.02)
    f0 = 0.95 if big else fed(b) - 0.03
    row("1", "food made a meal", fed(w), f0, (f0 - fed(w)) / 0.05)
    b0 = 0.05 if big else max(0.05, b["bare"]["share"])
    row("1", "bare", w["bare"]["share"], b0, (w["bare"]["share"] - b0) / 0.05)
    for g in work_goods:
        e, fu = w["goods"][g]["stall_empty_days"], w["goods"][g]["stall_full_days"]
        row("2", f"{g} stall empty", e, 0.25, (e - 0.25) / 0.25)
        row("report", f"{g} stall at cap", fu, 0.5, (fu - 0.5) / 0.5)  # Steering 20:28Z: read, not gated
    pays = [p["coin_an_hour"] for p in w["pay"].values()]
    mid, lim = statistics.median(pays), 1.5 if big else 2.5
    for r in SELLERS:
        if r in w["pay"]:
            p = w["pay"][r]["coin_an_hour"]
            ratio = max(p, mid) / max(0.01, min(p, mid))
            row("5", f"{r} pay against the median trade's", ratio, lim, (ratio - lim) / lim)
    return rows


def heal(w, twin):
    """Days from the shock until the shocked world is back beside its twin (bar 6: 7-day food made at 95% of the
    twin's, hungry and bare within 2 points), or None; and the food made in the 3 days from the shock over the
    twin's (bar 4's tools part)."""
    import balance
    back = None
    for d in range(w["shock_day"], w["days"] - 6):
        f, f0 = balance.week(w, "food_made", d), balance.week(twin, "food_made", d)
        if (f >= 0.95 * f0 and balance.week(w, "hungry", d) <= balance.week(twin, "hungry", d) + 0.02
                and balance.week(w, "bare", d) <= balance.week(twin, "bare", d) + 0.02):
            back = d - w["shock_day"]
            break
    three = lambda x: sum(r["food_made"] for r in x["by_day"] if w["shock_day"] <= r["day"] < w["shock_day"] + 3)  # noqa: E731
    return back, round(three(w) / max(1, three(twin)), 3)


def shocks(out):
    """Per point and shock: each seed's days to heal and 3-day food against its twin (the plain world of the same
    point, seed and size in OUT, which must run at least as long)."""
    plain, shocked = {}, []
    for fn in sorted(os.listdir(out)):
        if fn.endswith(".json"):
            w = json.load(open(os.path.join(out, fn)))
            if "error" not in w:
                (shocked.append(w) if w.get("shock") else plain.__setitem__((w["id"], w["agents"], w["seed"]), w))
    rows = {}
    for w in shocked:
        twin = plain.get((w["id"], w["agents"], w["seed"]))
        if twin is None or twin["days"] < w["days"]:
            rows.setdefault((w["id"], w["shock"], w["agents"]), []).append({"seed": w["seed"], "twin": False})
            continue
        back, food = heal(w, twin)
        rows.setdefault((w["id"], w["shock"], w["agents"]), []).append({"seed": w["seed"], "days_to_heal": back, "food_3_days": food})
    table = []
    for (pid, shock, agents), xs in sorted(rows.items()):
        days = [x.get("days_to_heal") for x in xs]
        foods = [x["food_3_days"] for x in xs if "food_3_days" in x]
        table.append({"id": pid, "shock": shock, "agents": agents, "seeds": sorted(x["seed"] for x in xs),
                      "healed_in_12": all(d is not None and d <= 12 for d in days), "days_to_heal": days,
                      "food_3_days_median": statistics.median(foods) if foods else None, "rows": xs})
    return table


def score(out, skip=()):
    worlds = {}
    for fn in sorted(os.listdir(out)):
        if fn.endswith(".json"):
            w = json.load(open(os.path.join(out, fn)))
            if not w.get("shock"):
                worlds.setdefault(w["id"], []).append(w)
    base = {(w["agents"], w["seed"], w["days"]): w for w in worlds.pop("base", [])}
    table = []
    for pid, ws in worlds.items():
        rec = {"id": pid, "point": ws[0]["point"], "worlds": len(ws), "pass": True, "excess": 0.0, "bars": {},
               "goods_share": None, "errors": [w["error"] for w in ws if "error" in w][:1], "missing_base": 0}
        shares = []
        for w in ws:
            b = base.get((w["agents"], w["seed"], w["days"]))
            if "error" in w or b is None:
                rec["pass"], rec["excess"] = False, rec["excess"] + (100 if "error" in w else 0)
                rec["missing_base"] += b is None
                continue
            shares.append(w["flow"]["goods_share"])
            pays = [p["coin_an_hour"] for p in w["pay"].values()]
            users = sum(n for r, n in w["roles"].items() if r in w["point"].get("goods.items.wood.users", ("crafter", "guard")))
            rec.setdefault("by_world", []).append({  # for the card: the full best-over-worst pay figure (Steering
                "agents": w["agents"], "seed": w["seed"],  # 19:49Z), and woodcutters against wood users on each seed
                "pay_best_over_worst": round(max(pays) / max(0.01, min(pays)), 2),
                "woodcutters": w["roles"].get("woodcutter", 0), "wood_users": users,
                "hungry": round(w["hungry"]["share"], 4), "bare": round(w["bare"]["share"], 4),
                "goods_share": round(w["flow"]["goods_share"], 4),
                # Steering 20:30Z: beside pay, the share of its workplace hours a selling trade stood stopped at a
                # full hold and a full stall (the labour its pay doesn't price). Read, not gated or ranked.
                "pay_over_median": {r: round(w["pay"][r]["coin_an_hour"] / max(0.01, statistics.median(pays)), 2)
                                    for r in SELLERS if r in w["pay"]},
                "stopped": {r: x["share"] for r, x in w.get("stopped", {}).items() if r in SELLERS}})
            for bar, rows in read(w, b).items():
                for what, v, lim, over in rows:
                    counted = bar != "report" and not any(x in what for x in skip)  # --skip WORDS: shown, not counted
                    at = rec["bars"].setdefault(bar, {}).setdefault(f"{w['agents']} v {what}", {"worst": v, "limit": lim, "seeds_out": 0})
                    worse = v < at["worst"] if what == "food made a meal" else v > at["worst"]
                    at["worst"], at["seeds_out"] = (v if worse else at["worst"]), at["seeds_out"] + (over > 0)
                    if counted:
                        rec["excess"] += over
                        rec["pass"] = rec["pass"] and over == 0
        rec["excess"] = round(rec["excess"], 3)
        rec["goods_share"] = round(min(shares), 4) if shares else None
        rec["bars_passed"] = {bar: all(x["seeds_out"] == 0 for x in rows.values()) for bar, rows in rec["bars"].items()}
        table.append(rec)
    table.sort(key=lambda r: (r["excess"], -(r["goods_share"] or 0), r["id"]))
    return table


def rows(table, prefix=""):
    """One line a point, for the read: the bars passed (1, 2, 5), the woodcutters on each seed, the selling trades'
    pay over the median trade's (least and most over the seeds) with their stopped share beside it, and the bars out."""
    for r in table:
        bw = r.get("by_world")
        if not r["id"].startswith(prefix) or not bw:
            continue
        ends = lambda t: [f(w["pay_over_median"][t] for w in bw if t in w["pay_over_median"]) for f in (min, max)]  # noqa: E731
        out = {k.split(" v ", 1)[1].replace(" against the median trade's", ""): x["seeds_out"]
               for bar, xs in r["bars"].items() if bar != "report" for k, x in xs.items() if x["seeds_out"]}
        yield (f"{r['id']} worlds {r['worlds']} excess {r['excess']} bars " + "".join("Y" if r["bars_passed"].get(x) else "n" for x in "125")
               + f" woodcutters {[w['woodcutters'] for w in bw]} woodcutter pay {ends('woodcutter')} stopped {[w['stopped'].get('woodcutter', 0) for w in bw]}"
               + f" toolmaker pay {ends('crafter')} stopped {[w['stopped'].get('crafter', 0) for w in bw]}"
               + f" hungry {max(w['hungry'] for w in bw)} bare {max(w['bare'] for w in bw)} goods share {r['goods_share']}"
               + f" best over worst pay {max(w['pay_best_over_worst'] for w in bw)} out {out}")


# Designed grids of stage A's follow-ups (id prefix, the settings held, the settings crossed). a2: one or two fast
# woodcutters and high wood use, where stage A's random draw hardly went. a3: the high wood use corner with a tree to
# each woodcutter, after stage B and a2 showed the trees' regrowth, not labour, capping supply.
GRIDS = {
    "a2": ("g", {}, {
        "goods.work.jobs.woodcutter.pct": [10, 20, 30], "goods.work.sources.tree.effort": [750, 1500],
        "goods.work.sources.tree.gives": [2, 3], "goods.items.wood.users": [["crafter", "guard"], ["crafter"]],
        "goods.wear.hoe.lasts": [6, 9, 12], "goods.wear.hoe.takes.wood": [1, 2], "goods.items.wood.price": [3, 4],
        "goods.items.hoe.price": [5, 8]}),
    "a3": ("h", {"goods.work.sources.tree.per": 1, "goods.work.sources.tree.effort": 750, "goods.work.sources.tree.gives": 3,
                 "goods.work.sources.tree.stock": 30, "goods.wear.hoe.lasts": 6, "goods.wear.hoe.takes.wood": 2}, {
        "goods.work.jobs.woodcutter.pct": [10, 15, 20], "goods.work.sources.tree.regrow": [12, 24],
        "goods.items.wood.users": [["crafter", "guard"], ["crafter"]], "goods.items.wood.price": [3, 4],
        "goods.items.hoe.price": [8, 12]}),
}


def grid(which):
    import itertools
    pre, held, crossed = GRIDS[which]
    return [{"id": "base", "point": {}}] + [{"id": f"{pre}{i:04d}", "point": {**ON, **held, **dict(zip(crossed, vals))}}
                                            for i, vals in enumerate(itertools.product(*crossed.values()))]


def main():
    a = sys.argv[1:]

    def get(flag, default=None, many=False):
        if flag not in a:
            return default
        i = a.index(flag)
        if many:
            j = i + 1
            while j < len(a) and not a[j].startswith("--"):
                j += 1
            return a[i + 1:j]
        return a[i + 1]
    if a[:1] == ["points"]:
        for p in points(int(a[1]), int(get("--seed", 4))):
            print(json.dumps(p))
    elif a[:1] == ["run"]:
        left = run(a[1], a[2], int(get("--agents", 25)), int(get("--days", 24)), [int(s) for s in get("--seeds", ["1", "2"], many=True)],
                   int(get("--procs", 3)), float(get("--minutes", 0)), True if "--check" in a else "replay" if "--replay" in a else False,
                   get("--shock"), int(get("--shock-day", 36)))
        raise SystemExit(3 if left else 0)
    elif a[:1] == ["grid"]:
        for p in grid(a[1]):
            print(json.dumps(p))
    elif a[:1] == ["rows"]:
        print("\n".join(rows(json.load(open(a[1]))["table"], a[2] if len(a) > 2 else "")))
    elif a[:1] == ["shocks"]:
        json.dump(shocks(a[1]), sys.stdout, indent=1)
    elif a[:1] == ["score"]:
        table = score(a[1], tuple(get("--skip", [], many=True)))
        if get("--top"):
            print(json.dumps({"id": "base", "point": {}}))
            for r in table[:int(get("--top"))]:
                print(json.dumps({"id": r["id"], "point": r["point"]}))
        else:
            json.dump({"points": len(table), "passing": sum(r["pass"] for r in table),
                       "sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest()[:16], "table": table}, sys.stdout, indent=1)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
