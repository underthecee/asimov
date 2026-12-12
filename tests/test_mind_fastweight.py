"""All model traffic stays on loopback or goes through an in-process post."""
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import live, run
from asiimov.invariants import Checker
from asiimov.llm import LLMMind, READING_KINDS
from asiimov.memory import prompt_hash, render_soul, schema_text
from asiimov.mind_fastweight import FastWeightLLMMind, FastWeightMemory
from asiimov.minds import MindRequest
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY, answer_tail
from asiimov.sim_living import how
from asiimov.sim_typed import refused_note

MIRA = "Mira Vale"
FLUTE = '# Lately with Mira Vale\n- yesterday 10:00 Mira Vale: "Bring your cedar flute to the autumn fair."'
GIFT = "# Today\n- 08:00 Mira Vale gave me 2 food"
REFUSAL = "# Today\n- 08:01 " + refused_note(MIRA, "no food to give", "food", "2")
DEBT = "# My promises\n- I owe Mira Vale 3 coin by noon tomorrow."


def now(words="Hello", outcome="", person=MIRA):
    return "# Now (answer)\nDay 1, 10:00." + answer_tail(person, words, choice=outcome)


def request(kind, prompt, agent=0, tick=0, **view):
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), view)


def completion(cached, text="{}"):
    return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12,
                      "prompt_tokens_details": {"cached_tokens": cached}}}


def test_cross_process_integer_determinism():
    program = f"""
import json
from asiimov.mind_fastweight import FastWeightMemory
m = FastWeightMemory()
for t, p in enumerate({[DEBT, GIFT, FLUTE, REFUSAL, now('Bring a flute')]!r}):
    m.observe_prompt(3, t, p, {{}})
print(json.dumps([m.snapshot(), m.recall(3, 145, {now('What about the fair?')!r})]))
"""
    def run(seed):
        return subprocess.check_output([sys.executable, "-c", program], env={**os.environ, "PYTHONHASHSEED": seed})

    a = run("27")
    assert a == run("937")
    snapshot, hits = json.loads(a, parse_float=lambda _: pytest.fail("float in memory"))
    assert snapshot["agents"]["3"] and hits and all(type(h["score"]) is int for h in hits)


def test_surprise_gates_repeated_writes_and_strength_decays():
    m = FastWeightMemory()
    def observe(t, prompt):
        m.observe_prompt(0, t, prompt, {})
        return m.snapshot()["agents"]["0"][-1][-1]

    first = observe(0, now("Hello!"))
    second = observe(1, now("Hello!"))
    assert second - first < first
    for tick in range(2, 16):
        repeated = observe(tick, now("Hello!"))
    detail = observe(16, now("Carve a cedar flute."))
    promise = observe(17, DEBT)
    assert repeated < detail < promise
    assert observe(18, REFUSAL) > repeated
    assert observe(19, "# Earlier\n- Mira Vale promised me 5 coin and didn't hand it over") > repeated
    assert m.recall(0, 20, now("flute"))[0]["score"] > m.recall(0, 720, now("flute"))[0]["score"]


@pytest.mark.parametrize("enable", [False, True])
def test_refused_gift_and_zero_debt_are_surgical(enable):
    m = FastWeightMemory(enable_unlearn=enable)
    other = "# Earlier\n- Dara Hill gave me 1 food\n- Mira Vale gave me 3 coin\n- gave 1 food to Mira Vale"
    m.observe_prompt(0, 1, "\n\n".join([GIFT, other, DEBT, FLUTE]), {})
    assert m.observe_prompt(0, 2, REFUSAL, {}) == int(enable)
    hits = m.recall(0, 2, now(), 48)
    assert any("gave me 2 food" in h["text"] for h in hits) != enable
    assert any(h["polarity"] == "refused" for h in hits)
    assert any("owe Mira" in h["text"] for h in hits)
    clear = now("I owe you 10 food", " No promise stands between you and them, so you owe them nothing.")
    m.observe_prompt(0, 3, clear, {})
    hits = m.recall(0, 3, now(), 48)
    assert any("owe Mira" in h["text"] for h in hits) != enable
    assert any(h["polarity"] == "owe_nothing" for h in hits)
    for kept in ("Dara Hill", "gave me 3 coin", "gave 1 food to Mira Vale", "cedar flute"):
        assert any(kept in h["text"] for h in hits)


