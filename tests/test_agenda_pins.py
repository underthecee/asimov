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
    "absolute": ("139", "2ea743575d7c76ec97010cb3b8a132a01ea1fa2f9b7898f53b2e9045c7d001d4",
                 "9b3f835d8cf68e74814460199d996f92a79c557555032e2d618cfe4aa3036165",
                 "287779c49c828590c5dfa3f52098ce9a4c5ac91e26cdaa395b70679aab611fce"),
    "default": ("139", "5f77e2afff6e5855e914c0b2d8b7601c6aa3e066749fcd39e62d2de4e7e5ba32",
                "8bc670e00163fcfad104424ccd6d0a61c38532b9da996f9a2939b400661a1ac0",
                "1f2f47e8959b7eb289408435932c29be77ad4ea45ac8cf524d59c8008e95c013"),
    "core-v2": ("139", "8874a1d5054c23d41461c50ae2e73cfba0d2d87be9856c15e496c6930ad099c5",
                "d9a041b6d901e9a090a1a935ccdb2892ff8b985a20c0214f878ca293eb2e41da",
                "bbcd71058c77d9ad45bb45de9e15bc0faa0a7868b41e805375aab3505090b47d"),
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
