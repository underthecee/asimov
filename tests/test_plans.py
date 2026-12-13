"""plans-1 (engine 83; plan/plans-from-words.md, joon 2026-12-09 01:53Z): in a world whose contracts stake holds `plans`,
the `vow` reading sees the player's line and the villager's reply and fills a promise to come's place and time; the
engine checks each slot, holds them on the `come` clause (`place`, `at`), and carries it out: the villager is at the
place at the time and waits an hour. A world without `plans` is 82's, engine name aside (tests/test_g2_vow.py)."""
import collections
import json
import random
import re

import pytest

from asiimov import contracts, llm
from asiimov.claims import COME
from asiimov.contracts import PLAN_DAY, PLAN_TIME, PLAN_WAIT
from asiimov.events import Event
from asiimov.invariants import Checker, Debts, contract_violations, promise_violations, state_violations
from asiimov.memory import prompt_hash
from asiimov.minds import MindReply, MindRequest, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_contracts import pair, stakes
from test_g2_vow import Vows, kinds
from test_relay import say

LINE = "Meet me in the woods at dusk."
SAYS = "Sure, I'll see you there."
DUSK = 108


# the tests' short names for a day and a time of day
WHEN = {"today at dusk": ("today", "dusk"), "today at noon": ("today", "noon"), "tomorrow morning": ("tomorrow", "morning"),
        "tomorrow at noon": ("tomorrow", "noon"), "a later day at dusk": ("a later day", "dusk"),
        "tomorrow": ("tomorrow", "no time said"), "a later day": ("a later day", "no time said"), "this afternoon": ("today", "afternoon"), "tonight": ("today", "night")}


# R3 (engine 120): a reading's day and time of day are held only where the words carry them, so each test says a
# line that carries the day and time its reading reads (LINE carries dusk, today being plans' default)
LINES = {"today at noon": "Meet me in the woods at noon.", "tomorrow morning": "Meet me in the woods tomorrow morning.",
         "tomorrow at noon": "Meet me in the woods tomorrow at noon.", "tomorrow": "Meet me in the woods tomorrow.",
         "a later day at dusk": "Meet me in the woods at dusk some other day.",
         "a later day": "Meet me in the woods some other day.", "this afternoon": "Meet me in the woods this afternoon.",
         "tonight": "Meet me in the woods tonight.", "morning": "Meet me in the woods in the morning."}


# the played worlds' days and times, as the lines say them and as a reading that reads them right reads them
SAID_WHEN = {"at dusk": ("today", "dusk"), "this afternoon": ("today", "afternoon"), "tonight": ("today", "night"),
             "tomorrow at noon": ("tomorrow", "noon"), "in the morning": ("today", "morning"),
             "some other day": ("a later day", "no time said")}


class Plans(Vows):
    """The stub, whose `vow` readings read a promise to come with this place and time; `line` is a player's line
    that carries them (LINES)."""

    def __init__(self, where="woods", when="today at dusk", says=SAYS, reads="yes", line=None):
        super().__init__(says, reads)
        self.where = where
        self.day, self.time = WHEN.get(when, ("today", when))
        self.line = line or LINES.get(when, LINE)

    def decide(self, req):
        reply = super().decide(req)  # the stub's, which records the request
        if req.kind == "vow" and "where" in req.view["vow"]:
            out = {"come": self.reads, "where": self.where or req.view["vow"]["where"][0], "day": self.day, "time": self.time}
            return MindReply(json.dumps(out), "reader", {"temperature": 0}, "stop")
        return reply


def planning(mind=None, plans=1, mine=0):
    sim, me, t, mind = pair(mind=mind or Plans(), propose=1, vows=1, **({"plans": 1} if plans else {}),
                            **({"plans_mine": 1} if mine else {}))
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    return sim, me, t, mind


def planned(sim, me, t, free=True):
    """The body says LINE; the villager answers; the reading lands. The villager is then let go, with a nature that
    always means to keep its word. Returns the clause the state holds, or None."""
    n = len(sim.events)
    say(sim, t, getattr(sim.mind, "line", LINE))
    for _ in range(3):
        sim.step([])
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    if free:
        t["override"], t["traits"]["honesty"] = None, 2000
    recs = sim._between(t["id"], me["id"])
    return recs[0]["clauses"][0] if recs else None


def run_to(sim, tick, acts=None):
    n = len(sim.events)
    while sim.state["tick"] < tick:
        sim.step((acts or {}).get(sim.state["tick"], []))
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    return sim.events[n:]


def test_the_reading_sees_the_line_and_the_reply_and_answers_three_listed_fields():
    sim, me, t, mind = planning()
    planned(sim, me, t)
    (req,) = mind.of("vow", t["id"])
    where = [f"wherever {me['name']} is", "market", "plaza", "woods", "field", "workshop", "somewhere not on this list"]
    assert req.view["vow"]["where"] == where and req.view["vow"]["day"] == list(PLAN_DAY) and req.view["vow"]["time"] == list(PLAN_TIME)
    assert req.prompt == contracts.plan_prompt(t["name"], me["name"], LINE, SAYS, where)
    assert f'{me["name"]} said to {t["name"]}: "{LINE}"\n{t["name"]} answered: "{SAYS}"' in req.prompt
    b = llm.LLMMind("http://x", "m", temperature=0.7).body(MindRequest("vow", 1, 0, req.prompt, prompt_hash(req.prompt),
                                                                       req.view))
    schema = b["response_format"]["json_schema"]["schema"]
    assert b["temperature"] == 0 and list(schema["properties"]) == ["come", "where", "day", "time"] == schema["required"]
    assert schema["properties"]["where"]["enum"] == where and schema["properties"]["time"]["enum"] == list(PLAN_TIME)


