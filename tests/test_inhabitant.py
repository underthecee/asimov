"""Protocol 2's inhabitant scope (plan/player-body-spec.md): an inhabitant's body, what it is sent (bar 5),
and the release of a body left held when the runner stopped (bar 2's kill case)."""
import asyncio
import hashlib
import json
import os
import random

import pytest

from asiimov import inhabitant, live, persist
from asiimov.events import read_jsonl
from asiimov.minds import MindReply, NoisyMind, StubMind
from asiimov.replay import replay
from asiimov.sim import SUB, TICKS_PER_DAY, Sim
from asiimov.worldmap import SEE, near, place_at, tile_at
from test_live import WS

SEED, AGENTS = 4, 10
FORBIDDEN = {"soul", "traits", "params", "raw_output", "prompt_hash", "mind", "values", "need_weights",
             "cognition", "population"}


def intent(iid, verb, args, seen):
    return {"type": "intent", "id": iid, "verb": verb, "args": args, "seen_tick": seen}


def log(out):
    return [l.rstrip("\n") for l in open(os.path.join(out, "events.jsonl"))]


def batch_of(out):
    """The same world run in one go with run.json's schedule: what a live world must equal."""
    cfg = persist.config(out)
    sim = Sim(cfg["seed"], cfg["agents"], StubMind())
    log = read_jsonl(os.path.join(out, "events.jsonl"))
    end = log[-1].tick
    sim.run_until(end, {t: [a for tt, a in cfg["player"] if tt == t] for t, _ in cfg["player"]})
    # time-1a: the log may end on actions taken ahead of a tick that never ran; as many as it holds, as replay does
    taken = sum(e.origin == "player" and e.tick == end for e in log)
    for a in [a for t, a in cfg["player"] if t == end][:taken]:
        sim.take(a)
    sim.finish()
    return [e.to_json() for e in sim.events]


def test_an_inhabitant_possesses_acts_and_its_leaving_releases_the_body(tmp_path):
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), SEED, AGENTS)
    for _ in range(20):
        r.step()
    assert r.inhabit(10, "c1") == "bad_agent" and r.inhabit(True, "c1") == "bad_agent"
    assert r.inhabit(3, "c1") is None
    assert r.inhabit(3, "c2") == "body_taken" and r.inhabit(4, "c2") == "body_taken"
    no = lambda iid, verb, args, scope: r.submit(intent(iid, verb, args, 20), scope=scope)["reason"]
    assert no("g1", "possess", {"agent": 5}, "god") == "inhabited"
    assert no("g2", "release", {}, "god") == "inhabited"
    assert no("g3", "act", {"action": "work"}, "god") == "inhabited"
    assert no("i1", "fire", {"family": 0}, "inhabitant") == "scope"
    assert no("i2", "release", {}, "inhabitant") == "scope"
    assert no("~x", "act", {"action": "work"}, "inhabitant") == "bad_id"
    assert r.submit(intent("g4", "fire", {"family": 1}, 20), scope="god") is None  # god keeps fire
    assert r.submit(intent("i3", "act", {"action": "rest"}, 20), scope="inhabitant") is None
    _, events, acks = r.step()
    assert [e.kind for e in events if e.origin == "player"] == ["possess", "fire", "act"]
    assert sorted(a["id"] for a in acks) == ["g4", "i3", "~possess-20-0"]
    r.step()
    r.leave("c2")  # not the inhabitant: nothing
    r.leave("c1")
    r.step()
    assert "player" not in r.sim.state and r.inhabitant is None
    assert r.inhabit(5, "c3") is None  # free again
    r.leave("c3")
    for _ in range(10):
        r.step()
    r.finish()
    assert log(out) == batch_of(out)
    assert replay(read_jsonl(os.path.join(out, "events.jsonl")))


