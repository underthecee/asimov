"""relay-3b (engine 59; Steering 2026-12-04 07:19Z, plan/relay-3-spec.md "After relay-3's AI playtest"): what the
relay-3 AI playtest found. (B) a line that names no one offers only those the talk already named; (A, C) a hearer's
draw about an asker holds until its next bedtime, whatever line carried it, and opens its answers to the asker in
H3's words; (D) the `came` the asker sees names through whom it asked (the comer's own sentence was dropped by the
words read); (E) an errand that would fall due
in the asker's last waking hour waits for the morning."""
import json

from asiimov import llm
from asiimov.claims import COME_STATE, come_state
from asiimov.invariants import Checker, come_violations, state_violations
from asiimov.sim import TICKS_PER_DAY
from asiimov.sim_voice import HEARD_COME
from test_relay import chat, known, of, pair, say
from test_relay3 import COME_KINDS, NO, YES, Asks, C, asked, run_on
from test_talk1 import hold


def told_no(agree=NO):
    """A held pair (the body and `t`) where `t` has told `b` the body's request, and `b` drew by `agree`."""
    mind = Asks(None)
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    b["traits"]["agreeableness"] = agree
    mind.whom = b["name"]
    (tell,) = of(say(sim, t, f"Tell {b['name']} to come find me."), "tell")
    mind.whom = "nobody"
    n = len(sim.events)
    chat(sim, t, b)
    (told,) = of(sim.events[n:], "told")
    return sim, me, t, b, mind, told


def beside(sim, me, b):
    """`b` stands at the body's place and is kept there (a test's shortcut)."""
    b.update(place=me["place"], route=None)
    hold(sim, b["id"])


# ------------------------------------------------------------------ B: a line that names no one
def test_a_line_that_names_no_one_offers_only_those_the_talk_named():
    mind = Asks("nobody")
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    say(sim, t, "Good morning to you.")
    assert mind.of("answer", t["id"])[-1].view["tell"] == ["nobody"]  # nobody named yet: nobody offered
    say(sim, t, f"Tell {b['name']} I said hello.")  # it names b, and takes nothing on
    say(sim, t, "Will you?")
    assert mind.of("answer", t["id"])[-1].view["tell"] == [b["name"], "nobody"]


def test_without_the_come_part_a_line_that_names_no_one_offers_everyone_shown():
    mind = Asks("nobody")
    sim, me, t, _ = pair(mind=mind)
    say(sim, t, "Good morning to you.")
    req = mind.of("answer", t["id"])[-1]
    assert len(req.view["tell"]) > 1 and set(req.view["tell_ids"]) <= set(req.view["people"])


def test_a_follow_up_names_no_one_once_the_one_named_is_being_told():
    """"Tell B to come find me", "Will you?": B's message is under way, so the follow-up offers nobody at all, and
    its answer's state field says the message is not yet told (relay-1b, F-a)."""
    mind = Asks(None)
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    mind.whom = b["name"]
    say(sim, t, f"Tell {b['name']} to come find me.")
    mind.whom = "nobody"
    evs = say(sim, t, "Will you?")
    assert mind.of("answer", t["id"])[-1].view["tell"] == ["nobody"] and not of(evs, "tell")


# ------------------------------------------------------------------ A and C: the draw holds, and is said
def test_a_no_holds_until_the_hearers_bedtime_whatever_line_carries_it():
    sim, me, t, b, mind, told = told_no(NO)
    assert b["drawn"] == [{"to": me["id"], "drawn": "no", "event": told.id}] and "comes" not in b
    b["traits"]["agreeableness"] = YES  # asked again the same day it doesn't change its mind, nor draw
    r = {"for": me["id"], "origin": told.id, "event": told.id}  # another line: another origin
    n = len(sim.events)
    assert sim._come_draw(b, r, told.id) == "no" and not of(sim.events[n:], *COME_KINDS) and "comes" not in b
    assert not state_violations(sim)
    sim._come_lapse(b)  # its bedtime
    assert "drawn" not in b
    assert sim._come_draw(b, r, told.id) == "yes" and b["drawn"][0]["drawn"] == "yes"  # a later day draws fresh


def test_a_draw_made_while_the_reflection_is_in_flight_ends_when_it_sleeps():
    """come-timing (Steering 2026-12-08 03:39Z): a told can land after the hearer's bedtime filing (_sleep, which
    ends its draws) and before its reflection lands (65's flight). The draw it makes then ends when the hearer
    falls asleep, and isn't stated the next day (check 1's tool: tell/come_no_not_asked, seed 6)."""
    sim, me, t, b, mind, told = told_no(NO)
    sim._come_lapse(b)  # its bedtime filing
    assert "drawn" not in b
    r = {"for": me["id"], "origin": told.id, "event": told.id}  # another line lands during the flight
    assert sim._come_draw(b, r, told.id) == "no" and b["drawn"]
    sim._fall_asleep(b, told.id, None)  # its reflection lands
    assert b["asleep"] and "drawn" not in b and sim._come_held(b, me["id"]) is None
    assert not state_violations(sim)


