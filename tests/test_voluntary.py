"""Voluntary performance (Steering 2026-12-05 09:59Z, from joon's local research review, item 5): a clause is
discharged only by the give the rules make for it, never by another give between the same people or to someone
else, and never twice. Four gives, each under a player's own word, a villager's T1 promise and mending:
  - a partial give (less than owed);
  - an early give (before the due time);
  - a give to a third party instead of the one owed;
  - a give across a sleep boundary (made while one of them sleeps, or for a clause due after a night).
A clause ends by `kept` (settle, the deliver errand, or the owed-by-rule hand-over) or `breach`, once; a breach is
made good by `mended`, once. A gift (an offer with nothing asked) or a typed ask's give moves goods and settles
nothing. A give of a good the giver owes, a step's (a villager's plan or turn, an idle body's, the player's chip), is
paid toward that debt since part B and player symmetry (Steering 2026-12-11 15:35Z, 16:13Z and 16:15Z), and the one
that pays the last of it is what the `kept` or `mended` cites. The played worlds at the end mix all four with body switches over three days and replay identically."""
import json
import random
from collections import Counter

import pytest

from asiimov.events import Event
from asiimov.invariants import Checker, deal_violations, promise_violations
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from test_contract2 import ASK, Gives, broken, short
from test_contracts import DUSK, NOON, broke, check, of, own_food, pair, promise, put, receipt, run, stakes
from test_relay import others, say
from test_talk1 import hold


def gift(t, **what):
    """An offer that gives `what` now and asks nothing: a give outside any promise."""
    return {"kind": "act", "action": "offer", "target": t["id"], "give": dict(what), "want": {}}


def settle(t):
    return {"kind": "act", "action": "settle", "target": t["id"]}


def ends(sim):
    """Every clause in the log ended at most once, by the one who owed it, to the one it was owed, with what it
    was owed; one still open in the state has no end; every breach is made good at most once, by its breaker, to
    the one it wronged, with what it left owed. Returns the ends by (contract, clause) and the mends by breach."""
    ev = sim.events
    made = {e.id: e for e in ev if e.kind == "contract"}
    done, mends = Counter(), Counter()
    for e in ev:
        if e.kind in ("kept", "breach"):
            c = made[e.data["contract"]].data["clauses"][e.data["clause"]]
            done[(e.data["contract"], e.data["clause"])] += 1
            assert (e.actor, e.data["to"]) == (c["by"], c["to"]), e
            assert e.data["gives" if e.kind == "kept" else "owed"] == c["what"], e
        elif e.kind == "mended":
            b = ev[e.data["breach"]]
            mends[b.id] += 1
            assert b.kind == "breach" and (e.actor, e.data["to"], e.data["gives"]) == (b.actor, b.data["to"], b.data["owed"])
            assert (e.data["contract"], e.data["clause"]) == (b.data["contract"], b.data["clause"]) and e.tick > b.tick
    assert all(n == 1 for n in done.values()) and all(n == 1 for n in mends.values()), (done, mends)
    still = {(rec["id"], i) for rec in sim.state.get("contracts", {}).get("open", [])
             for i, c in enumerate(rec["clauses"]) if c["state"] == "open"}
    for cid, e in made.items():  # every later clause in the log: ended by one event, or still open (Review of #147:
        for i, c in enumerate(e.data["clauses"]):  # a clause closed with no event to say so is caught here)
            if c["due"] is not None:  # (a side handed over now, with the deal, has no due time)
                assert ((cid, i) in done) != ((cid, i) in still), (cid, i)
    return done, mends


def clause(sim, a, b):
    (rec,) = sim._between(a["id"], b["id"])
    (i,) = [i for i, c in enumerate(rec["clauses"]) if c["state"] == "open"]
    return rec, i, rec["clauses"][i]


def asleep_at_home(sim, sleeper, *with_it):
    """`sleeper` asleep at its home, with `with_it` beside it there (in reach), for a refusal to be the sleep's."""
    sleeper["place"] = sleeper["home"]
    for x in with_it:
        x["place"] = sleeper["home"]
        if x["override"] and "place" in x["override"]:
            x["override"]["place"] = sleeper["home"]
    sleeper["asleep"] = True


