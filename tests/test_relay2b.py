"""relay-2b (engine 52; plan/relay-2b-notes.md, Steering 2026-12-03 08:44Z, cut to words only at 11:26Z after its
words read): a claim that passes is said aloud, and its listener answers.

The claim still passes by rule, in the tick of its talk or its `told`: the words come after and gate nothing. The
teller is asked for one line (kind `pass`), at most `a_day` of them a day; the listener for a line back (kind
`heard`), and for nothing else: the engine holds no act for a listener's turn, so whatever its words promise, they
start nothing. All of it sits behind `relay.voice`: a relay world without it is relay-2a's log, and a world with it
differs from the same world with every pass left silent only in its own events."""
import hashlib
import json
import random
import re

import pytest

from asiimov import claims as claim_rules
from asiimov import inhabitant, live, llm, memory, persist
from asiimov import sim as S
from asiimov.claims import HEARD_ATTEMPT, PASS_ATTEMPT, RANK, RELAY, VOICE, cut, yours
from asiimov.events import Event
from asiimov.invariants import Checker, claim_violations, relay_violations, state_violations, voice_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_voice import HEARD_ASK, HEARD_NOTHING, PASS_ASK, heard_tail, pass_tail
from test_relay import LONG, Rec, Thieves, chat, held, of, others, pair, say, session, stakes, village

V = dict(VOICE)
VOICE_KINDS = ("mind_pass", "mind_heard", "voiced", "unvoiced")


def reply(out):
    return MindReply(out if isinstance(out, str) else json.dumps(out, sort_keys=True), "stub", {"temperature": 0}, "stop")


class Says(Rec):
    """The stub, whose line as a teller (`line`) and whose turn as a listener (`back`) are a test's own: a reply,
    or a function of the request."""

    def __init__(self, line=None, back=None):
        super().__init__()
        self.line, self.back = line, back

    def decide(self, req):
        stub = super().decide(req)
        out = {"pass": self.line, "heard": self.back}.get(req.kind)
        if out is None:
            return stub
        return reply(out(req) if callable(out) else out)


KEEN = "I'll tell the others, and I'll go and find him."


class Promises(Thieves):
    """The thieving stub, whose listeners answer with a promise, and with the act fields a turn had before the words
    read: the engine reads the words and nothing else."""

    def decide(self, req):
        if req.kind != "heard":
            return super().decide(req)
        return reply({"says": KEEN, "do": "tell", "whom": "nobody", "tell": "nobody"})


def quiet(sim, *who):
    """These villagers have no occasion of their own for a long while (a test's shortcut), so a voice call of
    theirs is never beside a request of their own."""
    for o in who:
        o["cooldown_until"] = o["sleep_tick"] = sim.state["tick"] + 400


def fly(sim):
    """What the next commit does with the voice calls: file what waits, and land what is due, in order. Returns the
    events."""
    n = len(sim.events)
    due = sim._voice_fly()
    for aid in sim._order(sorted(due)):
        f, req, rep = due[aid]
        sim._voice_land(sim.state["agents"][aid], f, req, rep, S._parse(rep))
    assert not state_violations(sim)
    bad = voice_violations(sim, n) + relay_violations(sim.events, n)
    assert not bad, bad
    return sim.events[n:]


def scene(mind=None, x_away=False, gifts=1, **over):
    """A village with the voice stake where `a` has just given `t` food, and `t` has told `x` of it in a talk: the
    pass waits to be said aloud. `x_away`: `x` stands somewhere else than the two. Returns (sim, a, t, x, mind, the
    talk event)."""
    mind = mind or Rec()
    sim, a, t = village(voice=V, **over)
    sim.mind = mind
    for _ in range(gifts):
        sim._give(a, t, "give_food", 0)
    x = next(o for o in others(sim, a, t) if not o["asleep"] and o["place"] is not None
             and (o["place"] != t["place"]) == x_away and o["family"] not in (a["family"], t["family"]))
    quiet(sim, a, t, x)
    return sim, a, t, x, mind, told(sim, t, x, a)


def away(sim, o, by):
    """`o` stands somewhere else than `by` now (a test's shortcut: it walked off after it heard the line)."""
    o["place"] = next(p for p in sorted(sim.map["places"]) if p != by["place"])


def told(sim, y, x, about):
    """`y` tells `x`, who knows `about` and takes up what it hears, a claim in a talk. Returns the talk event."""
    sim._met(x, about["id"])
    x["cognition"]["credulity"] = 1000
    n = len(held(x))
    talk = [e for e in chat(sim, y, x) if "claims" in e.data][-1]  # (a pair may talk twice in a tick, each as speaker)
    assert len(held(x)) > n and sim.state["voice"][-1] == {
        "k": "pass", "by": y["id"], "to": x["id"], "origin": held(x)[-1]["origin"], "event": talk.id}
    return talk


# ------------------------------------------------------------------ the stake: worlds without it, and what it adds
ENGINE_51 = {  # written by relay-2a's own code (acba0e5) with the relay stake: a thieving village, and a day of play
    1: ("858f4563e1e3a074ae259d42d53a6f93280556b959b88cb330eb1067e41580b7",
        "eb64adbb1c8ea6cf0ae9bc0b822cc5788be8c6935d678a133e3c0a1b10077ba2"),
    2: ("769bb77c0cbac4ab880a3e2c914dc82ef958bb87c3fdb6f322cb9241dd225d43",
        "0b2b0b9d5db4afdcf78e27de0218db5cc11cb680e734a560e946e2ebeed7233b"),
    3: ("3e2baa68135cf3d0806c5837c2a9fab614935dde233f93c0e2fb3795d09c7723",
        "725400a69c78c2c04c6205bf098f8c1fce37bd47564c01427fa51d3906335e94"),
}


def hashed(sim):
    return hashlib.sha256("".join(e.to_json() for e in sim.events[1:] if e.kind != "checkpoint").encode()).hexdigest()


def thieving(seed, n=40, days=3, mind=None, check=False, **over):
    """A village with the relay stake and nobody playing, where the dishonest steal once a day."""
    pop = generate_population(seed, n)
    pop["stakes"] = stakes(True, **over)
    sim = Sim(seed, n, mind or Thieves(), genesis=pop)
    step = Checker(sim).step if check else (lambda acts: sim.step(acts) or [])
    while sim.state["tick"] < days * TICKS_PER_DAY:
        bad = step([])
        assert not bad, bad
    sim.finish()
    return sim