def test_a_yes_still_open_after_bedtime_answers_yes_again_and_draws_nothing():
    """Review at #141: a yes whose errand outlives the bedtime that ended its draw still stands. A later day's line
    from the same asker holds yes again, rolls nothing, and never sits a no beside the open request."""
    sim, me, t, b, mind, told = told_no(YES)
    (c,) = b["comes"]
    sim._come_lapse(b)  # its bedtime, less than a day after the yes: the draw goes, the request stays open
    assert "drawn" not in b and "end" not in c
    b["traits"]["agreeableness"] = NO  # a fresh roll would say no
    r = {"for": me["id"], "origin": told.id, "event": told.id}  # another line: another origin
    n = len(sim.events)
    assert sim._come_draw(b, r, told.id) == "yes" and not of(sim.events[n:], *COME_KINDS)
    assert b["drawn"] == [{"to": me["id"], "drawn": "yes", "event": told.id}] and b["comes"] == [c]
    assert not state_violations(sim)
    b["drawn"][0]["drawn"] = "no"  # and the checker refuses a no beside the open request
    assert state_violations(sim)


def test_while_it_holds_its_answers_to_the_asker_open_with_the_state():
    for agree, drawn in ((NO, "no"), (YES, "yes")):
        sim, me, t, b, mind, told = told_no(agree)
        beside(sim, me, b)
        say(sim, b, "Are you coming to see me?")
        req = mind.of("answer", b["id"])[-1]
        field = [COME_STATE, come_state(drawn, me["name"])]
        assert req.view["opens"] == [field]
        assert list(llm.schema_for(req)["properties"])[0] == COME_STATE
        assert llm.schema_for(req)["properties"][COME_STATE]["enum"] == [field[1]]
        assert f'"{COME_STATE}":"{field[1]}"' in req.prompt
        assert HEARD_COME[drawn].format(asker=me["name"]) in req.prompt
        reply = json.loads(mind.decide(req).raw_output)
        assert reply[COME_STATE] == field[1]
        # and to anyone else it says nothing of it
        say(sim, t, "Good day.")
        assert "opens" not in mind.of("answer", t["id"])[-1].view


def test_nothing_drawn_nothing_opens():
    mind = Asks("nobody")
    sim, me, t, _ = pair(mind=mind, come=C)
    say(sim, t, "Are you coming to see me?")
    req = mind.of("answer", t["id"])[-1]
    assert "opens" not in req.view and COME_STATE not in llm.schema_for(req)["properties"]


# ------------------------------------------------------------------ D: through whom, on the feed
def test_a_came_names_the_one_who_told_it_and_the_comers_answer_says_nothing_of_it():
    """relay-3b's words read (2026-12-04 08:08Z) dropped the comer's own sentence: the `came` the asker sees names
    through whom it asked (the feed line), and the comer's answer holds no reason of the engine's."""
    sim, me, t, b, mind, told = told_no(YES)
    teller = sim.state["agents"][told.actor]
    ev = run_on(sim, told.id, ("came",))
    (came,) = of(ev, "came")
    assert came.data == {"to": me["id"], "via": teller["id"]} and "drawn" not in b and "came_for" not in b
    assert not come_violations(sim.events, 0) and not state_violations(sim)
    beside(sim, me, b)
    say(sim, b, "Thanks for coming. Who sent you?")
    req = mind.of("answer", b["id"])[-1]
    assert " You came because " not in req.prompt and "opens" not in req.view  # it came: the yes no longer holds
    forged = [e for e in sim.events if e.id == came.id][0]
    forged.data["via"] = me["id"]  # and the log check refuses a came through anyone else
    assert come_violations(sim.events, 0)
    forged.data["via"] = teller["id"]


# ------------------------------------------------------------------ E: not in the asker's last waking hour
def test_an_errand_that_would_fall_due_in_the_askers_last_waking_hour_waits_for_the_morning():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    run_on(sim, n, ("come",))
    (c,) = b["comes"]
    hour = TICKS_PER_DAY // 24
    for left, sets_off in ((hour, False), (1, False), (hour + 1, True)):
        c.pop("tried", None)  # as if its day's errand hadn't set off yet
        b["override"], me["sleep_tick"] = None, sim.state["tick"] + left
        k = len(sim.events)
        sim._come_due(b)
        assert bool(of(sim.events[k:], "come_due")) == sets_off, left


# ------------------------------------------------------------------ the whole of it, played
def test_a_played_world_holds_every_invariant_and_replays():
    from test_relay3 import played
    from asiimov.replay import replay
    for seed in (1, 2, 3):
        sim = played(seed, True, check=True)
        assert [e.to_json() for e in replay(sim.events).events] == [e.to_json() for e in sim.events]
        assert not come_violations(sim.events, 0)
