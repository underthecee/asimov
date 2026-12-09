"""scripts/web_play.py: the browser gateway's frames, files, checks and proxy, against a real live world and a fake."""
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
        token = cmd.split("--token ")[1].split()[0]
        assert len(token) >= 24 and token not in ready.read_text()

        async def check():
            port = info["port"]
            assert (await http(port, "/healthz"))[2] == b"ok"

            async def up():
                st = json.loads((await http(port, "/api/status"))[2])
                return st if st["upstream"]["up"] else None
            st = await until(up, 20, 0.1)
            assert st and len(st["world"]["villagers"]) == 8 and st["world"]["paused"] is True
            for path in ("/", "/api/status"):
                assert token.encode() not in (await http(port, path))[2]
            c = await Client.open(port)
            c.send(hello(scope="inhabitant", agent=2))
            assert (await c.recv())["type"] == "welcome"
            c.close()
        asyncio.run(check())
        p.send_signal(signal.SIGINT)
        assert p.wait(timeout=60) == 0
        assert (out / "events.jsonl").exists()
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
                 ["--upstream", "ws://x/", "--", "--sandbox"], []):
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
