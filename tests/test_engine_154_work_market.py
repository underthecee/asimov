"""One-unit market quotes and source access for a player working their own trade."""
import pytest

from asiimov.inhabitant import view
from asiimov.invariants import Checker, source_log_violations, source_violations
from asiimov.replay import replay
from test_goods_side import one, trees, world
from test_goods_work import world as work_world


@pytest.mark.parametrize("good, stock, price, payout", [("wood", 2, 5, 3), ("remedy", 0, 6, 2)])
def test_stall_quote_matches_the_next_sale_and_the_traders_prompt(good, stock, price, payout):
    sim = world(31)
    sim.run_until(48)
    me = one(sim, "trader")
    sim.step([{"kind": "possess", "agent": me["id"]}])
    assert me["place"] == "market"
    me["inv"][good] = 1
    sim.state["goods_stall"][good]["stock"] = stock
    sim._goods_reprice()
    v = view(sim, me["id"])
    assert v["prices"][good] == price and v["sell_prices"][good] == payout
    assert v["sell_prices"] == {g: sim._stall_pays(g) for g in v["prices"]}
    assert good in v["offer"]["sell_at_stall"]
    for seller in (me, one(sim, sim._goods()["items"][good]["maker"])):
        buy, sell = sim._economy(seller).split("Stall pays (coin each): ")
        assert f"{good} {price} coin" in buy and f"{good} {payout}" in sell
    away = next(a for a in sim.state["agents"] if a["place"] != "market")
    remote = view(sim, away["id"])
    assert remote["sell_prices"] == v["sell_prices"] and "stall" not in remote
    assert "sell_at_stall" not in remote["offer"]
    coin = me["inv"]["coin"]
    sim.step([{"kind": "act", "action": "sell_at_stall", "good": good}])
    receipt = next(e for e in reversed(sim.events) if e.kind == "receipt" and e.data["action"] == "sell_at_stall")
    assert receipt.data["ok"] and receipt.data["coin"] == me["inv"]["coin"] - coin == payout


def test_no_stall_has_no_sell_quotes():
    sim = work_world(31, 25, stall=False)
    assert "sell_prices" not in view(sim, 0)
    assert "Stall pays" not in sim._economy(one(sim, "trader"))


def woods(seed, tick, room=2):
    sim = world(seed, room=room)
    me = one(sim, "woodcutter")
    check = Checker(sim)
    actions = {48: [{"kind": "possess", "agent": me["id"]}],
               49: [{"kind": "act", "action": "go_to", "place": "woods"}]}
    for n in range(tick):
        assert check.step(actions.get(n, [])) == []
    tree, = trees(sim)
    assert me["place"] == "woods" and len(sim.working_at(tree)) == room
    return sim, check, me, tree


@pytest.mark.parametrize("seed, tick", [(31, 59), (5, 61)])
def test_own_trade_takes_the_last_side_workers_spot_and_produces(seed, tick):
    sim, check, me, tree = woods(seed, tick)
    first, last = sim.working_at(tree)
    assert sim.state["agents"][last]["role"] != me["role"]
    assert check.step([{"kind": "act", "action": "work"}]) == []
    assert sim.working_at(tree) == [first, me["id"]]
    work = view(sim, me["id"])["work"]
    assert work["source"] == tree["id"] and work["progress"] > 0
    for _ in range(10):
        assert check.step() == []
    assert me["inv"]["wood"] > 0
    assert check.step([{"kind": "act", "action": "go_to", "place": "market"}]) == []
    assert "work" not in view(sim, me["id"])
    assert not source_violations(sim) and not source_log_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_same_trade_waits_for_room_then_reports_depletion_without_stale_progress():
    sim, check, me, tree = woods(5, 61, room=1)
    worker, = sim.working_at(tree)
    assert sim.state["agents"][worker]["role"] == me["role"]
    assert check.step([{"kind": "act", "action": "work"}]) == []
    v = view(sim, me["id"])
    assert "work" not in v and v["work_waiting"] == "busy"
    for _ in range(12):
        assert check.step() == []
    assert not tree["stock"] and view(sim, me["id"])["work_waiting"] == "empty"
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_full_pack_leaves_the_side_worker_in_place():
    sim, check, me, tree = woods(7, 54)
    before = sim.working_at(tree)
    assert check.step([{"kind": "act", "action": "work"}]) == []
    assert view(sim, me["id"])["work_waiting"] == "full"
    assert sim.working_at(tree) == before


def test_work_at_offer_and_execution_agree_without_view_mutating_occupancy():
    sim, _, me, tree = woods(5, 61)
    me["at"] = tree["at"]
    tree["by"].append([0, 0])  # an expired entry is ignored by the view, pruned only by the simulation
    before = sim.state_hash()
    assert tree["id"] in view(sim, me["id"])["offer"]["work_at"]
    assert sim.state_hash() == before
    sim.step([{"kind": "act", "action": "work_at", "source": tree["id"]}])
    assert me["id"] in sim.working_at(tree) and not source_violations(sim)


@pytest.mark.parametrize("seed, expected", [(5, "empty"), (1, "full")])
def test_work_at_clears_progress_and_reports_waiting_on_empty_or_full(seed, expected):
    sim = world(seed)
    me = one(sim, "woodcutter")
    check = Checker(sim)
    for _ in range(48):
        assert check.step() == []
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    tree = trees(sim)[0]
    for _ in range(32):
        if tree["id"] in view(sim, me["id"])["offer"].get("work_at", []):
            break
        assert check.step([{"kind": "act", "action": "walk", "to": tree["at"]}]) == []
    saw_waiting = False
    for step_idx in range(40):
        assert check.step([{"kind": "act", "action": "work_at", "source": tree["id"]}] if step_idx == 0 else []) == []
        v = view(sim, me["id"])
        blocked = (expected == "empty" and not tree["stock"]) or (expected == "full" and sim._pack_full_for(me, "tree"))
        if blocked:
            assert "work" not in v and v.get("work_waiting") == expected
            saw_waiting = True
            break
    assert saw_waiting
    assert not source_violations(sim) and not source_log_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