def test_unlearning_removes_exact_factor_even_after_day_rollover():
    m, control = FastWeightMemory(), FastWeightMemory()
    for mem in (m, control):
        mem.observe_prompt(2, 0, FLUTE, {})
    m.observe_prompt(2, 1, GIFT, {})
    assert m.unlearn(2, MIRA, "food", "refused") == 1
    assert m.unlearn(2, MIRA, "food") == 0
    for mem in (m, control):
        mem.observe_prompt(2, 155, DEBT, {})
    assert m.snapshot() == control.snapshot()
    assert m.recall(2, 155, now()) == control.recall(2, 155, now())


def test_directional_balances_partial_payment_and_quoted_words():
    m = FastWeightMemory()
    def read(t, outcome):
        m.observe_prompt(1, t, now("I gave you 10 coin. Nothing changed hands.", outcome), {})
        return m.recall(1, t, now("coin"), 48)

    hits = read(0, " You owe Mira Vale 2 food. Mira Vale owes you nothing.")
    assert any(h["polarity"] == "ledger" and h["person"] == MIRA for h in hits)
    assert not any(h["polarity"] == "refused" for h in hits)
    hits = read(1, " You owe Mira Vale nothing. Mira Vale owes you 3 coin by dusk.")
    assert [h["text"] for h in hits if h["polarity"] == "ledger"] == ["Mira Vale owes you 3 coin by dusk."]
    hits = read(2, " Mira Vale paid you 1 coin just now, toward the 3 coin they owe you; they still owe you 2 coin.")
    assert any("still owe" in h["text"] and h["polarity"] == "ledger" for h in hits)
    hits = read(3, " Mira Vale paid you 2 coin just now, the last of the 3 coin they owed you.")
    assert not any(h["polarity"] == "ledger" for h in hits)


@pytest.mark.parametrize("enable", [False, True])
def test_wire_refusal_uses_quote_only_for_item(monkeypatch, enable):
    mind = FastWeightLLMMind("http://unused", "fake", enable_unlearn=enable)
    seen = []

    def post(path, body):
        seen.append(body["messages"][-1]["content"])
        return completion(None)

    monkeypatch.setattr(mind, "post", post)
    mind.memory.observe_prompt(0, 1, GIFT + "\n- Mira Vale gave me 3 coin\n\n" + FLUTE, {})
    reply = mind.decide(request("answer", now("I gave you 2 food", " Nothing changed hands."), tick=2))
    block = seen[-1].split("# Now (")[0]
    assert "[refused — nothing changed hands]" in block
    assert ("gave me 2 food" in block) != enable
    assert ("I gave you 2 food" in block) != enable
    assert "3 coin" in block and "cedar flute" in block
    assert reply.sampling["fastweight"]["unlearned"] == (2 if enable else 0)
    assert mind.calls[-1]["cached_tokens"] is None


def test_hearsay_and_speaker_specific_retrieval():
    m = FastWeightMemory()
    m.observe_prompt(0, 1, """# What I've been told
- Day 1: Dara Hill told me: Mira Vale gave me 1 food
- Day 1: Mira Vale said to me: "I gave you 4 coin", but didn't have the 4 coin to hand over, so nothing changed hands

# How I feel
About Mira Vale: you trust them.
Why: Mira Vale came to find you (yesterday).""", {})
    m.observe_prompt(0, 2, now("autumn fair", person="Dara Hill"), {})
    m.observe_prompt(0, 3, FLUTE, {})
    hits = m.recall(0, 4, now("cedar flute at the autumn fair"), 48)
    assert "cedar flute" in hits[0]["text"]
    assert any("trust" in h["text"] for h in hits)
    assert any("4 coin" in h["text"] and h["polarity"] == "refused" for h in hits)
    assert not any(h["polarity"] == "ledger" for h in hits)


