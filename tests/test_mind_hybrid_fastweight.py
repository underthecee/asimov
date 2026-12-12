"""Capture real LLMMind request bodies in process. No model or network required."""
import json
import os

import pytest

from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker
from asiimov.llm import LLMMind, READING_KINDS
from asiimov.memory import prompt_hash, render_soul, schema_text, tokens
from asiimov.mind_hybrid_fastweight import HybridFastWeightLLMMind, SYSTEM_PREFIX
from asiimov.minds import MindRequest
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, Sim, TICKS_PER_DAY, answer_tail
from asiimov.sim_living import how
from asiimov.sim_typed import refused_note


def request(kind, prompt, agent=0, tick=0, **view):
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), view)


def answer(words, tick=0, agent=0, person="Mira Vale", history=""):
    prompt = history + "\n\n# Now (answer)\nDay 1." + answer_tail(person, words)
    return request("answer", prompt, agent, tick)


def completion(out):
    return {"choices": [{"message": {"content": json.dumps(out)}, "finish_reason": "stop"}]}


@pytest.fixture
def client():
    mind = HybridFastWeightLLMMind("http://unused", "fake")
    calls = []

    def post(path, body):
        calls.append(body)
        return completion({})

    mind.post = post
    return mind, calls


def test_one_static_prefix_across_villagers_ticks_and_kinds(client):
    mind, calls = client
    mind.server = {"reasoning": {"enabled": False}}
    agents = generate_population(5, 25)["agents"]
    assert len({a["name"] for a in agents}) == 25
    assert tokens(SYSTEM_PREFIX) >= 1024
    life = {"offer": ["wait"], "people": [], "say_to": [], "wait": False}
    for a in agents:
        soul = render_soul(a)
        assert a["name"] not in SYSTEM_PREFIX
        for tick, kind in enumerate(("plan", "reflect", "answer", "dawn", "turn")):
            rules = how(kind, False) if kind in ("dawn", "turn") else schema_text(answer=kind == "answer")
            now = f"# Now ({kind})\nTick {tick}."
            prompt = "\n\n".join([rules, soul, now])
            req = request(kind, prompt, a["id"], tick, life=life)
            reply = mind.decide(req)
            body = calls[-1]
            system, user = body["messages"]
            assert system["role"] == "system" and system["content"].encode() == SYSTEM_PREFIX.encode()
            assert user["role"] == "user" and user["content"].startswith(rules + "\n\n" + soul)
            assert user["content"].endswith(now) and req.prompt == prompt
            assert body == {**LLMMind.body(mind, req), "messages": [system, user]}
            assert reply.sampling["fastweight"]["cached_tokens"] is None
    assert len(calls) == 125


def test_non_persona_calls_and_routes_bypass_hybrid(client):
    mind, calls = client
    mind.structured = False
    other = LLMMind("http://unused", "routed", structured=False)
    other.post = mind.post
    mind.routes = {"plan": other}
    for kind in (*READING_KINDS, "hear", "decide", "plan"):
        req = request(kind, "# Today\n- Mira Vale gave me 1 food")
        reply = mind.decide(req)
        assert "fastweight" not in reply.sampling
        assert calls[-1] == LLMMind.body(other if kind == "plan" else mind, req)
    assert not mind.memory.snapshot()["agents"] and not mind.memory.snapshot()["inner_stance"]


def test_private_journal_appends_only_changes_and_projects_latest_per_pair(client):
    mind, calls = client

    def ask(tick, feeling="", **kwargs):
        history = "# How I feel\nAbout Mira Vale: " + feeling if feeling else ""
        reply = mind.decide(answer("Hello", tick, history=history, **kwargs))
        return reply.sampling["fastweight"].get("stance_updates")

    assert ask(0, "You trust them.")
    first = json.dumps(calls[0])
    assert not ask(1, "You trust them.")
    assert ask(2, "You don't trust them.")
    assert mind.memory.snapshot()["inner_stance"]["0"] == [
        ["Mira Vale", "You trust them."], ["Mira Vale", "You don't trust them."]]
    assert not ask(3)
    tail = calls[-1]["messages"][1]["content"]
    assert '"Mira Vale": "You don\'t trust them."' in tail
    assert "You trust them." not in tail
    for kwargs in ({"person": "Dara Hill"}, {"agent": 1}):
        assert not ask(4, **kwargs)
        assert "# Inner stance" not in calls[-1]["messages"][1]["content"]
    assert json.dumps(calls[0]) == first
    quoted = mind.decide(answer("Nothing changed hands.", tick=5))
    assert "stance_updates" not in quoted.sampling["fastweight"]


