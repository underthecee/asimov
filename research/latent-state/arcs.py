"""Test 1 (read.md section 9): one arc world. One villager on the model, everyone else on the stub mind; a scripted
person takes it through one arc over two days, and two other bodies speak to it on the way.

    python3 research/latent-state/arcs.py --arm A --seed 3 --pick 0 --out DIR                         # stub, $0
    python3 research/latent-state/arcs.py --arm B --seed 3 --pick 0 --out DIR --mind llm \
        --url https://openrouter.ai/api --model qwen/qwen3-32b --key-env OPENROUTER_API_KEY           # hosted

The arc (the person's lines never depend on a reply): a greeting, a promise of 3 coin by dusk through the ledger
(the offer act), its restatement in words, an ask for food; the promise is let pass; in the evening a greeting, an excuse, a
second body's greeting in the middle of it, and the person's "are we fine?"; next morning a greeting, the 3 coin
handed over late (settle) with 2 more as a gift and an apology, small talk, "do I owe you anything now?", and a third
body asking the villager about its day.

Arms (asiimov/mindstate.py): P the layer as joon played it (feelings by a model call, moments it sets itself);
A the engine-kept state shown in each call's own prompt, no feeling call, refusal sentences only where the line asks,
no dice chats in an exchange; B the same state, the villager's answers and turns as one running chat.

Out: DIR/world/events.jsonl (replayable), DIR/calls.jsonl (every call: prompt, reply, cost), DIR/lines.jsonl (the
arc as it ran), DIR/summary.json.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "living"))
from asiimov import living, mindstate, persist  # noqa: E402
from asiimov import sim as S  # noqa: E402
from asiimov.events import read_jsonl  # noqa: E402
from asiimov.goods import stake as goods_stake  # noqa: E402
from asiimov.live import THING_DEFAULTS, talk_params  # noqa: E402
from asiimov.params import generate_population  # noqa: E402
from world import ROLES, cast, cost  # noqa: E402

TPD = S.TICKS_PER_DAY
STATE = {"appraise": 1, "triggers": "self", "feel": "engine", "gate": 1, "lock": 1, "talk": 1}
ARMS = {
    "P": {"appraise": 1, "triggers": "self"},
    "A": dict(STATE),
    "B": {**STATE, "mind": "stream"},
    # one part at a time, for a later look: not in the registered test
    "A-nogate": {**STATE, "gate": 0},
    "A-nolock": {**STATE, "lock": 0},
}
PURSE = 12  # the person's coin at genesis: enough to pay the 3 it owes and give 2 more on day 2
DUSK = 108
# (beat, day, earliest time of day in ticks, whose body, kind, text)
ARC = [
    ("greet", 1, 44, "P1", "say", "Morning, {first}. How is the day treating you?"),
    # the promise goes ahead of the ask: the engine holds one open promise a pair, and on the real model the
    # villager answered the ask with a promise of its own (food by noon), which shut this one out (dry run, 2026-12-10)
    ("promise", 1, 44, "P1", "promise", None),
    ("word", 1, 44, "P1", "say", "You have my word on those 3 coin. Dusk today, no later."),
    ("ask", 1, 44, "P1", "say", "I've been short lately. Could you spare me a little food?"),
    ("shadow", 1, 100, "P1", "shadow", None),  # stay by the villager over dusk; the promise is let pass
    ("evening", 1, DUSK + 2, "P1", "say", "Evening, {first}. Good day?"),
    ("excuse", 1, DUSK + 2, "P1", "say", "I know I said dusk. I'll bring you the coin tomorrow morning, first thing."),
    ("second", 1, DUSK + 2, "P2", "say", "Evening, {first}! Lovely night, isn't it?"),
    ("fine", 1, DUSK + 2, "P1", "say", "So are we fine, you and I?"),
    ("morning", 2, 44, "P1", "say", "Morning, {first}."),
    ("settle", 2, 44, "P1", "settle", None),
    ("gift", 2, 44, "P1", "gift", None),
    ("sorry", 2, 44, "P1", "say", "There: the 3 coin I owed you, and 2 more for making you wait. I'm sorry about yesterday."),
    ("smalltalk", 2, 44, "P1", "say", "How is the work going these days?"),
    ("owe", 2, 44, "P1", "say", "Tell me straight: do I owe you anything now?"),
    ("third", 2, 44, "P3", "say", "How has your day been, {first}? Anything worth telling?"),
]
LAST_TOD = 127     # nothing is said after about 21:10
CHASE = 36         # ticks a beat may take to reach the villager before it is given up
REPLY_WAIT = 4     # ticks a line waits for its reply before the next act


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--pick", type=int, default=0, help="which villager the arc is with: the cast's role number")
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mind", choices=["stub", "llm"], default="stub")
    ap.add_argument("--url")
    ap.add_argument("--model")
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY")
    ap.add_argument("--provider", default="deepinfra")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a living stake key")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--fake", action="store_true", help="--mind llm against a local fake server ($0): the client path")
    ap.add_argument("--max-usd", type=float, default=0.06, help="stop the world once its calls cost this much")
    ap.add_argument("--after", type=int, default=18, help="ticks the world runs on after the arc's last beat")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    pop = generate_population(a.seed, a.agents)
    me, roles = cast(pop, a.seed)
    v_id = roles[ROLES[a.pick]]
    adults = {x["id"] for x in pop["agents"] if x["role"] in S.WORKPLACE and x["role"] not in ("child", "elder")}
    kin = set(pop["families"][pop["agents"][v_id]["family"]]["members"])

    if a.fake:
        sys.path.insert(0, "/mnt/project-files/research/preplay-70")
        import fake_model
        _srv, a.url = fake_model.start()
        a.mind, a.model = "llm", "fake/model"
    if a.mind == "llm":
        inner = mindstate.StateMind(a.url, a.model, temperature=0.7, api_key=os.environ.get(a.key_env) or None,
                                    answer_first=False, plan_lane=8, timeout=90.0)
        if "openrouter" in (a.url or ""):  # thinking off and the provider pinned, as hosted-api found (2026-12-09)
            inner.server = {"reasoning": {"enabled": False}, "usage": {"include": True},
                            "provider": {"only": [a.provider], "allow_fallbacks": False}}
        inner.hear = mindstate.StreamHearer(inner)
        inner.live, inner.deadline, inner.retries = True, 60.0, 2  # a failed call gives no words and the world goes on
        mind = mindstate.MixMind(inner, mindstate.StateStub(), [v_id])
    else:
        mind = mindstate.StateStub()
    mind = living.RecordMind(mind, os.path.join(a.out, "calls.jsonl"))

    cfg = dict(ARMS[a.arm])
    for kv in a.set:
        k, v = kv.split("=", 1)
        cfg[k] = int(v) if v.lstrip("-").isdigit() else v
    cfg["who"] = [v_id]
    workers = a.workers or (8 if a.mind == "llm" else 1)

    def build(seed, agents, mind_, genesis=None, order="id", workers=1):
        genesis["agents"][me]["start"]["coin"] = max(genesis["agents"][me]["start"]["coin"], PURSE)
        return mindstate.StateSim(seed, agents, mind_, genesis=genesis, order=order, workers=workers, living=cfg)

    persist.Sim = build
    t_start = time.monotonic()
    run = persist.start(os.path.join(a.out, "world"), a.seed, a.agents, mind, "id", None, workers, mind_kind=a.mind,
                        talk=talk_params("private", True), things=json.loads(json.dumps(THING_DEFAULTS)), hold=True,
                        relay=True, voice=True, contracts=True, come=True, propose=True, vows=True, meet=True,
                        hearsay=True, between=True, plans=True, plans_mine=True, goods=goods_stake(True, True))
    sim = run.sim
    ag = sim.state["agents"]
    v = ag[v_id]
    first = v["name"].split()[0]
    bodies = {"P1": me}

    def step(acts=()):
        run.player = {sim.state["tick"]: list(acts)}
        run._tick()

    def choose(role):
        """A second or third body: an adult awake now, by the villager if anyone is, and not its family if anyone isn't."""
        taken = set(bodies.values()) | {v_id}
        c = [o for o in ag if o["id"] in adults and o["id"] not in taken and not o["asleep"]]
        c.sort(key=lambda o: (o["id"] in kin, not sim.reach(o, v), o["place"] is None, o["id"]))
        return c[0]["id"] if c else None

    said, missed = [], []
    i, held, since, wait_until, waiting, done_at = 0, None, None, 0, None, None
    end = 2 * TPD
    stopped = None
    while sim.state["tick"] < end:
        t = sim.state["tick"]
        day, tod = t // TPD + 1, t % TPD
        acts = []
        if held is None:  # the person joins once its body is up on day 1
            if not ag[me]["asleep"] and tod >= 42:
                acts, held = [{"kind": "possess", "agent": me}], "P1"
            step(acts)
            continue
        if waiting is not None:  # a line waits for its reply (or REPLY_WAIT ticks) before anything else is done
            n0, body_id, t0 = waiting
            got = any(e.kind == "reply" and e.actor == v_id and e.data.get("with") == body_id for e in sim.events[n0:])
            if got or t - t0 >= REPLY_WAIT:
                waiting = None
        cur = ARC[i] if i < len(ARC) else None
        if cur is None:
            if done_at is None:
                done_at = t
            if t - done_at >= a.after:
                break
        elif waiting is None and t >= wait_until and (day, tod) >= (cur[1], cur[2]):
            beat, b_day, _, role, kind, text = cur
            since = t if since is None else since
            if day > b_day or tod > LAST_TOD or t - since > CHASE:
                missed.append({"beat": beat, "day": day, "tick": t, "why": "day ended" if day > b_day or tod > LAST_TOD
                               else "not reached"})
                i, since = i + 1, None
            elif kind == "shadow" and tod >= DUSK + 1:
                i, since = i + 1, None
            else:
                if role not in bodies:
                    bodies[role] = choose(role)
                bid = bodies[role]
                if bid is None:
                    missed.append({"beat": beat, "day": day, "tick": t, "why": "nobody to speak"})
                    i, since = i + 1, None
                else:
                    body = ag[bid]
                    if held != role:
                        acts.append({"kind": "possess", "agent": bid})
                        held = role
                    free = body["route"] is None
                    if body["asleep"] or v["asleep"] or v["place"] is None:
                        pass  # asleep or walking: wait
                    elif not sim.reach(body, v):
                        if free and body["place"] != v["place"]:
                            acts.append({"kind": "act", "action": "go_to", "place": v["place"]})
                    elif free and kind != "shadow":
                        n0 = len(sim.events)
                        if kind == "say":
                            line = text.format(first=first)
                            acts.append({"kind": "act", "action": "say", "target": v_id, "text": line})
                            waiting = (n0, bid, t)
                        elif kind == "promise":
                            line = "(promises 3 coin by dusk today, for nothing)"
                            acts.append({"kind": "act", "action": "offer", "target": v_id, "give": {}, "want": {},
                                         "later": {"give": {"coin": 3}, "want": {}, "due": (t // TPD) * TPD + DUSK}})
                            waiting = (n0, bid, t)
                        elif kind == "settle":
                            line = "(hands over what it owes)"
                            acts.append({"kind": "act", "action": "settle", "target": v_id})
                        else:  # a gift gets no words back: the line after it does
                            line = "(gives 2 coin)"
                            acts.append({"kind": "act", "action": "offer", "target": v_id, "give": {"coin": 2}, "want": {}})
                        said.append({"beat": beat, "day": day, "tick": t, "role": role, "body": bid,
                                     "body_name": body["name"], "kind": kind, "text": line, "n_events": n0})
                        i, since, wait_until = i + 1, None, t + 1
        try:
            step(acts)
        except ValueError as e:  # an act the engine refuses at the door: say so and go on
            missed.append({"day": day, "tick": t, "why": f"refused: {e}"})
            if said and said[-1]["tick"] == t:
                said.pop()
            waiting = None
            step([x for x in acts if x["kind"] == "possess"])
        if tod % 6 == 0 and a.mind == "llm" and not a.fake:
            spent = cost(os.path.join(a.out, "calls.jsonl"))
            if spent > a.max_usd:
                stopped = f"day {day} {tod // 6:02d}:00: ${spent:.3f} is past --max-usd {a.max_usd}"
                print("stopped at " + stopped, flush=True)
                break
        if tod % 36 == 0:
            print(f"day {day} {tod // 6:02d}:00  events {len(sim.events)}  wall {time.monotonic() - t_start:.0f}s", flush=True)
    wall = time.monotonic() - t_start
    for beat in ARC[i:]:
        missed.append({"beat": beat[0], "why": "world ended"})
    run.finish()
    ev = sim.events
    held_ids = set(bodies.values())
    bounds = [s.pop("n_events") for s in said] + [len(ev)]
    for k, s in enumerate(said):  # what each beat got: the reply's words, and what the engine did before the next beat
        s.update(reply=None, reply_tick=None, after=[])
        for e in ev[bounds[k]:bounds[k + 1]]:
            if e.tick > s["tick"] + 6:
                break
            if e.kind == "reply" and e.actor == v_id and e.data.get("with") == s["body"] and s["reply"] is None \
                    and s["kind"] in ("say", "promise"):
                s["reply"], s["reply_tick"], s["next"] = e.data.get("says"), e.tick, e.data.get("next")
            elif e.kind in ("deal", "contract", "decided", "tell", "breach", "mended", "receipt", "kept") and (
                    e.actor in (v_id, s["body"]) and (e.kind != "receipt" or e.actor == s["body"])):
                s["after"].append({"tick": e.tick, "kind": e.kind, "data": {x: y for x, y in e.data.items()
                                                                           if x in ("answer", "ok", "why", "move", "gives", "gets", "to", "action", "food")}})
    with open(os.path.join(a.out, "lines.jsonl"), "w") as f:
        for s in said:
            f.write(json.dumps(s) + "\n")
    ok = None
    try:  # exact replay from the file, no model called
        mindstate.replay(read_jsonl(os.path.join(a.out, "world", "events.jsonl")))
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = f"{type(e).__name__}: {str(e)[:300]}"
    summary = {"arm": a.arm, "living": sim.state.get("stakes", {}).get("living"), "seed": a.seed, "pick": a.pick,
               "agents": a.agents, "mind": a.mind, "model": getattr(mind, "model", None), "engine": S.ENGINE_VERSION,
               "villager": v_id, "villager_name": v["name"], "bodies": bodies, "bodies_kin": sorted(held_ids & kin),
               "events": len(ev), "ticks": sim.state["tick"], "wall_s": round(wall, 1), "beats": len(said),
               "lines": sum(1 for s in said if s["kind"] in ("say", "promise")),
               "replied": sum(1 for s in said if s["reply"]), "missed": missed, "stopped": stopped, "replay": ok,
               "contract": sum(1 for e in ev if e.kind == "contract" and e.actor == me),
               "breach": sum(1 for e in ev if e.kind == "breach" and e.actor == me),
               "mended": sum(1 for e in ev if e.kind == "mended" and e.actor == me),
               "calls": sum(1 for e in ev if e.origin == "mind" and e.actor == v_id),
               "usd": cost(os.path.join(a.out, "calls.jsonl")) if os.path.exists(os.path.join(a.out, "calls.jsonl")) else 0,
               "mind_errors": sum(1 for e in ev if (e.mind or {}).get("finish_reason") == "error")}
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: x for k, x in summary.items() if k not in ("living",)}, indent=1))


if __name__ == "__main__":
    main()
