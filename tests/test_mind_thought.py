"""Lane 2 wire, private history and replay checks. Only the last test uses HTTP, on loopback."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker
from asiimov.llm import LLMMind, READING_KINDS, schema_for
from asiimov.memory import assemble_prompt, prompt_hash
from asiimov.mind_thought import ThoughtThreadMind, thought_schema_for
from asiimov.minds import MindRequest
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY
from asiimov.sim_living import life_prompt

URL = "http://127.0.0.1:1"
PUBLIC = {"says": "Good morning.", "next": "stay"}
PRIVATE = {"inner_thought": "I miss the fields.", "inner_stance": "Curious."}
CORRECTION = ("[LEDGER CORRECTION: Engine records override prior private thought; "
              "discard unverified gift/debt assumptions.]")
MARK = "[scrubbed unverified ledger claim]"


def request(kind="answer", tick=1, agent=0, now="Morning.", ledger="# Today", view=None):
    prompt = (f"# How you act\nFormat for {kind}\n\n# Villager {agent}\nFarmer.\n\n# How you tend to act\nKind."
              f"\n\n{ledger}\n\n# Now ({kind})\n{now}")
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), view or {})


def completion(out, cached=31):
    content = json.dumps(out) if isinstance(out, dict) else out
    return {"model": "served", "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 80, "completion_tokens": 22, "prompt_tokens_details": {"cached_tokens": cached}}}


def fake(*outputs, **kwargs):
    mind = ThoughtThreadMind(URL, "test", **kwargs)
    seen = []
    replies = iter(outputs)

    def post(path, body):
        assert path == "/v1/chat/completions"
        seen.append(body)
        return completion(next(replies, {**PUBLIC, **PRIVATE}))

    mind.post = post
    return mind, seen


@pytest.mark.parametrize("kind", ["answer", "turn", "plan", "reflect", "deliberate"])
def test_extends_only_outer_objects(kind):
    req = request(kind, view={"answers": ["yes"], "people": [2], "kin": [{"id": 2}],
                              "present": [{"id": 2, "kin": True}],
                              "life": {"people": [], "say_to": [], "offer": ["wait"], "wait": False}})
    original = deepcopy(schema_for(req))
    schema = thought_schema_for(req)
    if kind == "deliberate":
        assert len(schema["anyOf"]) > 1
    for branch, base in zip(schema.get("anyOf", [schema]), original.get("anyOf", [original]), strict=True):
        assert branch["properties"] == {**base["properties"], **{k: {"type": "string"} for k in PRIVATE}}
        assert branch["required"] == [*base["required"], *PRIVATE]
        assert branch["additionalProperties"] is False
    assert schema_for(req) == original
    assert ThoughtThreadMind(URL, "m").body(req)["response_format"]["json_schema"]["schema"] == schema


def test_real_formats_stay_in_delta_and_soul_is_stable():
    sim = Sim(5, 5, None)
    agent = sim.state["agents"][0]
    mind, seen = fake()
    for kind in ("answer", "turn", "plan", "reflect"):
        req = request(kind, view={"life": {"people": [], "say_to": [], "offer": ["wait"], "wait": False}})
        if kind == "turn":
            prompt, _ = life_prompt(agent, sim.state, kind, False, "At work", "")
        else:
            prompt, _ = assemble_prompt(agent, sim.state, kind, "At work")
        req.prompt, req.prompt_hash = prompt, prompt_hash(prompt)
        mind.decide(req)
        system, *_, delta = seen[-1]["messages"]
        assert system["role"] == "system" and agent["soul"] in system["content"]
        assert "# How you act" not in system["content"]
        assert delta["content"].startswith(prompt.split("\n\n", 1)[0])
        assert agent["soul"] not in delta["content"]
        assert seen[-1]["max_tokens"] == 280
    assert len({b["messages"][0]["content"] for b in seen}) == 1


def test_private_output_and_cache_metrics():
    mind, seen = fake(temperature=0.3, top_p=0.6, max_tokens=420, answer_first=True, answer_hold=True)
    mind.server = {"reasoning": {"enabled": False}}
    req = request()
    req.seed, req.frequency_penalty_milli = 77, 1000
    reply = mind.decide(req)
    assert json.loads(reply.raw_output) == PUBLIC
    assert reply.model == "served" and reply.finish_reason == "stop"
    assert reply.sampling == {"temperature": 0.3, "top_p": 0.6, "max_tokens": 420, "seed": 77,
                              "structured": True, "frequency_penalty": 1.0,
                              "inner": {**PRIVATE, "cached_tokens": 31, "scrubbed": False, "correction_injected": False}}
    assert mind.calls[-1]["cached_tokens"] == 31 and mind.stats()["prompt_tokens"] == 80
    assert seen[0]["reasoning"] == {"enabled": False}
    assert "chat_template_kwargs" not in seen[0] and "priority" not in seen[0]
    mind.decide(request(tick=2))
    assert json.loads(seen[1]["messages"][-2]["content"]) == {**PUBLIC, **PRIVATE}


@pytest.mark.parametrize("raw", ["{bad", "[1]", "null", '"words"', None])
def test_malformed_replies(raw):
    mind, _ = fake(raw)
    assert mind.decide(request()).raw_output == (raw or "")
    assert json.loads(mind.decide(request()).raw_output) == PUBLIC


def test_bounds_and_unstructured_mode():
    mind, seen = fake({**PUBLIC, "inner_thought": "雪" * 220, "inner_stance": "b" * 130}, structured=False)
    reply = mind.decide(request())
    assert reply.sampling["inner"]["inner_thought"] == "雪" * 220
    mind.decide(request())
    assert "response_format" not in seen[0]
    assert json.loads(seen[1]["messages"][-2]["content"]) == {
        **PUBLIC, "inner_thought": "雪" * 160, "inner_stance": "b" * 100}


@pytest.mark.parametrize("scrub", [True, False])
@pytest.mark.parametrize("tick", [143, 144])
def test_refused_gift_and_debt_across_dawn(scrub, tick):
    claims = {"inner_thought": "Jo handed me two coin.", "inner_stance": "I owe Jo food."}
    mind, seen = fake({**claims, **PUBLIC}, scrub=scrub)
    first = mind.decide(request(tick=142, now="Secret of yesterday."))
    reply = mind.decide(request(tick=tick, ledger="# Earlier\n- Jo offered me two coin but didn't have it. "
                               "Nothing changed hands.", now="No promise stands. You owe them nothing."))
    _, prior, assistant, delta = seen[1]["messages"]
    assert delta["content"].startswith(CORRECTION) is scrub
    assert reply.sampling["inner"]["scrubbed"] is scrub
    assert reply.sampling["inner"]["correction_injected"] is scrub
    for k, v in claims.items():
        assert json.loads(assistant["content"])[k] == (MARK if scrub else v)
        assert first.sampling["inner"][k] == v
    if tick == 144:
        assert "Secret of yesterday" not in prior["content"] and PUBLIC["says"] not in assistant["content"]
        assert "Dawn digest" in prior["content"] and "Jo offered" in prior["content"]
    else:
        assert "Secret of yesterday" in prior["content"]
        assert json.loads(assistant["content"])["says"] == PUBLIC["says"]
    third = mind.decide(request(tick=tick, now="I owe you nothing."))
    assert not third.sampling["inner"]["correction_injected"]
    assert seen[2]["messages"][2] == assistant


@pytest.mark.parametrize("ledger,now,correct", [
    ("# Earlier\n- Jo gave me 1 food", "All quiet.", False),
    ("# Today\n- Jo gave me 1 food", "No promise stands.", False),
    ("# Today\n- Jo gave me 1 food", "Nothing changed hands.", True),
    ("# Today\n- Jo gave me 1 food", "Jo didn't have it.", True),
    ("# Earlier\n- Jo gave me 1 coin", "All quiet.", True),
    ("# Earlier\n- Kai gave me 1 food", "All quiet.", True),
    ("# Earlier\n- gave 1 food to Jo", "All quiet.", True),
    ("# Today\n- Jo said \"I gave you food.\"", "All quiet.", True),
    ("# My promises\n- I owe Jo food.", "All quiet.", True),
    ("# Today", "Jo said \"I gave you food.\"", True),
])
def test_only_engine_evidence_supports_a_gift(ledger, now, correct):
    mind, seen = fake({**PUBLIC, **PRIVATE, "inner_thought": "Jo gave me food."})
    mind.decide(request())
    reply = mind.decide(request(ledger=ledger, now=now))
    assert reply.sampling["inner"]["scrubbed"] is correct
    assert json.loads(seen[1]["messages"][-2]["content"])["inner_stance"] == PRIVATE["inner_stance"]


@pytest.mark.parametrize("now", ["I owe you nothing", "You owe them nothing", "No promise stands", "Morning"])
def test_debt_needs_a_record(now):
    mind, _ = fake({**PUBLIC, **PRIVATE, "inner_stance": "I owe Jo 1 coin."})
    mind.decide(request())
    ledger = "# My promises\n- I owe Jo 1 coin at noon."
    assert not mind.decide(request(ledger=ledger)).sampling["inner"]["scrubbed"]
    assert mind.decide(request(ledger=ledger if now != "Morning" else "# Today", now=now)).sampling["inner"]["scrubbed"]


@pytest.mark.parametrize("record", ["I owe Kai 1 coin.", "I owe Jo 11 coin.", "Jo owes me 1 coin."])
def test_debt_terms_must_match(record):
    mind, _ = fake({**PUBLIC, **PRIVATE, "inner_stance": "I owe Jo 1 coin."})
    mind.decide(request())
    assert mind.decide(request(ledger="# My promises\n- " + record)).sampling["inner"]["scrubbed"]


def test_thread_keeps_only_complete_recent_pairs():
    mind, seen = fake(max_turns=2)
    for i in range(5):
        mind.decide(request(tick=i, now=f"Hour {i}"))
    assert [len(b["messages"]) for b in seen] == [2, 4, 6, 6, 6]
    assert [m["content"].splitlines()[-1] for m in seen[-1]["messages"][1::2]] == ["Hour 2", "Hour 3", "Hour 4"]
    with pytest.raises(ValueError):
        fake(max_turns=0)


def test_stateless_and_routed_kinds_never_enter_thread():
    mind, seen = fake()
    mind.decide(request())
    for kind in (*READING_KINDS, "hear", "decide"):
        req = request(kind, tick=150, view={"gives": ["food", "nothing"], "interpret": {"where": ["home"]},
                                            "bring": dict.fromkeys("giver what count back where day time".split(), ["none"])})
        assert "inner" not in mind.decide(req).sampling
        assert seen[-1] == LLMMind(URL, "test").body(req)
        assert thought_schema_for(req) == schema_for(req)
    route = LLMMind(URL, "routed")
    route.post = lambda path, body: completion({"answer": "yes"})
    mind.routes = {"answer": route, "yesno_quote": route}
    for req in (request(), request("yesno", view={"read": {"ask": "sell_to"}})):
        assert "inner" not in mind.decide(req).sampling
    assert [c["kind"] for c in route.calls] == ["answer", "yesno"]
    mind.decide(request("plan"))
    assert len(seen[-1]["messages"]) == 4 and "Dawn digest" not in str(seen[-1])


def test_same_agent_serializes_while_other_threads_and_metrics_stay_independent():
    mind = ThoughtThreadMind(URL, "test", plan_lane=2, answer_first=True)
    barrier = threading.Barrier(2, timeout=5)
    lengths = {0: [], 1: []}

    def post(path, body):
        assert body["priority"] == 1
        messages = body["messages"]
        agent = int("Villager 1" in messages[0]["content"])
        assert f"Villager {1-agent}" not in str(messages)
        lengths[agent].append(len(messages))
        barrier.wait()
        if len(messages) > 2:
            assert json.loads(messages[-2]["content"])["inner_thought"] == str(agent)
        return completion({"plan": [], **PRIVATE, "inner_thought": str(agent)}, cached=agent)

    mind.post = post
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(mind.decide, [request("plan", agent=i % 2) for i in range(6)]))
    assert lengths == {0: [2, 4, 6], 1: [2, 4, 6]}
    assert [r.sampling["inner"]["cached_tokens"] for r in replies] == [0, 1] * 3
    assert sorted(c["cached_tokens"] for c in mind.calls) == [0] * 3 + [1] * 3
    assert all("lane_wait_s" in c for c in mind.calls)


def test_failed_call_does_not_commit_a_turn_or_leave_the_lane_held():
    mind, seen = fake(plan_lane=1, answer_hold=True)
    post = mind.post

    def fail(path, body):
        raise RuntimeError("offline")

    mind.post = fail
    with pytest.raises(RuntimeError):
        mind.decide(request("plan"))
    mind.live = True
    assert mind.decide(request()).finish_reason == "error"
    assert mind._first == 0 and mind._lane.acquire(blocking=False)
    mind._lane.release()
    mind.post = post
    mind.decide(request())
    assert len(seen[0]["messages"]) == 2


def test_three_days_checked_and_replayed_offline(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fmt = body["response_format"]["json_schema"]
            if fmt["name"] == "plan":
                out = {"plan": [{"activity": "work", "start_h": 8, "end_h": 14},
                                {"activity": "home", "start_h": 14, "end_h": 21}]}
            elif fmt["name"] == "reflect":
                out = {"core": [], "summary": "I went home."}
            else:
                action = fmt["schema"]["anyOf"][0]["properties"]["action"]["enum"][0]
                out = {"action": action, "target": None, "reason": "Time.", "goal": "", "then": []}
            data = json.dumps(completion({**out, **PRIVATE})).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            logs = []
            for workers in (1, 4):
                mind = ThoughtThreadMind(f"http://127.0.0.1:{server.server_port}", "fake", retries=0)
                sim = Sim(5, 8, mind, workers=workers)
                checker = Checker(sim)
                for tick in range(3 * TICKS_PER_DAY):
                    assert not checker.step([{"kind": "fire", "family": 0}] if tick == 200 else [])
                sim.finish()
                assert {c["kind"] for c in mind.calls} == {"plan", "deliberate", "reflect"}
                logs.append([e.to_json() for e in sim.events])
            assert logs[0] == logs[1]
        finally:
            server.shutdown()
            thread.join()
    path = str(tmp_path / "events.jsonl")
    write_jsonl(sim.events, path)
    events = read_jsonl(path)
    for e in events:
        if e.origin == "mind":
            assert e.mind["sampling"]["inner"]["cached_tokens"] == 31
            assert not PRIVATE.keys() & json.loads(e.mind["raw_output"]).keys()
    result = replay(events)
    assert result.state_hash() == sim.state_hash()
    assert [e.to_json() for e in result.events] == logs[0]
