"""plans-2b (engine 87; plan/plans-from-words.md "Step 2b design", Steering 2026-12-09 06:41Z): in a world whose
contracts stake holds `plans_bring`, a villager's reply that names a good is read (`bring`) for a promise to bring the
player food or coin later; the engine checks each field against the words and holds a `hand` clause with plans' place
and time, carried out by the buy-first leg, the walk and the hand-over."""
import json
import random

import pytest

from asiimov import contracts
from asiimov.claims import COME
from asiimov.contracts import PLAN_WAIT
from asiimov.events import Event
from asiimov.invariants import Checker, contract_violations, promise_violations, state_violations
from asiimov.minds import MindReply
from asiimov.replay import replay
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_contracts import pair, stakes
from test_g2_vow import kinds
from test_plans import Plans, run_to
from test_relay import say

LINE = "Can you bring me some bread to the plaza at dusk?"
SAYS = "Aye, I'll bring you a loaf."
DUSK = 108


class Brings(Plans):
    """The stub, whose `bring` readings read these fields (giver "me" = the villager) and whose `vow` readings read
    `reads`."""

    def __init__(self, says=SAYS, reads="no", where="plaza", when="today at dusk", **fields):
        super().__init__(where, when, says, reads)
        self.fields = {"giver": "me", "what": "food", "count": "1", "back": "nothing asked back", **fields}

    def decide(self, req):
        reply = super().decide(req)
        if req.kind == "bring":
            v = req.view["bring"]
            out = {**self.fields, "where": self.where or v["where"][0], "day": self.day, "time": self.time}
            out["giver"] = {"me": v["giver"][0], "you": v["giver"][1]}.get(out["giver"], out["giver"])
            return MindReply(json.dumps(out), "reader", {"temperature": 0}, "stop")
        return reply


def bringing(mind=None, bring=1, mine=0, food=3):
    sim, me, t, mind = pair(mind=mind or Brings(), propose=1, vows=1, plans=1, **({"plans_bring": 1} if bring else {}),
                            **({"plans_mine": 1} if mine else {}))
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    t["inv"]["food"] = food
    return sim, me, t, mind


def asked(sim, me, t, line=LINE):
    """The body says `line`; the villager answers; the readings land. The villager is then let go, with a nature
    that always means to keep its word. Returns the open records between the two."""
    n = len(sim.events)
    say(sim, t, line)
    for _ in range(3):
        sim.step([])
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    t["override"], t["traits"]["honesty"] = None, 2000
    return sim._between(t["id"], me["id"])


def test_a_promise_to_bring_food_is_a_hand_clause_with_the_place_and_time():
    sim, me, t, mind = bringing()
    (rec,) = asked(sim, me, t)
    (c,) = rec["clauses"]
    at = c["at"]
    assert c == {"by": t["id"], "to": me["id"], "kind": "hand", "what": {"food": 1}, "due": at + PLAN_WAIT,
                 "state": "open", "event": None, "at": at, "place": "plaza", "time": "dusk"}
    assert at // TICKS_PER_DAY == 0 and contracts.PLAN_WINDOW["dusk"][0] <= at < contracts.PLAN_WINDOW["dusk"][1]
    con = next(e for e in sim.events if e.kind == "contract")
    assert con.data["bring"] == con.parents[0] and con.data["proposed"] == 1 and con.data["said"] == SAYS
    (req,) = mind.of("bring", t["id"])
    assert req.prompt == contracts.bring_prompt(t["name"], me["name"], LINE, SAYS, req.view["bring"]["where"])
    assert f"promised {me['name']} to bring them 1 food at the plaza at dusk on Day 1" in " ".join(t["recent"])
    assert sim._own_promises(sim._own_facts(t["id"]), t) == [f"I promised to bring {me['name']} 1 food at the plaza at dusk today."]


GO = [{"kind": "act", "action": "go_to", "place": "plaza"}]


