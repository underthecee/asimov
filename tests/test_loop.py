"""Loop mode (asiimov/loop.py), the ceiling experiment: the channel works end to end and the log replays."""
import json

from asiimov.loop import LOOP_DEFAULTS, SEEDS, LoopMind, LoopStub, replay, run, turn_schema
from asiimov.looptrace import load, trace
from asiimov.minds import MindRequest


def test_scripted_relays_arrive_and_the_log_replays(tmp_path):
    out = str(tmp_path / "w")
    sim = run(out, LoopStub(), 17, 30, 2, {**LOOP_DEFAULTS, "seeds": SEEDS}, log=lambda *_: None)
    assert replay(out).state_hash() == sim.state_hash()
    t = trace(load(out))
    relays = [s for s in t["seeds"] if s["id"].startswith("relay")]
    assert len(t["seeds"]) == 6 and all(s["delivered"] for s in relays)
    assert t["village"]["unparsed_turns"] == 0 and not any(e.kind == "talk" for e in sim.events)


def test_a_run_resumes_to_the_same_log(tmp_path):
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    loop = {**LOOP_DEFAULTS, "seeds": SEEDS}
    whole = run(a, LoopStub(), 17, 30, 2, loop, log=lambda *_: None)
    run(b, LoopStub(), 17, 30, 1, loop, log=lambda *_: None)
    again = run(b, LoopStub(), 17, 30, 2, loop, resume=True, log=lambda *_: None)
    assert again.state_hash() == whole.state_hash()
    assert open(a + "/events.jsonl").read() == open(b + "/events.jsonl").read()


def test_words_move_nothing_and_a_turn_names_only_whom_it_may():
    view = {"offer": ["ask_food", "give_food", "seek", "wait"], "say_to": [3], "people": [1, 2, 3],
            "present": [{"id": 3, "kin": False}]}
    s = turn_schema(view, 12)
    by = {tuple(b["properties"]["action"]["enum"]): b["properties"]["target"] for b in s["anyOf"]}
    assert by[("wait",)] == {"type": "null"} and by[("ask_food",)]["enum"] == [3] and by[("seek",)]["enum"] == [1, 2, 3]
    m = LoopMind("http://x", "m", think="qwen", max_tokens=4096)
    body = m.body(MindRequest("turn", 0, 0, "p", "00000000aaaaaaaa", view))
    assert body["chat_template_kwargs"] == {"enable_thinking": True} and body["max_tokens"] == 4096
    assert json.dumps(body["response_format"]["json_schema"]["schema"]) == json.dumps(s)
