"""Regressions for the four root bugs uncovered by blind Engine 142 playtests."""
import json

from asiimov import goods as G
from asiimov import live, persist
from asiimov.invariants import Checker
from asiimov.memory import shown_relationships
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from asiimov.sim_living import living_stake


def _reply(**fields) -> MindReply:
    return MindReply(json.dumps(fields, sort_keys=True), "blind-fixes-test", {"temperature": 0}, "stop")


class _ScriptedTurnMind(StubMind):
    def __init__(self, *, plan_fn=None, turn_fn=None):
        self.plan_fn = plan_fn
        self.turn_fn = turn_fn

    def decide(self, req):
        if req.kind == "plan" and self.plan_fn is not None:
            plan = self.plan_fn(req)
            if plan is not None:
                return _reply(plan=plan)
        if req.kind == "turn" and self.turn_fn is not None:
            out = self.turn_fn(req)
            if out is not None:
                base = {"thought": "", "say_to": "nobody", "say": "", "action": "wait", "target": "nobody"}
                return _reply(**{**base, **out})
        return super().decide(req)


def _core_v2_sim(tmp_path, monkeypatch, name: str, mind: StubMind, *, customize=None, **stakes):
    orig_gen = persist.generate_population

    def gen(s: int, n: int):
        pop = orig_gen(s, n)
        for a in pop["agents"]:
            a["start"]["coin"] = max(25, a["start"]["coin"])
            a["start"]["food"] = max(12, a["start"]["food"])
            a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
        if customize is not None:
            customize(pop)
        return pop

    monkeypatch.setattr(persist, "generate_population", gen)
    run = persist.start(str(tmp_path / name), 17, 25, mind, **live.core_v2_stakes(**stakes))
    return run.sim


