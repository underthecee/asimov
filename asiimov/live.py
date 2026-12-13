"""Live runner: step a world in real time and serve it to clients over WebSocket (plan/client-protocol.md).

    python -m asiimov.live --out runs/live --agents 25 --seed 1 --tps 2      # new world, or reopen runs/live
    python -m asiimov.live --out runs/core --core-v2                       # opt-in living and confirmed promises
    python -m asiimov.live --out runs/live --paused                          # reopen paused

The engine stays the only source of truth. Clients get events and views, and send intents. An intent is
checked here, scheduled in run.json's player list (the same place a scripted --fire goes), and applied by
the engine at the start of the next tick, so a live world is a batch world whose player actions arrived
late. Wall-clock time, clients, controls and acks go to the sidecar runner.jsonl, never to events.jsonl
or the state hash.

A live run against a served model (--mind llm) needs its own charter and its own pod, never one serving a
canonical run (plan/2d-env-eval.md). Test 16b's session is one (plan/next-push-2026-11-09.md, track 3):

    python -m asiimov.live --out runs/s16b --agents 25 --mind llm --llm-url ... --llm-model ... --llm-key ... \
        --host 0.0.0.0 --token SECRET --tps 0.05

--token makes every hello carry that token: on a public port, nobody else attaches or steers the world.
A token on the command line shows in ps, so on a shared host give it as --token-file PATH or in the
environment as ASIIMOV_LIVE_TOKEN (--token, then --token-file, then the environment). --start-tick N steps a
new world to tick N before it is served (48 is 08:00 of day 1); those ticks run and are logged as any others.
Each tick's wall time and mind-call latencies go to the sidecar (`step`), next to each intent's received
and applied times, so a session's reply latency is measured from runner.jsonl alone.
"""
import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import random
import os
import struct
import sys
import threading
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import inhabitant, narrate, persist
from .contracts import SLOTS, later_ok
from .llm import SCHEMAS, role_stats, server_key, validate_server_body
from .minds import NoisyMind, ScriptMind, StubMind
from .verbs import BUY_ACTS, STALL_ACTS, WORK_ACTS
from .sim import (STRIDE, CONSENTS, ENGINE_VERSION, ORDERS, GO_ACTS, HAIL_ACTS, HAND_ACTS, OFFER_ACTS, THING_ACTS, PLAYER_ACTIONS, SAY_ACTS, SAY_MAX, SUB, TALK_DEFAULTS, TALK_MOVES, WALK_ACTS,
                  TICKS_PER_DAY, act_cost, offer_empty, offer_side_ok)
from .goods import stake as goods_stake
from .things import DEFAULTS as THING_DEFAULTS
from .worldmap import bounds, on_map

PROTOCOL = 3               # 2 adds the inhabitant scope (plan/player-body-spec.md); 3 is time-1a: a walk is applied and
                           # answered the moment it arrives, and its `early` message carries the body's new view
SCOPES = ("god", "inhabitant")
MAX_LAG = TICKS_PER_DAY    # an intent seen more than a day ago is stale
ID_MAX = 2 ** 31 - 1       # 73: a thing id, a price or a promise's due tick past this is refused (bad_args), so
                           # no client puts a number into the log that a JavaScript reader can't hold exactly
ORPHAN_TICKS = 36          # a body still held on reopen is released this long after, unless an inhabitant claims it
PULL_MIN_S = 1.0           # E3: an inhabitant's act runs the next tick at least this long after the last one started
MAX_FRAME = 1 << 20        # client frames
BACKLOG_CHUNK = 500        # events per backlog message
SEND_QUEUE = 4096          # messages a slow client may fall behind before it is dropped
LIVE_CALL_S = 60.0         # 73 (Steering 2026-12-06): a live model call's whole wall time, 2 tries, drip included;
                           # about 3x the slowest successful call of the 62 and 67 playtests (6.2 s), floored at 60


