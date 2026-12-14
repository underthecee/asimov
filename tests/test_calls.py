"""The attempt owners and the pre-registry wire formats are independent checks on calls.py."""
import json
from dataclasses import asdict
from itertools import combinations_with_replacement, product
from pathlib import Path

import pytest

from asiimov import calls, claims, contracts, interpret, lint, sim, sim_choose, sim_deals, sim_living, sim_talk, sim_typed
from asiimov.events import canonical
from asiimov.invariants import Checker, slot_violations
from asiimov.minds import MindRequest, StubMind


def test_fixed_slots_match_their_owners_and_leave_room_for_offers():
    owners = {
        ("own", "minds.MindRequest.attempt"): MindRequest.attempt,
        ("retry", "sim.RETRY_ATTEMPT"): sim.RETRY_ATTEMPT,
        ("decide", "sim_talk.DECIDE_ATTEMPT"): sim_talk.DECIDE_ATTEMPT,
        ("pass", "claims.PASS_ATTEMPT"): claims.PASS_ATTEMPT,
        ("heard", "claims.HEARD_ATTEMPT"): claims.HEARD_ATTEMPT,
        ("vow", "contracts.VOW_ATTEMPT"): contracts.VOW_ATTEMPT,
        ("plea", "claims.PLEA_ATTEMPT"): claims.PLEA_ATTEMPT,
        ("plea_back", "claims.PLEA_BACK_ATTEMPT"): claims.PLEA_BACK_ATTEMPT,
        ("bring", "contracts.BRING_ATTEMPT"): contracts.BRING_ATTEMPT,
        ("choose", "sim_choose.CHOOSE_ATTEMPT"): sim_choose.CHOOSE_ATTEMPT,
        ("yesno", "sim_typed.YESNO_ATTEMPT"): sim_typed.YESNO_ATTEMPT,
        ("hands", "sim_typed.HANDS_ATTEMPT"): sim_typed.HANDS_ATTEMPT,
        ("dawn", "sim_living.ATTEMPT['dawn']"): sim_living.ATTEMPT["dawn"],
        ("turn", "sim_living.ATTEMPT['turn']"): sim_living.ATTEMPT["turn"],
        ("interpret", "interpret.INTERPRET_LINE"): interpret.INTERPRET_LINE,
        ("interpret reply", "interpret.INTERPRET_REPLY"): interpret.INTERPRET_REPLY,
        ("decide-b", "sim_talk.LINE_ATTEMPTS[1]"): sim_talk.LINE_ATTEMPTS[1],
    }
    assert sorted(owners.values()) == list(range(17))
    assert calls.SLOTS == {i: pair for pair, i in owners.items()}
    assert len({name for name, _ in calls.SLOTS.values()}) == len(calls.SLOTS) == 17
    assert sim_talk.LINE_ATTEMPTS == (sim_talk.DECIDE_ATTEMPT, 16)
    assert calls.OFFER_BASE == 17
    assert sim_deals.OFFER_ATTEMPTS == tuple(range(calls.OFFER_BASE, calls.OFFER_BASE + sim_deals.OFFERS_PER_DAY))
    assert set(calls.SLOTS).isdisjoint(sim_deals.OFFER_ATTEMPTS)


def test_calls_is_pure_sim_core():
    path = Path(calls.__file__)
    assert path.name in lint.SIM_CORE and path.name in lint.PURE
    assert lint.lint_source(path.read_text(), path.name) == []


LEGACY_DROP = {
    "inflight": ("owe", "hear", "buy"),
    "voicing": ("hear", "buy"),
    "interpreting": ("told", "owe", "hear", "buy"),
    "vowing": ("told", "owe", "hear", "buy"),
    "living_out": ("told", "owe", "hear", "buy"),
}


@pytest.mark.parametrize("queue", LEGACY_DROP)
def test_frozen_matches_legacy_bytes_and_field_order(queue):
    assert calls.QUEUES.keys() == LEGACY_DROP.keys()
    assert calls.QUEUES[queue] == (queue, LEGACY_DROP[queue])
    for told, owe, hear, buy in product((None, {}), (None, {}), (None, ""), (None, {})):
        req = MindRequest("plan", 2, 3, "p", "h", {"a": True}, told=told, owe=owe, hear=hear, buy=buy)
        fields = asdict(req)
        legacy = {k: v for k, v in fields.items() if k not in LEGACY_DROP[queue] or v is not None}
        got = calls.frozen(fields, queue)
        assert fields == asdict(req)
        assert json.dumps(got) == json.dumps(legacy)  # canonical sorts keys, hiding order changes
        assert canonical(got) == canonical(legacy)


def flight(tick=7, actor=2, attempt=3, due=9):
    req = MindRequest("pass", actor, tick, "p", "h", {}, attempt=attempt)
    return {"req": canonical(asdict(req)), "due": due}


@pytest.mark.parametrize("left,right", list(combinations_with_replacement(LEGACY_DROP, 2)))
def test_duplicate_slot_within_or_across_queues(left, right):
    state = {left: {"1": flight()}}
    state.setdefault(right, {})["2"] = flight(due=10)
    assert slot_violations(state) == [f"duplicate mind slot (7, 2, 3) in {left}[1] and {right}[2]"]


def test_slot_identity_uses_all_three_fields():
    state = {"vowing": {"1": flight(), "-1": flight(attempt=8)},
             "interpreting": {"2": flight(actor=3), "3": flight(tick=8)}}
    assert slot_violations(state) == []


def test_unreadable_request_does_not_hide_a_collision():
    state = {"interpreting": {"1": {"req": "{"}, "2": flight(), "3": flight()}}
    assert slot_violations(state) == ["invalid mind request in interpreting[1]",
                                      "duplicate mind slot (7, 2, 3) in interpreting[2] and interpreting[3]"]


def test_checker_reports_a_planted_collision():
    world = sim.Sim(1, 3, StubMind())
    checker = Checker(world)
    checker.before()
    world.step()
    world.state["inflight"] = {"2": flight(tick=0, due=2)}
    world.state["interpreting"] = {"4": flight(tick=0, due=2)}
    assert checker.after() == ["tick 0: duplicate mind slot (0, 2, 3) in inflight[2] and interpreting[4]"]
