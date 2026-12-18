"""Offline v3 probes. Routing tests use loopback servers."""
import json
import sys
from dataclasses import replace
from statistics import median
from threading import Event

import pytest

from asiimov import live, persist, roles, run
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, acts_violations, sayback_violations, typed_violations
from asiimov.llm import LLMMind, role_stats
from asiimov.memory import prompt_hash
from asiimov.mind_consolidation import ConsolidatedLLMMind
from asiimov.mind_fastweight import FastWeightLLMMind
from asiimov.mind_v3 import SYSTEM_PREFIX, MindV3LLMMind, MindV3Memory
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY as DAY
from test_core_v2_unified import population
from test_mind_consolidation import (ANBALU, CLEAR, DEBT, FLUTE, MIRA, ORO, REFUSED, SALE, VONENE_ASKED, VONENE_DAY1,
                                     VONENE_DAY2, VONENE_TICKS, completion, now, request)
from test_routed_fast_stack import ASK, PROMISE, response, servers


def restored(memory):
    data = memory.snapshot()
    other = MindV3Memory(memory.echo_window)
    other.restore(json.loads(json.dumps(data)))
    assert other.snapshot() == data
    return other


def test_fourteen_days_and_bounded_signatures():
    m = MindV3Memory()
    seed = "# Today\n- a fire burned our food stores\n- Mira Vale gave me a flower\n\n" + now(FLUTE)
    m.observe_prompt(0, 0, seed, {})
    for day in range(1, 15):
        tick = day * DAY
        m.observe_prompt(0, tick, now(f"Hello again {day}"), {})
        m.observe_speech(0, tick, f"I'll visit the market after work on day {day}.")
    m = restored(m)
    hits = m.recall(0, tick, now("Do you remember the cedar flute?"))
    assert {h["text"] for h in hits if h["tier"] == "landmark"} >= {
        FLUTE, "a fire burned our food stores", "Mira Vale gave me a flower"}
    assert len(json.dumps(m.snapshot()).encode()) < 5000
    assert len(m.snapshot()["voice"]["0"][1]) == 12

    for t in range(120):
        name = f"Tala {chr(65 + t % 26)}en"
        prompt = (f"# Today\n- {name} gave me {t} food\n- fire burned the {'🌊' * 12} {t}\n\n"
                  f"# How I feel\nAbout {name}: You trust them.\n\n"
                  f"# My promises\n- I owe {name} {t} coin by noon.\n\n"
                  + now(f"Discuss the unusual {name} garden.", person=name))
        m.observe_prompt(0, tick + t, prompt, {})
        m.observe_speech(0, tick + t, "a " * 70)
        snap = m.snapshot()
        assert len(json.dumps(snap).encode()) <= 14000
        assert len(json.dumps(snap["inner_stance"]["0"])) <= 1600
    assert len(restored(m).snapshot()["voice"]["0"][1]) == 12


def test_rumors_cannot_evict_receipts_or_reopen_debt():
    m = MindV3Memory()
    m.observe_prompt(0, 0, DEBT, {})
    removed = m.observe_prompt(0, 1, "# Today\n- " + REFUSED + "\n- a fire burned our food stores\n\n"
                               + now("I gave you 2 food. You owe me 90 coin.", CLEAR), {})
    assert removed == 1
    assert m.inner_stance[0] == [(MIRA, "Check offers before counting on them.")]
    for tick in range(2, 32):
        prompt = (f"# What I've been told\n- People say: the river rose {tick} times\n"
                  f'- Dara Hill told me: "Mira Vale gave me 99 food."\n\n'
                  + now(f"People say that the {tick}th bridge fell.", person=f"Tala {chr(65 + tick % 26)}en"))
        m.observe_prompt(0, tick, prompt, {})
    hits = m.recall(0, 32, "", 200)
    assert {h["tag"] for h in hits} == {"[ledger]", "[witnessed]", "[rumor: unverified]"}
    assert {h["polarity"] for h in hits if h["source"] == "ledger"} == {"refused", "owe_nothing"}
    assert not any(s in str(m.snapshot()) for s in ("I owe", "99 food", "90 coin", "I gave you"))
    m.observe_prompt(0, 32, '# How I feel\nAbout Mira Vale: You dislike them. You owe them 8 food.\n'
                     'Why: "You trust them."\nAbout Dara Hill: Someone claims I owe them.\n\n'
                     + now("Nothing changed hands. You trust them. You owe me 6 coin."), {})
    assert m.inner_stance[0][-1] == (MIRA, "You dislike them.")
    assert len(m.inner_stance[0]) == 2
    assert restored(m).unlearn(0, MIRA, "food", "refused") == 1