def _atomic_write(path: str, text: str):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class LiveRunner:
    """One world in a run directory, stepped one tick at a time, with intents scheduled between ticks.
    Not thread-safe: submit(), step() and view() must not overlap."""

    def __init__(self, out: str, mind, seed: int = 1, agents: int = 25, order: str = "id",
                 snapshot_every: int = TICKS_PER_DAY, mind_kind: str | None = None, workers: int = 1,
                 talk: dict | None = None, things: dict | None = None, hold: bool = False, relay: bool = False,
                 voice: bool = False, contracts: bool = False, come: bool = False, propose: bool = False,
                 vows: bool = False, meet: bool = False, hearsay: bool = False, between: bool = False,
                 plans: bool = False, plans_mine: bool = False, plans_bring: bool = False, goods: dict | None = None,
                 free: bool = False, stride: int = 0, living: dict | None = None, cause: bool = False,
                 memory_days: bool = False, memory_today: bool = False, memory_records: bool = False):
        self.out = out
        self.mind = mind
        if os.path.exists(os.path.join(out, "events.jsonl")):
            self.run = persist.resume(out, mind, workers, snapshot_every=snapshot_every)
            self.reopened = True
        else:
            self.run = persist.start(out, seed, agents, mind, order, {}, workers, snapshot_every=snapshot_every,
                                     mind_kind=mind_kind, talk=talk, things=things, hold=hold, relay=relay,
                                     voice=voice, contracts=contracts, come=come, propose=propose, vows=vows,
                                     meet=meet, hearsay=hearsay, between=between, plans=plans,
                                     plans_mine=plans_mine, plans_bring=plans_bring, goods=goods, free=free,
                                     stride=stride, living=living, cause=cause, memory_days=memory_days,
                                     memory_today=memory_today, memory_records=memory_records)
            self.reopened = False
        self.sim = self.run.sim
        self.intents: dict[str, dict] = {}  # intent id -> {status, tick, slot, act, event | reason}
        self.side_path = os.path.join(out, "runner.jsonl")
        lines = []
        if os.path.exists(self.side_path):
            with open(self.side_path, "rb") as f:
                lines = f.read().split(b"\n")[:-1]  # a torn last line was never acted on
            with open(self.side_path, "r+b") as f:
                f.truncate(sum(len(l) + 1 for l in lines))
        self.say_wall: dict = {}  # listener id -> wall time of the player's last line to it (script-voice)
        self.side = open(self.side_path, "a")
        self.inhabitant: dict | None = None  # {"client", "agent"} while an inhabitant is connected
        # E4: an inhabitant's act that arrives while a tick runs joins that tick at its fixed point. The server
        # thread queues it here; the tick's thread takes it in _during, and send() hands back the early ack.
        self.late_q: list = []  # (msg, client, scope, send)
        self.late_lock, self.late_wake = threading.Lock(), threading.Event()
        # early(iid, ack, events): set by the Hub. An intent scheduled before the tick is acked at the fixed
        # point too, with its receipt, not at the tick's end (E4).
        self.early = None
        self.failed = False  # a tick raised: its state may be half-applied, so close() takes no snapshot of it
        self._tick_n0 = len(self.sim.events)  # where the coming tick's events start: those taken early, then its step's
        self._calls_logged = {id(c): len(c.calls) for c in self._clients()}  # F5: each client's calls written so far
        self._reconcile(lines)
        # An inhabitant's body still held on reopen (a crash, or a stop while it was connected) is released
        # ORPHAN_TICKS later unless an inhabitant says hello for it. A god-scope possession is left alone,
        # as it is on a god client's disconnect.
        (held, since), last = self._held_from(), self._last_inhabit
        orphan = held is not None and last is not None and last["kind"] == "inhabit" and last["agent"] == held
        self.orphan_at = since + ORPHAN_TICKS if orphan else None
        self._side("open", reopened=self.reopened, view_tick=self.sim.state["tick"], n_events=len(self.sim.events))

    # ------------------------------------------------------------------ sidecar
    def _clients(self) -> list:
        """The mind's clients whose calls the sidecar logs: the world's own first, then each routed one (roles)."""
        if hasattr(self.mind, "clients"):
            return self.mind.clients()
        return [self.mind] if getattr(self.mind, "calls", None) is not None else []

    def _log_calls(self, tick: int):
        """F5 (Steering 2026-12-02, after the Build 1 AI playtest): every mind call that has finished since the last
        record, flown ones included, as one `calls` line: kind, latency, tokens and, for a laned call, lane_wait_s."""
        out = []
        for i, c in enumerate(self._clients()):  # roles (Steering 2026-12-11 06:00Z): routed calls too, with their model
            done, n = self._calls_logged.get(id(c), 0), len(c.calls)
            out += [{**x, "model": c.model} for x in c.calls[done:n]] if i else c.calls[done:n]
            self._calls_logged[id(c)] = n
        if out:
            self._side("calls", tick=tick, calls=out, by_role=role_stats(out))

    def _side(self, kind: str, sync: bool = False, **data):
        wall = round(time.time(), 3)
        act = data.get("act") or {}
        if kind == "received" and act.get("action") == "say":  # script-voice: the click a held reply counts from
            self.say_wall[act.get("target")] = wall
        self.side.write(json.dumps({"wall": wall, "kind": kind, **data}, sort_keys=True) + "\n")
        self.side.flush()
        if sync:
            os.fsync(self.side.fileno())

    def _reconcile(self, lines: list[bytes]):
        """Rebuild intent outcomes from the sidecar, and finish what a kill interrupted: an intent the
        sidecar received but run.json doesn't schedule is scheduled now; one whose tick has run is applied."""
        self._last_inhabit = None  # the newest inhabit or leave record
        for line in lines:
            r = json.loads(line)
            if r["kind"] == "received":
                self.intents[r["id"]] = {"status": "pending", "tick": r["tick"], "slot": r["slot"], "act": r["act"],
                                         "client": r.get("client")}
            elif r["kind"] == "applied":
                self.intents[r["id"]].update(status="applied", event=r["event"])
            elif r["kind"] == "rejected":
                self.intents[r["id"]] = {"status": "rejected", "reason": r["reason"]}
            elif r["kind"] in ("inhabit", "leave"):
                self._last_inhabit = r
        now = self.sim.state["tick"]
        for iid, rec in self.intents.items():
            if rec["status"] == "rejected":
                continue
            acts = self.run.player.get(rec["tick"], [])
            if rec["slot"] == len(acts) and rec["tick"] >= now:
                self._schedule(rec)  # killed between the sidecar and run.json
            elif rec["slot"] >= len(acts) or acts[rec["slot"]] != rec["act"]:
                raise ValueError(f"{self.out}: run.json doesn't schedule intent {iid!r} where the sidecar says")
            if rec["tick"] < now:
                ev = self._player_events(rec["tick"])[rec["slot"]]
                if rec["status"] == "pending":
                    rec.update(status="applied", event=ev.id)
                    self._side("applied", id=iid, tick=rec["tick"], event=ev.id)
                elif ev.id != rec["event"]:
                    raise ValueError(f"{self.out}: intent {iid!r} was acked as event {rec['event']}, the log has {ev.id}")

    def _player_events(self, tick: int) -> list:
        return self._slot_events([e for e in self.sim.events if e.tick == tick], tick)

    def _slot_events(self, events, tick: int) -> list:
        """A tick's player events in run.json's slot order. The engine logs the tick's other actions first
        and its late acts (E4) at the fixed point, which run.json lists after them, so the orders agree."""
        player = [e for e in events if e.origin == "player"]
        acts = self.run.player.get(tick, [])
        if len(player) != len(acts) or [bool(e.data.get("late")) for e in player] != [bool(a.get("late")) for a in acts]:
            raise RuntimeError(f"tick {tick}: {len(player)} player events for {len(acts)} scheduled actions")
        return player

    def _schedule(self, rec: dict):
        self.run.player.setdefault(rec["tick"], []).append(rec["act"])
        cfg = persist.config(self.out)
        cfg["player"] = [[t, act] for t in sorted(self.run.player) for act in self.run.player[t]]
        _atomic_write(os.path.join(self.out, "run.json"), json.dumps(cfg, indent=1))

    # ------------------------------------------------------------------ intents
    def verbs(self) -> dict:
        n = len(self.sim.state["agents"])
        return {"fire": {"family": [0, len(self.sim.state["families"]) - 1]},
                "possess": {"agent": [0, n - 1]}, "release": {},
                "act": {"action": list(PLAYER_ACTIONS), "target": [0, n - 1],
                        "place": sorted(self.sim.map["places"]),  # place: go_to's, and only go_to's
                        "to": bounds(self.sim.map),  # to: walk's tile, within [x0, y0, x1, y1] (walk-1)
                        # give, want: an offer's two sides (deal-1), each {"food": n, "coin": n, "things": [ids]}
                        "give": ["food", "coin", "things"], "want": ["food", "coin", "things"],
                        # good: the good a buy_at_stall or sell_at_stall names (economy-1 step 3a), in a world
                        # whose goods have a stall
                        **({"good": sorted(self.sim.state["goods_stall"])} if "goods_stall" in self.sim.state else {}),
                        # source: the source a work_at names (make-work-real), in a world whose goods have the work key
                        **({"source": [0, len(self.sim.state["sources"]["list"]) - 1]} if "sources" in self.sim.state else {}),
                        # later: an offer's promise (contract-1), in a world that holds them: what each side hands
                        # over by `due`, a tick at one of the day's slots; counts of food and coin only
                        **({"later": {"give": ["food", "coin"], "want": ["food", "coin"],
                                      "due": {str(k): v for k, v in sorted(SLOTS.items())}}}
                           if "contracts" in self.sim.state.get("stakes", {}) else {})}}

    def pulls(self, m: dict) -> bool:
        """Whether an inhabitant's act pulls the next tick forward. Every act does but a walk (time-1a): a
        walk is applied the moment it arrives and answered with the body's new view (take_due), so it waits
        for no tick, wherever it lands. A held key, or a wiggle across a place's edge, doesn't speed the
        world. From time-1b the other acts are answered at once too; they still pull, since what they start
        (a trip, a villager's answer, a line said) shows in the next tick. That is pacing, not a rule."""
        args = m.get("args") if isinstance(m.get("args"), dict) else {}
        return args.get("action") not in WALK_ACTS + HAIL_ACTS  # reach-1: nor a hail, which starts nothing a tick shows

    def _held_agent(self) -> int | None:
        return self._held_from()[0]

    def _held_from(self) -> tuple[int | None, int]:
        """The body possessed once every action already scheduled applies, and the tick that state takes
        effect. Scheduled actions can lie past the view: a crash reopen re-runs ticks whose actions run.json
        already holds. Possession changes only through player actions, which all pass through here, so this
        is exact."""
        now = self.sim.state["tick"]
        held, since = self.sim.state.get("player", {}).get("agent"), now
        for t in sorted(t for t in self.run.player if t >= now):
            for act in self.run.player[t]:
                if act["kind"] in ("possess", "release"):
                    held, since = (act["agent"] if act["kind"] == "possess" else None), t + 1
        return held, since

    def _held(self) -> bool:
        return self._held_agent() is not None

    def _internal(self, act: dict) -> None:
        """A player action the runner itself sends (an inhabitant's possess or release, an orphan's release),
        through the same durable path as a client's intent. Its id starts with "~", which clients can't use."""
        tick = self.sim.state["tick"]
        iid = f"~{act['kind']}-{tick}-{len(self.run.player.get(tick, []))}"
        rec = {"status": "pending", "tick": tick, "slot": len(self.run.player.get(tick, [])), "act": act}
        self._side("received", sync=True, id=iid, client="runner", tick=tick, slot=rec["slot"], act=act,
                   seen_tick=tick)
        self.intents[iid] = rec
        self._schedule(rec)

    def inhabit(self, agent, client: str) -> str | None:
        """An inhabitant's hello for `agent`: possess it, or claim it if a reopened world still holds it.
        Returns why not, or None."""
        if not _is_int(agent) or not 0 <= agent < len(self.sim.state["agents"]):
            return "bad_agent"
        held = self._held_agent()
        if self.inhabitant is not None or (held is not None and (held != agent or self.orphan_at is None)):
            return "body_taken"
        self._side("inhabit", sync=True, client=client, agent=agent, claimed=held is not None)  # before the possess
        if held is None:
            self._internal({"kind": "possess", "agent": agent})
        self.orphan_at = None
        self.inhabitant = {"client": client, "agent": agent}
        return None

    def leave(self, client: str):
        """An inhabitant disconnected: release its body, and the mind's own deliberations resume."""
        if self.inhabitant is None or self.inhabitant["client"] != client:
            return
        agent, self.inhabitant = self.inhabitant["agent"], None
        if self._held_agent() == agent:
            self._internal({"kind": "release"})
        self._side("leave", client=client, agent=agent)

    def _check(self, msg: dict, scope: str) -> tuple[dict | None, str | None]:
        """The engine action for an intent, or why it is refused. This checks shape and the one piece of
        state the runner owns (who is possessed); whether the action works is the engine's call when it
        applies (L2), with a receipt."""
        now = self.sim.state["tick"]
        seen = msg.get("seen_tick")
        verb = msg.get("verb")
        if not isinstance(verb, str) or verb not in self.verbs():
            return None, "unknown_verb"
        if scope == "inhabitant" and verb != "act":
            return None, "scope"  # divine verbs and the body's own possession are not an inhabitant's
        args = msg.get("args")
        n = len(self.sim.state["agents"])
        if not isinstance(args, dict):
            return None, "bad_args"
        if verb == "fire":
            ok = set(args) == {"family"} and _is_int(args["family"]) and 0 <= args["family"] < len(self.sim.state["families"])
            act = {"kind": "fire", "family": args.get("family")}
        elif verb == "possess":
            ok = set(args) == {"agent"} and _is_int(args["agent"]) and 0 <= args["agent"] < n
            act = {"kind": "possess", "agent": args.get("agent")}
        elif verb == "release":
            ok, act = args == {}, {"kind": "release"}
        else:
            t, place, text = args.get("target"), args.get("place"), args.get("text")
            go, say = args.get("action") in GO_ACTS, args.get("action") in SAY_ACTS
            walk, to = args.get("action") in WALK_ACTS, args.get("to")  # walk-1: a tile, and nothing else
            move, price = args.get("move"), args.get("price")  # talk-1: the chip on a say, and a buy's shown price
            thing = args.get("thing")  # things-1: the thing a take, drop, use or hand names, by its id
            give, want = args.get("give"), args.get("want")  # deal-1: the two sides of an offer
            offer = args.get("action") in OFFER_ACTS
            later = args.get("later")  # contract-1: the promise in an offer, only in a world that holds them
            good = args.get("good")  # economy-1 step 3a: the good an act at the goods stall names, by its id
            source = args.get("source")  # make-work-real: the source a work_at names, by its id
            by_name = args.get("action") in BUY_ACTS \
                and "split" in self.sim.state.get("stakes", {}).get("goods", {})  # step 3b: a buy from a maker of two goods may name which
            ok = set(args) <= {"action", "target", "place", "text", "move", "price", "to", "thing", "give", "want",
                               "later", "good", "source"} \
                and (source is not None) == (args.get("action") in WORK_ACTS) \
                and (source is None or t is None and type(source) is int and 0 <= source <= ID_MAX) \
                and (good is not None) == (args.get("action") in STALL_ACTS or good is not None and by_name) \
                and (good is None or (t is None) != by_name and isinstance(good, str)
                     and good in self.sim.state.get("stakes", {}).get("goods", {}).get("items", {})) \
                and (give is not None or want is not None) == offer \
                and (later is None or offer and "contracts" in self.sim.state.get("stakes", {})
                     and later_ok(later, TICKS_PER_DAY) and later["due"] <= ID_MAX) \
                and (not offer or t is not None and offer_side_ok(give, self.sim._counts()[2:])
                     and offer_side_ok(want, self.sim._counts()[2:])
                     and all(i <= ID_MAX for side in (give, want) for i in side.get("things", ()))
                     and not (offer_empty(give) and offer_empty(want) and later is None)) \
                and (thing is not None) == (args.get("action") in THING_ACTS) \
                and (thing is None or _is_int(thing) and 0 <= thing <= ID_MAX and (t is not None) == (args["action"] in HAND_ACTS)) \
                and isinstance(args.get("action"), str) \
                and (to is not None) == walk and (not walk or (t is None and on_map(self.sim.map, to))) \
                and ((move is None and price is None) or say and isinstance(move, str) and move in TALK_MOVES
                     and (move == "wants_to_buy_food") == (price is not None)
                     and (price is None or _is_int(price) and 0 <= price <= ID_MAX)) \
                and (text is not None) == say and (not say or (_is_int(t) and isinstance(text, str)
                                                             and 0 < len(text) <= SAY_MAX and text.strip() != ""
                                                             and text.isprintable())) \
                and args["action"] in PLAYER_ACTIONS and (t is None or (_is_int(t) and 0 <= t < n)) \
                and (args["action"] not in HAIL_ACTS or t is not None) \
                and (place is None) != go and (not go or (t is None and isinstance(place, str)
                                                          and place in self.sim.map["places"]))
            act = {"kind": "act", "action": args.get("action")} if t is None else \
                {"kind": "act", "action": args.get("action"), "target": t}
            if go:
                act["place"] = place
            if walk and ok:
                act["to"] = list(to)
            if say:
                act["text"] = text
            if thing is not None:
                act["thing"] = thing
            if good is not None:
                act["good"] = good
            if source is not None:
                act["source"] = source
            if offer and ok:
                act["give"], act["want"] = give, want
                if later is not None:
                    act["later"] = later
            if move is not None:
                act["move"] = move
                if price is not None:
                    act["price"] = price
        if not ok:
            return None, "bad_args"
        if not _is_int(seen) or not 0 <= seen <= now:
            return None, "bad_seen_tick"
        if now - seen > MAX_LAG:
            return None, "stale"
        if scope == "god" and verb != "fire" and self.inhabitant is not None:
            return None, "inhabited"  # the body is an inhabitant's: god scope keeps fire only
        if scope == "inhabitant" and (self.inhabitant is None or self._held_agent() != self.inhabitant["agent"]):
            return None, "no_body"
        held = self._held()
        if verb == "possess" and held:
            return None, "body_taken"  # release first: one action, one player event (see step)
        if verb in ("act", "release") and not held:
            return None, "no_body"
        return act, None

    def _stamped(self, act: dict, tick: int, f: int | None, w: int | None = None) -> dict:
        """time-1a (B2.1): the act with its time inside `tick`, f in SUBths, which only the runner sets. Acts
        apply in order of t, so it is never earlier than the act scheduled before it (a change of pace
        between two acts could say otherwise). Left out at 0. `f` None: no clock (a direct caller), no stamp.
        stride-1: in a world whose hold stake holds `stride`, a walk also carries `w`, the real time it arrived
        (the Hub's clock, in milliseconds; None: no clock, no stamp), which bounds how far it goes."""
        if act["kind"] == "act" and act["action"] in WALK_ACTS and w is not None and self.sim._stride():
            act = {**act, "w": max(0, int(w))}
        if act["kind"] != "act" or f is None:
            return act
        ahead = [a for a in self.run.player.get(tick, []) if a["kind"] == "act"]
        f = max([min(max(int(f), 0), SUB - 1)] + [a.get("f", 0) for a in ahead])
        if act_cost(act["action"]):
            # time-1b: an act that arrives while the body is still held by the one before it lands the moment
            # the body is free, if that is inside this tick (the wait is a sim-minute at most); the engine
            # refuses one stamped earlier as "busy". Acts scheduled and not yet taken hold it too.
            free = max([self.sim.state.get("player", {}).get("busy", 0) - tick * SUB]
                       + [a.get("f", 0) + act_cost(a["action"]) for a in ahead if act_cost(a["action"])])
            f = min(max(f, free), SUB - 1)
        return {**act, "f": f} if f else act

    def submit(self, msg: dict, client: str = "local", scope: str = "god", f: int | None = None,
               w: int | None = None) -> dict | None:
        """Take an intent. Returns its ack now if it is refused or already decided, or None if it will be
        applied by the next step() (which returns its ack once its event is durable), or sooner by take_due().
        `f`: how far into the coming tick it arrived, in SUBths (the Hub's clock; 0 for a paused world; None
        for a caller with no clock, whose act is left unstamped). `w`: the real time it arrived, in
        milliseconds (stride-1; a walk's, in a world that holds `stride`)."""
        iid = msg.get("id")
        if not isinstance(iid, str) or not 1 <= len(iid) <= 64 or iid.startswith("~"):
            return self._ack(iid if isinstance(iid, str) else None, {"status": "rejected", "reason": "bad_id"})
        if iid in self.intents:
            rec = self.intents[iid]
            return None if rec["status"] == "pending" else self._ack(iid, rec)
        act, reason = self._check(msg, scope)
        if reason:
            rec = self.intents[iid] = {"status": "rejected", "reason": reason}
            self._side("rejected", id=iid, client=client, reason=reason, msg=_clip(msg))
            return self._ack(iid, rec)
        tick = self.sim.state["tick"]
        act = self._stamped(act, tick, f, w)
        rec = {"status": "pending", "tick": tick, "slot": len(self.run.player.get(tick, [])), "act": act,
               "client": client}
        self._side("received", sync=True, id=iid, client=client, tick=tick, slot=rec["slot"], act=act,
                   seen_tick=msg["seen_tick"])
        self.intents[iid] = rec
        self._schedule(rec)
        return None

    def take_due(self) -> list:
        """time-1a (B2.2): between ticks, hand the engine every action scheduled for the coming tick that it
        hasn't had yet (Sim.take), in slot order, so each is recorded as it arrives, a walk moves the body at
        once and (time-1b) every act but a line said lands at once. Those are settled by that: each is acked
        here, its `received` record durable before, and since its outcome depends only on the actions before
        it, a resume re-runs it to the same event (step() checks). Returns (intent id, ack, the events the
        inhabitant sees of it, the inhabitant's new view) for each act settled; the last two are empty and
        None for one that isn't the inhabitant's. A line said, and anything that isn't an act, waits for its
        tick as before. Without this call the step applies them all, to the same log."""
        sim, tick = self.sim, self.sim.state["tick"]
        acts = self.run.player.get(tick, [])
        had = len(sim._taken) if sim._window == tick else 0
        if had >= sum(1 for a in acts if not a.get("late")):
            return []
        by_slot = {rec["slot"]: iid for iid, rec in self.intents.items() if rec.get("tick") == tick}
        out, n = [], 0
        for slot, act in enumerate(acts):
            if act.get("late"):  # recorded at the fixed point of an earlier run of this tick: the step applies it there
                continue
            n += 1
            if n <= had:
                continue
            n0 = len(sim.events)
            eid = sim.take(act)
            iid = by_slot.get(slot)
            if iid is None or act["kind"] != "act" or act["action"] in SAY_ACTS:
                continue
            rec = self.intents[iid]
            if rec["status"] == "applied":  # acked before a crash: the re-run must make the same event
                if rec["event"] != eid:
                    raise RuntimeError(f"tick {tick}: intent {iid!r} was acked as event {rec['event']}, "
                                       f"the re-run made {eid}")
                continue
            rec.update(status="applied", event=eid)
            self._side("applied", id=iid, tick=tick, event=eid, early=True)
            mine = self.inhabitant is not None and rec.get("client") == self.inhabitant["client"]
            aid = self.inhabitant["agent"] if mine else None
            out.append((iid, self._ack(iid, rec), self._seen(sim.events[n0:], aid),
                        inhabitant.view(sim, aid) if mine else None))
        return out

    def queue_late(self, m: dict, client: str, scope: str, send, f: int | None = None, w: int | None = None):
        """From the server thread while a tick runs (E4): an inhabitant's act for that tick's fixed point.
        `send(ack, events, view)` is called from the tick's thread with its ack, the events it made and, for a
        walk, the body's new view; or with (None, [], None) if it waits for the next tick, which it joins at
        `f` (how far into that tick's window it arrived) and whose step() returns its ack as usual. `w`: the
        real time it arrived (stride-1), as submit's."""
        with self.late_lock:
            self.late_q.append((m, client, scope, send, f, w))
        self.late_wake.set()

    def leftover_late(self) -> list:
        """Late acts queued after the tick's fixed point had closed: the Hub submits them for the next tick."""
        with self.late_lock:
            batch, self.late_q = self.late_q, []
        return batch

    def _during(self, sim, done):
        """The tick's fixed point, while the minds' calls are out: take late acts until the calls are back
        and none is queued. Runs in the tick's thread, the only one touching the world."""
        self._ack_scheduled(sim)
        while True:
            with self.late_lock:
                batch, self.late_q = self.late_q, []
                self.late_wake.clear()
            for m, client, scope, send, f, w in batch:
                send(*self._take_late(m, client, scope, f, w))
            if not batch and done():
                with self.late_lock:
                    if not self.late_q:
                        return
                continue
            if not batch:
                self.late_wake.wait(0.01)

    def _seen(self, events, aid) -> list[dict]:
        """Of `events` (this tick's, so far), what the inhabitant `aid` gets, as its tick message would."""
        if aid is None:
            return []
        here, tick = set(inhabitant.sight_ids(self.sim, aid)), self.sim.state["tick"]
        near = set(inhabitant.near_ids(self.sim, aid))  # reach-1: words and doings need its place or reach
        return [inhabitant.scrub(e, aid, self.sim.events, near) for e in event_dicts(events)
                if inhabitant.witnessed(e, aid, here, tick, near)]

    def _ack_scheduled(self, sim):
        """At the fixed point, the tick's intents scheduled before it began have applied: ack them now, with
        what they made so far, instead of after the minds' calls (E4). Only with a Hub listening."""
        if self.early is None or self.inhabitant is None:
            return
        tick, me = sim.state["tick"], self.inhabitant["client"]
        due = sorted((rec["slot"], iid) for iid, rec in self.intents.items()  # the inhabitant's acts only
                     if rec["status"] == "pending" and rec["tick"] == tick and rec.get("client") == me
                     and rec["act"]["kind"] == "act")
        if not due:
            return
        evs = sim.events[self._tick_n0:]
        player = [e for e in evs if e.origin == "player"]
        aid = self.inhabitant["agent"] if self.inhabitant else None
        for slot, iid in due:
            if slot >= len(player):  # a late one, recorded in an earlier run of this tick: applies at _play
                continue
            rec = self.intents[iid]
            rec.update(status="applied", event=player[slot].id)
            self._side("applied", id=iid, tick=tick, event=player[slot].id, early=True)
            mine = [e for e in evs if e.id == player[slot].id or (e.parents and e.parents[0] == player[slot].id)]
            self.early(iid, self._ack(iid, rec), self._seen(mine, aid))

    def _take_late(self, m: dict, client: str, scope: str, f: int | None = None,
                   w: int | None = None) -> tuple[dict | None, list, dict | None]:
        """submit(), at the fixed point: the act applies now if it can (Sim.takes_late), its `received`
        record durable first. Its outcome depends only on what came before the fixed point, so a resume
        re-runs it to the same event (Steering, 10:09Z). One that can't join waits for the next tick, at `f`.
        One that joins is stamped at the running tick's last sim-second (time-1a, B2.1): the tick's sim-time
        stands still while it computes. A walk also returns the body's new view."""
        sim, tick = self.sim, self.sim.state["tick"]
        iid = m.get("id")
        if not isinstance(iid, str) or not 1 <= len(iid) <= 64 or iid.startswith("~"):
            return self._ack(iid if isinstance(iid, str) else None, {"status": "rejected", "reason": "bad_id"}), [], None
        if iid in self.intents:
            rec = self.intents[iid]
            return (None if rec["status"] == "pending" else self._ack(iid, rec)), [], None
        act, reason = self._check(m, scope)
        if reason:
            rec = self.intents[iid] = {"status": "rejected", "reason": reason}
            self._side("rejected", id=iid, client=client, reason=reason, msg=_clip(m))
            return self._ack(iid, rec), [], None
        late = act["kind"] == "act" and sim.takes_late({**act, "f": SUB - 1})
        at = tick if late else tick + 1
        act = self._stamped(act, at, SUB - 1 if late else f, w)
        if late:
            act = {**act, "late": True}
        rec = {"status": "pending", "tick": at, "slot": len(self.run.player.get(at, [])), "act": act, "client": client}
        self._side("received", sync=True, id=iid, client=client, tick=at, slot=rec["slot"], act=act,
                   seen_tick=m["seen_tick"], late=late)
        self.intents[iid] = rec
        self._schedule(rec)
        if not late:
            return None, [], None
        n0 = len(sim.events)
        eid = sim.late_act(act)
        rec.update(status="applied", event=eid)
        self._side("applied", id=iid, tick=tick, event=eid, early=True)
        aid = self.inhabitant["agent"] if self.inhabitant else None
        view = inhabitant.view(sim, aid) if aid is not None else None
        return self._ack(iid, rec), self._seen(sim.events[n0:], aid), view

    @staticmethod
    def _ack(iid, rec: dict) -> dict:
        out = msg("ack", id=iid, status=rec["status"])
        if rec["status"] == "applied":
            out.update(tick=rec["tick"], event=rec["event"])
        else:
            out["reason"] = rec["reason"]
        return out

    # ------------------------------------------------------------------ stepping
    def step(self) -> tuple[int, list, list[dict]]:
        """Run one tick. Returns (the tick that ran, its events, acks for the intents it applied)."""
        sim, tick = self.sim, self.sim.state["tick"]
        if self.orphan_at is not None and tick >= self.orphan_at:
            self.orphan_at = None
            if self.inhabitant is None and self._held():
                self._internal({"kind": "release"})  # reopened with a body held and nobody came back for it
        n0, c0, t0 = self._tick_n0, {id(c): len(c.calls) for c in self._clients()}, time.time()  # from what was taken early
        try:
            self.run.advance(tick + 1, during=self._during)
        except BaseException:
            self.failed = True
            raise
        events = sim.events[n0:]
        self._tick_n0 = len(sim.events)
        lat = [x["latency_s"] for c in self._clients() for x in c.calls[c0.get(id(c), 0):]]
        self._side("step", tick=tick, wall_s=round(time.time() - t0, 3), calls=len(lat),
                   lat_max_s=max(lat, default=0), lat_sum_s=round(sum(lat), 3))
        self._log_calls(tick)
        due = sorted((rec["slot"], iid) for iid, rec in self.intents.items()
                     if rec["status"] == "pending" and rec["tick"] == tick)
        acks = []
        early = [(rec["slot"], iid) for iid, rec in self.intents.items()
                 if rec["status"] == "applied" and rec["tick"] == tick and "slot" in rec]
        if early:  # acked at the fixed point: a re-run of this tick (resume) must make the same event
            player = self._slot_events(events, tick)
            for slot, iid in early:
                if player[slot].id != self.intents[iid]["event"]:
                    raise RuntimeError(f"tick {tick}: intent {iid!r} was acked as event "
                                       f"{self.intents[iid]['event']}, the re-run made {player[slot].id}")
        if due:
            os.fsync(self.run.log.fileno())  # acked only once durable
            player = self._slot_events(events, tick)
            for slot, iid in due:
                rec = self.intents[iid]
                rec.update(status="applied", event=player[slot].id)
                self._side("applied", id=iid, tick=tick, event=player[slot].id)
                acks.append(self._ack(iid, rec))
        return tick, events, acks

    def finish(self):
        """End the recording here (an end event). A live world normally stays open: use close()."""
        self.run.finish()
        self._log_calls(self.sim.state["tick"])
        self.side.close()

    def close(self):
        """Stop serving; the world stays open. A snapshot at the current tick lets reopen continue right here
        instead of taking resume's crash path, which re-runs the last recorded tick."""
        if not self.failed and not os.path.exists(self.run._snap_path(self.sim.state["tick"])) and \
                len(self.sim.events) == self.run.hashed:
            self.run._snapshot()  # not over actions taken early (time-1a): they aren't in the log before their tick
        os.fsync(self.run.log.fileno())
        self.run.log.close()
        self._log_calls(self.sim.state["tick"])
        self._side("close", view_tick=self.sim.state["tick"])
        self.side.close()

    # ------------------------------------------------------------------ what clients see
    def view(self) -> dict:
        """Every villager at the current view tick, with the engine's own position."""
        sim, tick = self.sim, self.sim.state["tick"]
        agents = []
        for a in sim.state["agents"]:
            r = a["route"]
            pos = sim.tile(a)  # space-1: its slot at a place, a point on its walk, or the tile the player walked it to
            agents.append({"id": a["id"], "place": a["place"], "activity": a["activity"], "asleep": a["asleep"],
                           "pos": list(pos), "route": None if r is None else
                           {"from": r["from"], "to": r["to"], "depart": r["depart"], "arrive": r["arrive"]}})
        return {"tick": tick, "agents": agents}

    def inhabitant_tick(self, tick: int, events: list[dict], aid: int) -> dict:
        """A tick as an inhabitant gets it: the events it witnessed and its own whitelisted view."""
        here, near = set(inhabitant.sight_ids(self.sim, aid)), set(inhabitant.near_ids(self.sim, aid))
        return msg("tick", tick=tick, events=[inhabitant.scrub(e, aid, self.sim.events, near) for e in events
                                              if inhabitant.witnessed(e, aid, here, tick, near)],
                   view=inhabitant.view(self.sim, aid))

    def welcome(self, scope: str, paused: bool, tps: float) -> dict:
        if scope == "inhabitant":
            aid = self.inhabitant["agent"]
            return msg("welcome", scope=scope, view_tick=self.sim.state["tick"], paused=paused, tps=tps,
                       verbs={"act": self.verbs()["act"]}, world=inhabitant.welcome_world(self.sim, aid),
                       # text-1: for the say box. typed-acts: and, where it is so, that a typed yes or no (`answers`)
                       # or a typed gift (`hands`) is read as the act; absent in any other world
                       talk={k: v for k, v in self.sim._talk_params().items()
                             if k in ("consent", "typed") or (k in ("answers", "hands") and v)},
                       view=inhabitant.view(self.sim, aid))
        g = self.sim.events[0].data
        return msg("welcome", scope=scope, view_tick=self.sim.state["tick"], n_events=len(self.sim.events),
                   paused=paused, tps=tps, verbs=self.verbs(),
                   world={"seed": g["seed"], "order": g["order"], "map": g["map"], "population": g["population"],
                          "ticks_per_day": TICKS_PER_DAY})


