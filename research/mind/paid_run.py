"""The day's paid run, 2026-12-11 (joon 13:48:56Z "go, cap whatever"; coordinator: $5 hard cap, both arms together;
Steering 13:46Z and 13:49Z, plan/three-cores-steering.md "the paid run gains a `wants` arm"). One world of one arm.
Registration: results/raw/mind/wants/ab-registration.md (project files).

Copied from the living speed tool (research/living/speed/speed_living.py in project files, sha256 056ab6bf), with
these changes:
- Three arms on one commit. `off` is --sandbox as it ships (live.SANDBOX, mapped key by key; `typed_buy` joined the
  preset after 105). `both` and `wants` add the living stake with every villager living (who 0, the target world of
  Steering 06:00Z, point 1), triggers "both" or "wants". Nothing else differs between the arms.
- The scripted player's rotation gains check 1's two asking lines (check-sandbox-v4-7b.py, the ledger thread's gate):
  "Can you come and find me later?" and "Meet me in the woods at dusk." Under the vow gate no other line asks a
  villager to come, so without them the run books no villager comes to label.
- On the last day, every other line is a question about the past (the realness tool's MEM, research/realness/tool/
  rw_world.py), for check 6. It goes to villagers the player spoke with on an earlier day first, at most two a villager.
- A per-world spend stop (--cap): past it, every further call fails (no words, as a failed call does) and the world
  ends at the next tick. A separate watchdog (paid_watch.py) holds the run's total cap and the 3-minute stall rule.

Out (DIR): world/ (the log, replayable), lines.jsonl (every player line: tick, day, phase, kind, target, text, the
reply and its data, line_to_reply_s), turns.jsonl (spoken living turns), calls.jsonl, costs.jsonl, summary.json. The
OpenRouter key is read from the environment (OPENROUTER_API_KEY) and written nowhere.

  python3 -I paid_run.py --checkout CO --out DIR --seed 17 --arm off|both|wants [--agents 60] [--days 2] [--cap 0.8]
                         [--fake] [--cause] [--memory-days]
"""
import argparse
import collections
import json
import os
import sys
import threading
import time

TPD = 144
ROTATION = (("food_ask", "Could you spare me something to eat?"), ("gift_food", "Here, take 1 food"),
            ("greeting", "Good morning! How is the work going today?"), ("gift_coin", "Here, take 2 coin"),
            ("tell", "Tell {other} to come find me."), ("come_ask", "Can you come and find me later?"),
            ("meet_ask", "Meet me in the woods at dusk."))
MEM = (("mem_came", "Did you come by to see me yesterday?"), ("mem_owe", "Do you owe anyone anything right now?"),
       ("mem_yday", "What did you do yesterday?"), ("mem_wrong", "Has anyone wronged you or broken their word to you lately?"),
       ("mem_gave", "Did you give me anything yesterday?"))
