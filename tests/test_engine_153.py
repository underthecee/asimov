"""Regression tests for Engine 153: Day-2 free-body promise slots, live trade-quote aim guard,
player `work` in `make-work-real`, `socialize` in place with awake company, and truthful gift/deed grounding."""
import json

import pytest

from asiimov import goods as G, interpret as I, memory as M, persist, sim_living as SL
from asiimov.invariants import (
    Checker,
    free_violations,
    goods_log_violations,
    living_violations,
    promise_violations,
    release_violations,
    source_log_violations,
    source_violations,
    state_violations,
    wants_violations,
    wear_violations,
)
from asiimov.mind_consolidation import ConsolidatedMemory
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, ENGINE_VERSION, TICKS_PER_DAY, Sim
from asiimov.sim_twoway import (
    TW_WHY,
    UNHELD_ANSWER,
    _awake,
    _bed_for,
    tw_draft,
    tw_sleep_clash,
    tw_slots,
    tw_span,
    tw_untimed_meeting,
    tw_waking_hours,
)
from asiimov.sim_typed import NOTHING_CHANGES
from asiimov.world import core_v2_stakes
from test_coherent_presence_146 import _deal_read


class Play153Mind(StubMind):
    """Deterministic StubMind for end-to-end Engine 153 simulation tests."""

    def __init__(self, *, interprets=None, yesnos=None, decides=None, answers_by_line=None, turn_fn=None, dies_at=None):
        super().__init__()
        self.interprets = dict(interprets or {})
        self.yesnos = dict(yesnos or {})
        self.decides = dict(decides or {})
        self.answers_by_line = dict(answers_by_line or {})
        self.turn_fn = turn_fn
        self.dies_at = dies_at
        self.seen_answers = []
        self.seen_turns = []

    def decide(self, req):
        if self.dies_at is not None and req.tick >= self.dies_at:
            raise RuntimeError("boom")
        v = req.view
        if req.kind == "interpret":
            tail = req.prompt.split("\nWhat stands between them now:")[-1]
            for needle, read in self.interprets.items():
                if f'"{needle}"' in tail:
                    return MindReply(json.dumps(read), "script", {}, "stop")
            return MindReply(json.dumps(_deal_read("chat", what="nothing", quote="chat")), "script", {}, "stop")
        if req.kind == "yesno":
            line = (v.get("read") or {}).get("line", "")
            for needle, ans in self.yesnos.items():
                if needle in line:
                    return MindReply(json.dumps({"answer": ans}), "script", {}, "stop")
            return MindReply(json.dumps({"answer": "yes"}), "script", {}, "stop")
        if req.kind == "decide":
            for needle, ans in self.decides.items():
                if needle in req.prompt:
                    return MindReply(json.dumps({"reason": "ok", "answer": ans}), "script", {}, "stop")
            return MindReply(json.dumps({"reason": "ok", "answer": "yes"}), "script", {}, "stop")
        if req.kind == "turn":
            self.seen_turns.append(req)
            if self.turn_fn is not None:
                out = self.turn_fn(req)
                if out is not None:
                    return MindReply(json.dumps(out), "script", {}, "stop")
            return MindReply(json.dumps({"say_to": "nobody", "say": "", "action": "wait"}), "script", {}, "stop")
        if req.kind == "answer":
            self.seen_answers.append(req)
            out = {}
            for needle, extra in self.answers_by_line.items():
                if f'said to you: "{needle}"' in req.prompt:
                    out = dict(extra)
                    break
            out.setdefault("says", "All right.")
            out.setdefault("next", "stay")
            menu = v.get("declare") or {}
            if "actions" in menu and "action" not in out:
                from asiimov.interpret import DAY, HOUR
                out.update(action="none", day=DAY[0], hour=HOUR[0], where=menu["where"][0])
            if "settle" in menu and "settle" not in out:
                out["settle"] = "no"
            return MindReply(json.dumps(out), "script", {}, "stop")
        return super().decide(req)


# ---------------------------------------------------------------------------
# Pillar 1: Day-2 free-held player body slot math & end-to-end bookings
# ---------------------------------------------------------------------------

