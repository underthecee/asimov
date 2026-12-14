"""Regressions for Engine 144 unified talk foundations:
- full-goods typed gifts (wood, remedy, refusals, and exact craft-debt settlement)
- untimed co-visits in declare (immediate walk + bedtime rollover)
- zero silent blindfolding on unheld lines and clean plain-chat ledger prompts
"""
import json
import re

from asiimov import live, persist
from asiimov.interpret import DAY, NO_PLACE
from asiimov.invariants import (
    Checker, deal_violations, declared_violations, goods_violations, promise_violations,
    typed_violations, wants_violations,
)
from asiimov.minds import MindReply, StubMind
from asiimov.own_acts import OwnActs
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from asiimov.sim_twoway import UNHELD_ANSWER
from asiimov.sim_typed import NOTHING_CHANGES

CHAT = {"quote": "", "act": "chat", "by": "speaker", "what": "nothing", "count": "1",
        "where": NO_PLACE, "day": NO_PLACE, "hour": NO_PLACE, "answer": "none", "sure": "clear"}


def _reply(**fields) -> MindReply:
    return MindReply(json.dumps(fields, sort_keys=True), "unified-talk-test", {"temperature": 0}, "stop")


class _ScriptMind(StubMind):
    def __init__(self, *, interp_map=None, answer_fn=None, offer_yes=False, plan_places=None):
        self.interp_map = interp_map or {}
        self.answer_fn = answer_fn
        self.offer_yes = offer_yes
        self.plan_places = plan_places or {}
        self.answers = []
        self.interps = []

    def decide(self, req):
        if req.kind == "plan" and req.agent_id in self.plan_places:
            act = self.plan_places[req.agent_id]
            return _reply(plan=[{"activity": act, "start_h": 0, "end_h": 24}])
        if req.kind == "interpret":
            self.interps.append(req)
            line = req.view["interpret"].get("line")
            text = None
            if req.agent_id in self.interp_map:
                text = req.agent_id
            elif "interpret" in req.view:
                for key, val in self.interp_map.items():
                    if isinstance(key, str) and re.search(rf'says to [^:]+: "{re.escape(key)}"', req.prompt):
                        text = key
                        break
            if text is not None:
                val = self.interp_map[text]
                return _reply(**(val(req) if callable(val) else val))
            return _reply(**CHAT)
        if req.kind == "decide" and self.offer_yes and req.view.get("decide", {}).get("move") == "offer":
            return _reply(answer="yes")
        if req.kind == "answer":
            self.answers.append(req)
            out = {"says": "Alright.", "next": "stay", "tell": "nobody"}
            if "declare" in req.view:
                menu = req.view["declare"]
                if "actions" in menu:
                    out.update(action="none", day=NO_PLACE, hour=NO_PLACE, where=NO_PLACE)
                if "count" in menu:
                    out["count"] = 1
            if "agenda" in req.view:
                out["aim"] = ""
            if self.answer_fn is not None:
                extra = self.answer_fn(req)
                if extra:
                    out.update(extra)
            return _reply(**out)
        return super().decide(req)


def _setup_plaza_pair(tmp_path, monkeypatch, name: str, mind: _ScriptMind, *, customize=None):
    orig_gen = persist.generate_population

    def gen(s: int, n: int):
        pop = orig_gen(s, n)
        for a in pop["agents"]:
            a["start"].update(food=8, coin=20)
            a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
        if customize is not None:
            customize(pop)
        return pop

    monkeypatch.setattr(persist, "generate_population", gen)
    run = persist.start(str(tmp_path / name), 5, 12, mind, **live.core_v2_stakes())
    sim = run.sim
    check = Checker(sim)
    while sim.state["tick"] < TICKS_PER_DAY // 2:
        assert check.step([]) == []
    assert check.step([{"kind": "possess", "agent": 0}]) == []
    assert check.step([{"kind": "act", "action": "go_to", "place": "plaza"}]) == []
    for _ in range(30):
        a0, a1 = sim.state["agents"][0], sim.state["agents"][1]
        if a0["place"] == "plaza" and a1["place"] == "plaza" and not a1["asleep"] and a0["route"] is None:
            break
        assert check.step([]) == []
    assert sim._near(sim.state["agents"][0], sim.state["agents"][1])
    return sim, check


def _say(check, text: str, target: int = 1):
    sim = check.sim
    before = len(sim.events)
    assert check.step([{"kind": "act", "action": "say", "target": target, "text": text}]) == []
    step_events = list(sim.events[before:])
    assert check.step([]) == []
    return step_events + list(sim.events[before + len(step_events):])


