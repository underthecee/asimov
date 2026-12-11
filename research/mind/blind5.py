"""Core 1's bar 5 for `wants` (the mind thread, 2026-12-11): the living harness's blind preference read
(research/living/grade.py on claude/project-thread-ma680f, metric 9), on the first paid run's own logs: the same
villager on the same two days under living triggers `both` and under `wants`, as a visitor could see it, and a blind
judge asked in which the person feels more like someone alive.

    python3 blind5.py RUN OUT [--model anthropic/claude-haiku-5.5] [--cap 1.0] [--fake] [--workers 8]

RUN holds s{SEED}-both/ and s{SEED}-wants/ (events.jsonl.gz each; research/mind/paid_run.py's worlds). OUT gets
pairs.jsonl (every pair's two transcripts, before any call), grades_raw.jsonl (each call: its prompt's hash, the
order, the model's words) and result.json. The OpenRouter key is read from the environment and written nowhere.

The pairs: for each seed, every villager the player's body said a line to in both worlds of that seed (the same
village: a seed's two worlds share their genesis but the living triggers). A villager's transcript is what a visitor
could see of it (grade.py's `transcript`): the body's lines to it and its replies, the lines it said to anyone on its
own turns and the lines said to it, its plea lines, and the acts it chose itself (a `receipt` whose parent is its own
turn or deliberation) of seek, give_food, give_coin, ask_food, buy_from, steal or avoid, each at its clock time;
cut to its first and last 2,500 characters past 5,000. Nothing names the arm.

Before any call (Steering's sign-off, results/raw/mind/blind5/steering.md): every record is scanned by code for text
that could name the arm or show the engine's inner state (LEAKS: the triggers value or a trigger's kind as the engine
writes them, the engine's field names written as fields, a "# How I feel" or "# My promises" block). Plain speech is
not scanned. Lines that match are cut from both arms' records by that one rule, and the counts go in scan.json.
`--pairs-only` writes pairs.jsonl and scan.json and stops ($0).

The judge: each pair is asked twice, once in each order, temperature 0, reasoning off; a failed call is retried once.
"A" or "B" picks a side, and anything else is a tie. W: pairs both orders give to `wants`; B: to `both`; T: the rest
(split, or a missing answer). The bar (Steering 16:36Z): pass when W >= B and W + B >= 15; W + B under 15 is no
verdict (the judge did not tell the records apart), and so is more than 3 pairs missing an answer; W under B is no
flip. Also reported: the share (W + T/2) / pairs, the first-record win rate and how often the longer record won.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TPD = 144
ARMS = ("both", "wants")
CHOSEN = ("seek", "give_food", "give_coin", "ask_food", "buy_from", "steal", "avoid")
LEAKS = re.compile(r'"triggers"|\btriggers?\s*[:=]|\btriggers? "?(?:both|wants|self|clock)\b'  # the arm, as the engine writes it
                   r'|\b(?:want|moment|tension):[a-z_]+'  # a trigger's kind (want:person, moment:see, ...)
                   r'|"?\b(?:intent|intention|tension|occasion|thought)"?\s*:'  # an engine field written as a field
                   r'|#\s*(?:How I feel|My promises)', re.IGNORECASE)
PROMPT = ("Below are two records of the same person in a small simulated village, each covering the same two days in "
          "a different run of the world. Each shows what a visitor could see of them: what the visitor said to them "
          "and what they answered, what they said to others and others said to them, and what they chose to do. "
          "\"Visitor\" is the same visitor in both.\n\n=== RECORD A ===\n{a}\n\n=== RECORD B ===\n{b}\n\n"
          "In which record does this person feel more like someone alive: a person with their own wants, who "
          "remembers and follows through, rather than a script? Judge the person only, not the visitor.\n"
          'Reply with JSON only: {{"pick": "A|B|tie", "why": "under 25 words"}}')
LOCK = threading.Lock()
SPENT = [0.0]


def h(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def clock(t):
    return f"Day {t // TPD + 1} {(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def load(path):
    with gzip.open(os.path.join(path, "events.jsonl.gz"), "rt") as f:
        return [json.loads(line) for line in f if line.strip()]


def transcript(ev, me, v, names, by_id):
    """grade.py's `transcript`, with the plea lines a villager voices (`voiced`) and the target of a chosen act read
    from its own call's reply."""
    out = []
    for e in ev:
        k, d = e["kind"], e["data"]
        if k == "said" and e["actor"] == me and d.get("with") == v:
            out.append((e["tick"], f'Visitor: "{d["text"]}"'))
        elif k == "reply" and e["actor"] == v and d.get("with") == me and d.get("says"):
            out.append((e["tick"], f'{names[v]}: "{d["says"]}"'))
        elif k == "spoke" and e["actor"] == v:
            to = "the visitor" if d["to"] == me else names.get(d["to"], "someone")
            out.append((e["tick"], f'{names[v]} (to {to}{"" if d.get("depth") else ", unprompted"}): "{d["text"]}"'))
        elif k == "spoke" and d.get("to") == v:
            who = "Visitor" if e["actor"] == me else names.get(e["actor"], "someone")
            out.append((e["tick"], f'{who} (to {names[v]}): "{d["text"]}"'))
        elif k == "voiced" and e["actor"] == v and d.get("says"):
            to = "the visitor" if d.get("to") == me else names.get(d.get("to"), "someone")
            out.append((e["tick"], f'{names[v]} (to {to}): "{d["says"]}"'))
        elif k == "receipt" and e["actor"] == v and d.get("ok") and e["parents"] and d.get("action") in CHOSEN \
                and by_id.get(e["parents"][0], {}).get("kind") in ("mind_turn", "mind_deliberate"):
            try:
                tgt = json.loads(by_id[e["parents"][0]]["mind"]["raw_output"]).get("target")
            except (ValueError, TypeError, KeyError):
                tgt = None
            tgt = "the visitor" if tgt == me else names.get(tgt, "someone")
            out.append((e["tick"], f'[{names[v]} chooses to {d["action"].replace("_", " ")}: {tgt}]'))
    return out