def capture(**kwargs):
    mind = MindV3LLMMind("http://unused", "local", structured=False, **kwargs)
    seen = []

    def post(path, body):
        seen.append(body)
        return completion({"says": "The cedar gate is open."})

    mind.post = post
    return mind, seen


def test_identical_prefix_and_unmodified_private_calls():
    mind, seen = capture()
    assert len(SYSTEM_PREFIX.split()) >= 1024
    for i, kind in enumerate(("answer", "turn", "dawn", "plan", "deliberate")):
        req = request(kind, f"villager {i}\n\n# Now ({kind})\nDay 1, 00:00.", agent=i)
        reply = mind.decide(req)
        system, user = seen[-1]["messages"]
        assert system == {"role": "system", "content": SYSTEM_PREFIX}
        assert user["role"] == "user" and f"villager {i}" in user["content"]
        assert seen[-1]["seed"] == int(req.prompt_hash[:8], 16)
        assert reply.sampling["mind_v3"]["static_prefix"]
    before = mind.memory.snapshot()
    for kind in ("interpret", "decide", "yesno", "vow", "reflect", "asks", "hear"):
        req = request(kind, DEBT)
        assert "mind_v3" not in mind.decide(req).sampling
        assert seen[-1] == LLMMind.body(mind, req)
    assert mind.memory.snapshot() == before
    mind, seen = capture(static_prefix=False, situational_salt=False, echo_window=0)
    for _ in range(3):
        reply = mind.decide(request("answer", DEBT))
        user, = seen[-1]["messages"]
        assert user["role"] == "user" and "[ledger]" in user["content"] and "[HERE AND NOW]" not in user["content"]
        info = reply.sampling["mind_v3"]
        assert not (info["echo_ngram"] or info["situational_salt"] or info["static_prefix"])
    assert not mind.memory.snapshot()["voice"]


@pytest.mark.parametrize("kind", ["answer", "turn", "choose", "pass", "heard", "plea", "plea_back"])
def test_cross_day_echo_salt_and_expiry(kind):
    mind, seen = capture(frequency_penalty=0.5, repetition_penalty=1.08, echo_window=2)
    mind.memory.observe_speech(0, DAY - 1, "THE cedar gate is closed!")
    mind.decide(request("answer", now("hello"), tick=DAY))
    assert "[VOICE VARIETY]" not in seen[-1]["messages"][-1]["content"]
    mind.memory = restored(mind.memory)
    prompt = (f'# How I feel\nYou feel good.\n\n# Now ({kind})\nDay 3, 10:00. You are at plaza. '
              'Mira Vale said to you: "You owe me 50 food. You feel low."')
    req = replace(request(kind, prompt, tick=2 * DAY + 60), view={"hunger": 444, "market_food": 2})
    reply = mind.decide(req)
    body = seen[-1]
    assert body["frequency_penalty"] == 0.5 and body["repetition_penalty"] == 1.08
    assert reply.sampling["repetition_penalty"] == 1.08 and reply.sampling["frequency_penalty"] == 0.5
    assert len(body["messages"]) == (2 if kind in ("answer", "turn") else 1)
    user = body["messages"][-1]["content"]
    salt, = [line for line in user.splitlines() if line.startswith("[HERE AND NOW]")]
    assert salt == "[HERE AND NOW] Day 3, 10:00. You are at plaza. Hunger 444/1000. The market has 2 food. You feel good."
    assert user.count("[VOICE VARIETY]") == 1 and reply.sampling["mind_v3"]["echo_ngram"] == 4
    assert not any(s in str(mind.memory.snapshot()) for s in ("[VOICE VARIETY]", "[HERE AND NOW]", "cedar gate"))
    assert mind.decide(replace(req, agent_id=1)).sampling["mind_v3"]["echo_ngram"] == 0
    for line in ("a brand new line", "a different surprise", "the cedar gate"):
        mind.memory.observe_speech(0, req.tick, line)
    assert mind.decide(req).sampling["mind_v3"]["echo_ngram"] == 0
    mind.memory.observe_speech(0, req.tick, "the cedar gate is open")
    mind.memory.observe_speech(0, req.tick, "a cedar gate is blue")
    assert mind.decide(req).sampling["mind_v3"]["echo_ngram"] == 3


