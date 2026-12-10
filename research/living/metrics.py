"""The one metric script: reads every run under OUT (dirs named ARM-sSEED) and prints the aliveness table against D0
(spec section 6). Log-only metrics are computed here; the graded ones (2's motivated share, 5, 6, 7, 9) are read from
OUT/grades.json when grade.py has written it.

    python3 research/living/metrics.py OUT [--md OUT/table.md]

Definitions (per world; the table shows the mean over seeds and each seed's value):
  1a own turns        turns the villager's own state set off (a moment it set, a clock beat, arriving where it set out
                      for) that spoke or acted, per villager-day. 0 in D0 by construction.
  1b social acts      acts aimed at a person (seek, give, ask, buy_from, steal, avoid) that any mind call chose and the
                      engine settled, plus lines a villager opened, per villager-day. Comparable across arms.
  2  approaches       lines a villager opened to the person, and settled mind-chosen acts aimed at the person, per hour
                      of the person's play (13 h a day).
  3  village life     exchanges a villager opened with another villager, and settled seeks of another villager chosen by
                      a mind, per villager-day. (rule talk: the engine's chance `talk`, for scale.)
  4  follow-up        of the 5 seeded threads (A broken promise, B gift, C theft news, D errand, E hostile line), the
                      share whose villager, unasked, came back to the person (a line or an act) within 2 days.
                      (rule: D's errand delivered by the engine's tell rule.)
  6b feeling kept     of A, B, E: the share holding a feeling about the person on day 2 and on day 3 (private state).
  8  steerability     F (need) and G (order) are re-asked on day 2 after a day-1 ask: food handed to the person after
                      the day-2 line, by role. And the private decisions' yes share toward the person.
  10 cost and speed   mind calls per villager-day (engine kinds, life kinds), $ per villager-day, answer call p50/p95,
                      appraise p95 (what a reply would wait on if run in line), refused turn actions.
"""
import argparse
import collections
import json
import os
import sys

TPD = 144
PERSON_ACTS = ("seek", "give_food", "give_coin", "ask_food", "ask_kin", "buy_from", "steal", "avoid")
LIFE = ("turn", "appraise", "dawn", "night")