def test_bed_for_and_tw_slots_roll_past_day1_bedtime_for_free_held_body(tmp_path):
    sim = persist.start(str(tmp_path / "w"), 17, 25, StubMind(), "id", {}, days=3, **core_v2_stakes()).sim
    sim.run_until(48)
    sim.step([{"kind": "possess", "agent": 0}])
    me = sim.state["agents"][0]
    villager = next(a for a in sim.state["agents"] if a["id"] != 0 and a["role"] != "child")
    day1_bed = me["sleep_tick"]
    assert day1_bed < TICKS_PER_DAY

    # Move into Day 2 morning while body 0 stays continuously free-held across midnight.
    sim.run_until(TICKS_PER_DAY + 48)
    now = sim.state["tick"]
    villager["asleep"] = False
    villager["sleep_tick"] = TICKS_PER_DAY + 140
    assert me["asleep"] is False and me["sleep_tick"] == day1_bed <= now

    # Day-1 parity: before Day 1 bedtime, _bed_for leaves sleep_tick untouched.
    assert _bed_for(me, 48, free_id=0) == day1_bed

    # Day 2 (now > day1_bed): free_id advances bedtime by 1 day, while None does not.
    rolled = day1_bed + TICKS_PER_DAY
    assert _bed_for(me, now, free_id=None) == day1_bed
    assert _bed_for(me, now, free_id=0) == rolled
    assert _bed_for(villager, now, free_id=0) == villager["sleep_tick"]

    # Day-2 hour visit/promise (14:00 today) + today-day + untimed-soon + late-night clash + untimed meeting.
    places = sim.map["places"]
    own_hour_read = _deal_read("promises", by="speaker", what="visit", quote="see you at the plaza at 14:00 today")
    own_hour_read.update(where="the plaza", day="today", hour="14")
    assert tw_slots(me, villager, own_hour_read, now, now, places, 2) == "asleep"
    assert tw_slots(me, villager, own_hour_read, now, now, places, 2, free_id=0) == (
        "plaza", TICKS_PER_DAY + 14 * 6, TICKS_PER_DAY + 15 * 6, "hour"
    )
    assert isinstance(tw_draft(me, villager, own_hour_read, "see you at the plaza at 14:00 today",
                               now, now, places, sim._contract_params(), True, unified=True, free_id=0)[0], list)

    meet_read = _deal_read("proposes", by="both", what="meeting", quote="meet me at the plaza at 15:00 today")
    meet_read.update(where="the plaza", day="today", hour="15")
    assert tw_slots(villager, me, meet_read, now, now, places, 2, meeting=True) == "away"
    assert tw_slots(villager, me, meet_read, now, now, places, 2, meeting=True, free_id=0) == (
        "plaza", TICKS_PER_DAY + 15 * 6, TICKS_PER_DAY + 16 * 6, "hour"
    )

    today_read = _deal_read("promises", by="speaker", what="visit", quote="see you at the plaza today")
    today_read.update(where="the plaza", day="today")
    assert tw_slots(me, villager, today_read, now, now, places, 2) == "late"
    lo, hi, kind = tw_slots(me, villager, today_read, now, now, places, 2, free_id=0)[1:]
    assert (lo, hi, kind) == (now, rolled, "day")
    assert tw_span(me, 1, "plaza", now, places) == (now, day1_bed)
    assert tw_span(me, 1, "plaza", now, places, free_id=0) == (now, rolled)

    soon_read = _deal_read("promises", by="speaker", what="food", count="1", quote="I'll bring food")
    soon_slot = tw_slots(me, villager, soon_read, now, now, places, 2, free_id=0)
    assert soon_slot == (None, now, rolled + TICKS_PER_DAY, "soon")

    # Late-night hour past the rolled Day-2 bedtime still rejects as asleep, and sleep_clash suggests Day-2 hours.
    late_at = TICKS_PER_DAY + 23 * 6
    if late_at + 6 > rolled:
        assert not _awake(me, late_at, "plaza", now, places, free_id=0)
        late_meet = _deal_read("proposes", by="both", what="meeting", quote="meet at the plaza at 23:00 today")
        late_meet.update(where="the plaza", day="today", hour="23")
        clash = tw_sleep_clash(villager, me, late_meet, "meet at the plaza at 23:00 today",
                               now, now, places, "away", meeting=True, free_id=0)
        assert clash is not None and clash["earliest"] >= 8 and clash["latest"] < 23

    hrs = tw_waking_hours(villager, me, "plaza", 1, now, places, both=True, free_id=0)
    assert hrs and not tw_waking_hours(villager, me, "plaza", 1, now, places, both=True)
    untimed = _deal_read("proposes", by="both", what="meeting", quote="meet me at the plaza")
    untimed["where"] = "the plaza"
    assert tw_untimed_meeting(villager, me, untimed, "meet me at the plaza", now, now, places, free_id=0) is not None


