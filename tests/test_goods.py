"""economy-1 (plan/economy-1-design.md), step 1: the world's side. A trade's input is a good that is made at work,
held, sold from the maker's stock and used up a working day at a time; healers make remedies a sick household buys
and takes. Behind the `goods` stake: a world without it has no goods and logs what it did."""
import json

import pytest

from asiimov import goods as G
from asiimov import persist
from asiimov.events import Event
from asiimov.inhabitant import view, welcome_world
from asiimov.invariants import Checker, goods_log_violations, goods_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim, carry_words

CFG = G.DEFAULTS
ITEMS = CFG["items"]


def stakes(**over):
    cfg = json.loads(json.dumps(CFG))
    for k, v in over.items():
        if k in ITEMS:
            cfg["items"][k].update(v)
        else:
            cfg[k] = v
    return {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": cfg}


def saved(events):
    """The log as a saved file gives it back: every event through its JSON, keys sorted. A replay or a resume starts
    from this, so a rule that goes through a dict of genesis in turn must find the same order here as live."""
    return [Event(**json.loads(e.to_json())) for e in events]


def world(seed=1, agents=100, **over):
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": stakes(**over)})


def checked(sim, until):
    c, bad = Checker(sim), []
    while sim.state["tick"] < until:
        bad += c.step()
    return bad


def one(sim, role, **want):
    """An adult of `role`, awake and with no step running, whose fields match `want`."""
    return next(a for a in sim.state["agents"] if a["role"] == role and not a["asleep"] and a["override"] is None
                and all(a[k] == v for k, v in want.items()))


def trade_receipts(sim, n0=0):
    return [e for e in sim.events[n0:] if e.kind == "receipt" and e.data["action"] == "trade"]


# ------------------------------------------------------------------ the table and the stake
def test_the_table_names_each_goods_maker_use_users_price_and_words():
    assert set(G.BASE) == {"wood", "tools", "remedy"} == set(ITEMS)  # step 3b's hoe and axe rows: test_goods_split
    assert {g: (G.GOODS[g]["maker"], G.GOODS[g]["use"]) for g in G.BASE} == {
        "wood": ("farmer", "work"), "tools": ("crafter", "work"), "remedy": ("healer", "sick")}
    assert all(set(ITEMS[g]) == set(G.RULE_FIELDS) for g in G.BASE) and G.check(CFG) is None
    assert [G.count_words("tools", n) for n in (1, 2)] == ["1 tool", "2 tools"]
    assert [G.count_words("remedy", n) for n in (1, 3)] == ["1 remedy", "3 remedies"]
    assert G.count_words("wood", 4) == "4 wood" and G.bare("remedy") == "remedies"
    assert G.carried({"food": 2, "coin": 9, "wood": 0, "tools": 2, "remedy": 1}) == ["2 tools", "1 remedy"]
    assert carry_words(5, 30, ["flower"], ["2 tools"]) == "5 food, 30 coin, 2 tools and a flower"
    assert carry_words(5, 30) == "5 food and 30 coin"  # no goods, no things: as ever


@pytest.mark.parametrize("bad", [
    {"ahead": 0}, {"first": 3}, {"start": -1}, {"cure_days": "1"}, {"extra": 1}, {"items": {}},
    {"items": {"cheese": dict(ITEMS["wood"])}},
    {"items": {"wood": {**ITEMS["wood"], "price": 0}}},
    {"items": {"wood": {**ITEMS["wood"], "use": "eat"}}},
    {"items": {"wood": dict(ITEMS["wood"]), "tools": {**ITEMS["tools"], "maker": "farmer"}}},
])
def test_a_malformed_goods_stake_is_refused_at_genesis(bad):
    cfg = {**json.loads(json.dumps(CFG)), **bad}
    assert G.check(cfg) is not None
    with pytest.raises(ValueError, match="goods"):
        Sim(1, 20, StubMind(), genesis={**generate_population(1, 20), "stakes": {**stakes(), "goods": cfg}})


def test_goods_needs_the_trade_stake():
    st = {k: v for k, v in stakes().items() if k != "trade"}
    with pytest.raises(ValueError, match="trade"):
        Sim(1, 20, StubMind(), genesis={**generate_population(1, 20), "stakes": st})


def test_a_world_without_the_stake_has_no_goods():
    sim = Sim(3, 40, StubMind())
    assert checked(sim, 2 * TICKS_PER_DAY) == []
    assert not any(e.kind in ("made", "spent") for e in sim.events)
    assert all(set(a["inv"]) == {"food", "coin"} for a in sim.state["agents"]) and goods_violations(sim) == []
    assert not any("goods" in e.data for e in trade_receipts(sim))
    assert "goods" not in view(sim, 0)


def test_genesis_records_the_stake_and_hands_out_opening_stock():
    sim = world()
    assert sim.events[0].data["population"]["stakes"]["goods"] == CFG
    for a in sim.state["agents"]:
        want = {g: (min(CFG["start"], row["hold"]) if a["role"] == row["maker"] else
                    CFG["first"] if row["use"] == "work" and a["role"] in row["users"] else 0)
                for g, row in ITEMS.items()}
        assert {g: a["inv"][g] for g in ITEMS} == want, a["role"]
    farmer = next(a for a in sim.state["agents"] if a["role"] == "farmer")
    assert (farmer["inv"]["wood"], farmer["inv"]["tools"], farmer["inv"]["remedy"]) == (2, 1, 0)
    assert sim._trade_needs(farmer) == ["crafter"] and sim._supplied(farmer)
    child = next(a for a in sim.state["agents"] if a["role"] == "child")
    assert {g: child["inv"][g] for g in ITEMS} == {"wood": 0, "tools": 0, "remedy": 0} and sim._trade_needs(child) == []


# ------------------------------------------------------------------ made and spent
def test_a_finished_unit_of_a_makers_work_makes_its_good_up_to_its_hold():
    sim = world()
    c = next(a for a in sim.state["agents"] if a["role"] == "crafter")
    c["inv"]["tools"] = ITEMS["tools"]["hold"] - 1
    n0 = len(sim.events)
    sim._make_good(c)
    made = [e for e in sim.events[n0:] if e.kind == "made"]
    assert [(e.actor, e.data) for e in made] == [(c["id"], {"goods": {"tools": 1}})]
    assert c["inv"]["tools"] == ITEMS["tools"]["hold"]
    sim._make_good(c)  # at its hold: nothing more, and no work is banked toward the next
    assert len([e for e in sim.events[n0:] if e.kind == "made"]) == 1 and c.get("making", 0) == 0
    guard = next(a for a in sim.state["agents"] if a["role"] == "guard")
    sim._make_good(guard)  # a trade that makes no good
    assert len([e for e in sim.events[n0:] if e.kind == "made"]) == 1


def test_a_good_takes_its_rows_units_of_work():
    sim = world(remedy={"work": 3})
    h = next(a for a in sim.state["agents"] if a["role"] == "healer")
    h["inv"]["remedy"], n0 = 0, len(sim.events)
    for k in range(3):
        assert h["inv"]["remedy"] == 0
        sim._make_good(h)
    assert h["inv"]["remedy"] == 1 and len([e for e in sim.events[n0:] if e.kind == "made"]) == 1


def test_a_working_day_uses_one_unit_of_each_input_and_work_is_slow_without():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    day = sim.state["tick"] // TICKS_PER_DAY
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"] = 2, {}
    full = sim._work_rate(f)
    n0 = len(sim.events)
    sim._use_inputs(f)
    sim._use_inputs(f)  # once a day
    spent = [e for e in sim.events[n0:] if e.kind == "spent"]
    assert [(e.actor, e.data) for e in spent] == [(f["id"], {"goods": {"tools": 1}, "on": "work"})]
    assert f["inv"]["tools"] == 1 and f["inuse"] == {"tools": day} and sim._ahead(f, "crafter") == 2
    f["inv"]["tools"] = 0
    assert sim._supplied(f) and sim._work_rate(f) == full  # today's unit is in use
    f["inuse"] = {"tools": day - 1}
    assert not sim._supplied(f)
    tr = sim.state["stakes"]["trade"]
    assert sim._work_rate(f) * (100 + tr["gain_pct"]) // 100 <= full * tr["slow_pct"] // 100 + 1  # half pace, no gain
    assert sim._work_rate(f) < full


def test_a_sick_villager_keeps_its_unit_and_the_players_body_uses_its_own():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"] = 1, {}
    sim._make_sick(f, [])
    n0 = len(sim.events)
    sim._use_inputs(f)
    assert f["inv"]["tools"] == 1 and not [e for e in sim.events[n0:] if e.kind == "spent"]
    sim2 = world()
    sim2.run_until(TICKS_PER_DAY + 60)
    g = one(sim2, "farmer")
    sim2.step([{"kind": "possess", "agent": g["id"]}])
    g["inv"]["tools"], g["inuse"] = 0, {}
    assert not sim2._supplied(g)  # step 2a: the player's body needs its inputs as anyone does
    g["inv"]["tools"], n0 = 1, len(sim2.events)
    sim2._use_inputs(g)
    assert g["inv"]["tools"] == 0 and [e.actor for e in sim2.events[n0:] if e.kind == "spent"] == [g["id"]]


# ------------------------------------------------------------------ the supply run
def test_a_run_buys_from_the_makers_stock_up_to_days_ahead_at_the_posted_price():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"], f["trade_try"], f["inv"]["coin"] = 0, {}, {}, 20
    n0 = len(sim.events)
    sim._trade_due(f)
    due = next(e for e in sim.events[n0:] if e.kind == "trade_due")
    b = sim.state["agents"][due.data["to"]]
    assert b["role"] == "crafter" and b["family"] != f["family"] and due.data["need"] == "crafter"
    assert f["override"]["do"] == "trade" and f["override"]["target"] == b["id"]
    b["inv"]["tools"] = 5
    coin_b = b["inv"]["coin"]
    rid = sim._trade(f, b, due.id)
    price = ITEMS["tools"]["price"]
    assert sim.events[rid].data == {"action": "trade", "ok": True, "why": "supplied", "to": b["id"],
                                    "coin": CFG["ahead"] * price, "goods": {"tools": CFG["ahead"]}}
    assert (f["inv"]["tools"], b["inv"]["tools"]) == (CFG["ahead"], 5 - CFG["ahead"])
    assert (f["inv"]["coin"], b["inv"]["coin"]) == (20 - CFG["ahead"] * price, coin_b + CFG["ahead"] * price)
    assert f["recent"][-1].endswith(f"got 2 tools from {b['name']} for 2 coin")
    assert b["recent"][-1].endswith(f"sold 2 tools to {f['name']} for 2 coin")
    assert f["beliefs"]["supplier:crafter"] == f"I get my tools from {b['name']}"
    assert goods_log_violations(sim.events, n0) == []
    f["override"] = None
    sim._trade_due(f)  # two days in hand: no second run
    assert len([e for e in sim.events[n0:] if e.kind == "trade_due"]) == 1


def test_a_run_buys_what_the_coin_and_the_stock_allow():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    f = one(sim, "farmer")
    b = next(a for a in sim.state["agents"] if a["role"] == "crafter" and a["family"] != f["family"])
    for coin, stock, got in ((1, 5, 1), (20, 1, 1), (20, 5, 2)):
        f["inv"]["tools"], f["inuse"], f["inv"]["coin"], b["inv"]["tools"] = 0, {}, coin, stock
        rid = sim._trade(f, b, 0)
        assert sim.events[rid].data["goods"] == {"tools": got}, (coin, stock)
    f["inv"]["coin"] = 0
    assert sim.events[sim._trade(f, b, 0)].data["why"] == "no coin"


def test_none_to_sell_is_remembered_wakes_no_mind_and_a_maker_with_stock_is_picked_next():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    f = one(sim, "farmer")
    f["inv"]["tools"], f["inuse"], f["trade_try"], f["inv"]["coin"], f["occasion"] = 0, {}, {}, 20, None
    crafters = [a for a in sim.state["agents"] if a["role"] == "crafter" and a["family"] != f["family"]]
    for c in crafters:
        c["inv"]["tools"] = 0
    n0 = len(sim.events)
    sim._trade_due(f)
    b = sim.state["agents"][f["override"]["target"]]
    sim._make_sick(b, [])
    rid = sim._trade(f, b, f["override"]["event"])
    r = sim.events[rid]
    assert r.data == {"action": "trade", "ok": False, "why": "none to sell", "to": b["id"]}
    assert sim.state["sick"]["src"][str(b["id"])] in r.parents  # a sick maker's empty hands cite its sickness
    assert f["recent"][-1].endswith(f"{b['name']} had no tools to sell") and f["occasion"] is None
    sim._end_step(f, "deliberate", False, "none to sell")
    assert f["supply_failed"]["crafter"] == 1 and f["trade_try"]["crafter"] == sim.state["tick"] // TICKS_PER_DAY
    stocked = crafters[-1] if crafters[-1] is not b else crafters[0]
    stocked["inv"]["tools"] = 3
    assert sim._supplier(f, "crafter") is stocked  # among makers, one with a unit to sell comes first
    assert goods_log_violations(sim.events, n0) == []


def test_a_buy_from_a_players_empty_body_fails_at_once_and_one_with_stock_waits_for_its_answer():
    for stock, kind in ((0, "receipt"), (2, "ask")):
        sim = world()
        sim.run_until(TICKS_PER_DAY + 60)
        ag = sim.state["agents"]
        b = next(b for b in ag if b["role"] == "crafter" and not b["asleep"] and b["place"] not in (None, b["home"]))
        sim.step([{"kind": "possess", "agent": b["id"]}])
        a = next(a for a in ag if a["role"] == "farmer" and a["family"] != b["family"] and not a["asleep"])
        b["inv"]["tools"] = stock
        a["inv"]["tools"], a["inuse"], a["inv"]["coin"] = 0, {}, 20
        eid = sim._emit("trade_due", "rule", a["id"], {"to": b["id"], "need": "crafter"}, [])
        a["override"] = {"do": "trade", "target": b["id"], "left": 18, "event": eid, "need": "crafter"}
        a["place"], a["route"] = b["place"], None
        a.pop("at", None)
        n0 = len(sim.events)
        sim._progress(a, "deliberate", a["override"], a["override"])
        e = next(e for e in sim.events[n0:] if e.kind in ("receipt", "ask") and e.actor == a["id"])
        assert e.kind == kind, stock
        if kind == "receipt":
            assert e.data["why"] == "none to sell" and a["override"] is None


# ------------------------------------------------------------------ remedies and sickness
def test_a_sick_villager_takes_a_remedy_once_and_is_well_a_day_sooner():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 30)
    days = sim.state["stakes"]["sick"]["days"]
    a, b = [x for x in sim.state["agents"] if x["role"] == "farmer"][:2]
    for x in (a, b):
        for m in sim.state["families"][x["family"]]["members"]:
            sim.state["agents"][m]["inv"]["remedy"] = 0
    a["inv"]["remedy"] = 2
    t0 = sim.state["tick"]
    sa, sb = sim._make_sick(a, []), sim._make_sick(b, [])
    n0 = len(sim.events)
    sim.step()
    spent = [e for e in sim.events[n0:] if e.kind == "spent" and e.data["on"] == "sick"]
    assert [(e.actor, e.data, e.parents) for e in spent] == [(a["id"], {"goods": {"remedy": 1}, "on": "sick"}, [sa])]
    ill = sim.state["sick"]["ill"]
    assert ill[str(a["id"])] == t0 + (days - CFG["cure_days"]) * TICKS_PER_DAY and ill[str(b["id"])] == t0 + days * TICKS_PER_DAY
    assert a["inv"]["remedy"] == 1 and any(n.endswith("took a remedy for the sickness") for n in a["recent"])
    n1 = len(sim.events)
    sim.step()  # once a sickness: the second stays in hand
    assert a["inv"]["remedy"] == 1 and not [e for e in sim.events[n1:] if e.kind == "spent" and e.data["on"] == "sick"]
    assert sb is not None and str(b["id"]) not in sim.state["sick"]["dosed"]
    sim.run_until(ill[str(a["id"])] + 1)
    assert str(a["id"]) not in sim.state["sick"]["ill"] and str(a["id"]) not in sim.state["sick"]["dosed"]


