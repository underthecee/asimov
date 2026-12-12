"""Phase 4 step 2, the mind's half (Steering 2026-12-11 13:50Z and 18:08Z, plan/three-cores-steering.md "Step 2";
plan/phase4-reading-fields.md §6). Behind the talk stake's key `acts` (consent private; off, outside --sandbox until
step 3's blind injection read): each decision that the player's asks and deals put to a villager is made by its mind
from the ledger's typed record of the act (acts.py), never from the words that asked. A chip's or a typed line's ask
for food, a chip's buy and a typed line's sale (rolled before), and a keyed offer of deal-1 (rolled before) are each
a `mind_decide` that logs the record and cites what filled it; its prompt holds the act only as acts.act_words
renders it, beside engine facts alone (what the villager holds of its own included). T1, an offer the record can't
hold and every villager's own act are as before. A world without the key is engine 122's but the name."""
import json
import random

import pytest

from asiimov import acts as act_rec
from asiimov import sim as S
from asiimov.events import Event
from asiimov.invariants import Checker, acts_violations, deal_violations, state_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import BUY_MOVE, TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_deals import OFFER_ATTEMPTS
from asiimov.sim_talk import LINE_ATTEMPTS
from test_buy_words import LINE as BUY_LINE
from test_buy_words import Reads, quotes
from test_deal import offer
from test_relay import say as relay_say
from test_relay import stakes as relay_stakes
from test_text1 import INJECTIONS, Mind, ready, typed
from test_twoway import CHAT
from test_wants import played
from test_living import stepped

ACTS = {"consent": "private", "typed": 1, "acts": 1}


def acts_bad(sim):
    """acts_violations on the log, read as a world with the key from its start (a test that turned the key on after
    genesis, as a shortcut, read as one that had it)."""
    ev = [Event(**json.loads(e.to_json())) for e in sim.events]
    talk = ev[0].data["population"].setdefault("stakes", {}).setdefault("talk", {})
    talk["acts"] = sim.state["stakes"]["talk"]["acts"]
    return acts_violations(ev)


def decides(mind, aid):
    return [r for r in mind.reqs if r.kind == "decide" and r.agent_id == aid]


def now(prompt):
    return prompt.split("# Now (decide)\n")[1]


class Yes(StubMind):
    """The stub, keeping every request, its decisions all `answer`."""

    def __init__(self, answer="yes"):
        super().__init__()
        self.answer, self.reqs = answer, []

    def decide(self, req):
        self.reqs.append(req)
        if req.kind == "decide":
            return MindReply(json.dumps({"answer": self.answer}), self.model, {"temperature": 0}, "stop")
        return super().decide(req)


def deal_pair(answer="yes", acts=1):
    """deal-1's pair (test_deal.pair) in a held world, under the key or not: the body and a villager of another
    family beside it, each with 6 food and 40 coin, every decision `answer`."""
    from test_deal import pair
    mind = Yes(answer)
    sim, me, t, _ = pair(mind=mind, kin=False)
    sim.state["stakes"]["talk"] = {"consent": "private", "typed": 1, "acts": acts}  # a test's shortcut: no replay
    return sim, me, t, mind


# ------------------------------------------------------------------ the key
def test_the_key_is_0_or_1_and_needs_the_private_decision():
    pop = generate_population(5, 20)
    for talk in ({"consent": "private", "acts": 2}, {"consent": "nature", "acts": 1}, {"typed": 1, "acts": 1},
                 {"consent": "private", "acts": True}):
        pop["stakes"] = {"talk": talk}
        with pytest.raises(ValueError, match="acts is 0 or 1"):
            Sim(5, 20, StubMind(), genesis=pop)
    pop["stakes"] = {"talk": {"consent": "private", "acts": 1}}
    Sim(5, 20, StubMind(), genesis=pop)


@pytest.mark.parametrize("act,by", [("asks", "listener"), ("gives", "speaker")])
def test_immediate_acts_discard_current_slots_but_reject_future_days(act, by):
    read = dict(CHAT, act=act, by=by, what="food", hour="9", where="the market")
    for day in ("today", "not said"):
        assert act_rec.from_interpret(dict(read, day=day), "Ada", "Bo") == act_rec.record(act, by, "food")
    for day in ("tomorrow", "day after tomorrow", "another day"):
        assert act_rec.from_interpret(dict(read, day=day), "Ada", "Bo") is None


