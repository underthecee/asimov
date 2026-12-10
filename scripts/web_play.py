"""A browser gateway for a live world: the web client's files, a start page for testers, and a WebSocket proxy to
asiimov.live that holds the world's token itself and lets only one inhabitant through at a time.

    python scripts/web_play.py --upstream ws://127.0.0.1:8765/ --build build/web-live --invite auto
    python scripts/web_play.py --launch --out runs/web --agents 25 --sandbox --invite auto

A tester opens the page, picks a villager and enters; the page loads the Godot web build from /play/ and its
socket goes through /ws, where the hello is checked (invite, sessions, scope, the pinned villager, a body already
held) before anything reaches the world, and the upstream token is put in on the way. Closing the tab closes the
upstream socket, so asiimov.live releases the body. An observer (one god-scope socket of the gateway's own) reads
who is playing and the world's clock for /api/status.

Standard library only, and nothing from asiimov: it runs beside the engine, not inside it."""
import argparse
import asyncio
import base64
import gzip
import hashlib
import hmac
import importlib.util
import json
import os
import re
import secrets
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

PROTOCOL = 3
MAX_UP = 1 << 20          # browser -> upstream message
MAX_DOWN = 64 << 20       # upstream -> browser message (a god backlog or a long tick)
PING_S = 20.0
PONG_TIMEOUT_S = 60.0
HELLO_TIMEOUT_S = 15.0
CONNECT_S = 10.0
HEAD_MAX = 16 << 10       # an HTTP request head
HEAD_S = 10.0
HELLO_MAX = 64 << 10
CHUNK = 1 << 20
CLOSE_WAIT_S = 2.0
VERSION = 1
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_TITLE = "VALLEY"  # a working title until the real one is chosen: the start page reads it from here only
WEB_ART = os.path.join(REPO_ROOT, "client", "web")
GODOT_ART = os.path.join(REPO_ROOT, "client", "godot", "art")
# The only files /art/ serves (the start page's backdrop and the layers of its villager previews), and where from.
ENTRY_ART = {
    "hill_vista.jpg": (WEB_ART, "image/jpeg"),
    "person_base.png": (GODOT_ART, "image/png"),
    "person_skin.png": (GODOT_ART, "image/png"),
    "person_tunic.png": (GODOT_ART, "image/png"),
    "person_hair_0.png": (GODOT_ART, "image/png"),
    "person_hair_1.png": (GODOT_ART, "image/png"),
    "person_hair_2.png": (GODOT_ART, "image/png"),
}
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
LOOPBACK = ("127.0.0.1", "::1", "localhost")
COOKIE = "aw_invite"
COOKIE_AGE = 7 * 24 * 3600

MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".wasm": "application/wasm",
        ".pck": "application/octet-stream", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".ico": "image/x-icon",
        ".json": "application/json", ".webmanifest": "application/manifest+json"}
GZIP_EXT = (".wasm", ".pck")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
TYPE_RE = re.compile(rb'^\{"type":\s*"(\w+)"')
TICK_RE = re.compile(rb'"tick":\s*(\d+)')
HELD_RE = re.compile(rb'"kind":\s*"(possess|release)"')
SLOTS = {72: "noon", 108: "dusk"}  # asiimov.contracts.SLOTS: the ticks of a day a promise falls due at
TICKS_PER_DAY = 144                 # asiimov.sim_base.TICKS_PER_DAY
TALK_KINDS = ("talk", "said", "reply", "voiced")
TALKING_TICKS = 6                   # a talk this recent still reads as "talking with"
STATUS = {101: "Switching Protocols", 200: "OK", 301: "Moved Permanently", 302: "Found", 303: "See Other",
          304: "Not Modified", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
          431: "Request Header Fields Too Large", 503: "Service Unavailable"}


def log(*a):
    print("web_play:", *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------- WebSocket (RFC 6455, both sides)
class WSProtoError(Exception):
    """A peer broke the protocol: `code` is the close code to answer with."""

    def __init__(self, code: int, why: str):
        super().__init__(why)
        self.code = code


class WSHandshakeError(Exception):
    pass


def _mask(data: bytes, key: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return data
    m = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big")


def encode_frame(op: int, payload: bytes, mask: bool) -> bytes:
    """One final frame. A client's (mask=True) carries a fresh mask key, as RFC 6455 requires."""
    n = len(payload)
    mbit = 0x80 if mask else 0
    if n < 126:
        head = struct.pack(">BB", 0x80 | op, mbit | n)
    elif n < 1 << 16:
        head = struct.pack(">BBH", 0x80 | op, mbit | 126, n)
    else:
        head = struct.pack(">BBQ", 0x80 | op, mbit | 127, n)
    if not mask:
        return head + payload
    key = secrets.token_bytes(4)
    return head + key + _mask(payload, key)


def close_payload(code: int, reason: str = "") -> bytes:
    return struct.pack(">H", code) + reason.encode("utf-8")[:123]


def parse_close(p: bytes) -> tuple[int, str]:
    """(code, reason) of a close frame's payload; 1005 (no code) for an empty one."""
    if len(p) < 2:
        return 1005, ""
    return struct.unpack(">H", p[:2])[0], p[2:].decode("utf-8", "replace")


def sendable(code: int) -> int:
    """A close code that may go in a close frame: 1005, 1006 and 1015 are for reporting only."""
    return 1000 if code in (1005, 1006, 1015) or not (1000 <= code <= 4999) else code


async def _call(f, payload):
    if f is not None:
        r = f(payload)
        if asyncio.iscoroutine(r):
            await r


async def read_message(reader, *, masked: bool, max_size: int, on_ping=None, on_pong=None) -> tuple[int, bytes]:
    """The next text message (1, payload) or close (8, payload), reassembled from its fragments. Pings and pongs
    in between go to the callbacks. `masked`: whether the peer must mask (a browser) or must not (a server)."""
    parts, size, opcode = [], 0, None
    while True:
        b1, b2 = await reader.readexactly(2)
        fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
        if b1 & 0x70:
            raise WSProtoError(1002, "reserved bits set")
        if bool(b2 & 0x80) != masked:
            raise WSProtoError(1002, "unmasked client frame" if masked else "masked server frame")
        if n == 126:
            (n,) = struct.unpack(">H", await reader.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack(">Q", await reader.readexactly(8))
        if op >= 8 and (not fin or n > 125):
            raise WSProtoError(1002, "bad control frame")
        if op < 8 and size + n > max_size:
            raise WSProtoError(1009, "message too large")
        key = await reader.readexactly(4) if masked else None
        data = await reader.readexactly(n)
        if key is not None:
            data = _mask(data, key)
        if op == 8:
            if len(data) == 1:
                raise WSProtoError(1002, "bad close payload")
            return 8, data
        if op == 9:
            await _call(on_ping, data)
            continue
        if op == 10:
            await _call(on_pong, data)
            continue
        if op == 2:
            raise WSProtoError(1003, "binary messages are not part of the protocol")
        if op == 1:
            if opcode is not None:
                raise WSProtoError(1002, "new message inside a fragmented one")
            opcode = op
        elif op != 0 or opcode is None:
            raise WSProtoError(1002, f"unexpected opcode {op}")
        parts.append(data)
        size += n
        if fin:
            return 1, parts[0] if len(parts) == 1 else b"".join(parts)


def accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()


def keepalive(sock, idle: int = 30, interval: int = 10, count: int = 3, unacked_ms: int = 60_000) -> None:
    """TCP keepalive on an idle socket and TCP_USER_TIMEOUT on one with unacknowledged data, so a peer that
    vanishes without a FIN (Wi-Fi gone, lid shut) errors the socket within about a minute. A copy of
    asiimov.live.keepalive; options a platform lacks are skipped."""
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
        pass


async def ws_connect(url: str, timeout: float = CONNECT_S, headers: dict | None = None):
    """A client WebSocket to `url` (ws:// or wss://): (reader, writer) once the 101 and its accept key check out."""
    u = urlsplit(url)
    if u.scheme not in ("ws", "wss") or not u.hostname:
        raise WSHandshakeError(f"not a ws:// or wss:// url: {u.scheme}://")
    tls = u.scheme == "wss"
    port = u.port or (443 if tls else 80)
    host = u.hostname
    hosthdr = (f"[{host}]" if ":" in host else host) + ("" if port == (443 if tls else 80) else f":{port}")
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    key = base64.b64encode(secrets.token_bytes(16)).decode()

    async def go():
        reader, writer = await asyncio.open_connection(
            host, port, ssl=ssl.create_default_context() if tls else None, server_hostname=host if tls else None,
            limit=MAX_DOWN + (1 << 20))
        try:
            extra = "".join(f"{k}: {v}\r\n" for k, v in (headers or {}).items())
            writer.write((f"GET {path} HTTP/1.1\r\nHost: {hosthdr}\r\nUser-Agent: asiimov-web-play/1\r\n"
                          f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                          f"Sec-WebSocket-Version: 13\r\n{extra}\r\n").encode("latin-1"))
            await writer.drain()
            head = await reader.readuntil(b"\r\n\r\n")
        except BaseException:
            writer.close()
            raise
        lines = head.decode("latin-1").split("\r\n")
        hdrs = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:] if l)}
        if not lines[0].startswith("HTTP/1.1 101") or hdrs.get("sec-websocket-accept") != accept_key(key):
            writer.close()
            raise WSHandshakeError(lines[0][:80])
        keepalive(writer.get_extra_info("socket"))
        return reader, writer

    return await asyncio.wait_for(go(), timeout)


# ---------------------------------------------------------------------- HTTP
@dataclass
class Request:
    method: str
    path: str
    query: dict
    headers: dict
    raw_query: str = ""


def parse_request(head: bytes) -> Request:
    if len(head) > HEAD_MAX:
        raise ValueError("request head too large")
    lines = head.decode("latin-1").split("\r\n")
    if "\n" in lines[0] or "\r" in lines[0]:
        raise ValueError("bad request line")
    parts = lines[0].split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/"):
        raise ValueError("bad request line")
    method, target = parts[0], parts[1]
    if any(ord(c) < 32 or ord(c) == 127 for c in target):
        raise ValueError("control character in request target")
    path, _, q = target.partition("?")
    headers = {}
    for l in lines[1:]:
        if l:
            k, sep, v = l.partition(":")
            if not sep:
                raise ValueError("bad header")
            headers[k.strip().lower()] = v.strip()
    query = {k: v[0] for k, v in parse_qs(q, keep_blank_values=True).items()}
    return Request(method, unquote(path), query, headers, q)


def static_path(root: str, name: str) -> str | None:
    """The file `name` in `root`, or None: one flat name of a known type that resolves inside root."""
    if not NAME_RE.match(name) or os.path.splitext(name)[1] not in MIME:
        return None
    real_root = os.path.realpath(root)
    real = os.path.realpath(os.path.join(real_root, name))
    try:
        if os.path.commonpath([real_root, real]) != real_root:
            return None
    except ValueError:
        return None
    return real if os.path.isfile(real) else None


def cookies(headers: dict) -> dict:
    out = {}
    for part in headers.get("cookie", "").split(";"):
        k, sep, v = part.strip().partition("=")
        if sep:
            out.setdefault(k, v)
    return out


def origin_key(scheme: str, host: str, port: int | None) -> str:
    host = host.lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    if port is None or port == {"http": 80, "https": 443, "ws": 80, "wss": 443}.get(scheme):
        return host
    return f"{host}:{port}"


def host_key(h: str) -> str:
    """A Host header as origin_key has it: no default port (the scheme isn't known, so neither :80 nor :443)."""
    h = h.strip().lower()
    for p in (":80", ":443"):
        if h.endswith(p) and not h.endswith("]" + p[1:]):
            return h[:-len(p)]
    return h


