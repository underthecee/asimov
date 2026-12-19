"""free-body (engine 97; joon 2026-12-10 13:48Z: "i start sleeping at 5pm for some reason. the action planning and
forcing is something that should be removed"): in a world whose hold stake holds `free`, the body a player holds is the
player's until the release. The world never walks it home, puts it to sleep, hands it back to its own mind or runs its
plan, habit or errands; a sleeping body gets up at the possess. A world without the key is as it was (the golden hash
in test_world.py, and every pinned hold session: none of them holds the key)."""
import json
import random

import pytest

from asiimov import live, persist
from asiimov import sim as S
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, come_violations, free_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import IDLE_TICKS, TICKS_PER_DAY, Sim
from asiimov.worldmap import on_map

WAVE = {"kind": "act", "action": "wait"}
PRIVATE = {"consent": "private", "typed": 1}
FORCED = ("handback", "sleep", "mind_plan", "mind_reflect", "mind_deliberate", "plan_receipt")


def world(free=True, seed=17, n=25, talk=None):
    pop = generate_population(seed, n)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "hold": {"on": 1, **({"free": 1} if free else {})},
                     **({"talk": dict(talk)} if talk else {})}
    return Sim(seed, n, StubMind(), genesis=pop)


def early_bird(sim):
    """The awake body with the earliest bedtime: in seed 17 a child up at 02:20 whose own day ends at 16:50."""
    return min((a for a in sim.state["agents"] if not a["asleep"]), key=lambda a: (a["sleep_tick"], a["id"]))


def forced(sim, b, start):
    """What the world did to body `b` on its own from event `start`: a hand-back, a walk of its own day or to bed,
    a sleep, a call to its own mind, or an act of the player's refused for the hour."""
    return [(e.tick, e.kind, e.data.get("why")) for e in sim.events[start:] if e.actor == b and (
        e.kind in FORCED or e.kind == "activity" and (e.data.get("idle") or e.data.get("bedtime"))
        or e.kind == "receipt" and e.data.get("why") in ("asleep", "bedtime", "falling asleep"))]


def held_two_days(free, act_every):
    sim = world(free)
    sim.run_until(46)  # 07:40, where the play worlds start
    a = early_bird(sim)
    bed = a["sleep_tick"]
    assert bed % TICKS_PER_DAY * 10 // 60 == 16, "the body whose own bedtime is 16:50"
    check = Checker(sim)
    assert check.step([{"kind": "possess", "agent": a["id"]}]) == []
    e0, tile = len(sim.events), None
    while sim.state["tick"] < 46 + 2 * TICKS_PER_DAY:
        t = sim.state["tick"]
        acts = [{"kind": "act", "action": "walk", "to": [20 + t % 5, 20]}] if act_every and t % act_every == 0 else []
        assert check.step(acts) == [], t
        assert not free or not a["asleep"]
        if t == bed + 6:
            tile = sim.tile(a)
    return sim, a, e0, bed, tile


def test_the_world_puts_a_held_body_to_bed_at_its_own_bedtime_without_the_key():
    """What joon met: the body's own day ends at 16:50, so the world walks it home, asks its own mind to reflect, puts
    it to sleep, refuses every act through the night and asks its mind for a plan in the morning."""
    sim, a, e0, bed, _ = held_two_days(False, 4)
    kinds = {k for _, k, _ in forced(sim, a["id"], e0)}
    assert {"activity", "sleep", "mind_reflect", "mind_plan", "receipt"} <= kinds
    assert min(t for t, k, _ in forced(sim, a["id"], e0) if k == "activity") == bed


@pytest.mark.parametrize("act_every", [4, 0])
def test_a_body_held_free_is_never_put_to_bed_handed_back_or_planned_for(act_every):
    """Two days past its own bedtime twice, with a player who walks every fourth tick and with one who does nothing
    at all: nothing but the player's acts and its own meals ever happens to the body, and its own mind is never
    asked. The one who does nothing stands where it stood."""
    sim, a, e0, bed, tile = held_two_days(True, act_every)
    assert forced(sim, a["id"], e0) == []
    mine = {e.kind for e in sim.events[e0:] if e.actor == a["id"]}
    assert mine <= {"act", "moved", "eat", "receipt", "meet", "noticed", "tithe"}, mine  # tithe: the village's, on everyone
    if not act_every:
        assert sim.tile(a) == tile and not [e for e in sim.events[e0:] if e.actor == a["id"] and e.kind == "activity"]
    else:  # every walk landed, at 03:00 as at noon
        walks = [e for e in sim.events[e0:] if e.actor == a["id"] and e.kind == "act"]
        assert walks and len([e for e in sim.events[e0:] if e.actor == a["id"] and e.kind == "moved"]) == len(walks)
    sim.finish()
    path = "/tmp/free-body-replay.jsonl"
    write_jsonl(sim.events, path)  # through the saved log, as a reopened world reads it
    assert replay(read_jsonl(path)).state_hash() == sim.state_hash()


