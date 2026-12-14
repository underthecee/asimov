"""record-lines (engine 82; Steering 2026-12-08 17:08Z, plan/realness-checks.md "Steering on [6]'s attribution"): three
prompt lines that must say only what the record holds.

(a) An answer's "# Earlier" leads with the listener's own gives, refusals, kept, broke and mended of today and
    yesterday, read from the log (asiimov/own_acts.py), newest first, up to OWN_SHOWN, then "And N more."; each in the
    words of the note the engine wrote for it, so a note of it among Earlier's other lines is shown once (r041).
(b) A broken word heard of names whom it was broken to: "me" where that is the holder, at any hop; the name one hop
    on; "someone" further out (r013).
(c) The answer tail's owe-nothing sentence is the pair record's (L50): "No promise stands between you and them, so
    you owe them nothing." (r056, r047)."""
import pytest

from asiimov import own_acts
from asiimov import sim_talk as T
from asiimov.claims import words as claim_words
from asiimov.contracts import OWE_NOTHING
from asiimov.own_acts import OWN_SHOWN, OwnActs, own_lines, stamp
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from test_between import village
from test_contracts import DUSK, never, pair, promise, put, run, standing
from test_relay import act, chat, credulous, held, of, others, say

ASK = "What did you do yesterday?"


def earlier(prompt):
    """The lines of a prompt's "# Earlier"."""
    return prompt.split("\n# Earlier\n", 1)[1].split("\n\n", 1)[0].split("\n") if "\n# Earlier\n" in prompt else []


def asked(sim, me, t, yes):
    """The body asks `t` for food, and `t`'s nature says yes or no. Returns the receipt."""
    sim._ask_roll = lambda stream: (stream, 0, 0 if yes else 999)
    me["cooldown_until"] = 0  # (a test's shortcut) a player's rated act waits out its cooldown
    (r,) = [e for e in act(sim, "ask_food", t) if e.kind == "receipt" and e.data["action"] == "ask_food"]
    assert r.data["why"] == ("gave" if yes else "refused")
    return r


# ------------------------------------------------------------------ (a) own acts, from the log
def test_an_answer_with_no_own_acts_is_81s(monkeypatch):
    prompts = []
    for on in (True, False):
        monkeypatch.setattr(own_acts, "OWN_ACTS", on)
        sim, me, t, mind = pair()
        say(sim, t, ASK)
        prompts.append(mind.of("answer", t["id"])[-1].prompt)
        assert sim._own_lines(t) == []
    assert prompts[0] == prompts[1]


def test_a_no_to_an_ask_leads_earlier_though_it_wrote_its_sayer_no_note():
    sim, me, t, mind = pair()
    r = asked(sim, me, t, False)
    line = f"{stamp(r.tick)} {me['name']} asked me for food, and I said no"
    assert not any("I said no" in n for n in t["recent"])  # no note: the log is where it is
    say(sim, t, ASK)
    assert earlier(mind.of("answer", t["id"])[-1].prompt)[0] == "- " + line
    assert sim._own_lines(t) == [line]


def test_a_gift_on_an_ask_is_said_as_its_note_says_it_newest_first():
    sim, me, t, mind = pair()
    r1 = asked(sim, me, t, False)
    r2 = asked(sim, me, t, True)
    gave = f"gave 1 food to {me['name']}, who asked"
    assert any(n.endswith(" " + gave) for n in t["recent"])
    say(sim, t, ASK)
    assert earlier(mind.of("answer", t["id"])[-1].prompt)[:2] == [
        f"- {stamp(r2.tick)} {gave}", f"- {stamp(r1.tick)} {me['name']} asked me for food, and I said no"]


def test_a_broken_word_is_said_as_the_breakers_note_says_it():
    sim, me, t, mind = pair()
    never(sim)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    (br,) = of(run(sim, DUSK + 2), "breach")
    line = f"didn't hand {me['name']} the 1 food I promised by dusk on Day 1"
    assert any(n.endswith(" " + line) for n in t["recent"])
    t["sleep_tick"] = sim.state["tick"] + 400
    say(sim, t, ASK)
    assert f"- {stamp(br.tick)} {line}" in earlier(mind.of("answer", t["id"])[-1].prompt)


def test_every_own_act_is_worded_as_the_note_its_actor_got_and_a_no_without_one_as_its_claim():
    sim = village()
    notes, note = {}, sim._note

    def keep(aid, text):
        note(aid, text)
        notes.setdefault((aid, sim.state["tick"]), []).append(sim.state["agents"][aid]["recent"][-1])
    sim._note = keep
    for _ in range(7 * TICKS_PER_DAY):  # first mended word on day seven under engine 139
        sim.step([])
    acts = OwnActs(sim.events).read(sim.state["agents"])
    seen = {}
    for holder, xs in acts.items():
        for eid, tick, text in xs:
            kind = sim.events[eid].kind
            seen[kind] = seen.get(kind, 0) + 1
            if text.endswith(", and I said no") and kind != "plea":
                continue  # a no writes its sayer no note
            m = (tick % TICKS_PER_DAY) * 10
            assert f"{m // 60:02d}:{m % 60:02d} {text}" in notes.get((holder, tick), []), (kind, text)
    for kind in ("plea", "kept", "breach", "mended"):
        assert seen.get(kind), (kind, seen)  # the run reached each (asks and gifts: the tests above)


