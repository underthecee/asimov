"""stride-1: a held body walks by the real clock (joon 2026-12-10 16:23Z, "rubber banding still existed in day two").

time-1a bounds a walk by sim-time: WALK tiles a tick. At a play world's pace (0.1 ticks a second) that is 4 tiles a
real second plus one tick's reserve, and nothing while a tick computes, where the client draws the body at 7. A walk
longer than the reserve lasts outran the engine, and when the key was let go the body was drawn back to the engine's
tile (results/raw/living/play-joon-1: 134 of 1184 walks cut short on day 2, ending up to 18 tiles behind).

Behind the hold stake's key `stride` (tiles a real second; --hold-stride, in --sandbox at sim.STRIDE): the live runner
stamps each walk with `w`, its clock in milliseconds, recorded on the act; a walk that carries it earns `stride` tiles
a real second, keeps at most one second's walking while it stands, and is clamped toward its tile. A walk with no `w`
keeps time-1a's bound, and a world without the key is engine 97 but for the name (tests/test_world.py).
Steering 2026-12-10 16:28Z (plan/stride-1-steering.md)."""
import json
import os

import pytest

from asiimov import inhabitant, live, persist, sim as S
from asiimov.events import read_jsonl
from asiimov.invariants import Checker, state_violations, stride_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import STRIDE, SUB, TICKS_PER_DAY, Sim
from asiimov.worldmap import WALK, bounds, distance
from test_inhabitant import intent
from test_time import at, far_corner
from test_walk import moved, walk

N = 8  # a test world's stride, tiles a real second


