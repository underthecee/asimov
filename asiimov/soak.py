"""Long unattended run: a world run through the crash-safe path for weeks of sim time, with every
invariant and both ledgers checked after every tick, then replayed from disk without the mind.

Passes when the run finishes without an exception, no tick has a violation (asiimov/invariants.py),
and replaying events.jsonl from disk reproduces the live final hash. It keeps going past violations
so one run reports all of them (the first 50 are kept in full). Per sim-day it also records wall time,
log growth, snapshot size and peak memory, so a slowdown or a leak shows before it kills a long run,
and a few health numbers (hunger, money, stock) that say whether the world is still a world.

python -m asiimov.soak --agents 100 --days 24 --seed 1 --out runs/soak    # stub, CPU, $0

`--check LOG` reads a finished world at $0, whatever mind ran it (G1's 24-day 8B run, plan/g1-g3-runs-spec.md):
it drives the world from the log's genesis through the engine's own step with the log's recorded replies only
(any unrecorded or mismatched request, and any event that differs from the log, is a divergence), runs the
Checker every tick, then replays the log from disk. It passes with no violation, no divergence, and the run's
final hash (its end event), the check's hash and the disk replay's hash all equal.

python -m asiimov.soak --check runs/g1-8b/events.jsonl    # writes runs/g1-8b/soak-check.json
"""
import argparse
import json
import os
import resource
import sys
import time
from collections import Counter, defaultdict

from . import persist
from .events import read_jsonl
from .invariants import Checker
from .minds import NoisyMind, ReplayMind, StubMind
from .replay import replay
from .sim import ENGINE_VERSION, TICKS_PER_DAY, Sim

KEEP = 50
# Engine 157: the keyed events a day's line counts (civic's granary buys and draws and gifts to the village, market's
# commissions), so a keyed soak shows its keys at work as well as its ledgers balanced; Engine 158 (F-C): and the
# hearth's cold nights (its shelf's buys and draws are store_in and store_out)
KEYED_KINDS = ("store_in", "store_out", "chest_gift", "commission", "cold")


def max_rss_mb() -> int:
    """This process's peak resident memory so far, in MiB. getrusage's ru_maxrss is in bytes on macOS and in KiB on
    Linux (the E156 R0 gate read a macOS soak's "378864" as KiB: it was about 370 MiB)."""
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss // (1024 * 1024) if sys.platform == "darwin" else rss // 1024


def health(sim) -> dict:
    ag = sim.state["agents"]
    return {"hunger_mean": sum(a["needs"]["hunger"] for a in ag) // len(ag),
            "hunger_max_agents": sum(1 for a in ag if a["needs"]["hunger"] >= 1000),
            "coin_total": sum(a["inv"]["coin"] for a in ag),
            "food_held": sum(a["inv"]["food"] for a in ag), "market_food": sim.state["market_food"],
            "broke_and_foodless": sum(1 for a in ag if a["inv"]["coin"] < 3 and a["inv"]["food"] == 0),
            **({"sick_now": len(sim.state["sick"]["ill"]),
                "ever_sick": len(sim.state["sick"]["ill"]) + len(sim.state["sick"]["immune"])}
               if "sick" in sim.state else {}),
            **({"chest": sim.state["chest"], "granary": sim.state["store"]["food"]}  # Engine 157 K1 (civic only)
               if "store" in sim.state else {})}


def keyed(events) -> dict:
    """Engine 157: a stretch of the log's keyed events by kind (KEYED_KINDS), those it holds; {} in an unkeyed world."""
    n = Counter(e.kind for e in events if e.kind in KEYED_KINDS)
    return {k: n[k] for k in KEYED_KINDS if n[k]}


