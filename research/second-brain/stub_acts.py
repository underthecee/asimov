"""Rule mind's pick on each captured deliberate view. PYTHONPATH=<engine worktree> python stub_acts.py IN.jsonl OUT.json"""
import json, sys
from asiimov.minds import StubMind, MindRequest
s = StubMind(); out = []
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r["kind"] != "deliberate": continue
    try:
        o = json.loads(s.decide(MindRequest("deliberate", r["agent"], r["tick"], "", "0"*16, r["view"])).raw_output)
        out.append([r["tick"], r["agent"], o.get("action"), o.get("target")])
    except Exception as ex:
        out.append([r["tick"], r["agent"], f"ERR {type(ex).__name__}", None])
json.dump(out, open(sys.argv[2], "w"))
