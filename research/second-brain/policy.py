"""Second brain, step 1: small policies distilled from logged 32B `deliberate` choices.
Rows come from capture.py (state = the engine's own view + prompt; label = the action the 32B mind picked).
Split by world seed, never by row: worlds of one seed share early prompts across engines.
Usage: python policy.py DATA_DIR OUT.json
"""
import json, sys, glob, re, time, collections
import numpy as np
from scipy.sparse import hstack, csr_matrix
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler

import os
USE_STATE = os.environ.get("USE_STATE", "1") == "1"
TRAITS = ["agreeableness", "conscientiousness", "emotionality", "extraversion", "honesty", "openness"]
HEAD = re.compile(r"^# How you act\n.*?\n\n", re.S)

def norm_line(s):
    s = re.sub(r"^\d\d:\d\d ", "", s)
    s = re.sub(r"#\d+", "#N", s); s = re.sub(r"\d+", "N", s)
    return re.sub(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", "NAME", s)

def view_feats(v):
    occ = v.get("occasion") or {}
    why, det, who = occ.get("why"), str(occ.get("detail") or ""), occ.get("who")
    if why == "intent_done": det = ""
    det = norm_line(det)
    pres = {p["id"]: p for p in v.get("present", [])}
    f = {"hunger": v["hunger"] / 1000, "coin": min(v["coin"], 100) / 100, "food": min(v["food"], 10) / 10,
         "price": v["food_price"] / 10, "meals_coin": min(v["coin"] / max(v["food_price"], 1), 10) / 10,
         "hour": v["hour"] / 24, "at_market": float(bool(v.get("at_market"))),
         "market_food": float(v.get("market_food", -1) > 0), "market_known": float("market_food" in v),
         "n_present": min(len(pres), 10) / 10, "n_present_kin": sum(1 for p in pres.values() if p.get("kin")) / 5,
         "n_present_food": sum(1 for p in pres.values() if p.get("has_food")) / 5,
         "n_kin": len(v.get("kin", [])) / 5, "n_kin_food": sum(1 for k in v.get("kin", []) if k.get("has_food")) / 5,
         "role=" + str(v.get("role")): 1.0, "why=" + str(why): 1.0, "why_det=" + str(why) + "|" + det: 1.0,
         "who_present": float(who in pres), "who_kin": float(bool(pres.get(who, {}).get("kin"))),
         "who_food": float(bool(pres.get(who, {}).get("has_food")))}
    for t in TRAITS: f["t_" + t] = v["traits"][t] / 1000
    for a in v.get("offer", []): f["offer=" + a] = 1.0
    if USE_STATE:
        f.update(v.get("_state", {}))
        pn = next((k[9:] for k in v.get("_state", {}) if k.startswith("plan_now=")), "none")
        f["why_plan=" + str(why) + "|" + pn] = 1.0
    for i, line in enumerate(reversed(v.get("recent", [])[-3:])):
        f[f"recent{i}=" + norm_line(line)] = 1.0
    return f

PLAN = re.compile(r"^- (\w+) (\d\d):(\d\d)-(\d\d):(\d\d)$", re.M)
NOW = re.compile(r"# Now \(deliberate\)\nDay (\d+), (\d\d):(\d\d)\. You are at ([a-z_]+?)(?:_\d+)?\.")

def state_feats(text):
    """Engine-held state the deliberate view leaves out but the prompt states: the plan block now, the place, the day."""
    f = {}
    m = NOW.search(text)
    if not m: return f
    day, hh, mm, place = int(m[1]), int(m[2]), int(m[3]), m[4]
    now = hh * 60 + mm
    f["place=" + place] = 1.0; f["day0"] = float(day <= 1)
    sec = text[text.find("# Today's plan"):text.find("# People I know")]
    blocks = [(a, int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)) for a, h1, m1, h2, m2 in PLAN.findall(sec)]
    cur = [b for b in blocks if b[1] <= now < b[2]]
    nxt = sorted([b for b in blocks if b[1] > now], key=lambda b: b[1])
    f["plan_now=" + (cur[0][0] if cur else "none")] = 1.0
    f["plan_next=" + (nxt[0][0] if nxt else "none")] = 1.0
    if cur: f["plan_left_h"] = (cur[0][2] - now) / 240
    if nxt: f["plan_next_in_h"] = min((nxt[0][1] - now) / 240, 2.0)
    f["has_intent"] = float("# My intention" in text or "Your intention" in text)
    return f

