"""contract-1 (bet (e) of OBJECTIVE.md; plan/contract-1-spec.md): promises the world holds. A prototype, on relay-1.

An offer may promise: `later` names what each side hands over by a due time. A yes moves the now sides in deal-1's
`deal` and opens a contract record, with parties, clauses and due times, that the engine holds. A villager's clause is
kept by a rule's errand, on a roll of its nature; the player's with `settle`. A clause still open after its due time
is a `breach`: a fact in the log, a belief and a cooling in the wronged side's own state, and (with relay-1's stake) a
claim that travels and counts with whoever takes it up. A world without the stake runs none of it."""
import json
import random

import pytest

from asiimov import contracts, inhabitant, live, persist, verbs
from asiimov import sim as S
from asiimov.claims import RELAY
from asiimov.contracts import BREACH_HEARD, DEFAULTS, KEPT_WARMS, breach_cost, due_said, due_words, later_ok, next_slot
from asiimov.events import Event
from asiimov.llm import schema_for
from asiimov.invariants import Checker, contract_violations, promise_violations, state_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_relay import Rec, chat, credulous, held, of, others, say
from test_relay import stakes as relay_stakes
from test_inhabitant import intent
from test_talk1 import hold

NOON, DUSK = 72, 108
NEW_KINDS = ("contract", "weighed", "deliver_due", "kept", "breach", "missed", "mended")


def stakes(contracts=True, relay=True, **over):
    """The sandbox's stakes with relay-1's, and contract-1's on top (`over`: its parameters where they differ)."""
    return {**relay_stakes(relay), **({"contracts": dict(over)} if contracts else {})}