def msg(type_: str, **fields) -> dict:
    return {"type": type_, "protocol": PROTOCOL, "engine": ENGINE_VERSION, **fields}


def event_dicts(events) -> list[dict]:
    return [json.loads(e.to_json()) for e in events]


def _clip(m: dict) -> str:
    return json.dumps(m, sort_keys=True)[:300]


# ---------------------------------------------------------------------- WebSocket (RFC 6455, server side)
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WSError(Exception):
    pass


def frame(op: int, payload: bytes) -> bytes:
    n = len(payload)
    if n < 126:
        head = struct.pack(">BB", 0x80 | op, n)
    elif n < 1 << 16:
        head = struct.pack(">BBH", 0x80 | op, 126, n)
    else:
        head = struct.pack(">BBQ", 0x80 | op, 127, n)
    return head + payload


def _unmask(data: bytes, mask: bytes) -> bytes:
    n = len(data)
    m = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big")


async def handshake(reader, writer) -> bool:
    try:
        req = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        return False  # ConnectionError: a client that resets before its request is done
    lines = req.decode("latin-1").split("\r\n")
    headers = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:] if l)}
    key = headers.get("sec-websocket-key")
    if not lines[0].startswith("GET ") or "websocket" not in headers.get("upgrade", "").lower() or not key:
        writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        return False
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    return True


async def read_message(reader, send) -> str | None:
    """The next text message, or None when the client closes. Answers pings through `send`."""
    parts, opcode = [], None
    while True:
        b1, b2 = await reader.readexactly(2)
        fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
        if b1 & 0x70 or not b2 & 0x80:
            raise WSError("reserved bits set or unmasked client frame")
        if n == 126:
            (n,) = struct.unpack(">H", await reader.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack(">Q", await reader.readexactly(8))
        if op >= 8 and (not fin or n > 125):
            raise WSError("bad control frame")
        if n + sum(map(len, parts)) > MAX_FRAME:
            raise WSError("message too large")
        mask = await reader.readexactly(4)
        data = _unmask(await reader.readexactly(n), mask)
        if op == 8:
            return None  # Conn.close() answers it
        if op == 9:
            send(frame(10, data))
            continue
        if op == 10:
            continue
        if op in (1, 2):
            if opcode is not None:
                raise WSError("new message inside a fragmented one")
            opcode = op
        elif op != 0 or opcode is None:
            raise WSError(f"unexpected opcode {op}")
        parts.append(data)
        if fin:
            if opcode != 1:
                raise WSError("binary messages are not part of the protocol")
            try:
                return b"".join(parts).decode("utf-8")
            except UnicodeDecodeError as e:
                raise WSError("text frame is not UTF-8") from e


def keepalive(sock, idle: int = 30, interval: int = 10, count: int = 3, unacked_ms: int = 60_000) -> None:
    """73 (Steering 2026-12-06): a player whose connection dies without a FIN (Wi-Fi gone, lid shut) held the body
    until the kernel gave up, about 15 min. With TCP keepalive on an idle socket, and TCP_USER_TIMEOUT on one with
    ticks still unacknowledged, the socket errors within about a minute, the read loop ends and the body is let go.
    Options a platform lacks are skipped. Through a proxy this watches the proxy's connection, not the player's."""
    import socket
    if sock is None:
        return
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for name, v in (("TCP_KEEPIDLE", idle), ("TCP_KEEPINTVL", interval), ("TCP_KEEPCNT", count),
                        ("TCP_USER_TIMEOUT", unacked_ms)):
            if hasattr(socket, name):
                sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), v)
        if not hasattr(socket, "TCP_KEEPIDLE") and hasattr(socket, "TCP_KEEPALIVE"):  # macOS names the idle time so
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPALIVE, idle)
    except OSError:
        pass  # a socket that refuses an option still plays; it only falls back to the kernel's defaults


