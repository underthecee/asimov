"""part B (Steering 2026-12-11 15:35Z, plan/three-cores-steering.md "plan-step gives"): a villager's own give of a
good it owes the one it hands it to is paid toward that debt, as the ledger keeps its own books. The paid run's plan
steps handed coin to those they owed and the ledger moved nothing on it (results/raw/ledger-core/paid-run-acts/).
Same good only; partial payments add up; what is past the debt is a gift; a debt paid in full closes kept, or made
good if it was broken; the receipt says what it paid toward, and both minds note it."""
import json

import pytest

from asiimov.events import Event
from asiimov.invariants import contract_violations, paid_violations, promise_violations
from asiimov.own_acts import OwnActs
from asiimov.replay import replay
from test_contracts import DUSK, never, pair, promise, put, run


def owing(coin=5, **kw):
    """The body and a villager that owes it `coin` coin by dusk (the body handed it 2 food for it now). Returns (sim,
    the body, the villager, the open record, the clause)."""
    sim, me, t, mind = pair(**kw)
    put(sim, promise(t, give={"food": 2}, theirs={"coin": coin}))
    (rec, i), = sim._owed(t["id"], me["id"])
    assert rec["clauses"][i]["what"] == {"coin": coin}
    return sim, me, t, rec, i


def give(sim, a, b, do="give_coin"):
    """`a`'s own plan step hands `b` the act's count (1 food, or a meal's price in coin) at once. Returns the
    receipt."""
    n = len(sim.events)
    a["override"] = {"do": do, "target": b["id"], "event": 0, "left": 9}
    sim.step([])
    a["override"] = {"do": "stay", "target": None, "place": a["place"], "event": 0, "left": 400}
    bad = paid_violations(sim) + contract_violations(sim) + promise_violations(sim.events, n)
    assert not bad, bad
    return next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == a["id"]
                and e.data["action"] == do)


def notes(sim, a):
    return a["recent"]


def test_a_give_toward_a_debt_pays_part_of_it_and_the_rest_stays_owed():
    sim, me, t, rec, i = owing(5)
    price = sim._gift_coin()
    assert price < 5
    held = me["inv"]["coin"], t["inv"]["coin"]
    r = give(sim, t, me)
    assert r.data["why"] == "paid" and r.data["toward"] == [rec["id"], i] and r.data["pays"] == price
    assert r.data["coin"] == price and (me["inv"]["coin"], t["inv"]["coin"]) == (held[0] + price, held[1] - price)
    assert rec["clauses"][i]["state"] == "open" and rec["clauses"][i]["what"] == {"coin": 5 - price}
    assert not [e for e in sim.events[r.id:] if e.kind in ("kept", "mended")]
    whole, still = "5 coin", f"{5 - price} coin"
    assert any(f"paid {me['name']} {price} coin toward the {whole} I owe them; I still owe them {still}" in x
               for x in notes(sim, t))
    assert any(f"{t['name']} paid me {price} coin toward the {whole} they owe me; they still owe me {still}" in x
               for x in notes(sim, me))
    assert sim._owed_said(sim._facts(t["id"], me["id"]), t["id"], me["id"]) == [f"{still} by dusk today"]
    assert sim._own_promises(sim._own_facts(t["id"]), t) == [f"I owe {me['name']} {still} by dusk today."]


def test_payments_add_up_and_what_is_past_the_debt_is_a_gift():
    sim, me, t, rec, i = owing(5)
    price = sim._gift_coin()
    first = give(sim, t, me)
    second = give(sim, t, me)
    assert second.data["why"] == "paid" and second.data["pays"] == 5 - price and second.data["coin"] == price
    kept = sim.events[second.id + 1]
    assert kept.kind == "kept" and kept.data["gives"] == {"coin": 5} and kept.data["payments"] == [first.id, second.id]
    assert second.id in kept.parents and rec["clauses"][i]["state"] == "done"
    assert rec["clauses"][i]["what"] == {"coin": 5}  # a clause done holds its terms again
    assert not sim._owed(t["id"], me["id"])
    extra = 2 * price - 5
    assert any(f"paid {me['name']} the last of the 5 coin I owed" in x for x in notes(sim, t))
    assert any(f"gave {me['name']} {extra} coin more" in x for x in notes(sim, t))
    assert any(f"{t['name']} gave me {extra} coin more" in x for x in notes(sim, me))
    acts = [x[2] for x in OwnActs(sim.events).read(sim.state["agents"])[t["id"]]]
    assert f"paid {me['name']} {price} coin toward the 5 coin I owed them" in acts
    assert f"paid {me['name']} the last of the 5 coin I owed, and gave them {extra} coin more" in acts
    assert not any(a.startswith(f"handed {me['name']}") for a in acts)  # the kept moved nothing: no second line


def test_a_give_of_another_good_pays_nothing():
    sim, me, t, rec, i = owing(5)
    r = give(sim, t, me, "give_food")
    assert r.data["why"] == "gave" and "toward" not in r.data and rec["clauses"][i]["what"] == {"coin": 5}


def test_a_body_the_player_holds_pays_what_it_owes_too():
    """Player symmetry (Steering 2026-12-11 16:15Z): the player's chip, a step of the body's, pays as a villager's
    give does (part B first kept a held body's give a gift; tests/test_player_pays.py holds the rest)."""
    sim, me, t, mind = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    (rec, i), = sim._owed(me["id"], t["id"])
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "give_coin", "target": t["id"]}])
    r = [e for e in sim.events[n:] if e.kind == "receipt" and e.actor == me["id"] and e.data["action"] == "give_coin"][-1]
    assert sim._possessed(me) and r.data["why"] == "paid" and r.data["toward"] == [rec["id"], i]
    assert not paid_violations(sim) + contract_violations(sim) + promise_violations(sim.events, n)


