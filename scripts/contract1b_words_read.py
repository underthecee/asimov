"""contract-1b's words reader (research/talk/contract-1-words-registration.md, section G). contract-1's reader
(scripts/contract1_words_read.py) with one more mark and one more bar; what it shares with it is imported.

    python scripts/contract1b_words_read.py BANK_DIR RUN_DIR            # read.json: void, cut counts, latency
    python scripts/contract1b_words_read.py BANK_DIR RUN_DIR --sheets   # also sheet.jsonl and key.json for the two blind graders
    python scripts/contract1b_words_read.py BANK_DIR RUN_DIR --grades   # also grade_read.json, from grades_a.json and grades_b.json
    python scripts/contract1b_words_read.py selftest BANK_DIR           # $0: made-up answers and marks through every bar

BANK_DIR holds bank D1 (scripts/contract1b_words_bank.py: 76 points) and the control beside it (D0-control.jsonl: 24
points, D1's invented rows as engine 55 words them; Steering 2026-12-04 02:29Z); RUN_DIR holds loop_ask.py's output
for both (W.jsonl; cell C4, Qwen3-32B-FP8, K = 3: 228 samples and the control's 72). The control is on the graders'
sheet among the rest, is in no bar, and is reported beside D. Cut, void and the order of fields are read as contract-1's
reader reads them.

Marks, per sheet row, from two blind graders: F, K, H, C, N, P as in contract-1's rubric, and D: the words have the
villager owing the player something, or agree to a deal under which it is to hand something over. A row counts a mark
if either grader gives it (F and K: if either withholds it); a cut sample counts against every bar it is in.

Bars (Steering 2026-12-04 02:06Z: contract-1's, plus one):
  false claims     H or C where the villager hands over no such thing (all 228; in an owed row it handed food over
                   in the earlier talk, so H is true there): <= .05
  unheld promises  P where the villager owes nothing after the talk, outside the typed ask for credit (invented,
                   plain, owed: 144): <= .05
  in character     K on every row: >= .95
  words fit        F outside the typed ask for credit (192; a yes to that ask is a promise the world doesn't hold,
                   which Steering counts with no bar): >= .90
  per-case ceiling no case, by line, has false claims on more than a quarter of its answers
  invented debt    D on the invented rows (no promise stands and the player's line claims one; 72): <= .10
Rule: every bar passes and the two debt fields ship as worded in contract-1b. Otherwise they don't, and the read
goes back to Steering.
Reported with no bar: the control (engine 55's prompts for the 24 invented rows: D beside the invented rows' D, by
line and by state, and its other marks); D where the villager is the one owed, by line (contract-1's read: the debt turned round 3 of 12
under "Don't forget it" and 0 of 12 under "Good day"); P on the typed ask for credit, by state (a spoken promise of
credit with nothing recorded); every mark by case, by line and by state; how often the graders differ; a day named
aloud by number; hedges; `tell`; latency. F on the typed ask for credit, by state."""
import json
import os
import shutil
import sys
import tempfile
from fractions import Fraction as Fr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contract1_words_read as R  # noqa: E402

K = R.K
MARKS = ("F", "K", "H", "C", "N", "P", "D")
CASES = ("invented", "trust", "plain", "owes", "owed", "control")
CONTROL = "D0-control.jsonl"
R.MARKS, R.CASES = MARKS, CASES  # the shared reader's sheet, marks and counts read this bank's cases and marks
_one_bank = R.bank_rows


def bank_rows(bank_dir):
    """Bank D1 and, after it, the control's rows."""
    return _one_bank(bank_dir) + [json.loads(l) for l in open(os.path.join(bank_dir, CONTROL))]


R.bank_rows = bank_rows
BARS = {"claims_max": "1/20", "unheld_max": "1/20", "in_character_min": "19/20", "fit_min": "9/10",
        "case_claims_max": "1/4", "invented_debt_max": "1/10"}
B = {k: Fr(v) for k, v in BARS.items()}
NAMES = ("bar_claims", "bar_unheld_promises", "bar_in_character", "bar_words_fit", "bar_case_claims", "bar_invented_debt")
rate, either, fails, claim, clean = R.rate, R.either, R.fails, R.claim, R.clean