def starved(sim, t, tick, acts=None, until=None, market=None):
    """run_to, with the villager's own food gone before every tick (it grows its own), until it emits `until`."""
    n, on = len(sim.events), True
    while sim.state["tick"] < tick:
        on = on and not (until and any(e.kind == until and e.actor == t["id"] for e in sim.events[n:]))
        if on:
            t["inv"]["food"] = 0
        if market is not None:
            sim.state["market_food"] = market
        sim.step((acts or {}).get(sim.state["tick"], []))
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    return sim.events[n:]


def test_it_brings_the_food_to_the_place_and_hands_it_over():
    sim, me, t, mind = bringing()
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    evs = run_to(sim, c["due"] + 2, {c["at"] - 12: GO})
    (k,) = kinds(evs, "kept")
    assert k.actor == t["id"] and k.data["gives"] == {"food": 1} and k.data["place"] == "plaza" and "alone" not in k.data
    assert c["at"] <= k.tick <= c["due"] and not kinds(evs, "breach") and not sim._between(t["id"], me["id"])
    assert any(e.kind == "deliver_due" and e.data.get("place") == "plaza" for e in evs)
    assert f"{t['name']} handed me the 1 food they owed me" in " ".join(me["recent"])


def test_one_with_no_food_buys_it_first():
    sim, me, t, mind = bringing(food=0)
    t["inv"]["coin"] = 50
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    evs = starved(sim, t, c["due"] + 2, {c["at"] - 12: GO}, until="fetch_due")
    assert kinds(evs, "fetch_due") and [k.data["gives"] for k in kinds(evs, "kept")] == [{"food": 1}]


def test_waiting_alone_with_the_goods_breaks_nothing_and_they_are_handed_over_at_the_next_meeting():
    sim, me, t, mind = bringing()
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    due = c["due"]
    evs = run_to(sim, due + 2)
    (m,) = kinds(evs, "missed")
    assert m.actor == t["id"] and m.data["due"] is None and m.data["why"] == "alone" and m.tick == due + 1
    assert not kinds(evs, "kept") and not kinds(evs, "breach")
    assert c.get("owed") == 1 and "there" not in c and c["place"] == "plaza" and sim._between(t["id"], me["id"])
    assert "I'll hand it over when we next meet" in " ".join(t["recent"])
    assert "when we next meet" in sim._own_promises(sim._own_facts(t["id"]), t)[0]
    t["inv"]["food"] = max(t["inv"]["food"], 1)
    t["override"] = {"do": "stay", "target": None, "place": "plaza", "event": 0, "left": 60}
    evs = run_to(sim, due + 40, {due + 3: GO})
    (k,) = kinds(evs, "kept")
    assert k.data["gives"] == {"food": 1} and not sim._between(t["id"], me["id"])


def test_under_my_half_not_coming_for_it_is_my_broken_word():
    sim, me, t, mind = bringing(mine=1)
    (rec,) = asked(sim, me, t)
    v, c = rec["clauses"]
    assert c == {"by": me["id"], "to": t["id"], "kind": "come", "what": {}, "due": v["due"], "state": "open",
                 "event": None, "at": v["at"], "place": "plaza", "time": "dusk", "mine": 1}
    evs = run_to(sim, v["due"] + 2)
    (b,) = kinds(evs, "breach")
    assert b.actor == me["id"] and b.data["clause"] == 1 and b.data["why"] == "wouldn't" and kinds(evs, "missed")
    assert v.get("owed") == 1 and v["state"] == "open"


def test_meeting_them_empty_handed_is_a_broken_word_once_the_hour_is_over():
    sim, me, t, mind = bringing(food=0)
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    evs = starved(sim, t, c["due"] + 2, {c["at"] - 12: GO}, market=0)
    (b,) = kinds(evs, "breach")
    assert b.actor == t["id"] and b.tick == c["due"] + 1 and b.data["owed"] == {"food": 1} and not kinds(evs, "kept")
    assert f"{t['name']} promised to bring me 1 food at the plaza at dusk on Day 1 and didn't" in " ".join(me["recent"])


