"""interpret, step 1 (plan/interpret-design.md; Steering 2026-12-11 06:22Z, point 2): the one reading of a line that
sees the conversation, asked in the shadow. Behind the talk key `interpret` every line the player's body says to a
villager, and every villager's reply to it, is read off the critical path and logged as `mind_interpret` two ticks on;
it moves nothing, a slow reading lands as `late` without holding the tick, and a replay is byte-identical."""
import json
import random
from concurrent.futures import Future

from asiimov.interpret import (ALSO_FIELD, FIELDS, INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, OFF_LIST, interpret_prompt,
                               interpret_read, interpret_schema, places, resolve_day, standing_words)
from asiimov.llm import READING_KINDS, FIRST_KINDS, LANE_KINDS, schema_for
from asiimov.minds import MindReply
from asiimov.replay import replay
from test_talk1 import world
from test_text1 import Mind, PRIVATE, ready, typed

ON = {**PRIVATE, "interpret": 1}
READ = {"quote": "hey", "act": "chat", "by": "speaker", "what": "nothing", "count": "1", "where": NO_PLACE,
        "day": "not said", "hour": "not said", "answer": "none", "sure": "clear"}


class Reader(Mind):
    """The stub, with every interpret reading answered as `READ` (or `raw`)."""

    def __init__(self, raw=None, **kw):
        super().__init__(**kw)
        self.read_raw = raw

    def decide(self, req):
        if req.kind == "interpret":
            self.reqs.append(req)
            return MindReply(self.read_raw if self.read_raw is not None else json.dumps(READ), self.model,
                             {"temperature": 0}, "stop")
        return super().decide(req)


def shadow(sim):
    return [e for e in sim.events if e.kind == "mind_interpret"]


def test_the_prompt_lists_both_homes_and_the_schema_takes_only_listed_values():
    where = places("Mira Dunne", "Tod Harrow")
    assert where[-4:] == ["Mira Dunne's home", "Tod Harrow's home", NO_PLACE, OFF_LIST]
    schema = interpret_schema(where)
    assert list(schema["properties"]) == [*FIELDS, ALSO_FIELD] and schema["required"] == [*FIELDS, ALSO_FIELD]
    assert schema["properties"]["where"]["enum"] == where
    legacy_schema = interpret_schema(where, legacy=True)
    assert list(legacy_schema["properties"]) == list(FIELDS)
    p = interpret_prompt("Mira Dunne", "Tod Harrow", "meet me at 6pm in the woods?", [("Tod Harrow", "Hello.")],
                         [], "Day 2, 14:20", where, 14)
    assert 'Mira Dunne says to Tod Harrow: "meet me at 6pm in the woods?"' in p and "now, right away or at once is 14" in p
    assert "- Nothing." in p and 'Tod Harrow: "Hello."' in p
    assert interpret_read(READ, where) == READ
    assert interpret_read({**READ, "where": "the river"}, where) is None  # a place off the list is out of form
    assert interpret_read({**READ, "hour": 18}, where) is None  # every field a string, as the schema has it
    assert interpret_read({k: v for k, v in READ.items() if k != "sure"}, where) is None


def test_standing_items_say_who_owes_or_asks_what():
    s, li = "Mira Dunne", "Tod Harrow"
    assert standing_words({"kind": "ask", "by": "listener", "what": "food", "count": 1}, s, li) == \
        "Tod Harrow asked Mira Dunne for 1 food now, and Mira Dunne hasn't answered."
    assert standing_words({"kind": "proposal", "by": "speaker", "doer": "both", "what": "meeting", "count": 1,
                           "where": "the woods", "day": "today", "hour": "18"}, s, li) == \
        "Mira Dunne asked Tod Harrow to meet in the woods today at 18:00, and Tod Harrow hasn't answered."
    assert standing_words({"kind": "promise", "by": "speaker", "what": "coin", "count": 2, "where": NO_PLACE,
                           "day": "tomorrow", "hour": "12"}, s, li) == \
        "Mira Dunne promised to bring Tod Harrow 2 coin tomorrow at 12:00. It still stands."


def test_interpret_is_a_reading_off_the_reply_path():
    assert "interpret" in READING_KINDS  # asked at temperature 0
    assert "interpret" not in FIRST_KINDS and "interpret" not in LANE_KINDS  # no reply waits on it, nor plan's lane


