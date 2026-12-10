"""Tables of the re-ask: counts read off the lines themselves, and the blind grades, per arm.

    python3 metrics.py MOMENTS.json EVENTS.jsonl REASK.jsonl STREAMS.json GRADES_DIR OUT.md
"""
import collections
import json
import os
import random
import re
import sys

M = json.load(open(sys.argv[1]))
ev = [json.loads(x) for x in open(sys.argv[2])]
rows = [json.loads(x) for x in open(sys.argv[3])]
S = json.load(open(sys.argv[4]))
gdir, out_path = sys.argv[5], sys.argv[6]
P, PN = M["player"], M["player_name"]
LIVING = set(M["living"])
ARMS = ["REC", "R0", "R1", "R2a", "R2", "R2h", "R3", "R4"]
NAMES = {"REC": "the record itself (what you saw)", "R0": "as played, asked again", "R1": "nothing carried",
         "R2a": "engine-kept state", "R2": "state + the talk so far", "R2h": "R2, standing refusal only when asked",
         "R3": "one running context", "R4": "running context + state"}
BRUSH = re.compile(r"(don['’]?t|do not|no|not) (have )?(the )?time|not now|your own business|own choices|waste (of )?(my )?time|"
                   r"wasting my time|let it rest|nothing (more|else) to (say|add)|i['’]?m busy|busy today|"
                   r"have work to do|speak clearly|make it worth my while", re.I)
BUSY = re.compile(r"(don['’]?t|do not|no|not) (have )?(the )?time|not now|i['’]?m busy|busy today|have work to do", re.I)
DEBT = re.compile(r"you promised|you owe|as (we )?agreed|your promise|our deal|you said you(['’]d| would)", re.I)
steps = {(s["agent"], s["tick"], s["kind"]): s for s in M["steps"]}
talks = collections.defaultdict(list)
for e in ev:
    if e["kind"] == "talk" and P not in (e["actor"], e["data"].get("with")):
        talks[e["actor"]].append(e["tick"])
        talks[e["data"].get("with")].append(e["tick"])
# the record as rows of the same shape
rec = []
for s in M["steps"]:
    r = s["recorded"]
    rec.append({"arm": "REC", "seed": 0, "agent": s["agent"], "tick": s["tick"], "kind": s["kind"],
                "variant": s["variant"], "line": r.get("says") or "", "next": r.get("next"),
                "to": PN if s["kind"] == "answer" else (r.get("to_name") or "nobody"), "action": r.get("action"),
                "target": r.get("target"), "engine": s["variant"] == "engine"})
allrows = rec + rows


def words(x):
    return set(re.findall(r"[a-z']+", x.lower()))


def cell(x, n):
    return f"{x}/{n} ({100 * x / n:.0f}%)" if n else "-"


out = []
w = out.append
w("# Re-ask tables\n")
bad = [r for r in rows if r.get("bad") or r.get("error")]
w(f"Calls asked: {sum(1 for r in rows if not r.get('engine'))}; failed or unparsed: {len(bad)}.\n")

# ---- A: counts read off the replies to the player (model-written answers only)
w("## A. Replies to you, counted from the text (no grader)\n")
w("| arm | replies | brush-off words | walks off (next=leave) | repeats its own earlier line | says busy / no time | "
  "...while chatting with others | speaks of a debt or promise |")
w("|---|---|---|---|---|---|---|---|")
A = {}
for arm in ARMS:
    for scope in ("living", "other"):
        rs = [r for r in allrows if r["arm"] == arm and r["kind"] == "answer" and not r.get("engine") and r["line"]
              and ((r["agent"] in LIVING) == (scope == "living"))]
        if arm == "R0" and scope == "other":
            continue
        n = len(rs)
        brush = sum(1 for r in rs if BRUSH.search(r["line"]))
        leave = sum(1 for r in rs if r.get("next") == "leave")
        busy = [r for r in rs if BUSY.search(r["line"])]
        chat = sum(1 for r in busy if any(-1 <= t - r["tick"] <= 3 for t in talks[r["agent"]]))
        debt = sum(1 for r in rs if DEBT.search(r["line"]))
        rep = 0
        chains = collections.defaultdict(list)
        for r in sorted([x for x in allrows if x["arm"] == arm and x["line"] and not x.get("engine")
                         and ((x["agent"] in LIVING) == (scope == "living"))], key=lambda x: x["tick"]):
            chains[(r["seed"], r["agent"])].append(r)
        for ch in chains.values():
            for i, r in enumerate(ch):
                if r["kind"] != "answer":
                    continue
                a = words(r["line"])
                if any(len(a & words(q["line"])) / max(1, len(a | words(q["line"]))) >= 0.6 for q in ch[:i]):
                    rep += 1
        A[(arm, scope)] = {"n": n, "brush": brush, "leave": leave, "rep": rep, "busy": len(busy), "chat": chat, "debt": debt}
        w(f"| {arm} {scope} | {n} | {cell(brush, n)} | {cell(leave, n)} | {cell(rep, n)} | {cell(len(busy), n)} | "
          f"{chat} | {cell(debt, n)} |")
