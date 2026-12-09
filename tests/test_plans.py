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
from asiimov.invariants import Checker, contract_violations, promise_violations, state_violations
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
        "tomorrow": ("tomorrow", "no time said"), "this afternoon": ("today", "afternoon"), "tonight": ("today", "night")}


class Plans(Vows):
    """The stub, whose `vow` readings read a promise to come with this place and time."""

    def __init__(self, where="woods", when="today at dusk", says=SAYS, reads="yes"):
        super().__init__(says, reads)
        self.where = where
        self.day, self.time = WHEN.get(when, ("today", when))

    def decide(self, req):
        reply = super().decide(req)  # the stub's, which records the request
        if req.kind == "vow" and "where" in req.view["vow"]:
            out = {"come": self.reads, "where": self.where or req.view["vow"]["where"][0], "day": self.day, "time": self.time}
            return MindReply(json.dumps(out), "reader", {"temperature": 0}, "stop")
        return reply


def planning(mind=None, plans=1):
    sim, me, t, mind = pair(mind=mind or Plans(), propose=1, vows=1, **({"plans": 1} if plans else {}))
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    return sim, me, t, mind


def planned(sim, me, t, free=True):
    """The body says LINE; the villager answers; the reading lands. The villager is then let go, with a nature that
    always means to keep its word. Returns the clause the state holds, or None."""
    n = len(sim.events)
    say(sim, t, LINE)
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
    assert sim._own_promises(t) == [f"I promised to meet {me['name']} in the woods at dusk today."]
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
    say(sim, t, LINE)
    t["sleep_tick"] = c0 + 20 if why == "early to bed" else t["sleep_tick"]  # in bed before dusk's hour is out
    for _ in range(3):
        sim.step([])
    c = sim._between(t["id"], me["id"])[0]["clauses"][0]
    if why == "wakes late":  # plan-hours: held at the nearest hour of the morning it is up for, still "the morning"
        lo, hi = contracts.PLAN_WINDOW["morning"]
        assert c["time"] == "morning" and PLAN_TIME["morning"] < c["at"] % TICKS_PER_DAY < hi and sim._plan_awake(t, c["at"], None)
        assert "in the morning on Day" in t["recent"][-1]
    else:  # no hour of dusk is left today: it is tomorrow's dusk (plans-1c, Review of #189, F1)
        lo, hi = contracts.PLAN_WINDOW["dusk"]
        assert c["time"] == "dusk" and c["at"] // TICKS_PER_DAY == c0 // TICKS_PER_DAY + 1 and lo <= c["at"] % TICKS_PER_DAY < hi
        # the move is visible (Steering 2026-12-09 05:40Z): both sides' notes name the held day
        day = f"at dusk on Day {c['at'] // TICKS_PER_DAY + 1}"
        assert day in t["recent"][-1] and any(day in x for x in me["recent"]), (t["recent"][-1], me["recent"][-3:])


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
    """Review of #184, F1: the woods tomorrow morning, slept through, isn't the woods now: 67's promise is left."""
    sim, me, t, mind = planning(Plans("woods", "tomorrow morning"))
    t["rhythm"]["chronotype_min"] = 400  # up after the morning is over
    say(sim, t, LINE)
    for _ in range(3):
        sim.step([])
    c = sim._between(t["id"], me["id"])[0]["clauses"][0]
    assert "at" not in c and "place" not in c and (t["override"] or {}).get("do") != "go"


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
    ("woods", "a later day at dusk", "67"),           # a day the engine can't hold takes everything with it
    ("woods", "tomorrow", "67"),                      # and so does tomorrow with no time of day
    ("somewhere not on this list", "a later day at dusk", "67"),
])
def test_a_slot_that_isnt_real_is_dropped_and_what_is_left_is_held(where, when, left):
    sim, me, t, mind = planning(Plans(where, when))
    c = planned(sim, me, t)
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
    assert {"afternoon", "night", "a later day", ("held", "afternoon"), ("held", "night")} <= seen, seen


def played(seed, READ):
    rng, read = random.Random(seed), []

    class Any(Plans):
        def decide(self, req):
            if req.kind == "vow":  # keyed on the prompt, so a replay's served reading is the same
                r = random.Random(req.prompt_hash)
                self.where, self.day, self.time = (r.choice(req.view["vow"][k]) for k in ("where", "day", "time"))
                said = [p for p in contracts.PLAN_PLACES if p in req.view["vow"]["line"]]
                if said and r.random() < .6:  # more often than not it reads the place the line names
                    self.where = said[0]
                read.append((req.agent_id, req.tick, self.day, self.time))
            return super().decide(req)
    lines = [f"Meet me {x} at dusk." for x in contracts.PLAN_PLACES.values()] + ["Meet me at the docks."]  # plans-1c: a
    # place is held only when the words name it, so the lines name every place, and one the map lacks
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1, plans=1)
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
            c = e.data["clauses"][0]
            words.add(c["time"])
            assert any(a == c["by"] and t <= e.tick and time == c["time"]
                       and c["at"] // TICKS_PER_DAY - e.tick // TICKS_PER_DAY in ((1,) if day == "tomorrow" else (0, 1))
                       for a, t, day, time in read if day != "a later day"), (e.tick, c)
    READ.update(("held", w) for w in words)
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
