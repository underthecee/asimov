"""Regression tests for Engine 150: trade-payment safety, one-way gift grounding & natural gossip pass."""
import json
import pathlib

import pytest

from asiimov import interpret as I, persist
import test_contracts as C
from asiimov.invariants import Checker, living_violations, state_violations
from asiimov.minds import MindReply
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION, GIFT_ONE_WAY, TICKS_PER_DAY
from asiimov.sim_talk import is_trade_payment
from asiimov.sim_twoway import UNHELD_ANSWER
from asiimov.sim_voice import PASS_ASK, pass_tail
from asiimov.world import core_v2_stakes
from test_coherent_presence_146 import _deal_read
from test_engine_148 import ScriptedMind
from test_engine_149 import _v2_world


def _walk_to_partner(check: Checker, sim, place: str = "market", want_food: int = 0, min_coin: int = 6):
    me = sim.state["agents"][0]
    if me["inv"]["coin"] >= min_coin:
        pass
    else:
        me = next(a for a in sim.state["agents"] if a["inv"]["coin"] >= min_coin and not a["asleep"] and a["role"] != "child")
        assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": place}]) == []
    partner = None
    for _ in range(40):
        assert check.step([]) == []
        t = sim.state["tick"]
        if me["place"] == place and me["route"] is None:
            partner = next(
                (o for o in sim.state["agents"]
                 if o["id"] != me["id"] and o["role"] != "child" and not o["asleep"]
                 and o["place"] == place and o["route"] is None
                 and o["sleep_tick"] > t + 8 and o["inv"]["food"] >= want_food),
                None,
            )
            if partner is not None:
                break
    assert partner is not None, f"no partner found at {place}"
    return me, partner


def test_interpret_prompt_warns_against_gives_for_purchases_and_bundles():
    places = ["none", "plaza", "market", "Bane's home", "Mika's home"]
    p_deals = I.interpret_prompt("Bane", "Mika", "Here is 6 coin.", [], [], "Day 1, 09:00",
                                 places, 9, deals=True)
    assert "Use gives ONLY for a free gift" in p_deals
    assert 'offers_buy with what="something else"' in p_deals

    p_no_deals = I.interpret_prompt("Bane", "Mika", "Here is 6 coin.", [], [], "Day 1, 09:00",
                                    places, 9, deals=False)
    assert "Use gives ONLY for a free gift" not in p_no_deals

    p_legacy = I.interpret_prompt("Bane", "Mika", "Here is 6 coin.", [], [], "Day 1, 09:00",
                                  places, 9, legacy=True, deals=True)
    assert "Use gives ONLY for a free gift" not in p_legacy


@pytest.mark.parametrize("text,what", [
    ("Deal. 4 coin for one food and 2 coin for one wood. Here is 6 coin.", "coin"),
    ("Here is 4 coin for 1 food.", "coin"),
    ("Take 3 coin in exchange for a tool.", "coin"),
    ("Here is 2 wood for 4 coin.", "wood"),
    ("Here is 2 wood for 1 tool.", "wood"),
    ("Here is 2 coin for a bundle of wood.", "coin"),
    ("Thanks, deal! Here is 6 coin for 1 food and 1 wood.", "coin"),
    ("Like I said earlier, 6 coin for 1 food.", "coin"),
    ("Thank you, here is 4 coin for 1 food.", "coin"),
    ("Here is 6 coin, hand over the food and wood.", "coin"),
    ("Here is 4 coin for the axe.", "coin"),
    ("Here is 1 hoe for 3 coin.", "hoe"),
])
def test_is_trade_payment_blocks_purchases_and_bundles(text, what):
    rd = {"act": "gives", "what": what, "sure": "clear"}
    assert is_trade_payment(rd, text) is True