NOTHING = [({"giver": "you"}, SAYS, LINE), ({"giver": "someone else"}, SAYS, LINE), ({"giver": "nobody"}, SAYS, LINE),
           ({"what": contracts.BRING_ELSE}, SAYS, LINE), ({"what": "coin"}, SAYS, LINE),  # neither line names coin
           ({"back": "asks something back"}, SAYS, LINE), ({"count": "more"}, SAYS, LINE),
           ({"when": "a later day at dusk"}, SAYS, "Can you bring me some bread to the plaza at dusk next week?")]  # R3:
# a later day is held only where the words carry one


@pytest.mark.parametrize("fields,says,line", NOTHING)
def test_a_reading_that_fails_a_check_holds_nothing(fields, says, line):
    when = fields.pop("when", "today at dusk") if "when" in fields else "today at dusk"
    sim, me, t, mind = bringing(Brings(says, when=when, **fields))
    assert not asked(sim, me, t, line) and len(mind.of("bring", t["id"])) == 1
    assert len([e for e in sim.events if e.kind == "mind_bring"]) == 1


@pytest.mark.parametrize("line,says,part", [("Come by the plaza at dusk with something.", "Aye, I'll come by.", 1),
                                            (LINE, SAYS, 0)])
def test_no_reading_without_a_good_in_the_two_lines_or_without_the_part(line, says, part):
    sim, me, t, mind = bringing(Brings(says), bring=part)
    assert not asked(sim, me, t, line) and not mind.of("bring", t["id"])


def test_a_good_only_the_players_line_names_is_held_where_the_reply_agrees():
    sim, me, t, mind = bringing(Brings("Aye, I'll be there."))
    (rec,) = asked(sim, me, t)
    assert rec["clauses"][0]["what"] == {"food": 1} and rec["clauses"][0]["place"] == "plaza"


@pytest.mark.parametrize("count,says,n", [("2", SAYS, 1), ("2", "Aye, I'll bring you two loaves.", 2),
                                          ("3", "Three loaves, then.", 3), ("3", "Aye, 2 loaves.", 1)])
def test_the_count_is_one_unless_the_words_say_the_number(count, says, n):
    sim, me, t, mind = bringing(Brings(says, count=count))
    (rec,) = asked(sim, me, t)
    assert rec["clauses"][0]["what"] == {"food": n}


def test_coin_is_held_as_food_is():
    sim, me, t, mind = bringing(Brings("I'll pay you 2 coin at the plaza.", what="coin", count="2"))
    t["inv"]["coin"] = 10
    (rec,) = asked(sim, me, t, "You owe me, remember? Bring 2 coin to the plaza at dusk.")
    c = rec["clauses"][0]
    assert c["what"] == {"coin": 2} and c["place"] == "plaza"
    evs = run_to(sim, c["due"] + 2, {c["at"] - 12: GO})
    assert [k.data["gives"] for k in kinds(evs, "kept")] == [{"coin": 2}]


def test_with_no_place_and_no_time_it_is_owed_by_dusk_and_delivered_as_any_promise_of_food():
    sim, me, t, mind = bringing(Brings("I'll bring you some bread later.", where=None, when="no time said"))
    (rec,) = asked(sim, me, t, "Could you spare some bread later?")
    c = rec["clauses"][0]
    assert not {"at", "place", "time"} & set(c) and c["due"] % TICKS_PER_DAY == contracts.BRING_SLOT
    assert f"promised {me['name']} to bring them 1 food by dusk on Day 1" in " ".join(t["recent"])
    evs = run_to(sim, c["due"] + 2)
    assert [k.data["gives"] for k in kinds(evs, "kept")] == [{"food": 1}] and not kinds(evs, "breach")


