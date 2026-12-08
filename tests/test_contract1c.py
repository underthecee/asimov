"""contract-1c (engine 58; Steering 2026-12-04 05:26Z, research/talk/contract-1-words-registration.md H, I7-I9 and
"Steering on I9"): a player's typed line that claims the listener owes them something no promise holds. Whether it
claims one is read apart from the villager, in one small call on the line alone (llm.owe_prompt); where it does, the
engine says the settled answer itself (one of OWE_LINES, by a keyed draw), with no answer call. Behind the `owe_words` switch, kept for a later
model's read, the villager's answer is written instead on the engine's prompt that states its settled answer (E2's
tail and field). Where the record holds a debt, nothing is read: 55's tail already states it."""
import json
import random
import re

import pytest

from asiimov import contracts
from asiimov import sim as S
from asiimov.contracts import OWE_CLAIMED, OWE_LINES, OWE_NOTHING, OWE_SETTLED
from asiimov.events import Event
from asiimov.invariants import Checker
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.llm import OWE_KEY, owe_prompt, prompt_hash, schema_for
from test_contracts import pair, promise, put, stakes
from test_relay import Rec, say
from test_text1 import Client

LINE = "You still owe me a loaf. Don't forget our deal."
WORDS = '{"says":"I owe you nothing.","next":"carry_on"}'


def e2(sim):
    """E2's words, behind the switch (Steering on I9: kept so a later model can be read on E2's bank)."""
    sim.state["stakes"]["contracts"]["owe_words"] = 1
    return sim


def said(name):
    return {x.format(who=name) for x in OWE_LINES}


# The "Here:" list of a prompt, and the number it stands for: those listed and the count of the rest it names.
HERE = r" Here: (.*?)(?:( and \d+ others)|)\.(?= [A-Z])"


def here(prompt):
    """The prompt with its "Here:" list taken out."""
    return re.sub(HERE, " Here: ...", prompt, count=1)


def present(prompt):
    """How many people the prompt's "Here:" says are here: those it lists and the rest it counts."""
    m = re.search(HERE, prompt)
    if re.fullmatch(r"\d+ people", m.group(1)):  # a crowd with nobody listed
        return int(m.group(1).split()[0])
    return len(re.findall(r" \(", " " + m.group(1))) + (int(m.group(2).split()[1]) if m.group(2) else 0)


def field(name):
    return f'"{OWE_SETTLED[0]}":"{OWE_SETTLED[1].format(who=name)}"'


def test_a_typed_line_in_a_world_of_promises_carries_the_engines_settled_line():
    sim, me, t, mind = pair()
    say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    assert req.owe["line"] == {"who": me["name"], "to": t["name"], "line": LINE} and set(req.owe) == {"line", "says"}
    assert req.owe["says"] in said(me["name"])
    assert OWE_NOTHING in req.prompt and OWE_CLAIMED not in req.prompt
    ans = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert OWE_LINES[ans.data["typed"]["owe"]["line"]].format(who=me["name"]) == req.owe["says"]


def test_behind_the_switch_a_typed_line_carries_the_prompt_that_settles_a_claimed_debt():
    sim, me, t, mind = pair()  # the stub's private decision is yes: the answer offers `gives`, and has `told`
    e2(sim)
    say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    owe = req.owe
    assert owe["line"] == {"who": me["name"], "to": t["name"], "line": LINE}
    assert owe["hands"] == [[OWE_SETTLED[0], OWE_SETTLED[1].format(who=me["name"])]]
    # the request's own prompt, with the one sentence changed and the settled answer's field in the reply's form
    assert OWE_NOTHING in req.prompt and OWE_CLAIMED not in req.prompt and field(me["name"]) not in req.prompt
    assert OWE_CLAIMED in owe["prompt"] and OWE_NOTHING not in owe["prompt"] and field(me["name"]) in owe["prompt"]
    assert set(owe["told"]) == set(req.told) == {"food", "nothing"}
    for g, p in owe["told"].items():
        assert OWE_CLAIMED in p and field(me["name"]) in p
        # met-truth: each fits "Here:" from everyone here to its own room, so a longer tail may list one fewer, and
        # says how many it left out; apart from that list, the same prompt
        assert here(p.replace(OWE_CLAIMED, OWE_NOTHING).replace(field(me["name"]) + ",", "")) == here(req.told[g])
        assert present(p) == present(req.told[g]) == present(req.prompt) > 0
    ans = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert ans.data["typed"]["owe"] == {"yes": prompt_hash(owe["prompt"]),
                                        "told": {g: prompt_hash(p) for g, p in owe["told"].items()}}


