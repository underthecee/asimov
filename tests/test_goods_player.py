"""economy-1 (plan/economy-1-design.md), step 2: the player's side. The body a player holds needs and uses its
trade's inputs as anyone does and buys them itself (buy_good: one unit of a maker's own good at its posted price,
with no roll and no words); a sick body takes its own remedy by the player's act (take_remedy); a gift or an
offer may count goods; and the view says what the body lacks, whether it is sick, and who in sight is."""
import hashlib
import json

import pytest

from asiimov.inhabitant import view
from asiimov.invariants import Checker, deal_violations, goods_log_violations, goods_violations, state_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, Sim
from asiimov.sim_base import offer_side, offer_side_ok
from test_goods import CFG, ITEMS, saved, world
from test_talk1 import hold

NOON = TICKS_PER_DAY // 2 + 6


def plaza(role="farmer", seed=1, goods=True, **over):
    """A goods world at midday (`goods` False: the same village with no goods), the body of a `role` standing in
    the plaza held by a player and kept there. Returns (sim, the body)."""
    sim = world(seed, **over) if goods else Sim(seed, 100, StubMind())
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == role and a["place"] == "plaza" and not a["asleep"])
    sim.step([{"kind": "possess", "agent": me["id"]}])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": "plaza", "event": 0, "left": 400}
    _settle(sim, me)
    return sim, me


def _settle(sim, a):
    """Step until `a`, told to stay in the plaza, stands there (it may have been on its way out)."""
    for _ in range(12):
        if a["place"] == "plaza" and a["route"] is None:
            return
        sim.step()
    raise AssertionError(f"{a['name']} never reached the plaza")


def beside(sim, me, role):
    """An awake villager of `role` in the plaza, not of the body's family, kept there."""
    fam = sim.state["families"][me["family"]]["members"]
    ok = [a for a in sim.state["agents"] if a["role"] == role and not a["asleep"] and a["id"] not in fam]
    t = next((a for a in ok if a["place"] == "plaza" and a["route"] is None), None) or next(a for a in ok)
    hold(sim, t["id"], place="plaza")  # one elsewhere walks over
    _settle(sim, t)
    return t


