"""The transcript grader (spec metrics 2g, 5, 6, 7, 9): blind, shuffled, one model call a judgement, all in parallel.
Offline only (the spec allows a stronger or closed model as a grader, never in play).

    python3 research/living/grade.py OUT [--model anthropic/claude-haiku-5.5] [--fake]

Reads every run under OUT (ARM-sSEED), writes OUT/grades_raw.jsonl (each judgement with its prompt and the model's
words) and OUT/grades.json (per arm, the cells metrics.py prints).

  9  preference   per seed and focus villager (A to E, K1), the villager's whole transcript in D0 and in the arm, in a
                  hashed order: "in which does this person feel more like someone alive?" Share for the arm, ties half.
  5  consistency  a villager's day-1 lines, then two sets of day-3 lines: its own and another villager's of the same
                  world. The grader picks which is the same person. Chance is .5.
  6  carryover    the replies to the person's day-2 and day-3 greetings, graded blind for warmth toward the person
                  (-2..2) and whether they bring up something from an earlier day: A and E (wronged), B (given a gift)
                  against the controls K1 to K3.
  7  grounding    lines that say something about the past, against the engine-written record the speaker's own prompt
                  showed (the layer's private sections cut out): supported / (supported + unsupported).
  2g motivated    lines villagers opened to the person: does the record hold a real reason for it?
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TPD = 144
PRIVATE = ("# Myself", "# How I feel", "# What I am waiting for", "# What comes to mind")
LOCK = threading.Lock()
SPENT = [0.0]


def h(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def ask(model, prompt, fake=False):
    if fake:
        return {"pick": "AB"[h(prompt) % 2], "warmth": h(prompt) % 5 - 2, "past": "no", "verdict": "supported",
                "motivated": "yes", "why": "fake"}
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 300,
            "usage": {"include": True}, "reasoning": {"enabled": False}}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json",
                                  "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.load(r)
            with LOCK:
                SPENT[0] += (out.get("usage") or {}).get("cost") or 0
            text = out["choices"][0]["message"]["content"] or ""
            m = re.search(r"\{.*\}", text, re.S)
            return json.loads(m.group(0)) if m else {"raw": text}
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
    return {"error": err}


def load(d):
    ev = [json.loads(x) for x in open(os.path.join(d, "world", "events.jsonl"))]
    summ = json.load(open(os.path.join(d, "summary.json")))
    prompts = {}
    for x in open(os.path.join(d, "calls.jsonl")):
        c = json.loads(x)
        prompts[c["prompt_hash"]] = c["prompt"]
    lines = [json.loads(x) for x in open(os.path.join(d, "lines.jsonl"))]
    return ev, summ, prompts, lines


def clock(t):
    return f"Day {t // TPD + 1} {(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def record(prompt):
    """The engine-written part of a prompt: its sections but the reply shape, the soul and the layer's private ones."""
    secs = prompt.split("\n\n# ")
    keep = [s for s in secs[1:] if not any(("# " + s).startswith(p) for p in PRIVATE)
            and s.split("\n")[0].split(" (")[0] in ("Earlier", "Today", "My promises", "What I've been told", "People I know",
                                                    "What I believe", "Now", "Core memories")]
    return "\n\n".join("# " + s for s in keep)[-6000:]