def test_the_household_gives_its_remedy_and_never_a_players_body():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 30)
    fam = next(f for f in sim.state["families"] if len(f["members"]) >= 3)
    kid, x, y = (sim.state["agents"][m] for m in fam["members"][-1:] + fam["members"][:2])
    for m in fam["members"]:
        sim.state["agents"][m]["inv"]["remedy"] = 0
    x["inv"]["remedy"] = y["inv"]["remedy"] = 1
    low, high = sorted((x, y), key=lambda v: v["id"])
    src = sim._make_sick(kid, [])
    n0 = len(sim.events)
    sim._dose(sim._goods())
    e = next(e for e in sim.events[n0:] if e.kind == "spent")
    assert (e.actor, e.data, e.parents) == (kid["id"], {"goods": {"remedy": 1}, "on": "sick", "from": low["id"]}, [src])
    assert (low["inv"]["remedy"], high["inv"]["remedy"]) == (0, 1)
    sim2 = world()
    sim2.run_until(TICKS_PER_DAY + 30)
    fam = next(f for f in sim2.state["families"] if len(f["members"]) >= 2
               and not sim2.state["agents"][f["members"][0]]["asleep"])
    p, q = (sim2.state["agents"][m] for m in fam["members"][:2])
    sim2.step([{"kind": "possess", "agent": p["id"]}])
    for m in fam["members"]:
        sim2.state["agents"][m]["inv"]["remedy"] = 0
    p["inv"]["remedy"] = 1
    sim2._make_sick(q, [])
    n0 = len(sim2.events)
    sim2._dose(sim2._goods())
    assert p["inv"]["remedy"] == 1 and not [e for e in sim2.events[n0:] if e.kind == "spent"]