def do(sim, action, target=None, **more):
    """Step once with the act. Returns (its receipt, the tick's events)."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": action, **({} if target is None else {"target": target["id"]}), **more}])
    evs = sim.events[n:]
    bad = state_violations(sim) + goods_violations(sim) + goods_log_violations(sim.events, n) + deal_violations(sim.events, n)
    assert not bad, bad
    return next(e for e in evs if e.kind == "receipt" and e.data["action"] == action), evs


# ------------------------------------------------------------------ the body needs its inputs, and buys them itself
def test_the_players_body_needs_and_uses_its_inputs_as_anyone_does():
    sim, me = plaza("farmer")
    me["inv"]["tools"], me["inuse"] = 0, {}
    assert not sim._supplied(me)  # step 1's exemption is over
    v = view(sim, me["id"])
    assert v["need"] == ["tools"] and v["half_pace"] is True and v["sick"] == 0
    me["inv"]["tools"], n0 = 2, len(sim.events)
    sim._use_inputs(me)
    spent = [e for e in sim.events[n0:] if e.kind == "spent"]
    assert [(e.actor, e.data) for e in spent] == [(me["id"], {"goods": {"tools": 1}, "on": "work"})]
    v = view(sim, me["id"])
    assert v["need"] == [] and v["half_pace"] is False and v["goods"]["tools"] == 1
    n0 = len(sim.events)
    sim.run_until(sim.state["tick"] + 12)  # and no rule's errand is started for it: the buying is the player's
    assert not [e for e in sim.events[n0:] if e.kind == "trade_due" and e.actor == me["id"]]


def test_buy_good_buys_one_unit_of_the_makers_own_good_at_its_posted_price():
    sim, me = plaza("farmer")
    c = beside(sim, me, "crafter")
    me["inv"]["tools"], me["inv"]["coin"], c["inv"]["tools"], coin = 0, 10, 3, c["inv"]["coin"]
    assert c["id"] in view(sim, me["id"])["offer"]["buy_good"]
    calls = sum(e.kind.startswith("mind_") for e in sim.events)
    r, evs = do(sim, "buy_good", c)
    assert r.data == {"action": "buy_good", "ok": True, "why": "bought good", "to": c["id"], "coin": 1,
                      "goods": {"tools": 1}}
    assert (me["inv"]["tools"], me["inv"]["coin"], c["inv"]["tools"], c["inv"]["coin"]) == (1, 9, 2, coin + 1)
    assert me["recent"][-1].endswith(f"got 1 tool from {c['name']} for 1 coin")
    assert c["recent"][-1].endswith(f"sold 1 tool to {me['name']} for 1 coin")
    assert not [e for e in evs if e.kind in ("decided", "offered", "deal")]  # no roll, no words: the posted price
    assert not [e for e in evs if e.kind == "mind_answer" and e.actor == c["id"]] and calls >= 0


def test_buy_good_fails_in_words_where_there_is_nothing_to_buy():
    sim, me = plaza("guard")  # a guard uses wood
    f, c = beside(sim, me, "farmer"), beside(sim, me, "crafter")
    g = next(a for a in sim.state["agents"] if a["role"] == "guard" and a["place"] == "plaza" and a["id"] != me["id"])
    f["inv"]["wood"], me["inv"]["coin"] = 0, 5
    r, _ = do(sim, "buy_good", f)
    assert (r.data["ok"], r.data["why"], r.data["to"]) == (False, "none to sell", f["id"])
    assert me["recent"][-1].endswith(f"{f['name']} had no wood to sell")
    r, _ = do(sim, "buy_good", g)
    assert (r.data["ok"], r.data["why"]) == (False, "makes nothing")
    me["inv"]["coin"], c["inv"]["tools"] = 0, 4
    r, _ = do(sim, "buy_good", c)
    assert (r.data["ok"], r.data["why"]) == (False, "no coin") and c["inv"]["tools"] == 4
    r, _ = do(sim, "buy_good", me)
    assert r.data["why"] == "unknown target"


def test_a_healer_sells_the_player_a_remedy_but_keeps_its_last():
    sim, me = plaza("farmer")
    h = beside(sim, me, "healer")
    h["inv"]["remedy"], me["inv"]["remedy"], me["inv"]["coin"] = 2, 0, 10
    r, _ = do(sim, "buy_good", h)
    assert r.data["ok"] and r.data["goods"] == {"remedy": 1} and r.data["coin"] == ITEMS["remedy"]["price"]
    r, _ = do(sim, "buy_good", h)
    assert r.data["why"] == "none to sell" and (h["inv"]["remedy"], me["inv"]["remedy"]) == (1, 1)


def test_a_world_without_goods_offers_neither_act():
    sim, me = plaza("farmer", goods=False)
    c = beside(sim, me, "crafter")
    v = view(sim, me["id"])
    assert not {"buy_good", "take_remedy"} & set(v["offer"]) and not {"goods", "need", "half_pace", "sick"} & set(v)
    assert all("sick" not in p for p in v["present"])
    for action, t in (("buy_good", c), ("take_remedy", None)):
        r, _ = do(sim, action, t)
        assert (r.data["ok"], r.data["why"]) == (False, "not offered")
    with pytest.raises(ValueError):  # and a side of an offer can't name a good there
        sim.step([{"kind": "act", "action": "offer", "target": c["id"], "give": {"tools": 1}, "want": {}}])


# ------------------------------------------------------------------ the remedy is the player's to take
def test_take_remedy_is_the_players_act_once_a_sickness():
    sim, me = plaza("farmer")
    for m in sim.state["families"][me["family"]]["members"]:
        sim.state["agents"][m]["inv"]["remedy"] = 0
    r, _ = do(sim, "take_remedy")
    assert r.data["why"] == "not sick"
    src = sim._make_sick(me, [])
    days = sim.state["stakes"]["sick"]["days"]
    v = view(sim, me["id"])
    assert v["sick"] == days and v["half_pace"] is True and "take_remedy" not in v["offer"]
    r, _ = do(sim, "take_remedy")
    assert r.data["why"] == "no remedy"
    me["inv"]["remedy"] = 2
    assert view(sim, me["id"])["offer"]["take_remedy"] == []
    end = sim.state["sick"]["ill"][str(me["id"])]
    r, evs = do(sim, "take_remedy")
    spent = next(e for e in evs if e.kind == "spent")
    act = next(e for e in evs if e.kind == "act")
    assert (spent.actor, spent.data, spent.parents) == (me["id"], {"goods": {"remedy": 1}, "on": "sick"}, [src, act.id])
    assert r.data == {"action": "take_remedy", "ok": True, "why": "took remedy"} and spent.id in r.parents
    assert me["inv"]["remedy"] == 1 and sim.state["sick"]["ill"][str(me["id"])] == end - CFG["cure_days"] * TICKS_PER_DAY
    v = view(sim, me["id"])
    assert v["sick"] == days - CFG["cure_days"] and "take_remedy" not in v["offer"]
    r, _ = do(sim, "take_remedy")
    assert r.data["why"] == "already taken" and me["inv"]["remedy"] == 1


def test_someone_ill_in_sight_shows_it_and_nobodys_stock_does():
    sim, me = plaza("farmer")
    c = beside(sim, me, "crafter")
    sim._make_sick(c, [])
    here = {p["id"]: p for p in view(sim, me["id"])["present"]}
    assert here[c["id"]]["sick"] is True and sum("sick" in p for p in here.values()) == 1
    assert not any(k in p for p in here.values() for k in ("goods", *ITEMS))


# ------------------------------------------------------------------ goods in gifts and offers
def test_a_side_of_an_offer_counts_goods_in_the_tables_words():
    assert offer_side({"food": 1, "tools": 2, "remedy": 1}) == "1 food, 2 tools and 1 remedy"
    assert offer_side({"coin": 3, "wood": 1}, yours=True) == "3 of your coin and 1 of your wood"
    assert offer_side({"tools": 1}, yours=True) == "1 of your tools"
    assert offer_side_ok({"tools": 2}, ("wood", "tools")) and not offer_side_ok({"tools": 2})
    assert not offer_side_ok({"tools": 0}, ("tools",)) and not offer_side_ok({"hat": 1}, ("tools",))


def test_a_gift_of_goods_moves_at_once_and_a_sick_villager_takes_a_remedy_it_is_given():
    sim, me = plaza("healer")
    g = beside(sim, me, "guard")
    for m in sim.state["families"][g["family"]]["members"]:
        sim.state["agents"][m]["inv"]["remedy"] = 0
    me["inv"]["remedy"] = 2
    src = sim._make_sick(g, [])
    warm = g["relationships"].get(str(me["id"]), {}).get("affinity", 0)
    r, evs = do(sim, "offer", g, give={"remedy": 1}, want={})
    deal = next(e for e in evs if e.kind == "deal")
    assert r.data["why"] == "gave" and deal.data["gives"] == {"remedy": 1} and deal.data["ok"]
    assert me["inv"]["remedy"] == 1 and any(n.endswith(f"gave 1 remedy to {g['name']}") for n in me["recent"])
    assert g["relationships"][str(me["id"])]["affinity"] == warm + sim._gift_warmth(ITEMS["remedy"]["price"])
    sim.step()  # the rule doses a sick villager from what it now holds
    spent = [e for e in sim.events if e.kind == "spent" and e.actor == g["id"] and e.data["on"] == "sick"]
    assert len(spent) == 1 and spent[0].parents == [src] and g["inv"]["remedy"] == 0


def test_an_offer_of_goods_is_weighed_at_the_posted_price_and_moves_on_a_yes():
    sim, me = plaza("farmer")
    c = beside(sim, me, "crafter")
    me["inv"]["coin"], me["inv"]["tools"], c["inv"]["tools"], coin = 20, 0, 5, c["inv"]["coin"]
    r, evs = do(sim, "offer", c, give={"coin": 3}, want={"tools": 3})
    dec = next(e for e in evs if e.kind == "decided")
    assert r.data["why"] == "offered" and (dec.data["in"], dec.data["out"], dec.data["gets"]) == (3, 3, {"tools": 3})
    assert c["recent"][-1 if dec.data["answer"] != "yes" else -2].count("3 of your") == 0
    sim.run_until(sim.state["tick"] + 3)
    deals = [e for e in sim.events if e.kind == "deal" and e.data["to"] == c["id"]]
    if dec.data["answer"] == "yes":
        assert deals and deals[-1].data["ok"] and (me["inv"]["tools"], c["inv"]["tools"]) == (3, 2)
        assert c["inv"]["coin"] == coin + 3
        assert any(n.endswith(f"traded with {c['name']}: gave 3 coin, got 3 tools") for n in me["recent"])
    else:
        assert not deals and (me["inv"]["tools"], c["inv"]["tools"]) == (0, 5)
    assert not deal_violations(sim.events, 0) and not goods_violations(sim)


def test_a_villager_keeps_the_unit_its_trade_uses_and_takes_no_good_it_has_no_use_for():
    sim, me = plaza("guard")
    f, c = beside(sim, me, "farmer"), beside(sim, me, "crafter")
    me["inv"]["coin"], me["inv"]["wood"], f["inv"]["tools"], f["inv"]["wood"] = 20, 3, 1, 4
    r, evs = do(sim, "offer", f, give={"coin": 2}, want={"tools": 1})  # the farmer's one tool is today's work
    assert (r.data["ok"], r.data["why"]) == (False, "nothing to spare") and not [e for e in evs if e.kind == "decided"]
    r, evs = do(sim, "offer", f, give={"wood": 1}, want={"coin": 1})  # a farmer makes wood and uses none
    assert (r.data["ok"], r.data["why"]) == (False, "no use for it") and not [e for e in evs if e.kind == "decided"]
    r, _ = do(sim, "offer", c, give={"wood": 1}, want={"coin": 1})  # a crafter uses it: put to its nature
    assert r.data["why"] == "offered"
    r, _ = do(sim, "offer", f, give={"wood": 1}, want={})  # and a gift of any good is taken
    assert r.data["why"] == "gave" and f["inv"]["wood"] == 5


def test_a_remedy_is_of_use_to_every_working_adult_and_they_keep_their_last():
    """Steering 2026-12-09 13:25Z, point 1: "no use for it" must not shut remedies out of trade. The table's users of
    a remedy are every working trade, so any working adult takes one in an offer; a child (no trade) takes one only
    as a gift. And each keeps one, as of any good its trade uses."""
    sim, me = plaza("healer")
    g = beside(sim, me, "guard")
    me["inv"]["remedy"], g["inv"]["remedy"], me["inv"]["coin"] = 3, 1, 20
    r, _ = do(sim, "offer", g, give={"coin": 5}, want={"remedy": 1})  # its only one stays with it
    assert (r.data["ok"], r.data["why"]) == (False, "nothing to spare")
    r, _ = do(sim, "offer", g, give={"remedy": 1}, want={"coin": 3})
    assert r.data["why"] == "offered"
    kid = next(a for a in sim.state["agents"] if a["role"] == "child" and not a["asleep"])
    hold(sim, kid["id"], place="plaza")
    _settle(sim, kid)
    kid["inv"]["coin"] = 10
    r, _ = do(sim, "offer", kid, give={"remedy": 1}, want={"coin": 1})
    assert (r.data["ok"], r.data["why"]) == (False, "no use for it")
    r, _ = do(sim, "offer", kid, give={"remedy": 1}, want={})
    assert r.data["why"] == "gave" and kid["inv"]["remedy"] == 1


def test_a_goods_world_with_no_player_is_engine_87s_but_the_name(before_139):
    """Steering 13:25Z, point 4. The same world (seed 3, 25 villagers, 3 days, goods.DEFAULTS, no player) run on main
    at engine 87 (93eef55) hashed to this with the genesis' engine name blanked: step 2a moves only worlds a player
    is in. (The world with no goods is test_world's golden pin.)"""
    sim = world(3, 25)
    sim.run_until(3 * TICKS_PER_DAY)
    sim.finish()
    rows = []
    for e in sim.events:
        d = json.loads(e.to_json())
        if d["kind"] == "genesis":
            d["data"]["engine"] = "X"
        rows.append(json.dumps(d, sort_keys=True))
    digest = hashlib.sha256("\n".join(rows).encode()).hexdigest()
    if before_139:
        assert digest == "e6f284efeadf7bab3e30cf5d1e365b9a7a812d1a7ebc63c5a68cbbf290d52605"
    else:
        assert digest == "1755d1374789f001fff065f8a6fff654c7527085c5d83c3d146e486e4d81f36e"


# ------------------------------------------------------------------ a played world stays whole
def test_a_goods_world_with_a_player_buying_giving_and_offering_runs_clean_and_replays():
    """Nothing set by hand: a body is taken at midday and, for two days, does whatever its view offers of buying,
    giving and offering goods. The Checker reads every tick, and the log replays."""
    sim = world(2)
    sim.run_until(NOON)
    me = next(a for a in sim.state["agents"] if a["role"] == "farmer" and a["place"] == "plaza" and not a["asleep"])
    ck = Checker(sim)
    bad = ck.step([{"kind": "possess", "agent": me["id"]}])
    done = {"buy_good": 0, "gift": 0, "offer": 0}
    while sim.state["tick"] < NOON + 2 * TICKS_PER_DAY:
        v, act = view(sim, me["id"]), None
        k = sim.state["tick"] % 4
        if k == 0 and v["offer"].get("buy_good") and v["coin"] > 0:
            act, key = {"action": "buy_good", "target": v["offer"]["buy_good"][0]}, "buy_good"
        elif k == 1 and v["offer"].get("offer") and v["goods"]["wood"] > 0:
            act, key = {"action": "offer", "target": v["offer"]["offer"][0], "give": {"wood": 1}, "want": {}}, "gift"
        elif k == 2 and v["offer"].get("offer") and v["goods"]["wood"] > 1:
            act, key = {"action": "offer", "target": v["offer"]["offer"][-1], "give": {"wood": 2}, "want": {"coin": 2}}, "offer"
        elif k == 3 and not v["asleep"] and sim.state["tick"] % 12 == 3:
            act, key = {"action": "work"}, None
        if act is not None and key:
            done[key] += 1
        bad += ck.step([{"kind": "act", **act}] if act else [])
    assert bad == [] and all(n > 0 for n in done.values()), (bad[:3], done)
    kinds = {(e.data["action"], e.data["why"]) for e in sim.events if e.kind == "receipt" and e.actor == me["id"]}
    assert ("buy_good", "bought good") in kinds and ("offer", "gave") in kinds, kinds
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()  # and from the log as a file holds it
