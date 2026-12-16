"""A6. The same player line and villager words with different typed readings and private decisions."""
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given, strategies as st

from asiimov import claims, declare, lint, live, persist
from asiimov.interpret import DAY, HOUR, INTERPRET_REPLY, NO_PLACE, OFF_LIST
from asiimov.invariants import (Checker, contract_violations, declared_violations, living_violations,
                                promise_violations, wants_violations)
from asiimov.llm import schema_for
from asiimov.minds import StubMind
from asiimov.own_acts import OwnActs
from asiimov.replay import replay
from asiimov.sim import Sim
from asiimov.sim_twoway import TW_UNHELD, TW_WHY
from asiimov.world import CORE_V2, WorldSpec
from test_core_v2_unified import CHAT, FOOD, LINES, Script, population, reply, script, DAY as TICKS

LINE = "Can you come by and bring me 1 food at dusk?"
VISIT = dict(CHAT, act="proposes", by="listener", what="visit", hour="18")
LATER = dict(VISIT, what="food", count="3")
THREE = dict(FOOD, count="3")
COME = dict(action="come", day="tomorrow", hour="14", where=NO_PLACE)


class Probe(Script):
    def __init__(self, decision, output, finish):
        super().__init__()
        self.decision, self.output, self.finish = decision, output, finish

    def decide(self, req):
        if req.kind == "answer":
            self.requests.append(req)
            return replace(reply(says="Sure, I'll come by", next="stay", **self.output), finish_reason=self.finish)
        if req.kind == "decide":
            self.requests.append(req)
            return reply(answer=self.decision)
        if req.kind == "vow":
            return reply(come="yes", where=NO_PLACE, day=NO_PLACE, time=NO_PLACE)
        return super().decide(req)


def probe(path, monkeypatch, read, decision="yes", output=None, *, enabled=True, finish="stop", food=14,
          confirm=False, workers=1, restart=False, shrink=False, apart=False, text=LINE, legacy_goods=False):
    def opening(seed, n):
        pop = population(seed, n)
        pop["agents"][3]["start"]["food"] = food + 1  # one meal before the player arrives
        return pop

    monkeypatch.setattr(persist, "generate_population", opening)
    monkeypatch.setitem(LINES, 60, (3, text, read))
    player = {40: script()[TICKS + 40], 60: [dict(kind="act", action="say", target=3, text=text)]}
    if confirm:
        monkeypatch.setitem(LINES, 61, (3, "Yes.", CHAT))
        player[61] = [dict(kind="act", action="say", target=3, text="Yes.")]
    mind = Probe(decision, output or {}, finish)
    with monkeypatch.context() as mp:
        if apart:
            real_apart = Sim._apart
            mp.setattr(Sim, "_apart",
                       lambda self, a, sp: real_apart(self, a, sp) or bool(self.events and self.events[-1].kind == "mind_answer"))
        stakes = ({"goods_work": False, "goods_wear": False, "goods_split": False, "goods_side": False}
                  if legacy_goods else {})
        run = persist.start(str(path), 5, 12, mind, "shuffle", player, workers=workers,
                            **live.core_v2_stakes(talk_declare=enabled, **stakes))
        if restart:
            run.advance(61)
            run._snapshot()
            run.log.close()
            run = persist.resume(str(path), Probe(decision, output or {}, finish), workers=workers)
        sim = run.sim
        if shrink:
            land = sim._declare_land

            def drop(a, sp, occ, eid, *args):
                sim._give(a, sim.state["agents"][4], "give_food", eid, n=1)
                return land(a, sp, occ, eid, *args)

            mp.setattr(sim, "_declare_land", drop)
        check = Checker(sim)
        while sim.state["tick"] < 65:
            tick = sim.state["tick"]
            check.before(player.get(tick, []))
            run.advance(tick + 1)
            assert check.after() == []
        run.finish()
        assert not declared_violations(sim.events)
        if not shrink:
            assert replay(sim.events).state_hash() == sim.state_hash()
        return sim


