"""Regression tests for Engine 151: gossip teller memory, family kin grounding, direct gift salience & market goods stock."""
import json

import pytest

from asiimov import acts, persist, sim_living as SL
from asiimov.invariants import Checker, living_violations, state_violations
from asiimov.minds import MindReply, StubMind
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim
from asiimov.world import core_v2_stakes
from test_coherent_presence_146 import _deal_read
from test_engine_148 import ScriptedMind
from test_engine_149 import _hold_at, _v2_world


def _possess_pair(check: Checker, sim: Sim, min_food: int = 0, min_coin: int = 0, min_peers: int = 1):
    """Find an awake adult pair standing together cleanly and possess the first without raw override edits."""
    t = sim.state["tick"]
    ag = sim.state["agents"]
    for a in ag:
        if a["role"] == "child" or a["asleep"] or a["place"] is None or a["sleep_tick"] <= t + 12:
            continue
        if a["inv"]["food"] < min_food or a["inv"]["coin"] < min_coin:
            continue
        peers = [
            o for o in ag if o["id"] != a["id"] and o["role"] != "child" and not o["asleep"]
            and o["place"] == a["place"] and o["route"] is None and o["sleep_tick"] > t + 12
        ]
        if len(peers) >= min_peers:
            assert check.step([{"kind": "possess", "agent": a["id"]}]) == []
            return a, peers[0]
    pytest.fail("no awake co-located pair found")


# ---------------------------------------------------------------------------
# Pillar 1: Gossip teller memory
# ---------------------------------------------------------------------------

def test_pass_records_note_with_teller_for_hop0_and_hop1_only(tmp_path):
    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=17, agents=25, possess=None)
    ag = sim.state["agents"]
    by, to, teller, listener = ag[11], ag[8], ag[13], ag[15]
    hop0 = {
        "id": 100, "origin": 100, "by": by["id"], "to": to["id"], "k": "said", "x": "",
        "quote": "Anything I should watch for on guard duty?", "about": [by["id"]],
        "from": by["id"], "tick": sim.state["tick"], "hops": 0,
        "what": f"{by['name']} said to me",
    }
    sim._met(teller, by["id"])
    sim._met(listener, by["id"])
    sim._pass(teller, listener, hop0, eid=101, relay=False)
    assert any(
        n.endswith(f"told {listener['name']} ({listener['role']}): {by['name']} said to me: \"{hop0['quote']}\"")
        for n in teller["recent"]
    )
    assert any(f"{teller['name']} told me:" in n for n in listener["recent"])

    # Passing a hop-1 claim also records what teller held and passed.
    hop1_claim = listener["claims"][-1]
    third = ag[24]
    sim._met(third, by["id"])
    sim._pass(listener, third, hop1_claim, eid=102, relay=False)
    assert any(
        f"told {third['name']} ({third['role']}): {hop1_claim['what']}" in n
        for n in listener["recent"]
    )


def test_pass_skips_teller_note_on_hearsay_and_relay_told(tmp_path):
    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=17, agents=25, possess=None)
    ag = sim.state["agents"]
    by, y, x = ag[11], ag[13], ag[15]
    sim._met(y, by["id"])
    sim._met(x, by["id"])
    # Hearsay: hops + 1 >= len(quote) -> hops >= 2 when quote lengths = [120, 60, 30]
    deep = {
        "id": 200, "origin": 200, "by": by["id"], "to": ag[8]["id"], "k": "said", "x": "",
        "quote": "I'm on guard.", "about": [by["id"]], "from": ag[5]["id"],
        "tick": sim.state["tick"], "hops": 2, "what": f"{by['name']} said to Someone",
    }
    y_before = len(y["recent"])
    sim._pass(y, x, deep, eid=201, relay=False)
    assert len(y["recent"]) == y_before
    assert any("heard people say:" in n for n in x["recent"])

    # Relay=True (`_told`) already logs teller's errand note and must not duplicate.
    c0 = {
        "id": 210, "origin": 210, "by": by["id"], "to": y["id"], "k": "said", "x": "",
        "quote": "Please tell them hello.", "about": [by["id"]], "from": by["id"],
        "tick": sim.state["tick"], "hops": 0, "what": f"{by['name']} said to me",
    }
    y.setdefault("claims", []).append(c0)
    tell_eid = sim._emit("tell", "rule", y["id"], {"to": x["id"], "claim": c0["id"], "for": by["id"], "day": 0}, [])
    y.setdefault("relays", []).append({"to": x["id"], "origin": c0["origin"], "for": by["id"],
                                       "event": tell_eid, "tick": sim.state["tick"]})
    y_before = len(y["recent"])
    sim._told(y, x, eid=211, relay=tell_eid)
    added = y["recent"][y_before:]
    assert len(added) == 1 and f"told {x['name']} what {by['name']} asked me to pass on" in added[0]
    assert not any(f"told {x['name']} ({x['role']}):" in n for n in added)


