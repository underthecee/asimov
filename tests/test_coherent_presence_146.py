"""Regression tests for Engine 146: coherent presence, trade counter-offers, and declared debt settlement."""
import json
import pathlib
from collections import defaultdict

import pytest

from asiimov import live, persist
from asiimov.interpret import INTERPRET_LINE, NO_PLACE, interpret_prompt
from asiimov.invariants import Checker, declared_violations, typed_violations
from asiimov.minds import MindReply, StubMind
from asiimov.replay import replay
from asiimov.sim import ASK_WAIT_TICKS, ENGINE_VERSION, LISTEN_TICKS, TICKS_PER_DAY, Sim, offer_choice
from asiimov.sim_talk import DEAL_QUOTE, SELL_TO
from asiimov.sim_twoway import UNHELD_ANSWER
from asiimov.sim_typed import NOTHING_CHANGES


def _deal_read(act, by="speaker", what="food", count="1", price=NO_PLACE,
               back_what=NO_PLACE, back_count=NO_PLACE, quote="ok"):
    return {
        "quote": quote,
        "act": act,
        "by": by,
        "what": what,
        "count": count,
        "where": NO_PLACE,
        "day": "not said",
        "hour": "not said",
        "answer": "none",
        "sure": "clear",
        "price": price,
        "back_what": back_what,
        "back_count": back_count,
    }


def _chat_read(quote, act="chat"):
    return _deal_read(act, by="speaker", what="nothing", count="1", quote=quote)


class ScriptedMind(StubMind):
    """Deterministic StubMind keyed purely by request kind and prompt text."""

    def __init__(self, *, interprets=None, yesnos=None, decides=None, answers_by_line=None, next_ans="carry_on"):
        super().__init__()
        self.interprets = dict(interprets or {})
        self.yesnos = dict(yesnos or {})
        self.decides = dict(decides or {})
        self.answers_by_line = dict(answers_by_line or {})
        self.next_ans = next_ans
        self.seen_answers = []
        self.seen_interprets = []

    def decide(self, req):
        v = req.view
        if req.kind == "interpret":
            self.seen_interprets.append(req)
            tail = req.prompt.split("\nWhat stands between them now:")[-1]
            line = next((k for k in self.interprets if "says to " in tail and f'"{k}"' in tail), None)
            if line is not None:
                return MindReply(json.dumps(self.interprets[line]), "stub", {}, "stop")
            return MindReply(json.dumps(_chat_read("chat")), "stub", {}, "stop")
        if req.kind == "yesno":
            line = (v.get("read") or {}).get("line", "")
            ans = self.yesnos.get(line, "yes")
            return MindReply(json.dumps({"answer": ans}), "stub", {}, "stop")
        if req.kind == "decide":
            for needle, ans in self.decides.items():
                if needle in req.prompt:
                    return MindReply(json.dumps({"reason": "ok", "answer": ans}), "stub", {}, "stop")
            return MindReply(json.dumps({"reason": "ok", "answer": "yes"}), "stub", {}, "stop")
        if req.kind == "turn":
            return MindReply(json.dumps({"say_to": "nobody", "say": "", "action": "wait"}), "stub", {}, "stop")
        if req.kind == "answer":
            self.seen_answers.append(req)
            out = {}
            for needle, extra in self.answers_by_line.items():
                if f'said to you: "{needle}"' in req.prompt:
                    out = dict(extra)
                    break
            out.setdefault("says", "All right.")
            out.setdefault("next", self.next_ans)
            menu = v.get("declare") or {}
            if "actions" in menu and "action" not in out:
                from asiimov.interpret import DAY, HOUR
                out.update(action="none", day=DAY[0], hour=HOUR[0], where=menu["where"][0])
            if "settle" in menu and "settle" not in out:
                out["settle"] = "no"
            return MindReply(json.dumps(out), "stub", {}, "stop")
        return super().decide(req)


LEGACY_GOODS = {"goods_work": False, "goods_wear": False, "goods_split": False, "goods_side": False}


def _core_v2_sim(tmp_path: pathlib.Path, mind, seed=1, agents=15, possess=None):
    world = persist.start(str(tmp_path), seed, agents, mind, "id", {}, days=4,
                          **live.core_v2_stakes(talk_declare=True, **LEGACY_GOODS))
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


def _say(check: Checker, target: dict, text: str):
    assert check.step([{"kind": "act", "action": "say", "target": target["id"], "text": text}]) == []


# ---------------------------------------------------------------------------
# Pillar 1: standing-ask body holds, road halts, stay preemption & context
# ---------------------------------------------------------------------------

