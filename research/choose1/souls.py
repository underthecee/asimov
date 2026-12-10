"""choose-1 soul probe: same felt state, different souls -> different economic acts?

Runs a stub world with --goods --goods-stall --goods-purse --goods-choose, captures the first choose prompts
(one per villager, spread over needs), then re-asks each with the villager's own soul and with donors' souls
(traits + values swapped in, name/role/memory kept), several samples each, on a real model.

python research/choose1/souls.py --repo ~/asimov --out results/raw/choose1/souls  [--stub]  (stub: no model, $0)
"""
import argparse, copy, json, os, sys, collections

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--situations", type=int, default=8)
ap.add_argument("--souls", type=int, default=6)
ap.add_argument("--samples", type=int, default=3)
ap.add_argument("--stub", action="store_true")
ap.add_argument("--tension", action="store_true", help="edit each moment: 2 coin, price 3, first maker liked, second broke their word")
args = ap.parse_args()
sys.path.insert(0, args.repo)
from asiimov import persist, sim_choose
from asiimov.goods import stake
from asiimov.minds import StubMind, MindRequest
from asiimov.memory import prompt_hash, render_soul
from asiimov.llm import LLMMind
from asiimov.sim import TICKS_PER_DAY

caught = []
_dec = StubMind.decide
def dec(self, req):
    if req.kind == "choose" and req.tick >= TICKS_PER_DAY:
        a = dec.sim.state["agents"][req.agent_id]
        caught.append({"agent": copy.deepcopy(a), "need": req.view["choose"]["need"], "req": req})
    return _dec(self, req)
StubMind.decide = dec

import tempfile
d = tempfile.mkdtemp()
run = persist.start(d, 1, 30, StubMind(), days=4, mind_kind="stub", goods=stake(True, True, True))
dec.sim = run.sim
run.advance(4 * TICKS_PER_DAY)
agents = run.sim.state["agents"]

def texture(c):
    p = c["req"].prompt.split("# Now (choose)")[1]
    return (p.count("you like") + p.count("you are close") + p.count("dislike") + p.count("wary") + 3 * p.count("broke their word")
            + 2 * p.count("had none") + 2 * p.count("has none now") + p.count("sick") + 2 * ("In your family" in p))
seen, sits = set(), []
for c in sorted(caught, key=lambda c: (-texture(c), c["req"].tick, c["agent"]["id"])):
    key = (c["agent"]["id"])
    if key in seen:
        continue
    seen.add(key)
    sits.append(c)
    if len(sits) >= args.situations:
        break
print("captured", len(caught), "textures", [texture(c) for c in sits], flush=True)

TRAITS = ("honesty", "emotionality", "extraversion", "agreeableness", "conscientiousness", "openness")
def donors(a):
    # the souls farthest apart: own, then greedily the agent maximizing min L1 distance to the chosen set
    adults = [o for o in agents if o["role"] not in ("child",)]
    chosen = [a]
    while len(chosen) < args.souls:
        best = max((o for o in adults if all(o["id"] != c["id"] for c in chosen)),
                   key=lambda o: (min(sum(abs(o["traits"][k] - c["traits"][k]) for k in TRAITS) for c in chosen), -o["id"]))
        chosen.append(best)
    return chosen

if args.stub:
    mind = StubMind()
else:
    mind = LLMMind("https://openrouter.ai/api", "qwen/qwen3-32b", api_key=os.environ["OPENROUTER_API_KEY"],
                   temperature=0.7, max_tokens=400)
    mind.server = {"reasoning": {"enabled": False}, "provider": {"only": ["deepinfra"], "allow_fallbacks": False}}

os.makedirs(args.out, exist_ok=True)
rows = []
for si, c in enumerate(sits):
    a, req = c["agent"], c["req"]
    own = render_soul(a)
    assert own in req.prompt
    for d_ in donors(a):
        soul = render_soul({**a, "traits": d_["traits"], "values": d_["values"]})
        prompt = req.prompt.replace(own, soul, 1)
        if args.tension:
            import re
            head, now = prompt.split("# Now (choose)")
            now = re.sub(r"You hold \d+ coin", "You hold 2 coin", now)
            now = re.sub(r"costs \d+ coin", "costs 3 coin", now)
            now = re.sub(r"at \d+ coin a unit", "at 3 coin a unit", now)
            ms = [l for l in now.split("\n") if l.startswith("- ")]
            if len(ms) >= 2:
                now = now.replace(ms[0], ms[0].split(",")[0] + ", you like them, they helped you last winter", 1)
                now = now.replace(ms[1], ms[1].split(",")[0] + ", they broke their word to you and have not made good", 1)
            prompt = head + "# Now (choose)" + now
        view = {**req.view, "traits": d_["traits"]}
        for s in range(args.samples):
            r = MindRequest("choose", a["id"], req.tick, prompt, prompt_hash(prompt), view, seed=1000 * si + 10 * d_["id"] + s,
                            attempt=9)
            rep = mind.decide(r)
            try:
                out = json.loads(rep.raw_output)
            except Exception:
                out = {"raw": rep.raw_output}
            rows.append({"situation": si, "agent": a["name"], "role": a["role"], "need": c["need"],
                         "soul_of": d_["name"], "own": d_["id"] == a["id"],
                         "traits": d_["traits"], "sample": s, "out": out, "finish": rep.finish_reason})
            print(si, a["name"], c["need"], "soul:", d_["name"], out.get("act"), out.get("who"), "|", str(out.get("thought"))[:90], flush=True)
    with open(os.path.join(args.out, f"situation-{si}.txt"), "w") as f:
        f.write(req.prompt)

with open(os.path.join(args.out, "rows.jsonl"), "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
if not args.stub:
    calls = mind.calls
    json.dump({"calls": len(calls), "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in calls),
               "completion_tokens": sum(c.get("completion_tokens") or 0 for c in calls),
               "p50_s": sorted(c["latency_s"] for c in calls)[len(calls) // 2]}, open(os.path.join(args.out, "calls.json"), "w"))