# ---------------------------------------------------------------------------
# Pillar 2: Household family grounding in known_words, _feel_block, _act_mind, _life_head
# ---------------------------------------------------------------------------

def test_known_words_and_feel_grounding_distinguish_household_kin(tmp_path):
    assert SL.known_words(0, kin=True) == "They are your family and you share a home."
    assert SL.known_words(1, kin=True) == "They are your family and you share a home; you have talked on one day."
    assert SL.known_words(3, kin=True) == "They are your family and you share a home; you have talked on 3 days."
    assert SL.known_words(0, kin=False) == "You have hardly talked with them."
    assert SL.known_words(1, kin=False) == "You have talked with them on one day."
    assert SL.known_words(3, kin=False) == "You have talked with them on 3 days."
    for n in (0, 1, 3):
        assert "of your family" not in SL.known_words(n, kin=True)

    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=17, agents=25, possess=None)
    ag = sim.state["agents"]
    a = ag[0]
    kin_id = next(m for m in sim.state["families"][a["family"]]["members"] if m != a["id"])
    non_kin_id = next(o["id"] for o in ag if o["family"] != a["family"])
    a["life"]["known"].pop(str(kin_id), None)
    a["life"]["known"].pop(str(non_kin_id), None)

    assert "They are your family and you share a home." in sim._feel_block(a, kin_id)
    assert "You have hardly talked with them." not in sim._feel_block(a, kin_id)
    assert "You have hardly talked with them." in sim._feel_block(a, non_kin_id)

    kin_mind = sim._act_mind(a, ag[kin_id])
    stranger_mind = sim._act_mind(a, ag[non_kin_id])
    assert "They are your family and you share a home." in kin_mind
    assert "of your family" not in kin_mind  # preserves test_acts_decide substring invariant
    assert "You have hardly talked with them." in stranger_mind


def test_life_head_tags_kin_and_lists_family_even_with_many_present(tmp_path):
    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=17, agents=25, possess=None)
    ag = sim.state["agents"]
    me = ag[0]
    fam_ids = [m for m in sim.state["families"][me["family"]]["members"] if m != me["id"]]
    assert fam_ids
    kin_a = ag[fam_ids[0]]
    _hold_at(sim, me["id"], "plaza", asleep=False)
    kin_a["place"], kin_a["route"], kin_a["asleep"] = "plaza", None, True
    others = [o for o in ag if o["id"] != me["id"] and o["id"] != kin_a["id"]][:14]
    for o in others:
        _hold_at(sim, o["id"], "plaza", asleep=False)
    occ = {"plaza": sorted(a["id"] for a in ag if a["place"] == "plaza")}
    view, _ = sim._view_life(me, occ)
    reordered = [p for p in view["present"] if p["id"] != kin_a["id"]] + [
        p for p in view["present"] if p["id"] == kin_a["id"]
    ]
    view["present"] = reordered
    head_sliced = sim._life_head(me, view)
    assert f"\nYour family: {', '.join(ag[k]['name'] for k in fam_ids)}." in head_sliced
    assert f"{kin_a['name']} ({kin_a['role']}, your family, asleep)" in sim._life_head(
        me, {**view, "present": [next(p for p in view["present"] if p["id"] == kin_a["id"])]}
    )
    non_kin_p = next(p for p in view["present"] if not p["kin"])
    assert ", your family" not in sim._life_head(me, {**view, "present": [non_kin_p]})


