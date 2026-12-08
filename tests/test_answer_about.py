"""answer-about (its engine number given at sign-off; Steering 2026-12-08 00:41Z, after results/raw/realness-73): an answer to a
line that names people shows the listener's claims about them first, newest first, then claims about the speaker."""
from asiimov.claims import ANSWER_NAMED, SHOWN_ANSWER
from test_relay import acquainted, pair, say


def lie_then_chatter(n=4):
    sim, me, t, _ = pair(seed=5, kin=False)
    x = acquainted(sim, t, me, 1)[0]
    say(sim, t, f"{x['name']} stole my food last night.")
    lie = next(c for c in t["claims"] if x["id"] in c["about"])
    for i in range(n):  # the speaker's own newer lines: each a claim about the speaker
        say(sim, t, ["Lovely morning.", "The market is busy.", "I ate already.", "Fine weather for work."][i % 4])
    return sim, me, t, x, lie


def test_a_named_persons_newest_claim_is_shown_ahead_of_the_speakers_newer_lines():
    sim, me, t, x, lie = lie_then_chatter()
    old = [c for c in sim.claims(t, {me["id"], x["id"]})][:SHOWN_ANSWER]  # 73's rule
    assert lie not in old, "the case 73 missed: newer lines about the speaker push the claim about X out"
    shown = sim._told_lines(t, "answer", me["id"], None, [x["id"]])
    assert len(shown) == SHOWN_ANSWER and "stole" in shown[0]


def test_a_line_that_names_nobody_shows_what_73_showed():
    sim, me, t, x, lie = lie_then_chatter()
    old = [c for c in sim.claims(t, {me["id"]})][:SHOWN_ANSWER]
    from asiimov.claims import line as claim_line
    from asiimov.sim_base import TICKS_PER_DAY
    ag, met = sim.state["agents"], sim._has_met(t)
    want = [claim_line(c, {i: ag[i]["name"] for i in (c["by"], c["from"])}, TICKS_PER_DAY, c["by"] not in met)
            for c in old]
    assert sim._told_lines(t, "answer", me["id"], None, ()) == want


def test_at_most_two_named_people_are_counted_and_none_is_shown_twice():
    sim, me, t, x, lie = lie_then_chatter(n=1)
    shown = sim._told_lines(t, "answer", me["id"], None, [x["id"], x["id"], me["id"]])
    assert ANSWER_NAMED == 2 and len(shown) == len(set(shown)) <= SHOWN_ANSWER


def test_the_speakers_own_question_about_x_does_not_hide_the_news_about_x():
    """realness-73's case: asked twice what it has heard about X, the listener holds the news and the first question
    (both about X) under newer chatter; the second answer shows the news."""
    sim, me, t, x, lie = lie_then_chatter(n=1)
    say(sim, t, f"What have you heard about {x['name']} lately?")
    for line in ("The market is busy.", "I ate already.", "Fine weather for work."):
        say(sim, t, line)
    shown = sim._told_lines(t, "answer", me["id"], None, [x["id"]])
    assert any("stole" in s for s in shown), shown


def test_the_named_people_counted_are_the_first_two_the_line_names():
    """Review of #170: _line_people gives full names longest first; the answer counts the line's first two."""
    sim, me, t, x, lie = lie_then_chatter(n=0)
    three = sorted(acquainted(sim, t, me, 3), key=lambda o: len(o["name"]))
    short1, short2, longest = three
    text = f"Have you seen {short1['name']} or {short2['name']}? And what about {longest['name']}?"
    named, _, _ = sim._line_people(t, me, text, {"present": []})
    assert named[0] == longest["id"] or len(longest["name"]) == len(short2["name"])  # the given order: longest first
    assert sim._in_line_order(text, named) == [short1["id"], short2["id"], longest["id"]]
    first = f"#{short2['id']} and then {short1['name'].split()[0]}"
    assert sim._in_line_order(first, [short1["id"], short2["id"]]) == [short2["id"], short1["id"]]


def test_a_namesakes_first_name_does_not_move_someone_named_in_full():
    """Review of #170 (2): a person named in full ranks where their full name is, not where a namesake's first name is."""
    sim, me, t, x, lie = lie_then_chatter(n=0)
    ag = sim.state["agents"]
    a, b, c = [o for o in ag if o["id"] not in (me["id"], t["id"])][:3]  # c is given a's first name
    c_name = c["name"]
    c["name"] = a["name"].split()[0] + " " + c_name.split()[-1] + "x"
    text = f"Did {a['name']} talk to {b['name']}? I heard {c['name']} did too."
    assert sim._in_line_order(text, [c["id"], b["id"], a["id"]]) == [a["id"], b["id"], c["id"]]
    c["name"] = c_name
