"""Offline mechanism checks. Run with pytest -s for rates. No model-quality inference."""
import json
import re
from collections import Counter
from hashlib import sha256
from statistics import mean

import pytest

from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker
from asiimov.llm import LLMMind
from asiimov.mind_thread import ThreadedLLMMind
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY
from test_mind_thread import completion, nonverbal_output, request

# A small repertoire forces some repeats even without self-conditioning. Pairs
# share phrases so distinct-n can move independently of exact duplication.
LINES = (
    "It is going steady, thank you for asking.",
    "It is going steady, though my hands ache.",
    "I have enough for today, thank you for asking.",
    "I have enough for today and some left over.",
    "The field is quiet and the work is slow.",
    "The field is quiet for once.",
    "Work is work and the hours are long.",
    "Some days are better than others.",
    "Let me finish this row first.",
    "My hands could use a rest.",
    "I was hoping you would come by.",
    "There is still a lot to do.",
)
QUESTION = "How is it going?"


def echo_server(path, body):
    """Score candidates using only wire inputs. A raw example earns a copy bonus
    per exposure. The hint cancels that bonus. Penalize repeated words within
    a line and words shared with past speech separately. These are toy scores,
    not an implementation of a provider's token sampler."""
    assert path == "/v1/chat/completions"
    if body["response_format"]["json_schema"]["name"] != "answer":
        return completion(body, nonverbal_output(body))
    messages = body["messages"]
    current = messages[-1]["content"]
    prior = Counter()
    for m in messages:
        if m["role"] == "assistant" and m["content"].startswith("{"):
            line = json.loads(m["content"]).get("says")
            if line:
                prior[line] += 1
    vocab = set(" ".join(prior).lower().split())
    salt = current.partition("[HERE AND NOW]")[2]
    candidates = list(LINES)
    if salt:
        candidates.append("I could use a bite to eat." if re.search(r"Hunger [6-9]\d\d/", salt)
                          else "I have eaten enough for now.")

    def score(line):
        words = line.lower().split()
        base = sha256(f"{body['seed']} {line}".encode()).digest()[0] / 256
        copy = prior[line] * 0.45 if "[VARIETY]" not in current else 0
        frequency = body.get("frequency_penalty", 0) * (len(words) - len(set(words)))
        repetition = (body.get("repetition_penalty", 1) - 1) * len(vocab.intersection(words))
        return base + copy - frequency - repetition

    return completion(body, {"says": max(candidates, key=score), "next": "carry_on"})


def metrics(days):
    """Within-line distinct-n, duplicate fraction, and later lines seen on any earlier day."""
    lines = [line for day in days for line in day]

    def distinct(n):
        grams = []
        for line in lines:
            words = re.findall(r"\w+", line.casefold())
            grams.extend(zip(*(words[i:] for i in range(n))))
        return len(set(grams)) / len(grams)

    earlier = set()
    cross = 0
    for day in days:
        cross += sum(line in earlier for line in day)
        earlier.update(day)
    return (distinct(3), distinct(4), 1 - len(set(lines)) / len(lines), cross / (len(lines) - len(days[0])))


def test_metrics_count_repeats_without_crossing_lines_or_counting_today_as_an_earlier_day():
    first, second = "one two three four", "one two three five"
    assert metrics([[first, first], [first, second]]) == (3 / 8, 2 / 4, 2 / 4, 1 / 2)


def stress(mind):
    mind.post = echo_server
    results = []
    for agent in range(1, 9):
        days = []
        for day in range(3):
            lines = []
            for hour in (7, 9, 11, 13, 15, 17):
                tick = day * TICKS_PER_DAY + hour * 6
                hunger = (tick * 7 + agent * 37) % 900
                prompt = (f"# Villager {agent}\nFarmer\n\n# How you tend to act\nKind\n\n# Now (answer)\n"
                          f'Day {day + 1}, {hour:02d}:00. You are at field. Hunger {hunger}/1000. Ada asks: "{QUESTION}"')
                reply = mind.decide(request("answer", tick, agent, prompt, {"hunger": hunger}))
                lines.append(json.loads(reply.raw_output)["says"])
            days.append(lines)
        results.append(metrics(days))
    return tuple(map(mean, zip(*results)))


PENALTIES = {"frequency_penalty": 0.35, "repetition_penalty": 1.12}
COMBINED = dict(PENALTIES, echo_window=8, situational_salt=True)
MODES = ("raw_assistant", "hybrid_recent_1", "distilled_third_person")


@pytest.mark.parametrize("thread_mode", ["unbounded", "daily_sanitized"])
def test_echo_stress(thread_mode):
    arms = {mode: {"history_mode": mode} for mode in MODES}
    arms.update(hint={"echo_window": 8}, salt={"situational_salt": True},
                frequency={"frequency_penalty": 0.35}, repetition={"repetition_penalty": 1.12})
    arms.update({mode + "+all": dict(COMBINED, history_mode=mode) for mode in MODES})
    scores = {"stateless": stress(LLMMind("", "fake"))}
    for name, options in arms.items():
        scores[name] = stress(ThreadedLLMMind("", "fake", thread_mode=thread_mode, **options))
    print(f"\n{thread_mode:28} distinct-3 distinct-4 repeat cross-day")
    for name, values in scores.items():
        print(f"{name:28}", " ".join(f"{v:.4f}" for v in values))
    assert scores["stateless"] == scores["distilled_third_person"]
    raw = scores["raw_assistant"]
    for name in ("hybrid_recent_1", "distilled_third_person", "hint", "hybrid_recent_1+all"):
        d3, d4, repeat, _ = scores[name]
        assert d3 > raw[0] and d4 > raw[1] and repeat < raw[2]


@pytest.mark.parametrize("mode", MODES)
def test_three_days_with_spoken_replies_and_byte_identical_replay(mode, tmp_path):
    mind = ThreadedLLMMind("", "fake", history_mode=mode, **COMBINED)
    mind.post = echo_server
    sim = Sim(5, 8, mind, workers=4)
    checker = Checker(sim)
    for tick in range(3 * TICKS_PER_DAY):
        acts = []
        agents = sim.state["agents"]
        player = sim.state.get("player", {}).get("agent")
        if player is None:
            if tick == 60:
                acts.append({"kind": "possess", "agent": 0})
        elif tick % 4 == 0 and agents[player]["place"] is not None and not agents[player]["asleep"]:
            here = [a["id"] for a in agents if a["id"] != player and a["place"] == agents[player]["place"]
                    and not a["asleep"]]
            if here:
                acts.append({"kind": "act", "action": "say", "target": here[0], "text": QUESTION})
        assert checker.step(acts) == []
    sim.finish()
    answers = [e.mind["sampling"] for e in sim.events if e.kind == "mind_answer"]
    assert {s["thread"]["day"] for s in answers} == {0, 1, 2}
    assert all(s["thread"]["history_mode"] == mode and PENALTIES.items() <= s.items() for s in answers)
    assert any(s["thread"]["echo_ngram"] for s in answers)
    assert any(e.kind == "reply" and e.data["says"] for e in sim.events)
    original, copied = tmp_path / "original.jsonl", tmp_path / "replay.jsonl"
    write_jsonl(sim.events, original)
    restored = replay(read_jsonl(original))
    assert restored.state_hash() == sim.state_hash()
    write_jsonl(restored.events, copied)
    assert original.read_bytes() == copied.read_bytes()