@pytest.mark.parametrize("trial", range(12))
def test_a_body_left_held_by_a_crash_is_released_36_ticks_after_reopening(tmp_path, trial):
    """Kill while an inhabitant holds the body, at a random tick and phase; reopen with nobody coming back.
    The release is recorded ORPHAN_TICKS after the reopened view tick, and the log equals batch with that
    release scripted. Odd trials kill a second time, after reopening, before or after the release."""
    rng = random.Random(trial)
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), SEED, AGENTS, snapshot_every=24)
    kill = rng.randrange(25, 70)
    while r.sim.state["tick"] < kill:
        if r.sim.state["tick"] == 20:
            assert r.inhabit(2, "c1") is None
        if r.sim.state["tick"] > 20 and rng.random() < 0.3:
            r.submit(intent(f"a{r.sim.state['tick']}", "act", {"action": rng.choice(["work", "rest", "socialize"])},
                            r.sim.state["tick"]), scope="inhabitant")
        r.step()
    if trial % 3 == 0:
        r.close()  # a clean stop with the inhabitant still connected counts the same
    r = live.LiveRunner(out, StubMind())
    reopened = r.sim.state["tick"]
    assert r.orphan_at == reopened + live.ORPHAN_TICKS and r.sim.state["player"]["agent"] == 2
    if trial % 2:
        gap = rng.choice([5, 40])  # killed again before the release, or after it
        while r.sim.state["tick"] < reopened + gap:
            r.step()
        r = live.LiveRunner(out, StubMind())
        if gap == 5:  # still held: the count starts again from this reopen
            reopened = r.sim.state["tick"]
            assert r.orphan_at == reopened + live.ORPHAN_TICKS
        else:
            # released: either already in the view, or scheduled in run.json past a view tick that a reopen
            # rolled back to the log's last flushed tick (where the buffer cut it moves with the log's size)
            assert r.orphan_at is None and r._held_agent() is None
    while r.sim.state["tick"] < 160:
        r.step()
    r.finish()
    events = read_jsonl(os.path.join(out, "events.jsonl"))
    releases = [e for e in events if e.kind == "release"]
    assert len(releases) == 1 and "player" not in r.sim.state
    assert releases[0].tick == reopened + live.ORPHAN_TICKS
    assert log(out) == batch_of(out)


def test_a_crash_that_rolls_back_past_the_possess_still_releases_the_body(tmp_path):
    """Review of #40: a reopen re-runs ticks whose possess run.json already holds, so the view can sit
    before the possess. The body still counts as held, from the tick the possess applies."""
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 3, 8, snapshot_every=10 ** 6)
    for t in range(7):
        if t == 5:
            assert r.inhabit(2, "c1") is None
        r.step()
    assert r.sim.state["player"]["agent"] == 2
    r = live.LiveRunner(out, StubMind())  # crash: resume re-runs from genesis and drops the last tick
    assert r.sim.state["tick"] < 6 and "player" not in r.sim.state
    assert r.orphan_at == 6 + live.ORPHAN_TICKS and r.inhabit(3, "c2") == "body_taken"
    while r.sim.state["tick"] < 60:
        r.step()
    r.finish()
    assert [e.tick for e in read_jsonl(os.path.join(out, "events.jsonl")) if e.kind == "release"] == [6 + live.ORPHAN_TICKS]
    assert log(out) == batch_of(out)


def test_an_inhabitant_that_comes_back_claims_its_body_and_another_cannot(tmp_path):
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), SEED, AGENTS)
    for t in range(30):
        if t == 10:
            assert r.inhabit(6, "c1") is None
        r.step()
    r = live.LiveRunner(out, StubMind())  # crash
    assert r.inhabit(7, "c2") == "body_taken"
    for _ in range(5):
        r.step()
    assert r.inhabit(6, "c3") is None and r.orphan_at is None
    for _ in range(60):
        r.step()
    assert r.sim.state["player"]["agent"] == 6  # not released at reopen + 36
    r.leave("c3")
    r.step()
    assert "player" not in r.sim.state
    # A god-scope possession is left alone on reopen, as on a god client's disconnect.
    assert r.submit(intent("gp", "possess", {"agent": 1}, r.sim.state["tick"])) is None
    r.step()
    r = live.LiveRunner(out, StubMind())
    assert r.orphan_at is None and r.inhabit(1, "c4") == "body_taken"
    r.finish()
    assert log(out) == batch_of(out)


def _keys(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k, path
            yield from _keys(v, f"{path}.{k}")
    elif isinstance(x, list):
        for v in x:
            yield from _keys(v, path)


class KeyedNoisyMind(NoisyMind):
    """NoisyMind's own noise, rolled from a hash of the request instead of the OS (Steering 2026-12-05 12:39Z: a
    test that passes by chance is a check we can't trust). The roll depends on the request alone, so the minds
    give the same replies whatever order their calls are answered in."""

    def decide(self, req):
        reply = StubMind.decide(self, req)
        out = json.loads(reply.raw_output)
        roll = hashlib.sha256(f"{req.prompt_hash}|{req.agent_id}|{req.tick}|{req.kind}".encode()).digest()[0]
        if "plan" in out and out["plan"] and roll < 128:
            out["plan"][0]["end_h"] = max(out["plan"][0]["start_h"] + 1, out["plan"][0]["end_h"] - 1)
        elif out.get("action") == "steal" and roll < 128:
            out = {"action": "wait", "target": None, "reason": "lost nerve"}
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0.7}, "stop")


