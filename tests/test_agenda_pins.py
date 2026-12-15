"""Harvest and the first winter day, including an absolute-reach stock control."""
import hashlib
from collections import Counter
from dataclasses import replace

import pytest

from asiimov import agenda, live, persist
from asiimov.minds import StubMind
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim
from test_core_v2_unified import Script, population, script


# Module-level pins let pr_guard escalate any future change.
GOLDEN_AGENDA = {
    "absolute": ("149", "f57637094c73f8552b3a18a15ec1428726338d9b344305918f129bd002d60cd6",
                 "af84fb60bc82a39a49893ca9571e1e30012f996e0c1a16f8ff671cafb1eb5390",
                 "4f984f88475948ad5df8ca8845b7ca019c0475ebe60d81b6004d4266a49e2c7e"),
    "default": ("149", "4fea9e970709c1d650bec76f37f1e71b997400092ae1ea3d8e30453aef0a95dc",
                "56ba20639afa1a2d018966e693911adbdee12a427c5d0d90911c154b98a3f983",
                "6c370bd2ec150c15b887a22055d8e9b6af9965a91dfaff39bfb15c7325e1c100"),
    "core-v2": ("149", "1bc0f835762662e6718344b32e63e7f477f4472a2cb341cf5ba0548d4b3c0313",
                "fc3e5412ea0ca06910e97c424ce63dedf3c4a08fbc531bf58001f00333a87acb",
                "a02e35b412963d8e4dbe88c2c4ae121ea7426ffdedaecd6fb114eeac664d6b21"),
}


@pytest.mark.parametrize("case,seed,agents,scripted,FLOORS", [
    ("absolute", 22, 5, False, dict(stock=5, trade_due=18)),
    ("default", 22, 5, False, dict(stock=5, displaced=1)),
    ("core-v2", 1, 10, True, dict(stock=5, trade_due=5, deliver_due=6, fetch_due=4, kept=8, breach=6)),
])
def test_harvest_log_and_state(tmp_path, monkeypatch, case, seed, agents, scripted, FLOORS):
    if case == "absolute":
        stock = replace(agenda.KIND["winter_stock"], reach=agenda.ABSOLUTE, preempts=0)
        monkeypatch.setitem(agenda.KIND, "winter_stock", stock)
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
    if not scripted:
        # Agent 1 used to refile its interrupted supply run. Both policies finish the same trades.
        trades = [e for e in events if e.kind == "receipt" and e.data["action"] == "trade" and e.data["ok"]]
        assert Counter((e.actor, e.data["to"]) for e in trades) == {(0, 4): 6, (4, 0): 6, (1, 4): 2}
        assert counts["trade_due"] == (18 if case == "absolute" else 17)
        assert [e.actor for e in events if e.kind == "displaced" and e.data["by"] == "winter_stock"] == (
            [1] if case == "absolute" else [])
    log = (tmp_path / "events.jsonl").read_bytes()
    chain = "\n".join(e.mind["prompt_hash"] for e in events if e.mind).encode()
    assert (ENGINE_VERSION, hashlib.sha256(log).hexdigest(), hashlib.sha256(chain).hexdigest(),
            world.sim.state_hash()) == GOLDEN_AGENDA[case]


@pytest.mark.parametrize("agents,seed,expected", [(1, 9, {"DISC": 1}), (5, 22, {}), (4, 21, {})])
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
    assert displaced["ROUTINE"] == displaced["HOLD"] == displaced["BINDING"] == 0
    orders = [e for e in sim.events if e.kind == "stock"]
    assert sorted(e.actor for e in orders) == list(range(agents))
    for order in orders:
        buy, = [e for e in sim.events if e.kind == "receipt" and e.data["action"] == "buy_food"
                and e.parents[0] == order.id]
        assert buy.actor == order.actor and buy.tick // TICKS_PER_DAY == order.tick // TICKS_PER_DAY == 4
        if seed == 21:  # no farmers, empty stall. A completed attempt must not loop.
            assert not buy.data["ok"] and buy.data["why"] == "no stock"
        else:
            assert buy.data["ok"] and buy.data["stock"] == 1 and buy.data["food"] > 0
