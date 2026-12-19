"""Engine 155. Real player acts in a seeded core-v2 world, including the listener's confirmation and reply."""
import json
from hashlib import sha256

import pytest

from asiimov import contracts, interpret, persist, sim_deals
from asiimov.events import Event
from asiimov.interpret import NO_PLACE
from asiimov.invariants import (Checker, come_violations, contract_violations, deal_violations, feel_violations,
                                log_violations, paid_violations, promise_violations, relay_violations,
                                release_violations, typed_violations, voice_violations, wants_violations)
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION
from asiimov.world import core_v2_stakes
from test_dialogue_deals import DealMind, _deal_read
from test_twoway import of

AID = "Rodelu, you look unwell. I have a remedy with me. Do you want it?"


class Play:
    def __init__(self, path, body, target):
        mind = DealMind(yesnos={"yes": "yes"})
        self.sim = persist.start(str(path), 4, 12, mind, **core_v2_stakes(living_who=3)).sim
        self.sim.run_until(60)
        self.check = Checker(self.sim)
        self.a, self.t = (self.sim.state["agents"][i] for i in (body, target))
        self.faults, self.expected = [], []
        assert self.check.step([{"kind": "possess", "agent": body}]) == []

    def step(self, **act):
        start = len(self.sim.events)
        actions = [{"kind": "act", "target": self.t["id"], **act}] if act else []
        self.faults.extend(self.check.step(actions))
        return self.sim.events[start:]

    def say(self, line, read):
        self.sim.mind.interprets[line] = read
        return self.step(action="say", text=line)

    def promise(self, good="wood", n=2, hour=11, where=NO_PLACE):
        place = "" if where == NO_PLACE else f" at {where}"
        line = f"I'll bring you {n} {good}{place} today at {hour}"
        self.say(line, _deal_read("promises", what=good, count=str(n), day="today", hour=str(hour),
                                  where=where, quote=line))
        con, = of(self.step(action="say", text="yes"), "contract")
        assert con.data["clauses"][0]["what"] == {good: n}
        return con

    def past_due(self, con):
        while self.sim.state["tick"] <= con.data["clauses"][0]["due"] + 1:
            self.step()

    def give(self, **goods):
        before = {g: (self.a["inv"][g], self.t["inv"][g]) for g in goods}
        events = self.step(action="offer", give=goods, want={})
        for g, (held, received) in before.items():
            assert (self.a["inv"][g], self.t["inv"][g]) == (held - goods[g], received + goods[g])
        return events

    def verify(self):
        assert self.faults == []
        sim = self.sim
        assert not contract_violations(sim) and not paid_violations(sim)
        # typed_violations reconstructs Taps from the whole log, independently of the incremental Checker.
        assert not deal_violations(sim.events)
        assert not promise_violations(sim.events)
        assert not typed_violations(sim)
        sim.finish()
        copy = replay(sim.events)
        assert copy.state_hash() == sim.state_hash()
        assert [e.to_json() for e in copy.events] == [e.to_json() for e in sim.events]


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    play = Play(tmp_path, 11, 0)  # two crafters at the workshop, the player holds four wood
    yield play
    play.verify()


@pytest.fixture
def healer(tmp_path, monkeypatch):
    play = Play(tmp_path, 4, 9)  # healer holding two remedies, guard with enough coin for a sale
    yield play
    play.verify()


def settled(events, con, late=False):
    word, = of(events, "mended" if late else "kept")
    receipt, = [e for e in of(events, "receipt") if e.parents[0] == word.parents[-1]]
    assert word.data["contract"] == con.id and word.data["gives"] == con.data["clauses"][0]["what"]
    assert receipt.parents[:2] == [word.parents[-1], word.id]
    assert receipt.data == {"action": "settle", "ok": True, "why": "made good" if late else "settled", "to": 0}
    return word


@pytest.mark.parametrize("where", ["the market", NO_PLACE])
def test_handover_closes_a_delivery_even_before_its_hour(delivery, where):
    p = delivery
    con = p.promise(where=where)
    clause = con.data["clauses"][0]
    assert clause["tw"] == "hour" and clause["at"] > p.sim.state["tick"]
    assert clause.get("place") == ("market" if where != NO_PLACE else None)
    events = p.give(wood=2)
    settled(events, con)
    assert not of(events, "deal") and not p.sim._owed(11, 0)
    p.past_due(con)
    assert not of(p.sim.events, "breach")


def test_matching_delivery_skips_earlier_food_debt(delivery):
    food = delivery.promise("food", 1)
    wood = delivery.promise(hour=12)
    settled(delivery.give(wood=2), wood)
    assert [r["id"] for r, _ in delivery.sim._owed(11, 0)] == [food.id]


@pytest.mark.parametrize("food_open", [False, True])
def test_late_handover_mends_wood_even_with_unrelated_open_debt(delivery, food_open):
    con = delivery.promise()
    if food_open:
        delivery.promise("food", 1, hour=12)
    delivery.past_due(con)
    breach, = of(delivery.sim.events, "breach")
    word = settled(delivery.give(wood=2), con, late=True)
    assert word.data["breach"] == breach.id and not delivery.sim._unmended(11, 0)
    assert bool(delivery.sim._owed(11, 0)) == food_open


def test_late_surplus_skips_a_newer_unrelated_breach(delivery):
    wood = delivery.promise()
    delivery.past_due(delivery.promise("food", 1, hour=12))
    first, second = delivery.sim._unmended(11, 0)
    events = delivery.give(wood=3)
    assert settled(events, wood, late=True).data["breach"] == first
    assert delivery.sim._unmended(11, 0) == [second]
    gift, = of(events, "deal")
    assert gift.data["gives"] == {"wood": 1}