def held_household(sim):
    """A household with two working adults up and no healer, the first of them held by a player, no remedy in it."""
    ag, work = sim.state["agents"], ("farmer", "crafter", "guard", "trader")
    fam = next(f for f in sim.state["families"]
               if sum(ag[m]["role"] in work and not ag[m]["asleep"] for m in f["members"]) >= 2
               and not any(ag[m]["role"] == "healer" for m in f["members"]))
    p, q = [ag[m] for m in fam["members"] if ag[m]["role"] in work and not ag[m]["asleep"]][:2]
    sim.step([{"kind": "possess", "agent": p["id"]}])
    for m in fam["members"]:
        ag[m]["inv"]["remedy"] = 0
    return fam, p, q


def test_a_remedy_in_the_players_hands_is_not_the_households():
    """Review of #195, F1: _dose never takes from a held body, so its remedy can't count as the household's either,
    or nobody runs for one and the sick one goes without."""
    sim = world()
    sim.run_until(TICKS_PER_DAY + 30)
    fam, p, q = held_household(sim)
    p["inv"]["remedy"] = 1
    sim._make_sick(q, [])
    assert sim._sick_needs(q) == ["healer"]
    end, n0 = sim.state["sick"]["ill"][str(q["id"])], len(sim.events)
    sim.run_until(end + 1)
    new = sim.events[n0:]
    assert any(e.kind == "trade_due" and e.data["need"] == "healer" and e.actor in fam["members"] for e in new)
    assert any(e.kind == "spent" and e.actor == q["id"] and e.data["on"] == "sick" for e in new)
    assert p["inv"]["remedy"] == 1  # the player's own, untouched