def test_an_inhabitant_is_sent_nothing_it_could_not_perceive(tmp_path):
    """Bar 5, over a 3-day world with noisy minds and an inhabitant acting from its offer every few ticks:
    every message is scanned for souls, traits, params and mind records, and for positions of anyone not
    at its place. The hello is fuzzed. The log replays to the same end hash, so building views changed nothing.
    An early message (an act that landed at once, time-1b) is read against its own view, or the last tick's: a
    hail so landed rightly carries the hailed walker's `halt`, which an empty sight set failed now and then, by
    chance (test_an_early_hail_ack_shows_only_a_walker_in_sight covers it every run)."""
    out = str(tmp_path / "w")
    runner = live.LiveRunner(out, KeyedNoisyMind(), 2, 25, mind_kind="noisy")
    end = 3 * TICKS_PER_DAY
    for _ in range(200):  # its own mind lives first, so the backlog holds its pre-possession intents
        runner.step()
    aid = min(e.actor for e in runner.sim.events if e.kind == "intent_set")
    rng = random.Random(0)
    stats = {"acts": 0, "receipts": 0, "present": 0, "offers": 0, "others": 0, "own_intents": 0, "seen": 0}
    last = {"view": None}  # the last tick's view: what an early message without its own view is read against

    def check(m, me_pos):
        bad = {k for k, _ in _keys(m)} & FORBIDDEN
        assert not bad, (bad, m["type"])
        if m["type"] in ("tick", "welcome"):
            v = m["view"]
            assert set(v) <= set(inhabitant.VIEW_KEYS)
            for p in v["present"]:  # space-1: each stands on a tile of the place it shares with the body
                assert place_at(runner.sim.map, p["pos"]) == v["place"], "a position of someone not at its place"
                stats["present"] += 1
            for p in v["seen"]:  # and the only other positions are of those in sight across open ground
                # reach-1: one that walks by later in the tick is listed with the tiles it is seen on, and those only
                r, places = v["route"], runner.sim.map["places"]  # where its own body is then: one tick behind its route
                me_at = lambda f: v["pos"] if r is None else tile_at(r, places[r["to"]]["anchor"], (v["tick"] - 1) * SUB + f, SUB)
                for f, x, y in p.get("track", [[0] + p["pos"]]):
                    assert (v["place"] is None or p["place"] is None) and near(me_at(f), [x, y], SEE), \
                        "a position of someone out of sight"
                assert p["pos"] == p.get("track", [[0] + p["pos"]])[0][1:] or p["in"][0] == 0
                assert p.get("in", [0])[0] == 0 or p["route"] is None, "the route of someone not yet in sight"
                stats["seen"] += 1
            assert "agents" not in v
        sight = m.get("view") or (last["view"] if m["type"] == "early" else None)
        here = {p["id"] for p in sight["present"] + sight["seen"]} if m["type"] in ("tick", "early") and sight else set()
        if m["type"] == "tick":
            last["view"] = m["view"]
        for e in m.get("events", ()):
            assert e["kind"] not in ("genesis", "checkpoint") and e["origin"] != "mind"
            assert (e["actor"] == aid or e["kind"] == "fire" or aid in [e["data"].get(k) for k in inhabitant.NAMES]
                    or e["actor"] in here), ("an event it could not witness", e)
            assert not (e["kind"].startswith("intent_") and e["actor"] != aid), e  # a mind's words are its own body's only
            stats["own_intents"] += e["kind"] == "intent_set" and e["actor"] == aid
            if e["actor"] not in (aid, None):  # another villager's: only what it does in plain sight
                assert e["kind"] in inhabitant.SEEN_NAMING and set(e["data"]) - {"says"} <= set(inhabitant.SEEN_NAMING[e["kind"]]), e
                if "says" in e["data"]:  # another's own words, only for its act aimed at this villager
                    assert aid in (e["data"].get("to"), e["data"].get("with")), e
                    assert e["kind"] in ("ask", "meet") or e["data"]["action"] in inhabitant.SAYS_ACTS, e
                assert e["kind"] != "receipt" or e["data"].get("to") == aid, e
                stats["others"] += 1

    async def main():
        ready = asyncio.get_running_loop().create_future()
        task = asyncio.ensure_future(live.serve(runner, port=0, tps=1000, paused=True,
                                                started=lambda port, hub: ready.set_result(port)))
        port = await ready
        for agent in (25, -1, "4", None, [4], 4.0):
            c = await WS.connect(port)
            c.send({"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": agent})
            assert (await c.recv())["reason"] == "bad_agent" and await c.recv() is None
        c = await WS.connect(port)
        c.send({"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": aid})
        w = await c.recv()
        assert w["type"] == "welcome" and w["world"]["me"]["id"] == aid and set(w["verbs"]) == {"act"}
        check(w, None)
        taken = await WS.connect(port)
        taken.send({"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": 5})
        assert (await taken.recv())["reason"] == "body_taken"
        god = await WS.connect(port)
        god.send({"type": "hello", "protocol": 3})
        await god.until("welcome")
        god.send({"type": "control", "op": "run"})
        acts, receipts = {}, {}
        while True:
            m = await c.recv()
            check(m, None)
            if m["type"] == "ack" and m["status"] == "applied":
                acts[m["event"]] = m["id"]
            if m["type"] not in ("tick", "early"):
                continue
            for e in m["events"]:  # its ack follows the tick, or (E4) the early message of a mid-tick act
                if e["kind"] == "receipt" and e["actor"] == aid and e["parents"]:
                    receipts[e["parents"][0]] = e["data"]["why"]
            if m["type"] == "early":
                continue
            v = m["view"]
            stats["offers"] += bool(v["offer"])
            if v["offer"] and rng.random() < 0.2:
                action = rng.choice(sorted(v["offer"]))
                args = {"action": action}
                if v["offer"][action]:
                    args["target"] = rng.choice(v["offer"][action])
                c.send(intent(f"i{v['tick']}", "act", args, v["tick"]))
                stats["acts"] += 1
            if v["tick"] >= end:
                break
        god.send({"type": "control", "op": "pause"})
        await god.until("status")
        c.w.close()
        god.send({"type": "control", "op": "step"})
        await god.until("tick")
        while "player" in runner.sim.state:  # the release lands on the next tick the hub runs
            god.send({"type": "control", "op": "step"})
            await god.until("tick")
        stats["receipts"] = len(set(acts) & set(receipts))
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    runner.finish()
    assert stats["acts"] > 20 and stats["receipts"] >= stats["acts"] - 2 and stats["present"] and stats["seen"] and stats["offers"] and stats["others"] and stats["own_intents"]
    events = read_jsonl(os.path.join(out, "events.jsonl"))  # noisy minds: replay the recorded replies
    assert replay(events).state_hash() == events[-1].data["hash"]


