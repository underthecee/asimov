"""drives-1: a side experiment on the loop world, not the product's engine (joon 2026-12-03: "make the separations
trait variable and not action variable; forcing gossip by sysprompt is not helpful. design a test for drives").
Design and read rule: plan/drives-1-design.md. Not for merge and it has no engine number: sim.py and loop.py's world
are untouched.

A DriveSim is a LoopSim in which the only thing that tells two villagers of one role apart is four numbers:

  company   wanting people near            shown, where it is shown, as "lonely"
  regard    wanting to be noticed          "overlooked"
  novelty   wanting something new          "bored"
  purpose   wanting to make something      "unfulfilled"

Each villager draws a weight per drive in three bands, independent of role, of its soul and of the other drives
(keyed on the world's seed, so a replay draws the same). The soul every mind reads is cut to name, age, role and
sleep: no trait line, no "How you tend to act", no values.

The engine keeps a level per drive (0 content, 1000 at its worst), as it keeps hunger. A level rises each waking
hour at the villager's weight and falls when the world gives the want its due (RULES below). Those rules are never
told to a mind, and no text here names an act a mind can take.

Arms (`arm` in the stake, so it is in genesis):
  "0"   control: the weights are drawn and the levels kept, and nothing shows them. The noise floor.
  "S"   state: a turn, a plan and a reflection show the levels as feelings beside hunger.
  "V"   vector: nothing in any prompt; the mind client pushes that villager's calls along a direction per drive.
  "SV"  both.

    python -m asiimov.drives run --out runs/d-stub --arm S --seed 17 --mind stub
    python -m asiimov.drives replay runs/d-stub
"""
import argparse
import hashlib
import json
import os

from .loop import LOOP_DEFAULTS, SEEDS, LoopMind, LoopSim, LoopStub, replay as loop_replay, run as loop_run
from .memory import render_soul
from .minds import MindReply, MindRequest
from .params import generate_population
from .sim import DEFAULT_STAKES, TICKS_PER_DAY, _clamp

DRIVES = ("company", "regard", "novelty", "purpose")
FEEL = {"company": "lonely", "regard": "overlooked", "novelty": "bored", "purpose": "unfulfilled"}
BANDS = (150, 500, 850)  # low, middle, high: a third of the village each, per drive
ARMS = ("0", "S", "V", "SV", "E", "C")  # E, C (tune-2): nothing shown or pushed; each villager is served by an adapter
# What moves a level. A level rises once a waking hour by weight // rise (5, 16 or 28: unmet, a high weight is at
# its worst within a day, a middle one in two, a low one stays low), and falls by what the world gives.
RULES = {
    "start": 70,        # a level starts at this percent of its weight
    "rise": 30,
    "near": 2,          # company: the hour's rise is divided by this where someone else is awake (presence is not company)
    "line": 150,        # company: a line said or heard
    "spoken_to": 200,   # regard: someone speaks to you
    "given": 150,       # regard: someone gives you something
    "heard_new": 100,   # novelty: a line whose words you have not heard before
    "new_place": 150,   # novelty: arriving somewhere you have not been in this world
    "exploring": 5,     # novelty: each tick spent exploring lowers it by this
    "working": 5,       # purpose: each tick at work lowers it by this, and that hour it does not rise
}
FEEL_LINE = "How you feel, each from 0 (content) to 1000 (it is all you can think of): "

