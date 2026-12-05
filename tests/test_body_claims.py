"""body-claims-1 (engine 53; Steering 2026-12-03 13:19Z, on a finding of Review's at #132): a body a player holds
neither receives a claim nor passes one on.

relay-1 ruled that the body holds no claims, "because the player's memory is the player's own", and the engine made
none first-hand for it. But a talk pair still passed claims to a held body, and a held body passed on what its
villager held before the player took it: the player's body gossiped, silently, for the player. Now nothing passes
to or from it, in a talk pair or a `told`. What the villager held stays as it was and travels again on release, and
a tell's clock runs on. Only a world with the stake and a player differs."""
import hashlib
import json

import pytest

from asiimov import sim_claims
from asiimov.claims import RELAY, VOICE
from asiimov.events import Event
from asiimov.invariants import Checker, _body_at, relay_violations
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, Sim
from test_relay import Thieves, chat, held, known, of, others, pair, say, session, stakes, village
from test_relay2b import hashed, thieving


def take(sim, o):
    """The player takes `o` as its body (from another body: a release and a possess), with no tick passing."""
    sim._player({"kind": "possess", "agent": o["id"]})
    assert sim._possessed(o)


def let_go(sim):
    sim._player({"kind": "release"})


def news(**over):
    """A village with nobody playing where `a` has given `t` food, so `t` holds a claim about `a`, and `x` is
    someone who knows `a` and takes up whatever it hears. Returns (sim, a, t, x)."""
    sim, a, t = village(**over)
    sim._give(a, t, "give_food", 0)
    x = next(o for o in others(sim, a, t) if not o["asleep"] and o["place"] is not None
             and o["family"] not in (a["family"], t["family"]))
    sim._met(x, a["id"])
    x["cognition"]["credulity"] = 1000
    assert [c["k"] for c in held(t)] == ["gave"] and not held(x)
    return sim, a, t, x


# ------------------------------------------------------------------ a talk pair
@pytest.mark.parametrize("who", ["listener", "teller"])
def test_nothing_passes_in_a_talk_with_a_body_a_player_holds_and_it_passes_again_on_release(who):
    """Review's two finds (reviews/repros/relay-2b/bodytalk.py and possess.py): a held body took claims up in talk
    pairs, and passed on what its villager held before the player took it."""
    sim, a, t, x = news()
    assert sim._gossip(t, x, sim.state["tick"]) is held(t)[0]  # it would pass, were nobody's body held
    take(sim, x if who == "listener" else t)
    mine = json.dumps(held(t))
    assert sim._gossip(t, x, sim.state["tick"]) is None
    talks = chat(sim, t, x)  # (chat reads the log's invariant too)
    assert talks and not any("claims" in e.data for e in talks)  # the two talk all the same
    assert not held(x) and json.dumps(held(t)) == mine and "voice" not in sim.state
    let_go(sim)
    talks = chat(sim, t, x)
    assert any(e.data.get("claims") == [[x["id"], held(t)[0]["id"]]] for e in talks)
    (c,) = held(x)
    assert (c["origin"], c["from"], c["hops"]) == (held(t)[0]["origin"], t["id"], 1)


def test_a_held_body_passes_nothing_but_what_the_player_does_with_it_is_still_a_claim():
    """The rule is about passing. What the body says to a villager is that villager's own first-hand claim, as in
    relay-1: that is the player's act."""
    sim, me, t, _ = pair()
    say(sim, t, "Good day to you.")
    (c,) = held(t, "said")
    assert (c["by"], c["hops"]) == (me["id"], 0) and not held(me)


# ------------------------------------------------------------------ a tell
def asked(mind=None):
    """A held world where the body has asked `t` to tell `b`, whom `t` knows and who is somewhere else, and `t` has
    taken it on. Returns (sim, the body, t, b, the tell)."""
    sim, me, t, _ = pair(mind=mind)
    b = known(sim, t, me)
    (tell,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "tell")
    return sim, me, t, b, tell


