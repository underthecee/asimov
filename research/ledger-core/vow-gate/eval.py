"""vow-gate evaluation (core 2, step 1; Steering 2026-12-11 12:43Z): every number in
results/raw/ledger-core/vow-gate/README.md, from the frozen draft rules (asks_meet_v1.py 707689fd, hedge_v1.py
1fb6fe54, asks_meet_v2.py e8ef4e11) and from the engine's port (asiimov.contracts.vow_asked, vow_hedged), which must
agree with the frozen rules on every row.

    python3 -I research/ledger-core/vow-gate/eval.py PROJECT_FILES

PROJECT_FILES holds results/raw/ledger-core/vow-gate/labels.jsonl (the 13 booked comes, labelled), research/plans/
rows*.jsonl (720 asks to meet with yes and no replies), results/raw/interpret/{read-1,read-2,promise-read}/rows/
rows.jsonl (unseen rows; the player's lines only) and results/raw/g2-vow/{heldout/heldout.jsonl,banks/GV2.jsonl}.
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # the repo root, for asiimov
from asiimov.contracts import vow_asked, vow_hedged  # noqa: E402


def frozen(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, HERE)  # asks_meet_v2 imports asks_meet_v1
    spec.loader.exec_module(mod)
    sys.path.remove(HERE)
    return getattr(mod, fn)


V1, V2, HEDGE = frozen("asks_meet_v1", "asks_meet"), frozen("asks_meet_v2", "asks_meet"), frozen("hedge_v1", "hedged")
DIFF = []


def asked(line):
    a, b = V1(line), vow_asked(line)
    if a != b:
        DIFF.append(("asked", line, a, b))
    return b


def hedged(says):
    a, b = HEDGE(says), vow_hedged(says)
    if a != b:
        DIFF.append(("hedged", says, a, b))
    return b


def rows(path):
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def main(root):
    out = {}
    # 1. the booked comes of the labelled play logs
    lab = rows(os.path.join(root, "results/raw/ledger-core/vow-gate/labels.jsonl"))
    keep = {r["cid"]: asked(r["line"]) and not hedged(r["reply"]) and not r.get("tell") for r in lab}
    for scope, rs in (("all 13", lab), ("play 2 and the speed worlds", [r for r in lab if r["log"] != "play1"])):
        t = [r for r in rs if r["label"] == "true"]
        f = [r for r in rs if r["label"] != "true"]
        out[f"booked, {scope}"] = {"true kept": f"{sum(keep[r['cid']] for r in t)}/{len(t)}",
                                   "false dropped": f"{sum(not keep[r['cid']] for r in f)}/{len(f)}"}
    out["booked, line asks (v1)"] = {r["cid"]: int(asked(r["line"])) for r in lab}
    out["booked, reply hedged"] = {r["cid"]: int(hedged(r["reply"])) for r in lab}
    # 2. asks to meet (plans rows: every line asks to meet; replies yes and no)
    pl = []
    for n in ("rows.jsonl", "rows-2.jsonl", "rows-3.jsonl", "rows-4.jsonl"):
        pl += rows(os.path.join(root, "research/plans", n))
    out["plans rows, line asks: v1"] = f"{sum(asked(r['line']) for r in pl)}/{len(pl)}"
    out["plans rows, line asks: v2 (rejected)"] = f"{sum(V2(r['line']) for r in pl)}/{len(pl)}"
    yes = [r for r in pl if r["come"] == "yes"]
    no = [r for r in pl if r["come"] != "yes"]
    out["plans rows, yes replies hedged"] = f"{sum(hedged(r['reply']) for r in yes)}/{len(yes)}"
    out["plans rows, yes replies hedged (which)"] = [r["reply"] for r in yes if hedged(r["reply"])]
    out["plans rows, no replies hedged"] = f"{sum(hedged(r['reply']) for r in no)}/{len(no)}"
    out["plans rows, yes kept by the whole gate"] = f"{sum(asked(r['line']) and not hedged(r['reply']) for r in yes)}/{len(yes)}"
    # 3. unseen rows (the player's lines): an ask to meet = the gold act `proposes`, a visit or a meeting, by the
    # listener or both
    tot = {"v1": [0, 0, 0, 0], "v2": [0, 0, 0, 0]}
    for d in ("read-1", "read-2", "promise-read"):
        rs = [r for r in rows(os.path.join(root, "results/raw/interpret", d, "rows/rows.jsonl"))
              if r["speaker_is"] == "player"]
        req = [r for r in rs if r["want"]["act"] == "proposes" and r["want"]["what"] in ("visit", "meeting")
               and r["want"]["by"] in ("listener", "both")]
        non = [r for r in rs if r not in req]
        for k, fn in (("v1", asked), ("v2", V2)):
            a, b = sum(fn(r["line"]) for r in req), sum(fn(r["line"]) for r in non)
            out[f"interpret {d}, {k}"] = {"asks opened": f"{a}/{len(req)}", "other lines opened": f"{b}/{len(non)}"}
            for i, x in enumerate((a, len(req), b, len(non))):
                tot[k][i] += x
    for k, (a, n, b, m) in tot.items():
        out[f"interpret all, {k}"] = {"asks opened": f"{a}/{n}", "other lines opened": f"{b}/{m}"}
    # 4. hedges on the G2 banks' villager lines (soft = promises to come, no and nocome = none)
    for name, path, key in (("G2 heldout", "results/raw/g2-vow/heldout/heldout.jsonl", "set"),
                            ("GV2 bank", "results/raw/g2-vow/banks/GV2.jsonl", "group")):
        rs = rows(os.path.join(root, path))
        for g in sorted({r[key] for r in rs}):
            x = [r for r in rs if r[key] == g]
            out[f"{name} {g}, hedged"] = f"{sum(hedged(r['line']) for r in x)}/{len(x)}"
    out["engine port differs from the frozen rules"] = DIFF
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
