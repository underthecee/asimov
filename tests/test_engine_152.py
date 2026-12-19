"""Regression tests for Engine 152: circular make-work-real economy in CORE_V2, Day-1 hooks,
compound offer guard, worn-tool memory notes, and web_play Observer sickness tracking."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from asiimov import goods as G, interpret as I, live, memory as M, persist, sim_living as SL, world
from asiimov.invariants import Checker, living_violations, state_violations, wants_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim
from asiimov.world import CORE_V2, PRESETS, SANDBOX, core_v2_stakes
from test_coherent_presence_146 import _deal_read
from test_engine_148 import ScriptedMind
from test_engine_149 import _hold_at, _v2_world

ROOT = Path(__file__).resolve().parent.parent


def _load_web_play():
    spec = importlib.util.spec_from_file_location("web_play_152", ROOT / "scripts" / "web_play.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# 1. Circular economy activation in CORE_V2 & _goods_role_line truth
# ---------------------------------------------------------------------------

def test_core_v2_enables_circular_economy_while_sandbox_unchanged(tmp_path):
    for key in ("goods_work", "goods_wear", "goods_split", "goods_side"):
        assert CORE_V2[key] is True
        assert key not in SANDBOX
        assert getattr(PRESETS["core-v2"], key) is True
        assert getattr(PRESETS["sandbox"], key) is False

    stakes = core_v2_stakes()
    g = stakes["goods"]
    assert set(g["work"]["sources"]) == {"tree", "plot"}
    assert set(g["wear"]) == {"hoe", "axe"}
    assert g["split"] == {"tools": ["hoe", "axe"]}
    assert g["side"] == 1
    assert set(g["items"]) == {"wood", "hoe", "axe", "remedy"}
    assert g["items"]["wood"]["price"] == 3 and g["items"]["wood"]["maker"] == "woodcutter"
    assert g["items"]["hoe"]["price"] == 5 and g["items"]["axe"]["price"] == 5

    sim = persist.start(str(tmp_path / "c"), 31, 25, StubMind(), "id", {}, days=1, **stakes).sim
    roles = {a["role"] for a in sim.state["agents"]}
    assert "woodcutter" in roles
    assert "tree" in {s["kind"] for s in sim.state["sources"]["list"]}
    assert "plot" in {s["kind"] for s in sim.state["sources"]["list"]}


def test_goods_role_line_wear_and_non_wear_parity(tmp_path):
    sim = persist.start(str(tmp_path / "wear"), 31, 25, StubMind(), "id", {}, days=1, **core_v2_stakes()).sim
    by_role = {}
    for a in sim.state["agents"]:
        by_role.setdefault(a["role"], a)

    assert "As a crafter, you make axe/hoe from wood, not other trades' goods." in sim._goods_role_line(by_role["crafter"])
    assert (
        "As a woodcutter, you make wood, not other trades' goods;"
        " you keep axe in your pack (wears out with work, lasts several days)."
    ) in sim._goods_role_line(by_role["woodcutter"])
    assert (
        "As a farmer, you make no goods; you keep hoe in your pack (wears out with work, never handed to makers)."
    ) in sim._goods_role_line(by_role["farmer"])

    # When wear is off, wording stays identical to pre-152 phrasing.
    legacy = persist.start(
        str(tmp_path / "nowear"), 17, 25, StubMind(), "id", {}, days=1,
        **core_v2_stakes(goods_work=False, goods_wear=False, goods_split=False, goods_side=False),
    ).sim
    leg_roles = {}
    for a in legacy.state["agents"]:
        leg_roles.setdefault(a["role"], a)
    assert "As a crafter, you make tools, not other trades' goods; you keep wood in your pack (used automatically at work)." in legacy._goods_role_line(leg_roles["crafter"])
    assert "wears out with work" not in legacy._goods_role_line(leg_roles["farmer"])


# ---------------------------------------------------------------------------
# 2. _current_concerns grounding & exact Here: budget reservation
# ---------------------------------------------------------------------------

def test_current_concerns_grounding_and_here_room_reservation(tmp_path):
    _, sim, _ = _v2_world(tmp_path, ScriptedMind(), seed=31, agents=25, possess=None)
    ag = sim.state["agents"]
    farmer = next(a for a in ag if a["role"] == "farmer" and len(sim.state["families"][a["family"]]["members"]) > 1)
    kin_id = next(m for m in sim.state["families"][farmer["family"]]["members"] if m != farmer["id"])
    neighbor = next(a for a in ag if a["family"] != farmer["family"])

    sk = sim.state["sick"]
    saved_ill, saved_news = dict(sk["ill"]), dict(sk.get("news", {}))

    # Self sick (undosed then dosed) + lacking hoe + market-only stall shortage.
    saved_dosed = dict(sk.get("dosed", {}))
    sk.setdefault("dosed", {}).pop(str(farmer["id"]), None)
    sk["ill"] = {str(farmer["id"]): sim.state["tick"] + 100}
    farmer["inv"]["hoe"] = 0
    _hold_at(sim, farmer["id"], "market")
    sim.state["goods_stall"]["remedy"]["stock"] = 0
    concerns_self = sim._current_concerns(farmer)
    assert "You are sick (a remedy helps you recover sooner)." in concerns_self
    assert "You lack hoes for work (working at half pace)." in concerns_self
    assert "The goods stall is short on remedies." in concerns_self
    sk["dosed"][str(farmer["id"])] = sim.state["tick"]
    assert "You are sick (already took a remedy, still recovering)." in sim._current_concerns(farmer)
    sk["dosed"].pop(str(farmer["id"]), None)

    # Away from market, stall shortages are omitted; family sick (undosed & dosed) & low wear are grounded.
    _hold_at(sim, farmer["id"], "plaza")
    sk["ill"] = {str(kin_id): sim.state["tick"] + 100}
    sk["dosed"].pop(str(kin_id), None)
    farmer["inv"]["hoe"] = 1
    farmer.setdefault("wear", {})["hoe"] = G.SPLIT_WEAR["hoe"]["lasts"] * G.EFFORT * 3 // 4
    concerns_kin = sim._current_concerns(farmer)
    assert f"{ag[kin_id]['name']} in your family is sick (a remedy helps them recover sooner)." in concerns_kin
    assert "Your hoe is nearly worn out." in concerns_kin
    assert "The goods stall is short" not in concerns_kin
    sk["dosed"][str(kin_id)] = sim.state["tick"]
    assert f"{ag[kin_id]['name']} in your family is sick (already took a remedy, still recovering)." in sim._current_concerns(farmer)
    sk["dosed"].pop(str(kin_id), None)

    # Neighbor sick via news when neither self nor family is sick.
    sk["ill"] = {str(neighbor["id"]): sim.state["tick"] + 100}
    sk.setdefault("news", {})[str(farmer["id"])] = {str(neighbor["id"]): 1}
    assert f"You heard {neighbor['name']} is sick." in sim._current_concerns(farmer)

    # Restore sickness/wear cleanly and verify exact Here: reservation across all 4 prompt kinds.
    farmer["wear"]["hoe"] = 0
    farmer["inv"]["hoe"] = 0
    sk["ill"] = {str(kin_id): sim.state["tick"] + 100}
    _hold_at(sim, farmer["id"], "market")
    for o in ag:
        if o["id"] != farmer["id"]:
            _hold_at(sim, o["id"], "market")
    occ = {"market": sorted(a["id"] for a in ag if a["place"] == "market")}
    view = sim._view(farmer, occ)
    cases = [
        ("answer", " Hello.", sim._answer_goods_free(farmer), view),
        ("plan", "", 0, view),
        ("reflect", "", 0, view),
        ("deliberate", "", 0, {**view, "offer": sim._offer(farmer, view)}),
    ]
    for kind, tail, free, v in cases:
        with_concerns = sim._situation(farmer, json.loads(json.dumps(v)), kind, tail, free=free)
        saved = sim.state.get("sick"), farmer["inv"]["hoe"]
        sk["ill"], sk["news"], farmer["inv"]["hoe"] = {}, {}, 1
        sim.state["goods_stall"]["remedy"]["stock"] = 3
        without_concerns = sim._situation(farmer, json.loads(json.dumps(v)), kind, tail, free=free)
        sk["ill"], farmer["inv"]["hoe"] = saved[0], saved[1]
        sim.state["goods_stall"]["remedy"]["stock"] = 0
        shown_with = with_concerns.split("Here: ")[1].split(".")[0]
        shown_without = without_concerns.split("Here: ")[1].split(".")[0]
        assert shown_with == shown_without

    sk["ill"], sk["news"], sk["dosed"] = saved_ill, saved_news, saved_dosed

    # _turn_request also embeds _current_concerns and TURN_HOOK_NOTE.
    farmer["inv"]["hoe"] = 0
    sim._maybe_turn(farmer, occ)
    assert sim.lives
    turn_prompt = sim.lives[-1][1].prompt
    assert SL.TURN_HOOK_NOTE in turn_prompt
    assert "You lack hoes for work" in turn_prompt


# ---------------------------------------------------------------------------
# 3. Proactive SICK_KIN & LACK_GOOD wants + invariants
# ---------------------------------------------------------------------------

def test_sick_kin_and_lack_good_wants_fire_and_validate(tmp_path):
    sim = persist.start(str(tmp_path / "wants"), 31, 25, StubMind(), "id", {}, days=3,
                        **core_v2_stakes(living_who=0)).sim
    check = Checker(sim)
    while sim.state["tick"] < 50:
        assert check.step() == []

    ag = sim.state["agents"]
    sk = sim.state["sick"]
    sick_id = int(next(iter(sk["ill"])))
    fam_adults = [
        ag[m] for m in sim.state["families"][ag[sick_id]["family"]]["members"]
        if m != sick_id and ag[m]["role"] not in ("child", "elder")
    ]
    assert fam_adults
    helper = next((a for a in fam_adults if a["role"] == "trader" and not a["asleep"]), fam_adults[0])
    for m in sim.state["families"][ag[sick_id]["family"]]["members"]:
        ag[m]["inv"]["remedy"] = 0
    for g in ("wood", "hoe", "axe"):
        if g in helper["inv"]:
            helper["inv"][g] = max(helper["inv"][g], 5)
    helper["life"]["raised"] = {}
    helper["place"], helper["route"], helper["activity"] = "market", None, "socialize"
    occ = {"market": [helper["id"]]}
    pressed = lambda key, since=-10**9: (
        sim.state["tick"] - max(helper["life"]["raised"].get(key, -10**9), since) >= sim._life()["press"]
    )

    # Dosed sick kin does not trigger SICK_KIN; undosed sick kin with no remedy triggers it cleanly.
    assert not any(h[3]["kind"] == SL.SICK_KIN for h in sim._want_hooks(helper, occ, pressed, idle=True))
    sk.get("dosed", {}).pop(str(sick_id), None)
    hooks = sim._want_hooks(helper, occ, pressed, idle=True)
    sick_hook = next(h for h in hooks if h[3]["kind"] == SL.SICK_KIN)
    want = sick_hook[3]
    assert want["who"] == sick_id and want["cites"] == sk["src"][str(sick_id)]
    assert want["pressure"] == 550 + helper["need_weights"]["kin_care"]

    # When household already holds a remedy (or member is dosed), SICK_KIN does not fire.
    helper["inv"]["remedy"] = 1
    assert not any(h[3]["kind"] == SL.SICK_KIN for h in sim._want_hooks(helper, occ, pressed, idle=True))
    helper["inv"]["remedy"] = 0

    # Child never fires SICK_KIN or LACK_GOOD.
    child = next(a for a in ag if a["role"] == "child")
    assert sim._want_hooks(child, occ, lambda *a, **kw: True, idle=True) == []

    # LACK_GOOD fires ONLY when awake company is present (not alone).
    woodcutter = next(a for a in ag if a["role"] == "woodcutter")
    woodcutter["inv"]["axe"] = 0
    woodcutter["life"]["raised"] = {}
    wc_pressed = lambda key, since=-10**9: (
        sim.state["tick"] - max(woodcutter["life"]["raised"].get(key, -10**9), since) >= sim._life()["press"]
    )
    woodcutter["place"], woodcutter["route"], woodcutter["asleep"] = "woods", None, False
    alone_occ = {"woods": [woodcutter["id"]]}
    assert not any(h[3]["kind"] == SL.LACK_GOOD for h in sim._want_hooks(woodcutter, alone_occ, wc_pressed, idle=True))

    companion = next(a for a in ag if a["id"] != woodcutter["id"] and a["role"] != "child")
    companion["place"], companion["route"], companion["asleep"] = "woods", None, False
    comp_occ = {"woods": [woodcutter["id"], companion["id"]]}
    lack_hook = next(h for h in sim._want_hooks(woodcutter, comp_occ, wc_pressed, idle=True) if h[3]["kind"] == SL.LACK_GOOD)
    assert lack_hook[3]["key"] == "lack_good:axe" and lack_hook[3]["who"] is None
    assert lack_hook[3]["pressure"] == 450 + woodcutter["need_weights"]["wealth"]

    # Real step triggers pass Checker + wants_violations + press cooldown, and forged events fail wants_violations.
    ag[sick_id]["plan"] = [{"activity": "socialize", "start_h": 0, "end_h": 24}]
    ag[sick_id]["activity"] = "socialize"
    ag[sick_id]["place"], ag[sick_id]["route"], ag[sick_id]["asleep"] = "plaza", None, False
    ag[sick_id]["sleep_tick"] = sim.state["tick"] + 40
    for actor in (helper, woodcutter, companion):
        actor["plan"] = [{"activity": "socialize", "start_h": 0, "end_h": 24}]
        actor["activity"] = "socialize"
        actor["place"], actor["route"] = "plaza", None
        actor["intent"] = None
        actor["inv"]["food"] = max(actor["inv"]["food"], 3)
        actor["needs"]["hunger"] = 0
        actor["needs"]["fatigue"] = 0
        actor["needs"]["loneliness"] = 0
        actor["life"]["next_turn"] = 0
        actor["life"]["spoke_at"] = -TICKS_PER_DAY
        actor["life"]["arrived"] = None
        actor["asleep"] = False
        actor["sleep_tick"] = sim.state["tick"] + 40
        actor["override"] = None
    assert check.step() == []
    fired = [e for e in sim.events if e.kind == "trigger" and e.data.get("kind") in (SL.SICK_KIN, SL.LACK_GOOD)]
    assert any(e.data["kind"] == SL.SICK_KIN for e in fired)
    assert any(e.data["kind"] == SL.LACK_GOOD for e in fired)
    assert wants_violations(sim) == []
    assert check.step() == []  # immediate next tick respects press cooldown
    assert wants_violations(sim) == []

    # Negative check: wants_violations catches forged SICK_KIN / LACK_GOOD triggers.
    bad_sick = next(e for e in fired if e.data["kind"] == SL.SICK_KIN) if any(e.data["kind"] == SL.SICK_KIN for e in fired) else None
    if bad_sick is not None:
        orig_cites = bad_sick.data["cites"]
        bad_sick.data["cites"] = None
        assert wants_violations(sim)
        bad_sick.data["cites"] = orig_cites
        assert wants_violations(sim) == []


# ---------------------------------------------------------------------------
# 4. Worn-tool memory notes (no daily work spam) & compound offer / schema notes
# ---------------------------------------------------------------------------

def test_worn_tool_memory_note_only_on_wear_not_daily_use(tmp_path):
    _, sim, _ = _v2_world(tmp_path / "wear", ScriptedMind(), seed=31, agents=25, possess=None)
    ag = sim.state["agents"]
    farmer = next(a for a in ag if a["role"] == "farmer" and a["inv"]["hoe"] > 0)
    wc = next(a for a in ag if a["role"] == "woodcutter" and a["inv"]["axe"] > 0)

    n0 = len(sim.events)
    farmer.setdefault("wear", {})["hoe"] = G.SPLIT_WEAR["hoe"]["lasts"] * G.EFFORT - G.EFFORT
    sim._wear_unit(farmer, G.EFFORT)
    assert any(e.kind == "spent" and e.actor == farmer["id"] and e.data.get("on") == "worn" for e in sim.events[n0:])
    assert any("my hoe wore out while working" in r for r in farmer["recent"])

    wc.setdefault("wear", {})["axe"] = G.SPLIT_WEAR["axe"]["lasts"] * G.EFFORT - G.EFFORT
    sim._wear_unit(wc, G.EFFORT)
    assert any("my axe wore out while working" in r for r in wc["recent"])

    # In a non-wear goods world, daily _use_inputs does NOT spam "used 1 tool at work" into recent.
    _, legacy_sim, _ = _v2_world(
        tmp_path / "nowear", ScriptedMind(), seed=17, agents=25, possess=None,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    leg_farmer = next(a for a in legacy_sim.state["agents"] if a["role"] == "farmer" and a["inv"]["tools"] > 0)
    before_notes = list(leg_farmer["recent"])
    leg_farmer["inuse"] = {}
    legacy_sim._use_inputs(leg_farmer)
    assert leg_farmer["recent"] == before_notes


def test_compound_offer_guard_answer_note_budget_and_turn_hook_note(tmp_path, monkeypatch):
    args = ("Bane", "Rode", "Deal idea: my 3 wood for 1 hoe plus 3 coin. Fair?", [], [], "Day 1, 08:00", ["plaza"], 8)
    monkeypatch.setattr(I, "READ_PLUS", False)  # 152's guard, as 156 says it
    assert 'use offers_sale or offers_trade with what="something else"' in I.interpret_prompt(*args, deals=True)
    monkeypatch.setattr(I, "READ_PLUS", True)  # Engine 157 (P1-2, test_two_goods): a good for a good and some coin is
    p = I.interpret_prompt(*args, deals=True)  # held, the coin as the trade's price
    assert 'use offers_trade with that coin as price' in p and 'offers_trade with what="something else"' not in p

    for forbidden in ("tell", "gives", '"action"'):
        assert forbidden not in M.ANSWER_NOTE
    heavy = M.schema_text(
        answer=True, gives=True, tell=True,
        states=[["A's message", "told"]],
        agenda=["what Bel owes me"],
        declare={"actions": True},
    )
    assert M.ANSWER_NOTE in heavy
    assert M.tokens(M.schema_text(answer=True)) <= M.SECTION_BUDGETS["schema"]

    turn_how = SL.how("turn", wait=False, aims=True, keep=False, on=("mine", "theirs"))
    dawn_how = SL.how("dawn", wait=False)
    assert SL.TURN_HOOK_NOTE in turn_how
    assert SL.TURN_HOOK_NOTE not in dawn_how


# ---------------------------------------------------------------------------
# 5. Web Observer sick/kin_sick & woodcutter ROLE_TINT parity
# ---------------------------------------------------------------------------

def test_web_play_observer_sick_tracking_and_woodcutter_tint():
    wp = _load_web_play()
    web_src = (ROOT / "scripts" / "web_play.py").read_text()
    art_src = (ROOT / "client" / "godot" / "scripts" / "art.gd").read_text()
    assert 'woodcutter: "#59a66b"' in web_src
    assert '"woodcutter": Color(0.35, 0.65, 0.42)' in art_src
    assert re.search(r'"woodcutter": Color\(0\.35, 0\.65, 0\.42\)', art_src)

    ob = wp.Observer("ws://x/", None)
    fams = [{"id": 0, "surname": "Reed", "home": "home_0", "members": [0, 1]},
            {"id": 1, "surname": "Moss", "home": "home_1", "members": [2, 3]}]
    agents = [{"id": i, "name": n, "role": r, "family": i // 2, "traits": {"openness": 900}}
              for i, (n, r) in enumerate((("Ann Reed", "farmer"), ("Bo Reed", "woodcutter"),
                                          ("Cy Moss", "trader"), ("Di Moss", "healer")))]
    ob.feed(json.dumps({"type": "welcome", "view_tick": 48, "paused": True, "tps": 1.0, "engine": 152,
                        "world": {"ticks_per_day": 144, "population": {"families": fams, "agents": agents}}}).encode())
    ob.feed(json.dumps({"type": "tick", "tick": 47, "events": [
        {"id": 10, "tick": 36, "kind": "sick", "origin": "chance", "actor": 0, "data": {"agent": 0}},
    ], "view": {"tick": 48, "agents": [
        {"id": i, "place": "plaza", "asleep": False, "activity": "idle", "pos": [0, 0], "route": None}
        for i in range(4)
    ]}}).encode())
    assert 0 in ob.sick
    ann = ob.situation(0, 48)
    bo = ob.situation(1, 48)
    assert "sick" in ann["tags"] and "sick today" in ann["facts"]
    assert "remedy helps you recover sooner" in ann["you"]
    assert "kin_sick" in bo["tags"] and "Ann Reed in their family is sick" in bo["facts"]
    assert "Ann Reed in your family is sick — a remedy helps them recover sooner." in bo["you"]
    sugg_ids = [s["id"] for s in ob.suggested(48, None, None)]
    assert 0 in sugg_ids and 1 in sugg_ids

    # Once dosed (spent on sick), Observer stops suggesting another remedy while still tracking sickness.
    ob.feed(json.dumps({"type": "events", "events": [
        {"id": 11, "tick": 49, "kind": "spent", "origin": "rule", "actor": 0, "data": {"goods": {"remedy": 1}, "on": "sick"}},
    ]}).encode())
    assert 0 in ob.dosed and 0 in ob.sick
    assert "You're sick and still recovering." in ob.situation(0, 49)["you"]
    assert "Ann Reed in your family is sick and still recovering." in ob.situation(1, 49)["you"]

    ob.feed(json.dumps({"type": "events", "events": [
        {"id": 12, "tick": 96, "kind": "recover", "origin": "rule", "actor": 0, "data": {"agent": 0}},
    ]}).encode())
    assert 0 not in ob.sick and 0 not in ob.dosed
    assert "sick" not in ob.situation(0, 96)["tags"] and "kin_sick" not in ob.situation(1, 96)["tags"]

    # Multiple sick kin prioritize an undosed relative over a dosed one (even with lower id).
    ob2 = wp.Observer("ws://x/", None)
    fams2 = [{"id": 0, "surname": "Reed", "home": "home_0", "members": [0, 1, 2]}]
    agents2 = [{"id": i, "name": n, "role": "farmer", "family": 0, "traits": {"openness": 900}}
               for i, n in enumerate(("Ann Reed", "Bo Reed", "Cam Reed"))]
    ob2.feed(json.dumps({"type": "welcome", "view_tick": 48, "paused": True, "tps": 1.0, "engine": 152,
                         "world": {"ticks_per_day": 144, "population": {"families": fams2, "agents": agents2}}}).encode())
    ob2.feed(json.dumps({"type": "tick", "tick": 48, "events": [
        {"id": 1, "tick": 36, "kind": "sick", "origin": "chance", "actor": 0, "data": {"agent": 0}},
        {"id": 2, "tick": 37, "kind": "sick", "origin": "chance", "actor": 2, "data": {"agent": 2}},
        {"id": 3, "tick": 38, "kind": "spent", "origin": "rule", "actor": 0, "data": {"goods": {"remedy": 1}, "on": "sick"}},
    ], "view": {"tick": 48, "agents": [
        {"id": i, "place": "plaza", "asleep": False, "activity": "idle", "pos": [0, 0], "route": None}
        for i in range(3)
    ]}}).encode())
    assert "Cam Reed in your family is sick — a remedy helps them recover sooner." in ob2.situation(1, 48)["you"]


# ---------------------------------------------------------------------------
# 6. seed=31 organic Day-1 checks, full replay/crash-resume & no_engine_152
# ---------------------------------------------------------------------------

def test_seed_31_core_v2_has_all_roles_and_day1_sickness(tmp_path):
    run = persist.start(str(tmp_path), 31, 25, StubMind(), "id", {}, days=2, **core_v2_stakes(living_who=0))
    sim = run.sim
    check = Checker(sim)
    roles = {a["role"] for a in sim.state["agents"]}
    assert roles == {"farmer", "woodcutter", "guard", "trader", "crafter", "healer", "elder", "child"}
    for _ in range(2 * TICKS_PER_DAY):
        assert check.step() == []
    run.finish()
    assert any(e.kind == "sick" and e.tick == 36 for e in sim.events)
    assert state_violations(sim) == []
    assert living_violations(sim) == []
    assert wants_violations(sim) == []


def test_engine_152_replay_crash_resume_and_no_engine_152_restores(tmp_path, request):
    compound_line = "Deal idea: my 3 wood for 1 hoe plus 3 coin. Fair?"
    p_full = tmp_path / "full"
    p_res = tmp_path / "resumed"

    def make_mind(dies_at=None):
        class ControlledMind(ScriptedMind):
            def decide(self, req):
                if dies_at is not None and req.tick >= dies_at:
                    raise RuntimeError("boom")
                if req.kind == "interpret" and compound_line in req.prompt:
                    return MindReply(json.dumps(_deal_read(
                        "offers_trade", by="speaker", what="something else", count="3",
                        back_what="hoe", quote=compound_line)), "script", {}, "stop")
                return super().decide(req)

        return ControlledMind(answers_by_line={
            compound_line: {"says": "One item or coin price at a time, please.", "next": "carry_on"},
        })

    probe = persist.start(str(tmp_path / "probe"), 31, 25, make_mind(), "id", {}, days=2, **core_v2_stakes()).sim
    probe.run_until(48)
    pair = None
    for _ in range(40):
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
    end_tick = TICKS_PER_DAY + 20
    schedule = {
        t0: [{"kind": "possess", "agent": me_id}],
        t0 + 4: [{"kind": "act", "action": "say", "target": other_id, "text": compound_line}],
    }

    w1 = persist.start(str(p_full), 31, 25, make_mind(), "id", schedule, days=2, **core_v2_stakes())
    check = Checker(w1.sim)
    while w1.sim.state["tick"] < end_tick:
        t = w1.sim.state["tick"]
        check.before(schedule.get(t, []))
        w1.advance(t + 1)
        assert check.after() == []
    w1.finish()
    assert w1.sim.events[0].data["engine"] == ENGINE_VERSION
    assert not state_violations(w1.sim) and not living_violations(w1.sim) and not wants_violations(w1.sim)

    w_crash = persist.start(str(p_res), 31, 25, make_mind(dies_at=t0 + 5), "id", schedule, days=2, **core_v2_stakes())
    with pytest.raises(RuntimeError, match="boom"):
        w_crash.advance(end_tick)
    w_crash.log.close()

    w2 = persist.resume(str(p_res), make_mind())
    w2.advance(end_tick)
    w2.finish()
    full_bytes = (p_full / "events.jsonl").read_bytes()
    assert (p_res / "events.jsonl").read_bytes() == full_bytes
    assert w2.sim.state_hash() == w1.sim.state_hash()
    rep = replay(w1.sim.events)
    assert rep.state_hash() == w1.sim.state_hash()

    # Check no_engine_152 fixture restores pre-152 surfaces cleanly.
    request.getfixturevalue("no_engine_152")
    assert "goods_work" not in world.CORE_V2 and "goods_work" not in live.CORE_V2
    assert getattr(world.PRESETS["core-v2"], "goods_work") is False
    assert "offers_sale or offers_trade" not in I.interpret_prompt(
        "Bane", "Rode", "hi", [], [], "Day 1, 08:00", ["plaza"], 8, deals=True,
    )
    assert w1.sim._current_concerns(w1.sim.state["agents"][0]) == ""
    assert "rather than saying all is steady" not in M.ANSWER_NOTE
    assert SL.TURN_HOOK_NOTE == ""
    assert w1.sim._want_hooks(w1.sim.state["agents"][0], w1.sim._occupancy, lambda *a, **k: True, True) == []
