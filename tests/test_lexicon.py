"""R3 (engine 120): the engine's word lists that hold a reading's slots to the words (asiimov/lexicon.py). Only ever a
veto, so each test asks one thing: does this text carry this value? The clock words are held to interpret's prompt,
which tells the reader the hour each named time is."""
import pytest

from asiimov import interpret, lexicon
from asiimov.contracts import vow_asked, vow_hedged
from asiimov.lexicon import clock_hours, day_carried, home_carried, hours_carried, place_carried, unclip


def test_interpret_prompt_words_carry_their_hours():
    # every named time interpret's prompt gives an hour carries that hour (asiimov/interpret.py's hour field)
    named = {"dawn": 6, "sunrise": 6, "morning": 8, "breakfast": 8, "noon": 12, "midday": 12, "lunch": 12,
             "afternoon": 15, "evening": 18, "dusk": 18, "sundown": 18, "sunset": 18, "supper": 18, "dinner time": 18,
             "night": 20, "tonight": 20, "after dark": 20, "midnight": 0}
    src = open(interpret.__file__).read()
    for word, hour in named.items():
        assert word.split()[0] in src, word
        assert hour in hours_carried(f"I'll come by {word}.", 3), word
    for word in ("now", "right away", "at once"):
        assert hours_carried(f"I'll come {word}.", 14) == {14}, word
    assert clock_hours("6pm") == {18} and clock_hours("6 in the morning") == {6}
    assert 0 in clock_hours("12am") and clock_hours("12pm") == {12}


def test_prompt_mirror_names_every_hour_word():
    # the lexicon's hours for the prompt's words are the prompt's own: the two lists never drift apart
    src = open(interpret.__file__).read()
    i = src.index("dawn or sunrise 6")
    said = src[i:src.index("not said where no time is named", i)]
    for chunk, hour in (("dawn or sunrise 6", 6), ("morning or breakfast 8", 8), ("noon, midday or lunch 12", 12),
                        ("afternoon 15", 15), ("night, tonight or after dark 20", 20)):
        assert chunk in said, chunk
        for word in chunk.rsplit(" ", 1)[0].replace(" or ", ", ").split(", "):
            assert hour in hours_carried(word, 3), word
    for word in ("evening", "dusk", "sundown", "sunset", "supper", "dinner time"):
        assert 18 in hours_carried(word, 3), word


@pytest.mark.parametrize("text,hours", [
    ("at 3", {3, 15}), ("at three", {3, 15}), ("3pm", {15}), ("3 p.m.", {15}), ("15:00", {15}), ("3 o'clock", {3, 15}),
    ("three o'clock", {3, 15}), ("half three", {3, 15}), ("half past seven", {7, 19}), ("quarter to 7", {6, 18}),
    ("quarter past five", {5, 17}), ("around 4ish", {4, 16}), ("4ish", {4, 16}), ("seven-thirty", {7, 19}),
    ("by seven", {7, 19}), ("between 4 and 5", {4, 16}), ("at 18:30", {18}), ("7 tonight", {19}),
    ("at 9 sharp", {9, 21}), ("6 in the morning", {6}), ("7 in the evening", {19}), ("10 at night", {22}),
])
def test_clock_hours(text, hours):
    assert hours <= clock_hours(text)


@pytest.mark.parametrize("text", ["I'll bring you 3 food", "bring 2 coins to 5 people", "at two loaves", "in 3 days",
                                  "give me four bundles", "I owe you six"])
def test_numbers_that_are_no_clock(text):
    assert clock_hours(text) == set()


def test_hours_from_now_and_near_times():
    assert hours_carried("in an hour", 10) == {11, 12}
    assert hours_carried("in a couple of hours", 10) == {12, 13}
    assert hours_carried("in a few hours", 22) == {1, 2}
    assert hours_carried("be there in a few minutes", 9) == {9, 10}
    assert {6, 7, 8} <= hours_carried("early in the morning", 3)
    assert {16, 17} <= hours_carried("late afternoon", 3)
    assert {20, 21, 22} <= hours_carried("late at night", 3)
    assert hours_carried("I'll come by soon", 9) == set()  # soon names no hour (interpret's prompt)
    assert hours_carried("later", 9) == set()
    assert 12 in hours_carried("12 noon", 3)