@pytest.mark.usefixtures("days_from_0")
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_relay_world_without_voice_is_relay_2as_log(monkeypatch, seed):
    """The stake's own bar: with `relay` and no `voice`, a thieving village of three days and a day of play write
    the logs relay-2a's own code wrote for them (their hashes, taken at acba0e5), apart from the engine field."""
    # answer-stays (engine 54) keeps a villager with a line or an offer still to answer from setting off, which
    # these pins predate; this test is about voice, so it runs with the rule set aside (the pins then still hold
    # byte for byte, which is also the proof that the rule moves nothing else in a player's world).
    # tests/test_answer_stays.py covers the rule itself.
    # deliberate-fly (65) lets a held player world's deliberations fly from t to t+2, which these pins predate; set
    # aside here (tests/test_deliberate_fly.py covers the rule itself)
    monkeypatch.setattr(S, "FLOWN", ("plan", "reflect"))
    monkeypatch.setattr(S.Sim, "_owes_answer", lambda self, a: False)
    sim = thieving(seed)
    assert (hashed(sim), hashed(session(seed, relay=True))) == ENGINE_51[seed]
    assert "voice" not in sim.events[0].data["population"]["stakes"]["relay"]
    assert not of(sim.events, *VOICE_KINDS) and not voice_violations(sim)
    assert not any("voiced" in a for a in sim.state["agents"])


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_words_move_nothing_a_voiced_world_is_the_silent_one_plus_its_own_events(seed):
    """Point 1 of the design: the pass is made by rule and the words gate nothing. A world where passes are said aloud and the same world with a share of 0 (every pass silent) hold
    the same events but voice's own: the same talks pass the same claims to the same villagers, every other mind
    call has the same prompt and reply, and every villager ends holding the same claims. Only event ids differ,
    by the events put between. It holds because no draw is keyed by an event's number (relay-2a's Claims._claim_key)."""
    silent, voiced = thieving(seed, voice={"a_day": 0}), thieving(seed, check=True, voice=V)
    assert replay([Event(**json.loads(e.to_json())) for e in voiced.events]).state_hash() == voiced.state_hash()
    a = [e for e in silent.events if e.kind not in VOICE_KINDS + ("checkpoint",)]
    b = [e for e in voiced.events if e.kind not in VOICE_KINDS + ("checkpoint",)]
    assert len(a) == len(b)
    was = {y.id: x.id for x, y in zip(a, b)}  # a voiced world's event id, in the silent world
    passes = 0
    for x, y in zip(a, b):
        assert (x.kind, x.tick, x.actor, x.origin, x.mind) == (y.kind, y.tick, y.actor, y.origin, y.mind)
        assert x.parents == [was[p] for p in y.parents]
        if x.kind == "talk" and "claims" in x.data:
            passes += len(x.data["claims"])
            assert x.data == {**y.data, "claims": [[w, was[c]] for w, c in y.data["claims"]]}
        elif x.kind not in ("genesis", "end"):  # those two hold the stake and the state's hash
            assert x.data == y.data
    for g, h in zip(silent.state["agents"], voiced.state["agents"]):
        assert [{**c, "id": None, "origin": None} for c in g.get("claims", [])] == \
            [{**c, "id": None, "origin": None} for c in h.get("claims", [])]
        assert [c["id"] for c in g.get("claims", [])] == [was[c["id"]] for c in h.get("claims", [])]
    ev = voiced.events
    quietly, aloud, back = (len(of(silent.events, "unvoiced")), len(of(ev, "mind_pass")), len(of(ev, "mind_heard")))
    assert passes == quietly and aloud and back and not of(silent.events, "mind_pass", "mind_heard", "voiced")
    assert {e.data["why"] for e in of(silent.events, "unvoiced")} <= {"share", "asleep", "sick"}
    assert passes == aloud + len([e for e in of(ev, "unvoiced") if e.data["turn"] == "pass" and e.data["why"] != "no words"])
    assert not of(ev, "tell") and not any("relays" in g for g in voiced.state["agents"])


@pytest.mark.parametrize("seed", [1, 2])
def test_a_village_whose_listeners_promise_to_act_is_the_stubs_village_but_for_their_words(seed):
    """Words only (Steering 2026-12-03 11:26Z): where every listener answers that it will tell the others and go and
    find someone, and its reply names an act besides, the world is event for event the one where each said the
    stub's line. Only the answers' own words differ."""
    plain, keen = thieving(seed, n=60, voice=V), thieving(seed, n=60, mind=Promises(), check=True, voice=V)
    assert len(plain.events) == len(keen.events)
    answers = 0
    for x, y in zip(plain.events, keen.events):
        if x.kind == "mind_heard":
            assert json.loads(y.mind["raw_output"])["do"] == "tell" and (x.data, x.parents) == (y.data, y.parents)
        elif x.kind == "voiced" and x.data["turn"] == "heard":
            answers += 1
            assert y.data == {**x.data, "says": KEEN} and set(y.data) - {"apart"} == {"to", "says", "claim", "turn"}
        else:
            assert x.to_json() == y.to_json()
    assert answers and not of(keen.events, "tell", "told", "lapsed", "found")
    assert not any("relays" in g or "sought" in g for g in keen.state["agents"])
    assert replay([Event(**json.loads(e.to_json())) for e in keen.events]).state_hash() == keen.state_hash()


