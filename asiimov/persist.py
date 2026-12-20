"""Crash-safe runs. The log goes to disk tick by tick with a snapshot every so often, so a run
that dies can be resumed, and it finishes with exactly the log an uninterrupted run writes.

A run directory holds:
  run.json               the world's inputs: seed, agents, order, player actions, target length in
                         days and the mind's model (resume refuses a different model)
  events.jsonl           append-only, whole ticks only; flushed every tick, fsynced before each snapshot
  snapshots/<tick>.json  Sim.snapshot() at the start of that tick, plus the sha256 of the log before it
  crash.jsonl            events of the tick that was running when the run died (inspection only)

Resume restores the newest snapshot whose log prefix checks out, then re-runs the ticks recorded
after it with their recorded mind outputs (every event is checked against the record), then
continues with the live mind. Only the last recorded tick of a crashed run is asked again.
"""
import hashlib
import json
import os
from collections import defaultdict

from .claims import COME, HEARSAY, RELAY, VOICE
from .contracts import WORK_ROUTES
from .events import Event, write_jsonl
from .memory import MEMORY_DAYS, MEMORY_RECORDS, MEMORY_TODAY
from .minds import ReplayMind
from .params import generate_population
from .sim import CIVIC_ENDOW, DEFAULT_STAKES, HOLD, MEET, TICKS_PER_DAY, Sim
from .sim_living import living_stake


def _atomic_write(path: str, text: str):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Run:
    """A world running into a directory. Make one with start() or resume(), then advance() and finish()."""

    def __init__(self, out: str, sim: Sim, player: dict, on_disk: int, hashed: int, snapshot_every: int,
                 days: int | None = None):
        self.out, self.sim, self.player, self.snapshot_every = out, sim, player, snapshot_every
        self.days = days  # the world's planned length, from run.json
        self.on_disk = on_disk  # events already in events.jsonl
        self.hashed = hashed    # events covered by self.sha, the running sha256 of the log
        self.sha = hashlib.sha256("".join(e.to_json() + "\n" for e in sim.events[:hashed]).encode())
        self.log = open(os.path.join(out, "events.jsonl"), "a")
        os.makedirs(os.path.join(out, "snapshots"), exist_ok=True)

    def advance(self, end_tick: int, during=None):
        """Run up to (not including) end_tick. `during` is Sim.step's: the live runner's late acts (E4)."""
        while self.sim.state["tick"] < end_tick:
            self._tick(during)

    def finish(self):
        """Snapshot the final state, append the end event and close the log."""
        if not os.path.exists(self._snap_path(self.sim.state["tick"])) and len(self.sim.events) == self.hashed:
            self._snapshot()  # never over actions taken ahead of their tick (Sim.take): the log doesn't hold them yet
        self.sim.finish()
        self._append()
        os.fsync(self.log.fileno())
        self.log.close()

    def _tick(self, during=None):
        sim = self.sim
        try:
            acts = list(self.player.get(sim.state["tick"], []))
            sim.step(acts) if during is None else sim.step(acts, during=during)
        except BaseException:
            # Whole ticks are already on disk. The unfinished one can't be resumed from, but its
            # recorded mind outputs are evidence of whatever killed the run, so set them aside.
            if len(sim.events) > self.hashed:
                write_jsonl(sim.events[self.hashed:], os.path.join(self.out, "crash.jsonl"))
            raise
        self._append()
        if sim.state["tick"] % self.snapshot_every == 0:
            self._snapshot()

    def _append(self):
        for e in self.sim.events[self.hashed:]:
            line = e.to_json() + "\n"
            self.sha.update(line.encode())
            if e.id >= self.on_disk:  # while resume re-runs the recorded tail, those lines are already there
                self.log.write(line)
        self.hashed = len(self.sim.events)
        self.on_disk = max(self.on_disk, self.hashed)
        self.log.flush()  # a killed process loses at most the tick it was in

    def _snap_path(self, tick: int) -> str:
        return os.path.join(self.out, "snapshots", f"{tick:08d}.json")

    def _snapshot(self):
        os.fsync(self.log.fileno())  # a snapshot must never cite log lines that aren't on disk
        snap = self.sim.snapshot()
        snap["log_sha256"] = self.sha.hexdigest()
        _atomic_write(self._snap_path(snap["tick"]), json.dumps(snap))  # no sort_keys: see Sim.snapshot


