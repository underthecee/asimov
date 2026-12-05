"""contract-2b (Steering 2026-12-05 11:13Z, after 62's AI playtest, A): the settled line names a promise just handed over.

62's AI session: Ororsa handed the player the 1 food she had promised at tick 103; at 104 "Are you still bringing me
that food you promised?" was read as claiming a debt the record lacks (true) and the engine said "I owe you nothing,
Mimi Sasa. No deal stands between us.", which the tester read as a denial. Where the listener handed the speaker a
promised clause since the speaker last woke (`kept`, or `mended` for one it broke), the engine's settled answer names
it instead: one of KEPT_LINES, drawn by contract-1d's keyed draw, with no answer call."""
import json
import random

import pytest

from asiimov.contracts import KEPT_LINES, OWE_LINES
from asiimov.events import Event
from asiimov.invariants import Checker
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_contract1c import LINE, Reads, said
from test_contract2 import broken
from test_contracts import of, pair, promise, put, stakes
from test_relay import say

ASKED = "Are you still bringing me that food you promised?"


def owed_food(mind):
    """The villager owes the body 1 food by dusk, the body having paid 3 coin for it."""
    sim, me, t, _ = pair(mind=mind)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    (rec,) = sim._between(me["id"], t["id"])
    i = next(i for i, c in enumerate(rec["clauses"]) if c["state"] == "open")
    return sim, me, t, rec, i


def answer(evs, t):
    return next(e for e in evs if e.kind == "mind_answer" and e.actor == t["id"])


def test_the_lines_are_pinned_and_as_many_as_the_settled_ones():
    # fixed words, the engine's own (Steering 11:13Z: no words read); changing them is a ruling
    assert KEPT_LINES == ("I handed you the {what} I promised, {who}. We're square.",
                          "You have the {what} I promised you, {who}. We're square.",
                          "I gave you the {what} I promised, {who}. We're square now.")
    assert len(KEPT_LINES) == len(OWE_LINES)


def test_a_promise_just_kept_is_named_not_denied():
    mind = Reads('{"owes":"yes"}')
    sim, me, t, rec, i = owed_food(mind)
    kid = sim._perform(rec, i, [rec["id"]])  # handed over, as the errand hands it
    evs = say(sim, t, ASKED)
    (read,) = mind.client.bodies  # the reading alone: no answer call
    ans = answer(evs, t)
    pick = sim.rng.at(f"owe_line:{t['id']}", ans.parents[0], 0, len(OWE_LINES) - 1)
    assert ans.data["typed"]["owe"] == {"line": pick, "kept": kid}
    want = KEPT_LINES[pick].format(who=me["name"], what="1 food")
    assert json.loads(ans.mind["raw_output"])["says"] == want and ans.mind["model"] == "engine"
    (rep,) = [e for e in evs if e.kind == "reply" and e.actor == t["id"]]
    assert rep.data["says"] == want and want not in said(me["name"])


def test_once_the_speaker_has_slept_since_the_line_is_the_settled_one_again():
    mind = Reads('{"owes":"yes"}')
    sim, me, t, rec, i = owed_food(mind)
    sim._perform(rec, i, [rec["id"]])
    me["wake_tick"] = sim.state["tick"] + 1  # (as if the body had slept and woke after the hand-over)
    put(sim, {"kind": "act", "action": "wait"})
    ans = answer(say(sim, t, ASKED), t)
    assert "kept" not in ans.data["typed"]["owe"]
    assert json.loads(ans.mind["raw_output"])["says"] in said(me["name"])


def test_only_a_promise_the_listener_handed_the_speaker_is_named():
    from test_relay import others
    mind = Reads('{"owes":"yes"}')
    sim, me, t, rec, i = owed_food(mind)
    sim._perform(rec, i, [rec["id"]])
    u = next(o for o in others(sim, me, t) if o["place"] == me["place"] and not o["asleep"])
    from test_talk1 import hold
    hold(sim, u["id"])
    ans = answer(say(sim, u, ASKED), u)  # someone else: nothing it handed over to name
    assert "kept" not in ans.data["typed"]["owe"] and json.loads(ans.mind["raw_output"])["says"] in said(me["name"])


def test_a_broken_word_made_good_is_named_too():
    sim, me, t, b = broken("couldn't")
    sim.state["tick"] += 1
    t["inv"]["food"] = 2
    sim._mends_due()
    (m,) = of(sim.events, "mended")
    assert sim._kept_to(t, me) is not None and sim._kept_to(t, me).id == m.id
    assert sim._kept_to(me, t) is None  # never the other way round


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_promises_and_questions_about_them_names_each_kept_one_and_replays(seed):
    # a body that buys food for later from those in reach, then asks them about it, every line read as a claim
    mind = Reads('{"owes":"yes"}')
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes()
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(2 * TICKS_PER_DAY):
        tick = sim.state["tick"]
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        kept = [o for o in near if sim._kept_to(ag[o], ag[b]) is not None]
        slots = [d for d in (tick - tick % TICKS_PER_DAY + s + k * TICKS_PER_DAY for k in (0, 1) for s in (72, 108))
                 if d - tick >= 8]
        acts = []
        if kept:  # asked about it while it is fresh, or now and then later
            acts = [{"kind": "act", "action": "say", "target": rng.choice(kept), "text": ASKED}]
        elif near and i % 3 == 1:
            acts = [promise(ag[rng.choice(near)], give={"coin": 3}, theirs={"food": 1}, due=rng.choice(slots))]
        elif near and i % 7 == 3:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": LINE}]
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    named = [e for e in sim.events if e.kind == "mind_answer" and "kept" in ((e.data.get("typed") or {}).get("owe") or {})]
    assert named, "not vacuous: a kept promise was named"
    for e in named:
        k = sim.events[e.data["typed"]["owe"]["kept"]]
        assert k.kind in ("kept", "mended") and k.actor == e.actor and k.tick <= e.tick
        said_ = sim.events[e.parents[0]]
        assert k.data["to"] == said_.actor
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
