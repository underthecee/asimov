"""Regression tests for Engine 147: grounded living handovers, Day N anchoring, price inquiries & honest prompts."""
import hashlib
import json
import pathlib

import pytest

from asiimov import inhabitant, persist
from asiimov.invariants import (
    Checker, acts_violations, declared_violations, living_violations, promise_violations, state_violations,
    typed_violations,
)
from asiimov.interpret import INTERPRET_LINE, NO_PLACE, interpret_prompt
from asiimov.lexicon import named_day_rel
from asiimov.minds import MindReply, StubMind
from asiimov.replay import replay
from asiimov.sim import BRING_UNHELD, ENGINE_VERSION, TICKS_PER_DAY, Sim
from asiimov.sim_talk import BUY_MOVE, DEAL_QUOTE, SELL_TO, is_price_inquiry, price_inquiry
from asiimov.sim_twoway import TW_WHY, UNHELD_ANSWER, tw_anchor
from asiimov.sim_typed import NOTHING_CHANGES
from asiimov.world import CORE_V2, core_v2_stakes, world_options


def _deal_read(act, by="speaker", what="food", count="1", price=NO_PLACE,
               back_what=NO_PLACE, back_count=NO_PLACE, day="not said", hour="not said",
               where=NO_PLACE, sure="clear", quote="ok"):
    return {
        "quote": quote,
        "act": act,
        "by": by,
        "what": what,
        "count": count,
        "where": where,
        "day": day,
        "hour": hour,
        "answer": "none",
        "sure": sure,
        "price": price,
        "back_what": back_what,
        "back_count": back_count,
    }


class ScriptedMind(StubMind):
    """Deterministic StubMind driven by explicit prompts and lines."""

    def __init__(self, *, interprets=None, yesnos=None, decides=None, answers_by_line=None, turn_fn=None):
        super().__init__()
        self.interprets = dict(interprets or {})
        self.yesnos = dict(yesnos or {})
        self.decides = dict(decides or {})
        self.answers_by_line = dict(answers_by_line or {})
        self.turn_fn = turn_fn
        self.seen_answers = []
        self.seen_decides = []

    def decide(self, req):
        v = req.view
        if req.kind == "interpret":
            tail = req.prompt.split("\nWhat stands between them now:")[-1]
            line = next((k for k in self.interprets if "says to " in tail and f'"{k}"' in tail), None)
            if line is not None:
                return MindReply(json.dumps(self.interprets[line]), "stub", {}, "stop")
            return MindReply(json.dumps(_deal_read("chat", what="nothing", quote="chat")), "stub", {}, "stop")
        if req.kind == "yesno":
            line = (v.get("read") or {}).get("line", "")
            ans = self.yesnos.get(line, "yes")
            return MindReply(json.dumps({"answer": ans}), "stub", {}, "stop")
        if req.kind == "decide":
            self.seen_decides.append(req)
            for needle, ans in self.decides.items():
                if needle in req.prompt:
                    return MindReply(json.dumps({"reason": "ok", "answer": ans}), "stub", {}, "stop")
            return MindReply(json.dumps({"reason": "ok", "answer": "yes"}), "stub", {}, "stop")
        if req.kind == "turn":
            if self.turn_fn is not None:
                out = self.turn_fn(req)
                if out is not None:
                    return MindReply(json.dumps(out), "stub", {}, "stop")
            return MindReply(json.dumps({"say_to": "nobody", "say": "", "action": "wait"}), "stub", {}, "stop")
        if req.kind == "answer":
            self.seen_answers.append(req)
            out = {}
            for needle, extra in self.answers_by_line.items():
                if f'said to you: "{needle}"' in req.prompt:
                    out = dict(extra)
                    break
            out.setdefault("says", "All right.")
            out.setdefault("next", "carry_on")
            menu = v.get("declare") or {}
            if "actions" in menu and "action" not in out:
                from asiimov.interpret import DAY, HOUR
                out.update(action="none", day=DAY[0], hour=HOUR[0], where=menu["where"][0])
            if "settle" in menu and "settle" not in out:
                out["settle"] = "no"
            return MindReply(json.dumps(out), "stub", {}, "stop")
        return super().decide(req)


