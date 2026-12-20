"""P2-A (Wave D 02 §3.1.6-3.1.7): "Rest until morning" is pace only. An inhabitant at home between 21:00 and 06:00
asks for the night to pass faster; the world runs at --rest-tps until dawn, an act, a key, something that comes to the
body, a god's pause or the inhabitant gone, and writes the log a night waited through writes, byte for byte. Nothing
of it is restored on reopen: the sidecar alone says it ran. --hold-until-inhabit starts a world paused and runs it from
the first inhabitant's hello, and a hello that comes back before the last visit's release has applied possesses the
body after it. All $0: StubMind."""
import asyncio
import contextlib
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time

import pytest

from asiimov import inhabitant, live, replay
from asiimov.minds import StubMind
from asiimov.sim import SUB, TICKS_PER_DAY
from asiimov.world import core_v2_stakes
from test_live import WS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED, AGENTS, BODY = 1, 8, 2                 # seed 1's night is quiet for agent 2 (family 0, home_0): nothing comes
NIGHT = live.REST_FROM                       # 126: 21:00 on the first day
DAWN = TICKS_PER_DAY + live.REST_TO          # 180: 06:00 the morning after


def world(path, upto: int) -> str:
    """A core-v2 world (a held body is free: it stays where it is put) whose inhabitant held BODY from tick 0 and was
    stopped at `upto` with it still held, as a hosted visit ends: reopened, the next hello for BODY claims it."""
    runner = live.LiveRunner(str(path), StubMind(), SEED, AGENTS, mind_kind="stub", **core_v2_stakes())
    assert runner.inhabit(BODY, "before") is None
    while runner.sim.state["tick"] < upto:
        runner.step()
    runner.close()
    return str(path)


def side(out) -> list[dict]:
    """The sidecar's records; a torn last line (a kill's) is skipped, as a reopen drops it."""
    recs = []
    with open(os.path.join(out, "runner.jsonl")) as f:
        for line in f:
            try:
                recs.append(json.loads(line))
            except ValueError:
                pass
    return recs


def log_bytes(out) -> bytes:
    with open(os.path.join(out, "events.jsonl"), "rb") as f:
        return f.read()


def control(op: str, **kw) -> dict:
    return {"type": "control", "op": op, **kw}


def act(iid: str, seen: int, **args) -> dict:
    return {"type": "intent", "id": iid, "verb": "act", "args": args, "seen_tick": seen}


def kind(t: str):
    return lambda m: m.get("type") == t


def tick_at(t: int):
    return lambda m: m.get("type") == "tick" and m["tick"] == t


def rest_status(m) -> bool:
    return m.get("type") == "status" and "rest" in m


class Peer(WS):
    """test_live's bare client with a reader of its own: every message lands in `got`, and wait() finds the next one a
    test asks for. No idle limit: a held or paused world says nothing for as long as a test likes."""

    @classmethod
    async def open(cls, port, **hello):
        c = await cls.connect(port)
        c.got, c.mark, c.new, c.done = [], 0, asyncio.Event(), False
        c.task = asyncio.ensure_future(c._read())
        c.send({"type": "hello", "protocol": live.PROTOCOL, **hello})
        return c

    async def _recv(self):
        b1, b2 = await self.r.readexactly(2)
        n = b2 & 0x7F
        if n == 126:
            (n,) = struct.unpack(">H", await self.r.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack(">Q", await self.r.readexactly(8))
        data = await self.r.readexactly(n)
        return None if b1 & 0x0F == 8 else json.loads(data)

    async def _read(self):
        try:
            while (m := await self._recv()) is not None:
                self.got.append(m)
                self.new.set()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.done = True
            self.new.set()

    async def wait(self, pred, timeout: float = 30.0) -> dict:
        """The first message past the last one waited for that `pred` holds for; the ones between are passed over."""
        deadline = time.monotonic() + timeout
        while True:
            for i in range(self.mark, len(self.got)):
                if pred(self.got[i]):
                    self.mark = i + 1
                    return self.got[i]
            left = deadline - time.monotonic()
            assert not self.done and left > 0, f"no such message; the last ones: {self.got[-4:]}"
            self.new.clear()
            try:
                await asyncio.wait_for(self.new.wait(), left)
            except asyncio.TimeoutError:
                pass

    def seen(self, pred) -> list[dict]:
        """The messages up to the last one waited for that `pred` holds for."""
        return [m for m in self.got[:self.mark] if pred(m)]

    def close(self):
        self.w.close()


@contextlib.asynccontextmanager
async def served(out: str, **kw):
    """The world in `out` reopened and served on a free port: (runner, hub, port). Stopped between ticks, and closed as
    a stop closes it."""
    runner = live.LiveRunner(out, StubMind())
    ready = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(live.serve(runner, port=0, started=lambda port, hub: ready.set_result((port, hub)), **kw))
    port, hub = await asyncio.wait_for(ready, 10)
    try:
        yield runner, hub, port
    finally:
        hub.stopping = True
        hub.wake.set()
        res = await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0.1)  # each connection's own end (a rest it ends as "left") before the sidecar closes
        runner.close()
        if isinstance(res[0], Exception):
            raise res[0]