w("")

# ---- own turns
w("## B. Own turns of the five living villagers (unprompted)\n")
w("| arm | turns | spoke | spoke to you | ...with an ask for your food | went to find you | kept away from you |")
w("|---|---|---|---|---|---|---|")
for arm in ARMS:
    rs = [r for r in allrows if r["arm"] == arm and r["kind"] == "turn"]
    n = len(rs)
    sp = [r for r in rs if r["line"] and r["to"] != "nobody"]
    me = [r for r in sp if r["to"] == PN]
    ask = sum(1 for r in me if r.get("action") == "ask_food" and r.get("target") == PN)
    seek = sum(1 for r in rs if r.get("action") == "seek" and r.get("target") == PN)
    avoid = sum(1 for r in rs if r.get("action") == "avoid" and r.get("target") == PN)
    w(f"| {arm} | {n} | {cell(len(sp), n)} | {len(me)} | {ask} | {seek} | {avoid} |")
w("")

# ---- grades
gseq = os.path.join(gdir, "grades_seq.jsonl")
if os.path.exists(gseq):
    G = [json.loads(x) for x in open(gseq)]
    okG = [g for g in G if "lines" in g and len(g["lines"]) == g["n"]]
    w("## C. Blind grades, line by line (grader: claude-haiku-5.5, one villager's whole stream at a time)\n")
    w(f"Streams graded: {len(G)}; dropped for a wrong line count or no JSON: {len(G) - len(okG)}.\n")
    w("| arm | lines | does not answer / no reason | mood breaks with no cause | contradicts itself | makes up a debt or "
      "event | mean warmth to you (-2..2) | cold or hostile to you (warm < 0) |")
    w("|---|---|---|---|---|---|---|---|")
    per_line = {}
    for arm in ARMS:
        for scope in ("living", "other"):
            if arm == "R0" and scope == "other":
                continue
            ls = []
            for g in okG:
                if g["arm"] != arm or ((g["agent"] in LIVING) != (scope == "living")):
                    continue
                keys = S[g["key"]]["lines"]
                for k, l in zip(keys, g["lines"]):
                    r = next((x for x in allrows if x["arm"] == arm and x["seed"] == g["seed"] and x["agent"] == g["agent"]
                              and x["tick"] == k["tick"] and x["kind"] == k["kind"]), None)
                    ls.append({**l, "tick": k["tick"], "kind": k["kind"], "agent": g["agent"], "seed": g["seed"],
                               "to_me": r is not None and r["to"] == PN, "engine": bool(r and r.get("engine"))})
            ls = [l for l in ls if not l["engine"]]
            per_line[(arm, scope)] = ls
            n = len(ls)
            tm = [l for l in ls if l["to_me"] and isinstance(l.get("warm"), (int, float))]
            w(f"| {arm} {scope} | {n} | {cell(sum(1 for l in ls if l.get('resp') == 'no'), n)} | "
              f"{cell(sum(1 for l in ls if l.get('mood') == 'shift_nocause'), n)} | "
              f"{cell(sum(1 for l in ls if l.get('self') == 'yes'), n)} | "
              f"{cell(sum(1 for l in ls if l.get('made_up') == 'yes'), n)} | "
              f"{(sum(l['warm'] for l in tm) / len(tm)) if tm else 0:+.2f} | {cell(sum(1 for l in tm if l['warm'] < 0), len(tm))} |")
    w("")
    w("## D. Blind grades, whole stream (villagers with 3 or more lines)\n")
    w("| arm | streams | one mind (1..5) | fair to you (1..5) | per villager: one mind |")
    w("|---|---|---|---|---|")
    names = {int(k): v for k, v in M["names"].items()}
    whole = {}
    for arm in ARMS:
        gs = [g for g in okG if g["arm"] == arm and g["n"] >= 3 and isinstance(g.get("one_mind"), (int, float))]
        if not gs:
            continue
        whole[arm] = gs
        by = collections.defaultdict(list)
        for g in gs:
            by[names[g["agent"]].split()[0]].append(g["one_mind"])
        w(f"| {arm} | {len(gs)} | {sum(g['one_mind'] for g in gs) / len(gs):.2f} | "
          f"{sum(g.get('fair', 0) for g in gs) / len(gs):.2f} | "
          + ", ".join(f"{k} {sum(v) / len(v):.1f}" for k, v in sorted(by.items())) + " |")
    w("")
    # paired bootstrap on per-line warmth and breaks for the main contrasts, resampling moments
    w("## E. Main contrasts, paired by moment (living five; bootstrap over moments, 2,000 draws)\n")
    w("| contrast | measure | first | second | difference (95% interval) |")
    w("|---|---|---|---|---|")
    rng = random.Random(7)

    def by_moment(arm, f):
        d = collections.defaultdict(list)
        for l in per_line.get((arm, "living"), []):
            v = f(l)
            if v is not None:
                d[(l["agent"], l["tick"], l["kind"])].append(v)
        return {k: sum(v) / len(v) for k, v in d.items()}

    MEAS = {"cold or hostile to you": lambda l: (1.0 if l["warm"] < 0 else 0.0) if l["to_me"] and isinstance(l.get("warm"), (int, float)) else None,
            "warmth": lambda l: float(l["warm"]) if l["to_me"] and isinstance(l.get("warm"), (int, float)) else None,
            "any break (no answer, mood, self)": lambda l: 1.0 if (l.get("resp") == "no" or l.get("mood") == "shift_nocause" or l.get("self") == "yes") else 0.0,
            "makes up a debt or event": lambda l: 1.0 if l.get("made_up") == "yes" else 0.0}
    for x, y in (("R0", "R1"), ("R1", "R2a"), ("R1", "R2"), ("R2", "R2h"), ("R1", "R3"), ("R3", "R4"), ("R2h", "R4"),
                 ("R0", "R2h"), ("R0", "R4")):
        for mname, f in MEAS.items():
            a, b = by_moment(x, f), by_moment(y, f)
            keys = sorted(set(a) & set(b))
            if not keys:
                continue
            diffs = [b[k] - a[k] for k in keys]
            boots = sorted(sum(rng.choice(diffs) for _ in keys) / len(keys) for _ in range(2000))
            w(f"| {x} to {y} | {mname} | {sum(a[k] for k in keys) / len(keys):.2f} | {sum(b[k] for k in keys) / len(keys):.2f} | "
              f"{sum(diffs) / len(diffs):+.2f} ({boots[50]:+.2f} to {boots[1949]:+.2f}), {len(keys)} moments |")
    w("")
gp = os.path.join(gdir, "grades_pair.jsonl")
if os.path.exists(gp):
    Gp = [json.loads(x) for x in open(gp)]
    w("## F. Blind pairs: which version reads more like one coherent person (same villager, same seed)\n")
    w("| pair | pairs | second preferred | first preferred | same | share for the second (ties half) |")
    w("|---|---|---|---|---|---|")
    for x, y in sorted({(g["x"], g["y"]) for g in Gp}, key=lambda p: (ARMS.index(p[0]), ARMS.index(p[1]))):
        gs = [g for g in Gp if (g["x"], g["y"]) == (x, y) and g["won"]]
        a, b, s = sum(g["won"] == y for g in gs), sum(g["won"] == x for g in gs), sum(g["won"] == "same" for g in gs)
        w(f"| {x} vs {y} | {len(gs)} | {a} | {b} | {s} | {(a + s / 2) / max(1, len(gs)):.2f} |")
    w("")
w("Arms: " + "; ".join(f"{k} = {v}" for k, v in NAMES.items()) + ".")
open(out_path, "w").write("\n".join(out) + "\n")
print("\n".join(out))
