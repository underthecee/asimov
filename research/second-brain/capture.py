"""Replay a recorded world at its own engine commit and write every mind call as a row:
{kind, tick, agent, attempt, prompt, view, raw_output, model, data}. No model is called; the
replay itself checks each rebuilt prompt against the logged prompt_hash.
Usage: PYTHONPATH=<worktree of the log's engine> python capture.py EVENTS.jsonl OUT.jsonl
"""
import json, sys
from asiimov import minds
from asiimov.events import read_jsonl
from asiimov.replay import replay

def main(log, out):
    events = read_jsonl(log)
    by = {}
    for e in events:
        if e.origin == "mind":
            by[minds.mind_key(e.data.get("filed", e.tick), e.actor, e.data.get("attempt", 0))] = e
    rows = []
    orig = minds.ReplayMind.decide
    def decide(self, req):
        reply = orig(self, req)
        ev = by.get(minds.mind_key(req.tick, req.agent_id, req.attempt))
        rows.append({"kind": req.kind, "tick": req.tick, "agent": req.agent_id, "attempt": req.attempt,
                     "prompt": req.prompt, "view": req.view, "raw_output": reply.raw_output, "model": reply.model,
                     "data": ev.data if ev is not None else None, "finish": reply.finish_reason})
        return reply
    minds.ReplayMind.decide = decide
    err = None
    try:
        replay(events)
    except Exception as ex:  # keep what was captured before a divergence, and say so
        err = f"{type(ex).__name__}: {ex}"
    with open(out, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, default=str) + "\n")
    print(json.dumps({"log": log, "rows": len(rows), "mind_events": len(by), "error": err}))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
