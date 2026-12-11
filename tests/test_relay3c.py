"""relay-3c (engine 61; Steering 2026-12-04 21:16Z, plan/relay-3-spec.md "After relay-3b's AI playtest", F): a
soul-free reading of a player's line that passed its read at temperature 0 is asked at 0, and the recorded sampling
says the temperature sent. The read of 2026-12-05 passed contract-1c's `owe`; relay-3's `asks` failed then and kept the
mind's own temperature until words read 9's arm R passed (engine 66, research/relay3/words-registration-9.md), and is
asked at 0 on that arm's prompt. Every other call keeps the mind's temperature."""
import json

import pytest

from asiimov import llm
from asiimov.minds import MindRequest
from asiimov.memory import prompt_hash


def request(kind, prompt="p"):
    return MindRequest(kind, 1, 0, prompt, prompt_hash(prompt), {"gives": ["food", "nothing"]})


@pytest.mark.parametrize("kind", llm.READING_KINDS)
def test_a_reading_is_asked_at_temperature_0(kind):
    mind = llm.LLMMind("http://x", "m", temperature=0.7, structured=False)
    assert mind.body(request(kind))["temperature"] == 0


@pytest.mark.parametrize("kind", ["deliberate", "answer", "decide", "hear", "plan", "reflect", "heard", "pass"])
def test_every_other_call_keeps_the_minds_temperature(kind):
    mind = llm.LLMMind("http://x", "m", temperature=0.7, structured=False)
    assert mind.body(request(kind))["temperature"] == 0.7


def test_the_readings_at_0_are_the_ones_that_passed_their_read():
    """`owe` passed at 0 (words5, words6); `asks` at 0 on words read 9's arm R (words-registration-9.md)."""
    # G2: `vow` at 0 (results/raw/g2-vow/read-1.md). plans-2b: `bring` is asked at 0 as well, but has NOT
    # passed a read yet: its stake part plans_bring is off and outside --sandbox until its read passes at 0.
    # typed-acts: `yesno` and `hands` passed at 0 (results/raw/typed-acts/read-1.md, read-2.md).
    # buy-words: `buy`, the reading of a typed line for a wish to buy food, is asked at 0 too (tests/test_buy_words.py)
    # unasked food (Steering 2026-12-11 06:00Z, 06:04Z): `hearing`, the hearing of a world with `hands`, at 0 with no
    # read: it runs only where `hands` read an ask, so it can only stop food moving (tests/test_unasked_food.py)
    # interpret, step 1 (Steering 2026-12-11 06:22Z): asked at 0 in the shadow, where it moves nothing; its blind read
    # (research/interpret/read-1/registration.md) comes before it books anything (tests/test_interpret.py)
    assert llm.READING_KINDS == ("asks", "owe", "vow", "bring", "yesno", "hands", "buy", "hearing", "interpret")


@pytest.mark.parametrize("kind,t", [("asks", 0), ("owe", 0), ("answer", 0.7)])
def test_the_recorded_sampling_is_the_temperature_sent(monkeypatch, kind, t):
    mind = llm.LLMMind("http://x", "m", temperature=0.7, structured=False)
    sent = []

    def post(path, body):
        sent.append(body)
        return {"choices": [{"message": {"content": json.dumps({"come": "yes"})}, "finish_reason": "stop"}], "model": "m"}

    monkeypatch.setattr(mind, "post", post)
    reply = mind._ask(request(kind))
    assert sent[0]["temperature"] == t and reply.sampling["temperature"] == t


def test_the_reading_prompts_are_the_ones_the_words_reads_passed():
    """asks is candidate R's (words read 9), byte for byte; owe is 60's with the reword read's one sentence."""
    assert llm.asks_prompt("Mimi Sasa", "Isba Isneor", "Send Debalen my way.", "Debalen Isneor") == (
        'Reply with JSON only: {"come":"no|yes"}\n\nMimi Sasa said to Isba Isneor: "Send Debalen my way."'
        "\n\nDoes this line ask for Debalen Isneor to come to Mimi Sasa? A visit request is any wish of Mimi Sasa's that"
        " Debalen Isneor come to Mimi Sasa, find or visit Mimi Sasa, stop by or drop by, be sent Mimi Sasa's way, or come"
        " and see Mimi Sasa, now or later, whether said as an order, a question or a wish, and whether or not Isba Isneor"
        " is asked to pass it on. That is yes. News, feelings, thanks or greetings for Debalen Isneor, with no wish that"
        " Debalen Isneor come, is no. Asking Debalen Isneor for something else, or Mimi Sasa going to"
        " Debalen Isneor, is no.")
    assert llm.owe_prompt("A", "B", "x").startswith('Reply with JSON only: {"owes":"no|yes"}\n\nA said to B: "x"')
    # the reword read (research/relay3/words-registration-6.md) passed owe with one sentence added
    assert llm.owe_prompt("A", "B", "x").endswith(" A question about A's own conduct, such as whether A kept their"
                                                  " word, claims nothing owed: no.")