def _core_v2_world(tmp_path: pathlib.Path, mind, seed=1, agents=15, possess=None, legacy_goods=False):
    stakes = {"goods_work": False, "goods_wear": False, "goods_split": False, "goods_side": False} if legacy_goods else {}
    world = persist.start(str(tmp_path), seed, agents, mind, "id", {}, days=4,
                          **core_v2_stakes(talk_declare=True, **stakes))
    sim = world.sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []
    me = (max((a for a in sim.state["agents"] if not a["asleep"] and a["inv"]["food"] >= 3),
              key=lambda a: (a["inv"]["coin"], a["inv"]["food"]))
          if possess is None else sim.state["agents"][possess])
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    return world, sim, check, me


def _meet(sim: Sim, check: Checker, me: dict, other: dict):
    for _ in range(40):
        if sim._near(me, other) and not other["asleep"]:
            return
        if other["place"] is not None and (me["route"] is None or me["route"]["to"] != other["place"]):
            assert check.step([{"kind": "act", "action": "go_to", "place": other["place"]}]) == []
        else:
            assert check.step() == []
    raise AssertionError(f"never met {other['name']}")


def _clock_v2_world(tmp_path: pathlib.Path, mind, seed=5, agents=25, legacy_goods=False):
    """Core v2 world with fast clock living triggers (like tests/test_living.played) for turn handover checks."""
    stakes = {"goods_work": False, "goods_wear": False, "goods_split": False, "goods_side": False} if legacy_goods else {}
    world = persist.start(
        str(tmp_path), seed, agents, mind, "id", {}, days=4,
        **world_options({**CORE_V2, **stakes, "living_triggers": "clock", "living_feel": False}),
    )
    sim = world.sim
    sim.state["stakes"]["living"].update({"beat": 1, "turn_gap": 0, "max_turns": 999})
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []
    me = max((a for a in sim.state["agents"] if not a["asleep"] and a["inv"]["food"] >= 3),
             key=lambda a: (a["inv"]["coin"], a["inv"]["food"]))
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    return world, sim, check, me


def _say(check: Checker, target: dict, text: str):
    assert check.step([{"kind": "act", "action": "say", "target": target["id"], "text": text}]) == []


# ---------------------------------------------------------------------------
# Pillar 1: living mind_turn suppresses false handover spoke when gift/settle fails
# ---------------------------------------------------------------------------

