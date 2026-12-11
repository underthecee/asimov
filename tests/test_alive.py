"""alive-1 (joon 2026-12-11, latency): a player's line has the readings its answer asks (owe, buy) asked the moment it
is said (LLMMind.read_ahead), so the answer a tick later doesn't ask them one after another in front of its words.
Timing only: the request and its reply are the ones the answer would have had, and the world log is the same."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import live
from asiimov.llm import LLMMind, buy_prompt, owe_prompt
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest, StubMind

SEEN: list = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        kind = body["response_format"]["json_schema"]["name"]
        content = json.dumps({"owes": "no"} if kind == "owe" else {})
        data = json.dumps({"model": "m", "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 9, "completion_tokens": 9}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def url():
    SEEN.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _wait(n):
    deadline = time.time() + 5
    while len(SEEN) < n and time.time() < deadline:
        time.sleep(0.01)

def test_a_reading_asked_ahead_is_the_reading_the_answer_gets_and_is_asked_once(url):
    m = LLMMind(url, "m")
    m.read_ahead("Ana", "Bo", "you owe me", 2, 5, ("owe", "buy"))
    _wait(2)
    assert sorted(b["response_format"]["json_schema"]["name"] for b in SEEN) == ["buy", "owe"]
    p = owe_prompt("Ana", "Bo", "you owe me")
    got = m.decide(MindRequest("owe", 2, 6, p, prompt_hash(p), {}))
    assert json.loads(got.raw_output) == {"owes": "no"} and len(SEEN) == 2  # taken, not asked again
    again = m.decide(MindRequest("owe", 2, 6, p, prompt_hash(p), {}))
    assert again.raw_output == got.raw_output and len(SEEN) == 3  # once only
    q = buy_prompt("Ana", "Bo", "you owe me")
    m.decide(MindRequest("buy", 2, 6, q, prompt_hash(q), {}, seed=7))  # a seed of its own: its own call
    assert len(SEEN) == 4



class Reads:
    """A mind with read_ahead and nothing else: what the runner asks ahead, and when."""
    def __init__(self):
        self.mind, self.got = StubMind(), []

    def decide(self, req):
        return self.mind.decide(req)

    def read_ahead(self, *a):
        self.got.append(a)


def test_the_runner_asks_ahead_once_for_each_line_the_inhabitant_says_with_the_names_and_words_the_answer_reads(tmp_path):
    reads = Reads()
    runner = live.LiveRunner(str(tmp_path / "w"), reads, 3, 8, contracts=True)
    for _ in range(60):
        runner.step()
    me = next(a["id"] for a in runner.sim.state["agents"] if not a["asleep"])
    assert runner.inhabit(me, "c1") is None
    runner.step()
    to = next(a["id"] for a in runner.sim.state["agents"] if a["id"] != me)
    runner.submit({"type": "intent", "id": "s1", "verb": "act", "seen_tick": runner.sim.state["tick"],
                   "args": {"action": "say", "target": to, "text": 'You owe me "two" coin'}}, client="c1", scope="inhabitant")
    for _ in range(3):
        runner.step()
    said = [e for e in runner.sim.events if e.kind == "said" and e.actor == me]
    agents = runner.sim.state["agents"]
    if said:  # the engine took the line (in reach); then it was read ahead once, as the answer's reading reads it
        assert reads.got == [(agents[me]["name"], agents[to]["name"], "You owe me 'two' coin", to, said[0].tick, ("owe",))]
    else:
        assert reads.got == []
