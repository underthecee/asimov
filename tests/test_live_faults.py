"""Engine 73, live-faults (Steering 2026-12-06, plan/live-hardening-rulings.md): the amounts an intent carries are
bounded, so no client puts a number into the log that a JavaScript reader can't hold exactly; and a player's socket
has TCP keepalive and TCP_USER_TIMEOUT, so a connection that dies without a FIN lets the body go within about a
minute instead of the kernel's ~15."""
import asyncio
import socket

from asiimov import live
from asiimov.sim import TICKS_PER_DAY
from test_live import WS
from test_live_fuzz import bases, world


def _due(near: int) -> int:
    """The due tick nearest `near` from below that falls on the same slot as the base offer's (+72 in a day)."""
    return near - (near - 72) % TICKS_PER_DAY


def _with(base: dict, field: str, v):
    if field == "due":
        return {**base, "later": {**base["later"], "due": v}}
    if field == "things":
        return {**base, "give": {"things": [v]}}
    return {**base, field: v}


def test_an_amount_past_the_bound_is_refused_with_a_receipt_and_one_at_it_is_taken(tmp_path):
    r = world(str(tmp_path / "w"))
    for _ in range(3):
        r.step()
    assert r.inhabit(1, "c1") is None
    r.step()
    by_field = {"thing": "take", "price": "say", "due": "offer", "things": "offer"}
    n = 0
    for field, action in by_field.items():
        base = next(b for b in bases(r) if b["action"] == action and (field != "price" or "price" in b))
        at, past = (_due(live.ID_MAX), _due(live.ID_MAX) + TICKS_PER_DAY) if field == "due" else (live.ID_MAX, live.ID_MAX + 1)
        for v, ok in ((at, True), (past, False)):
            n += 1
            m = {"type": "intent", "id": f"b{n}", "seen_tick": r.sim.state["tick"], "verb": "act",
                 "args": _with(base, field, v)}
            act, why = r._check(m, "inhabitant")
            assert (why is None) == ok, (field, v, why)
            if not ok:
                ack = r.submit(m, client="c1", scope="inhabitant", f=0)
                assert ack["status"] == "rejected" and ack["reason"] == "bad_args", ack
    r.finish()


def test_a_players_socket_gets_keepalive_and_a_bound_on_unacknowledged_data(tmp_path):
    runner = world(str(tmp_path / "w"))

    async def main():
        ready = asyncio.get_running_loop().create_future()
        task = asyncio.ensure_future(live.serve(runner, port=0, paused=True,
                                                started=lambda p, hub: ready.set_result((p, hub))))
        port, hub = await ready
        c = await WS.connect(port)
        c.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "god"})
        assert (await c.recv())["type"] == "welcome"
        (conn,) = hub.conns
        sock = conn.writer.get_extra_info("socket")
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) != 0
        if hasattr(socket, "TCP_USER_TIMEOUT"):
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT) == 60_000
        if hasattr(socket, "TCP_KEEPIDLE"):
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE) == 30
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT) == 3
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(main())
    runner.close()


def test_keepalive_skips_a_missing_socket_and_one_that_refuses_an_option():
    live.keepalive(None)

    class Refuses:
        def setsockopt(self, *a):
            raise OSError("not here")
    live.keepalive(Refuses())


def test_the_model_servers_window_is_read_from_v1_models_and_none_when_it_cant_say():
    import http.server
    import json
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            ok = self.path == "/v1/models" and self.headers.get("Authorization") == "Bearer k"
            body = json.dumps({"object": "list", "data": [{"id": "Qwen/Qwen3-32B", "max_model_len": 8192}]}).encode()
            self.send_response(200 if ok else 401)
            self.end_headers()
            self.wfile.write(body if ok else b"no")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        class C:
            base_url, api_key = f"http://127.0.0.1:{srv.server_address[1]}", "k"
        assert live.model_window(C()) == {"Qwen/Qwen3-32B": 8192}
        C.api_key = "wrong"
        assert live.model_window(C()) is None
        C.base_url = "http://127.0.0.1:9"  # nothing listens: None, not an error
        assert live.model_window(C(), timeout=1) is None
    finally:
        srv.shutdown()