def test_an_early_hail_ack_shows_only_a_walker_in_sight(tmp_path):
    """reach-1 and time-1b: a hail lands at once, and its early ack shows the hailed walker's `halt`, by someone
    in the sight of the view sent with it. Over the runner with no clock, so every run hails and its halts are
    checked. take_due's early events are the act's own chain, so this checks what an early ack carries, not the
    witness filter (Review of #153: with that filter planted away it still passes)."""
    r = live.LiveRunner(str(tmp_path / "w"), KeyedNoisyMind(), 2, 25, mind_kind="noisy")
    for _ in range(200):
        r.step()
    aid = min(e.actor for e in r.sim.events if e.kind == "intent_set")
    assert r.inhabit(aid, "c1") is None
    r.step()
    halts = 0
    for k in range(400):
        v = inhabitant.view(r.sim, aid)
        if v["offer"].get("hail"):
            iid = f"h{k}"
            ack = r.submit(intent(iid, "act", {"action": "hail", "target": v["offer"]["hail"][0]}, r.sim.state["tick"]),
                           client="c1", scope="inhabitant", f=0)
            assert ack is None
            (got, ack, seen, view), = r.take_due()
            assert got == iid and ack["status"] == "applied" and view is not None
            sight = {p["id"] for p in view["present"] + view["seen"]}
            for e in seen:
                if e["actor"] in (aid, None) or aid in [e["data"].get(n) for n in inhabitant.NAMES]:
                    continue
                assert e["actor"] in sight and set(e["data"]) <= set(inhabitant.SEEN_NAMING[e["kind"]]), e
                halts += e["kind"] == "halt"
        if halts >= 2:
            break
        r.step()
    assert halts >= 2


