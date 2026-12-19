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
    "absolute": ("157", "58f8ed41044788e5bfb38b550f1141d33043b3084c02dba0a1bcfe19d9d167d6",
                 "96867b63898cf270fa1b2fc8cf839faeaa26a4a5a59055382a80c57bbb588980",
                 "1d053f548349b9ef1654bb521049f4d2a18bac887bffdd4a259709f45789a080"),
    "default": ("157", "7f045988b4a993cc8a3c9aa410ee8e198079eb9c7c3942ce8ce6f84ba8690fad",
                "8ddbbcbb7df05b8e9d7c0300f1f8d0f8ea2ba12283e3bbda0013f81580f8fc39",
                "42e780360275dc25542307a465a8c7c5492a08317f85b3299cda8d81407ffa6f"),
    "core-v2": ("157", "0cde21992acf1beca1749cc791f683d19dcc9d510a82317281021660303f3d2e",
                "6df7b32be72053b8d6c99dbc304f7b3f3f625a60ad51cc4efd3b12d6a21cc007",
                "1528cd4158c5fd837ec2fbc1a2d4adb170546f067ce59bedd6c593c070b7346d"),
}


@pytest.mark.parametrize("case,seed,agents,scripted,FLOORS", [
    ("absolute", 22, 5, False, dict(stock=5, trade_due=18)),
    ("default", 22, 5, False, dict(stock=5, displaced=1)),
    ("core-v2", 2, 10, True, dict(stock=5, trade_due=5, deliver_due=6, fetch_due=4, kept=8, breach=6)),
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
