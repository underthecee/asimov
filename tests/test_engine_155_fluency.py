"""Engine 155, Track A: fluency, context relays, the spoken cap and say-back chips (live playtest
20261217T034545Z-4b00eb30e33ace84; blind playtest 154, p2 and p3).

1. UNHELD_USE_MIND_SAYS: an answer to a line that held nothing speaks the villager's own words (cleaned as any reply:
   whitespace, "#id", SAY_MAX), with no `held`; only an empty or failed reply falls back to the engine's line with
   `held` "unheld". Every guard of the turn stays: its note, no agenda, no aim set, no vow, bring reading or relay.
2. SPOKEN_CALLS: 40 answers a day to the player's lines, not 8; invariants read it through the module.
3. HOME_INVITE_MINE: "come over" (stop / drop / swing by, come round / by) carries the speaker's home, never the
   listener's.
4. CONTEXT_RELAY: a line asking the listener to send someone to come, by name or by "him" / "her" / "them" right after
   the listener's own reply named them, offers that person to the answer's `tell` and is not unheld "shape".
5. SAYBACK_CHIP_OK: the `agree` / `decline` chip answers a standing say-back ask as a typed yes or no does.
Each seam patched back restores Engine 154 (the rollback test; the whole of test_engine_154_promises passes with all
five patched back).
"""
import copy
import json

import pytest

from asiimov import invariants as INV, lexicon as L, sim as S, sim_twoway as SW
from asiimov.claims import asks_come
from asiimov.events import Event
from asiimov.interpret import home
from asiimov.invariants import Checker, _e154_chains, _engine_154_violations, log_violations, promise_violations
from asiimov.minds import MindReply
from asiimov.sim_base import SAY_MAX
from asiimov.sim_twoway import UNHELD_ANSWER, UNHELD_SAY, tw_anchor
from test_coherent_presence_146 import _deal_read
from test_engine_153 import Play153Mind
from test_engine_154_promises import (
    FUZZ_CLOSED, SHAPE_LINE, _answer_reply, _end_clean, _flags, _fuzz_benign, _living_pair, _relay_line, _renumber,
    _say, _say_act, _shape_read,
)
from test_sayback_and_acts_bridge import LINE, complete, drafts, step, world
from test_twoway import CHAT, of


def _off(monkeypatch, *names):
    """Patch the named Track A seams (all five by default) back to Engine 154."""
    seams = {"says": (SW, "UNHELD_USE_MIND_SAYS", False), "spoken": (S, "SPOKEN_CALLS", 8),
             "home": (L, "HOME_INVITE_MINE", False), "relay": (SW, "CONTEXT_RELAY", False),
             "chip": (SW, "SAYBACK_CHIP_OK", False)}
    for k in names or seams:
        monkeypatch.setattr(*seams[k])


def _held_nothing(text):
    """A reading of `text` that holds nothing ("shape": a proposal that opens with a yes)."""
    rd = _deal_read("proposes", by="both", what="meeting", quote=text)
    rd.update(answer="yes", day="tomorrow", hour="10", where="the plaza")
    return rd


# ---------------------------------------------------------------------------------------------------------------------
# 1. An unheld turn speaks the villager's own words
# ---------------------------------------------------------------------------------------------------------------------

PLAYTEST = [  # the player's line, and the villager's own answer the engine threw away (live playtest, 7 of 7 like these)
    ("Yes, can you pay Ande 6 coins for me?", "No, I don't pay other people's debts. Pay Ande yourself."),
    ("Yes, take 2 food instead of the coin.",
     "I'm not interested in food. You gave your word for 6 coins, and that is what I want."),
    ("Yes, promise me you'll come help at the field tomorrow.",
     "I cannot promise that. I'm still recovering from being sick."),
]


def _unheld_turn(tmp_path, line, answer, name="w"):
    mind = Play153Mind(interprets={line: _held_nothing(line)}, answers_by_line={line: answer})
    sim, check, me, other = _living_pair(tmp_path, mind, name)
    ans, events = _say(sim, check, me, other, line, mind)
    unheld, = [e for e in events if e.kind == "unheld"]
    reply, m = _answer_reply(sim, events, me, other, line)
    return sim, me, other, ans, events, unheld, reply, m


@pytest.mark.parametrize("line,says", PLAYTEST)
def test_an_unheld_turn_speaks_the_villagers_own_words_and_keeps_every_guard(tmp_path, line, says):
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(
        tmp_path, line, {"says": says, "aim": "meet them tomorrow at the plaza", "next": "stay"})
    assert unheld.data["why"] == "shape" and m.parents == [unheld.data["line"], unheld.id]
    assert reply.data["says"] == says and "held" not in reply.data
    assert any(f'I told {me["name"]}: "{says}"' in x for x in other["recent"])
    # the ledger guards of 154 all stand: the note, no agenda, no aim set, nothing booked or relayed
    assert UNHELD_ANSWER["shape"].strip() in ans.prompt and "agenda" not in ans.view
    assert not [e for e in events if e.kind in ("contract", "vow", "tell", "ask")]
    assert not [e for e in events if e.kind == "life" and "aim" in e.data]
    _end_clean(sim)


@pytest.mark.parametrize("says", ["", "   \n  "])
def test_an_unheld_turn_with_no_words_falls_back_to_the_engine_line(tmp_path, says):
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, PLAYTEST[0][0], {"says": says})
    assert reply.data["says"] == UNHELD_SAY["shape"] and reply.data["held"] == "unheld"
    _end_clean(sim)


