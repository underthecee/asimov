"""A9. Closed outcomes, filing boundaries, restart and worker-order controls at zero model cost."""
import hashlib
import json
import sys
from collections import Counter
from dataclasses import replace
from threading import Event

import pytest
from hypothesis import given, strategies as st

from asiimov import live, memory, persist, records as r, run, sim, verbs
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, records_violations
from asiimov.llm import LLMMind
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim_base import TICKS_PER_DAY as DAY
from test_core_v2_unified import Script, population
from test_routed_fast_stack import ASK, PROMISE, response
from test_world import FIRE, GOLDEN, log_digest_as, run as plain_world, scripted_core


def row(i, tier=r.LEDGER, salience=24):
    return r.Record(i, i, "gift", 0, tier, salience, "by", None, {"food": 1}, "")


def test_constants_and_frozen_strength():
    assert (r.DAY, r.ASK_NOS, r.ASK_STEPS) == (DAY, sim.ASK_NOS, verbs.ASK_STEPS)
    # Generated once from _Trace.strength at tick 0. Keep independent of sidecar code.
    ages = (0, 1, 18, 72, 143, 144, 287, 288, 432, 576, 1152, 2304, 4608, 9216)
    grid = {
        0: (8, 8, 7, 4, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        20: (28, 28, 27, 24, 21, 19, 19, 18, 18, 17, 16, 15, 14, 13),
        24: (32, 32, 31, 28, 25, 23, 23, 22, 22, 21, 20, 19, 18, 17),
        28: (36, 36, 35, 32, 29, 27, 27, 26, 26, 25, 24, 23, 22, 21),
        32: (40, 40, 39, 36, 33, 31, 31, 30, 30, 29, 28, 27, 26, 25),
        40: (48, 48, 47, 44, 41, 39, 39, 38, 38, 37, 36, 35, 34, 33),
    }
    for salience, expected in grid.items():
        assert tuple(r.strength(row(0, salience=salience), age) for age in ages) == expected
    assert r.strength(row(DAY - 1), DAY) == 24


@given(st.integers(0, 100), st.integers(0, 64 * DAY))
def test_prune_reserves_latest_ordinary_row_and_keeps_strongest(n, now):
    rows = [row(i * 4 + tier, tier, 0 if i % 5 == 0 else 40) for i in range(n) for tier in r.CAPS]
    kept = r.prune(rows[::-1], now)
    assert r.prune(kept, now) == kept
    assert list(kept) == sorted(kept, key=lambda x: x.event)
    for tier, cap in r.CAPS.items():
        lane = [x for x in rows if x.tier == tier]
        if not lane:
            continue
        recent = [x for x in lane if not x.salience][-1]
        strongest = sorted((x for x in lane if x != recent), key=lambda x: (r.strength(x, now), x.tick), reverse=True)
        assert {x.event for x in kept if x.tier == tier} == {x.event for x in [recent, *strongest[:cap-1]]}


def test_speech_focus_and_voice():
    assert r.words("Straße — SEA_2!") == ("strasse", "sea", "2")
    assert r.echo(["Meet me HERE, today.", "meet ME here today!"]) == 4
    assert r.echo(["meet me here at dusk", "meet me here tomorrow"]) == 3
    assert r.echo(["meet me", "here now", "meet me here now"]) == 0
    assert r.echo(["meet me here"] + ["hello"] * 11 + ["meet me here"]) == 0
    told = replace(row(DAY - 1, r.TOLD, 20), kind="told")
    rumor = replace(row(DAY - 2, r.RUMOR, 0), kind="rumor")
    assert r.recall([told, rumor], DAY - 1, None) == ()
    assert r.recall([told, rumor], DAY, 0) == (rumor,)
    assert r.recall([told, rumor], DAY, None) == (told, rumor)
    distant = [replace(row(i), who=1) for i in range(9)]
    met = replace(row(10, r.WITNESSED, 0), kind="met")
    assert r.recall(distant + [met], 11, 0) == (met, *distant[8:3:-1])


def test_fold_table_and_drops_at_tick_open():
    state = {"agents": [{"name": x} for x in ("Ada", "Ben", "Cy")], "families": [{"members": [0, 1]}]}
    memory.init_records(state)
    events = []

    def emit(tick, kind, actor=0, parents=(), **data):
        events.append(r.Ev(len(events), tick, kind, actor, data, parents))
        return len(events) - 1

    def rows(owner):
        return [r.Record(*x) for x in state["agents"][owner]["records"]]

    old = emit(0, "said", text="a" * 220, **{"with": 1})
    booked = emit(0, "reply", 1, (old,), says="a promise", **{"with": 0})
    read = emit(0, "mind_interpret", parents=(booked,))
    ask = emit(0, "ask", parents=(read,))
    line = emit(0, "spoke", to=1, text="unheld")
    food = emit(0, "receipt", action="give_food", ok=True, food=3, to=1)
    partial = emit(0, "receipt", action="give_coin", ok=True, coin=1, to=1)
    coin = emit(0, "receipt", action="give_coin", ok=True, coin=6, to=1)
    emit(1, "contract", parties=[0, 1], parents=(ask,))
    emit(1, "unheld", to=1, line=line)
    kept = emit(1, "kept", to=1, contract=7, gives={"food": 3}, parents=(food,))
    mended = emit(1, "mended", to=1, contract=7, gives={"coin": 7}, parents=(coin,), payments=[partial])
    memory.fold_records(state, events, 1)
    assert state["records_upto"] == 8
    assert [x.salience for x in rows(1)] == [20, 0, 24, 24, 24]
    assert rows(1)[0].text == "a" * 200
    assert partial in [x.event for x in rows(0)] and partial in [x.event for x in rows(1)]
    assert [x.what for x in rows(0)[-3:]] == [{"food": 3}, {"coin": 1}, {"coin": 6}]
    assert state["agents"][0]["own_said"] == [line]
    partial_row = next(row for row in state["agents"][1]["records"] if row[0] == partial)
    memory.fold_records(state, events, 2)
    assert [x.kind for x in rows(0)] == ["kept", "mended"]
    assert partial not in [x.event for x in rows(0)] and partial not in [x.event for x in rows(1)]
    assert [x.event for x in rows(1)] == [old, kept, mended]  # depth four survives
    assert [x.side for x in rows(1)] == ["", "to", "to"]
    tampered = {**state, "tick": 3, "stakes": {"memory": {"records": 1}},
                "agents": [{"id": idx, **a} for idx, a in enumerate(state["agents"])]}
    tampered["agents"][1]["records"] = [state["agents"][1]["records"][0], partial_row, *state["agents"][1]["records"][1:]]
    assert any(f"retained gift {partial}" in err for err in records_violations(type("S", (), {"state": tampered, "events": events, "_window": 2})()))
    emit(2, "receipt", action="ask_food", ok=False, why="refused", to=1)
    for success in (True, False):
        emit(2, "receipt", action="steal", ok=success, noticed=True, victim=1, success=success)
    emit(2, "receipt", action="steal", ok=True, noticed=False, victim=1, success=True)
    emit(2, "fire", None, family=0)
    emit(2, "meet", place="market", **{"with": 1})
    emit(2, "voiced", to=1, turn="pass", claim=1, says="storm")
    emit(2, "voiced", to=1, turn="heard", says="rain")
    emit(2, "said_choose", to=1, says="wood")
    memory.fold_records(state, events, 3)
    assert not rows(2)
    assert [x.kind for x in rows(1)[3:]] == ["refused", "stolen", "stolen", "fire", "met", "rumor", "told", "told"]
    assert rows(0)[2].side == "to" and rows(1)[3].side == "by"
    text = memory.recall_section(rows(1), state["agents"])
    for phrase in ("Ada kept their word to you: you got 3 food.", "you turned Ada down: refused.",
                   "Ada stole 1 food from you.", "Ada tried to rob you.", "you met Ada at market.",
                   '[rumor: unverified] Day 1 00:20: Ada passed on: "storm"'):
        assert phrase in text
    for _ in range(14):
        emit(3, "spoke", to=1, text="Hello from the village")
    memory.fold_records(state, events, 4)
    a = state["agents"][0]
    assert len(a["own_said"]) == 12
    assert memory.recall_slot(a, state, events, "pass", {}) == memory.VOICE_VARIETY
    assert memory.recall_slot(a, state, events, "choose", {}) == ""


def test_records_off_is_a_name_only_change(before_139):
    world = plain_world(StubMind(), agents=20, days=2, seed=3, player=FIRE)
    assert "records_upto" not in world.state
    assert all("records" not in a and "own_said" not in a for a in world.state["agents"])
    assert not any(p.get("memory_records") for p in (live.SANDBOX, live.CORE_V2))
    log = "".join(e.to_json() + "\n" for e in world.events).encode()
    if before_139:
        assert log_digest_as(log, "136") == GOLDEN["136"]
    else:
        assert hashlib.sha256(log).hexdigest() == GOLDEN[sim.ENGINE_VERSION]


@pytest.mark.parametrize("entry", [live.main, run.main])
def test_cli_refusal(entry, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", "--out", str(tmp_path), "--memory-records", "--mind-memory", "v3"])
    with pytest.raises(SystemExit) as exc:
        entry()
    assert str(exc.value) == "--memory-records replaces --mind-memory: use --mind-memory off"


def test_crash_replay_checker_and_decide(tmp_path, monkeypatch):
    path = tmp_path / "on"
    world = scripted_core(path, monkeypatch, records=True)
    check = Checker(world.sim)
    for tick in range(3 * DAY):
        check.before(world.player.get(tick, []))
        world.advance(tick + 1)
        assert check.after() == []
    world.finish()
    assert not records_violations(world.sim)
    log = (path / "events.jsonl").read_bytes()
    off = scripted_core(tmp_path / "off", monkeypatch)
    off.advance(3 * DAY)
    off.finish()

    def private(w):
        return [q.prompt for q in w.sim.mind.requests if q.kind == "decide"]

    assert len(private(world)) == 2 and private(world) == private(off)
    assert any(memory.RECALL_HEAD in q.prompt for q in world.sim.mind.requests)
    other = tmp_path / "crash"
    crash = scripted_core(other, monkeypatch, records=True, crash=True, workers=4)
    crash.advance(DAY + 90)
    crash._snapshot()
    with pytest.raises(RuntimeError, match="interrupted confirmation"):
        crash.advance(DAY + 94)
    crash.log.close()
    resumed = persist.resume(str(other), Script(), workers=4)
    resumed.advance(3 * DAY)
    resumed.finish()
    assert (other / "events.jsonl").read_bytes() == log
    back = replay(read_jsonl(path / "events.jsonl"))
    write_jsonl(back.events, tmp_path / "back.jsonl")
    assert (tmp_path / "back.jsonl").read_bytes() == log
    assert resumed.sim.state_hash() == back.state_hash() == world.sim.state_hash()
    a = world.sim.state["agents"][2]
    a["own_said"] = [0]
    a["records"][0][4] = -1
    assert len(records_violations(world.sim)) == 2


def test_serial_and_parallel_llm_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(persist, "generate_population", population)
    seen = Counter()

    def offline(path, body):
        spec = body["response_format"]["json_schema"]
        kind, prompt = spec["name"], body["messages"][-1]["content"]
        if memory.RECALL_HEAD in prompt or memory.VOICE_VARIETY in prompt:
            seen[kind] += 1
        out = response(kind, prompt)
        if kind == "turn":
            person = spec["schema"]["properties"]["say_to"]["enum"][0]
            out.update(thought=memory.prompt_hash(prompt), say_to=person,
                       say="Bring your cedar flute to the autumn fair." if person != "nobody" else "")
        if kind == "reflect":
            out = {"core": [], "summary": "A day."}
        return {"choices": [{"message": {"content": json.dumps(out)}, "finish_reason": "stop"}]}

    def simulate(workers):
        folder = tmp_path / str(workers)
        mind = LLMMind("http://unused", "offline")
        mind.post = offline
        player = {40: [dict(kind="possess", agent=2), dict(kind="act", action="go_to", place="plaza")]}
        for tick, line in ((54, PROMISE), (56, "Yes."), (60, ASK), (DAY + 60, ASK), (2 * DAY + 60, ASK)):
            player[tick] = [dict(kind="act", action="say", target=3, text=line)]
        world = persist.start(str(folder), 5, 12, mind, player=player, workers=workers, days=3,
                              **live.core_v2_stakes(memory_records=True))
        world.advance(3 * DAY)
        world.finish()
        return (folder / "events.jsonl").read_bytes(), world.sim.state_hash()

    serial = simulate(1)
    assert seen["turn"] and seen["answer"] and not seen["decide"]
    answered, decide = Event(), LLMMind.decide

    def delayed(self, req):
        if (req.agent_id, req.tick, req.kind) == (3, DAY + 60, "turn"):
            assert answered.wait(10)
        reply = decide(self, req)
        if (req.agent_id, req.tick, req.kind) == (3, DAY + 61, "answer"):
            answered.set()
        return reply

    monkeypatch.setattr(LLMMind, "decide", delayed)
    assert simulate(4) == serial


def test_cli_live_and_batch_enable_records_and_refuse_retrofit(tmp_path, monkeypatch):
    from test_core_v2_unified import launch

    flags = ["--core-v2", "--memory-records"]
    world = launch(tmp_path / "live", monkeypatch, 1, "id", *flags)
    assert world.state["records_upto"] == 0
    assert world.state["stakes"]["memory"]["records"] == 1
    world.run(1)
    world.finish()
    write_jsonl(world.events, tmp_path / "live.jsonl")
    batch = tmp_path / "batch"
    monkeypatch.setattr(sys, "argv", ["run", *flags, "--agents", "25", "--days", "1", "--out", str(batch)])
    run.main()
    assert (tmp_path / "live.jsonl").read_bytes() == (batch / "events.jsonl").read_bytes()
    with pytest.raises(SystemExit, match="--memory-records replaces"):
        live.main(["--out", str(batch), "--mind-memory", "fastweight"])
    other = tmp_path / "existing"
    persist.start(str(other), 1, 12, StubMind()).finish()
    with pytest.raises(SystemExit, match="was started without --memory-records"):
        live.main(["--out", str(other), "--memory-records"])