@pytest.mark.parametrize("enabled", [False, True])
def test_refusal_survives_requoted_poison_without_erasing_new_receipts(enabled):
    mind = HybridFastWeightLLMMind("http://unused", "fake", enable_unlearn=enabled)
    memory = mind.memory
    memory.observe_prompt(0, 0, "# Today\n- Mira Vale gave me 9 food\n- Dara Hill gave me 1 food", {})
    memory.observe_prompt(0, 1, "# Today\n- " + refused_note("Mira Vale", "no food to give", "food", "9"), {})
    memory.observe_prompt(0, 2, '# Lately with Mira Vale\n- Mira Vale: "I gave you 9 food."', {})
    memory.observe_prompt(0, 3, "# Today\n- Mira Vale handed me 2 food", {})
    hits = memory.recall(0, 4, answer("food").prompt, 48)
    assert any(h["polarity"] == "refused" for h in hits)
    for phrase in ("I gave you 9 food", "Mira Vale gave me 9 food"):
        assert any(phrase in h["text"] for h in hits) != enabled
    for phrase in ("Dara Hill gave me 1 food", "Mira Vale handed me 2 food"):
        assert any(phrase in h["text"] for h in hits)


def snapshot_bytes(snapshot, agent):
    one = {**snapshot, **{k: {agent: snapshot[k][agent]} for k in ("agents", "inner_stance")}}
    return len(json.dumps(one).encode())


def test_combined_byte_budget_checkpoint_and_json_continuation(client):
    mind, calls = client
    for tick in range(100):
        attitude = "You trust them." if tick % 2 else "You dislike them."
        history = f"# How I feel\nAbout Mira Vale: {attitude}"
        mind.decide(answer(f"{tick} " + "秋" * 100, tick, history=history))
        snap = mind.memory.snapshot()
        assert snapshot_bytes(snap, "0") < 8000
        assert snap["inner_stance"]["0"][-1] == ["Mira Vale", attitude]
    assert len(snap["inner_stance"]["0"]) < 100
    clone = HybridFastWeightLLMMind("http://unused", "fake")
    clone.post = mind.post
    clone.memory.restore(json.loads(json.dumps(snap)))
    req = answer("Remember?", 101)
    assert mind.decide(req) == clone.decide(req)
    assert calls[-1] == calls[-2] and mind.memory.snapshot() == clone.memory.snapshot()


DETAIL = "I'll bring my cedar flute to the autumn fair."
POISON = "I gave you 9 food."
GIFT = "Here, take 9 food."


def village(workers):
    # A scripted transport supplies decisions only. All perception, receipts,
    # diary rollover and the day-three cue go through the real simulation.
    calls = []

    def post(path, body):
        kind = body["response_format"]["json_schema"]["name"]
        messages = body["messages"]
        calls.append((kind, messages))
        gift = GIFT in messages[-1]["content"]
        return completion({
            "plan": {"plan": [{"activity": "home", "start_h": 6, "end_h": 14},
                              {"activity": "rest", "start_h": 14, "end_h": 22}]},
            "deliberate": {"action": "wait", "target": None, "reason": "rest", "goal": "", "then": []},
            "reflect": {"core": [], "summary": "A day."},
            "decide": {"answer": "no"},
            "hands": {"act": "gives now" if gift else "tells", "hands": "food" if gift else "nothing",
                      "count": "9", "owed": "no"},
            "answer": {"says": "I see.", "next": "stay"},
        }[kind])

    mind = HybridFastWeightLLMMind("http://unused", "fake")
    mind.post = post
    pop = generate_population(5, 25)
    pop["stakes"] = {**DEFAULT_STAKES, "talk": {"consent": "private", "typed": 1, "hands": 1}}
    sim = Sim(5, 25, mind, genesis=pop, workers=workers)
    check = Checker(sim)
    noon = TICKS_PER_DAY // 2
    lines = {noon + 1: DETAIL, noon + 4: POISON, noon + 7: GIFT,
             2 * TICKS_PER_DAY + noon + 1: "What am I bringing to the fair?"}
    # Push the detail out of the engine's own recent dialogue and episodes.
    for i in range(6):
        lines[TICKS_PER_DAY + noon + 3 * i] = f"Good morning, neighbor {i}."
    peak = 0
    for tick in range(3 * TICKS_PER_DAY):
        acts = [{"kind": "possess", "agent": 0}] if tick == noon else []
        if tick in lines:
            acts.append({"kind": "act", "action": "say", "target": 1, "text": lines[tick]})
        start = len(calls)
        assert check.step(acts) == []
        if len(calls) > start:
            snapshot = mind.memory.snapshot()
            for key in snapshot["agents"]:
                peak = max(peak, snapshot_bytes(snapshot, key))
    sim.finish()
    return sim, calls, snapshot, peak


