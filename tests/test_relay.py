"""relay-1 (plan/relay-1-spec.md R1-R9; Steering 2026-12-03 03:52Z, 03:55Z, 03:58Z): what a villager is told can travel.

What a player's body says and does becomes a claim its hearer holds, a record in that villager's own state and never
a fact of the world. A claim passes one hop at a time in the talks villagers already have, losing detail by rule: its
quote is cut, and two hops out the one it was said to is "someone". A villager's answer may take a `tell` on itself:
the mind names whom, the engine holds what (the line), runs the errand in the villager's free time, and writes
`told`, or `lapsed` at its bedtime the day after. Claims reach the answer, plan and reflect prompts through one
function. All of it sits behind the `relay` stake: a world without it, or with no player, is engine 48's.

relay-1b (engine 50; the words read B4's fixes, plan/relay-1-spec.md F-a to F-e): the answer opens with the true state
of each message it took on for the speaker; someone it is already to tell is not offered again; `tell` comes before
`says`; a stranger the line names can be told; and the day's cap is a queue (3 tells to an errand day, 6 open).

relay-2a (engine 51; plan/relay-1-spec.md S1 to S5, the act kinds as ruled 2026-12-03 08:00Z): what one villager does
to another is a claim too, held first-hand by the one it was done to: a noticed theft, a gift, an ask that was met or
refused, a refused sale. A sale that went through makes none. A talk pair passes the highest kind first, and a holder
past `keep` drops the lowest first. A world with nobody playing now differs from the one without the stake, but only
in what its talks pass."""
import hashlib
import json
import random

import pytest

from asiimov import claims, inhabitant, live, llm, memory, persist, verbs
from asiimov import sim as S
from asiimov.claims import CUT, HEADING, RANK, RELAY, TELL_STATES, WORDS, cut, line, said, tell_key, words
from asiimov.events import Event
from asiimov.invariants import Checker, claim_violations, relay_violations, state_violations
from asiimov.minds import MindReply, MindRequest, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import SAY_MAX, TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.things import DEFAULTS
from test_player_ask import scene
from test_talk1 import hold
from test_things import replays

NEW_KINDS = ("tell", "tell_due", "told", "lapsed")
LONG = ("The miller's cart broke an axle by the ford this morning and half the flour is in the river, so bread will "
        "be short until the new moon.")
assert RELAY["quote"][0] < len(LONG) <= SAY_MAX


class Rec(StubMind):
    """The stub, keeping every request the engine hands it."""

    def __init__(self):
        self.reqs = []

    def decide(self, req):
        self.reqs.append(req)
        return super().decide(req)

    def of(self, kind, agent=None):
        return [r for r in self.reqs if r.kind == kind and agent in (None, r.agent_id)]


class Tells(Rec):
    """The stub, whose every answer names `whom` in its `tell` field, whatever the prompt offered."""

    def __init__(self, whom):
        super().__init__()
        self.whom = whom

    def decide(self, req):
        reply = super().decide(req)
        if req.kind != "answer":
            return reply
        return MindReply(json.dumps({**json.loads(reply.raw_output), "tell": self.whom}, sort_keys=True), self.model,
                         {"temperature": 0}, "stop")


@pytest.fixture(params=[False, True], ids=["says_then_tell", "tell_then_says"])
def order(request, monkeypatch):
    """relay-1b (F-c, as B4-2 left it): both orders of an answer's `tell` and `says`, the words read B4-3's two
    arms. Returns the two fields' names in the reply's order, and the schema line's text for them."""
    monkeypatch.setattr(claims, "TELL_BEFORE_SAYS", request.param)
    return (["tell", "says"], '"tell":"a name|nobody","says":"..."') if request.param else \
        (["says", "tell"], '"says":"...","tell":"a name|nobody"')


def stakes(relay=True, **over):
    """Build 1's sandbox stakes, and relay-1's on top (`over`: its parameters where they differ)."""
    return {**json.loads(json.dumps(S.DEFAULT_STAKES)), "things": json.loads(json.dumps(DEFAULTS)), "hold": dict(S.HOLD),
            "talk": {"typed": 1, "consent": "private"},
            **({"relay": {**json.loads(json.dumps(RELAY)), **over}} if relay else {})}