def test_gifts_do_not_pay_for_visits(delivery, monkeypatch):
    # the one owed the visit stays where it is, to be given to after: its walk to the market at the hour (Engine 157,
    # P1-5) is test_recipient_walks'
    monkeypatch.setattr(contracts, "RECIPIENT_WALKS", False)
    delivery.say("I'll come to the market today at 11",
                 _deal_read("promises", what="visit", where="the market", day="today", hour="11"))
    visit, = of(delivery.step(action="say", text="yes"), "contract")
    assert visit.data["clauses"][0]["kind"] == "come"
    assert of(delivery.give(wood=1), "receipt")[0].data["why"] == "gave"
    delivery.past_due(visit)
    assert delivery.sim._unmended(11, 0)
    assert of(delivery.give(wood=2), "receipt")[0].data["why"] == "gave"


@pytest.mark.parametrize("surplus", [{"wood": 1}, {"coin": 1}])
def test_surplus_is_a_gift_and_repeating_the_handover_moves_nothing(delivery, surplus):
    p = delivery
    con = p.promise()
    events = p.give(**{**surplus, "wood": 2 + surplus.get("wood", 0)})
    word = settled(events, con)
    gift, = of(events, "deal")
    assert gift.data["gives"] == surplus and gift.parents == [word.parents[-1], word.id]
    assert gift.id in of(events, "receipt")[0].parents
    good, = surplus
    echo = p.say(f"Here, take 1 {good}", _deal_read("gives", what=good))
    reading, = of(echo, "mind_interpret")
    assert good in reading.data["tapped"] and not of(echo, "deal")


def test_typed_surplus_is_one_receipt_for_one_reading(delivery):
    con = delivery.promise()
    events = delivery.say("Here, take 3 wood", _deal_read("gives", count="3"))
    settled(events, con)
    gift, = of(events, "deal")
    assert gift.data["gives"] == {"wood": 1}


@pytest.mark.parametrize("extra,breach_first", [(0, False), (1, False), (0, True)])
def test_handover_settles_multiple_covered_debts_and_gifts_remainder(delivery, extra, breach_first):
    food = delivery.promise("food", 1, hour=11)
    if breach_first:
        delivery.past_due(food)
    wood = delivery.promise("wood", 2, hour=12)
    delivery.a["inv"]["food"] = max(delivery.a["inv"]["food"], 2)
    delivery.a["inv"]["wood"] = max(delivery.a["inv"]["wood"], 4)
    events = delivery.give(food=1, wood=2 + extra)
    if breach_first:
        m, = of(events, "mended")
        k, = of(events, "kept")
        assert m.data["contract"] == food.id and k.data["contract"] == wood.id
    else:
        k1, k2 = of(events, "kept")
        assert (k1.data["contract"], k2.data["contract"]) == (food.id, wood.id)
    assert [d.data["gives"] for d in of(events, "deal")] == ([{"wood": extra}] if extra else [])
    delivery.past_due(wood)
    if not breach_first:
        assert not of(delivery.sim.events, "breach")


@pytest.mark.parametrize("goods", [{"coin": 1}, {"wood": 1}])
def test_unrelated_or_short_gift_leaves_promise_open(delivery, goods):
    delivery.promise()
    events = delivery.give(**goods)
    assert of(events, "deal")[0].data["gives"] == goods and not of(events, "kept")
    assert delivery.sim._settle_what(delivery.a, 0) == {"wood": 2}


def test_unavailable_surplus_refuses_the_whole_offer(delivery):
    delivery.promise()
    events = delivery.step(action="offer", give={"wood": 5}, want={})
    assert of(events, "receipt")[0].data["why"] == "not yours to offer"
    assert not of(events, "kept") and not of(events, "deal")


def test_old_gift_path_reproduces_false_breach(delivery, monkeypatch):
    monkeypatch.setattr(sim_deals, "OFFER_GIFT_SETTLES", False)
    con = delivery.promise()
    events = delivery.give(wood=2)
    assert of(events, "receipt")[0].data["why"] == "gave" and of(events, "deal")
    delivery.past_due(con)
    assert of(delivery.sim.events, "breach")[0].data["contract"] == con.id


@pytest.mark.parametrize("line,good", [(AID, "remedy"), ("Want my spare hoe?", "hoe"),
                                       ("Here, have some bread", "food"), ("My friend is a buyer. Want it?", "remedy")])
def test_unpriced_aid_cannot_become_a_quote_even_if_the_model_invents_sale_words(healer, line, good):
    raw = _deal_read(what=good, quote="I'll sell you this")
    reading, = of(healer.say(line, raw), "mind_interpret")
    assert json.loads(reading.mind["raw_output"]) == raw
    assert reading.data["read"] == dict(raw, act="chat", what="nothing") and reading.data["act"] == {}
    healer.step()
    assert not healer.sim.mind.decides and not of(healer.sim.events, "ask")


@pytest.mark.parametrize("line,extra,why", [
    ("I have a remedy. Do you want it? Also bring 2 food tomorrow", {"also": "more"}, "mixed"),
    ("Maybe you want my remedy?", {"sure": "unsure"}, "unsure"),
])
def test_unpriced_aid_guard_keeps_mixed_and_unsure_readings_unheld(healer, line, extra, why):
    raw = {**_deal_read(what="remedy", quote=line), **extra}
    events = healer.say(line, raw)
    reading, = of(events, "mind_interpret")
    assert reading.data["read"] == raw
    assert of(events, "unheld")[0].data["why"] == why


@pytest.mark.parametrize("line,price", [("Want to buy my remedy?", NO_PLACE), ("I'll sell you 1 remedy", NO_PLACE),
                                        ("1 remedy for 3 coin", "3"), ("Remedy for 3?", NO_PLACE),
                                        ("My remedy, 3c?", NO_PLACE), ("It's worth some silver.", NO_PLACE),
                                        ("Go for a few coppers?", NO_PLACE), ("Make me an offer for my hoe.", NO_PLACE),
                                        ("You can have my axe cheap.", NO_PLACE), ("Let's make a deal.", NO_PLACE)])
