"""two-way, step 1 (plan/interpret-design.md, "What the engine books"; Steering 2026-12-11 06:22Z, point 3): with the
talk key `twoway` (and `interpret`, and the `contracts` stake), the reading of a line the player's body says books the
player's own promise to come, or to bring food or coin, as a contract the body owes the villager: at a clock hour,
kept only within it; on a day, kept in that day's waking hours; with neither, by bedtime tomorrow (G2's); at a place of
the map, at either home, or with the villager wherever they are. A slot the world can't hold books nothing, and the
villager is told why in its answers for the hour after. A world without the key books nothing from a reading."""
import json
import random
from concurrent.futures import Future

from asiimov.interpret import INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, OFF_LIST, home
from asiimov.invariants import Checker, contract_violations, promise_violations, state_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_twoway import TW_UNHELD, TW_WHY
import test_contracts as C
from test_talk1 import hold

CHAT = {"quote": "", "act": "chat", "by": "speaker", "what": "nothing", "count": "1", "where": NO_PLACE,
        "day": "not said", "hour": "not said", "answer": "none", "sure": "clear"}
HOUR = 6  # ticks an hour


def promise(what="visit", where=NO_PLACE, day="today", hour="14", count="1", **over):
    return {**CHAT, "quote": "I'll come", "act": "promises", "what": what, "count": count, "where": where, "day": day,
            "hour": hour, **over}


class Reader(StubMind):
    """The stub, keeping every request, whose reading of the player's line is `line` (a dict, or a list taken in
    turn), and of a villager's reply `reply` (chat by default)."""

    def __init__(self, line=None, reply=None):
        super().__init__()
        self.line, self.reply, self.reqs = line, reply or CHAT, []

    def decide(self, req):
        self.reqs.append(req)
        if req.kind == "interpret":
            if req.attempt == INTERPRET_REPLY:
                read = self.reply
            else:
                read = self.line.pop(0) if isinstance(self.line, list) else self.line
            return MindReply(json.dumps(read or CHAT), self.model, {"temperature": 0}, "stop")
        return super().decide(req)

    def answers(self, aid):
        return [r for r in self.reqs if r.kind == "answer" and r.agent_id == aid]


def stakes(twoway=True, **contracts):
    st = C.stakes(relay=False, **contracts)
    st["talk"] = {**st["talk"], "interpret": 1, **({"twoway": 1} if twoway else {})}
    return st


