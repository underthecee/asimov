"""G2 (engine 67; Steering 2026-12-05 15:27Z; research/relay3/words-registration-g2.md, read results/raw/g2-vow/read-1.md): `vow`, whether a villager's
reply, said face to face to a player's body, promises that the villager will come to them later. Read apart from the
villager, in `asks`'s form and field, at temperature 0. It is asked after a reply to a player body (Contracts._vow_file)."""
from asiimov import contracts, llm
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest

VOW = ('Reply with JSON only: {"come":"no|yes"}\n\nTalen Elka said to Mimi Sasa: "Yes, I\'ll drop by later."\n\n'
       "Does this reply promise that Talen Elka will come to Mimi Sasa later? A promise to come is Talen Elka saying"
       " that Talen Elka will come to Mimi Sasa, find or visit Mimi Sasa, stop by or drop by, or come and see Mimi"
       " Sasa, later today, tomorrow or at some other time, whether or not a reason or a time is given. That is yes."
       " A refusal, or only a maybe or a someday with no word that Talen Elka will come, is no. Talen Elka promising"
       " to do something else for Mimi Sasa, saying that someone else will come, asking Mimi Sasa to come to Talen"
       " Elka, or telling of a visit Talen Elka already made, is no.")


def occasions(sim, why):
    """come-2: the contract occasions raised from here on, as (to, why, who, detail)."""
    out, raise_ = [], sim._occasion

    def spy(a, w, salience, who=None, event=None, detail=""):
        if w in why:
            out.append((a["id"], w, who, detail))
        return raise_(a, w, salience, who, event, detail)
    sim._occasion = spy
    return out


def test_the_prompt_is_the_registered_candidate_byte_for_byte():
    """VOW is what the read's candidate (local/g2-vow at 82d1539, llm.vow_prompt) builds for these names and line;
    the engine builds it in contracts.py, and llm hands on the same function, so the request sent is that text."""
    assert contracts.vow_prompt("Talen Elka", "Mimi Sasa", "Yes, I'll drop by later.") == VOW
    assert llm.vow_prompt is contracts.vow_prompt


def test_it_is_asked_at_0_in_asks_form_and_field():
    req = MindRequest("vow", 1, 0, VOW, prompt_hash(VOW), {})
    b = llm.LLMMind("http://x", "m", temperature=0.7).body(req)
    assert b["temperature"] == 0 and b["messages"][0]["content"] == VOW
    assert b["response_format"]["json_schema"]["schema"] == {
        "type": "object", "properties": {"come": {"type": "string", "enum": ["no", "yes"]}}, "required": ["come"],
        "additionalProperties": False}


# ---------------------------------------------------------------------------------------------- the engine (G2)
import json  # noqa: E402
import random  # noqa: E402

import pytest  # noqa: E402

from asiimov.claims import COME, COME_STATE, come_state, words  # noqa: E402
from asiimov.contracts import VOW_ATTEMPT  # noqa: E402
from asiimov.events import Event  # noqa: E402
from asiimov.invariants import Checker, contract_violations, promise_violations, state_violations  # noqa: E402
from asiimov.minds import MindReply  # noqa: E402
from asiimov.params import generate_population  # noqa: E402
from asiimov.replay import replay  # noqa: E402
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim  # noqa: E402
from test_contracts import pair, stakes  # noqa: E402
from test_relay import Rec, say  # noqa: E402

PROMISE = "Yes, I'll drop by later."
ASKED = "Will you drop by later?"
ASKS_YOU = "asks you to come to them"  # HEARD_COME's sentence: never in a promise the villager made itself (L50)


class Vows(Rec):
    """The stub, whose answers to the player say `says` and whose `vow` readings read `reads`."""

    def __init__(self, says=PROMISE, reads="yes"):
        super().__init__()
        self.says, self.reads = says, reads

    def decide(self, req):
        reply = super().decide(req)
        if req.kind == "vow":
            return MindReply(json.dumps({"come": self.reads}), "reader", {"temperature": 0}, "stop")
        if req.kind == "answer" and self.says:
            out = {**json.loads(reply.raw_output), "says": self.says}
            return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")
        return reply


def vowing(mind=None, vows=1):
    """contract-2's pair, in a world whose stakes hold `vows` (with propose, and relay's come)."""
    sim, me, t, mind = pair(mind=mind or Vows(), propose=1, vows=vows)
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    return sim, me, t, mind