def test_standing_ask_holds_across_schedule_and_bedtime(tmp_path):
    buy_line = "Sell me one tool for 4 coin."
    ask_food = "Can I buy one food?"
    mind = ScriptedMind(
        interprets={
            buy_line: _deal_read("offers_buy", by="listener", what="tools", count="1", price="4", quote=buy_line),
            ask_food: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=ask_food),
        },
        yesnos={"No thanks.": "no"},
    )
    world, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=15, possess=None)
    crafter = next(a for a in sim.state["agents"]
                   if a["role"] == "crafter" and a["id"] != me["id"] and not a["asleep"] and a["inv"]["food"] >= 3)
    _meet(sim, check, me, crafter)
    _say(check, crafter, buy_line)
    assert check.step() == []  # quote ask opens
    assert any(q["asker"] == crafter["id"] and q["action"] == DEAL_QUOTE for q in sim.state["player"].get("asks", []))
    for _ in range(ASK_WAIT_TICKS - 1):
        assert check.step() == []
        if sim.state["player"].get("asks"):
            assert sim._near(me, crafter)
    assert check.step() == []  # ask expires at tick == until
    assert not sim.state["player"].get("asks")

    # Advance near a surplus-holding villager's natural bedtime and open sell_to ask.
    seller = max((a for a in sim.state["agents"] if a["id"] != me["id"] and not a["asleep"]),
                 key=lambda a: a["inv"]["food"])
    if seller["inv"]["food"] <= 1 and me["inv"]["food"] >= 3:
        _meet(sim, check, me, seller)
        assert check.step([{"kind": "act", "action": "give_food", "target": seller["id"]}]) == []
        assert check.step([{"kind": "act", "action": "give_food", "target": seller["id"]}]) == []
    while seller["sleep_tick"] - sim.state["tick"] > 2:
        if not seller["asleep"] and not sim._near(me, seller) and seller["place"] is not None:
            _meet(sim, check, me, seller)
        else:
            assert check.step() == []
    _meet(sim, check, me, seller)
    assert seller["inv"]["food"] > 1
    _say(check, seller, ask_food)
    assert check.step() == []  # sell_to ask stands
    assert any(q["asker"] == seller["id"] and q["action"] == SELL_TO for q in sim.state["player"].get("asks", []))
    while sim.state["tick"] < seller["sleep_tick"]:
        assert check.step() == []
    assert check.step() == []
    assert sim.state["tick"] >= seller["sleep_tick"]
    assert not seller["asleep"]
    assert sim._awaits_reply(seller)
    assert check.step([{"kind": "act", "action": "decline", "target": seller["id"]}]) == []
    for _ in range(5):
        if seller["asleep"] or seller["route"] is not None:
            break
        assert check.step() == []
    assert seller["asleep"] or seller["route"] is not None
    world.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_standing_ask_holds_trade_and_sayback_at_bedtime(tmp_path):
    promise_line = "I will bring you 2 coin tomorrow at 9am."
    mind = ScriptedMind(
        interprets={promise_line: {
            "quote": promise_line, "act": "promises", "by": "speaker", "what": "coin",
            "count": "2", "where": NO_PLACE, "day": "tomorrow", "hour": "9", "answer": "none", "sure": "clear",
            "price": NO_PLACE, "back_what": NO_PLACE, "back_count": NO_PLACE,
        }},
    )
    _, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=12, possess=None)
    t = next(a for a in sim.state["agents"] if a["id"] != me["id"] and not a["asleep"])
    while sim.state["tick"] < t["sleep_tick"] - 2:
        if not t["asleep"] and not sim._near(me, t) and t["place"] is not None:
            _meet(sim, check, me, t)
        else:
            assert check.step() == []
    _meet(sim, check, me, t)
    _say(check, t, promise_line)
    assert any(q["asker"] == t["id"] and q["action"] == "sayback" for q in sim.state["player"].get("asks", []))
    while sim.state["tick"] < t["sleep_tick"]:
        assert check.step() == []
    assert check.step() == []
    assert sim.state["tick"] >= t["sleep_tick"]
    assert not t["asleep"] and sim._awaits_reply(t)
    _say(check, t, "Yes, I mean 2 coin.")
    for _ in range(5):
        if t["asleep"] or t["route"] is not None:
            break
        assert check.step() == []
    assert t["asleep"] or t["route"] is not None

    # Verify _hold_ask (trade) also satisfies _awaits_reply and holds bedtime.
    t2 = next(a for a in sim.state["agents"] if a["id"] not in (me["id"], t["id"]) and not a["asleep"])
    _meet(sim, check, me, t2)
    t2["sleep_tick"] = sim.state["tick"] + 1
    eid = sim._emit("mind_deliberate", "mind", t2["id"], {"kind": "deliberate"}, [])
    sim._hold_ask(t2, me, "trade", eid)
    assert sim._awaits_reply(t2)
    sim.step()
    assert not t2["asleep"]