def test_is_trade_payment_allows_free_gifts_gratitude_and_debts():
    assert is_trade_payment({"act": "gives", "what": "tools", "sure": "clear"},
                            "Here, take one of my tools now. It's yours for free.") is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "clear"},
                            "Here is 2 coin for your trouble.") is False
    assert is_trade_payment({"act": "gives", "what": "food", "sure": "clear"},
                            "Here is 1 food for your household.") is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "clear"},
                            "Here is 6 coin for breakfast.", owes_what=True) is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "clear"},
                            "Here is 6 coin for the food you lent me earlier.") is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "clear"},
                            "Here is the 4 coin for the food I owed you.") is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "clear"},
                            "Here is 6 coin to pay back the food I borrowed.") is False
    assert is_trade_payment({"act": "gives", "what": "food", "sure": "clear"},
                            "Here is 1 food for a meal.") is False
    assert is_trade_payment({"act": "gives", "what": "coin", "sure": "unsure"},
                            "Here is 4 coin for 1 food.") is False
    assert is_trade_payment({"act": "offers_buy", "what": "food", "sure": "clear"},
                            "Here is 4 coin for 1 food.") is False


def test_sim_vetoes_misread_gives_on_bundle_purchase_without_moving_coin(tmp_path):
    line = "Deal. 4 coin for one food and 2 coin for one wood. Here is 6 coin."

    class BadGivesMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret" and line in req.prompt:
                rd = _deal_read("gives", by="speaker", what="coin", count="6", quote="Here is 6 coin.")
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = BadGivesMind(answers_by_line={
        line: {"says": "Please settle one item at a time — nothing changed hands yet.", "next": "carry_on"},
    })
    world, sim, check = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, trader = _walk_to_partner(check, sim, place="market", min_coin=10)
    coin_before, trader_before = me["inv"]["coin"], trader["inv"]["coin"]
    mind.seen_answers.clear()

    assert check.step([{"kind": "act", "action": "say", "target": trader["id"], "text": line}]) == []
    for _ in range(5):
        assert check.step([]) == []

    assert me["inv"]["coin"] == coin_before
    assert trader["inv"]["coin"] == trader_before
    assert any(e.kind == "unheld" and e.actor == me["id"] and e.data.get("why") == "request"
               for e in sim.events)
    assert not any(e.kind == "receipt" and e.data.get("action") == "give_coin" and e.actor == me["id"]
                   for e in sim.events)
    sid = next(e.id for e in reversed(sim.events) if e.kind == "said" and e.actor == me["id"])
    assert sim._gift_line(trader, sid) is None
    assert mind.seen_answers
    prompt = mind.seen_answers[-1].prompt
    assert UNHELD_ANSWER["request"].strip() in prompt
    assert "settle one item at a time" in prompt
    world.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_sim_allows_coin_repayment_for_food_when_player_owes_coin(tmp_path):
    line = "Here is 6 coin for the food."

    class RepayMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret" and line in req.prompt:
                rd = _deal_read("gives", by="speaker", what="coin", count="6", quote="Here is 6 coin.")
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = RepayMind(answers_by_line={
        line: {"says": "Thanks, that settles the 6 coin you owed me.", "next": "carry_on"},
    })
    _, sim, check = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, creditor = _walk_to_partner(check, sim, place="market", want_food=1, min_coin=10)
    C.force(sim, True)
    assert check.step([C.promise(creditor, want={"food": 1}, mine={"coin": 6}, due=108)]) == []
    for _ in range(4):
        if sim._owed(me["id"], creditor["id"]):
            break
        assert check.step([]) == []
    assert sim._owed(me["id"], creditor["id"])
    coin_before, cred_before = me["inv"]["coin"], creditor["inv"]["coin"]
    n0 = len(sim.events)

    assert check.step([{"kind": "act", "action": "say", "target": creditor["id"], "text": line}]) == []
    assert me["inv"]["coin"] == coin_before - 6
    assert any(e.kind in ("kept", "mended") and e.actor == me["id"] and e.data.get("gives") == {"coin": 6}
               for e in sim.events[n0:])
    assert not any(e.kind == "unheld" for e in sim.events[n0:])
    for _ in range(5):
        assert check.step([]) == []