async def refusal(me: Peer) -> str:
    me.send(control("rest"))
    e = await me.wait(kind("error"))
    assert e["reason"] == "cant_rest" and set(e) - {"protocol", "engine"} == {"type", "reason", "why"}, e
    return e["why"]


async def until(pred, timeout: float = 10.0):
    deadline = time.monotonic() + timeout
    while not (v := pred()) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    return v


# ---------------------------------------------------------------------- the rules of a rest
def test_rest_until_and_what_disturbs_it():
    for t, until_ in [(0, 36), (35, 36), (36, None), (60, None), (125, None), (126, 180), (143, 180), (144, 180),
                      (179, 180), (180, None), (TICKS_PER_DAY + 126, 2 * TICKS_PER_DAY + 36)]:
        assert live.rest_until(t) == until_, t
    ev = lambda kind_, actor, **data: {"kind": kind_, "actor": actor, "data": data}  # noqa: E731
    assert live.disturbs(ev("fire", None, family=1), BODY)          # any fire: the whole village sees it
    assert live.disturbs(ev("sick", BODY), BODY)                    # its own falling sick
    assert not live.disturbs(ev("sick", 3), BODY)
    for k, field in [("said", "with"), ("reply", "with"), ("ask", "to"), ("offered", "with"), ("came", "to"),
                     ("deal", "with"), ("talk", "with"), ("halt", "target"), ("meet", "with")]:
        assert live.disturbs(ev(k, 3, **{field: BODY}), BODY), k   # another's, naming the body
        assert not live.disturbs(ev(k, 3, **{field: 4}), BODY), k  # naming someone else
        assert not live.disturbs(ev(k, BODY, **{field: 3}), BODY), k  # its own
    for k in ("eat", "sleep", "wake", "activity", "arrive"):  # the household's evening, seen from home
        assert not live.disturbs(ev(k, 3, **{"with": BODY, "household": BODY}), BODY), k


