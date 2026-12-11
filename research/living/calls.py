"""living-1's and living-2's weight in calls (Steering 2026-12-10 16:30Z, condition 6: reported, not gated). $0, stub minds.

Each world is `asiimov.live --sandbox`'s (the preset's stakes, read by research/economy1/play/check-sandbox-free.py's
preset_stakes) with no player, run for --days, once without the `living` stake and once with each --arm. Counted from
the log alone: mind calls a villager-day by kind, and the engine's own token count of each turn and dawn prompt.

    python research/living/calls.py --preset /mnt/project-files/research/economy1/play/check-sandbox-free.py
"""
import argparse
import collections
import importlib.util
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from asiimov import persist  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.sim import TICKS_PER_DAY  # noqa: E402

ARMS = {"off": None, "all-self": {"who": 0, "triggers": "self"}, "all-clock": {"who": 0, "triggers": "clock"},
        "5-self": {"who": 5, "triggers": "self"}, "all-both": {"who": 0, "triggers": "both"}}


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--agents", type=int, default=100)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--arms", nargs="+", default=list(ARMS))
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("preset", a.preset)
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    P.load(sys.path[0])
    out = {}
    for arm in a.arms:
        calls, tokens, ticks_with = collections.Counter(), collections.defaultdict(list), 0
        for seed in a.seeds:
            stakes = P.preset_stakes()
            run = persist.start(tempfile.mkdtemp(prefix="calls-"), seed, a.agents, StubMind(), "id", None, 1,
                                mind_kind="stub", **stakes, **({"living": ARMS[arm]} if ARMS[arm] else {}))
            sim = run.sim
            while sim.state["tick"] < a.days * TICKS_PER_DAY:
                sim.step([])
            sim.finish()
            turned = set()
            for e in sim.events:
                if e.kind.startswith("mind_"):
                    calls[e.kind[5:]] += 1
                    if e.kind in ("mind_turn", "mind_dawn"):
                        tokens[e.kind[5:]].append(e.mind["prompt_tokens"])
                        turned.add(e.tick)
            ticks_with += len(turned)
        days = len(a.seeds) * a.agents * a.days
        out[arm] = {"calls_a_villager_day": {k: round(v / days, 2) for k, v in sorted(calls.items())},
                    "all_calls_a_villager_day": round(sum(calls.values()) / days, 2),
                    "ticks_with_a_life_call_pct": round(100 * ticks_with / (len(a.seeds) * a.days * TICKS_PER_DAY), 1),
                    "prompt_tokens": {k: {"p50": pct(v, 0.5), "p95": pct(v, 0.95), "n": len(v)} for k, v in tokens.items()}}
        print(arm, json.dumps(out[arm]), flush=True)


if __name__ == "__main__":
    main()