def test_a_refusing_model_server_gives_error_events_the_world_goes_on_and_replays(tmp_path, monkeypatch):
    """73 (1): every call refused (a 400, as vLLM answers a prompt past the context window): no raise out of the
    step, each failed call is one mind event with finish_reason "error", and the log replays to the same hash."""
    import io
    import os
    import urllib.error

    from asiimov import llm
    from asiimov.events import read_jsonl
    from asiimov.replay import replay

    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(b"too long"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    out = str(tmp_path / "w")
    mind = llm.LLMMind("http://x", "m")
    mind.live = True  # as live.bound_calls marks a live world's clients (its deadline needs a real server)
    runner = live.LiveRunner(out, mind, 4, 8, mind_kind="llm")
    for _ in range(60):
        runner.step()
    runner.finish()
    events = read_jsonl(os.path.join(out, "events.jsonl"))
    errs = [e for e in events if e.mind is not None and e.mind.get("finish_reason") == "error"]
    assert errs and all(e.mind["raw_output"] == "" and "rejected request: 400" in e.mind["sampling"]["error"]
                        for e in errs)
    assert replay(events).state_hash() == events[-1].data["hash"]


# ---------------------------------------------------------------- 73 (2): a live call's whole wall time
import json as _json  # noqa: E402
import socketserver  # noqa: E402
import threading as _threading  # noqa: E402
import time as _time  # noqa: E402

import pytest  # noqa: E402

GOOD = _json.dumps({"model": "m", "choices": [{"message": {"content": '{"plan": []}'}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode()


def _server(script):
    """A raw HTTP server whose every connection runs `script(wfile)`: a scripted, possibly endless, reply."""
    class H(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.readline()
            while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                pass
            try:
                script(self.wfile)
            except OSError:
                pass

    class S(socketserver.ThreadingTCPServer):
        daemon_threads, allow_reuse_address = True, True
    srv = S(("127.0.0.1", 0), H)
    _threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _good(w):
    w.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(GOOD) + GOOD)


def _drip_headers(w):
    w.write(b"HTTP/1.1 200 OK\r\n")
    while True:
        w.write(b"X: y\r\n")
        w.flush()
        _time.sleep(0.1)


def _drip_body(w):
    w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n")
    while True:
        w.write(b" ")
        w.flush()
        _time.sleep(0.1)


def _silent(w):
    _time.sleep(30)


def _mind(srv, deadline):
    from asiimov.llm import LLMMind
    m = LLMMind(f"http://127.0.0.1:{srv.server_address[1]}", "m", timeout=10, retries=1)
    m.deadline, m.live = deadline, True
    return m


def _req():
    from asiimov.memory import prompt_hash
    from asiimov.minds import MindRequest
    return MindRequest("plan", 0, 0, "p", prompt_hash("p"), {})


def test_a_call_inside_its_deadline_is_the_servers_reply():
    srv = _server(_good)
    try:
        r = _mind(srv, 5).decide(_req())
        assert r.raw_output == '{"plan": []}' and r.finish_reason == "stop"
    finally:
        srv.shutdown()


@pytest.mark.parametrize("script", [_drip_headers, _drip_body, _silent], ids=["drip-headers", "drip-body", "silent"])
def test_a_dripping_or_silent_server_ends_at_the_calls_deadline_as_a_failed_call(script):
    srv = _server(script)
    try:
        t0 = _time.monotonic()
        r = _mind(srv, 1.0).decide(_req())
        dt = _time.monotonic() - t0
        assert r.raw_output == "" and r.finish_reason == "error", r
        assert dt < 2.5, dt  # the deadline (1 s) and the cut's own slack; a drip used to hold the call for ever
    finally:
        srv.shutdown()


def test_live_gives_every_model_client_the_call_bound_and_two_tries():
    from asiimov.llm import LLMMind
    a, b = LLMMind("http://x", "m"), LLMMind("http://y", "m", retries=3)
    live.bound_calls(a, None, b, object())
    assert (a.deadline, a.retries, b.deadline, b.retries) == (live.LIVE_CALL_S, 1, live.LIVE_CALL_S, 1)
    assert a.live and b.live and not LLMMind("http://z", "m").live
    assert live.LIVE_CALL_S == 60.0


def test_a_dead_server_is_a_failed_call_inside_the_deadline():
    from asiimov.llm import LLMMind
    m = LLMMind("http://127.0.0.1:9", "m", timeout=10, retries=1)  # nothing listens on the discard port
    m.deadline, m.live = 3.0, True
    t0 = _time.monotonic()
    r = m.decide(_req())
    assert r.finish_reason == "error" and "unreachable" in r.sampling["error"] and _time.monotonic() - t0 < 3.5


def test_the_served_world_steps_on_through_a_refusing_model_server(tmp_path, monkeypatch):
    """73 (1), served: every model call refused; a god client steps the world and gets every tick, and the
    server still welcomes a fresh client after them. Before 73 the first refused call ended the server."""
    import io
    import urllib.error

    from asiimov import llm
    from test_live import WS

    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(b"too long"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    mind = llm.LLMMind("http://x", "m")
    mind.live = True
    runner = live.LiveRunner(str(tmp_path / "w"), mind, 4, 8, mind_kind="llm")

    async def main():
        ready = asyncio.get_running_loop().create_future()
        task = asyncio.ensure_future(live.serve(runner, port=0, paused=True,
                                                started=lambda p, hub: ready.set_result(p)))
        port = await ready
        god = await WS.connect(port)
        god.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "god"})
        assert (await god.recv())["type"] == "welcome"
        ticks = 0
        for _ in range(40):
            god.send({"type": "control", "op": "step"})
            while (m := await asyncio.wait_for(god.recv(), 10))["type"] != "tick":
                pass
            ticks += 1
        again = await WS.connect(port)
        again.send({"type": "hello", "protocol": live.PROTOCOL, "scope": "god"})
        assert (await asyncio.wait_for(again.recv(), 10))["type"] == "welcome"
        assert not task.done()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return ticks

    assert asyncio.run(main()) == 40
    errs = [c for c in runner.mind.calls if c["finish_reason"] == "error"]
    runner.close()
    assert errs


def test_a_batch_run_still_stops_on_a_dead_model_server(tmp_path, monkeypatch):
    """Review of #162: outside a live world a failed call still raises, so a pod run against a dead server ends at
    once with crash.jsonl and --resume, instead of filling the run with empty calls it can't take back."""
    import io
    import urllib.error

    from asiimov import llm
    from asiimov.sim import Sim

    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(b"too long"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    sim = Sim(4, 8, llm.LLMMind("http://x", "m"))
    with pytest.raises(RuntimeError, match="rejected request: 400"):
        for _ in range(60):
            sim.step()