def test_refusals(tmp_path):
    """cant_rest, in §3.1.6's order: a paused world; by day a body on its way, away from home, or home in daylight; by
    night one with an ask open to it, or with an intent of its own still waiting for its tick. The rest op is the
    inhabitant's only control, and a god has none."""
    day, night = world(tmp_path / "day", 60), world(tmp_path / "night", NIGHT - 1)

    async def by_day():
        async with served(day, tps=0.01, paused=True, pull_min=None) as (runner, hub, port):
            god = await Peer.open(port)
            assert "rest" not in await god.wait(kind("welcome"))
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            w = await me.wait(kind("welcome"))
            assert w["rest"] == {"from": 126, "to": 36, "tps": live.REST_TPS} and w["paused"] is True
            assert await refusal(me) == "paused"
            god.send(control("rest"))
            assert (await god.wait(kind("error")))["reason"] == "bad_control"
            me.send(control("run"))
            assert (await me.wait(kind("error")))["reason"] == "bad_control"
            god.send(control("run"))  # tick 60 at once, then one every 100 s
            await me.wait(tick_at(60))
            assert await refusal(me) == "day"
            me.send(act("go", 61, action="go_to", place="plaza"))
            assert (await me.wait(kind("ack")))["status"] == "applied"
            god.send(control("step"))
            await me.wait(tick_at(61))
            assert runner.sim.state["agents"][BODY]["route"] is not None
            assert await refusal(me) == "route"
            god.send(control("step"))
            await me.wait(tick_at(62))
            a = runner.sim.state["agents"][BODY]
            assert a["route"] is None and a["place"] == "plaza" != a["home"]
            assert await refusal(me) == "away"
            assert hub.rest is None

    async def by_night():
        async with served(night, tps=0.01, paused=True, pull_min=None) as (runner, hub, port):
            god = await Peer.open(port)
            await god.wait(kind("welcome"))
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            await me.wait(kind("welcome"))
            god.send(control("run"))
            await me.wait(tick_at(NIGHT - 1))  # 21:00 now, for 100 s
            a = runner.sim.state["agents"][BODY]
            assert runner.sim.state["tick"] == NIGHT and a["place"] == a["home"] and a["route"] is None
            # an ask standing for the body (in the shape Talk._hold_ask files one) is answered first. The rest reads the
            # view's own asks (inhabitant.open_asks, Engine 158: no whole view built for it), and one at its `until`
            # stands no more. Set back before the world's next tick, which never sees it.
            sim, p = runner.sim, runner.sim.state["player"]
            assert p["agent"] == BODY and "asks" not in p
            q = {"asker": 0, "action": "ask_food", "event": len(sim.events) - 1, "src": len(sim.events) - 1,
                 "until": NIGHT + 1}
            p["asks"] = [q]
            assert inhabitant.open_asks(sim, BODY) == [q]
            assert [x["from"] for x in inhabitant.view(sim, BODY)["asks"]] == [0]
            assert await refusal(me) == "ask"
            q["until"] = NIGHT
            assert inhabitant.open_asks(sim, BODY) == [] == inhabitant.view(sim, BODY)["asks"]
            del p["asks"]
            me.send(act("hi", NIGHT, action="say", target=0, text="Good night"))  # a line waits for its tick
            assert await refusal(me) == "pending"
            god.send(control("step"))
            assert (await me.wait(kind("ack")))["id"] == "hi"
            me.send(control("rest"))  # nothing waits now
            on = await me.wait(rest_status)
            assert on["rest"] == {"until": DAWN} and on["paused"] is False

    asyncio.run(by_day())
    asyncio.run(by_night())
    assert [r["why"] for r in side(night) if r["kind"] == "rest" and not r["on"]] == ["left"]  # stopped while resting


def test_rest_to_dawn(tmp_path):
    """A rest asked for at 21:00 lasts to the next 06:00 (status rest.until), at the rest pace; then rest:null, why
    "dawn", after the night's last tick and at the world's own pace again. The gods hear both, and the sidecar says
    when it began and ended."""
    out = world(tmp_path / "w", NIGHT)

    async def main():
        async with served(out, tps=20, rest_tps=400, hold=True) as (runner, hub, port):
            god = await Peer.open(port)
            assert "rest" not in await god.wait(kind("welcome"))
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            w = await me.wait(kind("welcome"))
            assert w["rest"] == {"from": 126, "to": 36, "tps": 400.0}
            me.send(control("rest"))
            on = await me.wait(rest_status)
            assert on["rest"] == {"until": DAWN} and on["tps"] == 400.0 and on["paused"] is False
            assert NIGHT <= on["view_tick"] < DAWN
            assert (await god.wait(rest_status))["rest"] == {"until": DAWN}
            off = await me.wait(rest_status)
            assert (off["rest"], off["why"], off["view_tick"], off["tps"], off["paused"]) == (None, "dawn", DAWN, 20.0, False)
            assert me.seen(kind("tick"))[-1]["tick"] == DAWN - 1  # the night's last tick came first
            g = await god.wait(rest_status)
            assert (g["rest"], g["why"]) == (None, "dawn")
            return on["view_tick"]

    since = asyncio.run(main())
    rest = [r for r in side(out) if r["kind"] == "rest"]
    assert [(r["on"], r["tick"], r.get("until"), r.get("why"), r["agent"]) for r in rest] == [
        (1, since, DAWN, None, BODY), (0, DAWN, None, "dawn", BODY)]
    assert rest[0]["tps"] == 400.0