class Conn:
    """One client: its scope once it has said hello, and a send queue drained by its own task."""
    count = 0

    def __init__(self, writer):
        Conn.count += 1
        self.name = f"c{Conn.count}"
        self.writer, self.queue = writer, asyncio.Queue()
        self.scope, self.ready, self.closed, self.agent = None, False, False, None
        self.task = asyncio.ensure_future(self._pump())

    def send_raw(self, data: bytes):
        if self.closed:
            return
        if self.queue.qsize() >= SEND_QUEUE:
            self.close()
            return
        self.queue.put_nowait(data)

    def send(self, m: dict | str):
        self.send_raw(frame(1, (m if isinstance(m, str) else json.dumps(m)).encode()))

    def close(self, error: str | None = None):
        if error and not self.closed:
            self.queue.put_nowait(frame(1, json.dumps(msg("error", reason=error)).encode()))
        if not self.closed:  # the close frame repeats the reason (code 4000): some clients drop data at close
            self.queue.put_nowait(frame(8, struct.pack(">H", 4000) + error.encode()[:120] if error else struct.pack(">H", 1000)))
        self.closed = True
        self.queue.put_nowait(None)

    async def _pump(self):
        try:
            while (data := await self.queue.get()) is not None:
                self.writer.write(data)
                await self.writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            self.closed = True
            self.writer.close()


