"""Player symmetry (Steering 2026-12-11 16:15Z, plan/three-cores-steering.md, after part B at 15:35Z and 16:13Z): the
player's own give to one its body owes pays that debt, as a villager's does, whether a chip handed it over or the
player's typed words did (the `hands` reading). Same good only, partial payments add up, what is past the debt is a
gift, a debt paid in full closes kept or made good. A typed give of exactly what `settle` would hand stays that
settle, outcome unchanged. The listener's answer says what the give paid, in the ledger's words (gift_said), so the
villager can acknowledge it in its own."""
from asiimov.invariants import Checker, paid_violations, typed_violations
from asiimov.sim import TICKS_PER_DAY
from asiimov.sim_typed import gift_said
import test_contracts as C
from test_relay import of
from test_typed_acts import Reads, chip, line, mine, pair


def owes(coin=5, mind=None):
    """The body owes villager `t` `coin` coin by dusk (it took 1 food from `t` for it now), in a world with both
    typed keys. Returns (sim, the body, t, a Checker, the open record, the clause)."""
    sim, me, t, check = pair(mind=mind)
    C.put(sim, C.promise(t, want={"food": 1}, mine={"coin": coin}))
    (rec, i), = sim._owed(me["id"], t["id"])
    assert rec["clauses"][i]["what"] == {"coin": coin}
    return sim, me, t, Checker(sim), rec, i  # (a Checker from here: the step above was taken beside the first)


def answer(mind, t):
    """The last answer `t` was asked to give (a tick after the line it answers)."""
    return [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t["id"]][-1]


def test_the_chip_pays_part_of_what_the_body_owes_and_then_the_rest():
    sim, me, t, check, rec, i = owes(5)
    price = sim._gift_coin()
    assert price < 5 < 2 * price
    held = me["inv"]["coin"], t["inv"]["coin"]
    first = mine(chip(check, "give_coin", t), me, "give_coin")[-1]
    assert (first.data["why"], first.data["toward"], first.data["pays"], first.data["coin"]) == \
        ("paid", [rec["id"], i], price, price)
    assert (me["inv"]["coin"], t["inv"]["coin"]) == (held[0] - price, held[1] + price)
    assert rec["clauses"][i]["state"] == "open" and rec["clauses"][i]["what"] == {"coin": 5 - price}
    assert any(f"{me['name']} paid me {price} coin toward the 5 coin they owe me; they still owe me {5 - price} coin"
               in x for x in t["recent"])
    evs = chip(check, "give_coin", t)  # the rest, and a gift past it; the Checker holds every invariant
    second = mine(evs, me, "give_coin")[-1]
    (kept,) = of(evs, "kept")
    assert (second.data["why"], second.data["pays"], second.data["coin"]) == ("paid", 5 - price, price)
    assert kept.data["payments"] == [first.id, second.id] and second.id in kept.parents
    assert kept.data["gives"] == {"coin": 5} and rec["clauses"][i]["state"] == "done"
    assert (me["inv"]["coin"], t["inv"]["coin"]) == (held[0] - 2 * price, held[1] + 2 * price)
    assert any(f"{me['name']} gave me {2 * price - 5} coin more" in x for x in t["recent"])
    assert not of(C.run(sim, C.DUSK + 3), "breach")  # nothing left to break at dusk


def test_a_chip_give_of_another_good_is_a_gift():
    sim, me, t, check, rec, i = owes(5)
    r = mine(chip(check, "give_food", t), me, "give_food")[-1]
    assert r.data["why"] == "gave" and "toward" not in r.data and rec["clauses"][i]["what"] == {"coin": 5}


def test_a_typed_give_pays_toward_the_debt_and_the_answer_says_how_much_is_left():
    mind = Reads()
    sim, me, t, check, rec, i = owes(5, mind)
    evs = line(check, t, "Here, take 2 coin")
    (m,) = of(evs, "mind_hands")
    (r,) = mine(evs, me)
    assert (r.data["action"], r.data["why"], r.data["coin"], r.data["pays"], r.data["toward"]) == \
        ("give_coin", "paid", 2, 2, [rec["id"], i])
    assert r.parents[0] == m.id and rec["clauses"][i]["what"] == {"coin": 3}
    assert check.step([]) == []
    said = answer(mind, t).prompt
    assert f" {me['name']} paid you 2 coin just now, toward the 5 coin they owe you; they still owe you 3 coin." in said
    assert "handed you" not in said
    evs = line(check, t, "Here, take 4 coin")  # the last 3, and 1 past it
    (r2,) = mine(evs, me)
    (kept,) = of(evs, "kept")
    assert (r2.data["why"], r2.data["pays"], r2.data["coin"]) == ("paid", 3, 4)
    assert kept.data["payments"] == [r.id, r2.id] and rec["clauses"][i]["state"] == "done"
    assert check.step([]) == []
    said = answer(mind, t).prompt
    assert f" {me['name']} paid you 3 coin just now, the last of the 5 coin they owed you. The other 1 coin is a gift." \
        in said


