"""The player walks its body tile by tile (walk-1, plan/player-body-spec.md "Walking").

`walk` with a tile `to` is a player-only act. The engine steps the body toward the tile, x first and then y,
at most WALK tiles a tick, holds the tile it stands on (a["at"]) and says which place that is: the one whose
rectangle holds the tile, or none in the open, where it is with nobody. A walk isn't the tick's one act, so a
step and an act can share a tick. The outcome is a `moved` event citing the act. A mind is never offered it,
and a world with no walk is engine 38's but for the engine field."""
import hashlib
import json
import random

import pytest

from asiimov import inhabitant
from asiimov.events import Event
from asiimov.invariants import Checker, state_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov import sim as S
from asiimov.params import generate_population
from asiimov.sim import DEFAULT_STEP_TICKS, DELIBERATE_ACTIONS, IDLE_TICKS, PLAYER_ACTIONS, TICKS_PER_DAY, Sim
from asiimov.worldmap import WALK, bounds, build_map, distance, on_map, place_at

GOLDEN_38 = "f0221edafa0e75fc34bf9ff766c09b507c6d2d1a09ea794227b152ca0bdae583"  # tests/test_world.py, engine 38


def awake_body(seed=4, n=14):
    """A world at midday with an awake, unwalking body possessed. Returns (sim, body id)."""
    sim = Sim(seed, n, StubMind())
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 30)
    sim.step([{"kind": "possess", "agent": b["id"]}])
    return sim, b["id"]


def walk(x, y):
    return {"kind": "act", "action": "walk", "to": [x, y]}


def moved(sim, aid):
    return [e for e in sim.events if e.kind == "moved" and e.actor == aid]


def open_tile(sim):
    """A tile no place's rectangle holds, beside the plaza."""
    t = [0, 8]
    assert place_at(sim.map, t) is None
    return t


def walk_to(sim, tile, acts=()):
    """Walk the body to `tile`, a tick at a time, then run `acts` on the tick it gets there."""
    b = sim.state["agents"][sim.state["player"]["agent"]]
    while sim.tile(b) != list(tile):
        last = distance(sim.tile(b), tile) <= WALK
        sim.step([walk(*tile)] + (list(acts) if last else []))
        assert not state_violations(sim), sim.state["tick"]


def test_walk_is_the_players_alone():
    assert "walk" in PLAYER_ACTIONS and "walk" not in DELIBERATE_ACTIONS


@pytest.mark.usefixtures("days_from_0")
def test_a_world_with_no_walk_is_engine_38_but_for_the_version_field():
    from test_world import FIRE
    s = Sim(3, 20, StubMind())
    s.run(2, FIRE)
    s.finish()
    lines = [e.to_json() for e in s.events]
    g = json.loads(lines[0])
    g["data"]["engine"] = "38"
    lines[0] = json.dumps(g, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256("".join(l + "\n" for l in lines).encode()).hexdigest() == GOLDEN_38


def test_every_anchor_is_in_its_own_place_and_a_shared_tile_has_one_owner():
    for n in (1, 5, 28, 60):
        m = build_map([f"home_{i}" for i in range(n)])
        for name, p in m["places"].items():
            assert place_at(m, p["anchor"]) == name
        x0, y0, x1, y1 = bounds(m)
        shuffled = {"places": dict(reversed(list(m["places"].items())))}
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                assert place_at(m, [x, y]) == place_at(shuffled, [x, y])  # never the listing order
    assert not on_map(m, [x1 + 1, 0]) and not on_map(m, [0.0, 0]) and not on_map(m, [True, 0]) and not on_map(m, [0])


def test_a_step_lands_on_the_tile_and_the_engine_says_which_place_it_is():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    here, frm = a["place"], sim.tile(a)
    rx, ry, w, h = sim.map["places"][here]["rect"]
    corner = [rx + w - 1, ry + h - 1]  # another tile of the place it is in
    sim.step([walk(*corner)])
    m = moved(sim, b)[-1]
    assert m.data == {"from": frm, "pos": corner, "place": here} and m.origin == "rule"
    act = sim.events[m.parents[0]]
    assert act.kind == "act" and act.origin == "player" and act.data == {"action": "walk", "to": corner}
    assert a["place"] == here and a["at"] == corner and a["route"] is None and sim.tile(a) == corner
    assert inhabitant.view(sim, b)["pos"] == corner and inhabitant.view(sim, b)["place"] == here
    assert not state_violations(sim)


def test_in_the_open_it_is_at_no_place_and_with_nobody():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    tile = open_tile(sim)
    walk_to(sim, tile)
    assert a["place"] is None and a["route"] is None and a["at"] == tile
    assert all(not sim._together(a, o) for o in sim.state["agents"] if o is not a)
    v = inhabitant.view(sim, b)
    assert v["place"] is None and v["route"] is None and v["pos"] == tile and v["present"] == []
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "ask_food", "target": (b + 1) % len(sim.state["agents"])}])
    r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == b)
    assert not r.data["ok"]  # nobody is here to ask


