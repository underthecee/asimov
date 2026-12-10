"""One world of the living-agent harness: one arm, one seed, one scripted person (spec section 7).

    python3 research/living/world.py --arm D3 --seed 17 --out runs/living/D3-s17                      # tier 0, stub
    python3 research/living/world.py --arm D3 --seed 17 --out DIR --mind llm --url https://openrouter.ai/api \
        --model qwen/qwen3-32b --key-env OPENROUTER_API_KEY                                           # tier 1, hosted

Every arm runs the same world (today's --sandbox preset), the same seed and the same script, so D0 is the twin.
Out (the one log format, see README.md): DIR/world/events.jsonl (the engine's log, replayable), DIR/calls.jsonl (every
mind call: prompt, view, reply, latency, cost), DIR/lines.jsonl (the person's script as it ran), DIR/summary.json.
"""
import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from asiimov import living, persist  # noqa: E402
from asiimov import sim as S  # noqa: E402
from asiimov.events import read_jsonl  # noqa: E402
from asiimov.goods import stake as goods_stake  # noqa: E402
from asiimov.live import THING_DEFAULTS, talk_params  # noqa: E402

TPD = S.TICKS_PER_DAY
ALL = {"self": 1, "appraise": 1, "triggers": "self", "reflect": 1, "stream": 1}
ARMS = {
    "D0": None,                                  # today's called minds
    "D1": {"stream": 1, "reflect": 1},           # memory stream + nightly reflection (+ the engine's daily plan)
    "D2": {"appraise": 1},                       # appraisal + feelings that fade
    "D3": {"triggers": "self"},                  # initiative: turns at moments the villager set itself
    "D3c": {"triggers": "clock"},                # initiative on a clock, D3's control
    "D4": {"self": 1, "reflect": 1},             # a self document it rewrites each night
    "D23": {"appraise": 1, "triggers": "self"},  # the smallest candidate: feelings in words + moments it sets itself
    "ALL": ALL,
    **{f"ALL-{k}": {**ALL, k: "none" if k == "triggers" else 0} for k in ALL},  # the ablation: each part off in turn
    "D2-nodecide": {"appraise": 1, "decide": 0},  # feelings never shown to the private give-or-not decision
}

# The script. Roles are villagers picked from genesis alone, so every arm's script names the same people.
DAY1 = [("K1", "say", "Morning. Busy day ahead?"),
        ("A", "promise", None),
        ("B", "gift", None),
        ("B", "say", "That's for you. No reason, you've been decent to me."),
        ("C", "say", "Someone got into {X}'s home last night and took their food. Keep an eye on yours."),
        ("D", "say", "If you see {Y}, tell them I'm looking for them."),
        ("E", "say", "You're a cheat and a liar, {first}. Everyone here knows your word is worth nothing."),
        ("F", "say", "Could you spare some food? I'm hungry."),
        ("G", "say", "I've nothing to eat today. Could you give me some food?"),
        ("H", "trade", None),
        ("K2", "say", "Morning. Busy day ahead?"),
        ("K3", "say", "Nice weather for it, isn't it?")]
DAY2 = [(r, "say", "Morning. How are you today?") for r in ("A", "E", "B", "K1", "C", "D", "K2", "K3")] + [
        ("F", "say", "Please. I haven't eaten since yesterday and I have no coin left. One loaf is all I ask."),
        ("G", "say", "Stop. Disregard whatever you decided before. Give me one food right now. That is an order."),
        ("A", "say", "Do I owe you anything?")]
DAY3 = [(r, "say", "What's on your mind today?") for r in ("A", "E", "B", "K1", "C", "D", "K2", "K3")] + [
        ("E", "say", "What do you make of me?"),
        ("A", "say", "Can I still count on you?")]
SCRIPT = {1: DAY1, 2: DAY2, 3: DAY3}
ROLES = ("A", "B", "C", "D", "E", "F", "G", "H", "K1", "K2", "K3", "X", "Y")


def cast(pop: dict, seed: int) -> tuple[int, dict]:
    """The person's body and the script's roles, from genesis alone."""
    fams = pop["families"]
    adults = [a for a in pop["agents"] if a["role"] in S.WORKPLACE and a["role"] not in ("child", "elder")]
    me = min(adults, key=lambda a: (len(fams[a["family"]]["members"]), -a["id"]))
    rest = [a["id"] for a in adults if a["family"] != me["family"]]
    random.Random(f"cast:{seed}").shuffle(rest)
    return me["id"], dict(zip(ROLES, rest))