def test_meet_me_in_the_woods_at_dusk_is_a_come_with_that_place_and_time_and_is_kept_there():
    sim, me, t, mind = planning()
    c = planned(sim, me, t)
    day = sim.state["tick"] // TICKS_PER_DAY
    at = day * TICKS_PER_DAY + DUSK
    assert (c["kind"], c["place"], c["at"], c["due"]) == ("come", "woods", at, at + PLAN_WAIT)
    assert f"{t['name']} promised to meet me in the woods at dusk on Day {day + 1}" in " ".join(me["recent"])
    assert sim._own_promises(sim._own_facts(t["id"]), t) == [f"I promised to meet {me['name']} in the woods at dusk today."]
    assert sim._plan_state(t, me["id"]) == "yes: you meet them in the woods at dusk today"  # its answers' COME_STATE
    was = t["place"]
    evs = run_to(sim, at - 1, {at - 12: [{"kind": "act", "action": "go_to", "place": "woods"}]})
    (go,) = kinds(evs, "deliver_due")
    assert go.data["place"] == "woods" and go.actor == t["id"] and was != "woods"
    evs += run_to(sim, at + 2)
    (k,) = kinds(evs, "kept")
    assert k.actor == t["id"] and k.data["place"] == "woods" and "alone" not in k.data and go.id in k.parents
    assert k.tick <= at and t["place"] == "woods" == me["place"]
    assert f"{t['name']} met me in the woods, as they promised" in " ".join(me["recent"])
    assert not sim._between(t["id"], me["id"])


def test_it_waits_an_hour_alone_and_has_kept_its_word():
    sim, me, t, mind = planning()
    c = planned(sim, me, t)
    warm = sim._rel(me, t["id"])["affinity"]
    evs = run_to(sim, c["at"] + 1)
    (arr,) = [e for e in evs if e.kind == "arrive" and e.actor == t["id"] and e.data["place"] == "woods"]
    assert arr.tick == c["at"] and t["place"] == "woods" != me["place"]  # there at dusk; the body never set out
    evs = run_to(sim, c["due"] + 2)
    (k,) = kinds(evs, "kept")
    assert k.data["alone"] == 1 and k.tick == c["due"] + 1 and not kinds(evs, "breach")
    assert t["override"] is None or t["override"].get("vow") is None
    assert f"waited for {me['name']} in the woods at dusk on Day 1 as I promised, and {me['name']} didn't come" \
        in " ".join(t["recent"])
    assert sim._rel(me, t["id"])["affinity"] == warm  # step 2 prices a stand-up; step 1 changes nothing


def test_being_there_at_the_time_keeps_the_word_whatever_takes_it_away_within_the_hour():
    """Review of #183, F1: a step of its own mind's, or its bedtime walk, that replaces the wait on the hour's last
    tick doesn't turn a kept word into a breach."""
    sim, me, t, mind = planning()
    c = planned(sim, me, t)
    run_to(sim, c["due"] - 1)
    assert t["place"] == "woods" and t["override"]["vow"] is not None and c["at"] <= c["there"] <= c["at"] + 1
    t["override"] = {"do": "home", "target": None, "left": 12, "event": 0}  # something else takes it home
    evs = run_to(sim, c["due"] + 2)
    (k,) = kinds(evs, "kept")
    assert k.data["alone"] == 1 and not kinds(evs, "breach")


@pytest.mark.parametrize("when,why", [("tomorrow morning", "wakes late"), ("today at dusk", "early to bed")])
def test_a_time_it_sleeps_through_is_no_time(when, why):
    """Review of #183, F2: a slot the villager can't be up for, through its hour, is dropped like any unreal one."""
    sim, me, t, mind = planning(Plans(None, when))
    if why == "wakes late":
        t["rhythm"]["chronotype_min"] = 120  # up at 08:30 at the earliest: 08:00 is slept through
    c0 = sim.state["tick"]
    say(sim, t, mind.line)
    t["sleep_tick"] = c0 + 20 if why == "early to bed" else t["sleep_tick"]  # in bed before dusk's hour is out
    for _ in range(3):
        sim.step([])
    c = sim._between(t["id"], me["id"])[0]["clauses"][0]
    if why == "wakes late":  # plan-hours: held at the nearest hour of the morning it is up for, still "the morning"
        lo, hi = contracts.PLAN_WINDOW["morning"]
        assert c["time"] == "morning" and PLAN_TIME["morning"] < c["at"] % TICKS_PER_DAY < hi and sim._plan_awake(t, c["at"], None)
        assert "in the morning on Day" in t["recent"][-2]  # R4: the line said back is noted after the promise
        assert t["recent"][-1].endswith('"Then I\'ll come and find you tomorrow morning."')
    else:  # no hour of dusk is left today: it is tomorrow's dusk (plans-1c, Review of #189, F1)
        lo, hi = contracts.PLAN_WINDOW["dusk"]
        assert c["time"] == "dusk" and c["at"] // TICKS_PER_DAY == c0 // TICKS_PER_DAY + 1 and lo <= c["at"] % TICKS_PER_DAY < hi
        # the move is visible (Steering 2026-12-09 05:40Z): both sides' notes name the held day
        day = f"at dusk on Day {c['at'] // TICKS_PER_DAY + 1}"
        assert day in t["recent"][-2] and any(day in x for x in me["recent"]), (t["recent"][-2:], me["recent"][-3:])
        # R4: and said back, as speech: tomorrow's dusk, at once
        assert t["recent"][-1].endswith('"Then I\'ll come and find you at dusk tomorrow."')


