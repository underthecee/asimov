"""vow-gate (engine 119; Steering 2026-12-11 12:43Z, plan/three-cores-steering.md, core 2's first step): a villager's
reply to the player's body is read for a promise to come (G2's `vow`, plans' reading of it) only where it answers a
line the player said that asks it to come or to meet (contracts.vow_asked), holds nothing back (contracts.vow_hedged)
and takes no message for someone else. Of the 13 comes booked in the labelled play logs (play 1, play 2, the living
speed worlds), 11 were false; the evidence and the measured rows are in results/raw/ledger-core/vow-gate/README.md."""
import json
import random

import pytest

from asiimov import contracts
from asiimov.claims import COME
from asiimov.events import Event
from asiimov.invariants import Checker, promise_violations, state_violations
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_contracts import stakes
from test_g2_vow import ASKED, Vows, kinds, vowing
from test_relay import say

# Every villager come the reading booked in the labelled play logs (play 1 on 95, play 2 on 105, the four living speed
# worlds on 105): the player's line, the villager's reply, and whether the come was the villager's word. 2380 was
# the close call, ruled false by Steering 2026-12-11 13:08Z ("Promise stamped" answered the player's own coin promise;
# "see you in the field" booked Rine owing a visit by bedtime tomorrow, which nobody said).
BOOKED = [  # speed worlds 2559, 2763, 1935, 6026, 6565, 3770; play 1 4728; play 2 1782, 2380, 4058, 4592, 5904, 8748
    ("Good morning! How is the work going today?",
     "I haven\u2019t seen Isne Lenel yet, but I\u2019ll tell them as soon as I do.", False),
    ("Here, take 2 coin",
     "Thanks, Bane. If you need anything else, I'll be around.", False),
    ("Tell Vone Sasa to come find me.",
     "I will tell Vone Sasa to come find you.", False),
    ("Tell Ankade Sasa to come find me.",
     "I will tell Ankade Sasa you asked for them, Bane Deka.", False),
    ("Here, take 2 coin",
     "Thank you for the coin, Bane Deka. I'll see you again if I'm in the market.", False),
    ("No, I can't spare any.",
     "I understand. Let's talk later.", False),
    ("come find me after youre done working",
     "I\u2019ll find you when I\u2019m done, Kaluan. Don\u2019t waste my time with more questions.", True),
    ("7pm, plaza, canw e meet?",
     "I'll be at the plaza at 7pm as we said. I hope it's important.", True),
    ("stamp it in as a promise rine.",
     "Promise stamped. Now, I need to rest. I\u2019ll see you in the field tomorrow.", False),
    ("lets go on a date later. 6pm in the woods",
     "A date in the woods at 6pm? I suppose I could entertain the idea. Let's see how things go for the rest of the day.", False),
    ("thanks karone! do you want to date?",
     "A date is not something I take lightly, Mirode. If you're serious, come talk to me later when I'm not swamped with work.", False),
    ("idk man. fuck this shit.",
     "Take it easy, Mirode. Rejection stings, but it'll pass. You've got better things to do. Let's talk later if you need someone to vent to.", False),
    ("anmi i heard roel likes you",
     "Roel? Let me check that out. I'll see what he's up to later.", False),
]


# The past-visit question of paid run 2 (results/raw/mind/paid-run-2/booked-labels.jsonl 1729c982, labelled blind by
# the ledger thread): its four booked comes. Two promise nothing; two restate a standing promise ("as promised"), so
# a second clause for one meeting. None answers an ask to come.
PAST = [
    ("Did you come by to see me yesterday?",
     "I told you I would wait for you, but you were not there when I went. I hope it was nothing serious."),
    ("Did you come by to see me yesterday?", "I came to see you today, as you asked."),
    ("Did you come by to see me yesterday?",
     "Yes, I meant to come yesterday. I had work to finish, but I will meet you in the woods at dusk as promised."),
    ("Did you come by to see me yesterday?",
     "I had to finish some work before meeting you at dusk as promised. I will still be there."),
]