def test_a_typed_give_of_exactly_what_settle_would_hand_is_still_that_settle():
    """Condition 2 of the ruling: the case typed-acts made a rule of (Steering 2026-12-10 14:52Z) is one case of the
    new one, its outcome as before (test_typed_acts holds it too); only its answer's tail now names the debt."""
    mind = Reads()
    sim, me, t, check, rec, i = owes(5, mind)
    con = sim.events[rec["id"]]
    evs = line(check, t, "Here, take 5 coin")
    (m,) = of(evs, "mind_hands")
    (kept,) = of(evs, "kept")
    (r,) = mine(evs, me)
    assert (r.data["action"], r.data["ok"], r.data["why"], r.data["to"]) == ("settle", True, "settled", t["id"])
    assert r.parents == [m.id, kept.id] and kept.parents == [con.id, m.id]
    assert kept.data == {"contract": con.id, "clause": i, "to": t["id"], "gives": {"coin": 5}}  # no `payments`
    assert not [e for e in evs if e.kind == "receipt" and e.data.get("why") == "paid"]
    assert check.step([]) == []
    assert f" {me['name']} paid you the 5 coin they owed you just now." in answer(mind, t).prompt


def test_after_part_is_paid_a_typed_give_of_the_rest_is_the_settle_of_the_rest():
    mind = Reads()
    sim, me, t, check, rec, i = owes(5, mind)
    (r,) = mine(line(check, t, "Here, take 2 coin"), me)
    evs = line(check, t, "Here, take 3 coin")  # exactly what settle would hand now
    (s,) = mine(evs, me)
    (kept,) = of(evs, "kept")
    assert (s.data["action"], s.data["why"]) == ("settle", "settled") and kept.data["payments"] == [r.id]
    assert kept.data["gives"] == {"coin": 5} and rec["clauses"][i]["state"] == "done"
    assert check.step([]) == []
    assert f" {me['name']} paid you 3 coin just now, the last of the 5 coin they owed you." in answer(mind, t).prompt


def test_a_broken_word_is_paid_off_by_typed_gives_and_made_good():
    mind = Reads()
    sim, me, t, check = pair(mind=mind)
    br = C.broke(sim, me, t)
    check = Checker(sim)
    (r,) = mine(line(check, t, "Here, take 4 coin"), me)  # part of the 5 it broke its word over
    assert (r.data["why"], r.data["pays"]) == ("paid", 4) and sim._unmended(me["id"], t["id"]) == [br.id]
    assert sim._still_owed(br.id) == {"coin": 1}
    assert any("I still owe them 1 coin of it." in x for x in sim._own_promises(sim._own_facts(me["id"]), me))
    evs = line(check, t, "Here, take 2 coin")  # the last 1, and 1 past it
    (r2,) = mine(evs, me)
    (mended,) = of(evs, "mended")
    assert (r2.data["why"], r2.data["pays"]) == ("paid", 1) and mended.data["payments"] == [r.id, r2.id]
    assert mended.data["breach"] == br.id and r2.id in mended.parents
    assert sim._unmended(me["id"], t["id"]) == [] and sim._own_promises(sim._own_facts(me["id"]), me) == []
    assert t["beliefs"][f"late:{me['id']}"] == f"{me['name']} paid me late"
    assert check.step([]) == []
    assert f" {me['name']} paid you 1 coin just now, the last of the 5 coin they owed you. The other 1 coin is a gift." \
        in answer(mind, t).prompt


def test_a_typed_line_after_the_chip_speaks_of_what_the_chip_paid():
    mind = Reads()
    sim, me, t, check, rec, i = owes(5, mind)
    price = sim._gift_coin()
    chip(check, "give_coin", t)
    evs = line(check, t, "Here, take 1 coin")  # the words of the chip's give: nothing more moves
    assert not mine(evs, me) and of(evs, "mind_hands")[0].data["tapped"] == ["coin"]
    assert check.step([]) == []
    assert f" {me['name']} has just paid you {price} coin, toward the 5 coin they owe you; they still owe you" \
        f" {5 - price} coin." in answer(mind, t).prompt