def test_a_sick_body_a_player_holds_keeps_its_own_remedy_and_is_given_a_housemates():
    """Review of #195, F2: the rule takes nothing from a held body's hands, its own sickness included."""
    sim = world()
    sim.run_until(TICKS_PER_DAY + 30)
    fam, p, q = held_household(sim)
    p["inv"]["remedy"] = 1
    src = sim._make_sick(p, [])
    n0 = len(sim.events)
    sim.step()
    assert p["inv"]["remedy"] == 1 and not [e for e in sim.events[n0:] if e.kind == "spent" and e.data["on"] == "sick"]
    q["inv"]["remedy"] = 1  # a housemate's is given, as to anyone
    n1 = len(sim.events)
    sim.step()
    spent = [e for e in sim.events[n1:] if e.kind == "spent" and e.data["on"] == "sick"]
    assert [(e.actor, e.data, e.parents) for e in spent] == [
        (p["id"], {"goods": {"remedy": 1}, "on": "sick", "from": q["id"]}, [src])]
    assert (p["inv"]["remedy"], q["inv"]["remedy"]) == (1, 0)


def test_a_household_with_someone_sick_and_no_remedy_sends_one_adult_to_a_healer():
    sim = world()
    sim.run_until(TICKS_PER_DAY + 60)
    ag = sim.state["agents"]
    fam = next(f for f in sim.state["families"]
               if sum(ag[m]["role"] in ("farmer", "crafter", "guard", "trader") and not ag[m]["asleep"]
                      and ag[m]["override"] is None for m in f["members"]) >= 2
               and not any(ag[m]["role"] == "healer" for m in f["members"]))
    x, y = [ag[m] for m in fam["members"] if ag[m]["role"] in ("farmer", "crafter", "guard", "trader")
            and not ag[m]["asleep"] and ag[m]["override"] is None][:2]
    for m in fam["members"]:
        ag[m]["inv"]["remedy"] = 0
    for v in (x, y):  # nothing else to run for
        for g, row in ITEMS.items():
            if row["use"] == "work" and v["role"] in row["users"]:
                v["inv"][g] = CFG["ahead"]
        v["trade_try"] = {}
    assert sim._sick_needs(x) == []  # nobody sick: nobody buys a remedy
    sim._make_sick(y, [])
    assert sim._sick_needs(x) == ["healer"] == sim._sick_needs(y)
    n0 = len(sim.events)
    sim._trade_due(y)  # the sick one may go itself
    sim._trade_due(x)  # and while it is on its way, nobody else of the household sets out
    due = [e for e in sim.events[n0:] if e.kind == "trade_due"]
    assert [(e.actor, e.data["need"]) for e in due] == [(y["id"], "healer")]
    h = ag[due[0].data["to"]]
    assert h["role"] == "healer" and h["family"] != y["family"]
    h["inv"]["remedy"], y["inv"]["coin"] = 1, 20
    rid = sim._trade(y, h, due[0].id)
    assert sim.events[rid].data["why"] == "none to sell"  # a healer holds its last one back for its own house
    h["inv"]["remedy"] = 3
    rid = sim._trade(y, h, due[0].id)
    assert sim.events[rid].data == {"action": "trade", "ok": True, "why": "supplied", "to": h["id"],
                                    "coin": ITEMS["remedy"]["price"], "goods": {"remedy": 1}}
    y["override"] = None
    assert sim._sick_needs(x) == []  # one in the house: no more runs
    sim.step()
    assert str(y["id"]) in sim.state["sick"]["dosed"] and y["inv"]["remedy"] == 0