def soak(out: str, seed: int, agents: int, days: int, mind_kind: str = "stub", player: dict | None = None,
         **options) -> dict:
    mind = StubMind() if mind_kind == "stub" else NoisyMind()
    t0 = time.monotonic()
    run = persist.start(out, seed, agents, mind, player=player or {}, days=days, mind_kind=mind_kind, **options)
    sim, checker = run.sim, Checker(run.sim)
    res = {"seed": seed, "agents": agents, "days": days, "mind": mind_kind, "violations": 0,
           "first_violations": [], "per_day": [], "error": None}
    try:
        while sim.state["tick"] < days * TICKS_PER_DAY:
            tick, day_t, n0 = sim.state["tick"], time.monotonic(), len(sim.events)
            for _ in range(TICKS_PER_DAY):
                checker.before(run.player.get(sim.state["tick"], []))
                run.advance(sim.state["tick"] + 1)
                bad = checker.after()
                res["violations"] += len(bad)
                res["first_violations"] += bad[:KEEP - len(res["first_violations"])]
            snap = os.path.join(out, "snapshots", f"{sim.state['tick']:08d}.json")
            res["per_day"].append({"day": tick // TICKS_PER_DAY, "wall_s": round(time.monotonic() - day_t, 2),
                                   "events": len(sim.events) - n0,
                                   "snapshot_kb": os.path.getsize(snap) // 1024 if os.path.exists(snap) else None,
                                   "max_rss_mb": max_rss_mb(),
                                   **health(sim),
                                   **({"keyed": k} if (k := keyed(sim.events[n0:])) else {})})
            print(json.dumps(res["per_day"][-1]), flush=True)
        run.finish()
    except Exception as e:  # an unattended run reports its crash rather than losing the report
        res["error"] = f"{type(e).__name__} at tick {sim.state['tick']}: {e}"
    res["live_hash"] = sim.state_hash()
    res["events"] = len(sim.events)
    res["wall_s"] = round(time.monotonic() - t0, 1)
    if res["error"] is None:
        r0 = time.monotonic()
        try:
            res["replay_hash"] = replay(read_jsonl(os.path.join(out, "events.jsonl"))).state_hash()
        except Exception as e:
            res["replay_hash"], res["error"] = None, f"replay: {type(e).__name__}: {e}"
        res["replay_wall_s"] = round(time.monotonic() - r0, 1)
    res["replay_matches"] = res.get("replay_hash") == res["live_hash"]
    res["ok"] = res["error"] is None and res["violations"] == 0 and res["replay_matches"]
    with open(os.path.join(out, "soak.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


def check(log: str, out: str | None = None) -> dict:
    """Re-drive a finished world from its log with recorded replies only, checking every tick (see the docstring).
    Writes the report to `out` (default: soak-check.json beside the log)."""
    t0 = time.monotonic()
    events = read_jsonl(log)
    genesis, end = events[0], events[-1]
    res = {"log": log, "events": len(events), "violations": 0, "first_violations": [], "per_day": [],
           "error": None, "run_hash": end.data.get("hash") if end.kind == "end" else None}
    if genesis.kind != "genesis" or genesis.data.get("engine") != ENGINE_VERSION:
        res["error"] = f"log was written by engine {genesis.data.get('engine')}, this is engine {ENGINE_VERSION}"
    elif end.kind != "end":
        res["error"] = "log has no end event: the run stopped mid-way"
    sim = None
    if res["error"] is None:
        pop = genesis.data["population"]
        player = defaultdict(list)
        for e in events:
            if e.origin == "player":
                player[e.tick].append({"kind": e.kind, **e.data})
        sim = Sim(genesis.data["seed"], len(pop["agents"]), ReplayMind([e for e in events if e.origin == "mind"]),
                  genesis=pop, expected=events, order=genesis.data["order"])
        checker = Checker(sim)
        try:
            while sim.state["tick"] < end.tick:
                day_t = time.monotonic()
                for _ in range(min(TICKS_PER_DAY, end.tick - sim.state["tick"])):
                    acts = player.get(sim.state["tick"], [])
                    checker.before(acts)
                    sim.step(acts)
                    bad = checker.after()
                    res["violations"] += len(bad)
                    res["first_violations"] += bad[:KEEP - len(res["first_violations"])]
                res["per_day"].append({"day": (sim.state["tick"] - 1) // TICKS_PER_DAY,
                                       "wall_s": round(time.monotonic() - day_t, 2), **health(sim)})
            sim.finish()
            if len(sim.events) != len(events):
                res["error"] = f"the check produced {len(sim.events)} events, the log has {len(events)}"
        except Exception as e:
            res["error"] = f"{type(e).__name__} at tick {sim.state['tick']}: {e}"
    res["check_hash"] = sim.state_hash() if sim is not None and res["error"] is None else None
    res["check_wall_s"] = round(time.monotonic() - t0, 1)
    res["replay_hash"] = None
    if res["error"] is None:
        r0 = time.monotonic()
        try:
            res["replay_hash"] = replay(read_jsonl(log)).state_hash()
        except Exception as e:
            res["error"] = f"replay: {type(e).__name__}: {e}"
        res["replay_wall_s"] = round(time.monotonic() - r0, 1)
    res["hashes_equal"] = res["run_hash"] is not None and res["run_hash"] == res["check_hash"] == res["replay_hash"]
    res["ok"] = res["error"] is None and res["violations"] == 0 and res["hashes_equal"]
    with open(out or os.path.join(os.path.dirname(log) or ".", "soak-check.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", metavar="LOG", help="check a finished world's events.jsonl at $0 (see the docstring)")
    ap.add_argument("--out", help="the run's directory; with --check, the report's path")
    ap.add_argument("--agents", type=int, default=100)
    ap.add_argument("--days", type=int, default=24)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mind", choices=["stub", "noisy"], default="stub")
    ap.add_argument("--fire", action="append", default=[], help="a fire as FAMILY@DAY (repeatable)")
    ap.add_argument("--core-v2", action="store_true")
    ap.add_argument("--talk-declare", action="store_true", help="enable declared acts with --core-v2 (already included in --core-v2)")
    # Engine 157's keys (world.add_flags has their words), on top of --core-v2 or on their own
    ap.add_argument("--civic", action="store_true", help="K1: the chest's endowment, watch pay and the village granary")
    ap.add_argument("--standing", action="store_true", help="K2: kept words heard of, vouching and aid")
    ap.add_argument("--market-commission", action="store_true", help="K3: traders paid a commission a meal, no wage")
    ap.add_argument("--living-aim-trade", action="store_true", help="F3b, with --core-v2: trade intentions end settled")
    # Engine 158's keys (world.add_flags has their words), with --core-v2
    ap.add_argument("--hearth", action="store_true",
                    help="F-C, with --core-v2 --civic: the winter hearth's wood, the village shelf and light_hearth")
    ap.add_argument("--contracts-work", choices=["hirer", "for"], default=None,
                    help="F-B, with --core-v2: a held body's offer may promise coin for work at a plot (a soak holds "
                         "no body, so it makes none: the key's world is started and checked as one)")
    args = ap.parse_args()
    if args.talk_declare and not args.core_v2:
        ap.error("--talk-declare requires --core-v2")
    if args.living_aim_trade and not args.core_v2:
        ap.error("--living-aim-trade requires --core-v2 (its living wants and aim_on)")
    if args.hearth and not (args.core_v2 and args.civic):
        ap.error("--hearth requires --core-v2 --civic (the chest buys its shelf off the goods stall)")
    if args.contracts_work and not args.core_v2:
        ap.error("--contracts-work requires --core-v2 (contracts, with goods work and side work)")
    keys = {k: True for k in ("civic", "standing", "market_commission", "living_aim_trade", "hearth") if getattr(args, k)}
    if args.contracts_work:
        keys["contracts_work"] = args.contracts_work
    if args.check:
        res = check(args.check, args.out)
        print(json.dumps({k: v for k, v in res.items() if k != "per_day"}, indent=1))
        sys.exit(0 if res["ok"] else 1)
    if not args.out:
        ap.error("--out is required")
    player = {}
    for spec in args.fire:
        fam, day = (int(x) for x in spec.split("@"))
        player.setdefault(day * TICKS_PER_DAY + 60, []).append({"kind": "fire", "family": fam})
    options = {}
    if args.core_v2:
        from .live import core_v2_stakes
        options = core_v2_stakes(**keys)
    elif keys:
        from .world import world_options
        options = world_options(keys)
    res = soak(args.out, args.seed, args.agents, args.days, args.mind, player, **options)
    print(json.dumps({k: v for k, v in res.items() if k != "per_day"}, indent=1))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
