"""A local fake OpenAI-compatible server for the pre-play check's `fake` arm (no model, $0). Every reply is valid
against the request's own json_schema (the grammar a vLLM server would enforce), so whatever goes wrong downstream
is the engine's or the mind client's, not the reply's. Choices are keyed on the prompt (sha256), so a world is the
same each run apart from thread timing, which the engine's order absorbs.

  hear    "food" where the prompt holds "something to eat" (the body's food ask), else "nothing"
  asks    "yes" where the line read holds "come find me"
  owe     "no"
  decide  yes or no, half each by the prompt's hash
  answer  one-value fields as given; `answer` by hash; `tell` the NAME of the last "Tell NAME to come find me" in
          the prompt where the enum holds it, else nobody; says "All right."; next carry_on
  vow     (engine 67 on) "yes" where the reply read says "come find you", else "no"
  answer  `says` gains "I'll come find you later." on 1 in 4 prompts (by hash), so G2's readings have a promise to read
  plan    work 8-15, socialize 15-17
  deliberate  a branch and its action and target by hash, no steps
"""
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CALLS = []
LOCK = threading.Lock()


def h(text, salt=""):
    return int(hashlib.sha256((salt + text).encode()).hexdigest()[:8], 16)


def fill(schema, text, key=None, salt=""):
    if "anyOf" in schema or "oneOf" in schema:
        opts = schema.get("anyOf") or schema.get("oneOf")
        return fill(opts[h(text, salt + "branch") % len(opts)], text, key, salt + "b")
    if "enum" in schema:
        opts = schema["enum"]
        if key == "tell":
            names = re.findall(r"Tell (.+?) to come find me", text)
            for n in reversed(names):
                if n in opts:
                    return n
            return "nobody" if "nobody" in opts else opts[0]
        if key == "gives":
            return "food" if "something to eat" in text and "food" in opts else ("nothing" if "nothing" in opts else opts[0])
        if key == "next" and "carry_on" in opts:
            return "carry_on"
        return opts[h(text, salt + str(key)) % len(opts)]
    t = schema.get("type")
    if t == "object":
        return {k: fill(v, text, k, salt) for k, v in schema.get("properties", {}).items()}
    if t == "array":
        return [fill(schema["items"], text, key, salt + str(i)) for i in range(schema.get("minItems", 0))]
    if t == "integer":
        return schema.get("minimum", 0)
    if t == "null":
        return None
    if t == "string":
        if key == "says":
            return "All right. I'll come find you later." if h(text, "come") % 4 == 0 else "All right."
        return "fine"
    return None


def reply_for(name, schema, text):
    if name == "plan":
        return {"plan": [{"activity": "work", "start_h": 8, "end_h": 15}, {"activity": "socialize", "start_h": 15, "end_h": 17}]}
    if name == "reflect":
        return {"core": [], "summary": "a day"}
    if name == "asks":
        key = next(iter(schema["properties"]))
        return {key: "yes" if "come find me" in text else "no"}
    if name == "vow":
        key = next(iter(schema["properties"]))
        said = re.search(r'said to [^:]*: "(.*)"\n', text)
        return {key: "yes" if said and "come find you" in said.group(1).lower() else "no"}
    if name == "owe":
        key = next(iter(schema["properties"]))
        return {key: "no"}
    if name == "decide":
        return {"answer": "yes" if h(text, "decide") % 2 else "no"}
    if name == "deliberate":
        out = fill(schema, text, salt="d")
        if isinstance(out, dict) and "then" in out:
            out["then"] = []
        return out
    return fill(schema, text)


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        fmt = body["response_format"]["json_schema"]
        text = body["messages"][0]["content"]
        out = reply_for(fmt["name"], fmt["schema"], text)
        with LOCK:
            CALLS.append({"kind": fmt["name"], "priority": body.get("priority"), "temperature": body.get("temperature")})
        data = json.dumps({"model": body["model"], "choices": [{"message": {"content": json.dumps(out)},
                                                                 "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": len(text) // 4, "completion_tokens": 20}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def start():
    srv = Server(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"
