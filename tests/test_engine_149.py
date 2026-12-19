"""Regression tests for Engine 149: villager sightings, complete goods-user grounding & unheld anti-waiting."""
import json
import pathlib

import pytest

from asiimov import goods as G, persist
from asiimov.invariants import Checker, living_violations, state_violations
from asiimov.memory import SECTION_BUDGETS, assemble_prompt, situation_budget, tokens
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, ENGINE_VERSION, TICKS_PER_DAY, Sim
from asiimov.sim_twoway import TW_WHY, UNHELD_ANSWER
from asiimov.world import core_v2_stakes
from test_coherent_presence_146 import _deal_read
from test_engine_148 import ScriptedMind


def _v2_world(tmp_path: pathlib.Path, mind, seed=17, agents=25, possess=0, **stakes):
    world = persist.start(str(tmp_path), seed, agents, mind, "id", {}, days=3,
                          **core_v2_stakes(talk_declare=True, **stakes))
    sim = world.sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []
    if possess is not None:
        assert check.step([{"kind": "possess", "agent": possess}]) == []
    return world, sim, check


def _hold_at(sim: Sim, aid: int, place: str | None, asleep: bool = False):
    a = sim.state["agents"][aid]
    a["asleep"] = asleep
    a["place"] = place
    a["route"] = None
    a["sleep_tick"] = sim.state["tick"] + 40
    a["override"] = {"do": "stay", "target": None, "place": place, "event": None, "left": 20}


# ---------------------------------------------------------------------------
# Pillar 1: Living villager sighting recording, pruning & prompt recall
# ---------------------------------------------------------------------------

def test_sightings_record_prune_and_skip_non_living_or_unshared(tmp_path):
    # Non-living worlds never record `seen_people`.
    plain = Sim(1, 10, StubMind())
    plain.run_until(50)
    assert all("seen_people" not in a for a in plain.state["agents"])

    sim = persist.start(str(tmp_path / "living"), 17, 12, StubMind(), "id", {}, days=2,
                        **core_v2_stakes(talk_declare=True)).sim
    ag = sim.state["agents"]
    # Put 0, 1 awake at plaza; 2 asleep at plaza; 3 walking (place=None); 4 alone awake at market
    for a in ag:
        a["asleep"] = True
        a["place"] = a["home"]
    for idx, pl, slp in ((0, "plaza", False), (1, "plaza", False), (2, "plaza", True),
                         (3, None, False), (4, "market", False)):
        ag[idx]["asleep"] = slp
        ag[idx]["place"] = pl
    sim._record_sightings(tick=50)
    assert ag[0]["seen_people"] == {"1": {"place": "plaza", "tick": 50}}
    assert ag[1]["seen_people"] == {"0": {"place": "plaza", "tick": 50}}
    for solo in (2, 3, 4):
        assert "seen_people" not in ag[solo]

    # Midnight pruning keeps today and yesterday, drops 2+ day old entries.
    ag[0]["seen_people"] = {
        "1": {"place": "plaza", "tick": 10},                  # day 0
        "5": {"place": "market", "tick": TICKS_PER_DAY + 20},  # day 1
    }
    ag[1]["seen_people"] = {"0": {"place": "plaza", "tick": 10}}
    sim._prune_sightings(2 * TICKS_PER_DAY - 1)  # end of day 1 -> min_day == 1
    assert ag[0]["seen_people"] == {"5": {"place": "market", "tick": TICKS_PER_DAY + 20}}
    assert "seen_people" not in ag[1]