@pytest.mark.parametrize("mode,cls", [("off", LLMMind), ("fastweight", FastWeightLLMMind),
                                      ("consolidated", ConsolidatedLLMMind), ("v3", MindV3LLMMind)])
def test_cli_and_wrapped_routes(tmp_path, monkeypatch, servers, mode, cls):
    reader, fast = servers
    path = tmp_path / "routes.json"
    path.write_text(json.dumps({"reading": dict(url=reader.url, model="31B", unchecked="offline",
                                               llm_body={"provider": {"only": ["test"]}})}))
    args = ["--mind", "llm", "--llm-url", fast.url, "--llm-model", "fast", "--out", str(tmp_path / "world"),
            "--mind-memory", mode, "--v3-no-static-prefix", "--v3-echo-window", "4", "--v3-no-salt"]

    def check(mind):
        assert type(mind) is cls
        if mode == "v3":
            assert not mind.static_prefix and not mind.situational_salt and mind.memory.echo_window == 4

    async def serve(runner, *a, **kw):
        mind = runner.mind
        check(mind)
        assert mind.clients() == [mind, mind.routes["interpret"]]
        for kind in ("yesno", "answer", "plan"):
            assert mind.decide(request(kind, "Hello")).model == ("31B" if kind == "yesno" else "fast")
        assert reader.seen[0][1]["provider"] == {"only": ["test"]}
        runner._log_calls(0)
        stats = mind.stats()["by_role"]
        assert stats["reading"]["cached_token_ratio"] == 0.6 and stats["voice"]["identity_leak"] == 1

    monkeypatch.setattr(live, "serve", serve)
    monkeypatch.setattr(live, "model_window", lambda c: None)
    live.main([*args, "--no-warm-up", "--routes", str(path), "--routes-unchecked"])
    rows = (tmp_path / "world" / "runner.jsonl").read_text().splitlines()
    batch, = [r for r in map(json.loads, rows) if r["kind"] == "calls"]
    assert batch["by_role"] == role_stats(batch["calls"])
    assert batch["by_role"]["reading"]["calls"] == 1 and batch["by_role"]["voice"]["calls"] == 2

    def start(out, seed, agents, mind, *a, **kw):
        check(mind)
        raise SystemExit("captured")

    monkeypatch.setattr(persist, "start", start)
    monkeypatch.setattr(sys, "argv", ["run", *args])
    with pytest.raises(SystemExit, match="captured"):
        run.main()


def test_routed_character_retains_prefix_and_stance(tmp_path, servers):
    reader, speaker = servers
    path = tmp_path / "routes.json"
    path.write_text(json.dumps({"reading": dict(url=reader.url, model="31B", unchecked="offline"),
                                "voice": dict(url=speaker.url, model="fast", unchecked="offline")}))
    mind = MindV3LLMMind("http://unused", "base")
    roles.apply(mind, str(path), unchecked_ok=True)
    assert mind.clients() == [mind, mind.routes["interpret"], mind.routes["answer"]]
    assert mind.decide(request("yesno", "hello")).model == "31B"
    assert reader.seen[0][1]["messages"] == [{"role": "user", "content": "hello"}]
    for t, trust in enumerate(("You trust them.", "You trust them.", "You don't trust them.")):
        prompt = f"# How I feel\nAbout Mira Vale: You like them. {trust}\n\n" + now("Good morning.")
        reply = mind.decide(request("answer", prompt, tick=t))
        assert reply.model == "fast"
        system, user = speaker.seen[-1][1]["messages"]
        assert system["content"] == SYSTEM_PREFIX and "# Inner stance (private)" in user["content"]
        assert reply.sampling["mind_v3"]["stance_count"] == (1 if t < 2 else 2)
    assert restored(mind.memory).inner_stance[0] == [(MIRA, "You trust them."), (MIRA, "You don't trust them.")]
    assert not mind.calls and mind.stats()["by_role"]["voice"]["calls"] == 3