def test_sales_still_reach_the_buyer(healer, line, price):
    raw = _deal_read(what="remedy", price=price, quote="remedy")
    reading, = of(healer.say(line, raw), "mind_interpret")
    assert reading.data["read"] == raw and reading.data["act"]["price"] == "3"
    ask, = of(healer.step(), "ask")
    assert ask.data["action"] == "deal_quote" and ask.data["gets"] == {"coin": 3}


def test_guard_off_preserves_the_154_prompt_and_quote(healer, monkeypatch):
    args = ("A", "B", "Want my spare hoe?", [], [], "Day 1, 08:00", interpret.places("A", "B"), 8)
    prompt_155 = interpret.interpret_prompt(*args, deals=True)
    assert "never offers_sale" in prompt_155 and "Want my spare hoe?" not in prompt_155.split('A says to B: "Want my spare hoe?"')[1]
    legacy = interpret.interpret_prompt(*args, legacy=True, deals=True)
    monkeypatch.setattr(interpret, "INTERPRET_GIFT_GUARD", False)
    assert interpret.interpret_prompt(*args, legacy=True, deals=True) == legacy
    with monkeypatch.context() as m:
        m.setattr(interpret, "READ_PLUS", False)  # Engine 157 (P1-2): nor had 154 the two-goods reading
        prompt = interpret.interpret_prompt(*args, deals=True)
    assert sha256(prompt.encode()).hexdigest() == "444ea61c508f31fc5914ed5bef322db8e5d1a83f1857f05a26bd6778821d9f3a"
    raw = _deal_read(what="remedy", quote=AID)
    reading, = of(healer.say(AID, raw), "mind_interpret")
    assert reading.data["read"] == raw
    ask, = of(healer.step(), "ask")
    assert ask.data["action"] == "deal_quote" and ask.data["gets"] == {"coin": 3}


# ---------------------------------------------------------------------------------------------------------------------
# Regression tests for E155 review findings 1, 2, 6
# ---------------------------------------------------------------------------------------------------------------------

def test_handover_forgeries_all_fail_checker_and_invariants(tmp_path):
    """Finding 1: all five handover provenance and conservation forgeries must fail Checker.after() / invariants."""
    # 1a. Offer 3 wood, settle 2, inflate surplus deal from 1 to 3
    p = Play(tmp_path / "f1a", 11, 0)
    p.promise("wood", 2)
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 3}, "want": {}}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    p.sim.step(acts)
    of(p.sim.events[n0:], "deal")[0].data["gives"]["wood"] = 3
    assert any("surplus" in v or "gift" in v for v in p.check.after())

    # 1b. Remove surplus deal from receipt's parents
    p = Play(tmp_path / "f1b", 11, 0)
    p.promise("wood", 2)
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 3}, "want": {}}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    p.sim.step(acts)
    rec, = of(p.sim.events[n0:], "receipt")
    rec.parents = rec.parents[:2]
    assert p.check.after() and promise_violations(p.sim.events)

    # 1c. Late settlement (`mended`): mutate offer act `give` to 1 wood OR redirect `target`
    for mutate_key, val in (("give", {"wood": 1}), ("target", 1)):
        p = Play(tmp_path / f"f1c_{mutate_key}", 11, 0)
        con = p.promise("wood", 2)
        p.past_due(con)
        acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
        p.check.before(acts)
        n0 = len(p.sim.events)
        p.sim.step(acts)
        of(p.sim.events[n0:], "act")[0].data[mutate_key] = val
        assert p.check.after() and promise_violations(p.sim.events)

    # 1d. Two covered debts: remove one `kept` from receipt's parents
    p = Play(tmp_path / "f1d", 11, 0)
    p.promise("food", 1, hour=11)
    p.promise("wood", 2, hour=12)
    p.a["inv"]["food"] = max(p.a["inv"]["food"], 2)
    p.a["inv"]["wood"] = max(p.a["inv"]["wood"], 4)
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"food": 1, "wood": 2}, "want": {}}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    p.sim.step(acts)
    rec, = of(p.sim.events[n0:], "receipt")
    rec.parents = [rec.parents[0], rec.parents[1]]
    assert p.check.after() and promise_violations(p.sim.events)

    # 1e. Typed `count="all"` with 4 wood available: inflate surplus deal from 2 to 20
    p = Play(tmp_path / "f1e", 11, 0)
    p.promise("wood", 2)
    p.a["inv"]["wood"] = 4
    line = "Take all the wood I have."
    p.sim.mind.interprets[line] = _deal_read("gives", what="wood", count="all")
    acts = [{"kind": "act", "action": "say", "target": 0, "text": line}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    p.sim.step(acts)
    of(p.sim.events[n0:], "deal")[0].data["gives"]["wood"] = 20
    assert p.check.after()


def test_float_line_id_bool_parent_and_malformed_kept_parents_fail_closed(tmp_path):
    """Finding 2: float line ids must not disable the gift guard; float/str/bool parents must fail closed."""
    p = Play(tmp_path / "f2a", 4, 9)
    sale = "I'll sell you 1 remedy for 3 coin"
    p.say(sale, _deal_read(what="remedy", price="3", quote="remedy"))
    act_ev, = [e for e in p.sim.events if e.kind == "act" and e.data.get("text") == sale]
    said_ev, = [e for e in p.sim.events if e.kind == "said" and e.data.get("text") == sale]
    read_ev, = [e for e in p.sim.events if e.kind == "mind_interpret" and e.parents == [said_ev.id]]
    act_ev.data["text"] = AID
    said_ev.data["text"] = AID
    read_ev.data["line"] = float(said_ev.id)
    assert typed_violations(p.sim) and promise_violations(p.sim.events)

    p2 = Play(tmp_path / "f2b", 11, 0)
    con = p2.promise("wood", 2)
    events = p2.give(wood=2)
    kept, = of(events, "kept")
    bad_parent = kept.parents[0]
    kept.parents[0] = float(bad_parent)
    assert promise_violations(p2.sim.events) and log_violations(p2.sim.events)
    kept.parents[0] = "not-an-id"
    assert promise_violations(p2.sim.events) and log_violations(p2.sim.events)
    kept.parents = [bad_parent, True]
    assert log_violations(p2.sim.events)


def test_free_aid_with_invented_price_or_negated_payment_books_no_sale(healer):
    """Finding 6: invented LLM prices on free aid and negated pay phrases stay plain chat."""
    for line, price in ((AID, "3"), ("No need to pay. Have a remedy for free.", NO_PLACE),
                        ("No need to pay. Have a remedy for free.", "3")):
        raw = _deal_read(what="remedy", price=price, quote=line)
        reading, = of(healer.say(line, raw), "mind_interpret")
        assert reading.data["read"]["act"] == "chat" and reading.data["read"]["price"] == NO_PLACE
        assert reading.data["act"] == {}
        healer.step()
        assert not of(healer.sim.events, "ask")

    pos = "Not for free. Pay 3 coin for my remedy."
    reading, = of(healer.say(pos, _deal_read(what="remedy", price="3", quote=pos)), "mind_interpret")
    assert reading.data["read"]["act"] == "offers_sale"
    ask, = of(healer.step(), "ask")
    assert ask.data["action"] == "deal_quote" and ask.data["gets"] == {"coin": 3}


def test_covered_handover_logged_as_pure_gift_fails_paid_violations(tmp_path):
    """N4: a pure gift deal that covered an open or broken good debt must fail paid_violations / Checker."""
    for ok_val in (True, 1):
        p = Play(tmp_path / f"n4_{type(ok_val).__name__}", 11, 0)
        p.promise("wood", 2)
        acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
        p.check.before(acts)
        n0 = len(p.sim.events)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(sim_deals, "OFFER_GIFT_SETTLES", False)
            p.sim.step(acts)
        assert of(p.sim.events[n0:], "deal") and not of(p.sim.events[n0:], "kept")
        if ok_val is not True:
            of(p.sim.events[n0:], "deal")[0].data["ok"] = ok_val
            assert deal_violations(p.sim.events)
        assert any("covered an open or broken debt" in v for v in paid_violations(p.sim))
        assert any("covered an open or broken debt" in v for v in p.check.after())

    # Broken debt case with ok=1 as well
    p_b = Play(tmp_path / "n4_broken_int", 11, 0)
    con = p_b.promise("wood", 2)
    p_b.past_due(con)
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
    p_b.check.before(acts)
    n0 = len(p_b.sim.events)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sim_deals, "OFFER_GIFT_SETTLES", False)
        p_b.sim.step(acts)
    of(p_b.sim.events[n0:], "deal")[0].data["ok"] = 1
    assert deal_violations(p_b.sim.events) and any("covered an open or broken debt" in v for v in paid_violations(p_b.sim))
    assert p_b.check.after()