def test_sim_one_way_gift_prompt_includes_gift_one_way_grounding(tmp_path):
    line = "Here, take 2 coin."

    class GiftMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret" and line in req.prompt:
                rd = _deal_read("gives", by="speaker", what="coin", count="2", quote="Here, take 2 coin.")
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = GiftMind(answers_by_line={
        line: {"says": "Thank you kindly.", "next": "carry_on"},
    })
    _, sim, check = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, villager = _walk_to_partner(check, sim, place="plaza", min_coin=5)
    coin_before, vil_before = me["inv"]["coin"], villager["inv"]["coin"]
    mind.seen_answers.clear()

    assert check.step([{"kind": "act", "action": "say", "target": villager["id"], "text": line}]) == []
    for _ in range(5):
        assert check.step([]) == []

    assert me["inv"]["coin"] == coin_before - 2
    assert villager["inv"]["coin"] == vil_before + 2
    assert mind.seen_answers
    prompt = mind.seen_answers[-1].prompt
    assert f"{me['name']} handed you 2 coin just now." in prompt
    assert GIFT_ONE_WAY.format(who=me["name"]) in prompt
    assert f"Nothing moved from you to {me['name']}" in prompt
    assert "do not claim you handed them anything." in prompt
    assert "Nothing changed hands" not in prompt


def test_pass_prompt_forbids_copying_cut_quotes_verbatim(request):
    assert "Never copy raw quotation marks" in PASS_ASK
    assert "without guessing any cut-off part." in PASS_ASK
    tail = pass_tail("Bram", "Isne asked what guards do")
    assert "Never copy raw quotation marks" in tail
    assert "without guessing any cut-off part." in tail
    request.getfixturevalue("no_engine_150")
    from asiimov import sim_voice as SV
    assert "Never copy raw quotation marks" not in SV.PASS_ASK


def test_tapped_chip_coin_gift_followed_by_trade_wording_is_not_vetoed(tmp_path):
    line = "That coin is for 1 food, please."

    class TappedGivesMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret" and line in req.prompt:
                rd = _deal_read("gives", by="speaker", what="coin", count="5", quote=line)
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = TappedGivesMind(answers_by_line={
        line: {"says": "Got your coin, thank you.", "next": "carry_on"},
    })
    _, sim, check = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, trader = _walk_to_partner(check, sim, place="market", min_coin=10)
    gift_coin = sim._gift_coin()
    assert check.step([{"kind": "act", "action": "give_coin", "target": trader["id"]}]) == []
    coin_after_chip = me["inv"]["coin"]
    n0 = len(sim.events)
    mind.seen_answers.clear()

    assert check.step([{"kind": "act", "action": "say", "target": trader["id"], "text": line}]) == []
    for _ in range(5):
        assert check.step([]) == []

    assert me["inv"]["coin"] == coin_after_chip
    assert not any(e.kind == "unheld" for e in sim.events[n0:])
    assert mind.seen_answers
    prompt = mind.seen_answers[-1].prompt
    assert f"{me['name']} has just handed you coin." in prompt
    assert UNHELD_ANSWER["request"].strip() not in prompt
    assert GIFT_ONE_WAY.format(who=me["name"]) not in prompt


def test_sim_vetoes_polite_bundle_purchase_without_moving_coin(tmp_path):
    line = "Thanks, deal! Here is 6 coin for 1 food and 1 wood."

    class PoliteBadGivesMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret" and line in req.prompt:
                rd = _deal_read("gives", by="speaker", what="coin", count="6", quote="Here is 6 coin.")
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = PoliteBadGivesMind(answers_by_line={
        line: {"says": "Let's settle one item at a time — nothing changed hands.", "next": "carry_on"},
    })
    _, sim, check = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, trader = _walk_to_partner(check, sim, place="market", min_coin=10)
    coin_before, trader_before = me["inv"]["coin"], trader["inv"]["coin"]
    n0 = len(sim.events)

    assert check.step([{"kind": "act", "action": "say", "target": trader["id"], "text": line}]) == []
    assert me["inv"]["coin"] == coin_before
    assert trader["inv"]["coin"] == trader_before
    for _ in range(5):
        assert check.step([]) == []
    assert any(e.kind == "unheld" and e.actor == me["id"] and e.data.get("why") == "request"
               for e in sim.events[n0:])


