"""R4 (say it back; Steering 2026-12-11 14:49Z condition 2): the line a villager would say back for each booking the
engine makes of plans words read 4's readings (rows research/plans/rows-4.jsonl, answers results/raw/plans-1/read-4),
behind the vow gate (contracts.vow_asked, vow_hedged), after R3 (contracts.plan_anchor), plans' own place rule and
vow-hold (contracts.plan_unheld: words naming what the clause can't hold book nothing, and nothing is said back), as
measure_plans.py books them. The line is the engine's
own renderer (contracts.sayback_says) on the clause the booking makes, said at noon (the rows hold no clock, so the
anchor reads them at noon too); a time of day with no hour of its window left is tomorrow's, as plans-1c holds it.
Post hoc on spent rows: it shows the words, and earns nothing.

    python3 -I research/ledger-core/sayback/samples.py PROJECT_FILES [N]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # the repo root, for asiimov
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "anchor"))
from asiimov.contracts import PLAN_WINDOW, plan_unheld, sayback_says, vow_asked, vow_hedged  # noqa: E402
from asiimov.sim_base import TICKS_PER_DAY as D  # noqa: E402
from measure_plans import PLACES, TOD, anchor, held, named, rows  # noqa: E402

NOW = 72  # noon of the first day
BEDTIME = D + 130  # G2's come with no time: by the villager's bedtime tomorrow (21:40 here)


def clause(place, when):
    """The come clause a booking holds: `when` is (days from today, tick of the day) or None."""
    c = {"kind": "come", "what": {}}
    if when is not None:
        days, tod = when
        word = next(w for w, t in TOD.items() if t == tod)
        if days == 0 and PLAN_WINDOW[word][1] <= NOW + 1:
            days, tod = 1, tod  # plans-1c: a time of day with no hour of its window left is tomorrow's
        c.update(at=days * D + max(tod, NOW + 1 if days == 0 else 0), time=word, due=days * D + tod + 6)
    elif place is not None:
        c.update(at=NOW + 4, due=NOW + 10)  # a place with no time of day: gone to at once
    else:
        c["due"] = BEDTIME
    if place is not None:
        c["place"] = place
    return c


def main(root, n="10"):
    rs = {r["id"]: r for r in rows(os.path.join(root, "research/plans/rows-4.jsonl"))}
    out = []
    for x in rows(os.path.join(root, "results/raw/plans-1/read-4/answers.jsonl")):
        r = rs[x["id"]]
        if x.get("error") or r["come"] != "yes" or not vow_asked(r["line"]) or vow_hedged(r["reply"]):
            continue  # the vow gate (engine 119): a reply is read only where the line asks and the reply holds nothing back
        try:
            read = json.loads(x["raw_output"])
        except ValueError:
            continue
        if read.get("come") != "yes":
            continue
        where = read.get("where")
        where = where if where in PLACES and named(where, r["line"], r["reply"]) else None
        a, _ = anchor(read, r["line"], r["reply"])
        place, when = held(where, a.get("day"), a.get("time"))
        word = None if when is None else next(w for w, t in TOD.items() if t == when[1])
        if plan_unheld(a, r["line"], r["reply"], place, word):
            continue  # vow-hold: words only, nothing booked, nothing said back
        out.append((x["id"], r["line"], r["reply"], sayback_says(clause(place, when), NOW, D)))
    shapes = {}
    for o in out:
        shapes.setdefault(o[3].split(" you", 1)[0] + (" at a time" if any(w in o[3] for w in
                          ("morning", "noon", "afternoon", "dusk", "night")) else ""), []).append(o)
    pick, k = [], int(n)
    while len(pick) < min(k, len(out)):  # round robin over the shapes, in row order
        for s in sorted(shapes):
            if shapes[s] and len(pick) < k:
                pick.append(shapes[s].pop(0))
    print(f"{len(out)} bookings of {sum(1 for _ in rs)} rows; {len(pick)} shown")
    for i, line, reply, said in sorted(pick):
        print(f"| {i} | {line} | {reply} | {said} |")


if __name__ == "__main__":
    main(*sys.argv[1:])
