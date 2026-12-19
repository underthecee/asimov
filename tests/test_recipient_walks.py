"""Engine 157 (E2B), P1-5: the one owed walks too, and a `missed` says where the other side was.

Plan 02 F30: the player waited at the plaza at 16:00 with the hoe and Ande never came, since only the one who owes
walks. Now, for an open hand or come clause owed to a villager, at a place and an hour, in a contract the two confirmed,
the villager decides once whether it means to be there (contracts.RECIPIENT_WALKS), and if it does it sets out as the one
who owes does (`deliver_due` "as" "recipient", a `go` step) and waits its hour there. In a world where causes decide
(the contracts key `cause`, as core v2 has it; Steering S1(b)) that is its rule, never a roll (Contracts._meet_cause: a
`resolved` "as" "recipient", "word" unless a promise of its own holds it elsewhere then, "clash", or it can't stand the
one who owes, "grudge"); anywhere else it is one keyed roll on its nature (a `weighed` "as" "recipient", stream
`meet:{a}:{contract}:{clause}`, index the clause's `at`). A body a player holds is never walked to be owed: it goes
where its player takes it. A `missed` gains `other` (MISSED_OTHER): where the one owed was as the hour passed, what it
was doing, and `seen` where the one who owes saw them then, which alone lets `other` reach a client (inhabitant.scrub,
Wave D G7).

The scene is test_engine_155_promises' Play: seed 4, 12 villagers, core v2, the player holds Talu (11, a crafter with
four wood) beside Denene (0) at the workshop and promises "2 wood at the market today at 11", which Denene confirms.
RollPlay is the same scene in a world without the key `cause`. Lane I's Checker knows the walk and both decisions, so
every play here is Checker-clean.
"""
from dataclasses import asdict, replace

from asiimov import contracts, persist
from asiimov.contracts import GRUDGE
from asiimov.inhabitant import scrub
from asiimov.interpret import NO_PLACE
from asiimov.invariants import Checker, cause_violations
from asiimov.replay import replay
from asiimov.world import core_v2_stakes
from test_dialogue_deals import DealMind, _deal_read
from test_engine_155_promises import Play, settled
from test_sayback_and_acts_bridge import step, world
from test_sayback_meetings import VISIT, proposal
from test_twoway import of

BODY, OWED = 11, 0
LINE = "I'll bring you 2 wood at the market today at 11"


class RollPlay(Play):
    """Play's scene in a world whose promises are kept or broken by contract-1's keyed rolls (no key `cause`)."""

    def __init__(self, path, body, target):
        mind = DealMind(yesnos={"yes": "yes"})
        self.sim = persist.start(str(path), 4, 12, mind, **core_v2_stakes(living_who=3, contracts_cause=False)).sim
        self.sim.run_until(60)
        assert not self.sim._contract_params().get("cause")
        self.check = Checker(self.sim)
        self.a, self.t = (self.sim.state["agents"][i] for i in (body, target))
        self.faults, self.expected = [], []
        assert self.check.step([{"kind": "possess", "agent": body}]) == []


def _mine(events):
    """The one owed's decisions: its `resolved` (by rule) or `weighed` (by roll) "as" "recipient"."""
    return [e for e in events if e.kind in ("resolved", "weighed") and e.data.get("as") == "recipient"]


def _go(p, place):
    p.faults.extend(p.check.step([{"kind": "act", "action": "go_to", "place": place}]))


def _until(p, cond, ticks=30):
    for _ in range(ticks):
        if cond():
            return
        p.step()
    raise AssertionError("never")


def _spy(monkeypatch, sim) -> list:
    """Every keyed stream drawn from here on."""
    streams, at = [], sim.rng.at

    def spy(stream, index, lo, hi):
        streams.append(stream)
        return at(stream, index, lo, hi)
    monkeypatch.setattr(sim.rng, "at", spy)
    return streams