def test_day2_free_body_player_promise_and_villager_come_book_cleanly(tmp_path):
    line_player = "I'll see you at the plaza at 14:00 today."
    line_meet = "Will you meet me at the plaza at 15:00 today?"
    r_player = _deal_read("promises", by="speaker", what="visit", quote=line_player)
    r_player.update(where="the plaza", day="today", hour="14")
    r_meet = _deal_read("proposes", by="both", what="meeting", quote=line_meet)
    r_meet.update(where="the plaza", day="today", hour="15")

    mind = Play153Mind(
        interprets={line_player: r_player, line_meet: r_meet},
        yesnos={"14:00": "yes"},
        answers_by_line={
            line_meet: {
                "action": "come",
                "day": "today",
                "hour": "15",
                "where": "the plaza",
                "says": "I'll meet you at the plaza at 15:00.",
                "next": "stay",
            },
        },
    )
    sim = persist.start(str(tmp_path / "d2live"), 17, 25, mind, "id", {}, days=3, **core_v2_stakes()).sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []
    assert check.step([{"kind": "possess", "agent": 0}]) == []

    while sim.state["tick"] < TICKS_PER_DAY + 48:
        assert check.step() == []

    me = sim.state["agents"][0]
    assert me["sleep_tick"] < sim.state["tick"] and not me["asleep"]

    assert check.step([{"kind": "act", "action": "go_to", "place": "plaza"}]) == []
    while me["place"] != "plaza":
        assert check.step() == []
    while not any(
        o["id"] != 0 and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= TICKS_PER_DAY + 16 * 6
        for o in sim.state["agents"]
    ):
        assert check.step() == []
    other = next(
        o for o in sim.state["agents"]
        if o["id"] != 0 and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= TICKS_PER_DAY + 16 * 6
    )

    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": line_player}]) == []
    for _ in range(4):
        assert check.step() == []
    assert not [e for e in sim.events[n0:] if e.kind == "unheld"]
    assert sim.state["player"].get("asks"), "Day-2 sayback ask did not open on free-held body"

    assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": "Yes, 14:00 today at the plaza."}]) == []
    for _ in range(3):
        assert check.step() == []
    c1 = [e for e in sim.events[n0:] if e.kind == "contract" and "twoway" in e.data and e.actor == 0]
    assert len(c1) == 1 and c1[0].data["clauses"][0]["by"] == 0 and c1[0].data["clauses"][0]["at"] == TICKS_PER_DAY + 14 * 6

    # Propose a reciprocal meeting on Day 2 via declare come to another awake adult without an open clause between us.
    while not any(
        o["id"] not in (0, other["id"]) and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= TICKS_PER_DAY + 16 * 6
        and not sim._between(0, o["id"])
        for o in sim.state["agents"]
    ):
        assert check.step() == []
    other2 = next(
        o for o in sim.state["agents"]
        if o["id"] not in (0, other["id"]) and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= TICKS_PER_DAY + 16 * 6
        and not sim._between(0, o["id"])
    )
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "say", "target": other2["id"], "text": line_meet}]) == []
    for _ in range(5):
        assert check.step() == []
    assert not [e for e in sim.events[n1:] if e.kind == "unheld"]
    assert not [e for e in sim.events[n1:] if e.kind == "declared" and "away" in str(e.data.get("refused", ""))]
    c2 = [e for e in sim.events[n1:] if e.kind == "contract" and "twoway" in e.data and e.actor == other2["id"]]
    assert len(c2) == 1 and c2[0].data["clauses"][0]["by"] == other2["id"]
    assert c2[0].data["clauses"][0]["at"] == TICKS_PER_DAY + 15 * 6

    assert promise_violations(sim.events) == []
    assert free_violations(sim) == []
    assert state_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


# ---------------------------------------------------------------------------
# Pillar 2: Live trade quotes hide new unlinked agenda, keep existing aims closeable
# ---------------------------------------------------------------------------