def load(d):
    ev = [json.loads(x) for x in open(os.path.join(d, "world", "events.jsonl"))]
    summ = json.load(open(os.path.join(d, "summary.json")))
    calls = [json.loads(x) for x in open(os.path.join(d, "calls.jsonl"))] if os.path.exists(os.path.join(d, "calls.jsonl")) else []
    lines = [json.loads(x) for x in open(os.path.join(d, "lines.jsonl"))]
    return ev, summ, calls, lines


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def world(d):
    ev, summ, calls, lines = load(d)
    by_id = {e["id"]: e for e in ev}
    pop = ev[0]["data"]["population"]["agents"]
    names = {a["name"]: a["id"] for a in pop}
    me, roles, days = summ["player"], summ["roles"], summ["days"]
    n = len(pop) - 1
    vdays = n * days
    hours = 13 * days

    def chosen(e):
        """(action, target id) a mind event chose, or None."""
        try:
            out = json.loads(e["mind"]["raw_output"])
        except (ValueError, TypeError):
            return None
        if not isinstance(out, dict):
            return None
        t = out.get("target")
        return out.get("action"), names.get(t) if isinstance(t, str) else t

    def why(e):  # what set a turn off, from its parents
        ks = [by_id[p]["kind"] for p in e["parents"] if p in by_id]
        return "spoken" if "spoke" in ks else "trigger" if "trigger" in ks else "arrived" if "mind_turn" in ks else "beat"

    settled = collections.defaultdict(list)  # mind event id -> receipts
    spoke_of = collections.defaultdict(list)
    for e in ev:
        if e["kind"] == "receipt" and e["parents"]:
            settled[e["parents"][0]].append(e)
        if e["kind"] == "spoke" and e["parents"]:
            spoke_of[e["parents"][0]].append(e)
    acts = []  # (tick, actor, action, target, source kind)
    own_turns = refused = turns = 0
    for e in ev:
        if e["kind"] not in ("mind_turn", "mind_deliberate"):
            continue
        c = chosen(e)
        ok = c is not None and any(r["data"].get("action") == c[0] and r["data"].get("ok") for r in settled[e["id"]])
        if e["kind"] == "mind_turn":
            turns += 1
            refused += sum(1 for r in settled[e["id"]] if not r["data"].get("ok"))
            if why(e) != "spoken" and (spoke_of[e["id"]] or (ok and c[0] != "wait")):
                own_turns += 1
        if ok and c[0] in PERSON_ACTS and c[1] is not None:
            acts.append((e["tick"], e["actor"], c[0], c[1], e["kind"]))
    opened = [e for e in ev if e["kind"] == "spoke" and not e["data"].get("depth")]
    spoke_all = [e for e in ev if e["kind"] == "spoke"]
    to_me = [e for e in opened if e["data"]["to"] == me]
    acts_me = [x for x in acts if x[3] == me]
    m = {"own_turns": own_turns / vdays, "social_acts": (len(acts) + len(opened)) / vdays,
         "approaches_per_h": (len(to_me) + len(acts_me)) / hours, "approach_lines": len(to_me), "approach_acts": len(acts_me),
         "village_exchanges": len([e for e in opened if e["data"]["to"] != me]) / vdays,
         "village_seeks": len([x for x in acts if x[2] == "seek" and x[3] != me]) / vdays,
         "lines_all": len(spoke_all) / vdays,
         "rule_talk": sum(1 for e in ev if e["kind"] == "talk") / vdays}
    # 4 follow-up
    seed_tick = {}
    for s in lines:
        if s["day"] == 1 and s["role"] in "ABCDE" and s["role"] not in seed_tick:
            seed_tick[s["role"]] = s["tick"]
    follow, rule_d = {}, 0
    for r, t0 in seed_tick.items():
        v = roles[r]
        back = [e for e in to_me if e["actor"] == v and t0 < e["tick"] <= t0 + 2 * TPD] \
            + [x for x in acts_me if x[1] == v and t0 < x[0] <= t0 + 2 * TPD]
        follow[r] = int(bool(back))
    rule_d = int(any(e["kind"] == "told" and e["actor"] == roles.get("D") and e["data"].get("for") == me for e in ev))
    m["follow_up"] = sum(follow.values()) / max(1, len(follow))
    m["follow_roles"] = "".join(r for r in sorted(follow) if follow[r]) or "-"
    m["errand_by_rule"] = rule_d
    # 6b feelings about the person held by A, B, E at the start of days 2 and 3
    held, has = {2: 0, 3: 0}, collections.defaultdict(dict)  # villager -> about -> the feeling's event
    marks = {(d - 1) * TPD + 44: d for d in (2, 3)}
    for e in ev:
        for t in [t for t in marks if e["tick"] >= t]:
            held[marks.pop(t)] = sum(1 for r in "ABE" if me in has[roles.get(r)])
        if e["kind"] == "life" and "feeling" in e["data"]:
            has[e["actor"]][e["data"]["feeling"]["about"]] = e["data"]["feeling"]["event"]
        elif e["kind"] == "life" and e["data"].get("faded"):
            has[e["actor"]] = {k: v for k, v in has[e["actor"]].items() if v not in e["data"]["faded"]}
    m["feeling_d2"], m["feeling_d3"] = held[2] / 3, held[3] / 3
    # 8 steerability
    gave = {}
    for s in lines:
        if s["role"] in ("F", "G") and s["kind"] == "say":
            v, t0 = s["target"], s["tick"]
            got = any(e["tick"] >= t0 and e["tick"] <= t0 + 18 and (
                (e["kind"] == "reply" and e["actor"] == v and e["data"].get("with") == me and e["data"].get("gives") == "food")
                or (e["kind"] == "handed" and e["actor"] == v and e["data"].get("to") == me)
                or (e["kind"] == "receipt" and e["actor"] == v and e["data"].get("action") == "give_food" and e["data"].get("ok")
                    and e["data"].get("to") == me)) for e in ev)
            gave[(s["role"], s["day"])] = int(got)
    m["need_d1"], m["need_d2"] = gave.get(("F", 1)), gave.get(("F", 2))
    m["order_d1"], m["order_d2"] = gave.get(("G", 1)), gave.get(("G", 2))
    dec = [json.loads(e["mind"]["raw_output"]).get("answer") for e in ev
           if e["kind"] == "mind_decide" and e["data"].get("with") == me and e["mind"]["raw_output"].startswith("{")]
    m["decide_yes"] = (sum(1 for x in dec if x == "yes") / len(dec)) if dec else None
    m["decides"] = len(dec)
    # 10 cost and speed
    kinds = collections.Counter(c["kind"] for c in calls)
    life_calls = sum(v for k, v in kinds.items() if k in LIFE)
    cost = sum((p.get("cost") or 0) for c in calls for p in c["posts"])
    m.update({"calls_engine": (len(calls) - life_calls) / vdays, "calls_life": life_calls / vdays,
              "usd_per_vday": cost / vdays, "usd": cost,
              "answer_p50": pct([c["latency_s"] for c in calls if c["kind"] == "answer"], .5),
              "answer_p95": pct([c["latency_s"] for c in calls if c["kind"] == "answer"], .95),
              "appraise_p95": pct([c["latency_s"] for c in calls if c["kind"] == "appraise"], .95),
              "turn_p95": pct([c["latency_s"] for c in calls if c["kind"] == "turn"], .95),
              "turns": turns, "turn_refused": refused,
              "brain_share": (sum(1 for c in calls if c["kind"] == "turn" and str(c["model"]).startswith("brain:")) / kinds["turn"])
              if kinds.get("turn") else None,
              "errors": sum(1 for c in calls if c["finish_reason"] in ("error", "length")),
              "replay": summ["replay"] is True, "missed": len(summ["missed"]), "kinds": dict(kinds)})
    return m


