"""Engine 154 / Division 2A: promises and say-back integrity (blind playtest 153, p1 and p3; reviews of rounds 1-4).

1. A say-back ask stands two game hours (SAYBACK_WAIT_TICKS), capped by its clause's due tick, while its villager
   stands waiting only the first hour; a complete own promise that opens with "Yes." is still that promise.
2. A turn that answers a line that held nothing opens no fresh aim, sets, changes or replaces none (it may only end one
   "done" or "dropped"), and its note says nothing was booked or recorded.
3. A line whose say-back reading says it ALSO asks or promises a second thing (interpret's typed `also` "more", never
   the engine's reading of the words) holds neither (unheld "mixed"), whichever half was read, on every booking route;
   the Checker fails either half booked. Worlds without say-back keep 153's rule by design.
4. Such a turn is said in the engine's words, always (UNHELD_SAY, by what the villager was told), with `held` on the
   reply; the mind's words stay verbatim in its event. In every say-back world, its reading's `act` or not.
5. No vow or bring reading is filed from that reply, so no contract can cite it.
6. The Checker resolves the turn from the line itself: the answer's parents are exactly [line, `unheld`], and the
   reply cites only it and is exactly the engine's line for that reason; any other shape, and `held` anywhere else, is a
   violation. Every engine line is true for every cause of its reason.
7. (Review of round 4.) Such a turn takes on no obligation of any kind: no relay either (its reply carries no `tell`
   or `tell_no`, and no tell, relay or note follows). The Checker holds answer and reply to each other both ways (each
   answer exactly one reply citing it alone; any reply citing the answer, line, reading or `unheld` is that reply,
   with the engine's `next`, `answer` and `gives`), reparses every say-back line reading from its raw output, and
   holds a say-back ask to its exact provenance and draft. asleep/away/count/day lines claim nothing the engine can't
   know.
8. (Review of round 5.) A mixed reading of any act that books or moves anything (a sale, buy, trade, ask or gift as
   well as a promise or proposal) is unheld "mixed" before any immediate dispatch: nothing changes hands, nothing is
   booked, and the Checker fails anything dispatched from it however far down. A say-back ask is exactly its one
   reconstruction (question, terms, `unsaid`, `until`), shared with its confirmation; an unheld answer carries no
   offer, deal, typed gift or declaration, and its reply no `answer` or `gives`.
9. (Review of round 6, Checker only.) Nothing an unheld turn makes (its answer, its reply) or any `unheld` authorizes an
   obligation or transfer cited directly; each player's line has one outcome (an `unheld`, a say-back ask, a decision,
   a reading-driven answer or a direct booking), whatever the events' order; and a say-back ask is held to the
   player's act, hold and origins where it is asked, confirmed or not.
10. (Review of round 7, Checker only.) The blacklist is replaced by a closed world per guarded chain (invariants.py's
   E154_* tables): a player's line, its one outcome, an unheld turn's answer and reply, a say-back ask and a delivery
   decision may be cited only in the shapes the engine emits for them, so nothing outside the table (a receipt, a
   second answer, a reply before the `unheld`, a second decision, an extra reply, a second terminal) passes. A
   mutation fuzzer (insert, reparent, swap, delete) checks every chain; genuine traffic in every config stays clean.
11. (Review of round 8, Checker only.) The closed worlds model exactly what Engine 154 changes: (A) a line that held
   nothing (its line, reading, `unheld`, answer, engine reply and reply reading, its heard-line bookkeeping held to
   exact shapes); (B) a say-back ask (any number of "neither" readings, one decisive answer, one terminal and receipt
   exactly as TwoWay._tw_finish settles it); (C) one 154 outcome per line; (D) mixed is unheld. Deals, quotes, gifts,
   act dispatch and the legacy decide and hands paths are the pre-existing checkers' business, and their genuine logs
   (a quote accepted twice on one cached decision, a heard line's private decision, the legacy food ask's deal, a
   wood gift) are clean; the round-7 delivery-decision test is gone with that modeling.
12. (Review of round 9, Checker only, within A and B.) A new line is a citer like any other: one hung off a closed
   chain fails. A relay of a line that held nothing is the one tell another line's reply takes in its own commit, for a
   line said before it. The line's bookkeeping is at most what the engine emits for one line, in exact data (a roll is
   its keyed draw, a reading its filing). Every typed answer to a say-back ask is the player's line read under the
   ask's hold; the hold's release settles the ask before it; a refused chip settles nothing; an answer filed after its
   ask was settled fails. The fuzzer adds new-line parents, reused relays, bookkeeping data and typed-answer mutations.
13. (Review of round 12; Level 2's decision.) A line that held nothing is never relayed, by anyone, on any later turn:
   the engine refuses the tell as it refuses any (TwoWay._tw_relays_unheld; the reply's `tell_no` "unheld", no tell,
   relay, delivery or note), and the Checker fails every `tell` whose claim began at such a line, whatever selected it
   (its claim-selection modeling of rounds 10-12 is gone). Under the fixture a later turn relays it again, as 153 did.
14. (Review of round 14, Checker only.) A claim is followed hop by hop in exact ints (a float, str or bool anywhere in
   its chain fails closed); every claim a villager holds, a delivered one included, began where the events that handed
   it on say, and a pass said aloud names that line; a `told` cites first its errand or the talk it was delivered in.
Every change sits behind a seam; with the seams patched back (`_restore_153`) the engine behaves as 153.
"""
import copy
import json

import pytest

from asiimov import interpret as I, sim as S, sim_twoway as SW
from asiimov.interpret import NO_PLACE
from asiimov.minds import MindReply
from asiimov.invariants import (Checker, declared_violations, living_violations, log_violations,  # (forged logs
                                opening_food_price, promise_violations, state_violations,  # stay well formed)
                                wants_violations, _e154_origin, _engine_154_violations)
from asiimov import persist
from asiimov.events import Event
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from asiimov.sim_base import ASK_WAIT_TICKS, SAY_MAX
from asiimov.sim_twoway import (
    SAYBACK_WAIT_TICKS,
    TW_MIXED_WHY,
    TW_WHY,
    UNHELD_ANSWER,
    UNHELD_SAY,
    sayback_until,
    tw_answer_shape,
    tw_draft,
    tw_mixed,
    tw_unheld_say,
)
from asiimov.sim_typed import NOTHING_CHANGES
from asiimov.world import core_v2_stakes
from test_coherent_presence_146 import _deal_read
from test_declare import CHAT as DECLARE_CHAT, VISIT as VISIT_READ, probe
from test_dialogue_deals import _deal_read as _dd_read
from test_engine_153 import Play153Mind
from test_sayback_and_acts_bridge import COIN, LINE, drafts, step, world
from test_twoway import CHAT as TW_CHAT, Reader, of, pair, promise

P1_LINE = ("I met your kid Mimiri at the market, sweet one. Want to meet at the plaza tomorrow morning at 9?"
           " I will bring you 2 food for your family.")
P3_YES = "Yes. I promise to bring you 1 remedy by bedtime tomorrow. Rest easy."

MAIN_SHAPE = (
    " Nothing binding was recorded from that line; nothing changes hands and no deal or promise was made."
    " Tell them plainly nothing is set yet: do not agree to a trade, accept a promise, say you will wait for it,"
    " or hand anything over; settle priced trades now in person, or state a simple delivery or meeting with a clear time and place."
)
MAIN_UNSURE = (" Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made."
               " You did NOT hand over any food, coin, or goods: tell them nothing is set yet, and do not accept a promise,"
               " say you will wait for it, or say you are handing anything over, lending, or agreeing to a deal.")
# Review of round 12: a line that held nothing is never relayed (the Checker's one relay rule, _e154_relay_violations)
NEVER_RELAYED = "such a line is never relayed"
# Review of round 13: the shapes a relay's opening and delivery take (_e154_relay_violations)
LATER_LINE = "not the line its reply answers"
NOT_OPENED = "is not a relay the engine opens"
NOT_DELIVERED = "delivers no relay the engine opened"
SWAPPED = "its relay (event"
MAIN_SLOT = (" No promise or meeting holds from that line; tell them plainly you cannot hold them to it, "
             "and do not accept it or say you expect or will wait for it.")


def _restore_153(monkeypatch):
    """The exact patches proposed for conftest's `no_engine_154`: every Engine 154 seam back to main @ 656bde4."""
    old_unheld = {k: v for k, v in SW.UNHELD_ANSWER.items() if k != "mixed"}
    old_unheld.update(shape=MAIN_SHAPE, unsure=MAIN_UNSURE,
                      **{k: MAIN_SLOT for k in ("place", "day", "past", "late", "asleep", "away", "count")})
    monkeypatch.setattr(SW, "SAYBACK_WAIT_TICKS", ASK_WAIT_TICKS)
    monkeypatch.setattr(SW, "tw_answer_shape", lambda read: read["answer"] != "none")
    monkeypatch.setattr(I, "ALSO", None)
    monkeypatch.setattr(SW, "tw_attaches", lambda talk, reading: "act" in reading)
    monkeypatch.setattr(SW.TwoWay, "_tw_unheld_turn", lambda self, view: False)
    monkeypatch.setattr(SW.TwoWay, "_tw_relays_unheld", lambda self, claim: False)
    monkeypatch.setattr(S.Sim, "_answer_unheld_free", lambda self, extra: 0)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)


class Mind154(Play153Mind):
    """Play153Mind, asked under the schema in force: with the seam off (153's schema has no `also`) its readings say
    none, as a reader under a strict schema could not."""

    def decide(self, req):
        r = super().decide(req)
        if req.kind == "interpret" and I.ALSO is None:
            out = json.loads(r.raw_output)
            out.pop(I.ALSO_FIELD, None)
            r = MindReply(json.dumps(out), r.model, r.sampling, r.finish_reason)
        return r


class AskedReader(Reader):
    """test_twoway's Reader, asked under the schema in force (as Mind154)."""

    def decide(self, req):
        r = super().decide(req)
        if req.kind == "interpret" and I.ALSO is None:
            out = json.loads(r.raw_output)
            out.pop(I.ALSO_FIELD, None)
            r = MindReply(json.dumps(out), r.model, r.sampling, r.finish_reason)
        return r


def more(rd):
    """A reading whose line also asks or promises a second thing."""
    return {**rd, I.ALSO_FIELD: "more"}


def _at(found, x):
    """The violations in `found` reported at the event `x` (an Event or its id), from promise_violations() or a
    Checker's "tick N: event M: ..." lines."""
    i = x if isinstance(x, int) else x.id
    return [v for v in found if v.startswith(f"event {i}: ") or f": event {i}: " in v]


def _remedy(answer="yes", **over):
    rd = _deal_read("promises", by="speaker", what="remedy", count="1", quote="I promise to bring you 1 remedy")
    rd.update(answer=answer, day="tomorrow", hour="20", **over)
    return rd


# ---------------------------------------------------------------------------------------------------------------------
# Fix 1A: the say-back window
# ---------------------------------------------------------------------------------------------------------------------

def test_sayback_window_is_two_hours_capped_by_due_and_patchable(monkeypatch):
    assert SAYBACK_WAIT_TICKS == 2 * (TICKS_PER_DAY // 24) == 12 > ASK_WAIT_TICKS
    assert sayback_until(287, 99) == 111  # p3: Rodelu's ask at t99 now stands to t111, past the t105 yes
    assert sayback_until(78, 72) == 78  # never past the clause's own due tick
    monkeypatch.setattr(SW, "SAYBACK_WAIT_TICKS", ASK_WAIT_TICKS)
    assert sayback_until(287, 99) == 105  # 153's window


def test_a_yes_after_the_old_hour_books_and_the_villager_stops_waiting_after_an_hour():
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    assert ask.data["until"] == ask.tick + SAYBACK_WAIT_TICKS
    villager = sim.state["agents"][1]
    while sim.state["tick"] < ask.tick + ASK_WAIT_TICKS:
        assert sim._awaits_reply(villager)
        step(sim)
    # the villager no longer stands still for it, but the ask stands while the two remain together
    assert not sim._awaits_reply(villager)
    while sim.state["tick"] < ask.tick + ASK_WAIT_TICKS + 3:
        step(sim)
    assert drafts(sim) and drafts(sim)[0]["event"] == ask.id
    events = step(sim, "yes")
    con, = of(events, "contract")
    assert con.data["confirmed"] == of(events, "mind_yesno")[0].id and con.tick > ask.tick + ASK_WAIT_TICKS
    assert not promise_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_the_ask_still_expires_at_its_new_until():
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    while sim.state["tick"] < ask.data["until"]:
        step(sim)
    step(sim, "yes")
    closed, = of(sim.events, "sayback_closed")
    assert closed.data["why"] in ("expired", "dropped") and not of(sim.events, "contract")
    assert not promise_violations(sim.events)


def test_with_153_window_the_late_yes_books_nothing(monkeypatch):
    _restore_153(monkeypatch)
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    assert ask.data["until"] == ask.tick + ASK_WAIT_TICKS
    while sim.state["tick"] < ask.tick + ASK_WAIT_TICKS + 3:
        step(sim)
    step(sim, "yes")
    assert not of(sim.events, "contract") and of(sim.events, "sayback_closed")
    assert not promise_violations(sim.events)


def test_checker_holds_the_ask_to_the_same_seam(monkeypatch):
    """A booked say-back logged under one window fails the Checker under the other: both read sayback_until."""
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    while sim.state["tick"] < ask.tick + ASK_WAIT_TICKS + 1:
        step(sim)
    step(sim, "yes")
    assert of(sim.events, "contract") and not promise_violations(sim.events)
    monkeypatch.setattr(SW, "SAYBACK_WAIT_TICKS", ASK_WAIT_TICKS)
    assert promise_violations(sim.events)


# ---------------------------------------------------------------------------------------------------------------------
# Fix 1B: "Yes. I promise ..." is still the promise
# ---------------------------------------------------------------------------------------------------------------------

def test_answer_shape_predicate():
    assert not tw_answer_shape(_remedy())  # p3 t105: complete own promise opening with "Yes."
    assert not tw_answer_shape(_remedy(answer="none"))
    assert tw_answer_shape(_remedy(sure="unsure"))
    assert tw_answer_shape(_remedy(what="meeting"))
    assert tw_answer_shape(_remedy(by="listener"))
    assert tw_answer_shape({**_remedy(), "act": "proposes"})
    assert tw_answer_shape({**_remedy(), "act": "answers"})
    # review of round 1: only a yes is exempt; a promise read with "no" or "neither" stays shape
    assert tw_answer_shape(_remedy(answer="no"))
    assert tw_answer_shape(_remedy(answer="neither"))


@pytest.mark.parametrize("answer", ["no", "neither"])
def test_a_no_or_neither_own_promise_is_still_shape_end_to_end(answer):
    sim = world({**COIN, "answer": answer})
    events = step(sim, "No. " + LINE)
    unheld, = of(events, "unheld")
    assert unheld.data["why"] == "shape" and not of(events, "ask")
    assert not promise_violations(sim.events)


def test_tw_draft_books_a_yes_prefixed_own_promise_and_old_seam_restores_shape(monkeypatch):
    sim = world()
    o, w = sim.state["agents"][:2]
    now, places = sim.state["tick"], sim.map["places"]
    cfg, goods = sim._contract_params(), sim._counts()
    rd = {**COIN, "answer": "yes"}
    text = "Yes. " + LINE
    clauses, _ = tw_draft(o, w, rd, text, now, now, places, cfg, True, goods)
    assert isinstance(clauses, list) and clauses[0]["what"] == {"coin": 2}
    # a proposal answered yes is still no promise of the speaker's
    prop = {**rd, "act": "proposes", "by": "listener", "what": "visit", "count": "1"}
    assert tw_draft(o, w, prop, text, now, now, places, cfg, True, goods)[0] == "shape"
    monkeypatch.setattr(SW, "tw_answer_shape", lambda read: read["answer"] != "none")
    assert tw_draft(o, w, rd, text, now, now, places, cfg, True, goods)[0] == "shape"


@pytest.mark.parametrize("old", [False, True])
def test_yes_prefixed_promise_end_to_end_opens_the_ask_and_replays(monkeypatch, old):
    if old:
        _restore_153(monkeypatch)
    sim = world({**COIN, "answer": "yes"})
    events = step(sim, "Yes. " + LINE)
    if old:
        unheld, = of(events, "unheld")
        assert unheld.data["why"] == "shape" and not of(events, "ask")
    else:
        ask, = of(events, "ask")
        assert not of(events, "unheld")
        assert ask.data["question"] == "Do you mean you'll bring me 2 coin at the market at 12:00 tomorrow?"
        con, = of(step(sim, "yes"), "contract")
        assert con.data["said"] == "Yes. " + LINE
    assert not promise_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_yes_while_an_ask_stands_is_its_answer_not_a_second_promise():
    sim = world({**COIN, "answer": "yes"})
    ask, = of(step(sim, LINE), "ask")
    events = step(sim, "Yes. " + LINE)
    assert not of(events, "mind_interpret") and not of(events, "unheld")
    assert not [e for e in of(events, "ask") if e.data["action"] == "sayback"]
    con, = of(events, "contract")
    assert con.parents[2] == ask.id
    assert not promise_violations(sim.events)


# ---------------------------------------------------------------------------------------------------------------------
# Fix 2: unheld turns say nothing was booked, open no aim, and set or replace none
# ---------------------------------------------------------------------------------------------------------------------

def test_unheld_notes_say_nothing_was_booked_and_keep_every_asserted_phrase():
    shape, unsure = UNHELD_ANSWER["shape"], UNHELD_ANSWER["unsure"]
    for note in (shape, unsure):
        assert "Nothing was booked or recorded" in note
        assert "never say you will expect it" in note
        assert "do not say you will think it over or decide later" in note
        assert "say you will wait for it" in note and "nothing is set yet" in note
    assert shape.startswith(MAIN_SHAPE) and unsure.startswith(MAIN_UNSURE)
    assert "settle priced trades now in person, or state a simple delivery or meeting with a clear time and place." in shape
    assert "handing anything over, lending, or agreeing to a deal." in unsure
    for why in ("place", "day", "past", "late", "asleep", "away", "count"):
        assert UNHELD_ANSWER[why].startswith(MAIN_SLOT) and "Nothing was booked or recorded" in UNHELD_ANSWER[why]
    assert "neither of them" in UNHELD_ANSWER["mixed"] and "one thing at a time" in UNHELD_ANSWER["mixed"]
    assert (set(TW_WHY) - {"released"}) | {TW_MIXED_WHY} <= set(UNHELD_ANSWER)
    assert S.UNHELD_ANSWER is SW.UNHELD_ANSWER


def test_answer_agenda_is_withheld_on_an_unheld_turn_unless_an_aim_exists(tmp_path, monkeypatch):
    sim = persist.start(str(tmp_path / "w"), 17, 25, Play153Mind(), "id", {}, days=1,
                        **core_v2_stakes(living_who=None)).sim
    a, sp = sim.state["agents"][1], sim.state["agents"][0]
    a["life"]["aims"] = []
    unheld = {"occasion": {"why": "spoken", "who": 0, "detail": "x", "unheld": "shape"}}
    plain = {"occasion": {"why": "spoken", "who": 0, "detail": "x"}}
    bring = {"occasion": {"why": "spoken", "who": 0, "detail": "x", "bring": "unheld", "decision": 5}}
    assert sim._answer_agenda(a, unheld, sp) is False
    assert sim._answer_agenda(a, bring, sp) is False  # a delivery request that held nothing (review of round 1)
    assert sim._answer_agenda(a, plain, sp) is True
    for decided in ("yes", "no"):
        assert sim._answer_agenda(a, {"occasion": {**bring["occasion"], "bring": decided}}, sp) is True
    a["life"]["aims"] = [{"who": sp["id"], "do": "get a remedy", "since": 0, "set": 0}]
    assert sim._answer_agenda(a, unheld, sp) is True  # kept so it can close
    a["life"]["aims"] = []
    _restore_153(monkeypatch)
    assert sim._answer_agenda(a, unheld, sp) is True


def test_unheld_aim_guard_only_lets_an_aim_end(tmp_path, monkeypatch):
    sim = persist.start(str(tmp_path / "w"), 17, 25, Play153Mind(), "id", {}, days=1,
                        **core_v2_stakes(living_who=None)).sim
    unheld, plain = {"unheld": TW_MIXED_WHY}, {}
    for text in ("done", "Done: they asked plainly", "drop", "dropped - nothing was set"):
        assert sim._tw_unheld_aim(unheld, text) == text
    for text in ("meet them tomorrow at the plaza", "drop by her house", "done with the chores, then meet", None, ""):
        assert sim._tw_unheld_aim(unheld, text) is None
        assert sim._tw_unheld_aim(plain, text) == text
    _restore_153(monkeypatch)
    assert sim._tw_unheld_aim(unheld, "meet them tomorrow at the plaza") == "meet them tomorrow at the plaza"


def _living_pair(tmp_path, mind, name="w", **flags):
    sim = persist.start(str(tmp_path / name), 31, 25, mind, "id", {}, days=3,
                        **core_v2_stakes(living_who=None, **flags)).sim
    check = Checker(sim)
    while sim.state["tick"] < 48:
        assert check.step() == []
    ag = sim.state["agents"]
    # a naturally eligible pair: the listener holds no aim about the body yet (nothing is edited outside events)
    other, me = next((o, m) for o in ag if o["role"] != "child" and not o["asleep"] and o["place"] is not None
                     and o["sleep_tick"] > sim.state["tick"] + 60
                     for m in ag if m["id"] != o["id"] and m["role"] != "child" and m["family"] != o["family"]
                     and not any(x["who"] == m["id"] for x in o["life"]["aims"]))
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    if me["place"] != other["place"]:
        assert check.step([{"kind": "act", "action": "go_to", "place": other["place"]}]) == []
        while me["place"] != other["place"]:
            assert check.step() == []
    assert not any(x["who"] == me["id"] for x in other["life"]["aims"])
    return sim, check, me, other


def _say(sim, check, me, other, line, mind, answered=True):
    n0, e0 = len(mind.seen_answers), len(sim.events)
    assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": line}]) == []
    for _ in range(4):
        assert check.step() == []
    ans = next((r for r in mind.seen_answers[n0:] if r.agent_id == other["id"] and f'said to you: "{line}"' in r.prompt),
               None)
    assert (ans is not None) is answered
    return ans, sim.events[e0:]


def _answer_reply(sim, events, me, other, line):
    """The reply event `other` said to `me` in answer to `line`, and its mind_answer."""
    said, = [e for e in events if e.kind == "said" and e.actor == me["id"] and e.data.get("text") == line]
    reply, = [e for e in events if e.kind == "reply" and e.actor == other["id"] and e.parents
              and sim.events[e.parents[0]].kind == "mind_answer" and sim.events[e.parents[0]].parents[0] == said.id]
    return reply, sim.events[reply.parents[0]]


def _assert_said(sim, me, other, reply, mind, mind_says, words, held):
    """The reply event carries `words`; the mind's own words stay verbatim in its event; every note hears `words`."""
    assert reply.data["says"] == words
    assert (reply.data.get("held") == "unheld") is held
    assert json.loads(mind.mind["raw_output"]).get("says", "") == mind_says
    if words:
        assert any(f'I told {me["name"]}: "{words}"' in x for x in other["recent"])
        assert any(f'{other["name"]} said to me: "{words}"' in x for x in me["recent"])
        assert words in [w for *_, w in other["talks"][str(me["id"])]]
        assert words in [w for *_, w in me["talks"][str(other["id"])]]
    if held and mind_says:
        assert not any(mind_says in x for x in other["recent"] + me["recent"])
        assert mind_says not in [w for *_, w in other["talks"][str(me["id"])] + me["talks"][str(other["id"])]]


def _end_clean(sim):
    for fn in (living_violations, wants_violations, state_violations):
        assert fn(sim) == []
    assert not promise_violations(sim.events) and not declared_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


SHAPE_LINE = "Let's meet tomorrow, yes."


def _shape_read():
    rd = _deal_read("proposes", by="both", what="meeting", quote=SHAPE_LINE)
    rd.update(answer="yes", day="tomorrow", hour="10", where="the plaza")
    return rd


@pytest.mark.parametrize("old", [False, True])
def test_unheld_turn_end_to_end_no_aim_and_nothing_booked_note(tmp_path, monkeypatch, old, no_engine_155):
    """Round 1's test fed an affirming reply and passed while it reached the log; it now asserts what is said."""
    if old:
        _restore_153(monkeypatch)
    says = "I'll expect you then."
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()},
                       answers_by_line={SHAPE_LINE: {"says": says, "next": "stay", "aim": "meet them"}})
    sim, check, me, other = _living_pair(tmp_path, mind)
    ans, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    unheld, = [e for e in events if e.kind == "unheld"]
    assert unheld.data["why"] == "shape"
    assert SW.UNHELD_ANSWER["shape"].strip() in ans.prompt
    aims = [e for e in events if e.kind == "life" and "aim" in e.data and e.data["aim"].get("who") == me["id"]]
    reply, m = _answer_reply(sim, events, me, other, SHAPE_LINE)
    if old:
        assert "agenda" in ans.view and aims
        assert "Nothing was booked or recorded" not in ans.prompt
        _assert_said(sim, me, other, reply, m, says, says, held=False)
    else:
        assert "agenda" not in ans.view and not aims
        assert "Nothing was booked or recorded" in ans.prompt
        _assert_said(sim, me, other, reply, m, says, UNHELD_SAY["shape"], held=True)
    _end_clean(sim)


PLAIN = "How is the harvest going?"


def _aim_mind(aim, line=P1_LINE, read=None):
    """Review of round 2 (finding 1): an aim about the body set by ordinary talk, then a line that held nothing whose
    answer names another aim."""
    meet = _deal_read("proposes", by="both", what="meeting", quote="Want to meet at the plaza tomorrow morning at 9?")
    meet.update(day="tomorrow", hour="9", where="the plaza")
    return Mind154(interprets={line: read or more(meet)},
                       answers_by_line={PLAIN: {"says": "Slowly, but it comes.", "aim": "check on the harvest"},
                                        line: {"says": "Tomorrow at nine works for me.", "aim": aim}})


@pytest.mark.parametrize("old", [False, True])
def test_an_unheld_turn_never_replaces_an_existing_aim(tmp_path, monkeypatch, old):
    if old:
        _restore_153(monkeypatch)
    mind = _aim_mind("meet them tomorrow at the plaza")
    sim, check, me, other = _living_pair(tmp_path, mind, "aim")
    _say(sim, check, me, other, PLAIN, mind)
    held = next(x for x in other["life"]["aims"] if x["who"] == me["id"])
    assert held["do"] == "check on the harvest"
    ans, events = _say(sim, check, me, other, P1_LINE, mind)
    assert "agenda" in ans.view  # offered so that it can close
    life = [e for e in events if e.kind == "life" and e.actor == other["id"]]
    ends = [e.data["aim_end"]["why"] for e in life if "aim_end" in e.data]
    sets = [e.data["aim"]["do"] for e in life if "aim" in e.data]
    if old:
        assert ends == ["changed"] and sets == ["meet them tomorrow at the plaza"]
    else:
        assert [u.data["why"] for u in events if u.kind == "unheld"] == ["mixed"]
        assert not ends and not sets
        assert next(x for x in other["life"]["aims"] if x["who"] == me["id"])["do"] == "check on the harvest"
    _end_clean(sim)


def test_an_unheld_turn_may_still_close_an_aim(tmp_path):
    mind = _aim_mind("done: they asked for two things at once")
    sim, check, me, other = _living_pair(tmp_path, mind, "aim-done")
    _say(sim, check, me, other, PLAIN, mind)
    _, events = _say(sim, check, me, other, P1_LINE, mind)
    end, = [e for e in events if e.kind == "life" and "aim_end" in e.data]
    assert end.data["aim_end"]["why"] == "done" and not [e for e in events if e.kind == "life" and "aim" in e.data]
    assert not any(x["who"] == me["id"] for x in other["life"]["aims"])
    _end_clean(sim)


def test_checker_fails_an_aim_set_or_replaced_on_an_unheld_turn(tmp_path, monkeypatch):
    _restore_153(monkeypatch)  # 153 wrote a "shape" unheld too, and let its answer replace the aim
    mind = _aim_mind("meet them tomorrow at the plaza", SHAPE_LINE, _shape_read())
    sim, check, me, other = _living_pair(tmp_path, mind, "aim-forge")
    _say(sim, check, me, other, PLAIN, mind)
    _, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    changed, = [e for e in events if e.kind == "life" and "aim_end" in e.data]
    new, = [e for e in events if e.kind == "life" and "aim" in e.data]
    assert not promise_violations(sim.events)  # 153's log under 153's rules
    monkeypatch.undo()  # Engine 154's rules on the log 153 wrote
    found = promise_violations(sim.events)  # (153's answer cites the line alone: off the turn's shape, and so its aims)
    assert any("held nothing" in v for v in _at(found, changed)) and any("held nothing" in v for v in _at(found, new))


# ---------------------------------------------------------------------------------------------------------------------
# Fix 4 (review of round 2, finding 2): every unheld turn is said in the engine's words
# ---------------------------------------------------------------------------------------------------------------------

def test_unheld_say_covers_every_said_reason_in_short_truthful_lines():
    said = set(TW_WHY) - {"released"}  # "released" attaches to no occasion: nothing is told, so nothing is said
    assert said | {TW_MIXED_WHY, "bring", ""} == set(UNHELD_SAY)
    for why, words in UNHELD_SAY.items():
        assert words and len(words) <= SAY_MAX and words == " ".join(words.split()), why
        assert tw_unheld_say(why) == words
        for bad in ("expect", "deal is set", "see you", "agreed", "thank", "works for me", "booked."):
            assert bad not in words.lower(), (why, bad)
        # review of round 3: no line names whose word it was, whose the place is or who sleeps (each reason has causes
        # either way: the villager the sole debtor, no place named at all, the villager asleep or the player)
        for bad in ("your word", "you already", "isn't one", "you'll be asleep", "i'll be asleep", "hold you to"):
            assert bad not in words.lower(), (why, bad)
    assert tw_unheld_say("nonsense") == UNHELD_SAY[""]
    assert "one thing at a time" in UNHELD_SAY[TW_MIXED_WHY] and "meeting" not in UNHELD_SAY[TW_MIXED_WHY]


@pytest.mark.parametrize("says", ["I'll expect that remedy by bedtime tomorrow, then.",  # p3 t106
                                  "Tomorrow at nine works for me. It's booked.",  # review of round 2: missed by a list
                                  "", "Hmm, the harvest was poor this year.",  # empty and unrelated
                                  "I can't hold you to that, say it again plainly."])
@pytest.mark.parametrize("old", [False, True])
def test_every_answer_to_an_unheld_turn_is_said_in_the_engine_words(tmp_path, monkeypatch, old, says, no_engine_155):
    if old:
        _restore_153(monkeypatch)
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": says}})
    sim, check, me, other = _living_pair(tmp_path, mind, "say")
    ans, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    assert [e.data["why"] for e in events if e.kind == "unheld"] == ["shape"]
    reply, m = _answer_reply(sim, events, me, other, SHAPE_LINE)
    _assert_said(sim, me, other, reply, m, says, says if old else UNHELD_SAY["shape"], held=not old)
    _end_clean(sim)


def _p1_mind(says="That is very kind of you. I will meet you at the plaza tomorrow at 9.", line=P1_LINE, read=None):
    """p1's line, read as its meeting half; its reader says the line also promised goods (`also` "more")."""
    rd = _deal_read("proposes", by="both", what="meeting", quote="Want to meet at the plaza tomorrow morning at 9?")
    rd.update(day="tomorrow", hour="9", where="the plaza")
    return Mind154(interprets={line: read or more(rd)},
                       answers_by_line={line: {"says": says, "next": "stay", "action": "come", "day": "tomorrow",
                                               "hour": "9", "where": "the plaza"}})


@pytest.mark.parametrize("old", [False, True])
def test_p1_exact_line_reply_is_the_engine_words(tmp_path, monkeypatch, old, no_engine_155):
    """Review of round 2: with the exact p1 line, "Tomorrow at nine works for me. It's booked." reached the player."""
    if old:
        _restore_153(monkeypatch)
    says = "Tomorrow at nine works for me. It's booked."
    mind = _p1_mind(says)
    sim, check, me, other = _living_pair(tmp_path, mind, "p1say")
    _, events = _say(sim, check, me, other, P1_LINE, mind)
    reply, m = _answer_reply(sim, events, me, other, P1_LINE)
    _assert_said(sim, me, other, reply, m, says, says if old else UNHELD_SAY[TW_MIXED_WHY], held=not old)
    _end_clean(sim)


DELIVERY = "Can you bring me 20 food tomorrow?"