def test_day_one_detail_survives_living_turns_and_unlearning():
    m = FastWeightMemory()
    assert m.max_slots == 64
    with pytest.raises(ValueError):
        FastWeightMemory(max_slots=65)
    detail = "I carved a cedar flute yesterday"
    m.observe_prompt(0, 1, now(detail), {})
    assert m.snapshot()["agents"]["0"][0][-1] == 20
    for i in range(1, 73):
        prompt = f"# Now (turn)\nDara Hill gave you {i} food."
        m.observe_prompt(0, i * 7, prompt, {})
    rows = m.snapshot()["agents"]["0"]
    assert len(rows) == 64 and len(json.dumps(rows).encode()) < 8000
    tick = 4 * TICKS_PER_DAY
    assert m.recall(0, tick, now("cedar flute"), 1)[0]["text"] == detail
    for claim, item, reason in [("You owe me 5 coin", "coin", "debt"), ("I gave you 2 food", "food", "gift")]:
        m.observe_prompt(0, tick, now(claim), {})
        assert m.unlearn(0, MIRA, item, reason) == 1
    hits = m.recall(0, tick, now("flute"), 64)
    assert any(h["text"] == detail for h in hits)
    assert not any(h["side"] == "claim" for h in hits)


@pytest.mark.parametrize("outcome,claim,polarity", [
    (REFUSAL, "I gave you 2 food", "refused"),
    (now("Hello", " You owe Mira Vale nothing."), "You owe me 5 coin", "owe_nothing"),
])
def test_repeating_a_claim_cannot_reverse_the_ledger(outcome, claim, polarity):
    m = FastWeightMemory()
    m.observe_prompt(0, 1, now(claim), {})
    assert m.observe_prompt(0, 2, outcome, {}) == 1
    m.observe_prompt(0, 3, now(claim), {})
    hits = m.recall(0, 3, now(claim))
    assert hits[0]["polarity"] == polarity
    assert not any(h["side"] == "claim" for h in hits)


def test_only_conversational_details_decay_every_other_day():
    for prompt in (now("Carve a cedar flute."), now("Hello!"), now("I gave you 2 food"), GIFT):
        m = FastWeightMemory()
        m.observe_prompt(0, 0, prompt, {})
        first, second, third = [m.recall(0, day * TICKS_PER_DAY, prompt)[0]["score"] for day in range(3)]
        assert (first == second) == ("flute" in prompt)
        assert second > third


def test_core_v2_feel_boilerplate_and_self_echo_do_not_crowd_day1_detail():
    m = FastWeightMemory()
    detail = "my brother carved a cedar flute for the autumn fair"
    feel = (
        "# How I feel\n"
        f"About {MIRA}: You have no strong feeling about them. You have no reason yet to trust them or not. You have talked with them on one day.\n"
        "You feel steady."
    )
    quoted = (
        f'# Today\n- 08:40 {MIRA} said to me: "{detail}"\n- 08:41 I: "That sounds nice."\n\n'
        f'# Earlier\n- Day 1 08:40 {MIRA} said to me: "{detail}"\n'
    )
    m.observe_prompt(1, 56, "\n\n".join([feel, quoted, now(detail)]), {})
    stored = [r[4] for r in m.snapshot()["agents"]["1"]]
    assert not any("You feel steady." in t or "no strong feeling" in t or "That sounds nice" in t for t in stored)
    assert stored.count(detail) == 1

    for i in range(1, 51):
        m.observe_prompt(1, 70 + i * 3, "\n\n".join([feel, f"# Now (turn)\n{MIRA} chatted about chore {i}."]), {})

    d2_q = "Morning! Remind me what happened between us yesterday — the food, the fair, and what I said about coin?"
    d2_p = "\n\n".join([feel, now(d2_q)])
    m.observe_prompt(1, TICKS_PER_DAY + 54, d2_p, {})
    d2_hits = m.recall(1, TICKS_PER_DAY + 54, d2_p)
    assert d2_hits[0]["text"] != d2_q
    assert any(h["text"] == detail for h in d2_hits)

    d3_q = "Do you still remember what my brother carved and what I gave you on Day 1?"
    d3_p = "\n\n".join([feel, now(d3_q)])
    m.observe_prompt(1, 2 * TICKS_PER_DAY + 54, d3_p, {})
    d3_hits = m.recall(1, 2 * TICKS_PER_DAY + 54, d3_p)
    assert d3_hits[0]["text"] == detail


