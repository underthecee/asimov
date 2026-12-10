"""Read the re-asks: how often the big model repeats its own action, against the small policy and a mid-size LLM.
Usage: python ceiling.py DATA_DIR REASK_32B.jsonl REASK_14B.jsonl OUT.json"""
import json, sys, collections
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import policy as P
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

rows = P.load(sys.argv[1])
train = [r for r in rows if r["seed"] == "s17"]
dv = DictVectorizer(); X = dv.fit_transform([P.view_feats(r["view"]) for r in train])
m = LogisticRegression(C=3.0, max_iter=400).fit(X, [r["y"] for r in train])
maj = collections.Counter(r["y"] for r in train).most_common(1)[0][0]
raw = {}
for run in ("r73-s18", "r78-s18", "r80-s18", "r81-s18"):
    for l in open(f"{sys.argv[1]}/{run}.jsonl"):
        r = json.loads(l)
        if r["kind"] == "deliberate": raw[(run, r["tick"], r["agent"])] = r
stub = {}
for run in ("r73-s18", "r78-s18", "r80-s18", "r81-s18"):
    for t, a, act, tg in json.load(open(f"{sys.argv[1]}/../out/stub-{run}.json")): stub[(run, t, a)] = act
def act(s):
    try: return json.loads(s).get("action")
    except Exception: return None
big = collections.defaultdict(dict); mid = {}
for l in open(sys.argv[2]):
    r = json.loads(l); big[(r["run"], r["tick"], r["agent"])][r["seed"]] = (act(r["raw_output"]), r["logged"]["action"], r["finish"])
for l in open(sys.argv[3]):
    r = json.loads(l); mid[(r["run"], r["tick"], r["agent"])] = act(r["raw_output"])
keys = [k for k, v in big.items() if len(v) == 2 and all(x[0] for x in v.values())]
views = [dict(raw[k]["view"], _state=P.state_feats(raw[k]["prompt"])) for k in keys]
pr = m.predict_proba(dv.transform([P.view_feats(v) for v in views]))
pred, conf = P.masked_argmax(pr, list(m.classes_), [{"view": v} for v in views])
logged = np.array([big[k][1001][1] for k in keys]); a1 = np.array([big[k][1001][0] for k in keys]); a2 = np.array([big[k][1002][0] for k in keys])
mm = np.array([mid.get(k) for k in keys]); st = np.array([stub.get(k) for k in keys])
def se(p, n): return round(float(np.sqrt(p * (1 - p) / n)), 3)
n = len(keys)
out = {"n": n, "failed_or_unparsed_32b_reasks": sum(1 for v in big.values() for x in v.values() if not x[0]),
       "32b_reask_vs_reask": float((a1 == a2).mean()),
       "32b_reask_vs_logged": float(((a1 == logged).mean() + (a2 == logged).mean()) / 2),
       "all_three_32b_same": float(((a1 == a2) & (a1 == logged)).mean()),
       "policy_vs_logged": float((pred == logged).mean()),
       "policy_vs_32b_reask": float(((pred == a1).mean() + (pred == a2).mean()) / 2),
       "policy_in_any_of_three_32b_samples": float(((pred == a1) | (pred == a2) | (pred == logged)).mean()),
       "14b_vs_logged": float((mm == logged).mean()), "14b_vs_32b_reask": float(((mm == a1).mean() + (mm == a2).mean()) / 2),
       "14b_unparsed": int(sum(x is None for x in mm)),
       "majority_vs_32b_reask": float(((a1 == maj).mean() + (a2 == maj).mean()) / 2),
       "rule_mind_vs_32b_reask": float(((st == a1).mean() + (st == a2).mean()) / 2)}
out["se_at_0.6"] = se(0.6, n)
stable = (a1 == a2) & (a1 == logged)
out["where_32b_is_stable"] = {"n": int(stable.sum()), "policy_agrees": float((pred[stable] == logged[stable]).mean()), "14b_agrees": float((mm[stable] == logged[stable]).mean())}
order = np.argsort(-conf); half = order[: n // 2]; q = order[: n // 4]
out["policy_most_confident_quarter"] = {"policy_vs_32b_reask": float(((pred[q] == a1[q]).mean() + (pred[q] == a2[q]).mean()) / 2), "32b_reask_vs_reask": float((a1[q] == a2[q]).mean())}
out["policy_most_confident_half"] = {"policy_vs_32b_reask": float(((pred[half] == a1[half]).mean() + (pred[half] == a2[half]).mean()) / 2), "32b_reask_vs_reask": float((a1[half] == a2[half]).mean())}
rest = order[n // 2:]
out["policy_least_confident_half"] = {"policy_vs_32b_reask": float(((pred[rest] == a1[rest]).mean() + (pred[rest] == a2[rest]).mean()) / 2), "32b_reask_vs_reask": float((a1[rest] == a2[rest]).mean())}
out["action_mix"] = {"logged": dict(collections.Counter(logged).most_common(8)), "reask": dict(collections.Counter(list(a1) + list(a2)).most_common(8)), "policy": dict(collections.Counter(pred).most_common(8)), "14b": dict(collections.Counter(mm).most_common(8))}
json.dump(out, open(sys.argv[4], "w"), indent=1); print(json.dumps(out, indent=1))
