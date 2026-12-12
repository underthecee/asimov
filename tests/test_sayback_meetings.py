"""Clock windows, directions and quantity bounds for confirmed player commitments."""
import json
from copy import deepcopy

import pytest

from asiimov import acts
from asiimov.interpret import COUNT, NO_PLACE, OFF_LIST, home, interpret_prompt, places
from asiimov.invariants import contract_violations, promise_violations
from asiimov.llm import schema_for
from asiimov.sim import Sim
from asiimov.sim_twoway import tw_anchor
from test_sayback_and_acts_bridge import complete, drafts, normal_answer, step, world
from test_twoway import CHAT, Reader, of, promise

MEET = "let's meet in the woods at 6pm"
VISIT = "come to my house tomorrow at noon"


def test_player_prompt_distinguishes_food_and_uncertain_deadlines():
    prompt = interpret_prompt("Ada", "Bo", "hello", [], [], "Day 1, 10:00", places("Ada", "Bo"), 10)
    assert COUNT == tuple(map(str, range(1, 21))) + ("all",)
    assert "food includes bread, stew, eggs, cheese, apples and meals" in prompt
    assert "explicitly uses vague timing words (sometime, soon, eventually, later) with no concrete day or hour is unsure" in prompt
    assert "an unadorned promise without a time word is still clear" in prompt


def proposal(sim, line):
    a, b = (x["name"] for x in sim.state["agents"][:2])
    read = (promise("meeting", "the woods", NO_PLACE, "18", act="proposes", by="both", quote=line)
            if line == MEET else promise("visit", home(a), "tomorrow", "12", act="proposes", by="listener", quote=line))
    assert tw_anchor(read, line, a, b, 12) == (read, [])
    assert acts.from_interpret(read, a, b)["act"] == "proposes_meet"
    sim.mind.line = [read, CHAT]


@pytest.mark.parametrize("act", ["promises", "proposes"])
@pytest.mark.parametrize("by", ["speaker", "both"])
def test_a_meeting_always_requires_both_people_and_a_yes(act, by):
    line = "I will meet you at the plaza this evening"
    read = promise("meeting", "the plaza", "today", "18", act=act, by=by, quote=line)
    assert acts.from_interpret(read, "Ada", "Bo") == acts.record(
        "proposes_meet", "both", "meeting", when="later", where="the plaza", day="today", hour="18")
    sim = world(read)
    events = step(sim, line)
    assert not of(events, "contract")
    ask, = of(events, "ask")
    assert ask.data["question"] == "Do you mean we should meet at the plaza at 18:00 today?"
    con, = of(step(sim, "yes"), "contract")
    assert con.data["clauses"] == ask.data["clauses"]
    assert [(c["by"], c["to"]) for c in con.data["clauses"]] == [(1, 0), (0, 1)]
    complete(sim)


@pytest.mark.parametrize("count", [10, 15, 20])
def test_coin_survives_schema_r3_and_confirmation(count):
    line = f"can i give you {count} coin by tomorrow noon?"
    read = promise("coin", count=str(count), day="tomorrow", hour="12", quote=line)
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
def test_unheld_proposals_leave_the_answer_to_the_villager(line, change):
    read = promise("meeting", "the woods", NO_PLACE, "18", act="proposes", by="both")
    sim = world({**read, **change})
    evs = step(sim, line)
    assert of(evs, "unheld")
    normal_answer(sim, evs)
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
    assert not of(events, "contract")
    if held:
        assert of(events, "reply")[0].data["says"].endswith("?")
    else:
        normal_answer(s, events)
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