@pytest.mark.parametrize("old", [False, True])
def test_delivery_request_that_held_nothing_offers_no_aim_and_is_said_truthfully(tmp_path, monkeypatch, old, no_engine_155):
    """Review of round 1: a delivery request that held nothing marks its occasion `bring` "unheld", not `unheld`; it
    is an unheld turn all the same (no agenda, no fresh aim, the engine's words)."""
    if old:
        _restore_153(monkeypatch)
    rd = _deal_read("proposes", by="listener", what="food", count="20", quote=DELIVERY)
    rd.update(day="tomorrow")
    says = "Sure, I'll bring it tomorrow."
    mind = Play153Mind(interprets={DELIVERY: rd},
                       answers_by_line={DELIVERY: {"says": says, "next": "stay", "aim": "bring them food"}})
    sim, check, me, other = _living_pair(tmp_path, mind, "bring")
    ans, events = _say(sim, check, me, other, DELIVERY, mind)
    unheld, = [e for e in events if e.kind == "unheld"]
    assert unheld.data["why"] == "count"
    assert ans.view["occasion"].get("bring") == "unheld" and "unheld" not in ans.view["occasion"]
    assert unheld.id in sim.events[_answer_reply(sim, events, me, other, DELIVERY)[1].id].parents
    aims = [e for e in events if e.kind == "life" and "aim" in e.data and e.data["aim"].get("who") == me["id"]]
    reply, m = _answer_reply(sim, events, me, other, DELIVERY)
    assert not [e for e in events if e.kind == "contract"]
    if old:
        assert "agenda" in ans.view and aims
        _assert_said(sim, me, other, reply, m, says, says, held=False)
    else:
        assert "agenda" not in ans.view and not aims
        _assert_said(sim, me, other, reply, m, says, UNHELD_SAY["bring"], held=True)
    _end_clean(sim)


class _Yes(Reader):
    """The bridge's reader, whose answers say "Yes, I'll be there." (review of round 2, finding 4)."""

    def decide(self, req):
        if req.kind == "answer":
            self.reqs.append(req)
            return MindReply(json.dumps({"says": "Yes, I'll be there.", "next": "stay"}), self.model,
                               {"temperature": 0}, "stop")
        return super().decide(req)


@pytest.mark.parametrize("old", [False, True])
def test_sayback_without_acts_attaches_the_unheld_turn(monkeypatch, old, no_engine_155):
    """Review of round 2 (finding 4): with talk sayback 1, acts 0, a `shape` unheld was logged but the answer cited only
    the line, so "Yes, I'll be there." reached the inhabitant. Now the occasion is marked in every say-back world."""
    if old:
        _restore_153(monkeypatch)
    assert SW.tw_attaches({"sayback": 1}, {"read": {}}) is not old and SW.tw_attaches({}, {"act": {}}) is True
    sim = world(unified=False)
    sim.mind = _Yes([{**COIN, "answer": "no"}, *([DECLARE_CHAT] * 40)])
    assert sim._talk_params()["sayback"] and not sim._talk_params()["acts"]
    text = "No. " + LINE
    evs = step(sim, text)
    unheld, = of(evs, "unheld")
    assert unheld.data["why"] == "shape" and "act" not in sim.events[unheld.parents[1]].data
    for _ in range(4):
        evs += step(sim)
    said, = [e for e in evs if e.kind == "said" and e.data.get("text") == text]
    m, = [e for e in sim.events if e.kind == "mind_answer" and e.parents and e.parents[0] == said.id]
    reply, = [e for e in sim.events if e.kind == "reply" and e.parents == [m.id]]
    if old:
        assert unheld.id not in m.parents and reply.data["says"] == "Yes, I'll be there." and "held" not in reply.data
    else:
        assert unheld.id in m.parents
        assert reply.data["says"] == UNHELD_SAY["shape"] and reply.data["held"] == "unheld"
        assert json.loads(m.mind["raw_output"])["says"] == "Yes, I'll be there."
    assert not promise_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


# ---------------------------------------------------------------------------------------------------------------------
# Fix 5 (review of round 2): no vow or bring reading is filed from an unheld turn's reply
# ---------------------------------------------------------------------------------------------------------------------

REMEDY_MEET = "Will you meet me tomorrow and give me a remedy?"


@pytest.mark.parametrize("old", [False, True])
def test_a_refusal_on_an_unheld_turn_books_no_vow(tmp_path, monkeypatch, old, no_engine_155):
    """Declarations off: the request held nothing ("request"); 153 read the reply for a vow (the probe says come=yes)
    and booked a visit whose `said` was the refusal."""
    if old:
        _restore_153(monkeypatch)
    read = dict(DECLARE_CHAT, act="asks", by="listener", what="remedy")
    sim = probe(tmp_path, monkeypatch, read, enabled=False, text=REMEDY_MEET)
    unheld, = of(sim.events, "unheld")
    assert unheld.data["why"] == "request"
    reply, = [e for e in of(sim.events, "reply") if sim.events[e.parents[0]].parents[:2] == [unheld.data["line"], unheld.id]]
    if old:
        con, = of(sim.events, "contract")
        assert of(sim.events, "mind_vow") and con.parents[0] == reply.id and con.data["said"] == reply.data["says"]
    else:
        assert reply.data["says"] == UNHELD_SAY["request"] and reply.data["held"] == "unheld"
        assert not of(sim.events, "mind_vow") and not of(sim.events, "contract")
    assert not promise_violations(sim.events)


def test_checker_fails_a_contract_booked_from_an_unheld_turn_reply(tmp_path, monkeypatch):
    _restore_153(monkeypatch)
    read = dict(DECLARE_CHAT, act="asks", by="listener", what="remedy")
    sim = probe(tmp_path, monkeypatch, read, enabled=False, text=REMEDY_MEET)
    con, = of(sim.events, "contract")
    assert not promise_violations(sim.events)
    monkeypatch.undo()
    assert any("held nothing" in v for v in _at(promise_violations(sim.events), con))


# ---------------------------------------------------------------------------------------------------------------------
# Fix 6 (review of round 2): the Checker resolves the turn from the line, never from what the answer cites
# ---------------------------------------------------------------------------------------------------------------------

def _unheld_run(tmp_path, name, says="I'll expect that remedy by bedtime tomorrow, then."):
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()},
                       answers_by_line={SHAPE_LINE: {"says": says}, PLAIN: {"says": "Slowly."}})
    sim, check, me, other = _living_pair(tmp_path, mind, name)
    _, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    reply, m = _answer_reply(sim, events, me, other, SHAPE_LINE)
    unheld, = [e for e in events if e.kind == "unheld"]
    _, plain_events = _say(sim, check, me, other, PLAIN, mind)
    plain, _ = _answer_reply(sim, plain_events, me, other, PLAIN)
    assert not promise_violations(sim.events) and not log_violations(sim.events)
    return sim, unheld, m, reply, plain


def test_forged_logs_fail_the_checker_and_go_quiet_under_153(tmp_path, monkeypatch, no_engine_155):
    sim, unheld, m, reply, plain = _unheld_run(tmp_path, "forge")

    def caught(forge, needle, at):
        with monkeypatch.context() as mp:
            forge(mp)
            found = promise_violations(sim.events)
            assert _at(found, at) and (needle is None or any(needle in v for v in found)), (needle, found)
            assert not log_violations(sim.events)  # a well-formed log: only the Checker's provenance rule finds it
            _restore_153(mp)
            assert not promise_violations(sim.events)

    # the unheld parent stripped from the answer (the review stripped p3's three)
    # (round 8: the closed world names the answer off the turn's shape, whatever replaced its `unheld` parent)
    caught(lambda mp: mp.setattr(m, "parents", [p for p in m.parents if p != unheld.id]), "held nothing", m)
    # the citation swapped for another event
    caught(lambda mp: mp.setattr(m, "parents", [m.parents[0], unheld.id - 1]), "held nothing", m)
    # an answer to a line that held something cites the other line's unheld
    pm = sim.events[plain.parents[0]]
    caught(lambda mp: mp.setattr(pm, "parents", [*pm.parents, unheld.id]), "held nothing", pm)
    # another reason's fallback words, marked held
    caught(lambda mp: mp.setitem(reply.data, "says", UNHELD_SAY["bring"]), "not said in the engine's words", reply)
    # the mind's words, with or without the marker
    caught(lambda mp: mp.setitem(reply.data, "says", "I'll expect that remedy by bedtime tomorrow, then."),
           "not said in the engine's words", reply)
    caught(lambda mp: mp.delitem(reply.data, "held"), "not said in the engine's words", reply)
    # a held marker on a reply to a line that held something
    caught(lambda mp: mp.setitem(plain.data, "held", "unheld"), "answers no line that held nothing", plain)
    caught(lambda mp: (mp.setitem(plain.data, "held", "unheld"), mp.setitem(plain.data, "says", UNHELD_SAY["shape"])),
           "answers no line that held nothing", plain)


def test_p3_like_answers_with_stripped_parents_are_still_resolved(tmp_path, monkeypatch, no_engine_155):
    """The review's p3 forgery, on a log 154 wrote: strip the unheld parent and the mind's words in place of the engine's
    together; the line's own `unheld` still finds the turn."""
    sim, unheld, m, reply, _ = _unheld_run(tmp_path, "p3forge")
    monkeypatch.setattr(m, "parents", [m.parents[0]])
    monkeypatch.setitem(reply.data, "says", "I'll expect that remedy by bedtime tomorrow, then.")
    monkeypatch.delitem(reply.data, "held")
    found = promise_violations(sim.events)
    assert any(f"event {m.id}:" in v for v in found) and any(f"event {reply.id}:" in v for v in found)


# ---------------------------------------------------------------------------------------------------------------------
# Fix 3 (review of round 3, A): a line that also asks or promises a second thing holds neither, by its reading's own
# typed `also`, never by the engine's reading of the words; say-back worlds only
# ---------------------------------------------------------------------------------------------------------------------

def test_also_field_prompt_schema_parse_and_seam(monkeypatch):
    where = I.places("Mira Dunne", "Tod Harrow")
    base = dict(CHAT_READ)
    schema, legacy = I.interpret_schema(where), I.interpret_schema(where, legacy=True)
    assert schema["required"] == [*I.FIELDS, "also"] and schema["properties"]["also"]["enum"] == ["nothing", "more"]
    assert legacy["required"] == list(I.FIELDS)  # a legacy reader (no say-back) is never asked
    assert I.interpret_schema(where, deals=True)["required"][-1] == "also"
    args = ("Mira Dunne", "Tod Harrow", P1_LINE, [], [], "Day 2, 14:20", where, 14)
    p, pl = I.interpret_prompt(*args), I.interpret_prompt(*args, legacy=True)
    assert '"sure":"clear|unsure","also":"nothing|more"}' in p and p.endswith(I.ALSO_RULE)
    assert '"also"' not in pl and "\nalso:" not in pl
    # a missing field reads as "nothing": left out of the reading (old logs, legacy readers, stubs and probes)
    assert I.interpret_read(base, where) == base and SW.tw_mixed(base) is False
    assert I.interpret_read(more(base), where) == more(base)
    assert I.interpret_read({**base, "also": "maybe"}, where) is None
    assert I.interpret_read(more(base), where, legacy=True) is None
    pd = I.interpret_prompt(*args, deals=True)
    monkeypatch.setattr(I, "ALSO", None)  # 153: prompt, schema and parse as before
    assert I.interpret_schema(where)["required"] == list(I.FIELDS)
    assert I.interpret_prompt(*args) == p.replace(',"also":"nothing|more"', "").replace(I.ALSO_RULE, "")
    assert I.interpret_prompt(*args, deals=True) == pd.replace(',"also":"nothing|more"', "").replace(I.ALSO_RULE, "")
    assert I.interpret_prompt(*args, legacy=True) == pl
    assert I.interpret_read(more(base), where) is None and I.interpret_read(base, where) == base


CHAT_READ = dict(TW_CHAT)


@pytest.mark.parametrize("read,mixed", [
    (more(_deal_read("promises", by="speaker", what="food", count="2")), True),
    (more(_deal_read("proposes", by="both", what="meeting")), True),
    (more(_deal_read("proposes", by="listener", what="visit")), True),
    (more(_deal_read("proposes", by="listener", what="food")), True),
    ({**more(_deal_read("promises", by="speaker", what="food")), "sure": "unsure"}, False),  # told "unsure" first
    # review of round 5: an ask, a gift, a sale, a buy or a trade with something more holds nothing either
    (more(_deal_read("asks", by="listener", what="food")), True),
    (more(_deal_read("gives", by="speaker", what="food")), True),
    (more(_dd_read("offers_sale", count="2", price="4")), True),
    (more(_dd_read("offers_buy", by="listener", what="tools", price="3")), True),
    (more(_dd_read("offers_trade", back_what="tools", back_count="1")), True),
    ({**more(_dd_read("offers_sale", count="2", price="4")), "sure": "unsure"}, False),
    (more(_deal_read("tells", by="speaker", what="nothing")), False),
    (more(_deal_read("answers", by="speaker", what="nothing")), False),
    (more(CHAT_READ), False),
    ({**_deal_read("promises", by="speaker", what="food"), "also": "nothing"}, False),
    (_deal_read("promises", by="speaker", what="food"), False),  # no field: nothing more
    ({}, False), (None, False),
])
def test_tw_mixed_reads_only_the_reading(read, mixed, monkeypatch):
    assert SW.tw_mixed(read) is mixed
    monkeypatch.setattr(I, "ALSO", None)
    assert SW.tw_mixed(read) is False


@pytest.mark.parametrize("old", [False, True])
def test_p1_meeting_half_holds_neither_half(tmp_path, monkeypatch, old, no_engine_155):
    if old:
        _restore_153(monkeypatch)
    says = "That is very kind of you. I will meet you at the plaza tomorrow at 9."
    mind = _p1_mind(says)
    sim, check, me, other = _living_pair(tmp_path, mind, "p1")
    ans, events = _say(sim, check, me, other, P1_LINE, mind)
    unheld = [e for e in events if e.kind == "unheld"]
    reply, m = _answer_reply(sim, events, me, other, P1_LINE)
    read, = [e for e in events if e.kind == "mind_interpret" and e.data["attempt"] == 14]
    if old:
        assert "also" not in read.data["read"] and '"also"' not in read.mind["raw_output"]
        assert not unheld and "actions" in (ans.view.get("declare") or {})
        assert [e for e in events if e.kind == "contract"]  # 153 booked the meeting half
        _assert_said(sim, me, other, reply, m, says, says, held=False)
    else:
        assert read.data["read"]["also"] == "more"
        assert [u.data["why"] for u in unheld] == [TW_MIXED_WHY]
        assert "actions" not in (ans.view.get("declare") or {})
        assert UNHELD_ANSWER[TW_MIXED_WHY].strip() in ans.prompt
        assert "agenda" not in ans.view
        assert not [e for e in events if e.kind == "contract"]
        _assert_said(sim, me, other, reply, m, says, UNHELD_SAY[TW_MIXED_WHY], held=True)
    _end_clean(sim)


def _goods_half():
    """Review of round 2: the unchanged p1 line read as its goods half."""
    rd = _deal_read("promises", by="speaker", what="food", count="2", quote="I will bring you 2 food for your family.")
    rd.update(day="tomorrow", hour="9", where="the plaza")
    return rd


@pytest.mark.parametrize("old", [False, True])
def test_p1_goods_half_reading_holds_neither_half(tmp_path, monkeypatch, old):
    if old:
        _restore_153(monkeypatch)
    mind = _p1_mind("Two food would help.", read=more(_goods_half()))
    sim, check, me, other = _living_pair(tmp_path, mind, "p1goods")
    _, events = _say(sim, check, me, other, P1_LINE, mind, answered=not old)  # 153 said the say-back question instead
    asks = [e for e in events if e.kind == "ask" and e.data.get("action") == "sayback"]
    if old:
        ask, = asks
        assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": "Yes."}]) == []
        con, = [e for e in sim.events if e.kind == "contract" and e.data.get("said") == P1_LINE]
        assert con.data["clauses"][0]["what"] == {"food": 2} and con.data["confirmed"]
    else:
        assert not asks and [u.data["why"] for u in events if u.kind == "unheld"] == [TW_MIXED_WHY]
        assert not [e for e in sim.events if e.kind == "contract" and e.data.get("said") == P1_LINE]
    _end_clean(sim)


VISIT_AND_GOODS = "Can you come at 9 tomorrow? I'll bring you 2 food."
MEET_PAY = "Want to meet at the plaza tomorrow morning at 9? I'll pay you 2 coins."
MEET_WOOD = "Want to meet at the plaza tomorrow morning at 9? I'll bring you 2 pieces of wood."
MEET_FRIEND = "Want to meet at the plaza tomorrow morning at 9? I'll bring a friend, can you come and bring 2 food?"
AFTER_BOB = "I'll bring you 2 food at the plaza tomorrow at 9 after my meeting with Bob."


def _meet9(quote):
    rd = _deal_read("proposes", by="both", what="meeting", quote=quote)
    rd.update(day="tomorrow", hour="9", where="the plaza")
    return rd


def _visit9(quote):
    rd = _deal_read("proposes", by="listener", what="visit", quote=quote)
    rd.update(day="tomorrow", hour="9", where=NO_PLACE)
    return rd


def _goods9(quote, by="speaker", act="promises", where="the plaza"):
    rd = _deal_read(act, by=by, what="food", count="2", quote=quote)
    rd.update(day="tomorrow", hour="9", where=where)
    return rd


@pytest.mark.parametrize("line,read,words", [
    # review of round 3, #1: either half of a two-part line, whichever the reader picked, books nothing
    (VISIT_AND_GOODS, _visit9("Can you come at 9 tomorrow?"), TW_MIXED_WHY),
    (VISIT_AND_GOODS, _goods9("I'll bring you 2 food.", where=NO_PLACE), TW_MIXED_WHY),
    # review of round 3, #2: goods the old word list missed
    (MEET_PAY, _meet9("Want to meet at the plaza tomorrow morning at 9?"), TW_MIXED_WHY),
    (MEET_WOOD, _meet9("Want to meet at the plaza tomorrow morning at 9?"), TW_MIXED_WHY),
    # review of round 3, #3: a delivery request read from a line that also proposes a meeting
    (MEET_FRIEND, _goods9("can you come and bring 2 food?", by="listener", act="proposes"), "bring"),
])
def test_a_line_read_as_asking_something_more_holds_nothing_on_every_route(tmp_path, line, read, words, no_engine_155):
    mind = Mind154(interprets={line: more(read)}, answers_by_line={line: {"says": "See you there, and thanks!"}})
    sim, check, me, other = _living_pair(tmp_path, mind, "more")
    ans, events = _say(sim, check, me, other, line, mind)
    assert [u.data["why"] for u in events if u.kind == "unheld"] == [TW_MIXED_WHY]
    assert not [e for e in events if e.kind in ("contract", "declared", "mind_decide")]
    assert not [e for e in events if e.kind == "ask" and e.data.get("action") == "sayback"]
    assert "actions" not in (ans.view.get("declare") or {}) and "agenda" not in ans.view
    reply, m = _answer_reply(sim, events, me, other, line)
    _assert_said(sim, me, other, reply, m, "See you there, and thanks!", UNHELD_SAY[words], held=True)
    _end_clean(sim)


@pytest.mark.parametrize("old", [False, True])
def test_one_thing_with_a_meeting_in_its_words_is_still_held(tmp_path, monkeypatch, old):
    """Review of round 3, #1: the word list refused this own promise for "meeting"; its reader says nothing more."""
    if old:
        _restore_153(monkeypatch)
    read = {**_goods9("I'll bring you 2 food at the plaza tomorrow at 9"), "also": "nothing"}
    mind = Mind154(interprets={AFTER_BOB: read})
    sim, check, me, other = _living_pair(tmp_path, mind, "bob")
    _, events = _say(sim, check, me, other, AFTER_BOB, mind, answered=False)  # the say-back question is the answer
    ask, = [e for e in events if e.kind == "ask" and e.data.get("action") == "sayback"]
    assert not [e for e in events if e.kind == "unheld"]
    assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": "Yes."}]) == []
    con, = [e for e in sim.events if e.kind == "contract" and e.data.get("said") == AFTER_BOB]
    assert con.data["clauses"][0]["what"] == {"food": 2} and con.parents[2] == ask.id
    _end_clean(sim)


def _bridge_meeting(line):
    rd = promise("meeting", where="the market", day="tomorrow", hour="12")
    return {**rd, "act": "proposes", "by": "both", "quote": line}


MIXED_BRIDGE = "Let's meet at the market tomorrow at noon, I'll bring you 2 coin."


def _bridge(read, unified=False):
    """The bridge's world (say-back on, declarations off), its reader asked under the schema in force."""
    sim = world(read, unified=unified)
    sim.mind = AskedReader([read, *([CHAT_READ] * 40)])
    return sim


@pytest.mark.parametrize("read", ["meeting", "goods"])
@pytest.mark.parametrize("old", [False, True])
def test_mixed_line_without_declarations_holds_neither_half(monkeypatch, old, read):
    """Say-back on, declarations off: a meeting read is echoed back for a yes, and a goods read too; neither now."""
    if old:
        _restore_153(monkeypatch)
    rd = _bridge_meeting(MIXED_BRIDGE) if read == "meeting" else {**COIN, "quote": "I'll bring you 2 coin"}
    sim = _bridge(more(rd))
    assert not sim._talk_params()["declare"]
    events = step(sim, MIXED_BRIDGE)
    if old:
        ask, = of(events, "ask")
        con, = of(step(sim, "yes"), "contract")
        assert con.data["said"] == MIXED_BRIDGE
    else:
        unheld, = of(events, "unheld")
        assert unheld.data["why"] == TW_MIXED_WHY and not of(events, "ask") and not drafts(sim)
        step(sim, "yes")
        assert not of(sim.events, "contract")
    assert not promise_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def _step1_run(read):
    """Two-way step 1 (no say-back): an own promise booked at once from its legacy reading; then one off the map."""
    off = promise("food", where=SW.OFF_LIST, day="tomorrow", hour="9", quote="I will bring you 1 food")
    sim, me, t = pair(Reader([read, off]))
    for text in ("Let's meet at the plaza at 9 tomorrow, and I will bring you 1 food.", "I'll bring 1 food to the river."):
        n = len(sim.events)
        sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": text}])
        while not any(e.kind == "mind_interpret" and e.data.get("attempt") == 14 for e in sim.events[n:]):
            sim.step([])
    for _ in range(8):
        sim.step([])
    return sim


def test_without_sayback_a_mixed_line_keeps_153s_rule_byte_for_byte(monkeypatch):
    """Scope (Level-2 decision, review of round 3): mixed is a say-back reading's field; a world without say-back asks
    its legacy reader no `also` and keeps 153's rule for such a line (its own promise is booked as read), and nothing
    of 154's guards is half-applied there (no occasion is marked, no answer is reworded): its log is 153's, byte for
    byte."""
    read = promise("food", where="the plaza", day="tomorrow", hour="9", quote="I will bring you 1 food")
    new = _step1_run(read)
    assert not new._talk_params()["sayback"]
    assert of(new.events, "contract") and [u.data["why"] for u in of(new.events, "unheld")] == ["place"]
    assert not [e for e in new.events if e.kind == "reply" and "held" in e.data]
    assert not any('"also"' in r.prompt for r in new.mind.reqs if r.kind == "interpret")
    assert not promise_violations(new.events)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        old = _step1_run(read)
        assert not promise_violations(new.events)
    assert [e.to_json() for e in new.events] == [e.to_json() for e in old.events]


def _forge_more(sim, text, also="more"):
    """Forge the reading of the line `text` to say the line asked or promised something more (`also`), in its raw
    output and its recorded reading alike, as a reader asked under 154's schema would have written it."""
    m, = [e for e in sim.events if e.kind == "mind_interpret" and e.data.get("attempt") == 14
          and sim.events[e.data["line"]].data.get("text") == text]
    raw = json.loads(m.mind["raw_output"])
    raw["also"] = also
    m.mind["raw_output"] = json.dumps(raw)
    m.data["read"] = {**m.data["read"], "also": also}
    return m


def test_checker_rejects_a_mixed_unheld_whose_reading_says_nothing_more(tmp_path):
    mind = _p1_mind()
    sim, check, me, other = _living_pair(tmp_path, mind, "forge")
    _say(sim, check, me, other, P1_LINE, mind)
    u = next(e for e in sim.events if e.kind == "unheld" and e.data["why"] == TW_MIXED_WHY)
    assert not promise_violations(sim.events)
    _forge_more(sim, P1_LINE, "nothing")
    assert any(f"event {u.id}: unheld" in v for v in promise_violations(sim.events))


def test_checker_rejects_a_later_reason_for_a_reading_that_said_more(tmp_path, monkeypatch):
    """A mixed reading is unheld before any draft: a slot, shape or duplicate reason for it is a violation."""
    mind = _p1_mind()
    sim, check, me, other = _living_pair(tmp_path, mind, "later")
    _say(sim, check, me, other, P1_LINE, mind)
    u = next(e for e in sim.events if e.kind == "unheld" and e.data["why"] == TW_MIXED_WHY)
    for why in ("shape", "place", "duplicate", "goods", "count"):
        with monkeypatch.context() as mp:
            mp.setitem(u.data, "why", why)
            assert any(f"event {u.id}: unheld" in v for v in promise_violations(sim.events)), why


def test_checker_fails_a_meeting_booked_from_a_mixed_line(tmp_path, monkeypatch):
    """Review of round 1 (p1 event 1049): a meeting booked from a line its reader says also promised goods is a
    violation under 154 and passes with the seam restored, as 153 booked it."""
    _restore_153(monkeypatch)
    mind = _p1_mind()
    sim, check, me, other = _living_pair(tmp_path, mind, "forge-contract")
    _say(sim, check, me, other, P1_LINE, mind)
    con, = [e for e in sim.events if e.kind == "contract" and e.data.get("said") == P1_LINE]
    assert "declared" in con.data and con.data["clauses"][0]["kind"] == "come"
    assert not promise_violations(sim.events) and not declared_violations(sim.events)  # 153's rules: quiet
    _forge_more(sim, P1_LINE)  # as 154's reader would have said it
    monkeypatch.undo()  # Engine 154's rules on that log
    assert any(f"event {con.id}:" in v for v in promise_violations(sim.events))
    assert any(f"event {con.id}:" in v for v in declared_violations(sim.events))


def test_checker_fails_the_goods_half_booked_from_a_mixed_line(tmp_path, monkeypatch):
    """Review of round 2: the goods half of the unchanged p1 line, said back and confirmed, passed the Checker."""
    _restore_153(monkeypatch)
    mind = _p1_mind("Two food would help.", read=more(_goods_half()))
    sim, check, me, other = _living_pair(tmp_path, mind, "forge-goods")
    _say(sim, check, me, other, P1_LINE, mind, answered=False)
    assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": "Yes."}]) == []
    con, = [e for e in sim.events if e.kind == "contract" and e.data.get("said") == P1_LINE]
    ask, = [e for e in sim.events if e.kind == "ask" and e.data.get("action") == "sayback"]
    assert not promise_violations(sim.events)
    _forge_more(sim, P1_LINE)
    monkeypatch.undo()
    found = promise_violations(sim.events)
    assert any(f"event {con.id}: say-back without a live draft" in v for v in found)
    assert any(f"event {ask.id}: a say-back ask from a line that also asked" in v for v in found)


@pytest.mark.parametrize("read", ["meeting", "goods"])
def test_checker_fails_either_half_booked_without_declarations(monkeypatch, read):
    _restore_153(monkeypatch)
    rd = _bridge_meeting(MIXED_BRIDGE) if read == "meeting" else {**COIN, "quote": "I'll bring you 2 coin"}
    sim = _bridge(more(rd))
    step(sim, MIXED_BRIDGE)
    con, = of(step(sim, "yes"), "contract")
    assert not promise_violations(sim.events)
    _forge_more(sim, MIXED_BRIDGE)
    monkeypatch.undo()
    assert any(f"event {con.id}:" in v for v in promise_violations(sim.events))


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 3, B: the Checker validates the whole answer and reply chain of a line that held nothing
# ---------------------------------------------------------------------------------------------------------------------

SURE = "Sure, I'll be there."


@pytest.mark.parametrize("forge", ["swap parents", "reparent answer", "duplicate parent", "reparent reply",
                                   "reply cites the unheld", "answer by another"])
def test_forged_affirmative_replies_fail_the_checker_and_go_quiet_under_153(tmp_path, monkeypatch, forge, no_engine_155):
    """Review of round 3, #4: each reshaped chain with "Sure, I'll be there." restored (and `held` removed) passed
    Checker.after(), promise_violations() and log_violations(). A malformed chain is never an ordinary turn."""
    mind = Mind154(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": SURE}})
    sim, check, me, other = _living_pair(tmp_path, mind, "chain")
    _, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    reply, m = _answer_reply(sim, events, me, other, SHAPE_LINE)
    sid, uid = m.parents
    assert sim.events[uid].kind == "unheld" and reply.data["says"] == UNHELD_SAY["shape"]
    assert not promise_violations(sim.events)
    monkeypatch.delitem(reply.data, "held")
    monkeypatch.setitem(reply.data, "says", SURE)
    if forge == "swap parents":
        monkeypatch.setattr(m, "parents", [uid, sid])
    elif forge == "reparent answer":
        monkeypatch.setattr(m, "parents", [uid])
    elif forge == "duplicate parent":
        monkeypatch.setattr(m, "parents", [sid, uid, uid])
    elif forge == "reparent reply":
        monkeypatch.setattr(reply, "parents", [sid])
    elif forge == "reply cites the unheld":
        monkeypatch.setattr(reply, "parents", [m.id, uid])
    else:  # the answer and its reply given to someone else, who never heard the line
        third = next(a for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
        monkeypatch.setattr(m, "actor", third["id"])
        monkeypatch.setattr(reply, "actor", third["id"])
    found = promise_violations(sim.events)
    assert found and all("event" in v for v in found)
    assert any(f"event {m.id}:" in v or f"event {reply.id}:" in v for v in found), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim.events)  # 153's verdict on the same log


def test_a_forged_duplicate_reason_with_its_words_fails_the_checker(tmp_path, monkeypatch):
    """The review's "reason" forgery: the unheld reason and the reply rewritten together to "duplicate", where nothing
    was ever booked between the two."""
    mind = Mind154(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": SURE}})
    sim, check, me, other = _living_pair(tmp_path, mind, "reason")
    _, events = _say(sim, check, me, other, SHAPE_LINE, mind)
    reply, m = _answer_reply(sim, events, me, other, SHAPE_LINE)
    u = sim.events[m.parents[1]]
    assert not [e for e in sim.events if e.kind == "contract" and set(e.data["parties"]) == {me["id"], other["id"]}]
    monkeypatch.setitem(u.data, "why", "duplicate")
    monkeypatch.setitem(reply.data, "says", UNHELD_SAY["duplicate"])
    assert any(f"event {u.id}: a duplicate with nothing booked" in v for v in promise_violations(sim.events))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim.events)


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 3, C: every engine refusal line is true for every cause of its reason
# ---------------------------------------------------------------------------------------------------------------------

def _bridge_said(sim, line, rounds=6):
    """Say `line` in the bridge world (unified), and return its `unheld` and the reply that answers it."""
    events = step(sim, line)
    for _ in range(rounds):
        events += step(sim)
    said, = [e for e in events if e.kind == "said" and e.data.get("text") == line]
    unheld, = [e for e in events if e.kind == "unheld" and e.data.get("line") == said.id]
    replies = [e for e in events if e.kind == "reply" and sim.events[e.parents[0]].kind == "mind_answer"
               and sim.events[e.parents[0]].parents[:1] == [said.id]]
    return unheld, replies


COME_SEE = "Come and see me at the market tomorrow at noon."


def test_duplicate_words_are_true_when_the_villager_is_the_sole_debtor(no_engine_155):
    """Review of round 3, #5: "You already gave me your word on that" was said where the villager itself owed it."""
    visit = {**promise("visit", where="the market", day="tomorrow", hour="12"), "act": "proposes", "by": "listener",
             "quote": COME_SEE}
    sim = world(visit, unified=True)
    sim.mind = AskedReader([visit, visit, *([CHAT_READ] * 40)])
    step(sim, COME_SEE)
    con, = of(step(sim, "yes"), "contract")
    assert {c["by"] for c in con.data["clauses"]} == {1}  # the villager is the sole debtor
    unheld, replies = _bridge_said(sim, COME_SEE)
    assert unheld.data["why"] == "duplicate" and replies
    for r in replies:
        assert r.data["says"] == UNHELD_SAY["duplicate"] == "That's already promised between us; nothing new is set."
    assert not promise_violations(sim.events)


@pytest.mark.parametrize("line,where", [("Let's meet tomorrow at noon.", NO_PLACE),  # review of round 3, #5
                                        ("Let's meet at the river tomorrow at noon.", SW.OFF_LIST)])
def test_place_words_are_true_with_no_place_or_one_off_the_list(line, where, no_engine_155):
    read = {**_bridge_meeting(line), "where": where}
    sim = world(read, unified=True)
    sim.mind = AskedReader([read, *([CHAT_READ] * 40)])
    unheld, replies = _bridge_said(sim, line)
    assert unheld.data["why"] == "place" and replies
    for r in replies:
        assert r.data["says"] == UNHELD_SAY["place"] and "isn't one" not in r.data["says"]
    assert not promise_violations(sim.events)


def test_every_reasons_causes_are_covered_by_neutral_words():
    """Each reason, and the sides its causes fall on (sim_twoway's UNHELD_SAY comment)."""
    neutral = {"duplicate": "between us", "place": "a place in the village we both know",
               "asleep": "can't be set for that time", "away": "can't be set for that time", "goods": "anyone",
               "count": "no more than can be promised", "bring": "I'm not promising anything",
               "terms": "Name the day, the hour and the place"}
    for why, words in neutral.items():
        assert words in UNHELD_SAY[why], why
    assert UNHELD_SAY["asleep"] == UNHELD_SAY["away"]  # by the day, either party's span can be the short one


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 3, D and E: no rollback leak in D7's vocabulary; a say-back ask's window checked where it is asked
# ---------------------------------------------------------------------------------------------------------------------

MAIN_TW_WHY = ("unsure", "terms", "shape", "request", "busy", "duplicate", "repayment", "place", "day", "past", "late",
               "asleep", "away", "count", "goods", "released")


def test_d7_slot_refusals_are_mains_under_154_and_the_fixture(tmp_path, monkeypatch):
    assert tuple(TW_WHY) == MAIN_TW_WHY and TW_MIXED_WHY not in TW_WHY
    s = probe(tmp_path, monkeypatch, VISIT_READ, output={"action": "bogus"})
    e, = [x for x in s.events if x.kind == "declared"]
    assert not declared_violations(s.events)
    monkeypatch.setitem(e.data, "refused", "slot:mixed")
    assert any(f"event {e.id}: D7 unknown refusal" in v for v in declared_violations(s.events))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert any(f"event {e.id}: D7 unknown refusal" in v for v in declared_violations(s.events))


def test_checker_holds_a_sayback_ask_to_its_window_where_it_is_asked(monkeypatch):
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    assert not promise_violations(sim.events)
    monkeypatch.setitem(ask.data, "until", ask.data["until"] + 200)
    assert any(f"event {ask.id}: a say-back ask that doesn't stand exactly its window" in v
               for v in promise_violations(sim.events))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim.events)  # 153 checked the window only when a contract booked


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 4: an unheld turn takes on no relay; the answer and its reply are checked both ways; a say-back ask's
# provenance and reading are checked where it is asked; every refusal line is true for every cause of its reason
# ---------------------------------------------------------------------------------------------------------------------