def test_it_walks_at_most_walk_tiles_a_tick_x_first_over_all_its_walks_that_tick():
    sim, b = awake_body(n=120)  # a big map: the far corner is more than a tick away
    a = sim.state["agents"][b]
    x0, y0, x1, y1 = bounds(sim.map)
    frm = sim.tile(a)
    far = max(([x0, y0], [x0, y1], [x1, y0], [x1, y1]), key=lambda c: distance(frm, c))
    assert abs(far[0] - frm[0]) > WALK // 2 and distance(frm, far) > 2 * WALK
    near = [frm[0] + (WALK // 2 if far[0] > frm[0] else -WALK // 2), frm[1]]
    sim.step([walk(*near), walk(*far), walk(*far)])  # half a tick's walk, then the rest of it, then nothing left
    first, second, third = moved(sim, b)[-3:]
    assert first.data["pos"] == near
    assert distance(near, second.data["pos"]) == WALK - WALK // 2 and second.data["from"] == near
    assert third.data["pos"] == third.data["from"] == second.data["pos"]  # the tick's tiles are spent
    assert distance(frm, sim.tile(a)) == WALK
    sim.step([walk(*far)])
    assert distance(frm, sim.tile(a)) == 2 * WALK  # a new tick, a new WALK tiles
    assert sim.tile(a)[1] == frm[1] or sim.tile(a)[0] == far[0]  # x first, then y
    assert not state_violations(sim)


def test_a_walk_and_an_act_share_a_tick_and_the_act_is_judged_where_it_now_stands():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    a["inv"]["coin"], a["inv"]["food"] = 50, 0
    sim.state["market_food"] = max(sim.state["market_food"], 5)
    stall = sim.map["places"]["market"]["anchor"]
    stall = [stall[0] + 1, stall[1] + 1]
    food = a["inv"]["food"]
    n = len(sim.events)
    walk_to(sim, stall, acts=[{"kind": "act", "action": "buy_food"}])
    assert a["place"] == "market" and a["at"] == stall
    r = [e for e in sim.events[n:] if e.kind == "receipt" and e.actor == b and e.data["action"] == "buy_food"]
    assert len(r) == 1 and r[0].data["ok"] and a["inv"]["food"] > food
    assert not any(e.kind == "receipt" and e.data["why"] == "one act per tick" for e in sim.events[n:])


def test_villagers_see_it_where_it_stands():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    other = next(o for o in sim.state["agents"] if o is not a and not o["asleep"] and o["place"] not in (None, a["place"]))
    rx, ry, w, h = sim.map["places"][other["place"]]["rect"]
    walk_to(sim, [rx, ry])
    if other["place"] == a["place"]:  # it may have left while the body walked over
        assert sim._together(a, other)
        assert b in [p["id"] for p in sim._view(other, {other["place"]: [other["id"], b]})["present"]]
    assert a["place"] == place_at(sim.map, [rx, ry])


def test_it_stands_there_for_a_steps_time_then_the_day_takes_over():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    tile = open_tile(sim)
    walk_to(sim, tile)
    assert a["override"]["do"] == "roam" and a["activity"] == "visit"
    for _ in range(IDLE_TICKS - 2):  # no order yet for an hour: nothing moves it
        sim.step([])
        assert a["at"] == tile and a["place"] is None
        assert not state_violations(sim)
    for _ in range(DEFAULT_STEP_TICKS + IDLE_TICKS):
        sim.step([])
        assert not state_violations(sim), sim.state["tick"]
    assert "at" not in a and (a["route"] is not None or a["place"] is not None)  # its plan or its mind walked it on


def test_other_acts_work_from_the_open_and_replace_the_stand():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    walk_to(sim, open_tile(sim))
    sim.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    r = next(e for e in reversed(sim.events) if e.kind == "receipt" and e.actor == b)
    assert r.data["why"] == "heading there" and a["override"]["do"] == "go"
    sim.step([])
    assert a["route"] is not None and a["route"]["to"] == "woods" and "at" not in a
    assert a["route"]["from"] == open_tile(sim)  # it sets out from the tile it stood on
    while a["route"]:
        sim.step([])
    assert a["place"] == "woods"
    sim.step([walk(0, 8)])  # a walk takes it off a route it is on, from where it is
    sim.step([{"kind": "act", "action": "home"}])
    sim.step([])
    assert a["override"]["do"] == "home" and not state_violations(sim)


def test_a_walk_stops_a_route_where_the_body_is():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    sim.step([{"kind": "act", "action": "go_to", "place": "woods" if a["place"] != "woods" else "field"}])
    sim.step([])
    assert a["route"] is not None
    sim.step([])
    at = sim.tile(a)
    sim.step([walk(*at)])  # stand here
    assert a["route"] is None and a["at"] == at and a["place"] == place_at(sim.map, at)
    assert moved(sim, b)[-1].data["from"] == at and not state_violations(sim)


def test_a_seeker_waits_while_the_body_is_in_the_open():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    walk_to(sim, open_tile(sim))
    seeker = next(o for o in sim.state["agents"] if o is not a and not o["asleep"] and o["place"] is not None)
    seeker["override"] = {"do": "seek", "target": b, "event": seeker["plan_event"], "left": 6}
    was = seeker["place"]
    sim.step([walk(*open_tile(sim))])
    assert seeker["place"] == was and seeker["route"] is None  # nowhere to go to: it waits where it is
    assert not state_violations(sim)


def test_a_sleeper_and_a_body_at_bedtime_dont_walk():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    while not a["asleep"]:
        late = sim.state["tick"] >= a["sleep_tick"] or a["needs"]["fatigue"] >= 1000
        n = len(sim.events)
        sim.step([walk(0, 8)])
        if late:
            r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == b and e.data["action"] == "walk")
            assert not r.data["ok"] and r.data["why"] == "bedtime"
            assert not any(e.kind == "moved" for e in sim.events[n:])
        assert not state_violations(sim), sim.state["tick"]
    assert a["place"] == a["home"]  # the world walked it home
    n = len(sim.events)
    sim.step([walk(0, 8)])
    r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == b)
    assert r.data == {"action": "walk", "ok": False, "why": "asleep"}


def test_release_leaves_it_standing_and_drops_the_stand():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    tile = open_tile(sim)
    walk_to(sim, tile)
    sim.step([{"kind": "release"}])
    assert a["override"] is None and not state_violations(sim)
    for _ in range(3):
        sim.step([])
        assert not state_violations(sim)
    assert "at" not in a  # its own day walked it on, from the tile


def test_walking_away_from_an_asker_declines():
    from test_player_ask import scene
    sim, x, b, _ = scene("ask_food")
    p = sim.state["player"]
    for _ in range(4):
        if p.get("asks"):
            break
        sim.step([])
    assert p.get("asks"), "the scene's ask is waiting on the player"
    ask = p["asks"][0]["event"]
    n = len(sim.events)
    sim.step([walk(*open_tile(sim))])
    assert "asks" not in p
    r = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == x and ask in e.parents)
    assert not r.data["ok"]


