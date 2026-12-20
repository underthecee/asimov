"""A browser gateway for a live world: the web client's files, a start page for testers, and a WebSocket proxy to
asiimov.live that holds the world's token itself and lets only one inhabitant through at a time.

    python scripts/web_play.py --upstream ws://127.0.0.1:8765/ --build build/web-live --invite auto
    python scripts/web_play.py --launch --out runs/web --agents 25 --sandbox --invite auto
    python scripts/web_play.py --per-visitor --resumable --out runs/pv --core-v2 --invite auto

A tester opens the page, picks a villager and enters; the page loads the Godot web build from /play/ and its
socket goes through /ws, where the hello is checked (invite, sessions, scope, the pinned villager, a body already
held) before anything reaches the world, and the upstream token is put in on the way. Closing the tab closes the
upstream socket, so asiimov.live releases the body. An observer (one god-scope socket of the gateway's own) reads
who is playing and the world's clock for /api/status.

--per-visitor gives each tester a world of their own, copied from a template warmed once; with --resumable that world
is theirs to come back to for a week (an aw_world cookie): parked, with no process running, while they are away,
reopened paused where they left it, evicted past its TTL or the disk budget, and kept to look at (never reopened) once
an engine update can't read it (plan: Wave D 02 §3.1).

Standard library only, and nothing from asiimov: it runs beside the engine, not inside it."""
import argparse
import asyncio
import base64
import calendar
import copy
import fcntl
import gzip
import hashlib
import hmac
import importlib.util
import json
import math
import os
import re
import secrets
import shutil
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
WARM_RETRY_S = 5          # --per-visitor while its template warms: every page's Retry-After, and the 503 page's refresh
VERSION = 1
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_TITLE = "AORANGI"  # a working title until the real one is chosen: the start page reads it from here only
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
WORK_BUSY_TICKS = 18                # a "no room" at a work source this recent still reads as "busy" (three game hours)
STALL_BUY_ACTIONS = ("stall_buy", "buy_at_stall")   # the goods stall's receipts: one unit's price is coin // goods
STALL_COIN_MAX, STALL_UNITS_MAX, STALL_GOODS_MAX = 10_000, 1_000, 32   # keep what a receipt can put in /api/status sane
KIND_RE = re.compile(r"[a-z_ ]{1,24}")   # a work source's kind / a stall good's key, as the engine names them (fullmatch: "$" lets "\n" through)
GOOD_RE = re.compile(r"[a-z_]{1,24}")
WHAT_THINGS_MAX = 64                # a clause's list of item ids can hold no more than this many
TILE_MAX = 10**6                    # a map tile's x or y is a whole number within this
PLACE_MAX = 64                      # a place name ("market", "home_12") is a short string
SAFE_INT_MAX = 2**53 - 1            # the largest whole number a browser reads back exactly
TICK_MAX = 10**9                    # far past any run's last tick; a bigger "tick" is not one
TPS_MAX = 10**6                     # a faster world than this is not a speed


def safe_id(x) -> bool:
    """A whole, non-negative number a browser can hold exactly (a bool is not one)."""
    return type(x) is int and 0 <= x <= SAFE_INT_MAX


def safe_tick(x) -> bool:
    """A tick the clock may show: a whole number from 0 to TICK_MAX. Where the clock is set to a frame's tick + 1
    (a tick frame names the step just taken), tick + 1 must pass too, so the last tick a frame may name is
    TICK_MAX - 1 (see clock_after); a tick that passes here but whose successor does not would stall the clock."""
    return type(x) is int and 0 <= x <= TICK_MAX


def clock_after(tick) -> int | None:
    """The clock reading after a step of `tick` (tick + 1), or None when either number is not a safe tick."""
    return tick + 1 if safe_tick(tick) and safe_tick(tick + 1) else None


def safe_tps(x) -> bool:
    """A speed a status page may show: a finite number (a bool is not one) from 0 to TPS_MAX."""
    return type(x) in (int, float) and math.isfinite(x) and 0 <= x <= TPS_MAX


def clean_str(x, n: int = 200):
    """A short string or None (never another type: it goes straight into /api/status)."""
    return x if isinstance(x, str) and len(x) <= n else None


def json_safe(x):
    """`x` with every non-finite float replaced by None (a browser's JSON.parse refuses Infinity and NaN)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [json_safe(v) for v in x]
    return x


def dumps_status(x) -> bytes:
    """/api/status as strict JSON: the plain dump when it already is, else with non-finite numbers made null (never a 500)."""
    try:
        return json.dumps(x, allow_nan=False).encode()
    except ValueError:
        return json.dumps(json_safe(x), allow_nan=False).encode()


STATUS = {101: "Switching Protocols", 200: "OK", 301: "Moved Permanently", 302: "Found", 303: "See Other",
          304: "Not Modified", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
          409: "Conflict", 411: "Length Required", 413: "Payload Too Large", 415: "Unsupported Media Type",
          431: "Request Header Fields Too Large", 500: "Internal Server Error", 503: "Service Unavailable"}
# --per-visitor: each tester's own world, named by a session id the gateway minted (aw_sid), and its exit note
SID_COOKIE = "aw_sid"
SID_AGE = 24 * 3600
SID_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6,16}$")
FEEDBACK_MAX = 4096       # a POST /api/feedback body
REASON_MAX, NOTE_MAX = 200, 2000
# what a visitor's copy of the template leaves behind: the template's own sidecar, log and narration, so a
# visitor's digest holds their session only
COPY_SKIP = ("live.log", "runner.jsonl", "narration.jsonl", "*.tmp", ".*")
# --resumable (P2-A, Wave D 02 §3.1): a visitor's world is theirs to come back to. An aw_world cookie names it (aw_sid
# keeps naming one session's digest and exit note), the registry in --worlds-dir says where it is and how it was left,
# a lock on it keeps it to one tab, and between visits it is parked: no process runs, so it stands still at $0.
WORLD_COOKIE = "aw_world"
WORLD_RE = re.compile(r"^w-[0-9a-f]{16}$")
WORLD_AGE = COOKIE_AGE            # 7 days, as the invite (PC-9)
REGISTRY = "worlds.json"
EVICTED_KEEP_S = 30 * 24 * 3600   # an evicted world's row is kept this long, so a returning cookie can be told
SNAPSHOTS_KEPT = 2                # a parked world's newest snapshots: resume needs the newest valid one, the second
                                  # covers a torn write
LOG_TAIL_MAX = 16 << 20           # how far back from a parked log's end last_log_tick looks for its last whole line
WORLD_SESSIONS_MAX = 200          # the session ids a registry row lists, newest last
NEXT_HOPS = 8                     # a cookie's world, followed through the new worlds it led to (a stale one's `next`)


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
        self.last_input = time.monotonic()  # the browser's last text message (pings and pongs aren't input)
        self.first = None                   # a browser read begun before the relay (--per-visitor's start-up)
        self.end = None                     # what ended the relay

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
            why = self._admit(hello)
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

    def _admit(self, hello: dict) -> str | None:
        gw = self.gw
        return gw.policy.refuse(hello, invite_ok=self.invite_ok,
                                inhabitant_busy=any(s.scope == "inhabitant" for s in gw.active),
                                open_sessions=len(gw.active))

    async def _connect(self):
        return await ws_connect(self.gw.upstream, CONNECT_S)

    def _rewrite(self, hello: dict) -> bytes:
        return self.gw.policy.rewrite(hello)

    def _watchers(self) -> list:
        return []

    async def _proxy(self, hello: dict):
        try:
            self.ur, self.uw = await self._connect()
        except Exception as e:
            log(f"session {self.id}: upstream down ({type(e).__name__})")
            await self.refuse("upstream_down")
            return
        if self.uw is None:  # gone, or stopped, before there was anything to connect to
            return
        self.state = "open"
        self._to_upstream(1, self._rewrite(hello))  # never logged: it carries the token
        tasks = [asyncio.ensure_future(t) for t in (self._b2u(), self._u2b(), self._ping(), self._stopped(),
                                                     *self._watchers())]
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
        self.end = end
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
                if self.first is not None:
                    first, self.first = self.first, None
                    op, p = await first
                else:
                    op, p = await read_message(self.br, masked=True, max_size=MAX_UP, on_ping=ping,
                                               on_pong=self._touch)
            except WSProtoError as e:
                return ("browser_error", e.code, str(e))
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                return ("browser_gone",)
            self._touch()
            if op == 8:
                return ("browser_close", *parse_close(p))
            self.last_input = time.monotonic()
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


# ---------------------------------------------------------------------- --per-visitor: a world of one's own
def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def write_json(path: str, data, mode: int = 0o644):
    """`data` as JSON at `path`, whole or not at all (a temp file beside it, then os.replace)."""
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def copy_world(src: str, dst: str):
    """The template's world into `dst`, without its sidecar, log and narration (COPY_SKIP); `dst` appears whole."""
    part = os.path.join(os.path.dirname(dst), "." + os.path.basename(dst) + ".partial")
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(src, part, ignore=shutil.ignore_patterns(*COPY_SKIP))
    os.replace(part, dst)


def one_line(text: str, n: int) -> str:
    """A tester's words for a markdown line: control characters and line breaks are spaces, so no heading."""
    safe = text.encode("utf-8", "replace").decode("utf-8")
    return re.sub(r"[\x00-\x1f\x7f\u0085\u2028\u2029\s]+", " ", safe).strip()[:n]


def exit_note(reason: str, note: str, at: str) -> str:
    return (f"\n## Tester exit note\n\n- Why they stopped: {one_line(reason, REASON_MAX) or '(none picked)'}\n"
            f"- Note: {one_line(note, NOTE_MAX) or '(none)'}\n- Sent: {at}\n")


