"""Read Laya's turn predictions (pod preds.jsonl) against the log and the 32B re-asks.
Usage: python laya_turn_read.py PREDS.jsonl EVAL_ROWS.jsonl REASK_TURN.jsonl OUT.json"""
import json, sys, collections
import numpy as np
P = {tuple(r["id"]): r for r in map(json.loads, open(sys.argv[1]))}
E = {tuple(r["id"]): r for r in map(json.loads, open(sys.argv[2]))}
ks = [k for k in P if k in E]
quiet = np.array([P[k]["answers"]["speak"]["probabilities"]["quiet"] for k in ks])
pa = np.array([P[k]["answers"]["act"]["choice"] for k in ks]); ca = np.array([max(P[k]["answers"]["act"]["probabilities"].values()) for k in ks])
ys = np.array([E[k]["expected"]["speak"] == "talk" for k in ks]); ya = np.array([E[k]["expected"]["act"] for k in ks])
extra = np.array([E[k].get("extra", False) for k in ks])
out = {"n": len(ks), "speak_or_not": float(((quiet < 0.5) == ys).mean()), "action_all": float((pa == ya).mean()),
       "action_on_silent_turns": float((pa[~ys] == ya[~ys]).mean())}
conf = quiet * ca; order = np.argsort(-conf); good = (~ys) & (pa == ya); plain = good & ~extra
out["if_brain_takes_top_share"] = {str(s): {"same_silent_action": round(float(good[order[:int(len(ks) * s)]].mean()), 3),
                                            "and_no_note_or_wait": round(float(plain[order[:int(len(ks) * s)]].mean()), 3),
                                            "mind_spoke": round(float(ys[order[:int(len(ks) * s)]].mean()), 3)} for s in (0.1, 0.2, 0.3, 0.4, 0.5)}
def parse(s):
    try: o = json.loads(s) if isinstance(s, str) else s
    except Exception: return None
    return (bool((o.get("say") or "").strip()), o.get("action")) if isinstance(o, dict) and o.get("action") else None
g = collections.defaultdict(dict)
for l in open(sys.argv[3]):
    r = json.loads(l); g[(r["run"], r["tick"], r["agent"])][r["seed"]] = parse(r["raw_output"])
idx = {k: i for i, k in enumerate(ks)}
kk = [k for k, v in g.items() if len(v) == 2 and all(v.values()) and k in idx]
a = [[g[k][s] for k in kk] for s in sorted(next(iter(g.values())))]
ii = [idx[k] for k in kk]
out["on_reasked"] = {"n": len(kk),
    "laya_action_vs_reask": float(np.mean([pa[i] == x[j][1] for x in a for j, i in enumerate(ii)])),
    "32b_action_reask_vs_reask": float(np.mean([a[0][j][1] == a[1][j][1] for j in range(len(kk))])),
    "laya_speak_vs_reask": float(np.mean([(quiet[i] < 0.5) == x[j][0] for x in a for j, i in enumerate(ii)])),
    "32b_speak_reask_vs_reask": float(np.mean([a[0][j][0] == a[1][j][0] for j in range(len(kk))]))}
# on the turns where Laya is surest of a silent act: does 32B, asked again, also stay silent and pick it?
sub = sorted(range(len(kk)), key=lambda j: -conf[ii[j]])
for name, sel in (("top_quarter", sub[:len(kk) // 4]), ("top_half", sub[:len(kk) // 2])):
    out["on_reasked"][name] = {
        "laya_silent_act_vs_reask": round(float(np.mean([(not x[j][0]) and x[j][1] == pa[ii[j]] for x in a for j in sel])), 3),
        "32b_reask_vs_reask_silent_and_same_act": round(float(np.mean([(not a[0][j][0]) and (not a[1][j][0]) and a[0][j][1] == a[1][j][1] for j in sel])), 3),
        "32b_action_reask_vs_reask": round(float(np.mean([a[0][j][1] == a[1][j][1] for j in sel])), 3)}
why = collections.Counter()
json.dump(out, open(sys.argv[4], "w"), indent=1); print(json.dumps(out, indent=1))
