"""Before/after measure for "alive in a split second" (2026-12-11): what a newcomer perceives in a live world, on
the fake hosted-timing server (fake_server.py), through the same WebSocket a client uses.

    python3 -I research/alive/measure.py --checkout . --out DIR [--seed 17] [--agent 0] [--lines 4] [-- LIVE_FLAGS...]

It starts asiimov.live (--sandbox --living, hosted-like fake minds, --tps 0.1 as joon plays), joins as an
inhabitant and, after SAY_AT s, says a line to the nearest awake villager in reach, the next one when the reply has
landed (or after 25 s). Per line it records, from the moment the say left the client:
  react_s   the first sign from the listener: a `react` message naming it, its first streamed word, or its reply
  word_s    the listener's first word on screen: a `speaking` message's first text, or else the reply event itself
  reply_s   the reply event (the line's settled words)
and for the first 30 s after the welcome, `silent_s`: how many whole seconds held no villager's words or reaction.
Writes DIR/measure.json.
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import time

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC11B65"
SAY_AT = 5.0
LINES = ["Hello! What's going on around here today?", "What's the fight about?", "Is anyone selling bread?",
         "Who here could use a hand?", "Have you seen Ritaro this morning?"]


class WS:
    def __init__(self, r, w):
        self.r, self.w = r, w

    @classmethod
    async def connect(cls, port):
        for _ in range(6000):
            try:
                r, w = await asyncio.open_connection("127.0.0.1", port)
                break
            except OSError:
                await asyncio.sleep(0.1)
        key = base64.b64encode(os.urandom(16)).decode()
        w.write(f"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        await r.readuntil(b"\r\n\r\n")
        return cls(r, w)

    def send(self, obj):
        p = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(p)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n))
        self.w.write(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(p)))

    async def recv(self):
        b1, b2 = await self.r.readexactly(2)
        n = b2 & 0x7F
        if n == 126:
            (n,) = struct.unpack(">H", await self.r.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack(">Q", await self.r.readexactly(8))
        data = await self.r.readexactly(n)
        return None if b1 & 0x0F == 8 else json.loads(data)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def words(m, me):
    """(who, kind) for each villager's words or reaction a message carries."""
    out = []
    if m["type"] in ("react", "speaking") and m.get("who") != me:
        out.append((m["who"], m["type"]))
    if m["type"] == "heard":
        out += [(x["who"], "heard") for x in m.get("lines", [])]
    for e in m.get("events", []) if m["type"] in ("tick", "early") else []:
        d = e.get("data") or {}
        if e.get("actor") != me and (d.get("says") or d.get("text") or d.get("line")):
            out.append((e["actor"], e["kind"]))
    return out


async def session(port, agent, n_lines, log, url):
    ws = await WS.connect(port)
    await asyncio.to_thread(lambda: __import__("urllib.request").request.urlopen(url + "/scale?x=1").read())
    ws.send({"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": agent})
    q: asyncio.Queue = asyncio.Queue()

    async def pump():
        while True:
            m = await ws.recv()
            if m is None:
                return
            await q.put((time.monotonic(), m))
    asyncio.create_task(pump())
    while True:
        t, m = await q.get()
        if m["type"] == "welcome":
            t0, view = t, m["view"]
            break
    seen, lines, cur = [], [], None
    me = agent
    next_say = t0 + SAY_AT
    while True:
        try:
            t, m = await asyncio.wait_for(q.get(), max(0.05, next_say - time.monotonic()) if cur is None else 0.5)
        except asyncio.TimeoutError:
            t, m = time.monotonic(), None
        if m is not None:
            if "view" in m and m["view"] and "present" in m["view"]:
                view = m["view"]
            for who, kind in words(m, me):
                seen.append({"t": round(t - t0, 3), "who": who, "kind": kind})
            log.write(json.dumps({"t": round(t - t0, 3), "type": m["type"],
                                  **({k: m[k] for k in ("who", "text", "act", "done") if k in m})}) + "\n")
            if cur is not None:
                for who, kind in words(m, me):
                    if who != cur["to"]:
                        continue
                    if cur["react_s"] is None:
                        cur["react_s"] = round(t - cur["t"], 3)
                    if kind == "speaking" and m.get("text") and cur["word_s"] is None:
                        cur["word_s"] = round(t - cur["t"], 3)
                    if kind == "reply":
                        cur["word_s"] = cur["word_s"] if cur["word_s"] is not None else round(t - cur["t"], 3)
                        cur["reply_s"] = round(t - cur["t"], 3)
                if cur["reply_s"] is not None or t - cur["t"] > 25:
                    lines.append(cur)
                    cur = None
                    next_say = time.monotonic() + 1.0
                    if len(lines) >= n_lines:
                        break
        if cur is None and time.monotonic() >= next_say:
            near = [p for p in view.get("present", []) if not p.get("asleep")] + \
                   [p for p in view.get("seen", []) if p.get("reach") and not p.get("asleep")]
            if not near:
                next_say = time.monotonic() + 1
                continue
            to = near[0]["id"]
            text = LINES[len(lines) % len(LINES)]
            iid = f"m{len(lines)}"
            cur = {"to": to, "text": text, "t": time.monotonic(), "at_s": round(time.monotonic() - t0, 3),
                   "react_s": None, "word_s": None, "reply_s": None}
            ws.send({"type": "intent", "id": iid, "verb": "act", "args": {"action": "say", "target": to, "text": text},
                     "seen_tick": view["tick"]})
    first30 = [s for s in seen if s["t"] < 30]
    silent = sum(1 for sec in range(30) if not any(sec <= s["t"] < sec + 1 for s in first30))
    return {"lines": lines, "first_words_s": first30[0]["t"] if first30 else None, "silent_s_first_30": silent,
            "seen_first_30": first30}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--agent", type=int, default=0)
    ap.add_argument("--lines", type=int, default=4)
    ap.add_argument("--agents", type=int, default=25)
    ap.add_argument("--start-tick", type=int, default=56)
    ap.add_argument("rest", nargs="*")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    fp = free_port()
    fake = subprocess.Popen([sys.executable, "-I", os.path.join(here, "fake_server.py"), str(fp), str(a.seed)],
                            stdout=subprocess.PIPE, text=True)
    url = fake.stdout.readline().strip()
    import shutil
    import urllib.request
    shutil.rmtree(os.path.join(a.out, "world"), ignore_errors=True)
    urllib.request.urlopen(url + "/scale?x=0").read()  # the steps to the start tick at no wait
    port = free_port()
    world = os.path.join(a.out, "world")
    cmd = [sys.executable, "-m", "asiimov.live", "--out", world, "--sandbox", "--living", "--living-who", "5",
           "--living-triggers", "both", "--agents", str(a.agents), "--seed", str(a.seed), "--mind", "llm",
           "--llm-url", url, "--llm-model", "fake", "--llm-key", "k", "--start-tick", str(a.start_tick),
           "--tps", "0.1", "--port", str(port), "--no-warm-up", *a.rest]
    err = open(os.path.join(a.out, "live.stderr"), "w")
    srv = subprocess.Popen(cmd, cwd=a.checkout, stdout=err, stderr=err)
    try:
        with open(os.path.join(a.out, "messages.jsonl"), "w") as log:
            res = asyncio.run(asyncio.wait_for(session(port, a.agent, a.lines, log, url), 600))
    finally:
        srv.terminate()
        fake.terminate()
        srv.wait()
    res.update(seed=a.seed, agent=a.agent, cmd=cmd[2:])
    with open(os.path.join(a.out, "measure.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("seen_first_30", "cmd")}, indent=1))


if __name__ == "__main__":
    main()
