"""Engine 158 Lane F-C: the winter hearth (--hearth; Wave D 02-phase2-and-client-e157-blueprint.md §3.3, Wave F
01-engine-158-blueprint.md §1.1b, §1.2, §4.1-§4.4).

On a winter day at 18:00 each family burns one wood: its member not held by a player with the most (ties lowest id),
else the village shelf's, else its hearth goes cold and its home's midnight catch is `cold_home_pm` times the sick
stake's. From 17:00 a held body at home may light it first (light_hearth). At 23:50 on the days before and through
winter the chest stocks the shelf (wood, remedies) off the goods stall, one of the stall's buys (PC-7b); at 06:00 a
sick villager whose household holds no remedy and can't buy one takes one from the shelf; one adult a household lays
in the winter's wood on the harvest day (Trap 3). `winter_pm` and `healer_stipend` are off unless set. The stake is
off by default and in no preset, so a world without it is the world it was (test_world.py's goldens).
HELD_NOT_DONOR (F1.1b): a held body's food never feeds a dependant by rule.

The Checker holds every tick of the worlds here to the stake's rules (invariants._hearth_violations), and each mutant
below must be caught by it. Its meal ledger (invariants.MealLedger.see) reads a shelf buy's store_in as taking no food
(Lane F-I).
"""
import copy
import inspect
import json
import textwrap
from types import SimpleNamespace

import pytest

from asiimov import invariants, persist, run as run_cli, sim_economy, verbs
from asiimov.events import read_jsonl
from asiimov.inhabitant import progress, view
from asiimov.invariants import Checker
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import CIVIC, HEARTH, TICKS_PER_DAY, keyed_check
from asiimov.sim_economy import HEARTH_FROM, SHELF_GOODS, STIPEND_AT, Economy
from asiimov.sim_sickness import Sickness
from asiimov.world import CORE_V2, SANDBOX, WorldSpec, core_v2_stakes

DAY = TICKS_PER_DAY
HARVEST, WINTER = 4, 5  # the default year (yields [4, 4, 4, 4, 5, 0, 0]): day 4 the harvest, 5 and 6 winter
AT = HEARTH["at"]
DAYS = 7
KILLS = (3 * DAY + 143, HARVEST * DAY + 60, WINTER * DAY + 105, (WINTER + 1) * DAY + 36)  # H8's four kill points


def opts(**hearth):
    return {**core_v2_stakes(civic=True), "hearth": {**HEARTH, **hearth}}


def hearth_world(out, seed=31, agents=25, **hearth):
    run = persist.start(str(out), seed, agents, StubMind(), **opts(**hearth))
    run.log.close()
    return run.sim


def clone(sim):
    """A copy to step on its own: a life call's reply in flight is shared (a Future can't be copied)."""
    return copy.deepcopy(sim, {id(f): f for f in sim._lfut.values()})


class SceneIdle:
    """A scene's edits are not in its log, which the Checker's idle-turn recovery replays from genesis (an
    _IdleTurns world): in a scene that recovery takes the log as it stands, and a reconnect trigger is taken as the
    log has it (scene_reconnect). Both are the played world's to hold, every tick of it under the whole Checker."""

    def __init__(self, genesis):
        self.ready = {}

    def check(self, events, tick):
        self.events = events


def scene_reconnect(e, events, c):
    """invariants._reconnect_ok's bookkeeping, without its replayed candidates."""
    c["used"].add(e.data["cites"])
    c["day"][e.actor] = e.tick // TICKS_PER_DAY
    return True


def checked(sim, ticks, player=None) -> list[str]:
    """`ticks` steps of a scene under the Checker (SceneIdle): their violations."""
    chk, bad = Checker(sim), []
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(invariants, "_IdleTurns", SceneIdle)
        mp.setattr(invariants, "_reconnect_ok", scene_reconnect)
        for _ in range(ticks):
            acts = (player or {}).get(sim.state["tick"], [])
            chk.before(acts)
            sim.step(acts)
            bad += chk.after()
    return bad


def scene(base, tick):
    """`base` stepped on its own, unplayed and unchecked, to the start of `tick`."""
    sim = clone(base)
    while sim.state["tick"] < tick:
        sim.step([])
    return sim


def mutate(monkeypatch, cls, name, old, new):
    """`cls.name` with `old` in its source replaced by `new`: a mutant the Checker must catch."""
    fn = getattr(cls, name)
    src = textwrap.dedent(inspect.getsource(fn))
    assert src.count(old) == 1, (name, old)
    ns = {}
    exec(compile(src.replace(old, new), f"<mutant {name}>", "exec"), vars(inspect.getmodule(fn)), ns)
    monkeypatch.setattr(cls, name, ns[name])


def after(sim, n0, kind, **data):
    return [e for e in sim.events[n0:] if e.kind == kind and all(e.data.get(k) == v for k, v in data.items())]


