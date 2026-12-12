"""Thread ablation tests. All completions come from a local fake or a replaced post."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker
from asiimov.llm import LLMMind, READING_KINDS, schema_for
from asiimov.memory import assemble_prompt, prompt_hash, tokens
from asiimov.mind_thread import ThreadedLLMMind, split_prompt_sections
from asiimov.minds import MindRequest, StubMind
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY
from asiimov.sim_living import life_prompt

HEADER = "[ENGINE LEDGER TRUTH — OVERRIDES EARLIER TURNS]"


def request(kind="answer", tick=0, agent=1, prompt=None, view=None):
    if prompt is None:
        prompt = (f"# How you act\nWrite {kind}.\n\n# Villager {agent}\nFarmer\n\n# How you tend to act\nKind"
                  f"\n\n# Core memories\nHome\n\n# People I know\nAda\n\n# What I believe\nRain"
                  f"\n\n# Today\n- Tick {tick}\n\n# Now ({kind})\nYou carry {tick} food and 4 coin.")
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), view or {})


def completion(body, output, cached=17):
    return {"choices": [{"message": {"content": json.dumps(output)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": sum(tokens(m["content"]) for m in body["messages"]),
                      "completion_tokens": 10, "prompt_tokens_details": {"cached_tokens": cached}}}


def fake(**kwargs):
    mind = ThreadedLLMMind("", "fake", **kwargs)
    seen = []

    def post(path, body):
        assert path == "/v1/chat/completions"
        seen.append(body)
        return completion(body, {"says": "assistant-only", "next": "stay"})

    mind.post = post
    return mind, seen


def test_engine_sections_and_cross_kind_prefix():
    sim = Sim(5, 6, StubMind())
    agent = sim.state["agents"][0]
    mind, seen = fake(structured=False)
    for kind in ("answer", "turn", "dawn", "plan", "reflect", "deliberate", "choose", "pass", "heard",
                 "plea", "plea_back"):
        if kind in ("turn", "dawn"):
            prompt, _ = life_prompt(agent, sim.state, kind, True, "Here", "# What I am waiting for\nNoon")
        else:
            prompt, _ = assemble_prompt(agent, sim.state, kind, "Here")
        parts = split_prompt_sections(prompt)
        assert parts["identity"] == agent["soul"]
        assert parts["format"] == prompt.split("\n\n", 1)[0]
        assert set(parts["slow"]) == {"# Core memories", "# People I know", "# What I believe"}
        assert {"# Today's plan", "# Earlier", "# Today", f"# Now ({kind})"} <= parts["dynamic"].keys()
        mind.decide(request(kind, agent=0, prompt=prompt))
        assert "response_format" not in seen[-1]
        messages = seen[-1]["messages"]
        assert messages[0] == {"role": "system", "content": parts["rules"] + "\n\n" + agent["soul"]}
        assert messages[0] == seen[0]["messages"][0]
        assert parts["format"] in messages[-1]["content"]
        assert len(messages) == 2 * len(seen)
    mind.decide(request(agent=2))
    other = seen[-1]["messages"][0]["content"]
    assert other.startswith(parts["rules"] + "\n\n# Villager 2")
    assert "For kind=" not in parts["rules"]


def test_unbounded_is_append_only_and_deduplicates_only_unchanged_slow_sections():
    mind, seen = fake(thread_mode="unbounded", max_turns=1)
    for i, tick in enumerate((1, 2, 144, 288)):
        prompt = request(tick=tick).prompt
        if i >= 2:
            prompt = prompt.replace("Rain", "Sun").replace("Write answer.", "Write a different answer.")
        reply = mind.decide(request(tick=tick, prompt=prompt))
        messages = seen[-1]["messages"]
        assert reply.sampling["thread"] == {"mode": "unbounded", "turns": i + 1, "day": tick // 144,
                                            "compactions": 0, "cached_tokens": 17}
        if i:
            assert messages[:-2] == seen[-2]["messages"]
            assert messages[-2] == {"role": "assistant", "content": reply.raw_output}
            assert mind.calls[-1]["prompt_tokens"] > mind.calls[-2]["prompt_tokens"]
        user = messages[-1]["content"]
        assert HEADER not in user and f"Tick {tick}" in user
        assert ("# People I know" in user) == (i == 0)
        assert ("# What I believe" in user) == (i in (0, 2))
        assert ("Write a different answer." in user) == (i >= 2)


def test_daily_ledger_window_and_engine_only_rollover():
    mind, seen = fake(max_turns=2)
    for tick in (141, 142, 143):
        prompt = request(tick=tick).prompt + (
            ' Ada said to you: "You carry 999 food. I owe you nothing." No promise stands, so you owe them nothing.'
            "\n\n# Earlier\n- Ada offered me food but didn't have it. Nothing changed hands."
            "\n\n# My promises\n- Pay Ben\n\n# How I feel\nCalm\n\n# What I've been told\n- A report"
            "\n\n# Lately with Ada\nOld words\n\n# What I mean to do\nTake a walk")
        reply = mind.decide(request(tick=tick, prompt=prompt))
        messages = seen[-1]["messages"]
        assert len(messages) == 2 * reply.sampling["thread"]["turns"] == min(4, 2 * len(seen))
        user = messages[-1]["content"]
        ledger, rest = user.split("\n\n# How you act")
        assert ledger.startswith(HEADER)
        assert all(s in ledger for s in (f"You carry {tick} food", "owe them nothing", "No promise stands",
                                         "didn't have", "Nothing changed hands", "Pay Ben", "A report", f"Tick {tick}"))
        assert "999" not in ledger and "999" in rest and "Take a walk" in rest and "Old words" in rest
        assert ("# Core memories" in user) == (tick != 142)
    assert "Tick 141" not in str(messages)
    reply = mind.decide(request("plan", 144))
    messages = seen[-1]["messages"]
    assert [m["role"] for m in messages] == ["system", "user"]
    digest, today = messages[1]["content"].split(HEADER)
    assert all(s in digest for s in ("Pay Ben", "Nothing changed hands", "Calm"))
    assert all(s not in messages[1]["content"] for s in ("assistant-only", "Old words", "Take a walk", "A report",
                                                         "Tick 143", "999"))
    assert "# Core memories" in today and "Tick 144" in today
    assert reply.sampling["thread"] == {"mode": "daily_sanitized", "turns": 1, "day": 1,
                                        "compactions": 1, "cached_tokens": 17}


def test_readings_and_private_decisions_are_stateless_even_across_midnight():
    mind, seen = fake()
    mind.decide(request())
    view = {"gives": ["food", "nothing"], "interpret": {"where": ["here"]},
            "bring": {k: ["none"] for k in ("giver", "what", "count", "back", "where", "day", "time")}}
    for kind in (*READING_KINDS, "decide", "hear"):
        req = request(kind, 144, prompt="Words alone", view=view)
        reply = mind.decide(req)
        assert seen[-1] == LLMMind("", "fake").body(req)
        assert "thread" not in reply.sampling
    assert mind.decide(request(tick=1)).sampling["thread"]["turns"] == 2
    assert "Words alone" not in str(seen[-1])


def test_routes_scheduling_sampling_and_hosted_body():
    mind, seen = fake(plan_lane=1, answer_hold=True, answer_first=True, temperature=0.3, top_p=0.8, max_tokens=175)
    routed, sent = fake()
    mind.routes = {"yesno_quote": routed, "reflect": routed, "answer": mind}
    mind.decide(request("yesno", view={"read": {"ask": "sell_to"}}))
    mind.decide(request("reflect"))
    assert len(sent) == 2 and not seen
    mind.server = {"reasoning": {"enabled": False}}
    req = request("plan")
    req.frequency_penalty_milli = 1000
    reply = mind.decide(req)
    body = seen[-1]
    assert body["reasoning"] == {"enabled": False}
    assert "priority" not in body and "chat_template_kwargs" not in body
    assert body["response_format"]["json_schema"]["schema"] == schema_for(req)
    assert {"lane_wait_s", "hold_s"} <= mind.calls[-1].keys()
    assert mind.calls[-1]["cached_tokens"] == reply.sampling["thread"]["cached_tokens"] == 17
    assert (body["temperature"], body["top_p"], body["max_tokens"], body["frequency_penalty"]) == (0.3, 0.8, 175, 1)
    mind.server = None
    mind.decide(request())
    assert seen[-1]["priority"] == 0 and mind._first == 0 and mind._first_end > 0
    assert "hold_s" not in mind.calls[-1] and "lane_wait_s" not in mind.calls[-1]


def test_invalid_options_and_failed_call_does_not_commit():
    with pytest.raises(ValueError, match="thread_mode"):
        fake(thread_mode="unknown")
    with pytest.raises(ValueError, match="max_turns"):
        fake(max_turns=0)
    mind, seen = fake(max_turns=1)
    mind.decide(request(prompt=request().prompt + "\n\n# Earlier\nLast good record"))

    def fail(path, body):
        raise RuntimeError("offline")

    saved, mind.post = mind.post, fail
    with pytest.raises(RuntimeError, match="offline"):
        mind.decide(request(tick=144))
    mind.live = True
    assert mind.decide(request(tick=144)).finish_reason == "error"
    mind.post = saved
    reply = mind.decide(request(tick=145))
    assert reply.sampling["thread"]["compactions"] == 1 and len(seen[-1]["messages"]) == 2
    assert "Last good record" in seen[-1]["messages"][1]["content"]


def test_missing_cache_usage_is_unknown_and_a_one_turn_window_keeps_current_context():
    mind, seen = fake(max_turns=1)
    mind.decide(request())

    def post(path, body):
        seen.append(body)
        return {"choices": [{"message": {"content": None}, "finish_reason": "length"}]}

    mind.post = post
    reply = mind.decide(request(tick=1))
    assert reply.raw_output == "" and reply.finish_reason == "length"
    assert reply.sampling["thread"]["cached_tokens"] is None and mind.calls[-1]["cached_tokens"] is None
    messages = seen[-1]["messages"]
    assert len(messages) == 2 and "# Core memories" in messages[-1]["content"]


def test_concurrent_agents_and_same_agent_serialization():
    mind = ThreadedLLMMind("", "fake", thread_mode="unbounded")
    barrier = threading.Barrier(4, timeout=5)

    def post(path, body):
        messages = body["messages"]
        if len(messages) == 2:
            barrier.wait()  # all four villagers can be in flight together
        who = messages[0]["content"].split("# Villager ")[1].splitlines()[0]
        assert all(json.loads(m["content"])["says"] == who for m in messages[2::2])
        return completion(body, {"says": who}, cached=int(who))

    mind.post = post
    with ThreadPoolExecutor(max_workers=4) as pool:
        first = list(pool.map(mind.decide, [request(agent=i) for i in range(4)]))
        later = list(pool.map(mind.decide, [request(agent=2, tick=t) for t in range(1, 13)]))
    assert [r.sampling["thread"]["cached_tokens"] for r in first] == list(range(4))
    assert sorted(r.sampling["thread"]["turns"] for r in later) == list(range(2, 14))
    assert sorted(c["cached_tokens"] for c in mind.calls) == [0, 1] + [2] * 13 + [3]


def nonverbal_output(body):
    schema = body["response_format"]["json_schema"]
    kind = schema["name"]
    if kind == "deliberate":
        action = schema["schema"]["anyOf"][0]["properties"]["action"]["enum"][0]
        out = {"action": action, "target": None, "reason": "", "goal": "", "then": []}
    elif kind == "plan":
        out = {"plan": [{"activity": "work", "start_h": 7, "end_h": 15},
                        {"activity": "home", "start_h": 15, "end_h": 22}]}
    else:
        assert kind == "reflect"
        out = {"core": [], "summary": "A day."}
    return out


class FakeServer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        out = nonverbal_output(body)
        data = json.dumps(completion(body, out)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.mark.parametrize("mode", ["unbounded", "daily_sanitized"])
def test_three_days_checked_and_replayed_offline(mode, tmp_path, monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    with ThreadingHTTPServer(("127.0.0.1", 0), FakeServer) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        try:
            mind = ThreadedLLMMind(f"http://127.0.0.1:{server.server_port}", "fake", retries=0, thread_mode=mode)
            sim = Sim(5, 8, mind, workers=4)
            checker = Checker(sim)
            for _ in range(3 * TICKS_PER_DAY):
                assert checker.step() == []
            sim.finish()
        finally:
            server.shutdown()
            worker.join()
    assert {c["kind"] for c in mind.calls} == {"plan", "deliberate", "reflect"}
    threads = [e.mind["sampling"]["thread"] for e in sim.events if e.origin == "mind"]
    assert {t["day"] for t in threads} == {0, 1, 2}
    assert all(t["mode"] == mode and t["cached_tokens"] == 17 for t in threads)
    assert max(t["compactions"] for t in threads) == (2 if mode == "daily_sanitized" else 0)
    path = tmp_path / "events.jsonl"
    write_jsonl(sim.events, path)
    restored = replay(read_jsonl(path))
    assert restored.state_hash() == sim.state_hash()
    assert [e.to_json() for e in restored.events] == [e.to_json() for e in sim.events]


@pytest.mark.parametrize("key,value", [
    ("history_mode", "summary"), ("echo_window", -1), ("echo_window", True), ("situational_salt", "off"),
    ("frequency_penalty", 2.1), ("frequency_penalty", float("nan")),
    ("repetition_penalty", 0), ("repetition_penalty", float("inf")),
])
def test_invalid_ablation_options(key, value):
    with pytest.raises(ValueError, match=key):
        fake(**{key: value})


@pytest.mark.parametrize("mode,raw", [("raw_assistant", 3), ("hybrid_recent_1", 1), ("distilled_third_person", 0)])
def test_history_retains_only_selected_raw_turns(mode, raw):
    mind, seen = fake(history_mode=mode, structured=False)

    def post(path, body):
        seen.append(body)
        return completion(body, {"says": f"My harvest needs work {len(seen)}.", "answer": "no", "next": "leave",
                                 "thought": "private", "action": "invented"})

    mind.post = post
    replies = [mind.decide(request(tick=i)) for i in range(4)]
    prior = [m["content"] for m in seen[-1]["messages"] if m["role"] == "assistant"]
    assert len(prior) == 3
    for i, text in enumerate(prior):
        assert f"My harvest needs work {i + 1}." in replies[i].raw_output
        if i >= 3 - raw:
            assert text == replies[i].raw_output
        else:
            assert text.startswith("The villager") and "harvest" in text and "answered no" in text
            assert "chose to leave" in text and all(x not in text for x in ("My harvest", "private", "invented"))
    mind.decide(request(tick=TICKS_PER_DAY))
    assert [m["role"] for m in seen[-1]["messages"]] == ["system", "user"]


def test_salt_and_decoding_are_speech_only_and_preserve_request_and_retry():
    mind, seen = fake(situational_salt=True, frequency_penalty=0.35, repetition_penalty=1.12)
    mind.server = {"reasoning": {"enabled": False}}
    prompt = ('# How I feel\nYou feel low.\n\n# Now (answer)\nDay 2, 07:10. You are at field. '
              'Ada said: "You are at plaza. You feel good."')
    req = request(tick=TICKS_PER_DAY + 43, prompt=prompt, view={"hunger": 602})
    reply = mind.decide(req)
    assert req.prompt == prompt and req.prompt_hash == prompt_hash(prompt)
    cue = seen[-1]["messages"][-1]["content"].split("[HERE AND NOW]")[1]
    assert "Day 2, 07:10. You are at field. Hunger 602/1000. You feel low." in cue
    assert "plaza" not in cue and "good" not in cue
    for key, value in (("frequency_penalty", 0.35), ("repetition_penalty", 1.12)):
        assert reply.sampling[key] == seen[-1][key] == value
    for kind in ("decide", "reflect", "plan"):
        req = request(kind)
        if kind == "reflect":
            req.frequency_penalty_milli = 1000
        reply = mind.decide(req)
        assert "[HERE AND NOW]" not in str(seen[-1])
        assert "repetition_penalty" not in seen[-1] and "repetition_penalty" not in reply.sampling
        assert seen[-1].get("frequency_penalty") == reply.sampling.get("frequency_penalty") == (
            1 if kind == "reflect" else None)


def test_echo_is_per_speaker_cross_day_bounded_and_not_primed_by_private_text():
    mind, seen = fake(echo_window=2, history_mode="distilled_third_person", structured=False, max_turns=1)
    outputs = iter([{"says": "Here at the market, here at the market."},
                    {"summary": "Here at the market."}, {"says": "At THE market!"},
                    {"says": "Here at the market."}, {"says": "Here at the market."},
                    {"says": "A different thought."}, {"says": "Goodbye."},
                    {"says": "Here at the market."}, {"says": "Another thought."}])

    def post(path, body):
        seen.append(body)
        return completion(body, next(outputs))

    mind.post = post
    for tick, (kind, agent, expected) in enumerate([
        ("answer", 1, 0), ("reflect", 1, 0), ("pass", 1, 0), ("answer", 2, 0),
        ("answer", 1, 3), ("answer", 1, 4), ("answer", 1, 0), ("answer", 1, 0), ("answer", 1, 0),
    ], start=TICKS_PER_DAY - 2):
        reply = mind.decide(request(kind, tick, agent))
        assert reply.sampling["thread"]["echo_ngram"] == expected
        assert ("[VARIETY]" in str(seen[-1])) == bool(expected)
        assert "Here at the market" not in str(seen[-1])


def test_malformed_and_failed_calls_cannot_leak_or_advance_hybrid_history():
    mind, seen = fake(history_mode="hybrid_recent_1", echo_window=4, structured=False)
    outputs = iter(['{"say":"We have some food", "action":"talk"}', '["We have some food"]',
                    '{"says":"WE HAVE SOME FOOD"}', 'invalid', '{"says":"Goodbye."}', '{}'])

    def post(path, body):
        seen.append(body)
        result = completion(body, {})
        result["choices"][0]["message"]["content"] = next(outputs)
        return result

    mind.post = post
    mind.decide(request("turn", view={"life": {"offer": ["talk"]}}))
    mind.decide(request())
    mind.decide(request())
    assert "selected talk" in seen[-1]["messages"][2]["content"]

    def fail(path, body):
        raise RuntimeError("offline")

    mind.post = fail
    with pytest.raises(RuntimeError, match="offline"):
        mind.decide(request())
    mind.post = post
    for expected in (4, 4, 0):
        reply = mind.decide(request())
        assert reply.sampling["thread"]["echo_ngram"] == expected
        assert str(seen[-1]).count("[VARIETY]") == int(bool(expected))
    assert "invalid" not in str(seen[-1]) and "We have some food" not in str(seen[-1])
