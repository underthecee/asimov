"""economy-1 on the client (Lane 7 slice A): what client/godot/tests/fixtures/economy-1.json pins for the Godot tests.

A real --goods world with its goods stall, built in-process with stub minds (no model is called): the welcome's goods
table, the body's own views at the market and away from it (sick with a remedy in hand, and short of a trade input),
and what the stall pays (goods.stall_pays) over each good, price and stock, so goods_table.gd's stall_pays is checked
against the engine's arithmetic and not a copy of it. Regenerate after an engine change with

    python tests/test_economy_client_fixture.py --write
"""
import json
import pathlib
import sys

from asiimov import goods as G
from asiimov import inhabitant
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY
from test_goods_stall import ITEMS, world

FIXTURE = pathlib.Path(__file__).resolve().parent.parent / "client/godot/tests/fixtures/economy-1.json"
SEED, AGENTS = 1, 30
NOON = TICKS_PER_DAY + TICKS_PER_DAY // 2 + 6
# The view keys a goods screen reads; the rest of a view (who is here, the map) is pinned by other tests.
VIEW_KEYS = ("tick", "place", "food", "coin", "goods", "need", "sick", "half_pace", "prices", "stall")
OFFER_KEYS = ("buy_good", "take_remedy", "buy_at_stall", "sell_at_stall")


def _trim(v: dict) -> dict:
    out = {k: v[k] for k in VIEW_KEYS if k in v}
    out["offer"] = {k: v["offer"][k] for k in OFFER_KEYS if k in v["offer"]}
    return out


def build():
    """(the fixture, the sim, the body's id, the events to check for sight)."""
    sim = world(SEED, AGENTS, True)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "crafter" and not a["asleep"] and a["override"] is None)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": "market", "event": 0, "left": 400}
    for _ in range(40):
        if me["place"] == "market" and me["route"] is None:
            break
        sim.step()
    assert me["place"] == "market", f"{me['name']} never reached the market"
    # a stall run down on tools, so the next tick's end prices them up (a `good_price` event)
    sim.state["goods_stall"]["tools"]["stock"] = 0
    n0 = len(sim.events)
    sim.step()
    shifts = [e for e in sim.events[n0:] if e.kind == "good_price"]
    assert shifts, "no price moved"
    aid, tick = me["id"], sim.state["tick"]

    me["inv"].update(wood=2, tools=0, remedy=1, coin=9)
    market = inhabitant.view(sim, aid)
    sk = sim.state["sick"]  # the body sick for two days, with its remedy in hand: take_remedy is offered
    sk["ill"][str(aid)], sk["src"][str(aid)] = tick + 2 * TICKS_PER_DAY, n0
    sick = inhabitant.view(sim, aid)
    del sk["ill"][str(aid)], sk["src"][str(aid)]
    me["inv"].update(wood=0)  # short of wood for today: half pace, the farmer sells it
    me["place"] = "plaza"
    away = inhabitant.view(sim, aid)
    me["place"] = "market"
    assert "stall" in market and "stall" not in away and "prices" in away and away["need"] == ["wood"]
    assert "take_remedy" in sick["offer"] and sick["sick"] == 2

    w = inhabitant.welcome_world(sim, aid)
    welcome = {"world": {"goods": w["goods"], "me": w["me"], "people": w["people"]},
               "verbs": {"act": {"good": sorted(sim.state["goods_stall"])}}}
    roles = [a["role"] for a in sim.state["agents"]]
    pays = []
    for g, row in ITEMS.items():
        cap, day = G.stall_cap(sim._goods(), roles, g)
        for price in range(row["price"], row["price"] + G.STALL_STEPS + 1):
            for stock in sorted({0, 1, day // 2, max(0, day - 1), day, cap - 1}):
                pays.append({"good": g, "price": price, "stock": stock, "day": day, "cap": cap,
                             "pays": G.stall_pays(row, price, stock, day)})
    fixture = {"engine": ENGINE_VERSION, "seed": SEED, "agents": AGENTS, "welcome": welcome,
               "views": {"market": _trim(market), "sick": _trim(sick), "away": _trim(away)},
               "price_shift": {k: shifts[0].data[k] for k in ("good", "price", "was")}, "stall_pays": pays}
    others = [e for e in sim.events if e.kind == "receipt" and e.data.get("action") == "stall_buy" and e.actor != aid]
    return fixture, sim, aid, shifts + others


def test_the_fixture_is_the_engines_own():
    fixture, _, _, _ = build()
    again, _, _, _ = build()
    assert fixture == again, "two builds of the same world differ"
    assert json.loads(FIXTURE.read_text()) == fixture, \
        f"{FIXTURE.name} is stale: python tests/test_economy_client_fixture.py --write"


def test_each_stall_pays_case_is_the_sims():
    fixture, sim, _, _ = build()
    for c in fixture["stall_pays"]:
        st = sim.state["goods_stall"][c["good"]]
        st["price"], st["stock"] = c["price"], c["stock"]
        assert sim._stall_pays(c["good"]) == c["pays"], c
        assert sim._stall_cap(c["good"]) == (c["cap"], c["day"])


def test_a_price_and_anothers_stall_buy_are_never_witnessed():
    _, sim, aid, evs = build()
    assert any(e.kind == "good_price" for e in evs) and any(e.kind == "receipt" for e in evs)
    here = set(range(len(sim.state["agents"])))  # even with everyone in sight
    for e in evs:
        d = json.loads(e.to_json())
        assert not inhabitant.witnessed(d, aid, here, d["tick"]), d


if __name__ == "__main__" and "--write" in sys.argv:
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(build()[0], indent=1, sort_keys=True) + "\n")
    print(f"wrote {FIXTURE}")