def test_seen_facts_scope_local_status_homes_caps_and_no_remote_omniscience(tmp_path):
    mind = ScriptedMind()
    _, sim, _ = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    ag = sim.state["agents"]
    # Pick distinct agents with unique first names when possible for clean bare-first-name checks.
    me, listener, target_a, target_b, target_c, present_t = ag[0], ag[9], ag[22], ag[23], ag[24], ag[1]
    assert sim._seen_facts(listener, me, "", {"present": []}) == ""
    listener.pop("seen_people", None)
    assert sim._seen_facts(listener, me, f"Seen {target_a['name']}?", {"present": []}) == ""

    now = sim.state["tick"]
    today_t = now - (now % TICKS_PER_DAY) + 48  # 08:00 today
    yest_t = today_t - TICKS_PER_DAY + 6        # 09:00 yesterday
    listener["place"] = "workshop"
    listener["asleep"] = False
    target_a["place"], target_a["asleep"] = "woods", False
    target_b["place"], target_b["asleep"] = "workshop", True
    target_c["place"], target_c["asleep"] = "market", False
    present_t["place"], present_t["asleep"] = "workshop", False

    listener["seen_people"] = {
        str(listener["id"]): {"place": "workshop", "tick": today_t},
        str(me["id"]): {"place": "workshop", "tick": today_t},
        str(present_t["id"]): {"place": "workshop", "tick": today_t},
        str(target_a["id"]): {"place": "workshop", "tick": today_t},     # local: has since left
        str(target_b["id"]): {"place": "workshop", "tick": today_t},     # local: asleep here now
        str(target_c["id"]): {"place": target_a["home"], "tick": yest_t},  # remote home_N, seen yesterday
    }
    view = {"present": [{"id": me["id"]}, {"id": present_t["id"]}]}

    # 1) Never names self, speaker, or someone already present; local status accurate.
    msg = (f"Where are {listener['name']}, {me['name']}, {present_t['name']}, "
           f"{target_a['name']}, and {target_b['name']}?")
    note = sim._seen_facts(listener, me, msg, view)
    assert listener["name"] not in note and me["name"] not in note and present_t["name"] not in note
    assert f"You last saw {target_a['name']} at the workshop around 08:00 today (they have since left)." in note
    assert f"You last saw {target_b['name']} at the workshop around 08:00 today (asleep here now)." in note

    # 2) Remote sighting: renders readable home name, never leaks remote move status, and caps at 2 sightings.
    msg3 = f"Seen {target_a['name']}, {target_b['name']}, or {target_c['name']}?"
    capped = sim._seen_facts(listener, me, msg3, view)
    assert capped.count("You last saw ") == 2
    home_note = sim._seen_facts(listener, me, f"Seen {target_c['name']}?", view)
    assert f"at {target_a['name']}'s home around 09:00 yesterday." in home_note
    assert "home_" not in home_note
    assert "since left" not in home_note and "asleep here now" not in home_note

    # 3) Listener's own home renders as "at your home".
    listener["seen_people"][str(target_c["id"])] = {"place": listener["home"], "tick": today_t}
    own_home = sim._seen_facts(listener, me, f"Seen {target_c['name']}?", view)
    assert f"You last saw {target_c['name']} at your home around 08:00 today." in own_home

    # 4) Stale (>= 2 days ago) sighting is omitted.
    sim.state["tick"] += 2 * TICKS_PER_DAY
    assert sim._seen_facts(listener, me, f"Seen {target_c['name']}?", view) == ""


def test_real_answer_prompt_surfaces_sighting_and_keeps_here_people(tmp_path):
    mind = ScriptedMind()
    _, sim, _ = _v2_world(tmp_path, mind, seed=17, agents=25, possess=0)
    me, listener, target = sim.state["agents"][0], sim.state["agents"][9], sim.state["agents"][22]
    _hold_at(sim, listener["id"], "workshop")
    _hold_at(sim, target["id"], "workshop")
    _hold_at(sim, me["id"], "field")
    sim.step()
    assert str(target["id"]) in listener.get("seen_people", {})

    # Target leaves workshop; speaker moves to workshop and asks about target by full name.
    _hold_at(sim, target["id"], "woods")
    _hold_at(sim, me["id"], "workshop")
    mind.seen_answers.clear()
    sim.step([{"kind": "act", "action": "say", "target": listener["id"],
               "text": f"Have you seen {target['name']}? I promised them some wood."}])
    for _ in range(5):
        sim.step()
    req = mind.seen_answers[-1]
    now_sec = req.prompt[req.prompt.index("# Now (answer)"):]
    here = now_sec.split("Here: ", 1)[1].split(". Your family", 1)[0]
    assert req.view["present"], "workshop companions must stay listed in Here:"
    assert me["name"] in here and "5 people" not in here
    assert f"You last saw {target['name']} at the workshop" in now_sec
    assert "(they have since left)." in now_sec
    assert len(now_sec) <= situation_budget("answer") * 4 + len(sim._goods_prices_line(listener)) + 300 \
        + len(sim._season_said(listener))  # Engine 157 (F8a): and the season's sentence


