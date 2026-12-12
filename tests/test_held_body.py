"""Held body (Steering 2026-12-12 00:58Z and 01:31Z; Review's repro reviews/repros/aimcomes-257/): a promise a villager
made to the player's body, on a villager the player has since taken. A come with an hour has no settle act: it is kept
by where its debtor's body stood at the place within the hour, whoever holds that body. A promise to bring stays the
holder's to hand over (`settle`), and is missed by rule only once its hour is over, as the player's own two-way bring is.
promise_violations holds both (run_to checks every invariant)."""
import copy

from asiimov.invariants import promise_violations
from asiimov.sim import TICKS_PER_DAY
from test_bring import GO as PLAZA, asked, bringing
from test_g2_vow import kinds
from test_plans import GO as WOODS, halves, planning, run_to

SETTLE = "by rule where the clause was the player's to settle"


def took(sim, me, t, goes=None):
    """The player lets its body go and takes the villager that owes it. The body let go stays where it is, or goes
    to the place `goes` and stays there."""
    sim.step([{"kind": "release"}])
    sim.step([{"kind": "possess", "agent": t["id"]}])
    assert sim._possessed(t) and not sim._possessed(me)
    me["override"] = {"do": "stay", "target": None, "place": goes or me["place"], "event": 0, "left": 400}


def stood_up(*agents):
    """Every note of the agents' that says someone didn't come."""
    return [x for a in agents for x in a["recent"] if "didn't come" in x]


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


# ---------------------------------------------------------------- the held debtor's meeting (Steering 2026-12-12 01:34Z)
def test_a_come_whose_body_the_player_holds_is_kept_by_meeting_there_and_so_is_my_half():
    # the body let go comes to the woods too: the two meet there within the hour. Before, the rule waited for the
    # holder, so the meeting was never seen: both halves were kept "alone", each noting the other didn't come
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    took(sim, me, t, goes="woods")
    warm = sim._rel(me, t["id"])["affinity"]
    evs = walked(sim, t, v["due"] + 2, WOODS)
    theirs, mine = kinds(evs, "kept")
    assert (theirs.actor, theirs.data["clause"], mine.actor, mine.data["clause"]) == (t["id"], 0, me["id"], 1)
    assert "alone" not in theirs.data and "alone" not in mine.data and v["at"] <= theirs.tick == mine.tick <= v["due"]
    assert not kinds(evs, "breach", "missed") and not sim._between(t["id"], me["id"]) and not stood_up(me, t)
    assert sim._rel(me, t["id"])["affinity"] > warm
    assert f"{t['name']} met me in the woods, as they promised" in " ".join(me["recent"])


def test_a_bring_whose_body_the_player_holds_met_at_its_place_is_never_waited_out_alone():
    # the one it is owed to comes to the plaza within the hour and the player doesn't hand the food over: no "alone",
    # no "didn't come"; the hand-over is still the holder's, owed the same hour a day on (23:50Z's held miss)
    sim, me, t, mind = bringing()
    (rec,) = asked(sim, me, t)
    v = rec["clauses"][0]
    took(sim, me, t, goes="plaza")
    at, due = v["at"], v["due"]
    evs = walked(sim, t, due + 2, PLAZA)
    (m,) = kinds(evs, "missed")
    assert (m.actor, m.data["why"], m.tick, m.data["due"]) == (t["id"], "held", due + 1, due + TICKS_PER_DAY)
    assert (v["at"], v["due"]) == (at + TICKS_PER_DAY, due + TICKS_PER_DAY) and "met" not in v and "there" not in v
    assert not kinds(evs, "kept", "breach") and "owed" not in v and not stood_up(me, t)
    n = len(sim.events)  # still beside the one it owes: the player hands it over
    sim.step([{"kind": "act", "action": "settle", "target": me["id"]}])
    (kept,) = kinds(sim.events[n:], "kept")
    assert kept.actor == t["id"] and kept.data["gives"] == {"food": 1} and not sim._between(t["id"], me["id"])
    assert not promise_violations(sim.events)


def test_under_my_half_a_bring_whose_body_the_player_holds_keeps_my_half_when_the_two_meet():
    # plans-2a's half: the body let go came, so its half of the meeting is kept when they meet, never broken
    # "wouldn't" a day on with the bring the holder didn't hand over
    sim, me, t, mind = bringing(mine=1)
    (rec,) = asked(sim, me, t)
    v, c = rec["clauses"]
    assert c.get("mine") == 1 and c["kind"] == "come"
    took(sim, me, t, goes="plaza")
    evs = walked(sim, t, v["due"] + 2, PLAZA)
    (k,), (m,) = kinds(evs, "kept"), kinds(evs, "missed")
    assert (k.actor, k.data["clause"], m.actor, m.data["why"]) == (me["id"], 1, t["id"], "held") and k.tick < m.tick
    assert "alone" not in k.data and c["state"] == "done" and v["state"] == "open" and not kinds(evs, "breach")
    assert not stood_up(me, t) and f"met {t['name']} at the plaza, as I promised" in " ".join(me["recent"])


def test_a_bring_met_while_held_whose_body_is_walked_off_and_let_go_before_the_hour_ends_breaks_nothing():
    # Review of the held-body PR, F1 (reviews/repros/held-129/): the holder met the one owed with the food, didn't
    # hand it over, walked the body off and let it go at the due tick. The meeting seen while the rule waited for the
    # holder no longer stands once it doesn't wait: the bring is owed, no fault, as before the fix (never "late" on the
    # villager, the 23:50Z rule's sense); let go beside the one owed, its own day hands it over at once
    for away in (True, False):
        sim, me, t, mind = bringing()
        (rec,) = asked(sim, me, t)
        v = rec["clauses"][0]
        took(sim, me, t, goes="plaza")
        evs = walked(sim, t, v["at"] + 3, PLAZA)
        assert v.get("met") == 1 and sim._near(t, me) and not kinds(evs, "kept", "missed", "breach")
        if away:
            evs = walked(sim, t, v["due"], [{"kind": "act", "action": "go_to", "place": "woods"}])
        n = len(sim.events)
        sim.step([{"kind": "release"}])
        run_to(sim, v["due"] + 2)
        evs = sim.events[n:]
        if away:
            (m,) = kinds(evs, "missed")
            assert (m.actor, m.data["why"], m.data["due"]) == (t["id"], "alone", None) and v["owed"] == 1
            assert not kinds(evs, "breach") and f"broke:{t['id']}" not in me["beliefs"]
        else:
            (k,) = kinds(evs, "kept")
            assert k.actor == t["id"] and k.data["gives"] == {"food": 1} and not sim._between(t["id"], me["id"])