def test_road_halt_extends_to_ask_wait_ticks_for_quote_deal_quote_hold_ask_and_sayback(tmp_path):
    promise_line = "I will bring you 2 coin tomorrow at 9am."
    mind = ScriptedMind(
        interprets={promise_line: {
            "quote": promise_line, "act": "promises", "by": "speaker", "what": "coin",
            "count": "2", "where": NO_PLACE, "day": "tomorrow", "hour": "9", "answer": "none", "sure": "clear",
            "price": NO_PLACE, "back_what": NO_PLACE, "back_count": NO_PLACE,
        }},
    )
    world = persist.start(str(tmp_path), 1, 15, mind, "id", {}, days=4,
                          **live.core_v2_stakes(talk_declare=True))
    sim = world.sim
    check = Checker(sim)
    # Possess agent 14 and intercept trader (id=2) on open road tile [-20, -20] at tick 34 (depart=33, arrive=35).
    assert check.step([{"kind": "possess", "agent": 14}]) == []
    while sim.state["tick"] < 34:
        assert check.step() == []
    me = sim.state["agents"][14]
    t = sim.state["agents"][2]
    assert t["place"] is None and t["route"] is not None and t["route"]["arrive"] > sim.state["tick"]

    # Walk into reach of the passing trader and speak on the same tick (f=0, f=1): sayback extends road halt.
    assert check.step([
        {"kind": "act", "action": "walk", "to": [-20, -20], "f": 0},
        {"kind": "act", "action": "say", "target": t["id"], "text": promise_line, "f": 1},
    ]) == []
    assert t["route"] is not None and sim._halted(t)
    assert t["route"]["depart"] == (sim.state["tick"] - 1) + ASK_WAIT_TICKS - 1
    q_sb = next(q for q in sim.state["player"]["asks"] if q["asker"] == t["id"])
    assert q_sb["action"] == "sayback"
    sim._settle_ask(q_sb, None)

    # _hold_ask, _quote, and _deal_quote each extend a short halt from +1 to +(ASK_WAIT_TICKS - 1).
    t["occasion"] = {"event": 0, "who": me["id"]}
    t["route"]["depart"] = sim.state["tick"] + 1
    sim._hold_ask(t, me, "trade", 0)
    assert t["route"]["depart"] == sim.state["tick"] + ASK_WAIT_TICKS - 1
    sim._settle_ask(sim.state["player"]["asks"][0], 0)
    t["route"]["depart"] = sim.state["tick"] + 1
    sim._quote(t, t["occasion"], 0, {"price": 6})
    assert t["route"]["depart"] == sim.state["tick"] + ASK_WAIT_TICKS - 1
    sim._settle_ask(sim.state["player"]["asks"][0], 0)
    t["route"]["depart"] = sim.state["tick"] + 1
    sim._deal_quote(t, t["occasion"], 0, {"gives": {"tools": 1}, "gets": {"coin": 4}})
    assert t["route"]["depart"] == sim.state["tick"] + ASK_WAIT_TICKS - 1
    sim._settle_ask(sim.state["player"]["asks"][0], 0)
    assert sim._halted(t)