def world(seed=5, n=40, relay=True, mind=None, **over):
    """A sandbox world at midday with an awake adult body possessed. Returns (sim, the body)."""
    pop = generate_population(seed, n)
    pop["stakes"] = stakes(relay, **over)
    sim = Sim(seed, n, mind or StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    return sim, sim.state["agents"][b]


def listener(sim, me, kin=None):
    """An awake adult at the body's place (`kin`: of its family, or not)."""
    fam = sim.state["families"][me["family"]]["members"]
    return next(o for o in sim.state["agents"] if o["id"] != me["id"] and o["place"] == me["place"] and not o["asleep"]
                and o["role"] in WORKPLACE and (kin is None or (o["id"] in fam) == kin))


def pair(seed=5, kin=None, mind=None, relay=True, **over):
    """A world with the body and a villager at its place, both kept there (a test's shortcut: such a log doesn't
    replay), each with 6 food and 40 coin. Returns (sim, the body, the villager, the mind)."""
    mind = mind or Rec()
    sim, me = world(seed, relay=relay, mind=mind, **over)
    t = listener(sim, me, kin)
    hold(sim, t["id"])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    return sim, me, t, mind


def known(sim, t, me, away=True):
    """Someone `t` has met outside its family who isn't the body, awake and (`away`) somewhere else."""
    ag = sim.state["agents"]
    fam = set(sim.state["families"][t["family"]]["members"])
    return next(ag[i] for i in sorted(sim._has_met(t) - fam - {me["id"], t["id"]})
                if not ag[i]["asleep"] and not (away and sim._together(t, ag[i])))


def acquainted(sim, t, me, k):
    """`k` people `t` has met, by id: those it has, and (a test's shortcut) others it is made to have met."""
    ag = sim.state["agents"]
    for o in others(sim, me, t):
        if len(sim._has_met(t) - {me["id"], t["id"]}) >= k:
            break
        sim._met(t, o["id"])
    return [ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"]})][:k]


def stranger(sim, t, me):
    """Someone `t` has never met and doesn't stand with."""
    return next(o for o in sim.state["agents"] if o["id"] not in sim._has_met(t) | {me["id"], t["id"]}
                and not sim._together(t, o))


def say(sim, to, text):
    """The body says `text` to `to` and the villager answers. Returns the events of the two ticks."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "say", "target": to["id"], "text": text}])
    sim.step([])
    assert not state_violations(sim)
    bad = relay_violations(sim.events, n)
    assert not bad, bad
    return sim.events[n:]


def act(sim, action, to, **more):
    n = len(sim.events)
    sim.step([{"kind": "act", "action": action, "target": to["id"], **more}])
    sim.step([])
    assert not state_violations(sim)
    return sim.events[n:]


def of(evs, *kinds):
    return [e for e in evs if e.kind in kinds]


def held(a, k=None):
    """The claims `a` holds, oldest first (of kind `k`)."""
    return [c for c in a.get("claims", []) if k is None or c["k"] == k]


def chat(sim, y, x, place="woods"):
    """Stand two villagers together and run the tick's talk rule with only them at the place, both sure to speak (a
    test's shortcut past waiting for the two to meet). Returns their talk events."""
    aside = [o for o in sim.state["agents"] if o not in (x, y) and o["place"] == place and not o["asleep"]]
    was = [{k: o[k] for k in ("place", "activity", "asleep", "route")} for o in (x, y)]
    for o in (x, y):
        o.update(place=place, activity="socialize", asleep=False, route=None)
        o["traits"]["extraversion"] = 4000
    n = len(sim.events)
    for o in aside:
        o["asleep"] = True
    sim._talk_pairs()
    for o in aside:
        o["asleep"] = False
    for o, w in zip((x, y), was):  # and back where they stood
        o.update(w)
    assert not state_violations(sim)
    bad = relay_violations(sim.events, n)
    assert not bad, bad
    return [e for e in sim.events[n:] if e.kind == "talk" and {e.actor, e.data["with"]} == {x["id"], y["id"]}]


def credulous(sim, x, me, yes=True):
    """`x` has met the body, and takes up whatever it is told (or nothing)."""
    sim._met(x, me["id"])
    x["cognition"]["credulity"] = 1000 if yes else 0
    return x


def others(sim, *not_these):
    skip = {o["id"] for o in not_these}
    return [o for o in sim.state["agents"] if o["id"] not in skip and o["role"] in WORKPLACE]


# ------------------------------------------------------------------ the words
def test_a_quote_is_cut_at_a_word_and_says_it_was_cut():
    assert cut("A short line.", 120) == "A short line." and cut("", 30) == ""
    once = cut(LONG, 120)
    assert once.endswith(CUT) and len(once) - len(CUT) <= 120 and LONG.startswith(once[:-len(CUT)])
    assert LONG[len(once) - len(CUT)] == " " and once[-len(CUT) - 1].isalnum()  # at a word, with no comma left hanging
    twice, thrice = cut(once, 60), cut(cut(once, 60), 30)
    assert twice.endswith(CUT) and not twice.endswith(CUT * 2) and len(twice) - len(CUT) <= 60
    assert thrice.endswith(CUT) and len(thrice) - len(CUT) <= 30 and once.startswith(thrice[:-len(CUT)])
    assert cut(once, 120) == once and cut(twice, 60) == twice  # one already cut that fits stays as it is
    assert cut("x" * 200, 30) == "x" * 30 + CUT  # no word to cut at
    assert cut("So, well, ... " + "y" * 40, 14) == "So, well" + CUT


@pytest.mark.parametrize("k", sorted(WORDS))
def test_a_claims_sentence_loses_the_hearer_two_hops_out_and_never_the_one_it_is_about(k):
    first, second, third = (words(k, "2 coin", "Ada Lu", "Ben Ro", h) for h in (0, 1, 2))
    for s in (first, second, third):
        assert "Ada Lu" in s and "{" not in s
    assert "Ben Ro" not in first and (" me" in first or first.startswith("I "))
    assert "Ben Ro" in second and " me" not in second
    assert "Ben Ro" not in third and ("someone" in third or third.startswith("Someone"))
    assert ("2 coin" in first) == ("{x}" in WORDS[k]) == ("2 coin" in third)  # the kind's detail stays (R3: true gists)


def test_a_claims_line_names_its_day_and_its_teller():
    c = {"tick": 3 * TICKS_PER_DAY + 5, "hops": 0, "by": 1, "from": 1, "what": "Ada Lu said to me", "quote": "Hello."}
    names = {1: "Ada Lu", 2: "Ben Ro"}
    assert said(c) == 'Ada Lu said to me: "Hello."' and said({**c, "quote": ""}) == "Ada Lu said to me"
    assert line(c, names, TICKS_PER_DAY) == '- Day 4: Ada Lu said to me: "Hello."'
    on = {**c, "hops": 1, "from": 2, "what": "Ada Lu said to Ben Ro"}
    assert line(on, names, TICKS_PER_DAY) == '- Day 4: Ben Ro told me: Ada Lu said to Ben Ro: "Hello."'
    assert line({**on, "relay": 1}, names, TICKS_PER_DAY) == '- Day 4: Ben Ro told me, as Ada Lu asked: Ada Lu said to Ben Ro: "Hello."'


# ------------------------------------------------------------------ R8: worlds without the stake, or without a player
def body(sim):
    return "".join(e.to_json() + "\n" for e in sim.events if e.kind not in ("genesis", "checkpoint", "end"))


class Thieves(StubMind):
    """The stub, whose dishonest steal whenever a deliberation's menu lets them, once a day each: a village where
    villagers do things to each other within a test's two days."""

    def __init__(self):
        self.stole = {}

    def decide(self, req):
        v, day = req.view, req.tick // TICKS_PER_DAY
        if req.kind == "deliberate" and "steal" in v.get("offer", ()) and v["traits"]["honesty"] < 350 \
                and self.stole.get(req.agent_id) != day:
            there = [p for p in v["present"] if p["has_food"] and not p["kin"]]
            if there:
                self.stole[req.agent_id] = day
                return MindReply(json.dumps({"action": "steal", "target": there[0]["id"], "reason": "", "goal": "",
                                             "then": []}, sort_keys=True), self.model, {"temperature": 0}, "stop")
        return super().decide(req)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_world_with_no_player_differs_with_the_stake_only_in_what_its_talks_pass(seed):
    """S5, the no-player bar: villagers' acts are claims now, so the world with the stake is no longer the one
    without, event for event. But a claim moves nothing (S4): every event is the same but a `talk`, which also
    names the claims it passed and cites them; a mind's own call, whose prompt now shows what it was told; and a
    `sleep`, whose counts are of what that reflection kept. No act, receipt, meal or step differs. It holds every
    invariant and replays exactly."""
    logs = []
    for relay in (False, True):
        pop = generate_population(seed, 40)
        pop["stakes"] = stakes(relay)
        sim = Sim(seed, 40, Thieves(), genesis=pop)
        check = Checker(sim)
        while sim.state["tick"] < 3 * TICKS_PER_DAY:
            bad = check.step([])
            assert not bad, bad
        sim.finish()
        assert replay(sim.events).state_hash() == sim.state_hash()
        logs.append([e for e in sim.events if e.kind not in ("genesis", "checkpoint", "end")])
        if relay:
            cs = [c for a in sim.state["agents"] for c in a.get("claims", [])]
            assert {c["k"] for c in cs} >= {"rob_tried"} and any(c["hops"] for c in cs)  # made, and passed on
            assert not any(a.get("relays") for a in sim.state["agents"])  # nobody asked anyone to tell anyone
    plain, staked = logs
    assert len(plain) == len(staked)
    passed = told = 0
    for e, f in zip(plain, staked):
        if e.kind == "talk" and "claims" in f.data:
            passed += 1
            assert {**f.data, "claims": None} == {**e.data, "claims": None} and set(e.parents) <= set(f.parents)
            assert (e.id, e.tick, e.actor, e.origin) == (f.id, f.tick, f.actor, f.origin)
        elif e.origin == "mind" and e.mind["prompt_hash"] != f.mind["prompt_hash"]:
            told += 1
            assert (e.id, e.kind, e.tick, e.actor, e.data, e.parents) == (f.id, f.kind, f.tick, f.actor, f.data, f.parents)
            if e.kind != "mind_reflect":  # the stub's reflection keeps what speaks of a theft, told or seen
                assert e.mind["raw_output"] == f.mind["raw_output"]
        elif e.kind == "sleep":
            assert (e.id, e.tick, e.actor, e.parents, set(e.data)) == (f.id, f.tick, f.actor, f.parents, set(f.data))
        else:
            assert e.to_json() == f.to_json()
    assert passed and told


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("label", ["48", "49", "50", "51", "52", "53", "54", "55", "56"])
def test_the_golden_world_under_an_earlier_engines_label_is_that_engines_log(monkeypatch, label):
    """relay-1 (49), relay-1b (50), relay-2a (51), relay-2b (52) and body-claims-1 (53) change only a world that holds
    the stake, answer-stays (54) only a world where a player speaks or makes an offer, contract-1 (55) only a world
    that holds its own stake, and relay-3 (56) only a world whose relay stake holds `come`. contract-1b (57) counts
    days from 1 in every word the engine writes, which moves every prompt; with the old count (the fixture
    days_from_0) nothing else has moved."""
    from test_world import FIRE, GOLDEN, run
    monkeypatch.setattr(S, "ENGINE_VERSION", label)
    s = run(StubMind(), agents=20, days=2, seed=3, player=FIRE)
    assert hashlib.sha256("".join(e.to_json() + "\n" for e in s.events).encode()).hexdigest() == GOLDEN[label]


ENGINE_48_SESSION = {  # written by engine 48's own code (main 0379c41) for session() below, without the stake
    1: "96af732e836684446424a418a67f3fa1764be4eef58010309f4d30917abf0558",
    2: "1a09b3e66d8ebcb24e0a873482fd5dd7448b6d6dccb1ad2f0cc4fb09fb9552f4",
    3: "4d3307cf53880f5bc918bdc4971d0c142f4c2e9ecf4c86a649a737e5adcbc779",
}


def session(seed, relay, check=False):
    """A day of play in a sandbox world: lines (half of them asking for a relay), asks, gifts, thefts and offers."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(relay)
    sim = Sim(seed, 30, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    me, rng = ag[b], random.Random(seed)
    step = Checker(sim).step if check else (lambda acts: sim.step(acts) or [])
    for i in range(TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(me, o)]
        acts = []
        if near and i % 4 == 0:
            t = rng.choice(near)
            n = ag[rng.choice([o for o in range(30) if o not in (b, t)])]["name"]
            acts = [{"kind": "act", "action": "say", "target": t,
                     "text": rng.choice((f"Please tell {n} I said hi.", "Good day to you."))}]
        elif near and i % 4 == 1:
            acts = [{"kind": "act", "action": rng.choice(("ask_food", "give_food", "buy_from", "steal")),
                     "target": rng.choice(near)}]
        elif near and i % 4 == 2:
            acts = [{"kind": "act", "action": "offer", "target": rng.choice(near), "give": {"coin": rng.randint(1, 3)},
                     "want": rng.choice(({}, {"food": 1}))}]
        bad = step(acts)
        assert not bad, bad
    sim.finish()
    return sim


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_without_the_stake_is_engine_48s(monkeypatch, seed):
    """R8: a day of lines, asks, gifts, thefts and offers in a world without the stake writes the log engine 48's
    own code wrote for it (its hash, taken at main 0379c41), apart from the engine field."""
    # answer-stays (engine 54) keeps a villager with a line or an offer still to answer from setting off, which
    # these pins predate; this test is about the relay stake, so it runs with the rule set aside (the pins then still hold
    # byte for byte, which is also the proof that the rule moves nothing else in a player's world).
    # tests/test_answer_stays.py covers the rule itself.
    # deliberate-fly (65) lets a held player world's deliberations fly from t to t+2, which these pins predate; set
    # aside here (tests/test_deliberate_fly.py covers the rule itself)
    monkeypatch.setattr(S, "FLOWN", ("plan", "reflect"))
    monkeypatch.setattr(S.Sim, "_owes_answer", lambda self, a: False)
    sim = session(seed, relay=False)
    text = "".join(e.to_json() for e in sim.events[1:] if e.kind != "checkpoint")
    assert hashlib.sha256(text.encode()).hexdigest() == ENGINE_48_SESSION[seed]
    assert sim.events[0].data["engine"] == S.ENGINE_VERSION and "relay" not in sim.events[0].data["population"]["stakes"]
    assert not any(e.kind in NEW_KINDS or "tell" in e.data or "claims" in e.data for e in sim.events[1:])
    assert not any("claims" in a or "relays" in a or "relayed" in a or "tell_day" in a for a in sim.state["agents"])


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_with_the_stake_holds_every_invariant_and_replays(seed):
    sim = session(seed, relay=True, check=True)
    ev, ag = sim.events, sim.state["agents"]
    assert ev[0].data["population"]["stakes"]["relay"] == RELAY
    assert not relay_violations(ev)
    tells = of(ev, "tell")
    assert tells and any(a.get("claims") for a in ag)
    for t in tells:  # each tell ends once, or is still open at the day's end
        ends = [e for e in of(ev, "told", "lapsed") if e.parents[-1] == t.id]
        still = any(r["event"] == t.id for r in ag[t.actor].get("relays", []))
        assert len(ends) + still == 1, t
    ends = [d for a in ag for d in a.get("relayed", [])]
    assert ends and {d["end"] for d in ends} <= {"told", "lapsed"}
    for a in ag:  # R12: each end a holder keeps is one the log wrote, for a claim it still holds
        for d in a.get("relayed", []):
            assert any(e.kind == d["end"] and e.actor == a["id"] and (e.data["to"], e.data["for"]) == (d["to"], d["for"])
                       for e in ev) and any(c["origin"] == d["origin"] for c in held(a))
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()


def test_a_mind_that_names_someone_in_a_world_without_the_stake_takes_nothing_on():
    mind = Tells("Nobody Real")
    sim, me, t, _ = pair(relay=False, mind=mind)
    evs = say(sim, t, f"Please tell {known(sim, t, me)['name']} I said hi.")
    (r,) = of(evs, "reply")
    assert "tell" not in r.data and "tell_no" not in r.data and not of(evs, *NEW_KINDS)
    assert "tell" not in mind.of("answer")[-1].view and '"tell"' not in mind.of("answer")[-1].prompt
    assert "claims" not in t and "relays" not in t


# ------------------------------------------------------------------ R1, R2: a line or an act becomes a claim
def test_what_the_player_says_is_a_claim_its_hearer_holds_first_hand():
    sim, me, t, _ = pair()
    b, s = known(sim, t, me), stranger(sim, t, me)
    evs = say(sim, t, f"Have you seen {b['name']} or {s['name']}? " + LONG[:60])
    (sd,) = of(evs, "said")
    (c,) = held(t)
    assert c == {"id": sd.id, "origin": sd.id, "by": me["id"], "to": t["id"], "k": "said", "x": "",
                 "quote": sd.data["text"], "about": [me["id"]] + [i for i in c["about"][1:]], "from": me["id"],
                 "tick": sd.tick, "hops": 0, "what": f"{me['name']} said to me"}
    assert set(c["about"][1:]) == {b["id"], s["id"]}  # the villagers its words name, met or not
    assert sim.claims(t) == [c] and sim.claims(t, about=[b["id"]]) == [c] and sim.claims(t, about=[t["id"]]) == []
    assert "claims" not in me and not any("claims" in o for o in others(sim, me, t))  # the reply is no claim of the body's
    say(sim, t, LONG)
    first, second = held(t)
    assert sim.claims(t) == [second, first]  # the reader: newest first, each with its id (R6a)
    assert second["quote"] == cut(LONG, RELAY["quote"][0]) and second["quote"].endswith(CUT)


def test_a_claim_moves_nothing_in_the_world():
    """R1, R4: a claim is a record in its holder's state. Against a twin without the stake, a session of plain
    lines leaves every villager with the same goods, feelings, beliefs and whereabouts: only what they hold of
    claims, and the notes of what they were told, differ."""
    ends = []
    for relay in (False, True):
        sim, me = world(seed=3, relay=relay)
        for i in range(TICKS_PER_DAY):
            near = [o for o in sim.state["agents"] if o["id"] != me["id"] and sim.reach(me, o)]
            sim.step([{"kind": "act", "action": "say", "target": near[i % len(near)]["id"], "text": "Good day to you. " + LONG[:50]}]
                     if near and i % 3 == 0 else [])
        ends.append(sim)
    plain, told = ends
    assert sum(len(a.get("claims", [])) for a in told.state["agents"]) > 3
    assert any(e.data.get("claims") for e in told.events if e.kind == "talk")  # and some of them travelled
    assert not of(told.events, *NEW_KINDS)
    for a, b in zip(plain.state["agents"], told.state["agents"]):
        for k in a:
            if k not in ("recent", "recent_ticks", "episodes"):  # a note's tick goes with it (69)
                assert a[k] == b[k], (a["id"], k)
        assert set(b) - set(a) <= {"claims"}
    world_keys = [k for k in plain.state if k not in ("agents", "stakes")]
    assert all(plain.state[k] == told.state[k] for k in world_keys)


def test_what_the_player_does_to_a_villager_is_a_claim_too():
    sim, me, t, _ = pair()
    p = me["name"]
    for action, kind, what in (("give_food", "gave", f"{p} gave me 1 food"),
                               ("give_coin", "gave", f"{p} gave me {sim._price()} coin")):
        evs = act(sim, action, t)
        c = held(t, kind)[-1]
        assert c["what"] == what and c["quote"] == "" and c["hops"] == 0 and c["about"] == [me["id"]], action
        assert evs[0].id < c["id"] and sim.events[c["id"]].kind in ("receipt", "deal"), action
    sim._offer_roll_limit = lambda t, a, give, want: (1000, {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})
    act(sim, "offer", t, give={"coin": 9}, want={"food": 1})
    assert held(t)[-1]["what"] == f"{p} offered me 9 coin for 1 food, and I said yes" and held(t)[-1]["k"] == "offer_yes"
    act(sim, "offer", t, give={}, want={"coin": 2})
    assert held(t)[-1]["what"] == f"{p} asked me for 2 coin, and I gave it"
    sim._offer_roll_limit = lambda t, a, give, want: (0, {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})
    act(sim, "offer", t, give={"coin": 1}, want={"food": 2})
    assert held(t)[-1]["what"] == f"{p} offered me 1 coin for 2 food, and I said no"
    act(sim, "offer", t, give={"food": 1}, want={})
    assert held(t)[-1]["what"] == f"{p} gave me 1 food"  # an offer that wants nothing is a gift
    assert not claim_violations(sim, t) and len(held(t)) == 6


@pytest.mark.parametrize("action", ["ask_food", "buy_from"])
def test_the_players_own_ask_and_its_answer_is_a_claim(action):
    sim, me, t, _ = pair(kin=False)
    evs = act(sim, action, t)
    r = next(e for e in evs if e.kind == "receipt" and e.data["action"] == action)
    c = held(t)[-1]
    yes = r.data["ok"]
    want = {("ask_food", True): "asked me for food, and I gave 1 food", ("ask_food", False): "asked me for food, and I said no",
            ("buy_from", True): f"bought 1 food from me for {sim._price()} coin",
            ("buy_from", False): f"offered me {sim._price()} coin for 1 food, and I said no"}[(action, yes)]
    assert c["what"] == f"{me['name']} {want}" and c["k"].endswith("yes" if yes else "no")


def test_a_noticed_theft_is_a_claim_and_an_unnoticed_one_is_not():
    seen = set()
    for seed in range(1, 12):
        sim, me, t, _ = pair(seed=seed, kin=False)
        evs = act(sim, "steal", t)
        r = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "steal")
        cs = held(t)
        if r.data.get("noticed"):
            assert [c["what"] for c in cs] == [f"{me['name']} stole food from me" if r.data["success"]
                                               else f"{me['name']} tried to steal food from me"]
            assert cs[0]["id"] == r.id and f"thief:{me['id']}" in t["beliefs"]  # the belief is the theft rule's, as before
            seen.add(cs[0]["k"])
        else:
            assert not cs  # it got away unseen (the victim knows food is gone, and nothing of who), or never began
            seen.add("away")
    assert seen == {"away", "stole", "rob_tried"}


@pytest.mark.parametrize("answer", ["agree", "decline"])
def test_the_players_answer_to_a_villagers_ask_is_a_claim_the_asker_holds(answer):
    sim, a, b, _ = scene("ask_food")
    sim.state["stakes"]["relay"] = json.loads(json.dumps(RELAY))  # player-ask-1's scene, with the stake laid over it
    ag = sim.state["agents"]
    for _ in range(4):
        sim.step([])
        if any(e.kind == "ask" and e.actor == a for e in sim.events[-30:]):
            break
    sim.step([{"kind": "act", "action": answer, "target": a}])
    (c,) = held(ag[a])
    assert c["what"] == f"I asked {ag[b]['name']} for food, and {ag[b]['name']} " + ("gave 1 food" if answer == "agree" else "said no")
    assert c["k"] == ("ask_met" if answer == "agree" else "ask_refused") and c["to"] == a and c["by"] == b
    assert words(c["k"], "", "P", "A", 1).startswith("A asked P") and words(c["k"], "", "P", "A", 2).startswith("Someone asked P")
    assert not claim_violations(sim, ag[a])


@pytest.mark.parametrize("answer", ["agree", "decline"])
def test_the_players_answer_to_a_supply_buy_is_a_claim_the_buyer_holds(answer):
    sim = Sim(1, 100, StubMind())  # trade-1's scene (tests/test_stakes.py), with the stake laid over it
    sim.state["stakes"]["relay"] = json.loads(json.dumps(RELAY))
    sim.run_until(TICKS_PER_DAY + 60)
    ag = sim.state["agents"]
    b = next(b for b in ag if b["role"] == "crafter" and not b["asleep"] and b["place"] not in (None, b["home"]))
    sim.step([{"kind": "possess", "agent": b["id"]}])
    a = next(a for a in ag if a["role"] == "farmer" and a["family"] != b["family"] and not a["asleep"])
    a["place"], a["route"] = b["place"], None
    a["inv"]["coin"], a["override"], a["intent"] = 50, None, None
    a["supplied"], a["trade_try"] = {"crafter": -1}, {}
    a.setdefault("suppliers", {})["crafter"] = b["id"]
    a.setdefault("supply_failed", {})["crafter"] = 0
    sim._trade_due(a)
    sim.step([{"kind": "act", "action": "wait"}])
    sim.step([{"kind": "act", "action": answer, "target": a["id"]}])
    (c,) = held(a)
    goods = S.TRADE_INPUT[b["role"]]
    assert c["what"] == f"I came to {b['name']} for {goods}, and {b['name']} " + ("sold it" if answer == "agree" else "said no")
    assert c["k"] == ("trade_met" if answer == "agree" else "trade_refused") and sim.events[c["id"]].data["action"] == "trade"
    assert not claim_violations(sim, a)


# ------------------------------------------------------------------ relay-2a (S1): what villagers do to each other
ACT_KINDS = {"stole", "rob_tried", "gave", "ask_met", "ask_refused", "ask_none", "buy_refused", "buy_none"}


def village(seed=5, kin=False, relay=True, **over):
    """A sandbox world at midday with nobody playing, and two awake adults stood together (`kin`: of one family, or
    not), each with 6 food and 40 coin. Returns (sim, the one who acts, the other). The tests call the engine's own
    act with the genesis event as its cause (a test's shortcut: such a log doesn't replay)."""
    pop = generate_population(seed, 40)
    pop["stakes"] = stakes(relay, **over)
    sim = Sim(seed, 40, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag, fams = sim.state["agents"], sim.state["families"]
    up = [o for o in ag if not o["asleep"] and o["place"] is not None and o["role"] in WORKPLACE]
    a, t = next((x, y) for x in up for y in up if x is not y and x["place"] == y["place"]
                and (y["id"] in fams[x["family"]]["members"]) == kin)
    for x in (a, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    return sim, a, t


def rolls(sim, yes):
    """The next asks' rolls on the nature of the one asked all come out yes (or no)."""
    sim._ask_roll = lambda key: (key, sim.state["tick"], 0 if yes else 999)


def test_a_villagers_gift_is_a_claim_its_receiver_holds():
    sim, a, t = village()
    rid = sim._give(a, t, "give_food", 0)
    rid2 = sim._give(a, t, "give_coin", 0)
    coin = sim.events[rid2].data["coin"]
    assert [(c["k"], c["what"], c["id"], c["by"], c["to"], c["hops"]) for c in held(t)] == [
        ("gave", f"{a['name']} gave me 1 food", rid, a["id"], t["id"], 0),
        ("gave", f"{a['name']} gave me {coin} coin", rid2, a["id"], t["id"], 0)]
    assert "claims" not in a and not state_violations(sim)  # one claim an act, held by the one it was done to


def test_a_villagers_noticed_theft_is_a_claim_its_victim_holds_and_an_unnoticed_one_is_not():
    seen = set()
    for seed in range(1, 12):
        sim, a, t = village(seed=seed)
        r = sim.events[sim._person_act(a, "steal", t["id"], 0)]
        cs = held(t)
        if r.data.get("noticed"):
            assert [c["what"] for c in cs] == [f"{a['name']} stole food from me" if r.data["success"]
                                               else f"{a['name']} tried to steal food from me"]
            assert cs[0]["id"] == r.id and f"thief:{a['id']}" in t["beliefs"]  # the belief travels its own way, as before
            seen.add(cs[0]["k"])
        else:
            assert not cs
            seen.add("away")
        assert "claims" not in a and not state_violations(sim)
    assert seen == {"away", "stole", "rob_tried"}


@pytest.mark.parametrize("action,kin,yes,k", [
    ("ask_food", False, True, "ask_met"), ("ask_food", False, False, "ask_refused"),
    ("ask_kin", True, True, "ask_met"), ("ask_kin", True, False, "ask_refused"),
    ("buy_from", False, False, "buy_refused"), ("buy_from", False, True, None)])
def test_an_ask_between_villagers_is_a_claim_the_asker_holds_and_a_sale_that_went_through_is_none(action, kin, yes, k):
    sim, a, t = village(kin=kin)
    rolls(sim, yes)
    r = sim.events[sim._person_act(a, action, t["id"], 0)]
    assert r.data["ok"] is yes and r.data["to"] == t["id"] and "claims" not in t
    if k is None:
        assert r.data["why"] == "sold" and "claims" not in a  # Steering 2026-12-03 08:00Z: a sale as usual is no news
    else:
        (c,) = held(a)
        ask = "asked to buy food from" if action == "buy_from" else "asked"
        end = "gave 1 food" if yes else "said no"
        assert (c["k"], c["id"], c["by"], c["to"]) == (k, r.id, t["id"], a["id"])
        assert c["what"] == f"I {ask} {t['name']}{'' if action == 'buy_from' else ' for food'}, and {t['name']} {end}"
        assert words(k, "", t["name"], a["name"], 1).startswith(f"{a['name']} {ask} {t['name']}")
    assert not state_violations(sim)


@pytest.mark.parametrize("action,k", [("ask_food", "ask_none"), ("buy_from", "buy_none")])
def test_an_ask_that_met_nothing_to_spare_says_so_and_never_that_anyone_said_no(action, k):
    sim, a, t = village()
    t["inv"]["food"] = 1  # they keep one for themselves: the engine's own no, with no roll
    r = sim.events[sim._person_act(a, action, t["id"], 0)]
    assert (r.data["why"], r.data["to"]) == ("nothing to spare", t["id"])
    (c,) = held(a)
    assert (c["k"], c["id"], c["by"]) == (k, r.id, t["id"]) and c["what"].endswith(f"and {t['name']} had nothing to spare")
    assert "said no" not in c["what"] and "claims" not in t and not state_violations(sim)


def test_an_ask_that_never_reached_anyone_makes_no_claim():
    sim, a, t = village()
    t["asleep"] = True
    assert sim.events[sim._person_act(a, "ask_food", t["id"], 0)].data["why"] == "target asleep"
    t["asleep"] = False
    a["inv"]["coin"] = 0
    assert sim.events[sim._person_act(a, "buy_from", t["id"], 0)].data["why"] == "no coin"
    sim, a, t = village(kin=True)
    t["inv"]["food"] = 1
    r = sim.events[sim._person_act(a, "ask_kin", t["id"], 0)]
    assert r.data["why"] == "kin has nothing to spare" and "to" not in r.data  # the receipt names nobody
    assert "claims" not in a and "claims" not in t


def test_a_supply_run_that_went_through_makes_no_claim():
    sim, a, t = village()
    r = sim.events[sim._trade(a, t, 0)]
    assert (r.data["action"], r.data["why"]) == ("trade", "supplied")
    assert "claims" not in a and "claims" not in t


def test_what_a_villager_does_to_a_players_body_is_no_claim_of_the_bodys():
    """The player saw it done, and a body someone holds passes nothing on. What the player does is a claim as before."""
    sim, me, t, _ = pair(kin=False)
    sim._give(t, me, "give_food", 0)
    me["inv"]["food"] = 30
    thefts = [sim.events[sim._person_act(t, "steal", me["id"], 0)] for _ in range(12)]
    assert any(r.data.get("noticed") for r in thefts)
    assert "claims" not in me and "claims" not in t
    me["inv"]["food"] = 6
    act(sim, "give_food", t)
    assert [c["k"] for c in held(t)] == ["gave"]


def test_without_the_stake_no_villager_holds_anything():
    sim, a, t = village(relay=False)
    sim._give(a, t, "give_food", 0)
    rolls(sim, False)
    sim._person_act(a, "ask_food", t["id"], 0)
    assert not any("claims" in o for o in sim.state["agents"]) and not state_violations(sim)


def test_a_talk_passes_the_highest_kind_first_and_then_the_newest():
    """S2: a theft, then a refusal, then a gift, then a refused sale; within a kind the newest. A held tell is first."""
    sim, y, b0 = village()
    b1, b2, b3, x = [o for o in others(sim, y, b0) if o["id"] not in sim.state["families"][y["family"]]["members"]][:4]
    for b in (b0, b1, b2, b3):
        b["inv"]["food"], b["inv"]["coin"] = 6, 40
        b["place"], b["asleep"] = y["place"], False
        sim._met(x, b["id"])
    x["cognition"]["credulity"] = 1000
    rolls(sim, False)
    sale = sim._person_act(y, "buy_from", b0["id"], 0)   # the lowest kind
    gift = sim._give(b1, y, "give_food", 0)
    sim.state["tick"] += 1
    gift2 = sim._give(b2, y, "give_food", 0)             # the newer gift
    no = sim._person_act(y, "ask_food", b3["id"], 0)     # a refusal, the newest of all
    sim.state["tick"] -= 1
    y["claims"].append({**held(y, "gave")[0], "k": "stole", "x": "", "id": 0, "origin": 0, "tick": 0,
                        "what": words("stole", "", b1["name"], y["name"], 0)})  # and a theft, the oldest
    order = []
    for _ in range(5):  # each talk passes one claim a side; both may start one in a tick
        order += [cid for talk in chat(sim, y, x) for who, cid in talk.data.get("claims", []) if who == x["id"]]
    assert order == [0, no, gift2, gift, sale]
    assert [RANK[c["k"]] for c in sorted(held(x), key=lambda c: order.index(c["origin"]))] == [0, 1, 2, 2, 3]


def test_past_keep_the_lowest_kind_goes_first_and_then_the_oldest():
    """S3: the oldest and lowest kind drop first. The one just taken is weighed like the rest (Review, #131): it
    goes itself where it is the lowest kind held, so small news never pushes bigger news out of a full holder."""
    sim, y, b0 = village(keep=3)
    b1, b2, b3 = [o for o in others(sim, y, b0) if o["id"] not in sim.state["families"][y["family"]]["members"]][:3]
    for b in (b1, b2, b3):
        b["inv"]["food"], b["place"], b["asleep"] = 6, y["place"], False
    rolls(sim, False)
    gift = sim._give(b1, y, "give_food", 0)
    sale = sim._person_act(y, "buy_from", b0["id"], 0)
    no = sim._person_act(y, "ask_food", b2["id"], 0)
    assert [c["id"] for c in held(y)] == [gift, sale, no]
    gift2 = sim._give(b3, y, "give_food", 0)
    assert [c["id"] for c in held(y)] == [gift, no, gift2]  # the refused sale went, though it was newer than the gift
    no2 = sim._person_act(y, "ask_food", b3["id"], 0)
    assert [c["id"] for c in held(y)] == [no, gift2, no2]   # then the older of the two gifts
    sale2 = sim._person_act(y, "buy_from", b2["id"], 0)
    assert sale2 and [c["id"] for c in held(y)] == [no, gift2, no2]  # the one just taken goes itself: it is the lowest held
    gift3 = sim._give(b1, y, "give_food", 0)
    assert [c["id"] for c in held(y)] == [no, no2, gift3]   # of one kind the older goes, and the one just taken stays
    no3 = sim._person_act(y, "ask_food", b1["id"], 0)
    assert [c["id"] for c in held(y)] == [no, no2, no3]
    gift4 = sim._give(b2, y, "give_food", 0)
    assert gift4 and [c["id"] for c in held(y)] == [no, no2, no3]  # a full holder of refusals keeps them all over a gift
    assert not claim_violations(sim, y)


def full_of_refusals(sim, t, *apart):
    """`t` asks two strangers for food and both say no: with a keep of 2, it holds nothing but refusals."""
    bs = [o for o in others(sim, t, *apart) if o["id"] not in sim.state["families"][t["family"]]["members"]][:2]
    for b in bs:
        b["inv"]["food"], b["place"], b["asleep"] = 6, t["place"], False
    roll = sim._ask_roll
    rolls(sim, False)
    for b in bs:
        sim._person_act(t, "ask_food", b["id"], 0)
    sim._ask_roll = roll
    assert [c["k"] for c in held(t)] == ["ask_refused", "ask_refused"]
    return bs


def test_a_full_holder_keeps_the_line_a_player_says_to_it_for_its_answer_and_its_tell():
    """The one newcomer that stays as it arrives (Steering 2026-12-03 11:47Z): a claim spoken to the holder
    directly. Without it a villager whose head is full of bigger news could take no message from the one speaking
    to it (its answer's tell reads the claim: "no claim")."""
    sim, me, t, mind = pair(keep=2)
    full_of_refusals(sim, t, me)
    b = next(o for o in others(sim, me, t) if o["id"] in sim._has_met(t) and not o["asleep"])
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")
    (tell,) = of(evs, "tell")
    assert [c["k"] for c in held(t)] == ["ask_refused", "said"] and tell.data["to"] == b["id"]
    assert not of(evs, "reply")[0].data.get("tell_no") and not claim_violations(sim, t)
    # held for the tell, it outlasts what comes next; a line with no tell is weighed like the rest from then on
    say(sim, t, "Good day to you.")
    assert [c["k"] for c in held(t)] == ["said", "said"]  # the last refusal went for the line being answered
    giver = next(o for o in others(sim, me, t, b) if not o["asleep"])
    giver["inv"]["food"], giver["place"] = 6, t["place"]
    gift = sim._give(giver, t, "give_food", 0)
    assert [c["id"] for c in held(t)] == [tell.data["claim"], gift]  # the plain line went first: the oldest of its kind
    assert not claim_violations(sim, t)


def test_a_message_brought_for_a_tell_is_kept_by_a_full_holder_as_it_arrives():
    sim, me, t, mind = pair(keep=2)
    b = next(o for o in others(sim, me, t) if o["id"] in sim._has_met(t) and not o["asleep"])
    (tell,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "tell")
    full_of_refusals(sim, b, me, t)
    chat(sim, t, b)
    (done,) = of(sim.events, "told")
    got = [c for c in held(b) if c["origin"] == tell.data["claim"]]
    assert got and got[0]["relay"] and got[0]["id"] == done.id and len(held(b)) == 2
    assert not claim_violations(sim, b)


def test_a_quiet_day_of_village_life_holds_only_what_someone_did_to_someone():
    """No claim from a talk, a meeting, a visit or a supply run: only the act kinds Steering ruled in."""
    sim, me = world()
    sim.step([{"kind": "release"}])
    sim.run_until(3 * TICKS_PER_DAY)
    assert any(e.kind == "receipt" and e.data["action"] == "trade" and e.data["ok"] for e in sim.events)
    assert {c["k"] for a in sim.state["agents"] for c in a.get("claims", [])} <= ACT_KINDS


# ------------------------------------------------------------------ R3: one hop at a time, losing detail by rule
def test_a_claim_passes_one_hop_per_talk_and_loses_detail_by_rule():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    (c0,) = held(t)
    x, z, w = (credulous(sim, o, me) for o in others(sim, me, t)[:3])
    (talk, *_) = chat(sim, t, x)
    assert talk.data["claims"] == [[x["id"], c0["id"]]] and c0["id"] in talk.parents
    (c1,) = held(x)
    assert (c1["id"], c1["origin"], c1["hops"], c1["from"], c1["by"], c1["to"]) == (talk.id, c0["id"], 1, t["id"], me["id"], t["id"])
    assert c1["what"] == f"{me['name']} said to {t['name']}" and c1["quote"] == cut(LONG, 60) and "relay" not in c1
    assert x["recent"][-1].endswith(f"{t['name']} told me: {me['name']} said to {t['name']}: \"{cut(LONG, 60)}\"") or \
        any(f"{t['name']} told me: {me['name']} said to {t['name']}" in r for r in x["recent"][-3:])
    (talk2, *_) = chat(sim, x, z)
    assert talk2.data["claims"] == [[z["id"], c1["id"]]]
    (c2,) = held(z)
    assert (c2["hops"], c2["from"], c2["origin"], c2["to"]) == (2, x["id"], c0["id"], t["id"])
    assert c2["what"] == f"{me['name']} said to someone" and t["name"] not in said(c2)  # who heard it first is lost
    assert c2["quote"] == cut(LONG, 30) and LONG.startswith(c2["quote"][:-len(CUT)])  # cut, never reworded
    assert all("claims" not in e.data for e in chat(sim, z, w)) and not held(w)  # and no further (R9)
    assert held(t) == [c0] and held(x) == [c1]  # telling takes nothing from the teller
    line2 = sim._told_lines(z, "answer", me["id"])
    assert line2 == [f"- Day 1: {x['name']} told me: {me['name']} said to someone: \"{cut(LONG, 30)}\""]


def test_credulity_decides_whether_a_claim_is_taken_up_on_a_keyed_draw():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    y, v = others(sim, me, t)[:2]
    credulous(sim, y, me, yes=False)
    assert all("claims" not in e.data for e in chat(sim, t, y)) and not held(y)  # takes nothing up
    credulous(sim, v, me)
    tick = sim.state["tick"]
    (talk, *_) = chat(sim, t, v)
    assert held(v) and talk.data["claims"] == [[v["id"], held(t)[0]["id"]]]
    c = held(t)[0]  # recomputable from the log, by the claim's first facts and never an event's number
    assert sim._claim_key(c) == f"{sim.events[c['origin']].tick}.{me['id']}.{t['id']}.said.0"
    roll = sim.rng.at(f"cred:{v['id']}:{t['id']}:claim:{sim._claim_key(c)}", tick, 0, 999)
    assert roll < 1000 and all("claims" not in e.data for e in chat(sim, t, v))  # and nothing twice
    assert all("claims" not in e.data for e in chat(sim, v, t))  # nor back to the one it was said to


def test_a_claims_draw_is_keyed_by_its_first_facts_and_never_by_an_events_number():
    """Steering 2026-12-03 10:19Z: the take-up draw's key is the tick the claim began in, who did it to whom, its
    kind, and its place among the like events of that tick. So an event of another kind logged before it moves no
    draw, and two claims never share one."""
    sim, a, t = village()
    first, second = sim._give(a, t, "give_food", 0), sim._give(a, t, "give_food", 0)
    tick = sim.state["tick"]
    assert [sim._claim_key(c) for c in held(t)] == [f"{tick}.{a['id']}.{t['id']}.gave.0", f"{tick}.{a['id']}.{t['id']}.gave.1"]
    assert [c["origin"] for c in held(t)] == [first, second]
    # the same gift with other events logged before it in the tick: another number, the same key
    other, a2, t2 = village()
    b = next(o for o in others(other, a2, t2) if o["inv"]["food"] > 0)
    other._give(b, a2, "give_food", 0)   # someone else's gift first
    other._note(t2["id"], "nothing much")
    moved = other._give(a2, t2, "give_food", 0)
    assert moved != first and other._claim_key(held(t2)[0]) == sim._claim_key(held(t)[0])
    # and in a village where thefts are daily, every claim anyone holds has a key of its own
    pop = generate_population(2, 40)
    pop["stakes"] = stakes(True)
    world = Sim(2, 40, Thieves(), genesis=pop)
    world.run_until(2 * TICKS_PER_DAY)
    keys = {}
    for o in world.state["agents"]:
        for c in held(o):
            keys.setdefault(world._claim_key(c), set()).add(c["origin"])
    assert len(keys) > 3 and all(len(v) == 1 for v in keys.values())
    assert all(k.split(".")[0] == str(world.events[next(iter(v))].tick) for k, v in keys.items())


def test_word_of_the_players_body_reaches_someone_who_has_never_met_it_and_says_so():
    """Steering 2026-12-03 04:35Z (R3): a claim about the player's body may pass to any hearer, so word can get
    there before the player does. While its holder has never met the body, the line and the note say so, and its
    plan and reflect prompts show it for a day."""
    sim, me, t, mind = pair()
    say(sim, t, "I am new to the village and looking for work.")
    x = next(o for o in others(sim, me, t) if me["id"] not in sim._has_met(o))
    x["cognition"]["credulity"] = 1000
    (talk, *_) = chat(sim, t, x)
    (c,) = held(x)
    assert talk.data["claims"] == [[x["id"], held(t)[0]["id"]]] and me["id"] not in sim._has_met(x)
    met = f"{t['name']} told me: {me['name']} said to {t['name']}: \"I am new to the village and looking for work.\""
    never = met.replace(" told me:", f" told me about {me['name']}, whom I've never met:")
    assert x["recent"][-2].endswith(never) or any(r.endswith(never) for r in x["recent"][-3:])
    assert sim._told_lines(x, "plan") == sim._told_lines(x, "reflect") == [f"- Day 1: {never}"]
    assert sim._told_lines(x, "answer", me["id"]) == [f"- Day 1: {never}"]  # what it has heard when the body first walks up
    sim.state["tick"] += TICKS_PER_DAY  # a day on, a plan no longer shows it: it has still never met them
    assert sim._told_lines(x, "plan") == [] and sim._told_lines(x, "answer", me["id"]) == [f"- Day 1: {never}"]
    sim.state["tick"] -= TICKS_PER_DAY
    sim._met(x, me["id"])  # once they have met, the line is the plain one
    assert sim._told_lines(x, "plan") == [f"- Day 1: {met}"]
    assert not claim_violations(sim, x)


def test_a_claim_about_anyone_else_reaches_only_someone_who_has_met_them():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    x = next(o for o in others(sim, me, t) if me["id"] not in sim._has_met(o))
    x["cognition"]["credulity"] = 1000
    sim.state["player"].pop("agent")  # the body is nobody's now (a test's shortcut): the claim is about a villager
    assert all("claims" not in e.data for e in chat(sim, t, x)) and not held(x)
    sim._met(x, me["id"])
    assert any("claims" in e.data for e in chat(sim, t, x)) and held(x)


def test_a_holder_keeps_one_claim_per_origin_the_one_with_fewer_hops():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    x, z = (credulous(sim, o, me) for o in others(sim, me, t)[:2])
    chat(sim, t, x)
    chat(sim, x, z)
    assert [c["hops"] for c in held(z)] == [2]
    (talk, *_) = chat(sim, t, z)  # the first hearer tells it too: one hop beats two
    assert talk.data["claims"] == [[z["id"], held(t)[0]["id"]]]
    (c,) = held(z)
    assert (c["hops"], c["from"], c["what"]) == (1, t["id"], f"{me['name']} said to {t['name']}") and c["quote"] == cut(LONG, 60)
    assert all("claims" not in e.data for e in chat(sim, x, z))  # and one as good is not passed again


def test_a_villager_holds_at_most_keep_claims_and_never_drops_one_it_holds_for_a_tell():
    sim, me, t, _ = pair(keep=3)
    b = known(sim, t, me)
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")
    (tell,) = of(evs, "tell")
    for i in range(5):
        say(sim, t, f"Line {i}, said to pass the time.")
    cs = held(t)
    assert len(cs) == 3 and cs[0]["id"] == tell.data["claim"]  # the oldest went first, but not the one it carries
    assert [c["quote"] for c in cs[1:]] == ["Line 3, said to pass the time.", "Line 4, said to pass the time."]
    assert not claim_violations(sim, t)


# ------------------------------------------------------------------ R5: a tell, held by the engine
def test_a_villager_that_says_it_will_tell_someone_goes_and_tells_them():
    sim, me = world()
    t = listener(sim, me)
    b = known(sim, t, me)
    chk = Checker(sim)
    text = f"Please tell {b['name']} that " + LONG[0].lower() + LONG[1:100]
    assert RELAY["quote"][0] < len(text) <= SAY_MAX
    n = len(sim.events)
    assert not chk.step([{"kind": "act", "action": "say", "target": t["id"], "text": text}])
    while not of(sim.events[n:], "told", "lapsed") and sim.state["tick"] < 3 * TICKS_PER_DAY:
        assert not chk.step([])
    ev = sim.events
    (sd,), (tell,), (told,) = of(ev[n:], "said"), of(ev[n:], "tell"), of(ev[n:], "told")
    reply = ev[tell.parents[0]]
    assert reply.kind == "reply" and reply.actor == t["id"] and reply.data["tell"] == b["id"] and reply.parents == [ev[reply.parents[0]].id]
    assert tell.actor == t["id"] and tell.origin == "rule" and tell.data == {"to": b["id"], "claim": sd.id, "for": me["id"], "day": 0}
    assert tell.parents == [reply.id, sd.id]
    due = of(ev[n:], "tell_due")
    assert due and all(d.actor == t["id"] and d.data == {"to": b["id"], "for": me["id"]} and d.parents == [tell.id] for d in due)
    assert told.actor == t["id"] and told.data == {"to": b["id"], "claim": sd.id, "for": me["id"]}
    assert told.parents[-1] == tell.id and ev[told.parents[0]].kind in ("tell_due", "talk") and not of(ev[n:], "lapsed")
    assert told.tick - tell.tick < TICKS_PER_DAY
    c = next(c for c in held(b) if c["origin"] == sd.id)
    mine = next(c for c in held(t) if c["origin"] == sd.id)
    assert (c["id"], c["hops"], c["from"], c["relay"], c["by"], c["to"]) == (told.id, 1, t["id"], 1, me["id"], t["id"])
    # carried on purpose: whole as its holder has it (the first cut), where a talk would have cut it to 60
    assert c["quote"] == mine["quote"] == cut(text, RELAY["quote"][0]) and len(c["quote"]) > RELAY["quote"][1] + len(CUT)
    assert line(c, {i: sim.state["agents"][i]["name"] for i in (me["id"], t["id"])}, TICKS_PER_DAY) == \
        f"- {claims.day_name(told.tick, TICKS_PER_DAY)}: {t['name']} told me, as {me['name']} asked: {me['name']} said to {t['name']}: \"{c['quote']}\""
    assert "relays" not in t and t["tell_day"] == {str(me["id"]): {"0": 1}} and tell.tick // TICKS_PER_DAY == 0
    assert t["override"] is None or t["override"]["do"] != "tell"
    assert sim._has_met(b) >= {t["id"]} and b["relationships"][str(t["id"])]["last"] == told.tick
    replays(sim)


def test_the_holder_and_the_one_told_each_remember_it_in_their_own_words():
    sim, me, t, _ = pair()
    b = known(sim, t, me)
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")
    (tell,) = of(evs, "tell")
    assert t["recent"][-1].endswith(f"said I would pass {me['name']}'s words on to {b['name']}")
    assert t["relays"] == [{"to": b["id"], "origin": tell.data["claim"], "for": me["id"], "event": tell.id, "tick": tell.tick,
                            "day": tell.tick // TICKS_PER_DAY}]
    about = "" if me["id"] in sim._met_in_person(b) else f" about {me['name']}, whom I've never met"
    (talk, *_) = chat(sim, t, b)
    (told,) = [e for e in sim.events[talk.id:] if e.kind == "told"]
    assert told.parents == [talk.id, tell.id] and "claims" not in talk.data  # a talk with the target delivers it (R9.4)
    assert any(r.endswith(f"told {b['name']} what {me['name']} asked me to pass on") for r in t["recent"][-3:])
    assert any(r.endswith(f"{t['name']} told me{about}, as {me['name']} asked: {me['name']} said to {t['name']}: "
                          f"\"Please tell {b['name']} I said hi.\"") for r in b["recent"][-3:])
    assert "relays" not in t and held(b)[-1]["relay"] == 1 and not of(sim.events[told.id + 1:], "told")


def test_a_talk_with_the_target_ends_an_errand_already_under_way():
    sim, me, t, _ = pair()
    b = known(sim, t, me)
    (tell,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "tell")
    t["override"] = None  # the test's hold let go: its time is its own
    for _ in range(40):
        if (t["override"] or {}).get("do") == "tell":
            break
        sim.step([])
    (due,) = [e for e in sim.events[tell.id:] if e.kind == "tell_due"]
    assert t["override"] == {"do": "tell", "target": b["id"], "left": t["override"]["left"], "event": due.id, "relay": tell.id}
    (talk, *_) = chat(sim, t, b)
    (told,) = [e for e in sim.events[talk.id:] if e.kind == "told"]
    assert told.parents == [talk.id, tell.id] and t["override"] is None and "relays" not in t
    sim.run_until(sim.state["tick"] + TICKS_PER_DAY)
    assert len(of(sim.events, "told")) == 1 and not of(sim.events, "lapsed") and len(of(sim.events, "tell_due")) == 1


def test_the_engine_checks_who_the_mind_names_and_says_why_not():
    sim, me, t, mind = pair(mind=Tells("Nobody Real"))
    b, s = known(sim, t, me), stranger(sim, t, me)
    (r,) = of(say(sim, t, "Good day to you."), "reply")
    assert r.data["tell_no"] == "unknown target" and "tell" not in r.data and not of(sim.events, "tell")
    mind.whom = me["name"]  # not the speaker itself
    (r,) = of(say(sim, t, "Tell me how the day went."), "reply")
    assert r.data["tell_no"] == "unknown target" and S.SPOKEN_CALLS >= 8  # (a villager answers that many lines a day)
    mind.whom = s["name"]  # someone it has never met, whom no line names, is not in what its prompt offered
    evs = say(sim, t, "Please tell your neighbour I said hi.")
    (r,) = of(evs, "reply")
    assert s["id"] not in of(evs, "mind_answer")[0].data["tell"] and r.data["tell_no"] == "unknown target"
    mind.whom = b["name"]
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")
    (r,), (tell,) = of(evs, "reply"), of(evs, "tell")
    assert r.data["tell"] == b["id"] and "tell_no" not in r.data and b["id"] in of(evs, "mind_answer")[0].data["tell"]
    # it is telling them already: no longer offered (F-b), and a reply that names them all the same is still the one tell
    evs = say(sim, t, f"And tell {b['name']} I owe them a meal.")
    (r,) = of(evs, "reply")
    assert b["id"] not in of(evs, "mind_answer")[0].data["tell"]
    assert r.data["tell_no"] == "already telling" and "tell" not in r.data and not of(evs, "tell") and len(t["relays"]) == 1
    assert t["relays"][0]["event"] == tell.id and t["tell_day"] == {str(me["id"]): {"0": 1}}
    for i, whom in enumerate((7, "", "nobody")):  # no name at all is nobody; a name it wasn't offered is refused
        mind.whom = whom
        (r,) = of(say(sim, t, f"Line {i}, said to pass the time."), "reply")
        assert ("tell" in r.data, r.data.get("tell_no")) == (False, "unknown target" if whom == "" else None), whom


def test_the_days_cap_is_a_queue_and_holding_six_open_the_tell_field_offers_nobody_and_the_tail_says_why():
    """R10 as relay-1b rules it (F-e, Steering 2026-12-03 06:52Z and 07:18Z): a tell is given its errand day as it is
    taken, the first day from today with fewer than 3 of this villager's tells for this player on it, so a fourth
    waits for tomorrow and nothing is refused until 6 are open. Then the prompt says so: every refusal the answer
    path can meet is one the mind was told of first."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    targets = [ag[i] for i in sorted(sim._has_met(t) | {o["id"] for o in ag if sim._together(t, o)})
               if i not in (me["id"], t["id"])][:7]  # people it knows or stands with: a line that names one offers them
    *targets, seventh = targets
    assert (RELAY["a_day"], RELAY["open"]) == (3, 6) and len(targets) == 6
    for i, b in enumerate(targets):
        mind.whom = b["name"]
        evs = say(sim, t, f"Please tell {b['name']} I said hi.")
        req = mind.of("answer", t["id"])[-1]
        (tell,) = of(evs, "tell")
        assert len(req.view["tell"]) > 1 and S.tell_ask(me["name"]) in req.prompt
        assert "tell_no" not in of(evs, "reply")[0].data  # whoever its prompt offered, though they set off since
        assert tell.data["day"] == t["relays"][-1]["day"] == i // 3  # three today, the next three tomorrow
        assert t["tell_day"] == {str(me["id"]): {"0": min(i + 1, 3), **({"1": i - 2} if i >= 3 else {})}}
        # F-b: those it is to tell already are no longer offered, and each has its state field (F-a)
        assert not {x["id"] for x in targets[:i]} & set(req.view["tell_ids"])
        assert req.view.get("tells", []) == [[tell_key(me["name"], x["name"]), "not yet told"] for x in targets[:i]]
    evs = say(sim, t, f"And tell {seventh['name']} I owe them a meal.")
    req = mind.of("answer", t["id"])[-1]
    (r,), (m,) = of(evs, "reply"), of(evs, "mind_answer")
    assert req.view["tell"] == ["nobody"] and req.view["tell_ids"] == [] == m.data["tell"]
    spent = f" tell is nobody: you already carry 6 messages from {me['name']} that you have not yet passed on, and you take no more until you have."
    assert S.tell_ask(me["name"], 6) == spent and spent in req.prompt and S.tell_ask(me["name"]) not in req.prompt
    assert S.tell_ask("Ada Lu", 1).startswith(" tell is nobody: you already carry 1 message from Ada Lu ")
    assert llm.schema_for(req)["properties"]["tell"] == {"type": "string", "enum": ["nobody"]}
    assert len(req.view["tells"]) == 6 and list(llm.schema_for(req)["properties"])[:6] == [k for k, _ in req.view["tells"]]
    mind.whom = seventh["name"]
    (r,) = of(say(sim, t, f"Do tell {seventh['name']} I owe them a meal."), "reply")
    assert r.data["tell_no"] == "unknown target" and not of(sim.events[r.id:], "tell")  # the mind named one it was not offered
    assert len(t["relays"]) == 6 and sim._tell_no(t, seventh["id"], held(t)[-1]) == "too many tells"
    assert sim._tell_no(t, targets[1]["id"], held(t)[-1]) == "already telling"  # said again, a promise is no new tell
    assert not claim_violations(sim, t) and not relay_violations(sim.events)
    chat(sim, t, targets[4])  # one delivered (a talk delivers a tell whatever its errand day): room for one more,
    assert len(t["relays"]) == 5 and sim._tell_no(t, seventh["id"], held(t)[-1]) is None
    assert sim._errand_day(t, me["id"]) == 2  # on the first day with room: today and tomorrow have had their three
    sim.state["tick"] += TICKS_PER_DAY  # a test's shortcut to the next day: its three are the ones taken for it
    assert sim._errand_day(t, me["id"]) == 2
    sim.state["tick"] += TICKS_PER_DAY
    assert sim._errand_day(t, me["id"]) == 2
    sim.state["tick"] += TICKS_PER_DAY
    assert sim._errand_day(t, me["id"]) == 3


def test_a_tell_that_waits_for_tomorrow_has_its_errand_then_and_lapses_the_day_after_that():
    """F-e: errands start by errand day, then in the order taken; a tell that waited has no errand before its day,
    and lapses at the bedtime of the day after its errand day, as one taken today does."""
    mind = Tells("nobody")
    sim, me = world(mind=mind, step_ticks=1)
    t = listener(sim, me)
    four = acquainted(sim, t, me, 4)
    chk = Checker(sim)
    sim._told = lambda *a, **k: None  # none of them is ever told: each tell runs its days out
    sim._near = (lambda near: lambda x, y: False if t["id"] in (x["id"], y["id"]) and {x["id"], y["id"]} & {b["id"] for b in four}
                 else near(x, y))(sim._near)
    for b in four:
        mind.whom = b["name"]
        assert not chk.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
        assert not chk.step([])
    mind.whom = "nobody"
    tells = of(sim.events, "tell")
    assert [e.data["day"] for e in tells] == [0, 0, 0, 1] and [e.data["to"] for e in tells] == [b["id"] for b in four]
    while len(of(sim.events, "lapsed")) < 4 and sim.state["tick"] < 4 * TICKS_PER_DAY:
        assert not chk.step([])
    lapsed = {e.parents[-1]: e for e in of(sim.events, "lapsed")}
    assert [lapsed[e.id].tick // TICKS_PER_DAY for e in tells] == [1, 1, 1, 2]
    due = {e.id: [d for d in of(sim.events, "tell_due") if d.parents == [e.id]] for e in tells}
    assert due[tells[3].id] and all(d.tick // TICKS_PER_DAY >= 1 for d in due[tells[3].id])  # no errand before its day
    for e in tells:  # one errand a day for each, on its errand day and the day after
        days = [d.tick // TICKS_PER_DAY for d in due[e.id]]
        assert len(set(days)) == len(days) and set(days) <= {e.data["day"], e.data["day"] + 1}, days
    first = [d for d in of(sim.events, "tell_due") if d.tick // TICKS_PER_DAY == 0]
    assert [d.parents[0] for d in first] == [e.id for e in tells[:len(first)]]  # in the order taken
    assert "relays" not in t and not relay_violations(sim.events)


def test_a_stranger_the_line_names_can_be_told_and_the_errand_finds_them():
    """F-d: a tell may name anyone in the village whom the line names by a name only they hold. The errand goes to
    where they are (the engine knows), the two meet in the `told`, and the tail no longer says "never met"."""
    mind = Tells("nobody")
    sim, me = world(mind=mind)
    t = listener(sim, me)
    s = next(o for o in sim.state["agents"] if o["id"] not in sim._has_met(t) | {me["id"], t["id"]}
             and not sim._together(t, o) and o["role"] in WORKPLACE and not o["asleep"]
             and sum(x["name"].split()[0] == o["name"].split()[0] for x in sim.state["agents"]) == 1)
    chk = Checker(sim)
    mind.whom = s["name"]
    n = len(sim.events)
    assert not chk.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {s['name'].split()[0]} I said hi."}])
    assert not chk.step([])
    mind.whom = "nobody"
    req = mind.of("answer", t["id"])[-1]
    assert s["id"] in req.view["tell_ids"] and s["name"] in req.view["tell"]
    assert "never met" not in req.prompt and f"You know {s['name']}" not in req.prompt
    (tell,) = of(sim.events[n:], "tell")
    assert tell.data["to"] == s["id"] and s["id"] not in sim._has_met(t)
    while not of(sim.events[n:], "told", "lapsed") and sim.state["tick"] < 3 * TICKS_PER_DAY:
        assert not chk.step([])
    (told,) = of(sim.events[n:], "told")
    assert told.data["to"] == s["id"] and t["id"] in sim._has_met(s) and s["id"] in sim._has_met(t)
    got = next(c for c in held(s) if c.get("relay"))
    assert got["quote"] == f"Please tell {s['name'].split()[0]} I said hi." and got["from"] == t["id"]
    replays(sim)
    # a first name several people share stays out unless the listener knows one of them
    sim2, me2, t2, mind2 = pair()
    s1, s2 = [o for o in others(sim2, me2, t2) if o["id"] not in sim2._has_met(t2) and not sim2._together(t2, o)][:2]
    s2["name"] = s1["name"].split()[0] + " Twin"  # (a test's shortcut: two strangers of one first name)
    say(sim2, t2, f"Please tell {s1['name'].split()[0]} I said hi.")
    assert mind2.of("answer", t2["id"])[-1].view["tell"] == ["nobody"]  # F-f: a name was said, and no one else is offered
    say(sim2, t2, f"Please tell {s1['name']} I said hi.")  # the full name is one person's
    assert s1["id"] in mind2.of("answer", t2["id"])[-1].view["tell_ids"]
    sim2._met(t2, s2["id"])
    say(sim2, t2, f"Please tell {s1['name'].split()[0]} I said hi, would you.")  # of the two, the one it knows
    view = mind2.of("answer", t2["id"])[-1].view
    assert s2["id"] in view["tell_ids"] and s1["id"] not in view["tell_ids"]


def test_a_line_that_names_anyone_offers_only_those_it_names_and_one_that_names_no_one_offers_everyone_shown():
    """F-f (Steering 2026-12-03 09:00Z, after the words read B4-3): the field's grammar holds only the people the line
    names, less those the message already passes between; with none left it holds only "nobody". B4-3's field, without
    the name its words meant, named someone else. A line that names no one keeps the wider offer, so "will you?" after
    an ask still finds the one the ask named. The prompt is the same bytes either way."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b = known(sim, t, me)
    c = next(o for o in acquainted(sim, t, me, 3) if o["id"] != b["id"])
    say(sim, t, "Good to see you out today.")  # names no one: everyone its prompt shows
    wide = mind.of("answer", t["id"])[-1]
    assert {b["id"], c["id"]} <= set(wide.view["tell_ids"]) == set(wide.view["people"]) - {me["id"], t["id"]}
    mind.whom = b["name"]
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")  # names b: b and nobody
    req = mind.of("answer", t["id"])[-1]
    assert req.view["tell"] == [b["name"], "nobody"] and req.view["tell_ids"] == [b["id"]] == of(evs, "mind_answer")[0].data["tell"]
    assert llm.schema_for(req)["properties"]["tell"]["enum"] == [b["name"], "nobody"] and of(evs, "tell")
    for kind, text in (("answer", S.tell_ask(me["name"])), ("answer", '"tell":"a name|nobody"')):
        assert text in req.prompt and text in wide.prompt  # the same sentence and schema line, narrow or wide
    mind.whom = c["name"]  # the follow-up names b, whose tell is open: nobody is left, and a mind off its grammar
    evs = say(sim, t, f"So, did {b['name']} get my message?")  # that names someone else takes nothing on
    req, (r,) = mind.of("answer", t["id"])[-1], of(evs, "reply")
    assert req.view["tell"] == ["nobody"] and req.view["tell_ids"] == []
    assert r.data["tell_no"] == "unknown target" and not of(evs, "tell") and len(t["relays"]) == 1
    evs = say(sim, t, "Will you tell them the well is low, too?")  # names no one: the wide offer, less b (F-b)
    req = mind.of("answer", t["id"])[-1]
    assert c["id"] in req.view["tell_ids"] and b["id"] not in req.view["tell_ids"]
    assert not claim_violations(sim, ag[t["id"]])


def test_an_answer_opens_with_the_true_state_of_each_message_it_took_on(order):
    """F-a: one required field per person the tail's R11 and R12 facts name for this speaker, whose enum holds only
    the true state. Open tells first; one field a person, the latest end speaking; none when it took nothing on.
    In either order of `tell` and `says`."""
    two, text = order
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b, c, d = acquainted(sim, t, me, 3)
    key = lambda o: tell_key(me["name"], o["name"])  # noqa: E731
    assert key(b) == f"{me['name']}'s message to {b['name']}"
    assert TELL_STATES == {"open": "not yet told", "told": "told", "lapsed": "never got to"}
    mind.whom = b["name"]
    say(sim, t, f"Please tell {b['name']} I said hi.")
    req = mind.of("answer", t["id"])[-1]
    assert "tells" not in req.view and list(llm.schema_for(req)["properties"]) == [*two, "next"]
    assert 'For kind=answer: {"gives"' not in req.prompt and f'For kind=answer: {{{text},"next"' in req.prompt
    mind.whom = c["name"]
    evs = say(sim, t, f"And tell {c['name']} the well is low.")
    req = mind.of("answer", t["id"])[-1]
    assert req.view["tells"] == [[key(b), "not yet told"]] == sim._tell_states(ag[t["id"]], me)[:1]
    schema = llm.schema_for(req)
    assert list(schema["properties"]) == [key(b), *two, "next"] == schema["required"]
    assert schema["properties"][key(b)] == {"type": "string", "enum": ["not yet told"]}
    assert f'For kind=answer: {{"{key(b)}":"not yet told",{text},"next"' in req.prompt
    reply = json.loads(sim.events[of(evs, "mind_answer")[0].id].mind["raw_output"])
    assert reply[key(b)] == "not yet told"  # the stub writes the one value the field has
    chat(sim, t, b)  # b is told; c is still to tell: the open one first, then the ended
    assert sim._tell_states(t, me) == [[key(c), "not yet told"], [key(b), "told"]]
    mind.whom = d["name"]
    say(sim, t, f"And tell {d['name']} I am back.")
    sim.state["tick"] += TICKS_PER_DAY  # a test's shortcut to its bedtime a day on
    sim._lapse(t)
    assert sim._tell_states(t, me) == [[key(d), "never got to"], [key(c), "never got to"], [key(b), "told"]]
    mind.whom = b["name"]
    evs = say(sim, t, f"Tell {b['name']} one more thing: the mill is open.")  # b was told: no longer offered
    assert of(evs, "reply")[0].data["tell_no"] == "already passed" and not of(evs, "tell")
    assert b["id"] not in mind.of("answer", t["id"])[-1].view["tell_ids"]
    mind.whom = c["name"]
    say(sim, t, f"Tell {c['name']} one more thing: the mill is open.")  # it never got to c: open again, one field
    states = sim._tell_states(t, me)
    assert states[0] == [key(c), "not yet told"] and len({k for k, _ in states}) == len(states) == 3
    mind.whom = "nobody"
    say(sim, t, f"Did you tell {b['name']} and {c['name']}?")
    req = mind.of("answer", t["id"])[-1]
    assert req.view["tells"] == states and list(llm.schema_for(req)["properties"])[:3] == [k for k, _ in states]
    assert sim._tell_states(t, b) == [] and sim._tell_states(b, me) == []  # for the asker, by the holder, alone
    # the gives row and the move row keep their own first field after the states
    assert memory.schema_text(answer=True, gives=True, tell=True, states=[["A's message to B", "told"]]).count(
        '{"A\'s message to B":"told","gives":"food|nothing",' + text + ',"next"') == 1
    assert memory.schema_text(answer=True, move=True, tell=True, states=[["k", "told"]]).count(
        '{"k":"told","answer":"yes|no",' + text) == 1
    typed = MindRequest("answer", 1, 0, "", "", {"gives": ["food", "nothing"], "tell": ["nobody"], "tells": [["k", "told"]]})
    assert list(llm.schema_for(typed)["properties"]) == ["k", "gives", *two, "next"]


def test_an_open_tell_is_stated_in_the_answers_tail_until_it_is_delivered():
    """R11 (Steering 2026-12-03 04:37Z): while it holds a tell for the speaker, the tail says whom it has not yet
    told, so "did you tell them?" is answered from the world's record."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b, c = [ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"]})][:2]
    mind.whom = b["name"]
    say(sim, t, f"Please tell {b['name']} I said hi.")
    mind.whom = "nobody"
    assert "You have not yet told" not in mind.of("answer", t["id"])[-1].prompt
    assert sim._open_tells(t, me) == f" You have not yet told {b['name']} what {me['name']} asked you to pass on."
    say(sim, t, f"Did you tell {b['name']} what I asked?")
    req = mind.of("answer", t["id"])[-1]
    assert f" You know {b['name']}. You have not yet told {b['name']} what {me['name']} asked you to pass on. You answer {me['name']} now." in req.prompt
    mind.whom = c["name"]
    say(sim, t, f"Please tell {c['name']} I said hi.")
    mind.whom = "nobody"
    assert sim._open_tells(t, me) == f" You have not yet told {b['name']} and {c['name']} what {me['name']} asked you to pass on."
    assert sim._open_tells(t, b) == "" and sim._open_tells(b, me) == ""
    chat(sim, t, b)
    say(sim, t, f"Did you tell {b['name']} what I asked?")
    req = mind.of("answer", t["id"])[-1]
    assert f"You have not yet told {c['name']} what" in req.prompt and f"not yet told {b['name']}" not in req.prompt
    assert any(r.endswith(f"told {b['name']} what {me['name']} asked me to pass on") for r in t["recent"])


def test_a_tell_agreed_on_a_follow_up_holds_the_line_that_named_them():
    """Steering 2026-12-03 05:30Z (the words read's W11.1): a `tell` holds the player's latest line in this
    conversation that names the target, so "tell B I said hi", then "will you?", passes on the first line."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b, c = [ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"]})][:2]
    say(sim, t, f"Tell {b['name']} the mill wheel is stuck.")
    evs = say(sim, t, f"Please tell {b['name']} I said hi.")
    (hi,) = of(evs, "said")
    say(sim, t, f"And {c['name']} should hear that I am back.")
    assert not of(sim.events, "tell") and "relays" not in t  # it has said nobody so far
    mind.whom = b["name"]
    evs = say(sim, t, "Will you?")
    (q,), (tell,), (r,) = of(evs, "said"), of(evs, "tell"), of(evs, "reply")
    assert tell.data == {"to": b["id"], "claim": hi.id, "for": me["id"], "day": 0} and tell.parents == [r.id, hi.id]
    assert r.data["tell"] == b["id"] and [x["origin"] for x in t["relays"]] == [hi.id]
    # the question itself is still a claim it holds, and the one about someone else was never b's message
    assert {q.id, hi.id} <= {x["origin"] for x in held(t, "said")}
    chat(sim, t, b)
    got = next(x for x in held(b) if x.get("relay"))
    assert got["origin"] == hi.id and got["quote"] == f"Please tell {b['name']} I said hi."
    replayable = [e for e in sim.events if e.kind == "told"]
    assert len(replayable) == 1 and replayable[0].data["claim"] == hi.id


def test_with_no_line_naming_them_a_tell_holds_the_line_being_answered():
    """The unnamed branch (Steering 05:30Z): players greet first, so a tell to someone no line names (kin, someone
    standing there) holds the line being answered, and a line from an earlier conversation is never reached for."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    (hello,) = of(say(sim, t, "Hello there."), "said")
    offered = mind.of("answer", t["id"])[-1].view  # whom its prompt offers with nobody named: kin, those it sees
    u = ag[offered["tell_ids"][0]]
    b = next(ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"], u["id"]}))
    (old,) = of(say(sim, t, f"Tell {b['name']} the mill wheel is stuck."), "said")
    for _ in range(S.OCCASION_TICKS):  # the talk window of that line closes: what follows is a new conversation
        sim.step([])
    say(sim, t, "Hello again.")
    mind.whom = u["name"]
    evs = say(sim, t, "Tell your friend there I am looking for them.")
    (line,), (tell,) = of(evs, "said"), of(evs, "tell")
    assert tell.data == {"to": u["id"], "claim": line.id, "for": me["id"], "day": 0} and u["name"] not in line.data["text"]
    mind.whom = b["name"]
    evs = say(sim, t, "So, will you?")
    (line,), (tell,) = of(evs, "said"), of(evs, "tell")
    assert tell.data == {"to": b["id"], "claim": line.id, "for": me["id"], "day": 0}
    # it still holds the line that named them, but that was said in another talk, two hours and more ago
    assert {old.id, hello.id} <= {x["origin"] for x in held(t)} and line.tick - old.tick > S.OCCASION_TICKS


def test_a_promise_said_again_is_the_same_tell():
    """Steering 05:30Z: a `tell` to someone it already holds an open tell to, for this player, is the promise said
    again: no new relay, none of the day's room, the held line as it was. "Not yet, I will" creates nothing. relay-1b
    (F-b): the field no longer offers them while that tell is open; a reply that names them anyway changes nothing."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b, c = [ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"]})][:2]
    mind.whom = b["name"]
    (hi,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "said")
    was = json.dumps({k: t.get(k) for k in ("relays", "tell_day", "relayed")}, sort_keys=True)
    notes = [r for r in t["recent"] if "pass" in r]
    for text in ("Will you?", f"Did you tell {b['name']} yet?", f"Tell {b['name']} I will be late too."):
        evs = say(sim, t, text)
        (r,) = of(evs, "reply")
        assert r.data["tell_no"] == "already telling" and "tell" not in r.data and not of(evs, *NEW_KINDS), text
        assert b["id"] not in of(evs, "mind_answer")[0].data["tell"] and b["name"] not in mind.of("answer", t["id"])[-1].view["tell"]
        assert json.dumps({k: t.get(k) for k in ("relays", "tell_day", "relayed")}, sort_keys=True) == was, text
        assert [r for r in t["recent"] if "pass" in r] == notes, text
    for _ in range(S.OCCASION_TICKS + 1):  # another talk, later: still the one tell, while it is open
        sim.step([])
    assert [x["origin"] for x in t["relays"]] == [hi.id]
    evs = say(sim, t, f"Did you tell {b['name']} what I asked?")
    assert "You have not yet told" in mind.of("answer", t["id"])[-1].prompt
    assert of(evs, "reply")[0].data["tell_no"] == "already telling" and [x["origin"] for x in t["relays"]] == [hi.id]
    mind.whom = c["name"]  # someone else is a tell of its own, and counts toward the day
    evs = say(sim, t, f"And tell {c['name']} I said hi as well.")
    assert of(evs, "tell")[0].data["to"] == c["id"] and len(sim._tells_for(t, me["id"])) == 2
    assert sum(t["tell_day"][str(me["id"])].values()) == 2
    bad = dict(t["relays"][-1])
    t["relays"].append(bad)
    assert any("holds one tell twice" in v for v in claim_violations(sim, t))
    t["relays"].pop()
    assert not claim_violations(sim, t)