def test_a_place_with_no_time_is_gone_to_at_once_only_with_the_goods_in_hand():
    for food, placed in ((3, True), (0, False)):
        sim, me, t, mind = bringing(Brings("I'll bring a loaf to the plaza.", when="no time said"), food=food)
        (rec,) = asked(sim, me, t, "Bring me bread to the plaza.")
        c = rec["clauses"][0]
        assert ("place" in c) == placed == ("at" in c)


def test_a_reply_read_as_both_a_coming_and_a_bringing_is_the_one_hand_clause():
    # vow-gate (engine 119): a reply is read for a coming only where the line asks for one, as this line does
    sim, me, t, mind = bringing(Brings(reads="yes"))
    (rec,) = asked(sim, me, t, "Can you come to the plaza at dusk and bring me some bread?")
    assert [c["kind"] for c in rec["clauses"]] == ["hand"] and len(sim._between(t["id"], me["id"])) == 1
    assert len([e for e in sim.events if e.kind == "contract"]) == 1 and mind.of("vow", t["id"])


def test_the_reply_s_good_wins_and_the_line_s_good_stands_where_the_reply_names_none():
    """Steering 2026-12-09 07:07Z."""
    assert contracts.bring_named("Bring me bread.", "Aye, I will.") == ["food"]
    assert contracts.bring_named("Bring me bread.", "I've no bread, but I'll bring you 2 coin.") == ["food", "coin"]
    assert contracts.bring_named("Bring me bread.", "I'll bring you a coin instead.") == ["coin"]
    sim, me, t, mind = bringing(Brings("I'll bring you a coin instead."))  # the reading says food: the reply doesn't
    assert not asked(sim, me, t)
    sim, me, t, mind = bringing(Brings("I'll bring you a coin instead.", what="coin"))
    t["inv"]["coin"] = 5
    (rec,) = asked(sim, me, t)
    assert rec["clauses"][0]["what"] == {"coin": 1}


def test_coin_already_owed_under_a_standing_clause_is_never_on_the_record_twice():
    """Steering 2026-12-09 07:07Z: while any clause stands between the two, a reply is not read for a promise to
    bring, so the villager that owes 2 coin and says "I'll bring you 2 coin" owes 2 coin, once."""
    sim, me, t, mind = bringing(Brings("I'll bring you 2 coin at the plaza.", what="coin", count="2"))
    t["inv"]["coin"] = 10
    (rec,) = asked(sim, me, t, "Bring me 2 coin to the plaza at dusk.")
    assert rec["clauses"][0]["what"] == {"coin": 2}
    asked_before = len(mind.of("bring", t["id"]))
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 12}
    recs = asked(sim, me, t, "You'll bring me the 2 coin, yes?")
    assert len(recs) == 1 and recs[0] is rec and len(mind.of("bring", t["id"])) == asked_before
    assert sum(c["what"].get("coin", 0) for r in recs for c in r["clauses"] if c["state"] == "open") == 2
    assert len([e for e in sim.events if e.kind == "contract"]) == 1


def test_a_broken_planned_promise_s_own_line_names_its_place_and_time_not_a_bedtime():
    """Found by check 1's tool with planned clauses in the world (false on 85 too): a clause with a time falls due an
    hour after it, which is no slot, and the record line said "by bedtime"."""
    sim, me, t, mind = bringing(food=0)
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    starved(sim, t, c["due"] + 2, {c["at"] - 12: GO}, market=0)
    own = " ".join(sim._own_lines(t))
    assert f"didn't hand {me['name']} the 1 food I promised at the plaza at dusk on Day 1" in own and "bedtime" not in own
    assert "at the plaza at dusk on Day 1" in " ".join(sim._own_promises(sim._own_facts(t["id"]), t))


