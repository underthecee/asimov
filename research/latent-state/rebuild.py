"""Rebuild every mind call's exact input from a live play world's log, with no model.

    python3 rebuild.py REPO_DIR RUN_DIR OUT.jsonl

The world is run again from genesis with the recorded mind outputs (ReplayMind checks each request's prompt hash
against the record, and the engine checks every event against the log), and each request is written whole: the
prompt, the view, the variants an answer carries (told / hear / owe), and the recorded reply.
"""
import json
import sys
from collections import defaultdict

repo, run_dir, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, repo)

from asiimov import living  # noqa: E402
from asiimov.events import Event  # noqa: E402
from asiimov.minds import ReplayMind  # noqa: E402

lines = [l for l in open(run_dir + "/events.jsonl", "rb").read().split(b"\n") if l.strip()]
events = [Event(**json.loads(l)) for l in lines]
cfg = json.load(open(run_dir + "/run.json"))
genesis = events[0]
pop = genesis.data["population"]
last = events[-1].tick

player = defaultdict(list)
for t, act in cfg["player"]:
    player[t].append(act)


class Capture:
    def __init__(self, inner, f):
        self.inner, self.f, self.n = inner, f, 0
        self.model = getattr(inner, "model", None)

    def decide(self, req):
        ev = self.inner.record.get((req.tick, req.agent_id, req.attempt))
        reply = self.inner.decide(req)
        row = {"tick": req.tick, "agent": req.agent_id, "kind": req.kind, "attempt": req.attempt,
               "prompt_hash": req.prompt_hash, "prompt": req.prompt, "view": req.view,
               "told": req.told, "hear": req.hear, "owe": req.owe,
               "raw_output": reply.raw_output, "model": reply.model, "sampling": reply.sampling,
               "finish_reason": reply.finish_reason, "event": ev.id if ev is not None else None,
               "event_tick": ev.tick if ev is not None else None}
        self.f.write(json.dumps(row) + "\n")
        self.n += 1
        return reply


with open(out_path, "w") as f:
    mind = Capture(ReplayMind([e for e in events if e.origin == "mind"]), f)
    sim = living.LivingSim(genesis.data["seed"], len(pop["agents"]), mind, genesis=pop, expected=events,
                           order=genesis.data["order"])
    while sim.state["tick"] <= last and len(sim.events) < len(events):
        sim.step(list(player.get(sim.state["tick"], [])))
    print("ticks run to", sim.state["tick"], "events", len(sim.events), "of", len(events), "calls", mind.n,
          "unserved", len(mind.inner.record))
