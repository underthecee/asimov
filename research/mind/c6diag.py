"""Check 6 diagnosis (the mind thread, 2026-12-11; $0): replay a paid-run world with the engine that wrote it, capture
the prompt of every answer, and keep those of the replies both graders did not mark as agreeing with the record, so
each can be read against what was in front of the villager. Usage:
python3 c6diag.py CHECKOUT WORLD_DIR PACKETS_JSONL CHECK6_JSON WORLD_CODE ARM SEED OUT"""
import gzip
import json
import sys

co, wdir, packets, check6, code, arm, seed, out = sys.argv[1:9]
sys.path.insert(0, co)
from asiimov import minds  # noqa: E402
from asiimov.events import Event  # noqa: E402
from asiimov.replay import replay  # noqa: E402

na = [x for x in json.load(open(check6))["not_agreed"] if x["arm"] == arm and str(x["seed"]) == seed]
pk = {p["id"]: p for p in map(json.loads, open(packets)) if p["world"] == code}
want = {x["id"]: pk[x["id"]] for x in na if x["id"] in pk}
print("targets", list(want))

seen = []
orig = minds.ReplayMind.decide


def decide(self, req):
    r = orig(self, req)
    if req.kind == "answer":
        seen.append((req.agent_id, req.tick, req.prompt, r.raw_output))
    return r


minds.ReplayMind.decide = decide
with gzip.open(f"{wdir}/events.jsonl.gz", "rt") as f:
    events = [Event(**json.loads(line)) for line in f if line.strip()]
sim = replay(events)
names = {a["id"]: a["name"] for a in sim.state["agents"]}
res = {}
for rid, p in want.items():
    hits = [s for s in seen if names.get(s[0]) == p["villager"] and p["reply"][:40] in s[3]]
    res[rid] = {"packet": p, "prompt": hits[0][2] if hits else None, "tick": hits[0][1] if hits else None, "n": len(hits)}
    print(rid, p["villager"], "found" if hits else "NOT FOUND", len(hits))
json.dump(res, open(out, "w"), indent=1)
