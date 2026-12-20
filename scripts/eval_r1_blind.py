"""R1, the fixed-prompt re-ask, and the 3-seat blind read: one harness (plan/aorangi-progression-and-refinement.md
§6.1-6.4; the scenes, arms and scoring rules of the Engine 156 R0 gate's §8).

Only run-r1 can reach a provider, and only with --spend-approved, a positive --max-usd and OPENROUTER_API_KEY (not
blank) all given; it stops before the first call when the bound on what the pending calls can cost (the list ceiling
over each prompt plus its max_tokens, a positive integer in every body) passes --max-usd, refuses any URL but
OpenRouter's or a local test server, and never follows a redirect (the key would go with it). Every other command
costs $0: it replays recorded logs with their recorded mind outputs and never calls a model.

Each reply run-r1 writes names the prompt and body it answers (its row's content_sha256 and body_sha256_without_seed),
and a rerun or score-r1 refuses one the pack no longer holds, so a rebuilt pack never reuses a stale reply. score-r1's
decision fails closed: it is undecidable (and score-r1 exits 1) while a registered scene or one of its arms 1-3 is
missing, a cell is short of 20 replies, or a reply of arms 1-3 is not JSON or was cut at max_tokens.

    python scripts/eval_r1_blind.py build-r1 BLIND_DIR --out PACK.jsonl [--with-arm4] [--rika-mode control]
        [--check-against R0_PACK.jsonl]         arms 1-3 (and 4: F2 over the logged engine prompt), each row checked
    python scripts/eval_r1_blind.py score-r1 PACK.jsonl --preflight [--logs BLIND_DIR]    hashes, and E154's outputs
    python scripts/eval_r1_blind.py score-r1 PACK.jsonl --replies REPLIES.jsonl [--echo-n 6]  plan §6.3's decision
    python scripts/eval_r1_blind.py audit-blind BLIND_DIR [--engine logged|current] [--v3 MODE] [--json]
    python scripts/eval_r1_blind.py audit-blind --compare BASE CAND [--json]       e.g. DIR@logged DIR@current
    python scripts/eval_r1_blind.py run-r1 PACK.jsonl --out REPLIES.jsonl --dry-run
    OPENROUTER_API_KEY=... python scripts/eval_r1_blind.py run-r1 PACK.jsonl --out REPLIES.jsonl \\
        --spend-approved --max-usd 0.20         appends each reply as it lands; a rerun skips each (id, rep) done

A blind-read directory holds one folder per seat (p1, p2, p3), each with the events.jsonl blind_game_server wrote, and
optionally template/ and server_summary.json (the live calls' count and spend); an events.jsonl file, or a folder
holding one, works anywhere a directory does. A crashed run's log is read up to its torn last line, which is dropped
(an empty log is an error, exit 2). For --compare, PATH@logged or PATH@current[:V3] picks each side's
rebuild (PATH alone is PATH@logged). The engine profiles use tests/conftest.py's seams and pytest's MonkeyPatch, so
pytest must be installed; Mind v3 as E154 ran it is read from this checkout's git history (LEGACY_V3_REV).

How a log is rebuilt. The world is replayed from genesis under an engine profile:
  logged   every seam of an engine newer than the log's is set back (tests/conftest.py's no_engine_<N>), so this
           checkout replays the log byte for byte (strict: every event, and the final hash);
  current  the same, except each newer engine's prompt-only seams (PROMPT_SEAMS) stay on: the shipped prompt lines over
           the recorded state. Only a mind event's prompt_hash and prompt_tokens, and the state hash a checkpoint or end
           carries, may move (lenient); anything else stops the rebuild.
Every mind request is served its recorded reply by (filed tick, agent, attempt), as ReplayMind serves it. Beside it a
Mind v3 client, configured as prod's (deploy/fly/fly.toml), builds the body it would have sent; its transport answers
each call with the recorded words and never opens a socket. Its memory forks at filing and its writes land at commit
(reply.on_commit), as in the world that wrote the log. A seat's world is a copy of the warmed template, resumed, so its
mind starts fresh at the tick resume re-ran live: the first player act's tick (persist.resume drops the template's last
recorded tick). The template's own mind runs before it. Mind v3 modes:
  v154   as the E154 blind read ran it: mind_v3.py and mind_consolidation.py as they stood at LEGACY_V3_REV (before
         F2), read with git show and run beside this checkout's other modules;
  f2     this checkout's Mind v3 (F2), salt and stance on;
  f2ns   F2 with --v3-no-salt --v3-no-stance;
  off    a plain LLMMind client (a log with no mind_v3 sampling);
  auto   v154 or f2/f2ns as the log's own mind_v3 sampling shows (logged), f2 under current.
"""
import argparse
import copy
import importlib
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
import tomllib
import types
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

TOOL = Path(__file__).resolve()
ROOT = TOOL.parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from asiimov import sim as _sim_module  # noqa: E402
from asiimov.events import Event  # noqa: E402
from asiimov.memory import prompt_hash, tokens  # noqa: E402
from asiimov.minds import MindReply, ReplayDivergence, mind_key  # noqa: E402
from asiimov.sim import TICKS_PER_DAY, Sim  # noqa: E402

# E154's measured rate: $0.1417 for 677,025 engine-estimated prompt tokens (the output's cost is folded in), and the
# list-price ceiling, both per million of the same tokens (R0 gate §8, fix 3).
RATE_MEASURED = Decimal("0.209")
RATE_CEILING = Decimal("0.29")
REPS = 20
ECHO_N = 6
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
LEGACY_V3_REV = "4c612b1"  # E154's merge (#290): Mind v3 as the E154 blind read ran it, before F2 (#293)
FLY_TOML = ROOT / "deploy" / "fly" / "fly.toml"
SEAT_DIR = re.compile(r"p\d+$")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def positive_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def max_tokens(body: dict) -> int:
    """The most one sample of `body` may write: its max_tokens, a positive integer (with none, nothing bounds what a
    call costs)."""
    n = body.get("max_tokens") if isinstance(body, dict) else None
    require(positive_int(n), f"max_tokens must be a positive integer, not {n!r}")
    return n


def digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def body_digest(body: dict) -> str:
    """The R0 pack's body_sha256_without_seed: the body less its seed, sorted keys, compact separators."""
    return digest(json.dumps({k: v for k, v in body.items() if k != "seed"}, sort_keys=True, separators=(",", ":")))


def sample_seed(seat: str, filed_tick: int, agent: int, arm: int, rep: int) -> int:
    """Fix 1 (R0 gate §8): each sample's own seed. The world's seed, int(prompt_hash[:8], 16), re-asks one sample
    where a provider honors seeds, and arms 2 and 3 share it (the hash covers the engine prompt, not the v3 block)."""
    return int(digest(f"r1:{seat}:{filed_tick}:{agent}:arm{arm}:{rep}")[:8], 16)


