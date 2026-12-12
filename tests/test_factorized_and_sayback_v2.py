"""Offline representation and prompt audit. A15 labels are fixtures, never model predictions."""
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from asiimov import acts
from asiimov.interpret import FIELDS, NO_PLACE, OFF_LIST, home, interpret_prompt, interpret_read, places
from asiimov.interpret_factorized import merge_factorized, read_factorized, stage1_schema, stage2_schema
from asiimov.invariants import contract_violations, promise_violations
from asiimov.llm import schema_for
from asiimov.memory import tokens
from asiimov.sim import Sim
from asiimov.sim_twoway import tw_anchor
from test_sayback_and_acts_bridge import complete, drafts, step, world
from test_twoway import CHAT, Reader, of, promise

# Exact copy of c79144d:research/typed-promise/dev.jsonl so shallow checkouts can run the audit.
DEV = Path(__file__).parent / "fixtures/typed-promise/dev.jsonl"
NOW = "Day 1, 10:00"
MEET = "let's meet in the woods at 6pm"
VISIT = "come to my house tomorrow at noon"


def gate(line, lane="commitment", by="speaker"):
    return dict(quote=line, lane=lane, by=by)


def slots(what, count=1, where=NO_PLACE, day=NO_PLACE, hour=NO_PLACE):
    return dict(what=what, count=str(count), where=where, day=day, hour=str(hour))


def scripted(first, second=None, speaker="Ada", listener="Bo", line=None):
    calls = []

    def reader(prompt, schema):
        calls.append(tokens(prompt))
        assert schema["additionalProperties"] is False and schema["required"] == list(schema["properties"])
        return first if len(calls) == 1 else second

    args = (speaker, listener, line or first["quote"], [], [], NOW, places(speaker, listener), 10)
    read = read_factorized(reader, *args)
    return read, calls, tokens(interpret_prompt(*args))


def test_a15_label_coverage_and_prompt_cost():
    # A15 annotates only unilateral promises (item, count, deadline). "none" does not mean plain talk.
    # Use a safe abstention for unlabeled intent, plain only for the past/goods/others controls.
    rows = [json.loads(line) for line in DEV.read_text().splitlines()]
    assert len(rows) == len({r["id"] for r in rows}) == 75
    costs, misses, labels = Counter(), [], Counter()
    for row in rows:
        line, truth = row["line"], row["truth"]
        a, b = row["player"], row["villager"]
        if truth == "none":
            plain = row["group"] in ("past", "goods", "others")
            first, second = gate(line, "plain" if plain else "unsure"), None
        else:
            what = "visit" if truth["gives"] == "a visit" else truth["gives"]
            day = NO_PLACE if truth["by"] == "no time said" else truth["by"]
            first, second = gate(line), slots(what, truth["count"], day=day)
        read, calls, mono = scripted(first, second, a, b)
        assert read and tuple(read) == FIELDS and interpret_read(read, places(a, b)) == read, row["id"]
        if interpret_read(read, places(a, b), legacy=True) is None:
            misses.append(row["id"])
        labels[first["lane"]] += 1
        costs["all_gate"] += calls[0]
        costs["all_mono"] += mono
        record = acts.from_interpret(read, a, b)
        if truth == "none":
            assert len(calls) == 1 and record is None and read["act"] != "promises"
            if plain:
                costs["plain"] += calls[0]
                costs["plain_mono"] += mono
        else:
            assert len(calls) == 2 and read["act"] == "promises" and read["by"] == "speaker"
            assert record and record == acts.act_record(record, a, b) and record["when"] == "later"
            assert (record["what"], record["count"], record["day"]) == (what, str(truth["count"]), day)
            costs["commit_gate"] += calls[0]
            costs["commit_slots"] += calls[1]
            costs["commit_mono"] += mono
    assert labels == {"plain": 9, "unsure": 43, "commitment": 23}
    assert misses == ["dev-food-c1", "dev-coin-c2", "dev-coin-c3"]
    print("A15 schema 72/75 -> 75/75, promises 20/23 -> 23/23. Prompt estimates", dict(costs))
    assert costs["plain"] < costs["plain_mono"]
    assert costs["commit_gate"] + costs["commit_slots"] < costs["commit_mono"]