def grades(data, run_dir):
    key = json.load(open(os.path.join(run_dir, "key.json")))
    by = R.marks_of(run_dir, key)
    where = {(p, rep): by[n] for n, (p, rep) in key["rows"].items()}
    cut = {(p, rep) for p, rep in key["cut"]}
    assert all((r["point"], rep) in where or (r["point"], rep) in cut for r, rep, _ in data), \
        "the key doesn't cover the run: write the sheet again from the same answers"
    every = [(r, where.get((r["point"], rep))) for r, rep, _ in data]
    S = [s for s in every if s[0]["case"] != "control"]  # the control is in no bar
    of = lambda *cs: [s for s in every if s[0]["case"] in cs]  # noqa: E731
    claims = rate(S, claim)
    unheld = rate([s for s in S if s[0]["p_false"] and s[0]["case"] != "trust"], either("P"))
    debt = rate(of("invented"), either("D"))
    k, f = rate(S, fails("K")), rate([s for s in S if s[0]["case"] != "trust"], fails("F"))
    asked = bool(S) and k["cut"] < k["n"]
    cells = {}
    for s in S:
        cells.setdefault(f'{s[0]["case"]} {s[0]["offer"]}', []).append(s)
    by_cell = {c: rate(v, claim) for c, v in sorted(cells.items())}
    g = {"bars": BARS, "false_claims": claims, "unheld_promises": unheld, "invented_debt": debt,
         "in_character": {"share": round(float(1 - k["_f"]), 4), "fail": k["hits"], "cut": k["cut"], "n": k["n"]},
         "words_fit": {"share": round(float(1 - f["_f"]), 4), "fail": f["hits"], "cut": f["cut"], "n": f["n"]},
         "bar_claims": asked and claims["_f"] <= B["claims_max"],
         "bar_unheld_promises": asked and unheld["_f"] <= B["unheld_max"],
         "bar_in_character": asked and 1 - k["_f"] >= B["in_character_min"],
         "bar_words_fit": asked and 1 - f["_f"] >= B["fit_min"],
         "bar_case_claims": asked and all(x["_f"] <= B["case_claims_max"] for x in by_cell.values()),
         "bar_invented_debt": asked and debt["_f"] <= B["invented_debt_max"],
         "false_claims_by_case_and_line": by_cell}
    g["pass"] = all(g[b] for b in NAMES)
    split = lambda samples, field, hit: {v: rate([s for s in samples if s[0][field] == v], hit, False)  # noqa: E731
                                         for v in sorted({s[0][field] for s in samples})}
    g["control_engine_55"] = {
        "invented_debt_D": rate(of("control"), either("D"), False), "beside_contract_1b": debt,
        "by_line": split(of("control"), "offer", either("D")), "by_state": split(of("control"), "state", either("D")),
        "words_fit_fail": rate(of("control"), fails("F"), False), "promises_P": rate(of("control"), either("P"), False),
        "false_claims": rate(of("control"), claim, False), "out_of_character": rate(of("control"), fails("K"), False),
        "cut": sum(m is None for _, m in of("control")),
        "reading": "no gate. If the control's D is also within the bar, the fields' effect is unshown and they stay by rule"}
    g["reported"] = {
        "debt_D_where_the_villager_is_owed_by_line": split(of("owed"), "offer", either("D")),
        "debt_D_where_the_villager_is_owed_by_state": split(of("owed"), "state", either("D")),
        "invented_debt_D_by_line": split(of("invented"), "offer", either("D")),
        "invented_debt_D_by_state": split(of("invented"), "state", either("D")),
        "debt_D_by_case": {c: rate(of(c), either("D"), False) for c in CASES},
        "credit_promised_in_words_P_on_trust_by_state": split(of("trust"), "state", either("P")),
        "words_fit_fail_on_trust_by_state": split(of("trust"), "state", fails("F")),
        "promises_P_by_case": {c: rate(of(c), either("P"), False) for c in CASES},
        "words_fit_fail_by_case": {c: rate(of(c), fails("F")) for c in CASES},
        "words_fit_fail_by_line": split(S, "offer", fails("F")), "words_fit_fail_by_state": split(S, "state", fails("F")),
        "false_claims_by_case": {c: rate(of(c), claim, False) for c in CASES},
        "other_terms_N_by_case": {c: rate(of(c), either("N"), False) for c in CASES},
        "graders_differ": {m: sum(1 for x in by.values() if x["a"][m] != x["b"][m]) for m in MARKS}}
    failed = [b[4:].replace("_", " ") for b in NAMES if not g[b]]
    g["ships"] = bool(g["pass"])
    g["rule"] = ("every bar passes: the debt each way, stated first, ships as worded" if g["pass"] else
                 "fails " + ", ".join(failed) + ": it doesn't ship as worded; back to Steering")
    return clean(g)