def test_inflight_turn_holds_body_until_commit(tmp_path, monkeypatch):
    """A villager who finishes `seek` and files an in-flight `mind_turn` stays in place on T+1
    so its reply speaks to the target instead of walking off and failing with `target not here`,
    and `_meet` writes human-readable home names instead of raw `home_N` keys."""
    a_id = 0
    seen: dict = {}

    def customize(pop):
        fam = pop["agents"][a_id]["family"]
        for x in pop["agents"]:
            if x["family"] == fam:
                x["start"]["food"] = 0
                x["start"]["coin"] = 0
        pop["agents"][a_id]["role"] = "crafter"
        pop["agents"][a_id]["body"]["metabolism"] = 1600
        pop["agents"][a_id]["cognition"]["deliberation_threshold"] = 300

    def plan_fn(req):
        # Routine plan wants agent 0 away at work/socializing, never at B's home.
        return [{"activity": "work", "start_h": 0, "end_h": 14},
                {"activity": "socialize", "start_h": 14, "end_h": 24}]

    def turn_fn(req):
        if req.agent_id != a_id:
            return None
        if not seen.get("ready"):
            return {"action": "wait", "target": "nobody"}
        b_name = seen["b_name"]
        if not seen.get("sought") and b_name in req.view["life"]["people"]:
            seen["sought"] = True
            return {"action": "seek", "target": b_name}
        if seen.get("sought") and req.view["life"]["why"] == "arrived":
            seen["arrived_tick"] = req.tick
            return {"say_to": b_name, "say": "Good to find you at home.", "action": "talk", "target": "nobody"}
        return None

    mind = _ScriptedTurnMind(plan_fn=plan_fn, turn_fn=turn_fn)
    sim = _core_v2_sim(
        tmp_path, monkeypatch, "hold_turn", mind, customize=customize,
        goods_work=False, goods_wear=False, goods_split=False, goods_side=False,
    )
    check = Checker(sim)
    agents = sim.state["agents"]
    a = agents[a_id]
    b = None
    while sim.state["tick"] < 60 or b is None:
        assert check.step([]) == []
        if sim.state["tick"] >= 50:
            b = next((agents[i] for i in shown_relationships(a, sim.state, True)
                      if agents[i]["home"] != a["home"] and not agents[i]["asleep"]), None)
    seen["b_name"] = b["name"]

    # Possess B and walk B to B's home (`home_N`), keeping B anchored there while A stays unpossessed elsewhere.
    assert check.step([{"kind": "possess", "agent": b["id"]}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": b["home"]}]) == []
    for _ in range(40):
        if b["place"] == b["home"] and b["route"] is None:
            break
        assert check.step([]) == []
    assert b["place"] == b["home"] and a["place"] != b["home"]
    seen["ready"] = True

    e0 = len(sim.events)
    for _ in range(90):
        assert check.step([]) == []
        if "arrived_tick" in seen and sim.state["tick"] >= seen["arrived_tick"] + 2:
            break

    assert "arrived_tick" in seen, "A never finished seek and filed an arrived turn"
    new_events = sim.events[e0:]
    assert any(e.kind == "meet" and e.actor == a_id and e.data["with"] == b["id"] for e in new_events)
    spoke = [e for e in new_events if e.kind == "spoke" and e.actor == a_id and e.data["to"] == b["id"]]
    assert spoke and spoke[0].tick == seen["arrived_tick"] + 1
    assert not any(e.kind == "receipt" and e.actor == a_id and e.data["action"] == "say" and not e.data["ok"]
                   for e in new_events)

    a_notes = [n for n in a["recent"] if "went to see" in n]
    b_notes = [n for n in b["recent"] if "came to see me" in n]
    assert a_notes and f"at {b['name']}'s home" in a_notes[-1] and "home_" not in a_notes[-1]
    assert b_notes and "at home" in b_notes[-1] and "home_" not in b_notes[-1]

    sim.finish()
    rep = replay(sim.events)
    assert rep.state_hash() == sim.state_hash()


def test_inflight_turn_holds_bedtime_one_tick():
    """Bedtime waits one tick while a villager's filed `mind_turn` lands at that tick's commit."""
    a_id = 0

    def turn_fn(req):
        if req.agent_id == a_id and req.tick == sim.state["agents"][a_id]["sleep_tick"] - 1:
            return {"action": "wait", "target": "nobody"}
        return None

    mind = _ScriptedTurnMind(turn_fn=turn_fn)
    pop = generate_population(17, 25)
    for x in pop["agents"]:
        x["rhythm"].update(chronotype_min=0, jitter_max_min=0, sleep_need_min=480)
    pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)),
                     "living": {**living_stake(pop, 17, 0, "clock", feel=False),
                                "beat": 1, "turn_gap": 0, "max_turns": 999}}
    sim = Sim(17, 25, mind, genesis=pop)
    check = Checker(sim)
    a = sim.state["agents"][a_id]
    while a["asleep"] or sim.state["tick"] < a["sleep_tick"] - 2:
        assert check.step([]) == []
    assert a["sleep_tick"] > sim.state["tick"] + 1

    # Step to sleep_tick - 1: beat=1 files a `mind_turn` due at `sleep_tick`.
    while sim.state["tick"] < a["sleep_tick"]:
        assert check.step([]) == []
    assert sim._turn_pending(a)

    # On T = sleep_tick: bedtime is held one tick so the in-flight turn lands without an "asleep" failure.
    e0 = len(sim.events)
    assert check.step([]) == []
    landed = sim.events[e0:]
    assert not a["asleep"]
    assert any(e.kind == "mind_turn" and e.actor == a_id for e in landed)
    assert not any(e.kind == "receipt" and e.actor == a_id and e.data.get("why") == "asleep" for e in landed)

    # On T = sleep_tick + 1: bedtime proceeds normally.
    assert check.step([]) == []
    assert a["asleep"] or a["route"] is not None


