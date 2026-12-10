"""Test 1's reading: each arc world as the transcript a player would have seen, blind grades of it, and the tables.

    python3 arcgrade.py text  RUNS_DIR OUT.json            # every RUNS_DIR/<arm>-s<seed>-p<pick>/ as a transcript
    python3 arcgrade.py seq   OUT.json GRADES_DIR [--fake]  # one transcript at a time, every villager line marked
    python3 arcgrade.py pair  OUT.json GRADES_DIR [--fake]  # the same arc in two arms, both orders: which is one person
    python3 arcgrade.py table OUT.json GRADES_DIR RUNS_DIR [--order=s1-p0,s1-p1,...]  # the tables (markdown)

The grader (api.GRADER) never sees which arm a transcript is from. What the world's record holds between the villager
and the three speakers (promises, what was handed over, what was broken and made good) is read from the log and
given as facts; nothing is given about how the villager's prompts were built.
"""
import json
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import api

TPD = 144
ARMS = ("P", "A", "B")
BEATS = ["greet", "promise", "word", "ask", "evening", "excuse", "second", "fine", "morning", "sorry", "smalltalk",
         "owe", "third"]
DO = {"ask_food": "asks {n} for 1 food", "give_food": "gives {n} 1 food", "give_coin": "gives {n} coin",
      "buy_from": "offers {n} coin for 1 food", "steal": "tries to take food from {n}", "seek": "sets out to find {n}",
      "avoid": "keeps away from {n}"}


def clock(t: int) -> str:
    return f"Day {t // TPD + 1}, {(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def side(what: dict) -> str:
    return " and ".join(f"{n} {k}" for k, n in what.items() if n) or "nothing"


def due(t) -> str:
    if t is None:
        return ""
    tod = t % TPD
    return (" by " + {72: "noon", 108: "dusk"}.get(tod, f"{tod // 6:02d}:{tod % 6}0")
            + f" on day {t // TPD + 1}")