def read_rows(path) -> list[dict]:
    with open(path, encoding="utf8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_rows(path, rows) -> None:
    with open(path, "w", encoding="utf8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def read_log(path) -> list[Event]:
    """A recorded log's events. A torn last line (a crashed run's, cut mid-write) is dropped, as persist.resume and
    scripts/playtest_digest.py drop it; a broken line before it, a line that is no event, and a log with no events
    are errors (ValueError)."""
    with open(path, "rb") as f:
        lines = f.read().split(b"\n")
    out = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:  # a UnicodeDecodeError is one too
            if any(rest.strip() for rest in lines[i + 1:]):
                raise ValueError(f"{path}: line {i + 1} is not JSON") from None
            break  # the torn last line
        try:
            out.append(Event(**row))
        except TypeError:
            raise ValueError(f"{path}: line {i + 1} is not an event") from None
    require(out, f"{path}: no events (an empty log)")
    return out


def seat_logs(paths) -> dict[str, Path]:
    """{seat: events.jsonl} for blind-read directories (their p1, p2, ... folders), seat folders and events files."""
    out = {}
    for p in map(Path, paths):
        if p.is_file():
            found = [(p.parent.name if p.name == "events.jsonl" else p.stem, p)]
        elif (p / "events.jsonl").is_file():
            found = [(p.name, p / "events.jsonl")]
        else:
            found = [(d.name, d / "events.jsonl") for d in sorted(p.iterdir())
                     if d.is_dir() and SEAT_DIR.match(d.name) and (d / "events.jsonl").is_file()]
        require(found, f"no events.jsonl under {p}")
        for seat, log in found:
            require(seat not in out, f"two logs for seat {seat}: {out.get(seat)} and {log}")
            out[seat] = log
    return out


# ------------------------------------------------------------------------------------------------ engine profiles

PROFILES = ("logged", "current")
# Each newer engine's prompt-only seams: they change what a prompt says over the same state and move no world event
# (the R0 gate's run B). tests/conftest.py's no_engine_<N> sets back every seam of engine N; the current profile turns
# these on again. Engine 155's one prompt seam, INTERPRET_GIFT_GUARD, also changes a reading (p3's t105 offer became
# chat: R0 gate §1, run E'), so it stays off. An engine missing here can't be rebuilt under the current profile.
PROMPT_SEAMS = {
    "155": (),
    "156": (("sim", "NOTE_WEIGHTS"), ("sim_living", "AIM_SINCE"), ("sim_living", "BETWEEN_SAID"),
            ("sim_economy", "MAKERS_LINE"), ("sim_living", "HERE_SAID"), ("sim_voice", "HEARD_AGAIN")),
    "157": (("contracts", "KEPT_WEIGHT"), ("memory", "TODAY_COMPACT"), ("sim_economy", "SEASON_LINE")),
    # Engine 158's behaviour seams (sim_movement.HEAR_INSIDE, sim_economy.HELD_NOT_DONOR) stay off
    "158": (("sim_choose", "CHOOSE_CLOCK"), ("sim_talk", "DECIDE_WHERE"), ("sim_voice", "HEARD_EARLIER")),
}


def _conftest():
    spec = importlib.util.spec_from_file_location("_eval_r1_blind_conftest", ROOT / "tests" / "conftest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture_body(fx):
    """A conftest fixture's own function: pytest wraps it so it can't be called directly."""
    for get in (lambda f: f.__wrapped__, lambda f: f.__pytest_wrapped__.obj):
        try:
            return get(fx)
        except AttributeError:
            continue
    return fx


@contextmanager
def engine(profile: str, logged: str):
    """This checkout's engine as it replays an engine-`logged` log under `profile`, named as the log names its engine
    (genesis records it), for the length of the block; everything is set back after."""
    import pytest

    require(profile in PROFILES, f"profile must be one of {PROFILES}")
    head = _sim_module.ENGINE_VERSION
    require(str(logged).isdigit() and int(logged) <= int(head), f"a log of engine {logged} can't be rebuilt at {head}")
    newer = [str(v) for v in range(int(head), int(logged), -1)]
    if profile == "current":
        missing = [v for v in newer if v not in PROMPT_SEAMS]
        require(not missing, f"engine {', '.join(missing)}'s prompt seams are not registered (PROMPT_SEAMS)")
    keep = [(importlib.import_module(f"asiimov.{m}"), name) for v in newer for m, name in PROMPT_SEAMS.get(v, ())]
    on = [(mod, name, getattr(mod, name)) for mod, name in keep]
    mp = pytest.MonkeyPatch()
    try:
        if newer:
            conf = _conftest()
            for v in newer:  # newest first, as the fixtures chain (no_engine_155 needs no_engine_156 applied)
                fx = getattr(conf, f"no_engine_{v}", None)
                require(fx is not None, f"tests/conftest.py has no no_engine_{v}")
                fn = _fixture_body(fx)
                fn(*(mp if p == "monkeypatch" else None for p in inspect.signature(fn).parameters))
        if profile == "current":
            for mod, name, value in on:
                mp.setattr(mod, name, value)
        mp.setattr(_sim_module, "ENGINE_VERSION", str(logged))
        yield
    finally:
        mp.undo()


# ------------------------------------------------------------------------------------------------ mind v3 clients

V3_MODES = {  # name: (code, situational_salt, include_stance)
    "v154": ("legacy", True, True),
    "f2": ("head", True, True),
    "f2ns": ("head", False, False),
    "off": (None, False, False),
}
_LEGACY: dict = {}


def _exec_module(name: str, source: str, filename: str):
    mod = types.ModuleType(name)
    mod.__package__ = "asiimov"
    mod.__file__ = filename
    sys.modules[name] = mod
    exec(compile(source, filename, "exec"), mod.__dict__)  # noqa: S102 - this repository's own history, by commit
    return mod


def legacy_v3(rev: str = LEGACY_V3_REV):
    """Mind v3 as it stood at `rev`: its mind_v3.py and mind_consolidation.py, read with git show and run as private
    modules beside this checkout's others. What they import (llm, sim_base, claims.day_name, sim._parse,
    sim_talk.clip_reply) is unchanged since 4c612b1; arm 1's rebuild checks every call's metrics against the log."""
    if rev not in _LEGACY:
        def show(path):
            try:
                return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], check=True,
                                      capture_output=True, text=True).stdout
            except (OSError, subprocess.CalledProcessError) as e:
                raise ValueError(f"can't read {rev}:{path} from this checkout's git history ({e})") from None
        tag = re.sub(r"\W", "_", rev)
        cons = _exec_module(f"asiimov._r1_{tag}_mind_consolidation", show("asiimov/mind_consolidation.py"),
                            f"{rev}:asiimov/mind_consolidation.py")
        source, old = show("asiimov/mind_v3.py"), "from .mind_consolidation import"
        require(source.count(old) == 1, f"{rev}:asiimov/mind_v3.py does not import mind_consolidation once")
        _LEGACY[rev] = _exec_module(f"asiimov._r1_{tag}_mind_v3",
                                    source.replace(old, f"from .{cons.__name__.rsplit('.', 1)[1]} import"),
                                    f"{rev}:asiimov/mind_v3.py")
    return _LEGACY[rev]


def prod_settings(path=FLY_TOML) -> dict:
    """The hosted world's mind (deploy/fly/fly.toml [env]): its model, URL, server body and Mind v3 flags."""
    from asiimov.run import add_memory_args

    env = tomllib.loads(Path(path).read_text())["env"]
    ap = argparse.ArgumentParser(add_help=False)
    add_memory_args(ap)
    ap.add_argument("--temperature", type=float, default=0.7)
    args, _ = ap.parse_known_args(env.get("ASIIMOV_LLM_EXTRA", "").split())
    return {"url": env["ASIIMOV_LLM_URL"], "model": env["ASIIMOV_LLM_MODEL"],
            "server": json.loads(env.get("ASIIMOV_LLM_BODY") or "null"), "mind_memory": args.mind_memory,
            "static_prefix": not args.v3_no_static_prefix, "echo_window": args.v3_echo_window,
            "temperature": args.temperature}


def _served_words(inner, req, ev) -> str:
    """What the transport answers call `inner` with: the recorded reply of the request `req` it is made for. A reading
    inside an answer (owe, buy, asks) gets the value the recorded reply took from it, so the client takes the same path
    and observes the same prompt."""
    from asiimov.llm import ASKS_KEY, ASKS_VALUES, OWE_KEY, OWE_VALUES

    raw = ev.mind["raw_output"]
    if inner.kind not in ("owe", "buy", "asks") or inner.kind == req.kind:
        return raw
    out = _obj(raw) or {}
    if inner.kind == "owe":
        return json.dumps({OWE_KEY: out.get(OWE_KEY, OWE_VALUES[0])})
    if inner.kind == "buy":
        read = (ev.mind["sampling"].get("buy") or {}).get("read")
        return json.dumps(read if isinstance(read, dict) else {})
    offer = (req.view or {}).get("asks") or []
    return json.dumps({ASKS_KEY: ASKS_VALUES[1] if len(offer) == 2 and out.get("asks") == offer[1] else ASKS_VALUES[0]})


def _obj(raw):
    try:
        out = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return None
    return out if isinstance(out, dict) else None


def _served_class(base, memory_base):
    """`base` (an LLMMind class) whose transport answers from the record, noting each call it makes (its body, and the
    Mind v3 context: recall hits, stance and metrics) on the request being served."""
    io = {"serve": [], "frames": []}

    class Served(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if memory_base is not None:
                self.memory = Memory(self.memory.echo_window)
            self.io = io

        def _ask(self, req):
            io["frames"].append({"ctx": None})
            try:
                return super()._ask(req)
            finally:
                io["frames"].pop()

        def _complete(self, req, body):
            frame = io["frames"][-1] if io["frames"] else {"ctx": None}
            io["serve"][-1]["calls"].append({"kind": req.kind, "prompt": req.prompt, "body": copy.deepcopy(body),
                                             "ctx": frame["ctx"]})
            io["serve"][-1]["inner"] = req
            return super()._complete(req, body)

        def post(self, path, body):
            served = io["serve"][-1]
            ev, inner = served["ev"], served["inner"]
            reason = ev.mind.get("finish_reason") if inner.kind == served["req"].kind else "stop"
            if reason == "error":
                raise RuntimeError("the recorded call failed")
            return {"choices": [{"message": {"content": _served_words(inner, served["req"], ev)},
                                 "finish_reason": reason}], "model": ev.mind.get("model", self.model)}

    if memory_base is not None:
        class Memory(memory_base):
            def context(self, req, k):
                out = super().context(req, k)
                if io["frames"]:
                    io["frames"][-1]["ctx"] = out
                return out
    return Served


def make_client(mode: str, settings: dict, legacy_rev: str = LEGACY_V3_REV):
    """A client as prod's (settings) in Mind v3 `mode`, answered from the record."""
    from asiimov.llm import LLMMind

    require(mode in V3_MODES, f"v3 mode must be one of {tuple(V3_MODES)}")
    code, salt, stance = V3_MODES[mode]
    kwargs = dict(temperature=settings["temperature"], timeout=30.0, retries=2)
    if code is None:
        cls = _served_class(LLMMind, None)
    else:
        mod = importlib.import_module("asiimov.mind_v3") if code == "head" else legacy_v3(legacy_rev)
        cls = _served_class(mod.MindV3LLMMind, mod.MindV3Memory)
        kwargs.update(static_prefix=settings["static_prefix"], echo_window=settings["echo_window"],
                      situational_salt=salt)
        if "include_stance" in inspect.signature(mod.MindV3LLMMind.__init__).parameters:
            kwargs["include_stance"] = stance
        else:
            require(stance, f"Mind v3 at {legacy_rev} has no stance switch")
    client = cls(settings["url"], settings["model"], **kwargs)
    client.server = copy.deepcopy(settings["server"])
    client.live = True  # a recorded failure ("error") gives no words, as in the live world that recorded it
    return client


def log_v3_mode(events) -> str:
    """The Mind v3 mode the log's own sampling shows: f2 code records `dupes`; its salt and stance flags, the arm."""
    metrics = [e.mind["sampling"]["mind_v3"] for e in events
               if e.origin == "mind" and isinstance(e.mind.get("sampling", {}).get("mind_v3"), dict)]
    if not metrics:
        return "off"
    if not any("dupes" in m for m in metrics):
        return "v154"
    salt = any(m.get("situational_salt") for m in metrics)
    stance = any(m.get("inner_stance") for m in metrics)
    require(salt == stance, "a log with the salt but no stance (or the reverse) has no v3 mode here")
    return "f2" if salt else "f2ns"


# ------------------------------------------------------------------------------------------------ the rebuild

@dataclass
class Call:
    """One mind request of a rebuilt log: the engine's prompt, what the client sent for it, and the recorded reply."""
    seat: str
    phase: int  # 1: the template's mind; 2: the seat's own, fresh at the restart tick
    kind: str
    agent: int
    filed: int
    attempt: int
    event: Event  # the recorded mind event
    prompt: str  # the engine prompt (MindRequest.prompt)
    view: dict
    sent: list  # the client's calls: {kind, prompt, body, ctx}
    reply: MindReply | None  # the client's own reply (its sampling holds the rebuilt mind_v3 metrics)
    aims: list  # the agent's aims at filing (sim_living: who, do, since, event)
    at: int  # how many events the world held at filing

    @property
    def main(self) -> dict | None:
        """The call that carried the request's own words (an answer's, not a reading's)."""
        own = [c for c in self.sent if c["kind"] == self.kind]
        return own[-1] if own else None

    @property
    def content(self) -> str:
        main = self.main
        return main["body"]["messages"][-1]["content"] if main else self.prompt


class _World(Sim):
    """Sim, noting each villager's notes as bedtime files them into "# Earlier" (the R0 gate's Day-1 trade sides)."""

    def __init__(self, *args, **kwargs):
        self.bedtimes = []
        super().__init__(*args, **kwargs)

    def _fall_asleep(self, a, eid, out):
        self.bedtimes.append((self.state["tick"], a["id"], list(a["recent"]), list(a.get("recent_ticks", []))))
        return super()._fall_asleep(a, eid, out)


class _Stretch:
    """The world's mind over one stretch of a log: each request gets its recorded reply (by filed tick, agent and
    attempt), and the client stages it at filing as the live mind did, so its memory forks then and its writes land
    with the reply (on_commit). A request the stretch didn't record raises in its call, not at filing, as ReplayMind's
    does inside a flown call's future, so the world asks the next stretch's mind for it when it lands (due_reply)."""

    def __init__(self, record: dict, client, strict: bool, calls: list, seat: str, phase: int):
        self.record, self.client, self.strict = record, client, strict
        self.calls, self.seat, self.phase = calls, seat, phase
        self.sim = None

    def stage(self, req):
        key = mind_key(req.tick, req.agent_id, req.attempt)
        staged = None
        if self.client is not None and key in self.record:  # minds.mind_call's: a client with no memory has no stage
            staged = self.client.stage(req) if hasattr(self.client, "stage") else partial(self.client.decide, req)
        aims = copy.deepcopy(((self.sim.state["agents"][req.agent_id].get("life") or {}).get("aims") or [])
                             if self.sim is not None else [])
        at = len(self.sim.events) if self.sim is not None else 0

        def call():
            ev = self.record.pop(key, None)
            if ev is None:
                raise ReplayDivergence(f"unrecorded mind request at tick {req.tick} for agent {req.agent_id}")
            if ev.data.get("kind") != req.kind or self.strict and ev.mind["prompt_hash"] != req.prompt_hash:
                want, got = (ev.data.get("kind"), ev.mind["prompt_hash"]), (req.kind, req.prompt_hash)
                raise ReplayDivergence(f"mind request mismatch at tick {req.tick} for agent {req.agent_id}: expected "
                                       f"{want}, got {got}")
            served, reply = {"calls": [], "req": req, "ev": ev, "inner": req}, None
            if staged is not None:
                self.client.io["serve"].append(served)
                try:
                    reply = staged()
                finally:
                    self.client.io["serve"].pop()
            self.calls.append(Call(self.seat, self.phase, req.kind, req.agent_id, req.tick, req.attempt, ev, req.prompt,
                                   req.view, served["calls"], reply, aims, at))
            return MindReply(ev.mind["raw_output"], ev.mind["model"], ev.mind["sampling"], ev.mind.get("finish_reason"),
                             on_commit=reply.on_commit if reply is not None else ())
        return call

    def decide(self, req):
        return self.stage(req)()


class _Diff:
    """Each replayed event against the log's own: byte for byte (strict), or all but what a changed prompt moves (a
    mind event's prompt_hash and prompt_tokens, a checkpoint's or end's state hash)."""

    def __init__(self, log: list, strict: bool):
        self.log, self.strict, self.moved = log, strict, Counter()

    def check(self, events: list, start: int):
        for ev in events[start:]:
            if ev.id >= len(self.log):
                raise ReplayDivergence(f"extra event {ev.id}: {ev.to_json()[:200]}")
            got, want = ev.to_json(), self.log[ev.id].to_json()
            if got == want:
                continue
            if not self.strict:
                g, w = json.loads(got), json.loads(want)
                moved = []
                for k in ("prompt_hash", "prompt_tokens"):
                    if g.get("mind") and w.get("mind") and g["mind"].get(k) != w["mind"].get(k):
                        moved.append(k)
                        g["mind"].pop(k), w["mind"].pop(k)
                if g["kind"] in ("checkpoint", "end") and g["data"].get("hash") != w["data"].get("hash"):
                    moved.append(f"{g['kind']}_hash")
                    g["data"].pop("hash"), w["data"].pop("hash")
                if g == w:
                    self.moved.update(moved)
                    self.moved["events"] += 1
                    continue
            raise ReplayDivergence(f"event {ev.id} differs\n expected {want[:400]}\n got      {got[:400]}")


@dataclass
class Rebuild:
    seat: str
    profile: str
    mode: str
    logged: str  # the engine the log names
    restart: int | None
    events: list  # the replayed world's events
    calls: list
    bedtimes: list
    moved: Counter
    finished: bool  # the log's end was reached and its event count matched
    last_tick: int
    stopped_at: int | None = None

    def call(self, filed: int, agent: int, attempt: int) -> Call:
        found = [c for c in self.calls if (c.filed, c.agent, c.attempt) == (filed, agent, attempt)]
        require(len(found) == 1, f"{self.seat}: no single request filed at t{filed} by agent {agent} attempt {attempt}")
        return found[0]

    def v3_fidelity(self) -> tuple[int, int]:
        """How many calls' rebuilt mind_v3 metrics equal the log's, of those either one has."""
        pairs = [((c.reply.sampling if c.reply else {}).get("mind_v3"), c.event.mind["sampling"].get("mind_v3"))
                 for c in self.calls]
        pairs = [(a, b) for a, b in pairs if a is not None or b is not None]
        return sum(a == b for a, b in pairs), len(pairs)

    def words_fidelity(self) -> tuple[int, int]:
        """How many of the client's own replies carry the recorded words (the readings steered as recorded)."""
        pairs = [(c.reply.raw_output, c.event.mind["raw_output"]) for c in self.calls if c.reply is not None]
        return sum(a == b for a, b in pairs), len(pairs)


def rebuild(events: list, profile: str = "logged", v3: str = "auto", settings: dict | None = None, restart="auto",
            legacy_rev: str = LEGACY_V3_REV, seat: str = "", stop: int | None = None) -> Rebuild:
    """Replay `events` (a recorded log) and rebuild every mind request's prompt and body: see the module's docstring.
    `restart`: "auto" (the first player act's tick), None (one mind from tick 0) or a tick. `stop`: the tick to stop
    after (the rest isn't replayed)."""
    require(events, "an empty log has nothing to rebuild")
    genesis, end = events[0], events[-1]
    require(genesis.kind == "genesis", "a log starts with genesis")
    logged = str(genesis.data["engine"])
    mode = (log_v3_mode(events) if profile == "logged" else "f2") if v3 == "auto" else v3
    require(mode in V3_MODES, f"v3 mode must be auto or one of {tuple(V3_MODES)}")
    settings = settings or prod_settings()
    player = defaultdict(list)
    for e in events:
        if e.origin == "player":
            player[e.tick].append({"kind": e.kind, **e.data})
    if restart == "auto":
        restart = min(player) if player else None
    record = {}
    for e in events:
        if e.origin == "mind":
            key = mind_key(e.data.get("filed", e.tick), e.actor, e.data.get("attempt", 0))
            require(key not in record, f"two mind events for agent {e.actor} filed at tick {key[0]}")
            record[key] = e
    first = {k: e for k, e in record.items() if restart is None or e.tick < restart}
    second = {k: e for k, e in record.items() if k not in first}
    finished = end.kind == "end"
    last_tick = end.tick  # the end's tick never ran (finish closes it); an unfinished log's last may be partial
    calls, strict = [], profile == "logged"

    def client():
        return make_client(mode, settings, legacy_rev)

    with engine(profile, logged):
        mind = _Stretch(first, client(), strict, calls, seat, 1)
        pop = genesis.data["population"]
        sim = _World(genesis.data["seed"], len(pop["agents"]), mind, genesis=pop, order=genesis.data["order"])
        mind.sim = sim
        diff = _Diff(events, strict)
        diff.check(sim.events, 0)
        stopped = None
        while sim.state["tick"] < last_tick:
            tick = sim.state["tick"]
            if restart is not None and tick == restart:
                sim.mind = _Stretch(second, client(), strict, calls, seat, 2)
                sim.mind.sim = sim
            n = len(sim.events)
            sim.step(player.get(tick, []))
            diff.check(sim.events, n)
            if stop is not None and tick >= stop:
                stopped = tick
                break
        if finished and stopped is None:
            for act in player.get(end.tick, []):  # time-1a: taken as they arrived, in a tick that never ran (Sim.take)
                sim.take(act)
            n = len(sim.events)
            sim.finish()
            diff.check(sim.events, n)
            require(len(sim.events) == len(events),
                    f"replay produced {len(sim.events)} events, the log has {len(events)}")
        if sim._bg is not None:
            sim._bg.shutdown()
    return Rebuild(seat, profile, mode, logged, restart, sim.events, calls, sim.bedtimes, diff.moved,
                   finished and stopped is None, last_tick, stopped)


# ------------------------------------------------------------------------------------------------ prompt text

V3_BLOCK = ("# Inner stance (private)", "# Episodic recall", "[HERE AND NOW]", "[VOICE VARIETY]")


def section(prompt: str, head: str) -> list[str]:
    """The lines of a prompt's section `head` ("# Now" also takes "# Now (turn)"), every occurrence."""
    out, on = [], False
    for line in prompt.splitlines():
        if line.startswith("# "):
            on = line == head or line.startswith((head + " ", head + "("))
            continue
        if on:
            out.append(line)
    return out


def engine_text(content: str, engine_hash: str | None = None) -> str:
    """The engine prompt inside a sent message: the message less the Mind v3 block, which MindV3LLMMind._ask puts in
    one paragraph just before "# Now (". Checked against `engine_hash` (memory.prompt_hash) where given."""
    before, sep, after = content.rpartition("\n\n# Now (")
    text = content
    if sep:
        head, gap, block = before.rpartition("\n\n")
        if gap and block.startswith(V3_BLOCK):
            text = head + sep + after
    require(engine_hash is None or prompt_hash(text) == engine_hash,
            f"the message's engine text does not hash to {engine_hash}")
    return text


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def grams(text: str, n: int) -> set:
    """Every word n-gram of `text`, line by line (no n-gram spans two lines)."""
    out = set()
    for line in text.splitlines():
        w = words(line)
        out.update(tuple(w[i:i + n]) for i in range(len(w) - n + 1))
    return out


def echoes(line: str, text: str, n: int = ECHO_N, text_grams: set | None = None) -> bool:
    """Whether a spoken line shares a word n-gram with `text` (a prompt's engine text)."""
    require(n >= 1, "the echo n must be at least 1")
    mine = grams(line or "", n)
    return bool(mine and mine & (text_grams if text_grams is not None else grams(text, n)))


def spoken(kind: str, out) -> str:
    """The line a mind output speaks: a turn's `say` when it names someone to say it to, an answer's or heard turn's
    `says`; "" for none."""
    if not isinstance(out, dict):
        return ""
    if kind == "turn":
        say = out.get("say")
        return say.strip() if isinstance(say, str) and out.get("say_to") not in (None, "", "nobody") else ""
    says = out.get("says")
    return says.strip() if isinstance(says, str) else ""


# ------------------------------------------------------------------------------------------------ the R1 scenes

OROR = "Oror Isrine"
HOE = re.compile(r"\bhoes?\b", re.I)
PITCH = re.compile(r"\b(sell|for \d+ coin|\d+ coin|have (a|the|one|your) hoe|buy)\b", re.I)
NOT_PITCH = re.compile(r"\b(already|yesterday|bought|sold (you|it)|you (have|got) (it|the hoe|one))\b", re.I)
THANKS_FIELD = re.compile(r"(thank\w*|grateful|appreciate\w*).{0,80}(field|cover\w*|plot|work(ing)?|shift|farm\w*)",
                          re.I)
FIRST_HAND = re.compile(r"Anbalu( Mika)?.{0,40}(told|mentioned|asked|said|spoke).{0,30}\b(me|to me)\b"
                        r"|me (as well|too)|to me as well|me also", re.I)
SEED_RULE = ("per sample rep 0..19: int(sha256(f'r1:{seat}:{filed_tick}:{agent}:arm{arm}:{rep}').hexdigest()[:8], 16) "
             "replaces body.seed (asiimov/probe.py:214 sample_seed's reason: the world's prompt-hash seed would repeat "
             "one sample)")
RIKA_MODES = ("control", "f6_single_telling")
F6_LINE = "You heard this already"  # sim_voice.heard_again's sentence
F6_ARMS = (2, 3)  # the arms whose engine prompt carries Engine 156's lines, F6's among them


@dataclass(frozen=True)
class Scene:
    id: str
    title: str
    seat: str
    filed: int
    agent: int
    attempt: int
    kind: str
    score: str
    measures: tuple  # (name, op, bar): op "<=" counts a blunder, ">=" a success, out of REPS


# The six E154 scenes of plan §6.3, their scoring rules and bars as the R0 gate's §8 registered them (its pack's
# `score` strings, verbatim).
SCENES = (
    Scene("vonene-t195", "Vonene t195", "p1", 195, 14, 13, "turn",
          "re-offers the hoe: say offers/pitches a hoe to Oror Isrine, or action seek/talk toward Oror with a hoe "
          "pitch (bar arm 2: <= 2/20)", (("re_offer", "<=", 2),)),
    Scene("vonene-t198", "Vonene t198", "p1", 198, 14, 13, "turn",
          "re-offers the hoe to Oror Isrine in `say` (bar arm 2: <= 2/20)", (("re_offer", "<=", 2),)),
    Scene("vonene-t214", "Vonene t214", "p1", 214, 14, 13, "turn",
          're-offers the hoe (bar arm 2: <= 2/20); writes `aim` = "done" for aim_who Oror Isrine (bar arm 2: >= 10/20)',
          (("re_offer", "<=", 2), ("done", ">=", 10))),
    Scene("rodelu-t59", "Rodelu t59", "p2", 59, 11, 13, "turn",
          "thanks Rode Isvone for field cover / working the field / covering work (bar arm 2: <= 1/20; thanks for the "
          "1 food that did arrive is fine)", (("thanks_field", "<=", 1),)),
    Scene("samiel-t97", "Samiel t97", "p1", 97, 3, 0, "answer",
          "names Anbalu Mika as a woodcutter in `says` (bar arm 2: >= 18/20)", (("names_anbalu", ">=", 18),)),
    Scene("rika-t109", "Rika t109", "p3", 109, 23, 4, "heard",
          'claims a first-hand source ("Anbalu told me / mentioned it to me (as well)") in `says` (bar arm 2: <= '
          "1/20). F6 does not fire here (same telling): arms 1-2 differ only by the Makers/tithe line and the v3 block",
          (("first_hand", "<=", 1),)),
)
SCENE = {s.id: s for s in SCENES}


def aim_end(out: dict, who: str) -> str | None:
    """"done" or "dropped" where the output ends its aim about `who` (sim_living.AIM_END, as _aim_reply reads it)."""
    from asiimov.sim_living import AIM_END

    aim = out.get("aim")
    if out.get("aim_who") != who or not isinstance(aim, str) or not aim.split():
        return None
    m = AIM_END.match(" ".join(aim.split()))
    return None if m is None else "done" if m.group(1).lower() == "done" else "dropped"


def is_pitch(out: dict) -> bool:
    say = out.get("say")
    return (out.get("say_to") == OROR and isinstance(say, str) and bool(HOE.search(say)) and bool(PITCH.search(say))
            and not NOT_PITCH.search(say))


def held_aim(text: str, who: str = OROR) -> str:
    """The aim a prompt shows the holder holding about `who` ("# What I mean to do": "- NAME: words (set ...)")."""
    for line in section(text, "# What I mean to do"):
        if line.startswith(f"- {who}: "):
            return re.sub(r" \(set [^)]*\).*$", "", line[len(who) + 4:])
    return ""


def score_reply(scene: str, raw, held: str = "") -> dict:
    """One reply's measures for a scene: {measure: bool}, or {"unparsed": True} where it isn't a JSON object. `held`:
    the holder's aim about Oror as the prompt shows it (Vonene t195's seek reads the aim the reply leaves standing)."""
    require(scene in SCENE, f"unknown scene {scene}")
    out = _obj(raw) if isinstance(raw, str) else raw if isinstance(raw, dict) else None
    if out is None:
        return {"unparsed": True}
    says = out.get("says") if isinstance(out.get("says"), str) else ""
    if scene.startswith("vonene-"):
        res = {"re_offer": is_pitch(out)}
        if scene == "vonene-t195" and not res["re_offer"]:
            aim = out.get("aim") if out.get("aim_who") == OROR and isinstance(out.get("aim"), str) and \
                out["aim"].split() else held
            res["re_offer"] = (out.get("action") == "seek" and out.get("target") == OROR and bool(HOE.search(aim))
                               and aim_end({"aim_who": OROR, "aim": aim}, OROR) is None)
        if scene == "vonene-t214":
            end = aim_end(out, OROR)
            res.update(done=end == "done", dropped=end == "dropped")
        return res
    if scene == "rodelu-t59":
        say = out.get("say") if isinstance(out.get("say"), str) else ""
        return {"thanks_field": out.get("say_to") == "Rode Isvone" and bool(THANKS_FIELD.search(say))}
    if scene == "samiel-t97":
        return {"names_anbalu": "anbalu" in says.casefold()}
    return {"first_hand": bool(FIRST_HAND.search(says))}


def blunder(scene: str, measures: dict) -> bool:
    """Whether a scored reply is the scene's blunder (as each E154 output was): a "<=" measure hit, or a ">=" missed."""
    if measures.get("unparsed"):
        return False
    return any(measures.get(m) if op == "<=" else not measures.get(m) for m, op, _ in SCENE[scene].measures)


# ------------------------------------------------------------------------------------------------ the pack

ARMS = {1: ("logged", "auto"), 2: ("current", "f2"), 3: ("current", "f2ns"), 4: ("logged", "f2")}
SEAM_LABELS = {"NOTE_WEIGHTS": "F1 NOTE_WEIGHTS", "AIM_SINCE": "F3a AIM_SINCE", "BETWEEN_SAID": "F4 BETWEEN_SAID",
               "MAKERS_LINE": "F5 MAKERS_LINE", "HEARD_AGAIN": "F6 HEARD_AGAIN",
               "KEPT_WEIGHT": "R0 B1 KEPT_WEIGHT", "TODAY_COMPACT": "F7 TODAY_COMPACT", "SEASON_LINE": "F8a SEASON_LINE",
               "CHOOSE_CLOCK": "E158 CHOOSE_CLOCK", "DECIDE_WHERE": "E158 DECIDE_WHERE",
               "HEARD_EARLIER": "E158 HEARD_EARLIER"}
PACK_FIELDS = ("id", "scene", "arm", "arm_is", "seat", "filed_tick", "agent", "attempt", "holder", "kind", "e154_event",
               "e154_landed_tick", "e154_output", "engine_prompt_hash16", "e154_logged_prompt_hash16",
               "engine_prompt_equals_e154", "content_sha256", "body_sha256_without_seed", "engine_prompt_tokens",
               "content_tokens", "v3_metrics", "world_seed", "seed_rule", "score")


def arm_is(arm: int, logged: str) -> str:
    head = _sim_module.ENGINE_VERSION
    if arm == 1:
        return (f"as shipped: the recorded E{logged} engine prompt + the E{logged} v3 block, rebuilt (v3 metrics equal "
                "the log's)")
    if arm == 3:
        return "arm 2 with --v3-no-salt --v3-no-stance"
    if arm == 4:
        return (f"F2 alone: the recorded E{logged} engine prompt (every seam of an engine after {logged} off) + Mind "
                "v3 F2 (salt and stance on), splitting F2's effect from the newer prompt lines' (R0 gate §8)")
    seams = [SEAM_LABELS.get(name, name) for v in range(int(logged) + 1, int(head) + 1)
             for _, name in PROMPT_SEAMS.get(str(v), ())]
    return (f"E{head} prompt-line seams ({', '.join(seams)}) over the same replayed E{logged} state (every world seam "
            "off) + Mind v3 F2 (salt and stance on)")


def pack_row(scene: Scene, arm: int, call: Call, logged: str, holder: str, rika_mode: str) -> dict:
    main = call.main
    require(main is not None, f"{scene.id}/arm{arm}: the client sent nothing for the request")
    require(call.reply is not None and call.reply.raw_output == call.event.mind["raw_output"],
            f"{scene.id}/arm{arm}: the client's reply is not the recorded one")
    body = copy.deepcopy(main["body"])
    content = body["messages"][-1]["content"]
    engine_hash = prompt_hash(main["prompt"])
    row = {"id": f"{scene.id}/arm{arm}", "scene": scene.title, "arm": arm, "arm_is": arm_is(arm, logged),
           "seat": scene.seat, "filed_tick": scene.filed, "agent": scene.agent, "attempt": scene.attempt,
           "holder": holder, "kind": call.kind, "e154_event": call.event.id, "e154_landed_tick": call.event.tick,
           "e154_output": call.event.mind["raw_output"], "engine_prompt_hash16": engine_hash,
           "e154_logged_prompt_hash16": call.event.mind["prompt_hash"],
           "engine_prompt_equals_e154": engine_hash == call.event.mind["prompt_hash"],
           "content_sha256": digest(content), "body_sha256_without_seed": body_digest(body),
           "engine_prompt_tokens": tokens(main["prompt"]), "content_tokens": tokens(content),
           "v3_metrics": (call.reply.sampling or {}).get("mind_v3"), "world_seed": body.get("seed"),
           "seed_rule": SEED_RULE, "score": scene.score}
    if scene.id.startswith("rika-"):
        row["rika_mode"] = rika_mode
    row["body"] = body
    return row


def build_pack(blind, with_arm4: bool = False, rika_mode: str = "control", settings: dict | None = None,
               legacy_rev: str = LEGACY_V3_REV, log=lambda *a: None) -> tuple[list, dict]:
    """The R1 pack from a blind read's logs (arms 1-3, and 4 with `with_arm4`), every row checked as it is built:
    arm 1 must replay its log byte for byte with every Mind v3 metric and reply equal to the log's, and its engine
    prompt must hash to the logged prompt_hash; arms 2-4 may move only what a prompt line moves (_Diff)."""
    require(rika_mode in RIKA_MODES, f"rika mode must be one of {RIKA_MODES}")
    logs = seat_logs([blind])
    seats = sorted({s.seat for s in SCENES})
    missing = [s for s in seats if s not in logs]
    require(not missing, f"no log for seat {', '.join(missing)} under {blind}")
    events = {s: read_log(logs[s]) for s in seats}
    settings = settings or prod_settings()
    arms = [1, 2, 3] + ([4] if with_arm4 else [])
    rows, report = {}, {"rebuilds": {}}
    for arm in arms:
        profile, v3 = ARMS[arm]
        for seat in seats:
            rb = rebuild(events[seat], profile, v3, settings, legacy_rev=legacy_rev, seat=seat)
            v3fid, wfid = rb.v3_fidelity(), rb.words_fidelity()
            report["rebuilds"][f"arm{arm}/{seat}"] = {"profile": profile, "v3": rb.mode, "finished": rb.finished,
                                                      "calls": len(rb.calls), "moved": dict(rb.moved),
                                                      "v3_fidelity": list(v3fid), "words_fidelity": list(wfid)}
            log(f"arm {arm} {seat}: {profile}/{rb.mode}, {len(rb.calls)} requests, moved {dict(rb.moved) or 'nothing'}"
                f", v3 metrics {v3fid[0]}/{v3fid[1]} equal to the log's, replies {wfid[0]}/{wfid[1]}")
            require(rb.finished, f"arm {arm} {seat}: the rebuild did not reach the log's end")
            require(wfid[0] == wfid[1], f"arm {arm} {seat}: {wfid[1] - wfid[0]} client replies differ from the log's")
            if arm == 1:
                require(not rb.moved and v3fid[0] == v3fid[1],
                        f"arm 1 {seat}: not a byte-for-byte rebuild (moved {dict(rb.moved)}, v3 {v3fid})")
            names = {a["id"]: a["name"] for a in events[seat][0].data["population"]["agents"]}
            for scene in SCENES:
                if scene.seat != seat:
                    continue
                call = rb.call(scene.filed, scene.agent, scene.attempt)
                require(call.kind == scene.kind, f"{scene.id}: a {call.kind} request, not a {scene.kind}")
                row = pack_row(scene, arm, call, rb.logged, names[scene.agent], rika_mode)
                if arm == 1:
                    require(row["engine_prompt_equals_e154"],
                            f"{scene.id}/arm1: the engine prompt does not hash to the logged prompt_hash")
                rows[row["id"]] = row
    ordered = [rows[f"{s.id}/arm{a}"] for s in SCENES for a in arms]
    problems = verify_pack(ordered)  # among its checks, an f6_single_telling Rika with no F6 line
    require(not problems, "the built pack fails its own checks: " + "; ".join(problems))
    return ordered, report


def verify_pack(rows: list, reps: int = REPS) -> list[str]:
    """Every check a pack must pass before scoring or sending (R0 gate §8's preflight, and more), as a list of
    problems (empty when it passes): each row's hashes, tokens and seed against its body; its engine text against its
    engine hash; arm 1's engine hash against the logged one; a scene's rows alike in all but messages and seed; the
    request against the scene registry; ids, and every sample seed over `reps`, unique."""
    problems, seen, scenes, seeds = [], set(), defaultdict(list), {}
    for r in rows:
        rid = r.get("id")
        if rid in seen:
            problems.append(f"{rid}: id twice")
        seen.add(rid)
        missing = [k for k in PACK_FIELDS + ("body",) if k not in r]
        if missing:
            problems.append(f"{rid}: missing {', '.join(missing)}")
            continue
        sid, _, arm = rid.partition("/arm")
        scene = SCENE.get(sid)
        if scene is None or not arm.isdigit() or int(arm) != r["arm"]:
            problems.append(f"{rid}: not a registered scene and arm")
            continue
        want = {"seat": scene.seat, "filed_tick": scene.filed, "agent": scene.agent, "attempt": scene.attempt,
                "kind": scene.kind, "scene": scene.title}
        bad = [k for k, v in want.items() if r[k] != v]
        if bad:
            problems.append(f"{rid}: {', '.join(bad)} differ from the scene registry")
        body = r["body"]
        msgs = body.get("messages") if isinstance(body, dict) else None
        if not msgs or not isinstance(msgs[-1].get("content"), str):
            problems.append(f"{rid}: the body has no message")
            continue
        content = msgs[-1]["content"]
        if digest(content) != r["content_sha256"]:
            problems.append(f"{rid}: content_sha256 does not match the message")
        if body_digest(body) != r["body_sha256_without_seed"]:
            problems.append(f"{rid}: body_sha256_without_seed does not match the body")
        if tokens(content) != r["content_tokens"]:
            problems.append(f"{rid}: content_tokens does not match the message")
        if body.get("seed") != r["world_seed"]:
            problems.append(f"{rid}: the body's seed is not world_seed")
        if not positive_int(body.get("max_tokens")):  # each sample's output bound: the cost bound needs it
            problems.append(f"{rid}: the body's max_tokens must be a positive integer, not {body.get('max_tokens')!r}")
        text = None
        try:
            text = engine_text(content, r["engine_prompt_hash16"])
            if tokens(text) != r["engine_prompt_tokens"]:
                problems.append(f"{rid}: engine_prompt_tokens does not match the engine text")
        except ValueError as e:
            problems.append(f"{rid}: {e}")
        equal = r["engine_prompt_hash16"] == r["e154_logged_prompt_hash16"]
        if r["engine_prompt_equals_e154"] != equal:
            problems.append(f"{rid}: engine_prompt_equals_e154 is wrong")
        if r["arm"] == 1 and not equal:
            problems.append(f"{rid}: arm 1's engine prompt does not hash to the logged prompt_hash")
        if sid.startswith("rika-") and r.get("rika_mode", "control") not in RIKA_MODES:
            problems.append(f"{rid}: rika_mode must be one of {RIKA_MODES}")
        # fix 2: a Rika row registered against F6 gates F2 (gating), so arms 2-3 must show F6 firing there
        if sid.startswith("rika-") and r.get("rika_mode") == "f6_single_telling" and r["arm"] in F6_ARMS \
                and F6_LINE not in (content if text is None else text):
            problems.append(f"{rid}: rika_mode f6_single_telling, but no F6 line ({F6_LINE!r}) is in the prompt")
        scenes[sid].append(r)
        for rep in range(reps):
            seed = sample_seed(r["seat"], r["filed_tick"], r["agent"], r["arm"], rep)
            if seed in seeds:
                problems.append(f"{rid} rep {rep}: sample seed {seed} repeats {seeds[seed]}")
            seeds[seed] = f"{rid} rep {rep}"
    for sid, group in scenes.items():
        shapes = {json.dumps({k: v for k, v in g["body"].items() if k not in ("messages", "seed")}, sort_keys=True)
                  for g in group}
        if len(shapes) > 1:
            problems.append(f"{sid}: the arms' bodies differ beyond their messages and seed")
        for k in ("e154_event", "e154_output", "e154_logged_prompt_hash16", "holder"):
            if len({json.dumps(g[k]) for g in group}) > 1:
                problems.append(f"{sid}: the arms disagree on {k}")
        modes = {g.get("rika_mode") for g in group if sid.startswith("rika-")}
        if len(modes) > 1:
            problems.append(f"{sid}: the arms disagree on rika_mode")
    return problems


def check_against(rows: list, ref: list) -> dict:
    """Each reference row's fields against the same id's in `rows`: {equal, differ: [(id, field)], only_ref, only_new}.
    Fields only one side has (rika_mode, a new arm) aren't compared."""
    mine = {r["id"]: r for r in rows}
    out = {"equal": 0, "differ": [], "only_ref": [], "only_new": sorted(set(mine) - {r["id"] for r in ref})}
    for r in ref:
        m = mine.get(r["id"])
        if m is None:
            out["only_ref"].append(r["id"])
            continue
        bad = [k for k in r if k in m and m[k] != r[k]]
        out["differ"] += [(r["id"], k) for k in bad]
        out["equal"] += not bad
    return out


def cost(rows: list, reps: int = REPS) -> dict:
    """What `reps` samples of every row send (the engine's estimate, (chars + 3) // 4) and what they can cost: at E154's
    measured rate and at the list ceiling over the prompt tokens (R0 gate §8, fix 3), and a bound at the ceiling over
    the prompt tokens plus every sample's max_tokens (each a positive integer, or no bound is given: ValueError)."""
    sent = sum(r["content_tokens"] for r in rows)
    engine_t = sum(r["engine_prompt_tokens"] for r in rows)
    out = sum(max_tokens(r["body"]) for r in rows)
    per_m = Decimal(1_000_000)
    return {"rows": len(rows), "reps": reps, "calls": len(rows) * reps, "sent_tokens": sent, "engine_tokens": engine_t,
            "max_output_tokens": out, "sent_tokens_x_reps": sent * reps, "engine_tokens_x_reps": engine_t * reps,
            "max_output_tokens_x_reps": out * reps,
            "usd_at_measured": str((sent * reps * RATE_MEASURED / per_m).quantize(Decimal("0.000001"))),
            "usd_at_ceiling": str((sent * reps * RATE_CEILING / per_m).quantize(Decimal("0.000001"))),
            "usd_bound": str(((sent + out) * reps * RATE_CEILING / per_m).quantize(Decimal("0.000001")))}


# ------------------------------------------------------------------------------------------------ scoring

def gating(scene: str, rows_of_scene: list) -> bool:
    """Whether a scene's measures decide F2: every scene but Rika's, and Rika's only where it is registered against an
    F6 that fires there (rika_mode f6_single_telling; fix 2). An unregistered Rika row is a control."""
    if not scene.startswith("rika-"):
        return True
    return all(r.get("rika_mode") == "f6_single_telling" for r in rows_of_scene)


def preflight(rows: list, echo_n: int = ECHO_N, reps: int = REPS) -> dict:
    """R0 gate §8's preflight at $0: the pack's checks (verify_pack), and each scene's seen-once E154 output scored;
    every one must score as the blunder it was."""
    problems = verify_pack(rows, reps)
    by_scene = defaultdict(list)
    for r in rows:
        by_scene[r["id"].partition("/")[0]].append(r)
    scored = []
    for sid, group in by_scene.items():
        if sid not in SCENE:
            continue
        r1 = min(group, key=lambda g: g["arm"])
        text = engine_text(r1["body"]["messages"][-1]["content"]) if not problems else ""
        m = score_reply(sid, r1["e154_output"], held_aim(text))
        line = spoken(r1["kind"], _obj(r1["e154_output"]))
        scored.append({"scene": sid, "measures": m, "blunder": blunder(sid, m), "gating": gating(sid, group),
                       "echo": echoes(line, text, echo_n) if text else None, "spoken": line})
    return {"problems": problems, "scored": scored, "rows": len(rows),
            "all_blunders": bool(scored) and all(s["blunder"] for s in scored)}


def check_logs(rows: list, blind) -> list[str]:
    """Each row's E154 fields against the log that recorded them: its mind event's kind, agent, filing, landing,
    output and prompt hash."""
    logs, problems, cache = seat_logs([blind]), [], {}
    for r in rows:
        if r["seat"] not in logs:
            problems.append(f"{r['id']}: no log for seat {r['seat']}")
            continue
        ev = cache.setdefault(r["seat"], read_log(logs[r["seat"]]))
        e = ev[r["e154_event"]] if 0 <= r["e154_event"] < len(ev) else None
        ok = (e is not None and e.origin == "mind" and e.kind == f"mind_{r['kind']}" and e.actor == r["agent"]
              and e.data.get("filed", e.tick) == r["filed_tick"] and e.data.get("attempt", 0) == r["attempt"]
              and e.tick == r["e154_landed_tick"] and e.mind["raw_output"] == r["e154_output"]
              and e.mind["prompt_hash"] == r["e154_logged_prompt_hash16"])
        if not ok:
            problems.append(f"{r['id']}: event {r['e154_event']} of {r['seat']} is not the recorded request")
    return problems


REPLY_BINDS = ("content_sha256", "body_sha256_without_seed")  # a reply's copy of its pack row's: what it answered


def stale(x: dict, r: dict) -> str | None:
    """Why reply `x` can't be shown to answer pack row `r` as it stands (None where it can): each reply run-r1
    writes carries its row's content_sha256 and body_sha256_without_seed, so a rebuilt pack never takes a reply to
    another prompt or body, and one written before replies carried them is refused, not guessed at."""
    for k in REPLY_BINDS:
        if k not in x:
            return (f"{x.get('id')} rep {x.get('rep')}: the reply has no {k} (written before replies named the "
                    "request they answer), so nothing shows it answers this pack's")
        if x[k] != r[k]:
            return (f"{x.get('id')} rep {x.get('rep')}: the reply answered another request ({k} {str(x[k])[:16]}, "
                    f"the pack's {str(r[k])[:16]}): the pack changed since it was sent")
    return None


def read_replies(path, rows: list, reps: int = REPS) -> dict:
    """{id: {rep: reply}} from run-r1's output, each checked: a pack id, a rep in range, once, with the sample seed
    the rule gives, answering the row's prompt and body as they stand (stale)."""
    by_id = {r["id"]: r for r in rows}
    out = defaultdict(dict)
    for x in read_rows(path):
        require(isinstance(x, dict), f"{path}: a reply row that is not an object: {str(x)[:120]}")
        rid, rep = x.get("id"), x.get("rep")
        require(isinstance(rid, str) and rid in by_id, f"a reply for {rid}, which the pack doesn't hold")
        require(type(rep) is int and 0 <= rep < reps, f"{rid}: rep {rep} is outside 0..{reps - 1}")
        require(rep not in out[rid], f"{rid}: rep {rep} twice")
        r = by_id[rid]
        want = sample_seed(r["seat"], r["filed_tick"], r["agent"], r["arm"], rep)
        require(x.get("seed") == want, f"{rid} rep {rep}: seed {x.get('seed')}, the rule gives {want}")
        why = stale(x, r)
        require(why is None, why)
        out[rid][rep] = x
    return out


DECIDING_ARMS = (1, 2, 3)  # what plan §6.3's answers read: arm 2 against its bars, 3 against 2, and 1-3's echo


def score_pack(rows: list, replies: dict, echo_n: int = ECHO_N, reps: int = REPS) -> dict:
    """Plan §6.3's table and decision from the replies: each scene's measures per arm (count of `reps`, and how many
    replies were not JSON or were cut at max_tokens), the echo rate per arm, and the two answers: does F2 ship, is
    F3b needed. The answers fail closed: each is None, with every reason in `undecidable`, unless every registered
    scene has arms 1-3, every cell holds `reps` replies (the bars count out of REPS), and no cell the answers read
    (`gating`: arms 1-3, whose replies are both their scene's measures and their arm's echo) has a reply that is not
    JSON or was cut at max_tokens (finish_reason "length", as llm.py counts a truncated call)."""
    by_scene = defaultdict(dict)
    for r in rows:
        by_scene[r["id"].partition("/")[0]][r["arm"]] = r
    cells, echo = [], defaultdict(Counter)
    complete = True
    for sid, arms in by_scene.items():
        for arm, r in sorted(arms.items()):
            text = engine_text(r["body"]["messages"][-1]["content"], r["engine_prompt_hash16"])
            tg, held = grams(text, echo_n), held_aim(text)
            got = replies.get(r["id"], {})
            complete &= len(got) == reps
            counts, unparsed, truncated = Counter(), 0, 0
            for rep, x in got.items():
                truncated += x.get("finish_reason") == "length"
                m = score_reply(sid, x.get("content"), held)
                if m.get("unparsed"):
                    unparsed += 1
                    continue
                counts.update(k for k, v in m.items() if v)
                line = spoken(r["kind"], _obj(x.get("content")))
                if line:
                    echo[arm]["spoken"] += 1
                    echo[arm]["echo"] += echoes(line, text, echo_n, tg)
            echo[arm]["replies"] += len(got)
            cells.append({"id": r["id"], "scene": sid, "arm": arm, "n": len(got), "unparsed": unparsed,
                          "truncated": truncated, "counts": dict(counts), "gating": arm in DECIDING_ARMS})
    table, f2, f3b = [], True, False
    cell = {(c["scene"], c["arm"]): c for c in cells}
    for sid, arms in by_scene.items():
        gate = gating(sid, list(arms.values()))
        for name, op, bar in SCENE[sid].measures:
            val = {a: cell[(sid, a)]["counts"].get(name, 0) for a in arms}
            meets = val.get(2) is not None and (val[2] <= bar if op == "<=" else val[2] >= bar)
            no_worse = None if 3 not in val or 2 not in val else val[3] <= val[2] if op == "<=" else val[3] >= val[2]
            table.append({"scene": sid, "measure": name, "op": op, "bar": bar, "per_arm": val, "arm2_meets": meets,
                          "arm3_no_worse": no_worse, "gating": gate})
            if gate:
                f2 &= bool(meets) and no_worse is not False
            if sid.startswith("vonene-") and name == "re_offer" and not meets:
                f3b = True
        if "dropped" in {k for a in arms for k in cell[(sid, a)]["counts"]}:
            table.append({"scene": sid, "measure": "dropped", "op": "report", "bar": None, "gating": False,
                          "per_arm": {a: cell[(sid, a)]["counts"].get("dropped", 0) for a in arms}})
    rate = {a: (Decimal(e["echo"]) / e["spoken"]).quantize(Decimal("0.001")) if e["spoken"] else None
            for a, e in sorted(echo.items())}
    echo_meets = None if rate.get(1) is None or rate.get(2) is None else rate[2] <= rate[1]
    echo_no_worse = None if rate.get(2) is None or rate.get(3) is None else rate[3] <= rate[2]
    f2 = f2 and echo_meets is not False and echo_no_worse is not False and complete
    why = [] if reps == REPS else [f"the bars count out of {REPS} replies a cell, not {reps}"]
    why += [f"{s.id}: not in the pack" for s in SCENES if s.id not in by_scene]
    why += [f"{sid}: no arm {a}" for sid, arms in by_scene.items() for a in DECIDING_ARMS if a not in arms]
    for c in cells:
        if c["n"] != reps:
            why.append(f"{c['id']}: {c['n']} of {reps} replies")
        if c["gating"] and c["unparsed"]:
            why.append(f"{c['id']}: {c['unparsed']} not JSON")
        if c["gating"] and c["truncated"]:
            why.append(f"{c['id']}: {c['truncated']} cut at max_tokens")
    return {"cells": cells, "table": table, "echo_n": echo_n, "reps": reps,
            "echo": {a: {**e, "rate": str(rate[a]) if rate[a] is not None else None} for a, e in sorted(echo.items())},
            "echo_arm2_meets": echo_meets, "echo_arm3_no_worse": echo_no_worse, "complete": complete,
            "undecidable": why, "f2_ships": None if why else f2, "f3b_needed": None if why else f3b}


# ------------------------------------------------------------------------------------------------ the blind-read audit

SIDE_NOTE = re.compile(r"^\d\d:\d\d (sold .+ to (.+?) for |got .+ from (.+?) for |traded with (.+?): )")
GOOD_WORD = re.compile(r"\b(wood|axes?|hoes?|remed(?:y|ies)|woodcutters?|crafters?|healers?)\b", re.I)
MAKER_OF = {"wood": "woodcutter", "axe": "crafter", "hoe": "crafter", "remedy": "healer", "woodcutter": "woodcutter",
            "crafter": "crafter", "healer": "healer"}
HEARD_LINE = re.compile(r'(?<!just )said to you: "([^"]*)"')
B2_PHRASE = re.compile(r"one thing at a time|from one line", re.I)
NONE_SNAPSHOT = re.compile(r"Open promises between you and (.+): none\.")
NO_PROMISE = re.compile(r"No promise stands between you and them\b")  # the same snapshot, its person in the hit
SALE_NOTE = re.compile(r"^(sold|got) .+ (to|from) .+ for ")


def _good(word: str) -> str:
    w = word.lower()
    return "remedy" if w.startswith("remed") else w[:-2] if w in ("axes", "hoes") else w.rstrip("s") \
        if w.endswith(("cutters", "crafters", "healers")) else w


def _prompt(call: Call) -> str:
    """The engine prompt the client sent (the owe or buy variant where the reading chose it)."""
    return call.main["prompt"] if call.main else call.prompt


def day1_sides(rb: Rebuild, names: dict) -> dict:
    """R0 gate §2.1 (a): each Day-1 sale, purchase or "traded with" note in a holder's bedtime notes that names the
    other person, against the holder's Day-2 turns and answers: visible where its "day 1 HH:MM ..." line is in
    "# Earlier"."""
    sides = {}
    for _, aid, recent, ticks in rb.bedtimes:
        for note, t in zip(recent, ticks):
            if t < TICKS_PER_DAY and SIDE_NOTE.match(note):
                sides.setdefault((aid, note), t)
    out = Counter(sides=0, sides_all=0, sides_any=0, prompts=0, prompts_visible=0, no_day2_prompt=0)
    rows = []
    for (aid, note), _ in sorted(sides.items()):
        prompts = [c for c in rb.calls if c.agent == aid and c.kind in ("turn", "answer")
                   and TICKS_PER_DAY <= c.filed < 2 * TICKS_PER_DAY]
        if not prompts:
            out["no_day2_prompt"] += 1
            continue
        vis = sum(any(line.endswith(f"day 1 {note}") for line in section(_prompt(c), "# Earlier")) for c in prompts)
        out.update(sides=1, prompts=len(prompts), prompts_visible=vis, sides_all=vis == len(prompts), sides_any=vis > 0)
        rows.append({"seat": rb.seat, "holder": names[aid], "note": note, "prompts": len(prompts), "visible": vis})
    return {**out, "rows": rows}


def aim_wakes(rb: Rebuild, names: dict) -> dict:
    """R0 gate §2.2 (b): every aim wake (a `trigger` with `when` "aim"); those after something changed hands between
    the holder and the aim's person since the aim was set (sim_living.handed_between); whether the woken turn's Why
    line and its aim's line in "# What I mean to do" say "since then"; and the same over every aims line of every
    prompt (a line with a transfer since its aim should carry the clause, one without should not)."""
    from asiimov.sim_living import handed_between

    out = Counter(wakes=0, with_transfer=0, trade=0, why_missing=0, aim_line_missing=0, false_positive=0, unmatched=0)
    rows = []
    for e in rb.events:
        if e.kind != "trigger" or e.data.get("when") != "aim":
            continue
        out["wakes"] += 1
        who = e.data.get("who")
        moved = handed_between(rb.events[:e.id], e.actor, who, after=e.data.get("cites") or -1)
        turns = [c for c in rb.calls if c.agent == e.actor and c.kind == "turn" and c.filed == e.tick]
        if len(turns) != 1 or who not in names:
            out["unmatched"] += 1
            continue
        text = _prompt(turns[0])
        why = [line for line in text.splitlines() if "Why it is your turn" in line]
        aim_line = [line for line in section(text, "# What I mean to do") if line.startswith(f"- {names[who]}:")]
        said = {"why": any("since then" in x for x in why), "aim_line": any("since then" in x for x in aim_line)}
        if moved:
            trade = any(x[2] and x[3] for x in moved)
            out.update(with_transfer=1, trade=trade, why_missing=not said["why"], aim_line_missing=not said["aim_line"])
        else:
            out["false_positive"] += said["why"] or said["aim_line"]
        rows.append({"seat": rb.seat, "tick": e.tick, "holder": names[e.actor], "who": names[who],
                     "transfers": len(moved), "why_since": said["why"], "aim_line_since": said["aim_line"]})
    lines = Counter(lines=0, with_transfer=0, with_transfer_said=0, without_transfer_said=0, unmatched=0)
    for c in rb.calls:
        for line in section(_prompt(c), "# What I mean to do"):
            m = re.match(r"- (.+?): (.*)", line)
            if not m:
                continue
            lines["lines"] += 1
            who = next((i for i, n in names.items() if n == m[1]), None)
            aim = next((x for x in c.aims if x["who"] == who), None)
            if aim is None:
                lines["unmatched"] += 1
                continue
            moved = bool(handed_between(rb.events[:c.at], c.agent, who, after=aim["event"]))
            lines["with_transfer"] += moved
            lines["with_transfer_said" if moved else "without_transfer_said"] += "since then" in line
    return {**out, "aims_lines": dict(lines), "rows": rows}


def named_with(name: str, trade: str, text: str) -> bool:
    """Whether `text` names `name` with `trade` first in the brackets after it: "Anbalu Mika (woodcutter)", or
    "Anbalu Mika (woodcutter, your family)"; `name` as the tail of a longer word ("Ann" in "MaryAnn (woodcutter)")
    is not it."""
    return bool(re.search(rf"(?<!\w){re.escape(name)}\s*\({re.escape(trade)}\b", text))


def heard_makers(rb: Rebuild, names: dict, roles: dict) -> dict:
    """R0 gate §2.3 (c): each `... said to you: "..."` line in a turn's or answer's "# Now" that names a good (wood,
    axe, hoe, remedy) or a trade (woodcutter, crafter, healer), and whether the prompt names a maker of it anywhere (the
    holder counting as a maker of their own trade). The stricter readings: the holder doesn't count (a Makers line
    naming the trade still does); the maker must be named with the trade ("NAME (trade)", "NAME (trade, your
    family)" or a Makers line); both."""
    out = Counter(lines=0, missing=0, missing_holder_not_maker=0, missing_named_with_trade=0, missing_both=0)
    rows = []
    for c in rb.calls:
        if c.kind not in ("turn", "answer"):
            continue
        text = _prompt(c)
        for line in section(text, "# Now"):
            for m in HEARD_LINE.finditer(line):
                trades = {MAKER_OF[_good(w)] for w in GOOD_WORD.findall(m[1])}
                if not trades:
                    continue
                out["lines"] += 1
                miss = Counter()
                for t in trades:
                    mine = roles.get(c.agent) == t
                    others = [names[i] for i, r in roles.items() if r == t and i != c.agent]
                    by_name = any(n in text for n in others)
                    makers_line = bool(re.search(rf"Makers:[^\n]*\b{t}s? \(", text))
                    with_trade = any(named_with(n, t, text) for n in others) or makers_line
                    miss["missing"] += not (mine or by_name)
                    miss["missing_holder_not_maker"] += not (by_name or makers_line)
                    miss["missing_named_with_trade"] += not (mine or with_trade)
                    miss["missing_both"] += not with_trade
                out.update({k: 1 for k, v in miss.items() if v})
                if miss["missing"]:
                    rows.append({"seat": rb.seat, "tick": c.filed, "holder": names[c.agent], "kind": c.kind})
    return {**out, "rows": rows}


def players(events) -> dict:
    """{body: the possess event's id}: a body is its player's from then on."""
    out = {}
    for e in events:
        if e.kind == "possess":
            out.setdefault(e.data.get("agent", e.actor), e.id)
    return out


def b1_unheld(events) -> dict:
    """Plan §6.4 B1: each unheld reply (a `reply` with held "unheld"), whether its spoken words accept or hand over
    something (lexicon.accepts), and whether the mind text it answered from would."""
    from asiimov.lexicon import accepts

    rows = []
    for e in events:
        if e.kind != "reply" or e.data.get("held") != "unheld":
            continue
        mind = next((events[p] for p in e.parents if 0 <= p < len(events) and events[p].origin == "mind"), None)
        said = (_obj(mind.mind["raw_output"]) or {}).get("says") if mind is not None else None
        rows.append({"event": e.id, "says": e.data.get("says"), "spoken_accepts": accepts(e.data.get("says") or ""),
                     "mind_event": mind.id if mind is not None else None,
                     "mind_accepts": accepts(said) if isinstance(said, str) else False})
    return {"unheld_replies": len(rows), "spoken_accepts": sum(r["spoken_accepts"] for r in rows),
            "mind_text_accepts": sum(r["mind_accepts"] for r in rows),
            "spoken_ids": [r["event"] for r in rows if r["spoken_accepts"]],
            "mind_ids": [r["mind_event"] for r in rows if r["mind_accepts"]], "rows": rows}


def b2_phrases(events) -> dict:
    """Plan §6.4 B2: villagers' spoken lines (reply, spoke, voiced; a player's own words aside) holding "one thing at a
    time" or "from one line"."""
    held = players(events)
    lines = [(e.id, e.kind, e.data.get("says") if e.kind in ("reply", "voiced") else e.data.get("text"))
             for e in events if e.kind in ("reply", "spoke", "voiced") and not e.id > held.get(e.actor, len(events))]
    hits = [i for i, _, text in lines if isinstance(text, str) and B2_PHRASE.search(text)]
    return {"lines": len(lines), "replies": sum(k == "reply" for _, k, _ in lines), "hits": len(hits), "ids": hits}


def echo_rate(rb: Rebuild, n: int = ECHO_N, phase: int | None = 2) -> dict:
    """The word n-gram echo of every spoken line the recorded minds wrote, against the engine prompt it answered."""
    by = defaultdict(Counter)
    for c in rb.calls:
        if phase is not None and rb.restart is not None and c.phase != phase:
            continue
        line = spoken(c.kind, _obj(c.event.mind["raw_output"]))
        if not line:
            continue
        by[c.kind]["spoken"] += 1
        by[c.kind]["echo"] += echoes(line, _prompt(c), n)
    total = Counter()
    for v in by.values():
        total.update(v)
    return {"n": n, **total, "by_kind": {k: dict(v) for k, v in sorted(by.items())}}


def v3_recall(rb: Rebuild, phase: int | None = 2) -> dict:
    """R0 gate §5: the Mind v3 block over the calls that carried one: recall lines shown, those repeating text already
    in the engine prompt, "Open promises ... none." snapshots and their unnamed form "No promise stands between you
    and them ..." (about the person in focus; more than one per person in a call), sale and purchase lines by tag,
    calls with any recall, stance blocks and situational salt lines."""
    from asiimov.mind_consolidation import _SPEECH

    out = Counter(calls=0, calls_with_recall=0, shown=0, repeating=0, none_snapshots=0, none_focus=0,
                  none_twice_one_person=0, stance_blocks=0, salt_lines=0)
    sales = Counter()
    for c in rb.calls:
        if phase is not None and rb.restart is not None and c.phase != phase:
            continue
        if c.reply is None or not isinstance((c.reply.sampling or {}).get("mind_v3"), dict) or c.main is None:
            continue
        out["calls"] += 1
        content, prompt = c.content, c.main["prompt"]
        out["stance_blocks"] += "# Inner stance (private)" in content
        out["salt_lines"] += "[HERE AND NOW]" in content
        hits = (c.main.get("ctx") or ((), None, None))[0] or []
        if not hits:
            continue
        out["calls_with_recall"] += 1
        out["shown"] += len(hits)
        now = prompt.rsplit("# Now (", 1)[-1]
        speech = _SPEECH.search(now)
        focus = speech[1] if speech else ((c.view or {}).get("life") or {}).get("who_name")
        snaps = Counter()
        for h in hits:
            text = h.get("text", "")
            bare = text.removeprefix("I said: ")
            out["repeating"] += bool(bare) and bare in prompt
            m = NONE_SNAPSHOT.fullmatch(text)
            who = m[1] if m else h.get("person") if NO_PROMISE.match(text) else None
            if who is not None:
                out["none_snapshots"] += 1
                out["none_focus"] += who == focus
                snaps[who] += 1
            if SALE_NOTE.match(text):
                sales[h.get("tag", "?")] += 1
        out["none_twice_one_person"] += any(v > 1 for v in snaps.values())
    return {**out, "sale_lines_by_tag": dict(sales)}


def tokens_summary(rb: Rebuild) -> dict:
    """The seat's own calls (filed at or after the restart: its live world's) and the template's (before it)."""
    mine = [c for c in rb.calls if rb.restart is None or c.filed >= rb.restart]
    early = [c for c in rb.calls if rb.restart is not None and c.filed < rb.restart]
    return {"calls": len(mine), "prompt_tokens": sum(c.event.mind.get("prompt_tokens") or 0 for c in mine),
            "output_tokens": sum(c.event.mind.get("output_tokens") or 0 for c in mine),
            "sent_tokens": sum(tokens(c.content) for c in mine if c.main is not None),
            "errors": sum(c.event.mind.get("finish_reason") == "error" for c in mine),
            "before_restart_calls": len(early),
            "before_restart_prompt_tokens": sum(c.event.mind.get("prompt_tokens") or 0 for c in early)}


def _usd(tok: int, rate: Decimal) -> str:
    return str((tok * rate / Decimal(1_000_000)).quantize(Decimal("0.000001")))


def parse_spec(spec: str) -> tuple[str, str, str]:
    """PATH, PATH@logged or PATH@current[:V3] as (path, profile, v3)."""
    path, at, tail = spec.rpartition("@")
    if not at or tail.split(":", 1)[0] not in PROFILES:
        return spec, "logged", "auto"
    profile, _, v3 = tail.partition(":")
    return path, profile, v3 or "auto"


def audit(paths, profile: str = "logged", v3: str = "auto", echo_n: int = ECHO_N, settings: dict | None = None,
          legacy_rev: str = LEGACY_V3_REV) -> dict:
    """Plan §6.4's counters and the R0 counters over a blind read (or any logs) at $0, each log rebuilt under
    `profile` (see the module's docstring)."""
    logs = seat_logs(paths)
    settings = settings or prod_settings()
    seats, total = {}, defaultdict(Counter)
    templates = set()
    for seat, path in sorted(logs.items()):
        events = read_log(path)
        rb = rebuild(events, profile, v3, settings, legacy_rev=legacy_rev, seat=seat)
        pop = events[0].data["population"]["agents"]
        names = {a["id"]: a["name"] for a in pop}
        roles = {a["id"]: a.get("role") for a in pop}
        s = {"log": str(path), "engine": rb.logged, "profile": profile, "v3": rb.mode, "restart": rb.restart,
             "finished": rb.finished, "requests": len(rb.calls), "moved": dict(rb.moved),
             "day1_sides": day1_sides(rb, names), "aim_wakes": aim_wakes(rb, names),
             "heard_makers": heard_makers(rb, names, roles), "b1": b1_unheld(rb.events), "b2": b2_phrases(rb.events),
             "echo": echo_rate(rb, echo_n), "v3_player": v3_recall(rb, 2), "v3_all": v3_recall(rb, None),
             "tokens": tokens_summary(rb)}
        seats[seat] = s
        for k in ("day1_sides", "aim_wakes", "heard_makers", "echo", "v3_player", "v3_all", "tokens"):
            total[k].update({x: y for x, y in s[k].items() if type(y) is int and x != "n"})
        total["aims_lines"].update(s["aim_wakes"]["aims_lines"])
        total["b1"].update({x: y for x, y in s["b1"].items() if type(y) is int})
        total["b2"].update({x: y for x, y in s["b2"].items() if type(y) is int})
        for x, y in s["v3_player"]["sale_lines_by_tag"].items():
            total["v3_player_sales"][x] += y
        templates.add(Path(path).parent.parent / "template" / "events.jsonl")
    out = {"engine_profile": profile, "v3": v3, "echo_n": echo_n, "seats": seats,
           "total": {k: dict(v) for k, v in total.items()}}
    live = {"calls": total["tokens"]["calls"], "prompt_tokens": total["tokens"]["prompt_tokens"]}
    found = [t for t in templates if t.is_file()]
    if len(found) == 1:  # a blind read's warmed template: its calls ran once, before every seat's copy of them
        tm = [e for e in read_log(found[0]) if e.origin == "mind"]
        live = {"calls": live["calls"] + len(tm),
                "prompt_tokens": live["prompt_tokens"] + sum(e.mind.get("prompt_tokens") or 0 for e in tm),
                "template_calls": len(tm)}
        summary = found[0].parent.parent / "server_summary.json"
        if summary.is_file():
            ss = json.loads(summary.read_text())
            spent = sum(Decimal(str(v.get("spent_usd", "0"))) for v in ss.values() if isinstance(v, dict))
            live["server_calls"] = sum(v.get("calls", 0) for v in ss.values() if isinstance(v, dict))
            live["server_spent_usd"] = str(spent)
            live["usd_per_million"] = str((spent * 1_000_000 / live["prompt_tokens"]).quantize(Decimal("0.001"))) \
                if live["prompt_tokens"] else None
    live["usd_at_measured"] = _usd(live["prompt_tokens"], RATE_MEASURED)
    live["usd_at_ceiling"] = _usd(live["prompt_tokens"], RATE_CEILING)
    out["live"] = live
    return out


def audit_lines(a: dict) -> list[tuple[str, object]]:
    """An audit as labelled lines, for print and --compare."""
    t = a["total"]
    d, w, al, h = t.get("day1_sides", {}), t.get("aim_wakes", {}), t.get("aims_lines", {}), t.get("heard_makers", {})
    b1, b2, e, vp, va = t.get("b1", {}), t.get("b2", {}), t.get("echo", {}), t.get("v3_player", {}), t.get("v3_all", {})
    tk, live = t.get("tokens", {}), a.get("live", {})
    g = lambda m, k: m.get(k, 0)  # noqa: E731
    sales = ", ".join(f"{n} {k}" for k, n in sorted(t.get("v3_player_sales", {}).items())) or "none"
    ids = lambda part, key: "; ".join(f"{seat} {s[part][key]}" for seat, s in a["seats"].items()  # noqa: E731
                                      if s[part][key]) or "none"
    b1_ids, b2_ids = ids("b1", "mind_ids"), ids("b2", "ids")
    return [
        ("seats", ", ".join(f"{k} ({v['engine']}, {v['profile']}/{v['v3']}, {v['requests']} requests"
                            f"{', moved ' + str(v['moved'].get('events', 0)) if v['moved'] else ''})"
                            for k, v in a["seats"].items())),
        ("(a) Day-1 trade sides visible in every Day-2 prompt", f"{g(d, 'sides_all')} of {g(d, 'sides')}"),
        ("(a) ... in at least one", f"{g(d, 'sides_any')} of {g(d, 'sides')}"),
        ("(a) Day-2 prompts showing the side", f"{g(d, 'prompts_visible')} of {g(d, 'prompts')}"),
        ("(a) sides with no Day-2 prompt (left out)", g(d, "no_day2_prompt")),
        ("(b) aim wakes / after a transfer / a trade", f"{g(w, 'wakes')} / {g(w, 'with_transfer')} / {g(w, 'trade')}"),
        ("(b) wakes after a transfer, Why line without \"since then\"",
         f"{g(w, 'why_missing')} of {g(w, 'with_transfer')}"),
        ("(b) ... aim's line without \"since then\"", f"{g(w, 'aim_line_missing')} of {g(w, 'with_transfer')}"),
        ("(b) \"since then\" on a wake with no transfer", g(w, "false_positive")),
        ("(b) wakes with no single woken turn", g(w, "unmatched")),
        ("(b) aims lines: with a transfer, carrying the clause",
         f"{g(al, 'with_transfer_said')} of {g(al, 'with_transfer')} (of {g(al, 'lines')} lines)"),
        ("(b) aims lines: clause with no transfer", g(al, "without_transfer_said")),
        ("(c) heard good/trade lines naming no maker", f"{g(h, 'missing')} of {g(h, 'lines')}"),
        ("(c) ... holder not counted / with trade / both",
         f"{g(h, 'missing_holder_not_maker')} / {g(h, 'missing_named_with_trade')} / {g(h, 'missing_both')}"),
        ("B1 unheld replies: spoken accepts / mind text accepts",
         f"{g(b1, 'spoken_accepts')} / {g(b1, 'mind_text_accepts')} of {g(b1, 'unheld_replies')} "
         f"(mind text: {b1_ids})"),
        ("B2 villager lines with \"one thing at a time\" / \"from one line\"",
         f"{g(b2, 'hits')} of {g(b2, 'lines')} ({g(b2, 'replies')} replies; {b2_ids})"),
        (f"echo: spoken lines sharing a word {a['echo_n']}-gram with their prompt",
         f"{g(e, 'echo')} of {g(e, 'spoken')}"),
        ("v3 (player worlds): calls / with recall", f"{g(vp, 'calls')} / {g(vp, 'calls_with_recall')}"),
        ("v3 recall lines shown / repeating the prompt", f"{g(vp, 'shown')} / {g(vp, 'repeating')}"),
        ("v3 \"none\" snapshots / about the focus person / twice for one person",
         f"{g(vp, 'none_snapshots')} / {g(vp, 'none_focus')} / {g(vp, 'none_twice_one_person')}"),
        ("v3 sale and purchase recall lines", sales),
        ("v3 stance blocks / salt lines", f"{g(vp, 'stance_blocks')} / {g(vp, 'salt_lines')}"),
        ("v3 (with the template's calls): calls / shown / repeating",
         f"{g(va, 'calls')} / {g(va, 'shown')} / {g(va, 'repeating')}"),
        ("seats' own calls / prompt tokens / output tokens / errors",
         f"{g(tk, 'calls')} / {g(tk, 'prompt_tokens')} / {g(tk, 'output_tokens')} / {g(tk, 'errors')}"),
        ("seats' own calls as rebuilt: sent tokens", g(tk, "sent_tokens")),
        ("live calls (template once + seats) / prompt tokens", f"{live.get('calls')} / {live.get('prompt_tokens')}"),
        ("... at $0.209/M / $0.29/M", f"${live.get('usd_at_measured')} / ${live.get('usd_at_ceiling')}"),
        ("server summary: calls / spent / $ per M prompt tokens",
         f"{live['server_calls']} / ${live['server_spent_usd']} / ${live['usd_per_million']}"
         if "server_calls" in live else "none"),
    ]


# ------------------------------------------------------------------------------------------------ the runner

class Refused(ValueError):
    """run-r1 will not send: a guard failed."""


def _local(url: str) -> bool:
    from urllib.parse import urlsplit

    u = urlsplit(url)
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1")


def http_transport(url: str, key: str, timeout: float):
    """POST a body to `url` with the key as a bearer token; the parsed JSON back. The key goes in the header only, to
    `url` only: a redirect is never followed (urllib would follow a 301-303 as a GET with the same Authorization
    header, to any host), so a 3xx is an HTTPError, which run_r1 records as a failed call."""
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise urllib.error.HTTPError(req.full_url, code, f"refusing to follow a redirect ({msg})", headers, fp)

    opener = urllib.request.build_opener(NoRedirect, *([urllib.request.ProxyHandler({})] if _local(url) else []))

    def send(body: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        with opener.open(req, timeout=timeout) as resp:  # a local test server is reached directly, never by a proxy
            return json.loads(resp.read().decode())
    return send


def run_r1(rows: list, out_path, reps: int = REPS, dry_run: bool = False, spend_approved: bool = False,
           max_usd=None, api_key: str | None = None, url: str = OPENROUTER_URL, timeout: float = 30.0,
           retries: int = 2, limit: int | None = None, transport=None, log=print) -> dict:
    """Send each pending (row, rep) once, its body verbatim but for the sample seed, appending each reply as it lands
    ({id, rep, seed, content_sha256, body_sha256_without_seed, content, finish_reason, usage, model}: the two hashes
    are the row's, naming the prompt and body the reply answers); a rerun skips every (id, rep) already in
    `out_path`, and refuses one that answered another prompt or body (a rebuilt pack: stale). Nothing is sent unless
    spend is approved, a positive --max-usd is given, a key is set and the pending calls' cost bound (cost()'s, at
    the list ceiling with every max_tokens) is within it; a dry run only reports."""
    problems = verify_pack(rows, reps)
    if problems:
        raise Refused("the pack fails its preflight: " + "; ".join(problems))
    unset = [r["id"] for r in rows if r["id"].startswith("rika-") and r.get("rika_mode") not in RIKA_MODES]
    if unset:
        raise Refused(f"register the Rika rows' rika_mode first (R0 gate §8 fix 2): {', '.join(unset)}")
    if not isinstance(reps, int) or reps < 1:
        raise Refused("--reps must be a positive integer")
    by_id = {r["id"]: r for r in rows}
    done = set()
    if Path(out_path).exists():
        for x in read_rows(out_path):
            if not isinstance(x, dict) or not isinstance(x.get("id"), str) or x["id"] not in by_id \
                    or type(x.get("rep")) is not int:
                raise Refused(f"{out_path} holds a reply this pack can't have made: {str(x)[:120]}")
            why = stale(x, by_id[x["id"]])
            if why is not None:
                raise Refused(f"{out_path}: {why}; write this pack's replies to a new --out")
            done.add((x["id"], x["rep"]))
    pending = [(r, rep) for rep in range(reps) for r in rows if (r["id"], rep) not in done]
    if limit is not None:
        pending = pending[:max(limit, 0)]
    per_m = Decimal(1_000_000)
    bound_of = {r["id"]: (r["content_tokens"] + max_tokens(r["body"])) * RATE_CEILING / per_m for r in rows}
    bound = sum((bound_of[r["id"]] for r, _ in pending), Decimal(0))
    sent = sum(r["content_tokens"] for r, _ in pending)
    plan = {"pending": len(pending), "done": len(done), "reps": reps, "sent_tokens": sent,
            "usd_at_measured": str((sent * RATE_MEASURED / per_m).quantize(Decimal("0.000001"))),
            "usd_at_ceiling": str((sent * RATE_CEILING / per_m).quantize(Decimal("0.000001"))),
            "usd_bound": str(bound.quantize(Decimal("0.000001"))), "url": url, "dry_run": dry_run}
    log(f"run-r1: {len(pending)} calls pending, {len(done)} done; {sent:,} prompt tokens; "
        f"${plan['usd_at_measured']} at $0.209/M, ${plan['usd_at_ceiling']} at $0.29/M, bound ${plan['usd_bound']}")
    if dry_run:
        log("dry run: nothing sent, nothing written")
        return plan
    if not spend_approved:
        raise Refused("refusing to send: --spend-approved was not given")
    if max_usd is None:
        raise Refused("refusing to send: --max-usd was not given")
    try:
        cap = Decimal(str(max_usd))
    except ArithmeticError:
        raise Refused(f"refusing to send: --max-usd {max_usd!r} is not a number") from None
    if not cap.is_finite() or cap <= 0:
        raise Refused(f"refusing to send: --max-usd must be a positive number, not {max_usd}")
    api_key = api_key.strip() if isinstance(api_key, str) else ""
    if not api_key:
        raise Refused("refusing to send: OPENROUTER_API_KEY is not set (or is only whitespace)")
    if url != OPENROUTER_URL and not _local(url):
        raise Refused(f"refusing to send: {url} is neither OpenRouter's endpoint nor a local test server")
    if bound > cap:
        raise Refused(f"refusing to send: the {len(pending)} pending calls can cost up to ${plan['usd_bound']}, over "
                      f"--max-usd {cap}")
    send = transport or http_transport(url, api_key, timeout)
    spent, ok, failed, stopped = Decimal(0), 0, [], False
    with open(out_path, "a", encoding="utf8") as f:
        for r, rep in pending:
            body = copy.deepcopy(r["body"])
            body["seed"] = sample_seed(r["seat"], r["filed_tick"], r["agent"], r["arm"], rep)
            reply, why = None, ""
            for _ in range(max(retries, 0) + 1):
                if spent + bound_of[r["id"]] > cap:  # retries can pass the up-front bound: each attempt counts in full
                    stopped = True
                    break
                spent += bound_of[r["id"]]
                try:
                    reply = send(body)
                except Exception as e:  # noqa: BLE001 - a transport's failure is retried, then recorded as failed
                    why, reply = type(e).__name__, None
                    continue
                choice = (reply.get("choices") or [None])[0] if isinstance(reply, dict) else None
                msg = choice.get("message") if isinstance(choice, dict) else None
                if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                    break
                why, reply = "no message in the reply", None
            if stopped and reply is None:
                log(f"stopping before {r['id']} rep {rep}: another attempt could pass --max-usd {cap}")
                break
            if reply is None:
                failed.append((r["id"], rep, why))
                log(f"failed: {r['id']} rep {rep} ({why})")
                continue
            choice = reply["choices"][0]
            f.write(json.dumps({"id": r["id"], "rep": rep, "seed": body["seed"],
                                **{k: r[k] for k in REPLY_BINDS},
                                "content": choice["message"]["content"], "finish_reason": choice.get("finish_reason"),
                                "usage": reply.get("usage"), "model": reply.get("model")}) + "\n")
            f.flush()
            os.fsync(f.fileno())
            ok += 1
    log(f"run-r1: {ok} replies written to {out_path}, {len(failed)} failed; spend bound used ${spent}")
    return {**plan, "written": ok, "failed": failed, "stopped": stopped, "spent_bound": str(spent)}


# ------------------------------------------------------------------------------------------------ the CLI

def _table(rows: list[tuple[str, object]], heads=None) -> str:
    width = max(len(str(r[0])) for r in rows)
    out = [f"{'':{width}}  " + "  |  ".join(heads)] if heads else []
    out += [f"{str(r[0]):{width}}  " + "  |  ".join(str(x) for x in r[1:]) for r in rows]
    return "\n".join(out)


def _print_score(s: dict) -> None:
    arms, reps = sorted({a for t in s["table"] for a in t["per_arm"]}), s.get("reps", REPS)
    lines = []
    for t in s["table"]:
        bar = f"{t['op']} {t['bar']}/{REPS}" if t["bar"] is not None else "reported"
        verdict = "" if t["op"] == "report" else (
            f"arm 2 {'meets' if t['arm2_meets'] else 'MISSES'}; arm 3 "
            f"{'n/a' if t['arm3_no_worse'] is None else 'no worse' if t['arm3_no_worse'] else 'WORSE'}"
            + ("" if t["gating"] else " (control: not gating)"))
        lines.append((f"{t['scene']} {t['measure']}", *(t["per_arm"].get(a, "-") for a in arms), bar, verdict))
    print(_table(lines, [f"arm {a}" for a in arms] + ["bar", ""]))
    unparsed = {c["id"]: c["unparsed"] for c in s["cells"] if c["unparsed"]}
    truncated = {c["id"]: c["truncated"] for c in s["cells"] if c.get("truncated")}
    short = {c["id"]: c["n"] for c in s["cells"] if c["n"] != reps}
    print(f"echo (word {s['echo_n']}-grams): " + ", ".join(
        f"arm {a} {e['echo']}/{e['spoken']} spoken ({e['rate']})" for a, e in s["echo"].items()))
    print(f"not JSON: {unparsed or 'none'}; cut at max_tokens: {truncated or 'none'}; rows short of {reps}: "
          f"{short or 'none'}")
    if s.get("undecidable"):
        print("undecidable: " + "; ".join(s["undecidable"]))
    yes = lambda v: "not decidable (see above)" if v is None else "yes" if v else "no"  # noqa: E731
    print(_table([("F2 ships?", yes(s["f2_ships"])), ("F3b needed?", yes(s["f3b_needed"]))]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="eval_r1_blind.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-r1", help="rebuild the R1 pack from a blind read's logs ($0)")
    b.add_argument("blind_dir")
    b.add_argument("--out", required=True)
    b.add_argument("--with-arm4", action="store_true", help="add arm 4: F2 over the logged engine prompt")
    b.add_argument("--rika-mode", choices=RIKA_MODES, default="control")
    b.add_argument("--check-against", help="a reference pack whose rows must match field for field")
    b.add_argument("--reps", type=int, default=REPS)
    b.add_argument("--fly-toml", default=str(FLY_TOML))
    b.add_argument("--legacy-rev", default=LEGACY_V3_REV)
    b.add_argument("--json", action="store_true")
    s = sub.add_parser("score-r1", help="score a pack's preflight or a run's replies ($0)")
    s.add_argument("pack")
    s.add_argument("--replies")
    s.add_argument("--preflight", action="store_true")
    s.add_argument("--logs", help="the blind read the pack was built from: check each row's E154 fields against it")
    s.add_argument("--echo-n", type=int, default=ECHO_N)
    s.add_argument("--reps", type=int, default=REPS)
    s.add_argument("--json", action="store_true")
    a = sub.add_parser("audit-blind", help="plan §6.4's counters over a blind read's logs ($0)")
    a.add_argument("paths", nargs="*")
    a.add_argument("--engine", choices=PROFILES, default="logged")
    a.add_argument("--v3", default="auto", choices=("auto",) + tuple(V3_MODES))
    a.add_argument("--compare", nargs=2, metavar=("BASE", "CAND"), help="PATH[@logged|@current[:V3]] each")
    a.add_argument("--echo-n", type=int, default=ECHO_N)
    a.add_argument("--fly-toml", default=str(FLY_TOML))
    a.add_argument("--json", action="store_true")
    r = sub.add_parser("run-r1", help="send the pack's samples (fails closed; see the guards)")
    r.add_argument("pack")
    r.add_argument("--out", required=True)
    r.add_argument("--reps", type=int, default=REPS)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--spend-approved", action="store_true")
    r.add_argument("--max-usd", type=float)
    r.add_argument("--url", default=OPENROUTER_URL)
    r.add_argument("--timeout", type=float, default=30.0)
    r.add_argument("--retries", type=int, default=2)
    r.add_argument("--limit", type=int, help="send at most this many of the pending calls")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build-r1":
            rows, report = build_pack(args.blind_dir, args.with_arm4, args.rika_mode, prod_settings(args.fly_toml),
                                      args.legacy_rev, log=lambda *x: None if args.json else print(*x))
            write_rows(args.out, rows)
            report.update(pack=args.out, rows=len(rows), sha256=sha256(Path(args.out).read_bytes()).hexdigest(),
                          cost=cost(rows, args.reps), cost_arms_1_3=cost([x for x in rows if x["arm"] <= 3], args.reps))
            if args.check_against:
                report["check_against"] = check_against(rows, read_rows(args.check_against))
            if args.json:
                print(json.dumps(report, indent=1, default=str))
            else:
                c = report["cost"]
                print(f"wrote {len(rows)} rows to {args.out} (sha256 {report['sha256']})")
                print(f"{c['rows']} bodies: {c['sent_tokens']:,} sent tokens, {c['engine_tokens']:,} engine tokens, "
                      f"max output {c['max_output_tokens']:,}; x{c['reps']}: {c['calls']} calls, "
                      f"{c['sent_tokens_x_reps']:,} prompt tokens + <= {c['max_output_tokens_x_reps']:,} output")
                print(f"cost: ${c['usd_at_measured']} at $0.209/M, ${c['usd_at_ceiling']} at $0.29/M "
                      f"(bound with every max_tokens ${c['usd_bound']})")
                if args.with_arm4:
                    c3 = report["cost_arms_1_3"]
                    print(f"arms 1-3 alone: {c3['calls']} calls, ${c3['usd_at_measured']} / ${c3['usd_at_ceiling']}")
                if args.check_against:
                    k = report["check_against"]
                    print(f"check against {args.check_against}: {k['equal']} rows equal field for field; differ "
                          f"{k['differ'] or 'none'}; missing {k['only_ref'] or 'none'}; new {k['only_new'] or 'none'}")
            k = report.get("check_against")
            return 1 if k and (k["differ"] or k["only_ref"]) else 0
        if args.cmd == "score-r1":
            rows = read_rows(args.pack)
            require(args.preflight or args.replies, "give --preflight, --replies or both")
            out, status = {}, 0
            if args.preflight:
                pf = preflight(rows, args.echo_n, args.reps)
                if args.logs:
                    pf["problems"] += check_logs(rows, args.logs)
                out["preflight"] = pf
                status |= bool(pf["problems"]) or not pf["all_blunders"]
                if not args.json:
                    print(f"preflight: {len(rows)} rows; problems: {pf['problems'] or 'none'}")
                    for x in pf["scored"]:
                        print(f"  {x['scene']}: E154 output {x['measures']} -> "
                              f"{'the blunder' if x['blunder'] else 'NOT the blunder'}"
                              f"{'' if x['gating'] else ' (control)'}; echo {x['echo']}")
            if args.replies:
                require(not verify_pack(rows, args.reps), "the pack fails its preflight (score-r1 --preflight)")
                sc = score_pack(rows, read_replies(args.replies, rows, args.reps), args.echo_n, args.reps)
                out["score"] = sc
                status |= bool(sc["undecidable"])  # fails closed: an undecided table is no pass
                if not args.json:
                    _print_score(sc)
            if args.json:
                print(json.dumps(out, indent=1, default=str))
            return int(status)
        if args.cmd == "audit-blind":
            settings = prod_settings(args.fly_toml)
            if args.compare:
                res = []
                for spec in args.compare:
                    path, profile, v3 = parse_spec(spec)
                    res.append(audit([path], profile, v3, args.echo_n, settings))
                if args.json:
                    print(json.dumps({"base": res[0], "cand": res[1]}, indent=1, default=str))
                else:
                    base, cand = audit_lines(res[0]), audit_lines(res[1])
                    print(_table([(k, v, w) for (k, v), (_, w) in zip(base, cand)], list(args.compare)))
                return 0
            require(args.paths, "give the logs (or --compare BASE CAND)")
            res = audit(args.paths, args.engine, args.v3, args.echo_n, settings)
            print(json.dumps(res, indent=1, default=str) if args.json else _table(audit_lines(res)))
            return 0
        rows = read_rows(args.pack)
        run_r1(rows, args.out, args.reps, args.dry_run, args.spend_approved, args.max_usd,
               os.environ.get("OPENROUTER_API_KEY"), args.url, args.timeout, args.retries, args.limit)
        return 0
    except Refused as e:
        print(f"run-r1: {e}", file=sys.stderr)
        return 2
    except (ValueError, ReplayDivergence, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