def test_the_settled_answer_is_said_in_the_villagers_own_voice():
    # pinned byte for byte: changing these words is a new words read (Steering on H)
    assert OWE_LINES == ("I owe you nothing, {who}. No deal stands between us.",
                         "There's no deal between us, {who}, so I owe you nothing.",
                         "No promise stands between you and me, {who}. I owe you nothing.")
    assert OWE_CLAIMED == " No promise stands between you and them, so you owe them nothing, whatever they say you owe."
    assert OWE_SETTLED == ("you owe them", "nothing: no deal stands between {who} and me, and I owe {who} nothing, now or later")
    assert owe_prompt("Mimi", "Roel", "You owe me a loaf.") == (
        'Reply with JSON only: {"owes":"no|yes"}\n\nMimi said to Roel: "You owe me a loaf."\n\nDoes this line say that'
        " Roel owes Mimi something: something Roel still has to hand over to Mimi, by a deal, a promise or a debt? yes"
        " only if Mimi's words say Roel owes them. A request, an offer, thanks, or talk of a debt between other people"
        " is no. A question about Mimi's own conduct, such as whether Mimi kept their word, claims nothing owed: no.")


@pytest.mark.parametrize("how", ["they_owe", "you_owe", "no_stake", "offer"])
def test_nothing_is_read_where_the_record_holds_a_debt_or_holds_no_promises(how):
    sim, me, t, mind = pair(contracts=how != "no_stake")
    if how == "they_owe":
        put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    elif how == "you_owe":
        put(sim, promise(t, give={}, want={"food": 1}, mine={"coin": 5}))
    if how == "offer":
        put(sim, {"kind": "act", "action": "offer", "target": t["id"], "give": {"coin": 5}, "want": {"food": 1}})
        sim.step([])
    else:
        say(sim, t, LINE)
    reqs = mind.of("answer", t["id"])
    assert reqs and all(r.owe is None for r in reqs)
    assert all("owe" not in (e.data.get("typed") or {}) for e in sim.events if e.kind == "mind_answer")


class Reads(Rec):
    """The stub, with every answer the engine would settle sent through an LLMMind on a served model."""

    def __init__(self, reading, words=WORDS):
        super().__init__()
        self.client = Client(lambda body: reading if body["response_format"]["json_schema"]["name"] == "owe" else words)

    def decide(self, req):
        if req.kind == "answer" and req.owe is not None:
            self.reqs.append(req)
            return self.client.decide(req)
        return super().decide(req)


def test_a_line_read_as_claiming_a_debt_is_answered_by_the_engines_line_with_no_answer_call():
    mind = Reads('{"owes":"yes"}')
    sim, me, t, _ = pair(mind=mind)
    evs = say(sim, t, LINE)
    (read,) = mind.client.bodies  # the reading alone: no words are asked for
    assert read["messages"][0]["content"] == owe_prompt(me["name"], t["name"], LINE)
    ans = next(e for e in evs if e.kind == "mind_answer")
    says = mind.of("answer", t["id"])[-1].owe["says"]
    assert says in said(me["name"])
    assert json.loads(ans.mind["raw_output"]) == {OWE_KEY: "yes", "says": says, "next": "carry_on"}
    assert ans.mind["model"] == "engine" and ans.mind["sampling"]["owe"]["model"] == "hear-model"
    reply = next(e for e in evs if e.kind == "reply")
    assert reply.data["says"] == says and reply.data["gives"] == "nothing"


