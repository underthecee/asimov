import pytest


@pytest.fixture
def days_from_0(monkeypatch, days_at_landing, tail_clip, met_by_record):
    """Until contract-1b the engine's words named the world's first day "Day 0"; from it on, "Day 1"
    (claims.FIRST_DAY). That moved every prompt and so every log. A test that pins an earlier engine's bytes asks
    for the old count, and so shows that nothing else has moved since. Every such engine also filed notes under the
    day a reflection landed on (days_at_landing, below), clipped a long section's bare tail (tail_clip), and read
    any relationship record as a meeting (met_by_record)."""
    from asiimov import claims
    monkeypatch.setattr(claims, "FIRST_DAY", 0)


@pytest.fixture
def days_at_landing(monkeypatch):
    """Until day-label (engine 69) a bedtime reflection filed every note under the day it landed on, and "# Today"
    showed bare HH:MM whatever day a note was made: a reflection after midnight moved the prompts and so the log. A
    test that pins an earlier engine's bytes asks for the old labels: notes keep no ticks, so both fall back, and the
    state's hash leaves out the key 69 added (`recent_ticks`), so shows that nothing else has moved. Core lines keep
    their bare times too (core-day, engine 70)."""
    import hashlib

    from asiimov import sim as S
    note = S.Sim._note

    def untimed(self, aid, text):
        note(self, aid, text)
        self.state["agents"][aid]["recent_ticks"] = []  # never as long as "recent": the fallback, every time

    def unticked_hash(self):
        state = {**self.state, "agents": [{k: v for k, v in a.items() if k != "recent_ticks"}
                                          for a in self.state["agents"]]}
        return hashlib.sha256(S.canonical({"state": state, "rng": self.rng.counters}).encode()).hexdigest()
    monkeypatch.setattr(S.Sim, "_note", untimed)
    monkeypatch.setattr(S.Sim, "state_hash", unticked_hash)
    monkeypatch.setattr(S.Sim, "_core_day", lambda self, a, line: line)  # core-day (70): core lines as written


@pytest.fixture
def tail_clip(monkeypatch):
    """Until fetch-retry + today-heading (engine 71) memory._clip kept a long section's last characters, heading or
    not. A test that pins an earlier engine's prompts or log asks for that clip."""
    from asiimov import memory
    monkeypatch.setattr(memory, "_clip", lambda text, budget: text if len(text) <= budget * 4 else text[-budget * 4:])


@pytest.fixture
def met_by_record(monkeypatch):
    """Until met-truth (realness check 1) three face-to-face contacts stamped no contact (an ask met with nothing to
    spare, a theft seen on the thief's side, a snub), the words read any relationship record, hearsay's
    too, as a meeting, an answer's tail said "You know X." of anyone its line named who was here, and the prompts of
    its stated tails fit "Here:" from its own cut list, and "People I know" didn't say "never met" of anyone. A test
    that pins an earlier engine's bytes asks for that."""
    from asiimov import memory, sim as S, sim_claims
    monkeypatch.setattr(memory, "NEVER_MET", "")
    monkeypatch.setattr(S, "TOLD_HERE_ALL", False)
    monkeypatch.setattr(S.Sim, "_face", lambda self, a, b: None)
    monkeypatch.setattr(S.Sim, "_met_in_person", S.Sim._has_met)
    monkeypatch.setattr(sim_claims, "HERE_FACT", " You know {name}.")
