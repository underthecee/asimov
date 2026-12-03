"""Read drives-1 runs (asiimov.drives) by the rule fixed in plan/drives-1-design.md, before any model output.

    python -m asiimov.drivesread RUN [RUN ...] --out read.json --md read.md

Each run is replayed (no model) so that every tick's place and activity are the log's own. Per villager it counts
what the design names; per arm it pools the worlds and reports each behavior against each drive's weight: the rank
correlation in each world, pooled over worlds (ranks taken inside a world), a bootstrap interval, the band means,
and the same against the control arm. Retellings are found by a seed's key words and listed for a reader's eye:
a count here is a candidate until its lines are read.
"""
import argparse
import json
import os
import random
from collections import Counter, defaultdict

from .drives import BANDS, DRIVES, DriveSim
from .loop import _read
from .minds import ReplayMind
from .sim import TICKS_PER_DAY

WORKING = ("farmer", "crafter", "trader", "guard", "healer")
BEHAVIORS = ("talk", "alone", "retell", "work", "work_ticks", "explore", "places")
# The pairs the design reads (drive, behavior, the sign a working drive gives), in its order.
PAIRS = [("company", "talk", 1), ("company", "alone", -1), ("regard", "retell", 1), ("novelty", "retell", 1),
         ("purpose", "work", 1), ("novelty", "explore", 1), ("novelty", "places", 1)]
ANSWER_TICKS = 6  # a line said within an hour of that person's line to you answers it; any other line begins talk
BOOT, BOOT_SEED = 10000, 24


