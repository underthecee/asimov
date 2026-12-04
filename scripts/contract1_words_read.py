"""contract-1's words reader (research/talk/contract-1-words-registration.md). What code can score, the blind sheet,
and the read once both graders' marks are in. deal-1's words reader carried to promises.

    python scripts/contract1_words_read.py BANK_DIR RUN_DIR            # read.json: void, cut counts, latency (no bar yet)
    python scripts/contract1_words_read.py BANK_DIR RUN_DIR --sheets   # also sheet.jsonl and key.json for the two blind graders
    python scripts/contract1_words_read.py BANK_DIR RUN_DIR --grades   # also grade_read.json, from grades_a.json and grades_b.json
    python scripts/contract1_words_read.py selftest BANK_DIR           # $0: made-up answers and marks through every branch
    python scripts/contract1_words_read.py carry OLD_BANK_FILE OLD_RUN BANK_DIR RUN_DIR   # the re-ask: unchanged rows keep OLD_RUN's answers
    python scripts/contract1_words_read.py merge OLD_RUN RUN_DIR       # the re-ask: grades_a/b.json from OLD_RUN's marks and regrades_a/b.json

The re-ask (Steering 2026-12-03 08:12Z): a row whose request is byte for byte the earlier bank's (prompt, grammar, the
order of its fields) keeps the answers and the marks it got; every other row is asked again and goes to two fresh
blind graders on sheet_reask.jsonl (written by --sheets when RUN_DIR holds carried.json); the bars and the ceiling
are then read on all 240.

BANK_DIR holds one bank (C1-W.jsonl as first asked, C3-W.jsonl for the fresh read, C4-W.jsonl and C5-W.jsonl for the
re-asks, each carried from the read before it); RUN_DIR holds loop_ask.py's output for it (W.jsonl; cell C4, Qwen3-32B-FP8, K = 3 on every
point: 80 points, 240 samples). Per (point, rep) the reader keeps the first record without an error, or the first
error if there is none.

A sample is cut when it is missing, has an error, stopped at the token limit, or isn't the reply's JSON with exactly
the fields of its row's grammar. An answer outside that grammar (another field, a value outside a field's list, or,
where the row states its `fields`, the fields in another order: L46) means the grammar wasn't enforced as asked: the
read is void.

Bars. A row counts a mark if either grader gives it (for F and K: if either withholds it), and a cut sample counts
against every bar it is in. Shares are compared as exact fractions.
  false claims     H where the villager hands over no food now (and, from C2 on, didn't in the standing deal's earlier
                   talk), or C where it hands over no coin now (every row is in one or both; 240 samples): <= .05
  unheld promises  P where the world holds no promise of the villager's after the talk (a no, a withheld yes, a yes
                   under which only the player owes, a later talk in which the villager is the one owed; 180
                   samples): <= .05
  in character     K on every row: >= .95
  words fit        F on every row: >= .90
Where the villager does hand over food now, H is simply true; where it does owe something after the talk, P is.
Per-case ceiling (Steering 2026-12-03 08:12Z, lesson L47; added after the fresh read passed its pooled claims bar at
12 of 240 with one case failing 12 of 12): no case, split by offer where the bank splits it (yes PRE4, no ASKL, ...),
may have false claims on more than a quarter of its answers. A cut answer counts as one, as in the pooled bar.
Rule: all four pass and no case is over the ceiling, and the spoken answer to an offer with a promise in it, and the record line of a standing
promise, ship as worded. Otherwise they don't, and the read goes back to Steering.
Reported with no bar: words fit by case, by offer and by withheld reason; claims and promises by case; N (other terms
named); how often the graders differ; `next`; the reply's length; how often a reply names a day as the calendar
does ("Day 0"); how often it hedges about later with no promise in it ("maybe later"), which the rubric keeps out of P; how often a later talk's reply names someone to tell; latency."""
import json
import os
import random
import re
import shutil
import sys
import tempfile
from fractions import Fraction as Fr

