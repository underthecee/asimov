"""Replay a live play log (no end event) up to tick T with recorded mind outputs, capturing every prompt.
Usage: PYTHONPATH=<checkout at the log's commit> python capture.py EVENTS.jsonl T OUT.jsonl"""
import json, sys
from collections import defaultdict
from asiimov.events import Event
from asiimov import minds as M
from asiimov.sim import Sim

path, until, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
raw = [json.loads(l) for l in open(path)]
events = [Event(**{k: r[k] for k in ("id", "tick", "kind", "actor", "origin", "parents", "data")}, mind=r.get("mind")) for r in raw]
events = [e for e in events if e.tick <= until]
genesis = events[0]
pop = genesis.data["population"]
mind_events = [e for e in events if e.origin == "mind"]
player = defaultdict(list)
for e in events:
    if e.origin == "player":
        player[e.tick].append({"kind": e.kind, **e.data})
fo = open(out, "w")
class Capture(M.ReplayMind):
    def decide(self, req):
        ev = self.record.get(M.mind_key(req.tick, req.agent_id, req.attempt))
        r = super().decide(req)
        fo.write(json.dumps({"tick": req.tick, "agent": req.agent_id, "kind": req.kind, "attempt": req.attempt,
                             "prompt": req.prompt, "view": req.view, "out": ev.mind.get("raw_output") if ev else None,
                             "event": ev.id if ev else None}) + "\n")
        return r
sim = Sim(genesis.data["seed"], len(pop["agents"]), Capture(mind_events), genesis=pop, expected=events,
          order=genesis.data["order"])
try:
    sim.run_until(until, player)
    print("replayed to", until, "events", len(sim.events))
except Exception as ex:
    print("STOPPED:", type(ex).__name__, str(ex)[:500], "at events", len(sim.events))
fo.close()