def near_villager(sim, me, *skip):
    """A villager of another family at the body's place, held there, with food and coin to give."""
    fam = set(sim.state["families"][me["family"]]["members"]) | {x["id"] for x in skip}
    u = next(o for o in others(sim, me) if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"])
    hold(sim, u["id"])
    u["inv"]["food"], u["inv"]["coin"] = 6, 40
    return u


# ------------------------------------------------------------------ a player's own word: 5 coin owed by dusk
def owing():
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    return sim, me, t


def test_player_partial_give_settles_nothing_and_the_whole_is_still_owed():
    sim, me, t = owing()
    rec, i, c = clause(sim, me, t)
    coin = t["inv"]["coin"]
    evs = put(sim, gift(t, coin=4))
    assert of(evs, "deal") and t["inv"]["coin"] == coin + 4  # the 4 coin moved, as a gift
    assert not of(evs, "kept") and c["state"] == "open" and c["what"] == {"coin": 5}
    me["inv"]["coin"] = 4  # and less than owed in hand: settle can't hand over part of it
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "nothing to give" and c["state"] == "open"
    (b,) = of(run(sim, DUSK + 2), "breach")
    assert b.data["owed"] == {"coin": 5} and b.data["contract"] == rec["id"]
    ends(sim)


def test_player_whole_gift_to_the_one_owed_before_due_settles_nothing(no_engine_155):
    # Review of #147: exactly what is owed, to the one owed, early, as a gift and not with settle (before 155)
    sim, me, t = owing()
    rec, i, c = clause(sim, me, t)
    evs = put(sim, gift(t, coin=5))
    assert of(evs, "deal") and not of(evs, "kept") and c["state"] == "open" and rec in sim.state["contracts"]["open"]
    (b,) = of(run(sim, DUSK + 2), "breach")
    assert b.data["owed"] == {"coin": 5}
    ends(sim)


@pytest.mark.parametrize("coin,more", [(5, None), (7, {"coin": 2})])
def test_player_whole_handover_to_the_one_owed_before_due_settles_it(coin, more):
    # Engine 155 (sim_deals.OFFER_GIFT_SETTLES): a handover that covers what is owed keeps it; only the rest is a gift
    sim, me, t = owing()
    rec, i, c = clause(sim, me, t)
    evs = put(sim, gift(t, coin=coin))
    (k,) = of(evs, "kept")
    assert k.data["gives"] == {"coin": 5} and c["state"] == "done"
    assert [d.data["gives"] for d in of(evs, "deal")] == ([more] if more else [])
    assert not of(run(sim, DUSK + 2), "breach", "missed")
    ends(sim)


def test_player_early_give_is_kept_once_and_nothing_falls_due_after():
    sim, me, t = owing()
    rec, i, c = clause(sim, me, t)
    assert sim.state["tick"] < c["due"] - 20
    (k,) = of(put(sim, settle(t)), "kept")
    assert k.tick < c["due"] and c["state"] == "done"
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "nothing owed"
    evs = put(sim, gift(t, coin=5))  # a gift after it is a gift
    assert of(evs, "deal") and not of(evs, "kept", "mended")
    assert not of(run(sim, DUSK + 3), "kept", "breach", "missed")
    ends(sim)


def test_player_give_to_a_third_party_settles_nothing():
    sim, me, t = owing()
    u = near_villager(sim, me, t)
    rec, i, c = clause(sim, me, t)
    assert receipt(put(sim, settle(u)), "settle").data["why"] == "nothing owed"
    evs = put(sim, gift(u, coin=5))
    assert of(evs, "deal") and not of(evs, "kept") and c["state"] == "open"
    (b,) = of(run(sim, DUSK + 2), "breach")
    assert (b.data["to"], b.data["contract"]) == (t["id"], rec["id"])
    ends(sim)


def test_player_give_across_a_sleep_boundary():
    sim, me, t, _ = pair()
    due = TICKS_PER_DAY + NOON  # owed by noon tomorrow: a night between
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}, due=due))
    rec, i, c = clause(sim, me, t)
    asleep_at_home(sim, t, me)
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "target asleep" and c["state"] == "open"
    t["asleep"] = False
    (k,) = of(put(sim, settle(t)), "kept")  # handed over the evening before
    assert k.tick < due and c["state"] == "done"
    assert not of(run(sim, due + 3), "kept", "breach", "missed")  # the night and the due time pass: nothing more
    ends(sim)


# ------------------------------------------------------------------ a villager's T1 promise: 1 food to the player
def promised(food=0, coin=40):
    sim, me, t, mind = short(food=food, coin=coin)
    evs = say(sim, t, ASK)
    assert of(evs, "contract")
    return sim, me, t


