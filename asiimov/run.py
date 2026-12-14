"""Run a world: python -m asiimov.run --agents 100 --days 3 --seed 1 --out runs/demo

The log and daily snapshots go to --out as the run goes. If the run dies (or to run it longer),
continue it with: python -m asiimov.run --resume --out runs/demo [--pod ID for an LLM world]
Seed, agents, order, --fire, --mind and the planned --days come from the first run; pass --days
to extend a world. Resume refuses a mind whose model differs from the one the world was run with.
"""
import argparse
import json
import os
import time

from . import persist
from .goods import stake as goods_stake
from .memory import render_files
from .metrics import summarize
from .llm import LLMMind, validate_server_body
from .minds import NoisyMind, StubMind
from .sim import ORDERS, TICKS_PER_DAY


POD_DIR = os.path.join(os.path.dirname(__file__), "..", "runs", "pods")


def add_memory_args(ap):
    ap.add_argument("--memory-records", action="store_true", help="engine-native episodic recall (new worlds)")
    ap.add_argument("--mind-memory", choices=("off", "fastweight", "consolidated", "v3"),
                    type=lambda value: "off" if value == "none" else value,
                    help="LLM memory (default off, fastweight with --core-v2)")
    ap.add_argument("--v3-no-static-prefix", action="store_true", help="omit the shared v3 system message")
    ap.add_argument("--v3-echo-window", type=int, default=12, help="recent spoken lines to compare within 4500 bytes (0 disables)")
    ap.add_argument("--v3-no-salt", action="store_true", help="omit the v3 situation reminder")


def check_memory_args(args, reopening):
    """A reopened records world must not silently add the core-v2 default sidecar."""
    if reopening:
        recorded = bool(persist.config(args.out).get("memory", {}).get("records"))
        if args.memory_records and not recorded:
            raise SystemExit(f"{args.out} was started without --memory-records; it applies to a new world")
        args.memory_records = recorded
    if args.memory_records:
        if args.mind_memory not in (None, "off"):
            raise SystemExit("--memory-records replaces --mind-memory: use --mind-memory off")
        args.mind_memory = "off"


