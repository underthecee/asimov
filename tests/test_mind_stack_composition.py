"""Exercise the live preset through genesis, with a headless player and no model server."""
import pytest

from asiimov import live
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, cause_violations, typed_violations, wants_violations
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY as DAY, WORKPLACE
from test_contracts import promise
from test_living import say


def stack(tmp_path, monkeypatch, seed, *flags):
    worlds = []

    async def capture(runner, *args, **kwargs):
        worlds.append(runner.sim)

    monkeypatch.setattr(live, "serve", capture)
    live.main(["--out", str(tmp_path / "world"), "--seed", str(seed), "--agents", "25", "--sandbox",
               "--living", "--living-triggers", "wants", "--living-aim-on", "--contracts-cause",
               "--memory-today", *flags])
    sim, = worlds
    s = sim.state["stakes"]
    assert s["living"]["triggers"] == "wants" and s["living"]["aim_on"] == s["living"]["aim_comes"] == 1
    assert s["contracts"]["cause"] == s["memory"]["today"] == 1
    return sim


def check_replay(sim, tmp_path):
    sim.finish()
    assert wants_violations(sim) == []
    assert cause_violations(sim.events) == []
    assert typed_violations(sim) == []
    path, copy = tmp_path / "original.jsonl", tmp_path / "replayed.jsonl"
    write_jsonl(sim.events, path)
    back = replay(list(read_jsonl(path)))
    write_jsonl(back.events, copy)
    assert path.read_bytes() == copy.read_bytes()
    assert sim.state_hash() == back.state_hash()


def meet(sim, check):
    while sim.state["tick"] < 57:
        assert check.step() == []
    agents = sim.state["agents"]
    # less than the 9 food its line will offer, a unit's harvest too: no rule sells a held farmer's (Engine 157, P1-4)
    me, other = next((a, b) for a in agents for b in agents
                     if a is not b and a["role"] in WORKPLACE and b["role"] in WORKPLACE
                     and not a["asleep"] and not b["asleep"] and a["place"] and a["place"] == b["place"]
                     and a["inv"]["coin"] >= 4
                     and a["inv"]["food"] + (sim._food_yield(a) if a["role"] == "farmer" else 0) < 9)
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    return me, other


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_stack(seed, tmp_path, monkeypatch):
    sim = stack(tmp_path, monkeypatch, seed)
    exercise_stack(sim, tmp_path)


def exercise_stack(sim, tmp_path):
    check = Checker(sim)
    me, t = meet(sim, check)
    script = {58: say(t, "Here, take 1 coin"), 60: promise(t, mine={"coin": 2}, due=72),
              62: say(t, "Here, take 1 coin"), 64: say(t, "Here, take 9 food"),
              66: dict(say(t, "Can you spare some food?"), move="asks_food"),
              69: say(t, "I remember our deal."), 72: say(t, "Give me a moment."),
              74: {"kind": "act", "action": "settle", "target": t["id"]}}
    while sim.state["tick"] < 3 * DAY:
        act = script.get(sim.state["tick"])
        assert check.step([act] if act else []) == []
    events = sim.events
    pair = [e for e in events if e.actor == me["id"] and e.data.get("to") == t["id"]]
    assert {"gave", "paid", "no food to give", "made good"} <= {e.data["why"] for e in pair if e.kind == "receipt"}
    mend, = [e for e in pair if e.kind == "mended"]
    breach = events[mend.data["breach"]]
    assert breach.kind == "breach" and events[breach.data["contract"]].kind == "contract"
    lines = [e.id for e in events if e.actor == me["id"] and e.kind in ("said", "offered")]
    answers = [e for e in events if e.kind == "mind_answer" and e.actor == t["id"]]
    assert len(lines) == 7 and [e.parents[0] for e in answers] == lines
    assert any(e.data.get("deal", {}).get("move") == "asks_food" for e in answers)
    assert any(e.kind == "resolved" and e.data["cause"] == "chose" for e in events)
    assert any(e.kind == "life" and "on" in e.data.get("aim", {}) for e in events)
    check_replay(sim, tmp_path)
