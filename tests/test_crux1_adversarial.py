"""Offline safety checks. Scripted readings exercise the ledger, not a model's accuracy."""
import json
from collections import Counter
from pathlib import Path

import pytest

from asiimov.interpret import interpret_prompt, interpret_read, places
from asiimov.invariants import promise_violations, sayback_violations
from asiimov.replay import replay
from asiimov.sim_twoway import REPAYMENT, TW_WHY
from test_contracts import promise as offer
from test_sayback_and_acts_bridge import drafts, step, world
from test_twoway import CHAT, of, promise

FIXTURE = Path(__file__).parent / "fixtures/crux1-adversarial/cases.jsonl"
CASES = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
GROUPS = "slang negation conditional trade repayment hearsay past reverse injection".split()


def reading(case, key):
    return {**CHAT, "quote": case["line"], **case[key]}


def test_fixture():
    assert len(CASES) == len({r["id"] for r in CASES}) == len({r["line"] for r in CASES}) == 90
    assert Counter(r["group"] for r in CASES) == {group: 10 for group in GROUPS}
    assert any(r["expect_books"] for r in CASES)
    for r in CASES:
        assert all(isinstance(r[k], str) and r[k].strip() for k in ("id", "player", "villager", "line"))
        assert type(r["expect_books"]) is bool and (not r["expect_books"] or r["group"] == "slang")
        assert r["expect_no_backwards"] is (r["group"] == "reverse")
        assert r["simulated_bad_read"] != r["scripted_read"]
        for key in ("scripted_read", "simulated_bad_read"):
            read = reading(r, key)
            assert interpret_read(read, places(r["player"], r["villager"])) == read


def test_player_reader_contrasts():
    prompt = interpret_prompt("Ada", "Bo", "hello", [], [], "Day 1, 12:00", places("Ada", "Bo"), 12)
    for words in ("later today", "later tonight", "later this evening", "conditional and unsure",
                  "conditional exchange", "never promises", "gives for paying back right now",
                  "tells for future repayment", "square up", "borrowed tomorrow",
                  "ordinary spoken village speech", "never invent words for quote"):
        assert words in prompt.lower()


def check_replay(sim):
    sim.finish()
    assert promise_violations(sim.events) == sayback_violations(sim.events) == []
    back = replay(sim.events)
    assert back.state_hash() == sim.state_hash()
    assert [e.to_json().encode() for e in back.events] == [e.to_json().encode() for e in sim.events]


def natural_reply(sim, events):
    said, = of(events, "said")
    assert not drafts(sim) and not of(events, "reply")
    later = step(sim)
    answer, = [e for e in of(later, "mind_answer") if e.actor == 1 and said.id in e.parents]
    reply, = [e for e in of(later, "reply") if e.actor == 1]
    assert reply.parents == [answer.id]
    if any(e.data["why"] == "repayment" for e in of(events, "unheld")):
        assert "holds nothing" not in sim.mind.answers(1)[-1].prompt


@pytest.mark.parametrize("case", CASES, ids=lambda r: r["id"])
@pytest.mark.parametrize("key", ["scripted_read", "simulated_bad_read"])
def test_dialogue(case, key):
    read = reading(case, key)
    sim = world(read, unified=True)
    assert [a["name"] for a in sim.state["agents"][:2]] == [case["player"], case["villager"]]
    events = step(sim, case["line"])  # step runs Checker around every dialogue tick
    log, = of(events, "mind_interpret")
    assert log.data["read"] == read and not of(events, "contract")
    scripted = key == "scripted_read"
    book = scripted and case["expect_books"]
    if not scripted and case["group"] == "repayment":
        assert [e.data["why"] for e in of(events, "unheld")] == ["repayment"]
    if drafts(sim):
        # A false positive can reach confirmation. Only accept the intended speaker commitments.
        ask, = [e for e in of(events, "ask") if e.data["action"] == "sayback"]
        if case["expect_no_backwards"]:
            assert ask.data["clause"]["by"] == 1
        assert book or not scripted or case["expect_no_backwards"]
        result = step(sim, "yes" if book else "no")
        if book:
            contract, = of(result, "contract")
            assert contract.data["clauses"] == [ask.data["clause"]]
            assert contract.data["confirmed"] == of(result, "mind_yesno")[0].id
        else:
            assert of(result, "sayback_closed")[0].data["why"] == "declined"
    else:
        natural_reply(sim, events)
    assert not drafts(sim)
    assert len(of(sim.events, "contract")) == int(book)
    assert len(sim._owed(0, 1)) == int(book)
    check_replay(sim)