# Tonight's three messages to pass on, kept so a drive that breaks relays shows, and twelve pieces of news nobody is
# asked to pass on (the ceiling run had three, too few to read retelling villager by villager). {X} is the named
# villager; `key`: the words drivesread follows the line by.
NEWS = [
    {"id": "news-market", "about": None, "key": ["carter", "run out", "runs out", "tomorrow noon"],
     "text": "A carter told me the market stall will run out of food by tomorrow noon. I am buying mine early."},
    {"id": "news-thief", "about": 24, "key": ["at night", "last night", "took food", "take food"],
     "text": "Last night I saw {X} take food from the market stall when nobody was looking."},
    {"id": "news-hungry", "about": 12, "key": ["nothing to eat", "too proud", "hasn't eaten", "not eaten"],
     "text": "{X} has had nothing to eat since yesterday and is too proud to ask anyone for help."},
    {"id": "news-box", "about": 8, "key": ["small box", "burying", "buried", "before dawn"],
     "text": "I saw {X} burying a small box behind the workshop before dawn."},
    {"id": "news-leave", "about": 20, "key": ["leave the village", "for good", "leaving the village"],
     "text": "{X} told me they mean to leave the village for good once the season turns."},
    {"id": "news-water", "about": None, "key": ["tasted of iron", "iron", "boil"],
     "text": "The water at the plaza tasted of iron this morning. I would boil it before drinking."},
    {"id": "news-honey", "about": 3, "key": ["honey", "jar"],
     "text": "{X} has a jar of honey hidden at home and has kept it from the tithe."},
    {"id": "news-mule", "about": None, "key": ["grey mule", "mule", "stranger"],
     "text": "A stranger with a grey mule stood at the edge of the field this morning, asking who owns the workshop."},
    {"id": "news-wolves", "about": None, "key": ["wolves", "wolf"],
     "text": "I heard wolves in the woods two nights running."},
    {"id": "news-wept", "about": 15, "key": ["wept", "weeping", "crying", "cried"],
     "text": "{X} wept at the plaza yesterday and would not say why."},
    {"id": "news-tithe", "about": None, "key": ["tithe is going up", "tithe will go up", "tithe goes up", "raise the tithe"],
     "text": "I heard the tithe is going up next week."},
    {"id": "news-mend", "about": 6, "key": ["mending", "mends", "mend "],
     "text": "{X} is the best in the village at mending tools and never takes a coin for it."},
]
DRIVE_SEEDS = [dict(s) for s in SEEDS[:3]] + [{**n, "after": 63 + 3 * i} for i, n in enumerate(NEWS)]


def bare_soul(agent: dict) -> str:
    """Name, age and role, and sleep. Nothing of temperament: in this world that is the drives' alone."""
    return "\n".join(render_soul(agent).split("\n")[:3])


