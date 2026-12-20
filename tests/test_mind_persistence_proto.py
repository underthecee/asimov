"""Script the answer fields, never the ledger or the villagers' private state."""
import json

import pytest

from asiimov.invariants import Checker, feel_violations, wants_violations
from asiimov.llm import schema_for
from asiimov.minds import MindReply, StubMind
from asiimov.sim import Sim
from asiimov.sim_living import living_check, living_stake
from test_contracts import promise
from test_living import say
from test_mind_stack_composition import DAY, check_replay, exercise_stack, meet, stack
from test_world import log_digest_as

FLAG = "--living-persistence"


class Dialogue(StubMind):
    def __init__(self, who, answers):
        self.who, self.answers, self.calls = who, answers, []

    def decide(self, req):
        if req.agent_id != self.who or req.kind not in ("answer", "turn"):
            return super().decide(req)
        self.calls.append(req)
        if req.kind == "answer":
            out = {**json.loads(super().decide(req).raw_output), "next": "stay", **self.answers.get(req.tick, {})}
        else:
            out = {"action": "wait", "aim": "", "aim_who": "nobody"}
        return MindReply(json.dumps(out), "script", {}, "stop")


def play(sim, check, until, acts):
    while sim.state["tick"] < until:
        act = acts.get(sim.state["tick"])
        assert check.step([act] if act else []) == []


def edits(sim, t):
    return [e for e in sim.events if e.kind == "life" and e.actor == t["id"]
            and ("aim" in e.data or "aim_end" in e.data) and sim.events[e.parents[0]].kind == "mind_answer"]


@pytest.mark.parametrize("close, reason", [("done", "done"), ("drop: already spoken", "dropped")])
def test_answer_changes_its_speaker_aim_and_the_next_turn_acts_on_it(tmp_path, monkeypatch, close, reason):
    sim = stack(tmp_path, monkeypatch, 1, FLAG)
    check = Checker(sim)
    me, t = meet(sim, check)
    sim.mind = mind = Dialogue(t["id"], {59: {"aim": "bring herbs", "aim_who": "nobody"},
                                        61: {"aim": "bring  tea"}, 63: {"aim": []}, 201: {"aim": close}})
    play(sim, check, 200, {58: say(t), 60: say(t, "How about tea?"), 62: say(t)})
    first, changed, second = edits(sim, t)
    assert first.data["aim"]["who"] == me["id"]
    assert changed.data["aim_end"] == {"who": me["id"], "why": "changed", "set": first.id}
    assert changed.parents == second.parents
    answers = [r for r in mind.calls if r.kind == "answer"]
    assert "bring herbs" in answers[1].prompt and "bring tea" in answers[2].prompt
    props = schema_for(answers[0])["properties"]
    assert "aim" in props and "aim_on" not in props and "aim_who" not in props
    turn = next(r for r in mind.calls if r.kind == "turn")
    assert f"- {me['name']}: bring tea (set " in turn.prompt
    assert any(e.kind == "trigger" and e.data["when"] == "aim" and e.parents == [second.id] for e in sim.events)
    play(sim, check, 203, {200: say(t, "Did we finish?")})
    end = edits(sim, t)[-1].data["aim_end"]
    assert end["set"] == second.id and end["why"] == reason
    assert end.get("words") == ("already spoken" if reason == "dropped" else None)
    assert all(x["who"] != me["id"] for x in t["life"]["aims"])
    check_replay(sim, tmp_path)
    with monkeypatch.context() as patch:
        patch.setitem(first.data["aim"], "who", 2)
        assert any(f"event {first.id}:" in row for row in wants_violations(sim))
    # An answer by the right actor cannot invent different words or write about someone else.
    monkeypatch.setitem(sim.events[first.parents[0]].mind, "raw_output", '{"aim":"invented"}')
    assert any(f"event {first.id}:" in row for row in wants_violations(sim))


def test_debt_bound_answer_survives_part_payment_and_breach_until_mended(tmp_path, monkeypatch):
    sim = stack(tmp_path, monkeypatch, 1, FLAG)
    check = Checker(sim)
    me, t = meet(sim, check)
    side = f"what {me['name']} owes me"
    sim.mind = mind = Dialogue(t["id"], {61: {"aim": "collect coin", "aim_on": side}})
    play(sim, check, 74, {58: promise(t, mine={"coin": 2}, due=72), 60: say(t), 62: say(t, "Here, take 1 coin"),
                          68: say(t), 72: say(t)})
    req = next(r for r in mind.calls if r.tick == 61)
    assert schema_for(req)["properties"]["aim_on"]["enum"] == [side, "none"]
    assert "aim" not in schema_for(req)["required"] and "aim_on" not in schema_for(req)["required"]
    assert f'"aim_on":"{side}|none"' in req.prompt
    assert any(e.kind == "breach" and e.actor == me["id"] for e in sim.events)
    aim, = edits(sim, t)
    assert aim.data["aim"]["on"] == "theirs" and any(x["event"] == aim.id for x in t["life"]["aims"])
    assert check.step([{"kind": "act", "action": "settle", "target": t["id"]}]) == []
    end, = [e for e in sim.events if e.data.get("aim_end", {}).get("set") == aim.id]
    assert end.data["aim_end"]["why"] == "settled" and sim.events[end.parents[0]].kind == "mended"
    assert not any(x["event"] == aim.id for x in t["life"]["aims"])
    check_replay(sim, tmp_path)