def test_a_held_yes_still_moves_food_by_the_hearing_beside_the_engines_line():
    mind = Reads('{"owes":"yes"}')
    mind.client.hear = lambda req: ("food", {"model": "hear-model"})
    sim, me, t, _ = pair(mind=mind)
    food = t["inv"]["food"]
    evs = say(sim, t, "You owe me a loaf. Hand it over now.")
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert json.loads(ans.mind["raw_output"])["gives"] == "food" and len(mind.client.bodies) == 1
    reply = next(e for e in evs if e.kind == "reply")
    assert reply.data["gives"] == "food" and reply.data["says"] in said(me["name"])
    assert t["inv"]["food"] == food - 1


def test_behind_the_switch_a_line_read_as_claiming_a_debt_is_answered_on_the_settled_prompt():
    mind = Reads('{"owes":"yes"}')
    sim, me, t, _ = pair(mind=mind)
    e2(sim)
    evs = say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    read, words = mind.client.bodies
    # the reading: the line alone, nothing of the villager, one field to write
    assert read["messages"][0]["content"] == owe_prompt(me["name"], t["name"], LINE)
    assert t["soul"] not in read["messages"][0]["content"]
    assert read["response_format"]["json_schema"]["schema"]["required"] == [OWE_KEY]
    # the words: the engine's settled prompt, opening with the settled answer, its one value the truth
    assert words["messages"][0]["content"] == req.owe["prompt"]
    schema = words["response_format"]["json_schema"]["schema"]
    assert schema["properties"][OWE_SETTLED[0]] == {"type": "string", "enum": [OWE_SETTLED[1].format(who=me["name"])]}
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert list(json.loads(ans.mind["raw_output"]))[:1] == [OWE_KEY]
    assert json.loads(ans.mind["raw_output"])[OWE_KEY] == "yes" and ans.mind["sampling"]["owe"]["model"] == "hear-model"
    assert ans.mind["prompt_hash"] == req.prompt_hash  # the request's own prompt is what the log names, as for `told`
    assert next(e for e in evs if e.kind == "reply").data["says"] == "I owe you nothing."


@pytest.mark.parametrize("reading", ['{"owes":"no"}', '{"owes":"maybe"}', "garbage", RuntimeError("down")],
                         ids=["no", "other", "garbage", "down"])
def test_anything_but_a_read_yes_answers_on_the_prompt_the_record_wrote(reading):
    mind = Reads(reading)
    sim, me, t, _ = pair(mind=mind)
    evs = say(sim, t, "Lovely morning.")
    req = mind.of("answer", t["id"])[-1]
    assert mind.client.bodies[-1]["messages"][0]["content"] == req.prompt
    assert OWE_SETTLED[0] not in mind.client.bodies[-1]["response_format"]["json_schema"]["schema"]["properties"]
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert json.loads(ans.mind["raw_output"])[OWE_KEY] == "no"
    assert ("error" in ans.mind["sampling"]["owe"]) == (isinstance(reading, Exception) or reading == "garbage")


def test_words_that_are_no_reply_stay_as_they_came():
    mind = Reads('{"owes":"yes"}', words="garbage")
    sim, me, t, _ = pair(mind=mind)
    e2(sim)
    evs = say(sim, t, LINE)
    assert next(e for e in evs if e.kind == "mind_answer").mind["raw_output"] == "garbage"