def test_the_one_owed_walks_to_the_place_and_the_handover_keeps_the_word(tmp_path, monkeypatch):
    p = Play(tmp_path, BODY, OWED)
    drawn = _spy(monkeypatch, p.sim)
    con = p.promise(where="the market", hour=11)
    c = con.data["clauses"][0]
    assert (c["by"], c["to"], c["place"], c["at"]) == (BODY, OWED, "market", 66) and "confirmed" in con.data
    _until(p, lambda: of(p.sim.events, "deliver_due"))
    r, = _mine(p.sim.events)  # where causes decide, her rule: nothing in the way, so she goes, and nothing is drawn
    assert (r.kind, r.origin, r.actor, r.parents) == ("resolved", "rule", OWED, [con.id])
    assert r.data == {"contract": con.id, "clause": 0, "to": BODY, "as": "recipient", "keeps": 1, "cause": "word"}
    assert not [x for x in drawn if x.startswith("meet:")] and not of(p.sim.events, "weighed")
    d, = of(p.sim.events, "deliver_due")
    assert d.actor == OWED and d.parents == [con.id, r.id]
    assert d.data == {"to": BODY, "contract": con.id, "clause": 0, "place": "market", "as": "recipient"}
    clause = p.sim._contract(con.id)["clauses"][0]
    assert (clause["meet_will"], clause["meet_weighed"]) == (1, r.id)
    ov = p.t["override"]
    assert ov["do"] == "go" and ov["place"] == "market" and ov["as"] == "recipient" and ov["vow"] == [con.id, 0]
    _go(p, "market")
    _until(p, lambda: p.a["place"] == "market" and p.a["route"] is None and p.t["place"] == "market")
    assert p.sim._near(p.a, p.t)  # she came: the two meet where the word said
    settled(p.give(wood=2), con)
    p.step()
    assert (p.t["override"] or {}).get("as") != "recipient"  # her wait ends with the clause
    assert not of(p.sim.events, "breach") and not of(p.sim.events, "missed")
    for _ in range(4):
        p.step()
    assert p.faults == []
    p.sim.finish()
    assert replay(p.sim.events).state_hash() == p.sim.state_hash()