def test_settle_after_a_part_paid_hands_over_the_rest():
    sim, me, t, rec, i = owing(5)
    price = sim._gift_coin()
    first = give(sim, t, me)
    assert sim._settle_what(t, me["id"]) == {"coin": 5 - price}
    held = me["inv"]["coin"]
    n = len(sim.events)
    rid = sim._settle_act(t, 0, me["id"])
    kept = next(e for e in sim.events[n:] if e.kind == "kept")
    assert kept.data["gives"] == {"coin": 5} and kept.data["payments"] == [first.id]
    assert me["inv"]["coin"] == held + 5 - price and rec["clauses"][i]["state"] == "done"
    assert any(f"handed {me['name']} the rest of the 5 coin I owed" in x for x in notes(sim, t))
    assert not paid_violations(sim) and sim.events[rid].data["ok"]


def test_a_broken_word_is_paid_off_by_gives_and_made_good():
    sim, me, t, rec, i = owing(5)
    never(sim)
    t["inv"]["coin"] = 0
    run(sim, DUSK + 2)
    bid, = sim._unmended(t["id"], me["id"])
    assert sim.events[bid].data["owed"] == {"coin": 5} and sim._still_owed(bid) == {"coin": 5}
    t["inv"]["coin"] = 40
    price = sim._gift_coin()
    first = give(sim, t, me)
    assert first.data["why"] == "paid" and first.data["toward"] == [rec["id"], i] and first.data["pays"] == price
    assert sim._still_owed(bid) == {"coin": 5 - price} and sim._unmended(t["id"], me["id"]) == [bid]
    assert f"I still owe them {5 - price} coin of it." in sim._own_promises(sim._own_facts(t["id"]), t)[0]
    second = give(sim, t, me)
    mended = sim.events[second.id + 1]
    assert mended.kind == "mended" and mended.data["breach"] == bid and mended.data["gives"] == {"coin": 5}
    assert mended.data["payments"] == [first.id, second.id] and second.id in mended.parents
    assert sim._unmended(t["id"], me["id"]) == []
    assert any(f"paid {me['name']} the last of the 5 coin I had promised, late" in x for x in notes(sim, t))


def test_a_part_paid_before_the_breach_is_still_paid_and_the_breach_says_what_was_left():
    sim, me, t, rec, i = owing(5)
    price = sim._gift_coin()
    never(sim)
    first = give(sim, t, me)
    t["inv"]["coin"] = 0
    run(sim, DUSK + 2)
    bid, = sim._unmended(t["id"], me["id"])
    b = sim.events[bid]
    assert b.data["owed"] == {"coin": 5} and sim._still_owed(bid) == {"coin": 5 - price}
    assert any(f"didn't hand {me['name']} the {5 - price} coin I still owed of the 5 coin I promised" in x
               for x in notes(sim, t))
    t["inv"]["coin"] = 40
    held = me["inv"]["coin"]
    n = len(sim.events)
    sim._settle_act(t, 0, me["id"])
    mended = next(e for e in sim.events[n:] if e.kind == "mended")
    assert mended.data["payments"] == [first.id] and me["inv"]["coin"] == held + 5 - price
    assert not paid_violations(sim)


def test_the_log_is_held_to_it(monkeypatch):
    sim, me, t, rec, i = owing(5)
    give(sim, t, me)
    second = give(sim, t, me)
    assert not paid_violations(sim)
    events = sim.events

    def bad_with(i, **data):
        e = events[i]
        sim.events = events[:i] + [Event(e.id, e.tick, e.kind, e.origin, e.actor, {**e.data, **data}, e.parents,
                                         e.mind)] + events[i + 1:]
        out = paid_violations(sim)
        sim.events = events
        return out

    assert bad_with(second.id, pays=second.data["pays"] + 1)
    assert bad_with(second.id, toward=[rec["id"] + 1, i])
    assert bad_with(second.id, why="gave")
    kept = second.id + 1
    assert bad_with(kept, payments=[second.id])
    gave = {k: v for k, v in events[kept].data.items() if k != "payments"}
    sim.events = events[:kept] + [Event(kept, events[kept].tick, "kept", "rule", events[kept].actor, gave,
                                        events[kept].parents, None)] + events[kept + 1:]
    assert paid_violations(sim)
    sim.events = events


def test_the_state_owes_what_the_log_leaves():
    sim, me, t, rec, i = owing(5)
    give(sim, t, me)
    assert not paid_violations(sim)
    rec["clauses"][i]["what"] = {"coin": 5}
    assert paid_violations(sim)


def test_a_give_that_should_have_paid_is_caught():
    sim, me, t, rec, i = owing(5)
    monkey = sim._pay_pick
    sim._pay_pick = lambda a, to, g: None  # as before part B: the give is a gift
    n = len(sim.events)
    t["override"] = {"do": "give_coin", "target": me["id"], "event": 0, "left": 9}
    sim.step([])
    sim._pay_pick = monkey
    assert any("toward nothing" in v for v in paid_violations(sim))


@pytest.fixture(scope="module")
def played():
    """contract-3's village (villagers lend and promise to each other, no player), two days under the Checker, which
    follows every clause of goods from the log (Debts) and holds the state to it at every tick."""
    from test_between import run_checked, village
    sim = village()
    bad = run_checked(sim, 2 * 144)
    sim.finish()
    return sim, bad


def test_a_played_world_holds_and_replays(played):
    sim, bad = played
    assert bad == [], bad[:5]
    assert any(e.kind == "contract" for e in sim.events)
    assert not paid_violations(sim)
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
