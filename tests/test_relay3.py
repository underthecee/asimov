"""relay-3 (engine 56; plan/relay-3-spec.md, Steering's ruling of 2026-12-04 00:30Z): a request a message carries
becomes an act.

A player's line asks a villager to have someone come. The answer names whom under `tell` and what is asked of them
under `asks` (R1); the engine holds that on the tell. When the message reaches its hearer the engine draws, once, on
the hearer's nature and how it stands to the asker, whether it comes (R2): a yes is a `come` event and an errand in
its free time, walked as a seek and ended by `came`, or lapsed at bedtime a day on; a no writes nothing, and a sick
hearer isn't drawn. A voiced hearer's turn states the drawn answer first (R3). A body a player holds walks no such
errand, and the one who asked is told when someone comes (R5). All of it sits behind `relay.come` (R6): a world
without it logs what engine 55 did."""
import hashlib
import json
import random
import re

import pytest

from asiimov import inhabitant, live, llm, persist
from asiimov import sim as S
from asiimov.claims import ASKS_HEAR, COME, COME_ASK, COME_STATE, COME_STATES, VOICE, asks_come, come_state
from asiimov.invariants import Checker, come_violations, relay_violations, state_violations, voice_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import IDLE_TICKS, LISTEN_TICKS, TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_voice import HEARD_ASK, HEARD_COME, HEARD_NOTHING
from test_relay import Rec, acquainted, chat, known, listener, of, pair, say, stakes, world

C = dict(COME)  # the stake's part as a new world gets it
VISIT = "<the visit>"  # for `Asks`: the value the prompt offers for a request to come, whoever the speaker is
COME_KINDS = ("come", "come_due", "came", "come_lapsed")
YES, NO = 2000, -2000  # an agreeableness that takes the draw's limit to its top, or to nothing (a test's shortcut)


class Asks(Rec):
    """The stub, whose every answer names `whom` under `tell` and `ask` under `asks`, whatever the prompt offered."""

    def __init__(self, whom, ask=VISIT):
        super().__init__()
        self.whom, self.ask = whom, ask

    def decide(self, req):
        reply = super().decide(req)
        if req.kind != "answer":
            return reply
        offer, ask = req.view.get("asks") or [], self.ask
        if ask == VISIT:
            ask = offer[-1] if len(offer) == 2 else "to come to them"
        out = {**json.loads(reply.raw_output), "tell": self.whom, "asks": ask}
        if ask is None:  # a reply without the field
            del out["asks"]
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")


def asked(agree=YES, seed=5, away=True, **over):
    """A world with the stake where the body has just asked villager `t` to have `b` come, and `t` took it on: `b`'s
    agreeableness is `agree`. Returns (sim, the body, t, b, the events of the line and its answer)."""
    sim, me = world(seed, come=C, **over)
    t = listener(sim, me)
    b = known(sim, t, me, away)
    b["traits"]["agreeableness"] = agree
    evs = say(sim, t, f"Tell {b['name']} to come find me.")
    assert [e.data.get("ask") for e in of(evs, "tell")] == [COME_ASK]
    return sim, me, t, b, evs


def run_on(sim, n, until, days=3):
    """Step under every invariant until one of `until` is logged after event `n`. Returns the events since."""
    chk = Checker(sim)
    while not of(sim.events[n:], *until) and sim.state["tick"] < days * TICKS_PER_DAY:
        bad = chk.step([])
        assert not bad, bad
    return sim.events[n:]


# ------------------------------------------------------------------ R1: the answer's field
def test_with_nobody_to_name_asks_offers_the_plain_value_alone():
    mind = Asks(None, ASKS_HEAR)
    sim, me, t, _ = pair(mind=mind, come=C)
    met = acquainted(sim, t, me, sim._relay()["open"] + 1)
    for o in met[:-1]:  # as many messages as it may carry at once
        mind.whom = o["name"]
        assert of(say(sim, t, f"Please tell {o['name']} I said hi."), "tell")
    mind.whom = "nobody"
    say(sim, t, f"Tell {met[-1]['name']} to come find me.")
    req = mind.of("answer", t["id"])[-1]
    assert req.view["tell"] == ["nobody"] and req.view["asks"] == [ASKS_HEAR]
    assert "asks" not in llm.schema_for(req)["properties"] and '"asks"' not in req.prompt
    words = {"says": "I can't carry more.", "tell": "nobody", "next": "carry_on"}
    mind = Canned([("answer", json.dumps(words))])  # with one value offered, nothing is read from the line
    assert json.loads(mind.decide(req).raw_output)["asks"] == ASKS_HEAR and len(mind.asked) == 1
    mind_ev = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert mind_ev.data["asks"] == [ASKS_HEAR]