@pytest.mark.parametrize("act", [
    {"kind": "act", "action": "walk"},                                   # no tile
    {"kind": "act", "action": "walk", "to": [0]},                        # half a tile
    {"kind": "act", "action": "walk", "to": [0.5, 1]},                   # not whole
    {"kind": "act", "action": "walk", "to": [True, 1]},
    {"kind": "act", "action": "walk", "to": "plaza"},
    {"kind": "act", "action": "walk", "to": [10 ** 6, 0]},               # off the map
    {"kind": "act", "action": "walk", "to": [0, 0], "target": 1},        # a tile and a person
    {"kind": "act", "action": "work", "to": [0, 0]},                     # a tile on another act
    {"kind": "act", "action": "go_to", "place": "woods", "to": [0, 0]},
])
def test_a_bad_walk_is_refused_before_it_is_logged(act):
    sim, _ = awake_body()
    n = len(sim.events)
    with pytest.raises(ValueError):
        sim.step([act])
    assert all(e.kind != "act" for e in sim.events[n:])


def session(seed, agents=20, days=2):
    """A session of random walks and acts, some several to a tick, checked every tick."""
    rng = random.Random(seed)
    sim = Sim(seed, agents, StubMind())
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"])
    sim.step([{"kind": "possess", "agent": b}])
    x0, y0, x1, y1 = bounds(sim.map)
    check = Checker(sim)
    anchors = [p["anchor"] for p in sim.map["places"].values()]
    for _ in range(days * TICKS_PER_DAY):
        acts = []
        for _ in range(rng.choice((0, 0, 1, 1, 2))):
            ax, ay = rng.choice(anchors)
            to = rng.choice(([rng.randint(x0, x1), rng.randint(y0, y1)], [ax + rng.randint(-3, 3), ay + rng.randint(-3, 3)]))
            acts.append(walk(*to) if on_map(sim.map, to) else walk(ax, ay))
        if rng.random() < 0.3:
            action = rng.choice(DELIBERATE_ACTIONS + ("go_to",))
            act = {"kind": "act", "action": action}
            if action == "go_to":
                act["place"] = rng.choice(sorted(sim.map["places"]))
            elif action in ("seek", "avoid", "give_food", "give_coin", "ask_kin", "ask_food", "buy_from", "steal"):
                act["target"] = rng.randrange(agents)
            acts.insert(rng.randrange(len(acts) + 1), act)
        check.before(acts)
        sim.step(acts)
        bad = check.after()
        assert not bad, bad
    return sim, b


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_session_of_walks_and_acts_keeps_every_invariant_and_replays_exactly(seed):
    sim, b = session(seed)
    sim.finish()
    places = {m.data["place"] for m in moved(sim, b)}
    assert len(moved(sim, b)) > 50 and None in places and len(places) > 3
    events = [Event(**json.loads(e.to_json())) for e in sim.events]
    assert replay(events).state_hash() == sim.state_hash()


def test_the_viewer_places_a_walked_body_from_the_log_alone():
    from asiimov.viewer import moves
    sim, b = awake_body()
    rng, truth = random.Random(5), []
    x0, y0, x1, y1 = bounds(sim.map)
    start = sim.state["tick"]
    for i in range(TICKS_PER_DAY):
        acts = [walk(rng.randint(x0, x1), rng.randint(y0, y1))] if rng.random() < 0.5 else []
        if i % 17 == 16:
            acts.append({"kind": "act", "action": "go_to", "place": "market"})
        sim.step(acts)
        a = sim.state["agents"][b]
        truth.append((a["place"], a["activity"], a.get("at")))
    mv = moves([json.loads(e.to_json()) for e in sim.events])[b]
    for i, (place, activity, at) in enumerate(truth):
        m = next(x for x in reversed(mv) if x[0] <= start + i)
        assert m[1:3] == [place, activity], (i, m)
        if place is None and at is not None:  # standing in the open: the page draws it on its tile
            assert m[3:5] == [at, None], (i, m)
    assert any(p is None and at is not None for p, _, at in truth) \
        and any(p is not None and at is not None for p, _, at in truth) and any(p is None and at is None for p, _, at in truth)


def test_a_snapshot_keeps_the_tile():
    sim, b = awake_body()
    tile = open_tile(sim)
    walk_to(sim, tile)
    twin = Sim.restore(json.loads(json.dumps(sim.snapshot())), sim.events, StubMind())
    for s in (sim, twin):
        for t in range(30):
            s.step([walk(tile[0] + t % 3, tile[1])] if t % 4 == 0 else [])
    assert twin.state_hash() == sim.state_hash() and [e.to_json() for e in twin.events] == [e.to_json() for e in sim.events]


# ---------------------------------------------------------------- late walks (E4) and the live runner
def test_a_late_walk_joins_the_tick_and_a_late_act_after_it_is_judged_there():
    sim, b = awake_body()
    a = sim.state["agents"][b]
    a["inv"]["coin"], a["inv"]["food"] = 50, 0
    sim.state["market_food"] = max(sim.state["market_food"], 5)
    stall = sim.map["places"]["market"]["anchor"]
    walk_to(sim, [stall[0] - 1, stall[1] + 3])  # just outside the market, in the open
    assert a["place"] is None
    got = []

    def during(s, done):
        got.append(s.late_act({"kind": "act", "action": "walk", "to": stall}))
        got.append(s.late_act({"kind": "act", "action": "buy_food"}))
    n = len(sim.events)
    sim.step([], during=during)
    tick_events = sim.events[n:]
    assert None not in got and sim.events[got[0]].data == {"action": "walk", "to": stall, "late": True}
    m = next(e for e in tick_events if e.kind == "moved")
    assert m.parents == [got[0]] and m.data["place"] == "market" and a["place"] == "market"
    r = next(e for e in tick_events if e.kind == "receipt" and e.parents[0] == got[1])
    assert r.data["ok"], r.data
    minds = [e.id for e in tick_events if e.origin == "mind"]
    assert not minds or r.id < min(minds)
    assert not state_violations(sim)