def test_living_turn_suppresses_spoke_when_give_blocked_or_valid(tmp_path):
    state = {"mode": None, "me_id": None, "me_name": None, "giver_id": None}

    def turn_fn(req):
        lf = req.view.get("life", {})
        mode, me_id, me_name = state["mode"], state["me_id"], state["me_name"]
        if mode is None or req.agent_id != state["giver_id"]:
            return None
        if "give_food" not in lf.get("offer", []) or me_name not in lf.get("say_to", []):
            return None
        if mode == "talk_guard":
            return {"say_to": me_name, "say": "Here, take some food!", "action": "give_food",
                    "target": me_name, "count": 1}
        if mode == "bad_count":
            return {"say_to": me_name, "say": "Here, take ten loaves!", "action": "give_food",
                    "target": me_name, "count": 99}
        if mode == "empty_inv":
            return {"say_to": me_name, "say": "Take this food!", "action": "give_food",
                    "target": me_name, "count": 1}
        if mode == "valid":
            return {"say_to": me_name, "say": "Here is 1 food for you.", "action": "give_food",
                    "target": me_name, "count": 1}
        return None

    mind = ScriptedMind(turn_fn=turn_fn)
    world, sim, check, me = _clock_v2_world(tmp_path, mind, seed=5, agents=25)
    me_id, me_name = me["id"], me["name"]
    state["me_id"], state["me_name"] = me_id, me_name
    giver = next(a for a in sim.state["agents"] if a["id"] != me_id and not a["asleep"]
                 and a["inv"]["food"] >= 3 and a["sleep_tick"] > sim.state["tick"] + 40
                 and str(a["id"]) not in sim.state.get("inflight", {}))
    state["giver_id"] = giver["id"]
    me["sleep_tick"] = sim.state["tick"] + 400
    giver["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    _meet(sim, check, me, giver)
    giver["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}

    def step_until_filed(actor):
        while not sim._life_out(actor):
            _meet(sim, check, me, actor)
            assert check.step() == []

    # Trigger _talk_guard ("not in talk") via a player chat line, wait past `once` while talk_guard still holds.
    _say(check, giver, "Just passing by.")
    assert me_id in sim._talk_guard(giver)
    while sim._in_exchange(giver, "once") or str(giver["id"]) in sim.state.get("inflight", {}) or sim._life_out(giver):
        assert check.step() == []
    assert me_id in sim._talk_guard(giver)

    state["mode"] = "talk_guard"
    n0 = len(sim.events)
    step_until_filed(giver)
    assert check.step() == []  # lands turn in _commit while talk_guard still holds
    state["mode"] = None
    ev0 = sim.events[n0:]
    rec0 = [e for e in ev0 if e.kind == "receipt" and e.actor == giver["id"] and e.data["action"] == "give_food"]
    assert rec0 and not rec0[0].data["ok"] and rec0[0].data["why"] == "not in talk"
    assert not [e for e in ev0 if e.kind == "spoke" and e.actor == giver["id"]]

    # Expire talk_guard and check bad count and empty inventory.
    while me_id in sim._talk_guard(giver) or sim._life_out(giver):
        assert check.step() == []

    state["mode"] = "bad_count"
    n1 = len(sim.events)
    step_until_filed(giver)
    assert check.step() == []
    state["mode"] = None
    ev1 = sim.events[n1:]
    rec1 = [e for e in ev1 if e.kind == "receipt" and e.actor == giver["id"] and e.data["action"] == "give_food"]
    assert rec1 and not rec1[0].data["ok"] and rec1[0].data["why"] == "count"
    assert not [e for e in ev1 if e.kind == "spoke" and e.actor == giver["id"]]

    # Empty inventory: give_food offered when turn filed, emptied before landing.
    while sim._life_out(giver):
        assert check.step() == []
    giver["inv"]["food"] = 2
    state["mode"] = "empty_inv"
    n2 = len(sim.events)
    step_until_filed(giver)
    assert sim._life_out(giver)
    giver["inv"]["food"] = 0
    assert check.step() == []
    state["mode"] = None
    ev2 = sim.events[n2:]
    rec2 = [e for e in ev2 if e.kind == "receipt" and e.actor == giver["id"] and e.data["action"] == "give_food"]
    assert rec2 and not rec2[0].data["ok"] and rec2[0].data["why"] == "count"
    assert not [e for e in ev2 if e.kind == "spoke" and e.actor == giver["id"]]

    # Valid gift emits both spoke and ok receipt, and transfers food on step execution.
    while sim._life_out(giver):
        assert check.step() == []
    giver["inv"]["food"] = 3
    me["needs"]["hunger"] = 0
    me_food = me["inv"]["food"]
    state["mode"] = "valid"
    n3 = len(sim.events)
    step_until_filed(giver)
    assert check.step() == []  # lands turn: emits spoke + started receipt
    state["mode"] = None
    assert check.step() == []  # executes give_food step -> transfers 1 food
    ev3 = sim.events[n3:]
    assert [e for e in ev3 if e.kind == "spoke" and e.actor == giver["id"]]
    rec3 = [e for e in ev3 if e.kind == "receipt" and e.actor == giver["id"] and e.data["action"] == "give_food"]
    assert rec3 and rec3[0].data["ok"] and me["inv"]["food"] == me_food + 1
    assert living_violations(sim) == [] and state_violations(sim) == []


def test_living_turn_suppresses_spoke_when_settle_fails_at_landing(tmp_path):
    debt_line = "Could you bring me 2 coin tomorrow?"
    mind = ScriptedMind(
        interprets={debt_line: _deal_read("proposes", by="listener", what="coin", count="2", day="tomorrow", quote=debt_line)},
    )
    world, sim, check, me = _clock_v2_world(tmp_path, mind, seed=5, agents=25, legacy_goods=True)
    me_id, me_name = me["id"], me["name"]
    debtor = next(a for a in sim.state["agents"] if a["id"] != me_id and not a["asleep"]
                  and a["inv"]["coin"] >= 5 and a["sleep_tick"] > sim.state["tick"] + 40)
    me["sleep_tick"] = sim.state["tick"] + 400
    debtor["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    _meet(sim, check, me, debtor)
    debtor["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    _say(check, debtor, debt_line)
    if not sim._owes(debtor, me_id):
        assert check.step() == []
    assert sim._owes(debtor, me_id)

    state = {"active": False}

    def settle_turn(req):
        lf = req.view.get("life", {})
        if not state["active"] or req.agent_id != debtor["id"]:
            return None
        if "settle" not in lf.get("offer", []) or me_name not in lf.get("say_to", []):
            return None
        return {"say_to": me_name, "say": "Here is the 2 coin I owe you.", "action": "settle", "target": me_name}

    mind.turn_fn = settle_turn
    while sim._in_exchange(debtor, "once") or str(debtor["id"]) in sim.state.get("inflight", {}) or sim._life_out(debtor):
        assert check.step() == []

    # Empty debtor's coin right before landing -> nothing to give -> receipt ok=False, 0 spoke.
    orig_coin = debtor["inv"]["coin"]
    state["active"] = True
    n0 = len(sim.events)
    while not sim._life_out(debtor):
        _meet(sim, check, me, debtor)
        assert check.step() == []
    debtor["inv"]["coin"] = 0
    assert check.step() == []
    state["active"] = False
    ev0 = sim.events[n0:]
    rec0 = [e for e in ev0 if e.kind == "receipt" and e.actor == debtor["id"] and e.data["action"] == "settle"]
    assert rec0 and not rec0[0].data["ok"] and rec0[0].data["why"] == "nothing to give"
    assert not [e for e in ev0 if e.kind == "spoke" and e.actor == debtor["id"]]

    # Restore coin -> valid settle emits both spoke and kept/settled receipt.
    while sim._life_out(debtor):
        assert check.step() == []
    debtor["inv"]["coin"] = orig_coin
    state["active"] = True
    n1 = len(sim.events)
    while not sim._life_out(debtor):
        _meet(sim, check, me, debtor)
        assert check.step() == []
    assert check.step() == []
    state["active"] = False
    ev1 = sim.events[n1:]
    assert [e for e in ev1 if e.kind == "spoke" and e.actor == debtor["id"]]
    rec1 = [e for e in ev1 if e.kind == "receipt" and e.actor == debtor["id"] and e.data["action"] == "settle"]
    assert rec1 and rec1[0].data["ok"] and rec1[0].data["why"] == "settled"
    assert [e for e in ev1 if e.kind == "kept" and e.actor == debtor["id"]]
    assert living_violations(sim) == [] and state_violations(sim) == []


# ---------------------------------------------------------------------------
# Pillar 2: relative "Day N" anchoring
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,day_now,want", [
    ("by noon on Day 1", 1, "today"),
    ("by noon on Day 2", 1, "tomorrow"),
    ("on Day 3 at dusk", 1, "day after tomorrow"),
    ("on Day 4", 1, None),
    ("on Day 1", 2, None),
    ("on Day 2", None, None),
    ("on Day 2 or Day 3", 1, None),
    ("tomorrow or Day 3", 1, None),
    ("next week on Day 2", 1, None),
    ("Day 3, the day after tomorrow", 1, "day after tomorrow"),
])
def test_named_day_rel_matrix(text, day_now, want):
    assert named_day_rel(text, day_now) == want


def test_day_n_relative_anchoring_end_to_end_and_far_day_unheld(tmp_path):
    day2_line = "I promise to pay you 3 coin by noon on Day 2 as thanks."
    day5_line = "I promise to pay you 3 coin by noon on Day 5 as thanks."
    mind = ScriptedMind(
        interprets={
            day2_line: _deal_read("promises", by="speaker", what="coin", count="3", day="another day", hour="12", quote=day2_line),
            day5_line: _deal_read("promises", by="speaker", what="coin", count="3", day="another day", hour="12", quote=day5_line),
        },
        yesnos={"Yes, by noon tomorrow.": "yes"},
    )
    world, sim, check, me = _core_v2_world(tmp_path, mind, seed=1, agents=15)
    other = next(a for a in sim.state["agents"] if a["id"] != me["id"] and not a["asleep"])
    _meet(sim, check, me, other)

    # On Day 1, Day 2 narrows to tomorrow 12:00 without unsaid day and opens sayback -> confirm -> contract.
    p = interpret_prompt(me["name"], other["name"], day2_line, [], [], "Day 1, 10:00",
                         ["the market", f"{me['name']}'s home", f"{other['name']}'s home", "not said", "not on the list"],
                         10, deals=True)
    assert "Never work the day out from the clock." in p
    assert 'A numbered day counts from the current day in "It is Day D"' in p

    n0 = len(sim.events)
    _say(check, other, day2_line)
    assert check.step() == []  # sayback ask
    ask_sb = next(e for e in sim.events[n0:] if e.kind == "ask" and e.data["action"] == "sayback")
    assert ask_sb.data["clause"]["tw"] == "hour"
    assert ask_sb.data["clause"]["at"] // TICKS_PER_DAY == 1
    assert ask_sb.data["clause"]["at"] % TICKS_PER_DAY == 12 * 6
    _say(check, other, "Yes, by noon tomorrow.")
    con = next(e for e in sim.events[n0:] if e.kind == "contract")
    assert "unsaid" not in con.data
    assert not promise_violations(sim.events)

    # On Day 1, Day 5 stays another day -> unheld="day" -> grounded slot warning in answer prompt.
    _meet(sim, check, me, other)
    n1 = len(sim.events)
    mind.seen_answers.clear()
    _say(check, other, day5_line)
    assert check.step() == []
    unh = next(e for e in sim.events[n1:] if e.kind == "unheld")
    assert unh.data["why"] == "day"
    assert UNHELD_ANSWER["day"].strip() in mind.seen_answers[-1].prompt
    assert not promise_violations(sim.events)


# ---------------------------------------------------------------------------
# Pillar 3: price inquiries never fabricate stall-price offers
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("line,want", [
    ("Would you sell me food? What's your price?", True),
    ("What is the price of wood?", True),
    ("How much for 2 wood?", True),
    ("How much do you charge for a tool?", True),
    ("How much?", True),
    ("Name your price for food.", True),
    ("whats your price", True),
    ("How much would you pay for 2 wood?", True),
    ("What would you give me for my wood?", True),
    ("How much will you pay?", True),
    ("How much would you offer for my tools?", True),
    ("Can I buy some food?", False),
    ("Can I buy one tool?", False),
    ("I'll give you 5 coin for 1 food.", False),
    ("I'll sell you 2 wood.", False),
])
def test_price_inquiry_regex_matrix(line, want):
    assert price_inquiry(line) is want


def test_price_inquiry_routes_as_plain_talk_while_real_buys_execute(tmp_path):
    inq_line = "Would you sell me food? What's your price?"
    buy_food_line = "Can I buy some food?"
    buy_tool_line = "Can I buy one tool?"
    mind = ScriptedMind(
        interprets={
            inq_line: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=inq_line),
            buy_food_line: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=buy_food_line),
            buy_tool_line: _deal_read("offers_buy", by="listener", what="tools", count="1", price=NO_PLACE, quote=buy_tool_line),
        },
        yesnos={"No thanks.": "no"},
    )
    world, sim, check, me = _core_v2_world(tmp_path, mind, seed=1, agents=15, legacy_goods=True)
    explicit_price = 4 if sim._price() != 4 else 6
    explicit_line = f"How much for food? I'll offer {explicit_price} coin for 1 food."
    mind.interprets[explicit_line] = _deal_read(
        "offers_buy", by="listener", what="food", count="1", price=str(explicit_price), quote=explicit_line,
    )
    crafter = next(a for a in sim.state["agents"] if a["id"] != me["id"] and a["role"] == "crafter"
                   and not a["asleep"] and a["inv"]["food"] >= 3 and a["inv"]["tools"] >= 1)
    _meet(sim, check, me, crafter)

    # 1) Price inquiry with price="not said" -> plain talk, no mind_decide, no offering 6 coin.
    n0 = len(sim.events)
    mind.seen_decides.clear()
    mind.seen_answers.clear()
    _say(check, crafter, inq_line)
    assert not any(e.kind in ("mind_decide", "unheld", "ask") for e in sim.events[n0:])
    assert not mind.seen_decides
    assert check.step() == []
    ans = mind.seen_answers[-1]
    assert "plain" in ans.view.get("typed", {})
    assert NOTHING_CHANGES in ans.prompt
    assert "offering" not in ans.prompt and "asks" not in ans.view.get("typed", {})
    assert not typed_violations(sim) and not acts_violations(sim.events)

    # 2) Explicit price (!= stall price) alongside "How much...?" -> real deal_quote offer.
    _meet(sim, check, me, crafter)
    n1 = len(sim.events)
    mind.seen_answers.clear()
    _say(check, crafter, explicit_line)
    assert any(e.kind == "mind_decide" and e.data.get("act", {}).get("price") == str(explicit_price)
               for e in sim.events[n1:])
    assert check.step() == []
    assert f"is offering {explicit_price} coin for 1 of your food" in mind.seen_answers[-1].prompt
    assert any(q["action"] == DEAL_QUOTE for q in sim.state["player"].get("asks", []))
    _say(check, crafter, "No thanks.")

    # 3) Genuine "Can I buy some food?" (price=not said) -> clear stall-price phrasing.
    _meet(sim, check, me, crafter)
    n2 = len(sim.events)
    mind.seen_answers.clear()
    _say(check, crafter, buy_food_line)
    assert check.step() == []
    assert f"is asking to buy 1 of your food (at the stall's price of {sim._price()} coin)" in mind.seen_answers[-1].prompt
    assert any(q["action"] == SELL_TO for q in sim.state["player"].get("asks", []))
    _say(check, crafter, "No thanks.")

    # 4) Genuine "Can I buy one tool?" (price=not said) -> clear stall-price dialogue deal phrasing.
    _meet(sim, check, me, crafter)
    mind.seen_answers.clear()
    _say(check, crafter, buy_tool_line)
    assert check.step() == []
    assert f"is asking to buy 1 of your tools (at the stall's price of {sim._good_price('tools')} coin)" in mind.seen_answers[-1].prompt
    _say(check, crafter, "No thanks.")

    assert not typed_violations(sim) and not acts_violations(sim.events)