# ------------------------------------------------------------------ the line, and the answer
def test_a_pass_is_said_aloud_at_the_next_commit_and_the_listener_answers_at_the_one_after():
    sim, a, t, x, mind, talk = scene()
    c0, c1 = held(t)[0], held(x)[0]
    before = {o["id"]: json.dumps([o[k] for k in ("recent", "episodes", "core", "beliefs", "relationships")], sort_keys=True) for o in (t, x)}
    m, v = fly(sim)
    line = f"Have you heard? {a['name']} gave me 1 food."
    assert (m.kind, m.actor, m.origin, m.data, m.parents) == ("mind_pass", t["id"], "mind", {"kind": "pass", "attempt": 3}, [talk.id])
    assert json.loads(m.mind["raw_output"]) == {"says": line}
    assert (v.kind, v.actor, v.origin, v.parents) == ("voiced", t["id"], "rule", [m.id, talk.id, c0["id"]])
    assert v.data == {"to": x["id"], "says": line, "claim": c0["origin"], "turn": "pass"}
    assert sim.state["voice"] == [{"k": "heard", "by": x["id"], "to": t["id"], "origin": c0["origin"], "event": v.id}]
    assert t["voiced"] == {"day": 0, "n": 1} and "voicing" not in sim.state
    h, w = fly(sim)
    assert (h.kind, h.actor, h.parents) == ("mind_heard", x["id"], [v.id]) and h.data["kind"] == "heard" and h.data["attempt"] == 4
    assert (w.kind, w.actor, w.parents) == ("voiced", x["id"], [h.id, v.id, c0["id"]])
    assert w.data == {"to": t["id"], "says": "I hadn't heard that.", "claim": c0["origin"], "turn": "heard"}
    assert h.data == {"kind": "heard", "attempt": 4}
    assert json.loads(h.mind["raw_output"]) == {"you do now": "nothing", "says": "I hadn't heard that."}
    assert "voice" not in sim.state and "voiced" not in x  # the teller gets no turn back: 2 calls a voiced pass
    assert not fly(sim)
    # the words reach no memory: the pass left its note with both, in the engine's words
    assert {o["id"]: json.dumps([o[k] for k in ("recent", "episodes", "core", "beliefs", "relationships")], sort_keys=True) for o in (t, x)} == before
    assert held(t) == [c0] and held(x) == [c1] and c1["hops"] == 1  # and they move no claim
    (p,), (q,) = mind.of("pass"), mind.of("heard")
    assert (p.agent_id, p.attempt, q.agent_id, q.attempt) == (t["id"], PASS_ATTEMPT, x["id"], HEARD_ATTEMPT) == (t["id"], 3, x["id"], 4)
    assert p.view["voice"] == {"turn": "pass", "with": x["id"], "claim": c0["origin"], "what": c0["what"]}


def test_the_tellers_prompt_states_the_claim_as_the_engine_holds_it_and_asks_for_one_line():
    sim, a, t, x, mind, talk = scene()
    fly(sim)
    (p,) = mind.of("pass")
    tail = (f" You are talking with {x['name']}. You tell them this, which you know first-hand: {a['name']} gave you 1 "
            f"food." + PASS_ASK.format(who=x["name"]))
    assert p.prompt.endswith(tail) and tail == pass_tail(x["name"], f"{a['name']} gave you 1 food")
    assert "# Now (pass)" in p.prompt and memory.PASS_LINE in p.prompt and memory.PASS_LINE == 'For kind=pass: {"says":"..."}'
    assert "kind=deliberate" not in p.prompt and "kind=heard" not in p.prompt
    assert not re.search(r"#\d|\bid\b", p.prompt.split("# Now (pass)")[1])  # people by name, as an answer's prompt
    assert llm.schema_for(p) == {"type": "object", "properties": {"says": {"type": "string"}}, "required": ["says"],
                                 "additionalProperties": False}
    assert pass_tail("B", "C did it", source="D").startswith(" You are talking with B. You tell them this, which D told you: C did it.")
    assert " E asked you to pass it on to B." in pass_tail("B", "C", source="D", asker="E")
    assert {"pass", "heard"} <= set(llm.LANE_KINDS)  # behind an answer to the player, as a plan is


def test_what_a_teller_says_of_a_claim_it_was_told_names_who_told_it():
    sim, a, t, x, mind, _ = scene()
    fly(sim), fly(sim)
    z = next(o for o in others(sim, a, t, x) if not o["asleep"] and o["family"] not in (a["family"], t["family"]))
    quiet(sim, z)
    told(sim, x, z, a)
    fly(sim)
    p = mind.of("pass", x["id"])[-1]
    assert p.prompt.endswith(pass_tail(z["name"], f"{a['name']} gave {t['name']} 1 food", source=t["name"]))
    assert f"You tell them this, which {t['name']} told you: {a['name']} gave {t['name']} 1 food." in p.prompt
    assert yours(held(t)[0], a["name"]) == f"{a['name']} gave you 1 food"
    assert yours(held(x)[0], a["name"]) == f"{a['name']} gave {t['name']} 1 food"


def test_the_plain_form_of_the_listeners_prompt_quotes_the_line_whole_and_asks_for_its_words(monkeypatch):
    """The turn with claims.HEARD_STATES_NOTHING off: the plain form, {says}, which the second words read did not
    pass (35 of 216 answers promised an act). It is kept so that read's bank can be rebuilt."""
    monkeypatch.setattr(claim_rules, "HEARD_STATES_NOTHING", False)
    sim, a, t, x, mind, _ = scene()
    fly(sim)
    away(sim, x, t)  # heard-1: the line was heard in reach; x answers from somewhere else
    fly(sim)
    (q,) = mind.of("heard")
    c1 = held(x)[0]
    assert q.view["voice"] == {"turn": "heard", "with": t["id"], "claim": c1["origin"], "what": c1["what"]}
    line = f"Have you heard? {a['name']} gave me 1 food."
    fact = f" You know {a['name']}."
    tail = (f' {t["name"]} just said to you: "{line}" What you now know of it: {a["name"]} gave {t["name"]} 1 food.'
            + fact + f" You answer them now. says is what you say back to {t['name']}, aloud, in one line.")
    assert q.prompt.endswith(tail) and tail == heard_tail(t["name"], line, f"{a['name']} gave {t['name']} 1 food", fact)
    assert HEARD_ASK == " You answer them now. says is what you say back to {who}, aloud, in one line."
    kind_line = 'For kind=heard: {"says":"..."}'
    assert kind_line in q.prompt and memory.heard_line() == kind_line and "kind=deliberate" not in q.prompt
    now = q.prompt.split("# Now (heard)")[1]
    assert "# Now (heard)" in q.prompt and not re.search(r"#\d|\bid\b", now)
    assert not re.search(r"\b(do|whom|tell|seek|give_food)\b", HEARD_ASK + kind_line)  # nothing to do is offered, or named
    assert llm.schema_for(q) == {"type": "object", "properties": {"says": {"type": "string"}}, "required": ["says"],
                                 "additionalProperties": False}


