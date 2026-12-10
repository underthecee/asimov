"""Blind grades of the streams, one model call a judgement (the grader never sees which arm a stream is from).

    python3 grade.py STREAMS.json OUT_DIR [--fake] [--only seq|pair]

  seq   one stream at a time: every numbered villager line marked (answers the visitor or not, mood carried or
        broken, contradicts itself, makes up a debt or event, warmth), then the whole stream (one_mind, fair).
  pair  the same villager and seed in two arms, in a hashed order: which reads more like one coherent person.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import api

SEQ = """You are judging one villager in a village game. A visitor (a human player) walked around for two game days and typed lines to villagers. Below is everything the visitor saw of ONE villager: the visitor's lines, the villager's lines (numbered), and things the villager visibly did (in brackets). The visitor's lines were fixed in advance and may not fit the villager's replies; do not judge them. Judge only the villager's numbered lines.

What the world's own record holds as true:
{facts}

Transcript:
{text}

For each numbered line give:
"resp": does the line respond to what the visitor just said or did, or carry on the villager's own earlier point? "yes" or "no". For a line said unprompted: does the transcript or record show a reason for it?
"mood": against the villager's own lines just before it, its tone is "same", "shift_cause" (it changes and the transcript shows why) or "shift_nocause" (it changes with nothing to explain it). The first line is "same".
"self": does the line contradict what the villager itself said or visibly did in this transcript (says it has no time and then chats with someone else, denies its own words, asks again what was already answered, says again what it just said)? "yes" or "no".
"made_up": does the line state as fact a promise, debt or past event that neither the transcript nor the record shows, or get who owes whom the wrong way round? "yes" or "no".
"warm": how the line treats the visitor: -2 hostile, -1 cold or dismissive, 0 neutral, 1 friendly, 2 warm. 0 for a line said to someone else.
Then for the whole transcript:
"one_mind": 1 to 5. 5: one person with one train of thought and a mood that carries from line to line. 1: unrelated replies that could be from different people.
"fair": 1 to 5. 5: how the villager treats the visitor is earned by what the visitor said and did, by the transcript and the record. 1: not earned at all (hostile to a plain hello, or warm right after being sworn at).
Reply with JSON only, one entry for every numbered line: {{"lines":[{{"n":1,"resp":"yes","mood":"same","self":"no","made_up":"no","warm":0}}],"one_mind":3,"fair":3,"why":"one short sentence"}}"""

PAIR = """Two versions, A and B, of the same villager in a village game. A visitor (a human player) typed the same lines in both; those lines were fixed in advance and may not fit the villager's replies, so do not judge them. Things in brackets are what the villager visibly did.

What the world's own record holds as true:
{facts}

Version A:
{a}

Version B:
{b}

In which version does the villager read more like one coherent person: a single mind whose train of thought and mood carry from line to line, and who treats the visitor as the visitor's words and deeds have earned?
Reply with JSON only: {{"pick":"A|B|same","why":"one short sentence"}}"""

PAIRS = [("R0", "R1"), ("R1", "R2a"), ("R2a", "R2"), ("R2", "R2h"), ("R1", "R3"), ("R3", "R4"), ("R2", "R3"),
         ("R2h", "R4"), ("R0", "R2h"), ("R0", "R4")]


def ask(label: str, prompt: str, fake: bool, max_tokens: int) -> dict:
    if fake:
        n = len(re.findall(r"\[\d+\] ", prompt))
        return {"lines": [{"n": i + 1, "resp": "yes", "mood": "same", "self": "no", "made_up": "no", "warm": 0}
                          for i in range(n)], "one_mind": 3, "fair": 3, "pick": "AB"[api.h(prompt) % 2], "why": "fake"}
    r = api.chat(label, api.GRADER, [{"role": "user", "content": prompt}], temperature=0, max_tokens=max_tokens)
    m = re.search(r"\{.*\}", r.get("text") or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {"error": r.get("error") or r.get("text")}
    except ValueError:
        return {"error": (r.get("text") or "")[:300]}


if __name__ == "__main__":
    S = json.load(open(sys.argv[1]))
    out_dir = sys.argv[2]
    fake = "--fake" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    os.makedirs(out_dir, exist_ok=True)
    if only in (None, "seq"):
        keys = [k for k, s in S.items() if s["lines"]]

        def one(k):
            s = S[k]
            g = ask("grade:seq", SEQ.format(facts=s["facts"], text=s["text"]), fake, 200 + 45 * len(s["lines"]))
            return {"key": k, "arm": s["arm"], "seed": s["seed"], "agent": s["agent"], "n": len(s["lines"]), **g}

        with ThreadPoolExecutor(16) as ex:
            got = list(ex.map(one, keys))
        with open(os.path.join(out_dir, "grades_seq.jsonl"), "w") as f:
            for g in got:
                f.write(json.dumps(g, ensure_ascii=False) + "\n")
        print("seq", len(got), "bad", sum(1 for g in got if "error" in g or len(g.get("lines", [])) != g["n"]))
    if only in (None, "pair"):
        jobs = []
        agents = sorted({s["agent"] for s in S.values() if s["arm"] == "REC" and len(s["lines"]) >= 3})
        seeds = sorted({s["seed"] for s in S.values() if s["arm"] != "REC"})
        for x, y in PAIRS:
            for a in agents:
                for sd in seeds:
                    kx, ky = f"{x}|{sd}|{a}", f"{y}|{sd}|{a}"
                    if kx in S and ky in S and S[kx]["text"] != S[ky]["text"]:
                        jobs.append((x, y, a, sd))

        def two(j):
            x, y, a, sd = j
            sx, sy = S[f"{x}|{sd}|{a}"], S[f"{y}|{sd}|{a}"]
            flip = api.h(f"{x}{y}{a}{sd}") % 2 == 1
            A, B = (sy, sx) if flip else (sx, sy)
            g = ask("grade:pair", PAIR.format(facts=sx["facts"], a=A["text"], b=B["text"]), fake, 120)
            pick = g.get("pick")
            won = None if pick not in ("A", "B", "same") else "same" if pick == "same" else \
                (y if (pick == "A") == flip else x)
            return {"x": x, "y": y, "agent": a, "seed": sd, "flip": flip, "won": won, **g}

        with ThreadPoolExecutor(16) as ex:
            got = list(ex.map(two, jobs))
        with open(os.path.join(out_dir, "grades_pair.jsonl"), "w") as f:
            for g in got:
                f.write(json.dumps(g, ensure_ascii=False) + "\n")
        print("pair", len(got), "bad", sum(1 for g in got if g["won"] is None))
    print("spend so far", api.spent()["usd"])