def load(data_dir):
    rows = []
    for fn in sorted(glob.glob(data_dir + "/*.jsonl")):
        run = fn.split("/")[-1][:-6]
        stub = {(t, a): (act, tg) for t, a, act, tg in json.load(open(f"{data_dir}/../out/stub-{run}.json"))} \
            if glob.glob(f"{data_dir}/../out/stub-{run}.json") else {}
        for l in open(fn):
            r = json.loads(l)
            if r["kind"] != "deliberate": continue
            try: o = json.loads(r["raw_output"])
            except Exception: continue
            if o.get("action") not in r["view"].get("offer", []): continue
            r["view"]["_state"] = state_feats(r["prompt"])
            rows.append({"run": run, "seed": run.split("-")[-1] if run.startswith("r") else "c1", "view": r["view"],
                         "text": HEAD.sub("", r["prompt"]), "y": o["action"], "target": o.get("target"),
                         "then": len(o.get("then") or []), "stub": stub.get((r["tick"], r["agent"]), (None, None))})
    return rows

def masked_argmax(proba, classes, rows):
    idx = {c: i for i, c in enumerate(classes)}
    out, conf = [], []
    for p, r in zip(proba, rows):
        m = np.zeros(len(classes)); 
        for a in r["view"]["offer"]:
            if a in idx: m[idx[a]] = 1
        q = p * m; q = q / q.sum() if q.sum() > 0 else p
        out.append(classes[int(q.argmax())]); conf.append(float(q.max()))
    return np.array(out), np.array(conf)