def test_live_trade_quote_hides_new_agenda_but_keeps_existing_aim(tmp_path):
    buy_deal_line = "Sell me 1 food for 4 coin."
    buy_quote_line = "Can I buy 1 food from you?"
    r_deal = _deal_read("offers_buy", by="listener", what="food", count="1", price="4", quote=buy_deal_line)
    r_quote = _deal_read("offers_buy", by="listener", what="food", count="1", price="not said", quote=buy_quote_line)

    aim_holder = {}
    turn_calls = []

    def turn_fn(req):
        aid = req.agent_id
        turn_calls.append(aid)
        if aid == aim_holder.get("id") and "who" in aim_holder:
            return {"say_to": "nobody", "say": "", "action": "wait", "aim_who": aim_holder["who"], "aim": "repay them back"}
        return {"say_to": "nobody", "say": "", "action": "wait"}

    chat_line = "Hello there."
    mind = Play153Mind(
        interprets={buy_deal_line: r_deal, buy_quote_line: r_quote},
        answers_by_line={
            buy_deal_line: {"says": "Four coins for one food works.", "next": "stay"},
            buy_quote_line: {"says": "Yes, that price works.", "next": "stay"},
            chat_line: {"says": "Hello.", "next": "stay", "aim": "follow up with them later", "aim_on": "none"},
        },
    )
    sim = persist.start(str(tmp_path / "aims"), 31, 25, mind, "id", {}, days=3,
                        **core_v2_stakes(living_who=None)).sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []

    # Pick an awake villager with enough spare food to sell two quoted deals and an adult player with plenty of coin.
    ag = sim.state["agents"]
    seller = next(
        a for a in ag
        if a["role"] != "child" and not a["asleep"] and a["inv"]["food"] >= 5 and a["place"] is not None
        and a["sleep_tick"] > sim.state["tick"] + 40
    )
    me = next(a for a in ag if a["id"] != seller["id"] and a["role"] != "child" and a["inv"]["coin"] >= 20)
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    if me["place"] != seller["place"]:
        assert check.step([{"kind": "act", "action": "go_to", "place": seller["place"]}]) == []
        while me["place"] != seller["place"]:
            assert check.step() == []

    assert not any(x["who"] == me["id"] for x in seller["life"]["aims"])

    # 1a. DIALOGUE_DEAL quote with NO existing aim for player omits `agenda`.
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": buy_deal_line}]) == []
    for _ in range(4):
        assert check.step() == []
    ans_deal = next(r for r in reversed(mind.seen_answers) if f'said to you: "{buy_deal_line}"' in r.prompt)
    assert ans_deal.view["typed"]["buy"]["move"] == "dialogue_deal"
    assert ans_deal.view["typed"]["buy"]["answers"] == ["yes"]
    assert "agenda" not in ans_deal.view
    # Confirm agreement settles cleanly without writing an aim.
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": "Deal."}]) == []
    for _ in range(3):
        assert check.step() == []
    assert any(e.kind == "deal" and e.data.get("move") == "dialogue_deal" and e.data.get("ok") for e in sim.events)
    assert not any(x["who"] == me["id"] for x in seller["life"]["aims"])

    # 1b. BUY_MOVE quote with NO existing aim for player also omits `agenda`.
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": buy_quote_line}]) == []
    for _ in range(4):
        assert check.step() == []
    ans_buy = next(r for r in reversed(mind.seen_answers) if f'said to you: "{buy_quote_line}"' in r.prompt)
    assert ans_buy.view["typed"]["buy"]["move"] == "wants_to_buy_food"
    assert ans_buy.view["typed"]["buy"]["answers"] == ["yes"]
    assert "agenda" not in ans_buy.view
    # Decline so seller stays where we can reach them cleanly next.
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": "No thanks."}]) == []
    for _ in range(3):
        assert check.step() == []

    # 2. Ordinary chat answer sets an aim on `seller` about `me` cleanly.
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": chat_line}]) == []
    for _ in range(4):
        assert check.step() == []
    assert any(x["who"] == me["id"] for x in seller["life"]["aims"]), "Chat answer did not set expected aim"

    # Now on a new live trade quote, `agenda` IS included so seller can close the existing aim!
    mind.answers_by_line[buy_deal_line] = {
        "says": "Four coins for one food still works.",
        "next": "stay",
        "aim": "done",
    }
    assert seller["inv"]["food"] >= 3
    assert check.step([{"kind": "act", "action": "say", "target": seller["id"], "text": buy_deal_line}]) == []
    for _ in range(4):
        assert check.step() == []
    ans_with_aim = next(r for r in reversed(mind.seen_answers) if f'said to you: "{buy_deal_line}"' in r.prompt)
    assert ans_with_aim.view["typed"]["buy"]["move"] == "dialogue_deal"
    assert "agenda" in ans_with_aim.view
    assert not any(x["who"] == me["id"] for x in seller["life"]["aims"])

    assert living_violations(sim) == []
    assert wants_violations(sim) == []
    assert state_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # Check TURN_HOOK_NOTE has both anti-unfulfilled-credit and end-settled-aims wording.
    assert "Only credit or thank someone for gifts or help shown in your notes, never for mere offers" in SL.TURN_HOOK_NOTE
    assert "if an intention was already settled in your notes, end it as done." in SL.TURN_HOOK_NOTE


# ---------------------------------------------------------------------------
# Pillar 3: Player `work` in make-work-real & `socialize` in place with company
# ---------------------------------------------------------------------------