def test_stay_preemption_guards_and_movement_context_and_living_turns(tmp_path):
    mind = ScriptedMind(next_ans="carry_on")
    _, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=12, possess=None)
    t = next(a for a in sim.state["agents"] if a["id"] != me["id"] and not a["asleep"])
    _meet(sim, check, me, t)

    # DISCRETIONARY override (e.g., sick stay home) stays untouched on both carry_on and stay (harness check as in test_say.py).
    eid = sim._emit("intent_set", "rule", t["id"], {"goal": "rest", "steps": [], "dropped": 0}, [])
    for nxt in ("carry_on", "stay"):
        mind.next_ans = nxt
        t["override"] = {"do": "home", "target": None, "event": eid, "left": 20}
        sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": "How are you today?"}])
        sim.step()
        assert t["override"]["do"] == "home" and t["override"]["event"] == eid

    # Check _movement_context across all branches (100% pure, emits no events).
    n_before = len(sim.events)
    assert sim._movement_context(t, t) == ""
    t["override"] = {"do": "shop", "target": None, "good": "tools", "event": eid, "left": 10}
    ctx_routine = sim._movement_context(t, me)
    if sim._place(t, "shop") != sim._dest(t):
        assert "picking stay cannot pause it" in ctx_routine

    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": eid, "left": 10, "talk": True}
    next_h = ((sim.state["tick"] + 1) % TICKS_PER_DAY) * 10 // 60
    away = "woods" if t["place"] != "woods" else "field"
    t["plan"] = [{"start_h": next_h, "end_h": next_h + 1, "activity": "explore" if away == "woods" else "work"}]
    orig_role = t["role"]
    if away == "field":
        t["role"] = "farmer"
    ctx_sched = sim._movement_context(t, me)
    assert "picking carry_on lets you head" in ctx_sched and "picking stay keeps you here to talk" in ctx_sched
    t["role"] = orig_role

    old_sleep = t["sleep_tick"]
    t["sleep_tick"] = sim.state["tick"] + 1
    ctx_bed = sim._movement_context(t, me)
    assert "bedtime" in ctx_bed and "even if you pick stay" in ctx_bed
    t["sleep_tick"] = old_sleep
    assert len(sim.events) == n_before

    # Living turn: paused while _awaits_reply(t), and shows "Talking with <player>" when override is stay(talk=True).
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": eid, "left": 12, "talk": True}
    sim._hold_ask(t, me, "trade", eid)
    t["life"]["arrived"] = {"who": me["id"], "do": "talk", "event": eid, "tick": sim.state["tick"]}
    t["life"]["spoke_at"] = -100
    t["life"]["next_turn"] = 0
    assert sim._awaits_reply(t)
    sim._maybe_turn(t, {t["place"]: [me["id"], t["id"]]})
    assert t["id"] not in sim.pending and not sim.lives
    sim._settle_ask(sim.state["player"]["asks"][0], 0)
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": eid, "left": 12, "talk": True}
    t["life"]["arrived"] = {"who": me["id"], "do": "talk", "event": eid, "tick": sim.state["tick"]}
    t["life"]["spoke_at"] = -100
    t["life"]["next_turn"] = 0
    sim._maybe_turn(t, {t["place"]: [me["id"], t["id"]]})
    assert sim.lives and sim.lives[-1][0] == t["id"]
    assert f"Talking with {me['name']}" in sim.lives[-1][1].prompt


def test_dialogue_deal_quote_prompt_forbids_premature_transfer_claim(tmp_path):
    buy_line = "Sell me one tool for 4 coin."
    mind = ScriptedMind(
        interprets={buy_line: _deal_read("offers_buy", by="listener", what="tools", count="1", price="4", quote=buy_line)},
    )
    world, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=15, possess=None)
    crafter = next(a for a in sim.state["agents"] if a["role"] == "crafter" and a["id"] != me["id"] and not a["asleep"])
    _meet(sim, check, me, crafter)
    _say(check, crafter, buy_line)
    assert check.step() == []
    ans_req = mind.seen_answers[-1]
    assert "accept these terms and offer them to" in ans_req.prompt
    assert "Nothing changes hands until" in ans_req.prompt
    assert "The trade happens now" not in ans_req.prompt
    keyed = offer_choice("yes", None, "Talen", {"coin": 6}, {"food": 1}, 0, 0)
    assert "The trade happens now: you hand them 1 food and they hand you 6 coin." in keyed


# ---------------------------------------------------------------------------
# Pillar 2: counter-offers (yesno == "neither") on standing trade/quote asks
# ---------------------------------------------------------------------------

