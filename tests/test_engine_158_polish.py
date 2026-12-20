"""Engine 158, lane P (the Wave F blueprint §3.1 to §3.5; StubMind and scripted players only, $0): what the played world
and check 1 found in Engine 157, each change to a log or a prompt behind a seam that is False for 157.

§3.1, playtest P1 (sim_movement.HEAR_INSIDE): a walker the player's line stopped inside the player's place is with the
player while it waits there (Movement._waits_inside). Its answer is in reach, never `apart`; its decision on an ask is
its own; a hand-over to it lands where the body stands; and the presence check follows each halt from the log alone
(Bodies.halted, Bodies.waits_inside), reading the seam where the engine reads it.
§3.2, P2 (what a client gets; the log is untouched): a villager's line reaches a client as an answer (turn "heard") only
where the line it answers was said by the one it now speaks to (sim_living.shown, given the log).
§3.3, check 1's KNOWN choose_clock and decide_at_none (sim_choose.CHOOSE_CLOCK, sim_talk.DECIDE_WHERE): the choose
call's clock and a decision's place are said as every other prompt says them.
§3.4 (sim_voice.HEARD_EARLIER): a heard turn names the earliest telling the listener's own note names ("X told me"),
where neither the claim it holds nor a line said aloud to it names one.
§3.5 (live; the log is untouched): a rest waits on the asks the view lists (inhabitant.open_asks), with no view built.

With the four seams off, a played core-v2 world writes main's Engine 157 log (f5f0d00e) byte for byte."""
import json
import os
import random

import pytest

from asiimov import inhabitant, live, persist, sim_choose, sim_movement, sim_talk, sim_voice
from asiimov.claims import HEARSAY, RELAY, day_name
from asiimov.events import Event, read_jsonl
from asiimov.invariants import Bodies, Checker, claim_origin, presence_violations, state_violations
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import LISTEN_TICKS, TICKS_PER_DAY, Sim
from asiimov.sim_living import shown
from asiimov.sim_voice import heard_earlier, heard_when, told_claim
from asiimov.worldmap import REACH
from test_goods_wear import one, world as goods_world
from test_player_ask import scene as ask_scene
from test_reach import about_to_leave, act, by_the_road, stopped
from test_relay import Rec, chat, held, others, stakes, village
from test_relay2b import V, fly, quiet, told
from test_world import log_digest_as

SEAMS = ((sim_movement, "HEAR_INSIDE"), (sim_choose, "CHOOSE_CLOCK"), (sim_talk, "DECIDE_WHERE"),
         (sim_voice, "HEARD_EARLIER"))


@pytest.fixture
def off(request, monkeypatch):
    """Engine 157: this lane's four seams off, and (once conftest.py has it, Lane F-I) every other seam of 158 too."""
    try:
        request.getfixturevalue("no_engine_158")
    except pytest.FixtureLookupError:
        pass
    for mod, seam in SEAMS:
        monkeypatch.setattr(mod, seam, False)


def test_every_seam_of_the_lane_is_on():
    assert [getattr(mod, seam) for mod, seam in SEAMS] == [True] * len(SEAMS)


def clock_line(tick: int) -> str:
    """The clock every prompt opens its Now on, as check 1 builds it (scripts/check1_ledger.py: `right`)."""
    m = (tick % TICKS_PER_DAY) * 10
    return f"Day {tick // TICKS_PER_DAY + 1}, {m // 60:02d}:{m % 60:02d}."


# ------------------------------------------------------------------ a played core-v2 world
BODY, TICKS = 3, 3 * TICKS_PER_DAY
LINES = ("Could you spare me some food?", "Wait, a word?", "Did you hear what happened?", "Good morning!")
MAIN_157 = {  # played()'s events.jsonl, by sha256, as main @ f5f0d00e (Engine 157) writes it, without and with choose
    False: "9d17830f13f34cc03f672647f0b4bd729840a82a326f2cf741717594c0923b72",
    True: "852904ed703fde4a599430e0340d400a0e5b43d2c166d1830ae20a945c356c3e",
}


def players_acts(sim, rng) -> list:
    """The scripted player's acts for the tick about to run, from what the body sees now: at 06:00 it takes BODY to the
    plaza; every four hours after, it goes where the most villagers are or are going; in between, at a place, it
    gives to, asks or speaks to one stopped inside the place, else speaks (on time or late) to one setting off from
    it, else now and then to one there."""
    tick, ag = sim.state["tick"], sim.state["agents"]
    if tick == 36:
        return [{"kind": "possess", "agent": BODY}, act("go_to", place="plaza")]
    if tick < 36:
        return []
    me = ag[BODY]
    if tick % 24 == 0 and me["place"] is not None:
        busy = {}
        for w in ag:
            if w["id"] != BODY and not w["asleep"]:
                p = w["route"]["to"] if w["route"] else w["place"]
                busy[p] = busy.get(p, 0) + 1
        best = max(sorted(busy), key=lambda p: busy[p])
        if best != me["place"]:
            return [act("go_to", place=best)]
    if me["place"] is None or me["asleep"]:
        return []
    up = [w for w in ag if w["id"] != BODY and not w["asleep"]]
    stopped_here = [w["id"] for w in up if w["route"] is not None and sim._halted(w) and sim._inside(me, w)]
    leaving = [w["id"] for w in up if w["route"] is not None and not sim._halted(w) and sim._inside(me, w)]
    here = [w["id"] for w in up if w["place"] == me["place"]]
    roll = rng.random()
    if stopped_here:
        t = rng.choice(stopped_here)
        if roll < 0.4 and me["inv"]["food"] > 0:
            return [act("give_food", t)]
        if roll < 0.7:  # the ask chip: a decision asked of a walker stopped inside the place
            return [act("say", t, text=LINES[0], move="asks_food")]
        return [act("say", t, text=rng.choice(LINES))]
    if leaving:
        return [act("say", rng.choice(leaving), text=rng.choice(LINES), **({"late": True} if roll < 0.5 else {}))]
    if here and roll < 0.25:
        return [act("say", rng.choice(here), text=rng.choice(LINES))]
    return []