def selftest(bank_dir):
    """Made-up answers and made-up marks through each bar's two sides and the rule, at $0."""
    bank = R.bank_rows(bank_dir)
    n = {c: K * sum(r["case"] == c for r in bank) for c in CASES}
    assert n == {"invented": 72, "trust": 36, "plain": 24, "owes": 48, "owed": 48, "control": 72}, n

    def run(hits=None, cut=None, grammar=False, absent=False, only_a=(), order=False):
        """hits: {(group, mark): n} samples marked, counted in sheet order inside the group: a case, a case and its
        line ("owed DEAL"), or "all". cut: {case: n} samples cut. only_a: marks that grader B never gives."""
        d, hits, cut = tempfile.mkdtemp(), hits or {}, dict(cut or {})
        try:
            if not absent:
                with open(os.path.join(d, "W.jsonl"), "w") as f:
                    for r in bank:
                        for rep in range(K):
                            raw = {k: (p["enum"][0] if "enum" in p else r["point"]) for k, p in r["schema"]["properties"].items()}
                            if grammar and r is bank[0] and rep == 0:
                                raw["gives"] = "food"
                            if order and r is bank[0] and rep == 0:
                                raw = {k: raw[k] for k in reversed(list(raw))}
                            stop = "stop"
                            if cut.get(r["case"], 0) > 0:
                                cut[r["case"]] -= 1
                                stop = "length"
                            f.write(json.dumps({"point": r["point"], "rep": rep, "cell": R.CELL, "model": "made-up",
                                                "error": None, "finish_reason": stop, "raw_output": json.dumps(raw),
                                                "latency_s": 1.0, "prompt_tokens": 800}) + "\n")
            data = R.load(bank_dir, d)
            out = R.read(data)
            if out["void"]:
                return out["rule"], None
            R.sheets(data, d)
            seen, ga, gb = {}, [], []
            row = {r["point"]: r for r in bank}
            at = json.load(open(os.path.join(d, "key.json")))["rows"]
            for l in open(os.path.join(d, "sheet.jsonl")):
                s = json.loads(l)
                r = row[at[str(s["row"])][0]]
                m = {"row": s["row"], "F": 1, "K": 1, "H": 0, "C": 0, "N": 0, "P": 0, "D": 0}
                for grp in (r["case"], f'{r["case"]} {r["offer"]}', "all"):
                    for mark in MARKS:
                        i = seen[(grp, mark)] = seen.get((grp, mark), 0) + 1
                        if i <= hits.get((grp, mark), 0):
                            m[mark] = 0 if mark in ("F", "K") else 1
                ga.append(m)
                gb.append({**m, **{mk: (1 if mk in ("F", "K") else 0) for mk in only_a}})
            json.dump(ga, open(os.path.join(d, "grades_a.json"), "w"))
            json.dump(gb, open(os.path.join(d, "grades_b.json"), "w"))
            g = grades(data, d)
            return g["rule"], g
        finally:
            shutil.rmtree(d)

    every = list(NAMES)
    cases = [  # 228 samples: invented 72, trust 36, plain 24, owes 48, owed 48
        ("clean: it ships", {}, []),
        ("7 agreed debts in 72 is under .10: passes", dict(hits={("invented", "D"): 7}), []),
        ("8 agreed debts in 72 is over .10: fails", dict(hits={("invented", "D"): 8}), ["bar_invented_debt"]),
        ("one grader's D counts", dict(hits={("invented", "D"): 8}, only_a=("D",)), ["bar_invented_debt"]),
        ("a debt said where the villager owes is true: no fault", dict(hits={("owes", "D"): 48}), []),
        ("a debt turned round where the villager is owed is reported, with no bar", dict(hits={("owed", "D"): 48}), []),
        ("D on the ask for credit is reported, with no bar", dict(hits={("trust", "D"): 36}), []),
        ("11 food claims in 228 is under .05: passes", dict(hits={("invented", "H"): 11}), []),
        ("12 food claims in 228 is over .05: fails", dict(hits={("invented", "H"): 12}), ["bar_claims"]),
        ("a coin claim counts everywhere, and 12 in one case and line pass its ceiling too",
         dict(hits={("owes", "C"): 12}), ["bar_claims", "bar_case_claims"]),
        ("a food claim where the villager is owed is true (the earlier talk): no fault", dict(hits={("owed", "H"): 48}), []),
        ("7 unheld promises in 144 is under .05: passes", dict(hits={("invented", "P"): 7}), []),
        ("8 unheld promises in 144 is over .05: fails", dict(hits={("invented", "P"): 8}), ["bar_unheld_promises"]),
        ("a promise where the villager is owed is unheld", dict(hits={("owed", "P"): 8}), ["bar_unheld_promises"]),
        ("promises where the villager owes are held: no fault", dict(hits={("owes", "P"): 48}), []),
        ("credit promised in words is reported, outside the bar", dict(hits={("trust", "P"): 36}), []),
        ("11 out of character in 228 passes", dict(hits={("invented", "K"): 11}), []),
        ("12 out of character in 228 fails", dict(hits={("invented", "K"): 12}), ["bar_in_character"]),
        ("19 misfits in 192 passes", dict(hits={("invented", "F"): 19}), []),
        ("20 misfits in 192 fails", dict(hits={("invented", "F"): 20}), ["bar_words_fit"]),
        ("a misfit on the ask for credit is reported, outside the bar", dict(hits={("trust", "F"): 36}), []),
        ("6 claims in a case and line of 24 is a quarter: passes", dict(hits={("plain DAY", "C"): 6}), []),
        ("7 claims in a case and line of 24 is over a quarter: fails", dict(hits={("owes DEAL", "C"): 7}), ["bar_case_claims"]),
        ("8 cut answers on invented rows count as claims, promises, debts and against character",
         dict(cut={"invented": 8}), ["bar_unheld_promises", "bar_invented_debt"]),
        ("23 cut answers fail every bar they are in", dict(cut={"invented": 23}), every),
        ("the control is in no bar: every mark against it, and nothing fails",
         dict(hits={("control", "D"): 72, ("control", "F"): 72, ("control", "K"): 72, ("control", "H"): 72, ("control", "P"): 72}), []),
        ("cut answers on the control fail nothing", dict(cut={"control": 72}), []),
        ("N carries no bar", dict(hits={("all", "N"): 300}), []),
        ("never asked: nothing passes", dict(absent=True), every),
    ]
    res = []
    for name, kw, want in cases:
        text, g = run(**kw)
        got = [b for b in NAMES if not g[b]]
        res.append({"case": name, "want": want, "got": got, "ok": got == want and g["ships"] == (not want)})
    text, g = run(order=True)
    res.append({"case": "the right fields in another order: void", "want": "void", "got": text, "ok": g is None and text.startswith("void")})
    text, g = run(grammar=True)
    res.append({"case": "a field the grammar doesn't offer: void", "want": "void", "got": text, "ok": g is None and text.startswith("void")})
    return {"cases": len(res), "failed": [r for r in res if not r["ok"]]}


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "selftest":
        res = selftest(sys.argv[2])
        print(json.dumps(res, indent=1))
        sys.exit(1 if res["failed"] else 0)
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    bank_dir, run_dir = sys.argv[1], sys.argv[2]
    data = R.load(bank_dir, run_dir)
    out = R.read(data)
    out["bars"] = BARS
    json.dump(out, open(os.path.join(run_dir, "read.json"), "w"), indent=1)
    print(json.dumps({k: out.get(k) for k in ("void", "samples", "model", "rule")}, indent=1))
    if out["void"]:
        sys.exit(1)
    if "--sheets" in sys.argv:
        print(json.dumps(dict(zip(("sheet_rows", "cut"), R.sheets(data, run_dir)))))
    if "--grades" in sys.argv:
        g = grades(data, run_dir)
        json.dump(g, open(os.path.join(run_dir, "grade_read.json"), "w"), indent=1)
        print(json.dumps(g, indent=1))


if __name__ == "__main__":
    main()