def test_late_walks_replay_where_they_joined():
    sim, b = awake_body()  # nothing set by hand here: a replay has only the log
    stall = sim.map["places"]["market"]["anchor"]
    for t in range(40):
        sim.step([], during=(lambda s, d: [s.late_act({"kind": "act", "action": "walk", "to": [stall[0] + t % 7 - 3, stall[1] + t % 9]}),
                                           s.late_act({"kind": "act", "action": "buy_food"})])
                 if t % 3 == 0 else None)
        assert not state_violations(sim)
    assert sum(e.kind == "act" and e.data.get("late") and e.data["action"] == "walk" for e in sim.events) == 14
    sim.finish()
    events = [Event(**json.loads(e.to_json())) for e in sim.events]
    assert replay(events).state_hash() == sim.state_hash()


def test_the_live_runner_takes_a_walk_with_a_tile_and_refuses_it_without(tmp_path):
    from asiimov import live
    from test_player_body import intent
    r = live.LiveRunner(str(tmp_path / "w"), StubMind(), 4, 10)
    assert r.verbs()["act"]["to"] == bounds(r.sim.map) and "walk" in r.verbs()["act"]["action"]
    assert r.submit(intent("p", "possess", {"agent": 1}, 0)) is None
    r.step()
    no = lambda i, a: r.submit(intent(i, "act", a, 1))["reason"]
    assert no("x1", {"action": "walk"}) == "bad_args"
    assert no("x2", {"action": "walk", "to": [0.5, 0]}) == "bad_args"
    assert no("x3", {"action": "walk", "to": [10 ** 6, 0]}) == "bad_args"
    assert no("x4", {"action": "walk", "to": [0, 0], "target": 2}) == "bad_args"
    assert no("x5", {"action": "work", "to": [0, 0]}) == "bad_args"
    assert no("x6", {"action": "walk", "to": [0, 0], "place": "woods"}) == "bad_args"
    home = r.sim.map["places"][r.sim.state["agents"][1]["home"]]
    inside, outside = [home["rect"][0], home["rect"][1]], [0, 8]
    within, leaving = intent("w1", "act", {"action": "walk", "to": inside}, 1), intent("w2", "act", {"action": "walk", "to": outside}, 1)
    # time-1a: no walk pulls the next tick, wherever it lands; it is applied and answered as it arrives (test_time.py)
    assert not r.pulls(within) and not r.pulls(leaving) and r.pulls(intent("a", "act", {"action": "work"}, 1))
    assert r.submit(within) is None
    _, events, acks = r.step()
    assert [a["status"] for a in acks] == ["applied"]
    act = next(e for e in events if e.kind == "act")
    assert act.data == {"action": "walk", "to": inside}
    # asleep at this hour, so the engine's answer is a receipt, not a move
    assert next(e for e in events if e.parents and e.parents[0] == act.id).data["why"] == "asleep"
    assert r.view()["agents"][1]["pos"] == r.sim.tile(r.sim.state["agents"][1])


def test_a_live_session_of_walks_equals_batch_and_replays(tmp_path):
    from asiimov import live
    from asiimov.events import read_jsonl
    from test_inhabitant import batch_of
    from test_player_body import intent
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 6, 12)
    while r.sim.state["tick"] < TICKS_PER_DAY // 2:
        r.step()
    b = next(a["id"] for a in r.sim.state["agents"] if not a["asleep"])
    assert r.submit(intent("p", "possess", {"agent": b}, r.sim.state["tick"])) is None
    r.step()
    rng = random.Random(5)
    x0, y0, x1, y1 = bounds(r.sim.map)
    for i in range(80):
        t = r.sim.state["tick"]
        assert r.submit(intent(f"w{i}", "act", {"action": "walk", "to": [rng.randint(x0, x1), rng.randint(y0, y1)]}, t)) is None
        if i % 7 == 0:
            assert r.submit(intent(f"a{i}", "act", {"action": "rest"}, t)) is None
        _, _, acks = r.step()
        assert all(a["status"] == "applied" for a in acks)
    v = inhabitant.view(r.sim, b)
    assert v["pos"] == r.sim.tile(r.sim.state["agents"][b])
    r.finish()
    events = read_jsonl(out + "/events.jsonl")
    assert sum(e.kind == "moved" for e in events) > 20
    assert replay(events).state_hash() == r.sim.state_hash()
    assert batch_of(out) == [e.to_json() for e in events]


# ------------------------------------------------------------------ hold-1: a held body is its player's
# In a world whose stakes hold `hold` (asiimov.live --hold), a possessed body is the player's for an hour after
# each order: possess, or any act, a walk step too. In that hour its own plan, habit and intent start nothing,
# and no step the player's act didn't start runs (a rule's errand, its mind's one-off).
# After an hour with no order its day takes it back, and the log says so. A world without the stake is engine
# 46's but for the engine field, player or not: the sessions pinned in test_text1, test_think1, test_pace2,
# test_deal, test_script_mind, test_player_body and test_verbs are worlds without it, and they still hold.
WAVE = {"kind": "act", "action": "wait"}


def hold_world(seed=4, n=40, hold=True, mind=None, things=False):
    pop = generate_population(seed, n)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), **({"hold": dict(S.HOLD)} if hold else {})}
    if things:
        from asiimov.things import DEFAULTS
        pop["stakes"]["things"] = json.loads(json.dumps(DEFAULTS))
    return Sim(seed, n, mind or StubMind(), genesis=pop)


def standing(sim, span):
    """Awake adults standing at a place whose bedtime is more than `span` ticks off."""
    return [a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
            and a["sleep_tick"] > sim.state["tick"] + span + 2 and a["role"] != "child"]


def own_moves(sim, b, start=0):
    return [e for e in sim.events[start:] if e.actor == b and e.kind == "activity"]