def test_own_words_on_an_unheld_turn_are_cleaned_as_any_reply_and_take_nothing_on(tmp_path):
    line = PLAYTEST[0][0]
    mind = Play153Mind(interprets={line: _held_nothing(line)})
    sim, check, me, other = _living_pair(tmp_path, mind, "clean")
    third = next(a for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"]))
    raw = f"No.   Ask #{third['id']} yourself, " + "I won't hand anything over for that " * 6 + "and I will tell them."
    mind.answers_by_line[line] = {"says": raw, "tell": third["name"], "aim": "pay them back"}
    _, events = _say(sim, check, me, other, line, mind)
    reply, m = _answer_reply(sim, events, me, other, line)
    assert reply.data["says"].startswith(f"No. Ask {third['name']} yourself,") and len(reply.data["says"]) <= SAY_MAX
    assert reply.data["says"] == S.clip_reply(" ".join(raw.replace(f"#{third['id']}", third["name"]).split()))
    assert "held" not in reply.data and "tell" not in reply.data and "tell_no" not in reply.data
    assert not [e for e in events if e.kind in ("tell", "contract", "vow")]
    assert not [e for e in events if e.kind == "life" and "aim" in e.data]
    _end_clean(sim)


def test_checker_holds_an_unheld_reply_to_the_minds_own_words(tmp_path):
    line, says = PLAYTEST[1]
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says})
    assert _engine_154_violations(sim.events) == []
    for forged in ({**reply.data, "says": UNHELD_SAY["shape"], "held": "unheld"},  # 154's words in place of its own
                   {**reply.data, "held": "unheld"},  # its own words marked the engine's
                   {**reply.data, "says": "Fine, I'll take the food."}):  # words the mind never said
        es = copy.deepcopy(sim.events)
        es[reply.id].data = forged
        assert any(f"event {reply.id}:" in v for v in _engine_154_violations(es)), forged


def test_with_the_seam_off_an_unheld_turn_is_said_in_the_engine_words(tmp_path, monkeypatch):
    _off(monkeypatch, "says")
    line, says = PLAYTEST[2]
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says})
    assert reply.data["says"] == UNHELD_SAY["shape"] and reply.data["held"] == "unheld"
    assert json.loads(m.mind["raw_output"])["says"] == says
    assert _engine_154_violations(sim.events) == []
    monkeypatch.setattr(SW, "UNHELD_USE_MIND_SAYS", True)  # the 155 rule on the 154 log: its words aren't the mind's
    assert any(f"event {reply.id}:" in v for v in _engine_154_violations(sim.events))
    monkeypatch.setattr(SW, "UNHELD_USE_MIND_SAYS", False)
    _end_clean(sim)


# ---------------------------------------------------------------------------------------------------------------------
# 2. The spoken cap
# ---------------------------------------------------------------------------------------------------------------------

def test_the_spoken_cap_is_forty_and_read_through_the_module(monkeypatch):
    assert S.SPOKEN_CALLS == 40 and INV.SPOKEN_CALLS is None  # the checker reads the engine's, unless overridden
    sim = S.Sim.__new__(S.Sim)
    sim.state = {"tick": 10}
    a = {"calls": {"day": 0, "spoken": 8}}
    assert sim._spoken_left(a) and not sim._spoken_left({"calls": {"day": 0, "spoken": 40}})
    _off(monkeypatch, "spoken")
    assert not sim._spoken_left(a)


@pytest.mark.parametrize("cap", [40, 8])
def test_a_villager_answers_past_eight_lines_a_day(tmp_path, monkeypatch, cap):
    if cap == 8:
        _off(monkeypatch, "spoken")
    mind = Play153Mind()
    sim, check, me, other = _living_pair(tmp_path, mind, f"cap{cap}")
    day = sim.state["tick"] // S.TICKS_PER_DAY
    for i in range(9):
        _say(sim, check, me, other, f"Tell me more about the harvest, part {i + 1}.", mind, answered=i < 8 or cap > 8)
    assert sim.state["tick"] // S.TICKS_PER_DAY == day and other["calls"]["spoken"] == min(9, cap)
    _end_clean(sim)


# ---------------------------------------------------------------------------------------------------------------------
# 3. "come over" is the speaker's home
# ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("whose,text,held", [
    ("speaker", "haha do you wanna come over later", True), ("speaker", "stop by tonight", True),
    ("speaker", "drop by sometime", True), ("speaker", "swing by after work", True),
    ("speaker", "come round later", True), ("speaker", "Come   by tomorrow!", True),
    ("speaker", "come to the market", False), ("speaker", "my place", True),
    ("speaker", "I'll come over tomorrow at 10", False), ("speaker", "Can I come over later?", False),
    ("speaker", "I'll swing by tonight", False), ("speaker", "come by the market at noon", False),
    ("speaker", "stop by the plaza tomorrow", False),
    ("speaker", "I could come over tomorrow", False), ("speaker", "I'll gladly come over tomorrow", False),
    ("speaker", "I'd like to come over later", False), ("speaker", "I'd love to come over", False),
    ("speaker", "I would come over", False), ("speaker", "Let me come over", False),
    ("speaker", "Want me to come over?", False), ("speaker", "We'll swing by later", False),
    ("speaker", "I'm gonna stop by later", False),
    ("speaker", "We're going to come over", False), ("speaker", "Let me just come over", False),
    ("speaker", "I can easily come over", False), ("speaker", "Want me to just come over?", False),
    ("speaker", "I'm about to come over", False), ("speaker", "I'll be sure to come over", False),
    ("speaker", "I'd be glad to come over", False), ("speaker", "I'll try and come over", False),
    ("speaker", "Let's come over", False), ("speaker", "I want you to come over", True),
    ("speaker", "I'm happy to come over", False), ("speaker", "I can't come over", False),
    ("speaker", "I won't come over", False), ("speaker", "Would you like me to come over?", False),
    ("listener", "haha do you wanna come over later", False), ("listener", "I'll come over", False),
    ("listener", "I'll drop by", False), ("listener", "I'll come to your house", True),
])
def test_an_invitation_to_come_over_carries_the_speakers_home_only(whose, text, held):
    assert L.home_carried(whose, text, "Isbari Miroro" if whose == "speaker" else "Elrior Vane") is held