def test_counter_offer_on_sell_to_and_deal_quote_and_persist_crash_resume(tmp_path):
    buy_food = "Can I buy 1 food?"
    counter_tool = "Instead sell me 1 tools for 3 coin."
    counter_buy_food = "Actually just sell me 1 food."
    tapped_buy = "Take 1 food and sell me 1 tools for 4 coin."

    def make_mind():
        return ScriptedMind(
            interprets={
                buy_food: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=buy_food),
                counter_tool: _deal_read("offers_buy", by="listener", what="tools", count="1", price="3", quote=counter_tool),
                counter_buy_food: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=counter_buy_food),
                tapped_buy: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=tapped_buy),
            },
            yesnos={
                counter_tool: "neither",
                counter_buy_food: "neither",
                tapped_buy: "neither",
                "Yes, deal!": "yes",
            },
        )

    dir_full = tmp_path / "full"
    dir_crash = tmp_path / "crash"
    mind = make_mind()
    schedule = defaultdict(list)

    world = persist.start(str(tmp_path / "run"), 1, 15, mind, "id", {}, days=4,
                          **live.core_v2_stakes(talk_declare=True, **LEGACY_GOODS))
    sim = world.sim
    check = Checker(sim)

    def do_step(acts=()):
        if acts:
            schedule[sim.state["tick"]].extend(acts)
        assert check.step(acts) == []

    while sim.state["tick"] < 48:
        do_step()
    me = max((a for a in sim.state["agents"] if not a["asleep"] and a["inv"]["food"] >= 3),
             key=lambda a: (a["inv"]["coin"], a["inv"]["food"]))
    crafter = next(a for a in sim.state["agents"]
                   if a["role"] == "crafter" and a["id"] != me["id"] and not a["asleep"]
                   and a["inv"]["food"] >= 2 and a["inv"]["tools"] >= 1)
    do_step([{"kind": "possess", "agent": me["id"]}])
    # Meet crafter legally and record exact schedule ticks.
    for _ in range(40):
        if sim._near(me, crafter) and not crafter["asleep"]:
            break
        if crafter["place"] is not None and (me["route"] is None or me["route"]["to"] != crafter["place"]):
            do_step([{"kind": "act", "action": "go_to", "place": crafter["place"]}])
        else:
            do_step()

    # 1. Open sell_to ask, then counter with offers_buy tools@3 (dialogue_deal).
    do_step([{"kind": "act", "action": "say", "target": crafter["id"], "text": buy_food}])
    do_step()
    first_ask = next(q for q in sim.state["player"]["asks"] if q["asker"] == crafter["id"])
    assert first_ask["action"] == SELL_TO

    n0 = len(sim.events)
    counter_tick = sim.state["tick"]
    do_step([{"kind": "act", "action": "say", "target": crafter["id"], "text": counter_tool}])
    do_step()
    superseded = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data.get("action") == SELL_TO]
    assert len(superseded) == 1 and not superseded[0].data["ok"]
    cur_ask = next(q for q in sim.state["player"]["asks"] if q["asker"] == crafter["id"])
    assert cur_ask["action"] == DEAL_QUOTE and cur_ask["gives"] == {"coin": 3} and cur_ask["gets"] == {"tools": 1}
    interp_ev = next(e for e in sim.events[n0:] if e.kind == "mind_interpret" and e.data.get("attempt") == INTERPRET_LINE)
    assert interp_ev.data["read"]["act"] == "offers_buy"
    # Verify "Earlier between them:" on the counter-offer interpret prompt does NOT duplicate counter_tool.
    counter_req = next(r for r in mind.seen_interprets if f'"{counter_tool}"' in r.prompt.split("Earlier between them:\n")[1])
    earlier_block = counter_req.prompt.split("Earlier between them:\n")[1].split("\nWhat stands between them now:")[0]
    assert counter_tool not in earlier_block

    # 2. Counter deal_quote with stall-price 1 food BUY_MOVE, verify old deal_quote superseded and sell_to opens.
    do_step([{"kind": "act", "action": "say", "target": crafter["id"], "text": counter_buy_food}])
    do_step()
    cur_ask2 = next(q for q in sim.state["player"]["asks"] if q["asker"] == crafter["id"])
    assert cur_ask2["action"] == SELL_TO and cur_ask2["price"] == sim._price()

    # 3. Confirm sell_to, verify sale & replay equivalence.
    do_step([{"kind": "act", "action": "say", "target": crafter["id"], "text": "Yes, deal!"}])
    do_step()
    assert any(e.kind == "deal" and e.data.get("move") == "wants_to_buy_food" and e.data["ok"] for e in sim.events[n0:])
    assert not typed_violations(sim)
    end_tick = sim.state["tick"]
    world.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # 4. Persist crash/resume byte-identity across the counter-offer tick.
    w_full = persist.start(str(dir_full), 1, 15, make_mind(), "id", dict(schedule), days=4,
                           **live.core_v2_stakes(talk_declare=True, **LEGACY_GOODS))
    w_full.advance(end_tick)
    w_full.finish()

    w_crash = persist.start(str(dir_crash), 1, 15, make_mind(), "id", dict(schedule), days=4,
                            **live.core_v2_stakes(talk_declare=True, **LEGACY_GOODS))
    w_crash.advance(counter_tick + 1)
    w_crash.log.close()
    resumed = persist.resume(str(dir_crash), make_mind(), days=4)
    resumed.advance(end_tick)
    resumed.finish()
    assert (dir_full / "events.jsonl").read_bytes() == (dir_crash / "events.jsonl").read_bytes()
    assert w_full.sim.state_hash() == resumed.sim.state_hash()