def test_act_ends_rest(tmp_path):
    """An act while resting ends the rest at once: status why "act", ahead of anything the act brings back. The act
    lands on the coming tick, stamped (f) inside that tick on the pace of the wait it came in."""
    out = world(tmp_path / "w", NIGHT)

    async def main():
        async with served(out, tps=1, rest_tps=10, hold=True) as (runner, hub, port):
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            await me.wait(kind("welcome"))
            me.send(control("rest"))
            assert (await me.wait(rest_status))["rest"] == {"until": DAWN}
            t = (await me.wait(lambda m: m.get("type") == "tick" and m["tick"] > NIGHT))["tick"]  # a night tick, 0.1 s on
            me.send(act("x", t, action="wait"))
            off = await me.wait(lambda m: m.get("type") in ("status", "early", "ack"))
            assert off["type"] == "status" and (off["rest"], off["why"], off["tps"]) == (None, "act", 1.0), off
            ack = await me.wait(kind("ack"))
            assert (ack["id"], ack["status"], ack["tick"]) == ("x", "applied", t + 1)
            assert hub.rest is None and hub._pace() == 1.0
            return t

    t = asyncio.run(main())
    (rec,) = [r for r in side(out) if r["kind"] == "received" and r["id"] == "x"]
    assert rec["tick"] == t + 1 and 0 <= rec["act"]["f"] < SUB
    assert [r.get("why") for r in side(out) if r["kind"] == "rest"] == [None, "act"]


def test_a_key_a_fire_a_pause_and_leaving_end_a_rest(tmp_path):
    """`wake` (any key) ends a rest as "woken"; a fire the body witnesses, as "disturbed", after the tick that shows it;
    a god's pause, as "paused" (the gods get their own pause status); the inhabitant gone, as "left". A rest asked for
    again while resting is the same rest, said again."""
    out = world(tmp_path / "w", NIGHT)

    async def main():
        async with served(out, tps=1, rest_tps=20, hold=True, pull_min=None) as (runner, hub, port):
            god = await Peer.open(port)
            await god.wait(kind("welcome"))
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            await me.wait(kind("welcome"))

            async def rest():
                me.send(control("rest"))
                m = await me.wait(rest_status)
                assert m["rest"] == {"until": DAWN} and m["tps"] == 20.0, m

            async def ended():
                m = await me.wait(rest_status)
                assert m["rest"] is None, m
                return m

            await rest()
            await rest()  # again while resting
            me.send(control("wake"))
            assert (await ended())["why"] == "woken"
            await rest()
            family = 1 - runner.sim.state["agents"][BODY]["family"]  # the other household's
            god.send({"type": "intent", "id": "f", "verb": "fire", "args": {"family": family},
                      "seen_tick": runner.sim.state["tick"]})
            assert (await ended())["why"] == "disturbed"
            assert [e for m in me.seen(kind("tick")) for e in m["events"] if e["kind"] == "fire"]  # shown first
            await rest()
            god.send(control("pause"))
            m = await ended()
            assert (m["why"], m["paused"]) == ("paused", True)
            g = await god.wait(lambda m: m.get("type") == "status" and m["paused"] is True)
            assert "rest" not in g
            assert await refusal(me) == "paused"
            god.send(control("run"))
            await rest()
            me.close()
            assert await until(lambda: any(r.get("why") == "left" for r in side(out) if r["kind"] == "rest"))
            assert hub.rest is None

    asyncio.run(main())
    rest = [r for r in side(out) if r["kind"] == "rest"]
    assert [r["on"] for r in rest] == [1, 0] * 4
    assert [r["why"] for r in rest if not r["on"]] == ["woken", "disturbed", "paused", "left"]


def test_a_server_without_rest_offers_none(tmp_path):
    """--rest-tps 0: the inhabitant's welcome has no `rest` (an E156 client shows no button either way), and the op
    is refused like any other control of the gods'. A world faster than --rest-tps rests at its own pace."""
    out = world(tmp_path / "w", NIGHT)

    async def main():
        async with served(out, tps=0.01, paused=True, rest_tps=None) as (runner, hub, port):
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            assert "rest" not in await me.wait(kind("welcome"))
            me.send(control("rest"))
            assert (await me.wait(kind("error")))["reason"] == "bad_control"
        async with served(out, tps=50, rest_tps=12, hold=True) as (runner, hub, port):
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            assert (await me.wait(kind("welcome")))["rest"]["tps"] == 50.0
            me.send(control("rest"))
            assert (await me.wait(rest_status))["tps"] == 50.0

    asyncio.run(main())