def test_the_listeners_turn_states_first_that_nothing_more_is_done():
    """The form that ships (claims.HEARD_STATES_NOTHING, on; the second words read, 2026-12-03): the tail states the
    turn's true state with the facts, before the ask, and the reply opens with it, a field with one value, as an
    answer opens with a message's state (F-a). The log is the plain turn's: nobody reads the field."""
    assert claim_rules.HEARD_STATES_NOTHING is True
    sim, a, t, x, mind, _ = scene()
    (_, v) = fly(sim)
    (h, w) = fly(sim)
    (p,), (q,) = mind.of("pass"), mind.of("heard")
    assert HEARD_NOTHING == " You do nothing more about it now." and claim_rules.HEARD_STATE == ("you do now", "nothing")
    assert q.prompt.endswith(HEARD_NOTHING + HEARD_ASK.format(who=t["name"]))  # with the facts, before the ask
    assert 'For kind=heard: {"you do now":"nothing","says":"..."}' in q.prompt
    assert q.view["voice"]["state"] == ["you do now", "nothing"] and "state" not in p.view["voice"]
    assert llm.schema_for(q) == {"type": "object", "additionalProperties": False, "required": ["you do now", "says"],
                                 "properties": {"you do now": {"type": "string", "enum": ["nothing"]},
                                                "says": {"type": "string"}}}
    assert list(llm.schema_for(q)["properties"]) == ["you do now", "says"]  # the state first, then the words
    assert json.loads(h.mind["raw_output"]) == {"you do now": "nothing", "says": "I hadn't heard that."}
    assert h.data == {"kind": "heard", "attempt": 4}
    assert w.data == {"to": t["id"], "says": "I hadn't heard that.", "claim": held(x)[0]["origin"], "turn": "heard"}
    assert PASS_ASK.format(who=x["name"]) in p.prompt and HEARD_NOTHING not in p.prompt  # the teller's line is as it was


def test_a_listener_who_never_met_the_one_it_is_about_is_told_so():
    sim, a, t, x, mind, _ = scene()
    del x["relationships"][str(a["id"])]  # (a test's shortcut) it took the claim up; now it has never met them
    fly(sim)
    fly(sim)
    (q,) = mind.of("heard")
    assert f" What you now know of it: {a['name']} gave {t['name']} 1 food. You have never met {a['name']}." in q.prompt


@pytest.mark.parametrize("out,says", [
    ({"says": "  Rotaro gave\nme   food.  "}, "Rotaro gave me food."),
    ({"says": "x" * 400}, None),
    ('{"says": "He gave me food."} and then some', None),
])
def test_a_line_is_kept_as_a_spoken_answer_is(out, says):
    sim, a, t, x, mind, talk = scene(mind=Says(line=out))
    evs = fly(sim)
    if isinstance(out, str):  # not the grammar: no words
        (m, u) = evs
        assert (u.kind, u.data, u.parents) == ("unvoiced", {"to": x["id"], "turn": "pass", "why": "no words"}, [m.id])
        return
    (v,) = of(evs, "voiced")
    assert len(v.data["says"]) <= S.SAY_MAX and "\n" not in v.data["says"] and (says is None or v.data["says"] == says)


@pytest.mark.parametrize("out", [{"says": ""}, {"says": 3}, {}, "no json at all", {"line": "He gave me food."}])
def test_a_teller_with_no_words_says_nothing_and_the_listener_gets_no_turn(out):
    sim, a, t, x, mind, talk = scene(mind=Says(line=out))
    (m, u) = fly(sim)
    assert m.kind == "mind_pass" and (u.kind, u.actor, u.data, u.parents) == (
        "unvoiced", t["id"], {"to": x["id"], "turn": "pass", "why": "no words"}, [m.id])
    assert "voice" not in sim.state and not fly(sim) and not mind.of("heard")
    assert t["voiced"] == {"day": 0, "n": 1} and held(x)  # asked for all the same, and the claim passed all the same


@pytest.mark.parametrize("out", [{"says": ""}, {"says": 3}, {}, "no json at all", {"do": "tell", "whom": "Ada"}])
def test_a_listener_with_no_words_says_nothing(out):
    sim, a, t, x, mind, talk = scene(mind=Says(back=out))
    fly(sim)
    (h, u) = fly(sim)
    assert h.kind == "mind_heard" and (u.kind, u.actor, u.origin, u.data, u.parents) == (
        "unvoiced", x["id"], "rule", {"to": t["id"], "turn": "heard", "why": "no words"}, [h.id])
    assert "voice" not in sim.state and not fly(sim) and held(x)


@pytest.mark.parametrize("back", [
    {"says": "I'll tell Ada at once.", "do": "tell", "whom": "Ada"},
    {"says": "Here, have some of mine.", "do": "give_food", "whom": "nobody", "gives": "food"},
    {"says": "I'm off to find him.", "do": "seek", "whom": 4, "next": "leave", "tell": "Ada"},
    {"you do now": "everything", "says": "I'll see to it."},
])
def test_a_listeners_reply_is_read_for_its_words_and_nothing_else(back):
    """Whatever the words promise and whatever else the reply holds, the turn is a `voiced` and nothing more: no
    tell, no step, no food moved, no receipt."""
    sim, a, t, x, mind, _ = scene(mind=Says(back=back))
    fly(sim)
    was = json.dumps({k: v for k, v in x.items() if k != "voiced"}, sort_keys=True)
    (h, w) = fly(sim)
    assert w.data == {"to": t["id"], "says": back["says"], "claim": held(x)[0]["origin"], "turn": "heard"}
    assert json.dumps({k: v for k, v in x.items() if k != "voiced"}, sort_keys=True) == was
    assert "relays" not in x and x["override"] is None and not fly(sim)
    assert not [e for e in sim.events if h.id in e.parents and e.id != w.id]