def test_yesterdays_acts_are_shown_and_the_day_befores_are_not():
    acts = [(1, 10, "a"), (2, TICKS_PER_DAY + 5, "b"), (3, 2 * TICKS_PER_DAY + 1, "c")]
    assert own_lines(acts[:2], TICKS_PER_DAY + 50) == [f"{stamp(TICKS_PER_DAY + 5)} b", f"{stamp(10)} a"]
    assert own_lines(acts, 2 * TICKS_PER_DAY + 3) == [f"{stamp(2 * TICKS_PER_DAY + 1)} c", f"{stamp(TICKS_PER_DAY + 5)} b"]
    assert own_lines(acts, 3 * TICKS_PER_DAY) == [f"{stamp(2 * TICKS_PER_DAY + 1)} c"]
    assert own_lines(acts, 4 * TICKS_PER_DAY) == []
    assert stamp(TICKS_PER_DAY + 5) == "day 2 00:50"


def test_newest_first_up_to_the_cap_and_how_many_more():
    acts = [(i, 30 + i, f"act {i}") for i in range(OWN_SHOWN + 2)]
    out = own_lines(acts, 60)
    assert out == [f"{stamp(30 + i)} act {i}" for i in range(OWN_SHOWN + 1, 1, -1)] + ["And 2 more."]
    assert own_lines(acts[:OWN_SHOWN], 60)[-1] == f"{stamp(30)} act 0"


def test_a_note_of_an_own_act_among_earliers_other_lines_is_shown_once():
    sim, me, t, mind = pair()
    r = asked(sim, me, t, True)
    line = f"{stamp(r.tick)} gave 1 food to {me['name']}, who asked"
    t["episodes"].append({"tick": r.tick, "importance": 4, "text": line})  # (a test's shortcut) as bedtime files it
    t["episodes"].append({"tick": 3, "importance": 9, "text": "day 1 00:30 a fire burned our food stores"})
    say(sim, t, ASK)
    lines = earlier(mind.of("answer", t["id"])[-1].prompt)
    assert lines.count("- " + line) == 1 and lines[0] == "- " + line
    assert "- day 1 00:30 a fire burned our food stores" in lines[1:]


def test_the_lines_are_the_logs_alone_read_live_in_pieces_or_after_a_replay():
    sim = village(n=40)
    pieces = OwnActs(sim.events)
    for _ in range(TICKS_PER_DAY + 30):
        sim.step([])
        pieces.read(sim.state["agents"])
    sim.finish()
    whole = OwnActs(list(sim.events)).read(sim.state["agents"])
    assert whole == pieces.read(sim.state["agents"]) and any(whole.values())
    again = replay(list(sim.events))
    assert OwnActs(again.events).read(again.state["agents"]) == whole


def test_without_the_switch_an_answer_has_no_own_acts(monkeypatch):
    sim, me, t, mind = pair()
    asked(sim, me, t, False)
    monkeypatch.setattr(own_acts, "OWN_ACTS", False)
    assert sim._own_lines(t) == []


# ------------------------------------------------------------------ (b) whom a broken word was broken to
def test_a_heard_broken_word_names_whom_it_was_broken_to_at_each_hop():
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    of(run(sim, DUSK + 2), "breach")
    x, z = (credulous(sim, o, me) for o in others(sim, me, t)[:2])
    chat(sim, t, x)
    assert x["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to {t['name']} (heard from {t['name']})"
    chat(sim, x, z)
    assert z["beliefs"][f"broke:{me['id']}"] == f"{me['name']} broke their word to someone (heard from {x['name']})"


def test_a_broken_word_heard_by_the_one_it_was_broken_to_says_me_at_any_hop():
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    (br,) = of(run(sim, DUSK + 2), "breach")
    (c,) = held(t, "broke")
    y = others(sim, me, t)[0]
    del t["beliefs"][f"broke:{me['id']}"], t["belief_causes"][f"broke:{me['id']}"]  # (a test's shortcut)
    t["claims"].remove(c)
    sim._pass(y, t, {**c, "hops": 2, "from": y["id"]}, br.id)
    (back,) = held(t, "broke")
    assert back["hops"] == 3 and back["what"] == claim_words("broke", c["x"], me["name"], t["name"], 0)
    assert t["beliefs"][f"broke:{me['id']}"].startswith(f"{me['name']} broke their word to me (")


# ------------------------------------------------------------------ (c) the owe-nothing sentence
def test_the_record_line_says_no_promise_stands_and_nothing_of_a_yes_handed_over():
    line = T.talk_record_line("Bel Ana", 0, 2)
    assert line == (" Today you have given Bel Ana 0 food and refused them 2 times. No promise stands between you and"
                    " them, so you owe them nothing.")
    assert line.endswith(OWE_NOTHING) and "handed over" not in line


def test_with_the_speakers_broken_word_standing_the_tail_says_only_that_the_listener_owes_nothing():
    sim, me, t, _ = pair()
    put(sim, promise(t, want={"food": 1}, mine={"coin": 5}))
    run(sim, DUSK + 2)
    assert sim._wronged(t, me["id"]) and not sim._owed(me["id"], t["id"]) and not sim._owed(t["id"], me["id"])
    assert "A." + standing(sim, t, me) + " B." == f"A. You owe {me['name']} nothing. B."  # the body broke its word to t
    assert "A." + standing(sim, me, t) + " B." == "A. B."  # and the body owes: never "nothing" (met-truth)