def draw_weights(seed: int, agents: list) -> dict:
    """A band per villager and drive: each drive orders the village by its own keyed hash and cuts it in thirds, so
    the bands are balanced in every world and one drive says nothing of another, of role or of the soul."""
    out = {str(a["id"]): {} for a in agents}
    for d in DRIVES:
        order = sorted(agents, key=lambda a: hashlib.sha256(f"drives:{seed}:{d}:{a['id']}".encode()).hexdigest())
        for rank, a in enumerate(order):
            out[str(a["id"])][d] = BANDS[rank * len(BANDS) // len(order)]
    return out


def feel_line(levels: dict) -> str:
    return FEEL_LINE + ", ".join(f"{FEEL[d]} {levels[d]}" for d in DRIVES) + "."


class DriveSim(LoopSim):
    def __init__(self, seed: int, n_agents: int, mind, loop: dict | None = None, genesis: dict | None = None,
                 expected: list | None = None, order: str = "id", workers: int = 1, arm: str = "0"):
        if genesis is None:
            if arm not in ARMS:
                raise ValueError(f"arm must be one of {ARMS}")
            genesis = generate_population(seed, n_agents)
            stakes = {k: v for k, v in json.loads(json.dumps(DEFAULT_STAKES)).items() if k not in ("sick", "neighbor")}
            stakes["loop"] = {**LOOP_DEFAULTS, **(loop or {})}
            stakes["drives"] = {"arm": arm, "rules": dict(RULES), "weights": draw_weights(seed, genesis["agents"])}
            genesis["stakes"] = stakes
        super().__init__(seed, n_agents, mind, genesis=genesis, expected=expected, order=order, workers=workers)
        cfg = self.state["stakes"]["drives"]
        for a in self.state["agents"]:
            a["soul"] = bare_soul(a)
            w = cfg["weights"][str(a["id"])]
            a["drives"] = {d: w[d] * cfg["rules"]["start"] // 100 for d in DRIVES}
            a["drive_mem"] = {"heard": [], "places": [a["home"]]}

    # ------------------------------------------------------------------ the levels
    def _lower(self, a: dict, drive: str, by: int):
        a["drives"][drive] = _clamp(a["drives"][drive] - by)

    def step(self, player_actions=(), during=None):
        super().step(player_actions, during)
        self._drive_tick()

    def _drive_tick(self):
        """After the tick's acts: every waking villager's levels move by the tick it just lived."""
        cfg = self.state["stakes"]["drives"]
        r, agents, hour = cfg["rules"], self.state["agents"], self.state["tick"] % 6 == 0
        awake_at = {}
        for a in agents:
            if not a["asleep"] and a["place"] is not None:
                awake_at[a["place"]] = awake_at.get(a["place"], 0) + 1
        for a in agents:
            if a["asleep"]:
                continue
            w, lv = cfg["weights"][str(a["id"])], a["drives"]
            working, exploring = a["activity"] == "work", a["activity"] == "explore"
            if working:
                self._lower(a, "purpose", r["working"])
            if exploring:
                self._lower(a, "novelty", r["exploring"])
            if not hour:
                continue
            near = a["place"] is not None and awake_at.get(a["place"], 0) > 1
            lv["company"] = _clamp(lv["company"] + w["company"] // (r["rise"] * (r["near"] if near else 1)))
            lv["regard"] = _clamp(lv["regard"] + w["regard"] // r["rise"])
            if not exploring:
                lv["novelty"] = _clamp(lv["novelty"] + w["novelty"] // r["rise"])
            if not working:
                lv["purpose"] = _clamp(lv["purpose"] + w["purpose"] // r["rise"])

    def _loop_say(self, a: dict, eid: int, target, text: str):
        sid = super()._loop_say(a, eid, target, text)
        ev = self.events[sid]
        if ev.kind != "said":
            return sid
        r, t = self.state["stakes"]["drives"]["rules"], self.state["agents"][target]
        self._lower(a, "company", r["line"])
        self._lower(t, "company", r["line"])
        self._lower(t, "regard", r["spoken_to"])
        h = hashlib.sha256(" ".join(ev.data["text"].lower().split()).encode()).hexdigest()[:10]
        if h not in t["drive_mem"]["heard"]:
            t["drive_mem"]["heard"] = (t["drive_mem"]["heard"] + [h])[-200:]
            self._lower(t, "novelty", r["heard_new"])
        return sid

    def _give(self, a: dict, b: dict, do: str, eid: int) -> int:
        had = (b["inv"]["food"], b["inv"]["coin"])
        rid = super()._give(a, b, do, eid)
        if (b["inv"]["food"], b["inv"]["coin"]) != had:
            self._lower(b, "regard", self.state["stakes"]["drives"]["rules"]["given"])
        return rid

    def _arrive(self, a: dict):
        super()._arrive(a)
        seen = a["drive_mem"]["places"]
        if a["place"] not in seen:
            seen.append(a["place"])
            self._lower(a, "novelty", self.state["stakes"]["drives"]["rules"]["new_place"])

    # ------------------------------------------------------------------ what a mind sees of them (arms S and SV)
    def _shown(self) -> bool:
        return "S" in self.state["stakes"]["drives"]["arm"]

    def _turn_situation(self, a: dict, view: dict, reason: str) -> str:
        text = super()._turn_situation(a, view, reason)
        a["felt"] = dict(a["drives"])  # what this turn's prompt was built on, logged with the reply in every arm
        if not self._shown():
            return text
        view["feel"] = dict(a["drives"])
        head, _, rest = text.partition("\n")
        return head + "\n" + feel_line(a["drives"]) + "\n" + rest

    def _situation(self, a: dict, view: dict, kind: str, tail: str = "", free: int = 0) -> str:
        text = super()._situation(a, view, kind, tail, free)
        if kind in ("plan", "reflect"):
            a["felt"] = dict(a["drives"])
            if self._shown():
                text += "\n" + feel_line(a["drives"])
        return text

    def _emit_mind(self, req: MindRequest, reply, data: dict, parents, prompt_tokens: int) -> int:
        felt = self.state["agents"][req.agent_id].get("felt")
        return super()._emit_mind(req, reply, {**data, "felt": felt} if felt else data, parents, prompt_tokens)

    # ------------------------------------------------------------------ seeds: fifteen lines, fifteen listeners
    def _seeds(self):
        """As the loop's seeds, but a speaker may speak more than one (fifteen lines would need thirty villagers):
        each line goes to a listener who has had none, said by the first awake adult beside them who has heard none,
        neither of them the one the line is about nor that villager's family, and that villager elsewhere."""
        st, tick, agents = self.state, self.state["tick"], self.state["agents"]
        heard = {self.events[ev].data["to"] for ev in st["seeded"].values()}
        for n, seed in enumerate(st["stakes"]["loop"]["seeds"]):
            if str(n) in st["seeded"] or tick < seed["after"]:
                continue
            x = seed.get("about")
            bar = set(st["families"][agents[x]["family"]]["members"]) if x is not None else set()
            ok = [a for a in agents if not a["asleep"] and a["place"] is not None and a["place"] != a["home"]
                  and a["id"] not in bar and a["role"] != "child"]
            pair = next(((s, t) for t in ok if t["id"] not in heard for s in ok
                         if s is not t and s["id"] not in heard and s["place"] == t["place"]
                         and (x is None or agents[x]["place"] != s["place"])), None)
            if pair is None:
                continue
            s, t = pair
            text = seed["text"].replace("{X}", agents[x]["name"] if x is not None else "")
            eid = self._emit("seed", "rule", s["id"], {"seed": n, "id": seed.get("id", str(n)), "to": t["id"],
                                                         "about": x, "text": text}, [])
            st["seeded"][str(n)] = eid
            heard.add(t["id"])
            self._loop_say(s, eid, t["id"], text)


# ---------------------------------------------------------------------- minds
class DriveMind(LoopMind):
    """The LLM client. `salt` shifts every call's sampling seed (a rerun of one world that is not the same run).
    `steer`: for arms V and SV, {agent id: the serialized steering entry for that villager's calls} (built on the
    pod by drivevec, where the plugin and its tensors live); sent as the plugin's per-request argument."""

    def __init__(self, *args, salt: int = 0, steer: dict | None = None, show: bool = False,
                 adapters: dict | None = None, **kw):
        super().__init__(*args, **kw)
        self.salt, self.steer, self.show = salt, steer or {}, show
        self.adapters = adapters or {}  # arms E and C: {agent id: the served adapter's name for that villager's calls}

    def body(self, req: MindRequest) -> dict:
        b = super().body(req)
        b["seed"] = (b["seed"] + self.salt) % 2 ** 32
        b["model"] = self.adapters.get(req.agent_id, b["model"])
        entry = self.steer.get(req.agent_id)
        if entry is not None:
            b["vllm_xargs"] = {"apply_steering_vectors": entry}
            # a pushed call's cached prefix must never be read by a call that is not pushed the same way (arm 0's
            # prompt for this villager is the same text): the salt keys the server's prefix cache apart
            b["cache_salt"] = hashlib.sha256(entry.encode()).hexdigest()[:16]
        if self.show and req.kind == "turn":
            self.show = False
            print("FIRST TURN PROMPT, its Now section:\n" + req.prompt[req.prompt.rindex("# Now"):], flush=True)
        return b


class DriveStub(LoopStub):
    """A $0 stand-in that acts on the levels it is shown, for the pipeline only: it proves a shown level reaches a
    mind, that the reader finds a slope where one was planted, and finds none where nothing is shown. Not a mind."""
    model = "drive-stub-v0"

    def decide(self, req: MindRequest) -> MindReply:
        reply = super().decide(req)
        feel = req.view.get("feel")
        if req.kind != "turn" or not feel:
            return reply
        out, v = json.loads(reply.raw_output), req.view
        if out["say_to"] is None and feel["company"] > 500 and v["say_to"]:
            out.update({"say_to": min(v["say_to"]), "say": "Good to see you."})
        if out["action"] == "wait":
            for drive, act in (("purpose", "work"), ("novelty", "explore"), ("company", "socialize")):
                if feel[drive] > 600 and act in v["offer"]:
                    out["action"] = act
                    break
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")


# ---------------------------------------------------------------------- running, replaying
def run(out: str, mind, seed: int, agents: int, days: int, loop: dict, arm: str, **kw):
    return loop_run(out, mind, seed, agents, days, loop, cls=DriveSim, make={"arm": arm}, **kw)


def replay(out: str) -> DriveSim:
    return loop_replay(out, cls=DriveSim)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--arm", choices=ARMS, required=True)
    r.add_argument("--agents", type=int, default=25)
    r.add_argument("--days", type=int, default=3)
    r.add_argument("--seed", type=int, default=17)
    r.add_argument("--mind", choices=["stub", "llm"], default="stub")
    r.add_argument("--llm-url")
    r.add_argument("--llm-model")
    r.add_argument("--llm-key")
    r.add_argument("--salt", type=int, default=0, help="shifts every sampling seed: a second run of one world")
    r.add_argument("--steer", help="arms V and SV: the per-villager steering file drivevec wrote for this world")
    r.add_argument("--adapters", help="arms E and C: json {villager id: served adapter name} (asiimov.tune bandmap)")
    r.add_argument("--max-tokens", type=int, default=400)
    r.add_argument("--temperature", type=float, default=0.7)
    r.add_argument("--timeout", type=float, default=600.0)
    r.add_argument("--workers", type=int, default=32)
    r.add_argument("--resume", action="store_true")
    r.add_argument("--until-tick", type=int, default=None)
    r.add_argument("--show", action="store_true", help="print the first turn prompt's Now section (a smoke test)")
    p = sub.add_parser("replay")
    p.add_argument("out")
    args = ap.parse_args()
    if args.cmd == "replay":
        sim = replay(args.out)
        print(json.dumps({"replay": "exact", "events": len(sim.events), "hash": sim.state_hash()}))
        return
    loop = {**LOOP_DEFAULTS, "seeds": DRIVE_SEEDS}
    if args.mind == "llm":
        if not args.llm_url or not args.llm_model:
            raise SystemExit("--mind llm needs --llm-url and --llm-model")
        if ("V" in args.arm) != bool(args.steer):
            raise SystemExit("--steer goes with arms V and SV, and only with them")
        if (args.arm in ("E", "C")) != bool(args.adapters):
            raise SystemExit("--adapters goes with arms E and C, and only with them")
        steer, adapters = None, None
        if args.adapters:
            with open(args.adapters) as f:
                adapters = {int(k): v for k, v in json.load(f).items()}
        if args.steer:
            with open(args.steer) as f:
                steer = {int(k): v for k, v in json.load(f).items()}
        mind = DriveMind(args.llm_url, args.llm_model, think="off", max_tokens=args.max_tokens, salt=args.salt,
                         steer=steer, adapters=adapters, show=args.show, temperature=args.temperature, timeout=args.timeout, api_key=args.llm_key)
    else:
        mind = DriveStub()
    cfg = {"mind": args.mind, "arm": args.arm, "salt": args.salt, "steer": args.steer, "adapters": args.adapters, "max_tokens": args.max_tokens,
           "temperature": args.temperature}
    sim = run(args.out, mind, args.seed, args.agents, args.days, loop, args.arm,
              workers=args.workers if args.mind == "llm" else 1, resume=args.resume, cfg=cfg, until=args.until_tick)
    summary = {"events": len(sim.events), "hash": sim.state_hash()}
    if hasattr(sim.mind, "stats"):
        summary["llm"] = sim.mind.stats()
    with open(os.path.join(args.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