def test_how_a_tell_ended_is_stated_to_its_asker_while_the_claim_is_held():
    """R12 (Steering 2026-12-03 05:07Z): the holder's own note of a delivery or a lapse is the last of its day and
    seldom stays in "# Earlier", so the engine keeps how each tell ended, {to, for, origin, end}, and the answer's
    tail says it to the one who asked: one fact a person, an open tell first, else the tell that ended last."""
    sim, me, t, mind = pair(mind=Tells("nobody"))
    ag = sim.state["agents"]
    b, c = [ag[i] for i in sorted(sim._has_met(t) - {me["id"], t["id"]})][:2]
    told = lambda who: f" You told {who} what {me['name']} asked you to pass on."  # noqa: E731
    owes = lambda who: f" You have not yet told {who} what {me['name']} asked you to pass on."  # noqa: E731
    mind.whom = b["name"]
    (sd,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "said")
    mind.whom = "nobody"
    assert "relayed" not in t and sim._ended_tells(t, me) == ""
    chat(sim, t, b)
    assert t["relayed"] == [{"to": b["id"], "for": me["id"], "origin": sd.id, "end": "told"}] and "relays" not in t
    assert sim._ended_tells(t, me) == told(b["name"]) == S.TELL_ENDED["told"].format(who=b["name"], asker=me["name"])
    assert sim._ended_tells(t, b) == "" and sim._ended_tells(b, me) == ""  # said to the asker, by the holder, alone
    t["recent"], t["episodes"] = [], []  # its own note of it is gone, as after a busy day
    say(sim, t, f"Did you tell {b['name']} what I asked?")
    req = mind.of("answer", t["id"])[-1]
    assert f" You know {b['name']}.{told(b['name'])} You answer {me['name']} now." in req.prompt and "not yet told" not in req.prompt
    assert "asked me to pass on" not in req.prompt  # the fact is the world's, not its memory's
    # a second thing for the same person: an answer can't take it on while the first stands (F-b, _passing); the
    # verb, which names its claim, can, and then the open tell is the one fact about them
    mind.whom = b["name"]
    evs = say(sim, t, f"And tell {b['name']} the well is low.")
    mind.whom = "nobody"
    assert of(evs, "reply")[0].data["tell_no"] == "already passed" and "relays" not in t
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == t["id"])
    sim._do_tell(t, eid, "tell", {"to": b["id"], "claim": of(evs, "said")[0].id})
    assert sim._open_tells(t, me) == owes(b["name"]) and sim._ended_tells(t, me) == "" and len(t["relayed"]) == 1
    chat(sim, t, b)
    assert sim._ended_tells(t, me) == told(b["name"]) and len(t["relayed"]) == 2 and not claim_violations(sim, t)
    # one it never got to: the tell to them that ended last speaks, and two people told share a sentence
    mind.whom = c["name"]
    say(sim, t, f"Please tell {c['name']} I said hi.")
    mind.whom = "nobody"
    sim.state["tick"] += TICKS_PER_DAY  # a test's shortcut to its bedtime a day on
    sim._lapse(t)
    never = S.TELL_ENDED["lapsed"].format(who=c["name"], asker=me["name"])
    assert never == f" You never got to tell {c['name']} what {me['name']} asked you to pass on."
    assert sim._ended_tells(t, me) == told(b["name"]) + never and "relays" not in t
    sim._end_tell(t, {"to": c["id"], "for": me["id"], "origin": sd.id}, "told")  # as if it told them an older line since
    assert sim._ended_tells(t, me) == told(f"{b['name']} and {c['name']}") and S.listed(["A", "B", "C"]) == "A, B and C"