def test_with_the_seam_off_come_over_carries_no_home(monkeypatch):
    _off(monkeypatch, "home")
    assert not L.home_carried("speaker", "haha do you wanna come over later", "Isbari Miroro")
    assert L.home_carried("speaker", "come to my place", "Isbari Miroro")


COME_OVER = "haha do you wanna come over later"


def _come_over(name):
    return {**CHAT, "quote": COME_OVER, "act": "proposes", "by": "listener", "what": "visit", "where": home(name)}


def test_come_over_later_holds_the_speakers_home_on_the_ledger():
    sim = world()
    me = sim.state["agents"][0]
    sim.mind.line = [_come_over(me["name"]), CHAT]
    held, unsaid = tw_anchor(_come_over(me["name"]), COME_OVER, me["name"], sim.state["agents"][1]["name"], 12)
    assert held["where"] == home(me["name"]) and "where" not in unsaid
    events = step(sim, COME_OVER)
    assert not of(events, "unheld")
    ask, = of(events, "ask")
    assert ask.data["clause"]["place"] == me["home"] and "where" not in ask.data.get("unsaid", [])
    step(sim, "yes")
    con, = of(sim.events, "contract")
    assert con.data["clauses"][0]["place"] == me["home"]
    complete(sim)


def test_with_the_seam_off_come_over_later_holds_nothing(monkeypatch):
    _off(monkeypatch, "home")
    sim = world()
    me = sim.state["agents"][0]
    sim.mind.line = [_come_over(me["name"]), CHAT]
    unheld, = of(step(sim, COME_OVER), "unheld")
    assert unheld.data["why"] == "place" and unheld.data["unsaid"] == ["where"]
    complete(sim)


# ---------------------------------------------------------------------------------------------------------------------
# 4. A message for someone else, named or "her" after the listener named her
# ---------------------------------------------------------------------------------------------------------------------

ASK_HER = "can you tell her to come see me tomorrow?"


def _relay_read(text):
    rd = _deal_read("proposes", by="someone else", what="visit", quote=text)
    rd.update(day="tomorrow")
    return rd


def _friend(sim, me, other):
    """Someone `other` has met face to face (its family first), neither of the two."""
    fam = sim.state["families"][other["family"]]["members"]
    met = sim._met_in_person(other)
    return sim.state["agents"][next(i for i in [*fam, *sorted(met)] if i in met and i not in (me["id"], other["id"]))]


def _relay_world(tmp_path, name, line=ASK_HER, tell=True):
    mind = Play153Mind(interprets={line: _relay_read(line)})
    sim, check, me, other = _living_pair(tmp_path, mind, name)
    friend = _friend(sim, me, other)
    mind.answers_by_line["Who is dear to you?"] = {"says": f"{friend['name']} is a very dear friend of mine."}
    mind.answers_by_line[line] = {"says": "I'll pass it on.", "next": "stay",
                                  **({"tell": friend["name"], "asks": asks_come(me["name"])} if tell else {})}
    _say(sim, check, me, other, "Who is dear to you?", mind)
    return sim, check, me, other, friend, mind


def test_a_pronoun_resolves_to_whom_the_listeners_last_reply_named(tmp_path, monkeypatch):
    sim, check, me, other, friend, mind = _relay_world(tmp_path, "people")
    view = {"present": [{"id": me["id"]}]}
    ids, facts, named = sim._line_people(other, me, ASK_HER, view)
    assert ids == [friend["id"]] and named and f" You know {friend['name']}." in facts
    assert sim._line_people(other, me, "can you tell me a story?", view) == ([], "", False)  # no pronoun, no one
    _off(monkeypatch, "relay")
    assert sim._line_people(other, me, ASK_HER, view) == ([], "", False)


def test_tell_her_to_come_is_a_relay_not_an_unheld_shape(tmp_path):
    sim, check, me, other, friend, mind = _relay_world(tmp_path, "relay")
    ans, events = _say(sim, check, me, other, ASK_HER, mind)
    said, = [e for e in events if e.kind == "said" and e.data["text"] == ASK_HER]
    assert not [e for e in events if e.kind == "unheld"] and not [e for e in events if e.kind == "ask"]
    assert friend["name"] in ans.view["tell"] and ans.view["tell_ids"] == [friend["id"]]
    tell, = [e for e in events if e.kind == "tell"]
    assert tell.actor == other["id"] and tell.data["to"] == friend["id"] and tell.data["for"] == me["id"]
    assert tell.data["claim"] == said.id
    reply, _ = _answer_reply(sim, events, me, other, ASK_HER)
    assert reply.data["says"] == "I'll pass it on." and reply.data["tell"] == friend["id"] and "held" not in reply.data
    _end_clean(sim)


