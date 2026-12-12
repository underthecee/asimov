"""Summarize a standing check-1 run folder: per job, lines read, worlds, identical replays, invariant breaches,
errors, and every class with a nonzero count other than lines. Usage: python3 -I c1sum.py <run dir>"""
import json, os, sys
root = sys.argv[1]
tot = {"lines": 0, "worlds": 0, "identical": 0, "inv": 0, "err": 0, "bad": 0}
tools, engines, checkouts = set(), set(), set()
for s in sorted(os.listdir(root)):
    p = os.path.join(root, s)
    if not os.path.isdir(p):
        continue
    for j in sorted(os.listdir(p)):
        sp = os.path.join(p, j, "summary.json")
        if not os.path.exists(sp):
            print(f"{s}/{j}: NO SUMMARY")
            continue
        d = json.load(open(sp))
        tools.add(tuple(sorted(d["tools_sha256"].items())))
        engines.add(d["engine"]); checkouts.add(d["checkout"])
        ws = [json.loads(l) for l in open(os.path.join(p, j, "worlds.jsonl"))]
        lines = sum(c.get("lines", 0) for w in ws for c in w["by_class"].values())
        bad = {}
        for w in ws:
            for k, c in w["by_class"].items():
                for kk, v in c.items():
                    if kk != "lines" and v:
                        bad[f"{k}/{kk}"] = bad.get(f"{k}/{kk}", 0) + v
        ident = sum(w["replay"] == "identical" for w in ws)
        inv = sum(w["invariant_breaches"] for w in ws)
        err = sum(len(w["errors"]) for w in ws)
        tot["lines"] += lines; tot["worlds"] += len(ws); tot["identical"] += ident; tot["inv"] += inv; tot["err"] += err
        tot["bad"] += sum(bad.values())
        print(f"{s + '/' + j:22s} lines {lines:>10,} worlds {len(ws):3d} replays {ident:3d} inv {inv} err {err} bad {sum(bad.values())}"
              + (f"  {bad}" if bad else ""))
print("TOTAL", tot)
print("engines", engines, "checkouts", checkouts)
for t in tools:
    print("tools", dict(t))