def test_in_a_world_without_causes_the_one_owed_rolls_once(tmp_path):
    """Where no key `cause` decides, her going is one keyed roll on her nature, as contract-1's keep roll is: drawn the
    first tick it is asked, held on the clause, recomputable from the log, and cited by her walk."""
    p = RollPlay(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    c = con.data["clauses"][0]
    _until(p, lambda: of(p.sim.events, "deliver_due"))
    w, = _mine(p.sim.events)
    stream = f"meet:{OWED}:{con.id}:0"
    assert (w.kind, w.origin, w.actor, w.parents) == ("weighed", "chance", OWED, [con.id])
    assert w.data == {"contract": con.id, "clause": 0, "to": BODY, "as": "recipient", "keeps": 1, "stream": stream,
                      "index": c["at"], "roll": w.data["roll"], "limit": w.data["limit"]}
    assert w.data["roll"] == p.sim.rng.at(stream, c["at"], 0, 999) < w.data["limit"]  # recomputable from the log
    d, = of(p.sim.events, "deliver_due")
    assert d.actor == OWED and d.parents == [con.id, w.id] and d.data["as"] == "recipient"
    clause = p.sim._contract(con.id)["clauses"][0]
    assert (clause["meet_will"], clause["meet_weighed"]) == (1, w.id)
    for _ in range(3):
        p.step()
    assert len(_mine(p.sim.events)) == 1 and not of(p.sim.events, "resolved")
    assert p.faults == []


def test_seam_off_only_the_one_who_owes_walks(tmp_path, monkeypatch):
    monkeypatch.setattr(contracts, "RECIPIENT_WALKS", False)
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    for _ in range(8):
        p.step()
    assert not _mine(p.sim.events)
    assert not of(p.sim.events, "deliver_due") and p.t["place"] != "market"
    assert "meet_will" not in p.sim._contract(con.id)["clauses"][0]
    assert p.faults == []  # 156's play, whole


def test_a_wait_alone_says_where_the_other_was(tmp_path, monkeypatch):
    """The player stands at the market with the wood all hour and she doesn't come (her walk set off here, as in 156):
    the `missed` "alone" says where she was as the hour passed, what she was doing, and whether the body saw her then
    (`seen`); only a sighting lets `other` reach the player's client (Wave D G7)."""
    monkeypatch.setattr(contracts, "RECIPIENT_WALKS", False)
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    _go(p, "market")
    c = con.data["clauses"][0]
    while p.sim.state["tick"] <= c["due"]:
        p.step()
    seen = {"place": p.t["place"], "activity": p.t["activity"]}
    events = p.step()
    m, = of(events, "missed")
    assert m.actor == BODY and m.data["why"] == "alone"
    assert m.data["other"] == {**seen, **({"seen": 1} if p.sim.sees(p.a, p.t) else {})}
    assert seen["place"] != "market" and "seen" not in m.data["other"]  # she was off at work, out of the body's sight
    shown = scrub(asdict(m), BODY)
    assert "other" not in shown["data"] and shown["data"]["why"] == "alone"  # so the client is never told where
    assert p.faults == []
    monkeypatch.setattr(contracts, "MISSED_OTHER", False)
    assert contracts.Contracts._missed_other(p.sim, c) == {}


def test_a_sighting_alone_lets_other_reach_the_client():
    """inhabitant.scrub: the player's own `missed` keeps `other` only with `seen` 1; another villager's `missed` shows
    only SEEN's fields, never `why` or `other`."""
    other = {"place": "plaza", "activity": "work"}
    e = {"id": 9, "tick": 70, "kind": "missed", "origin": "rule", "actor": BODY, "parents": [3],
         "data": {"contract": 3, "clause": 0, "to": OWED, "due": 72, "why": "alone", "other": other}}
    assert "other" not in scrub(e, BODY)["data"]
    seen = {**e, "data": {**e["data"], "other": {**other, "seen": 1}}}
    assert scrub(seen, BODY)["data"]["other"] == {**other, "seen": 1}
    assert scrub(seen, OWED)["data"] == {"contract": 3, "clause": 0, "to": OWED, "due": 72}


def test_the_decision_is_made_once_and_held_on_the_clause(tmp_path, monkeypatch):
    """One decision a clause, the first tick it is asked: a roll on a stream of its own where no key `cause` decides
    (who else is around moves nothing), and its rule where one does. Asked again, neither is made again."""
    for play in (RollPlay, Play):
        p = play(tmp_path / play.__name__, BODY, OWED)
        con = p.promise(where="the market", hour=11)
        for _ in range(3):
            p.step()
        first, = _mine(p.sim.events)
        assert first.kind == ("weighed" if play is RollPlay else "resolved")
        if play is RollPlay:
            assert first.data["stream"] == f"meet:{OWED}:{con.id}:0"
        for _ in range(3):
            p.step()
        assert _mine(p.sim.events) == [first]
        assert p.faults == []


def test_a_grudge_or_a_clash_keeps_the_one_owed_away(tmp_path):
    """Contracts._meet_cause, where causes decide: nothing in the way is "word"; an affinity at or under GRUDGE toward
    the one who owes is "grudge", citing the change behind it; a promise of her own whose hour is within the hour of
    this one, elsewhere, holds her there ("clash", citing that contract). Her own half of this same meeting holds
    nothing."""
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    sim, rec = p.sim, p.sim._contract(con.id)
    assert sim._meet_cause(p.t, p.a, rec, 0) == ("word", [], {})
    rel = p.t["relationships"].setdefault(str(BODY), {"affinity": 0})
    was = dict(rel)
    rel.update(affinity=GRUDGE, cause=con.id)
    assert sim._meet_cause(p.t, p.a, rec, 0) == ("grudge", [con.id], {"affinity": GRUDGE})
    rel.clear()
    rel.update(was)
    at = rec["clauses"][0]["at"]
    mine = {"id": con.id + 1000, "made": 0, "parties": [OWED, 5], "clauses": [
        {"by": OWED, "to": 5, "kind": "come", "what": {}, "due": at, "at": at + 3, "place": "plaza", "state": "open",
         "event": None}]}
    open_ = sim.state["contracts"]["open"]
    open_.append(mine)
    try:
        assert sim._meet_cause(p.t, p.a, rec, 0) == ("clash", [mine["id"]], {"with": mine["id"]})
        mine["clauses"][0].update(to=BODY, place="market")  # her own half of this meeting: no clash
        assert sim._meet_cause(p.t, p.a, rec, 0) == ("word", [], {})
        mine["clauses"][0].update(to=5, place="plaza", will=0)  # a promise she has given up holds her nowhere
        assert sim._meet_cause(p.t, p.a, rec, 0) == ("word", [], {})
    finally:
        open_.remove(mine)


def test_the_checker_holds_the_recipients_decision_to_its_rule(tmp_path):
    """cause_violations: the one owed's `resolved` is read apart from the decision of the one who owes, and held to
    its rule: "word" goes and cites nothing, a grudge holds an affinity at or under GRUDGE, nothing else is a cause,
    and a clause is decided once."""
    p = Play(tmp_path, BODY, OWED)
    p.promise(where="the market", hour=11)
    _until(p, lambda: _mine(p.sim.events))
    r, = _mine(p.sim.events)
    events = p.sim.events[:r.id + 1]
    assert cause_violations(events) == []

    def forged(**data):
        return replace(r, data={**r.data, **data})
    for bad in (dict(keeps=0), dict(cause="hungry"), dict(cause="grudge", keeps=0),
                dict(cause="grudge", keeps=0, affinity=GRUDGE + 1), dict(to=OWED)):
        assert cause_violations([*events[:-1], forged(**bad)]), bad
    assert cause_violations([*events[:-1], forged(cause="grudge", keeps=0, affinity=GRUDGE)]) == []
    again = replace(r, id=r.id + 1)
    assert cause_violations([*events, again])  # decided twice


def test_recipient_walk_resumes_byte_identical(tmp_path):
    """A run cut between her decision and her walk, resumed from its snapshot, writes the same bytes."""
    read = _deal_read("promises", what="wood", count="2", day="today", hour="11", where="the market", quote=LINE)

    def start(path, sched=None):
        return persist.start(str(path), 4, 12, DealMind(interprets={LINE: read}, yesnos={"yes": "yes"}), "id",
                             days=3, player=sched, **core_v2_stakes(living_who=3))

    full = start(tmp_path / "full")
    full.advance(60)
    sim = full.sim

    def adv(acts):
        t = sim.state["tick"]
        full.player[t] = acts
        full.advance(t + 1)

    adv([{"kind": "possess", "agent": BODY}])
    adv([{"kind": "act", "action": "say", "target": OWED, "text": LINE}])
    adv([{"kind": "act", "action": "say", "target": OWED, "text": "yes"}])
    decided_at = None
    for _ in range(6):
        adv([])
        w = _mine(sim.events)
        if w and decided_at is None:
            decided_at = w[0].tick
    assert decided_at is not None and [e for e in sim.events if e.kind == "deliver_due"]
    end = sim.state["tick"] + 10
    full.advance(end)
    sched = {k: list(v) for k, v in full.player.items()}
    full.finish()

    split = start(tmp_path / "split", sched)
    split.advance(decided_at + 1)
    split._snapshot()
    split.log.close()
    resumed = persist.resume(str(tmp_path / "split"), DealMind(interprets={LINE: read}, yesnos={"yes": "yes"}))
    resumed.advance(end)
    resumed.finish()
    assert (tmp_path / "full" / "events.jsonl").read_bytes() == (tmp_path / "split" / "events.jsonl").read_bytes()
    assert resumed.sim.state_hash() == sim.state_hash()


def test_a_word_with_no_place_has_no_recipient_walk(tmp_path):
    p = Play(tmp_path, BODY, OWED)
    p.promise(where=NO_PLACE, hour=11)
    for _ in range(6):
        p.step()
    assert not _mine(p.sim.events)
    assert p.faults == []


def test_a_body_the_player_holds_is_never_walked_to_be_owed():
    """test_sayback_meetings' visit: villager 1 is to come and see the player's body (0) at 0's home at noon tomorrow,
    and the player leaves the body idle all the while. The one who owes walks; the held body it is owed to is never
    walked or weighed by the rule, idle or not (the player's half of a meeting is the player's, plans-2a), and every
    tick is Checker-clean."""
    sim = world()
    proposal(sim, VISIT)
    step(sim, VISIT)
    con, = of(step(sim, "yes"), "contract")
    c, = con.data["clauses"]
    assert (c["by"], c["to"], c["kind"], c["place"]) == (1, 0, "come", sim.state["agents"][0]["home"])
    while sim.state["tick"] <= c["due"] + 1:
        step(sim)
    assert sim._possessed(sim.state["agents"][0]) and sim._idle(sim.state["agents"][0])
    assert of(sim.events, "deliver_due") and not [e for e in sim.events if e.data.get("as") == "recipient"]