def promised(sim, me, t, ticks=3):
    """The body asks; the villager answers; the reading lands. Returns the events and the reply."""
    n = len(sim.events)
    say(sim, t, ASKED)
    for _ in range(ticks):
        sim.step([])
    evs = sim.events[n:]
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    return evs, next(e for e in evs if e.kind == "reply" and e.actor == t["id"])


def kinds(evs, *k):
    return [e for e in evs if e.kind in k]


def test_a_reply_that_promises_to_come_is_read_after_it_is_shown_and_held_as_a_come():
    sim, me, t, mind = vowing()
    evs, rep = promised(sim, me, t)
    (req,) = mind.of("vow", t["id"])
    assert req.prompt == llm.vow_prompt(t["name"], me["name"], PROMISE) and req.attempt == VOW_ATTEMPT
    assert req.tick == rep.tick and req.view == {"vow": {"reply": rep.id, "to": me["id"]}}
    # off the answer's path: the answer was asked and said first, and asked nothing about a vow
    ans = mind.of("answer", t["id"])[-1]
    assert mind.reqs.index(ans) < mind.reqs.index(req) and "vow" not in ans.view
    (read,) = kinds(evs, "mind_vow")
    assert read.tick == rep.tick + 2 and read.data == {"kind": "vow", "attempt": VOW_ATTEMPT, "reply": rep.id,
                                                       "filed": rep.tick} and read.parents == [rep.id]
    (con,) = kinds(evs, "contract")
    assert con.actor == t["id"] and con.parents == [rep.id, read.id]
    assert con.data["proposed"] == 1 and con.data["vow"] == rep.id
    assert con.data["said"] == rep.data["says"]  # come-2: the list quotes the time the villager named
    (c,) = con.data["clauses"]
    assert (c["by"], c["to"], c["kind"], c["what"], c["state"]) == (t["id"], me["id"], "come", {}, "open")
    # its bedtime tomorrow, a day or more after the reply: a "tomorrow" isn't broken tonight (Steering 15:14Z)
    assert c["due"] == t["sleep_tick"] + TICKS_PER_DAY and c["due"] - rep.tick >= TICKS_PER_DAY


@pytest.mark.parametrize("why", ["reads no", "no vows", "drawn", "contract open"])
def test_nothing_is_held_where_the_reply_promises_nothing_or_something_stands(why):
    sim, me, t, mind = vowing(Vows(reads="no") if why == "reads no" else None, vows=0 if why == "no vows" else 1)
    if why == "drawn":  # relay-3: a draw about this asker's request to come holds (yes or no): the record says it
        told = sim._emit("told", "rule", 1, {"to": t["id"], "claim": 0, "for": me["id"]}, [])
        t["drawn"] = [{"to": me["id"], "drawn": "no", "event": told}]
    if why == "contract open":  # one open contract a pair (T1's, or a come already promised)
        clause = {"by": t["id"], "to": me["id"], "kind": "hand", "what": {"food": 1}, "due": 3 * TICKS_PER_DAY + 72,
                  "state": "open", "event": None}
        cid = sim._emit("contract", "rule", t["id"], {"parties": [t["id"], me["id"]], "clauses": [dict(clause)]}, [])
        sim.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": sim.state["tick"], "parties": [t["id"], me["id"]], "clauses": [clause]})
    evs, _ = promised(sim, me, t)
    assert not [e for e in evs if e.kind == "contract" and e.data.get("vow") is not None]
    asked = mind.of("vow", t["id"])
    assert (len(asked), len(kinds(evs, "mind_vow"))) == ((1, 1) if why == "reads no" else (0, 0))


def test_an_open_promise_to_come_opens_answers_with_h3s_field_alone_and_holds_t1_off():
    sim, me, t, mind = vowing()
    t["inv"]["food"] = 0  # nothing to spare, a held yes and food coming: T1 is listed for the pair
    assert sim._proposal(t, me) is not None
    promised(sim, me, t)
    assert sim._come_held(t, me["id"]) == "yes" and sim._proposal(t, me) is None
    evs, _ = promised(sim, me, t)
    req = mind.of("answer", t["id"])[-1]
    assert req.view["opens"] == [[COME_STATE, come_state("yes", me["name"])]]
    assert ASKS_YOU not in req.prompt  # Steering 15:14Z: the player didn't ask
    assert len(mind.of("vow", t["id"])) == 1 and not kinds(evs, "mind_vow")  # it stands: nothing read again


def walk(sim, t, until, most=300):
    n = len(sim.events)
    for _ in range(most):
        sim.step([])
        if any(e.kind in until and e.actor == t["id"] for e in sim.events[n:]):
            break
    assert not state_violations(sim) and not promise_violations(sim.events, n) and not contract_violations(sim)
    return sim.events[n:]