def test_immunity_ends_after_the_stakes_days_and_never_without_them():
    for days, again in ((2, True), (0, False)):
        sim = world(immune_days=days)
        sim.run_until(30)
        a = next(a for a in sim.state["agents"] if a["role"] == "farmer")
        sim._make_sick(a, [])
        sim.run_until(sim.state["sick"]["ill"][str(a["id"])] + 1)
        assert str(a["id"]) in sim.state["sick"]["immune"] and sim._make_sick(a, []) is None
        sim.run_until(sim.state["sick"]["immune"][str(a["id"])] + 2 * TICKS_PER_DAY + 1)
        assert (str(a["id"]) not in sim.state["sick"]["immune"]) == again
        assert (sim._make_sick(a, []) is not None) == again


# ------------------------------------------------------------------ what a mind and a player are shown
def test_the_prompt_and_the_view_say_what_a_villager_carries():
    sim = world(agents=30)
    sim.run_until(TICKS_PER_DAY + 60)
    f = one(sim, "farmer")
    f["inv"].update({"wood": 3, "tools": 1, "remedy": 0})
    v = sim._view(f, sim._occupancy)
    v["offer"] = sim._offer(f, v)
    text = sim._situation(f, v, "deliberate")
    assert f"You carry {f['inv']['food']} food, {f['inv']['coin']} coin, 3 wood and 1 tool. " in text
    assert view(sim, f["id"])["goods"] == {"wood": 3, "tools": 1, "remedy": 0}
    table = welcome_world(sim, f["id"])["goods"]  # the world's goods as a table: a client hardcodes none
    assert [r["id"] for r in table] == list(G.BASE) and table[1] == {
        "id": "tools", "label": "tool", "plural": "tools", "price": 1, "maker_role": "crafter", "use": "work",
        "user_roles": ["farmer", "trader", "healer"]}
    assert "goods" not in welcome_world(Sim(1, 30, StubMind()), 0)