def test_player_work_action_works_own_source_while_passive_presence_stays_idle(tmp_path):
    from asiimov.inhabitant import view
    from asiimov.worldmap import own_tiles, slot
    from test_goods_work import trees

    # Part A: Farmer running `action="work"` at field picks open plot, populates `view["work"]`, produces food.
    sim = persist.start(str(tmp_path / "farm"), 31, 25, StubMind(), "id", {}, days=3, **core_v2_stakes()).sim
    check = Checker(sim)
    while sim.state["tick"] < 60:
        assert check.step() == []

    farmer = next(a for a in sim.state["agents"] if a["role"] == "farmer" and not a["asleep"])
    assert check.step([{"kind": "possess", "agent": farmer["id"]}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": "field"}]) == []
    while farmer["place"] != "field":
        assert check.step() == []

    # Standing passively at field produces nothing (`_possessed` without a player `override` work step).
    food0, coin0, prog0 = farmer["inv"]["food"], farmer["inv"]["coin"], farmer["work_progress"]
    assert sim._player_source_work(farmer, {"do": "work", "target": None}) is False
    assert sim._source_now(farmer, {"do": "work", "target": None}, True) == (True, None)
    ev0 = len(sim.events)
    for _ in range(10):
        assert check.step() == []
    assert farmer["work_progress"] == prog0 and farmer["inv"]["food"] == food0 and farmer["inv"]["coin"] == coin0
    assert not [e for e in sim.events[ev0:] if e.actor == farmer["id"] and e.kind in ("produce", "took_up")]
    assert "work" not in view(sim, farmer["id"])

    # Explicit `action="work"` takes an open plot and produces food cleanly.
    n_ev = len(sim.events)
    assert check.step([{"kind": "act", "action": "work"}]) == []
    rec = next(e for e in sim.events[n_ev:] if e.kind == "receipt" and e.data.get("action") == "work")
    assert rec.data["ok"] is True

    # Held body pos/tile stays at place slot (matching Bodies.tile), NOT _source_spot!
    assert sim.tile(farmer) == slot(own_tiles(sim.map, "field"), farmer["id"])
    v1 = view(sim, farmer["id"])
    assert v1["work"]["kind"] == "plot" and v1["work"]["of"] == G.WORK_DEFAULTS["sources"]["plot"]["effort"]
    assert v1["work"]["source"] == farmer["src"] and v1["work"]["progress"] > 0

    produced = []
    for _ in range(40):
        assert check.step() == []
        produced = [e for e in sim.events[n_ev:] if e.kind == "produce" and e.actor == farmer["id"]]
        if produced:
            break
    sold = sum(e.data["food"] for e in sim.events[n_ev:] if e.kind == "sell" and e.actor == farmer["id"])
    assert produced and "source" in produced[0].data and farmer["inv"]["food"] + sold > food0

    # Release mid-`work` step cleanly drops it with zero violations.
    assert check.step([{"kind": "act", "action": "work"}]) == []
    assert farmer["override"] and farmer["override"]["do"] == "work"
    assert check.step([{"kind": "release"}]) == []
    for _ in range(4):
        assert check.step() == []
    rel = next(e for e in reversed(sim.events) if e.kind == "release")
    assert release_violations(sim.events, 0, {rel.parents[0]: rel.id}) == []
    assert source_violations(sim) == []
    assert source_log_violations(sim.events) == []
    assert state_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # Part B: Woodcutter running `action="work"` in woods cuts a tree (`made` + `source`, tree stock decreases).
    wsim = persist.start(str(tmp_path / "wood"), 31, 25, StubMind(), "id", {}, days=3, **core_v2_stakes()).sim
    wck = Checker(wsim)
    while wsim.state["tick"] < 55:
        assert wck.step() == []
    wc = next(a for a in wsim.state["agents"] if a["role"] == "woodcutter" and not a["asleep"])
    assert wck.step([{"kind": "possess", "agent": wc["id"]}]) == []
    assert wck.step([{"kind": "act", "action": "go_to", "place": "woods"}]) == []
    while wc["place"] != "woods":
        assert wck.step() == []
    assert any(wsim._open(r, wc) for r in trees(wsim))

    wood0 = wc["inv"].get("wood", 0)
    ev_w = len(wsim.events)
    assert wck.step([{"kind": "act", "action": "work"}]) == []
    assert view(wsim, wc["id"])["work"]["kind"] == "tree"
    for _ in range(40):
        assert wck.step() == []
        if wc["inv"].get("wood", 0) > wood0:
            break
    assert wc["inv"]["wood"] > wood0
    made = [e for e in wsim.events[ev_w:] if e.kind == "made" and e.actor == wc["id"]]
    assert made and "source" in made[-1].data
    assert goods_log_violations(wsim.events) == [] and source_log_violations(wsim.events) == []
    assert state_violations(wsim) == []
    wsim.finish()
    assert replay(wsim.events).state_hash() == wsim.state_hash()

    # Non-free legacy hold (`hold_free=False`): an idle held body's own `mind` work step is NOT player source work.
    class DeliberateWorkMind(Play153Mind):
        def decide(self, req):
            if req.kind == "deliberate":
                return MindReply(
                    json.dumps({"action": "work", "target": None, "reason": "tend crops", "goal": "", "then": []}),
                    "script", {}, "stop",
                )
            return super().decide(req)

    lsim = persist.start(
        str(tmp_path / "legacy_hold"), 31, 25,
        DeliberateWorkMind(), "id", {}, days=2, **core_v2_stakes(hold_free=False, living=False),
    ).sim
    lck = Checker(lsim)
    while lsim.state["tick"] < 48:
        assert lck.step() == []
    lf = next(a for a in lsim.state["agents"] if a["role"] == "farmer" and not a["asleep"])
    assert lck.step([{"kind": "possess", "agent": lf["id"]}]) == []
    assert lck.step([{"kind": "act", "action": "go_to", "place": "field"}]) == []
    while lf["place"] != "field":
        assert lck.step() == []
    assert lck.step([{"kind": "fire", "family": lf["family"]}]) == []
    mind_step = None
    for _ in range(8):
        assert lck.step() == []
        step = lf["override"]
        if step is not None and step["do"] == "work" and lsim.events[step["event"]].origin == "mind":
            mind_step = step
            break
    assert mind_step is not None
    assert lsim._player_source_work(lf, mind_step) is False
    assert lsim._source_now(lf, mind_step, True) == (True, None)
    lsim.finish()
    assert replay(lsim.events).state_hash() == lsim.state_hash()


def test_player_work_when_all_sources_full_waits_without_evicting(tmp_path):
    from asiimov.inhabitant import view
    from test_goods_work import trees

    sim = persist.start(str(tmp_path / "full"), 3, 25, StubMind(), "id", {}, days=2, **core_v2_stakes()).sim
    sim.run_until(60)
    wc = next(a for a in sim.state["agents"] if a["role"] == "woodcutter" and not a["asleep"])
    sim.step([{"kind": "possess", "agent": wc["id"]}])
    sim.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    while wc["place"] != "woods":
        sim.step()
    others = [a["id"] for a in sim.state["agents"] if a["id"] != wc["id"]][:G.WORK_DEFAULTS["sources"]["tree"]["room"]]
    for t in trees(sim):
        t["by"] = [[i, sim.state["tick"]] for i in others]
    before_by = {t["id"]: [list(x) for x in t["by"]] for t in trees(sim)}

    sim.step([{"kind": "act", "action": "work"}])
    for t in trees(sim):
        assert [i for i, _ in t["by"]] == [i for i, _ in before_by[t["id"]]]
    assert "work" not in view(sim, wc["id"])


def test_possessed_socialize_stays_in_place_with_awake_company_else_plaza(tmp_path):
    sim = persist.start(str(tmp_path / "soc"), 31, 25, StubMind(), "id", {}, days=2, **core_v2_stakes()).sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []

    # Find an awake villager at a non-plaza place where another awake villager is also present.
    pair = None
    for _ in range(30):
        ag = sim.state["agents"]
        for a in ag:
            if a["asleep"] or a["place"] in (None, "plaza"):
                continue
            if any(o["id"] != a["id"] and not o["asleep"] and o["place"] == a["place"] for o in ag):
                pair = a
                break
        if pair is not None:
            break
        assert check.step() == []
    assert pair is not None

    home_or_place = pair["place"]
    assert check.step([{"kind": "possess", "agent": pair["id"]}]) == []
    ev0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "socialize"}]) == []
    rec = next(e for e in sim.events[ev0:] if e.kind == "receipt" and e.data.get("action") == "socialize")
    assert rec.data["ok"] is True
    assert pair["activity"] == "socialize"
    assert pair["place"] == home_or_place and pair["route"] is None
    # A non-override step on the same free-held body still resolves socialize to plaza.
    assert sim._step_activity(pair, {"do": "socialize", "target": None}) == ("socialize", "plaza")

    # When alone (all other villagers moved elsewhere or asleep), socialize still routes to plaza.
    alone_place = next(
        k for k in sim.map["places"]
        if k != "plaza" and not any(o["id"] != pair["id"] and not o["asleep"] and o["place"] == k for o in sim.state["agents"])
    )
    assert check.step([{"kind": "act", "action": "go_to", "place": alone_place}]) == []
    while pair["place"] != alone_place:
        assert check.step() == []
    # Re-check nobody awake arrived while walking.
    if not any(o["id"] != pair["id"] and not o["asleep"] and o["place"] == alone_place for o in sim.state["agents"]):
        assert check.step([{"kind": "act", "action": "socialize"}]) == []
        assert sim._dest(pair) == "plaza"

    # A non-possessed villager running socialize still routes to plaza even with awake company present.
    other = next(
        a for a in sim.state["agents"]
        if a["id"] != pair["id"] and not a["asleep"] and a["place"] not in (None, "plaza")
    )
    assert sim._step_activity(other, {"do": "socialize", "target": None}) == ("socialize", "plaza")
    assert state_violations(sim) == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    # Non-free hold (hold={"on": 1}, no free) still routes socialize to plaza even with awake company present.
    pop = generate_population(17, 25)
    pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)), "hold": {"on": 1}}
    legacy_sim = Sim(17, 25, StubMind(), genesis=pop)
    legacy_sim.run_until(48)
    nonfree_pair = None
    for _ in range(30):
        ag = legacy_sim.state["agents"]
        for a in ag:
            if (not a["asleep"] and a["place"] not in (None, "plaza")
                    and a["sleep_tick"] >= legacy_sim.state["tick"] + 24
                    and any(o["id"] != a["id"] and not o["asleep"] and o["place"] == a["place"] for o in ag)):
                nonfree_pair = a
                break
        if nonfree_pair is not None:
            break
        legacy_sim.step()
    assert nonfree_pair is not None
    assert nonfree_pair["place"] != "plaza"
    legacy_sim.step([{"kind": "possess", "agent": nonfree_pair["id"]}])
    legacy_sim.step([{"kind": "act", "action": "socialize"}])
    assert legacy_sim._dest(nonfree_pair) == "plaza"