def test_it_is_kept_by_walking_to_the_body_on_the_keep_roll_drawn_at_once():
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    t["override"], t["traits"]["honesty"] = None, 2000  # let go; a nature that always means to
    woke = occasions(sim, ("came", "came_late", "no_show", "repaid", "let_down"))
    evs = walk(sim, t, ("kept", "breach"))
    (w,) = kinds(evs, "weighed")
    assert w.data["keeps"] == 1 and w.data["limit"] == 1000 and w.tick <= evs[0].tick + 2
    (go,) = kinds(evs, "deliver_due")
    (k,) = kinds(evs, "kept")
    assert (k.actor, k.data["to"], k.data["gives"]) == (t["id"], me["id"], {}) and go.id in k.parents
    assert not sim._between(t["id"], me["id"]) and sim._come_held(t, me["id"]) is None
    assert sim._kept_to(t, me) is None  # contract-2b names goods only: "we're square" never names a visit
    assert t["override"]["do"] == "stay"  # it stays beside the body, as `came` does
    assert f"{t['name']} came to find me, as they promised" in " ".join(me["recent"])
    # come-2: it wakes the body in its own words, never the goods' "handed you the a visit"
    assert woke == [(me["id"], "came", t["id"], "")]
    assert sim._occasion_text(me, {"why": "came", "who": t["id"]}) == \
        f" Why you stop to think: {sim._who(t['id'])} came to find you, as they promised."


def test_it_is_not_kept_by_staying_where_it_was_said():
    """A promise to come later is walked only once the two have parted: a villager still beside the body doesn't
    "come", and keeps it once it has gone and come back."""
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    t["traits"]["honesty"] = 2000
    t["override"] = {"do": "stay", "target": None, "place": t["place"], "event": 0, "left": 30}  # still beside it
    n = len(sim.events)
    for _ in range(25):
        sim.step([])
    assert not kinds(sim.events[n:], "deliver_due", "kept") and sim._between(t["id"], me["id"])
    t["override"] = None
    evs = walk(sim, t, ("kept",), most=2 * TICKS_PER_DAY)
    (go,) = kinds(evs, "deliver_due")
    (k,) = kinds(evs, "kept")
    # it went somewhere else first (an `arrive` of its own at another place), then came
    assert go.id in k.parents and any(e.kind == "arrive" and e.actor == t["id"] and e.data["place"] != me["place"]
                                      and e.id < go.id for e in evs)


def test_broken_its_word_is_a_breach_with_the_come_claim_and_one_more_walk_makes_good():
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    (rec,) = sim._between(t["id"], me["id"])
    c = rec["clauses"][0]
    c["will"], c["weighed"], c["due"] = 1, 0, sim.state["tick"] - 1  # it meant to, and its time has run out
    woke = occasions(sim, ("came", "came_late", "no_show", "repaid", "let_down"))
    n = len(sim.events)
    sim.step([])
    (b,) = kinds(sim.events[n:], "breach")
    assert (b.data["why"], b.data["owed"], b.data["mend"]) == ("late", {}, 1)
    assert sim._broken_to(me, t["id"]) == b.id and sim._proposal(t, me) is None  # a broken come gates T1 too
    assert sim.state["contracts"]["mending"] == [{"breach": b.id, "walk": 1}]
    assert woke == [(me["id"], "no_show", t["id"], "")]  # come-2
    assert sim._occasion_text(me, {"why": "no_show", "who": t["id"]}) == \
        f" Why you stop to think: {sim._who(t['id'])} never came, though they promised you."
    assert words("broke_come", "by bedtime on Day 1", t["name"], me["name"], 0) == \
        f"{t['name']} promised to come to me by bedtime on Day 1 and didn't come"
    t["override"], t["sleep_tick"] = None, sim.state["tick"] + 3 * TICKS_PER_DAY
    evs = walk(sim, t, ("mended",))
    (m,) = kinds(evs, "mended")
    assert m.tick // TICKS_PER_DAY > b.tick // TICKS_PER_DAY  # the next day, not at once
    assert (m.data["breach"], m.data["gives"]) == (b.id, {}) and sim._broken_to(me, t["id"]) is None
    assert me["beliefs"][f"late:{t['id']}"] == f"{t['name']} came round late"
    assert woke[1:] == [(me["id"], "came_late", t["id"], "")]  # come-2
    assert not sim.state["contracts"].get("mending")