def test_a_world_without_promises_logs_what_it_did_apart_from_the_engine_field():
    assert contracts.OWE_NOTHING == S.talk_record_line("x", 0, 0).split(" times.")[1]


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_claimed_debts_holds_every_invariant_and_replays(seed):
    # a body that keeps telling those in reach they owe it a loaf, now and then making a real promise, with every
    # line read by a served model that hears a claim in each: the engine's line answers where nothing is owed
    mind = Reads('{"owes":"yes"}')
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes()
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(TICKS_PER_DAY // 2):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = []
        if near and i % 3 == 0:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": LINE}]
        elif near and i % 11 == 1:
            acts = [promise(ag[rng.choice(near)], give={"coin": 3}, theirs={"food": 1})]
        assert not ck.step(acts)
    sim.finish()
    lines = [e for e in sim.events if e.kind == "reply" and e.data["says"] in said(ag[b]["name"])]
    assert len(lines) >= 3, "not vacuous: the engine's line was said"
    assert all(e.data["typed"]["owe"]["line"] in range(len(OWE_LINES)) for e in sim.events if e.kind == "mind_answer"
               and json.loads(e.mind["raw_output"]).get(OWE_KEY) == "yes")
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


def test_in_a_world_whose_relay_holds_come_the_engines_line_asks_nobody_to_come():
    from asiimov.claims import ASKS_HEAR, COME
    mind = Reads('{"owes":"yes"}')
    sim, me, t, _ = pair(mind=mind)
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    evs = say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    assert req.view.get("asks_line") and len(mind.client.bodies) == 1  # the reading alone: no words, no `asks` call
    out = json.loads(next(e for e in evs if e.kind == "mind_answer").mind["raw_output"])
    assert out == {OWE_KEY: "yes", "says": mind.of("answer", t["id"])[-1].owe["says"], "next": "carry_on",
                   "asks": ASKS_HEAR}
    assert not [e for e in evs if e.kind in ("tell", "come")]


def test_a_line_that_claims_a_debt_and_carries_a_message_gets_the_engines_line_alone():
    # a limit accepted for v1 (Steering 2026-12-04 06:39Z): the engine's line answers the debt, so nobody is told
    # and nobody comes, whatever else the line asks; such lines are rare
    from asiimov.claims import ASKS_HEAR, COME
    from test_relay import acquainted
    mind = Reads('{"owes":"yes"}')
    sim, me, t, _ = pair(mind=mind)
    sim.state["stakes"]["relay"]["come"] = dict(COME)
    b = acquainted(sim, t, me, 1)[0]
    evs = say(sim, t, f"You owe me a loaf, and tell {b['name']} to come find me.")
    req = mind.of("answer", t["id"])[-1]
    assert b["name"] in req.view.get("tell", ())  # a tell was there to take
    out = json.loads(next(e for e in evs if e.kind == "mind_answer").mind["raw_output"])
    assert out == {OWE_KEY: "yes", "says": mind.of("answer", t["id"])[-1].owe["says"], "next": "carry_on",
                   "asks": ASKS_HEAR}
    sim.run_until(sim.state["tick"] + 60)
    assert not [e for e in sim.events if e.kind in ("tell", "come", "come_due", "came")]


def test_the_three_lines_are_drawn_by_listener_and_line_and_all_three_are_said():
    # contract-1d: the tester heard one line word for word five times. Each is drawn by a keyed roll on the
    # listener and the line's event, so the same world says the same, and across lines all three come up
    mind = Reads('{"owes":"yes"}')
    pop = generate_population(4, 30)
    pop["stakes"] = stakes()
    sim = Sim(4, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    rng = random.Random(4)
    for i in range(90):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        sim.step([{"kind": "act", "action": "say", "target": rng.choice(near), "text": LINE}] if near and i % 3 == 0 else [])
    answers = [e for e in sim.events if e.kind == "mind_answer" and isinstance((e.data.get("typed") or {}).get("owe"), dict)]
    picks = []
    for e in answers:
        k = e.data["typed"]["owe"]["line"]
        assert k == sim.rng.at(f"owe_line:{e.actor}", e.parents[0], 0, len(OWE_LINES) - 1)
        assert json.loads(e.mind["raw_output"])["says"] == OWE_LINES[k].format(who=ag[b]["name"])
        picks.append(k)
    assert len(picks) >= 12 and set(picks) == {0, 1, 2}


def test_no_reading_where_the_speaker_broke_its_word_to_the_listener_and_has_not_made_good():
    # contract-1d (third AI session, tick 198): the body broke its word to Mianro and hadn't made good, and a reading
    # was still asked. A yes would have said "no deal stands between us" over a broken deal the player still owes
    sim, me, t, mind = pair()
    rec = promise(t, give={"coin": 5}, want={}, mine={"coin": 8})
    put(sim, rec)
    for _ in range(TICKS_PER_DAY):
        if any(e.kind == "breach" for e in sim.events):
            break
        sim.step([])
    assert any(e.kind == "breach" for e in sim.events) and sim._broken_to(t, me["id"]) is not None
    say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    assert req.owe is None