def home(sim, wood: bool):
    """Who stands at home (not walking) on the tick about to run, with wood or without, its family's hearth unlit."""
    return [a["id"] for a in sim.state["agents"] if a["place"] == a["home"] and a["route"] is None
            and (a["inv"]["wood"] > 0) == wood and not sim._hearth_lit(a["family"])]


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """A seed-31 hearth world through its first winter (7 days), every tick under the Checker. The player's hands:
    on day 5 from 17:00 a body at home with wood lights its hearth, then tries again; on day 6 at 17:00 a body away
    from home tries, then one at home with no wood, held through the night's burn, and tries once it is past.
    `harvest` and `base`: the world unplayed as day 4 opens and as day 5's 06:00 does, for the scenes below."""
    sim = hearth_world(tmp_path_factory.mktemp("played"))
    chk, bad, player, picks, seen = Checker(sim), [], {}, {}, {}
    harvest = base = None
    while sim.state["tick"] < DAYS * DAY:
        t = sim.state["tick"]
        day, at = divmod(t, DAY)
        if t == HARVEST * DAY:
            harvest = clone(sim)
        if t == WINTER * DAY + 35:
            base = clone(sim)
        if day == WINTER and HEARTH_FROM <= at <= AT - 3 and "lit" not in picks and (c := home(sim, True)):
            x = picks["lit"] = c[0]
            picks["at"] = t
            player[t] = [{"kind": "possess", "agent": x}]
            player[t + 1] = player[t + 2] = [{"kind": "act", "action": "light_hearth"}]
        if t == picks.get("at", -9) + 1:  # held, before its act lands
            seen["before"] = view(sim, picks["lit"])["offer"], progress(sim, picks["lit"])["household"]
        if t == picks.get("at", -9) + 2:  # its hearth lit
            seen["after"] = view(sim, picks["lit"])["offer"], progress(sim, picks["lit"])["household"]
            fam = sim.state["families"][sim.state["agents"][picks["lit"]]["family"]]
            seen["notes"] = {m: [r for r in sim.state["agents"][m]["recent"] if r.endswith(" lit the hearth")]
                             for m in fam["members"] if sim.state["agents"][m]["place"] == fam["home"]}
        if day == WINTER + 1 and at == HEARTH_FROM:
            picks["away"] = y = next(a["id"] for a in sim.state["agents"] if a["place"] != a["home"])
            player[t] = [{"kind": "possess", "agent": y}]
            player[t + 1] = [{"kind": "act", "action": "light_hearth"}]
        if day == WINTER + 1 and at == HEARTH_FROM + 2:
            picks["bare"] = z = home(sim, False)[0]
            player[t] = [{"kind": "possess", "agent": z}]
            player[t + 1] = [{"kind": "act", "action": "light_hearth"}]
            player[t - at + AT + 1] = [{"kind": "act", "action": "light_hearth"}]
        acts = player.get(t, [])
        chk.before(acts)
        sim.step(acts)
        bad += chk.after()
    sim.finish()  # the log's end
    return SimpleNamespace(sim=sim, bad=bad, player=player, picks=picks, seen=seen, harvest=harvest, base=base)


# ------------------------------------------------------------------ off unless a new world asks
def test_the_hearth_is_off_unless_a_new_world_asks_for_it(tmp_path):
    assert "hearth" not in SANDBOX and "hearth" not in CORE_V2 and WorldSpec().hearth is False  # (a field, F-I)
    assert core_v2_stakes(civic=True)["hearth"] is None and core_v2_stakes(civic=True, hearth=True)["hearth"] == HEARTH
    run = persist.start(str(tmp_path / "plain"), 31, 25, StubMind(), **core_v2_stakes(civic=True))
    run.log.close()
    sim = run.sim
    assert "hearth" not in sim.state["stakes"] and "hearth" not in sim.state and set(sim.state["store"]) == {"food"}
    a = sim.state["agents"][0]
    assert not sim._hearth_offer(a) and sim._hearth_want(a) == 0 and sim._cold_catch(a["home"], 1) == 1
    assert sim._sick_chance(WINTER, sim.state["stakes"]["sick"]) == sim.state["stakes"]["sick"]["chance_pm"]
    assert "light_hearth" not in view(sim, 0)["offer"] and "wood" not in progress(sim, 0)["household"]
    assert sim_economy.HELD_NOT_DONOR is True  # F1.1b: on in Engine 158 (conftest's no_engine_158 sets it back)


def test_a_hearth_world_needs_civic_and_the_goods_stall(tmp_path):
    with pytest.raises(ValueError, match="hearth needs civic"):
        persist.start(str(tmp_path / "a"), 31, 25, StubMind(), **{**core_v2_stakes(), "hearth": dict(HEARTH)})
    with pytest.raises(ValueError, match="hearth needs goods with a stall"):
        persist.start(str(tmp_path / "b"), 31, 25, StubMind(), **{**core_v2_stakes(civic=True), "goods": None,
                                                                  "hearth": dict(HEARTH)})
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()  # refused before anything is written


def test_keyed_check_holds_the_hearth_stake_to_its_shape(played):
    stakes = played.sim.state["stakes"]
    assert keyed_check(stakes) is None and stakes["hearth"] == HEARTH
    shape = "hearth: at a tick of the day after"
    for bad in ({"at": HEARTH_FROM}, {"at": DAY - 1}, {"at": True}, {"chest_buy": 2}, {"winter_pm": 1001},
                {"cold_home_pm": -1}, {"lead_days": "2"}, {"healer_stipend": 1.5}, {"shelf": {"wood": 9}},
                {"shelf": {"wood": 9, "remedy": -1}}, {"extra": 1}):
        assert keyed_check({**stakes, "hearth": {**stakes["hearth"], **bad}}).startswith(shape), bad
    needs = "hearth: needs civic, the year and the goods stall with wood and remedies"
    assert keyed_check({**stakes, "civic": None}) == needs
    assert keyed_check({k: v for k, v in stakes.items() if k != "year"}) == needs
    assert keyed_check({**stakes, "goods": {k: v for k, v in stakes["goods"].items() if k != "stall"}}) == needs


