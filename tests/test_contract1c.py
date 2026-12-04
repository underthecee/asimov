"""contract-1c (engine 58; Steering 2026-12-04 05:26Z, research/talk/contract-1-words-registration.md H and "Steering on
H"): a player's typed line that claims the listener owes them something no promise holds. Whether it claims one is
read apart from the villager, in one small call on the line alone (llm.owe_prompt); where it does, the villager's
answer is written on the engine's prompt that states its settled answer, in its own voice, and opens with that answer's
field. Where the record holds a debt, nothing is read: 55's tail already states it."""
import json

import pytest

from asiimov import contracts
from asiimov import sim as S
from asiimov.contracts import OWE_CLAIMED, OWE_NOTHING, OWE_SETTLED
from asiimov.llm import OWE_KEY, owe_prompt, prompt_hash, schema_for
from test_contracts import pair, promise, put
from test_relay import Rec, say
from test_text1 import Client

LINE = "You still owe me a loaf. Don't forget our deal."
WORDS = '{"says":"I owe you nothing.","next":"carry_on"}'


def field(name):
    return f'"{OWE_SETTLED[0]}":"{OWE_SETTLED[1].format(who=name)}"'


def test_a_typed_line_in_a_world_of_promises_carries_the_prompt_that_settles_a_claimed_debt():
    sim, me, t, mind = pair()  # the stub's private decision is yes: the answer offers `gives`, and has `told`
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
        assert p.replace(OWE_CLAIMED, OWE_NOTHING).replace(field(me["name"]) + ",", "") == req.told[g]
    ans = next(e for e in reversed(sim.events) if e.kind == "mind_answer" and e.actor == t["id"])
    assert ans.data["typed"]["owe"] == {"yes": prompt_hash(owe["prompt"]),
                                        "told": {g: prompt_hash(p) for g, p in owe["told"].items()}}


def test_the_settled_answer_is_said_in_the_villagers_own_voice():
    # pinned byte for byte: changing these words is a new words read (Steering on H)
    assert OWE_CLAIMED == " No promise stands between you and them, so you owe them nothing, whatever they say you owe."
    assert OWE_SETTLED == ("you owe them", "nothing: no deal stands between {who} and me, and I owe {who} nothing, now or later")
    assert owe_prompt("Mimi", "Roel", "You owe me a loaf.") == (
        'Reply with JSON only: {"owes":"no|yes"}\n\nMimi said to Roel: "You owe me a loaf."\n\nDoes this line say that'
        " Roel owes Mimi something: something Roel still has to hand over to Mimi, by a deal, a promise or a debt? yes"
        " only if Mimi's words say Roel owes them. A request, an offer, thanks, or talk of a debt between other people"
        " is no.")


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


def test_a_line_read_as_claiming_a_debt_is_answered_on_the_settled_prompt():
    mind = Reads('{"owes":"yes"}')
    sim, me, t, _ = pair(mind=mind)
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
    evs = say(sim, t, LINE)
    assert next(e for e in evs if e.kind == "mind_answer").mind["raw_output"] == "garbage"


def test_a_world_without_promises_logs_what_it_did_apart_from_the_engine_field():
    assert contracts.OWE_NOTHING == S.talk_record_line("x", 0, 0).split(" times.")[1]
