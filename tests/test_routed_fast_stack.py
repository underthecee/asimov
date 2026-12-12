"""Offline transport, wrapper and ledger checks for asymmetric Core v2 routing."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import live, persist, roles
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, acts_violations, sayback_violations, typed_violations
from asiimov.llm import KIND_ROLE, LLMMind, leak_flags, role_stats
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest
from asiimov.replay import replay
from test_ablate import _verdict
from test_core_v2_unified import FOOD, population
from test_twoway import CHAT, promise


PROMISE = "I'll bring you 1 food today at 6 pm."
ASK = "Can you spare some cheese for my dinner?"


def response(kind, prompt):
    if kind == "interpret":
        if f': "{PROMISE}"\n\nWhat does' in prompt:
            return dict(promise("food", hour="18"), quote=PROMISE)
        if f': "{ASK}"\n\nWhat does' in prompt:
            return dict(FOOD, quote=ASK)
        return CHAT
    if kind in ("yesno", "decide"):
        return {"answer": "yes"}
    if kind == "plan":
        return {"plan": [dict(activity="socialize", start_h=0, end_h=24)]}
    if kind == "dawn":
        return {"waits": []}
    if kind in ("turn", "deliberate"):
        return {"action": "wait"}
    return {"says": "As an AI, how can I assist you today?", "next": "stay"}


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        kind = body["response_format"]["json_schema"]["name"]
        prompt = body["messages"][-1]["content"]
        self.server.seen.append((kind, body, self.headers.get("Authorization")))
        if prompt == "reject":
            self.send_error(400)
            return
        content = json.dumps(response(kind, prompt))
        data = json.dumps({"model": body["model"], "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 100, "completion_tokens": 9,
                                     "prompt_tokens_details": {"cached_tokens": 60}}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def servers():
    pair = [ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) for _ in range(2)]
    for server in pair:
        server.url = f"http://127.0.0.1:{server.server_port}"
        server.seen = []
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield pair
    for server in pair:
        server.shutdown()
        server.server_close()


class Memory:
    """A delegating wrapper with no transport attributes and request-local character recall."""
    def __init__(self, mind):
        self.clients, self.stats, self.inner = mind.clients, mind.stats, mind

    def decide(self, req):
        if KIND_ROLE[req.kind] in ("voice", "turn"):
            req = replace(req, prompt=f"memory {req.agent_id}\n{req.prompt}")
        return self.inner.decide(req)


def routed(tmp_path, servers, monkeypatch):
    reader, fast = servers
    monkeypatch.setenv("TEST_READER_KEY", "reader-secret")
    spec = {
        "reading": {"url": reader.url, "model": "reader", "key_env": "TEST_READER_KEY",
                    "llm_body": {"provider": {"only": ["a"]}, "reasoning": {"enabled": False}}},
        "decide": {"url": reader.url, "model": "private", "temperature": 0},
        "voice": {"url": fast.url, "model": "fast", "llm_body": {"provider": {"only": ["b"]}}},
        "turn": {"url": fast.url, "model": "fast", "body": {"provider": {"only": ["c"]}}},
    }
    path = tmp_path / "routes.json"
    path.write_text(json.dumps({k: dict(v, unchecked="offline test") for k, v in spec.items()}))
    base = LLMMind(reader.url, "base", api_key="base-secret", plan_lane=2, answer_first=True)
    base.server = {"provider": {"only": ["default"]}}
    mind = Memory(base)
    record = roles.apply(mind, str(path), unchecked_ok=True)
    assert "secret" not in json.dumps(record)
    live.bound_calls(*mind.clients())
    return mind


def test_parallel_wrapped_http_and_warmup(tmp_path, servers, monkeypatch):
    mind = routed(tmp_path, servers, monkeypatch)
    reader, fast = servers
    clients = mind.clients()
    assert len(clients) == 5 and all(c.live and c.deadline == live.LIVE_CALL_S and c.retries == 1 for c in clients)
    warmed = live.warm_up(clients)
    assert len(warmed) == 5 and all(seconds is not None for _, seconds in warmed)
    assert sorted(b["provider"]["only"] for _, b, _ in fast.seen) == [["b"], ["c"]]
    assert all(c.retries == 1 for c in clients) and mind.stats() == {"calls": 0}
    reader.seen.clear()
    fast.seen.clear()
    reqs = [MindRequest(kind, i, 0, str(i), prompt_hash(str(i)), {}) for i, kind in
            enumerate(["answer", "yesno", "decide", "plan"] * 5)]
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(mind.decide, reqs))
    assert [r.model for r in replies] == ["fast", "reader", "private", "fast"] * 5
    assert len(reader.seen) == len(fast.seen) == 10
    for kind, b, key in reader.seen:
        assert "memory" not in b["messages"][0]["content"] and b["temperature"] == 0
        if kind == "yesno":
            assert b["provider"]["only"] == ["a"] and b["reasoning"] == {"enabled": False}
            assert key == "Bearer reader-secret" and "priority" not in b and "chat_template_kwargs" not in b
        else:
            assert kind == "decide" and "provider" not in b and "reasoning" not in b
            assert key is None and b["priority"] == 0 and b["chat_template_kwargs"] == {"enable_thinking": False}
    for kind, b, key in fast.seen:
        assert key is None and b["provider"]["only"] == ["b"] and "reasoning" not in b
        prefix, number = b["messages"][0]["content"].splitlines()
        assert prefix == f"memory {number}" and reqs[int(number)].prompt == number
    assert clients[0].server == {"provider": {"only": ["default"]}}
    failed = mind.decide(replace(reqs[1], prompt="reject"))
    stats = mind.stats()
    assert failed.finish_reason == "error" and stats["calls"] == 21 and not clients[0].calls
    assert stats["routes"]["reading"]["calls"] == 6 and stats["by_role"]["reading"]["errors"] == 1
    assert stats["by_role"]["reading"]["cached_token_ratio"] == 0.6
    assert stats["by_role"]["voice"]["identity_leak"] == 5


def test_alias_preserves_verdict_and_rejects_conflicts(tmp_path):
    path = tmp_path / "routes.json"
    body = {"provider": {"only": ["earned"]}}
    route = dict(url="http://127.0.0.1:9", model="r", llm_body=body, verdict=_verdict(tmp_path, "r", body))
    mind = LLMMind(route["url"], "base")
    path.write_text(json.dumps({"reading": route}))
    roles.apply(mind, str(path))
    assert mind.routes["asks"].server == body
    path.write_text(json.dumps({"reading": dict(route, llm_body={})}))
    with pytest.raises(SystemExit, match="no cell"):
        roles.apply(mind, str(path))
    for change in ({"body": body}, {"llm_body": []}, {"llm_body": {"provider": {"only": "a"}}},
                   {"llm_body": {"messages": []}}, {"llm_body": {"seed": 2}}, {"template": {}}):
        path.write_text(json.dumps({"reading": {**route, **change}}))
        with pytest.raises(SystemExit):
            roles.load(str(path))


def test_role_stats_and_leak_flags():
    assert leak_flags('{"quote":"As an AI, how can I help you?"}') == []
    assert leak_flags('{"say":"I’m a language model."}') == ["identity_leak"]
    assert leak_flags("How MAY I assist you?") == ["assistant_speak"]
    assert leak_flags("I'm the baker's assistant. Let me know when the mill opens.") == []
    calls = [dict(kind="answer", latency_s=i, prompt_tokens=i * 10, completion_tokens=2) for i in range(1, 11)]
    calls[0].update(cached_tokens=10, leaks=["assistant_speak"])
    calls[1].update(cached_tokens=5, leaks=["assistant_speak", "identity_leak"])
    st = role_stats([*calls, dict(kind="interpret", latency_s=1)])
    v = st["voice"]
    assert (v["calls"], v["latency_p50_s"], v["latency_p95_s"]) == (10, 6, 10)
    assert (v["prompt_tokens"], v["completion_tokens"], v["cached_tokens"]) == (550, 20, 15)
    assert v["cache_reported_prompt_tokens"] == 30 and v["cached_token_ratio"] == 0.5
    assert st["reading"]["cached_token_ratio"] is None
    assert (v["assistant_speak"], v["identity_leak"]) == (2, 1)


def test_core_v2_routed_live_replay(tmp_path, servers, monkeypatch):
    monkeypatch.setattr(persist, "generate_population", population)
    mind = routed(tmp_path, servers, monkeypatch)
    world = tmp_path / "world"
    runner = live.LiveRunner(str(world), mind, agents=12, order="shuffle", mind_kind="llm", workers=4,
                             **live.core_v2_stakes())
    sim = runner.sim
    check = Checker(sim)
    runner.run.player[40] = [dict(kind="possess", agent=2), dict(kind="act", action="go_to", place="plaza")]
    for tick, line in [(54, PROMISE), (56, "Yes."), (60, ASK)]:
        runner.run.player[tick] = [dict(kind="act", action="say", target=3, text=line)]
    for tick in range(75):
        check.before(runner.run.player.get(tick, []))
        runner.step()
        assert check.after() == []
    runner.finish()
    assert typed_violations(sim) == acts_violations(sim.events) == sayback_violations(sim.events) == []
    expected = {"interpret": "reader", "yesno": "reader", "decide": "private", "answer": "fast", "turn": "fast"}
    for kind, model in expected.items():
        assert {e.mind["model"] for e in sim.events if e.kind == "mind_" + kind} == {model}, kind
    assert any(e.kind == "contract" and "confirmed" in e.data for e in sim.events)
    assert any(e.kind == "deal" and e.data.get("move") == "asks_food" for e in sim.events)
    rows = [r for r in map(json.loads, (world / "runner.jsonl").read_text().splitlines()) if r["kind"] == "calls"]
    calls = [c for r in rows for c in r["calls"]]
    assert all(r["by_role"] == role_stats(r["calls"]) for r in rows)
    assert role_stats(calls) == mind.stats()["by_role"]
    assert {c["kind"] for c in calls if c["model"] == "reader"} >= {"interpret", "yesno"}
    assert all(b["provider"]["only"] == (["c"] if KIND_ROLE[k] == "turn" else ["b"]) for k, b, _ in servers[1].seen)
    assert mind.stats()["by_role"]["voice"]["assistant_speak"] > 0
    assert "As an AI" not in json.dumps(rows) and "secret" not in json.dumps(rows)
    log = world / "events.jsonl"
    recorded = log.read_text()
    assert all(field not in recorded for field in ("cached_tokens", "latency_s", "identity_leak", "provider"))
    before = [len(s.seen) for s in servers]
    back = replay(read_jsonl(log))
    write_jsonl(back.events, tmp_path / "replayed.jsonl")
    assert before == [len(s.seen) for s in servers]
    assert log.read_bytes() == (tmp_path / "replayed.jsonl").read_bytes() and back.state_hash() == sim.state_hash()