def test_t1_partial_give_nothing_moves_and_it_is_broken_once_and_meant_to_be_made_good():
    sim, me, t = promised()
    rec, i, c = clause(sim, t, me)
    food, n0 = me["inv"]["food"], len(sim.events)
    run(sim, c["due"] - 1)  # kept where it stands (the test's hold)
    t["inv"]["food"], t["inv"]["coin"] = 0, 0  # with less than owed, and no price for it, as it falls due
    evs = run(sim, c["due"] + 2)
    assert not of(evs, "kept") and me["inv"]["food"] == food + own_food(sim, me, n0)  # (its own day's, Engine 157)
    (b,) = of(evs, "breach")
    # 71: it held the food in its window (the test's hold), so "late" is the true why when it meant to keep it
    assert b.data["owed"] == {"food": 1} and b.data["why"] in ("late", "wouldn't")
    ends(sim)


def test_t1_early_give_outside_the_promise_settles_nothing_and_the_promise_is_kept_once():
    sim, me, t = promised()
    rec, i, c = clause(sim, t, me)
    t["inv"]["food"] = 6  # food to spare now: a typed ask is a plain give
    evs = say(sim, t, ASK)
    assert not of(evs, "contract", "kept") and c["state"] == "open"
    (d,) = of(evs, "deal")  # the whole owed (1 food), to the one owed, before due, as a typed ask's give
    assert (d.data["from"], d.data["to"], d.data["food"]) == (t["id"], me["id"], 1)
    t["override"], t["sleep_tick"] = None, c["due"] + 40
    sim._keep_limit = lambda o, w: 1000  # it means to keep it
    evs = run(sim, c["due"] + 2)
    (k,) = of(evs, "kept")
    assert k.tick <= c["due"] and k.data["gives"] == {"food": 1} and not of(evs, "breach")
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "nothing owed"  # the player owes nothing back
    ends(sim)


def test_t1_give_to_a_third_party_settles_nothing_and_the_promise_stays_the_first_bodys():
    sim, me, t = promised()
    rec, i, c = clause(sim, t, me)
    u = near_villager(sim, me, t)
    sim.step([{"kind": "possess", "agent": u["id"]}])  # the player takes another body and asks the one who promised
    t["inv"]["food"] = 6
    evs = say(sim, t, ASK)
    assert not of(evs, "kept") and c["state"] == "open" and c["to"] == me["id"]
    t["override"], t["sleep_tick"] = None, c["due"] + 40
    me["sleep_tick"] = c["due"] + 40
    sim._keep_limit = lambda o, w: 1000
    evs = run(sim, c["due"] + 2)
    assert not [e for e in evs if e.kind in ("kept", "breach") and e.data["to"] == u["id"]]
    assert len(of(evs, "kept", "breach")) == 1
    ends(sim)


def test_t1_across_a_night_ends_once_and_never_while_either_sleeps():
    sim, me, t, _ = short()
    run(sim, DUSK - 4)  # late afternoon: the next slot at least the least off is noon tomorrow
    t["inv"]["food"], t["inv"]["coin"] = 0, 40  # (what its day brought in, gone again: nothing to spare)
    evs = say(sim, t, ASK)
    assert of(evs, "contract")
    rec, i, c = clause(sim, t, me)
    assert c["due"] == TICKS_PER_DAY + NOON
    t["override"], t["sleep_tick"] = None, sim.state["tick"] + 30  # its own evening: it goes home and sleeps
    sim._keep_limit = lambda o, w: 1000
    ck, slept = Checker(sim), False
    while sim.state["tick"] <= c["due"] + 2:
        n = len(sim.events)
        assert not ck.step([])
        slept = slept or t["asleep"]
        for e in of(sim.events[n:], "kept", "deliver_due"):
            assert not t["asleep"] and not me["asleep"]
    assert slept and len(of(sim.events, "kept", "breach")) == 1
    ends(sim)


# ------------------------------------------------------------------ mending: a villager's, and a player's late settle
def test_mending_needs_the_whole_and_the_one_wronged_awake_and_in_reach_and_comes_once():
    sim, me, t, b = broken("couldn't")
    assert b.data["mend"] == 1
    sim.state["tick"] += 1
    t["inv"]["food"] = 0  # partial: nothing in hand
    sim._mends_due()
    assert not of(sim.events, "mended")
    t["inv"]["food"] = 2
    u = near_villager(sim, me, t)
    asleep_at_home(sim, me, t, u)  # across a sleep: the one it wronged asleep, a third party awake beside it
    sim._mends_due()
    assert not of(sim.events, "mended") and sim.state["contracts"]["mending"]
    me["asleep"] = False
    sim.state["tick"] += 1
    sim._mends_due()
    sim.state["tick"] += 1
    sim._mends_due()  # and again: nothing more
    (m,) = of(sim.events, "mended")
    assert m.data["to"] == me["id"] and m.data["gives"] == {"food": 1} and m.parents == [b.id]
    assert sim._broken_to(u, t["id"]) is None and not sim.state["contracts"]["mending"]
    assert not promise_violations(sim.events)
    ends(sim)