def test_unsure_price_inquiry_does_not_fail_checker(tmp_path):
    """Opus A: an unsure offers_buy/offers_sale reading on a price question skips unheld cleanly in unified worlds."""
    p = Play(tmp_path / "opus_a_buy", 4, 9)
    q1 = "How much do you want for your remedy?"
    p.say(q1, _deal_read("offers_buy", what="remedy", price=NO_PLACE, sure="unsure", quote=q1))
    assert p.faults == []

    p2 = Play(tmp_path / "opus_a_sale", 11, 0)
    q2 = "What would you pay for my wood?"
    p2.say(q2, _deal_read("offers_sale", what="wood", price=NO_PLACE, sure="unsure", quote=q2))
    assert p2.faults == []


def test_free_aid_extended_negations_and_gift_offer_phrases_book_no_sale(healer):
    """Astra 6 + Opus Note 4: negated payment nouns and gift uses of offer/deal must not trigger sales."""
    for line in (
        "Don't pay a coin. Take my remedy.",
        "No need to pay me any coin. Have a remedy for free.",
        "I offer you a remedy for free.",
        "Let me offer you my remedy, you look unwell.",
        "It is no big deal, take my remedy.",
    ):
        raw = _deal_read(what="remedy", price="3", quote=line)
        reading, = of(healer.say(line, raw), "mind_interpret")
        assert reading.data["read"]["act"] == "chat" and reading.data["read"]["price"] == NO_PLACE, line
        assert reading.data["act"] == {}
        healer.step()
        assert not of(healer.sim.events, "ask")


