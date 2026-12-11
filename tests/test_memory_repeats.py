"""Memory and repeats (Neon audit, Steering 2026-12-11 06:00Z, plan/neon-audit-steering.md point 3): living villagers
said the same line to the same person a day apart, because what they had said fell out of their prompts.
- "# Earlier" comes most important and newest first, and over its budget it kept the tail: the lines cut were the
  most important and newest. It keeps the head now, whole lines.
- A note that quotes words said aloud weighs 3 at bedtime, not 1, so a day's talk stays among Earlier's top eight.
- Each of two keeps the last TALK_KEEP lines said between them, across days; an answer to one and a living turn
  about one show those from before today as "# Lately with NAME"."""
from asiimov import sim as S
from asiimov.memory import _clip_head, assemble_prompt
from asiimov.minds import StubMind
from asiimov.sim import IMPORTANT_WORDS, LATELY_BUDGET, TALK_KEEP, TICKS_PER_DAY, Sim
from test_living import Turns, played, say, stepped, village


def test_earlier_over_its_budget_keeps_its_first_lines_the_most_important_and_newest():
    sim = Sim(1, 10, StubMind())
    a = sim.state["agents"][0]
    a["episodes"] = [{"tick": i, "importance": 9 - i, "text": f"thing {i} " + "x" * 180} for i in range(8)]
    prompt, _ = assemble_prompt(a, sim.state, "plan", "nothing")
    earlier = prompt.split("# Earlier\n", 1)[1].split("\n\n", 1)[0].split("\n")
    assert earlier[0].startswith("- thing 0 ") and all(x.startswith("- thing ") for x in earlier)
    shown = [int(x.split()[2]) for x in earlier]
    assert shown == list(range(len(shown))) and 0 < len(shown) < 8  # the first that fit, whole, in order
    text = "# Earlier\n- a\n- b"
    assert _clip_head(text, 1000) == text and _clip_head("# Earlier\n", 10) == "# Earlier\n"


def test_a_line_said_aloud_weighs_three_at_bedtime():
    assert IMPORTANT_WORDS[': "'] == 3
    sim = village()
    while sim.state["tick"] < 2 * TICKS_PER_DAY:
        sim.step()
    said = [e for a in sim.state["agents"] for e in a["episodes"] if ': "' in e["text"]]
    assert said and all(e["importance"] >= 3 for e in said)


def test_two_keep_their_last_lines_and_an_answer_shows_those_from_before_today():
    mind = Turns()
    sim, me, t = played(mind=mind)
    stepped(sim, [say(t, "Is the well dry again?")], 4)
    mine, theirs = me["talks"][str(t["id"])], t["talks"][str(me["id"])]
    assert mine == theirs and mine[0][1:] == [me["id"], "Is the well dry again?"]
    assert "# Lately with" not in mind.of("answer", t["id"])[-1].prompt  # today's are in "# Today" already
    for x in (mine, theirs):  # as if said yesterday at this hour
        for row in x:
            row[0] -= TICKS_PER_DAY
    stepped(sim, [say(t, "And the bread, is it ready?")], 4)
    p = mind.of("answer", t["id"])[-1].prompt
    lately = p.split(f"# Lately with {me['name']}\n", 1)[1].split("\n\n", 1)[0]
    assert f'{me["name"]}: "Is the well dry again?"' in lately and "bread" not in lately
    assert p.index("# Lately with") < p.index("# Now")


def test_the_talk_keeps_its_latest_lines_and_lately_fits_its_budget():
    sim = Sim(1, 10, StubMind())
    a, b = sim.state["agents"][:2]
    for i in range(TALK_KEEP + 3):
        sim._said_to(a["id"], b["id"], f"line {i} " + "y" * 150)
    assert [r[2].split()[1] for r in a["talks"][str(b["id"])]] == [str(i) for i in range(3, TALK_KEEP + 3)]
    sim.state["tick"] += TICKS_PER_DAY
    out = sim._lately(a, b["id"])
    assert out.startswith(f"# Lately with {b['name']}\n") and len(out) <= LATELY_BUDGET * 4
    assert out.endswith('"line %d %s"' % (TALK_KEEP + 2, "y" * 150))  # the newest kept
    assert sim._lately(a, None) == "" and sim._lately(b, a["id"]).count("- day") >= 1


def test_a_long_talk_today_keeps_the_lines_from_before_today():
    """Review F1 on #239: today's lines are capped apart from earlier days', so three exchanges today leave
    "# Lately with" what it showed before them."""
    sim = Sim(1, 10, StubMind())
    a, b = sim.state["agents"][:2]
    sim.state["tick"] = TICKS_PER_DAY + 30
    sim._said_to(a["id"], b["id"], "The well by the mill is dry.")
    sim._said_to(b["id"], a["id"], "Then fetch from the river.")
    sim.state["tick"] = 2 * TICKS_PER_DAY + 30
    before = sim._lately(b, a["id"])
    assert before.count("- day") == 2
    for i in range(TALK_KEEP + 2):
        sim._said_to(a["id"], b["id"], f"line {i}")
        sim._said_to(b["id"], a["id"], f"reply {i}")
    assert sim._lately(b, a["id"]) == before
    kept = b["talks"][str(a["id"])]
    assert len(kept) == 2 + TALK_KEEP and kept[-1][2] == f"reply {TALK_KEEP + 1}"


def test_a_living_turn_about_someone_shows_its_lines_with_them_from_before_today():
    mind = Turns(lambda req: {"say_to": next(iter(req.view["life"]["people"]), "nobody"), "say": "Fine weather."})
    sim, me, t = played(mind=mind)
    stepped(sim, [say(t, "Good morning to you.")], 3)
    for x in (me, t):
        for row in x.get("talks", {}).get(str(t["id"] if x is me else me["id"]), []):
            row[0] -= TICKS_PER_DAY
    stepped(sim, [], 12)  # the exchange's window closes
    about = []
    for _ in range(12):
        t["life"]["arrived"] = {"who": me["id"], "tick": sim.state["tick"], "event": 0, "do": "ask after the well"}
        stepped(sim, [], 1)
        about = [r for r in mind.of("turn", t["id"]) if r.view["life"].get("who") == me["id"]]
        if about:
            break
    about = [r for r in mind.of("turn", t["id"]) if r.view["life"].get("who") == me["id"]]
    assert about and all(f"# Lately with {me['name']}" in r.prompt for r in about)
    assert S.LATELY_BUDGET == LATELY_BUDGET
