"""scripts/web_play.py: the browser gateway's frames, files, checks and proxy, against a real live world and a fake."""
import ast
import asyncio
import importlib.util
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time

import pytest

from asiimov import live
from asiimov.minds import StubMind

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "web_play.py")
spec = importlib.util.spec_from_file_location("web_play", SCRIPT)
wp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wp)


# ---------------------------------------------------------------------- helpers
class Feed:
    """A StreamReader fed with bytes, for the codec."""

    def __init__(self, data: bytes):
        self.r = asyncio.StreamReader()
        self.r.feed_data(data)
        self.r.feed_eof()


def read(data: bytes, masked: bool, max_size: int = 64 << 20, **kw):
    async def go():
        return await wp.read_message(Feed(data).r, masked=masked, max_size=max_size, **kw)
    return asyncio.run(go())


def raw_frame(op, payload, fin=True, rsv=0, mask=None, length=None):
    n = len(payload) if length is None else length
    b1 = (0x80 if fin else 0) | rsv | op
    mbit = 0x80 if mask else 0
    if n < 126:
        h = struct.pack(">BB", b1, mbit | n)
    elif n < 1 << 16:
        h = struct.pack(">BBH", b1, mbit | 126, n)
    else:
        h = struct.pack(">BBQ", b1, mbit | 127, n)
    if mask:
        return h + mask + wp._mask(payload, mask)
    return h + payload


async def until(pred, timeout=10.0, step=0.02):
    """Poll `pred` (sync or async) until it is truthy or the deadline passes; returns its last value."""
    deadline = time.monotonic() + timeout
    while True:
        v = pred()
        if asyncio.iscoroutine(v):
            v = await v
        if v or time.monotonic() > deadline:
            return v
        await asyncio.sleep(step)


def side(out):
    p = os.path.join(out, "runner.jsonl")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [json.loads(l) for l in f if l.strip()]


async def upstream(tmp, token=None, paused=True, tps=20.0, agents=8):
    out = str(tmp / "world")
    runner = live.LiveRunner(out, StubMind(), 1, agents)
    ready = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(live.serve(runner, port=0, paused=paused, tps=tps, token=token,
                                            started=lambda p, hub: ready.set_result(p)))
    port = await ready
    return runner, task, port, out


async def down(runner, task):
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    runner.close()


async def gateway(up_url, policy=None, build=None, **kw):
    kw.setdefault("observer", False)
    gw = wp.Gateway(up_url, policy or wp.Policy(), build, **kw)
    port = await gw.start("127.0.0.1", 0)
    return gw, port


class Client:
    def __init__(self, r, w):
        self.r, self.w = r, w

    @classmethod
    async def open(cls, port, headers=None, path="/ws"):
        r, w = await wp.ws_connect(f"ws://127.0.0.1:{port}{path}", 5, headers=headers)
        return cls(r, w)

    def send(self, m):
        self.w.write(wp.encode_frame(1, json.dumps(m).encode(), mask=True))

    async def recv_raw(self, timeout=10, on_ping="pong"):
        cb = (lambda d: self.w.write(wp.encode_frame(10, d, mask=True))) if on_ping == "pong" else None
        return await asyncio.wait_for(wp.read_message(self.r, masked=False, max_size=1 << 30, on_ping=cb), timeout)

    async def recv(self, timeout=10):
        """The next text message as a dict, or ("close", code, reason)."""
        op, p = await self.recv_raw(timeout)
        if op == 8:
            return ("close", *wp.parse_close(p))
        return json.loads(p)

    async def until_type(self, t, timeout=10):
        deadline = time.monotonic() + timeout
        while True:
            m = await self.recv(max(0.1, deadline - time.monotonic()))
            if isinstance(m, tuple) or m.get("type") == t:
                return m

    def close(self):
        self.w.close()


def hello(**kw):
    return {"type": "hello", "protocol": live.PROTOCOL, **kw}


async def refused_with(c):
    """The error and the close a refused hello gets."""
    err = await c.recv()
    cl = await c.recv()
    return err, cl


async def http(port, path, method="GET", headers=None):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    h = "".join(f"{k}: {v}\r\n" for k, v in (headers or {}).items())
    w.write(f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{h}\r\n".encode("latin-1"))
    await w.drain()
    data = await asyncio.wait_for(r.read(), 10)
    w.close()
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split(" ")[1])
    hdrs = {}
    for l in lines[1:]:
        k, _, v = l.partition(":")
        hdrs.setdefault(k.strip().lower(), v.strip())
    return status, hdrs, body


# ---------------------------------------------------------------------- 1. frame codec
@pytest.mark.parametrize("n", [0, 125, 126, 65535, 65536, 5 << 20])
@pytest.mark.parametrize("mask", [False, True])
def test_frames_of_every_length_round_trip(n, mask):
    payload = os.urandom(n)
    f = wp.encode_frame(1, payload, mask=mask)
    assert bool(f[1] & 0x80) == mask
    assert read(f, masked=mask) == (1, payload)


def test_a_masked_frame_masks_its_payload():
    f = wp.encode_frame(1, b"hello world", mask=True)
    assert b"hello world" not in f


@pytest.mark.parametrize("data,masked,code", [
    (raw_frame(9, b"x" * 126, length=126), False, 1002),                 # control frame over 125
    (raw_frame(9, b"x", fin=False), False, 1002),                         # fragmented control frame
    (raw_frame(1, b"x", rsv=0x40), False, 1002),                          # RSV1
    (raw_frame(1, b"x"), True, 1002),                                     # a browser that doesn't mask
    (raw_frame(1, b"x", mask=b"abcd"), False, 1002),                      # a server that does
    (raw_frame(2, b"x", mask=b"abcd"), True, 1003),                       # binary
    (raw_frame(1, b"x" * 200, mask=b"abcd"), True, 1009),                 # over max_size
    (raw_frame(0, b"x", mask=b"abcd"), True, 1002),                       # continuation with nothing to continue
    (raw_frame(1, b"a", fin=False, mask=b"abcd") + raw_frame(1, b"b", mask=b"abcd"), True, 1002),
    (raw_frame(5, b"", mask=b"abcd"), True, 1002),                        # unknown opcode
])
def test_protocol_errors_carry_their_close_codes(data, masked, code):
    with pytest.raises(wp.WSProtoError) as e:
        read(data, masked=masked, max_size=100)
    assert e.value.code == code


def test_fragments_are_reassembled_and_control_frames_between_them_are_answered():
    k = b"wxyz"
    pings, pongs = [], []
    data = (raw_frame(1, b"Hel", fin=False, mask=k) + raw_frame(9, b"p1", mask=k)
            + raw_frame(0, b"lo, ", fin=False, mask=k) + raw_frame(10, b"p2", mask=k)
            + raw_frame(0, b"world", mask=k))
    assert read(data, masked=True, on_ping=pings.append, on_pong=pongs.append) == (1, b"Hello, world")
    assert pings == [b"p1"] and pongs == [b"p2"]


def test_a_fragmented_message_over_the_limit_is_refused():
    data = raw_frame(1, b"x" * 60, fin=False, mask=b"abcd") + raw_frame(0, b"x" * 60, mask=b"abcd")
    with pytest.raises(wp.WSProtoError) as e:
        read(data, masked=True, max_size=100)
    assert e.value.code == 1009


def test_close_payloads():
    assert wp.parse_close(wp.close_payload(4000, "body_taken")) == (4000, "body_taken")
    assert wp.parse_close(b"") == (1005, "")
    assert read(raw_frame(8, wp.close_payload(1000, "bye")), masked=False) == (8, wp.close_payload(1000, "bye"))
    assert wp.accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="  # RFC 6455's example


def test_policy_checks_in_order_and_rewrites_the_token():
    p = wp.Policy(invite="x", max_sessions=1, agent=3)
    args = dict(invite_ok=False, inhabitant_busy=True, open_sessions=1)
    assert p.refuse({"scope": "god"}, **args) == "invite_required"
    assert p.refuse({"scope": "god"}, **{**args, "invite_ok": True}) == "busy"
    args = dict(invite_ok=True, inhabitant_busy=True, open_sessions=0)
    assert p.refuse({}, **args) == "god_refused"
    assert p.refuse({"scope": "inhabitant", "agent": 4}, **args) == "agent_locked"
    assert p.refuse({"scope": "inhabitant", "agent": 3}, **args) == "body_taken"
    assert p.refuse({"scope": "inhabitant", "agent": 3}, **{**args, "inhabitant_busy": False}) is None
    assert json.loads(wp.Policy(token="T").rewrite({"type": "hello", "token": "bad"}))["token"] == "T"
    assert "token" not in json.loads(wp.Policy().rewrite({"type": "hello", "token": "bad"}))


# ---------------------------------------------------------------------- 2. static files
@pytest.fixture
def build(tmp_path):
    b = tmp_path / "build"
    b.mkdir()
    (b / "index.html").write_text("<!doctype html><title>game</title>")
    (b / "game.js").write_text("console.log(1)")
    (b / "game.wasm").write_bytes(b"\0asm" + b"\1" * 300_000)
    (b / "game.pck").write_bytes(b"GDPC" + b"\2" * 3_000_000)
    (b / ".x").write_text("hidden")
    (b / "a").mkdir()
    (b / "a" / "b").write_text("nested")
    secret = tmp_path / "secret.html"
    secret.write_text("outside")
    os.symlink(secret, b / "leak.html")
    return str(b)


def test_static_files(build):
    import gzip

    async def main():
        gw, port = await gateway("ws://127.0.0.1:9/", build=build)
        try:
            s, h, body = await http(port, "/play/game.wasm")
            assert s == 200 and h["content-type"] == "application/wasm" and h["cache-control"] == "no-cache"
            assert body == open(os.path.join(build, "game.wasm"), "rb").read()
            for k, v in (("connection", "close"), ("x-content-type-options", "nosniff"),
                         ("referrer-policy", "no-referrer"), ("x-frame-options", "DENY")):
                assert h[k] == v
            s, h2, body = await http(port, "/play/game.pck")
            assert h2["content-type"] == "application/octet-stream" and len(body) == 3_000_004
            s, h3, _ = await http(port, "/play/game.js")
            assert h3["content-type"] == "text/javascript; charset=utf-8"
            s, h4, body = await http(port, "/play/game.wasm", headers={"If-None-Match": h["etag"]})
            assert s == 304 and body == b""
            s, h5, body = await http(port, "/play/game.pck", headers={"Accept-Encoding": "gzip, br"})
            assert s == 200 and h5["content-encoding"] == "gzip" and h5["vary"] == "Accept-Encoding"
            assert gzip.decompress(body) == open(os.path.join(build, "game.pck"), "rb").read()
            assert int(h5["content-length"]) == len(body) < 3_000_004
            s, h6, body = await http(port, "/play/game.wasm", method="HEAD")
            assert s == 200 and body == b"" and int(h6["content-length"]) == 300_004
            assert (await http(port, "/play/game.wasm", method="POST"))[0] == 405
            s, h7, _ = await http(port, "/play?inhabit=3")
            assert s == 301 and h7["location"] == "/play/?inhabit=3"
            s, h8, _ = await http(port, "/play/")
            assert s == 302 and h8["location"] == "/"
            s, _, body = await http(port, "/play/?inhabit=3")
            assert s == 200 and b"<title>game</title>" in body
            for bad in ("/play/../web_play.py", "/play/%2e%2e/x", "/play/a/b", "/play/.x", "/play/x%00.html",
                        "/play/a%5cb.html", "/play/leak.html", "/play/missing.js", "/play/game.py", "/nope"):
                assert (await http(port, bad))[0] == 404, bad
            assert (await http(port, "/healthz"))[2] == b"ok"
        finally:
            await gw.stop()
    asyncio.run(main())


def test_a_missing_build_says_so(tmp_path):
    async def main():
        gw, port = await gateway("ws://127.0.0.1:9/", build=str(tmp_path / "none"))
        try:
            s, h, body = await http(port, "/play/?inhabit=1")
            assert s == 503 and b"build" in body
        finally:
            await gw.stop()
    asyncio.run(main())


def test_static_path_keeps_inside_its_root(build):
    assert wp.static_path(build, "index.html") == os.path.realpath(os.path.join(build, "index.html"))
    for bad in ("../secret.html", "a/b", ".x", "leak.html", "x\0.html", "a\\b.html", "", "game.exe"):
        assert wp.static_path(build, bad) is None, bad


# ---------------------------------------------------------------------- 3 to 6, 10. a real live world
def test_an_inhabitant_is_welcomed_with_the_gateways_token_whatever_it_sent(tmp_path):
    async def main():
        runner, task, uport, out = await upstream(tmp_path, token="REAL-UPSTREAM-TOKEN")
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(token="REAL-UPSTREAM-TOKEN"))
        try:
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=3, token="wrong"))
            w = await c.recv()
            assert w["type"] == "welcome" and w["scope"] == "inhabitant", w
            assert not [l for l in side(out) if l["kind"] == "refused"]
            c.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


@pytest.mark.parametrize("allow_god", [False, True])
def test_god_scope_is_refused_unless_allowed(tmp_path, allow_god):
    async def main():
        runner, task, uport, out = await upstream(tmp_path)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(allow_god=allow_god))
        try:
            c = await Client.open(port)
            c.send(hello(scope="god"))
            if allow_god:
                assert (await c.recv())["type"] == "welcome"
            else:
                err, cl = await refused_with(c)
                assert err == {"type": "error", "protocol": 3, "reason": "god_refused"}
                assert cl == ("close", 4000, "god_refused")
                assert not [l for l in side(out) if l["kind"] == "client"]
                assert gw.refused == {"god_refused": 1}
            c.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


def test_refusals_agent_locked_body_taken_and_busy(tmp_path):
    async def main():
        runner, task, uport, out = await upstream(tmp_path, paused=False, tps=20)
        url = f"ws://127.0.0.1:{uport}/"
        gw, port = await gateway(url, wp.Policy(agent=3, max_sessions=8))
        try:
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=4))
            err, cl = await refused_with(c)
            assert err["reason"] == "agent_locked" and cl == ("close", 4000, "agent_locked")
        finally:
            await gw.stop()
        gw, port = await gateway(url, wp.Policy(max_sessions=8))
        try:
            a = await Client.open(port)
            a.send(hello(scope="inhabitant", agent=3))
            assert (await a.recv())["type"] == "welcome"
            b = await Client.open(port)
            b.send(hello(scope="inhabitant", agent=4))
            err, cl = await refused_with(b)
            assert err["reason"] == "body_taken" and cl == ("close", 4000, "body_taken")
            assert (await a.until_type("tick"))["type"] == "tick"  # the first still plays
            assert (await a.until_type("tick"))["type"] == "tick"
            a.close()
        finally:
            await gw.stop()
        gw, port = await gateway(url, wp.Policy(max_sessions=1, allow_god=True))
        try:
            a = await Client.open(port)
            a.send(hello(scope="god"))
            assert (await a.recv())["type"] == "welcome"
            b = await Client.open(port)
            b.send(hello(scope="god"))
            err, cl = await refused_with(b)
            assert err["reason"] == "busy" and cl == ("close", 4000, "busy")
            a.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


@pytest.mark.parametrize("how", ["close_frame", "hang_up"])
def test_a_browser_that_goes_releases_the_body(tmp_path, how):
    async def main():
        runner, task, uport, out = await upstream(tmp_path)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/")
        try:
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=2))
            assert (await c.recv())["type"] == "welcome"
            if how == "close_frame":
                c.w.write(wp.encode_frame(8, wp.close_payload(1000), mask=True))
            else:
                c.close()
            assert await until(lambda: [l for l in side(out) if l["kind"] == "leave" and l["agent"] == 2], 10)
            assert await until(lambda: not gw.active, 5)
            # and the body can be taken again at once
            c2 = await Client.open(port)
            c2.send(hello(scope="inhabitant", agent=2))
            assert (await c2.recv())["type"] == "welcome"
            c2.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


def test_no_token_leaks_into_pages_or_status(tmp_path):
    secret = "SECRET-TOKEN-do-not-leak"

    async def main():
        runner, task, uport, out = await upstream(tmp_path, token=secret)
        gw, port = await gateway(f"ws://u:{secret}@127.0.0.1:{uport}/?token={secret}", wp.Policy(token=secret),
                                 observer=True, debug_status=True)
        try:
            # the userinfo/query url above is what a careless operator might pass; the gateway never echoes it
            st = await until(lambda: gw.status({}).get("upstream", {}).get("url"), 2)
            assert st == f"ws://127.0.0.1:{uport}/"
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=1, token="client-guess"))
            await c.recv()
            for path in ("/", "/api/status", "/healthz"):
                s, h, body = await http(port, path)
                assert secret.encode() not in body and secret not in json.dumps(h), path
            c.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


