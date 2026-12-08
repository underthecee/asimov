"""deal-words candidate (research/deal-words/registration-1.md): the soul-free reading of a player's typed line for a
deal with terms. Nothing calls it yet and the engine is unchanged; these pin the prompt byte for byte (by hash), the
request at temperature 0 with its closed schema in the engine's field order (L46), and deal_terms' precision rule."""
import hashlib

from asiimov import llm
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest

PIN = "80d08065cc1ed3dcc58559cfe250c4a7ca9e05919bef5d72ee923632883eac15"


def test_the_prompt_is_the_registered_candidate():
    p = llm.deal_prompt("Mimi Sasa", "Lenri Deka", "ill give it back tomorrow")
    assert hashlib.sha256(p.encode()).hexdigest() == PIN
    assert p.startswith(llm.DEAL_HEAD + '\n\nMimi Sasa said to Lenri Deka: "ill give it back tomorrow"\n\n')


def test_its_closed_schema_is_in_the_engines_order_and_it_waits_for_its_read_before_the_engine_asks_at_0():
    """The read asks at 0 with its own mind (temperature=0); `deal` joins READING_KINDS only once it passes."""
    p = llm.deal_prompt("Mimi Sasa", "Lenri Deka", "how about i buy your food for 10 coin?")
    assert "deal" not in llm.READING_KINDS
    b = llm.LLMMind("http://x", "m", temperature=0).body(MindRequest("deal", 1, 0, p, prompt_hash(p), {}))
    assert b["temperature"] == 0 and b["messages"][0]["content"] == p
    s = b["response_format"]["json_schema"]["schema"]
    assert list(s["properties"]) == list(llm.DEAL_FIELDS) == s["required"]
    assert s["properties"]["deal"]["enum"] == list(llm.DEAL_SHAPES)
    assert "10 coin" in s["properties"]["now_gives"]["enum"] and "31 coin" not in s["properties"]["now_gives"]["enum"]


def r(deal, gives="nothing", gets="nothing", later="nothing", due="none"):
    return {"deal": deal, "now_gives": gives, "now_gets": gets, "later_gives": later, "due": due}


def test_each_shape_reads_only_with_the_sides_it_names():
    assert llm.deal_terms(r("buy", "10 coin", "some food")) == {
        "deal": "buy", "gives": ("coin", 10), "gets": ("food", None), "later": (), "due": "none"}
    assert llm.deal_terms(r("sell", "2 food", "8 coin"))["deal"] == "sell"
    assert llm.deal_terms(r("borrow", gets="1 food", later="some coin", due="tomorrow"))["later"] == ("coin", None)
    assert llm.deal_terms(r("promise", later="3 food", due="unsaid"))["deal"] == "promise"


def test_a_reading_whose_sides_disagree_with_its_shape_is_no_deal():
    bad = [r("buy", "2 food", "1 food"), r("buy", "10 coin", "1 food", "1 coin", "today"),
           r("sell", "10 coin", "1 food"), r("borrow", "1 coin", "1 food", "2 coin", "today"),
           r("borrow", gets="1 food", later="2 coin"), r("promise", later="2 coin"),
           r("promise", gets="1 food", later="2 coin", due="today"), r("none"), r("buy", "50 coin", "1 food"),
           r("buy", "10 coins", "1 food"), {"deal": "buy"}, None, "buy"]
    assert all(llm.deal_terms(x) is None for x in bad)
