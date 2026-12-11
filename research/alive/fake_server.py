"""A fake OpenAI-compatible model server with hosted-like timing, for the alive-in-seconds build's before/after
measure ($0, no model). Every reply fits the request's own json_schema. Timing per call: a time to first token
drawn from TTFT for its kind, then the reply's text at RATE tokens a second (a token taken as 4 characters).
With "stream": true it answers as server-sent events, one chunk per token, as vLLM and OpenRouter do.

The numbers are fitted to the hosted Qwen3-32B speed run on engine 105 (results/raw/living/speed-105): an answer
call there took 1.75 s at p50, a 25-word line is ~40 tokens, so TTFT ~0.5 s and ~35 tokens a second.

    python3 -I research/alive/fake_server.py PORT [SEED]
"""
import hashlib
import json
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RATE = 35.0  # tokens a second
TTFT = {"answer": (0.3, 0.8), "plan": (1.0, 3.0), "reflect": (1.0, 3.0), "turn": (1.0, 3.0), "dawn": (1.0, 3.0),
        "deliberate": (0.6, 1.5), "choose": (0.6, 1.5)}
READ = (0.25, 0.7)  # readings, decide, hear: a few tokens after the first
LINES = ["Ah, you again. I was just telling myself the well rope needs mending before the rain, and nobody listens.",
         "Morning. The market's been loud since dawn and I've barely sold a thing, so don't ask me for favours yet.",
         "If you're looking for bread, Ritaro baked early, but he lent his axe out and he's in a foul mood about it.",
         "I can't stop long. My sister is sick and I promised her I'd be back with something warm before noon.",
         "Well, that depends what you're offering. Coin talks louder than kind words around here these days."]
RNG = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
LOCK = threading.Lock()
SCALE = [1.0]  # GET /scale?x=0 makes every call instant (a world's steps to its start tick), x=1 back to timed


def h(text, salt=""):
    return int(hashlib.sha256((salt + text).encode()).hexdigest()[:8], 16)


def fill(schema, text, key=None):
    if "anyOf" in schema:
        return fill(schema["anyOf"][0], text, key)
    if "enum" in schema:
        opts = schema["enum"]
        for pref in ("carry_on", "nobody", "nothing", "no"):
            if pref in opts and key in ("next", "tell", "say_to", "target", "gives", "answer", "wait_for", "wait_who"):
                return pref
        return opts[h(text, str(key)) % len(opts)]
    t = schema.get("type")
    if t == "object":
        return {k: fill(v, text, k) for k, v in schema.get("properties", {}).items()}
    if t == "array":
        return [fill(schema["items"], text, key) for _ in range(schema.get("minItems", 0))]
    if t == "integer":
        return schema.get("minimum", 0)
    if t == "string":
        return LINES[h(text, "says") % len(LINES)] if key in ("says", "say") else "fine"
    return None


def reply_for(name, schema, text):
    if name == "plan":
        return {"plan": [{"activity": "work", "start_h": 8, "end_h": 15}, {"activity": "socialize", "start_h": 15, "end_h": 20}]}
    if name == "reflect":
        return {"core": [], "summary": "a day"}
    return fill(schema, text)


class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if "x=" in self.path:
            SCALE[0] = float(self.path.split("x=")[1])
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        rf = body.get("response_format") or {}
        js = rf.get("json_schema") or {}
        name, schema = js.get("name", "x"), js.get("schema", {"type": "object", "properties": {}})
        text = body["messages"][-1]["content"]
        content = json.dumps(reply_for(name, schema, text)) if rf else "ok"
        with LOCK:
            lo, hi = TTFT.get(name, READ)
            ttft = RNG.uniform(lo, hi) * SCALE[0]
            rate = RATE / max(SCALE[0], 1e-3)
        toks = [content[i:i + 4] for i in range(0, len(content), 4)]
        if not body.get("stream"):
            time.sleep(ttft + len(toks) / rate)
            out = json.dumps({"model": body.get("model"), "choices": [{"message": {"content": content},
                              "finish_reason": "stop"}], "usage": {"prompt_tokens": len(text) // 4,
                              "completion_tokens": len(toks)}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        time.sleep(ttft)

        def ev(obj):
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.flush()
        for i, t in enumerate(toks):
            ev({"model": body.get("model"), "choices": [{"index": 0, "delta": {"content": t}, "finish_reason": None}]})
            time.sleep(1 / rate)
        ev({"model": body.get("model"), "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        ev({"model": body.get("model"), "choices": [], "usage": {"prompt_tokens": len(text) // 4, "completion_tokens": len(toks)}})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True


def start(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Fake)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


if __name__ == "__main__":
    srv, url = start(int(sys.argv[1]))
    print(url, flush=True)
    threading.Event().wait()