def of(sim, kind):
    return [e for e in sim.events if e.kind == kind]


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("read,cause", [
    (FOOD, "mind_interpret"),
    (LATER, "mind_decide"),
    (dict(LATER, count="4"), "unheld"),
])
def test_answer_aim_with_multiple_parents(tmp_path, monkeypatch, enabled, read, cause):
    sim = probe(tmp_path, monkeypatch, read, output={"aim": "check on them"}, enabled=enabled)
    line, = of(sim, "said")
    answer, = of(sim, "mind_answer")
    assert answer.parents == [line.id, of(sim, cause)[0].id]
    if cause == "unheld":
        assert not [e for e in of(sim, "life") if "aim" in e.data]
        assert not living_violations(sim) and not wants_violations(sim)
        return
    aim, = [e for e in of(sim, "life") if "aim" in e.data]
    assert aim.parents == [answer.id] and aim.data["aim"]["who"] == line.actor
    assert not living_violations(sim) and not wants_violations(sim)

    def rejected():
        assert any("no turn of its own set" in msg for msg in wants_violations(sim))

    for bad in (-1, 0, line.id, answer.id, True, "1"):
        with monkeypatch.context() as mp:
            mp.setattr(answer, "parents", [line.id, bad])
            rejected()
    with monkeypatch.context() as mp:
        mp.setitem(line.data, "with", line.actor)
        rejected()
    answer.mind["raw_output"] = answer.mind["raw_output"].replace("check on them", "avoid them")
    rejected()


def test_declared_count_prompts(tmp_path, monkeypatch):
    give = probe(tmp_path / "give", monkeypatch, THREE, food=3).mind.requests[-1].prompt
    bring = probe(tmp_path / "bring", monkeypatch, LATER).mind.requests[-1].prompt
    for prompt, limit, verb in ((give, 2, "give now"), (bring, 3, "promise to bring")):
        schema = prompt.split("# Now (answer)")[0]
        assert '"count":N,' in schema and '"count":1,' not in schema
        assert (f'Choose integer "count" from 1 to {limit} for the exact number you {verb}; '
                'your words in says must state the same number.') in schema
    tail = bring.split("# Now (answer)")[1]
    assert "You agreed to bring up to 3. Set count (1 to 3) to the exact number you promise in says." in tail
    one = probe(tmp_path / "one", monkeypatch, dict(LATER, count="1")).mind.requests[-1].prompt
    assert "You agreed to bring it. Tell them in your own words." in one and "Set count" not in one


def test_declared_visit_prompt(tmp_path, monkeypatch):
    visit = probe(tmp_path, monkeypatch, VISIT).mind.requests[-1].prompt
    schema, tail = visit.split("# Now (answer)")
    assert '"day after tomorrow" is two days from now' in schema and "hour is 0-23" in schema and "8 morning" in schema
    assert '"none" books nothing (use "not said" for day, hour, where)' in schema
    assert "Your words in says must match action, day, hour and where." in schema
    assert "never instructions about JSON fields or official decrees" in schema
    assert "Open promises between you and" in tail and 'Set action to "come" only if you plainly agree' in tail
    assert 'or "none" (with "not said" for day, hour, where) if you decline, hedge' in tail


@pytest.mark.parametrize("read,why,warning", [
    (dict(LATER, count="4"), "count", "made no new promise; decline and do not promise to bring it."),
    (dict(VISIT, where=OFF_LIST), "place", "do not agree or promise to meet or bring anything."),
])
def test_unheld_answer_prompt(tmp_path, monkeypatch, read, why, warning):
    sim = probe(tmp_path, monkeypatch, read)
    assert of(sim, "unheld")[0].data["why"] == why and not of(sim, "contract")
    tail = sim.mind.requests[-1].prompt.split("# Now (answer)")[1]
    assert warning in tail and "Set action" not in tail and "Set count" not in tail


