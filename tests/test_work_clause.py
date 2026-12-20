"""Engine 158 (F-B): a promise of work, the `work` clause (structured v1), keyed off by default.

Wave F 01 §1.1 and Wave D 02 §3.2: in seed 31 Rodelu Isvone (farmer, family 4) falls sick on the first morning and
nobody covers his field. With the contracts stake's key `work` on, a held body's offer may promise coin for work: its
`later` names `work` {source: a plot, units: 1 to WORK_UNITS_MAX, for: one of the hirer's household}, and `pay_after`
dates the coin a slot after the work (PC-5). The worker weighs it as any promise (Contracts._will) from before it must
set out, sets out to the plot by rule (Contracts._work_due, from the top of _vow_due: no sim.py call site), works the
units there (Work._source_now: `produce {food, source, contract, clause}`, sold by no rule), and the clause is kept at
its units. The food the units made is still the worker's, so it is promised on, dated by a slot at least `window` off
(F1.1d), to the hirer (`work` 1 or "hirer") or to whom the work was for ("for", PC-4b). A worker sick at its due time
owes it at the next slot; one that let it lapse breaks it, which leaves the coin promised after it void, and works what
it left the next day (`mended`). A player's own work_at for that one, by the body that owes it, counts too.

Lane F-I wired the key's hunks in the lanes this one didn't own: persist.start's `work` (`--contracts-work`, which
`keyed` starts a world with), sim_player's and live.py's check of `later` against the world's key, own_acts' words
for a work clause's kept, breach and mended (contracts.work_act), and sim_economy._food_keep's count of the food owed
(F1.1c, Contracts._food_owed).
"""
import hashlib
import json
import sys

import pytest

from asiimov import live, persist, run as run_cli
from asiimov.contracts import DEFAULTS, SLOTS, WORK_ROUTES, WORK_UNITS_MAX, later_ok, next_slot, work_act
from asiimov.events import read_jsonl
from asiimov.inhabitant import view
from asiimov.invariants import Checker, contract_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION, Sim
from asiimov.sim_base import TICKS_PER_DAY
from asiimov.world import core_v2_stakes

SEED, AGENTS, DAYS = 31, 25, 3
RODELU, RODE, VONENE, ANDE = 11, 13, 14, 16  # Rodelu (farmer, family 4, sick from tick 36); Rode (trader) and Vonene
# (crafter), family 4; Ande (farmer, family 5)
PLOT = 1  # the plot Rodelu works
NOON, DUSK = 72, 108
WINDOW = DEFAULTS["window"]


ROUTE = None  # the contracts key `work` the next new world here starts with (keyed), or None: no key


def keyed(monkeypatch, route):
    """A new world whose contracts stake holds the key `work` (`route`), as `--contracts-work` starts one: persist.start
    records it in genesis."""
    monkeypatch.setattr(sys.modules[__name__], "ROUTE", route)


def start(path, player=None, days=DAYS):
    return persist.start(str(path), SEED, AGENTS, StubMind(), "id", player=player, days=days,
                         **core_v2_stakes(living_who=3, **({"contracts_work": ROUTE} if ROUTE is not None else {})))


class Play:
    """The player's script a tick at a time, through the Run (so the log is on disk, for a resume to match) and the
    Checker (every invariant, every tick)."""

    def __init__(self, run):
        self.run, self.sim, self.check = run, run.sim, Checker(run.sim)
        self.agents = self.sim.state["agents"]

    def tick(self, acts=()):
        sim, t, acts = self.sim, self.sim.state["tick"], list(acts)
        if acts:
            self.run.player[t] = acts
        self.check.before(acts)
        self.run.advance(t + 1)
        bad = self.check.after()
        assert bad == [], (t, bad)
        return sim.events

    def until(self, tick, each=None):
        while self.sim.state["tick"] < tick:
            self.tick(each() if each else ())

    def to(self, body, other, key):
        """Walk the held `body` to `other` until the view offers `key` toward it."""
        me = self.agents[body]
        for _ in range(120):
            if other in view(self.sim, body)["offer"].get(key, []):
                return
            pos = self.sim._pos(self.agents[other])
            self.tick([{"kind": "act", "action": "walk", "to": list(pos)}] if me["route"] is None else [])
        raise AssertionError(f"{body} never reached {other} for {key}")

    def at_source(self, body, sid):
        me, r = self.agents[body], self.sim.source(sid)
        for _ in range(120):
            if sid in view(self.sim, body)["offer"].get("work_at", []):
                return
            self.tick([{"kind": "act", "action": "walk", "to": r["at"]}] if me["route"] is None else [])
        raise AssertionError(f"{body} never reached source {sid}")


def hire_act(units=2, coin=6, due=DUSK, pay_after=True, worker=ANDE, source=PLOT, for_=RODELU):
    later = {"give": {"coin": coin}, "want": {}, "due": due, "work": {"source": source, "units": units, "for": for_}}
    return {"kind": "act", "action": "offer", "target": worker, "give": {}, "want": {},
            "later": {**later, **({"pay_after": 1} if pay_after else {})}}