def test_a_wouldnt_is_weighed_and_broken_at_its_bedtime_a_day_on():
    sim, me, t, mind = vowing()
    _, rep = promised(sim, me, t)
    t["override"], t["traits"]["honesty"], t["traits"]["conscientiousness"] = None, -4000, -4000
    evs = walk(sim, t, ("breach",), most=4 * TICKS_PER_DAY)
    (w,) = kinds(evs, "weighed")
    (b,) = kinds(evs, "breach")
    assert w.data["keeps"] == 0 and b.data["why"] == "wouldn't" and not kinds(evs, "deliver_due", "kept")
    assert b.tick - rep.tick > TICKS_PER_DAY


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_promises_to_come_holds_the_invariants_and_replays(seed):
    mind = Vows()
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1)
    pop["stakes"]["relay"]["come"] = dict(COME)
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(3 * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": ASKED}] if near and i % 4 == 1 else []
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    made = [e for e in sim.events if e.kind == "contract" and e.data.get("vow") is not None]
    ended = kinds(sim.events, "kept", "breach")
    assert made and ended, "not vacuous: promises to come were made and ended"
    for e in made:
        assert sim.events[e.data["vow"]].kind == "reply" and sim.events[e.parents[1]].kind == "mind_vow"
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


def test_a_snapshot_taken_with_a_reading_out_resumes_to_the_unbroken_log():
    """The reading in flight is in the state (`vowing`); a world restored from a snapshot taken while it was out asks
    it again where it lands, and goes on as the unbroken world does."""
    sim, me, t, mind = vowing()
    say(sim, t, ASKED)
    assert sim.state.get("vowing")  # filed with the reply, not landed yet
    snap = json.loads(json.dumps(sim.snapshot()))
    back = Sim.restore(snap, [Event(**json.loads(e.to_json())) for e in sim.events], Vows())
    for _ in range(4):
        sim.step([])
        back.step([])
    assert kinds(sim.events, "mind_vow") and kinds(sim.events, "contract")
    assert [e.to_json() for e in back.events] == [e.to_json() for e in sim.events]
    assert back.state_hash() == sim.state_hash()


@pytest.mark.parametrize("k", ["broke_come", "broke"])
def test_a_broken_promise_to_come_heard_of_counts_with_the_hearer_as_any_broken_word(k):
    """Review of #154: a hearer of broke_come takes the belief and the cooling a broken word brings (_heard_word)."""
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    sim.step([{"kind": "release"}])  # the body is a villager again, and holds claims
    (rec,) = sim._between(t["id"], me["id"])
    c = rec["clauses"][0]
    c["will"], c["weighed"], c["due"] = 1, 0, sim.state["tick"] - 1
    n = len(sim.events)
    sim.step([])
    (b,) = kinds(sim.events[n:], "breach")
    (cl,) = [h for h in me["claims"] if h["origin"] == b.id]
    assert cl["k"] == "broke_come"
    x = next(o for o in sim.state["agents"] if o["id"] not in (me["id"], t["id"]) and str(t["id"]) not in o["relationships"])
    tid = sim._emit("talk", "rule", me["id"], {"with": x["id"]}, [])
    assert sim._pass(me, x, {**cl, "k": k}, tid)
    assert x["beliefs"][f"broke:{t['id']}"].startswith(f"{t['name']} broke their word")
    assert sim._rel(x, t["id"])["affinity"] == -100


def test_a_walks_mend_is_checked_as_a_mend_by_rule():
    """Review of #154: a `mended` that cites its `mend_due` is by rule, so it must rest on a breach that meant to make
    good, by the same breaker, within mend_days."""
    sim, me, t, mind = vowing()
    promised(sim, me, t)
    (rec,) = sim._between(t["id"], me["id"])
    c = rec["clauses"][0]
    c["will"], c["weighed"], c["due"] = 1, 0, sim.state["tick"] - 1
    sim.step([])
    t["override"], t["sleep_tick"] = None, sim.state["tick"] + 3 * TICKS_PER_DAY
    walk(sim, t, ("mended",))
    (m,) = kinds(sim.events, "mended")
    # (from the mend on: the breach before it rests on the due time this test moved)
    assert sim.events[m.parents[-1]].kind == "mend_due" and not promise_violations(sim.events, m.id)
    b = sim.events[m.parents[0]]
    ev = sim.events[:]
    ev[b.id] = Event(**{**b.__dict__, "data": {**b.data, "mend": 0}})  # a breach that never meant to make good
    assert promise_violations(ev, m.id) == [f"event {m.id}: mended by rule {m.data}"]