def world(seed=5, n=40, mind=None, **kw):
    """A sandbox world at midday with an awake adult body possessed. Returns (sim, the body)."""
    pop = generate_population(seed, n)
    pop["stakes"] = stakes(**kw)
    sim = Sim(seed, n, mind or StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    return sim, sim.state["agents"][b]


def pair(seed=5, mind=None, yes=True, **kw):
    """The body and a villager of another family at its place, both kept there, each with 6 food and 40 coin, on no
    terms yet; every offer is taken (`yes`) or none is. Returns (sim, the body, the villager, the mind)."""
    mind = mind or Rec()
    sim, me = world(seed, mind=mind, **kw)
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in sim.state["agents"] if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"]
             and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    force(sim, yes)
    return sim, me, t, mind


def force(sim, yes):
    sim._offer_roll_limit = lambda t, a, give, want, later=None: (
        1000 if yes else 0, {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})


def standing(sim, a, sp):
    return sim._standing(sim._facts(a["id"], sp["id"]), a, sp)[0]


def promise(t, give=None, want=None, mine=None, theirs=None, due=DUSK):
    """An offer with a promise in it: `give` for `want` now, `mine` for `theirs` by `due`."""
    return {"kind": "act", "action": "offer", "target": t["id"], "give": give or {}, "want": want or {},
            "later": {"give": mine or {}, "want": theirs or {}, "due": due}}


def put(sim, act):
    """Step once with the act (an offer lands and is answered in the tick). Returns the tick's events."""
    n = len(sim.events)
    sim.step([act])
    check(sim, n)
    return sim.events[n:]


def check(sim, n=0):
    bad = state_violations(sim) + promise_violations(sim.events, n)
    assert not bad, bad


def run(sim, until, free=()):
    """Step to tick `until`, the invariants holding at every tick. Returns the events. `free`: villagers whose
    test hold is lifted first, so their own day (and a rule's errand) runs."""
    for a in free:
        a["override"] = None
    n = len(sim.events)
    while sim.state["tick"] < until:
        m = len(sim.events)
        sim.step([])
        check(sim, m)
    return sim.events[n:]


def around(sim, until, kind, free=()):
    """`run`, with what everyone held before and after the tick that wrote the first `kind` event."""
    for a in free:
        a["override"] = None
    n, was, now = len(sim.events), None, None
    while sim.state["tick"] < until:
        m, inv = len(sim.events), {a["id"]: dict(a["inv"]) for a in sim.state["agents"]}
        sim.step([])
        check(sim, m)
        if was is None and of(sim.events[m:], kind):
            assert not [e for e in sim.events[m:] if e.kind in ("eat", "sell", "produce", "deal")
                        and e.actor in [x["id"] for x in free]], "another move in the tick"
            was, now = inv, {a["id"]: dict(a["inv"]) for a in sim.state["agents"]}
    return sim.events[n:], was, now


def receipt(evs, action="offer"):
    return next(e for e in evs if e.kind == "receipt" and e.data["action"] == action)


def bare_missed(m):
    """A `missed`'s data but for where the other side was as its hour passed (Engine 157, P1-5's `other`: the place and
    activity of the one the clause is owed to, test_recipient_walks), which the data holds with MISSED_OTHER on."""
    d = dict(m.data)
    other = d.pop("other", None)
    assert (other is not None) is contracts.MISSED_OTHER and (other is None or set(other) == {"place", "activity"})
    return d


def own_food(sim, a, since):
    """What `a`'s own day did to the food it holds from event `since` on: its harvest, less what it sold and what it
    ate of its own. Engine 157 (P1-4): no rule sells a held body's harvest now, so a held farmer's food grows as it
    works, where 156's rule sold it back down to what it keeps as it was made."""
    n = 0
    for e in sim.events[since:]:
        if e.actor == a["id"] and e.kind == "produce":
            n += e.data.get("food", 0)
        elif e.actor == a["id"] and e.kind == "sell":
            n -= e.data["food"]
        elif e.actor == a["id"] and e.kind == "eat" and "household" not in e.data:
            n -= 1
    return n


def record(sim):
    (r,) = sim.state["contracts"]["open"]
    return r


def never(sim):
    sim._keep_limit = lambda o, w: 0


# ------------------------------------------------------------------ the words and the shapes
def test_a_due_time_is_a_slot_of_a_day_and_is_said_with_its_day():
    assert due_words(DUSK, TICKS_PER_DAY) == "by dusk on Day 1" and due_words(2 * TICKS_PER_DAY + NOON, TICKS_PER_DAY) == "by noon on Day 3"
    said = [due_said(d, TICKS_PER_DAY + 80, TICKS_PER_DAY) for d in (TICKS_PER_DAY + DUSK, 2 * TICKS_PER_DAY + NOON, 3 * TICKS_PER_DAY + NOON, NOON)]
    assert said == ["by dusk today", "by noon tomorrow", "by noon on Day 4", "by noon on Day 1"]
    assert next_slot(NOON, TICKS_PER_DAY) == DUSK and next_slot(DUSK, TICKS_PER_DAY) == TICKS_PER_DAY + NOON
    ok = {"give": {}, "want": {"food": 1}, "due": DUSK}
    assert later_ok(ok, TICKS_PER_DAY)
    for bad in ({**ok, "due": DUSK + 1}, {**ok, "want": {}}, {**ok, "want": {"things": [3]}}, {**ok, "want": {"food": 0}},
                {"give": {}, "want": {"food": 1}}, {**ok, "due": "dusk"}, {**ok, "extra": 1}, None, []):
        assert not later_ok(bad, TICKS_PER_DAY), bad


def test_a_broken_word_costs_more_the_more_was_paid_for_it_up_to_a_thefts():
    assert [breach_cost(paid, 3) for paid in (0, 1, 3, 6, 9, 90)] == [100, 133, 200, 300, 400, 400]


def test_every_reason_and_every_kind_has_its_words():
    row = verbs.VERBS["settle"]
    assert row["who"] == ("player",) and row["takes"] == "person" and S.SETTLE_ACTS == ("settle",)
    assert all(verbs.REASONS[k]["you"] for k in row["reasons"])
    assert verbs.VERBS["deliver"]["who"] == ("rule",) and "deliver" in S.REACH_STEPS and "deliver" in S.RULE_STEPS
    assert set(contracts.LATER_WHY) <= set(verbs.VERBS["offer"]["reasons"])
    assert {"let_down", "repaid"} <= set(S.OCCASIONS) and {"broke", "kept"} <= set(S.claim_words.__globals__["WORDS"])


# ------------------------------------------------------------------ a world without the stake
def test_a_promise_can_only_be_offered_in_a_world_that_holds_them():
    sim, me, t, _ = pair(contracts=False)
    with pytest.raises(ValueError, match="later"):
        sim.step([promise(t, give={"coin": 3}, theirs={"food": 1})])
    sim2, me2, t2, _ = pair()
    for act in (promise(t2, theirs={"food": 1}, due=DUSK + 1), {**promise(t2), "later": {"give": {}, "want": {}, "due": DUSK}},
                {"kind": "act", "action": "say", "target": t2["id"], "text": "hi", "later": promise(t2, theirs={"food": 1})["later"]}):
        with pytest.raises(ValueError):
            sim2.step([act])


@pytest.mark.parametrize("seed", [1, 2])
def test_a_world_with_no_promise_made_is_the_same_with_the_stake_and_without(seed):
    """The stake alone changes nothing: with no player, and with a player who never promises."""
    logs = []
    for on in (False, True):
        pop = generate_population(seed, 30)
        pop["stakes"] = stakes(contracts=on)
        sim = Sim(seed, 30, StubMind(), genesis=pop)
        sim.run_until(60)
        sim.step([{"kind": "possess", "agent": 3}])
        sim.run_until(TICKS_PER_DAY + 20)
        assert "contracts" not in sim.state and not contract_violations(sim)
        logs.append([e.to_json() for e in sim.events[1:] if e.kind != "checkpoint"])  # the stake is in hashed state
    assert logs[0] == logs[1]


# ------------------------------------------------------------------ making one
def test_coin_now_for_food_later_moves_the_coin_and_opens_a_record_the_world_holds():
    sim, me, t, mind = pair()
    evs = put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    later = {"give": {}, "want": {"food": 1}, "due": DUSK}
    (off,), (dec,), (deal,), (con,) = (of(evs, k) for k in ("offered", "decided", "deal", "contract"))
    assert off.data["later"] == dec.data["later"] == later
    assert deal.data == {"move": "offer", "from": me["id"], "to": t["id"], "gives": {"coin": 3}, "gets": {}, "ok": True}
    assert (me["inv"], t["inv"]) == ({"food": 6, "coin": 37}, {"food": 6, "coin": 43})  # the food hasn't moved
    assert con.actor == me["id"] and deal.id in con.parents and dec.id in con.parents and con.origin == "rule"
    paid, owed = con.data["clauses"]
    assert paid == {"by": me["id"], "to": t["id"], "kind": "hand", "what": {"coin": 3}, "due": None, "state": "done",
                    "event": deal.id}
    assert owed == {"by": t["id"], "to": me["id"], "kind": "hand", "what": {"food": 1}, "due": DUSK, "state": "open",
                    "event": None}
    assert record(sim) == {"id": con.id, "made": con.tick, "parties": [me["id"], t["id"]], "clauses": [paid, owed]}
    assert receipt(evs).data["why"] == "offered"
    assert me["recent"][-1].endswith(f"agreed with {t['name']}: I give 3 coin now, I get 1 food by dusk on Day 1")
    assert t["recent"][-1].endswith(f"agreed with {me['name']}: I give 1 food by dusk on Day 1, I get 3 coin now")


def test_the_answers_prompt_says_what_moves_now_and_what_is_owed_after():
    sim, me, t, mind = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    p = mind.of("answer", t["id"])[-1].prompt
    assert f" {me['name']} offers you 3 coin now for 1 of your food by dusk today." in p
    # paid now for food only promised (the words read, twice: "Here's your coin", 12 of 12): the payment is said as
    # done, and the answer opens with a field whose one value is what the listener hands over now
    assert (" You have already made up your mind: you agree. They have already handed you 3 coin, and it is yours."
            " You hand them nothing now. You owe them 1 food by dusk today.") in p
    assert "owe them nothing" not in p and p.count(" Nothing else changes hands in this talk.") == 1
    req = mind.of("answer", t["id"])[-1]
    assert 'For kind=answer: {"you hand over now":"nothing","says":"...","next":"stay|carry_on|leave"}' in p
    assert req.view["hands"] == [contracts.HAND_NOW] == [["you hand over now", "nothing"]]
    schema = schema_for(req)
    assert list(schema["properties"]) == schema["required"] == ["you hand over now", "says", "next"]
    assert schema["properties"]["you hand over now"] == {"type": "string", "enum": ["nothing"]}
    assert json.loads(StubMind().decide(req).raw_output)["you hand over now"] == "nothing"
    # an agreed offer in which the listener hands something over now keeps the plain answer
    sim3, me3, t3, mind3 = pair()
    put(sim3, promise(t3, want={"food": 1}, mine={"coin": 5}, due=TICKS_PER_DAY + NOON))
    req = mind3.of("answer", t3["id"])[-1]
    assert " You hand them 1 food now. They owe you 5 coin by noon tomorrow." in req.prompt
    assert "hands" not in req.view and list(schema_for(req)["properties"]) == ["says", "next"]
    assert 'For kind=answer: {"says":"...","next":"stay|carry_on|leave"}' in req.prompt
    sim2, me2, t2, mind2 = pair(yes=False)
    evs = put(sim2, promise(t2, want={"food": 1}, mine={"coin": 5}, due=TICKS_PER_DAY + NOON))
    p = mind2.of("answer", t2["id"])[-1].prompt
    assert f" {me2['name']} offers you 5 coin by noon tomorrow for 1 of your food now." in p
    assert " You have already made up your mind: you turn it down. Tell them no." in p
    assert not of(evs, "deal", "contract") and "contracts" not in sim2.state


def test_what_is_promised_counts_for_less_than_what_is_in_the_hand():
    """The receiver's nature weighs a promised side at its credit for the one who promises: 60% at no affinity,
    more for someone liked, never under 10%."""
    sim, me, t, _ = pair()
    del sim._offer_roll_limit
    later = {"give": {"coin": 10}, "want": {}, "due": DUSK}
    cash, _ = sim._offer_roll_limit(t, me, {"coin": 10}, {"food": 2})
    owed, basis = sim._offer_roll_limit(t, me, {}, {"food": 2}, later)
    assert (basis["credit"], basis["in"], basis["out"]) == (60, 6, 2 * sim._price()) and owed < cash
    dec = of(put(sim, promise(t, want={"food": 2}, mine={"coin": 10})), "decided")[0]  # and the roll's record says so
    assert (dec.data["credit"], dec.data["limit"]) == (60, owed)
    sim._rel(t, me["id"])["affinity"] = 400
    assert sim._offer_roll_limit(t, me, {}, {"food": 2}, later)[1]["credit"] == 100
    sim._rel(t, me["id"])["affinity"] = -1000
    assert sim._credit(t, me) == 10


def test_the_limits_refuse_a_promise_in_words_before_any_roll():
    sim, me, t, _ = pair()
    tick = sim.state["tick"]
    for act, why in ((promise(t, give={"coin": 1}, theirs={"food": 4}), "too much to promise"),
                     (promise(t, want={"food": 1}, mine={"coin": 31}), "too much to promise"),
                     (promise(t, give={"coin": 1}, theirs={"food": 1}, due=3 * TICKS_PER_DAY + NOON), "due too far"),
                     (promise(t, give={"coin": 1}, theirs={"food": 1}, due=NOON + 0), "due too soon")):
        evs = put(sim, act)
        assert receipt(evs).data["why"] == why and not of(evs, "offered", "decided") and "contracts" not in sim.state
    for food, why in ((0, "not theirs to give"), (1, "nothing to spare")):  # a villager promises what it holds and can spare
        t["inv"]["food"] = food
        evs = put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
        assert receipt(evs).data["why"] == why and not of(evs, "offered")
    t["inv"]["food"] = 6
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    evs = put(sim, promise(t, give={"coin": 2}, theirs={"food": 1}))
    assert receipt(evs).data["why"] == "already promised" and len(sim.state["contracts"]["open"]) == 1
    assert sim.state["tick"] > tick


def test_a_grudge_takes_no_promise():
    sim, me, t, _ = pair()
    sim._rel(t, me["id"])["affinity"] = -301
    assert receipt(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))).data["why"] == "bad terms"