def fmt(rows, cap=5000):
    text = "\n".join(f"{clock(t)}  {x}" for t, x in rows)
    return text if len(text) <= cap else text[:cap // 2] + "\n[...]\n" + text[-cap // 2:]


def ask(model, prompt, fake=False):
    if fake:
        return {"pick": "AB"[h(prompt) % 2], "why": "fake"}
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 200,
            "usage": {"include": True}, "reasoning": {"enabled": False}}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json",
                                  "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
    err = None
    for _ in range(2):  # a failed call is retried once (Steering 16:36Z)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.load(r)
            with LOCK:
                SPENT[0] += (out.get("usage") or {}).get("cost") or 0
            text = out["choices"][0]["message"]["content"] or ""
            m = re.search(r"\{.*\}", text, re.DOTALL)
            return json.loads(m.group(0)) if m else {"raw": text}
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
    return {"error": err}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("out")
    ap.add_argument("--model", default="anthropic/claude-haiku-5.5")
    ap.add_argument("--cap", type=float, default=1.0, help="stop asking past this spend, USD")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seeds", default="17,18")
    ap.add_argument("--pairs-only", action="store_true", help="write pairs.jsonl and scan.json, ask nothing ($0)")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    pairs, scan = [], {"lines": 0, "leaks": 0, "examples": []}
    for seed in a.seeds.split(","):
        logs = {arm: load(os.path.join(a.run, f"s{seed}-{arm}")) for arm in ARMS}
        T, talked = {}, {}
        for arm, ev in logs.items():
            me = next(e["data"]["agent"] for e in ev if e["kind"] == "possess")
            names = {x["id"]: x["name"] for x in ev[0]["data"]["population"]["agents"]}
            by_id = {e["id"]: e for e in ev}
            talked[arm] = {e["data"]["with"] for e in ev if e["kind"] == "said" and e["actor"] == me}
            T[arm] = (ev, me, names, by_id)
        assert T["both"][1] == T["wants"][1], "the body differs between the arms"
        for v in sorted(talked["both"] & talked["wants"]):
            rows = {arm: transcript(T[arm][0], T[arm][1], v, T[arm][2], T[arm][3]) for arm in ARMS}
            for arm in ARMS:
                hit = [x for _, x in rows[arm] if LEAKS.search(x)]
                scan["lines"] += len(rows[arm])
                scan["leaks"] += len(hit)
                scan["examples"] += hit[:2]
                rows[arm] = [(t, x) for t, x in rows[arm] if not LEAKS.search(x)]  # one rule, both arms
            rec = {arm: fmt(rows[arm]) for arm in ARMS}
            pairs.append({"id": f"p{h(f'{seed}:{v}') % 100000:05d}", "seed": int(seed), "villager": v,
                          "name": T["both"][2][v], "both": rec["both"], "wants": rec["wants"]})
    with open(os.path.join(a.out, "pairs.jsonl"), "w") as f:
        f.writelines(json.dumps(p) + "\n" for p in pairs)
    after = sum(len(LEAKS.findall(p[arm])) for p in pairs for arm in ARMS)
    with open(os.path.join(a.out, "scan.json"), "w") as f:
        json.dump({**scan, "examples": scan["examples"][:20], "after_cut": after, "pairs": len(pairs)}, f, indent=1)
    print(json.dumps({"pairs": len(pairs), "lines": scan["lines"], "leaks_cut": scan["leaks"], "after_cut": after}))
    if a.pairs_only:
        return 0
    jobs = [(p, first) for p in pairs for first in ARMS]

    def run(job):
        p, first = job
        second = ARMS[1 - ARMS.index(first)]
        prompt = PROMPT.format(a=p[first], b=p[second])
        if SPENT[0] >= a.cap:
            return p["id"], first, {"error": "cap"}, prompt
        return p["id"], first, ask(a.model, prompt, a.fake), prompt

    with ThreadPoolExecutor(a.workers) as pool:
        got = list(pool.map(run, jobs))
    picks, first_won, longer_won, sided = {}, 0, 0, 0
    by_id = {p["id"]: p for p in pairs}
    with open(os.path.join(a.out, "grades_raw.jsonl"), "w") as f:
        for pid, first, ans, prompt in got:
            f.write(json.dumps({"id": pid, "first": first, "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest()[:16],
                                "answer": ans}) + "\n")
            pick = str(ans.get("pick", "")).strip().upper()
            other = ARMS[1 - ARMS.index(first)]
            side = "missing" if "error" in ans or "pick" not in ans else first if pick == "A" else other if pick == "B" \
                else "tie"
            if side in ARMS:
                sided += 1
                first_won += side == first
                p = by_id[pid]
                longer_won += len(p[side]) > len(p[ARMS[1 - ARMS.index(side)]])
            picks.setdefault(pid, []).append((side, ans.get("why")))
    rows, missing = {}, 0
    for p in pairs:
        s2 = [x for x, _ in picks.get(p["id"], [])]
        missing += len(s2) < 2 or "missing" in s2
        won = s2[0] if len(s2) == 2 and s2[0] == s2[1] and s2[0] in ARMS else "tie"
        rows[p["id"]] = {"seed": p["seed"], "villager": p["name"], "orders": picks.get(p["id"], []), "counts_for": won}
    W = sum(r["counts_for"] == "wants" for r in rows.values())
    B = sum(r["counts_for"] == "both" for r in rows.values())
    T = len(pairs) - W - B
    verdict = ("no verdict: more than 3 pairs missing an answer" if missing > 3 else
               "no verdict: fewer than 15 decided pairs" if W + B < 15 else "pass" if W >= B else "no flip")
    res = {"pairs": len(pairs), "W": W, "B": B, "T": T, "missing": missing, "verdict": verdict,
           "wants_share": round((W + T / 2) / len(pairs), 3) if pairs else None,
           "first_record_win_rate": round(first_won / sided, 3) if sided else None,
           "longer_record_win_rate": round(longer_won / sided, 3) if sided else None, "calls_sided": sided,
           "spent_usd": round(SPENT[0], 4), "model": a.model, "fake": a.fake, "by_pair": rows}
    with open(os.path.join(a.out, "result.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "by_pair"}))


if __name__ == "__main__":
    sys.exit(main())
