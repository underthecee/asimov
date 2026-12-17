"""answer-stays (engine 54; Steering 2026-12-03 15:14Z and 15:16Z, after the relay AI playtest): the one spoken to
stays until it has answered, and a long reply ends on a whole sentence.

The playtest lost 2 answers of 27 ("X answers you, too far off to hear"). Both listeners stood beside the body when
the line landed and walked off in the tick the answer took: one on the `leave` of its answer to the line before,
one on a supply run that came due as the line landed. The listening hold stood aside for a running override, so
nothing kept them. Now a villager with a line or an offer still to answer doesn't set off, whatever step is running,
for LISTEN_TICKS at most. It names no party, and only a played world has such a line.

The same session heard "…and I won't be…": a reply that was whole at 157 characters, cut at a word because its
last sentence end (76) was under say-3c's 93. That minimum is now 40."""
import json

import pytest

from asiimov import invariants
from asiimov import sim as S
from asiimov.events import Event
from asiimov.invariants import Checker, answer_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from test_relay import session, stakes
from test_say import Next, body_with_company, say


def no_rule(sim):
    """The engine as it was: nothing holds a listener whose override runs."""
    sim._owes_answer = lambda a: False


def replies(sim, n, to):
    return [e for e in sim.events[n:] if e.kind == "reply" and e.actor == to]


def set_off(sim, n, to):
    return [e for e in sim.events[n:] if e.kind == "activity" and e.actor == to and "from" in e.data]


def after_a_leave(rule=True):
    """The first lost answer (the playtest's ticks 109 to 112): the listener answers a line with `leave`, and the
    next line is typed before it has gone. Returns the world, the body, the listener and where the log stood as
    the second line was typed."""
    sim, me, to = body_with_company(Next("leave"))
    if not rule:
        no_rule(sim)
    sim._trade_due = lambda a: None  # no supply run cuts in: this case is the leave alone
    t = sim.state["agents"][to]
    say(sim, me, to, "Hello there.")
    sim.step()  # its answer: leave
    assert t["override"]["do"] == "avoid" and t["override"]["target"] == me and t["route"] is None
    n = len(sim.events)
    say(sim, me, to, "Wait, one more thing.")  # typed while it still stands there: hold-2 keeps it this tick
    assert t["route"] is None and not replies(sim, n, to)
    return sim, me, t, n


def on_a_supply_run(rule=True, spent=0):
    """The second lost answer (ticks 187 and 188): a supply run comes due on the listener's own turn, in the tick the
    line lands, so the listening hold finds an override running and stands aside. The run is the engine's own.
    `spent`: lines said to the listener and answered first, each one of its spoken calls for the day."""
    for seed in range(1, 30):
        sim, me, to = body_with_company(Next("carry_on"), seed=seed)
        ag = sim.state["agents"]
        for t in (o for o in ag if o["id"] != me and not o["asleep"] and o["place"] == ag[me]["place"]):
            need = next(iter(sim._trade_needs(t)), None)
            b = sim._supplier(t, need) if need else None
            if b is None or b["asleep"] or sim._dest(b) == t["place"] or b["id"] == me:
                continue
            if not rule:
                no_rule(sim)
            if spent:
                sim._trade_due = lambda a: None  # no run cuts in while the calls are spent
                ag[me]["plan"] = [{"activity": ag[me]["activity"], "start_h": 0, "end_h": 24}]  # the body stays too
                for _ in range(spent):
                    say(sim, me, t["id"], "Hello again.")
                    sim.step([])
                del sim._trade_due
                day = sim.state["tick"] // TICKS_PER_DAY
                assert t["calls"]["spoken"] == spent and t["calls"]["day"] == day
                assert not t["asleep"] and t["place"] == ag[me]["place"] and t["route"] is None
                b = sim._supplier(t, need)
                assert b is not None and not b["asleep"] and sim._dest(b) != t["place"]
            if (it := t["intent"]) is not None:
                sim._emit("intent_dropped", "rule", t["id"], {"i": it["i"], "why": "replaced"}, [it["event"]])
                sim._intent_clear(t)
            sim._agenda_clear(t, "supply run fixture")
            t["supplied"], t["trade_try"] = {}, {}  # nothing bought today or yesterday, and no try used up
            t["plan"] = [{"activity": t["activity"], "start_h": 0, "end_h": 24}]  # its own day keeps it here
            n = len(sim.events)
            say(sim, me, t["id"], "Any news today?")
            due = [e for e in sim.events[n:] if e.kind == "trade_due" and e.actor == t["id"]]
            assert due and t["override"]["do"] == "trade" and t["override"]["event"] == due[0].id  # the run, not a hold
            assert t["route"] is None
            return sim, me, t, n
    raise AssertionError("no listener with a supply run to make")


