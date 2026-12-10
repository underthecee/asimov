"""Second pass over the grades: a judgement whose JSON was cut off by the token limit.

    python3 repair.py STREAMS.json GRADES_DIR

pair: the pick is the first field, so it is read from the cut-off text that was kept (no new call).
seq:  asked again with more room; entries are matched to lines by their "n".
"""
import json
import os
import re
import sys

import api
import grade

S = json.load(open(sys.argv[1]))
d = sys.argv[2]
gp = [json.loads(x) for x in open(os.path.join(d, "grades_pair.jsonl"))]
fixed = 0
for g in gp:
    if g["won"] is None and isinstance(g.get("error"), str):
        m = re.search(r'"pick"\s*:\s*"(A|B|same)"', g["error"])
        if m:
            pick = m.group(1)
            g["pick"], g["cut_off"] = pick, True
            g["won"] = "same" if pick == "same" else (g["y"] if (pick == "A") == g["flip"] else g["x"])
            fixed += 1
with open(os.path.join(d, "grades_pair.jsonl"), "w") as f:
    for g in gp:
        f.write(json.dumps(g, ensure_ascii=False) + "\n")
print("pair picks read from cut-off text:", fixed, "still without a pick:", sum(1 for g in gp if g["won"] is None))

gs = [json.loads(x) for x in open(os.path.join(d, "grades_seq.jsonl"))]
again = 0
for i, g in enumerate(gs):
    if "lines" in g and len(g["lines"]) == g["n"]:
        continue
    s = S[g["key"]]
    if "lines" not in g:
        r = grade.ask("grade:seq", grade.SEQ.format(facts=s["facts"], text=s["text"]), False, 500 + 70 * g["n"])
        again += 1
    else:
        r = g
    by_n = {l.get("n"): l for l in r.get("lines", []) if isinstance(l, dict)}
    if all(n in by_n for n in range(1, g["n"] + 1)):
        r["lines"] = [by_n[n] for n in range(1, g["n"] + 1)]
        gs[i] = {"key": g["key"], "arm": g["arm"], "seed": g["seed"], "agent": g["agent"], "n": g["n"], "second_pass": True,
                 **{k: v for k, v in r.items() if k not in ("key", "arm", "seed", "agent", "n", "error")}}
with open(os.path.join(d, "grades_seq.jsonl"), "w") as f:
    for g in gs:
        f.write(json.dumps(g, ensure_ascii=False) + "\n")
print("seq asked again:", again, "still bad:", sum(1 for g in gs if "lines" not in g or len(g["lines"]) != g["n"]))
print("spend so far", api.spent()["usd"])