# ------------------------------------------------------------------ keeping it
def test_a_villager_sets_out_in_the_window_and_hands_over_what_it_owes():
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    aff = sim._rel(me, t["id"])["affinity"]
    evs = run(sim, DUSK - DEFAULTS["window"])
    assert not of(evs, *NEW_KINDS)  # nothing before the window
    evs, was, now = around(sim, DUSK + 2, "kept", free=[t])
    (w,), (due,), (kept,) = (of(evs, k) for k in ("weighed", "deliver_due", "kept"))
    assert w.origin == "chance" and w.actor == t["id"] and w.data["keeps"] == 1 and w.data["roll"] < w.data["limit"]
    assert DUSK - DEFAULTS["window"] <= w.tick < DUSK and due.parents == [con.id, w.id]
    assert kept.data == {"contract": con.id, "clause": 1, "to": me["id"], "gives": {"food": 1}} and kept.parents[0] == con.id
    assert kept.tick <= DUSK and (now[me["id"]]["food"], now[t["id"]]["food"]) == (was[me["id"]]["food"] + 1, was[t["id"]]["food"] - 1)
    assert now[me["id"]]["coin"] == was[me["id"]]["coin"]  # the coin was paid when the promise was made
    assert sim.state["contracts"]["open"] == [] and not of(evs, "breach")
    assert sim._rel(me, t["id"])["affinity"] >= aff + KEPT_WARMS
    assert any(r.endswith(f"handed {me['name']} the 1 food I owed") for r in t["recent"])
    assert any(r.endswith(f"{t['name']} handed me the 1 food they owed me") for r in me["recent"])
    assert not held(me)  # a body a player holds takes no claim (relay-1: the player's memory is the player's own)


def test_a_villager_whose_nature_says_no_never_sets_out_and_the_breach_comes_after_the_due_time():
    sim, me, t, _ = pair()
    never(sim)
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    aff = sim._rel(me, t["id"])["affinity"]
    evs = run(sim, DUSK + 1, free=[t])
    (w,) = of(evs, "weighed")
    assert w.data["keeps"] == 0 and not of(evs, "deliver_due", "kept", "breach")  # at the due tick it is still open
    evs = run(sim, DUSK + 2)
    (br,) = of(evs, "breach")
    assert br.tick == DUSK + 1 and br.actor == t["id"] and br.parents[:2] == [con.id, w.id]
    assert br.data == {"contract": con.id, "clause": 1, "to": me["id"], "owed": {"food": 1}, "why": "wouldn't",
                       "paid": 3, "cost": 200}
    assert sim.state["contracts"]["open"] == [] and not of(evs, "deal", "kept")  # nothing is clawed back
    # the wronged side's own record: a belief with its cause, a cooling, a note; no score anywhere else
    assert me["beliefs"][f"broke:{t['id']}"] == f"{t['name']} broke their word to me"
    assert me["belief_causes"][f"broke:{t['id']}"] == br.id
    r = sim._rel(me, t["id"])
    assert (r["affinity"], r["cause"], r["note"]) == (aff - 200, br.id, "broke their word to me")
    assert any(x.endswith(f"{t['name']} promised me 1 food by dusk on Day 1 and didn't hand it over") for x in me["recent"])
    assert not held(me)  # nor a claim of the breach while a player holds it: the belief and the cooling are its record


@pytest.mark.parametrize("keeps", [True, False])
def test_a_word_kept_or_broken_to_a_body_nobody_holds_any_more_is_a_claim_it_holds(keeps):
    # relay-2a S1: what one villager does to another is a first-hand claim. The body the promise was made with is a
    # villager again once the player lets go of it, and the word is kept or broken to that villager
    sim, me, t, _ = pair()
    if not keeps:
        never(sim)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    sim.step([{"kind": "release"}])
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}  # as pair() left it
    evs = run(sim, DUSK + 2, free=[t])
    (e,) = of(evs, "kept" if keeps else "breach")
    (c,) = held(me, "kept" if keeps else "broke")
    end = "handed it over" if keeps else "didn't hand it over"
    assert c["what"] == f"{t['name']} promised me 1 food by dusk on Day 1 and {end}" and c["origin"] == e.id


def test_a_villager_with_nothing_to_give_breaks_its_word_and_the_log_says_why():
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = t["inv"]["coin"] = 0  # nor the price of any: there is nothing to fetch it with
    sim._eat = lambda a: None  # nobody eats: what it holds is the test's
    evs = run(sim, DUSK + 2, free=[t])
    assert of(evs, "weighed")[0].data["keeps"] == 1 and not of(evs, "deliver_due", "fetch_due")
    assert of(evs, "breach")[0].data["why"] == "couldn't"


def test_a_villager_that_holds_the_price_buys_what_it_owes_first():
    # contract-2's sizing (Steering 2026-12-03 08:35Z): of 29 food promises broken for want of the food, 28 held
    # its price with food on the stall. The errand's first leg is the market
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"], coin = 0, t["inv"]["coin"]
    sim._eat = lambda a: None
    sim._buy_want = lambda a: 0  # it buys no meal of its own on the trip: what it comes back with is what it owes
    evs = run(sim, DUSK + 2, free=[t])
    (w,), (fetch,), (due,), (kept,) = (of(evs, k) for k in ("weighed", "fetch_due", "deliver_due", "kept"))
    assert fetch.actor == t["id"] and fetch.parents == [con.id, w.id] and fetch.origin == "rule"
    assert fetch.data == {"to": me["id"], "contract": con.id, "clause": 1, "food": 1}
    bought = next(e for e in evs if e.kind == "receipt" and e.data.get("action") == "buy_food" and e.actor == t["id"])
    assert bought.data["ok"] and bought.data["food"] == 1 and fetch.id < bought.id < due.id < kept.id <= evs[-1].id
    assert kept.tick <= DUSK and t["inv"]["coin"] < coin and not of(evs, "breach")  # it paid the stall's price then
    # one trip a clause: one that comes back with nothing (the stall sold out on the way) isn't made again, and the
    # word is then broken for want of the goods, as before
    sim2, me2, t2, _ = pair()
    put(sim2, promise(t2, give={"coin": 3}, theirs={"food": 1}))
    run(sim2, DUSK - DEFAULTS["window"])
    t2["inv"]["food"] = 0
    sim2._eat = lambda a: None
    sim2._buy = lambda a, eid, owes=0: (False, "no stock")
    evs = run(sim2, DUSK + 2, free=[t2])
    assert len(of(evs, "fetch_due")) == 1 and not of(evs, "deliver_due") and of(evs, "breach")[0].data["why"] == "couldn't"


def test_a_fetch_a_deliberation_displaces_goes_again_and_the_word_is_kept():
    # 71 (Steering 2026-12-05 20:13Z, the pre-play check on 70): a fetch counts once it reaches the market. One the
    # mind's one-off replaced before that went no more, and its clause broke as "couldn't" (hears seed 3)
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = 0
    sim._eat = lambda a: None
    sim._buy_want = lambda a: 0
    fetches = of(run(sim, sim.state["tick"] + 1, free=[t]), "fetch_due")
    while not fetches and sim.state["tick"] < DUSK:
        fetches = of(run(sim, sim.state["tick"] + 1), "fetch_due")
    assert fetches and t["place"] != "market" and "fetched" not in sim._contract(con.id)["clauses"][1]
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 2}  # a one-off took its place
    evs = run(sim, DUSK + 2)
    (again,) = of(evs, "fetch_due")
    assert again.data == fetches[0].data and of(evs, "kept") and not of(evs, "breach")


def test_a_delivery_a_deliberation_displaces_sets_out_again():
    # 71: a deliver errand already went again once displaced; this shows it
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = 2
    sim._eat = lambda a: None
    dues = of(run(sim, sim.state["tick"] + 1, free=[t]), "deliver_due")
    while not dues and sim.state["tick"] < DUSK:
        dues = of(run(sim, sim.state["tick"] + 1), "deliver_due")
    assert dues and not of(sim.events[dues[0].id:], "kept")
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 2}
    evs = run(sim, DUSK + 2)
    assert len(of(evs, "deliver_due")) == 1 and of(evs, "kept") and not of(evs, "breach")


def test_one_that_could_have_had_the_goods_and_didnt_breaks_late_not_couldnt():
    # 71: "couldn't" only when it's true: a fetch that reached the market short, coin it lacks, or a stall without
    # the food or it the price. A villager whose time went elsewhere, with the price and food on the stall, is late
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = 0
    sim._eat = lambda a: None
    sim._fetch = lambda a, rec, i: False  # its time went elsewhere every time it was free
    evs = run(sim, DUSK + 2, free=[t])
    (br,) = of(evs, "breach")
    assert br.data["why"] == "late" and "short" not in br.data and sim.state["market_food"] > 0