def _relay_line(sim, me, other, kind):
    """The review's two relay lines (seed 31, tick 52), each read as a sure thing that also asks something more."""
    name = next(a["name"] for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
    if kind == "meet":
        line = f"Tell {name} to come find me. Can we meet at the plaza tomorrow at 9?"
        return name, line, more(_meet9("Can we meet at the plaza tomorrow at 9?"))
    line = f"Can you bring me 2 food tomorrow at noon and tell {name} to come find me?"
    return name, line, more(_dd_read("proposes", what="food", count="2", by="listener", day="tomorrow", hour="12",
                                     quote="Can you bring me 2 food tomorrow at noon"))


@pytest.mark.parametrize("kind", ["meet", "bring"])
@pytest.mark.parametrize("old", [False, True])
def test_an_unheld_turn_takes_on_no_relay(tmp_path, monkeypatch, old, kind, no_engine_155):
    """Review of round 4, #1: the refused mixed request said "I'm not promising anything" and still emitted `tell`,
    opened a relay and noted "said I would pass ... on". Under 154 the answer's named `tell` (schema-valid, verbatim in
    its event) takes nothing on; 153 took it."""
    if old:
        _restore_153(monkeypatch)
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, f"relay{kind}")
    name, line, read = _relay_line(sim, me, other, kind)
    mind.interprets[line] = read
    mind.answers_by_line[line] = {"says": "Yes I'll do it.", "tell": name}
    _, events = _say(sim, check, me, other, line, mind)
    reply, m = _answer_reply(sim, events, me, other, line)
    assert m.data.get("tell") and json.loads(m.mind["raw_output"])["tell"] == name  # offered, and asked for verbatim
    tells = [e for e in events if e.kind == "tell" and e.actor == other["id"]]
    noted = [x for x in other["recent"] if "said I would pass" in x]
    if old:
        assert tells and reply.data.get("tell") == tells[0].data["to"] and other.get("relays") and noted
    else:
        assert [e.data["why"] for e in events if e.kind == "unheld"] == [TW_MIXED_WHY]
        assert reply.data.get("held") == "unheld" and "tell" not in reply.data and "tell_no" not in reply.data
        assert not tells and not other.get("relays") and not noted
        assert not [e for e in events if e.kind in ("contract", "ask", "declared") and e.actor == other["id"]]
    _end_clean(sim)


def test_checker_fails_a_relay_taken_on_from_an_unheld_turn(tmp_path, monkeypatch):
    """A log the 153 rules wrote (a shape line that held nothing, its answer's `tell` taken on) is clean under the
    fixture and fails 154's Checker on the reply and on the `tell` it cites; a `tell` added to 154's reply fails too."""
    with monkeypatch.context() as mp:
        _restore_153(mp)
        mind = Mind154()
        sim, check, me, other = _living_pair(tmp_path, mind, "relaychk")
        name = next(a["name"] for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
        line = f"Tell {name} to come find me. {SHAPE_LINE}"
        mind.interprets[line] = _shape_read()
        mind.answers_by_line[line] = {"says": "Sure.", "tell": name}
        _, events = _say(sim, check, me, other, line, mind)
        assert [e.data["why"] for e in events if e.kind == "unheld"] == ["shape"]
        tell, = [e for e in events if e.kind == "tell"]
        assert not promise_violations(sim.events)
    found = promise_violations(sim.events)
    assert any("held nothing" in v for v in _at(found, tell)), found
    sim2, unheld, m, reply, _ = _unheld_run(tmp_path, "relayforge")
    monkeypatch.setitem(reply.data, "tell", 2)
    assert any(f"event {reply.id}: a reply to a line that held nothing" in v for v in promise_violations(sim2.events))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim2.events)


ROUND4_FORGES = ["reply-extra", "reply-reading", "reply-foreign", "reply-without", "replace-parents", "double-reply",
                 "double-answer", "answer-foreign", "reply-foreign-line", "reply-yes", "reply-tell", "reply-next"]


@pytest.mark.parametrize("case", ROUND4_FORGES)
def test_answer_and_reply_are_checked_both_ways(tmp_path, monkeypatch, case, no_engine_155):
    """Review of round 4, #2 (its forges.py, step for step): on a genuine unheld answer, each reshaped reply (parents
    [reading, answer], [reading], [another event, answer], [], the answer reparented to the reading, a second reply or
    answer, the answer and reply by a third villager, a reply by someone else citing the line, an `answer`, `tell` or
    `next` the engine didn't write) with "Sure, I'll be there." restored passed Checker.after(), promise_violations()
    and log_violations(). Each now fails both Checker.after() and promise_violations(); 153's verdict is unchanged."""
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": SURE}})
    sim, check, me, other = _living_pair(tmp_path, mind, "both")
    assert not check.step([{"kind": "act", "action": "say", "target": other["id"], "text": SHAPE_LINE}])
    check.before()
    n = len(sim.events)
    sim.step()
    es = sim.events
    r = next(e for e in es[n:] if e.kind == "reply")
    m = es[r.parents[0]]
    sid, uid = m.parents
    mid = es[uid].parents[1]
    assert es[uid].kind == "unheld" and es[mid].kind == "mind_interpret" and r.data["held"] == "unheld"
    if case.startswith("double-"):
        x = copy.deepcopy(r if case == "double-reply" else m)
        x.id = len(es)
        es.append(x)
    elif case == "reply-yes":
        r.data["answer"] = "yes"
    elif case == "reply-tell":
        r.data["tell"] = next(a["id"] for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
    elif case == "reply-next":
        r.data["next"] = "leave" if r.data["next"] != "leave" else "stay"
    else:
        r.data.pop("held")
        r.data["says"] = SURE
        third = next(a["id"] for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
        if case == "reply-extra":
            r.parents = [mid, m.id]
        elif case == "reply-reading":
            r.parents = [mid]
        elif case == "reply-foreign":
            r.parents = [sid - 1, m.id]
        elif case == "reply-without":
            r.parents = []
        elif case == "replace-parents":
            m.parents = [mid]
        elif case == "answer-foreign":
            m.actor = r.actor = third
            m.parents = [sid]
        elif case == "reply-foreign-line":
            r.actor = third
            r.parents = [sid]
    found = promise_violations(es)
    assert any(f"event {m.id}:" in v or f"event {r.id}:" in v or f"event {len(es) - 1}:" in v for v in found), found
    assert any(v.split(": ", 1)[1] in found for v in check.after()), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(es)  # 153's verdict on the same log


def _ask_run(unified):
    sim = world(unified=unified)
    events = step(sim, LINE)
    ask, = of(events, "ask")
    assert not promise_violations(sim.events)
    return sim, ask


@pytest.mark.parametrize("case", ["recorded-and-raw-more", "swap", "mid-only", "invalid", "raw-more", "raw-invalid",
                                  "recorded-only-more", "reply-reparented"])
@pytest.mark.parametrize("unified", [False, True])
def test_a_sayback_ask_is_checked_where_it_is_asked(monkeypatch, unified, case):
    """Review of round 4, #3: `also` "more" forged into both the recorded reading and the raw output, with the ask's
    first two parents swapped, passed with acts on or off; with acts off an invalid `also` and a raw/recorded
    disagreement passed too. The ask's parents are exactly [line, reading, question], and its reading is reparsed from
    its raw output, in say-back worlds whatever acts is."""
    sim, ask = _ask_run(unified)
    sid, mid, rid = ask.parents
    m = sim.events[mid]
    raw = json.loads(m.mind["raw_output"])
    val = "wrong" if "invalid" in case else "more"
    if case in ("recorded-and-raw-more", "swap", "invalid", "raw-more", "raw-invalid"):
        monkeypatch.setitem(m.mind, "raw_output", json.dumps(dict(raw, also=val)))
    if case in ("recorded-and-raw-more", "swap", "invalid", "recorded-only-more"):
        monkeypatch.setitem(m.data, "read", {**m.data["read"], "also": val})
    if case == "swap":
        monkeypatch.setattr(ask, "parents", [mid, sid, rid])
    if case == "mid-only":
        monkeypatch.setattr(ask, "parents", [mid])
    if case == "reply-reparented":
        monkeypatch.setattr(sim.events[rid], "parents", [sid])
    found = promise_violations(sim.events)
    assert any(f"event {ask.id}: a say-back ask" in v for v in found), found
    if case in ("invalid", "raw-more", "raw-invalid", "recorded-only-more"):
        assert any(f"event {mid}: a line reading that isn't what its raw output reads as" in v for v in found)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("say-back ask" in v or "line reading" in v for v in promise_violations(sim.events))


def test_a_genuine_sayback_ask_passes_the_stricter_check(monkeypatch):
    for unified in (False, True):
        sim, ask = _ask_run(unified)
        while drafts(sim):
            step(sim)
        assert not promise_violations(sim.events)


# Each reason UNHELD_SAY says, the causes tw_draft gives it for (the bridge world at noon, Day 0: the player's bed 148,
# the villager's 127, contracts' max_days 2 and max_food 3), and the claims its line must not make for any of them.
REASON_CAUSES = [
    ("count", promise("food", count="all", day="tomorrow", hour="12"), "I'll bring you all my food tomorrow at 12", {}),
    ("count", promise("food", count="9", day="tomorrow", hour="12"), "I'll bring you 9 food tomorrow at 12", {}),
    ("count", {**promise("food", count="9", day="tomorrow", hour="12"), "act": "proposes", "by": "listener"},
     "Can you bring me 9 food tomorrow at 12", {}),
    ("away", promise("food", day="today", hour="23"), "I'll bring you 1 food today at 23", {}),  # the villager's bed
    ("asleep", promise("food", day="tomorrow", hour="3"), "I'll bring you 1 food tomorrow at 3", {}),  # the player's
    ("away", {**promise("visit", day="today", hour="23"), "act": "proposes", "by": "listener"},
     "Come and see me today at 23", {}),  # a proposal: the villager would come
    ("day", promise("food", day="another day", hour="12"), "I'll bring you 1 food next week at 12", {}),
    ("day", promise("food", day="day after tomorrow", hour="12"), "I'll bring you 1 food day after tomorrow at 12",
     {"max_days": 1}),
    ("past", promise("food", day="today", hour="8"), "I'll bring you 1 food today at 8", {}),
    ("late", promise("food", day="today", hour="not said"), "I'll bring you 1 food today", {"late": 1}),
]
FALSE_CLAIMS = ("asleep", "up and about", "too far", "anyone can be held", "hold you to", "your word", "isn't one")


@pytest.mark.parametrize("why,read,text,over", REASON_CAUSES)
def test_every_refusal_line_is_true_for_each_cause_of_its_reason(why, read, text, over):
    """Review of round 4, #4: "it's more than anyone can be held to" for "all my wood" (two in hand, where two would
    have opened an ask), and "one of us won't be up and about then" for a 23:00 both stayed up past. The engine's
    waking spans are its own estimate, so asleep/away say only that nothing can be set for that time."""
    sim = world()
    o, w = sim.state["agents"][0], sim.state["agents"][1]
    now = min(o["sleep_tick"], w["sleep_tick"]) - 3 if over.get("late") else sim.state["tick"]
    cfg = {**sim._contract_params(), **{k: v for k, v in over.items() if k != "late"}}
    got = tw_draft(o, w, read, text, now, now, sim.map["places"], cfg, True, sim._counts(), True)[0]
    assert got == why
    words = UNHELD_SAY[why]
    assert words.startswith("Nothing's set between us from that")
    for bad in FALSE_CLAIMS:
        assert bad not in words.lower(), (why, bad)


def test_the_reviewers_count_and_bedtime_lines_end_to_end(tmp_path, monkeypatch, no_engine_155):
    """Seed 1 with two wood: "all my wood" is refused "count" in words true of it, while "2 wood" opens an ask; seed 31,
    food at the villager's bedtime hour is refused in words that claim no one's sleep."""
    from test_dialogue_deals import DealMind, _meet, _say as _deal_say, _start_world
    for i in ("all", "explicit"):
        with monkeypatch.context() as mp:
            mind = DealMind()
            _, sim, check, me, roles = _start_world(tmp_path / i, mp, mind)
            o = roles["crafter"]
            _meet(sim, check, me, o)
            assert me["inv"]["wood"] == 2 <= sim._contract_params().get("max_wood", 3)
            count = "all" if i == "all" else "2"
            line = f"I'll bring you {'all my' if i == 'all' else count} wood tomorrow at noon."
            mind.interprets[line] = dict(_dd_read("promises", what="wood", count=count, day="tomorrow", hour="12",
                                                  quote=line), also="nothing")
            n = len(sim.events)
            _deal_say(check, o, line)
            assert not check.step()
            got = [e for e in sim.events[n:] if e.kind in ("ask", "unheld", "reply")]
            if i == "all":
                assert [e.data["why"] for e in got if e.kind == "unheld"] == ["count"]
                assert [e.data["says"] for e in got if e.kind == "reply"] == [UNHELD_SAY["count"]]
            else:
                assert [e.kind for e in got] == ["reply", "ask"]
            _end_clean(sim)
    mind = Play153Mind()
    sim, check, me, other = _living_pair(tmp_path, mind, "bed")
    h = (other["sleep_tick"] - 1) // 6
    line = f"I'll bring you 1 food at {h}:00 today."
    mind.interprets[line] = promise("food", day="today", hour=str(h), quote=line)
    _, events = _say(sim, check, me, other, line, mind)
    assert [e.data["why"] for e in events if e.kind == "unheld"] in (["asleep"], ["away"])
    reply, _ = _answer_reply(sim, events, me, other, line)
    assert reply.data["says"] == "Nothing's set between us from that; it can't be set for that time."
    _end_clean(sim)


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 5: a mixed sale, buy, trade, ask or gift executes neither half; a say-back ask is exactly its one
# reconstruction; an answer to a line that held nothing carries no offer, deal or typed gift
# ---------------------------------------------------------------------------------------------------------------------

SALE_NOW = "I'll sell you 2 wood for 4 coin now."
FOOD_NOON = "I'll bring you 1 food tomorrow at noon."
# the review's mixed.py, line for line: each first half and its reading, said with FOOD_NOON after it
MIXED_HALVES = {
    "offers_sale": (SALE_NOW, dict(act="offers_sale", count="2", price="4")),
    "offers_buy": ("I'll buy 1 tool from you for 3 coin now.", dict(act="offers_buy", by="listener", what="tools",
                                                                      price="3")),
    "offers_trade": ("Trade you 1 wood for 1 tool?", dict(act="offers_trade", what="wood", back_what="tools",
                                                          back_count="1")),
    "asks": ("Can you give me 1 food now?", dict(act="asks", what="food", by="listener")),
    "gives": ("Here is 1 food for you.", dict(act="gives", what="food")),
    "promises": (SALE_NOW, dict(act="promises", what="food", day="tomorrow", hour="12", quote=FOOD_NOON)),
}


class AlsoDealMind:
    """test_dialogue_deals' DealMind, asked under the schema in force (as Mind154): with the seam off (153's schema
    has no `also`) its readings say none."""

    def __new__(cls, **kw):
        from test_dialogue_deals import DealMind

        class _Mind(DealMind):
            def decide(self, req):
                r = super().decide(req)
                if req.kind == "interpret" and I.ALSO is None and r.raw_output.startswith("{"):
                    out = json.loads(r.raw_output)
                    out.pop(I.ALSO_FIELD, None)
                    r = MindReply(json.dumps(out, sort_keys=True), r.model, r.sampling, r.finish_reason)
                return r
        return _Mind(**kw)


def _mixed_deal(tmp_path, mp, act):
    """The review's scenario: the farmer player says a two-part line to the crafter, read as `act` with also "more";
    a yes follows wherever an ask then stands for it. The events after the line, and the inventories before/after."""
    from test_dialogue_deals import _meet, _say as _deal_say, _start_world
    first, over = MIXED_HALVES[act]
    over = dict(over)
    rd = _dd_read(over.pop("act"), **{"quote": first, **over})
    line = f"{first} {FOOD_NOON}"
    mind = AlsoDealMind(interprets={line: more(rd)}, yesnos={"Yes.": "yes"})
    _, sim, check, me, roles = _start_world(tmp_path / act, mp, mind, talk_declare=True)
    o = roles["crafter"]
    _meet(sim, check, me, o)
    n, before = len(sim.events), (dict(me["inv"]), dict(o["inv"]))
    _deal_say(check, o, line)
    assert not check.step()
    if sim.state["player"].get("asks"):
        _deal_say(check, o, "Yes.")
    assert not check.step()
    return sim, check, me, o, sim.events[n:], before


MOVES = ("ask", "deal", "receipt", "mind_decide", "contract", "offered")


def _moved(sim, events, me):
    """What the line set going: decisions, asks, deals, gifts (a receipt of the body's give), contracts."""
    return [e.kind for e in events if e.kind in MOVES
            and not (e.kind == "receipt" and (e.actor != me["id"] or e.data.get("action") == "say"))]


@pytest.mark.parametrize("act", list(MIXED_HALVES))
def test_a_mixed_sale_buy_trade_ask_or_gift_executes_neither_half(tmp_path, act, no_engine_155):
    """Review of round 5, #1: in the product's world a sure, actionable reading with also "more" is unheld "mixed"
    before any immediate dispatch: no quote, ask, deal, gift or contract; nothing changes hands; the engine's words
    (UNHELD_SAY["mixed"]), which say nothing changed hands, and the note says so too. Checker-clean, replays."""
    with pytest.MonkeyPatch.context() as mp:
        sim, check, me, o, events, before = _mixed_deal(tmp_path, mp, act)
        assert dict(me["inv"]) == before[0]  # (the crafter's own day goes on: its stall, its meals)
        assert _moved(sim, events, me) == [] and not sim.state["player"].get("asks")
        unheld, = [e for e in events if e.kind == "unheld"]
        assert unheld.data["why"] == TW_MIXED_WHY
        reply, = [e for e in events if e.kind == "reply" and e.actor == o["id"]]
        assert reply.data["says"] == UNHELD_SAY["mixed"] and reply.data["held"] == "unheld"
        assert "nothing has changed hands" in UNHELD_SAY["mixed"] and "nothing changed hands" in UNHELD_ANSWER["mixed"]
        answer = sim.events[reply.parents[0]]
        assert answer.parents == [unheld.data["line"], unheld.id]
        assert set(answer.data) <= {"kind", "filed", "agenda", "tell", "asks", "asks_of"}
        _end_clean(sim)


@pytest.mark.parametrize("act", ["offers_sale", "offers_trade", "asks", "gives"])
def test_with_the_seam_off_a_two_part_deal_line_executes_its_half_as_153_did(tmp_path, act):
    """The 153 contrast (no `also` in 153's schema): the same line's first half is dispatched as main dispatches it."""
    with pytest.MonkeyPatch.context() as mp:
        _restore_153(mp)
        sim, check, me, o, events, before = _mixed_deal(tmp_path, mp, act)
        assert not [e for e in events if e.kind == "unheld"]
        assert _moved(sim, events, me) and dict(me["inv"]) != before[0]
        _end_clean(sim)


@pytest.mark.parametrize("act", ["offers_sale", "offers_trade", "asks", "gives"])
def test_checker_fails_anything_dispatched_from_a_mixed_reading(tmp_path, act):
    """The round 5 engine's log (TW_MIXED_ACTS narrowed back to promises and proposals while it runs: the sale is
    quoted and made, the ask or gift moves food) fails 154's Checker: the decision, ask, deal or gift descends from a
    reading that said more, and the reading was not unheld at once. Under the fixture the same log is clean."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(SW, "TW_MIXED_ACTS", SW.TW_DRAFTS)
        sim, check, me, o, events, before = _mixed_deal(tmp_path, mp, act)
        assert _moved(sim, events, me)
    read = next(e for e in events if e.kind == "mind_interpret" and e.data.get("read", {}).get("also") == "more")
    found = promise_violations(sim.events)
    moved = [e for e in sim.events[read.id:] if e.kind in MOVES and e.kind != "receipt" or e.kind == "receipt"
             and e.data.get("action") != "say" and read.id in e.parents]
    assert f"event {read.id}: a reading that also said something more, not unheld at once: []" in found, found
    assert any(f"from a line whose reading (event {read.id}) also said something more" in v for v in found), found
    assert all(any(v.startswith(f"event {e.id}: `{e.kind}` from a line whose reading") for v in found)
               for e in moved if read.id in e.parents)
    with pytest.MonkeyPatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim.events)


@pytest.mark.parametrize("act,mixed", [("chat", False), ("tells", False), ("answers", False)])
def test_chat_tells_and_answers_are_never_mixed(act, mixed):
    rd = more(_dd_read(act, what="nothing", quote="x"))
    assert SW.tw_mixed(rd) is mixed
    assert all(SW.tw_mixed(more(_dd_read(a, quote="x"))) for a in SW.TW_MIXED_ACTS)


def test_the_also_rule_names_trades_asks_and_gifts_and_legacy_prompts_are_unchanged(monkeypatch):
    where = I.places("Mira A", "Tod B")
    for words in ("offers", "asks for", "hands over", "sale, trade, ask or gift", "besides the one this reading describes",
                  "two sides of one trade are one thing"):
        assert words in I.ALSO_RULE
    wide = I.interpret_prompt("Mira A", "Tod B", "I agree", [], [], "Day 1, 13:20", where, 13, legacy=False, deals=True)
    assert I.ALSO_RULE in wide
    for deals in (True, False):
        legacy = I.interpret_prompt("Mira A", "Tod B", "I agree", [], [], "Day 1, 13:20", where, 13, legacy=True,
                                    deals=deals)
        assert "also" not in legacy.split("\n", 1)[0] and I.ALSO_RULE not in legacy
        with monkeypatch.context() as mp:
            mp.setattr(I, "ALSO", None)
            assert I.interpret_prompt("Mira A", "Tod B", "I agree", [], [], "Day 1, 13:20", where, 13, legacy=True,
                                      deals=deals) == legacy
            assert I.ALSO_RULE not in I.interpret_prompt("Mira A", "Tod B", "I agree", [], [], "Day 1, 13:20", where,
                                                         13, legacy=False, deals=deals)


SAYBACK_FORGES = ["wrong-question", "short-window", "extra-key", "reply-next", "added-unsaid", "reading-actor",
                  "reading-filed"]


@pytest.mark.parametrize("case", SAYBACK_FORGES)
@pytest.mark.parametrize("unified", [False, True])
def test_a_sayback_ask_is_exactly_its_one_reconstruction(monkeypatch, unified, case):
    """Review of round 5, #2 (its checker.py): both question strings changed to "20 food" with the genuine draft kept,
    and `clause` plus `clauses` (the genuine draft under `clauses`, a shortened `clause.due` and `until`), passed with
    acts on and off. The ask's data must equal the one reconstruction (_tw_sayback_ask: question, one clause or two
    and never both, `unsaid`, `until`), and its question reply be exactly the engine's, wherever it is checked."""
    sim = world(unified=unified)
    check = Checker(sim)
    acts = [{"kind": "act", "action": "say", "target": 1, "text": LINE}]
    check.before(acts)
    sim.step(acts)
    ask, = [e for e in sim.events if e.kind == "ask" and e.data["action"] == "sayback"]
    reply = sim.events[ask.parents[2]]
    if case == "wrong-question":
        ask.data["question"] = reply.data["says"] = "Do you mean you'll bring me 20 food tomorrow at noon?"
    elif case == "short-window":
        ask.data["clauses"] = [ask.data["clause"]]
        ask.data["clause"] = dict(ask.data["clause"], due=ask.tick + 1)
        ask.data["until"] = ask.tick + 1
    elif case == "extra-key":
        ask.data["note"] = "x"
    elif case == "reply-next":
        reply.data["next"] = "stay"
    elif case == "added-unsaid":
        assert "unsaid" not in ask.data
        ask.data["unsaid"] = ["hour"]
    elif case == "reading-actor":  # (the review's attack.py: the reading asked of someone else)
        sim.events[ask.parents[1]].actor = 3
    elif case == "reading-filed":
        sim.events[ask.parents[1]].data["filed"] = 1
    want = f"event {ask.id}: a say-back ask that isn't the one its line, reading and question ask"
    assert any(want in v for v in check.after())
    assert want in promise_violations(sim.events)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("say-back ask" in v for v in promise_violations(sim.events))


def test_a_confirmed_ask_is_booked_against_the_same_reconstruction(monkeypatch):
    """_tw_confirmed reads the one reconstruction too: a contract confirmed on a forged question is a violation."""
    for unified in (False, True):
        sim = world(unified=unified)
        ask, = of(step(sim, LINE), "ask")
        reply = sim.events[ask.parents[2]]
        ask.data["question"] = reply.data["says"] = ask.data["question"].replace("2 coin", "20 food")
        acts = [{"kind": "act", "action": "say", "target": 1, "text": "yes"}]
        sim.step(acts)
        con, = [e for e in sim.events if e.kind == "contract"]
        found = promise_violations(sim.events)
        assert any(v.startswith(f"event {con.id}:") for v in found), found
        assert f"event {ask.id}: a say-back ask that isn't the one its line, reading and question ask" in found
        with monkeypatch.context() as mp:  # main reconstructs the question for a booking too: the same verdict there
            _restore_153(mp)
            assert [v for v in promise_violations(sim.events) if v.startswith(f"event {con.id}:")] \
                == [v for v in found if v.startswith(f"event {con.id}:")]


ANSWER_FORGES = {
    "offered-yes": ({"offered": ["yes"]}, {"answer": "yes"}),
    "offered": ({"offered": ["yes", "no"]}, {}),
    "reply-answer": ({}, {"answer": "yes"}),
    "typed-gives": ({"typed": {"offered": ["food", "nothing"], "held": "yes"}}, {"gives": "food"}),
    "typed": ({"typed": {"offered": ["nothing"], "withheld": "undecided"}}, {}),
    "reply-gives": ({}, {"gives": "nothing"}),
    "deal": ({"deal": {"move": "asks_food"}}, {}),
    "declare": ({"declare": {"count": 2}}, {}),
    "trade": ({"trade": {"answer": "yes"}}, {}),
    "kind": ({"kind": "deliberate"}, {}),
    "unknown": ({"extra": 1}, {}),
}


@pytest.mark.parametrize("case", list(ANSWER_FORGES))
def test_an_unheld_answer_and_reply_carry_no_offer_deal_or_gift(tmp_path, monkeypatch, case, no_engine_155):
    """Review of round 5, #3 (its checker.py): `offered=["yes"]` on a genuine unheld answer with `answer="yes"` on its
    reply, and a forged typed offer with `gives="food"`, passed. The answer to a line that held nothing carries only
    what that branch makes (kind, filed, agenda, tell, asks, asks_of), and its reply never an `answer` or `gives`."""
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": SURE}})
    sim, check, me, other = _living_pair(tmp_path, mind, "meta")
    assert not check.step([{"kind": "act", "action": "say", "target": other["id"], "text": SHAPE_LINE}])
    check.before()
    n = len(sim.events)
    sim.step()
    r = next(e for e in sim.events[n:] if e.kind == "reply")
    m = sim.events[r.parents[0]]
    assert r.data["held"] == "unheld" and set(m.data) <= {"kind", "filed", "agenda", "tell", "asks", "asks_of"}
    on_answer, on_reply = ANSWER_FORGES[case]
    m.data.update(copy.deepcopy(on_answer))
    r.data.update(on_reply)
    if "gives" in on_reply:
        m.mind["raw_output"] = json.dumps(dict(json.loads(m.mind["raw_output"]), gives=on_reply["gives"]))
    found = promise_violations(sim.events)
    assert any(v.startswith(f"event {m.id}:") or v.startswith(f"event {r.id}:") for v in found), found
    if on_answer:
        assert any(v.startswith(f"event {m.id}: an answer to a line that held nothing") for v in found), found
    if on_reply:
        assert any(v.startswith(f"event {r.id}: a reply to a line that held nothing") for v in found), found
    assert any(v.split(": ", 1)[1] in found for v in check.after())
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(sim.events)


@pytest.mark.parametrize("case", ["second-reply", "aim-by-reply", "aim-by-line"])
def test_a_second_reply_or_an_aim_cited_through_another_parent_fails(tmp_path, monkeypatch, case, no_engine_155):
    """The review's attack.py: a second reply citing the engine's reply ("Yes, I promise."), and an aim set by a life
    event citing the reply, or the line and the answer, passed promise_violations(). Each fails it now."""
    mind = Play153Mind(interprets={SHAPE_LINE: _shape_read()}, answers_by_line={SHAPE_LINE: {"says": SURE}})
    sim, check, me, other = _living_pair(tmp_path, mind, "attack")
    assert not check.step([{"kind": "act", "action": "say", "target": other["id"], "text": SHAPE_LINE}])
    n = len(sim.events)
    sim.step()
    es = sim.events
    r = next(e for e in es[n:] if e.kind == "reply")
    m = es[r.parents[0]]
    if case == "second-reply":
        x = copy.deepcopy(r)
        x.id, x.parents = len(es), [r.id]
        x.data.pop("held")
        x.data["says"] = "Yes, I promise."
    else:
        x = Event(len(es), r.tick, "life", "rule", r.actor, {"aim": {"who": me["id"], "do": "bring 1 food tomorrow",
                                                                     "since": r.tick}},
                  [r.id] if case == "aim-by-reply" else [m.parents[0], m.id])
    es.append(x)
    assert any("held nothing" in v for v in _at(promise_violations(es), x)), promise_violations(es)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not promise_violations(es)


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 6 (Checker only): an unheld turn authorizes nothing cited directly; one outcome per line, whatever
# the order; a say-back ask is checked for its provenance where it is asked
# ---------------------------------------------------------------------------------------------------------------------

def _say_act(text, target):
    return [{"kind": "act", "action": "say", "target": target, "text": text}]


def _relay_turn(tmp_path, variant, **flags):
    """The review's proof.py (seed 31, tick 53): a relay line that holds nothing ("shape", "unsure" or "mixed"), its
    answer naming whom to tell. Under 154 the turn takes nothing on; returns the line, its answer, reply and `unheld`."""
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, f"r6{variant}", **flags)
    name, line, read = _relay_line(sim, me, other, "meet")
    if variant == "shape":
        line, read = f"Tell {name} to come find me. {SHAPE_LINE}", _shape_read()
    if variant == "unsure":
        read = dict(read, sure="unsure", also="nothing")
    mind.interprets[line] = read
    mind.answers_by_line[line] = {"says": "Yes I will.", "tell": name}
    _, events = _say(sim, check, me, other, line, mind)
    reply, m = _answer_reply(sim, events, me, other, line)
    sid, uid = m.parents
    assert sim.events[uid].kind == "unheld" and reply.data["held"] == "unheld" and not of(events, "tell")
    return sim, check, me, other, sid, m, reply, sim.events[uid]