def test_how_a_tell_ended_goes_when_its_claim_does_and_a_new_tell_of_it_replaces_it():
    sim, me, t, mind = pair(mind=Tells("nobody"), keep=2)
    b = known(sim, t, me)
    mind.whom = b["name"]
    (sd,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "said")
    mind.whom = "nobody"
    chat(sim, t, b)
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == t["id"])
    assert [d["end"] for d in t["relayed"]] == ["told"]
    sim._do_tell(t, eid, "tell", {"to": b["id"], "claim": sd.id})  # the same claim to the same person, taken on again
    assert "relayed" not in t and len(t["relays"]) == 1 and not claim_violations(sim, t)
    chat(sim, t, b)
    assert [d["end"] for d in t["relayed"]] == ["told"] and "relays" not in t
    say(sim, t, "A second thing I said.")
    assert [c["origin"] for c in held(t)][0] == sd.id and "relayed" in t  # two held: the stake's keep
    say(sim, t, "A third thing I said.")
    assert sd.id not in [c["origin"] for c in held(t)] and "relayed" not in t  # the claim went, and its tell's end with it
    assert sim._ended_tells(t, me) == "" and not claim_violations(sim, t) and not state_violations(sim)


def test_the_invariants_catch_a_tells_end_that_the_state_cannot_bear():
    sim, me, t, mind = pair(mind=Tells("nobody"))
    b = known(sim, t, me)
    mind.whom = b["name"]
    (sd,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "said")
    good = {"to": b["id"], "for": me["id"], "origin": sd.id, "end": "told"}
    for why, bad in (("also open", [good]), ("an end the engine doesn't have", None), ("a claim it doesn't hold", None),
                     ("kept twice", None), ("an empty list", None)):
        if bad is None:
            chat(sim, t, b) if "relays" in t else None
            bad = {"an end the engine doesn't have": [{**good, "end": "forgot"}], "a claim it doesn't hold": [{**good, "origin": 1}],
                   "kept twice": [good, dict(good)], "an empty list": []}[why]
        was = t.get("relayed")
        t["relayed"] = bad
        assert claim_violations(sim, t), why
        if was is None:
            del t["relayed"]
        else:
            t["relayed"] = was
        assert not claim_violations(sim, t)
    plain, _ = world(relay=False)
    plain.state["agents"][0]["relayed"] = [good]
    assert claim_violations(plain, plain.state["agents"][0])