@pytest.mark.parametrize("case", ["emptied at the due", "priced out all window"])
def test_couldnt_reads_the_whole_window_not_the_breach_tick(case):
    # Review of #159: the stall read only at the breach said "couldn't" of one that could have bought it all window,
    # and would say "late" of one that never could. Whether it could is marked at any tick of its window
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"], price = 0, sim._price
    sim._eat = lambda a: None
    sim._fetch = lambda a, rec, i: False  # its time went elsewhere
    t["override"] = None
    evs = []
    while sim.state["tick"] < DUSK + 2:
        if case == "emptied at the due":
            sim.state["market_food"] = max(sim.state["market_food"], 5) if sim.state["tick"] < DUSK else 0
        else:  # the stall's price beyond it all window, and within reach once it's past
            sim._price = (lambda: 10 ** 6) if sim.state["tick"] <= DUSK else price
        n = len(sim.events)
        sim.step([])
        check(sim, n)
        evs += sim.events[n:]
    (br,) = of(evs, "breach")
    assert br.data["why"] == ("late" if case == "emptied at the due" else "couldn't")
    assert br.data.get("short") == (None if case == "emptied at the due" else "stall")


def test_one_that_bought_what_it_owes_and_lost_it_breaks_late():
    # Steering's sign-off on #159: a fetch counts as short only when its buy left the villager short. One that
    # bought the food and then lost it (ate it, gave it away, a deliberation spent it) could have kept its word
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = 0
    sim._eat = lambda a: None
    sim._buy_want = lambda a: 0
    evs = run(sim, sim.state["tick"] + 1, free=[t])
    while not any(e.kind == "receipt" and e.data.get("action") == "buy_food" and e.actor == t["id"] for e in evs) \
            and sim.state["tick"] < DUSK:
        evs += run(sim, sim.state["tick"] + 1)
    c = sim._contract(con.id)["clauses"][1]
    assert c.get("fetched") and not c.get("fetch_short") and t["inv"]["food"] == 1  # it bought what it owes
    t["inv"]["food"] = 0  # and lost it before handing it over
    (br,) = of(run(sim, DUSK + 2), "breach")
    assert br.data["why"] == "late" and "short" not in br.data


def test_a_short_fetch_then_holding_it_all_breaks_late():
    # Review of #160: a fetch that came back short, after which the villager held all it owes (a gift, its own work)
    # and lost it again, could have kept its word: seen holding it clears the short
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 2})), "contract")[0]
    run(sim, DUSK - DEFAULTS["window"])
    t["inv"]["food"] = 0
    sim._eat = lambda a: None
    sim._buy_want = lambda a: 0
    sim._deliver = lambda a, b, h: (False, "time ran out")  # it never hands over
    t["override"] = None
    c, held_at, evs = sim._contract(con.id)["clauses"][1], None, []
    while sim.state["tick"] < DUSK + 300 and c["state"] == "open":
        if not c.get("fetched"):  # the stall holds the 2 owed as the fetch sets out, and 1 of them once it's on its way
            # (156's held farmer sold its harvest into the stall the tick the fetch set out; no rule sells it now,
            # Engine 157's P1-4)
            sim.state["market_food"] = 1 if of(evs, "fetch_due") else 2
        elif held_at is None and c.get("fetch_short"):
            t["inv"]["food"], held_at = 2, sim.state["tick"]
        elif held_at is not None and sim.state["tick"] == held_at + 2:
            t["inv"]["food"] = 0
        n = len(sim.events)
        sim.step([])
        evs += sim.events[n:]
    (br,) = of(evs, "breach")
    assert held_at is not None and br.data["why"] == "late" and "fetch_short" not in c


def test_the_player_hands_over_what_it_owes_with_settle():
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, want={"food": 1}, mine={"coin": 5})), "contract")[0]
    assert (me["inv"], t["inv"]) == ({"food": 7, "coin": 40}, {"food": 5, "coin": 40})
    assert inhabitant.view(sim, me["id"])["offer"]["settle"] == [t["id"]]
    aff = sim._rel(t, me["id"])["affinity"]
    t["cognition"]["deliberation_threshold"] = 400  # one who stops to think about being paid (a mild occasion)
    evs = put(sim, {"kind": "act", "action": "settle", "target": t["id"]})
    (kept,) = of(evs, "kept")
    r = receipt(evs, "settle")
    assert (r.data["ok"], r.data["why"], r.data["to"]) == (True, "settled", t["id"]) and kept.id in r.parents
    assert kept.data == {"contract": con.id, "clause": 0, "to": t["id"], "gives": {"coin": 5}}
    assert (me["inv"]["coin"], t["inv"]["coin"]) == (35, 45) and sim.state["contracts"]["open"] == []
    assert sim._rel(t, me["id"])["affinity"] == aff + KEPT_WARMS and t["occasion"]["why"] == "repaid"
    assert "settle" not in inhabitant.view(sim, me["id"])["offer"]
    assert receipt(put(sim, {"kind": "act", "action": "settle", "target": t["id"]}), "settle").data["why"] == "nothing owed"
    assert not of(run(sim, DUSK + 3), "breach")


def test_settle_is_refused_in_words_when_it_cant_be_done():
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    me["inv"]["coin"] = 4
    assert receipt(put(sim, {"kind": "act", "action": "settle", "target": t["id"]}), "settle").data["why"] == "nothing to give"
    other = next(o for o in others(sim, me, t) if o["place"] != me["place"])
    assert receipt(put(sim, {"kind": "act", "action": "settle", "target": other["id"]}), "settle").data["why"] == "nothing owed"
    assert receipt(put(sim, {"kind": "act", "action": "settle"}), "settle").data["why"] == "unknown target"
    assert len(sim.state["contracts"]["open"]) == 1


# ------------------------------------------------------------------ breaking it, and being known for it
def broke(sim, me, t):
    """The body takes 1 food on credit from `t` and never pays. Returns the breach."""
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    return of(run(sim, DUSK + 2), "breach")[0]


def test_a_player_who_doesnt_pay_is_remembered_by_the_one_it_owed():
    sim, me, t, mind = pair()
    aff = sim._rel(t, me["id"])["affinity"]
    br = broke(sim, me, t)
    assert br.actor == me["id"] and br.data["why"] == "late" and br.data["paid"] == 3 and br.data["cost"] == 200
    assert t["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to me"
    assert sim._rel(t, me["id"])["affinity"] == aff - 200
    # and it stops to think about it, at once
    assert (f" Why you stop to think: {me['name']} (#{me['id']}) did not hand you the 5 coin they promised you."
            in mind.of("deliberate", t["id"])[-1].prompt)
    # no credit again from the one it wronged; coin in the hand is still coin
    evs = put(sim, promise(t, want={"food": 1}, mine={"coin": 5}, due=TICKS_PER_DAY + NOON))
    assert receipt(evs).data["why"] == "broke word" and not of(evs, "offered")
    assert of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}, due=TICKS_PER_DAY + NOON)), "contract")


