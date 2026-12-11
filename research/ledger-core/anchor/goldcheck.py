"""R3 gold check: does the engine's lexicon (asiimov/lexicon.py; lexicon_v1.py here is its first draft) carry every
slot the gold labels set, on every labelled row we hold? A slot gold sets that the words don't carry (by the lexicon)
is a slot R3 would drop when the reader is right: the cost side. In sample: the lists were fitted to these rows.

    python3 -I research/ledger-core/anchor/goldcheck.py PROJECT_FILES [OUT.json]
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # the repo root, for asiimov
from asiimov import lexicon as L  # noqa: E402
from asiimov.contracts import PLAN_HOURS  # noqa: E402

MAP = {"the market": "market", "the plaza": "plaza", "the woods": "woods", "the field": "field", "the workshop": "workshop"}
BUCKET = PLAN_HOURS  # the hours that carry each of plans' times of day, as the engine's plan_anchor reads them


def rows(p):
    with open(p) as f:
        return [json.loads(x) for x in f if x.strip()]


def hour_now(row):
    return int(row["time"].split(":")[0])


def where_ok(where, text, speaker, listener):
    if where in MAP:
        return L.place_carried(MAP[where], text)
    if where == "the speaker's home":
        return L.home_carried("speaker", text, speaker)
    if where == "the listener's home":
        return L.home_carried("listener", text, listener)
    return None  # not said / not on the list: nothing to anchor


def interp(root, out):
    for d in ("read-1", "read-2", "promise-read"):
        for r in rows(os.path.join(root, "results/raw/interpret", d, "rows/rows.jsonl")):
            g, line = r["want"], r["line"]
            act = g["act"] + ("/" + g["by"] if g["act"] in ("promises", "proposes") else "")
            w = where_ok(g["where"], line, r["speaker"], r["listener"])
            if w is not None:
                out["interp", "where " + d, act].append((w, d, r["id"], g["where"], line))
            if g["day"] not in ("not said",):
                out["interp", "day " + d, act].append((L.day_carried(g["day"], line), d, r["id"], g["day"], line))
            if g["hour"] != "not said":
                hs = L.hours_carried(line, hour_now(r))
                out["interp", "hour " + d, act].append((int(g["hour"]) in hs, d, r["id"], g["hour"], line))


def plans(root, out):
    for n in ("rows-3.jsonl", "rows-4.jsonl", "rows-bring.jsonl"):
        for r in rows(os.path.join(root, "research/plans", n)):
            if r.get("come", "yes") != "yes" and n != "rows-bring.jsonl":
                continue
            text = (r["line"] or "") + " \n " + (r["reply"] or "")
            grp = n.replace(".jsonl", "")
            if r["where"] in L.MAP_WORDS:
                out["plans", "where", grp].append((L.place_carried(r["where"], text), n, r["id"], r["where"], text))
            if r["day"] in ("today", "tomorrow", "another day"):
                out["plans", "day", grp].append((L.day_carried(r["day"], text), n, r["id"], r["day"], text))
            if r["time"] in BUCKET:
                hs = L.hours_carried(text, 12)
                out["plans", "time", grp].append((bool(hs & set(BUCKET[r["time"]])), n, r["id"], r["time"], text))
            elif r["time"] == "right away":
                out["plans", "now", grp].append((bool(L.NOW.search(L._norm(text))), n, r["id"], r["time"], text))


def main(root, dest=None):
    out = collections.defaultdict(list)
    interp(root, out)
    plans(root, out)
    report = {}
    for k in sorted(out):
        xs = out[k]
        miss = [x[1:] for x in xs if not x[0]]
        report[" / ".join(k)] = {"n": len(xs), "carried": len(xs) - len(miss), "missed": miss}
        print(f"{' / '.join(k):40s} {len(xs) - len(miss):4d}/{len(xs):<4d}")
        for m in miss[:12]:
            print("      MISS", m[0], m[1], repr(m[2]), "|", m[3][:110].replace("\n", " "))
    if dest:
        json.dump(report, open(dest, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