def test_counter_offer_on_trade_ask_and_promise_while_asking(tmp_path):
    buy_food = "Can I buy 1 food?"
    counter_sell = "Buy 1 wood from me for 2 coin."
    promise_line = "I will bring you 1 food tomorrow at 9am."
    mind = ScriptedMind(
        interprets={
            buy_food: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=buy_food),
            counter_sell: _deal_read("offers_sale", by="speaker", what="wood", count="1", price="2", quote=counter_sell),
            promise_line: {
                "quote": promise_line, "act": "promises", "by": "speaker", "what": "food",
                "count": "1", "where": NO_PLACE, "day": "tomorrow", "hour": "9", "answer": "none", "sure": "clear",
                "price": NO_PLACE, "back_what": NO_PLACE, "back_count": NO_PLACE,
            },
        },
        yesnos={counter_sell: "neither", promise_line: "neither"},
    )
    _, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=15, possess=0)
    t = next(a for a in sim.state["agents"]
             if a["role"] == "crafter" and a["id"] != me["id"] and not a["asleep"]
             and a["inv"]["coin"] >= 2)
    _meet(sim, check, me, t)

    # (a) Counter-offer on standing "trade" ask supersedes "trade" and opens DEAL_QUOTE.
    aid = sim._emit("mind_deliberate", "mind", t["id"], {"kind": "deliberate"}, [])
    sim._hold_ask(t, me, "trade", aid)
    n0 = len(sim.events)
    _say(check, t, counter_sell)
    assert check.step() == []
    sup = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data.get("action") == "trade"]
    assert len(sup) == 1 and not sup[0].data["ok"]
    asks = [q for q in sim.state["player"].get("asks", []) if q["asker"] == t["id"]]
    assert len(asks) == 1 and asks[0]["action"] == DEAL_QUOTE
    assert asks[0]["gives"] == {"wood": 1} and asks[0]["gets"] == {"coin": 2}
    assert not typed_violations(sim)
    sim._settle_ask(asks[0], 0)

    # (b) Replying with a promise while sell_to ask stands emits unheld="busy" without duplicate open asks.
    if t["inv"]["food"] <= 1 and me["inv"]["food"] >= 3:
        assert check.step([{"kind": "act", "action": "give_food", "target": t["id"]}]) == []
    _say(check, t, buy_food)
    assert check.step() == []
    assert [q["action"] for q in sim.state["player"]["asks"] if q["asker"] == t["id"]] == [SELL_TO]
    n1 = len(sim.events)
    _say(check, t, promise_line)
    assert check.step() == []
    unh = next(e for e in sim.events[n1:] if e.kind == "unheld")
    assert unh.data["why"] == "busy"
    assert [q["action"] for q in sim.state["player"]["asks"] if q["asker"] == t["id"]] == [SELL_TO]
    assert not typed_violations(sim)


def test_tapped_preserved_across_yesno_neither_counter_offer(tmp_path):
    tapped_line = "Take that food and sell me 1 food."
    mind = ScriptedMind(
        interprets={tapped_line: _deal_read("offers_buy", by="listener", what="food", count="1", price=NO_PLACE, quote=tapped_line)},
        yesnos={tapped_line: "neither"},
    )
    world, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=15, possess=None)
    t = next(a for a in sim.state["agents"] if a["role"] == "farmer" and a["id"] != me["id"] and not a["asleep"])
    _meet(sim, check, me, t)
    # Emulate legal give_food chip followed by standing ask before first line (e.g., player tapped give_food then villager asked).
    assert check.step([{"kind": "act", "action": "give_food", "target": t["id"]}]) == []
    assert sim.state["player"].get("tapped", {}).get(str(t["id"]), {}).get("goods") == ["food"]
    aid = sim._emit("mind_deliberate", "mind", t["id"], {"kind": "deliberate"}, [])
    sim._hold_ask(t, me, "trade", aid)
    n0 = len(sim.events)
    _say(check, t, tapped_line)
    assert check.step() == []
    mi = next(e for e in sim.events[n0:] if e.kind == "mind_interpret" and e.data.get("attempt") == INTERPRET_LINE)
    assert mi.data.get("tapped") == ["food"]
    assert not typed_violations(sim)


def test_clarifying_neither_keeps_ask_and_non_trade_neither_stays_plain(tmp_path):
    buy_line = "Sell me one tool for 4 coin."
    clarify = "Wait, is that tool new?"
    food_hedge = "Hold on, let me think."
    mind = ScriptedMind(
        interprets={
            buy_line: _deal_read("offers_buy", by="listener", what="tools", count="1", price="4", quote=buy_line),
            clarify: _chat_read(clarify, act="chat"),
        },
        yesnos={clarify: "neither", food_hedge: "neither"},
    )
    world, sim, check, me = _core_v2_sim(tmp_path, mind, seed=1, agents=15, possess=None)
    crafter = next(a for a in sim.state["agents"] if a["role"] == "crafter" and a["id"] != me["id"] and not a["asleep"])
    _meet(sim, check, me, crafter)

    _say(check, crafter, buy_line)
    assert check.step() == []
    _say(check, crafter, clarify)
    assert check.step() == []
    assert any(q["asker"] == crafter["id"] and q["action"] == DEAL_QUOTE for q in sim.state["player"].get("asks", []))
    ans_req = mind.seen_answers[-1]
    assert NOTHING_CHANGES in ans_req.prompt
    assert "have not yet heard their answer" in ans_req.prompt
    assert not typed_violations(sim)
    sim._settle_ask(sim.state["player"]["asks"][0], 0)

    # Non-trade ask (ask_food) + yesno="neither" does NOT file interpret and uses plain_line (NOTHING_CHANGES).
    eid = sim._emit("mind_deliberate", "mind", crafter["id"], {"kind": "deliberate"}, [])
    sim._hold_ask(crafter, me, "ask_food", eid)
    n0 = len(sim.events)
    _say(check, crafter, food_hedge)
    assert check.step() == []
    assert not any(e.kind == "mind_interpret" and e.data.get("attempt") == INTERPRET_LINE for e in sim.events[n0:])
    assert NOTHING_CHANGES in mind.seen_answers[-1].prompt
    assert mind.seen_answers[-1].view["typed"]["plain"] is not None
    assert not typed_violations(sim)


