"""Engine 157 (E2B): P1-4 no auto-sell for the held body, and `sell_food`; F8a the season line; the trader's line under
the key `market`; `give_chest` under the key `civic`.

P1-4 (plan 02 F24): the farmer's rule sold a held farmer's surplus as it worked. Now it sells nothing of a body a player
holds (sim_economy.HELD_NO_AUTOSELL), and the player sells food at the market with `sell_food` (its `count`, or the
surplus over what the rule keeps): a `sell` citing the act and the price in force, so every ledger reads it as any
sale, then the act's receipt. F8a (plan 05 §3.2; sim_economy.SEASON_LINE): a year world's `_economy` says the day of
the year, the days to the harvest and the winter, and the villager's share of the winter's meals. The keys `market`
and `civic` are E2A's: this lane reads their stakes from state, so these tests set them there.
"""
import dataclasses

import pytest

from asiimov import persist, sim_economy as SE
from asiimov.inhabitant import view
from asiimov.invariants import Checker, goods_violations, held_sell_violations, state_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import Sim
from asiimov.sim_base import TICKS_PER_DAY
from asiimov.world import core_v2_stakes

SEED, AGENTS, BODY = 4, 12, 3  # Volenne Deelri, a farmer, at the field at 08:00


def _held(path, body=BODY):
    run = persist.start(str(path), SEED, AGENTS, StubMind(), "id", days=3, **core_v2_stakes(living_who=3))
    sim, check = run.sim, Checker(run.sim)
    for _ in range(48):
        assert check.step() == []
    assert check.step([{"kind": "possess", "agent": body}]) == []
    return run, sim, check, sim.state["agents"][body]


def _to(sim, check, me, place, checked=True):
    for _ in range(60):
        if me["place"] == place and me["route"] is None:
            return
        acts = [{"kind": "act", "action": "go_to", "place": place}] if me["route"] is None else []
        bad = check.step(acts) if checked else (sim.step(acts), [])[1]
        assert bad == []
    raise AssertionError(f"never reached {place}")


def _plot_work(sim, check, me, ticks=40, checked=True):
    plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
    while plot["id"] not in view(sim, me["id"])["offer"].get("work_at", []):
        acts = [{"kind": "act", "action": "walk", "to": plot["at"]}] if me["route"] is None else []
        assert (check.step(acts) if checked else (sim.step(acts), [])[1]) == []
    n0 = len(sim.events)
    acts = [{"kind": "act", "action": "work_at", "source": plot["id"]}]
    assert (check.step(acts) if checked else (sim.step(acts), [])[1]) == []
    for _ in range(ticks):
        assert (check.step() if checked else (sim.step(), [])[1]) == []
    return n0


# ---- P1-4: the rule sells nothing of a held body; the player sells with sell_food

def test_the_rule_sells_no_food_of_a_held_farmer(tmp_path):
    run, sim, check, me = _held(tmp_path)
    n0 = _plot_work(sim, check, me)
    made = [e for e in sim.events[n0:] if e.kind == "produce" and e.actor == me["id"]]
    assert made and me["inv"]["food"] > sim._food_keep(me)
    assert not [e for e in sim.events[n0:] if e.kind == "sell" and e.actor == me["id"]]


def test_seam_off_the_rule_sells_the_held_farmers_surplus_as_in_156(tmp_path, monkeypatch):
    monkeypatch.setattr(SE, "HELD_NO_AUTOSELL", False)
    run, sim, check, me = _held(tmp_path)
    n0 = _plot_work(sim, check, me)
    sold = [e for e in sim.events[n0:] if e.kind == "sell" and e.actor == me["id"]]
    assert sold and all(sim.events[e.parents[0]].kind != "act" for e in sold)
    assert me["inv"]["food"] <= sim._food_keep(me) + 4