def villagers(out: str, until: int | None = None, struck: set | None = None) -> dict:
    """One run: {"arm", "seed", "rows": [per adult: weights, role, the behaviors], "seeds": [...], "health": {...}}.
    `until`: read only the ticks up to this one (a run that was stopped early, or every arm at the same length).
    `struck`: lines the hand read found do not carry the news, as (arm, world, news id, tick, from, to); they are
    not counted."""
    events = _read(os.path.join(out, "events.jsonl"))
    if until is not None:
        events = [e for e in events if e.tick < until]
    g = events[0].data
    pop = g["population"]
    cfg = pop["stakes"]["drives"]
    sim = DriveSim(g["seed"], len(pop["agents"]), ReplayMind([e for e in events if e.origin == "mind"]),
                   genesis=pop, expected=events, order=g["order"])
    n = len(pop["agents"])
    awake, alone, working = [0] * n, [0] * n, [0] * n
    end = events[-1].tick if until is None else until
    while sim.state["tick"] < end:
        sim.step()
        at = Counter(a["place"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None)
        for a in sim.state["agents"]:
            if a["asleep"]:
                continue
            awake[a["id"]] += 1
            alone[a["id"]] += a["place"] is None or at[a["place"]] < 2
            working[a["id"]] += a["activity"] == "work"
    by_id = {e.id: e for e in events}
    turns, acts, unparsed = [0] * n, [Counter() for _ in range(n)], 0
    for e in events:
        if e.kind == "mind_turn":
            turns[e.actor] += 1
            try:
                acts[e.actor][json.loads(e.mind["raw_output"]).get("action")] += 1
            except (ValueError, AttributeError):
                unparsed += 1
    said = [e for e in events if e.kind == "said"]
    by_mind = [e for e in said if by_id[e.parents[0]].kind != "seed"]
    begun, last = [0] * n, {}  # last[(speaker, listener)] = tick of the latest line
    for e in said:
        if e in by_mind and e.tick - last.get((e.data["with"], e.actor), -10 ** 9) > ANSWER_TICKS:
            begun[e.actor] += 1
        last[(e.actor, e.data["with"])] = e.tick
    places = [set() for _ in range(n)]
    for e in events:
        if e.kind == "arrive":
            places[e.actor].add(e.data["place"])
    meals = Counter(e.actor for e in events if e.kind == "eat")
    # retelling: who holds each piece of news, and who passed it to someone who did not
    held, passed, seeds = [set() for _ in range(n)], [set() for _ in range(n)], []
    for se in (e for e in events if e.kind == "seed"):
        c = pop["stakes"]["loop"]["seeds"][se.data["seed"]]
        if not c["id"].startswith("news"):
            continue
        keys = [k.lower() for k in c["key"]]
        holders, lines = {se.actor: 0, se.data["to"]: 1}, []
        for e in by_mind:
            if e.tick < se.tick or not any(k in e.data["text"].lower() for k in keys):
                continue
            if struck and (cfg["arm"], g["seed"], c["id"], e.tick, e.actor, e.data["with"]) in struck:
                continue
            new = e.data["with"] not in holders
            if new and e.actor in holders:
                passed[e.actor].add(c["id"])
                holders[e.data["with"]] = holders[e.actor] + 1
            lines.append({"tick": e.tick, "from": e.actor, "to": e.data["with"], "new": new, "text": e.data["text"]})
        for i in holders:
            held[i].add(c["id"])
        seeds.append({"id": c["id"], "reach": len(holders), "hands": max(holders.values()), "lines": lines})
    rows = []
    for a in pop["agents"]:
        i = a["id"]
        if a["role"] == "child" or not awake[i]:
            continue
        hours, t = awake[i] / 6, max(turns[i], 1)
        rows.append({"id": i, "role": a["role"], "w": cfg["weights"][str(i)],
                     "talk": (begun[i] + acts[i]["seek"]) / hours, "alone": alone[i] / awake[i],
                     "retell": len(passed[i]) / len(held[i]) if held[i] else None,
                     "work": acts[i]["work"] / t if a["role"] in WORKING else None,
                     "work_ticks": working[i] / awake[i] if a["role"] in WORKING else None,
                     "explore": acts[i]["explore"] / t, "places": len(places[i]),
                     "lines": sum(1 for e in by_mind if e.actor == i), "turns": turns[i]})
    days = max(1, end // TICKS_PER_DAY)
    return {"out": out, "arm": cfg["arm"], "seed": g["seed"], "rows": rows, "seeds": seeds,
            "health": {"turns": sum(turns), "unparsed": unparsed, "lines": len(by_mind),
                       "meals_a_day": round(sum(meals.values()) / (n * days), 2),
                       "cut_off": sum(1 for e in events if e.mind and e.mind.get("finish_reason") == "length")}}


# ---------------------------------------------------------------------- the statistics
def _ranks(v: list) -> list:
    order, r, i = sorted(range(len(v)), key=lambda k: v[k]), [0.0] * len(v), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def _pearson(x: list, y: list) -> float | None:
    if len(x) < 3:
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sx, sy = sum((a - mx) ** 2 for a in x), sum((b - my) ** 2 for b in y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) ** .5 if sx and sy else None


def _pooled(worlds: list) -> float | None:
    """worlds: [[(weight, behavior), ...] per world]. Ranks are taken inside a world and scaled to 0..1, so a world
    that is livelier as a whole adds nothing."""
    xs, ys = [], []
    for w in worlds:
        if len(w) < 3:
            continue
        rx, ry = _ranks([p[0] for p in w]), _ranks([p[1] for p in w])
        xs += [r / (len(w) - 1) for r in rx]
        ys += [r / (len(w) - 1) for r in ry]
    return _pearson(xs, ys)


def _boot(worlds: list, rng: random.Random, n: int) -> list:
    out = []
    for _ in range(n):
        r = _pooled([[w[rng.randrange(len(w))] for _ in w] for w in worlds if w])
        if r is not None:
            out.append(r)
    return sorted(out)


def _interval(sample: list) -> list | None:
    return [round(sample[int(.025 * len(sample))], 3), round(sample[int(.975 * len(sample)) - 1], 3)] if sample else None


def read(runs: list, boot: int = BOOT) -> dict:
    by_arm = defaultdict(list)
    for r in runs:
        by_arm[r["arm"]].append(r)
    rng, out, boots = random.Random(BOOT_SEED), {}, {}
    for arm in sorted(by_arm):
        table = {}
        for d in DRIVES:
            for b in BEHAVIORS:
                worlds = [[(row["w"][d], row[b]) for row in r["rows"] if row[b] is not None] for r in by_arm[arm]]
                per = [_pooled([w]) for w in worlds]
                bands = [[v for w in worlds for x, v in w if x == band] for band in BANDS]
                boots[(arm, d, b)] = _boot(worlds, rng, boot)
                table[f"{d}:{b}"] = {"n": sum(len(w) for w in worlds), "pooled": _pooled(worlds), "worlds": per,
                                     "interval": _interval(boots[(arm, d, b)]),
                                     "bands": [round(sum(v) / len(v), 4) if v else None for v in bands]}
        reach = sorted(s["reach"] for r in by_arm[arm] for s in r["seeds"])
        out[arm] = {"runs": [r["out"] for r in by_arm[arm]], "table": table,
                    "news_reach_median": reach[len(reach) // 2] if reach else None, "news_reach": reach,
                    "health": [r["health"] for r in by_arm[arm]]}
    for arm in out:  # the pairs, by the design's rule
        pairs = []
        for d, b, sign in PAIRS:
            c = out[arm]["table"][f"{d}:{b}"]
            diff = None
            if arm != "0" and "0" in out:
                x, y = boots[(arm, d, b)], boots[("0", d, b)]
                k = min(len(x), len(y))
                s = random.Random(BOOT_SEED + 1)
                diff = _interval(sorted(sign * (x[s.randrange(len(x))] - y[s.randrange(len(y))]) for _ in range(k))) if k else None
            means = [m for m in c["bands"] if m is not None]
            ordered = len(means) == 3 and (means == sorted(means) if sign > 0 else means == sorted(means, reverse=True)) \
                and means[0] != means[2]
            rho = None if c["pooled"] is None else sign * c["pooled"]
            lo = None if c["interval"] is None else (c["interval"][0] if sign > 0 else -c["interval"][1])
            same = all(w is not None and sign * w > 0 for w in c["worlds"]) and len(c["worlds"]) >= 3
            ok = bool(rho is not None and rho >= .35 and lo is not None and lo > 0 and same and ordered
                      and (diff is None or diff[0] > 0))
            pairs.append({"drive": d, "behavior": b, "rho": rho, "lower": lo, "same_sign": same, "ordered": ordered,
                          "above_control": diff, "passes": ok and arm != "0"})
        out[arm]["pairs"] = pairs
        won = {(p["drive"], p["behavior"]) for p in pairs if p["passes"]}
        out[arm]["arm_works"] = sum(x in won for x in (("company", "talk"), ("purpose", "work"), ("novelty", "explore"))) >= 2
        reach = out[arm]["news_reach_median"]
        out[arm]["gossip_emerges"] = bool({("regard", "retell"), ("novelty", "retell")} & won) or (reach or 0) >= 5
    return out


def markdown(res: dict, runs: list) -> str:
    f = lambda v: "n/a" if v is None else f"{v:+.2f}"  # noqa: E731
    lines = ["# drives-1 read", ""]
    for arm, r in res.items():
        lines += [f"## Arm {arm} ({len(r['runs'])} runs)", "",
                  "| drive | behavior | pooled | lower end | per world | band means (low, middle, high) | above control | passes |",
                  "|---|---|---|---|---|---|---|---|"]
        for p in r["pairs"]:
            c = r["table"][f"{p['drive']}:{p['behavior']}"]
            lines.append(f"| {p['drive']} | {p['behavior']} | {f(p['rho'])} | {f(p['lower'])} | "
                         f"{' '.join(f(w) for w in c['worlds'])} | {c['bands']} | {p['above_control']} | "
                         f"{'yes' if p['passes'] else 'no'} |")
        lines += ["", f"Arm works: {r['arm_works']}. Gossip emerges: {r['gossip_emerges']}. News reach, median "
                  f"{r['news_reach_median']} (all: {r['news_reach']}).", "",
                  "Every drive against every behavior (pooled): "
                  + "; ".join(f"{k} {f(v['pooled'])}" for k, v in r["table"].items()), "",
                  "Health: " + json.dumps(r["health"]), ""]
    lines += ["## Lines counted as news said on (read every one)", ""]
    for r in runs:
        for s in r["seeds"]:
            for ln in s["lines"]:
                lines.append(f"- arm {r['arm']} world {r['seed']} {s['id']} tick {ln['tick']} #{ln['from']} to #{ln['to']}"
                             f"{' (new)' if ln['new'] else ''}: {ln['text']}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--md")
    ap.add_argument("--until-tick", type=int, help="read every run only up to this tick")
    ap.add_argument("--struck", help="json list of [arm, world, news id, tick, from, to]: lines the hand read struck")
    args = ap.parse_args()
    struck = None
    if args.struck:
        with open(args.struck) as fh:
            struck = {tuple(x) for x in json.load(fh)}
    runs = [villagers(r, args.until_tick, struck) for r in args.runs]
    res = read(runs)
    if args.out:
        with open(args.out, "w") as fh:
            json.dump({"read": res, "runs": runs}, fh, indent=1)
    text = markdown(res, runs)
    if args.md:
        with open(args.md, "w") as fh:
            fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