# ------------------------------------------------------------------ whole worlds
@pytest.mark.parametrize("seed,agents", [(1, 100), (3, 25)])
def test_a_goods_world_runs_clean_balances_every_good_and_replays(seed, agents):
    sim = world(seed, agents)
    assert checked(sim, 4 * TICKS_PER_DAY) == []  # the Checker's ledger: each good moves only by made and spent
    sim.finish()
    kinds = {k: sum(e.kind == k for e in sim.events) for k in ("made", "spent")}
    assert kinds["made"] > 20 and kinds["spent"] > 20, kinds
    ok = [e for e in trade_receipts(sim) if e.data["ok"]]
    assert ok and all(len(e.data["goods"]) == 1 for e in ok)
    assert goods_log_violations(sim.events) == [] and goods_violations(sim) == []
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it


def test_a_sickness_wave_is_met_with_remedies():
    sim = world(2, 100, immune_days=0)
    cases = [[TICKS_PER_DAY + 40, a["id"]] for a in sim.state["agents"] if a["role"] in ("farmer", "guard")][:12]
    sim.state["stakes"]["sick"]["cases"] = cases
    assert checked(sim, 4 * TICKS_PER_DAY) == []
    doses = [e for e in sim.events if e.kind == "spent" and e.data["on"] == "sick"]
    bought = [e for e in trade_receipts(sim) if e.data["ok"] and "remedy" in e.data["goods"]]
    assert len(doses) >= 4 and len(bought) >= 4, (len(doses), len(bought))
    assert all(e.data["coin"] == ITEMS["remedy"]["price"] for e in bought)


def test_a_started_world_records_goods_and_resumes_to_the_same_bytes(tmp_path):
    def run(out, stop):
        r = persist.start(str(out), 5, 30, StubMind(), days=2, goods=json.loads(json.dumps(CFG)))
        if stop:
            r.advance(TICKS_PER_DAY + 17)
            r = persist.resume(str(out), StubMind())
        r.advance(2 * TICKS_PER_DAY)
        r.finish()
        return (out / "events.jsonl").read_bytes()

    whole, resumed = run(tmp_path / "a", False), run(tmp_path / "b", True)
    assert whole == resumed and b'"made"' in whole
    assert persist.config(str(tmp_path / "a"))["goods"] == CFG