# ---------------------------------------------------------------------- 7. invite
def test_the_invite_flow(tmp_path):
    async def main():
        runner, task, uport, out = await upstream(tmp_path)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(invite="sesame-1"))
        try:
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=1))
            err, cl = await refused_with(c)
            assert err["reason"] == "invite_required" and cl == ("close", 4000, "invite_required")
            s, _, body = await http(port, "/api/status")
            assert s == 200 and json.loads(body) == {"gateway": {"invite": True, "invite_ok": False}}
            s, h, body = await http(port, "/")
            assert s == 200 and b"invite" in body and "nonce-" in h["content-security-policy"]
            s, _, body = await http(port, "/?invite=wrong")
            assert s == 403 and b"not valid" in body
            s, h, _ = await http(port, "/?invite=sesame-1")
            assert s == 303 and h["location"] == "/"
            ck = h["set-cookie"]
            assert ck.startswith("aw_invite=") and "HttpOnly" in ck and "SameSite=Lax" in ck and "Secure" not in ck
            assert "sesame-1" not in ck
            cookie = ck.split(";")[0]
            s, h, _ = await http(port, "/?invite=sesame-1", headers={"X-Forwarded-Proto": "https"})
            assert "; Secure" in h["set-cookie"]
            s, _, body = await http(port, "/api/status", headers={"Cookie": f"other=1; {cookie}"})
            st = json.loads(body)
            assert set(st) >= {"gateway", "upstream", "world", "occupancy", "sessions"}
            assert st["gateway"]["invite"] is True and st["gateway"]["invite_ok"] is True
            c = await Client.open(port, headers={"Cookie": cookie})
            c.send(hello(scope="inhabitant", agent=1))
            assert (await c.recv())["type"] == "welcome"
            c.close()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


# ---------------------------------------------------------------------- 8. origin
def test_the_origin_check(tmp_path):
    async def main():
        runner, task, uport, out = await upstream(tmp_path)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", public_urls=["https://play.example.org/"])
        try:
            with pytest.raises(wp.WSHandshakeError, match="403"):
                await Client.open(port, headers={"Origin": "http://evil.example"})
            with pytest.raises(wp.WSHandshakeError, match="403"):
                await Client.open(port, headers={"Origin": "http://127.0.0.1:1"})
            for origin in ("https://play.example.org", f"http://127.0.0.1:{port}", None):
                c = await Client.open(port, headers={"Origin": origin} if origin else None)
                c.send(hello(scope="inhabitant", agent=1))
                assert (await c.recv())["type"] == "welcome", origin
                c.close()
                assert await until(lambda: not gw.active, 5)
            s, _, _ = await http(port, "/ws")  # no upgrade
            assert s == 400
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


# ---------------------------------------------------------------------- 9. a fake upstream
class FakeUpstream:
    """A WebSocket server that plays `script(reader, writer, hello)` for each client."""

    def __init__(self, script):
        self.script = script
        self.hellos = []
        self.ended = asyncio.Event()

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def _handle(self, r, w):
        head = await r.readuntil(b"\r\n\r\n")
        key = next(l.split(":", 1)[1].strip() for l in head.decode().split("\r\n")
                   if l.lower().startswith("sec-websocket-key:"))
        w.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                 f"Sec-WebSocket-Accept: {wp.accept_key(key)}\r\n\r\n").encode())
        try:
            op, p = await wp.read_message(r, masked=True, max_size=1 << 20)
            self.hellos.append(json.loads(p))
            await self.script(r, w)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.ended.set()
            w.close()

    def stop(self):
        self.server.close()


def send_text(w, data: bytes):
    w.write(wp.encode_frame(1, data, mask=False))


async def with_fake(script, test, **gwkw):
    fake = FakeUpstream(script)
    uport = await fake.start()
    gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(token="T"), **gwkw)
    try:
        await test(gw, port, fake)
    finally:
        await gw.stop()
        fake.stop()


def test_a_5mb_message_comes_through_intact():
    big = json.dumps({"type": "events", "events": ["x" * 1000] * 5000}).encode()
    assert len(big) > 5_000_000

    async def script(r, w):
        send_text(w, big)
        await w.drain()
        await wp.read_message(r, masked=True, max_size=1 << 20)

    async def test(gw, port, fake):
        c = await Client.open(port)
        c.send(hello(scope="inhabitant", agent=1, token="x"))
        assert await c.recv_raw() == (1, big)
        assert fake.hellos[0]["token"] == "T"
        c.close()
    asyncio.run(with_fake(script, test))


def test_an_upstream_ping_is_answered_with_a_masked_pong():
    async def main():
        got = asyncio.get_running_loop().create_future()

        async def script(r, w):
            w.write(wp.encode_frame(9, b"are-you-there", mask=False))
            await wp.read_message(r, masked=True, max_size=1 << 20,
                                  on_pong=lambda d: got.done() or got.set_result(d))

        async def test(gw, port, fake):
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=1))
            assert await asyncio.wait_for(got, 5) == b"are-you-there"  # read_message(masked=True) checked the mask
            c.close()
        await with_fake(script, test)
    asyncio.run(main())


def test_an_upstream_close_reaches_the_browser_unchanged():
    async def script(r, w):
        send_text(w, json.dumps({"type": "error", "protocol": 3, "reason": "body_taken"}).encode())
        w.write(wp.encode_frame(8, wp.close_payload(4000, "body_taken"), mask=False))
        await w.drain()
        await wp.read_message(r, masked=True, max_size=1 << 20)  # the gateway's answer

    async def test(gw, port, fake):
        c = await Client.open(port)
        c.send(hello(scope="inhabitant", agent=1))
        assert (await c.recv())["reason"] == "body_taken"
        assert await c.recv() == ("close", 4000, "body_taken")
        c.close()
        assert await until(lambda: not gw.sessions, 5)
    asyncio.run(with_fake(script, test))


def test_an_upstream_that_drops_is_upstream_lost():
    async def script(r, w):
        send_text(w, b'{"type": "welcome"}')
        await w.drain()

    async def test(gw, port, fake):
        c = await Client.open(port)
        c.send(hello(scope="inhabitant", agent=1))
        assert (await c.recv())["type"] == "welcome"
        assert await c.recv() == ("close", 1011, "upstream_lost")
        c.close()
    asyncio.run(with_fake(script, test))


def test_a_browser_that_stops_answering_pings_is_dropped_and_its_upstream_closed():
    async def script(r, w):
        send_text(w, b'{"type": "welcome"}')
        while True:
            op, _ = await wp.read_message(r, masked=True, max_size=1 << 20)
            if op == 8:
                return

    async def test(gw, port, fake):
        c = await Client.open(port)
        c.send(hello(scope="inhabitant", agent=1))
        t0 = time.monotonic()
        seen = []
        while True:  # never answers a ping
            op, p = await c.recv_raw(5, on_ping=None)
            if op == 8:
                seen.append(wp.parse_close(p))
                break
        assert seen == [(1001, "ping_timeout")] and time.monotonic() - t0 < 3
        assert await until(lambda: fake.ended.is_set(), 5)  # the upstream heard it: the body is released
        c.close()
    asyncio.run(with_fake(script, test, ping_s=0.15, pong_timeout_s=0.4))


def test_a_browser_that_answers_pings_stays():
    async def script(r, w):
        send_text(w, b'{"type": "welcome"}')
        while True:
            op, _ = await wp.read_message(r, masked=True, max_size=1 << 20)
            if op == 8:
                return

    async def test(gw, port, fake):
        c = await Client.open(port)
        c.send(hello(scope="inhabitant", agent=1))
        assert (await c.recv())["type"] == "welcome"
        with pytest.raises(asyncio.TimeoutError):
            await c.recv_raw(1.2)  # pongs go out from inside read_message; nothing else arrives
        assert gw.active
        c.close()
    asyncio.run(with_fake(script, test, ping_s=0.15, pong_timeout_s=0.4))


def test_an_unreachable_upstream_is_upstream_down():
    async def main():
        dead = wp.free_port()
        gw, port = await gateway(f"ws://127.0.0.1:{dead}/")
        try:
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=1))
            err, cl = await refused_with(c)
            assert err == {"type": "error", "protocol": 3, "reason": "upstream_down"}
            assert cl == ("close", 4000, "upstream_down")
            c.close()
        finally:
            await gw.stop()
    asyncio.run(main())


def test_a_bad_hello_is_refused():
    async def main():
        gw, port = await gateway("ws://127.0.0.1:9/")
        try:
            for bad in (b"not json", b"[1]", b'{"type": "intent"}'):
                c = await Client.open(port)
                c.w.write(wp.encode_frame(1, bad, mask=True))
                err, cl = await refused_with(c)
                assert err["reason"] == "bad_hello" and cl == ("close", 4000, "bad_hello")
                c.close()
        finally:
            await gw.stop()
    asyncio.run(main())


# ---------------------------------------------------------------------- 11. observer
def test_the_observer_follows_who_is_playing(tmp_path):
    async def main():
        runner, task, uport, out = await upstream(tmp_path, token="tok", paused=False, tps=20)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(token="tok"), observer=True,
                                 debug_status=True)

        async def status():
            return json.loads((await http(port, "/api/status"))[2])
        try:
            st = await until(lambda: gw.observer.up, 5)
            assert st
            st = await status()
            assert st["upstream"]["up"] is True and st["world"]["ticks_per_day"] == 144
            assert len(st["world"]["villagers"]) == 8 and set(st["world"]["villagers"][0]) == {"id", "name", "role"}
            assert st["occupancy"] == {"playing": False, "agent": None, "name": None, "via": None, "since": None}
            t0 = st["world"]["view_tick"]
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=5))
            assert (await c.recv())["type"] == "welcome"
            c.send({"type": "intent", "id": "w1", "verb": "act", "args": {"action": "wait"}, "seen_tick": 0})

            async def playing():
                s = await status()
                return s if s["occupancy"]["playing"] else None
            st = await until(playing, 10)
            assert st["occupancy"]["agent"] == 5 and st["occupancy"]["via"] == "web"
            assert st["occupancy"]["name"] == st["world"]["villagers"][5]["name"]
            assert st["world"]["view_tick"] > t0
            assert st["sessions"]["open"] == 1
            d = st["detail"][0]
            assert d["scope"] == "inhabitant" and d["up"]["welcome"] == 1 and d["up"].get("tick", 0) >= 1
            assert d["down"] == {"intent": {"wait": 1}}
            c.close()

            async def free():
                s = await status()
                return s if not s["occupancy"]["playing"] else None
            st = await until(free, 10)
            assert st["occupancy"]["agent"] is None and st["sessions"]["open"] == 0
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


# ---------------------------------------------------------------------- 12. --launch
def test_launch_comes_ready_and_stops_cleanly(tmp_path):
    ready = tmp_path / "ready.json"
    out = tmp_path / "world"
    p = subprocess.Popen([sys.executable, SCRIPT, "--launch", "--out", str(out), "--agents", "8", "--paused",
                          "--port", "0", "--ready-file", str(ready), "--build", str(tmp_path / "nobuild")],
                         cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 90
        while not ready.exists() and p.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        assert ready.exists(), p.communicate(timeout=5)
        assert oct(os.stat(ready).st_mode & 0o777) == "0o600"
        info = json.loads(ready.read_text())
        assert set(info) == {"port", "url", "upstream", "live_pid"}
        cmd = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(info["live_pid"])], capture_output=True,
                             text=True).stdout
        assert "--token" not in cmd and "asiimov.live" in cmd
        HEX = re.compile(r"\b[0-9a-f]{48}\b")
        assert not HEX.search(cmd) and not HEX.search(ready.read_text())

        async def check():
            port = info["port"]
            assert (await http(port, "/healthz"))[2] == b"ok"

            async def up():
                st = json.loads((await http(port, "/api/status"))[2])
                return st if st["upstream"]["up"] else None
            st = await until(up, 20, 0.1)
            assert st and len(st["world"]["villagers"]) == 8 and st["world"]["paused"] is True
            for path in ("/", "/api/status"):
                assert not HEX.search((await http(port, path))[2].decode("utf-8", "replace"))
            r, w = await wp.ws_connect(info["upstream"], 5)  # asiimov.live itself: no token, no entry
            w.write(wp.encode_frame(1, json.dumps(hello(scope="god", since=0)).encode(), mask=True))
            op, pl = await asyncio.wait_for(wp.read_message(r, masked=False, max_size=1 << 30), 10)
            m = json.loads(pl)
            assert op == 1 and (m["type"], m["reason"]) == ("error", "bad_token")
            op, pl = await asyncio.wait_for(wp.read_message(r, masked=False, max_size=1 << 30), 10)
            assert op == 8 and wp.parse_close(pl)[1] == "bad_token"
            w.close()
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=2))
            assert (await c.recv())["type"] == "welcome"  # the gateway holds the token asiimov.live checks
            c.close()
        asyncio.run(check())
        p.send_signal(signal.SIGINT)
        assert p.wait(timeout=60) == 0
        assert (out / "events.jsonl").exists()
        assert any(r.get("kind") == "refused" and r.get("reason") == "bad_token" for r in side(out))
        assert subprocess.run(["ps", "-p", str(info["live_pid"])], capture_output=True).returncode != 0
    finally:
        if p.poll() is None:
            p.send_signal(signal.SIGINT)
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()


def test_launch_argument_checks():
    for argv in (["--launch"], ["--launch", "--out", "x", "--upstream-token", "t"],
                 ["--launch", "--out", "x", "--", "--port", "1"], ["--launch", "--upstream", "ws://x/"],
                 ["--launch", "--out", "x", "--", "--hos", "0.0.0.0"],
                 ["--launch", "--out", "x", "--", "--tok=abc"],
                 ["--upstream", "ws://x/", "--", "--sandbox"], [],
                 ["--launch", "--out", "x", "--", "--token-file", "f"],
                 ["--launch", "--out", "x", "--", "--start-tick", "5"],
                 ["--launch", "--out", "x", "--", "--start=5"],
                 ["--launch", "--out", "x", "--", "--token-f=x"],
                 ["--upstream", "ws://x/", "--digest"],
                 ["--launch", "--out", "x", "--digest", "x/d.md"]):
        with pytest.raises(SystemExit) as e:
            wp.parse_args(argv)
        assert e.value.code == 2, argv
    a = wp.parse_args(["--launch", "--out", "x", "--", "--mind", "noisy"])
    assert a.extra == ["--mind", "noisy"]


