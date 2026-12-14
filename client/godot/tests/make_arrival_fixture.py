"""Write the welcome an inhabitant gets, from the engine itself, for test_arrival_backlog.gd.

    python client/godot/tests/make_arrival_fixture.py client/godot/tests/fixtures/arrival-welcome.json

A paused world of 8 stub villagers stepped to tick 60, as asiimov.live's welcome for villager 0 (at the plaza with
three others awake): the welcome only. The test sends the backlog chunks itself, late and in pieces, as a paused
world's would arrive. Run from the repo root.
"""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
from asiimov import inhabitant, live  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.sim import Sim  # noqa: E402


def main():
    sim = Sim(1, 8, StubMind())
    while sim.state["tick"] < 60:
        sim.step([])
    act = live.LiveRunner.verbs(SimpleNamespace(sim=sim))["act"]  # (LiveRunner.verbs reads only its sim)
    w = live.msg("welcome", scope="inhabitant", view_tick=sim.state["tick"], paused=True, tps=1.0, verbs={"act": act},
                 world=inhabitant.welcome_world(sim, 0), talk={}, view=inhabitant.view(sim, 0))
    with open(sys.argv[1], "w") as f:
        json.dump(w, f, sort_keys=True, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
