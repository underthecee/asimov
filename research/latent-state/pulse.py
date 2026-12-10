"""Test 2 (read.md section 9): one village on its own, no player. What wakes a villager for a turn of its own?

    python3 research/latent-state/pulse.py --arm T --seed 17 --out DIR                                # stub, $0
    python3 research/latent-state/pulse.py --arm T --seed 17 --out DIR --mind llm \
        --url https://openrouter.ai/api --model qwen/qwen3-32b --key-env OPENROUTER_API_KEY           # hosted

Every arm has the engine-kept state of asiimov/mindstate.py (no feeling call, the line reading, `talk` in the turn's
menu) and differs only in what gives a villager a turn of its own:
  S  moments the villager sets itself (a dawn call and the waits its turns leave)
  T  tensions the engine reads off the ledger, the body and the day (StateSim._tension)
  C  a clock (every 3 hours), the reference
  ST both S and T (an extra look, not in the registered test)
  TP T, and a villager may `settle` what it owes on its own turn (an extra look, not in the registered test)
Out: DIR/world/events.jsonl (replayable), DIR/calls.jsonl, DIR/summary.json.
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
from world import cost  # noqa: E402

TPD = S.TICKS_PER_DAY
STATE = {"appraise": 1, "feel": "engine", "gate": 1, "lock": 1, "talk": 1}
ARMS = {"S": {**STATE, "triggers": "self"}, "T": {**STATE, "triggers": "tension"}, "C": {**STATE, "triggers": "clock"},
        # not in the registered test: both sources at once (a tension goes ahead of a moment the villager set itself)
        "ST": {**STATE, "triggers": "both"},
        # not in the registered test either: T with `settle` in a turn's menu (a villager's own act hands over what the
        # ledger says it owes; added after the registered worlds showed a pressed villager's "here is your coin" moving
        # nothing)
        "TP": {**STATE, "triggers": "tension", "settle": 1}}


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
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a living stake key")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--fake", action="store_true", help="--mind llm against a local fake server ($0): the client path")
    ap.add_argument("--max-usd", type=float, default=0.25, help="stop the world once its calls cost this much")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    if a.fake:
        sys.path.insert(0, "/mnt/project-files/research/preplay-70")
        import fake_model
        _srv, a.url = fake_model.start()
        a.mind, a.model = "llm", "fake/model"
    if a.mind == "llm":
        mind = mindstate.StateMind(a.url, a.model, temperature=0.7, api_key=os.environ.get(a.key_env) or None,
                                   answer_first=False, plan_lane=8, timeout=90.0)
        if "openrouter" in (a.url or ""):
            mind.server = {"reasoning": {"enabled": False}, "usage": {"include": True},
                           "provider": {"only": [a.provider], "allow_fallbacks": False}}
        mind.hear = mindstate.StreamHearer(mind)
        mind.live, mind.deadline, mind.retries = True, 60.0, 2
    else:
        mind = mindstate.StateStub()
    mind = living.RecordMind(mind, os.path.join(a.out, "calls.jsonl"))
    cfg = dict(ARMS[a.arm])
    for kv in a.set:
        k, v = kv.split("=", 1)
        cfg[k] = int(v) if v.lstrip("-").isdigit() else v
    workers = a.workers or (24 if a.mind == "llm" else 1)
    persist.Sim = lambda seed, agents, mind_, genesis=None, order="id", workers=1: mindstate.StateSim(
        seed, agents, mind_, genesis=genesis, order=order, workers=workers, living=cfg)
    t_start = time.monotonic()
    run = persist.start(os.path.join(a.out, "world"), a.seed, a.agents, mind, "id", None, workers, mind_kind=a.mind,
                        talk=talk_params("private", True), things=json.loads(json.dumps(THING_DEFAULTS)), hold=True,
                        relay=True, voice=True, contracts=True, come=True, propose=True, vows=True, meet=True,
                        hearsay=True, between=True, plans=True, plans_mine=True, goods=goods_stake(True, True))
    sim = run.sim
    stopped = None
    while sim.state["tick"] < a.days * TPD:
        t = sim.state["tick"]
        run.player = {}
        run._tick()
        if t % 6 == 0 and a.mind == "llm" and not a.fake:
            spent = cost(os.path.join(a.out, "calls.jsonl"))
            if spent > a.max_usd:
                stopped = f"day {t // TPD + 1} {(t % TPD) // 6:02d}:00: ${spent:.3f} is past --max-usd {a.max_usd}"
                print("stopped at " + stopped, flush=True)
                break
        if t % 36 == 0:
            print(f"day {t // TPD + 1} {(t % TPD) // 6:02d}:00  events {len(sim.events)}  wall {time.monotonic() - t_start:.0f}s",
                  flush=True)
    wall = time.monotonic() - t_start
    run.finish()
    ev = sim.events
    ok = None
    try:
        mindstate.replay(read_jsonl(os.path.join(a.out, "world", "events.jsonl")))
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = f"{type(e).__name__}: {str(e)[:300]}"
    path = os.path.join(a.out, "calls.jsonl")
    summary = {"arm": a.arm, "living": sim.state.get("stakes", {}).get("living"), "seed": a.seed, "agents": a.agents,
               "days": a.days, "ticks": sim.state["tick"], "mind": a.mind, "model": getattr(mind, "model", None),
               "engine": S.ENGINE_VERSION, "events": len(ev), "wall_s": round(wall, 1), "stopped": stopped, "replay": ok,
               "calls": sum(1 for e in ev if e.origin == "mind"), "usd": cost(path) if os.path.exists(path) else 0,
               "mind_errors": sum(1 for e in ev if (e.mind or {}).get("finish_reason") == "error")}
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "living"}, indent=1))


if __name__ == "__main__":
    main()
