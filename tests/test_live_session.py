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