def world(stride=N, seed=4, n=120):
    """A world at midday whose hold holds `stride` (0: no key), an awake body possessed. Returns (sim, body id)."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "hold": {"on": 1, **({"stride": stride} if stride else {})}}
    sim = Sim(seed, n, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 30)
    sim.step([{"kind": "possess", "agent": b["id"]}])
    return sim, b["id"]


def at_w(act, w, f=0):
    return {**at(act, f), "w": w}


def screen_walk(sim, b, seconds, tiles_s=7.0, send_s=0.15, tps=0.1, stamp=True, t0=5_000_000):
    """The body walked as the clean view walks it: drawn at `tiles_s` up and down the map's long side, its tile sent
    every `send_s`, in a world at `tps` ticks a second. Returns the most tiles the engine's tile was behind the
    tile sent, over the walk."""
    a = sim.state["agents"][b]
    x0, y0, x1, y1 = bounds(sim.map)
    x, y = sim.tile(a)
    pos, d, t, acts, tick0, behind = float(y), 1, 0.0, [], sim.state["tick"], 0
    while t < seconds:
        t += send_s
        pos += d * tiles_s * send_s
        if not y0 + 1 < pos < y1 - 1:
            d, pos = -d, min(max(pos, y0 + 1), y1 - 1)
        while sim.state["tick"] < tick0 + int(t * tps):
            sim.step(acts)
            acts = []
        f = int((t * tps) % 1 * SUB)
        act = at(walk(x, round(pos)), f)
        acts.append({**act, "w": t0 + int(t * 1000)} if stamp else act)
        sim.take(acts[-1])
        behind = max(behind, distance(sim.tile(a), [x, round(pos)]))
    sim.step(acts)
    assert not state_violations(sim)
    return behind


def test_a_long_walk_at_the_clients_speed_is_followed_tile_for_tile_and_without_the_stamp_it_is_not():
    sim, b = world(STRIDE)
    assert screen_walk(sim, b, 60) == 0  # a minute of walking at 7 tiles a second: the engine is never behind
    assert screen_walk(sim, b, 60, tiles_s=float(STRIDE)) <= 1  # and at the client's own cap
    old, ob = world(STRIDE)
    assert screen_walk(old, ob, 60, stamp=False) > 10  # time-1a's bound: 4 tiles a second and a tick's reserve


def test_a_stamped_walk_earns_stride_tiles_a_real_second_and_keeps_one_seconds_walking():
    sim, b = world()
    a = sim.state["agents"][b]
    frm = sim.tile(a)
    far = far_corner(sim, frm)
    assert distance(frm, far) > 4 * N
    gone = lambda: distance(frm, sim.tile(a))
    sim.take(at_w(walk(*far), 1000))  # it stood until now: a second's walking kept, and no more
    assert gone() == N and sim.state["player"]["stride"] == [1000, 0]
    sim.take(at_w(walk(*far), 1000))  # the same instant
    assert gone() == N and moved(sim, b)[-1].data["from"] == moved(sim, b)[-1].data["pos"]
    sim.take(at_w(walk(*far), 1000 + 1000 // N - 1))  # a millisecond short of a tile's time
    assert gone() == N
    sim.take(at_w(walk(*far), 1000 + 1000 // N))
    assert gone() == N + 1
    sim.take(at_w(walk(*far), 1000 + 3000 // N + 7))  # two tiles' time and a bit; the bit is kept
    assert gone() == N + 3 and sim.state["player"]["stride"] == [1000 + 3000 // N + 7, 7 * N]
    sim.take(at_w(walk(*far), 900))  # a clock that went back earns nothing, and the count starts from it
    assert gone() == N + 3 and sim.state["player"]["stride"][0] == 900
    sim.take(at_w(walk(*far), 900 + 60_000))  # a minute standing keeps one second's walking
    assert gone() == 2 * N + 3
    assert not state_violations(sim) and stride_violations(sim.events) == []


def test_the_tick_and_its_time_dont_bound_a_stamped_walk():
    """Late in a tick that computes for seconds every walk is stamped f 599: sim-time stands still, the body walks on."""
    sim, b = world()
    a = sim.state["agents"][b]
    frm = sim.tile(a)
    far = far_corner(sim, frm)
    acts = [at_w(walk(*far), 1000 * k, SUB - 1) for k in range(1, 8)]
    for act in acts:
        sim.take(act)
    assert distance(frm, sim.tile(a)) == 7 * N > WALK  # more than a tick's walking inside one tick
    sim.step(acts)
    assert not state_violations(sim)


def test_a_walk_without_w_in_a_stride_world_is_time_1as():
    a, ab = world(N)
    b, bb = world(0)
    far = far_corner(a, a.tile(a.state["agents"][ab]))
    for s in (a, b):
        for _ in range(3):
            s.step([walk(*far), at(walk(*far), 300), at(walk(*far), SUB - 1)])
    strip = lambda s: [(e.kind, e.actor, e.data) for e in s.events[1:]]
    assert ab == bb and strip(a) == strip(b) and "stride" not in a.state["player"]
    assert moved(a, ab)[0].data["pos"] != moved(a, ab)[0].data["from"]


def test_w_is_a_walks_and_a_whole_number_and_means_nothing_without_the_key():
    sim, b = world()
    far = far_corner(sim, sim.tile(sim.state["agents"][b]))
    for bad in ({"kind": "act", "action": "rest", "w": 5}, at_w(walk(*far), -1), at_w(walk(*far), 1.5),
                at_w(walk(*far), True)):
        with pytest.raises(ValueError, match="w is a walk's real time"):
            sim.step([bad])
    off, ob = world(0)
    a = off.state["agents"][ob]
    frm = off.tile(a)
    off.take(at_w(walk(*far_corner(off, frm)), 10))
    off.take(at_w(walk(*far_corner(off, frm)), 10 ** 9))  # no key: time-1a's bound, whatever the stamp says
    assert distance(frm, off.tile(a)) == WALK
    assert any("without stride" in v for v in stride_violations(off.events))  # and the log's check names the stamp


# ------------------------------------------------------------------ the runner's stamp, the log and its replay
def runner_with_body(out, stride=N, seed=6, agents=12):
    r = live.LiveRunner(out, StubMind(), seed, agents, hold=True, stride=stride)
    while r.sim.state["tick"] < TICKS_PER_DAY // 2:
        r.step()
    b = next(a["id"] for a in r.sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > r.sim.state["tick"] + 40)
    assert r.inhabit(b, "c1") is None
    r.step()
    return r, b


def send(r, iid, args, f=0, w=None):
    return r.submit(intent(iid, "act", args, r.sim.state["tick"]), client="c1", scope="inhabitant", f=f, w=w)


def test_the_runner_stamps_a_walk_with_its_clock_only_in_a_stride_world_and_no_client_can(tmp_path):
    r, b = runner_with_body(str(tmp_path / "on"))
    t = r.sim.state["tick"]
    assert send(r, "w0", {"action": "walk", "to": [0, 0]}, 5, 1234) is None
    assert send(r, "a0", {"action": "rest"}, 9, 1300) is None  # not a walk: no stamp
    assert send(r, "w1", {"action": "walk", "to": [0, 1]}, 9) is None  # a caller with no clock: no stamp
    assert [a.get("w") for a in r.run.player[t]] == [1234, None, None]
    assert r.submit(intent("x", "act", {"action": "walk", "to": [0, 4], "w": 3}, t), "c1", "inhabitant")["reason"] == "bad_args"
    n = len(r.sim.events)
    r.take_due()
    assert r.sim.events[n].data == {"action": "walk", "to": [0, 0], "f": 5, "w": 1234}  # the log records it
    side = [json.loads(l) for l in open(tmp_path / "on" / "runner.jsonl")]
    assert next(x for x in side if x["kind"] == "received" and x["id"] == "w0")["act"]["w"] == 1234  # durable with it
    off, _ = runner_with_body(str(tmp_path / "off"), stride=0)
    assert send(off, "w0", {"action": "walk", "to": [0, 0]}, 5, 1234) is None
    assert "w" not in off.run.player[off.sim.state["tick"]][0]


def test_a_walk_sent_while_a_tick_runs_carries_its_real_time_too(tmp_path):
    r, b = runner_with_body(str(tmp_path / "w"))
    a, t, got = r.sim.state["agents"][b], r.sim.state["tick"], []
    frm = r.sim.tile(a)
    far = far_corner(r.sim, frm)
    for k in range(3):  # a tick that computes for three seconds: sim-time stands at its last second, the body walks
        r.queue_late(intent(f"w{k}", "act", {"action": "walk", "to": far}, t), "c1", "inhabitant",
                     lambda ack, evs, view: got.append((ack, evs, view)), 33, 50_000 + 1000 * k)
    r.step()
    acts = [r.sim.events[ack["event"]] for ack, _, _ in got]
    assert [e.data for e in acts] == [{"action": "walk", "to": far, "f": SUB - 1, "w": 50_000 + 1000 * k, "late": True}
                                      for k in range(3)]
    assert distance(frm, r.sim.tile(a)) == min(3 * N, distance(frm, far)) and got[-1][2]["pos"] == r.sim.tile(a)


def live_walks(out, seconds=40):
    """A stride world's live session: the body walked up and down at 7 tiles a second, a tile every 150 ms, each
    taken as it arrives, in a world at 0.1 ticks a second; a line said on the way. Returns the runner."""
    r, b = runner_with_body(out, stride=STRIDE)
    a = r.sim.state["agents"][b]
    x0, y0, x1, y1 = bounds(r.sim.map)
    x, y = r.sim.tile(a)
    pos, d, t, tick0, k = float(y), 1, 0.0, r.sim.state["tick"], 0
    while t < seconds:
        t, k = t + 0.15, k + 1
        pos += d * 7.0 * 0.15
        if not y0 + 1 < pos < y1 - 1:
            d, pos = -d, min(max(pos, y0 + 1), y1 - 1)
        while r.sim.state["tick"] < tick0 + int(t * 0.1):
            r.step()
        assert send(r, f"w{k}", {"action": "walk", "to": [x, round(pos)]}, int(t * 0.1 % 1 * SUB), 7_000 + int(t * 1000)) is None
        (iid, ack, evs, view), = r.take_due()
        assert view["pos"] == [x, round(pos)], (k, view["pos"], pos)  # the engine's tile is the screen's, every time
    r.leave("c1")
    r.step()
    assert not state_violations(r.sim) and stride_violations(r.sim.events) == []
    r.finish()
    return r


def test_a_stride_worlds_live_session_replays_from_its_saved_log_and_resumes(tmp_path):
    out = str(tmp_path / "w")
    r = live_walks(out)
    log = read_jsonl(os.path.join(out, "events.jsonl"))  # L61: from the file, not the events in memory
    assert sum(e.kind == "moved" for e in log) > 200 and all("w" in e.data for e in log if e.kind == "act" and e.data["action"] == "walk")
    assert log[0].data["population"]["stakes"]["hold"] == {"on": 1, "stride": STRIDE}
    again = replay(log)
    assert again.state_hash() == r.sim.state_hash() and [e.to_json() for e in again.events] == [e.to_json() for e in log]
    assert stride_violations(log) == []
    back = live.LiveRunner(out, StubMind())  # reopened: the stake is the world's, and the clock is the log's
    assert back.sim.state_hash() == r.sim.state_hash() and back.sim._stride() == STRIDE


def test_the_checker_catches_a_walk_that_outran_its_real_time(tmp_path):
    sim, b = world()
    a = sim.state["agents"][b]
    far = far_corner(sim, sim.tile(a))
    check = Checker(sim)
    assert check.step([at_w(walk(*far), 1000), at_w(walk(*far), 1500)]) == [] and stride_violations(sim.events) == []
    n = len(sim.events)
    check.before()
    sim.take(at_w(walk(*far), 2000))  # a walk a live world took between two steps
    act = sim.events[n]
    assert act.kind == "act" and sim.events[n + 1].data["pos"] != sim.events[n + 1].data["from"]
    act.data["w"] = 1600  # forged: the half second's walk on a tenth of a second
    bad = stride_violations(sim.events, n)
    assert len(bad) == 1 and "tiles of real time" in bad[0]
    sim.step([at_w(walk(*far), 2000)])
    assert any("tiles of real time" in v for v in check.after())  # the Checker reads on from where it had read to
    act.data["w"] = 2000
    mv = sim.events[act.id + 1]
    mv.data["pos"] = far  # or the body put farther than the stamp allows
    assert any("tiles of real time" in v for v in stride_violations(sim.events, n))


# ------------------------------------------------------------------ the stake, the flag and the hello
def test_the_stake_is_the_holds_recorded_in_genesis_and_said_at_the_hello(tmp_path):
    r, b = runner_with_body(str(tmp_path / "w"), stride=STRIDE)
    assert r.sim.events[0].data["population"]["stakes"]["hold"] == {"on": 1, "stride": STRIDE}
    assert persist.config(str(tmp_path / "w"))["hold"] == {"on": 1, "stride": STRIDE}
    assert inhabitant.welcome_world(r.sim, b)["stride"] == STRIDE
    off, ob = runner_with_body(str(tmp_path / "off"), stride=0)
    assert "stride" not in inhabitant.welcome_world(off.sim, ob)
    with pytest.raises(ValueError, match="stride is a part of the hold stake"):
        persist.start(str(tmp_path / "x"), 1, 12, StubMind(), stride=5)
    with pytest.raises(ValueError, match="whole number of tiles"):
        persist.start(str(tmp_path / "y"), 1, 12, StubMind(), hold=True, stride=-1)


def test_sandbox_sets_the_stride_at_the_clients_own_cap():
    assert live.SANDBOX["hold"] and live.SANDBOX["hold_stride"] == STRIDE == 12
    gd = open(os.path.join(os.path.dirname(__file__), "..", "client", "godot", "scripts", "walk_keys.gd")).read()
    assert "const MAX_TILES_S := 12.0" in gd  # no client path draws the body faster than the engine follows
