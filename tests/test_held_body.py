"""Held body (Steering 2026-12-12 00:58Z and 01:31Z; Review's repro reviews/repros/aimcomes-257/): a promise a villager
made to the player's body, on a villager the player has since taken. A come with an hour has no settle act: it is kept
by where its debtor's body stood at the place within the hour, whoever holds that body. A promise to bring stays the
holder's to hand over (`settle`), and is missed by rule only once its hour is over, as the player's own two-way bring is.
promise_violations holds both (run_to checks every invariant)."""
import copy

from asiimov.invariants import promise_violations
from test_bring import GO as PLAZA, asked, bringing
from test_g2_vow import kinds
from test_plans import GO as WOODS, halves, planning, run_to

SETTLE = "by rule where the clause was the player's to settle"


def took(sim, me, t):
    """The player lets its body go and takes the villager that owes it. The body let go stays where it is."""
    sim.step([{"kind": "release"}])
    sim.step([{"kind": "possess", "agent": t["id"]}])
    assert sim._possessed(t) and not sim._possessed(me)
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}


def walked(sim, to, until, go):
    """run_to `until` with the held body ordered (`go`) every tick: the player's orders stay fresh all through."""
    return run_to(sim, until, {k: go for k in range(sim.state["tick"], until)})


def test_a_come_kept_at_its_place_by_a_body_the_player_has_since_taken_is_kept_by_rule():
    # Review's case: the villager's come to the player's body in the woods at dusk; the player takes the villager
    # and walks it there, and the body let go stays in the field
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    took(sim, me, t)
    assert me["place"] != "woods"
    evs = walked(sim, t, v["due"] + 2, WOODS)  # every invariant, promise_violations too
    (k,), (b,) = kinds(evs, "kept"), kinds(evs, "breach")
    assert (k.actor, k.data["clause"], k.data["alone"], k.tick) == (t["id"], 0, 1, v["due"] + 1)
    assert (b.actor, b.data["clause"], b.data["why"]) == (me["id"], 1, "wouldn't")  # the body let go never came
    planted = copy.deepcopy(sim.events)  # the checker's teeth: a clause that hands goods over is never kept by rule
    planted[k.parents[0]].data["clauses"][0]["kind"] = "hand"
    assert f"event {k.id}: kept {SETTLE}" in promise_violations(planted)
    planted = copy.deepcopy(sim.events)  # nor a come with no hour, which no place and time keeps
    del planted[k.parents[0]].data["clauses"][0]["at"]
    assert f"event {k.id}: kept {SETTLE}" in promise_violations(planted)


def test_a_bring_waited_out_at_its_place_by_a_body_the_player_has_since_taken_is_missed_once_its_hour_is_over():
    # check 1's body-switch set (01:31Z, case 1): the villager's bring to the plaza at dusk; the player takes the
    # villager and stands it at the plaza with the food, and the one it is owed to never comes
    sim, me, t, mind = bringing()
    (rec,) = asked(sim, me, t)
    v = rec["clauses"][0]
    took(sim, me, t)
    assert me["place"] != "plaza" and t["inv"]["food"] >= 1
    evs = walked(sim, t, v["due"] + 2, PLAZA)
    (m,) = kinds(evs, "missed")
    assert (m.actor, m.data["why"], m.data["due"], m.tick) == (t["id"], "alone", None, v["due"] + 1)
    assert not kinds(evs, "kept", "breach") and v["owed"] == 1
    planted = copy.deepcopy(sim.events)  # the checker's teeth: missed by rule while its hour still runs
    planted[m.id].tick = v["due"]
    assert f"event {m.id}: missed {SETTLE}" in promise_violations(planted)
    planted = copy.deepcopy(sim.events)  # nor one with no place to wait at
    del planted[rec["id"]].data["clauses"][0]["place"]
    assert f"event {m.id}: missed {SETTLE}" in promise_violations(planted)
    # the hand-over stays the holder's: walked to the one it owes, nothing moves by rule; a settle hands it over
    evs = walked(sim, t, v["due"] + 40, [{"kind": "act", "action": "go_to", "place": me["place"]}])
    assert sim._near(t, me) and not kinds(evs, "kept") and v["state"] == "open"
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "settle", "target": me["id"]}])
    (kept,) = kinds(sim.events[n:], "kept")
    assert kept.actor == t["id"] and kept.data["gives"] == {"food": 1} and not sim._between(t["id"], me["id"])
    assert not promise_violations(sim.events)