# ---------------------------------------------------------------------------
# Pillar 4 & 5: complete UNHELD_ANSWER coverage, bring=unheld, view[asks], replay/persist
# ---------------------------------------------------------------------------

def test_unheld_answer_covers_all_tw_why_keys_and_bring_unheld_and_busy(tmp_path):
    expected_keys = {k for k, v in TW_WHY.items()} - {"released"}
    assert expected_keys <= set(UNHELD_ANSWER)
    for k in expected_keys:
        assert UNHELD_ANSWER[k].strip()

    # End-to-end unheld="busy" (standing ask already active) & bring="unheld" ("bring 99 wood")
    busy_line = "I'll buy 2 wood for 4 coin."
    promise_busy = "I promise to bring you 2 coin tomorrow."
    bring_huge = "Bring me 20 food tomorrow."
    mind = ScriptedMind(
        interprets={
            busy_line: _deal_read("offers_buy", by="listener", what="wood", count="2", price="4", quote=busy_line),
            promise_busy: _deal_read("promises", by="speaker", what="coin", count="2", day="tomorrow", quote=promise_busy),
            bring_huge: _deal_read("proposes", by="listener", what="food", count="20", day="tomorrow", quote=bring_huge),
        },
        yesnos={"No thanks.": "no", promise_busy: "neither"},
    )
    world, sim, check, me = _core_v2_world(tmp_path, mind, seed=1, agents=15)
    crafter = next(a for a in sim.state["agents"] if a["id"] != me["id"] and a["role"] == "crafter"
                   and not a["asleep"] and a["inv"]["wood"] >= 2)
    _meet(sim, check, me, crafter)

    # First bring="unheld" (count=20 > max_food)
    mind.seen_answers.clear()
    _say(check, crafter, bring_huge)
    assert check.step() == []
    assert BRING_UNHELD in mind.seen_answers[-1].prompt
    assert NOTHING_CHANGES in mind.seen_answers[-1].prompt

    # Now open deal_quote, then trigger unheld="busy" by speaking another deal while quote stands.
    crafter["inv"]["wood"] = max(crafter["inv"]["wood"], 6)
    me["inv"]["coin"] = max(me["inv"]["coin"], 20)
    _meet(sim, check, me, crafter)
    _say(check, crafter, busy_line)
    assert check.step() == []
    # View[asks] includes gives, gets on deal_quote
    view = inhabitant.view(sim, me["id"])
    dq_view = next(q for q in view["asks"] if q["action"] == DEAL_QUOTE)
    assert dq_view["gives"] == {"coin": 4} and dq_view["gets"] == {"wood": 2}

    # Check sell_to also exposes price and paid when present.
    sim.state["player"]["asks"].append({"asker": crafter["id"], "action": SELL_TO, "event": sim.events[-1].id,
                                        "src": sim.events[-1].id, "until": sim.state["tick"] + 6,
                                        "line": 0, "price": 5, "paid": 2})
    view2 = inhabitant.view(sim, me["id"])
    st_view = next(q for q in view2["asks"] if q["action"] == SELL_TO)
    assert st_view["price"] == 5 and st_view["paid"] == 2
    sim.state["player"]["asks"].pop()

    # Speak a promise while quote is still pending -> unheld="busy" on deal line.
    mind.seen_answers.clear()
    _say(check, crafter, promise_busy)
    assert check.step() == []
    assert any(e.kind == "unheld" and e.data.get("why") == "busy" for e in sim.events)
    assert UNHELD_ANSWER["busy"].strip() in mind.seen_answers[-1].prompt
    assert not typed_violations(sim)


