"""contract-3 (plan/contract-3-design.md; Steering 2026-12-07 23:59Z): promises between two villagers, behind the
contracts stake's `between`. A villager short of food today asks the one it talks with, by rule; the asked one's
nature answers (a keyed draw); a yes is a loan (1 food now for the price by the next slot) or food later (1 food by
then), held and kept, broken and made good as any promise; the words are said after, as relay-2b's voice turns."""
import json

import pytest

from asiimov import persist
from asiimov.claims import COME, VOICE
from asiimov.contracts import PLEA_STATE
from asiimov.invariants import Checker, voice_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, Sim
from asiimov.sim_voice import plea_answer, plea_back_says, plea_says, plea_words
from test_contracts import stakes


def village(seed=3, n=60, between=True, voice=True, **over):
    """A world with no player on the play flags' stakes (relay with come, contracts with propose and vows)."""
    pop = generate_population(seed, n)
    pop["stakes"] = stakes(propose=1, vows=1, **({"between": 1} if between else {}), **over)
    pop["stakes"]["relay"]["come"] = dict(COME)
    if voice:
        pop["stakes"]["relay"]["voice"] = dict(VOICE)
    return Sim(seed, n, StubMind(), genesis=pop)


def run_checked(sim, ticks):
    ck, bad = Checker(sim), []
    for _ in range(ticks):
        bad += ck.step([])
    return bad


@pytest.fixture(scope="module")
def day2():
    sim = village()
    bad = run_checked(sim, 2 * TICKS_PER_DAY)
    sim.finish()
    return sim, bad


def test_without_the_stake_nobody_pleads():
    sim = village(between=False)
    sim.run_until(TICKS_PER_DAY)
    assert not any(e.kind in ("plea", "mind_plea", "mind_plea_back") for e in sim.events)
    assert "asked" not in sim.state.get("contracts", {})
    assert not any(e.kind == "contract" for e in sim.events)


def test_villagers_plead_and_promise_with_no_player(day2):
    sim, bad = day2
    assert bad == []
    pleas = [e for e in sim.events if e.kind == "plea"]
    made = [e for e in sim.events if e.kind == "contract"]
    assert pleas and made and all(e.data.get("between") is not None for e in made)
    assert {p.data["rule"] for p in pleas} == {"lend", "later"}
    assert len(made) == sum(p.data["yes"] for p in pleas)
    assert any(e.kind == "kept" for e in sim.events)
    replay(list(sim.events))


