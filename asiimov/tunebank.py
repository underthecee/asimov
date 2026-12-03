"""tune-1: a fixed bank of real turn situations, rebuilt from loop-world logs (plan/tune-1-design.md).

A run's log holds prompt hashes, not prompts; replaying it with a mind that records each request gives back every
turn prompt exactly (the replay refuses a prompt whose hash differs). A bank row is one turn in which someone was
here and awake, so speaking was open: the prompt, the reply schema, and what the villager did that night.

    python -m asiimov.tunebank build --train RUN RUN --test RUN --out DIR
"""
import argparse
import hashlib
import json
import os

from .drives import DriveSim
from .loop import _read, turn_schema
from .minds import ReplayMind


class _Recorder(ReplayMind):
    def __init__(self, mind_events: list):
        super().__init__(mind_events)
        self.turns = []

    def decide(self, req):
        reply = super().decide(req)
        if req.kind == "turn":
            self.turns.append((req, reply))
        return reply


def situations(out: str) -> list:
    """Every turn of one run in which someone was here and awake, as bank rows."""
    events = _read(os.path.join(out, "events.jsonl"))
    g = events[0].data
    pop = g["population"]
    by_key = {(e.tick, e.actor): e for e in events if e.kind == "mind_turn"}
    mind = _Recorder([e for e in events if e.origin == "mind"])
    sim = DriveSim(g["seed"], len(pop["agents"]), mind, genesis=pop, expected=events, order=g["order"])
    sim.run_until(events[-1].tick)
    rows = []
    for req, _ in mind.turns:
        if not req.view["say_to"]:
            continue
        schema = turn_schema(req.view)
        acts = sorted({a for alt in schema["anyOf"] for a in alt["properties"]["action"]["enum"]})
        try:
            did = json.loads(by_key[(req.tick, req.agent_id)].mind["raw_output"])
        except (KeyError, ValueError):
            continue
        rows.append({"id": f"{g['seed']}:{req.tick}:{req.agent_id}", "world": g["seed"], "tick": req.tick,
                     "agent": req.agent_id, "prompt": req.prompt, "schema": schema, "acts": acts,
                     "did": {"speaks": bool(did.get("say")), "action": did.get("action")}})
    return rows


def pick(rows: list, n: int, per_agent: int) -> list:
    """`n` rows in a keyed order (not the log's), at most `per_agent` from one villager of one world."""
    rows = sorted(rows, key=lambda r: hashlib.sha256(("tune-1:" + r["id"]).encode()).hexdigest())
    taken, seen = [], {}
    for r in rows:
        k = (r["world"], r["agent"])
        if seen.get(k, 0) < per_agent:
            seen[k] = seen.get(k, 0) + 1
            taken.append(r)
        if len(taken) == n:
            break
    return taken


def build(train: list, test: list, out: str, n_train: int = 300, n_test: int = 200) -> dict:
    os.makedirs(out, exist_ok=True)
    info = {}
    for name, runs, n, cap in (("train", train, n_train, 8), ("test", test, n_test, 10)):
        rows = pick([r for run in runs for r in situations(run)], n, cap)
        with open(os.path.join(out, name + ".jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
        info[name] = {"rows": len(rows), "worlds": sorted({r["world"] for r in rows}),
                      "villagers": len({(r["world"], r["agent"]) for r in rows}),
                      "spoke_that_night": sum(r["did"]["speaks"] for r in rows),
                      "worked_that_night": sum(r["did"]["action"] == "work" for r in rows),
                      "work_open": sum("work" in r["acts"] for r in rows)}
    with open(os.path.join(out, "bank.json"), "w") as f:
        json.dump({"train_runs": [os.path.basename(os.path.normpath(r)) for r in train],
                   "test_runs": [os.path.basename(os.path.normpath(r)) for r in test], **info}, f, indent=1)
    return info


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--train", nargs="+", required=True)
    b.add_argument("--test", nargs="+", required=True)
    b.add_argument("--out", required=True)
    args = ap.parse_args()
    print(json.dumps(build(args.train, args.test, args.out)))


if __name__ == "__main__":
    main()
