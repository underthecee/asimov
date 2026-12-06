"""Live server fuzz (hardening before the play session): hostile client input, in god and inhabitant scope, never
crashes the server, kills the tick loop, hangs a connection or raises unhandled (in an asyncio task or the tick's
thread). Each refused input is answered (an ack, an error, or a close that says why), the world runs on, and a
fresh connection is still welcomed. Nothing accepted makes a tick, ack or view that json can't write strictly."""
import asyncio
import base64
import hashlib
import json
import os
import struct
import threading

from asiimov import live
from asiimov.minds import StubMind
from asiimov.sim import TICKS_PER_DAY
from asiimov.things import DEFAULTS as THINGS
from asiimov.worldmap import bounds

BIG = 10 ** 400
NAN, INF = float("nan"), float("inf")
# One of each wrong shape, and a few right ones: every field gets each.
ODD = [None, True, False, 0, 1, -1, 2.5, -0.0, BIG, -BIG, 2 ** 63, NAN, INF, -INF, "", " ", "x", "\ud800",
       "\udfff\ud800", "\x00\x07\x1b", "‮\u0000", "y" * 5000, [], [0, 0], [1, 2, 3], [[0], [0]], {},
       {"a": 1}, {"food": 1}, {"things": [0]}, json.loads("[" * 60 + "]" * 60)]
SHAPES = {  # odd shapes of the fields that hold a shape
    "to": [[True, 0], [0, False], [0.0, 0], ["0", "0"], [BIG, BIG], [-BIG, 0], [NAN, 0], [INF, -INF], [0], [0, 0, 0],
           {"x": 0, "y": 0}, "0,0", [[0], [0]], (0, 0), [2 ** 63, 0], [-(2 ** 63), 0]],
    "give": [{"food": BIG}, {"food": NAN}, {"food": True}, {"food": 1.0}, {"food": -1}, {"things": [BIG]},
             {"things": [True]}, {"things": [[1]]}, {"things": [1, 1]}, {"things": []}, {"things": [0] * 99},
             {"things": {"0": 1}}, {"things": "0"}, {"coin": 1, "x": 1}, {"food": [1]}, {"food": {"n": 1}}],
    "later": [{"give": {}, "want": {}, "due": 72}, {"give": {"food": 1}, "want": {}, "due": NAN},
              {"give": {"food": 1}, "want": {}, "due": INF}, {"give": {"food": 1}, "want": {}, "due": True},
              {"give": {"food": 1}, "want": {}, "due": -72}, {"give": {"food": 1}, "want": {}, "due": 72.0},
              {"give": {"food": 1}, "want": {}, "due": BIG - BIG % TICKS_PER_DAY + 72},
              {"give": {"food": 1}, "want": {}, "due": BIG}, {"give": {"food": 1.5}, "want": {}, "due": 72},
              {"give": {"things": [1]}, "want": {}, "due": 72}, {"give": [], "want": {}, "due": 72},
              {"give": {"food": 1}, "want": {}, "due": 72, "x": 1}, {"give": {"food": 1}}, [72]],
    "price": [BIG, 2 ** 63, NAN, INF, -1, True, 1.0, "3"],
    "thing": [BIG, 2 ** 63, NAN, True, -1, 1.0, "0", [0]],
    "target": [BIG, -BIG, NAN, True, 1.0, "2", [2], 10 ** 6],
    "text": ["\ud800", "a\ud800b", "\x00", "\n", "​", "a b", "z" * 10 ** 5, "\U0001f600" * 10],
}
SHAPES["want"] = SHAPES["give"]
ARGS = ("action", "target", "place", "text", "move", "price", "to", "thing", "give", "want", "later")


def world(out, mind=None, n=12):
    """A sandbox-ish world, so every field an act can carry is live: things, hold, typed talk and contracts."""
    return live.LiveRunner(out, mind or StubMind(), 4, n, things=json.loads(json.dumps(THINGS)), hold=True,
                           contracts=True, talk=live.talk_params(None, True))