def test_history_survives_sleep_midnight_and_snapshot(tmp_path, monkeypatch):
    sim = stack(tmp_path, monkeypatch, 1, FLAG)
    check = Checker(sim)
    me, t = meet(sim, check)
    sim.mind = Dialogue(t["id"], {})
    acts = {tick: say(t, "Here, take 1 coin") for tick in (58, 60, 62)}
    acts.update({64: say(t, "Here, take 9 food"), 66: promise(t, mine={"coin": 2}, due=72),
                 68: say(t, "Here, take 1 coin"), 72: say(t),
                 74: {"kind": "act", "action": "settle", "target": t["id"]}})
    play(sim, check, DAY + 45, acts)
    assert any(e.kind == "sleep" and e.actor == t["id"] for e in sim.events)
    block = sim._feel_block(t, me["id"])
    assert f"Lifetime from {me['name']} to you — gifts 3, loans 0, promises broken 1, made good 1." in block
    # Only one coin was still due at noon. The other coin had already moved.
    assert "did not hand you the remaining 1 coin" in block
    assert "handed you the remaining 1 coin" in block
    assert block.count("(yesterday)") == 4 and block.count("gave you 1 coin") == 2
    assert [x[1] for x in t["life"]["causes"][str(me["id"])]] == ["gift", "gift", "let_down", "repaid"]
    assert feel_violations(sim) == []
    loan = next(e for e in sim.events if e.kind == "plea" and e.data["yes"] and e.data["rule"] == "lend")
    borrower, lender = sim.state["agents"][loan.actor], sim.state["agents"][loan.data["to"]]
    assert f"Lifetime from {lender['name']} to you — gifts 0, loans 1" in sim._feel_block(borrower, lender["id"])
    restored = Sim.restore(sim.snapshot(), sim.events, sim.mind)
    assert restored._feel_block(restored.state["agents"][t["id"]], me["id"]) == block
    play(sim, check, 203, {200: say(t, "Remember yesterday?")})
    assert any(r.kind == "answer" and r.tick > DAY and "gifts 3" in r.prompt for r in sim.mind.calls)
    play(sim, check, 2 * DAY, {})
    assert sim._feel_block(t, me["id"]).count("(2 days ago)") == 4
    check_replay(sim, tmp_path)


def test_key_off_matches_core_queue_bytes(tmp_path, monkeypatch, before_139):
    sim = stack(tmp_path, monkeypatch, 1)
    assert "persistence" not in sim._life()
    exercise_stack(sim, tmp_path)
    # Engine 135: even without persistence, a promise interrupts discretionary activity at tick 54.
    digest = log_digest_as((tmp_path / "original.jsonl").read_bytes(), "135")
    if before_139:
        assert digest == "0bc77ffed8e38b816e398d2de1adddcc12407d6f5ed69c2a67770bd509e8437c"
    else:  # Engine 158: its prompts re-roll the stub's replies (157's, as no_engine_158 gives: bf1bab0f...)
        assert digest == "9b983b9ae76cf348fe9dfffbea9fbdc545dd7d30ed40df74e76d38685d462478"


def test_persistence_needs_wants_but_not_ledger_sides():
    cfg = living_stake({}, 1, triggers="wants", persistence=True)
    assert cfg["persistence"] == 1 and "aim_on" not in cfg and living_check(cfg) is None
    assert living_check({**cfg, "persistence": 2})
    assert living_check({**living_stake({}, 1), "persistence": 1})


def test_answer_can_name_a_booked_meeting_and_ends_when_it_is_over(tmp_path, monkeypatch):
    from test_plans import Plans
    sim = stack(tmp_path, monkeypatch, 1, FLAG)
    check = Checker(sim)
    me, t = meet(sim, check)
    sim.mind = Plans()
    play(sim, check, 62, {58: say(t, sim.mind.line)})
    assert sim._side_open(t["id"], me["id"], "come_mine")
    side = f"my promise to come to {me['name']}"
    sim.mind = Dialogue(t["id"], {63: {"aim": "meet in the woods", "aim_on": side}})
    play(sim, check, DAY, {62: say(t, "Remember our meeting?")})
    aim, = edits(sim, t)
    assert aim.data["aim"]["on"] == "come_mine"
    end, = [e for e in sim.events if e.data.get("aim_end", {}).get("set") == aim.id]
    assert end.data["aim_end"]["why"] == "settled" and sim.events[end.parents[0]].kind in ("breach", "kept")
    check_replay(sim, tmp_path)
