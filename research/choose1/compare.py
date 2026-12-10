"""choose-1: compare a rule world and a minds-choose world on whom goods are sought from and what follows.

python research/choose1/compare.py RULE_DIR CHOOSE_DIR
For every errand aimed at a person (trade_due with `to`), the buyer's affinity to that person at the last
snapshot before it, against the mean affinity to every maker of that good outside its family (what a pick that
ignores feelings would get). Plus acts, outcomes and failed buys.
"""
import collections, glob, json, os, sys

def load(d):
    ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
    snaps = sorted((json.load(open(p)) for p in glob.glob(os.path.join(d, "snapshots", "*.json"))), key=lambda s: s["tick"])
    return ev, snaps

def report(d):
    ev, snaps = load(d)
    pop = ev[0]["data"]["population"]
    role = {a["id"]: a["role"] for a in pop["agents"]}
    fam = {a["id"]: a["family"] for a in pop["agents"]}
    def aff(tick, a, b):
        s = [x for x in snaps if x["tick"] <= tick]
        r = s[-1]["state"]["agents"][a]["relationships"].get(str(b)) if s else None
        return r["affinity"] if r else 0
    gap, n, liked, disliked = [], 0, 0, 0
    for e in ev:
        if e["kind"] != "trade_due" or e["data"].get("to") is None:
            continue
        a, b, need = e["actor"], e["data"]["to"], e["data"]["need"]
        if role[b] != need:
            continue  # a family ask, not a maker pick
        cands = [o for o in role if role[o] == need and fam[o] != fam[a] and o != a]
        mine, base = aff(e["tick"], a, b), sum(aff(e["tick"], a, o) for o in cands) / len(cands)
        gap.append(mine - base); n += 1
        liked += mine >= 150; disliked += mine < 0
    rec = collections.Counter((e["data"]["action"], e["data"]["why"]) for e in ev if e["kind"] == "receipt"
                              and e["data"]["action"] in ("trade", "haggle", "barter", "kin_good", "kin_food", "stall_buy"))
    out = {"maker picks": n, "mean affinity gap (picked - all makers)": round(sum(gap) / max(1, n), 1),
           "picked liked (>=150)": liked, "picked disliked (<0)": disliked,
           "failed buys": {k[1]: v for k, v in rec.items() if k[1] in ("no coin", "none to sell", "refused", "kin refused")},
           "receipts": {f"{k[0]}:{k[1]}": v for k, v in rec.items()}, "mind calls": sum(e["origin"] == "mind" for e in ev),
           "finish": dict(collections.Counter(e["mind"]["finish_reason"] for e in ev if e["origin"] == "mind"))}
    return out

for d in sys.argv[1:]:
    print(d); print(json.dumps(report(d), indent=1))