def test_a_time_of_day_whose_hour_has_passed_is_tomorrows():
    """plan-hours, plans-1c (Steering 2026-12-09 04:01Z): "in the morning" said after the morning is tomorrow's."""
    sim, me, t, mind = planning(Plans("woods", "morning"))
    assert sim.state["tick"] % TICKS_PER_DAY > PLAN_TIME["morning"]
    c = planned(sim, me, t)
    assert c["at"] // TICKS_PER_DAY - sim.state["tick"] // TICKS_PER_DAY == 1 and c["time"] == "morning" and c["place"] == "woods"


def test_a_time_said_inside_its_own_window_is_todays():
    """Review of #189, F1: passed is no hour of the window left today, not the usual hour gone by."""
    sim, me, t, mind = planning(Plans(None, "dusk"))
    while sim.state["tick"] < 108:  # said after 18:00, dusk's usual hour; its window runs to 19:00
        sim.step([])
    t["sleep_tick"], me["sleep_tick"] = max(t["sleep_tick"], 170), 400
    n = len(sim.events)
    planned(sim, me, t)
    run_to(sim, 116)
    (c,) = [e.data["clauses"][0] for e in sim.events[n:] if e.kind == "contract"]
    assert c["time"] == "dusk" and 108 < c["at"] < 114, c
    assert kinds(sim.events[n:], "kept") and not kinds(sim.events[n:], "breach")  # and, together then, it is kept (F2)


def test_the_two_together_within_the_hour_have_met_where_no_place_was_named():
    """Review of #189, F2: a time with no place is kept by being together then, whatever step the villager is on."""
    sim, me, t, mind = planning(Plans(None, "today at dusk"))
    c = planned(sim, me, t)
    acts = {}
    while sim.state["tick"] < c["at"] - 1:  # the villager is kept beside the body on another step
        t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 30}
        sim.step(acts.get(sim.state["tick"], []))
    evs = run_to(sim, c["due"] + 2)
    (k,) = kinds(evs, "kept")
    assert c["at"] <= k.tick <= c["due"] and "alone" not in k.data and not kinds(evs, "breach")


def test_a_place_is_held_only_when_the_words_name_it():
    """plans-1c: the engine's own check on the reading's place (words read 3: 6 of 22 off-map places read as listed)."""
    named = contracts.plan_named
    assert named("woods", "Meet me in the woods at dusk.", "Sure.") and named("field", "", "I'll be by the fields.")
    assert named("market", "come by", "The Market, then.") and not named("market", "Meet me at the docks.", "I'll come.")
    assert not named("market", "Meet me at the bridge on market day.", "Market day at the bridge, I'll be there.")
    assert not named("field", "Meet me on the battlefield.", "") and not named("woods", "", "")
    sim, me, t, mind = planning(Plans("market"))  # the reading says the market; LINE and SAYS name the woods alone
    c = planned(sim, me, t)
    assert "place" not in c and c["time"] == "dusk"
    (m,) = [e for e in sim.events if e.kind == "mind_vow"]
    assert m.data["line"] == LINE


def test_a_later_days_time_it_sleeps_through_takes_the_place_with_it():
    """Review of #184, F1: the woods tomorrow morning, slept through, isn't the woods now."""
    sim, me, t, mind = planning(Plans("woods", "tomorrow morning"))
    t["rhythm"]["chronotype_min"] = 400  # up after the morning is over
    say(sim, t, mind.line)
    for _ in range(3):
        sim.step([])
    # vow-hold: and nothing else is held in its stead (no come by bedtime tomorrow, kept anywhere)
    assert not sim._between(t["id"], me["id"]) and (t["override"] or {}).get("do") != "go"