def test_reparented_kept_or_mended_and_whole_log_count_all_forgeries_fail(tmp_path):
    """Astra 1a/1c + Opus Note 1/2: reparented kept/mended to possess/activity and whole-log all-item inflation."""
    # Reparent mended to possess and pair offer as pure gift -> double payment must fail Checker & whole-log
    for kind in ("mended", "kept"):
        p = Play(tmp_path / f"reparent_{kind}", 11, 0)
        con = p.promise("wood", 1)
        if kind == "mended":
            p.past_due(con)
        poss_id = max(e.id for e in p.sim.events if e.kind == "possess")
        acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 1}, "want": {}}]
        p.check.before(acts)
        n0 = len(p.sim.events)
        p.sim.step(acts)
        word, = of(p.sim.events[n0:], kind)
        off_act, = of(p.sim.events[n0:], "act")
        word.parents = [word.parents[0], poss_id]
        deal_ev = Event(len(p.sim.events), off_act.tick, "deal", "rule", off_act.actor,
                        {"move": "offer", "ok": True, "from": off_act.actor, "to": 0, "gives": {"wood": 1},
                         "gets": {}, "why": ""}, [off_act.id])
        p.sim.events.append(deal_ev)
        rec, = of(p.sim.events[n0:], "receipt")
        rec.data = {"action": "offer", "ok": True, "why": "gave", "to": 0}
        rec.parents = [off_act.id, deal_ev.id]
        assert p.check.after() and promise_violations(p.sim.events)

    # Extra activity parent on mended [breach, offer, activity]
    p_act = Play(tmp_path / "mended_3p", 11, 0)
    con = p_act.promise("wood", 1)
    p_act.past_due(con)
    actv_id = max(e.id for e in p_act.sim.events if e.kind == "activity")
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 1}, "want": {}}]
    p_act.check.before(acts)
    n0 = len(p_act.sim.events)
    p_act.sim.step(acts)
    mended_ev, = of(p_act.sim.events[n0:], "mended")
    mended_ev.parents.append(actv_id)
    assert promise_violations(p_act.sim.events) and p_act.check.after()

    # Whole-log count="all" inflation for wood, food, and coin (no silent in-memory inv edits)
    p_w = Play(tmp_path / "all_wood", 11, 0)
    p_w.promise("wood", 1)
    assert p_w.a["inv"]["wood"] >= 2
    lw = "Take every bit of wood I have."
    p_w.sim.mind.interprets[lw] = _deal_read("gives", what="wood", count="all")
    acts = [{"kind": "act", "action": "say", "target": 0, "text": lw}]
    p_w.check.before(acts)
    n0 = len(p_w.sim.events)
    p_w.sim.step(acts)
    of(p_w.sim.events[n0:], "deal")[0].data["gives"]["wood"] += 10
    assert p_w.check.after() and typed_violations(p_w.sim)

    for good in ("food", "coin"):
        pg = Play(tmp_path / f"all_{good}", 11, 0)
        line = f"Take all the {good} I have."
        pg.sim.mind.interprets[line] = _deal_read("gives", what=good, count="all")
        acts = [{"kind": "act", "action": "say", "target": 0, "text": line}]
        pg.check.before(acts)
        n0 = len(pg.sim.events)
        pg.sim.step(acts)
        rec, = [r for r in of(pg.sim.events[n0:], "receipt") if r.data.get("action") == f"give_{good}"]
        rec.data[good] += 10
        assert pg.check.after() and typed_violations(pg.sim)


def test_missing_request_duplicate_unheld_and_late_second_offer_receipt_fail(tmp_path):
    """Astra 4b/4c/4d: missing request/duplicate unheld and late second offer receipt on settled handover fail."""
    from asiimov import sim_twoway as SW
    from test_engine_154_promises import _renumber

    # 4b: unified "Take 2 coins for a remedy." (clear gives) -> unheld="request", deleting fails both paths
    p_req = Play(tmp_path / "req_unheld", 4, 9)
    line = "Take 2 coins for a remedy."
    rd = _deal_read("gives", what="coin", count="2")
    events = p_req.say(line, rd)
    u, = of(events, "unheld")
    assert u.data["why"] == "request"
    assert p_req.faults == []
    es_del = _renumber([e for e in p_req.sim.events if e.id != u.id])
    assert promise_violations(es_del)

    real = SW.TwoWay._tw_unheld
    SW.TwoWay._tw_unheld = lambda self, o, w, why, ln, rid, r3=None: None if why == "request" else real(
        self, o, w, why, ln, rid, r3)
    try:
        p_req2 = Play(tmp_path / "req_skip", 4, 9)
        p_req2.say(line, rd)
        assert p_req2.faults and promise_violations(p_req2.sim.events)
    finally:
        SW.TwoWay._tw_unheld = real

    # 4c: unified duplicate promise -> unheld="duplicate", deleting fails both paths
    p_dup = Play(tmp_path / "dup_unheld", 11, 0)
    p_dup.promise("wood", 1, hour=11)
    line_d = "I'll bring you 1 wood today at 11"
    ev_d = p_dup.say(line_d, _deal_read("promises", what="wood", count="1", day="today", hour="11", quote=line_d))
    u_d, = of(ev_d, "unheld")
    assert u_d.data["why"] == "duplicate"
    assert promise_violations(_renumber([e for e in p_dup.sim.events if e.id != u_d.id]))

    SW.TwoWay._tw_unheld = lambda self, o, w, why, ln, rid, r3=None: None if why == "duplicate" else real(
        self, o, w, why, ln, rid, r3)
    try:
        p_dup2 = Play(tmp_path / "dup_skip", 11, 0)
        p_dup2.promise("wood", 1, hour=11)
        p_dup2.say(line_d, _deal_read("promises", what="wood", count="1", day="today", hour="11", quote=line_d))
        assert p_dup2.faults and promise_violations(p_dup2.sim.events)
    finally:
        SW.TwoWay._tw_unheld = real

    # 4d: late second receipt citing a settled handover on a prior tick fails incremental & offline checks
    p_late = Play(tmp_path / "late_rec", 11, 0)
    p_late.promise("wood", 2)
    events = p_late.step(action="offer", give={"wood": 3}, want={})
    off_act, = of(events, "act")
    later_tick = p_late.step()
    n_start = p_late.sim.events.index(later_tick[0]) if later_tick else len(p_late.sim.events)
    extra = Event(len(p_late.sim.events), p_late.sim.state["tick"], "receipt", "rule", off_act.actor,
                  {"action": "offer", "ok": True, "why": "gave", "to": 0}, [off_act.id])
    es_late = list(p_late.sim.events) + [extra]
    assert promise_violations(es_late, start=n_start) and promise_violations(es_late)