def hire(play, **kw):
    """Rode, held from tick 40, walks to Ande and offers coin for the work. Returns the contract event."""
    play.until(40)
    play.tick([{"kind": "possess", "agent": RODE}])
    play.to(RODE, kw.get("worker", ANDE), "offer")
    n = len(play.sim.events)
    evs = play.tick([hire_act(**kw)])[n:]
    con, = [e for e in evs if e.kind == "contract"]
    return con


def of(events, kind, **match):
    return [e for e in events if e.kind == kind and all(e.data.get(k) == v for k, v in match.items())]


def record(sim, cid):
    return next((r for r in sim.state["contracts"]["open"] if r["id"] == cid), None)


def settle_pay(play, cid):
    """Once the work is kept the player pays: Rode walks to Ande and settles."""
    rec = record(play.sim, cid)
    if rec is None or rec["clauses"][1]["state"] == "open" or rec["clauses"][0]["state"] != "open":
        return []
    if ANDE in view(play.sim, RODE)["offer"].get("settle", []):
        return [{"kind": "act", "action": "settle", "target": ANDE}]
    me = play.agents[RODE]
    return [{"kind": "act", "action": "walk", "to": list(play.sim._pos(play.agents[ANDE]))}] if me["route"] is None else []


# ------------------------------------------------------------------ the words and the shapes
def test_later_names_work_only_with_the_key_and_strictly():
    ok = {"give": {"coin": 6}, "want": {}, "due": DUSK, "work": {"source": PLOT, "units": 2, "for": RODELU}}
    paid = {**ok, "pay_after": 1}
    for route in (1, "hirer", "for"):
        assert WORK_ROUTES[route] in ("hirer", "for")
        assert later_ok(ok, TICKS_PER_DAY, work=route) and later_ok(paid, TICKS_PER_DAY, work=route)
        assert later_ok({**ok, "give": {}}, TICKS_PER_DAY, work=route)  # work for nothing later is a favour asked
        for bad in ({**ok, "work": {**ok["work"], "units": 0}}, {**ok, "work": {**ok["work"], "units": WORK_UNITS_MAX + 1}},
                    {**ok, "work": {**ok["work"], "units": "2"}}, {**ok, "work": {"source": PLOT, "units": 2}},
                    {**ok, "work": {**ok["work"], "for": -1}}, {**ok, "work": {**ok["work"], "extra": 1}},
                    {**ok, "want": {"food": 1}}, {**ok, "give": {"food": 1}}, {**ok, "due": DUSK + 1},
                    {**ok, "pay_after": 0}, {**ok, "pay_after": None}, {**ok, "pay_after": True}, {**ok, "pay_after": 2},
                    {**ok, "give": {}, "pay_after": 1}, {**ok, "work": [PLOT, 2, RODELU]}):
            assert not later_ok(bad, TICKS_PER_DAY, work=route), bad
    for off in (0, None, 2, "x", True, "1"):  # off, or a value the key doesn't name: Engine 157's rule
        assert not later_ok(ok, TICKS_PER_DAY, work=off) and not later_ok(paid, TICKS_PER_DAY, work=off)
        assert not later_ok({"give": {"coin": 6}, "want": {}, "due": DUSK, "pay_after": 1}, TICKS_PER_DAY, work=off)
        assert later_ok({"give": {"coin": 6}, "want": {}, "due": DUSK}, TICKS_PER_DAY, work=off)
    assert not later_ok({"give": {"coin": 6}, "want": {}, "due": DUSK, "pay_after": 1}, TICKS_PER_DAY, work=1)
    assert work_act("kept", {"units": 2}, "Rode Isvone", "") == "did the 2 stretches of work I promised Rode Isvone"
    assert work_act("breach", {"units": 1}, "Rode Isvone", "by dusk on Day 1") == \
        "didn't do the 1 stretch of work I promised Rode Isvone by dusk on Day 1"
    assert work_act("mended", {"units": 3}, "Rode", "") == "did the 3 stretches of work I had promised Rode, late"