def test_launch_refuses_missing_ready_dir_without_orphaning_child(tmp_path):
    out = tmp_path / "world"
    bad_ready = tmp_path / "no-such-dir" / "ready.json"
    r = subprocess.run([sys.executable, SCRIPT, "--launch", "--out", str(out), "--agents", "8", "--paused",
                        "--port", "0", "--ready-file", str(bad_ready), "--build", str(tmp_path / "nobuild")],
                       cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert r.returncode == 2
    assert not out.exists()


def test_dns_rebinding_rejected_and_ipv6_origin_normalized(tmp_path):
    gw = wp.Gateway("ws://127.0.0.1:8765/", wp.Policy(), str(tmp_path), public_urls=["https://play.example.org"])
    gw.listen_host, gw.listen_port = "127.0.0.1", 8080
    # DNS rebinding: attacker's Origin matches their spoofed Host header, still refused on loopback
    assert not gw._origin_ok({"origin": "http://evil.com:8080", "host": "evil.com:8080"})
    assert gw._origin_ok({"origin": "http://127.0.0.1:8080", "host": "127.0.0.1:8080"})
    assert gw._origin_ok({"origin": "http://localhost:8080", "host": "localhost:8080"})
    assert gw._origin_ok({"origin": "https://play.example.org", "host": "127.0.0.1:8080"})
    # IPv6 loopback normalization matches both origin_key and host_key
    gw.listen_host, gw.listen_port = "::1", 8080
    assert gw._origin_ok({"origin": "http://[::1]:8080", "host": "[::1]:8080"})
    assert wp.origin_key("http", "::1", 8080) == "[::1]:8080"


def test_request_target_rejects_control_characters():
    with pytest.raises(ValueError):
        wp.parse_request(b"GET /play?a\nSet-Cookie:x=1 HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
    with pytest.raises(ValueError):
        wp.parse_request(b"GET /play?a\x00b HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")


def test_invite_cookie_secure_flag_is_per_request(tmp_path):
    async def main():
        runner, task, uport, _ = await upstream(tmp_path)
        gw, port = await gateway(f"ws://127.0.0.1:{uport}/", wp.Policy(invite="letmein"),
                                 public_urls=["https://play.example.org"])
        try:
            # Plain local HTTP omits Secure so local testers aren't locked in a redirect loop
            s, h, _ = await http(port, "/?invite=letmein")
            assert s == 303 and "secure" not in h["set-cookie"].lower()
            # Proxied HTTPS sets Secure
            s, h, _ = await http(port, "/?invite=letmein", headers={"X-Forwarded-Proto": "https"})
            assert s == 303 and "secure" in h["set-cookie"].lower()
            # Matching HTTPS public-url Host sets Secure
            s, h, _ = await http(port, "/?invite=letmein", headers={"Host": "play.example.org"})
            assert s == 303 and "secure" in h["set-cookie"].lower()
        finally:
            await gw.stop()
            await down(runner, task)
    asyncio.run(main())


def test_launch_stops_child_if_run_fails_after_start(tmp_path, monkeypatch):
    out = tmp_path / "world"
    ready = tmp_path / "ready.json"
    seen_pid = {}
    orig_write = wp.write_ready

    def boom(path, data):
        seen_pid["pid"] = data["live_pid"]
        raise RuntimeError("boom after launch")

    monkeypatch.setattr(wp, "write_ready", boom)
    args = wp.parse_args(["--launch", "--out", str(out), "--agents", "8", "--paused", "--port", "0",
                          "--ready-file", str(ready), "--build", str(tmp_path / "nobuild")])
    with pytest.raises(RuntimeError, match="boom after launch"):
        asyncio.run(wp._run(args, None, None))
    assert seen_pid.get("pid") is not None
    assert subprocess.run(["ps", "-p", str(seen_pid["pid"])], capture_output=True).returncode != 0
    assert orig_write is not None


def test_launch_sigterm_during_wait_ready_stops_child(tmp_path):
    out = tmp_path / "world"
    # Run a real web_play.py subprocess and send SIGTERM the moment the child pid is printed (during wait_ready).
    p = subprocess.Popen([sys.executable, SCRIPT, "--launch", "--out", str(out), "--agents", "8", "--paused",
                          "--port", "0", "--build", str(tmp_path / "nobuild")],
                         cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    child_pid = None
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            line = p.stderr.readline()
            if not line:
                break
            m = re.search(r"\(pid (\d+),", line)
            if m:
                child_pid = int(m.group(1))
                p.send_signal(signal.SIGTERM)
                break
        assert child_pid is not None, "never saw child pid line"
        rc = p.wait(timeout=30)
        assert rc == 0
        assert subprocess.run(["ps", "-p", str(child_pid)], capture_output=True).returncode != 0
    finally:
        if p.poll() is None:
            p.kill()
        if child_pid is not None:
            try:
                os.kill(child_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_bump_caps_distinct_keys():
    d = {}
    for i in range(60):
        wp._bump(d, f"k{i}")
    assert len(d) == 33 and d["_other"] == 28


# ---------------------------------------------------------------------- 13. morning warm-start and the stakes
def _m(**kw):
    return json.dumps(kw).encode()


def _welcome(view_tick=48):
    fams = [{"id": 0, "surname": "Reed", "home": "home_0", "members": [0, 1]},
            {"id": 1, "surname": "Moss", "home": "home_1", "members": [2, 3]}]
    agents = [{"id": i, "name": n, "role": "farmer", "family": i // 2, "traits": {"openness": 900},
               "soul": "secret soul"} for i, n in enumerate(("Ann", "Bo", "Cy", "Di"))]
    return _m(type="welcome", view_tick=view_tick, paused=True, tps=1.0, engine=82,
              world={"ticks_per_day": 144, "population": {"families": fams, "agents": agents}})


def _view(tick, places):
    return {"tick": tick, "agents": [{"id": i, "place": p, "asleep": z, "activity": "idle", "pos": [0, 0],
                                      "route": None if p is not None else {"from": "plaza", "to": "market"}}
                                     for i, (p, z) in enumerate(places)]}


def test_observer_follows_promises_places_and_fires():
    ob = wp.Observer("ws://x/", None)
    ob.feed(_welcome())
    assert ob.villagers[0] == {"id": 0, "name": "Ann", "role": "farmer"} and not ob.view_known
    assert ob.suggested(48, None, None) == []
    ev = [
        {"id": 10, "tick": 40, "kind": "contract", "origin": "rule", "actor": 0,
         "data": {"parties": [0, 2], "clauses": [
             {"by": 0, "to": 2, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"},
             {"by": 2, "to": 0, "kind": "hand", "what": {"food": 2}, "due": 144 + 72, "state": "open"}]}},
        {"id": 11, "tick": 41, "kind": "contract", "origin": "rule", "actor": 1,
         "data": {"parties": [1, 3], "clauses": [
             {"by": 1, "to": 3, "kind": "come", "what": {}, "due": 3 * 144 + 140, "state": "open"}]}},
        {"id": 12, "tick": 42, "kind": "breach", "origin": "rule", "actor": 3,
         "data": {"contract": 99, "clause": 0, "to": 1, "why": "nature", "paid": 1, "cost": 9}},
        {"id": 13, "tick": 43, "kind": "fire", "origin": "player", "actor": None, "data": {"family": 1}},
        {"id": 14, "tick": 44, "kind": "deal", "origin": "rule", "actor": 0,
         "data": {"move": "offer", "from": 0, "to": 1, "ok": True}},
        {"id": 15, "tick": 45, "kind": "said", "origin": "rule", "actor": 2, "data": {"with": 3, "says": "hi"}},
        {"id": 16, "tick": 45, "kind": "said", "origin": "mind", "actor": 0, "data": {"with": 1}},
    ]
    ob.feed(_m(type="events", events=ev))
    assert 12 not in ob.breaches  # its contract was never seen: nothing to mark
    ob.feed(_m(type="events", events=[{"id": 17, "tick": 46, "kind": "contract", "origin": "rule", "actor": 3,
                                       "data": {"parties": [3, 1], "clauses": [
                                           {"by": 3, "to": 1, "kind": "hand", "what": {"food": 1, "coin": 2},
                                            "due": 72, "state": "open"}]}},
                                      {"id": 18, "tick": 46, "kind": "breach", "origin": "rule", "actor": 3,
                                       "data": {"contract": 17, "clause": 0, "to": 1, "why": "nature"}}]))
    assert 17 not in ob.contracts and ob.breaches[18] == {"by": 3, "to": 1, "mended": False}
    assert 0 not in ob.last_talk  # a mind event is never read
    ob.feed(_m(type="tick", tick=47, events=[],
               view=_view(48, [("plaza", False), ("plaza", False), ("home_0", False), (None, False)])))
    assert ob.view_known and ob.view_tick == 48
    ann = ob.situation(0, 48)
    assert ann["where"] == "Awake at the plaza" and ann["company"] == 1 and ann["near"] == ["Bo"]
    assert ann["facts"] == ["owes Cy 5 coin by dusk today", "Cy owes them 2 food by noon tomorrow",
                            "made a deal with Bo today", "1 person nearby"]
    assert ann["line"] == "Awake at the plaza · owes Cy 5 coin by dusk today · Cy owes them 2 food by noon tomorrow" \
                          " · made a deal with Bo today"
    # the same record, said to whoever would step in (the start page's cards and its line)
    assert ann["you"] == "You're at the plaza with Bo. You owe Cy 5 coin by dusk today. Cy owes you 2 food by noon tomorrow."
    assert ann["hook"] == "You owe Cy 5 coin by dusk today."
    cy = ob.situation(2, 48)
    assert cy["where"] == "Awake at the Reed home" and cy["company"] == 0
    assert cy["you"].startswith("You're alone at the Reed home. You owe Ann 2 food by noon tomorrow.")
    assert cy["facts"] == ["owes Ann 2 food by noon tomorrow", "Ann owes them 5 coin by dusk today",
                           "a fire burned their family's food today", "spoke with Di just now"]  # four at most:
    # Di has walked off from the Reed home since they spoke, so it is not "talking with" (Observer._you says the same)
    assert cy["you"] == ("You're alone at the Reed home. You owe Ann 2 food by noon tomorrow."
                         " Ann owes you 5 coin by dusk today.") and "talking" not in cy["tags"] and "spoke" in cy["tags"]
    assert ob.situation(3, 48)["company"] == 0  # walking: nobody shares no place
    di = ob.situation(3, 48)
    assert di["where"] == "Walking to the market" and di["you"].startswith("You're walking to the market.")
    assert "You broke a promise to Bo." in di["you"] or di["hook"] == "Bo promised to visit you by bedtime on Day 4."
    assert "Bo promised to visit them by bedtime on Day 4" in di["facts"] and "broke a promise to Bo" in di["facts"]
    bo = ob.situation(1, 48)
    assert bo["facts"][:3] == ["promised to visit Di by bedtime on Day 4", "Di broke a promise to them",
                               "made a deal with Ann today"]
    # owes+owed 8, deal 2, company 1 -> 11; Bo owes 4 + wronged 3 + deal 2 + company 1 -> 10;
    # Cy owed+owes 8 + fire 3 + spoke 1 -> 12; Di owed 4 + broke 3 + fire 3 + spoke 1 -> 11
    assert [s["id"] for s in ob.suggested(48, None, None)] == [2, 0, 3, 1]
    assert [s["id"] for s in ob.suggested(48, 2, None)] == [0, 3, 1]
    assert ob.suggested(48, None, 0) == []
    # a missed hand-over falls to when they next meet; kept closes it; mended clears the breach
    ob.feed(_m(type="tick", tick=48, view=_view(49, [("home_0", True), ("plaza", False), ("home_0", False),
                                                     ("plaza", False)]),
               events=[{"id": 20, "tick": 48, "kind": "missed", "origin": "rule", "actor": 0,
                        "data": {"contract": 10, "clause": 0, "to": 2, "due": None}},
                       {"id": 21, "tick": 48, "kind": "mended", "origin": "rule", "actor": 3,
                        "data": {"breach": 18, "to": 1}}]))
    ann = ob.situation(0, 49)
    assert ann["where"] == "Asleep at home" and not ann["awake"]
    assert ann["facts"][0] == "owes Cy 5 coin when they next meet"
    assert not any("broke" in f for f in ob.situation(3, 49)["facts"])
    assert 0 not in [s["id"] for s in ob.suggested(49, None, None)]
    ob.feed(_m(type="events", events=[{"id": 22, "tick": 49, "kind": "kept", "origin": "rule", "actor": 0,
                                       "data": {"contract": 10, "clause": 0, "to": 2}}]))
    assert ob.contracts[10]["clauses"][0]["state"] == "done"
    ob.feed(_m(type="events", events=[{"id": 23, "tick": 49, "kind": "kept", "origin": "rule", "actor": 2,
                                       "data": {"contract": 10, "clause": 1, "to": 0}}]))
    assert 10 not in ob.contracts
    # the fire reads as yesterday a day on, and is gone the day after
    assert "a fire burned their family's food yesterday" in ob.situation(2, 144 + 50)["facts"]
    assert not any("fire" in f for f in ob.situation(2, 288 + 50)["facts"])
    # a new welcome forgets the old record; a seed at its tick says where everyone is
    ob.seed(_view(48, [("field", False)] * 4))
    ob.feed(_welcome(48))
    assert ob.view_known and ob.contracts == {} and ob.breaches == {} and ob.fires == []
    assert ob.situation(0, 48)["line"] == "Awake at the field · 3 people nearby"
    assert ob.situation(0, 48)["you"] == ob.situation(0, 48)["hook"] == "You're at the field with Bo, Cy and Di."
    assert ob.situation(0, 48)["tags"] == ["company"] and ob.situation(0, 48)["near"] == ["Bo", "Cy", "Di"]
    ob.seed(_view(48, [("woods", False), ("home_1", False), ("home_1", True), ("market", True)]))
    ob.feed(_welcome(48))
    assert ob.situation(0, 48)["line"] == "Awake at the woods · Nobody else here"
    assert ob.situation(1, 48)["where"] == "Awake at the Moss home" and ob.situation(1, 48)["company"] == 0
    assert ob.situation(2, 48)["line"] == "Asleep at home · 1 person nearby"  # Bo is awake in the Moss home
    assert [s["id"] for s in ob.suggested(48, None, None)] == [0, 1]
    ob.feed(_welcome(50))
    assert not ob.view_known


def test_status_never_carries_private_fields():
    gw = wp.Gateway("ws://127.0.0.1:1/", wp.Policy(), None)
    ob = gw.observer
    ob.feed(_welcome())
    ob.feed(_m(type="events", events=[
        {"id": 1, "tick": 40, "kind": "contract", "origin": "rule", "actor": 0, "data": {"parties": [0, 1], "clauses": [
            {"by": 0, "to": 1, "kind": "hand", "what": {"food": 1}, "due": 72, "state": "open"}]}},
        {"id": 2, "tick": 41, "kind": "breach", "origin": "rule", "actor": 0,
         "data": {"contract": 1, "clause": 0, "to": 1, "why": "nature", "paid": 7, "cost": 33, "mend": "secretmend"}},
        {"id": 3, "tick": 42, "kind": "said", "origin": "mind", "actor": 2,
         "data": {"with": 3, "raw_output": "RAWMINDOUT", "says": "privatewords"}},
        {"id": 4, "tick": 42, "kind": "said", "origin": "rule", "actor": 2, "data": {"with": 3, "says": "saidwords"}}]))
    ob.feed(_m(type="tick", tick=47, events=[], view=_view(48, [("plaza", False)] * 4)))
    st = gw.status({})
    text = json.dumps(st)
    assert st["stakes"]["known"] is True and st["stakes"]["as_of"] == 48 and len(st["stakes"]["who"]) == 4
    for bad in ("nature", "RAWMINDOUT", "privatewords", "saidwords", "secretmend", "openness", "traits",
                "secret soul", "raw_output"):
        assert bad not in text, bad


def test_status_keeps_its_old_shape_and_invite_gate():
    gw = wp.Gateway("ws://127.0.0.1:1/", wp.Policy(invite="code"), None)
    gw.observer.feed(_welcome())
    st = gw.status({})
    assert st == {"gateway": {"invite": True, "invite_ok": False}}
    st = gw.status({"cookie": f"{wp.COOKIE}={gw.policy.invite_cookie_value()}"})
    assert set(st) == {"gateway", "upstream", "world", "occupancy", "sessions", "stakes"}
    assert set(st["world"]["villagers"][0]) == {"id", "name", "role"}
    assert set(st["world"]) == {"view_tick", "ticks_per_day", "paused", "tps", "villagers"}
    assert st["stakes"] == {"known": False, "as_of": 48, "suggested": [], "who": {}}
    assert "stakes" not in wp.Gateway("ws://127.0.0.1:1/", wp.Policy(invite="code"), None).status({})


def test_slots_mirror_the_engine():
    from asiimov import contracts, sim_base
    assert wp.SLOTS == contracts.SLOTS
    assert wp.TICKS_PER_DAY == sim_base.TICKS_PER_DAY
    assert wp._when(108, 48) == "by dusk today" and wp._when(144 + 72, 48) == "by noon tomorrow"
    assert wp._when(3 * 144 + 140, 48) == "by bedtime on Day 4" and wp._when(None, 48) == "when they next meet"


class _Launched:
    """A web_play.py --launch subprocess, up to its ready file."""

    def __init__(self, tmp_path, out, *extra, name="ready.json"):
        self.ready = tmp_path / name
        self.p = subprocess.Popen([sys.executable, SCRIPT, "--launch", "--out", str(out), "--agents", "8",
                                   "--port", "0", "--ready-file", str(self.ready),
                                   "--build", str(tmp_path / "nobuild"), *extra],
                                  cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 120
        while not self.ready.exists() and self.p.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        if not self.ready.exists():
            self.stop()
            raise AssertionError(self.p.communicate(timeout=5))
        self.info = json.loads(self.ready.read_text())

    def status(self, pred, timeout=20):
        async def go():
            async def get():
                st = json.loads((await http(self.info["port"], "/api/status"))[2])
                return st if pred(st) else None
            return await until(get, timeout, 0.1)
        return asyncio.run(go())

    def stop(self):
        if self.p.poll() is None:
            self.p.send_signal(signal.SIGINT)
            try:
                return self.p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.p.kill()
        return self.p.returncode


def _steps(out):
    return [r for r in side(out) if r.get("kind") == "step"]


def test_launch_warm_starts_to_morning(tmp_path):
    out = tmp_path / "world"
    lw = _Launched(tmp_path, out, "--paused")
    try:
        st = lw.status(lambda s: s["upstream"]["up"] and s["stakes"]["known"])
        assert st, "the observer never knew where people are"
        assert st["world"]["view_tick"] == 48 and st["world"]["paused"] is True
        sug = st["stakes"]["suggested"]
        assert sug and len(sug) <= 4 and all(s["awake"] for s in sug)
        assert set(st["world"]["villagers"][0]) == {"id", "name", "role"}
        assert len(st["stakes"]["who"]) == 8
    finally:
        assert lw.stop() == 0
    assert len(_steps(out)) == 48


def test_launch_start_tick_0_and_reopen_are_not_stepped(tmp_path):
    out = tmp_path / "world"
    lw = _Launched(tmp_path, out, "--paused", "--start-tick", "6")
    try:
        assert lw.status(lambda s: s["upstream"]["up"])["world"]["view_tick"] == 6
    finally:
        assert lw.stop() == 0
    n = len(_steps(out))
    assert n == 6
    lw = _Launched(tmp_path, out, "--paused", "--start-tick", "3", name="ready2.json")
    try:
        st = lw.status(lambda s: s["upstream"]["up"])
        assert st["world"]["view_tick"] == 6 and st["world"]["paused"] is True
    finally:
        assert lw.stop() == 0
    assert len(_steps(out)) == n
    out0 = tmp_path / "world0"
    lw = _Launched(tmp_path, out0, "--paused", "--start-tick", "0", name="ready3.json")
    try:
        st = lw.status(lambda s: s["upstream"]["up"])
        assert st["world"]["view_tick"] == 0 and st["stakes"]["known"] is False and st["stakes"]["suggested"] == []
    finally:
        assert lw.stop() == 0
    assert _steps(out0) == []


def test_launch_warm_then_runs_when_not_paused(tmp_path):
    out = tmp_path / "world"
    lw = _Launched(tmp_path, out, "--start-tick", "12", "--tps", "5")
    try:
        st = lw.status(lambda s: s["upstream"]["up"] and s["world"]["view_tick"] is not None)
        assert st["world"]["paused"] is False and st["world"]["view_tick"] >= 12
    finally:
        assert lw.stop() == 0


def test_start_tick_argument_checks():
    for argv in (["--upstream", "ws://x/", "--start-tick", "5"], ["--launch", "--out", "x", "--start-tick", "-1"]):
        with pytest.raises(SystemExit) as e:
            wp.parse_args(argv)
        assert e.value.code == 2, argv
    assert wp.parse_args(["--launch", "--out", "x"]).start_tick == 48
    assert wp.parse_args(["--launch", "--out", "x", "--start-tick", "0"]).start_tick == 0
    assert wp.parse_args(["--upstream", "ws://x/"]).start_tick is None


def test_start_page_spotlight_markup(tmp_path):
    async def main():
        gw, port = await gateway("ws://127.0.0.1:1/")
        try:
            return await http(port, "/")
        finally:
            await gw.stop()
    status, hdrs, body = asyncio.run(main())
    page = body.decode()
    assert status == 200
    assert 'id="spots"' in page and 'id="situation"' in page and 'id="spotbox"' in page
    assert "innerHTML" not in page and "onclick" not in page and " style=" not in page
    assert page.count("<select") == 1 and page.count("Enter Village") == 1
    assert "<kbd>H</kbd>" not in page and "arrival card" not in page  # the clean view has no arrival card (2026-12-19)
    assert "<strong>talk</strong> to whoever is nearest: type freely, <kbd>Enter</kbd> to send, <kbd>Esc</kbd> to close" in page
    for tag in re.findall(r"<(?:script|style)\b[^>]*>", page):
        assert re.search(r'nonce="[^"{]+"', tag), tag
    js = re.search(r"<script[^>]*>(.*?)</script>", page, re.S).group(1)
    f = tmp_path / "page.js"
    f.write_text(js)
    node = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert node.returncode == 0, node.stderr


def test_launcher_command_keeps_the_token_out_of_argv_and_steps_natively_only_when_new(tmp_path):
    out = tmp_path / "world"
    L = wp.Launcher(str(out), agents=8, start_tick=48)
    cmd = L.command()
    assert L.token not in " ".join(cmd) and "--token" not in cmd
    assert L.env()["ASIIMOV_LIVE_TOKEN"] == L.token
    assert cmd[cmd.index("--start-tick") + 1] == "47" and L.native_to == 47
    out.mkdir()
    (out / "events.jsonl").write_text("")
    assert "--start-tick" not in L.command() and L.native_to is None
    for L in (wp.Launcher(str(tmp_path / "w1"), start_tick=1), wp.Launcher(str(tmp_path / "w2"), start_tick=48,
                                                                          native=False)):
        assert "--start-tick" not in L.command() and L.native_to is None
    core_cmd = wp.Launcher(str(tmp_path / "w3"), agents=25, seed=17, start_tick=48, core_v2=True).command()
    assert "--core-v2" in core_cmd and "--sandbox" not in core_cmd


def test_launch_new_world_steps_natively_then_once_over_the_socket(tmp_path):
    out = tmp_path / "world"
    lw = _Launched(tmp_path, out, "--paused", "--start-tick", "12")
    try:
        st = lw.status(lambda s: s["upstream"]["up"] and s["stakes"]["known"])
        assert st, "the observer never knew where people are"
        assert st["world"]["view_tick"] == 12 and st["stakes"]["known"] is True
    finally:
        assert lw.stop() == 0
    assert len(_steps(out)) == 12
    assert len([r for r in side(out) if r.get("kind") == "control" and r.get("op") == "step"]) == 1
    assert "stepped to tick 11" in (out / "live.log").read_text()
    ref = str(tmp_path / "ref")
    runner = live.LiveRunner(ref, StubMind(), 1, 8, mind_kind="stub")
    for _ in range(12):
        runner.step()
    runner.close()
    with open(os.path.join(ref, "events.jsonl"), "rb") as f:
        assert (out / "events.jsonl").read_bytes() == f.read()
    lw = _Launched(tmp_path, out, "--paused", "--start-tick", "15", name="ready2.json")
    try:
        st = lw.status(lambda s: s["upstream"]["up"] and s["world"]["view_tick"] == 15)
        assert st and st["world"]["view_tick"] == 15
    finally:
        assert lw.stop() == 0
    assert len(_steps(out)) == 15


def test_launch_writes_the_digest_on_stop(tmp_path):
    out = tmp_path / "world"
    lw = _Launched(tmp_path, out, "--paused", "--start-tick", "6", "--digest")
    try:
        assert lw.status(lambda s: s["upstream"]["up"])

        async def play():
            c = await Client.open(lw.info["port"])
            c.send(hello(scope="inhabitant", agent=2))
            assert (await c.recv())["type"] == "welcome"
            c.close()
        asyncio.run(play())
    finally:
        assert lw.stop() == 0
    err = lw.p.stderr.read().decode()
    dg = tmp_path / "world.digest.md"
    assert dg.exists() and dg.read_text().startswith("# "), err
    assert re.search(r"digest: .*world\.digest\.md \(\d+ sessions, \d+ moments, \d+ could-nots\)", err), err
    assert not list(out.rglob("*.digest.md"))


def test_web_play_is_stdlib_only():
    tree = ast.parse(open(SCRIPT, encoding="utf-8").read())
    names = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            assert n.level == 0, "a relative import"
            names.append(n.module or "")
    assert names and not [x for x in names if x == "asiimov" or x.startswith("asiimov.")]


def test_launch_reopen_and_digest_work_from_another_cwd(tmp_path):
    """Relative --out and --digest resolve against the caller's cwd, even though asiimov.live runs in REPO_ROOT."""
    work = tmp_path / "elsewhere"
    work.mkdir()
    for step_to, ready_name in ((4, "r1.json"), (6, "r2.json")):
        ready = work / ready_name
        p = subprocess.Popen(
            [sys.executable, SCRIPT, "--launch", "--out", "relworld", "--agents", "8", "--paused",
             "--start-tick", str(step_to), "--port", "0", "--ready-file", str(ready),
             "--build", str(tmp_path / "nobuild"), "--digest"],
            cwd=str(work), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 90
            while not ready.exists() and p.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            assert ready.exists(), p.communicate(timeout=5)
            info = json.loads(ready.read_text())

            async def check():
                async def reached():
                    st = json.loads((await http(info["port"], "/api/status"))[2])
                    return st if st["upstream"]["up"] and st["world"]["view_tick"] == step_to else None
                return await until(reached, 20, 0.1)
            assert asyncio.run(check()) is not None
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
            assert p.wait(timeout=60) == 0
    assert (work / "relworld" / "events.jsonl").exists()
    assert (work / "relworld.digest.md").exists() and (work / "relworld.digest.md").read_text().startswith("# ")
    assert wp.parse_args(["--launch", "--out", "x", "--", "--mi", "llm"]).llm is True
    assert wp.parse_args(["--launch", "--out", "x", "--", "--min=llm"]).llm is True


# ---------------------------------------------------------------------- 14. --per-visitor: a world of one's own
INVITE = "letmein"


@pytest.fixture(scope="module")
def template_dir(tmp_path_factory):
    """One warm template for the in-process tests below (each reopens it, none re-warms it)."""
    return str(tmp_path_factory.mktemp("templates"))


def pv_args(tmp_path, template_dir, *flags, extra=()):
    b = tmp_path / "pvbuild"
    b.mkdir(exist_ok=True)
    (b / "index.html").write_text("<!doctype html><title>game</title>")
    return wp.parse_args(["--per-visitor", "--out", str(tmp_path / "pv"), "--template-dir", template_dir,
                          "--agents", "8", "--tps", "5", "--build", str(b), *flags, *(["--", *extra] if extra else [])])


async def pv_gateway(args, invite=INVITE, ping_s=wp.PING_S):
    gw, code = await wp.open_visitors(args, invite, asyncio.Event())
    assert gw is not None, code
    gw.ping_s = ping_s
    port = await gw.start("127.0.0.1", 0)
    return gw, port


def invited(sid=None, extra=None):
    """Cookie headers of an invited visitor (and their aw_sid)."""
    c = f"{wp.COOKIE}={wp.Policy(invite=INVITE).invite_cookie_value()}" + (f"; {wp.SID_COOKIE}={sid}" if sid else "")
    return {"Cookie": c, **(extra or {})}


async def enter(port, agent=2):
    """GET /play/?inhabit=N as an invited visitor: the aw_sid the gateway mints."""
    s, h, _ = await http(port, f"/play/?inhabit={agent}", headers=invited())
    assert s == 200, s
    m = re.match(r"aw_sid=([^;]+); HttpOnly; SameSite=Lax; Path=/; Max-Age=86400$", h["set-cookie"])
    assert m and wp.SID_RE.fullmatch(m.group(1)), h["set-cookie"]
    return m.group(1)


async def play(port, agent=2, sid=None, ticks=2):
    """An inhabitant welcomed into its own world, after one act and `ticks` steps of that world."""
    c = await Client.open(port, headers=invited(sid))
    c.send(hello(scope="inhabitant", agent=agent))
    w = await c.recv(60)
    assert isinstance(w, dict) and w["type"] == "welcome", w
    c.send({"type": "intent", "id": f"a{agent}", "verb": "act", "args": {"action": "wait"},
            "seen_tick": w["view_tick"]})
    t0 = w["view_tick"]
    while True:
        m = await c.recv(30)
        assert isinstance(m, dict), m
        if m.get("type") == "tick" and m["tick"] >= t0 + ticks:
            return c


async def vstatus(port, headers=None):
    return json.loads((await http(port, "/api/status", headers=headers or invited()))[2])


async def post(port, path, body: bytes, headers=None, origin=True):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    h = {"Content-Type": "application/json", "Content-Length": str(len(body)),
         **({"Origin": f"http://127.0.0.1:{port}"} if origin else {}), **(headers or {})}
    hs = "".join(f"{k}: {v}\r\n" for k, v in h.items() if v is not None)
    w.write(f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{hs}\r\n".encode("latin-1") + body)
    await w.drain()
    data = await asyncio.wait_for(r.read(), 10)
    w.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    hdrs = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}
    return int(lines[0].split(" ")[1]), hdrs, rest


def running(pid) -> bool:
    return subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0


def possessed(run_dir) -> set:
    with open(os.path.join(run_dir, "events.jsonl")) as f:
        evs = [json.loads(l) for l in f if l.strip()]
    return {e["data"].get("agent", e.get("actor")) for e in evs if e["kind"] == "possess"}


def test_per_visitor_argument_checks(tmp_path):
    for argv in (["--per-visitor"], ["--per-visitor", "--launch", "--out", "x"],
                 ["--per-visitor", "--upstream", "ws://x/", "--out", "x"],
                 ["--per-visitor", "--out", "x", "--max-worlds", "0"],
                 ["--per-visitor", "--out", "x", "--idle-timeout", "0"],
                 ["--per-visitor", "--out", "x", "--max-session-s", "-1"],
                 ["--per-visitor", "--out", "x", "--keep-sessions", "-1"],
                 ["--per-visitor", "--out", "x", "--warm-wait", "0"],
                 ["--launch", "--out", "x", "--warm-wait", "nan"],
                 ["--per-visitor", "--out", "x", "--allow-god"],
                 ["--per-visitor", "--out", "x", "--upstream-token", "t"],
                 ["--per-visitor", "--out", "x", "--digest"],
                 ["--per-visitor", "--out", "x", "--", "--port", "1"],
                 ["--per-visitor", "--out", "x", "--", "--start-tick", "5"],
                 ["--launch", "--out", "x", "--sessions-dir", "s"],
                 ["--per-visitor", "--sessions-dir", "s", "--digests-dir", "d"],
                 ["--per-visitor", "--out", "x", "--sandbox", "--core-v2"]):
        with pytest.raises(SystemExit) as e:
            wp.parse_args(argv)
        assert e.value.code == 2, argv
    a = wp.parse_args(["--per-visitor", "--out", str(tmp_path), "--core-v2", "--", "--mind", "llm", "--llm-body", "{}"])
    assert a.core_v2 is True and a.sandbox is False
    a = wp.parse_args(["--per-visitor", "--out", str(tmp_path), "--", "--mind", "llm", "--llm-body", "{}"])
    assert a.start_tick == 48 and a.llm is True and a.core_v2 is False and a.extra == ["--mind", "llm", "--llm-body", "{}"]
    assert (a.max_worlds, a.idle_timeout, a.max_session_s, a.keep_sessions) == (4, 600.0, 2700.0, 15)
    assert (a.sessions_dir, a.digests_dir, a.template_dir) == tuple(str(tmp_path / d) for d in
                                                                    ("sessions", "digests", "templates"))
    a = wp.parse_args(["--per-visitor", "--sessions-dir", "s", "--digests-dir", "d", "--template-dir", "t"])
    assert a.sessions_dir == os.path.abspath("s") and a.llm is False
    assert wp._extra_mind([]) == "stub" and wp._extra_mind(["--mind=noisy"]) == "noisy"
    assert wp._extra_mind(["--mi", "llm", "--mind", "stub"]) == "stub"
    assert wp.template_key(17, 25, 48, "llm", True) == "template-s17-a25-t48-llm-sandbox"
    assert wp.template_key(17, 25, 48, "llm", False, core_v2=True) == "template-s17-a25-t48-llm-core-v2"
    assert wp.template_key(1, 8, 6, "a/../b c", False) == "template-s1-a8-t6-a____b_c"


def test_per_visitor_template_warms_once_and_nothing_runs_at_idle(tmp_path):
    """Test 1: the template is warmed once and stopped: the start page has its villagers and stakes with no
    asiimov.live running; a restart reopens it and steps nothing. The hosted mind's flags are never logged."""
    out = tmp_path / "pv"
    secret = "sk-or-SECRET-never-logged-123"
    tdir = out / "templates" / "template-s1-a8-t48-stub"

    def launch(name):
        ready = tmp_path / name
        p = subprocess.Popen([sys.executable, SCRIPT, "--per-visitor", "--out", str(out), "--agents", "8",
                              "--port", "0", "--ready-file", str(ready), "--build", str(tmp_path / "nobuild"),
                              "--", "--mind", "stub", "--llm-key", secret],
                             cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 120
        while not ready.exists() and p.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        assert ready.exists(), p.communicate(timeout=5)
        return p, json.loads(ready.read_text())

    def stop(p):
        p.send_signal(signal.SIGINT)
        assert p.wait(timeout=60) == 0
        return p.stderr.read().decode()

    logs = []
    for name in ("r1.json", "r2.json"):
        p, info = launch(name)
        try:
            assert info["live_pid"] is None and info["upstream"] is None
            kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
            assert kids == [], kids  # no asiimov.live while nobody plays
            st = asyncio.run(vstatus(info["port"], headers={}))
            assert st["upstream"]["up"] is True and st["world"]["view_tick"] == 48
            assert len(st["world"]["villagers"]) == 8 and st["occupancy"]["playing"] is False
            assert st["stakes"]["known"] is True and 0 < len(st["stakes"]["suggested"]) <= 4
            assert st["worlds"] == {"active": 0, "max": 4, "full": False}
            assert "feedback_pending" not in st
        finally:
            logs.append(stop(p))
        if name == "r1.json":
            steps = len(_steps(tdir))
            assert steps == 48 and (out / "templates" / "template-s1-a8-t48-stub.baseline.json").exists()
    assert len(_steps(tdir)) == steps  # reopened, never re-warmed
    assert "reopening" in logs[1] and "warmed from" not in logs[1]
    assert all(secret not in l and "--llm-key" not in l for l in logs)


def test_per_visitor_worlds_are_concurrent_and_isolated(tmp_path, template_dir):
    """Test 2: two visitors at once get two worlds on two ports; one's acts never reach the other's log."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir))
        try:
            ca, cb = await asyncio.wait_for(asyncio.gather(play(port, 2), play(port, 3)), 90)
            worlds = list(gw.visitors.worlds.values())
            assert len(worlds) == 2 and len({w.launcher.port for w in worlds}) == 2
            assert len({w.launcher.token for w in worlds}) == 2
            st = await vstatus(port)
            assert st["worlds"] == {"active": 2, "max": 4, "full": False} and st["occupancy"]["playing"] is False
            by_agent = {w.agent: w.sid for w in worlds}
            ca.close()
            cb.close()
            assert await until(lambda: not gw.visitors.worlds, 30)
            return by_agent
        finally:
            await gw.stop()
    by_agent = asyncio.run(main())
    sess = tmp_path / "pv" / "sessions"
    assert possessed(sess / by_agent[2]) == {2} and possessed(sess / by_agent[3]) == {3}
    for sid in by_agent.values():  # the template's sidecar and log stay behind: each digest is its own session
        assert not any(r.get("kind") == "step" and r["tick"] < 48 for r in side(sess / sid))


def test_per_visitor_capacity_cap(tmp_path, template_dir):
    """Test 3: past --max-worlds a visitor is refused (worlds_full, 4000) before anything starts."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir, "--max-worlds", "2"))
        try:
            ca, cb = await asyncio.wait_for(asyncio.gather(play(port, 2, ticks=0), play(port, 2, ticks=0)), 90)
            assert (await vstatus(port))["worlds"] == {"active": 2, "max": 2, "full": True}
            c = await Client.open(port, headers=invited())
            c.send(hello(scope="inhabitant", agent=4))
            err, cl = await refused_with(c)
            assert err["reason"] == "worlds_full" and cl == ("close", 4000, "worlds_full")
            assert len(gw.visitors.worlds) == 2 and len(os.listdir(tmp_path / "pv" / "sessions")) == 2
            g = await Client.open(port, headers=invited())
            g.send(hello(scope="god", since=0))
            assert (await refused_with(g))[0]["reason"] == "god_refused"
            st = await vstatus(port)
            assert st["worlds"]["full"] is True and st["sessions"]["refused"]["worlds_full"] >= 1
            for c in (ca, cb):
                c.close()
            assert await until(lambda: not gw.visitors.worlds, 30)
            assert (await vstatus(port))["worlds"]["full"] is False
        finally:
            await gw.stop()
    asyncio.run(main())


def test_per_visitor_teardown_writes_digest_and_meta(tmp_path, template_dir):
    """Test 4: a visitor closing the tab stops their world (no process left) and leaves <sid>.md and
    <sid>.meta.json with the exit prompt pending."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir))
        try:
            sid = await enter(port, 2)
            c = await play(port, 2, sid)
            w = gw.visitors.worlds[sid]
            pid = w.launcher.proc.pid
            assert running(pid)
            c.close()
            assert await until(lambda: sid in gw.visitors.meta, 30)
            assert not running(pid) and not gw.visitors.worlds
            return sid, gw.observer.name(2)
        finally:
            await gw.stop()
    sid, name = asyncio.run(main())
    dg = tmp_path / "pv" / "digests"
    assert (dg / f"{sid}.md").read_text().startswith("# ")
    meta = json.loads((dg / f"{sid}.meta.json").read_text())
    assert meta["sid"] == sid and meta["agent"] == 2 and meta["agent_name"] == name
    assert meta["feedback_pending"] is True and meta["end_reason"] == "browser_closed"
    assert meta["started_at"] <= meta["ended_at"]
    assert possessed(tmp_path / "pv" / "sessions" / sid) == {2}


def test_per_visitor_exit_prompt_and_feedback(tmp_path, template_dir):
    """Test 5: only that visitor's cookie sees their pending exit prompt; one note goes to their digest and
    feedback file, once; every other kind of POST is refused; skip sends none."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir))
        try:
            sid = await enter(port, 2)
            (await play(port, 2, sid)).close()
            other = await enter(port, 3)
            (await play(port, 3, other)).close()
            assert await until(lambda: {sid, other} <= set(gw.visitors.meta), 30)
            st = await vstatus(port, invited(sid))
            assert st["feedback_pending"] == {"session": sid, "agent": 2, "agent_name": gw.observer.name(2)}
            assert (await vstatus(port, invited(other)))["feedback_pending"]["session"] == other
            stranger = await enter(port, 4)  # minted, never played
            for h in (invited(), invited(stranger), invited("../../" + sid), invited(sid + "x"),
                      {"Cookie": f"aw_sid={sid}"}):
                assert "feedback_pending" not in await vstatus(port, h), h
            again = wp.Visitors(gw.visitors.template, gw.visitors.sessions_dir, gw.visitors.digests_dir)
            again.load()  # a restarted gateway still asks
            assert again.pending({"cookie": invited(sid)["Cookie"]})["sid"] == sid

            note = json.dumps({"reason": "Too slow", "note": "it hung\n## Spoofed heading\r\nthen \x07 ok"}).encode()
            assert (await post(port, "/api/feedback", note, invited(sid), origin=False))[0] == 403
            assert (await post(port, "/api/feedback", note, invited(sid, {"Origin": "http://evil.example"}),
                               origin=False))[0] == 403
            assert (await post(port, "/api/feedback", note, {"Cookie": f"aw_sid={sid}"}))[0] == 403
            assert (await post(port, "/api/feedback", note, invited("../../etc/passwd")))[0] == 404
            assert (await post(port, "/api/feedback", note, invited(stranger)))[0] == 404
            assert (await post(port, "/api/feedback", b"x" * 5000, invited(sid)))[0] == 413
            assert (await post(port, "/api/feedback", note, invited(sid, {"Content-Type": "text/plain"})))[0] == 415
            assert (await post(port, "/api/feedback", b'{"note": 5}', invited(sid)))[0] == 400
            long_note = json.dumps({"note": "x" * 2001}).encode()
            assert (await post(port, "/api/feedback", long_note, invited(sid)))[0] == 400
            s, h, _ = await http(port, "/api/feedback", "PUT", invited(sid))
            assert s == 405 and h["allow"] == "GET, HEAD"
            assert gw.visitors.meta[sid]["feedback_pending"] is True  # nothing refused took the one note
            s, h, body = await post(port, "/api/feedback", note, invited(sid))
            assert s == 200 and json.loads(body) == {"ok": True}
            assert h["set-cookie"] == "aw_sid=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
            assert (await post(port, "/api/feedback", note, invited(sid)))[0] == 409
            assert "feedback_pending" not in await vstatus(port, invited(sid))
            s, h, _ = await post(port, "/api/feedback", b'{"skip": true}',
                                 invited(other, {"X-Forwarded-Proto": "https"}))
            assert s == 200 and h["set-cookie"].endswith("; Max-Age=0; Secure")
            assert "feedback_pending" not in await vstatus(port, invited(other))
            return sid, other
        finally:
            await gw.stop()
    sid, other = asyncio.run(main())
    dg = tmp_path / "pv" / "digests"
    md = (dg / f"{sid}.md").read_text()
    assert md.count("## Tester exit note") == 1 and "- Why they stopped: Too slow" in md
    assert "it hung ## Spoofed heading then ok" in md and not re.search(r"^## Spoofed", md, re.M)
    fb = json.loads((dg / f"{sid}.feedback.json").read_text())
    assert fb["reason"] == "Too slow" and fb["agent"] == 2 and fb["sid"] == sid
    assert json.loads((dg / f"{sid}.meta.json").read_text())["feedback_pending"] is False
    assert json.loads((dg / f"{other}.meta.json").read_text())["feedback_pending"] is False
    assert not (dg / f"{other}.feedback.json").exists() and "Tester exit note" not in (dg / f"{other}.md").read_text()


def test_per_visitor_timeouts_and_pruning(tmp_path, template_dir):
    """Test 6: a player who sends nothing is stopped at --idle-timeout though their socket answers every ping;
    --max-session-s ends even a busy one; raw runs are pruned to --keep-sessions, every digest stays."""
    async def main():
        args = pv_args(tmp_path, template_dir, "--idle-timeout", "1.5", "--max-session-s", "60",
                       "--keep-sessions", "1")
        gw, port = await pv_gateway(args, ping_s=0.2)
        try:
            ends = []
            for n in range(2):
                c = await play(port, 2, ticks=0)
                t0, pings = time.monotonic(), []

                def pong(d, c=c):
                    pings.append(d)
                    c.w.write(wp.encode_frame(10, d, mask=True))
                while True:  # pings are answered, nothing is sent
                    op, p = await asyncio.wait_for(
                        wp.read_message(c.r, masked=False, max_size=1 << 30, on_ping=pong), 15)
                    if op == 8:
                        ends.append((wp.parse_close(p), time.monotonic() - t0))
                        break
                assert len(pings) >= 3, pings
                c.close()
            gw.visitors.idle_timeout, gw.visitors.max_session_s = 60.0, 1.5
            # The limit counts from the hello (reserve), its world's start-up included: so the clock starts before the
            # hello is sent, and the close is taken wherever it comes (a start-up slower than the limit, on a loaded
            # machine, ends the session before its first tick, or its welcome).
            t0 = time.monotonic()
            c = await Client.open(port, headers=invited())
            c.send(hello(scope="inhabitant", agent=3))
            welcomed = False
            while True:  # busy: an act every 0.3s, from the welcome on
                if welcomed:
                    c.send({"type": "intent", "id": f"b{time.monotonic()}", "verb": "act", "args": {"action": "wait"},
                            "seen_tick": 0})
                try:
                    op, p = await c.recv_raw(0.3)
                except asyncio.TimeoutError:
                    continue
                if op == 8:
                    ends.append((wp.parse_close(p), time.monotonic() - t0))
                    break
                welcomed = welcomed or (op == 1 and json.loads(p).get("type") == "welcome")
            c.close()
            assert await until(lambda: not gw.visitors.worlds and len(gw.visitors.meta) == 3, 30)
            return ends, dict(gw.visitors.meta)
        finally:
            await gw.stop()
    ends, meta = asyncio.run(main())
    assert [e[0] for e in ends] == [(1001, "idle_timeout")] * 2 + [(1001, "session_limit")], ends
    assert all(1.0 <= e[1] < 10 for e in ends), ends
    # t0 precedes World.started on the same monotonic clock, so a 1.5s limit never closes before 1.5s from t0.
    assert ends[2][1] >= 1.5, ends
    assert sorted(m["end_reason"] for m in meta.values()) == ["idle_timeout", "idle_timeout", "session_limit"]
    sess = [n for n in os.listdir(tmp_path / "pv" / "sessions") if wp.SID_RE.fullmatch(n)]
    assert len(sess) <= 1 and sess == [max(meta)]  # the newest kept
    dg = tmp_path / "pv" / "digests"
    assert sorted(f[:-3] for f in os.listdir(dg) if f.endswith(".md")) == sorted(meta)


def test_per_visitor_start_page_markup():
    p = wp.START_PAGE
    assert p.count("Enter Village") == 1 and "innerHTML" not in p and "onclick" not in p and "style=" not in p
    assert p.count('id="feedbackbox"') == 1 and 'class="hidden" id="feedbackbox"' in p
    assert p.index('id="feedbackbox"') < p.index('id="spotbox"') < p.index('id="who"')
    assert "Before you go — why did you stop? (or what broke?)" in p
    for chip in ("Got stuck / didn't know what to do", "Something felt broken or weird", "Too slow",
                 "Just finished testing"):
        assert f'aria-pressed="false">{chip}</button>' in p
    assert 'id="fbnote"' in p and 'id="fbsend"' in p and 'id="fbskip"' in p and "Thanks — noted." in p
    assert 'fetch("/api/feedback", { method: "POST"' in p and "s.worlds && s.worlds.full" in p
    assert "All villages are busy right now — try again in a few minutes" in p


WARMING_TEXT = re.compile(rb"Warming village: tick \d+ of 48\n")


async def pv_listening(args, stop):
    """_run_visitors as main runs it, as a task: (the task, its gateway, its port) once it listens."""
    got = asyncio.get_running_loop().create_future()
    run = asyncio.ensure_future(wp._run_visitors(args, INVITE, stop, lambda gw, port: got.set_result((gw, port))))
    done, _ = await asyncio.wait([run, got], timeout=30, return_when=asyncio.FIRST_COMPLETED)
    assert got in done, run.result() if run in done else "not listening in 30 s"
    return (run, *got.result())


def test_per_visitor_listens_while_the_template_warms_then_serves(tmp_path, template_dir, monkeypatch):
    """Listen first: while the template warms, /healthz is 200 (so Fly's check passes a warming machine), the page
    is a 503 that says how far it has got with Retry-After 5, every other path is a 503 too, /ws is refused before
    any upgrade, and nothing starts. Once warm, the same port serves the start page and a visitor's own world, and
    no answer across the switch sees the visitors without their baseline."""
    real, ready = wp.warm_template, tmp_path / "ready.json"

    async def main():
        on, release, stop = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def held(args, stop_, progress=None):  # the real warm-up, held where the test can look at it
            await on.wait()
            progress(12, args.start_tick)
            await release.wait()
            if stop_.is_set():  # a check failed before the release: end, don't warm
                return None, 0
            return await real(args, stop_, progress)
        monkeypatch.setattr(wp, "warm_template", held)
        args = pv_args(tmp_path, template_dir, "--port", "0", "--ready-file", str(ready))
        run, gw, port = await pv_listening(args, stop)
        watcher = None
        try:
            s, _, body = await http(port, "/healthz")
            assert (s, body) == (200, b"ok")
            s, h, body = await http(port, "/")
            assert s == 503 and h["retry-after"] == "5" and h["cache-control"] == "no-store", (s, h)
            assert h["content-type"] == "text/html; charset=utf-8"
            assert h["content-security-policy"].startswith("default-src 'none'; style-src 'nonce-")
            assert b"<p id=\"warming\">Warming village template...</p>" in body
            assert b'<meta http-equiv="refresh" content="5">' in body and b"<script" not in body
            on.set()
            assert await until(lambda: gw.warming["tick"] == 12)
            for path in ("/", "/?invite=" + INVITE, "/play", "/play/?inhabit=2"):
                s, h, body = await http(port, path, headers=invited())
                assert s == 503 and h["retry-after"] == "5" and "set-cookie" not in h, path  # no invite, no aw_sid yet
                assert b"<p id=\"warming\">Warming village: tick 12 of 48</p>" in body, path
            s, h, body = await http(port, "/", "HEAD")
            assert (s, body, h["retry-after"]) == (503, b"", "5")
            for path in ("/api/status", "/play/index.html", "/art/hill_vista.jpg", "/nowhere"):
                s, h, body = await http(port, path, headers=invited())
                assert (s, h["retry-after"], h["content-type"]) == (503, "5", "text/plain; charset=utf-8"), path
                assert body == b"Warming village: tick 12 of 48\n", path
            with pytest.raises(wp.WSHandshakeError, match="503"):
                await wp.ws_connect(f"ws://127.0.0.1:{port}/ws", 5, headers=invited())
            assert gw.visitors is None and gw.observer is None and not ready.exists()
            assert not os.path.exists(args.sessions_dir)  # no world, nor the visitors' folders, before it is warm
            seen = []

            async def watch():  # an invited /api/status, over and over, while the gateway switches over
                while True:
                    s, _, body = await http(port, "/api/status", headers=invited())
                    seen.append((s, body))
                    await asyncio.sleep(0.005)
            watcher = asyncio.ensure_future(watch())
            assert await until(lambda: seen)  # one answer while still held, so seen[0] is the 503 by construction
            release.set()
            assert await until(lambda: any(s == 200 for s, _ in seen), 60), seen[-1:]
            watcher.cancel()
            assert gw.warming is None and gw.visitors is not None and seen[0][0] == 503
            for s, body in seen:
                if s == 503:
                    assert WARMING_TEXT.fullmatch(body), body
                else:
                    st = json.loads(body)
                    assert s == 200 and st["world"]["view_tick"] == 48 and len(st["world"]["villagers"]) == 8, st
                    assert st["worlds"] == {"active": 0, "max": 4, "full": False}
            s, h, body = await http(port, "/", headers=invited())
            assert s == 200 and b"Enter Village" in body and "retry-after" not in h
            assert (await http(port, "/healthz"))[2] == b"ok"
            assert json.loads(ready.read_text())["port"] == port
            c = await play(port, 2)  # a visitor's own world, started from the warm template
            assert len(gw.visitors.worlds) == 1
            c.close()
            assert await until(lambda: not gw.visitors.worlds, 30)
            stop.set()
            assert await asyncio.wait_for(run, 60) == 0
        finally:
            if watcher is not None:
                watcher.cancel()
            stop.set()
            on.set()
            release.set()  # never leave the warm-up held, or a failed check above would hang here
            await asyncio.wait_for(asyncio.gather(run, return_exceptions=True), 60)
    asyncio.run(main())


def test_per_visitor_a_template_that_fails_to_warm_stops_the_gateway(tmp_path, monkeypatch):
    """Fail closed: a warm-up that fails ends the gateway with its exit code. It answered /healthz while it warmed,
    and then stops listening, writes no ready file and never serves the half-warmed template."""
    ready = tmp_path / "ready.json"

    async def main():
        release, stop = asyncio.Event(), asyncio.Event()

        async def failing(args, stop_, progress=None):
            progress(30, args.start_tick)
            await release.wait()
            return None, 3
        monkeypatch.setattr(wp, "warm_template", failing)
        args = pv_args(tmp_path, str(tmp_path / "templates"), "--port", "0", "--ready-file", str(ready))
        run, gw, port = await pv_listening(args, stop)
        try:
            assert (await http(port, "/healthz"))[:3:2] == (200, b"ok")
            s, _, body = await http(port, "/")
            assert s == 503 and b"Warming village: tick 30 of 48" in body
            release.set()
            assert await asyncio.wait_for(run, 30) == 3
            with pytest.raises(OSError):  # nothing listens any more
                _, w = await asyncio.open_connection("127.0.0.1", port)
                w.close()
            return gw
        finally:
            stop.set()
            release.set()
            await asyncio.wait_for(asyncio.gather(run, return_exceptions=True), 30)
    gw = asyncio.run(main())
    assert gw.visitors is None and gw.observer is None and gw.warming is not None and not ready.exists()


def test_per_visitor_exits_nonzero_when_its_template_cannot_warm(tmp_path):
    """The whole process: when asiimov.live can't start the template (here, a mind it doesn't know), the gateway,
    which listened meanwhile, exits 3 without writing its ready file or leaving a child behind."""
    ready = tmp_path / "ready.json"
    p = subprocess.run([sys.executable, SCRIPT, "--per-visitor", "--out", str(tmp_path / "pv"), "--agents", "8",
                        "--port", "0", "--ready-file", str(ready), "--build", str(tmp_path / "nobuild"),
                        "--", "--mind", "nonesuch"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 3, p.stderr
    assert "while the template warms" in p.stderr and "exited (2) before it came up" in p.stderr, p.stderr
    assert "the template did not warm (exit 3): stopping without serving it" in p.stderr
    assert p.stderr.rstrip().endswith("web_play: stopped") and not ready.exists()


def test_fly_entrypoint_passes_the_warm_wait_from_its_environment(tmp_path):
    """deploy/fly/entrypoint.sh is valid shell and hands web_play.py --warm-wait "${ASIIMOV_WARM_WAIT:-600}" in both
    modes that warm a world, before the -- (the gateway's flag, not asiimov.live's): 600 unless the env raises it."""
    ep = os.path.join(ROOT, "deploy", "fly", "entrypoint.sh")
    with open(ep) as f:
        assert f.read().count('--warm-wait "${ASIIMOV_WARM_WAIT:-600}"') == 2
    for shell in ("bash", "sh"):
        assert subprocess.run([shell, "-n", ep]).returncode == 0, shell
    fake = tmp_path / "bin"  # what the entrypoint execs, as it would run as root or not: each prints its argv
    fake.mkdir()
    for name, body in (("python3", 'printf "%s\\n" "$@"'), ("setpriv", 'printf "%s\\n" "$@"'), ("chown", "exit 0")):
        (fake / name).write_text(f"#!/bin/sh\n{body}\n")
        (fake / name).chmod(0o755)

    def argv(**env):
        e = {"PATH": f"{fake}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
             "ASIIMOV_DATA_DIR": str(tmp_path / "data"), "ASIIMOV_ALLOW_NO_INVITE": "1", "ASIIMOV_MIND": "llm", **env}
        p = subprocess.run(["sh", ep], env=e, capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr
        out = p.stdout.splitlines()
        return out[out.index("/app/scripts/web_play.py") + 1:]
    for mode in ({"ASIIMOV_PER_VISITOR": "1"}, {}):  # per-visitor, then --launch
        for env, want in (({}, "600"), ({"ASIIMOV_WARM_WAIT": "2400"}, "2400")):
            a = argv(**mode, **env)
            i = a.index("--warm-wait")
            assert a[i + 1] == want and i < a.index("--") and a[a.index("--") + 1:] == ["--mind", "llm"], a
            assert a[0:7] == ["--build", "/app/build/web-live", "--host", "0.0.0.0", "--port", "8080",
                              "--per-visitor" if mode else "--launch"], a
            assert wp.parse_args(a).warm_wait == float(want)


def _engine_observer(sim, upto=None):
    """An Observer fed a real engine run's events (all but the minds', as the gateway's god socket reads them) and
    where everyone stands now."""
    from dataclasses import asdict
    ob = wp.Observer("ws://x/", None)
    agents = [{"id": a["id"], "name": a["name"], "role": a.get("role", "villager"), "family": a.get("family")}
              for a in sim.state["agents"]]
    fams = [{"id": f["id"], "surname": f.get("surname", ""), "home": f.get("home", "")}
            for f in sim.state.get("families", [])]
    ob.feed(_m(type="welcome", view_tick=0, paused=True, tps=1.0, engine=1,
               world={"ticks_per_day": 144, "population": {"families": fams, "agents": agents}}))
    ob.feed(_m(type="events", events=[asdict(e) for e in sim.events[:upto]]))
    now = sim.state["tick"]
    ob.feed(_m(type="tick", tick=now - 1, events=[], view={"tick": now, "agents": [
        {"id": a["id"], "place": a["place"], "asleep": bool(a.get("asleep")), "route": None}
        for a in sim.state["agents"]]}))
    return ob, now


def test_observer_counts_a_partial_payment_off_what_is_owed():
    """part B (test_player_pays): the body owes 5 coin and hands 2 of it over; the gateway's record (the receipt's
    `toward` and `pays`, as contracts._left reduces it) says 3 coin is left, never the 5 the contract named."""
    from test_player_pays import Reads, line, owes
    sim, me, t, check, rec, i = owes(5, Reads())
    line(check, t, "Here, take 2 coin")
    assert rec["clauses"][i]["what"] == {"coin": 3}
    ob, now = _engine_observer(sim)
    mine_, theirs = ob.situation(me["id"], now), ob.situation(t["id"], now)
    assert f"You owe {t['name']} 3 coin by dusk today." in mine_["you"] and "5 coin" not in mine_["you"]
    assert f"owes {t['name']} 3 coin by dusk today" in mine_["facts"]
    assert f"{me['name']} owes you 3 coin by dusk today." in theirs["you"]
    line(check, t, "Here, take 4 coin")  # the last 3, and 1 past it: kept, and the record has nothing left
    ob, now = _engine_observer(sim)
    assert not ob.contracts and "owe" not in ob.situation(me["id"], now)["you"]


def test_observer_deduplicates_replayed_payment_receipts():
    from dataclasses import asdict
    from test_player_pays import Reads, line, owes
    sim, me, t, check, rec, i = owes(5, Reads())
    evs = line(check, t, "Here, take 2 coin")
    rcpt = next(e for e in evs if e.kind == "receipt" and "toward" in e.data)
    ob, now = _engine_observer(sim)
    ob.feed(_m(type="events", events=[asdict(rcpt)]))  # replay the exact same receipt again
    mine_, theirs = ob.situation(me["id"], now), ob.situation(t["id"], now)
    assert f"You owe {t['name']} 3 coin by dusk today." in mine_["you"]
    assert f"{me['name']} owes you 3 coin by dusk today." in theirs["you"]
    assert "1 coin" not in mine_["you"] + theirs["you"]


def test_observer_words_real_twoway_contracts_and_missed_deliveries():
    from asiimov import contracts
    agents_list = [
        {"id": 0, "name": "Anis Kaorri", "role": "crafter", "family": 0, "home": "home_0"},
        {"id": 3, "name": "Ismi Anan", "role": "trader", "family": 1, "home": "home_3"},
    ]
    fams = [
        {"id": 0, "surname": "Kaorri", "home": "home_0"},
        {"id": 1, "surname": "Anan", "home": "home_3"},
    ]

    def check_case(evs, eid_tick=48):
        ob = wp.Observer("ws://x/", None)
        ob.feed(_m(type="welcome", view_tick=eid_tick, paused=True, tps=1.0, engine=1,
                   world={"ticks_per_day": 144, "population": {"families": fams, "agents": agents_list}}))
        ob.feed(_m(type="tick", tick=eid_tick - 1, events=[],
                   view={"tick": eid_tick, "agents": [
                       {"id": 0, "place": "plaza", "asleep": False, "route": None},
                       {"id": 3, "place": "plaza", "asleep": False, "route": None}]}))
        ob.feed(_m(type="events", events=evs))
        return ob.situation(0, eid_tick)

    cases = [
        ({"by": 3, "to": 0, "kind": "come", "what": {}, "at": 90, "due": 96, "place": "woods", "tw": "hour", "state": "open"},
         "Ismi Anan promised to meet you in the woods at 15:00 today."),
        ({"by": 3, "to": 0, "kind": "come", "what": {}, "at": 144 + 60, "due": 144 + 66, "place": "home_3",
          "tw": "hour", "state": "open"},
         "Ismi Anan promised to meet you at Ismi Anan's home at 10:00 tomorrow."),
        ({"by": 3, "to": 0, "kind": "come", "what": {}, "at": 144 + 60, "due": 144 + 66, "place": "home_3",
          "owner": 0, "tw": "hour", "state": "open"},
         "Ismi Anan promised to meet you at Anis Kaorri's home at 10:00 tomorrow."),
        ({"by": 3, "to": 0, "kind": "come", "what": {}, "at": 48, "due": 144 + 132, "tw": "soon", "state": "open"},
         "Ismi Anan promised to visit you by bedtime tomorrow."),
        ({"by": 3, "to": 0, "kind": "hand", "what": {"wood": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
         "Ismi Anan owes you 1 wood at 18:00 today."),
        ({"by": 3, "to": 0, "kind": "hand", "what": {"remedy": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
         "Ismi Anan owes you 1 remedy at 18:00 today."),
        ({"by": 3, "to": 0, "kind": "hand", "what": {"tools": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
         "Ismi Anan owes you 1 tools at 18:00 today."),
    ]
    for clause, want in cases:
        s = check_case([{"id": 100, "tick": 48, "kind": "contract", "origin": "rule", "actor": 3,
                         "data": {"parties": [3, 0], "with": 0, "clauses": [clause]}}])
        assert want in s["you"] and "something" not in s["you"].lower()
        assert contracts.plan_x(clause, 48, said=True, agents={0: agents_list[0], 3: agents_list[1]}) in want

    # Missed delivery (`due=None`): never retains expired plaza appointment.
    missed_sit = check_case([
        {"id": 100, "tick": 48, "kind": "contract", "origin": "rule", "actor": 0,
         "data": {"parties": [0, 3], "with": 3, "clauses": [
             {"by": 0, "to": 3, "kind": "hand", "what": {"wood": 1}, "at": 108, "due": 114, "place": "plaza",
              "tw": "hour", "state": "open"}]}},
        {"id": 101, "tick": 115, "kind": "missed", "origin": "rule", "actor": 0,
         "data": {"contract": 100, "clause": 0, "to": 3, "due": None, "why": "alone"}},
    ])
    assert "You owe Ismi Anan 1 wood when you next meet." in missed_sit["you"]
    assert "owes Ismi Anan 1 wood when they next meet" in missed_sit["facts"]
    assert "at the plaza" not in missed_sit["hook"] and "18:00" not in missed_sit["hook"]
    assert "at the plaza" not in " ".join(missed_sit["facts"]) and "18:00" not in " ".join(missed_sit["facts"])


def test_observer_says_a_meeting_at_its_place_and_hour_and_drops_the_half_a_breach_voids():
    """plans-1/2a (test_plans): "Meet me in the woods at dusk" books both halves at tick 108 in the woods, held to
    114. The gateway says the place and hour, never the grace deadline ("by bedtime today"); once the villager
    never came, its breach names the player's half void (`voids`), and that promise is gone from the record."""
    from test_plans import halves, planning, run_to
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    assert (v["at"], v["due"], v["place"], v["time"]) == (108, 114, "woods", "dusk")
    ob, now = _engine_observer(sim)
    mine_, theirs = ob.situation(me["id"], now), ob.situation(t["id"], now)
    assert f"You promised to meet {t['name']} in the woods at dusk today." in mine_["you"]
    assert f"{t['name']} promised to meet you in the woods at dusk today." in mine_["you"]
    assert f"promised to meet {t['name']} in the woods at dusk today" in mine_["facts"]
    assert f"You promised to meet {me['name']} in the woods at dusk today." in theirs["you"]
    assert "bedtime" not in mine_["you"] + theirs["you"] + " ".join(mine_["facts"] + theirs["facts"])
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    evs = run_to(sim, v["due"] + 2)
    (b,) = [e for e in evs if e.kind == "breach"]
    assert b.data["voids"] == 1 and c["state"] == "void"
    ob, now = _engine_observer(sim)
    mine_ = ob.situation(me["id"], now)
    assert not ob.contracts and "promised to meet" not in mine_["you"] + " ".join(mine_["facts"])
    assert f"{t['name']} broke a promise to you." in mine_["you"]


def test_observer_tells_sleepers_from_an_empty_place_and_a_talk_from_one_that_parted():
    ob = wp.Observer("ws://x/", None)
    ob.feed(_welcome())
    ob.feed(_m(type="events", events=[{"id": 1, "tick": 46, "kind": "talk", "origin": "rule", "actor": 0,
                                       "data": {"with": 1, "place": "plaza"}}]))
    # Ann and Bo awake at the plaza, still together: talking now
    ob.feed(_m(type="tick", tick=47, events=[],
               view=_view(48, [("plaza", False), ("plaza", False), ("woods", True), ("woods", False)])))
    ann = ob.situation(0, 48)
    assert "You're talking with Bo." in ann["you"] and "talking with Bo" in ann["facts"] and "talking" in ann["tags"]
    # Di is awake in the woods with only Cy asleep there: not alone, the only one awake
    di = ob.situation(3, 48)
    assert di["you"].startswith("You're the only one awake at the woods.") and "alone" not in di["you"]
    assert di["company"] == 0 and "Nobody else awake here" in di["facts"] and "Nobody else here" not in di["facts"]
    # Bo has walked off: the talk was a moment ago, not now
    ob.feed(_m(type="tick", tick=48, events=[],
               view=_view(49, [("plaza", False), ("market", False), ("woods", True), ("field", False)])))
    ann = ob.situation(0, 49)
    assert "You spoke with Bo a moment ago." in ann["you"] and "talking" not in ann["you"]
    assert "spoke with Bo just now" in ann["facts"] and "talking" not in ann["tags"]
    assert ann["you"].startswith("You're alone at the plaza.")  # nobody else there at all, awake or asleep
    assert "Nobody else here" in ann["facts"]
    # Bo asleep beside Ann: neither talking now nor alone
    ob.feed(_m(type="tick", tick=49, events=[],
               view=_view(50, [("plaza", False), ("plaza", True), ("woods", True), ("field", False)])))
    ann = ob.situation(0, 50)
    assert ann["you"].startswith("You're the only one awake at the plaza.") and "talking" not in ann["you"]
    assert "You spoke with Bo a moment ago." in ann["you"]
    # long after, nothing is said of it
    assert "Bo" not in ob.situation(0, 48 + wp.TALKING_TICKS + 1)["you"]
    assert wp._clause_when({"at": 108, "place": "woods", "time": "dusk", "due": 114}, 48) == "in the woods at dusk today"
    assert wp._clause_when({"at": 144 + 72, "place": "plaza", "time": "noon", "due": 144 + 78}, 48) == \
        "at the plaza at noon tomorrow"
    assert wp._clause_when({"due": 114}, 48) == "by bedtime today"


def test_place_and_hour_words_mirror_the_engine():
    from asiimov import contracts
    assert wp.PLAN_PLACES == contracts.PLAN_PLACES and wp.PLAN_SAID == contracts.PLAN_SAID
    from asiimov.invariants import PAID_GOOD
    assert wp.PAID_GOOD == PAID_GOOD
    for c in ({"at": 108, "place": "woods", "time": "dusk", "due": 114},
              {"at": 2 * 144 + 30, "place": "market", "time": "morning", "due": 2 * 144 + 36},
              {"at": 144 + 72, "time": "noon", "due": 144 + 78}):
        assert wp._clause_when(c, 48) == contracts.plan_x(c, 48, said=True)


# ---------------------------------------------------------------------- --resumable (P2-A, Wave D 02 §3.1)
def cookie_jar(sid=None, wid=None) -> dict:
    """An invited visitor's cookies, with their aw_sid and aw_world as given."""
    c = f"{wp.COOKIE}={wp.Policy(invite=INVITE).invite_cookie_value()}"
    c += f"; {wp.SID_COOKIE}={sid}" if sid else ""
    c += f"; {wp.WORLD_COOKIE}={wid}" if wid else ""
    return {"Cookie": c}


async def http_cookies(port, path, headers=None) -> tuple[int, list]:
    """GET `path`: its status and every Set-Cookie it sends, in order."""
    r, w = await asyncio.open_connection("127.0.0.1", port)
    h = "".join(f"{k}: {v}\r\n" for k, v in (headers or {}).items())
    w.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{h}\r\n".encode("latin-1"))
    await w.drain()
    data = await asyncio.wait_for(r.read(), 10)
    w.close()
    lines = data.partition(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
    return int(lines[0].split(" ")[1]), [l.partition(":")[2].strip() for l in lines[1:]
                                          if l.partition(":")[0].strip().lower() == "set-cookie"]


async def enter_w(port, agent=2, wid=None) -> tuple:
    """GET /play/?inhabit=N as an invited visitor of a --resumable gateway: the aw_sid and the aw_world it sets."""
    s, cs = await http_cookies(port, f"/play/?inhabit={agent}", cookie_jar(wid=wid))
    assert s == 200 and len(cs) == 2, cs
    m1 = re.fullmatch(r"aw_sid=([^;]+); HttpOnly; SameSite=Lax; Path=/; Max-Age=86400", cs[0])
    m2 = re.fullmatch(r"aw_world=(w-[0-9a-f]{16}); HttpOnly; SameSite=Lax; Path=/; Max-Age=604800", cs[1])
    assert m1 and m2 and wp.SID_RE.fullmatch(m1.group(1)), cs
    return m1.group(1), m2.group(1)


async def visit(port, sid, wid, agent=2, ticks=2):
    """A visit to the world `wid` names: welcomed as `agent`, one act, `ticks` ticks. (client, welcome)."""
    c = await Client.open(port, headers=cookie_jar(sid, wid))
    c.send(hello(scope="inhabitant", agent=agent))
    w = await c.recv(60)
    assert isinstance(w, dict) and w["type"] == "welcome", w
    c.send({"type": "intent", "id": f"a{agent}-{w['view_tick']}", "verb": "act", "args": {"action": "wait"},
            "seen_tick": w["view_tick"]})
    while True:
        m = await c.recv(30)
        assert isinstance(m, dict), m
        if m.get("type") == "tick" and m["tick"] >= w["view_tick"] + ticks:
            return c, w


async def parked(gw, wid, timeout=30):
    vis = gw.visitors
    return await until(lambda: (vis.registry.get(wid) or {}).get("state") == "parked" and wid not in vis.open_worlds
                       and not vis.worlds, timeout)


def stamp(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def test_resumable_argument_checks_and_the_held_launch(tmp_path):
    base = ["--per-visitor", "--out", str(tmp_path / "o")]
    for argv in (["--launch", "--out", "x", "--resumable"], ["--upstream", "ws://x/", "--resumable"],
                 base + ["--worlds-dir", "w"], base + ["--worlds-max", "3"], base + ["--world-ttl-days", "2"],
                 base + ["--worlds-max-bytes", "9"], base + ["--resumable", "--worlds-max", "0"],
                 base + ["--resumable", "--worlds-max-bytes", "0"], base + ["--resumable", "--world-ttl-days", "0"],
                 base + ["--resumable", "--world-ttl-days", "nan"],
                 ["--per-visitor", "--sessions-dir", "s", "--digests-dir", "d", "--template-dir", "t", "--resumable"]):
        with pytest.raises(SystemExit):
            wp.parse_args(argv)
    a = wp.parse_args(base + ["--resumable"])
    assert (a.worlds_dir, a.worlds_max_bytes, a.worlds_max, a.world_ttl_days) == (
        str(tmp_path / "o" / "worlds"), 600 << 20, 100, 7.0)
    a = wp.parse_args(base)
    assert not a.resumable and a.worlds_dir is None
    held = wp.Launcher(str(tmp_path / "w"), start_tick=0, hold=True).command()
    assert "--hold-until-inhabit" in held and "--paused" not in held
    assert "--hold-until-inhabit" not in wp.Launcher(str(tmp_path / "w"), start_tick=0).command()


def test_resumable_cookie_reuse_resumes_the_same_world(tmp_path, template_dir):
    """§3.1.1-3.1.3: /play/ sets aw_world beside aw_sid; the world it names is made at the first hello, held until it
    (not a tick unwatched), parked when the visitor goes (no process; its newest two snapshots; its tick, size and
    session in the registry), and the next visit with the cookie reopens that same directory where it was left."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir, "--resumable"))
        vis = gw.visitors
        try:
            sid, wid = await enter_w(port, 2)
            assert wid not in vis.registry and not os.path.exists(vis._world_dir(wid))  # a page makes no world
            assert "village" not in await vstatus(port, cookie_jar(wid=wid))  # a newcomer's start page
            c, w1 = await visit(port, sid, wid)
            assert w1["view_tick"] == 48  # the template's tick: held until the hello
            pid = vis.worlds[sid].launcher.proc.pid
            assert vis.registry[wid]["state"] == "open" and vis.open_worlds[wid].sid == sid
            assert (await vstatus(port, cookie_jar(wid=wid)))["village"]["state"] == "open"
            c.close()
            assert await parked(gw, wid)
            assert not running(pid)
            row = dict(vis.registry[wid])
            wdir = vis._world_dir(wid)
            assert row["sessions"] == [sid] and row["agent"] == 2 and row["bytes"] > 0 and row["tick"] >= 48
            st = await vstatus(port, cookie_jar(wid=wid))
            assert st["village"] == {"state": "parked", "agent": 2, "agent_name": gw.observer.name(2),
                                     "day": row["tick"] // 144 + 1}
            assert "village" not in await vstatus(port, cookie_jar(wid="w-" + "0" * 16))  # nobody else's
            with open(os.path.join(wdir, "events.jsonl"), "rb") as f:
                before = f.read()
            closed_at = [r for r in side(wdir) if r["kind"] == "close"][-1]["view_tick"]
            sid2, again = await enter_w(port, 2, wid)
            assert again == wid
            c, w2 = await visit(port, sid2, wid)
            # Frozen while away: back where it stopped, or a tick before (a leave taken ahead of its tick leaves the
            # close no snapshot, so the reopen re-runs the last recorded tick, to the same bytes: test_live_rest).
            assert row["tick"] <= w2["view_tick"] <= closed_at
            recs = side(wdir)
            opened = max(i for i, r in enumerate(recs) if r["kind"] == "open")
            held = next(i for i, r in enumerate(recs) if i > opened and r["kind"] == "control" and r.get("why") == "inhabit")
            assert not [r for r in recs[opened:held] if r["kind"] == "step"]  # and held until the hello
            assert vis.open_worlds[wid].resumed
            c.close()
            assert await parked(gw, wid)
            assert vis.registry[wid]["sessions"] == [sid, sid2]
            return sid, sid2, wid, wdir, before
        finally:
            await gw.stop()
    sid, sid2, wid, wdir, before = asyncio.run(main())
    with open(os.path.join(wdir, "events.jsonl"), "rb") as f:
        after = f.read()
    assert after.startswith(before) and len(after) > len(before)  # the same world, on from where it was
    assert possessed(wdir) == {2}
    assert len(os.listdir(os.path.join(wdir, "snapshots"))) <= wp.SNAPSHOTS_KEPT
    assert [r.get("why") for r in side(wdir) if r["kind"] == "control"].count("inhabit") == 2
    pv = tmp_path / "pv"
    assert not [n for n in os.listdir(pv / "sessions") if wp.SID_RE.fullmatch(n)]  # no session copy of it
    reg = json.loads((pv / "worlds" / "worlds.json").read_text())
    assert reg[wid]["state"] == "parked" and reg[wid]["key"] == "template-s1-a8-t48-stub"
    m1, m2 = (json.loads((pv / "digests" / f"{s}.meta.json").read_text()) for s in (sid, sid2))
    assert (m1["world"], m1["resumed"], m2["world"], m2["resumed"]) == (wid, False, wid, True)
    assert (pv / "digests" / f"{sid2}.md").read_text().startswith("# ")


def test_resumable_a_world_opens_in_one_tab_and_for_its_own_seat(tmp_path, template_dir):
    """§3.1.2: a second tab with the same aw_world is refused world_open while the first plays; so is any hello while
    another process holds the world's flock; another seat in a parked world is body_taken, the same one comes back."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir, "--resumable"))
        vis = gw.visitors
        try:
            sid, wid = await enter_w(port, 2)
            c, _ = await visit(port, sid, wid)
            sid_b, wid_b = await enter_w(port, 2, wid)  # the second tab's page: the same world
            assert wid_b == wid
            t = await Client.open(port, headers=cookie_jar(sid_b, wid))
            t.send(hello(scope="inhabitant", agent=2))
            err, cl = await refused_with(t)
            assert err["reason"] == "world_open" and cl == ("close", 4000, "world_open")
            assert len(vis.worlds) == 1
            c.close()
            assert await parked(gw, wid)
            lock = wp.world_lock(os.path.join(vis._world_dir(wid), ".lock"))  # as another gateway would hold it
            assert lock is not None and wp.world_lock(os.path.join(vis._world_dir(wid), ".lock")) is None
            try:
                t = await Client.open(port, headers=cookie_jar(sid_b, wid))
                t.send(hello(scope="inhabitant", agent=2))
                assert (await refused_with(t))[0]["reason"] == "world_open"
                assert vis.registry[wid]["state"] == "parked" and not vis.worlds and not vis.open_worlds
            finally:
                lock.close()
            t = await Client.open(port, headers=cookie_jar(sid_b, wid))
            t.send(hello(scope="inhabitant", agent=3))
            assert (await refused_with(t))[0]["reason"] == "body_taken"
            c, w = await visit(port, sid_b, wid)  # its own seat: back in
            c.close()
            assert await parked(gw, wid)
            assert vis.registry[wid]["sessions"] == [sid, sid_b]
        finally:
            await gw.stop()
    asyncio.run(main())


def test_resumable_an_engine_update_keeps_the_old_world_to_look_at_and_starts_a_new_one(tmp_path, template_dir):
    """§3.1.5: at start, a parked world another engine wrote is marked stale and never launched (Sim.restore would refuse
    it), its directory left as it was. The visitor's start page says so; a hello with the old cookie (a page loaded
    before the update) gets a new world the old row points to (`next`), and /play/ hands out the new one from then."""
    args = pv_args(tmp_path, template_dir, "--resumable")

    async def first():
        gw, port = await pv_gateway(args)
        try:
            sid, wid = await enter_w(port, 2)
            c, _ = await visit(port, sid, wid)
            c.close()
            assert await parked(gw, wid)
            return wid, gw.visitors._world_dir(wid)
        finally:
            await gw.stop()
    wid, wdir = asyncio.run(first())
    log_path = os.path.join(wdir, "events.jsonl")
    with open(log_path, "rb") as f:
        lines = f.read().split(b"\n")
    g = json.loads(lines[0])
    assert g["kind"] == "genesis"
    g["data"]["engine"] = "155"  # as if this engine came after the one that wrote it
    lines[0] = json.dumps(g).encode()
    with open(log_path, "wb") as f:
        f.write(b"\n".join(lines))
    kept = {n: open(os.path.join(wdir, n), "rb").read() for n in ("events.jsonl", "run.json", "runner.jsonl")}

    async def second():
        gw, port = await pv_gateway(args)
        vis = gw.visitors
        try:
            assert vis.registry[wid]["state"] == "stale" and vis.registry[wid]["engine"] == "155"
            assert (await vstatus(port, cookie_jar(wid=wid)))["village"]["state"] == "stale"
            c, w = await visit(port, None, wid)
            new = vis.registry[wid]["next"]
            assert new != wid and wp.WORLD_RE.fullmatch(new) and new in vis.open_worlds and w["view_tick"] == 48
            c.close()
            assert await parked(gw, new)
            v = (await vstatus(port, cookie_jar(wid=wid)))["village"]  # the old cookie finds the new world
            assert v["state"] == "parked" and v["agent"] == 2
            _, again = await enter_w(port, 2, wid)
            assert again == new
            assert vis.registry[wid]["state"] == "stale"  # kept to look at until evicted
        finally:
            await gw.stop()
    asyncio.run(second())
    for n, b in kept.items():
        assert open(os.path.join(wdir, n), "rb").read() == b, n  # never launched


def test_resumable_eviction_ttl_then_oldest_first_under_a_2mb_budget(tmp_path):
    """§3.1.4, at start and after each teardown: a world past the TTL goes first; then, over a 2 MB budget, the
    parked world seen longest ago, until the rest fit (a stale one counts and can go too). Never one open in a session
    or locked by another. An evicted row stays 30 days (a returning cookie is told, and gets a new world), then goes.
    Session digests are never touched."""
    root = tmp_path / "pv"
    reg, now = {}, time.time()

    def world(wid, days_ago, size=900_000, state="parked"):
        d = root / "worlds" / wid
        (d / "snapshots").mkdir(parents=True)
        (d / "events.jsonl").write_text(json.dumps({"kind": "genesis", "data": {"engine": "156"}}) + "\n")
        (d / "pad.bin").write_bytes(b"x" * size)
        reg[wid] = {"dir": wid, "key": "template-x", "engine": "156", "agent": 2, "agent_name": "Ande",
                    "created_at": stamp(now - 9 * 86400), "last_seen_at": stamp(now - days_ago * 86400), "tick": 300,
                    "bytes": wp.dir_bytes(str(d)), "state": state, "sessions": ["20261210T101500Z-ab12cd"]}
    w = {k: "w-" + k * 16 for k in "0123456789"}
    world(w["0"], 8)                            # past the 7-day TTL
    world(w["1"], 3)                            # the oldest of three that don't fit 2 MB together
    world(w["2"], 2)
    world(w["3"], 1)
    world(w["4"], 0.5, size=50_000, state="stale")
    reg[w["5"]] = {"state": "evicted", "evicted_at": stamp(now - 31 * 86400), "last_seen_at": stamp(now - 40 * 86400)}
    reg[w["6"]] = {"state": "evicted", "evicted_at": stamp(now - 2 * 86400), "last_seen_at": stamp(now - 9 * 86400),
                   "agent": 2, "agent_name": "Ande", "tick": 300}
    (root / "worlds" / "worlds.json").write_text(json.dumps(reg))
    (root / "digests").mkdir(parents=True)
    (root / "digests" / "20261210T101500Z-ab12cd.md").write_text("# kept\n")
    vis = wp.Visitors(str(root / "templates" / "template-x"), str(root / "sessions"), str(root / "digests"),
                      resumable=True, worlds_max_bytes=2_000_000, engine="156")
    vis.load()
    states = {k: (vis.registry.get(x) or {}).get("state") for k, x in w.items()}
    assert states == {"0": "evicted", "1": "evicted", "2": "parked", "3": "parked", "4": "stale", "5": None,
                      "6": "evicted", "7": None, "8": None, "9": None}
    assert vis.registry[w["0"]]["evicted_why"] == "ttl" and vis.registry[w["1"]]["evicted_why"] == "budget"
    for k in "01":
        assert not (root / "worlds" / w[k]).exists()
    for k in "234":
        assert (root / "worlds" / w[k] / "pad.bin").exists()
    assert json.loads((root / "worlds" / "worlds.json").read_text()) == vis.registry
    assert vis.village({"cookie": f"aw_world={w['1']}"})["state"] == "evicted"
    assert vis.world_for(w["1"]) not in (w["1"], w["2"])  # told once, then a new world
    assert (root / "digests" / "20261210T101500Z-ab12cd.md").read_text() == "# kept\n"

    vis.open_worlds[w["2"]] = wp.World("20261218T101500Z-ab12cd", 2, wid=w["2"])  # in a session: never evicted
    held = wp.world_lock(str(root / "worlds" / w["3"] / ".lock"))  # locked by another process: never evicted
    try:
        vis.worlds_max_bytes = 1
        assert vis._evictions() == [w["4"]]
        assert states_of(vis, w, "23") == ["parked", "parked"]
    finally:
        held.close()
    del vis.open_worlds[w["2"]]
    vis.worlds_max_bytes, vis.worlds_max = 2_000_000, 1
    assert vis._evictions() == [w["2"]]  # by count: the oldest of the two parked
    assert vis._evictions(now=now + 31 * 86400) == [w["3"]] and w["6"] not in vis.registry  # TTL; 30 days on: gone


def states_of(vis, w, keys):
    return [vis.registry[w[k]]["state"] for k in keys]


def test_resumable_prunable_never_lists_worlds(tmp_path):
    """§3.1.1: pruning keeps --keep-sessions raw session runs; it reads only session ids in sessions_dir, so a parked
    world (worlds_dir/w-…, or one misplaced among the sessions) is never on its list."""
    root = tmp_path / "pv"
    sids = [f"20261218T1000{i:02d}Z-ab12cd" for i in range(3)]
    for s in sids:
        (root / "sessions" / s).mkdir(parents=True)
    for wid in ("w-0123456789abcdef", "w-fedcba9876543210"):
        (root / "worlds" / wid).mkdir(parents=True)
    (root / "sessions" / "w-00000000000000aa").mkdir()
    vis = wp.Visitors(str(root / "templates" / "t"), str(root / "sessions"), str(root / "digests"), keep_sessions=1,
                      resumable=True, engine="156")
    assert vis.prunable() == [str(root / "sessions" / s) for s in sids[:2]]
    vis.load()  # what load prunes, too
    assert sorted(os.listdir(root / "sessions")) == [sids[2], "w-00000000000000aa"]
    assert sorted(os.listdir(root / "worlds")) == ["w-0123456789abcdef", "w-fedcba9876543210", "worlds.json"]


def test_resumable_forget_my_village(tmp_path, template_dir):
    """PC-9: POST /api/forget deletes the caller's own world and its registry row and clears aw_world: same-origin,
    invited and JSON only, as the exit note is; never while the world is open; a stranger's cookie touches nothing of
    anyone else's. The session digests stay."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir, "--resumable"))
        vis = gw.visitors
        try:
            sid, wid = await enter_w(port, 2)
            c, _ = await visit(port, sid, wid)
            s, _, body = await post(port, "/api/forget", b"{}", cookie_jar(wid=wid))
            assert s == 409 and json.loads(body) == {"ok": False, "error": "world_open"}
            c.close()
            assert await parked(gw, wid)
            for headers, origin, code in (
                    (cookie_jar(wid=wid), False, 403),
                    ({**cookie_jar(wid=wid), "Origin": "http://evil.example"}, False, 403),
                    ({"Cookie": f"aw_world={wid}"}, True, 403),
                    ({**cookie_jar(wid=wid), "Content-Type": "text/plain"}, True, 415)):
                assert (await post(port, "/api/forget", b"{}", headers, origin=origin))[0] == code, headers
            assert (await post(port, "/api/forget", b"{" + b" " * 80 + b"}", cookie_jar(wid=wid)))[0] == 413
            s, h, _ = await post(port, "/api/forget", b"{}", cookie_jar(wid="w-" + "0" * 16))
            assert s == 200 and vis.registry[wid]["state"] == "parked"  # a stranger's: nothing of ours
            s, h, body = await post(port, "/api/forget", b"{}", cookie_jar(wid=wid))
            assert s == 200 and json.loads(body) == {"ok": True}
            assert h["set-cookie"] == "aw_world=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
            assert wid not in vis.registry and not os.path.exists(vis._world_dir(wid))
            assert "village" not in await vstatus(port, cookie_jar(wid=wid))
            return sid, wid
        finally:
            await gw.stop()
    sid, wid = asyncio.run(main())
    pv = tmp_path / "pv"
    assert wid not in json.loads((pv / "worlds" / "worlds.json").read_text())
    assert (pv / "digests" / f"{sid}.md").exists() and (pv / "digests" / f"{sid}.meta.json").exists()


def test_resumable_is_off_unless_asked(tmp_path, template_dir):
    """Without --resumable a visit is what it always was: aw_sid alone, a session copy, no registry, no /api/forget."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir))
        try:
            s, cs = await http_cookies(port, "/play/?inhabit=2", cookie_jar())
            assert s == 200 and len(cs) == 1 and cs[0].startswith("aw_sid=")
            assert "village" not in await vstatus(port, cookie_jar(wid="w-" + "1" * 16))
            assert (await post(port, "/api/forget", b"{}", cookie_jar()))[0] == 405
            assert not gw.visitors.resumable and not gw.visitors.registry
        finally:
            await gw.stop()
    asyncio.run(main())
    assert not (tmp_path / "pv" / "worlds").exists()


def test_fly_entrypoint_passes_resumable_worlds_from_its_environment(tmp_path):
    ep = os.path.join(ROOT, "deploy", "fly", "entrypoint.sh")
    fake = tmp_path / "bin"
    fake.mkdir()
    for name, body in (("python3", 'printf "%s\\n" "$@"'), ("setpriv", 'printf "%s\\n" "$@"'), ("chown", "exit 0")):
        (fake / name).write_text(f"#!/bin/sh\n{body}\n")
        (fake / name).chmod(0o755)

    def argv(**env):
        e = {"PATH": f"{fake}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
             "ASIIMOV_DATA_DIR": str(tmp_path / "data"), "ASIIMOV_ALLOW_NO_INVITE": "1", "ASIIMOV_MIND": "llm", **env}
        p = subprocess.run(["sh", ep], env=e, capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr
        out = p.stdout.splitlines()
        return out[out.index("/app/scripts/web_play.py") + 1:]
    a = argv(ASIIMOV_PER_VISITOR="1")
    assert "--resumable" not in a and not wp.parse_args(a).resumable  # off unless asked
    a = argv(ASIIMOV_PER_VISITOR="1", ASIIMOV_RESUMABLE="1")
    assert a.index("--resumable") < a.index("--") and a[a.index("--") + 1:] == ["--mind", "llm"]
    got = wp.parse_args(a)
    assert (got.resumable, got.worlds_dir, got.worlds_max_bytes, got.worlds_max, got.world_ttl_days) == (
        True, str(tmp_path / "data" / "worlds"), 600 << 20, 100, 7.0)
    a = argv(ASIIMOV_PER_VISITOR="1", ASIIMOV_RESUMABLE="1", ASIIMOV_WORLDS_MAX_BYTES="2000000", ASIIMOV_WORLDS_MAX="5",
             ASIIMOV_WORLD_TTL_DAYS="3", ASIIMOV_WORLDS_DIR=str(tmp_path / "w"))
    got = wp.parse_args(a)
    assert (got.worlds_dir, got.worlds_max_bytes, got.worlds_max, got.world_ttl_days) == (
        str(tmp_path / "w"), 2_000_000, 5, 3.0)
    assert "--resumable" not in argv(ASIIMOV_RESUMABLE="1")  # a shared world has no visitors' worlds


def test_visitors_close_does_not_spin_on_finished_teardowns(tmp_path):
    """A teardown that completed in the current loop pass still sits in `teardowns` until its queued discard runs;
    Visitors.close() must discard finished tasks / yield instead of spinning forever on already-done gather()."""
    vis = wp.Visitors(str(tmp_path / "t"), str(tmp_path / "s"), str(tmp_path / "d"))
    vis.load()

    async def main():
        w = vis.reserve(None, 2, "x")
        vis.end(w, "browser_gone")
        await asyncio.sleep(0)  # teardown finishes; its discard callback is queued for the next turn
        assert vis.teardowns and all(t.done() for t in vis.teardowns)
        await asyncio.wait_for(vis.close(), timeout=1.0)
        assert not vis.teardowns

    asyncio.run(main())


def test_resumable_failed_reopen_marks_world_stale(tmp_path, template_dir):
    """A resumed world whose teardown ended with start_failed is archived as stale instead of re-parking into a loop."""
    async def main():
        gw, port = await pv_gateway(pv_args(tmp_path, template_dir, "--resumable"))
        vis = gw.visitors
        try:
            sid, wid = await enter_w(port, 2)
            c, _ = await visit(port, sid, wid)
            c.close()
            assert await parked(gw, wid)
            w = vis.reserve(sid, 2, gw.observer.name(2), wid)
            assert isinstance(w, wp.World) and w.resumed
            w.end_reason = "start_failed"
            vis.worlds.pop(w.sid, None)
            await vis._park(w)
            assert vis.registry[wid]["state"] == "stale"
            assert (await vstatus(port, cookie_jar(wid=wid)))["village"]["state"] == "stale"
            # Next visit mints a fresh world cleanly rather than reopening the broken one.
            c2, w2 = await visit(port, None, wid)
            new_wid = vis.registry[wid]["next"]
            assert new_wid != wid and new_wid in vis.open_worlds and w2["view_tick"] == 48
            c2.close()
            assert await parked(gw, new_wid)
        finally:
            await gw.stop()

    asyncio.run(main())


def _log_line(i, tick, data=None) -> bytes:
    return json.dumps({"actor": None, "data": data or {}, "id": i, "kind": "walk", "mind": None, "origin": "rule",
                       "parents": [], "tick": tick}, sort_keys=True, separators=(",", ":")).encode()


def test_last_log_tick_reads_the_last_whole_line_from_the_end(tmp_path, monkeypatch):
    """T3: the tick of a log's last whole event line, read backwards a block at a time: a torn tail (cut off mid-write,
    which persist's resume drops) and blank lines are passed over, a tick in the event's data is not its tick, and a
    log with no readable event and whole-number tick at its end is None, never an error. park_words says both ticks,
    and each as unknown when it is."""
    d = tmp_path / "w"
    d.mkdir()

    def at_end(body: bytes):
        (d / "events.jsonl").write_bytes(body)
        return wp.last_log_tick(str(d))
    lines = [_log_line(0, 0, {"engine": "156"})] + [_log_line(i, i // 3, {"note": "x" * 40}) for i in range(1, 400)]
    lines.append(_log_line(400, 137, {"tick": 999}))  # sorted keys: the data's "tick" comes first
    torn = b'{"actor":2,"data":{},"id":401,"kind":"walk","mind":null,"origin":"player","parents":[],"tick":13'
    assert at_end(b"".join(x + b"\n" for x in lines) + torn) == 137
    for chunk in (1, 7, 64, 1000):  # however the blocks fall across the lines
        monkeypatch.setattr(wp, "CHUNK", chunk)
        assert wp.last_log_tick(str(d)) == 137, chunk
    monkeypatch.setattr(wp, "CHUNK", 16)
    monkeypatch.setattr(wp, "LOG_TAIL_MAX", 64)  # no whole line within its last 64 bytes: not looked for further back
    assert wp.last_log_tick(str(d)) is None
    monkeypatch.setattr(wp, "LOG_TAIL_MAX", 256)
    assert wp.last_log_tick(str(d)) == 137
    monkeypatch.undo()
    assert at_end(lines[0] + b"\n" + lines[-1] + b"\n\n  \n") == 137  # blank lines at the end
    assert at_end(lines[-1] + b"\n") == 137  # one line, from the file's start
    for bad in (b"", torn, b"\n\n", lines[-1] + b"\n{oops\n", lines[-1] + b"\n[1, 2]\n", b"\xff\xfe\x00\n",
                _log_line(1, "5") + b"\n", _log_line(1, True) + b"\n", _log_line(1, -1) + b"\n",
                _log_line(1, 1.5) + b"\n", _log_line(1, wp.TICK_MAX + 1) + b"\n", b"{}\n"):
        assert at_end(bad) is None, bad
    assert wp.last_log_tick(str(tmp_path / "nowhere")) is None
    assert wp.park_words(137, 48) == "at tick 137 (snapshot 48)"
    assert wp.park_words(58, 59) == "at tick 58 (snapshot 59)"
    assert wp.park_words(137, None) == "at tick 137 (no snapshot)"
    assert wp.park_words(137, None, False) == "at tick 137 (snapshot unknown)"
    assert wp.park_words(None, 48) == "at snapshot 48 (log tick unknown)"
    assert wp.park_words(None, None) == "at an unknown tick (no snapshot)"
    assert wp.park_words(True, -1, False) == "at an unknown tick (snapshot unknown)"


def test_resumable_parking_records_and_logs_the_log_tick_beside_the_snapshot_tick(tmp_path, capsys, monkeypatch):
    """T3 (03 playtest §4.4): a leave's release is taken ahead of its tick, so the stop's close takes no snapshot and
    the log runs on past the newest one (the gateway said "parked at tick 48" of a world whose log ended at 137).
    Parking records and logs both: the registry's `tick` stays the newest snapshot's (where a reopen starts re-running,
    and the start page's day), `log_tick` is the log's last whole line's (where that reopen picks up: it re-runs the
    last recorded tick). A clean close (a snapshot at the view tick) leaves the log short of its snapshot; a world a
    gone gateway left open is parked at start the same way; and a park that can't read the snapshots says unknown."""
    from asiimov.sim import ENGINE_VERSION
    from asiimov.world import core_v2_stakes
    root = tmp_path / "pv"

    def visitors():
        v = wp.Visitors(str(root / "templates" / "template-x"), str(root / "sessions"), str(root / "digests"),
                        resumable=True, engine=ENGINE_VERSION)
        v.load()
        return v

    def log_end(run_dir):
        with open(os.path.join(run_dir, "events.jsonl"), "rb") as f:
            return json.loads(f.read().splitlines()[-1])["tick"]

    def newest_snapshot(run_dir):
        return int(sorted(os.listdir(os.path.join(run_dir, "snapshots")))[-1][:8])
    vis = visitors()
    wid = vis.mint_world()
    w = wp.World("20261219T101500Z-ab12cd", 2, "Ande", started=time.monotonic(), started_at=wp.utc_now())
    assert vis._take_world(w, wid, 2) is None and vis.registry[wid]["log_tick"] is None
    r = live.LiveRunner(w.dir, StubMind(), seed=1, agents=8, mind_kind="stub", **core_v2_stakes())
    assert r.inhabit(2, "first") is None
    while r.sim.state["tick"] < 60:
        r.step()
    r.leave("first")
    r.take_due()  # as the hub does at once, between ticks
    r.close()
    capsys.readouterr()
    asyncio.run(vis._park(w))
    row = dict(vis.registry[wid])
    assert row["state"] == "parked" and row["sessions"] == [w.sid] and wid not in vis.open_worlds
    assert row["tick"] == newest_snapshot(w.dir) < row["log_tick"] == log_end(w.dir)  # 0 < 59: the log ran on
    err = capsys.readouterr().err
    assert f"web_play: world {wid}: parked at tick {row['log_tick']} (snapshot {row['tick']}), {row['bytes']} bytes" \
        in err, err
    assert json.loads((root / "worlds" / "worlds.json").read_text())[wid] == row
    assert vis.village({"cookie": f"aw_world={wid}"})["day"] == row["tick"] // 144 + 1
    r = live.LiveRunner(w.dir, StubMind())  # the reopen: from the snapshot, re-running the last recorded tick
    reopened = r.sim.state["tick"]
    assert row["tick"] <= reopened == row["log_tick"]
    r.close()  # a clean close: a snapshot at the view tick, the log holding the ticks before it

    vis.registry[wid]["state"] = "open"  # as a gateway that went while the world was open left it
    vis._save_registry()
    capsys.readouterr()
    vis = visitors()
    row = dict(vis.registry[wid])
    assert row["state"] == "parked" and row["tick"] == newest_snapshot(w.dir) == reopened
    assert row["log_tick"] == log_end(w.dir) < reopened
    err = capsys.readouterr().err
    assert (f"web_play: world {wid}: left open by a gateway that is gone; parked at tick {row['log_tick']} "
            f"(snapshot {row['tick']}), {row['bytes']} bytes") in err, err

    w2 = wp.World("20261219T111500Z-ab12cd", 2, "Ande", wid=wid, dir=w.dir, resumed=True)
    w2.end_reason = "start_failed"
    vis.registry[wid]["state"], vis.open_worlds[wid] = "open", w2
    asyncio.run(vis._park(w2))
    assert vis.registry[wid]["state"] == "stale"
    assert (f"web_play: world {wid}: resumed start failed; archived as stale at tick {row['log_tick']} "
            f"(snapshot {row['tick']}), {row['bytes']} bytes") in capsys.readouterr().err

    def no_snapshots(*a, **k):
        raise OSError("snapshots unreadable")
    monkeypatch.setattr(wp, "park_dir", no_snapshots)
    w3 = wp.World("20261219T121500Z-ab12cd", 2, "Ande", wid=wid, dir=w.dir)
    vis.registry[wid]["state"], vis.open_worlds[wid] = "open", w3
    asyncio.run(vis._park(w3))
    err = capsys.readouterr().err
    assert f"web_play: world {wid}: not parked cleanly (OSError: snapshots unreadable)" in err, err
    assert f"web_play: world {wid}: parked at tick {row['log_tick']} (snapshot unknown), size unknown" in err, err
    got = vis.registry[wid]
    assert got["state"] == "parked" and (got["tick"], got["log_tick"], got["bytes"]) == (
        row["tick"], row["log_tick"], row["bytes"])  # what it can't read, it leaves as it was