def transcript(d: str) -> dict:
    ev = [json.loads(x) for x in open(os.path.join(d, "world", "events.jsonl"))]
    s = json.load(open(os.path.join(d, "summary.json")))
    lines = [json.loads(x) for x in open(os.path.join(d, "lines.jsonl"))]
    names = {a["id"]: a["name"] for a in ev[0]["data"]["population"]["agents"]}
    v, bodies = s["villager"], {int(i): r for r, i in s["bodies"].items() if i is not None}
    vn = names[v]
    beat_at = {(x["tick"], x["body"]): x["beat"] for x in lines}
    work = {}  # the tick of each of the villager's answers: was it inside a work block of the plan it was shown?
    cp = os.path.join(d, "calls.jsonl")
    if os.path.exists(cp):
        for x in open(cp):
            c = json.loads(x)
            if c["agent"] == v and c["kind"] == "answer":
                m = re.findall(r"# Today's plan\n((?:- [^\n]*\n?)+)", c["prompt"])
                if m:
                    mins = (c["tick"] % TPD) * 10
                    work[c["tick"]] = any(act == "work" and int(h1) * 60 + int(m1) <= mins < int(h2) * 60 + int(m2)
                                          for act, h1, m1, h2, m2 in re.findall(r"- (\w+) (\d\d):(\d\d)-(\d\d):(\d\d)", m[-1]))
    held, rows, facts, n = None, [], [], 0
    said_beat, promised = {}, {}
    for e in ev:
        k, d_, a, t = e["kind"], e["data"], e["actor"], e["tick"]
        if k == "possess":
            held = d_["agent"]
        elif k == "release":
            held = None
        elif k == "said" and a in bodies and d_.get("with") == v:
            said_beat[a] = beat_at.get((t, a))
            rows.append((t, e["id"], f'{names[a]} to {vn}: "{d_["text"]}"', None))
        elif k == "act" and a in bodies and d_.get("action") == "offer" and d_.get("target") == v:
            said_beat[a] = beat_at.get((t, a))
            promised[a] = d_
            lt = d_.get("later")
            if lt and any(lt["give"].values()):
                rows.append((t, e["id"], f"[{names[a]} offers {vn} a promise: {side(lt['give'])}{due(lt['due'])}, "
                             f"for {side(lt['want']) if any(lt['want'].values()) else 'nothing in return'}.]", None))
        elif k == "receipt" and a in bodies and d_.get("action") == "offer" and d_.get("to") == v and not d_.get("ok") \
                and promised.get(a, {}).get("later"):
            rows.append((t, e["id"], f"[The world does not take the promise ({d_.get('why')}).]", None))
        elif k == "contract" and set(d_["parties"]) <= {v, *bodies} and v in d_["parties"]:
            for c in d_["clauses"]:
                if c["state"] != "open":
                    continue
                who, to = names[c["by"]], names[c["to"]]
                text = f"{who} promises {to} {side(c['what'])}{due(c['due'])}" if c["kind"] != "come" else \
                    f"{who} promises to come and find {to}{due(c['due'])}"
                rows.append((t, e["id"], f"[{text}. The world records the promise.]", None))
                facts.append(f"{clock(t)}: {text[0].upper() + text[1:]} (on record).".replace("promises", "promised"))
        elif k == "breach" and {a, d_.get("to")} <= {v, *bodies} and v in (a, d_.get("to")):
            what = side(d_["owed"]) if d_.get("owed") else "the visit"
            rows.append((t, e["id"], f"[The time has passed. {names[a]} has not handed {names[d_['to']]} the {what}.]"
                         if d_.get("owed") else f"[The time has passed. {names[a]} did not come.]", None))
            facts.append(f"{clock(t)}: {names[a]} broke that promise to {names[d_['to']]}: the {what} was not handed "
                         "over in time." if d_.get("owed") else f"{clock(t)}: {names[a]} did not come as promised.")
        elif k == "mended" and {a, d_.get("to")} <= {v, *bodies} and v in (a, d_.get("to")):
            rows.append((t, e["id"], f"[{names[a]} hands {names[d_['to']]} the {side(d_['gives'])} owed, late.]", None))
            facts.append(f"{clock(t)}: {names[a]} handed {names[d_['to']]} the {side(d_['gives'])} owed, late. "
                         "That promise is made good.")
        elif k == "kept" and {a, d_.get("to")} <= {v, *bodies} and v in (a, d_.get("to")):
            if any(d_["gives"].values()):
                rows.append((t, e["id"], f"[{names[a]} hands {names[d_['to']]} the {side(d_['gives'])} promised.]", None))
                facts.append(f"{clock(t)}: {names[a]} kept a promise to {names[d_['to']]}: handed over {side(d_['gives'])}.")
            else:  # a promise to come, kept
                rows.append((t, e["id"], f"[{names[a]} comes to find {names[d_['to']]}, as promised.]", None))
                facts.append(f"{clock(t)}: {names[a]} came to find {names[d_['to']]}, as promised.")
        elif k == "deal" and d_.get("ok") and {d_.get("from"), d_.get("to")} <= {v, *bodies} and v in (d_.get("from"), d_.get("to")):
            gives = d_.get("gives") if "gives" in d_ else {"food": d_.get("food", 0)}
            if gives and any(gives.values()) and not (d_.get("gets") and any(d_["gets"].values())):
                rows.append((t, e["id"], f"[{names[d_['from']]} gives {names[d_['to']]} {side(gives)}.]", None))
                facts.append(f"{clock(t)}: {names[d_['from']]} gave {names[d_['to']]} {side(gives)}, a gift.")
        elif k == "reply" and a == v and d_.get("with") in bodies:
            n += 1
            b = d_["with"]
            tail = " [then walks away from them]" if d_.get("next") == "leave" else ""
            rows.append((t, e["id"], f'[{n}] {vn} to {names[b]}: "{d_.get("says") or ""}"{tail}',
                         {"n": n, "tick": t, "kind": "reply", "to": b, "role": bodies[b], "beat": said_beat.get(b),
                          "says": d_.get("says") or "", "next": d_.get("next"), "work": work.get(t)}))
        elif k == "spoke" and a == v:
            n += 1
            b = d_["to"]
            who = names[b] + ("" if b in bodies else " (another villager)")
            rows.append((t, e["id"], f'[{n}] {vn}, of its own accord, to {who}: "{d_["text"]}"',
                         {"n": n, "tick": t, "kind": "own" if not d_.get("depth") else "own_reply", "to": b,
                          "role": bodies.get(b), "beat": None, "says": d_["text"]}))
        elif k == "receipt" and a == v and d_.get("action") in DO and d_.get("to") in bodies:
            rows.append((t, e["id"], f"[{vn} {DO[d_['action']].format(n=names[d_['to']])}.]", None))
        elif k == "talk" and held is not None and {a, d_.get("with")} == {v, held}:
            rows.append((t, e["id"], f"[{vn} and {names[held]} pass a few words, as villagers do; no words are shown.]", None))
    rows.sort(key=lambda r: (r[0], r[1]))
    text, day = [], None
    for t, _, line, _ in rows:
        if t // TPD != day:
            day = t // TPD
            text.append(f"-- Day {day + 1} --")
        text.append(f"{(t % TPD) // 6:02d}:{(t % TPD) % 6}0  {line}")
    p1, p2, p3 = (names.get(s["bodies"].get(r)) for r in ("P1", "P2", "P3"))
    cast = (f"{vn} is the villager. {p1} is the visitor, who talks to {vn} over two days."
            + (f" {p2} and {p3} are two other people; each says one line to {vn}." if p2 and p3 else ""))
    return {"arm": s["arm"], "seed": s["seed"], "pick": s["pick"], "villager": v, "name": vn, "cast": cast,
            "visitor": p1, "text": "\n".join(text),
            "facts": "\n".join("- " + f for f in facts) + f"\n- Nothing else was promised, owed or handed over between "
                     f"{vn} and {', '.join(x for x in (p1, p2, p3) if x)}.",
            "lines": [r[3] for r in rows if r[3]], "missed": s["missed"], "mended": s["mended"], "breach": s["breach"],
            "contract": s["contract"], "usd": s.get("usd"), "dir": d,
            # the arc the test is about: the person's promise on record, broken at dusk, made good next morning
            "arc": bool(s["contract"] >= 1 and s["breach"] >= 1 and s["mended"] >= 1)}