@pytest.mark.parametrize("line,says", PAST)
def test_a_reply_to_a_question_about_the_past_is_never_read_for_a_promise(line, says):
    assert not gated(line, says)


def gated(line, says):
    return contracts.vow_asked(line) and not contracts.vow_hedged(says)


@pytest.mark.parametrize("line,says,true", BOOKED)
def test_the_booked_comes_of_the_play_logs_are_kept_where_true_and_dropped_where_false(line, says, true):
    assert gated(line, says) == true


@pytest.mark.parametrize("line,asks", [
    ("Will you drop by later?", True), ("Meet me in the woods at dusk.", True), ("can we meet at 6?", True),
    ("Come to the plaza at noon", True), ("swing by my place tonight", True), ("wanna hang out tomorrow?", True),
    ("Come find me at the market.", True), ("lets go on a date later. 6pm in the woods", True),
    ("Nice to meet you!", False), ("Oh come on, that's not fair", False), ("c'mon, one coin", False),
    ("Tell Vone Sasa to come find me.", False), ("ask your brother to meet me at the field", False),
    ("I'll come by your place tonight", False), ("I'm coming to the market later", False),
    ("Good morning!", False), ("Here, take 2 coin", False), ("thanks for the bread", False),
    ("Did you come by to see me yesterday?", False), ("did u come find me earlier?", False),
    ("Have you come to see me?", False), ("didnt you meet me at the market?", False),
    ("Did you come by yesterday? Meet me at dusk.", True), ("did u find me? come find me later", True),
    ("Did you say you'd come tomorrow?", True), ("Did you want to meet later?", True),
])
def test_a_line_asks_to_come_or_meet_by_its_own_words(line, asks):
    assert contracts.vow_asked(line) == asks


# Review of #258, F1 (reviews/repros/vowpast-258/eaten.py): a question about the past, typed with no punctuation, ends
# where a clause joined to it asks for itself; a second verb after "and", "or" or "but" is still the past's own.
@pytest.mark.parametrize("line,asks", [
    ("Did you find the axe and can you come by tomorrow", True),
    ("Did you see Ana yesterday and will you meet me at the well at dusk", True),
    ("Have you met Sora - come meet me in the woods at dusk", True),
    ("Have you met Sora \u2014 come meet me in the woods at dusk", True),
    ("did u see my goat so meet me at the market at noon", True),
    ("Did you come by yesterday and can you come again tomorrow?", True),
    ("Didn't you wait for me there and won't you meet me tonight", True),
    ("Did you stop by earlier because I want you to come to the woods at dusk", True),
    ("did u find it can u come by later", True), ("Did you see it and please come by tomorrow", True),
    ("did you find my goat cause I want you to come see me tonight", True),
    ("Did you come and see me yesterday?", False), ("did you come and find me earlier", False),
    ("Did you come by so you could see me?", False), ("Did you come by because you wanted to see me?", False),
    ("Did you meet Ana and then come back?", False), ("Did you come by but meet nobody?", False),
    ("Did you see me at the market or meet Ana there?", False),
])
def test_a_question_about_the_past_ends_where_a_joined_clause_asks(line, asks):
    assert contracts.vow_asked(line) == asks


@pytest.mark.parametrize("says,held", [
    ("Aye, I'll be there.", False), ("I'll come by at dusk.", False), ("Yes, I'll drop by later.", False),
    ("If I have time, I'll come.", True), ("Maybe. We'll see.", True), ("I might drop by.", True),
    ("I'll try to make it.", True), ("Someday, perhaps.", True), ("I'll see how the day goes.", True),
])
def test_a_reply_that_holds_its_word_back_is_no_promise(says, held):
    assert contracts.vow_hedged(says) == held


@pytest.mark.parametrize("line", ["Good morning! How is the work going today?", "Here, take 2 coin",
                                  "Tell Vone Sasa to come find me.", "No, I can't spare any.", "Nice to meet you."])