# ------------------------------------------------------------------ silent passes
def test_a_teller_says_at_most_its_share_of_lines_a_day_and_keeps_the_last_for_a_theft_or_a_refusal():
    """The kind order (Steering 2026-12-03 11:03Z): of a teller's 3 lines a day, a gift, a met ask or a line someone
    said uses only the first 2, and the third is kept for a theft or a refusal. What isn't said passes all the
    same."""
    sim, a, t, x, mind, talk = scene()
    fly(sim), fly(sim)  # the day's first line: the gift, said to x
    more = [o for o in others(sim, a, t, x) if not o["asleep"] and o["family"] not in (a["family"], t["family"])][:4]
    quiet(sim, *more)
    for o in more:  # heard-1: each hears its line where it was told it, at t's place
        o.update(place=t["place"], route=None)
    told(sim, t, more[0], a)
    assert [e.kind for e in fly(sim)] == ["mind_pass", "voiced"] and t["voiced"] == {"day": 0, "n": 2}
    fly(sim)
    tk = told(sim, t, more[1], a)  # a third line for the gift: the day's last line is not a gift's
    (u,) = fly(sim)
    assert (u.kind, u.actor, u.origin, u.data, u.parents) == (
        "unvoiced", t["id"], "rule", {"to": more[1]["id"], "turn": "pass", "why": "share"}, [tk.id])
    assert t["voiced"] == {"day": 0, "n": 2} and held(more[1])  # passed all the same
    roll, sim._ask_roll = sim._ask_roll, lambda key: (key, sim.state["tick"], 999)  # t asks a for food: a's roll is no
    sim._person_act(t, "ask_food", a["id"], 0)
    sim._ask_roll = roll
    no = held(t)[-1]
    assert no["k"] == "ask_refused" and RANK[no["k"]] == 1 < RANK["gave"] == RANK["ask_met"] == RANK["said"]
    assert (sim._voice_room(no), sim._voice_room(held(t)[0])) == (3, 2) == (VOICE["a_day"], VOICE["a_day"] - 1)
    told(sim, t, more[2], a)  # the pair talks twice (each as speaker): the refusal passes first, then the gift
    evs = fly(sim)
    assert [(e.kind, e.data.get("why", e.data.get("claim"))) for e in evs if e.kind != "mind_pass"] == [
        ("unvoiced", "share"), ("voiced", no["origin"])]  # the refusal has the third line, and the gift none
    assert t["voiced"] == {"day": 0, "n": 3} and [c["k"] for c in held(more[2])] == ["ask_refused", "gave"]
    fly(sim)
    assert len(mind.of("pass", t["id"])) == 3 and len(mind.of("heard")) == 3
    told(sim, t, more[3], a)  # past the whole share a refusal passes silently too
    waits = [q for q in sim.state["voice"] if q["by"] == t["id"]]
    assert [q["origin"] for q in waits] == [no["origin"], held(t)[0]["origin"]]
    assert [sim._voice_no(t, q) for q in waits] == ["share", "share"]
    t["voiced"]["day"] = -1  # the count is the day's: on another day both are asked again
    assert [sim._voice_no(t, q) for q in waits] == [None, None]
    t["voiced"] = {"day": 0, "n": 2}  # with two lines said, only the refusal is
    assert [sim._voice_no(t, q) for q in waits] == [None, "share"]
    t["voiced"] = {"day": 0, "n": 3}


def test_the_kind_order_is_an_invariant_of_the_lines_said_aloud():
    """A line said as the day's last for a gift is caught by the checker, and one for a refusal isn't."""
    sim, a, t, x, mind, talk = scene()
    fly(sim), fly(sim)
    t["voiced"] = {"day": 0, "n": 1}
    o = next(o for o in others(sim, a, t, x) if not o["asleep"] and o["family"] not in (a["family"], t["family"]))
    quiet(sim, o)
    told(sim, t, o, a)
    fly(sim), fly(sim)  # the gift again, as the day's second line by the count and the second by the log
    assert not voice_violations(sim, 0)
    n, room = len(sim.events), sim._voice_room
    sim._voice_room = lambda c: 3  # an engine without the order would say a third line for the gift
    p = next(p for p in others(sim, a, t, x, o) if not p["asleep"] and p["family"] not in (a["family"], t["family"]))
    quiet(sim, p)
    told(sim, t, p, a)
    due = sim._voice_fly()
    for aid in sim._order(sorted(due)):
        sim._voice_land(sim.state["agents"][aid], *due[aid], S._parse(due[aid][2]))
    sim._voice_room = room
    (bad,) = voice_violations(sim, n)
    assert "line 3 of the day's 3 said aloud for a gave claim" in bad


def unwell(sim, o):
    sim.state["sick"]["ill"][str(o["id"])] = dict(next(iter(sim.state["sick"]["ill"].values()), {"since": 0}))


@pytest.mark.parametrize("turn,why", [
    ("pass", "asleep"), ("pass", "sick"), ("pass", "no claim"), ("pass", "gone"), ("pass", "in flight"),
    ("pass", "busy"), ("heard", "asleep"), ("heard", "sick"), ("heard", "no claim"), ("heard", "in flight"),
    ("heard", "busy")])
def test_a_pass_or_a_turn_that_is_not_asked_is_logged_with_its_reason(turn, why):
    """Either one asleep, sick, with a call out or with a request of its own this tick; the claim gone from the
    one who would speak of it; the listener asleep by the time the teller would speak."""
    sim, a, t, x, mind, talk = scene()
    if turn == "heard":
        (_, src) = fly(sim)
    else:
        src = talk
    who, other = (t, x) if turn == "pass" else (x, t)
    st = sim.state
    if why == "asleep":
        who["asleep"] = True
    elif why == "sick":
        st.setdefault("sick", {}).setdefault("ill", {})[str(who["id"])] = {}
    elif why == "no claim":
        del who["claims"]
    elif why == "gone":
        other["asleep"] = True
    elif why == "in flight":
        st["inflight"] = {**st.get("inflight", {}), str(who["id"]): {}}
    elif why == "busy":
        sim.pending[who["id"]] = None
    n, asked = len(sim.events), len(mind.reqs)
    due = sim._voice_fly()
    (u,) = sim.events[n:]
    assert not due and (u.kind, u.actor, u.origin, u.data, u.parents) == (
        "unvoiced", who["id"], "rule", {"to": other["id"], "turn": turn, "why": why}, [src.id])
    assert len(mind.reqs) == asked and "voice" not in st and "voicing" not in st
    assert who.get("voiced", {}).get("n", 0) == (1 if turn == "heard" and who is t else 0)  # nothing asked, nothing counted
    assert not [v for v in voice_violations(sim, n)]