def test_no_engine_150_interpret_prompt_allows_all_keyword_args(no_engine_150):
    places = ["none", "plaza", "market", "Bane's home", "Mika's home"]
    p = I.interpret_prompt(speaker="Bane", listener="Mika", line="Hi", before=[], standing=[],
                           now="Day 1, 09:00", where=places, hour_now=9, deals=True)
    assert "Use gives ONLY for a free gift" not in p


def test_engine_150_replay_and_persist_resume_byte_identical(tmp_path):
    p_full = tmp_path / "full"
    p_res = tmp_path / "resumed"
    bundle_line = "Deal. 4 coin for one food and 2 coin for one wood. Here is 6 coin."
    gift_line = "Here, take 2 coin."

    def make_mind(dies_at=None):
        class ControlledMind(ScriptedMind):
            def decide(self, req):
                if dies_at is not None and req.tick >= dies_at:
                    raise RuntimeError("boom")
                if req.kind == "interpret":
                    if "6 coin" in req.prompt:
                        return MindReply(json.dumps(_deal_read(
                            "gives", by="speaker", what="coin", count="6", quote="Here is 6 coin.")),
                            "script", {}, "stop")
                    return MindReply(json.dumps(_deal_read(
                        "gives", by="speaker", what="coin", count="2", quote="Here, take 2 coin.")),
                        "script", {}, "stop")
                return super().decide(req)

        return ControlledMind(answers_by_line={
            bundle_line: {"says": "Settle one item at a time — nothing changed hands.", "next": "carry_on"},
            gift_line: {"says": "Thanks for the gift.", "next": "carry_on"},
        })

    probe_w = persist.start(str(tmp_path / "probe"), 1, 15, make_mind(), "id", {}, days=3,
                            **core_v2_stakes(talk_declare=True))
    probe = probe_w.sim
    probe.run_until(48)
    pair = None
    for _ in range(80):
        t = probe.state["tick"]
        for a in probe.state["agents"]:
            if a["asleep"] or a["place"] is None or a["sleep_tick"] <= t + 10:
                continue
            b = next((o for o in probe.state["agents"] if o["id"] != a["id"] and o["role"] != "child"
                      and not o["asleep"] and o["place"] == a["place"] and o["sleep_tick"] > t + 10), None)
            if b is not None:
                pair = (t, a["id"], b["id"])
                break
        if pair is not None:
            break
        probe.step()
    assert pair is not None
    t0, me_id, other_id = pair
    end_tick = TICKS_PER_DAY + 15
    schedule = {
        t0: [{"kind": "possess", "agent": me_id}],
        t0 + 1: [{"kind": "act", "action": "say", "target": other_id, "text": bundle_line}],
        t0 + 4: [{"kind": "act", "action": "say", "target": other_id, "text": gift_line}],
    }

    w1 = persist.start(str(p_full), 1, 15, make_mind(), "id", schedule, days=3, **core_v2_stakes(talk_declare=True))
    check = Checker(w1.sim)
    while w1.sim.state["tick"] < end_tick:
        t = w1.sim.state["tick"]
        check.before(schedule.get(t, []))
        w1.advance(t + 1)
        assert check.after() == []
    w1.finish()
    assert w1.sim.events[0].data["engine"] == ENGINE_VERSION == "150"
    assert not state_violations(w1.sim) and not living_violations(w1.sim)
    r = replay(w1.sim.events)
    assert r.state_hash() == w1.sim.state_hash()

    w_crash = persist.start(str(p_res), 1, 15, make_mind(dies_at=t0 + 4), "id", schedule, days=3,
                            **core_v2_stakes(talk_declare=True))
    with pytest.raises(RuntimeError, match="boom"):
        w_crash.advance(end_tick)
    w2 = persist.resume(str(p_res), make_mind(), days=3)
    w2.advance(end_tick)
    w2.finish()
    assert (p_full / "events.jsonl").read_bytes() == (p_res / "events.jsonl").read_bytes()
    assert w2.sim.state_hash() == w1.sim.state_hash()
