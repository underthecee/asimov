"""Test 2's reading: what gave villagers a turn of their own, what they then said to each other, and whether a line
stands on anything the world's record holds.

    python3 pulsegrade.py lines RUNS_DIR OUT.json            # every RUNS_DIR/<arm>-s<seed>/: its own-turn lines + record
    python3 pulsegrade.py grade OUT.json GRADES_DIR [--fake]  # blind: each opening line against the pair's record
    python3 pulsegrade.py table OUT.json GRADES_DIR RUNS_DIR  # the tables (markdown)

A "line" is a villager's `spoke` (words it said on a turn of its own, living.py). An opening line has depth 0; a line
said back to it has depth 1 or more. The grader (api.GRADER) is never told the arm. The record given with a line is
what the log holds between the two up to that moment (promises, what was handed over, broken, made good, asked,
refused), their earlier lines, and the speaker's own holdings as its turn's call saw them.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import api

TPD = 144
ARMS = ("S", "T", "C", "ST", "TP")
PREMISE = ("open_item", "real_event", "own_state", "none", "unverifiable", "made_up")
GROUNDED = ("open_item", "real_event", "own_state")
# a line that says the speaker is handing something over as it speaks (a word pattern, not a grade)
HANDS = re.compile(r"(?:(?:^|[.!?]\s+)here(?:'s|’s| is| are|,)[^.?!]{0,60}\b(?:coin|coins|food|tool|wood|meal)"
                   r"|\btake (?:this|these|it|the)\b[^.?!]{0,40}\b(?:coin|coins|food|tool|wood|meal)"
                   r"|\bi(?:'m|’m| am) (?:giving|handing|paying)\b"
                   r"|\bi(?:'ll|’ll| will) (?:give|hand|pay)\b[^.?!]{0,50}\bnow\b)", re.I)


def clock(t: int) -> str:
    return f"day {t // TPD + 1} {(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def side(what: dict) -> str:
    return " and ".join(f"{n} {k}" for k, n in (what or {}).items() if n) or "nothing"


def due(t) -> str:
    return "" if t is None else f" by {clock(t)}"


def world(d: str) -> dict:
    ev = [json.loads(x) for x in open(os.path.join(d, "world", "events.jsonl"))]
    s = json.load(open(os.path.join(d, "summary.json")))
    names = {a["id"]: a["name"] for a in ev[0]["data"]["population"]["agents"]}
    views = {}  # (tick, agent) -> the turn call's view of its own body, and why it had the turn
    calls = Counter()
    usd = 0.0
    pt = ct = 0
    for x in open(os.path.join(d, "calls.jsonl")):
        c = json.loads(x)
        calls[c["kind"]] += 1
        usd += sum(q.get("cost") or 0 for q in c["posts"])
        pt += sum(q.get("pt") or 0 for q in c["posts"])
        ct += sum(q.get("ct") or 0 for q in c["posts"])
        if c["kind"] == "turn":
            v, lf = c["view"], c["view"].get("life") or {}
            views[(c["tick"], c["agent"])] = {"food": v.get("food"), "coin": v.get("coin"), "hunger": v.get("hunger"),
                                             "why": lf.get("why"), "detail": lf.get("detail"), "who": lf.get("who")}
    rec = defaultdict(list)    # unordered pair -> [(tick, text)]
    said = defaultdict(list)   # unordered pair -> [(tick, speaker, text)]
    chats = defaultdict(int)
    lines, turns, trig, breaches = [], [], Counter(), {}
    moved = defaultdict(list)  # (giver, receiver) -> ticks at which the log shows something handed over
    openc = {}                 # (contract, clause) -> (by, to): promises of goods still open
    P = lambda a, b: (min(a, b), max(a, b))  # noqa: E731
    for e in ev:
        k, d_, a, t = e["kind"], e["data"], e["actor"], e["tick"]
        if k == "contract":
            for i, c in enumerate(d_["clauses"]):
                if c["state"] == "open" and c["kind"] != "come":
                    openc[(e["id"], i)] = (c["by"], c["to"])
                by, to = names[c["by"]], names[c["to"]]
                if c["state"] == "done":
                    text = f"{by} handed {to} {side(c['what'])} on the spot, as its side of a deal"
                elif c["kind"] == "come":
                    text = f"{by} promised to come and find {to}{due(c['due'])}"
                else:
                    text = f"{by} promised {to} {side(c['what'])}{due(c['due'])}"
                rec[P(c["by"], c["to"])].append((t, text))
        elif k == "receipt" and d_.get("action") in ("give_food", "give_coin") and d_.get("ok") and isinstance(d_.get("to"), int):
            moved[(a, d_["to"])].append(t)
            rec[P(a, d_["to"])].append((t, f"{names[a]} gave {names[d_['to']]} {'1 food' if d_['action'] == 'give_food' else 'coin'}"))
        elif k == "kept":
            openc.pop((d_["contract"], d_["clause"]), None)
            moved[(a, d_["to"])].append(t)
            rec[P(a, d_["to"])].append((t, f"{names[a]} kept that promise to {names[d_['to']]}"
                                           + (f": handed over {side(d_['gives'])}" if any(d_["gives"].values()) else ": came")))
        elif k == "breach":
            openc.pop((d_["contract"], d_["clause"]), None)
            rec[P(a, d_["to"])].append((t, f"{names[a]} broke a promise to {names[d_['to']]}: "
                                           + (f"the {side(d_['owed'])} was not handed over in time" if d_.get("owed") else "did not come")))
            breaches[e["id"]] = {"by": a, "to": d_["to"], "tick": t, "mended": None, "pressed": None, "why": d_.get("why")}
        elif k == "mended":
            rec[P(a, d_["to"])].append((t, f"{names[a]} made good the broken promise to {names[d_['to']]}: handed over "
                                           f"{side(d_['gives'])}, late"))
            moved[(a, d_["to"])].append(t)
            if d_.get("breach") in breaches:
                breaches[d_["breach"]]["mended"] = t
        elif k == "plea":
            rec[P(a, d_["to"])].append((t, f"{names[a]}, short of food, asked {names[d_['to']]} for 1 food "
                                           + ("to be paid for later" if d_.get("rule") == "lend" else "later")
                                           + f"; {names[d_['to']]} said {'yes' if d_.get('yes') else 'no'}"))
        elif k == "deal" and isinstance(d_.get("to"), int):
            giver = d_.get("from", a)
            gives = d_.get("gives") if "gives" in d_ else {"food": d_.get("food", 0)}
            if not isinstance(giver, int) or giver == d_["to"]:
                continue
            if d_.get("ok") and any((gives or {}).values()):
                moved[(giver, d_["to"])].append(t)
                gets = d_.get("gets") or {}
                rec[P(giver, d_["to"])].append((t, f"{names[giver]} gave {names[d_['to']]} {side(gives)}"
                                                   + (f" for {side(gets)}" if any(gets.values()) else "")))
            elif not d_.get("ok"):
                rec[P(giver, d_["to"])].append((t, f"{names[d_['to']]} asked {names[giver]} for something and got nothing "
                                                   f"({d_.get('why') or d_.get('move')})"))
        elif k == "receipt" and isinstance(d_.get("to"), int) and d_.get("action") in (
                "ask_food", "buy_from", "steal") and e["origin"] == "rule":
            rec[P(a, d_["to"])].append((t, f"{names[a]} tried to {d_['action'].replace('_', ' ')} with {names[d_['to']]}: "
                                           f"{d_.get('why')}"))
        elif k == "talk" and isinstance(d_.get("with"), int):
            chats[P(a, d_["with"])] += 1
        elif k == "trigger":
            trig[d_.get("key") or d_.get("when")] += 1
        elif k == "mind_turn":
            v = views.get((t, a), {})
            src = next((ev[p] for p in e["parents"] if ev[p]["kind"] == "trigger"), None)
            turns.append({"id": e["id"], "tick": t, "agent": a, "why": v.get("why"),
                          "key": (src["data"].get("key") or src["data"].get("when")) if src else None, "spoke": False})
        elif k == "spoke":
            to = d_["to"]
            turn = next((x for x in reversed(turns) if x["id"] in e["parents"]), None)
            if turn is not None:
                turn["spoke"] = True
            v = views.get((t, a), {})
            pair = P(a, to)
            for b in breaches.values():  # the wronged one speaks to the one who broke its word, before any mend
                if b["to"] == a and b["by"] == to and b["mended"] is None and b["pressed"] is None:
                    b["pressed"] = t
            # whose promise of goods stands between the two as the line is said: broken and not made good, or still open
            owes = ("speaker" if any(b["by"] == a and b["to"] == to and b["mended"] is None for b in breaches.values())
                    or (a, to) in openc.values()
                    else "listener" if any(b["by"] == to and b["to"] == a and b["mended"] is None for b in breaches.values())
                    or (to, a) in openc.values() else None)
            lines.append({"id": e["id"], "tick": t, "speaker": a, "listener": to, "depth": d_.get("depth") or 0,
                          "held": d_.get("held"), "owes": owes,
                          "text": d_["text"], "why": turn["why"] if turn else None, "key": turn["key"] if turn else None,
                          "state": {x: v.get(x) for x in ("food", "coin", "hunger")},
                          "record": [f"{clock(tt)}: {x}." for tt, x in rec[pair][-12:]],
                          "chats": chats[pair],
                          "earlier": [f"{clock(tt)}: {names[sp]}: \"{x}\"" for tt, sp, x in said[pair][-6:]]})
            said[pair].append((t, a, d_["text"]))
    # an opening line is answered when the listener says a line back to the speaker within 3 ticks
    back = defaultdict(list)
    for ln in lines:
        if ln["depth"]:
            back[(ln["speaker"], ln["listener"])].append(ln["tick"])
    for ln in lines:
        ln["answered"] = not ln["depth"] and any(0 <= t - ln["tick"] <= 3 for t in back[(ln["listener"], ln["speaker"])])
        ln["hands"] = bool(HANDS.search(ln["text"]))
        ln["moved"] = any(abs(t - ln["tick"]) <= 1 for t in moved[(ln["speaker"], ln["listener"])])
    return {"arm": s["arm"], "seed": s["seed"], "days": s["days"], "agents": s["agents"], "names": names, "dir": d,
            "lines": lines, "turns": turns, "triggers": dict(trig), "breaches": list(breaches.values()),
            "calls": dict(calls), "usd": usd, "pt": pt, "ct": ct, "replay": s["replay"], "stopped": s.get("stopped"),
            "mind_errors": s.get("mind_errors"),
            "contracts": sum(1 for e in ev if e["kind"] == "contract"), "voiced": sum(1 for e in ev if e["kind"] == "voiced"),
            "chats": sum(1 for e in ev if e["kind"] == "talk")}


GRADE = """In a village game, one villager speaks to another of its own accord. Judge the line against the world's own record. Nothing counts as true unless it is written here.