def safe_url(url: str) -> str:
    """scheme://host[:port]/path of a URL: never its userinfo or query, which may carry a token."""
    u = urlsplit(url)
    host = u.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    return f"{u.scheme}://{host}{f':{u.port}' if u.port else ''}{u.path or '/'}"


# ---------------------------------------------------------------------- who may come in
@dataclass
class Policy:
    allow_god: bool = False
    agent: int | None = None
    invite: str | None = None
    token: str | None = None
    max_sessions: int = 8

    def invite_cookie_value(self) -> str | None:
        if not self.invite:
            return None
        return hashlib.sha256(("asiimov-web-play:" + self.invite).encode("utf-8")).hexdigest()

    def invite_ok(self, headers: dict) -> bool:
        if self.invite is None:
            return True
        got = cookies(headers).get(COOKIE, "")
        return hmac.compare_digest(got.encode("utf-8", "replace"), self.invite_cookie_value().encode())

    def refuse(self, hello: dict, *, invite_ok: bool, inhabitant_busy: bool, open_sessions: int) -> str | None:
        scope = hello.get("scope", "god")
        if self.invite is not None and not invite_ok:
            return "invite_required"
        if open_sessions >= self.max_sessions:
            return "busy"
        if scope != "inhabitant" and not self.allow_god:
            return "god_refused"
        if self.agent is not None and scope == "inhabitant" and hello.get("agent") != self.agent:
            return "agent_locked"
        if scope == "inhabitant" and inhabitant_busy:
            return "body_taken"
        return None

    def rewrite(self, hello: dict) -> bytes:
        h = dict(hello)
        h.pop("token", None)
        if self.token is not None:
            h["token"] = self.token
        return json.dumps(h).encode("utf-8")


def _bump(d: dict, k, n: int = 1):
    if k not in d and len(d) >= 32:
        k = "_other"
    d[k] = d.get(k, 0) + n