class Hub:
    """Paces the runner and fans out to clients. Everything that touches the runner happens between ticks,
    in the tick loop; a tick itself runs in a worker thread so the server keeps reading while it does."""

    def __init__(self, runner: LiveRunner, tps: float = 1.0, paused: bool = False, token: str | None = None,
                 pull_min: float | None = PULL_MIN_S, narrator=None):
        self.runner, self.tps, self.paused, self.token = runner, tps, paused, token
        # E3 (plan/readable-world-spec.md): an inhabitant's act pulls the next tick forward, at least
        # pull_min seconds after the last one started, instead of waiting out the pace. None: never.
        self.pull_min, self.pull = pull_min, False
        self.pull_why = None  # "reply": the pull is for the answer to the player's line (pt8)
        self.reply_hold = None  # script-voice: a ReplyHold, so the script's answers come as late as a mind's
        # E2 (plan/readable-world-spec.md): words for what the inhabitant sees, written after each tick into
        # narration.jsonl and sent as `heard`. Never part of the world: the log and replay don't see them.
        self.narrator = narrator
        self.narr = open(os.path.join(runner.out, "narration.jsonl"), "a") if narrator is not None else None
        self.narr_slots = asyncio.Semaphore(8)
        # Narrations run on threads of their own: asyncio.to_thread's default pool has min(32, CPUs + 4) threads, 8 on
        # a 4-CPU host, so eight narrations waiting on a slow narrator server held every thread runner.step needs.
        self.narr_pool = ThreadPoolExecutor(8, thread_name_prefix="narrate")
        self.narr_tasks: set = set()  # held, so a pending narration isn't collected (review of #61)
        self.recent = narrate.Recent()  # each villager's own events of the last day: the words' topics (E2c)
        self.conns: set[Conn] = set()
        self.inbox: list[tuple[Conn, dict]] = []
        self.wake = asyncio.Event()
        self.waiters: dict[str, Conn] = {}
        self.step_once, self.stopping = False, False
        self.stepping = False  # a tick is running in its thread: an inhabitant's act joins it (E4)
        self.loop = None
        self.last = None  # when the last tick started (the loop's clock); None on start and on leaving pause
        self.early: dict = {}  # conn -> ids of events it got early this tick, left out of its tick message
        runner.early = self._early_scheduled

    async def handle(self, reader, writer):
        if not await handshake(reader, writer):
            self.runner._side("refused", reason="handshake")  # pt10: a join that never arrived left no trace
            writer.close()
            return
        keepalive(writer.get_extra_info("socket"))
        conn = Conn(writer)
        self.conns.add(conn)
        try:
            while (text := await read_message(reader, conn.send_raw)) is not None:
                try:
                    m = json.loads(text)
                    if not isinstance(m, dict) or not isinstance(m.get("type"), str):
                        raise ValueError
                except (ValueError, RecursionError):
                    m = None
                if conn.scope is None:
                    err = _hello_error(m) or (self.token is not None and not (isinstance(m.get("token"), str) and
                        hmac.compare_digest(m["token"].encode("utf-8", "surrogatepass"), self.token.encode())) and "bad_token")
                    if err:
                        m = m or {}
                        self.runner._side("refused", reason=err, client=conn.name,  # clipped: unauthenticated input
                                          **{k: repr(m.get(k))[:40] for k in ("scope", "agent", "protocol")})
                        conn.close(err)
                        break
                    conn.scope = m.get("scope", "god")
                elif m is None or m.get("type") not in ("intent", "control"):
                    conn.send(msg("ack", id=None, status="rejected", reason="bad_message"))
                    continue
                elif self.stepping and conn.scope == "inhabitant" and conn.ready and m["type"] == "intent" \
                        and m.get("verb") == "act":
                    self._late(conn, m)
                    continue
                self.inbox.append((conn, m))
                self.wake.set()
        except (WSError, asyncio.IncompleteReadError, ConnectionError, OSError) as e:
            conn.close(f"bad_frame: {e}" if isinstance(e, WSError) else None)
        finally:
            conn.close()
            self.conns.discard(conn)
            if conn.scope == "inhabitant":  # its body is released between ticks, like any intent
                self.inbox.append((conn, {"type": "leave"}))
                self.wake.set()

    def _late(self, conn: "Conn", m: dict):
        """E4: an inhabitant's act while a tick runs goes to that tick's fixed point, and its ack and receipt
        come back as soon as it applies, before the minds' calls return."""
        loop = asyncio.get_running_loop()
        if isinstance(m.get("id"), str):
            self.waiters[m["id"]] = conn  # if it waits for the next tick, that step's acks answer it

        def send(ack, evs, view):
            loop.call_soon_threadsafe(self._early_ack, conn, ack, evs, m, view)
        self.runner.queue_late(m, conn.name, conn.scope, send, self.stamp(), self.clock())

    @staticmethod
    def clock() -> int:
        """stride-1: the real time an act arrived, in milliseconds, which the runner records on a walk (`w`) in
        a world whose hold stake holds `stride`. The world's pace and a tick's computing don't touch it."""
        return int(time.time() * 1000)

    def stamp(self) -> int:
        """time-1a (B2.1): f for an act arriving now, in SUBths of a tick: the real time since the last tick
        started over the pace, clamped below 1 (Steering 2026-11-23 19:03Z). An act for the coming tick
        arrives while the last one computes or in the wait after it, so f starts at the compute time over the
        pace. 0 in a paused world, and before the first tick."""
        if self.paused or self.last is None or self.loop is None:
            return 0
        return max(0, min(int((self.loop.time() - self.last) * self.tps * SUB), SUB - 1))

    def _early_scheduled(self, iid: str, ack: dict, evs: list):
        """From the tick's thread: an intent scheduled before the tick applied at its fixed point."""
        loop = self.loop
        conn = self.waiters.get(iid)
        if conn is not None and loop is not None:
            loop.call_soon_threadsafe(self._early_ack, conn, ack, evs)

    def _early_ack(self, conn: "Conn", ack, evs: list, m: dict | None = None, view: dict | None = None):
        if ack is None:  # it waits for the next tick: pull that one forward (never for a walk)
            self.pull = self.pull or m is None or self.runner.pulls(m)
            return
        if ack.get("id") is not None:
            self.waiters.pop(ack["id"], None)
        if conn not in self.conns:
            return
        if (evs or view is not None) and conn.scope == "inhabitant":
            tick = evs[0]["tick"] if evs else view["tick"]
            conn.send(msg("early", tick=tick, events=evs, **({} if view is None else {"view": view})))
            self.early.setdefault(conn, set()).update(e["id"] for e in evs)
        conn.send(ack)

    def _took(self):
        """time-1a: between ticks, what has arrived is recorded now, and a walk moves the body and is
        answered now, with its `moved` event and the body's new view ahead of its ack."""
        for iid, ack, evs, view in self.runner.take_due():
            conn = self.waiters.get(iid)
            if conn is not None:
                self._early_ack(conn, ack, evs, None, view)

    def _drain(self):
        items, self.inbox = self.inbox, []
        for conn, m in items:
            t = m["type"]
            if t == "hello":
                if conn.scope == "inhabitant":
                    why = self.runner.inhabit(m.get("agent"), conn.name)
                    if why:
                        conn.scope = None  # nothing to release
                        conn.close(why)
                        continue
                    conn.agent = m["agent"]
                self._welcome(conn, m.get("since", 0))
            elif t == "leave":
                self.runner.leave(conn.name)
            elif not conn.ready:
                pass  # its hello was refused just above (body_taken, bad_since): nothing it sent after is taken
            elif t == "intent":
                ack = self.runner.submit(m, client=conn.name, scope=conn.scope, f=self.stamp(), w=self.clock())
                if ack is None:
                    self.waiters[m["id"]] = conn
                    if conn.scope == "inhabitant" and m.get("verb") == "act" and self.runner.pulls(m):
                        self.pull = True
                else:
                    conn.send(ack)
            elif t == "control":
                self._control(conn, m)

    def _welcome(self, conn: Conn, since: int):
        events = self.runner.sim.events
        if since > len(events):
            conn.close("bad_since")
            return
        conn.send(self.runner.welcome(conn.scope, self.paused, self.tps))
        if conn.scope == "inhabitant":  # its own, the ones naming it and public ones; no co-presence history
            mine = [inhabitant.scrub(e, conn.agent, events) for e in event_dicts(events[since:])
                    if inhabitant.witnessed(e, conn.agent, set(), -1)]
            for i in range(0, len(mine), BACKLOG_CHUNK):
                conn.send(msg("events", events=mine[i:i + BACKLOG_CHUNK]))
        else:
            for i in range(since, len(events), BACKLOG_CHUNK):
                conn.send(msg("events", events=event_dicts(events[i:i + BACKLOG_CHUNK])))
        conn.ready = True
        self.runner._side("client", client=conn.name, scope=conn.scope, since=since)

    def _control(self, conn: Conn, m: dict):
        op, tps = m.get("op"), m.get("tps")
        if conn.scope != "god" or op not in ("pause", "run", "step", "speed") or \
                (op == "speed" and not (isinstance(tps, (int, float)) and not isinstance(tps, bool) and 0.01 <= tps <= 1000)):
            conn.send(msg("error", reason="bad_control"))
            return
        if op == "pause":
            self.paused = True
        elif op == "run":
            self.paused = False
        elif op == "step":
            self.step_once = True
        else:
            self.tps = float(tps)
        self.runner._side("control", client=conn.name, op=op, tps=self.tps)
        status = json.dumps(msg("status", paused=self.paused, tps=self.tps, view_tick=self.runner.sim.state["tick"]))
        for c in self.conns:
            if c.ready:
                c.send(status)

    async def tick_loop(self):
        loop = self.loop = asyncio.get_running_loop()
        self.last = None  # when the last tick started; None steps at once (on start and on leaving pause)
        while not self.stopping:
            self._drain()
            self._took()
            if self.paused and not self.step_once:
                self.wake.clear()
                await self.wake.wait()
                self.last = None
                continue
            last = self.last
            wait = 0 if self.step_once or last is None else last + 1 / self.tps - loop.time()
            if self.pull and self.pull_min is not None and last is not None:  # the player acted: don't wait out the pace
                wait = min(wait, last + self.pull_min - loop.time())
            if wait > 0:  # a message is drained and the wait resumes, at the tps it now has: only time steps
                self.wake.clear()
                try:
                    await asyncio.wait_for(self.wake.wait(), wait)
                except asyncio.TimeoutError:
                    pass
                continue
            self.step_once, self.last, pulled = False, loop.time(), self.pull
            self.pull, why = False, self.pull_why
            self.pull_why = None
            if pulled:  # logged before the tick: its early ack can end a session before the tick does (E4)
                self.runner._side("pulled", tick=self.runner.sim.state["tick"], **({"why": why} if why else {}))
            self.stepping = True
            try:
                tick, events, acks = await asyncio.to_thread(self.runner.step)
            finally:
                self.stepping = False
            if self.reply_hold is not None:
                await self.reply_hold.hold(self.runner, events)
            p = self.runner.sim.state.get("player")
            if self.pull_min is not None and p is not None and any(
                    e.kind in ("said", "offered") and e.actor == p["agent"] for e in events):
                # pt8 (Steering 2026-11-16 10:40Z): a line said this tick is answered in the next one, so pull
                # that tick too; the player's words would otherwise wait out the pace for their answer.
                self.pull, self.pull_why = True, "reply"
            for m, client, scope, _, f, w in self.runner.leftover_late():  # came as the fixed point closed
                ack = self.runner.submit(m, client=client, scope=scope, f=f, w=w)
                if ack is None:
                    self.pull = self.pull or self.runner.pulls(m)
                else:
                    c = self.waiters.pop(ack["id"], None) if isinstance(ack.get("id"), str) else None
                    if c:
                        c.send(ack)
            await asyncio.sleep(0)  # early acks the tick's thread queued go out before its tick message
            early, self.early = self.early, {}
            dicts = event_dicts(events)
            text = json.dumps(msg("tick", tick=tick, events=dicts, view=self.runner.view()))
            for c in self.conns:
                if c.ready and c.scope == "inhabitant":
                    sent = early.get(c, ())
                    c.send(self.runner.inhabitant_tick(tick, [e for e in dicts if e["id"] not in sent], c.agent))
                elif c.ready:
                    c.send(text)
            for ack in acks:
                c = self.waiters.pop(ack["id"], None)
                if c:
                    c.send(ack)
            if self.narrator is not None:
                self.recent.feed(self.runner.sim, events)
                for c in self.conns:
                    if c.ready and c.scope == "inhabitant":
                        for it in narrate.items(self.runner.sim, events, c.agent, self.recent):
                            t = asyncio.create_task(self._narrate(c, it))
                            self.narr_tasks.add(t)
                            t.add_done_callback(self._narrated)

    def _narrated(self, t: asyncio.Task):
        """A narration task ended: let it go, and say why if it failed (its exception is retrieved here, not left
        for the garbage collector's "never retrieved"; it touches no other narration and no tick)."""
        self.narr_tasks.discard(t)
        if not t.cancelled() and t.exception() is not None:
            e = t.exception()
            print(f"narration failed: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr, flush=True)

    async def _narrate(self, conn: "Conn", it: dict):
        async with self.narr_slots:
            lines = await asyncio.get_running_loop().run_in_executor(self.narr_pool, self.narrator.lines, it)
        agents = self.runner.sim.state["agents"]
        # pt8: each line says whom it is to (an id) or that it is thinking aloud ("self", shown apart, no bubble)
        out = [{"who": x["who"], "name": agents[x["who"]]["name"], "text": x["text"], "to": x["to"],
                "to_name": None if x["to"] == "self" else agents[x["to"]]["name"], "to_me": x["to"] == it["player"]}
               for x in narrate.addressed(it, lines)]
        self.narr.write(json.dumps({"wall": round(time.time(), 3), "tick": it["tick"], "event": it["event"],
                                    "kind": it["kind"], "player": it["player"], "to_player": it["to_player"],
                                    "narrator": self.narrator.model, "fallback": it.get("fallback", False),
                                    "latency_s": it.get("latency_s"), "prompt_facts": it["people"],
                                    "topics": it.get("topics", []), "denied": it.get("denied", []),
                                    "repeated": it.get("repeated", []), "dropped": it.get("dropped", False),
                                    "lines": out},
                                   sort_keys=True) + "\n")
        self.narr.flush()
        if out and conn.ready and conn.agent == it["player"] and conn in self.conns:  # a dropped exchange: no words
            conn.send(msg("heard", tick=it["tick"], event=it["event"], kind=it["kind"], to_player=it["to_player"],
                          lines=out))


def _hello_error(m) -> str | None:
    if m is None or m.get("type") != "hello":
        return "expected_hello"
    if not _is_int(m.get("protocol")) or m["protocol"] != PROTOCOL:
        return "unknown_protocol"
    scope = m.get("scope", "god")
    if scope not in SCOPES:
        return "bad_scope"
    if scope == "inhabitant" and not _is_int(m.get("agent")):
        return "bad_agent"  # its range is the runner's to check
    since = m.get("since", 0)
    if not _is_int(since) or since < 0:
        return "bad_since"
    return None



class ReplyHold:
    """script-voice (Steering 2026-11-16 10:18Z, plan/test16-live-rule.md): a scripted villager's reply to the
    player is held until a delay drawn from the minds arm's frozen click-to-reply distribution has passed since
    the click, so the script's answers don't come back faster than a mind's. Only the tick's fan-out waits;
    the world log is untouched. Each draw is seeded and logged in runner.jsonl as `held`."""

    def __init__(self, delays: list[float], seed: str):
        if not delays or any(not (0 <= d <= 60) for d in delays):
            raise ValueError("reply delays: a non-empty list of seconds in [0, 60]")
        self.delays, self.rng = sorted(float(d) for d in delays), random.Random(f"reply-hold-{seed}")

    async def hold(self, runner, events):
        p = runner.sim.state.get("player")
        if p is None:
            return
        for e in events:
            if e.kind != "reply" or e.data.get("with") != p["agent"] or e.actor not in runner.say_wall:
                continue
            click = runner.say_wall.pop(e.actor)
            drawn = self.rng.choice(self.delays)
            wait = max(0.0, click + drawn - time.time())
            runner._side("held", reply=e.id, listener=e.actor, drawn_s=drawn, wait_s=round(wait, 3))
            if wait > 0:
                await asyncio.sleep(wait)
            # Review of #81: the `step` record is written before the hold, so a reader timing the reply from it
            # would see the unheld time. `sent` is the wall the held reply actually went out; readers prefer it.
            runner._side("sent", reply=e.id, tick=e.tick)


async def serve(runner: LiveRunner, host: str = "127.0.0.1", port: int = 8765, tps: float = 1.0,
                paused: bool = False, started=None, token: str | None = None, pull_min: float | None = PULL_MIN_S,
                narrator=None, reply_hold=None):
    """Run the hub until cancelled. `started(port, hub)` is called once the socket listens."""
    hub = Hub(runner, tps, paused, token, pull_min, narrator)
    hub.reply_hold = reply_hold
    server = await asyncio.start_server(hub.handle, host, port, limit=1 << 16)
    if started:
        started(server.sockets[0].getsockname()[1], hub)
    try:
        await hub.tick_loop()
    except Exception as e:
        # A tick raised: its state may be half-applied, so the world is never stepped on and the error goes up
        # (main's finally closes the runner). First every client is told why, and the reason goes out before
        # the writers close below (they would drop it unsent).
        for c in list(hub.conns):
            c.close("engine_error")
        if hub.conns:
            await asyncio.wait([c.task for c in hub.conns], timeout=1)
        runner._side("engine_error", tick=runner.sim.state["tick"], error=repr(e)[:200])
        raise
    finally:
        hub.stopping = True
        hub.narr_pool.shutdown(wait=False)  # Review of #161 (nit): the narrations' own threads are let go too
        server.close()  # not wait_closed(): it would wait on every open client's read
        for c in list(hub.conns):
            c.close()
            c.writer.close()


def _json_object(text: str) -> dict:
    out = json.loads(text)
    if not isinstance(out, dict) or not out:
        raise argparse.ArgumentTypeError("a non-empty JSON object")
    try:
        validate_server_body(out)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e
    return out


def warm_up(clients, log=lambda *a: print(*a, file=sys.stderr, flush=True),
            grammars=()) -> list[tuple[str, float | None]]:
    """One short call to each model server before the world opens (Steering 2026-11-18 05:42Z): aipt2's line-7
    p95 of 6.08 s was its first, cold reply. Not a mind call: nothing is logged in the world or in calls. Each
    server (url, model, provider pin) once; a failure is printed and the world opens anyway. Returns (label, seconds|None).
    `grammars` (text-1): (name, schema) pairs a structured mind is also asked once with, so the first private
    decision and the first typed answer don't pay their schema compile inside the reply the player waits on."""
    out, seen = [], set()
    for c in clients:
        if c is None or not hasattr(c, "post") or server_key(c) in seen:
            continue
        seen.add(server_key(c))
        # The answer's own grammar for a structured mind, so its first reply doesn't pay the schema compile;
        # json_object for the narrator, as it asks (review of #89).
        fmt = ({"type": "json_schema", "json_schema": {"name": "answer", "schema": SCHEMAS["answer"], "strict": True}}
               if getattr(c, "structured", False) else {"type": "json_object"})
        body = {"model": c.model, "messages": [{"role": "user", "content": 'Say hello. Answer as JSON: {"says": "..."}'}],
                "max_tokens": 24, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False},
                "response_format": fmt}
        if getattr(c, "answer_first", False):
            body["priority"] = 1  # a fcfs server refuses this now, at startup, not partway through (review of #94)
        t0 = time.monotonic()
        retries = getattr(c, "retries", None)
        try:
            if retries is not None:
                c.retries = 0  # one try: a dead server shouldn't hold the world shut for minutes (review of #89)
            body = c.served(body) if hasattr(c, "served") else body
            c.post("/v1/chat/completions", body)
            dt = round(time.monotonic() - t0, 2)
        except Exception as e:  # noqa: BLE001 - a cold server must not keep the world shut
            dt = None
            log(f"warm-up {c.model}: failed ({type(e).__name__}: {str(e)[:120]})")
            if getattr(c, "answer_first", False) and "400" in str(e):
                raise SystemExit(f"--answer-first: {c.model} refused a priority; start vLLM with "
                                 "--scheduling-policy priority") from e
        else:
            log(f"warm-up {c.model}: {dt} s")
            for name, schema in (grammars if getattr(c, "structured", False) else ()):
                t0 = time.monotonic()
                try:
                    c.post("/v1/chat/completions", {**body, "max_tokens": 32, "response_format": {
                        "type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}})
                    log(f"warm-up {c.model} ({name}): {round(time.monotonic() - t0, 2)} s")
                except Exception as e:  # noqa: BLE001
                    log(f"warm-up {c.model} ({name}): failed ({type(e).__name__}: {str(e)[:120]})")
        finally:
            if retries is not None:
                c.retries = retries
        out.append((c.model, dt))
    return out


def bound_calls(*clients) -> None:
    """73: every model client of a live world gets LIVE_CALL_S for a whole call and 2 tries, and is marked live: a
    call that fails or runs past it is a failed call (no words, finish_reason "error"), and the world goes on; before, one hung call held its tick for
    up to 4 x 120 s, and a dripping server for ever."""
    for c in clients:
        if c is not None and hasattr(c, "deadline"):
            c.deadline, c.retries, c.live = LIVE_CALL_S, 1, True


def model_window(c, timeout: float = 5.0) -> dict | None:
    """73 (Steering 2026-12-06): each model's context window as its server reports it (vLLM's /v1/models carries
    max_model_len), for runner.jsonl at open, so a read of prompt sizes against the window needn't assume the pod's
    launch default. None when the server doesn't say. Not a mind call: the world log doesn't see it."""
    try:
        h = {"User-Agent": "asiimov-mind/0.1"}
        if getattr(c, "api_key", None):
            h["Authorization"] = f"Bearer {c.api_key}"
        with urllib.request.urlopen(urllib.request.Request(c.base_url + "/v1/models", headers=h), timeout=timeout) as r:
            out = json.loads(r.read())
        return {str(d.get("id")): d.get("max_model_len") for d in out.get("data", []) if isinstance(d, dict)}
    except Exception:  # noqa: BLE001 - a server that can't say still serves
        return None


def talk_params(consent: str | None, typed: bool, think: int = 0, answers: bool = False,
                hands: bool = False, buy: bool = False, interpret: bool = False, twoway: bool = False,
                acts: bool = False, sayback: bool = False, declare: bool = False) -> dict | None:
    """A new world's talk parameters as genesis records them: only what was asked for, so a world started with
    neither flag has none and is a default world (its log is engine 35's but for the engine field). A held world
    (consent private, or typed) also states where "They look hungry" starts (text-1, ruling (b))."""
    talk = {**({"consent": consent} if consent and consent != "nature" else {}), **({"typed": 1} if typed else {})}
    if typed or consent == "private":
        talk["hungry_at"] = TALK_DEFAULTS["hungry_at"]
    if think:  # think-1: only when asked for, as the others
        talk["think"] = think
    for key, on in (("answers", answers), ("hands", hands), ("buy", buy), ("interpret", interpret),
                    ("twoway", twoway), ("acts", acts), ("sayback", sayback), ("declare", declare)):
        if on:
            talk[key] = 1
    return talk or None


def narrator_from_args(args, kind: str):
    """The same model narrates both sessions of a blind pair (Steering 2026-11-14): --narrate-url for a
    scripted world, or the llm mind's own server. A template only when no model is given."""
    url = args.narrate_url or (args.llm_url if kind == "llm" else None)
    model = args.narrate_model or (args.llm_model if kind == "llm" else None)
    key = args.narrate_key or (args.llm_key if kind == "llm" else None)
    if (url is None or model is None) and getattr(args, "pod", None):
        from .run import llm_from_args
        m = llm_from_args(args)[0]
        url, model, key = url or m.base_url, model or m.model, key or m.api_key
    choice = args.narrate or ("model" if url and model else "template")
    if choice == "off":
        return None
    if choice == "template":
        return narrate.TemplateNarrator()
    if not (url and model):
        raise SystemExit("--narrate model needs --narrate-url and --narrate-model (or an llm mind)")
    out = narrate.LLMNarrator(url, model, key)
    if kind == "llm" and not args.narrate_url:  # the mind's own server: asked as the mind asks it
        out.client.server = getattr(args, "llm_body", None)
    return out


# The play surface as one preset. Build 1's (Steering 2026-12-02): things, hold, typed, private consent. relay and its
# voice joined on 2026-12-04, when joon's play kept the relay bet. On 2026-12-08 (Steering 17:04Z, plan/realness-checks.md
# "Steering on the engine 81 after-measure"), the stakes the engine 81 real-minds worlds ran with and passed line 7 on
# joined as that exact set: relay's come and hearsay, contracts with propose, vows and between, and meet's work. How the
# minds are served (--answer-first, --plan-lane) is not a world flag and stays out of it.
SANDBOX = {"things": True, "hold": True, "typed": True, "consent": "private", "relay": True, "relay_voice": True,
           "relay_come": True, "relay_hearsay": True, "contracts": True, "contracts_propose": True,
           "contracts_vows": True, "contracts_between": True, "meet_work": True,
           "contracts_plans": True,  # plans-1c (engine 85): plans joins with its guard, on words read 4 (Steering 2026-12-09 05:13Z)
           "contracts_plans_mine": True,  # plans-2a (engine 86): the player's half joins on joon's card, 2026-12-09 07:23Z
           # economy-1 (engines 87 to 94): goods, the goods stall and the household's purse join on joon's go of
           # 2026-12-10 06:17Z, after the real-minds speed run (results/raw/economy-1/real-minds/)
           "goods": True, "goods_stall": True, "goods_purse": True,
           # free-body (engine 97): the held body has no hour and no bedtime, on joon's word of 2026-12-10 13:48Z
           # ("the action planning and forcing is something that should be removed")
           "hold_free": True,
           # stride-1: the held body walks by the real clock, so the engine follows the screen on a long walk
           # (joon 2026-12-10 16:23Z, "rubber banding still existed in day two"; Steering 16:28Z)
           "hold_stride": STRIDE,
           # typed-acts (engine 100): a typed yes or no answers a standing ask, and a typed gift hands food or coin
           # over, on joon's card of 2026-12-11 00:48Z after the hosted speed measure (results/raw/typed-acts/speed/:
           # line-to-reply p95 12.15 s without, 12.05 s with)
           "typed_answers": True, "typed_hands": True,
           # the two-step buy (--typed-buy): a typed line read as a buy gets the seller's quote and sells only on the
           # player's yes, on joon's card (Steering 2026-12-11 01:09Z: read 3 missed one bar, a sell offer quoted 8 of
           # 60, the cheap error; results/raw/buy-words/read.md, speed/read.md: line-to-reply p95 11.15 s off, 10.60 on)
           "typed_buy": True}


# Joon, 2026-12-13: core-v2 explicitly enables talk_acts, contracts_cause, memory_today,
# living_plan_steps, sayback, living_persistence and living_proactive together.
CORE_V2 = {**SANDBOX, "living": True, "living_triggers": "wants", "living_aim_on": True,
           "living_persistence": True, "living_plan_steps": True, "living_proactive": True,
           "contracts_cause": True, "memory_today": True, "talk_acts": True,
           "interpret": True, "twoway": True, "sayback": True}


def world_options(flags: dict) -> dict:
    """Translate live flags to the inputs shared by LiveRunner and persist.start."""
    get = flags.get
    living = None
    if get("living"):
        living = {"who": get("living_who", 0), "triggers": get("living_triggers", "wants")}
        living.update({k: True for k in ("aim_on", "persistence", "plan_steps", "proactive") if get("living_" + k)})
    return dict(talk=talk_params(get("consent"), get("typed"), get("think", 0), get("typed_answers"),
                                 get("typed_hands"), get("typed_buy"), get("interpret"), get("twoway"),
                                 acts=get("talk_acts"), sayback=get("sayback"), declare=get("talk_declare")),
                things=json.loads(json.dumps(THING_DEFAULTS)) if get("things") else None, hold=get("hold"),
                relay=get("relay"), voice=get("relay_voice"), contracts=get("contracts"), come=get("relay_come"),
                propose=get("contracts_propose"), vows=get("contracts_vows"), meet=get("meet_work"),
                hearsay=get("relay_hearsay"), between=get("contracts_between"), plans=get("contracts_plans"),
                plans_mine=get("contracts_plans_mine"), plans_bring=get("contracts_plans_bring", False),
                goods=goods_stake(get("goods_stall"), get("goods_purse"), get("goods_choose", False),
                                  get("goods_work", False), get("goods_wear", False), get("goods_split", False),
                                  get("goods_side", False)) if get("goods") else None,
                free=get("hold_free"), stride=get("hold_stride", 0), living=living,
                cause=get("contracts_cause"), memory_days=get("memory_days", False), memory_today=get("memory_today"),
                memory_records=get("memory_records", False))


def core_v2_stakes(living_who: int = 0, **flags) -> dict:
    """New-world options. persist.start selects the living villagers from the seeded population."""
    return world_options({**flags, **CORE_V2, "living_who": living_who})


TOKEN_ENV = "ASIIMOV_LIVE_TOKEN"


def token_from(flag: str | None, path: str | None, env=None) -> str | None:
    """The world's token: --token, else the first line of --token-file, else the environment's. The file and
    the environment keep it out of the process's command line, which ps shows to every user of the host."""
    if flag is not None:
        return flag
    if path is not None:
        try:
            with open(path) as f:
                token = f.readline().strip()
        except (OSError, UnicodeDecodeError) as e:
            raise SystemExit(f"--token-file {path}: {e}")
        if not token:
            raise SystemExit(f"--token-file {path} is empty")
        return token
    return (os.environ if env is None else env).get(TOKEN_ENV) or None


def apply_sandbox(args) -> None:
    """--sandbox: the play session's world flags as one preset, so none can be left off (things, hold and its free body and real-time stride, typed, private
    consent, relay with its voice, come and hearsay, contracts with propose, vows, between, plans and the player's half of a meeting, meet's work, and goods with the goods stall and the household's purse). On a
    reopen, the usual checks refuse a world that was started without any of
    them: such a world reopens without --sandbox, as the world it is."""
    if not (args.sandbox or args.core_v2):
        return
    name, flags = ("--core-v2", CORE_V2) if args.core_v2 else ("--sandbox", SANDBOX)
    if args.consent not in (None, flags["consent"]):
        raise SystemExit(f"{name} sets --consent {flags['consent']}; drop --consent {args.consent}")
    if args.core_v2 and args.living_triggers != "wants":
        raise SystemExit("--core-v2 requires --living-triggers wants")
    for k, v in flags.items():
        setattr(args, k, v)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="runs/live", help="run directory; reopened if it holds a world")
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--order", choices=ORDERS, default="id", help="who acts first in a new world")
    from .run import add_memory_args, check_memory_args, llm_from_args
    add_memory_args(ap)
    ap.add_argument("--mind", choices=["stub", "noisy", "script", "llm"], default=None,
                    help="default stub; script: the stub saying fixed sentences (test 16's blind pair); on reopen, the run's")
    ap.add_argument("--pod", help="pod id from scripts/runpod_pod.py (url, model and key)")
    ap.add_argument("--llm-url")
    ap.add_argument("--llm-model")
    ap.add_argument("--llm-key")
    ap.add_argument("--llm-body", type=_json_object, default=None, metavar="JSON",
                    help="a hosted API: the body fields it takes in place of vLLM's chat_template_kwargs and "
                         "priority, e.g. OpenRouter's thinking off and provider pin: "
                         '\'{"reasoning": {"enabled": false}, "provider": {"only": ["deepinfra"]}}\'. '
                         "Serving only: the world log is the same with or without it")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--answer-first", action="store_true",
                    help="llm mind: spoken answers ahead of plans (the model pod needs --vllm-args "
                         "'--scheduling-policy priority')")
    ap.add_argument("--answer-hold", action="store_true",
                    help="llm mind: the world's other calls wait to be sent while a reply to the player (or its "
                         "decide, owe, hear or asks reading) is at the model server, at most llm.HOLD_MAX_S each. "
                         "Timing only (Steering 2026-12-08, the realness-78 latency note)")
    ap.add_argument("--plan-lane", type=int, default=8,
                    help="llm mind: at most this many plan and reflect calls at the model server at once; answers, "
                         "decisions and hearings skip the lane (Steering 2026-11-25, aipt4's dawn). 0: no lane")
    ap.add_argument("--consent", choices=list(CONSENTS), default=None,
                    help="talk-1, a new world only: who answers a line said with a chip. nature (the default): "
                         "today's roll; mind: the villager's mind (a 32B session); private (text-1): the villager's "
                         "mind, asked before any call reads the player's words, once a day per speaker")
    ap.add_argument("--things", action="store_true",
                    help="things-1, a new world only: things lie in the world from the first possess (berries and "
                         "flowers in the woods, the stall, a bench at each workplace, a bed in each home), and a player "
                         "can pick them up, put them down, use them and hand them over. Part of --sandbox")
    ap.add_argument("--hold", action="store_true",
                    help="hold-1, a new world only: the body you hold is yours for an hour after each thing you "
                         "do. Its own plan, habit and intent start nothing in that hour; after an hour with no act "
                         "it goes on with its day, and the log says so. Part of --sandbox")
    ap.add_argument("--hold-free", action="store_true",
                    help="free-body, a new world only, with --hold: the body you hold is yours until you leave it. "
                         "The world never walks it home, puts it to sleep or hands it back to its own mind, plan "
                         "or habit; a sleeping body gets up when you take it. Part of --sandbox")
    ap.add_argument("--hold-stride", type=int, default=0, metavar="N",
                    help="stride-1, a new world only, with --hold: your body walks at most N tiles a real second, "
                         "whatever the world's pace and while a tick computes, so it is never drawn back after a "
                         f"long walk. Without it a walk is bounded by the tick's time. --sandbox sets {STRIDE}")
    ap.add_argument("--relay", action="store_true",
                    help="relay-1, a new world only: what you say and do becomes claims that villagers hold and pass "
                         "on when they talk, and a villager who says it will tell someone is held to it: it goes and "
                         "tells them in its free time, or the log says it never did. Part of --sandbox")
    ap.add_argument("--relay-voice", action="store_true",
                    help="relay-2b, a new world only, with --relay: when one villager tells another something it "
                         "holds, it says it aloud in its own words (at most 3 times a day each), and the listener "
                         "answers in a line. You hear what is said within your reach. Part of --sandbox")
    ap.add_argument("--relay-come", action="store_true",
                    help="relay-3, a new world only, with --relay: a message you ask a villager to pass on may ask "
                         "the one it is for to come to you. The world draws on their nature whether they do; one "
                         "who will comes to find you in their free time, and the feed says so. Part of "
                         "--sandbox")
    ap.add_argument("--contracts", action="store_true",
                    help="contract-1, a new world only: an offer may carry a promise (`later`: what each side hands "
                         "over by noon or dusk of a day). The world holds it: a villager comes to hand over what it "
                         "owes or breaks its word, you hand over yours with `settle`, and a broken word is "
                         "remembered and heard of. Part of --sandbox")
    ap.add_argument("--contracts-propose", action="store_true",
                    help="contract-2, a new world only, with --contracts and --typed: a villager you ask for food that "
                         "has none to spare, but would give and has food coming, may promise you 1 food by the next "
                         "noon or dusk; a villager that breaks its word makes good when it can. Part of --sandbox")
    ap.add_argument("--contracts-vows", action="store_true",
                    help="G2, a new world only, with --contracts-propose and --relay-come: a villager that tells you "
                         "face to face it will come by later is held to it: it comes to you by its bedtime tomorrow, or "
                         "has broken its word, and may make good by coming the day after. Part of --sandbox")
    ap.add_argument("--contracts-plans", action="store_true",
                    help="plans-1, a new world only, with --contracts-vows: a villager's promise to come keeps the place "
                         "and the time the words name (\"meet me in the woods at dusk\"): it is there then and waits an "
                         "hour. Part of --sandbox")
    ap.add_argument("--contracts-plans-bring", action="store_true",
                    help="plans-2b, a new world only, with --contracts-plans: a villager's reply that promises to bring "
                         "you food or coin later is held, with the place and the time the words name. Not part of "
                         "--sandbox until its words read passes")
    ap.add_argument("--contracts-cause", action="store_true",
                    help="Phase 4 step 1, a new world only, with --contracts: whether a villager keeps a promise comes "
                         "from a cause, never a roll: a living villager under --living-triggers wants decides on its "
                         "own turn, any other by its rule. Not part of --sandbox")
    ap.add_argument("--memory-days", action="store_true",
                    help="remembered days, a new world only: every prompt names the day of what a villager remembers "
                         "as its clock does (today, yesterday, Day N), and lists what it remembers from earlier in "
                         "time order. Not part of --sandbox")
    ap.add_argument("--memory-today", action="store_true",
                    help="3a, a new world only: a villager's answer shows each of its own acts once, under its own "
                         "day: what it did yesterday leads what it remembers from earlier, and what it did today is "
                         "among today's notes at its time, the nos it said too. Not part of --sandbox")
    ap.add_argument("--contracts-plans-mine", action="store_true",
                    help="plans-2a, a new world only, with --contracts-plans: a meeting at a place your own line names "
                         "is your word too: a villager that waits its hour alone holds your broken word, which you "
                         "make good by meeting them before the end of the next day. Part of --sandbox")
    ap.add_argument("--relay-hearsay", action="store_true",
                    help="relay-4, a new world only, with --relay: news passes on past its second hop as what "
                         "\"people say\", with no teller named, up to 7 hops. Part of --sandbox")
    ap.add_argument("--meet-work", action="store_true",
                    help="meet-1, a new world only: a villager at work, away from home, may stop to talk with whoever "
                         "is there, so what it hears travels on. Part of --sandbox")
    ap.add_argument("--contracts-between", action="store_true",
                    help="contract-3, a new world only, with --contracts-propose: a villager short of food today asks "
                         "the one it talks with, by rule, to lend it 1 food or to bring it 1 food later, and that "
                         "one's nature answers; the promise is kept, broken and made good as any. Part of --sandbox")
    ap.add_argument("--goods", action="store_true",
                    help="economy-1, a new world only: a trade's input is a good (wood, tools) that is made at work, "
                         "held, sold from the maker's stock and used up a working day at a time, and healers make "
                         "remedies that cut a sickness short. Part of --sandbox")
    ap.add_argument("--goods-stall", action="store_true",
                    help="economy-1 step 3a, a new world only, with --goods: a goods stall at the market that makers "
                         "fill from spare work and buyers fall back on, each good's price following its stock, and "
                         "a dear good pulling its makers to work. Part of --sandbox")
    ap.add_argument("--goods-purse", action="store_true",
                    help="economy-1 step 3b, a new world only, with --goods: a villager short of the price of a good "
                         "is handed the shortfall by the family member carrying the most coin, who keeps a meal's "
                         "price. Part of --sandbox")
    ap.add_argument("--goods-choose", action="store_true",
                    help="choose-1, a new world only, with --goods: where the goods rule would send a villager to buy, "
                         "its mind chooses the act (buy, stock up, haggle, barter, ask family, the stall, go without) "
                         "and the engine checks and settles it. Not part of --sandbox")
    ap.add_argument("--living", action="store_true",
                    help="living-1, a new world only: villagers get turns of their own (a line to someone here, one "
                         "action), at the moments --living-triggers names; no rule talk for a villager in an exchange "
                         "(sim_living.py)")
    ap.add_argument("--living-who", type=int, default=0,
                    help="with --living: how many villagers have turns of their own (working adults, one a household, "
                         "picked by the seed); 0 is everyone")
    ap.add_argument("--living-triggers", choices=["self", "clock", "both", "wants"], default="wants",
                    help="with --living: a turn at moments the villager sets (self), those and the ledger's own tensions "
                         "(both: a word broken to it, a word of its own falling due), every 3 hours (clock), or only "
                         "from what it holds (wants: the ledger's tensions, what was done to it, its needs, and the "
                         "intentions it sets and keeps until done or dropped; no dawn and no clock moments). "
                         "Default wants")
    ap.add_argument("--living-proactive", action="store_true",
                    help="with living wants, consider reconnecting after a full day without a direct exchange")
    ap.add_argument("--living-plan-steps", action="store_true",
                    help="with living wants, decide whether to carry out a planned encounter on a turn")
    ap.add_argument("--living-persistence", action="store_true",
                    help="with --living --living-triggers wants: answers can update intentions about the speaker, "
                         "and answers and turns recall lifetime exchanges and four recent causes")
    ap.add_argument("--living-aim-on", action="store_true",
                    help="with --living-triggers wants, a new world only: an intention may name the side of the ledger "
                         "it is about (what I owe them, what they owe me), and ends once nothing is owed on that side; "
                         "or a promise to come between the two (mine to them, theirs to me), and ends once it is over, "
                         "kept or broken (the row aim_comes, on the same flag). Not part of --sandbox")
    ap.add_argument("--goods-work", action="store_true",
                    help="make-work-real step 2, a new world only, with --goods: work is a timed act on a thing in the "
                         "world. Woodcutters (a new trade) cut wood from trees that regrow, farmers work field plots, "
                         "and a player's body can work any of them (work_at). Not part of --sandbox")
    ap.add_argument("--goods-wear", action="store_true",
                    help="make-work-real step 3a, a new world only, with --goods --goods-work: tools wear out with the "
                         "work done with them and break, a toolmaker makes each one of wood, and work without one "
                         "goes at the bare-hand pace. Not part of --sandbox")
    ap.add_argument("--goods-split", action="store_true",
                    help="make-work-real step 3b, a new world only, with --goods --goods-work --goods-wear: each trade "
                         "has its own tool. A farmer works with a hoe and a woodcutter with an axe, both made of wood "
                         "at the toolmaker's bench, in place of the one tools good. Not part of --sandbox")
    ap.add_argument("--goods-side", action="store_true",
                    help="make-work-real step 5a, a new world only, with --goods --goods-stall --goods-work: a villager "
                         "may work another trade's source, paid by what it makes there. A maker with nothing to do, or "
                         "short of an input it can't pay for, goes to work what the village is short of. Not part of --sandbox")
    ap.add_argument("--typed", action="store_true",
                    help="text-1, a new world only: a line typed with no chip may be given 1 food, on the decision "
                         "already held (consent private or nature). A script mind needs --hear-url to hear an ask. Part of --sandbox")
    ap.add_argument("--typed-answers", action="store_true",
                    help="typed-acts, a new world only, with --typed: a typed yes or no to a villager's ask of your "
                         "body is your agree or decline, read from the line by its own call. Not part of --sandbox")
    ap.add_argument("--typed-hands", action="store_true",
                    help="typed-acts, a new world only, with --typed: a typed gift of your food or coin (\"here, take "
                         "two coin\") is handed over as it is said, read from the line by its own call, one more call "
                         "a line. Not part of --sandbox")
    ap.add_argument("--typed-buy", action="store_true",
                    help="buy-words, a new world only, with --typed: a typed line that asks to buy food (\"can I buy "
                         "food?\"), read from the line by its own call, gets the villager's quote at the stall's price "
                         "where it would sell, and the body's yes to the quote buys 1 food; a line that names buying and "
                         "isn't read as a buy is only talk. Part of --sandbox")
    ap.add_argument("--interpret", action="store_true",
                    help="interpret, step 1, a new world only, with --typed: every line between your body and a villager "
                         "is also read, in the shadow, by the one reading that sees the conversation "
                         "(plan/interpret-design.md). It moves nothing and no reply waits on it: one more call a line, "
                         "logged as mind_interpret. Not part of --sandbox")
    ap.add_argument("--twoway", action="store_true",
                    help="two-way, step 1, a new world only, with --interpret and --contracts: the reading of your "
                         "body's line books your own promise to come, or to bring food or coin, at a clock hour, on a "
                         "day or by bedtime tomorrow, at a place, a home or with them; one the world can't hold books "
                         "nothing and the villager is told why. Not part of --sandbox")
    ap.add_argument("--talk-acts", action="store_true",
                    help="Phase 4 step 2 (the mind's half), a new world only, with --consent private: each decision on "
                         "your ask for food, a buy (by chip or typed) or a keyed offer is made by the villager's mind from "
                         "the engine's record of the act, never from your words; an offer is answered the tick after. Not "
                         "part of --sandbox")
    ap.add_argument("--talk-declare", action="store_true",
                    help="with --talk-acts and --sayback, villagers declare visits and gift quantities")
    ap.add_argument("--sayback", action="store_true",
                    help="with --twoway and --typed-answers, read player lines on the reply path and require "
                         "a typed yes before booking a promise, meeting or visit. Off by default")
    ap.add_argument("--core-v2", action="store_true",
                    help="sandbox plus living wants, persistent aims, plan steps, reconnects, promise causes, "
                         "today's memory, ledger decisions and typed confirmation of promises")
    ap.add_argument("--sandbox", action="store_true",
                    help="the sandbox's play preset: --things --hold --hold-free --hold-stride 12 --typed --consent private --relay "
                         "--relay-voice --relay-come --relay-hearsay --contracts --contracts-propose --contracts-vows "
                         "--contracts-between --contracts-plans --contracts-plans-mine --meet-work --goods --goods-stall "
                         "--goods-purse, together")
    ap.add_argument("--think", type=int, choices=[1, 2], default=0,
                    help="think-1, a new world with --consent private: the private decision thinks first, in one "
                         "short sentence (1) or two or three (2); the thought is logged and never shown")
    ap.add_argument("--hear-url", help="script mind with --typed: the model server that hears whether a line asks "
                    "for food (the minds arm's model), with --hear-model and --hear-key")
    ap.add_argument("--hear-model")
    ap.add_argument("--hear-key")
    ap.add_argument("--workers", type=int, default=None, help="concurrent mind calls (default 64 for llm, else 1)")
    tok = ap.add_mutually_exclusive_group()
    tok.add_argument("--token", default=None, help="every hello must carry this token (use it on a public port). "
                                                   f"Visible in ps: prefer --token-file or env {TOKEN_ENV}")
    tok.add_argument("--token-file", help=f"a file holding the token (its first line). With neither flag, env {TOKEN_ENV}")
    ap.add_argument("--start-tick", type=int, default=None,
                    help="a new world is stepped to this tick before it is served (48 = 08:00 of day 1); "
                         "refused for a world that already exists")
    ap.add_argument("--tps", type=float, default=1.0, help="ticks per wall-clock second")
    ap.add_argument("--paused", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--script-voice", action="store_true",
                    help="script mind only: the narrator words its answers to the player (script-voice)")
    ap.add_argument("--reply-delays", help="JSON list of seconds: hold the script's answers to the player "
                    "for a delay drawn from it (the minds arm's frozen click-to-reply distribution)")
    ap.add_argument("--pull-min", type=float, default=PULL_MIN_S,
                    help="an inhabitant's act runs the next tick this many seconds after the last at the soonest (E3); "
                         "negative: wait out the pace as before")
    ap.add_argument("--narrate", choices=["model", "template", "off"], default=None,
                    help="words for what the inhabitant sees (E2). model: --narrate-url/--narrate-model, else the "
                         "llm mind's; default model when one is given, else template")
    ap.add_argument("--narrate-url")
    ap.add_argument("--narrate-model")
    ap.add_argument("--narrate-key")
    ap.add_argument("--no-warm-up", action="store_true", help="skip the one short call to each model server at start")
    ap.add_argument("--routes", help="roles: a routes.json sending a role of calls (reading, decide, voice, turn) to a "
                                     "model of its own (asiimov.roles); a reading route needs a passing ablate verdict")
    ap.add_argument("--routes-unchecked", action="store_true", help="roles: allow routes with no bench (decide, voice, "
                    "turn) in a research world; refused with --sandbox (play worlds take one only on joon's word)")
    ap.add_argument("--profile", help="a model gate profile (python -m asiimov.gate read): what this --mind llm model "
                                      "earned; refused for any other model. None: as before the gate")
    args = ap.parse_args(argv)
    apply_sandbox(args)
    check_memory_args(args, os.path.exists(os.path.join(args.out, "run.json")))
    args.token = token_from(args.token, args.token_file)
    if args.start_tick is not None and args.start_tick < 0:
        raise SystemExit("--start-tick is a tick from 0 on")
    if args.start_tick is not None and os.path.exists(os.path.join(args.out, "events.jsonl")):
        raise SystemExit(f"{args.out} already holds a world; --start-tick applies to a new world")
    if args.token is None and args.host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(f"--host {args.host} is not loopback: pass --token")
    kind = args.mind
    if kind is None:
        kind = (persist.config(args.out).get("mind") if os.path.exists(os.path.join(args.out, "run.json")) else None) or "stub"
    if kind not in ("stub", "noisy", "script", "llm"):
        raise SystemExit(f"{args.out} was run with mind {kind!r}")
    if kind == "llm":
        mind = llm_from_args(args)[0]
    else:
        mind = {"stub": StubMind, "noisy": NoisyMind, "script": ScriptMind}[kind]()
    profile = None
    if args.profile:  # model gate: client switches only, so no world rule and no genesis sees it
        from . import gate
        if kind != "llm":
            raise SystemExit("--profile is for --mind llm")
        if args.llm_body:  # a profile's template is a chat template's argument, which --llm-body drops from what is
            # sent while `sampling` would still name it (Review of #193)
            raise SystemExit("--profile and --llm-body don't go together: a hosted server takes no chat template "
                             "arguments, so a profile's template would be logged and never sent")
        profile = gate.profile_id(args.profile)
        profile["switches"] = gate.apply_profile(mind, gate.load_profile(args.profile))
        print(f"profile {profile['name']}: {', '.join(profile['switches']) or 'nothing earned'}", file=sys.stderr,
              flush=True)
    routes = None
    if args.routes:  # roles: client only, like --profile; every mind event records the model that answered
        from . import roles
        if kind != "llm":
            raise SystemExit("--routes is for --mind llm")
        if args.routes_unchecked and (args.sandbox or args.core_v2):
            raise SystemExit("--routes-unchecked is for research worlds, not --sandbox play worlds")
        routes = roles.apply(mind, args.routes, unchecked_ok=args.routes_unchecked)
        print("routes: " + ", ".join(f"{k} -> {v['model']}" for k, v in routes["roles"].items()), file=sys.stderr,
              flush=True)
    if args.typed and args.consent == "mind":
        raise SystemExit("--typed goes with consent private or nature: with mind, the call that reads the words would choose")
    if (args.typed_answers or args.typed_hands) and not args.typed:
        raise SystemExit("--typed-answers and --typed-hands go with --typed: they read typed lines")
    if args.think and args.consent != "private":
        raise SystemExit("--think goes with --consent private: only the private decision thinks")
    if args.typed_buy and not args.typed:
        raise SystemExit("--typed-buy goes with --typed: it reads typed lines")
    if args.interpret and not args.typed:
        raise SystemExit("--interpret goes with --typed: it reads typed lines")
    if args.sayback and not (args.twoway and args.typed_answers):
        raise SystemExit("--sayback needs --twoway and --typed-answers")
    if args.twoway and not (args.interpret and args.contracts):
        raise SystemExit("--twoway goes with --interpret and --contracts: it books what the reading reads")
    if args.talk_declare and not (args.talk_acts and args.sayback):
        raise SystemExit("--talk-declare needs --talk-acts and --sayback")
    if args.talk_acts and args.consent != "private":
        raise SystemExit("--talk-acts goes with --consent private: only the private decision decides from an act")
    if (args.hear_url or args.hear_model) and (kind != "script" or not (args.hear_url and args.hear_model)):
        raise SystemExit("--hear-url and --hear-model go together, for --mind script in a --typed world")
    if args.hold_free and not args.hold:
        raise SystemExit("--hold-free goes with --hold: it is a part of that stake")
    if args.hold_stride and not args.hold:
        raise SystemExit("--hold-stride goes with --hold: it is a part of that stake")
    if args.hold_stride < 0:
        raise SystemExit("--hold-stride is a number of tiles a real second, 1 or more")
    if args.relay_voice and not args.relay:
        raise SystemExit("--relay-voice goes with --relay: it is a part of that stake")
    if args.relay_come and not args.relay:
        raise SystemExit("--relay-come goes with --relay: it is a part of that stake")
    if args.relay_hearsay and not args.relay:
        raise SystemExit("--relay-hearsay goes with --relay: it is a part of that stake")
    if args.contracts_propose and not args.contracts:
        raise SystemExit("--contracts-propose goes with --contracts: it is a part of that stake")
    if args.contracts_vows and not (args.contracts_propose and args.relay_come):
        raise SystemExit("--contracts-vows goes with --contracts-propose and --relay-come")
    if args.contracts_between and not args.contracts_propose:
        raise SystemExit("--contracts-between goes with --contracts-propose")
    if args.contracts_plans and not args.contracts_vows:
        raise SystemExit("--contracts-plans goes with --contracts-vows")
    if args.contracts_plans_mine and not args.contracts_plans:
        raise SystemExit("--contracts-plans-mine goes with --contracts-plans")
    if args.contracts_plans_bring and not args.contracts_plans:
        raise SystemExit("--contracts-plans-bring goes with --contracts-plans")
    if args.contracts_cause and not args.contracts:
        raise SystemExit("--contracts-cause goes with --contracts: it is a part of that stake")
    for part in ("stall", "purse", "choose", "work", "wear", "split", "side"):  # before a world is made: a refusal leaves no folder behind
        if getattr(args, f"goods_{part}") and not args.goods:
            raise SystemExit(f"--goods-{part} goes with --goods: it is a part of that stake")
    if args.goods_wear and not args.goods_work:
        raise SystemExit("--goods-wear goes with --goods-work: tools are made of what the sources give")
    if args.goods_split and not args.goods_wear:
        raise SystemExit("--goods-split goes with --goods-wear: each trade's tool is one that wears")
    if args.goods_side and not (args.goods_work and args.goods_stall):
        raise SystemExit("--goods-side goes with --goods-work and --goods-stall: side work is at sources, for what the stall is short of")
    experiments = [key for key in ("persistence", "plan_steps", "proactive") if getattr(args, "living_" + key)]
    if experiments and (not args.living or args.living_triggers != "wants"):
        raise SystemExit(f"--living-{experiments[0].replace('_', '-')} requires --living --living-triggers wants")
    runner = LiveRunner(args.out, mind, args.seed, args.agents, order=args.order, mind_kind=kind,
                        workers=args.workers or (64 if kind == "llm" else 1), **world_options(vars(args)))
    name = "--core-v2" if args.core_v2 else "--sandbox"
    preset = f"; {name} sets it, so reopen this world without {name}" if args.sandbox or args.core_v2 else ""
    if args.contracts and "contracts" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --contracts; it applies to a new world{preset}")
    if args.goods and "goods" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --goods; it applies to a new world{preset}")
    if args.goods_stall and "goods_stall" not in runner.sim.state:
        raise SystemExit(f"{args.out} was started without --goods --goods-stall; they apply to a new world{preset}")
    if args.goods_purse and "purse" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-purse; they apply to a new world{preset}")
    if args.goods_choose and "choose" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-choose; they apply to a new world{preset}")
    if args.goods_work and "work" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-work; they apply to a new world{preset}")
    if args.goods_wear and "wear" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-wear; they apply to a new world{preset}")
    if args.goods_split and "split" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-split; they apply to a new world{preset}")
    if args.goods_side and "side" not in runner.sim.state.get("stakes", {}).get("goods", {}):
        raise SystemExit(f"{args.out} was started without --goods --goods-side; they apply to a new world{preset}")
    if args.things and "things" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --things; it applies to a new world{preset}")
    if args.hold and "hold" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --hold; it applies to a new world{preset}")
    if args.living and "living" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --living; it applies to a new world{preset}")
    for key in experiments:
        if not runner.sim._life().get(key):
            raise SystemExit(f"{args.out} was started without --living-{key.replace('_', '-')}")
    if args.living_aim_on and not (runner.sim.state.get("stakes", {}).get("living") or {}).get("aim_on"):
        raise SystemExit(f"{args.out} was started without --living --living-triggers wants --living-aim-on; it "
                         f"applies to a new world{preset}")
    if args.hold_free and not runner.sim.state.get("stakes", {}).get("hold", {}).get("free"):
        raise SystemExit(f"{args.out} was started without --hold-free; it applies to a new world{preset}")
    if args.hold_stride and runner.sim._stride() != args.hold_stride:
        raise SystemExit(f"{args.out} was started without --hold-stride {args.hold_stride}; it applies to a new world{preset}")
    if args.relay and "relay" not in runner.sim.state.get("stakes", {}):
        raise SystemExit(f"{args.out} was started without --relay; it applies to a new world{preset}")
    if args.relay_voice and "voice" not in runner.sim.state.get("stakes", {}).get("relay", {}):
        raise SystemExit(f"{args.out} was started without --relay-voice; it applies to a new world{preset}")
    if args.relay_come and "come" not in runner.sim.state.get("stakes", {}).get("relay", {}):
        raise SystemExit(f"{args.out} was started without --relay-come; it applies to a new world{preset}")
    if args.contracts_propose and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("propose"):
        raise SystemExit(f"{args.out} was started without --contracts-propose; it applies to a new world{preset}")
    if args.relay_hearsay and "hearsay" not in runner.sim.state.get("stakes", {}).get("relay", {}):
        raise SystemExit(f"{args.out} was started without --relay-hearsay; it applies to a new world{preset}")
    if args.meet_work and not runner.sim.state.get("stakes", {}).get("meet", {}).get("work"):
        raise SystemExit(f"{args.out} was started without --meet-work; it applies to a new world{preset}")
    if args.contracts_vows and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("vows"):
        raise SystemExit(f"{args.out} was started without --contracts-vows; it applies to a new world{preset}")
    if args.contracts_plans and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("plans"):
        raise SystemExit(f"{args.out} was started without --contracts-plans; it applies to a new world{preset}")
    if args.contracts_plans_mine and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("plans_mine"):
        raise SystemExit(f"{args.out} was started without --contracts-plans-mine; it applies to a new world{preset}")
    if args.contracts_plans_bring and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("plans_bring"):
        raise SystemExit(f"{args.out} was started without --contracts-plans-bring; it applies to a new world")
    if args.contracts_cause and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("cause"):
        raise SystemExit(f"{args.out} was started without --contracts-cause; it applies to a new world")
    if args.memory_days and not runner.sim.state.get("stakes", {}).get("memory", {}).get("days"):
        raise SystemExit(f"{args.out} was started without --memory-days; it applies to a new world")
    if args.memory_today and not runner.sim.state.get("stakes", {}).get("memory", {}).get("today"):
        raise SystemExit(f"{args.out} was started without --memory-today; it applies to a new world")
    if args.contracts_between and not runner.sim.state.get("stakes", {}).get("contracts", {}).get("between"):
        raise SystemExit(f"{args.out} was started without --contracts-between; it applies to a new world{preset}")
    params = runner.sim._talk_params()
    consent = params["consent"]
    if args.consent and args.consent != consent:
        raise SystemExit(f"{args.out} was started with consent {consent!r}; --consent applies to a new world")
    if args.typed and not params["typed"]:
        raise SystemExit(f"{args.out} was started without --typed; it applies to a new world{preset}")
    for flag, key in ((args.typed_answers, "answers"), (args.typed_hands, "hands")):
        if flag and not params[key]:
            raise SystemExit(f"{args.out} was started without --typed-{key}; it applies to a new world{preset}")
    if args.typed_buy and not params["buy"]:
        raise SystemExit(f"{args.out} was started without --typed-buy; it applies to a new world{preset}")
    if args.interpret and not params["interpret"]:
        raise SystemExit(f"{args.out} was started without --interpret; it applies to a new world")
    if args.sayback and not params["sayback"]:
        raise SystemExit(f"{args.out} was started without --sayback; it applies to a new world")
    if args.twoway and not params["twoway"]:
        raise SystemExit(f"{args.out} was started without --twoway; it applies to a new world")
    if args.talk_declare and not params["declare"]:
        raise SystemExit(f"{args.out} was started without --talk-declare; it applies to a new world")
    if args.talk_acts and not params["acts"]:
        raise SystemExit(f"{args.out} was started without --talk-acts; it applies to a new world")
    if kind == "llm" and params["typed"]:  # the minds arm hears as the script arm does: its own call, on its own model
        from .llm import Hearer
        mind.hear = Hearer(mind)
        print(f"hearing: {mind.hear.model}", file=sys.stderr, flush=True)
    if args.hear_url:
        if not params["typed"]:
            raise SystemExit("--hear-url is for a --typed world: nothing is heard where typed lines move nothing")
        from .llm import Hearer, LLMMind
        mind.hear = Hearer(LLMMind(args.hear_url, args.hear_model, temperature=args.temperature, api_key=args.hear_key,
                                   answer_first=args.answer_first))
        print(f"script hearing: {mind.hear.model}", file=sys.stderr, flush=True)
    relay = runner.sim.state.get("stakes", {}).get("relay")
    contracts = runner.sim.state.get("stakes", {}).get("contracts")
    print(f"{'reopened' if runner.reopened else 'new world'} {args.out} at tick {runner.sim.state['tick']}, "
          f"engine {ENGINE_VERSION}, consent {consent}{', typed' if params['typed'] else ''}"
          f"{''.join(w for k, w in (('answers', ', typed answers'), ('hands', ', typed gifts'), ('buy', ', typed buys')) if params[k])}"
          f"{', relay' + ''.join(w for k, w in (('voice', ' with voice'), ('come', ' and come'), ('hearsay', ' and hearsay')) if k in relay) if relay else ''}"
          f"{', contracts' + ''.join(w for k, w in (('propose', ' with propose'), ('vows', ' and vows'), ('between', ' and between'), ('plans', ' and plans'), ('plans_mine', ' and my half'), ('plans_bring', ' and bring'), ('cause', ' and causes')) if contracts.get(k)) if contracts is not None else ''}"
          f"{', talk at work' if runner.sim._meet_work() else ''}"
          f"{', days named' if runner.sim.state.get('stakes', {}).get('memory', {}).get('days') else ''}, "
          f"ws://{args.host}:{args.port}/", file=sys.stderr, flush=True)
    narrator = narrator_from_args(args, kind)
    if runner.sim._life() and not args.script_voice:  # Neon audit (Steering 2026-12-11 06:00Z): living villagers speak
        narrator = None  # for themselves; the narrator's words reach no one's memory, and it forgets its own each day
    print(f"narrator: {getattr(narrator, 'model', 'off')}", file=sys.stderr, flush=True)
    hold = None
    if args.script_voice or args.reply_delays:
        if kind != "script":
            raise SystemExit("--script-voice and --reply-delays are for --mind script")
        if args.script_voice:
            if not isinstance(narrator, narrate.LLMNarrator):
                raise SystemExit("--script-voice needs a model narrator (--narrate-url and --narrate-model)")
            mind.voice = narrator
            mind.facts = lambda req: narrate.voice_facts(runner.sim, req.agent_id,
                                                         (req.view.get("occasion") or {}).get("who"))
            print(f"script voice: {narrator.model}", file=sys.stderr, flush=True)
        if args.reply_delays:
            with open(args.reply_delays) as f:
                hold = ReplyHold(json.load(f), f"{args.seed}-{runner.sim.state['tick']}")
    clients = [*(mind.clients() if kind == "llm" else ()), getattr(narrator, "client", None)]
    hear_client = getattr(getattr(mind, "hear", None), "client", None)
    bound_calls(*clients, hear_client)
    if not args.no_warm_up:
        held = []
        if runner.sim._talk_held():  # text-1's two grammars, compiled before the first line is said
            from .llm import schema_for
            from .minds import MindRequest
            held = [("decide", SCHEMAS["decide"])] + [
                (k, schema_for(MindRequest(k, 0, 0, "", "", {"gives": ["food", "nothing"]})))
                for k in ("answer", "hearing" if runner.sim._talk_params()["hands"] else "hear")]
        if runner.sim._come() is not None:  # relay-3: and the grammar of the reading of a player's line
            from .llm import schema_for
            from .minds import MindRequest
            held.append(("asks", schema_for(MindRequest("asks", 0, 0, "", "", {}))))
        for key, k in (("answers", "yesno"), ("hands", "hands")):  # typed-acts: and of the readings of a typed line
            if runner.sim._talk_params()[key]:
                from .llm import schema_for
                from .minds import MindRequest
                held.append((k, schema_for(MindRequest(k, 0, 0, "", "", {}))))
        if runner.sim._talk_params()["buy"]:  # buy-words: and of the reading of a typed line for a wish to buy
            from .llm import schema_for
            from .minds import MindRequest
            held.append(("buy", schema_for(MindRequest("buy", 0, 0, "", "", {}))))
        warm_up([*clients, hear_client], grammars=held)
    for c in clients:
        if c is not None and hasattr(c, "base_url"):
            runner._side("server", model=c.model, max_model_len=model_window(c))
    if routes is not None:
        runner._side("routes", **routes)
    if profile is not None:
        runner._side("profile", **profile)
    try:
        if args.start_tick is not None:
            while runner.sim.state["tick"] < args.start_tick:
                runner.step()
            print(f"stepped to tick {runner.sim.state['tick']}", file=sys.stderr, flush=True)
        asyncio.run(serve(runner, args.host, args.port, args.tps, args.paused, token=args.token,
                          pull_min=None if args.pull_min < 0 else args.pull_min, narrator=narrator,
                          reply_hold=hold))
    except KeyboardInterrupt:
        pass
    finally:
        runner.close()


if __name__ == "__main__":
    main()