@pytest.mark.parametrize("who", ["target", "holder"])
def test_a_talk_delivers_no_tell_to_a_held_body_or_from_one_and_does_on_release(who):
    sim, me, t, b, tell = asked()
    take(sim, b if who == "target" else t)
    open_ = json.dumps(t["relays"])
    talks = chat(sim, t, b)
    assert talks and not of(sim.events[tell.id:], "told") and not any("claims" in e.data for e in talks)
    assert json.dumps(t["relays"]) == open_ and not held(b)  # the tell stays open, as it was
    let_go(sim)
    (talk, *_) = chat(sim, t, b)
    (told,) = of(sim.events[talk.id:], "told")
    assert told.parents == [talk.id, tell.id] and "relays" not in t and held(b)[-1]["relay"] == 1


def test_no_errand_sets_off_to_a_held_body_and_one_sets_off_once_it_is_released():
    sim, me, t, b, tell = asked()
    t["override"] = None  # the test's hold let go: its time is its own
    take(sim, b)
    chk = Checker(sim)
    for _ in range(30):
        assert not chk.step([])
    assert not of(sim.events[tell.id:], "tell_due", "told") and "tried" not in t["relays"][0]
    assert not chk.step([{"kind": "release"}])
    for _ in range(40):
        if of(sim.events[tell.id:], "tell_due"):
            break
        assert not chk.step([])
    (due, *_) = of(sim.events[tell.id:], "tell_due")
    assert due.actor == t["id"] and due.data["to"] == b["id"]


def test_an_errand_under_way_tells_a_body_taken_meanwhile_nothing_and_has_had_its_try_for_the_day():
    sim, me, t, b, tell = asked()
    t["override"] = None
    chk = Checker(sim)
    for _ in range(40):
        if (t["override"] or {}).get("do") == "tell":
            break
        assert not chk.step([])
    assert t["override"]["do"] == "tell" and t["override"]["target"] == b["id"]
    assert not chk.step([{"kind": "possess", "agent": b["id"]}])
    day = sim.state["tick"] // TICKS_PER_DAY
    for _ in range(RELAY["step_ticks"] + 2):
        if (t["override"] or {}).get("do") != "tell":
            break
        assert not chk.step([])
    assert (t["override"] or {}).get("do") != "tell" and not of(sim.events[tell.id:], "told")
    (r,) = t["relays"]
    assert r["event"] == tell.id and r["tried"] == day and not held(b)


def test_a_tells_clock_runs_on_while_its_target_is_held_and_it_lapses_as_any_undelivered_tell_does():
    sim, me, t, b, tell = asked()
    t["override"] = None
    chk = Checker(sim)
    assert not chk.step([{"kind": "possess", "agent": b["id"]}])
    while not of(sim.events[tell.id:], "lapsed") and sim.state["tick"] < 3 * TICKS_PER_DAY:
        assert not chk.step([])
    (lapsed,) = of(sim.events[tell.id:], "lapsed")
    assert lapsed.actor == t["id"] and lapsed.parents == [tell.id] and lapsed.tick - tell.tick >= TICKS_PER_DAY
    assert not of(sim.events[tell.id:], "told", "tell_due") and not held(b) and sim._possessed(b)


# ------------------------------------------------------------------ the invariant, and whole worlds
def moved(events, to):
    """The log with its first `possess` put on villager `to` instead: what the log would say had the player held
    that body all along."""
    i = next(e.id for e in events if e.kind == "possess")
    return [Event(**{**json.loads(e.to_json()), **({"actor": to, "data": {"agent": to}} if e.id == i else {})})
            for e in events]