# ---------------------------------------------------------------------------
# Pillar 3: Direct player chip gift salience & guards
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["give_food", "give_coin", "offer"])
def test_direct_player_chip_gift_wakes_high_threshold_recipient(tmp_path, action):
    _, sim, check = _v2_world(
        tmp_path, ScriptedMind(), seed=17, agents=25, possess=None,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    me, recipient = _possess_pair(check, sim, min_food=1, min_coin=20)
    recipient["cognition"]["deliberation_threshold"] = 950
    recipient["occasion"] = None

    act = ({"kind": "act", "action": action, "target": recipient["id"], "give": {"food": 1}, "want": {}}
           if action == "offer" else {"kind": "act", "action": action, "target": recipient["id"]})
    n0 = len(sim.events)
    assert check.step([act]) == []
    for _ in range(3):
        assert check.step([]) == []
    trig = next(
        (e for e in sim.events[n0:]
         if e.kind == "trigger" and e.actor == recipient["id"] and e.data.get("kind") == "gift"),
        None,
    )
    assert trig is not None and trig.data["pressure"] == 950
    assert any(
        e.kind == "mind_turn" and e.actor == recipient["id"] and trig.id in e.parents
        for e in sim.events[n0:]
    )


def test_direct_player_gift_preserves_low_threshold_and_ignores_non_chip_cases(tmp_path):
    _, sim, check = _v2_world(
        tmp_path, ScriptedMind(), seed=17, agents=25, possess=None,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    me, recipient = _possess_pair(check, sim, min_food=3, min_coin=10, min_peers=5)
    recipient["cognition"]["deliberation_threshold"] = 0
    recipient["occasion"] = None
    recipient["noticed"] = {"day": sim.state["tick"] // TICKS_PER_DAY, "ids": [o["id"] for o in sim.state["agents"]]}
    expected_sal = 400 + recipient["traits"]["agreeableness"] // 4
    assert expected_sal < 750
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_food", "target": recipient["id"]}]) == []
    trig = next(
        (e for e in sim.events[n0:]
         if e.kind == "trigger" and e.actor == recipient["id"] and e.data.get("kind") == "gift"),
        None,
    )
    if trig is not None:
        assert trig.data["pressure"] == expected_sal
        assert recipient["occasion"] is None
    else:
        assert recipient["occasion"] is not None
        assert recipient["occasion"]["why"] == "gift" and recipient["occasion"]["salience"] == expected_sal

    # Typed speech gift (`mind_interpret`) must NOT trigger _direct_player_gift boost.
    t = sim.state["tick"]
    high = next(
        o for o in sim.state["agents"]
        if o["id"] not in (me["id"], recipient["id"]) and o["role"] != "child"
        and not o["asleep"] and o["place"] == me["place"] and o["route"] is None and o["sleep_tick"] > t + 8
    )
    high["cognition"]["deliberation_threshold"] = 950
    high["occasion"] = None
    gift_line = "Here, take 1 food."
    sim.mind = type("GiftM", (ScriptedMind,), {
        "decide": lambda self, req: (
            MindReply(json.dumps(_deal_read("gives", by="speaker", what="food", count="1", quote=gift_line)),
                      "script", {}, "stop")
            if req.kind == "interpret" and gift_line in req.prompt else ScriptedMind.decide(self, req)
        )
    })()
    n1 = len(sim.events)
    assert check.step([{"kind": "act", "action": "say", "target": high["id"], "text": gift_line}]) == []
    for _ in range(3):
        assert check.step([]) == []
    gift_rec = next(
        e for e in sim.events[n1:]
        if e.kind == "receipt" and e.actor == me["id"] and e.data.get("action") == "give_food"
    )
    assert sim._direct_player_gift("gift", me["id"], gift_rec.id) is False
    assert not any(
        e.kind == "trigger" and e.actor == high["id"] and e.data.get("kind") == "gift"
        for e in sim.events[n1:]
    )

    # Pending `spoken` occasion stays protected even for direct chip gift.
    spoken_rec = next(
        (o for o in sim.state["agents"]
         if o["id"] not in (me["id"], recipient["id"], high["id"]) and o["role"] != "child"
         and not o["asleep"] and o["place"] == me["place"] and o["route"] is None and o["sleep_tick"] > t + 8),
        None,
    )
    assert spoken_rec is not None
    spoken_rec["cognition"]["deliberation_threshold"] = 950
    spoken_rec["occasion"] = {"why": "spoken", "salience": 500, "who": me["id"], "event": 0,
                              "detail": "hi", "tick": sim.state["tick"]}
    n2 = len(sim.events)
    assert check.step([{"kind": "act", "action": "give_food", "target": spoken_rec["id"]}]) == []
    assert any(
        e.kind == "mind_answer" and e.actor == spoken_rec["id"]
        for e in sim.events[n2:]
    )
    assert any(
        e.kind == "reply" and e.actor == spoken_rec["id"] and e.data.get("with") == me["id"]
        for e in sim.events[n2:]
    )
    assert not any(
        e.kind == "trigger" and e.actor == spoken_rec["id"] and e.data.get("kind") == "gift"
        for e in sim.events[n2:]
    )

    # NPC-to-NPC gift & non-living world leave salience unboosted.
    other_giver = recipient
    other_giver["inv"]["food"] = max(3, other_giver["inv"]["food"])
    high["occasion"] = None
    turn_id = sim._emit("mind_turn", "rule", other_giver["id"], {"kind": "turn", "attempt": 13}, [])
    sim._give(other_giver, high, "give_food", turn_id, n=1)
    assert high["occasion"] is None

    plain = Sim(1, 10, StubMind())
    p_me, p_other = plain.state["agents"][0], plain.state["agents"][1]
    plain.step([{"kind": "possess", "agent": p_me["id"]}])
    assert plain.state["player"]["agent"] == p_me["id"] and plain._life() is None
    assert sim._direct_player_gift("gift", 0, None) is False
    act_e = plain._emit("act", "player", p_me["id"], {"action": "give_food", "target": p_other["id"]})
    rec_e = plain._receipt(p_me, act_e, "give_food", True, "gave", extra={"to": p_other["id"], "food": 1})
    assert plain._direct_player_gift("gift", p_me["id"], rec_e) is False


# ---------------------------------------------------------------------------
# Pillar 4: Market stall goods stock & role usage in prompts
# ---------------------------------------------------------------------------

def test_market_stall_line_and_here_budget_all_kinds(tmp_path):
    _, sim, _ = _v2_world(
        tmp_path, ScriptedMind(), seed=17, agents=25, possess=None,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    ag = sim.state["agents"]
    kaluan = ag[5]
    _hold_at(sim, kaluan["id"], "market")
    for o in ag:
        if o["id"] != kaluan["id"]:
            _hold_at(sim, o["id"], "market")
    sim.state["goods_stall"]["tools"]["stock"] = 1
    sim.state["goods_stall"]["remedy"]["stock"] = 13
    sim.state["goods_stall"]["wood"]["stock"] = 22
    occ = {"market": sorted(a["id"] for a in ag if a["place"] == "market")}
    view = sim._view(kaluan, occ)
    line = sim._market_stall_line(view)
    assert "food at" in line
    assert "1 tool at" in line and "1 tools at" not in line
    assert "13 remedies at" in line and "22 wood at" in line
    assert sim._market_stall_line({**view}) == line
    no_mkt = dict(view)
    no_mkt.pop("market_food", None)
    assert sim._market_stall_line(no_mkt) == ""

    cases = [
        ("answer", " Hello.", sim._answer_goods_free(kaluan), view),
        ("plan", "", 0, view),
        ("reflect", "", 0, view),
        ("deliberate", "", 0, {**view, "offer": sim._offer(kaluan, view)}),
    ]
    for kind, tail, free, v in cases:
        with_stall = sim._situation(kaluan, json.loads(json.dumps(v)), kind, tail, free=free)
        assert "1 tool at" in with_stall and "13 remedies at" in with_stall
        saved_stall = sim.state.pop("goods_stall")
        food_only = sim._situation(kaluan, json.loads(json.dumps(v)), kind, tail, free=free)
        sim.state["goods_stall"] = saved_stall
        assert "remedies at" not in food_only
        shown_with = with_stall.split("Here: ")[1].split(".")[0]
        shown_without = food_only.split("Here: ")[1].split(".")[0]
        assert shown_with == shown_without
        if kind in ("plan", "reflect"):
            assert " others" in shown_without  # confirms budget was actively constraining Here:


def test_decide_prompt_shows_stall_stock_only_at_market_and_role_usage_within_lint_contract(tmp_path):
    _, sim, _ = _v2_world(
        tmp_path, ScriptedMind(), seed=17, agents=25, possess=0,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    ag = sim.state["agents"]
    me = ag[0]
    trader = next(a for a in ag if a["id"] != me["id"] and a["role"] == "trader")
    crafter = next(a for a in ag if a["id"] != me["id"] and a["role"] == "crafter")
    guard = next(a for a in ag if a["id"] != me["id"] and a["role"] == "guard")
    healer = {**trader, "role": "healer", "place": "plaza"}

    sim.state["goods_stall"]["tools"]["stock"] = 1
    sim.state["goods_stall"]["remedy"]["stock"] = 0
    rec_tools = {
        "act": "offers_sale", "by": "speaker", "what": "tools", "count": "1",
        "price": "2", "back": "coin", "back_what": "not said", "back_count": "not said",
        "when": "now", "day": "not said", "hour": "not said", "where": "not said", "sure": "clear",
    }
    rec_rem = {**rec_tools, "what": "remedy"}

    trader["place"] = "market"
    p_trader_mkt, _ = sim._decide_prompt(trader, me, None, None, [True, False], rec_tools)
    assert f"1 tool costs {sim._good_price('tools')} coin at the stall." in p_trader_mkt
    assert "The stall has 1 tool in stock." in p_trader_mkt
    assert "The stall has 1 tools" not in p_trader_mkt
    assert "You use tools at work." in p_trader_mkt
    assert not acts.prompt_faults(p_trader_mkt, rec_tools, me["name"], trader["name"], "Buy my tool for 2 coin?")

    sim.state["goods_stall"]["tools"]["stock"] = 13
    p_trader_mkt13, _ = sim._decide_prompt(trader, me, None, None, [True, False], rec_tools)
    assert "The stall has 13 tools in stock." in p_trader_mkt13

    trader["place"] = "plaza"
    p_trader_plaza, _ = sim._decide_prompt(trader, me, None, None, [True, False], rec_tools)
    assert f"1 tool costs {sim._good_price('tools')} coin at the stall." in p_trader_plaza
    assert "The stall has" not in p_trader_plaza
    assert "You use tools at work." in p_trader_plaza

    crafter["place"] = "market"
    p_crafter, _ = sim._decide_prompt(crafter, me, None, None, [True, False], rec_tools)
    assert "The stall has 13 tools in stock." in p_crafter
    assert "You make tools." in p_crafter

    guard["place"] = "market"
    p_guard_tools, _ = sim._decide_prompt(guard, me, None, None, [True, False], rec_tools)
    assert "The stall has 13 tools in stock." in p_guard_tools
    assert "You do not use tools at work." in p_guard_tools

    guard["place"] = "market"
    p_guard_rem, _ = sim._decide_prompt(guard, me, None, None, [True, False], rec_rem)
    assert "The stall has no remedies in stock." in p_guard_rem
    assert "You make" not in p_guard_rem

    healer["place"] = "plaza"
    p_healer_plaza, _ = sim._decide_prompt(healer, me, None, None, [True, False], rec_rem)
    assert "The stall has" not in p_healer_plaza
    assert "You make remedies." in p_healer_plaza


# ---------------------------------------------------------------------------
# End-to-end no_engine_151 & replay / crash-resume parity
# ---------------------------------------------------------------------------

def test_no_engine_151_restores_legacy_behavior(tmp_path, request):
    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=17, agents=25, possess=None)
    request.getfixturevalue("no_engine_151")
    ag = sim.state["agents"]
    a = ag[0]
    kin_id = next(m for m in sim.state["families"][a["family"]]["members"] if m != a["id"])
    a["life"]["known"].pop(str(kin_id), None)
    assert SL.known_words(0, kin=True) == "You have hardly talked with them."
    view, _ = sim._view_life(a, sim._occupancy)
    assert "\nYour family:" not in sim._life_head(a, view)
    assert sim._market_stall_line({"market_food": 10}) == f" The market has 10 food at {sim._price()} coin."


def test_engine_151_replay_and_persist_resume_byte_identical(tmp_path):
    p_full = tmp_path / "full"
    p_res = tmp_path / "resumed"
    tool_line = "Would you buy 1 tool for 2 coin?"

    def make_mind(dies_at=None):
        class ControlledMind(ScriptedMind):
            def decide(self, req):
                if dies_at is not None and req.tick >= dies_at:
                    raise RuntimeError("boom")
                if req.kind == "interpret" and tool_line in req.prompt:
                    return MindReply(json.dumps(_deal_read(
                        "offers_sale", by="speaker", what="tools", count="1", price="2",
                        back_what="not said", quote=tool_line)), "script", {}, "stop")
                return super().decide(req)

        return ControlledMind(answers_by_line={
            tool_line: {"says": "Two coins is too steep when the stall has them for less.", "next": "carry_on"},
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
        t0 + 1: [{"kind": "act", "action": "give_food", "target": other_id}],
        t0 + 4: [{"kind": "act", "action": "say", "target": other_id, "text": tool_line}],
    }

    w1 = persist.start(str(p_full), 1, 15, make_mind(), "id", schedule, days=3, **core_v2_stakes(talk_declare=True))
    check = Checker(w1.sim)
    while w1.sim.state["tick"] < end_tick:
        t = w1.sim.state["tick"]
        check.before(schedule.get(t, []))
        w1.advance(t + 1)
        assert check.after() == []
    w1.finish()
    assert w1.sim.events[0].data["engine"] == ENGINE_VERSION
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