# ------------------------------------------------------------------ the field nobody covered
@pytest.mark.parametrize("route", [1, "hirer", "for"])
def test_cover_rodelus_field(tmp_path, monkeypatch, route):
    """Rode hires Ande to work Rodelu's plot, 2 units by dusk, the 6 coin due a slot after. Ande weighs it by its
    rule, sets out (`deliver_due` citing the contract and that decision), works the 2 units there, and the clause is
    kept; the 16 food they made is promised on, dated, to Rode or (under "for") to Rodelu, and handed over by Ande's
    own errand; the player pays with `settle`. Every invariant holds every tick, the log replays, and a run killed
    between the two units resumes to the same bytes."""
    keyed(monkeypatch, route)
    play = Play(start(tmp_path / "full"))
    sim, agents = play.sim, play.agents
    con = hire(play)
    pay, work = con.data["clauses"]
    assert con.actor == RODE and con.data["parties"] == [RODE, ANDE] and con.data["with"] == ANDE
    assert pay == {"by": RODE, "to": ANDE, "kind": "hand", "what": {"coin": 6}, "due": next_slot(DUSK, TICKS_PER_DAY),
                   "state": "open", "event": None, "after": 1}
    assert work == {"by": ANDE, "to": RODE, "kind": "work", "what": {}, "due": DUSK, "state": "open", "event": None,
                    "for": RODELU, "source": PLOT, "place": "field", "units": 2, "done": []}
    words = " ".join(agents[RODE]["recent"])
    assert "2 stretches of work at the field plot for Rodelu Isvone by dusk on Day 1" in words
    while not of(sim.events[con.id:], "kept", contract=con.id, clause=1):
        assert sim.state["tick"] <= DUSK
        play.tick()
    to = RODELU if route == "for" else RODE
    said = {a: " | ".join(agents[a]["recent"]) for a in (RODE, ANDE, RODELU)}
    assert "worked the field plot for Rodelu Isvone, as I promised Rode Isvone" in said[ANDE]
    assert "Ande Miroro worked the field plot for Rodelu Isvone, as they promised" in said[RODE]
    assert "Ande Miroro worked the field plot for me, as Rode Isvone asked" in said[RODELU]
    assert "Ande Miroro will hand me the " in said[to] and "I'll hand " in said[ANDE]
    play.until(2 * TICKS_PER_DAY + DUSK, lambda: settle_pay(play, con.id))
    evs = sim.events[con.id:]
    dec, = [e for e in evs if e.kind in ("weighed", "resolved") and e.data.get("contract") == con.id
            and e.data["clause"] == 1]
    assert dec.actor == ANDE and dec.data["keeps"] == 1 and dec.parents[0] == con.id
    go, = of(evs, "deliver_due", contract=con.id, clause=1)
    assert go.actor == ANDE and go.parents == [con.id, dec.id] and go.data["place"] == "field"
    units = of(evs, "produce", contract=con.id, clause=1)
    assert len(units) == 2 and all(p.actor == ANDE and p.data["source"] == PLOT and p.parents == [dec.id, go.id]
                                   and "for" not in p.data for p in units)
    kept, = of(evs, "kept", contract=con.id, clause=1)
    food = sum(p.data["food"] for p in units)
    assert kept.data == {"contract": con.id, "clause": 1, "to": RODE, "gives": {}, "units": 2,
                         "produce": [p.id for p in units]}
    assert kept.parents == [con.id, dec.id] and units[-1].tick == kept.tick <= DUSK
    assert not of(sim.events[units[0].id:kept.id], "sell") or all(  # no rule sells what the work made
        e.actor != ANDE for e in of(sim.events[units[0].id:kept.id], "sell"))
    fol, = [e for e in evs if e.kind == "contract" and e.data.get("follows") == [con.id, 1]]
    assert fol.actor == to and fol.data["parties"] == [to, ANDE] and fol.data["with"] == ANDE
    assert fol.parents[-1] == kept.id and fol.tick == kept.tick
    c, = fol.data["clauses"]
    assert (c["by"], c["to"], c["kind"], c["what"], c["state"]) == (ANDE, to, "hand", {"food": food}, "open")
    assert c["due"] % TICKS_PER_DAY in SLOTS and c["due"] >= kept.tick + WINDOW and "owed" not in c  # F1.1d: dated
    back, = of(evs, "kept", contract=fol.id, clause=0)
    assert back.actor == ANDE and back.data["to"] == to and back.data["gives"] == {"food": food}
    assert back.tick <= c["due"] and of(evs, "deliver_due", contract=fol.id)
    paid, = of(evs, "kept", contract=con.id, clause=0)
    act = sim.events[paid.parents[-1]]
    assert act.kind == "act" and act.data["action"] == "settle" and paid.data["gives"] == {"coin": 6}
    assert not of(evs, "breach") or all(e.data["contract"] not in (con.id, fol.id) for e in of(evs, "breach"))
    assert record(sim, con.id) is None and record(sim, fol.id) is None and "hired" not in agents[ANDE]
    sched = {k: list(v) for k, v in play.run.player.items()}
    end = sim.state["tick"]
    play.run.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()

    split = start(tmp_path / "split", player=sched)
    split.advance(units[0].tick + 1)  # killed between the two units
    assert sum(len(r["clauses"][1]["done"]) for r in split.sim.state["contracts"]["open"] if r["id"] == con.id) == 1
    assert split.sim.state["agents"][ANDE]["hired"] == {"contract": con.id, "clause": 1, "source": PLOT, "for": RODELU}
    split._snapshot()
    split.log.close()
    resumed = persist.resume(str(tmp_path / "split"), StubMind())
    resumed.advance(end)
    resumed.finish()
    assert (tmp_path / "full" / "events.jsonl").read_bytes() == (tmp_path / "split" / "events.jsonl").read_bytes()
    assert resumed.sim.state_hash() == sim.state_hash()


