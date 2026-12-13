"""own-promises (Steering 2026-12-08 08:15Z and 08:46Z, after the real-minds rerun on 78): in a world that holds
promises, an answer whose listener owes anyone, or broke its word to anyone and hasn't made good, carries "# My
promises" with those, newest first, up to 3, in contract-1's words, with no reading of the line; with nothing to list
there is no section. The tail states only what the
two in the talk owe each other, so "Do you owe anyone anything?" got "no" beside a clause open to someone else."""
import pytest

from asiimov.contracts import PROMISES_SHOWN
from asiimov.memory import PROMISES_HEADING
from asiimov.sim import TICKS_PER_DAY, offer_side
from test_between import village
from test_contracts import DUSK, never, pair, promise, put, run
from test_relay import say

ASK = "Do you owe anyone anything right now?"


def section(prompt):
    head = prompt.index(PROMISES_HEADING + "\n")
    return prompt[head:].split("\n\n", 1)[0].split("\n")[1:]


def test_a_world_without_promises_has_no_section():
    sim, me, t, mind = pair(contracts=False)
    say(sim, t, ASK)
    assert PROMISES_HEADING not in mind.of("answer", t["id"])[-1].prompt
    assert sim._own_promises(sim._own_facts(t["id"]), t) is None


def test_with_nothing_owed_there_is_no_section():
    sim, me, t, mind = pair()
    say(sim, t, ASK)
    assert PROMISES_HEADING not in mind.of("answer", t["id"])[-1].prompt and sim._own_promises(sim._own_facts(t["id"]), t) == []


def test_an_open_promise_and_then_a_broken_one_are_in_the_section():
    sim, me, t, mind = pair()
    never(sim)  # t won't hand it over: its word is broken at the due time
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    say(sim, t, ASK)
    p = mind.of("answer", t["id"])[-1].prompt
    assert section(p) == [f"- I owe {me['name']} 1 food by dusk today."]
    assert p.index(PROMISES_HEADING) < p.index("# Now (answer)")
    run(sim, DUSK + 2)
    assert sim._wronged(me, t["id"])
    t["sleep_tick"] = sim.state["tick"] + 400
    say(sim, t, ASK)
    assert section(mind.of("answer", t["id"])[-1].prompt) == [
        f"- I broke my word to {me['name']}: I didn't hand them the 1 food I promised by dusk on Day 1, and I "
        "haven't made good."]


def test_a_promise_to_another_villager_is_in_the_section():
    sim = village()
    agents = sim.state["agents"]
    while not any(sim._owed(a["id"]) for a in agents):
        assert sim.state["tick"] < 2 * TICKS_PER_DAY, "no promise between villagers to read"
        sim.step([])
    a = next(a for a in agents if sim._owed(a["id"]))
    (r, i), = sim._owed(a["id"])
    c = r["clauses"][i]
    assert sim.events[r["id"]].data.get("between") is not None  # contract-3's: two villagers, no player in it
    assert sim._own_promises(sim._own_facts(a["id"]), a) == [f"I owe {agents[c['to']]['name']} {offer_side(c['what'])} "
                                    f"{sim._due(c['due'], said=True)}."]


def test_newest_first_up_to_three_and_how_many_more(monkeypatch):
    sim, me, t, mind = pair()
    names = [a["name"] for a in sim.state["agents"][:4]]
    recs = [{"id": 100 + k, "parties": [t["id"], k],
             "clauses": [{"by": t["id"], "to": k, "kind": "hand", "what": {"food": k + 1},
                          "due": TICKS_PER_DAY + DUSK, "state": "open"}]} for k in range(4)]
    monkeypatch.setitem(sim.state, "contracts", {"open": recs})
    assert sim._own_promises(sim._own_facts(t["id"]), t) == [f"I owe {names[3]} 4 food by dusk tomorrow.",
                                    f"I owe {names[2]} 3 food by dusk tomorrow.",
                                    f"I owe {names[1]} 2 food by dusk tomorrow.", "And 1 more."]


@pytest.fixture(scope="module")
def twice():
    """own-promises-2 (Steering 2026-12-09 13:54Z): a world where every promise is broken (keep_base 0), run until
    villager 40 has broken its word twice to villager 11 and made good neither (contract-3: the wronged one lent
    again, its yes halved)."""
    from test_between import run_checked
    sim = village(seed=7, n=60, keep_base=0)
    assert run_checked(sim, 506) == []
    return sim


def test_every_unmended_breach_to_one_villager_is_listed(twice):
    sim = twice
    a, w = sim.state["agents"][40], sim.state["agents"][11]
    two = [e.id for e in sim.events if e.kind == "breach" and (e.actor, e.data["to"]) == (40, 11)
           and not any(m.kind == "mended" and m.data["breach"] == e.id for m in sim.events)]
    assert len(two) >= 2 and sim._unmended(40, 11) == two and sim._broken_to(w, 40) == two[-1]
    every = [e.id for e in sim.events if e.kind == "breach" and e.actor == 40
             and not any(m.kind == "mended" and m.data["breach"] == e.id for m in sim.events)]
    assert sim._unmended(40) == every
    lines = sim._own_promises(sim._own_facts(a["id"]), a)
    n = len(sim._owed(40)) + len(every)
    assert len(lines) == min(n, PROMISES_SHOWN) + (n > PROMISES_SHOWN)
    if n > PROMISES_SHOWN:
        assert lines[-1] == f"And {n - PROMISES_SHOWN} more."
    if n <= PROMISES_SHOWN:
        assert sum(x.startswith(f"I broke my word to {w['name']}:") for x in lines) == len(two)


@pytest.mark.parametrize("first", ["older", "latest"])
def test_making_good_one_of_two_leaves_the_other_standing(twice, first):
    """Steering 2026-12-09 14:42Z: either breach may be made good first (before, only the latest could: the mending
    loop compared against the belief's one cause), and broke:<by> ends on whichever is left; with none left it goes,
    and the invariants pass on each `mended` against the breach it cites."""
    import copy

    from asiimov.invariants import promise_violations
    sim = copy.deepcopy(twice)
    o, w = sim.state["agents"][40], sim.state["agents"][11]
    held = sim._unmended(40, 11)
    one = held[0] if first == "older" else held[-1]
    start = len(sim.events)

    def make_good(bid):
        for k, v in sim.events[bid].data["owed"].items():
            o["inv"][k] += v
        sim._mend(o, w, bid, None)
    make_good(one)
    left = [b for b in held if b != one]
    assert sim._unmended(40, 11) == left and sim._broken_to(w, 40) == left[-1]
    assert w["belief_causes"]["broke:40"] == left[-1] and "broke:40" in w["beliefs"] and "late:40" in w["beliefs"]
    for bid in left:
        make_good(bid)
    assert sim._unmended(40, 11) == [] and sim._broken_to(w, 40) is None
    assert "broke:40" not in w["beliefs"] and "broke:40" not in w["belief_causes"]
    mends = [e for e in sim.events[start:] if e.kind == "mended"]
    assert [e.data["breach"] for e in mends] == [one] + left
    bad = [v for v in promise_violations(sim.events, start) if "mended {" in v]
    assert bad == [], bad
    make_good(one)  # and a second `mended` of a breach already made good is caught by the breach it cites
    assert any(f"event {len(sim.events) - 1}: mended {{" in v for v in promise_violations(sim.events, start))
