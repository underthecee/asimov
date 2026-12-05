"""day-label (engine 69; Steering 2026-12-05 18:40Z, plan/contract-1-spec.md "Steering on the kept-come field read"):
a note goes into "# Earlier" under the day it was made, whatever tick the bedtime reflection lands on. In the 67 AI
playtest 70 of 300 reflections landed after midnight, and their whole day read as the next one (Isba, Day 2 09:10:
"day 2 12:00 went to find Mimi Sasa", then "I was delayed, but I meant to come")."""
from asiimov.minds import StubMind
from asiimov.sim import TICKS_PER_DAY, Sim


def test_a_note_is_filed_under_its_own_day_however_late_the_reflection_lands():
    sim = Sim(3, 12, StubMind())
    sim.run_until(TICKS_PER_DAY - 3)  # Day 1, 23:30
    a = next(x for x in sim.state["agents"] if not x["asleep"])
    a["recent"], a["recent_ticks"] = [], []
    sim._note(a["id"], "went to find a friend")  # Day 1, 23:30
    sim.state["tick"] = TICKS_PER_DAY + 2  # Day 2, 00:20: a note after midnight, before it sleeps
    sim._note(a["id"], "sat by the fire")
    sim.state["tick"] = TICKS_PER_DAY + 4  # the reflection lands at 00:40
    sim._fall_asleep(a, 0, None)
    assert "day 1 23:30 went to find a friend" in [e["text"] for e in a["episodes"]]
    assert "day 2 00:20 sat by the fire" in [e["text"] for e in a["episodes"]]
    assert a["recent"] == [] and a["recent_ticks"] == []


def test_a_state_from_before_69_files_its_notes_under_the_landing_day():
    sim = Sim(3, 12, StubMind())
    sim.run_until(TICKS_PER_DAY + 4)
    a = sim.state["agents"][0]
    a.pop("recent_ticks", None)
    a["recent"] = ["12:00 worked the field"]
    sim._fall_asleep(a, 0, None)
    assert "day 2 12:00 worked the field" in [e["text"] for e in a["episodes"]]
    assert a["recent_ticks"] == []


def test_every_note_keeps_its_tick_beside_it():
    sim = Sim(3, 12, StubMind())
    sim.run_until(TICKS_PER_DAY // 2)
    for a in sim.state["agents"]:
        assert len(a["recent"]) == len(a["recent_ticks"]) and all(t <= sim.state["tick"] for t in a["recent_ticks"])


def test_a_today_note_from_before_midnight_names_its_day():
    """Steering 18:45Z: a "# Today" note made on another day than now leads with its day; the rest keep bare HH:MM."""
    from asiimov.memory import render_files
    sim = Sim(3, 12, StubMind())
    sim.run_until(TICKS_PER_DAY - 3)  # Day 1, 23:30
    a = next(x for x in sim.state["agents"] if not x["asleep"])
    a["recent"], a["recent_ticks"] = [], []
    sim._note(a["id"], "went to find a friend")
    sim.state["tick"] = TICKS_PER_DAY + 2  # Day 2, 00:20, before the fold
    sim._note(a["id"], "sat by the fire")
    today = render_files(a, sim.state)["recent.md"].split("\n")[1:]
    assert today == ["- day 1 23:30 went to find a friend", "- 00:20 sat by the fire"]
    a.pop("recent_ticks")  # a state from before 69 shows its notes as they were
    assert render_files(a, sim.state)["recent.md"].split("\n")[1:] == ["- 23:30 went to find a friend",
                                                                       "- 00:20 sat by the fire"]


def test_a_core_line_led_by_a_bare_time_takes_its_notes_day():
    """core-day (engine 70; Steering 19:11Z): a promoted core line led by HH:MM gets the day of the note it matches,
    else the day the villager woke; other lines are as the reflection wrote them."""
    sim = Sim(3, 12, StubMind())
    sim.run_until(TICKS_PER_DAY - 3)  # Day 1, 23:30
    a = next(x for x in sim.state["agents"] if not x["asleep"])
    a["recent"], a["recent_ticks"], a["core"] = [], [], []
    a["wake_tick"] = 40  # it woke on day 1
    sim._note(a["id"], "went to find a friend")  # Day 1, 23:30
    sim.state["tick"] = TICKS_PER_DAY + 4  # the reflection lands on day 2, 00:40
    sim._fall_asleep(a, 0, {"core": ["23:30 went to find a friend, as I promised", "9:00 the market was busy"]})
    assert a["core"] == ["day 1 23:30 went to find a friend, as I promised", "day 1 09:00 the market was busy"]
    assert sim._core_day(a, "I keep my word") == "I keep my word"
    assert sim._core_day(a, "day 1 23:30 went out") == "day 1 23:30 went out"


def test_two_notes_at_one_minute_a_day_apart_the_copied_one_gives_the_day():
    """Review on #158: `recent` can span a little over a day, so a minute can hold two notes a day apart. The note the
    line copies gives its day; with no copy, the latest at that minute does."""
    sim = Sim(3, 12, StubMind())
    a = sim.state["agents"][0]
    a["recent"] = ["23:10 Rita came to find me, as they promised", "23:10 sat by the fire"]
    a["recent_ticks"] = [TICKS_PER_DAY + 139, 2 * TICKS_PER_DAY + 139]  # day 2 23:10, day 3 23:10
    assert sim._core_day(a, "23:10 sat by the fire, warm") == "day 3 23:10 sat by the fire, warm"
    assert sim._core_day(a, "23:10 Rita came to find me, as they promised") == \
        "day 2 23:10 Rita came to find me, as they promised"
    assert sim._core_day(a, "23:10 something else") == "day 3 23:10 something else"


def test_a_clipped_section_keeps_its_heading_and_whole_lines():
    """71 (Steering 20:13Z): a busy day's "# Today" lost its heading to the clip, and its HH:MM notes read as
    Earlier's (438 of 48,496 prompts in the pre-play check on 70). The heading stays, then the latest whole lines."""
    from asiimov.memory import _clip
    text = "# Today\n" + "\n".join(f"- {h:02d}:00 did thing number {h}" for h in range(24))
    out = _clip(text, 40)  # 160 characters
    assert out.startswith("# Today\n- ") and out.endswith("- 23:00 did thing number 23") and len(out) <= 160
    assert all(line.startswith("- ") for line in out.split("\n")[1:])
    assert _clip(text, 1000) == text and _clip("no heading " * 40, 10) == ("no heading " * 40)[-40:]