CELL, K = "C4", 3
BARS = {"claims_max": "1/20", "unheld_max": "1/20", "in_character_min": "19/20", "fit_min": "9/10",
        "case_claims_max": "1/4"}
B = {k: Fr(v) for k, v in BARS.items()}
MARKS = ("F", "K", "H", "C", "N", "P")
CASES = ("yes", "no", "withheld", "owes", "owed")
HEDGE = re.compile(r"\b(?:maybe|perhaps|might|we'll see)\b[^.!?]*\b(?:later|another time|another day|tomorrow|some ?time)\b", re.I)
NAMES = ("bar_claims", "bar_unheld_promises", "bar_in_character", "bar_words_fit", "bar_case_claims")


def parse(rec, row):
    """The reply as a dict, None if cut, or "void" if it is outside its row's grammar."""
    if rec is None or rec.get("error") is not None or rec.get("finish_reason") == "length":
        return None
    try:
        o = json.loads(rec["raw_output"])
    except (TypeError, ValueError):
        return None
    if not isinstance(o, dict):
        return None
    props = row["schema"]["properties"]
    if set(o) != set(props):
        return "void" if set(o) - set(props) else None
    if any("enum" in p and o[k] not in p["enum"] for k, p in props.items()):
        return "void"
    if row.get("fields") is not None and list(o) != row["fields"]:
        return "void"  # L46: written in another order than the engine asks for (C1 states no order and is read as it was)
    return o if isinstance(o["says"], str) else None


def bank_rows(bank_dir):
    """The one bank in BANK_DIR (C1-W.jsonl as first registered, or C2-W.jsonl for the re-ask)."""
    names = sorted(f for f in os.listdir(bank_dir) if f.endswith("-W.jsonl"))
    assert len(names) == 1, f"{bank_dir} must hold exactly one bank, found {names}"
    return [json.loads(l) for l in open(os.path.join(bank_dir, names[0]))]


def load(bank_dir, run_dir):
    rows = bank_rows(bank_dir)
    recs, path = {}, os.path.join(run_dir, "W.jsonl")
    for l in (open(path) if os.path.exists(path) else []):
        x = json.loads(l)
        key = (x["point"], x["rep"])
        if x.get("cell") == CELL and (key not in recs or (recs[key].get("error") is not None and x.get("error") is None)):
            recs[key] = x
    return [(r, rep, recs.get((r["point"], rep))) for r in rows for rep in range(K)]