R6_SOURCES = {"answer": lambda m, r, u: m.id, "reply": lambda m, r, u: r.id, "unheld": lambda m, r, u: u.id}
R6_KINDS = {
    "tell": lambda me, sid, tick: ({"to": 2, "claim": sid, "for": me["id"], "day": tick // TICKS_PER_DAY}, [sid]),
    "contract": lambda me, sid, tick: ({"parties": [me["id"], 2], "with": me["id"], "clauses": []}, []),
    "mind_vow": lambda me, sid, tick: ({"reply": 0}, []),
    "mind_decide": lambda me, sid, tick: ({"with": me["id"], "move": "asks_later"}, []),
    "declared": lambda me, sid, tick: ({"by": 0, "to": me["id"], "line": sid, "act": "come"}, []),
    "intent_set": lambda me, sid, tick: ({"goal": "bring food", "steps": [], "dropped": []}, []),
}


@pytest.mark.parametrize("src", list(R6_SOURCES))
@pytest.mark.parametrize("variant", ["shape", "unsure", "mixed"])
@pytest.mark.parametrize("acts", [True, False])
def test_an_unheld_turn_directly_authorizes_no_relay(tmp_path, monkeypatch, acts, variant, src, no_engine_155):
    """Review of round 6, #1 (its proof.py): after a shape/unsure refusal a `tell` with parents [the unheld turn's
    mind_answer, the line] opened a relay and every check returned []. A `tell` citing the turn's answer, its engine
    reply or the `unheld` itself is a violation, in Checker.after() and promise_violations(), acts on and off; the
    fixture's (main's) verdict has no such rule."""
    flags = {} if acts else {"talk_acts": False, "talk_declare": False}
    sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path, variant, **flags)
    check.before()
    es = sim.events
    p = R6_SOURCES[src](m, reply, unheld)
    tell = Event(len(es), reply.tick, "tell", "rule", other["id"],
                 {"to": 2, "claim": sid, "for": me["id"], "day": reply.tick // TICKS_PER_DAY}, [p, sid])
    es.append(tell)
    found = promise_violations(es)
    assert any("held nothing" in v and f"event {p})" in v for v in _at(found, tell)), found
    assert any("held nothing" in v for v in _at(check.after(), tell))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("held nothing" in v for v in promise_violations(es))


@pytest.mark.parametrize("kind", list(R6_KINDS))
@pytest.mark.parametrize("src", list(R6_SOURCES))
def test_an_unheld_turn_authorizes_no_obligation_or_transfer(tmp_path, monkeypatch, src, kind, no_engine_155):
    """Each obligation-creating event (a contract, relay, vow or bring reading, a delivery decision, a declaration, an
    intention) citing an unheld turn's answer, its reply or its `unheld` fails; a declaration the engine logs refused on
    that turn (the answer's declare menu is empty there) takes nothing on and stays clean."""
    sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path, "shape")
    es = sim.events
    assert not promise_violations(es)
    p = R6_SOURCES[src](m, reply, unheld)
    data, extra = R6_KINDS[kind](me, sid, reply.tick)
    x = Event(len(es), reply.tick, kind, "rule", other["id"], data, [p, *extra])
    es.append(x)
    found = promise_violations(es)
    assert any(v.startswith(f"event {x.id}: ") and "held nothing" in v for v in found), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("held nothing" in v for v in promise_violations(es))
    if kind == "declared":  # (round 8: only as the engine logs it, citing [the answer, its reply], refused)
        x.data["refused"] = "slot:shape"
        assert _at(promise_violations(es), x)
        x.parents = [m.id, reply.id]
        assert not _at(promise_violations(es), x)


LATER_CASES = [(old, variant) for old in (False, True) for variant in ("mixed", "unsure", "shape")
               if not (old and variant == "mixed")]  # (153 has no `also`: its mixed line holds its meeting)


@pytest.mark.parametrize("old,variant", LATER_CASES)
@pytest.mark.parametrize("records", [False, True])
@pytest.mark.parametrize("gap", [1, 2, 5])
def test_a_later_line_never_relays_a_line_that_held_nothing(tmp_path, monkeypatch, old, variant, records, gap):
    """Review of round 12 (Level 2's decision): a line that held nothing is never relayed, on any later turn either.
    After the refused relay line (answered without naming anyone), a later "Will you?" is answered on its own naming
    whom: the tell it would take holds the earlier line (Claims._tell_claim), so the engine refuses it as any tell it
    refuses (the reply's `tell_no` "unheld", no `tell`), and no tell, relay, delivery or note follows; Checker-clean
    every tick and replayed. Under the fixture (153) that follow-up relays the line again (the round-4 counterpart this
    test replaces), and the Checker is quiet."""
    if old:
        _restore_153(monkeypatch)
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, f"later{gap}{records}{variant}{old}", memory_records=records)
    name, line, read = _relay_line(sim, me, other, "meet")
    if variant == "shape":
        line, read = f"Tell {name} to come find me. {SHAPE_LINE}", _shape_read()
    if variant == "unsure":
        read = dict(read, sure="unsure", also="nothing")
    simple = "Will you?"
    mind.interprets = {line: read, simple: dict(TW_CHAT, act="tells", quote=simple, also="nothing")}
    mind.answers_by_line = {line: {"says": "Hm.", "tell": "nobody"},
                            simple: {"says": "Yes, I will pass it on.", "tell": name}}
    n = len(sim.events)
    for tick in range(gap + 5):
        assert check.step(_say_act(line if not tick else simple, other["id"]) if tick in (0, gap) else []) == []
    es = sim.events
    sid = next(e.id for e in es[n:] if e.kind == "said" and e.data["text"] == line)
    u, = of(es[n:], "unheld")
    assert u.data["line"] == sid and u.data["why"] == {"mixed": TW_MIXED_WHY}.get(variant, variant)
    later = next(e for e in es[n:] if e.kind == "said" and e.data["text"] == simple)
    m2, = [e for e in es[later.id:] if e.kind == "mind_answer" and e.parents[0] == later.id]
    r2, = [e for e in es[m2.id:] if e.kind == "reply" and e.parents == [m2.id]]
    assert json.loads(m2.mind["raw_output"])["tell"] == name  # (asked for, verbatim in its event)
    tells = of(es[n:], "tell")
    if old:
        tell, = tells
        assert tell.parents == [r2.id, sid] and tell.data["claim"] == sid and r2.data.get("tell") == tell.data["to"]
        assert other.get("relays") or of(es[n:], "told")
        assert not promise_violations(es)
    else:
        assert not tells and not of(es[n:], "told") and not other.get("relays")
        assert r2.data.get("tell_no") == SW.TW_RELAY_NO == "unheld" and "tell" not in r2.data and "held" not in r2.data
        assert not [x for x in other["recent"] if "said I would pass" in x]
    _end_clean(sim)


def _ask_world(unified):
    """A genuine say-back ask (the bridge world): its Checker, ask, line, reading, question reply and the line's act."""
    sim = world(unified=unified)
    check = Checker(sim)
    acts = _say_act(LINE, 1)
    check.before(acts)
    sim.step(acts)
    ask, = [e for e in sim.events if e.kind == "ask" and e.data["action"] == "sayback"]
    assert check.after() == []
    sid, mid, rid = ask.parents
    return sim, check, ask, sid, mid, rid


@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("unified", [True, False])
def test_an_unheld_beside_a_sayback_ask_is_a_second_outcome(monkeypatch, unified, yes):
    """Review of round 6, #2 (its proof.py): an `unheld` (busy) appended after a genuine say-back ask, citing the same
    line and reading, then a typed yes booked the contract; the Checker was clean, acts on and off. The `unheld` and
    anything else citing that reading (the ask, its question's reply, the confirmed contract) now fail."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    check.before()
    u = Event(len(es), ask.tick, "unheld", "rule", 0, {"to": 1, "why": "busy", "line": sid}, [sid, mid])
    es.append(u)
    want = f"event {u.id}: line {sid} both held nothing (event {u.id}) and has a say-back ask (event {ask.id}): a" \
           f" second outcome"
    assert any(v.endswith(want) for v in check.after())
    if yes:
        found = check.step(_say_act("yes", 1))
        con, = of(es, "contract")
        assert any("held nothing" in v for v in _at(found, con)), found
    else:
        while drafts(sim):
            step(sim)
    assert want in promise_violations(es)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("held nothing" in v or "say-back ask" in v for v in promise_violations(es))


@pytest.mark.parametrize("forge", ["ask", "decision", "booking", "answer"])
def test_a_line_that_held_nothing_gets_no_ask_decision_booking_or_answer_after_it(tmp_path, monkeypatch, forge, no_engine_155):
    """The other order: a genuine `unheld` (a shape line), then a say-back ask, a delivery decision, a direct booking or
    a reading-driven answer appended citing the same line and reading. Each is a second outcome for the line."""
    sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path, "shape")
    es = sim.events
    mid = unheld.parents[1]
    parents = {"ask": [sid, mid, reply.id], "decision": [sid, mid], "booking": [sid, mid], "answer": [sid, mid]}[forge]
    kind = {"ask": "ask", "decision": "mind_decide", "booking": "contract", "answer": "mind_answer"}[forge]
    data = {"action": "sayback", "to": me["id"]} if forge == "ask" else {"with": me["id"], "clauses": []}
    x = Event(len(es), reply.tick, kind, "rule", other["id"], data, parents)
    es.append(x)
    assert any("held nothing" in v and f"line {sid}" in v for v in _at(promise_violations(es), x)), \
        promise_violations(es)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("held nothing" in v for v in promise_violations(es))


@pytest.mark.parametrize("forge", ["second-ask", "decision", "booking", "answer"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_ask_is_its_lines_one_outcome(monkeypatch, unified, forge):
    """A duplicate say-back ask for one reading (the review's provenance.py "second"), or a delivery decision, a direct
    booking or a reading-driven answer beside it, is a violation, acts on and off."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    check.before()
    if forge == "second-ask":
        x = copy.deepcopy(ask)
        x.id = len(es)
    else:
        kind = {"decision": "mind_decide", "booking": "contract", "answer": "mind_answer"}[forge]
        x = Event(len(es), ask.tick, kind, "rule", 1, {"with": 0, "clauses": []}, [sid, mid])
    es.append(x)
    found = promise_violations(es)
    assert any("say-back ask" in v and f"line {sid}" in v for v in _at(found, x)), found
    assert _at(check.after(), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("say-back ask" in v for v in promise_violations(es))


R6_PROVENANCE = ["act", "said", "no-act", "act-parents", "origin", "line-origin", "reading-origin", "reply-origin",
                 "released", "repayment", "reverse"]


@pytest.mark.parametrize("case", R6_PROVENANCE)
@pytest.mark.parametrize("unified", [True, False])
def test_an_unconfirmed_ask_is_held_to_the_players_words(monkeypatch, unified, case):
    """Review of round 6, #3 (its provenance.py): the originating act changed from "2 coin" to "1 food" with the logged
    said, reading, question and ask kept for two coin, or the act removed from the speech's parents, passed through
    expiry, acts on and off. The ask is held where it is asked to what a confirmation is held to (the act's text,
    target and hold, origins, not released) and to the branches before any draft (a repayment, a reversed ask)."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    line = es[sid]
    act = es[line.parents[0]]
    if case == "act":
        act.data["text"] = LINE.replace("2 coin", "1 food")
    elif case == "said":
        line.data["text"] = LINE.replace("2 coin", "1 food")
    elif case == "no-act":
        line.parents = list(act.parents)
    elif case == "act-parents":
        act.parents = []
    elif case == "origin":
        ask.origin = "chance"
    elif case == "line-origin":
        line.origin = "player"
    elif case == "reading-origin":
        es[mid].origin = "rule"
    elif case == "reply-origin":
        es[rid].origin = "mind"
    elif case == "released":  # the hold released before the ask, at the line's tick
        es.insert(sid + 1, Event(sid + 1, line.tick, "release", "player", line.actor, {}, [act.parents[0]]))
        for e in es[sid + 2:]:
            e.id += 1
            e.parents = [q + 1 if q > sid else q for q in e.parents]
            for k in ("line", "ask"):
                if type(e.data.get(k)) is int and e.data[k] > sid:
                    e.data[k] += 1
    elif case in ("repayment", "reverse"):
        text = "I owe you 2 coin. " + LINE if case == "repayment" else "Bring me 2 coin tomorrow at noon at the market."
        line.data["text"] = act.data["text"] = text
    want = f"event {ask.id}: a say-back ask that isn't the one its line, reading and question ask"
    assert want in promise_violations(es), promise_violations(es)
    if case != "released":
        assert any(v.endswith(want) for v in check.after())
        while drafts(sim):  # through expiry: it is never confirmed
            step(sim)
        assert want in promise_violations(sim.events)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("say-back ask" in v for v in promise_violations(sim.events))


@pytest.mark.parametrize("unified", [True, False])
def test_a_genuine_ask_and_unheld_line_stay_clean_under_round_7(tmp_path, unified, no_engine_155):
    """The legitimate counterparts: a genuine say-back ask confirmed, one left to expire, and a genuine unheld turn
    (its refused declaration included) are Checker-clean every tick and replay."""
    for answer in ("yes", None):
        sim, check, ask, sid, mid, rid = _ask_world(unified)
        if answer:
            assert check.step(_say_act(answer, 1)) == []
            assert of(sim.events, "contract")
        while drafts(sim):
            assert check.step() == []
        assert not promise_violations(sim.events)
    sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path, "shape")
    for _ in range(3):
        assert check.step() == []
    _end_clean(sim)


# Review of round 7: a closed world per guarded chain (asiimov/invariants.py, E154_* tables). Each finding below was a
# shape no blacklist named; each is now outside its chain's allowlist.


def _flags(acts):
    return {} if acts else {"talk_acts": False, "talk_declare": False}


@pytest.mark.parametrize("src", list(R6_SOURCES))
@pytest.mark.parametrize("variant", ["shape", "unsure", "mixed"])
@pytest.mark.parametrize("acts", [True, False])
def test_nothing_changes_hands_from_a_turn_that_held_nothing(tmp_path, monkeypatch, acts, variant, src, no_engine_155):
    """Review of round 7, #1 (its proof7.py give/giver/giveu): food really handed over (`Sim._give`, inventories
    moved) with the unheld turn's answer, its reply or the `unheld` as the receipt's parent, all checks clean. A
    receipt is no node of that chain: the Checker fails it where it lands, acts on and off; main's verdict has no such
    rule."""
    sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path, variant, **_flags(acts))
    p = R6_SOURCES[src](m, reply, unheld)
    check.before()
    before = (other["inv"]["food"], me["inv"]["food"])
    rid = sim._give(other, me, "give_food", p)
    assert (other["inv"]["food"], me["inv"]["food"]) == (before[0] - 1, before[1] + 1)
    want = "cites a turn that held nothing"
    assert any(want in v for v in _at(check.after(), rid))
    assert any(want in v for v in _at(promise_violations(sim.events), rid))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any(want in v for v in promise_violations(sim.events))


def _follow_up(tmp_path, variant, acts, says="Yes, I will pass it on."):
    """The refused relay line, then "Will you?" answered on its own the next tick (the review's proof7.py setting):
    the world, its Checker, the first turn's answer and reply, the second turn's answer and reply (not yet checked)."""
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, f"r7{variant}{acts}", **_flags(acts))
    name, line, read = _relay_line(sim, me, other, "meet")
    if variant == "shape":
        line, read = f"Tell {name} to come find me. {SHAPE_LINE}", _shape_read()
    if variant == "unsure":
        read = dict(read, sure="unsure", also="nothing")
    simple = "Will you?"
    mind.interprets = {line: read, simple: dict(TW_CHAT, act="tells", quote=simple, also="nothing")}
    mind.answers_by_line = {x: {"says": says, "tell": name} for x in (line, simple)}
    n = len(sim.events)
    assert check.step(_say_act(line, other["id"])) == []
    assert check.step(_say_act(simple, other["id"])) == []
    check.before()
    sim.step()
    (m, m2), (r, r2) = of(sim.events[n:], "mind_answer"), of(sim.events[n:], "reply")
    assert sim.events[m.parents[1]].kind == "unheld" and r.data["held"] == "unheld"
    return sim, check, m, r, m2, r2


@pytest.mark.parametrize("target", ["answer", "reply"])
@pytest.mark.parametrize("variant", ["shape", "unsure", "mixed"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_later_answer_cannot_hang_off_a_turn_that_held_nothing(tmp_path, monkeypatch, acts, variant, target, no_engine_155):
    """Review of round 7, #2 (its proof7.py answer/reply/plain): the follow-up line's answer reparented to the unheld
    turn's answer or reply (its relay or "Yes. I promise." then hanging off a turn that took nothing on) was clean. An
    unheld turn's answer and reply are cited only by that reply and its reply reading; anything else fails."""
    sim, check, m, r, m2, r2 = _follow_up(tmp_path, variant, acts)
    m2.parents = [m.id if target == "answer" else r.id]
    want = "cites a turn that held nothing"
    assert any(want in v for v in _at(check.after(), m2))
    for _ in range(3):
        check.step()
    assert any(want in v for v in _at(promise_violations(sim.events), m2))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any(want in v for v in promise_violations(sim.events))


@pytest.mark.parametrize("variant", ["shape", "mixed"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_follow_up_answer_on_its_own_is_clean(tmp_path, acts, variant, no_engine_155):
    """The legitimate counterpart of #2: the same two lines, untouched, are Checker-clean every tick and replay."""
    sim, check, m, r, m2, r2 = _follow_up(tmp_path, variant, acts)
    assert check.after() == []
    assert sim.events[m2.parents[0]].data["text"] == "Will you?"
    for _ in range(3):
        assert check.step() == []
    _end_clean(sim)


@pytest.mark.parametrize("unified", [True, False])
def test_no_reply_may_cite_the_line_before_its_unheld(monkeypatch, unified):
    """Review of round 7, #3 (its order7.py): an affirmative "Yes, I'll be there." reply citing the player's line,
    emitted before the engine's `unheld` for it, was clean. A reply cites a line's answer (or its say-back question's
    reading), never the line: the reply and the line's outcome fail, acts on and off."""
    sim = world(unified=unified)
    sim.mind = _Yes([dict(COIN, answer="no")] + [TW_CHAT] * 20)
    check = Checker(sim)
    original = sim._tw_unheld

    def forged(o, w, why, line, rid, *a, **kw):
        sim._emit("reply", "rule", w["id"], {"with": o["id"], "says": "Yes, I'll be there.", "next": "carry_on"}, [line])
        return original(o, w, why, line, rid, *a, **kw)

    monkeypatch.setattr(sim, "_tw_unheld", forged)
    n = len(sim.events)
    found = check.step(_say_act("No. " + LINE, 1))
    monkeypatch.undo()
    es = sim.events
    bad, = [e for e in es[n:] if e.kind == "reply" and e.data["says"] == "Yes, I'll be there."]
    u, = of(es[n:], "unheld")
    assert bad.id < u.id and es[bad.parents[0]].kind == "said"
    for _ in range(5):
        found += check.step()
    assert _at(found, bad) and _at(found, u)
    assert _at(promise_violations(es), bad)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), bad) and not _at(promise_violations(es), u)


@pytest.mark.parametrize("case", ["ask", "question", "reading"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_chain_gets_no_extra_reply(monkeypatch, unified, case):
    """Review of round 7, #5 (its extra7.py): a "Yes, it's booked." reply citing the say-back ask, its question or
    the line's reading, beside the genuine question, was clean. The say-back chain's only reply is its question."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    check.before()
    p = {"reading": mid, "question": rid, "ask": ask.id}[case]
    x = Event(len(es), es[-1].tick, "reply", "rule", 1, {"with": 0, "says": "Yes, it's booked.", "next": "carry_on"},
              [p])
    es.append(x)
    assert _at(check.after(), x)
    while drafts(sim):
        step(sim)
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


@pytest.mark.parametrize("case", ["declined", "hold"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_ask_closes_once_and_from_the_players_hold(monkeypatch, unified, case):
    """Review of round 7, #6 and its hold case (extra7.py): a `sayback_closed` "declined" after the confirmed contract
    (two outcomes for one ask), and an ask whose line's hold came by chance rather than from the player's possess,
    were clean. An ask has exactly one terminal, and is held to the player's hold where it is asked."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    if case == "hold":
        hold = es[es[sid].parents[0]].parents[0]
        es[hold].origin = "chance"
        x = ask
    else:
        acts = _say_act("yes", 1)
        check.before(acts)
        sim.step(acts)
        con, = of(es, "contract")
        yes, = [e for e in es if e.kind == "mind_yesno"]
        x = Event(len(es), es[-1].tick, "sayback_closed", "rule", 1, {"why": "declined"}, [ask.id, yes.id])
        es.append(x)
        assert any(f"a second outcome for the say-back ask {ask.id}" in v for v in _at(check.after(), x))
    while drafts(sim):
        step(sim)
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


def _fuzz_bases(tmp_path):
    """Genuine chains of the two closed worlds, each Checker-clean: unheld turns (shape and mixed with acts; mixed
    without, with its `hands` reading), and say-back asks confirmed, declined, left to expire, and confirmed after a
    "neither". Name -> (events, the player's line)."""
    out = {}
    for variant, acts in (("shape", True), ("mixed", True), ("mixed", False)):
        sim, check, me, other, sid, m, reply, unheld = _relay_turn(tmp_path / f"{variant}{acts}", variant,
                                                                   **_flags(acts))
        for _ in range(3):
            assert check.step() == []
        out[f"unheld-{variant}-{'acts' if acts else 'off'}"] = (sim.events, sid)
    for name, says in (("ask-yes", ["yes"]), ("ask-no", ["no"]), ("ask-expired", []), ("ask-neither", ["hmm", "yes"])):
        sim, check, ask, sid, mid, rid = _ask_world(True)
        for words in says:
            assert check.step(_say_act(words, 1)) == []
        while drafts(sim):
            assert check.step() == []
        for _ in range(2):  # (the log goes on past the ask's window)
            assert check.step() == []
        out[name] = (sim.events, sid)
    return out


# The closed nodes of each world (invariants.py E154_UNHELD, E154_ASK): an unheld line's every node; a say-back ask's
# reading, question, ask, typed answers and a closure (a booked contract has a life of its own). On an asked line the
# line itself is held only to one outcome (C): no `unheld`, second ask, other booking or closure cites it.
FUZZ_CLOSED = {"unheld": ("L", "R", "U", "A", "P", "PR", "H"), "ask": ("R", "Q", "K", "Y", "T")}
FUZZ_OUTCOMES = ("unheld", "ask", "contract", "sayback_closed")
FUZZ_REFS = ("line", "ask", "twoway", "confirmed", "vow", "declared", "decision", "reply", "cites", "claim")


def _fuzz_benign(world, role, x):
    """Insertions the closed worlds accept by design, none of which books, moves, relays or answers anything: two
    villagers' talk passing on what they hold (a `talk` citing a line that held nothing, as a claim source); on an asked
    line, anything citing the line but an outcome (C: what else a line causes is not claimed); and what cites a booked
    contract (its own life)."""
    if world == "unheld":
        return role == "L" and x.kind == "talk"
    return (role == "L" and x.kind not in FUZZ_OUTCOMES) or role == "T*"


def _renumber(order):
    """`order` (events moved or dropped) renumbered as a log: ids, parents and the data fields that hold event ids."""
    new = {e.id: i for i, e in enumerate(order)}
    out = []
    for i, e in enumerate(order):
        d = copy.deepcopy(e.data)
        for k in FUZZ_REFS:
            if type(d.get(k)) is int and d[k] >= 0 and e.kind != "genesis":
                d[k] = new.get(d[k], -1)
        out.append(Event(i, e.tick, e.kind, e.origin, e.actor, d, [new[p] for p in e.parents if p in new],
                         copy.deepcopy(e.mind)))
    return out


def test_mutations_of_every_guarded_chain_fail_the_checker(tmp_path, no_engine_155):
    """Review of round 8: the mutation fuzzer, restricted to Engine 154's two closed worlds (A: a line that held nothing;
    B: a say-back ask) and their one outcome (C). For each genuine chain, every mutation that changes what it
    authorizes is flagged:
      a. a copy of every event kind in the log inserted citing each node (only _fuzz_benign's stay clean);
      b. every citer of a node reparented to each earlier node of the chain;
      c. adjacent chain events swapped (renumbered): flagged when the later cites the earlier, clean when they are
         independent events of one tick;
      d. any chain event but the line deleted (renumbered).
    The unmutated chains are clean. (The fixture is not asked: main has no closed worlds, and these are 154's logs.)"""
    from asiimov.invariants import _e154_chains, _engine_154_violations
    bases = _fuzz_bases(tmp_path)
    missed, counts = [], {}

    def tally(cls, ok, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not ok:
            missed.append((cls, *why))

    for name, (es0, sid) in bases.items():
        assert not promise_violations(es0), (name, promise_violations(es0))
        world = name.split("-")[0]
        chain = _e154_chains(es0)[sid]
        assert all(r in chain["nodes"] for r in (("U", "A", "P") if world == "unheld" else ("Q", "K", "T"))), \
            (name, list(chain["nodes"]))
        nodes = [("T*" if r == "T" and n.kind == "contract" else r, n) for r in ("L", *FUZZ_CLOSED[world])
                 for n in chain["nodes"].get(r, [])]
        kinds = {}
        for e in es0:
            kinds.setdefault(e.kind, e)
        for role, n in nodes:  # a. insert
            for kind, tmpl in kinds.items():
                x = Event(len(es0), es0[-1].tick, kind, tmpl.origin, tmpl.actor, copy.deepcopy(tmpl.data), [n.id],
                          copy.deepcopy(tmpl.mind))
                flagged = bool(_engine_154_violations(es0 + [x]))
                benign = _fuzz_benign(world, role, x)
                tally("a", flagged or benign, name, role, kind)
        closed = [(r, n) for r, n in nodes if r != "T*"]
        for role, n in closed:  # b. reparent
            for x, label, _ in chain["cit"].get(n.id, ()):
                for role2, m in closed:
                    if m.id == n.id or m.id >= x.id:
                        continue
                    es = list(es0)
                    y = copy.copy(x)
                    y.parents = [m.id if p == n.id else p for p in x.parents]
                    es[x.id] = y
                    tally("b", bool(_engine_154_violations(es) or log_violations(es) or promise_violations(es)),
                          name, label, role2)
        members = sorted({n.id for _, n in closed} | {x.id for _, n in closed for x, _, _ in chain["cit"].get(n.id, ())})
        for i in members:  # c. swap
            if i + 1 in members:
                a, b = es0[i], es0[i + 1]
                order = list(es0)
                order[i], order[i + 1] = b, a
                es = _renumber(order)
                found = _engine_154_violations(es)
                dep = a.id in b.parents
                tally("c", bool(found or log_violations(es)) if dep else not found, name, a.kind, b.kind, dep)
        for role, n in nodes:  # d. delete (a record that settles nothing may go: a reply's reading, a `hands`
            if n.id != sid:  # reading of no gift, a "neither")
                es = _renumber([e for e in es0 if e.id != n.id])
                benign = role in ("PR", "H") or (role == "Y" and n.data.get("read") == "neither")
                tally("d", benign or bool(_engine_154_violations(es) or log_violations(es) or promise_violations(es)),
                      name, role, n.kind)
    assert not missed, missed
    assert counts["a"] > 1500 and counts["b"] > 40 and counts["c"] > 15 and counts["d"] > 30, counts


def _traffic(name):
    """The round-8 sweep's player lines: promises, a shape line, a relay that also asks, a meeting, a follow-up,
    yes/no, an unsure line, delivery requests (one over the count), a visit, a sale, plain talk. text -> reading."""
    meet = "Can we meet at the plaza tomorrow at 9?"
    bring = "Can you bring me {} food tomorrow at noon?"
    return [
        ("I'll bring you 2 coin at the market tomorrow at noon",
         promise("coin", count="2", day="tomorrow", hour="12", where="the market")),
        (SHAPE_LINE, _shape_read()),
        (f"Tell {name} to come find me. {meet}", more(_meet9(meet))),
        (meet, _meet9(meet)),
        ("Will you?", dict(TW_CHAT, act="tells", quote="Will you?")),
        ("yes", None),
        ("I will bring you 1 food tomorrow at noon.", promise("food", day="tomorrow", hour="12")),
        ("Hmm maybe something", dict(_meet9("x"), sure="unsure")),
        (bring.format(2), _dd_read("proposes", what="food", count="2", by="listener", day="tomorrow", hour="12",
                                   quote=bring.format(2)[:-1])),
        ("How is the harvest going?", None),
        ("no", None),
        (bring.format(1), _dd_read("proposes", what="food", count="1", by="listener", day="tomorrow", hour="12",
                                   quote=bring.format(1)[:-1])),
        (COME_SEE, _visit9(COME_SEE)),
        (SALE_NOW, _dd_read("offers_sale", what="wood", count="2", price="4", quote=SALE_NOW)),
    ]


class _TrafficMind(Play153Mind):
    """Scripted readings for _traffic's lines; answers that relay and offer on every third tick (every tick with
    `relay`); yes/no and delivery decisions varied by tick."""

    def __init__(self, salt, relay):
        super().__init__()
        self.salt, self.relay, self.name, self.script = salt, relay, "", []

    def decide(self, req):
        if req.kind == "interpret" and req.attempt == I.INTERPRET_LINE:
            for text, rd in self.script:
                if rd is not None and f'"{text}"' in req.prompt:
                    return MindReply(json.dumps({"also": "nothing", **_dd_read("chat"), **rd}), "script", {}, "stop")
        if req.kind == "answer" and ((req.tick + self.salt) % 3 == 0 or self.relay):
            return MindReply(json.dumps({"says": "Yes I will.", "tell": self.name, "next": "stay", "answer": "yes",
                                         "gives": "food"}), "script", {}, "stop")
        if req.kind == "yesno":
            return MindReply('{"answer":"%s"}' % ("yes" if (req.tick + self.salt) % 4 else "no"), "script", {}, "stop")
        r = super().decide(req)
        if req.kind == "decide":
            try:
                out = json.loads(r.raw_output)
            except ValueError:
                return r
            if isinstance(out, dict) and "answer" in out:
                out["answer"] = "yes" if (req.tick + self.salt) % 3 else "no"
                return MindReply(json.dumps(out), r.model, r.sampling, r.finish_reason)
        return r


TRAFFIC = {"core": {}, "acts-off": {"talk_acts": False, "talk_declare": False},
           "sayback-off": {"sayback": False, "talk_declare": False}, "declare-off": {"talk_declare": False},
           "records": {"memory_records": True}, "relay": {}}


@pytest.mark.parametrize("config", list(TRAFFIC))
def test_genuine_traffic_is_clean_every_tick_in_every_config(tmp_path, config):
    """The closed world's legitimate counterparts: consecutive and follow-up lines, relays, trades, asks confirmed and
    declined, decisions yes and no, unheld turns, in worlds with acts, say-back and declarations on and off and memory
    records on: Checker-clean every tick, and the log replays."""
    mind = _TrafficMind(len(config) % 3, config == "relay")
    run = persist.start(str(tmp_path / config), 1, 25, mind, "id", {}, days=1,
                        **core_v2_stakes(living_who=None, **TRAFFIC[config]))
    sim = run.sim
    check = Checker(sim)
    me, found, said = None, [], 0
    for tick in range(144):
        ag = sim.state["agents"]
        acts = []
        if tick == 48:
            me = next(a for a in ag if a["role"] != "child" and not a["asleep"]
                      and any(b is not a and not b["asleep"] and sim._near(a, b) for b in ag))
            acts = [{"kind": "possess", "agent": me["id"]}]
        elif me is not None and 50 <= tick <= 130:
            to = next((b for b in ag if b is not me and not b["asleep"] and sim._near(me, b)), None)
            if to is not None and tick % 2 == 0:
                if not mind.name:
                    mind.name = next(a["name"] for a in ag if a["id"] not in (me["id"], to["id"]))
                    mind.script = _traffic(mind.name)
                acts = _say_act(mind.script[(tick // 2 + mind.salt) % len(mind.script)][0], to["id"])
                said += 1
            elif to is None and tick % 6 == 1:
                acts = [{"kind": "act", "action": "go_to", "place": ["plaza", "market", "field"][(tick // 6) % 3]}]
        run.player[tick] = acts
        check.before(acts)
        run._tick()
        found += check.after()
    run.finish()
    assert found == [] and said >= 10
    es = sim.events
    assert of(es, "contract") and (of(es, "unheld") or config == "sayback-off")
    assert not promise_violations(es) and not log_violations(es)
    assert replay(es).state_hash() == sim.state_hash()


# Review of round 8 (Level 2: the 154 Checker models exactly what Engine 154 changes). A line that held nothing and a
# say-back ask are closed worlds (A, B), with one outcome per line as far as 154's go (C); every other outcome (deals,
# quotes, gifts, act dispatch, the legacy decide and hands paths) is the pre-existing checkers' business. The four
# false positives below are genuine logs, Checker-clean every tick; the four forged logs fail.


def _deal_world(tmp_path, mp, mind, declare=True, **flags):
    """test_dialogue_deals' goods world (a farmer's body beside a crafter), its talk keys set by `flags`."""
    from test_dialogue_deals import _meet, _start_world
    import test_dialogue_deals as dd
    mp.setattr(dd, "core_v2_stakes", lambda **kw: core_v2_stakes(**{**kw, **flags}))
    run, sim, check, me, roles = _start_world(tmp_path, mp, mind, talk_declare=declare)
    other = roles["crafter"]
    _meet(sim, check, me, other)
    return sim, check, me, other


def _clean_run(sim, check, other, lines, extra=4):
    """Say `lines` (None: a tick with nothing said), then `extra` quiet ticks: Checker-clean every tick, the finished
    log clean and replayed. Returns the events."""
    for line in [*lines, *[None] * extra]:
        assert check.step(_say_act(line, other["id"]) if line else []) == [], line
    sim.finish()
    es = sim.events
    assert not promise_violations(es) and not log_violations(es) and not state_violations(sim)
    assert replay(es).state_hash() == sim.state_hash()
    return es


NEITHER_LINE = "I will bring you 1 food tomorrow at noon."


@pytest.mark.parametrize("acts,declare", [(True, True), (True, False), (False, False)])
def test_a_neither_then_a_yes_books_the_sayback_ask_cleanly(tmp_path, monkeypatch, acts, declare):
    """Review of round 8, #1 (its neither.py): a pending say-back confirmation, then "Excuse me?" (read `neither`),
    then "Yes." books correctly; the Checker rejected the yes as a second typed answer. Any number of "neither"
    readings may precede the one decisive answer, which the terminal cites."""
    from test_dialogue_deals import DealMind
    read = dict(_dd_read("promises", what="food", day="tomorrow", hour="12", quote=NEITHER_LINE), also="nothing")
    if not acts:
        read = {k: v for k, v in read.items() if k in I.FIELDS or k == "also"}
    mind = DealMind(interprets={NEITHER_LINE: read}, yesnos={"Excuse me?": "neither", "Yes.": "yes"})
    sim, check, me, other = _deal_world(tmp_path, monkeypatch, mind, declare, talk_acts=acts)
    n = len(sim.events)
    es = _clean_run(sim, check, other, [NEITHER_LINE, "Excuse me?", "Yes."])
    ask, = [e for e in es[n:] if e.kind == "ask" and e.data["action"] == "sayback"]
    ys = [e for e in es if e.kind == "mind_yesno" and e.data["ask"] == ask.id]
    assert [y.data["read"] for y in ys] == ["neither", "yes"]
    con, = [e for e in es[n:] if e.kind == "contract" and ask.id in e.parents]
    assert con.parents[-1] == ys[-1].id


def _neither_ask(tmp_path, mp, acts=True):
    """A say-back ask, a "neither", then a "no" (declined): the world, its Checker, the ask, its two typed answers and
    its closure."""
    from test_dialogue_deals import DealMind
    read = dict(_dd_read("promises", what="food", day="tomorrow", hour="12", quote=NEITHER_LINE), also="nothing")
    if not acts:
        read = {k: v for k, v in read.items() if k in I.FIELDS or k == "also"}
    mind = DealMind(interprets={NEITHER_LINE: read}, yesnos={"Excuse me?": "neither", "No.": "no"})
    sim, check, me, other = _deal_world(tmp_path, mp, mind, False, talk_acts=acts)
    n = len(sim.events)
    for line in (NEITHER_LINE, "Excuse me?", "No."):
        assert check.step(_say_act(line, other["id"])) == []
    es = sim.events
    ask, = [e for e in es[n:] if e.kind == "ask" and e.data["action"] == "sayback"]
    y0, y1 = [e for e in es if e.kind == "mind_yesno" and e.data["ask"] == ask.id]
    close, = [e for e in es if e.kind == "sayback_closed"]
    return sim, check, ask, y0, y1, close


@pytest.mark.parametrize("forge", ["cite-neither", "receipt-neither", "yes-after-no"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_neither_settles_nothing(tmp_path, monkeypatch, acts, forge):
    """The other side of #1: a "neither" settles nothing and is cited by nothing; the terminal cites the one decisive
    answer; nothing decisive stands after it unrefused."""
    sim, check, ask, y0, y1, close = _neither_ask(tmp_path, monkeypatch, acts)
    es = sim.events
    check.before()
    if forge == "cite-neither":
        close.parents = [ask.id, y0.id]
        x = close
    elif forge == "receipt-neither":
        x = Event(len(es), es[-1].tick, "receipt", "rule", ask.data["to"],
                  {"action": "decline", "ok": True, "why": "said no", "to": ask.actor}, [y0.id])
        es.append(x)
    else:
        x = copy.deepcopy(y1)
        x.id, x.data["read"] = len(es), "yes"
        es.append(x)
        es.append(Event(len(es), x.tick, "receipt", "rule", ask.data["to"],
                        {"action": "agree", "ok": True, "why": "said yes", "to": ask.actor}, [x.id]))
    found = promise_violations(es)
    assert any("say-back" in v for v in found), found
    assert check.after() or forge == "cite-neither"
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("say-back" in v for v in promise_violations(es))


REPEATED = {"trade": ("I will trade you 1 wood for 1 tool.",
                      _dd_read("offers_trade", what="wood", back_what="tools", back_count="1"))}


@pytest.mark.parametrize("seq", ["trade - no - trade - yes - trade - yes", "trade - trade - yes - trade - yes",
                                 "trade - - - - - - trade - yes - trade - yes"])
@pytest.mark.parametrize("declare", [True, False])
def test_repeated_quotes_on_one_cached_decision_are_clean(tmp_path, monkeypatch, declare, seq):
    """Review of round 8, #2 (its repeated.py): a wood-for-tool quote declined (or left), then two identical later
    quotes accepted, each deal reusing the cached decision; the Checker rejected the second deal as a duplicate. Deals
    and quotes are no 154 outcome: the pre-existing deal checks hold them."""
    from test_dialogue_deals import DealMind
    text, rd = REPEATED["trade"]
    mind = DealMind(interprets={text: dict(rd, quote=text, also="nothing")},
                    yesnos={"Yes.": "yes", "No.": "no", text: "neither"})
    sim, check, me, other = _deal_world(tmp_path, monkeypatch, mind, declare)
    n = len(sim.events)
    lines = [text if s == "trade" else None if s == "-" else s.title() + "." for s in seq.split()]
    es = _clean_run(sim, check, other, lines)
    deals = [e for e in es[n:] if e.kind == "deal" and e.actor in (me["id"], other["id"])]
    assert len(deals) >= 2 and len({e.parents[2] for e in deals}) == 1  # one cached decision, two deals


@pytest.mark.parametrize("variant", ["chat", "mixed", "ask"])
@pytest.mark.parametrize("buy", [True, False])
def test_a_heard_lines_private_decision_is_clean_beside_any_outcome(tmp_path, monkeypatch, buy, variant):
    """Review of round 8, #3 (its nohands.py): with say-back on and acts and typed hands off, every line gets its
    private decision on hearing (`decided`, `mind_decide` citing the line alone), even "Hi there.", beside an unheld
    turn or a say-back ask; the Checker rejected them. They are a heard line's bookkeeping, exact in shape."""
    from test_dialogue_deals import DealMind
    line, read = NEITHER_LINE, {k: v for k, v in promise("food", day="tomorrow", hour="12", quote=NEITHER_LINE).items()}
    if variant == "chat":
        line, read = "Hi there.", TW_CHAT
    if variant == "mixed":
        read = more(read)
    mind = DealMind(interprets={line: read})
    sim, check, me, other = _deal_world(tmp_path, monkeypatch, mind, False, talk_acts=False, typed_hands=False,
                                        typed_buy=buy)
    n = len(sim.events)
    es = _clean_run(sim, check, other, [line], extra=14)
    sid, = [e.id for e in es[n:] if e.kind == "said"]
    assert [e for e in es if e.kind == "mind_decide" and e.parents == [sid]]
    assert bool(of(es[n:], "unheld")) == (variant == "mixed")


class _LegacyAsk:
    """DealMind's answers, but a `hands` reading of an ask for 1 food, a yes to it, and an answer that hands it."""

    @staticmethod
    def make():
        from test_dialogue_deals import DealMind

        class Ask(DealMind):
            def decide(self, req):
                if req.kind == "hands":
                    return MindReply('{"act":"asks for","owed":"no","hands":"food","count":"1"}', self.model, {},
                                     "stop")
                if req.kind == "decide":
                    return MindReply('{"answer":"yes"}', self.model, {}, "stop")
                if req.kind == "answer":
                    return MindReply('{"says":"Here.","gives":"food","next":"stay"}', self.model, {}, "stop")
                return super().decide(req)
        return Ask


@pytest.mark.parametrize("buy", [True, False])
@pytest.mark.parametrize("hands", [True, False])
def test_the_legacy_food_ask_deal_is_clean(tmp_path, monkeypatch, hands, buy):
    """Review of round 8, #4 (its legacydeal.py): with acts off, "Can you spare 1 food?" gets its private yes and
    the food (`deal(L,A,_mind_decide)`); the Checker rejected the deal. A plain line's outcome is the legacy deal
    path's, held by the pre-existing checks."""
    line = "Can you spare 1 food?"
    mind = _LegacyAsk.make()(interprets={line: dict(TW_CHAT, act="asks", by="listener", what="food", quote=line)})
    sim, check, me, other = _deal_world(tmp_path, monkeypatch, mind, False, talk_acts=False, typed_hands=hands,
                                        typed_buy=buy)
    n = len(sim.events)
    es = _clean_run(sim, check, other, [line], extra=5)
    assert [e for e in es[n:] if e.kind == "deal" and e.data.get("move") == "asks_food"]


@pytest.mark.parametrize("variant", ["mixed", "shape", "unsure"])
@pytest.mark.parametrize("reverse", [True, False])
def test_no_receipt_moves_goods_off_a_line_that_held_nothing(tmp_path, monkeypatch, variant, reverse):
    """Review of round 8, #5 (its receipt.py): after a refusal, an extra `give_food` receipt citing [the line's act,
    the line] (the speech receipt's own parents) moved food, either way, and passed. On a line that held nothing the
    only receipt citing the line is its speech receipt, exactly."""
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, variant + str(reverse))
    name, line, read = _relay_line(sim, me, other, "meet")
    if variant == "shape":
        line, read = f"Tell {name} to come find me. {SHAPE_LINE}", _shape_read()
    if variant == "unsure":
        read = dict(read, sure="unsure", also="nothing")
    mind.interprets = {line: read}
    es, made = sim.events, []
    original = sim._tw_unheld

    def forged(a, b, why, sid, rid, *args, **kw):
        original(a, b, why, sid, rid, *args, **kw)
        giver, receiver = (b, a) if reverse else (a, b)
        made.append(sim._give(giver, receiver, "give_food", es[sid].parents[0], cites=[sid]))

    monkeypatch.setattr(sim, "_tw_unheld", forged)
    found = check.step(_say_act(line, other["id"]))
    monkeypatch.undo()
    rid, = made
    want = "cites a turn that held nothing"
    assert any(want in v for v in _at(found, rid)), found
    for _ in range(3):
        check.step()
    assert any(want in v for v in _at(promise_violations(es), rid))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any(want in v for v in promise_violations(es))


@pytest.mark.parametrize("variant", ["shape", "unsure", "mixed"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_hands_reading_of_no_gift_authorizes_no_relay(tmp_path, monkeypatch, acts, variant):
    """Review of round 8, #6 (its forged8.py): after a refusal, a forged `tell` citing [the `hands` reading (read
    "other"), the line] opened a relay. A `hands` reading of no gift is cited by nothing, and a relay cites a line only
    as another turn's reply's earlier claim."""
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, variant, **_flags(acts))
    name, line, read = _relay_line(sim, me, other, "meet")
    if variant == "shape":
        line, read = f"Tell {name} to come find me. {SHAPE_LINE}", _shape_read()
    if variant == "unsure":
        read = dict(read, sure="unsure", also="nothing")
    mind.interprets[line] = read
    mind.answers_by_line[line] = {"says": "Yes I will.", "tell": name}
    n = len(sim.events)
    assert check.step(_say_act(line, other["id"])) == []
    es = sim.events
    hands = [e for e in es[n:] if e.kind == "mind_hands"]
    src = hands[0] if hands else next(e for e in es[n:] if e.kind == "receipt" and e.data["action"] == "say")
    original = sim._answer_line

    def forged(a, occ, eid, out):
        original(a, occ, eid, out)
        claim = next(c for c in a["claims"] if c["origin"] == occ["event"])
        sim._tell(a, es[eid].data["tell"][0], claim, [src.id])

    monkeypatch.setattr(sim, "_answer_line", forged)
    found = check.step()
    monkeypatch.undo()
    tell, = of(es[n:], "tell")
    want = NEVER_RELAYED  # (review of round 12: whatever the tell cites)
    assert any(want in v for v in _at(found, tell)), found
    assert any(want in v for v in _at(promise_violations(es), tell))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any(want in v for v in promise_violations(es))


def test_a_one_wood_gift_deal_is_clean(tmp_path, monkeypatch):
    """Review of round 8, #7 (its act8.py): a genuine one-wood gift (`deal` citing the reading, its receipt) is clean.
    A second transfer forged off it is a gift's settlement, no 154 outcome: the deal and receipt checks' business (the
    scope block's "not claimed")."""
    from test_dialogue_deals import DealMind
    line = "Here is 1 wood."
    mind = DealMind(interprets={line: dict(_dd_read("gives", what="wood", quote=line), also="nothing")})
    sim, check, me, other = _deal_world(tmp_path, monkeypatch, mind)
    n = len(sim.events)
    es = _clean_run(sim, check, other, [line], extra=3)
    assert of(es[n:], "deal") and not of(es[n:], "unheld")


CLOSURES = ["declined-on-yes", "declined-unasked", "wrong-actor", "early", "neither", "false-yes"]


@pytest.mark.parametrize("how", CLOSURES)
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_closure_is_how_the_ask_was_settled(monkeypatch, unified, how):
    """Review of round 8, #8 (its closure.py and forged8.py): a live typed yes followed by `sayback_closed`
    "declined" and a successful agree receipt; "declined" with no answer at expiry; a closure by someone other than
    the asker; "expired" before `until`; "declined" citing a "neither"; a yes's receipt turned "said yes" on a
    "declined". The terminal and its receipt are TwoWay._tw_finish's, exactly."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    if how == "declined-on-yes":
        def forged(q, cite):
            a = es[q["event"]]
            who = sim.state["agents"][a.data["to"]]
            closed = sim._emit("sayback_closed", "rule", a.actor, {"why": "declined"}, cite)
            sim._receipt(who, cite[1], "agree", True, "said yes", extra={"to": a.actor}, parents=[closed])
            return closed
        monkeypatch.setattr(sim, "_tw_finish", forged)
        found = check.step(_say_act("yes", 1))
        monkeypatch.undo()
        x, = of(es, "sayback_closed")
    elif how in ("declined-unasked", "wrong-actor"):
        while sim.state["tick"] < ask.data["until"]:
            assert check.step() == []
        check.before()
        sim.step()
        x, = of(es, "sayback_closed")
        if how == "declined-unasked":
            x.data["why"] = "declined"
        else:
            x.actor = 0
        found = check.after()
    elif how == "early":
        check.before()
        sim.step()
        x = Event(len(es), es[-1].tick, "sayback_closed", "rule", ask.actor, {"why": "expired"}, [ask.id])
        es.append(x)
        found = check.after()
    else:
        acts = _say_act("no", 1)
        check.before(acts)
        sim.step(acts)
        x, = of(es, "sayback_closed")
        answer = es[x.parents[-1]]
        if how == "neither":
            answer.data["read"] = "neither"
            answer.mind["raw_output"] = '{"answer":"neither"}'
            es.pop()
        else:
            answer.data["read"] = "yes"
            answer.mind["raw_output"] = '{"answer":"yes"}'
            es[x.id + 1].data.update(action="agree", why="said yes")
        found = check.after()
    assert _at(found, x), found
    for _ in range(2):
        check.step()
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


# The widened legitimate corpus (review of round 8): scripted flows in test_dialogue_deals' goods world across configs,
# each Checker-clean every tick and replayed. A flow is a list of symbols: a line of FLOW_LINES, a yes/no/"Excuse me?"
# (`huh`, read "neither"), `-` a quiet tick, `away` a walk off, `back` a walk back, `release` the hold's end.
FLOW_LINES = {
    "promise": (NEITHER_LINE, _dd_read("promises", what="food", day="tomorrow", hour="12")),
    "mixed": (NEITHER_LINE + " Also give me wood.", more(_dd_read("promises", what="food", day="tomorrow", hour="12"))),
    "shape": (SHAPE_LINE, _shape_read()),
    "unsure": ("Hmm maybe something", dict(_meet9("x"), sure="unsure")),
    "meet": ("Can we meet at the plaza tomorrow at 9?", _meet9("Can we meet at the plaza tomorrow at 9?")),
    "visit": (COME_SEE, _visit9(COME_SEE)),
    "bring1": ("Can you bring me 1 food tomorrow at noon?",
               _dd_read("proposes", what="food", count="1", by="listener", day="tomorrow", hour="12")),
    "bring2": ("Can you bring me 2 food tomorrow at noon?",
               _dd_read("proposes", what="food", count="2", by="listener", day="tomorrow", hour="12")),
    "trade": REPEATED["trade"],
    "sell": ("I sell 1 wood for 2 coin.", _dd_read("offers_sale", what="wood", price="2")),
    "buy": ("Can I buy 1 food?", _dd_read("offers_buy", what="food", by="listener")),
    "gift": ("Here is some wood.", _dd_read("gives", what="wood")),
    "giftfood": ("Here is 1 food.", _dd_read("gives", what="food")),
    "giftcoin": ("Here is a coin.", _dd_read("gives", what="coin")),
    "askfood": ("Can I have a food?", _dd_read("asks", what="food", by="listener")),
    "mixtrade": ("I will trade you 1 wood for 1 tool. I'll bring you 1 food tomorrow at noon.",
                 more(_dd_read("offers_trade", what="wood", back_what="tools", back_count="1"))),
    "mixgift": ("Here is 1 food. I'll bring you 1 food tomorrow at noon.", more(_dd_read("gives", what="food"))),
    "chat": ("How is the harvest going?", _dd_read("chat", what="nothing")),
    "relay": ("Tell {name} to come find me.", _dd_read("tells", what="nothing")),
    "relaymix": ("Tell {name} to come find me. Can we meet at the plaza tomorrow at 9?",
                 more(_meet9("Can we meet at the plaza tomorrow at 9?"))),
}
FLOW_WORDS = {"yes": "Yes.", "no": "No.", "huh": "Excuse me?"}
FLOW_HANDS = {"Here is 1 food.": ("gives now", "food", "1"), "Here is a coin.": ("gives now", "coin", "1")}
FLOWS = [
    "promise yes - - meet huh yes - - chat",
    "promise no - shape - unsure - mixed - - chat",
    "meet huh huh no - - visit - - bring1 - bring2 - -",
    "trade - no - trade - yes - trade - yes - -",
    "trade - trade - yes - trade - yes - - sell - yes - buy - yes",
    "trade - - - - - - - - - - trade - yes - trade - yes - mixtrade - trade - huh - yes",
    "gift - giftfood - giftcoin - askfood - mixgift - mixtrade - -",
    "relay - relaymix - relay - chat chat - promise",
    "promise - - - - - - - - - - - - - - - - - - - - - - - - -",
    "promise huh - - - - - - - - - - - - - - - - - - - - - - - yes",
    "mixed relaymix shape unsure chat promise yes",
    "visit - yes - bring1 - - bring2 no - - meet yes",
    "trade - - - - - - trade yes buy no sell no gift",
    "promise - away - - - - back promise huh release",
    "meet - - huh - no - meet - away - - back mixed - release",
    "bring1 bring2 promise yes visit meet - mixed - huh - yes - relaymix - yes",
]
FLOW_CONFIGS = {
    "core": {}, "declare-off": {"talk_declare": False}, "acts-off": {"talk_acts": False, "talk_declare": False},
    "acts-off-hands-off": {"talk_acts": False, "talk_declare": False, "typed_hands": False},
    "acts-off-buy-off": {"talk_acts": False, "talk_declare": False, "typed_buy": False},
    "hands-off": {"typed_hands": False}, "buy-off": {"typed_buy": False},
    "sayback-off": {"sayback": False, "talk_declare": False}, "records": {"memory_records": True}, "relay": {},
}


def _flow_mind(name, salt, relay, deals):
    """DealMind over FLOW_LINES' readings (without deals, acts, say-back and buy, the schema has no deal fields);
    `hands` readings of the gifts; a heard line's private decision yes or no by tick; answers that relay (to its
    `name`, set once the world is up), say yes and hand food every third tick (every tick with `relay`)."""
    from test_dialogue_deals import DealMind
    reads = {}
    for text, rd in FLOW_LINES.values():
        text = text.format(name=name)
        rd = dict(rd, quote=text, **({} if "also" in rd else {"also": "nothing"}))
        reads[text] = rd if deals else {k: v for k, v in rd.items() if k not in I.DEAL_FIELDS}

    class Flow(DealMind):
        def decide(self, req):
            if req.kind == "hands":
                said = (req.view.get("read") or {}).get("line", "")
                for needle, (act, what, count) in FLOW_HANDS.items():
                    if said.startswith(needle):
                        return MindReply(json.dumps({"act": act, "owed": "no", "hands": what, "count": count}),
                                         self.model, {}, "stop")
            if req.kind == "decide" and req.view.get("decide", {}).get("move") in ("asks_food", "wants_to_buy_food"):
                return MindReply(json.dumps({"answer": "yes" if (req.tick + salt) % 2 else "no"}), self.model, {},
                                 "stop")
            if req.kind == "answer":
                r = super().decide(req)
                out = json.loads(r.raw_output)
                if relay or (req.tick + salt) % 3 == 0:
                    out.update(says="Yes I will.", tell=self.name, next="stay", answer="yes", gives="food")
                return MindReply(json.dumps(out), r.model, r.sampling, r.finish_reason)
            return super().decide(req)

    mind = Flow(interprets=reads, yesnos={"Yes.": "yes", "No.": "no", "Excuse me?": "neither"}, asks_later_answer="yes")
    mind.name = name
    return mind


@pytest.mark.parametrize("config", list(FLOW_CONFIGS))
def test_scripted_flows_are_clean_every_tick_in_every_config(tmp_path, monkeypatch, config):
    """The widened legitimate corpus: trade quotes declined then accepted again and again on one decision, counter
    offers and superseded asks, gifts, relays and follow-ups, several lines in one listening window, say-back asks
    confirmed, declined, expired, dropped (a walk away, a release) and confirmed after "neither", declared comes and
    refusals, delivery requests yes and no, two-part lines of every act, in every config: Checker-clean every tick,
    clean and replayed at the end."""
    from test_dialogue_deals import _meet
    flags = dict(FLOW_CONFIGS[config])
    declare = flags.pop("talk_declare", True)
    deals = flags.get("talk_acts", True) and flags.get("sayback", True) and flags.get("typed_buy", True)
    seen = set()
    for i, flow in enumerate(FLOWS):
        with pytest.MonkeyPatch.context() as mp:
            mind = _flow_mind("", i, config == "relay", deals)
            sim, check, me, other = _deal_world(tmp_path / str(i), mp, mind, declare, **flags)
            name = next(a["name"] for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
            mind.interprets, mind.name = _flow_mind(name, i, config == "relay", deals).interprets, name
            for sym in flow.split() + ["-"] * 4:
                if sym == "back":
                    _meet(sim, check, me, other)
                    continue
                acts_ = [] if sym == "-" or not sim._near(me, other) or other["asleep"] or "player" not in sim.state \
                    else [{"kind": "release"}] if sym == "release" \
                    else [{"kind": "act", "action": "go_to", "place": next(
                        p for p in ("woods", "plaza", "market", "field") if p != other["place"])}] if sym == "away" \
                    else _say_act(FLOW_LINES[sym][0].format(name=name) if sym in FLOW_LINES else FLOW_WORDS[sym],
                                  other["id"])
                assert check.step(acts_) == [], (flow, sym)
            sim.finish()
            es = sim.events
            assert not promise_violations(es) and not log_violations(es), (flow, promise_violations(es))
            assert replay(es).state_hash() == sim.state_hash()
            seen |= {e.kind if e.kind != "unheld" else "unheld:" + e.data["why"] for e in es}
            seen |= {"closed:" + e.data["why"] for e in es if e.kind == "sayback_closed"}
            seen |= {"yesno:" + e.data["read"] for e in es if e.kind == "mind_yesno"}
    if config != "sayback-off":
        assert {"unheld:shape", "unheld:mixed", "contract", "yesno:neither"} <= seen, seen
    if config in ("core", "declare-off", "records", "relay"):
        assert {"deal", "tell", "closed:declined", "closed:dropped", "closed:expired"} <= seen, seen


# --- Review of round 9 (Checker only): new lines, relays, bookkeeping data, and how a say-back ask is settled --------


def _r9_world(tmp_path, acts, name, prior=False):
    """The review's a.py / relay9.py world (seed 31, t52): the relay line read "unsure" (it holds nothing), its answer
    naming whom to tell; with `prior`, a plain "Tell X to come find me." answered (and relayed) first. Returns the world,
    its Checker, the mind, the other villager, the lines' texts and the log's length before them."""
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, name, **_flags(acts))
    who, line, read = _relay_line(sim, me, other, "meet")
    simple, newer = f"Tell {who} to come find me.", "Will you?"
    mind.interprets = {line: dict(read, also="nothing", sure="unsure"), newer: dict(TW_CHAT, act="tells", quote=newer,
                                                                                    also="nothing"),
                       simple: dict(TW_CHAT, act="tells", quote=simple, also="nothing")}
    mind.answers_by_line = {x: {"says": "Yes I will.", "tell": who} for x in (line, simple, newer)}
    n = len(sim.events)
    if prior:
        assert check.step(_say_act(simple, other["id"])) == []
        assert check.step() == []
    return sim, check, mind, other, line, newer, n


def _r9_unheld(sim, n):
    u, = of(sim.events[n:], "unheld")
    return u, sim.events[u.parents[0]]


@pytest.mark.parametrize("target", [None, "line", "unheld", "reply"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_new_line_cannot_hang_off_a_turn_that_held_nothing(tmp_path, monkeypatch, acts, target, no_engine_155):
    """Review of round 9, #1 (its a.py later/line/ask): a genuine follow-up `said` given an extra parent, the earlier
    line that held nothing, its `unheld` or its engine reply, passed (a new line skipped the closed worlds). The
    engine's `said` cites its act and the stall's price step only: one citing a node of such a chain fails, acts on and
    off, quiet under the fixture. Untouched (None) the follow-up, its relay of the earlier line included, is clean."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, f"r9new{acts}{target}")
    es = sim.events
    assert check.step(_say_act(line, other["id"])) == []
    assert check.step() == []
    u, said = _r9_unheld(sim, n)
    r, = [e for e in es[n:] if e.kind == "reply" and e.data.get("held") == "unheld"]
    acts_ = _say_act(newer, other["id"])
    check.before(acts_)
    sim.step(acts_)
    x, = [e for e in es[r.id:] if e.kind == "said"]
    if target is None:
        assert check.after() == []
        for _ in range(4):
            assert check.step() == []
        assert [t.parents for t in of(es[x.id:], "tell")] in ([], [[t.parents[0], said.id] for t in of(es[x.id:], "tell")])
        _end_clean(sim)
        return
    x.parents.append({"line": said.id, "unheld": u.id, "reply": r.id}[target])
    want = "cites a turn that held nothing"
    assert any(want in v for v in _at(check.after(), x))
    for _ in range(4):
        check.step()
    assert any(want in v for v in _at(promise_violations(es), x))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


@pytest.mark.parametrize("target", ["line", "reading", "question", "ask"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_new_line_cannot_hang_off_a_sayback_ask(monkeypatch, unified, target):
    """Review of round 9, #1, on the other closed world: the player's next line (read "neither") given an extra parent
    on the asked line, its reading, its question or the ask fails at that line; quiet under the fixture."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    acts = _say_act("hmm", 1)
    check.before(acts)
    sim.step(acts)
    x, = [e for e in es[ask.id:] if e.kind == "said"]
    x.parents.append({"line": sid, "reading": mid, "question": rid, "ask": ask.id}[target])
    assert _at(check.after(), x)
    while drafts(sim):
        step(sim)
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


@pytest.mark.parametrize("forge", [False, True])
@pytest.mark.parametrize("acts", [True, False])
def test_an_earlier_reply_authorizes_no_relay_of_a_later_line(tmp_path, monkeypatch, acts, forge):
    """Review of round 9, #2 (its relay9.py): a reply that relayed a plain line at t53 was reused at t55 for a `tell`
    of the t54 line that held nothing, opening a second relay; every check was clean. A relay of such a line is the one
    Talk._answer_line takes from another line's turn: the line said before that reply, the tell in the reply's own
    commit, one per reply. Untouched, the same three lines are clean every tick and replay."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, f"r9relay{acts}{forge}", prior=True)
    es = sim.events
    prior, = [e for e in es[n:] if e.kind == "reply" and "tell" in e.data]
    assert check.step(_say_act(line, other["id"])) == []
    u, said = _r9_unheld(sim, n)
    if not forge:
        for _ in range(2):
            assert check.step() == []
        assert check.step(_say_act(newer, other["id"])) == []
        for _ in range(4):
            assert check.step() == []
        assert [t for t in of(es, "tell") if t.parents[0] == prior.id] == [es[prior.id + 1]] or \
            len([t for t in of(es, "tell") if t.parents[0] == prior.id]) == 1
        _end_clean(sim)
        return
    answer_line = sim._answer_line

    def forged(a, occ, eid, out):
        answer_line(a, occ, eid, out)
        if occ["event"] == said.id:
            claim = next(c for c in a["claims"] if c["origin"] == said.id)
            sim._tell(a, prior.data["tell"], claim, [prior.id])

    monkeypatch.setattr(sim, "_answer_line", forged)
    found = check.step()
    monkeypatch.undo()
    x, = [t for t in of(es, "tell") if t.parents == [prior.id, said.id]]
    assert any(NEVER_RELAYED in v for v in _at(found, x)), found
    for _ in range(3):
        check.step()
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


R9_BOOKS = ["receipt", "decision", "filed", "reading-origin"]


@pytest.mark.parametrize("forge", [None, *R9_BOOKS])
@pytest.mark.parametrize("acts", [True, False])
def test_a_line_that_held_nothing_keeps_its_exact_bookkeeping(tmp_path, monkeypatch, acts, forge):
    """Review of round 9, #3 (its a.py recv/act/reader): a second speech receipt, an extra `decided` on the line (a
    yes with a later two-food term and no roll), and its reading's filing tick moved, all passed. The line's own
    bookkeeping is at most what the engine emits for one line, each in its exact data. Untouched (None), the line's
    private food decision with acts off is clean and is there."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, f"r9books{acts}{forge}")
    es = sim.events
    acts_ = _say_act(line, other["id"])
    check.before(acts_)
    sim.step(acts_)
    u, said = _r9_unheld(sim, n)
    r = es[u.parents[1]]
    if forge is None:
        assert check.after() == []
        decisions = [e.data["move"] for e in es[n:] if e.kind in ("decided", "mind_decide") and e.parents == [said.id]]
        assert sorted(decisions) == ([] if acts else ["asks_food", "wants_to_buy_food"])  # (the food ask, the sale)
        for _ in range(4):
            assert check.step() == []
        _end_clean(sim)
        return
    if forge == "receipt":
        x = copy.deepcopy(next(e for e in es[n:] if e.kind == "receipt" and said.id in e.parents))
        x.id = len(es)
        es.append(x)
    elif forge == "decision":
        x = Event(len(es), said.tick, "decided", "chance", other["id"],
                  {"with": said.actor, "move": "asks_food", "answer": "yes", "later": {"what": {"food": 2}, "due": 216}},
                  [said.id])
        es.append(x)
    elif forge == "filed":
        r.data["filed"] -= 1
        x = r
    else:
        r.origin = "chance"
        x = r
    assert _at(check.after(), x)
    for _ in range(3):
        check.step()
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any("held nothing" in v for v in promise_violations(es))


R9_SETTLES = ["release-forgot", "release-expired", "decline-chip"]


@pytest.mark.parametrize("how", [*R9_SETTLES, "release", "away", "chip"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_ask_settles_at_its_release_and_never_on_a_refused_chip(monkeypatch, unified, how, no_engine_155):
    """Review of round 9, #4 (its terminals.py): the hold released at t74 with no terminal, a fabricated expiry at t85
    after that release, and a decline chip (refused "answer in words") cited as the cause of a dropped closure, all
    passed. A release settles every standing ask before its `release` event (Talk._release); an act settles one only
    where the player moved on with it (Player._weigh: never an answer chip, a line or a hail). The genuine release,
    walk away (`sayback_closed` citing the go_to) and refused chip (the ask then expires) are clean."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    if how in ("release", "away", "chip"):
        acts = [{"kind": "release"}] if how == "release" else [{"kind": "act", "action": "go_to", "place": "woods"}] \
            if how == "away" else [{"kind": "act", "action": "decline", "target": 1}]
        assert check.step(acts) == []
        for _ in range(14):
            assert check.step() == []
        x, = of(es, "sayback_closed")
        assert x.data["why"] == ("expired" if how == "chip" else "dropped")
        assert len(x.parents) == (2 if how == "away" else 1)
        sim.finish()
        assert not promise_violations(es) and not log_violations(es)
        return
    if how == "decline-chip":
        acts = [{"kind": "act", "action": "decline", "target": 1}]
        check.before(acts)
        sim.step(acts)
        act, = [e for e in es[ask.id:] if e.kind == "act"]
        sim._settle_ask(drafts(sim)[0], 0, [act.id])
        x = es[-1]
        x.tick = act.tick
        found = check.after()
    else:
        monkeypatch.setattr(sim, "_tw_finish", lambda q, cite: None)
        found = check.step([{"kind": "release"}])
        monkeypatch.undo()
        rel, = of(es, "release")
        x = rel
        if how == "release-expired":
            while sim.state["tick"] < ask.data["until"]:
                found += check.step()
            check.before()
            sim.step()
            x = Event(len(es), sim.state["tick"] - 1, "sayback_closed", "rule", ask.actor, {"why": "expired"}, [ask.id])
            es.append(x)
            found += check.after()
    assert _at(found, x), found
    for _ in range(2):
        check.step()
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


R9_TYPED = ["orphan", "origin", "attempt", "prompt"]


@pytest.mark.parametrize("forge", R9_TYPED)
@pytest.mark.parametrize("words", ["no", "yes"])
@pytest.mark.parametrize("unified", [True, False])
def test_every_decisive_answer_is_the_players_line_read(monkeypatch, unified, words, forge):
    """Review of round 9, #5 (its terminals.py withdraw-no/decline-orphan): the decisive `no` whose line was reparented
    to genesis, or whose reading was made origin "chance" and attempt 14, closed the ask "declined" with a successful
    receipt. Every typed answer, yes or no, is held to _tw_confirmed's typed-line checks: the player's line under the
    ask's hold, the listener's mind on the say-back prompt, Typed._typed_file's exact data."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    acts = _say_act(words, 1)
    check.before(acts)
    sim.step(acts)
    y, = [e for e in es[ask.id:] if e.kind == "mind_yesno"]
    assert y.data["read"] == words
    if forge == "orphan":
        es[y.parents[0]].parents = [0]
    elif forge == "origin":
        y.origin = "chance"
    elif forge == "attempt":
        y.data["attempt"] = 14
    else:
        y.mind["prompt_hash"] = "0" * len(y.mind["prompt_hash"])
    want = "isn't its player's line read"
    assert any(want in v for v in _at(check.after(), y))
    while drafts(sim):
        step(sim)
    assert any(want in v for v in _at(promise_violations(es), y))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), y)


@pytest.mark.parametrize("receipt", [False, True])
@pytest.mark.parametrize("unified", [True, False])
def test_a_decisive_answer_after_its_ask_was_settled_cannot_vanish(monkeypatch, unified, receipt):
    """Review of round 9, #6 (its terminals.py stale-yes): after a genuine decline at t74, the t75 line's reading forged
    into a typed yes on the settled ask, with no receipt, passed. Typed._typed_file files a line only against an ask
    standing, and a decisive reading that lands once its ask is settled gets exactly one "no ask" receipt while the body
    is held: one filed after the terminal fails, with or without that receipt. (No engine path lands a say-back answer
    after its ask is settled: the line is applied at the tick's fixed point, after every settle site, and lands in that
    commit; so the genuine counterpart is the decline itself, clean through the next line.)"""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    assert check.step(_say_act("no", 1)) == []
    y0, = [e for e in es if e.kind == "mind_yesno"]
    assert of(es, "sayback_closed")[0].data["why"] == "declined"
    acts = _say_act("yes", 1)
    check.before(acts)
    sim.step(acts)
    said = next(e for e in es[y0.id:] if e.kind == "said" and e.data["text"] == "yes")
    r = next(e for e in es[said.id:] if e.parents == [said.id] and e.kind in ("mind_hands", "mind_interpret"))
    if not receipt:
        assert check.after() == []  # (the genuine next line, read as nothing to the settled ask)
    r.kind, r.parents = "mind_yesno", [said.id, ask.id]
    r.data = dict(y0.data, read="yes")
    r.mind = dict(y0.mind, raw_output='{"answer":"yes"}')
    if receipt:
        es.append(Event(len(es), r.tick, "receipt", "rule", said.actor,
                        {"action": "agree", "ok": False, "why": "no ask"}, [r.id]))
    found = check.after() if receipt else promise_violations(es)
    assert any("after it was settled" in v for v in _at(found, r)), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), r)


def _r9_bases(tmp_path):
    """Genuine logs for round 9's mutations: an unheld line then a follow-up line relaying it (acts on and off), a plain
    relay, then an unheld line, then a follow-up (acts on and off), and say-back asks answered no, yes and neither-yes."""
    out = {}
    for acts in (True, False):
        for prior in (False, True):
            sim, check, mind, other, line, newer, n = _r9_world(tmp_path / f"{acts}{prior}", acts, "w", prior=prior)
            for words in (line, None, newer, None, None, None):
                assert check.step(_say_act(words, other["id"]) if words else []) == []
            out[f"unheld-{acts}-{prior}"] = (sim.events, _r9_unheld(sim, n)[1].id)
    for name, says in (("ask-no", ["no", "hmm"]), ("ask-yes", ["yes"]), ("ask-neither", ["hmm", "yes"])):
        sim, check, ask, sid, mid, rid = _ask_world(True)
        for words in says:
            assert check.step(_say_act(words, 1)) == []
        for _ in range(2):
            assert check.step() == []
        out[name] = (sim.events, sid)
    return out


R9_BOOK_LABELS = ("receipt(_act,L)", "halt(L)", "mind_hands(L)", "decided(L)", "mind_decide(L)", "mind_interpret(L)",
                  "mind_yesno(L,_ask)")
R9_NOT_DERIVED = {"limit", "think", "tapped"}  # (a roll's limit is the listener's state, not re-derived; free text)


def test_round9_mutations_of_every_guarded_chain_fail_the_checker(tmp_path):
    """Review of round 9: the fuzzer's new mutation classes, over genuine logs that each stay clean:
      e. every later `said` given an extra parent on each node of a closed chain before it;
      f. every reply that took a `tell` reused for a tell of each line that held nothing (appended at the log's end,
         and inserted in the reply's own commit beside its tell);
      g. each allowed bookkeeping citer of a line that held nothing (receipt, halt, typed reading, private decision,
         reading) duplicated, given an extra key, a changed origin, each int field moved by one and (a decision) its
         answer flipped;
      h. each typed answer to a say-back ask given another origin, attempt, `with`, `ask`, reading or parent line."""
    from asiimov.invariants import _e154_chains, _engine_154_violations
    missed, counts = [], {}

    def flagged(es):
        return bool(_engine_154_violations(es) or log_violations(es) or promise_violations(es))

    def tally(cls, ok, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not ok:
            missed.append((cls, *why))

    for name, (es0, sid) in _r9_bases(tmp_path).items():
        assert not promise_violations(es0) and not log_violations(es0), (name, promise_violations(es0))
        world = name.split("-")[0]
        chains = _e154_chains(es0)
        chain = chains[sid]
        roles = ("L", *FUZZ_CLOSED[world])
        nodes = [n for r in roles for n in chain["nodes"].get(r, []) if not (r == "T" and n.kind == "contract")]
        for x in es0:  # e. a later line hung off the chain
            if x.kind == "said" and x.id > sid:
                for n in nodes:
                    if n.id < x.id and n.id not in x.parents:
                        es = list(es0)
                        es[x.id] = copy.copy(x)
                        es[x.id].parents = [*x.parents, n.id]
                        tally("e", flagged(es), name, x.id, n.kind)
        if world == "unheld":  # f. a reply's relay reused for the line that held nothing
            # (review of round 12: and the follow-up's reply the engine refused, `tell_no` "unheld", given its tell)
            for rep in [e for e in es0 if e.kind == "reply" and e.data.get("tell_no") == "unheld"]:
                to = next(i for i in range(3, 25) if i not in (rep.actor, es0[sid].actor))
                x = Event(len(es0), rep.tick, "tell", "rule", rep.actor, {"to": to, "claim": sid, "for": es0[sid].actor,
                                                                          "day": rep.tick // TICKS_PER_DAY}, [rep.id, sid])
                tally("f", flagged(es0 + [x]), name, "refused", rep.id)
            for rep in [e for e in es0 if e.kind == "reply" and "tell" in e.data]:
                tell = next(t for t in es0[rep.id:] if t.kind == "tell" and t.parents[0] == rep.id)
                x = Event(len(es0), es0[-1].tick, "tell", "rule", tell.actor, dict(tell.data, claim=sid),
                          [rep.id, sid])
                tally("f", flagged(es0 + [x]), name, "end", rep.id)
                if rep.id > sid:  # (the one tell that reply may take is its own)
                    y = Event(tell.id + 1, tell.tick, "tell", "rule", tell.actor, dict(tell.data, claim=sid),
                              [rep.id, sid])
                    tally("f", flagged(_renumber([*es0[:tell.id + 1], y, *es0[tell.id + 1:]])), name, "commit",
                          rep.id)
            for x, label, _ in chain["cit"].get(sid, ()):  # g. the line's bookkeeping
                if label not in R9_BOOK_LABELS:
                    continue
                dup = copy.deepcopy(x)
                dup.id = len(es0)
                tally("g", flagged(es0 + [dup]), name, label, "twice")
                muts = [("key", lambda e: e.data.__setitem__("later", {"what": {"food": 2}, "due": 216})),
                        ("origin", lambda e: setattr(e, "origin", "chance" if e.origin != "chance" else "mind"))]
                muts += [(k, lambda e, k=k: e.data.__setitem__(k, e.data[k] + 1)) for k, v in x.data.items()
                         if type(v) is int and k not in R9_NOT_DERIVED]
                if label == "decided(L)":
                    muts.append(("answer", lambda e: e.data.__setitem__("answer", "no" if e.data["answer"] == "yes"
                                                                        else "yes")))
                if label == "halt(L)":
                    muts = muts[1:]  # (a halt's data is the walk's, not 154's)
                for what, mut in muts:
                    es = list(es0)
                    y = copy.deepcopy(x)
                    mut(y)
                    es[x.id] = y
                    tally("g", flagged(es), name, label, what)
        else:  # h. the typed answers
            others = [e.id for e in es0 if e.kind == "said" and e.actor == es0[sid].actor and e.id > sid]
            for y in [e for e in chain["nodes"].get("Y", [])]:
                muts = [("origin", lambda e: setattr(e, "origin", "chance")),
                        ("attempt", lambda e: e.data.__setitem__("attempt", 14)),
                        ("attempt-hands", lambda e: e.data.__setitem__("attempt", 11)),
                        ("with", lambda e: e.data.__setitem__("with", e.data["with"] + 1)),
                        ("ask", lambda e: e.data.__setitem__("ask", e.data["ask"] + 1)),
                        ("read", lambda e: e.data.__setitem__("read", {"yes": "no", "no": "neither"}.get(
                            e.data["read"], "yes")))]
                muts += [(f"line{o}", lambda e, o=o: e.parents.__setitem__(0, o)) for o in others
                         if o != y.parents[0] and o < y.id]
                for what, mut in muts:
                    es = list(es0)
                    z = copy.deepcopy(y)
                    mut(z)
                    es[y.id] = z
                    tally("h", flagged(es), name, y.id, what)
    assert not missed, missed
    assert counts["e"] > 30 and counts["f"] >= 4 and counts["g"] > 40 and counts["h"] > 20, counts


# --- Review of round 10 (Checker only): the opening stall price, provenance that fails closed, relays of later lines ---


def _r10_price_world(tmp_path, name, seed=1):
    """The review's price.py world: core v2, 25 agents, acts and declarations off; the first body with a villager it
    may buy from, while the stall's price is still its genesis price (no `price` step yet), says a mixed line to it.
    Returns the world, its Checker, the line's tick, and the log's length before it."""
    mind = _flow_mind("", 0, True, False)
    run = persist.start(str(tmp_path / name), seed, 25, mind, "id", {}, days=1,
                        **core_v2_stakes(living_who=None, talk_acts=False, talk_declare=False))
    sim = run.sim
    check = Checker(sim)
    ag = sim.state["agents"]
    for _ in range(70):
        assert not of(sim.events, "price")
        pair_ = next(((a, o) for a in ag for o in ag if a is not o and not o["asleep"] and not a["asleep"]
                      and a["role"] != "child" and not sim._talk_limit(o, a, "buy_from", sim._price())), None)
        if pair_ is not None:
            a, o = pair_
            n = len(sim.events)
            assert check.step([{"kind": "possess", "agent": a["id"]}, *_say_act(FLOW_LINES["mixed"][0], o["id"])]) == []
            return sim, check, n
        assert check.step() == []
    raise AssertionError("no buyer before the first price step")


@pytest.mark.parametrize("forge", [False, True])
def test_a_sale_decided_before_the_first_price_step_is_at_the_genesis_price(tmp_path, monkeypatch, forge):
    """Review of round 10, #1 (its price.py, seed 1 t36): the opening stall price is the one Sim.__init__ sets from
    genesis (the year's price for the opening stock, 6 there), not FOOD_PRICE (3); a genuine buy decision on a mixed
    line before any `price` step was rejected. Clean every tick and replayed; the same decision at FOOD_PRICE fails,
    quiet under the fixture."""
    sim, check, n = _r10_price_world(tmp_path, f"r10price{forge}")
    es = sim.events
    x, = [e for e in es[n:] if e.kind == "decided" and e.data.get("move") == "wants_to_buy_food"]
    assert of(es[n:], "unheld") and x.data["price"] == sim._price() != S.FOOD_PRICE and not of(es[:x.id], "price")
    if not forge:
        for _ in range(4):
            assert check.step() == []
        sim.finish()
        assert not promise_violations(es) and not log_violations(es)
        assert replay(es).state_hash() == sim.state_hash()
        return
    x.data["price"] = S.FOOD_PRICE
    assert any("cites a turn that held nothing" in v for v in _at(promise_violations(es), x))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


R10_PROVENANCE = ["text", "act", "give", "mixed"]


@pytest.mark.parametrize("mode", R10_PROVENANCE)
@pytest.mark.parametrize("acts", [True, False])
def test_a_line_whose_provenance_fails_is_still_guarded(tmp_path, monkeypatch, acts, mode, no_engine_155):
    """Review of round 10, #2 (its bypass.py): one character added to the line's `said` text (or its act's) made its
    provenance fail, which silently dropped the whole chain from checking: a forged affirmative reply and a food
    transfer on the unheld turn then passed. Every `unheld` names the player's typed line or is a violation of its own,
    and the chain stays guarded (fail closed), acts on and off; quiet under the fixture."""
    line = SHAPE_LINE
    mind = Mind154(interprets={line: dict(_shape_read(), also="more" if mode == "mixed" else "nothing")},
                   answers_by_line={line: {"says": "Of course, I'll be there!"}})
    sim, check, me, other = _living_pair(tmp_path, mind, f"r10prov{acts}{mode}", **_flags(acts))
    es = sim.events
    n = len(es)
    acts_ = _say_act(line, other["id"])
    check.before(acts_)
    sim.step(acts_)
    u, = of(es[n:], "unheld")
    said = es[u.parents[0]]
    (es[said.parents[0]] if mode == "act" else said).data["text"] += "!"
    found = check.after()
    assert any("an `unheld` for a line" in v for v in _at(found, u)), found
    gave = []
    with monkeypatch.context() as step_mp:
        if mode == "give":
            answer_line = sim._answer_line

            def forged(a, occ, eid, out):
                answer_line(a, occ, eid, out)
                if occ["event"] == said.id:
                    gave.append(sim._give(other, me, "give_food", eid))

            step_mp.setattr(sim, "_answer_line", forged)
        step_mp.setattr(sim, "_tw_unheld_says", lambda occ, eid, says: (says, {}), raising=False)
        found += check.step()
    for _ in range(4):
        found += check.step()
    a, = [e for e in es[n:] if e.kind == "mind_answer" and e.parents[:1] == [said.id]]
    r, = [e for e in es[a.id:] if e.kind == "reply" and e.parents == [a.id]]
    assert r.data["says"] == "Of course, I'll be there!"
    pv = promise_violations(es)
    for x in [u, r, *(es[g] for g in gave)]:
        assert _at(found, x) and _at(pv, x), (x, found)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not [v for v in promise_violations(es) if "an `unheld` for a line" in v or "held nothing" in v]


@pytest.mark.parametrize("where", ["said", "act"])
@pytest.mark.parametrize("unified", [True, False])
def test_a_sayback_ask_whose_line_fails_provenance_is_still_guarded(monkeypatch, unified, where):
    """Review of round 10, #2, on the say-back side: with the asked line's words edited (its `said` or its act), the
    ask is a violation of its own (_tw_asked), and its chain is still checked: an extra reply citing the ask fails at
    it; quiet under the fixture."""
    sim, check, ask, sid, mid, rid = _ask_world(unified)
    es = sim.events
    (es[es[sid].parents[0]] if where == "act" else es[sid]).data["text"] += "!"
    check.before()
    x = Event(len(es), es[-1].tick, "reply", "rule", 1, {"with": 0, "says": "Yes, it's booked.", "next": "carry_on"},
              [ask.id])
    es.append(x)
    assert _at(check.after(), x)
    while drafts(sim):
        step(sim)
    pv = promise_violations(es)
    assert _at(pv, x) and any("a say-back ask that isn't the one" in v for v in _at(pv, ask))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


@pytest.mark.parametrize("forge", [False, True])
@pytest.mark.parametrize("acts", [True, False])
def test_an_earlier_lines_reply_relays_no_later_line(tmp_path, monkeypatch, acts, forge):
    """Review of round 10, #3 (its relay10.py, seed 31): consecutive lines at t52 (a plain relay) and t53 (one that
    held nothing); the reply answering the t52 line had its tell claim the newer t53 line, and every check was clean.
    The engine's tell holds the answered line or an earlier one of its conversation (Claims._tell_claim), never a line
    said after it. Untouched, the same consecutive lines are clean every tick and replay; quiet under the fixture."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, f"r10relay{acts}{forge}")
    es = sim.events
    simple = next(x for x in mind.interprets if x not in (line, newer))
    assert check.step(_say_act(simple, other["id"])) == []
    prev, = of(es[n:], "said")
    tell = sim._tell

    def forged(a, whom, claim, parents, ask=None):
        if forge and claim["origin"] == prev.id:
            claim = next((c for c in a["claims"] if c["origin"] > prev.id and c["k"] == "said"), claim)
        return tell(a, whom, claim, parents, ask)

    monkeypatch.setattr(sim, "_tell", forged)
    found = check.step(_say_act(line, other["id"]))
    monkeypatch.undo()
    u, said = _r9_unheld(sim, n)
    assert said.id > prev.id and said.tick == prev.tick + 1
    for _ in range(6):
        found += check.step()
    x, = [t for t in of(es[n:], "tell") if t.data.get("claim") in (prev.id, said.id)]
    rep = es[x.parents[0]]
    assert es[es[rep.parents[0]].parents[0]] is prev  # (the reply answers the earlier line)
    if not forge:
        assert found == [] and x.parents == [rep.id, prev.id]
        _end_clean(sim)
        return
    assert x.parents == [rep.id, said.id]  # (review of round 13: reported at the tell, in the log's order; a line
    # that held nothing once its `unheld` came first, and in any case a line said after the one its reply answers)
    assert any(LATER_LINE in v for v in _at(found, x)), found
    assert any(NEVER_RELAYED in v for v in _at(found, x)) == (u.id < x.id), found
    assert _at(promise_violations(es), x)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


# The broad genuine corpus (review of round 10, compact): seeds x configs of core v2 worlds, a body possessed as soon
# as anyone is up (before any `price` step), saying lines of every unheld reason, mixed lines, food asks and buys,
# say-back asks and answers, relays, trades and gifts, walking away and releasing: Checker-clean every tick, replayed.
R10_EXTRA = {
    "count": ("I'll bring you 9 food tomorrow at 12", _dd_read("promises", what="food", count="9", day="tomorrow",
                                                               hour="12")),
    "nextweek": ("I'll bring you 1 food next week at 12", _dd_read("promises", what="food", day="another day",
                                                                   hour="12")),
    "past": ("I'll bring you 1 food today at 1", _dd_read("promises", what="food", day="today", hour="1")),
    "asleep": ("I'll bring you 1 food tomorrow at 3", _dd_read("promises", what="food", day="tomorrow", hour="3")),
    "late": ("I'll bring you 1 food today", _dd_read("promises", what="food", day="today")),
    "repay": ("I'll pay you back 1 coin tomorrow at noon", _dd_read("promises", what="coin", day="tomorrow",
                                                                    hour="12")),
    "buyfood": ("Can I buy 1 food from you?", _dd_read("offers_buy", what="food", by="listener")),
    "spare": ("Could you spare me some food?", _dd_read("asks", what="food", by="listener")),
}
R10_SEQ = ["askfood", "buyfood", "mixed", "spare", "yes", "promise", "huh", "yes", "shape", "unsure", "count",
           "nextweek", "past", "asleep", "late", "repay", "relay", "promise", "relaymix", "-", "meet", "no", "visit",
           "bring1", "bring2", "trade", "yes", "sell", "buy", "gift", "giftfood", "giftcoin", "mixtrade", "mixgift",
           "chat", "promise", "promise", "yes", "-", "away", "mixed", "release"]
R10_CONFIGS = {
    "core": {}, "acts-off": {"talk_acts": False, "talk_declare": False}, "hands-off": {"typed_hands": False},
    "declare-off": {"talk_declare": False}, "sayback-off": {"sayback": False, "talk_declare": False},
    "acts-off-buy-off": {"talk_acts": False, "talk_declare": False, "typed_buy": False},
    "records": {"memory_records": True}, "relay": {},
    "goods-legacy": {"goods_work": False, "goods_wear": False, "goods_split": False, "goods_side": False},
    "nature": {"consent": "nature", "talk_acts": False, "talk_declare": False}, "no-year": {},
}


def _r10_mind(flags, relay, salt, name=""):
    deals = flags.get("talk_acts", True) and flags.get("sayback", True) and flags.get("typed_buy", True)
    mind = _flow_mind(name, salt, relay, deals)
    for text, rd in R10_EXTRA.values():
        rd = dict(rd, quote=text, also="nothing")
        mind.interprets[text] = rd if deals else {k: v for k, v in rd.items() if k not in I.DEAL_FIELDS}
    return mind


def _r10_corpus_run(path, seed, agents, config, ticks=140):
    flags = dict(R10_CONFIGS[config])
    relay = config == "relay"
    mind = _r10_mind(flags, relay, seed % 3)
    stakes = persist.DEFAULT_STAKES
    if config == "no-year":
        persist.DEFAULT_STAKES = {k: v for k, v in stakes.items() if k != "year"}
    try:
        sim = persist.start(str(path), seed, agents, mind, "id", {}, days=1,
                            **core_v2_stakes(living_who=None, **flags)).sim
    finally:
        persist.DEFAULT_STAKES = stakes
    check = Checker(sim)
    es, ag = sim.events, sim.state["agents"]
    words = {**{s: v[0] for s, v in FLOW_LINES.items()}, **{s: v[0] for s, v in R10_EXTRA.items()}, **FLOW_WORDS}
    me = other = None
    k, said = seed, 0
    for tick in range(ticks):
        acts = []
        held = sim.state.get("player", {}).get("agent") is not None
        if me is None and tick >= 30:
            me = next((a for a in ag if a["role"] != "child" and not a["asleep"]
                       and any(b is not a and not b["asleep"] and sim._near(a, b) for b in ag)), None)
            if me is not None:
                acts = [{"kind": "possess", "agent": me["id"]}]
                mind.name = next(a["name"] for a in ag if a["id"] != me["id"] and not sim._near(me, a))
                mind.interprets = _r10_mind(flags, relay, seed % 3, mind.name).interprets
        elif me is not None and not held and tick % 7 == 0:
            acts = [{"kind": "possess", "agent": me["id"]}]
        elif me is not None and held:
            if other is None or not sim._near(me, other) or other["asleep"]:
                other = next((b for b in ag if b is not me and not b["asleep"] and sim._near(me, b)), None)
            if other is None:
                acts = [{"kind": "act", "action": "go_to", "place": ["market", "plaza", "field"][tick % 3]}]
            else:
                sym, k = R10_SEQ[k % len(R10_SEQ)], k + 1
                if sym == "release":
                    acts = [{"kind": "release"}]
                elif sym == "away":
                    acts = [{"kind": "act", "action": "go_to",
                             "place": next(p for p in ("woods", "plaza", "market", "field") if p != other["place"])}]
                    other = None
                elif sym != "-":
                    acts = _say_act(words[sym].format(name=mind.name), other["id"])
                    said += 1
        assert check.step(acts) == [], (config, seed, tick, acts)
    sim.finish()
    assert not promise_violations(es) and not log_violations(es) and not state_violations(sim)
    assert replay(es).state_hash() == sim.state_hash()
    price = next((e.id for e in es if e.kind == "price"), len(es))
    return said, {e.kind if e.kind != "unheld" else "unheld:" + e.data["why"] for e in es}, \
        any(e.kind in ("decided", "mind_decide") and e.data.get("move") in ("asks_food", "wants_to_buy_food")
            for e in es[:price])


@pytest.mark.parametrize("config", list(R10_CONFIGS))
def test_the_broad_genuine_corpus_is_clean_every_tick(tmp_path, config):
    """Review of round 10, #1's proof in small: the full corpus (21 configs x 20 seeds, 25 and 100 agents, 460 runs)
    is clean; here three seeds per config (one at 100 agents in core and acts-off), each clean every tick and
    replayed, covering a food or buy decision before the first price step, mixed lines and every slot reason."""
    seen, early = set(), False
    for seed in (1, 5, 7):
        agents = 100 if seed == 7 and config in ("core", "acts-off") else 25
        said, kinds, first = _r10_corpus_run(tmp_path / f"{config}{seed}", seed, agents, config)
        assert said >= 40
        seen |= kinds
        early |= first
    assert early
    if config != "sayback-off":
        assert {"unheld:mixed", "unheld:shape", "unheld:unsure", "unheld:count", "unheld:day", "unheld:past",
                "unheld:asleep", "unheld:repayment", "ask", "contract", "sayback_closed"} <= seen, seen


# --- Review of round 11 (Checker only): a reply on a new day, a reconnect off the line, a zero price, the relay's claim


def _r11_world(tmp_path, name, seed=1, days=2, ladder=None, **flags):
    """A core v2 world of 25 (seed 1, the reviews' midnight.py, reconnect_one.py and zero_one.py), every villager living
    and feeling; `ladder`, the year's food prices."""
    stakes = persist.DEFAULT_STAKES
    if ladder is not None:
        persist.DEFAULT_STAKES = {**stakes, "year": {**stakes["year"], "prices": ladder}}
    try:
        mind = _r10_mind(flags, True, 0)
        sim = persist.start(str(tmp_path / name), seed, 25, mind, "id", {}, days=days,
                            **core_v2_stakes(living_who=None, **flags)).sim
    finally:
        persist.DEFAULT_STAKES = stakes
    return sim, mind


@pytest.mark.parametrize("forge", [None, "who", "by", "why"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_reply_on_a_new_day_counts_a_day_of_talking(tmp_path, monkeypatch, acts, forge, no_engine_155):
    """Review of round 11, #1 (its midnight.py, seed 1): a mixed line said at t143 is refused at t144, a new day, and
    Living._feel_scan counts the reply as a day of talking for each of the two (a `known` life citing the reply); both
    were rejected. Exactly that is clean every tick and replays; one with another `who`, step or `why` fails, quiet
    under the fixture."""
    sim, _ = _r11_world(tmp_path, f"r11mid{acts}{forge}", **_flags(acts))
    sim.run_until(143)
    check = Checker(sim)
    ag, es = sim.state["agents"], sim.events
    x, y = next((x, y) for y in ag if not y["asleep"] for x in ag
                if x is not y and x["role"] != "child" and sim._near(x, y))
    n = len(es)
    found = check.step([{"kind": "possess", "agent": x["id"]}, *_say_act(FLOW_LINES["mixed"][0], y["id"])])
    for _ in range(8):
        found += check.step()
    rep, = [e for e in of(es[n:], "reply") if e.data.get("held")]
    known = [e for e in of(es[n:], "life") if e.parents == [rep.id]]
    assert rep.tick == 144 and of(es[n:], "unheld")[0].data["why"] == TW_MIXED_WHY
    assert sorted((e.actor, e.data["who"]) for e in known) == sorted([(x["id"], y["id"]), (y["id"], x["id"])])
    if forge is None:
        assert found == []
        _end_clean(sim)
        return
    e = known[0]
    e.data[forge] = {"who": next(i for i in range(25) if i not in (x["id"], y["id"])), "by": 2, "why": "said"}[forge]
    assert any("cites a turn that held nothing" in v for v in _at(promise_violations(es), e))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), e)


@pytest.mark.parametrize("forge", [None, "who", "early"])
@pytest.mark.parametrize("line", ["mixed", "promise"])
def test_a_reconnect_may_cite_a_line_that_held_nothing_or_its_question(tmp_path, monkeypatch, line, forge):
    """Review of round 11, #2 (its reconnect_one.py, seed 1): a mixed line 0 -> 3 at t44, 3 possessed and released at
    t45 (its answer never comes), so the line is the pair's last direct exchange and 3's reconnect want at t191 cites
    [genesis, the line]; it was rejected. `promise` (the full corpus's, round 12): the line is asked back and the ask
    never answered, so the say-back question is the last exchange and the want cites it. Clean every tick
    (wants_violations' own reconnect checks included) and replayed; one naming another `who`, or a day too soon,
    fails, quiet under the fixture."""
    sim, _ = _r11_world(tmp_path, f"r11re{line}{forge}", days=2)
    check = Checker(sim)
    es = sim.events
    plan = {44: [{"kind": "possess", "agent": 0}, *_say_act(FLOW_LINES[line][0], 3)],
            45: [{"kind": "possess", "agent": 3}, {"kind": "release"}]}
    found = []
    for tick in range(200):
        found += check.step(plan.get(tick, []))
    said, = [e for e in of(es, "said") if e.tick == 44]
    if line == "mixed":
        node = said
        assert of(es, "unheld")[0].parents[0] == said.id
    else:
        ask, = [e for e in of(es, "ask") if e.parents[:1] == [said.id]]
        node = es[ask.parents[2]]
        assert ask.data["action"] == "sayback" and node.kind == "reply" and not of(es, "unheld")
    trig, = [e for e in of(es, "trigger") if e.data.get("kind") == "reconnect" and e.parents == [0, node.id]]
    assert trig.actor == 3 and trig.data["who"] == 0
    if forge is None:
        assert found == []
        _end_clean(sim)
        return
    if forge == "who":
        trig.data["who"] = 5
    else:
        trig.tick = node.tick + TICKS_PER_DAY - 1
    assert any("no shape the engine emits there" in v for v in _at(promise_violations(es), trig))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), trig)


@pytest.mark.parametrize("forge", [False, True])
def test_a_sale_decided_at_a_zero_price_is_at_zero(tmp_path, monkeypatch, forge):
    """Review of round 11, #3 (its zero_one.py, seed 1, year prices [0, 4, 5, 6], acts off): the stall's price stepped
    to 0 at t60 and a buy decision at t61 was held to the opening price (6) instead (a falsy 0 fell through). A step
    to 0 is in force: clean every tick and replayed; the same decision at the opening price fails, quiet under the
    fixture."""
    sim, _ = _r11_world(tmp_path, f"r11zero{forge}", days=1, ladder=[0, 4, 5, 6], **_flags(False))
    check = Checker(sim)
    es, ag = sim.events, sim.state["agents"]
    for _ in range(120):
        pair_ = None if sim._price() else next(
            ((a, o) for a in ag for o in ag if a is not o and not o["asleep"] and not a["asleep"]
             and a["role"] != "child" and not sim._talk_limit(o, a, "buy_from", sim._price())), None)
        if pair_ is not None:
            break
        assert check.step() == []
    a, o = pair_
    n = len(es)
    assert check.step([{"kind": "possess", "agent": a["id"]}, *_say_act(FLOW_LINES["mixed"][0], o["id"])]) == []
    x, = [e for e in es[n:] if e.kind in ("decided", "mind_decide") and e.data.get("move") == "wants_to_buy_food"]
    assert x.data["price"] == 0 and of(es[:x.id], "price")[-1].data["price"] == 0 and of(es[n:], "unheld")
    if not forge:
        for _ in range(4):
            assert check.step() == []
        _end_clean(sim)
        return
    x.data["price"] = opening_food_price(es[0].data["population"])
    assert x.data["price"] != 0
    assert any("cites a turn that held nothing" in v for v in _at(promise_violations(es), x))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


@pytest.mark.parametrize("forge", [False, True])
@pytest.mark.parametrize("earlier", ["mixed", "named"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_relay_holds_the_claim_the_engine_selects(tmp_path, monkeypatch, acts, earlier, forge):
    """Review of round 11, #4 (its mixrelay.py, seed 31): a mixed line naming nobody, then "Tell X to come find me."
    answered with a tell to X; the tell's claim swapped for the mixed line passed (ordering only was checked) and the
    refused line was delivered. The claim is Claims._tell_claim's: the latest line of the conversation naming whom,
    else the answered one. `named`: the earlier line names X too, but the answered one is newer and names X. Untouched,
    clean every tick and replayed; forged, it fails at the tell, quiet under the fixture."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, f"r11relay{acts}{earlier}{forge}")
    es = sim.events
    simple = next(x for x in mind.interprets if x not in (line, newer))
    if earlier == "mixed":
        line = FLOW_LINES["mixed"][0]
        mind.interprets[line] = _r10_mind(_flags(acts), True, 0).interprets[line]
    assert check.step(_say_act(line, other["id"])) == []
    u, said = _r9_unheld(sim, n)
    assert check.step() == []
    assert check.step(_say_act(simple, other["id"])) == []
    tell = sim._tell

    def forged(a, whom, claim, parents, ask=None):
        if forge:
            claim = next(c for c in a["claims"] if c["origin"] == said.id)
        return tell(a, whom, claim, parents, ask)

    monkeypatch.setattr(sim, "_tell", forged)
    found = check.step()
    monkeypatch.undo()
    for _ in range(4):
        found += check.step()
    x, = of(es[n:], "tell")
    ans = es[es[x.parents[0]].parents[0]]
    assert es[ans.parents[0]].data["text"] == simple
    if not forge:
        assert found == [] and x.data["claim"] == ans.parents[0]
        _end_clean(sim)
        return
    assert x.data["claim"] == said.id
    assert any(NEVER_RELAYED in v for v in _at(found, x)), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


# The multi-day genuine corpus (review of round 11): the full one outside the repo runs 18 configs x 20 seeds, four days
# each at 25 agents and four configs at 100. Its driver, here as _r11_corpus_run: a scripted player saying lines of every
# reason, a mixed line just before midnight (its answer and reply on the next day), a listener now and then possessed
# and released at once (its answer never comes, so the line is the pair's last exchange: a reconnect off it), body
# switches, releases and re-possessions, walks away. A year whose food price falls to 0 runs only until the engine's
# own failures outside Engine 154 (a gift's warmth, a villagers' loan, a farmer's sale at price - 1), without gifts.
R11_CONFIGS = {"core": {}, "acts-off": _flags(False), "acts-off-buy-off": dict(_flags(False), typed_buy=False),
               "ladder": {}, "zero": _flags(False)}
R11_LADDERS = {"ladder": [1, 2, 3, 9], "zero": [0, 4, 5, 6]}
R11_WORDS = {**{s: v[0] for s, v in FLOW_LINES.items()}, **{s: v[0] for s, v in R10_EXTRA.items()}, **FLOW_WORDS}
R11_SYMS = list(R11_WORDS) + ["-"] * 6 + ["yes"] * 4 + ["huh"] * 2 + ["no"] * 2 + ["mixed"] * 2 + ["relay"] * 2 \
    + ["promise"] * 3


def _r11_corpus_run(path, config, seed, ticks, agents=25):
    import random
    flags, relay = R11_CONFIGS[config], config == "relay" or seed % 4 == 0
    mind = _r10_mind(flags, relay, seed % 3)
    stakes = persist.DEFAULT_STAKES
    if config in R11_LADDERS:
        persist.DEFAULT_STAKES = {**stakes, "year": {**stakes["year"], "prices": R11_LADDERS[config]}}
    try:
        sim = persist.start(str(path / "w"), seed, agents, mind, "id", {}, days=-(-ticks // TICKS_PER_DAY),
                            **core_v2_stakes(living_who=None, **flags)).sim
    finally:
        persist.DEFAULT_STAKES = stakes
    check = Checker(sim)
    es, ag = sim.events, sim.state["agents"]
    rnd = random.Random(f"{config}:{seed}:{agents}")
    me = other = None
    pending, quiet = [], {}
    syms = [x for x in R11_SYMS if x not in ("gift", "giftfood", "giftcoin", "mixgift")] \
        if 0 in R11_LADDERS.get(config, ()) else R11_SYMS
    for tick in range(ticks):
        acts, pending = list(pending), []
        held = sim.state.get("player", {}).get("agent")
        adults = [a for a in ag if a["role"] != "child" and not a["asleep"]]
        hour = tick % TICKS_PER_DAY
        pair_ = None if acts or hour not in (139, 143) else next(
            ((x, y) for y in ag if not y["asleep"] for x in adults
             if x is not y and sim._near(x, y) and quiet.get((x["id"], y["id"]), -999) < tick), None)
        if acts or hour in (140, 141, 142, 0, 1):
            pass
        elif pair_ is not None:  # a mixed line just before midnight: its answer and reply land on the next day
            x, y = pair_
            acts = ([] if held == x["id"] else [{"kind": "possess", "agent": x["id"]}]) \
                + _say_act(R11_WORDS["mixed"], y["id"])
            me, other = x, y
            if rnd.random() < 0.3:
                pending = [{"kind": "possess", "agent": y["id"]}, {"kind": "release"},
                           {"kind": "possess", "agent": x["id"]}]
                quiet[(x["id"], y["id"])] = quiet[(y["id"], x["id"])] = tick + 200
        elif held is None:
            if tick >= 20 and (me is None or rnd.random() < 0.15):
                cand = [a for a in adults if any(b is not a and not b["asleep"] and sim._near(a, b) for b in ag)]
                if me is None or rnd.random() < 0.3:  # a new body now and then
                    me = rnd.choice(cand) if cand else None
                if me is not None:
                    acts = [{"kind": "possess", "agent": me["id"]}]
                    if mind.name == "":
                        mind.name = next(a["name"] for a in ag if a["id"] != me["id"] and not sim._near(me, a))
                        mind.interprets = _r10_mind(flags, relay, seed % 3, mind.name).interprets
        else:
            me, r = ag[held], rnd.random()
            if other is None or not sim._near(me, other) or other["asleep"] or other is me \
                    or quiet.get((me["id"], other["id"]), -999) >= tick:
                near = [b for b in ag if b is not me and not b["asleep"] and sim._near(me, b)
                        and quiet.get((me["id"], b["id"]), -999) < tick]
                other = rnd.choice(near) if near else None
            if r < 0.02:
                acts = [{"kind": "release"}]
            elif r < 0.04:  # another body
                cand = [a for a in adults if a is not me]
                if cand:
                    me, other = rnd.choice(cand), None
                    acts = [{"kind": "possess", "agent": me["id"]}]
            elif other is None:
                acts = [{"kind": "act", "action": "go_to", "place": rnd.choice(["market", "plaza", "field", "woods"])}]
            elif hour in (142, 143) or rnd.random() < 0.03:  # a mixed line, its listener now and then possessed and
                acts = _say_act(R11_WORDS["mixed"], other["id"])  # released at once: its answer never comes
                if rnd.random() < 0.5:
                    pending = [{"kind": "possess", "agent": other["id"]}, {"kind": "release"},
                               {"kind": "possess", "agent": me["id"]}]
                    quiet[(me["id"], other["id"])] = quiet[(other["id"], me["id"])] = tick + 200
            else:
                sym = rnd.choice(syms)
                if sym == "away":
                    acts = [{"kind": "act", "action": "go_to",
                             "place": next(p for p in ("woods", "plaza", "market", "field") if p != other["place"])}]
                    other = None
                elif sym == "release":
                    acts = [{"kind": "release"}]
                elif sym != "-":
                    acts = _say_act(R11_WORDS[sym].format(name=mind.name or "Bob"), other["id"])
        assert check.step(acts) == [], (config, seed, tick, acts)
    _end_clean(sim)
    assert not log_violations(es)
    seen = {}  # what it shows, by the tick it first shows it
    unheld = {u.parents[0] for u in of(es, "unheld")}  # the lines that held nothing
    for x in es:
        src = es[x.parents[-1]] if x.parents else None
        if x.kind == "trigger" and x.data.get("kind") == "reconnect":
            if src.kind == "said" and any(u.kind == "unheld" and u.parents[:1] == [src.id] for u in es[src.id:]):
                seen.setdefault(x.tick, set()).add("reconnect-off-unheld-line")
            elif src.kind == "reply" and src.data.get("held"):
                seen.setdefault(x.tick, set()).add("reconnect-off-unheld-reply")
            elif src.kind == "reply" and src.parents and es[src.parents[0]].kind == "mind_interpret":
                seen.setdefault(x.tick, set()).add("reconnect-off-question")
        elif x.kind == "activity" and src is not None and len(x.parents) == 1 and x.tick > src.tick \
                and (src.id in unheld or src.kind == "mind_answer" and src.parents[:1] and src.parents[0] in unheld):
            seen.setdefault(x.tick, set()).add("walk-later:" + src.kind)  # (on a line that held nothing)
        elif x.kind == "life" and src is not None and src.kind == "reply" and src.data.get("held") \
                and src.tick % TICKS_PER_DAY == 0:
            seen.setdefault(x.tick, set()).add("known-reply-new-day")
        elif x.kind == "price" and x.data.get("price") == 0:
            seen.setdefault(x.tick, set()).add("price-0")
        elif x.kind == "unheld":
            seen.setdefault(x.tick, set()).add("unheld:" + x.data["why"])
        elif x.kind == "tell" and x.parents[-1] != es[es[x.parents[0]].parents[0]].parents[0]:
            seen.setdefault(x.tick, set()).add("relay-earlier")
        elif x.kind == "reply" and x.data.get("tell_no") == SW.TW_RELAY_NO:  # (review of round 12: refused)
            seen.setdefault(x.tick, set()).add("relay-refused-unheld")
    return {k: t for t, ks in sorted(seen.items(), reverse=True) for k in ks}, es


# (config, seed, ticks): what each corpus world shows that rounds 11 and 12 found the Checker rejecting
R11_SLICE = {
    "walk-answer": ("core", 7, 501, {"walk-later:mind_answer", "known-reply-new-day", "reconnect-off-unheld-line"}),
    "walk-line": ("acts-off-buy-off", 14, 432, {"walk-later:said", "known-reply-new-day"}),
    "reconnect-reply": ("acts-off", 2, 485, {"reconnect-off-unheld-reply", "known-reply-new-day"}),  # (its turn acts)
    "ladder": ("ladder", 14, 318, {"reconnect-off-unheld-line", "known-reply-new-day"}),
    "zero": ("zero", 1, 68, {"price-0", "unheld:mixed"}),
}


@pytest.mark.parametrize("case", list(R11_SLICE))
def test_the_multi_day_corpus_worlds_are_clean_every_tick(tmp_path, case, no_engine_155):
    """Review of round 11's proof in small: corpus worlds over several midnights, each Checker-clean every tick and
    replayed, showing what the full corpus found rejected: a reply on a new day counted as a day of talking, reconnect
    wants off a line that held nothing and off its engine reply (the taint of a mixed reading ending at a reconnect,
    whose drive is genesis's), the listener walked by a listening or answer hold that later lines refreshed, a year
    of other prices, and a zero food price in force."""
    config, seed, ticks, want = R11_SLICE[case]
    seen, es = _r11_corpus_run(tmp_path, config, seed, ticks)
    assert want <= set(seen), seen
    unheld = {u.parents[0] for u in of(es, "unheld")}
    walks = [x for x in of(es, "activity") if len(x.parents) == 1 and x.tick > es[x.parents[0]].tick
             and (x.parents[0] in unheld or es[x.parents[0]].kind == "mind_answer"
                  and es[x.parents[0]].parents[:1] and es[x.parents[0]].parents[0] in unheld)]
    assert walks or not any(k.startswith("walk") for k in want)
    for x, forge in zip(walks[:2], ("coin", "actor")):  # forged: a walk that carries more, or walks someone else
        if forge == "coin":
            x.data["coin"] = 1
        else:
            x.actor = next(i for i in range(25) if i not in (x.actor, es[x.parents[0]].actor))
        assert any("no shape the engine emits there" in v for v in _at(promise_violations(es), x)), (case, forge)
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            assert not _at(promise_violations(es), x)


# --- Review of round 12 (Level 2's decision): a line that held nothing is never relayed, whatever selects it ----------
# The Checker no longer re-derives Claims._tell_claim (its named people, their cap of five, repeated mentions, earlier
# tells, an answer's `asks_of` or menu): the engine refuses every relay of such a line (TwoWay._tw_relays_unheld, the
# reply's `tell_no` "unheld") and the Checker fails every `tell` of one, whatever it cites (_e154_relay_violations).

R12_VARIANTS = ["cap", "repeat", "prior", "menu"]


def _r12_world(tmp_path, acts, variant, name):
    """The review's cap.py and menu.py worlds (seed 31): a mixed line that names agent 2 (after four others: `cap`; once,
    beside a follow-up naming agent 3 four times and 2: `repeat`; beside agent 3, whose genuine relay "Will you pass it
    on?" asks for first: `prior`; once, its follow-up naming 3 alone: `menu`), held nothing; then the follow-up whose
    answer names agent 2. Returns the world, its Checker, the listener, the follow-up's words, the `unheld`, the line and
    the log's length before it all."""
    sim, check, mind, other, line, newer, n = _r9_world(tmp_path, acts, name)
    simple = next(x for x in mind.interprets if x not in (line, newer))
    mixed = FLOW_LINES["mixed"][0]
    if variant == "cap":
        hello = "Hello #2."
        mind.interprets[hello] = dict(TW_CHAT, act="tells", quote=hello, also="nothing")
        mind.answers_by_line[hello] = {"says": "Hello."}
        assert check.step(_say_act(hello, other["id"])) == []
        assert check.step() == []
    line, newer = {"cap": ("#3 #4 #5 #6 #2. " + mixed, "Will you?"),
                   "repeat": ("#2. " + mixed, "Tell #3 #3 #3 #3 and #2 to come find me."),
                   "prior": ("#2 #3. " + mixed, simple),
                   "menu": ("#2. " + mixed, "Tell #3 to come find me.")}[variant]
    mind.interprets[line] = _r10_mind(_flags(acts), True, 0).interprets[mixed]
    mind.interprets[newer] = dict(TW_CHAT, act="tells", quote=newer, also="nothing")
    mind.answers_by_line[newer] = {"says": "Yes I will.", "tell": sim.state["agents"][2]["name"]}
    assert check.step(_say_act(line, other["id"])) == []
    u, said = _r9_unheld(sim, n)
    assert u.data["why"] == TW_MIXED_WHY
    assert check.step() == []
    if variant == "prior":  # (the genuine relay of the mixed line to agent 3 the review's prior.py took)
        p = "Will you pass it on?"
        mind.interprets[p] = dict(TW_CHAT, act="tells", quote=p, also="nothing")
        mind.answers_by_line[p] = {"says": "Yes.", "tell": sim.state["agents"][3]["name"]}
        assert check.step(_say_act(p, other["id"])) == []
        assert check.step() == []
        r = next(e for e in sim.events[said.id:] if e.kind == "reply" and e.data.get("says") == "Yes.")
        assert r.data.get("tell_no") == "unheld" and "tell" not in r.data
    return sim, check, other, newer, u, said, n


@pytest.mark.parametrize("mode", ["genuine", "engine", "forged"])
@pytest.mark.parametrize("variant", R12_VARIANTS)
@pytest.mark.parametrize("acts", [True, False])
def test_a_line_that_held_nothing_is_never_relayed_whatever_selects_it(tmp_path, monkeypatch, acts, variant, mode):
    """Review of round 12, #1-#3 (its cap.py, menu.py): a forged claim selection opened a relay of a mixed line named
    after four others (`cap`) or beside repeated mentions (`repeat`), after a genuine relay of it to someone else
    (`prior`), or to a recipient the answer's menu didn't offer (`menu`), each delivered later, and every check was clean.
    `engine`: the same selection forged (Claims._tell_claim returning the line, or the menu widened): the engine refuses
    the relay (the reply's `tell_no` "unheld", no `tell`). `forged`: with the engine's guard off as well, the `tell`
    fails the Checker, acts on and off, wherever and whenever it lands; quiet under the fixture. `genuine`: clean every
    tick, replayed, and no relay of the line."""
    sim, check, other, newer, u, said, n = _r12_world(tmp_path, acts, variant, f"r12{acts}{variant}{mode}")
    es = sim.events
    if mode != "genuine":
        if variant == "menu":
            answer_line = sim._answer_line

            def widened(a, occ, eid, out):
                menu = es[eid].data.get("tell")
                if a is not other or menu is None:
                    return answer_line(a, occ, eid, out)
                assert 2 not in menu and 3 in menu
                es[eid].data["tell"] = [*menu, 2]
                try:
                    return answer_line(a, occ, eid, out)
                finally:
                    es[eid].data["tell"] = menu

            monkeypatch.setattr(sim, "_answer_line", widened)
        else:
            tell_claim = sim._tell_claim
            monkeypatch.setattr(sim, "_tell_claim", lambda a, line, whom: next(
                c for c in a["claims"] if c["origin"] == said.id) if a is other and whom == 2 and line is not None
                else tell_claim(a, line, whom))
        if mode == "forged":
            monkeypatch.setattr(sim, "_tw_relays_unheld", lambda claim: False)
    found = check.step(_say_act(newer, other["id"]))
    found += check.step()
    monkeypatch.undo()
    for _ in range(3):
        found += check.step()
    later = next(e for e in es[said.id:] if e.kind == "said" and e.data["text"] == newer)
    r2 = next(e for e in es[later.id:] if e.kind == "reply" and es[e.parents[0]].parents[:1] == [later.id])
    relays = [t for t in of(es[n:], "tell") if t.data["claim"] == said.id]
    if mode == "genuine":
        assert found == [] and not relays
        _end_clean(sim)
        return
    if mode == "engine":
        assert found == [] and not relays and not of(es[n:], "told")
        assert r2.data.get("tell_no") == "unheld" and "tell" not in r2.data
        assert not promise_violations(es)
        return
    x, = relays
    assert x.parents == [r2.id, said.id] and r2.data.get("tell") == 2 == x.data["to"]
    assert any(NEVER_RELAYED in v for v in _at(found, x)), found
    assert any(NEVER_RELAYED in v for v in _at(promise_violations(es), x))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x)


def test_a_relay_of_a_line_that_held_nothing_fails_however_it_was_carried(tmp_path, monkeypatch):
    """The Checker's rule follows the claim to where it began (Claims._pass): a `tell` holding a copy of the line that a
    `told` or a villagers' `talk` handed on is a relay of that line too."""
    sim, check, other, newer, u, said, n = _r12_world(tmp_path, True, "repeat", "r12carried")
    es = sim.events
    for _ in range(2):
        assert check.step() == []
    third = next(i for i in range(3, 25) if i not in (other["id"], said.actor))
    tick = es[-1].tick
    told = Event(len(es), tick, "told", "rule", other["id"], {"to": third, "claim": said.id, "for": said.actor},
                 [len(es) - 1, len(es) - 1])
    talk = Event(len(es) + 1, tick, "talk", "chance", third, {"with": 4 if third != 4 else 5,
                                                              "claims": [[4 if third != 4 else 5, told.id]]}, [])
    hop2 = Event(len(es) + 2, tick, "tell", "rule", talk.data["with"],
                 {"to": 6, "claim": talk.id, "for": said.actor, "day": tick // TICKS_PER_DAY}, [talk.id])
    hop1 = Event(len(es) + 3, tick, "tell", "rule", third,
                 {"to": 7, "claim": told.id, "for": said.actor, "day": tick // TICKS_PER_DAY}, [told.id])
    es += [told, talk, hop2, hop1]
    found = promise_violations(es)
    for x in (hop2, hop1):
        assert any(NEVER_RELAYED in v and f"relays line {said.id}," in v for v in _at(found, x)), found
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not any(NEVER_RELAYED in v for v in promise_violations(es))


# --- Review of round 13 (Level 2's decision): a relay is judged in the log's order, opening and delivery -------------
# The engine can refuse only a relay of a line already known to hold nothing (TwoWay._tw_relays_unheld): a relay accepted
# before the line's `unheld` existed (its reading landed after the answer that took the relay on) is legitimate, and its
# later `told` fulfils it. A `tell` is a violation only where that `unheld` came first; it is the shape Claims._tell
# emits (an exact claim id, parents [its source, its claim], one tell a source); a `told` delivers the line its opening
# relayed (_e154_relay_violations), and an open relay holds its `tell`'s line (_e154_relay_state_violations).


def _r14_world(tmp_path, acts, reason, when, name, old=False):
    """The review's validlater.py (seed 31, 25 agents, say-back off): at t52 "Tell <agent 2> to come find me. I'll repay
    you 1 coin tomorrow." (its reading lands late, a repayment: it holds nothing), then "Will you?", whose answer names
    agent 2. `when` "before": asked at t53, so the relay is taken on at t54 before the `unheld`; "after": asked at t56,
    once the `unheld` stands. `reason` "released": the body released right after asking. `old`: under the fixture. Runs
    40 ticks with a Checker; returns the world, the violations, the line, its `unheld` and the log's length before it."""
    with pytest.MonkeyPatch.context() as mp:
        if old:
            _restore_153(mp)
        mind = Mind154()
        sim, check, me, other = _living_pair(tmp_path, mind, name, sayback=False, talk_acts=acts, talk_declare=False)
        es, n = sim.events, len(sim.events)
        who, quote = sim.state["agents"][2]["name"], "I'll repay you 1 coin tomorrow"
        line = f"Tell {who} to come find me. {quote}."
        mind.interprets[line] = promise("coin", quote=quote, hour="not said", day="tomorrow")
        mind.answers_by_line[line] = {"says": "All right.", "tell": "nobody"}
        for words in ("Will you?", "All right.", "Yes I will."):
            mind.interprets[words] = dict(TW_CHAT)
        mind.answers_by_line["Will you?"] = {"says": "Yes I will.", "tell": who}
        ask, found = {"before": 1, "after": 4}[when], []
        for t in range(40):
            acts_now = _say_act(line, other["id"]) if t == 0 else _say_act("Will you?", other["id"]) if t == ask else \
                [{"kind": "release"}] if t == ask + 1 and reason == "released" else []
            found += check.step(acts_now)
        said = next(e for e in es[n:] if e.kind == "said" and e.data["text"] == line)
        u = next((e for e in es[n:] if e.kind == "unheld" and e.data["line"] == said.id), None)
        if old:
            sim.finish()
        return sim, found, said, u, n


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("reason", ["repayment", "released"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_relay_taken_on_before_its_line_held_nothing_is_delivered_cleanly(tmp_path, acts, reason, when):
    """Review of round 13, #1 (its validlater.py): the relay of a line accepted at t54, before the line's late reading
    produced its `unheld` (a repayment), and its delivery at t80, were flagged; main accepts them and they replay. Now
    clean every tick, acts on and off, and the same bytes as main writes (the fixture). Asked after the `unheld` stands,
    the engine refuses the relay (`tell_no` "unheld": no tell, no delivery), clean. Released right after asking: no
    relay is taken on, clean."""
    sim, found, said, u, n = _r14_world(tmp_path, acts, reason, when, f"r14{acts}{reason}{when}")
    es = sim.events
    assert found == [] and u is not None
    tells, told = of(es[n:], "tell"), of(es[n:], "told")
    if reason == "repayment" and when == "before":
        x, = tells
        d, = told
        assert x.data["claim"] == said.id and said.id < x.id < u.id < d.id and d.parents[1] == x.id
        assert u.data["why"] == "repayment" and d.data["claim"] == said.id
    elif reason == "repayment":
        assert u.id < n + 200 and not tells and not told
        r = next(e for e in es[u.id:] if e.kind == "reply" and "tell_no" in e.data)
        assert r.data["tell_no"] == "unheld"
    else:
        assert not tells and not told
    _end_clean(sim)
    if when == "before":  # (the engine changes nothing here: main's log, byte for byte, and its verdicts)
        old, found_old, *_ = _r14_world(tmp_path, acts, reason, when, f"r14old{acts}{reason}{when}", old=True)
        assert found_old == [] and [e.to_json() for e in old.events] == [e.to_json() for e in es]


def _r14_forged_tell(sim, said, how):
    """Claims._tell, forged as the review's floatclaim.py and parent.py: the relay opened is of `said` (a line already
    known to hold nothing), and its `tell` logs the claim as a float (`float`) or as the ordinary line the answer took,
    the unheld line among its parents (`parent`)."""
    tell, es = sim._tell, sim.events

    def forged(a, whom, claim, parents, ask=None):
        tid = tell(a, whom, next(c for c in a["claims"] if c["origin"] == said.id), parents, ask)
        if how == "float":
            es[tid].data["claim"] = float(said.id)
        else:
            es[tid].data["claim"] = claim["id"]
            es[tid].parents.append(claim["id"])
        return tid
    return forged


def _r14_forged_told(sim, said):
    """Claims._told, forged as the review's swap.py: the delivery hands over the teller's claim of `said` (a line that
    held nothing before the relay opened) in place of the line its relay holds."""
    told, es = sim._told, sim.events

    def forged(y, x, eid, relay):
        tid = told(y, x, eid, relay)
        if tid is not None:
            es[tid].data["claim"] = next(c for c in y["claims"] if c["origin"] == said.id)["id"]
        return tid
    return forged


@pytest.mark.parametrize("how", ["float", "parent", "swap"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_forged_relay_opening_or_delivery_fails(tmp_path, monkeypatch, acts, how):
    """Review of round 13, #2 and #3 (its swap.py, floatclaim.py, parent.py; seed 31, the round-12 `repeat` world): an
    ordinary relay's delivery forged to carry the mixed line that held nothing (`swap`), and a relay of that line opened
    with its claim logged as a float (`float`) or as the ordinary line with the mixed one among its parents (`parent`),
    each delivered later, and every check was clean. Now the `tell` fails (not the engine's shape, and it cites a line
    that held nothing; its open relay holds another line than its claim) and so does the `told` (it delivers another
    line than its relay opened, or no relay the engine opened), acts on and off; quiet under the fixture."""
    sim, check, other, newer, u, said, n = _r12_world(tmp_path, acts, "repeat", f"r14{acts}{how}")
    es = sim.events
    found = check.step(_say_act(newer, other["id"]))
    if how == "swap":  # (the delivery, whenever it comes)
        monkeypatch.setattr(sim, "_told", _r14_forged_told(sim, said))
    else:  # (the answer's commit, the next tick)
        monkeypatch.setattr(sim, "_tell", _r14_forged_tell(sim, said, how))
        found += check.step()
        monkeypatch.undo()
    for _ in range(40):
        found += check.step()
    monkeypatch.undo()
    x, = of(es[n:], "tell")
    d, = of(es[n:], "told")
    assert d.parents[1] == x.id and u.id < x.id
    at_x, at_d = _at(found, x), _at(found, d)
    if how == "swap":
        assert x.data["claim"] != said.id and d.data["claim"] == said.id and not at_x, found
        assert any(SWAPPED in v for v in at_d) and any(NEVER_RELAYED in v for v in at_d), at_d
    else:
        assert type(x.data["claim"]) is (float if how == "float" else int)
        assert any(NOT_OPENED in v for v in at_x) and any(NEVER_RELAYED in v for v in at_x), at_x
        assert any(f"open tell {{'to': {x.data['to']}, 'origin': {said.id}," in v for v in found), found
        assert any(NOT_DELIVERED in v or SWAPPED in v for v in at_d) and any(NEVER_RELAYED in v for v in at_d), at_d
    assert _at(promise_violations(es), x) or _at(promise_violations(es), d)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _at(promise_violations(es), x) and not _at(promise_violations(es), d)
        assert not any("open tell" in v for v in state_violations(sim))


def _r14_bases(tmp_path):
    """Genuine logs holding relays opened and delivered: the review's validlater world (a relay of a line taken on
    before its `unheld`, delivered after it; acts on and off) and the round-12 `repeat` world (an ordinary relay taken on
    after a mixed line held nothing, delivered). Name -> (events, the line that held nothing)."""
    out = {}
    for acts in (True, False):
        sim, found, said, u, n = _r14_world(tmp_path, acts, "repayment", "before", f"b{acts}")
        assert found == []
        out[f"validlater-{acts}"] = (sim.events, said.id)
        sim, check, other, newer, u, said, n = _r12_world(tmp_path, acts, "repeat", f"r{acts}")
        assert check.step(_say_act(newer, other["id"])) == []
        for _ in range(30):
            assert check.step() == []
        out[f"repeat-{acts}"] = (sim.events, said.id)
    return out


def test_round13_mutations_of_relays_fail_the_checker(tmp_path):
    """Review of round 13: the fuzzer's relay class, over genuine logs (each clean) that open and deliver relays:
      i. every `tell` given its claim as a float, a string or a bool, and its parents reshaped (the line that held
         nothing appended or put first, the claim dropped or doubled, the two swapped, the source dropped);
      j. every `told` given its claim as a float, a string or a bool, any other line said to its teller (the line that
         held nothing among them), and its relay any other event;
      k. a `tell` of a line taken on before its `unheld`, moved to just after it (renumbered).
    Each flagged (promise_violations), and quiet under the fixture."""
    missed, counts = [], {}

    def tally(cls, es, *why):
        counts[cls] = counts.get(cls, 0) + 1
        found = promise_violations(es)
        if not found:
            missed.append((cls, *why))
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            if any(NOT_OPENED in v or NOT_DELIVERED in v or SWAPPED in v or LATER_LINE in v or NEVER_RELAYED in v
                   for v in promise_violations(es)):
                missed.append((cls, "fixture", *why))

    def mutated(es0, x, fn):
        es = list(es0)
        y = copy.deepcopy(x)
        fn(y)
        es[x.id] = y
        return es

    types = (("float", float), ("str", str), ("bool", lambda v: True))
    for name, (es0, sid) in _r14_bases(tmp_path).items():
        assert not promise_violations(es0), (name, promise_violations(es0))
        for x in of(es0, "tell"):
            for what, cast in types:
                tally("i", mutated(es0, x, lambda y: y.data.__setitem__("claim", cast(y.data["claim"]))), name, x.id,
                      what)
            src, cid = x.parents
            for what, ps in (("append", [src, cid, sid]), ("first", [sid, src, cid]), ("drop-claim", [src]),
                             ("double", [src, cid, cid]), ("swap", [cid, src]), ("drop-src", [cid])):
                if ps != x.parents and (what not in ("append", "first") or sid < x.id):
                    tally("i", mutated(es0, x, lambda y, ps=ps: setattr(y, "parents", list(ps))), name, x.id, what)
        for x in of(es0, "told"):
            for what, cast in types:
                tally("j", mutated(es0, x, lambda y: y.data.__setitem__("claim", cast(y.data["claim"]))), name, x.id,
                      what)
            opened = es0[es0[x.parents[1]].data["claim"]]
            lines = [e.id for e in es0[:x.id] if e.kind == "said" and e.data.get("with") == x.actor
                     and e.id != opened.id]
            assert sid in lines or sid == opened.id
            for o in lines:
                tally("j", mutated(es0, x, lambda y, o=o: y.data.__setitem__("claim", o)), name, x.id, f"line{o}")
            for other in (x.parents[0], sid, x.parents[1] - 1):
                tally("j", mutated(es0, x, lambda y, o=other: y.parents.__setitem__(1, o)), name, x.id, f"relay{other}")
        for x in of(es0, "tell"):  # k. a relay taken on before its line's `unheld`, moved after it
            u = next((e for e in es0 if e.kind == "unheld" and e.data.get("line") == x.data["claim"]), None)
            if u is not None and x.id < u.id:
                order = [e for e in es0[:u.id + 1] if e is not x] + [x] + list(es0[u.id + 1:])
                tally("k", _renumber(order), name, x.id, "after")
    assert not missed, missed
    assert counts["i"] >= 36 and counts["j"] >= 28 and counts["k"] >= 2, counts


# --- Review of round 14: a relay's line is followed hop by hop, exact ints throughout, into the state and the voice ---
# Every hop of a claim's chain (a `talk`'s claims entry, a `told`'s or `tell`'s claim, the origin a villager records) is
# an exact int the engine wrote, or the chain is malformed and fails closed (_e154_origin); every claim a villager holds
# (a delivered one included) began where the events that handed it on say, and a pass said aloud names that line
# (_e154_voiced_line); a `told` cites first the errand or talk it was delivered in.
UNRESOLVED = "whose origin can't be resolved"
HANDED = "the events that handed it on"
VOICED_LINE = "its source handed on"
FIRST_PARENT = "not the errand of its relay"
R15_MSGS = (UNRESOLVED, HANDED, VOICED_LINE, FIRST_PARENT, "delivered already", "handed on line")


def _r15_any(found, *msgs):
    return [v for v in found if any(m in v for m in (msgs or R15_MSGS))]


def _r15_follow(tmp_path, monkeypatch, acts, how, name):
    """The review's follow.py (seed 31, the round-12 `repeat` world): the mixed line agent 24 heard of in a villagers'
    talk (its claims entry logged as a float with `how` "float"), then agent 24's answer to "Hello." opening a relay of
    that line to agent 2 (`how` "int" or "float"; "clean": none), delivered later. Returns the world, the Checker's
    findings, the line and the talk."""
    sim, check, other, newer, u, said, n = _r12_world(tmp_path, acts, "repeat", name)
    es, ag = sim.events, sim.state["agents"]
    found = check.step(_say_act(newer, other["id"]))
    a = ag[24]
    sim.mind.interprets["Hello."] = dict(TW_CHAT, act="tells", quote="Hello.", also="nothing")
    sim.mind.answers_by_line["Hello."] = {"says": "Hi.", "tell": "nobody"}
    answer, talk = sim._answer_line, None

    def opened(actor, occ, eid, out):
        result = answer(actor, occ, eid, out)
        if actor is a and how != "clean":
            claim = next(z for z in a["claims"] if z["origin"] == said.id)
            assert sim._tell_no(actor, 2, claim, named=True) == SW.TW_RELAY_NO
            with monkeypatch.context() as mp:
                mp.setattr(sim, "_tw_relays_unheld", lambda c: False)
                assert sim._tell_no(actor, 2, claim, named=True) is None
                sim._do_tell(actor, eid, "tell", {"to": 2, "claim": claim["id"]})
        return result
    monkeypatch.setattr(sim, "_answer_line", opened)
    for i in range(55, 141):
        acts_now = _say_act("Hello.", 24) if i == 67 else []
        check.before(acts_now)
        sim.step(acts_now)
        if i == 65:
            talk, = [x for x in es if x.kind == "talk" and x.data.get("claims") == [[24, said.id]]]
            if how == "float":
                talk.data["claims"][0][1] = float(said.id)
        found += check.after()
    monkeypatch.undo()
    sim.finish()
    return sim, found, said, talk


@pytest.mark.parametrize("how", ["clean", "int", "float"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_float_claim_id_in_a_talk_does_not_hide_the_line_it_carries(tmp_path, monkeypatch, acts, how):
    """Review of round 14, #1 (its follow.py): agent 24 heard of the mixed line that held nothing in a talk whose claims
    entry was logged as [24, 344.0], then opened a relay of it, delivered to agent 2: every check was clean (the float
    ended the chain, and 344.0 == 344 passed the state check). Now the chain fails closed: the `tell` and the `told`
    hold a claim whose origin can't be resolved, the claim agent 24 (and later agent 2) holds began nowhere the events
    say, and the passes said aloud of it name no line their source handed on; acts on and off; quiet under the fixture.
    The int relay fails as a relay of a line that held nothing; untouched, the world is clean and replays."""
    sim, found, said, talk = _r15_follow(tmp_path, monkeypatch, acts, how, f"r15f{acts}{how}")
    es = sim.events
    tells = [x for x in es[talk.id:] if x.kind == "tell" and x.actor == 24]
    if how == "clean":
        assert found == [] and not tells
        assert not promise_violations(es) and not state_violations(sim)
        assert replay(es).state_hash() == sim.state_hash()
        return
    x, = tells
    d, = [e for e in es[x.id:] if e.kind == "told" and e.parents[1] == x.id]
    assert x.data["claim"] == talk.id and d.data["to"] == 2
    got = promise_violations(es)
    if how == "int":
        assert any(NEVER_RELAYED in v for v in _at(got, x)) and any(NEVER_RELAYED in v for v in _at(got, d))
    else:
        assert any(UNRESOLVED in v for v in _at(got, x)) and any(UNRESOLVED in v for v in _at(got, d)), got
        assert any(f"agent 24 claim {talk.id} " in v and HANDED in v for v in found), found
        assert any(f"agent 2 claim {d.id} " in v and HANDED in v for v in state_violations(sim))
        assert any(VOICED_LINE in v for v in got)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es), *R15_MSGS, NEVER_RELAYED) and not _r15_any(state_violations(sim))


def _r15_voice(tmp_path, monkeypatch, acts, forge, name):
    """The review's voice24.py (seed 31): a mixed line naming agent 24 held nothing; then "Tell #24 to come find me.",
    relayed and delivered, the teller's line said aloud. `forge`: Claims._pass hands agent 24 the mixed line in place of
    the one the `tell` and `told` name. Returns the world, the Checker's findings, the line, the `told` and the
    log's length before the relay."""
    sim, check, mind, other, _, _, n = _r9_world(tmp_path, acts, name)
    mixed = FLOW_LINES["mixed"][0]
    line, newer = "#24. " + mixed, "Tell #24 to come find me."
    mind.interprets[line] = _r10_mind(_flags(acts), True, 0).interprets[mixed]
    mind.interprets[newer] = dict(TW_CHAT, act="tells", quote=newer, also="nothing")
    mind.answers_by_line[newer] = {"says": "Yes I will.", "tell": sim.state["agents"][24]["name"]}
    found = check.step(_say_act(line, other["id"]))
    u, said = _r9_unheld(sim, n)
    found += check.step()
    m = len(sim.events)
    found += check.step(_say_act(newer, other["id"])) + check.step()
    assert found == []
    passed = sim._pass

    def swap(y, x, c, eid, relay=False):
        if forge and relay and y is other:
            c = next(z for z in y["claims"] if z["origin"] == said.id)
        return passed(y, x, c, eid, relay)
    monkeypatch.setattr(sim, "_pass", swap)
    for _ in range(68):
        found += check.step()
    monkeypatch.undo()
    d, = of(sim.events[m:], "told")
    return sim, found, said, d, m


@pytest.mark.parametrize("forge", [False, True])
@pytest.mark.parametrize("acts", [True, False])
def test_a_delivered_claim_holds_the_line_its_tell_and_told_name(tmp_path, monkeypatch, acts, forge):
    """Review of round 14, #2 (its voice24.py): `tell` 412 and `told` 497 name an ordinary line, but Claims._pass, forged,
    handed agent 24 the mixed line that held nothing (a delivered claim {id 497, origin 344, relay 1}), and the teller's
    line said aloud cited [call, 497, 344]: every check was clean. Now every claim a villager holds began where the
    events that handed it on say (id -> `told` -> its teller's claim -> origin), the passes said aloud from it name that
    line, and so does a pass waiting to be said: all fail, acts on and off, and are quiet under the fixture. Untouched,
    clean every tick and replayed."""
    sim, found, said, d, m = _r15_voice(tmp_path, monkeypatch, acts, forge, f"r15v{acts}{forge}")
    es = sim.events
    sim.finish()
    v = [e for e in es[d.id:] if e.kind == "voiced" and e.parents[1:2] == [d.id]]
    if not forge:
        assert found == [] and not promise_violations(es) and not state_violations(sim)
        assert replay(es).state_hash() == sim.state_hash() and d.data["claim"] != said.id
        assert v and all(x.data["claim"] == x.parents[2] != said.id for x in v)
        return
    assert d.data["claim"] != said.id and any(f"agent 24 claim {d.id} (origin {said.id})" in v_ for v_ in found), found
    assert any(f"'origin': {said.id}, 'event': {d.id}" in v_ and "handed on line" in v_ for v_ in found), found
    assert v and all(x.data["claim"] == said.id for x in v)
    got = promise_violations(es)
    assert all(any(VOICED_LINE in f for f in _at(got, x)) for x in v), got
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es)) and not _r15_any(state_violations(sim))


@pytest.mark.parametrize("first", ["genesis", "tell", "line", "said", "talk", "errand"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_told_cites_first_the_errand_or_talk_it_was_delivered_in(tmp_path, acts, first):
    """Review of round 14 (non-blocking, its firstparent.py): a genuine delivery's first parent replaced by genesis, its
    own `tell`, the line that `tell` relays, the line that held nothing, a talk the two didn't have, or another relay's
    errand passed. Claims._told's first parent is Sim's `tell_due` errand of that relay (its teller's, to the same
    person for the same player) or the talk pair of the two it was delivered in, that tick: each fails, acts on and
    off, quiet under the fixture; untouched it is clean (test_a_relay_taken_on_before..., _r14_bases)."""
    sim, check, other, newer, u, said, n = _r12_world(tmp_path, acts, "repeat", f"r15p{acts}{first}")
    assert check.step(_say_act(newer, other["id"])) == []
    for _ in range(42):
        assert check.step() == []
    es = list(sim.events)
    d, = of(es[n:], "told")
    t = es[d.parents[1]]
    talks = [e for e in es[:d.id] if e.kind == "talk" and {e.actor, e.data.get("with")} != {d.actor, d.data["to"]}]
    errands = [e for e in es[:d.id] if e.kind == "tell_due" and e.parents != [t.id]]
    pick = {"genesis": 0, "tell": t.id, "line": t.data["claim"], "said": said.id,
            "talk": talks[-1].id if talks else None, "errand": errands[-1].id if errands else d.parents[0]}[first]
    if first == "errand" and not errands:  # (one errand only: the same, a tick later than its delivery)
        e0 = copy.deepcopy(es[pick])
        e0.tick = d.tick + 1
        es[pick] = e0
    else:
        assert pick is not None and pick != d.parents[0]
        y = copy.deepcopy(d)
        y.parents[0] = pick
        es[d.id] = y
    assert any(FIRST_PARENT in v for v in _at(promise_violations(es), d)), promise_violations(es)
    with pytest.MonkeyPatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es))


def _r15_bases(tmp_path):
    """Genuine worlds (each clean, every tick) holding relays opened and delivered, claims passed in talks and said
    aloud: _r14_bases' validlater world and the voice24 world, acts on and off. Name -> (world, the line that held
    nothing)."""
    out = {}
    for acts in (True, False):
        sim, found, said, u, n = _r14_world(tmp_path, acts, "repayment", "before", f"b15{acts}")
        assert found == []
        out[f"validlater-{acts}"] = (sim, said.id)
        with pytest.MonkeyPatch.context() as mp:
            sim, found, said, d, m = _r15_voice(tmp_path, mp, acts, False, f"v15{acts}")
        assert found == []
        out[f"voice-{acts}"] = (sim, said.id)
    return out


def test_round14_mutations_of_a_relays_chain_fail_the_checker(tmp_path):
    """Review of round 14: the fuzzer's chain class, over genuine worlds (_r15_bases, each clean):
      l. a talk's claims entry (one a pass said aloud or a `tell` follows), its claim or receiver a float, str or bool;
      m. a `told`'s `to` a float, str or bool; its first parent genesis, its `tell`, that tell's line, the line that held
         nothing, a talk the two didn't have, another relay's errand;
      n. a pass said aloud (or its answer): its `claim` and last parent together, or either alone, a float, str or bool,
         the line that held nothing, or another line; its source another `told` or talk that handed on another line
         (one handing the same line on is the line's own: whose talk it was is voice_violations', as on main);
      o. in the final state, a held claim's origin (a delivered one's included) a float or bool (main's state check
         raises on a str, or on any id but an int: no verdict to compare), the line that held nothing or another origin;
         an open relay's origin a float or bool.
    Log mutations are flagged by promise_violations, state ones by state_violations; all quiet under the fixture."""
    missed, counts = [], {}

    def tally(cls, es, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not promise_violations(es):
            missed.append((cls, *why))
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            if _r15_any(promise_violations(es), *R15_MSGS, NEVER_RELAYED, NOT_OPENED, NOT_DELIVERED, SWAPPED):
                missed.append((cls, "fixture", *why))

    def stally(cls, sim, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not _r15_any(state_violations(sim), HANDED, "open tell", "handed on line"):
            missed.append((cls, *why))
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            if _r15_any(state_violations(sim), HANDED, "open tell", "handed on line"):
                missed.append((cls, "fixture", *why))

    def mutated(es0, x, fn):
        es = list(es0)
        y = copy.deepcopy(x)
        fn(y)
        es[x.id] = y
        return es

    types = (("float", float), ("str", str), ("bool", lambda v: True))
    for name, (sim, sid) in _r15_bases(tmp_path).items():
        es0 = sim.events
        assert not promise_violations(es0) and not state_violations(sim), name
        voiced = [e for e in es0 if e.kind == "voiced" and e.data.get("turn") in ("pass", "heard")]
        followed = {(e.parents[1], e.data["to"]) for e in voiced if e.data["turn"] == "pass"} \
            | {(x.data["claim"], x.actor) for x in of(es0, "tell")}
        for tid, who in sorted(followed):  # l
            talk = es0[tid]
            if talk.kind != "talk":
                continue
            k = next(i for i, c in enumerate(talk.data["claims"]) if c[0] == who)
            for j in (0, 1):
                for what, cast in types:
                    tally("l", mutated(es0, talk, lambda y, k=k, j=j, cast=cast: y.data["claims"][k].__setitem__(
                        j, cast(y.data["claims"][k][j]))), name, tid, k, j, what)
        for d in of(es0, "told"):  # m
            for what, cast in types:
                tally("m", mutated(es0, d, lambda y, cast=cast: y.data.__setitem__("to", cast(y.data["to"]))), name,
                      d.id, "to", what)
            t = es0[d.parents[1]]
            talks = [e.id for e in es0[:d.id] if e.kind == "talk"
                     and {e.actor, e.data.get("with")} != {d.actor, d.data["to"]}][-1:]
            errands = [e.id for e in es0[:d.id] if e.kind == "tell_due" and e.parents != [t.id]][-1:]
            for p in {0, t.id, t.data["claim"], sid, *talks, *errands} - {d.parents[0]}:
                tally("m", mutated(es0, d, lambda y, p=p: y.parents.__setitem__(0, p)), name, d.id, "first", p)
        for v in voiced:  # n
            line = v.data["claim"]
            others = [e.id for e in es0[:v.id] if e.kind == "said" and e.id != line][-2:]
            for what, cast in types:
                tally("n", mutated(es0, v, lambda y, cast=cast: (y.data.__setitem__("claim", cast(line)),
                                                                y.parents.__setitem__(2, cast(line)))), name, v.id, what)
                tally("n", mutated(es0, v, lambda y, cast=cast: y.data.__setitem__("claim", cast(line))), name, v.id,
                      "claim", what)
                tally("n", mutated(es0, v, lambda y, cast=cast: y.parents.__setitem__(2, cast(line))), name, v.id,
                      "parent", what)
            for o in {sid, *others} - {line}:
                tally("n", mutated(es0, v, lambda y, o=o: (y.data.__setitem__("claim", o), y.parents.__setitem__(2, o))),
                      name, v.id, "line", o)
            if v.data["turn"] == "pass":
                src = es0[v.parents[1]]
                alt = [e.id for e in es0[:v.id] if e.kind in ("told", "talk") and e.id != src.id
                       and (e.kind == "told" or e.data.get("claims"))
                       and _e154_origin(es0, e.id, v.data["to"]) != line][-2:]
                for o in alt:
                    tally("n", mutated(es0, v, lambda y, o=o: y.parents.__setitem__(1, o)), name, v.id, "source", o)
        origins = sorted({c["origin"] for a in sim.state["agents"] for c in a.get("claims", [])})
        for a in sim.state["agents"]:  # o
            for c in a.get("claims", []):
                for val in (float(c["origin"]), True, *({sid, *origins[:2]} - {c["origin"]})):
                    old, c["origin"] = c["origin"], val
                    stally("o", sim, name, a["id"], c["id"], old, repr(val), c.get("relay"))
                    c["origin"] = old
            for r in a.get("relays", []):
                for val in (float(r["origin"]), True):
                    old, r["origin"] = r["origin"], val
                    stally("o", sim, name, a["id"], "relay", repr(val))
                    r["origin"] = old
        assert not state_violations(sim), name
    assert not missed, missed
    assert all(counts.get(k, 0) >= n for k, n in (("l", 150), ("m", 24), ("n", 500), ("o", 350))), counts


# ---------------------------------------------------------------------------------------------------------------------
# Review of round 15 (_e154_relay_violations, _e154_talk_claims, _e154_relay_state_violations)
R16_BOTH = "a talk hands each way a tell or a claim, never both"
R16_TWICE = "a talk hands each way at most one tell"
R16_RELAY_CLAIM = "a claim delivered for a tell is held by"
R16_TALK_FROM = "is from the other of its two"
R16_TALK_CLAIMS = "not the claims a talk passes"
R16_MALFORMED = "can't read"
R16_MSGS = (*R15_MSGS, R16_BOTH, R16_TWICE, R16_RELAY_CLAIM, R16_TALK_FROM, R16_TALK_CLAIMS, R16_MALFORMED)


def _r16_parity(es, starts=()):
    """Incremental vs full: every Engine 154 rule reads the whole prefix and reports only from `start` on, so the
    violations from any `start` are exactly the full scan's at or after it (each "event N: ..."). Over every start a
    violation stands at, the one after it, 0, the end and `starts`."""
    full = _engine_154_violations(es, 0)
    at = lambda v: int(v.split(":", 1)[0].split()[1])  # noqa: E731
    ids = {at(v) for v in full}
    for s in sorted({0, len(es), *ids, *(i + 1 for i in ids), *starts}):
        assert sorted(_engine_154_violations(es, s)) == sorted(v for v in full if at(v) >= s), (s, full)
    return full


def _r16_samepair(tmp_path, monkeypatch, acts, forge, name):
    """The review's samepair.py (seed 31, the voice24 world): a mixed line naming agent 24 held nothing; then "Tell #24
    to come find me.", relayed and delivered in a talk. `forge`: during the delivery the talk is edited to pass agent 24
    the line that held nothing ([[24, line]], citing it) and Claims._pass is redirected to that talk with `relay`, so
    agent 24 holds {id the talk, origin the line, relay 1}. Returns the world, the Checker's findings, the line, the
    `told` and the talk."""
    sim, check, mind, other, _, _, n = _r9_world(tmp_path, acts, name)
    mixed = FLOW_LINES["mixed"][0]
    line, newer = "#24. " + mixed, "Tell #24 to come find me."
    mind.interprets[line] = _r10_mind(_flags(acts), True, 0).interprets[mixed]
    mind.interprets[newer] = dict(TW_CHAT, act="tells", quote=newer, also="nothing")
    mind.answers_by_line[newer] = {"says": "Yes I will.", "tell": sim.state["agents"][24]["name"]}
    found = check.step(_say_act(line, other["id"]))
    u, said = _r9_unheld(sim, n)
    found += check.step()
    m = len(sim.events)
    found += check.step(_say_act(newer, other["id"])) + check.step()
    assert found == []
    es, passed, seen = sim.events, sim._pass, []

    def swap(y, x, c, eid, relay=False):
        if relay and y is other:
            talk = es[es[eid].parents[0]]
            seen.append(talk)
            if forge:
                assert talk.kind == "talk" and not talk.data.get("claims")
                talk.data["claims"] = [[x["id"], said.id]]
                talk.parents.append(said.id)
                eid, c = talk.id, next(z for z in y["claims"] if z["id"] == said.id)
        return passed(y, x, c, eid, relay)
    monkeypatch.setattr(sim, "_pass", swap)
    for _ in range(68):
        found += check.step()
    monkeypatch.undo()
    sim.finish()
    d, = of(es[m:], "told")
    talk, = seen
    return sim, found, said, d, talk


@pytest.mark.parametrize("forge", [False, True])
@pytest.mark.parametrize("acts", [True, False])
def test_a_claim_passed_in_a_talk_is_never_a_delivered_one(tmp_path, monkeypatch, acts, forge):
    """Review of round 15 (blocking, its samepair.py): a legitimate relay of an ordinary line is delivered in a talk; the
    talk, forged, also passes agent 24 the mixed line that held nothing, and the delivery's pass goes to that talk with
    `relay`. Agent 24 held {id the talk, origin the line, relay 1} and its prompt said the player asked for the line to
    be passed on; every check was clean. Now a claim marked `relay` is held only by the id of a `told` to its holder
    from its teller (and every such claim is marked), and a talk hands each way a tell or a claim, never both (sim_talk's
    pair): the Checker, promise_violations and state_violations fail it, acts on and off, at the `told`; quiet under the
    fixture. Untouched, clean every tick and replayed. Incremental reports equal the full scan's from every start."""
    sim, found, said, d, talk = _r16_samepair(tmp_path, monkeypatch, acts, forge, f"r16s{acts}{forge}")
    es, a = sim.events, sim.state["agents"][24]
    assert d.parents[0] == talk.id and talk.kind == "talk" and d.data["to"] == 24
    got = _r16_parity(es)
    if not forge:
        assert found == [] and not promise_violations(es) and not state_violations(sim) and not got
        assert replay(es).state_hash() == sim.state_hash()
        assert [c["id"] for c in a["claims"] if c.get("relay")] == [d.id]
        return
    assert {"id": talk.id, "origin": said.id, "relay": 1}.items() <= next(
        c for c in a["claims"] if c["id"] == talk.id).items()
    assert any(f"agent 24 claim {talk.id} " in v and R16_RELAY_CLAIM in v for v in found), found
    assert any(R16_BOTH in v for v in _at(found, d)), found
    assert any(R16_BOTH in v for v in _at(promise_violations(es), d))
    assert any(R16_RELAY_CLAIM in v for v in state_violations(sim))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es), *R16_MSGS) and not _r15_any(state_violations(sim), *R16_MSGS)


@pytest.mark.parametrize("when", ["same", "later"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_second_delivery_is_seen_from_any_start(tmp_path, monkeypatch, acts, when):
    """Review of round 15 (non-blocking, its dup.py): a genuine delivery duplicated, right after it (`same`) or at the
    end of the log (`later`): the full scan flagged it, but promise_violations(events, its id), a Checker's tick, didn't
    (what was delivered was built only from `start`). Now every 154 rule builds its state from the whole prefix: the
    incremental report holds it, and equals the full scan's from every start; quiet under the fixture."""
    sim, found, said, d, m = _r15_voice(tmp_path, monkeypatch, acts, False, f"r16d{acts}{when}")
    es0 = sim.events
    x = copy.deepcopy(d)
    if when == "same":
        x.id = d.id + 1
        es = es0[:x.id] + [x]
    else:
        x.id, x.tick = len(es0), es0[-1].tick
        es = es0 + [x]
    assert not _engine_154_violations(es0, 0)
    assert any("delivered already" in v for v in _at(promise_violations(es, x.id), x)), promise_violations(es, x.id)
    if when == "same":
        assert any(R16_TWICE in v for v in _at(promise_violations(es, x.id), x))
    else:
        assert any(FIRST_PARENT in v for v in _at(promise_violations(es, x.id), x))
    _r16_parity(es, range(d.id - 3, len(es)))
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es), *R16_MSGS) and not _r15_any(promise_violations(es, x.id), *R16_MSGS)


@pytest.mark.parametrize("value", [None, "24", 24.0, True, [24]])
@pytest.mark.parametrize("field", ["with", "actor"])
@pytest.mark.parametrize("acts", [True, False])
def test_a_malformed_talk_participant_fails_closed(tmp_path, monkeypatch, acts, field, value):
    """Review of round 15 (non-blocking, its dup.py): the talk a delivery was made in, its `with` set to None, raised a
    TypeError sorting the two. Every participant is read as an exact int first: a delivery in a talk with a malformed
    one (None, a str, a float, a bool, a list, its `with` or its actor) cites no talk of the two (a violation at the
    `told`), and a talk passing claims between them is not the talk's shape; nothing raises, incrementally or not;
    quiet under the fixture (with the 153 rule, which never reads it)."""
    sim, found, said, d, m = _r15_voice(tmp_path, monkeypatch, acts, False, f"r16w{acts}{field}{value!r}")
    es = list(sim.events)
    talk = copy.deepcopy(es[d.parents[0]])
    assert talk.kind == "talk"
    if field == "with":
        talk.data["with"] = value
    else:
        talk.actor = value
    es[talk.id] = talk
    got = promise_violations(es)
    assert any(FIRST_PARENT in v for v in _at(got, d)), got
    assert any(FIRST_PARENT in v for v in _at(promise_violations(es, d.id), d))
    with_claims = copy.deepcopy(talk)
    with_claims.data["claims"] = [[24 if field == "actor" else 0, said.id]]
    with_claims.parents.append(said.id)
    es2 = list(es)
    es2[talk.id] = with_claims
    assert any(R16_TALK_CLAIMS in v for v in _at(promise_violations(es2), talk))
    _r16_parity(es)
    _r16_parity(es2)
    with monkeypatch.context() as mp:
        _restore_153(mp)
        assert not _r15_any(promise_violations(es), *R16_MSGS) and not _r15_any(promise_violations(es2), *R16_MSGS)


def _r16_parity_at(es, starts):
    """_r16_parity at the given starts only (the fuzzer's: the mutated event, the one after it, those it touches)."""
    full = _engine_154_violations(es, 0)
    at = lambda v: int(v.split(":", 1)[0].split()[1])  # noqa: E731
    for s in sorted({0, *starts}):
        assert sorted(_engine_154_violations(es, s)) == sorted(v for v in full if at(v) >= s), (s, full)
    return full


def test_round15_mutations_of_relay_flags_and_talk_passes_fail_the_checker(tmp_path):
    """Review of round 15: the fuzzer's relay-flag and talk-pass classes, over genuine worlds (_r15_bases and the
    samepair world untouched, each clean):
      p. in the final state, a delivered claim's `relay` a bool, 2, "1", 1.0, 0 or None, or dropped; its `from` its
         holder, a third villager, None or a str; a claim passed in a talk or said first-hand marked `relay` 1; a talk's
         claim from its holder or a third villager;
      q. the talk a `told` was delivered in also passing the same listener a claim (the line it delivers, cited, or the
         line that held nothing, uncited); a second `told` that way in the one talk; a talk's `claims` empty, an entry
         twice, a third entry, a receiver outside the two, a claim it doesn't cite or not earlier than it;
      r. a talk a `told`, a pass said aloud or a claims entry cites: its `with` or actor None, a str, a float, a bool or
         a list; a `told`'s `to` None or a list, its actor None, a str or a float.
    Every log mutation is flagged by promise_violations and none raises; incremental reports equal the full scan's from
    the mutated event (and the one after it); state mutations are flagged by state_violations; all quiet under the
    fixture."""
    missed, counts = [], {}
    log_msgs = (*R16_MSGS, NEVER_RELAYED, NOT_OPENED, NOT_DELIVERED, SWAPPED)

    def tally(cls, es, starts, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not _r15_any(promise_violations(es), *log_msgs):
            missed.append((cls, *why))
        _r16_parity_at(es, {s for x in starts for s in (x, x + 1)})
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            if _r15_any(promise_violations(es), *log_msgs):
                missed.append((cls, "fixture", *why))

    def stally(cls, sim, *why):
        counts[cls] = counts.get(cls, 0) + 1
        if not _r15_any(state_violations(sim), R16_RELAY_CLAIM, R16_TALK_FROM, HANDED):
            missed.append((cls, *why))
        with pytest.MonkeyPatch.context() as mp:
            _restore_153(mp)
            if _r15_any(state_violations(sim), *R16_MSGS):
                missed.append((cls, "fixture", *why))

    def mutated(es0, x, fn):
        es = list(es0)
        y = copy.deepcopy(x)
        fn(y)
        es[x.id] = y
        return es

    bases = _r15_bases(tmp_path)
    with pytest.MonkeyPatch.context() as mp:
        sim, found, said, d, talk = _r16_samepair(tmp_path, mp, True, False, "r16f")
    assert found == []
    bases["samepair"] = (sim, said.id)
    for name, (sim, sid) in bases.items():
        es0, ag = sim.events, sim.state["agents"]
        assert not promise_violations(es0) and not state_violations(sim) and not _r16_parity(es0), name
        for a in ag:  # p
            for c in a.get("claims", []):
                src = es0[c["id"]]
                third = next(i for i in range(len(ag)) if i not in (a["id"], c["from"], src.actor))
                if c.get("relay"):
                    for val in (True, 2, "1", 1.0, 0, None, "<drop>"):
                        old = c.pop("relay")
                        if val != "<drop>":
                            c["relay"] = val
                        stally("p", sim, name, a["id"], c["id"], "relay", repr(val))
                        c.pop("relay", None)
                        c["relay"] = old
                else:
                    c["relay"] = 1
                    stally("p", sim, name, a["id"], c["id"], "relay added", src.kind)
                    del c["relay"]
                if c.get("relay") or src.kind == "talk":
                    for val in (a["id"], third, None, "x"):
                        old, c["from"] = c["from"], val
                        stally("p", sim, name, a["id"], c["id"], "from", repr(val))
                        c["from"] = old
        assert not state_violations(sim), name
        for d in of(es0, "told"):  # q
            t = es0[d.parents[0]]
            if t.kind != "talk":
                continue
            tally("q", mutated(es0, t, lambda y, d=d: (y.data.__setitem__("claims", [*y.data.get("claims", []),
                                                                                    [d.data["to"], d.data["claim"]]]),
                                                     y.parents.__setitem__(slice(None),
                                                                           sorted({*y.parents, d.data["claim"]})))),
                  (t.id, d.id), name, d.id, "both, cited")
            tally("q", mutated(es0, t, lambda y, d=d: y.data.__setitem__("claims", [*y.data.get("claims", []),
                                                                                   [d.data["to"], sid]])),
                  (t.id, d.id), name, d.id, "both, the line that held nothing")
            x = copy.deepcopy(d)
            x.id = d.id + 1
            tally("q", es0[:x.id] + [x], (d.id, x.id), name, d.id, "a second told that way")
        for t in of(es0, "talk"):
            cs = t.data.get("claims")
            if not cs:
                continue
            third = next(i for i in range(len(ag)) if i not in (t.actor, t.data["with"]))
            for how, fn in (
                    ("empty", lambda y: y.data.__setitem__("claims", [])),
                    ("twice", lambda y: y.data["claims"].append(list(y.data["claims"][0]))),
                    ("third entry", lambda y: y.data["claims"].extend([[y.actor, y.parents[0]], [y.data["with"],
                                                                                                 y.parents[0]]])),
                    ("outsider", lambda y, third=third: y.data["claims"][0].__setitem__(0, third)),
                    ("uncited", lambda y: y.parents.remove(y.data["claims"][0][1])),
                    ("later", lambda y: y.data["claims"][0].__setitem__(1, y.id)),
                    ("not a list", lambda y: y.data.__setitem__("claims", {"a": 1})),
                    ("entry a tuple", lambda y: y.data["claims"].__setitem__(0, tuple(y.data["claims"][0])))):
                tally("q", mutated(es0, t, fn), (t.id,), name, t.id, how)
        cited = {e.parents[0] for e in of(es0, "told")} | {t.id for t in of(es0, "talk") if t.data.get("claims")} \
            | {e.parents[1] for e in es0 if e.kind == "voiced" and e.data.get("turn") == "pass"}
        for tid in sorted(cited):  # r
            t = es0[tid]
            if t.kind != "talk":
                continue
            w, b = t.data["with"], t.actor
            for val in (None, "x", str(w), float(w), True, [w]):
                tally("r", mutated(es0, t, lambda y, val=val: y.data.__setitem__("with", val)), (t.id,), name, tid,
                      "with", repr(val))
            for val in (None, str(b), float(b)):
                tally("r", mutated(es0, t, lambda y, val=val: setattr(y, "actor", val)), (t.id,), name, tid, "actor",
                      repr(val))
        for d in of(es0, "told"):
            for val in (None, [d.data["to"]]):
                tally("r", mutated(es0, d, lambda y, val=val: y.data.__setitem__("to", val)), (d.id,), name, d.id,
                      "to", repr(val))
            for val in (None, str(d.actor), float(d.actor)):
                tally("r", mutated(es0, d, lambda y, val=val: setattr(y, "actor", val)), (d.id,), name, d.id,
                      "actor", repr(val))
    assert not missed, missed
    assert all(counts.get(k, 0) >= n for k, n in (("p", 400), ("q", 500), ("r", 600))), counts


@pytest.mark.parametrize("why", ["shape", "mixed", "unsure", "place", "bring"])
def test_unheld_answers_preserve_here_list_in_crowded_place(tmp_path, why):
    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, name=why)
    if why == "mixed":
        _, line, read = _relay_line(sim, me, other, "meet")
    elif why == "place":
        line = "Let's meet at the river tomorrow at noon."
        read = {**_deal_read("proposes", by="both", what="meeting", quote=line),
                "day": "tomorrow", "hour": "12", "where": SW.OFF_LIST}
    elif why == "bring":
        line = "Can you bring me 20 food tomorrow?"
        read = _deal_read("proposes", by="listener", what="food", count="20", quote=line)
        read.update(day="tomorrow")
    else:
        line = SHAPE_LINE
        read = _shape_read()
        if why == "unsure":
            read.update(sure="unsure")
    mind.interprets[line] = read
    req, _ = _say(sim, check, me, other, line, mind)
    if why == "bring":
        assert req.view["occasion"].get("bring") == "unheld"
        assert NOTHING_CHANGES in req.prompt
    else:
        assert req.view["occasion"].get("unheld") == why
    now_sec = req.prompt.split("# Now (answer)\n", 1)[1]
    here = now_sec.split("Here: ", 1)[1].split(". Your family", 1)[0]
    assert req.view["present"]
    assert me["name"] in here and " people" not in here
    _end_clean(sim)


def test_tell_verb_refuses_unheld_claim(tmp_path):
    from asiimov.verbs import VERBS

    mind = Mind154()
    sim, check, me, other = _living_pair(tmp_path, mind, name="verb")
    name, line, rd = _relay_line(sim, me, other, "meet")
    mind.interprets[line] = rd
    target = next(a["id"] for a in sim.state["agents"] if a["name"] == name)
    _, events = _say(sim, check, me, other, line, mind)
    unheld, = of(events, "unheld")
    _, events2 = _say(sim, check, me, other, PLAIN, mind)
    _, answer = _answer_reply(sim, events2, me, other, PLAIN)
    claim = next(c for c in other["claims"] if c["origin"] == unheld.data["line"])
    assert sim._tw_relays_unheld(claim) is True
    assert sim._tell_no(other, target, claim, named=True) == "unheld"
    eid = getattr(sim, VERBS["tell"]["handler"])(other, answer.id, "tell", {"to": target, "claim": claim["id"]})
    rcpt = sim.events[eid]
    assert rcpt.kind == "receipt" and rcpt.data["action"] == "tell"
    assert rcpt.data["ok"] is False and rcpt.data["why"] == "unheld"
    assert not other.get("relays")
    for fn in (living_violations, wants_violations, state_violations):
        assert fn(sim) == []
    assert not promise_violations(sim.events) and not declared_violations(sim.events)