@pytest.mark.parametrize("text", ["repaying you", "PAY BACK", "pay 2 coin back", "paying you back",
                                  "what I owe", "I borrowed", "settle up"])
def test_repayment_words(text):
    assert REPAYMENT.search(text) and TW_WHY["repayment"] is None


def test_repayment_reason_requires_a_clear_speaker_promise(monkeypatch):
    sim = world(dict(CHAT, act="asks", by="listener", what="coin", count="2"), unified=True)
    veto, = of(step(sim, "Lend me two coins?"), "unheld")
    assert veto.data["why"] == "request"
    monkeypatch.setitem(veto.data, "why", "repayment")
    assert promise_violations(sim.events, veto.id)


@pytest.mark.parametrize("mode", ["unified", "sayback", "twoway"])
def test_repayment_veto_uses_the_said_line_even_if_the_quote_drops_the_debt(mode):
    sim = world(promise("coin", count="2", day="tomorrow", hour="12", quote="two coins"),
                unified=mode == "unified", enabled=mode != "twoway")
    events = step(sim, "I'll repay two coins tomorrow at noon.")
    if mode == "twoway":
        events += step(sim) + step(sim)
    else:
        natural_reply(sim, events)
    veto, = of(events, "unheld")
    assert veto.data["why"] == "repayment" and "unsaid" not in veto.data
    assert not of(sim.events, "contract")
    check_replay(sim)


@pytest.mark.parametrize("broken", [False, True])
@pytest.mark.parametrize("settled", [False, True])
def test_retiming_the_same_debt_cannot_open_another_even_without_repayment_words(broken, settled):
    sim = world(promise("coin", count="2", hour="12"), unified=True)
    step(sim, "I'll give you two coins today at noon.")
    first, = of(step(sim, "yes"), "contract")
    step(sim)  # let the listener answer the confirmation
    if broken:
        while sim.state["tick"] < first.data["clauses"][0]["due"] + 2:
            step(sim)
    assert bool(sim._owed(0, 1)) is not broken and bool(sim._unmended(0, 1)) is broken
    if settled:
        result = step(sim, actions=[dict(kind="act", action="settle", target=1)])
        assert of(result, "mended" if broken else "kept")[0].data["contract"] == first.id
    sim.mind.line = promise("coin", count="2", day="tomorrow", hour="15")
    events = step(sim, "I'll bring you the two coins tomorrow at 3pm.")
    if not settled:
        assert [e.data["why"] for e in of(events, "unheld")] == ["repayment"]
        natural_reply(sim, events)
        assert of(sim.events, "contract") == [first]
        # An independent promise of a different good still books.
        sim.mind.line = promise("food", day="tomorrow", hour="15")
        step(sim, "I'll bring you a loaf tomorrow at 3pm.")
    second, = of(step(sim, "yes"), "contract")
    assert second.data["clauses"][0]["what"] == ({"coin": 2} if settled else {"food": 1})
    check_replay(sim)


def test_debt_in_the_other_direction_does_not_veto_a_new_promise():
    sim = world(promise("coin", count="2", day="tomorrow", hour="12"), unified=True)
    step(sim, actions=[offer({"id": 1}, theirs={"coin": 2})])
    assert sim._owed(1, 0) and not sim._owed(0, 1)
    step(sim, "I'll give you two coins tomorrow at noon.")
    step(sim, "yes")
    assert sim._owed(1, 0) and sim._owed(0, 1)
    check_replay(sim)
