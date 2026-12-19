"""Engine 157 (E2B), P1-5: the one owed walks too, and a `missed` says where the other side was.

Plan 02 F30: the player waited at the plaza at 16:00 with the hoe and Ande never came, since only the one who owes
walks. Now, for an open hand or come clause owed to a villager, at a place and an hour, in a contract the two confirmed,
whether it means to be there is one keyed roll on its nature (contracts.RECIPIENT_WALKS: a `weighed` "as" "recipient",
stream `meet:{a}:{contract}:{clause}`, index the clause's `at`), and if it does it sets out as the one who owes does
(`deliver_due` "as" "recipient", a `go` step) and waits its hour there. A body a player holds is never walked to be
owed: it goes where its player takes it. A `missed` gains `other` (MISSED_OTHER): where the one owed was as the hour
passed, and what it was doing.

The scene is test_engine_155_promises' Play: seed 4, 12 villagers, core v2, the player holds Talu (11, a crafter with
four wood) beside Denene (0) at the workshop and promises "2 wood at the market today at 11", which Denene confirms.

Lane I's Checker does not know the walk yet (blueprint §2.5): its agenda check reads a `go` step "as" "recipient" as an
errand with no clause of the walker's, and in a `cause` world it reads every `weighed` as a keep roll. Those two
messages, about the recipient's own events, are the only ones these plays may raise (LANE_I).
"""
import pytest

from asiimov import contracts, persist
from asiimov.interpret import NO_PLACE
from asiimov.replay import replay
from asiimov.world import core_v2_stakes
from test_dialogue_deals import DealMind, _deal_read
from test_engine_155_promises import Play, settled
from test_sayback_and_acts_bridge import step, world
from test_sayback_meetings import VISIT, proposal
from test_twoway import of

BODY, OWED = 11, 0
LINE = "I'll bring you 2 wood at the market today at 11"


def _lane_i(fault: str, sim) -> bool:
    """A Checker message lane I's §2.5 items retire: the recipient's go step, or its roll read as a keep roll."""
    if "'as': 'recipient'" in fault:
        return True
    if "a keep roll in a world where causes decide" in fault:
        eid = int(fault.split("event ", 1)[1].split(":", 1)[0])
        return sim.events[eid].data.get("as") == "recipient"
    return False


def _unexpected(p):
    return [f for f in p.faults if not _lane_i(f, p.sim)]


def _go(p, place):
    p.faults.extend(p.check.step([{"kind": "act", "action": "go_to", "place": place}]))


def _until(p, cond, ticks=30):
    for _ in range(ticks):
        if cond():
            return
        p.step()
    raise AssertionError("never")


def test_the_one_owed_walks_to_the_place_and_the_handover_keeps_the_word(tmp_path):
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    c = con.data["clauses"][0]
    assert (c["by"], c["to"], c["place"], c["at"]) == (BODY, OWED, "market", 66) and "confirmed" in con.data
    _until(p, lambda: of(p.sim.events, "deliver_due"))
    w, = [e for e in of(p.sim.events, "weighed") if e.data.get("as") == "recipient"]
    stream = f"meet:{OWED}:{con.id}:0"
    assert (w.origin, w.actor, w.parents) == ("chance", OWED, [con.id])
    assert w.data == {"contract": con.id, "clause": 0, "to": BODY, "as": "recipient", "keeps": 1, "stream": stream,
                      "index": c["at"], "roll": w.data["roll"], "limit": w.data["limit"]}
    assert w.data["roll"] == p.sim.rng.at(stream, c["at"], 0, 999) < w.data["limit"]  # recomputable from the log
    d, = of(p.sim.events, "deliver_due")
    assert d.actor == OWED and d.parents == [con.id, w.id]
    assert d.data == {"to": BODY, "contract": con.id, "clause": 0, "place": "market", "as": "recipient"}
    clause = p.sim._contract(con.id)["clauses"][0]
    assert (clause["meet_will"], clause["meet_weighed"]) == (1, w.id)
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
    assert _unexpected(p) == []
    p.sim.finish()
    assert replay(p.sim.events).state_hash() == p.sim.state_hash()


def test_seam_off_only_the_one_who_owes_walks(tmp_path, monkeypatch):
    monkeypatch.setattr(contracts, "RECIPIENT_WALKS", False)
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    for _ in range(8):
        p.step()
    assert not [e for e in of(p.sim.events, "weighed") if e.data.get("as") == "recipient"]
    assert not of(p.sim.events, "deliver_due") and p.t["place"] != "market"
    assert "meet_will" not in p.sim._contract(con.id)["clauses"][0]
    assert p.faults == []  # 156's play, whole


def test_a_wait_alone_says_where_the_other_was(tmp_path, monkeypatch):
    """The player stands at the market with the wood all hour and she doesn't come (her walk set off here, as in 156):
    the `missed` "alone" says where she was as the hour passed, and what she was doing."""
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
    assert m.actor == BODY and m.data["why"] == "alone" and m.data["other"] == seen
    assert seen["place"] != "market"
    assert p.faults == []
    monkeypatch.setattr(contracts, "MISSED_OTHER", False)
    assert contracts.Contracts._missed_other(p.sim, c) == {}


def test_the_roll_is_keyed_once_and_held_on_the_clause(tmp_path):
    """One roll a clause, the first tick it is asked, on a stream of its own: who else is around moves nothing."""
    p = Play(tmp_path, BODY, OWED)
    con = p.promise(where="the market", hour=11)
    for _ in range(3):
        p.step()
    rolls = [e for e in of(p.sim.events, "weighed") if e.data.get("as") == "recipient"]
    assert len(rolls) == 1 and rolls[0].data["stream"] == f"meet:{OWED}:{con.id}:0"
    for _ in range(3):
        p.step()
    assert len([e for e in of(p.sim.events, "weighed") if e.data.get("as") == "recipient"]) == 1
    assert _unexpected(p) == []


def test_recipient_walk_resumes_byte_identical(tmp_path):
    """A run cut between the roll and the walk, resumed from its snapshot, writes the same bytes."""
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
    weighed_at = None
    for _ in range(6):
        adv([])
        w = [e for e in sim.events if e.kind == "weighed" and e.data.get("as") == "recipient"]
        if w and weighed_at is None:
            weighed_at = w[0].tick
    assert weighed_at is not None and [e for e in sim.events if e.kind == "deliver_due"]
    end = sim.state["tick"] + 10
    full.advance(end)
    sched = {k: list(v) for k, v in full.player.items()}
    full.finish()

    split = start(tmp_path / "split", sched)
    split.advance(weighed_at + 1)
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
    assert not [e for e in of(p.sim.events, "weighed") if e.data.get("as") == "recipient"]
    assert _unexpected(p) == []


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
