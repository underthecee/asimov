"""Trace each player line in a play log to every event descended from it (by parents), within a window."""
import json, sys, collections
run = sys.argv[1]
only = sys.argv[2] if len(sys.argv) > 2 else None
ev = [json.loads(l) for l in open(f"{run}/events.jsonl")]
g = ev[0]; pop = g["data"]["population"]
names = {a["id"]: a["name"] for a in pop["agents"]}
TPD = 144
hm = lambda t: f"D{t // TPD + 1} {(t % TPD) * 10 // 60:02d}:{(t % TPD) * 10 % 60:02d}"
nm = lambda i: names.get(i, str(i))
kids = collections.defaultdict(list)
for e in ev:
    for p in e["parents"]:
        kids[p].append(e["id"])
held = set()
for e in ev:
    if e["kind"] == "possess": held.add(e["data"]["agent"])
def desc(root, depth=4):
    out, front, seen = [], [root], {root}
    for _ in range(depth):
        nxt = []
        for f in front:
            for k in kids.get(f, []):
                if k not in seen:
                    seen.add(k); nxt.append(k); out.append(k)
        front = nxt
    return sorted(out)
def short(e):
    d = e["data"]; k = e["kind"]
    if e["origin"] == "mind":
        ro = (e.get("mind") or {}).get("raw_output", "")
        return f"{k} by {nm(e['actor'])}: {ro[:400]}"
    return f"{k} {nm(e['actor'])} {json.dumps(d)[:300]}"
for e in ev:
    if e["kind"] == "said" and e["actor"] in held:
        text = e["data"].get("text")
        if only and only.lower() not in text.lower(): continue
        print(f"\n=== {hm(e['tick'])} [{e['id']}] {nm(e['actor'])} -> {nm(e['data'].get('with'))}: {text!r}")
        for i in desc(e["id"]):
            x = ev[i]
            if x["kind"] in ("moved", "arrive", "activity"): continue
            print(f"   {hm(x['tick'])} [{x['id']}<-{x['parents']}] {short(x)}")