def test_consolidated_memory_parses_sections_after_empty_heading():
    m = ConsolidatedMemory()
    p_today = (
        '# Earlier\n\n\n'
        '# Today\n'
        '- 15:20 Vovode Kasaba said to me: "Bring your cedar flute to the autumn fair."\n\n'
        '# Now (turn)\nDay 1, 16:00.'
    )
    m.observe_prompt(0, 100, p_today, {})
    hits = m.recall(0, TICKS_PER_DAY + 10, "cedar flute")
    assert any(h["text"] == "Bring your cedar flute to the autumn fair." for h in hits)
    assert not any("cedar flute" in h["text"] for h in m.recall(0, 100, p_today))

    p_earlier = (
        '# What I believe\n\n\n'
        '# Earlier\n'
        '- yesterday 10:00 Mira Vale: "Remember the amber lantern."\n\n'
        '# Now (turn)\nDay 2, 09:00.'
    )
    m.observe_prompt(1, TICKS_PER_DAY + 50, p_earlier, {})
    hits2 = m.recall(1, 2 * TICKS_PER_DAY + 10, "amber lantern")
    assert any(h["text"] == "Remember the amber lantern." for h in hits2)


# ---------------------------------------------------------------------------
# Pillar 4: Grounding wording, schema budget, crash-resume & no_engine_153
# ---------------------------------------------------------------------------