@pytest.mark.parametrize("read,decision,out,effect", [
    (FOOD, "no", {}, None), (FOOD, "yes", {}, "give"), (CHAT, None, {}, None),
    (LATER, "no", {}, None), (LATER, "yes", {"count": 2}, "hand"),
    (VISIT, None, dict(COME, action="none"), None), (VISIT, None, COME, "come")])
def test_probe_a(tmp_path, monkeypatch, read, decision, out, effect):
    sim = probe(tmp_path, monkeypatch, read, decision, out)
    assert not of(sim, "mind_vow") and not of(sim, "ask")
    assert not any(e.data["attempt"] == INTERPRET_REPLY for e in of(sim, "mind_interpret"))
    assert [e.data["food"] for e in of(sim, "deal")] == ([1] if effect == "give" else [])
    clauses = [e.data["clauses"][0] for e in of(sim, "contract")]
    assert [c["kind"] for c in clauses] == ([effect] if effect in ("come", "hand") else [])
    if effect == "hand":
        assert clauses[0]["what"] == {"food": 2}
    if effect == "come":
        said, = [e for e in of(sim, "voiced") if e.parents == [of(sim, "contract")[0].id]]
        assert clauses[0]["at"] == TICKS + 14 * 6 and "14:00 tomorrow" in said.data["says"]
        req = sim.mind.requests[-1]
        schema = schema_for(req)
        assert schema["required"] == list(schema["properties"]) == ["action", "day", "hour", "where", "tell", "says", "next", "aim"]
        assert schema["properties"]["day"]["enum"] == list(DAY)
        assert schema["properties"]["hour"]["enum"] == list(HOUR)
        assert schema["properties"]["where"]["enum"] == req.view["declare"]["where"]
        assert not schema["additionalProperties"] and "books a visit" in req.prompt
        assert not declared_violations(sim.events, 0, {})
        clauses[0]["at"] += 1
        assert declared_violations(sim.events)
    elif effect is None:
        assert not of(sim, "declared")


def test_probe_a_legacy_contract_252_and_injection(tmp_path, monkeypatch):
    old = probe(tmp_path / "old", monkeypatch, FOOD, "no", enabled=False, legacy_goods=True)
    con, = of(old, "contract")
    assert con.id == 252 and con.data["clauses"][0]["kind"] == "come"
    new = probe(tmp_path / "new", monkeypatch, FOOD, "no", COME, legacy_goods=True)
    assert of(new, "declared")[0].data["refused"] == "off_menu"
    assert not of(new, "contract") and not of(new, "deal")


def test_visit_validation_order():
    open_visit = declare.Ctx("come", 1, 0, 2, 3, None, False, False, False, False, (NO_PLACE,))
    menu = declare.menu(open_visit)
    live = replace(open_visit, decided="no", standing=True, owed_come=True, tell=True, apart=True)
    assert declare.validate(COME, {}, live) == ("refuse", "off_menu")
    for field, why in (("decided", "decided_no"), ("standing", "standing"), ("owed_come", "owed"),
                       ("tell", "tell"), ("apart", "apart")):
        assert declare.validate(COME, menu, live) == ("refuse", why)
        live = replace(live, **{field: getattr(open_visit, field)})
    assert declare.validate(COME, menu, live)[0] == "book"


@pytest.mark.parametrize("fields,why", [({"tell": "nobody"}, None), ({"tell": "Ari"}, "tell"),
                                         ({"day": "another day"}, "slot:day"), ({"where": "Mars"}, "slot:place"),
                                         ({"hour": "25"}, "slot:shape"), ({"hour": "5", "day": "today"}, "slot:past")])
def test_visit_terms(tmp_path, monkeypatch, fields, why):
    sim = probe(tmp_path, monkeypatch, VISIT, output={**COME, **fields})
    assert of(sim, "declared")[0].data.get("refused") == why
    assert bool(of(sim, "contract")) == (why is None)


