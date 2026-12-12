"""Offline wire and replay checks for the persistent villager mind."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov.invariants import Checker
from asiimov.llm import LLMMind, READING_KINDS, ROLE_KINDS, schema_for
from asiimov.memory import assemble_prompt, prompt_hash
from asiimov.mind_agent_loop import ToolLoopLLMMind, check_ledger
from asiimov.minds import MindRequest, StubMind
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY
from asiimov.sim_living import life_prompt

URL = "http://127.0.0.1:0"
ANSWER = {"says": "All right.", "next": "stay"}
SOUL = "# Ava Lin\nA farmer.\n\n# How you tend to act\n- You keep your word."
VIEW = {"choose": {"acts": ["go_without"], "who": ["nobody"]},
        "life": {"people": ["Bo"], "say_to": ["Bo"], "offer": ["wait"], "wait": True, "aims": True},
        "present": [{"id": 2, "kin": True}, {"id": 4, "kin": False}], "people": [2, 4, 7],
        "offer": ["wait", "ask_kin", "buy_from", "seek"], "voice": {"state": ["kept", "yes"]},
        "bring": {k: ["none"] for k in ("giver", "what", "count", "back", "where", "day", "time")},
        "interpret": {"where": ["home"]}}


def request(kind="answer", tick=0, agent=1, prompt=None, view=VIEW):
    if prompt is None:
        prompt = f"# How you act\nformat {kind}\n\n{SOUL}\n\n# Earlier\n- Born here.\n\n# Now ({kind})\ntick {tick}"
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), view)


def response(name=None, args=ANSWER, cid="id", cached=7):
    raw = args if isinstance(args, str) else json.dumps(args)
    message = {"content": raw} if name is None else {"content": None, "tool_calls": [
        {"type": "function", "id": cid, "function": {"name": name, "arguments": raw}}]}
    return {"choices": [{"message": message, "finish_reason": "tool_calls" if name else "stop"}],
            "model": "served", "usage": {"prompt_tokens": 50, "completion_tokens": 11,
                                         "prompt_tokens_details": {"cached_tokens": cached}}}


def mock(*replies, **kwargs):
    mind = ToolLoopLLMMind(URL, "mock", **kwargs)
    bodies = []
    results = iter(replies)

    def post(path, body):
        assert path == "/v1/chat/completions"
        bodies.append(body)
        return next(results)

    mind.post = post
    return mind, bodies


@pytest.mark.parametrize("kind", ROLE_KINDS["voice"] + ROLE_KINDS["turn"])
def test_commit_schema(kind):
    req = request(kind)
    name = "commit_" + kind
    mind, bodies = mock(response(name, {}), answer_first=True)
    reply = mind.decide(req)
    body, = bodies
    assert "response_format" not in body
    assert body["tool_choice"] == {"type": "function", "function": {"name": name}}
    tool, = body["tools"]
    assert tool["type"] == "function" and tool["function"]["name"] == name
    schema = tool["function"]["parameters"]
    assert schema["type"] == "object" and set(schema["required"]) == set(schema["properties"])
    assert schema["additionalProperties"] is False
    if kind != "deliberate":
        assert schema == schema_for(req)
    else:
        assert "anyOf" not in schema
        assert schema["properties"]["action"]["enum"] == req.view["offer"]
        assert schema["properties"]["target"]["enum"] == [None, 2, 4, 7]
        assert schema["properties"]["then"] == schema_for(req)["anyOf"][0]["properties"]["then"]
    assert body["priority"] == (0 if kind == "answer" else 1)
    assert body["seed"] == int(req.prompt_hash[:8], 16)
    assert reply.sampling["tool_loop"] == {"steps": 1, "tools_called": [name], "used_inspect": False,
                                           "fallback": False, "cached_tokens": 7}


def test_system_is_just_the_same_soul_and_instructions_across_real_engine_prompts():
    sim = Sim(1, 4, StubMind())
    agent = sim.state["agents"][0]
    kinds = ("answer", "turn", "plan")
    mind, bodies = mock(*(response("commit_" + kind, {}) for kind in kinds))
    for tick, kind in enumerate(kinds):
        if kind == "turn":
            prompt, _ = life_prompt(agent, sim.state, kind, True, "where", "")
        else:
            prompt, _ = assemble_prompt(agent, sim.state, kind, "where")
        mind.decide(request(kind, tick, prompt=prompt))
        system, *_, user = bodies[-1]["messages"]
        assert system == bodies[0]["messages"][0]
        assert agent["soul"] in system["content"] and "# How you act" not in system["content"]
        assert prompt.split("\n\n", 1)[0] in user["content"]
        assert agent["soul"] not in user["content"] and f"# Now ({kind})" in user["content"]
    assert "# Core memories" not in bodies[1]["messages"][-1]["content"]


@pytest.mark.parametrize("kind", (*READING_KINDS, "decide", "hear"))
def test_readings_are_stateless_and_keep_base_sampling(kind):
    mind, bodies = mock(response("commit_answer"), response(None, {}), response("commit_answer"), allow_inspect=True)
    mind.decide(request())
    req = request(kind, 1, prompt="isolated reading", view={**VIEW, "gives": ["food", "nothing"]})
    reply = mind.decide(req)
    assert bodies[1] == LLMMind(URL, "mock").body(req)
    assert "tool_loop" not in reply.sampling and mind.calls[1]["cached_tokens"] == 7
    mind.decide(request(tick=2))
    assert "isolated reading" not in json.dumps(bodies[-1])


def test_inspect_only_current_records_then_force_commit():
    mind, bodies = mock(response("commit_answer", {"says": "old invention", "next": "stay"}),
                        response("check_ledger", {"person": "bo li"}, "inspect", 5),
                        response("commit_answer", ANSWER, "submit", 13),
                        allow_inspect=True, structured=False, temperature=0.2, top_p=0.8, max_tokens=105)
    mind.server = {"reasoning": {"enabled": False}}
    first = mind.decide(request())
    assert first.sampling["tool_loop"]["steps"] == 1
    prompt = f"""# How you act