def pair(mind, seed=5, twoway=True):
    """The body and a villager of another family at its place, both kept there and awake well past midnight."""
    pop = generate_population(seed, 40)
    pop["stakes"] = stakes(twoway)
    sim = Sim(seed, 40, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    me = next(a for a in ag if not a["asleep"] and a["place"] is not None and a["sleep_tick"] > sim.state["tick"] + 40
              and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in ag if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"] and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    return sim, me, t


def line(sim, t, text="I'll come and see you at two"):
    """The body says `text` to `t`; the steps until its reading has landed. Returns the events since, and the line."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": text}])
    said = next(e for e in sim.events[n:] if e.kind == "said")
    while not any(e.kind == "mind_interpret" and e.data["line"] == said.id for e in sim.events[n:]):
        sim.step([])
    clean(sim, n)
    return sim.events[n:], said


def clean(sim, n=0):
    assert not state_violations(sim) and not contract_violations(sim) and not promise_violations(sim.events, n)


def run_to(sim, tick, acts=None):
    n = len(sim.events)
    while sim.state["tick"] < tick:
        sim.step((acts or {}).get(sim.state["tick"], []))
    clean(sim, n)
    return sim.events[n:]


def of(evs, kind):
    return [e for e in evs if e.kind == kind]


def elsewhere(sim, me):
    return next(p for p in ("woods", "field", "plaza", "market", "workshop") if p in sim.map["places"] and p != me["place"])


def test_a_promise_to_come_at_two_is_held_by_the_body_and_kept_only_within_that_hour():
    sim, me, t = pair(Reader(promise()))
    evs, said = line(sim, t)
    (con,) = of(evs, "contract")
    (read,) = [e for e in evs if e.kind == "mind_interpret" and e.data["line"] == said.id]
    at = 14 * HOUR  # Day 1, 14:00
    c = con.data["clauses"][0]
    assert con.actor == me["id"] and con.parents == [said.id, read.id] and con.data["twoway"] == read.id
    assert con.data["said"] == "I'll come and see you at two" and "proposed" not in con.data
    assert {k: c[k] for k in ("by", "to", "kind", "what", "at", "due", "tw")} == \
        {"by": me["id"], "to": t["id"], "kind": "come", "what": {}, "at": at, "due": at + HOUR, "tw": "hour"}
    assert "place" not in c and "parted" not in c  # its hour is still ahead: being with them then is coming
    assert f"promised {t['name']} to come and see them at 14:00 on Day 1" in " ".join(me["recent"])
    assert f"{me['name']} promised to come and see me at 14:00 on Day 1" in " ".join(t["recent"])
    evs = run_to(sim, at)  # together all along, and nothing kept before the hour
    assert not of(evs, "kept") and sim._owed(me["id"], t["id"])
    evs = run_to(sim, at + 1)
    (kept,) = of(evs, "kept")
    assert kept.tick == at and kept.actor == me["id"] and kept.data["to"] == t["id"] and kept.data["gives"] == {}
    assert of(evs, "meet") and not sim._owed(me["id"], t["id"])


def test_a_promise_to_come_that_the_body_doesnt_keep_is_broken_and_made_good_by_meeting_them():
    sim, me, t = pair(Reader(promise()))
    line(sim, t)
    at, was = 14 * HOUR, me["place"]
    away = elsewhere(sim, me)
    evs = run_to(sim, at + HOUR + 2, {at - 4: [{"kind": "act", "action": "go_to", "place": away}]})
    (b,) = of(evs, "breach")
    assert b.actor == me["id"] and b.tick == at + HOUR + 1 and b.data["why"] == "wouldn't" and b.data["mend"] == 1
    assert t["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to me"
    assert {"breach": b.id, "mine": 1} in sim.state["contracts"]["mending"]
    evs = run_to(sim, at + 3 * HOUR, {at + HOUR + 2: [{"kind": "act", "action": "go_to", "place": was}]})
    (m,) = of(evs, "mended")
    assert m.actor == me["id"] and m.data["breach"] == b.id and m.data["gives"] == {}
    assert t["beliefs"][f"late:{me['id']}"] == f"{me['name']} came round late"


def test_a_promise_to_meet_at_a_place_is_kept_by_standing_there_in_the_hour_alone_or_not():
    sim, me, t = pair(Reader(None))
    place = elsewhere(sim, me)
    sim.mind.line = promise("meeting", where={"woods": "the woods"}.get(place, f"the {place}"), hour="15")
    line(sim, t, f"I'll meet you at the {place} at three")
    (rec,) = sim._between(me["id"], t["id"])
    c, at = rec["clauses"][0], 15 * HOUR
    assert (c["place"], c["at"], c["tw"]) == (place, at, "hour")
    assert sim._plan_x(c, True) == f"{'in' if place == 'woods' else 'at'} the {place} at 15:00 today"
    evs = run_to(sim, at + HOUR + 2, {at - 12: [{"kind": "act", "action": "go_to", "place": place}]})
    (kept,) = of(evs, "kept")
    assert kept.data["alone"] == 1 and kept.data["place"] == place and kept.tick == at + HOUR + 1  # they never came


def test_a_home_is_a_place_a_promise_holds_and_says():
    sim, me, t = pair(Reader(None))
    sim.mind.line = promise("visit", where=home(t["name"]), day="tomorrow", hour="10")
    line(sim, t, "I'll come round to your house tomorrow at ten")
    (rec,) = sim._between(me["id"], t["id"])
    c = rec["clauses"][0]
    assert (c["place"], c["at"], c["tw"]) == (t["home"], TICKS_PER_DAY + 10 * HOUR, "hour")
    assert sim._plan_verb(c, "you") == "come and see you"
    assert sim._plan_x(c, True) == f"at {t['name']}'s home at 10:00 tomorrow"
    assert sim._tw_comes(sim._facts(me["id"], t["id"]), me, t) == [f"{me['name']} promised to come and see you at {t['name']}'s home at 10:00 tomorrow."]


def test_a_core_memory_of_the_promise_says_its_hour_or_window_as_the_ledger_holds_it():
    """core-outcome (113) says what came of a promise a core memory speaks of; an open two-way clause is worded by its
    own window (Contracts.plan_x -> sim_twoway.tw_x), never as the day it was made on."""
    from asiimov.memory import core_outcome
    sim, me, t = pair(Reader(None))
    me["sleep_tick"] = 23 * HOUR
    sim.mind.line = promise("visit", where=home(t["name"]), day="tomorrow", hour="10")
    line(sim, t, "I'll come round to your house tomorrow at ten")
    sim.mind.line = promise(day="not said", hour="not said", what="food", count="2")
    line(sim, t, "I'll bring you two food")
    hour, soon = sorted(sim._between(me["id"], t["id"]), key=lambda r: r["id"])
    refs = [{"c": r["id"], "k": 0, "by": me["id"], "to": t["id"], "kind": r["clauses"][0]["kind"],
             "what": r["clauses"][0]["what"]} for r in (hour, soon)]
    assert soon["clauses"][0]["tw"] == "soon"
    assert core_outcome(refs, t, sim.state) == (
        f"What came of it: {me['name']} has still to meet me at {t['name']}'s home at 10:00 tomorrow; "
        f"{me['name']} has still to bring me 2 food by bedtime tomorrow.")

def test_a_day_with_no_hour_holds_that_days_waking_hours_and_is_not_kept_the_day_before():
    mind = Reader(promise(day="tomorrow", hour="not said"))
    sim, me, t = pair(mind)
    line(sim, t, "I'll come and see you tomorrow")
    (rec,) = sim._between(me["id"], t["id"])
    c = rec["clauses"][0]
    lo, hi = sim._tw_span(me, 1, None)
    wl, wh = sim._tw_span(t, 1, None)
    assert (c["tw"], c["at"], c["due"]) == ("day", max(lo, wl), min(hi, wh)) and TICKS_PER_DAY < c["at"] < c["due"]
    assert sim._plan_x(c, True) == "tomorrow" and sim._plan_x(c) == "on Day 2"
    mind.line, n = CHAT, len(mind.reqs)
    line(sim, t, "good")
    reading = next(r for r in mind.reqs[n:] if r.kind == "interpret" and r.attempt == INTERPRET_LINE)
    assert f"- {me['name']} promised to come and see {t['name']} tomorrow. It still stands." in reading.prompt
    evs = run_to(sim, c["at"])  # together all along: today and tomorrow's small hours keep nothing
    assert not of(evs, "kept")
    evs = run_to(sim, c["at"] + 1)
    assert [e.tick for e in of(evs, "kept")] == [c["at"]]


def test_a_promise_with_no_time_holds_g2s_window_and_is_kept_by_coming_back():
    mind = Reader(promise(day="not said", hour="not said"))
    sim, me, t = pair(mind)
    me["sleep_tick"] = 23 * HOUR  # its bed tonight at 23:00, so its window ends at 23:00 tomorrow
    line(sim, t, "I'll come by later")
    (rec,) = sim._between(me["id"], t["id"])
    c, now, was = rec["clauses"][0], sim.state["tick"], me["place"]
    assert c["tw"] == "soon" and c["parted"] == 0 and c["due"] == TICKS_PER_DAY + 23 * HOUR
    assert sim._plan_x(c, True) == "by bedtime tomorrow"
    mind.line, n = CHAT, len(mind.reqs)
    line(sim, t, "good")
    reading = next(r for r in mind.reqs[n:] if r.kind == "interpret" and r.attempt == INTERPRET_LINE)
    assert f"- {me['name']} promised to come and see {t['name']}. It still stands." in reading.prompt
    now = sim.state["tick"]
    evs = run_to(sim, now + 6)  # still together: a word said face to face isn't kept by staying
    assert not of(evs, "kept") and c["parted"] == 0
    away = elsewhere(sim, me)
    evs = run_to(sim, now + 50, {now + 6: [{"kind": "act", "action": "go_to", "place": away}],
                                 now + 30: [{"kind": "act", "action": "go_to", "place": was}]})
    (kept,) = of(evs, "kept")
    assert c["parted"] == 1 and kept.tick > now + 30 and kept.data["to"] == t["id"]


def test_a_promise_to_bring_is_owed_said_in_the_tail_and_kept_with_settle():
    mind = Reader(promise("coin", count="2", day="tomorrow", hour="12"))
    sim, me, t = pair(mind)
    me["inv"]["coin"] = 10
    line(sim, t, "I'll bring you 2 coin tomorrow at noon")
    (rec,) = sim._between(me["id"], t["id"])
    c = rec["clauses"][0]
    assert (c["kind"], c["what"], c["at"], c["due"], c["tw"]) == ("hand", {"coin": 2}, TICKS_PER_DAY + 72, TICKS_PER_DAY + 78, "hour")
    mind.line = CHAT
    n = len(mind.reqs)
    line(sim, t, "how are you?")
    (ans,) = [r for r in mind.reqs[n:] if r.kind == "answer" and r.agent_id == t["id"]]
    assert f"{me['name']} owes you 2 coin at 12:00 tomorrow." in ans.prompt
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "settle", "target": t["id"]}])
    (kept,) = of(sim.events[n:], "kept")
    assert kept.data["gives"] == {"coin": 2} and me["inv"]["coin"] == 8 and not sim._owed(me["id"], t["id"])
    clean(sim)


def test_a_promise_to_bring_to_a_place_waited_out_there_alone_is_owed_and_handed_over_when_they_next_meet():
    # check 1 v4-7 (small34, seed 4): the body stood at the place with the food all through the hour and the villager
    # never came. No fault of the body's: owed past its hour, as plans-2b's wait alone, and the player hands it over
    # when the two next meet. Before this, promise_violations held any `missed` of the player's own word a fault
    import copy
    sim, me, t = pair(Reader(None))
    place, was = elsewhere(sim, me), me["place"]
    me["inv"]["food"] = 4
    sim.mind.line = promise("food", where=f"the {place}", hour="15")
    line(sim, t, f"I'll bring you some food at the {place} at three")
    (rec,) = sim._between(me["id"], t["id"])
    c, at = rec["clauses"][0], 15 * HOUR
    assert (c["kind"], c["what"], c["place"], c["at"], c["tw"]) == ("hand", {"food": 1}, place, at, "hour")
    evs = run_to(sim, at + HOUR + 2, {at - 12: [{"kind": "act", "action": "go_to", "place": place}]})  # every invariant
    (m,) = of(evs, "missed")
    assert m.actor == me["id"] and m.tick == at + HOUR + 1 and not of(evs, "kept") and not of(evs, "breach")
    assert C.bare_missed(m) == {"contract": rec["id"], "clause": 0, "to": t["id"], "due": None, "why": "alone"}
    assert c["state"] == "open" and c["owed"] == 1 and "met" not in c
    assert sim._owed_said(sim._facts(me["id"], t["id"]), me["id"], t["id"]) == ["1 food when you next meet"]
    assert f"waited for {t['name']} {sim._plan_x(c)} with the 1 food I promised, and {t['name']} didn't come; I'll hand" \
           f" it over when we next meet" in " ".join(me["recent"])
    planted = copy.deepcopy(sim.events)  # the checker's teeth: no place, and the wait alone is the player's to settle
    del planted[rec["id"]].data["clauses"][0]["place"]
    assert f"event {m.id}: missed by rule where the clause was the player's to settle" in promise_violations(planted)
    evs = run_to(sim, at + 2 * HOUR + 2, {at + HOUR + 2: [{"kind": "act", "action": "go_to", "place": was}]})
    assert not of(evs, "kept") and c["state"] == "open"  # met again, it waits on the player: their word, their hand
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "settle", "target": t["id"]}])
    (kept,) = of(sim.events[n:], "kept")
    assert kept.data["gives"] == {"food": 1} and not sim._owed(me["id"], t["id"])
    clean(sim)


def test_a_promise_to_bring_to_a_place_both_came_to_that_isnt_handed_over_in_the_hour_is_broken():
    # they met at the place within the hour, the body holding the food, and the player didn't hand it over: broken,
    # never waited out "alone" (nor told to the body as the villager not coming)
    sim, me, t = pair(Reader(None))
    place = me["place"]  # where both are kept
    assert place in ("market", "plaza", "woods", "field", "workshop") and t["place"] == place
    me["inv"]["food"] = 4
    sim.mind.line = promise("food", where=f"the {place}", hour="15")
    line(sim, t, f"I'll bring you some food at the {place} at three")
    (rec,) = sim._between(me["id"], t["id"])
    c, at = rec["clauses"][0], 15 * HOUR
    evs = run_to(sim, at + HOUR + 2)
    (b,) = of(evs, "breach")
    assert b.actor == me["id"] and b.tick == at + HOUR + 1 and b.data["why"] == "late" and not of(evs, "missed")
    assert c["met"] == 1 and c["state"] == "broken"
    assert t["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to me"
    assert "didn't come" not in " ".join(me["recent"])


def test_the_villagers_tail_says_the_promise_to_come_and_its_reading_sees_it_stand():
    mind = Reader(promise())
    sim, me, t = pair(mind)
    line(sim, t)
    mind.line = CHAT
    n = len(mind.reqs)
    line(sim, t, "see you then")
    (ans,) = [r for r in mind.reqs[n:] if r.kind == "answer" and r.agent_id == t["id"]]
    assert f"You owe {me['name']} nothing. {me['name']} promised to come and see you at 14:00 today." in ans.prompt
    reading = next(r for r in mind.reqs[n:] if r.kind == "interpret" and r.attempt == INTERPRET_LINE)
    assert f"- {me['name']} promised to come and see {t['name']} today at 14:00. It still stands." in reading.prompt


FAULTS = {"place": promise(where=OFF_LIST), "day": promise(day="another day"), "past": promise(hour="9"),
          "asleep": promise(day="tomorrow", hour="3"), "count": promise("food", count="9"),
          "goods": promise("wood", count="2"), "late": promise(hour="not said")}
# R3 (engine 120): each line carries the slots its reading reads, so the fault is the world's, not a dropped slot
FAULT_LINES = {"place": "I'll come by the mill at two today", "day": "I'll come and see you next week at two",
               "past": "I'll come and see you at nine today", "asleep": "I'll come and see you tomorrow at three",
               "count": "I'll bring you nine food at two today", "goods": "I'll bring you two wood at two today",
               "late": "I'll come and see you today"}


def test_a_slot_the_world_cant_hold_books_nothing_and_the_villager_is_told_why_for_the_hour_after():
    for why, read in FAULTS.items():
        mind = Reader(read)
        sim, me, t = pair(mind)
        if why == "late":
            me["sleep_tick"] = sim.state["tick"] + 6  # bed within the hour: today holds no waking hour left
        evs, said = line(sim, t, FAULT_LINES[why])
        (u,) = of(evs, "unheld")
        assert not of(evs, "contract") and not sim._between(me["id"], t["id"]), why
        assert u.actor == me["id"] and u.data == {"to": t["id"], "why": why, "line": said.id}, why
        assert u.parents[0] == said.id and sim.events[u.parents[1]].kind == "mind_interpret"
        if why == "late":
            continue  # its body goes to bed: no later answer to look at
        mind.line = CHAT
        n = len(mind.reqs)
        line(sim, t, "right")
        (ans,) = [r for r in mind.reqs[n:] if r.kind == "answer" and r.agent_id == t["id"]]
        said_why = TW_UNHELD.format(who=me["name"], why=TW_WHY[why]).strip() if TW_WHY[why] else None
        if said_why:
            assert said_why in ans.prompt, why
        else:
            assert "holds nothing" not in ans.prompt, why  # a good no promise holds yet: logged, not said
        run_to(sim, u.tick + HOUR + 1)
        n = len(mind.reqs)
        line(sim, t, "anyway")
        (ans,) = [r for r in mind.reqs[n:] if r.kind == "answer" and r.agent_id == t["id"]]
        assert "holds nothing" not in ans.prompt and "unheld" not in sim.state.get("contracts", {}), why


def test_a_visit_at_an_hour_the_villager_sleeps_through_books_nothing():
    sim, me, t = pair(Reader(promise(hour="21")))
    t["sleep_tick"] = 20 * HOUR  # in bed by 20:00 today
    evs, _ = line(sim, t, "I'll come by at nine tonight")
    assert [e.data["why"] for e in of(evs, "unheld")] == ["away"] and not of(evs, "contract")


def test_the_same_promise_said_again_books_nothing_new():
    sim, me, t = pair(Reader(promise()))
    line(sim, t)
    line(sim, t, "I'll be there at two, I promise")
    assert len(sim._between(me["id"], t["id"])) == 1


def _said_then(sim, t, acts, text="I'll bring you some food"):
    """The body says `text` to `t`; the next step takes `acts`; the steps until the line's reading has landed."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": text}])
    said = next(e for e in sim.events[n:] if e.kind == "said")
    sim.step(acts)
    while not any(e.kind == "mind_interpret" and e.data["line"] == said.id for e in sim.events[n:]):
        sim.step([])
    return n, said


def test_a_reading_that_lands_after_the_player_let_the_body_go_books_nothing():
    """Review at ef2073d (F1): the hold the line was said under ends before its reading lands (a release, or a release
    and a possess of the same body, in the two ticks). Nothing is booked on a body no player holds: an `unheld`, why
    `released`, is logged and never said; and the checker fails a promise booked after its hold's release."""
    for again in (False, True):
        sim, me, t = pair(Reader(promise("food", day="today", hour="not said")))
        n, said = _said_then(sim, t, [{"kind": "release"}] + ([{"kind": "possess", "agent": me["id"]}] if again else []))
        clean(sim, n)
        (u,) = of(sim.events[n:], "unheld")
        assert u.data == {"to": t["id"], "why": "released", "line": said.id} and not of(sim.events[n:], "contract"), again
        assert not sim._between(me["id"], t["id"]) and "unheld" not in sim.state.get("contracts", {}), again
    sim, me, t = pair(Reader(promise("food", day="today", hour="not said")))
    sim._tw_hold = lambda line: sim.state.get("player", {}).get("event")  # the landing before the fix: no hold checked
    n, _ = _said_then(sim, t, [{"kind": "release"}])
    assert of(sim.events[n:], "contract") and any("own word" in v for v in promise_violations(sim.events, n))


def test_only_a_sure_promise_of_the_speakers_own_in_the_players_line_books():
    reads = [promise(sure="unsure"), promise(by="listener"), {**promise(), "act": "proposes", "by": "both"},
             {**promise("food"), "act": "asks", "by": "listener"}, {**promise("food"), "act": "gives"},
             promise(what="nothing")]
    sim, me, t = pair(Reader(reads, reply=promise()))  # the villager's reply, read as a promise of its own: step 3's
    for i in range(len(reads)):
        evs, _ = line(sim, t, f"line {i}")
        assert not of(evs, "contract") and not of(evs, "unheld"), i
    assert not sim._between(me["id"], t["id"])


def test_without_the_key_a_reading_books_nothing():
    sim, me, t = pair(Reader(promise()), twoway=False)
    evs, _ = line(sim, t)
    assert of(evs, "mind_interpret") and not of(evs, "contract") and not sim.state.get("contracts", {}).get("open")


class Slow(Future):
    """A reading still at the server at its landing tick, back only once it is waited on."""

    def __init__(self, ask):
        super().__init__()
        self.ask = ask

    def result(self, timeout=None):
        if not self.done():
            self.set_result(self.ask())
        return super().result(timeout)


def slow(sim):
    """Every interpret reading is still out at its landing tick (a loaded server)."""
    sim._send = lambda req, send=sim._send: Slow(lambda: sim.mind.decide(req)) if req.kind == "interpret" else send(req)


def test_a_slow_reading_of_the_players_line_holds_its_tick_and_still_books():
    # check 1 v4-7: under load, a reading not back by its landing tick landed `late`, and the promise in the line was
    # never booked, so a two-way world hung on CPU. With the key, the reading of a player's line waits for its reply
    # at that tick, as G2's vow reading does; a villager's reply to the body is still read in the shadow, `late` if slow
    sim, me, t = pair(Reader(promise()))
    slow(sim)
    evs, said = line(sim, t)
    (read,) = [e for e in evs if e.kind == "mind_interpret" and e.data["line"] == said.id]
    (con,) = of(evs, "contract")
    assert read.tick == said.tick + 2 and read.mind["finish_reason"] != "late" and con.parents == [said.id, read.id]
    evs += run_to(sim, sim.state["tick"] + 3)
    rep = [e for e in evs if e.kind == "mind_interpret" and e.data["attempt"] == INTERPRET_REPLY]
    assert rep and all(e.mind["finish_reason"] == "late" for e in rep)  # the shadow's rule, untouched


def test_a_world_with_the_key_replays_byte_for_byte_and_holds_every_invariant():
    _world(False)


def test_a_world_whose_readings_all_come_back_late_books_the_same_and_replays():
    def booked(sim):
        return [(e.tick, e.kind, e.actor, e.data) for e in sim.events if e.kind in ("contract", "unheld", "kept", "breach",
                                                                                    "mended", "missed")]
    assert booked(_world(True)) == booked(_world(False))


def _world(late: bool):
    """A world nothing was set in by hand: the body talks to whoever is beside it, and its lines are read as promises
    of every kind; the log replays, and the checker finds nothing. `late`: every reading is still out at its landing
    tick, which holds the player's lines' readings and lands the replies' `late`."""
    r = random.Random(7)
    reads = [promise(), promise("meeting", where="the market", hour="16"), promise(day="tomorrow", hour="not said"),
             promise(day="not said", hour="not said"), promise("food", count="1", day="tomorrow", hour="12"),
             promise(where=OFF_LIST), promise(hour="3"), CHAT, CHAT]
    mind = Reader([r.choice(reads) for _ in range(400)])
    pop = generate_population(5, 30)
    pop["stakes"] = stakes()
    sim = Sim(5, 30, mind, genesis=pop)
    if late:
        slow(sim)
    sim.run_until(TICKS_PER_DAY // 2)
    me = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    checker = Checker(sim)
    for i in range(TICKS_PER_DAY * 2):
        ag = sim.state["agents"]
        here = [o["id"] for o in ag if o["id"] != me["id"] and o["place"] is not None and o["place"] == me["place"]
                and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": r.choice(here), "text": f"line {i}"}] \
            if here and not me["asleep"] and r.random() < 0.3 else []
        if i % 50 == 25:
            acts = [{"kind": "act", "action": "go_to", "place": r.choice(["market", "plaza", "woods"])}]
        checker.before(acts)
        sim.step(acts)
        assert not checker.after(), sim.state["tick"]
    sim.finish()
    kinds = {e.kind for e in sim.events}
    assert {"contract", "unheld", "kept"} <= kinds, kinds
    reads = [e for e in sim.events if e.kind == "mind_interpret"]
    assert not any(e.mind["finish_reason"] == "late" for e in reads if e.data["attempt"] == INTERPRET_LINE)
    assert any(e.mind["finish_reason"] == "late" for e in reads if e.data["attempt"] == INTERPRET_REPLY) == late
    assert not promise_violations(sim.events) and not contract_violations(sim)
    assert replay(sim.events).state_hash() == sim.state_hash()
    return sim