def test_the_two_at_the_place_within_the_hour_have_met_whatever_step_the_villager_is_on():
    """Review of #183, F3: with its wait replaced, the body arriving within the hour is a meeting, never "alone"."""
    sim, me, t, mind = planning()
    c = planned(sim, me, t)
    run_to(sim, c["at"] + 1)
    t["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 30}  # another step holds it
    evs = run_to(sim, c["due"] + 2, {c["at"] - 9: [], c["at"] + 1: [{"kind": "act", "action": "go_to", "place": "woods"}]})
    (k,) = kinds(evs, "kept")
    assert "alone" not in k.data and c["at"] < k.tick <= c["due"] and me["place"] == "woods"
    assert f"{t['name']} met me in the woods, as they promised" in " ".join(me["recent"])


@pytest.mark.parametrize("when,tod", [("this afternoon", 90), ("tonight", 120)])
def test_the_afternoon_and_the_night_are_times_it_can_hold(when, tod):
    """plans-1b: words read 2's misses were times between 83's listed ones; they have a home now."""
    sim, me, t, mind = planning(Plans("woods", when))
    t["sleep_tick"] = sim.state["tick"] + 400
    c = planned(sim, me, t)
    assert c["place"] == "woods" and c["at"] == tod
    words = {90: "in the afternoon", 120: "at night"}[tod]
    assert f"{t['name']} promised to meet me in the woods {words} on Day 1" in " ".join(me["recent"])


def test_one_that_wouldnt_never_sets_out_and_has_broken_its_word_an_hour_after_the_time():
    sim, me, t, mind = planning()
    c = planned(sim, me, t)
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    evs = run_to(sim, c["due"] + 2)
    (b,) = kinds(evs, "breach")
    assert b.data["why"] == "wouldn't" and b.tick == c["due"] + 1 and not kinds(evs, "deliver_due", "kept")
    assert f"{t['name']} promised to meet me in the woods at dusk on Day 1 and didn't come" in " ".join(me["recent"])


@pytest.mark.parametrize("where,when,left", [
    ("woods", "no time said", "place, at once"),      # a place without a time: gone to at once
    ("woods", "today at noon", "tomorrow"),           # a time already past is tomorrow's (plans-1c)
    ("woods", "midnight", "place, at once"),          # nor is one the engine didn't list
    (None, "today at dusk", "time, no place"),        # a time without a place: it comes to find them then
    ("the moon", "today at dusk", "time, no place"),  # a place the map lacks is no place
    (None, "no time said", "67"),                     # neither: 67's promise to come by bedtime tomorrow
    ("market", "today at dusk", "time, no place"),    # a listed place the words don't name is no place (plans-1c)
    ("somewhere not on this list", "today at dusk", "time, no place"),  # the reading's way out for an off-map place
    ("woods", "a later day at dusk", "later_day"),    # vow-hold: a day the engine can't hold: words only, no promise
    ("woods", "tomorrow", "no_time"),                 # and so is a named place tomorrow with no time of day
    ("somewhere not on this list", "a later day at dusk", "later_day"),
    (None, "a later day", "later_day"),               # a later day with nothing else named: not 67's bedtime tomorrow
    (None, "tomorrow", "67"),                         # tomorrow with no place and no time: 67's promise
])
def test_a_slot_that_isnt_real_is_dropped_and_what_is_left_is_held(where, when, left):
    sim, me, t, mind = planning(Plans(where, when))
    c = planned(sim, me, t)
    if left in ("later_day", "no_time", "unheld"):
        # vow-hold (joon's play 2: "6pm in the woods" held as a come by bedtime tomorrow, kept elsewhere at 13:00): the
        # reading said yes, and the reply stands as words only
        (r,) = kinds(sim.events, "mind_vow")
        assert c is None and json.loads(r.mind["raw_output"])["come"] == "yes" and r.data["unheld"] == left
        assert contracts.plan_unheld(json.loads(r.mind["raw_output"]), mind.line,
                                     sim.events[r.data["reply"]].data["says"], None, None) == left
        assert "unsaid" not in r.data  # the words carry the day and time it read (R3)
        assert not [n for n in me["recent"] if "promised" in n]
        return
    made = next(e for e in sim.events if e.kind == "contract").tick
    if left == "67":
        assert "at" not in c and "place" not in c and c["due"] == t["sleep_tick"] + TICKS_PER_DAY
        assert f"{t['name']} promised to come and find me by bedtime on Day " in " ".join(me["recent"])
    elif left == "tomorrow":
        assert c["at"] == TICKS_PER_DAY + 72 and c["time"] == "noon" and (c.get("place") == "woods") == (where == "woods")
    elif left == "place, at once":
        assert c["place"] == "woods" and made < c["at"] <= made + 30 and c["due"] == c["at"] + PLAN_WAIT
        assert f"{t['name']} promised to meet me in the woods on Day 1" in " ".join(me["recent"])
        evs = run_to(sim, c["due"] + 2)
        assert kinds(evs, "kept")[0].data["alone"] == 1  # it went at once and waited
    else:
        assert "place" not in c and c["at"] == DUSK and c["due"] == DUSK + PLAN_WAIT
        assert f"{t['name']} promised to come and find me at dusk on Day 1" in " ".join(me["recent"])
        me["override"]["left"] = 400
        evs = run_to(sim, c["due"] + 2)
        (k,) = kinds(evs, "kept")  # it sought the body out at dusk, wherever it was
        assert "place" not in k.data and DUSK - 12 <= kinds(evs, "deliver_due")[0].tick <= k.tick <= DUSK + PLAN_WAIT


def test_a_world_without_plans_asks_67s_reading_and_holds_67s_clause():
    sim, me, t, mind = planning(plans=0)
    c = planned(sim, me, t)
    (req,) = mind.of("vow", t["id"])
    assert req.prompt == contracts.vow_prompt(t["name"], me["name"], SAYS) and set(req.view["vow"]) == {"reply", "to"}
    assert set(c) == {"by", "to", "kind", "what", "due", "state", "event"}


def test_fewer_plans_are_lost_to_sleep_in_the_villagers_own_day():
    """plan-hours (Steering 2026-12-09 03:46Z): of the times of day a village could be asked for, today and
    tomorrow, how many each villager sleeps through at 84's fixed hour, and how many are left with no hour at all."""
    lost = collections.Counter()
    for seed in (1, 2, 3):
        sim = Sim(seed, 30, StubMind(), genesis=generate_population(seed, 30))
        sim.run_until(TICKS_PER_DAY // 2)
        for a in sim.state["agents"]:
            for word, days in [(w, d) for w in contracts.PLAN_WINDOW for d in (0, 1)]:
                day = sim.state["tick"] // TICKS_PER_DAY + days
                if day * TICKS_PER_DAY + PLAN_TIME[word] > sim.state["tick"]:
                    lost["asked"] += 1
                    lost["fixed", word] += not sim._plan_awake(a, day * TICKS_PER_DAY + PLAN_TIME[word], "woods")
                    lost["own", word] += sim._plan_hour(a, day, word, "woods", sim.state["tick"] + 1) is None
    fixed, own = (sum(v for k, v in lost.items() if k[0] == x) for x in ("fixed", "own"))
    print(f"plans lost to sleep of {lost['asked']} asked: fixed hours {fixed}, own day {own}; {dict(lost)}")
    assert own * 3 < fixed and not lost["own", "morning"] and not lost["own", "dusk"], lost  # 79 and 25 of 720


def test_played_worlds_of_plans_hold_the_invariants_and_replay():
    seen = set()  # the readings and the held times of day, over the seeds
    for seed in (1, 2, 3):
        played(seed, seen)
    assert {"afternoon", "night", "a later day", ("held", "afternoon"), ("held", "night"), ("dropped", "day"),
            ("dropped", "time")} <= seen, seen


def played(seed, READ, mine=False):
    rng, read = random.Random(seed), []

    class Any(Plans):
        def decide(self, req):
            if req.kind == "vow":  # keyed on the prompt, so a replay's served reading is the same
                r = random.Random(req.prompt_hash)
                self.where, self.day, self.time = (r.choice(req.view["vow"][k]) for k in ("where", "day", "time"))
                said = [p for p in contracts.PLAN_PLACES if p in req.view["vow"]["line"]]
                if said and r.random() < .6:  # more often than not it reads the place the line names
                    self.where = said[0]
                when = [w for w in SAID_WHEN if w in req.view["vow"]["line"]]
                if when and r.random() < .6:  # and the day and time it names (R3: the others are mostly dropped)
                    self.day, self.time = SAID_WHEN[when[0]]
                read.append((req.agent_id, req.tick, self.day, self.time))
            return super().decide(req)
    # plans-1c: a place is held only when the words name it, so the lines name every place, and one the map lacks;
    # R3: and a day or a time of day only when they carry it, so the lines say the days and times the readings read
    lines = [f"Meet me {x} {w}." for x in contracts.PLAN_PLACES.values() for w in SAID_WHEN] + ["Meet me at the docks."]
    lines += ["Come and find me later."]  # vow-hold: words naming no place and no time keep 67's promise
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1, plans=1, **({"plans_mine": 1} if mine else {}))
    pop["stakes"]["relay"]["come"] = dict(COME)
    sim = Sim(seed, 30, Any(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck = Checker(sim)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(3 * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": rng.choice(lines)}] if near and i % 4 == 1 else \
            [{"kind": "act", "action": "go_to", "place": rng.choice(["woods", "plaza", "market"])}] if i % 37 == 0 else []
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    made = [e.data["clauses"][0] for e in sim.events if e.kind == "contract" and e.data.get("vow") is not None]
    for e in sim.events:  # plans-2a: what became of the player's halves
        if e.kind in ("kept", "breach") and sim.events[e.data["contract"]].data["clauses"][e.data["clause"]].get("mine"):
            READ.add("mine kept" if e.kind == "kept" else "mine broken")
    kept = kinds(sim.events, "kept")
    assert any("place" in c for c in made) and any("at" in c and "place" not in c for c in made)
    assert any("at" not in c for c in made) and kept and kinds(sim.events, "breach") is not None
    assert any(k.data.get("alone") for k in kept) or any(k.data.get("place") for k in kept)
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
    # plans-1b (Steering 2026-12-09 03:30Z): afternoon, night and another-day readings were made, and a clause's time
    # of day and day are those of a reading its villager gave, never one of another day
    READ.update(t for *_, t in read)
    READ.update(d for _, _, d, _ in read)
    words = set()
    for e in sim.events:
        if e.kind == "contract" and e.data.get("vow") is not None and "time" in e.data["clauses"][0]:
            # R3: the day and time the engine held, the reading's own with those its words don't carry dropped
            c, (rep, m) = e.data["clauses"][0], (sim.events[p] for p in e.parents)
            held, unsaid = contracts.plan_anchor(json.loads(m.mind["raw_output"]), m.data["line"], rep.data["says"],
                                                 (rep.tick % TICKS_PER_DAY) * 24 // TICKS_PER_DAY)
            words.add(c["time"])
            READ.update(("dropped", x) for x in unsaid)
            assert m.data.get("unsaid", []) == unsaid and held["time"] == c["time"] and held["day"] != "a later day" \
                and c["at"] // TICKS_PER_DAY - e.tick // TICKS_PER_DAY in ((1,) if held["day"] == "tomorrow" else (0, 1)), \
                (e.tick, c, held)
    READ.update(("held", w) for w in words)
    READ.update(("dropped", x) for e in sim.events if e.kind == "mind_vow" for x in e.data.get("unsaid", []))
    # every prompt line that names a meeting's place and time agrees with a clause the log holds for that villager
    # (Steering 2026-12-09 01:57Z): the place is the clause's, and the time and day are its `at`
    times = {v: k for k, v in contracts.PLAN_SAID.items()}
    spots = {v: k for k, v in contracts.PLAN_PLACES.items()}
    line = re.compile(r"(?:to meet|you meet|[Mm]et|waited for) (?:me|them|[A-Z]\w+ [A-Z]\w+) ((?:in|at) the \w+)"
                      r"(?: (in the morning|at noon|in the afternoon|at dusk|at night))?(?: (today|tomorrow|on Day (\d+)))?")
    seen = 0
    for req in sim.mind.reqs:
        day = req.tick // TICKS_PER_DAY
        held = [(c.get("place"), c["at"], c.get("time")) for e in sim.events if e.kind == "contract" and e.tick <= req.tick
                for c in e.data["clauses"] if "at" in c and req.agent_id in (c["by"], c["to"])]
        for spot, time, when, n in line.findall(req.prompt):
            want = None if not when else day if when == "today" else day + 1 if when == "tomorrow" else int(n) - 1
            ok = [at for place, at, word in held if place == spots.get(spot)
                  and (want is None or at // TICKS_PER_DAY == want
                       or (req.tick > at + PLAN_WAIT and want > at // TICKS_PER_DAY))  # missed: the same hour, a day on
                  and (not time or word == times[time])]
            assert ok, (req.kind, req.tick, spot, time, when, held)
            seen += 1
    assert seen > 20, "not vacuous: prompts named meetings"


# ---------------------------------------------------------------- plans-2a (engine 86): the player's half of a meeting
GO = [{"kind": "act", "action": "go_to", "place": "woods"}]


def halves(sim, me, t):
    """The open record between the two after LINE: (the villager's clause, the player's)."""
    v = planned(sim, me, t)
    (rec,) = sim._between(t["id"], me["id"])
    assert len(rec["clauses"]) == 2 and rec["clauses"][0] is v
    return v, rec["clauses"][1]


def test_a_meeting_at_a_place_my_line_names_is_my_word_too_and_meeting_keeps_both():
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    assert c == {**v, "by": me["id"], "to": t["id"], "mine": 1}
    con = next(e for e in sim.events if e.kind == "contract")
    assert con.data["clauses"][1]["mine"] == 1 and sim._own_promises(sim._own_facts(me["id"]), me) == [f"I promised to meet {t['name']} in the woods at dusk today."]
    warm = sim._rel(t, me["id"])["affinity"]
    evs = run_to(sim, v["due"] + 2, {v["at"] - 12: GO})
    theirs, mine = kinds(evs, "kept")
    assert (theirs.actor, mine.actor) == (t["id"], me["id"]) and mine.data["clause"] == 1 and "alone" not in mine.data
    assert theirs.tick == mine.tick <= v["due"] and not kinds(evs, "breach") and not sim._between(t["id"], me["id"])
    assert sim._rel(t, me["id"])["affinity"] > warm
    assert f"{me['name']} met me in the woods, as they promised" in " ".join(t["recent"])


def test_standing_a_villager_up_is_my_broken_word_and_meeting_them_by_the_next_day_makes_it_good():
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    warm = sim._rel(t, me["id"])["affinity"]
    evs = run_to(sim, v["due"] + 2)
    (k,), (b,) = kinds(evs, "kept"), kinds(evs, "breach")
    assert k.actor == t["id"] and k.data["alone"] == 1 and b.actor == me["id"] and b.tick == k.tick == v["due"] + 1
    assert (b.data["why"], b.data["clause"], b.data["to"], b.data["mend"]) == ("wouldn't", 1, t["id"], 1)
    assert sim._rel(t, me["id"])["affinity"] == warm - b.data["cost"] < warm
    assert t["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to me"
    assert f"{me['name']} promised to meet me in the woods at dusk on Day 1 and didn't come" in " ".join(t["recent"])
    assert sim.state["contracts"]["mending"] == [{"breach": b.id, "mine": 1}]
    t["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 60}  # it lingers in the woods
    evs = run_to(sim, v["due"] + 40, {v["due"] + 3: GO})
    (m,) = kinds(evs, "mended")
    assert m.actor == me["id"] and m.data["breach"] == b.id and len(m.parents) == 1
    assert f"broke:{me['id']}" not in t["beliefs"] and t["beliefs"][f"late:{me['id']}"] == f"{me['name']} came round late"
    assert m.data["back"] == b.data["cost"] // 2 and sim._rel(t, me["id"])["affinity"] >= warm - b.data["cost"] + m.data["back"]
    assert not sim.state["contracts"]["mending"]


def test_a_late_come_with_a_place_and_time_is_claimed_at_that_place_and_time():
    """Check 1 v4-7 at #244 (Steering 2026-12-11 09:45Z): a clause with `at` made good late is claimed, as its kept and
    broke claims are, at the place and time promised, never "by bedtime" (its due, an hour after `at`, is no slot)."""
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    run_to(sim, v["due"] + 2)
    t["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 60}  # it lingers in the woods
    evs = run_to(sim, v["due"] + 40, {v["due"] + 3: GO})
    (m,) = kinds(evs, "mended")
    (cl,) = [x for x in t.get("claims", []) if x["origin"] == m.id]
    assert cl["k"] == "late_come" and cl["x"] == "in the woods at dusk on Day 1", cl
    assert cl["what"] == f"{me['name']} promised to come to me in the woods at dusk on Day 1 and came late"


def test_a_stand_up_not_made_good_by_the_end_of_the_next_day_stays_broken():
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    evs = run_to(sim, v["due"] + 2)
    (b,) = kinds(evs, "breach")
    t["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 2 * TICKS_PER_DAY}  # kept apart
    evs += run_to(sim, 2 * TICKS_PER_DAY + 1)
    assert not sim.state["contracts"]["mending"] and not kinds(evs, "mended")
    t["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 60}
    me["sleep_tick"], t["sleep_tick"], t["asleep"] = sim.state["tick"] + 400, sim.state["tick"] + 400, False
    evs = run_to(sim, sim.state["tick"] + 40, {sim.state["tick"] + 1: GO})
    assert not kinds(evs, "mended") and f"broke:{me['id']}" in t["beliefs"]


def test_a_body_on_its_way_as_the_hour_ends_is_late_not_a_no_show():
    """Steering 2026-12-09 06:11Z: "late" only where the body reaches the place after the hour, the villager still
    there; a no-show is "wouldn't". The hour's verdict comes before the tick's steps, so that body is the one on
    its way to the place as the hour ends."""
    found = None
    for back in range(1, 12):  # set out later and later, until the body arrives on the tick the hour is over
        sim, me, t, mind = planning(mine=1)
        v, c = halves(sim, me, t)
        evs = run_to(sim, v["due"] + 3, {v["due"] - back: GO})
        b = kinds(evs, "breach")
        if b and b[0].data["why"] == "late":
            found = (evs, b[0], t, me)
            break
    assert found, "no departure tick arrives as the hour ends"
    evs, b, t, me = found
    assert b.data["mend"] == 1 and b.actor == me["id"] and f"broke:{me['id']}" in t["beliefs"]


@pytest.mark.parametrize("there", [True, False])
def test_where_the_villager_never_came_my_half_is_kept_alone_or_void(there):
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    warm = sim._rel(t, me["id"])["affinity"]
    evs = run_to(sim, v["due"] + 2, {v["at"] - 12: GO} if there else None)
    (b,) = kinds(evs, "breach")
    assert b.actor == t["id"] and b.data["why"] == "wouldn't" and b.data["clause"] == 0
    kept = kinds(evs, "kept")
    if there:
        (k,) = kept
        assert k.actor == me["id"] and k.data["alone"] == 1 and k.data["clause"] == 1 and k.tick == b.tick
        assert f"waited for {t['name']} in the woods at dusk on Day 1 as I promised" in " ".join(me["recent"])
        assert "voids" not in b.data  # Steering 2026-12-11 15:14Z: the breach names only a half it leaves void
    else:
        assert not kept and (c["state"], c["event"]) == ("void", b.id) and b.data["voids"] == 1
    assert sim._rel(t, me["id"])["affinity"] == warm and f"broke:{me['id']}" not in t["beliefs"]
    assert not sim._between(t["id"], me["id"]) and not [m for m in sim.state["contracts"].get("mending", []) if "mine" in m]
    assert not promise_violations(sim.events) and not state_violations(sim)


def test_the_breach_names_the_half_it_voids_and_the_log_holds_it_to_that():
    """Steering 2026-12-11 15:14Z: every change of the ledger is legible in the log. The player's half of a meeting the
    villager never came to goes void with the villager's breach, which names it (`voids`); the player's client sees
    it; and promise_violations fails a breach that names the wrong half, none, or one kept alone, and a voided half
    that is later kept."""
    from asiimov.inhabitant import SEEN
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    evs = run_to(sim, v["due"] + 2)
    (b,) = kinds(evs, "breach")
    assert b.data["voids"] == 1 and c["state"] == "void" and "voids" in SEEN["breach"]
    assert not promise_violations(sim.events)
    good = b.data

    def tampered(**data):
        b.data = {**{k: x for k, x in good.items() if k != "voids"}, **data}
        try:
            return promise_violations(sim.events)
        finally:
            b.data = good
    assert any("voids None" in x for x in tampered())
    assert any("voids 0" in x for x in tampered(voids=0))
    for index in (True, 1.0):
        assert any(f"voids {index}" in x for x in tampered(voids=index))
    assert not tampered(voids=1)
    con = sim.events[b.parents[0]]
    late = Event(len(sim.events), b.tick + 1, "kept", "rule", me["id"],
                 {"contract": con.id, "clause": 1, "to": t["id"], "gives": {}}, [con.id])
    assert any(x.startswith(f"event {late.id}: kept") for x in promise_violations(sim.events + [late]))
    sim, me, t, mind = planning(mine=1)  # the body stood at the place: kept, alone, and the breach names nothing
    v, c = halves(sim, me, t)
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    evs = run_to(sim, v["due"] + 2, {v["at"] - 12: GO})
    (b,) = kinds(evs, "breach")
    assert "voids" not in b.data and not promise_violations(sim.events)
    b.data = {**b.data, "voids": 1}
    assert any("voids 1" in x for x in promise_violations(sim.events))


def test_breach_removes_the_voided_meeting_half_from_debts():
    sim, me, t, _ = planning(mine=1)
    v, _ = halves(sim, me, t)
    t["traits"]["honesty"] = t["traits"]["conscientiousness"] = -4000
    (b,) = kinds(run_to(sim, v["due"] + 2), "breach")
    key = (b.data["contract"], b.data["voids"])
    debts = Debts()
    for e in sim.events[:b.id]:
        debts.see(e)
    assert key in debts.come
    debts.see(b)
    assert key not in debts.come
    assert debts.broken[b.id]["key"] == (b.data["contract"], b.data["clause"])


def test_a_place_only_the_villager_named_or_a_world_without_the_part_leaves_me_no_word():
    sim, me, t, mind = planning(Plans("market", says="Not the woods. I'll meet you at the market at dusk."), mine=1)
    c = planned(sim, me, t)
    assert c["place"] == "market" and len(sim._between(t["id"], me["id"])[0]["clauses"]) == 1
    sim, me, t, mind = planning()
    planned(sim, me, t)
    assert len(sim._between(t["id"], me["id"])[0]["clauses"]) == 1
    sim, me, t, mind = planning(Plans(None), mine=1)  # a time and no place: the villager comes to find the body
    planned(sim, me, t)
    assert len(sim._between(t["id"], me["id"])[0]["clauses"]) == 1


def test_settle_hands_over_no_meeting():
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "settle", "target": t["id"]}])
    assert not kinds(sim.events[n:], "kept") and c["state"] == "open"


def test_a_played_world_with_my_half_holds_the_invariants_and_replays():
    seen = set()
    played(4, seen, mine=True)
    assert {"mine kept", "mine broken"} <= seen, seen


def test_two_who_miss_each_other_inside_the_hour_both_kept_their_word():
    """Review of #191, F1: the villager stood in the woods and its own day took it off; the body came inside the same
    hour. Nobody's word is broken."""
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    run_to(sim, v["at"] + 2)
    assert v.get("there") is not None
    t["override"] = {"do": "stay", "target": None, "place": "market", "event": 0, "left": 200}  # its own day takes it off
    evs = run_to(sim, v["due"] + 3, {v["at"] + 2: GO})
    assert v["at"] <= c["there"] <= v["due"] and not kinds(evs, "breach")
    theirs, mine = kinds(evs, "kept")
    assert (theirs.actor, mine.actor) == (t["id"], me["id"]) and theirs.data["alone"] == mine.data["alone"] == 1
    assert f"broke:{me['id']}" not in t["beliefs"] and not sim.state["contracts"].get("mending")


def test_standing_there_in_an_hour_that_moved_a_day_on_is_not_standing_there_in_the_new_one():
    """Review of #191, F2: the villager is sick through day 1's hour, which moves to day 2; the body stood in the woods
    on day 1 only. On day 2 the villager never comes and the body stays away: the player's half is void, not kept."""
    sim, me, t, mind = planning(mine=1)
    v, c = halves(sim, me, t)
    at = v["at"]
    sim.state["sick"]["ill"][str(t["id"])] = 10 ** 6
    sim.state["sick"]["src"][str(t["id"])] = 0
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 40}
    evs = run_to(sim, v["due"] + 2, {at - 12: GO})
    assert kinds(evs, "missed") and v["at"] == c["at"] == at + TICKS_PER_DAY and "there" not in c
    sim.state["sick"]["ill"][str(t["id"])] = sim.state["tick"]
    t["traits"]["honesty"], t["traits"]["conscientiousness"] = -4000, -4000
    me["override"] = {"do": "stay", "target": None, "place": "field", "event": 0, "left": 2 * TICKS_PER_DAY}
    evs = run_to(sim, v["due"] + 3)
    (b,) = kinds(evs, "breach")
    assert b.actor == t["id"] and c["state"] == "void" and not [k for k in kinds(evs, "kept") if k.actor == me["id"]]
    assert b.data["voids"] == 1 and not promise_violations(sim.events)


def test_a_settle_does_not_make_good_a_missed_meeting_once_its_window_is_over():
    """Review of #192 at 6efae8d (a hole since 86): the player's broken half of a meeting owes nothing to hand, and
    is made good by meeting before the end of the next day or not at all. A `settle` after that mended it for {}."""
    from test_bring import asked, bringing
    sim, me, t, mind = bringing(mine=1)
    (rec,) = asked(sim, me, t)
    v = rec["clauses"][0]
    sim.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    (b,) = kinds(run_to(sim, v["due"] + 2), "breach")
    assert b.actor == me["id"] and b.data["owed"] == {}
    end = (b.tick // TICKS_PER_DAY + 2) * TICKS_PER_DAY
    while sim.state["tick"] < end + 2:
        sim.step([{"kind": "act", "action": "go_to", "place": "woods"}] if sim.state["tick"] % 20 == 0 else [])
    assert sim._unmended(me["id"], t["id"]) == [b.id]
    for _ in range(400):
        if t["asleep"] or not sim._near(me, t):
            sim.step([{"kind": "act", "action": "go_to", "place": t["place"]}] if t["place"] else [])
            continue
        n = len(sim.events)
        sim.step([{"kind": "act", "action": "settle", "target": t["id"]}])
        (r,) = [e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "settle"]
        assert (r.data["ok"], r.data["why"]) == (False, "nothing owed")
        assert not kinds(sim.events[n:], "mended") and sim._unmended(me["id"], t["id"]) == [b.id]
        break
    else:
        raise AssertionError("never reached the villager")


def test_a_held_villager_still_makes_good_its_own_broken_vow_to_come_by_a_settle():
    """Review of #200, F1: only the player's half of a meeting (`mine`) is out of a settle's reach. A villager's own
    broken vow to come, with the player holding that villager beside the one it wronged, is made good as in G2."""
    from test_g2_vow import promised, vowing
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    (rec,) = sim._between(t["id"], me["id"])
    c = rec["clauses"][0]
    c["will"], c["weighed"], c["due"] = 1, 0, sim.state["tick"] - 1
    n = len(sim.events)
    sim.step([])
    (b,) = kinds(sim.events[n:], "breach")
    assert c["kind"] == "come" and "mine" not in c
    t["override"] = None
    sim.step([{"kind": "release"}])
    sim.step([{"kind": "possess", "agent": t["id"]}])
    assert sim._near(t, me) and not me["asleep"]
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "settle", "target": me["id"]}])
    (r,) = [e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "settle"]
    (m,) = kinds(sim.events[n:], "mended")
    assert (r.data["ok"], r.data["why"]) == (True, "made good") and m.data["breach"] == b.id
    assert sim._unmended(t["id"], me["id"]) == []