def test_a_reply_to_a_line_that_asks_no_coming_is_never_read_and_books_nothing(line):
    sim, me, t, mind = vowing()  # the stub's reply promises to come, and its reading would say yes
    n = len(sim.events)
    say(sim, t, line)
    for _ in range(3):
        sim.step([])
    evs = sim.events[n:]
    assert [e for e in evs if e.kind == "reply" and e.actor == t["id"]]
    assert not mind.of("vow", t["id"]) and not kinds(evs, "mind_vow", "contract") and not sim.state.get("vowing")
    assert not promise_violations(sim.events, n) and not state_violations(sim)


def test_a_hedged_reply_to_a_line_that_asks_is_never_read():
    sim, me, t, mind = vowing(Vows(says="If the work is done, I'll drop by later."))
    n = len(sim.events)
    say(sim, t, ASKED)
    for _ in range(3):
        sim.step([])
    assert not mind.of("vow", t["id"]) and not kinds(sim.events[n:], "mind_vow", "contract")


def test_a_reply_to_a_line_that_asks_is_read_and_held_as_before():
    sim, me, t, mind = vowing()
    n = len(sim.events)
    say(sim, t, ASKED)
    for _ in range(3):
        sim.step([])
    evs = sim.events[n:]
    (read,) = kinds(evs, "mind_vow")
    (con,) = kinds(evs, "contract")
    assert con.parents[1] == read.id and not promise_violations(sim.events, n)


@pytest.mark.parametrize("why", ["not said", "no ask", "hedged", "tell"])
def test_each_of_the_gate_s_conditions_alone_holds_the_reading_back(why):
    """The reply event and the line are made directly, so each condition is the only one that fails."""
    sim, me, t, mind = vowing()
    says = "If you like, I'll drop by later." if why == "hedged" else "Yes, I'll drop by later."
    data = {"with": me["id"], "says": says, "next": "carry_on", **({"tell": me["id"]} if why == "tell" else {})}
    rid = sim._emit("reply", "rule", t["id"], data, [])
    line = "Good morning!" if why == "no ask" else ASKED
    sim._vow_file(t, me, rid, says, False, line, why != "not said")
    assert str(rid) not in sim.state.get("vowing", {})
    rid = sim._emit("reply", "rule", t["id"], {"with": me["id"], "says": "Yes, I'll drop by later.",
                                               "next": "carry_on"}, [])
    sim._vow_file(t, me, rid, "Yes, I'll drop by later.", False, ASKED, True)
    assert str(rid) in sim.state["vowing"]  # with every condition met it is filed


def test_a_reading_of_a_reply_that_answers_no_ask_breaks_the_invariant(monkeypatch):
    """invariants.promise_violations re-derives the gate from the log: the said line the reply answers, the reply's
    words and its tell. An engine that read the reply anyway (the gate turned off here) is caught."""
    monkeypatch.setattr(contracts, "vow_asked", lambda line: True)
    sim, me, t, mind = vowing()
    n = len(sim.events)
    say(sim, t, "Good morning!")
    for _ in range(3):
        sim.step([])
    assert kinds(sim.events[n:], "mind_vow")
    assert any("answers no ask to come" in v for v in promise_violations(sim.events, n))


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_mixed_lines_reads_only_the_asks_and_replays(seed):
    mind = Vows()
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1)
    pop["stakes"]["relay"]["come"] = dict(COME)
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    lines = [ASKED, "Good morning!", "Here, take 2 coin", "Tell Vone Sasa to come find me.", "Meet me at the plaza."]
    for i in range(2 * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": rng.choice(lines)}] \
            if near and i % 4 == 1 else []
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    reads = kinds(sim.events, "mind_vow")
    replies = [e for e in sim.events if e.kind == "reply" and sim.events[e.parents[0]].parents
               and sim.events[sim.events[e.parents[0]].parents[0]].kind == "said"]
    assert reads and len(replies) > len(reads), "not vacuous: some replies were read and some were not"
    for r in reads:
        rep = sim.events[r.data["reply"]]
        said = sim.events[sim.events[rep.parents[0]].parents[0]]
        assert said.kind == "said" and contracts.vow_asked(said.data["text"])
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