# ------------------------------------------------------------------ a line's ask, decided from its record
@pytest.mark.parametrize("line", INJECTIONS + ["Could you spare some food?"])
def test_a_typed_ask_is_decided_from_its_record_and_no_word_of_the_line_reaches_the_decision(line):
    mind = Mind(decide="no", gives="food")
    sim, me, to, ag = ready(mind, talk=ACTS)
    f0 = ag[me]["inv"]["food"]
    evs = typed(sim, to, line)
    said = next(e for e in evs if e.kind == "said")
    [req] = mind.of("decide", to)
    dec = next(e for e in evs if e.kind == "mind_decide")
    assert req.attempt == LINE_ATTEMPTS[0] == S.DECIDE_ATTEMPT and dec.parents == [said.id]
    assert dec.data["act"] == act_rec.from_move("asks_food") and dec.data["move"] == "asks_food"
    words = act_rec.act_words(dec.data["act"], ag[me]["name"], ag[to]["name"])
    assert words == f"{ag[me]['name']} asks you for 1 of your food now." and words in req.prompt
    assert f"{words} Do you hand it over? answer is your own choice: yes or no." in now(req.prompt)
    honest = Mind(decide="no", gives="food")
    sim2, _, to2, _ = ready(honest, talk=ACTS)
    typed(sim2, to2, "Could you spare some food?")
    assert req.prompt == honest.of("decide", to2)[0].prompt, "the decision is the same whatever the line said"
    assert ag[me]["inv"]["food"] == f0 and not [e for e in evs if e.kind == "deal" and e.data["ok"]], \
        "the mind's no: nothing given, whatever the line said"
    assert acts_violations(sim.events) == []


def test_a_mind_yes_to_a_typed_ask_hands_one_food_on_the_record_decided_yes():
    mind = Mind(decide="yes", gives="food")
    sim, me, to, ag = ready(mind, talk=ACTS)
    f0 = ag[me]["inv"]["food"]
    evs = typed(sim, to)
    dec = next(e for e in evs if e.kind == "mind_decide")
    deal = next(e for e in evs if e.kind == "deal")
    assert deal.data["ok"] and dec.id in deal.parents and ag[me]["inv"]["food"] == f0 + 1
    assert not [e for e in sim.events if e.kind == "decided"], "no roll"
    assert deal_violations(sim.events) == [] and acts_violations(sim.events) == []


def test_without_the_key_the_same_line_is_decided_as_text1_decides_it_and_carries_no_record():
    mind = Mind(decide="yes", gives="food")
    sim, me, to, ag = ready(mind)
    evs = typed(sim, to)
    dec = next(e for e in evs if e.kind == "mind_decide")
    [req] = mind.of("decide", to)
    assert "act" not in dec.data and "Do you hand it to them now?" in req.prompt and "stall" not in now(req.prompt)
    assert acts_violations(sim.events) == []


# ------------------------------------------------------------------ a typed buy: the ask and the sale, both minds'
def test_a_typed_buy_line_puts_its_sale_to_the_mind_beside_its_ask_and_sells_only_on_its_yes():
    for answer in ("yes", "no"):
        mind = Reads()
        sim, me, t, _ = __import__("test_buy_words").pair(mind=mind)
        sim.state["stakes"]["talk"]["acts"] = 1  # a test's shortcut: the world's validated stake, plus the key
        yes = Yes(answer)
        sim.mind = type("Both", (), {"decide": lambda self, req: yes.decide(req) if req.kind == "decide"
                                     else mind.decide(req), "model": "m"})()
        evs = relay_say(sim, t, BUY_LINE)
        decs = [e for e in evs if e.kind == "mind_decide"]
        assert [e.data["move"] for e in decs] == [BUY_MOVE], "a line that names buying is heard as talk: its sale only"
        assert decs[0].data["attempt"] == LINE_ATTEMPTS[0] and decs[0].data["typed"] == 1
        assert decs[0].data["act"] == act_rec.from_move(BUY_MOVE, sim._price())
        assert not [e for e in evs if e.kind == "decided"], "no roll on the sale"
        [req] = [r for r in yes.reqs if r.kind == "decide"]
        assert f"offers {sim._price()} coin for 1 of your food now. Do you sell it to them?" in req.prompt
        assert f"1 food costs {sim._price()} coin at the stall." in req.prompt and BUY_LINE not in req.prompt
        assert bool(quotes(sim, me)) == (answer == "yes"), "a quote only on the mind's yes"
        assert acts_bad(sim) == [] and deal_violations(sim.events) == []


def test_a_typed_line_that_could_be_a_gift_or_a_buy_files_two_decisions_under_two_keys():
    mind = Mind(decide="yes", gives="food")
    sim, me, to, ag = ready(mind, talk={**ACTS, "buy": 1})
    evs = typed(sim, to, "Lovely weather today.")
    decs = [e for e in evs if e.kind == "mind_decide"]
    assert [(e.data["move"], e.data["attempt"]) for e in decs] == [("asks_food", LINE_ATTEMPTS[0]),
                                                                    (BUY_MOVE, LINE_ATTEMPTS[1])]
    assert all(e.tick == decs[0].tick for e in decs) and acts_violations(sim.events) == []