def played(out, choose=False, check=False, each=None):
    """A played core-v2 world of 25 on the stub, seed 1, for three days, as a Run persists it: the player's acts are
    chosen tick by tick from what the body sees (players_acts). `check`: the checker holds every tick; `each(sim,
    checker)` runs after each tick. Returns (the run, its mind, the log's bytes, what the checker found)."""
    mind = Rec()
    run = persist.start(str(out), 1, 25, mind, "id", {}, days=TICKS // TICKS_PER_DAY + 1,
                        **live.core_v2_stakes(**({"goods_choose": True} if choose else {})))
    sim, rng, bad = run.sim, random.Random(1), []
    checker = Checker(sim) if check else None
    while sim.state["tick"] < TICKS:
        tick = sim.state["tick"]
        acts = players_acts(sim, rng)
        if acts:
            run.player.setdefault(tick, []).extend(acts)
        if checker is not None:
            checker.before(run.player.get(tick, []))
        run.advance(tick + 1)
        if checker is not None:
            bad += [f"tick {tick}: {v}" for v in checker.after()]
        if each is not None:
            each(sim, checker)
    run.finish()
    with open(os.path.join(str(out), "events.jsonl"), "rb") as f:
        log = f.read()
    return run, mind, log, bad


def body_replies(events) -> list:
    return [e for e in events if e.kind == "reply" and e.data.get("with") == BODY]


def choose_heads(mind) -> list:
    return [(r.tick, r.prompt.split("# Now (choose)\n", 1)[1].split("\n", 1)[0]) for r in mind.of("choose")]


@pytest.mark.parametrize("choose", [False, True], ids=["core-v2", "goods-choose"])
def test_with_the_seams_off_a_played_world_writes_engine_157s_log_byte_for_byte(off, tmp_path, choose):
    """Every mind call's prompt is in the log by its hash, so the bytes hold every prompt the world asked too."""
    run, mind, log, _ = played(tmp_path / "w", choose)
    assert log_digest_as(log, "157") == MAIN_157[choose]
    events = run.sim.events
    replies = body_replies(events)  # not vacuous: the world holds what 158 changes, as 157 had it
    assert sum(1 for e in replies if e.data.get("apart")) * 2 > len(replies) > 50  # P1: most answers lost
    assert sum(1 for e in events if e.kind == "halt") > 50
    if choose:
        heads = choose_heads(mind)
        assert len(heads) > 10 and all(h == f"Day {t // TICKS_PER_DAY}, {(t % TICKS_PER_DAY) // 6:02d}:00."
                                       for t, h in heads)


def test_a_played_world_with_the_seams_on_holds_every_invariant_replays_and_answers_in_reach(tmp_path):
    """The same world and player with the seams on: no answer to the body is lost, a decision asked of a walker stopped
    inside its place says where it is going, every choose call says the clock as check 1 builds it, the checker finds
    nothing at any tick and follows every halt from the log as the engine holds it, and the log replays from disk."""
    seen = {"halted": 0}

    def each(sim, checker):
        tick = sim.state["tick"]
        halts = {a["id"]: a["route"]["depart"] for a in sim.state["agents"] if sim._halted(a)}
        assert {a: d for a, d in checker.bodies.halted.items() if d >= tick} == halts, tick
        seen["halted"] += bool(halts)

    run, mind, log, bad = played(tmp_path / "w", True, True, each)
    assert bad == []
    sim = run.sim
    assert replay(read_jsonl(str(tmp_path / "w" / "events.jsonl"))).state_hash() == sim.state_hash()
    assert log_digest_as(log, "157") != MAIN_157[True]
    events = sim.events
    replies = body_replies(events)
    assert len(replies) > 50 and not [e.id for e in replies if e.data.get("apart")]
    assert sum(1 for e in events if e.kind == "halt") > 50 and seen["halted"] > 20
    decides = [r.prompt for r in mind.of("decide")]
    assert sum("You are on your way to the " in p for p in decides) >= 1
    assert not [p for p in decides if " You are at None." in p]
    heads = choose_heads(mind)
    assert len(heads) > 10 and all(h == clock_line(t) for t, h in heads)
    # §3.4's reading of the log: every claim held at the end is where told_claim follows it back to, at its hops, and
    # every relay event's claim begins where the checker's own reading (claim_origin) says
    claims = [(a["id"], c) for a in sim.state["agents"] for c in a.get("claims", [])]
    assert len(claims) > 20 and any(c["hops"] for _, c in claims)
    assert all(told_claim(events, aid, c["id"]) == (c["origin"], c["hops"]) for aid, c in claims)
    relays = [(e, x) for e in events if e.kind == "talk" for x, _ in e.data.get("claims", ())] + \
        [(e, e.data["to"]) for e in events if e.kind == "told"]
    assert len(relays) > 20
    assert all(told_claim(events, x, e.id)[0] == claim_origin(events, e.id, x).id for e, x in relays)
    # §3.2 in this world: a reply turn's line said to anyone but the one it answers reaches no client as an answer
    answers = [e for e in events if e.kind == "spoke" and e.data.get("depth")]
    to_its_own = [e for e in answers if events[e.data["re"]].actor == e.data["to"]]
    assert len(to_its_own) > 10 and len(answers) - len(to_its_own) > 10
    assert all((shown(json.loads(e.to_json()), events)["data"].get("turn") == "heard") is (e in to_its_own)
               for e in answers)
    to_body = [inhabitant.scrub(json.loads(e.to_json()), BODY, events) for e in answers if e.data["to"] == BODY]
    assert to_body and all(x["kind"] == "voiced" and "turn" not in x["data"] for x in to_body)