def test_malformed_unheld_line_and_parents_never_crash_invariants(tmp_path):
    """Astra 2 + Opus Note 5: malformed line/parents on unheld, settle receipts, and reads fail cleanly."""
    p = Play(tmp_path / "malformed", 4, 9)
    line = "Take 2 coins for a remedy."
    events = p.say(line, _deal_read("gives", what="coin", count="2"))
    u, = of(events, "unheld")
    mi, = of(events, "mind_interpret")

    # float line on unheld must fail
    import copy
    es = copy.deepcopy(p.sim.events)
    es[u.id].data["line"] = float(u.data["line"])
    assert promise_violations(es) and promise_violations(es, start=u.id)

    # str / float / OOB parent on unheld must not crash promise_violations, release_violations, or voice_violations
    for bad in ("1", 1.0, 1000000):
        es = copy.deepcopy(p.sim.events)
        es[u.id].parents[0] = bad
        assert log_violations(es)
        promise_violations(es)
        release_violations(es, 0, {})
        voice_violations(type("S", (), {"events": es, "state": p.sim.state})())

    # Opus Note 5: non-int line + deleted read on mind_interpret fails _tw_reread check
    es = copy.deepcopy(p.sim.events)
    es[mi.id].data["line"] = float(mi.data["line"])
    es[mi.id].data.pop("read", None)
    assert promise_violations(es)


def test_rule_mended_on_held_body_and_forged_breach_mend_fail(tmp_path):
    """Astra 1 + Opus Note 1: rule-based mended on held own-word breach and forged breach.mend=1 fail checks."""
    p = Play(tmp_path / "rule_mend", 11, 0)
    con = p.promise("wood", 1)
    p.past_due(con)
    breach, = of(p.sim.events[con.id + 1:], "breach")
    # Breach itself must not set mend on a player's own non-come clause
    import copy
    es_b = copy.deepcopy(p.sim.events)
    es_b[breach.id].data["mend"] = 1
    assert promise_violations(es_b) and promise_violations(es_b, start=breach.id)

    # Full Astra 1 repro: mend=1, offer 2 wood, convert mended to rule [breach.id] and deal/receipt to 2-wood gift
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    p.sim.step(acts)
    breach.data["mend"] = 1
    off_act, = of(p.sim.events[n0:], "act")
    mended_ev, = of(p.sim.events[n0:], "mended")
    deal_ev, = of(p.sim.events[n0:], "deal")
    rec_ev, = of(p.sim.events[n0:], "receipt")
    mended_ev.parents = [breach.id]
    deal_ev.data["gives"] = {"wood": 2}
    deal_ev.parents = [off_act.id]
    rec_ev.data = {"action": "offer", "ok": True, "why": "gave", "to": 0}
    rec_ev.parents = [off_act.id, deal_ev.id]
    assert promise_violations(p.sim.events) and promise_violations(p.sim.events, start=mended_ev.id)
    assert p.check.after()


def test_count_all_reparented_receipt_and_malformed_settle_parents_fail(tmp_path):
    """Astra 2 & 3 + Opus Note 4: reparented count='all' receipts fail; malformed parents never crash."""
    import copy

    # Astra 2: wood -> settle/offer deal inflated, food/coin -> receipt inflated, receipt reparented to say act
    pw = Play(tmp_path / "r2_wood", 11, 0)
    pw.promise("wood", 1)
    lw = "Take all my wood."
    pw.sim.mind.interprets[lw] = _deal_read("gives", what="wood", count="all")
    acts = [{"kind": "act", "action": "say", "target": 0, "text": lw}]
    pw.check.before(acts)
    n0 = len(pw.sim.events)
    pw.sim.step(acts)
    say_act, = of(pw.sim.events[n0:], "act")
    rec, = [r for r in of(pw.sim.events[n0:], "receipt") if r.data.get("action") in ("settle", "offer")]
    of(pw.sim.events[n0:], "deal")[0].data["gives"]["wood"] += 10
    rec.parents[0] = say_act.id
    assert pw.check.after() and typed_violations(pw.sim)

    pw_gift = Play(tmp_path / "r2_wood_gift", 11, 0)
    pw_gift.sim.mind.interprets[lw] = _deal_read("gives", what="wood", count="all")
    acts_g = [{"kind": "act", "action": "say", "target": 0, "text": lw}]
    pw_gift.check.before(acts_g)
    n0 = len(pw_gift.sim.events)
    pw_gift.sim.step(acts_g)
    say_act_g, = of(pw_gift.sim.events[n0:], "act")
    rec_g, = [r for r in of(pw_gift.sim.events[n0:], "receipt") if r.data.get("action") == "offer"]
    of(pw_gift.sim.events[n0:], "deal")[0].data["gives"]["wood"] += 10
    rec_g.parents[0] = say_act_g.id
    assert pw_gift.check.after() and typed_violations(pw_gift.sim)

    for good in ("food", "coin"):
        pg = Play(tmp_path / f"r2_{good}", 11, 0)
        line = f"Take all my {good}."
        pg.sim.mind.interprets[line] = _deal_read("gives", what=good, count="all")
        acts = [{"kind": "act", "action": "say", "target": 0, "text": line}]
        pg.check.before(acts)
        n0 = len(pg.sim.events)
        pg.sim.step(acts)
        say_act, = of(pg.sim.events[n0:], "act")
        rec, = [r for r in of(pg.sim.events[n0:], "receipt") if r.data.get("action") == f"give_{good}"]
        rec.data[good] += 10
        rec.parents[0] = say_act.id
        assert pg.check.after() and typed_violations(pg.sim)

    # Astra 3 + Opus Note 4: malformed parents on settle receipt, reply, feel, come, relay never crash
    for bad in ("1", 1.0, 1000000):
        ps = Play(tmp_path / f"bad_p_{type(bad).__name__}_{str(bad).replace('.', '_')}", 11, 0)
        ps.promise("wood", 1)
        acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
        ps.check.before(acts)
        n0 = len(ps.sim.events)
        ps.sim.step(acts)
        rec, = of(ps.sim.events[n0:], "receipt")
        rec.parents[0] = bad
        assert log_violations(ps.sim.events) and ps.check.after()
        assert typed_violations(ps.sim) is not None and deal_violations(ps.sim.events) is not None
        assert wants_violations(ps.sim) is not None and feel_violations(ps.sim) is not None
        come_violations(ps.sim.events)
        relay_violations(ps.sim.events)

    # Malformed reply / sell_to ask parent (invariants.py:673)
    p_rep = Play(tmp_path / "bad_reply_p", 11, 0)
    p_rep.say("hello there", _deal_read("chat", what="nothing", quote="hello there"))
    rep, = of(p_rep.step(), "reply")
    es_r = copy.deepcopy(p_rep.sim.events)
    es_r[rep.id].parents[0] = 1000000
    assert deal_violations(es_r) is not None