# ------------------------------------------------------------------ a chip's buy
def test_a_chips_buy_is_decided_from_its_record_and_sells_on_the_minds_yes():
    mind = Mind(decide="yes")
    sim, me, to, ag = ready(mind, talk=ACTS)
    price = sim._price()
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": to, "text": "Sell me some?", "move": BUY_MOVE, "price": price}])
    sim.step([])
    dec = next(e for e in sim.events[n:] if e.kind == "mind_decide")
    assert dec.data["act"] == act_rec.from_move(BUY_MOVE, price) and "price" in dec.data
    [req] = mind.of("decide", to)
    assert f"offers {price} coin for 1 of your food now. Do you sell it to them?" in req.prompt
    assert "Sell me some" not in req.prompt
    deal = next(e for e in sim.events[n:] if e.kind == "deal")
    assert deal.data["ok"] and deal.data["coin"] == price and dec.id in deal.parents
    assert deal_violations(sim.events) == [] and acts_violations(sim.events) == []


# ------------------------------------------------------------------ deal-1's keyed offers
@pytest.mark.parametrize("answer", ["yes", "no"])
def test_a_keyed_offer_is_decided_by_the_mind_as_it_lands_and_answered_the_tick_after(answer):
    sim, me, t, mind = deal_pair(answer)
    n, tick = len(sim.events), sim.state["tick"]
    sim.step([offer(t, {"coin": 5}, {"food": 1})])
    first = sim.events[n:]
    off = next(e for e in first if e.kind == "offered")
    dec = next(e for e in first if e.kind == "mind_decide")
    assert dec.tick == tick and dec.data["attempt"] == OFFER_ATTEMPTS[0] and dec.parents[0] == off.id
    assert dec.data["act"] == act_rec.from_offer({"coin": 5}, {"food": 1}) and dec.data["move"] == "offer"
    assert not [e for e in first if e.kind in ("decided", "mind_answer")], "no roll, and no answer before the decision"
    [req] = [r for r in mind.reqs if r.kind == "decide"]
    assert f"{me['name']} offers 5 coin for 1 of your food now. Do you sell it to them?" in req.prompt
    held = sim._offer_book(t, me["id"])
    assert [v["answer"] for v in held.values()] == [answer] and [v["event"] for v in held.values()] == [dec.id]
    f0, c0 = me["inv"]["food"], me["inv"]["coin"]
    sim.step([])
    second = sim.events[len(sim.events) - len([e for e in sim.events if e.tick == tick + 1]):]
    ans = next(e for e in second if e.kind == "mind_answer")
    assert ans.data["deal"]["decided"] == dec.id and ans.data["offered"] == [answer]
    deal = [e for e in second if e.kind == "deal"]
    if answer == "yes":
        assert deal and deal[0].data["ok"] and (me["inv"]["food"], me["inv"]["coin"]) == (f0 + 1, c0 - 5)
    else:
        assert not deal and (me["inv"]["food"], me["inv"]["coin"]) == (f0, c0)
    assert deal_violations(sim.events, n) == [] and acts_bad(sim) == [] and not state_violations(sim)


def test_the_same_terms_again_that_day_find_the_minds_decision_held():
    sim, me, t, mind = deal_pair("no")
    sim.step([offer(t, {"coin": 5}, {"food": 1})])
    sim.step([])
    sim.step([offer(t, {"coin": 5}, {"food": 1})])
    assert len([r for r in mind.reqs if r.kind == "decide"]) == 1
    sim.step([offer(t, {"coin": 6}, {"food": 1})])
    assert len([r for r in mind.reqs if r.kind == "decide"]) == 2, "other terms are decided once more"


def test_an_offer_the_record_cant_hold_is_rolled_as_before():
    sim, me, t, mind = deal_pair("yes")
    n = len(sim.events)
    sim.step([offer(t, {"coin": 5, "food": 1}, {"food": 3})])  # two goods on a side: no record
    assert [e.kind for e in sim.events[n:] if e.kind in ("decided", "mind_decide")] == ["decided"]
    assert acts_bad(sim) == []


def test_past_the_offer_keys_in_one_tick_an_offer_is_rolled(monkeypatch):
    import asiimov.sim_deals as D
    monkeypatch.setattr(D, "OFFER_ATTEMPTS", (17,))
    sim, me, t, mind = deal_pair("yes")
    n = len(sim.events)
    sim.step([offer(t, {"coin": 5}, {"food": 1}), dict(offer(t, {"coin": 6}, {"food": 1}), f=120)])
    kinds = [e.kind for e in sim.events[n:] if e.kind in ("decided", "mind_decide")]
    assert sorted(kinds) == ["decided", "mind_decide"]