# ------------------------------------------------------------------ §3.1 (P1): a walker stopped inside the place
@pytest.mark.parametrize("hear", [True, False], ids=["158", "157"])
def test_a_walker_stopped_inside_the_place_is_with_the_body_while_it_waits(monkeypatch, hear):
    """The line stops a walker setting off from the field on the field's own tile. In 158 the two are together while it
    waits there: the view has it in reach, its answer is in reach, and a give lands with the body staying where it
    stands. In 157 its answer was `apart` (the client never got the words) and the body walked off after it."""
    monkeypatch.setattr(sim_movement, "HEAR_INSIDE", hear)
    sim, b, l = about_to_leave(to="explore", at="field")  # field to woods: a walk of two ticks
    me, place, check = sim.state["agents"][b], l["place"], Checker(sim)
    assert not check.step([act("say", l["id"], text="Wait!", late=True)])
    assert sim._halted(l) and sim._inside(me, l) and not sim._within(me, l, REACH)
    assert sim._waits_inside(me, l) is sim._waits_inside(l, me) is sim._near(me, l) is sim._near(l, me) is hear
    assert sim._apart(l, me) is not hear
    them = next(o for o in inhabitant.view(sim, b)["seen"] if o["id"] == l["id"])
    assert them.get("reach", False) is hear and ("asleep" in them) is hear
    n = len(sim.events)
    assert not check.step([])
    (reply,) = [e for e in sim.events[n:] if e.kind == "reply" and e.actor == l["id"]]
    assert reply.data["with"] == b and reply.data.get("apart", False) is not hear and sim._halted(l)
    n = len(sim.events)
    assert me["inv"]["food"] > 0 and not check.step([act("give_food", l["id"])])
    gave = next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["why"] == "gave")
    assert gave.actor == b and gave.data == {"action": "give_food", "ok": True, "why": "gave", "to": l["id"], "food": 1}
    walked = [e for e in sim.events[n:gave.id] if e.actor == b and e.kind == "activity"]
    if hear:
        assert walked == [] and me["place"] == place
    else:
        assert walked and all(e.data["place"] == l["route"]["to"] and "from" in e.data for e in walked)
        assert me["place"] is None
    for _ in range(LISTEN_TICKS + 30):
        assert not check.step([])
        if l["route"] is None:
            break
    assert l["route"] is None and not state_violations(sim)


def test_waiting_inside_needs_a_halt_still_standing_on_a_tile_of_the_others_place():
    sim, b, l = about_to_leave(to="explore", at="field")
    me = sim.state["agents"][b]
    sim.step([])  # its turn walks it off: one tick into its walk, still seen on the field's tile
    assert l["route"] is not None and sim._inside(me, l) and not sim._halted(l)
    assert not sim._waits_inside(me, l) and not sim._near(me, l)  # walking on: a line reaches it, no act does
    sim.step([act("say", l["id"], text="Wait!")])
    assert sim._halted(l) and sim._waits_inside(me, l) and sim._waits_inside(l, me) and sim._near(me, l)
    sim._inside = lambda a, t: False  # built on hold-2's _inside: a world without it has none of this
    assert not sim._waits_inside(me, l) and not sim._near(me, l)
    del sim._inside
    x = next(o for o in sim.state["agents"] if o["place"] == me["place"] and o is not me and not o["asleep"])
    assert not sim._waits_inside(x, l) and not sim._near(x, l) and not sim._near(l, x)  # only the player's body at its place
    assert not sim._waits_inside(l, x)  # either way round: the halted walker waits inside with the held body alone
    while sim._halted(l):
        sim.step([])
    assert l["route"] is not None and not sim._waits_inside(me, l) and not sim._near(me, l)  # its halt is over


def test_a_walker_stopped_in_the_open_is_reached_from_a_tile_away_and_no_further():
    """Waiting inside needs a place on one side: a walker hailed out in the open is in reach as reach-1 has it."""
    sim, b, w, _, _ = stopped()
    me = sim.state["agents"][b]
    assert sim._halted(w) and me["place"] is None and w["place"] is None
    assert not sim._waits_inside(me, w) and sim._near(me, w) == sim._within(me, w, REACH) is True


