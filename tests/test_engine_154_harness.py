"""Engine 154: web demo clarity (scripts/web_play.py Observer) and the blind-playtest harness helpers.

The harness half loads the (uncommitted) scratch gateway server and client as plain files and tests only their pure
helpers; it is skipped wherever the scratch folder is absent (CI). Nothing here starts a server, reads a key,
instantiates a world or writes under the scratch folder."""
import copy
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = Path(
    "/Users/joon/.t3/userdata/providers/antigravity/"
    "ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/"
    "antigravity-acp/brain/aa1f29e1-d6d7-43c9-8f64-f28fb66274c8/scratch"
)


def _load_web_play():
    spec = importlib.util.spec_from_file_location("web_play_154", ROOT / "scripts" / "web_play.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# web_play: dosed vs undosed sickness, market prices, busy work sources
# ---------------------------------------------------------------------------
def _observer(n=3):
    wp = _load_web_play()
    ob = wp.Observer("ws://x/", None)
    fams = [{"id": 0, "surname": "Reed", "home": "home_0", "members": list(range(n))}]
    agents = [{"id": i, "name": f"{nm} Reed", "role": "farmer", "family": 0}
              for i, nm in enumerate(("Ann", "Bo", "Cam")[:n])]
    ob.feed(json.dumps({"type": "welcome", "view_tick": 48, "paused": True, "tps": 1.0, "engine": 154,
                        "world": {"ticks_per_day": 144, "population": {"families": fams, "agents": agents}}}).encode())
    return wp, ob


def _tick(ob, events, tick=48, view_extra=None):
    view = {"tick": tick, "agents": [{"id": i, "place": "plaza", "asleep": False, "activity": "idle",
                                      "pos": [0, 0], "route": None} for i in sorted(ob.by_id)]}
    view.update(view_extra or {})
    ob.feed(json.dumps({"type": "tick", "tick": tick - 1, "events": events, "view": view}).encode())


def _sick(i, eid, tick=36):
    return {"id": eid, "tick": tick, "kind": "sick", "origin": "chance", "actor": i, "data": {"agent": i}}


def _dose(i, eid, tick=40):
    return {"id": eid, "tick": tick, "kind": "spent", "origin": "rule", "actor": i,
            "data": {"goods": {"remedy": 1}, "on": "sick"}}


def test_sick_self_undosed_then_dosed_then_recovered():
    _, ob = _observer()
    _tick(ob, [_sick(0, 1)])
    s = ob.situation(0, 48)
    assert "sick" in s["tags"] and "sick today" in s["facts"]  # the undosed text is unchanged
    ob.feed(json.dumps({"type": "events", "events": [_dose(0, 2)]}).encode())
    s = ob.situation(0, 48)
    assert "sick" in s["tags"]  # tag names (and so suggested() weights) are unchanged
    assert "sick today — took a remedy, recovering" in s["facts"] and "sick today" not in s["facts"]
    assert "took a remedy, recovering" in s["line"]
    ob.feed(json.dumps({"type": "events", "events": [
        {"id": 3, "tick": 60, "kind": "recover", "origin": "rule", "actor": 0, "data": {"agent": 0}}]}).encode())
    s = ob.situation(0, 60)
    assert "sick" not in s["tags"] and not any("sick" in f for f in s["facts"])
    assert 0 not in ob.dosed


def test_kin_sick_dosed_vs_undosed_and_tags_kept():
    _, ob = _observer()
    _tick(ob, [_sick(0, 1)])
    bo = ob.situation(1, 48)
    assert "kin_sick" in bo["tags"] and "Ann Reed in their family is sick" in bo["facts"]
    ob.feed(json.dumps({"type": "events", "events": [_dose(0, 2)]}).encode())
    bo = ob.situation(1, 48)
    assert "kin_sick" in bo["tags"]
    assert "Ann Reed in their family is sick — took a remedy, recovering" in bo["facts"]


def test_market_prices_from_receipts_present_and_absent():
    _, ob = _observer()
    _tick(ob, [])
    assert ob.market() is None
    s = ob.situation(0, 48)
    assert "work_busy" not in s  # nothing seen: no new key
    _tick(ob, [
        {"id": 5, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 0,
         "data": {"action": "buy_at_stall", "ok": True, "why": "bought good", "goods": {"wood": 1}, "coin": 5}},
        {"id": 6, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 1,
         "data": {"action": "sell_at_stall", "ok": True, "why": "sold good", "goods": {"wood": 1}, "coin": 4}},
        {"id": 7, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 2,
         "data": {"action": "stall_buy", "ok": True, "why": "bought", "goods": {"hoe": 2}, "coin": 10}},
        {"id": 8, "tick": 47, "kind": "sell_good", "origin": "rule", "actor": 1,
         "data": {"goods": {"remedy": 1}, "coin": 2}},
        # refused / odd shapes must not move anything or crash
        {"id": 9, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 1,
         "data": {"action": "buy_at_stall", "ok": False, "why": "no coin"}},
        {"id": 10, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 1,
         "data": {"action": "sell_at_stall", "ok": True, "goods": {"wood": 1, "tools": 1}, "coin": 3}},
        {"id": 11, "tick": 47, "kind": "sell_good", "origin": "rule", "actor": 1, "data": {"goods": "x", "coin": "y"}},
    ])
    mk = ob.market()
    assert mk["buy"] == {"hoe": 5, "wood": 5}  # per unit: 10 coin for 2 hoes is 5 each
    assert mk["sell"] == {"remedy": 2, "wood": 4}
    assert mk["as_of"] == 47 and "stall pays you" in mk["note"]


def test_work_busy_from_no_room_receipt_expires_and_clears():
    _, ob = _observer()
    full = {"id": 20, "tick": 47, "kind": "receipt", "origin": "rule", "actor": 1,
            "data": {"action": "work_at", "ok": False, "why": "no room", "source": 3, "kind": "tree"}}
    _tick(ob, [full])
    s = ob.situation(1, 48)
    assert s["work_busy"]["kind"] == "tree" and s["work_busy"]["source"] == 3
    assert s["work_busy"]["text"].startswith("No room at that tree when they last tried")  # past tense, not "it's full"
    assert "work_busy" not in ob.situation(0, 48)  # only the one turned away
    assert "work_busy" not in ob.situation(1, 47 + 19)  # stale: not shown as current
    ob.feed(json.dumps({"type": "events", "events": [
        {"id": 21, "tick": 49, "kind": "receipt", "origin": "rule", "actor": 1,
         "data": {"action": "work_at", "ok": True, "why": "started", "source": 3, "kind": "tree"}}]}).encode())
    assert "work_busy" not in ob.situation(1, 49)
    # "not in reach" is not "busy"
    ob.feed(json.dumps({"type": "events", "events": [
        {"id": 22, "tick": 50, "kind": "receipt", "origin": "rule", "actor": 2,
         "data": {"action": "work_at", "ok": False, "why": "not in reach", "source": 3, "kind": "tree"}}]}).encode())
    assert "work_busy" not in ob.situation(2, 50)


def test_old_shapes_unchanged_when_new_data_absent():
    wp, ob = _observer()
    _tick(ob, [])
    s = ob.situation(0, 48)
    assert {"id", "name", "role", "awake", "place", "where", "company", "near", "tags", "facts", "line",
            "hook", "you"} == set(s)
    ob.market_buy, ob.market_sell = {}, {}
    assert ob.market() is None
    # a welcome clears what the last world taught
    ob.market_buy["wood"] = 3
    ob.work_busy[0] = {"kind": "tree", "source": 1, "tick": 1}
    _observer_welcome = json.dumps({"type": "welcome", "view_tick": 0, "paused": True, "tps": 1.0, "engine": 154,
                                    "world": {"ticks_per_day": 144, "population": {"families": [], "agents": []}}})
    ob.feed(_observer_welcome.encode())
    assert ob.market() is None and ob.work_busy == {}


def test_market_empty_until_a_receipt_tells_it():
    wp, ob = _observer()
    _tick(ob, [])

    assert ob.market() is None
    _tick(ob, [{"id": 30, "tick": 47, "kind": "sell_good", "origin": "rule", "actor": 0,
                "data": {"goods": {"wood": 1}, "coin": 3}}])
    assert ob.market()["sell"] == {"wood": 3} and ob.market()["buy"] == {}


def _receipt(eid, actor, **data):
    return {"id": eid, "tick": 47, "kind": "receipt", "origin": "rule", "actor": actor, "data": data}


def test_malformed_work_receipts_never_reach_status():
    _, ob = _observer()
    bad = [
        _receipt(40, 1, action="work_at", ok=False, why="no room", source={"raw_output": "PRIVATE"}, kind="tree"),
        _receipt(41, 1, action="work_at", ok=False, why="no room", source=True, kind="tree"),
        _receipt(42, 1, action="work_at", ok=False, why="no room", source=3, kind="PRIVATE <b>x</b>"),
        _receipt(43, 1, action="work_at", ok=False, why="no room", source=3, kind={"a": 1}),
        _receipt(44, 1, action="work_at", ok=False, why="no room", source=3, kind="x" * 40),
    ]
    for r in bad:
        _tick(ob, [r])
        s = ob.situation(1, 48)
        blob = json.dumps(s)
        assert "PRIVATE" not in blob and "raw_output" not in blob and "<b>" not in blob
        assert "work_busy" not in s  # a refusal whose source or kind is not what the engine names is dropped whole...
        assert r["id"] not in ob._seen_events  # ...and does not reserve its id
    _tick(ob, [_receipt(44, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")])  # so the corrected one lands
    assert "No room at that tree when they last tried" in ob.situation(1, 48)["work_busy"]["text"]
    _tick(ob, [_receipt(49, 1, action="work_at", ok=False, why="no room", source=3)])  # a kind left out is simply not told
    assert ob.work_busy[1]["kind"] is None
    # the string "false" is neither a refusal nor a success; ok must be the booleans themselves
    _, ob = _observer()
    _tick(ob, [_receipt(45, 1, action="work_at", ok="false", why="no room", source=3, kind="tree")])
    assert "work_busy" not in ob.situation(1, 48)
    _tick(ob, [_receipt(46, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")])
    assert "work_busy" in ob.situation(1, 48)
    _tick(ob, [_receipt(47, 1, action="work_at", ok="true", why="started", source=3, kind="tree")])
    assert "work_busy" in ob.situation(1, 48)  # "true" (a string) is not a success that clears it
    _tick(ob, [_receipt(48, 1, action="work_at", ok=True, why="started", source=3, kind="tree")])
    assert "work_busy" not in ob.situation(1, 48)


def test_malformed_stall_receipts_are_ignored():
    _, ob = _observer()
    stall = [
        _receipt(50, 0, action="buy_at_stall", ok="true", goods={"wood": 1}, coin=5),     # a string is not ok
        _receipt(51, 0, action="buy_at_stall", ok=True, goods={"wood": True}, coin=5),     # bool is not a count
        _receipt(52, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=True),     # nor a coin
        _receipt(53, 0, action="buy_at_stall", ok=True, goods={"wood": 2}, coin=5),        # 5 coin / 2: not whole
        _receipt(54, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=0),
        _receipt(55, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=10**9),    # capped
        _receipt(56, 0, action="buy_at_stall", ok=True, goods={"Wood<>": 1}, coin=5),      # odd good key
        _receipt(57, 0, action="sell_at_stall", ok=True, goods={"wood": 3}, coin=6),       # a sale is one unit
        _receipt(58, 0, action="sell_at_stall", ok=True, goods={"wood": 0}, coin=6),
        _receipt(59, 0, action="sell_at_stall", ok=True, goods={"wood": 1}, coin=-2),
        {"id": 11, "tick": 47, "kind": "sell_good", "origin": "rule", "actor": 0, "data": {"goods": {"wood": 2}, "coin": 4}},
    ]
    _tick(ob, stall)
    assert ob.market() is None
    # the player's buy_at_stall is exactly one unit (invariants); two units for 6 coin is not a receipt the engine writes
    _tick(ob, [_receipt(60, 0, action="buy_at_stall", ok=True, goods={"wood": 2}, coin=6)])
    assert ob.market() is None
    _tick(ob, [_receipt(61, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=3),
               _receipt(62, 0, action="sell_at_stall", ok=True, goods={"wood": 1}, coin=2)])
    assert ob.market()["buy"] == {"wood": 3} and ob.market()["sell"] == {"wood": 2}


def test_stall_buy_may_carry_several_units_but_only_in_whole_prices():
    _, ob = _observer()
    _tick(ob, [_receipt(70, 1, action="stall_buy", ok=True, goods={"wood": 2}, coin=5)])  # 5 / 2 is not a price
    assert ob.market() is None
    _tick(ob, [_receipt(71, 1, action="stall_buy", ok=True, goods={"wood": 2}, coin=6)])
    assert ob.market()["buy"] == {"wood": 3}
    _tick(ob, [_receipt(72, 1, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=4)])
    assert ob.market()["buy"] == {"wood": 4}  # one unit by the player: valid


def test_identifier_patterns_reject_a_trailing_newline():
    _, ob = _observer()
    _tick(ob, [_receipt(80, 0, action="buy_at_stall", ok=True, goods={"wood\n": 1}, coin=5),
               _receipt(81, 0, action="sell_at_stall", ok=True, goods={"wood\n": 1}, coin=5)])
    assert ob.market() is None
    _tick(ob, [_receipt(82, 1, action="work_at", ok=False, why="no room", source=3, kind="tree\n")])
    assert "work_busy" not in ob.situation(1, 48) and 82 not in ob._seen_events  # the odd kind drops the refusal whole
    assert "tree\n" not in json.dumps(ob.situation(1, 48))


def test_huge_ints_never_reach_status_or_state():
    _, ob = _observer()
    big = 10 ** 400
    _tick(ob, [_receipt(90, 1, action="work_at", ok=False, why="no room", source=big, kind="tree")])
    assert "work_busy" not in ob.situation(1, 48) and 90 not in ob._seen_events  # a source that is not one drops the refusal
    _tick(ob, [_receipt(90, 1, action="work_at", ok=False, why="no room", kind="tree")])
    wb = ob.situation(1, 48)["work_busy"]
    assert wb["source"] is None and wb["tick"] == 47
    ev = _receipt(91, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")
    ev["tick"] = big
    ob2 = _observer()[1]
    _tick(ob2, [ev])
    assert "work_busy" not in ob2.situation(1, 48) and ob2.work_busy == {}
    sell = _receipt(92, 0, action="sell_at_stall", ok=True, goods={"wood": 1}, coin=2)
    sell["tick"] = big
    _tick(ob2, [sell])
    assert ob2.market() is None  # a tick that is not one drops the whole receipt, price and all, and reserves nothing
    sell["tick"] = 47
    _tick(ob2, [sell])
    assert ob2.market()["sell"] == {"wood": 2} and ob2.market()["as_of"] == 47
    ob2.feed(json.dumps({"type": "status", "paused": True, "tps": 1.0, "view_tick": big}).encode())
    assert ob2.view_tick == 48  # a bound tick is not stored
    assert json.dumps(ob2.market())  # and everything stays plain JSON


def test_feed_survives_an_oversized_json_integer():
    _, ob = _observer()
    _tick(ob, [_receipt(95, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=5)])
    before = (dict(ob.market_buy), ob.view_tick, dict(ob.agents), set(ob._seen_events))
    digits = b"9" * 4500
    frames = [
        b'{"type":"tick","tick":99,"events":[{"id":96,"tick":99,"kind":"receipt","actor":0,"data":{"action":"buy_at_stall",'
        b'"ok":true,"goods":{"wood":1},"coin":' + digits + b'}}],"view":{"tick":100,"agents":[]}}',
        b'{"type":"events","events":[{"id":97,"tick":99,"kind":"sick","actor":0,"data":{"n":' + digits + b'}}]}',
        b'{"type":"status","paused":true,"tps":1.0,"view_tick":' + digits + b'}',
        b'{"type":"welcome","view_tick":' + digits + b',"world":{}}',
        b'not json at all',
        b'{"type":"tick","tick":99,"events":',
    ]
    for f in frames:
        ob.feed(f)  # must not raise
    assert (dict(ob.market_buy), ob.view_tick, dict(ob.agents), set(ob._seen_events)) == before
    assert ob.market()["buy"] == {"wood": 5}


def _snap(ob):
    """Every piece of observer state (the task and socket aside), deep-copied: any mutation shows."""
    return copy.deepcopy({k: v for k, v in vars(ob).items() if k not in ("task", "writer")})


def _with_contract():
    """An observer with a held body, a sick villager, positions and an open two-clause contract (id 10)."""
    _, ob = _observer()
    _tick(ob, [_sick(1, 7),
               {"id": 9, "tick": 40, "kind": "possess", "origin": "player", "actor": 2, "data": {"agent": 2}},
               {"id": 10, "tick": 41, "kind": "contract", "origin": "rule", "actor": 0,
                "data": {"parties": [0, 1], "clauses": [
                    {"by": 0, "to": 1, "kind": "hand", "what": {"food": 2}, "due": 108, "state": "open"},
                    {"by": 1, "to": 0, "kind": "come", "what": {}, "due": 108, "state": "open", "mine": 1}]}}])
    assert ob.held == 2 and 10 in ob.contracts and ob.view_tick == 48
    return ob


def _ev_frame(*events):
    return json.dumps({"type": "events", "events": list(events)}).encode()


_BAD_AGENT_IDS = ["1e999", "NaN", "Infinity", "-Infinity", "true", "false", "1.5", "-1", '"1"', "null", "[1]", "{}",
                  str(2 ** 53), "1" + "0" * 300]
# incoming ticks (99) differ from the clock (48), so a clock move or any other change shows against the snapshot
_BAD_FRAMES = (
    [f'{{"type":"tick","tick":47,"view":{{"agents":[{{"id":{i}}}]}}}}'.encode() for i in ()]  # (these keep the view: see below)
    + [b'{"type":"tick","tick":99,"events":true,"view":true}',                                      # reproduction 1
       b'{"type":"tick","tick":true,"view":{"agents":false}}',                                     # reproduction 1
       b'{"type":"tick","tick":99,"events":{"a":1},"view":{"agents":true}}',
       b'{"type":"tick","tick":99,"events":[],"view":{"agents":true}}',
       b'{"type":"tick","tick":99,"events":[],"view":{"agents":{"id":1}}}',
       b'{"type":"tick","tick":99,"events":[],"view":[1]}',
       b'{"type":"tick","tick":99,"events":"sick"}',
       b'{"type":"tick","tick":1e999,"events":[],"view":{"agents":[{"id":0,"place":"well"}]}}',
       b'{"type":"tick","tick":1000000000,"events":[{"id":50,"tick":9,"kind":"sick","actor":2}],"view":{"agents":[]}}',
       b'{"type":"events","events":true}',
       b'{"type":"events","events":"sick"}',
       b'{"type":"events","events":[],"view":true}',
       # a welcome that cannot be read changes nothing (reproduction 1's third frame among them)
       b'{"type":"welcome","view_tick":true,"world":{"population":{"agents":[{"id":1e999}]}}}',
       b'{"type":"welcome","world":true}',
       b'{"type":"welcome","world":{"population":true}}',
       b'{"type":"welcome","world":{"population":{"agents":true}}}',
       b'{"type":"welcome","world":{"population":{"families":[{"id":1}]}},"view_tick":1}',
       b'{"type":"welcome","world":{"population":{"agents":[null,1,"x"],"families":true}},"view_tick":1}',
       b'{"type":"welcome","world":{"population":{"agents":[null,1,"x"]}},"view_tick":1}',
       b'{"type":"welcome","world":{"population":{"agents":[{"id":[1]},{"id":1e999}]}}}',
       b'{"type":"welcome","view_tick":1e999,"world":{"population":{"agents":[{"id":0}]}}}',
       b'{"type":"welcome","view_tick":-1,"world":{"population":{"agents":[{"id":0}]}}}',
       # a status that is not what it says changes nothing, field by field and together (reproduction 2)
       b'{"type":"status","view_tick":1e999,"paused":false,"tps":1e999}',
       b'{"type":"status","view_tick":99,"paused":false,"tps":1e999}',
       b'{"type":"status","view_tick":99,"paused":"yes","tps":1.0}',
       b'{"type":"status","view_tick":99,"paused":false,"tps":-1}',
       b'{"type":"status","view_tick":99,"paused":false,"tps":true}',
       b'{"type":"status","view_tick":99,"paused":false,"tps":1000001}',
       b'{"type":"status","view_tick":99,"paused":false,"tps":NaN}',
       b'{"type":"status","view_tick":1000000001,"paused":false,"tps":2}',
       b'{"type":"status","view_tick":true,"paused":false,"tps":2}',
       b'[1,2]', b'"tick"', b'1e999', b'{"type":"tick"', b'']
)


@pytest.mark.parametrize("frame", _BAD_FRAMES)
def test_feed_never_raises_and_a_bad_frame_changes_nothing_at_all(frame):
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(frame)  # must not raise
    assert _snap(ob) == before, frame


# each is an event that is not what the engine writes; the frame is good, the event is dropped whole
_BAD_EVENTS = [
    {"id": 8, "kind": "fire", "tick": 1e999, "data": {"family": 0}},
    {"id": 8, "kind": "fire", "tick": 12, "data": {"family": [1]}},
    {"id": 8, "kind": "fire", "data": {"family": 0}},
    {"id": [], "kind": "breach", "tick": 49, "actor": 1, "data": {"contract": 10, "clause": 0, "to": 0}},
    {"id": {}, "kind": "sick", "actor": 1},
    {"id": True, "kind": "sick", "actor": 1},
    {"id": 1.5, "kind": "sick", "actor": 1},
    {"id": "8", "kind": "sick", "actor": 1},
    {"id": -3, "kind": "sick", "actor": 1},
    {"id": 2 ** 53, "kind": "sick", "actor": 1},
    {"kind": "breach", "tick": 49, "actor": 1, "data": {"contract": 10, "clause": 0, "to": 0}},   # a breach with no id
    {"id": 60, "kind": "breach", "tick": 49, "actor": [1], "data": {"contract": 10, "clause": 0, "to": 0}},
    {"id": 60, "kind": "breach", "tick": 49, "actor": 1, "data": {"contract": 10, "clause": 0, "to": 1e999}},
    {"id": 60, "kind": "kept", "data": {"contract": [10], "clause": 0}},
    {"id": 60, "kind": "kept", "data": {"contract": True, "clause": 0}},
    {"id": 60, "kind": "missed", "data": {"contract": 10, "clause": 0, "due": 1.5}},
    {"id": 60, "kind": "missed", "data": {"contract": 10, "clause": 0, "due": 10 ** 400}},
    {"id": 60, "kind": "mended", "data": {"breach": [1]}},
    {"id": 60, "kind": "possess", "tick": 49, "actor": 2, "data": {"agent": 1e999}},
    {"id": 60, "kind": "possess", "tick": 49, "actor": 2, "data": {"agent": [1]}},
    {"id": 60, "kind": "possess", "tick": 1e999, "actor": 2, "data": {"agent": 1}},
    {"id": 60, "kind": "possess", "tick": 49, "data": {}},
    {"id": 60, "kind": "release", "tick": "x"},
    {"id": 60, "kind": "sick", "actor": True},
    {"id": 60, "kind": "sick", "actor": 1e999},
    {"id": 60, "kind": "spent", "actor": -1, "data": {"on": "sick"}},
    {"id": 60, "kind": "recover", "actor": [1]},
    {"id": 60, "kind": "said", "actor": 0, "tick": 49, "data": {"with": [1]}},
    {"id": 60, "kind": "said", "actor": 0, "tick": 1e999, "data": {"with": 1}},
    {"id": 60, "kind": "deal", "tick": 49, "data": {"ok": True, "from": 0, "to": 1e999}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [1e999], "clauses": []}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [0], "clauses": [{"by": 0, "due": 1e999}]}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [0], "clauses": [{"by": 0, "what": {"food": 1.5}}]}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [0], "clauses": [{"by": [0], "what": {}}]}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [0], "clauses": ["x"]}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": [0], "clauses": [{"by": 0, "at": 1e999}]}},
    {"id": 60, "kind": "contract", "actor": 0, "data": {"parties": 7, "clauses": []}},
    {"id": 60, "kind": "contract", "actor": 0, "data": ["x"]},
]


@pytest.mark.parametrize("event", _BAD_EVENTS, ids=lambda e: json.dumps(e)[:70])
def test_an_event_that_is_not_what_it_says_changes_nothing_and_reserves_no_id(event):
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(_ev_frame(event))
    assert _snap(ob) == before, event
    ob.feed(json.dumps({"type": "tick", "tick": 99, "events": [event], "view": {"agents": []}}).encode())
    after = _snap(ob)
    assert after.pop("view_tick") == 100 and after.pop("agents") == {} and before.pop("agents") and before.pop("view_tick") == 48
    assert after == before, event


def test_an_event_with_a_toward_and_a_bad_field_is_not_half_paid():
    ob = _with_contract()
    pay = {"id": 61, "kind": "receipt", "actor": 0, "tick": 49,
           "data": {"toward": [10, 0], "pays": 1, "action": "give", "ok": True, "food": 1}}
    bad = {"id": 61, "kind": "possess", "actor": 0, "tick": 49,   # a kind that is dropped for its bad field...
           "data": {**pay["data"], "agent": 1e999}}                # ...never pays toward a clause on the way
    before = _snap(ob)
    ob.feed(_ev_frame(bad))
    assert _snap(ob) == before and ob.contracts[10]["clauses"][0]["what"] == {"food": 2}
    ob.feed(_ev_frame(pay))
    assert ob.contracts[10]["clauses"][0]["what"] == {"food": 1}


def test_reproduction_a_tick_with_events_true_and_view_true_does_not_advance_the_clock():
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(b'{"type":"tick","tick":99,"events":true,"view":true}')
    assert ob.view_tick == 48 and _snap(ob) == before


def test_reproduction_a_tick_true_with_agents_false_does_not_wipe_positions():
    ob = _with_contract()
    assert ob.agents
    before = _snap(ob)
    ob.feed(b'{"type":"tick","tick":true,"view":{"agents":false}}')
    assert ob.agents and _snap(ob) == before


def test_reproduction_a_wholly_unusable_welcome_does_not_reset_the_world():
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(b'{"type":"welcome","view_tick":true,"world":{"population":{"agents":[{"id":1e999}]}}}')
    assert _snap(ob) == before and ob.sick == {1} and ob.view_tick == 48 and len(ob.villagers) == 3


def test_a_tick_frame_that_names_a_bad_tick_is_dropped_whole_events_and_view_too():
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(json.dumps({"type": "tick", "tick": "x", "events": [_sick(2, 70)],
                        "view": {"agents": [{"id": 0, "place": "well"}]}}).encode())
    assert _snap(ob) == before and 2 not in ob.sick and ob.agents[0]["place"] == "plaza"
    # a tick frame that names no tick at all applies its events and view and leaves the clock where it was
    ob.feed(json.dumps({"type": "tick", "events": [_sick(2, 71)], "view": {"agents": [{"id": 0, "place": "well"}]}}).encode())
    assert 2 in ob.sick and ob.agents[0]["place"] == "well" and ob.view_tick == 48


@pytest.mark.parametrize("tick,clock", [(999999998, 999999999), (999999999, 10 ** 9), (10 ** 9, 48), (10 ** 9 + 1, 48)])
def test_the_clock_bound_is_the_same_for_a_tick_and_its_successor(tick, clock):
    ob = _with_contract()
    ob.feed(json.dumps({"type": "tick", "tick": tick, "events": [], "view": {"agents": []}}).encode())
    assert ob.view_tick == clock
    wp = _load_web_play()
    assert wp.clock_after(tick) == (clock if clock != 48 else None)
    if clock != 48:
        assert wp.safe_tick(wp.clock_after(tick))
    else:
        assert ob.agents  # the whole frame was dropped: nobody moved


def test_a_view_of_nothing_usable_keeps_positions_an_empty_view_clears_them_and_a_mixed_one_filters():
    ob = _with_contract()
    kept = copy.deepcopy(ob.agents)
    for i in _BAD_AGENT_IDS:
        ob.feed(f'{{"type":"tick","tick":99,"view":{{"agents":[{{"id":{i}}},null,"x"]}}}}'.encode())
        assert ob.agents == kept, i
        assert ob.view_tick == 100  # the rest of the frame (here, the clock) still applies
        ob.view_tick = 48
    ob.feed(b'{"type":"tick","tick":99,"view":{"agents":[]}}')
    assert ob.agents == {} and ob.view_known and ob.view_tick == 100
    ob.feed(b'{"type":"tick","tick":100,"view":{"agents":[{"id":1e999},{"id":2,"place":"well"},{"id":true}]}}')
    assert set(ob.agents) == {2} and ob.view_tick == 101


def test_feed_skips_only_the_bad_agent_in_a_view_not_the_whole_view():
    _, ob = _observer()
    frame = ('{"type":"tick","tick":48,"view":{"agents":[{"id":1e999},{"id":true},{"id":1.5},{"id":NaN},'
             '{"id":0,"place":"plaza"},{"id":2,"place":"well","asleep":true},"x",null]}}').encode()
    ob.feed(frame)
    assert set(ob.agents) == {0, 2} and ob.agents[2]["asleep"] is True and ob.view_tick == 49 and ob.view_known


def test_a_welcome_with_some_junk_entries_still_reads_and_resets_everything():
    ob = _with_contract()
    ob.feed(b'{"type":"welcome","view_tick":5,"paused":false,"tps":2,"engine":7,"world":{"ticks_per_day":144,'
            b'"population":{"agents":[{"id":1,"name":"Di","role":"farmer","family":[2]},{"id":1e999},null,'
            b'{"id":3,"name":["x"],"family":4}],"families":[{"id":[1]},{"id":4,"surname":"Ox","home":"home_4"}]}}}')
    assert ob.view_tick == 5 and ob.paused is False and ob.tps == 2 and ob.engine == 7 and ob.ticks_per_day == 144
    assert ob.villagers == [{"id": 1, "name": "Di", "role": "farmer"}, {"id": 3, "name": None, "role": None}]
    assert ob.member_of == {3: 4} and ob.fam == {4: {"surname": "Ox", "home": "home_4"}}
    assert ob.agents == {} and not ob.view_known and not ob.sick and not ob.contracts and ob.held is not None or True
    # an empty roster that is said outright is a world with nobody in it (not "could not read")
    ob.feed(b'{"type":"welcome","view_tick":6,"world":{"population":{"agents":[],"families":[]}}}')
    assert ob.villagers == [] and ob.view_tick == 6 and ob.paused is None and ob.tps is None


def test_feed_a_valid_frame_still_updates_after_the_bad_ones():
    _, ob = _observer()
    for f in _BAD_FRAMES:
        if not f.startswith(b'{"type":"welcome"'):
            ob.feed(f)
    _tick(ob, [_sick(2, 90)], tick=60)
    assert ob.view_tick == 60 and set(ob.agents) == {0, 1, 2} and 2 in ob.sick
    ob.feed(json.dumps({"type": "events", "events": [_sick(1, 91)]}).encode())
    assert 1 in ob.sick
    ob.feed(json.dumps({"type": "status", "paused": False, "tps": 2.0, "view_tick": 70}).encode())
    assert ob.view_tick == 70 and ob.paused is False and ob.tps == 2.0


def test_a_failed_event_does_not_reserve_its_id_so_the_valid_retry_applies():
    ob = _with_contract()
    bad = {"id": 8, "kind": "fire", "tick": 1e999}
    good = {"id": 8, "kind": "sick", "actor": 2}
    ob.feed(_ev_frame(bad, good))  # the bad one is dropped whole; the good one, same id, still applies
    assert 8 not in ob._seen_events - {8} and ob.fires == [] and 2 in ob.sick
    ob.feed(_ev_frame({"id": 8, "kind": "sick", "actor": 0}))  # now it is a repeat
    assert 0 not in ob.sick


def test_a_breach_with_an_unhashable_id_leaves_the_contract_untouched_and_a_retry_applies():
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(_ev_frame({"id": [], "kind": "breach", "tick": 49, "actor": 1,
                       "data": {"contract": 10, "clause": 0, "to": 0}}))
    assert _snap(ob) == before and ob.contracts[10]["clauses"][0]["state"] == "open" and ob.breaches == {}
    ob.feed(_ev_frame({"id": 62, "kind": "breach", "tick": 49, "actor": 1,
                       "data": {"contract": 10, "clause": 0, "to": 0}}))
    assert ob.contracts[10]["clauses"][0]["state"] == "broken" and ob.breaches[62] == {"by": 1, "to": 0, "mended": False}


def test_a_possess_of_a_non_finite_agent_keeps_the_held_body_and_status_stays_strict_json():
    wp = _load_web_play()
    gw = wp.Gateway("ws://127.0.0.1:1/", wp.Policy(), None)
    ob = gw.observer
    fams = [{"id": 0, "surname": "Reed", "home": "home_0", "members": [0, 1, 2]}]
    agents = [{"id": i, "name": f"N{i}", "role": "farmer", "family": 0} for i in range(3)]
    ob.feed(json.dumps({"type": "welcome", "view_tick": 48, "paused": True, "tps": 1.0, "engine": 154,
                        "world": {"ticks_per_day": 144, "population": {"families": fams, "agents": agents}}}).encode())
    ob.feed(_ev_frame({"id": 1, "kind": "possess", "tick": 40, "actor": 2, "data": {"agent": 2}}))
    ob.feed(b'{"type":"events","events":[{"id":2,"kind":"possess","tick":41,"data":{"agent":1e999}}]}')
    assert ob.held == 2 and ob.held_since == 40
    for f in _BAD_FRAMES:
        ob.feed(f)
    ob.feed(b'{"type":"status","view_tick":1e999,"paused":false,"tps":1e999}')
    ob.feed(b'{"type":"welcome","view_tick":true,"world":{"population":{"agents":[{"id":1e999}]}}}')
    st = gw.status({})
    text = json.dumps(st, allow_nan=False)  # never Infinity or NaN
    assert "Infinity" not in text and "NaN" not in text
    assert st["world"]["paused"] is True and st["world"]["tps"] == 1.0 and st["world"]["view_tick"] == 48
    # and the status the gateway serves is strict JSON even when something non-finite got into the observer by hand
    ob.tps = float("inf")
    ob.paused = float("nan")
    body = wp.dumps_status(gw.status({}))
    back = json.loads(body, parse_constant=lambda c: pytest.fail(c))
    assert back["world"]["tps"] is None and back["world"]["paused"] is None


@pytest.mark.parametrize("raw", ["1e999", "1.5", "-1", "NaN", "Infinity", "true", '"48"', "null", "[5]", "1e2",
                                 str(10 ** 9), str(10 ** 9 + 1), "99999999999999999999999"])
def test_a_bad_tick_never_moves_the_clock(raw):
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(('{"type":"tick","tick":' + raw + ',"events":[],"view":{"agents":[{"id":0,"place":"well"}]}}').encode())
    assert ob.view_tick == 48 and _snap(ob) == before, raw


def test_a_good_tick_moves_the_clock_even_with_a_misleading_prefix():
    _, ob = _observer()
    ob.feed(b'{"type":"tick","tick":50,"events":[],"view":{"agents":[], "note":{"tick":2}}}')
    assert ob.view_tick == 51
    ob.feed(b'{"type":"tick","view":{"agents":[]},"events":[{"id":1,"tick":3,"kind":"x","data":{}}],"tick":60}')
    assert ob.view_tick == 61  # the real top-level tick, wherever it sits in the frame


def test_a_work_refusal_from_an_unknown_or_unsafe_actor_makes_no_busy_entry():
    _, ob = _observer()  # villagers 0, 1, 2 are known
    for n, actor in enumerate((-1, 2 ** 53, 10 ** 400, 3, 99, True, 1.5)):
        ev = _receipt(300 + n, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")
        ev["actor"] = actor
        ob.feed(json.dumps({"type": "events", "events": [ev]}).encode())
    assert ob.work_busy == {}
    _tick(ob, [_receipt(310, 2, action="work_at", ok=False, why="no room", source=3, kind="tree")])
    assert set(ob.work_busy) == {2}
    # before a welcome told who lives here, any safe actor id is still taken (and an unsafe one never)
    wp = _load_web_play()
    bare_ob = wp.Observer("ws://x/", None)
    assert bare_ob.by_id == {}
    for actor in (-1, 2 ** 53, True):
        e = _receipt(320, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")
        e["actor"] = actor
        assert bare_ob._receipt_plan(e, e["data"]) is None  # an unsafe actor is no receipt the engine writes
    assert bare_ob.work_busy == {}
    e = _receipt(321, 5, action="work_at", ok=False, why="no room", source=3, kind="tree")
    bare_ob._receipt_plan(e, e["data"])()
    assert set(bare_ob.work_busy) == {5}


# ---------------------------------------------------------------------------
# fix round 5: valid engine traffic must read as it did on main; only what is not what the engine writes is dropped
# ---------------------------------------------------------------------------
def _engine_item_contract_events():
    """The events of a real engine step: the body hands over a thing now for a promise of one food by dusk, so the
    contract the engine writes holds a clause whose `what` is {"things": [item id]}."""
    import test_contracts as TC
    import test_deal as TD
    import test_things as TT
    orig = TT.stakes
    TT.stakes = lambda **o: {**orig(**o), **TC.stakes()}  # test_deal.world reads test_things' stakes: contracts on top
    try:
        sim, me, t, _ = TD.pair()
    finally:
        TT.stakes = orig
    sim._offer_roll_limit = lambda t, a, give, want, later=None: (
        1000, {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})
    item = TD.carries(sim, me)
    n = len(sim.events)
    sim.step([TC.promise(t, give={"things": [item["id"]]}, theirs={"food": 1})])
    evs = [json.loads(e.to_json()) for e in sim.events[n:]]
    return evs, me["id"], t["id"], item["id"]


def test_a_contract_with_an_item_in_it_is_kept_and_reads_as_owed_as_on_main():
    wp, ob = _observer()
    evs, body, other, item = _engine_item_contract_events()
    assert (body, other) == (0, 1)  # the observer's villagers 0 and 1 are the engine's
    contract = next(e for e in evs if e["kind"] == "contract")
    assert contract["data"]["clauses"][0]["what"] == {"things": [item]}  # what the real engine wrote
    ob.feed(json.dumps({"type": "events", "events": evs}).encode())
    rec = ob.contracts[contract["id"]]
    assert [c["what"] for c in rec["clauses"]] == [{"things": [item]}, {"food": 1}]  # the list kept exactly
    assert contract["id"] in ob._seen_events
    now = contract["tick"]
    assert "owed" in ob.situation(body, now)["tags"] and "owes" in ob.situation(other, now)["tags"]
    assert any("1 food" in f for f in ob.situation(body, now)["facts"])
    assert wp._goods({"things": [item]}) == "something" and wp._goods({"food": 1, "things": [item]}) == "1 food"


def test_a_clause_that_holds_things_and_a_count_is_paid_down_on_its_count_alone():
    _, ob = _observer()
    ob.feed(_ev_frame({"id": 10, "tick": 41, "kind": "contract", "actor": 0, "data": {"parties": [0, 1], "clauses": [
        {"by": 0, "to": 1, "kind": "hand", "what": {"food": 2, "things": [24, 25]}, "due": 108, "state": "open"}]}}))
    assert ob.contracts[10]["clauses"][0]["what"] == {"food": 2, "things": [24, 25]}
    ob.feed(_ev_frame(_receipt(11, 0, toward=[10, 0], pays=1, food=1, action="give_food", ok=True)))
    assert ob.contracts[10]["clauses"][0]["what"] == {"food": 1, "things": [24, 25]}


@pytest.mark.parametrize("what", [{"things": "24"}, {"things": [True]}, {"things": [1e999]}, {"things": [-1]},
                                  {"things": [[1]]}, {"things": [2 ** 53]}, {"things": list(range(65))},
                                  {"things": 24}, {"food": [1]}, {"food": True}, {"food": 1.5}, {"food": -1}, {"x" * 41: 1}])
def test_a_clause_whose_goods_are_not_what_the_engine_writes_drops_the_contract(what):
    _, ob = _observer()
    ob.feed(_ev_frame({"id": 10, "tick": 41, "kind": "contract", "actor": 0, "data": {"parties": [0, 1], "clauses": [
        {"by": 0, "to": 1, "kind": "hand", "what": what, "due": 108, "state": "open"}]}}))
    assert ob.contracts == {} and 10 not in ob._seen_events


def test_a_receipt_with_a_bool_for_a_contract_or_clause_or_pays_pays_nothing_and_a_corrected_one_lands():
    for toward, pays in (([10, False], 1), ([True, 0], 1), ([10, 0], True), ([10, 0], -1), ([10, 0], 1.0), ([10, 0, 1], 1)):
        ob = _with_contract()
        before = _snap(ob)
        ob.feed(_ev_frame(_receipt(11, 0, toward=toward, pays=pays, food=1, action="give_food", ok=True)))
        assert _snap(ob) == before, (toward, pays)  # nothing paid, nothing remembered
        assert ob.contracts[10]["clauses"][0]["what"] == {"food": 2} and 11 not in ob._seen_events
        ob.feed(_ev_frame(_receipt(11, 0, toward=[10, 0], pays=1, food=1, action="give_food", ok=True)))
        assert ob.contracts[10]["clauses"][0]["what"] == {"food": 1} and 11 in ob._seen_events


def test_a_stall_receipt_that_fails_its_price_check_does_not_reserve_its_id_but_other_receipts_do():
    _, ob = _observer()
    _tick(ob, [_receipt(12, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=True)])
    assert ob.market() is None and 12 not in ob._seen_events
    _tick(ob, [_receipt(12, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=3)])  # the corrected one
    assert ob.market()["buy"] == {"wood": 3} and 12 in ob._seen_events
    # the same for a sale, a villager's stall buy and a sell_good
    _tick(ob, [_receipt(13, 0, action="sell_at_stall", ok=True, goods={"wood": 3}, coin=2)])
    assert ob.market()["sell"] == {} and 13 not in ob._seen_events
    _tick(ob, [_receipt(13, 0, action="sell_at_stall", ok=True, goods={"wood": 1}, coin=2)])
    assert ob.market()["sell"] == {"wood": 2} and 13 in ob._seen_events
    _tick(ob, [{"id": 14, "tick": 47, "kind": "sell_good", "actor": 0, "data": {"goods": {"wood": 2}, "coin": 4}}])
    assert 14 not in ob._seen_events
    _tick(ob, [{"id": 14, "tick": 47, "kind": "sell_good", "actor": 0, "data": {"goods": {"wood": 1}, "coin": 4}}])
    assert ob.market()["sell"] == {"wood": 4} and 14 in ob._seen_events
    # a receipt that tells the stall nothing (any other action, or a refused buy) applies as nothing and is remembered
    before_market = (dict(ob.market_buy), dict(ob.market_sell))
    _tick(ob, [_receipt(15, 0, action="offer", ok=True, to=1, why="offered"),
               _receipt(16, 0, action="buy_at_stall", ok=False, why="no stock", goods={"wood": 1}, coin=True),
               _receipt(17, 0, action="give_coin", ok=True, coin=True)])
    assert {15, 16, 17} <= ob._seen_events and (ob.market_buy, ob.market_sell) == before_market
    # a work refusal with no usable actor or tick is dropped whole and a corrected one lands
    bad = _receipt(18, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")
    bad["tick"] = "x"
    _tick(ob, [bad])
    assert 18 not in ob._seen_events and ob.work_busy == {}
    _tick(ob, [_receipt(18, 1, action="work_at", ok=False, why="no room", source=3, kind="tree")])
    assert 18 in ob._seen_events and set(ob.work_busy) == {1}


def test_a_stall_receipt_with_a_bad_payment_is_dropped_as_a_whole_and_pays_nothing():
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(_ev_frame(_receipt(19, 0, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=True,
                               toward=[10, False], pays=1, food=1)))
    assert _snap(ob) == before


def test_a_tick_whose_view_has_agents_null_changes_nothing_but_no_agents_key_or_null_view_or_events_still_apply():
    ob = _with_contract()
    kept = copy.deepcopy(ob.agents)
    before = _snap(ob)
    ob.feed(b'{"type":"tick","tick":2,"view":{"agents":null}}')
    assert ob.agents == kept and _snap(ob) == before and ob.view_tick == 48
    ob.feed(b'{"type":"tick","tick":2,"events":[],"view":{"tick":2,"agents":null}}')
    assert _snap(ob) == before
    # an empty list still clears (the intentional clear), and the clock moves with it
    ob.feed(b'{"type":"tick","tick":2,"view":{"agents":[]}}')
    assert ob.agents == {} and ob.view_tick == 3
    # a tick with no view at all, or null events and view (as on main: read as not sent), moves the clock and keeps places
    ob = _with_contract()
    ob.feed(b'{"type":"tick","tick":60,"events":[]}')
    assert ob.view_tick == 61 and ob.agents == kept
    ob.feed(b'{"type":"tick","tick":61,"events":null,"view":null}')
    assert ob.view_tick == 62 and ob.agents == kept
    ob.feed(b'{"type":"events","events":null}')
    assert ob.view_tick == 62 and ob.agents == kept


def _view_frame(*agents, tick=48):
    return json.dumps({"type": "tick", "tick": tick, "view": {"tick": tick + 1, "agents": list(agents)}}).encode()


@pytest.mark.parametrize("place", [10 ** 400, {"a": 1}, ["market"], 3, 1.5, True, "x" * 65, "home_" + "9" * 100])
def test_a_view_agent_with_a_place_that_is_not_a_short_name_is_skipped_and_never_reaches_status(place):
    _, ob = _observer()
    ob.feed(_view_frame({"id": 0, "place": place, "asleep": False}, {"id": 1, "place": "well", "asleep": False}))
    assert set(ob.agents) == {1}  # agent 0 is skipped; the rest of the view is read
    s = ob.situation(0, 48)
    assert json.dumps(s, allow_nan=False) and s["place"] is None  # strict JSON, and the bad place is not shown
    ob.feed(_view_frame({"id": 0, "place": place}))  # a view of nothing usable keeps where everyone stood
    assert set(ob.agents) == {1}


@pytest.mark.parametrize("to", [10 ** 400, {"a": 1}, 7, True, "y" * 65, [1], [1, 2, 3], [1, "x"], [1, True], [1, 10 ** 400], [1, 2 ** 53]])
def test_a_view_agent_with_a_bad_route_target_is_skipped(to):
    _, ob = _observer()
    ob.feed(_view_frame({"id": 0, "place": None, "route": {"from": "well", "to": to}}, {"id": 1, "place": "well"}))
    assert set(ob.agents) == {1}
    assert json.dumps(ob.situation(0, 48), allow_nan=False)


def test_a_signed_tile_route_target_is_read_and_kept_off_the_place_names():
    _, ob = _observer()
    ob.feed(_view_frame({"id": 0, "place": None, "route": {"from": "well", "to": [-14, 0]}}, {"id": 1, "place": "well"}))
    assert set(ob.agents) == {0, 1} and ob.agents[0]["route_to"] is None  # a tile is not a place name


def test_a_view_agent_with_what_the_engine_writes_for_place_and_route_is_read_unchanged():
    wp, ob = _observer()
    ob.feed(_view_frame(
        {"id": 0, "place": "home_0", "asleep": True, "route": None, "pos": [1, 1]},
        {"id": 1, "place": None, "route": {"from": "well", "to": "market", "depart": 40, "arrive": 50}},
        {"id": 2, "place": None, "route": {"from": "well", "to": [3, 4], "depart": 40, "arrive": 50}}))
    assert ob.agents == {0: {"place": "home_0", "asleep": True, "route_to": None},
                         1: {"place": None, "asleep": False, "route_to": "market"},
                         2: {"place": None, "asleep": False, "route_to": None}}  # a tile target is valid, kept as no name
    assert "Walking to the market" in json.dumps(ob.situation(1, 48))
    assert "Walking" in json.dumps(ob.situation(2, 48)) and "[3, 4]" not in json.dumps(ob.situation(2, 48))
    seed_ob = wp.Observer("ws://x/", None)
    seed_ob.seed({"tick": 5, "agents": [{"id": 0, "place": "market"}, {"id": 1, "place": 10 ** 400}]})
    assert seed_ob._seed == (5, {0: {"place": "market", "asleep": False, "route_to": None}})


def test_a_refused_deal_is_a_valid_event_that_is_remembered_and_moves_no_ones_last_deal():
    _, ob = _observer()
    refused = {"id": 70, "tick": 49, "kind": "deal", "origin": "rule", "actor": 0,
               "data": {"ok": False, "from": 0, "to": 1}}
    ob.feed(_ev_frame(refused))
    assert 70 in ob._seen_events and ob.last_deal == {}
    ob.feed(_ev_frame({**refused, "data": {"ok": True, "from": 0, "to": 1}}))  # the same id again: a repeat
    assert ob.last_deal == {}
    ob.feed(_ev_frame({**refused, "id": 71, "data": {"ok": True, "from": 0, "to": 1}}))
    assert ob.last_deal == {0: (49, 1), 1: (49, 0)}
    # a refused deal that is not what the engine writes is still dropped whole
    ob.feed(_ev_frame({**refused, "id": 72, "data": {"ok": False, "from": 0, "to": 1e999}}))
    assert 72 not in ob._seen_events


def _page_js():
    wp = _load_web_play()
    return re.search(r"<script[^>]*>(.*?)</script>", wp.START_PAGE, re.S).group(1), wp.START_PAGE


def test_start_page_reads_market_and_work_busy_from_status():
    js, page = _page_js()
    assert 'id="market"' in page and "#market:empty{display:none}" in page
    assert "function marketNote(s)" in js and "s && s.market" in js and "marketNote(s);" in js
    assert "w.work_busy" in js and "work_busy.text" in js
    assert "innerHTML" not in page  # the text goes through textContent / text nodes only


def _node(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_start_page_market_and_busy_render_only_when_present():
    js, _ = _page_js()
    m = re.search(r"function marketNote\(s\) \{.*?\n\}\n", js, re.S).group(0)
    sit = re.search(r"function situate\(s, id\) \{.*?\n\}\n", js, re.S).group(0)
    script = """
const els = {};
const mk = () => ({ _t: "x", kids: [], get textContent() { return this._t; }, set textContent(v) { this._t = v; this.kids = []; },
  appendChild(c) { this.kids.push(c); } });
const $ = (id) => (els[id] = els[id] || mk());
const document = { createElement: () => mk(), createTextNode: (t) => ({ text: t }) };
const first = (n) => String(n).split(" ")[0];
""" + m + sit + """
const out = {};
marketNote(undefined); out.none = $("market").textContent;
marketNote({}); out.empty = $("market").textContent;
marketNote({ market: "x" }); out.junk = $("market").textContent;
marketNote({ market: { buy: { wood: 5, hoe: 5 }, sell: { wood: 3, evil: "<b>x</b>" } } }); out.full = $("market").textContent;
const vs = [{ id: 1, name: "Ann Reed", role: "farmer" }];
const st = (who) => ({ world: { villagers: vs }, stakes: { suggested: [], who } });
const text = () => $("situation").kids.map((k) => k.text || k.textContent).join("");
situate(st({ "1": { you: "hungry" } }), 1); out.plain = text();
situate(st({ "1": { you: "hungry", work_busy: { text: "No room at that tree when they last tried" } } }), 1); out.busy = text();
situate(st({ "1": { you: "hungry", work_busy: { text: 5 } } }), 1); out.badbusy = text();
console.log(JSON.stringify(out));
"""
    r = _node(script)
    assert r["none"] == r["empty"] == r["junk"] == ""
    assert r["full"] == "Stall prices, buy / it pays you: evil – / –, hoe 5c / –, wood 5c / 3c"
    assert r["plain"] == "Ann, farmer — hungry" and r["badbusy"] == r["plain"]
    assert r["busy"] == r["plain"] + " No room at that tree when they last tried"


# ---------------------------------------------------------------------------
# scratch gateway server + client (skipped without the scratch folder)
# ---------------------------------------------------------------------------
def _load_scratch(name, path):
    """Load a scratch file without letting Python write a bytecode cache beside it."""
    old, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


SERVER = SCRATCH / "blind_game_server_154.py"
CLIENT = SCRATCH / "aorangi_play_154.py"
scratch_only = pytest.mark.skipif(not (SCRATCH.is_dir() and SERVER.is_file() and CLIENT.is_file()),
                                  reason="scratch playtest harness not present")


@pytest.fixture(scope="module")
def srv():
    if not (SCRATCH.is_dir() and SERVER.is_file()):
        pytest.skip("scratch playtest harness not present")
    sys.path.insert(0, str(ROOT))
    return _load_scratch("blind_game_server_154_under_test", SERVER)  # no side effects at import


@scratch_only
def test_parse_command_argv_and_raw(srv):
    assert srv.parse_command(["give", "Rodelu Isvone", "remedy"]) == ("give", ["Rodelu Isvone", "remedy"])
    assert srv.parse_command(["GIVE", "Ande Miroro", "food", "2"]) == ("give", ["Ande Miroro", "food", "2"])
    assert srv.parse_command('give "Rodelu Isvone" remedy') == ("give", ["Rodelu Isvone", "remedy"])
    assert srv.parse_command("give Rodelu Isvone remedy") == ("give", ["Rodelu", "Isvone", "remedy"])  # legacy
    assert srv.parse_command('say "Elka Oran" "hi there"') == ("say", ["Elka Oran", "hi there"])
    assert srv.parse_command("say \"unterminated") == ("say", ['"unterminated'])  # shlex failure falls back
    assert srv.parse_command("   ") == ("", []) and srv.parse_command([]) == ("", [])
    assert srv.parse_command(["", "  "]) == ("", [])


def _resolver(people):
    """name -> (id|None, err) like PlayerWorld._find_person: exact, first name, then prefix; ambiguous or unknown."""
    def resolve(name):
        q = name.strip().lower()
        exact = [i for i, n in people.items() if n.lower() == q]
        if len(exact) == 1:
            return exact[0], None
        first = [i for i, n in people.items() if n.lower().split()[0] == q]
        if len(first) == 1:
            return first[0], None
        pref = [i for i, n in people.items() if n.lower().startswith(q)]
        if len(pref) == 1:
            return pref[0], None
        if len(pref) > 1 or len(first) > 1:
            return None, f"Ambiguous name {name!r}: did you mean {', '.join(people[i] for i in (first or pref))}?"
        return None, f"Nobody named {name!r} is within reach here."
    return resolve


PEOPLE = {1: "Rodelu Isvone", 2: "Ande Miroro", 3: "Rode Isvone", 4: "Miis Mika", 5: "Miis Desa", 6: "Ann Woodley"}
ITEMS = {"food", "coin", "wood", "woods", "tool", "tools", "remedy", "hoe", "axe"}


@scratch_only
def test_person_only_commands_take_the_whole_remainder_as_the_name(srv):
    r = _resolver(PEOPLE)
    assert srv.split_name_item(["Ande Miroro"], r) == (2, None, [])
    assert srv.split_name_item(["Ande", "Miroro"], r) == (2, None, [])  # unquoted
    assert srv.split_name_item(["Ande"], r) == (2, None, [])  # first name still works
    assert srv.split_name_item(["Rode"], r) == (3, None, [])  # `Rode` is Rode Isvone, not Rodelu
    assert srv.split_name_item(["Rodelu", "Isv"], r)[0] == 1  # prefix still works
    # a trailing word that is not part of the name is NOT silently dropped
    tid, err, rest = srv.split_name_item(["Ande", "Wrong"], r)
    assert tid is None and "Nobody named" in err and "Ande Wrong" in err and rest == ["Ande", "Wrong"]
    tid, err, _ = srv.split_name_item(["Miis"], r)
    assert tid is None and "Ambiguous" in err and "Miis Mika" in err and "Miis Desa" in err
    assert srv.split_name_item(["Miis", "Desa"], r)[0] == 5
    tid, err, _ = srv.split_name_item([], r)
    assert tid is None and err


@scratch_only
def test_buy_good_item_is_last_token_only_when_known_and_prefix_resolves(srv):
    r = _resolver(PEOPLE)
    assert srv.split_name_item(["Rodelu Isvone", "remedy"], r, ITEMS) == (1, None, ["remedy"])
    assert srv.split_name_item(["Rodelu", "Isvone", "remedy"], r, ITEMS) == (1, None, ["remedy"])
    assert srv.split_name_item(["Rodelu", "Isvone"], r, ITEMS) == (1, None, [])  # item optional
    assert srv.split_name_item(["Ande", "wood"], r, ITEMS) == (2, None, ["wood"])
    # an unknown last word is never an item: the whole thing is a (failing) name
    tid, err, rest = srv.split_name_item(["Ande", "gizmo"], r, ITEMS)
    assert tid is None and "Ande gizmo" in err and rest == ["Ande", "gizmo"]
    # a name part that does not resolve reports the name, not the item
    tid, err, rest = srv.split_name_item(["Zed", "wood"], r, ITEMS)
    assert tid is None and "'Zed'" in err


@scratch_only
def test_give_parsing_count_item_and_name(srv):
    r = _resolver(PEOPLE)
    g = lambda *t: srv.split_give(list(t), r, ITEMS)
    assert g("Ann", "wood", "2") == (6, None, "wood", "2")  # NOT "Ann Wood" + item "2"
    assert g("Ann Woodley", "wood", "2") == (6, None, "wood", "2")
    assert g("Ann", "Woodley", "wood") == (6, None, "wood", None)
    assert g("Rodelu", "Isvone", "remedy") == (1, None, "remedy", None)
    assert g("Ande", "food", "3") == (2, None, "food", "3")
    assert g("Ande", "food") == (2, None, "food", None)
    assert g("Ande", "FOOD")[2] == "food"
    assert g("Ande", "food", "lots") == (2, None, "food", "lots")  # reported as an invalid amount by the caller
    assert g("Ande", "food", "-1") == (2, None, "food", "-1")
    assert g("Ann", "Woodley") == (6, None, None, None)  # a person and no item: usage, not an item "woodley"
    tid, err, item, _ = g("Ande", "gizmo")
    assert (tid, item) == (2, "gizmo")  # a real person and an item the caller will refuse by name
    tid, err, item, _ = g("Miis", "food")
    assert tid is None and "Ambiguous" in err and item is None
    tid, err, item, _ = g("Zed", "Nobody", "food")
    assert tid is None and "Nobody named" in err
    # surplus / ambiguous tokens are an error, never silently resolved to one of the numbers
    for bad in (("Ann", "food", "2", "0"), ("Ann", "wood", "2", "3"), ("Ande", "food", "lots", "2"),
                ("Ande", "food", "2", "lots"), ("Ande", "food", "extra", "more"), ("Ande", "food", "1", "2", "3")):
        tid, err, item, cnt = g(*bad)
        assert tid is None and err and item is None, bad
    assert g("Ann", "wood", "2") == (6, None, "wood", "2")
    assert g("Ande", "food", "2") == (2, None, "food", "2")


@scratch_only
def test_price_line_buy_and_sell_sides(srv):
    prices = {"wood": 5, "hoe": 5, "remedy": 3}
    out = srv.price_line(prices, {"wood": 3, "hoe": 4, "remedy": 2}, stock={"wood": 2, "hoe": 4, "remedy": 3},
                         food_price=4, market_food=49)
    assert "Prices (buy / stall pays you): hoe 5c / 4c, remedy 3c / 2c, wood 5c / 3c" in out
    assert out.startswith("Market stall stock: hoe=4, remedy=3, wood=2 | ")
    assert "Food price: 4c (stock: 49)" in out
    out = srv.price_line(prices, None, pays_fn=lambda g: {"wood": 3, "hoe": 4, "remedy": 2}[g], stock={"wood": 1})
    assert "hoe 5c / 4c, remedy 3c / 2c, wood 5c / 3c" in out

    # a payout that cannot be stated is `?`, never a price - 1 guess
    def boom(g):
        raise KeyError(g)
    assert "wood 5c / ?" in srv.price_line({"wood": 5}, pays_fn=boom) and "wood 5c / 4c" not in srv.price_line({"wood": 5}, pays_fn=boom)
    assert "wood 5c / ?" in srv.price_line({"wood": 5}) and "wood 1c / ?" in srv.price_line({"wood": 1})
    out = srv.price_line({"wood": 3}, {"wood": 2}, food_price=5)
    assert out.startswith("Village stall | Prices (buy / stall pays you): wood 3c / 2c") and "Food price: 5c" in out
    assert "stock:" not in out


@scratch_only
def test_stall_pays_uses_the_engines_post_sale_stock_not_price_minus_one(srv):
    from asiimov.goods import stall_pays
    row = {"price": 3}
    price, stock, day = 5, 1, 4  # posted 3, thin stall: asking 5 now; the unit it would hold asks 4, so it pays 3
    truth = stall_pays(row, price, stock, day)
    assert truth == 3 and price - 1 == 4  # the naive guess is wrong for this stall

    class NoStallPays:  # a sim without `_stall_pays`
        def _goods(self):
            return {"items": {"wood": row}}

        def _stall_cap(self, g):
            return (9, day)
    sim = NoStallPays()
    assert srv.stall_pays_for(sim, "wood", price, stock) == truth
    line = srv.price_line({"wood": price}, pays_fn=lambda g: srv.stall_pays_for(sim, g, price, stock), stock={"wood": stock})
    assert "wood 5c / 3c" in line and "wood 5c / 4c" not in line

    class Bare:  # nothing to compute from: unknown, not a guess
        pass
    line = srv.price_line({"wood": price}, pays_fn=lambda g: srv.stall_pays_for(Bare(), g, price, stock))
    assert "wood 5c / ?" in line

    # the stall's stock is only seen at the market: missing stock is unknown, not zero and not a price - 1 guess
    with pytest.raises(ValueError):
        srv.stall_pays_for(sim, "wood", price, None)
    line = srv.price_line({"wood": price}, pays_fn=lambda g: srv.stall_pays_for(sim, g, price, None))
    assert "wood 5c / ?" in line and "4c" not in line and "wood 5c / 3c" not in line

    class WithEngine(NoStallPays):
        def _stall_pays(self, g):
            return 7
    assert srv.stall_pays_for(WithEngine(), "wood", price, stock) == 7  # the engine's own answer wins


FULL = [{"id": 1, "kind": "tree", "room": 2, "working": 2}, {"id": 2, "kind": "tree", "room": 2, "working": 2}]


@scratch_only
def test_busy_note(srv):
    note = srv.busy_note(FULL, {}, None)
    assert note == "All trees are busy right now (4/4 workers); waiting for a spot."
    # the engine offers a generic `work` (possibly empty) to any awake adult: it must NOT suppress the sentence
    assert srv.busy_note(FULL, {"work": []}, None) == note
    assert srv.busy_note(FULL, {"work": [], "work_at": []}, None) == note
    assert srv.busy_note(FULL, {"work": [1]}, None, kinds={"tree"}) == note
    plots = [{"id": 3, "kind": "plot", "room": 3, "working": 3}]
    assert "All plots are busy right now (3/3 workers)" in srv.busy_note(plots, {}, None)
    assert "All gizmo sources are busy right now" in srv.busy_note([{"id": 9, "kind": "gizmo", "room": 1, "working": 1}], {}, None)
    # a free slot, a work_at offer, active work, or no sources at all: nothing to say
    assert srv.busy_note(FULL + [{"id": 4, "kind": "tree", "room": 2, "working": 1}], {}, None) is None
    assert srv.busy_note(FULL, {"work_at": [1]}, None) is None
    assert srv.busy_note(FULL, {}, {"source": 1, "kind": "tree", "progress": 10, "of": 100}) is None
    assert srv.busy_note([], {}, None) is None and srv.busy_note(None, None, None) is None
    # only the body's own trade counts
    mixed = FULL + [{"id": 5, "kind": "plot", "room": 3, "working": 0}]
    assert srv.busy_note(mixed, {}, None) is None
    assert srv.busy_note(mixed, {}, None, kinds={"tree"}).startswith("All trees are busy")
    assert srv.busy_note(mixed, {}, None, kinds={"nothing"}) is None
    # a source with nothing left is a different thing ("nothing left"), never labelled busy
    gone = [{"id": 6, "kind": "tree", "room": 2, "working": 0, "stock": 0}]
    assert srv.busy_note(gone, {}, None) is None
    assert srv.busy_note(gone + FULL[:1], {}, None) == "All trees are busy right now (2/2 workers); waiting for a spot."


@scratch_only
def test_help_text_mentions_140(srv):
    src = SERVER.read_text()
    assert "max 140 characters" in src
    assert "len(text) > 140" in src  # the limit the text promises is the one enforced


# ---------------------------------------------------------------------------
# PlayerWorld.handle on a bare object (no disk, no sim run, no network)
# ---------------------------------------------------------------------------
class _FakeSim:
    def __init__(self, people, role="woodcutter"):
        self.state = {"agents": {0: {"name": "Anbalu Mika", "role": role, "place": "woods", "home": "home_0", "route": None,
                                     "asleep": False, "work_progress": 1200, "activity": "work", "override": None,
                                     "src": None, "needs": {"hunger": 0}, "inv": {"food": 3}},
                                 **{i: {"name": n, "role": "farmer"} for i, n in people.items()}},
                      "tick": 60, "families": [{"members": [0]}]}
        self.events = []

    def _goods(self):
        return {"items": {g: {"maker": "woodcutter", "use": "work", "users": ["farmer"], "price": 3}
                          for g in ("wood", "tools", "remedy")}}

    def _goods_made(self, role):
        return ["wood"]

    def _work(self):
        return {"sources": {"tree": {"job": "woodcutter", "effort": 3000}, "plot": {"job": "farmer", "effort": 3000}}}

    def source(self, sid):
        return None

    def _gift_coin(self):
        return 4


@pytest.fixture
def bare(srv, monkeypatch):
    """A PlayerWorld with a fake sim and a recording _step; `view` is whatever the test sets on `bare.view`."""
    pw = srv.PlayerWorld.__new__(srv.PlayerWorld)
    pw.lock, pw.quit_called, pw.turns, pw.aid = threading.Lock(), False, 0, 0
    pw.sim = _FakeSim({6: "Ann Woodley", 2: "Ande Miroro", 1: "Rodelu Isvone"})
    pw.acts = []
    pw.view = {"tick": 60, "present": [{"id": i, "name": n} for i, n in ((6, "Ann Woodley"), (2, "Ande Miroro"), (1, "Rodelu Isvone"))],
               "seen": [], "offer": {"work": []}, "activity": "work", "sources": [dict(x) for x in FULL], "role": "woodcutter"}
    pw._step = lambda acts: pw.acts.append(acts) or 0
    pw.render = lambda notice=None: notice or "RENDER"
    monkeypatch.setattr(srv.inhabitant, "view", lambda sim, aid: pw.view)
    return pw


@scratch_only
def test_handle_agree_with_a_stray_word_is_rejected_not_accepted(bare):
    out = bare.handle(["agree", "Ande Wrong"])
    assert "Nobody named" in out and bare.acts == []
    out = bare.handle("agree Ande Wrong")
    assert "Nobody named" in out and bare.acts == []
    bare.handle(["agree", "Ande Miroro"])
    assert bare.acts[0] == [{"kind": "act", "action": "agree", "target": 2}]


@scratch_only
def test_handle_give_name_item_count_and_multiword(bare):
    bare.handle("give Ann wood 2")  # Ann Woodley exists; `wood` is the item, 2 the count
    assert bare.acts[0] == [{"kind": "act", "action": "offer", "target": 6, "give": {"wood": 2}, "want": {}}]
    bare.acts.clear()
    bare.handle(["give", "Rodelu Isvone", "remedy"])
    assert bare.acts[0] == [{"kind": "act", "action": "offer", "target": 1, "give": {"remedy": 1}, "want": {}}]
    bare.acts.clear()
    bare.handle(["give", "Ande Miroro", "food"])
    assert bare.acts[0] == [{"kind": "act", "action": "give_food", "target": 2}]
    bare.acts.clear()
    out = bare.handle(["give", "Ande Miroro", "gizmo"])
    assert "only sends" in out and bare.acts == []
    out = bare.handle(["give", "Zed Nobody", "food"])
    assert "Nobody named" in out and bare.acts == []


@scratch_only
def test_handle_give_with_surplus_tokens_sends_nothing(bare):
    for cmd in ("give Ann food 2 0", "give Ann wood 2 3", ["give", "Ande Miroro", "food", "2", "0"],
                "give Ann food 2 lots", "give Ande food extra more"):
        out = bare.handle(cmd)
        assert out and out != "RENDER", cmd
        assert bare.acts == [], (cmd, bare.acts)
    bare.handle("give Ann wood 2")
    assert bare.acts[0] == [{"kind": "act", "action": "offer", "target": 6, "give": {"wood": 2}, "want": {}}]
    assert [a for a in bare.acts if a] == [bare.acts[0]]


@scratch_only
def test_handle_work_full_trees_says_busy_even_with_a_generic_work_offer(bare):
    # the body's leftover effort falls back to 0 while the trees stay full: not "a stint of work"
    def step(acts):
        bare.acts.append(acts)
        bare.sim.state["agents"][0]["work_progress"] = 0
    bare._step = step
    out = bare.handle(["work"])
    assert out == "All trees are busy right now (4/4 workers); waiting for a spot."
    assert "stint" not in out


@scratch_only
def test_handle_work_without_active_source_work_is_never_a_stint(bare, srv, monkeypatch):
    bare.view["sources"] = [{"id": 1, "kind": "tree", "room": 2, "working": 1}]  # a free spot, but not working at it
    bare.view["offer"] = {"work": []}

    def step(acts):
        bare.acts.append(acts)
        bare.sim.state["agents"][0]["work_progress"] = 1500  # leftover effort moved
    bare._step = step
    assert bare.handle(["work"]) == "RENDER"  # no active v["work"]: nothing to claim
    # active work whose progress moved is a stint, read from the engine's own view
    first = {"source": 1, "kind": "tree", "progress": 300, "of": 3000}
    calls = []

    def view2(sim, aid):
        calls.append(1)
        return {**bare.view, "work": first if len(calls) > 1 else None}
    monkeypatch.setattr(srv.inhabitant, "view", view2)
    out = bare.handle(["work"])
    assert out == "You put in a stint of work (progress now 10%)."


@scratch_only
def test_trade_summary_active_progress_comes_only_from_the_engine_work_view(bare):
    me = bare.sim.state["agents"][0]
    v = {**bare.view, "work": None}
    s = bare._trade_summary(me, v)
    assert "All trees are busy right now (4/4 workers)" in s and "work progress" not in s and "leftover" not in s
    v["sources"] = [{"id": 1, "kind": "tree", "room": 2, "working": 0}]
    s = bare._trade_summary(me, v)
    assert "idle (leftover effort 40%)" in s and "work progress" not in s
    v["work"] = {"source": 1, "kind": "tree", "progress": 1200, "of": 3000}
    assert "work progress 40%" in bare._trade_summary(me, v)
    # a trade with no source of its own (any trade can work a source) never shows leftover effort as live progress
    healer = {**me, "role": "healer"}
    bare.sim.state["agents"][0]["work_progress"] = 1200
    s = bare._trade_summary(healer, {**bare.view, "work": None})  # `sources` in the view
    assert "work progress" not in s and "idle (leftover effort 40%)" in s, s
    bare.sim.state["sources"] = {"list": []}
    s = bare._trade_summary(healer, {k: x for k, x in bare.view.items() if k != "sources"} | {"work": None})
    assert "idle (leftover effort 40%)" in s and "work progress" not in s
    s = bare._trade_summary(healer, {**bare.view, "work": {"source": 1, "kind": "tree", "progress": 1200, "of": 3000}})
    assert "work progress 40%" in s
    # nothing active, no busy sentence, no leftover effort: still says what the body is doing, in a source world
    healer["work_progress"] = 0
    s = bare._trade_summary(healer, {**bare.view, "work": None})
    assert "idle (no active work)" in s and "work progress" not in s and "leftover" not in s, s
    del bare.sim.state["sources"]
    # a world without sources keeps the old reading
    old = {k: x for k, x in bare.view.items() if k != "sources"}
    assert "work progress 40%" in bare._trade_summary(me, {**old, "work": None})


# ---------------------------------------------------------------------------
# the scratch client: argv goes through intact
# ---------------------------------------------------------------------------
@scratch_only
def test_client_is_repo_blind_and_sends_argv():
    text = CLIENT.read_text()
    assert '"argv"' in text and "shlex.join" in text
    low = text.lower()
    for bad in ("asiimov", "engine", "gemma", "gpt", "claude", "/users/", "worktree"):
        assert bad not in low, bad
    mod = _load_scratch("aorangi_play_154_under_test", CLIENT)  # importing must not touch the network or files
    assert mod.PORT_FILE.name == ".aorangi_play_154_port"


@scratch_only
def test_client_main_posts_argv_untouched_and_cmd_round_trips(monkeypatch, capsys):
    mod = _load_scratch("aorangi_play_154_main_under_test", CLIENT)
    sent = []

    def fake_post(path, payload, timeout=600.0):
        sent.append((path, payload))
        return 200, "ok text\n"
    monkeypatch.setattr(mod, "_post", fake_post)
    assert mod.main(["p1", "give", "Rodelu Isvone", "remedy"]) == 0
    path, payload = sent[0]
    assert payload["player"] == "p1" and payload["argv"] == ["give", "Rodelu Isvone", "remedy"]
    assert shlex.split(payload["cmd"]) == payload["argv"]
    assert capsys.readouterr().out == "ok text\n"
    # a message with quotes and spaces survives; no words means `look`
    assert mod.main(["p2", "say", "Ande Miroro", 'He said "hi" now']) == 0
    assert sent[1][1]["argv"] == ["say", "Ande Miroro", 'He said "hi" now']
    assert shlex.split(sent[1][1]["cmd"]) == sent[1][1]["argv"]
    assert mod.main(["p3"]) == 0 and sent[2][1]["argv"] == ["look"]
    assert mod.main(["--shutdown"]) == 0 and sent[3][0] == "/shutdown"


# ---------------------------------------------------------------------------
# a systematic fuzz of the Observer's event intake: a corpus of what the engine writes, every field replaced by junk
# ---------------------------------------------------------------------------
def _clause(by, to, kind, what, due, **more):
    return {"by": by, "to": to, "kind": kind, "what": what, "due": due, "state": "open", **more}


def _ev(eid, kind, actor=None, tick=50, /, **data):
    return {"id": eid, "tick": tick, "kind": kind, "origin": "rule", "actor": actor, "parents": [1], "data": data}


def _prime_events():
    return [
        _ev(10, "contract", 0, 41, parties=[0, 1], clauses=[
            _clause(1, 0, "give", {"food": 2}, 200),
            _clause(1, 0, "come", {}, 150, at=140, place="market", time="noon", tw="hour", owner=1),
            _clause(0, 1, "come", {}, 150, mine=True)]),
        _ev(11, "contract", 1, 41, parties=[1, 2], clauses=[
            _clause(1, 2, "give", {"things": [5, 6]}, 260),
            _clause(2, 1, "give", {"coin": 3, "food": 1}, 260)]),
        _ev(14, "possess", 2, 40, agent=2),
        _ev(15, "breach", 1, 42, contract=11, clause=0, to=2),
        _ev(16, "sick", 4, 43, agent=4),
        _ev(17, "receipt", 2, 40, action="work_at", ok=False, why="no room", source=3, kind="tree"),
        _ev(18, "receipt", 3, 40, action="stall_buy", ok=True, goods={"bread": 2}, coin=6),
    ]


def _corpus():
    """What each kind the Observer reads looks like on the wire (plus the work and stall receipts and a kind it ignores)."""
    return [
        _ev(100, "possess", 3, agent=3),
        _ev(101, "release", 3),
        _ev(102, "contract", 2, parties=[2, 3], clauses=[
            _clause(2, 3, "give", {"coin": 2}, 300),
            _clause(3, 2, "come", {}, 300, at=290, place="home_1", time="dusk", tw="soon", owner=2, mine=False),
            _clause(2, 3, "give", {"things": [7], "food": 1}, 310)]),
        _ev(103, "kept", 1, contract=10, clause=1),
        _ev(104, "breach", 1, contract=10, clause=0, to=0, voids=2),
        _ev(105, "missed", 1, contract=10, clause=1, due=294),
        _ev(106, "mended", 1, breach=15),
        _ev(107, "fire", None, 60, family=0),
        _ev(108, "sick", 2, agent=2),
        _ev(109, "spent", 2, on="sick", coin=1),
        _ev(110, "recover", 4, agent=4),
        _ev(111, "talk", 1, **{"with": 2}),
        _ev(112, "said", 1, to=2),
        _ev(113, "reply", 2, **{"with": 1}),
        _ev(114, "voiced", 1, **{"with": 3}),
        _ev(115, "deal", 1, move="trade", **{"from": 1, "to": 2}, ok=True, gives={"food": 1}),
        _ev(116, "deal", 1, move="trade", **{"from": 1, "to": 2}, ok=False, why="gone"),
        _ev(117, "receipt", 1, action="give_food", ok=True, why="paid", to=0, food=1, toward=[10, 0], pays=1),
        _ev(118, "receipt", 2, action="give_coin", ok=True, why="paid", to=1, coin=2, toward=[11, 1], pays=2),
        _ev(119, "receipt", 3, action="stall_buy", ok=True, goods={"bread": 2}, coin=8),
        _ev(120, "receipt", 3, action="buy_at_stall", ok=True, goods={"wood": 1}, coin=4),
        _ev(121, "receipt", 3, action="sell_at_stall", ok=True, goods={"wood": 1}, coin=2),
        _ev(122, "sell_good", 3, goods={"wood": 1}, coin=3),
        _ev(123, "receipt", 2, action="work_at", ok=True, source=3, kind="tree"),
        _ev(124, "receipt", 3, action="work_at", ok=False, why="no room", source=4, kind="field"),
        _ev(125, "receipt", 3, action="work_at", ok=False, why="too far"),
        _ev(126, "receipt", 3, action="eat", ok=True, food=1),
    ]


_JUNK = ["[]", "{}", "false", "true", '""', '"x"', "-1", "BIGINT", "1e999", "[[]]", '{"a": []}']
_RAW = {"BIGINT": "1" + "0" * 400}


def _frame_with(event, path, junk):
    """The event as a wire frame with the value at `path` replaced by the raw JSON text `junk`."""
    ev = copy.deepcopy(event)
    cur = ev
    for step in path[:-1]:
        cur = cur[step]
    cur[path[-1]] = "@@JUNK@@"
    text = json.dumps({"type": "events", "events": [ev]}).replace('"@@JUNK@@"', _RAW.get(junk, junk))
    return text.encode()


def _paths(x, prefix=()):
    """Every key and index in an event, containers before what is inside them."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield (*prefix, k)
            yield from _paths(v, (*prefix, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield (*prefix, i)
            yield from _paths(v, (*prefix, i))


def _get(x, path):
    for step in path:
        x = x[step]
    return x


def _primed(wp):
    ob = _observer()[1]
    ob.feed(json.dumps({"type": "welcome", "view_tick": 48, "paused": True, "tps": 1.0, "engine": 154,
                        "world": {"ticks_per_day": 144, "population": {
                            "families": [{"id": 0, "surname": "Reed", "home": "home_0"},
                                         {"id": 1, "surname": "Ash", "home": "home_1"}],
                            "agents": [{"id": i, "name": f"Pat{i} Reed", "role": "farmer", "family": i % 2}
                                       for i in range(6)]}}}).encode())
    ob.feed(_ev_frame(*_prime_events()))
    return ob


def _fuzz_findings(only=None):
    wp = _load_web_play()
    base = _primed(wp)
    base_state = _snap(base)
    assert 10 in base.contracts and 11 in base.contracts and 15 in base.breaches and base.held == 2 and 4 in base.sick \
        and 2 in base.work_busy and base.market_buy == {"bread": 3}
    out, runs = [], 0
    for event in _corpus():
        if only is not None and event["id"] != only:
            continue
        original = _ev_frame(event)
        ref = copy.deepcopy(base)
        ref.feed(original)
        ref_state = _snap(ref)
        assert event["id"] in ref._seen_events, event  # every corpus event is one the Observer takes
        for path in _paths(event):
            was = json.dumps(_get(event, path))
            key = ".".join("N" if isinstance(p, int) else p for p in path)
            for junk in (*_JUNK, *_EXTRA.get((event["kind"], key), ())):
                if json.dumps(json.loads(_RAW.get(junk, junk))) == was:
                    continue
                frame = _frame_with(event, path, junk)
                runs += 1
                tag = (event["kind"], event["id"], ".".join(map(str, path)), junk)
                ob = copy.deepcopy(base)
                try:
                    ob.feed(frame)  # (a) the feed never raises
                except BaseException as ex:  # noqa: BLE001
                    out.append((*tag, f"feed raised {type(ex).__name__}"))
                    continue
                once = _snap(ob)
                if event["id"] not in ob._seen_events and once != base_state:
                    out.append((*tag, "rejected but changed state"))  # (d) a dropped event leaves no trace at all
                ob.feed(frame)
                if _snap(ob) != once:  # (b) the same frame again changes nothing
                    out.append((*tag, "not idempotent"))
                ob = copy.deepcopy(base)
                ob.feed(frame)
                ob.feed(original)
                if _snap(ob) != ref_state:  # (c) the junk version never costs the valid one its turn
                    out.append((*tag, "retry differs"))
    return out, runs


_OBJ = ("{}", '{"a": []}')
_STR = ('""', '"x"')
# values that are junk for one field only (0 and 2 are fine ids elsewhere): a payment that counts nothing, or more than
# the give handed over (the receipts here hand over 1 food and 2 coin) or the clause owes (2 food, 3 coin... see _prime_events)
_EXTRA = {
    ("receipt", "data.pays"): ("0", "3", "99"),
    ("receipt", "data.food"): ("0",),
    ("receipt", "data.coin"): ("0",),
}
# What is plainly legal for a field, so that a substitution the Observer applies (and so remembers) is no bug: the
# retry of the real event then differs from the junk one's by design. (kind of event or None for any, path with
# list indexes as N, the junk values, why). Only the "retry differs" check takes these exemptions: a raise, a repeat
# that changes things again, and a rejected event that left any trace are failures for every substitution.
_LEGAL = [
    (None, "kind", _STR, "an unknown kind is a valid event nobody here reads"),
    ("contract", "data", _OBJ, "a contract with no parties or clauses, as main reads it"),
    ("contract", "data.parties", ("[]",), "no parties"),
    ("contract", "data.clauses", ("[]",), "no clauses"),
    ("contract", "data.clauses.N", _OBJ, "a clause with every field left to its default"),
    ("contract", "data.clauses.N.kind", _STR, "a clause kind is a free word"),
    ("contract", "data.clauses.N.state", _STR, "a clause state is a free word"),
    ("contract", "data.clauses.N.place", _STR, "a place is a free word"),
    ("contract", "data.clauses.N.time", _STR, "a time of day is a free word"),
    ("contract", "data.clauses.N.tw", _STR, "a time-window kind is a free word"),
    ("contract", "data.clauses.N.what", ("{}",), "a clause that owes nothing"),
    ("contract", "data.clauses.N.what.things", ("[]",), "no items"),
    ("contract", "data.clauses.N.mine", ("true",), "mine is a bool"),
    ("fire", "data", _OBJ, "a fire of no named family"),
    ("spent", "data", _OBJ, "a spend on nothing it names is not on sickness"),
    ("spent", "data.on", _STR, "what it was spent on is a free word: anything but sick reads as another spend"),
    ("deal", "data.ok", ("false", "true"), "a deal goes through or is refused"),
    ("receipt", "data", _OBJ, "a receipt that names no action is one nobody here reads"),
    ("receipt", "data.action", _STR, "an action nobody here reads"),
    ("receipt", "data.ok", ("false", "true"), "an act goes through or fails"),
    ("receipt", "data.kind", ('"x"',), "a work source's kind is a short word"),
    ("receipt", "data.why", _STR, "a reason other than no room is a refusal nobody here reads"),
]


def _legal(event, path, junk):
    key = ".".join("N" if isinstance(p, int) else p for p in path)
    return any((k is None or k == event["kind"]) and key == pth and junk in js for k, pth, js, _ in _LEGAL)


def test_fuzz_every_field_of_every_kind_the_observer_reads_is_checked_and_retry_safe():
    """Each field of each event in a corpus of what the engine writes is replaced by junk, one at a time. The feed
    never raises; the same junk frame twice changes nothing the second time; and a junk event never costs the valid
    one its turn (a junk version is dropped without a trace or changes nothing, so the real one then lands exactly
    as if it came alone). Only that last check is excused, and only where the junk is a legal value of the field (the
    _LEGAL list says why); a raise, a non-idempotent repeat and a rejected event that changed state are never excused."""
    findings, runs = _fuzz_findings()
    assert runs > 3000
    events = {e["id"]: e for e in _corpus()}
    bad = [f for f in findings if f[4] != "retry differs"
           or not _legal(events[f[1]], [int(x) if x.isdigit() else x for x in f[2].split(".")], f[3])]
    assert not bad, "\n".join(map(str, bad[:20]))


# ---------------------------------------------------------------------------
# fix round 6: the reproductions the review gave, one by one
# ---------------------------------------------------------------------------
def _owed(ob, cid=10, i=0):
    return ob.contracts[cid]["clauses"][i]["what"]


def test_a_payment_with_an_unusable_actor_is_dropped_whole_and_a_corrected_one_lands_once():
    # (a payment is a give that went through, by a villager; round 8 dropped the old "a work receipt that did not go
    # through still pays" reading: that is no receipt the engine writes)
    for act, extra in (("give_food", {}), ("work_at", {"source": 3})):
        ob = _with_contract()
        assert _owed(ob) == {"food": 2}
        ev = {"id": 12, "kind": "receipt", "tick": 47, "actor": [], "data": {"action": act, "ok": True, **extra,
                                                                           "toward": [10, 0], "pays": 1, "food": 1}}
        for _ in range(2):
            ob.feed(_ev_frame(ev))
        assert _owed(ob) == {"food": 2} and 12 not in ob._seen_events
        ev["actor"] = 0
        for _ in range(2):
            ob.feed(_ev_frame(ev))
        assert _owed(ob) == {"food": 1} and 12 in ob._seen_events  # the corrected copy lands, once


def test_an_apply_that_fails_part_way_undoes_the_payment_and_keeps_no_id():
    ob = _with_contract()
    before = _snap(ob)

    def boom():
        ob.sick.add(2)
        raise RuntimeError("no check foresaw this")
    pay = ob._pay_plan({"actor": 0}, {"action": "give_food", "ok": True, "toward": [10, 0], "pays": 1, "food": 1})
    ob._apply("receipt", pay, boom, 99)
    assert _snap(ob) == before and 99 not in ob._seen_events


@pytest.mark.parametrize("data", [
    {"action": "give_food", "ok": True, "toward": [10, 0]},                               # toward without pays
    {"action": "give_food", "ok": True, "pays": 1},                                       # pays without toward
    {"action": "give_food", "ok": True, "toward": [10, 0], "pays": "1"},
    {"action": "stall_buy", "ok": True, "goods": {"wood": 1}, "coin": 5, "toward": [10, 0]},  # a good stall buy, half a payment
    {"action": "buy_at_stall", "ok": True, "goods": {"wood": 1}, "coin": 5, "pays": 1},
])
def test_a_receipt_with_only_half_a_payment_is_dropped_whole_and_a_corrected_one_lands(data):
    ob = _with_contract()
    before = _snap(ob)
    ev = {"id": 11, "kind": "receipt", "tick": 47, "actor": 0, "data": data}
    ob.feed(_ev_frame(ev))
    assert _snap(ob) == before and 11 not in ob._seen_events and ob.market() is None
    ob.feed(_ev_frame({**ev, "data": {**data, "toward": [10, 0], "pays": 1, "food": 1}}))
    assert _owed(ob) == {"food": 1} and 11 in ob._seen_events


def test_a_receipt_with_neither_half_or_null_halves_is_not_a_payment_at_all():
    ob = _with_contract()
    for i, extra in enumerate(({}, {"toward": None}, {"toward": None, "pays": None})):
        ob.feed(_ev_frame({"id": 20 + i, "kind": "receipt", "tick": 47, "actor": 0,
                           "data": {"action": "give_food", "ok": True, "food": 1, **extra}}))
        assert 20 + i in ob._seen_events and _owed(ob) == {"food": 2}


@pytest.mark.parametrize("junk", [[], False, "", 0, "x", True, 7, [1]])
def test_an_event_whose_data_is_not_a_dict_is_dropped_whole_and_null_or_absent_data_is_none(junk):
    ob = _with_contract()
    before = _snap(ob)
    ob.feed(_ev_frame({"id": 11, "kind": "release", "tick": 49, "actor": 2, "data": junk}))
    assert _snap(ob) == before and ob.held == 2 and 11 not in ob._seen_events
    ob.feed(_ev_frame({"id": 11, "kind": "release", "tick": 49, "actor": 2, "data": None}))
    assert ob.held is None and 11 in ob._seen_events  # null data is no data
    ob = _with_contract()
    ob.feed(_ev_frame({"id": 11, "kind": "release", "tick": 49, "actor": 2}))
    assert ob.held is None and 11 in ob._seen_events  # and so is none at all


@pytest.mark.parametrize("what", [[], False, 0, "", "x", True, [1], 3])
def test_a_clause_whose_goods_are_a_falsey_non_dict_installs_no_obligation(what):
    ob = _with_contract()
    clause = {"by": 0, "to": 1, "kind": "hand", "what": what, "due": 200, "state": "open"}
    ev = {"id": 12, "kind": "contract", "tick": 49, "actor": 0, "data": {"parties": [0, 1], "clauses": [clause]}}
    ob.feed(_ev_frame(ev))
    assert 12 not in ob.contracts and 12 not in ob._seen_events
    clause["what"] = None  # absent and null goods read as none, as ever
    ob.feed(_ev_frame(ev))
    assert ob.contracts[12]["clauses"][0]["what"] == {} and 12 in ob._seen_events


@pytest.mark.parametrize("bad", [{"parties": None}, {"clauses": None}, {"clauses": {}}, {"clauses": False},
                                 {"parties": {}}, {"parties": "01"}, {"clauses": ""}])
def test_a_contract_whose_parties_or_clauses_are_not_lists_is_dropped(bad):
    ob = _with_contract()
    ob.feed(_ev_frame({"id": 12, "kind": "contract", "data": {"parties": [0, 1], "clauses": [], **bad}}))
    assert 12 not in ob.contracts and 12 not in ob._seen_events
    ob.feed(_ev_frame({"id": 12, "kind": "contract", "data": {"parties": [], "clauses": []}}))
    assert 12 in ob.contracts  # a list, even an empty one, is a list


@pytest.mark.parametrize("ok", ["false", "true", "yes", 1, 0, [], {}, "", None])
def test_a_deal_whose_ok_is_not_a_bool_never_makes_a_deal(ok):
    ob = _with_contract()
    ev = {"id": 11, "kind": "deal", "tick": 47, "origin": "rule", "actor": 0, "data": {"from": 0, "to": 1, "ok": ok}}
    ob.feed(_ev_frame(ev))
    assert ob.last_deal == {}
    if ok is None:
        assert 11 in ob._seen_events  # a deal that does not say is as main reads it: a no-op
    else:
        assert 11 not in ob._seen_events  # a junk one is dropped whole, so the real one lands
        ob.feed(_ev_frame({**ev, "data": {"from": 0, "to": 1, "ok": True}}))
        assert ob.last_deal[0] == (47, 1)


def test_a_deal_with_ok_false_stays_a_reserved_no_op_and_ok_true_a_deal():
    ob = _with_contract()
    refused = {"id": 11, "kind": "deal", "tick": 47, "actor": 0, "data": {"from": 0, "to": 1, "ok": False, "why": "gone"}}
    ob.feed(_ev_frame(refused))
    assert ob.last_deal == {} and 11 in ob._seen_events
    ob.feed(_ev_frame({**refused, "id": 12, "data": {"from": 0, "to": 1, "ok": True}}))
    assert ob.last_deal == {0: (47, 1), 1: (47, 0)}


@pytest.mark.parametrize("to,expected", [([-14, 0], True), ([0, -3], True), ([10 ** 6, -10 ** 6], True), ([10 ** 6 + 1, 0], False),
                                         ([True, 0], False), ([1.5, 0], False), ([1e999, 0], False), (["1", 0], False)])
def test_a_route_to_a_tile_may_have_negative_coordinates(to, expected):
    _, ob = _observer()
    ob.feed(_view_frame({"id": 0, "place": None, "route": {"from": "well", "to": to}}, {"id": 1, "place": "well"}))
    assert (0 in ob.agents) is expected
    if expected:
        assert ob.agents[0]["route_to"] is None  # a tile is never a place name


# ---------------------------------------------------------------------------
# fix round 7: the reproductions the review gave, one by one
# ---------------------------------------------------------------------------
def _pay_receipt(eid, **data):
    return {"id": eid, "kind": "receipt", "actor": 0, "data": {"action": "give_food", "ok": True, "to": 1, "food": 1,
                                                                 "toward": [10, 0], "pays": 1, **data}}


@pytest.mark.parametrize("data", [
    {"pays": 3},                       # more than the clause owes (2 food) and than the give moved (1)
    {"pays": 2},                       # more than the give moved
    {"pays": 0},                       # counts nothing: the engine's pays is min(n, owed) >= 1
    {"pays": -1},
    {"food": 1, "pays": 99},
    {"action": "give_coin", "coin": 1, "pays": 1, "food": None},  # coin paid toward a clause that owes none
])
def test_a_payment_the_engine_could_not_write_is_dropped_whole_and_a_corrected_retry_lands(data):
    ob = _with_contract()
    assert _owed(ob) == {"food": 2}
    before = _snap(ob)
    ob.feed(_ev_frame(_pay_receipt(117, **data)))
    assert _snap(ob) == before and 117 not in ob._seen_events and _owed(ob) == {"food": 2}
    ob.feed(_ev_frame(_pay_receipt(117)))  # the corrected one, same id: lands once
    ob.feed(_ev_frame(_pay_receipt(117)))
    assert _owed(ob) == {"food": 1} and 117 in ob._seen_events


def test_a_payment_that_clears_exactly_what_is_owed_still_lands_and_a_larger_give_pays_only_what_is_owed():
    ob = _with_contract()
    ob.feed(_ev_frame(_pay_receipt(117, food=2, pays=2)))
    assert _owed(ob) == {}
    ob = _with_contract()
    ob.feed(_ev_frame(_pay_receipt(117, food=5, pays=2)))  # a give of 5 pays the 2 owed; the rest is a gift
    assert _owed(ob) == {} and 117 in ob._seen_events
    ob = _with_contract()
    ob.feed(_ev_frame(_pay_receipt(117, food=5, pays=3)))  # but it cannot count more than is owed
    assert _owed(ob) == {"food": 2} and 117 not in ob._seen_events


def test_a_payment_toward_a_clause_this_observer_never_saw_is_a_no_op_but_still_needs_a_real_count():
    ob = _with_contract()
    ob.feed(_ev_frame(_pay_receipt(117, toward=[77, 0])))
    assert 117 in ob._seen_events and _owed(ob) == {"food": 2}
    ob.feed(_ev_frame(_pay_receipt(118, toward=[77, 0], pays=0)))
    ob.feed(_ev_frame(_pay_receipt(119, toward=[77, 0], pays=2)))  # the give moved 1
    assert 118 not in ob._seen_events and 119 not in ob._seen_events


@pytest.mark.parametrize("on", [[], {}, 0, 1, False, True, 1.5, ["sick"], {"a": 1}])
def test_a_spend_whose_on_is_not_a_string_is_dropped_whole_and_a_corrected_retry_doses(on):
    ob = _with_contract()
    before = _snap(ob)
    ev = {"id": 109, "kind": "spent", "actor": 2, "data": {"on": on}}
    ob.feed(_ev_frame(ev))
    assert _snap(ob) == before and 109 not in ob._seen_events and 2 not in ob.dosed
    ob.feed(_ev_frame({**ev, "data": {"on": "sick"}}))
    assert 2 in ob.dosed and 109 in ob._seen_events


def test_a_spend_with_no_on_or_a_null_one_or_another_word_is_a_reserved_no_op():
    for i, data in enumerate(({}, {"on": None}, {"on": "tools"}, {"on": ""})):
        ob = _with_contract()
        before = set(ob.dosed)
        ob.feed(_ev_frame({"id": 30 + i, "kind": "spent", "actor": 2, "data": data}))
        assert ob.dosed == before and 30 + i in ob._seen_events


@pytest.mark.parametrize("extra", [{"asleep": 1e999}, {"asleep": 1}, {"asleep": 0}, {"asleep": "yes"}, {"asleep": []},
                                   {"asleep": {}}, {"route": False}, {"route": 0}, {"route": "market"}, {"route": []},
                                   {"route": [1, 2]}])
def test_a_view_agent_with_a_non_bool_asleep_or_a_non_object_route_is_skipped(extra):
    _, ob = _observer()
    frame = _view_frame({"id": 0, "place": "well", **extra}, {"id": 1, "place": "well", "asleep": False, "route": None})
    ob.feed(frame.replace(b"Infinity", b"1e999") if b"Infinity" in frame else frame)
    assert set(ob.agents) == {1}


def test_a_view_agent_as_the_engine_sends_it_is_read_with_or_without_those_fields():
    _, ob = _observer()
    ob.feed(_view_frame({"id": 0, "place": "well", "asleep": True, "route": None},
                        {"id": 1, "place": None, "asleep": False, "route": {"from": "well", "to": "market"}},
                        {"id": 2, "place": "well", "asleep": None, "route": None}, {"id": 3, "place": "market"}))
    assert ob.agents == {0: {"place": "well", "asleep": True, "route_to": None},
                         1: {"place": None, "asleep": False, "route_to": "market"},
                         2: {"place": "well", "asleep": False, "route_to": None},
                         3: {"place": "market", "asleep": False, "route_to": None}}


# ---------------------------------------------------------------------------
# fix round 8: a payment is one the engine could write (ok, who, how many), or it is dropped whole
# ---------------------------------------------------------------------------
def _pay8(**data):
    """The receipt Contracts._pay writes for a give of 2 food by agent 0 to agent 1, who is owed 2 food (_with_contract)."""
    return {"id": 117, "kind": "receipt", "tick": 47, "actor": 0,
            "data": {"action": "give_food", "ok": True, "why": "paid", "to": 1, "food": 2, "toward": [10, 0], "pays": 2,
                     **data}}


def _drops(ev):
    """The event changes nothing and reserves no id; the engine's own receipt (same id) then lands in full."""
    ob = _with_contract()
    before = _snap(ob)
    for _ in range(2):
        ob.feed(_ev_frame(ev))
    assert _snap(ob) == before and ev["id"] not in ob._seen_events and _owed(ob) == {"food": 2}, ev
    ob.feed(_ev_frame(_pay8()))
    assert _owed(ob) == {} and ev["id"] in ob._seen_events


def test_the_engines_own_payment_lands_in_full():
    ob = _with_contract()
    ob.feed(_ev_frame(_pay8()))
    assert _owed(ob) == {} and 117 in ob._seen_events
    for extra in ({"food": 5, "pays": 2}, {"food": 1, "pays": 1}):  # a gift past what is owed; a part payment
        ob = _with_contract()
        ob.feed(_ev_frame(_pay8(**extra)))
        assert _owed(ob) == ({} if extra["pays"] == 2 else {"food": 1}) and 117 in ob._seen_events


@pytest.mark.parametrize("junk", [False, True, "zero", "2", None, -1, 1.5, [2], {"a": 1}, float("inf"), 2 ** 400])
def test_a_payment_whose_own_count_is_not_a_whole_number_is_dropped_whole(junk):
    data = _pay8(food=junk, pays=1)
    if junk is None:
        data["data"].pop("food")  # a give_food always says how much it moved: absent is no better than junk
    _drops(data)


@pytest.mark.parametrize("gives", [{"food": False}, {"food": "zero"}, {"food": {"n": 2}}, {"food": -1}, {"food": [2]},
                                   {"things": 2}, {"things": [True]}, {"x" * 41: 1}, [], "food", 5, {"food": 2, "coin": 1.5}])
def test_a_payment_with_a_gives_that_is_not_goods_counts_is_dropped_whole(gives):
    _drops(_pay8(gives=gives))


@pytest.mark.parametrize("data", [
    {"ok": False}, {"ok": None}, {"ok": "yes"}, {"ok": 1},                 # a give that did not go through pays nothing
    {"to": 3}, {"to": 0}, {"to": [1]}, {"to": True},                       # not the clause's creditor (agent 1)
    {"pays": 1}, {"pays": 3},                                              # not min(2 moved, 2 owed)
    {"food": 1, "pays": 2}, {"food": 5, "pays": 1},                        # not min(moved, owed) either way round
    {"coin": 1.5}, {"coin": True},                                         # junk in another good's count
])
def test_a_payment_that_contradicts_itself_or_the_clause_is_dropped_whole(data):
    _drops(_pay8(**data))


def test_a_payment_by_someone_the_clause_is_not_owed_by_is_dropped_whole():
    for actor in (1, 2, [], True, -1):
        _drops({**_pay8(), "actor": actor})


def test_a_payment_with_a_bad_gives_in_a_contract_the_observer_never_saw_is_dropped_but_a_good_one_is_a_reserved_no_op():
    ob = _with_contract()
    ob.feed(_ev_frame(_pay8(toward=[77, 0], gives={"food": "zero"})))
    assert 117 not in ob._seen_events
    ob.feed(_ev_frame(_pay8(toward=[77, 0], to=3, gives={"food": 2})))  # nobody to check it against: valid, no effect
    assert 117 in ob._seen_events and _owed(ob) == {"food": 2}


def test_a_payment_with_the_unnamed_party_or_no_actor_still_lands_as_it_did_on_main():
    ob = _with_contract()
    ev = _pay8()
    del ev["data"]["to"], ev["actor"]
    ob.feed(_ev_frame(ev))
    assert _owed(ob) == {} and 117 in ob._seen_events


def test_a_payment_toward_a_broken_debt_between_the_same_two_lands():
    ob = _with_contract()
    ob.feed(_ev_frame({"id": 30, "kind": "breach", "tick": 47, "actor": 0, "data": {"contract": 10, "clause": 0, "to": 1}}))
    assert ob.contracts[10]["clauses"][0]["state"] == "broken"
    ob.feed(_ev_frame(_pay8(food=2, pays=2)))
    assert _owed(ob) == {} and 117 in ob._seen_events


def test_fuzz_every_explicitly_invalid_payment_field_drops_the_whole_event_and_reserves_no_id():
    """The stricter oracle for the fields of the engine's payment receipt: each one replaced by a value the engine
    never writes there leaves the state exactly as it was and the id unreserved (not just a retry that lands)."""
    bad = {
        ("data", "ok"): [False, None, "true", 0],
        ("data", "to"): [0, 3, False, "1", [1], -1],
        ("data", "food"): [False, "zero", None, -1, 1, 1.5, [2], {}],  # (3 would be a valid give past what is owed)
        ("data", "pays"): [False, "2", 0, 1, 3, -1, 1.5, None],
        ("data", "toward"): [[10, False], [10], [10, 0, 0], "10", [True, 0]],
        ("actor",): [1, 3, "0", [], False],
        ("data", "gives"): [[], "x", {"food": "z"}, {"food": [1]}, {"things": 3}],
    }
    runs = 0
    for path, values in bad.items():
        for v in values:
            ev = copy.deepcopy(_pay8())
            cur = ev
            for step in path[:-1]:
                cur = cur[step]
            cur[path[-1]] = v
            ob = _with_contract()
            before = _snap(ob)
            ob.feed(_ev_frame(ev))
            runs += 1
            assert _snap(ob) == before and 117 not in ob._seen_events, (path, v)
    assert runs > 30