def test_without_the_stake_an_answer_has_no_asks_and_a_reply_that_names_one_holds_none():
    mind = Asks(None)
    sim, me, t, _ = pair(mind=mind)
    b = known(sim, t, me)
    mind.whom = b["name"]
    evs = say(sim, t, f"Tell {b['name']} to come find me.")
    req = mind.of("answer", t["id"])[-1]
    assert "asks" not in req.view and "asks" not in llm.schema_for(req)["properties"] and " asks is " not in req.prompt
    (tell,) = of(evs, "tell")
    assert "ask" not in tell.data and "ask" not in t["relays"][0]
    n = len(sim.events)
    chat(sim, t, b)
    assert of(sim.events[n:], "told") and not of(sim.events[n:], *COME_KINDS) and "comes" not in b


# ------------------------------------------------------------------ the request read from the line, apart
def test_the_villagers_answer_is_the_one_a_relay_world_asks_without_the_stake():
    """The villager's prompt and grammar hold nothing of `asks`: they are a relay world's own."""
    reqs, sim_of = {}, {}
    for name, over in (("line", {"come": C}), ("none", {})):
        sim, me, t, mind = pair(**over)
        b = known(sim, t, me)
        say(sim, t, f"Tell {b['name']} to come find me.")
        reqs[name], sim_of[name] = (mind.of("answer", t["id"])[-1], me, t, b), sim
    req, me, t, b = reqs["line"]
    assert req.prompt == reqs["none"][0].prompt and llm.schema_for(req) == llm.schema_for(reqs["none"][0])
    assert " asks is " not in req.prompt and '"asks"' not in req.prompt
    assert req.view["asks"] == [ASKS_HEAR, asks_come(me["name"])]  # what the reply may still hold, for the engine
    assert req.view["asks_line"] == {"who": me["name"], "to": t["name"], "line": f"Tell {b['name']} to come find me."}
    mind_ev = next(e for e in reversed(sim_of["line"].events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert mind_ev.data["asks"] == req.view["asks"]


def test_the_engine_holds_what_the_mind_put_into_the_reply():
    mind = Asks(None)
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    mind.whom = b["name"]
    (tell,) = of(say(sim, t, f"Tell {b['name']} to come find me."), "tell")
    assert tell.data.get("ask") == COME_ASK and t["relays"][0].get("ask") == COME_ASK
    assert not come_violations(sim.events, 0)


class Canned(llm.LLMMind):
    """An LLM mind whose server is a list of canned replies: (kind, raw output), asked in order."""

    def __init__(self, replies):
        super().__init__("http://nowhere", "canned")
        self.replies, self.asked = list(replies), []

    def _ask(self, req):
        self.asked.append(req)
        kind, raw = self.replies.pop(0)
        assert kind == req.kind, (kind, req.kind)
        if isinstance(raw, Exception):
            raise raw
        return MindReply(raw, "canned", {"temperature": 0.7}, "stop")


def line_request(asks=None):
    sim, me, t, mind = pair(come=C)
    b = known(sim, t, me)
    say(sim, t, f"Tell {b['name']} to come find me.")
    return mind.of("answer", t["id"])[-1], me, t, b


def test_the_reading_is_asked_only_where_a_tell_is_taken_and_goes_in_after_tell():
    req, me, t, b = line_request()
    words = {"says": "I'll tell them.", "tell": b["name"], "next": "carry_on"}
    mind = Canned([("answer", json.dumps(words)), ("asks", '{"come":"yes"}')])
    reply = mind.decide(req)
    assert list(json.loads(reply.raw_output).items()) == [("says", "I'll tell them."), ("tell", b["name"]),
                                                         ("asks", asks_come(me["name"])), ("next", "carry_on")]
    read = mind.asked[1]
    assert read.kind == "asks" and read.prompt == llm.asks_prompt(me["name"], t["name"], f"Tell {b['name']} to come find me.", b["name"])
    assert t["soul"] not in read.prompt and "# " not in read.prompt  # nothing of the villager: no soul, no sections
    assert llm.schema_for(read) == {"type": "object", "properties": {"come": {"type": "string", "enum": ["no", "yes"]}},
                                    "required": ["come"], "additionalProperties": False}
    assert reply.sampling["asks"]["model"] == "canned"
    # a no, and a reply that names nobody (no second call at all)
    mind = Canned([("answer", json.dumps(words)), ("asks", '{"come":"no"}')])
    assert json.loads(mind.decide(req).raw_output)["asks"] == ASKS_HEAR
    mind = Canned([("answer", json.dumps({**words, "tell": "nobody"}))])
    reply = mind.decide(req)
    assert json.loads(reply.raw_output)["asks"] == ASKS_HEAR and len(mind.asked) == 1 and "asks" not in reply.sampling


def test_the_reading_and_the_no_are_the_words_the_words_reads_passed():
    """research/relay3/words-registration-2.md, arm A2 (72 of 72 visits read, 0 of 120 other lines): the question,
    byte for byte. words-registration-3.md, H3 (0 of 72 answers against the no): the state's value and the tail.
    A change here is a new wording, and a new read."""
    assert llm.asks_prompt("Rine Rolen", "Kane Midemi", "Tell Anri Isneor to come find me.", "Anri Isneor") == (
        'Reply with JSON only: {"come":"no|yes"}\n\nRine Rolen said to Kane Midemi: "Tell Anri Isneor to come find me."'
        "\n\nDoes this line ask for Anri Isneor to come to Rine Rolen? A visit request is any wish of Rine Rolen's that"
        " Anri Isneor come to Rine Rolen, find or visit Rine Rolen, stop by or drop by, be sent Rine Rolen's way, or come"
        " and see Rine Rolen, now or later, whether said as an order, a question or a wish, and whether or not Kane"
        " Midemi is asked to pass it on. That is yes. News, feelings, thanks or greetings for Anri Isneor, with no wish"
        " that Anri Isneor come, is no. Asking Anri Isneor for something else, or Rine Rolen going to Anri Isneor, is no.")
    assert COME_STATES == {"yes": "yes, when you have time of your own", "no": "no: I am not going to {asker}, now or later"}
    assert come_state("no", "Rine Rolen") == "no: I am not going to Rine Rolen, now or later"
    assert come_state("yes", "Rine Rolen") == "yes, when you have time of your own"
    assert HEARD_COME["no"] == " {asker} asks you to come to them. You will not go, now or later."


@pytest.mark.parametrize("read", ['{"come":"maybe"}', "not json", "[]", RuntimeError("LLM server unreachable")])
def test_a_reading_that_fails_is_the_plain_value(read):
    req, me, t, b = line_request()
    words = {"says": "I'll tell them.", "tell": b["name"], "asks": asks_come(me["name"]), "next": "carry_on"}
    mind = Canned([("answer", json.dumps(words)), ("asks", read)])  # a field of the persona's own is never kept
    reply = mind.decide(req)
    assert json.loads(reply.raw_output)["asks"] == ASKS_HEAR
    assert ("error" in reply.sampling["asks"]) == (isinstance(read, Exception) or read == "not json")  # said why


def test_words_that_are_no_json_object_go_back_as_they_came_and_no_reading_is_asked():
    req, *_ = line_request()
    mind = Canned([("answer", "I will tell them.")])
    assert mind.decide(req).raw_output == "I will tell them." and len(mind.asked) == 1


class Reader(llm.LLMMind):
    """An LLM mind whose answers are the stub's, naming `whom` under `tell`, and whose reading of a line is perfect:
    yes where the line it is shown says "come". `read` keeps the lines it was shown."""

    def __init__(self):
        super().__init__("http://nowhere", "reader")
        self.stub, self.whom, self.read = StubMind(), "nobody", []

    def _ask(self, req):
        if req.kind == "asks":
            said = re.search(r' said to [^:\n]+: "(.*)"\n', req.prompt).group(1)  # the line, as asks_prompt quotes it
            self.read.append(said)
            return MindReply(json.dumps({"come": "yes" if "come" in said else "no"}), "reader", {}, "stop")
        r = self.stub.decide(req)
        if req.kind != "answer":
            return r
        return MindReply(json.dumps({**json.loads(r.raw_output), "tell": self.whom}), "reader", {}, "stop")


@pytest.mark.parametrize("first, second, held", [
    ("Tell {b} to come find me.", "Will you?", COME_ASK),           # the request sits on the line the tell holds
    ("Tell {b} I said hello.", "And ask them to come find me.", None),  # the come is in a line the tell doesn't hold
])
def test_the_request_is_read_from_the_line_the_tell_holds(first, second, held):
    """Review of #138 at c20b5d2 (Steering 2026-12-04 04:33Z): "tell B to come find me", then "will you?". The tell
    holds the first line (relay-1, _tell_claim), so the reading reads that line, not the question; and a come said
    in a later line that doesn't name B is no request of the message that carries the first."""
    mind = Reader()
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    one = first.format(b=b["name"])
    say(sim, t, one)  # the villager names nobody this time
    mind.whom = b["name"]
    evs = say(sim, t, second)
    (tell,) = of(evs, "tell")
    claim = next(c for c in t["claims"] if c["id"] == tell.data["claim"])
    assert claim["quote"] == one and mind.read == [one]
    assert tell.data.get("ask") == held and t["relays"][0].get("ask") == held
    ans = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert ans.data["asks_of"] == {str(b["id"]): claim["origin"]}  # the request's event says which line was read
    assert not come_violations(sim.events, 0)  # (pair's log doesn't replay: its two are kept in place by hand)


def test_the_two_line_request_replays():
    """The same two lines in a world nobody keeps in place: the request's event records the line read, and the log
    replays to the same state."""
    mind = Reader()
    sim, me = world(5, come=C, mind=mind)
    t = listener(sim, me)
    b = known(sim, t, me)
    say(sim, t, f"Tell {b['name']} to come find me.")
    mind.whom = b["name"]
    (tell,) = of(say(sim, t, "Will you?"), "tell")
    assert tell.data.get("ask") == COME_ASK and any("asks_of" in e.data for e in of(sim.events, "mind_answer"))
    for _ in range(30):
        sim.step([])
    sim.finish()
    assert replay([type(e)(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


def test_a_line_that_names_its_hearer_is_the_line_read():
    """The one line case keeps its bytes: where the answered line is the one a tell holds, nothing more is logged."""
    mind = Reader()
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    mind.whom = b["name"]
    (tell,) = of(say(sim, t, f"Tell {b['name']} to come find me."), "tell")
    assert tell.data.get("ask") == COME_ASK and mind.read == [f"Tell {b['name']} to come find me."]
    ans = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert "asks_of" not in ans.data


@pytest.mark.parametrize("ask, held", [(VISIT, COME_ASK), (ASKS_HEAR, None), ("come", None), ("to come to Nobody Atall", None),
                                       (None, None)])
def test_only_a_come_the_reply_names_is_held_on_the_tell(ask, held):
    mind = Asks(None, ask)
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    mind.whom = b["name"]
    (tell,) = of(say(sim, t, f"Tell {b['name']} to come find me."), "tell")
    assert tell.data.get("ask") == held and t["relays"][0].get("ask") == held
    assert ("ask" in tell.data) == (held is not None)


def test_a_come_with_nobody_named_takes_nothing_on():
    mind = Asks("nobody")
    sim, me, t, _ = pair(mind=mind, come=C)
    b = known(sim, t, me)
    evs = say(sim, t, f"Tell {b['name']} to come find me.")
    assert not of(evs, "tell") and "relays" not in t


# ------------------------------------------------------------------ R2: the draw and the errand
def test_a_yes_is_drawn_when_the_message_arrives_and_the_hearer_comes():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    ev = run_on(sim, n, ("came", "come_lapsed"))
    (tell,), (told,), (come,), (came,) = of(ev, "tell"), of(ev, "told"), of(ev, "come"), of(ev, "came")
    sd = of(ev, "said")[0]
    assert told.data["to"] == b["id"] and come.tick == told.tick and come.actor == b["id"] and come.origin == "rule"
    assert come.parents == [told.id] and come.data["to"] == me["id"] and come.data["stream"] == f"come:{sd.id}:{b['id']}"
    assert set(come.data) == {"to", "stream", "roll", "limit"} and 0 <= come.data["roll"] < come.data["limit"] == 1000
    due = of(ev, "come_due")
    assert due and all(d.actor == b["id"] and d.parents == [come.id] and set(d.data) == {"to", "near"} for d in due)
    assert came.actor == b["id"] and came.data == {"to": me["id"], "via": t["id"]} and came.parents == [due[-1].id, come.id]
    meet = [e for e in of(ev, "meet") if e.actor == b["id"] and e.data["with"] == me["id"]]
    assert meet and meet[-1].tick == came.tick and meet[-1].id < came.id  # a came warms the two as any meet does
    assert came.tick - told.tick < TICKS_PER_DAY and not of(ev, "come_lapsed")
    assert [c.get("end") for c in b.get("comes", [])] in ([], ["came"])
    assert any(x.endswith(f"went and found {me['name']}, as they asked") for x in b["recent"])


def test_a_no_writes_nothing():
    sim, me, t, b, evs = asked(NO)
    n = len(sim.events) - len(evs)
    ev = run_on(sim, n, ("told", "lapsed"))
    assert of(ev, "told") and not of(ev, *COME_KINDS) and "comes" not in b
    for _ in range(TICKS_PER_DAY):
        sim.step([])
    assert not of(sim.events[n:], *COME_KINDS) and "comes" not in b
    assert not come_violations(sim.events, n)


def test_the_draw_reads_the_hearers_nature_and_how_it_stands_to_the_asker():
    sim, me, t, b, _ = asked(400)
    rel = sim._rel(b, me["id"])
    for agree, aff, want in ((400, 0, 450), (400, 200, 500), (0, 0, 250), (1000, 400, 850), (-2000, 0, 0), (4000, 0, 1000)):
        b["traits"]["agreeableness"], rel["affinity"] = agree, aff
        assert sim._come_limit(b, me) == want


def test_a_sick_hearer_is_not_drawn_and_told_again_once_well_it_is():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    sim.state.setdefault("sick", {}).setdefault("ill", {})[str(b["id"])] = {}
    r = dict(t["relays"][0])
    assert sim._come_draw(b, r, evs[-1].id) is None and "comes" not in b and not of(sim.events[n:], "come")
    del sim.state["sick"]["ill"][str(b["id"])]
    assert sim._come_draw(b, r, evs[-1].id) == "yes" and len(b["comes"]) == 1
    # once for a line and a hearer: told again, it answers as it drew (relay-3b, C) and nothing new is written
    assert sim._come_draw(b, r, evs[-1].id) == "yes" and len(b["comes"]) == 1


def test_a_yes_that_never_sets_off_lapses_at_bedtime_a_day_on():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    ev = run_on(sim, n, ("come",))
    (come,) = of(ev, "come")
    assert any(x.endswith(f"mean to go and find {me['name']}, who asked for me") for x in b["recent"])
    while not of(sim.events[n:], "come_lapsed", "came") and sim.state["tick"] < 4 * TICKS_PER_DAY:
        if (b["override"] or {}).get("come") is not None:  # a test's shortcut: an errand that set off is called off,
            b["override"] = None
        for c in b["comes"]:  # and each day's one try is spent already, so none sets off again
            c["tried"] = sim.state["tick"] // TICKS_PER_DAY
        sim.step([])
    (lapsed,) = of(sim.events[n:], "come_lapsed")
    assert not of(sim.events[n:], "came") and lapsed.actor == b["id"] and lapsed.data == {"to": me["id"]}
    assert lapsed.parents == [come.id] and lapsed.tick - come.tick >= TICKS_PER_DAY
    assert [c.get("end") for c in b.get("comes", [])] in ([], ["lapsed"])
    assert not come_violations(sim.events, n)


# ------------------------------------------------------------------ R5: bodies, and what the asker is told
def test_a_body_a_player_holds_walks_no_errand_of_its_own_yes():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    run_on(sim, n, ("come",))
    sim.step([{"kind": "release"}])
    sim.step([{"kind": "possess", "agent": b["id"]}])
    start = len(sim.events)
    for _ in range(12):
        sim.step([])
        b["override"] = None if (b["override"] or {}).get("do") == "seek" else b["override"]
    assert not of(sim.events[start:], "come_due", "came")
    assert not come_violations(sim.events, n)


def midway(hold, waits=True):
    """A body the player takes while its errand is under way (Review at #138). Returns (sim, the first event of the
    request, the tick of the possess, the events since it up to the `came`)."""
    sim, me, t, b, evs = asked(YES)
    if not hold:
        sim.state["stakes"].pop("hold", None)
    if not waits:
        sim._come_waits = lambda a, holder: False
    n = len(sim.events) - len(evs)
    run_on(sim, n, ("come_due",))
    assert b["override"]["come"] is not None
    sim.step([{"kind": "release"}])
    sim.step([{"kind": "possess", "agent": b["id"]}])
    p = len(sim.events)
    took = of(sim.events, "possess")[-1]
    for _ in range(40):
        if of(sim.events[p:], "came"):
            break
        sim.step([])
    return sim, n, took.tick, sim.events[p:]


@pytest.mark.parametrize("hold", [True, False])
def test_a_body_taken_on_its_way_arrives_by_no_rule_within_the_hour(hold):
    sim, n, took, ev = midway(hold)
    (came,) = of(ev, "came")  # the body's own day goes on once the player has been still for the hour
    assert came.tick - took >= IDLE_TICKS
    assert not [e for e in ev if e.kind == "meet" and e.tick - took < IDLE_TICKS]
    assert not come_violations(sim.events, n)


def test_the_log_check_names_a_came_by_a_body_its_player_just_took():
    sim, n, took, ev = midway(False, waits=False)  # a world without the hold, as the engine was before the gate
    (came,) = of(ev, "came")
    assert came.tick - took < IDLE_TICKS
    assert come_violations(sim.events, n) == [f"event {came.id}: an errand walked by a player's body"]


def test_the_one_who_comes_stays_a_while_beside_the_body_and_the_asker_is_told():
    sim, me, t, b, evs = asked(YES)
    n = len(sim.events) - len(evs)
    ev = run_on(sim, n, ("came",))
    (came,) = of(ev, "came")
    assert b["override"] is not None and b["override"]["do"] == "stay" and b["override"]["event"] == came.id
    assert b["override"]["left"] == LISTEN_TICKS and b["override"].get("talk") is True
    e = {"id": came.id, "tick": came.tick, "origin": came.origin, "actor": came.actor, "kind": came.kind,
         "data": came.data, "parents": came.parents}
    assert inhabitant.witnessed(e, me["id"], set(), came.tick + 50)       # named: told wherever it stands, and later
    assert not inhabitant.witnessed(e, t["id"], {b["id"]}, came.tick)     # what others see of it is the meet
    come = of(ev, "come")[0]
    c = {"id": come.id, "tick": come.tick, "origin": come.origin, "actor": come.actor, "kind": come.kind,
         "data": come.data, "parents": come.parents}
    assert not inhabitant.witnessed(c, me["id"], {b["id"]}, come.tick)    # the yes is the comer's own until it comes
    assert inhabitant.SEEN_NAMING["came"] == ("to", "via")  # relay-3b (D): and through whom they asked


def stay(place, *who):
    """heard-1: the two stay where they talked until the line and its answer have landed (a voice line that lands
    out of reach is `apart`, and gets no answer turn)."""
    for o in who:
        o.update(place=place, route=None)
        o["override"] = {"do": "stay", "target": None, "place": place, "event": 0, "left": 400}


# ------------------------------------------------------------------ R3: the hearer states the drawn answer first
@pytest.mark.parametrize("agree, state", [(YES, "yes"), (NO, "no")])
def test_a_voiced_hearer_is_told_what_was_drawn_and_states_it_first(agree, state):
    mind = Asks(None)
    sim, me = world(come=C, voice=dict(VOICE), mind=mind)
    t = listener(sim, me)
    b = known(sim, t, me, away=False)
    b["traits"]["agreeableness"] = agree
    mind.whom = b["name"]
    n = len(sim.events)
    say(sim, t, f"Tell {b['name']} to come find me.")
    mind.whom = "nobody"
    for o in (t, b):
        o["cooldown_until"] = o["sleep_tick"] = sim.state["tick"] + 400
    chat(sim, t, b, place=t["place"])
    stay(t["place"], t, b)
    assert of(sim.events[n:], "told") and len(of(sim.events[n:], "come")) == int(state == "yes")
    assert sim.state["voice"][-1].get("ask") == COME_ASK
    assert sim._come_held(b, me["id"]) == state
    for _ in range(8):
        sim.step([])
        if mind.of("heard", b["id"]):
            break
    req = mind.of("heard", b["id"])[-1]
    value = come_state(state, me["name"])
    assert req.view["voice"]["state"] == [COME_STATE, value]
    schema = llm.schema_for(req)
    assert list(schema["properties"]) == [COME_STATE, "says"]
    assert schema["properties"][COME_STATE] == {"type": "string", "enum": [value]}
    head, now = req.prompt.split("\n\n", 1)[0], req.prompt.rpartition("# Now (heard)\n")[2]
    assert f'For kind=heard: {{"{COME_STATE}":"{value}","says":"..."}}' in head
    assert now.endswith(HEARD_COME[state].format(asker=me["name"]) + HEARD_ASK.format(who=t["name"]))
    assert HEARD_NOTHING not in now and now.count(" asks you to come to them.") == 1
    if state == "no":  # the no is final, in the field (the hearer's own voice, naming the asker) and in the tail
        assert value == f"no: I am not going to {me['name']}, now or later" and now.count(" You will not go, now or later.") == 1
    bad = state_violations(sim) + voice_violations(sim, n) + relay_violations(sim.events, n) + come_violations(sim.events, n)
    assert not bad, bad


def test_a_turn_reads_what_holds_at_its_own_tick():
    """come-held-at-turn (Steering 2026-12-08 02:28Z): the hearer's turn is said ticks after the `told` it answers.
    A draw that no longer holds by then (here a no that ended at a bedtime; on check 1's world, a G2 promise to come
    kept in between) states nothing: the turn reads _come_held at its own tick, not the value queued at the told."""
    mind = Asks(None)
    sim, me = world(come=C, voice=dict(VOICE), mind=mind)
    t = listener(sim, me)
    b = known(sim, t, me, away=False)
    b["traits"]["agreeableness"] = NO
    mind.whom = b["name"]
    n = len(sim.events)
    say(sim, t, f"Tell {b['name']} to come find me.")
    mind.whom = "nobody"
    for o in (t, b):
        o["cooldown_until"] = o["sleep_tick"] = sim.state["tick"] + 400
    chat(sim, t, b, place=t["place"])
    stay(t["place"], t, b)
    assert sim.state["voice"][-1].get("ask") == COME_ASK
    assert sim._come_held(b, me["id"]) == "no"
    sim._come_lapse(b)  # the draw ends before the turn is said
    assert sim._come_held(b, me["id"]) is None
    for _ in range(8):
        sim.step([])
        if mind.of("heard", b["id"]):
            break
    req = mind.of("heard", b["id"])[-1]
    assert req.view["voice"]["state"] == ["you do now", "nothing"] and HEARD_NOTHING in req.prompt
    assert " asks you to come to them." not in req.prompt and COME_STATE not in llm.schema_for(req)["properties"]
    bad = state_violations(sim) + voice_violations(sim, n) + relay_violations(sim.events, n) + come_violations(sim.events, n)
    assert not bad, bad


def test_a_turn_without_a_request_is_the_turn_it_was():
    mind = Asks(None, ASKS_HEAR)
    sim, me = world(come=C, voice=dict(VOICE), mind=mind)
    t = listener(sim, me)
    b = known(sim, t, me, away=False)
    mind.whom = b["name"]
    say(sim, t, f"Please tell {b['name']} I said hi.")
    mind.whom = "nobody"
    for o in (t, b):
        o["cooldown_until"] = o["sleep_tick"] = sim.state["tick"] + 400
    chat(sim, t, b, place=t["place"])
    stay(t["place"], t, b)
    assert "ask" not in sim.state["voice"][-1]
    for _ in range(8):
        sim.step([])
        if mind.of("heard", b["id"]):
            break
    req = mind.of("heard", b["id"])[-1]
    assert req.view["voice"]["state"] == ["you do now", "nothing"] and HEARD_NOTHING in req.prompt
    assert " asks you to come to them." not in req.prompt


# ------------------------------------------------------------------ R6: the stake, the bars, the launcher
def played(seed, come, check=False):
    """A day and a half of play in a sandbox world with relay and its voice: lines that ask for someone to come,
    lines that ask for a message, plain lines, asks and gifts."""
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(True, voice=dict(VOICE), **({"come": C} if come else {}))
    sim = Sim(seed, 30, StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    me, rng = ag[b], random.Random(seed)
    step = Checker(sim).step if check else (lambda acts: sim.step(acts) or [])
    for i in range(TICKS_PER_DAY + TICKS_PER_DAY // 2):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(me, o)]
        acts = []
        if near and i % 3 == 0:
            t = rng.choice(near)
            n = ag[rng.choice([o for o in range(30) if o not in (b, t)])]["name"]
            acts = [{"kind": "act", "action": "say", "target": t,
                     "text": rng.choice((f"Tell {n} to come find me.", f"Tell {n} to come find me.",
                                         f"Please tell {n} I said hi.", "Good day to you."))}]
        elif near and i % 3 == 1:
            acts = [{"kind": "act", "action": rng.choice(("ask_food", "give_food")), "target": rng.choice(near)}]
        bad = step(acts)
        assert not bad, bad
    sim.finish()
    return sim


def digest(sim):
    return hashlib.sha256("".join(e.to_json() + "\n" for e in sim.events).encode()).hexdigest()


ENGINE_55_PLAYED = {  # written by engine 55's own code (main ea2e11e) for played(seed, False)
    1: "c830629e88b5b5b809205ef6ea767057dea9043eabad50bdfa939cf735f19901",
    2: "bd258a351af79d779d3bb23a0741d2d5c74ee391ff0766c319ce4022f3fc5e4b",
    3: "a2383bce55849391b49675f8fd7ebcf59def9025e12a91dcb3a64fc66bf387b2",
}


@pytest.mark.usefixtures("days_from_0")  # contract-1b (57) counts days from 1; with the old count nothing else moved
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_without_the_stake_is_engine_55s(monkeypatch, seed):
    monkeypatch.setattr(S, "ENGINE_VERSION", "55")
    from asiimov import claims
    monkeypatch.setattr(claims, "ANSWER_ABOUT", False)  # answer-about (74) shows claims about named people first
    # deliberate-fly (65) lets a held player world's deliberations fly from t to t+2, which these pins predate; set
    # aside here (tests/test_deliberate_fly.py covers the rule itself)
    monkeypatch.setattr(S, "FLOWN", ("plan", "reflect"))
    monkeypatch.setattr(S.Sim, "_far", lambda self, a, o: self._apart(a, o))  # but for heard-1's lines (test_heard1)
    sim = played(seed, False)
    assert not of(sim.events, *COME_KINDS) and not any("ask" in e.data for e in of(sim.events, "tell"))
    assert digest(sim) == ENGINE_55_PLAYED[seed]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_with_the_stake_holds_every_invariant_and_replays(seed):
    sim = played(seed, True, check=True)
    ev = sim.events
    assert of(ev, "tell") and any(e.data.get("ask") == COME_ASK for e in of(ev, "tell"))
    assert [e.to_json() for e in replay(ev).events] == [e.to_json() for e in ev]
    comes = of(ev, "come")
    assert comes and all(e.data["roll"] < e.data["limit"] for e in comes)
    assert len({e.data["stream"] for e in comes}) == len(comes)  # one draw for a line and a hearer


def test_the_stake_is_started_with_relay_and_refused_without(tmp_path, monkeypatch):
    run = persist.start(str(tmp_path / "a"), 6, 12, StubMind(), relay=True, come=True)
    assert run.sim.state["stakes"]["relay"]["come"] == C and "voice" not in run.sim.state["stakes"]["relay"]
    with pytest.raises(ValueError, match="come is a part of the relay stake"):
        persist.start(str(tmp_path / "b"), 6, 12, StubMind(), come=True)
    r = live.LiveRunner(str(tmp_path / "c"), StubMind(), 6, 12, relay=True, voice=True, come=True)
    assert r.sim.state["stakes"]["relay"]["come"] == C and r.sim._come() == C
    assert live.LiveRunner(str(tmp_path / "d"), StubMind(), 6, 12, relay=True).sim._come() is None


def test_the_launchers_flag_goes_with_relay_and_only_to_a_new_world(tmp_path, monkeypatch, capsys):
    async def serve(runner, *a, **k):
        serve.stakes = runner.sim.state.get("stakes", {})

    monkeypatch.setattr(live, "serve", serve)
    with pytest.raises(SystemExit, match="--relay-come goes with --relay"):
        live.main(["--out", str(tmp_path / "x"), "--no-warm-up", "--relay-come"])
    plain = str(tmp_path / "plain")
    live.LiveRunner(plain, StubMind(), 6, 12, relay=True)
    with pytest.raises(SystemExit, match="started without --relay-come"):
        live.main(["--out", plain, "--no-warm-up", "--relay", "--relay-come"])
    live.main(["--out", str(tmp_path / "n"), "--no-warm-up", "--agents", "8", "--sandbox", "--relay-come"])
    assert serve.stakes["relay"]["come"] == C and "relay with voice and come" in capsys.readouterr().err
    live.main(["--out", str(tmp_path / "s"), "--no-warm-up", "--agents", "8", "--relay", "--relay-voice"])
    assert "come" not in serve.stakes["relay"]  # only its flag or the preset sets it
    live.main(["--out", str(tmp_path / "sb"), "--no-warm-up", "--agents", "8", "--sandbox"])
    assert serve.stakes["relay"]["come"] == C  # part of the preset since 2026-12-08


def private_visit(answer, workers=1):
    """Same three people, line and delivery from ordinary genesis. Only the hearer's private answer changes."""
    from asiimov.sim_living import living_stake

    class Visitor(Asks):
        def decide(self, req):
            reply = super().decide(req)
            if req.kind == "decide" and req.view["decide"]["move"] == COME_ASK:
                assert "come find me" not in req.prompt and "is here with you" not in req.prompt
                return MindReply(answer, self.model, {"temperature": 0}, "stop")
            return reply

    pop = generate_population(5, 40)
    pop["stakes"] = {**stakes(come=C, voice=dict(VOICE)), "living": living_stake(pop, 5, 0, "wants")}
    sim = Sim(5, 40, Visitor("Neis Rosa"), genesis=pop, workers=workers)
    sim.run_until(72)
    sim.step([{"kind": "possess", "agent": 0}])
    sim.step([{"kind": "act", "action": "say", "text": "Tell Neis Rosa to come find me.", "target": 1}])
    check = Checker(sim)
    while sim.state["tick"] < 93:
        assert not check.step([])
    return sim


def finished_visit(answer, workers=1):
    sim = private_visit(answer, workers)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
    return sim


@pytest.mark.parametrize("answer,held", [('{"answer":"yes"}', "yes"), ('{"answer":"no"}', "no"), ("{}", None)])
def test_private_visit_requires_the_recipient_to_choose(answer, held):
    sim = finished_visit(answer)
    told, = of(sim.events, "told")
    decision, = [e for e in of(sim.events, "mind_decide") if e.data["move"] == COME_ASK]
    assert decision.parents == [told.id] and decision.actor == told.data["to"] == 2
    assert decision.mind["raw_output"] == answer
    if held != "yes":
        assert sim._come_held(sim.state["agents"][2], 0) == held
        assert not of(sim.events, *COME_KINDS)
        return
    come, = of(sim.events, "come")
    came, = of(sim.events, "came")
    assert come.parents == [told.id, decision.id] and "roll" not in come.data
    assert came.parents[-1] == come.id and came.data == {"to": 0, "via": 1}
    assert sim.events == finished_visit(answer, workers=4).events
    decision.mind["raw_output"] = '{"answer":"no"}'
    assert come_violations(sim.events)


def test_private_visit_remembers_the_encounter_after_a_night_and_restart():
    sim = private_visit('{"answer":"yes"}')
    assert of(sim.events, "came")
    before = sim.snapshot()
    for action, fact in (("give_coin", "gave you a gift"), ("steal", "robbed you")):
        branch = Sim.restore(before, sim.events, sim.mind)
        branch.step([{"kind": "act", "action": action, "target": 2}])
        branch.run_until(TICKS_PER_DAY)
        mind = Asks("Neis Rosa")
        branch = Sim.restore(json.loads(json.dumps(branch.snapshot())), branch.events, mind)
        branch.run_until(195)
        branch.step([{"kind": "act", "action": "say", "text": "Tell Neis Rosa to come find me.", "target": 8}])
        branch.run_until(240)
        req, = [r for r in mind.of("decide", 2) if r.view["decide"]["move"] == COME_ASK]
        assert f"Rotaro Vovo {fact} (yesterday)" in req.prompt
        branch.finish()
        assert replay(branch.events).state_hash() == branch.state_hash()
