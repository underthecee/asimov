"""Phase 4 step 1 (the contracts key `cause`), $0: one stub world with every contracts key of the target world, the
living stake under TRIGGERS (or none) and the key on or off, run with the invariants every tick; prints one JSON row:
the promises put to villagers, the decisions by cause and keep, the breaches by why and cause, and the violations.
Usage: python3 p4_counts.py CHECKOUT SEED AGENTS DAYS TRIGGERS(wants|both|none) CAUSE(1|0)"""
import sys, json, collections, tempfile
sys.path.insert(0, sys.argv[1])
from asiimov import persist, minds, sim as S
from asiimov.invariants import Checker
seed, agents, days, triggers, cause = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6] == "1"
out = tempfile.mkdtemp(prefix="p4c-")
kw = dict(talk={"consent": "private", "typed": 1}, hold=True, relay=True, voice=True, contracts=True,
          come=True, propose=True, vows=True, between=True, plans=True, plans_mine=True, cause=cause)
if triggers != "none":
    kw["living"] = {"who": 0, "triggers": triggers}
run = persist.start(out, seed, agents, minds.StubMind(), "id", None, 1, mind_kind="stub", **kw)
sim = run.sim
ck = Checker(sim)
bad = []
while sim.state["tick"] < days * S.TICKS_PER_DAY:
    bad += ck.step([])
ev = sim.events
k = collections.Counter(e.kind for e in ev)
res = [e for e in ev if e.kind == "resolved"]
row = {"seed": seed, "triggers": triggers, "cause": cause, "events": len(ev), "contracts": k["contract"],
       "weighed": k["weighed"], "deciding": k["deciding"],
       "resolved": dict(collections.Counter(f"{e.data['cause']}:{e.data['keeps']}" for e in res)),
       "kept": k["kept"], "breach": dict(collections.Counter(f"{e.data['why']}:{e.data.get('cause', '-')}" for e in ev if e.kind == "breach")),
       "mended": k["mended"], "violations": len(bad), "bad": bad[:3]}
print(json.dumps(row))