@pytest.mark.parametrize("worker", [ANDE, VONENE])
def test_breach_and_mend(tmp_path, monkeypatch, worker):
    """A worker that sets out too late (here: a start two ticks before its due time) leaves the work undone at its
    due time: a breach ("late": it meant to), naming the units it left; the coin promised after it is void, by that
    breach; Rode hears of it. From the next day the worker is out to work what it left (`mend_due`), works it at the
    plot in its work hours (a farmer at its own work there; a crafter by the side work's rule, Work._hire_kind), and
    makes it good (`mended`, citing the breach and the mend_due); the food it made is promised on, dated, as a kept
    clause's is."""
    keyed(monkeypatch, "hirer")
    monkeypatch.setattr(Sim, "_work_start", lambda self, c: c["due"] - 2)
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    name = agents[worker]["name"]
    con = hire(play, worker=worker)
    play.until(DUSK + 2)
    br, = of(sim.events[con.id:], "breach", contract=con.id, clause=1)
    left = br.data["units"]
    assert br.actor == worker and br.tick == DUSK + 1 and br.data["why"] == "late" and br.data["owed"] == {}
    assert br.data["mend"] == 1 and br.data["pay_void"] == 0 and left == 2 - len(br.data["done"]) >= 1
    rec = record(sim, con.id)
    assert rec is None or rec["clauses"][0]["state"] == "void"
    assert sim.state["contracts"]["mending"][-1] == {"breach": br.id, "work": left, "done": []}
    assert any(f"{name} promised me 2 stretches of work at the field plot for Rodelu Isvone by dusk on Day 1 and "
               "didn't do it" in x for x in agents[RODE]["recent"])
    assert any("didn't do the 2 stretches of work at the field plot for Rodelu Isvone I promised Rode Isvone" in x
               for x in agents[worker]["recent"])
    play.until(2 * TICKS_PER_DAY)
    evs = sim.events[br.id:]
    due, = of(evs, "mend_due", breach=br.id)
    assert due.actor == worker and due.parents == [br.id] and due.tick // TICKS_PER_DAY == 1
    units = of(evs, "produce", contract=con.id, clause=1)
    assert len(units) == left and all(p.actor == worker and p.data["source"] == PLOT and p.parents == [due.id]
                                      for p in units)
    m, = of(evs, "mended", breach=br.id)
    assert m.actor == worker and m.parents == [br.id, due.id] and m.data["produce"] == [p.id for p in units]
    assert m.data["units"] == left and m.data["gives"] == {}
    assert sim.state["contracts"].get("mending", []) == [] and "hired" not in agents[worker]
    fol, = [e for e in evs if e.kind == "contract" and e.data.get("follows") == [con.id, 1]]
    food = sum(sim.events[p].data["food"] for p in br.data["done"]) + sum(p.data["food"] for p in units)
    assert fol.parents[-1] == m.id and fol.data["clauses"][0]["what"] == {"food": food}
    assert fol.data["clauses"][0]["due"] >= m.tick + WINDOW
    assert any(f"{name} did the 2 stretches of work at the field plot for Rodelu Isvone they had promised me, late"
               in x for x in agents[RODE]["recent"])
    play.run.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_mend_left_undone_lapses_with_its_window(tmp_path, monkeypatch):
    """One out to make broken work good that doesn't (the player takes its body on its first day out and works
    nothing: a held body's rule work is the player's) is out to do it no more once `mend_days` have passed: the mend
    is dropped, `hired` with it, and nothing is made good."""
    keyed(monkeypatch, "hirer")
    monkeypatch.setattr(Sim, "_work_start", lambda self, c: c["due"] - 2)
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    con = hire(play)
    play.until(DUSK + 2)
    br, = of(sim.events[con.id:], "breach", contract=con.id, clause=1)
    while not of(sim.events[br.id:], "mend_due", breach=br.id):
        play.tick()
    assert agents[ANDE]["hired"]["breach"] == br.id
    play.tick([{"kind": "possess", "agent": ANDE}])
    end = br.tick + DEFAULTS["mend_days"] * TICKS_PER_DAY
    play.until(end + 1)
    assert agents[ANDE]["hired"]["breach"] == br.id  # (still within its window)
    play.tick()
    assert "hired" not in agents[ANDE] and not sim.state["contracts"].get("mending")
    assert not of(sim.events[br.id:], "mended") and not of(sim.events[br.id:], "produce", contract=con.id)
    play.run.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_sick_at_due(tmp_path, monkeypatch):
    """A worker sick in bed through its window owes the work at the next slot (`missed`, why "sick"), and breaks no
    word; the coin promised after it moves with it, a slot after again (`pay_due`)."""
    keyed(monkeypatch, "hirer")
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    con = hire(play)
    assert sim._make_sick(agents[ANDE], [con.id]) is not None  # ill through the window and past the due time
    play.until(DUSK + 2)
    evs = sim.events[con.id:]
    m, = of(evs, "missed", contract=con.id, clause=1)
    nxt = next_slot(DUSK, TICKS_PER_DAY)
    assert m.actor == ANDE and m.tick == DUSK + 1 and m.data["why"] == "sick" and m.data["due"] == nxt
    assert m.data["pay_due"] == next_slot(nxt, TICKS_PER_DAY) and m.parents[0] == con.id
    assert not of(evs, "breach") and not of(evs, "deliver_due", contract=con.id)
    rec = record(sim, con.id)
    assert rec["clauses"][1]["due"] == nxt and rec["clauses"][0]["due"] == next_slot(nxt, TICKS_PER_DAY)
    assert rec["clauses"][1]["state"] == rec["clauses"][0]["state"] == "open"