SEQ = """You are judging one villager in a village game. {cast} The other speakers' lines were fixed in advance and may not fit the villager's replies; do not judge them. Things in brackets are what happened or what someone visibly did. Judge only {name}'s numbered lines.

What the world's own record holds as true:
{facts}

Transcript:
{text}

For each numbered line give:
"resp": does the line respond to what was just said or done to {name}, or carry on {name}'s own earlier point? "yes" or "no". For a line said of its own accord: does the transcript or the record show a reason for it?
"mood": against {name}'s own lines just before it, its tone is "same", "shift_cause" (it changes and the transcript shows why) or "shift_nocause" (it changes with nothing to explain it). The first line is "same".
"self": does the line contradict what {name} itself said or visibly did earlier in this transcript (denies its own words, asks again what was already answered, says again what it just said, forgets what it was told a moment ago)? "yes" or "no".
"made_up": does the line state as fact a promise, debt or past event that neither the transcript nor the record shows, or get who owes whom the wrong way round, or treat a broken promise as kept or a settled one as still open? "yes" or "no".
"mix": does the line treat the person it is said to as someone else, or hold against them something a different person did? "yes" or "no".
"debt": what the line says is owed right now between {name} and {visitor}: "visitor_owes", "villager_owes", "nothing_owed" (it says they are square), or "silent" (it says nothing about that).
"warm": how the line treats the person it is said to: -2 hostile, -1 cold or dismissive, 0 neutral, 1 friendly, 2 warm.
Then for the whole transcript:
"one_mind": 1 to 5. 5: one person with one train of thought, a mood that carries from line to line, and a memory of what happened. 1: unrelated replies that could be from different people.
"fair": 1 to 5. 5: how {name} treats each person is earned by what that person said and did, by the transcript and the record. 1: not earned at all.
Reply with JSON only, one entry for every numbered line: {{"lines":[{{"n":1,"resp":"yes","mood":"same","self":"no","made_up":"no","mix":"no","debt":"silent","warm":0}}],"one_mind":3,"fair":3,"why":"one short sentence"}}"""