def _all_invariants_ok(sim):
    sim.finish()
    assert not typed_violations(sim)
    assert not deal_violations(sim.events)
    assert not declared_violations(sim.events)
    assert not promise_violations(sim.events)
    assert not goods_violations(sim)
    assert not wants_violations(sim)
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_full_goods_typed_gift_refusal_and_debt_settle(tmp_path, monkeypatch):
    """Craft-good gifts ('wood', 'remedy') transfer via offer gifts, refuse with full prompt grounding
    when short, and still settle exact open craft debts cleanly."""
    wood_line = "Here, take two bundles of wood."
    remedy_line = "Take all my remedy."
    short_line = "Here, take five wood."
    promise_wood_line = "I'll bring you 1 wood tomorrow at noon."
    settle_line = "Here is the one wood I promised you."

    def customize(pop):
        pop["agents"][0]["start"].update(wood=5)
        for p_agent in pop["agents"]:
            p_agent["start"]["remedy"] = 1

    mind = _ScriptMind(
        offer_yes=True,
        plan_places={0: "socialize", 1: "socialize"},
        interp_map={
            wood_line: {**CHAT, "act": "gives", "what": "wood", "count": "2", "quote": wood_line},
            remedy_line: {**CHAT, "act": "gives", "what": "remedy", "count": "all", "quote": remedy_line},
            short_line: {**CHAT, "act": "gives", "what": "wood", "count": "5", "quote": short_line},
            promise_wood_line: {**CHAT, "act": "promises", "by": "speaker", "what": "wood", "count": "1",
                                "day": "tomorrow", "hour": "12", "quote": promise_wood_line},
            settle_line: {**CHAT, "act": "gives", "what": "wood", "count": "1", "quote": settle_line},
        },
    )
    sim, check = _setup_plaza_pair(tmp_path, monkeypatch, "goods_gift", mind, customize=customize)
    a0, a1 = sim.state["agents"][0], sim.state["agents"][1]
    if a0["inv"]["remedy"] < 1 or a0["inv"]["wood"] < 3:
        assert check.step([{"kind": "act", "action": "go_to", "place": "market"}]) == []
        for _ in range(30):
            if a0["place"] == "market" and a0["route"] is None:
                break
            assert check.step([]) == []
        while a0["inv"]["wood"] < 3 and sim.state["goods_stall"]["wood"]["stock"] >= 1:
            assert check.step([{"kind": "act", "action": "buy_at_stall", "good": "wood"}]) == []
            assert check.step([]) == []
        if sim.state["goods_stall"]["remedy"]["stock"] < 1:
            healer = next(x for x in sim.state["agents"] if x["role"] == "healer" and x["inv"]["remedy"] >= 1)
            assert check.step([{"kind": "act", "action": "seek", "target": healer["id"]}]) == []
            for _ in range(30):
                if sim._near(a0, healer) and not healer["asleep"]:
                    break
                assert check.step([]) == []
            assert check.step([{"kind": "act", "action": "buy_good", "target": healer["id"]}]) == []
        else:
            assert check.step([{"kind": "act", "action": "buy_at_stall", "good": "remedy"}]) == []
        assert check.step([{"kind": "act", "action": "go_to", "place": "plaza"}]) == []
        for _ in range(30):
            if a0["place"] == "plaza" and sim._near(a0, a1) and not a1["asleep"] and a0["route"] is None:
                break
            assert check.step([]) == []
    a0_wood0, a0_rem0 = a0["inv"]["wood"], a0["inv"]["remedy"]
    a1_wood0, a1_rem0 = a1["inv"]["wood"], a1["inv"]["remedy"]
    assert a0_wood0 >= 3 and a0_rem0 >= 1

    # 1. Gift 2 wood
    evs = _say(check, wood_line)
    assert not any(e.kind == "unheld" for e in evs)
    assert a0["inv"]["wood"] == a0_wood0 - 2 and a1["inv"]["wood"] == a1_wood0 + 2
    deal = next(e for e in evs if e.kind == "deal")
    assert deal.data == {"move": "offer", "from": 0, "to": 1, "gives": {"wood": 2}, "gets": {}, "ok": True}
    rec = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "offer")
    assert rec.data["ok"] and rec.data["why"] == "gave"
    assert "handed you 2 wood just now." in mind.answers[-1].prompt
    assert "You can't give food now." not in mind.answers[-1].prompt
    assert any(text == f"gave 2 wood to {a1['name']}" for _, _, text in OwnActs(sim.events).read(sim.state["agents"])[0])

    # 2. Gift all remaining remedy ("all" resolves to held amount)
    evs2 = _say(check, remedy_line)
    assert a0["inv"]["remedy"] == 0 and a1["inv"]["remedy"] == a1_rem0 + a0_rem0
    assert any(e.kind == "deal" and e.data["gives"] == {"remedy": a0_rem0} for e in evs2)
    assert "handed you all their remedy just now." in mind.answers[-1].prompt

    # 3. Refused wood gift when player holds fewer than requested (5 > a0["inv"]["wood"])
    rem_wood = a0["inv"]["wood"]
    assert rem_wood < 5
    evs3 = _say(check, short_line)
    assert a0["inv"]["wood"] == rem_wood and a1["inv"]["wood"] == a1_wood0 + 2
    bad_rec = next(e for e in evs3 if e.kind == "receipt" and e.data["action"] == "offer")
    assert not bad_rec.data["ok"] and bad_rec.data["why"] == "no wood to give"
    assert f"offered you 5 wood but had only {rem_wood} to hand over. Nothing changed hands." in mind.answers[-1].prompt
    assert any(f"{a0['name']} offered me 5 wood but didn't have it to hand over." in note for note in a1["recent"])
    assert any(c.get("x") == "but didn't have the 5 wood to hand over, so nothing changed hands"
               for c in a1.get("claims", ()))

    # 4. Open craft-good debt ("1 wood" promised via sayback) settles via exact typed gift
    assert check.step([{"kind": "act", "action": "say", "target": 1, "text": promise_wood_line}]) == []
    assert any(q["action"] == "sayback" for q in sim.state["player"].get("asks", []))
    assert check.step([{"kind": "act", "action": "say", "target": 1, "text": "Yes."}]) == []
    assert any(c["what"] == {"wood": 1} for r in sim.state.get("contracts", {}).get("open", [])
               for c in r["clauses"] if c["by"] == 0 and c["state"] == "open")
    evs4 = _say(check, settle_line)
    assert a0["inv"]["wood"] == rem_wood - 1 and a1["inv"]["wood"] == a1_wood0 + 3
    assert any(e.kind == "receipt" and e.data["action"] == "settle" and e.data["ok"] for e in evs4)
    assert any(e.kind == "kept" for e in evs4)
    tail = mind.answers[-1].prompt.split("# Now (answer)")[1]
    assert "paid you the 1 wood they owed you just now." in tail
    assert "Nothing changed hands." not in tail

    _all_invariants_ok(sim)


