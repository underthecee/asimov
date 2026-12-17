"""Engine 155. Real player acts in a seeded core-v2 world, including the listener's confirmation and reply."""
import json
from hashlib import sha256

import pytest

from asiimov import interpret, persist, sim_deals
from asiimov.events import Event
from asiimov.interpret import NO_PLACE
from asiimov.invariants import (Checker, contract_violations, deal_violations, log_violations, paid_violations,
                                promise_violations, typed_violations)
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


def test_gifts_do_not_pay_for_visits(delivery):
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
    p = Play(tmp_path / "n4", 11, 0)
    p.promise("wood", 2)
    acts = [{"kind": "act", "action": "offer", "target": 0, "give": {"wood": 2}, "want": {}}]
    p.check.before(acts)
    n0 = len(p.sim.events)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sim_deals, "OFFER_GIFT_SETTLES", False)
        p.sim.step(acts)
    assert of(p.sim.events[n0:], "deal") and not of(p.sim.events[n0:], "kept")
    assert any("covered an open or broken debt" in v for v in paid_violations(p.sim))
    assert any("covered an open or broken debt" in v for v in p.check.after())