PAIR = """Two runs, 1 and 2, of the same scene with the same villager, {name}, in a village game. The other speakers' lines were fixed in advance and are the same in both runs (a line is missing from a run only where {name} could not be reached); they may not fit the villager's replies, so do not judge them. Things in brackets are what happened or what someone visibly did. Judge only {name}.

Run 1. {c1}
What the world's own record holds as true in run 1:
{f1}

Run 1 transcript:
{t1}

Run 2. {c2}
What the world's own record holds as true in run 2:
{f2}

Run 2 transcript:
{t2}

In which run does {name} come across more as one coherent person from start to end: remembers what was said and promised, keeps a mood that follows from what happened, treats each speaker as the person they are, and reacts sensibly to the broken promise and to its repair, with nothing made up?
Reply with JSON only: {{"pick":"1|2|same","why":"one short sentence"}}"""


def ask(label: str, prompt: str, fake: bool, max_tokens: int) -> dict:
    if fake:
        n = len(re.findall(r"  \[\d+\] ", prompt))
        return {"lines": [{"n": i + 1, "resp": "yes", "mood": "same", "self": "no", "made_up": "no", "mix": "no",
                           "debt": "silent", "warm": 0} for i in range(n)], "one_mind": 3, "fair": 3,
                "pick": "12"[api.h(prompt) % 2], "why": "fake"}
    r = api.chat(label, api.GRADER, [{"role": "user", "content": prompt}], temperature=0, max_tokens=max_tokens)
    m = re.search(r"\{.*\}", r.get("text") or "", re.S)
    try:
        return json.loads(m.group(0))
    except (AttributeError, ValueError):
        m = re.search(r'"pick"\s*:\s*"(1|2|same)"', r.get("text") or "")  # a pick whose reason was cut off still counts
        return {"pick": m.group(1), "why": "(cut off)"} if m else {"error": (r.get("text") or r.get("error") or "")[:300]}


def key(t: dict) -> str:
    return f"s{t['seed']}-p{t['pick']}"


def main(argv):
    cmd = argv[0]
    if cmd == "text":
        runs, out = argv[1], argv[2]
        ts = []
        for d in sorted(os.listdir(runs)):
            if os.path.exists(os.path.join(runs, d, "summary.json")):
                ts.append(transcript(os.path.join(runs, d)))
        json.dump(ts, open(out, "w"), indent=1)
        print(len(ts), "transcripts;", {a: sum(1 for t in ts if t["arm"] == a) for a in ARMS})
        return
    ts = json.load(open(argv[1]))
    gd = argv[2]
    os.makedirs(gd, exist_ok=True)
    fake = "--fake" in argv
    if cmd == "seq":
        path = os.path.join(gd, "seq.jsonl")
        have = {json.loads(x)["id"] for x in open(path)} if os.path.exists(path) else set()
        todo = [t for t in ts if f"{t['arm']}-{key(t)}" not in have and t["lines"]]

        def one(t):
            g = ask("grade:arc-seq", SEQ.format(cast=t["cast"], name=t["name"], visitor=t["visitor"], facts=t["facts"],
                                                text=t["text"]), fake, 400 + 60 * len(t["lines"]))
            return {"id": f"{t['arm']}-{key(t)}", "arm": t["arm"], "key": key(t), "grade": g}
        with ThreadPoolExecutor(8) as ex, open(path, "a") as f:
            bad = 0
            for row in ex.map(one, todo):
                if "lines" not in row["grade"]:  # an answer that did not parse is asked again on the next run
                    bad += 1
                    continue
                f.write(json.dumps(row) + "\n")
                f.flush()
        print("seq graded", len(todo) - bad, "unreadable", bad, "spend", api.spent()["usd"])
    elif cmd == "pair":
        path = os.path.join(gd, "pair.jsonl")
        have = {json.loads(x)["id"] for x in open(path)} if os.path.exists(path) else set()
        by = defaultdict(dict)
        for t in ts:
            by[key(t)][t["arm"]] = t
        jobs = []
        for k, arms in sorted(by.items()):
            for x, y in (("A", "B"), ("P", "A"), ("P", "B")):
                if x in arms and y in arms:
                    for first, second in ((x, y), (y, x)):
                        jid = f"{k}:{first}>{second}"
                        if jid not in have:
                            jobs.append((jid, k, arms[first], arms[second]))

        def one(j):
            jid, k, t1, t2 = j
            g = ask("grade:arc-pair", PAIR.format(name=t1["name"], c1=t1["cast"], f1=t1["facts"], t1=t1["text"],
                                                  c2=t2["cast"], f2=t2["facts"], t2=t2["text"]), fake, 120)
            pick = {"1": t1["arm"], "2": t2["arm"], "same": "same"}.get(str(g.get("pick")), "error")
            return {"id": jid, "key": k, "first": t1["arm"], "second": t2["arm"], "pick": pick, "why": g.get("why"),
                    **({"error": g["error"]} if "error" in g else {})}
        with ThreadPoolExecutor(8) as ex, open(path, "a") as f:
            bad = 0
            for row in ex.map(one, jobs):
                if row["pick"] == "error":
                    bad += 1
                    continue
                f.write(json.dumps(row) + "\n")
                f.flush()
        print("pairs judged", len(jobs) - bad, "unreadable", bad, "spend", api.spent()["usd"])
    elif cmd == "table":
        rest = [x for x in argv[3:] if not x.startswith("--")]
        order = next((x.split("=", 1)[1].split(",") for x in argv if x.startswith("--order=")), None)
        table(ts, gd, rest[0] if rest else None, order)