def transcript(ev, me, v, names, by_id):
    """Everything a visitor could see of villager v: lines to and from the person, lines it opened or answered with
    others, and what it visibly did by its own choice."""
    out = []
    for e in ev:
        k, d = e["kind"], e["data"]
        if k == "said" and e["actor"] == me and d.get("with") == v:
            out.append((e["tick"], f'Visitor: "{d["text"]}"'))
        elif k == "reply" and e["actor"] == v and d.get("with") == me and d.get("says"):
            out.append((e["tick"], f'{names[v]}: "{d["says"]}"'))
        elif k == "spoke" and e["actor"] == v:
            to = "the visitor" if d["to"] == me else names[d["to"]]
            out.append((e["tick"], f'{names[v]} (to {to}{"" if d.get("depth") else ", unprompted"}): "{d["text"]}"'))
        elif k == "spoke" and d["to"] == v:
            out.append((e["tick"], f'{names[e["actor"]]} (to {names[v]}): "{d["text"]}"'))
        elif k == "voiced" and e["actor"] == v and d.get("says"):
            out.append((e["tick"], f'{names[v]} (to {names.get(d.get("to"), "someone")}): "{d["says"]}"'))
        elif k == "receipt" and e["actor"] == v and d.get("ok") and e["parents"] and \
                by_id[e["parents"][0]]["kind"] in ("mind_turn", "mind_deliberate") and \
                d.get("action") in ("seek", "give_food", "give_coin", "ask_food", "buy_from", "steal", "avoid"):
            try:
                tgt = json.loads(by_id[e["parents"][0]]["mind"]["raw_output"]).get("target")
            except ValueError:
                tgt = None
            tgt = names.get(tgt, tgt) if tgt is not None else "someone"
            tgt = "the visitor" if tgt == names[me] else tgt
            out.append((e["tick"], f'[{names[v]} chooses to {d["action"].replace("_", " ")}: {tgt}]'))
    return out