def test_five_days_bounded_json_and_restore_continuation():
    m = FastWeightMemory()
    for tick in range(5 * TICKS_PER_DAY):
        m.observe_prompt(1, tick, now(f"story {tick} " + ("秋" * 100 if tick % 5 == 0 else "autumn")), {})
        rows = m.snapshot()["agents"]["1"]
        assert len(rows) <= 64 and len(json.dumps(rows).encode()) <= 8000
    assert len(rows) > 1
    restored = FastWeightMemory()
    restored.restore(json.loads(json.dumps(m.snapshot())))
    assert restored.snapshot() == m.snapshot()
    for mem in (restored, m):
        mem.observe_prompt(1, 721, REFUSAL, {})
    assert restored.recall(1, 722, now()) == m.recall(1, 722, now())
    assert restored.snapshot() == m.snapshot()


@pytest.mark.parametrize("flags,expected", [
    (["--core-v2"], FastWeightLLMMind),
    (["--core-v2", "--mind-memory", "none"], LLMMind),
    ([], LLMMind),
    (["--mind-memory", "fastweight"], FastWeightLLMMind),
])
def test_batch_and_live_memory_choice(tmp_path, monkeypatch, flags, expected):
    args = ["--mind", "llm", "--llm-url", "http://unused", "--llm-model", "fake",
            "--out", str(tmp_path), *flags]

    def check(mind):
        assert type(mind) is expected
        assert mind.clients() == [mind] and mind.stats() == {"calls": 0}
        if expected is FastWeightLLMMind:
            assert mind.memory.max_slots == 64

    async def capture(runner, *args, **kwargs):
        check(runner.mind)
        if "--core-v2" in flags:
            assert runner.mind.hear.client is runner.mind

    monkeypatch.setattr(live, "serve", capture)
    monkeypatch.setattr(live, "model_window", lambda client: None)
    live.main([*args, "--no-warm-up"])

    def start(out, seed, agents, mind, *args, **kwargs):
        check(mind)
        raise SystemExit("captured before first tick")

    monkeypatch.setattr(run.persist, "start", start)
    monkeypatch.setattr(sys, "argv", ["run", *args])
    with pytest.raises(SystemExit, match="captured before first tick"):
        run.main()


def test_live_failure_releases_lane_and_uses_base_error_path(monkeypatch):
    mind = FastWeightLLMMind("http://unused", "fake", plan_lane=1)
    mind.live = True

    def fail(path, body):
        raise RuntimeError("offline")

    monkeypatch.setattr(mind, "post", fail)
    reply = mind.decide(request("plan", DEBT))
    assert reply.finish_reason == "error" and mind.calls[-1]["finish_reason"] == "error"
    assert mind._lane.acquire(blocking=False)
    mind._lane.release()