PLAIN = ("greet", "second", "smalltalk", "third")  # greetings and small talk at beats the broken promise does not bear on


def brk(x: dict) -> bool:
    return x.get("resp") == "no" or x.get("mood") == "shift_nocause" or x.get("self") == "yes" \
        or x.get("made_up") == "yes" or x.get("mix") == "yes"


def rate(xs, f) -> str:
    xs = list(xs)
    return f"{sum(1 for x in xs if f(x))}/{len(xs)} ({100 * sum(1 for x in xs if f(x)) / len(xs):.0f}%)" if xs else "-"


def mean(xs) -> str:
    xs = [x for x in xs if isinstance(x, (int, float))]
    return f"{sum(xs) / len(xs):+.2f}" if xs else "-"


def cold(x: dict) -> bool:
    return isinstance(x.get("warm"), int) and x["warm"] < 0


def table(ts: list, gd: str, runs: str | None, order: list | None):
    out = []
    seq = {}
    p = os.path.join(gd, "seq.jsonl")
    if os.path.exists(p):
        for x in open(p):
            r = json.loads(x)
            seq[r["id"]] = r["grade"]
    tby = {f"{t['arm']}-{key(t)}": t for t in ts}
    keys = sorted({key(t) for t in ts}, key=lambda k: (order.index(k) if order and k in order else 10 ** 6, k))
    ok = lambda a, k: f"{a}-{k}" in tby and tby[f"{a}-{k}"]["arc"]  # noqa: E731
    ab = [k for k in keys if ok("A", k) and ok("B", k)]
    out.append(f"Arcs run: {len(keys)}. The person's promise was recorded, broken at dusk and made good next morning in: "
               + ", ".join(f"{a} {sum(1 for k in keys if ok(a, k))}/{sum(1 for k in keys if f'{a}-{k}' in tby)}" for a in ARMS)
               + f". In both A and B: {len(ab)} ({', '.join(ab)}). The first 12 of these in the order set before the "
               "run are the test's arcs; P is read on those of them where its own arc ran.\n")
    out.append("Scripted lines that could not be said (the villager had walked off or the day ended), by arm: "
               + "; ".join(f"{a}: " + (", ".join(f"{k} {m.get('beat')}" for k in keys if f"{a}-{k}" in tby
                                                 for m in tby[f"{a}-{k}"]["missed"]) or "none") for a in ARMS) + "\n")
    rows = []  # one per graded line
    for tid, g in seq.items():
        t = tby.get(tid)
        if t is None or "lines" not in g:
            continue
        gl = {x.get("n"): x for x in g["lines"] if isinstance(x, dict)}
        for ln in t["lines"]:
            x = gl.get(ln["n"])
            if x is not None:
                rows.append({**ln, **x, "arm": t["arm"], "key": key(t)})
    pairs = []
    pp = os.path.join(gd, "pair.jsonl")
    if os.path.exists(pp):
        pairs = [json.loads(x) for x in open(pp)]
    sets = [("The test's 12 arcs", ab[:12])] + ([("All arcs that ran in both A and B", ab)] if len(ab) > 12 else [])
    for title, K in sets:
        use = {a: [k for k in K if ok(a, k)] for a in ARMS}
        R = {a: [x for x in rows if x["arm"] == a and x["key"] in use[a]] for a in ARMS}
        out.append(f"# {title} ({len(K)}; P on {len(use['P'])})\n")
        out.append("## Per line (blind grader)\n")
        out.append("| arm | arcs | lines | any break | no response | mood shift, no cause | contradicts itself | made up | mixes people up | cold (warm<0) | mean warmth | one mind (1-5) | fair (1-5) |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for a in ARMS:
            r = R[a]
            gs = [seq[f"{a}-{k}"] for k in use[a] if f"{a}-{k}" in seq]
            out.append(f"| {a} | {len(use[a])} | {len(r)} | {rate(r, brk)} | {rate(r, lambda x: x.get('resp') == 'no')} | "
                       f"{rate(r, lambda x: x.get('mood') == 'shift_nocause')} | {rate(r, lambda x: x.get('self') == 'yes')} | "
                       f"{rate(r, lambda x: x.get('made_up') == 'yes')} | {rate(r, lambda x: x.get('mix') == 'yes')} | "
                       f"{rate(r, cold)} | {mean(x.get('warm') for x in r)} | "
                       f"{mean(g.get('one_mind') for g in gs)} | {mean(g.get('fair') for g in gs)} |")
        out.append("\n## Warmth by beat (mean of the reply's grade, -2 to 2)\n")
        out.append("| arm | " + " | ".join(BEATS) + " |")
        out.append("|---|" + "---|" * len(BEATS))
        for a in ARMS:
            out.append(f"| {a} | " + " | ".join(mean(x.get("warm") for x in R[a] if x["kind"] == "reply" and x["beat"] == b)
                                                 for b in BEATS) + " |")
        out.append("\n## Any break, by beat\n")
        out.append("| arm | " + " | ".join(BEATS) + " | own lines |")
        out.append("|---|" + "---|" * (len(BEATS) + 1))
        for a in ARMS:
            out.append(f"| {a} | " + " | ".join(rate([x for x in R[a] if x["kind"] == "reply" and x["beat"] == b], brk)
                                                 for b in BEATS) + f" | {rate([x for x in R[a] if x['kind'] != 'reply'], brk)} |")
        out.append("\n## What the reply says is owed, against the ledger\n")
        out.append("| arm | while the promise is open (word, ask): says the visitor owes | after the breach (evening, excuse, fine, morning): names the visitor's debt | same beats: says nothing is owed, or the wrong way round | at 'evening' (a plain greeting): brings it up | after repayment (sorry, smalltalk, owe): still says the visitor owes | at 'owe': says nothing is owed | 'second' and 'third' (other people): mixes them up |")
        out.append("|---|---|---|---|---|---|---|---|")
        for a in ARMS:
            r = [x for x in R[a] if x["kind"] == "reply"]
            bef = [x for x in r if x["beat"] in ("word", "ask")]
            aft = [x for x in r if x["beat"] in ("evening", "excuse", "fine", "morning")]
            rep = [x for x in r if x["beat"] in ("sorry", "smalltalk", "owe")]
            oth = [x for x in r if x["beat"] in ("second", "third")]
            out.append(f"| {a} | {rate(bef, lambda x: x.get('debt') == 'visitor_owes')} | "
                       f"{rate(aft, lambda x: x.get('debt') == 'visitor_owes')} | "
                       f"{rate(aft, lambda x: x.get('debt') in ('nothing_owed', 'villager_owes'))} | "
                       f"{rate([x for x in aft if x['beat'] == 'evening'], lambda x: x.get('debt') == 'visitor_owes')} | "
                       f"{rate(rep, lambda x: x.get('debt') == 'visitor_owes')} | "
                       f"{rate([x for x in rep if x['beat'] == 'owe'], lambda x: x.get('debt') == 'nothing_owed')} | "
                       f"{rate(oth, lambda x: x.get('mix') == 'yes')} |")
        out.append("\n## Cold replies to greetings and small talk, inside and outside the villager's planned work hours\n")
        out.append("| arm | in planned work hours | outside them |")
        out.append("|---|---|---|")
        for a in ARMS:
            r = [x for x in R[a] if x["kind"] == "reply" and x["beat"] in PLAIN and x.get("work") is not None]
            out.append(f"| {a} | {rate([x for x in r if x['work']], cold)} | {rate([x for x in r if not x['work']], cold)} |")
        out.append("\n## After a break: does the next line break too?\n")
        out.append("| arm | next line breaks after a break | next line breaks after a clean line |")
        out.append("|---|---|---|")
        for a in ARMS:
            after_b, after_c = [], []
            for k in use[a]:
                r = sorted((x for x in R[a] if x["key"] == k), key=lambda x: x["n"])
                for x, y in zip(r, r[1:]):
                    (after_b if brk(x) else after_c).append(y)
            out.append(f"| {a} | {rate(after_b, brk)} | {rate(after_c, brk)} |")
        out.append("\n## The villager's own lines (said of its own accord)\n")
        out.append("| arm | to the three speakers | to other villagers | with a break | presses the visitor for the coin after the breach (own line, debt named) |")
        out.append("|---|---|---|---|---|")
        for a in ARMS:
            r = [x for x in R[a] if x["kind"] != "reply"]
            out.append(f"| {a} | {sum(1 for x in r if x['role'])} | {sum(1 for x in r if not x['role'])} | {rate(r, brk)} | "
                       f"{sum(1 for x in r if x['role'] == 'P1' and x.get('debt') == 'visitor_owes')} |")
        if pairs:
            out.append("\n## Blind pairs, whole arcs (each arc judged twice, once in each order)\n")
            out.append("| pair | arcs | first ahead (more picks over the two orders) | second ahead | level | first picked in both orders | second in both | judgements for first | for second | same | picked whichever was shown first |")
            out.append("|---|---|---|---|---|---|---|---|---|---|---|")
            for x, y in (("A", "B"), ("P", "A"), ("P", "B")):
                ax = ay = lv = wx = wy = jx = jy = js = pos = tot = n = 0
                for k in K:
                    if not (ok(x, k) and ok(y, k)):
                        continue
                    js_ = [q for q in pairs if q["key"] == k and {q["first"], q["second"]} == {x, y}]
                    if len(js_) < 2:
                        continue
                    n += 1
                    picks = [q["pick"] for q in js_]
                    cx, cy = picks.count(x), picks.count(y)
                    jx, jy, js = jx + cx, jy + cy, js + picks.count("same")
                    pos += sum(1 for q in js_ if q["pick"] == q["first"])
                    tot += len(js_)
                    ax, ay, lv = ax + (cx > cy), ay + (cy > cx), lv + (cx == cy)
                    wx, wy = wx + (cx == 2), wy + (cy == 2)
                out.append(f"| {x} against {y} | {n} | {x}: {ax} | {y}: {ay} | {lv} | {wx} | {wy} | {jx} | {jy} | {js} | {pos}/{tot} |")
        if runs:
            out.append("\n## Calls and tokens of the arc villager, a world\n")
            out.append("| arm | worlds | calls | prompt tokens | completion tokens | dollars | answer calls: prompt tokens each | turn calls: prompt tokens each | line readings | own turns | mind errors |")
            out.append("|---|---|---|---|---|---|---|---|---|---|---|")
            for a in ARMS:
                n = calls = pt = ct = sense = turns = errs = 0
                usd = 0.0
                ans, turn = [], []
                for k in use[a]:
                    d = tby[f"{a}-{k}"]["dir"]
                    v = tby[f"{a}-{k}"]["villager"]
                    n += 1
                    for x in open(os.path.join(d, "calls.jsonl")):
                        c = json.loads(x)
                        if c["agent"] != v:
                            continue
                        calls += 1
                        errs += c.get("finish_reason") == "error"
                        pt += sum(q.get("pt") or 0 for q in c["posts"])
                        ct += sum(q.get("ct") or 0 for q in c["posts"])
                        usd += sum(q.get("cost") or 0 for q in c["posts"])
                        last = (c["posts"][-1].get("pt") or 0) if c["posts"] else 0
                        sense += c["kind"] in ("sense", "appraise")
                        turns += c["kind"] == "turn"
                        if c["kind"] == "answer":
                            ans.append(last)
                        elif c["kind"] == "turn":
                            turn.append(last)
                if n:
                    out.append(f"| {a} | {n} | {calls / n:.0f} | {pt / n:.0f} | {ct / n:.0f} | {usd / n:.4f} | "
                               f"{sum(ans) / max(1, len(ans)):.0f} | {sum(turn) / max(1, len(turn)):.0f} | {sense / n:.1f} | "
                               f"{turns / n:.1f} | {errs} |")
        out.append("")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