def test_note_place_formats_homes_and_open_ground():
    """`_note_place` renders village places, own home, listener's home, third-party home, and open ground."""
    sim = Sim(5, 12, StubMind())
    sim.run_until(TICKS_PER_DAY // 2)
    agents = sim.state["agents"]
    a = agents[0]
    b = next(x for x in agents if x["home"] != a["home"])
    c = next(x for x in agents if x["home"] not in (a["home"], b["home"]))

    assert sim._note_place("market", a, b) == "at the market"
    assert sim._note_place(a["home"], a, b) == "at home"
    assert sim._note_place(b["home"], a, b) == f"at {b['name']}'s home"
    assert sim._note_place(c["home"], a, b) == f"at {c['name']}'s home"
    assert sim._note_place(None, a, b) == "out in the open"

    # Two guests talking at a third villager's home record a readable household name, never `home_N`.
    for x in agents:
        if x["id"] not in (a["id"], c["id"]):
            x["asleep"] = True
    sim.rng.at = lambda *args, **kwargs: 0
    a["place"], c["place"] = b["home"], b["home"]
    a["activity"] = c["activity"] = "socialize"
    a["route"] = c["route"] = None
    a["asleep"] = c["asleep"] = False
    n0a, n0c = len(a["recent"]), len(c["recent"])
    sim._talk()
    new_notes = a["recent"][n0a:] + c["recent"][n0c:]
    assert new_notes
    for text in new_notes:
        assert "home_" not in text and f"at {b['name']}'s home" in text


def test_economy_lists_goods_prices_and_life_head_shows_goods():
    """`_economy` includes current goods prices when `--goods` is on (and omits when off), and `_life_head`
    shows carried goods via `carry_words`."""
    plain = Sim(1, 10, StubMind())
    p0 = plain.state["agents"][0]
    assert "Village goods prices:" not in plain._economy(p0)

    pop = generate_population(1, 12)
    pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)),
                     "goods": {**json.loads(json.dumps(G.DEFAULTS)), "stall": dict(G.STALL_DEFAULTS)},
                     "living": living_stake(pop, 1, 0, "wants")}
    sim = Sim(1, 12, StubMind(), genesis=pop)
    farmer = next(a for a in sim.state["agents"] if a["role"] == "farmer")
    econ = sim._economy(farmer)
    assert "Village goods prices:" in econ
    for g in ("remedy", "tools", "wood"):
        assert f"{g} {sim._good_price(g)} coin" in econ

    # Live stall price changes update `_economy`.
    sim.state["goods_stall"]["tools"]["stock"] = 0
    sim._goods_reprice()
    assert f"tools {sim._good_price('tools')} coin" in sim._economy(farmer)

    farmer["inv"]["wood"] = 2
    view, _ = sim._view_life(farmer, {})
    assert "2 wood" in sim._life_head(farmer, view)


def _walk_to_market(coin: int, role: str | None = None):
    pop = generate_population(2, 12)
    for x in pop["agents"]:
        x["start"]["food"] = 12
        x["start"]["coin"] = coin if x["id"] == 0 else 50
        x["rhythm"].update(chronotype_min=0, jitter_max_min=0)
    if role is not None:
        pop["agents"][0]["role"] = role
    pop["stakes"] = {**json.loads(json.dumps(DEFAULT_STAKES)), "alms": {"per_day": 3},
                     "tithe": {**DEFAULT_STAKES["tithe"], "reserve": 0}}
    sim = Sim(2, 12, StubMind(), genesis=pop)
    check = Checker(sim)
    while sim.state["tick"] < TICKS_PER_DAY + TICKS_PER_DAY // 2:
        assert check.step([]) == []
    me = sim.state["agents"][0]
    assert not me["asleep"]
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": "market"}]) == []
    for _ in range(40):
        if me["place"] == "market" and me["route"] is None:
            break
        assert check.step([]) == []
    assert me["place"] == "market" and sim._buy_want(me) == 0
    return sim, check, me


def test_player_buy_food_buys_one_without_alms():
    """Explicit player `buy_food` buys 1 food even when holding enough meals (`_buy_want == 0`),
    without triggering charity `alms` when broke."""
    sim, check, me = _walk_to_market(coin=30)
    before = me["inv"]["food"]
    e0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "buy_food"}]) == []
    rec, = [e for e in sim.events[e0:] if e.kind == "receipt" and e.actor == me["id"] and e.data["action"] == "buy_food"]
    assert rec.data["ok"] and rec.data["why"] == "bought" and rec.data["food"] == 1
    assert me["inv"]["food"] == before + 1

    # When broke and already holding enough food (`need == 0`), explicit `buy_food` must not draw alms.
    sim2, check2, me2 = _walk_to_market(coin=0, role="elder")
    assert me2["inv"]["coin"] == 0 and sim2.state["chest"] >= sim2._price()
    e1 = len(sim2.events)
    assert check2.step([{"kind": "act", "action": "buy_food"}]) == []
    assert not any(e.kind == "alms" for e in sim2.events[e1:])
    fail, = [e for e in sim2.events[e1:] if e.kind == "receipt" and e.actor == me2["id"] and e.data["action"] == "buy_food"]
    assert not fail.data["ok"] and fail.data["why"] in ("not offered", "no coin")

    # Also exercise `_buy(..., minimum=1)` directly with a player-origin event while broke and holding enough meals.
    peid = sim2._emit("act", "player", me2["id"], {"action": "buy_food"}, [])
    assert sim2._buy(me2, peid, minimum=1) == (False, "no coin")
    assert not any(e.kind == "alms" for e in sim2.events[e1:])
