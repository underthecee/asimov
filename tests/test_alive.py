"""alive-1 (joon 2026-12-11, latency): what the inhabitant's screen gets before the tick's end. The answer to its line
streams (`speaking`), the one it speaks to reacts at once (`react`), and the line's readings are asked the moment it
is said (LLMMind.read_ahead). None of it reaches the world log. Ports 18390-18399."""
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import inhabitant, live
from asiimov.llm import LLMMind, buy_prompt, owe_prompt, says_so_far
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest, StubMind
from test_live import WS
from test_live_session import _hello, _serve

ANSWER = {"gives": "nothing", "says": 'He said "hi" é, then \\ left.\nOdd.', "next": "carry_on"}
SEEN: list = []


class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    broken = False

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        kind = body["response_format"]["json_schema"]["name"]
        content = json.dumps(ANSWER if kind == "answer" else {"owes": "no"} if kind == "owe" else {})
        if not body.get("stream"):
            data = json.dumps({"model": "m", "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": 9, "completion_tokens": 9}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(b": PROCESSING\n\n")
        for i in range(0, len(content), 3):
            if Fake.broken and i > 20:
                self.wfile.write(b"data: {not json\n\n")
                break
            self.wfile.write(b"data: " + json.dumps({"model": "m", "choices": [
                {"delta": {"content": content[i:i + 3]}, "finish_reason": None}]}).encode() + b"\n\n")
            self.wfile.flush()
        else:
            self.wfile.write(b'data: {"model": "m", "choices": [{"delta": {}, "finish_reason": "stop"}]}\n\n')
            self.wfile.write(b'data: {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 9}}\n\n')
            self.wfile.write(b"data: [DONE]\n\n")
        self.close_connection = True


@pytest.fixture
def url():
    SEEN.clear()
    Fake.broken = False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _answer():
    p = "say something"
    return MindRequest("answer", 2, 5, p, prompt_hash(p), {"occasion": {"why": "spoken", "who": 1, "detail": "hi"}})


def test_says_so_far_grows_to_the_field_as_written_and_never_shows_half_an_escape():
    for full in (json.dumps(ANSWER), json.dumps(ANSWER, ensure_ascii=False), '{"gives":"x"}'):
        outs = [says_so_far(full[:i]) for i in range(len(full) + 1)]
        assert outs[-1] == json.loads(full).get("says", "")
        assert all(outs[-1].startswith(o) for o in outs)  # never a character it takes back


def test_a_streamed_answer_is_the_same_reply_as_a_plain_one_and_the_tap_sees_its_words_grow(url):
    plain = LLMMind(url, "m").decide(_answer())
    m, seen = LLMMind(url, "m"), []
    m.speaking = lambda req: (lambda text, done=False: seen.append((says_so_far(text), done)))
    got = m.decide(_answer())
    assert (got.raw_output, got.sampling, got.finish_reason) == (plain.raw_output, plain.sampling, plain.finish_reason)
    assert SEEN[1]["stream"] is True and "stream" not in SEEN[0]
    assert {k: v for k, v in SEEN[1].items() if k not in ("stream", "stream_options")} == SEEN[0]
    assert seen[-1] == (ANSWER["says"], True) and len(seen) > 5
    assert m.calls[-1]["completion_tokens"] == 9
    # only an answer streams: a reading through the same client is a plain call
    p = owe_prompt("A", "B", "hi")
    m.decide(MindRequest("owe", 2, 5, p, prompt_hash(p), {}))
    assert "stream" not in SEEN[-1]


def test_a_stream_that_breaks_takes_its_words_back_and_a_live_call_fails_as_any_other(url):
    Fake.broken = True
    m, seen = LLMMind(url, "m", retries=0), []
    m.live = True
    m.speaking = lambda req: (lambda text, done=False: seen.append((says_so_far(text), done)))
    got = m.decide(_answer())
    assert got.finish_reason == "error" and seen[-1] == ("", True)


def test_a_reading_asked_ahead_is_the_reading_the_answer_gets_and_is_asked_once(url):
    m = LLMMind(url, "m")
    m.read_ahead("Ana", "Bo", "you owe me", 2, 5, ("owe", "buy"))
    deadline = time.time() + 5
    while len(SEEN) < 2 and time.time() < deadline:
        time.sleep(0.01)
    assert sorted(b["response_format"]["json_schema"]["name"] for b in SEEN) == ["buy", "owe"]
    p = owe_prompt("Ana", "Bo", "you owe me")
    got = m.decide(MindRequest("owe", 2, 6, p, prompt_hash(p), {}))
    assert json.loads(got.raw_output) == {"owes": "no"} and len(SEEN) == 2  # taken, not asked again
    again = m.decide(MindRequest("owe", 2, 6, p, prompt_hash(p), {}))
    assert again.raw_output == got.raw_output and len(SEEN) == 3  # once only
    q = buy_prompt("Ana", "Bo", "you owe me")
    m.decide(MindRequest("buy", 2, 6, q, prompt_hash(q), {}, seed=7))  # a seed of its own: its own call
    assert len(SEEN) == 4


def _world(tmp_path):
    """A world stepped to a tick where agent `me` has an awake villager in reach, and that villager."""
    runner = live.LiveRunner(str(tmp_path / "w"), StubMind(), 3, 12)
    for _ in range(200):
        runner.step()
        for me in range(12):
            if runner.sim.state["agents"][me]["asleep"]:
                continue
            reach = live.Hub._reach(inhabitant.view(runner.sim, me))
            if reach:
                return runner, me, min(reach)
    raise AssertionError("nobody in reach of anyone")


@pytest.mark.parametrize("alive", [True, False])
def test_the_one_spoken_to_listens_at_once_and_the_answer_words_reach_the_speaker_only(tmp_path, alive):
    runner, me, to = _world(tmp_path)
    port = 18390 + alive

    async def main():
        task, hub = await _serve(runner, port, paused=True, tps=200, alive=alive)
        c, w = await _hello(port, scope="inhabitant", agent=me)
        god, _ = await _hello(port, scope="god")
        got = []
        c.send({"type": "intent", "id": "s1", "verb": "act", "seen_tick": w["view_tick"],
                "args": {"action": "say", "target": to, "text": "Hello there"}})
        threading.Thread(target=runner.speak or (lambda *a: None), args=(to, me, "Hel", False, 9)).start()
        while True:  # a paused world acks the say only when it steps: take what comes within a second
            try:
                got.append(await asyncio.wait_for(c.recv(), 1.0))
            except asyncio.TimeoutError:
                break
        task.cancel()
        return got
    got = asyncio.run(main())
    kinds = [(m["type"], m.get("act"), m.get("who")) for m in got]
    if alive:
        assert ("react", "listens", to) in kinds
        assert any(m["type"] == "react" and m["act"] == "notices" and m.get("welcome") for m in got[:3]) or \
            to not in live.Hub._reach(inhabitant.view(runner.sim, me))
        sp = next(m for m in got if m["type"] == "speaking")
        assert (sp["who"], sp["to"], sp["text"], sp["done"]) == (to, me, "Hel", False)
    else:
        assert not [k for k in kinds if k[0] in ("react", "speaking")]