def test_a_typed_line_and_its_reply_are_read_in_the_shadow_two_ticks_on():
    mind = Reader()
    sim, me, to, ag = ready(mind, talk=ON)
    sid = typed(sim, to, "hey tod, meet me at 6pm in the woods?")
    said = next(e for e in sid if e.kind == "said")
    reply = next(e for e in sid if e.kind == "reply")
    assert not shadow(sim)  # not yet: it lands two ticks after its line
    sim.step([])
    sim.step([])
    got = shadow(sim)
    line = next(e for e in got if e.data["line"] == said.id)
    assert line.data["attempt"] == INTERPRET_LINE and line.actor == to and line.parents == [said.id]
    assert line.data["read"] == READ and line.data["speaker"] == me and line.data["listener"] == to
    assert line.tick == said.tick + 2 and line.data["filed"] == said.tick
    back = next(e for e in got if e.data["line"] == reply.id)
    assert back.data["attempt"] == INTERPRET_REPLY and back.actor == to and back.data["speaker"] == to
    req = next(r for r in mind.reqs if r.kind == "interpret" and r.view["interpret"]["line"] == reply.id)
    assert 'hey tod, meet me at 6pm in the woods?"' in req.prompt  # the reply's reading sees the line before it
    assert schema_for(req)["properties"]["where"]["enum"][-2:] == [NO_PLACE, OFF_LIST]


def test_the_shadow_moves_nothing():
    """The same world and lines with the key on and off: every body holds the same, every relationship is the same,
    and the log differs only by the readings' own events."""
    worlds = []
    for talk in (PRIVATE, ON):
        mind = Reader(decide="yes")
        sim, me, to, ag = ready(mind, talk=talk)
        for text in ("hey there", "could you spare some food?", "I'll bring you 2 coin tomorrow at noon"):
            typed(sim, to, text)
        for _ in range(3):
            sim.step([])
        worlds.append(sim)
    off, on = worlds
    assert not shadow(off) and len(shadow(on)) >= 3
    assert [(a["inv"], a["relationships"]) for a in off.state["agents"]] == \
        [(a["inv"], a["relationships"]) for a in on.state["agents"]]
    assert off.state.get("contracts") == on.state.get("contracts")
    assert [e.kind for e in off.events] == [e.kind for e in on.events if e.kind != "mind_interpret"]


def test_a_reading_out_of_form_lands_with_nothing_read():
    sim, me, to, ag = ready(Reader(raw='{"act":"gives"}'), talk=ON)
    typed(sim, to, "here, take 2 bread")
    sim.step([])
    sim.step([])
    assert shadow(sim) and all(e.data["read"] == {} for e in shadow(sim))


def talking(mind, sim, me, ticks=40, seed=4):
    """The player's body says a line to someone beside it on most ticks, as a person at the keyboard might."""
    r = random.Random(seed)
    texts = ["hey there", "could you spare some food?", "meet me at the market tomorrow at noon",
             "I'll bring you 2 coin tonight", "here, take 1 food", "ha, nice hat"]
    for _ in range(ticks):
        ag = sim.state["agents"]
        here = [o["id"] for o in ag if o["id"] != me and o["place"] is not None and o["place"] == ag[me]["place"]
                and not o["asleep"]]
        sim.step([{"kind": "act", "action": "say", "target": r.choice(here), "text": r.choice(texts)}]
                 if here and r.random() < 0.6 else [])
    sim.finish()


def test_the_shadow_replays_byte_for_byte():
    """A world nothing was set in by hand, so the whole log replays: lines and replies read, and every reading is
    served from the record at its filing tick."""
    mind = Reader()
    sim, me, to = world(mind, dict(ON))
    talking(mind, sim, me)
    got = shadow(sim)
    assert {e.data["attempt"] for e in got} == {INTERPRET_LINE, INTERPRET_REPLY}, "vacuous: lines and replies read"
    assert all(e.tick == e.data["filed"] + 2 and e.data["read"] == READ for e in got)
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_reading_not_back_by_its_tick_lands_late_and_holds_nothing():
    """A slow server: the shadow lands `late` at its tick instead of waiting, and the replay serves `late` too."""
    mind = Reader()
    sim, me, to = world(mind, dict(ON))
    sim._send = lambda req, send=sim._send: Future() if req.kind == "interpret" else send(req)  # still at the server
    talking(mind, sim, me, ticks=12)
    late = shadow(sim)
    assert late and all(e.mind["finish_reason"] == "late" and e.data["read"] == {} for e in late)
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_the_readings_keys_are_their_own():
    """Replay finds a mind event by its villager, tick and attempt: interpret's two never meet another reading's,
    living's dawn and turn included, which a living villager can ask in the same tick."""
    from asiimov.claims import HEARD_ATTEMPT, PASS_ATTEMPT, PLEA_ATTEMPT, PLEA_BACK_ATTEMPT
    from asiimov.contracts import BRING_ATTEMPT, VOW_ATTEMPT
    from asiimov.sim_choose import CHOOSE_ATTEMPT
    from asiimov.sim_living import ATTEMPT
    from asiimov.sim_talk import DECIDE_ATTEMPT
    from asiimov.sim_typed import HANDS_ATTEMPT, YESNO_ATTEMPT
    others = {0, 1, DECIDE_ATTEMPT, PASS_ATTEMPT, HEARD_ATTEMPT, VOW_ATTEMPT, PLEA_ATTEMPT, PLEA_BACK_ATTEMPT,
              BRING_ATTEMPT, CHOOSE_ATTEMPT, YESNO_ATTEMPT, HANDS_ATTEMPT, *ATTEMPT.values()}
    assert INTERPRET_LINE != INTERPRET_REPLY and not {INTERPRET_LINE, INTERPRET_REPLY} & others


