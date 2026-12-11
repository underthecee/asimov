"""The Checker's presence rule and a villager at work on a source (make work real, engine 96). The engine stands such a
villager at a spot beside its source and judges reach to a player's body from there (Sim.pos, Sim._source_spot); the
spot comes from the source's own list of those at work, which no event records. The Checker's Bodies rebuilds
positions from the log, so for a villager at work at a place with sources it takes the tiles it may stand on: its
slot, or a spot of one of the place's sources. Found by the balance search's greedy woodcutter (seed 1, 25 villagers:
a woodcutter at its tree met the body one tick into its walk away; the Checker read 4 tiles between them)."""
from asiimov.events import Event
from asiimov.invariants import Bodies, presence_violations
from asiimov.worldmap import REACH, near, own_tiles, place_at, slot

from test_goods_work import NOON, trees, world


def at_a_tree(seed=1):
    """A work world with a woodcutter at work on a tree, standing at a spot that is not within reach of its slot.
    (sim, the woodcutter, the tree, someone else to be the held body)."""
    sim = world(seed, 25)
    sim.run_until(NOON)
    for _ in range(200):
        for w in sim.state["agents"]:
            r = sim.source(w.get("src"))
            if w["role"] == "woodcutter" and w["activity"] == "work" and r is not None and w["route"] is None \
                    and sim._source_spot(w) is not None \
                    and not near(sim.tile(w), slot(own_tiles(sim.map, w["place"]), w["id"]), REACH + 1):
                other = next(a for a in sim.state["agents"] if a["role"] == "guard")
                return sim, w, r, other
        sim.step()
    raise AssertionError("no woodcutter at a spot away from its slot")


def meet(sim, w, held):
    return Event(len(sim.events), sim.state["tick"], "meet", "rule", w["id"], {"with": held["id"], "place": w["place"]}, [])


def gift(sim, w, held):
    """The held body's coin handed to `w`: a hand-over, read by the same reach rule."""
    return Event(len(sim.events), sim.state["tick"], "receipt", "rule", held["id"],
                 {"action": "give_coin", "ok": True, "why": "gave", "to": w["id"], "coin": 1}, [])


def line(sim, w, held):
    """A line the held body says to `w`."""
    return Event(len(sim.events), sim.state["tick"], "receipt", "rule", held["id"],
                 {"action": "say", "ok": True, "why": "said", "to": w["id"]}, [])


def read(sim, w, other, tile, event=meet, kind=None):
    """The presence rule's reading of one event between woodcutter `w` and `other`, held and standing in the open
    on `tile`. (bodies, where, violations)."""
    bodies, where = Bodies(sim), {a["id"]: a["place"] for a in sim.state["agents"]}
    bodies.held, bodies.at[other["id"]], where[other["id"]] = other["id"], list(tile), None
    bodies.routes.pop(other["id"], None)
    if kind is not None:
        bodies.kind = {**bodies.kind, w["id"]: kind}
    return bodies, where, presence_violations([event(sim, w, other)], 0, where, bodies)


def test_a_body_in_the_open_reaches_a_woodcutter_at_its_spot_by_the_tree():
    """The found case: the engine stands the woodcutter beside its tree and the body one tile from it."""
    sim, w, tree, other = at_a_tree()
    spot = sim.tile(w)
    assert spot == sim._source_spot(w) and near(spot, tree["at"], 1)
    for event in (meet, gift, line):  # every rule that reads reach reads the same position
        bodies, where, bad = read(sim, w, other, tree["at"], event)
        assert bad == [], event.__name__
    assert spot in bodies.stands(w["id"], where)
    assert bodies.tile(w["id"], where) == slot(own_tiles(sim.map, w["place"]), w["id"])  # its one tile is still its slot


def test_one_tile_beyond_every_accepted_spot_is_flagged():
    sim, w, tree, other = at_a_tree()
    bodies = Bodies(sim)
    stands = bodies.stands(w["id"], {w["id"]: w["place"]})
    spot = sim.tile(w)
    ring = [[spot[0] + dx, spot[1] + dy] for dx in range(-REACH - 1, REACH + 2) for dy in range(-REACH - 1, REACH + 2)
            if max(abs(dx), abs(dy)) == REACH + 1]
    beyond = [t for t in ring if not any(near(t, s, REACH) for s in stands)]
    assert beyond  # a tile one past the woodcutter's reach that no accepted spot reaches either
    for event in (meet, gift, line):
        assert read(sim, w, other, beyond[0], event)[2] != [], event.__name__


def test_a_spot_of_a_source_that_is_not_its_trades_is_flagged():
    """The log names no source a villager works now (a `made` names the one whose unit it just finished), so the
    bound is its own trade's kind of source at its place: beside a tree, one whose trade works plots is on its slot."""
    sim, w, tree, other = at_a_tree()
    assert read(sim, w, other, tree["at"])[2] == []
    for event in (meet, gift, line):
        bodies, where, bad = read(sim, w, other, tree["at"], event, kind="plot")
        assert bad != [] and bodies.stands(w["id"], where) == [bodies.tile(w["id"], where)]
    bodies = Bodies(sim)
    assert bodies.kind[w["id"]] == "tree" and set(bodies.spots) == {("woods", "tree"), ("field", "plot")}
    assert all(k is None for i, k in bodies.kind.items() if sim.state["agents"][i]["role"] not in ("woodcutter", "farmer"))


def test_only_one_at_work_may_stand_at_a_spot():
    sim, w, tree, other = at_a_tree()
    bodies, where = Bodies(sim), {a["id"]: a["place"] for a in sim.state["agents"]}
    assert len(bodies.stands(w["id"], where)) > 1
    idle = next(a for a in sim.state["agents"] if a["activity"] != "work" and a["place"] is not None and a["route"] is None)
    assert bodies.stands(idle["id"], where) == [bodies.tile(idle["id"], where)]
    bodies.see(Event(0, sim.state["tick"], "activity", "rule", w["id"], {"activity": "rest", "place": w["place"]}, []), where)
    assert bodies.stands(w["id"], where) == [bodies.tile(w["id"], where)]  # off work, it is back on its slot


def test_a_world_without_sources_reads_as_before():
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    sim = Sim(1, 25, StubMind())
    sim.run_until(NOON)
    bodies, where = Bodies(sim), {a["id"]: a["place"] for a in sim.state["agents"]}
    assert bodies.spots == {}
    assert all(bodies.stands(a["id"], where) == [bodies.tile(a["id"], where)] for a in sim.state["agents"]
               if a["place"] is not None and a["route"] is None)