def test_a_breach_travels_as_a_claim_and_counts_with_whoever_takes_it_up():
    sim, me, t, _ = pair()
    br = broke(sim, me, t)
    (c0,) = held(t, "broke")
    assert c0["what"] == f"{me['name']} promised me 5 coin by dusk on Day 1 and didn't hand it over"
    x, z = (credulous(sim, o, me) for o in others(sim, me, t)[:2])
    ax = sim._rel(x, me["id"])["affinity"]
    (talk, *_) = chat(sim, t, x)
    (c1,) = held(x, "broke")
    assert c1["what"] == f"{me['name']} promised {t['name']} 5 coin by dusk on Day 1 and didn't hand it over"
    # record-lines (82): the heard belief names whom the word was broken to (one hop on, by name)
    assert x["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to {t['name']} (heard from {t['name']})"
    assert x["belief_causes"][f"broke:{me['id']}"] == talk.id and br.id in talk.parents
    assert sim._rel(x, me["id"])["affinity"] == ax - BREACH_HEARD + 0 or sim._rel(x, me["id"])["affinity"] == ax - BREACH_HEARD
    chat(sim, x, z)
    (c2,) = held(z, "broke")
    assert c2["what"] == f"{me['name']} promised someone 5 coin by dusk on Day 1 and didn't hand it over"
    assert z["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to someone (heard from {x['name']})"
    # so someone the player never dealt with gives its word half the credit: hearsay closes no door, as a wrong does
    later = {"give": {"coin": 5}, "want": {}, "due": TICKS_PER_DAY + NOON}
    assert sim._later_limit(me, x, later) is None and sim._later_limit(me, t, later) == "broke word"
    assert sim._credit(x, me) == (60 + sim._rel(x, me["id"])["affinity"] // 10) * DEFAULTS["heard_credit"] // 100
    fresh = next(o for o in others(sim, me, t) if f"broke:{me['id']}" not in o["beliefs"])
    assert sim._credit(fresh, me) == 60 + fresh["relationships"].get(str(me["id"]), {}).get("affinity", 0) // 10


def test_a_villager_sick_at_its_due_time_owes_it_at_the_next_slot_and_breaks_no_word():
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    assert sim._make_sick(t, [con.id])  # ill through the window and past the due time
    evs = run(sim, DUSK + 2, free=[t])
    (m,) = of(evs, "missed")
    assert bare_missed(m) == {"contract": con.id, "clause": 1, "to": me["id"], "due": TICKS_PER_DAY + NOON, "why": "sick"}
    assert m.tick == DUSK + 1 and not of(evs, "weighed", "breach") and record(sim)["clauses"][1]["due"] == TICKS_PER_DAY + NOON
    assert "misses" not in record(sim)["clauses"][1]  # and it is no step toward the end of its errands
    sim2, me2, t2, _ = pair()  # one that had decided against it is no better for being ill
    never(sim2)
    put(sim2, promise(t2, give={"coin": 3}, theirs={"food": 1}))
    run(sim2, DUSK - 2, free=[t2])
    assert sim2._make_sick(t2, [])
    assert of(run(sim2, DUSK + 2), "breach")[0].data["why"] == "wouldn't"


def test_what_a_player_only_says_of_someone_stays_words():
    """relay-1's R4 holds: a spoken accusation is a `said` claim, and only a breach the engine wrote counts."""
    sim, me, t, _ = pair()
    v = others(sim, me, t)[0]
    say(sim, t, f"{v['name']} broke a promise to me and never paid.")
    x = credulous(sim, others(sim, me, t, v)[0], me)
    chat(sim, t, x)
    assert held(x) and not any(k.startswith("broke:") for a in (t, x) for k in a["beliefs"])


def test_a_heard_breach_counts_once_per_breaker_and_never_in_a_world_without_contracts():
    sim, me, t, _ = pair()
    broke(sim, me, t)
    x = credulous(sim, others(sim, me, t)[0], me)
    chat(sim, t, x)
    a1 = sim._rel(x, me["id"])["affinity"]
    c = dict(held(x, "broke")[0], origin=held(x, "broke")[0]["origin"])
    sim._heard_word(x, c, c["id"])
    assert sim._rel(x, me["id"])["affinity"] == a1


# ------------------------------------------------------------------ making good (Steering 2026-12-03 05:09Z)
def test_a_late_settle_makes_good_a_broken_word():
    sim, me, t, _ = pair()
    before = sim._rel(t, me["id"])["affinity"]
    br = broke(sim, me, t)
    later = {"give": {"coin": 5}, "want": {}, "due": TICKS_PER_DAY + NOON}
    assert sim._later_limit(me, t, later) == "broke word" and not sim.state["contracts"]["open"]
    assert inhabitant.view(sim, me["id"])["offer"]["settle"] == [t["id"]]  # nothing open, and still something to hand over
    coin = (me["inv"]["coin"], t["inv"]["coin"])
    evs = put(sim, {"kind": "act", "action": "settle", "target": t["id"]})
    (m,) = of(evs, "mended")
    r = receipt(evs, "settle")
    assert (r.data["ok"], r.data["why"]) == (True, "made good") and m.id in r.parents
    assert m.actor == me["id"] and m.parents[0] == br.id and m.data == {
        "contract": br.data["contract"], "clause": br.data["clause"], "to": t["id"], "gives": {"coin": 5},
        "breach": br.id, "back": 100}
    assert (me["inv"]["coin"], t["inv"]["coin"]) == (coin[0] - 5, coin[1] + 5)
    # in the one wronged: "paid me late" for "broke their word to me", and half the cooling back
    assert f"broke:{me['id']}" not in t["beliefs"] and f"broke:{me['id']}" not in t["belief_causes"]
    assert t["beliefs"][f"late:{me['id']}"] == f"{me['name']} paid me late" and t["belief_causes"][f"late:{me['id']}"] == m.id
    rel = sim._rel(t, me["id"])
    assert (rel["affinity"], rel["note"], rel["cause"]) == (before - 200 + 100, "paid me late", m.id)
    # credit comes back to what hearsay leaves, not to full
    assert sim._later_limit(me, t, later) is None
    assert sim._credit(t, me) == (60 + rel["affinity"] // 10) * DEFAULTS["heard_credit"] // 100
    (c,) = held(t, "late")  # and it is news, first-hand
    assert c["what"] == f"{me['name']} promised me 5 coin by dusk on Day 1 and handed it over late" and c["origin"] == m.id
    assert "settle" not in inhabitant.view(sim, me["id"])["offer"]
    assert receipt(put(sim, {"kind": "act", "action": "settle", "target": t["id"]}), "settle").data["why"] == "nothing owed"


def test_making_good_needs_the_goods_and_the_one_it_was_owed():
    sim, me, t, _ = pair()
    broke(sim, me, t)
    me["inv"]["coin"] = 4
    assert receipt(put(sim, {"kind": "act", "action": "settle", "target": t["id"]}), "settle").data["why"] == "nothing to give"
    other = others(sim, me, t)[0]
    assert sim._broken_to(other, me["id"]) is None and sim._broken_to(t, me["id"]) is not None


def test_those_who_heard_of_the_breach_keep_it_until_they_hear_it_was_made_good():
    sim, me, t, _ = pair()
    br = broke(sim, me, t)
    x, z = (credulous(sim, o, me) for o in others(sim, me, t)[:2])
    chat(sim, t, x)
    ax = sim._rel(x, me["id"])["affinity"]
    (m,) = of(put(sim, {"kind": "act", "action": "settle", "target": t["id"]}), "mended")
    assert x["beliefs"][f"broke:{me['id']}"].endswith(f"(heard from {t['name']})")  # the repair hasn't reached it
    assert sim._rel(x, me["id"])["affinity"] == ax
    (talk, *_) = chat(sim, t, x)
    (c,) = held(x, "late")
    assert c["what"] == f"{me['name']} promised {t['name']} 5 coin by dusk on Day 1 and handed it over late"
    assert f"broke:{me['id']}" not in x["beliefs"]
    assert x["beliefs"][f"late:{me['id']}"] == \
        f"{me['name']} broke their word to {t['name']} and paid late (heard from {t['name']})"  # record-lines (82)
    assert x["belief_causes"][f"late:{me['id']}"] == talk.id
    assert sim._rel(x, me["id"])["affinity"] == ax + BREACH_HEARD // 2
    assert sim._credit(x, me) == (60 + sim._rel(x, me["id"])["affinity"] // 10) * DEFAULTS["heard_credit"] // 100
    # one who hears of the repair first is not cooled by the old breach after it. It does hear the repair first:
    # a breach ranks with a theft (relay-2a), and one who knows it was made good passes only the repair on
    assert sim._made_good(t) == {br.id} and sim._gossip(t, z, sim.state["tick"])["k"] == "late"
    chat(sim, t, z)
    assert held(z, "late") and not any(k.endswith(f":{me['id']}") for k in z["beliefs"])
    az = sim._rel(z, me["id"])["affinity"]
    old = dict(held(x, "broke")[0])
    sim._heard_word(z, old, talk.id)
    assert sim._rel(z, me["id"])["affinity"] == az and f"broke:{me['id']}" not in z["beliefs"]
    assert br.id == old["origin"] and m.data["breach"] == br.id


# ------------------------------------------------------------------ nobody to hand it to
@pytest.mark.parametrize("has", [True, False])
def test_a_delivery_that_finds_nobody_falls_due_again_and_then_is_owed_until_the_two_meet(has):
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    near = sim._near
    sim._near = lambda a, b: False if {a["id"], b["id"]} == {me["id"], t["id"]} else near(a, b)
    hold(sim, me["id"], t["id"])
    evs = run(sim, DUSK + 2, free=[t])
    (miss,) = of(evs, "missed")
    assert miss.tick == DUSK and miss.data == {"contract": con.id, "clause": 1, "to": me["id"], "due": TICKS_PER_DAY + NOON}
    assert not of(evs, "breach") and record(sim)["clauses"][1]["due"] == TICKS_PER_DAY + NOON
    assert any("couldn't find" in r for r in t["recent"])
    for x in (me, t):
        x["sleep_tick"] = sim.state["tick"] + 3 * TICKS_PER_DAY
        x["needs"]["fatigue"] = 0
    sim._schedule_wake = lambda *a, **k: None
    seen = []
    while sim.state["tick"] < 2 * TICKS_PER_DAY + NOON + 2:
        for x in (me, t):
            x["needs"]["fatigue"] = 0
        if t["override"] is not None and t["override"]["do"] != "deliver":
            t["override"] = None
        n = len(sim.events)
        sim.step([])
        check(sim, n)
        seen += of(sim.events[n:], "missed", "breach", "kept", "deliver_due")
    # two more errands, then no due time and no errand: nothing lapses, and nobody is at fault
    assert [e.kind for e in seen] == ["deliver_due", "missed", "deliver_due", "missed"] and seen[-1].data["due"] is None
    c = record(sim)["clauses"][1]
    assert (c["state"], c["owed"], c["misses"]) == ("open", 1, 3) and seen[-1].tick < sim.state["tick"] - TICKS_PER_DAY // 2
    assert not any(k.startswith("broke:") for k in me["beliefs"])
    assert f"{t['name']} owes you 1 food when you next meet." in standing(sim, me, t)
    # the next time the two are in reach it is handed over by rule; or, with nothing left to hand over, broken
    sim._near = near
    t.update(place=me["place"], route=None, asleep=False, override=None)
    me["asleep"] = False
    t["inv"]["food"], food = (2 if has else 0), me["inv"]["food"]
    sim.state["market_food"] = 0  # 71: and the stall has none, so it couldn't have had it (Contracts._short)
    sim._eat = lambda a: None
    n = len(sim.events)
    sim.step([])
    check(sim, n)
    (end,) = of(sim.events[n:], "kept", "breach")
    assert sim.state["contracts"]["open"] == []
    if has:
        assert end.kind == "kept" and me["inv"]["food"] == food + 1 and end.parents[:2] == [con.id, c["weighed"]]
    else:
        assert end.kind == "breach" and end.data["why"] == "couldn't" and end.data["short"] == "stall"
        assert f"broke:{t['id']}" in me["beliefs"]


# ------------------------------------------------------------------ what the two owe, in every later talk
class Nays(Rec):
    """The stub, whose private decision on a line is always no."""

    def decide(self, req):
        reply = super().decide(req)
        if req.kind == "decide":
            return MindReply(json.dumps({"answer": "no"}, sort_keys=True), reply.model, reply.sampling, reply.finish_reason)
        return reply


def test_a_later_answer_says_what_is_owed_between_the_two():
    sim, me, t, mind = pair(mind=Nays())
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    say(sim, t, "Good day to you.")
    p = mind.of("answer", t["id"])[-1].prompt
    owes = f"refused them 0 times. You owe {me['name']} 1 food by dusk today. That promise stands. {me['name']} owes you nothing."
    assert owes in p and "owe them nothing" not in p
    # its no to the line is a no to anything more, never to what it owes (the words read: 5 of 24 called the promise off)
    assert contracts.HELD_NO in S.typed_choice("no", None, "X", 0, 0) and contracts.HELD_NO not in p
    assert f"about {me['name']} today: {contracts.HELD_NO_OWING} Today you have given" in p
    d = mind.of("decide", t["id"])[-1].prompt  # and its private decision on the line is asked with the same record
    assert f"You owe {me['name']} 1 food by dusk today." in d and "owe them nothing" not in d
    sim2, me2, t2, mind2 = pair(mind=Nays())
    put(sim2, promise(t2, want={"food": 1}, mine={"coin": 5}))
    say(sim2, t2, "Good day to you.")
    p = mind2.of("answer", t2["id"])[-1].prompt
    assert f"refused them 0 times. You owe {me2['name']} nothing. {me2['name']} owes you 5 coin by dusk today." in p
    assert "owe them nothing" not in p and contracts.HELD_NO in p and "That promise stands" not in p
    # and its answer opens with what it is owed, a field of one value, before its words (the words read: one answer
    # in eight turned that debt round, twice; Steering 2026-12-03 12:16Z). A villager that owes keeps the plain answer
    req2, req = mind2.of("answer", t2["id"])[-1], mind.of("answer", t["id"])[-1]
    assert req2.view["hands"] == [["owed to you", "5 coin by dusk today"]] and "hands" not in req.view
    assert 'For kind=answer: {"owed to you":"5 coin by dusk today","says":"..."' in req2.prompt
    schema = schema_for(req2)
    assert list(schema["properties"])[0] == "owed to you" == schema["required"][0]
    assert schema["properties"]["owed to you"] == {"type": "string", "enum": ["5 coin by dusk today"]}
    assert json.loads(mind2.decide(req2).raw_output)["owed to you"] == "5 coin by dusk today"
    assert "owed to you" not in req.prompt and "owed to you" not in schema_for(req)["properties"]
    sim3, me3, t3, mind3 = pair()
    say(sim3, t3, "Good day to you.")
    assert "you owe them nothing" in mind3.of("answer", t3["id"])[-1].prompt  # nothing open: the line as it was


def test_a_line_once_heard_is_answered_on_what_the_two_owe_each_other():
    """Engine 55 put what is owed in the answer's own tail and left "you owe them nothing" in the tails of a line
    once heard (text-1's second call), which are the prompts a mind with a hearer writes its words on. A villager
    that held a yes for the speaker and owed them food was told it owed nothing."""
    sim, me, t, mind = pair()  # the stub's private decision on a line is yes: the answer has `gives`, and `told`
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    say(sim, t, "Don't forget our deal.")
    req = mind.of("answer", t["id"])[-1]
    owes = f"You owe {me['name']} 1 food by dusk today. That promise stands. {me['name']} owes you nothing."
    assert req.view["gives"] == ["food", "nothing"] and set(req.told) == {"food", "nothing"}
    for p in (req.prompt, *req.told.values()):
        assert owes in p and "owe them nothing" not in p
    # and where the speaker is the one who owes, the heard line's prompt states it beside the field that says so
    sim2, me2, t2, mind2 = pair()
    put(sim2, promise(t2, give={}, want={"food": 1}, mine={"coin": 5}))
    say(sim2, t2, "Don't forget our deal.")
    req2 = mind2.of("answer", t2["id"])[-1]
    for p in (req2.prompt, *req2.told.values()):
        assert f"You owe {me2['name']} nothing. {me2['name']} owes you 5 coin by dusk today." in p
        assert '"owed to you":"5 coin by dusk today"' in p and "owe them nothing" not in p
    # a world with no open promise is told what engine 55 told it
    sim3, me3, t3, mind3 = pair()
    say(sim3, t3, "Don't forget our deal.")
    assert all("you owe them nothing." in p and "owes you" not in p for p in mind3.of("answer", t3["id"])[-1].told.values())
    assert req.view["typed"]["told"] == {g: S.prompt_hash(p) for g, p in req.told.items()}


@pytest.mark.parametrize("how", ["settles", "idles", "cant"])
def test_what_a_taken_body_owes_with_no_due_time_waits_an_hour_for_the_player(how):
    # Review at #136 (reviews/repros/contract-1/owedbody.py): the rule handed an `owed` clause over, or broke it, in
    # the name of a body the player had just taken. Steering 2026-12-03 23:50Z: for an hour after each order it is
    # the player's to settle; after an idle hour the body's own day keeps its word, or finds it can't
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))  # t owes the body 1 food
    c = record(sim)["clauses"][1]
    c["owed"], c["misses"], c["will"], c["weighed"] = 1, 3, 1, record(sim)["id"]  # as _deliver_ended leaves it
    t["inv"]["food"], food = (0 if how == "cant" else 2), me["inv"]["food"]
    sim._eat = lambda a: None
    n = len(sim.events)
    sim.step([{"kind": "possess", "agent": t["id"]}])  # the player takes the one who owes; the two stay in reach
    assert sim._possessed(t) and not sim._possessed(me) and sim._near(t, me)
    run(sim, sim.state["tick"] + 3)
    assert not of(sim.events[n:], "kept", "breach") and c["state"] == "open"  # nothing by rule in the player's hour
    if how == "idles":  # no order for an hour: its own day hands it over, as any villager's would
        (kept,) = of(run(sim, sim.state["tick"] + S.IDLE_TICKS), "kept")
        assert kept.actor == t["id"] and sim.events[kept.parents[-1]].kind != "act" and sim._possessed(t)
        assert kept.data["gives"] == {"food": 1} and sim.state["contracts"]["open"] == []
        return
    evs = put(sim, {"kind": "act", "action": "settle", "target": me["id"]})
    (rc,) = [e for e in of(evs, "receipt") if e.data["action"] == "settle"]
    if how == "settles":  # the player hands it over, as it would a due clause
        (kept,) = of(evs, "kept")
        assert kept.actor == t["id"] and kept.data["gives"] == {"food": 1} and rc.data["why"] == "settled"
        assert me["inv"]["food"] == food + 1 and sim.state["contracts"]["open"] == []
    else:  # or can't, and no word is broken in its name while the hour runs
        assert (rc.data["ok"], rc.data["why"]) == (False, "nothing to give") and not of(evs, "kept", "breach")
        n = len(sim.events)
        for _ in range(S.IDLE_TICKS + 1):  # (stepped bare: the log's own check wants the `missed` events this
            t["inv"]["food"] = 0           # test's clause never had; its work brings food in, taken away here)
            sim.state["market_food"] = 0   # 71: nor can it buy it, so it couldn't (Contracts._short)
            sim.step([])
        (br,) = of(sim.events[n:], "breach")  # the hour over, its own day finds it has nothing to hand over
        assert br.actor == t["id"] and br.data["why"] == "couldn't" and br.tick >= rc.tick + S.IDLE_TICKS
        assert br.data["short"] == "stall"


@pytest.mark.parametrize("how", ["settles", "idles", "stays"])
def test_a_delivery_under_way_when_a_player_takes_the_body_waits_an_hour_for_the_player(how):
    # the same rule for an errand that had set out. The player settles it by hand; or leaves the body idle, and
    # after the hour its own day walks on and hands it over; or keeps the body busy past the due time, which is no
    # fault of the body's: it owes it at the next slot (`missed`, why "held"), not counted toward its misses
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    t["override"] = None
    t.update(place=next(p for p in ("woods", "market", "plaza", "workshop") if p != me["place"]), route=None)
    n, took = len(sim.events), None
    while sim.state["tick"] < DUSK + 2:
        m, acts, done = len(sim.events), [], of(sim.events[n:], "kept")
        if of(sim.events[n:], "deliver_due") and took is None:
            acts, took = [{"kind": "possess", "agent": t["id"]}], sim.state["tick"]
        elif how == "settles" and took is not None and sim._near(t, me) and not done:
            acts = [{"kind": "act", "action": "settle", "target": me["id"]}]
        elif how == "settles" and took is not None and not done:
            t.update(place=me["place"], route=None)  # the player walks its body over
        elif how == "stays" and took is not None:
            acts = [{"kind": "act", "action": "say", "target": me["id"], "text": "Wait."}]  # any order: the hour restarts
        sim.step(acts)
        check(sim, m)
    evs, c = sim.events[n:], con.data["clauses"][1]
    assert took is not None and not of(evs, "breach")
    if how == "stays":
        (miss,) = of(evs, "missed")
        assert miss.tick == DUSK + 1 and miss.actor == t["id"] and not of(evs, "kept")
        assert bare_missed(miss) == {"contract": con.id, "clause": 1, "to": me["id"], "due": TICKS_PER_DAY + NOON,
                                     "why": "held"}
        now = record(sim)["clauses"][1]
        assert (now["state"], now["due"], now.get("misses", 0)) == ("open", TICKS_PER_DAY + NOON, 0)
        return
    (kept,) = of(evs, "kept")
    assert not of(evs, "missed") and sim.state["contracts"]["open"] == [] and kept.parents[0] == con.id and c["due"] == DUSK
    by = sim.events[kept.parents[-1]]
    if how == "settles":
        assert by.kind == "act" and t["override"] is None  # and the errand ends with its clause
    else:
        assert by.kind == "deliver_due" and kept.tick >= took + S.IDLE_TICKS and sim._possessed(t)


@pytest.mark.parametrize("idle", [False, True])
def test_a_players_own_word_is_never_kept_for_it_and_is_broken_past_its_due_time(idle):
    # C6, C7, as Steering confirmed 2026-12-03 23:53Z: what the player itself promised is handed over only by its
    # `settle`, whether it keeps its body busy or leaves it idle, and past due it is a breach, because it chose it
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))  # food now, on credit: the body owes 5 coin by dusk
    n = len(sim.events)
    while sim.state["tick"] < DUSK + 2:
        m = len(sim.events)
        sim.step([] if idle else [{"kind": "act", "action": "say", "target": t["id"], "text": "Soon."}])
        check(sim, m)
    evs = sim.events[n:]
    (br,) = of(evs, "breach")
    assert br.actor == me["id"] and br.tick == DUSK + 1 and br.data["why"] == "late"
    assert not of(evs, "kept", "missed", "weighed", "deliver_due")


def test_a_players_own_word_is_its_bodys_once_the_player_lets_that_body_go():
    # Steering 2026-12-03 23:53Z asked what happens: the goods went to that body, so the clause is its own, as any
    # villager's is. Its nature decides (`weighed`) and its errand hands it over
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, want={"food": 1}, mine={"coin": 5})), "contract")[0]
    sim.step([{"kind": "release"}])
    sim._keep_limit = lambda o, w: 1000
    evs = run(sim, DUSK + 2, free=[me])
    (w,), (kept,) = of(evs, "weighed"), of(evs, "kept")
    assert w.actor == kept.actor == me["id"] and kept.parents[0] == con.id and kept.data["gives"] == {"coin": 5}
    assert sim.events[kept.parents[-1]].kind == "deliver_due" and not of(evs, "breach", "missed")