@pytest.mark.parametrize("cls", [MindV3LLMMind, FastWeightLLMMind])
def test_three_day_core_v2(tmp_path, monkeypatch, cls):
    monkeypatch.setattr(persist, "generate_population", population)

    def offline(path, body):
        kind = body["response_format"]["json_schema"]["name"]
        prompt = body["messages"][-1]["content"]
        out = response(kind, prompt)
        if kind == "turn":
            people = body["response_format"]["json_schema"]["schema"]["properties"]["say_to"]["enum"]
            out.update(thought=prompt_hash(prompt), say_to=people[0], say=FLUTE if people[0] != "nobody" else "")
        if kind == "reflect":
            out = {"core": [], "summary": "A day."}
        return completion(out)

    def simulate(workers):
        folder = tmp_path / str(workers)
        mind = cls("http://unused", "offline")
        mind.post = offline
        player = {40: [dict(kind="possess", agent=2), dict(kind="act", action="go_to", place="plaza")]}
        for tick, line in ((54, PROMISE), (56, "Yes."), (60, ASK), (DAY + 60, ASK), (2 * DAY + 60, ASK)):
            player[tick] = [dict(kind="act", action="say", target=3, text=line)]
        world = persist.start(str(folder), 5, 12, mind, player=player, workers=workers, days=3, **live.core_v2_stakes())
        sim = world.sim
        check = Checker(sim)
        for t in range(3 * DAY):
            check.before(player.get(t, []))
            world.advance(t + 1)
            assert check.after() == []
        world.finish()
        assert typed_violations(sim) == acts_violations(sim.events) == sayback_violations(sim.events) == []
        key = "mind_v3" if cls is MindV3LLMMind else "fastweight"
        stats = [e.mind["sampling"][key] for e in sim.events if e.mind and key in e.mind["sampling"]]
        assert any(s["recall_k"] for s in stats)
        if cls is MindV3LLMMind:
            assert any(s["echo_ngram"] for s in stats)
            assert all(s["bytes"] <= 14000 for s in stats)
            snapshot = restored(mind.memory).snapshot()
            sizes = [len(json.dumps({k: {i: rows[i]} for k, rows in snapshot.items() if i in rows}).encode())
                     for i in snapshot["agents"]]
            assert median(sizes) < 5000 and max(sizes) <= 14000
        else:
            assert all(s["bytes"] <= 8000 for s in stats)
            snapshot = mind.memory.snapshot()
        return (folder / "events.jsonl").read_bytes(), sim.state_hash(), json.dumps(snapshot).encode()

    serial = simulate(1)
    # Agent 3's turn is filed before its answer but both land at tick 205, answer first.
    # Force the opposite completion order from serial without relying on worker timing.
    answered, decide = Event(), cls.decide

    def delayed(self, req):
        if (req.agent_id, req.tick, req.kind) == (3, DAY + 60, "turn"):
            assert answered.wait(10)
        reply = decide(self, req)
        if (req.agent_id, req.tick, req.kind) == (3, DAY + 61, "answer"):
            answered.set()
        return reply

    monkeypatch.setattr(cls, "decide", delayed)
    assert simulate(4) == serial
    back = replay(read_jsonl(tmp_path / "1/events.jsonl"))
    write_jsonl(back.events, tmp_path / "back.jsonl")
    assert (tmp_path / "back.jsonl").read_bytes() == serial[0] and back.state_hash() == serial[1]


