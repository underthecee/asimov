"""Phase 4 step 1 on a paid run's logs (the mind thread, 2026-12-11; frozen before any log of the run is read and named
by sha256 in results/raw/mind/paid-run-2/registration.md, project files): how the promises villagers owe were decided
and how they ended, per living villager-day, and step 1's bars read from the log alone.

Usage: python3 p4_paid.py --checkout CO WORLD_DIR [WORLD_DIR ...]
  CO: the run's commit checked out (its invariants.cause_violations reads each log). Each WORLD_DIR holds
  events.jsonl.gz and summary.json (research/mind/paid_run.py's). Prints one JSON line per world, then one per arm
  (worlds pooled by summary.json's arm, cause and memory_days).

A villager's promise is a clause of a booked contract (kind `contract`) that a villager owes: its `by` is not the body
the player held when it was booked (`possess`/`release`) and it is not the player's half of a meeting (`mine`).
  owed        such clauses, by kind (come, hand, ...)
  asked       `deciding` events (a promise put to a villager to decide on its own turn)
  decided     `resolved` events by cause and keeps ("chose:1", "word:1", "clash:0", ...); `weighed` (the old keep roll)
              by keeps ("roll:1", "roll:0")
  ended       `kept`; `breach` by why and the cause it carries ("wouldn't:chose", "couldn't:-", "late:-"); `mended`
              (of those breaches); only events about a villager's promise
  per_vd      decided (resolved + weighed), kept and broken per living villager-day (living villagers: those the living
              stake names; days: (last tick + 1) / TICKS_PER_DAY, as ab_measures.py counts them)
  keep_share  of `chose` decisions, the share that keep (Steering 13:49Z: keeping is "neither always nor never")
  bars        where the key is on: `weighed` 0, breaches carrying a mend roll 0, cause_violations over the log 0
"""
import argparse
import collections
import gzip
import json
import os
import sys


def read(wdir):
    with gzip.open(os.path.join(wdir, "events.jsonl.gz"), "rt") as f:
        return [json.loads(line) for line in f if line.strip()]


def measure(wdir, tpd, violations, Event):
    ev = read(wdir)
    with open(os.path.join(wdir, "summary.json")) as f:
        summ = json.load(f)
    pop = ev[0]["data"]["population"]
    stakes = pop.get("stakes") or {}
    on = bool((stakes.get("contracts") or {}).get("cause"))
    cfg = stakes.get("living")
    ids = {a["id"] for a in pop["agents"]}
    living = (ids if cfg["who"] == "all" else set(cfg["who"])) if cfg else set()
    days = (ev[-1]["tick"] + 1) / tpd
    held, owed, theirs, broke = None, collections.Counter(), set(), set()
    k = collections.Counter()
    decided, ended = collections.Counter(), collections.Counter()
    for e in ev:
        d = e["data"]
        if e["kind"] in ("possess", "release"):
            held = d.get("agent") if e["kind"] == "possess" else None
        elif e["kind"] == "contract":
            for i, c in enumerate(d.get("clauses") or []):
                if c.get("mine") or c.get("by") == held or c.get("by") not in ids:
                    continue
                theirs.add((e["id"], i))
                owed[c.get("kind")] += 1
        key = (d.get("contract"), d.get("clause"))
        if e["kind"] == "deciding":
            k["asked"] += 1
        elif e["kind"] == "resolved" and key in theirs:
            decided[f"{d['cause']}:{d['keeps']}"] += 1
        elif e["kind"] == "weighed" and key in theirs:
            decided[f"roll:{d['keeps']}"] += 1
        elif e["kind"] == "kept" and key in theirs:
            ended["kept"] += 1
        elif e["kind"] == "breach" and key in theirs:
            ended[f"breach {d.get('why')}:{d.get('cause', '-')}"] += 1
            k["mend_rolls"] += "mend_roll" in d
            broke.add(e["id"])
        elif e["kind"] == "mended" and d.get("breach") in broke:
            ended["mended"] += 1
        k["weighed_all"] += e["kind"] == "weighed"
    vd = len(living) * days
    n_dec = sum(decided.values())
    broken = sum(v for x, v in ended.items() if x.startswith("breach"))
    chose = [decided["chose:1"], decided["chose:0"]]
    row = {"world": os.path.basename(os.path.normpath(wdir)), "arm": summ.get("arm"), "cause": on,
           "memory_days": bool((stakes.get("memory") or {}).get("days")), "seed": summ.get("seed"),
           "living": len(living), "days": round(days, 3), "owed": dict(owed), "asked": k["asked"],
           "decided": dict(sorted(decided.items())), "ended": dict(sorted(ended.items())),
           "per_vd": {"decided": round(n_dec / vd, 4) if vd else None, "kept": round(ended["kept"] / vd, 4) if vd else None,
                      "broken": round(broken / vd, 4) if vd else None},
           "keep_share": {"chose": sum(chose), "keeps": chose[0],
                          "share": round(chose[0] / sum(chose), 3) if sum(chose) else None}}
    if on:
        bad = violations([Event(**x) for x in ev])
        row["bars"] = {"weighed": k["weighed_all"], "mend_rolls": k["mend_rolls"], "cause_violations": len(bad),
                       "first": bad[:3]}
    return row, vd


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", required=True)
    ap.add_argument("worlds", nargs="+")
    a = ap.parse_args(argv)
    sys.path.insert(0, a.checkout)
    from asiimov.events import Event
    from asiimov.invariants import cause_violations
    from asiimov.sim import TICKS_PER_DAY
    arms = collections.defaultdict(lambda: {"worlds": 0, "vd": 0.0, "decided": collections.Counter(),
                                            "ended": collections.Counter(), "asked": 0, "bars": collections.Counter()})
    for w in a.worlds:
        row, vd = measure(w, TICKS_PER_DAY, cause_violations, Event)
        print(json.dumps(row))
        s = arms[(row["arm"], row["cause"], row["memory_days"])]
        s["worlds"] += 1
        s["vd"] += vd
        s["asked"] += row["asked"]
        s["decided"].update(row["decided"])
        s["ended"].update(row["ended"])
        s["bars"].update({x: v for x, v in (row.get("bars") or {}).items() if x != "first"})
    for (arm, cause, mdays), s in sorted(arms.items(), key=lambda x: str(x[0])):
        dec, end, vd = s["decided"], s["ended"], s["vd"]
        broken = sum(v for x, v in end.items() if x.startswith("breach"))
        chose = dec["chose:1"] + dec["chose:0"]
        print(json.dumps({"arm": arm, "cause": cause, "memory_days": mdays, "worlds": s["worlds"],
                          "villager_days": round(vd, 2), "asked": s["asked"], "decided": dict(sorted(dec.items())),
                          "ended": dict(sorted(end.items())),
                          "per_vd": {"decided": round(sum(dec.values()) / vd, 4), "kept": round(end["kept"] / vd, 4),
                                     "broken": round(broken / vd, 4)} if vd else None,
                          "keep_share": {"chose": chose, "keeps": dec["chose:1"],
                                         "share": round(dec["chose:1"] / chose, 3) if chose else None},
                          "bars": dict(s["bars"]) if cause else None}))


if __name__ == "__main__":
    main()