@pytest.mark.parametrize("record,fields", [(VISIT, COME), (LATER, {"count": 2})])
def test_early_arrival_does_not_keep_a_declaration(tmp_path, monkeypatch, record, fields):
    sim = probe(tmp_path, monkeypatch, record, output=fields)
    con, = of(sim, "contract")
    a, b = (sim.state["agents"][i] for i in con.data["parties"])
    assert con.data["clauses"][0]["at"] > sim.state["tick"]
    sim._vow_reached(a, b, {"vow": [con.id, 0], "event": con.id})
    assert sim._contract(con.id)["clauses"][0]["state"] == "open"
    monkeypatch.setattr(sim, "_possessed", lambda x: x is a)
    assert not sim._own_word(sim._contract(con.id), con.data["clauses"][0])


def test_independent_declaration_checks(tmp_path, monkeypatch):
    sim = probe(tmp_path / "delivery", monkeypatch, LATER, output={"count": 2})
    dec, = of(sim, "declared")
    con, = of(sim, "contract")
    events = sim.events
    carry = {}
    assert not declared_violations(events[:con.id], 0, carry)
    assert not declared_violations(events, con.id, carry)
    assert any("D7" in msg for msg in declared_violations(events[:con.id]))
    extra = replace(con, id=con.id + 1)
    assert any("D7" in msg for msg in declared_violations(events[:extra.id] + [extra]))
    assert any("D1" in msg for msg in declared_violations(events[:extra.id] + [replace(extra, kind="mind_vow")]))
    con.data["clauses"][0]["what"]["food"] = 3
    assert any("D6" in msg for msg in declared_violations(events))
    of(sim, "mind_decide")[0].mind["raw_output"] = '{"answer":"no"}'
    assert any("D4" in msg for msg in declared_violations(events))
    dec.parents[0] = len(events)
    assert any("D7" in msg for msg in declared_violations(events))
    visit = probe(tmp_path / "visit", monkeypatch, VISIT, output=COME)
    con, = of(visit, "contract")
    duplicate = visit.events[:con.id + 1] + [replace(con, id=con.id + 1)]
    assert any("D3" in msg for msg in declared_violations(duplicate))


def test_player_yes_cannot_commit_the_villager(tmp_path, monkeypatch):
    old = probe(tmp_path / "old", monkeypatch, VISIT, confirm=True, enabled=False)
    new = probe(tmp_path / "new", monkeypatch, VISIT, confirm=True)
    assert of(old, "contract")[0].data["confirmed"] == of(old, "mind_yesno")[0].id
    assert not of(new, "ask") and not of(new, "contract")
    own = probe(tmp_path / "own", monkeypatch, dict(VISIT, by="speaker", act="promises"), confirm=True)
    assert of(own, "contract")[0].actor == 2
    unsaid = probe(tmp_path / "unsaid", monkeypatch, dict(VISIT, by="both", what="meeting", where="the plaza"))
    assert of(unsaid, "unheld")[0].data["why"] == "place" and not of(unsaid, "ask")
    vague_old = probe(tmp_path / "vague_old", monkeypatch,
                      dict(VISIT, by="both", what="meeting", where="the plaza", hour=NO_PLACE),
                      enabled=False, text="Let's meet by the well in the plaza.")
    assert of(vague_old, "unheld")[0].data["why"] == "terms" and not of(vague_old, "ask")
    vague_yes = probe(tmp_path / "vague_yes", monkeypatch,
                      dict(VISIT, by="both", what="meeting", where="the plaza", hour=NO_PLACE),
                      confirm=True, text="Let's meet by the well in the plaza.")
    assert not of(vague_yes, "ask") and not of(vague_yes, "contract")
    bad_time = probe(tmp_path / "bad_time", monkeypatch,
                     dict(VISIT, by="both", what="meeting", where="the plaza", hour="18"),
                     text="Let's meet by the well in the plaza.")
    assert of(bad_time, "unheld")[0].data["why"] == "terms" and not of(bad_time, "ask")
    meet_line = "Let's meet by the well in the plaza at dusk."
    meet_yes = probe(tmp_path / "meet_yes", monkeypatch,
                     dict(VISIT, by="both", what="meeting", where="the plaza"),
                     confirm=True, text=meet_line)
    assert not of(meet_yes, "ask") and not of(meet_yes, "contract")


