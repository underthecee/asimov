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
    runner = live.LiveRunner(out, llm.LLMMind("http://x", "m"), 4, 8, mind_kind="llm")
    for _ in range(60):
        runner.step()
    runner.finish()
    events = read_jsonl(os.path.join(out, "events.jsonl"))
    errs = [e for e in events if e.mind is not None and e.mind.get("finish_reason") == "error"]
    assert errs and all(e.mind["raw_output"] == "" and "rejected request: 400" in e.mind["sampling"]["error"]
                        for e in errs)
    assert replay(events).state_hash() == events[-1].data["hash"]