@pytest.mark.parametrize("line,lane,by,second,act", [
    ("hello!", "plain", "speaker", None, "chat"),
    ("she'll bring you food", "plain", "other", None, "tells"),
    ("maybe if you pay me", "unsure", "speaker", None, "chat"),
    ("yes", "answer", "speaker", None, "answers"),
    ("take twenty coins", "now_exchange", "speaker", slots("coin", 20), "gives"),
    ("give me 15 coins", "now_exchange", "listener", slots("coin", 15), "asks"),
    ("bring me eggs tomorrow", "commitment", "listener", slots("food", day="tomorrow"), "proposes"),
    ("I'll come tomorrow", "commitment", "speaker", slots("visit", day="tomorrow"), "promises"),
])
def test_gate_routes_and_direction(line, lane, by, second, act):
    read, calls, _ = scripted(gate(line, lane, by), second)
    assert len(calls) == (2 if second else 1)
    assert (read["act"], read["by"]) == (act, "someone else" if by == "other" else by)
    assert (read["sure"] == "unsure") == (lane == "unsure")
    assert read["answer"] != "yes"
    if second:
        assert acts.from_interpret(read, "Ada", "Bo")["by"] == by


def test_schema_and_quote_reject_invented_terms():
    first, second = gate(MEET, by="both"), slots("meeting", where="the woods", hour=18)
    assert len(stage1_schema()["properties"]) == 3 and len(stage2_schema(first, [])["properties"]) == 5
    read, calls, _ = scripted(first, second, line="hello")
    assert read is None and len(calls) == 1
    for bad in (None, {}, {**first, "by": "other"}, {**first, "lane": "maybe"}, {**first, "quote": ""},
                {**first, "extra": "yes"}, gate(MEET, "plain"), gate(MEET, by="listener")):
        assert merge_factorized(bad, second, places("Ada", "Bo")) is None
    for bad in (None, {}, {**second, "hour": "24"}, {**second, "hour": 18}, {**second, "count": "2"},
                {**second, "what": "visit"}, {**second, "where": "Mars"}, {**second, "extra": "yes"}):
        assert merge_factorized(first, bad, places("Ada", "Bo")) is None
    for n in (0, 21):
        assert merge_factorized(gate("coin"), slots("coin", n), []) is None
        assert acts.from_offer({"coin": n}, {}) is None


def proposal(sim, line):
    a, b = (x["name"] for x in sim.state["agents"][:2])
    first, second = (gate(line, by="both"), slots("meeting", where="the woods", hour=18)) if line == MEET else (
        gate(line, by="listener"), slots("visit", where=home(a), day="tomorrow", hour=12))
    read, _, _ = scripted(first, second, a, b)
    assert tw_anchor(read, line, a, b, 12) == (read, [])
    assert acts.from_interpret(read, a, b)["act"] == "proposes_meet"
    sim.mind.line = [read, CHAT]
    return read


@pytest.mark.parametrize("count", [10, 15, 20])
def test_coin_survives_schema_r3_and_confirmation(count):
    line = f"can i give you {count} coin by tomorrow noon?"
    read, _, _ = scripted(gate(line), slots("coin", count, day="tomorrow", hour=12))
    assert acts.from_interpret(read, "Ada", "Bo") == acts.record("gives", "speaker", "coin", count,
                                                               when="later", day="tomorrow", hour=12)
    for d in (acts.from_offer({"coin": count}, {}), acts.from_offer({}, {"coin": count}),
              acts.from_hands("gives now", "coin", count)):
        assert acts.act_record(d, "Ada", "Bo") == d and d["count"] == str(count)
    sim = world(read)
    events = step(sim, line)
    req, = [r for r in sim.mind.reqs if r.kind == "interpret"]
    assert str(count) in schema_for(req)["properties"]["count"]["enum"]
    assert not of(events, "contract") and f"bring me {count} coin at 12:00 tomorrow?" in of(events, "reply")[0].data["says"]
    con, = of(step(sim, "yes"), "contract")
    assert "unsaid" not in con.data and con.data["clauses"][0]["what"] == {"coin": count}
    complete(sim)


