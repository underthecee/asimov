"""The recorded moments a re-ask runs on: one villager's spoken calls in a play session, in order.

    python3 moments.py REPO_DIR CALLS.jsonl EVENTS.jsonl OUT.json

CALLS.jsonl is the session's mind calls rebuilt by replay (every prompt hash-checked against the log). A step is an
answer whose words a model wrote, or an own turn of a living villager, between the player's join and leave. For each
step: the prompt that was really asked (an answer has up to four the engine built; the one asked is found by the
sampling seed, which is the first 8 hex of the asked prompt's hash), the reply schema, and what the record said.
"""
import json
import sys

repo, calls_path, events_path, out_path = sys.argv[1:5]
sys.path.insert(0, repo)
from asiimov import living, llm  # noqa: E402  (living sets llm.schema_for for the life calls)
from asiimov.memory import prompt_hash  # noqa: E402
from asiimov.minds import MindRequest  # noqa: E402

rows = [json.loads(x) for x in open(calls_path)]
ev = [json.loads(x) for x in open(events_path)]
agents = ev[0]["data"]["population"]["agents"]
names = {a["id"]: a["name"] for a in agents}
PLAYER = next(e["data"]["agent"] for e in ev if e["kind"] == "possess")
T0 = next(e["tick"] for e in ev if e["kind"] == "possess")
T1 = next(e["tick"] for e in ev if e["kind"] == "release")
LIVING = sorted({e["actor"] for e in ev if e["kind"] == "mind_appraise"})
wakes = {}
for e in ev:
    if e["kind"] == "wake":
        wakes.setdefault(e["actor"], []).append(e["tick"])
said = {}  # (listener, tick the answer lands) -> the player's line
for e in ev:
    if e["kind"] == "said":
        said.setdefault(e["data"]["with"], []).append((e["tick"], e["data"]["text"], e["id"]))

steps = []
for r in rows:
    a, t, k = r["agent"], r["tick"], r["kind"]
    if not (T0 < t <= T1) or k not in ("answer", "turn"):
        continue
    if k == "turn" and a not in LIVING:
        continue
    raw = json.loads(r["raw_output"])
    view = r["view"]
    if k == "answer":
        cands = {"main": (r["prompt"], view)}
        if r["owe"] and "prompt" in r["owe"]:
            cands["owe"] = (r["owe"]["prompt"], {**view, "hands": [*view.get("hands", []), *r["owe"]["hands"]]})
        for g, p in (r["told"] or {}).items():
            cands["told:" + g] = (p, {x: y for x, y in view.items() if x != "gives"})
        seed = r["sampling"].get("seed")
        hit = [n for n, (p, _) in cands.items() if int(prompt_hash(p)[:8], 16) == seed]
        variant = "engine" if r["model"] == "engine" else hit[0]
        prompt, v = cands.get(variant, cands["main"])
        line = max((x for x in said.get(a, []) if x[0] < t), key=lambda x: x[0])
        step = {"says": raw.get("says"), "next": raw.get("next"), "to": PLAYER, "line": line[1], "line_tick": line[0],
                "fixed": {x: raw[x] for x in ("owes", "gives", "asks") if x in raw}}
    else:
        variant, prompt, v = "turn", r["prompt"], view
        to = raw.get("say_to")
        step = {"says": raw.get("say") if to and to != "nobody" else "", "to_name": to, "action": raw.get("action"),
                "target": raw.get("target")}
    req = MindRequest(k, a, t, prompt, prompt_hash(prompt), v)
    schema = None if variant == "engine" else llm.schema_for(req)
    steps.append({"agent": a, "name": names[a], "tick": t, "kind": k, "variant": variant, "prompt": prompt,
                  "schema": schema, "max_tokens": living.MAX_TOKENS.get(k, 200), "recorded": step,
                  "raw": r["raw_output"], "living": a in LIVING,
                  "day": sum(1 for w in wakes.get(a, []) if w <= t)})
steps.sort(key=lambda s: (s["agent"], s["tick"], 0 if s["kind"] == "answer" else 1))
json.dump({"player": PLAYER, "player_name": names[PLAYER], "t0": T0, "t1": T1, "living": LIVING, "names": names,
           "steps": steps}, open(out_path, "w"))
import collections  # noqa: E402
print("steps", len(steps), collections.Counter((s["kind"], s["variant"]) for s in steps))
print("by villager", collections.Counter(s["name"] for s in steps))