def _ts(s) -> float | None:
    """A utc_now() stamp as seconds since the epoch, or None when it isn't one."""
    try:
        return float(calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


def dir_bytes(path: str) -> int:
    """What a run directory holds on disk, in bytes (its files' sizes; links not followed)."""
    total = 0
    for root, _, files in os.walk(path):
        for n in files:
            try:
                total += os.lstat(os.path.join(root, n)).st_size
            except OSError:
                pass
    return total


def park_dir(run_dir: str, keep: int = SNAPSHOTS_KEPT) -> tuple[int | None, int]:
    """--resumable: a stopped world's snapshots cut to the newest `keep` (persist's resume reads only the newest valid
    one; the one before covers a torn write), then its tick and its size in bytes. The tick is its newest snapshot's:
    the stop's close takes one, unless an act was taken ahead of its tick (a leave's release), when the reopen re-runs
    from the one before; that is the same day (one is taken at each day's start). So the log's last tick
    (last_log_tick) can be past this one, where that reopen picks up, or short of it after a close that took one (a
    snapshot is of the tick about to run): the registry's `tick` is this one, its `log_tick` that."""
    d = os.path.join(run_dir, "snapshots")
    try:
        names = sorted(n for n in os.listdir(d) if re.fullmatch(r"[0-9]{8}\.json", n))
    except OSError:
        names = []
    for n in names[:max(0, len(names) - keep)]:
        try:
            os.unlink(os.path.join(d, n))
        except OSError:
            pass
    return (int(names[-1][:8]) if names else None), dir_bytes(run_dir)


def last_log_tick(run_dir: str) -> int | None:
    """The tick of a run's last whole event line (a torn tail, cut off mid-write, is skipped, as persist's resume
    drops it), or None when there is none, the log can't be read or its last line is no event with a tick. Read from
    the end, a block at a time, so a long log costs about its last line (and never more than LOG_TAIL_MAX)."""
    try:
        with open(os.path.join(run_dir, "events.jsonl"), "rb") as f:
            pos, buf = f.seek(0, os.SEEK_END), b""
            while pos > 0 and len(buf) < LOG_TAIL_MAX:
                step = min(CHUNK, pos)
                pos -= step
                f.seek(pos)
                buf = f.read(step) + buf
                lines = buf[:buf.rfind(b"\n") + 1].split(b"\n")[:-1]  # whole lines only
                for i in range(len(lines) - 1, -1, -1):
                    if i == 0 and pos > 0:
                        break  # it may begin before what has been read: read on
                    if lines[i].strip():
                        e = json.loads(lines[i])
                        tick = e.get("tick") if isinstance(e, dict) else None
                        return tick if safe_tick(tick) else None
    except (OSError, ValueError, RecursionError):
        return None
    return None


def park_words(log_tick, snap_tick, snaps_read: bool = True) -> str:
    """Where a parked world stands, for the gateway's log: its log's last tick, then its newest snapshot's (where a
    reopen starts re-running; see park_dir), each said only when known. `snaps_read`: False when park_dir failed, so
    a missing snapshot tick is unknown rather than no snapshot."""
    snap = (f"snapshot {snap_tick}" if safe_tick(snap_tick) else "no snapshot" if snaps_read
            else "snapshot unknown")
    if safe_tick(log_tick):
        return f"at tick {log_tick} ({snap})"
    return f"at {snap} (log tick unknown)" if safe_tick(snap_tick) else f"at an unknown tick ({snap})"


def world_lock(path: str):
    """The lock that keeps a world to one session (`path`, its .lock): the open file holding an exclusive flock, or None
    when another holds it. Handed to the world's asiimov.live too, so a child the gateway left running still holds it."""
    try:
        f = open(path, "a+b")
    except OSError:
        return None
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


@dataclass
class World:
    """One visitor's world: its session id (its directory's name) and the asiimov.live serving it."""
    sid: str
    agent: int | None = None
    agent_name: str | None = None
    launcher: object = None   # its Launcher, once started (no string annotation: tests load this file unregistered)
    started: float = 0.0      # monotonic, for --max-session-s
    started_at: str = ""
    end_reason: str | None = None
    ending: bool = False
    wid: str | None = None    # --resumable: the world this session plays (its aw_world), parked when it ends
    dir: str | None = None    # its run directory: sessions_dir/sid, or with --resumable worlds_dir/wid
    resumed: bool = False     # --resumable: a parked world reopened (no template copy)
    lock: object = None       # --resumable: its world_lock, held from reserve to teardown


class Visitors:
    """--per-visitor: each inhabitant gets a copy of the warm template world, served by its own asiimov.live, which
    stops when the browser goes, falls idle or runs out of time. Then its digest and a meta file go to digests_dir
    (kept), its raw run stays in sessions_dir (the newest keep_sessions only), and the visitor is asked once why
    they stopped. --resumable: the copy is the visitor's world (worlds_dir/<wid>, named by their aw_world cookie),
    parked between visits instead of pruned, and the next visit reopens it."""

    def __init__(self, template: str, sessions_dir: str, digests_dir: str, *, agents: int = 25, seed: int = 1,
                 sandbox: bool = False, tps: float = 1.0, paused: bool = False, extra=(), native: bool = True,
                 max_worlds: int = 4, idle_timeout: float = 600.0, max_session_s: float = 2700.0,
                 keep_sessions: int = 15, live_wait: float = 120.0, core_v2: bool = False, resumable: bool = False,
                 worlds_dir: str | None = None, worlds_max_bytes: int = 600 << 20, worlds_max: int = 100,
                 world_ttl_s: float = 7 * 24 * 3600.0, engine: str | None = None):
        self.template, self.sessions_dir, self.digests_dir = template, sessions_dir, digests_dir
        self.agents, self.seed, self.sandbox, self.tps, self.paused = agents, seed, sandbox, tps, paused
        self.core_v2 = core_v2
        self.extra, self.native = list(extra), native  # extra: the hosted mind's flags, key and all: never logged
        self.max_worlds, self.idle_timeout, self.max_session_s = max_worlds, idle_timeout, max_session_s
        self.keep_sessions, self.live_wait = keep_sessions, live_wait
        self.worlds: dict[str, World] = {}   # running (or starting, or stopping)
        self.meta: dict[str, dict] = {}      # ended: what <sid>.meta.json says
        self.minted: dict[str, float] = {}   # set as a cookie by /play/, no world yet
        self.teardowns: set = set()
        self.stopping = False
        # --resumable: each visitor's world kept between visits (worlds_dir/<wid>, its row in worlds_dir/worlds.json),
        # parked while they are away, evicted past its TTL or the disk budget. `key` names the template it came from
        # and `engine` the engine that can reopen it (the template's, warmed by this code): another of either is stale.
        self.resumable = resumable
        self.worlds_dir = worlds_dir or os.path.join(os.path.dirname(os.path.abspath(sessions_dir)), "worlds")
        self.worlds_max_bytes, self.worlds_max, self.world_ttl_s = worlds_max_bytes, worlds_max, world_ttl_s
        self.key, self.engine = os.path.basename(os.path.normpath(template)), engine
        self.registry: dict[str, dict] = {}
        self.open_worlds: dict[str, World] = {}  # wid -> the session's World, from reserve to teardown

    def _path(self, sid: str, suffix: str) -> str:
        return os.path.join(self.digests_dir, sid + suffix)

    def load(self):
        """The ended sessions a previous gateway left (their exit prompts still pending), and a digest and meta
        for a raw run it never got to finish."""
        os.makedirs(self.sessions_dir, exist_ok=True)
        os.makedirs(self.digests_dir, exist_ok=True)
        for n in os.listdir(self.digests_dir):
            sid = n[:-len(".meta.json")] if n.endswith(".meta.json") else ""
            if not SID_RE.fullmatch(sid):
                continue
            try:
                with open(os.path.join(self.digests_dir, n), encoding="utf-8") as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(m, dict) and m.get("sid") == sid:
                self.meta[sid] = m
        for n in os.listdir(self.sessions_dir):
            path = os.path.join(self.sessions_dir, n)
            if n.startswith(".") and n.endswith(".partial"):
                shutil.rmtree(path, ignore_errors=True)
            elif SID_RE.fullmatch(n) and n not in self.meta and os.path.exists(os.path.join(path, "events.jsonl")):
                try:
                    write_digest(path, self._path(n, ".md"))
                except Exception as e:
                    log(f"world {n}: digest failed ({type(e).__name__}: {e})")
                m = {"sid": n, "agent": None, "agent_name": None, "started_at": None, "ended_at": utc_now(),
                     "end_reason": "interrupted", "feedback_pending": True}
                write_json(self._path(n, ".meta.json"), m)
                self.meta[n] = m
        for path in self.prunable():
            shutil.rmtree(path, ignore_errors=True)
        if self.resumable:
            self._load_registry()

    # -- --resumable: the registry of parked worlds
    def _world_dir(self, wid: str) -> str:
        return os.path.join(self.worlds_dir, wid)

    def _lock(self, wid: str):
        return world_lock(os.path.join(self._world_dir(wid), ".lock"))

    def _save_registry(self):
        write_json(os.path.join(self.worlds_dir, REGISTRY), self.registry)

    def _load_registry(self):
        """At start (off the loop): the registry read back. A world a gateway left "open" is parked when nothing
        holds its lock (that gateway is gone, and its asiimov.live with it); a parked one that this engine can't
        reopen, or that another template made, is stale (§3.1.5). Then eviction (§3.1.4)."""
        os.makedirs(self.worlds_dir, exist_ok=True)
        self.engine = self.engine or _genesis_engine(self.template)
        try:
            with open(os.path.join(self.worlds_dir, REGISTRY), encoding="utf-8") as f:
                reg = json.load(f)
        except (OSError, ValueError):
            reg = {}
        self.registry = {k: v for k, v in reg.items() if WORLD_RE.fullmatch(k) and isinstance(v, dict)} \
            if isinstance(reg, dict) else {}
        for n in os.listdir(self.worlds_dir):
            if n.startswith(".") and n.endswith(".partial"):  # a copy a stopped gateway never finished
                shutil.rmtree(os.path.join(self.worlds_dir, n), ignore_errors=True)
        for wid, row in self.registry.items():
            if row.get("state") == "open":
                lock = self._lock(wid)
                if lock is None:
                    log(f"world {wid}: still locked (an asiimov.live left running?); kept open")
                    continue
                try:
                    tick, size = park_dir(self._world_dir(wid))
                    log_tick = last_log_tick(self._world_dir(wid))
                finally:
                    lock.close()
                row.update(state="parked", tick=tick, log_tick=log_tick, bytes=size)
                log(f"world {wid}: left open by a gateway that is gone; parked {park_words(log_tick, tick)}, "
                    f"{size} bytes")
            if row.get("state") == "parked":
                self._check_parked(wid, row)
        for wid in self._evictions():
            shutil.rmtree(self._world_dir(wid), ignore_errors=True)
        self._save_registry()

    def _check_parked(self, wid: str, row: dict) -> bool:
        """Whether a parked world can be reopened here: its log is there, this template made it and this engine wrote
        it. If not, it is stale (kept, readable by asiimov.viewer, until evicted) or, its directory gone, evicted."""
        d = self._world_dir(wid)
        if not os.path.exists(os.path.join(d, "events.jsonl")):
            row.update(state="evicted", evicted_at=utc_now(), evicted_why="missing", bytes=0)
            return False
        engine = _genesis_engine(d)
        if row.get("key") != self.key or engine != self.engine:
            row.update(state="stale", stale_at=utc_now(), engine=engine)
            log(f"world {wid}: stale (engine {engine}, template {row.get('key')}; this is engine {self.engine}, "
                f"{self.key}); kept to look at")
            return False
        return True

    def _resolve(self, wid: str) -> str:
        """The world a cookie names: itself, or the new one it led to when it went stale or was cleared."""
        for _ in range(NEXT_HOPS):
            nxt = (self.registry.get(wid) or {}).get("next")
            if not (isinstance(nxt, str) and WORLD_RE.fullmatch(nxt)):
                break
            wid = nxt
        return wid

    def mint_world(self) -> str:
        while True:
            wid = "w-" + secrets.token_hex(8)
            if wid not in self.registry and not os.path.exists(self._world_dir(wid)):
                return wid

    def world_for(self, cookie_wid) -> str:
        """The aw_world /play/ sets: the visitor's own world when it can be played (parked, or open in another tab),
        else a fresh id: no world is made until a hello needs one."""
        if isinstance(cookie_wid, str) and WORLD_RE.fullmatch(cookie_wid):
            wid = self._resolve(cookie_wid)
            row = self.registry.get(wid)
            if row is None and not os.path.exists(self._world_dir(wid)):
                return wid  # minted, never played yet
            if row is not None and row.get("state") in ("parked", "open"):
                return wid
        return self.mint_world()

    def village(self, headers: dict) -> dict | None:
        """/api/status's `village`: the caller's own world by its aw_world cookie, for the start page (Continue as …,
        or the one line for a world cleared or kept from before an update). None for a newcomer. Never another's."""
        if not self.resumable:
            return None
        first = cookies(headers).get(WORLD_COOKIE, "")
        if not WORLD_RE.fullmatch(first):
            return None
        wid = self._resolve(first)
        row = self.registry.get(wid)
        if row is None:
            return None
        state = "open" if wid in self.open_worlds else row.get("state")
        if state not in ("parked", "open", "stale", "evicted"):
            return None
        tick = row.get("tick")
        return {"state": state, "agent": row.get("agent") if safe_id(row.get("agent")) else None,
                "agent_name": clean_str(row.get("agent_name"), 80),
                "day": tick // TICKS_PER_DAY + 1 if safe_tick(tick) else None}

    def _take_world(self, w: World, cookie_wid, agent) -> str | None:
        """--resumable reserve (§3.1.2): the cookie's world resumed when it is parked, made by this template and
        engine, and its seat is the one asked for; refused when it is open in another tab (world_open) or another seat
        is asked (body_taken); otherwise a new world: under the cookie's id when that is fresh, else under a new one
        the old row points to (`next`), a stale world kept and marked so. A hello with no aw_world gets the session
        world it always did. Before anything awaits, so two tabs can't both take one world."""
        if not (isinstance(cookie_wid, str) and WORLD_RE.fullmatch(cookie_wid)):
            return None
        wid = self._resolve(cookie_wid)
        row = self.registry.get(wid)
        if wid in self.open_worlds:
            return "world_open"
        if row is not None and row.get("state") in ("parked", "open"):
            lock = self._lock(wid)
            if lock is None:
                return "world_open"
            if self._check_parked(wid, row):
                if row.get("agent") is not None and row["agent"] != agent:
                    lock.close()
                    return "body_taken"  # the same seat comes back; another is a new village
                row.update(state="open", last_seen_at=utc_now())
                w.wid, w.dir, w.lock, w.resumed = wid, self._world_dir(wid), lock, True
                self.open_worlds[wid] = w
                self._save_registry()
                return None
            lock.close()
        if row is not None or os.path.exists(self._world_dir(wid)):
            new = self.mint_world()
            if row is not None:
                row["next"] = new
            wid = new
        now = utc_now()
        self.registry[wid] = {"dir": os.path.relpath(self._world_dir(wid), self.worlds_dir), "key": self.key,
                              "engine": self.engine, "agent": agent, "agent_name": w.agent_name, "created_at": now,
                              "last_seen_at": now, "tick": None, "log_tick": None, "bytes": 0, "state": "open",
                              "sessions": []}
        w.wid, w.dir = wid, self._world_dir(wid)
        self.open_worlds[wid] = w
        self._save_registry()
        return None

    async def _park(self, w: World):
        """--resumable, after the stop: the world parked (its newest snapshots kept, its tick, its log's last tick, its
        size and this session recorded) and its lock let go; a world that never got its copy is forgotten. Then
        eviction."""
        wid, row = w.wid, self.registry.get(w.wid)
        made = os.path.exists(os.path.join(w.dir, "events.jsonl"))
        tick = size = log_tick = None
        if made:
            try:
                tick, size = await asyncio.to_thread(park_dir, w.dir)
            except OSError as e:
                log(f"world {wid}: not parked cleanly ({type(e).__name__}: {e})")
            log_tick = await asyncio.to_thread(last_log_tick, w.dir)
        if w.lock is not None:
            w.lock.close()  # its asiimov.live has exited (stop() waits), so this lets the lock go
            w.lock = None
        self.open_worlds.pop(wid, None)
        if row is not None:
            if not made:
                self.registry.pop(wid, None)
                await asyncio.to_thread(shutil.rmtree, w.dir, True)
            else:
                state = "stale" if (w.resumed and w.end_reason == "start_failed") else "parked"
                row.update(state=state, last_seen_at=utc_now(), sessions=(row.get("sessions") or [])[
                    -(WORLD_SESSIONS_MAX - 1):] + [w.sid],
                    **({"tick": tick, "log_tick": log_tick, "bytes": size} if size is not None else {}))
                where = f"{park_words(log_tick, tick, size is not None)}, " + (
                    f"{size} bytes" if size is not None else "size unknown")
                if state == "stale":
                    log(f"world {wid}: resumed start failed; archived as stale {where}")
                else:
                    log(f"world {wid}: parked {where}")
            try:
                self._save_registry()
            except OSError as e:
                log(f"world {wid}: registry not written ({type(e).__name__}: {e})")
        await self._evict()

    def _evictions(self, now: float | None = None) -> list[str]:
        """Which worlds go (§3.1.4), marked so in the registry before any is deleted: every parked or stale one not
        seen for --world-ttl-days, then, while the rest hold more than --worlds-max-bytes or number more than
        --worlds-max, the one seen longest ago. Never one open in a session (or locked by another). An evicted
        row stays EVICTED_KEEP_S, so a returning cookie can be told, then goes."""
        now = time.time() if now is None else now
        out = []

        def seen(row):
            return _ts(row.get("last_seen_at")) or 0.0

        def evict(wid, row, why):
            if os.path.isdir(self._world_dir(wid)):
                lock = self._lock(wid)
                if lock is None:
                    return False
                lock.close()
            row.update(state="evicted", evicted_at=utc_now(), evicted_why=why, bytes=0)
            out.append(wid)
            return True
        kept = [(wid, row) for wid, row in self.registry.items()
                if row.get("state") in ("parked", "stale") and wid not in self.open_worlds]
        for wid, row in kept:
            if now - seen(row) > self.world_ttl_s:
                evict(wid, row, "ttl")
        kept = sorted(((wid, row) for wid, row in kept if row.get("state") != "evicted"), key=lambda x: seen(x[1]))
        held = sum(row.get("bytes") or 0 for wid, row in self.registry.items() if row.get("state") == "open"
                   or wid in self.open_worlds)
        while kept and (held + sum(r.get("bytes") or 0 for _, r in kept) > self.worlds_max_bytes
                        or len(kept) > self.worlds_max):
            wid, row = kept.pop(0)
            if not evict(wid, row, "budget"):
                held += row.get("bytes") or 0  # held by someone: it stays, and counts
        for wid in [wid for wid, row in self.registry.items() if row.get("state") == "evicted"
                    and now - (_ts(row.get("evicted_at")) or now) > EVICTED_KEEP_S]:
            del self.registry[wid]
        return out

    async def _evict(self):
        victims = self._evictions()
        if victims:
            try:
                self._save_registry()
            except OSError as e:
                log(f"registry not written ({type(e).__name__}: {e})")
            await asyncio.to_thread(lambda: [shutil.rmtree(self._world_dir(v), ignore_errors=True) for v in victims])
            log(f"evicted {len(victims)} parked world(s): over the TTL or the disk budget")

    async def forget(self, cookie_wid: str) -> str | None:
        """POST /api/forget ("forget my village", PC-9): the world the cookie names, and every one it led to, deleted
        with its registry row. Refused (world_open) while one is open in a session."""
        chain, wid = [cookie_wid], cookie_wid
        for _ in range(NEXT_HOPS):
            nxt = (self.registry.get(wid) or {}).get("next")
            if not (isinstance(nxt, str) and WORLD_RE.fullmatch(nxt)) or nxt in chain:
                break
            chain.append(wid := nxt)
        locks = []
        try:
            for x in chain:
                if x in self.open_worlds:
                    return "world_open"
                if os.path.exists(self._world_dir(x)):
                    lock = self._lock(x)
                    if lock is None:
                        return "world_open"
                    locks.append(lock)
            gone = [x for x in chain if self.registry.pop(x, None) is not None or os.path.exists(self._world_dir(x))]
            if gone:
                self._save_registry()
                await asyncio.to_thread(lambda: [shutil.rmtree(self._world_dir(x), ignore_errors=True) for x in gone])
                log(f"forgot {len(gone)} world(s) at the visitor's word")
            return None
        finally:
            for lock in locks:
                lock.close()

    def _taken(self, sid: str) -> bool:
        return sid in self.worlds or sid in self.meta or os.path.exists(os.path.join(self.sessions_dir, sid))

    def mint(self) -> str:
        now = time.monotonic()
        for k in [k for k, t in self.minted.items() if now - t > SID_AGE] + list(self.minted)[:-1023]:
            self.minted.pop(k, None)
        while True:
            sid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(8)
            if sid not in self.minted and not self._taken(sid):
                self.minted[sid] = now
                return sid

    def reserve(self, cookie_sid: str | None, agent, name: str | None, cookie_wid: str | None = None) -> World | str:
        """A world's place, taken before anything awaits so --max-worlds holds. Its id is the visitor's cookie when
        it is one this gateway minted and nothing has used yet, else a fresh one. --resumable: the world itself is
        the one the aw_world cookie names (_take_world), or a refusal (world_open, body_taken) as a string."""
        w = World("", agent if type(agent) is int else None, name, started=time.monotonic(), started_at=utc_now())
        if self.resumable:
            why = self._take_world(w, cookie_wid, w.agent)
            if why:
                return why
        if cookie_sid is not None and SID_RE.fullmatch(cookie_sid) and cookie_sid in self.minted \
                and not self._taken(cookie_sid):
            sid = cookie_sid
            self.minted.pop(sid)
        else:
            sid = self.mint()
            self.minted.pop(sid)
        w.sid = sid
        w.dir = w.dir or os.path.join(self.sessions_dir, sid)
        self.worlds[sid] = w
        return w

    async def spawn(self, w: World, sess: "VisitorSession") -> str:
        """Copy the template and start w's asiimov.live: "ready" once it listens; "gone" when the browser left,
        "stopped" when the gateway is stopping, "failed" otherwise. --resumable: a parked world is reopened where
        it is instead, and either kind is held paused until the visitor's hello (--hold-until-inhabit)."""
        dst = w.dir or os.path.join(self.sessions_dir, w.sid)
        try:
            if not w.resumed:
                await asyncio.to_thread(copy_world, self.template, dst)
            if w.wid is not None and w.lock is None:
                w.lock = self._lock(w.wid)  # a new world's: taken before anything runs in it
                if w.lock is None:
                    raise OSError(f"{dst} is locked")
            L = Launcher(dst, self.agents, self.seed, self.sandbox, self.tps, self.paused,
                         os.path.join(dst, "live.log"), self.extra, start_tick=0, native=self.native,
                         core_v2=self.core_v2, hold=w.wid is not None,
                         keep_fds=(w.lock.fileno(),) if w.lock is not None else ())
            L.start()
        except OSError as e:
            log(f"world {w.sid}: could not start ({type(e).__name__}: {e})")
            return "failed"
        w.launcher = L
        log(f"world {w.sid}: asiimov.live starting on {L.url} (pid {L.proc.pid})")
        abort = asyncio.Event()
        ready = asyncio.ensure_future(L.wait_ready(self.live_wait, abort))
        stopped = asyncio.ensure_future(sess.stop_ev.wait())
        first = sess.first
        got = None
        try:
            while got is None:
                waits = [t for t in (ready, stopped, first) if t is not None]
                done, _ = await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
                if stopped in done:
                    got = "stopped"
                elif first is not None and first in done:
                    if first.cancelled() or first.exception() is not None or first.result()[0] == 8:
                        got = "gone"
                    first = None  # a message for the world: the relay sends it on
                elif ready in done:
                    got = "ready" if ready.result() else "failed"
        finally:
            if got != "ready":
                abort.set()
            stopped.cancel()
            await asyncio.gather(ready, stopped, return_exceptions=True)
        if got == "failed":
            log(f"world {w.sid}: asiimov.live did not come up (exit {L.proc.poll()}; see {L.live_log})")
        return got

    def end(self, w: World, reason: str):
        """Stop w's world (when its browser went, idled, ran out of time or the gateway stops) in a task of its
        own, which Gateway.stop waits for: never cancelled with the socket that ended it."""
        if w.ending:
            return
        w.ending = True
        w.end_reason = w.end_reason or reason
        t = asyncio.ensure_future(self._teardown(w))
        self.teardowns.add(t)
        t.add_done_callback(self.teardowns.discard)

    async def _teardown(self, w: World):
        try:
            if w.launcher is not None:
                await w.launcher.stop()
                log(f"world {w.sid}: stopped ({w.end_reason})")
                await self._record(w)
        except Exception as e:
            log(f"world {w.sid}: teardown failed ({type(e).__name__}: {e})")
        finally:
            self.worlds.pop(w.sid, None)
            if w.wid is not None:
                try:
                    await self._park(w)
                except Exception as e:
                    log(f"world {w.wid}: parking failed ({type(e).__name__}: {e})")
        victims = self.prunable()
        if victims:
            await asyncio.to_thread(lambda: [shutil.rmtree(v, ignore_errors=True) for v in victims])
            log(f"pruned {len(victims)} raw session run(s); their digests stay")

    async def _record(self, w: World):
        run_dir = w.dir or os.path.join(self.sessions_dir, w.sid)  # --resumable: the digest covers the world so far
        if os.path.exists(os.path.join(run_dir, "events.jsonl")):
            md = self._path(w.sid, ".md")
            try:
                summary = await asyncio.to_thread(write_digest, run_dir, md)
                log(f"world {w.sid}: digest {md} ({summary})")
            except Exception as e:
                log(f"world {w.sid}: digest failed ({type(e).__name__}: {e})")
        m = {"sid": w.sid, "agent": w.agent, "agent_name": w.agent_name, "started_at": w.started_at,
             "ended_at": utc_now(), "end_reason": w.end_reason, "feedback_pending": True,
             **({"world": w.wid, "resumed": w.resumed} if w.wid is not None else {})}
        try:
            await asyncio.to_thread(write_json, self._path(w.sid, ".meta.json"), m)
        except OSError as e:
            log(f"world {w.sid}: meta not written ({type(e).__name__}: {e})")
        self.meta[w.sid] = m  # after the file: a quick exit note's write can't be overtaken by this one

    def prunable(self) -> list[str]:
        """The oldest ended raw runs past --keep-sessions (never a world still running). Read on the event loop, so
        the set of running worlds can't change under it; a sid is never reused, so the list stays right."""
        try:
            names = sorted(n for n in os.listdir(self.sessions_dir) if SID_RE.fullmatch(n))
        except OSError:
            return []
        ended = [n for n in names if n not in self.worlds]
        return [os.path.join(self.sessions_dir, n) for n in ended[:max(0, len(ended) - self.keep_sessions)]]

    def pending(self, headers: dict) -> dict | None:
        """The caller's own ended session still waiting for its exit note, by its aw_sid cookie only."""
        sid = cookies(headers).get(SID_COOKIE, "")
        m = self.meta.get(sid) if SID_RE.fullmatch(sid) else None
        return m if m is not None and m.get("feedback_pending") is True else None

    def write_feedback(self, meta: dict, reason: str, note: str, skip: bool):
        sid = meta["sid"]
        write_json(self._path(sid, ".meta.json"), meta)
        if skip:
            return
        at = utc_now()
        write_json(self._path(sid, ".feedback.json"), {"sid": sid, "agent": meta.get("agent"),
                                                        "agent_name": meta.get("agent_name"), "reason": reason,
                                                        "note": note, "at": at}, 0o600)
        with open(self._path(sid, ".md"), "a", encoding="utf-8") as f:
            f.write(exit_note(reason, note, at))

    async def close(self):
        """Every world stopped and recorded."""
        self.stopping = True
        for w in list(self.worlds.values()):
            self.end(w, "gateway_stopping")
        while self.teardowns:
            ts = list(self.teardowns)
            await asyncio.gather(*ts, return_exceptions=True)
            self.teardowns.difference_update(ts)
            if self.teardowns:
                await asyncio.sleep(0)


class VisitorSession(Session):
    """--per-visitor: past the gateway's checks, a browser's hello starts a world of its own from the template, and
    the relay goes there with that world's token. Its going (or its silence) stops the world."""

    def __init__(self, gw: "Gateway", reader, writer, peer: str, sid: str | None, wid: str | None = None):
        super().__init__(gw, reader, writer, peer)
        self.sid = sid
        self.wid = wid  # --resumable: the aw_world cookie the upgrade came with
        self.world: World | None = None

    def _admit(self, hello: dict) -> str | None:
        gw, vis = self.gw, self.gw.visitors
        why = gw.policy.refuse(hello, invite_ok=self.invite_ok, inhabitant_busy=False,
                               open_sessions=len(gw.active))
        if why:
            return why
        if vis.stopping:
            return "gateway_stopping"
        if len(vis.worlds) >= vis.max_worlds:
            return "worlds_full"
        agent = hello.get("agent")
        if type(agent) is not int:
            return "bad_agent"
        if gw.observer is not None and gw.observer.villagers \
                and not any(v.get("id") == agent for v in gw.observer.villagers):
            return "bad_agent"
        name = gw.observer.name(agent) if gw.observer is not None else None
        got = vis.reserve(self.sid, agent, name, self.wid)
        if isinstance(got, str):
            return got  # --resumable: world_open (another tab has it) or body_taken (another seat in it)
        self.world = got
        return None

    async def _connect(self):
        def ping(d):
            self._touch()
            self._to_browser(10, d)
        self.state = "starting"
        self.first = asyncio.ensure_future(read_message(self.br, masked=True, max_size=MAX_UP, on_ping=ping,
                                                        on_pong=self._touch))
        got = await self.gw.visitors.spawn(self.world, self)
        if got == "ready":
            try:
                return await ws_connect(self.world.launcher.url, CONNECT_S)
            except BaseException:
                self._drop_first()
                raise
        self._drop_first()
        if got == "failed":
            self.world.end_reason = "start_failed"
            raise RuntimeError("the world did not start")
        self.world.end_reason = "browser_gone" if got == "gone" else self.stop_why[1]
        if got == "stopped":
            self._to_browser(8, close_payload(*self.stop_why))
            await self._linger(self.br, self.bw, CLOSE_WAIT_S)
        else:
            self.bw.close()
        return None, None

    def _drop_first(self):
        f, self.first = self.first, None
        if f is not None:
            if f.done():
                if not f.cancelled():
                    f.exception()
            else:
                f.cancel()

    def _rewrite(self, hello: dict) -> bytes:
        h = dict(hello)
        h["token"] = self.world.launcher.token
        return json.dumps(h).encode("utf-8")

    def _watchers(self) -> list:
        return [self._watch()]

    async def _watch(self):
        vis = self.gw.visitors
        while True:
            now = time.monotonic()
            idle = vis.idle_timeout - (now - self.last_input)
            life = vis.max_session_s - (now - self.world.started)
            if idle <= 0:
                return ("stop", 1001, "idle_timeout")
            if life <= 0:
                return ("stop", 1001, "session_limit")
            await asyncio.sleep(min(idle, life, 1.0))

    async def run(self):
        try:
            await super().run()
        finally:
            w = self.world
            if w is not None:
                e = self.end
                reason = ("browser_closed" if e[0] in ("browser_close", "browser_gone") else
                          e[2] if e[0] == "stop" else e[0]) if e is not None else "start_failed"
                self.gw.visitors.end(w, reason)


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


PLAN_PLACES = {"market": "at the market", "plaza": "at the plaza", "woods": "in the woods", "field": "at the field",
               "workshop": "at the workshop"}  # asiimov.contracts.PLAN_PLACES
PLAN_SAID = {"morning": "in the morning", "noon": "at noon", "afternoon": "in the afternoon", "dusk": "at dusk",
             "night": "at night"}  # asiimov.contracts.PLAN_SAID
PAID_GOOD = {"give_food": "food", "give_coin": "coin"}  # asiimov.invariants.PAID_GOOD: the good a give hands over


def _clause_when(c: dict, now: int, tpd: int = TICKS_PER_DAY, place_str: str | None = None) -> str:
    """A clause's time in the engine's words (asiimov.contracts.plan_x, sim_twoway.tw_x): a meeting's place and
    hour, never its grace deadline; tw="soon" by bedtime tomorrow; missed delivery with due=None when they next meet."""
    if c.get("due") is None and c.get("kind") != "come":
        return _when(None, now, tpd)
    p = place_str if place_str is not None else PLAN_PLACES.get(c.get("place"), "")
    tw = c.get("tw")
    if tw == "soon":
        w = _when(c.get("due"), now, tpd)
        return " ".join(x for x in (p, w) if x)
    at = c.get("at")
    if tw in ("hour", "day") and isinstance(at, int):
        days = at // tpd - now // tpd
        day = "today" if days == 0 else "tomorrow" if days == 1 else f"on Day {at // tpd + 1}"
        hour_ticks = max(1, tpd // 24)
        w = f"at {(at % tpd) // hour_ticks:02d}:00 {day}" if tw == "hour" else day
        return " ".join(x for x in (p, w) if x)
    if isinstance(at, int):
        days = at // tpd - now // tpd
        day = "today" if days == 0 else "tomorrow" if days == 1 else f"on Day {at // tpd + 1}"
        time = PLAN_SAID.get(c.get("time"))
        return " ".join(x for x in (p, f"{time} {day}" if time else day) if x)
    return _when(c.get("due"), now, tpd)


def _goods(what: dict) -> str:
    keys = ["food", "coin"] + sorted(k for k in what if k not in ("food", "coin", "things"))
    parts = [f"{what[k]} {k.replace('_', ' ')}" for k in keys if isinstance(what.get(k), int) and what[k] > 0]
    if not parts:
        return "something"
    if len(parts) == 1:
        return parts[0]
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _talk_state(tk, now: int, asleep: bool, near_ids) -> str | None:
    """A villager's last talk (tick, with whom) as it stands at `now`: "now" while it is recent (TALKING_TICKS), they
    are awake and the other is still awake beside them; "just" when it is recent but the two have parted (or the other
    sleeps); None otherwise (asleep, the talk not recent)."""
    if asleep or tk is None or not isinstance(tk[0], int) or now - tk[0] > TALKING_TICKS:
        return None
    return "now" if tk[1] in near_ids else "just"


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
        self.sick: set[int] = set()
        self.dosed: set[int] = set()
        # engine 154: what the goods stall last charged / paid (from receipts, never a guess) and who was last
        # turned away from a full work source
        self.market_buy: dict[str, int] = {}
        self.market_sell: dict[str, int] = {}
        self.market_tick: int | None = None
        self.work_busy: dict[int, dict] = {}
        self.last_talk: dict[int, tuple[int, int]] = {}
        self.last_deal: dict[int, tuple[int, int]] = {}
        self._seen_events: set[int] = set()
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

    @staticmethod
    def _loads(p: bytes):
        """The frame as a dict, or None when it isn't one or repeats a key (json refuses >4300-digit ints)."""
        def _unique(pairs):
            out = {}
            for k, v in pairs:
                if k in out:
                    raise ValueError("duplicate key")
                out[k] = v
            return out
        try:
            m = json.loads(p, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            return None
        return m if isinstance(m, dict) else None

    def feed(self, p: bytes):
        """Take one frame from the world. Never raises, whatever JSON arrives. A frame is a transaction: its whole
        structure is checked before anything changes, and one that is not what it claims to be (a container of the
        wrong type, a tick that is not one) leaves the state exactly as it was. Each event inside a good frame is
        its own transaction too: its fields are checked first, it is applied only if all are good, and only then
        is its id remembered, so a malformed event neither half-applies nor makes a later valid one look like a repeat."""
        try:
            self._feed(p)
        except Exception:  # noqa: BLE001 -- a hostile frame (1e999, NaN, wrong container types...) must not drop the link
            pass

    def _feed(self, p: bytes):
        g = TYPE_RE.match(p[:64])
        t = g.group(1).decode() if g else None
        if t == "welcome":
            self._welcome(p)
        elif t == "status":
            m = self._loads(p)
            if m is None or m.get("type") != t:
                return
            pz, tps, vt = m.get("paused"), m.get("tps"), m.get("view_tick")
            # all of it or none: a field that is present but not what it should be (a paused that is not a bool,
            # a tps that is not a finite speed, a view_tick that is not a tick) drops the frame. view_tick null or
            # absent leaves the clock; paused or tps absent reads as not told (None), as ever
            if (pz is not None and type(pz) is not bool) or (tps is not None and not safe_tps(tps)) \
                    or (vt is not None and not safe_tick(vt)):
                return
            self.paused, self.tps = pz, tps
            if vt is not None:
                self.view_tick = vt
        elif t in ("tick", "events"):
            m = self._loads(p)
            if m is None or m.get("type") != t:
                return
            events, view = m.get("events"), m.get("view")
            raw = view.get("agents") if isinstance(view, dict) else None
            # the whole frame or none of it: containers of the wrong type, and (a tick frame) a tick that is not a
            # tick or whose successor is not, drop it before anything changes. A tick frame with no "tick" key at all
            # applies its events and view without moving the clock. `events` / `view` absent or null read as not sent
            # (as ever; the server never sends either null); a view that has an `agents` key must have a list there
            # (an `agents: null` is not "nobody is anywhere": only `[]` clears the positions), while a view with no
            # `agents` key at all reads as an empty one, as ever
            if (events is not None and not isinstance(events, list)) \
                    or (view is not None and not isinstance(view, dict)) \
                    or (isinstance(view, dict) and "agents" in view and not isinstance(raw, list)):
                return
            clock = None
            if t == "tick" and "tick" in m:
                clock = clock_after(m["tick"])
                if clock is None:
                    return
            places = None
            if t == "tick" and view is not None:
                places = self._places(view)
                if not places and raw:
                    places = None  # a non-empty list of agents none of whom is usable places nobody: keep where everyone stood
            # everything checked: now apply
            if clock is not None:
                self.view_tick = clock  # the tick just stepped: the view is now past it
            for e in events or ():
                if isinstance(e, dict) and e.get("origin") != "mind":
                    try:
                        self._take(e)
                    except Exception:  # noqa: BLE001 -- one odd event never costs the rest of the frame
                        pass
            if places is not None:
                self.agents = places
                self.view_known = True

    def _welcome(self, p: bytes):
        """A welcome replaces the whole roster, so it is read to the end first; one that cannot be read (no roster
        container, a non-empty roster none of whose entries has a usable id, a view_tick that is not a tick) changes nothing."""
        m = self._loads(p)
        if m is None or m.get("type") != "welcome":
            return
        w, pop = m.get("world"), None
        if isinstance(w, dict):
            pop = w.get("population")
        raw, fams = (pop.get("agents"), pop.get("families", [])) if isinstance(pop, dict) else (None, None)
        if not isinstance(raw, list) or not isinstance(fams, list):
            return  # not a world we can read: keep what we had
        agents = [a for a in raw if isinstance(a, dict) and safe_id(a.get("id"))]
        if raw and not agents:
            return
        vt = m.get("view_tick")
        if vt is not None and not safe_tick(vt):
            return
        villagers = [{"id": a["id"], "name": clean_str(a.get("name")), "role": clean_str(a.get("role"))} for a in agents]
        by_id = {v["id"]: v for v in villagers}
        fam = {f["id"]: {"surname": clean_str(f.get("surname")) or "", "home": clean_str(f.get("home")) or ""}
               for f in fams if isinstance(f, dict) and safe_id(f.get("id"))}
        member_of = {a["id"]: a["family"] for a in agents if safe_id(a.get("family"))}
        tpd, eng = w.get("ticks_per_day"), m.get("engine")
        ticks_per_day = tpd if safe_id(tpd) and 0 < tpd <= TICK_MAX else None
        engine = eng if safe_id(eng) or clean_str(eng, 64) is not None else None
        paused, tps = m.get("paused"), m.get("tps")
        paused = paused if type(paused) is bool else None
        tps = tps if safe_tps(tps) else None
        # everything parsed: now apply
        self.villagers, self.by_id = villagers, by_id
        self.ticks_per_day = ticks_per_day
        self.engine, self.paused, self.tps = engine, paused, tps
        self.view_tick = vt
        self.up, self.error = True, None
        self.agents, self.view_known = {}, False
        self.fam, self.member_of = fam, member_of
        self.contracts, self.breaches, self.fires, self.sick, self.dosed = {}, {}, [], set(), set()
        self.market_buy, self.market_sell, self.market_tick, self.work_busy = {}, {}, None, {}
        self.last_talk, self.last_deal = {}, {}
        self._seen_events = set()
        if self._seed is not None and self._seed[0] == self.view_tick:
            self.agents, self.view_known = dict(self._seed[1]), True

    @staticmethod
    def _spot(x) -> bool:
        """A place as the engine names one ("market", "home_3"): a short string; None is "on the road"."""
        return x is None or (isinstance(x, str) and len(x) <= PLACE_MAX)

    @staticmethod
    def _tile(v) -> bool:
        """One coordinate of a map tile: a plain whole number, negative allowed (the workshop anchor is at [-14, 0])."""
        return type(v) is int and abs(v) <= TILE_MAX

    @staticmethod
    def _places(view: dict) -> dict:
        """Where each villager stands, from a view's `agents`; one with an unusable id (a bool, float, NaN, huge or
        negative number, or no id), a `place` that is not a short string or null, or a route whose `to` is not a short
        string, null or a tile [x, y], an `asleep` that is not a bool or null, or a `route` that is not null or an object is
        skipped, not the whole view. Only a place name is kept as where the walk goes."""
        out = {}
        raw = view.get("agents")
        for a in raw if isinstance(raw, list) else ():
            if not isinstance(a, dict) or not safe_id(a.get("id")):
                continue
            r, asleep = a.get("route"), a.get("asleep")
            if not (r is None or isinstance(r, dict)) or not (asleep is None or type(asleep) is bool):
                continue  # the engine's view sends a route that is null or a dict, and asleep as a bool
            to = r.get("to") if isinstance(r, dict) else None
            if not Observer._spot(a.get("place")) or not (
                    Observer._spot(to) or (isinstance(to, list) and len(to) == 2 and all(Observer._tile(v) for v in to))):
                continue
            out[a["id"]] = {"place": a.get("place"), "asleep": bool(asleep), "route_to": to if isinstance(to, str) else None}
        return out

    def seed(self, view: dict) -> None:
        """Where everyone stood when --launch's warm-up left the world paused: a paused world sends no tick."""
        self._seed = (int(view["tick"]), self._places(view))

    @staticmethod
    def _what(w) -> dict | None:
        """A clause's goods as the engine writes them: counts of goods (plain whole numbers) and, under `things`, the
        list of item ids handed over; anything else is not a clause's goods. Returned as a copy."""
        if not isinstance(w, dict):
            return None
        out = {}
        for g, n in w.items():
            if clean_str(g, 40) is None:
                return None
            if g == "things":
                if not isinstance(n, list) or len(n) > WHAT_THINGS_MAX or not all(safe_id(i) for i in n):
                    return None
                out[g] = list(n)
            elif safe_id(n):
                out[g] = n
            else:
                return None
        return out

    @staticmethod
    def _clause(c) -> dict | None:
        """One contract clause as the status page may hold it, or None when any field is not what the engine writes."""
        if not isinstance(c, dict):
            return None
        raw = c.get("what")  # absent or null reads as no goods (as ever); anything else must be the goods dict itself
        what = Observer._what({} if raw is None else raw)
        if what is None:
            return None
        out = {"by": c.get("by"), "to": c.get("to"), "kind": c.get("kind"), "what": what,
               "due": c.get("due"), "state": c.get("state", "open")}
        if any(out[x] is not None and not safe_id(out[x]) for x in ("by", "to")) \
                or (out["kind"] is not None and clean_str(out["kind"], 40) is None) \
                or (out["due"] is not None and not safe_tick(out["due"])) or clean_str(out["state"], 40) is None:
            return None
        for x, ok in (("at", safe_tick), ("place", lambda v: clean_str(v, 40) is not None),
                      ("time", lambda v: clean_str(v, 40) is not None), ("mine", lambda v: type(v) is bool or safe_id(v)),
                      ("tw", lambda v: clean_str(v, 40) is not None), ("owner", safe_id),
                      ("after", safe_id)):  # Engine 158 (F-B): a pay clause dated after the work clause it names
            if c.get(x) is not None:
                if not ok(c[x]):
                    return None
                out[x] = c[x]
        return out

    # what an event may change, by name: copied before it applies so a failure part-way leaves nothing behind
    # (defense in depth: every callable _prepare returns is built not to raise)
    _SNAP = ("held", "held_since", "market_tick", "fires", "sick", "dosed", "market_buy", "market_sell", "work_busy",
             "last_talk", "last_deal")

    def _take(self, e: dict):
        """One event, validated whole and then applied (see _prepare); its id is remembered only once it applied."""
        eid = e.get("id")
        if eid is not None and not safe_id(eid):
            return  # an event id is a plain whole number or absent
        if eid is not None and eid in self._seen_events:
            return
        d, k = e.get("data"), e.get("kind")
        if d is None:
            d = {}  # absent or null: no data. Any other container that is not a dict is not an event's data
        elif not isinstance(d, dict):
            return
        if k is not None and not isinstance(k, str):
            return
        op = self._prepare(e, eid, k, d)
        if op is None:
            return
        pay = None
        if d.get("toward") is not None or d.get("pays") is not None:
            # a give paid toward a clause is always a receipt and says both where and how much (Contracts._pay): any
            # non-receipt, one without the other, or either one malformed drops the whole event (id not remembered)
            if k != "receipt":
                return
            pay = self._pay_plan(e, d)
            if pay is None:
                return
        self._apply(k, pay, op, eid)

    def _apply(self, k, pay, op, eid):
        """The payment, the event's own effect and its id go in together, or (an exception no check foresaw) not at all."""
        deep = pay is not None or k in ("contract", "kept", "breach", "missed", "mended")
        snap = {n: copy.copy(getattr(self, n)) for n in self._SNAP}
        if deep:
            snap["contracts"], snap["breaches"] = copy.deepcopy(self.contracts), copy.deepcopy(self.breaches)
        try:
            if pay is not None:
                pay()
            op()
        except Exception:  # noqa: BLE001
            for n, v in snap.items():
                setattr(self, n, v)
            return
        if eid is not None:
            self._seen_events.add(eid)

    def _prepare(self, e: dict, eid, k, d: dict):
        """Check everything event `e` will use, without changing anything: a callable that applies it (and cannot
        raise: every key and number it will touch is checked here), or None to drop it (a field that is not what the
        engine writes). An event of no use here (a kind or action nobody reads) is a valid no-op that is remembered."""
        tick = e.get("tick")
        if tick is not None and not safe_tick(tick):
            return None  # a tick is a tick or absent, whatever the kind
        actor = e.get("actor")
        if k == "possess":
            held = d.get("agent", actor)
            if not safe_id(held):
                return None
            return lambda: self._hold(held, tick)
        if k == "release":
            return lambda: self._hold(None, tick)
        if k == "contract":
            parties, clauses = d.get("parties", []), d.get("clauses", [])
            if not safe_id(eid) or not isinstance(parties, list) or not all(safe_id(x) for x in parties) \
                    or not isinstance(clauses, list):
                return None
            cl = [self._clause(c) for c in clauses]
            if any(c is None for c in cl):
                return None
            return lambda: self.contracts.__setitem__(eid, {"parties": list(parties), "clauses": cl})
        if k in ("kept", "breach", "missed"):
            cid, i = d.get("contract"), d.get("clause")
            if not safe_id(cid) or not safe_id(i):
                return None
            rec = self.contracts.get(cid)
            if rec is None or i >= len(rec["clauses"]):
                return lambda: None  # a contract or clause this observer never saw (it joined late): valid, nothing to change
            if k == "missed":
                due, pay_due = d.get("due"), d.get("pay_due")  # Engine 158 (F-B): the coin dated after work moves too
                if due is not None and not safe_tick(due) or pay_due is not None and not safe_tick(pay_due):
                    return None
                c = rec["clauses"][i]
                if isinstance(c.get("due"), int) and isinstance(due, int):
                    if due < c["due"]:
                        return None
                    if isinstance(c.get("at"), int) and not safe_tick(c["at"] + due - c["due"]):
                        return None
                return lambda: self._missed(rec, c, due, i, pay_due)
            if k == "breach" and (not safe_id(eid) or not (actor is None or safe_id(actor))
                                  or not (d.get("to") is None or safe_id(d.get("to")))
                                  or not (d.get("voids") is None or safe_id(d.get("voids")))
                                  or not (d.get("pay_void") is None or safe_id(d.get("pay_void")))):
                return None
            return lambda: self._ended(rec, cid, i, k, eid, actor, d)
        if k == "mended":
            b = d.get("breach")
            if not safe_id(b):
                return None
            return lambda: self.breaches[b].__setitem__("mended", True) if b in self.breaches else None
        if k == "fire":
            fam = d.get("family")
            if tick is None or not (fam is None or safe_id(fam)):
                return None
            return lambda: self.fires.append((tick, fam))
        if k == "spent" and not (d.get("on") is None or isinstance(d.get("on"), str)):
            return None  # what a spend was on is named in a string (or not at all), never a list, number or bool
        if k in ("sick", "recover") or (k == "spent" and d.get("on") == "sick"):
            if not safe_id(actor):
                return None
            if k == "sick":
                return lambda: self.sick.add(actor)
            if k == "spent":
                return lambda: self.dosed.add(actor)
            return lambda: (self.sick.discard(actor), self.dosed.discard(actor))
        if k == "receipt":
            return self._receipt_plan(e, d)
        if k == "sell_good":
            p = self._stall_parse(d, "sell")
            return None if p is None else (lambda: self._stall_set(tick, "sell", p))
        if k in TALK_KINDS:
            o = d.get("with", d.get("to"))
            if not (safe_id(actor) and safe_id(o)):
                return None
            return lambda: (self.last_talk.__setitem__(actor, (tick, o)), self.last_talk.__setitem__(o, (tick, actor)))
        if k == "deal":
            a, o, ok = d.get("from"), d.get("to"), d.get("ok")
            if not (safe_id(a) and safe_id(o)) or not (ok is None or type(ok) is bool):
                return None
            if ok is not True:
                return lambda: None  # a refused deal (or one that says nothing of it) is a valid event that moves no one's last deal
            return lambda: (self.last_deal.__setitem__(a, (tick, o)), self.last_deal.__setitem__(o, (tick, a)))
        return lambda: None  # a kind nobody here reads (its toward/pays, if any, still count)

    def _hold(self, held, since):
        self.held, self.held_since = held, since

    @staticmethod
    def _missed(rec: dict, c: dict, due, i: int | None = None, pay_due=None):
        if isinstance(c.get("at"), int) and isinstance(due, int) and isinstance(c.get("due"), int):
            c["at"] += due - c["due"]  # plans-1: the same hour, a day on
        for x in rec["clauses"]:  # plans-2a: the player's half follows the villager's hour
            if x is not c and x.get("mine") and x["state"] == "open":
                if "at" in c:
                    x["at"] = c["at"]
                x["due"] = due
            if pay_due is not None and x is not c and x.get("after") == i and x["state"] == "open":
                x["due"] = pay_due  # Engine 158 (F-B): the coin promised after the work, a slot after it again
        c["due"] = due

    def _ended(self, rec: dict, cid: int, i: int, k: str, eid, actor, d: dict):
        c = rec["clauses"][i]
        c["state"] = "done" if k == "kept" else "broken"
        if k == "breach":
            self.breaches[eid] = {"by": actor, "to": d.get("to"), "mended": False}
            for j in (d.get("voids"), d.get("pay_void")):  # the player's half of the meeting this breach leaves
                # void, and (Engine 158, F-B) the coin promised after broken work: owed no more
                if type(j) is int and 0 <= j < len(rec["clauses"]):
                    rec["clauses"][j]["state"] = "void"
        if not any(x["state"] == "open" for x in rec["clauses"]):
            del self.contracts[cid]

    @staticmethod
    def _stall_parse(d: dict, side: str, multi: bool = False):
        """A unit's price at the goods stall, as the engine's own receipt states it: what a buyer paid per unit,
        or what the stall paid for the one unit sold to it, as (good, unit price); None when the receipt is not what
        the stall writes (anything not in plain whole numbers, a bool is not one, a buy that doesn't split into whole
        coins per unit, a sale of other than one unit, or an odd good)."""
        goods, coin = d.get("goods"), d.get("coin")
        if not isinstance(goods, dict) or len(goods) != 1 or type(coin) is not int or not 1 <= coin <= STALL_COIN_MAX:
            return None
        (g, n), = goods.items()
        if not isinstance(g, str) or not GOOD_RE.fullmatch(g) or type(n) is not int or not 1 <= n <= STALL_UNITS_MAX:
            return None
        if side == "buy":
            # the player's `buy_at_stall` is exactly one unit (invariants); only a villager's `stall_buy` receipt may
            # carry several, and then the coin is n whole prices
            if (not multi and n != 1) or coin % n:
                return None
            return g, coin // n
        return (g, coin) if n == 1 else None

    def _stall_set(self, tick, side: str, parsed):
        g, unit = parsed
        book = self.market_buy if side == "buy" else self.market_sell
        if g not in book and len(book) >= STALL_GOODS_MAX:
            return
        book[g] = unit
        if tick is not None:
            self.market_tick = tick

    def _receipt_plan(self, e: dict, d: dict):
        """A receipt may tell a stall price (a stall buy or sell that went through) or that a work source had no room.
        One that says so but is not what the engine writes is dropped whole (None: nothing applies, its id is not
        remembered, so a corrected one with the same id still lands); any other receipt is of no use here and applies
        as nothing (a work receipt that is neither a refusal for no room nor a success included)."""
        act, a, ok, tick = d.get("action"), e.get("actor"), d.get("ok"), e.get("tick")
        if not (act is None or isinstance(act, str)) or not (ok is None or type(ok) is bool):
            return None  # a receipt names its action in a string and says whether it went through with a bool
        if ok is True and act in STALL_BUY_ACTIONS:
            p = self._stall_parse(d, "buy", multi=act == "stall_buy")
            return None if p is None else (lambda: self._stall_set(tick, "buy", p))
        if ok is True and act == "sell_at_stall":
            p = self._stall_parse(d, "sell")
            return None if p is None else (lambda: self._stall_set(tick, "sell", p))
        if act == "work_at":
            why = d.get("why")
            if ok is False and not (why is None or isinstance(why, str)):
                return None
            refused = ok is False and why == "no room"
            if not (refused or ok is True):
                return lambda: None  # too far, not enough, a wrong source...: nothing to show
            if not safe_id(a) or (refused and tick is None):
                return None
            known = not self.by_id or a in self.by_id  # resolved now: an actor off the roster changes nothing
            src, kind = d.get("source"), d.get("kind")
            if refused and not ((src is None or safe_id(src)) and (kind is None or (
                    isinstance(kind, str) and KIND_RE.fullmatch(kind)))):
                return None  # a source or a kind that is not what the engine names: the refusal is not shown half-told
            busy = {"kind": kind, "source": src, "tick": tick}
            if not known:
                return lambda: None
            if ok is True:
                return lambda: self.work_busy.pop(a, None)
            return lambda: self.work_busy.__setitem__(a, busy)
        return lambda: None

    def market(self) -> dict | None:
        """The goods stall's last seen buy price and sell payout per good, or None before any receipt told one."""
        if not (self.market_buy or self.market_sell):
            return None
        out = {"buy": dict(sorted(self.market_buy.items())), "sell": dict(sorted(self.market_sell.items()))}
        if self.market_tick is not None:
            out["as_of"] = self.market_tick
        out["note"] = "last prices seen at the stall: buy = what you pay, sell = what the stall pays you"
        return out

    @staticmethod
    def _paid_good(d: dict, what: dict):
        """The good a payment receipt hands over: the give's own (PAID_GOOD), else the one good of the clause that the
        receipt's `gives` or its own keys name, else the only one of food and coin it names; None when it names none."""
        g = PAID_GOOD.get(d["action"]) if isinstance(d.get("action"), str) else None
        if g is None and isinstance(d.get("gives"), dict):
            hits = [k for k, v in d["gives"].items() if k != "things" and type(v) is int and v > 0 and k in what]
            if len(hits) == 1:
                g = hits[0]
        if g is None:
            hits = [k for k in what if k in d]
            if len(hits) == 1:
                g = hits[0]
        if g is None:
            named = {"food", "coin"} & set(d)
            g = next(iter(named)) if len(named) == 1 else None
        return g

    @staticmethod
    def _counts_ok(d: dict, g) -> bool:
        """The goods counts a payment receipt shows, wherever they sit, are what the engine writes: its own `food`,
        `coin` and the paid good's key (when present and not null) a plain whole number (a bool, a string, an infinity
        or a negative is not one), and `gives` (when present) a dict of counts, with `things` a list of item ids."""
        for k in ("food", "coin", g):
            if k is not None and d.get(k) is not None and not safe_id(d[k]):
                return False
        gives = d.get("gives")
        if gives is None:
            return True
        if not isinstance(gives, dict):
            return False
        for k, n in gives.items():
            if clean_str(k, 40) is None:
                return False
            if k == "things":
                if not isinstance(n, list) or len(n) > WHAT_THINGS_MAX or not all(safe_id(i) for i in n):
                    return False
            elif not safe_id(n):
                return False
        return True

    def _pay_plan(self, e: dict, d: dict):
        """part B: a give paid toward a clause (a receipt's `toward`, [contract, clause]) owes `pays` of its good less
        (asiimov.contracts._left, invariants.Debts); a count paid in full is left out. The engine writes `toward`
        and `pays` together on a give that went through (Contracts._pay: ok True, `to` the one it paid, its count of the
        good n, pays = min(n, what the clause still owes of the good), the clause one its giver owes that one, picked
        only while it owes some of that good, so 1 <= pays <= n and pays <= what is owed). So all of it must be what
        the engine writes: `ok` True; `toward` and `pays` plain whole numbers (a bool is not one); every count the
        receipt shows (the give's own, or under `gives`) a plain whole number, the paid good's present when the give
        is a give_food or give_coin; `to` (when named) the clause's creditor and the actor (when named) its debtor,
        where the clause is known here; and `pays` exactly min(moved, owed) where both are known (else no more than
        either that is). None when any of that fails, which drops the whole event (no effect, id not remembered, so a
        corrected one with the same id lands); else a callable that applies the payment, a no-op when it reaches no
        clause here (an unknown contract, a clause or good it can't name)."""
        tw, pays = d.get("toward"), d.get("pays")
        if not (isinstance(tw, list) and len(tw) == 2 and all(safe_id(x) for x in tw) and safe_id(pays)) or pays < 1:
            return None
        if d.get("ok") is not True:
            return None  # a payment is a give that went through (a refused one carries no toward)
        for who in (d.get("to"), e.get("actor")):
            if who is not None and not safe_id(who):
                return None
        rec = self.contracts.get(tw[0])
        i = tw[1]
        reach = rec is not None and 0 <= i < len(rec["clauses"])
        clause = rec["clauses"][i] if reach else None
        what = dict(clause["what"]) if reach else {}
        g = self._paid_good(d, what)
        if not self._counts_ok(d, g):
            return None
        if reach:
            for who, owner in ((d.get("to"), clause.get("to")), (e.get("actor"), clause.get("by"))):
                if who is not None and owner is not None and who != owner:
                    return None  # paid to, or by, someone the clause is not between
        if g is not None and g != "things":
            gives = d.get("gives")
            direct = d.get(g)
            from_gives = gives.get(g) if isinstance(gives, dict) else None
            if direct is not None and from_gives is not None and direct != from_gives:
                return None  # contradictory moved counts between top-level key and gives
            if direct is None and d.get("action") in PAID_GOOD:
                return None  # a give_food or give_coin always says how much it moved at top level
            moved = direct if direct is not None else from_gives
            owes = what.get(g, 0) if reach and type(what.get(g, 0)) is int else None
            if moved is not None and pays > moved:
                return None  # more counted than the receipt shows handed over
            if owes is not None and pays > owes:
                return None  # more counted than the clause owes of it
            if moved is not None and owes is not None and pays != min(moved, owes):
                return None  # the engine counts all it can: a give of 2 against 2 owed pays 2
        if not reach or g is None or g == "things" or type(what.get(g, 0)) is not int:
            return lambda: None
        what[g] = what.get(g, 0) - pays
        left = {x: n for x, n in what.items() if x == "things" or n > 0}
        return lambda: clause.__setitem__("what", left)

    def _clause_place(self, c: dict) -> str:
        """Where a clause's meeting or delivery sits in words (sim_twoway.tw_x): map place or owner's home."""
        pl = c.get("place")
        if pl is None:
            return ""
        if pl in PLAN_PLACES:
            return PLAN_PLACES[pl]
        if isinstance(pl, str) and pl.startswith("home_"):
            owner = c.get("owner") if isinstance(c.get("owner"), int) else next(
                (i for i in (c.get("to"), c.get("by"))
                 if isinstance(i, int) and self.fam.get(self.member_of.get(i), {}).get("home") == pl),
                None)
            if isinstance(owner, int) and owner in self.by_id and self.by_id[owner].get("name"):
                return f"at {self.by_id[owner]['name']}'s home"
            for f in self.fam.values():
                if f.get("home") == pl and f.get("surname"):
                    return f"at the {f['surname']} home"
            return "at their home"
        return f"at the {pl}"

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
        sleepers = sum(1 for o, a in self.agents.items()
                       if o != aid and place is not None and a.get("place") == place and a.get("asleep"))
        company = len(near_ids)
        facts, tags = [], []
        day = now // TICKS_PER_DAY

        def nm(x):
            return (self.by_id.get(x) or {}).get("name") or f"villager {x}"
        open_ = [c for rec in self.contracts.values() for c in rec["clauses"] if c["state"] == "open"]
        for c in open_:
            if c["by"] == aid:
                when = _clause_when(c, now, place_str=self._clause_place(c))
                verb = "meet" if "at" in c and c.get("tw") != "soon" else "visit"
                facts.append(f"promised to {verb} {nm(c['to'])} {when}" if c["kind"] == "come"
                             else f"owes {nm(c['to'])} {_goods(c['what'])} {when}")
                tags.append("owes")
        for c in open_:
            if c["to"] == aid and c["by"] != aid:
                when = _clause_when(c, now, place_str=self._clause_place(c))
                verb = "meet" if "at" in c and c.get("tw") != "soon" else "visit"
                facts.append(f"{nm(c['by'])} promised to {verb} them {when}"
                             if c["kind"] == "come" else f"{nm(c['by'])} owes them {_goods(c['what'])} {when}")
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
        ill_self = aid in self.sick
        ill_kin = sorted((m for m, f in self.member_of.items() if f == fid and m != aid and m in self.sick), key=lambda m: (m in self.dosed, m)) if fid is not None else []
        if ill_self:
            facts.append("sick today — took a remedy, recovering" if aid in self.dosed else "sick today")
            tags.append("sick")
        elif ill_kin:
            facts.append(f"{nm(ill_kin[0])} in their family is sick"
                         + (" — took a remedy, recovering" if ill_kin[0] in self.dosed else ""))
            tags.append("kin_sick")
        dl = self.last_deal.get(aid)
        if dl is not None and isinstance(dl[0], int) and dl[0] // TICKS_PER_DAY == day:
            facts.append(f"made a deal with {nm(dl[1])} today")
            tags.append("dealt")
        tk = self.last_talk.get(aid)
        talk = _talk_state(tk, now, asleep, near_ids)
        if talk == "now":
            facts.append(f"talking with {nm(tk[1])}")
            tags.append("talking")
        elif talk == "just":
            facts.append(f"spoke with {nm(tk[1])} just now")
            tags.append("spoke")  # a talk this recent, the two since parted
        facts.append(("Nobody else here" if not sleepers else "Nobody else awake here") if company == 0
                     else ("1 person nearby" if company == 1 else f"{company} people nearby"))
        if company >= 1:
            tags.append("company")
        facts = facts[:4]
        you = self._you(aid, now, place, asleep, me.get("route_to"), near_ids, open_, fid, burned, dl, tk, nm, sleepers,
                        ill_self, ill_kin)
        stakes = you[1:]
        out = {"id": aid, "name": v.get("name"), "role": v.get("role"), "awake": bool(me) and not asleep,
               "place": place, "where": where, "company": company, "near": [nm(o) for o in near_ids[:4]],
               "tags": tags, "facts": facts, "line": " · ".join([where, *facts][:4]),
               "hook": stakes[0] if stakes else you[0], "you": " ".join(you[:3])}
        wb = self.work_busy.get(aid)
        if wb is not None and isinstance(wb.get("tick"), int) and 0 <= now - wb["tick"] <= WORK_BUSY_TICKS:
            kind = wb.get("kind")
            out["work_busy"] = {"kind": kind, "source": wb.get("source"), "tick": wb["tick"],
                                "text": f"No room at that {kind if isinstance(kind, str) else 'source'} when they last tried"
                                        " — try another or wait for a spot."}
        return out

    def _you(self, aid, now, place, asleep, route_to, near_ids, open_, fid, burned, dl, tk, nm, sleepers=0,
             ill_self: bool = False, ill_kin: list[int] | None = None) -> list[str]:
        """The same public record, said to whoever would step into this villager: where you'd stand and with whom,
        then what is at stake for you, most pressing first. Whole sentences, full names (first names repeat)."""
        at = self._place_words(aid, place) if place is not None else None
        if asleep:
            first = f"You're asleep at {at}."
        elif place is None:
            to = self._place_words(aid, route_to) if route_to else None
            first = "You're out walking." if to is None else "You're walking home." if to == "home" else \
                f"You're walking to {to}."
        elif not near_ids:  # alone only with nobody else there at all: a sleeper is someone
            first = f"You're alone at {at}." if not sleepers else f"You're the only one awake at {at}."
        else:
            ns = [nm(o) for o in near_ids]
            who = (ns[0] if len(ns) == 1 else f"{', '.join(ns[:-1])} and {ns[-1]}" if len(ns) <= 3
                   else f"{', '.join(ns[:2])} and {len(ns) - 2} others")
            first = f"You're at {at} with {who}."
        out = [first]
        for c in open_:
            if c["by"] == aid:
                when = _clause_when(c, now, place_str=self._clause_place(c)).replace("when they next meet", "when you next meet")
                verb = "meet" if "at" in c and c.get("tw") != "soon" else "visit"
                out.append(f"You promised to {verb} {nm(c['to'])} {when}."
                           if c["kind"] == "come" else f"You owe {nm(c['to'])} {_goods(c['what'])} {when}.")
        for c in open_:
            if c["to"] == aid and c["by"] != aid:
                when = _clause_when(c, now, place_str=self._clause_place(c)).replace("when they next meet", "when you next meet")
                verb = "meet" if "at" in c and c.get("tw") != "soon" else "visit"
                out.append(f"{nm(c['by'])} promised to {verb} you {when}."
                           if c["kind"] == "come" else f"{nm(c['by'])} owes you {_goods(c['what'])} {when}.")
        for b in self.breaches.values():
            if not b["mended"] and b["by"] == aid:
                out.append(f"You broke a promise to {nm(b['to'])}.")
            elif not b["mended"] and b["to"] == aid:
                out.append(f"{nm(b['by'])} broke a promise to you.")
        if any(x in (0, 1) for x in burned):
            out.append("A fire burned your family's food " + ("today." if 0 in burned else "yesterday."))
        if ill_self:
            out.append("You're sick and still recovering." if aid in self.dosed
                       else "You're sick — a remedy helps you recover sooner.")
        elif ill_kin:
            out.append(f"{nm(ill_kin[0])} in your family is sick and still recovering." if ill_kin[0] in self.dosed
                       else f"{nm(ill_kin[0])} in your family is sick — a remedy helps them recover sooner.")
        if dl is not None and isinstance(dl[0], int) and dl[0] // TICKS_PER_DAY == now // TICKS_PER_DAY:
            out.append(f"You made a deal with {nm(dl[1])} today.")
        talk = _talk_state(tk, now, asleep, near_ids)
        if talk == "now":
            out.append(f"You're talking with {nm(tk[1])}.")
        elif talk == "just":
            out.append(f"You spoke with {nm(tk[1])} a moment ago.")
        return out

    def suggested(self, now: int, held: int | None, pinned: int | None,
                  spots: dict[str, dict] | None = None) -> list[dict]:
        """Up to four awake villagers with the most at stake right now (none when the page pins one)."""
        if pinned is not None or not self.view_known:
            return []
        w = {"owes": 4, "owed": 4, "broke": 3, "wronged": 3, "fire": 3, "sick": 3, "kin_sick": 3,
             "dealt": 2, "talking": 1, "spoke": 1}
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
                 ping_s: float = PING_S, pong_timeout_s: float = PONG_TIMEOUT_S, visitors: Visitors | None = None):
        self.upstream, self.policy, self.build = upstream, policy, build
        self.visitors = visitors  # --per-visitor; then `observer` is the template's baseline, never started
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
        # --per-visitor, listening while its template warms: {"tick", "target"} (tick None until Launcher.warm says);
        # every path but /healthz is a 503 (_warming) until serve_visitors clears it. Never set again after that.
        self.warming: dict | None = None

    def warm_progress(self, tick: int, target: int):
        """Launcher.warm's word on how far the template has got, for the 503 page while it warms."""
        if self.warming is not None:
            self.warming = {"tick": tick, "target": target}

    def serve_visitors(self, visitors: Visitors, baseline: Observer):
        """--per-visitor's template is warm: from the next request on, the start page reads `baseline` and each hello
        starts a world from the template. One step with no await in it, so no request sees visitors without their
        baseline, or a gateway still warming with either."""
        self.visitors, self.observer, self.warming = visitors, baseline, None

    async def start(self, host: str = "127.0.0.1", port: int = 8080) -> int:
        self.listen_host = host
        self.server = await asyncio.start_server(self._handle, host, port, limit=1 << 16)
        self.listen_port = self.server.sockets[0].getsockname()[1]
        if self.observer is not None and self.visitors is None:
            self.observer.start()
        return self.listen_port

    async def stop(self):
        if self.visitors is not None:
            self.visitors.stopping = True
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
        conns = list(self.conns)
        for t in conns:
            t.cancel()
        if self.visitors is not None:
            await asyncio.gather(*conns, return_exceptions=True)  # each schedules its world's teardown as it ends
            await self.visitors.close()

    # -- status
    def status(self, headers: dict) -> dict:
        p = self.policy
        ok = p.invite_ok(headers)
        if p.invite is not None and not ok:
            return {"gateway": {"invite": True, "invite_ok": False}}
        ob = self.observer
        vis = self.visitors
        held = ob.held if (ob is not None and vis is None) else None
        web = next((s for s in self.active if s.scope == "inhabitant" and s.agent == held), None)
        who = ({str(v["id"]): ob.situation(v["id"], ob.view_tick or 0) for v in ob.villagers}
               if (ob and ob.view_known) else {})
        out = {
            "gateway": {"version": VERSION, "allow_god": p.allow_god, "agent": p.agent,
                        "default_agent": self.default_agent, "invite": p.invite is not None, "invite_ok": ok,
                        "build": self._build_sha()},
            "upstream": {"url": safe_url(self.upstream) if vis is None else None,
                         "up": ob.up if ob is not None else None,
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
        mk = ob.market() if ob is not None and hasattr(ob, "market") else None
        if mk is not None:
            out["market"] = mk
        if vis is not None:
            n = len(vis.worlds)
            out["worlds"] = {"active": n, "max": vis.max_worlds, "full": n >= vis.max_worlds}
            fb = vis.pending(headers)
            if fb is not None:
                out["feedback_pending"] = {"session": fb["sid"], "agent": fb.get("agent"),
                                           "agent_name": fb.get("agent_name")}
            village = vis.village(headers)
            if village is not None:
                out["village"] = village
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
        if self.warming is not None and req.path != "/healthz":  # read after the head: one check, no await before it
            await self._warming(writer, req)
            return
        if req.method == "POST" and req.path == "/api/feedback" and self.visitors is not None:
            await self._feedback(reader, writer, req)
            return
        if req.method == "POST" and req.path == "/api/forget" and self.visitors is not None \
                and self.visitors.resumable:
            await self._forget(reader, writer, req)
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
                await self._static(writer, req, "index.html", head_only, self._sid_cookie(req))
        elif path.startswith("/play/"):
            await self._static(writer, req, path[len("/play/"):], head_only)
        elif path == "/ws" and req.method == "GET":
            await self._ws(reader, writer, req)
        elif path == "/api/status":
            body = dumps_status(self.status(req.headers))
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
        head = f"HTTP/1.1 {status} {STATUS.get(status, 'Status')}\r\n" + "".join(  # a list: the header once per item
            f"{k}: {x}\r\n" for k, v in h.items() for x in (v if isinstance(v, list) else [v]))
        writer.write((head + "\r\n").encode("latin-1"))
        if body and not head_only and status != 304:
            writer.write(body)
        await writer.drain()

    async def _warming(self, writer, req: Request):
        """While --per-visitor's template warms, every path but /healthz: a 503 that says how far it has got and when
        to ask again (Retry-After; the page reloads itself then). /ws gets no upgrade, so no socket reaches a
        world that is still warming; /api/status gets the same words as text."""
        w = self.warming or {}
        tick, target = w.get("tick"), w.get("target")
        what = (f"Warming village: tick {tick} of {target}" if safe_tick(tick) and safe_tick(target) and target > 0
                else "Warming village template...")
        h = {"Retry-After": str(WARM_RETRY_S), "Cache-Control": "no-store"}
        head_only = req.method == "HEAD"
        if req.method in ("GET", "HEAD") and req.path in ("/", "/play", "/play/"):
            nonce = secrets.token_urlsafe(16)
            body = WARMING_PAGE.replace("{{NONCE}}", nonce).replace("{{GAME_TITLE}}", GAME_TITLE).replace(
                "{{RETRY}}", str(WARM_RETRY_S)).replace("{{STATUS}}", what).encode()
            await self._respond(writer, 503, {**h, "Content-Type": "text/html; charset=utf-8",
                                              "Content-Security-Policy": f"default-src 'none'; style-src 'nonce-{nonce}'"},
                                body, head_only)
        else:
            await self._respond(writer, 503, {**h, "Content-Type": "text/plain; charset=utf-8"},
                                (what + "\n").encode(), head_only)

    def _secure(self, req: Request) -> bool:
        """Whether this request came over HTTPS (a proxy's word, or a public https url's Host): cookies get Secure."""
        req_host = host_key(req.headers.get("x-forwarded-host", "").split(",")[0] or req.headers.get("host", ""))
        return req.headers.get("x-forwarded-proto", "").lower() == "https" or req_host in self.public_https_origins

    def _sid_cookie(self, req: Request) -> dict | None:
        """--per-visitor: a fresh session id for an invited visitor entering, which names the world they get."""
        if self.visitors is None or req.method != "GET" or "inhabit" not in req.query \
                or not self.policy.invite_ok(req.headers):
            return None
        sid = self.visitors.mint()
        secure = "; Secure" if self._secure(req) else ""
        sid_cookie = f"{SID_COOKIE}={sid}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SID_AGE}" + secure
        if not self.visitors.resumable:
            return {"Set-Cookie": sid_cookie}
        # --resumable: and the world they come back to, its 7 days counted again from each entry (aw_sid stays first)
        wid = self.visitors.world_for(cookies(req.headers).get(WORLD_COOKIE))
        return {"Set-Cookie": [sid_cookie, f"{WORLD_COOKIE}={wid}; HttpOnly; SameSite=Lax; Path=/; Max-Age={WORLD_AGE}"
                               + secure]}

    async def _feedback(self, reader, writer, req: Request):
        """POST /api/feedback: the one exit note of the caller's own ended session (its aw_sid), same-origin and
        invited only, once. Its words go to <sid>.feedback.json and the end of <sid>.md; skip sends none."""
        h, vis = req.headers, self.visitors
        jh = {"Content-Type": "application/json", "Cache-Control": "no-store"}

        async def no(status: int, why: str):
            await self._respond(writer, status, jh, json.dumps({"ok": False, "error": why}).encode())
        if "origin" not in h or not self._origin_ok(h):  # a browser's fetch POST always says where it is from
            return await no(403, "origin")
        if not self.policy.invite_ok(h):
            return await no(403, "invite_required")
        sid = cookies(h).get(SID_COOKIE, "")
        meta = vis.meta.get(sid) if SID_RE.fullmatch(sid) else None
        if meta is None:
            return await no(404, "no_session")
        if meta.get("feedback_pending") is not True:
            return await no(409, "already_sent")
        cl = h.get("content-length", "")
        if "transfer-encoding" in h or not re.fullmatch(r"[0-9]{1,9}", cl):
            return await no(411, "length_required")
        n = int(cl)
        if n > FEEDBACK_MAX:
            await no(413, "too_large")
            try:  # what is already here, so the close doesn't reset the answer away
                await asyncio.wait_for(reader.read(min(n, 1 << 16)), 1.0)
            except (asyncio.TimeoutError, ConnectionError, OSError):
                pass
            return
        if h.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return await no(415, "json_only")
        try:
            body = await asyncio.wait_for(reader.readexactly(n), HEAD_S)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            return
        try:
            m = json.loads(body)
        except (ValueError, RecursionError):
            m = None
        reason = m.get("reason", "") if isinstance(m, dict) else None
        note = m.get("note", "") if isinstance(m, dict) else None
        skip = m.get("skip", False) if isinstance(m, dict) else None
        if not (isinstance(reason, str) and len(reason) <= REASON_MAX and isinstance(note, str)
                and len(note) <= NOTE_MAX and isinstance(skip, bool)):
            return await no(400, "bad_feedback")
        try:
            reason.encode("utf-8")
            note.encode("utf-8")
        except UnicodeEncodeError:
            return await no(400, "bad_feedback")
        meta = vis.meta.get(sid)
        if meta is None or meta.get("feedback_pending") is not True:  # another answer came while this one read
            return await no(409, "already_sent")
        meta = vis.meta[sid] = {**meta, "feedback_pending": False}  # before any await: one note per session
        try:
            await asyncio.to_thread(vis.write_feedback, meta, reason, note, skip)
        except (OSError, ValueError) as e:
            log(f"world {sid}: exit note not written ({type(e).__name__}: {e})")
            return await no(500, "not_saved")
        log(f"world {sid}: exit note {'skipped' if skip else 'received'}")
        clear = f"{SID_COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0" + ("; Secure" if self._secure(req) else "")
        await self._respond(writer, 200, {**jh, "Set-Cookie": clear}, b'{"ok": true}')

    async def _forget(self, reader, writer, req: Request):
        """POST /api/forget (--resumable): "forget my village" (PC-9). The caller's own world, by its aw_world cookie
        only, same-origin and invited, a JSON body of at most 64 bytes: its directory and registry row are deleted
        (and any world it led to), and the cookie cleared. A world open in a session is not (409 world_open).
        Session digests stay, as eviction leaves them."""
        h, vis = req.headers, self.visitors
        jh = {"Content-Type": "application/json", "Cache-Control": "no-store"}

        async def no(status: int, why: str):
            await self._respond(writer, status, jh, json.dumps({"ok": False, "error": why}).encode())
        if "origin" not in h or not self._origin_ok(h):
            return await no(403, "origin")
        if not self.policy.invite_ok(h):
            return await no(403, "invite_required")
        cl = h.get("content-length", "")
        if "transfer-encoding" in h or not re.fullmatch(r"[0-9]{1,9}", cl):
            return await no(411, "length_required")
        if int(cl) > 64:
            return await no(413, "too_large")
        if h.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return await no(415, "json_only")
        try:
            await asyncio.wait_for(reader.readexactly(int(cl)), HEAD_S)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            return
        wid = cookies(h).get(WORLD_COOKIE, "")
        if WORLD_RE.fullmatch(wid):
            try:
                why = await vis.forget(wid)
            except OSError as e:
                log(f"forget failed ({type(e).__name__}: {e})")
                return await no(500, "not_forgotten")
            if why:
                return await no(409, why)
        clear = f"{WORLD_COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0" + ("; Secure" if self._secure(req) else "")
        await self._respond(writer, 200, {**jh, "Set-Cookie": clear}, b'{"ok": true}')

    async def _start_page(self, writer, req: Request, head_only: bool):
        p = self.policy
        bad = False
        if "invite" in req.query and p.invite is not None:
            got = req.query["invite"].strip()
            if hmac.compare_digest(got.encode("utf-8", "replace"), p.invite.encode()):
                cookie = (f"{COOKIE}={p.invite_cookie_value()}; HttpOnly; SameSite=Lax; Path=/; Max-Age={COOKIE_AGE}"
                          + ("; Secure" if self._secure(req) else ""))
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

    async def _static(self, writer, req: Request, name: str, head_only: bool, extra: dict | None = None):
        extra = extra or {}
        if not self.build or not os.path.isdir(self.build):
            await self._respond(writer, 503, {"Content-Type": "text/plain", **extra},
                                b"no web build here: export the Godot client to --build (see client/godot/README.md)\n",
                                head_only)
            return
        path = static_path(self.build, name)
        if path is None:
            await self._respond(writer, 404, {"Content-Type": "text/plain", **extra}, b"not found\n", head_only)
            return
        st = os.stat(path)
        etag = f'"{st.st_size}-{st.st_mtime_ns}"'
        ext = os.path.splitext(name)[1]
        h = {"Content-Type": MIME[ext], "Cache-Control": "no-cache", "ETag": etag, **extra}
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
        peer = str(writer.get_extra_info("peername"))
        if self.visitors is not None:
            s = VisitorSession(self, reader, writer, peer, cookies(h).get(SID_COOKIE), cookies(h).get(WORLD_COOKIE))
        else:
            s = Session(self, reader, writer, peer)
        s.invite_ok = self.policy.invite_ok(h)
        self.sessions.add(s)
        await s.run()


# ---------------------------------------------------------------------- the start page
START_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{GAME_TITLE}}</title>
<style nonce="{{NONCE}}">
:root{color-scheme:dark;--bg:#4b86c4;--ink:#ffffff;--dim:rgba(255,255,255,.72);--mute:rgba(255,255,255,.52);--bad:#ffaba2;--warn:#ffe0a3;
--plate:rgba(18,30,44,.8);--cream:#faf6ec;--gold:#d9c496}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{background:var(--bg);color:var(--ink);font:15px/1.45 "Avenir Next","Helvetica Neue","Segoe UI",system-ui,sans-serif;overflow-x:hidden;-webkit-font-smoothing:antialiased}
.hero{position:fixed;inset:0;z-index:0;image-rendering:pixelated;image-rendering:crisp-edges;
background:
 radial-gradient(ellipse 68% 20% at 50% 62%,rgba(232,245,254,.55),transparent 72%),
 radial-gradient(ellipse 74% 30% at 14% 94%,#3c5f50 0 60%,transparent 61%),
 radial-gradient(ellipse 84% 34% at 86% 96%,#345549 0 60%,transparent 61%),
 radial-gradient(ellipse 92% 30% at 50% 80%,#5e82a6 0 58%,transparent 59%),
 linear-gradient(180deg,#4b86c4 0%,#77b0de 38%,#b6dbf0 62%,#6d93b5 80%,#3c5f50 100%)}
body.vista .hero{background:
 linear-gradient(180deg,rgba(10,22,36,0) 0%,rgba(10,22,36,0) 62%,rgba(8,18,30,.34) 80%,rgba(8,18,30,.62) 100%),
 url("/art/hill_vista.jpg") center bottom/cover no-repeat,#4b86c4}
main{position:relative;z-index:1;display:flex;flex-direction:column;align-items:center;min-height:100vh;min-height:100dvh;
width:100%;max-width:1280px;margin:0 auto;padding:clamp(64px,13vh,136px) clamp(20px,3.5vw,44px) clamp(22px,3.5vh,34px)}
.lockup{text-align:center}
h1{margin:0;padding-left:.38em;font:400 clamp(38px,6.2vw,68px)/1.05 "Avenir Next","Helvetica Neue","Segoe UI",system-ui,sans-serif;
letter-spacing:.38em;color:#ffffff;text-shadow:0 2px 18px rgba(18,46,82,.26)}
.premise{max-width:min(600px,100%);margin:clamp(16px,2.6vh,26px) auto 0;padding:15px 28px 16px;font-size:15px;line-height:1.55;
letter-spacing:.01em;color:var(--cream);text-shadow:none;border:1px solid rgba(217,196,150,.34);background:
 linear-gradient(var(--gold),var(--gold)) left 5px top 5px/14px 1.5px no-repeat,linear-gradient(var(--gold),var(--gold)) left 5px top 5px/1.5px 14px no-repeat,
 linear-gradient(var(--gold),var(--gold)) right 5px top 5px/14px 1.5px no-repeat,linear-gradient(var(--gold),var(--gold)) right 5px top 5px/1.5px 14px no-repeat,
 linear-gradient(var(--gold),var(--gold)) left 5px bottom 5px/14px 1.5px no-repeat,linear-gradient(var(--gold),var(--gold)) left 5px bottom 5px/1.5px 14px no-repeat,
 linear-gradient(var(--gold),var(--gold)) right 5px bottom 5px/14px 1.5px no-repeat,linear-gradient(var(--gold),var(--gold)) right 5px bottom 5px/1.5px 14px no-repeat,
 var(--plate)}
.vale{flex:1 0 64px}
.dock{width:100%;max-width:1200px;background:none;border:none;box-shadow:none}
.dock.locked{max-width:440px}
.dock .bad{margin:0 0 12px;text-align:center}
.row{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.dim{color:var(--dim)}.bad{color:var(--bad);font-weight:500}.warn{color:var(--warn);font-weight:500}
input,select,textarea{background:transparent;color:var(--ink);border:none;border-radius:0;font:inherit;min-width:0;max-width:100%}
select option{background:#0e1d2e;color:#ffffff}
input::placeholder,textarea::placeholder{color:var(--mute)}
button{background:none;color:var(--ink);border:none;border-radius:0;padding:0;font:inherit;cursor:pointer;text-shadow:0 1px 8px rgba(8,18,30,.45)}
button:disabled{opacity:.38;cursor:not-allowed}
button:focus-visible,select:focus-visible,input:focus-visible,textarea:focus-visible,summary:focus-visible{outline:1px solid rgba(255,255,255,.85);outline-offset:4px}
.gate{padding:0 0 8px}
.gate form{flex-wrap:nowrap;align-items:flex-end;gap:18px}
.gate input{flex:1 1 auto;width:100%;padding:6px 2px;border-bottom:1px solid rgba(255,255,255,.55);font-size:15px;letter-spacing:.04em}
.gate input:focus{border-bottom-color:#ffffff;outline:none}
.gate button{flex:0 0 auto;padding:6px 0 5px;border-bottom:1.5px solid rgba(255,255,255,.9);font-size:15px;letter-spacing:.18em;text-transform:uppercase}
.gate button::after{content:"  \u2192"}
.gate button:hover{opacity:.82}
#feedbackbox{max-width:560px;margin:0 0 24px;padding:16px 18px;background:rgba(11,21,33,.92);border:1px solid rgba(255,255,255,.22)}
#feedbackbox h2{margin:0;font:500 14px/1.3 "Avenir Next","Helvetica Neue",system-ui,sans-serif;letter-spacing:.06em;color:#ffffff}
#fbwho{margin:4px 0 10px;font-size:13px}
textarea{display:block;width:100%;min-height:60px;resize:vertical;background:rgba(6,13,22,.72);border:1px solid rgba(255,255,255,.2);
padding:8px 10px;margin:10px 0 0;font-size:13.5px}
.chips{gap:8px;margin:6px 0}
button.chip{padding:4px 10px;border:1px solid rgba(255,255,255,.26);font-size:12.5px;color:var(--dim);text-shadow:none}
button.chip:hover{border-color:rgba(255,255,255,.6);color:#ffffff}
button.chip[aria-pressed="true"]{background:#ffffff;border-color:#ffffff;color:#0b1521}
#feedbackbox .fbact{margin:12px 0 0;gap:18px}
#fbsend{padding:0 0 3px;border-bottom:1.5px solid #ffffff;font-size:13px;letter-spacing:.14em;text-transform:uppercase;text-shadow:none}
button.quiet{font-size:13px;color:var(--dim);letter-spacing:.08em;text-transform:uppercase;text-shadow:none}
button.quiet:hover{color:#ffffff}
#fbthanks{margin:0 0 18px;font-size:13.5px;letter-spacing:.04em;color:#ffffff;text-shadow:0 1px 10px rgba(8,18,30,.75)}
#villagebox{max-width:560px;margin:0 0 24px}
#vnote{margin:0 0 10px;font-size:14px;letter-spacing:.02em;color:#ffffff;text-shadow:0 1px 10px rgba(8,18,30,.75)}
#villagebox .vact{gap:22px;align-items:baseline}
#vgo{padding:6px 0 5px;border-bottom:1.5px solid rgba(255,255,255,.9);font-size:15px;letter-spacing:.18em;text-transform:uppercase}
#vgo::after{content:"  \u2192"}
#vgo:hover{opacity:.82}
.play{display:flex;align-items:flex-end;justify-content:space-between;gap:28px;width:100%}
.roster{display:flex;flex-direction:column;align-items:flex-start;gap:10px;min-width:0}
.spotbox{min-width:0}
#spots{display:flex;align-items:flex-start;gap:clamp(18px,2.8vw,34px);flex-wrap:wrap}
button.spot{display:flex;flex-direction:column;align-items:center;gap:6px;padding:0;color:var(--dim);font-size:15px;letter-spacing:.02em;
width:clamp(132px,15vw,184px);text-align:center}
button.spot canvas{display:block;width:64px;height:64px;image-rendering:pixelated;image-rendering:crisp-edges;background:none;border:none;
filter:drop-shadow(0 3px 6px rgba(8,18,30,.42))}
button.spot .who{display:block;padding-bottom:3px;border-bottom:1.5px solid transparent;text-shadow:0 1px 10px rgba(8,18,30,.72)}
button.spot .hook{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden;font-size:13px;line-height:1.35;
letter-spacing:0;color:rgba(255,255,255,.88);text-shadow:0 1px 3px rgba(8,18,30,.9),0 0 12px rgba(8,18,30,.7)}
button.spot:hover .hook,button.spot.active .hook{color:#ffffff}
button.spot .role{display:block;max-width:100%;padding:2px 8px 3px;font-size:11px;line-height:1.3;letter-spacing:.16em;text-transform:uppercase;
color:var(--gold);background:var(--plate);border:1px solid rgba(217,196,150,.42);text-shadow:none}
button.spot .calling{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;font-size:12.5px;line-height:1.35;
font-style:italic;letter-spacing:0;color:rgba(255,255,255,.92);text-shadow:0 1px 3px rgba(8,18,30,.9),0 0 12px rgba(8,18,30,.7)}
button.spot:hover{color:#ffffff}
button.spot.active{color:#ffffff}
button.spot.active .who{border-bottom-color:#ffffff}
.meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-height:22px;text-shadow:0 1px 10px rgba(8,18,30,.75)}
#situation{max-width:680px;font-size:14px;letter-spacing:.02em;line-height:1.45;color:rgba(255,255,255,.9)}
#situation b{font-weight:500;color:#ffffff}
#anyone{font-size:13px;color:var(--dim);cursor:pointer;margin-left:6px}
#anyone:hover{color:#ffffff}
#situation:empty{display:none}
#market{max-width:680px;font-size:13px;line-height:1.4;color:rgba(255,255,255,.75)}
#market:empty{display:none}
#who{width:20px;height:20px;padding:0;color:transparent;opacity:.62;cursor:pointer;
background:linear-gradient(45deg,transparent 50%,rgba(255,255,255,.85) 50%) 4px 8px/5px 5px no-repeat,
 linear-gradient(315deg,transparent 50%,rgba(255,255,255,.85) 50%) 9px 8px/5px 5px no-repeat;
-webkit-appearance:none;appearance:none}
#who:hover,#who:focus{opacity:1}
#whonum{width:76px;padding:2px 0;border-bottom:1px solid rgba(255,255,255,.45);font-size:14px}
#pinned{font-size:15px;letter-spacing:.03em;color:#ffffff}
.act{display:flex;flex-direction:column;align-items:flex-end;gap:6px;flex:0 0 auto;padding-bottom:2px}
#enter{padding:0 0 6px;border-bottom:1.5px solid rgba(255,255,255,.92);font:400 17px/1.2 "Avenir Next","Helvetica Neue","Segoe UI",system-ui,sans-serif;
letter-spacing:.18em;text-transform:uppercase;color:#ffffff;text-shadow:0 1px 10px rgba(8,18,30,.68);white-space:nowrap}
#enter::after{content:"  \u2192"}
#enter:hover:not(:disabled){opacity:.8}
#why{font-size:13px;color:var(--warn);text-shadow:0 1px 8px rgba(8,18,30,.75)}
#why:empty{display:none}
#mobile{margin:6px 0 0;font-size:12.5px;color:var(--warn);text-shadow:0 1px 8px rgba(8,18,30,.75)}
.controls-drawer{position:fixed;top:22px;right:clamp(20px,3.5vw,38px);z-index:5;max-width:calc(100vw - 40px)}
.controls-drawer summary{display:block;width:max-content;margin-left:auto;list-style:none;cursor:pointer;padding:2px 0;
color:rgba(255,255,255,.9);font:400 15px/1.2 "Avenir Next","Helvetica Neue","Segoe UI",system-ui,sans-serif;letter-spacing:.04em;
text-shadow:0 1px 10px rgba(14,34,58,.35)}
.controls-drawer summary::-webkit-details-marker{display:none}
.controls-drawer summary:hover{color:#ffffff}
.keys{width:min(330px,calc(100vw - 40px));margin-top:10px;padding:14px 16px;background:rgba(11,21,33,.94);
border:1px solid rgba(255,255,255,.2);font-size:13px;color:rgba(255,255,255,.88)}
.keys h2{margin:0 0 8px;font:500 12px/1.2 "Avenir Next","Helvetica Neue",system-ui,sans-serif;letter-spacing:.16em;text-transform:uppercase;color:var(--dim)}
kbd{display:inline-block;min-width:20px;text-align:center;border:1px solid rgba(255,255,255,.28);padding:0 5px;
font:500 11.5px/18px ui-monospace,Menlo,monospace;color:#ffffff}
table{border-collapse:collapse;width:100%}td{padding:3px 10px 3px 0;vertical-align:middle}td:first-child{white-space:nowrap}
.more{margin:9px 0 0;font-size:11.5px;color:var(--dim)}
.hidden{display:none!important}
@media (max-width:720px){main{padding-top:88px}.play{flex-direction:column;align-items:flex-start;gap:20px}.act{align-items:flex-start;width:100%}
button.spot canvas{width:56px;height:56px}.premise{font-size:14px;padding:13px 20px 14px}}
@media (max-width:420px){.gate form{flex-wrap:wrap}.gate button{margin-left:auto}td:first-child{white-space:normal}}
@media (prefers-reduced-motion:no-preference){button.spot canvas{transition:transform .14s ease}button.spot:hover canvas,button.spot.active canvas{transform:translateY(-3px)}
#enter,.gate button{transition:opacity .14s ease}}
</style></head><body class="{{VISTA}}"><div class="hero" aria-hidden="true"></div>
<details class="controls-drawer"><summary>Controls</summary><div class="keys"><h2>Controls</h2><table>
<tr><td>click</td><td>a villager to <strong>talk</strong>: type freely, <kbd>Enter</kbd> to send, <kbd>Esc</kbd> to close</td></tr>
<tr><td>click</td><td>a field, tree, thing, stall or notice board to work or use it</td></tr>
<tr><td><kbd>Enter</kbd></td><td>talk to whoever is nearest</td></tr>
<tr><td><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> / arrows / click</td><td>walk</td></tr>
<tr><td><kbd>M</kbd></td><td>village map</td></tr>
<tr><td><kbd>J</kbd></td><td>journal</td></tr>
<tr><td><kbd>Esc</kbd></td><td>menu / close</td></tr>
</table>
<p class="more"><kbd>R</kbd> rejoin · wheel zooms · <kbd>F11</kbd> full screen</p>
</div></details>
<main>
<header class="lockup"><h1>{{GAME_TITLE}}</h1>
<p class="premise" id="premise">Step into a highland village that runs on its own, where every villager keeps their own day, their own ledger and their own memory. Favours are remembered, word travels mouth to mouth, and whatever you promise, the village will hold you to it.</p></header>
<div class="vale" aria-hidden="true"></div>
<div class="dock" id="dock">{{BAD}}
<section class="gate" id="invitebox">
<form method="get" action="/" class="row"><input name="invite" autocomplete="off" placeholder="invite code" aria-label="invite code"><button type="submit">Enter</button></form></section>
<section class="hidden" id="feedbackbox"><h2>Before you go — why did you stop? (or what broke?)</h2>
<p class="dim" id="fbwho"></p>
<div class="row chips" id="fbchips" role="group" aria-label="quick reasons">
<button type="button" class="chip" aria-pressed="false">Got stuck / didn't know what to do</button>
<button type="button" class="chip" aria-pressed="false">Something felt broken or weird</button>
<button type="button" class="chip" aria-pressed="false">Too slow</button>
<button type="button" class="chip" aria-pressed="false">Just finished testing</button></div>
<textarea id="fbnote" maxlength="2000" rows="3" placeholder="Anything else? What happened, what you expected (optional)" aria-label="a note (optional)"></textarea>
<p class="row fbact"><button type="button" id="fbsend">Send</button><button type="button" class="quiet" id="fbskip">Skip</button><span class="dim" id="fbwhy"></span></p></section>
<p class="hidden" id="fbthanks" role="status">Thanks — noted.</p>
<section class="hidden" id="villagebox"><p id="vnote" role="status"></p>
<p class="row vact"><button type="button" id="vgo" class="hidden"></button><button type="button" class="quiet hidden" id="vnew">New village</button><button type="button" class="quiet hidden" id="vforget">Forget my village</button></p></section>
<section class="play" id="playbox">
<div class="roster">
<div class="spotbox hidden" id="spotbox"><div id="spots"></div></div>
<div class="meta" id="pick"><span id="situation"></span><label for="who" id="anyone" class="hidden">or anyone</label><select id="who" class="hidden" aria-label="choose villager"></select><input id="whonum" class="hidden" type="number" min="0" step="1" aria-label="villager number"><span id="pinned" class="hidden"></span></div>
<div class="meta" id="market"></div>
<p class="hidden" id="mobile">Best played with a keyboard.</p>
</div>
<div class="act"><span id="why"></span><button id="enter" disabled>Enter Village</button></div>
</section>
</div>
</main>
<script nonce="{{NONCE}}">
"use strict";
const $ = (id) => document.getElementById(id);
const show = (el, on) => el.classList.toggle("hidden", !on);
let filled = false;
let picked = false;
let state = null;
const BUSY = "All villages are busy right now — try again in a few minutes";
if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) show($("mobile"), true);
// A villager's looks, as the client draws them (art.gd): one integer hash of the id, frozen.
const ROLE_TINT = { farmer: "#8cc759", woodcutter: "#59a66b", guard: "#668ce6", trader: "#b880d9", crafter: "#f29e4d", child: "#fad966", elder: "#bfbfcc", healer: "#73d9cc" };
const SKIN = ["#f7cda8", "#e8b892", "#c6926c", "#96684c"];
const HAIR = ["#4a322a", "#28222c", "#965430", "#e2ba60", "#704a34"];
const HAIR_OLD = "#c8c8d0";
// Each trade on its card: where its day is spent (asiimov.sim_base.WORKPLACE, as the client's task_deck.gd) and what it is.
const ROLE_CARD = {"farmer": ["field", "Works the field; the village eats their crop."], "woodcutter": ["woods", "Cuts wood in the woods for the workshop."], "crafter": ["workshop", "Makes tools at the workshop bench."], "trader": ["market", "Keeps a stall at the market."], "guard": ["plaza", "Keeps watch over the plaza."], "healer": ["plaza", "Makes remedies at the plaza for the fevered."], "child": ["plaza", "Too young for a trade; about the plaza."], "elder": ["plaza", "Past working age; sits at the plaza."]};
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
function cap(s) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : "";
}
function first(name) {
  return String(name || "").trim().split(/\\s+/)[0] || "";
}
function chosen() {
  const g = state && state.gateway;
  if (!g) return null;
  if (g.agent !== null && g.agent !== undefined) return g.agent;
  if (!$("who").classList.contains("hidden")) return parseInt($("who").value, 10);
  const n = parseInt($("whonum").value, 10);
  return Number.isInteger(n) && n >= 0 ? n : null;
}
function render(s) {
  state = s;
  const g = s.gateway || {};
  const needInvite = !!g.invite && !g.invite_ok;
  show($("invitebox"), needInvite);
  $("dock").classList.toggle("locked", needInvite);
  show($("playbox"), !needInvite);
  if (needInvite) { show($("spotbox"), false); show($("feedbackbox"), false); show($("villagebox"), false); $("enter").disabled = true; return; }
  feedback(s);
  if (village(s)) { show($("playbox"), false); return; }
  const up = s.upstream || {}, w = s.world || {}, occ = s.occupancy || {};
  const live = up.up !== false;
  const full = !!(s.worlds && s.worlds.full);
  const vs = Array.isArray(w.villagers) ? w.villagers : [];
  const k = s.stakes || {};
  const sug = Array.isArray(k.suggested) ? k.suggested : [];
  if (g.agent !== null && g.agent !== undefined) {
    const v = vs.find((x) => x.id === g.agent);
    $("pinned").textContent = v ? v.name : "Villager " + g.agent;
    show($("pinned"), true); show($("who"), false); show($("whonum"), false);
  } else if (vs.length) {
    if (!filled) {
      const sel = $("who");
      sel.textContent = "";
      for (const v of vs) {
        const o = document.createElement("option");
        o.value = String(v.id);
        o.textContent = v.name + " · " + cap(v.role);
        sel.appendChild(o);
      }
      if (sug.length && vs.some((x) => x.id === sug[0].id)) sel.value = String(sug[0].id);
      else if (vs.some((x) => x.id === g.default_agent)) sel.value = String(g.default_agent);
      filled = true;
    } else if (!picked && sug.length && vs.some((x) => x.id === sug[0].id)) {
      $("who").value = String(sug[0].id);
      picked = true;
    }
    show($("who"), true); show($("whonum"), false); show($("pinned"), false);
    show($("anyone"), !!(s.stakes && s.stakes.known && sug.length));
  } else {
    if ($("whonum").value === "") $("whonum").value = String(g.default_agent ?? 0);
    show($("whonum"), true); show($("who"), false); show($("pinned"), false);
  }
  spotlight(s, g);
  marketNote(s);
  for (const b of $("spots").children) b.disabled = full;
  let why = "";
  if (!live) why = "Offline";
  else if (full) why = BUSY;
  else if (occ.playing) why = "Occupied";
  else if (chosen() === null) why = "Choose a villager";
  $("enter").disabled = why !== "";
  $("why").textContent = why;
}
function situate(s, id) {
  // Whom you'd step into: their name and role, then the gateway's own reading of the public record, said to you.
  const box = $("situation");
  const vs = Array.isArray((s && s.world && s.world.villagers)) ? s.world.villagers : [];
  const sug = Array.isArray((s && s.stakes && s.stakes.suggested)) ? s.stakes.suggested.slice(0, 4) : [];
  const who = (s && s.stakes && s.stakes.who) || {};
  const v = vs.find((x) => x.id === id) || sug.find((x) => x.id === id);
  box.textContent = "";
  if (!v) return;
  const b = document.createElement("b");
  b.textContent = first(v.name) + (v.role ? ", " + v.role : "");
  box.appendChild(b);
  const w = who[String(id)];
  const said = w && typeof w.you === "string" ? w.you : "";
  if (said) box.appendChild(document.createTextNode(" — " + said));
  // a refusal from a full work source, from the engine's own receipt (absent unless they were just turned away)
  const busy = w && w.work_busy && typeof w.work_busy.text === "string" ? w.work_busy.text : "";
  if (busy) box.appendChild(document.createTextNode((said ? " " : " — ") + busy));
}
function marketNote(s) {
  // the goods stall's last seen prices, from receipts (absent until one went through): what you pay / what it pays you
  const m = s && s.market, box = $("market");
  box.textContent = "";
  if (!m || typeof m !== "object") return;
  const buy = m.buy && typeof m.buy === "object" ? m.buy : {}, sell = m.sell && typeof m.sell === "object" ? m.sell : {};
  const c = (n) => (Number.isInteger(n) ? n + "c" : "–");
  const parts = Array.from(new Set([...Object.keys(buy), ...Object.keys(sell)])).sort().map((g) => g + " " + c(buy[g]) + " / " + c(sell[g]));
  if (parts.length) box.textContent = "Stall prices, buy / it pays you: " + parts.join(", ");
}
let spotKey = null;
function mark(id) {
  for (const b of $("spots").children) b.classList.toggle("active", b.dataset.id === String(id));
}
function spotCard(x) {
  // One villager's card: their looks, first name, trade (a tag), what the trade is, and what is alive for them now.
  const b = document.createElement("button");
  b.type = "button";
  b.className = "spot";
  b.dataset.id = String(x.id);
  const role = typeof x.role === "string" ? x.role : "";
  b.setAttribute("aria-label", "Play as " + x.name + (role ? ", " + role : "") + (x.hook ? ". " + x.hook : ""));
  const c = document.createElement("canvas");
  c.width = 64; c.height = 64;
  c.setAttribute("aria-hidden", "true");
  portrait(c, x.id, role);
  const t = document.createElement("span");
  t.className = "who";
  t.textContent = first(x.name);
  b.appendChild(c);
  b.appendChild(t);
  const r = document.createElement("span");
  r.className = "role";
  r.textContent = cap(role) || "Villager";
  b.appendChild(r);
  const card = Object.prototype.hasOwnProperty.call(ROLE_CARD, role) ? ROLE_CARD[role] : null;
  if (card) {
    const k = document.createElement("span");
    k.className = "calling";
    k.textContent = card[1];
    b.appendChild(k);
  }
  if (typeof x.hook === "string" && x.hook) {
    // what is alive for them right now, from the engine's events (never a guess): why you'd step in
    const h = document.createElement("span");
    h.className = "hook";
    h.textContent = x.hook;
    b.appendChild(h);
  }
  return b;
}
function spotlight(s, g) {
  const k = s.stakes || {};
  const pinned = g.agent !== null && g.agent !== undefined;
  const sug = Array.isArray(k.suggested) ? k.suggested.slice(0, 4) : [];
  show($("spotbox"), !pinned && !!k.known && sug.length > 0);
  if (pinned) { situate(s, g.agent); return; }
  if (!k.known) { situate(s, chosen()); return; }
  const key = JSON.stringify(sug.map((x) => [x.id, x.name, x.role, x.hook]));
  if (key !== spotKey) {
    spotKey = key;
    const box = $("spots");
    box.textContent = "";
    for (const x of sug) {
      const b = spotCard(x);
      b.addEventListener("click", () => {
        picked = true;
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
// The exit prompt: once, for the visitor's own last session (the server knows it by their cookie).
let fbDone = null;
function feedback(s) {
  const f = s.feedback_pending;
  const on = !!(f && f.session && f.session !== fbDone);
  show($("feedbackbox"), on);
  if (on) $("fbwho").textContent = f.agent_name ? "You were " + f.agent_name + "." : "";
}
for (const b of $("fbchips").querySelectorAll("button.chip")) {
  b.addEventListener("click", () => b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") === "true" ? "false" : "true"));
}
async function sendFeedback(skip) {
  const f = state && state.feedback_pending;
  if (!f) return;
  const picked = Array.from($("fbchips").querySelectorAll('button.chip[aria-pressed="true"]'), (b) => b.textContent);
  const body = skip ? { skip: true } : { reason: picked.join("; ").slice(0, 200), note: $("fbnote").value.slice(0, 2000) };
  $("fbsend").disabled = true; $("fbskip").disabled = true;
  $("fbwhy").textContent = "";
  try {
    const r = await fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok && r.status !== 404 && r.status !== 409) throw new Error(String(r.status));
    fbDone = f.session;
    show($("feedbackbox"), false);
    if (!skip) { show($("fbthanks"), true); setTimeout(() => show($("fbthanks"), false), 4000); }
  } catch (e) {
    $("fbwhy").textContent = "That didn't go through. Try again?";
  } finally {
    $("fbsend").disabled = false; $("fbskip").disabled = false;
  }
}
$("fbsend").addEventListener("click", () => sendFeedback(false));
$("fbskip").addEventListener("click", () => sendFeedback(true));
// --resumable: the visitor's own village, by their cookie. Kept: continue as the one they were, or a new village (it
// clears this one). Open in another tab, cleared, or kept from before an update: one line. Never another's.
const VILLAGE_NOTE = {
  open: "This village is open in another tab.",
  stale: "Aorangi was updated. Your old village is kept to look at, and a new one starts now.",
  evicted: "Your village from last week was cleared to make room; this is a new one.",
};
function village(s) {
  const v = s.village;
  show($("villagebox"), !!v);
  if (!v) return false;
  const kept = v.state === "parked" && Number.isInteger(v.agent);
  const day = Number.isInteger(v.day) ? " on Day " + v.day : "";
  $("vnote").textContent = kept ? "Your village is as you left it" + day + "." : (VILLAGE_NOTE[v.state] || "");
  $("vgo").textContent = kept ? "Continue as " + (first(v.agent_name) || "Villager " + v.agent) : "";
  show($("vgo"), kept);
  show($("vnew"), kept);
  show($("vforget"), v.state === "stale");
  return kept || v.state === "open";
}
async function forget(ask) {
  if (ask && !window.confirm(ask)) return;
  for (const id of ["vnew", "vforget"]) $(id).disabled = true;
  try {
    const r = await fetch("/api/forget", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (!r.ok) throw new Error(String(r.status));
    filled = false; picked = false;
  } catch (e) {
    $("vnote").textContent = "That didn't go through. Try again?";
  } finally {
    for (const id of ["vnew", "vforget"]) $(id).disabled = false;
  }
  poll();
}
$("vgo").addEventListener("click", () => {
  const v = state && state.village;
  if (v && Number.isInteger(v.agent)) location.href = "/play/?inhabit=" + encodeURIComponent(String(v.agent));
});
$("vnew").addEventListener("click", () => forget("Start a new village? Your village is cleared for good."));
$("vforget").addEventListener("click", () => forget("Forget your old village? It is deleted for good."));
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
$("whonum").addEventListener("input", () => { picked = true; state && render(state); });
$("who").addEventListener("change", () => { picked = true; state && render(state); });
poll();
setInterval(poll, 3000);
</script></body></html>
"""

# --per-visitor while its template warms: what / and /play/ say (a 503), no script, and it asks again by itself
WARMING_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="{{RETRY}}">
<title>{{GAME_TITLE}}</title>
<style nonce="{{NONCE}}">
:root{color-scheme:dark}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{background:#4b86c4;color:#ffffff;font:15px/1.45 "Avenir Next","Helvetica Neue","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased}
main{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;min-height:100dvh;
padding:24px 16px;text-align:center}
h1{margin:0 0 18px;padding-left:.38em;font-weight:400;font-size:clamp(32px,6vw,56px);line-height:1.05;letter-spacing:.38em}
p{margin:6px 0;max-width:36em}
.dim{color:rgba(255,255,255,.72)}
</style></head>
<body><main><h1>{{GAME_TITLE}}</h1>
<p id="warming">{{STATUS}}</p>
<p class="dim">The village is waking up. This page checks again every {{RETRY}} seconds.</p>
</main></body></html>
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
                 warm_wait: float = 600.0, native: bool = True, core_v2: bool = False, hold: bool = False,
                 keep_fds=()):
        self.out, self.agents, self.seed, self.sandbox, self.tps, self.paused = out, agents, seed, sandbox, tps, paused
        self.core_v2 = core_v2
        # --resumable: held paused until the visitor's hello (--hold-until-inhabit), and given the world's lock, which
        # it then holds as long as it runs
        self.hold, self.keep_fds = hold, tuple(keep_fds)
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
                "--seed", str(self.seed), *(["--core-v2"] if self.core_v2 else ["--sandbox"] if self.sandbox else []),
                "--tps", str(self.tps),
                *(["--paused"] if (self.paused or self.start_tick > 0) else []),
                *(["--hold-until-inhabit"] if self.hold else []), "--host", "127.0.0.1",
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
                                     start_new_session=True, env=self.env(), pass_fds=self.keep_fds)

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

    async def warm(self, stop: asyncio.Event | None = None, progress=None) -> dict | None:
        """Step a paused world one tick at a time to --start-tick (a reopened world already there steps none),
        then let it run unless --paused. Returns {"from", "to", "view"}, or None when stopped or nothing to do.
        After asiimov.live stepped a new world to start_tick - 1 itself (native_to), this is the one step that
        brings back a view for Observer.seed(). `progress(tick, start_tick)`, when given, hears the world's tick
        on the welcome and after every step (--per-visitor's 503 page while its template warms)."""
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
            if progress is not None:
                progress(t, self.start_tick)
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
                if progress is not None:
                    progress(t, self.start_tick)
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

    async def baseline(self, view: dict | None, stop: asyncio.Event | None = None, wait: float = 60.0):
        """A god socket's read of the world as it stands (its welcome and whole log) into an Observer that is never
        started, so it stays as it was: --per-visitor's start page once the template is stopped. `view`, the one
        warm() brought back, says where people are (a paused world sends no tick). None once `stop` is set."""
        ob = Observer(self.url, None)
        if view is not None:
            ob.seed(view)
        deadline = time.monotonic() + wait
        reader, writer = await ws_connect(self.url, CONNECT_S)
        try:
            writer.write(encode_frame(1, json.dumps({"type": "hello", "protocol": PROTOCOL, "scope": "god",
                                                     "since": 0, "token": self.token}).encode(), mask=True))
            need, got = None, 0
            while need is None or got < need:
                pong = lambda d: writer.write(encode_frame(10, d, mask=True))  # noqa: E731
                rd = asyncio.ensure_future(read_message(reader, masked=False, max_size=MAX_DOWN, on_ping=pong))
                tasks = [rd] + ([asyncio.ensure_future(stop.wait())] if stop is not None else [])
                try:
                    done, _ = await asyncio.wait(tasks, timeout=max(0.0, deadline - time.monotonic()),
                                                 return_when=asyncio.FIRST_COMPLETED)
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
                    raise RuntimeError(f"asiimov.live closed the baseline read: {parse_close(p)}")
                m = json.loads(p)
                if m.get("type") == "error":
                    raise RuntimeError(f"asiimov.live refused the baseline read: {m.get('reason')}")
                if m.get("type") == "welcome":
                    need = int(m.get("n_events") or 0)
                elif m.get("type") == "events":
                    got += len(m.get("events") or ())
                ob.feed(p)
            writer.write(encode_frame(8, close_payload(1000), mask=True))
            return ob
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


# ---------------------------------------------------------------------- --per-visitor's template
def _extra_mind(extra) -> str:
    """The mind asiimov.live is given after --, read as argparse reads it (--mind, a prefix of it down to --mi, or
    --mind=X; the last one wins); stub when there is none."""
    mind = "stub"
    for i, a in enumerate(extra):
        flag, sep, val = a.partition("=")
        if flag.startswith("--mi") and "--mind".startswith(flag):
            mind = val if sep else (extra[i + 1] if i + 1 < len(extra) else mind)
    return mind


def template_key(seed: int, agents: int, start_tick: int, mind: str, sandbox: bool, core_v2: bool = False) -> str:
    """The template's folder name: a world warmed from other inputs is another template."""
    preset = "-core-v2" if core_v2 else "-sandbox" if sandbox else ""
    key = f"template-s{seed}-a{agents}-t{start_tick}-{mind}{preset}"
    return re.sub(r"[^A-Za-z0-9_-]", "_", key)


class StaleTemplate(Exception):
    """A template this engine can't reopen, or one an older engine wrote."""


def _genesis_engine(run_dir: str):
    try:
        with open(os.path.join(run_dir, "events.jsonl"), "rb") as f:
            g = json.loads(f.readline())
        return (g.get("data") or {}).get("engine") if g.get("kind") == "genesis" else None
    except (OSError, ValueError, AttributeError):
        return None


async def warm_template(args, stop: asyncio.Event, progress=None) -> tuple["Observer | None", int]:
    """The template world, warmed once to --start-tick (or reopened as it was left), read for the start page and
    stopped: (its baseline, 0), or (None, the exit code) when it fails or `stop` is set. No asiimov.live is left
    running. A template an older engine wrote is warmed anew. `progress` goes to Launcher.warm."""
    key = template_key(args.seed, args.agents, args.start_tick, _extra_mind(args.extra), args.sandbox, args.core_v2)
    tdir = os.path.join(args.template_dir, key)
    for attempt in (0, 1):
        try:
            return await _template_once(args, tdir, stop, progress)
        except StaleTemplate as e:
            if attempt:
                log(f"template {key}: {e}, again after warming it anew")
                return None, 3
            log(f"template {key}: {e}; warming a new one")
            await asyncio.to_thread(shutil.rmtree, tdir, True)
            try:
                os.unlink(tdir + ".baseline.json")
            except OSError:
                pass
    return None, 3


async def _template_once(args, tdir: str, stop: asyncio.Event, progress=None) -> tuple["Observer | None", int]:
    key = os.path.basename(tdir)
    base_file = tdir + ".baseline.json"
    existed = os.path.exists(os.path.join(tdir, "events.jsonl"))
    os.makedirs(args.template_dir, exist_ok=True)
    L = Launcher(tdir, args.agents, args.seed, args.sandbox, args.tps, True, os.path.join(tdir, "live.log"),
                 args.extra, start_tick=args.start_tick, warm_wait=args.warm_wait, native=not args.llm,
                 core_v2=args.core_v2)
    try:
        L.start()
        log(f"template {key}: asiimov.live {'reopening' if existed else 'starting'} on {L.url} (pid {L.proc.pid}, "
            f"log {L.live_log})")
        budget = args.live_wait + (args.warm_wait if L.native_to is not None else 0)
        if not await L.wait_ready(budget, stop=stop):
            if stop.is_set():
                return None, 0
            if existed:
                raise StaleTemplate(f"asiimov.live could not reopen it (see {L.live_log})")
            if L.proc.poll() is not None:
                log(f"template {key}: asiimov.live exited ({L.proc.returncode}) before it came up (see {L.live_log})")
            else:
                log(f"template {key}: asiimov.live did not come up in {budget:g}s (see {L.live_log})")
            return None, 3
        try:
            warmed = await L.warm(stop, progress)
            if stop.is_set():
                return None, 0
            view = warmed.get("view") if warmed else None
            if view is None:
                try:
                    with open(base_file, encoding="utf-8") as f:
                        view = json.load(f).get("view")
                except (OSError, ValueError, AttributeError):
                    view = None
            ob = await L.baseline(view if isinstance(view, dict) else None, stop)
        except (TimeoutError, asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError,
                WSProtoError, WSHandshakeError, RuntimeError, ValueError, KeyError, TypeError) as e:
            if stop.is_set():
                return None, 0
            log(f"template {key}: warm-up failed ({type(e).__name__}: {e}); see {L.live_log}")
            return None, 3
        if ob is None:
            return None, 0
        made = _genesis_engine(tdir)
        if made != ob.engine:
            raise StaleTemplate(f"engine {made} wrote it, this is engine {ob.engine}")
        if warmed and warmed.get("view") is not None:
            write_json(base_file, {"engine": ob.engine, "view_tick": ob.view_tick, "view": warmed["view"]})
        ob.paused, ob.tps = args.paused, args.tps  # as each visitor's copy will run, not as the template sits
        log(f"template {key}: at tick {ob.view_tick} with {len(ob.villagers)} villagers"
            + (f" (warmed from {warmed['from']})" if warmed and warmed["to"] != warmed["from"] else ""))
        return ob, 0
    finally:
        await L.stop()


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
    mode.add_argument("--per-visitor", action="store_true",
                      help="each inhabitant gets a world of their own, copied from a template warmed once")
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
    ap.add_argument("--core-v2", action="store_true")
    ap.add_argument("--tps", type=float, default=1.0)
    ap.add_argument("--paused", action="store_true")
    ap.add_argument("--live-log", help="launch: asiimov.live's output (default OUT/live.log)")
    ap.add_argument("--live-wait", type=float, default=120.0, help="launch: seconds to wait for asiimov.live")
    ap.add_argument("--start-tick", type=int, default=None,
                    help="launch: step the world to this tick before serving (default 48, Day 1 08:00; 0: don't)")
    ap.add_argument("--warm-wait", type=float, default=600.0,
                    help="launch and per-visitor: wall seconds the warm-up may take (Fly: ASIIMOV_WARM_WAIT)")
    ap.add_argument("--digest", nargs="?", const="", default=None, metavar="FILE.md",
                    help="launch: on stop, write the playtest digest here (bare: OUT.digest.md beside --out)")
    ap.add_argument("--sessions-dir", help="per-visitor: each visitor's raw run (default OUT/sessions)")
    ap.add_argument("--digests-dir", help="per-visitor: digests, meta and exit notes, all kept (default OUT/digests)")
    ap.add_argument("--template-dir", help="per-visitor: the warm template worlds (default OUT/templates)")
    ap.add_argument("--max-worlds", type=int, default=4, help="per-visitor: worlds running at once")
    ap.add_argument("--idle-timeout", type=float, default=600.0,
                    help="per-visitor: seconds without a message from the player before their world stops")
    ap.add_argument("--max-session-s", type=float, default=2700.0, help="per-visitor: the longest a world runs")
    ap.add_argument("--keep-sessions", type=int, default=15, help="per-visitor: raw runs kept after they end")
    ap.add_argument("--resumable", action="store_true",
                    help="per-visitor: a visitor's world is parked when they go and reopened when they come back (an "
                         "aw_world cookie, 7 days), held paused until their hello; frozen, at $0, while they are away")
    ap.add_argument("--worlds-dir", help="per-visitor --resumable: the parked worlds and worlds.json (default OUT/worlds)")
    ap.add_argument("--worlds-max-bytes", type=int, default=None,
                    help=f"per-visitor --resumable: the parked worlds' disk budget in bytes (default {600 << 20}); past "
                         "it the one seen longest ago is evicted")
    ap.add_argument("--worlds-max", type=int, default=None,
                    help="per-visitor --resumable: the most worlds kept parked (default 100)")
    ap.add_argument("--world-ttl-days", type=float, default=None,
                    help="per-visitor --resumable: a world not visited this long is evicted (default 7, the cookie's age)")
    args = ap.parse_args(argv)
    args.extra = extra
    args.llm = False
    if args.sandbox and args.core_v2:
        ap.error("--sandbox and --core-v2 are mutually exclusive")
    if args.digest is not None and not args.launch:
        ap.error("--digest is for --launch")
    if args.start_tick is not None and args.start_tick < 0:
        ap.error("--start-tick must be 0 or more")
    if not args.warm_wait > 0:  # nan too: a deadline already past fails (per-visitor) or skips (launch) every warm-up
        ap.error("--warm-wait must be more than 0")
    if args.start_tick is not None and args.upstream:
        ap.error("--start-tick is for --launch: a world it didn't start is not the gateway's to step")
    if (args.launch or args.per_visitor) and args.start_tick is None:
        args.start_tick = 48
    if not args.per_visitor:
        for flag in ("sessions_dir", "digests_dir", "template_dir"):
            if getattr(args, flag) is not None:
                ap.error(f"--{flag.replace('_', '-')} is for --per-visitor")
        if args.resumable:
            ap.error("--resumable is for --per-visitor")
    if not args.resumable:
        for flag in ("worlds_dir", "worlds_max_bytes", "worlds_max", "world_ttl_days"):
            if getattr(args, flag) is not None:
                ap.error(f"--{flag.replace('_', '-')} is for --resumable")
    else:
        if args.worlds_max_bytes is not None and args.worlds_max_bytes < 1:
            ap.error("--worlds-max-bytes must be 1 or more")
        if args.worlds_max is not None and args.worlds_max < 1:
            ap.error("--worlds-max must be 1 or more")
        if args.world_ttl_days is not None and not args.world_ttl_days > 0:  # nan too
            ap.error("--world-ttl-days must be more than 0")
        if not args.out and not args.worlds_dir:
            ap.error("--resumable needs --out or --worlds-dir")
        args.worlds_dir = os.path.abspath(args.worlds_dir or os.path.join(args.out, "worlds"))
        args.worlds_max_bytes = 600 << 20 if args.worlds_max_bytes is None else args.worlds_max_bytes
        args.worlds_max = 100 if args.worlds_max is None else args.worlds_max
        args.world_ttl_days = 7.0 if args.world_ttl_days is None else args.world_ttl_days
    if args.launch or args.per_visitor:
        if args.upstream_token or args.upstream_token_file:
            ap.error("--launch and --per-visitor make their own upstream tokens: drop --upstream-token / "
                     "--upstream-token-file")
        reserved = ("--host", "--port", "--token", "--token-file", "--out", "--start-tick")
        bad = [a for a in extra if (f := a.split("=")[0]).startswith("--") and len(f) >= 3
               and any(r.startswith(f) for r in reserved)]
        if bad:
            ap.error(f"the gateway sets these for asiimov.live itself: {' '.join(bad)}")
        args.llm = llm = _extra_mind(extra) == "llm"
        if llm and args.start_tick > TICKS_PER_DAY:
            print(f"warning: --start-tick {args.start_tick} with --mind llm calls the model for every villager on "
                  "every warm-up tick past the first day", file=sys.stderr, flush=True)
    if args.per_visitor:
        if not args.out and not (args.sessions_dir and args.digests_dir and args.template_dir):
            ap.error("--per-visitor needs --out (or all of --sessions-dir, --digests-dir and --template-dir)")
        if args.allow_god:
            ap.error("--per-visitor serves inhabitants only: each one's world is their own")
        if args.max_worlds < 1:
            ap.error("--max-worlds must be 1 or more")
        if not args.idle_timeout > 0 or not args.max_session_s > 0:
            ap.error("--idle-timeout and --max-session-s must be more than 0")
        if args.keep_sessions < 0:
            ap.error("--keep-sessions must be 0 or more")
        if args.out:
            args.out = os.path.abspath(args.out)
        for flag, sub in (("sessions_dir", "sessions"), ("digests_dir", "digests"), ("template_dir", "templates")):
            setattr(args, flag, os.path.abspath(getattr(args, flag) or os.path.join(args.out, sub)))
    if args.launch:
        if not args.out:
            ap.error("--launch needs --out")
        args.out = os.path.abspath(args.out)
        if args.digest == "":
            args.digest = os.path.normpath(args.out) + ".digest.md"
        elif args.digest is not None:
            args.digest = os.path.abspath(args.digest)
        if args.digest is not None and _digest_mod()._inside(args.digest, args.out):
            ap.error(f"--digest {args.digest} is inside --out; nothing is written there")
    elif extra and not args.per_visitor:
        ap.error("arguments after -- are for --launch or --per-visitor")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    token = None
    if args.upstream:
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
    if args.per_visitor:
        return await _run_visitors(args, invite, stop)
    try:
        if args.launch:
            launcher = Launcher(args.out, args.agents, args.seed, args.sandbox, args.tps, args.paused, args.live_log,
                                args.extra, start_tick=args.start_tick or 0, warm_wait=args.warm_wait,
                                native=not args.llm, core_v2=args.core_v2)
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


def _visitors_gateway(args, invite) -> Gateway:
    """--per-visitor's gateway before its template is warm: no visitors and no baseline yet, so every path but
    /healthz is a 503 that says how far the warm-up has got (Gateway._warming), until serve_visitors."""
    policy = Policy(allow_god=False, agent=args.agent, invite=invite, token=None, max_sessions=args.max_sessions)
    default = args.default_agent if args.default_agent is not None else 29
    gw = Gateway("", policy, args.build, default_agent=default, public_urls=args.public_url, observer=False,
                 gzip_on=not args.no_gzip, debug_status=args.debug_status)
    gw.warming = {"tick": None, "target": args.start_tick}
    return gw


async def _load_visitors(args, engine: str | None = None) -> Visitors:
    """The warm template's Visitors, with the ended sessions a previous gateway left read back (off the loop), and
    with --resumable the parked worlds' registry (stale ones marked, eviction run). `engine`: the warm template's."""
    key = template_key(args.seed, args.agents, args.start_tick, _extra_mind(args.extra), args.sandbox, args.core_v2)
    res = getattr(args, "resumable", False)
    vis = Visitors(os.path.join(args.template_dir, key), args.sessions_dir, args.digests_dir, agents=args.agents,
                   seed=args.seed, sandbox=args.sandbox, tps=args.tps, paused=args.paused, extra=args.extra,
                   native=not args.llm, max_worlds=args.max_worlds, idle_timeout=args.idle_timeout,
                   max_session_s=args.max_session_s, keep_sessions=args.keep_sessions, live_wait=args.live_wait,
                   core_v2=args.core_v2, resumable=res, engine=engine,
                   **({"worlds_dir": args.worlds_dir, "worlds_max_bytes": args.worlds_max_bytes,
                       "worlds_max": args.worlds_max, "world_ttl_s": args.world_ttl_days * 24 * 3600.0} if res else {}))
    await asyncio.to_thread(vis.load)
    return vis


async def open_visitors(args, invite, stop: asyncio.Event) -> tuple["Gateway | None", int]:
    """--per-visitor's gateway, not yet listening, over a template warmed (or reopened) and stopped again; or
    (None, the exit code). _run_visitors does the same with the gateway already listening while it warms."""
    gw = _visitors_gateway(args, invite)
    baseline, code = await warm_template(args, stop, gw.warm_progress)
    if baseline is None:
        return None, code
    gw.serve_visitors(await _load_visitors(args, baseline.engine), baseline)
    return gw, 0


async def _run_visitors(args, invite, stop: asyncio.Event, started=None) -> int:
    """--per-visitor: listen, warm (or reopen) the template and stop it, then serve; each inhabitant's world starts
    with their hello and stops when they go. Nothing of asiimov.live runs while nobody plays.

    Listening comes first, so a host's health check passes through a long warm-up: until the template is warm,
    /healthz says ok and every other path a 503 with how far it has got (no socket is upgraded, no world starts).
    A template that fails to warm stops the gateway with its exit code: nobody is served a world half warmed. The
    ready file and the share link come only once it serves. `started(gw, port)` hears the port it listens on."""
    gw = _visitors_gateway(args, invite)
    try:
        try:
            port = await gw.start(args.host, args.port)
        except OSError as e:
            log(f"cannot listen on {args.host}:{args.port}: {e}")
            return 2
        hostpart = f"[{args.host}]" if ":" in args.host else args.host
        url = f"http://{hostpart}:{port}/"
        log(f"listening on {url} while the template warms (/healthz ok, every page 503 until it is warm)")
        if started is not None:
            started(gw, port)
        baseline, code = await warm_template(args, stop, gw.warm_progress)
        if baseline is None:
            if code:
                log(f"the template did not warm (exit {code}): stopping without serving it")
            return code
        vis = await _load_visitors(args, baseline.engine)
        if stop.is_set():
            return 0
        gw.serve_visitors(vis, baseline)
        log(f"serving {url}: a world for each visitor (at most {args.max_worlds}) from {vis.template} "
            f"(build {args.build})")
        if invite is not None and args.invite == "auto":
            for base in (args.public_url or [url]):
                note = "  (replace 0.0.0.0/:: with this machine's LAN IP)" if (
                    not args.public_url and args.host in ("0.0.0.0", "::")) else ""
                print(f"share: {base.rstrip('/')}/?invite={invite}{note}", flush=True)
        if args.ready_file:
            write_ready(args.ready_file, {"port": port, "url": url, "upstream": None, "live_pid": None})
        await stop.wait()
        return 0
    finally:
        await gw.stop()
        log("stopped")


if __name__ == "__main__":
    sys.exit(main())