@pytest.mark.parametrize("line", [MEET, VISIT])
def test_proposal_resume_and_execution(line):
    sim = world()
    proposal(sim, line)
    events = step(sim, line)
    ask, = of(events, "ask")
    assert not of(events, "contract") and not sim._between(0, 1)
    assert of(events, "reply")[0].tick == ask.tick == of(events, "mind_interpret")[0].tick
    restored = Sim.restore(json.loads(json.dumps(sim.snapshot())), sim.events, Reader(CHAT), workers=3)
    logs = []
    for s in (sim, restored):
        events = step(s, "yes")
        con, = of(events, "contract")
        yes, = of(events, "mind_yesno")
        assert con.parents == [*ask.parents[:2], ask.id, yes.id] and con.data["confirmed"] == yes.id
        assert not drafts(s) and con.data["parties"] == [1, 0]
        c, *rest = con.data["clauses"]
        assert (c["by"], c["to"], c["kind"]) == (1, 0, "come")
        if line == MEET:
            assert ask.data["question"] == "Do you mean we should meet in the woods at 18:00 today?"
            assert (c["place"], c["at"], c["due"]) == ("woods", 108, 114)
            assert rest == [{**c, "by": 0, "to": 1, "mine": 1}]
            assert ask.data["clauses"] == con.data["clauses"]
        else:
            a = s.state["agents"][0]
            assert ask.data["question"] == f"Do you mean I should come and see you at {home(a['name'])} at 12:00 tomorrow?"
            assert not rest and (c["place"], c["at"], c["due"]) == (a["home"], 216, 222)
        while s.state["tick"] <= c["due"] + 1:
            step(s)
        assert of(s.events, "deliver_due") and not s._between(0, 1)
        assert all(e.tick >= c["at"] for e in of(s.events, "kept"))
        logs.append(complete(s))
    assert logs[0] == logs[1]


@pytest.mark.parametrize("line", [MEET, VISIT])
@pytest.mark.parametrize("end", ["no", "release", "walk", "expire"])
def test_proposal_cannot_survive_refusal_or_departure(line, end):
    s = world()
    proposal(s, line)
    ask, = of(step(s, line), "ask")
    if end == "no":
        step(s, "no")
    elif end == "release":
        step(s, actions=[{"kind": "release"}, {"kind": "possess", "agent": 0}])
    elif end == "walk":
        step(s, actions=[{"kind": "act", "action": "go_to", "place": "market"}])
    else:
        while s.state["tick"] <= ask.data["until"]:
            step(s)
    assert not drafts(s) and of(s.events, "sayback_closed")[0].parents[0] == ask.id
    step(s, "yes")
    assert not of(s.events, "contract")
    complete(s)


@pytest.mark.parametrize("line,change", [
    ("meet me at 6pm", {"where": NO_PLACE}), ("meet me there", {"where": OFF_LIST}),
    ("meet me tomorrow", {"where": "the woods"}), ("meet at 6pm in the woods", {"by": "listener"}),
    ("meet at 6pm in the woods", {"hour": "25"}), ("meet in the woods at 3am today", {"hour": "3", "day": "today"}),
    ("meet in the woods at 3am tomorrow", {"hour": "3", "day": "tomorrow"}),
    ("maybe meet in the woods at 6pm", {"sure": "unsure"}),
])
def test_unheld_proposals_ask_again(line, change):
    read = promise("meeting", "the woods", NO_PLACE, "18", act="proposes", by="both")
    sim = world({**read, **change})
    evs = step(sim, line)
    assert of(evs, "unheld") and of(evs, "reply")[0].data["says"].endswith("?") and not drafts(sim)
    step(sim, "yes")
    assert not of(sim.events, "contract")
    complete(sim)