def test_possessing_a_halted_walker_inside_a_place_does_not_reach_past_reach(tmp_path):
    """A possess leaves a halt standing; the halted walker is not given reach over the place it stands inside, so the
    engine and Bodies.waits_inside agree on both re-possess and first possess."""
    # Re-possess repro: player's line stops l inside field, then player takes l's body and tries to act on b beyond REACH.
    sim, b, l = about_to_leave(to="explore", at="field")
    me, check = sim.state["agents"][b], Checker(sim)
    assert not check.step([act("say", l["id"], text="Wait!", late=True)])
    assert not check.step([{"kind": "possess", "agent": l["id"]}])
    assert sim._halted(l) and not sim._within(l, me, REACH)
    assert not sim._waits_inside(l, me) and not sim._waits_inside(me, l)
    assert not sim._near(l, me) and not sim._near(me, l)
    entry = next(o for o in inhabitant.view(sim, l["id"])["seen"] if o["id"] == b)
    assert not entry.get("reach")
    n = len(sim.events)
    assert check.step([act("say", b, text="Hello there")]) == []
    rec = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == l["id"] and e.data["action"] == "say")
    assert rec.data["ok"] is False and rec.data["why"] == "target not here"
    assert not [e for e in sim.events[n:] if e.kind == "said" and e.actor == l["id"]]
    n = len(sim.events)
    assert check.step([act("ask_food", b)]) == []
    rec = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == l["id"] and e.data["action"] == "ask_food")
    assert rec.data["ok"] is False and rec.data["why"] in ("target not here", "not offered")
    assert not [e for e in sim.events[n:] if e.kind == "ask" and e.actor == l["id"]]

    # First-possess repro (core-v2, seed 1): take a walker stopped by another villager's line inside a place.
    run = persist.start(str(tmp_path / "first_possess"), 1, 25, Rec(), "id", {}, days=4, **live.core_v2_stakes())
    try:
        sim2, check2, found = run.sim, Checker(run.sim), None
        while sim2.state["tick"] < 3 * TICKS_PER_DAY:
            tick = sim2.state["tick"]
            for w in sim2.state["agents"]:
                if sim2._halted(w) and not w["asleep"]:
                    x = next((x for x in sim2.state["agents"] if x is not w and x["place"] is not None
                              and not x["asleep"] and sim2._inside(x, w) and not sim2._within(w, x, REACH)), None)
                    if x is not None:
                        found = (tick, w["id"], x["id"])
                        run.player.setdefault(tick, []).extend(
                            [{"kind": "possess", "agent": w["id"]}, act("say", x["id"], text="Hello there")])
                        break
            n = len(sim2.events)
            check2.before(run.player.get(tick, []))
            run.advance(tick + 1)
            assert check2.after() == []
            if found is not None:
                rec = next(e for e in sim2.events[n:]
                           if e.kind == "receipt" and e.actor == found[1] and e.data["action"] == "say")
                assert rec.data["ok"] is False and rec.data["why"] == "target not here"
                assert not [e for e in sim2.events[n:] if e.kind == "said" and e.actor == found[1]]
                break
        assert found is not None
    finally:
        run.finish()


def test_bodies_follow_each_halt_from_the_log_and_hold_it_while_it_stands():
    sim, b, l = about_to_leave(to="explore", at="field")
    check = Checker(sim)
    assert check.bodies.halted == {} == Bodies(sim).halted
    assert not check.step([act("say", l["id"], text="Wait!", late=True)])
    halt = next(e for e in reversed(sim.events) if e.kind == "halt" and e.actor == l["id"])
    assert check.bodies.halted == {l["id"]: halt.data["depart"]} == Bodies(sim).halted
    where = {a["id"]: a["place"] for a in sim.state["agents"]}
    fresh = Bodies(sim)
    assert fresh.waits_inside(b, l["id"], where) and not fresh.waits_inside(l["id"], b, where)  # the body's place
    fresh.tick = halt.data["depart"] + 1
    assert not fresh.waits_inside(b, l["id"], where)  # a halt over stands nobody still
    fresh = Bodies(sim)
    fresh.held = None
    assert not fresh.waits_inside(b, l["id"], where)  # nor with nobody playing
    while sim._halted(l):
        assert not check.step([])
        assert {a: d for a, d in check.bodies.halted.items() if d >= sim.state["tick"]} == Bodies(sim).halted
    assert Bodies(sim).halted == {} and check.bodies.halted.get(l["id"], -1) < sim.state["tick"]
    while l["route"] is not None:
        assert not check.step([])
    assert check.bodies.halted == {}  # its arrival ends it in the log too


@pytest.mark.parametrize("kind,data", [
    ("activity", {"activity": "explore", "place": "woods", "from": [0, 40]}),  # it set off again (Movement._walk_on)
    ("activity", {"activity": "explore", "place": "field"}),  # one that is there at once: its `arrive` is this tick
    ("arrive", {"place": "woods"}), ("wake", {"place": "woods"}), ("moved", {"place": None, "pos": [1, 1]})])
def test_a_walk_arrival_or_move_after_a_halt_ends_it_in_the_log(kind, data):
    sim, b, l = about_to_leave(to="explore", at="field")
    sim.step([act("say", l["id"], text="Wait!", late=True)])
    bodies, where, tick = Bodies(sim), {a["id"]: a["place"] for a in sim.state["agents"]}, sim.state["tick"]
    assert l["id"] in bodies.halted
    arrive = {"arrive": tick + 2 if "from" in data else tick} if kind == "activity" else {}
    bodies.see(Event(len(sim.events), tick, kind, "rule", l["id"], {**data, **arrive}), where)
    assert l["id"] not in bodies.halted