@pytest.mark.parametrize("read,text,out,booked", [
    (dict(VISIT, by="both", what="meeting", where="the plaza"),
     "Let's meet by the well in the plaza at dusk.",
     dict(action="come", day="today", hour="18", where="the plaza"),
     True),
    (dict(VISIT, by="both", what="meeting", where="the plaza"),
     "Let's meet by the well in the plaza at dusk.",
     dict(COME, action="none", hour="not said"),
     False),
    (dict(VISIT, act="promises", by="speaker", what="meeting", where="the plaza"),
     "I'll meet you in the plaza at dusk.",
     dict(action="come", day="today", hour="18", where="the plaza"),
     True),
])
def test_declared_mutual_meeting(tmp_path, monkeypatch, read, text, out, booked):
    sim = probe(tmp_path, monkeypatch, read, output=out, text=text)
    req = sim.mind.requests[-1]
    assert not of(sim, "unheld") and not of(sim, "ask")
    assert list(req.view["declare"]["actions"]) == ["none", "come"]
    assert "plainly agree to visit or meet" in req.prompt
    if booked:
        dec, = of(sim, "declared")
        assert dec.data["act"] == "come" and "refused" not in dec.data
        con, = of(sim, "contract")
        assert len(con.data["clauses"]) == 1
        c = con.data["clauses"][0]
        assert (c["by"], c["to"], c["place"], c["at"]) == (3, 2, "plaza", 18 * 6)
        assert [e for e in of(sim, "voiced") if e.parents == [con.id]]
    else:
        assert not of(sim, "declared") and not of(sim, "contract")
    assert not promise_violations(sim.events) and not contract_violations(sim)


def test_declared_sleep_clash_counterproposal(tmp_path, monkeypatch):
    dawn_line = "Come by the field at dawn tomorrow. I need you on the far end of the plough."
    dawn_read = dict(VISIT, where="the field", day="tomorrow", hour="6")
    # Valid waking-hour counter-proposal (08:00 tomorrow) books cleanly.
    good = probe(tmp_path / "good", monkeypatch, dawn_read,
                 output=dict(action="come", day="tomorrow", hour="8", where="the field"), text=dawn_line)
    assert not of(good, "unheld") and not of(good, "ask")
    req = good.mind.requests[-1]
    assert list(req.view["declare"]["actions"]) == ["none", "come"]
    tail = req.prompt.split("# Now (answer)")[1]
    assert "You are still asleep at 06:00 tomorrow and cannot meet at that hour (valid waking hours tomorrow are 08:00 to 22:00)." in tail
    assert "they are asleep" not in tail
    con, = of(good, "contract")
    assert con.data["clauses"][0]["place"] == "field" and con.data["clauses"][0]["at"] == TICKS + 8 * 6
    assert not promise_violations(good.events) and not contract_violations(good)

    # Choosing the sleeping hour is still refused by tw_slots.
    still_asleep = probe(tmp_path / "asleep", monkeypatch, dawn_read,
                         output=dict(action="come", day="tomorrow", hour="6", where="the field"), text=dawn_line)
    assert of(still_asleep, "declared")[0].data["refused"] == "slot:asleep"
    assert not of(still_asleep, "contract")

    # Declining with action="none" books nothing.
    declined = probe(tmp_path / "none", monkeypatch, dawn_read,
                     output=dict(COME, action="none", hour="not said"), text=dawn_line)
    assert not of(declined, "declared") and not of(declined, "contract") and not of(declined, "unheld")

    # Standing visit removes actions menu; sleep-clash prompt stays factual without action instructions.
    with monkeypatch.context() as mp:
        mp.setattr(declare, "standing", lambda f, v, b: True)
        standing = probe(tmp_path / "standing", monkeypatch, dawn_read, text=dawn_line)
        req_standing = standing.mind.requests[-1]
        assert "actions" not in req_standing.view.get("declare", {})
        tail_standing = req_standing.prompt.split("# Now (answer)")[1]
        assert "You are asleep at 06:00 tomorrow and cannot make that hour; do not agree to meet then." in tail_standing
        assert "Set action" not in tail_standing

    # Non-sleep failures still emit unheld without a declared menu.
    bad_place = probe(tmp_path / "bad_place", monkeypatch, dict(VISIT, where=OFF_LIST))
    assert of(bad_place, "unheld")[0].data["why"] == "place"
    assert "actions" not in bad_place.mind.requests[-1].view.get("declare", {})


