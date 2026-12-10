"""Second brain on the living harness's `turn` calls (results/raw/living/tier1/*/calls.jsonl.gz).
A turn's reply holds speech (say, say_to), an action (+target), and sometimes a note or a wait it sets. A small
model can stand in only where the big model would have said nothing, so it learns two things from the view:
will it speak, and which action. Split by seed. Usage: python turn_policy.py TIER1_DIR OUT.json
"""
import json, sys, glob, gzip, os, collections, time, pickle
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["USE_STATE"] = "0"
import policy as P
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

def feats(v):
    lf = v["life"]
    f = P.view_feats({**v, "offer": lf.get("offer", []), "occasion": None})
    for k in [k for k in f if k.startswith("why") or k.startswith("who_")]: del f[k]
    pres = {p["id"]: p for p in v.get("present", [])}
    who = lf.get("who")
    det = P.norm_line(str(lf.get("detail") or ""))[:60]
    f.update({"lwhy=" + str(lf.get("why")): 1.0, "ldepth": min(lf.get("depth", 0), 4) / 4,
              "lwho_present": float(who in pres), "lwho_kin": float(bool(pres.get(who, {}).get("kin"))),
              "n_say_to": min(len(lf.get("say_to", [])), 8) / 8, "n_feelings": min(len(lf.get("feelings", [])), 5) / 5,
              "n_triggers": min(len(lf.get("triggers", [])), 5) / 5, "turns": min(lf.get("turns", 0), 10) / 10})
    if lf.get("why") in ("trigger", "beat"): f["ldet=" + det] = 1.0
    for k, x in (lf.get("cfg") or {}).items(): f[f"cfg_{k}={x}"] = 1.0
    for fe in lf.get("feelings", [])[:3]:
        if isinstance(fe, dict): f["feel=" + str(fe.get("feeling"))[:20]] = 1.0
    return f

def load(root):
    rows = []
    for d in sorted(glob.glob(root + "/*/")):
        fn = d + "calls.jsonl.gz"
        if not os.path.exists(fn): continue
        run = d.rstrip("/").split("/")[-1]
        for l in gzip.open(fn, "rt"):
            r = json.loads(l)
            if r["kind"] != "turn": continue
            try: o = json.loads(r["raw_output"]) if isinstance(r["raw_output"], str) else r["raw_output"]
            except Exception: continue
            if not isinstance(o, dict) or o.get("action") not in r["view"]["life"].get("offer", []): continue
            said = bool((o.get("say") or "").strip())
            extra = bool((o.get("note") or "").strip()) or (o.get("wait_for") not in (None, "", "nothing"))
            rows.append({"run": run, "seed": run.split("-")[-1], "arm": run.split("-")[0], "view": r["view"], "say": said,
                         "y": o["action"], "extra": extra, "target": o.get("target"), "why": r["view"]["life"].get("why"),
                         "hash": r.get("prompt_hash"), "tick": r["tick"], "agent": r["agent"]})
    return rows

def run(train, test):
    dv = DictVectorizer(); Xtr = dv.fit_transform([feats(r["view"]) for r in train]); Xte = dv.transform([feats(r["view"]) for r in test])
    ms = LogisticRegression(C=3.0, max_iter=500).fit(Xtr, [r["say"] for r in train])
    ma = LogisticRegression(C=3.0, max_iter=500).fit(Xtr, [r["y"] for r in train])
    ps = ms.predict_proba(Xte)[:, list(ms.classes_).index(True)]
    ys = np.array([r["say"] for r in test]); ya = np.array([r["y"] for r in test])
    pa, ca = P.masked_argmax(ma.predict_proba(Xte), list(ma.classes_), [{"view": {"offer": r["view"]["life"]["offer"]}} for r in test])
    res = {"n_train": len(train), "n_test": len(test), "speaks_share": float(ys.mean()),
           "speak_or_not_accuracy": float(((ps > 0.5) == ys).mean()), "speak_majority": float(max(ys.mean(), 1 - ys.mean())),
           "action_agreement_all": float((pa == ya).mean()),
           "action_majority": float((ya == collections.Counter(r["y"] for r in train).most_common(1)[0][0]).mean()),
           "action_agreement_on_silent_turns": float((pa[~ys] == ya[~ys]).mean()),
           "silent_turns_with_note_or_wait": float(np.mean([r["extra"] for r in test if not r["say"]]))}
    # the brain takes a turn when it is sure the mind stays silent and sure of the action
    conf = (1 - ps) * ca; order = np.argsort(-conf)
    good = (~ys) & (pa == ya)                     # the mind said nothing and picked this action
    plain = good & ~np.array([r["extra"] for r in test])   # ... and wrote no note and set no wait
    take = {}
    for share in (0.1, 0.2, 0.3, 0.4, 0.5):
        k = max(1, int(len(test) * share)); idx = order[:k]
        take[str(share)] = {"same_silent_action": round(float(good[idx].mean()), 3), "and_no_note_or_wait": round(float(plain[idx].mean()), 3),
                            "mind_spoke": round(float(ys[idx].mean()), 3), "min_conf": round(float(conf[idx].min()), 3)}
    res["if_brain_takes_top_share"] = take
    res["by_why"] = {w: {"n": int(sum(r["why"] == w for r in test)), "speaks": round(float(np.mean([r["say"] for r in test if r["why"] == w])), 3),
                         "speak_acc": round(float(np.mean([(p > 0.5) == r["say"] for p, r in zip(ps, test) if r["why"] == w])), 3),
                         "action_agree": round(float(np.mean([a == r["y"] for a, r in zip(pa, test) if r["why"] == w])), 3)}
                     for w in sorted(set(r["why"] for r in test))}
    return res, (dv, ms, ma)

if __name__ == "__main__":
    rows = load(sys.argv[1])
    by = collections.defaultdict(list)
    for r in rows: by[r["seed"]].append(r)
    out = {"rows": {k: len(v) for k, v in by.items()}, "by_arm": dict(collections.Counter(r["arm"] for r in rows))}
    out["train_s17_test_s18"], _ = run(by["s17"], by["s18"])
    out["train_s18_test_s17"], _ = run(by["s18"], by["s17"])
    extra = [r for s in by for r in by[s] if s not in ("s17", "s18")]
    if extra: out["train_s17+s18_test_other_seeds"], _ = run(by["s17"] + by["s18"], extra)
    _, model = run(rows, rows[:50])
    if len(sys.argv) > 3: pickle.dump(model, open(sys.argv[3], "wb"))
    json.dump(out, open(sys.argv[2], "w"), indent=1); print(json.dumps(out, indent=1))