def config(out: str) -> dict:
    with open(os.path.join(out, "run.json")) as f:
        return json.load(f)


def civic_stake(pop: dict, civic: dict) -> dict:
    """Engine 157 K1: the civic stake a new world records, its endowment a number: the one given, else
    max(CIVIC_ENDOW floor, CIVIC_ENDOW a guard x the guards of the generated population). Genesis holds that number,
    never the rule, so replay, twins and the Checker's shadow rebuild the same chest."""
    floor, per = CIVIC_ENDOW
    guards = sum(1 for p in pop["agents"] if p["role"] == "guard")
    return {**json.loads(json.dumps(civic)), "endow": civic["endow"] if "endow" in civic else max(floor, per * guards)}


def start(out: str, seed: int, agents: int, mind, order: str = "id", player: dict | None = None,
          workers: int = 1, snapshot_every: int = TICKS_PER_DAY, days: int | None = None,
          mind_kind: str | None = None, talk: dict | None = None, things: dict | None = None,
          hold: bool = False, relay: bool = False, voice: bool = False, contracts: bool = False,
          come: bool = False, propose: bool = False, vows: bool = False, meet: bool = False,
          hearsay: bool = False, between: bool = False, plans: bool = False,
          plans_mine: bool = False, plans_bring: bool = False, goods: dict | None = None,
          free: bool = False, stride: int = 0, living: dict | None = None, cause: bool = False,
          memory_days: bool = False, memory_today: bool = False, memory_records: bool = False,
          civic: dict | None = None, standing: dict | None = None, market: dict | None = None,
          hearth: dict | None = None, work: str | None = None) -> Run:
    """Start a new world in `out`. Refuses a directory that already holds a log. `talk`: talk-1's parameters
    (sim.TALK_DEFAULTS) where they differ, recorded in genesis; a world without them is a default world.
    `things`: things-1's parameters (things.DEFAULTS), recorded in genesis; a world without them has no things.
    `hold`: hold-1's stake (sim.HOLD), recorded in genesis: a possessed body is its player's for an hour after
    each order; a world without it is as before. `relay`: relay-1's stake (claims.RELAY), recorded in genesis: what
    a player says and does becomes claims that villagers hold and pass on, and a villager may take a `tell` on
    itself; a world without it is as before. `voice`: relay-2b's part of that stake (claims.VOICE), so only with
    `relay`: a claim that passes between two villagers is said aloud and its listener gets one turn. `contracts`:
    contract-1's stake at its defaults ({}; contracts.DEFAULTS), recorded in genesis: an offer may carry a promise
    the engine holds; a world without it is as before. `come`: relay-3's part of the relay stake (claims.COME), so
    only with `relay`: a message a villager carries may ask the one it is for to come, and the engine draws whether
    they do. `propose`: contract-2's part of the contracts stake, so only with `contracts`: a villager may promise
    the player food later on its own, and makes good a word it broke. `vows`: G2's part of the contracts stake, with
    `propose` and `come`: a villager's reply that promises to come to the player later is held as a promise. `meet`:
    meet-1's stake (sim.MEET), recorded in genesis: a villager at work in a place that isn't its home may be drawn for
    talk; a world without it is as before. `hearsay`: relay-4's part of the relay stake (claims.HEARSAY), so only with
    `relay`: a claim passes on past its last quoted hop as what "people say", to its `hops`.
    `between`: contract-3's part of the contracts stake, with `propose`: a villager short of food asks the one it
    talks with, by rule, for a loan or food later, and that one's nature answers. `plans`: plans-1's part of the
    contracts stake, with `vows`: a promise to come keeps the place and the time its words name. `plans_mine`:
    plans-2a's part, with `plans`: a meeting at a place the player's own line names is the player's word too.
    `goods`: economy-1's parameters (goods.DEFAULTS), recorded in genesis: a trade's input is a good that is made,
    held, sold from stock and used up, and healers make remedies; a world without them has none. `free`: free-body's
    part of the hold stake (`free`), so only with `hold`: the body is its player's until the release, with no hour
    and no bedtime. `stride`: stride-1's part of the hold stake (`stride`, tiles a real second), so only with `hold`:
    a walk the live runner stamped with its real time is bounded by that time, not by the tick's.
    `cause`: Phase 4 step 1's part of the contracts stake: whether a villager keeps a due promise comes from a cause
    (its own turn's choice, or its rule), never from a keep roll.
    `memory_days`: remembered days' stake (memory.MEMORY_DAYS, the `memory` stake), recorded in genesis: a prompt names the day
    of each remembered line as its clock line names days ("today", "yesterday", "Day N") and lists "# Earlier" in time
    order; a world without it is as before.
    `memory_records`: fold closed outcomes and speech into bounded personal history at tick open.
    `memory_today`: 3a's row of the `memory` stake (memory.MEMORY_TODAY), recorded in genesis: an answer shows each of
    its own acts once, under its own day: yesterday's lead "# Earlier", today's are in "# Today" at their time
    (memory.place_own); a world without it is as before.
    `living`: living-1's stake, recorded in genesis: {"who": a number of villagers (0: everyone) or a
    list of ids, "triggers": "self" or "clock"} (sim_living.living_stake); villagers with turns of their own. A world
    without it has none.
    Engine 157's keys, each recorded in genesis only when given (a world without them is as before): `civic` (K1,
    sim.CIVIC; its `endow` resolved here on the generated population, civic_stake), `standing` (K2, sim.STANDING) and
    `market` (K3, sim.MARKET); and `living`'s `aim_trade` (F3b), with its aim_on. Engine 158 (F-C): `hearth`
    (sim.HEARTH), recorded in genesis only when given, and only with `civic` (the chest buys its shelf) and goods with
    a stall that sells wood and remedies: a winter night's hearth, the village shelf and the healers' stipend. Engine 158
    (F-B): `work`, the contracts stake's key `work` (contracts.WORK_ROUTES: "hirer" or "for"), recorded only when given,
    and only with `contracts` and goods with work and side work: a held body's offer may promise coin for work at a
    plot, and its food goes on to the hirer or to whom the work was for."""
    if free and not hold:
        raise ValueError("free is a part of the hold stake: start the world with hold too")
    if stride and not hold:
        raise ValueError("stride is a part of the hold stake: start the world with hold too")
    if type(stride) is not int or stride < 0:
        raise ValueError(f"stride is a whole number of tiles a real second ({stride!r})")
    hstake = {**HOLD, **({"free": 1} if free else {}), **({"stride": stride} if stride else {})}
    if hearth is not None and civic is None:
        raise ValueError("hearth needs civic: the village chest buys its shelf; start the world with civic too")
    if hearth is not None and not (goods and "stall" in goods and {"wood", "remedy"} <= set(goods.get("items", {}))):
        raise ValueError("hearth needs goods with a stall that sells wood and remedies: start the world with goods "
                         "and its stall too")
    if work is not None and not (contracts and type(work) in (int, str) and work in WORK_ROUTES):
        raise ValueError(f"work is a part of the contracts stake, one of {sorted(map(str, WORK_ROUTES))}: start the "
                         f"world with contracts too ({work!r})")
    if work is not None and not (goods and "work" in goods and "side" in goods):
        raise ValueError("work needs goods with work and side work: the work is at a source, and a hand that is not a "
                         "farmer's works its units by the side rule")
    if plans_mine and not plans:
        raise ValueError("plans_mine needs plans")
    if plans_bring and not plans:  # plans-2b's part: a reply that promises to bring food or coin later is held
        raise ValueError("plans_bring needs plans")
    if plans and not vows:
        raise ValueError("plans needs vows: start the world with contracts, propose, vows, relay and come too")
    if propose and not contracts:
        raise ValueError("propose is a part of the contracts stake: start the world with contracts too")
    if cause and not contracts:
        raise ValueError("cause is a part of the contracts stake: start the world with contracts too")
    if vows and not (propose and come):
        raise ValueError("vows needs propose and come: start the world with contracts, propose, relay and come too")
    if between and not propose:
        raise ValueError("between needs propose: start the world with contracts and propose too")
    if voice and not relay:
        raise ValueError("voice is a part of the relay stake: start the world with relay too")
    if hearsay and not relay:
        raise ValueError("hearsay is a part of the relay stake: start the world with relay too")
    if come and not relay:
        raise ValueError("come is a part of the relay stake: start the world with relay too")
    stake = {**json.loads(json.dumps(RELAY)), **({"voice": dict(VOICE)} if voice else {}),
             **({"come": dict(COME)} if come else {}), **({"hearsay": dict(HEARSAY)} if hearsay else {})}
    cstake = {**({"propose": 1} if propose else {}), **({"vows": 1} if vows else {}),
              **({"between": 1} if between else {}), **({"plans": 1} if plans else {}),
              **({"plans_mine": 1} if plans_mine else {}), **({"plans_bring": 1} if plans_bring else {}),
              **({"cause": 1} if cause else {}), **({"work": work} if work is not None else {})}
    mstake = {**(MEMORY_DAYS if memory_days else {}), **(MEMORY_TODAY if memory_today else {}),
              **(MEMORY_RECORDS if memory_records else {})}
    player = player or {}
    if os.path.exists(os.path.join(out, "events.jsonl")):
        raise FileExistsError(f"{out} already holds a run; resume it or pick another directory")
    os.makedirs(out, exist_ok=True)
    cfg = {"seed": seed, "agents": agents, "order": order,
           "player": [[t, act] for t in sorted(player) for act in player[t]],
           "days": days, "mind": mind_kind, "model": getattr(mind, "model", None), **({"talk": talk} if talk else {}),
           **({"things": things} if things else {}), **({"hold": hstake} if hold else {}),
           **({"relay": stake} if relay else {}), **({"contracts": cstake} if contracts else {}),
           **({"meet": MEET} if meet else {}), **({"goods": goods} if goods else {}),
           **({"living": living} if living is not None else {}), **({"memory": mstake} if mstake else {}),
           **({"civic": civic} if civic is not None else {}), **({"standing": standing} if standing is not None else {}),
           **({"market": market} if market is not None else {}), **({"hearth": hearth} if hearth is not None else {})}
    _atomic_write(os.path.join(out, "run.json"), json.dumps(cfg, indent=1))
    pop = None
    keyed = civic is not None or standing is not None or market is not None  # Engine 157 (and 158's hearth, with civic)
    if talk or things or hold or relay or contracts or meet or goods or living is not None or mstake or keyed:
        pop = generate_population(seed, agents)
        pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)), **({"talk": dict(talk)} if talk else {}),
                         **({"things": json.loads(json.dumps(things))} if things else {}),
                         **({"hold": dict(hstake)} if hold else {}),
                         **({"relay": json.loads(json.dumps(stake))} if relay else {}),
                         **({"contracts": dict(cstake)} if contracts else {}),
                         **({"meet": dict(MEET)} if meet else {}),
                         **({"goods": json.loads(json.dumps(goods))} if goods else {}),
                         **({"living": living_stake(pop, seed, living.get("who", 0), living.get("triggers", "self"), living.get("feel", True),
                                                       bool(living.get("aim_on")), bool(living.get("persistence")),
                                                       plan_steps=bool(living.get("plan_steps")),
                                                       proactive=bool(living.get("proactive")),
                                                       aim_trade=bool(living.get("aim_trade")))}
                            if living is not None else {}),
                         **({"memory": dict(mstake)} if mstake else {}),
                         **({"civic": civic_stake(pop, civic)} if civic is not None else {}),
                         **({"standing": dict(standing)} if standing is not None else {}),
                         **({"market": dict(market)} if market is not None else {}),
                         **({"hearth": json.loads(json.dumps(hearth))} if hearth is not None else {})}
    run = Run(out, Sim(seed, agents, mind, genesis=pop, order=order, workers=workers), player, 0, 0, snapshot_every,
              days)
    run._append()
    run._snapshot()  # tick 0, so a run that dies on its first day still resumes
    return run