def test_hold_until_inhabit(tmp_path):
    """--hold-until-inhabit: a reopened world ticks nothing until the first inhabitant's hello, then runs, and never
    holds again on its own; a god's step moves it a tick and leaves it held. With --paused too, the gods keep it."""
    out = world(tmp_path / "w", 50)

    async def main():
        async with served(out, tps=50, hold=True) as (runner, hub, port):
            god = await Peer.open(port)
            assert (await god.wait(kind("welcome")))["paused"] is True
            await asyncio.sleep(0.3)
            assert runner.sim.state["tick"] == 50
            god.send(control("step"))
            assert (await god.wait(kind("tick")))["tick"] == 50
            await asyncio.sleep(0.2)
            assert runner.sim.state["tick"] == 51 and hub.hold and hub.paused
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            assert (await me.wait(kind("welcome")))["paused"] is False
            assert (await god.wait(lambda m: m.get("type") == "status" and m["paused"] is False))["view_tick"] == 51
            assert (await me.wait(kind("tick")))["tick"] == 51
            await me.wait(lambda m: m.get("type") == "tick" and m["tick"] >= 53)
            me.close()
            await until(lambda: runner.inhabitant is None)
            t = runner.sim.state["tick"]
            await god.wait(lambda m: m.get("type") == "tick" and m["tick"] >= t + 3)  # nobody here, and it runs on
            assert not hub.paused and not hub.hold
        async with served(out, tps=50, paused=True, hold=True) as (runner, hub, port):
            t = runner.sim.state["tick"]
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            assert (await me.wait(kind("welcome")))["paused"] is True
            await asyncio.sleep(0.2)
            assert runner.sim.state["tick"] == t

    asyncio.run(main())
    recs = side(out)
    opened = [i for i, r in enumerate(recs) if r["kind"] == "open"][1]  # the first serve's reopen
    run = next(i for i, r in enumerate(recs) if r["kind"] == "control" and r.get("why") == "inhabit")
    assert [r["tick"] for r in recs[opened:run] if r["kind"] == "step"] == [50]  # the god's step, and no other
    assert recs[run]["op"] == "run" and opened < run


def test_the_flags(tmp_path, monkeypatch):
    got = {}

    async def serve(runner, host, port, tps, paused, **kw):
        got.update(kw, tick=runner.sim.state["tick"])

    monkeypatch.setattr(live, "serve", serve)
    monkeypatch.delenv(live.TOKEN_ENV, raising=False)
    live.main(["--out", str(tmp_path / "a"), "--agents", "6"])
    assert (got["rest_tps"], got["hold"]) == (live.REST_TPS, False)
    live.main(["--out", str(tmp_path / "a"), "--hold-until-inhabit", "--rest-tps", "0"])
    assert (got["rest_tps"], got["hold"]) == (None, True)
    live.main(["--out", str(tmp_path / "a"), "--rest-tps", "30"])
    assert got["rest_tps"] == 30.0
    for bad in ("-1", "1001", "nan"):
        with pytest.raises(SystemExit, match="--rest-tps"):
            live.main(["--out", str(tmp_path / "b"), "--rest-tps", bad])
    assert not os.path.exists(tmp_path / "b")