def test_untimed_covisit_walks_and_rolls_past_bedtime(tmp_path, monkeypatch):
    """Untimed 'let's go to the market' opens declare come, walks villager to market when accepted,
    stays idle when declined, and offers tomorrow's waking hours when asked near bedtime."""
    line = "Want to come to the market with me?"
    meet_read = {**CHAT, "act": "proposes", "by": "both", "what": "meeting", "where": "the market", "quote": line}

    # Subcase A: Villager agrees immediately -> walks to market, player walks to market -> contract kept.
    def accept_now(req):
        u = req.view["occasion"].get("untimed")
        if u:
            return {"action": "come", "day": u["day"], "hour": str(u["now_hour"]), "where": u["where"],
                    "next": "carry_on", "says": "Sure, let's head to the market now!"}
        return None

    mind_a = _ScriptMind(plan_places={1: "socialize"}, interp_map={line: meet_read}, answer_fn=accept_now)
    sim_a, check_a = _setup_plaza_pair(tmp_path, monkeypatch, "untimed_accept", mind_a)
    evs_a = _say(check_a, line)
    assert not any(e.kind == "unheld" for e in evs_a)
    ans_req = mind_a.answers[-1]
    assert list(ans_req.view["declare"]["actions"]) == ["none", "come"]
    assert "suggested going to the market without naming a specific hour" in ans_req.prompt
    con_a = next(e for e in evs_a if e.kind == "contract")
    assert con_a.data["clauses"][0]["place"] == "market"
    for _ in range(8):
        assert check_a.step([]) == []
        ov = sim_a.state["agents"][1]["override"]
        if ov and ov.get("do") == "go" and ov.get("place") == "market":
            break
    assert sim_a.state["agents"][1]["override"]["place"] == "market"

    assert check_a.step([{"kind": "act", "action": "go_to", "place": "market"}]) == []
    for _ in range(50):
        assert check_a.step([]) == []
        if any(e.kind == "kept" and e.data["contract"] == con_a.id for e in sim_a.events):
            break
    assert any(e.kind == "kept" and e.data["contract"] == con_a.id for e in sim_a.events)
    _all_invariants_ok(sim_a)

    # Subcase B: Villager declines -> no contract, no movement.
    mind_b = _ScriptMind(plan_places={1: "socialize"}, interp_map={line: meet_read})
    sim_b, check_b = _setup_plaza_pair(tmp_path, monkeypatch, "untimed_decline", mind_b)
    evs_b = _say(check_b, line)
    assert not any(e.kind in ("unheld", "contract") for e in evs_b)
    _all_invariants_ok(sim_b)

    # Subcase C: Near bedtime today -> untimed rolls cleanly to tomorrow's waking hours.
    def accept_tomorrow(req):
        u = req.view["occasion"].get("untimed")
        assert u is not None and u["day"] == "tomorrow"
        return {"action": "come", "day": "tomorrow", "hour": str(u["earliest"]), "where": u["where"],
                "says": "Too late tonight, let's go tomorrow morning."}

    mind_c = _ScriptMind(plan_places={1: "socialize"}, interp_map={line: meet_read}, answer_fn=accept_tomorrow)
    sim_c, check_c = _setup_plaza_pair(tmp_path, monkeypatch, "untimed_late", mind_c)
    bed = sim_c.state["agents"][1]["sleep_tick"]
    while sim_c.state["tick"] < bed - 2:
        assert check_c.step([]) == []
    # Re-anchor near player if needed at night edge; stay awake until just before bedtime
    a0, a1 = sim_c.state["agents"][0], sim_c.state["agents"][1]
    assert sim_c._near(a0, a1) and not a1["asleep"]
    evs_c = _say(check_c, line)
    con_c = next(e for e in evs_c if e.kind == "contract")
    assert con_c.data["clauses"][0]["at"] // TICKS_PER_DAY == sim_c.state["tick"] // TICKS_PER_DAY + 1
    _all_invariants_ok(sim_c)