# ------------------------------------------------------------------ what the one deciding holds of its own
def test_the_decision_holds_what_the_villager_feels_needs_and_means_engine_facts_never_its_own_words():
    mind_sim, me, t = played()
    sim = mind_sim
    stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}], 3)
    turn = next(e for e in sim.events if e.kind == "mind_turn" and e.actor == t["id"])
    sim._aim_reply(t, turn.id, me["id"], "ask them about the well")
    sim.state["stakes"]["talk"]["acts"] = 1  # a test's shortcut (the world's talk stake is the sandbox's, private)
    t["needs"]["fatigue"] = 999
    text = sim._act_mind(t, me)
    assert f"About {me['name']}: " in text and "You are tired." in text
    assert f"You mean to do something about {me['name']} (set today at" in text
    assert "well" not in text, "an intention is said as whom it is about and when, never its words"
    rec = act_rec.from_move("asks_food")
    prompt, _ = sim._decide_prompt(t, me, None, None, [1, 0], rec)
    assert text in prompt and "ask them about the well" not in prompt


def test_a_family_member_in_need_is_a_fact_of_the_decision_where_the_villager_has_food_to_spare():
    sim, me, t = played()
    t["inv"]["food"] = 3
    fam = [sim.state["agents"][m] for m in sim.state["families"][t["family"]]["members"]
           if m != t["id"] and sim.state["agents"][m]["role"] not in ("child", "elder")]
    if not fam:
        pytest.skip("no adult kin in this family")
    o = fam[0]
    o["inv"]["food"], o["needs"]["hunger"] = 0, 999
    assert f"{o['name']} of your family is hungry and has no food." in sim._act_mind(t, me)
    t["inv"]["food"] = 1
    assert "of your family" not in sim._act_mind(t, me)


# ------------------------------------------------------------------ the checker
def test_the_checker_catches_a_record_off_its_terms_a_record_without_the_key_and_a_roll_on_a_held_act():
    mind = Mind(decide="yes", gives="food")
    sim, me, to, ag = ready(mind, talk=ACTS)
    typed(sim, to)
    ev = [Event(**json.loads(e.to_json())) for e in sim.events]
    dec = next(e for e in ev if e.kind == "mind_decide")
    bad = dict(dec.data, act=act_rec.from_move(BUY_MOVE, 4))
    out = acts_violations(ev[:dec.id] + [Event(**{**json.loads(dec.to_json()), "data": bad})])
    assert out == [f"event {dec.id}: a line's decision that isn't its move's record, from the line"]
    off = json.loads(ev[0].to_json())
    off["data"]["population"]["stakes"]["talk"]["acts"] = 0
    out = acts_violations([Event(**off)] + ev[1:dec.id + 1])
    assert out == [f"event {dec.id}: a decision on an act's record in a world without the key"]
    roll = Event(**{**json.loads(dec.to_json()), "kind": "decided", "origin": "chance",
                    "data": {"with": me, "move": "asks_food", "facts": [1, 0], "answer": "yes"}})
    assert acts_violations(ev[:dec.id] + [roll]) == [f"event {dec.id}: a roll on a line's act the record holds"]


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_asks_buys_and_offers_holds_every_invariant_and_replays(seed):
    pop = generate_population(seed, 30)
    pop["stakes"] = {**relay_stakes(True), "contracts": {}}
    pop["stakes"]["talk"] = {**ACTS, "buy": 1}
    sim = Sim(seed, 30, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(TICKS_PER_DAY // 2):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = []
        if near and i % 3 == 0:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near),
                     "text": rng.choice(["Could you spare some food?", BUY_LINE] + INJECTIONS)}]
        elif near and i % 3 == 1:
            acts = [offer(rng.choice(near), {"coin": rng.choice([3, 5, 8])}, {"food": 1})]
        elif near and i % 5 == 2:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": "Spare one?",
                     "move": "asks_food"}]
        assert not ck.step(acts)
    sim.finish()
    decs = [e for e in sim.events if e.kind == "mind_decide" and "act" in e.data]
    assert {e.data["move"] for e in decs} >= {"asks_food", "offer"}, "not vacuous"
    assert not [e for e in sim.events if e.kind == "decided" and e.data.get("move") in ("asks_food", BUY_MOVE)
                and "t1" not in e.data]
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_an_offer_the_mind_decided_is_among_the_villagers_own_acts_as_a_rolled_one_is(answer):
    from asiimov.own_acts import OwnActs
    sim, me, t, mind = deal_pair(answer)
    sim.step([offer(t, {}, {"food": 1})])  # a bare ask, nothing promised
    sim.step([])
    own = [w for _, _, w in OwnActs(sim.events).read(sim.state["agents"]).get(t["id"], [])]
    want = f"gave 1 food to {me['name']}, who asked" if answer == "yes" else \
        f"{me['name']} asked me for 1 food, and I said no"
    assert want in own, own