# ---------------------------------------------------------------------- the log a rest leaves
def test_rest_changes_no_log(tmp_path):
    """§3.1.7: the same world and the same (no) acts; one night rested through at the rest pace, one waited through at
    the world's own. events.jsonl is the same, byte for byte: pace can't reach the log, and no act is made in the
    night (f and w are wall time). Both are held until the hello, so both run from the same tick."""
    base = world(tmp_path / "base", NIGHT - 16)
    for name in ("rested", "waited"):
        shutil.copytree(base, tmp_path / name)
    end = DAWN + 20

    async def run(out: str, rest: bool):
        async with served(out, tps=50, rest_tps=1000, hold=True) as (runner, hub, port):
            loop, done, step = asyncio.get_running_loop(), asyncio.Event(), runner.step

            def stepped():  # stop at `end` exactly: paused before the loop can wait for another tick
                r = step()
                if runner.sim.state["tick"] >= end:
                    hub.paused = True
                    loop.call_soon_threadsafe(done.set)
                return r

            runner.step = stepped
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            await me.wait(kind("welcome"))
            if rest:
                await me.wait(tick_at(NIGHT - 1))
                me.send(control("rest"))
                on = await me.wait(rest_status)
                assert on["rest"] == {"until": DAWN} and on["tps"] == 1000.0
                off = await me.wait(rest_status)
                assert (off["why"], off["view_tick"]) == ("dawn", DAWN)
            await asyncio.wait_for(done.wait(), 60)
            assert runner.sim.state["tick"] == end and runner.inhabitant is not None

    asyncio.run(run(str(tmp_path / "rested"), True))
    asyncio.run(run(str(tmp_path / "waited"), False))
    rested, waited = (str(tmp_path / n) for n in ("rested", "waited"))
    assert [r.get("why") for r in side(rested) if r["kind"] == "rest"] == [None, "dawn"]
    assert not [r for r in side(waited) if r["kind"] == "rest"]
    assert len(log_bytes(rested)) > len(log_bytes(base)) and log_bytes(rested) == log_bytes(waited)
    with open(os.path.join(rested, "run.json")) as a, open(os.path.join(waited, "run.json")) as b:
        assert json.load(a) == json.load(b)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_resume_mid_rest(tmp_path):
    """A world killed (SIGKILL) while its inhabitant rests reopens to the bytes an uninterrupted world writes
    (test_persist's rule), and comes back at its own pace: a rest is never restored, the sidecar alone says it began."""
    base = world(tmp_path / "base", NIGHT - 4)
    crash, ref = str(tmp_path / "crash"), str(tmp_path / "ref")
    shutil.copytree(base, crash)
    shutil.copytree(base, ref)
    end = DAWN + 4
    r = live.LiveRunner(ref, StubMind())
    assert r.inhabit(BODY, "ref") is None  # the claim a hello makes
    while r.sim.state["tick"] < end:
        r.step()
    r.close()

    port = _free_port()
    with open(tmp_path / "live.log", "w") as log:
        p = subprocess.Popen([sys.executable, "-m", "asiimov.live", "--out", crash, "--port", str(port), "--tps", "20",
                              "--rest-tps", "40", "--hold-until-inhabit", "--no-warm-up"],
                             cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)

    async def main():
        deadline = time.monotonic() + 60
        while True:
            try:
                me = await Peer.open(port, scope="inhabitant", agent=BODY)
                break
            except OSError:
                assert p.poll() is None and time.monotonic() < deadline, open(tmp_path / "live.log").read()
                await asyncio.sleep(0.1)
        w = await me.wait(kind("welcome"))
        assert w["rest"]["tps"] == 40.0
        await me.wait(lambda m: m.get("type") == "tick" and m["tick"] >= NIGHT)
        me.send(control("rest"))
        assert (await me.wait(rest_status))["rest"] == {"until": DAWN}
        await me.wait(lambda m: m.get("type") == "tick" and m["tick"] >= NIGHT + 20)
        os.kill(p.pid, signal.SIGKILL)  # mid-night, likely mid-tick

    try:
        asyncio.run(main())
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
    rest = [r for r in side(crash) if r["kind"] == "rest"]
    assert [r["on"] for r in rest] == [1]  # begun, never ended
    runner = live.LiveRunner(crash, StubMind())
    assert NIGHT <= runner.sim.state["tick"] < DAWN  # from the newest snapshot (the day's, at 144), still night
    hub = live.Hub(runner, tps=20.0, paused=True, rest_tps=40.0, hold=True)
    assert hub.rest is None and hub._pace() == 20.0 and hub.hold
    hub.narr_pool.shutdown()
    assert runner.inhabit(BODY, "back") is None  # the visitor's hello claims the body the kill left held
    while runner.sim.state["tick"] < end:
        runner.step()
    runner.close()
    assert log_bytes(crash) == log_bytes(ref)


def test_a_hello_before_the_last_leave_applies_possesses_after_it(tmp_path):
    """A visitor who leaves between ticks leaves a release taken early at the coming tick, so close() takes no snapshot
    and the reopen re-runs the last recorded tick with that release still to come. The next hello for the body
    possesses it after the release, at its tick, never ahead of it while the body is still held (the engine would make
    two player events of one action). For P2-A's resumed worlds it is the normal path: a visit ends, the world parks,
    the visitor comes back. The bytes are those of a world that never stopped between the two visits."""
    base = world(tmp_path / "base", 60)  # 10:00: every tick has events, so the crash path goes back one tick
    out, ref = str(tmp_path / "w"), str(tmp_path / "ref")
    for path in (out, ref):
        shutil.copytree(base, path)
        r = live.LiveRunner(path, StubMind())
        assert r.inhabit(BODY, "first") is None  # the claim of the body `world` left held
        for _ in range(3):
            r.step()
        left = r.sim.state["tick"]
        r.leave("first")
        r.take_due()  # as the Hub does at once, between ticks
        if path == out:
            r.close()
            assert not os.path.exists(os.path.join(out, "snapshots", f"{left:08d}.json"))  # an act taken early
            r = live.LiveRunner(out, StubMind())
            assert r.sim.state["tick"] == left - 1  # resume's crash path: the last recorded tick runs again
            assert r._held_from() == (None, left + 1) and r.sim.state["player"]["agent"] == BODY
        assert r.inhabit(BODY, "again") is None
        assert [a["kind"] for a in r.run.player[left]] == ["release", "possess"]
        while r.sim.state["tick"] <= left + 1:
            r.step()
        assert r.sim.state["player"]["agent"] == BODY
        assert [e.kind for e in r.sim.events if e.tick == left and e.origin == "player"] == ["release", "possess"]
        r.close()
    assert log_bytes(out) == log_bytes(ref)


