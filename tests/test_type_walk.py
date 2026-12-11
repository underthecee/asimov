"""The Checker's type walk (invariants.type_violations): the flat walk finds a state clean exactly when the old
path-building walk (_type_paths) returns nothing, and a state with a fault gets the old walk's own lines.

The flat walk exists for speed alone (make work real, step 4: a checked 400-villager world spent most of its time
building paths; Steering 2026-12-10 18:49Z asked for exactly the old results on stored states and planted errors)."""
import collections
import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from asiimov import goods as G
from asiimov.invariants import BOOL_FIELDS, _type_paths, _types_clean, state_violations, type_violations
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim


class Half(float):
    pass


class Bag(dict):
    pass


class Row(list):
    pass


PLANTED = [
    ({"a": 1, "b": "x", "c": None, "d": [1, 2, {"e": []}]}, "state", []),
    ({"a": {"b": [0, {"c": 1.5}]}}, "state", ["float at state.a.b[1].c"]),
    ({"a": [True]}, "state", ["bool at state.a[0]"]),  # a list's item is never a bool's home
    ({"asleep": [False]}, "state", ["bool at state.asleep[0]"]),
    ({"asleep": True, "has_food": False, "kin": True, "talk": False}, "state", []),
    ({"small_talk": True, "napkin": False}, "state", []),  # the old walk reads the path's end, so a key's end
    ({"awake": True}, "state", ["bool at state.awake"]),
    ({"in": True}, "state.k", ["bool at state.k.in"]),  # "k" + ".in" is no "kin"
    ({"": True}, "state.talk", ["bool at state.talk."]),
    (True, "state", ["bool at state"]),
    (True, "state.agents[3].asleep", []),  # at the root the path itself is read
    (1.0, "x", ["float at x"]),
    (Half(2), "x", ["float at x"]),
    ({"a": Half(2)}, "state", ["float at state.a"]),
    (Bag(a=Bag(b=0.5)), "state", ["float at state.a.b"]),
    (collections.OrderedDict(a=Row([1, 2.0, True])), "state", ["float at state.a[1]", "bool at state.a[2]"]),
    ({"a": (1.5, True), "b": {2.5}, "c": b"x"}, "state", []),  # neither walk goes into a tuple or a set
    ({1: 2.5, None: True, "kin": 1}, "state", ["float at state.1", "bool at state.None"]),
    ({"x": float("nan")}, "state", ["float at state.x"]),
    ([[[[0.0]]]], "s", ["float at s[0][0][0][0]"]),
    ({"a": 1.5, "b": True, "c": [2.5]}, "state", ["float at state.a", "bool at state.b", "float at state.c[0]"]),
]


@pytest.mark.parametrize("x, path, want", PLANTED)
def test_planted_faults_read_as_the_old_walk_reads_them(x, path, want):
    assert _type_paths(x, path) == want == type_violations(x, path)
    assert _types_clean(x, path) is (want == [])


KEYS = st.sampled_from(list(BOOL_FIELDS) + ["a", "inv", "small_talk", "skin", "in", "", "talks", "0"]) | st.integers(0, 3)
LEAVES = st.none() | st.booleans() | st.integers(-5, 5) | st.text(max_size=3) | st.floats(allow_nan=False) | \
    st.builds(Half, st.integers(0, 3)) | st.tuples(st.booleans(), st.floats(allow_nan=False))
TREES = st.recursive(LEAVES, lambda kids: st.lists(kids, max_size=4) | st.dictionaries(KEYS, kids, max_size=4)
                     | st.builds(Bag, st.dictionaries(KEYS, kids, max_size=3)) | st.builds(Row, st.lists(kids, max_size=3)),
                     max_leaves=25)


@settings(max_examples=600, deadline=None)
@given(TREES, st.sampled_from(["state", "state.kin", "s[0]", "state.a.talk"]))
def test_any_tree_reads_as_the_old_walk_reads_it(x, path):
    old = _type_paths(x, path)
    assert type_violations(x, path) == old and _types_clean(x, path) is (old == [])


def world(seed, agents, **keys):
    stakes = {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(True, True, work=True, **keys)}
    return Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": stakes})


@pytest.mark.parametrize("keys", [{}, {"wear": True}, {"wear": True, "split": True}], ids=["work", "wear", "split"])
def test_a_running_worlds_states_read_as_the_old_walk_reads_them(keys):
    sim = world(3, 25, **keys)
    while sim.state["tick"] < 2 * TICKS_PER_DAY:
        sim.step([])
        if sim.state["tick"] % 12 == 0:
            assert type_violations(sim.state) == _type_paths(sim.state) == []
    a = sim.state["agents"][7]
    for plant, undo, line in (
            (lambda: a["inv"].update(wood=1.0), lambda: a["inv"].update(wood=1), "float at state.agents[7].inv.wood"),
            (lambda: a.update(route=True), lambda: a.update(route=None), "bool at state.agents[7].route"),
            (lambda: sim.state.update(market_food=0.5), lambda: sim.state.update(market_food=0), "float at state.market_food")):
        plant()
        assert type_violations(sim.state) == _type_paths(sim.state) == [line] and line in state_violations(sim)
        undo()
    assert type_violations(sim.state) == []
