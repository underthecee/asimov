"""Harvest and the first winter day, before changing how running steps are displaced."""
import hashlib
from collections import Counter

import pytest

from asiimov import live, persist
from asiimov.minds import StubMind
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim
from test_core_v2_unified import Script, population, script


# Each case pins the engine, log bytes, ordered prompt hashes and final state.
@pytest.mark.parametrize("seed,agents,scripted,FLOORS,GOLDEN_AGENDA", [
    pytest.param(22, 5, False, dict(stock=5, trade_due=18),
                 ("138", "09a03d608f69f6d4cc93bcbbaa257064eebfbaf1e5c1533a109c4a1d9c82e574",
                  "9b3f835d8cf68e74814460199d996f92a79c557555032e2d618cfe4aa3036165",
                  "227b3d0df68eca887bc14d391e95a1b373571f23a30945165aa578172d3b403e"), id="default"),
    pytest.param(1, 10, True, dict(stock=5, trade_due=5, deliver_due=6, fetch_due=4, kept=8, breach=6),
                 ("138", "c7adac99955c871b011308c7696e6d2a681a82c20487d6cea3cf3bbdf343b3e9",
                  "d9a041b6d901e9a090a1a935ccdb2892ff8b985a20c0214f878ca293eb2e41da",
                  "bbcd71058c77d9ad45bb45de9e15bc0faa0a7868b41e805375aab3505090b47d"), id="core-v2"),
])
def test_harvest_log_and_state(tmp_path, monkeypatch, seed, agents, scripted, FLOORS, GOLDEN_AGENDA):
    if scripted:
        monkeypatch.setattr(persist, "generate_population", population)
        world = persist.start(str(tmp_path), seed, agents, Script(), days=6, player=script(), **live.core_v2_stakes())
    else:
        world = persist.start(str(tmp_path), seed, agents, StubMind(), days=6)
    world.advance(6 * TICKS_PER_DAY)
    world.finish()
    events = world.sim.events
    counts = Counter(e.kind for e in events)
    assert all(counts[k] >= n for k, n in FLOORS.items()), counts
    log = (tmp_path / "events.jsonl").read_bytes()
    chain = "\n".join(e.mind["prompt_hash"] for e in events if e.mind).encode()
    assert (ENGINE_VERSION, hashlib.sha256(log).hexdigest(), hashlib.sha256(chain).hexdigest(),
            world.sim.state_hash()) == GOLDEN_AGENDA


@pytest.mark.parametrize("agents,seed,expected", [(1, 9, {"DISC": 1}), (5, 22, {"ROUTINE": 1})])
def test_stock_displaces_running_steps(monkeypatch, agents, seed, expected):
    stock = Sim._stock_for_winter
    displaced = Counter()

    def witness(sim, a):
        old = a["override"]
        discretionary = sim._discretionary_override(a)
        stock(sim, a)
        if old is None or a["override"] is old:
            return
        assert "stock" in a["override"]
        if discretionary:
            displaced["DISC"] += 1
        elif "talk" in old:
            displaced["HOLD"] += 1
        elif old["do"] == "trade" or (old["do"] == "shop" and "good" in old):
            displaced["ROUTINE"] += 1
        else:
            displaced["BINDING"] += 1

    monkeypatch.setattr(Sim, "_stock_for_winter", witness)
    sim = Sim(seed, agents, StubMind())
    sim.run(6)
    sim.finish()
    assert displaced == expected