def test_an_act_that_never_reached_the_villager_is_not_witnessed_and_the_village_s_names_are_known():
    """Client pass before 16b's rated session: a receipt aimed at the villager that failed because it was away
    or asleep is something it never saw; and a villager knows everyone's name and role, nothing more."""
    e = {"kind": "receipt", "origin": "rule", "actor": 2, "tick": 5,
         "data": {"action": "ask_food", "ok": False, "to": 7}, "parents": []}
    for why, seen in (("target not here", False), ("target asleep", False), ("no coin", False), ("refused", True), ("gave", True)):
        assert inhabitant.witnessed({**e, "data": {**e["data"], "why": why}}, 7, set(), -1) is seen, why
        held = {**e, "data": {**e["data"], "why": why}, "parents": [1, 2]}  # settles an ask it saw: always closed
        assert inhabitant.witnessed(held, 7, set(), -1), why
    sim = Sim(3, 12, StubMind())
    people = inhabitant.welcome_world(sim, 4)["people"]
    assert [p["id"] for p in people] == list(range(12))
    assert all(set(p) == {"id", "name", "role"} for p in people)


def test_the_view_says_who_has_food_and_who_has_food_to_spare():
    """`has_food`: any food at all. `spare`: food beyond the one they keep, which is what an ask, a buy or a
    trade can reach (sim: "nothing to spare" at 1 or less). The dry run of 2026-11-26 read "(has food)" beside
    a villager whose refusal said they had nothing to spare; the client now tags on `spare`."""
    sim = Sim(4, 30, StubMind())
    sim.run_until(TICKS_PER_DAY // 2)
    seen = set()
    for a in sim.state["agents"]:
        if a["asleep"] or a["place"] is None:
            continue
        for p in inhabitant.view(sim, a["id"])["present"]:
            food = sim.state["agents"][p["id"]]["inv"]["food"]
            assert (p["has_food"], p["spare"]) == (food > 0, food > 1)
            seen.add(min(food, 2))
    assert seen == {0, 1, 2}  # none, only the one they keep, and some to spare


def test_a_coin_gift_to_the_body_keeps_its_count():
    """67's AI playtest (C3), Review of #156: a villager's give_coin hands over a meal's price, and the body is told how
    much came (the client says "X gave you 3 coin"); scrub had dropped `coin` from another's receipt."""
    e = {"id": 9, "tick": 80, "kind": "receipt", "origin": "chance", "actor": 4, "parents": [8],
         "data": {"action": "give_coin", "ok": True, "why": "gave", "to": 3, "coin": 3}}
    assert inhabitant.scrub(e, 3)["data"] == {"action": "give_coin", "ok": True, "why": "gave", "to": 3, "coin": 3}


def test_a_sayback_ask_is_in_the_view_with_its_question_and_the_agree_chip_settles_it():
    """Engine 157 (Wave D G1; plan 02 C4): the villager's say-back of the body's own promise ("Do you mean you'll bring
    me 2 coin ...?") is one of the view's asks, with the question it asks, and offer.agree / offer.decline name the
    asker; the `ask` event itself stays unwitnessed (its reply carries the question). The agree chip confirms it as a
    typed yes would (sim_twoway.SAYBACK_CHIP_OK), and the ask leaves the view."""
    from test_sayback_and_acts_bridge import LINE, drafts, step, world
    sim = world()
    ask, = [e for e in step(sim, LINE) if e.kind == "ask"]
    v = inhabitant.view(sim, 0)
    q, = v["asks"]
    assert (q["from"], q["action"], q["question"]) == (1, "sayback", ask.data["question"])
    assert q["question"] == "Do you mean you'll bring me 2 coin at the market at 12:00 tomorrow?"
    assert v["offer"]["agree"] == [1] and v["offer"]["decline"] == [1]
    assert not inhabitant.witnessed(vars(ask), 0, {1}, ask.tick)
    events = step(sim, actions=[{"kind": "act", "action": "agree", "target": 1}])
    act, = [e for e in events if e.kind == "act" and e.origin == "player"]
    con, = [e for e in events if e.kind == "contract"]
    assert con.data["confirmed"] == act.id and con.data["clauses"] == [ask.data["clause"]] and not drafts(sim)
    v = inhabitant.view(sim, 0)  # (another villager may ask the body something meanwhile: its own ask, not this one)
    assert not [x for x in v["asks"] if x["from"] == 1] and 1 not in v["offer"].get("agree", [])
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
