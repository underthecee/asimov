"""Phase 4 step 1 (Steering 2026-12-11 13:49Z, plan/three-cores-steering.md "Step 1"; joon's 13:49:46Z yes): with the
contracts key `cause`, whether a villager keeps a due promise comes from a cause, never from contract-1's keep roll.
A living villager under triggers "wants" decides on its own turn (a `deciding` event puts the clause to it, its want
`promise` wakes it, its reply's `keep` decides); any other villager, and one whose turn left it undecided by an hour
before its hour, decides by its rule (word, clash, hungry, grudge). Each decision is a `resolved` event that every later
step of the clause cites. A world without the key is #248's but the name (test_world.py's golden)."""
import collections
import dataclasses
import json

import pytest

from asiimov import sim as S
from asiimov.contracts import GRUDGE, LAST_HOUR, LETS_GO, RESOLVED
from asiimov.invariants import Checker, cause_note_violations, cause_violations
from asiimov.llm import schema_for
from asiimov.memory import MEMORY_TODAY, place_own
from asiimov.minds import MindReply, StubMind
from asiimov.own_acts import stamp
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY, Sim
from asiimov.sim_living import PROMISE, how, living_stake
from test_living import Turns, through_json
from test_relay import stakes as relay_stakes


def village(seed=3, n=40, mind=None, triggers="wants", cause=True):
    """Villagers who lend and promise each other food by rule (contract-3), the layer under `triggers` (None: none)."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), "contracts": {"propose": 1, "between": 1, **({"cause": 1} if cause else {})},
                     "meet": dict(S.MEET), **({"living": living_stake(pop, seed, 0, triggers)} if triggers else {})}
    return Sim(seed, n, mind or StubMind(), genesis=pop)


def checked(sim, days):
    check = Checker(sim)
    while sim.state["tick"] < days * TICKS_PER_DAY:
        bad = check.step([])
        assert bad == [], bad
    return sim


class Silent(StubMind):
    """The stub, whose turns never say whether they keep a promise."""

    def decide(self, req):
        r = super().decide(req)
        if req.kind != "turn":
            return r
        out = json.loads(r.raw_output)
        out.pop("keep", None)
        return MindReply(json.dumps(out, sort_keys=True), r.model, r.sampling, r.finish_reason)


def test_a_wanting_villager_decides_its_promises_on_its_own_turn_and_the_log_says_why(tmp_path):
    sim = checked(village(), 3)
    ev = sim.events
    kinds = [e.kind for e in ev]
    assert "weighed" not in kinds and not [e for e in ev if e.kind == "breach" and "mend_roll" in e.data]
    asked = [e for e in ev if e.kind == "deciding"]
    chose = [e for e in ev if e.kind == "resolved" and e.data["cause"] == "chose"]
    assert asked and chose and {e.data["keeps"] for e in chose} == {0, 1}
    for r in chose:  # its own turn, woken by the promise put to it, decided it
        con, ask, turn = (ev[p] for p in r.parents)
        assert con.kind == "contract" and ask.kind == "deciding" and turn.kind == "mind_turn" and turn.actor == r.actor
        trig = ev[turn.parents[0]]
        assert trig.kind == "trigger" and trig.data["kind"] == PROMISE and trig.parents == [ask.id]
        assert json.loads(turn.mind["raw_output"])["keep"] == ("yes" if r.data["keeps"] else "no")
    for b in (e for e in ev if e.kind == "breach" and e.data["why"] == "wouldn't"):
        r = next(ev[p] for p in b.parents if ev[p].kind == "resolved")
        assert r.data["keeps"] == 0 and b.data["cause"] == r.data["cause"]
        assert b.data["mend"] == int(r.data["cause"] in ("clash", "hungry"))
        assert ("actor_note" in b.data) == (r.data["cause"] in LETS_GO)
    for c in (e for e in ev if e.kind in ("kept", "deliver_due") and e.actor is not None):
        cited = [ev[p] for p in c.parents if ev[p].kind in ("resolved", "weighed")]
        assert all(x.kind == "resolved" for x in cited)
    sim.finish()
    back = through_json(sim, tmp_path)
    assert cause_violations(back.events) == []


def test_its_turn_about_a_promise_asks_whether_it_keeps_it_and_no_other_turn_does():
    mind = Turns()
    sim = village(mind=mind)
    sim.run(2)
    turns = mind.of("turn")
    about = [r for r in turns if r.view["life"].get("kind") == PROMISE]
    assert about and len(about) < len(turns)
    for r in turns:
        keep = r.view["life"].get("kind") == PROMISE
        assert ('"keep":"yes|no"' in r.prompt) == keep and ("keep" in schema_for(r)["properties"]) == keep
        assert ("whether you keep your word is up to you" in r.prompt) == keep
    r = about[0]
    assert "\nWhy it is your turn: you promised " in r.prompt
    assert schema_for(r)["properties"]["keep"] == {"type": "string", "enum": ["yes", "no"]}
    assert "- keep: yes if you will keep the promise this turn is about, no if you will not." in how("turn", False, True, True)
    assert "keep" not in how("turn", False, True)


def test_a_promise_its_turn_left_undecided_is_decided_by_its_rule_from_an_hour_before_its_hour():
    sim = checked(village(mind=Silent()), 3)
    ev = sim.events
    asked = {e.id: e for e in ev if e.kind == "deciding"}
    res = [e for e in ev if e.kind == "resolved"]
    assert asked and not [e for e in res if e.data["cause"] == "chose"]
    late = [e for e in res if len(e.parents) > 1 and e.parents[1] in asked]
    assert late and all(e.tick >= asked[e.parents[1]].data["until"] for e in late)
    assert all(e.data["cause"] in RESOLVED and e.data["keeps"] == int(e.data["cause"] not in LETS_GO) for e in res)


def test_a_promise_wakes_its_villager_only_before_the_hour_it_was_put_to_it_for():
    """Its want stops at the ask's own `until`, and a promise put off a day keeps that `until`: from then on its rule
    decides (a check-1 fake-mind world, 2026-12-11 15:27Z, woke a villager about a promise a tick past it)."""
    sim = village()
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    a, b = [x for x in ag if x["role"] not in ("child", "elder") and not x["asleep"] and sim._wanting(x)][:2]
    a["needs"], a["occasion"] = {k: 0 for k in a["needs"]}, None
    tick = sim.state["tick"]
    c = {"by": a["id"], "to": b["id"], "kind": "come", "what": {}, "due": tick + 30, "state": "open", "event": None}
    rec = {"id": 0, "made": tick, "parties": [a["id"], b["id"]], "clauses": [c]}
    sim.state.setdefault("contracts", {"open": []})["open"].append(rec)
    assert sim._keep_decide(a, b, rec, 0) is None and sim.events[c["ask"]].kind == "deciding"
    until = sim.events[c["ask"]].data["until"]
    assert until == tick + 30 - LAST_HOUR == sim._keep_until(c)
    occ = collections.defaultdict(list)
    for x in ag:
        if x["place"] is not None:
            occ[x["place"]].append(x["id"])
    want = sim._want(a, occ)
    assert want["kind"] == PROMISE and want["promise"] == [0, 0] and want["cites"] == c["ask"]
    c["due"] += TICKS_PER_DAY  # put off a day (held, sick): the ask keeps its hour
    assert sim._keep_until(c) == until
    sim.state["tick"] = until
    assert (sim._want(a, occ) or {}).get("kind") != PROMISE
    assert sim._keep_decide(a, b, rec, 0) == 1 and c["cause"] == "word"


def test_without_living_the_rule_decides_at_once_and_without_the_key_the_roll_does():
    ruled = checked(village(triggers=None), 3).events
    assert not [e for e in ruled if e.kind in ("deciding", "weighed")]
    assert {e.data["cause"] for e in ruled if e.kind == "resolved"} <= {"word", "clash", "hungry", "grudge"}
    assert [e for e in ruled if e.kind == "resolved"]
    rolled = checked(village(triggers=None, cause=False), 3).events
    assert any(e.kind == "breach" for e in rolled)
    assert not any("actor_note" in e.data for e in rolled)
    assert [e for e in rolled if e.kind == "weighed"] and not [e for e in rolled if e.kind in ("deciding", "resolved")]


def test_the_rule_lets_a_promise_go_only_for_a_cause_it_holds():
    sim = village(triggers=None)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    a, b, o = [x for x in ag if x["role"] != "child"][:3]
    tick = sim.state["tick"]
    hand = {"by": a["id"], "to": b["id"], "kind": "hand", "what": {"food": 1}, "due": tick + 30, "state": "open",
            "event": None}
    rec = {"id": len(sim.events) - 1, "made": tick, "parties": [a["id"], b["id"]], "clauses": [hand]}
    a["inv"]["food"], a["needs"]["hunger"] = 3, 0
    a["relationships"].setdefault(str(b["id"]), {})["affinity"] = 0
    assert sim._keep_cause(a, b, rec, 0) == ("word", [], {})
    a["inv"]["food"], a["inv"]["coin"], a["needs"]["hunger"] = 0, 0, 990
    assert sim._keep_cause(a, b, rec, 0)[0] == "hungry"
    a["inv"]["food"] = 1
    assert sim._keep_cause(a, b, rec, 0)[0] == "word"
    rel = a["relationships"][str(b["id"])]
    rel["affinity"], rel["cause"] = GRUDGE, 7
    assert sim._keep_cause(a, b, rec, 0) == ("grudge", [7], {"affinity": GRUDGE})
    rel["affinity"] = GRUDGE + 1
    at = tick + 40
    first = {"id": 5, "made": tick, "parties": [a["id"], o["id"]], "clauses": [
        {"by": a["id"], "to": o["id"], "kind": "come", "what": {}, "due": at + 6, "state": "open", "event": None,
         "at": at, "place": "woods"}]}
    later = {"id": rec["id"], "made": tick, "parties": [a["id"], b["id"]], "clauses": [
        {"by": a["id"], "to": b["id"], "kind": "come", "what": {}, "due": at + 7, "state": "open", "event": None,
         "at": at + LAST_HOUR - 1, "place": "plaza"}]}
    sim.state["contracts"]["open"] += [first, later]
    assert sim._keep_cause(a, b, later, 0) == ("clash", [5], {"with": 5})
    first["clauses"][0]["will"] = 0  # an earlier promise it let go holds it nowhere
    assert sim._keep_cause(a, b, later, 0)[0] == "word"
    first["clauses"][0].pop("will")
    later["clauses"][0]["at"] = at + LAST_HOUR  # an hour apart is no clash
    assert sim._keep_cause(a, b, later, 0)[0] == "word"


@pytest.mark.parametrize("margin, stock, cause", [(-1, 1, "hungry"), (0, 1, "word"), (1, 1, "word"), (1, 0, "hungry")])
def test_hungry_without_food_needs_one_affordable_meal(margin, stock, cause):
    sim = village(triggers=None)
    a, b = sim.state["agents"][:2]
    price = sim._price()
    a["inv"].update(food=0, coin=price + margin)
    sim.state["market_food"] = stock
    line = 550 + a["cognition"]["deliberation_threshold"] // 3
    rec = {"clauses": [{"what": {"food": 1}}]}
    a["needs"]["hunger"] = line - 1
    assert sim._keep_cause(a, b, rec, 0)[0] == "word"
    a["needs"]["hunger"] = line
    assert sim._keep_cause(a, b, rec, 0)[0] == cause
    rec["clauses"][0]["what"] = {"coin": 1}
    assert sim._keep_cause(a, b, rec, 0)[0] == "word"


def test_hunger_evidence_must_match_the_actor_and_stall_even_when_the_forgery_still_looks_poor():
    pop = generate_population(3, 8)
    pop["stakes"] = {"contracts": {"cause": 1}}
    pop["agents"][0]["start"].update(food=0, coin=0)
    sim = Sim(3, 8, StubMind(), genesis=pop)
    a, b = sim.state["agents"][:2]
    a["needs"]["hunger"] = 990
    cl = {"by": 0, "to": 1, "what": {"food": 1}, "due": 30}
    cid = sim._emit("contract", "rule", 0, {"clauses": [cl]}, [0])
    assert sim._will(a, b, {"id": cid, "clauses": [cl]}, 0) == 0
    r = sim.events[-1]
    assert r.data["cause"] == "hungry" and cause_violations(sim.events) == []
    for field in ("coin", "price", "stall", "food", "hunger"):
        data = dict(r.data)
        del data[field]
        assert cause_violations(sim.events[:-1] + [dataclasses.replace(r, data=data)])
        for value in (False, -1, "0", r.data[field] + 1 if field != "hunger" else 0):
            assert cause_violations(sim.events[:-1] + [dataclasses.replace(r, data={**r.data, field: value})])
    rich = {**r.data, "coin": sim._price()}
    genesis = json.loads(sim.events[0].to_json())["data"]
    genesis["population"]["agents"][0]["start"]["coin"] = sim._price()
    assert cause_violations([dataclasses.replace(sim.events[0], data=genesis), *sim.events[1:-1],
                             dataclasses.replace(r, data=rich)])


def test_the_checker_holds_every_decision_to_its_cause():
    sim = checked(village(), 3)
    ev = list(sim.events)
    assert cause_violations(ev) == []
    chose = next(e for e in ev if e.kind == "resolved" and e.data["cause"] == "chose")
    rule = next((e for e in ev if e.kind == "resolved" and e.data["cause"] == "word"), None)

    def swapped(e, **kw):
        out = list(ev)
        out[e.id] = dataclasses.replace(e, **kw)
        return cause_violations(out)

    assert swapped(chose, parents=chose.parents[:2])  # a choice no turn of its own made
    assert swapped(chose, data={**chose.data, "cause": "maybe"})
    assert swapped(chose, actor=chose.data["to"])
    if rule is not None:
        assert swapped(rule, data={**rule.data, "keeps": 0})  # its word, let go
        assert swapped(rule, data={**rule.data, "cause": "grudge", "keeps": 0})  # no grudge it holds
    ask = next(e for e in ev if e.kind == "deciding")
    assert swapped(ask, data={**ask.data, "until": ask.tick})
    wont = next((e for e in ev if e.kind == "breach" and e.data["why"] == "wouldn't"), None)
    if wont is not None:
        assert swapped(wont, data={**wont.data, "cause": "word"})
    roll = dataclasses.replace(ev[1], kind="weighed", data={"keeps": 1})
    assert cause_violations(ev[:1] + [roll]) == ["event 1: a keep roll in a world where causes decide"]
    plain = village(cause=False).events[:1]
    assert cause_violations(plain + [dataclasses.replace(chose, id=1)]) == ["event 1: a resolved without the key cause"]


def test_a_players_own_no_show_is_the_engines_verdict_and_carries_no_villager_decision():
    """plans-2a: the player's half of a meeting, left unkept, breaks "wouldn't" by the engine's verdict on the player,
    with the key as without it. No villager decided it: it carries no cause and cites no `resolved`, and the checker
    holds it to that (a check-1 world, 2026-12-11 15:08Z, read it as a villager's choice before)."""
    from asiimov.claims import COME
    from test_contracts import pair
    from test_plans import Plans, halves, run_to
    sim, me, t, mind = pair(mind=Plans(), propose=1, vows=1, plans=1, plans_mine=1, cause=1)
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    v, c = halves(sim, me, t)
    evs = run_to(sim, v["due"] + 2)
    (b,) = [e for e in evs if e.kind == "breach"]
    assert b.actor == me["id"] and b.data["why"] == "wouldn't" and b.data["clause"] == 1 and "cause" not in b.data
    (r,) = [e for e in sim.events if e.kind == "resolved"]  # the villager's own word, decided by its rule
    assert (r.actor, r.data["clause"], r.data["keeps"]) == (t["id"], 0, 1) and r.id not in b.parents
    assert not [e for e in sim.events if e.kind == "weighed"] and cause_violations(sim.events) == []
    ev = list(sim.events)
    ev[b.id] = dataclasses.replace(b, data={**b.data, "cause": "word"})
    assert cause_violations(ev) == [f"event {b.id}: a player's no-show carries a villager's decision"]


def _own_word_released(seed=5):
    """The player's two-way promise to bring 1 food tomorrow at noon, then the body let go to a rule that can't stand
    the one it is owed to: the body decides to let it go (grudge). Returns the world, its Checker, the contract, the
    body and the bad lines so far."""
    import test_twoway as TW

    from asiimov.sim import WORKPLACE
    pop = generate_population(seed, 40)
    pop["stakes"] = TW.stakes(True, cause=1, propose=1, vows=1)
    mind = TW.Reader()
    sim = Sim(seed, 40, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    me = next(a for a in ag if not a["asleep"] and a["place"] is not None and a["sleep_tick"] > sim.state["tick"] + 40
              and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in ag if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"] and o["role"] in WORKPLACE)
    TW.hold(sim, t["id"])
    ck = Checker(sim)
    mind.line = TW.promise("food", day="tomorrow", hour="12")
    n = len(sim.events)
    bad = ck.step([{"kind": "act", "action": "say", "target": t["id"], "text": "I'll bring you 1 food tomorrow at noon"}])
    while not any(e.kind == "contract" for e in sim.events[n:]):
        bad += ck.step([])
    con = next(e for e in sim.events[n:] if e.kind == "contract")
    assert con.data["clauses"][0]["by"] == me["id"]
    me["relationships"].setdefault(str(t["id"]), {})["affinity"] = GRUDGE - 200  # the body can't stand them
    bad += ck.step([{"kind": "release"}])
    while not any(e.kind == "resolved" for e in sim.events[n:]):
        bad += ck.step([])
    r = next(e for e in sim.events[n:] if e.kind == "resolved")
    assert (r.data["keeps"], r.data["cause"]) == (0, "grudge")
    return sim, ck, con, me, bad


def test_a_player_who_takes_the_body_back_takes_back_its_own_word():
    """Review of #251, F1: a decision the body made about the player's own word while it was let go falls away when the
    player takes the body back. Its no-show is then the player's: no "wouldn't", no cause, no decision cited."""
    sim, ck, con, me, bad = _own_word_released()
    bad += ck.step([{"kind": "possess", "agent": me["id"]}])
    due = con.data["clauses"][0]["due"]
    while sim.state["tick"] <= due + 2:
        bad += ck.step([])
    assert bad == [], bad
    (b,) = [e for e in sim.events if e.kind == "breach" and e.data["contract"] == con.id]
    assert b.data["why"] != "wouldn't" and "cause" not in b.data and b.parents[:1] == [con.id]
    assert "actor_note" not in b.data and not any("grudge" in line for line in me["recent"])
    assert not [p for p in b.parents if sim.events[p].kind == "resolved"]
    assert cause_violations(sim.events) == []


def test_let_go_once_more_the_body_decides_its_promise_afresh():
    """Review of #251, F1: taken back and let go again before the promise falls due, the body decides it once more,
    from what it holds then, and that decision is the one its breach cites."""
    sim, ck, con, me, bad = _own_word_released()
    first = next(e for e in sim.events if e.kind == "resolved" and e.data["contract"] == con.id)
    bad += ck.step([{"kind": "possess", "agent": me["id"]}])
    bad += ck.step([])
    bad += ck.step([{"kind": "release"}])
    due = con.data["clauses"][0]["due"]
    while sim.state["tick"] <= due + 2:
        bad += ck.step([])
    assert bad == [], bad
    again = [e for e in sim.events if e.kind == "resolved" and e.data["contract"] == con.id and e.id > first.id]
    assert len(again) == 1 and again[0].data["cause"] == "grudge"
    (b,) = [e for e in sim.events if e.kind == "breach" and e.data["contract"] == con.id]
    assert b.data["why"] == "wouldn't" and b.data["cause"] == "grudge" and again[0].id in b.parents
    assert cause_violations(sim.events) == []
    assert b.data["actor_note"].endswith("because I held a grudge against them")
    assert cause_note_violations(sim) == []


@pytest.mark.parametrize("cause, reason", [
    ("hungry", "I was hungry and had no food and no way to buy any"),
    ("clash", "I had already made another promise for that hour"),
    ("grudge", "I held a grudge against them"),
])
def test_a_rule_breach_names_its_cause_once_to_its_actor_even_when_today_is_clipped(cause, reason):
    pop = generate_population(3, 8)
    pop["stakes"] = {"contracts": {"cause": 1}, "memory": MEMORY_TODAY}
    pop["agents"][0]["start"].update(food=0, coin=0)
    sim = Sim(3, 8, StubMind(), genesis=pop)
    a, b, other = sim.state["agents"][:3]

    def promise(to, **fields):
        cl = {"by": 0, "to": to, "kind": "hand", "what": {"food": 1}, "due": 72, "state": "open",
              "event": None, **fields}
        data = {"parties": [0, to], "clauses": [cl], "proposed": 1}
        cid = sim._emit("contract", "rule", 0, data, [0])
        rec = {"id": cid, "made": 0, **data}
        sim.state.setdefault("contracts", {"open": []})["open"].append(rec)
        return rec

    if cause == "clash":
        promise(other["id"], at=66, place="woods", kind="come", what={})
    if cause == "grudge":
        a["relationships"]["1"] = {"affinity": GRUDGE}
    if cause == "hungry":
        a["needs"]["hunger"] = 990
    rec = promise(1, **({"at": 66, "place": "plaza", "kind": "come", "what": {}} if cause == "clash" else {}))
    assert sim._will(a, b, rec, 0) == 0
    sim.state["tick"] = 73
    bid = sim._breach(rec, 0)
    breach = sim.events[bid]
    note = breach.data["actor_note"]
    assert breach.data["cause"] == cause and note.endswith(" because " + reason) and b["name"] in note
    assert not any(reason in line for line in b["recent"])
    assert cause_violations(sim.events) == cause_note_violations(sim) == []
    if cause == "clash":
        decision = sim.events[breach.parents[1]]
        forged = list(sim.events)
        forged[decision.id] = dataclasses.replace(decision, data={**decision.data, "with": rec["id"]})
        assert cause_violations(forged)
    for extra in ({}, {"actor_note": "something else"}, {"actor_note": note, "cause": "word"}):
        data = {k: v for k, v in breach.data.items() if k != "actor_note"}
        forged = list(sim.events)
        forged[bid] = dataclasses.replace(breach, data={**data, **extra})
        assert cause_violations(forged)
    line = f"{stamp(breach.tick).split(' ', 2)[2]} {note}"
    assert a["recent"].count(line) == 1
    a["recent"][-1] = line.replace(reason, "something else")
    assert cause_note_violations(sim)
    a["recent"].pop()
    tick = a["recent_ticks"].pop()
    assert cause_note_violations(sim)
    a["recent"].append(line)
    a["recent_ticks"].append(tick)
    for clipped in (False, True):
        if clipped:
            sim.state["tick"] += 1
            sim._note(0, "later " * 500)
        today, earlier, _ = place_own(a, sim.state, sim._own_lines(a))
        assert today.count(note) == 1 and not earlier