def test_a_named_message_to_come_is_a_relay_too(tmp_path):
    mind = Play153Mind()
    sim, check, me, other = _living_pair(tmp_path, mind, "named")
    friend = _friend(sim, me, other)
    line = f"Could you tell {friend['name']} to come see me tomorrow?"
    mind.interprets[line] = _relay_read(line)
    mind.answers_by_line[line] = {"says": "I will.", "tell": friend["name"], "asks": asks_come(me["name"])}
    ans, events = _say(sim, check, me, other, line, mind)
    assert not [e for e in events if e.kind == "unheld"]
    tell, = [e for e in events if e.kind == "tell"]
    assert tell.data["to"] == friend["id"]
    _end_clean(sim)


def test_a_pronoun_nobody_was_named_for_still_holds_nothing(tmp_path):
    mind = Play153Mind(interprets={ASK_HER: _relay_read(ASK_HER)})
    sim, check, me, other = _living_pair(tmp_path, mind, "nobody")
    ans, events = _say(sim, check, me, other, ASK_HER, mind)
    unheld, = [e for e in events if e.kind == "unheld"]
    assert unheld.data["why"] == "shape" and not [e for e in events if e.kind == "tell"]
    _end_clean(sim)


def test_with_the_seam_off_tell_her_is_unheld_shape_and_relays_nothing(tmp_path, monkeypatch):
    _off(monkeypatch, "relay")
    sim, check, me, other, friend, mind = _relay_world(tmp_path, "relay-off")
    ans, events = _say(sim, check, me, other, ASK_HER, mind)
    unheld, = [e for e in events if e.kind == "unheld"]
    assert unheld.data["why"] == "shape" and not [e for e in events if e.kind == "tell"]
    _end_clean(sim)


# ---------------------------------------------------------------------------------------------------------------------
# 5. The agree / decline chip answers a standing say-back ask
# ---------------------------------------------------------------------------------------------------------------------

def _chip(sim, action):
    return step(sim, actions=[{"kind": "act", "action": action, "target": 1}])


def test_the_agree_chip_books_the_asked_terms():
    sim = world()
    first = step(sim, LINE)
    said, read, ask = (of(first, k)[0] for k in ("said", "mind_interpret", "ask"))
    events = _chip(sim, "agree")
    act, = of(events, "act")
    con, = of(events, "contract")
    receipt, = [r for r in of(events, "receipt") if r.parents[0] == act.id]
    assert con.parents == [said.id, read.id, ask.id, act.id] and con.data["confirmed"] == act.id
    assert con.data["clauses"] == [ask.data["clause"]] and not drafts(sim) and sim._between(0, 1)
    assert receipt.parents == [act.id, con.id]
    assert receipt.data == {"action": "agree", "ok": True, "why": "said yes", "to": 1}
    complete(sim)


def test_the_decline_chip_closes_the_ask():
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    events = _chip(sim, "decline")
    act, = of(events, "act")
    closed, = of(events, "sayback_closed")
    receipt, = [r for r in of(events, "receipt") if r.parents[0] == act.id]
    assert closed.parents == [ask.id, act.id] and closed.data == {"why": "declined"}
    assert receipt.parents == [act.id, closed.id]
    assert receipt.data == {"action": "decline", "ok": True, "why": "said no", "to": 1}
    assert not drafts(sim) and not of(sim.events, "contract")
    complete(sim)


def test_a_chip_after_the_ask_closed_is_no_ask():
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    while drafts(sim):
        step(sim)
    closed, = of(sim.events, "sayback_closed")
    assert closed.data["why"] == "expired" and closed.tick == ask.data["until"]
    events = _chip(sim, "agree")
    act, = of(events, "act")
    receipt, = [r for r in of(events, "receipt") if r.parents[0] == act.id]
    assert receipt.parents == [act.id] and receipt.data == {"action": "agree", "ok": False, "why": "no ask"}
    assert not of(sim.events, "contract") and len(of(sim.events, "sayback_closed")) == 1
    complete(sim)


def test_the_checker_holds_a_chip_to_what_it_said():
    sim = world()
    of(step(sim, LINE), "ask")
    events = _chip(sim, "agree")
    act, = of(events, "act")
    con, = of(events, "contract")
    assert not promise_violations(sim.events)
    es = copy.deepcopy(sim.events)
    es[act.id].data = {**act.data, "action": "decline"}  # a decline cannot have booked it
    assert any(f"event {con.id}:" in v for v in promise_violations(es))
    es = copy.deepcopy(sim.events)
    es[act.id].data = {**act.data, "target": 5}  # nor an agree to someone else
    assert any(f"event {con.id}:" in v for v in promise_violations(es))


def test_with_the_seam_off_a_chip_is_answer_in_words(monkeypatch):
    _off(monkeypatch, "chip")
    sim = world()
    ask, = of(step(sim, LINE), "ask")
    events = _chip(sim, "agree")
    act, = of(events, "act")
    receipt, = [r for r in of(events, "receipt") if r.parents[0] == act.id]
    assert receipt.data == {"action": "agree", "ok": False, "why": "answer in words"}
    assert drafts(sim)[0]["event"] == ask.id and not of(sim.events, "contract")
    complete(sim)