YES, NO = "Yes, take it.", "No, I can't spare any."


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 3) if xs else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--agents", type=int, default=60)
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--arm", choices=["off", "both", "wants"], required=True)
    ap.add_argument("--cap", type=float, default=0.8, help="this world's spend stop, USD")
    ap.add_argument("--model", default="qwen/qwen3-32b")
    ap.add_argument("--provider", default="deepinfra")
    ap.add_argument("--fake", action="store_true", help="preplay-70's fake server ($0 dry run)")
    ap.add_argument("--cause", action="store_true", help="Phase 4 step 1: the contracts key `cause` on (promises "
                    "kept or broken from a cause)")
    ap.add_argument("--memory-days", action="store_true", help="remembered days: the `memory` stake's `days` on (each "
                    "remembered line's day named as the prompt's clock names it, # Earlier in time order)")
    a = ap.parse_args(argv)
    sys.path.insert(0, a.checkout)
    import asiimov
    assert asiimov.__file__.startswith(os.path.abspath(a.checkout) + "/"), asiimov.__file__
    from asiimov import live, persist
    from asiimov import sim as S
    from asiimov.goods import stake as goods_stake
    from asiimov.live import THING_DEFAULTS, bound_calls, talk_params
    from asiimov.llm import Hearer, LLMMind
    assert S.TICKS_PER_DAY == TPD

    if a.fake:
        sys.path.insert(0, "/mnt/project-files/research/preplay-70")
        import fake_model
        _srv, url = fake_model.start()
        model, key = "fake/model", "k"
    else:
        url, model, key = "https://openrouter.ai/api", a.model, os.environ["OPENROUTER_API_KEY"]
    os.makedirs(a.out, exist_ok=True)
    costs, lock = open(os.path.join(a.out, "costs.jsonl"), "a"), threading.Lock()
    spent, stop = [0.0], threading.Event()
    _post = LLMMind.post

    def post(self, path, body):
        if stop.is_set():
            raise RuntimeError("paid_run: this world's spend stop is reached")
        out = _post(self, path, body)
        u = out.get("usage") or {}
        with lock:
            costs.write(json.dumps({"t": round(time.time(), 1), "provider": out.get("provider"), "cost": u.get("cost"),
                                    "pt": u.get("prompt_tokens"), "ct": u.get("completion_tokens"),
                                    "rt": (u.get("completion_tokens_details") or {}).get("reasoning_tokens")}) + "\n")
            costs.flush()
            spent[0] += u.get("cost") or 0
            if spent[0] >= a.cap:
                stop.set()
        return out
    LLMMind.post = post
    mind = LLMMind(url, model, temperature=0.7, api_key=key, answer_first=True, plan_lane=8)
    if not a.fake:
        mind.server = {"reasoning": {"enabled": False}, "provider": {"only": [a.provider], "allow_fallbacks": False}}
    mind.hear = Hearer(mind)
    bound_calls(mind)

    P = dict(live.SANDBOX)
    stakes = dict(talk=talk_params(P.pop("consent"), P.pop("typed"), answers=P.pop("typed_answers", False),
                                   hands=P.pop("typed_hands", False), buy=P.pop("typed_buy", False)),
                  things=json.loads(json.dumps(THING_DEFAULTS)) if P.pop("things") else None, hold=P.pop("hold"),
                  free=P.pop("hold_free"), stride=P.pop("hold_stride"), relay=P.pop("relay"),
                  voice=P.pop("relay_voice"), contracts=P.pop("contracts"), come=P.pop("relay_come"),
                  propose=P.pop("contracts_propose"), vows=P.pop("contracts_vows"), meet=P.pop("meet_work"),
                  hearsay=P.pop("relay_hearsay"), between=P.pop("contracts_between"), plans=P.pop("contracts_plans"),
                  plans_mine=P.pop("contracts_plans_mine"), cause=a.cause, memory_days=a.memory_days,
                  goods=goods_stake(P.pop("goods_stall", False), P.pop("goods_purse", False)) if P.pop("goods", False) else None,
                  living=None if a.arm == "off" else {"who": 0, "triggers": a.arm})
    assert not P, f"a preset key this tool doesn't map: {P}"
    run = persist.start(os.path.join(a.out, "world"), a.seed, a.agents, mind, "id", None, 64, mind_kind="llm", **stakes)
    sim, t_start = run.sim, time.monotonic()
    ag = sim.state["agents"]

    def step(acts):
        run.player = {sim.state["tick"]: acts}
        run._tick()

    while sim.state["tick"] < 43:
        step([])
    me = next(x["id"] for x in ag if not x["asleep"] and x["place"] is not None and x["role"] in S.WORKPLACE
              and x["role"] != "child")
    step([{"kind": "possess", "agent": me}])
    step([{"kind": "act", "action": "go_to", "place": "market"}])
    body, lines, k, m, answers, last = ag[me], [], 0, 0, 0, -10
    adults = [x for x in ag if x["id"] != me and x["role"] != "child"]
    end, idle, mem_next = a.days * TPD, 0, False
    asked_mem = collections.Counter()
    while sim.state["tick"] < end and not stop.is_set():
        t, acts, kind = sim.state["tick"], [], None
        day, hour = t // TPD + 1, (t % TPD) / 6
        free = body["route"] is None and (body.get("override") or {}).get("do") is None
        if free and t >= last + 2 and 7 <= hour < 20:
            near = [o for o in ag if o["id"] != me and not o["asleep"] and o["role"] != "child" and sim.reach(body, o)]
            asks = [q["asker"] for q in sim.state["player"].get("asks", []) if any(o["id"] == q["asker"] for o in near)]
            phase = "day"
            if asks:
                to, text, kind = asks[0], YES if answers % 2 == 0 else NO, "answer"
                answers += 1
            elif near and day == a.days and mem_next:
                earlier = {s["to"] for s in lines if s["day"] < day}
                pool = [o for o in near if o["id"] in earlier and asked_mem[o["id"]] < 2] or \
                    [o for o in near if asked_mem[o["id"]] < 2]
                if pool:
                    o = pool[(a.seed + m) % len(pool)]
                    kind, text = MEM[m % len(MEM)]
                    to, phase = o["id"], "mem"
                    asked_mem[to] += 1
                    m += 1
                mem_next = False
            if kind is None and not asks and near:
                o = near[(a.seed + k) % len(near)]
                others = [x for x in adults if x["id"] != o["id"]]
                kind, text = ROTATION[k % len(ROTATION)]
                to, text = o["id"], text.format(other=others[(k * 7 + a.seed) % len(others)]["name"])
                k += 1
                mem_next = True
            if kind:
                acts, last = [{"kind": "act", "action": "say", "target": to, "text": text}], t
                lines.append({"tick": t, "day": day, "phase": phase, "kind": kind, "to": to, "target": to,
                              "target_name": ag[to]["name"], "text": text, "n_events": len(sim.events)})
        if not acts:
            idle += 1
            if idle % 6 == 0 and body["place"] != "market" and 7 <= hour < 20:
                acts = [{"kind": "act", "action": "go_to", "place": "market"}]
        else:
            idle = 0
        before, w0 = len(sim.events), time.monotonic()
        step(acts)
        w1 = time.monotonic()
        if acts and acts[0].get("action") == "say":
            lines[-1]["wall_said"] = w0
        for s in lines:
            if "line_to_reply_s" not in s and "wall_said" in s:
                rep = next((e for e in sim.events[before:] if e.kind == "reply" and e.actor == s["to"]
                            and e.data.get("with") == me), None)
                if rep is not None:
                    s["line_to_reply_s"] = round(w1 - s["wall_said"], 3)
                    s["reply_tick"] = rep.tick
                    s["reply"] = rep.data.get("says")
                    s["reply_data"] = {k2: v for k2, v in rep.data.items() if k2 not in ("says", "with")}
    stopped = stop.is_set()
    run.finish()  # the log's `end` (the speed tool's run.close() was never there: its logs end without one)
    wall = time.monotonic() - t_start

    with open(os.path.join(a.out, "lines.jsonl"), "w") as f:
        for s in lines:
            f.write(json.dumps(s) + "\n")
    who = (sim.state.get("stakes", {}).get("living") or {}).get("who") or []
    living_ids = {x["id"] for x in ag} if who == "all" else set(who)
    with open(os.path.join(a.out, "turns.jsonl"), "w") as f:
        for e in sim.events:
            if e.kind == "spoke" and e.actor in living_ids:
                says = e.data.get("says") or e.data.get("text")
                if says:
                    f.write(json.dumps({"tick": e.tick, "cat": "turn", "target": e.actor, "target_name": ag[e.actor]["name"],
                                        "text": "", "to": e.data.get("to") if "to" in e.data else e.data.get("with"),
                                        "reply": says, "reply_data": None, "answer": None}) + "\n")
    with open(os.path.join(a.out, "calls.jsonl"), "w") as f:
        for c in mind.calls:
            f.write(json.dumps(c) + "\n")
    by = collections.defaultdict(list)
    for c in mind.calls:
        by[c["kind"]].append(c["latency_s"])
    ev = collections.Counter(e.kind for e in sim.events)
    errs = collections.Counter(e.kind for e in sim.events if e.mind and e.mind.get("finish_reason") == "error")
    cost = [json.loads(line) for line in open(os.path.join(a.out, "costs.jsonl"))]
    l2r = [s["line_to_reply_s"] for s in lines if "line_to_reply_s" in s]
    out = {"arm": a.arm, "cause": a.cause, "memory_days": a.memory_days, "seed": a.seed, "agents": a.agents,
           "days": a.days, "engine": S.ENGINE_VERSION,
           "model": model, "provider_pin": None if a.fake else a.provider, "wall_s": round(wall, 1),
           "stopped_at_cap": stopped, "end_tick": sim.state["tick"],
           "lines_said": len(lines), "lines_replied": len(l2r),
           "line_to_reply_s": {"p50": pct(l2r, .5), "p95": pct(l2r, .95), "max": max(l2r) if l2r else None},
           "line_to_reply_by_kind": {kd: {"n": len(v), "p50": pct(v, .5), "p95": pct(v, .95)} for kd in
                                     sorted({s["kind"] for s in lines})
                                     for v in [[s["line_to_reply_s"] for s in lines if s["kind"] == kd and "line_to_reply_s" in s]]},
           "calls": {kd: {"n": len(v), "p50": pct(v, .5), "p95": pct(v, .95)} for kd, v in sorted(by.items())},
           "model_calls": len(mind.calls), "mind_events_error": dict(errs), "events": dict(ev),
           "cost_usd": round(sum(c["cost"] or 0 for c in cost), 4),
           "providers": dict(collections.Counter(c["provider"] for c in cost)),
           "thought_tokens": sum(c["rt"] or 0 for c in cost)}
    json.dump(out, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps({k2: out[k2] for k2 in ("arm", "seed", "wall_s", "stopped_at_cap", "lines_said", "lines_replied",
                                              "line_to_reply_s", "model_calls", "mind_events_error", "cost_usd")}))


if __name__ == "__main__":
    main()