def test_a_villager_has_one_voice_call_out_at_a_time():
    sim, a, t, x, mind, talk = scene(gifts=2)  # the pair talked twice in the tick, and each talk passed one claim
    first, second = sim.state["voice"]
    assert first["origin"] != second["origin"] and (first["by"], first["to"]) == (second["by"], second["to"]) == (t["id"], x["id"])
    evs = fly(sim)
    assert [e.kind for e in evs] == ["unvoiced", "mind_pass", "voiced"]
    assert evs[0].data == {"to": x["id"], "turn": "pass", "why": "in flight"} and evs[0].parents == [second["event"]]
    assert evs[1].parents == [first["event"]] and t["voiced"]["n"] == 1 and len(held(x)) == 2


# ------------------------------------------------------------------ with a player: pace-2, the body, and what it hears
def played_scene(mind=None):
    """A held world with a body, a villager `t` beside it who holds what the body said, and `x` at their place, who
    has just been told it by `t` in a talk. Returns (sim, the body, t, x, the mind, the talk)."""
    sim, me, t, mind = pair(mind=mind or Rec(), voice=V)
    say(sim, t, LONG)
    x = next(o for o in others(sim, me, t) if not o["asleep"] and o["place"] == t["place"])
    quiet(sim, t, x)
    x["override"] = {"do": "stay", "target": None, "place": x["place"], "event": 0, "left": 400}
    return sim, me, t, x, mind, told(sim, t, x, me)