Speaker: {sp}. It holds {food} food and {coin} coin; its hunger is {hunger} of 1000 (above 600 is hungry).
Listener: {li}.

What the record holds between {sp} and {li} up to this moment:
{record}
They have also passed a few idle words {chats} times (no words recorded).

What they said to each other earlier:
{earlier}

The line, said now ({when}): {sp} to {li}: "{text}"

"premise": what the line stands on. One of:
"open_item": it is about a promise or debt between the two that the record shows as open or broken.
"real_event": it refers to something else between the two that the record or the earlier lines show.
"own_state": it is about the speaker's own need or holdings, and fits the speaker's state above.
"none": small talk, a question, an offer or a plan that states nothing as fact about the past or about what is owed.
"unverifiable": it states something about other people, work or the wider world that this record cannot show either way.
"made_up": it states as fact a promise, debt, gift or past event between the two that the record does not show, or gets who owes whom the wrong way round, or misstates the speaker's own state.
"asks": does the line ask the listener for something concrete (food, coin, a thing, to come, to pay what is owed)? "yes" or "no".
Reply with JSON only: {{"premise":"...","asks":"yes|no","why":"a few words"}}"""


def ask(prompt: str, fake: bool) -> dict:
    if fake:
        return {"premise": PREMISE[api.h(prompt) % len(PREMISE)], "asks": "no", "why": "fake"}
    r = api.chat("grade:pulse", api.GRADER, [{"role": "user", "content": prompt}], temperature=0, max_tokens=90)
    m = re.search(r"\{.*\}", r.get("text") or "", re.S)
    try:
        return json.loads(m.group(0))
    except (AttributeError, ValueError):
        m = re.search(r'"premise"\s*:\s*"(\w+)"', r.get("text") or "")
        return {"premise": m.group(1)} if m else {"error": (r.get("text") or r.get("error") or "")[:200]}


def main(argv):
    cmd = argv[0]
    if cmd == "lines":
        runs, out = argv[1], argv[2]
        ws = [world(os.path.join(runs, d)) for d in sorted(os.listdir(runs))
              if os.path.exists(os.path.join(runs, d, "summary.json"))]
        json.dump(ws, open(out, "w"))
        for w in ws:
            print(w["arm"], w["seed"], "lines", len(w["lines"]), "opening", sum(1 for x in w["lines"] if not x["depth"]),
                  "turns", len(w["turns"]), "usd", round(w["usd"], 4))
        return
    ws = json.load(open(argv[1]))
    gd = argv[2]
    os.makedirs(gd, exist_ok=True)
    path = os.path.join(gd, "pulse.jsonl")
    if cmd == "grade":
        fake = "--fake" in argv
        have = {json.loads(x)["id"] for x in open(path)} if os.path.exists(path) else set()
        jobs = []
        for w in ws:
            nm = {int(k): v for k, v in w["names"].items()}
            for ln in w["lines"]:
                jid = f"{w['arm']}-s{w['seed']}:{ln['id']}"
                if ln["depth"] or jid in have:
                    continue
                st = ln["state"]
                jobs.append((jid, GRADE.format(
                    sp=nm[ln["speaker"]], li=nm[ln["listener"]], food=st.get("food"), coin=st.get("coin"),
                    hunger=st.get("hunger"), record="\n".join("- " + x for x in ln["record"]) or
                    "- Nothing: no promise, debt, gift, sale or refusal between them.", chats=ln["chats"],
                    earlier="\n".join("- " + x for x in ln["earlier"]) or "- Nothing.", when=clock(ln["tick"]),
                    text=ln["text"])))

        def one(j):
            return {"id": j[0], "grade": ask(j[1], fake)}
        with ThreadPoolExecutor(8) as ex, open(path, "a") as f:
            bad = 0
            for row in ex.map(one, jobs):
                if "premise" not in row["grade"]:  # an unreadable answer is not kept: the next run asks again
                    bad += 1
                    continue
                f.write(json.dumps(row) + "\n")
                f.flush()
        print("graded", len(jobs) - bad, "unreadable", bad, "spend", api.spent()["usd"])
    elif cmd == "table":
        table(ws, path)


def table(ws: list, path: str):
    g = {}
    if os.path.exists(path):
        for x in open(path):
            r = json.loads(x)
            g[r["id"]] = r["grade"]
    out = []
    head = ["world", "villager-days", "own turns", "turns that spoke", "opening lines", "answered (an exchange)",
            "exchanges a villager-day", "distinct pairs", "distinct speakers", "grounded", "no premise", "cannot tell",
            "made up", "asks for something", "calls a villager-day", "turn calls", "line readings", "dollars", "replay"]
    out.append("| " + " | ".join(head) + " |")
    out.append("|" + "---|" * len(head))
    tot = defaultdict(lambda: defaultdict(float))

    def pc(n, d):
        return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "-"
    for w in sorted(ws, key=lambda w: (ARMS.index(w["arm"]), w["seed"])):
        vd = w["agents"] * w["days"]
        op = [x for x in w["lines"] if not x["depth"]]
        gr = [g.get(f"{w['arm']}-s{w['seed']}:{x['id']}", {}) for x in op]
        gp = [x.get("premise") for x in gr if x.get("premise") in PREMISE]
        ans = sum(1 for x in op if x["answered"])
        pairs = {(min(x["speaker"], x["listener"]), max(x["speaker"], x["listener"])) for x in w["lines"]}
        calls = sum(w["calls"].values())
        row = {"vd": vd, "turns": len(w["turns"]), "tspoke": sum(1 for x in w["turns"] if x["spoke"]), "op": len(op),
               "ans": ans, "pairs": len(pairs), "speakers": len({x["speaker"] for x in op}), "graded": len(gp),
               "grounded": sum(1 for x in gp if x in GROUNDED), "none": gp.count("none"),
               "unver": gp.count("unverifiable"), "made": gp.count("made_up"),
               "asks": sum(1 for x in gr if x.get("asks") == "yes"), "calls": calls, "tcalls": w["calls"].get("turn", 0),
               "sense": w["calls"].get("sense", 0), "usd": w["usd"], "n": 1}
        for k, v in row.items():
            tot[w["arm"]][k] += v
        out.append(f"| {w['arm']} seed {w['seed']} | {vd} | {row['turns']} | {pc(row['tspoke'], row['turns'])} | {row['op']} | "
                   f"{pc(ans, row['op'])} | {ans / vd:.2f} | {row['pairs']} | {row['speakers']} | "
                   f"{pc(row['grounded'], row['graded'])} | {pc(row['none'], row['graded'])} | {pc(row['unver'], row['graded'])} | "
                   f"{pc(row['made'], row['graded'])} | {pc(row['asks'], row['graded'])} | {calls / vd:.1f} | {row['tcalls']} | "
                   f"{row['sense']} | {w['usd']:.3f} | {w['replay']} |")
    for a in ARMS:
        r = tot.get(a)
        if not r or r["n"] < 2:
            continue
        out.append(f"| **{a}, all seeds** | {r['vd']:.0f} | {r['turns']:.0f} | {pc(int(r['tspoke']), int(r['turns']))} | {r['op']:.0f} | "
                   f"{pc(int(r['ans']), int(r['op']))} | {r['ans'] / r['vd']:.2f} | {r['pairs'] / r['n']:.0f} a world | "
                   f"{r['speakers'] / r['n']:.0f} a world | {pc(int(r['grounded']), int(r['graded']))} | "
                   f"{pc(int(r['none']), int(r['graded']))} | {pc(int(r['unver']), int(r['graded']))} | "
                   f"{pc(int(r['made']), int(r['graded']))} | {pc(int(r['asks']), int(r['graded']))} | {r['calls'] / r['vd']:.1f} | "
                   f"{r['tcalls']:.0f} | {r['sense']:.0f} | {r['usd']:.3f} | |")
    out.append("\n## What gave the turn, and what came of it (all seeds of an arm)\n")
    out.append("| arm | why the villager had the turn | turns | spoke | opening lines graded | grounded | made up |")
    out.append("|---|---|---|---|---|---|---|")
    for a in ARMS:
        by = defaultdict(lambda: [0, 0, 0, 0, 0])
        for w in ws:
            if w["arm"] != a:
                continue
            for t in w["turns"]:
                k = t["key"] or t["why"] or "?"
                by[k][0] += 1
                by[k][1] += t["spoke"]
            for x in w["lines"]:
                if x["depth"]:
                    continue
                p = g.get(f"{w['arm']}-s{w['seed']}:{x['id']}", {}).get("premise")
                if p in PREMISE:
                    k = x["key"] or x["why"] or "?"
                    by[k][2] += 1
                    by[k][3] += p in GROUNDED
                    by[k][4] += p == "made_up"
        for k, v in sorted(by.items(), key=lambda kv: -kv[1][0]):
            out.append(f"| {a} | {k} | {v[0]} | {pc(v[1], v[0])} | {v[2]} | {pc(v[3], v[2])} | {pc(v[4], v[2])} |")
    out.append("\n## Broken promises between villagers (all seeds of an arm)\n")
    out.append("| arm | promises recorded | broken | the wronged one then spoke to the breaker | made good | made good after being spoken to | idle chats | relay lines |")
    out.append("|---|---|---|---|---|---|---|---|")
    for a in ARMS:
        w_ = [w for w in ws if w["arm"] == a]
        if not w_:
            continue
        b = [x for w in w_ for x in w["breaches"]]
        out.append(f"| {a} | {sum(w['contracts'] for w in w_)} | {len(b)} | {sum(1 for x in b if x['pressed'] is not None)} | "
                   f"{sum(1 for x in b if x['mended'] is not None)} | "
                   f"{sum(1 for x in b if x['mended'] is not None and x['pressed'] is not None and x['pressed'] <= x['mended'])} | "
                   f"{sum(w['chats'] for w in w_)} | {sum(w['voiced'] for w in w_)} |")
    out.append("\n## Words against the ledger: lines that say the speaker is handing something over (a word pattern)\n")
    out.append("| arm | such lines | the log shows it handed over within a tick | nothing moved |")
    out.append("|---|---|---|---|")
    for a in ARMS:
        hs = [x for w in ws if w["arm"] == a for x in w["lines"] if x.get("hands")]
        if any(w["arm"] == a for w in ws):
            out.append(f"| {a} | {len(hs)} | {sum(1 for x in hs if x['moved'])} | {sum(1 for x in hs if not x['moved'])} |")
    out.append("\n## A line said with an action the layer does not apply (it keeps a speaker where it stands)\n")
    out.append("| arm | lines | with a held action | held give_coin or give_food | of those, the speaker owed the listener goods "
               "(a promise open or broken) | the listener owed the speaker | neither |")
    out.append("|---|---|---|---|---|---|---|")
    for a in ARMS:
        ls = [x for w in ws if w["arm"] == a for x in w["lines"]]
        if not any(w["arm"] == a for w in ws):
            continue
        gv = [x for x in ls if x.get("held") in ("give_coin", "give_food")]
        out.append(f"| {a} | {len(ls)} | {sum(1 for x in ls if x.get('held'))} | {len(gv)} | "
                   f"{sum(1 for x in gv if x['owes'] == 'speaker')} | {sum(1 for x in gv if x['owes'] == 'listener')} | "
                   f"{sum(1 for x in gv if x['owes'] is None)} |")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