def test_a_plea_is_the_asker_short_and_one_a_day(day2):
    sim, _ = day2
    seen = set()
    for p in (e for e in sim.events if e.kind == "plea"):
        talk = sim.events[p.parents[0]]
        assert talk.kind == "talk" and {p.actor, p.data["to"]} == {talk.actor, talk.data["with"]}
        key = (p.actor, p.tick // TICKS_PER_DAY)
        assert key not in seen
        seen.add(key)
        if "roll" in p.data:
            assert p.data["yes"] == int(p.data["roll"] < p.data["limit"])


def test_a_loan_moves_food_now_and_owes_the_price(day2):
    sim, _ = day2
    lend = next(e for e in sim.events if e.kind == "contract" and sim.events[e.data["between"]].data["rule"] == "lend")
    p = sim.events[lend.data["between"]]
    done, owed = lend.data["clauses"]
    assert (done["by"], done["to"], done["what"], done["state"], done["event"]) == (p.data["to"], p.actor, {"food": 1},
                                                                                  "done", p.id)
    assert (owed["by"], owed["to"], owed["what"], owed["state"]) == (p.actor, p.data["to"], {"coin": p.data["price"]},
                                                                     "open")
    later = next(e for e in sim.events if e.kind == "contract" and sim.events[e.data["between"]].data["rule"] == "later")
    (c,) = later.data["clauses"]
    q = sim.events[later.data["between"]]
    assert (c["by"], c["to"], c["what"], c["due"]) == (q.data["to"], q.actor, {"food": 1}, q.data["due"])


def _said_in_order(sim):
    """The plea lines and answers of a run, each answer after the asker's line it answers: (asked, back)."""
    lines = [e for e in sim.events if e.kind == "voiced" and e.data["turn"] in ("plea", "plea_back")]
    asked = [e for e in lines if e.data["turn"] == "plea"]
    back = [e for e in lines if e.data["turn"] == "plea_back"]
    assert asked and back
    for b in back:
        line = sim.events[b.parents[-2]]
        assert line.data["turn"] == "plea" and line.data["plea"] == b.data["plea"] and b.data["to"] == line.actor
        assert line.id < b.id
    return asked, back


def test_its_words_are_the_engines_own_with_no_call(day2):
    """plea-lines (Steering 2026-12-08 14:55Z): with `plea_words` 0, the default, a plea and its answer are said in
    fixed words from the plea alone: no voice call, and each line cites its plea (an answer, the line too)."""
    sim, _ = day2
    assert not any(e.kind in ("mind_plea", "mind_plea_back") for e in sim.events)
    asked, back = _said_in_order(sim)
    names = [a["name"] for a in sim.state["agents"]]
    for e in asked + back:
        p = sim.events[e.data["plea"]]
        due = sim._due(p.data["due"])
        want = plea_says(names[e.data["to"]], p.data["rule"], p.data["price"], due) if e.data["turn"] == "plea" else \
            plea_back_says(names[e.data["to"]], p.data["rule"], p.data["yes"], p.data["price"], due)
        assert e.data["says"] == want
        assert e.parents == ([p.id] if e.data["turn"] == "plea" else [e.parents[0], p.id])
    yes = next(e for e in back if sim.events[e.data["plea"]].data["yes"])
    no = next(e for e in back if not sim.events[e.data["plea"]].data["yes"])
    assert yes.data["says"].startswith(("Yes, ", "I've no food to spare now")) and no.data["says"].startswith("No, ")


def test_a_line_that_says_other_than_its_plea_is_caught(day2):
    sim, _ = day2
    e = next(e for e in sim.events if e.kind == "voiced" and e.data["turn"] == "plea_back")
    said = e.data["says"]
    try:
        e.data["says"] = "Yes, here." if said.startswith("No") else "Sorry, no."
        assert any(f"event {e.id}: voiced" in v for v in voice_violations(sim))
    finally:
        e.data["says"] = said
    assert not voice_violations(sim)


def test_the_engines_words_state_the_terms():
    assert plea_says("Lenis", "lend", 5, "by noon on Day 2") == \
        "I'm short of food today, Lenis. Could you lend me 1 food now? I'll pay you 5 coin by noon on Day 2."
    assert plea_says("Lenis", "later", 5, "by dusk on Day 2") == "I'm short of food today, Lenis. Could you spare me 1 food?"
    assert plea_back_says("Lenis", "lend", 1, 5, "by noon on Day 2") == \
        "Yes, Lenis. Here's 1 food now. You owe me 5 coin by noon on Day 2."
    assert plea_back_says("Lenis", "later", 1, 5, "by dusk on Day 2") == \
        "I've no food to spare now, Lenis, but I'll bring you 1 food by dusk on Day 2."
    assert plea_back_says("Lenis", "lend", 0, 5, "by noon on Day 2") == "No, Lenis. I won't give you any food."


def test_the_minds_words_stay_behind_the_switch():
    """`plea_words` 1 keeps 77 to 80's form: each line a voice call, the asker's line the stub's own sentence and
    the answer behind the drawn answer's field (model gate A13)."""
    sim = village(plea_words=1)
    bad = run_checked(sim, 2 * TICKS_PER_DAY)
    sim.finish()
    assert bad == []
    asked, back = _said_in_order(sim)
    p = sim.events[asked[0].data["plea"]]
    assert sim.events[asked[0].parents[0]].kind == "mind_plea"
    assert asked[0].data["says"] == plea_words(p.data["rule"], p.data["price"], sim._due(p.data["due"]))
    m = sim.events[back[0].parents[0]]
    assert m.kind == "mind_plea_back" and PLEA_STATE in json.loads(m.mind["raw_output"])
    replay(list(sim.events))


def test_the_answer_the_turn_states_is_the_drawn_one():
    assert plea_answer("Lenis", "lend", 1, 5, "by noon on day 2").startswith("yes: you hand Lenis 1 food now")
    assert plea_answer("Lenis", "later", 1, 5, "by dusk on day 2").startswith("yes: you have no food to spare now")
    assert plea_answer("Lenis", "lend", 0, 5, "by noon on day 2") == "no: you give them nothing"


def test_without_voice_the_promise_still_holds_unsaid():
    sim = village(voice=False)
    bad = run_checked(sim, TICKS_PER_DAY)
    assert bad == [] and any(e.kind == "contract" for e in sim.events)
    assert not any(e.kind in ("mind_plea", "mind_plea_back") for e in sim.events)


def _breach_world():
    """A world run until a between promise is broken, with the wronged one and the breaker."""
    sim = village(seed=5, n=60, keep_base=0)  # every keep roll says no: each promise is broken "wouldn't"
    for _ in range(3 * TICKS_PER_DAY):
        sim.step([])
        b = next((e for e in sim.events if e.kind == "breach"), None)
        if b is not None:
            return sim, b
    pytest.fail("no breach in three days")


def test_a_broken_word_between_villagers_is_the_wronged_ones_news():
    sim, b = _breach_world()
    w, o = sim.state["agents"][b.data["to"]], sim.state["agents"][b.actor]
    assert b.data["why"] == "wouldn't"
    assert w["beliefs"][f"broke:{o['id']}"] == f"{o['name']} broke their word to me"
    assert any(c["origin"] == b.id and c["k"] == "broke" for c in w.get("claims", []))


def test_one_who_broke_their_word_gets_no_yes_from_the_one_wronged():
    sim, b = _breach_world()
    w, o = sim.state["agents"][b.data["to"]], sim.state["agents"][b.actor]
    assert sim._wronged(w, o["id"])
    o["inv"]["food"] = 0
    w["inv"]["food"] = 5
    sim.state["contracts"].pop("asked", None)
    o["asleep"] = w["asleep"] = False
    tid = next(e.id for e in reversed(sim.events) if e.kind == "talk")
    n = len(sim.events)
    sim._between_ask(o, w, tid)
    p = next(e for e in sim.events[n:] if e.kind == "plea")
    assert p.data["yes"] == 0 and p.data["why"] == "broke word" and "roll" not in p.data


def test_word_of_a_broken_promise_halves_the_yes():
    sim = village()
    x, y = sim.state["agents"][1], sim.state["agents"][2]
    full = sim._between_limit(y, x)
    y["beliefs"][f"broke:{x['id']}"] = f"{x['name']} broke their word (heard from someone)"
    assert sim._between_limit(y, x) == full * 50 // 100


def test_between_needs_propose(tmp_path):
    from asiimov.minds import StubMind
    with pytest.raises(ValueError):
        persist.start(str(tmp_path / "w"), 1, 20, StubMind(), contracts=True, between=True)