def test_the_invariant_catches_a_claim_passed_to_a_held_body_or_by_one():
    sim, me, t, b, tell = asked()
    x = next(o for o in others(sim, me, t, b) if not o["asleep"] and o["place"] is not None)
    sim._met(x, me["id"])
    x["cognition"]["credulity"] = 1000
    n = len(sim.events)
    (talk,) = [e for e in chat(sim, t, x) if "claims" in e.data]  # the body's line, passed on in a talk
    chat(sim, t, b)
    (told,) = of(sim.events[n:], "told")
    assert not relay_violations(sim.events)
    for who, kind, at in ((x, "talk", talk), (t, "talk", talk), (b, "told", told), (t, "told", told)):
        bad = relay_violations(moved(sim.events, who["id"]), n)
        assert any(v.startswith(f"event {at.id}: ") and "player's body" in v for v in bad), (kind, bad)
    assert not [v for v in relay_violations(moved(sim.events, x["id"]), n) if f"event {told.id}:" in v]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_village_passes_nothing_to_its_body_or_from_it_and_replays(seed, monkeypatch):
    """Review's bodytalk.py as a test: a thieving village with the stake, where the player holds a body from the
    first midday and then another. Every pass is counted where the engine makes it."""
    seen, real = [], sim_claims.Claims._pass

    def counted(self, y, x, c, eid, relay=False):
        seen.append((self.state.get("player", {}).get("agent"), y["id"], x["id"]))
        return real(self, y, x, c, eid, relay)

    monkeypatch.setattr(sim_claims.Claims, "_pass", counted)
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(True)
    sim = Sim(seed, 30, Thieves(), genesis=pop)
    ag, chk, bodies = sim.state["agents"], Checker(sim), []
    for day in (1, 2):  # from a midday to the next with one body, and then with another
        while sim.state["tick"] < day * TICKS_PER_DAY + TICKS_PER_DAY // 2:
            assert not chk.step([{"kind": "act", "action": "socialize"}] if bodies and sim.state["tick"] % 12 == 0 else [])
        up = [o["id"] for o in ag if not o["asleep"] and o["place"] is not None and o["id"] not in bodies]
        bodies.append(next((i for i in up if ag[i].get("claims")), up[0]))
        assert not chk.step([{"kind": "possess", "agent": bodies[-1]}])
    while sim.state["tick"] < 3 * TICKS_PER_DAY + TICKS_PER_DAY // 2:
        assert not chk.step([{"kind": "act", "action": "socialize"}] if sim.state["tick"] % 12 == 0 else [])
    sim.finish()
    held_at = _body_at(sim.events, 0, lambda e: e.kind == "talk")
    assert any(held_at[e.id] in (e.actor, e.data["with"]) for e in of(sim.events, "talk"))  # the body does talk
    assert any(body is not None for body, _, _ in seen)  # and claims pass around it meanwhile
    assert not [s for s in seen if s[0] is not None and s[0] in s[1:]]
    assert not relay_violations(sim.events)
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_day_of_play_with_the_stake_holds_the_invariant(seed):
    sim = session(seed, relay=True, check=True)
    assert of(sim.events, "tell") and not relay_violations(sim.events)


ENGINE_52 = {  # written by relay-2b's own code (ff20373): a thieving village with nobody playing, silent and voiced
    1: ("9cbd1cd15076a2d0757386f342ea978046c4245e116a33b2bd86c9066d087560",
        "1862bd6abbcd77d1136cc5663b82fbaa97aa5f657385ab349669d2fd86b961bd"),
    2: ("e70b2c5013fbb7dc8bb7d22761e14645d9e660b14106da61563ed6e846091fc4",
        "ece380314a40620953327eb65ec0fd8a0defb8a7b84de66c8c7321cbaf1117f7"),
    3: ("4ca21da16feb0cf5fee48e3a78e89ac2cd1bfa6d1cdccccccf3b4d41c5633239",
        "bc6c5ce38d981ba15fc508e42ba0b163710eacfe274f594feacb73e1ae4a715f"),
}


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_world_with_nobody_playing_is_engine_52s_log(seed, monkeypatch):
    """Only a held body changes anything: a relay world with no player, with voice or without, writes the log
    engine 52's own code wrote (apart from the engine field), but for heard-1's lines (engine 63, test_heard1: a
    line said aloud that lands out of reach is `apart` and unanswered), which this pin leaves out. A played world
    without the stake is pinned to engine 48's in test_relay.py, and that pin stands."""
    from asiimov import sim as S
    monkeypatch.setattr(S.Sim, "_far", lambda self, a, o: self._apart(a, o))
    silent, voiced = ENGINE_52[seed]
    assert hashed(thieving(seed, days=2)) == silent
    assert hashed(thieving(seed, days=2, voice=dict(VOICE))) == voiced