def kept_busy(hold, seed, start, span=DEFAULT_STEP_TICKS):
    """Each of eight bodies held from `start` by a player who does something every third tick and never walks:
    how many of them the world moved in `span` ticks."""
    moved_n, n = 0, 0
    base = hold_world(seed, hold=hold)
    base.run_until(start)
    for b in standing(base, span)[:8]:
        sim = hold_world(seed, hold=hold)
        sim.run_until(start)
        a = sim.state["agents"][b]
        sim.step([{"kind": "possess", "agent": b}])
        was, e0 = (a["place"], sim.tile(a), a["activity"]), len(sim.events)
        for k in range(1, span + 1):
            sim.step([WAVE] if k % 3 == 0 else [])
            assert not state_violations(sim), sim.state["tick"]
        n += 1
        moved_n += bool(own_moves(sim, b, e0))
        if hold:
            assert (a["place"], sim.tile(a), a["activity"]) == was, (seed, start, b)
    return moved_n, n


def test_a_held_body_whose_player_keeps_acting_is_never_moved_by_its_own_day():
    """The dry run's dead spot (2026-11-26): trades and talk at a home, and the body left for work mid-visit.
    Without the stake that is what happens to some of these bodies; with it, to none."""
    starts = (48, 72, 96)  # 08:00, 12:00 and 16:00
    assert [kept_busy(True, 4, t) for t in starts] == [(0, 8)] * 3
    assert sum(kept_busy(False, 4, t)[0] for t in starts) >= 6  # not vacuous: their plans and habits do walk them off


def needing_work(sim, b):
    """Give body `b` a plan that has it at work all day, so its own day would walk it there now."""
    a = sim.state["agents"][b]
    a["plan"], a["habit"] = [{"activity": "work", "start_h": 0, "end_h": 24}], "work"
    return a


def at_home_worker(sim):
    return next(b for b in standing(sim, 40) if sim.state["agents"][b]["role"] in S.WORKPLACE
                and sim.state["agents"][b]["place"] == sim.state["agents"][b]["home"])


def test_after_an_hour_with_no_order_its_day_takes_it_back_and_says_so():
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a, e0 = needing_work(sim, b), len(sim.events)
    for _ in range(IDLE_TICKS - 1):  # possess was the order: for the rest of that hour nothing of its own starts
        sim.step([])
        assert a["place"] == a["home"] and not own_moves(sim, b, e0)
    sim.step([])
    (off,) = own_moves(sim, b, e0)
    assert off.data["activity"] == "work" and off.data["idle"] is True and off.tick == sim.state["tick"] - 1
    assert a["route"] is not None
    e1 = len(sim.events)
    sim.step([WAVE])  # any act takes it back: it finishes the walk it is on, and nothing new starts
    a["plan"], a["habit"] = [{"activity": "rest", "start_h": 0, "end_h": 24}], "rest"
    for _ in range(IDLE_TICKS - 1):
        sim.step([])
    assert not own_moves(sim, b, e1) and a["place"] == S.WORKPLACE[a["role"]] and a["activity"] == "work"
    assert not state_violations(sim)


def test_without_the_stake_the_same_body_is_walked_off_at_once_and_nothing_says_idle():
    sim = hold_world(hold=False)
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a, e0 = needing_work(sim, b), len(sim.events)
    sim.step([])
    (off,) = own_moves(sim, b, e0)
    assert off.data["activity"] == "work" and "idle" not in off.data
    for _ in range(3 * TICKS_PER_DAY):  # bedtimes too: neither field is ever written
        sim.step([])
    assert not any("idle" in e.data or "bedtime" in e.data for e in sim.events if e.kind == "activity")


def test_the_players_own_steps_and_stand_still_run_while_it_holds():
    """A go_to walks it (condition 1: a plan the player set reaches the engine as acts, each a running step),
    and where the player walked it, it stays for as long as the player keeps acting: past the walk's own
    3-hour stand, which used to be all that kept it (the dry run: last walk at tick 64, off to work at 82)."""
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a = needing_work(sim, b)
    e0 = len(sim.events)
    sim.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    while a["place"] != "woods":
        sim.step([WAVE])
    (went,) = own_moves(sim, b, e0)
    assert went.data["place"] == "woods" and "idle" not in went.data
    assert sim.events[went.parents[0]].origin == "player"
    tile = [sim.tile(a)[0] + 2, sim.tile(a)[1]]
    walk_to(sim, tile)
    e1 = len(sim.events)
    for k in range(DEFAULT_STEP_TICKS + 2 * IDLE_TICKS):
        sim.step([WAVE] if k % 3 == 0 else [])
        assert a["at"] == tile, sim.state["tick"]
    assert a["override"] is None and not own_moves(sim, b, e1)  # the stand ran out; the hold is what keeps it
    assert not state_violations(sim)


def test_its_own_intent_waits_and_loses_no_time():
    """An intent its mind set before the player took it authors nothing while the player keeps acting, and its
    step's time doesn't run: a held hour can't end it with "time ran out". At the hand-back it goes on with all
    the time it had (Steering 2026-11-26 10:43Z)."""
    from test_intents import awake, deliberate_now
    sim = hold_world(1, 12)
    a, t = awake(sim, [0, 5])
    a["cognition"]["deliberation_threshold"] = 1000  # its mind isn't woken again: the intent is all that runs
    t.update(asleep=True, wake_tick=10**6)  # asleep at home: a seek for it can only run out of time
    deliberate_now(sim, a, {"action": "seek", "target": 5, "goal": "see Bo", "then": []})
    sim.step([{"kind": "possess", "agent": 0}])
    was, e0 = json.dumps(a["intent"], sort_keys=True), len(sim.events)
    place = a["place"]
    for k in range(2 * DEFAULT_STEP_TICKS):  # twice the step's whole time
        sim.step([WAVE] if k % 3 == 0 else [])
        assert json.dumps(a["intent"], sort_keys=True) == was and a["place"] == place, sim.state["tick"]
    assert not [e for e in sim.events[e0:] if e.actor == 0 and e.kind.startswith("intent_")]
    assert not own_moves(sim, 0, e0)
    left = a["intent"]["left"]
    e1 = len(sim.events)
    sim.step([WAVE])
    for _ in range(IDLE_TICKS - 1):
        sim.step([])
    assert a["intent"]["left"] == left == DEFAULT_STEP_TICKS
    for _ in range(left - 1):  # handed back: the seek sets out and runs its full time, less a tick
        sim.step([])
        assert a["intent"] is not None, sim.state["tick"]
    assert own_moves(sim, 0, e1)[0].data["idle"] is True
    sim.step([])
    sim.step([])
    failed = [e for e in sim.events[e1:] if e.actor == 0 and e.kind == "intent_failed"]
    assert failed and failed[0].data["why"] == "time ran out" and a["intent"] is None