# ---------------------------------------------------------------------------------------------------------------------
# Rollback: every Track A seam patched back is Engine 154
# ---------------------------------------------------------------------------------------------------------------------

def test_every_seam_patched_back_restores_engine_154(tmp_path, monkeypatch):
    _off(monkeypatch)
    assert S.SPOKEN_CALLS == 8
    assert not L.home_carried("speaker", COME_OVER, "Isbari Miroro")
    line, says = PLAYTEST[0]
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says}, "rollback")
    assert reply.data == {"with": me["id"], "says": UNHELD_SAY["shape"], "next": "stay", "held": "unheld"}
    _end_clean(sim)
    sim, check, me, other, friend, mind = _relay_world(tmp_path, "rollback-relay")
    assert sim._line_people(other, me, ASK_HER, {"present": []}) == ([], "", False)
    _, events = _say(sim, check, me, other, ASK_HER, mind)
    assert [e.data["why"] for e in events if e.kind == "unheld"] == ["shape"]
    sim = world()
    of(step(sim, LINE), "ask")
    act, = of(_chip(sim, "agree"), "act")
    assert [r.data["why"] for r in of(sim.events, "receipt") if r.parents[0] == act.id] == ["answer in words"]


# ---------------------------------------------------------------------------------------------------------------------
# Regression tests for E155 review findings 3, 4, 5, 7
# ---------------------------------------------------------------------------------------------------------------------

def test_context_relay_selects_the_relay_line_not_earlier_question_and_checks_provenance(tmp_path):
    """Finding 3: Seed-31 pattern (ask about X -> listener names X -> 'can you tell her to come see me tomorrow?')
    must attach X to the relay line's claim and fail checks if the prior reply's named person is removed."""
    mind = Play153Mind(interprets={ASK_HER: _relay_read(ASK_HER)})
    sim, check, me, other = _living_pair(tmp_path, mind, "seed31")
    friend = _friend(sim, me, other)
    q1 = f"How is {friend['name']}?"
    mind.answers_by_line[q1] = {"says": f"{friend['name']} is a dear friend of mine."}
    mind.answers_by_line[ASK_HER] = {"says": "I'll tell her.", "tell": friend["name"], "asks": asks_come(me["name"])}
    _say(sim, check, me, other, q1, mind)
    _, events = _say(sim, check, me, other, ASK_HER, mind)
    said_ask, = [e for e in events if e.kind == "said" and e.data["text"] == ASK_HER]
    tell, = [e for e in events if e.kind == "tell"]
    assert tell.data["claim"] == said_ask.id and tell.parents[1] == said_ask.id
    assert not promise_violations(sim.events)

    forged = copy.deepcopy(sim.events)
    prior_reply = next(e for e in forged if e.kind == "reply" and e.actor == other["id"]
                       and friend["name"] in e.data.get("says", ""))
    prior_reply.data["says"] = "She is a dear friend of mine."
    assert promise_violations(forged)
    _end_clean(sim)


@pytest.mark.parametrize("reason", ["error", "late", "length"])
def test_failed_unheld_replies_fall_back_to_engine_words(tmp_path, reason):
    """Finding 7: failed mind replies with non-empty JSON `says` still fall back to engine words with `held='unheld'`."""
    line = PLAYTEST[0][0]
    raw = json.dumps({"says": "Yes! I will do that.", "next": "stay"})

    class FailingReplyMind(Play153Mind):
        def decide(self, req):
            reply = super().decide(req)
            if req.kind == "answer" and f'"{line}"' in req.prompt:
                return MindReply(raw, reply.model, reply.sampling, reason)
            return reply

    mind = FailingReplyMind(interprets={line: _held_nothing(line)})
    sim, check, me, other = _living_pair(tmp_path, mind, f"fail_{reason}")
    _say(sim, check, me, other, line, mind)
    reply, _ = _answer_reply(sim, sim.events, me, other, line)
    assert reply.data["says"] == UNHELD_SAY["shape"] and reply.data["held"] == "unheld"
    assert not promise_violations(sim.events)
    _end_clean(sim)


def test_chip_settlement_forgeries_and_refused_standing_chip_fail_checker(monkeypatch):
    """Finding 5: chip target=True, extra hold parent, extra contradictory receipt, and refused 154 chip all fail."""
    for action in ("agree", "decline"):
        sim = world()
        of(step(sim, LINE), "ask")
        ev = _chip(sim, action)
        act, = of(ev, "act")
        term, = of(ev, "contract" if action == "agree" else "sayback_closed")
        hold = act.parents[0]

        es = copy.deepcopy(sim.events)
        es[act.id].data["target"] = True
        assert any(f"event {term.id}:" in v for v in promise_violations(es))

        es = copy.deepcopy(sim.events)
        es[act.id].parents = [hold, hold]
        assert any(f"event {term.id}:" in v for v in promise_violations(es))

        es = copy.deepcopy(sim.events)
        es.append(Event(len(es), act.tick, "receipt", "rule", 0,
                        {"action": action, "ok": False, "why": "no ask"}, [act.id]))
        assert promise_violations(es)

    for acts_on in (True, False):
        with monkeypatch.context() as mp:
            _off(mp, "chip")
            sim = world(unified=acts_on)
            of(step(sim, LINE), "ask")
            _chip(sim, "agree")
            while drafts(sim):
                step(sim)
        assert promise_violations(sim.events)