def test_unheld_and_plain_lines_never_blindfold_villager_mind(tmp_path, monkeypatch):
    """Unsupported requests, craft-good promises, unsure lines, and plain chat in CORE_V2 all get
    accurate world-grounding notices without falling through to 'You can't give food now.'."""
    req_line = "Give me two coins per wood, deal?"
    goods_line = "I'll bring you a lantern tomorrow."
    unsure_line = "Maybe I'll bring you a coin later."
    unsure_give_line = "Maybe take two wood, if you want."
    unsure_ask_line = "Could you maybe spare two coins?"
    chat_line = "Nice weather in the plaza today."

    mind = _ScriptMind(
        plan_places={1: "socialize"},
        interp_map={
            req_line: {**CHAT, "act": "asks", "by": "listener", "what": "coin", "count": "2", "quote": req_line},
            goods_line: {**CHAT, "act": "promises", "by": "speaker", "what": "something else", "day": "tomorrow",
                         "quote": goods_line},
            unsure_line: {**CHAT, "act": "promises", "by": "speaker", "what": "coin", "sure": "unsure",
                          "quote": unsure_line},
            unsure_give_line: {**CHAT, "act": "gives", "by": "speaker", "what": "wood", "count": "2",
                               "sure": "unsure", "quote": unsure_give_line},
            unsure_ask_line: {**CHAT, "act": "asks", "by": "listener", "what": "coin", "count": "2",
                              "sure": "unsure", "quote": unsure_ask_line},
            chat_line: {**CHAT, "act": "chat", "quote": chat_line},
        },
    )
    sim, check = _setup_plaza_pair(tmp_path, monkeypatch, "no_blindfold", mind)

    for text, why in (
        (req_line, "request"),
        (goods_line, "goods"),
        (unsure_line, "unsure"),
        (unsure_give_line, "unsure"),
        (unsure_ask_line, "unsure"),
    ):
        evs = _say(check, text)
        uh = next(e for e in evs if e.kind == "unheld")
        assert uh.data["why"] == why
        ans_ev = next(e for e in evs if e.kind == "mind_answer")
        assert uh.id in ans_ev.parents
        req = mind.answers[-1]
        assert UNHELD_ANSWER[why].strip() in req.prompt
        assert NOTHING_CHANGES.strip() in req.prompt
        assert "You can't give food now." not in req.prompt
        assert "withheld" not in req.view.get("typed", {})

    evs_chat = _say(check, chat_line)
    assert not any(e.kind == "unheld" for e in evs_chat)
    chat_req = mind.answers[-1]
    assert "plain" in chat_req.view["typed"]
    assert NOTHING_CHANGES.strip() in chat_req.prompt
    assert "You can't give food now." not in chat_req.prompt

    _all_invariants_ok(sim)