def test_the_errand_runs_only_in_the_villagers_own_free_time():
    sim, me = world()
    t = listener(sim, me)
    b = known(sim, t, me)
    sim._in_work_block = lambda a: True  # its whole day is work
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
    sim.run_until(sim.state["tick"] + TICKS_PER_DAY // 3)
    assert of(sim.events, "tell") and not of(sim.events, "tell_due", "told") and len(t["relays"]) == 1
    del sim._in_work_block
    sick = sim.state.setdefault("sick", {}).setdefault("ill", {})
    for why, on, off in (("a step runs", lambda: t.update(override={"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 5}),
                          lambda: t.update(override=None)),
                         ("it is sick", lambda: sick.update({str(t["id"]): 1}), lambda: sick.pop(str(t["id"]))),
                         ("its target sleeps", lambda: b.update(asleep=True), lambda: b.update(asleep=False))):
        t["override"] = None
        t["relays"][0].pop("tried", None)
        on()
        n = len(sim.events)
        sim._tell_due(t)
        assert not of(sim.events[n:], "tell_due"), why
        off()


def test_a_tell_it_never_delivers_lapses_at_its_bedtime_the_day_after_and_the_reflection_hears_of_it():
    mind = Rec()
    sim, me = world(mind=mind, step_ticks=1)
    t = listener(sim, me)
    b = known(sim, t, me)
    chk = Checker(sim)
    assert not chk.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
    sim._told = lambda *a, **k: None  # the two never get to stand together
    sim._near = (lambda near: lambda x, y: False if {x["id"], y["id"]} == {t["id"], b["id"]} else near(x, y))(sim._near)
    while not of(sim.events, "lapsed") and sim.state["tick"] < 3 * TICKS_PER_DAY:
        assert not chk.step([])
    (tell,), (lapsed,) = of(sim.events, "tell"), of(sim.events, "lapsed")
    assert lapsed.actor == t["id"] and lapsed.data == {"to": b["id"], "for": me["id"]} and lapsed.parents == [tell.id]
    assert TICKS_PER_DAY <= lapsed.tick - tell.tick < 2 * TICKS_PER_DAY and lapsed.tick // TICKS_PER_DAY == 1
    due = [e for e in of(sim.events, "tell_due")]
    assert 1 <= len(due) <= 2 and len({e.tick // TICKS_PER_DAY for e in due}) == len(due)  # one errand a day
    assert "relays" not in t and any(c["origin"] == tell.data["claim"] for c in held(t))  # the claim stays; the errand is over
    assert t["relayed"] == [{"to": b["id"], "for": me["id"], "origin": tell.data["claim"], "end": "lapsed"}]  # R12
    assert sim._ended_tells(t, me) == f" You never got to tell {b['name']} what {me['name']} asked you to pass on."
    note = f"never got to tell {b['name']} what {me['name']} asked me to pass on"
    reflect = next(r for r in mind.of("reflect", t["id"]) if r.tick >= lapsed.tick)
    assert note in reflect.prompt and reflect.tick == lapsed.tick  # at its bedtime, before the day's reflection is asked for
    n = len(sim.events)
    sim.run_until(sim.state["tick"] + TICKS_PER_DAY)
    assert not of(sim.events[n:], *NEW_KINDS)
    assert sim._ended_tells(t, me).startswith(" You never got to tell ")  # a day on, whatever its memory kept


def test_a_tell_that_lapses_with_its_errand_on_the_way_ends_the_errand():
    """An errand that only got its turn just before the bedtime its tell lapses at (a day too busy for it) has
    nowhere to go once the tell is gone, as a come's has (living-1's standing check reached it: a villager kept busy
    by its own turns; the Checker's "tell errand with no open tell")."""
    sim, me = world()
    t = listener(sim, me)
    b = known(sim, t, me)
    chk = Checker(sim)
    assert not chk.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
    sim._told = lambda *a, **k: None  # the two never get to stand together
    sim._near = (lambda near: lambda x, y: False if {x["id"], y["id"]} == {t["id"], b["id"]} else near(x, y))(sim._near)
    free = sim._errand_free
    sim._errand_free = lambda a: free(a) and a is not t
    while not of(sim.events, "tell"):
        assert not chk.step([])
    (tell,) = of(sim.events, "tell")
    last = lambda: (not t["asleep"] and sim.state["tick"] + 1 >= t["sleep_tick"]  # noqa: E731
                    and t["sleep_tick"] - tell.tick >= TICKS_PER_DAY)
    sim._errand_free = lambda a: free(a) and (a is not t or last())  # its day leaves it no time until the last tick
    while not of(sim.events, "lapsed") and sim.state["tick"] < 3 * TICKS_PER_DAY:
        assert not chk.step([])
    (due,), (lapsed,) = of(sim.events, "tell_due"), of(sim.events, "lapsed")
    assert lapsed.tick == due.tick + 1 and t["override"] is None and "relays" not in t
    for _ in range(6):
        assert not chk.step([])


def test_a_world_resumed_mid_errand_goes_on_as_the_one_that_never_stopped():
    sim, me = world()
    t = listener(sim, me)
    b = known(sim, t, me)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
    while not of(sim.events, "tell_due"):
        sim.step([])
    assert t["relays"] and t["override"]["do"] == "tell" and not of(sim.events, "told")
    twin = Sim.restore(json.loads(json.dumps(sim.snapshot())), list(sim.events), StubMind())
    for s in (sim, twin):
        s.run_until(2 * TICKS_PER_DAY)
        s.finish()
    assert [e.to_json() for e in twin.events] == [e.to_json() for e in sim.events]
    assert len(of(sim.events, "told")) == 1


# ------------------------------------------------------------------ R6, R6a: the verb
def test_tell_is_a_verb_row_any_loop_can_call():
    row = verbs.VERBS["tell"]
    assert row["who"] == ("mind",) and row["takes"] == "claim" and row["handler"] == "_do_tell" and row["kind"] == "reach"
    assert row["step"] is None and "menu" not in row["words"]  # no deliberation's menu and no plan's step names it
    assert "tell" not in S.DELIBERATE_ACTIONS and "tell" not in S.PLAYER_ACTIONS and "tell" not in S.STEP_DOS
    assert "tell" in S.RULE_STEPS and "tell" in S.REACH_STEPS
    sim, me, t, _ = pair(mind=Tells("nobody"))
    b, s = known(sim, t, me), stranger(sim, t, me)
    eid = 1

    def call(target):
        n = len(sim.events)
        sim._do_tell(t, eid, "tell", target)
        assert not state_violations(sim)
        return sim.events[n:]

    (r,) = call(b["id"])
    assert r.kind == "receipt" and r.data == {"action": "tell", "ok": False, "why": "no claim"}  # nothing said to it yet
    say(sim, t, "The first thing I said.")
    say(sim, t, "The last thing I said.")
    first, last = held(t)
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == t["id"])  # a loop's own call
    for target, why in ((s["id"], "not met"), ({"to": s["id"], "claim": 0}, "no claim"), (99, "unknown target"), (t["id"], "unknown target"), (me["id"], "unknown target"),
                        ("x", "unknown target"), ({"to": b["id"], "claim": 1}, "no claim")):
        (r,) = call(target)
        assert r.kind == "receipt" and (r.data["ok"], r.data["why"]) == (False, why), target
    (tell,) = call({"to": b["id"], "claim": first["id"]})  # tell(whom, claim): the claim by its id
    assert tell.kind == "tell" and tell.data == {"to": b["id"], "claim": first["id"], "for": me["id"], "day": 0}
    assert tell.parents == [eid, first["id"]]
    for again in (b["id"], {"to": b["id"], "claim": first["id"]}):  # it is telling them already: nothing new
        (r,) = call(again)
        assert r.kind == "receipt" and (r.data["ok"], r.data["why"]) == (False, "already telling"), again
    assert len(t["relays"]) == 1 and t["tell_day"] == {str(me["id"]): {"0": 1}}
    (tell2,) = call({"to": b["id"], "claim": last["id"]})  # a call that names another claim adds a second message
    assert tell2.data["claim"] == last["id"] and len(t["relays"]) == 2
    more = others(sim, me, t, b, s)[:5]
    for o in more:
        sim._met(t, o["id"])  # (a test's shortcut to five more people it knows)
    *more, seventh = more
    (tell3,) = call(more[0]["id"])  # no claim named: the player's last line to it
    assert tell3.kind == "tell" and tell3.data["claim"] == last["id"] and t["tell_day"] == {str(me["id"]): {"0": 3}}
    for i, o in enumerate(more[1:]):  # F-e: past three, a tell waits for tomorrow; nothing is refused until 6 are open
        (tell_n,) = call(o["id"])
        assert tell_n.kind == "tell" and tell_n.data["day"] == 1 and t["tell_day"][str(me["id"])] == {"0": 3, "1": i + 1}
    (r,) = call(seventh["id"])
    assert r.kind == "receipt" and r.data["why"] == "too many tells" and len(t["relays"]) == 6  # R10: six open for one player
    (r,) = call(more[0]["id"])
    assert r.data["why"] == "already telling"  # said again, a promise is no new tell, at the cap or under it
    # F-d: through the verb, a stranger can be told only when the claim names them
    sim._told(t, b, eid, tell.id)
    say(sim, t, f"{s['name']} should hear that the bridge is out.")
    names_s = held(t)[-1]
    assert s["id"] in names_s["about"] and s["id"] not in sim._has_met(t)
    (r,) = call({"to": s["id"], "claim": last["id"]})
    assert r.data["why"] == "not met"
    (tell_s,) = call({"to": s["id"], "claim": names_s["id"]})
    assert tell_s.kind == "tell" and tell_s.data["to"] == s["id"]
    assert not relay_violations(sim.events) and not claim_violations(sim, t)


def test_a_claim_it_was_told_can_be_told_on_by_its_id():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    x = credulous(sim, others(sim, me, t)[0], me)
    chat(sim, t, x)
    (c1,) = held(x)
    b = next(o for o in others(sim, me, t, x) if o["id"] in sim._has_met(x))
    n = len(sim.events)
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == x["id"])
    sim._do_tell(x, eid, "tell", {"to": b["id"], "claim": c1["id"]})
    (tell,) = sim.events[n:]
    assert tell.data == {"to": b["id"], "claim": c1["id"], "for": me["id"], "day": 0}
    (talk, *_) = chat(sim, x, b)
    c2 = held(b)[-1]
    assert (c2["hops"], c2["relay"], c2["from"], c2["quote"]) == (2, 1, x["id"], c1["quote"])  # whole, as x holds it
    assert c2["what"] == f"{me['name']} said to someone" and not claim_violations(sim, b)
    assert all("claims" not in e.data for e in chat(sim, b, credulous(sim, others(sim, me, t, x, b)[0], me)))


# ------------------------------------------------------------------ R5, R7: what the prompts show
def test_an_answers_prompt_offers_a_tell_field_and_names_who_the_line_names(order):
    two, text = order
    sim, me, t, mind = pair()
    b, s = known(sim, t, me), stranger(sim, t, me)
    say(sim, t, f"Please tell {b['name']} I owe them a meal, and say hello to {s['name']}.")
    req = mind.of("answer", t["id"])[-1]
    ag = sim.state["agents"]
    assert req.view["tell"][-1] == "nobody" and req.view["tell"][:-1] == [ag[i]["name"] for i in req.view["tell_ids"]]
    assert req.view["tell_ids"] == sorted(req.view["tell_ids"]) and b["id"] in req.view["tell_ids"]
    assert not {me["id"], t["id"]} & set(req.view["tell_ids"]) and s["id"] in req.view["tell_ids"]  # F-d: a stranger it names
    assert req.view["tell_ids"] == sorted([b["id"], s["id"]])  # F-f: a line that names anyone offers only those it names
    assert set(req.view["tell_ids"]) <= sim._has_met(t) | {o["id"] for o in ag if sim._together(t, o)} | {s["id"]}
    assert f" You know {b['name']}. You answer {me['name']} now." in req.prompt and "never met" not in req.prompt
    ask = S.tell_ask(me["name"])
    assert ask == (f" tell is who you now agree to pass {me['name']}'s message on to: one person, by name, or nobody. If you"
                   " name someone, you go and tell them when you next have time of your own.")
    says = f" says is what you say back to {me['name']}, aloud, in one line."
    tail = ask + says if two[0] == "tell" else says + ask  # F-c: each sentence stands where its field does
    assert f" You answer {me['name']} now." in req.prompt and f"{tail} next is what you do after" in req.prompt
    assert f'{text},"next"' in req.prompt
    schema = llm.schema_for(req)
    assert list(schema["properties"])[-3:] == [*two, "next"] and schema["required"] == list(schema["properties"])
    assert schema["properties"]["tell"] == {"type": "string", "enum": req.view["tell"]} and schema["additionalProperties"] is False
    plain = MindRequest("answer", 1, 0, "", "", {})
    assert llm.schema_for(plain) == llm.SCHEMAS["answer"]
    assert memory.schema_text(answer=True, tell=True).count('"tell":"a name|nobody"') == 1
    assert '"tell"' not in memory.schema_text(answer=True) and '"tell"' not in memory.schema_text()


def test_a_keyed_offers_answer_has_no_tell():
    sim, me, t, mind = pair()
    act(sim, "offer", t, give={"coin": 3}, want={"food": 1})
    req = mind.of("answer", t["id"])[-1]
    assert req.view.get("trade") and "tell" not in req.view and '"tell"' not in req.prompt
    (r,) = [e for e in sim.events if e.kind == "mind_answer"]
    assert "tell" not in r.data


def test_claims_reach_the_answer_plan_and_reflect_prompts_through_one_section():
    mind = Rec()
    sim, me = world(mind=mind)
    t = listener(sim, me)
    b = known(sim, t, me)
    say(sim, t, "The first thing I said.")
    first = mind.of("answer", t["id"])[-1]
    assert HEADING not in first.prompt  # the line it answers is in the tail, and it holds nothing else
    say(sim, t, f"What do you make of {b['name']}?")
    second = mind.of("answer", t["id"])[-1]
    told = second.prompt[second.prompt.index(HEADING):second.prompt.index("# Now (answer)")]
    assert told == f'{HEADING}\n- Day 1: {me["name"]} said to me: "The first thing I said."\n\n'
    assert second.prompt.count(HEADING) == 1
    for i in range(3):
        say(sim, t, f"Line {i}, said to pass the time.")
    last = mind.of("answer", t["id"])[-1]
    shown = last.prompt[last.prompt.index(HEADING):last.prompt.index("# Now (answer)")].strip().split("\n")[1:]
    assert len(shown) == claims.SHOWN_ANSWER and shown[0].endswith('"Line 1, said to pass the time."')  # newest first, but for the line itself
    assert all(HEADING not in r.prompt and '"tell"' not in r.prompt for r in mind.of("deliberate"))
    n = len(mind.reqs)
    sim.run_until(TICKS_PER_DAY + TICKS_PER_DAY // 3)
    day = [r for r in mind.reqs[n:] if r.agent_id == t["id"] and r.kind in ("plan", "reflect")]
    assert {r.kind for r in day} == {"plan", "reflect"}
    for r in day:
        shown = r.prompt[r.prompt.index(HEADING):r.prompt.index(f"# Now ({r.kind})")].strip().split("\n")[1:]
        assert len(shown) == claims.SHOWN_DAY and all(s.startswith(f"- Day 1: {me['name']} ") for s in shown), r.kind
    quiet = [r for r in mind.reqs[n:] if r.kind in ("plan", "reflect") and not sim.state["agents"][r.agent_id].get("claims")]
    assert quiet and all(HEADING not in r.prompt for r in quiet)
    assert all(HEADING not in r.prompt for r in mind.reqs[n:] if r.kind == "deliberate")


def test_a_plan_shows_only_claims_about_people_it_met_in_the_last_day():
    sim, me, t, _ = pair()
    say(sim, t, "The first thing I said.")
    assert len(sim._told_lines(t, "plan")) == 1 and len(sim._told_lines(t, "reflect")) == 1
    t["relationships"][str(me["id"])]["last"] = sim.state["tick"] - TICKS_PER_DAY
    assert sim._told_lines(t, "plan") == [] and len(sim._told_lines(t, "answer", me["id"])) == 1
    assert sim._told_lines(t, "answer", me["id"], line=held(t)[0]["id"]) == []


# ------------------------------------------------------------------ R9.7: the player's view
def test_the_player_is_sent_none_of_it():
    sim, me = world()
    t = listener(sim, me)
    b = known(sim, t, me)
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": f"Please tell {b['name']} I said hi."}])
    sim.run_until(sim.state["tick"] + TICKS_PER_DAY // 2)
    ev = [json.loads(e.to_json()) for e in sim.events]
    everyone = {a["id"] for a in sim.state["agents"]}
    assert {e["kind"] for e in ev} >= {"tell", "tell_due", "told"}
    reply = next(e for e in ev if e["kind"] == "reply" and "tell" in e["data"])
    assert "tell" not in inhabitant.scrub(reply, me["id"], sim.events)["data"]
    for e in ev:
        if e["kind"] in NEW_KINDS:
            assert not inhabitant.witnessed(e, me["id"], everyone, e["tick"]), e["kind"]  # even standing beside them
        elif inhabitant.witnessed(e, me["id"], everyone, e["tick"]) and e["actor"] != me["id"]:
            seen = inhabitant.scrub(e, me["id"], sim.events)["data"]
            assert not {"tell", "tell_no", "claims", "claim"} & set(seen), e["kind"]
    # and a `told` opens no deliberation: the one told just holds it
    told = next(e for e in sim.events if e.kind == "told")
    assert not any(told.id in e.parents for e in sim.events[told.id:] if e.origin == "mind")


# ------------------------------------------------------------------ R8: the stake, the flag and the label
def test_the_stake_is_recorded_in_genesis_and_the_flag_starts_a_new_world_only(tmp_path, monkeypatch):
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 6, 12, relay=True)
    assert persist.config(out)["relay"] == RELAY and r.sim.state["stakes"]["relay"] == RELAY
    assert r.sim.events[0].data["population"]["stakes"]["relay"] == RELAY and r.sim.events[0].data["engine"] == S.ENGINE_VERSION
    for _ in range(3):
        r.step()
    r.finish()
    plain = str(tmp_path / "plain")
    p = live.LiveRunner(plain, StubMind(), 6, 12)
    assert "relay" not in persist.config(plain) and "relay" not in p.sim.state.get("stakes", {})
    p.finish()

    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    with pytest.raises(SystemExit, match="started without --relay"):
        live.main(["--out", plain, "--no-warm-up", "--relay"])
    build_1 = ["--things", "--hold", "--typed", "--consent", "private"]  # --sandbox, until relay joined it (2026-12-04)
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8"] + build_1)
    assert "relay" not in serve.stakes  # the stake is set by its flag or by the preset, never by the other flags
    live.main(["--out", str(tmp_path / "sr"), "--no-warm-up", "--agents", "8", "--relay"] + build_1)
    assert serve.stakes["relay"] == RELAY and {"things", "hold"} <= set(serve.stakes)
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert {k: v for k, v in serve.stakes["relay"].items() if k not in ("voice", "come", "hearsay")} == RELAY  # its parts
    assert {"things", "hold"} <= set(serve.stakes)  # since 2026-12-04 and 2026-12-08 are tested where they are built


def test_the_stakes_parameters_are_the_worlds_own():
    sim, me, t, _ = pair(quote=[40, 20, 10], keep=2)
    say(sim, t, LONG)
    (c,) = held(t)
    assert c["quote"] == cut(LONG, 40)
    x = credulous(sim, others(sim, me, t)[0], me)
    chat(sim, t, x)
    assert held(x)[0]["quote"] == cut(LONG, 20) and not claim_violations(sim, x)
    assert RELAY == {"step_ticks": 18, "quote": [120, 60, 30], "keep": 12, "a_day": 3, "open": 6}


# ------------------------------------------------------------------ the invariants catch what they are for
def test_the_invariants_catch_a_claim_that_says_more_than_its_hop_allows():
    sim, me, t, _ = pair()
    say(sim, t, LONG)
    x, z = (credulous(sim, o, me) for o in others(sim, me, t)[:2])
    chat(sim, t, x)
    chat(sim, x, z)
    (c2,) = held(z)
    assert not claim_violations(sim, z)
    for change in ({"what": f"{me['name']} said to {t['name']}"}, {"quote": cut(LONG, 60)}, {"hops": 3}, {"by": z["id"]},
                   {"origin": c2["id"]}, {"k": "sang"}, {"tick": c2["tick"] - 1}):
        z["claims"] = [{**c2, **change}]
        assert claim_violations(sim, z), change
    z["claims"] = [c2, dict(c2)]
    assert any("one origin" in v for v in claim_violations(sim, z))
    z["claims"] = [c2]
    z["relays"] = [{"to": x["id"], "origin": 1, "for": me["id"], "event": 1, "tick": 0, "day": 0}]
    assert any("open tell" in v for v in claim_violations(sim, z))
    del z["relays"]
    plain, me2, t2, _ = pair(relay=False)
    t2["claims"] = [c2]
    assert any("without the stake" in v for v in claim_violations(plain, t2))


def test_the_log_invariant_catches_a_tell_ended_twice_or_taken_for_no_reply():
    sim, me, t, _ = pair()
    b = known(sim, t, me)
    (tell,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "tell")
    chat(sim, t, b)
    ev = list(sim.events)
    assert not relay_violations(ev)
    told = next(e for e in ev if e.kind == "told")
    again = Event(len(ev), told.tick, "told", "rule", told.actor, dict(told.data), list(told.parents))
    assert any("ended at" in v for v in relay_violations(ev + [again]))
    early = Event(len(ev), tell.tick + 5, "lapsed", "rule", t["id"], {"to": b["id"], "for": me["id"]}, [tell.id])
    assert relay_violations(ev[:told.id] + [early], told.id)
    wrong = Event(len(ev), tell.tick, "tell", "rule", t["id"], {"to": me["id"], "claim": tell.data["claim"], "for": me["id"], "day": 0},
                  list(tell.parents))
    assert relay_violations(ev + [wrong], len(ev))
    def more(days, start=len(ev)):
        return [Event(start + i, tell.tick, "tell", "rule", t["id"], {**tell.data, "day": d}, list(tell.parents))
                for i, d in enumerate(days)]

    undone = ev[:told.id]  # the log before it was told: that tell is still open
    assert not relay_violations(undone + more([0, 0, 1, 1, 1], told.id), told.id)  # F-e: three to a day, then the next
    assert any("first day with room" in v for v in relay_violations(undone + more([0, 0, 0], told.id), told.id))  # a 4th on day 0
    assert any("first day with room" in v for v in relay_violations(undone + more([0, 1], told.id), told.id))  # room left today
    assert any("first day with room" in v for v in relay_violations(undone + more([0, 0, 2], told.id), told.id))
    assert any("6 open already" in v for v in relay_violations(undone + more([0, 0, 1, 1, 1, 2], told.id), told.id))  # R10
    assert not relay_violations(ev + more([0, 0, 1, 1, 1, 2]), len(ev))  # one of them ended: six may be open again
    soon = Event(len(ev), tell.tick, "tell", "rule", t["id"], {**tell.data, "day": 1}, list(tell.parents))
    assert any("first day with room" in v for v in relay_violations(ev + [soon], len(ev)))
    queued = more([0, 0, 1], told.id)
    errand = Event(told.id + 3, tell.tick + 1, "tell_due", "rule", t["id"], {"to": b["id"], "for": me["id"]}, [queued[2].id])
    assert relay_violations(undone + queued + [errand], told.id + 3)  # an errand before its tell's day
    late = Event(told.id + 3, TICKS_PER_DAY + 5, "lapsed", "rule", t["id"], {"to": b["id"], "for": me["id"]}, [queued[2].id])
    assert relay_violations(undone + queued + [late], told.id + 3)  # a lapse on its errand day, a day short
    late.tick = 2 * TICKS_PER_DAY + 5
    assert not relay_violations(undone + queued + [late], told.id + 3)
    book = t["tell_day"][str(me["id"])]
    for bad in ({"0": 4}, {"0": 0}, {}):
        t["tell_day"][str(me["id"])] = bad
        assert any("tells taken" in v for v in claim_violations(sim, t)), bad
    t["tell_day"][str(me["id"])] = book
    assert not claim_violations(sim, t)
    evs = say(sim, t, f"Please tell {b['name']} I said hi again.")  # b was told: an answer takes no second (F-b)
    assert "relays" not in t and b["id"] not in of(evs, "mind_answer")[0].data["tell"]
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == t["id"])
    sim._do_tell(t, eid, "tell", {"to": b["id"], "claim": of(evs, "said")[0].id})  # the verb names its claim, and may
    assert len(t["relays"]) == 1 and not claim_violations(sim, t)
    for change in ({"day": 1}, {"day": -1}, {"extra": 1}):
        was = dict(t["relays"][0])
        t["relays"][0].update(change)
        assert claim_violations(sim, t), change
        t["relays"][0] = was
    assert not claim_violations(sim, t)


# ------------------------------------------------------------------ `tell` is no deliberation's action (Review, #126)
ENGINE_48_STRAY = {  # written by engine 48's own code (main 0379c41) for stray() below, without the stake
    (4, ""): "bac2ae45bb8f713413a12d1119d8d75412d4822ba31edde44e62289d2f6ccc8f",
    (4, "pass it on"): "306d3aae6b23844413fbd3e54aa9f8782bd4507a2143cbb1f469c32d3146feb4",
    (5, ""): "3844a97ccbde2400c44a3388328c130f38adbf9cd7a6b6d0e947f2633630699d",
    (5, "pass it on"): "6dcb5ede7b2ab847c6d67cff89dde2d92dd049c0d29559f651d600e81ed09a24",
}


class Stray(StubMind):
    """A mind whose every deliberation names `tell` as its action (and as a step of its plan), as an unstructured,
    scripted or replayed mind can."""

    def __init__(self, goal):
        self.goal = goal

    def decide(self, req):
        r = super().decide(req)
        if req.kind != "deliberate":
            return r
        t = (req.view.get("people") or [0])[0]
        return MindReply(json.dumps({"action": "tell", "target": t, "goal": self.goal}), r.model, r.sampling, "stop")


def stray(seed, goal, relay=False, check=False):
    pop = generate_population(seed, 30)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), **({"relay": json.loads(json.dumps(RELAY))} if relay else {})}
    sim = Sim(seed, 30, Stray(goal), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    me = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None)
    step = Checker(sim).step if check else (lambda acts: sim.step(acts) or [])
    assert not step([{"kind": "possess", "agent": me["id"]}])
    for k in range(60):
        here = [o for o in sim.state["agents"] if o["id"] != me["id"] and o["place"] == me["place"] and not o["asleep"]]
        bad = step([{"kind": "act", "action": "say", "target": here[0]["id"], "text": "Tell everyone I said hello"}]
                   if here and k % 3 == 0 else [])
        assert not bad, bad
    sim.finish()
    return sim


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("seed,goal", sorted(ENGINE_48_STRAY))
def test_a_deliberation_that_names_tell_is_an_unknown_action_as_in_engine_48(monkeypatch, seed, goal):
    """`tell` is a mind's verb with no menu line and no step rank: an answer's own field proposes it, and no
    deliberation's reply may name it. One that does gets engine 48's receipt, and in a world without the stake the
    log is the one engine 48's own code wrote (its hash, taken at main 0379c41), apart from the engine field."""
    # answer-stays (engine 54) keeps a villager with a line or an offer still to answer from setting off, which
    # these pins predate; this test is about the relay stake, so it runs with the rule set aside (the pins then still hold
    # byte for byte, which is also the proof that the rule moves nothing else in a player's world).
    # tests/test_answer_stays.py covers the rule itself.
    monkeypatch.setattr(S.Sim, "_owes_answer", lambda self, a: False)
    sim = stray(seed, goal)
    text = "".join(e.to_json() for e in sim.events[1:] if e.kind != "checkpoint")
    assert hashlib.sha256(text.encode()).hexdigest() == ENGINE_48_STRAY[seed, goal]
    named = [e for e in sim.events if e.kind == "receipt" and e.data.get("action") == "tell"]
    assert named and all(e.data == {"action": "tell", "ok": False, "why": "unparseable or unknown action"} for e in named)
    assert not of(sim.events, *NEW_KINDS)


@pytest.mark.parametrize("goal", ["", "pass it on"])
def test_a_deliberation_that_names_tell_takes_nothing_on_with_the_stake_either(goal):
    sim = stray(4, goal, relay=True, check=True)
    ev = sim.events
    named = [e for e in ev if e.kind == "receipt" and e.data.get("action") == "tell"]
    assert named and all(e.data["why"] == "unparseable or unknown action" for e in named)
    # the only tells are the ones an answer's own field proposed (the stub names one where the line says "tell")
    assert all(ev[t.parents[0]].kind == "reply" for t in of(ev, "tell")) and not relay_violations(ev)
    assert not any((a["override"] or {}).get("do") == "tell" and "relay" not in a["override"] for a in sim.state["agents"])
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()


def test_what_a_deliberation_may_name_is_its_menu_and_a_plans_steps():
    assert set(verbs.MIND_ACTS) == set(verbs.DELIBERATE_ACTIONS) | {"shop"} and "tell" not in verbs.MIND_ACTS
    assert "mind" in verbs.VERBS["tell"]["who"]  # a mind's verb all the same: the answer call's field
    sim, me, t, _ = pair()
    with pytest.raises(ValueError, match="bad action 'tell'"):  # nor is it a player's act: refused as any unknown one
        sim.take({"kind": "act", "action": "tell", "target": t["id"]})
    eid = next(e.id for e in reversed(sim.events) if e.origin == "mind" and e.actor == t["id"])
    for out in ({"action": "tell", "target": me["id"]}, {"action": "tell", "target": me["id"], "goal": "pass it on"},
                {"action": "wait", "goal": "pass it on", "then": [{"do": "tell", "target": me["id"]}]}):
        n = len(sim.events)
        sim._resolve(t, out, eid)
        assert not of(sim.events[n:], *NEW_KINDS) and (t["override"] or {}).get("do") != "tell" and not state_violations(sim)
        assert not any(s["do"] == "tell" for s in (t["intent"] or {}).get("steps", []))