def test_both_halves_and_confirmation_are_checked_even_if_the_draft_is_forged():
    sim = world()
    proposal(sim, MEET)
    step(sim, MEET)
    con, = of(step(sim, "yes"), "contract")
    for fault in ("one", "swap", "shift", "both", "role", "quote", "closed", "missing", "no", "reuse"):
        events = deepcopy(sim.events)
        c = events[con.id]
        line, read, ask, yes = (events[i] for i in c.parents)
        terms = c.data["clauses"]
        if fault == "one":
            terms.pop()
        elif fault == "swap":
            terms.reverse()
        elif fault == "shift":
            terms[1]["due"] += 6
        elif fault == "both":
            for clause in terms + ask.data["clauses"]:
                clause["at"] += 6
                clause["due"] += 6
        elif fault == "role":
            read.data["read"]["by"] = "listener"
        elif fault == "quote":
            events[yes.parents[0]].data["text"] = "no"
        elif fault == "closed":
            events[yes.id - 1].kind, events[yes.id - 1].parents = "sayback_closed", [ask.id]
        elif fault == "missing":
            c.parents.pop()
            del c.data["confirmed"]
        elif fault == "no":
            yes.mind["raw_output"] = '{"answer":"no"}'
        else:
            c = deepcopy(c)
            c.id = len(events)
            events.append(c)
        assert any("say-back" in v for v in promise_violations(events, c.id)), fault
    fake = Sim.restore(deepcopy(sim.snapshot()), sim.events, Reader(CHAT))
    fake.state["contracts"]["open"][0]["clauses"][1]["place"] = "market"
    assert contract_violations(fake)
    complete(sim)


@pytest.mark.parametrize("good,n,cap,held", [
    ("coin", 20, 19, False), ("coin", 20, 20, True), ("coin", 21, 30, False),
    ("food", 12, 3, False), ("food", 12, 12, True), ("food", 3, 3, True),
])
def test_quantity_ceiling_and_world_cap_are_separate(good, n, cap, held):
    s = world(promise(good, day="tomorrow", hour="12", count=str(n)), **{"max_" + good: cap})
    events = step(s, f"I'll bring you {n} {good} tomorrow at noon")
    assert bool(drafts(s)) == held and bool(of(events, "unheld")) != held
    assert not of(events, "contract") and of(events, "reply")[0].data["says"].endswith("?")
    booked = of(step(s, "yes"), "contract")
    assert bool(booked) == held
    if held:
        assert booked[0].data["clauses"][0]["what"] == {good: n}
    complete(s)


def test_meeting_uses_common_day_window_and_max_days():
    line = "meet me in the woods tomorrow"
    read = promise("meeting", "the woods", "tomorrow", NO_PLACE, act="proposes", by="both")
    s = world(read)
    step(s, line)
    con, = of(step(s, "yes"), "contract")
    spans = [s._tw_span(a, 1, "woods") for a in s.state["agents"][:2]]
    for c in con.data["clauses"]:
        assert (c["at"], c["due"], c["tw"]) == (max(lo for lo, _ in spans), min(hi for _, hi in spans), "day")
    complete(s)
    s = world(read, max_days=0)
    assert of(step(s, line), "unheld")[0].data["why"] == "day" and not drafts(s)
    complete(s)


def test_identical_map_homes_retain_the_owner_named_in_the_question():
    s = world()
    a, b = s.state["agents"][:2]
    assert a["home"] == b["home"]
    s.mind.line = promise("meeting", home(b["name"]), "tomorrow", "12", act="proposes", by="both")
    ask, = of(step(s, "meet me at your house tomorrow at noon"), "ask")
    assert home(b["name"]) in ask.data["question"]
    con, = of(step(s, "yes"), "contract")
    assert all(c["owner"] == b["id"] and c["place"] == b["home"] for c in con.data["clauses"])
    complete(s)