def test_engine_147_replay_and_persist_resume_byte_identical(tmp_path):
    p_full = tmp_path / "full"
    p_res = tmp_path / "resumed"
    day2_line = "I promise to pay you 3 coin by noon on Day 2 as thanks."
    inq_line = "Would you sell me food? What's your price?"

    def make_mind(dies_at=None):
        class ControlledMind(ScriptedMind):
            def decide(self, req):
                if dies_at is not None and req.tick >= dies_at:
                    raise RuntimeError("boom")
                return super().decide(req)

        return ControlledMind(
            interprets={
                day2_line: _deal_read("promises", by="speaker", what="coin", count="3",
                                      day="another day", hour="12", quote=day2_line),
                inq_line: _deal_read("offers_buy", by="listener", what="food", count="1",
                                     price=NO_PLACE, quote=inq_line),
            },
        )

    # Probe an awake colocated pair at tick >= 48 so the scheduled player acts land cleanly.
    w_probe = persist.start(str(tmp_path / "probe"), 1, 15, make_mind(), "id", {}, days=2, **core_v2_stakes(talk_declare=True))
    probe = w_probe.sim
    probe.run_until(48)
    pair = None
    for _ in range(30):
        t = probe.state["tick"]
        for a in probe.state["agents"]:
            if a["asleep"] or a["place"] is None or a["sleep_tick"] <= t + 12:
                continue
            b = next((o for o in probe.state["agents"] if o["id"] != a["id"] and not o["asleep"]
                      and o["place"] == a["place"] and o["sleep_tick"] > t + 12), None)
            if b is not None:
                pair = (t, a["id"], b["id"])
                break
        if pair is not None:
            break
        probe.step()
    assert pair is not None
    t0, me_id, other_id = pair
    schedule = {
        t0: [{"kind": "possess", "agent": me_id}],
        t0 + 1: [{"kind": "act", "action": "say", "target": other_id, "text": day2_line}],
        t0 + 4: [{"kind": "act", "action": "say", "target": other_id, "text": inq_line}],
    }

    w1 = persist.start(str(p_full), 1, 15, make_mind(), "id", schedule, days=2, **core_v2_stakes(talk_declare=True))
    w1.advance(t0 + 10)
    w1.finish()

    # Verify both Engine 147 paths ran and replay is bit-exact.
    assert any(e.kind == "ask" and e.data["action"] == "sayback"
               and e.data["clause"]["at"] == TICKS_PER_DAY + 12 * 6 for e in w1.sim.events)
    assert not any(e.kind == "mind_decide" and e.tick == t0 + 4 for e in w1.sim.events)
    r = replay(w1.sim.events)
    assert r.state_hash() == w1.sim.state_hash()

    # Crash at t0 + 4 during persist.start, then resume -> byte-identical events.jsonl and state_hash.
    w_crash = persist.start(str(p_res), 1, 15, make_mind(dies_at=t0 + 4), "id", schedule, days=2,
                            **core_v2_stakes(talk_declare=True))
    with pytest.raises(RuntimeError, match="boom"):
        w_crash.advance(t0 + 10)
    w2 = persist.resume(str(p_res), make_mind(), days=2)
    w2.advance(t0 + 10)
    w2.finish()
    assert (p_full / "events.jsonl").read_bytes() == (p_res / "events.jsonl").read_bytes()
    assert w2.sim.state_hash() == w1.sim.state_hash()