def test_the_flag_reaches_genesis_through_the_launcher(tmp_path):
    out = tmp_path / "w"
    run_cli.main(["--core-v2", "--civic", "--hearth", "--agents", "25", "--seed", "31", "--days", "1",
                  "--out", str(out)])
    assert read_jsonl(str(out / "events.jsonl"))[0].data["population"]["stakes"]["hearth"] == HEARTH
    assert json.loads((out / "run.json").read_text())["hearth"] == HEARTH
    with pytest.raises(SystemExit, match="--hearth goes with --civic"):
        run_cli.main(["--core-v2", "--hearth", "--agents", "25", "--days", "1", "--out", str(tmp_path / "x")])
    assert not (tmp_path / "x").exists()
    plain = tmp_path / "plain"
    run_cli.main(["--core-v2", "--civic", "--agents", "25", "--seed", "31", "--days", "1", "--out", str(plain)])
    with pytest.raises(SystemExit, match="started without --hearth"):  # (its other flags are checked first, as ever)
        run_cli.main(["--resume", "--core-v2", "--civic", "--hearth", "--days", "2", "--out", str(plain)])


def test_light_hearth_is_a_player_goods_act():
    row = verbs.VERBS["light_hearth"]
    assert row["who"] == ("player",) and row["handler"] == "_do_light_hearth" and row["needs"] == verbs.BODY + ("home",)
    assert list(verbs.HEARTH_ACTS) == ["light_hearth"] and "light_hearth" in verbs.GOODS_ACTS
    assert set(row["reasons"]) == {"lit the hearth", "not at home", "already lit", "no wood", "not offered"}
    assert row["words"]["label"] == "Light the hearth (1 wood)"


def test_the_shelf_stocks_on_the_days_before_winter_and_through_it(played):
    sim, h = played.sim, played.sim.state["stakes"]["hearth"]
    assert [d for d in range(14) if sim._shelf_day(d, h)] == [3, 4, 5, 6, 10, 11, 12, 13]
    assert [d for d in range(14) if sim._shelf_day(d, {**h, "lead_days": 0})] == [4, 5, 6, 11, 12, 13]
    assert SHELF_GOODS == tuple(HEARTH["shelf"]) == ("wood", "remedy")


# ------------------------------------------------------------------ the played world, under the Checker
def test_the_played_world_keeps_every_rule_and_replays(played):
    sim = played.sim
    assert played.bad == []
    assert replay(sim.events).state_hash() == sim.state_hash() == sim.events[-1].data["hash"]
    kinds = {e.kind for e in sim.events}
    assert {"cold", "store_out"} & kinds and any(e.kind == "spent" and e.data.get("on") == "hearth" for e in sim.events)


def test_the_held_body_lights_its_hearth_and_the_burn_passes_it_by(played):
    sim, x = played.sim, played.picks["lit"]
    f = sim.state["agents"][x]["family"]
    acts = [e for e in sim.events if e.kind == "act" and e.data["action"] == "light_hearth"]
    receipts = [next(r for r in sim.events if r.kind == "receipt" and r.parents[:1] == [a.id]) for a in acts]
    assert [r.data["why"] for r in receipts] == ["lit the hearth", "already lit", "not at home", "no wood",
                                                "not offered"]
    lit, act = receipts[0], acts[0]
    spent = sim.events[lit.parents[1]]
    assert lit.parents == [act.id, spent.id] and lit.data == {"action": "light_hearth", "ok": True,
                                                              "why": "lit the hearth"}
    assert (spent.kind, spent.actor, spent.parents, spent.data) == ("spent", x, [act.id], {
        "goods": {"wood": 1}, "on": "hearth", "household": f})
    assert WINTER * DAY + HEARTH_FROM <= act.tick < WINTER * DAY + AT
    burn = WINTER * DAY + AT
    tonight = [e for e in sim.events if e.tick == burn and (e.kind == "cold" or e.kind == "spent"
                                                             and e.data.get("on") == "hearth")]
    assert f not in {e.data["household"] for e in tonight}  # lit already: the burn passes it by
    assert sorted(e.data["household"] for e in tonight) == sorted(
        g["id"] for g in sim.state["families"] if g["members"] and g["id"] != f)
    assert played.seen["notes"] and all(n for n in played.seen["notes"].values())


def test_the_inhabitant_is_offered_light_hearth_and_sees_its_household_warm(played):
    (offer0, house0), (offer1, house1) = played.seen["before"], played.seen["after"]
    x = played.picks["lit"]
    fam = played.sim.state["families"][played.sim.state["agents"][x]["family"]]["members"]
    assert offer0["light_hearth"] == [] and "light_hearth" not in offer1
    assert house0["warm_tonight"] is False and house1["warm_tonight"] is True
    assert house0["wood"] == house1["wood"] + 1 and house0["wood"] >= 1 and len(fam) >= 1
    assert progress(played.sim, x)["household"]["warm_tonight"] is None  # day 7: no winter tonight


