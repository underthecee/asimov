"""aim_on (Core 1, bars 2 and 3; Steering 2026-12-11 17:33Z, plan/three-cores-steering.md): under the living stake's
triggers "wants" with the row `aim_on`, an intention may name the side of the ledger it is about ("what I owe NAME",
"what NAME owes me"), offered only where the ledger holds that side, chosen by the mind and never read from its words.
Once nothing is owed on that side, whatever closed it, the engine ends the intention "settled" at the tick's end,
citing the `kept` or `mended` that cleared it, and notes it in the holder's day. A part payment or a breach ends
nothing. Paid run 1's wants worlds held 9 of 15 intentions about a debt past the debt, and 5 gives to the one paid
followed (results/raw/mind/aims-outlive-debts/). A world without the row is the engine before it but the name."""
import collections
import re

from asiimov import sim as S
from asiimov.invariants import Checker
from asiimov.llm import schema_for
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY as D, Sim
from asiimov.sim_living import LIVING_AIM_ON, MINE, THEIRS, how, living_check, living_stake
from test_living import Turns, through_json
from test_relay import stakes as relay_stakes

SIDE = re.compile(r"^what I owe (?P<mine>.+)$|^what (?P<theirs>.+) owes me$")


def village(seed=3, n=40, mind=None, aim_on=True):
    """A village with promises between villagers and the layer under "wants", no player."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), "contracts": {"propose": 1, "between": 1}, "meet": dict(S.MEET),
                     "living": living_stake(pop, seed, 0, "wants", aim_on=aim_on)}
    return Sim(seed, n, mind if mind is not None else Turns(naming), genesis=pop)


def naming(req):
    """A turn that, offered a side, sets an intention about the person the first side names, on that side."""
    on = req.view["life"].get("aim_on")
    if not on:
        return {}
    m = SIDE.match(on[0])
    return {"aim_who": m.group("mine") or m.group("theirs"), "aim": "see this debt through", "aim_on": on[0]}


def run(sim, days, check=True):
    chk = Checker(sim)
    for _ in range(days * D):
        bad = chk.step([])
        if check:
            assert bad == [], bad
    return sim


def test_the_row_comes_only_with_wants_and_is_checked():
    pop = generate_population(3, 20)
    on = living_stake(pop, 3, 0, "wants", aim_on=True)
    assert on["aim_on"] == 1 and living_check(on) is None
    assert "aim_on" not in living_stake(pop, 3, 0, "wants") and "aim_on" not in living_stake(pop, 3, 0, "both", aim_on=True)
    assert living_check({**living_stake(pop, 3, 0, "both"), **LIVING_AIM_ON}) is not None, "only with wants"
    assert living_check({**on, "aim_on": 2}) is not None
    assert "aim_on" not in how("turn", False, True, False) and "aim_on" not in how("turn", False, True, False, [])
    said = how("turn", False, True, False, ["what I owe Rine Tal", "what Ola Ben owes me"])
    assert '"aim_on":"what I owe Rine Tal|what Ola Ben owes me|none"' in said
    assert "- aim_on: if that aim is about what is owed between you and them, which side it is about; else none. " \
           "Once nothing is owed on that side, the aim ends." in said


def test_a_turn_offers_only_the_sides_the_ledger_holds_and_an_intention_keeps_the_side_it_named():
    mind = Turns(naming)
    sim = run(village(mind=mind), 2)
    turns = mind.of("turn")
    offered = [r for r in turns if r.view["life"].get("aim_on")]
    assert offered and len(offered) < len(turns), "offered only where the ledger holds a side"
    for r in turns:
        on = r.view["life"].get("aim_on")
        props = schema_for(r)["properties"]
        if on:
            assert props["aim_on"]["enum"] == [*on, "none"] and all(SIDE.match(x) for x in on)
            assert '"aim_on":"' + "|".join([*on, "none"]) + '"' in r.prompt
        else:
            assert "aim_on" not in props and "aim_on" not in r.prompt
    aims = [e for e in sim.events if e.kind == "life" and "aim" in e.data]
    sided = [e for e in aims if "on" in e.data["aim"]]
    assert sided and {e.data["aim"]["on"] for e in sided} <= {MINE, THEIRS}
    names = {a["id"]: a["name"] for a in sim.state["agents"]}
    for e in sided:  # the side kept is the one its turn named, about the person it named
        x, turn = e.data["aim"], sim.events[e.parents[0]]
        want = f"what I owe {names[x['who']]}" if x["on"] == MINE else f"what {names[x['who']]} owes me"
        assert want in turn.mind["raw_output"]


def test_an_intention_ends_settled_once_its_side_is_clear_citing_what_cleared_it_and_its_holder_is_told():
    sim = run(village(), 3)
    ev, names = sim.events, {a["id"]: a["name"] for a in sim.state["agents"]}
    sets = {e.id: e for e in ev if e.kind == "life" and "aim" in e.data}
    ends = [e for e in ev if e.kind == "life" and e.data.get("aim_end", {}).get("why") == "settled"]
    assert ends
    for e in ends:
        x, aim = e.data["aim_end"], sets[e.data["aim_end"]["set"]].data["aim"]
        by, to = (e.actor, x["who"]) if x["on"] == MINE else (x["who"], e.actor)
        cl = ev[e.parents[0]]
        assert x["on"] == aim["on"] and cl.kind in ("kept", "mended") and cl.actor == by and cl.id > x["set"]
        assert (cl.data["to"] if cl.kind == "kept" else ev[cl.data["breach"]].data["to"]) == to
        n = names[x["who"]]
        note = (f"I owe {n} nothing now" if x["on"] == MINE else f"{n} owes me nothing now") \
            + f"; I no longer mean to: {aim['do']}"
        held = sim.state["agents"][e.actor]
        assert any(note in line for line in held["recent"] + [p["text"] for p in held["episodes"]]) \
            or e.tick // D < sim.state["tick"] // D - 1, "the end is never silent"
        later = [t for t in ev[e.id:] if t.kind == "trigger" and t.actor == e.actor and t.data.get("cites") == x["set"]]
        assert later == [], "it wakes its holder no more"


def test_a_breach_on_its_side_ends_nothing_the_debt_still_stands():
    sim = run(village(seed=18), 3)
    ev = sim.events
    sided = {e.id: e for e in ev if e.kind == "life" and "on" in e.data.get("aim", {})}
    ended = {e.data["aim_end"]["set"]: e for e in ev if e.kind == "life" and "aim_end" in e.data}
    seen = 0
    for sid, s in sided.items():
        x, end = s.data["aim"], ended.get(sid)
        by, to = (s.actor, x["who"]) if x["on"] == MINE else (x["who"], s.actor)
        stop = end.id if end is not None else len(ev)
        for b in (e for e in ev[sid:stop] if e.kind == "breach" and e.actor == by and e.data["to"] == to
                  and e.data.get("owed")):
            seen += 1
            assert end is None or end.data["aim_end"]["why"] != "settled" or ev[end.parents[0]].id > b.id
    assert seen, "the run holds a breach on a named side"


def test_the_checker_reads_an_intention_left_on_a_clear_side_and_a_settled_end_that_cites_the_wrong_event(monkeypatch):
    sim = village()
    monkeypatch.setattr(sim, "_aims_scan", lambda: None)
    chk, bad = Checker(sim), []
    while not bad and sim.state["tick"] < 3 * D:
        bad = chk.step([])
    assert any("an intention held on a side of the ledger the log has clear" in x for x in bad), bad
    sim = village()
    monkeypatch.setattr(sim, "_side_cleared", lambda *a: None)
    chk, bad = Checker(sim), []
    while not bad and sim.state["tick"] < 3 * D:
        bad = chk.step([])
    assert any("an intention ended" in x and "'why': 'settled'" in x and "as the log doesn't give" in x for x in bad), bad


def test_a_wants_world_without_the_row_never_offers_a_side_and_a_world_with_it_replays(tmp_path):
    mind = Turns(naming)
    sim = run(village(mind=mind, aim_on=False), 2)
    assert not [r for r in mind.of("turn") if "aim_on" in r.prompt or r.view["life"].get("aim_on")]
    assert not [e for e in sim.events if e.kind == "life" and ("on" in e.data.get("aim", {}) or "on" in e.data.get("aim_end", {}))]
    keyed = run(village(), 2)
    assert collections.Counter(e.data["aim_end"]["why"] for e in keyed.events
                               if e.kind == "life" and "aim_end" in e.data)["settled"]
    keyed.finish()
    through_json(keyed, tmp_path)