# ---------------------------------------------------------------------- one browser's session
class Session:
    count = 0

    def __init__(self, gw: "Gateway", reader, writer, peer: str):
        Session.count += 1
        self.id = Session.count
        self.gw, self.br, self.bw, self.peer = gw, reader, writer, peer
        self.ur = self.uw = None
        self.scope = self.agent = None
        self.state = "hello"
        self.opened = time.time()
        self.last_seen = time.monotonic()
        self.up: dict = {}
        self.down: dict = {}
        self.welcomed = False
        self.last_refusal = None
        self.invite_ok = True
        self.stop_ev = asyncio.Event()
        self.stop_why = (1001, "gateway_stopping")

    def to_dict(self) -> dict:
        return {"id": self.id, "scope": self.scope, "agent": self.agent, "state": self.state,
                "opened": round(self.opened, 3), "welcomed": self.welcomed, "last_refusal": self.last_refusal,
                "up": self.up, "down": self.down}

    def stop(self, code: int = 1001, reason: str = "gateway_stopping"):
        self.stop_why = (code, reason)
        self.stop_ev.set()

    # -- writes
    def _to_browser(self, op: int, payload: bytes):
        if not self.bw.is_closing():
            self.bw.write(encode_frame(op, payload, mask=False))

    def _to_upstream(self, op: int, payload: bytes):
        if self.uw is not None and not self.uw.is_closing():
            self.uw.write(encode_frame(op, payload, mask=True))

    async def _linger(self, reader, writer, wait: float):
        """Give the peer `wait` seconds to answer a close (or hang up), then hang up ourselves."""
        try:
            await writer.drain()
            deadline = time.monotonic() + wait
            while (left := deadline - time.monotonic()) > 0:
                if not await asyncio.wait_for(reader.read(1 << 16), left):
                    break
        except (asyncio.TimeoutError, ConnectionError, OSError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def refuse(self, reason: str, count: bool = True):
        self.state = "refused"
        self.last_refusal = reason
        if count:
            _bump(self.gw.refused, reason)
        self._to_browser(1, json.dumps({"type": "error", "protocol": PROTOCOL, "reason": reason}).encode())
        self._to_browser(8, close_payload(4000, reason))
        await self._linger(self.br, self.bw, 1.0)

    # -- the session
    async def run(self):
        try:
            try:
                op, p = await asyncio.wait_for(
                    read_message(self.br, masked=True, max_size=HELLO_MAX, on_ping=lambda d: self._to_browser(10, d)),
                    HELLO_TIMEOUT_S)
                hello = json.loads(p) if op == 1 else None
            except (asyncio.TimeoutError, WSProtoError, ValueError, RecursionError):
                hello = None
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                self.state = "gone"
                self.bw.close()
                return
            if not isinstance(hello, dict) or hello.get("type") != "hello":
                await self.refuse("bad_hello")
                return
            gw = self.gw
            why = gw.policy.refuse(hello, invite_ok=self.invite_ok,
                                   inhabitant_busy=any(s.scope == "inhabitant" for s in gw.active),
                                   open_sessions=len(gw.active))
            if why:
                await self.refuse(why)
                return
            self.scope = hello.get("scope", "god")
            self.agent = hello.get("agent") if self.scope == "inhabitant" else None
            gw.active.add(self)  # held from here to the upstream's hang-up: a quick rejoin finds the body let go
            gw.total += 1
            try:
                await self._proxy(hello)
            finally:
                gw.active.discard(self)
        finally:
            self.gw.sessions.discard(self)

    async def _proxy(self, hello: dict):
        try:
            self.ur, self.uw = await ws_connect(self.gw.upstream, CONNECT_S)
        except Exception as e:
            log(f"session {self.id}: upstream down ({type(e).__name__})")
            await self.refuse("upstream_down")
            return
        self.state = "open"
        self._to_upstream(1, self.gw.policy.rewrite(hello))  # never logged: it carries the token
        tasks = [asyncio.ensure_future(t) for t in (self._b2u(), self._u2b(), self._ping(), self._stopped())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            try:
                end = next(iter(done)).result()
            except Exception as e:
                log(f"session {self.id}: unexpected relay error ({type(e).__name__}: {e})")
                end = ("browser_error", 1011, "internal_error")
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        self.state = "closing"
        await self._end(*end)
        self.state = "closed"

    async def _end(self, what: str, code: int = 1000, reason: str = ""):
        """Close both sides after `what` ended the session. The upstream always gets a close and a hang-up, so
        asiimov.live releases the body; the browser hears why."""
        to_browser = {"upstream_close": (sendable(code), reason), "upstream_lost": (1011, "upstream_lost"),
                      "browser_error": (code, reason[:100]), "ping_timeout": (1001, "ping_timeout"),
                      "stop": (code, reason), "browser_close": (sendable(code), "")}.get(what)
        if what == "upstream_close":
            self._to_upstream(8, close_payload(sendable(code)))  # answer its close
        elif what != "upstream_lost":
            self._to_upstream(8, close_payload(1000))
        if to_browser is not None:
            self._to_browser(8, close_payload(*to_browser))
        browser_waits = what not in ("browser_close", "browser_gone")
        await asyncio.gather(self._linger(self.ur, self.uw, CLOSE_WAIT_S),
                             self._linger(self.br, self.bw, CLOSE_WAIT_S if browser_waits else 0))

    async def _stopped(self):
        await self.stop_ev.wait()
        return ("stop", *self.stop_why)

    def _touch(self, _=None):
        self.last_seen = time.monotonic()

    async def _b2u(self):
        def ping(d):
            self._touch()
            self._to_browser(10, d)
        while True:
            try:
                op, p = await read_message(self.br, masked=True, max_size=MAX_UP, on_ping=ping, on_pong=self._touch)
            except WSProtoError as e:
                return ("browser_error", e.code, str(e))
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                return ("browser_gone",)
            self._touch()
            if op == 8:
                return ("browser_close", *parse_close(p))
            self._count_down(p)
            try:
                self._to_upstream(1, p)
                await self.uw.drain()
            except (ConnectionError, OSError):
                return ("upstream_lost",)

    async def _u2b(self):
        while True:
            try:
                op, p = await read_message(self.ur, masked=False, max_size=MAX_DOWN,
                                           on_ping=lambda d: self._to_upstream(10, d))
            except WSProtoError as e:
                log(f"session {self.id}: upstream broke the protocol: {e}")
                return ("upstream_lost",)
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                return ("upstream_lost",)
            if op == 8:
                return ("upstream_close", *parse_close(p))
            self._count_up(p)
            try:
                self._to_browser(1, p)
                await self.bw.drain()
            except (ConnectionError, OSError):
                return ("browser_gone",)

    async def _ping(self):
        gw = self.gw
        while True:
            await asyncio.sleep(min(gw.ping_s, gw.pong_timeout_s / 2))
            if time.monotonic() - self.last_seen > gw.pong_timeout_s:
                return ("ping_timeout",)
            now = time.monotonic()
            if now - getattr(self, "_pinged", 0) >= gw.ping_s:
                self._pinged = now
                self._to_browser(9, b"aw")
                self._to_upstream(9, b"aw")

    # -- counters (never the content)
    def _count_down(self, p: bytes):
        m = None
        if len(p) <= HELLO_MAX:
            try:
                m = json.loads(p)
            except (ValueError, RecursionError):
                m = None
        t = m.get("type") if isinstance(m, dict) else None
        t = t if isinstance(t, str) and len(t) <= 32 else "?"
        if t == "intent":
            args = m.get("args") if isinstance(m.get("args"), dict) else {}
            a = args.get("action") if isinstance(args.get("action"), str) else m.get("verb")
            _bump(self.down.setdefault("intent", {}), a[:32] if isinstance(a, str) else "?")
        else:
            _bump(self.down, t)

    def _count_up(self, p: bytes):
        g = TYPE_RE.match(p[:64])
        t = g.group(1).decode() if g else "?"
        if t in ("ack", "error") or (t == "welcome" and len(p) <= MAX_UP):
            try:
                m = json.loads(p)
            except (ValueError, RecursionError):
                m = {}
            if t == "ack":
                _bump(self.up.setdefault("ack", {}), str(m.get("status"))[:32])
                if m.get("status") == "rejected":
                    self.last_refusal = str(m.get("reason"))[:64]
                return
            if t == "error":
                self.last_refusal = str(m.get("reason"))[:64]
                self.gw.last_refusal = self.last_refusal
        if t == "welcome":
            self.welcomed = True
        _bump(self.up, t)


# ---------------------------------------------------------------------- the observer
def _when(due, now: int, tpd: int = TICKS_PER_DAY) -> str:
    """A due tick in the engine's words, relative to `now`."""
    if due is None:
        return "when they next meet"
    d_due, d_now, slot = due // tpd, now // tpd, SLOTS.get(due % tpd, "bedtime")
    if d_due == d_now:
        return f"by {slot} today"
    if d_due == d_now + 1:
        return f"by {slot} tomorrow"
    return f"by {slot} on Day {d_due + 1}"


def _goods(what: dict) -> str:
    parts = [f"{what[k]} {k}" for k in ("food", "coin") if what.get(k)]
    return " and ".join(parts) or "something"


class Observer:
    """One god-scope socket of the gateway's own: who holds a body, the clock, the villagers."""

    def __init__(self, upstream: str, token: str | None, ping_s: float = PING_S):
        self.upstream, self.token, self.ping_s = upstream, token, ping_s
        self.up = False
        self.error = None
        self.engine = None
        self.villagers: list = []
        self.ticks_per_day = None
        self.view_tick = None
        self.paused = None
        self.tps = None
        self.held = None
        self.held_since = None
        self.task = None
        self.writer = None
        # the stakes on the public record (never a mind's words, a breach's why or anyone's traits)
        self.by_id: dict[int, dict] = {}
        self.agents: dict[int, dict] = {}  # id -> {"place", "asleep", "route_to"}
        self.view_known = False
        self.fam: dict[int, dict] = {}     # family id -> {"surname", "home"}
        self.member_of: dict[int, int] = {}
        self.contracts: dict[int, dict] = {}
        self.breaches: dict[int, dict] = {}
        self.fires: list[tuple[int, int]] = []
        self.last_talk: dict[int, tuple[int, int]] = {}
        self.last_deal: dict[int, tuple[int, int]] = {}
        self._seed: tuple[int, dict] | None = None

    def start(self):
        self.task = asyncio.ensure_future(self._loop())

    async def stop(self):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self.writer is not None:
            self.writer.close()

    async def _loop(self):
        backoff = 2.0
        while True:
            try:
                await self._once()
                self.error = "closed"
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.error = type(e).__name__ if not isinstance(e, WSHandshakeError) else f"handshake: {e}"[:80]
            if self.up:
                backoff = 2.0
            self.up = False
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    async def _once(self):
        reader, writer = await ws_connect(self.upstream, CONNECT_S)
        self.writer = writer
        hello = {"type": "hello", "protocol": PROTOCOL, "scope": "god", "since": 0}
        if self.token is not None:
            hello["token"] = self.token
        self.held = self.held_since = None
        writer.write(encode_frame(1, json.dumps(hello).encode(), mask=True))

        async def pinger():
            while True:
                await asyncio.sleep(self.ping_s)
                writer.write(encode_frame(9, b"ob", mask=True))
        pt = asyncio.ensure_future(pinger())
        try:
            while True:
                op, p = await read_message(reader, masked=False, max_size=MAX_DOWN,
                                           on_ping=lambda d: writer.write(encode_frame(10, d, mask=True)))
                if op == 8:
                    code, reason = parse_close(p)
                    self.error = f"closed {code} {reason}"[:80]
                    writer.write(encode_frame(8, close_payload(1000), mask=True))
                    return
                try:
                    self.feed(p)
                except (ValueError, RecursionError, AttributeError, TypeError, KeyError):
                    pass  # a message it can't read: the next one may still say who is playing
        finally:
            pt.cancel()
            writer.close()
            self.writer = None

    def feed(self, p: bytes):
        g = TYPE_RE.match(p[:64])
        t = g.group(1).decode() if g else None
        if t == "welcome":
            m = json.loads(p)
            w = m.get("world") or {}
            pop = w.get("population") or {}
            agents = pop.get("agents") or []
            self.villagers = [{"id": a.get("id"), "name": a.get("name"), "role": a.get("role")} for a in agents]
            self.by_id = {v["id"]: v for v in self.villagers}
            self.ticks_per_day = w.get("ticks_per_day")
            self.engine, self.paused, self.tps = m.get("engine"), m.get("paused"), m.get("tps")
            self.view_tick = m.get("view_tick")
            self.up, self.error = True, None
            self.agents, self.view_known = {}, False
            self.fam = {f["id"]: {"surname": f.get("surname", ""), "home": f.get("home", "")}
                        for f in pop.get("families") or () if isinstance(f, dict) and "id" in f}
            self.member_of = {a["id"]: a["family"] for a in agents if "id" in a and "family" in a}
            self.contracts, self.breaches, self.fires = {}, {}, []
            self.last_talk, self.last_deal = {}, {}
            if self._seed is not None and self._seed[0] == self.view_tick:
                self.agents, self.view_known = dict(self._seed[1]), True
        elif t == "status":
            m = json.loads(p)
            self.paused, self.tps, self.view_tick = m.get("paused"), m.get("tps"), m.get("view_tick", self.view_tick)
        elif t in ("tick", "events"):
            if t == "tick":
                k = TICK_RE.search(p[:256])
                if k:
                    self.view_tick = int(k.group(1)) + 1  # the tick just stepped: the view is now past it
            m = json.loads(p)
            for e in m.get("events") or ():
                if isinstance(e, dict) and e.get("origin") != "mind":
                    try:
                        self._take(e)
                    except (KeyError, TypeError, ValueError, AttributeError):
                        pass
            if t == "tick" and isinstance(m.get("view"), dict):
                self.agents = self._places(m["view"])
                self.view_known = True

    @staticmethod
    def _places(view: dict) -> dict:
        out = {}
        for a in view.get("agents") or ():
            r = a.get("route")
            out[int(a["id"])] = {"place": a.get("place"), "asleep": bool(a.get("asleep", False)),
                                 "route_to": r.get("to") if isinstance(r, dict) else None}
        return out

    def seed(self, view: dict) -> None:
        """Where everyone stood when --launch's warm-up left the world paused: a paused world sends no tick."""
        self._seed = (int(view["tick"]), self._places(view))

    def _take(self, e: dict):
        k, d = e.get("kind"), e.get("data") or {}
        if k == "possess":
            self.held, self.held_since = d.get("agent", e.get("actor")), e.get("tick")
        elif k == "release":
            self.held, self.held_since = None, e.get("tick")
        elif k == "contract":
            self.contracts[e["id"]] = {"parties": list(d.get("parties", [])), "clauses": [
                {"by": c.get("by"), "to": c.get("to"), "kind": c.get("kind"), "what": dict(c.get("what") or {}),
                 "due": c.get("due"), "state": c.get("state", "open")} for c in d.get("clauses", [])]}
        elif k in ("kept", "breach", "missed"):
            rec = self.contracts.get(d.get("contract"))
            i = d.get("clause")
            if rec is None or not isinstance(i, int) or not 0 <= i < len(rec["clauses"]):
                return
            c = rec["clauses"][i]
            if k == "missed":
                c["due"] = d.get("due")
                return
            c["state"] = "done" if k == "kept" else "broken"
            if k == "breach":
                self.breaches[e["id"]] = {"by": e.get("actor"), "to": d.get("to"), "mended": False}
            if not any(x["state"] == "open" for x in rec["clauses"]):
                del self.contracts[d["contract"]]
        elif k == "mended":
            if d.get("breach") in self.breaches:
                self.breaches[d["breach"]]["mended"] = True
        elif k == "fire":
            self.fires.append((int(e["tick"]), d.get("family")))
        elif k in TALK_KINDS:
            a, o = e.get("actor"), d.get("with", d.get("to"))
            if type(a) is int and type(o) is int:
                self.last_talk[a], self.last_talk[o] = (e.get("tick"), o), (e.get("tick"), a)
        elif k == "deal":
            a, o = d.get("from"), d.get("to")
            if d.get("ok") and type(a) is int and type(o) is int:
                self.last_deal[a], self.last_deal[o] = (e.get("tick"), o), (e.get("tick"), a)

    def _place_words(self, aid: int, place) -> str:
        if isinstance(place, str) and place.startswith("home_"):
            fid = self.member_of.get(aid)
            if fid is not None and self.fam.get(fid, {}).get("home") == place:
                return "home"
            for f in self.fam.values():
                if f.get("home") == place and f.get("surname"):
                    return f"the {f['surname']} home"
            return place
        return f"the {place}"

    def situation(self, aid: int, now: int) -> dict:
        """One villager's spot on the public record: where they are, who is near, what they owe and are owed."""
        v = self.by_id.get(aid) or {}
        me = self.agents.get(aid) or {}
        place, asleep = me.get("place"), bool(me.get("asleep"))
        if asleep:
            where = f"Asleep at {self._place_words(aid, place)}"
        elif place is None:
            to = me.get("route_to")
            where = f"Walking to {self._place_words(aid, to)}" if to else "Walking"
        else:
            where = f"Awake at {self._place_words(aid, place)}"
        near_ids = sorted(o for o, a in self.agents.items()
                          if o != aid and place is not None and a.get("place") == place and not a.get("asleep"))
        company = len(near_ids)
        facts, tags = [], []
        day = now // TICKS_PER_DAY

        def nm(x):
            return (self.by_id.get(x) or {}).get("name") or f"villager {x}"
        open_ = [c for rec in self.contracts.values() for c in rec["clauses"] if c["state"] == "open"]
        for c in open_:
            if c["by"] == aid:
                when = _when(c["due"], now)
                facts.append(f"promised to visit {nm(c['to'])} {when}" if c["kind"] == "come"
                             else f"owes {nm(c['to'])} {_goods(c['what'])} {when}")
                tags.append("owes")
        for c in open_:
            if c["to"] == aid and c["by"] != aid:
                when = _when(c["due"], now)
                facts.append(f"{nm(c['by'])} promised to visit them {when}" if c["kind"] == "come"
                             else f"{nm(c['by'])} owes them {_goods(c['what'])} {when}")
                tags.append("owed")
        for b in self.breaches.values():
            if b["mended"]:
                continue
            if b["by"] == aid:
                facts.append(f"broke a promise to {nm(b['to'])}")
                tags.append("broke")
            elif b["to"] == aid:
                facts.append(f"{nm(b['by'])} broke a promise to them")
                tags.append("wronged")
        fid = self.member_of.get(aid)
        burned = [day - ft // TICKS_PER_DAY for ft, f in self.fires if f == fid and fid is not None]
        if any(x in (0, 1) for x in burned):
            facts.append("a fire burned their family's food " + ("today" if 0 in burned else "yesterday"))
            tags.append("fire")
        dl = self.last_deal.get(aid)
        if dl is not None and isinstance(dl[0], int) and dl[0] // TICKS_PER_DAY == day:
            facts.append(f"made a deal with {nm(dl[1])} today")
            tags.append("dealt")
        tk = self.last_talk.get(aid)
        if tk is not None and isinstance(tk[0], int) and now - tk[0] <= TALKING_TICKS:
            facts.append(f"talking with {nm(tk[1])}")
            tags.append("talking")
        facts.append("Nobody else here" if company == 0 else
                     ("1 person nearby" if company == 1 else f"{company} people nearby"))
        if company >= 1:
            tags.append("company")
        facts = facts[:4]
        return {"id": aid, "name": v.get("name"), "role": v.get("role"), "awake": bool(me) and not asleep,
                "place": place, "where": where, "company": company, "near": [nm(o) for o in near_ids[:4]],
                "tags": tags, "facts": facts, "line": " · ".join([where, *facts][:4])}

    def suggested(self, now: int, held: int | None, pinned: int | None,
                  spots: dict[str, dict] | None = None) -> list[dict]:
        """Up to four awake villagers with the most at stake right now (none when the page pins one)."""
        if pinned is not None or not self.view_known:
            return []
        w = {"owes": 4, "owed": 4, "broke": 3, "wronged": 3, "fire": 3, "dealt": 2, "talking": 1}
        scored = []
        for v in self.villagers:
            aid = v["id"]
            if aid == held:
                continue
            s = spots[str(aid)] if (spots is not None and str(aid) in spots) else self.situation(aid, now)
            if not s["awake"]:
                continue
            score = sum(w[t] for t in set(s["tags"]) if t in w) + min(s["company"], 4)
            scored.append((-score, aid, s))
        scored.sort(key=lambda x: (x[0], x[1]))
        return [s for _, _, s in scored[:4]]

    def name(self, aid):
        for v in self.villagers:
            if v["id"] == aid:
                return v["name"]
        return None


# ---------------------------------------------------------------------- the gateway
class Gateway:
    def __init__(self, upstream: str, policy: Policy, build: str | None = None, *, default_agent: int = 29,
                 public_urls=(), observer: bool = True, gzip_on: bool = True, debug_status: bool = False,
                 ping_s: float = PING_S, pong_timeout_s: float = PONG_TIMEOUT_S):
        self.upstream, self.policy, self.build = upstream, policy, build
        self.default_agent = policy.agent if policy.agent is not None else default_agent
        self.public_urls = list(public_urls)
        self.public_origins = set()
        self.public_https_origins = set()
        for u in self.public_urls:
            s = urlsplit(u)
            if s.hostname:
                k = origin_key(s.scheme, s.hostname, s.port)
                self.public_origins.add(k)
                if s.scheme.lower() == "https":
                    self.public_https_origins.add(k)
        self.listen_host = "127.0.0.1"
        self.listen_port = None
        self.max_conns = max(64, policy.max_sessions * 8)
        self.observer = Observer(upstream, policy.token, ping_s) if observer else None
        self.gzip_on, self.debug_status = gzip_on, debug_status
        self.ping_s, self.pong_timeout_s = ping_s, pong_timeout_s
        self.sessions: set[Session] = set()  # every upgraded socket still being served
        self.active: set[Session] = set()    # past the gateway's checks, to its upstream's hang-up
        self.total = 0
        self.refused: dict = {}
        self.last_refusal = None
        self.gz: dict = {}
        self.gz_pending: dict = {}
        self.server = None
        self.conns: set = set()

    async def start(self, host: str = "127.0.0.1", port: int = 8080) -> int:
        self.listen_host = host
        self.server = await asyncio.start_server(self._handle, host, port, limit=1 << 16)
        self.listen_port = self.server.sockets[0].getsockname()[1]
        if self.observer is not None:
            self.observer.start()
        return self.listen_port

    async def stop(self):
        if self.server is not None:
            self.server.close()
        for s in list(self.sessions):
            s.stop(1001, "gateway_stopping")
        hello_phase = [s for s in self.sessions if s.state == "hello"]
        for s in hello_phase:
            s.bw.close()
        deadline = time.monotonic() + CLOSE_WAIT_S + 1
        while self.sessions and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        for s in list(self.sessions):
            s.bw.close()
            if s.uw is not None:
                s.uw.close()
        if self.observer is not None:
            await self.observer.stop()
        for t in list(self.conns):
            t.cancel()

    # -- status
    def status(self, headers: dict) -> dict:
        p = self.policy
        ok = p.invite_ok(headers)
        if p.invite is not None and not ok:
            return {"gateway": {"invite": True, "invite_ok": False}}
        ob = self.observer
        held = ob.held if ob is not None else None
        web = next((s for s in self.active if s.scope == "inhabitant" and s.agent == held), None)
        who = ({str(v["id"]): ob.situation(v["id"], ob.view_tick or 0) for v in ob.villagers}
               if (ob and ob.view_known) else {})
        out = {
            "gateway": {"version": VERSION, "allow_god": p.allow_god, "agent": p.agent,
                        "default_agent": self.default_agent, "invite": p.invite is not None, "invite_ok": ok,
                        "build": self._build_sha()},
            "upstream": {"url": safe_url(self.upstream), "up": ob.up if ob is not None else None,
                         "engine": ob.engine if ob is not None else None,
                         "error": ob.error if ob is not None else None},
            "world": {"view_tick": ob.view_tick if ob else None, "ticks_per_day": ob.ticks_per_day if ob else None,
                      "paused": ob.paused if ob else None, "tps": ob.tps if ob else None,
                      "villagers": ob.villagers if ob else []},
            "occupancy": {"playing": held is not None, "agent": held,
                          "name": ob.name(held) if ob is not None and held is not None else None,
                          "via": None if held is None else ("web" if web is not None else "other"),
                          "since": ob.held_since if held is not None else None},
            "sessions": {"open": len(self.active), "total": self.total, "refused": dict(self.refused)},
            "stakes": {
                "known": bool(ob and ob.view_known),
                "as_of": ob.view_tick if ob else None,
                "suggested": ob.suggested(ob.view_tick or 0, held, p.agent, spots=who) if ob else [],
                "who": who,
            },
        }
        if self.debug_status:
            out["detail"] = [s.to_dict() for s in sorted(self.sessions | self.active, key=lambda s: s.id)]
        return out

    def _build_sha(self):
        if not self.build:
            return None
        try:
            with open(os.path.join(self.build, ".asiimov-build.json")) as f:
                sha = json.load(f).get("git_sha")
            return sha if isinstance(sha, str) else None
        except (OSError, ValueError, AttributeError):
            return None

    # -- HTTP
    async def _handle(self, reader, writer):
        if len(self.conns) >= self.max_conns:
            try:
                await self._respond(writer, 503, {"Content-Type": "text/plain"}, b"too many connections\n")
            except (ConnectionError, OSError):
                pass
            finally:
                writer.close()
            return
        task = asyncio.current_task()
        self.conns.add(task)
        try:
            await self._serve(reader, writer)
        except (ConnectionError, OSError, asyncio.IncompleteReadError):
            pass
        except asyncio.CancelledError:
            pass
        finally:
            self.conns.discard(task)
            writer.close()

    async def _serve(self, reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HEAD_S)
            req = parse_request(head)
        except asyncio.LimitOverrunError:
            await self._respond(writer, 431, body=b"request head too large\n")
            return
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            return
        except ValueError:
            await self._respond(writer, 400, body=b"bad request\n")
            return
        if req.method not in ("GET", "HEAD"):
            await self._respond(writer, 405, {"Allow": "GET, HEAD"}, b"method not allowed\n")
            return
        head_only = req.method == "HEAD"
        path = req.path
        if path == "/":
            await self._start_page(writer, req, head_only)
        elif path == "/play":
            await self._respond(writer, 301, {"Location": "/play/" + (f"?{req.raw_query}" if req.raw_query else "")},
                                head_only=head_only)
        elif path == "/play/":
            if "inhabit" not in req.query and "live" not in req.query:
                await self._respond(writer, 302, {"Location": "/"}, head_only=head_only)
            else:
                await self._static(writer, req, "index.html", head_only)
        elif path.startswith("/play/"):
            await self._static(writer, req, path[len("/play/"):], head_only)
        elif path == "/ws" and req.method == "GET":
            await self._ws(reader, writer, req)
        elif path == "/api/status":
            body = json.dumps(self.status(req.headers)).encode()
            await self._respond(writer, 200, {"Content-Type": "application/json", "Cache-Control": "no-store"},
                                body, head_only)
        elif path.startswith("/art/"):
            await self._art(writer, req, path[5:], head_only)
        elif path == "/healthz":
            await self._respond(writer, 200, {"Content-Type": "text/plain"}, b"ok", head_only)
        else:
            await self._respond(writer, 404, {"Content-Type": "text/plain"}, b"not found\n", head_only)

    async def _respond(self, writer, status: int, headers: dict | None = None, body: bytes = b"",
                       head_only: bool = False, length: int | None = None):
        h = {"Connection": "close", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
             "X-Frame-Options": "DENY", **(headers or {})}
        if status != 304:
            h.setdefault("Content-Length", str(len(body) if length is None else length))
        head = f"HTTP/1.1 {status} {STATUS.get(status, 'Status')}\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items())
        writer.write((head + "\r\n").encode("latin-1"))
        if body and not head_only and status != 304:
            writer.write(body)
        await writer.drain()

    async def _start_page(self, writer, req: Request, head_only: bool):
        p = self.policy
        bad = False
        if "invite" in req.query and p.invite is not None:
            got = req.query["invite"].strip()
            if hmac.compare_digest(got.encode("utf-8", "replace"), p.invite.encode()):
                req_host = host_key(req.headers.get("x-forwarded-host", "").split(",")[0]
                                    or req.headers.get("host", ""))
                secure = (req.headers.get("x-forwarded-proto", "").lower() == "https"
                          or req_host in self.public_https_origins)
                cookie = (f"{COOKIE}={p.invite_cookie_value()}; HttpOnly; SameSite=Lax; Path=/; Max-Age={COOKIE_AGE}"
                          + ("; Secure" if secure else ""))
                await self._respond(writer, 303, {"Location": "/", "Set-Cookie": cookie, "Cache-Control": "no-store"},
                                    head_only=head_only)
                return
            bad = True
        nonce = secrets.token_urlsafe(16)
        vista = "vista" if os.path.isfile(os.path.join(WEB_ART, "hill_vista.jpg")) else ""
        body = START_PAGE.replace("{{NONCE}}", nonce).replace("{{GAME_TITLE}}", GAME_TITLE).replace(
            "{{VISTA}}", vista).replace(
            "{{BAD}}", '<p class="bad">That invite code is not valid.</p>' if bad else "").encode()
        csp = f"default-src 'self'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'"
        await self._respond(writer, 403 if bad else 200,
                            {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                             "Content-Security-Policy": csp}, body, head_only)

    async def _art(self, writer, req: Request, name: str, head_only: bool):
        """The start page's own art: only the names in ENTRY_ART, from the repo, with or without a --build."""
        entry = ENTRY_ART.get(name)
        path = static_path(entry[0], name) if entry else None
        if path is None:
            await self._respond(writer, 404, {"Content-Type": "text/plain"}, b"not found\n", head_only)
            return
        st = os.stat(path)
        etag = f'"{st.st_size}-{st.st_mtime_ns}"'
        h = {"Content-Type": entry[1], "Cache-Control": "no-cache", "ETag": etag}
        if req.headers.get("if-none-match") == etag:
            await self._respond(writer, 304, h, head_only=True)
            return
        await self._respond(writer, 200, h, head_only=True, length=st.st_size)
        if not head_only:
            with open(path, "rb") as f:
                while chunk := f.read(CHUNK):
                    writer.write(chunk)
                    await writer.drain()

    async def _static(self, writer, req: Request, name: str, head_only: bool):
        if not self.build or not os.path.isdir(self.build):
            await self._respond(writer, 503, {"Content-Type": "text/plain"},
                                b"no web build here: export the Godot client to --build (see client/godot/README.md)\n",
                                head_only)
            return
        path = static_path(self.build, name)
        if path is None:
            await self._respond(writer, 404, {"Content-Type": "text/plain"}, b"not found\n", head_only)
            return
        st = os.stat(path)
        etag = f'"{st.st_size}-{st.st_mtime_ns}"'
        ext = os.path.splitext(name)[1]
        h = {"Content-Type": MIME[ext], "Cache-Control": "no-cache", "ETag": etag}
        if ext in GZIP_EXT and self.gzip_on:
            h["Vary"] = "Accept-Encoding"
        if req.headers.get("if-none-match") == etag:
            await self._respond(writer, 304, h, head_only=True)
            return
        if ext in GZIP_EXT and self.gzip_on and "gzip" in req.headers.get("accept-encoding", "").lower():
            data = await self._gzipped(name, etag, path)
            h["Content-Encoding"] = "gzip"
            await self._respond(writer, 200, h, head_only=True, length=len(data))
            if not head_only:
                for i in range(0, len(data), CHUNK):
                    writer.write(data[i:i + CHUNK])
                    await writer.drain()
            return
        await self._respond(writer, 200, h, head_only=True, length=st.st_size)
        if not head_only:
            with open(path, "rb") as f:
                while chunk := f.read(CHUNK):
                    writer.write(chunk)
                    await writer.drain()

    async def _gzipped(self, name: str, etag: str, path: str) -> bytes:
        key = (name, etag)
        if key in self.gz:
            return self.gz[key]
        fut = self.gz_pending.get(key)
        if fut is None:
            def work():
                with open(path, "rb") as f:
                    return gzip.compress(f.read(), 6)
            fut = self.gz_pending[key] = asyncio.ensure_future(asyncio.to_thread(work))
        try:
            data = await asyncio.shield(fut)
        finally:
            self.gz_pending.pop(key, None)
        for k in [k for k in self.gz if k[0] == name]:  # an older build of the same file
            del self.gz[k]
        self.gz[key] = data
        return data

    # -- WebSocket
    def _origin_ok(self, headers: dict) -> bool:
        origin = headers.get("origin")
        if origin is None:
            return True
        o = urlsplit(origin)
        try:
            if not o.hostname:
                return False
            got = origin_key(o.scheme, o.hostname, o.port)
        except ValueError:
            return False
        allowed = set(self.public_origins)
        if self.listen_host in LOOPBACK:
            # Bound to loopback: allow only known loopback names on this port plus configured --public-url origins,
            # never an arbitrary Host header (prevents DNS rebinding).
            for lb in LOOPBACK:
                if self.listen_port is not None:
                    allowed.add(origin_key("http", lb, self.listen_port))
                    allowed.add(origin_key("https", lb, self.listen_port))
                else:
                    allowed.add(origin_key("http", lb, None))
        elif self.listen_host in ("0.0.0.0", "::", ""):
            if headers.get("host"):
                allowed.add(host_key(headers["host"]))
            if headers.get("x-forwarded-host"):
                allowed.add(host_key(headers["x-forwarded-host"].split(",")[0]))
        else:
            if self.listen_port is not None:
                allowed.add(origin_key("http", self.listen_host, self.listen_port))
                allowed.add(origin_key("https", self.listen_host, self.listen_port))
            else:
                allowed.add(origin_key("http", self.listen_host, None))
        return got in allowed

    async def _ws(self, reader, writer, req: Request):
        h = req.headers
        if "websocket" not in h.get("upgrade", "").lower() or "upgrade" not in h.get("connection", "").lower() \
                or h.get("sec-websocket-version") != "13" or not h.get("sec-websocket-key"):
            await self._respond(writer, 400, {"Content-Type": "text/plain"}, b"expected a WebSocket upgrade\n")
            return
        if not self._origin_ok(h):
            await self._respond(writer, 403, {"Content-Type": "text/plain"}, b"origin not allowed\n")
            return
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {accept_key(h['sec-websocket-key'])}\r\n\r\n").encode("latin-1"))
        await writer.drain()
        keepalive(writer.get_extra_info("socket"))
        s = Session(self, reader, writer, str(writer.get_extra_info("peername")))
        s.invite_ok = self.policy.invite_ok(h)
        self.sessions.add(s)
        await s.run()


# ---------------------------------------------------------------------- the start page
START_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{GAME_TITLE}}</title>
<style nonce="{{NONCE}}">
:root{color-scheme:light;--ink:#3b2716;--dim:#7a5a3c;--oak:#5c381c;--oak2:#7a4c27;--oak3:#3f2511;--cream:#e8d5a8;--parch:#fdf6e3;--parch2:#f5e6c3;
--gold:#e9b44c;--leaf:#5f8f3a;--leaf2:#4a7430;--leaf3:#36561f;--ok:#4f9a3a;--warn:#b7791f;--bad:#b83a2e}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{background:#f3dfa9;color:var(--ink);font:16px/1.5 "Trebuchet MS","Gill Sans","Segoe UI",system-ui,sans-serif;overflow-x:hidden}
.hero{position:fixed;inset:0;z-index:0;
background:
 radial-gradient(ellipse 60% 22% at 50% 30%,rgba(255,244,214,.9),transparent 70%),
 radial-gradient(ellipse 70% 30% at 15% 92%,#6f9a3f 0 60%,transparent 61%),
 radial-gradient(ellipse 80% 34% at 85% 96%,#5c8a36 0 60%,transparent 61%),
 radial-gradient(ellipse 90% 30% at 50% 78%,#9cbf63 0 58%,transparent 59%),
 radial-gradient(ellipse 70% 26% at 30% 66%,#8fae7c 0 55%,transparent 56%),
 radial-gradient(ellipse 70% 24% at 75% 64%,#9db88a 0 55%,transparent 56%),
 linear-gradient(180deg,#a9cde0 0%,#f6e2ae 38%,#f8d08a 56%,#c9d38f 70%,#7ea24c 100%)}
body.vista .hero{background:
 linear-gradient(180deg,rgba(255,238,200,.72) 0%,rgba(255,236,196,.32) 20%,rgba(255,232,190,0) 36%,rgba(50,30,12,0) 70%,rgba(50,30,12,.32) 100%),
 url("/art/hill_vista.jpg") center 62%/cover no-repeat,#f3dfa9}
main{position:relative;z-index:1;display:flex;flex-direction:column;align-items:center;min-height:100vh;min-height:100dvh;
max-width:1120px;margin:0 auto;padding:22px 16px 18px}
.lockup{text-align:center;max-width:760px}
h1{margin:0;padding-left:.1em;font:900 clamp(50px,8vw,88px)/1 Georgia,"Palatino Linotype","Book Antiqua",serif;letter-spacing:.1em;color:#fff1cc;
text-shadow:0 3px 0 var(--oak),3px 0 0 var(--oak),-3px 0 0 var(--oak),0 -3px 0 var(--oak),
 2px 2px 0 var(--oak),-2px 2px 0 var(--oak),2px -2px 0 var(--oak),-2px -2px 0 var(--oak),0 8px 0 var(--oak3),0 0 28px rgba(255,200,96,.75),0 12px 22px rgba(60,30,10,.3)}
.badge{display:inline-block;margin:10px 0 0;color:var(--oak2);font:700 11px/1 Georgia,serif;letter-spacing:.32em;text-transform:uppercase;
text-shadow:0 0 10px rgba(255,240,205,.95)}
.badge::before,.badge::after{content:"";display:inline-block;width:22px;height:1px;margin:0 10px;vertical-align:middle;background:var(--oak2);opacity:.6}
.story{margin:8px auto 0;max-width:720px;font:italic 17px/1.5 Georgia,"Palatino Linotype",serif;color:#3a2412;
text-shadow:0 1px 0 rgba(255,246,220,.9),0 0 12px rgba(255,240,205,.95),0 0 24px rgba(255,236,196,.8)}
.vale{flex:1 0 clamp(64px,12vh,300px)}
.dock{position:relative;width:100%;max-width:680px;background:linear-gradient(180deg,var(--parch),var(--parch2));border:4px solid var(--oak);border-radius:12px;
box-shadow:inset 0 0 0 3px var(--cream),inset 0 0 0 4px rgba(92,56,28,.35),inset 0 2px 10px rgba(122,76,39,.18),
 0 0 0 2px #9a6a3a,0 6px 0 var(--oak3),0 18px 36px rgba(40,22,8,.42)}
.dock.locked{max-width:460px}
.dock::before,.dock::after{content:"";position:absolute;z-index:2;top:-11px;width:14px;height:14px;border-radius:50%;
background:radial-gradient(circle at 35% 35%,#f1d9a8,#b8873f 45%,#5c381c 80%);box-shadow:0 1px 0 rgba(0,0,0,.35)}
.dock::before{left:18px}.dock::after{right:18px}
.dock h2{margin:0;font:700 19px/1.25 Georgia,serif;color:var(--oak)}
.dock .bad{margin:0;padding:12px 20px 0;text-align:center}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.dot{width:11px;height:11px;border-radius:50%;background:#b9a283;display:inline-block;box-shadow:0 0 0 2px rgba(255,240,205,.75)}
.dot.on{background:#7fd05a}.dot.off{background:#e0614f}
.dim{color:var(--dim)}.bad{color:var(--bad);font-weight:700}.warn{color:var(--warn);font-weight:600}
.ribbon{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:2px 14px;margin:0;padding:8px 22px 7px;
background:linear-gradient(180deg,var(--oak2),var(--oak));color:#fbefd2;border-bottom:3px solid var(--cream);border-radius:7px 7px 0 0;
font-size:14px;text-shadow:0 1px 0 rgba(32,18,8,.5)}
.status{display:inline-flex;gap:8px;align-items:center}
#clock{font:700 14px/1.3 Georgia,serif;color:#f6d98e;letter-spacing:.02em}
#occ{flex:1 0 100%;margin:0;color:var(--cream);font-size:13px;line-height:1.35}
#occ:empty{display:none}
select,input{background:#fffaf0;color:var(--ink);border:2px solid var(--oak2);border-radius:8px;padding:8px 10px;font:inherit;min-width:0;max-width:100%;
box-shadow:inset 0 2px 3px rgba(92,56,28,.15)}
button{background:linear-gradient(180deg,#8cbb55,var(--leaf2));color:#fffbe8;border:2px solid var(--leaf3);border-radius:10px;padding:10px 22px;
font:700 17px/1.2 Georgia,serif;letter-spacing:.02em;cursor:pointer;box-shadow:inset 0 1px 0 rgba(255,255,255,.35),0 3px 0 var(--leaf3);text-shadow:0 1px 0 rgba(0,0,0,.25)}
button:hover:not(:disabled){filter:brightness(1.06)}button:active:not(:disabled){transform:translateY(2px);box-shadow:0 1px 0 var(--leaf3)}
button:disabled{background:#d9c9a8;border-color:#b39c78;color:#8a7458;cursor:not-allowed;box-shadow:none;text-shadow:none}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid var(--gold);outline-offset:2px}
.gate{padding:18px 22px 20px;text-align:center}
.gate p{margin:2px 0 12px;font:italic 15px/1.4 Georgia,serif}
.gate form{flex-wrap:nowrap}.gate input{flex:1 1 auto;width:100%}.gate button{flex:0 0 auto;padding:9px 16px;font-size:16px}
.spotbox{padding:12px 20px 2px}
.spotbox h2{display:inline;margin-right:8px}
#spotnote{display:inline;margin:0;font-size:13px}
#spots{margin-top:8px}
#spots{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;max-height:236px;overflow-y:auto;padding:2px 2px 4px}
button.spot{display:flex;gap:10px;align-items:center;width:100%;min-width:0;text-align:left;background:#fffaf0;color:var(--ink);border:2px solid #c9a77c;
box-shadow:0 3px 0 #c9a77c;border-radius:10px;font-family:inherit;font-weight:400;font-size:14px;line-height:1.3;letter-spacing:0;padding:8px 10px;text-shadow:none}
button.spot:hover{border-color:var(--oak2);background:#fff6e2}
button.spot.active{border-color:var(--leaf);background:#f6fbe9;box-shadow:0 3px 0 var(--leaf2),0 0 0 3px rgba(127,176,74,.35)}
.spot canvas{flex:0 0 44px;width:44px;height:44px;image-rendering:pixelated;image-rendering:crisp-edges;background:radial-gradient(circle at 50% 70%,#e7efc8,#c9dca0);
border:2px solid #c9a77c;border-radius:8px}
.spot .who{display:block;min-width:0;overflow-wrap:anywhere}.spot strong{display:inline;font:700 15px/1.2 Georgia,serif;color:var(--oak)}
.spot em{display:inline-block;margin-left:6px;padding:0 6px;border-radius:999px;background:#e5efd2;color:var(--leaf3);font:700 10px/16px "Trebuchet MS",sans-serif;
letter-spacing:.08em;text-transform:uppercase;vertical-align:2px}
.spot span span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;margin-top:2px;color:var(--dim);font-size:13px}
.play{padding:10px 20px 12px}
#situation{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;margin:0 0 10px;padding:5px 10px;border-left:4px solid var(--gold);
background:rgba(255,246,222,.85);border-radius:0 8px 8px 0;font-size:13.5px;line-height:1.4}
#situation:empty{display:none}#situation p{display:inline;margin:0}#situation p+p::before{content:" · "}
#wholabel{display:block;margin:0 0 4px;font:italic 14px/1.3 Georgia,serif;color:var(--dim)}
.bar{display:flex;gap:10px;align-items:center}
.bar select,.bar input{flex:1 1 auto;width:100%}
#pinned{flex:1 1 auto;font:700 17px/1.3 Georgia,serif;color:var(--oak)}
#enter{flex:0 0 auto;font-size:19px;padding:11px 26px;background:linear-gradient(180deg,#93c35a,#5d8f36 55%,var(--leaf2));
box-shadow:inset 0 1px 0 rgba(255,255,255,.4),0 4px 0 var(--leaf3),0 6px 12px rgba(54,86,31,.3)}
#enter::before{content:"\\2766";display:inline-block;margin-right:8px;font-size:15px;color:#e6f3c6;vertical-align:1px}
#enter:disabled::before{color:#a58f6e}
.fine{margin:8px 0 0;font-size:12.5px;line-height:1.4;color:var(--dim)}
#why{color:var(--warn);font-weight:700}#why:not(:empty)::after{content:" "}
#mobile{margin:6px 0 0;font-size:13px}
.controls-drawer{position:absolute;top:14px;right:14px;z-index:5;max-width:calc(100vw - 28px)}
.controls-drawer summary{display:block;width:max-content;margin-left:auto;list-style:none;cursor:pointer;padding:6px 14px 6px 8px;border-radius:999px;
background:linear-gradient(180deg,var(--oak2),var(--oak));border:2px solid var(--cream);color:#fbefd2;font:700 14px/20px Georgia,serif;letter-spacing:.04em;
box-shadow:0 0 0 2px var(--oak3),0 4px 10px rgba(40,22,8,.35);text-shadow:0 1px 0 rgba(32,18,8,.5)}
.controls-drawer summary::-webkit-details-marker{display:none}
.controls-drawer summary::before{content:"?";display:inline-block;width:20px;height:20px;margin-right:7px;border-radius:50%;background:var(--cream);color:var(--oak);
text-align:center;font:900 13px/20px Georgia,serif;text-shadow:none}
.controls-drawer[open] summary{background:linear-gradient(180deg,#8a5a30,var(--oak2))}
.keys{width:min(360px,calc(100vw - 28px));margin-top:8px;padding:12px 16px 14px;background:linear-gradient(180deg,var(--parch),var(--parch2));
border:3px solid var(--oak);border-radius:10px;box-shadow:inset 0 0 0 2px var(--cream),0 0 0 2px #9a6a3a,0 12px 28px rgba(40,22,8,.4);font-size:14px}
.keys h2{margin:0 0 6px;font:700 17px/1.25 Georgia,serif;color:var(--oak)}
kbd{display:inline-block;min-width:24px;text-align:center;background:#fffaf0;border:2px solid var(--oak2);border-bottom-width:4px;border-radius:6px;
padding:0 6px;font:700 13px/20px ui-monospace,Menlo,monospace;color:var(--oak)}
table{border-collapse:collapse;width:100%}td{padding:3px 10px 3px 0;vertical-align:middle}td:first-child{white-space:nowrap}
.more{margin:8px 0 0;font-size:12.5px}
.hidden{display:none!important}
@media (max-width:620px){main{padding-top:64px}.story{font-size:15.5px}.story br{display:none}.spotbox h2,#spotnote{display:block}
#spots{grid-template-columns:minmax(0,1fr);max-height:none}
.vale{flex-basis:clamp(60px,14vh,200px)}}
@media (max-width:420px){.gate{padding:16px 14px 18px}.gate form{flex-wrap:wrap}.gate button{width:100%}.spotbox,.play{padding-left:14px;padding-right:14px}
.ribbon{padding:8px 14px 7px}.bar{flex-wrap:wrap}#enter{width:100%}td:first-child{white-space:normal}}
@media (prefers-reduced-motion:no-preference){button{transition:filter .15s,transform .05s}}
</style></head><body class="{{VISTA}}"><div class="hero" aria-hidden="true"></div>
<details class="controls-drawer"><summary>Controls</summary><div class="keys"><h2>How to get around</h2><table>
<tr><td><kbd>Enter</kbd></td><td><strong>talk</strong>: the main way to act</td></tr>
<tr><td><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> / arrows / click</td><td>walk</td></tr>
<tr><td><kbd>E</kbd></td><td>use or take what is near</td></tr>
<tr><td><kbd>M</kbd></td><td>map</td></tr>
<tr><td><kbd>J</kbd></td><td>journal</td></tr>
<tr><td><kbd>H</kbd></td><td>show or hide the arrival card</td></tr>
<tr><td><kbd>Esc</kbd></td><td>menu, close a box</td></tr>
</table>
<p class="more dim"><kbd>1</kbd>–<kbd>9</kbd> pick a choice · <kbd>Y</kbd>/<kbd>N</kbd> answer · <kbd>R</kbd> rejoin · wheel zooms · <kbd>F11</kbd> full screen</p>
</div></details>
<main>
<header class="lockup"><h1>{{GAME_TITLE}}</h1><span class="badge">working title</span>
<p class="story">Down in the valley, twenty-five neighbours keep count of every favour, debt and rumour.<br>
Step into one villager's boots for a day. Every promise you make stays on the books.</p></header>
<div class="vale" aria-hidden="true"></div>
<div class="dock" id="dock">{{BAD}}
<section class="gate" id="invitebox"><h2>Speak the valley word</h2>
<p class="dim">An invitation opens the valley gate: open the link you were given, or write its code here.</p>
<form method="get" action="/" class="row"><input name="invite" autocomplete="off" placeholder="invite code" aria-label="invite code"><button type="submit">Open the gate</button></form></section>
<div class="ribbon" id="worldbox"><span class="status"><span class="dot" id="dot"></span><strong id="live">Checking the village…</strong></span>
<span id="clock"></span><p id="occ"></p></div>
<section class="spotbox hidden" id="spotbox"><h2>Who will you be today?</h2><p class="dim" id="spotnote"></p><div id="spots"></div></section>
<section class="play" id="playbox"><div id="situation" class="dim"></div>
<label for="who" id="wholabel">Or step into anyone in the valley</label>
<div class="bar" id="pick"><select id="who" class="hidden"></select><input id="whonum" class="hidden" type="number" min="0" step="1" aria-label="villager number">
<strong id="pinned" class="hidden"></strong><button id="enter" disabled>Enter Village</button></div>
<p class="fine"><span id="why"></span>Closing the tab releases your villager to live on by themselves.</p>
<p class="warn hidden" id="mobile">This needs a keyboard: on a phone or tablet it will not play well.</p></section>
</div>
</main>
<script nonce="{{NONCE}}">
"use strict";
const $ = (id) => document.getElementById(id);
const show = (el, on) => el.classList.toggle("hidden", !on);
let filled = false;
let state = null;
if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) show($("mobile"), true);
// A villager's looks, as the client draws them (art.gd): one integer hash of the id, frozen.
const ROLE_TINT = { farmer: "#8cc759", guard: "#668ce6", trader: "#b880d9", crafter: "#f29e4d", child: "#fad966", elder: "#bfbfcc", healer: "#73d9cc" };
const SKIN = ["#f7cda8", "#e8b892", "#c6926c", "#96684c"];
const HAIR = ["#4a322a", "#28222c", "#965430", "#e2ba60", "#704a34"];
const HAIR_OLD = "#c8c8d0";
function look(id) {
  const h = Math.imul(id * 7919 + 101, -1640531535) >>> 0;
  return { skin: h % 4, style: (h >>> 8) % 3, hair: (h >>> 16) % 5 };
}
const layers = {};
function layer(name) {
  if (!layers[name]) {
    layers[name] = new Promise((done) => {
      const img = new Image();
      img.onload = () => done(img);
      img.onerror = () => done(null);
      img.src = "/art/" + name + ".png";
    });
  }
  return layers[name];
}
function tinted(img, color) {
  const c = document.createElement("canvas");
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  const x = c.getContext("2d");
  x.imageSmoothingEnabled = false;
  x.drawImage(img, 0, 0);
  x.globalCompositeOperation = "multiply";
  x.fillStyle = color;
  x.fillRect(0, 0, c.width, c.height);
  x.globalCompositeOperation = "destination-in";
  x.drawImage(img, 0, 0);
  return c;
}
async function portrait(canvas, id, role) {
  try {
    const k = look(id);
    const parts = await Promise.all([layer("person_skin"), layer("person_tunic"), layer("person_hair_" + k.style), layer("person_base")]);
    if (parts.some((p) => !p)) return;
    const [skin, tunic, hair, base] = parts;
    const x = canvas.getContext("2d");
    x.imageSmoothingEnabled = false;
    x.clearRect(0, 0, canvas.width, canvas.height);
    const draw = (src) => x.drawImage(src, 0, 0, canvas.width, canvas.height);
    draw(tinted(skin, SKIN[k.skin]));
    draw(tinted(tunic, ROLE_TINT[role] || "#e6e6e6"));
    draw(tinted(hair, role === "elder" ? HAIR_OLD : HAIR[k.hair]));
    draw(base);
  } catch (e) {
    // no preview, the card still works
  }
}
function chosen() {
  const g = state && state.gateway;
  if (!g) return null;
  if (g.agent !== null && g.agent !== undefined) return g.agent;
  if (!$("who").classList.contains("hidden")) return parseInt($("who").value, 10);
  const n = parseInt($("whonum").value, 10);
  return Number.isInteger(n) && n >= 0 ? n : null;
}
function clock(w) {
  if (w.view_tick === null || w.view_tick === undefined || !w.ticks_per_day) return "";
  const day = Math.floor(w.view_tick / w.ticks_per_day) + 1;
  const mins = Math.floor((w.view_tick % w.ticks_per_day) * 1440 / w.ticks_per_day);
  const hh = String(Math.floor(mins / 60)).padStart(2, "0"), mm = String(mins % 60).padStart(2, "0");
  return "Day " + day + ", " + hh + ":" + mm + (w.paused ? " · paused" : (w.tps ? " · " + w.tps + " ticks/s" : ""));
}
function render(s) {
  state = s;
  const g = s.gateway || {};
  const needInvite = !!g.invite && !g.invite_ok;
  show($("invitebox"), needInvite);
  $("dock").classList.toggle("locked", needInvite);
  show($("worldbox"), !needInvite);
  show($("playbox"), !needInvite);
  if (needInvite) { show($("spotbox"), false); $("enter").disabled = true; return; }
  const up = s.upstream || {}, w = s.world || {}, occ = s.occupancy || {};
  const live = up.up !== false;
  $("dot").className = "dot " + (up.up === true ? "on" : (up.up === false ? "off" : ""));
  $("live").textContent = up.up === true ? "The village is live" : (up.up === false ? "The village is offline" : "Village status unknown");
  $("clock").textContent = clock(w);
  if (occ.playing) {
    $("occ").textContent = "Someone is playing " + (occ.name || ("villager " + occ.agent)) + " right now. One player at a time: please wait until they leave.";
  } else {
    $("occ").textContent = live ? "Free: nobody is playing right now." : "";
  }
  const vs = Array.isArray(w.villagers) ? w.villagers : [];
  if (g.agent !== null && g.agent !== undefined) {
    const v = vs.find((x) => x.id === g.agent);
    $("wholabel").textContent = "You play";
    $("pinned").textContent = v ? v.name + " (" + v.role + ")" : "villager " + g.agent;
    show($("pinned"), true); show($("who"), false); show($("whonum"), false);
  } else if (vs.length) {
    if (!filled) {
      const sel = $("who");
      sel.textContent = "";
      for (const v of vs) {
        const o = document.createElement("option");
        o.value = String(v.id);
        o.textContent = v.name + " (" + v.role + ")";
        sel.appendChild(o);
      }
      if (vs.some((x) => x.id === g.default_agent)) sel.value = String(g.default_agent);
      filled = true;
    }
    show($("who"), true); show($("whonum"), false); show($("pinned"), false);
  } else {
    if ($("whonum").value === "") $("whonum").value = String(g.default_agent ?? 0);
    show($("whonum"), true); show($("who"), false); show($("pinned"), false);
  }
  spotlight(s, g);
  let why = "";
  if (!live) why = "The village is offline.";
  else if (occ.playing) why = "Someone else is playing.";
  else if (chosen() === null) why = "Pick a villager.";
  $("enter").disabled = why !== "";
  $("why").textContent = why;
}
function situate(s, id) {
  const box = $("situation");
  box.textContent = "";
  const k = (s && s.stakes) || {};
  if (!k.known) { box.textContent = "Where people are shows once the village moves."; return; }
  const who = (k.who || {})[String(id)];
  if (!who) return;
  const lines = [who.where];
  if (Array.isArray(who.near) && who.near.length) lines.push("Near: " + who.near.join(", "));
  for (const f of who.facts || []) lines.push(f);
  for (const t of lines) {
    const p = document.createElement("p");
    p.textContent = t;
    box.appendChild(p);
  }
}
let spotKey = null;
function mark(id) {
  for (const b of $("spots").children) b.classList.toggle("active", b.dataset.id === String(id));
}
function spotlight(s, g) {
  const k = s.stakes || {};
  const pinned = g.agent !== null && g.agent !== undefined;
  const sug = Array.isArray(k.suggested) ? k.suggested : [];
  show($("spotbox"), !pinned && !!k.known && sug.length > 0);
  if (pinned) { situate(s, g.agent); return; }
  if (!k.known) { situate(s, null); return; }
  const key = JSON.stringify(sug.map((x) => [x.id, x.line]));
  if (key !== spotKey) {
    spotKey = key;
    const box = $("spots");
    box.textContent = "";
    $("spotnote").textContent = "These neighbours have something going on right now.";
    for (const x of sug) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "spot";
      b.dataset.id = String(x.id);
      b.setAttribute("aria-label", "Play as " + x.name);
      const c = document.createElement("canvas");
      c.width = 48; c.height = 48;
      c.setAttribute("aria-hidden", "true");
      portrait(c, x.id, x.role);
      const t = document.createElement("span");
      t.className = "who";
      const n = document.createElement("strong");
      n.textContent = x.name;
      t.appendChild(n);
      if (x.role) {
        const r = document.createElement("em");
        r.textContent = x.role;
        t.appendChild(r);
      }
      const l = document.createElement("span");
      l.textContent = x.line;
      t.appendChild(l);
      b.appendChild(c);
      b.appendChild(t);
      b.addEventListener("click", () => {
        const sel = $("who");
        if (!sel.classList.contains("hidden")) sel.value = String(x.id);
        else $("whonum").value = String(x.id);
        mark(x.id);
        if (state) render(state);
      });
      box.appendChild(b);
    }
  }
  const id = chosen();
  mark(id);
  situate(s, id);
}
async function poll() {
  try {
    const r = await fetch("/api/status", { cache: "no-store" });
    render(await r.json());
  } catch (e) {
    render({ gateway: (state && state.gateway) || {}, upstream: { up: false }, world: {}, occupancy: {} });
  }
}
$("enter").addEventListener("click", () => {
  const id = chosen();
  if (id === null || $("enter").disabled) return;
  location.href = "/play/?inhabit=" + encodeURIComponent(String(id));
});
$("whonum").addEventListener("input", () => state && render(state));
$("who").addEventListener("change", () => state && render(state));
poll();
setInterval(poll, 3000);
</script></body></html>
"""


# ---------------------------------------------------------------------- --launch
def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def tail(path: str, n: int = 30) -> str:
    try:
        with open(path, "rb") as f:
            return b"\n".join(f.read().splitlines()[-n:]).decode("utf-8", "replace")
    except OSError:
        return ""


class Launcher:
    """asiimov.live as a child on a free loopback port, with a token of its own the gateway puts in each hello.
    The token reaches the child as ASIIMOV_LIVE_TOKEN in its environment, never on its command line (ps).

    A new world with `native` (any mind but the model's) is stepped by asiimov.live itself to start_tick - 1
    before it serves (--start-tick), and warm() steps the last tick over the socket so the observer is seeded
    with a view; a reopened world, or `native` False, is stepped over the socket from where it is."""

    def __init__(self, out: str, agents: int = 25, seed: int = 1, sandbox: bool = False, tps: float = 1.0,
                 paused: bool = False, live_log: str | None = None, extra=(), start_tick: int = 0,
                 warm_wait: float = 600.0, native: bool = True):
        self.out, self.agents, self.seed, self.sandbox, self.tps, self.paused = out, agents, seed, sandbox, tps, paused
        self.start_tick, self.warm_wait, self.native = start_tick, warm_wait, native
        self.native_to: int | None = None
        self.live_log = live_log or os.path.join(out, "live.log")
        self.extra = list(extra)
        self.port = free_port()
        self.token = secrets.token_hex(24)
        self.proc = None
        self.log_f = None
        self.url = f"ws://127.0.0.1:{self.port}/"

    def command(self) -> list[str]:
        """asiimov.live's argv (no token); sets native_to, the tick it steps a new world to before serving."""
        new = not os.path.exists(os.path.join(self.out, "events.jsonl"))
        self.native_to = self.start_tick - 1 if (self.native and new and self.start_tick >= 2) else None
        return [sys.executable, "-m", "asiimov.live", "--out", self.out, "--agents", str(self.agents),
                "--seed", str(self.seed), *(["--sandbox"] if self.sandbox else []), "--tps", str(self.tps),
                *(["--paused"] if (self.paused or self.start_tick > 0) else []), "--host", "127.0.0.1",
                "--port", str(self.port), *(["--start-tick", str(self.native_to)] if self.native_to is not None else []),
                *self.extra]

    def env(self) -> dict:
        return {**os.environ, "PYTHONUNBUFFERED": "1", "ASIIMOV_LIVE_TOKEN": self.token}

    def start(self):
        os.makedirs(self.out, exist_ok=True)
        d = os.path.dirname(os.path.abspath(self.live_log))
        os.makedirs(d, exist_ok=True)
        self.log_f = open(self.live_log, "ab")
        self.proc = subprocess.Popen(self.command(), cwd=REPO_ROOT, stdout=self.log_f, stderr=self.log_f,
                                     start_new_session=True, env=self.env())

    async def wait_ready(self, wait_s: float, stop: asyncio.Event | None = None) -> bool:
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if stop is not None and stop.is_set():
                return False
            if self.proc.poll() is not None:
                return False
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", self.port), 0.5)
                w.close()
                return True
            except (OSError, asyncio.TimeoutError):
                if stop is not None:
                    try:
                        await asyncio.wait_for(stop.wait(), 0.2)
                        return False
                    except asyncio.TimeoutError:
                        pass
                else:
                    await asyncio.sleep(0.2)
        return False

    async def warm(self, stop: asyncio.Event | None = None) -> dict | None:
        """Step a paused world one tick at a time to --start-tick (a reopened world already there steps none),
        then let it run unless --paused. Returns {"from", "to", "view"}, or None when stopped or nothing to do.
        After asiimov.live stepped a new world to start_tick - 1 itself (native_to), this is the one step that
        brings back a view for Observer.seed()."""
        if self.start_tick <= 0:
            return None
        deadline = time.monotonic() + self.warm_wait
        reader, writer = await ws_connect(self.url, CONNECT_S)
        send = lambda m: writer.write(encode_frame(1, json.dumps(m).encode(), mask=True))  # noqa: E731
        pong = lambda d: writer.write(encode_frame(10, d, mask=True))  # noqa: E731

        async def recv() -> dict | None:
            """The next text message, or None once `stop` is set; TimeoutError past the warm-up's deadline."""
            left = deadline - time.monotonic()
            if left <= 0:
                raise asyncio.TimeoutError
            rd = asyncio.ensure_future(read_message(reader, masked=False, max_size=MAX_DOWN, on_ping=pong))
            tasks = [rd] + ([asyncio.ensure_future(stop.wait())] if stop is not None else [])
            try:
                done, _ = await asyncio.wait(tasks, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for x in tasks:
                    if not x.done():
                        x.cancel()
            if rd not in done:
                if stop is not None and stop.is_set():
                    return None
                raise asyncio.TimeoutError
            op, p = rd.result()
            if op == 8:
                raise RuntimeError(f"asiimov.live closed during warm-up: {parse_close(p)}")
            return json.loads(p)
        try:
            send({"type": "hello", "protocol": PROTOCOL, "scope": "god", "since": 0, "token": self.token})
            while True:
                m = await recv()
                if m is None:
                    return None
                if m.get("type") == "error":
                    raise RuntimeError(f"asiimov.live refused the warm-up: {m.get('reason')}")
                if m.get("type") == "welcome":
                    break
            t0 = t = int(m["view_tick"])
            last_view = None
            while t < self.start_tick:
                if (stop is not None and stop.is_set()) or self.proc.poll() is not None:
                    return None
                send({"type": "control", "op": "step"})  # exact: speed + run would overshoot
                while True:
                    m = await recv()
                    if m is None:
                        return None
                    if m.get("type") == "error":
                        raise RuntimeError(f"asiimov.live refused a warm-up step: {m.get('reason')}")
                    if m.get("type") == "tick":
                        break
                t, last_view = int(m["view"]["tick"]), m["view"]
                if t % 12 == 0:
                    log(f"warming: tick {t}/{self.start_tick}")
            if not self.paused:
                send({"type": "control", "op": "run"})
                while True:
                    m = await recv()
                    if m is None:
                        return None
                    if m.get("type") == "status" and m.get("paused") is False:
                        break
            writer.write(encode_frame(8, close_payload(1000), mask=True))
            return {"from": t0, "to": t, "view": last_view}
        finally:
            writer.close()

    async def control(self, op: str):
        """Best effort: one god-scope control message (after a warm-up that ran out of time)."""
        try:
            reader, writer = await ws_connect(self.url, CONNECT_S)
        except (OSError, WSHandshakeError, asyncio.TimeoutError):
            return
        try:
            writer.write(encode_frame(1, json.dumps({"type": "hello", "protocol": PROTOCOL, "scope": "god",
                                                     "since": 0, "token": self.token}).encode(), mask=True))
            writer.write(encode_frame(1, json.dumps({"type": "control", "op": op}).encode(), mask=True))
            writer.write(encode_frame(8, close_payload(1000), mask=True))
            await asyncio.wait_for(writer.drain(), CONNECT_S)
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    async def stop(self):
        p = self.proc
        try:
            if p is None or p.poll() is not None:
                return
            for sig, wait in ((signal.SIGINT, 20.0), (signal.SIGTERM, 5.0), (signal.SIGKILL, 5.0)):
                try:
                    p.send_signal(sig)
                except ProcessLookupError:
                    return
                deadline = time.monotonic() + wait
                while time.monotonic() < deadline:
                    if p.poll() is not None:
                        return
                    await asyncio.sleep(0.1)
        finally:
            if self.log_f is not None:
                try:
                    self.log_f.close()
                except OSError:
                    pass
                self.log_f = None


DIGEST_SCRIPT = os.path.join(REPO_ROOT, "scripts", "playtest_digest.py")
_DIGEST_MOD = None


def _digest_mod():
    """scripts/playtest_digest.py, loaded once by path (it is a script, not a package module)."""
    global _DIGEST_MOD
    if _DIGEST_MOD is None:
        spec = importlib.util.spec_from_file_location("playtest_digest", DIGEST_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _DIGEST_MOD = mod
    return _DIGEST_MOD


def write_digest(run_dir: str, path: str) -> str:
    """The playtest digest of `run_dir` as markdown at `path`; returns a one-line summary."""
    pd = _digest_mod()
    d = pd.Digest(pd.load_run(run_dir), run_dir).build()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(pd.markdown(d))
    cn = d["could_nots"]
    return (f"{len(d['sessions'])} sessions, {sum(len(s['moments']) for s in d['sessions'])} moments, "
            f"{len(cn['receipts']) + len(cn['rejected']) + len(cn['engine_errors'])} could-nots")


def write_ready(path: str, data: dict):
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".ready-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------------------------------------------------------------------- main
def parse_args(argv):
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--upstream", help="ws:// or wss:// url of a running asiimov.live")
    mode.add_argument("--launch", action="store_true", help="start asiimov.live as a child on a free loopback port")
    ap.add_argument("--build", default="build/web-live", help="the Godot web export served under /play/")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    tok = ap.add_mutually_exclusive_group()
    tok.add_argument("--upstream-token-file", help="a file holding the upstream's --token (or env ASIIMOV_LIVE_TOKEN)")
    tok.add_argument("--upstream-token", help="the upstream's --token (visible in ps: prefer the file or the env)")
    ap.add_argument("--agent", type=int, default=None, help="pin the one villager testers play")
    ap.add_argument("--default-agent", type=int, default=None, help="the villager the start page picks (default 29)")
    inv = ap.add_mutually_exclusive_group()
    inv.add_argument("--invite", help="a code testers need (the link /?invite=CODE sets a cookie); auto: a fresh one")
    inv.add_argument("--invite-file", help="a file holding the invite code")
    ap.add_argument("--allow-god", action="store_true", help="let god-scope sockets through (never on a public port)")
    ap.add_argument("--public-url", action="append", default=[], help="the page's public url (its origin is allowed)")
    ap.add_argument("--max-sessions", type=int, default=8)
    ap.add_argument("--no-observer", action="store_true")
    ap.add_argument("--no-gzip", action="store_true")
    ap.add_argument("--debug-status", action="store_true", help="per-session counters in /api/status")
    ap.add_argument("--ready-file", help="written once serving: port, url, upstream and live_pid (never the token)")
    ap.add_argument("--out", help="launch: the run directory")
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--sandbox", action="store_true")
    ap.add_argument("--tps", type=float, default=1.0)
    ap.add_argument("--paused", action="store_true")
    ap.add_argument("--live-log", help="launch: asiimov.live's output (default OUT/live.log)")
    ap.add_argument("--live-wait", type=float, default=120.0, help="launch: seconds to wait for asiimov.live")
    ap.add_argument("--start-tick", type=int, default=None,
                    help="launch: step the world to this tick before serving (default 48, Day 1 08:00; 0: don't)")
    ap.add_argument("--warm-wait", type=float, default=600.0, help="launch: wall seconds the warm-up may take")
    ap.add_argument("--digest", nargs="?", const="", default=None, metavar="FILE.md",
                    help="launch: on stop, write the playtest digest here (bare: OUT.digest.md beside --out)")
    args = ap.parse_args(argv)
    args.extra = extra
    args.llm = False
    if args.digest is not None and not args.launch:
        ap.error("--digest is for --launch")
    if args.start_tick is not None and args.start_tick < 0:
        ap.error("--start-tick must be 0 or more")
    if args.start_tick is not None and args.upstream:
        ap.error("--start-tick is for --launch: a world it didn't start is not the gateway's to step")
    if args.launch and args.start_tick is None:
        args.start_tick = 48
    if args.launch:
        if not args.out:
            ap.error("--launch needs --out")
        args.out = os.path.abspath(args.out)
        if args.upstream_token or args.upstream_token_file:
            ap.error("--launch makes its own upstream token: drop --upstream-token / --upstream-token-file")
        reserved = ("--host", "--port", "--token", "--token-file", "--out", "--start-tick")
        bad = [a for a in extra if (f := a.split("=")[0]).startswith("--") and len(f) >= 3
               and any(r.startswith(f) for r in reserved)]
        if bad:
            ap.error(f"the gateway sets these for asiimov.live itself: {' '.join(bad)}")
        def _is_mind_llm(i: int, a: str) -> bool:
            flag, sep, val = a.partition("=")
            if not (flag.startswith("--mi") and "--mind".startswith(flag)):
                return False
            return val == "llm" if sep else extra[i + 1:i + 2] == ["llm"]
        llm = any(_is_mind_llm(i, a) for i, a in enumerate(extra))
        args.llm = llm
        if llm and args.start_tick > TICKS_PER_DAY:
            print(f"warning: --start-tick {args.start_tick} with --mind llm calls the model for every villager on "
                  "every warm-up tick past the first day", file=sys.stderr, flush=True)
        if args.digest == "":
            args.digest = os.path.normpath(args.out) + ".digest.md"
        elif args.digest is not None:
            args.digest = os.path.abspath(args.digest)
        if args.digest is not None and _digest_mod()._inside(args.digest, args.out):
            ap.error(f"--digest {args.digest} is inside --out; nothing is written there")
    elif extra:
        ap.error("arguments after -- are for --launch")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    token = None
    if not args.launch:
        if args.upstream_token_file:
            with open(args.upstream_token_file) as f:
                token = f.read().strip() or None
        elif args.upstream_token:
            print("warning: a token on the command line is visible in ps; prefer --upstream-token-file or "
                  "ASIIMOV_LIVE_TOKEN", file=sys.stderr, flush=True)
            token = args.upstream_token
        else:
            token = os.environ.get("ASIIMOV_LIVE_TOKEN") or None
    invite = None
    if args.invite_file:
        with open(args.invite_file) as f:
            invite = f.read().strip() or None
    elif args.invite == "auto":
        invite = secrets.token_urlsafe(9)
    elif args.invite:
        invite = args.invite
    if args.host not in LOOPBACK and invite is None:
        print(f"warning: --host {args.host} is not loopback and no invite is set: anyone who reaches it can play",
              file=sys.stderr, flush=True)
    try:
        return asyncio.run(_run(args, token, invite))
    except KeyboardInterrupt:
        return 0


async def _run(args, token, invite) -> int:
    if args.ready_file:
        rd = os.path.dirname(os.path.abspath(args.ready_file))
        if not os.path.isdir(rd) or not os.access(rd, os.W_OK):
            log(f"--ready-file directory is not writable: {rd}")
            return 2
    launcher = None
    gw = None
    upstream = args.upstream
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    sigs = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):
        sigs.append(signal.SIGHUP)
    for sig in sigs:
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            pass
    try:
        if args.launch:
            launcher = Launcher(args.out, args.agents, args.seed, args.sandbox, args.tps, args.paused, args.live_log,
                                args.extra, start_tick=args.start_tick or 0, warm_wait=args.warm_wait,
                                native=not args.llm)
            token, upstream = launcher.token, launcher.url
            launcher.start()
            log(f"asiimov.live starting on {launcher.url} (pid {launcher.proc.pid}, log {launcher.live_log})")
            wait_budget = args.live_wait + (args.warm_wait if launcher.native_to is not None else 0)
            if not await launcher.wait_ready(wait_budget, stop=stop):
                if stop.is_set():
                    return 0
                if launcher.native_to is not None:
                    log(f"asiimov.live did not come up in {wait_budget:g}s (stepping a new world to tick "
                        f"{launcher.native_to} first); the same command continues it; the end of "
                        f"{launcher.live_log}:\n{tail(launcher.live_log)}")
                else:
                    log(f"asiimov.live did not come up; the end of {launcher.live_log}:\n{tail(launcher.live_log)}")
                return 3
        warmed = None
        if launcher is not None and launcher.start_tick > 0:
            try:
                warmed = await launcher.warm(stop)
            except (TimeoutError, asyncio.TimeoutError):
                log(f"warm-up to tick {launcher.start_tick} took over {launcher.warm_wait:g}s; serving the world "
                    "where it is")
                if not args.paused:
                    await launcher.control("run")
            except (asyncio.IncompleteReadError, ConnectionError, OSError, WSProtoError, WSHandshakeError,
                    RuntimeError, ValueError, KeyError, TypeError) as e:
                if stop.is_set():
                    return 0
                log(f"warm-up failed ({type(e).__name__}: {e}); the end of {launcher.live_log}:\n"
                    f"{tail(launcher.live_log)}")
                return 3
            if stop.is_set():
                return 0
            if launcher.proc.poll() is not None:
                log(f"asiimov.live exited during warm-up; the end of {launcher.live_log}:\n{tail(launcher.live_log)}")
                return 3
            if warmed is not None:
                start_from = 0 if launcher.native_to is not None else warmed["from"]
                extra_note = f" ({launcher.native_to} in asiimov.live)" if launcher.native_to is not None else ""
                log(f"warmed from tick {start_from} to {warmed['to']}{extra_note}")
        policy = Policy(allow_god=args.allow_god, agent=args.agent, invite=invite, token=token,
                        max_sessions=args.max_sessions)
        default = args.default_agent if args.default_agent is not None else 29
        gw = Gateway(upstream, policy, args.build, default_agent=default, public_urls=args.public_url,
                     observer=not args.no_observer, gzip_on=not args.no_gzip, debug_status=args.debug_status)
        if warmed and warmed.get("view") is not None and gw.observer is not None:
            gw.observer.seed(warmed["view"])
        try:
            port = await gw.start(args.host, args.port)
        except OSError as e:
            log(f"cannot listen on {args.host}:{args.port}: {e}")
            return 2
        hostpart = f"[{args.host}]" if ":" in args.host else args.host
        url = f"http://{hostpart}:{port}/"
        log(f"serving {url} -> {safe_url(upstream)} (build {args.build})")
        if invite is not None and args.invite == "auto":
            for base in (args.public_url or [url]):
                note = "  (replace 0.0.0.0/:: with this machine's LAN IP)" if (
                    not args.public_url and args.host in ("0.0.0.0", "::")) else ""
                print(f"share: {base.rstrip('/')}/?invite={invite}{note}", flush=True)
        if args.ready_file:
            write_ready(args.ready_file, {"port": port, "url": url,
                                          "upstream": upstream if launcher else safe_url(upstream),
                                          "live_pid": launcher.proc.pid if launcher else None})
        code = 0
        waiter = asyncio.ensure_future(stop.wait())
        watch = None
        if launcher is not None:
            async def child():
                while launcher.proc.poll() is None:
                    await asyncio.sleep(0.5)
            watch = asyncio.ensure_future(child())
        try:
            done, _ = await asyncio.wait([t for t in (waiter, watch) if t], return_when=asyncio.FIRST_COMPLETED)
            if watch is not None and watch in done:
                log(f"asiimov.live exited ({launcher.proc.returncode}); the end of {launcher.live_log}:\n"
                    f"{tail(launcher.live_log)}")
                code = 3
        finally:
            for t in (waiter, watch):
                if t:
                    t.cancel()
        return code
    finally:
        try:
            if gw is not None:
                await gw.stop()
        finally:
            if launcher is not None:
                await launcher.stop()
            if launcher is not None and args.digest:
                if not os.path.exists(os.path.join(args.out, "events.jsonl")):
                    log(f"digest skipped: no events.jsonl in {args.out}")
                elif _digest_mod()._inside(args.digest, args.out):
                    log(f"digest refused: {args.digest} is inside {args.out}")
                else:
                    try:
                        summary = write_digest(args.out, args.digest)
                        log(f"digest: {args.digest} ({summary})")
                    except Exception as e:
                        log(f"digest failed ({type(e).__name__}: {e}); run: python3 scripts/playtest_digest.py "
                            f"{args.out} --out {args.digest}")
            log("stopped")


if __name__ == "__main__":
    sys.exit(main())