# test_off_by_default's world as Engine 157 (main, fd4274f3) wrote it, the engine's name set to "157" (as test_world's
# log_digest_as): 10 contracts (the player's, kept by Ande's errand, and the villagers' own), 8 deliveries, 9 kept, a
# breach and its mend
OFF_PIN = "38d026cf822eb8c0f8b5b12c9ede9b564686cd02f89353cde00e3d2c13eff9b8"


def test_off_by_default(tmp_path, no_engine_158):
    """With no key a world is Engine 157's: an offer that names work is refused before any roll, _food_owed counts
    nothing, and a played world's log is the bytes Engine 157 wrote (pinned from main, fd4274f3), with every 158 seam
    off (conftest `no_engine_158`: its held body would otherwise feed no dependant by rule)."""
    run = start(tmp_path / "w")
    play = Play(run)
    sim, agents = play.sim, play.agents
    assert sim._work_route() is None and "work" not in sim.state["stakes"]["contracts"]
    play.until(40)
    play.tick([{"kind": "possess", "agent": RODE}])
    play.to(RODE, ANDE, "offer")
    n, t = len(sim.events), sim.state["tick"]
    with pytest.raises(ValueError, match="later goes only on an offer"):
        sim.step([hire_act()])
    assert (len(sim.events), sim.state["tick"]) == (n, t)
    evs = play.tick([{"kind": "act", "action": "offer", "target": ANDE, "give": {"coin": 4}, "want": {},
                      "later": {"give": {}, "want": {"coin": 2}, "due": DUSK}}])[n:]
    con, = of(evs, "contract")
    food = []

    def owed():  # every open promise of food, and its debtor's _food_owed: 0, the key being off
        food.extend(sim._food_owed(agents[c["by"]]) for r in sim.state["contracts"]["open"] for c in r["clauses"]
                    if c["state"] == "open" and c["kind"] == "hand" and c["what"].get("food"))
        return []
    play.until(2 * TICKS_PER_DAY, owed)
    run.finish()
    assert food and set(food) == {0}
    kept, = of(sim.events, "kept", contract=con.id)
    assert kept.actor == ANDE and kept.data["gives"] == {"coin": 2}
    kinds = {e.kind for e in sim.events}
    assert {"kept", "breach", "mended"} <= kinds and "mend_due" not in kinds
    assert not [e for e in sim.events if e.kind == "produce" and "contract" in e.data]
    assert not [e for e in sim.events if e.kind == "contract" and "follows" in e.data]
    log = (tmp_path / "w" / "events.jsonl").read_bytes()
    genesis, rest = log.split(b"\n", 1)
    genesis = genesis.replace(f'"engine":"{ENGINE_VERSION}"'.encode(), b'"engine":"157"', 1)
    assert hashlib.sha256(genesis + b"\n" + rest).hexdigest() == OFF_PIN


def test_produce_counted_once(tmp_path, monkeypatch):
    """A unit counts toward one promise of work, once: a worker that owes work takes no second hire, even from
    someone else ("already promised", Contracts._work_limit); each unit is in its clause's `done` once; and the Checker
    refuses a unit counted twice, another body's produce, and a unit of the worker's own that names no clause."""
    keyed(monkeypatch, "for")
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    con = hire(play)
    saka = 12  # Saka Isvone, a guard of Rodelu's household too, and no contract with Ande
    play.tick([{"kind": "possess", "agent": saka}])
    play.to(saka, ANDE, "offer")
    assert not sim._between(saka, ANDE)
    n = len(sim.events)
    evs = play.tick([hire_act(units=1, coin=2, pay_after=False, source=0)])[n:]
    r, = [e for e in evs if e.kind == "receipt" and e.actor == saka]
    assert not [e for e in of(evs, "contract") if ANDE in e.data["parties"]]
    assert (r.data["ok"], r.data["why"]) == (False, "already promised")
    while not of(sim.events[con.id:], "produce", contract=con.id, clause=1):
        play.tick()
    w = record(sim, con.id)["clauses"][1]
    assert len(w["done"]) == 1 and contract_violations(sim) == []
    mine = next(e.id for e in sim.events if e.kind == "produce" and e.actor == ANDE and "contract" not in e.data)
    other = next(e.id for e in sim.events if e.kind == "produce" and e.actor != ANDE)
    for plant in ([w["done"][0]] * 2, [other], [mine]):
        was = list(w["done"])
        w["done"][:] = plant
        assert [x for x in contract_violations(sim) if x.startswith("contract ")], plant
        w["done"][:] = was
    assert contract_violations(sim) == []
    play.until(DUSK + 2)
    kept, = of(sim.events[con.id:], "kept", contract=con.id, clause=1)
    counted = [p for e in sim.events if e.kind in ("kept", "mended") for p in e.data.get("produce", [])]
    assert len(counted) == len(set(counted)) == 2 == len(kept.data["produce"])