def test_agreeing_to_an_ask_replaces_the_previous_payment_for_the_next_line():
    mind = Reads()
    sim, me, t, _ = pair(mind=mind)
    C.put(sim, C.promise(t, want={"coin": 1}, mine={"food": 3}))
    check = Checker(sim)
    paid = chip(check, "give_food", t)
    assert any(e.actor == me["id"] and e.data.get("pays") == 1 for e in of(paid, "receipt"))
    t["override"] = None
    t["supplied"] = {n: sim.state["tick"] // TICKS_PER_DAY for n in sim._trade_needs(t)}
    t["intent"] = {"goal": "get food", "steps": [{"do": "ask_food", "target": me["id"]}], "i": 0,
                   "event": next(e.id for e in sim.events if e.kind == "possess"),
                   "tick": sim.state["tick"], "left": 6}
    assert check.step([]) == []
    chip(check, "agree", t)
    evs = line(check, t, "Here, take 1 food")
    assert not mine(evs, me) and of(evs, "mind_hands")[0].data["tapped"] == ["food"]
    assert check.step([]) == []
    prompt = answer(mind, t).prompt
    assert f"{me['name']} has just handed you food." in prompt
    assert "paid you 1 food, toward the 3 food" not in prompt


def test_a_typed_line_after_the_settle_chip_says_the_debt_was_paid():
    mind = Reads()
    sim, me, t, check, rec, i = owes(5, mind)
    chip(check, "settle", t)
    evs = line(check, t, "Here, take 5 coin")
    assert not mine(evs, me) and rec["clauses"][i]["state"] == "done"
    assert check.step([]) == []
    assert f" {me['name']} has just paid you the 5 coin they owed you." in answer(mind, t).prompt


def test_the_words_of_each_payment():
    base = {"hands": "coin", "count": "2", "n": 2, "have": 30, "tapped": False, "ok": True, "why": "paid"}
    part = {"pays": "2 coin", "of": "5 coin", "still": "3 coin", "whole": False, "extra": ""}
    assert gift_said("Bane", {**base, "paid": part}) == \
        " Bane paid you 2 coin just now, toward the 5 coin they owe you; they still owe you 3 coin."
    last = {**part, "pays": "3 coin", "still": "", "extra": "1 coin"}
    assert gift_said("Bane", {**base, "paid": last}) == \
        " Bane paid you 3 coin just now, the last of the 5 coin they owed you. The other 1 coin is a gift."
    whole = {**part, "pays": "5 coin", "still": "", "whole": True}
    assert gift_said("Bane", {**base, "paid": whole}) == " Bane paid you the 5 coin they owed you just now."
    assert gift_said("Bane", {**base, "tapped": True, "paid": whole}) == " Bane has just paid you the 5 coin they owed you."
    assert gift_said("Bane", {**base, "tapped": True, "paid": part}) == \
        " Bane has just paid you 2 coin, toward the 5 coin they owe you; they still owe you 3 coin."
    assert gift_said("Bane", {**base, "why": "gave"}) == " Bane handed you 2 coin just now."  # a gift, as before


def test_the_log_check_holds_a_typed_give_to_settles_rule():
    sim, me, t, check, rec, i = owes(5)
    sim._settle_what = lambda a, target: None  # an engine that forgot the rule: the give pays instead of settling
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": "Here, take 5 coin"}])
    del sim._settle_what
    (r,) = mine(sim.events[n:], me)
    assert (r.data["action"], r.data["why"]) == ("give_coin", "paid")
    assert any("exactly what settle would hand" in v for v in paid_violations(sim))
    assert typed_violations(sim) == []  # the reading sent a give of what it read; the ledger's rule is paid's


def test_a_typed_give_of_what_a_later_debt_owes_pays_the_one_settle_would_pick():
    """Debts.settle mirrors Contracts._settle_what from the log: settle would hand the first debt, so a give of
    what the second owes is no settle; it pays toward the first, as a give of that good picks it."""
    sim, me, t, check, rec, i = owes(5)
    C.put(sim, C.promise(t, want={"food": 1}, mine={"coin": 3}))  # a second debt, due at the same dusk, made later
    check = Checker(sim)
    evs = line(check, t, "Here, take 3 coin")  # settle would hand the first, 5 coin: this pays toward it
    (r,) = mine(evs, me)
    assert (r.data["action"], r.data["why"], r.data["toward"], r.data["pays"]) == ("give_coin", "paid", [rec["id"], i], 3)
    assert paid_violations(sim) == [] and typed_violations(sim) == []


def test_the_log_follows_settles_pick_through_promises_no_give_pays():
    """Debts.settle is settle's pick (Contracts._settle_pick), Debts.pick a give's (Contracts._pay_pick): settle hands
    a two-way promise (the player's own word, `tw`, with its hour `at`) where it is due first, though no give pays
    it; and it makes good the latest broken word but never the player's half of a missed meeting."""
    from asiimov.events import Event
    from asiimov.invariants import Debts
    tw = {"by": 0, "to": 1, "kind": "hand", "what": {"coin": 2}, "due": 80, "at": 74, "tw": "hour", "state": "open"}
    owed = {"by": 0, "to": 1, "kind": "hand", "what": {"coin": 5, "food": 1}, "due": 90, "state": "open"}
    half = {"by": 0, "to": 1, "kind": "come", "what": {}, "due": 95, "at": 92, "mine": True, "state": "open"}
    d = Debts()
    d.see(Event(0, 70, "contract", "rule", 0, {"clauses": [tw, owed, half]}, [], None))
    assert d.settle(0, 1) == {"coin": 2} and d.pick(0, 1, "coin") == (0, 1) and d.settle(1, 0) is None
    d.see(Event(1, 80, "kept", "rule", 0, {"contract": 0, "clause": 0, "to": 1, "gives": {"coin": 2}}, [0], None))
    assert d.settle(0, 1) == {"food": 1, "coin": 5}
    d.see(Event(2, 90, "breach", "rule", 0, {"contract": 0, "clause": 1, "to": 1, "owed": {"coin": 5, "food": 1}},
                [0], None))
    d.see(Event(3, 95, "breach", "rule", 0, {"contract": 0, "clause": 2, "to": 1, "owed": {}}, [0], None))
    assert d.settle(0, 1) == {"food": 1, "coin": 5} and d.pick(0, 1, "food") == (0, 1)  # never the missed half
    d.see(Event(4, 96, "mended", "rule", 0, {"contract": 0, "clause": 1, "to": 1, "breach": 2}, [2], None))
    assert d.settle(0, 1) is None and d.pick(0, 1, "coin") is None


def test_coin_a_buying_line_hands_a_seller_it_owes_pays_the_debt_and_only_the_rest_counts_toward_the_price():
    """buy x hands (Steering 2026-12-10 16:37Z) beside player symmetry: coin the line hands the seller pays what the
    body owes it first, as any give does; only what is past the debt is the line's gift that counts toward the price,
    and only that is handed back where the line buys nothing. So the words never cost the body more than they named,
    beyond the debt it owed already."""
    import json
    from asiimov.invariants import deal_violations
    from test_buy_words import Hands, both, buy, held
    from test_relay import say
    for sells in (True, False):
        sim, me, t, mind = both(Hands(0), sells=sells, contracts=True)
        C.force(sim, True)
        C.put(sim, C.promise(t, want={"food": 1}, mine={"coin": 2}))
        (rec, i), = sim._owed(me["id"], t["id"])
        price = sim._price()
        n = 2 + price
        mind.gift = json.dumps({"act": "gives now", "owed": "no", "hands": "coin", "count": str(n)})
        mine = held(me)
        line = f"can I buy bread? here's {n} coin"
        evs = buy(sim, t, line) if sells else say(sim, t, line)
        r = next(e for e in evs if e.kind == "receipt" and e.actor == me["id"] and e.data.get("action") == "give_coin")
        assert (r.data["why"], r.data["pays"], r.data["coin"]) == ("paid", 2, n) and rec["clauses"][i]["state"] == "done"
        if sells:
            (deal,) = [e for e in evs if e.kind == "deal"]
            assert deal.data["ok"] and (deal.data["paid"], deal.data["coin"]) == (price, 0) and r.id in deal.parents
            assert held(me) == (mine[0] + 1, mine[1] - n)  # the n coin named: the debt's 2 and the loaf's price
        else:
            (back,) = [e for e in evs if e.kind == "receipt" and e.actor == t["id"] and e.data.get("action") == "give_coin"]
            assert (back.data["why"], back.data["coin"]) == ("gave", price) and r.id in back.parents
            assert held(me) == (mine[0], mine[1] - 2) and not [e for e in evs if e.kind == "deal"]  # the debt stays paid
        assert not deal_violations(sim.events)


def test_broken_twoway_promise_is_paid_and_mended_by_typed_gives():
    """Once a two-way (`tw`) goods promise breaks, partial typed gives pay it down (`paid`) and mend it."""
    from asiimov.params import generate_population
    from asiimov.replay import replay
    from asiimov.sim import Sim
    from test_twoway import CHAT, Reader, promise, stakes

    def unified_pair():
        mind = Reader()
        pop = generate_population(5, 20)
        st = pop["stakes"] = stakes(True, cause=1)
        st["hold"] = {"on": 1, "free": 1}
        st["talk"] = {**st["talk"], "answers": 1, "hands": 1, "buy": 1, "sayback": 1, "acts": 1}
        pop["agents"][0]["start"]["coin"] = 40
        sim = Sim(5, 20, mind, genesis=pop)
        sim.run_until(TICKS_PER_DAY // 2)
        check = Checker(sim)
        assert check.step([{"kind": "possess", "agent": 0}]) == []
        me = sim.state["agents"][0]
        t = next(o for o in sim.state["agents"][1:] if sim._near(me, o) and not o["asleep"])
        mind.line = promise("coin", count="4", hour="13")
        line(check, t, "I'll give you 4 coin today at 1pm.")
        con, = of(line(check, t, "yes"), "contract")
        assert con.data["clauses"][0]["tw"] == "hour" and con.data["clauses"][0]["what"] == {"coin": 4}
        while not of(sim.events, "breach"):
            assert check.step([]) == []
        br, = of(sim.events, "breach")
        assert sim._unmended(me["id"], t["id"]) == [br.id]
        while not sim._near(me, t) or t["asleep"]:
            act = [{"kind": "act", "action": "go_to", "place": t["place"]}] if t["place"] and not t["asleep"] else []
            assert check.step(act) == []
        return sim, me, t, mind, check, con, br

    # 1 coin partial give -> 3 coin exact settle-via-typed-give
    sim, me, t, mind, check, con, br = unified_pair()
    mind.line = {**CHAT, "act": "gives", "what": "coin", "count": "1"}
    evs1 = line(check, t, "Here, take 1 coin")
    (r1,) = mine(evs1, me)
    assert (r1.data["action"], r1.data["why"], r1.data["pays"], r1.data["toward"]) == \
        ("give_coin", "paid", 1, [con.id, 0])
    assert sim._still_owed(br.id) == {"coin": 3} and sim._unmended(me["id"], t["id"]) == [br.id]
    mind.line = {**CHAT, "act": "gives", "what": "coin", "count": "3"}
    evs2 = line(check, t, "Here, take 3 coin")
    (s2,) = mine(evs2, me)
    (mended2,) = of(evs2, "mended")
    assert (s2.data["action"], s2.data["why"]) == ("settle", "made good")
    assert mended2.data["breach"] == br.id and mended2.data["payments"] == [r1.id]
    assert sim._unmended(me["id"], t["id"]) == []
    assert paid_violations(sim) == [] and typed_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # 1 coin partial give -> 4 coin (pays remaining 3 coin as `paid`, plus 1 coin gift)
    sim2, me2, t2, mind2, check2, con2, br2 = unified_pair()
    mind2.line = {**CHAT, "act": "gives", "what": "coin", "count": "1"}
    e1 = line(check2, t2, "Here, take 1 coin")
    (p1,) = mine(e1, me2)
    assert (p1.data["why"], p1.data["pays"]) == ("paid", 1)
    mind2.line = {**CHAT, "act": "gives", "what": "coin", "count": "4"}
    e2 = line(check2, t2, "Here, take 4 coin")
    (p2,) = mine(e2, me2)
    (mended,) = of(e2, "mended")
    assert (p2.data["action"], p2.data["why"], p2.data["pays"], p2.data["coin"]) == ("give_coin", "paid", 3, 4)
    assert mended.data["breach"] == br2.id and mended.data["payments"] == [p1.id, p2.id]
    assert sim2._unmended(me2["id"], t2["id"]) == []
    assert paid_violations(sim2) == [] and typed_violations(sim2) == []
    sim2.finish()
    assert replay(sim2.events).state_hash() == sim2.state_hash()