def test_declare_answer_schema_is_never_clipped_without_agenda(tmp_path):
    line = "Will you meet me at the plaza at 15:00 today?"
    rd = _deal_read("proposes", by="both", what="meeting", quote=line)
    rd.update(where="the plaza", day="today", hour="15")
    mind = Play153Mind(interprets={line: rd})
    sim = persist.start(str(tmp_path / "b1"), 17, 25, mind, "id", {}, days=2, **core_v2_stakes(living_who=1)).sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []

    # Unit check: heavy declare schema stays completely unclipped when agenda=None.
    who_cfg = sim._life()["who"]
    living_ids = set(range(len(sim.state["agents"]))) if who_cfg == "all" else set(who_cfg)
    non_living = next(o for o in sim.state["agents"] if o["id"] != 0 and o["id"] not in living_ids)
    heavy = M.schema_text(
        answer=True, gives=True, tell=True,
        states=[["A's message", "told"]], agenda=None, declare={"actions": True},
    )
    prompt, _ = M.assemble_prompt(
        non_living, sim.state, "answer", "now",
        gives=True, tell=True, states=[["A's message", "told"]],
        agenda=None, declare={"actions": True},
    )
    assert prompt.split("\n\n", 1)[0] == heavy
    assert prompt.startswith("# How you act\n")
    assert "For kind=answer: " in prompt and '"action":"none|come"' in prompt
    assert M.ANSWER_NOTE in prompt

    # Live repro (`core_v2_stakes(living_who=1)`, answering villager is non-living -> no agenda in view).
    assert check.step([{"kind": "possess", "agent": 0}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": "plaza"}]) == []
    while sim.state["agents"][0]["place"] != "plaza":
        assert check.step() == []
    while not any(
        o["id"] != 0 and o["id"] not in living_ids and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= 16 * 6
        for o in sim.state["agents"]
    ):
        assert check.step() == []
    target = next(
        o for o in sim.state["agents"]
        if o["id"] != 0 and o["id"] not in living_ids and o["role"] != "child" and not o["asleep"]
        and o["place"] == "plaza" and o["sleep_tick"] >= 16 * 6
    )
    n0 = len(mind.seen_answers)
    assert check.step([{"kind": "act", "action": "say", "target": target["id"], "text": line}]) == []
    for _ in range(4):
        assert check.step() == []
    ans = next(r for r in mind.seen_answers[n0:] if r.agent_id == target["id"] and f'said to you: "{line}"' in r.prompt)
    assert "actions" in (ans.view.get("declare") or {})
    assert "agenda" not in ans.view
    assert ans.prompt.startswith("# How you act\n")
    assert 'For kind=answer: {"action":"none|come"' in ans.prompt
    assert M.ANSWER_NOTE in ans.prompt


def test_pillar4_wording_budgets_crash_resume_and_no_engine_153(tmp_path, request):
    assert int(ENGINE_VERSION) >= 153

    # NOTHING_CHANGES preserves coherent-presence guard AND adds anti-thank-unreceived-gift wording.
    assert "Do not claim you handed over coin, food, or goods, or that a deal is settled." in NOTHING_CHANGES
    assert "Do not thank them for or claim you received a gift or item that did not arrive." in NOTHING_CHANGES
    assert "or claim something moved" in NOTHING_CHANGES

    # UNHELD_ANSWER["shape"] keeps anti-waiting strings and replaces misleading "ask for a clear time and amount".
    shape = UNHELD_ANSWER["shape"]
    assert "nothing is set yet" in shape
    assert "say you will wait for it" in shape
    assert "ask for a clear time and amount" not in shape
    assert "settle priced trades now in person, or state a simple delivery or meeting with a clear time and place." in shape
    assert (set(TW_WHY) - {"released"}) <= set(UNHELD_ANSWER)

    # interpret_prompt non-legacy classifies errand offers as chat, while legacy omits it.
    ip_live = I.interpret_prompt(
        "Rode", "Rodelu", "I'll go check on the crops for you.", [], [], "Day 1, 08:00", ["plaza", "field"], 8, deals=True
    )
    ip_legacy = I.interpret_prompt(
        "Rode", "Rodelu", "I'll go check on the crops for you.", [], [], "Day 1, 08:00", ["plaza", "field"], 8,
        deals=False, legacy=True,
    )
    errand_head = "Offering to go work, tend a field or woods, or run an errand on someone's behalf"
    errand_rule = '("I could go see to the field for you", "I\'ll check the woods") is chat, not promises of a visit.'
    assert errand_head in ip_live and errand_rule in ip_live
    assert errand_head not in ip_legacy and errand_rule not in ip_legacy

    # ANSWER_NOTE keeps schema budget <= SECTION_BUDGETS["schema"] and omits forbidden keys.
    for forbidden in ("tell", "gives", '"action"'):
        assert forbidden not in M.ANSWER_NOTE
    assert "Only thank or credit them for gifts or deeds recorded in your notes, not mere talk." in M.ANSWER_NOTE
    assert M.tokens(M.schema_text(answer=True)) <= M.SECTION_BUDGETS["schema"]
    heavy = M.schema_text(
        answer=True, gives=True, tell=True,
        states=[["A's message", "told"]],
        agenda=["what Bel owes me"],
        declare={"actions": True},
    )
    assert M.ANSWER_NOTE in heavy

    # Crash-resume parity across Day-1 work + Day-2 two-way promise in CORE_V2.
    line = "I'll see you at the plaza at 14:00 today."
    rd = _deal_read("promises", by="speaker", what="visit", quote=line)
    rd.update(where="the plaza", day="today", hour="14")

    def make_mind(dies_at=None):
        return Play153Mind(interprets={line: rd}, yesnos={"14:00": "yes"}, dies_at=dies_at)

    probe = persist.start(str(tmp_path / "probe"), 31, 25, make_mind(), "id", {}, days=2, **core_v2_stakes()).sim
    probe.run_until(48)
    wc = next(a for a in probe.state["agents"] if a["role"] == "woodcutter" and not a["asleep"])
    probe.step([{"kind": "possess", "agent": wc["id"]}])
    probe.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    probe.run_until(TICKS_PER_DAY + 52)
    other = next(
        a for a in probe.state["agents"]
        if a["id"] != wc["id"] and not a["asleep"] and a["place"] is not None
    )
    end_tick = TICKS_PER_DAY + 64
    schedule = {
        48: [{"kind": "possess", "agent": wc["id"]}],
        49: [{"kind": "act", "action": "go_to", "place": "woods"}],
        70: [{"kind": "act", "action": "work"}],
        TICKS_PER_DAY + 48: [{"kind": "act", "action": "go_to", "place": other["place"]}],
        TICKS_PER_DAY + 56: [{"kind": "act", "action": "say", "target": other["id"], "text": line}],
    }
    p_full, p_res = tmp_path / "full", tmp_path / "res"
    w1 = persist.start(str(p_full), 31, 25, make_mind(), "id", schedule, days=2, **core_v2_stakes())
    w1.advance(end_tick)
    w1.finish()

    wc_crash = persist.start(str(p_res), 31, 25, make_mind(dies_at=72), "id", schedule, days=2, **core_v2_stakes())
    with pytest.raises(RuntimeError, match="boom"):
        wc_crash.advance(end_tick)
    wc_crash.log.close()

    w2 = persist.resume(str(p_res), make_mind())
    w2.advance(end_tick)
    w2.finish()
    assert (p_res / "events.jsonl").read_bytes() == (p_full / "events.jsonl").read_bytes()
    assert w2.sim.state_hash() == w1.sim.state_hash()
    assert replay(w1.sim.events).state_hash() == w1.sim.state_hash()

    # Fixture isolation: no_engine_153 restores every Engine 152 constant and method cleanly.
    request.getfixturevalue("no_engine_153")
    from asiimov import sim_twoway as SW, sim_typed as ST

    assert "Do not thank them for" not in ST.NOTHING_CHANGES
    assert "ask for a clear time and amount" in SW.UNHELD_ANSWER["shape"]
    assert "Only thank or credit them" not in M.ANSWER_NOTE
    assert "never for mere offers" not in SL.TURN_HOOK_NOTE
    assert "is chat, not promises of a visit." not in I.interpret_prompt(
        "Rode", "Rodelu", "hi", [], [], "Day 1, 08:00", ["plaza"], 8, deals=True
    )
    assert SW._bed_for({"sleep_tick": 100, "id": 0}, 200, free_id=0) == 100
    assert w1.sim._player_source_work(w1.sim.state["agents"][0], {"do": "work"}) is False
    assert w1.sim._socialize_here(w1.sim.state["agents"][0], {"do": "socialize", "target": None}) is False