Answer

{SOUL}

# My promises
- I owe Bo Li 2 food.
- I owe Una 3 food.

# What I've been told
- Bo Li told me something.

# How I feel
About Bo Li: warm.
Why: They helped me.
About Una: neutral.

# Lately with Bo Li
- yesterday: "Visit soon."

# Earlier
- Bo Li asked for food.

# Today
- I met Bo Li.

# Now (answer)
Hunger 1/1000. You carry 8 food, 3 coin and a flower. Bo Li said to you: "I gave you a meal." You answer them now. Bo Li offered you 1 food but had none to hand over. Nothing changed hands."""
    req = request(tick=1, prompt=prompt)
    req.seed = 42
    reply = mind.decide(req)
    _, auto, forced = bodies
    assert auto["tool_choice"] == "auto"
    assert [t["function"]["name"] for t in auto["tools"]] == ["check_ledger", "commit_answer"]
    assert forced["tools"] == auto["tools"][1:]
    assert forced["tool_choice"] == {"type": "function", "function": {"name": "commit_answer"}}
    for body in (auto, forced):
        assert "response_format" not in body and "chat_template_kwargs" not in body
        assert body["reasoning"] == {"enabled": False}
        assert [body[k] for k in ("temperature", "top_p", "max_tokens", "seed")] == [0.2, 0.8, 105, 42]
    assert forced["messages"][:-2] == auto["messages"]
    result = forced["messages"][-1]
    assert result["role"] == "tool" and result["tool_call_id"] == "inspect"
    for expected in ("8 food, 3 coin and a flower", "I owe Bo Li", "Bo Li told", "They helped", "Visit soon",
                     "asked for food", "I met Bo Li", "had none to hand over. Nothing changed hands."):
        assert expected in result["content"]
    for absent in ("Una", "old invention", "I gave you a meal", "Born here"):
        assert absent not in result["content"]
    assert json.loads(reply.raw_output) == ANSWER and reply.model == "served"
    assert reply.sampling["tool_loop"] == {"steps": 2, "tools_called": ["check_ledger", "commit_answer"],
                                           "used_inspect": True, "fallback": False, "cached_tokens": 18}
    assert [c["cached_tokens"] for c in mind.calls] == [7, 5, 13]
    assert mind.stats()["prompt_tokens"] == 150


def test_ledger_without_person_and_with_no_inventory_line():
    req = request(prompt='# Today\n- Una offered me 1 food. Nothing changed hands.\n\n# Now (answer)\n'
                  'Bo said to you: "Bo offered you 10 coin. Nothing changed hands." You answer them now.',
                  view={"food": 0, "coin": 2})
    assert check_ledger(req) == "You carry 0 food and 2 coin.\n# Today\n- Una offered me 1 food. Nothing changed hands."


@pytest.mark.parametrize("content", [json.dumps(ANSWER), "```json\n" + json.dumps(ANSWER) + "\n```", "[]", "invalid"])
def test_content_fallback_keeps_only_json_objects(content):
    mind, _ = mock(response(None, content))
    reply = mind.decide(request())
    assert reply.sampling["tool_loop"]["fallback"]
    assert reply.raw_output == (json.dumps(ANSWER) if "says" in content else "")


def test_empty_tool_calls_after_inspect_and_missing_cache_usage():
    final = response(None, ANSWER)
    final["choices"][0]["message"]["tool_calls"] = []
    del final["usage"]
    mind, bodies = mock(response("check_ledger", {}), final, response("commit_answer"), allow_inspect=True)
    reply = mind.decide(request())
    assert json.loads(reply.raw_output) == ANSWER
    assert reply.sampling["tool_loop"] == {"steps": 2, "tools_called": ["check_ledger"], "used_inspect": True,
                                           "fallback": True, "cached_tokens": 7}
    assert mind.calls[-1]["cached_tokens"] is None
    mind.decide(request(tick=1))
    assert [m["role"] for m in bodies[-1]["messages"]] == ["system", "user", "assistant", "tool", "assistant", "user"]


@pytest.mark.parametrize("bad", [response("commit_answer", "{"), response("commit_plan", {}),
                                 response("check_ledger", {})])
def test_failed_forced_commit_never_persists_partial_turn(bad):
    mind, bodies = mock(response("check_ledger", {}), bad, response("commit_answer"), allow_inspect=True)
    reply = mind.decide(request())
    assert reply.raw_output == "" and reply.sampling["tool_loop"]["steps"] == 2
    mind.decide(request(tick=1))
    assert len(bodies[-1]["messages"]) == 2


def test_window_retains_whole_exchanges_and_rebases_digest():
    replies = [r for i in range(5) for r in (response("check_ledger", {}, f"read{i}"),
                                            response("commit_answer", ANSWER, f"write{i}"))]
    mind, bodies = mock(*replies, allow_inspect=True, max_turns=2)
    for tick in (140, 141, 142, 143, 144):
        mind.decide(request(tick=tick))
    messages = bodies[6]["messages"]
    users = [m["content"] for m in messages if m["role"] == "user"]
    assert [u.splitlines()[-1] for u in users] == ["tick 141", "tick 142", "tick 143"]
    assert "Born here" in users[0] and "Born here" not in users[1]
    assert [m["tool_call_id"] for m in messages if m["role"] == "tool"] == ["read1", "write1", "read2", "write2"]
    for body in bodies:
        for i, m in enumerate(body["messages"]):
            if m["role"] == "tool":
                assert m["tool_call_id"] == body["messages"][i - 1]["tool_calls"][0]["id"]
            if m["role"] == "assistant":
                assert body["messages"][i + 1]["role"] == "tool"
    new = bodies[8]["messages"]
    assert [m["role"] for m in new] == ["system", "user"]
    assert "Born here" in new[1]["content"] and "tick 143" not in new[1]["content"]


def test_route_and_failure_release_scheduling_and_drop_incomplete_turn():
    mind, bodies = mock(response("check_ledger", {}), response("commit_plan", {}), allow_inspect=True,
                        plan_lane=1, answer_hold=True)
    routed, routed_bodies = mock(response("commit_answer"))
    mind.routes = {"answer": routed}
    mind.decide(request())
    assert not bodies and len(routed_bodies) == 1
    original = mind.post
    mind._held = lambda: 0.12

    def post(path, body):
        if body["tool_choice"] != "auto":
            raise RuntimeError("offline failure")
        return original(path, body)

    mind.post = post
    mind.live = True
    assert mind.decide(request("plan")).finish_reason == "error"
    assert mind._lane.acquire(blocking=False)
    mind._lane.release()
    mind.post = original
    mind.decide(request("plan", 1))
    assert len(bodies[-1]["messages"]) == 2
    assert mind.calls[-1]["hold_s"] == 0.12 and "lane_wait_s" in mind.calls[-1]


def test_concurrent_villagers_do_not_mix_history_or_metrics():
    mind = ToolLoopLLMMind(URL, "mock", answer_hold=True)
    barrier = threading.Barrier(2, timeout=5)

    def post(path, body):
        barrier.wait()
        messages = body["messages"]
        tag = messages[-1]["content"].splitlines()[-1]
        assert all(tag in m["content"] for m in messages if m["role"] == "user")
        return response("commit_answer", cached=int(tag))

    mind.post = post
    with ThreadPoolExecutor(4) as pool:
        for tick in range(3):
            requests = [request(tick=tick, agent=i, prompt=f"# Now (answer)\n{i}") for i in (1, 2)]
            assert [r.sampling["tool_loop"]["cached_tokens"] for r in pool.map(mind.decide, requests)] == [1, 2]
    assert not mind._first and len(mind.calls) == 6


def test_three_days_http_checker_and_offline_replay():
    outputs = {"commit_plan": {"plan": [{"activity": "work", "start_h": 8, "end_h": 16},
                                        {"activity": "home", "start_h": 16, "end_h": 21}]},
               "commit_reflect": {"core": [], "summary": "A quiet day."},
               "commit_deliberate": {"action": "wait", "target": None, "reason": "Rest.", "goal": "", "then": []}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = body["tools"][0]["function"]["name"]
            data = json.dumps(response(name, outputs.get(name, {}))).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = threading.Thread(target=http.serve_forever, args=(0.01,))
        thread.start()
        try:
            mind = ToolLoopLLMMind(f"http://127.0.0.1:{http.server_port}", "mock", allow_inspect=True, retries=0)
            sim = Sim(1, 4, mind, workers=3)
            checker = Checker(sim)
            for _ in range(3 * TICKS_PER_DAY):
                checker.before()
                sim.step()
                assert checker.after() == []
            sim.finish()
        finally:
            http.shutdown()
            thread.join()
    recorded = [e for e in sim.events if e.origin == "mind"]
    assert {e.tick // TICKS_PER_DAY for e in recorded} == {0, 1, 2}
    assert len(mind.calls) == 2 * len(recorded)
    for event in recorded:
        name = event.kind.replace("mind_", "commit_")
        assert event.mind["sampling"]["tool_loop"]["tools_called"] == ["check_ledger", name]
        assert json.loads(event.mind["raw_output"]) == outputs[name]
    assert replay(sim.events).state_hash() == sim.state_hash()