def test_the_gate_and_the_count_read_whole_words():
    assert contracts.bring_goods("I'll bring a loaf") == ["food"] and contracts.bring_goods("Coins? Some stew?") == ["food", "coin"]
    assert not contracts.bring_goods("I am a fisherman's breadwinner")
    assert not contracts.bring_goods("A foodless coinage of moneyed men")
    assert contracts.bring_count("2", "a couple of loaves") == 2 and contracts.bring_count("3", "a few") == 1
    assert contracts.bring_count("more", "ten") is None and contracts.bring_count("4", "four") is None


def played(seed, mine=False):
    """A possessed body asks villagers to bring food for three days; the readings' fields are drawn, keyed on the
    prompt (so a replay is served the same), more often than not what holds. Every tick holds the invariants."""
    rng = random.Random(seed)

    class Any(Brings):
        def decide(self, req):
            r = random.Random(req.prompt_hash)
            if req.kind == "vow":
                self.reads = r.choice(["yes", "no"])
            if req.kind in ("vow", "bring"):
                v = req.view[req.kind]
                self.where, self.day, self.time = (r.choice(v[k]) for k in ("where", "day", "time"))
                said = [p for p in contracts.PLAN_PLACES if p in v["line"]]
                if said and r.random() < .7:
                    self.where = said[0]
                if r.random() < .5:
                    self.day = "today"
            if req.kind == "bring":
                v = req.view["bring"]
                self.fields = {k: v[k][0] if r.random() < .8 else r.choice(v[k]) for k in ("giver", "what", "count", "back")}
            return super().decide(req)
    lines = [f"Bring me some bread {x} at dusk." for x in contracts.PLAN_PLACES.values()] + \
        ["Could you spare two loaves later?", "Bring me bread to the docks tonight.", "Bring a loaf to the plaza."]
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1, plans=1, plans_bring=1, **({"plans_mine": 1} if mine else {}))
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
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
    seen = set()
    for e in sim.events:
        d = e.data
        if e.kind == "contract" and d.get("bring") is not None:
            c = d["clauses"][0]
            seen |= {"made", "placed" if "place" in c else "timed" if "at" in c else "by dusk"} | ({"mine"} if len(d["clauses"]) == 2 else set())
        if e.kind in ("kept", "breach", "missed") and sim.events[d["contract"]].data.get("bring") is not None:
            mine = sim.events[d["contract"]].data["clauses"][d["clause"]].get("mine")
            seen.add(("mine " if mine else "") + e.kind + (" alone" if d.get("why") == "alone" else ""))
    return seen


def test_played_worlds_of_bring_hold_the_invariants_and_replay():
    seen = set()
    for seed in (1, 2):
        seen |= played(seed)
    assert {"made", "placed", "by dusk", "kept", "missed alone"} <= seen, seen


def test_a_played_world_of_bring_with_my_half_holds_the_invariants_and_replays():
    seen = played(3, mine=True)
    assert {"mine", "kept"} <= seen and {"mine kept", "mine breach"} & seen, seen


def test_one_that_waited_alone_before_any_draw_to_keep_hands_over_when_they_meet():
    """Review of #192, F1: seed 10's noon hand was missed alone by a villager that stood at the plaza on its own
    day, before any draw to keep (no `weighed`); the meeting after it raised KeyError and would stop a live world."""
    assert "missed alone" in played(10)


def test_standing_there_with_the_goods_undoes_an_empty_handed_meeting_in_the_same_hour():
    """Review of #192, F2: met empty-handed, the player walks off, it then has the food and stands at the place with
    the hour still running: waited alone and owed, as without the meeting; not a broken word."""
    sim, me, t, mind = bringing(food=0)
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    starved(sim, t, c["at"] + 1, {c["at"] - 12: GO}, market=0)
    assert c.get("empty") == 1
    n = len(sim.events)
    me["override"] = {"do": "stay", "target": None, "place": "woods", "event": 0, "left": 100}
    for _ in range(2):
        t["inv"]["food"] = 0
        sim.step([])
    assert "there" not in c  # at the place without the goods is not standing there with them
    t["inv"]["food"] = 1
    t["override"] = {"do": "stay", "target": None, "place": "plaza", "event": 0, "left": 100}
    while sim.state["tick"] <= c["due"] + 1:
        sim.step([])
    new = [e for e in sim.events[n:] if e.kind in ("breach", "missed")]
    assert [(e.kind, e.data.get("why")) for e in new] == [("missed", "alone")]
    assert c.get("owed") == 1 and "empty" not in c and me["beliefs"].get(f"broke:{t['id']}") is None


