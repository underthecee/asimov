"""Live sessions under failure: an engine error mid-tick ends the session loudly but tells every client why,
and closing the runner after it neither hides the error nor snapshots a half-applied tick; joins, leaves and
rejoins of an inhabitant in a running world. Ports 18300-18399."""
import asyncio
import json
import os

import pytest

from asiimov import live
from asiimov.minds import StubMind
from test_live import WS

SEED, AGENTS = 3, 8


class Boom(Exception):
    pass


class DiesFirst(StubMind):
    """A stub mind whose decide raises, once armed, in a tick that has made no event yet: an engine error in
    the tick's thread, with the world's state half into a tick that the log doesn't show."""
    runner, armed = None, False

    def decide(self, req):
        if self.armed and len(self.runner.sim.events) == self.runner.run.hashed:
            raise Boom("engine error mid-tick")
        return super().decide(req)


def side(out):
    with open(os.path.join(out, "runner.jsonl")) as f:
        return [json.loads(l) for l in f]


async def _serve(runner, port, **kw):
    ready = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(live.serve(runner, port=port, started=lambda p, hub: ready.set_result(hub), **kw))
    return task, await ready


async def _hello(port, **hello):
    c = await WS.connect(port)
    c.send({"type": "hello", "protocol": live.PROTOCOL, **hello})
    w = await c.recv()
    assert w["type"] == "welcome", w
    return c, w


def test_an_engine_error_mid_tick_tells_every_client_why_and_the_server_exits_loudly(tmp_path):
    out = str(tmp_path / "w")
    runner = live.LiveRunner(out, DiesFirst(), SEED, AGENTS)
    runner.mind.runner = runner
    for _ in range(30):
        runner.step()

    async def main():
        task, hub = await _serve(runner, 18301, paused=True, tps=200)
        god, _ = await _hello(18301, scope="god")
        body, _ = await _hello(18301, scope="inhabitant", agent=2)
        runner.mind.armed = True
        god.send({"type": "control", "op": "run"})
        for c in (god, body):
            assert (await c.until("error"))["reason"] == "engine_error"
            assert await c.recv() is None  # then the close frame, which repeats it
        with pytest.raises(Boom):
            await task  # the server doesn't step the world on: the error goes up, loudly

    asyncio.run(main())
    tick = runner.sim.state["tick"]
    assert len(runner.sim.events) == runner.run.hashed  # the failed tick made no event: close() would snapshot it
    runner.close()  # as main()'s finally does after the error: no second exception, and no half-applied snapshot
    assert not os.path.exists(os.path.join(out, "snapshots", f"{tick:08d}.json"))
    kinds = [r["kind"] for r in side(out)]
    assert kinds[-2:] == ["engine_error", "close"]


def _intent(iid, verb, args, seen):
    return {"type": "intent", "id": iid, "verb": verb, "args": args, "seen_tick": seen}


async def _gone(c):
    """Until the server closes `c`: the error's reason, if it sent one."""
    why = None
    try:
        while (m := await c.recv()) is not None:
            why = m.get("reason", why) if m.get("type") == "error" else why
    except asyncio.IncompleteReadError:
        pass
    return why


def test_in_a_running_world_a_body_is_taken_once_left_mid_tick_and_rejoined(tmp_path):
    out = str(tmp_path / "w")
    runner = live.LiveRunner(out, StubMind(), SEED, AGENTS)
    for _ in range(30):
        runner.step()

    async def main():
        task, hub = await _serve(runner, 18302, tps=40)
        god, _ = await _hello(18302, scope="god")
        a, w = await _hello(18302, scope="inhabitant", agent=2)
        b = await WS.connect(18302)  # a second client for the same body, while the first is connected
        b.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "inhabitant", "agent": 2})
        assert await _gone(b) == "body_taken"
        c = await WS.connect(18302)  # nor any other body: one player in a world
        c.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "inhabitant", "agent": 3})
        assert await _gone(c) == "body_taken"
        t = await a.until("tick")
        for k in range(3):  # acts as ticks run, the last left pending as its client goes
            a.send(_intent(f"a{k}", "act", {"action": "work" if k % 2 else "rest"}, t["tick"]))
        a.w.close()
        for _ in range(50):  # the same player comes back: its body is free again once the leave is drained
            a2 = await WS.connect(18302)
            a2.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "inhabitant", "agent": 2})
            m = await a2.recv()
            if m["type"] == "welcome":
                break
            assert m["reason"] == "body_taken"
            await asyncio.sleep(0.05)
        else:
            raise AssertionError("the body was never free again")
        assert runner.inhabitant == {"client": next(c.name for c in hub.conns if c.scope == "inhabitant"), "agent": 2}
        await a2.until("tick")
        await a2.until("tick")
        assert runner.sim.state["player"]["agent"] == 2
        a2.w.close()
        while (runner.sim.state.get("player") or {}).get("agent") is not None:  # its leaving releases the body
            await god.until("tick")
        assert runner.inhabitant is None and not any(isinstance(i, str) and i.startswith("a") for i in hub.waiters)
        a3, _ = await _hello(18302, scope="inhabitant", agent=3)  # and the world takes a player again
        await a3.until("tick")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    runner.close()
    acks = [r for r in side(out) if r["kind"] in ("applied", "rejected") and str(r.get("id", "")).startswith("a")]
    assert sorted(r["id"] for r in acks) == ["a0", "a1", "a2"]


@pytest.mark.parametrize("paused", [True, False])
def test_what_a_client_sends_after_a_refused_hello_is_never_taken(tmp_path, paused):
    """A hello refused at the drain (body_taken, bad_agent) leaves the client with no scope; anything it sent
    behind that hello, read before the refusal, must not then pass as a god's intent."""
    out = str(tmp_path / "w")
    runner = live.LiveRunner(out, StubMind(), SEED, AGENTS)
    for _ in range(30):
        runner.step()
    port = 18303 + paused

    async def main():
        task, hub = await _serve(runner, port, paused=paused, tps=40)
        a, _ = await _hello(port, scope="inhabitant", agent=2)
        tick = runner.sim.state["tick"]
        for agent, why in ((2, "body_taken"), (AGENTS + 5, "bad_agent")):
            b = await WS.connect(port)
            b.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "inhabitant", "agent": agent})
            b.send(_intent(f"x{agent}", "fire", {"family": 1}, tick))  # behind the hello, before its refusal
            b.send(_intent(f"y{agent}", "possess", {"agent": 4}, tick))
            assert await _gone(b) == why
        a.send({"type": "hello"})  # (a bad message from the inhabitant: an ack, so the drain above is done)
        await a.until("ack")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    runner.close()
    assert not [i for i in runner.intents if i[0] in "xy"]  # before the fix: x2 (a fire) was taken as god's
    assert not [r for r in side(out) if str(r.get("id", ""))[:1] in ("x", "y")]