def test_a_world_without_the_key_files_nothing():
    mind = Reader()
    sim, me, to, ag = ready(mind, talk=PRIVATE)
    typed(sim, to, "hey tod")
    for _ in range(3):
        sim.step([])
    assert not shadow(sim) and "interpreting" not in sim.state and "interp_lines" not in sim.state
    assert not [r for r in mind.reqs if r.kind == "interpret"]


def test_a_world_resumed_with_a_reading_out_lands_it_as_the_unbroken_world_does():
    """A reading filed and sent, then the world snapshotted and resumed: the resumed world asks it again at its next
    commit and lands the same event at the same tick."""
    from asiimov.sim import Sim
    mind = Reader()
    sim, me, to, ag = ready(mind, talk=ON)
    typed(sim, to, "hey tod, meet me at the woods tomorrow at 6pm")  # filed, and sent at the step after the line
    assert sim.state["interpreting"]
    again = Sim.restore(json.loads(json.dumps(sim.snapshot())), sim.events, mind)
    assert again.state_hash() == sim.state_hash()
    for w in (sim, again):
        w.step([])
        w.step([])
    assert [e.to_json() for e in shadow(again)] == [e.to_json() for e in shadow(sim)] and shadow(sim)
    assert again.state_hash() == sim.state_hash()


def test_the_cli_asks_for_it_only_when_told():
    from asiimov.live import talk_params
    assert talk_params("private", True, interpret=True)["interpret"] == 1
    assert "interpret" not in talk_params("private", True)


def test_the_stand_in_minds_read_every_line_as_chat():
    """Review of #242, F1: `live --interpret` takes --mind stub and script too, so the stand-ins answer the reading
    (every line read as chat, in form) rather than fall through to reflect."""
    from asiimov.minds import ScriptMind, StubMind
    for mind in (StubMind(), ScriptMind()):
        sim, me, to, ag = ready(mind, talk=ON)
        typed(sim, to, "hey tod, meet me at 6pm in the woods?")
        for _ in range(3):
            sim.step([])
        got = shadow(sim)
        assert got and all(e.data["read"] == {**READ, "quote": ""} for e in got)


def test_the_engine_resolves_a_bare_clock_time_and_the_prompt_asks_only_the_day_word():
    """Steering 2026-12-11 07:35Z, (b): the reading gives the line's own day word; a clock time with no day word is its
    next occurrence, today while its hour is not over, else tomorrow. A day word, or no time, stands as read."""
    assert resolve_day("not said", "15", 17) == "tomorrow"  # "at 3pm", said at 17:10
    assert resolve_day("not said", "17", 17) == "today"  # its hour is not over ("now" too)
    assert resolve_day("not said", "18", 17) == "today"
    assert resolve_day("not said", "1", 23) == "tomorrow"  # past midnight is the next day
    assert resolve_day("today", "15", 17) == "today"  # a day the line said stands, even a time gone by
    assert resolve_day("another day", "9", 17) == "another day"
    assert resolve_day("not said", "not said", 17) == "not said"
    p = interpret_prompt("Mira Dunne", "Tod Harrow", "come over at 3pm", [], [], "Day 2, 17:10",
                         places("Mira Dunne", "Tod Harrow"), 17)
    assert "Never work the day out from the clock." in p and "today if that hour is still to come" not in p
    assert "is a clear neither" in p and '"visit you"' in p and "is a visit by the listener" in p
    assert "hangs on a condition (if..., unless..., as long as...)" in p and "holds no one to an unsure line" in p
