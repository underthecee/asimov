"""The second set of tables: whether replies follow the engine-kept state, and the follow-up arms read from text.

    python3 extra.py MOMENTS.json STATE.json ACTS.json REASK.jsonl STREAMS.json GRADES_DIR OUT.md LINES_OUT.json
"""
import collections
import json
import math
import os
import random
import re
import sys

M = json.load(open(sys.argv[1]))
ST = json.load(open(sys.argv[2]))
ACTS = json.load(open(sys.argv[3]))
rows = [json.loads(x) for x in open(sys.argv[4])]
S = json.load(open(sys.argv[5]))
G = [json.loads(x) for x in open(os.path.join(sys.argv[6], "grades_seq.jsonl"))]
out_path, lines_path = sys.argv[7], sys.argv[8]
PN, LIV = M["player_name"], set(M["living"])
names = {int(k): v for k, v in M["names"].items()}
steps = {(s["agent"], s["tick"], s["kind"]): s for s in M["steps"]}
ARMS = ["REC", "R0", "R1", "R2a", "R2", "R2h", "R3", "R4"]
R = {(r["arm"], r["seed"], r["agent"], r["tick"], r["kind"]): r for r in rows}
for s in M["steps"]:
    R[("REC", 0, s["agent"], s["tick"], s["kind"])] = {
        "line": s["recorded"].get("says") or "", "next": s["recorded"].get("next"),
        "to": PN if s["kind"] == "answer" else s["recorded"].get("to_name"), "engine": s["variant"] == "engine"}
L = []
for g in G:
    if "lines" not in g or len(g["lines"]) != g["n"]:
        continue
    for k, l in zip(S[g["key"]]["lines"], g["lines"]):
        r = R[(g["arm"], g["seed"], g["agent"], k["tick"], k["kind"])]
        st = steps[(g["agent"], k["tick"], k["kind"])]
        act = ACTS.get(str(st["recorded"].get("line_tick")), {}) if k["kind"] == "answer" else {}
        snap = ST["state"].get(str(g["agent"]), {}).get(str(k["tick"]))
        L.append({"arm": g["arm"], "seed": g["seed"], "agent": g["agent"], "tick": k["tick"], "kind": k["kind"],
                  "line": r["line"], "to_me": r["to"] == PN, "engine": bool(r.get("engine")), "act": act.get("act"),
                  "tone": act.get("tone"), "w": snap["w"] if snap else None, "m": snap["m"] if snap else None,
                  **{x: l.get(x) for x in ("resp", "mood", "self", "made_up", "warm")}})
json.dump(L, open(lines_path, "w"), ensure_ascii=False)
out = []
w = out.append
ans = [l for l in L if l["kind"] == "answer" and not l["engine"] and l["w"] is not None and isinstance(l["warm"], (int, float))]


def rude(l):
    return l["act"] == "insult" or l["tone"] == "rude"


def bucket(l):
    if rude(l):
        return "your line itself is rude"
    if l["w"] <= -100:
        return "plain line, state negative (an earlier offence)"
    if l["w"] >= 100:
        return "plain line, state positive (family or a gift)"
    return "plain line, nothing between you"


B = ["plain line, nothing between you", "plain line, state positive (family or a gift)",
     "plain line, state negative (an earlier offence)", "your line itself is rude"]
w("# Re-ask tables, second set\n")
w("## G. Does the reply follow what you had done? Graded warmth by the engine-kept state at that moment\n")
n_m = collections.Counter(bucket(l) for l in ans if l["arm"] == "R1" and l["seed"] == 0)
w("Moments: " + ", ".join(f"{b}: {n_m[b]}" for b in B) + ". Cells: mean warmth (-2..2), lines graded cold or hostile.\n")
for scope, title in ((False, "all ten villagers"), (True, "the five living villagers")):
    w(f"### {title}\n")
    w("| arm | " + " | ".join(B) + " |")
    w("|---|" + "---|" * len(B))
    for arm in ARMS:
        cells = []
        for b in B:
            xs = [l["warm"] for l in ans if l["arm"] == arm and bucket(l) == b and (not scope or l["agent"] in LIV)]
            cells.append(f"{sum(xs) / len(xs):+.2f}, {sum(1 for x in xs if x < 0)}/{len(xs)} cold" if xs else "-")
        w(f"| {arm} | " + " | ".join(cells) + " |")
    w("")


