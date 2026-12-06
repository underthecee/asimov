"""A misbehaving model server: every bad body falls back (or is retried, then a RuntimeError, as a dead server is);
nothing raises a TypeError/KeyError/AttributeError/IndexError/RecursionError out of a mind or the narrator."""
import asyncio
import errno
import http.client
import io
import re
import json
import socket
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import llm, narrate
from asiimov.llm import Hearer, LLMMind
from asiimov.memory import prompt_hash
from asiimov.minds import MindReply, MindRequest

DEEP = "[" * 100_000 + "]" * 100_000  # json.loads raises RecursionError on it


class Resp:
    def __init__(self, data):
        self.data = data

    def read(self):
        if isinstance(self.data, BaseException):
            raise self.data
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def serve(monkeypatch, *bodies):
    """urlopen answers each call with the next body (bytes, a JSON-able object, or an exception read() raises)."""
    it = iter(bodies)

    def urlopen(req, timeout):
        b = next(it)
        if isinstance(b, urllib.error.HTTPError):
            raise b
        return Resp(b if isinstance(b, (bytes, BaseException)) else json.dumps(b).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


def completion(content, **extra):
    return {"model": "m", "choices": [{"message": {"content": content}, "finish_reason": "stop"}], **extra}


def req(kind="plan", view=None, told=None):
    p = "a prompt"
    return MindRequest(kind, 1, 10, p, prompt_hash(p), view or {}, told=told)


BAD_SHAPES = [{"choices": "x"}, {"choices": {"a": 1}}, {"choices": [5]}, {"choices": [{}]},
              {"choices": [{"message": None}]}, {"choices": [{"message": []}]}, {"choices": [{"message": "hi"}]},
              b"<html>502 Bad Gateway</html>", b"\xff\xfe\x00garbage", b"", b'{"choices": [{"message": {"cont',
              http.client.IncompleteRead(b'{"cho'), http.client.RemoteDisconnected("closed"),
              socket.timeout("timed out"), ConnectionResetError(104, "reset"),
              OSError(errno.EHOSTUNREACH, "No route to host"), DEEP.encode()]


@pytest.mark.parametrize("bad", BAD_SHAPES, ids=range(len(BAD_SHAPES)))
def test_a_bad_body_is_retried_then_a_runtime_error(monkeypatch, bad):
    serve(monkeypatch, bad, bad)
    r = LLMMind("http://x", "m", retries=1).decide(req())  # 73: the failure is the call's error reply, not a raise out of the step
    assert r.raw_output == "" and r.finish_reason == "error" and re.search("unreachable after 2 tries", r.sampling["error"])


@pytest.mark.parametrize("bad", BAD_SHAPES[:7], ids=range(7))
def test_a_bad_body_then_a_good_one_is_the_good_one(monkeypatch, bad):
    serve(monkeypatch, bad, completion('{"plan": []}'))
    assert LLMMind("http://x", "m", retries=1).decide(req()).raw_output == '{"plan": []}'


@pytest.mark.parametrize("content", [None, 5, 0, [1], {"says": "x"}, True, ""])
def test_content_that_is_not_a_string_is_no_words(monkeypatch, content):
    serve(monkeypatch, completion(content))
    assert LLMMind("http://x", "m").decide(req()).raw_output == ""


@pytest.mark.parametrize("usage", ["x", [1], 5, None])
def test_usage_that_is_not_an_object_is_no_counts(monkeypatch, usage):
    serve(monkeypatch, completion('{"plan": []}', usage=usage))
    mind = LLMMind("http://x", "m")
    assert mind.decide(req()).raw_output == '{"plan": []}'
    assert mind.calls[-1]["prompt_tokens"] is None


def test_the_hearer_falls_back_on_a_bad_body(monkeypatch):
    monkeypatch.setattr(llm, "hear_prompt", lambda p: p)
    serve(monkeypatch, {"choices": [{"message": None}]}, {"choices": [{"message": None}]})
    gives, how = Hearer(LLMMind("http://x", "m", retries=1))(req("answer", {"gives": ["food", "nothing"]}))
    assert gives is None and how["error"].startswith("RuntimeError")


@pytest.mark.parametrize("content", [DEEP, '{"gives": 5}', '{"gives": ["food"]}', '{"gives": {"a": 1}}', "[1]"])
def test_the_hearer_falls_back_on_odd_words(monkeypatch, content):
    monkeypatch.setattr(llm, "hear_prompt", lambda p: p)
    serve(monkeypatch, completion(content))
    gives, how = Hearer(LLMMind("http://x", "m"))(req("answer", {"gives": ["food", "nothing"]}))
    assert gives is None and "not an answer prompt" not in how.get("error", "")


def test_deep_nesting_in_a_heard_answer_goes_back_as_it_came(monkeypatch):
    serve(monkeypatch, completion(DEEP))
    mind = LLMMind("http://x", "m")
    mind.hear = lambda r: ("nothing", {"model": "m"})
    got = mind.decide(req("answer", {"gives": ["food", "nothing"]}, told={"food": "p1", "nothing": "p2"}))
    assert got.raw_output == DEEP and got.sampling["told"] == "nothing"


def test_deep_nesting_in_an_asked_answer_goes_back_as_it_came():
    mind = LLMMind("http://x", "m")
    r = req("answer", {"asks": ["nothing", "food"], "asks_line": {"who": "A", "to": "B", "line": "hi"}})
    reply = MindReply(DEEP, "m", {}, "stop")
    assert mind._asked(r, reply) is reply


@pytest.mark.parametrize("bad", [{"choices": [{"message": []}]}, {"choices": "x"}, completion(DEEP), completion(5),
                                 completion('{"lines": [{"who": ["x"], "text": "hi"}]}'),
                                 completion('{"lines": [{"who": "x", "text": 5, "to": ["y"]}]}'),
                                 completion('{"lines": 5}'), completion("NaN")])
def test_the_narrator_falls_back_on_a_bad_body(monkeypatch, bad):
    serve(monkeypatch, bad, bad)
    n = narrate.LLMNarrator("http://x", "m")
    it = {"speakers": [1], "people": [1]}
    monkeypatch.setattr(narrate, "_who", lambda it, p: "x")
    assert n._ask("p", it) is None
    serve(monkeypatch, bad, bad)
    assert n._voice("p", 10, set())[0] is None


class Broken(io.RawIOBase):
    def read(self, *a):
        raise http.client.IncompleteRead(b"{", 99)

    readinto = read


def test_a_rejection_whose_body_breaks_off_is_still_a_runtime_error(monkeypatch):
    serve(monkeypatch, urllib.error.HTTPError("http://x", 400, "Bad Request", {}, Broken()))
    r = LLMMind("http://x", "m").decide(req())  # 73: the failure is the call's error reply, not a raise out of the step
    assert r.raw_output == "" and r.finish_reason == "error" and re.search("rejected request: 400", r.sampling["error"])


CUT = {"n": 0}


class Cut(BaseHTTPRequestHandler):
    """A real socket: the first reply breaks off mid-body (IncompleteRead), the next is whole."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        data = json.dumps(completion('{"plan": []}')).encode()
        CUT["n"] += 1
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data if CUT["n"] > 1 else data[:15])


def test_a_reply_cut_mid_body_on_a_real_socket_is_retried(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    srv = ThreadingHTTPServer(("127.0.0.1", 18241), Cut)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        CUT["n"] = 0
        assert LLMMind("http://127.0.0.1:18241", "m", retries=1, timeout=5).decide(req()).raw_output == '{"plan": []}'
        assert CUT["n"] == 2
    finally:
        srv.shutdown()
        srv.server_close()


def test_deep_nesting_in_an_answer_after_a_debt_reading_goes_back_as_it_came(monkeypatch):
    serve(monkeypatch, completion("{}"), completion(DEEP))  # the reading: no; then the answer's words
    owe = {"line": {"who": "A", "to": "B", "line": "you owe me"}}
    r = MindRequest("answer", 1, 10, "a prompt", prompt_hash("a prompt"), {}, owe=owe)
    got = LLMMind("http://x", "m").decide(r)
    assert got.raw_output == DEEP and got.sampling["owe"]["model"] == "m"


def test_a_failed_narration_task_is_retrieved_and_said(capsys):
    from types import SimpleNamespace

    from asiimov import live

    async def main():
        async def boom():
            raise ValueError("bad words")
        hub = SimpleNamespace(narr_tasks=set())
        t = asyncio.create_task(boom())
        hub.narr_tasks.add(t)
        await asyncio.gather(t, return_exceptions=True)
        live.Hub._narrated(hub, t)
        return hub

    assert asyncio.run(main()).narr_tasks == set()
    assert "narration failed: ValueError: bad words" in capsys.readouterr().err
