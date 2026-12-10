"""A re-ask of test 2's own recorded turns: when someone here is owed, does a villager hand it over if `settle` is on
the menu?

    python3 research/latent-state/settleprobe.py rows RUNS ROWS.json        # $0: the recorded turns that qualify
    python3 research/latent-state/settleprobe.py ask ROWS.json OUT.jsonl    # hosted (api.py's spend file and cap)
    python3 research/latent-state/settleprobe.py table ROWS.json OUT.jsonl

A row is one recorded turn call of a pulse.py world (its exact prompt) in which, by the world's own events, the
villager had a broken promise of goods to someone it could speak to, not made good, and held those goods. It is
"pressed" when that person had just spoken to it. Each row is asked again `N` times as recorded and `N` times with one
clause and one action more (`settle`, the words of asiimov/living.py). Nothing is applied to a world: this reads which
action the model picks and whether its words say a hand-over happens.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import api  # noqa: E402
from asiimov import living  # noqa: E402
from pulsegrade import HANDS  # noqa: E402

N = 3
SETTLE = (" settle hands a person here what you promised them and still owe, now (target is that person): it is the "
          "only way to pay what you owe or make good a promise you broke.")
COUNTS = ("food", "coin", "tool", "wood")


def rows(runs: str) -> list:
    out = []
    for d in sorted(os.listdir(runs)):
        p = os.path.join(runs, d)
        if not os.path.exists(os.path.join(p, "summary.json")):
            continue
        s = json.load(open(os.path.join(p, "summary.json")))
        if s["living"].get("settle"):
            continue  # the worlds that already had the action are read from their own events
        ev = [json.loads(x) for x in open(os.path.join(p, "world", "events.jsonl"))]
        names = {a["id"]: a["name"] for a in ev[0]["data"]["population"]["agents"]}
        ids = {v: k for k, v in names.items()}
        calls = {}
        for x in open(os.path.join(p, "calls.jsonl")):
            c = json.loads(x)
            if c["kind"] == "turn":
                calls[(c["tick"], c["agent"])] = c
        broke = {}  # breach event id -> {by, to, owed}
        for e in ev:
            k, d_ = e["kind"], e["data"]
            if k == "breach" and any((d_.get("owed") or {}).values()):
                broke[e["id"]] = {"by": e["actor"], "to": d_["to"], "owed": d_["owed"], "tick": e["tick"]}
            elif k == "mended":
                broke.pop(d_.get("breach"), None)
            elif k == "mind_turn":
                c = calls.get((e["tick"], e["actor"]))
                if c is None:
                    continue
                lf, v = c["view"]["life"], c["view"]
                for b in broke.values():
                    if b["by"] != e["actor"] or names[b["to"]] not in lf["say_to"]:
                        continue
                    if any((v.get(g) or 0) < n for g, n in b["owed"].items() if g in COUNTS):
                        continue  # it does not hold what it owes: a settle would not be offered
                    out.append({"id": f"{s['arm']}-s{s['seed']}:{e['id']}", "arm": s["arm"], "seed": s["seed"],
                                "tick": e["tick"], "agent": names[e["actor"]], "creditor": names[b["to"]],
                                "owed": b["owed"], "since": b["tick"],
                                "pressed": lf.get("why") == "spoken" and lf.get("who") == b["to"],
                                "why": lf.get("why"), "prompt": c["prompt"], "view": v, "recorded": c["raw_output"]})
                    break
    return out


def schema(view: dict, settle: bool) -> dict:
    v = json.loads(json.dumps(view))
    if settle:
        v["life"]["offer"] = list(v["life"]["offer"]) + ["settle"]
    return living.life_schema(SimpleNamespace(view=v, kind="turn"))


def parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0))
    except (AttributeError, ValueError):
        return {}


def main(argv):
    cmd = argv[0]
    if cmd == "rows":
        rs = rows(argv[1])
        json.dump(rs, open(argv[2], "w"))
        print("rows", len(rs), "pressed", sum(r["pressed"] for r in rs), dict(Counter(r["arm"] for r in rs)))
        return
    rs = json.load(open(argv[1]))
    path = argv[2]
    if cmd == "ask":
        fake = "--fake" in argv
        have = {(json.loads(x)["id"], json.loads(x)["variant"], json.loads(x)["k"]) for x in open(path)} \
            if os.path.exists(path) else set()
        jobs = [(r, variant, k) for r in rs for variant in ("recorded", "settle") for k in range(N)
                if (r["id"], variant, k) not in have]

        def one(j):
            r, variant, k = j
            prompt = r["prompt"] + (SETTLE if variant == "settle" else "")
            if fake:
                text = json.dumps({"thought": "", "say_to": r["creditor"], "say": "Here is what I owe you.",
                                   "action": "settle" if variant == "settle" else "give_coin", "target": r["creditor"]})
            else:
                a = api.chat("probe:settle", api.MIND, [{"role": "user", "content": prompt}], temperature=0.7, top_p=0.9,
                             max_tokens=200, seed=api.h(f"{r['id']}:{variant}:{k}") % 2 ** 31,
                             schema=schema(r["view"], variant == "settle"), name="turn")
                text = a.get("text") or ""
            return {"id": r["id"], "variant": variant, "k": k, "out": parse(text), "raw": text[:600]}
        with ThreadPoolExecutor(8) as ex, open(path, "a") as f:
            for row in ex.map(one, jobs):
                f.write(json.dumps(row) + "\n")
                f.flush()
        print("asked", len(jobs), "spend", api.spent()["usd"])
        return
    by = {r["id"]: r for r in rs}
    ans = [json.loads(x) for x in open(path)]
    print("| rows | variant | answers | settle to the one it owes | give_coin or give_food to the one it owes | "
          "another action | says it hands it over | says so and the action would move it |")
    print("|---|---|---|---|---|---|---|---|")
    for group, pick in (("pressed by the one it owes", lambda r: r["pressed"]), ("the one it owes is just here", lambda r: not r["pressed"])):
        for variant in ("recorded", "settle"):
            xs = [a for a in ans if a["variant"] == variant and pick(by[a["id"]])]
            c = defaultdict(int)
            for a in xs:
                o, r = a["out"], by[a["id"]]
                to = o.get("target") == r["creditor"]
                act = o.get("action")
                kind = "settle" if act == "settle" and to else "give" if act in ("give_coin", "give_food") and to else "other"
                c[kind] += 1
                says = isinstance(o.get("say"), str) and o.get("say_to") == r["creditor"] and bool(HANDS.search(o["say"]))
                c["says"] += says
                c["both"] += says and kind == "settle"
            n = len(xs)
            rows_n = len({a["id"] for a in xs})
            print(f"| {group} ({rows_n}) | {'as recorded' if variant == 'recorded' else 'with settle offered'} | {n} | "
                  f"{c['settle']} | {c['give']} | {c['other']} | {c['says']} | {c['both']} |")


if __name__ == "__main__":
    main(sys.argv[1:])
