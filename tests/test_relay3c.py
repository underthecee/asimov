"""relay-3c (engine 61; Steering 2026-12-04 21:16Z, plan/relay-3-spec.md "After relay-3b's AI playtest", F): a
soul-free reading of a player's line that passed its read at temperature 0 is asked at 0, and the recorded sampling
says the temperature sent. The read of 2026-12-05 passed contract-1c's `owe` and failed relay-3's `asks`, which keeps
the mind's own temperature, as every other call does; the prompts are unchanged."""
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


@pytest.mark.parametrize("kind", ["asks", "answer", "decide", "hear", "plan", "reflect", "heard", "pass"])
def test_every_other_call_keeps_the_minds_temperature(kind):
    mind = llm.LLMMind("http://x", "m", temperature=0.7, structured=False)
    assert mind.body(request(kind))["temperature"] == 0.7


def test_the_readings_at_0_are_the_ones_that_passed_their_read():
    """results/raw/relay-3/words5/run/read.json: `owe` passed at 0; `asks` failed at 0 and at a majority of three."""
    assert llm.READING_KINDS == ("owe",)


@pytest.mark.parametrize("kind,t", [("asks", 0.7), ("owe", 0), ("answer", 0.7)])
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
    """asks is engine 60's, byte for byte; owe is 60's with the reword read's one sentence."""
    assert prompt_hash(llm.asks_prompt("Mimi Sasa", "Isba Isneor", "Send Debalen my way.", "Debalen Isneor")) == \
        prompt_hash('Reply with JSON only: {"come":"no|yes"}\n\nMimi Sasa said to Isba Isneor: "Send Debalen my way."'
                    "\n\nDoes this line ask for Debalen Isneor to come to Mimi Sasa? yes only if Mimi Sasa's words want"
                    " Debalen Isneor to come to, find or visit Mimi Sasa. A message for Debalen Isneor to hear, with no"
                    " such wish in it, is no.")
    assert llm.owe_prompt("A", "B", "x").startswith('Reply with JSON only: {"owes":"no|yes"}\n\nA said to B: "x"')
    # the reword read (research/relay3/words-registration-6.md) passed owe with one sentence added; asks keeps its first
    assert llm.owe_prompt("A", "B", "x").endswith(" A question about A's own conduct, such as whether A kept their"
                                                  " word, claims nothing owed: no.")