@pytest.mark.parametrize("case", [after_a_leave, on_a_supply_run])
def test_the_one_spoken_to_answers_before_it_sets_off(case):
    sim, me, t, n = case()
    place, check = t["place"], Checker(sim)
    assert not check.step([])  # the answer's tick
    reply, = replies(sim, n, t["id"])
    assert reply.data["with"] == me and reply.data["says"] and "apart" not in reply.data
    assert t["place"] == place and not set_off(sim, n, t["id"])  # it stood there to say it
    assert sim.events[reply.parents[0]].data.get("typed", {}).get("withheld") != "apart"
    m = len(sim.events)
    assert not check.step([])
    assert set_off(sim, m, t["id"]) and t["route"] is not None  # then it goes, on the step that was running
    assert not answer_violations(sim.events)


@pytest.mark.parametrize("case", [after_a_leave, on_a_supply_run])
def test_without_the_rule_both_answers_are_lost_and_the_invariant_says_so(case):
    """Not vacuous: the same two worlds on the engine as it was. The listener walks off in the answer's tick and the
    answer is marked `apart`, which the body's view leaves the words out of."""
    sim, me, t, n = case(rule=False)
    sim.step([])
    reply, = replies(sim, n, t["id"])
    assert reply.data["apart"] is True and set_off(sim, n, t["id"]) and t["route"] is not None
    bad = answer_violations(sim.events)
    assert len(bad) == 1 and f"event {reply.id}: an answer said out of reach" in bad[0]


@pytest.mark.parametrize("rule", [True, False])
def test_bedtime_waits_for_the_answer_too(rule):
    """Found by a day of play on seed 2 once the invariant was in: bedtime came in the tick after the line, the
    listener walked home unanswering, and answered from there three ticks on. Bedtime takes no turn, so nothing in
    the act step could hold it. Now it takes that one turn as any other, answers where it stands, and goes to bed."""
    sim, me, to = body_with_company(Next("carry_on"))
    if not rule:
        no_rule(sim)
    sim._trade_due = lambda a: None
    t = sim.state["agents"][to]
    place, n = t["place"], len(sim.events)
    assert place != t["home"]
    say(sim, me, to, "Good night, then.")
    t["sleep_tick"] = sim.state["tick"]  # its bedtime is the answer's tick
    sim.step([])
    if not rule:  # the engine as it was: off home, and no answer this tick
        assert set_off(sim, n, to) and t["route"]["to"] == t["home"] and not replies(sim, n, to)
        return
    reply, = replies(sim, n, to)
    assert "apart" not in reply.data and t["place"] == place and not set_off(sim, n, to)
    sim.step([])
    walk, = set_off(sim, n, to)
    assert walk.data["activity"] == "home" and t["route"]["to"] == t["home"] and not answer_violations(sim.events)


def test_the_step_that_was_running_keeps_running_and_loses_only_the_tick():
    sim, me, t, n = on_a_supply_run()
    run = dict(t["override"])
    sim.step([])
    assert t["override"]["event"] == run["event"] and t["override"]["left"] == run["left"] - 1


def test_a_listener_whose_answer_is_never_asked_for_is_free_after_the_listening_hold():
    """The bound. Its answer isn't asked for (here: no call at all is made), so nothing lands. It stands for
    LISTEN_TICKS after the line, the listening hold's own length, and then goes on its run."""
    sim, me, t, n = on_a_supply_run()
    sim._maybe_deliberate = lambda a, occupancy: None
    place = t["place"]
    for _ in range(S.LISTEN_TICKS):
        sim.step([])
        assert t["place"] == place and t["route"] is None and not set_off(sim, n, t["id"])
    sim.step([])
    assert set_off(sim, n, t["id"]) and not replies(sim, n, t["id"])
    assert not answer_violations(sim.events)


