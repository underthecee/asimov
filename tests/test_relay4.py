"""relay-4 (Steering 2026-12-08 00:03Z; results/raw/realness/c3-ripple/read.md): with the relay stake's `hearsay`
part, a claim passes on past its last quoted hop as what "people say": from hop len(quote) on it keeps no teller in
its words and no quote (a `said` claim keeps its last cut words, which are all it carries), keeps its origin and who
passed it in the record, is never voiced and carries no tell, and stops at the part's `hops`."""
import collections

import pytest

from asiimov import claims, live, persist
from asiimov import sim as S
from asiimov.invariants import Checker
from asiimov.minds import StubMind
from asiimov.replay import replay

LINES = ("Could you spare me something to eat?", "The well by the mill is dry.", "Tell everyone the market opens late.")


def world(tmp_path, hearsay, days=3, seed=4):
    run = persist.start(str(tmp_path / f"w{int(hearsay)}"), seed, 60, StubMind(), relay=True, voice=True,
                        meet=True, hearsay=hearsay)
    sim, ck, bad = run.sim, None, []
    voiced = []
    q = sim._voice_queue
    sim._voice_queue = lambda y, x, c, eid: (voiced.append(c["hops"] + 1), q(y, x, c, eid))[-1]
    ck = Checker(sim)
    while sim.state["tick"] < 43:
        bad += ck.step([])
    ag = sim.state["agents"]
    me = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None and a["role"] in S.WORKPLACE
              and a["role"] != "child")
    bad += ck.step([{"kind": "possess", "agent": me}])
    bad += ck.step([{"kind": "act", "action": "go_to", "place": "market"}])
    k = 0
    while sim.state["tick"] < days * S.TICKS_PER_DAY:
        t, acts, body = sim.state["tick"], [], ag[me]
        if t % 6 == 0 and not body["asleep"] and body["route"] is None:
            near = [o for o in ag if o["id"] != me and not o["asleep"] and sim.reach(body, o)]
            if near:
                acts, k = [{"kind": "act", "action": "say", "target": near[k % len(near)]["id"],
                            "text": LINES[k % len(LINES)]}], k + 1
        bad += ck.step(acts)
    sim.finish()
    return sim, bad, voiced


def test_hearsay_passes_past_the_last_quoted_hop_and_says_no_teller(tmp_path):
    sim, bad, voiced = world(tmp_path, True)
    assert bad == []
    held = [c for a in sim.state["agents"] for c in a.get("claims", [])]
    far = [c for c in held if c["hops"] >= len(claims.RELAY["quote"])]
    assert far and max(c["hops"] for c in held) <= claims.HEARSAY["hops"]
    for c in far:
        assert c.get("hearsay") == 1 and isinstance(c["from"], int) and c["origin"] < c["id"]
        assert sim.events[c["origin"]].tick <= c["tick"]  # the cause it names came first (check 1 can verify it)
        assert c["quote"] == "" or (c["k"] == "said" and len(c["quote"].removesuffix(claims.CUT)) <= claims.RELAY["quote"][-1])
        line = claims.line(c, {c["by"]: "Ab", c["from"]: "Cd"}, S.TICKS_PER_DAY)
        assert ": People say: " in line and "Cd" not in line
    assert any(c["k"] == "said" and c["quote"] for c in far)  # a said claim stays marked as said, with its words
    assert all(h < len(claims.RELAY["quote"]) for h in voiced)  # hearsay is never said aloud
    assert replay(sim.events).state_hash() == sim.state_hash()
    # nobody can take on telling what people say
    a = next(a for a in sim.state["agents"] if any(c.get("hearsay") for c in a.get("claims", [])))
    c = next(c for c in a["claims"] if c.get("hearsay"))
    assert sim._tell_no(a, next(i for i in range(60) if i not in (a["id"], c["by"])), c) == "hearsay"


def test_a_world_without_the_part_stops_at_the_last_quoted_hop(tmp_path):
    sim, bad, _ = world(tmp_path, False)
    assert bad == [] and "hearsay" not in sim.state["stakes"]["relay"]
    held = [c for a in sim.state["agents"] for c in a.get("claims", [])]
    assert all(c["hops"] < len(claims.RELAY["quote"]) or c.get("relay") for c in held)
    assert not any(c.get("hearsay") for c in held)


def test_the_flag_goes_with_relay_and_only_to_a_new_world(tmp_path, monkeypatch):
    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    with pytest.raises(SystemExit, match="--relay-hearsay goes with --relay"):
        live.main(["--out", str(tmp_path / "x"), "--no-warm-up", "--relay-hearsay"])
    plain = str(tmp_path / "plain")
    live.LiveRunner(plain, StubMind(), 6, 12, relay=True)
    with pytest.raises(SystemExit, match="started without --relay-hearsay"):
        live.main(["--out", plain, "--no-warm-up", "--relay", "--relay-hearsay"])
    live.main(["--out", str(tmp_path / "n"), "--no-warm-up", "--agents", "8", "--sandbox", "--relay-hearsay"])
    assert serve.stakes["relay"]["hearsay"] == claims.HEARSAY
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8", "--relay", "--relay-voice"])
    assert "hearsay" not in serve.stakes["relay"]  # only its flag or the preset sets it
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert serve.stakes["relay"]["hearsay"] == claims.HEARSAY  # part of the preset since 2026-12-08
    with pytest.raises(ValueError, match="hearsay is a part of the relay stake"):
        persist.start(str(tmp_path / "v"), 1, 8, StubMind(), hearsay=True)


def test_news_of_a_wrong_passes_the_met_gate_and_other_news_does_not(tmp_path):
    sim, bad, _ = world(tmp_path, True, days=1)
    ag = sim.state["agents"]
    y = next(a for a in ag if a.get("claims"))
    x = next(a for a in ag if a["id"] != y["id"] and not sim._possessed(a) and not sim._possessed(y)
             and any(o["id"] not in sim._has_met(a) | {a["id"], y["id"]} for o in ag))
    who = next(o for o in ag if o["id"] not in sim._has_met(x) | {x["id"], y["id"]} and not sim._possessed(o))
    x["cognition"]["credulity"] = 1000  # the take-up draw always says yes
    for k in claims.HEARSAY["unmet"] + ["gave", "said"]:
        c = {"id": 0, "origin": 0, "by": who["id"], "to": y["id"], "k": k, "x": "", "quote": "", "about": [who["id"]],
             "from": who["id"], "tick": sim.state["tick"], "hops": 0, "what": "", "_test": 1}
        y["claims"] = [c]
        got = sim._gossip(y, x, sim.state["tick"])
        assert (got is c) == (k in claims.HEARSAY["unmet"]), k
    del sim.state["stakes"]["relay"]["hearsay"]  # without the part, a wrong keeps the gate too
    c["k"] = "stole"
    assert sim._gossip(y, x, sim.state["tick"]) is None
