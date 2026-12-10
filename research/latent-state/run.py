"""Replay each villager's spoken calls of the session in order, once per arm and seed, on the villager model.

    python3 run.py MOMENTS.json STATE.json ACTS.json OUT.jsonl [--seeds 3] [--arms R0,R1,...] [--fake] [--estimate]

A chain is one villager in one arm and seed: its steps are asked in the order they happened, and each later prompt
quotes the lines this chain's villager said (arms.sub_own). The player's lines and everything else of the world stay
as recorded. --estimate prints the tokens the run would send and asks nothing. --fake asks nothing and writes made-up
lines, to test the path.
"""
import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import api
import arms
import state

ap = argparse.ArgumentParser()
ap.add_argument("moments")
ap.add_argument("state")
ap.add_argument("acts")
ap.add_argument("out")
ap.add_argument("--seeds", type=int, default=3)
ap.add_argument("--arms", default=",".join(arms.ARMS))
ap.add_argument("--fake", action="store_true")
ap.add_argument("--estimate", action="store_true")
ap.add_argument("--workers", type=int, default=24)
ap.add_argument("--agents", default="")
a = ap.parse_args()

M = json.load(open(a.moments))
S = json.load(open(a.state))
ACTS = json.load(open(a.acts))
P = M["player_name"]
by_agent = {}
for s in M["steps"]:
    by_agent.setdefault(s["agent"], []).append(s)
lock = threading.Lock()
out_f = None if a.estimate else open(a.out, "a")
sent = {"chars": 0, "calls": 0}


def feel_for(agent: int, tick: int) -> str | None:
    st = S["state"].get(str(agent))
    if st is None or str(tick) not in st:
        return None
    return state.block(st[str(tick)], P, tick, S["wake"][str(agent)][str(tick)])


def fake(step: dict, arm: str, seed: int) -> str:
    if step["kind"] == "answer":
        return json.dumps({"says": f"({arm} s{seed} t{step['tick']}) a made-up line", "tell": "nobody", "next": "carry_on"})
    speak = api.h(f"{arm}{seed}{step['tick']}") % 2 == 0
    here = [x for x in step["schema"]["properties"]["say_to"]["enum"] if x != "nobody"]
    return json.dumps({"thought": "made up", "say_to": here[0] if speak and here else "nobody",
                       "say": f"({arm} s{seed} t{step['tick']}) a made-up own line" if speak and here else "",
                       "action": "wait", "target": "nobody", "wait_for": "nothing", "wait_who": "nobody", "wait_do": ""})


def chain(job: tuple) -> int:
    arm, seed, agent = job
    said, thread, last = {}, {}, {}
    n = 0
    for step in by_agent[agent]:
        now, kind = step["tick"], step["kind"]
        p = arms.sub_own(step["prompt"], now, said)
        act = ACTS.get(str(step["recorded"].get("line_tick")), {}).get("act") if kind == "answer" else None
        feel = feel_for(agent, now) if arm in ("R2a", "R2", "R2h", "R4", "R2g") else None
        p = arms.build(arm, step, p, feel, P, act)
        if arm in arms.CONTEXT:
            msgs = thread.setdefault(step["day"], [])
            user = p if not msgs else arms.delta(last[step["day"]], p)
            last[step["day"]] = p
            messages = msgs + [{"role": "user", "content": user}]
        else:
            messages = [{"role": "user", "content": p}]
        row = {"arm": arm, "seed": seed, "agent": agent, "tick": now, "kind": kind, "variant": step["variant"],
               "chars": sum(len(m["content"]) for m in messages), "user": messages[-1]["content"]}
        if step["variant"] == "engine":  # the engine's own fixed line: no model writes it in any arm
            text = step["raw"]
            row["engine"] = True
        elif a.estimate:
            text = step["raw"]
            with lock:
                sent["chars"] += row["chars"]
                sent["calls"] += 1
        elif a.fake:
            text = fake(step, arm, seed)
        else:
            r = api.chat("reask:" + arm, api.MIND, messages, temperature=0.7, top_p=0.9, max_tokens=step["max_tokens"],
                         seed=api.h(f"{agent}:{now}:{kind}:{seed}"), schema=step["schema"], name=kind)
            row.update({k: r.get(k) for k in ("pt", "ct", "cost", "s", "finish", "provider", "error")})
            text = r.get("text") or ""
        try:
            got = json.loads(text)
            got = got if isinstance(got, dict) else {}
        except ValueError:
            got = {}
        if kind == "answer":
            to, line, verb = P, got.get("says") or "", "told"
            was_to, was = P, step["recorded"].get("says") or ""
        else:
            to = got.get("say_to") or "nobody"
            line = (got.get("say") or "") if to != "nobody" else ""
            verb, was_to, was = "said to", step["recorded"].get("to_name") or "nobody", step["recorded"].get("says") or ""
        if not got:  # a failed or unparsed call: the record's line stands in what later prompts quote
            to, line = was_to, was
            row["bad"] = True
        said[(now, verb)] = {"to": to, "text": line, "was_to": was_to, "was": was}
        row.update({"text": text, "to": to, "line": line, "next": got.get("next"), "action": got.get("action"),
                    "target": got.get("target")})
        if arm in arms.CONTEXT:
            thread[step["day"]] = messages + [{"role": "assistant", "content": text}]
        if out_f is not None:
            with lock:
                out_f.write(json.dumps(row, ensure_ascii=False) + "\n")
                out_f.flush()
        n += 1
    return n


jobs = []
for arm in a.arms.split(","):
    for agent in by_agent:
        if a.agents and str(agent) not in a.agents.split(","):
            continue
        if arm == "R0" and agent not in M["living"]:
            continue  # no layer on this villager: its R0 is R1
        for seed in range(a.seeds):
            jobs.append((arm, seed, agent))
try:
    with ThreadPoolExecutor(a.workers) as ex:
        done = sum(ex.map(chain, jobs))
except api.OverCap as e:
    print("STOPPED:", e)
    sys.exit(2)
print("chains", len(jobs), "steps", done)
if a.estimate:
    tok = sent["chars"] / 3.5
    print(f"calls {sent['calls']}, about {tok / 1e6:.2f}M prompt tokens, about ${tok * 0.08e-6 + sent['calls'] * 90 * 0.28e-6:.3f}")
else:
    print("spend so far", api.spent())