def bases(r):
    """One right act of each kind the fields belong to."""
    x0, y0, _, _ = bounds(r.sim.map)
    due = (r.sim.state["tick"] // TICKS_PER_DAY + 1) * TICKS_PER_DAY + 72
    return [{"action": "walk", "to": [x0, y0]}, {"action": "go_to", "place": "market"}, {"action": "work"},
            {"action": "say", "target": 2, "text": "hello"}, {"action": "hail", "target": 2},
            {"action": "say", "target": 2, "text": "food?", "move": "wants_to_buy_food", "price": 3},
            {"action": "take", "thing": 0}, {"action": "hand", "thing": 0, "target": 2},
            {"action": "offer", "target": 2, "give": {"food": 1}, "want": {"coin": 1},
             "later": {"give": {}, "want": {"coin": 1}, "due": due}}]


def cases(r):
    """Intents with one field made odd: each arg of each act, and each of the intent's own fields."""
    for base in bases(r):
        for k in ARGS:
            for v in ODD + SHAPES.get(k, []):
                yield {"verb": "act", "args": {**base, k: v}}
    for k in ("verb", "seen_tick", "args", "id"):
        for v in ODD:
            yield {"verb": "act", "args": {"action": "work"}, k: v}
    for verb in ("fire", "possess", "release"):
        for v in ODD:
            yield {"verb": verb, "args": {"family": v, "agent": v} if v is not None else {}}
            yield {"verb": verb, "args": {"family": v} if verb == "fire" else {"agent": v}}


def strict(m):
    """What goes out: json that a strict parser takes (no NaN or Infinity), or the test fails here."""
    return json.dumps(m, allow_nan=False)


def test_every_odd_field_is_refused_in_both_scopes_and_on_the_late_path(tmp_path):
    r = world(str(tmp_path / "w"))
    for _ in range(3):
        r.step()
    assert r.inhabit(1, "c1") is None
    r.step()
    n = 0
    for scope in ("god", "inhabitant"):
        for c in cases(r):
            n += 1
            m = {"type": "intent", "id": c.pop("id", f"{scope[0]}{n}"), "seen_tick": r.sim.state["tick"], **c}
            act, why = r._check(m, scope)
            ack = r.submit(m, client="c1", scope=scope, f=0)
            assert ack is None or ack["type"] == "ack", (m, ack)
            if ack is not None:
                strict(ack)
            if why:  # the late path's check is the same, and runs in the tick's thread: it must not raise either
                late = r._take_late({**m, "id": f"L{n}"}, "c1", scope)
                assert late[0]["status"] == "rejected" and late[1:] == ([], None), late
    assert n > 1000
    for _ in range(6):  # the acts that were right apply, and the world runs on
        tick, events, acks = r.step()
        strict(live.msg("tick", tick=tick, events=live.event_dicts(events), view=r.view()))
        strict(r.inhabitant_tick(tick, live.event_dicts(events), 1))
        [strict(a) for a in acks]
    r.finish()


class WS:
    """A bare RFC 6455 client, masked as clients must be, that can send any bytes."""

    def __init__(self, reader, writer):
        self.r, self.w = reader, writer

    @classmethod
    async def connect(cls, port):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        key = base64.b64encode(os.urandom(16)).decode()
        w.write(f"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        head = await r.readuntil(b"\r\n\r\n")
        accept = base64.b64encode(hashlib.sha1((key + live.GUID).encode()).digest()).decode()
        assert head.startswith(b"HTTP/1.1 101") and accept.encode() in head
        return cls(r, w)

    def raw(self, op, payload, fin=True):
        mask, n = os.urandom(4), len(payload)
        size = bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 1 << 16 else \
            bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.w.write(bytes([(0x80 if fin else 0) | op]) + size + mask + live._unmask(payload, mask))

    def text(self, s):
        self.raw(1, s.encode("utf-8", "surrogatepass"))  # lone surrogates as the bytes a sloppy client sends

    def send(self, obj):
        self.raw(1, json.dumps(obj).encode())  # NaN, Infinity and \ud800 escapes, as Python writes them

    async def recv(self):
        b1, b2 = await asyncio.wait_for(self.r.readexactly(2), 10)
        n = b2 & 0x7F
        if n == 126:
            (n,) = struct.unpack(">H", await self.r.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack(">Q", await self.r.readexactly(8))
        data = await asyncio.wait_for(self.r.readexactly(n), 10)
        return None if b1 & 0x0F == 8 else json.loads(data)

    async def until(self, type_):
        while (m := await self.recv())["type"] != type_:
            pass
        return m

    async def ready(self):
        """Past the welcome and its backlog."""
        w = await self.until("welcome")
        while True:
            self.send({"type": "control", "op": "nope"})  # answered after the backlog: a marker
            m = await self.recv()
            while m["type"] != "error":
                m = await self.recv()
            return w


class GateMind(StubMind):
    """A stub whose calls wait while the gate is shut: a tick that is running stays running."""

    def __init__(self):
        super().__init__()
        self.gate, self.out = threading.Event(), threading.Event()
        self.gate.set()

    def decide(self, req):
        self.out.set()
        self.gate.wait(20)
        return super().decide(req)


HELLO = ("protocol", "scope", "agent", "since", "token")


def test_hostile_frames_hellos_intents_and_controls_over_the_wire(tmp_path):
    mind = GateMind()
    r = world(str(tmp_path / "w"), mind, n=20)
    while r.sim.state["tick"] < TICKS_PER_DAY // 2:
        r.step()
    aid = next(a["id"] for a in r.sim.state["agents"] if not a["asleep"] and a["sleep_tick"] > r.sim.state["tick"] + 60)
    unhandled = []

    async def main():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _, ctx: unhandled.append(ctx))
        ready = loop.create_future()
        task = asyncio.ensure_future(live.serve(r, port=0, paused=True, token="s3cret",
                                                started=lambda port, hub: ready.set_result((port, hub))))
        port, hub = await ready
        ok = {"type": "hello", "protocol": 3, "token": "s3cret"}

        async def refused(*sends, raw=None):
            """A connection whose first message is refused: it is told why and closed, not left hanging."""
            c = await WS.connect(port)
            if raw is not None:
                c.raw(*raw) if isinstance(raw, tuple) else c.text(raw)
            for s in sends:
                c.send(s)
            m = await c.recv()
            assert m is None or m["type"] == "error", m
            while m is not None:
                m = await c.recv()

        # Before hello: not json, json that is no object, too deep, too big, bad utf-8, binary, intent first.
        for raw in ("", "hello", "{", "[]", "1", "null", "true", '"s"', "NaN", "-Infinity", "1e400", "9" * 4400,
                    "[" * 100000, '{"type": 1}', '{"type": "hello"', "\ud800", "{}", '{"type": "hello", "protocol": 3, "token": "s3cret"' + "}" * 2,
                    (1, b"\xff\xfe"), (2, b"{}"), (1, b"\xed\xa0\x80"), (0, b"{}"), (9, b"x" * 126), (3, b"")):
            await refused(raw=raw)
        await refused({"type": "intent", "id": "early", "verb": "fire", "args": {"family": 0}, "seen_tick": 0})
        await refused({"type": "control", "op": "run"})
        for k in HELLO:  # each field of hello, each odd value: refused or welcomed, never hung
            for v in ODD + ["god", "inhabitant", 3, aid]:
                c = await WS.connect(port)
                c.send({**ok, k: v})
                m = await c.recv()
                assert m is not None and m["type"] in ("welcome", "error"), (k, v, m)
                if m["type"] == "error":
                    assert await c.recv() is None
                c.w.close()
        await asyncio.sleep(0.05)  # an inhabitant that left is released between ticks

        god = await WS.connect(port)
        god.send(ok)
        await god.ready()
        me = await WS.connect(port)
        me.send({**ok, "scope": "inhabitant", "agent": aid})
        await me.ready()
        for c, scope in ((god, "god"), (me, "inhabitant")):
            c.send(ok)  # a second hello
            assert (await c.recv())["reason"] == "bad_message"
            for raw in ("x", "[]", "1e400", "NaN", "[" * 100000, '{"type": "leave"}', '{"type": "hello"}', '"\\ud800"'):
                c.text(raw)
                assert (await c.recv())["reason"] == "bad_message"
            for op in ODD + ["speed"]:
                for tps in ([NAN, INF, -INF, BIG, -1, 0, 1e-300, 1e300, True, "1", [1], None] if op == "speed" else [1]):
                    c.send({"type": "control", "op": op, "tps": tps})
                    assert (await c.recv())["reason"] == "bad_control"
            n = acks = 0
            for case in cases(r):
                n += 1
                c.send({"type": "intent", "id": f"w{scope[0]}{n}", "seen_tick": r.sim.state["tick"], **case})
            c.send({"type": "control", "op": "nope"})  # answered once every intent before it is
            while (m := await c.recv())["type"] != "error":
                acks += m["type"] == "ack" and m["status"] == "rejected"
            assert acks > n * 0.9, (acks, n)  # the right ones wait for their tick
            strict(hub.runner.view())

        # Mid-tick: acts go to the running tick's fixed point, in the tick's thread (the _late path).
        mind.gate.clear()
        mind.out.clear()
        late_seen = False
        for _ in range(20):
            god.send({"type": "control", "op": "step"})
            await god.until("status")
            for _ in range(100):
                if mind.out.is_set() and hub.stepping:
                    break
                await asyncio.sleep(0.01)
            if mind.out.is_set() and hub.stepping:
                late_seen = True
                break
            mind.gate.set()
            await god.until("tick")
            mind.gate.clear()
        assert late_seen, "a tick with a mind call out"
        drop = await WS.connect(port)  # a client that leaves mid-tick
        drop.send(ok)  # its hello waits for the tick's end, and it is gone by then
        n = 0
        for case in cases(r):
            if case["verb"] != "act" or n > 400:
                continue
            n += 1
            me.send({"type": "intent", "id": f"late{n}", "seen_tick": r.sim.state["tick"], **case})
        drop.w.close()
        await asyncio.sleep(0.3)  # the tick's thread takes them while the minds' calls are out
        mind.gate.set()
        me.send({"type": "control", "op": "nope"})  # drained after the tick: answered after every late ack
        kinds = []
        while (m := await me.recv())["type"] != "error":
            kinds.append(m["type"] if m["type"] != "ack" else m["status"])
        assert "tick" in kinds and kinds.index("rejected") < kinds.index("tick"), kinds  # refused mid-tick
        assert kinds.count("rejected") > n * 0.9, (kinds.count("rejected"), n)

        # After it all: the tick loop runs, and a fresh connection is welcomed and answered.
        assert not task.done()
        fresh = await WS.connect(port)
        fresh.send(ok)
        await fresh.until("welcome")
        fresh.send({"type": "control", "op": "step"})
        t = await fresh.until("tick")
        strict(t)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    assert not unhandled, unhandled
    side = [json.loads(l) for l in open(tmp_path / "w" / "runner.jsonl")]
    assert any(s["kind"] == "refused" and s["reason"] == "bad_token" for s in side)


def test_what_a_refused_hello_sent_after_it_is_not_taken(tmp_path):
    """A hello the hub refuses between ticks (body_taken, bad_since) closed the connection but left what it had
    queued behind it: an intent ran with scope None, past both scope checks, and could release another's body."""
    r = world(str(tmp_path / "w"))
    r.step()

    async def main():
        ready = asyncio.get_running_loop().create_future()
        task = asyncio.ensure_future(live.serve(r, port=0, paused=True,
                                                started=lambda port, hub: ready.set_result(port)))
        port = await ready
        me = await WS.connect(port)
        me.send({"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": 1})
        await me.ready()
        for hello in ({"scope": "inhabitant", "agent": 1}, {"scope": "inhabitant", "agent": 10 ** 6},
                      {"since": 10 ** 9}):
            c = await WS.connect(port)
            c.send({"type": "hello", "protocol": 3, **hello})  # one write: drained together
            c.send({"type": "intent", "id": f"x{len(hello)}{hello.get('agent')}", "verb": "release", "args": {},
                    "seen_tick": 1})
            assert (await c.recv())["type"] == "error" and await c.recv() is None
        me.send({"type": "control", "op": "nope"})
        await me.until("error")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    assert r.inhabitant == {"client": r.inhabitant["client"], "agent": 1} and r._held_agent() == 1
    side = [json.loads(l) for l in open(tmp_path / "w" / "runner.jsonl")]
    assert not [s for s in side if s["kind"] in ("received", "rejected") and str(s.get("id")).startswith("x")]


def test_a_client_that_resets_during_the_handshake_is_refused_not_unhandled(tmp_path):
    """handshake() read the request with no guard for a reset: ConnectionResetError escaped Hub.handle."""
    import socket
    r = world(str(tmp_path / "w"))
    unhandled = []

    async def main():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _, ctx: unhandled.append(ctx))
        ready = loop.create_future()
        task = asyncio.ensure_future(live.serve(r, port=0, paused=True,
                                                started=lambda port, hub: ready.set_result(port)))
        port = await ready
        for part in (b"", b"GET / HTTP/1.1\r\n"):
            s = socket.socket()
            s.connect(("127.0.0.1", port))
            s.sendall(part)
            await asyncio.sleep(0.05)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # close with a reset
            s.close()
            await asyncio.sleep(0.05)
        c = await WS.connect(port)
        c.send({"type": "hello", "protocol": 3})
        await c.until("welcome")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    assert not unhandled, unhandled