def test_hello_and_leave_before_pending_release_run_cleanly(tmp_path):
    """A visitor who connects and disconnects (or reconnects again) before a reopened world's pending release tick runs
    must schedule every release/possess behind the pending one instead of jumping ahead and corrupting the world."""
    base = world(tmp_path / "base", 60)

    def reopen_pending(path: str):
        shutil.copytree(base, path)
        r = live.LiveRunner(path, StubMind())
        assert r.inhabit(BODY, "first") is None
        for _ in range(3):
            r.step()
        left = r.sim.state["tick"]
        r.leave("first")
        r.take_due()
        r.close()
        r = live.LiveRunner(path, StubMind())
        assert r.sim.state["tick"] == left - 1
        assert r._held_from() == (None, left + 1)
        return r, left

    # Case 1: hello -> leave before `left` runs.
    out1 = str(tmp_path / "hl")
    r, left = reopen_pending(out1)
    assert r.inhabit(BODY, "again") is None
    r.leave("again")
    assert [a["kind"] for a in r.run.player[left]] == ["release", "possess", "release"]
    assert r._held_from() == (None, left + 1)
    while r.sim.state["tick"] <= left + 1:
        r.take_due()
        r.step()
    assert "player" not in r.sim.state
    assert [e.kind for e in r.sim.events if e.tick == left and e.origin == "player"] == ["release", "possess", "release"]
    r.close()
    # Replay matches byte-for-byte on reopen and full genesis-to-end replay.
    def check_replay(path: str):
        rep_dir = path + "_rep"
        shutil.copytree(path, rep_dir)
        rc = live.LiveRunner(rep_dir, StubMind())
        assert rc.sim.state["tick"] == left + 2
        rc.sim.finish()
        replay.replay(rc.sim.events)
        rc.close()

    check_replay(out1)

    # Case 2: hello -> leave -> hello again before `left` runs.
    out2 = str(tmp_path / "hlh")
    r, left = reopen_pending(out2)
    assert r.inhabit(BODY, "a") is None
    r.leave("a")
    assert r.inhabit(BODY, "b") is None
    assert [a["kind"] for a in r.run.player[left]] == ["release", "possess", "release", "possess"]
    assert r._held_from() == (BODY, left + 1)
    while r.sim.state["tick"] <= left + 1:
        r.take_due()
        r.step()
    assert r.sim.state["player"]["agent"] == BODY
    assert [e.kind for e in r.sim.events if e.tick == left and e.origin == "player"] == [
        "release", "possess", "release", "possess"]
    r.close()
    check_replay(out2)


