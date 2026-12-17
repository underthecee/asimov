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
from asiimov.interpret import home
from asiimov.invariants import _engine_154_violations, promise_violations
from asiimov.sim_base import SAY_MAX
from asiimov.sim_twoway import UNHELD_ANSWER, UNHELD_SAY, tw_anchor
from test_coherent_presence_146 import _deal_read
from test_engine_153 import Play153Mind
from test_engine_154_promises import _answer_reply, _end_clean, _living_pair, _say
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