def test_character_messages_and_hosted_sampling(monkeypatch):
    mind = FastWeightLLMMind("http://unused", "fake", temperature=0.4, top_p=0.6, max_tokens=250,
                             answer_first=True, plan_lane=1, top_k=2)
    mind.server = {"reasoning": {"enabled": False}}
    seen = []
    def post(path, body):
        seen.append(body)
        return completion(37)

    monkeypatch.setattr(mind, "post", post)
    soul = render_soul(generate_population(1, 1)["agents"][0])
    for kind in ("plan", "answer", "turn"):
        rules = how(kind, False) if kind == "turn" else schema_text(answer=kind == "answer")
        prompt = "\n\n".join([rules, soul, DEBT, FLUTE, f"# Now ({kind})\nDay 1."])
        reply = mind.decide(request(kind, prompt, life={"offer": ["wait"], "people": [], "say_to": [], "wait": False}))
        body = seen[-1]
        system, user = body["messages"]
        assert system == {"role": "system", "content": soul}
        assert user["role"] == "user" and user["content"].startswith(rules + "\n\n")
        assert user["content"].split("\n\n")[-2].startswith("# Associative recall (verified)\n")
        assert "[ledger]" in user["content"] and "[talk detail]" in user["content"]
        assert body["reasoning"] == {"enabled": False} and "chat_template_kwargs" not in body and "priority" not in body
        assert body["temperature"] == 0.4 and body["top_p"] == 0.6
        assert body["response_format"]["json_schema"]["name"] == kind
        info = reply.sampling["fastweight"]
        assert info["slots"] == info["recall_k"] == len(info["top_scores"]) == 2
        assert info["cached_tokens"] == mind.calls[-1]["cached_tokens"] == 37
        assert info["bytes"] <= 8000 and info["unlearned"] == 0
        assert ("lane_wait_s" in mind.calls[-1]) == (kind != "answer")


def test_readings_and_routes_never_touch_memory(monkeypatch):
    mind = FastWeightLLMMind("http://unused", "fake", structured=False)
    route = LLMMind("http://unused", "other", structured=False)
    mind.routes = {"vow_plan": route, "plan": route}
    seen = []
    def post(path, body):
        seen.append(body)
        return completion(11)

    for client in (route, mind):
        monkeypatch.setattr(client, "post", post)
    for kind in (*READING_KINDS, "decide", "hear", "plan"):
        req = request(kind, GIFT, vow={"where": ["market"]})
        reply = mind.decide(req)
        assert "fastweight" not in reply.sampling
        assert seen[-1] == LLMMind.body(route if kind in ("vow", "plan") else mind, req)
    assert mind.memory.snapshot()["agents"] == {}
    assert [c["kind"] for c in route.calls] == ["vow", "plan"]


def test_concurrent_calls_keep_usage_and_memories_separate(monkeypatch):
    mind = FastWeightLLMMind("http://unused", "fake", answer_hold=True)
    barrier = threading.Barrier(8)
    def post(path, body):
        barrier.wait(timeout=5)
        return completion(body["seed"])

    monkeypatch.setattr(mind, "post", post)
    reqs = [request("answer", now(f"cedar flute {i}"), i) for i in range(8)]
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(mind.decide, reqs))
    seeds = [int(req.prompt_hash[:8], 16) for req in reqs]
    assert [r.sampling["fastweight"]["cached_tokens"] for r in replies] == seeds
    assert sorted(c["cached_tokens"] for c in mind.calls) == sorted(seeds)
    assert mind._first == 0
    for i in range(8):
        assert [h["text"] for h in mind.memory.recall(i, 1, now())] == [f"cedar flute {i}"]


def test_three_days_checked_and_replayed_with_server_off():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            kind = body["response_format"]["json_schema"]["name"]
            out = {"plan": {"plan": [{"activity": "work", "start_h": 8, "end_h": 14},
                                     {"activity": "home", "start_h": 14, "end_h": 21}]},
                   "deliberate": {"action": "wait", "target": None, "reason": "rest", "goal": "", "then": []},
                   "reflect": {"core": [], "summary": "A day."}}[kind]
            data = json.dumps(completion(64, json.dumps(out))).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            mind = FastWeightLLMMind(f"http://127.0.0.1:{server.server_port}", "fake", retries=0)
            sim = Sim(5, 6, mind)
            checker = Checker(sim)
            for _ in range(3 * TICKS_PER_DAY):
                assert not checker.step([])
            sim.finish()
        finally:
            server.shutdown()
            thread.join()
    metrics = [e.mind["sampling"]["fastweight"] for e in sim.events if e.origin == "mind"]
    assert len(metrics) == len(mind.calls) and all(m["cached_tokens"] == 64 for m in metrics)
    assert any(m["recall_k"] for m in metrics)
    assert replay(sim.events).state_hash() == sim.state_hash()
