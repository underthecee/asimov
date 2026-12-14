import pytest


@pytest.fixture
def days_from_0(monkeypatch, days_at_landing, tail_clip, met_by_record, no_record_lines, no_lately,
                no_playtest_v3, no_displaced, no_engine_143):
    """Until contract-1b the engine's words named the world's first day "Day 0"; from it on, "Day 1"
    (claims.FIRST_DAY). That moved every prompt and so every log. A test that pins an earlier engine's bytes asks
    for the old count, and so shows that nothing else has moved since. Every such engine also filed notes under the
    day a reflection landed on (days_at_landing, below), clipped a long section's bare tail (tail_clip), read
    any relationship record as a meeting (met_by_record), wrote record-lines' three lines as before
    (no_record_lines), and kept memory as before memory-and-repeats (no_lately)."""
    from asiimov import claims
    monkeypatch.setattr(claims, "FIRST_DAY", 0)


@pytest.fixture
def no_engine_143(monkeypatch):
    """Before 143: in-flight living turns didn't hold departures/bedtime, meet/talk notes wrote raw place keys,
    `_economy` omitted goods prices, `_life_head` omitted carried goods, and `_do_buy` used `_buy_want` alone."""
    from asiimov.sim import Sim

    monkeypatch.setattr(Sim, "_turn_pending", lambda self, a: False)
    monkeypatch.setattr(Sim, "_note_place", lambda self, place, viewer, other=None: f"at the {place}")
    monkeypatch.setattr(Sim, "_goods_prices_line", lambda self: "")
    monkeypatch.setattr(Sim, "_life_goods", lambda self, a: ())
    monkeypatch.setattr(Sim, "_do_buy", lambda self, a, eid, action, target: (self._buy(a, eid), None)[1])


@pytest.fixture
def no_displaced(monkeypatch):
    """Before 139 a rule step lost its slot without a displaced event. Preserve the old event ids for byte pins."""
    from asiimov.sim import Sim

    monkeypatch.setattr(Sim, "_displaced", lambda self, a, displaced, by, new_event: None)


@pytest.fixture(params=[False, True], ids=["current", "before-139"])
def before_139(request):
    """Check the current log and keep the original byte control for the same inputs."""
    if request.param:
        request.getfixturevalue("no_displaced")
        request.getfixturevalue("no_engine_143")
    return request.param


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
    monkeypatch.setattr(S.Sim, "_core_day", lambda self, a, line, told=None: line)  # core-day (70): core lines as written


@pytest.fixture
def tail_clip(monkeypatch):
    """Until fetch-retry + today-heading (engine 71) memory._clip kept a long section's last characters, heading or
    not. A test that pins an earlier engine's prompts or log asks for that clip."""
    from asiimov import memory
    monkeypatch.setattr(memory, "_clip", lambda text, budget: text if len(text) <= budget * 4 else text[-budget * 4:])


@pytest.fixture
def no_lately(monkeypatch):
    """Until memory-and-repeats (engine 109) "# Earlier" was clipped as any section (_clip), a note quoting words said
    aloud weighed 1 at bedtime, and no one kept its lines with another (`talks`), so no prompt had "# Lately with". A
    test that pins an earlier engine's bytes asks for that."""
    from asiimov import memory, sim as S
    monkeypatch.setattr(memory, "_clip_head", lambda text, budget: memory._clip(text, budget))
    monkeypatch.delitem(S.IMPORTANT_WORDS, ': "')
    monkeypatch.setattr(S.Sim, "_said_to", lambda self, speaker, listener, quoted: None)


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


@pytest.fixture
def no_record_lines(monkeypatch):
    """Until record-lines (engine 82) an answer's "# Earlier" led with no own acts of the listener's (own_acts), the
    owe-nothing sentence of an answer's tail was "Every yes of yours was handed over at once, so you owe them
    nothing.", and a heard broken word named no one it was broken to, nor said "me" to the one it was broken to. A
    test that pins an earlier engine's bytes asks for that. (82's "You owe X nothing." beside the speaker's own
    broken word is not set aside: no pin reaches it.)"""
    from asiimov import contracts, own_acts, sim as S, sim_claims, sim_talk
    old, new, line = " Every yes of yours was handed over at once, so you owe them nothing.", contracts.OWE_NOTHING, \
        sim_talk.talk_record_line
    monkeypatch.setattr(own_acts, "OWN_ACTS", False)
    for mod in (contracts, S):
        monkeypatch.setattr(mod, "OWE_NOTHING", old)
    for mod in (sim_talk, S):  # the talk's own decide prompt, and every tail
        monkeypatch.setattr(mod, "talk_record_line",
                            lambda name, given, refused, standing=new: line(name, given, refused, standing).replace(new, old))
    monkeypatch.setattr(contracts, "HEARD_BROKE", "{name} broke their word ({heard})")
    monkeypatch.setattr(contracts, "HEARD_LATE", "{name} broke their word and paid late ({heard})")
    monkeypatch.setattr(sim_claims, "BROKEN", ())


@pytest.fixture
def no_playtest_v3(monkeypatch):
    """Until engine 135 (playtest-v3 fixes), answer/offer tails said `You answer them now.` and `back to them`,
    `trade` asks emitted no `what`/`price` fields, and `mind_answer` did not surface pending-ask context."""
    from asiimov import sim as S
    monkeypatch.setattr(S, "answer_to", lambda who: "them")
    monkeypatch.setattr(S.Sim, "_ask_terms", lambda self, a, t, action: {})
    monkeypatch.setattr(S.Sim, "_pending_ask_fact", lambda self, f, a, sp: "")