def test_an_activity_that_keeps_the_walk_it_is_on_keeps_its_halt_in_the_log():
    """Movement._set_activity for the place it is already walking to keeps the route, and so the halt (Movement._halted
    reads the route's event, still the `halt`): the log holds no `from` for it."""
    sim, b, l = about_to_leave(to="explore", at="field")
    sim.step([act("say", l["id"], text="Wait!", late=True)])
    bodies, where = Bodies(sim), {a["id"]: a["place"] for a in sim.state["agents"]}
    depart, n = bodies.halted[l["id"]], len(sim.events)
    sim._set_activity(l, "socialize", l["route"]["to"], [n - 1])
    (e,) = sim.events[n:]
    assert e.kind == "activity" and "from" not in e.data and sim._halted(l)
    bodies.see(e, where)
    assert bodies.halted == {l["id"]: depart} == Bodies(sim).halted


def test_the_presence_check_reads_the_seam_where_the_engine_reads_it(monkeypatch):
    """A give to a walker stopped inside the body's place holds in a 158 world; the same log read as 157's is a give
    out of reach. The check reads sim_movement.HEAR_INSIDE as it judges, so no_engine_158 sets both sides back."""
    sim, b, l = about_to_leave(to="explore", at="field")
    sim.step([act("say", l["id"], text="Wait!", late=True)])
    sim.step([])
    where, judged = {a["id"]: a["place"] for a in sim.state["agents"]}, (Bodies(sim), Bodies(sim))
    n = len(sim.events)
    sim.step([act("give_food", l["id"])])
    gave = next(e for e in sim.events[n:] if e.kind == "receipt" and e.data["why"] == "gave")
    assert presence_violations(sim.events, n, dict(where), judged[0]) == []
    monkeypatch.setattr(sim_movement, "HEAR_INSIDE", False)
    out = presence_violations(sim.events, n, dict(where), judged[1])
    assert any(v.startswith(f"event {gave.id}: receipt between {b} at 'field' and {l['id']} at None") for v in out)


