"""Ceiling for a second brain: ask the big model the same logged `deliberate` prompt again with fresh seeds and see
how often it picks the same action. Uses the repo's own client (asiimov.llm.LLMMind) so the request is the world's.
Usage: PYTHONPATH=<repo> python reask.py DATA_DIR OUT.jsonl N MODEL SEEDS... (key in OPENROUTER_API_KEY)
"""
import json, sys, os, glob, random
from concurrent.futures import ThreadPoolExecutor
from asiimov.llm import LLMMind
from asiimov.minds import MindRequest
from asiimov.memory import prompt_hash

data, out, n, model = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
seeds = [int(s) for s in sys.argv[5:]]
want = os.environ.get("RUNS", "r73-s18,r78-s18,r80-s18,r81-s18").split(",")
rows = []
for run in want:
    for l in open(f"{data}/{run}.jsonl"):
        r = json.loads(l)
        if r["kind"] != "deliberate": continue
        try: o = json.loads(r["raw_output"])
        except Exception: continue
        if o.get("action") not in r["view"].get("offer", []): continue
        rows.append((run, r, o))
random.Random(0).shuffle(rows)
seen, pick = set(), []
for run, r, o in rows:  # one row per distinct prompt
    h = prompt_hash(r["prompt"])
    if h in seen: continue
    seen.add(h); pick.append((run, r, o))
    if len(pick) == n: break
mind = LLMMind("https://openrouter.ai/api", model, api_key=os.environ["OPENROUTER_API_KEY"], retries=2, timeout=90)
mind.server = {"reasoning": {"enabled": False}}
if model == "qwen/qwen3-32b":
    mind.server["provider"] = {"only": ["deepinfra"], "allow_fallbacks": False}

def ask(job):
    (run, r, o), seed = job
    req = MindRequest("deliberate", r["agent"], r["tick"], r["prompt"], prompt_hash(r["prompt"]), r["view"], seed=seed)
    try:
        rep = mind.decide(req); raw, fin = rep.raw_output, rep.finish_reason
    except Exception as ex:
        raw, fin = "", f"error {type(ex).__name__}: {str(ex)[:150]}"
    return {"run": run, "tick": r["tick"], "agent": r["agent"], "hash": req.prompt_hash, "seed": seed, "model": model,
            "logged": {"action": o.get("action"), "target": o.get("target")}, "raw_output": raw, "finish": fin}

jobs = [(p, s) for p in pick for s in seeds]
with ThreadPoolExecutor(8) as ex, open(out, "w") as f:
    for res in ex.map(ask, jobs):
        f.write(json.dumps(res) + "\n"); f.flush()
pt = sum(c.get("prompt_tokens") or 0 for c in mind.calls); ct = sum(c.get("completion_tokens") or 0 for c in mind.calls)
lat = sorted(c["latency_s"] for c in mind.calls)
print(json.dumps({"calls": len(mind.calls), "prompt_tokens": pt, "completion_tokens": ct,
                  "latency_p50": lat[len(lat)//2] if lat else None, "latency_p95": lat[int(len(lat)*.95)] if lat else None}))