# ---------------------------------------------------------------------------
# Pillar 2: Complete goods makers/users & automatic pack use across roles
# ---------------------------------------------------------------------------

def test_economy_goods_users_pack_truth_and_budgets(tmp_path):
    plain = Sim(1, 10, StubMind())
    assert plain._goods_prices_line(plain.state["agents"][0]) == ""

    _, sim, _ = _v2_world(
        tmp_path, ScriptedMind(), seed=17, agents=25, possess=None,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    by_role = {}
    for a in sim.state["agents"]:
        by_role.setdefault(a["role"], a)

    for role, expected in {
        "farmer": "As a farmer, you make wood, not other trades' goods; you keep tools in your pack (used automatically at work).",
        "crafter": "As a crafter, you make tools, not other trades' goods; you keep wood in your pack (used automatically at work).",
        "trader": "As a trader, you make no goods; you keep tools in your pack (used automatically at work, never handed to makers).",
        "guard": "As a guard, you make no goods; you keep wood in your pack (used automatically at work, never handed to makers).",
    }.items():
        econ = sim._economy(by_role[role])
        assert f"remedy {sim._good_price('remedy')} coin (by healers; cures fever)" in econ
        assert f"tools {sim._good_price('tools')} coin (by crafters; used by farmers/healers/traders)" in econ
        assert f"wood {sim._good_price('wood')} coin (by farmers; used by crafters/guards)" in econ
        assert expected in econ

    healer = {**by_role["trader"], "role": "healer"}
    assert "As a healer, you make remedy, not other trades' goods; you keep tools in your pack (used automatically at work)." in sim._economy(healer)
    for dep in ("child", "elder"):
        dep_econ = sim._economy({**by_role["trader"], "role": dep})
        assert "; no other goods or ingredients exist." in dep_econ
        assert f"As a {dep}" not in dep_econ

    # Prompt budgets remain inside bounds for all 25 agents in core-v2.
    occ = sim._occupancy
    for a in sim.state["agents"]:
        v = sim._view(a, occ)
        v["offer"] = sim._offer(a, v)
        _, counts = assemble_prompt(a, sim.state, "deliberate", sim._situation(a, v, "deliberate"))
        # Engine 157 (F8a): the season's sentence is past the budget by its size (Sim._situation gives it room)
        assert counts["situation"] <= SECTION_BUDGETS["situation_deliberate"] + 1 + tokens(sim._season_said(a))

    # Split+work world also renders makers and users accurately.
    pop = generate_population(1, 20)
    pop["stakes"] = {
        **json.loads(json.dumps(DEFAULT_STAKES)),
        "goods": G.stake(stall=True, work=True, wear=True, split=True),
    }
    G.ordered(pop["stakes"]["goods"])
    split_sim = Sim(1, 20, StubMind(), genesis=G.assign_jobs(pop, lambda s, i, lo, hi: 0))
    wc = next(a for a in split_sim.state["agents"] if a["role"] == "woodcutter")
    cr = next(a for a in split_sim.state["agents"] if a["role"] == "crafter")
    assert "wood 3 coin (by woodcutters; used by crafters/guards)" in split_sim._economy(wc)
    assert "As a woodcutter, you make wood, not other trades' goods; you keep axe in your pack (wears out with work, lasts several days)." in split_sim._economy(wc)
    assert "As a crafter, you make axe/hoe from wood, not other trades' goods." in split_sim._economy(cr)


# ---------------------------------------------------------------------------
# Pillar 3: UNHELD_ANSWER anti-waiting wording & unheld(shape) injection
# ---------------------------------------------------------------------------

def test_unheld_answer_forbids_phantom_waiting_on_unbooked_deliveries(tmp_path):
    assert (set(TW_WHY) - {"released"}) <= set(UNHELD_ANSWER)
    for k in ("unsure", "shape", "busy"):
        assert "say you will wait for it" in UNHELD_ANSWER[k]
    assert "nothing is set yet" in UNHELD_ANSWER["unsure"] and "nothing is set yet" in UNHELD_ANSWER["shape"]
    assert "handing anything over, lending, or agreeing to a deal." in UNHELD_ANSWER["unsure"]

    vague_line = "I'll bring you some wood after my next shift in the field."

    class UnheldMind(ScriptedMind):
        def decide(self, req):
            if req.kind == "interpret":
                rd = _deal_read("proposes", by="speaker", what="wood", count="1", quote=vague_line)
                return MindReply(json.dumps(rd), "script", {}, "stop")
            return super().decide(req)

    mind = UnheldMind()
    _, sim, _ = _v2_world(tmp_path, mind, seed=17, agents=15, possess=0)
    me = sim.state["agents"][0]
    crafter = next(a for a in sim.state["agents"] if a["id"] != me["id"] and a["role"] == "crafter")
    _hold_at(sim, me["id"], "workshop")
    _hold_at(sim, crafter["id"], "workshop")
    mind.seen_answers.clear()
    sim.step([{"kind": "act", "action": "say", "target": crafter["id"], "text": vague_line}])
    for _ in range(5):
        sim.step()
    assert any(e.kind == "unheld" and e.data.get("why") == "shape" for e in sim.events)
    assert UNHELD_ANSWER["shape"].strip() in mind.seen_answers[-1].prompt


# ---------------------------------------------------------------------------
# End-to-end replay, invariants & crash/resume byte-identity across Engine 149
# ---------------------------------------------------------------------------

def test_engine_149_replay_and_persist_resume_byte_identical(tmp_path):
    p_full = tmp_path / "full"
    p_res = tmp_path / "resumed"
    ask_line = "Have you seen Mirode today?"
    vague_line = "I'll bring wood after my next shift."

    def make_mind(dies_at=None):
        class ControlledMind(ScriptedMind):
            def decide(self, req):
                if dies_at is not None and req.tick >= dies_at:
                    raise RuntimeError("boom")
                if req.kind == "interpret":
                    if "shift" in req.prompt:
                        return MindReply(json.dumps(_deal_read("proposes", by="speaker", what="wood", count="1",
                                                               quote=vague_line)), "script", {}, "stop")
                    return MindReply(json.dumps(_deal_read("chat", what="nothing", quote=ask_line)), "script", {}, "stop")
                return super().decide(req)

        return ControlledMind(answers_by_line={
            ask_line: {"says": "Not since morning.", "next": "carry_on"},
            vague_line: {"says": "Nothing is set yet; name a day and amount first.", "next": "carry_on"},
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
            b = next((o for o in probe.state["agents"] if o["id"] != a["id"] and o["role"] == "crafter"
                      and not o["asleep"] and o["place"] == a["place"] and o["sleep_tick"] > t + 10), None)
            if b is not None:
                pair = (t, a["id"], b["id"])
                break
        if pair is not None:
            break
        probe.step()
    assert pair is not None
    t0, me_id, crafter_id = pair
    end_tick = TICKS_PER_DAY + 15
    schedule = {
        t0: [{"kind": "possess", "agent": me_id}],
        t0 + 1: [{"kind": "act", "action": "say", "target": crafter_id, "text": ask_line}],
        t0 + 4: [{"kind": "act", "action": "say", "target": crafter_id, "text": vague_line}],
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
    assert any(a.get("seen_people") for a in w1.sim.state["agents"])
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