def test_unified_unsupported_asks_missing_unheld_and_free_aid_quotes(tmp_path):
    """Astra 5 & 7: unified unsupported asks requires unheld('request'); extended free remedy lines book no sale."""
    from asiimov import sim_twoway as SW
    from test_engine_154_promises import _renumber

    # Astra 5: unsupported asks ("wood") requires unheld("request") in both incremental & whole-log paths
    p = Play(tmp_path / "asks_wood", 11, 0)
    line = "Can you give me some wood?"
    rd = _deal_read("asks", what="wood", by="listener", quote=line)
    ev = p.say(line, rd)
    u, = of(ev, "unheld")
    assert u.data["why"] == "request" and p.faults == []
    assert promise_violations(_renumber([e for e in p.sim.events if e.id != u.id]))

    real = SW.TwoWay._tw_unheld
    SW.TwoWay._tw_unheld = lambda self, o, w, why, ln, rid, r3=None: None if why == "request" else real(
        self, o, w, why, ln, rid, r3)
    try:
        p2 = Play(tmp_path / "asks_wood_skip", 11, 0)
        p2.say(line, rd)
        assert p2.faults and promise_violations(p2.sim.events)
    finally:
        SW.TwoWay._tw_unheld = real

    # Astra 7 + Opus B2 + Astra words.py: explicitly free remedy sentences must not emit deal_quote
    ph = Play(tmp_path / "free_remedy_4", 4, 9)
    for free_line in (
        "Don't pay me three coins. Take my remedy for free.",
        "Take my remedy for free. It won't cost you anything.",
        "It doesn't cost a thing. Take my remedy for free.",
        "No need to pay me a gold coin for this remedy.",
        "Don't pay me a single gold coin. Take my remedy.",
        "Don't pay me a few coins. Take my remedy for free.",
        "Don't pay me thirteen coins. Take my remedy for free.",
        "No need to pay me twenty coins for this remedy.",
        "You needn't pay me a coin. Take my remedy for free.",
        "It wouldn't cost you a coin. Take my remedy for free.",
        "Take my remedy for free, it's not going to cost you anything.",
        "No need to pay me a couple of coins, take my remedy.",
        "Take my remedy for free. You don't owe me a single coin.",
        "Take my remedy for free. It's not for sale.",
        "It costs zero coins. Take my remedy for free.",
        "Don't pay me 3coins for this. Take my remedy.",
        "I won't charge you even one coin. Take my remedy.",
    ):
        r, = of(ph.say(free_line, _deal_read(what="remedy", price="13", quote=free_line)), "mind_interpret")
        assert r.data["read"]["act"] == "chat" and r.data["read"]["price"] == NO_PLACE, free_line
        ph.step()
        assert not of(ph.sim.events, "ask")

    # Opus NB1 + Astra cap + positive sale cues still produce sales
    for paid_line in (
        "Won't cost you three coins, only two.",
        "You won't pay three coins, just two.",
        "It won't cost you five coins, I'll take four.",
        "Don't pay me any more than 3 coins for this remedy.",
        "It will cost you 3 coins.",
        "Make me an offer for my hoe.",
        "Let's make a deal.",
    ):
        assert interpret._sale_cue(paid_line), paid_line
    ph.verify()


def test_malformed_mind_turn_and_resolved_parents_never_crash_checker(tmp_path):
    """Opus B1: malformed parents ('1', 1.0, 1000000) on mind_turn and resolved fail cleanly without crashing."""
    import copy
    from asiimov.invariants import living_violations

    for bad in ("1", 1.0, 1000000):
        pb = Play(tmp_path / f"b1_mt_{type(bad).__name__}_{str(bad).replace('.', '_')}", 11, 0)
        mt = None
        while mt is None:
            pb.check.before([])
            n0 = len(pb.sim.events)
            pb.sim.step([])
            mts = [e for e in pb.sim.events[n0:] if e.kind == "mind_turn" and e.parents]
            if mts:
                mt = mts[0]
            else:
                assert pb.check.after() == []
        mt.parents[0] = bad
        assert log_violations(pb.sim.events) and pb.check.after()
        living_violations(pb.sim)
        wants_violations(pb.sim)

    pr = Play(tmp_path / "b1_res", 11, 0)
    res = None
    for _ in range(250):
        ev = pr.step()
        rs = [e for e in ev if e.kind == "resolved" and e.parents]
        if rs:
            res = rs[0]
            break
    assert res is not None
    for bad in ("1", 1.0, 1000000):
        es = copy.deepcopy(pr.sim.events)
        es[res.id].parents[0] = bad
        assert log_violations(es)
        wants_violations(type("S", (), {"events": es, "state": pr.sim.state})())


def test_settle_ask_requires_debt_priority_and_inventory(tmp_path):
    """Astra debt2.py: unsupported good ask requires unheld('request') unless owed first & held."""
    from test_engine_154_promises import _renumber

    cases = (
        (4, 9, [("food", 1), ("remedy", 1)], False),  # owns remedy, but food is due first -> unheld("request")
        (11, 0, [("remedy", 1)], False),              # remedy is due first, but inv[remedy]==0 -> unheld("request")
        (4, 9, [("remedy", 1)], True),                # remedy is due first AND held -> valid settle_ask
    )
    for body, target, debts, ok_expected in cases:
        p = Play(tmp_path / f"debt_{body}_{len(debts)}_{ok_expected}", body, target)
        for i, (what, n) in enumerate(debts):
            p.promise(what, n, hour=15 + i)
        assert not p.faults
        assert p.check.step([{"kind": "possess", "agent": target}]) == []
        p.a, p.t = p.t, p.a
        what = debts[-1][0]
        line = f"Can you give me some {what}?"
        ev = p.say(line, _deal_read("asks", what=what, by="listener", quote=line))
        assert p.faults == []
        us = of(ev, "unheld")
        if ok_expected:
            assert not us and not promise_violations(p.sim.events)
        else:
            assert [u.data["why"] for u in us] == ["request"]
            assert promise_violations(_renumber([e for e in p.sim.events if e.id != us[0].id]))