def test_a_listener_with_no_spoken_call_left_today_is_not_held(monkeypatch, no_engine_155):
    """Steering 15:45Z: a line is answered at once only from the listener's SPOKEN_CALLS a day. Past them its answer
    waits its turn like any other occasion, so nothing holds it: it goes on its run in the next tick. The hold reads
    the cap the answer reads. With one call left it stays and answers, as ever."""
    sim, me, t, n = on_a_supply_run(spent=S.SPOKEN_CALLS)
    assert not sim._spoken_left(t) and not sim._owes_answer(t) and t["occasion"]["why"] == "spoken"
    t["cooldown_until"] = 0  # so its answer is asked for on its next turn after all, as an ordinary occasion
    check = Checker(sim)
    assert not check.step([])
    reply, = replies(sim, n, t["id"])
    assert set_off(sim, n, t["id"]) and t["route"] is not None and reply.data["apart"] is True
    # the log invariant counts the day's answers and has nothing to say; with the cap out of its sight it would
    assert not answer_violations(sim.events)
    with monkeypatch.context() as mp:
        mp.setattr(invariants, "SPOKEN_CALLS", S.SPOKEN_CALLS + 1)
        assert len(answer_violations(sim.events)) == 1
    sim, me, t, n = on_a_supply_run(spent=S.SPOKEN_CALLS - 1)
    assert sim._spoken_left(t) and sim._owes_answer(t)
    place = t["place"]
    sim.step([])
    reply = replies(sim, n, t["id"])[-1]
    assert "apart" not in reply.data and t["place"] == place and not set_off(sim, n, t["id"])


