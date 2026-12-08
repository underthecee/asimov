"""deal-words candidate 2 (research/deal-words/registration-2.md): two soul-free readings of a player's typed line. The
gate, {"deal":"no|yes"} in owe's form, and on its yes the sides (now_gives, now_gets, later_gives, due), from which
the engine derives the shape (deal_terms). Nothing calls them yet and the engine is unchanged; these pin both prompts
by hash, their closed schemas in the engine's field order (L46), and deal_terms' rule."""
import hashlib

import pytest

from asiimov import llm
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest

GATE, SIDES = "558ab2e19e3f2459c1ac89c04566acc06ad4ebe8c3fb2ebd9a27da4a52574001", "f93c2b04ff3d893d00a988131f6a066d016270228c6bef7a624aeede972027b9"
LINE = ("Mimi Sasa", "Lenri Deka", "ill give it back tomorrow")


def test_the_prompts_are_the_registered_candidate():
    g, s = llm.deal_prompt(*LINE), llm.deal_sides_prompt(*LINE)
    assert hashlib.sha256(g.encode()).hexdigest() == GATE and hashlib.sha256(s.encode()).hexdigest() == SIDES
    assert g.startswith(llm.DEAL_HEAD + '\n\nMimi Sasa said to Lenri Deka: "ill give it back tomorrow"\n\n')
    assert s.startswith(llm.SIDES_HEAD + '\n\nMimi Sasa said to Lenri Deka: "ill give it back tomorrow"\n\n')


@pytest.mark.parametrize("kind,fields", [("deal", ["deal"]), ("deal_sides", list(llm.DEAL_FIELDS))])
def test_closed_schemas_in_the_engines_order_asked_at_0_by_the_reads_own_mind(kind, fields):
    """The read asks at 0 with its own mind (temperature=0); neither joins READING_KINDS before it passes."""
    p = (llm.deal_prompt if kind == "deal" else llm.deal_sides_prompt)(*LINE)
    assert kind not in llm.READING_KINDS
    b = llm.LLMMind("http://x", "m", temperature=0).body(MindRequest(kind, 1, 0, p, prompt_hash(p), {}))
    assert b["temperature"] == 0 and b["messages"][0]["content"] == p
    sch = b["response_format"]["json_schema"]["schema"]
    assert list(sch["properties"]) == fields == sch["required"]
    if kind == "deal":
        assert sch["properties"]["deal"]["enum"] == ["no", "yes"]
    else:
        assert "30 coin" in sch["properties"]["now_gives"]["enum"] and "31 coin" not in sch["properties"]["now_gives"]["enum"]


def r(gives="nothing", gets="nothing", later="nothing", due="none"):
    return {"now_gives": gives, "now_gets": gets, "later_gives": later, "due": due}


def test_the_engine_derives_each_shape_from_the_sides():
    assert llm.deal_terms(r("10 coin", "some food")) == {
        "deal": "buy", "gives": ("coin", 10), "gets": ("food", None), "later": (), "due": "none"}
    assert llm.deal_terms(r("2 food", "8 coin"))["deal"] == "sell"
    assert llm.deal_terms(r(gets="1 food", later="some coin", due="tomorrow"))["deal"] == "borrow"
    assert llm.deal_terms(r(later="3 food", due="unsaid"))["deal"] == "promise"


def test_sides_that_fit_no_shape_are_no_deal():
    bad = [r("2 food", "1 food"), r("10 coin", "1 food", "1 coin", "today"), r("1 coin", "1 food", "2 coin", "today"),
           r(gets="1 food", later="2 coin"), r(later="2 coin"), r(gets="1 food"), r(gets="1 food", due="today"),
           r("6 coin", later="nothing", due="tomorrow"), r("8 coin", later="4 food", due="other"), r(),
           r("50 coin", "1 food"), r("10 coins", "1 food"), {"now_gives": "1 coin"}, None, "buy"]
    assert all(llm.deal_terms(x) is None for x in bad)