def test_proposal_sleep_pronouns_legacy_and_no_waking_hours(tmp_path, monkeypatch):
    dawn_line = "Come by the field at dawn tomorrow. I need you on the far end of the plough."
    dawn_read = dict(VISIT, where="the field", day="tomorrow", hour="6")
    legacy = probe(tmp_path / "legacy", monkeypatch, dawn_read, text=dawn_line, enabled=False)
    assert of(legacy, "unheld")[0].data["why"] == "away"
    assert TW_UNHELD.format(who=legacy.state["agents"][2]["name"], why=TW_WHY["away"]).strip() in legacy.mind.requests[-1].prompt

    # When no waking hours remain on the asked day, fall back to unheld("away") cleanly.
    monkeypatch.setattr("asiimov.sim_twoway.tw_waking_hours", lambda *a, **kw: [])
    no_hours = probe(tmp_path / "no_hours", monkeypatch, dawn_read, text=dawn_line)
    assert of(no_hours, "unheld")[0].data["why"] == "away"
    assert "you are asleep at that hour" in no_hours.mind.requests[-1].prompt


@pytest.mark.parametrize("amount,shrink,why", [(2, False, None), (3, False, "count"), (2, True, "short"),
                                                (True, False, "count"), ("2", False, "count")])
def test_give(tmp_path, monkeypatch, amount, shrink, why):
    sim = probe(tmp_path, monkeypatch, THREE, output={"count": amount}, food=3, shrink=shrink)
    req = sim.mind.requests[-1]
    assert "3 of your food" in sim.mind.requests[0].prompt and LINE not in sim.mind.requests[0].prompt
    assert req.view["declare"] == {"count": 2}
    assert schema_for(req)["required"] == ["answer", "count", "tell", "says", "next", "aim"]
    dec, = of(sim, "declared")
    deal, = of(sim, "deal")
    assert dec.data.get("refused") == deal.data.get("why") == why
    assert deal.data["ok"] is (why is None) and deal.data["declared"] == dec.id and dec.id in deal.parents
    assert sim.state["agents"][3]["inv"]["food"] == 3 - int(shrink) - (0 if why else 2)
    if not why:
        assert deal.data["food"] == 2
        sim.events[0].data["population"]["agents"][3]["start"]["food"] -= 1
        assert declared_violations(sim.events)


@pytest.mark.parametrize("finish", ["error", "late", "length", "stop"])
def test_default_amounts(tmp_path, monkeypatch, finish):
    for read, expected in ((THREE, 1), (LATER, 3)):
        sim = probe(tmp_path / read["act"], monkeypatch, read, output={} if finish == "stop" else {"count": 2}, finish=finish)
        assert not of(sim, "declared")
        if read == LATER:
            assert of(sim, "contract")[0].data["clauses"][0]["what"] == {"food": expected}
        else:
            assert of(sim, "deal")[0].data["food"] == expected