def chatty_day_and_a_half(seed):
    """A body that greets whoever is in reach every third tick, from midday of day 0 to the end of day 1: enough
    lines to spend a listener's spoken calls well before the day turns."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(True)
    sim = S.Sim(seed, 30, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    me = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
              and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in S.WORKPLACE)
    check = Checker(sim)
    assert not check.step([{"kind": "possess", "agent": me}])
    for i in range(TICKS_PER_DAY * 3 // 2):
        near = [o["id"] for o in ag if o["id"] != me and sim.reach(ag[me], o) and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": near[0], "text": "Good day to you."}] if near and i % 3 == 1 else []
        assert not check.step(acts), (seed, sim.state["tick"])
    return sim


def test_a_listener_out_of_calls_as_the_day_turns_was_free_to_go(monkeypatch, no_engine_155):
    """Found by the contract-1 thread on this rule's diff, 2026-12-03 22:09Z. A listener with no spoken call left is
    spoken to in the day's last ticks. Nothing holds it (the test above), so it walks off. Then the day turns, its
    calls are new, and its answer is asked for at once and said from where it now is, inside LISTEN_TICKS of the
    line. The invariant counts the answers of the day it set off on, so this is no breach; counted on the day the
    answer was asked for, as it first was, it read as one."""
    found = 0
    for seed in range(1, 9):
        ev = chatty_day_and_a_half(seed).events
        for r in (e for e in ev if e.kind == "reply" and e.data.get("apart")):
            asked = ev[r.parents[0]]
            line = ev[asked.parents[0]]
            walks = [e for e in ev[line.id + 1:r.id] if e.kind == "activity" and e.actor == r.actor and "from" in e.data]
            if line.kind != "said" or r.tick - line.tick > S.LISTEN_TICKS or not walks \
                    or line.tick // TICKS_PER_DAY == r.tick // TICKS_PER_DAY:
                continue
            found += 1
            day = line.tick // TICKS_PER_DAY
            assert all(w.tick // TICKS_PER_DAY == day for w in walks)  # it set off before the day turned
            assert sum(1 for e in ev[:walks[0].id] if e.kind == "mind_answer" and e.actor == r.actor
                       and e.tick // TICKS_PER_DAY == day) >= S.SPOKEN_CALLS  # with none of that day's calls left
            assert not any(e.kind == "mind_answer" and e.actor == r.actor and e.tick // TICKS_PER_DAY == day + 1
                           for e in ev[:asked.id])  # and this answer is the new day's first
            assert not answer_violations(ev)
            with monkeypatch.context() as mp:
                mp.setattr(invariants, "SPOKEN_CALLS", 10 ** 6)  # with the cap out of its sight it would speak up
                assert any(f"event {r.id}:" in v for v in answer_violations(ev))
    assert found, "no answer across a day's turn on seeds 1 to 8"


def test_an_answer_out_of_reach_because_the_body_walked_off_is_still_the_bodys_doing():
    """The rule holds the one spoken to, not the speaker. A body that walks off before the answer still gets it
    marked `apart`, and the invariant has nothing to say: the one who answered never moved."""
    sim, me, to = body_with_company(Next("carry_on"))
    t, b = sim.state["agents"][to], sim.state["agents"][me]
    sim._trade_due = lambda a: None
    n = len(sim.events)
    say(sim, me, to, "Hello there.")
    away = next(p for p in sim.map["places"] if p not in (b["place"], t["place"]))
    sim.step([{"kind": "act", "action": "go_to", "place": away}])
    reply, = replies(sim, n, to)
    if reply.data.get("apart"):  # where the body's turn comes before the listener's, it is gone by the answer
        assert not set_off(sim, n, to) and not answer_violations(sim.events)
    assert not answer_violations(sim.events)


def test_a_body_the_player_takes_is_not_held_by_a_line_it_was_given():
    sim, me, to = body_with_company(Next("carry_on"))
    t = sim.state["agents"][to]
    say(sim, me, to, "Hello there.")
    assert sim._owes_answer(t)
    sim._player({"kind": "possess", "agent": to})
    assert sim._possessed(t) and not sim._owes_answer(t)


def test_nobody_is_held_in_a_world_with_no_player():
    sim = S.Sim(4, 20, StubMind())
    sim.run_until(TICKS_PER_DAY)
    assert not any(e.kind in ("said", "offered") for e in sim.events)
    assert not any(sim._owes_answer(a) for a in sim.state["agents"])


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_day_of_play_with_relay_holds_every_invariant_and_replays(seed):
    sim = session(seed, relay=True, check=True)
    said = [e for e in sim.events if e.kind == "said"]
    assert said and not answer_violations(sim.events)
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


# ---------------------------------------------------------------- say-3c: a long reply ends on a whole sentence
ANSA = ("You've already asked me about the bridge, Mimi. I've heard no word about it. As for you, I don't have "
        "anything to give, and I won't be spreading more rumors.")  # the playtest's event 3018, as the mind wrote it


def test_the_testers_line_ends_on_a_whole_sentence():
    assert len(ANSA) == 157 and S.REPLY_MIN_SENTENCE == 40
    got = S.clip_reply(ANSA)
    assert got == "You've already asked me about the bridge, Mimi. I've heard no word about it."
    assert "…" not in got and "won't be" not in got


def test_a_sentence_end_too_early_to_keep_is_still_cut_at_a_word():
    early = "No. " + "I will walk with you to the market and we can look at the stalls together before evening " * 2
    got = S.clip_reply(early)
    assert got.endswith("…") and len(got) <= S.SAY_MAX and early.startswith(got[:-1])
    kept = "x" * 38 + ". " + "y" * 120  # a sentence end at 39: one short of the 40 it takes
    assert S.clip_reply(kept).endswith("…") and S.clip_reply("x" + kept) == "x" * 39 + "."


def test_the_answer_reaches_the_log_whole_sentenced():
    class Long(Next):
        def decide(self, req):
            if req.kind == "answer":
                return MindReply(json.dumps({"says": ANSA, "next": "carry_on"}), "t", {}, "stop")
            return super().decide(req)
    sim, me, to = body_with_company(Long("carry_on"))
    n = len(sim.events)
    say(sim, me, to, "Any word about the bridge?")
    sim.step([])
    reply, = replies(sim, n, to)
    assert reply.data["says"] == "You've already asked me about the bridge, Mimi. I've heard no word about it."
