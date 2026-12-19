"""Engine 157 (E2B), F7: a run of one talk's notes is one line in "# Today".

Plan 05 §1: "HH:MM talked with X at P" notes, one a talk, were 32% of "# Today"'s tokens. Now a run of consecutive
notes of one day that say the same talk (Talk's own "talked with NAME at PLACE") shows as one line,
"HH:MM–HH:MM talked with NAME at PLACE (N times)", at the run's first tick. Render time only: agent["recent"], its
ticks and the bedtime fold are untouched, and a lone talk, or any other note, is its note as it was.
memory.TODAY_COMPACT = False is Engine 156's Today.
"""
import re

import pytest

from asiimov import memory
from asiimov.invariants import Checker
from asiimov.memory import STAMP, TALKED, _compact_talks, _stamped, _today, _when, render_files
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY as D, Sim

T = "talked with Ande Sasa at the plaza"
RUN = re.compile(r"(\d\d:\d\d)–(\d\d:\d\d) (talked with \S.*) \((\d+) times\)$")


def _hm(t: int) -> str:
    m = (t % D) * 10
    return f"{m // 60:02d}:{m % 60:02d}"


def rows(*spec):
    """(note, tick) rows as Sim._note writes them: each (words, tick) led by its time."""
    return [(f"{_hm(t)} {w}", t) for w, t in spec]


def agent(spec):
    r = rows(*spec)
    return {"recent": [n for n, _ in r], "recent_ticks": [t for _, t in r]}


class Recorder(StubMind):
    def __init__(self):
        self.reqs = []

    def decide(self, req):
        self.reqs.append(req)
        return super().decide(req)


def bare(x):
    """An event's data with every prompt's hash (16 hex digits: memory.prompt_hash) taken out (as test_days')."""
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items()}
    if isinstance(x, list):
        return [bare(v) for v in x]
    return "#" if isinstance(x, str) and re.fullmatch(r"[0-9a-f]{16}", x) else x


def today_of(prompt: str) -> list[str]:
    """A prompt's "# Today" lines (not "# Today's plan")."""
    _, sep, rest = prompt.partition("\n# Today\n")
    return rest.split("\n\n", 1)[0].split("\n") if sep else []