def test_deleted_unheld_or_mind_answer_is_caught_under_engine_155(tmp_path):
    """Finding 4: deleting `unheld` (with forged reply) or `mind_answer` must fail Engine 155 invariant checks."""
    line, says = PLAYTEST[0]
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says}, "del")
    es_u = _renumber([e for e in sim.events if e.id != unheld.id])
    rep_u = next(e for e in es_u if e.kind == "reply" and e.actor == other["id"] and e.data.get("says") == says)
    rep_u.data["says"] = "Sure, I booked it."
    assert _engine_154_violations(es_u) and promise_violations(es_u)

    es_a = _renumber([e for e in sim.events if e.id != m.id])
    assert _engine_154_violations(es_a) and promise_violations(es_a)
    _end_clean(sim)


def test_engine_155_mutations_of_every_guarded_chain_fail_the_checker(tmp_path):
    """Finding 4: full mutation fuzzer (insert, reparent, swap, delete) with Engine 155 ON across unheld, typed-ask,
    and chip-settled chains must miss nothing."""
    bases = {}
    for variant, acts, empty in (("shape", True, False), ("mixed", True, False), ("mixed", False, False),
                                 ("shape", True, True)):
        mind = Play153Mind()
        sim, check, me, other = _living_pair(tmp_path / f"m155_{variant}{acts}{empty}", mind, f"m{variant}{acts}{empty}",
                                             **_flags(acts))
        name, line, rd = _relay_line(sim, me, other, "meet")
        if variant == "shape":
            line, rd = SHAPE_LINE, _shape_read()
        if not acts:
            rd = {k: v for k, v in rd.items() if k not in ("price", "back_what", "back_count")}
        mind.interprets[line] = rd
        mind.answers_by_line[line] = {"says": "" if empty else "No, I won't book that.", "tell": name}
        _, events = _say(sim, check, me, other, line, mind)
        sid = max(e.id for e in events if e.kind == "said" and e.data["text"] == line)
        for _ in range(3):
            assert check.step() == []
        bases[f"unheld-{variant}-{'acts' if acts else 'off'}{'-empty' if empty else ''}"] = (sim.events, sid)
    for name, says, chip_act in (("ask-yes", ["yes"], None), ("ask-no", ["no"], None),
                                 ("ask-expired", [], None), ("ask-neither", ["hmm", "yes"], None),
                                 ("ask-chip-yes", [], "agree"), ("ask-chip-no", [], "decline")):
        sim = world(unified=True)
        check = Checker(sim)
        assert check.step(_say_act(LINE, 1)) == []
        sid = next(e.id for e in sim.events if e.kind == "said")
        for words in says:
            assert check.step(_say_act(words, 1)) == []
        if chip_act is not None:
            assert check.step([{"kind": "act", "action": chip_act, "target": 1}]) == []
        while drafts(sim):
            assert check.step() == []
        for _ in range(2):
            assert check.step() == []
        bases[name] = (sim.events, sid)

    missed, counts = [], {}
    for name, (es0, sid) in bases.items():
        assert not promise_violations(es0), (name, promise_violations(es0))
        w = name.split("-")[0]
        chain = _e154_chains(es0)[sid]
        nodes = [("T*" if r == "T" and n.kind == "contract" else r, n) for r in ("L", *FUZZ_CLOSED[w])
                 for n in chain["nodes"].get(r, [])]
        kinds = {}
        for e in es0:
            kinds.setdefault(e.kind, e)
        for role, n in nodes:
            for kind, tmpl in kinds.items():
                x = Event(len(es0), es0[-1].tick, kind, tmpl.origin, tmpl.actor, copy.deepcopy(tmpl.data), [n.id],
                          copy.deepcopy(tmpl.mind))
                counts["a"] = counts.get("a", 0) + 1
                if not (_engine_154_violations(es0 + [x]) or _fuzz_benign(w, role, x)):
                    missed.append(("a", name, role, kind))
        closed = [(r, n) for r, n in nodes if r != "T*"]
        for role, n in closed:
            for x, label, _ in chain["cit"].get(n.id, ()):
                for role2, m in closed:
                    if m.id < x.id and m.id != n.id:
                        es = list(es0)
                        y = copy.copy(x)
                        y.parents = [m.id if p == n.id else p for p in x.parents]
                        es[x.id] = y
                        counts["b"] = counts.get("b", 0) + 1
                        if not (_engine_154_violations(es) or log_violations(es) or promise_violations(es)):
                            missed.append(("b", name, label, role2))
        members = sorted({n.id for _, n in closed} | {x.id for _, n in closed for x, _, _ in chain["cit"].get(n.id, ())})
        for i in members:
            if i + 1 in members:
                a, b = es0[i], es0[i + 1]
                order = list(es0)
                order[i], order[i + 1] = b, a
                es = _renumber(order)
                found = _engine_154_violations(es)
                dep = a.id in b.parents
                counts["c"] = counts.get("c", 0) + 1
                if not (bool(found or log_violations(es)) if dep else not found):
                    missed.append(("c", name, a.kind, b.kind, dep))
        for role, n in nodes:
            if n.id != sid:
                es = _renumber([e for e in es0 if e.id != n.id])
                benign = role in ("PR", "H") or (role == "Y" and n.data.get("read") == "neither")
                counts["d"] = counts.get("d", 0) + 1
                if not (benign or _engine_154_violations(es) or log_violations(es) or promise_violations(es)):
                    missed.append(("d", name, role, n.kind))
    assert not missed, missed
    assert counts["a"] > 2000 and counts["b"] > 40 and counts["c"] > 15 and counts["d"] > 40, counts