def corr(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sx, sy = math.sqrt(sum((x - mx) ** 2 for x in xs)), math.sqrt(sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else float("nan")


w("### Correlation of graded warmth with the state (replies to you, all villagers)\n")
w("| arm | replies | with warmth w | with mood m |")
w("|---|---|---|---|")
for arm in ARMS:
    xs = [l for l in ans if l["arm"] == arm]
    w(f"| {arm} | {len(xs)} | {corr([l['w'] for l in xs], [l['warm'] for l in xs]):.2f} | "
      f"{corr([l['m'] for l in xs], [l['warm'] for l in xs]):.2f} |")
w("")
rng = random.Random(11)


def contrast(x, y, pred, f, pool):
    d = {}
    for arm in (x, y):
        dd = collections.defaultdict(list)
        for l in pool:
            if l["arm"] == arm and pred(l):
                dd[(l["agent"], l["tick"], l["kind"])].append(f(l))
        d[arm] = {k: sum(v) / len(v) for k, v in dd.items()}
    keys = sorted(set(d[x]) & set(d[y]))
    if not keys:
        return None
    diffs = [d[y][k] - d[x][k] for k in keys]
    boots = sorted(sum(rng.choice(diffs) for _ in keys) / len(keys) for _ in range(4000))
    return (f"{sum(d[x][k] for k in keys) / len(keys):.2f} | {sum(d[y][k] for k in keys) / len(keys):.2f} | "
            f"{sum(diffs) / len(diffs):+.2f} ({boots[100]:+.2f} to {boots[3899]:+.2f}) | {len(keys)}")


cold = lambda l: 1.0 if l["warm"] < 0 else 0.0  # noqa: E731
w("### Contrasts inside the buckets, paired by moment (share of replies graded cold or hostile)\n")
w("| bucket | contrast | first | second | difference (95% interval) | moments |")
w("|---|---|---|---|---|---|")
for bname, pred in (("plain line and no earlier offence", lambda l: not rude(l) and l["w"] > -100),
                    ("plain line, state positive", lambda l: not rude(l) and l["w"] >= 100),
                    ("plain line, state negative", lambda l: not rude(l) and l["w"] <= -100)):
    for x, y in (("R0", "R1"), ("R1", "R2a"), ("R1", "R2"), ("R1", "R2h"), ("R1", "R3"), ("R1", "R4"), ("R3", "R4"),
                 ("R0", "R2h"), ("R0", "R4")):
        c = contrast(x, y, pred, cold, ans)
        if c:
            w(f"| {bname} | {x} to {y} | {c} |")
w("")
w("### Mood breaks with no cause, paired by moment (living five, all their lines)\n")
w("| contrast | first | second | difference (95% interval) | moments |")
w("|---|---|---|---|---|")
pool = [l for l in L if not l["engine"] and l["agent"] in LIV]
for x, y in (("R0", "R1"), ("R1", "R2a"), ("R1", "R3"), ("R1", "R4"), ("R3", "R4"), ("R0", "R4")):
    c = contrast(x, y, lambda l: True, lambda l: 1.0 if l["mood"] == "shift_nocause" else 0.0, pool)
    w(f"| {x} to {y} | {c} |")
w("")

# ---- the follow-up arms, from the text alone (the grader could not be asked: the account was out of credit)
TOPIC = re.compile(r"\b(food|coins?|promis\w*|owe[sd]?|debts?|deals?|trad(e|es|ing))\b", re.I)
BRUSH = re.compile(r"(don['’]?t|do not|no|not) (have )?(the )?time|not now|your own business|own choices|waste (of )?(my )?time|"
                   r"wasting my time|let it rest|nothing (more|else) to (say|add)|i['’]?m busy|busy today|"
                   r"have work to do|speak clearly|make it worth my while", re.I)
ASKING = ("asks_for_something", "claims_owed", "promise_or_offer")


def clean(s):
    if s["kind"] != "answer" or s["variant"] == "engine":
        return False
    return ACTS[str(s["recorded"]["line_tick"])]["act"] not in ASKING and not TOPIC.search(s["recorded"]["line"])


rec = [{"arm": "REC", "seed": 0, "agent": s["agent"], "tick": s["tick"], "kind": s["kind"],
        "line": s["recorded"].get("says") or "", "next": s["recorded"].get("next")}
       for s in M["steps"] if s["variant"] != "engine"]
allr = rec + [r for r in rows if not r.get("engine") and not r.get("bad")]
A2 = ["REC", "R0", "R1", "R1g", "R2a", "R2", "R2h", "R2g", "R3", "R4"]
cells = {}
bad = collections.Counter(r["arm"] for r in rows if r.get("bad"))
w("## H. Follow-up arms R1g and R2g, counted from the text (no grader)\n")
w(f"R1g is R1, and R2g is R2, with every standing sentence about food and debt left out of an answer's prompt unless your "
  f"line asks for something, offers something or claims a debt. Calls refused for lack of credit: R1g {bad['R1g']} of 237, "
  f"R2g {bad['R2g']} of 237; those replies are left out. Moments counted: the {sum(1 for s in M['steps'] if clean(s))} "
  "where your line asked, offered and claimed nothing and named no food, coin, promise or trade.\n")
w("| arm | replies | brings up food, coin, promises or debts anyway | brush-off words | walks off |")
w("|---|---|---|---|---|")
for arm in A2:
    rs = [r for r in allr if r["arm"] == arm and r["kind"] == "answer" and r["line"]
          and clean(steps[(r["agent"], r["tick"], r["kind"])])]
    cells[arm] = rs
    n = len(rs)
    t, b, lv = (sum(1 for r in rs if TOPIC.search(r["line"])), sum(1 for r in rs if BRUSH.search(r["line"])),
                sum(1 for r in rs if r.get("next") == "leave"))
    w(f"| {arm} | {n} | {t}/{n} ({100 * t / n:.0f}%) | {b}/{n} ({100 * b / n:.0f}%) | {lv}/{n} ({100 * lv / n:.0f}%) |")
w("")
w("| contrast (same moment and seed) | measure | first | second | difference (95% interval) | replies, moments |")
w("|---|---|---|---|---|---|")
rng = random.Random(5)
for x, y in (("R1", "R1g"), ("R2", "R2g"), ("R2h", "R2g")):
    for name, f in (("brings up food, coin, promises or debts", lambda r: 1.0 if TOPIC.search(r["line"]) else 0.0),
                    ("brush-off words", lambda r: 1.0 if BRUSH.search(r["line"]) else 0.0),
                    ("walks off", lambda r: 1.0 if r.get("next") == "leave" else 0.0)):
        a = {(r["agent"], r["tick"], r["seed"]): f(r) for r in cells[x]}
        b = {(r["agent"], r["tick"], r["seed"]): f(r) for r in cells[y]}
        keys = sorted(set(a) & set(b))
        bym = collections.defaultdict(list)
        for k in keys:
            bym[k[:2]].append(b[k] - a[k])
        d = [sum(v) / len(v) for v in bym.values()]
        boots = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(4000))
        w(f"| {x} to {y} | {name} | {sum(a[k] for k in keys) / len(keys):.2f} | {sum(b[k] for k in keys) / len(keys):.2f} | "
          f"{sum(d) / len(d):+.2f} ({boots[100]:+.2f} to {boots[3899]:+.2f}) | {len(keys)}, {len(d)} |")
w("")

# ---- three moments read line by line
w("## I. Three moments, every re-asked reply\n")


def show(agent, tick, kind, title):
    s = steps[(agent, tick, kind)]
    w(f"### {title}\n")
    you = s["recorded"].get("line", "(the villager's own turn)")
    w(f"You: {you!r}\n")
    w(f"- record: {s['recorded'].get('says')!r}")
    for arm in ("R0", "R1", "R2a", "R2", "R2h", "R3", "R4", "R1g", "R2g"):
        for r in sorted([r for r in rows if r["arm"] == arm and (r["agent"], r["tick"], r["kind"]) == (agent, tick, kind)
                         and not r.get("bad")], key=lambda r: r["seed"]):
            extra = "" if kind == "answer" else f" [to {r['to']}; action {r.get('action')}]"
            w(f"- {arm} seed {r['seed']}: {r['line']!r}{extra}")
    w("")


show(2, 218, "answer", "Vori, day 2 12:20: who owes the food? (the record has it the wrong way round)")
show(2, 216, "turn", "Vori's own turn at noon of day 2, when your 10 coin was due")
show(5, 67, "answer", "Karone, day 1 11:10: the reply to your pay-back promise")
show(14, 97, "answer", "Riri (your family), day 1 16:10: the first hello")
open(out_path, "w").write("\n".join(out) + "\n")
print("\n".join(out[:75]))