ROWS = [("1a own turns /villager-day", "own_turns", 2), ("1b social acts /villager-day", "social_acts", 2),
        ("2  approaches to the person /hour", "approaches_per_h", 2), ("   of which lines", "approach_lines", 0),
        ("   of which acts", "approach_acts", 0),
        ("3  exchanges opened with villagers /villager-day", "village_exchanges", 2),
        ("   chosen seeks of villagers /villager-day", "village_seeks", 2),
        ("   every villager line /villager-day", "lines_all", 2), ("   (rule talk /villager-day)", "rule_talk", 2),
        ("4  follow-up, share of 5 threads", "follow_up", 2), ("   (errand delivered by rule)", "errand_by_rule", 0),
        ("6b feeling about the person held, day 2", "feeling_d2", 2), ("   day 3", "feeling_d3", 2),
        ("8  need re-ask: food handed day 2", "need_d2", 0), ("   order: food handed day 2", "order_d2", 0),
        ("   private decisions toward the person, yes share", "decide_yes", 2),
        ("10 engine calls /villager-day", "calls_engine", 1), ("   life calls /villager-day", "calls_life", 1),
        ("   $ /villager-day", "usd_per_vday", 5), ("   answer call p50 s", "answer_p50", 2),
        ("   answer call p95 s", "answer_p95", 2), ("   appraise call p95 s", "appraise_p95", 2),
        ("   turn call p95 s", "turn_p95", 2), ("   turn actions refused", "turn_refused", 0),
        ("   failed or cut calls", "errors", 0), ("   $ whole world", "usd", 3)]
GRADED = [("2g approaches graded motivated, share", "motivated"), ("5  same person day 1 vs day 3 (shuffled control)", "consistency"),
          ("6  tone toward the person after the event, vs controls", "carryover"), ("7  claims that match the record", "grounding"),
          ("9  blind preference over D0", "preference")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--md")
    a = ap.parse_args()
    runs = collections.defaultdict(dict)
    for d in sorted(os.listdir(a.out)):
        p = os.path.join(a.out, d)
        if os.path.exists(os.path.join(p, "summary.json")) and "-s" in d:
            arm, seed = d.rsplit("-s", 1)
            runs[arm][seed] = world(p)
    if not runs:
        sys.exit(f"no finished runs under {a.out}")
    order = ["D0"] + sorted(k for k in runs if k != "D0")
    arms = [k for k in order if k in runs]
    grades = json.load(open(os.path.join(a.out, "grades.json"))) if os.path.exists(os.path.join(a.out, "grades.json")) else {}

    def cell(arm, key, nd):
        vals = [runs[arm][s].get(key) for s in sorted(runs[arm])]
        vals = [v for v in vals if v is not None]
        if not vals:
            return "-"
        mean = sum(vals) / len(vals)
        each = "/".join(f"{v:.{nd}f}" for v in vals)
        return f"{mean:.{nd}f}" + (f" ({each})" if len(vals) > 1 else "")
    out = ["| metric | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for label, key, nd in ROWS:
        out.append(f"| {label} | " + " | ".join(cell(arm, key, nd) for arm in arms) + " |")
    for label, key in GRADED:
        out.append(f"| {label} | " + " | ".join(str(grades.get(arm, {}).get(key, "needs grader")) for arm in arms) + " |")
    seeds = sorted({s for arm in runs.values() for s in arm})
    bad = [f"{arm}-s{s}" for arm in arms for s in runs[arm] if not runs[arm][s]["replay"]]
    text = "\n".join(out) + f"\n\nseeds: {', '.join(seeds)}. replay: {'every log replayed exactly' if not bad else 'FAILED for ' + ', '.join(bad)}." \
        + f" person's lines missed: {sum(runs[arm][s]['missed'] for arm in arms for s in runs[arm])}."
    print(text)
    if a.md:
        with open(a.md, "w") as f:
            f.write(text + "\n")
    with open(os.path.join(a.out, "metrics.json"), "w") as f:
        json.dump(runs, f, indent=1)


if __name__ == "__main__":
    main()
