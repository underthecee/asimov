"""R3 on the player's own promises: what two-way would book from each reading we hold (interpret read 2: Gemma 4 31B,
Qwen4-35B-A3B, Qwen3-32B; the promise read: Gemma), before and after R3 drops the slots the line doesn't
carry (the engine's sim_twoway.tw_anchor and asiimov/lexicon.py; lexicon_v1.py here is the first draft). The booking is the promise read's `book` (research/interpret/promise-read/read.py), applied to gold and to
each reading alike. Post hoc on spent rows: it informs and earns nothing (Steering 10:59Z).

    python3 -I research/ledger-core/anchor/measure_twoway.py PROJECT_FILES [OUT.json]
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # the repo root, for asiimov
from asiimov import interpret as I  # noqa: E402
from asiimov.sim_twoway import tw_anchor  # noqa: E402

NS = I.NO_PLACE
MAP = {v: k for k, v in I.PLACE_WORDS.items()}  # "the market" -> "market"
COME, HANDS = ("visit", "meeting"), ("food", "coin")


def rows(p):
    with open(p) as f:
        return [json.loads(x) for x in f if x.strip()]


def where_name(w, row):
    return I.home(row["speaker"]) if w == "the speaker's home" else I.home(row["listener"]) if w == "the listener's home" else w


def hour_now(row):
    return int(row["time"][:2])


def book(r, row):
    """research/interpret/promise-read/read.py `book`, as registered."""
    if r["sure"] != "clear" or r["act"] != "promises" or r["by"] != "speaker":
        return ()
    day = I.resolve_day(r["day"], r["hour"], hour_now(row))
    if r["what"] in COME:
        return (("come", "come", None, r["where"], day, r["hour"]),)
    if r["what"] in HANDS:
        return (("hand", r["what"], r["count"], r["where"], day, r["hour"]),)
    return ()


def anchor(r, row):
    """R3: the reading with every slot the line doesn't carry dropped to "not said"; and which were dropped."""
    return tw_anchor(r, row["line"], row["speaker"], row["listener"], hour_now(row))


def parse(raw, row):
    try:
        x = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(x, dict) or any(not isinstance(x.get(k), str) for k in I.FIELDS):
        return None
    return {k: x[k] for k in I.FIELDS}


def score(read_dir, root):
    rs = {r["id"]: r for r in rows(os.path.join(root, "results/raw/interpret", read_dir, "rows/rows.jsonl"))}
    recs = [x for x in rows(os.path.join(root, "results/raw/interpret", read_dir, "read.jsonl")) if not x.get("void")]
    res = collections.defaultdict(collections.Counter)
    cases = collections.defaultdict(list)
    for x in recs:
        row = rs.get(x["id"])
        if row is None:
            continue
        gold = {k: str(v) for k, v in row["want"].items()}
        gold["where"] = where_name(gold["where"], row)
        g = book(gold, row)
        r = parse(x.get("raw"), row)
        key = f"{read_dir} {x['model']} rep{x['rep']}"
        c = res[key]
        c["rows"] += 1
        if g:
            c["gold books"] += 1
        if r is None:
            c["out of form"] += 1
            continue
        a, dropped = anchor(r, row)
        for name, rr in (("before", r), ("after", a)):
            b = book(rr, row)
            if b and not g:
                c[f"{name}: false"] += 1
            elif b and b != g:
                c[f"{name}: wrong slot"] += 1
                if name == "after" or not dropped:
                    cases[f"{key} {name} wrong slot"].append((row["id"], row["line"], b, g))
            elif g and not b:
                c[f"{name}: missed"] += 1
            elif g and b == g:
                c[f"{name}: right"] += 1
        if dropped and book(r, row):
            c["readings booking with a slot dropped"] += 1
            fixed, broke = book(r, row) != g and book(a, row) == g, book(r, row) == g and book(a, row) != g
            c["  of them fixed"] += fixed
            c["  of them broken"] += broke
            if broke or fixed:
                cases[f"{key} {'fixed' if fixed else 'BROKEN'}"].append((row["id"], row["line"], dropped, book(r, row), g))
    return res, cases


def main(root, dest=None):
    out = {}
    for d in ("read-2", "promise-read"):
        res, cases = score(d, root)
        for k in sorted(res):
            print(k, dict(sorted(res[k].items())))
            out[k] = dict(res[k])
        for k in sorted(cases):
            print("  ", k, len(cases[k]))
            for c in cases[k][:8]:
                print("      ", c)
        out[d + " cases"] = {k: v for k, v in cases.items()}
    if dest:
        json.dump(out, open(dest, "w"), indent=1, default=str)


if __name__ == "__main__":
    main(*sys.argv[1:])