def test_every_winter_night_each_family_is_warmed_once_or_goes_cold(played):
    sim = played.sim
    for day in (WINTER, WINTER + 1):
        lit = [e for e in sim.events if day * DAY + HEARTH_FROM <= e.tick <= day * DAY + AT
               and (e.kind == "cold" or e.kind == "spent" and e.data.get("on") == "hearth")]
        assert sorted(e.data["household"] for e in lit) == [f["id"] for f in sim.state["families"] if f["members"]]
    assert not [e for e in sim.events if (e.kind == "cold" or e.kind == "spent" and e.data.get("on") == "hearth")
                and not sim._winter(e.tick // DAY)]


def test_the_chest_buys_the_shelf_at_23_50_and_each_buy_is_one_of_the_stalls(played):
    sim, h = played.sim, played.sim.state["stakes"]["hearth"]
    buys = [e for e in sim.events if e.kind == "store_in" and "food" not in e.data]
    assert buys and all(e.tick % DAY == DAY - 1 and sim._shelf_day(e.tick // DAY, h) for e in buys)
    for e in buys:
        (g,) = [g for g in e.data if g in SHELF_GOODS]
        assert e.data["coin"] == e.data[g] * e.data["price"] and e.data["chest"] >= CIVIC["float"]
        assert e.data["store"] <= h["shelf"][g] and e.actor is None and e.origin == "rule"
        later = [p for p in sim.events if p.kind == "good_price" and p.data["good"] == g and p.id > e.id]
        if later and later[0].tick == e.tick:  # PC-7b: the price step the buy brings cites it
            assert e.id in later[0].parents
        steps = [p.id for p in sim.events[:e.id] if p.kind == "good_price" and p.data["good"] == g]
        dear = e.data["price"] > sim.state["stakes"]["goods"]["items"][g]["price"]
        assert e.parents == (steps[-1:] if dear else [])  # and it cites the price step in force, as a sale does
    assert {g for e in buys for g in e.data if g in SHELF_GOODS} == set(SHELF_GOODS)
    assert any(e.parents for e in buys)  # (seed 31: wood dear at 23:50 on day 5)


def test_one_adult_a_household_lays_in_the_winters_wood(played):
    """Trap 3: one buyer a household, the lowest-id grown member not held on a winter-stock trip, a second receipt of
    its step (Trap 4: the step's food buy is the other), and the agenda, slot and goods invariants hold (the
    Checker, every tick)."""
    sim = played.sim
    wood = [e for e in sim.events if e.kind == "receipt" and e.data["action"] == "stall_buy" and e.parents
            and sim.events[e.parents[0]].kind == "stock"]
    assert wood and all(e.tick // DAY == HARVEST for e in wood)
    assert {e.data["why"] for e in wood if e.data["ok"]} == {"bought"}  # the rule's word, not buy_at_stall's (Trap 1)
    fams = [sim.state["agents"][e.actor]["family"] for e in wood]
    assert len(fams) == len(set(fams))
    assert all(sim.state["agents"][e.actor]["role"] not in ("child", "elder") for e in wood)
    two = [e for e in wood if sum(1 for r in sim.events if r.kind == "receipt" and r.parents[:1] == e.parents[:1]) > 1]
    assert two  # the step's two receipts (Trap 4)


# ------------------------------------------------------------------ scenes, each a step under the Checker
def burn_scene(played):
    """Day 5 at 18:00: one family two members tied on wood, one whose only wood is in a held body's hands, one with
    none, one cold, a member of it away from home (the shelf holds two wood); every other family's first member holds
    one."""
    sim = scene(played.base, WINTER * DAY + AT)
    ag = sim.state["agents"]
    fams = [f for f in sim.state["families"]
            if len(f["members"]) >= 2 and any(ag[m]["role"] not in ("child", "elder") for m in f["members"])]
    tie, held, bare = fams[:3]
    cold = next(f for f in fams[3:] if any(ag[m]["place"] != f["home"] for m in f["members"]))
    for f in sim.state["families"]:
        for m in f["members"]:
            ag[m]["inv"]["wood"] = 0
        if f not in (tie, held, bare, cold) and f["members"]:
            ag[f["members"][0]]["inv"]["wood"] = 1
    ag[tie["members"][0]]["inv"]["wood"] = ag[tie["members"][1]]["inv"]["wood"] = 2
    h = held["members"][-1]
    ag[h]["inv"]["wood"] = 3
    sim.state["store"]["wood"] = 2
    return sim, SimpleNamespace(tie=tie, held=held, bare=bare, cold=cold, h=h), {
        WINTER * DAY + AT: [{"kind": "possess", "agent": h}]}


def test_the_burn_pays_from_the_most_wood_then_the_shelf_then_goes_cold(played):
    sim, f, player = burn_scene(played)
    ag, n0, day = sim.state["agents"], len(sim.events), WINTER
    assert checked(sim, 1, player) == []
    spent = {e.data["household"]: e for e in after(sim, n0, "spent", on="hearth")}
    assert spent[f.tie["id"]].actor == f.tie["members"][0] and spent[f.tie["id"]].parents == []
    for fam in (f.held, f.bare):
        free = [m for m in fam["members"] if m != f.h]
        (out,) = after(sim, n0, "store_out", household=fam["id"])
        assert out.actor == min(m for m in free if ag[m]["role"] not in ("child", "elder"))
        assert spent[fam["id"]].actor is None and spent[fam["id"]].parents == [out.id]
    assert ag[f.h]["inv"]["wood"] == 3  # no rule spends what a held body holds
    (cold,) = after(sim, n0, "cold")
    failed = [e for e in sim.events[:n0] if e.kind == "receipt" and e.data["action"] == "stall_buy"
              and not e.data["ok"] and e.parents and sim.events[e.parents[0]].kind == "stock"
              and ag[e.actor]["family"] == f.cold["id"]]
    assert cold.data == {"household": f.cold["id"], "members": f.cold["members"]}
    assert cold.parents == [failed[-1].id] if failed else cold.parents == []  # its harvest's failed wood buy
    assert any(ag[m]["place"] != f.cold["home"] for m in f.cold["members"])  # every member hears of it, wherever
    assert all(any(r.endswith("the hearth was cold tonight") for r in ag[m]["recent"]) for m in f.cold["members"])
    assert sim.state["store"]["wood"] == 0 and sim.state["hearth"]["cold"][str(f.cold["id"])] == day
    assert sim._cold_catch(f.cold["home"], day + 1) == HEARTH["cold_home_pm"] == 2
    assert sim._cold_catch(f.tie["home"], day + 1) == 1 and sim._cold_catch(f.cold["home"], day + 2) == 1
    for fam in sim.state["families"]:  # everyone else: the member with the most wood, ties by lowest id
        if fam["id"] in spent and spent[fam["id"]].parents == []:
            assert spent[fam["id"]].actor in fam["members"]


def test_a_cold_hearth_cites_its_households_failed_wood_buy(played):
    """The shelf empty: each household whose harvest wood buy the stall refused, and with no wood, goes cold citing
    that buy; every other household burns its own."""
    sim = scene(played.base, WINTER * DAY + AT)
    ag = sim.state["agents"]
    failed = {}
    for e in sim.events:
        if e.kind == "receipt" and e.data["action"] == "stall_buy" and not e.data["ok"] and e.parents \
                and sim.events[e.parents[0]].kind == "stock":
            failed[ag[e.actor]["family"]] = e.id
    assert failed  # (seed 31: the stall had none to sell one household on day 4)
    for f in sim.state["families"]:
        for m in f["members"]:
            ag[m]["inv"]["wood"] = 0
        if f["id"] not in failed and f["members"]:
            ag[f["members"][0]]["inv"]["wood"] = 1
    sim.state["store"]["wood"] = 0
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    assert {e.data["household"]: e.parents for e in after(sim, n0, "cold")} == {f: [i] for f, i in failed.items()}


BURN_MUTANTS = {
    "ties by highest id": ('key=lambda m: (ag[m]["inv"]["wood"], -m))', 'key=lambda m: (ag[m]["inv"]["wood"], m))',
                           "a hearth lit"),
    "a held body's wood": ("free = [m for m in members if not self._possessed(ag[m])]", "free = list(members)",
                           "a hearth lit"),
    "the shelf's wood named": ('self._emit("spent", "rule", None, {"goods": {"wood": 1}, "on": "hearth"',
                               'self._emit("spent", "rule", by, {"goods": {"wood": 1}, "on": "hearth"', "a hearth lit"),
    "cold beside a shelf's wood": ('elif store.get("wood", 0) >= 1:', 'elif store.get("wood", 0) >= 2:',
                                   "a cold hearth"),
    "cold unmarked": ('self._hearth_mark("cold", f, day)', "pass", "a cold hearth"),
}


@pytest.mark.parametrize("mutant", sorted(BURN_MUTANTS))
def test_the_checker_catches_a_burn_mutant(played, monkeypatch, mutant):
    old, new, why = BURN_MUTANTS[mutant]
    sim, _, player = burn_scene(played)
    mutate(monkeypatch, Economy, "_hearth", old, new)
    bad = checked(sim, 1, player)
    assert any(why in b for b in bad), bad


def stipend_scene(played, chest_above):
    sim = scene(played.base, WINTER * DAY + STIPEND_AT)
    sim.state["stakes"]["hearth"]["healer_stipend"] = 18
    sim.state["chest"] = CIVIC["float"] + chest_above
    return sim, [a["id"] for a in sim.state["agents"] if a["role"] == "healer"]


def test_the_chest_pays_each_well_healer_its_stipend_above_its_float(played):
    assert STIPEND_AT == AT  # (the burn's tick too: both rules are at work in this step)
    sim, healers = stipend_scene(played, 25)
    assert len(healers) >= 2
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    paid = [(e.actor, e.data) for e in after(sim, n0, "produce", **{"for": "healer"})]
    assert paid == [(healers[0], {"coin": 18, "from": "chest", "for": "healer"}),
                    (healers[1], {"coin": 7, "from": "chest", "for": "healer"})]
    sim, healers = stipend_scene(played, 100)
    sim._make_sick(sim.state["agents"][healers[0]], [])
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    assert [e.actor for e in after(sim, n0, "produce", **{"for": "healer"})] == healers[1:]


@pytest.mark.parametrize("mutant", ["a sick healer", "past the float"])
def test_the_checker_catches_a_stipend_mutant(played, monkeypatch, mutant):
    sim, healers = stipend_scene(played, 25)
    if mutant == "a sick healer":
        sim._make_sick(sim.state["agents"][healers[0]], [])
        mutate(monkeypatch, Economy, "_stipend", 'if a["role"] != "healer" or str(a["id"]) in ill:',
               'if a["role"] != "healer":')
    else:
        mutate(monkeypatch, Economy, "_stipend", 'max(0, self.state["chest"] - civic["float"])', 'self.state["chest"]')
    bad = checked(sim, 1)
    assert any("stipends" in b for b in bad), bad


def dose_scene(played, held_by_house=0, can_buy=False, held=False):
    """Day 6 at 06:00: a villager falls sick (a forced case, after the household's doses), its household holding
    `held_by_house` remedies; the goods stall has none unless it `can_buy` (and then it holds the price). `held`: the
    player takes the villager's body as the step opens. With the player's hands for the step (None, or the possess)."""
    tick = (WINTER + 1) * DAY + 36
    sim = scene(played.base, tick)
    ag, sk = sim.state["agents"], sim.state["sick"]
    fam = next(f for f in sim.state["families"] if len(f["members"]) >= 2 and not any(
        str(m) in sk["ill"] or str(m) in sk["immune"] for m in f["members"]))
    s, mate = fam["members"][0], fam["members"][1]
    cures = [g for g, row in sim.state["stakes"]["goods"]["items"].items() if row["use"] == "sick"]
    for m in fam["members"]:
        for g in cures:
            ag[m]["inv"][g] = 0
    ag[mate]["inv"]["remedy"] = held_by_house
    sim.state["goods_stall"]["remedy"]["stock"] = 3 if can_buy else 0
    if can_buy:
        ag[s]["inv"]["coin"] = max(ag[s]["inv"]["coin"], sim._good_price("remedy"))
    sim.state["store"]["remedy"] = 2
    sim.state["stakes"]["sick"]["cases"] = [[tick, s]]
    return sim, s, ({tick: [{"kind": "possess", "agent": s}]} if held else None)


def test_a_sick_villager_with_no_remedy_in_reach_takes_one_from_the_shelf(played):
    sim, s, _ = dose_scene(played)
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    (out,) = after(sim, n0, "store_out", why="sick")
    (sick,) = after(sim, n0, "sick", agent=s)
    assert (out.actor, out.parents, out.data) == (s, [sick.id], {"remedy": 1, "why": "sick", "to": s, "store": 1})
    (dose,) = [e for e in sim.events[n0:] if e.kind == "spent" and out.id in e.parents]
    assert (dose.actor, dose.parents, dose.data) == (s, [sick.id, out.id], {"goods": {"remedy": 1}, "on": "sick"})
    assert sim.state["store"]["remedy"] == 1 and str(s) in sim.state["sick"]["dosed"]
    assert any(r.endswith("took a remedy from the village shelf") for r in sim.state["agents"][s]["recent"])
    for kw in ({"held_by_house": 1}, {"can_buy": True}):  # in reach: the shelf keeps its remedy
        sim, s, _ = dose_scene(played, **kw)
        n0 = len(sim.events)
        assert checked(sim, 1) == []
        assert not after(sim, n0, "store_out", why="sick") and sim.state["store"]["remedy"] == 2
    sim, s, player = dose_scene(played, held=True)  # held: no rule hands it a remedy (take_remedy is the player's)
    n0 = len(sim.events)
    assert checked(sim, 1, player) == []
    assert str(s) in sim.state["sick"]["ill"] and not after(sim, n0, "store_out", why="sick", to=s)


DOSE_MUTANTS = {
    "the household holds one": ({"held_by_house": 1}, "if any(ag[m][\"inv\"][g] > 0", "if False and any(ag[m][\"inv\"][g] > 0"),
    "it could buy one": ({"can_buy": True}, 'if self.state["goods_stall"]["remedy"]["stock"] > 0 and (',
                         'if False and self.state["goods_stall"]["remedy"]["stock"] > 0 and ('),
    "a held body": ({"held": True}, 'if aid in sk.get("dosed", {}) or self._possessed(a):',
                    'if aid in sk.get("dosed", {}):'),
}


@pytest.mark.parametrize("mutant", sorted(DOSE_MUTANTS))
def test_the_checker_catches_a_shelf_dose_mutant(played, monkeypatch, mutant):
    kw, old, new = DOSE_MUTANTS[mutant]
    sim, _, player = dose_scene(played, **kw)
    mutate(monkeypatch, Sickness, "_shelf_dose", old, new)
    bad = checked(sim, 1, player)
    assert any("shelf draw" in b for b in bad), bad


def shelf_scene(played, units_above):
    """Day 5 at 23:50: the shelf empty, the stall with four wood, the chest `units_above` a wood over its float."""
    sim = scene(played.base, WINTER * DAY + DAY - 1)
    sim.state["store"].update(wood=0, remedy=0)
    sim.state["goods_stall"]["wood"]["stock"] = 4
    sim.state["chest"] = CIVIC["float"] + units_above * sim._good_price("wood")
    return sim


def test_the_chest_buys_what_the_shelf_has_room_for_and_it_can_pay_above_its_float(played):
    sim = shelf_scene(played, 1)
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    (buy,) = after(sim, n0, "store_in")
    assert buy.data["wood"] == 1 and buy.data["chest"] == CIVIC["float"] and sim.state["store"]["wood"] == 1
    assert buy.id in sim.state["goods_stall"]["wood"]["buys"]
    sim = shelf_scene(played, 100)
    n0 = len(sim.events)
    assert checked(sim, 1) == []
    got = {g: e.data[g] for e in after(sim, n0, "store_in") for g in SHELF_GOODS if g in e.data}
    assert got["wood"] == 4 and sim.state["goods_stall"]["wood"]["stock"] == 0  # all the stall holds
    assert [g for e in after(sim, n0, "store_in") for g in SHELF_GOODS if g in e.data][0] == "wood"


@pytest.mark.parametrize("mutant", ["no stall buy", "past the float", "no price cause"])
def test_the_checker_catches_a_shelf_buy_mutant(played, monkeypatch, mutant):
    sim = shelf_scene(played, 1)
    if mutant == "no stall buy":  # PC-7b
        mutate(monkeypatch, Economy, "_shelf_buy", 'self._goods_stall_moved(g, "buys", rid)', "pass")
    elif mutant == "no price cause":  # (wood dear at 23:50 on day 5: its buy cites the step in force)
        assert sim._good_price_cause("wood")
        mutate(monkeypatch, Economy, "_shelf_buy", "self._good_price_cause(g))", "[])")
    else:
        mutate(monkeypatch, Economy, "_shelf_buy", 'max(0, self.state["chest"] - civic["float"]) // price',
               'self.state["chest"] // price')
    bad = checked(sim, 1)
    assert any("shelf buy" in b for b in bad), bad


def window_scene(played):
    """Day 5 at 16:00, before light_hearth's window: a body at home given a wood, held, and its act."""
    t = WINTER * DAY + HEARTH_FROM - 6
    sim = scene(played.base, t)
    x = home(sim, False)[0]
    sim.state["agents"][x]["inv"]["wood"] = 1
    return sim, x, {t: [{"kind": "possess", "agent": x}], t + 1: [{"kind": "act", "action": "light_hearth"}]}


def test_light_hearth_before_17_00_is_not_offered(played, monkeypatch):
    sim, x, player = window_scene(played)
    n0 = len(sim.events)
    assert checked(sim, 2, player) == []
    (r,) = after(sim, n0, "receipt", action="light_hearth")
    assert r.data["why"] == "not offered" and sim.state["agents"][x]["inv"]["wood"] == 1
    sim, x, player = window_scene(played)
    mutate(monkeypatch, Economy, "_do_light_hearth", "not HEARTH_FROM <= tick % TICKS_PER_DAY < h[\"at\"]",
           "not 0 <= tick % TICKS_PER_DAY < h[\"at\"]")
    bad = checked(sim, 2, player)
    assert any("a hearth lit" in b for b in bad), bad


def test_the_checker_catches_a_household_laying_in_wood_twice(played, monkeypatch):
    """Trap 3's mutant: every grown member on a winter-stock trip buys while the household is short (a first buy
    the empty stall refused leaves it short)."""
    sim = clone(played.harvest)
    sim.state["goods_stall"]["wood"]["stock"] = 0
    good = clone(sim)
    assert checked(good, DAY) == []
    mutate(monkeypatch, Economy, "_hearth_want",
           'if buyer != a["id"] or self.state.get("hearth", {}).get("stocked", {}).get(str(f)) == day:',
           'if a["role"] in ("child", "elder"):')
    bad = checked(sim, DAY)
    assert any("a household's winter wood" in b for b in bad), bad


HARVEST_MUTANTS = {  # Lane F-I: the harvest's wood buy, held by the Checker to its buyer, its count and its word
    "the player's word": ("_stall_buy", '"bought good" if action == "buy_at_stall" else "bought"',
                          '"bought" if units is None else "bought good"'),
    "the highest id buys": ("_hearth_want", "buyer = min((m for m in free", "buyer = max((m for m in free"),
    "a wood too many": ("_hearth_want", "return max(0, winter - sum(", "return max(0, winter + 1 - sum("),
}


@pytest.mark.parametrize("mutant", sorted(HARVEST_MUTANTS))
def test_the_checker_catches_a_harvest_wood_mutant(played, monkeypatch, mutant):
    """The household's winter wood is bought by its lowest-id grown member not held with a winter-stock order today,
    the winter's days of burning less what its members not held have (as far as its coin and the stall go), and its
    receipt says the rule's "bought" (Wave F Trap 1: "bought good" is the player's buy_at_stall)."""
    name, old, new = HARVEST_MUTANTS[mutant]
    sim = clone(played.harvest)
    mutate(monkeypatch, Economy, name, old, new)
    bad = checked(sim, DAY)
    assert any("a household's winter wood" in b for b in bad), bad


def test_every_receipt_of_the_played_world_carries_a_reason_its_row_lists(played):
    """As test_verbs.py holds its worlds: each receipt's `why` is one its verb's row lists for who made the act."""
    sim, seen = played.sim, set()
    for e in sim.events:
        if e.kind == "receipt":
            seen.add((e.data["action"], e.data["why"], "player" if sim.events[e.parents[0]].origin == "player"
                      else "mind"))
    assert [s for s in seen if s[0] in verbs.VERBS and s[1] not in verbs.reasons(s[0], s[2])] == []
    assert {("stall_buy", "bought", "mind"), ("light_hearth", "lit the hearth", "player")} <= seen


def test_light_hearth_away_from_home_is_refused(played, monkeypatch):
    """Day 5 at 17:00, light_hearth's window open: a body away from home, given a wood and held, tries it ("not at
    home"); the Checker (presence_violations) holds a hearth lit by hand to the body's home."""
    def away():
        t = WINTER * DAY + HEARTH_FROM
        sim = scene(played.base, t)
        x = next(a["id"] for a in sim.state["agents"] if a["place"] != a["home"] and a["route"] is None)
        sim.state["agents"][x]["inv"]["wood"] = 1
        return sim, x, {t: [{"kind": "possess", "agent": x}], t + 1: [{"kind": "act", "action": "light_hearth"}]}
    sim, x, player = away()
    n0 = len(sim.events)
    assert checked(sim, 2, player) == []
    (r,) = after(sim, n0, "receipt", action="light_hearth")
    assert r.data["why"] == "not at home" and sim.state["agents"][x]["inv"]["wood"] == 1
    sim, x, player = away()
    mutate(monkeypatch, Economy, "_do_light_hearth", 'if a["place"] != a["home"]:', "if False:")
    bad = checked(sim, 2, player)
    assert any("away from its home" in b for b in bad), bad


def test_winter_pm_sets_the_chance_case_on_winter_days(played):
    sim, cfg = clone(played.base), played.base.state["stakes"]["sick"]
    assert sim._sick_chance(WINTER, cfg) == cfg["chance_pm"]  # 0: the sick stake's own
    sim.state["stakes"]["hearth"]["winter_pm"] = 450
    assert [sim._sick_chance(d, cfg) for d in (HARVEST, WINTER, WINTER + 1, WINTER + 2)] == [
        cfg["chance_pm"], 450, 450, cfg["chance_pm"]]


def test_the_06_00_chance_case_reads_winter_pm_on_a_winter_day(played):
    """Day 5 at 06:00, the keyed draw under the sick stake's chance_pm (seed 31: 179 of 300): winter_pm, where set, is
    the winter day's chance in its place, so at the draw no case falls and one over it the keyed pick falls sick."""
    base, d = played.base, WINTER
    r = base.rng.at("sick-chance", d, 0, 999)
    adults = [a["id"] for a in base.state["agents"] if a["role"] not in ("child", "elder")]
    x = adults[base.rng.at("sick-pick", d, 0, len(adults) - 1)]
    assert 0 < r < base.state["stakes"]["sick"]["chance_pm"]  # the sick stake's own chance would make the case
    for pm, falls in ((r, False), (r + 1, True)):
        sim = scene(base, d * DAY + 36)
        sim.state["stakes"]["hearth"]["winter_pm"] = pm
        assert str(x) not in sim.state["sick"]["ill"] and str(x) not in sim.state["sick"]["immune"]
        n0 = len(sim.events)
        assert checked(sim, 1) == []
        case = [e for e in after(sim, n0, "sick", agent=x) if e.origin == "chance" and "near" not in e.data]
        assert bool(case) == falls and all(e.parents == [] for e in case)


def test_a_cold_homes_midnight_catch_is_cold_home_pm_times_the_sick_stakes(played):
    """Day 6 at midnight, a villager sick at home among its household: its home's catch is the sick stake's
    catch_home_pm, times the hearth stake's cold_home_pm (2) where its hearth went cold last night (Wave D PC-6). Each
    housemate's draw is keyed (catch:<id>, the tick), so the scene sets the catch where the two differ."""
    t = (WINTER + 1) * DAY
    sim0 = scene(played.base, t)
    ag, sk = sim0.state["agents"], sim0.state["sick"]
    fam = next(f for f in sim0.state["families"] if sum(str(m) in sk["ill"] for m in f["members"]) == 1
               and all(ag[m]["place"] == f["home"] for m in f["members"]) and len(f["members"]) >= 2)
    draws = {m: sim0.rng.at(f"catch:{m}", t, 0, 999) for m in fam["members"]
             if str(m) not in sk["ill"] and str(m) not in sk["immune"]}
    p, cpm = min(draws.values()) // 2 + 1, HEARTH["cold_home_pm"]  # one housemate caught at twice it, not at once
    want = {k: {m for m, r in draws.items() if r < p * k} for k in (1, cpm)}
    assert cpm == 2 and want[1] != want[cpm]
    for cold, k in ((False, 1), (True, cpm)):
        sim = clone(sim0)
        sim.state["stakes"]["sick"]["catch_home_pm"] = p
        marks = sim.state.setdefault("hearth", {}).setdefault("cold", {})
        if cold:
            marks[str(fam["id"])] = WINTER  # its hearth cold last night
        else:
            marks.pop(str(fam["id"]), None)
        n0 = len(sim.events)
        assert checked(sim, 1) == []
        assert {e.actor for e in after(sim, n0, "sick", place=fam["home"])} == want[k], (cold, p, draws)


def test_a_held_body_never_feeds_a_dependant_by_rule(played, monkeypatch):
    """F1.1b: a child or elder with no food eats from its household, never from the held body; with HELD_NOT_DONOR
    off (Engine 157, no_engine_158) the held body, carrying the most, fed it."""
    def setup():
        sim = clone(played.base)
        ag = sim.state["agents"]
        fam = next(f for f in sim.state["families"] if len(f["members"]) >= 3
                   and any(ag[m]["role"] in ("child", "elder") for m in f["members"]))
        dep = next(m for m in fam["members"] if ag[m]["role"] in ("child", "elder"))
        held, other = [m for m in fam["members"] if m != dep][:2]
        for m in fam["members"]:
            ag[m]["inv"]["food"] = 0
        ag[held]["inv"]["food"], ag[other]["inv"]["food"] = 5, 3
        sim._player({"kind": "possess", "agent": held})
        ag[dep]["needs"]["hunger"] = 600
        return sim, ag, dep, held, other
    sim, ag, dep, held, other = setup()
    sim._eat(ag[dep])
    assert sim.events[-1].kind == "eat" and sim.events[-1].data == {"household": other}
    assert (ag[held]["inv"]["food"], ag[other]["inv"]["food"]) == (5, 2)
    monkeypatch.setattr(sim_economy, "HELD_NOT_DONOR", False)
    sim, ag, dep, held, other = setup()
    sim._eat(ag[dep])
    assert sim.events[-1].data == {"household": held} and ag[held]["inv"]["food"] == 4


# ------------------------------------------------------------------ AGENTS.md: resume writes the same bytes
@pytest.fixture(scope="module")
def resume_ref(tmp_path_factory, played):
    out = tmp_path_factory.mktemp("ref")
    ref = persist.start(str(out), 31, 25, StubMind(), player=played.player, snapshot_every=50, days=DAYS, **opts())
    ref.advance(DAYS * DAY)
    ref.finish()
    return out, ref.sim.state_hash()


@pytest.mark.parametrize("kill", KILLS)
def test_a_hearth_world_resumed_after_a_crash_writes_the_same_bytes(tmp_path, resume_ref, played, kill):
    from test_persist import Dies
    ref, h = resume_ref
    crash = persist.start(str(tmp_path), 31, 25, Dies(kill), player=played.player, snapshot_every=50, days=DAYS,
                          **opts())
    with pytest.raises(RuntimeError, match="server gone"):
        crash.advance(DAYS * DAY)
    crash.log.close()
    assert kill <= crash.sim.state["tick"] < DAYS * DAY
    resumed = persist.resume(str(tmp_path), StubMind(), snapshot_every=50)
    resumed.advance(DAYS * DAY)
    resumed.finish()
    assert (tmp_path / "events.jsonl").read_bytes() == (ref / "events.jsonl").read_bytes()
    assert resumed.sim.state_hash() == h == replay(read_jsonl(str(ref / "events.jsonl"))).state_hash()