def fit_eval(train, test, lat=False, text=True):
    ytr = np.array([r["y"] for r in train]); yte = np.array([r["y"] for r in test])
    res = {"n_train": len(train), "n_test": len(test)}
    maj = collections.Counter(ytr).most_common(1)[0][0]
    res["majority"] = float((yte == maj).mean())
    res["rule_mind"] = float(np.mean([r["stub"][0] == r["y"] for r in test]))
    dv = DictVectorizer(); Xv_tr = dv.fit_transform([view_feats(r["view"]) for r in train]); Xv_te = dv.transform([view_feats(r["view"]) for r in test])
    tf = TfidfVectorizer(ngram_range=(1, 2), min_df=3, sublinear_tf=True, max_features=30000)
    Xt_tr = tf.fit_transform([r["text"] for r in train]); Xt_te = tf.transform([r["text"] for r in test])
    models = {"view_logreg": (LogisticRegression(C=3.0, max_iter=400), Xv_tr, Xv_te)}
    if text:
        models["prompt_tfidf_logreg"] = (LogisticRegression(C=10.0, max_iter=300), Xt_tr, Xt_te)
        models["view+prompt_logreg"] = (LogisticRegression(C=10.0, max_iter=300), hstack([Xv_tr * 3, Xt_tr]).tocsr(), hstack([Xv_te * 3, Xt_te]).tocsr())
    preds = {}
    for name, (m, a, b) in models.items():
        t_=time.time(); m.fit(a, ytr); print(name, len(train), round(time.time()-t_,1), "s", file=sys.stderr, flush=True); P = m.predict_proba(b); pred, conf = masked_argmax(P, list(m.classes_), test)
        res[name] = float((pred == yte).mean()); preds[name] = (pred, conf, m)
    g = HistGradientBoostingClassifier(max_iter=80, learning_rate=0.1, max_leaf_nodes=15, random_state=0)
    g.fit(Xv_tr.toarray(), ytr); P = g.predict_proba(Xv_te.toarray()); pred, conf = masked_argmax(P, list(g.classes_), test)
    res["view_gbdt"] = float((pred == yte).mean()); preds["view_gbdt"] = (pred, conf, g)
    best = max([k for k in ("view_logreg", "prompt_tfidf_logreg", "view+prompt_logreg", "view_gbdt") if k in res], key=lambda k: res[k])
    res["best"] = best
    pred, conf, m = preds[best]
    order = np.argsort(-conf); ok = (pred == yte)[order]
    cov = {}
    for share in (0.25, 0.5, 0.75, 0.9, 1.0):
        k = max(1, int(len(ok) * share)); cov[str(share)] = float(ok[:k].mean())
    res["agreement_on_most_confident_share"] = cov
    # largest share of decisions the policy could take while agreeing >= 90% / 80% on what it takes
    cum = np.cumsum(ok) / np.arange(1, len(ok) + 1)
    for bar in (0.9, 0.8):
        ks = np.where(cum >= bar)[0]; res[f"share_taken_at_{int(bar*100)}"] = float((ks.max() + 1) / len(ok)) if len(ks) else 0.0
    # per class and per occasion
    res["by_action"] = {a: [int((yte == a).sum()), float((pred[yte == a] == a).mean())] for a in sorted(set(yte)) if (yte == a).sum() >= 20}
    whys = np.array([str((r["view"].get("occasion") or {}).get("why")) for r in test])
    res["by_occasion"] = {w: [int((whys == w).sum()), float((pred[whys == w] == yte[whys == w]).mean())] for w in sorted(set(whys)) if (whys == w).sum() >= 20}
    # target: among rows where the 32B named a person and the policy got the action right, is it the occasion's person?
    tg = [(r["target"], (r["view"].get("occasion") or {}).get("who"), r) for r, p in zip(test, pred) if r["target"] is not None]
    res["target_is_occasion_who"] = float(np.mean([t == w for t, w, _ in tg])) if tg else None
    def guess(r, a):
        v = r["view"]; who = (v.get("occasion") or {}).get("who"); pres = [p["id"] for p in v.get("present", [])]
        if a in ("go_market", "work", "socialize", "home", "rest", "explore", "wait", "buy_food"): return None
        if a == "ask_kin":
            k = [p["id"] for p in v.get("present", []) if p.get("kin") and p.get("has_food")] or [p["id"] for p in v.get("present", []) if p.get("kin")]
            return who if who in k else (k[0] if k else who)
        return who if who in pres else (pres[0] if pres else who)
    res["full_act_agreement"] = float(np.mean([p == r["y"] and guess(r, p) == r["target"] for r, p in zip(test, pred)]))
    res["then_nonempty_share"] = float(np.mean([r["then"] > 0 for r in test]))
    if lat:
        v0 = [r["view"] for r in test[:500]]; t0 = time.perf_counter()
        for v in v0: m_in = dv.transform([view_feats(v)])
        t1 = time.perf_counter()
        gm = preds["view_gbdt"][2]; lm = preds["view_logreg"][2]
        X1 = [dv.transform([view_feats(v)]) for v in v0]
        t2 = time.perf_counter(); [lm.predict_proba(x) for x in X1]; t3 = time.perf_counter()
        [gm.predict_proba(x.toarray()) for x in X1]; t4 = time.perf_counter()
        tx = [r["text"] for r in test[:500]]; t5 = time.perf_counter(); [preds["prompt_tfidf_logreg"][2].predict_proba(tf.transform([s])) for s in tx]; t6 = time.perf_counter()
        res["latency_ms_per_decision_1cpu"] = {"featurize_view": (t1 - t0) / len(v0) * 1e3, "view_logreg": (t3 - t2) / len(v0) * 1e3,
                                               "view_gbdt": (t4 - t3) / len(v0) * 1e3, "prompt_tfidf_logreg": (t6 - t5) / len(tx) * 1e3}
        res["sizes"] = {"view_features": len(dv.vocabulary_), "tfidf_features": len(tf.vocabulary_), "classes": len(lm.classes_),
                        "view_logreg_params": int(lm.coef_.size + lm.intercept_.size)}
    return res, preds, yte

if __name__ == "__main__":
    rows = load(sys.argv[1])
    by = collections.defaultdict(list)
    for r in rows: by[r["seed"]].append(r)
    out = {"rows": {k: len(v) for k, v in by.items()}}
    out["train_s17_test_s18"], _, _ = fit_eval(by["s17"], by["s18"], lat=True)
    out["train_s18_test_s17"], _, _ = fit_eval(by["s18"], by["s17"])
    out["train_s17+s18_test_choose1_worlds"], _, _ = fit_eval(by["s17"] + by["s18"], by["c1"])
    # learning curve on s17 -> s18
    rng = np.random.default_rng(0); idx = rng.permutation(len(by["s17"])); lc = {}
    for n in (100, 250, 500, 1000, 2000, len(idx)):
        sub = [by["s17"][i] for i in idx[:n]]
        if len(set(r["y"] for r in sub)) < 2: continue
        r_, _, _ = fit_eval(sub, by["s18"], text=False); lc[str(n)] = {k: round(r_[k], 4) for k in ("view_logreg", "view_gbdt")}
    out["learning_curve_s17_to_s18"] = lc
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    print(json.dumps(out, indent=1))