# ---------------------------------------------------------------------------
# Pillar 3: declared settle & honest interpret prompts
# ---------------------------------------------------------------------------

def test_declared_settle_yes_no_short_apart_and_settle_ask(tmp_path):
    remind = "Remember the 4 coin you owe me?"
    collect = "Pay me back the 4 coin you owe me."
    mind = ScriptedMind(
        interprets={
            remind: _chat_read(remind, act="chat"),
            collect: _deal_read("asks", by="listener", what="coin", count="4", quote=collect),
        },
    )
    world, sim, check, me = _core_v2_sim(tmp_path / "main", mind, seed=1, agents=15, possess=2)
    t = next(a for a in sim.state["agents"] if a["id"] != me["id"] and a["inv"]["coin"] >= 12 and not a["asleep"])
    if t["role"] == "guard":
        t = next((a for a in sim.state["agents"]
                  if a["id"] != me["id"] and a["role"] != "guard" and a["inv"]["coin"] >= 12 and not a["asleep"]), t)
    _meet(sim, check, me, t)

    # Legally create a villager -> player 4-coin debt via offer+later (worth <= food_price so decision says yes).
    due = (sim.state["tick"] // TICKS_PER_DAY + 1) * TICKS_PER_DAY + 72
    assert check.step([{
        "kind": "act", "action": "offer", "target": t["id"],
        "give": {"food": 1}, "want": {}, "later": {"give": {}, "want": {"coin": 4}, "due": due},
    }]) == []
    assert check.step() == []  # t answers yes, opening 4-coin debt to me
    assert sim._owes(t, me["id"])

    # 1. Plain reminder with settle="no" moves nothing and leaves debt open.
    coin_me = me["inv"]["coin"]
    mind.answers_by_line[remind] = {"settle": "no", "says": "Not right now."}
    n_no = len(sim.events)
    _say(check, t, remind)
    assert check.step() == []
    req = mind.seen_answers[-1]
    assert req.view["declare"] == {"settle": "4 coin"}
    assert "hands over the 4 coin you owe them right now" in req.prompt
    assert NOTHING_CHANGES not in req.prompt
    assert not any(e.kind == "declared" for e in sim.events[n_no:])
    assert not any(e.kind == "receipt" and e.data.get("action") == "settle" for e in sim.events[n_no:])
    assert sim._owes(t, me["id"])
    assert not declared_violations(sim.events)

    # 2. settle_ask ("Pay me back the 4 coin...") routes cleanly without unheld="request" and settles atomically!
    mind.answers_by_line[collect] = {"settle": "yes", "says": "Here are the 4 coins I owe you."}
    n0 = len(sim.events)
    _say(check, t, collect)
    coin_me2 = me["inv"]["coin"]
    coin_t2 = t["inv"]["coin"]
    assert check.step() == []
    req2 = mind.seen_answers[-1]
    interp_ev = next(e for e in sim.events[n0:] if e.kind == "mind_interpret")
    ans_ev = next(e for e in sim.events[n0:] if e.kind == "mind_answer")
    kept_ev = next(e for e in sim.events[n0:] if e.kind == "kept")
    assert req2.view["occasion"]["settle_ask"] == interp_ev.id
    assert "typed" not in ans_ev.data and interp_ev.id in ans_ev.parents
    assert kept_ev.data["gives"] == {"coin": 4}
    assert NOTHING_CHANGES not in req2.prompt
    assert "cannot be settled" not in req2.prompt
    dec = next(e for e in sim.events[n0:] if e.kind == "declared")
    rec = next(e for e in sim.events[n0:] if e.kind == "receipt" and e.data.get("action") == "settle")
    assert dec.data["act"] == "settle" and "refused" not in dec.data
    assert rec.data["ok"] and rec.parents[0] == dec.id
    assert me["inv"]["coin"] == coin_me2 + 4 and t["inv"]["coin"] == coin_t2 - 4
    assert coin_me <= coin_me2
    assert not sim._owes(t, me["id"])
    assert not declared_violations(sim.events)

    # 3. Legally open a second 4-coin debt and test apart refusal + replay equivalence.
    assert check.step([{
        "kind": "act", "action": "offer", "target": t["id"],
        "give": {"food": 1}, "want": {}, "later": {"give": {}, "want": {"coin": 4}, "due": due},
    }]) == []
    assert check.step() == []
    mind.answers_by_line[remind] = {"settle": "yes", "says": "Here are 4 coins."}
    _say(check, t, remind)
    far = [20, 20] if t["place"] != "market" else [-20, -40]
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "walk", "to": far, "late": True}]) == []
    dec_apart = next(e for e in sim.events[n1:] if e.kind == "declared")
    assert dec_apart.data["act"] == "settle" and dec_apart.data["refused"] == "apart"
    assert not declared_violations(sim.events)
    world.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # 4. Short refusal (debtor loses coin mid-tick) & unpayable settle_ask prompt check in an isolated sim.
    mind2 = ScriptedMind(
        interprets={
            remind: _chat_read(remind, act="chat"),
            collect: _deal_read("asks", by="listener", what="coin", count="4", quote=collect),
        },
    )
    _, sim2, check2, me2 = _core_v2_sim(tmp_path / "short", mind2, seed=1, agents=15, possess=2)
    t2 = next(a for a in sim2.state["agents"] if a["id"] != me2["id"] and a["inv"]["coin"] >= 12 and not a["asleep"])
    if t2["role"] == "guard":
        t2 = next((a for a in sim2.state["agents"]
                   if a["id"] != me2["id"] and a["role"] != "guard" and a["inv"]["coin"] >= 12 and not a["asleep"]), t2)
    _meet(sim2, check2, me2, t2)
    due2 = (sim2.state["tick"] // TICKS_PER_DAY + 1) * TICKS_PER_DAY + 72
    assert check2.step([{
        "kind": "act", "action": "offer", "target": t2["id"],
        "give": {"food": 1}, "want": {}, "later": {"give": {}, "want": {"coin": 4}, "due": due2},
    }]) == []
    assert check2.step() == []
    mind2.answers_by_line[remind] = {"settle": "yes", "says": "Here are 4 coins."}
    n2 = len(sim2.events)
    _say(check2, t2, remind)
    sim2.step(during=lambda _s, _d: t2["inv"].__setitem__("coin", 1))
    dec_short = next(e for e in sim2.events[n2:] if e.kind == "declared")
    assert dec_short.data["act"] == "settle" and dec_short.data["refused"] == "short"
    assert not declared_violations(sim2.events)

    # Unpayable settle_ask (debtor still lacks coin before _request) includes NOTHING_CHANGES and omits settle.
    _meet(sim2, check2, me2, t2)
    t2["inv"]["coin"] = 1
    sid_u = next(e.id for e in reversed(sim2.events) if e.kind == "said" and e.actor == me2["id"] and e.data.get("with") == t2["id"])
    t2["occasion"] = {"event": sid_u, "why": "spoken", "who": me2["id"], "detail": collect,
                      "tick": sim2.state["tick"] - 1, "settle_ask": sid_u}
    sim2._maybe_deliberate(t2, {})
    req_unpayable = sim2.pending[t2["id"]][0]
    assert "settle" not in (req_unpayable.view.get("declare") or {})
    assert NOTHING_CHANGES in req_unpayable.prompt


def test_interpret_prompt_deal_mode_and_unheld_wording():
    places = ("the market", "the plaza", "the field", "the woods", "Anri's home", "Mirode's home")
    deals_prompt = interpret_prompt("Bane", "Mirode", "2 coin each for my wood.", [], [], "Day 1, 10:00",
                                    places, 10, legacy=False, deals=True)
    nodeals_prompt = interpret_prompt("Bane", "Mirode", "2 coin each for my wood.", [], [], "Day 1, 10:00",
                                      places, 10, legacy=False, deals=False)
    legacy_prompt = interpret_prompt("Bane", "Mirode", "2 coin each for my wood.", [], [], "Day 1, 10:00",
                                     places, 10, legacy=True, deals=False)
    assert 'use "answers" ONLY when "What stands between them now"' in deals_prompt
    assert "never gives" in deals_prompt
    assert 'use "answers" ONLY' not in nodeals_prompt
    assert 'use "answers" ONLY' not in legacy_prompt
    assert "handing anything over, lending, or agreeing to a deal." in UNHELD_ANSWER["request"]
    assert "handing anything over, lending, or agreeing to a deal." in UNHELD_ANSWER["unsure"]
    assert "Do not claim you handed over coin, food, or goods, or that a deal is settled." in NOTHING_CHANGES