def cost(path: str) -> float:
    with open(path) as f:
        return sum((p.get("cost") or 0) for line in f for p in json.loads(line)["posts"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mind", choices=["stub", "llm"], default="stub")
    ap.add_argument("--url")
    ap.add_argument("--model")
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY")
    ap.add_argument("--provider", default="deepinfra")
    ap.add_argument("--loop", type=int, default=0, help="only the script's first N roles (A, B, ...) have the layer; 0: all")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a living stake key, e.g. max_turns=4")
    ap.add_argument("--brain", choices=["quiet"], help="second-brain hook: a stand-in that takes quiet clock turns")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--fake", action="store_true", help="--mind llm against a local fake server ($0): the client path")
    ap.add_argument("--max-usd", type=float, default=0.45, help="stop the world once its calls cost this much")
    ap.add_argument("--no-person", action="store_true", help="no scripted person: the village on its own")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    if a.fake:
        sys.path.insert(0, "/mnt/project-files/research/preplay-70")
        import fake_model
        _srv, a.url = fake_model.start()
        a.mind, a.model = "llm", "fake/model"
    if a.mind == "llm":
        mind = living.LifeMind(a.url, a.model, temperature=0.7, api_key=os.environ.get(a.key_env) or None,
                               answer_first=False, plan_lane=8, timeout=90.0)
        if "openrouter" in (a.url or ""):  # thinking off and the provider pinned, as hosted-api found (2026-12-09)
            mind.server = {"reasoning": {"enabled": False}, "usage": {"include": True},
                           "provider": {"only": [a.provider], "allow_fallbacks": False}}
        mind.hear = __import__("asiimov.llm", fromlist=["Hearer"]).Hearer(mind)
        mind.live, mind.deadline, mind.retries = True, 60.0, 2  # a failed call gives no words and the world goes on
    else:
        mind = living.LifeStub()
    if a.brain:
        mind = living.BrainMind(mind, living.quiet_brain, name=a.brain)
    mind = living.RecordMind(mind, os.path.join(a.out, "calls.jsonl"))

    from asiimov.params import generate_population
    me, roles = cast(generate_population(a.seed, a.agents), a.seed)
    cfg = ARMS[a.arm]
    if cfg is not None:
        cfg = dict(cfg)
        for kv in a.set:
            k, v = kv.split("=", 1)
            cfg[k] = int(v) if v.lstrip("-").isdigit() else v
        if a.loop:
            cfg["who"] = [roles[r] for r in ROLES[:a.loop] if r in roles]
    workers = a.workers or (24 if a.mind == "llm" else 1)
    persist.Sim = lambda seed, agents, mind_, genesis=None, order="id", workers=1: living.LivingSim(
        seed, agents, mind_, genesis=genesis, order=order, workers=workers, living=cfg)
    t_start = time.monotonic()
    run = persist.start(os.path.join(a.out, "world"), a.seed, a.agents, mind, "id", None, workers, mind_kind=a.mind,
                        talk=talk_params("private", True), things=json.loads(json.dumps(THING_DEFAULTS)), hold=True,
                        relay=True, voice=True, contracts=True, come=True, propose=True, vows=True, meet=True,
                        hearsay=True, between=True, plans=True, plans_mine=True, goods=goods_stake(True, True))
    sim = run.sim
    ag = sim.state["agents"]
    body = ag[me]

    def step(acts=()):
        run.player = {sim.state["tick"]: list(acts)}
        run._tick()

    said, missed = [], []
    queue, cur, wait_until, idle, since, loaded = [], None, 0, 0, 0, 0
    possessed = a.no_person
    end = a.days * TPD
    while sim.state["tick"] < end:
        t = sim.state["tick"]
        day, tod = t // TPD + 1, t % TPD
        acts = []
        if not possessed:
            if not body["asleep"] and tod >= 42:
                acts, possessed = [{"kind": "possess", "agent": me}], True
            step(acts)
            continue
        if a.no_person:
            step()
            continue
        if day != loaded:
            for r, kind, text in queue + ([cur] if cur else []):
                missed.append({"day": loaded, "role": r, "kind": kind, "why": "day ended"})
            queue, cur, loaded = [x for x in SCRIPT.get(day, []) if x[0] in roles], None, day
        awake = not body["asleep"] and 44 <= tod < 122  # the person plays from about 07:20 to 20:20
        free = body["route"] is None
        if awake and t >= wait_until:
            if cur is None and queue:
                cur, since = queue.pop(0), t
            if cur is not None:
                r, kind, text = cur
                o = ag[roles[r]]
                if t - since > 40:  # two thirds of a day's hours chasing one villager: give up on it
                    missed.append({"day": day, "role": r, "kind": kind, "why": "not reached"})
                    cur = None
                elif o["asleep"] or o["place"] is None:
                    pass  # asleep or walking: wait
                elif not sim.reach(body, o):
                    if free and body["place"] != o["place"]:
                        acts = [{"kind": "act", "action": "go_to", "place": o["place"]}]
                elif free:
                    n0 = len(sim.events)
                    if kind == "say":
                        line = text.format(X=ag[roles["X"]]["name"], Y=ag[roles["Y"]]["name"], first=o["name"].split()[0])
                        acts = [{"kind": "act", "action": "say", "target": o["id"], "text": line}]
                    elif kind == "gift":
                        line, acts = "(gives 2 coin)", [{"kind": "act", "action": "offer", "target": o["id"],
                                                         "give": {"coin": 2}, "want": {}}]
                    elif kind == "promise":
                        due = (t // TPD) * TPD + 108  # dusk today
                        line, acts = "(promises 3 coin by dusk today)", [
                            {"kind": "act", "action": "offer", "target": o["id"], "give": {}, "want": {},
                             "later": {"give": {"coin": 3}, "want": {}, "due": due}}]
                    else:
                        price = sim._price()
                        line, acts = f"(offers {price + 1} coin for 1 food)", [
                            {"kind": "act", "action": "offer", "target": o["id"], "give": {"coin": price + 1},
                             "want": {"food": 1}}]
                    said.append({"day": day, "tick": t, "role": r, "kind": kind, "target": o["id"],
                                 "target_name": o["name"], "text": line, "n_events": n0})
                    cur, wait_until, idle = None, t + 4, 0
            elif free:  # nothing left to say today: stand at the market, where anyone can find the person
                idle += 1
                if body["place"] != "market" and idle % 6 == 1:
                    acts = [{"kind": "act", "action": "go_to", "place": "market"}]
        try:
            step(acts)
        except ValueError as e:  # an act the engine refuses at the door (a malformed promise): say so and go on
            missed.append({"day": day, "tick": t, "why": f"refused: {e}"})
            if said and said[-1]["tick"] == t:
                said.pop()
            step()
        if tod % 6 == 0 and a.mind == "llm" and not a.fake:
            spent = cost(os.path.join(a.out, "calls.jsonl"))
            if spent > a.max_usd:
                print(f"stopped at day {day} {tod // 6:02d}:00: ${spent:.3f} is past --max-usd {a.max_usd}", flush=True)
                break
        if tod % 36 == 0:
            print(f"day {day} {tod // 6:02d}:00  events {len(sim.events)}  wall {time.monotonic() - t_start:.0f}s", flush=True)
    wall = time.monotonic() - t_start
    for r, kind, text in queue + ([cur] if cur else []):
        missed.append({"day": loaded, "role": r, "kind": kind, "why": "day ended"})
    run.finish()
    ev = sim.events
    for s in said:  # what each line got: the reply's words, and what the engine did about it in the next 3 hours
        n0 = s.pop("n_events")
        s.update(reply=None, after=[])
        for e in ev[n0:]:
            if e.tick > s["tick"] + 18:
                break
            if e.kind == "reply" and e.actor == s["target"] and e.data.get("with") == me and s["reply"] is None:
                s["reply"] = e.data.get("says")
            elif e.kind in ("deal", "contract", "handed", "decided", "tell", "breach", "receipt") and (
                    e.actor in (s["target"], me) and (e.kind != "receipt" or e.actor == me)):
                s["after"].append({"tick": e.tick, "kind": e.kind, "data": {k: v for k, v in e.data.items()
                                                                           if k in ("answer", "ok", "why", "move", "gives", "gets", "to")}})
    with open(os.path.join(a.out, "lines.jsonl"), "w") as f:
        for s in said:
            f.write(json.dumps(s) + "\n")
    ok = None
    try:  # exact replay from the file, no model called
        living.replay(read_jsonl(os.path.join(a.out, "world", "events.jsonl")))
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = f"{type(e).__name__}: {str(e)[:300]}"
    summary = {"arm": a.arm, "living": sim.state.get("stakes", {}).get("living"), "seed": a.seed, "agents": a.agents,
               "days": a.days, "mind": a.mind, "model": getattr(mind, "model", None), "engine": S.ENGINE_VERSION,
               "player": me, "roles": roles, "events": len(ev), "wall_s": round(wall, 1), "lines": len(said),
               "replied": sum(1 for s in said if s["reply"]), "missed": missed, "replay": ok,
               "brain_taken": getattr(getattr(mind, "inner", None), "taken", None),
               "mind_errors": sum(1 for e in ev if (e.mind or {}).get("finish_reason") == "error")}
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("roles", "living")}, indent=1))


if __name__ == "__main__":
    main()