def leaving(seed=3, n=60, to="explore", at="field"):
    """about_to_leave's scene in a typed world of private consent (test_relay.stakes, without relay): a line's ask is
    its listener's own decision, a `decide` call. Returns (sim, body id, the listener)."""
    pop = generate_population(seed, n)
    pop["stakes"] = stakes(relay=False)
    sim = Sim(seed, n, Rec(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    tick = sim.state["tick"]
    there = [a for a in sim.state["agents"] if not a["asleep"] and a["place"] == at and a["home"] != at
             and a["route"] is None and a["override"] is None and a["intent"] is None and a["sleep_tick"] > tick + 30]
    l, b = there[0], there[-1]
    l["plan"] = [{"activity": l["activity"], "start_h": 0, "end_h": 24}]  # it stays for the possess tick
    sim.step([{"kind": "possess", "agent": b["id"]}])
    l["plan"] = [{"activity": to, "start_h": 0, "end_h": 24}]
    l["trade_try"] = {need: sim.state["tick"] // TICKS_PER_DAY for need in sim._trade_needs(l)}
    return sim, b["id"], l


@pytest.mark.parametrize("hear,where", [(True, True), (True, False), (False, True)], ids=["158", "157-words", "157"])
def test_a_walker_stopped_inside_the_place_decides_an_ask_itself_and_hands_over_what_it_gives(monkeypatch, hear, where):
    monkeypatch.setattr(sim_movement, "HEAR_INSIDE", hear)
    monkeypatch.setattr(sim_talk, "DECIDE_WHERE", where)
    sim, b, l = leaving()
    mind, check = sim.mind, Checker(sim)
    assert not check.step([act("say", l["id"], text="Wait!", late=True)])
    assert sim._halted(l) and l["place"] is None and l["route"]["to"] == "woods" and l["traits"]["agreeableness"] > 500
    food, n = l["inv"]["food"], len(sim.events)
    assert not check.step([act("say", l["id"], text="Could you spare some food?", move="asks_food")])
    for _ in range(2):
        assert not check.step([])
    replies = [e for e in sim.events[n:] if e.kind == "reply" and e.actor == l["id"]]
    deals = [e.data for e in sim.events[n:] if e.kind == "deal"]
    if not hear:  # 157: no decision; both answers were lost (`apart`), and the stub's no gives nothing
        assert mind.of("decide", l["id"]) == [] and len(replies) == 2 and all(e.data["apart"] for e in replies)
        assert deals == [] and l["inv"]["food"] == food
        return
    (req,) = mind.of("decide", l["id"])
    now = req.prompt.split("# Now (decide)\n", 1)[1]
    assert now.startswith(f"{clock_line(req.tick)} You are on your way to the woods. Hunger " if where else
                          f"{clock_line(req.tick)} You are at None. Hunger ")
    assert len(replies) == 2 and not [e for e in replies if "apart" in e.data] and replies[-1].data["answer"] == "yes"
    assert deals == [{"move": "asks_food", "from": l["id"], "to": b, "food": 1, "ok": True}]
    assert l["inv"]["food"] == food - 1


# ------------------------------------------------------------------ §3.2 (P2): an answer reaches a client as one
def line(i, actor, to, depth=0, **more):
    """A villager's `spoke` (Living._spoke): `re` names the line it answers, where it answers one."""
    return Event(i, 10, "spoke", "rule", actor,
                 {"to": to, "text": f"Line {i}.", "place": "plaza", "depth": depth, **more}, [0])


LOG = [line(0, 5, 8), line(1, 8, 5, 1, re=0),  # 5 to 8, and 8 answers 5
       line(2, 6, 8), line(3, 8, 3, 1, re=2),  # 6 to 8, and 8's reply turn says its line to the player's body 3
       line(4, 9, 3), line(5, 3, 9, 1, re=4)]  # (a line by the body itself never is a `spoke`: a shape only)


def as_client(e):
    return json.loads(e.to_json())


def test_an_answer_to_its_own_listener_is_heard_and_one_said_to_another_is_a_line():
    assert shown(as_client(LOG[1]), LOG)["data"] == {"to": 5, "says": "Line 1.", "turn": "heard"}
    assert shown(as_client(LOG[3]), LOG)["data"] == {"to": 3, "says": "Line 3."}  # 3 said nothing 8 answers
    assert shown(as_client(LOG[5]), LOG)["data"] == {"to": 9, "says": "Line 5.", "turn": "heard"}
    assert shown(as_client(LOG[0]), LOG)["data"] == {"to": 8, "says": "Line 0."}  # an opening line answers nothing
    assert [shown(as_client(e))["data"].get("turn") for e in LOG] == [None, "heard"] * 3  # no log: as 157 drew it
    assert all(shown(as_client(e), LOG)["kind"] == "voiced" for e in LOG)
    other = as_client(Event(6, 10, "said", "rule", 3, {"with": 8, "text": "Hi."}))
    assert shown(other, LOG) is other


@pytest.mark.parametrize("re", [None, -1, 8, True, "1", 1.0])
def test_an_answer_whose_line_the_log_does_not_hold_is_no_answer(re):
    """`re` read as the engine writes it, an exact int naming an event of the log: an index from the end, one past it,
    a bool, a string or a float names no line, though the log's last line and its second are by the one spoken to."""
    log = LOG + [line(6, 9, 8, 2, **({} if re is None else {"re": re})), line(7, 8, 9)]
    assert log[-1].actor == log[1].actor == 8
    assert shown(as_client(log[6]), log)["data"] == {"to": 8, "says": "Line 6."}
    assert shown(as_client(line(6, 9, 8, 2, re=1)), log)["data"]["turn"] == "heard"  # 8's own line answered


def test_the_client_gets_a_reply_turn_to_the_body_about_anothers_line_as_a_line():
    x, near = inhabitant.scrub(as_client(LOG[3]), 3, LOG), inhabitant.scrub(as_client(LOG[1]), 5, LOG)
    assert (x["kind"], x["data"]) == ("voiced", {"to": 3, "says": "Line 3."})
    assert (near["kind"], near["data"]) == ("voiced", {"to": 5, "says": "Line 1.", "turn": "heard"})


# ------------------------------------------------------------------ §3.3: the choose call's clock, a decision's place
@pytest.mark.parametrize("clock", [True, False], ids=["158", "157"])
def test_the_choose_call_says_the_clock_as_every_other_prompt_says_it(monkeypatch, clock):
    monkeypatch.setattr(sim_choose, "CHOOSE_CLOCK", clock)
    sim = goods_world(choose=True)
    f, c = one(sim, "farmer"), one(sim, "crafter")
    for tick in (0, 5, 6, 25, 143, TICKS_PER_DAY, TICKS_PER_DAY + 25, 5 * TICKS_PER_DAY + 139):
        sim.state["tick"] = tick  # a test's shortcut: the situation reads the clock and nothing that moves with it
        head = sim._choose_situation(f, "crafter", [c], []).split("\n", 1)[0]
        assert head == (clock_line(tick) if clock else f"Day {tick // TICKS_PER_DAY}, {sim._hour():02d}:00.")
        assert head.startswith(day_name(tick, TICKS_PER_DAY) + ", ") is clock
    sim.state["tick"] = TICKS_PER_DAY + 25
    assert sim._choose_situation(f, "crafter", [c], []).startswith("Day 2, 04:10.\n" if clock else "Day 1, 04:00.\n")


@pytest.mark.parametrize("words", [True, False], ids=["158", "157"])
def test_a_decision_says_where_its_villager_is_as_every_other_prompt_says_it(monkeypatch, words):
    """At a place either way; on its way to a place, or out in the open, as Sim._situation says it (157: "at None")."""
    monkeypatch.setattr(sim_talk, "DECIDE_WHERE", words)
    sim, b, l = leaving()
    me = sim.state["agents"][b]

    def where(t, sp):
        now = sim._decide_prompt(t, sp, "asks_food", None, [True, False])[0].split("# Now (decide)\n", 1)[1]
        return now.split(" Hunger ", 1)[0].split(". ", 1)[1]

    assert where(l, me) == "You are at field." and where(me, l) == "You are at field."
    sim.step([])
    assert l["route"] is not None and l["place"] is None
    assert where(l, me) == ("You are on your way to the woods." if words else "You are at None.")
    sim, b = by_the_road()
    me = sim.state["agents"][b]
    other = next(o for o in sim.state["agents"] if o is not me and o["place"] is not None)
    assert me["place"] is None and me["route"] is None
    assert where(me, other) == ("You are out in the open, between places." if words else "You are at None.")


# ------------------------------------------------------------------ §3.4: heard from someone earlier
def first(i, actor, tick=None):
    """A first-hand claim's own event (here a gift): its id is the claim's id and its origin."""
    return Event(i, i if tick is None else tick, "receipt", "rule", actor, {"action": "give_food", "why": "gave"})


def talk(i, a, b, claims, tick=None):
    """A talk between `a` and `b` passing claims: [[receiver, the teller's claim id]]."""
    return Event(i, i if tick is None else tick, "talk", "rule", a, {"with": b, "claims": claims})


def tell(i, a, to, claim, tick=None):
    """A tell delivered: `a` passes `to` its claim `claim`."""
    return Event(i, i if tick is None else tick, "told", "rule", a, {"to": to, "claim": claim, "for": 9})


CHAIN = [first(0, 1),                 # 2 holds claim 0 first-hand (origin 0, hops 0)
         talk(1, 2, 3, [[3, 0]]),     # 3 holds 1: hop 1, from 2
         talk(2, 4, 3, [[4, 1]]),     # 4 holds 2: hop 2, from 3 (the pair named the other way round)
         talk(3, 2, 5, [[5, 0]]),     # 5 holds 3: hop 1, from 2
         tell(4, 5, 4, 3),            # 4 holds 4: hop 2, from 5, a tell's delivery
         talk(5, 4, 6, [[6, 2]]),     # 6 holds 5: hop 3, from 4: past the quoted hops, hearsay
         tell(6, 4, 7, 2),            # 7 holds 6: hop 3, from 4, delivered: a tell always names its teller
         first(7, 8),                 # another claim (origin 7)
         talk(8, 8, 4, [[4, 7]])]     # 4 holds 8: hop 1 of origin 7


def test_a_claims_hops_are_followed_back_through_the_log_to_where_it_began():
    assert [told_claim(CHAIN, x, cid) for x, cid in ((3, 1), (4, 2), (5, 3), (4, 4), (6, 5), (7, 6), (4, 8))] == \
        [(0, 1), (0, 2), (0, 1), (0, 2), (0, 3), (0, 3), (7, 1)]
    assert told_claim(CHAIN, 2, 0) == (0, 0) == told_claim(CHAIN, 9, 0)  # any other event begins a claim first-hand
    assert told_claim(CHAIN, 2, 1) == (None, None)  # the teller of a talk is given nothing in it
    assert told_claim(CHAIN, 9, 1) == (None, None)  # nor anyone not in it
    assert told_claim(CHAIN, 5, 4) == (None, None)  # a tell gives its `to` alone
    for cid in (None, -1, len(CHAIN), True, "1", 1.0):
        assert told_claim(CHAIN, 3, cid) == (None, None)
    loops = CHAIN + [talk(9, 1, 3, [[3, 9]]), talk(10, 1, 3, [[3, 11]]), talk(11, 1, 3, [[3, "1"]]),
                     tell(12, 1, 3, 12), tell(13, 1, 3, None)]
    for cid in range(9, 14):  # a teller passes on a claim it held before: never this event's or a later one's
        assert told_claim(loops, 3, cid) == (None, None)
    assert told_claim(loops + [talk(14, 1, 3, [[7, 0]])], 7, 14) == (None, None)  # a talk gives only the two in it


def test_the_earliest_telling_the_listeners_note_names_is_the_one_heard_earlier():
    assert heard_earlier(CHAIN, 4, 0, len(CHAIN), None, 3) == (CHAIN[2], 3)  # 3 told it, though 4 named the talk
    assert heard_earlier(CHAIN, 4, 0, len(CHAIN), 2, 3) == (CHAIN[4], 5)  # this telling's own is passed over
    assert heard_earlier(CHAIN, 4, 0, 4, 2, 3) is None  # only what came before the line
    assert heard_earlier(CHAIN, 3, 0, len(CHAIN), None, 3) == (CHAIN[1], 2)
    assert heard_earlier(CHAIN, 4, 7, len(CHAIN), None, 3) == (CHAIN[8], 8)  # by the claim's own origin
    assert heard_earlier(CHAIN, 4, 1, len(CHAIN), None, 3) is None  # a relay event is no claim's origin
    assert heard_earlier(CHAIN, 2, 0, len(CHAIN), None, 3) is None  # its teller was told nothing
    assert heard_earlier(CHAIN, 6, 0, len(CHAIN), None, 3) is None  # hearsay names no teller ("heard people say")
    assert heard_earlier(CHAIN, 6, 0, len(CHAIN), None, 4) == (CHAIN[5], 4)  # within a longer quote it does
    assert heard_earlier(CHAIN, 6, 0, len(CHAIN), None) == (CHAIN[5], 4)
    assert heard_earlier(CHAIN, 7, 0, len(CHAIN), None, 3) == (CHAIN[6], 4)  # a tell's delivery always does


@pytest.mark.parametrize("seam", ["HEARD_EARLIER", "HEARD_AGAIN"])
def test_without_the_seam_nothing_is_heard_earlier(monkeypatch, seam):
    monkeypatch.setattr(sim_voice, seam, False)
    assert heard_earlier(CHAIN, 4, 0, len(CHAIN), None, 3) is None


@pytest.mark.parametrize("earlier", [True, False], ids=["158", "157"])
def test_a_heard_turn_names_one_who_told_it_earlier_in_silence(monkeypatch, earlier):
    """`t` tells `y` what `a` gave it; `y`, its day's lines said, passes it on to `x` in silence ("unvoiced"); then `t`
    tells `x` at one hop fewer, which takes the place of the claim `x` held (R9) and is said aloud. Neither the claim
    `x` holds (this telling's) nor a line said aloud to it before names `y`, whom `x`'s own note names."""
    monkeypatch.setattr(sim_voice, "HEARD_EARLIER", earlier)
    mind = Rec()
    sim, a, t = village(voice=V)
    sim.mind = mind
    sim._give(a, t, "give_food", 0)
    pool = [o for o in others(sim, a, t) if not o["asleep"] and o["place"] == t["place"]
            and o["family"] not in (a["family"], t["family"])]
    y = pool[0]
    x = next(o for o in pool if o["family"] != y["family"])
    quiet(sim, a, t, x, y)
    told(sim, t, y, a)  # y holds it at hop 1
    for _ in range(3):
        fly(sim)  # t's pass said aloud, and y's turn
    y["voiced"] = {"day": sim.state["tick"] // TICKS_PER_DAY, "n": V["a_day"]}  # y has said its day's lines
    silent = told(sim, y, x, a)  # x holds it at hop 2, from y
    assert [(e.actor, e.data) for e in fly(sim) if e.kind in ("voiced", "unvoiced")] == \
        [(y["id"], {"to": x["id"], "turn": "pass", "why": "share"})]
    again = [e for e in chat(sim, t, x) if "claims" in e.data][-1]
    assert [(c["id"], c["hops"], c["from"]) for c in held(x)] == [(again.id, 1, t["id"])]
    assert any(f"{y['name']} told me" in n for n in x["recent"])  # what x's own note says: from y, a hop on
    for _ in range(3):
        fly(sim)
    (req,) = mind.of("heard", x["id"])
    assert not state_violations(sim)
    named = f" You heard this already, from {y['name']} {heard_when(silent.tick, req.tick)}."
    assert (named in req.prompt) is earlier
    assert "You heard this already" not in req.prompt.replace(named, "")


def test_a_heard_turn_names_nobody_it_only_heard_people_say_it_from():
    """Past the quoted hops a claim passes as hearsay, in silence and with no teller in the listener's note ("heard
    people say"): told it again at fewer hops, aloud, the listener has heard it from nobody it can name."""
    mind = Rec()
    sim, a, t = village(voice=V, hearsay=dict(HEARSAY))
    sim.mind = mind
    sim._give(a, t, "give_food", 0)
    pool = [o for o in others(sim, a, t) if not o["asleep"] and o["place"] == t["place"]
            and o["family"] not in (a["family"], t["family"])]
    y1 = pool[0]
    y2 = next(o for o in pool if o["family"] != y1["family"])
    x = next(o for o in pool if o["family"] not in (y1["family"], y2["family"]))
    quiet(sim, a, t, x, y1, y2)
    for teller, hearer in ((t, y1), (y1, y2)):  # hops 1 and 2, each said aloud, and each hearer's turn
        told(sim, teller, hearer, a)
        for _ in range(3):
            fly(sim)
    sim._met(x, a["id"])
    x["cognition"]["credulity"] = 1000
    far = [e for e in chat(sim, y2, x) if "claims" in e.data][-1]
    assert [(c["id"], c["hops"], c.get("hearsay")) for c in held(x)] == [(far.id, len(RELAY["quote"]), 1)]
    assert any("heard people say" in n for n in x["recent"]) and not any(f"{y2['name']} told me" in n
                                                                         for n in x["recent"])
    near = [e for e in chat(sim, t, x) if "claims" in e.data][-1]  # t tells x at hop 1: it takes the hearsay's place
    assert [(c["id"], c["hops"]) for c in held(x)] == [(near.id, 1)]
    for _ in range(3):
        fly(sim)
    (req,) = mind.of("heard", x["id"])
    assert heard_earlier(sim.events, x["id"], held(x)[0]["origin"], len(sim.events), near.id,
                         len(RELAY["quote"])) is None
    assert heard_earlier(sim.events, x["id"], held(x)[0]["origin"], len(sim.events), near.id)[0] is far
    assert "You heard this already" not in req.prompt and not state_violations(sim)


# ------------------------------------------------------------------ §3.5: the asks a rest waits on
def test_the_asks_standing_for_the_held_body_are_the_views_until_each_times_out():
    """An ask the engine files at the held body (player-ask-1) stands until its `until`: at that tick the step settles
    it by the body's nature before any act applies, so neither the view nor a rest sees it any more."""
    sim, a, b, _ = ask_scene()
    assert inhabitant.open_asks(sim, b) == [] == inhabitant.view(sim, b)["asks"]
    sim.step([])
    (q,) = sim.state["player"]["asks"]
    assert q["asker"] == a and q["until"] > sim.state["tick"]
    while sim.state["tick"] < q["until"]:
        assert inhabitant.open_asks(sim, b) == [q]
        assert [(x["from"], x["action"], x["until"]) for x in inhabitant.view(sim, b)["asks"]] == \
            [(a, "ask_food", q["until"])]
        assert inhabitant.open_asks(sim, a) == [] == inhabitant.view(sim, a)["asks"]  # aimed at the held body alone
        sim.step([])
    assert sim.state["player"]["asks"] == [q]  # still held in the state: this tick's step settles it
    assert inhabitant.open_asks(sim, b) == [] == inhabitant.view(sim, b)["asks"]
    gone, later = {**q, "until": sim.state["tick"]}, {**q, "until": sim.state["tick"] + 1}
    sim.state["player"]["asks"] = [gone, later]  # a test's shortcut: two asks, the first timing out now
    assert inhabitant.open_asks(sim, b) == [later]
    nobody = Sim(3, 20, Rec())
    nobody.run_until(3)
    assert "asks" not in nobody.state.get("player", {}) and inhabitant.open_asks(nobody, 0) == []