def on_a_supply_run(hold):
    """Review's case (2026-11-29, reviews/repros/hold-1/one.py): seed 2, 60 villagers, tick 43. Body 16 is on a
    supply run a rule set (`trade_due`), walking to its supplier, when the player takes it."""
    sim = hold_world(2, n=60, hold=hold)
    sim.run_until(43)
    a = sim.state["agents"][16]
    assert a["override"]["do"] == "trade" and sim.events[a["override"]["event"]].kind == "trade_due"
    sim.step([{"kind": "possess", "agent": 16}])
    return sim, a


def test_a_rules_errand_set_before_the_player_took_it_waits_too():
    """A supply run is a step no act of the player's started. While the player keeps acting it walks the body
    nowhere and spends none of its coin, its time doesn't run and the day's try isn't used up; at the hand-back
    it goes on with all of it, and that walk says idle. Without the stake the run goes on under the player."""
    sim, a = on_a_supply_run(True)
    was, coin, e0 = json.dumps(a["override"], sort_keys=True), a["inv"]["coin"], len(sim.events)
    for k in range(1, 2 * IDLE_TICKS + 1):
        sim.step([WAVE] if k % 3 == 0 else [])
        assert json.dumps(a["override"], sort_keys=True) == was and a["inv"]["coin"] == coin, sim.state["tick"]
    assert not own_moves(sim, 16, e0) and not a.get("trade_try")
    assert not [e for e in sim.events[e0:] if e.actor == 16 and e.kind == "receipt" and e.data["action"] != "wait"]
    e1 = len(sim.events)
    while a["override"] is not None:
        sim.step([])
    (off,) = own_moves(sim, 16, e1)
    assert off.data["idle"] is True and off.tick >= sim.state["player"]["order"] + IDLE_TICKS
    (bought,) = [e for e in sim.events[e1:] if e.actor == 16 and e.kind == "receipt"]
    assert bought.data["action"] == "trade" and bought.data["ok"] and a["inv"]["coin"] == coin - 1
    assert a["trade_try"] == {"crafter": 0} and not state_violations(sim)
    plain, p = on_a_supply_run(False)  # not vacuous: without the stake it is walked on and buys within the hour
    e0 = len(plain.events)
    for k in range(1, IDLE_TICKS + 1):
        plain.step([WAVE] if k % 3 == 0 else [])
    assert own_moves(plain, 16, e0) and p["override"] is None and p["trade_try"] == {"crafter": 0}


def test_no_step_but_the_players_own_moves_a_held_body():
    """Every kind of one-off a body can carry into the player's hands, across a morning: a supply run, a stock
    trip, a sick day's walk home. Held, none of them moves it."""
    kinds, moved = set(), []
    for t in range(40, 76, 6):
        base = hold_world(2, n=60)
        base.run_until(t)
        for b in [x["id"] for x in base.state["agents"] if not x["asleep"] and x["override"]
                  and x["sleep_tick"] > t + 10 and base.events[x["override"]["event"]].origin != "player"][:2]:
            sim = hold_world(2, n=60)
            sim.run_until(t)
            a = sim.state["agents"][b]
            kinds.add(a["override"]["do"])
            was = json.dumps(a["override"], sort_keys=True)
            sim.step([{"kind": "possess", "agent": b}])
            e0 = len(sim.events)
            for k in range(1, IDLE_TICKS + 1):
                sim.step([WAVE] if k % 3 == 0 else [])
            moved += [(t, b)] * bool(own_moves(sim, b, e0) or json.dumps(a["override"], sort_keys=True) != was)
    assert not moved and "trade" in kinds, (moved, kinds)


def shop_block_walk(hold):
    """A hungry worker at home whose plan is a shop block: it sets off for the market, and the player takes it."""
    sim = hold_world(hold=hold)
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    a = sim.state["agents"][b]
    a["plan"], a["habit"], a["inv"]["food"] = [{"activity": "shop", "start_h": 0, "end_h": 24}], "shop", 0
    sim.step([])
    assert a["activity"] == "shop" and a["route"]["to"] == "market"
    coin, e0 = a["inv"]["coin"], len(sim.events)
    sim.step([{"kind": "possess", "agent": b}])
    k = 0
    while a["place"] != "market" or k < 3:
        k += 1
        sim.step([WAVE] if k % 3 == 0 else [])
    return a, coin, [e for e in sim.events[e0:] if e.actor == b and e.kind == "receipt" and e.data["action"] == "buy_food"]


def test_a_held_body_that_finishes_a_walk_to_the_market_buys_nothing_by_its_plan():
    """It finishes the walk it was on, and the plan's buy on arrival waits with the plan: the coin is the
    player's to spend (its own buy_food is one key). Without the stake the body buys as it arrives."""
    a, coin, bought = shop_block_walk(True)
    assert a["place"] == "market" and not bought and a["inv"] == {**a["inv"], "food": 0, "coin": coin}
    a, coin, bought = shop_block_walk(False)
    assert a["place"] == "market" and len(bought) == 1 and bought[0].data["ok"] and a["inv"]["coin"] < coin