def test_sell_food_at_the_market(tmp_path):
    run, sim, check, me = _held(tmp_path)
    _plot_work(sim, check, me)
    assert "sell_food" not in view(sim, me["id"])["offer"]  # at the field
    assert "food_sell" not in view(sim, me["id"])
    _to(sim, check, me, "market")
    keep, food = sim._food_keep(me), me["inv"]["food"]
    assert food > keep and view(sim, me["id"])["offer"]["sell_food"] == [food - keep]  # "Sell N surplus food?"
    price, coin, stall = sim._sell_price(), me["inv"]["coin"], sim.state["market_food"]
    # Wave D G4: the numbers the sale needs, the held body's at the market only (never another villager's there)
    assert view(sim, me["id"])["food_sell"] == {"keep": keep, "surplus": food - keep, "price": price}
    assert not [w["id"] for w in sim.state["agents"] if w["id"] != me["id"] and w["place"] == "market"
                and "food_sell" in view(sim, w["id"])]
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "sell_food"}]) == []  # no count: the surplus over the keep (the
    # Checker's MealLedger reads the sale's coin from its `sell`, as blueprint §2.5 says, never from the receipt)
    act, = [e for e in sim.events[n0:] if e.kind == "act" and e.origin == "player"]
    sale, = [e for e in sim.events[n0:] if e.kind == "sell"]
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "sell_food"]
    n = food - keep
    assert sale.actor == me["id"] and sale.data == {"food": n} and sale.parents[0] == act.id
    assert len(sale.parents) <= 2  # the act, and the price step in force where the price is off its base
    assert r.data == {"action": "sell_food", "ok": True, "why": "sold food", "food": n, "coin": n * price}
    assert r.parents == [act.id]
    assert me["inv"]["coin"] >= coin + n * price - sim._price() and sim.state["market_food"] >= stall + n - 1
    assert any(f"sold {n} food at the market for {n * price} coin" in x for x in me["recent"])
    assert "sell_food" not in view(sim, me["id"])["offer"]  # what is left is the keep
    for _ in range(3):
        assert check.step() == []
    assert not goods_violations(sim) and not state_violations(sim) and held_sell_violations(sim.events) == []
    forged = [dataclasses.replace(e, parents=e.parents[1:]) if e.id == sale.id else e for e in sim.events]
    assert any(f"event {sale.id}: the rule sold food from a body a player held" in v  # lane I: the log alone says it
               for v in held_sell_violations(forged))
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


@pytest.mark.parametrize("act, why", [
    ({"kind": "act", "action": "sell_food", "count": 99}, "not that much"),
])
def test_sell_food_refusals(tmp_path, act, why):
    run, sim, check, me = _held(tmp_path)
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "sell_food", "count": 1}]) == []  # at the field
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "sell_food"]
    assert (r.data["ok"], r.data["why"]) == (False, "not at market")
    _to(sim, check, me, "market")
    n0 = len(sim.events)
    assert check.step([act]) == []
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "sell_food"]
    assert (r.data["ok"], r.data["why"]) == (False, why) and r.data["food"] == me["inv"]["food"]
    me["inv"]["food"] = 0  # a body that has eaten all it held (set for the check)
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "sell_food"}])
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "sell_food"]
    assert (r.data["ok"], r.data["why"]) == (False, "nothing to sell")


@pytest.mark.parametrize("act", [
    {"kind": "act", "action": "sell_food", "count": 0},
    {"kind": "act", "action": "rest", "count": 1},
    {"kind": "act", "action": "sell_food", "count": "2"},
    {"kind": "act", "action": "give_chest", "what": "wood"},
    {"kind": "act", "action": "sell_food", "what": "coin"},
])
def test_count_and_what_are_checked_where_the_act_lands(tmp_path, act):
    run, sim, check, me = _held(tmp_path)
    with pytest.raises(ValueError):
        sim._player(dict(act))


# ---- F8a: the season line

def _season(sim, a, day):
    sim.state["tick"] = day * TICKS_PER_DAY + 48  # read at 08:00 of that day of the default 7-day year
    return sim._season_said(a)


def test_the_season_line_through_the_year():
    sim = Sim(1, 25, StubMind())
    a = next(x for x in sim.state["agents"] if x["role"] == "farmer")
    kid = next(x for x in sim.state["agents"] if x["role"] in ("child", "elder"))
    share = 3 * sim._stock_share(a)
    assert sim._year()["yields"] == [4, 4, 4, 4, 5, 0, 0]
    assert _season(sim, a, 0) == (" Season: day 1 of 7 in the year; the harvest is in 4 days, then 2 days of winter"
                                  f" (fields yield nothing); your share of the household's winter meals is {2 * share}.")
    assert _season(sim, a, 3).startswith(" Season: day 4 of 7 in the year; the harvest is tomorrow, then 2 days")
    assert _season(sim, a, 4).startswith(" Season: day 5 of 7 in the year; the harvest is today, then 2 days")
    assert _season(sim, a, 5) == (" Season: day 6 of 7 in the year; winter: the fields yield nothing today and for 1"
                                  " more day; your share of the household's meals for the rest of the winter is"
                                  f" {2 * share}.")
    assert _season(sim, a, 6) == (" Season: day 7 of 7 in the year; winter: the fields yield nothing today; your share"
                                  f" of the household's meals for the rest of the winter is {share}.")
    assert _season(sim, a, 7) == _season(sim, a, 0).replace("day 1 of 7", "day 1 of 7")  # the year comes round
    assert _season(sim, kid, 0).endswith("(fields yield nothing).")  # no share of its own to lay in
    sim.state["tick"] = 48
    assert sim._economy(a).endswith(_season(sim, a, 0))


