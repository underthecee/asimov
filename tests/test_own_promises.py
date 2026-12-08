"""own-promises (Steering 2026-12-08 08:15Z and 08:46Z, after the real-minds rerun on 78): in a world that holds
promises, an answer whose listener owes anyone, or broke its word to anyone and hasn't made good, carries "# My
promises" with those, newest first, up to 3, in contract-1's words, with no reading of the line; with nothing to list
there is no section. The tail states only what the
two in the talk owe each other, so "Do you owe anyone anything?" got "no" beside a clause open to someone else."""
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
    assert sim._own_promises(t) is None


def test_with_nothing_owed_there_is_no_section():
    sim, me, t, mind = pair()
    say(sim, t, ASK)
    assert PROMISES_HEADING not in mind.of("answer", t["id"])[-1].prompt and sim._own_promises(t) == []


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
    assert sim._own_promises(a) == [f"I owe {agents[c['to']]['name']} {offer_side(c['what'])} "
                                    f"{sim._due(c['due'], said=True)}."]


def test_newest_first_up_to_three_and_how_many_more(monkeypatch):
    sim, me, t, mind = pair()
    names = [a["name"] for a in sim.state["agents"][:4]]
    recs = [{"id": 100 + k, "clauses": [{"by": t["id"], "to": k, "kind": "hand", "what": {"food": k + 1},
                                         "due": TICKS_PER_DAY + DUSK, "state": "open"}]} for k in range(4)]
    monkeypatch.setattr(sim, "_owed", lambda by, to=None: [(r, 0) for r in recs] if by == t["id"] else [])
    assert sim._own_promises(t) == [f"I owe {names[3]} 4 food by dusk tomorrow.",
                                    f"I owe {names[2]} 3 food by dusk tomorrow.",
                                    f"I owe {names[1]} 2 food by dusk tomorrow.", "And 1 more."]