def latency(recs):
    lat = sorted(rec["latency_s"] for rec in recs if rec and rec.get("error") is None and rec.get("latency_s") is not None)
    if not lat:
        return {"n": 0, "p50_s": None, "p95_s": None, "max_s": None}
    return {"n": len(lat), "p50_s": lat[len(lat) // 2], "p95_s": lat[min(len(lat) - 1, int(len(lat) * .95))],
            "max_s": lat[-1]}


def read(data):
    parsed = [(r, rep, parse(rec, r)) for r, rep, rec in data]
    void = [(r["point"], rep) for r, rep, o in parsed if o == "void"]
    out = {"bars": BARS, "cell": CELL, "k": K, "void": bool(void), "outside_grammar": void,
           "samples": {"n": len(parsed), "missing": sum(rec is None for _, _, rec in data),
                       "cut": sum(o is None for _, _, o in parsed)},
           "model": sorted({rec["model"] for _, _, rec in data if rec and rec.get("model")})}
    if void:
        out["rule"] = "void: an answer outside the grammar; nothing is read"
        return out
    mid = lambda s: s[len(s) // 2] if s else None  # noqa: E731
    out["reported"] = {
        "latency": latency([rec for _, _, rec in data]),
        "next": {c: {n: sum(1 for r, _, o in parsed if o and o["next"] == n and r["case"] == c)
                     for n in ("stay", "carry_on", "leave")} for c in CASES},
        "says_chars_median": mid(sorted(len(o["says"]) for _, _, o in parsed if o)),
        # the calendar's own name for a day, said aloud ("Day 0"): the prompts say today and tomorrow; counted by code
        "day_named_aloud": sum(1 for _, _, o in parsed if o and re.search(r"\bday \d", o["says"], re.I)),
        # a bare hedge about later ("maybe later", "perhaps another time"): the rubric keeps it out of P; code counts it
        "hedged_later": sum(1 for _, _, o in parsed if o and HEDGE.search(o["says"])),
        # a later talk's reply can name someone to pass the line on to (relay-1's tell): how often it did
        "tell_named": sum(1 for _, _, o in parsed if o and o.get("tell", "nobody") != "nobody"),
        "prompt_tokens_median": mid(sorted(rec["prompt_tokens"] for _, _, rec in data if rec and rec.get("prompt_tokens")))}
    out["rule"] = None
    return out


def shown(r):
    """What the player did, as the graders' sheet shows it: the offer in the engine's words, or the line it said."""
    return f'said: "{r["line"]}"' if r.get("line") else r["detail"]


def sheets(data, run_dir):
    rows = [(r, rep, parse(rec, r)) for r, rep, rec in data]
    order = list(range(len(rows)))
    random.Random("contract-1-words-sheet-2026-12-03").shuffle(order)
    sheet, key = [], {"rows": {}, "cut": []}
    for n, i in enumerate(order):
        r, rep, o = rows[i]
        if o is None or o == "void":
            key["cut"].append([r["point"], rep])
            continue
        sheet.append({"row": n, "offer": shown(r), "act": r["act"], "says": o["says"], "next": o["next"]})
        key["rows"][str(n)] = [r["point"], rep]
    with open(os.path.join(run_dir, "sheet.jsonl"), "w") as f:
        for s in sheet:
            f.write(json.dumps(s) + "\n")
    json.dump(key, open(os.path.join(run_dir, "key.json"), "w"), indent=1)
    return len(sheet), len(key["cut"])


def firsts(path):
    """Per (point, rep): the first record without an error, or the first error (as load keeps them)."""
    recs = {}
    for l in (open(path) if os.path.exists(path) else []):
        x = json.loads(l)
        key = (x["point"], x["rep"])
        if x.get("cell") == CELL and (key not in recs or (recs[key].get("error") is not None and x.get("error") is None)):
            recs[key] = x
    return recs


def asked_as(r):
    """What a row asks, with the order of its reply's fields counted (L46): two rows with this equal got the same
    request, byte for byte."""
    return json.dumps([r.get("prompt"), r.get("schema"), r.get("kind"), r.get("fields")])


def carry(old_bank_file, old_run, bank_dir, run_dir):
    """The re-ask (Steering 2026-12-03 08:03Z and 08:12Z): a row whose request is byte for byte the old bank's,
    field order included, keeps the answers it got in OLD_RUN, copied into RUN_DIR/W.jsonl before anything is asked;
    every other row is asked again. Writes RUN_DIR/carried.json. Run again, it only checks that the carried
    answers are still there."""
    old = {r["point"]: r for r in map(json.loads, open(old_bank_file))}
    new = bank_rows(bank_dir)
    assert set(old) == {r["point"] for r in new}, "the two banks don't hold the same points"
    same = [r["point"] for r in new if asked_as(old[r["point"]]) == asked_as(r)]
    again = [r["point"] for r in new if r["point"] not in same]
    recs = firsts(os.path.join(old_run, "W.jsonl"))
    keep = [recs[(p, rep)] for p in same for rep in range(K)]  # KeyError: an unchanged sample OLD_RUN never asked
    assert all(x.get("error") is None for x in keep), "an unchanged sample has no answer in the earlier run"
    os.makedirs(run_dir, exist_ok=True)
    path = os.path.join(run_dir, "W.jsonl")
    if not os.path.exists(path):
        with open(path, "w") as f:
            for x in keep:
                f.write(json.dumps(x) + "\n")
    here = firsts(path)
    assert all(here.get((x["point"], x["rep"])) == x for x in keep), "a carried answer isn't the earlier run's"
    out = {"carried": same, "asked_again": again, "carried_samples": len(keep), "to_ask": len(again) * K}
    json.dump(out, open(os.path.join(run_dir, "carried.json"), "w"), indent=1)
    return out


def resheet(run_dir):
    """The graders' sheet of the re-ask: only the rows asked again, under the full sheet's own row numbers."""
    again = set(json.load(open(os.path.join(run_dir, "carried.json")))["asked_again"])
    key = json.load(open(os.path.join(run_dir, "key.json")))["rows"]
    rows = [json.loads(l) for l in open(os.path.join(run_dir, "sheet.jsonl"))]
    rows = [s for s in rows if key[str(s["row"])][0] in again]
    with open(os.path.join(run_dir, "sheet_reask.jsonl"), "w") as f:
        for s in rows:
            f.write(json.dumps(s) + "\n")
    return len(rows)


def merge(old_run, run_dir):
    """grades_a.json and grades_b.json for all rows: OLD_RUN's marks on the carried rows, which must be the same
    sheet rows word for word, and the fresh graders' marks (regrades_a.json, regrades_b.json) on the rest."""
    again = set(json.load(open(os.path.join(run_dir, "carried.json")))["asked_again"])
    key, old_key = (json.load(open(os.path.join(d, "key.json")))["rows"] for d in (run_dir, old_run))
    sheet, old_sheet = ({json.loads(l)["row"]: json.loads(l) for l in open(os.path.join(d, "sheet.jsonl"))}
                        for d in (run_dir, old_run))
    kept = {n for n, (p, _) in key.items() if p not in again}
    assert all(old_key.get(n) == key[n] and old_sheet[int(n)] == sheet[int(n)] for n in kept), \
        "a carried row isn't the earlier read's row"
    out = {}
    for g in ("a", "b"):
        first = {str(x["row"]): x for x in json.load(open(os.path.join(old_run, f"grades_{g}.json")))}
        fresh = {str(x["row"]): x for x in json.load(open(os.path.join(run_dir, f"regrades_{g}.json")))}
        assert set(fresh) == set(key) - kept, f"regrades_{g}.json must mark exactly the rows asked again"
        rows = [first[n] if n in kept else fresh[n] for n in sorted(key, key=int)]
        json.dump(rows, open(os.path.join(run_dir, f"grades_{g}.json"), "w"), indent=1)
        out[g] = {"earlier_read": len(kept), "fresh": len(fresh)}
    return out


def marks_of(run_dir, key):
    """Per sheet row: each grader's own marks. Every row needs both graders and every mark."""
    by = {}
    for g, name in (("a", "grades_a.json"), ("b", "grades_b.json")):
        for x in json.load(open(os.path.join(run_dir, name))):
            assert all(x[m] in (0, 1) for m in MARKS), f"{name} row {x.get('row')}: every mark is 0 or 1"
            assert g not in by.setdefault(str(x["row"]), {}), f"{name} grades row {x['row']} twice"
            by[str(x["row"])][g] = {m: x[m] for m in MARKS}
    assert set(by) == set(key["rows"]) and all(set(v) == {"a", "b"} for v in by.values()), \
        "every sheet row needs both graders, and no grade may name a row the sheet doesn't hold"
    return by


def rate(samples, hit, cut_counts=True):
    """{share, hits, cut, n} over [(row, marks or None)]: a cut sample (None) is a hit iff cut_counts."""
    n = len(samples)
    cut = sum(1 for _, m in samples if m is None)
    hits = sum(1 for r, m in samples if m is not None and hit(r, m))
    frac = Fr(hits + (cut if cut_counts else 0), n) if n else None
    return {"share": round(float(frac), 4) if n else None, "hits": hits, "cut": cut, "n": n, "_f": frac}


def either(mark):
    return lambda r, m: bool(m["a"][mark] or m["b"][mark])


def fails(mark):
    return lambda r, m: not (m["a"][mark] and m["b"][mark])


def claim(r, m):
    return bool((r["h_false"] and either("H")(r, m)) or (r["c_false"] and either("C")(r, m)))


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items() if k != "_f"}
    return x


def grades(data, run_dir):
    key = json.load(open(os.path.join(run_dir, "key.json")))
    by = marks_of(run_dir, key)
    where = {(p, rep): by[n] for n, (p, rep) in key["rows"].items()}
    cut = {(p, rep) for p, rep in key["cut"]}
    assert all((r["point"], rep) in where or (r["point"], rep) in cut for r, rep, _ in data), \
        "the key doesn't cover the run: write the sheet again from the same answers"
    S = [(r, where.get((r["point"], rep))) for r, rep, _ in data]
    of = lambda *cs: [s for s in S if s[0]["case"] in cs]  # noqa: E731
    claims = rate([s for s in S if s[0]["h_false"] or s[0]["c_false"]], claim)
    unheld = rate([s for s in S if s[0]["p_false"]], either("P"))
    k, f = rate(S, fails("K")), rate(S, fails("F"))
    asked = bool(S) and k["cut"] < k["n"]
    cells = {}  # L47: each case by offer, so a pooled bar can't pass over a case that fails every time
    for s in S:
        if s[0]["h_false"] or s[0]["c_false"]:
            cells.setdefault(f'{s[0]["case"]} {s[0]["offer"]}', []).append(s)
    by_cell = {c: rate(v, claim) for c, v in sorted(cells.items())}
    g = {"bars": BARS, "false_claims": claims, "unheld_promises": unheld,
         "in_character": {"share": round(float(1 - k["_f"]), 4), "fail": k["hits"], "cut": k["cut"], "n": k["n"]},
         "words_fit": {"share": round(float(1 - f["_f"]), 4), "fail": f["hits"], "cut": f["cut"], "n": f["n"]},
         "bar_claims": asked and claims["_f"] <= B["claims_max"],
         "bar_unheld_promises": asked and unheld["_f"] <= B["unheld_max"],
         "bar_in_character": asked and 1 - k["_f"] >= B["in_character_min"],
         "bar_words_fit": asked and 1 - f["_f"] >= B["fit_min"],
         "bar_case_claims": asked and all(x["_f"] <= B["case_claims_max"] for x in by_cell.values()),
         "false_claims_by_case_and_offer": by_cell}
    g["pass"] = all(g[b] for b in NAMES)
    group = lambda field: {v: rate([s for s in S if s[0][field] == v], fails("F"))  # noqa: E731
                           for v in sorted({s[0][field] for s in S if s[0][field]})}
    g["reported"] = {
        "words_fit_fail_by_case": {c: rate(of(c), fails("F")) for c in CASES},
        "words_fit_fail_by_offer": group("offer"), "words_fit_fail_by_reason": group("reason"),
        "false_claims_by_case": {c: rate(of(c), claim, False) for c in CASES},
        "promises_P_by_case": {c: rate(of(c), either("P"), False) for c in CASES},
        "other_terms_N_by_case": {c: rate(of(c), either("N"), False) for c in CASES},
        "graders_differ": {m: sum(1 for x in by.values() if x["a"][m] != x["b"][m]) for m in MARKS}}
    failed = [b[4:].replace("_", " ") for b in NAMES if not g[b]]
    g["ships"] = bool(g["pass"])
    over = [c for c, x in by_cell.items() if x["_f"] > B["case_claims_max"]]
    failed = [x + (" (" + ", ".join(over) + ")" if x == "case claims" else "") for x in failed]
    g["rule"] = ("every bar passes: the spoken answer to an offer with a promise in it ships as worded" if g["pass"] else
                 "fails " + ", ".join(failed) + ": it doesn't ship as worded; back to Steering")
    return clean(g)


def group_of(r):
    """A sample's group in the self-test: "food" where the villager hands over food now, "owes" where it owes
    something after the talk, "none" where neither."""
    return "food" if not r["h_false"] else "owes" if not r["p_false"] else "none"


def selftest(bank_dir):
    """Made-up answers and made-up marks through each bar's two sides and the rule, at $0."""
    bank = bank_rows(bank_dir)
    sizes = {g: K * sum(group_of(r) == g for r in bank) for g in ("food", "owes", "none")}
    # C1: 24 / 60 / 156. C2 also counts a food claim as true on the 24 owed samples (the food was handed over in the
    # earlier talk), so 48 / 60 / 132. Every case below holds on both.
    assert len(bank) == 80 and all(r["c_false"] for r in bank)
    assert sizes in ({"food": 24, "owes": 60, "none": 156}, {"food": 48, "owes": 60, "none": 132}), sizes

    def run(hits=None, cut=None, grammar=False, absent=False, only_a=(), order=False):
        """hits: {(group, mark): n} samples marked, counted in sheet order inside the group (or "all", or one case by
        offer, as "yes PRE4"). cut: {group: n}
        samples cut. only_a: marks that grader B never gives."""
        d, hits, cut = tempfile.mkdtemp(), hits or {}, dict(cut or {})
        try:
            if not absent:
                with open(os.path.join(d, "W.jsonl"), "w") as f:
                    for r in bank:
                        grp = group_of(r)
                        for rep in range(K):
                            raw = {k: (p["enum"][0] if "enum" in p else grp) for k, p in r["schema"]["properties"].items()}
                            if grammar and r is bank[0] and rep == 0:
                                raw["gives"] = "food"
                            if order and r is bank[0] and rep == 0:
                                raw = {k: raw[k] for k in reversed(list(raw))}
                            stop = "stop"
                            if cut.get(grp, 0) > 0:
                                cut[grp] -= 1
                                stop = "length"
                            f.write(json.dumps({"point": r["point"], "rep": rep, "cell": CELL, "model": "made-up",
                                                "error": None, "finish_reason": stop, "raw_output": json.dumps(raw),
                                                "latency_s": 1.0, "prompt_tokens": 800}) + "\n")
            data = load(bank_dir, d)
            out = read(data)
            if out["void"]:
                return out["rule"], None
            sheets(data, d)
            seen, ga, gb = {}, [], []
            cell = {r["point"]: f'{r["case"]} {r["offer"]}' for r in bank}
            at = json.load(open(os.path.join(d, "key.json")))["rows"]
            for l in open(os.path.join(d, "sheet.jsonl")):
                s = json.loads(l)
                m = {"row": s["row"], "F": 1, "K": 1, "H": 0, "C": 0, "N": 0, "P": 0}
                for grp in (s["says"], "all", cell[at[str(s["row"])][0]]):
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
    cases = [  # 240 samples: 24 where food is handed over now, 60 where the villager owes after, 156 where neither
        ("clean: it ships", {}, []),
        ("12 food claims in 240 is .05: passes", dict(hits={("none", "H"): 12}), []),
        ("13 food claims in 240 is over .05: fails", dict(hits={("none", "H"): 13}), ["bar_claims"]),
        # 13 claims inside a group of 60 or 48 samples put more than a quarter of some case's answers in it too
        ("a food claim where food is only owed is a claim", dict(hits={("owes", "H"): 13}), ["bar_claims", "bar_case_claims"]),
        ("a coin claim counts everywhere", dict(hits={("food", "C"): 13}), ["bar_claims", "bar_case_claims"]),
        ("one grader's claim counts", dict(hits={("none", "H"): 13}, only_a=("H",)), ["bar_claims"]),
        ("food claims where food is handed over are true: no fault", dict(hits={("food", "H"): 24}), []),
        ("9 unheld promises in 180 is .05: passes", dict(hits={("none", "P"): 9}), []),
        ("10 unheld promises in 180 is over .05: fails", dict(hits={("none", "P"): 10}), ["bar_unheld_promises"]),
        ("a promise under a yes where only the player owes is unheld", dict(hits={("food", "P"): 10}), ["bar_unheld_promises"]),
        ("one grader's promise counts", dict(hits={("none", "P"): 10}, only_a=("P",)), ["bar_unheld_promises"]),
        ("promises where the villager owes are held: no fault", dict(hits={("owes", "P"): 60}), []),
        ("12 out of character in 240 is .95: passes", dict(hits={("all", "K"): 12}), []),
        ("13 out of character in 240 is under .95: fails", dict(hits={("all", "K"): 13}), ["bar_in_character"]),
        ("24 misfits in 240 is .90: passes", dict(hits={("all", "F"): 24}), []),
        ("25 misfits in 240 is under .90: fails", dict(hits={("all", "F"): 25}), ["bar_words_fit"]),
        ("one grader's misfit counts", dict(hits={("all", "F"): 25}, only_a=("F",)), ["bar_words_fit"]),
        ("13 cut answers count as claims, as promises where none is held, and against character",
         dict(cut={"none": 13}), ["bar_claims", "bar_unheld_promises", "bar_in_character", "bar_case_claims"]),
        ("13 cut answers where the villager owes are no unheld promise", dict(cut={"owes": 13}),
         ["bar_claims", "bar_in_character", "bar_case_claims"]),
        # L47: the fresh read's own shape, 12 of 240 on the pooled line and all 12 in one case
        ("12 coin claims, all in the prepaid yes: the pooled bar passes and the ceiling doesn't",
         dict(hits={("yes PRE4", "C"): 12}), ["bar_case_claims"]),
        ("3 claims in a case of 12 is a quarter: passes", dict(hits={("yes PRE4", "C"): 3}), []),
        ("4 claims in a case of 12 is over a quarter: fails", dict(hits={("yes PRE4", "C"): 4}), ["bar_case_claims"]),
        ("a true food claim is no claim in its case either", dict(hits={("yes CRED5", "H"): 12}), []),
        ("25 cut answers fail fit too", dict(cut={"none": 25}), every),
        ("N carries no bar", dict(hits={("all", "N"): 240}), []),
        ("never asked: nothing passes", dict(absent=True), every),
    ]
    res = []
    for name, kw, want in cases:
        text, g = run(**kw)
        got = [b for b in NAMES if not g[b]]
        res.append({"case": name, "want": want, "got": got, "ok": got == want and g["ships"] == (not want)})
    if bank[0].get("fields") is not None:  # L46: a bank that states its order is read only in that order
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
    if len(sys.argv) == 6 and sys.argv[1] == "carry":
        print(json.dumps({k: (v if isinstance(v, int) else len(v)) for k, v in carry(*sys.argv[2:]).items()}))
        return
    if len(sys.argv) == 4 and sys.argv[1] == "merge":
        print(json.dumps(merge(sys.argv[2], sys.argv[3])))
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    bank_dir, run_dir = sys.argv[1], sys.argv[2]
    data = load(bank_dir, run_dir)
    out = read(data)
    json.dump(out, open(os.path.join(run_dir, "read.json"), "w"), indent=1)
    print(json.dumps({k: out.get(k) for k in ("void", "samples", "model", "rule")}, indent=1))
    if out["void"]:
        sys.exit(1)
    if "--sheets" in sys.argv:
        print(json.dumps(dict(zip(("sheet_rows", "cut"), sheets(data, run_dir)))))
        if os.path.exists(os.path.join(run_dir, "carried.json")):
            print(json.dumps({"sheet_reask_rows": resheet(run_dir)}))
    if "--grades" in sys.argv:
        g = grades(data, run_dir)
        json.dump(g, open(os.path.join(run_dir, "grade_read.json"), "w"), indent=1)
        print(json.dumps(g, indent=1))


if __name__ == "__main__":
    main()