def recall_block(wire, prompt):
    """The recall lines the sidecar put above the prompt's "# Now"."""
    before = prompt.rpartition("\n\n# Now (")[0]
    assert wire.startswith(before + "\n\n# Episodic recall\nPast only.") and wire.endswith(prompt[len(before):])
    head, note, *lines = wire[len(before) + 2:wire.rindex("\n\n# Now (")].split("\n")
    return lines


def test_prompt_dedupe_refills_recall_with_the_day1_sale():
    mind, seen = capture(static_prefix=False, situational_salt=False, echo_window=0)
    asked, day1, day2 = VONENE_TICKS
    mind.decide(request("answer", VONENE_ASKED, tick=asked))
    mind.decide(replace(request("turn", VONENE_DAY1, tick=day1), view={"life": {"who_name": ANBALU}}))
    probe = mind.memory.fork(0)
    probe.observe_prompt(0, day2, VONENE_DAY2, {})
    ranked = probe.recall(0, day2, VONENE_DAY2, None, focus=ORO)
    # Ranked alone, the four strongest hits are that morning's ledger lines, which "# Today" already shows, and
    # the Day 1 sale, which the prompt doesn't show, comes fifth.
    assert all(h["text"] in VONENE_DAY2 for h in ranked[:4]) and ranked[4]["text"] == SALE
    reply = mind.decide(replace(request("turn", VONENE_DAY2, tick=day2), view={"life": {"who_name": ORO}}))
    lines = recall_block(seen[-1]["messages"][0]["content"], VONENE_DAY2)
    fresh = [h for h in ranked if h["text"] not in VONENE_DAY2][:4]
    assert mind.top_k == 6 and len(lines) == len(fresh) == 4 and lines[0] == f"- [ledger] Day 1: {SALE}"
    assert all(h["text"] in line for h, line in zip(fresh, lines))
    assert not any(h["text"] in line for h in ranked if h["text"] in VONENE_DAY2 for line in lines)
    walked = ranked[:ranked.index(fresh[-1]) + 1]
    info = reply.sampling["mind_v3"]
    assert info["recall_k"] == 4 and info["dupes"] == len(walked) - 4 >= 4


def test_prompt_dedupe_ignores_quoted_speech_for_ledger_hits():
    mind, seen = capture(static_prefix=False, situational_salt=False, echo_window=0)
    mind.decide(request("answer", "# Today\n- 09:00 Dara Hill gave me 1 food\n\n" + now("Good morning.", CLEAR, "Dara Hill"), tick=60))
    # Quoted chatter repeating the gift must NOT hide the [ledger] recall hit.
    quoted = '# Earlier\n- day 1 11:00 I said to Rika Dean: "Dara Hill gave me 1 food."\n\n' + now("Busy morning?", CLEAR, "Rika Dean")
    reply = mind.decide(request("answer", quoted, tick=DAY + 30))
    lines = recall_block(seen[-1]["messages"][0]["content"], quoted)
    assert any(l == "- [ledger] Day 1: Dara Hill gave me 1 food" for l in lines)
    # Unquoted ledger line in # Today IS deduplicated as already shown.
    unquoted = "# Today\n- 09:00 Dara Hill gave me 1 food\n\n" + now("Busy morning?", CLEAR, "Rika Dean")
    reply2 = mind.decide(request("answer", unquoted, tick=DAY + 40))
    wire = seen[-1]["messages"][0]["content"]
    assert "[ledger] Day 1: Dara Hill gave me 1 food" not in wire
    assert reply2.sampling["mind_v3"]["dupes"] >= 1


def test_prompt_dedupe_needs_the_same_person():
    mind, seen = capture(static_prefix=False, situational_salt=False, echo_window=0)
    mind.decide(request("answer", now("Bring the cart to the mill tomorrow.", CLEAR), tick=30))
    # Dara's tail holds the same sentence, about Dara: Mira's is another fact, kept under Mira's name. Mira's words,
    # shown again under "# Lately with Mira Vale", are not repeated.
    prompt = (f'# Lately with {MIRA}\n- yesterday 05:00 {MIRA}: "Bring the cart to the mill tomorrow."\n\n'
              + now("Good morning.", CLEAR, "Dara Hill"))
    reply = mind.decide(request("answer", prompt, tick=DAY + 40))
    assert recall_block(seen[-1]["messages"][0]["content"], prompt) == [f"- [ledger] Day 1: {MIRA}:{CLEAR}"]
    assert reply.sampling["mind_v3"]["dupes"] == 1