def test_b1_malformed_twoway_vow_clause_and_apart_never_crash_invariants(tmp_path, delivery):
    """Opus final B1(a)/B1(b)/NB2: malformed parents/clauses on non-sayback twoway, mind_vow, apart, kept never crash."""
    import copy
    import asiimov.invariants as INV
    import test_g2_vow as G2
    import test_twoway as TW

    # B1(a): non-sayback twoway contract with malformed parents[1]
    sim, _, t = TW.pair(TW.Reader(TW.promise()))
    evs, _ = TW.line(sim, t)
    con, = [e for e in evs if e.kind == "contract" and "twoway" in e.data]
    for bad_p in (-1, "1", 1.0, con.id, 99999):
        es = copy.deepcopy(sim.events)
        es[con.id].parents[1] = bad_p
        assert INV.promise_violations(es)

    # B1(b) & NB2: mind_vow reply/mind_answer malformed parents and answer_violations apart
    sim_v, me_v, t_v, _ = G2.vowing()
    evs_v, _ = G2.promised(sim_v, me_v, t_v)
    vow, = [e for e in evs_v if e.kind == "mind_vow"]
    rep = sim_v.events[vow.data["reply"]]
    ans_id = rep.parents[0]
    for bad_p in ("1", 1.0, -1, 99999):
        for target_id in (rep.id, ans_id):
            es = copy.deepcopy(sim_v.events)
            es[target_id].parents[0] = bad_p
            assert INV._vow_line(es, es[rep.id]) is None
            INV.promise_violations(es)  # must not raise TypeError/IndexError
            es_ap = copy.deepcopy(sim_v.events)
            es_ap[rep.id].data["apart"] = True
            es_ap[target_id].parents[0] = bad_p
            assert INV.answer_violations(es_ap) == []

    # NB2: kept/breach with malformed clause index must not raise TypeError/IndexError
    p = delivery
    p.promise(where=NO_PLACE)
    evs_k = p.give(wood=2)
    kept, = of(evs_k, "kept")
    con_b = p.promise("food", 1)
    p.past_due(con_b)
    breach, = of(p.sim.events, "breach")
    for target_id in (kept.id, breach.id):
        for bad_c in ("1", 1.0, -1, 999):
            es = copy.deepcopy(p.sim.events)
            es[target_id].data["clause"] = bad_c
            assert INV.promise_violations(es)


def test_b2_nb3_free_aid_counter_lookahead_and_negations(healer):
    """Opus final B2(a)/B2(b)/NB3: non-money 'a ...' after punctuation, I'm/am/costs/be-charging, keep-your/not-asking."""
    free_lines = (
        "It won't cost you a thing, only a smile",
        "No need to pay me anything, just a thank you",
        "Don't pay me a coin, only a promise to rest",
        "It won't cost you anything - just a kind word",
        "You don't need to pay me for help, just a hug",
        "No charge, just a neighborly favor",
        "Free of charge, merely a hand with harvest",
        "It won't cost you a copper, only a hug",
        "I'm not going to charge you 3 coins.",
        "I am not going to charge you 3 coins.",
        "I'm not gonna charge you a copper.",
        "I won't be charging you any silver.",
        "It never costs three coppers.",
        "It never costs a single copper.",
        "Keep your three silver, it's free.",
        "Keep your gold, friend.",
        "I'm not asking for three silver.",
        "I'm not asking for 3 coins.",
        "I'm not asking for 12 coins.",
        "I'm not going to ask for 3 coins.",
        "There's no need for you to pay me three silver.",
        "There's no need for 3 coins.",
        "No need for payment, keep your silver.",
    )
    paid_lines = (
        "Won't cost you three coins, only two.",
        "Won't cost you three coins, just a coin.",
        "Won't cost you three coppers, just a copper.",
        "Won't cost you three coins, just a single gold coin.",
        "It won't cost you five coins, I'll take four.",
        "Don't pay me any more than 3 coins, though 2 works.",
        "I'm not going to charge you 5 coins, make it 3.",
        "Keep your 5 silver, just give me 2.",
        "I'm not asking for five silver, only two.",
    )
    for line in free_lines:
        assert not interpret._sale_cue(line), line
        parsed = interpret.parse(
            json.dumps(_deal_read(what="remedy", price="3", quote=line)), [NO_PLACE], deals=True, line=line
        )
        assert parsed["act"] == "chat" and parsed["price"] == NO_PLACE, line
    for line in paid_lines:
        assert interpret._sale_cue(line), line
        parsed = interpret.parse(
            json.dumps(_deal_read(what="remedy", price="3", quote=line)), [NO_PLACE], deals=True, line=line
        )
        assert parsed["act"] == "offers_sale", line

    for line in (
        "It won't cost you a thing, only a smile",
        "I'm not going to charge you 3 coins.",
        "Keep your three coins, it's free.",
        "I'm not asking for 3 coins.",
        "There's no need for you to pay me three coins.",
    ):
        reading, = of(healer.say(line, _deal_read(what="remedy", price="3", quote=line)), "mind_interpret")
        assert reading.data["read"]["act"] == "chat" and not healer.faults

    counter = "Won't cost you three coins, just a coin."
    reading_paid, = of(healer.say(counter, _deal_read(what="remedy", price="1", quote=counter)), "mind_interpret")
    assert reading_paid.data["read"]["act"] == "offers_sale" and not healer.faults