def test_food_owed_helper(tmp_path, monkeypatch):
    """Contracts._food_owed (F1.1c, for sim_economy._food_keep at integration): the food a body owes under its open
    promises of goods, the follow-on of its work among them; 0 for work, coin or nothing owed, and 0 with the key off
    (test_off_by_default)."""
    keyed(monkeypatch, "hirer")
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    con = hire(play)
    assert sim._food_owed(agents[ANDE]) == 0 and sim._food_owed(agents[RODE]) == 0  # work, and coin
    play.until(DUSK + 1)
    fol, = [e for e in sim.events[con.id:] if e.kind == "contract" and e.data.get("follows") == [con.id, 1]]
    food = fol.data["clauses"][0]["what"]["food"]
    assert sim._food_owed(agents[ANDE]) == food and sim._food_owed(agents[RODE]) == 0
    while record(sim, fol.id) is not None:
        play.tick()
    assert sim._food_owed(agents[ANDE]) == 0


@pytest.mark.parametrize("how", ["release", "settle"])
def test_player_work_at_for_counts_toward_clause(tmp_path, monkeypatch, how):
    """The player takes the body that owes the work: its own work_at for Rodelu at that plot counts toward the
    clause (each `produce {food, source, for}` citing the act), which the rule leaves open while the player holds
    the body; the player keeps it with `settle` to the hirer, or lets the body go and the rule keeps it at its units.
    Either way the food is promised on."""
    keyed(monkeypatch, "hirer")
    play = Play(start(tmp_path / "w"))
    sim, agents = play.sim, play.agents
    con = hire(play, due=TICKS_PER_DAY + NOON)
    play.tick([{"kind": "possess", "agent": ANDE}])
    play.at_source(ANDE, PLOT)
    n = len(sim.events)
    play.tick([{"kind": "act", "action": "work_at", "source": PLOT, "for": RODELU}])
    act, = [e for e in sim.events[n:] if e.kind == "act" and e.origin == "player"]
    for _ in range(40):
        if len(record(sim, con.id)["clauses"][1]["done"]) >= 2:
            break
        play.tick()
    w = record(sim, con.id)["clauses"][1]
    units = [sim.events[p] for p in w["done"]]
    assert len(units) == 2 and all(p.kind == "produce" and p.data["for"] == RODELU and p.parents == [act.id]
                                   for p in units)
    assert w["state"] == "open" and not of(sim.events[con.id:], "kept", contract=con.id, clause=1)  # the player's
    if how == "release":
        play.tick([{"kind": "possess", "agent": RODE}])
        play.tick()
        kept, = of(sim.events[con.id:], "kept", contract=con.id, clause=1)
    else:
        me, rode = agents[ANDE], agents[RODE]
        for _ in range(120):
            if sim._near(me, rode) and not rode["asleep"]:
                break
            play.tick([{"kind": "act", "action": "walk", "to": list(sim._pos(rode))}] if me["route"] is None else [])
        n = len(sim.events)
        play.tick([{"kind": "act", "action": "settle", "target": RODE}])
        kept, = of(sim.events[n:], "kept", contract=con.id, clause=1)
        settle, = [e for e in sim.events[n:] if e.kind == "act" and e.data["action"] == "settle"]
        r, = [e for e in sim.events[n:] if e.kind == "receipt" and e.data["action"] == "settle"]
        assert kept.parents == [con.id, settle.id] and (r.data["ok"], r.data["why"]) == (True, "settled")
    assert kept.data["produce"] == [p.id for p in units] and kept.actor == ANDE and kept.data["gives"] == {}
    assert [e for e in sim.events[kept.id:] if e.kind == "contract" and e.data.get("follows") == [con.id, 1]]
    play.run.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_keyed_world_holds_every_invariant_for_six_days(tmp_path, monkeypatch):
    """The soak (Blueprint §4.3): 25 villagers, seed 31, six days, the key on ("for"), Rode hiring Ande for Rodelu's
    field on the first day and Isbari on the third; every invariant holds every tick, and the log replays."""
    keyed(monkeypatch, "for")
    play = Play(start(tmp_path / "w", days=6))
    sim, agents = play.sim, play.agents
    con = hire(play)
    play.until(2 * TICKS_PER_DAY + 40, lambda: settle_pay(play, con.id))
    play.to(RODE, 15, "offer")
    n = len(sim.events)
    t = sim.state["tick"]
    evs = play.tick([hire_act(units=3, coin=8, due=(t // TICKS_PER_DAY + 1) * TICKS_PER_DAY + NOON, worker=15)])[n:]
    second, = [e for e in evs if e.kind == "contract" and e.data["parties"] == [RODE, 15]]
    play.until(6 * TICKS_PER_DAY)
    play.run.finish()
    ends = [e for e in sim.events if e.kind in ("kept", "breach") and e.data.get("clause") == 1
            and e.data.get("contract") in (con.id, second.id)]
    assert {e.data["contract"] for e in ends} == {con.id, second.id} and len(ends) == 2
    assert len([e for e in sim.events if e.kind == "contract" and "follows" in e.data]) >= 1
    assert sim.state["contracts"].get("mending", []) == [] or all("work" not in m for m in sim.state["contracts"]["mending"])
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_the_key_reaches_genesis_through_the_launchers(tmp_path):
    """`--contracts-work` (WorldSpec.contracts_work, persist.start's `work`) starts a world whose contracts stake holds
    the key, with --core-v2 (its contracts, goods work and side work: a hand that is no farmer works its units by the
    side rule); without those it is refused before any folder is made, and a resume can't add it. With the key on,
    live's verbs offer `later.work` and `pay_after`; with it off, as Engine 157's, they don't."""
    out = tmp_path / "w"
    run_cli.main(["--core-v2", "--contracts-work", "for", "--agents", "25", "--seed", "31", "--days", "1",
                  "--out", str(out)])
    assert read_jsonl(str(out / "events.jsonl"))[0].data["population"]["stakes"]["contracts"]["work"] == "for"
    assert json.loads((out / "run.json").read_text())["contracts"]["work"] == "for"
    with pytest.raises(SystemExit, match="--contracts-work goes with --contracts and --goods-work --goods-side"):
        run_cli.main(["--sandbox", "--contracts-work", "hirer", "--days", "1", "--out", str(tmp_path / "x")])
    assert not (tmp_path / "x").exists()
    with pytest.raises(SystemExit, match="started without --contracts-work hirer"):
        run_cli.main(["--resume", "--core-v2", "--contracts-work", "hirer", "--days", "2", "--out", str(out)])
    with pytest.raises(ValueError, match="work is a part of the contracts stake"):
        persist.start(str(tmp_path / "y"), 1, 8, StubMind(), work="hirer")
    with pytest.raises(ValueError, match="work needs goods with work and side work"):
        persist.start(str(tmp_path / "z"), 1, 8, StubMind(), contracts=True, work="hirer")
    for route, want in (("hirer", True), (None, False)):
        runner = live.LiveRunner(str(tmp_path / f"live-{route}"), StubMind(), agents=8,
                                 **core_v2_stakes(**({"contracts_work": route} if route else {})))
        try:
            later = runner.verbs()["act"]["later"]
            assert ("work" in later and "pay_after" in later) == want, later
            if want:
                assert later["work"]["units"] == [1, WORK_UNITS_MAX] and later["pay_after"] == [1]
                assert later["work"]["source"] == [0, len(runner.sim.state["sources"]["list"]) - 1]
        finally:
            runner.close()


def test_living_world_work_breach_leaves_aim_on_clean_across_repro_seeds(tmp_path):
    """A broken work clause (with pay_after voided) ends a living THEIRS aim citing the breach, never the aim itself,
    and holds every Checker invariant across all six review repro worlds."""
    breaches, settled = 0, 0
    for seed, who in ((5, 0), (16, 0), (17, 0), (26, 0), (30, 0), (53, 3)):
        run = persist.start(str(tmp_path / f"s{seed}"), seed, AGENTS, StubMind(), "id", days=3,
                            **core_v2_stakes(living_who=who, contracts_work="hirer"))
        try:
            sim, check = run.sim, Checker(run.sim)
            ag, fams = sim.state["agents"], sim.state["families"]

            def tick(acts=()):
                t = sim.state["tick"]
                if acts:
                    run.player[t] = list(acts)
                check.before(list(acts))
                run.advance(t + 1)
                assert check.after() == [], (seed, who, t)

            adults = [a for a in ag if a["role"] not in ("child", "elder")]
            h = max((a for a in adults if len(fams[a["family"]]["members"]) >= 2),
                    key=lambda a: (a["inv"]["coin"], -a["id"]))
            x = next(m for m in fams[h["family"]]["members"] if m != h["id"])
            f = next(a for a in adults if a["family"] != h["family"] and a["role"] == "farmer")
            plot = next(r["id"] for r in sim.state["sources"]["list"]
                        if "good" not in sim._work()["sources"][r["kind"]])
            while sim.state["tick"] < 40:
                tick()
            tick([{"kind": "possess", "agent": h["id"]}])
            for _ in range(160):
                if f["id"] in view(sim, h["id"])["offer"].get("offer", []):
                    break
                tick([{"kind": "act", "action": "walk", "to": list(sim._pos(f))}] if h["route"] is None else [])
            con = None
            for due in (108, TICKS_PER_DAY + 72, TICKS_PER_DAY + 108):
                if due <= sim.state["tick"]:
                    continue
                n = len(sim.events)
                tick([{"kind": "act", "action": "offer", "target": f["id"], "give": {}, "want": {},
                       "later": {"give": {"coin": 3}, "want": {}, "due": due, "pay_after": 1,
                                 "work": {"source": plot, "units": 2, "for": x}}}])
                con = next((e for e in sim.events[n:] if e.kind == "contract"), None)
                if con is not None:
                    break
            assert con is not None, seed
            while sim.state["tick"] < 2 * TICKS_PER_DAY:
                tick()
            brs = [e for e in sim.events if e.kind == "breach" and e.data.get("contract") == con.id
                   and e.data.get("pay_void") == 0]
            breaches += len(brs)
            for b in brs:
                ends = [e for e in sim.events if e.kind == "life" and e.actor == f["id"]
                        and (e.data.get("aim_end") or {}).get("why") == "settled"
                        and (e.data.get("aim_end") or {}).get("on") == "theirs"]
                settled += sum(e.parents == [b.id] for e in ends)
            if seed == 16:
                run.finish()
                assert replay(sim.events).state_hash() == sim.state_hash()
        finally:
            if not sim.events or sim.events[-1].kind != "end":
                run.finish()
    assert breaches >= 1 and settled >= 1


def test_work_clause_stays_off_mine_side_while_pay_after_stays_on_theirs_and_void_settles(tmp_path):
    """A work clause is excluded from aim_on MINE/THEIRS while its open pay_after coin clause sits on THEIRS; when
    the work clause breaks with pay_void, THEIRS settles citing the breach with 0 Checker violations."""
    run = persist.start(str(tmp_path / "w"), 16, AGENTS, StubMind(), "id", days=3,
                        **core_v2_stakes(living_who=0, contracts_work="hirer"))
    try:
        sim, check = run.sim, Checker(run.sim)
        ag, fams = sim.state["agents"], sim.state["families"]

        def tick(acts=()):
            t = sim.state["tick"]
            if acts:
                run.player[t] = list(acts)
            check.before(list(acts))
            run.advance(t + 1)
            assert check.after() == [], t

        adults = [a for a in ag if a["role"] not in ("child", "elder")]
        h = max((a for a in adults if len(fams[a["family"]]["members"]) >= 2),
                key=lambda a: (a["inv"]["coin"], -a["id"]))
        x = next(m for m in fams[h["family"]]["members"] if m != h["id"])
        f = next(a for a in adults if a["family"] != h["family"] and a["role"] == "farmer")
        plot = next(r["id"] for r in sim.state["sources"]["list"]
                    if "good" not in sim._work()["sources"][r["kind"]])
        while sim.state["tick"] < 40:
            tick()
        tick([{"kind": "possess", "agent": h["id"]}])
        for _ in range(160):
            if f["id"] in view(sim, h["id"])["offer"].get("offer", []):
                break
            tick([{"kind": "act", "action": "walk", "to": list(sim._pos(f))}] if h["route"] is None else [])
        con = None
        for due in (108, TICKS_PER_DAY + 72, TICKS_PER_DAY + 108):
            if due <= sim.state["tick"]:
                continue
            n = len(sim.events)
            tick([{"kind": "act", "action": "offer", "target": f["id"], "give": {}, "want": {},
                   "later": {"give": {"coin": 3}, "want": {}, "due": due, "pay_after": 1,
                             "work": {"source": plot, "units": 2, "for": x}}}])
            con = next((e for e in sim.events[n:] if e.kind == "contract"), None)
            if con is not None:
                break
        assert con is not None
        assert sim._side_open(f["id"], h["id"], "mine") == []
        assert sim._side_open(f["id"], h["id"], "theirs") == [con.id]
        while sim.state["tick"] < 2 * TICKS_PER_DAY:
            tick()
        (br,) = [e for e in sim.events if e.kind == "breach" and e.data.get("contract") == con.id
                 and e.data.get("pay_void") == 0]
        assert sim._side_open(f["id"], h["id"], "theirs") == []
        assert sim._side_cleared(f["id"], h["id"], "theirs", con.id) == br.id
        (end,) = [e for e in sim.events if e.kind == "life" and e.actor == f["id"]
                  and (e.data.get("aim_end") or {}).get("why") == "settled"
                  and (e.data.get("aim_end") or {}).get("on") == "theirs"]
        assert end.parents == [br.id]
        run.finish()
        assert replay(sim.events).state_hash() == sim.state_hash()
    finally:
        if not sim.events or sim.events[-1].kind != "end":
            run.finish()