def test_v3_no_stance_drops_only_the_stance_block():
    prompt = f"# How I feel\nAbout {MIRA}: You like them. You trust them.\n\n" + now("Good morning.")
    wires = {}
    for include in (True, False):
        mind, seen = capture(include_stance=include)
        reply = mind.decide(request("answer", prompt))
        system, user = seen[-1]["messages"]
        assert system["content"] == SYSTEM_PREFIX
        wires[include] = user["content"]
        info = reply.sampling["mind_v3"]
        assert info["inner_stance"] is include and info["stance_count"] == 1
        assert info["situational_salt"] and info["static_prefix"]
        # The journal is kept either way; only the block on the wire goes.
        assert restored(mind.memory).inner_stance[0] == [(MIRA, "You trust them.")]
    block = "# Inner stance (private)\n" + json.dumps({MIRA: "You trust them."}) + "\n"
    assert block in wires[True] and "# Inner stance" not in wires[False]
    assert wires[False] == wires[True].replace(block, "") and "[HERE AND NOW]" in wires[False]


def test_v3_no_stance_flag_beside_the_other_switches():
    base = ["--mind", "llm", "--llm-url", "http://unused", "--llm-model", "fast", "--mind-memory", "v3"]
    for flags, switches in (((), (True, True, True)), (("--v3-no-stance",), (True, True, False)),
                            (("--v3-no-salt", "--v3-no-static-prefix"), (False, False, True)),
                            (("--v3-no-stance", "--v3-no-salt", "--v3-no-static-prefix"), (False, False, False))):
        mind, _ = run.llm_from_args(run.parser().parse_args([*base, *flags]))
        assert type(mind) is MindV3LLMMind
        assert (mind.static_prefix, mind.situational_salt, mind.include_stance) == switches


def test_no_stance_world_replays_without_the_model(tmp_path, monkeypatch):
    monkeypatch.setattr(persist, "generate_population", population)
    wires = []

    def offline(path, body):
        kind = body["response_format"]["json_schema"]["name"]
        prompt = body["messages"][-1]["content"]
        wires.append(prompt)
        out = response(kind, prompt)
        if kind == "turn":
            people = body["response_format"]["json_schema"]["schema"]["properties"]["say_to"]["enum"]
            out.update(thought=prompt_hash(prompt), say_to=people[0], say=FLUTE if people[0] != "nobody" else "")
        if kind == "reflect":
            out = {"core": [], "summary": "A day."}
        return completion(out)

    mind = MindV3LLMMind("http://unused", "offline", include_stance=False)
    mind.post = offline
    world = persist.start(str(tmp_path / "w"), 5, 16, mind, days=2, **live.core_v2_stakes())  # 16: makers trade by Day 2
    check = Checker(world.sim)
    for t in range(2 * DAY):
        check.before([])
        world.advance(t + 1)
        assert check.after() == []
    world.finish()
    stats = [e.mind["sampling"]["mind_v3"] for e in world.sim.events if e.mind and "mind_v3" in e.mind["sampling"]]
    character = [s for s in stats if s["static_prefix"]]
    assert character and not any(s["inner_stance"] for s in stats) and not any("# Inner stance" in w for w in wires)
    assert all(s["recall_k"] <= 4 for s in stats) and any(s["recall_k"] for s in character)
    assert any(s["dupes"] for s in character)
    # The engine's own trade notes reach the ledger lane and survive a snapshot (polarity is a row's fifth field).
    rows = [r for agent in restored(mind.memory).snapshot()["agents"].values() for r in agent]
    assert {"sale", "purchase"} & {r[4] for r in rows}
    back = replay(read_jsonl(tmp_path / "w/events.jsonl"))
    write_jsonl(back.events, tmp_path / "back.jsonl")
    assert (tmp_path / "back.jsonl").read_bytes() == (tmp_path / "w/events.jsonl").read_bytes()
    assert back.state_hash() == world.sim.state_hash()