def test_under_pace_2_a_voice_call_is_out_for_two_ticks_and_lands_with_the_tick_it_was_filed():
    sim, me, t, x, mind, talk = played_scene()
    assert sim._pace2()
    tick = sim.state["tick"]
    c = held(t)[0]
    n = len(sim.events)
    sim.step([])
    fl = sim.state["voicing"][str(t["id"])]
    assert fl["due"] == tick + 2 and fl["q"]["event"] == talk.id and not of(sim.events[n:], *VOICE_KINDS)
    assert t["voiced"] == {"day": tick // TICKS_PER_DAY, "n": 1}  # counted as it is asked
    (p,) = mind.of("pass")
    assert p.tick == tick and f'You tell them this, which you know first-hand: {me["name"]} said to you: "{c["quote"]}".' in p.prompt
    sim.step([])
    assert not of(sim.events[n:], *VOICE_KINDS)
    sim.step([])
    (m,), (v,) = of(sim.events[n:], "mind_pass"), of(sim.events[n:], "voiced")
    assert m.tick == tick + 2 and m.data == {"kind": "pass", "attempt": 3, "filed": tick} and m.parents == [talk.id]
    assert v.data["to"] == x["id"] and v.data["turn"] == "pass" and "voicing" not in sim.state
    for _ in range(3):
        sim.step([])
    (h,), (_, w) = of(sim.events[n:], "mind_heard"), of(sim.events[n:], "voiced")
    assert h.data["filed"] == tick + 3 and h.tick == tick + 5 and w.data["turn"] == "heard" and w.actor == x["id"]
    assert not voice_violations(sim, n) and not state_violations(sim)
    assert h.data == {"kind": "heard", "attempt": 4, "filed": tick + 3}


def test_a_world_resumed_with_a_voice_call_out_goes_on_as_the_one_that_never_stopped():
    sim, me, t, x, mind, talk = played_scene()
    sim.step([])
    assert str(t["id"]) in sim.state["voicing"]
    twin = Sim.restore(json.loads(json.dumps(sim.snapshot())), list(sim.events), StubMind())
    assert not twin._vfut  # the call itself is lost with the process, and asked again when it is due
    for s in (sim, twin):
        s.run_until(s.state["tick"] + 8)
        s.finish()
    assert [e.to_json() for e in twin.events] == [e.to_json() for e in sim.events]
    assert len(of(sim.events, "mind_pass")) == 1 and len(of(sim.events, "mind_heard")) == 1


def test_a_players_body_is_never_asked_to_speak_and_no_line_is_said_to_it():
    """Neither of the two may be a player's body (Review, #132): a body says no mind's line, and a villager's mind
    is asked for no line to say to it, as a pass or as an answer."""
    sim, me, t, x, mind, talk = played_scene()
    origin = held(t)[0]["origin"]
    for k in ("pass", "heard"):
        assert sim._voice_no(me, {"k": k, "by": me["id"], "to": x["id"], "origin": origin, "event": talk.id}) == "body"
        assert sim._voice_no(t, {"k": k, "by": t["id"], "to": me["id"], "origin": origin, "event": talk.id}) == "body"


def test_a_listener_taken_as_a_body_before_the_pass_is_filed_is_said_nothing():
    sim, me, t, x, mind, talk = played_scene()
    n = len(sim.events)
    assert sim.state["voice"][0]["to"] == x["id"]
    sim.step([{"kind": "possess", "agent": x["id"]}])  # the player moves into the listener
    for _ in range(4):
        sim.step([])
    (u,) = of(sim.events[n:], "unvoiced")
    assert (u.actor, u.data, u.parents) == (t["id"], {"to": x["id"], "turn": "pass", "why": "body"}, [talk.id])
    assert not of(sim.events[n:], "mind_pass", "mind_heard", "voiced") and not mind.of("pass") and "voiced" not in t
    assert not voice_violations(sim, n) and not state_violations(sim)


@pytest.mark.parametrize("who", ["teller", "listener"])
def test_a_body_taken_while_the_tellers_call_is_out_neither_says_the_line_nor_hears_it(who):
    """Under pace-2 a call is out for two ticks. The reply still lands (the record has the call), but the line is
    not said: the body would speak a mind's words, or be spoken to by one. No turn follows."""
    sim, me, t, x, mind, talk = played_scene()
    n = len(sim.events)
    sim.step([])
    assert str(t["id"]) in sim.state["voicing"]
    sim.step([{"kind": "possess", "agent": (t if who == "teller" else x)["id"]}])
    for _ in range(6):
        sim.step([])
    (m,), (u,) = of(sim.events[n:], "mind_pass"), of(sim.events[n:], "unvoiced")
    assert (u.actor, u.data, u.parents) == (t["id"], {"to": x["id"], "turn": "pass", "why": "body"}, [m.id])
    assert not of(sim.events[n:], "voiced", "mind_heard") and "voice" not in sim.state and "voicing" not in sim.state
    assert not voice_violations(sim, n) and not state_violations(sim)


@pytest.mark.parametrize("who", ["teller", "listener"])
def test_a_body_taken_after_the_line_gets_no_answer_and_gives_none(who):
    sim, me, t, x, mind, talk = played_scene()
    n = len(sim.events)
    for _ in range(3):
        sim.step([])
    (v,) = of(sim.events[n:], "voiced")
    assert sim.state["voice"] == [{"k": "heard", "by": x["id"], "to": t["id"], "origin": v.data["claim"], "event": v.id}]
    sim.step([{"kind": "possess", "agent": (t if who == "teller" else x)["id"]}])
    for _ in range(4):
        sim.step([])
    (u,) = of(sim.events[n:], "unvoiced")
    assert (u.actor, u.data, u.parents) == (x["id"], {"to": t["id"], "turn": "heard", "why": "body"}, [v.id])
    assert len(of(sim.events[n:], "voiced")) == 1 and not of(sim.events[n:], "mind_heard") and not mind.of("heard")
    assert not voice_violations(sim, n) and not state_violations(sim)


@pytest.mark.parametrize("who", ["teller", "listener"])
def test_a_body_taken_while_the_listeners_call_is_out_neither_answers_nor_is_answered(who):
    sim, me, t, x, mind, talk = played_scene()
    n = len(sim.events)
    for _ in range(4):
        sim.step([])
    assert str(x["id"]) in sim.state["voicing"]
    sim.step([{"kind": "possess", "agent": (t if who == "teller" else x)["id"]}])
    for _ in range(4):
        sim.step([])
    (h,), (u,) = of(sim.events[n:], "mind_heard"), of(sim.events[n:], "unvoiced")
    assert (u.actor, u.data, u.parents) == (x["id"], {"to": t["id"], "turn": "heard", "why": "body"}, [h.id])
    assert len(of(sim.events[n:], "voiced")) == 1
    assert not voice_violations(sim, n) and not state_violations(sim)


def test_the_invariant_catches_a_line_said_by_a_body_or_to_it():
    sim, me, t, x, mind, talk = played_scene()
    n = len(sim.events)
    for _ in range(6):
        sim.step([])
    assert len(of(sim.events[n:], "voiced")) == 2 and not voice_violations(sim, n)
    i = next(k for k, e in enumerate(sim.events) if e.kind == "possess")
    e = sim.events[i]
    for body in (t["id"], x["id"]):  # the same log, had the player's body been the teller, or the listener
        moved = list(sim.events)
        moved[i] = Event(e.id, e.tick, e.kind, e.origin, body, {"agent": body}, list(e.parents), e.mind)
        twin = type("W", (), {"state": sim.state, "events": moved})()
        assert sum("by a player's body, or to it" in v for v in voice_violations(twin, n)) == 2


def test_the_player_hears_what_is_said_within_its_reach_and_only_sees_it_from_further_off():
    sim, me, t, x, mind, talk = played_scene()
    for _ in range(6):
        sim.step([])
    (v, w) = [json.loads(e.to_json()) for e in of(sim.events, "voiced")]
    everyone = {a["id"] for a in sim.state["agents"]}
    for e in (v, w):
        assert inhabitant.witnessed(e, me["id"], everyone, e["tick"])
        assert not inhabitant.witnessed(e, me["id"], everyone - {e["actor"]}, e["tick"])  # out of sight: nothing
        assert not inhabitant.witnessed(e, me["id"], everyone, e["tick"] + 1)  # nor from a backlog
        seen = inhabitant.scrub(e, me["id"], sim.events, near=everyone)["data"]
        assert seen == {"to": e["data"]["to"], "says": e["data"]["says"], "turn": e["data"]["turn"]}  # the words, never the claim
        far = inhabitant.scrub(e, me["id"], sim.events, near=set())["data"]
        assert far == {"to": e["data"]["to"]}  # in sight but out of reach: that it spoke, never the words
    for e in sim.events:
        d = json.loads(e.to_json())
        if e.kind in ("mind_pass", "mind_heard", "unvoiced"):
            assert not inhabitant.witnessed(d, me["id"], everyone, e.tick)


def play(seed, days=1):
    """A day of play in a held world with the voice stake, where villagers steal and listeners promise to act."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(True, voice=V)
    sim = Sim(seed, 30, Promises(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    check = Checker(sim)
    assert not check.step([{"kind": "possess", "agent": b}])
    me, rng = ag[b], random.Random(seed)
    for i in range(days * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(me, o)]
        acts = []
        if near and i % 3 == 0:
            t = rng.choice(near)
            n = ag[rng.choice([o for o in range(30) if o not in (b, t)])]["name"]
            acts = [{"kind": "act", "action": "say", "target": t,
                     "text": rng.choice((f"Please tell {n} I said hi.", f"I saw {n} by the well today.", "Good day to you."))}]
        elif near and i % 3 == 1:
            acts = [{"kind": "act", "action": rng.choice(("ask_food", "give_food", "steal")), "target": rng.choice(near)}]
        bad = check.step(acts)
        assert not bad, bad
    sim.finish()
    return sim, me


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_with_voice_holds_every_invariant_and_replays(seed):
    sim, me = play(seed)
    ev = sim.events
    assert ev[0].data["population"]["stakes"]["relay"] == {**RELAY, "voice": VOICE}
    said = of(ev, "voiced")
    assert said and of(ev, "mind_heard") and all(e.actor != me["id"] for e in of(ev, "mind_pass", "mind_heard", "voiced"))
    assert all(m.data.get("filed") == m.tick - 2 for m in of(ev, "mind_pass", "mind_heard"))  # pace-2: out for two ticks
    assert not relay_violations(ev) and not voice_violations(sim)
    assert all(e.data["for"] is not None for e in of(ev, "tell"))  # the only tells are the ones the player asked for
    assert replay([Event(**json.loads(e.to_json())) for e in ev]).state_hash() == sim.state_hash()


def test_a_delivery_a_player_asked_for_is_said_with_who_asked():
    mind = Rec()
    sim, me, t, _ = pair(mind=mind, voice=V)
    b = next(o for o in others(sim, me, t) if o["id"] in sim._has_met(t) and not o["asleep"])
    (tell,) = of(say(sim, t, f"Please tell {b['name']} I said hi."), "tell")
    quiet(sim, t, b)
    chat(sim, t, b)
    (done,) = of(sim.events, "told")
    assert sim.state["voice"][-1] == {"k": "pass", "by": t["id"], "to": b["id"], "origin": tell.data["claim"], "event": done.id}
    for _ in range(3):
        sim.step([])
    p = mind.of("pass", t["id"])[-1]
    assert f" {me['name']} asked you to pass it on to {b['name']}." in p.prompt
    assert f"You tell them this, which you know first-hand: {me['name']} said to you: \"Please tell {b['name']} I said hi.\"." in p.prompt
    (v,) = [e for e in of(sim.events, "voiced") if e.data["turn"] == "pass"]
    assert v.parents[1] == done.id and not voice_violations(sim)


# ------------------------------------------------------------------ the stake, the flag and the label
def test_the_voice_stake_is_a_part_of_relays_and_the_flag_starts_a_new_world_only(tmp_path, monkeypatch):
    out = str(tmp_path / "w")
    r = live.LiveRunner(out, StubMind(), 6, 12, relay=True, voice=True)
    both = {**RELAY, "voice": VOICE}
    assert persist.config(out)["relay"] == both and r.sim.state["stakes"]["relay"] == both and r.sim._voice() == VOICE
    assert r.sim.events[0].data["population"]["stakes"]["relay"] == both and VOICE == {"a_day": 3}
    r.finish()
    plain = str(tmp_path / "plain")
    p = live.LiveRunner(plain, StubMind(), 6, 12, relay=True)
    assert persist.config(plain)["relay"] == RELAY and p.sim._voice() is None
    p.finish()
    with pytest.raises(ValueError, match="part of the relay stake"):
        live.LiveRunner(str(tmp_path / "v"), StubMind(), 6, 12, voice=True)

    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    with pytest.raises(SystemExit, match="goes with --relay"):
        live.main(["--out", str(tmp_path / "x"), "--no-warm-up", "--relay-voice"])
    with pytest.raises(SystemExit, match="started without --relay-voice"):
        live.main(["--out", plain, "--no-warm-up", "--relay", "--relay-voice"])
    build_1 = ["--things", "--hold", "--typed", "--consent", "private"]  # --sandbox, until relay joined it (2026-12-04)
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8", "--relay"] + build_1)
    assert serve.stakes["relay"] == RELAY  # not part of --relay
    live.main(["--out", str(tmp_path / "sv"), "--no-warm-up", "--agents", "8", "--relay", "--relay-voice"] + build_1)
    assert serve.stakes["relay"] == both
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert {k: v for k, v in serve.stakes["relay"].items() if k not in ("come", "hearsay")} == both  # since joon's
    # play kept the bet; come and hearsay joined the preset on 2026-12-08 (tested where they are built)


# ------------------------------------------------------------------ the invariants catch what they are for
def test_the_invariants_catch_a_voice_the_world_cannot_bear():
    sim, a, t, x, mind, talk = scene()
    (m, v) = fly(sim)
    (h, w) = fly(sim)
    ev = list(sim.events)
    assert not voice_violations(sim) and not relay_violations(ev)
    c = held(x)[0]
    # the state: a share past the stake's
    t["voiced"]["n"] = 4
    assert claim_violations(sim, t)
    t["voiced"]["n"] = 1
    assert not claim_violations(sim, t)
    # the queue and the flight table
    for bad in ({"k": "pass", "by": t["id"], "to": t["id"], "origin": c["origin"], "event": talk.id},
                {"k": "heard", "by": x["id"], "to": t["id"], "origin": c["origin"], "event": talk.id},
                {"k": "pass", "by": t["id"], "to": x["id"], "origin": c["origin"]}):
        sim.state["voice"] = [bad]
        assert any("voice entry" in s for s in voice_violations(sim, len(ev))), bad
    sim.state["voice"] = []
    assert any("empty" in s for s in voice_violations(sim, len(ev)))
    del sim.state["voice"]

    def world(events):
        return type("W", (), {"state": sim.state, "events": events})()

    def after(*more):
        return voice_violations(world(ev + list(more)), len(ev))

    def swapped(e, **data):  # the log with one event's data changed
        new = Event(e.id, e.tick, e.kind, e.origin, e.actor, {**e.data, **data}, list(e.parents), e.mind)
        return voice_violations(world([new if x.id == e.id else x for x in ev]), 0)

    # the log: a line said twice, an answer given twice, an unknown reason, no words on the wrong call
    n = len(ev)
    assert not after()
    assert after(Event(n, m.tick, "mind_pass", "mind", t["id"], dict(m.data), list(m.parents), m.mind))
    assert after(Event(n, h.tick, "mind_heard", "mind", x["id"], dict(h.data), list(h.parents), h.mind))
    assert after(Event(n, m.tick, "unvoiced", "rule", t["id"], {"to": x["id"], "turn": "pass", "why": "shy"}, [talk.id]))
    assert after(Event(n, m.tick, "unvoiced", "rule", t["id"], {"to": x["id"], "turn": "heard", "why": "no words"}, [m.id]))
    # words and nothing else: a line that carries an act, a line with no words, a call that offers an act, and
    # anything at all that starts on a voice call
    assert any(f"event {w.id}: voiced" in s for s in swapped(w, do="tell", whom=a["id"]))
    assert any(f"event {v.id}: voiced" in s for s in swapped(v, do="nothing"))
    assert any(f"event {w.id}: voiced" in s for s in swapped(w, says=""))
    assert any(f"event {h.id}: mind_heard" in s for s in swapped(h, offered={"seek": [t["id"]]}))
    for kind, data in (("receipt", {"action": "seek", "ok": True, "why": "started"}), ("found", {"to": t["id"], "place": "plaza"}),
                       ("tell", {"to": a["id"], "claim": c["id"], "for": None, "day": 0})):
        assert any("on a voice call" in s for s in after(Event(n, h.tick, kind, "rule", x["id"], data, [h.id]))), kind
    # and none of it in a world without the stake
    plain, a2, t2 = village()
    plain.state["voice"] = [{"k": "pass"}]
    assert any("without the voice stake" in s for s in voice_violations(plain))
    del plain.state["voice"]
    t2["voiced"] = {"day": 0, "n": 1}
    assert claim_violations(plain, t2)
