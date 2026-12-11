"""R3 on plans' come reading (the target world's villager comes): what the engine would hold of each reading of plans
words reads 3 and 4 (research/plans/read.py `held`, with read 4's place guard), before and after the engine's R3
(contracts.plan_anchor, asiimov/lexicon.py) drops a day or a time of day the two lines don't carry (an unheld tomorrow
or later day falls back to today, plans' own default; an unheld time to "no time said"). Post hoc on spent rows: it
informs and earns nothing. "dropped a time the words named" counts Steering 13:33Z's condition 2: a veto of a time on
a row whose gold names one, each a lost time, never a pass.

    python3 -I research/ledger-core/anchor/measure_plans.py PROJECT_FILES
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # the repo root, for asiimov
from asiimov.contracts import plan_anchor  # noqa: E402

PLACES = ("market", "plaza", "woods", "field", "workshop")
TOD = {"morning": 48, "noon": 72, "afternoon": 90, "dusk": 108, "night": 120}


def rows(p):
    with open(p) as f:
        return [json.loads(x) for x in f if x.strip()]


def held(where, day, time):
    if day in ("another day", "a later day") or (day == "tomorrow" and time not in TOD):
        return None, None
    return (where if where in PLACES else None), ((int(day == "tomorrow"), TOD[time]) if time in TOD else None)


def named(place, *lines):
    return any(re.search(rf"\b{re.escape(place)}s?\b(?!\s+day)", x or "", re.I) for x in lines)


def anchor(out, line, reply):
    return plan_anchor(out, line, reply, 12)  # the rows hold no clock: noon, as the gold check reads them


def main(root):
    for n, d in (("rows-3.jsonl", "read-3"), ("rows-4.jsonl", "read-4")):
        rs = {r["id"]: r for r in rows(os.path.join(root, "research/plans", n))}
        c, cases = collections.Counter(), []
        for x in rows(os.path.join(root, "results/raw/plans-1", d, "answers.jsonl")):
            r = rs[x["id"]]
            if x.get("error") or r["come"] != "yes":
                continue
            try:
                out = json.loads(x["raw_output"])
            except ValueError:
                continue
            if out.get("come") != "yes":
                continue
            text = r["line"] + " \n " + r["reply"]
            where = out.get("where")
            where = where if where in PLACES and named(where, r["line"], r["reply"]) else None
            want = held(r["where"], r["day"], r["time"])
            a, dropped = anchor(out, r["line"], r["reply"])
            before, after = held(where, out.get("day"), out.get("time")), held(where, a.get("day"), a.get("time"))
            c["yes rows read yes"] += 1
            c["before: held as gold"] += before == want
            c["after: held as gold"] += after == want
            c["before: another place or time held"] += any(h is not None and h != w for h, w in zip(before, want))
            c["after: another place or time held"] += any(h is not None and h != w for h, w in zip(after, want))
            if dropped:
                c["dropped a slot"] += 1
                if "time" in dropped and r["time"] in TOD:
                    c["dropped a time the words named (lost)"] += 1
                if "day" in dropped and r["day"] in ("tomorrow", "a later day", "another day"):
                    c["dropped a day the words named (lost)"] += 1
                if before != after:
                    cases.append((x["id"], "FIXED" if after == want else "BROKEN" if before == want else "changed",
                                  dropped, text.replace("\n", "|"), before, after, want))
        print(d, dict(c))
        for cs in cases:
            print("    ", cs)


if __name__ == "__main__":
    main(*sys.argv[1:])
