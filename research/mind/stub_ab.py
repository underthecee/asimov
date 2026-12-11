"""mind-wants: the target world (`asiimov.live --sandbox --living`, every villager living) with the stub mind, under
triggers "both" and "wants", same seeds and size, every invariant held each tick; each log saved for count.py.

Usage: python3 research/mind/stub_ab.py OUT SEEDS AGENTS DAYS   (e.g. OUT "1 2 3" 40 3)

The stub is a stand-in that exercises the engine's paths, not a mind (AGENTS.md): these counts show the engine holds
bars 1 and 2 in executed behaviour, not how a real mind uses its turns. That is the paid A/B's.
"""
import json
import os
import sys

from asiimov import live
from asiimov.events import write_jsonl
from asiimov.invariants import Checker
from asiimov.sim import TICKS_PER_DAY


def world(seed, agents, days, triggers, out):
    seen, serve0 = {}, live.serve

    async def serve(runner, *a, **k):
        seen["runner"] = runner
    live.serve = serve
    try:
        live.main(["--out", out, "--no-warm-up", "--agents", str(agents), "--seed", str(seed), "--sandbox", "--living",
                   "--living-triggers", triggers])
    finally:
        live.serve = serve0
    sim = seen["runner"].sim
    check, bad = Checker(sim), []
    while sim.state["tick"] < days * TICKS_PER_DAY:
        bad += check.step([])
    sim.finish()
    write_jsonl(sim.events, os.path.join(out, "ab-events.jsonl"))
    return bad


if __name__ == "__main__":
    out, seeds, agents, days = sys.argv[1], [int(s) for s in sys.argv[2].split()], int(sys.argv[3]), int(sys.argv[4])
    for trig in ("both", "wants"):
        for seed in seeds:
            d = os.path.join(out, f"{trig}-s{seed}")
            os.makedirs(d, exist_ok=False)
            bad = world(seed, agents, days, trig, d)
            print(json.dumps({"world": d, "violations": len(bad), "first": bad[:3]}), flush=True)