def test_the_hold_has_no_hour_its_own_plan_never_takes_the_body_back():
    """hold-1's own test, with the key: a body whose plan would walk it to work stays put with no order for a day."""
    for free in (False, True):
        sim = world(free, seed=4, n=40)
        sim.run_until(TICKS_PER_DAY // 2)
        a = next(a for a in sim.state["agents"] if not a["asleep"] and a["role"] in S.WORKPLACE
                 and a["place"] == a["home"] and a["sleep_tick"] > sim.state["tick"] + 3 * IDLE_TICKS)
        sim.step([{"kind": "possess", "agent": a["id"]}])
        a["plan"], a["habit"] = [{"activity": "work", "start_h": 0, "end_h": 24}], "work"
        e0 = len(sim.events)
        for _ in range(2 * IDLE_TICKS):
            sim.step([])
        back = [e for e in sim.events[e0:] if e.actor == a["id"] and e.kind in ("handback", "activity")]
        assert ([e.kind for e in back] == ["handback", "activity"]) != free
        assert (a["place"] == a["home"] and a["route"] is None) == free


def test_a_sleeping_body_gets_up_at_the_possess_and_no_plan_is_asked():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 6)  # 01:00 on day 2: everyone in bed
    a = next(a for a in sim.state["agents"] if a["asleep"] and a["wake_tick"] > sim.state["tick"] + 12)
    check, e0 = Checker(sim), len(sim.events)
    assert check.step([{"kind": "possess", "agent": a["id"]},
                       {"kind": "act", "action": "walk", "to": [sim.tile(a)[0] + 1, sim.tile(a)[1]]}]) == []
    possess, wake = (next(e for e in sim.events[e0:] if e.kind == k and e.actor == a["id"]) for k in ("possess", "wake"))
    assert wake.parents == [possess.id] and wake.data == {"place": a["home"], "free": 1} and wake.id == possess.id + 1
    assert not a["asleep"] and [e.kind for e in sim.events[e0:] if e.actor == a["id"]][:4] == \
        ["possess", "wake", "act", "moved"]  # the walk sent with the possess landed
    for _ in range(TICKS_PER_DAY):
        assert check.step([]) == []
    assert forced(sim, a["id"], e0) == []
    # without the key the body sleeps on, and the same walk is refused
    sim = world(False)
    sim.run_until(TICKS_PER_DAY + 6)
    b, e0 = sim.state["agents"][a["id"]], len(sim.events)
    sim.step([{"kind": "possess", "agent": b["id"]},
              {"kind": "act", "action": "walk", "to": [sim.tile(b)[0] + 1, sim.tile(b)[1]]}])
    assert b["asleep"] and ("receipt", "asleep") in [(k, w) for _, k, w in forced(sim, b["id"], e0)]