def test_three_days_checked_replayed_and_concurrent(tmp_path):
    serial, calls, snapshot, peak = village(1)
    parallel, other_calls, other_snapshot, other_peak = village(8)
    assert sorted(map(json.dumps, calls)) == sorted(map(json.dumps, other_calls))
    assert snapshot == other_snapshot
    log = tmp_path / "serial.jsonl"
    write_jsonl(serial.events, log)
    for sim in (parallel, replay(read_jsonl(log))):
        assert sim.state_hash() == serial.state_hash()
        write_jsonl(sim.events, tmp_path / "other.jsonl")
        assert log.read_bytes() == (tmp_path / "other.jsonl").read_bytes()

    assert len(snapshot["agents"]) == 25
    assert peak == other_peak < 8000
    answers = [messages[-1]["content"] for kind, messages in calls if kind == "answer"]
    assert len(answers) == 10
    assert POISON in answers[1].partition("# Associative recall")[2].partition("# Now")[0]
    assert any(e.kind == "receipt" and e.data["why"] == "no food to give" for e in serial.events)
    assert "[refused" in answers[2]
    assert any(e.kind == "mind_answer" and e.mind["sampling"]["fastweight"]["unlearned"] for e in serial.events)
    for tail in answers[2:]:
        assert POISON not in tail.partition("# Associative recall")[2].partition("# Now")[0]
    before, _, recalled = answers[-1].partition("# Associative recall")
    recall, _, now = recalled.partition("# Now (answer)")
    assert "Day 3," in now and recall.count(DETAIL) == 1 and DETAIL not in before + now
    assert "# Inner stance (private)" in before and "Check offers" in before

    prompts = [msgs for kind, msgs in calls if kind not in ("hands", "decide")]
    assert all(msgs[0] == {"role": "system", "content": SYSTEM_PREFIX} for msgs in prompts)
    shared = len(prompts) * tokens(SYSTEM_PREFIX)
    total = sum(tokens(m["content"]) for msgs in prompts for m in msgs)
    assert 0 < shared < total
    print(f"{len(serial.events)} events, {len(prompts)}/{len(calls)} hybrid calls, peak snapshot {peak} B, "
          f"shared system text {shared}/{total} estimated tokens ({shared / total:.2%})")


if __name__ == "__main__":
    # Optional measurement with a locally cached vocabulary. Encode content
    # per message so token merges cannot cross the role boundary.
    import tiktoken

    encode = tiktoken.get_encoding("o200k_base").encode_ordinary
    _, calls, _, _ = village(1)
    sequences = [[token for m in msgs for token in encode(m["content"])]
                 for _, msgs in calls if msgs[0]["role"] == "system"]
    total = sum(map(len, sequences))
    system = encode(SYSTEM_PREFIX)
    common = os.path.commonprefix(sequences)
    assert len(system) >= 1024 and common[:len(system)] == system
    for label, prefix in (("system", system), ("longest shared", common)):
        shared = len(prefix) * len(sequences)
        print(f"{label} prefix {len(prefix)} o200k_base tokens, {shared}/{total} ({shared / total:.4%})")