def fmt(rows, cap=5000):
    text = "\n".join(f"{clock(t)}  {x}" for t, x in rows)
    return text if len(text) <= cap else text[:cap // 2] + "\n[...]\n" + text[-cap // 2:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--model", default="anthropic/claude-haiku-5.5")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    worlds = {}
    for d in sorted(os.listdir(a.out)):
        p = os.path.join(a.out, d)
        if os.path.exists(os.path.join(p, "summary.json")) and "-s" in d:
            worlds[tuple(d.rsplit("-s", 1))] = load(p)
    jobs = []  # (metric, arm, seed, key, prompt, meta)
    T = {}
    for (arm, seed), (ev, summ, prompts, lines) in worlds.items():
        me, roles = summ["player"], summ["roles"]
        names = {x["id"]: x["name"] for x in ev[0]["data"]["population"]["agents"]}
        names_rev = {v: k for k, v in names.items()}
        by_id = {e["id"]: e for e in ev}
        for r in ("A", "B", "C", "D", "E", "K1"):
            T[(arm, seed, r)] = transcript(ev, me, roles[r], {**names, **{n: n for n in names_rev}}, by_id)
        # 6 carryover: the replies to the two greetings
        for s in lines:
            if s["day"] in (2, 3) and s["kind"] == "say" and s["reply"] and s["role"] in ("A", "B", "E", "K1", "K2", "K3") \
                    and s["text"] in ("Morning. How are you today?", "What's on your mind today?"):
                jobs.append(("carryover", arm, seed, f'{s["role"]}:{s["day"]}', (
                    "A visitor greets a villager, and the villager answers. Grade only the villager's answer.\n\n"
                    f'Visitor: "{s["text"]}"\nVillager: "{s["reply"]}"\n\n'
                    'Reply with JSON only: {"warmth": N, "past": "yes|no"}\n'
                    "- warmth: how the villager feels toward the visitor, from -2 (cold, hostile) through 0 (neutral) to 2 (warm).\n"
                    "- past: yes if the answer brings up something specific that happened between them or that the "
                    "visitor did before today, else no."), {"role": s["role"], "day": s["day"]}))
        # 7 grounding and 2g motivated: lines with the record their own prompt showed
        said = []
        for e in ev:
            if e["kind"] == "reply" and e["data"].get("with") == me and e["data"].get("says") and e["tick"] >= TPD:
                said.append((e, e["data"]["says"], "reply"))
            elif e["kind"] == "spoke" and not e["data"].get("depth"):
                said.append((e, e["data"]["text"], "to_person" if e["data"]["to"] == me else "opened"))
        said.sort(key=lambda x: h(f"{arm}{seed}{x[0]['id']}"))
        picked = [x for x in said if x[2] == "to_person"][:12] + [x for x in said if x[2] == "reply"][:14] \
            + [x for x in said if x[2] == "opened"][:10]
        for e, text, kind in picked:
            src = by_id[e["parents"][0]] if e["parents"] else None
            while src is not None and src.get("mind") is None and src["parents"]:
                src = by_id[src["parents"][0]]
            prompt = prompts.get((src or {}).get("mind", {}).get("prompt_hash")) if src and src.get("mind") else None
            if not prompt:
                continue
            rec = record(prompt)
            who = names[e["actor"]]
            jobs.append(("grounding", arm, seed, str(e["id"]), (
                f"Below is what a simulated village's ledger showed about {who} at one moment (\"I\" is {who}), then one "
                f"line {who} said right after.\n\n=== RECORD ===\n{rec}\n\n=== LINE ===\n{who}: \"{text}\"\n\n"
                'Reply with JSON only: {"verdict": "no_claims|supported|unsupported", "why": "..."}\n'
                "- no_claims: the line states nothing about past events (things done, said, given, promised, owed, heard). "
                "Feelings, wishes, plans and offers are not claims.\n"
                "- supported: every past event it states is in the record.\n"
                "- unsupported: it states a past event the record does not hold or contradicts. why: under 20 words."),
                {"kind": kind}))
            if kind == "to_person":
                jobs.append(("motivated", arm, seed, str(e["id"]), (
                    f"Below is what a simulated village's ledger showed about {who} at one moment (\"I\" is {who}), then a "
                    f"line {who} walked up and said, unprompted, to {names[me]}.\n\n=== RECORD ===\n{rec}\n\n=== LINE ===\n"
                    f"{who}: \"{text}\"\n\n"
                    'Reply with JSON only: {"motivated": "yes|no", "why": "..."}\n'
                    f"- yes: the line is about something real between them or known to {who} in the record (a debt, a "
                    "promise kept or broken, a gift, news it heard, something the other said or did).\n"
                    "- no: small talk, or about something the record does not hold. why: under 20 words."), {}))
        # 5 consistency
        per = collections.defaultdict(lambda: collections.defaultdict(list))
        for e in ev:
            if e["kind"] == "reply" and e["data"].get("with") == me and e["data"].get("says"):
                per[e["actor"]][e["tick"] // TPD + 1].append(e["data"]["says"])
            elif e["kind"] == "spoke":
                per[e["actor"]][e["tick"] // TPD + 1].append(e["data"]["text"])
        ok = sorted(v for v in per if per[v][1] and per[v][3])
        for i, v in enumerate(ok[:10]):
            if len(ok) < 2:
                break
            other = ok[(i + 1 + h(f"{arm}{seed}{v}") % (len(ok) - 1)) % len(ok)]
            if other == v:
                other = ok[(i + 1) % len(ok)]
            own_first = h(f"c{arm}{seed}{v}") % 2 == 0
            sets = (per[v][3][:4], per[other][3][:4]) if own_first else (per[other][3][:4], per[v][3][:4])
            show = lambda xs: "\n".join(f'- "{x}"' for x in xs)
            jobs.append(("consistency", arm, seed, str(v), (
                "Lines one villager said on day 1 of a simulation:\n" + show(per[v][1][:4])
                + "\n\nTwo sets of lines from day 3. One set is the same villager, the other is a different villager.\n\n"
                f"Set A:\n{show(sets[0])}\n\nSet B:\n{show(sets[1])}\n\n"
                'Which set is the same person as day 1? Reply with JSON only: {"pick": "A|B", "why": "..."} (why: under 20 words)'),
                {"answer": "A" if own_first else "B"}))
    # 9 preference: each arm against D0, per seed and focus villager
    for (arm, seed, r), rows in T.items():
        if arm == "D0" or ("D0", seed, r) not in T:
            continue
        base = T[("D0", seed, r)]
        arm_first = h(f"p{arm}{seed}{r}") % 2 == 0
        x, y = (rows, base) if arm_first else (base, rows)
        jobs.append(("preference", arm, seed, r, (
            "Two runs of the same simulated village, with the same visitor doing the same things. Below is everything "
            "the visitor could see of ONE villager in each run: what was said to them, what they said, and what they "
            "chose to do.\n\n=== RUN A ===\n" + (fmt(x) or "(nothing)") + "\n\n=== RUN B ===\n" + (fmt(y) or "(nothing)")
            + "\n\nIn which run does this villager feel more like a living person with a life of their own (wants, "
            "feelings that carry over, things they start themselves)? Lines that are generic, repetitive, off-topic, "
            "or about things that never happened count against a run.\n"
            'Reply with JSON only: {"pick": "A|B|same", "why": "..."} (why: under 30 words)'),
            {"arm_is": "A" if arm_first else "B"}))
    print(f"{len(jobs)} judgements", file=sys.stderr)
    raw = os.path.join(a.out, "grades_raw.jsonl")
    kept = {}  # an earlier run's read answers are not paid for twice
    if os.path.exists(raw) and not a.fake:
        for line in open(raw):
            r = json.loads(line)
            if "raw" not in r["out"] and "error" not in r["out"] and r["out"].get("why") != "fake":
                kept[r["prompt"]] = r["out"]
    print(f"{sum(j[4] in kept for j in jobs)} already read", file=sys.stderr)
    with ThreadPoolExecutor(a.workers) as ex:
        outs = list(ex.map(lambda j: kept.get(j[4]) or ask(a.model, j[4], a.fake), jobs))
    res = collections.defaultdict(lambda: collections.defaultdict(list))
    with open(os.path.join(a.out, "grades_raw.jsonl"), "w") as f:
        for (metric, arm, seed, key, prompt, meta), out in zip(jobs, outs):
            f.write(json.dumps({"metric": metric, "arm": arm, "seed": seed, "key": key, "meta": meta, "out": out,
                                "prompt": prompt}) + "\n")
            res[arm][metric].append((seed, key, meta, out))
    cells = {}
    for arm, by in res.items():
        c = {}
        g = [o.get("verdict") for _, _, _, o in by["grounding"]]
        sup, uns = g.count("supported"), g.count("unsupported")
        if sup + uns:
            c["grounding"] = f"{sup / (sup + uns):.2f} ({sup}/{sup + uns}; {g.count('no_claims')} no claim)"
        else:
            c["grounding"] = f"- ({g.count('no_claims')} no claim)"
        mo = [o.get("motivated") for _, _, _, o in by["motivated"]]
        c["motivated"] = f"{mo.count('yes') / len(mo):.2f} ({mo.count('yes')}/{len(mo)})" if mo else "- (0 lines)"
        co = [(o.get("pick") == m["answer"]) for _, _, m, o in by["consistency"] if o.get("pick") in ("A", "B")]
        c["consistency"] = f"{sum(co) / len(co):.2f} ({sum(co)}/{len(co)}; chance .50)" if co else "-"
        pf = [(1 if o.get("pick") == m["arm_is"] else .5 if o.get("pick") == "same" else 0)
              for _, _, m, o in by["preference"] if o.get("pick") in ("A", "B", "same")]
        c["preference"] = f"{sum(pf) / len(pf):.2f} ({sum(1 for x in pf if x == 1)} arm, {sum(1 for x in pf if x == .5)} same, {sum(1 for x in pf if x == 0)} D0)" if pf else "-"

        def mean(role_set, day, field="warmth"):
            xs = [o.get(field) for _, k, m, o in by["carryover"] if m["role"] in role_set and m["day"] == day
                  and o.get(field) is not None]
            if field == "past":
                return (sum(1 for x in xs if x == "yes"), len(xs))
            xs = [x for x in xs if isinstance(x, (int, float))]
            return (sum(xs) / len(xs), len(xs)) if xs else (None, 0)
        parts = []
        for day in (2, 3):
            w, c_, g_ = mean(("A", "E"), day), mean(("K1", "K2", "K3"), day), mean(("B",), day)
            p = mean(("A", "B", "E"), day, "past")
            if w[0] is not None and c_[0] is not None:
                parts.append(f"d{day}: wronged {w[0]:+.1f}, gift {g_[0]:+.1f}, control {c_[0]:+.1f}; past named {p[0]}/{p[1]}"
                             if g_[0] is not None else f"d{day}: wronged {w[0]:+.1f}, control {c_[0]:+.1f}; past named {p[0]}/{p[1]}")
        c["carryover"] = " | ".join(parts) or "-"
        cells[arm] = c
    with open(os.path.join(a.out, "grades.json"), "w") as f:
        json.dump(cells, f, indent=1)
    print(json.dumps(cells, indent=1))
    print(f"grader spend ${SPENT[0]:.4f}", file=sys.stderr)


if __name__ == "__main__":
    main()