def test_no_buying_trip_sets_out_in_the_promise_s_last_tick():
    """bring-fix (check 1 v4-4; results/raw/realness/c1-ledger/standing/v4/at-f327b72/bring/, the every-key set's
    worlds 2-fake-block at tick 550 and 3-fake-fly at tick 546): a villager short of the food it is to bring, whose
    buying trips were each displaced before they reached the stall, set out on one more in the hour's last tick: an
    errand with no tick left (state_violations). A trip is filed within the hour, never in its last tick."""
    sim, me, t, mind = bringing()
    t["inv"]["coin"] = 50
    (rec,) = asked(sim, me, t)
    c = rec["clauses"][0]
    n = len(sim.events)
    while sim.state["tick"] <= c["due"]:
        t["inv"]["food"] = 0
        sim.state["market_food"] = max(sim.state["market_food"], 5)
        if t["override"] and t["override"]["do"] == "shop":
            t["override"] = None  # displaced before it reaches the stall, as by a deliberation's one-off
        sim.step([])
        assert not state_violations(sim), state_violations(sim)
    fetches = [e.tick for e in kinds(sim.events[n:], "fetch_due") if e.actor == t["id"]]
    assert fetches and max(fetches) < c["due"] and not promise_violations(sim.events, n)


def test_one_whose_nature_drew_no_but_waited_alone_with_the_goods_breaks_it_as_it_stands_when_they_meet():
    """bring-fix (check 1 v4-4; standing/v4/at-051ee7b/bring/, the planning set's world 6-fake-fly at tick 213): a
    villager whose nature drew not to keep its word stood at the place with the food all the same, and nobody came:
    the food is owed with no due time, to hand over when the two next meet. Meeting them later without it, its
    breach said "wouldn't", the draw's word, which a clause with no due time can't break by (promise_violations). It
    breaks as it stands when they meet, as one that meant to keep it does: here "couldn't", the stall empty."""
    sim, me, t, mind = bringing(mind=Brings(where="field"))
    (rec,) = asked(sim, me, t, line="Can you bring me some bread to the field at dusk?")
    c = rec["clauses"][0]
    sim._keep_limit = lambda o, w: 0  # its nature draws no
    sim.step([])
    assert c["will"] == 0 and c["place"] == "field" == t["place"]
    t["override"] = {"do": "stay", "target": None, "place": "field", "event": 0, "left": 100}
    evs = run_to(sim, c["due"] + 2, {sim.state["tick"]: [{"kind": "act", "action": "go_to", "place": "plaza"}]})
    assert [(e.kind, e.data.get("why")) for e in kinds(evs, "missed", "breach", "kept")] == [("missed", "alone")]
    assert c.get("owed") == 1
    back, n = sim.state["tick"], len(sim.events)
    while not kinds(sim.events[n:], "breach") and sim.state["tick"] < back + 40:
        t["inv"]["food"], sim.state["market_food"] = 0, 0
        sim.step([{"kind": "act", "action": "go_to", "place": "field"}] if sim.state["tick"] == back else [])
    (b,) = kinds(sim.events[n:], "breach")
    assert b.actor == t["id"] and b.data["why"] == "couldn't" and b.data["short"] == "stall"
    assert not promise_violations(sim.events, n) and not state_violations(sim)