@pytest.mark.parametrize("day,text,held", [
    ("today", "tonight", True), ("today", "this evening", True), ("today", "later today", True),
    ("today", "later", False), ("tomorrow", "tomorrow at noon", True), ("tomorrow", "tmrw", True),
    ("tomorrow", "2morrow", True), ("tomorrow", "tomorrow's supper", True), ("tomorrow", "the next morning", True),
    ("tomorrow", "the day after tomorrow", False), ("tomorrow", "see you later", False),
    ("day after tomorrow", "the day after tomorrow", True), ("day after tomorrow", "in two days", True),
    ("another day", "next week", True), ("another day", "in three days' time", True),
    ("another day", "in a couple days", True), ("another day", "on market day", True),
    ("another day", "the week after next", True), ("another day", "some other evening", True),
    ("another day", "in the next few days", True), ("another day", "a week from today", True),
    ("another day", "when I next see you", False), ("another day", "later", False),
    ("another day", "one day soon", False), ("a later day", "on Saturday", True), ("not said", "anything", True),
])
def test_day_carried(day, text, held):
    assert day_carried(day, text) is held


@pytest.mark.parametrize("day,text,day_now,held", [
    # Review on #249 (F1): the world's own day names, as the clock and every engine line say them, counted from the
    # day the words were said
    ("tomorrow", "Meet me in the woods on Day 2 at dusk.", 1, True), ("today", "on Day 1", 1, True),
    ("day after tomorrow", "see you day three", 1, True), ("tomorrow", "Day 5 at noon", 4, True),
    ("tomorrow", "on Day 3", 1, False), ("today", "on Day 2", 3, False),  # another day, a day gone
    ("tomorrow", "on Day 2", None, False),  # without the day it was said, a numbered day is only a later day
    ("another day", "see you Day 4 at noon", None, True), ("another day", "day two", 1, True),
    ("a later day", "by day 6", 2, True), ("tomorrow", "tomorrow", 1, True), ("today", "later", 1, False),
])
def test_a_day_named_by_its_number_carries_the_day_it_is(day, text, day_now, held):
    assert day_carried(day, text, day_now) is held


@pytest.mark.parametrize("text,hours", [("see you 6.30pm", {18}), ("18.30 at the plaza", {18}), ("6.30 pm", {18}),
                                        ("I'll be there at 7.15am", {7})])
def test_dotted_clock_times(text, hours):  # Review on #249: a dotted time with no "at" carried no hour
    assert hours <= hours_carried(text, 10)


@pytest.mark.parametrize("key,text,held", [
    ("market", "at the market", True), ("market", "by the stalls", True), ("market", "on market day", False),
    ("market", "at the market day after tomorrow", True), ("plaza", "in the town square", True),
    ("plaza", "at the plaza", True), ("woods", "in the forest", True), ("woods", "in the wood", True),
    ("woods", "the woods", True), ("woods", "wooden bowl", False), ("field", "in the meadow", True),
    ("workshop", "at the smithy", True), ("field", "at the market", False), ("market", "at the mill", False),
])
def test_place_carried(key, text, held):
    assert place_carried(key, text) is held


@pytest.mark.parametrize("whose,text,held", [
    ("speaker", "come to my place", True), ("speaker", "come over to mine", True), ("speaker", "I'll be home", True),
    ("speaker", "come over", False), ("speaker", "come round later", False), ("listener", "I'll come to your house", True),
    ("listener", "I'll come to yours", True), ("listener", "I'll come where you live", True),
    ("listener", "I'll come over", False), ("listener", "I'll bring some food over", False),
    ("listener", "I'll come to Rine's place", True), ("speaker", "come to my place", True),
])
def test_home_carried(whose, text, held, no_engine_155):
    assert home_carried(whose, text, "Rine Oakes" if whose == "listener" else "Player") is held


def test_unclip_contracts_long_forms_both_ways():
    assert unclip("I will try") == "I'll try"
    assert unclip("We shall see") == "We'll see"
    assert unclip("I am coming") == "I'm coming"
    assert unclip("Let us meet") == "let's meet"
    assert unclip("I’ll come") == "I'll come"
    assert unclip("Will you come by?") == "Will you come by?"
    assert unclip("You would") == "You'd"


@pytest.mark.parametrize("says,hedged", [
    ("I will try", True), ("I'll try", True), ("I’ll try", True), ("I will think about it", True),
    ("We shall see", True), ("Let us see how it goes", True), ("I will be there", False),
    ("I'll be there at dusk", False),
])
def test_vow_gate_reads_contractions_both_ways(says, hedged):
    assert vow_hedged(says) is hedged


@pytest.mark.parametrize("line,asked", [
    ("Will you come by later?", True), ("I will come by later", False), ("I'll come by later", False),
    ("Let us meet at the plaza", True), ("Let's meet at the plaza", True), ("Nice to meet you", False),
])
def test_vow_ask_reads_contractions_both_ways(line, asked):
    assert vow_asked(line) is asked


def test_lists_are_english_ascii():
    # model-gate row A18: an English guardrail; its lists are plain text the read freezes by hash
    assert all(ord(c) < 128 for c in open(lexicon.__file__).read())