def test_the_season_line_seam_off_and_without_a_year(monkeypatch):
    sim = Sim(1, 25, StubMind())
    a = next(x for x in sim.state["agents"] if x["role"] == "farmer")
    with_line, line = sim._economy(a), sim._season_said(a)
    monkeypatch.setattr(SE, "SEASON_LINE", False)
    assert sim._season_said(a) == "" and line and with_line == sim._economy(a) + line
    monkeypatch.setattr(SE, "SEASON_LINE", True)
    del sim.state["stakes"]["year"]
    assert sim._season_said(a) == ""


def test_the_situation_gives_the_season_line_its_room():
    """F5's precedent: the room 'Here:' is cut to grows by the line's length, so nothing else is squeezed out."""
    sim = Sim(1, 25, StubMind())
    for _ in range(48):
        sim.step()
    a = next(x for x in sim.state["agents"] if x["role"] == "farmer" and not x["asleep"])
    assert sim._season_said(a) and sim._season_said(a) in sim._economy(a)


# ---- the trader's line under the key `market`; the village chest under `civic`

def test_the_trader_line_under_market_says_commission_not_a_wage():
    sim = Sim(1, 25, StubMind())
    t = next(x for x in sim.state["agents"] if x["role"] == "trader")
    assert "Working at the market pays 6 coin" in sim._economy(t)
    sim.state["stakes"]["market"] = {"commission": 2}  # E2A's genesis records it; set here for the line alone
    line = sim._economy(t)
    assert line.startswith("At the market you get 2 coin for each meal sold while you are at work there; there is no"
                           " wage.") and "pays 6 coin" not in line


def _civic(sim, store=True):
    """The key `civic` as E2A's genesis records it (blueprint §2.1 K1), and its store, set in state for this lane. The
    watch is off: E2A's watch pay takes a guard's wage out of the chest in the very tick of a gift, so the chest after it
    would be the gift less the watch's pay (test_civic holds the watch)."""
    sim.state["stakes"]["civic"] = {"float": 60, "granary": {"days": 1, "kin": 1, "alms": 1}, "watch": 0,
                                    "endow": 400, "gift": 1}
    sim.state["chest"] = sim.state.get("chest", 0) + 400
    if store:
        sim.state["store"] = {"food": 0}


def test_give_chest_at_the_plaza(tmp_path):
    run, sim, check, me = _held(tmp_path)
    _civic(sim)
    sim.step()
    assert "give_chest" not in view(sim, me["id"])["offer"]  # at the field
    _to(sim, check, me, "plaza", checked=False)
    assert view(sim, me["id"])["offer"]["give_chest"] == []
    chest, coin = sim.state["chest"], me["inv"]["coin"]
    near = [w for w in sim.state["agents"] if w["id"] != me["id"] and not w["asleep"] and sim._near(me, w)]
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "give_chest", "count": 2}])
    act, = [e for e in sim.events[n0:] if e.kind == "act" and e.origin == "player"]
    gift, = [e for e in sim.events[n0:] if e.kind == "chest_gift"]
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "give_chest"]
    assert (gift.origin, gift.actor, gift.parents) == ("rule", me["id"], [act.id])
    assert gift.data == {"coin": 2, "chest": chest + 2} and sim.state["chest"] == chest + 2  # the chest after the gift
    assert r.data == {"action": "give_chest", "ok": True, "why": "gave to the village", "what": "coin", "count": 2}
    assert r.parents == [act.id, gift.id] and me["inv"]["coin"] <= coin - 2 + sim._price()
    assert any("gave 2 coin to the village chest" in x for x in me["recent"])
    if sim._relay() is not None:
        for w in near:
            assert any(c["k"] == "gave_chest" and c["origin"] == gift.id for c in w.get("claims", []))
    n0 = len(sim.events)
    store = sim.state["store"]["food"]
    sim.step([{"kind": "act", "action": "give_chest", "what": "food"}])
    gift, = [e for e in sim.events[n0:] if e.kind == "chest_gift"]
    assert gift.data == {"food": 1, "store": store + 1} and gift.parents[0] < gift.id
    assert any("gave 1 food to the village store" in x for x in me["recent"])


def test_give_chest_refusals(tmp_path):
    run, sim, check, me = _held(tmp_path)

    def why(act):
        n0 = len(sim.events)
        sim.step([act])
        r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "give_chest"]
        assert not r.data["ok"] and not [e for e in sim.events[n0:] if e.kind == "chest_gift"]
        return r.data["why"]

    assert why({"kind": "act", "action": "give_chest"}) == "not offered"  # no key `civic`
    _civic(sim, store=False)
    assert why({"kind": "act", "action": "give_chest"}) == "not at plaza"
    _to(sim, check, me, "plaza", checked=False)
    assert why({"kind": "act", "action": "give_chest", "what": "food"}) == "not offered"  # no store
    assert why({"kind": "act", "action": "give_chest", "count": 999}) == "no coin to give"