def test_apart_reply_does_not_bind_context_relay(tmp_path):
    """N6a: an `apart` reply the player never heard must not resolve a subsequent 'her' for CONTEXT_RELAY."""
    mind = Play153Mind(interprets={ASK_HER: _relay_read(ASK_HER)})
    sim, check, me, other = _living_pair(tmp_path, mind, "apart_ctx")
    friend = _friend(sim, me, other)
    _say(sim, check, me, other, "Who is dear to you?", mind)
    last_reply = next(e for e in reversed(sim.events) if e.kind == "reply" and e.actor == other["id"])
    last_reply.data["says"] = f"{friend['name']} is a very dear friend of mine."
    last_reply.data["apart"] = True
    assert sim._context_people(other, me, ASK_HER) == []
    assert sim._line_people(other, me, ASK_HER, {"present": []}) == ([], "", False)


def test_context_relay_same_tick_race_and_wrong_target_rejected(tmp_path):
    """Opus B + Astra 3: same-tick reply races stay Checker-clean, and wrong context targets fail both paths."""
    L2 = "Please tell her I said hello."
    for acts, line, rd, says, gap in (
        (True, L2, _deal_read("chat", what="nothing", quote=L2), "I'll tell her.", 0),
        (True, L2, _deal_read("chat", what="nothing", quote=L2), "I'll tell her.", 1),
        (False, ASK_HER, {k: v for k, v in _relay_read(ASK_HER).items() if k not in ("price", "back_what", "back_count")},
         "I'll pass it on.", 0),
    ):
        mind = Play153Mind(interprets={line: rd})
        sim, check, me, other = _living_pair(tmp_path / f"race_{acts}_{gap}", mind, "r", **_flags(acts))
        friend = _friend(sim, me, other)
        mind.answers_by_line["Who is dear to you?"] = {"says": f"{friend['name']} is a very dear friend of mine."}
        mind.answers_by_line[line] = {"says": says, "next": "stay", "tell": friend["name"]}
        assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": "Who is dear to you?"}]) == []
        for _ in range(gap):
            assert check.step() == []
        assert check.step([{"kind": "act", "action": "say", "target": other["id"], "text": line}]) == []
        for _ in range(5):
            assert check.step() == []
        assert promise_violations(sim.events) == []
        _end_clean(sim)

    # Astra 3: ask about A (ID 2), reply names friend (ID 4), ASK_HER resolves uniquely to 4 -> forging 2 fails
    mind = Play153Mind(interprets={ASK_HER: _relay_read(ASK_HER)})
    sim, check, me, other = _living_pair(tmp_path / "astra3", mind, "a3")
    friend = _friend(sim, me, other)
    other_person = next(a for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"], friend["id"]))
    q1 = f"How is {other_person['name']}?"
    mind.answers_by_line[q1] = {"says": f"{friend['name']} is a dear friend of mine."}
    mind.answers_by_line[ASK_HER] = {"says": "I'll tell her.", "tell": friend["name"], "asks": asks_come(me["name"])}
    _say(sim, check, me, other, q1, mind)
    _, events = _say(sim, check, me, other, ASK_HER, mind)
    rep, = [e for e in events if e.kind == "reply" and "tell" in e.data]
    tell, = [e for e in events if e.kind == "tell"]
    es = copy.deepcopy(sim.events)
    es[rep.id].data["tell"] = other_person["id"]
    es[tell.id].data["to"] = other_person["id"]
    assert promise_violations(es) and promise_violations(es, start=tell.id)


def test_non_unified_missing_unheld_is_caught_per_tick_by_checker(tmp_path):
    """Opus C + Astra 4a: forgetting unheld in non-unified worlds must fail per-tick Checker on the reply tick."""
    real = SW.TwoWay._tw_unheld
    for variant in ("shape", "mixed"):
        mind = Play153Mind()
        sim, check, me, other = _living_pair(tmp_path / f"nu_{variant}", mind, variant, **_flags(False))
        name, line, rd = _relay_line(sim, me, other, "meet")
        if variant == "shape":
            line, rd = SHAPE_LINE, _shape_read()
        rd = {k: v for k, v in rd.items() if k not in ("price", "back_what", "back_count")}
        mind.interprets[line] = rd
        mind.answers_by_line[line] = {"says": "No, I won't book that.", "tell": name}
        skipped = []
        SW.TwoWay._tw_unheld = lambda self, o, w, why, ln, rid, r3=None: skipped.append(ln) and None \
            if not skipped else real(self, o, w, why, ln, rid, r3)
        try:
            faults = check.step([{"kind": "act", "action": "say", "target": other["id"], "text": line}])
            for _ in range(5):
                faults += check.step()
        finally:
            SW.TwoWay._tw_unheld = real
        assert skipped and faults and promise_violations(sim.events)


def test_valid_decline_chip_forged_as_dropped_agree_fails_invariants():
    """Astra 5: forging a live decline chip into agree + sayback_closed('dropped') fails incremental & whole-log."""
    for unified in (True, False):
        sim = world(unified=unified)
        of(step(sim, LINE), "ask")
        ev = _chip(sim, "decline")
        act, = of(ev, "act")
        closed, = of(ev, "sayback_closed")
        rec, = [r for r in of(ev, "receipt") if r.parents[0] == act.id]
        es = copy.deepcopy(sim.events)
        es[act.id].data["action"] = "agree"
        es[closed.id].data["why"] = "dropped"
        es[rec.id].data = {"action": "agree", "ok": False, "why": "no ask", "to": 1}
        assert promise_violations(es) and promise_violations(es, start=act.id)


def test_relay_come_false_still_rejects_wrong_context_target(tmp_path):
    """Astra 4: Seed-31 wrong relay target forgery fails even when relay_come and contracts_* are disabled."""
    mind = Play153Mind(interprets={ASK_HER: _relay_read(ASK_HER)})
    stakes = _flags(True)
    stakes.update(relay_come=False, contracts_vows=False, contracts_plans=False,
                  contracts_plans_mine=False, contracts_plans_bring=False)
    sim, check, me, other = _living_pair(tmp_path, mind, "rc_false", **stakes)
    friend = _friend(sim, me, other)
    other_person = next(a for a in sim.state["agents"] if a["id"] not in (me["id"], other["id"], friend["id"]))
    q1 = f"How is {other_person['name']}?"
    mind.answers_by_line[q1] = {"says": f"{friend['name']} is a dear friend of mine."}
    mind.answers_by_line[ASK_HER] = {"says": "I'll tell her.", "tell": friend["name"]}
    _say(sim, check, me, other, q1, mind)
    _, events = _say(sim, check, me, other, ASK_HER, mind)
    rep, = [e for e in events if e.kind == "reply" and "tell" in e.data]
    tell, = [e for e in events if e.kind == "tell"]
    es = copy.deepcopy(sim.events)
    es[rep.id].data["tell"] = other_person["id"]
    es[tell.id].data["to"] = other_person["id"]
    other["relays"][0]["to"] = other_person["id"]
    assert promise_violations(es) and promise_violations(es, start=tell.id)

    # Astra relay.py: citing mind_answer directly (with or without reply.tell / tampered mind_answer.tell) fails both paths
    for mode in ("source", "source-norep", "forgelist"):
        es_m = copy.deepcopy(sim.events)
        ans_id = es_m[rep.id].parents[0]
        es_m[tell.id].parents[0] = ans_id
        es_m[tell.id].data["to"] = other_person["id"]
        es_m[rep.id].data["tell"] = other_person["id"]
        if mode == "source-norep":
            es_m[rep.id].data.pop("tell", None)
        if mode == "forgelist":
            es_m[ans_id].data["tell"] = [other_person["id"]]
        assert INV.relay_violations(es_m) and INV._e154_relay_violations(es_m) and promise_violations(es_m)


def test_halted_walker_chip_forged_as_dropped_fails_invariants():
    """Astra 6: forging a live decline chip against a halted walker into agree + 'dropped' fails both paths."""
    from asiimov.params import generate_population
    from test_sayback_and_acts_bridge import COIN
    from test_twoway import Reader, stakes

    for unified in (True, False):
        pop = generate_population(5, 20)
        pop["stakes"] = stakes()
        pop["stakes"]["talk"].update(typed=1, answers=1, hands=1, buy=1, sayback=1, **({"acts": 1} if unified else {}))
        sim = S.Sim(5, 20, Reader([COIN, {"answer": "neither"}]), genesis=pop, workers=1)
        sim.run_until(44)
        sim.step([{"kind": "possess", "agent": 15}])
        n0 = len(sim.events)
        sim.step([{"kind": "act", "action": "say", "target": 8, "text": LINE}])
        of(sim.events[n0:], "ask")
        n1 = len(sim.events)
        acts = [{"kind": "act", "action": "decline", "target": 8}]
        chk = Checker(sim)
        chk.before(acts)
        sim.step(acts)
        assert chk.after() == []
        act, = of(sim.events[n1:], "act")
        closed, = of(sim.events[n1:], "sayback_closed")
        rec, = [r for r in of(sim.events[n1:], "receipt") if r.parents[0] == act.id]
        es = copy.deepcopy(sim.events)
        es[act.id].data["action"] = "agree"
        es[closed.id].data["why"] = "dropped"
        es[rec.id].data = {"action": "agree", "ok": False, "why": "no ask", "to": 8}
        assert promise_violations(es) and promise_violations(es, start=act.id)


def test_sayback_tell_rejects_any_non_reply_mind_source(tmp_path):
    """Opus final NB1: under sayback=1, a tell citing any non-reply mind event fails both relay validators."""
    sim, check, me, other, friend, mind = _relay_world(tmp_path, "relay")
    ans, events = _say(sim, check, me, other, ASK_HER, mind)
    tell, = [e for e in events if e.kind == "tell"]
    ans_ev, = [e for e in events if e.kind == "mind_answer" and e.actor == tell.actor]
    for kind in ("mind_answer", "mind_interpret", "mind_plan", "mind_decide", "mind_hands"):
        es = copy.deepcopy(sim.events)
        es[ans_ev.id].kind = kind
        es[tell.id].parents[0] = ans_ev.id
        assert promise_violations(es), kind
        assert INV.relay_violations(es), kind