def test_a_held_bodys_meal_says_what_it_left():
    """Its own `eat` carries the food it has left (the client's "2 left" reads it, not a view that may be a buy
    behind). No other body's meal says so, and none does in a world without the stake."""
    for hold in (True, False):
        sim = hold_world(hold=hold)
        sim.run_until(TICKS_PER_DAY // 2)
        b = standing(sim, 40)[0]
        a = sim.state["agents"][b]
        sim.step([{"kind": "possess", "agent": b}])
        a["inv"]["food"], a["needs"]["hunger"] = 3, 900
        e0 = len(sim.events)
        for _ in range(TICKS_PER_DAY // 4):
            sim.step([WAVE])
        meals = [e for e in sim.events[e0:] if e.kind == "eat"]
        mine = [e for e in meals if e.actor == b]
        assert mine and len(meals) > len(mine)
        assert [e.data for e in mine][0] == ({"left": 2} if hold else {})
        assert not any("left" in e.data for e in meals if e.actor != b)


# ------------------------------------------------------------------ hold-2: one clock, and the hand-back is said
# The AI playtest on Build 1 (2026-12-02, results/s16b/aipt-b1): the player walked onto the market at tick 82 and
# stood still. The hold's hour ran out at 88, but walk-1's own three-hour stand kept the body until 100, so nothing
# was handed back and nothing said so. In a holding world a walk's stand now lasts the hold's hour, and the body's
# own `handback` says when it is its own again, wherever it stands and whether or not its day then moves it.
def handbacks(sim, b, start=0):
    return [e for e in sim.events[start:] if e.actor == b and e.kind == "handback"]


def test_a_walk_and_then_stillness_hands_the_body_back_after_the_one_hour():
    """The playtest's case. The walk is the order; an hour on the body is its own, and its day takes it."""
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a = needing_work(sim, b)
    tile = [sim.tile(a)[0] + 1, sim.tile(a)[1]]
    walk_to(sim, tile)
    assert a["override"]["do"] == "roam" and sim.state["player"]["order"] == sim.state["tick"] - 1
    e0 = len(sim.events)
    for _ in range(IDLE_TICKS - 1):
        sim.step([])
        assert a["at"] == tile and not own_moves(sim, b, e0) and not handbacks(sim, b, e0), sim.state["tick"]
    sim.step([])
    (back,) = handbacks(sim, b, e0)
    (off,) = own_moves(sim, b, e0)
    assert back.data == {"still": IDLE_TICKS} and back.origin == "rule" and back.id < off.id
    assert sim.events[back.parents[0]].kind == "possess"
    assert off.data["activity"] == "work" and off.data["idle"] is True and off.tick == back.tick
    assert not state_violations(sim)
    plain = hold_world(hold=False)  # without the stake a walk's stand is walk-1's three hours, and nothing says so
    plain.run_until(TICKS_PER_DAY // 2)
    plain.step([{"kind": "possess", "agent": b}])
    p = needing_work(plain, b)
    walk_to(plain, tile)
    e0 = len(plain.events)
    for _ in range(DEFAULT_STEP_TICKS - 1):
        plain.step([])
        assert p["at"] == tile and not own_moves(plain, b, e0), plain.state["tick"]
    plain.step([])
    assert own_moves(plain, b, e0) and not [e for e in plain.events if e.kind == "handback"]


def test_the_hand_back_is_said_once_wherever_the_body_stands():
    """A body whose own day keeps it where it is gets no `activity`, and still learns it is its own again: once
    for each order, and again after the next one."""
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a = sim.state["agents"][b]
    a["plan"], a["habit"] = [{"activity": a["activity"], "start_h": 0, "end_h": 24}], a["activity"]
    e0 = len(sim.events)
    for _ in range(IDLE_TICKS - 1):
        sim.step([])
    assert not handbacks(sim, b, e0)
    for _ in range(2 * IDLE_TICKS):
        sim.step([])
        a["habit"] = a["activity"]
    assert [e.data for e in handbacks(sim, b, e0)] == [{"still": IDLE_TICKS}] and not own_moves(sim, b, e0)
    sim.step([WAVE])
    for _ in range(IDLE_TICKS + 2):
        sim.step([])
        a["habit"] = a["activity"]
    assert [e.data for e in handbacks(sim, b, e0)] == [{"still": IDLE_TICKS}] * 2 and not own_moves(sim, b, e0)
    others = [e for e in sim.events if e.kind == "handback" and e.actor != b]
    assert not others and not state_violations(sim)


def test_a_go_to_keeps_its_three_hours_and_the_hand_back_says_so():
    """Steering 2026-12-02 13:39Z: the player asked it to go and stay, so a go_to runs its 18 ticks, and the
    hand-back then carries the true time it stood."""
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = at_home_worker(sim)
    sim.step([{"kind": "possess", "agent": b}])
    a = needing_work(sim, b)
    e0 = len(sim.events)
    sim.step([{"kind": "act", "action": "go_to", "place": "woods"}])
    for _ in range(DEFAULT_STEP_TICKS - 2):
        sim.step([])
        assert not handbacks(sim, b, e0) and a["override"]["do"] == "go", sim.state["tick"]
    assert a["place"] == "woods"
    sim.step([])  # the go_to's last tick
    assert a["override"] is None and not handbacks(sim, b, e0)
    sim.step([])
    (back,) = handbacks(sim, b, e0)
    assert back.data == {"still": DEFAULT_STEP_TICKS} and own_moves(sim, b, e0)[-1].data["idle"] is True


def test_bedtimes_walk_home_says_it_is_bedtimes():
    sim = hold_world()
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(x for x in standing(sim, 0) if sim.state["agents"][x]["role"] in S.WORKPLACE)
    a = sim.state["agents"][b]
    sim.step([{"kind": "possess", "agent": b}])
    while sim.state["tick"] < a["sleep_tick"] - 1:
        sim.step([{"kind": "act", "action": "go_to", "place": "woods"}] if a["place"] != "woods" and not a["route"]
                 else [WAVE] if sim.state["tick"] % 3 == 0 else [])
    assert a["place"] == "woods"
    e0 = len(sim.events)
    sim.step([WAVE])
    sim.step([])
    home = own_moves(sim, b, e0)
    assert home and home[0].data["place"] == a["home"] and home[0].data["bedtime"] is True and "idle" not in home[0].data
    others = [e for e in sim.events if e.kind == "activity" and e.actor != b]
    assert others and not any("bedtime" in e.data or "idle" in e.data for e in others)  # only the held body's


def test_a_thing_in_the_hands_is_never_eaten():
    """Steering's condition 2 (2026-11-26 10:40Z), as the engine stands: eating takes plain food only. A hungry
    body with no food and a flower in its hands eats nothing and keeps the flower; given food, it eats that."""
    sim = hold_world(5, 30, things=True)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(x for x in standing(sim, 40) if sim.state["agents"][x]["role"] in S.WORKPLACE)
    a = sim.state["agents"][b]
    sim.step([{"kind": "possess", "agent": b}])
    flower = next(r for r in sim.state["things"]["list"] if r["kind"] == "flower" and r["at"] is not None)
    walk_to(sim, flower["at"], [{"kind": "act", "action": "take", "thing": flower["id"]}])
    assert [r["id"] for r in sim.carried(b)] == [flower["id"]]
    a["inv"]["food"], a["needs"]["hunger"] = 0, 900
    e0 = len(sim.events)
    for _ in range(3):
        sim.step([WAVE])
    assert not [e for e in sim.events[e0:] if e.actor == b and e.kind == "eat"]
    assert [r["id"] for r in sim.carried(b)] == [flower["id"]]
    a["inv"]["food"] = 1
    sim.step([WAVE])
    assert [e for e in sim.events[e0:] if e.actor == b and e.kind == "eat"] and a["inv"]["food"] == 0
    assert [r["id"] for r in sim.carried(b)] == [flower["id"]] and not state_violations(sim)


@pytest.mark.parametrize("seed", [1, 2])
def test_a_held_session_keeps_every_invariant_and_replays_exactly(seed):
    """Two days of walks, acts and still hours in a holding world: the checker finds nothing, the log replays to
    the same state, and both of hold-1's fields are in it."""
    rng = random.Random(seed)
    sim = hold_world(seed, 25)
    sim.run_until(TICKS_PER_DAY // 2)
    b = standing(sim, 10)[0]
    sim.step([{"kind": "possess", "agent": b}])
    check = Checker(sim)
    anchors = [p["anchor"] for p in sim.map["places"].values()]
    quiet = 0
    for _ in range(2 * TICKS_PER_DAY):
        acts = []
        if quiet:
            quiet -= 1
        elif rng.random() < 0.06:
            quiet = rng.randint(IDLE_TICKS, 3 * IDLE_TICKS)  # a still spell: its day takes it back
        else:
            if rng.random() < 0.4:
                ax, ay = rng.choice(anchors)
                acts.append(walk(ax + rng.randint(-3, 3), ay + rng.randint(-3, 3)))
            if rng.random() < 0.4:
                acts.append({"kind": "act", "action": rng.choice(("wait", "work", "home", "socialize", "buy_food"))})
        check.before(acts)
        sim.step(acts)
        bad = check.after()
        assert not bad, bad
    sim.finish()
    own = own_moves(sim, b)
    assert sum(e.data.get("idle", False) for e in own) > 3 and any(e.data.get("bedtime") for e in own)
    assert len(handbacks(sim, b)) > 3  # hold-2: and its hand-backs replay with the rest
    events = [Event(**json.loads(e.to_json())) for e in sim.events]
    assert replay(events).state_hash() == sim.state_hash()


def test_the_live_runner_starts_a_holding_world_and_reopens_it(tmp_path):
    """--hold (asiimov.live): the stake is in run.json and in genesis, so a reopened world and a replay hold too."""
    from asiimov import live, persist
    from asiimov.events import read_jsonl
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 4, 12, hold=True)
    assert persist.config(out)["hold"] == S.HOLD and r.sim.state["stakes"]["hold"] == S.HOLD
    assert r.sim.events[0].data["population"]["stakes"]["hold"] == S.HOLD
    for _ in range(3):
        r.step()
    r.finish()
    assert replay(read_jsonl(out + "/events.jsonl")).state_hash() == r.sim.state_hash()
    again = live.LiveRunner(out, StubMind(), 4, 12)
    assert again.reopened and again.sim._hold()
    plain = live.LiveRunner(str(tmp_path / "p"), StubMind(), 4, 12)
    assert "hold" not in persist.config(str(tmp_path / "p")) and not plain.sim._hold()


@pytest.mark.usefixtures("days_from_0")
def test_a_world_without_the_stake_is_engine_46_but_for_the_version_field():
    """No player: the golden world, relabelled, is engine 46's. With a player and no stake, the sessions other
    files pin from earlier engines are the evidence (see the note above hold_world)."""
    from test_world import FIRE, GOLDEN
    s = Sim(3, 20, StubMind())
    s.run(2, FIRE)
    s.finish()
    lines = [e.to_json() for e in s.events]
    g = json.loads(lines[0])
    assert "hold" not in g["data"]["population"]["stakes"]
    g["data"]["engine"] = "46"
    lines[0] = json.dumps(g, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256("".join(l + "\n" for l in lines).encode()).hexdigest() == GOLDEN["46"]


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("label", ["hold-1", "47"])
def test_the_golden_world_under_hold_1s_label_is_hold_1s_log(monkeypatch, label):
    """hold-2 moves a world that holds, a player's line to a listener about to set off (tests/test_reach.py) and an
    answer to a player out of reach (tests/test_deal.py): the golden world (none of the three) still writes engine
    47's bytes."""
    from test_world import FIRE, GOLDEN, run
    monkeypatch.setattr(S, "ENGINE_VERSION", label)  # the label it was built under, and the number it merged as
    s = run(StubMind(), agents=20, days=2, seed=3, player=FIRE)
    assert hashlib.sha256("".join(e.to_json() + "\n" for e in s.events).encode()).hexdigest() == GOLDEN[label]