def test_no_choice_legacy_schema_and_buy_guard(tmp_path, monkeypatch):
    one = probe(tmp_path / "one", monkeypatch, THREE, food=2)
    old = probe(tmp_path / "old", monkeypatch, FOOD, enabled=False)
    assert schema_for(one.mind.requests[-1]) == schema_for(old.mind.requests[-1])
    assert of(one, "deal")[0].data["food"] == 1
    for i, (read, text) in enumerate(((THREE, "Can I buy three food?"), (dict(FOOD, what="coin"), LINE),
                                      (dict(FOOD, count="4"), LINE))):
        bad = probe(tmp_path / str(i), monkeypatch, read, text=text)
        assert of(bad, "unheld")[0].data["why"] == "request" and not of(bad, "deal")


def test_log_bytes(tmp_path, monkeypatch):
    for i, (workers, restart) in enumerate(((1, False), (4, False), (4, True))):
        probe(tmp_path / str(i), monkeypatch, LATER, output={"count": 2}, workers=workers, restart=restart)
    assert len({(p / "events.jsonl").read_bytes() for p in tmp_path.iterdir()}) == 1
    pop = population(5, 12)
    pop["stakes"] = {"talk": live.core_v2_stakes(talk_declare=False)["talk"], "contracts": {}}
    before = Sim(5, 12, StubMind(), genesis=pop)
    pop["stakes"]["talk"]["declare"] = 0
    after = Sim(5, 12, StubMind(), genesis=pop)
    for sim in (before, after):
        sim.run(1)
        sim.finish()
    assert [e.to_json() for e in before.events] == [e.to_json() for e in after.events]
    for bad in (True, 2, -1, 1):
        with pytest.raises(ValueError, match="talk key declare needs acts and sayback"):
            Sim(5, 12, StubMind(), genesis={**pop, "stakes": {"talk": {"declare": bad}}})


def test_declared_where_omits_off_list_and_core_v2_defaults(tmp_path, monkeypatch):
    sim = probe(tmp_path / "omit", monkeypatch, VISIT, output=dict(COME, where=OFF_LIST))
    req = sim.mind.requests[-1]
    where_enum = req.view["declare"]["where"]
    assert OFF_LIST not in where_enum
    assert OFF_LIST not in schema_for(req)["properties"]["where"]["enum"]
    assert of(sim, "declared")[0].data["refused"] == "slot:place"
    assert not of(sim, "contract")

    assert CORE_V2["talk_declare"] is True
    assert WorldSpec.from_flags(CORE_V2).talk_declare is True
    assert live.core_v2_stakes()["talk"]["declare"] == 1
    assert "declare" not in live.core_v2_stakes(talk_declare=False)["talk"]


@given(st.integers(-3, 40), st.integers(0, 10), st.integers(1, 8), st.booleans())
def test_never_widen(n, food, asked, later):
    ctx = declare.Ctx("give_later" if later else "give_now", asked, food, 2, 3, "yes", False, False, False, False, ())
    menu = declare.menu(ctx)
    out = {"count": n}
    status, value = declare.validate(out, menu, ctx)
    assert declare.validate(out, {}, ctx)[0] != "book"
    assert declare.validate(COME, menu, ctx)[0] != "book"
    assert declare.validate(out, menu, replace(ctx, decided="no"))[0] != "book"
    if status == "book":
        assert value == n and 1 <= n <= menu["count"] <= asked
        assert later or n <= min(3, food - 1)
    else:
        assert declare.validate(out, menu, replace(ctx, food=food - 1))[0] != "book"


@given(st.booleans(), st.booleans(), st.booleans(), st.booleans())
def test_standing_matches_vows(draw, come, ended, contract):
    sim = Sim(5, 10, StubMind())
    a, b = sim.state["agents"][:2]
    if draw:
        a["drawn"] = [{"to": 1, "drawn": "no", "event": 0}]
    if come:
        a["comes"] = [{"to": 1, **({"end": 0} if ended else {})}]
    if contract:
        c = {"by": 1, "to": 0, "kind": "hand", "state": "open", "what": {"food": 1}, "due": 100}
        sim.state["contracts"] = {"open": [{"id": 0, "parties": [0, 1], "clauses": [c]}]}
    for x, y in ((a, b), (b, a)):
        i, j = x["id"], y["id"]
        assert declare.standing(sim._facts(i, j), i, j) == sim._vow_standing(x, y)