def llm_from_args(args) -> tuple[LLMMind, dict | None]:
    """Build an LLMMind from --pod (a record written by scripts/runpod_pod.py) or explicit flags."""
    rec = None
    if getattr(args, "pod", None):
        with open(os.path.join(POD_DIR, f"{args.pod}.json")) as f:
            rec = json.load(f)
    url = args.llm_url or (rec or {}).get("url")
    model = args.llm_model or (rec or {}).get("model")
    key = args.llm_key or (rec or {}).get("api_key")
    if not url or not model:
        raise SystemExit("LLM mind needs --pod, or --llm-url and --llm-model")
    mem = getattr(args, "mind_memory", None)
    if mem is None:
        mem = "fastweight" if getattr(args, "core_v2", False) else "off"
    cls, options = LLMMind, {}
    if mem == "fastweight":
        from .mind_fastweight import FastWeightLLMMind
        cls = FastWeightLLMMind
    elif mem == "consolidated":
        from .mind_consolidation import ConsolidatedLLMMind
        cls = ConsolidatedLLMMind
    elif mem == "v3":
        from .mind_v3 import MindV3LLMMind
        cls = MindV3LLMMind
        options = dict(static_prefix=not getattr(args, "v3_no_static_prefix", False),
                       echo_window=getattr(args, "v3_echo_window", 12),
                       situational_salt=not getattr(args, "v3_no_salt", False))
        if options["echo_window"] < 0:
            raise SystemExit("--v3-echo-window must be nonnegative")
    mind = cls(url, model, api_key=key, temperature=getattr(args, "temperature", 0.7),
               answer_first=getattr(args, "answer_first", False),
               plan_lane=getattr(args, "plan_lane", 0) or 0,
               answer_hold=getattr(args, "answer_hold", False), **options)
    mind.server = getattr(args, "llm_body", None)
    if mind.server is not None:
        try:
            validate_server_body(mind.server)
        except ValueError as e:
            raise SystemExit(f"--llm-body: {e}") from e
    return mind, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agents", type=int, default=100)
    ap.add_argument("--days", type=int, default=None, help="world length (default 3; on --resume, the planned length)")
    ap.add_argument("--seed", type=int, default=1)
    add_memory_args(ap)
    ap.add_argument("--mind", choices=["stub", "noisy", "llm"], default=None, help="default stub; on --resume, the run's")
    ap.add_argument("--fire", type=str, default=None, help="player fire as FAMILY@DAY, e.g. 3@1")
    ap.add_argument("--goods", action="store_true", help="economy-1, a new world only: trade inputs are goods "
                    "(wood, tools) and healers make remedies (plan/economy-1-design.md)")
    ap.add_argument("--goods-stall", action="store_true", help="economy-1 step 3a, with --goods: a goods stall at the "
                    "market, and each good's price follows its stock")
    ap.add_argument("--goods-purse", action="store_true", help="economy-1 step 3b, with --goods: the household's purse")
    ap.add_argument("--goods-choose", action="store_true", help="choose-1, with --goods: a villager's mind chooses "
                    "its economic act where the goods rule would buy (sim_choose.py)")
    ap.add_argument("--goods-work", action="store_true", help="make-work-real step 2, with --goods: work is a timed "
                    "act at a source (trees, field plots); woodcutters cut the wood (sim_work.py)")
    ap.add_argument("--goods-wear", action="store_true", help="make-work-real step 3a, with --goods --goods-work: "
                    "tools wear out and are made of wood (goods.py, `wear`)")
    ap.add_argument("--goods-split", action="store_true", help="make-work-real step 3b, with --goods --goods-work "
                    "--goods-wear: the hoe and the axe in place of tools (goods.py, `split`)")
    ap.add_argument("--core-v2", action="store_true", help="start with the live unified core preset")
    ap.add_argument("--living", action="store_true", help="living-1, a new world only: villagers get turns of their "
                    "own (sim_living.py)")
    ap.add_argument("--living-who", type=int, default=0, help="with --living: how many villagers (0: everyone)")
    ap.add_argument("--living-triggers", choices=["self", "clock", "both", "wants"], default="wants")
    ap.add_argument("--goods-side", action="store_true", help="make-work-real step 5a, with --goods --goods-stall "
                    "--goods-work: an idle maker works another trade's source where its good is short (goods.py, `side`)")
    ap.add_argument("--goods-coin-pct", type=int, default=None, help="choose-1: villagers start with this %% of coin")
    ap.add_argument("--goods-price", default=None, help="choose-1: posted prices, e.g. wood=3,tools=3,remedy=5")
    ap.add_argument("--out", default="runs/demo")
    ap.add_argument("--resume", action="store_true", help="continue the run in --out (crashed or finished)")
    ap.add_argument("--pod", help="pod id from scripts/runpod_pod.py (url, model and key)")
    ap.add_argument("--llm-url")
    ap.add_argument("--llm-model")
    ap.add_argument("--llm-key")
    ap.add_argument("--llm-body", type=json.loads, default=None, help="a hosted server's body fields (LLMMind.server)")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--order", choices=ORDERS, default="id", help="who acts first when agents contest")
    ap.add_argument("--workers", type=int, default=None,
                    help="concurrent mind calls per tick (default 64 for llm, else 1); never changes the log")
    ap.add_argument("--talk-declare", action="store_true", help="enable declared acts with --core-v2")
    args = ap.parse_args()
    if args.talk_declare and not args.core_v2:
        ap.error("--talk-declare requires --core-v2")
    check_memory_args(args, args.resume)
    rec = None
    if args.mind is None:
        args.mind = (persist.config(args.out).get("mind") if args.resume else None) or "stub"
    if args.core_v2:
        from .live import core_v2_stakes
        if args.living_triggers != "wants":
            raise SystemExit("--core-v2 requires --living-triggers wants")
        options = core_v2_stakes(**vars(args))
    else:
        options = {"memory_records": args.memory_records,
                   "living": {"who": args.living_who, "triggers": args.living_triggers} if args.living else None}
        if args.goods:
            options["goods"] = goods_stake(args.goods_stall, args.goods_purse, args.goods_choose, args.goods_work,
                                           args.goods_wear, args.goods_split, args.goods_side)
    if "goods" in options:
        goods = options["goods"]
        if args.goods_coin_pct is not None:
            goods["coin_pct"] = args.goods_coin_pct
        for kv in (args.goods_price or "").split(","):
            if kv:
                k, v = kv.split("=")
                goods["items"][k]["price"] = int(v)
    if args.mind == "llm":
        mind, rec = llm_from_args(args)
    else:
        mind = StubMind() if args.mind == "stub" else NoisyMind()
    workers = args.workers or (64 if args.mind == "llm" else 1)
    t0 = time.monotonic()
    if args.resume:
        run = persist.resume(args.out, mind, workers, days=args.days)
        print(f"resumed at tick {run.sim.state['tick']}", flush=True)
    else:
        player = {}
        if args.fire:
            fam, day = (int(x) for x in args.fire.split("@"))
            player[day * TICKS_PER_DAY + 60] = [{"kind": "fire", "family": fam}]
        run = persist.start(args.out, args.seed, args.agents, mind, args.order, player, workers,
                            days=args.days or 3, mind_kind=args.mind, **options)
    if run.days is None:
        raise SystemExit(f"{args.out}/run.json records no planned length; pass --days")
    sim = run.sim
    end = run.days * TICKS_PER_DAY
    try:
        while sim.state["tick"] < end:
            run.advance(min(end, (sim.state["tick"] // TICKS_PER_DAY + 1) * TICKS_PER_DAY))
            extra = f", model wall {mind.stats().get('wall_s_in_model', 0)}s" if args.mind == "llm" else ""
            print(f"tick {sim.state['tick']} at {time.monotonic() - t0:.0f}s, {len(sim.events)} events{extra}",
                  flush=True)
    except BaseException:
        pod = " --pod POD_ID" if args.mind == "llm" else ""
        print(f"run aborted at tick {sim.state['tick']}; continue it with: "
              f"python -m asiimov.run --resume --out {args.out}{pod}", flush=True)
        raise
    run.finish()
    for a in sim.state["agents"]:
        d = os.path.join(args.out, "agents", f"{a['id']:03d}")
        os.makedirs(d, exist_ok=True)
        for name, text in render_files(a, sim.state).items():
            with open(os.path.join(d, name), "w") as f:
                f.write(text + "\n")
    summary = summarize(sim.events, sim.metrics["activity"], len(sim.state["agents"]))
    summary["final_hash"] = sim.state_hash()
    summary["wall_s"] = round(time.monotonic() - t0, 1)
    if args.mind == "llm":
        summary["llm"] = mind.stats()
        cost = (rec or {}).get("cost_per_hr")
        if cost:
            summary["llm"]["cost_per_hr"] = cost
            summary["llm"]["usd_this_run"] = round(float(cost) * summary["wall_s"] / 3600, 3)
    with open(os.path.join(args.out, "metrics.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