# ------------------------------------------------------------------ what the player is sent
def test_the_one_it_was_owed_sees_the_breach_and_never_why():
    sim, me, t, _ = pair()
    never(sim)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    evs = run(sim, DUSK + 2, free=[t])
    br, w = of(evs, "breach")[0], of(evs, "weighed")[0]
    e = {"id": br.id, "tick": br.tick, "kind": br.kind, "origin": br.origin, "actor": br.actor, "data": br.data,
         "parents": br.parents}
    assert inhabitant.witnessed(e, me["id"], set(), br.tick)
    assert inhabitant.scrub(e, me["id"])["data"] == {"contract": br.data["contract"], "clause": 1, "to": me["id"],
                                                     "owed": {"food": 1}}
    we = {"id": w.id, "tick": w.tick, "kind": w.kind, "origin": w.origin, "actor": w.actor, "data": w.data,
          "parents": w.parents}
    assert not inhabitant.witnessed(we, me["id"], {t["id"]}, w.tick)  # nor the roll that decided it


# ------------------------------------------------------------------ whole days, checked and replayed
def session(seed, check=True, switch=False):
    """A day and a half of play in a world that holds promises: prepaid and on-credit offers at whoever is in reach,
    about half of what the body owes paid, lines and gifts between, under every invariant. `switch`: the player
    also changes body now and then, to one in reach that owes something where there is one. A farmer's harvest is
    the player's to sell (Engine 157, P1-4: no rule sells a held body's): carrying 8 more than the rule would keep,
    it goes to the market and sells it (156's rule had sold it down as it was made, so 156 never did)."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes()
    sim = Sim(seed, 30, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck = Checker(sim)
    assert not ck.step([{"kind": "possess", "agent": b}])
    me, rng = ag[b], random.Random(seed)
    for i in range(TICKS_PER_DAY * (4 if switch else 3) // 2):
        tick = sim.state["tick"]
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(me, o) and not o["asleep"]]
        slots = [d for d in (tick - tick % TICKS_PER_DAY + s + k * TICKS_PER_DAY for k in (0, 1) for s in (NOON, DUSK))
                 if d - tick >= contracts.DUE_MIN]
        acts = []
        owing = [o for o in near if sim._owed(o) and ag[o]["role"] in WORKPLACE] if switch and i % 7 == 3 else []
        if owing or (switch and near and i % 7 == 3 and rng.random() < 0.3):
            to = rng.choice(owing or [o for o in near if ag[o]["role"] in WORKPLACE] or [b])
            if to != b:
                acts, b, me = [{"kind": "possess", "agent": to}], to, ag[to]
        elif near and i % 3 == 0:
            t = rng.choice(near)
            acts = [rng.choice((promise(ag[t], give={"coin": rng.randint(3, 9)}, theirs={"food": 1}, due=rng.choice(slots)),
                                promise(ag[t], want={"food": 1}, mine={"coin": rng.randint(3, 9)}, due=rng.choice(slots)),
                                promise(ag[t], mine={"food": 1}, theirs={"coin": 3}, due=rng.choice(slots)),
                                promise(ag[t], mine={"coin": 2}, due=rng.choice(slots))))]
        elif i % 3 == 2 and me["role"] == "farmer" and (inhabitant.view(sim, b)["offer"].get("sell_food")
                                                       or me["inv"]["food"] > sim._food_keep(me) + 8):
            acts = [{"kind": "act", "action": "sell_food"} if me["place"] == "market" else
                    {"kind": "act", "action": "go_to", "place": "market"}] if me["route"] is None else []
        elif near and i % 3 == 1:
            owed = [o for o in near if sim._owed(b, o) or sim._broken_to(ag[o], b) is not None]
            acts = [{"kind": "act", "action": "settle", "target": rng.choice(owed)}] if owed and rng.random() < 0.5 else \
                [{"kind": "act", "action": "say", "target": rng.choice(near), "text": "Good day to you."}]
        bad = ck.step(acts) if check else sim.step(acts)
        assert not bad, bad
    sim.finish()
    return sim


# seed 11 replaced 3 on engine 65 (deliberate-fly): in seed 3 the body no longer meets a party it broke its word to
# while holding what it owes, so no `mended` is written (seeds 1 to 20: 13 mends in 10 seeds with deliberations held, 11 in 8 with them flown;
# Steering 2026-12-05 11:57Z). Mending itself is driven by constructed tests: test_a_late_settle_makes_good_a_broken_word
# here, and test_a_villager_that_couldnt_makes_good_when_it_next_meets_them_with_the_goods in test_contract2.py
@pytest.mark.parametrize("seed", [1, 2, 11])
def test_a_played_world_holds_every_invariant_and_replays(seed):
    sim = session(seed)
    ev = sim.events
    made = of(ev, "contract")
    assert len(made) >= 3 and not promise_violations(ev)
    ends = of(ev, "kept", "breach")
    assert ends and {e.kind for e in ends} >= {"kept"} and of(ev, "mended")  # a broken word is made good in each
    for c in made:  # each promised clause ends once, or is still open
        for i, cl in enumerate(c.data["clauses"]):
            if cl["due"] is None:
                continue
            n = len([e for e in ends if e.data["contract"] == c.id and e.data["clause"] == i])
            still = any(r["id"] == c.id and r["clauses"][i]["state"] == "open" for r in sim.state.get("contracts", {}).get("open", []))
            assert n + still == 1, (c.id, i)
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()


@pytest.mark.parametrize("seed", [2, 3, 9, 11])
def test_a_played_world_with_body_switches_holds_every_invariant_and_replays(seed):
    # Review at #136: the player takes bodies that owe something, some of them on their way to hand it over. What
    # the rules leave to the player they leave alone (promise_violations), and no errand outlives its clause
    # (state_violations). On the engine before that fix seeds 3, 9 and 11 each broke one of the two; in seed 2 a
    # taken body left idle hands over by its own day, which is the rule
    sim = session(seed, switch=True)
    ev = sim.events
    assert len(of(ev, "possess")) >= 5 and len(of(ev, "contract")) >= 5 and of(ev, "kept") and of(ev, "deliver_due")
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()


def test_the_invariants_catch_a_record_the_log_never_made_and_a_breach_before_its_time():
    sim, me, t, _ = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    rec = record(sim)
    rec["clauses"][1]["what"] = {"food": 2, "things": [1]}
    assert contract_violations(sim)
    rec["clauses"][1]["what"] = {"food": 1}
    assert not contract_violations(sim)
    n = len(sim.events)
    sim._breach(rec, 1)
    assert any("breach" in v for v in promise_violations(sim.events, n))
    sim2, me2, t2, _ = pair(contracts=False)
    sim2.state["contracts"] = {"open": []}
    assert contract_violations(sim2) == ["contracts in a world whose stakes have none"]
    sim3, me3, t3, _ = pair()  # and a word mended twice, or by handing over something else
    br = broke(sim3, me3, t3)
    put(sim3, {"kind": "act", "action": "settle", "target": t3["id"]})
    n = len(sim3.events)
    for gives in ({"coin": 5}, {"coin": 1}):
        sim3._emit("mended", "rule", me3["id"], {"contract": br.data["contract"], "clause": br.data["clause"],
                                                 "to": t3["id"], "gives": gives, "breach": br.id, "back": 100}, [br.id])
    assert len([v for v in promise_violations(sim3.events, n) if "mended" in v]) == 2


# ------------------------------------------------------------------ the flag, and a promise over the runner
def test_the_flag_starts_a_new_world_only_and_the_runner_takes_a_promise(tmp_path, monkeypatch):
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 6, 20, relay=True, contracts=True)
    assert persist.config(out)["contracts"] == {} and r.sim.state["stakes"]["contracts"] == {}
    assert r.sim.events[0].data["population"]["stakes"]["contracts"] == {}
    assert r.verbs()["act"]["later"] == {"give": ["food", "coin"], "want": ["food", "coin"], "due": {"72": "noon", "108": "dusk"}}
    while r.sim.state["tick"] < TICKS_PER_DAY // 2:
        r.step()
    sim = r.sim
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40)
    assert r.inhabit(b, "c1") is None
    r.step()
    me = sim.state["agents"][b]

    def submit(iid, args):
        return r.submit(intent(iid, "act", args, sim.state["tick"]), client="c1", scope="inhabitant")

    for _ in range(40):
        to = [o for o in sim.state["agents"] if o["id"] != b and sim.reach(me, o) and not o["asleep"]]
        if to:
            break
        r.step()
    t, due = to[0]["id"], TICKS_PER_DAY + NOON
    for iid, args in (("x1", {"action": "offer", "target": t, "give": {}, "want": {}, "later": {"give": {}, "want": {}, "due": due}}),
                      ("x2", {"action": "offer", "target": t, "give": {}, "want": {}, "later": {"give": {"coin": 1}, "want": {}, "due": due + 1}}),
                      ("x3", {"action": "settle", "target": t, "later": {"give": {"coin": 1}, "want": {}, "due": due}})):
        assert submit(iid, args)["reason"] == "bad_args", iid
    n = len(sim.events)
    assert submit("o1", {"action": "offer", "target": t, "give": {}, "want": {}, "later": {"give": {"coin": 1}, "want": {}, "due": due}}) is None
    (iid, ack, seen, view), = r.take_due()
    assert iid == "o1" and ack["status"] == "applied"
    offered = [e for e in sim.events[n:] if e.kind == "offered"]
    assert sim.events[n].data["later"] == {"give": {"coin": 1}, "want": {}, "due": due} and (not offered or offered[0].data["later"]["due"] == due)
    assert submit("s1", {"action": "settle", "target": t}) is None
    r.step()
    r.finish()
    plain = str(tmp_path / "plain")
    p = live.LiveRunner(plain, StubMind(), 6, 12)
    assert "contracts" not in persist.config(plain) and "later" not in p.verbs()["act"]
    assert p.inhabit(0, "c1") is None
    bad = p.submit(intent("o1", "act", {"action": "offer", "target": 1, "give": {}, "want": {}, "later": {"give": {"coin": 1}, "want": {}, "due": due}}, p.sim.state["tick"]), client="c1", scope="inhabitant")
    assert bad["reason"] == "bad_args"  # a world that holds no promises takes none
    p.finish()

    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    with pytest.raises(SystemExit, match="started without --contracts"):
        live.main(["--out", plain, "--no-warm-up", "--contracts"])
    build_2 = ["--things", "--hold", "--typed", "--consent", "private", "--relay", "--relay-voice"]  # --sandbox to 2026-12-08
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8"] + build_2)
    assert "contracts" not in serve.stakes  # the stake is set by its flag or by the preset, never by the other flags
    live.main(["--out", str(tmp_path / "sc"), "--no-warm-up", "--agents", "8", "--contracts"] + build_2)
    assert serve.stakes["contracts"] == {} and {"things", "hold", "relay"} <= set(serve.stakes)
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert serve.stakes["contracts"] == {"propose": 1, "vows": 1, "between": 1, "plans": 1, "plans_mine": 1}  # part of --sandbox since 2026-12-08; plans since engine 85, the player's half since 86


def test_the_clients_promise_rules_are_the_engines():
    """client/godot/scripts/promise_list.gd mirrors the due slots, the day's length and a promise's limits, so the
    Trade panel offers only due times and counts the engine takes. A change to one fails here until the other follows."""
    import os
    import re
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "client", "godot", "scripts",
                            "promise_list.gd")).read()
    const = lambda name: re.search(rf"^const {name} := (.+?)\s*(?:#.*)?$", src, re.M).group(1)  # noqa: E731
    assert json.loads(re.sub(r"(\d+):", r'"\1":', const("SLOTS"))) == {str(k): v for k, v in contracts.SLOTS.items()}
    assert int(const("DAY")) == TICKS_PER_DAY and int(const("DUE_MIN")) == contracts.DUE_MIN
    assert int(const("MAX_DAYS")) == DEFAULTS["max_days"]
    assert json.loads(const("MAX")) == {"food": DEFAULTS["max_food"], "coin": DEFAULTS["max_coin"]}
    assert json.loads(const("COUNTS")) == list(contracts.COUNTS)