@pytest.mark.parametrize("act", [WAVE, {"kind": "act", "action": "go_to", "place": "woods"}], ids=["wait", "walk"])
def test_a_reflection_out_when_the_player_takes_the_body_folds_its_day_and_leaves_it_up(act):
    """pace-2: in a held world with a player in it a reflection flies for two ticks. A body taken in those two ticks is
    the player's at once; when its reflection lands, its day is folded into memory as any night's and it is up."""
    sim = world(talk=PRIVATE, seed=1, n=40)
    sim.run_until(TICKS_PER_DAY // 2)
    first = next(a["id"] for a in sim.state["agents"] if a["role"] == "guard")
    sim.step([{"kind": "possess", "agent": first}])
    out = {}
    while not out and sim.state["tick"] < 2 * TICKS_PER_DAY:
        sim.step([])
        out = {int(k): f for k, f in sim.state.get("inflight", {}).items()
               if f["kind"] == "reflect" and f["due"] > sim.state["tick"] and int(k) != first}
    assert out, "not vacuous: a reflection was in flight"
    to, flight = min(out.items())
    a, check, e0 = sim.state["agents"][to], Checker(sim), len(sim.events)
    assert check.step([{"kind": "possess", "agent": to}]) == []
    while sim.state["tick"] <= flight["due"]:
        assert check.step([act]) == []
        assert not a["asleep"]
    mine = [e for e in sim.events[e0:] if e.actor == to and e.kind in ("mind_reflect", "sleep", "wake")]
    assert [e.kind for e in mine] == ["mind_reflect", "sleep", "wake"]
    assert mine[2].parents == [mine[1].id] and mine[2].data["free"] == 1 and a["recent"] == []
    if act["action"] == "go_to":
        assert mine[2].data["place"] is a["place"] is None
        assert a["route"]["to"] == a["override"]["place"] == act["place"] and a["activity"] == "visit"
        arrival = a["route"]["arrive"]
        while sim.state["tick"] <= arrival:
            assert check.step([]) == []
        assert a["place"] == act["place"] and a["route"] is None
    assert [e.data["ok"] for e in sim.events[e0:] if e.actor == to and e.kind == "receipt"] and all(
        e.data["ok"] for e in sim.events[e0:] if e.actor == to and e.kind == "receipt")
    sim.finish()
    replay(sim.events)


def test_on_release_the_villager_is_its_own_again_and_goes_to_bed_by_its_own_clock():
    sim, a, e0, bed, _ = held_two_days(True, 4)
    assert sim.state["tick"] > bed and a["needs"]["fatigue"] == 1000
    check, e1 = Checker(sim), len(sim.events)
    assert check.step([{"kind": "release"}]) == []
    while not a["asleep"] and sim.state["tick"] < 46 + 2 * TICKS_PER_DAY + 12:
        assert check.step([]) == []
    assert a["asleep"] and a["place"] == a["home"]
    assert {"activity", "mind_reflect", "sleep"} <= {e.kind for e in sim.events[e1:] if e.actor == a["id"]}


def test_no_errand_waits_for_a_morning_and_meals_are_counted_to_the_next_bedtime():
    """What reads a bedtime off the body: an errand to it never waits out a "last waking hour" (its own bedtime is
    long past and it is up), and a buy counts its meals to the hour that bedtime next falls on, not to a past one."""
    sim = world()
    sim.run_until(46)
    a = early_bird(sim)
    other = next(o for o in sim.state["agents"] if o["id"] != a["id"] and not o["asleep"])
    sim.step([{"kind": "possess", "agent": a["id"]}])
    bed = a["sleep_tick"]
    sim.run_until(bed - 3)
    assert not sim._bed_near(a) and sim._bed_tick(a) == bed
    was, sim.state["tick"] = sim.state["tick"], other["sleep_tick"] - 3  # read-only: a villager's last hour still is one
    assert sim._bed_near(other) and sim._bed_tick(other) == other["sleep_tick"]
    sim.state["tick"] = was
    sim.run_until(bed + 30)
    assert not sim._bed_near(a) and sim._bed_tick(a) == bed + TICKS_PER_DAY and a["sleep_tick"] == bed
    a["needs"]["hunger"] = 0
    assert sim._meals_left_today(a) == 1 + ((TICKS_PER_DAY - 30) * (a["body"]["metabolism"] // 100) - 500) // 450
    sim.run_until(bed + TICKS_PER_DAY + 1)
    assert sim._bed_tick(a) == bed + 2 * TICKS_PER_DAY


def test_the_checker_holds_a_free_world_to_it():
    sim = world(False)  # a world that forces the body, read as if its hold were free
    sim.run_until(46)
    a = early_bird(sim)
    sim.step([{"kind": "possess", "agent": a["id"]}])
    e0 = len(sim.events)
    sim.run_until(a["sleep_tick"] + 1)
    sim.state["stakes"]["hold"]["free"] = 1
    assert any("bedtime" in v for v in free_violations(sim, e0))
    while not a["asleep"]:
        sim.state["stakes"]["hold"].pop("free")
        sim.step([])
        sim.state["stakes"]["hold"]["free"] = 1
    bad = free_violations(sim, e0)
    assert any("is asleep" in v for v in bad) and any("slept and wasn't woken" in v for v in bad)


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_a_fuzzed_free_world_keeps_every_invariant_and_replays(seed):
    """Three days of a player who walks, waits, goes places, switches bodies and lets go, at any hour."""
    r = random.Random(seed)
    sim = world(seed=seed, n=30, talk=PRIVATE)
    sim.run_until(r.randrange(TICKS_PER_DAY))
    check = Checker(sim)
    places = sorted(sim.map["places"])
    while sim.state["tick"] < 3 * TICKS_PER_DAY:
        acts, p = [], sim.state.get("player")
        x = r.random()
        if p is None or x < 0.01:
            acts.append({"kind": "possess", "agent": r.randrange(30)})
        elif x < 0.02:
            acts.append({"kind": "release"})
        elif x < 0.3:
            t = sim.tile(sim.state["agents"][p["agent"]])
            to = [t[0] + r.randint(-3, 3), t[1] + r.randint(-3, 3)]
            if on_map(sim.map, to):
                acts.append({"kind": "act", "action": "walk", "to": to})
        elif x < 0.35:
            acts.append({"kind": "act", "action": "go_to", "place": r.choice(places)})
        elif x < 0.4:
            acts.append(dict(WAVE))
        elif x < 0.5:
            me = sim.state["agents"][p["agent"]]
            here = [o["id"] for o in sim.state["agents"] if o["id"] != me["id"] and o["place"] is not None
                    and o["place"] == me["place"] and not o["asleep"]]
            if here:
                acts.append({"kind": "act", "action": "say", "target": r.choice(here), "text": "Could you spare some food?"})
        assert check.step(acts) == [], (seed, sim.state["tick"])
    sim.finish()
    replay(sim.events)


def test_the_stake_is_recorded_in_genesis_and_needs_hold(tmp_path):
    run = persist.start(str(tmp_path / "w"), 3, 12, StubMind(), hold=True, free=True)
    assert run.sim.events[0].data["population"]["stakes"]["hold"] == {"on": 1, "free": 1}
    assert persist.config(str(tmp_path / "w"))["hold"] == {"on": 1, "free": 1}
    assert persist.start(str(tmp_path / "v"), 3, 12, StubMind(), hold=True).sim.state["stakes"]["hold"] == {"on": 1}
    with pytest.raises(ValueError, match="free is a part of the hold stake"):
        persist.start(str(tmp_path / "x"), 3, 12, StubMind(), free=True)
    assert live.SANDBOX["hold"] and live.SANDBOX["hold_free"]


# ------------------------------------------------------------------ errands and promises around a body held free
def test_a_villager_comes_to_a_free_body_whose_own_bedtime_is_behind_it(monkeypatch):
    """relay-3b (E) keeps an errand home in the asker's last waking hour. A body held free through its own bedtime
    has none: the one it asked for still sets off and arrives."""
    from test_relay import of
    from test_relay3 import YES, asked, run_on
    monkeypatch.setitem(S.HOLD, "free", 1)
    sim, me, t, b, evs = asked(YES)
    assert sim.events[0].data["population"]["stakes"]["hold"] == {"on": 1, "free": 1}
    me["sleep_tick"] = sim.state["tick"] - 1  # as it reads once the player has held the body through it
    n = len(sim.events) - len(evs)
    ev = run_on(sim, n, ("came", "come_lapsed"))
    (came,) = of(ev, "came")
    assert came.actor == b["id"] and came.data["to"] == me["id"] and not me["asleep"]
    assert forced(sim, me["id"], n) == []


def test_a_free_body_taken_on_its_errand_never_arrives_by_rule_and_the_log_check_knows(monkeypatch):
    """Review at #138, where the hold has no hour: a body the player takes while its errand to come is under way
    walks none of it, however long the player stands still. The same `came` that is its own day's after the hour
    in a world with one is a fault in a log whose hold is free."""
    from test_relay import of
    from test_relay3 import midway
    with monkeypatch.context() as m:
        m.setitem(S.HOLD, "free", 1)
        sim, n, took, ev = midway(True)
        assert not of(ev, "came", "handback") and sim.state["tick"] - took >= 40
        assert not come_violations(sim.events, n)
    sim, n, took, ev = midway(True)  # with the hour: it arrives once the hour is over, and that is no fault
    (came,) = of(ev, "came")
    assert came.tick - took >= IDLE_TICKS and not come_violations(sim.events, n)
    sim.events[0].data["population"]["stakes"]["hold"]["free"] = 1
    assert come_violations(sim.events, n) == [f"event {came.id}: an errand walked by a player's body"]


def test_what_a_free_body_owed_before_it_was_taken_waits_for_the_player_past_the_hour(monkeypatch):
    """contract-1: a delivery under way when the player takes the body waits for the player. With an hour, an idle
    body's own day hands it over once the hour is up; held free it never does, and at the due time it is owed at
    the next slot (`missed`, why "held"), which is no fault of the body's."""
    from test_contracts import DUSK, NOON, bare_missed, check, of, pair, promise, put, record
    monkeypatch.setitem(S.HOLD, "free", 1)
    sim, me, t, _ = pair()
    con = of(put(sim, promise(t, give={"coin": 3}, theirs={"food": 1})), "contract")[0]
    t["override"] = None
    t.update(place=next(p for p in ("woods", "market", "plaza", "workshop") if p != me["place"]), route=None)
    n, took = len(sim.events), None
    while sim.state["tick"] < DUSK + 2:
        m, acts = len(sim.events), []
        if of(sim.events[n:], "deliver_due") and took is None:
            acts, took = [{"kind": "possess", "agent": t["id"]}], sim.state["tick"]
        sim.step(acts)
        check(sim, m)
    evs = sim.events[n:]
    assert took is not None and DUSK - took > IDLE_TICKS and not of(evs, "breach", "kept", "handback")
    (miss,) = of(evs, "missed")
    assert miss.actor == t["id"] and bare_missed(miss) == {"contract": con.id, "clause": 1, "to": me["id"],
                                                            "due": TICKS_PER_DAY + NOON, "why": "held"}
    assert record(sim)["clauses"][1].get("misses", 0) == 0


# ------------------------------------------------------------------ Steering 2026-12-10 14:08Z: talk and work
def with_body(sim, b, start, kinds=("talk", "snub")):
    return [e for e in sim.events[start:] if e.kind in kinds and b in (e.actor, e.data.get("with"))]


@pytest.mark.parametrize("free", [True, False])
def test_rule_talk_never_draws_a_body_held_free(free):
    """A silent `talk` with the player's body is a conversation the player never had. Eight daytime hours in the
    plaza among others, the player keeping the body (a wave every third tick): with the key nobody's rule talk is
    with it, as speaker or partner; without it, it is drawn like anyone (so the test isn't vacuous)."""
    n = 0
    for seed in (4, 5):
        sim = world(free, seed=seed, n=40)
        sim.run_until(48)
        a = next(a for a in sim.state["agents"] if not a["asleep"] and a["role"] in S.WORKPLACE
                 and a["sleep_tick"] > 100)
        check = Checker(sim)
        assert check.step([{"kind": "possess", "agent": a["id"]}, {"kind": "act", "action": "go_to", "place": "plaza"}]) == []
        e0 = len(sim.events)
        while sim.state["tick"] < 96:
            assert check.step([WAVE] if sim.state["tick"] % 3 == 0 else []) == []
        assert a["place"] == "plaza" and len([e for e in sim.events[e0:] if e.kind == "talk"]) > 5  # others talk on
        n += len(with_body(sim, a["id"], e0))
        if not free and with_body(sim, a["id"], e0):  # and the log check names it, read as a free world's
            sim.state["stakes"]["hold"]["free"] = 1
            assert any("with a body held free" in v for v in free_violations(sim, e0))
    assert (n == 0) == free, n


def test_a_free_body_left_at_work_makes_nothing_outside_its_own_hours():
    """With no bedtime to end it, a body left standing at its workplace would earn a wage all night. It makes its
    goods or wage only inside the hours its own day would have had; a villager's work is untouched."""
    sim = world(seed=4, n=40)
    sim.run_until(60)
    a = next(a for a in sim.state["agents"] if a["activity"] == "work" and a["place"] == S.WORKPLACE.get(a["role"])
             and a["role"] != "farmer")  # a wage every few ticks, whatever the season
    span, bed = sim._awake_ticks(a), a["sleep_tick"]
    check = Checker(sim)
    assert check.step([{"kind": "possess", "agent": a["id"]}]) == []
    e0 = len(sim.events)
    while sim.state["tick"] < bed + 2 * TICKS_PER_DAY:
        assert check.step([]) == []
    assert a["place"] == S.WORKPLACE[a["role"]] and a["activity"] == "work" and forced(sim, a["id"], e0) == []
    made = [e.tick for e in sim.events[e0:] if e.actor == a["id"] and e.kind == "produce"]
    days = [[t for t in made if bed + (d - 1) * TICKS_PER_DAY <= t < bed + d * TICKS_PER_DAY] for d in (0, 1, 2)]
    assert all(days), "it works each of its days"
    for d, ticks in zip((0, 1, 2), days):  # each day's work lies between its own morning and its own bedtime
        assert bed + d * TICKS_PER_DAY - span <= min(ticks) and max(ticks) < bed + d * TICKS_PER_DAY, (d, ticks)
    assert sim._own_hours(sim.state["agents"][(a["id"] + 1) % 40])  # anyone else: always


def test_a_body_woken_by_the_possess_keeps_its_own_clock():
    """Taken in its sleep, the body is up at once, but its day is its own: it makes nothing at work before the
    morning it would have woken into, and its bedtime is the one that morning would have set."""
    sim = world(seed=4, n=40)
    sim.run_until(TICKS_PER_DAY + 6)
    a = next(a for a in sim.state["agents"] if a["asleep"] and a["wake_tick"] > sim.state["tick"] + 18
             and a["role"] in S.WORKPLACE and a["role"] != "farmer")
    wake, check = a["wake_tick"], Checker(sim)
    assert check.step([{"kind": "possess", "agent": a["id"]}, {"kind": "act", "action": "work"}]) == []
    assert not a["asleep"] and a["sleep_tick"] == wake + sim._awake_ticks(a)
    e0 = len(sim.events)
    while sim.state["tick"] < wake + 30:
        assert check.step([{"kind": "act", "action": "work"}] if sim.state["tick"] % 12 == 0 else []) == []
        if sim.state["tick"] == wake - 1:
            assert a["place"] == S.WORKPLACE[a["role"]] and a["activity"] == "work"  # there all night, making nothing
    made = [e.tick for e in sim.events[e0:] if e.actor == a["id"] and e.kind == "produce"]
    assert made and min(made) >= wake


def test_in_a_work_world_the_free_body_cuts_wood_at_night_by_its_players_act_and_its_trade_work_keeps_its_hours():
    """With engine 96's sources (`work` in the goods stake): the own-hours rule holds the body's work at its own
    workplace, as in any world. The player's own work_at at a tree is the player's act, at any hour: nothing of the
    body's day refuses it."""
    from asiimov import goods as G
    from test_goods_work import TREE, do, trees, walk_to
    pop = generate_population(1, 25)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "hold": {"on": 1, "free": 1},
                     "goods": G.stake(True, True, work=True)}
    sim = Sim(1, 25, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    me = next(a for a in sim.state["agents"] if a["role"] == "guard" and not a["asleep"])
    check = Checker(sim)
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    bed, span = me["sleep_tick"], sim._awake_ticks(me)
    while sim.state["tick"] < bed + 6:  # well past its own bedtime: awake, and its own hours are over
        assert check.step([]) == []
    assert not me["asleep"] and not sim._own_hours(me) and bed + TICKS_PER_DAY - span > sim.state["tick"] + 40
    t = trees(sim)[-1]
    walk_to(sim, me, t)
    t.pop("by", None)
    had = me["inv"].get("wood", 0)
    r = do(sim, t["id"])
    assert r.data["ok"] and r.data["why"] == "started"
    for _ in range(40):
        if me["inv"].get("wood", 0) > had:
            break
        assert check.step([]) == []
    assert me["inv"]["wood"] == had + TREE["gives"] and not sim._own_hours(me)
    e0 = len(sim.events)  # back at its own post for the rest of the night: a guard's watch pays nothing until morning
    while not (me["place"] == S.WORKPLACE["guard"] and me["activity"] == "work"):
        assert check.step([{"kind": "act", "action": "work"}] if sim.state["tick"] % 6 == 0 else []) == []
        assert sim.state["tick"] < bed + TICKS_PER_DAY - span - 12, "the walk back took the whole night"
    while sim.state["tick"] < bed + TICKS_PER_DAY - span - 1:
        assert check.step([{"kind": "act", "action": "work"}] if sim.state["tick"] % 12 == 0 else []) == []
    assert not [e for e in sim.events[e0:] if e.actor == me["id"] and e.kind == "produce"]
    while sim.state["tick"] < bed + TICKS_PER_DAY - span + 40:
        assert check.step([{"kind": "act", "action": "work"}] if sim.state["tick"] % 12 == 0 else []) == []
    assert [e for e in sim.events[e0:] if e.actor == me["id"] and e.kind == "produce"], "its morning pays again"


def test_the_welcome_says_the_world_holds_a_free_body_and_says_nothing_where_it_does_not():
    """A body taken awake gets no `wake` with `free`, so the hello is where a client learns it (asked by the client
    lane, PR #213, which reads welcome.world.free). A world without the key sends the welcome it always sent."""
    from asiimov.inhabitant import welcome_world
    on, off = world(), world(free=False)
    assert welcome_world(on, 3)["free"] is True
    assert "free" not in welcome_world(off, 3)
    assert {k: v for k, v in welcome_world(on, 3).items() if k != "free"} == welcome_world(off, 3)