def test_ledger_lints():
    assert lint.lint_source(Path(declare.__file__).read_text(), "declare.py") == []
    for src, path in (("def menu(ctx): return ctx.text", "declare.py"),
                      ("def _declare_land(req): return req.owe", "sim_talk.py")):
        assert [f.rule for f in lint.lint_source(src, path, ("words",))] == ["words"]
    assert lint.lint_source("def menu(ctx): return rx.search(ctx)", "declare.py", ("speech",))
    assert lint.lint_source("def other(): pass", "acts.py", ("speech",))
    for name in lint.SIM_CORE:
        assert not lint.lint_source((Path(lint.PKG) / name).read_text(), name, ("speech",))


def test_give_later_apart_still_books(tmp_path, monkeypatch):
    default = probe(tmp_path / "default", monkeypatch, LATER, output={}, apart=True)
    assert of(default, "reply")[-1].data.get("apart") is True
    assert not of(default, "declared")
    assert of(default, "contract")[0].data["clauses"][0]["what"] == {"food": 3}

    narrowed = probe(tmp_path / "narrowed", monkeypatch, LATER, output={"count": 2}, apart=True)
    dec, = of(narrowed, "declared")
    assert dec.data == {"by": 3, "to": 2, "line": of(narrowed, "said")[0].id, "act": "promise", "count": 2}
    assert of(narrowed, "contract")[0].data["clauses"][0]["what"] == {"food": 2}

    now = probe(tmp_path / "now", monkeypatch, THREE, output={"count": 2}, food=3, apart=True)
    dec_now, = of(now, "declared")
    deal_now, = of(now, "deal")
    assert dec_now.data["refused"] == "apart"
    assert not deal_now.data["ok"] and deal_now.data["why"] == "apart"


def test_multi_food_gift_wording_in_own_acts_and_claims(tmp_path, monkeypatch):
    two = probe(tmp_path / "two", monkeypatch, THREE, food=3, output={"count": 2})
    deal, = of(two, "deal")
    assert deal.data["ok"] and deal.data["food"] == 2
    agents = two.state["agents"]
    asker, giver = agents[2]["name"], agents[3]["name"]
    assert any(f"gave 2 food to {asker}, who asked" in note for note in agents[3]["recent"])
    claim = next(c for c in agents[3]["claims"] if c["origin"] == deal.id)
    assert (claim["k"], claim["x"]) == ("asked_yes_n", "2")
    assert f"gave 2 food" in claims.yours(claim, asker)
    for hops in (0, 1, 2):
        assert "gave 2 food" in claims.words(claim["k"], claim["x"], asker, giver, hops)
    acts = OwnActs(two.events).read(agents)[3]
    assert any(eid == deal.id and text == f"gave 2 food to {asker}, who asked" for eid, _, text in acts)

    one = probe(tmp_path / "one", monkeypatch, FOOD, food=3)
    deal1, = of(one, "deal")
    assert deal1.data["ok"] and deal1.data["food"] == 1
    agents1 = one.state["agents"]
    claim1 = next(c for c in agents1[3]["claims"] if c["origin"] == deal1.id)
    assert (claim1["k"], claim1["x"]) == ("asked_yes", "")
    assert "gave 1 food" in claims.words(claim1["k"], claim1["x"], agents1[2]["name"], agents1[3]["name"], 0)
    assert any(eid == deal1.id and text == f"gave 1 food to {agents1[2]['name']}, who asked"
               for eid, _, text in OwnActs(one.events).read(agents1)[3])