def resume(out: str, mind, workers: int = 1, snapshot_every: int = TICKS_PER_DAY, days: int | None = None) -> Run:
    """Continue the world in `out` from where its log stops, whether it crashed or finished.
    `days` changes the planned length (to extend a world); otherwise run.json's is kept."""
    cfg = config(out)
    model = getattr(mind, "model", None)
    if cfg.get("model") is not None and model != cfg["model"]:
        # One world, one mind: continuing a Qwen world with the stub would silently mix two minds.
        raise ValueError(f"{out} was run with mind {cfg['model']!r}; refusing to continue it with {model!r}")
    if days is not None and days != cfg.get("days"):
        cfg["days"] = days
        _atomic_write(os.path.join(out, "run.json"), json.dumps(cfg, indent=1))
    player = defaultdict(list)
    for t, act in cfg["player"]:
        player[t].append(act)
    log_path = os.path.join(out, "events.jsonl")
    with open(log_path, "rb") as f:
        lines = f.read().split(b"\n")[:-1]  # a torn last line (no newline) is dropped
    snap, n = _newest_valid_snapshot(out, lines)
    events = [Event(**json.loads(l)) for l in lines]
    if events and events[-1].kind == "end":
        end = events.pop()  # extending a finished world: the end moves to the new last tick
        while len(events) > n and events[-1].tick == end.tick:
            events.pop()  # actions taken ahead of a tick that never ran (Sim.take): run.json holds them, it runs them
    elif len(events) > n:
        # A kill mid-write can leave the last recorded tick partial, so it is dropped and re-run live.
        last = events[-1].tick
        while len(events) > n and events[-1].tick == last:
            events.pop()
    with open(log_path, "r+b") as f:  # drop the torn line and the old end; keep the recorded tail
        f.truncate(sum(len(l) + 1 for l in lines[:len(events)]))
    tail_minds = [e for e in events[n:] if e.origin == "mind"]
    sim = Sim.restore(snap, events, ReplayMind(tail_minds), workers, expected=events)
    run = Run(out, sim, player, len(events), n, snapshot_every, cfg.get("days"))
    while len(sim.events) < len(events):
        run._tick()
    sim.expected, sim.mind = None, mind
    return run


def _newest_valid_snapshot(out: str, lines: list[bytes]) -> tuple[dict, int]:
    d = os.path.join(out, "snapshots")
    for name in sorted((f for f in os.listdir(d) if f.endswith(".json")), reverse=True):
        try:
            with open(os.path.join(d, name)) as f:
                snap = json.load(f)
        except ValueError:
            continue
        n = snap["n_events"]
        if n <= len(lines) and hashlib.sha256(b"".join(l + b"\n" for l in lines[:n])).hexdigest() == snap["log_sha256"]:
            return snap, n
    raise ValueError(f"no snapshot in {d} matches events.jsonl")