def test_late_act_and_submit_wait_for_pending_reopen_possess(tmp_path):
    """In a reopened world whose old release is still pending at `left`, acts sent via `_take_late()` (while `left-1`
    computes) or `submit()` (before `left-1` runs) must wait for `left` after `[release, possess]`, apply to the new
    body, and never get dropped at release."""
    base = world(tmp_path / "base", 60)
    other = BODY + 1

    def reopen_pending(path: str):
        shutil.copytree(base, path)
        r = live.LiveRunner(path, StubMind())
        assert r.inhabit(BODY, "first") is None
        for _ in range(3):
            r.step()
        left = r.sim.state["tick"]
        r.leave("first")
        r.take_due()
        r.close()
        r = live.LiveRunner(path, StubMind())
        assert r.sim.state["tick"] == left - 1
        assert r._held_from() == (None, left + 1)
        return r, left

    def go_msg(iid: str, seen: int) -> dict:
        return act(iid, seen, action="go_to", place="market")

    def dropped(evs, tick: int) -> list:
        return [e for e in evs if e.tick == tick and e.kind == "receipt" and e.data.get("why") == "dropped at release"]

    # Subtest A: _take_late on the same body.
    r, left = reopen_pending(str(tmp_path / "a"))
    assert r.inhabit(BODY, "same") is None
    assert r._take_late(go_msg("g_same", left - 1), "same", "inhabitant", f=1) == (None, [], None)
    assert [a["kind"] for a in r.run.player[left]] == ["release", "possess", "act"]
    assert r.intents["g_same"]["tick"] == left
    while r.sim.state["tick"] <= left:
        r.take_due()
        r.step()
    assert not dropped(r.sim.events, left)
    rcpt = [e for e in r.sim.events if e.tick == left and e.kind == "receipt" and e.data.get("action") == "go_to"]
    assert len(rcpt) == 1 and rcpt[0].actor == BODY and rcpt[0].data["why"] == "heading there"
    r.close()

    # Subtest B: _take_late on a different body.
    r, left = reopen_pending(str(tmp_path / "b"))
    assert r.inhabit(other, "diff") is None
    assert r._take_late(go_msg("g_diff", left - 1), "diff", "inhabitant", f=1) == (None, [], None)
    assert [a["kind"] for a in r.run.player[left]] == ["release", "possess", "act"]
    assert r.intents["g_diff"]["tick"] == left
    while r.sim.state["tick"] <= left:
        r.take_due()
        r.step()
    assert not dropped(r.sim.events, left)
    rcpt = [e for e in r.sim.events if e.tick == left and e.kind == "receipt" and e.data.get("action") == "go_to"]
    assert len(rcpt) == 1 and rcpt[0].actor == other and rcpt[0].data["why"] == "heading there"
    r.close()

    # Subtest C: submit on a different body before left - 1 runs.
    r, left = reopen_pending(str(tmp_path / "c"))
    assert r.inhabit(other, "diff_s") is None
    assert r.submit(go_msg("s_diff", left - 1), "diff_s", "inhabitant", f=3) is None
    assert [a["kind"] for a in r.run.player[left]] == ["release", "possess", "act"]
    assert r.intents["s_diff"]["tick"] == left
    assert "f" not in r.intents["s_diff"]["act"]  # reset to 0 for the future tick
    while r.sim.state["tick"] <= left:
        r.take_due()
        r.step()
    assert not dropped(r.sim.events, left)
    rcpt = [e for e in r.sim.events if e.tick == left and e.kind == "receipt" and e.data.get("action") == "go_to"]
    assert len(rcpt) == 1 and rcpt[0].actor == other and rcpt[0].data["why"] == "heading there"
    r.close()

    # Subtest D: real Hub with --hold-until-inhabit and a slowed re-run tick (left - 1).
    out_d = str(tmp_path / "d")
    r0, left = reopen_pending(out_d)
    r0.close()

    async def main():
        async with served(out_d, tps=50, rest_tps=400, hold=True) as (runner, hub, port):
            loop = asyncio.get_running_loop()
            in_step = asyncio.Event()
            orig_step = runner.step

            def slow_step():
                if runner.sim.state["tick"] == left - 1:
                    loop.call_soon_threadsafe(in_step.set)
                    time.sleep(0.5)
                return orig_step()

            runner.step = slow_step
            me = await Peer.open(port, scope="inhabitant", agent=BODY)
            await me.wait(kind("welcome"))
            await asyncio.wait_for(in_step.wait(), timeout=5.0)
            me.send(go_msg("hub_go", left - 1))
            ack = await me.wait(lambda m: m.get("type") == "ack" and m.get("id") == "hub_go")
            assert (ack["status"], ack["tick"]) == ("applied", left), ack
            tmsg = await me.wait(tick_at(left))
            seen_evs = [e for m in me.seen(kind("early")) for e in m.get("events", [])] + tmsg["events"]
            assert not any(
                e["kind"] == "receipt" and e["data"].get("why") == "dropped at release"
                for e in seen_evs
            )
            assert any(
                e["kind"] == "receipt" and e["data"].get("action") == "go_to" and e["data"].get("why") == "heading there"
                for e in seen_evs
            )
            assert not dropped(runner.sim.events, left)
            rcpt = [e for e in runner.sim.events if e.tick == left and e.kind == "receipt" and e.data.get("action") == "go_to"]
            assert len(rcpt) == 1 and rcpt[0].actor == BODY and rcpt[0].data["why"] == "heading there"
            me.close()

    asyncio.run(main())
