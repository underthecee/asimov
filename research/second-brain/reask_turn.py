"""Ceiling on the living harness's turns: ask the big model the same logged `turn` prompt again with fresh seeds.
Usage: PYTHONPATH=<harness worktree> python reask_turn.py TIER1_DIR OUT.jsonl N SEEDS...   (OPENROUTER_API_KEY)"""
import json, sys, os, glob, gzip, random
from concurrent.futures import ThreadPoolExecutor
from asiimov import living
from asiimov.minds import MindRequest

root, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3]); seeds = [int(s) for s in sys.argv[4:]]
rows = []
for d in sorted(glob.glob(root + "/*-s18/")):
    for l in gzip.open(d + "calls.jsonl.gz", "rt"):
        r = json.loads(l)
        if r["kind"] == "turn": rows.append((d.rstrip("/").split("/")[-1], r))
random.Random(0).shuffle(rows)
seen, pick = set(), []
for run, r in rows:
    if r["prompt_hash"] in seen: continue
    seen.add(r["prompt_hash"]); pick.append((run, r))
    if len(pick) == n: break
mind = living.LifeMind("https://openrouter.ai/api", "qwen/qwen3-32b", temperature=0.7, api_key=os.environ["OPENROUTER_API_KEY"], retries=2, timeout=90)
mind.server = {"reasoning": {"enabled": False}, "usage": {"include": True}, "provider": {"only": ["deepinfra"], "allow_fallbacks": False}}
cost = []
def ask(job):
    (run, r), seed = job
    req = MindRequest("turn", r["agent"], r["tick"], r["prompt"], r["prompt_hash"], r["view"], seed=seed, attempt=r.get("attempt", 0))
    try:
        rep = mind.decide(req); raw, fin = rep.raw_output, rep.finish_reason
    except Exception as ex:
        raw, fin = "", f"error {type(ex).__name__}: {str(ex)[:150]}"
    return {"run": run, "tick": r["tick"], "agent": r["agent"], "hash": r["prompt_hash"], "seed": seed, "logged": r["raw_output"], "raw_output": raw, "finish": fin}
with ThreadPoolExecutor(8) as ex, open(out, "w") as f:
    for res in ex.map(ask, [(p, s) for p in pick for s in seeds]):
        f.write(json.dumps(res) + "\n"); f.flush()
pt = sum(c.get("prompt_tokens") or 0 for c in mind.calls); ct = sum(c.get("completion_tokens") or 0 for c in mind.calls)
print(json.dumps({"calls": len(mind.calls), "prompt_tokens": pt, "completion_tokens": ct, "usd": pt * 0.08e-6 + ct * 0.28e-6}))