def test_a_gift_from_the_breaker_is_not_making_good():
    sim, me, t, b = broken("wouldn't")
    sim.state["contracts"]["mending"] = []  # whatever its draw, it isn't making good by rule here
    t["inv"]["food"] = 6
    evs = say(sim, t, ASK)  # a held yes with food to spare hands 1 food now
    assert not of(evs, "mended") and sim._broken_to(me, t["id"]) == b.id
    ends(sim)


def test_player_late_settle_needs_the_whole_the_one_wronged_awake_and_comes_once():
    sim, me, t, _ = pair()
    u = near_villager(sim, me, t)
    br = broke(sim, me, t)
    assert receipt(put(sim, settle(u)), "settle").data["why"] == "nothing owed"  # a third party
    put(sim, gift(u, coin=5))
    coin = me["inv"]["coin"]
    me["inv"]["coin"] = 4  # partial
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "nothing to give"
    put(sim, gift(t, coin=4))  # 4 coin as a gift: not making good
    assert sim._broken_to(t, me["id"]) == br.id and not of(sim.events, "mended")
    me["inv"]["coin"] = coin
    asleep_at_home(sim, t, me)  # across a sleep
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "target asleep"
    t["asleep"] = False
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "made good"
    assert receipt(put(sim, settle(t)), "settle").data["why"] == "nothing owed"
    (m,) = of(sim.events, "mended")
    assert m.data["gives"] == {"coin": 5} and m.data["breach"] == br.id
    ends(sim)


# ------------------------------------------------------------------ played: all four, mixed, over three days
def played(seed):
    """Three days of play in a world with villagers' promises: the body asks for food (T1), takes food on credit
    and promises coin, gives gifts to whoever is in reach (owed or not, less than or as much as owed), settles
    with whoever is in reach (owed or not, early or late, the one owed asleep or not), and now and then takes
    another body. Every decision yes and every ask heard. Every invariant at every tick."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1)
    sim = Sim(seed, 30, Gives(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 30)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(3 * TICKS_PER_DAY):
        tick, me = sim.state["tick"], ag[b]
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(me, o)]
        awake = [o for o in near if not ag[o]["asleep"]]
        acts = []
        if me["asleep"] or not near:
            pass
        elif i % 11 == 7 and awake and rng.random() < 0.4:
            b = rng.choice([o for o in awake if ag[o]["role"] in WORKPLACE] or [b])
            acts = [{"kind": "possess", "agent": b}] if b != me["id"] else []
        elif i % 4 == 0 and awake:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(awake), "text": ASK}]
        elif i % 4 == 1 and awake:
            due = rng.choice([d for d in (tick - tick % TICKS_PER_DAY + s + k * TICKS_PER_DAY
                                          for k in (0, 1) for s in (NOON, DUSK)) if d - tick >= 8])
            acts = [promise(ag[rng.choice(awake)], want={"food": 1}, mine={"coin": rng.randint(2, 6)}, due=due)]
        elif i % 4 == 2:
            what = rng.choice(({"coin": rng.randint(1, 6)}, {"food": 1}))
            if all(me["inv"][k] >= v for k, v in what.items()):
                acts = [gift(ag[rng.choice(near)], **what)]
        else:
            acts = [settle(ag[rng.choice(near)])]
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    return sim


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_of_every_give_discharges_each_clause_once_by_its_own_give_and_replays(seed):
    sim = played(seed)
    ev = sim.events
    done, mends = ends(sim)
    n = Counter(e.kind for e in ev)
    assert n["contract"] >= 5 and n["kept"] >= 3 and n["deal"] >= 5 and n["possess"] >= 3, n  # not vacuous
    assert any(e.data.get("proposed") for e in of(ev, "contract")), "a villager promised"
    why = Counter(e.data["why"] for e in of(ev, "receipt") if e.data["action"] == "settle")
    assert why["nothing owed"] and why["settled"], why  # wrong targets and right ones both tried
    for k in of(ev, "kept"):  # a clause is kept only by its own give: settle, the errand, the rule's hand-over, or
        # a give paid toward it (part B, player symmetry; seed 3: the idle body's own plan step, filed before the hold)
        assert all(ev[p].kind in ("contract", "act", "deliver_due", "weighed", "said") or (
            ev[p].kind == "receipt" and ev[p].data.get("why") == "paid"
            and ev[p].data.get("toward") == [k.data["contract"], k.data["clause"]]) for p in k.parents), k
    assert not promise_violations(ev)
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()