def stands_for(shown: list, notes: list):
    """Check that the rows Today shows (line, tick) are the notes (line, tick) in order, a compacted run standing for
    its consecutive same-day notes of one talk, from its first's time to its last's; and that no run is left uncut."""
    i = 0
    for k, (line, at) in enumerate(shown):
        m = RUN.match(line)
        if m is None:
            assert (line, at) == notes[i], (line, notes[i])
            i += 1
            continue
        n = int(m.group(4))
        assert n >= 2
        run = notes[i:i + n]
        assert len(run) == n and run[0][1] == at
        assert all(TALKED.match(x).group(2) == m.group(3) and t // D == at // D for x, t in run)
        assert (run[0][0][:5], run[-1][0][:5]) == (m.group(1), m.group(2))
        i += n
    assert i == len(notes)
    for (x, s), (y, t) in zip(shown, shown[1:]):  # maximal: no two rows in a row are one talk on one day
        assert talk(x) is None or talk(x) != talk(y) or s // D != t // D, (x, y)


def talk(line: str):
    """The talk a row says (its words after the time or times), or None for any other note."""
    m = RUN.match(line)
    if m:
        return m.group(3)
    m = TALKED.match(line)
    return m.group(2) if m else None


def test_a_run_of_one_talk_is_one_line():
    assert _compact_talks(rows((T, 60), (T, 61), (T, 62))) == [(f"10:00–10:20 {T} (3 times)", 60)]


def test_a_lone_talk_and_every_other_note_are_as_they_were():
    r = rows((T, 60), ("ate", 61), (T, 62), (T, 63), ("talked with Ande Sasa at the market", 64), (T, 65),
             ("went to see Ande Sasa at the plaza", 66))
    assert _compact_talks(r) == [r[0], r[1], (f"10:20–10:30 {T} (2 times)", 62), r[4], r[5], r[6]]
    assert _compact_talks([]) == []


def test_another_name_or_place_breaks_a_run():
    other = "talked with Ande Sasa at the market"
    r = rows((T, 60), (T, 61), (other, 62), (other, 63), ("talked with Rideba Orlen at the plaza", 64))
    assert _compact_talks(r) == [(f"10:00–10:10 {T} (2 times)", 60), (f"10:20–10:30 {other} (2 times)", 62), r[4]]


def test_a_run_breaks_at_midnight():
    r = rows((T, D - 2), (T, D - 1), (T, D), (T, D + 1))
    assert _compact_talks(r) == [(f"23:40–23:50 {T} (2 times)", D - 2), (f"00:00–00:10 {T} (2 times)", D)]


def test_a_run_from_before_midnight_names_its_day_and_reads_as_a_stamp():
    a = agent([(T, D - 2), (T, D - 1), (T, D), (T, D + 1), ("sat by the fire", D + 2)])
    state = {"tick": D + 5}
    assert _today(a, state) == [f"day 1 23:40–23:50 {T} (2 times)", f"00:00–00:10 {T} (2 times)", "00:20 sat by the fire"]
    line = f"- {_today(a, state)[0]}"
    assert STAMP.match(line).groups() == ("1", "23:40–23:50")
    assert _stamped(line, D + 5) == f"- yesterday 23:40–23:50 {T} (2 times)"
    assert _when(line) < _when("- day 1 23:45 ate") < _when("- day 2 00:00 woke"), "a range sorts by its start"
    assert STAMP.match("- day 1 23:40 ate").groups() == ("1", "23:40"), "a plain stamp is as it was"


def test_render_time_only_and_seam_off_is_156s(monkeypatch):
    sim = Sim(3, 12, StubMind())
    sim.run_until(70)
    a = sim.state["agents"][0]
    a.update(agent([(T, 60), (T, 61), ("ate", 62)]))
    before = (list(a["recent"]), list(a["recent_ticks"]))
    state = sim.state
    assert render_files(a, state)["recent.md"] == f"# Today\n- 10:00–10:10 {T} (2 times)\n- 10:20 ate"
    assert (a["recent"], a["recent_ticks"]) == before, "the notes themselves are untouched"
    monkeypatch.setattr(memory, "TODAY_COMPACT", False)
    assert _today(a, state) == [f"10:00 {T}", f"10:10 {T}", "10:20 ate"]
    assert render_files(a, state)["recent.md"] == f"# Today\n- 10:00 {T}\n- 10:10 {T}\n- 10:20 ate"


def test_a_state_from_before_69_shows_its_notes_as_they_were():
    a = agent([(T, 60), (T, 61)])
    a.pop("recent_ticks")
    assert _today(a, {"tick": 70}) == [f"10:00 {T}", f"10:10 {T}"]


@pytest.fixture(scope="module")
def played():
    """The default village (seed 1, 25 villagers, the stub's own turns) through a day and a half, under the Checker."""
    sims = {}
    for on in (True, False):
        mp = pytest.MonkeyPatch()
        mp.setattr(memory, "TODAY_COMPACT", on)
        try:
            sim = Sim(1, 25, Recorder())
            check = Checker(sim)
            while sim.state["tick"] < D + D // 2:
                assert check.step() == []
            sim.finish()
            sims[on] = sim
            if on:
                sims["replay"] = replay(sim.events).state_hash() == sim.state_hash()
        finally:
            mp.undo()
    return sims


def test_a_played_village_shows_runs_in_its_prompts(played):
    sim = played[True]
    shown = [x for r in sim.mind.reqs for x in today_of(r.prompt) if RUN.match(x[2:])]
    assert shown and {r.kind for r in sim.mind.reqs if any(RUN.match(x[2:]) for x in today_of(r.prompt))} >= \
        {"deliberate", "reflect"}
    assert played["replay"]


def test_compaction_changes_only_what_the_prompts_say(played):
    """The same village either way: every event alike but for the prompts' hashes, every request at the same tick
    for the same villager, and every "# Today" the stub was shown standing for the same notes as 156's."""
    on, off = played[True], played[False]
    assert len(on.events) == len(off.events)
    for x, y in zip(on.events, off.events):
        assert (x.tick, x.kind, x.actor, x.parents, x.origin) == (y.tick, y.kind, y.actor, y.parents, y.origin)
        assert bare(x.data) == bare(y.data) or x.kind in ("checkpoint", "end"), x.kind
    reqs = list(zip(on.mind.reqs, off.mind.reqs))
    assert reqs and all((r.tick, r.agent_id, r.kind) == (q.tick, q.agent_id, q.kind) for r, q in reqs)
    assert any(today_of(r.prompt) != today_of(q.prompt) for r, q in reqs)
    for a, b in zip(on.state["agents"], off.state["agents"]):
        assert (a["recent"], a["recent_ticks"]) == (b["recent"], b["recent_ticks"])
        notes = list(zip(a["recent"], a["recent_ticks"]))
        stands_for(_compact_talks(notes), notes)
