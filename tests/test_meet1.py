"""meet-1 (Steering 2026-12-08 00:03Z; results/raw/realness/c3-ripple/read.md): with the world's `meet` stake, a
villager at work in a place that isn't its home may be drawn for talk like anyone else there. The talk draw and its
rate are unchanged. A world without the stake is engine 73's, but for the engine's name."""
import pytest

from asiimov import live, persist
from asiimov import sim as S
from asiimov.invariants import Checker
from asiimov.minds import StubMind
from asiimov.replay import replay

DAYS = 2


def world(tmp_path, meet):
    run = persist.start(str(tmp_path / ("m" if meet else "p")), 7, 40, StubMind(), relay=True, meet=meet)
    sim, seen = run.sim, []
    pairs = sim._talk_pairs

    def watched():  # who was at work as the talk draw ran, and the talks it made
        work = {a["id"] for a in sim.state["agents"] if a["activity"] == "work"}
        n0 = len(sim.events)
        pairs()
        seen.extend((e.actor in work or e.data["with"] in work) for e in sim.events[n0:] if e.kind == "talk")
    sim._talk_pairs = watched
    ck, bad = Checker(sim), []
    while sim.state["tick"] < DAYS * S.TICKS_PER_DAY:
        bad += ck.step([])
    sim.finish()
    return sim, seen, bad


def test_villagers_at_work_talk_only_in_a_world_with_the_stake(tmp_path):
    on, seen_on, bad_on = world(tmp_path, True)
    off, seen_off, bad_off = world(tmp_path, False)
    assert bad_on == [] == bad_off
    assert on.events[0].data["population"]["stakes"]["meet"] == S.MEET and on._meet_work()
    assert "meet" not in off.events[0].data["population"]["stakes"] and not off._meet_work()
    assert not any(seen_off)  # as on 73: nobody at work is drawn
    assert sum(seen_on) > 0 and len(seen_on) > len(seen_off)  # workers in the room: more talks, some with a worker
    for sim in (on, off):  # the stake is read from the log
        assert replay(sim.events).state_hash() == sim.state_hash()


def test_the_launchers_flag_applies_to_a_new_world_only(tmp_path, monkeypatch, capsys):
    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    plain = str(tmp_path / "plain")
    live.LiveRunner(plain, StubMind(), 6, 12, relay=True)
    with pytest.raises(SystemExit, match="started without --meet-work"):
        live.main(["--out", plain, "--no-warm-up", "--meet-work"])
    live.main(["--out", str(tmp_path / "n"), "--no-warm-up", "--agents", "8", "--sandbox", "--meet-work"])
    assert serve.stakes["meet"] == S.MEET and "talk at work" in capsys.readouterr().err
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8", "--things", "--relay"])
    assert "meet" not in serve.stakes  # only its flag or the preset sets it
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert serve.stakes["meet"] == S.MEET  # part of the preset since 2026-12-08
