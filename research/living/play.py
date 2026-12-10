"""A live play world with the living layer: asiimov.live with LivingSim under it.

  python research/living/play.py --living D23 --living-who 5 --sandbox --out runs/living-play --mind llm ...

Every other flag is asiimov.live's own (python -m asiimov.live --help). --living names an arm of world.py and applies
to a new world; --living-who N gives the layer to N adults of N households, picked by the seed (0: everyone). A world
reopened from --out keeps what it was started with. A villager's own line reaches a client as a line said aloud
(living.shown), so the client needs no change. Nothing here touches asiimov/live.py.
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asiimov import inhabitant, live, living, persist  # noqa: E402
from asiimov import run as run_mod  # noqa: E402
from asiimov import sim as S  # noqa: E402
from asiimov.params import generate_population  # noqa: E402
from world import ARMS  # noqa: E402


def pick(pop: dict, seed: int, n: int) -> list[int]:
    """N working adults of N households, from genesis alone."""
    adults = [a for a in pop["agents"] if a["role"] in S.WORKPLACE and a["role"] not in ("child", "elder")]
    random.Random(f"living:{seed}").shuffle(adults)
    out, fams = [], set()
    for a in adults:
        if a["family"] not in fams and len(out) < n:
            out.append(a["id"])
            fams.add(a["family"])
    return sorted(out)


def install(cfg, out: str = "", mark: bool = False):
    """Put the layer under asiimov.live: the world class, the minds that answer its calls, and the shape a villager's
    own line reaches a client in. cfg None: a reopened world, whose genesis holds its own."""
    class PlaySim(living.LivingSim):
        def __init__(self, seed, n_agents, mind, genesis=None, expected=None, order="id", workers=1):
            super().__init__(seed, n_agents, mind, genesis=genesis, expected=expected, order=order, workers=workers,
                             living=cfg)

    persist.Sim = PlaySim
    live.StubMind = living.LifeStub        # the stub that answers the layer's calls
    run_mod.LLMMind = living.LifeMind      # the model client with room for a life call's reply
    seen, scrub = inhabitant.witnessed, inhabitant.scrub
    inhabitant.witnessed = lambda e, *x, **k: seen(living.shown(e), *x, **k)
    inhabitant.scrub = lambda e, *x, **k: scrub(living.shown(e), *x, **k)
    if mark:  # the living villagers' names carry a star wherever a client is handed a list of people
        def starred(sim, out: dict, keys) -> dict:
            who = (sim.state.get("stakes", {}).get("living") or {}).get("who")
            if not isinstance(who, list):
                return out
            star = lambda p: {**p, "name": p["name"] + " *"} if p.get("id") in who and isinstance(p.get("name"), str) else p
            return {**out, **{k: [star(p) for p in out[k]] for k in keys if isinstance(out.get(k), list)}}
        world, view = inhabitant.welcome_world, inhabitant.view
        inhabitant.welcome_world = lambda sim, aid: starred(sim, world(sim, aid), ("people", "family"))
        inhabitant.view = lambda sim, aid: starred(sim, view(sim, aid), ("present", "seen", "kin"))
    start = live.LiveRunner.__init__

    def started(self, *x, **k):
        start(self, *x, **k)
        life = self.sim.state.get("stakes", {}).get("living")
        if life is None:
            raise SystemExit(f"{out} holds a world without the living layer; start it with python -m asiimov.live")
        ag = self.sim.state["agents"]
        who = [ag[i]["name"] for i in life["who"]] if life["who"] != "all" else ["everyone"]
        print(f"living: appraise {life['appraise']}, triggers {life['triggers']}, self {life['self']}, "
              f"reflect {life['reflect']}, stream {life['stream']}; who: {', '.join(who)}", file=sys.stderr, flush=True)

    live.LiveRunner.__init__ = started


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--living", default="D23", choices=[k for k, v in ARMS.items() if v is not None])
    ap.add_argument("--living-who", type=int, default=5)
    ap.add_argument("--living-awake", type=int, default=1, help="1: the player's body is never sent to bed (new world)")
    ap.add_argument("--living-mark", type=int, default=1, help="1: a star after the living villagers' names in a client")
    ap.add_argument("--out", default="runs/live")
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--seed", type=int, default=1)
    a, rest = ap.parse_known_args(argv)
    cfg = None
    if not os.path.exists(os.path.join(a.out, "events.jsonl")):
        cfg = {**ARMS[a.living], "awake": a.living_awake}
        if a.living_who:
            cfg["who"] = pick(generate_population(a.seed, a.agents), a.seed, a.living_who)

    install(cfg, a.out, bool(a.living_mark))
    live.main(["--out", a.out, "--agents", str(a.agents), "--seed", str(a.seed)] + rest)


if __name__ == "__main__":
    main()
