"""buy-words (joon 2026-12-10 16:23Z: "if i ask people to buy food, they just give me food for some reason. need that
fixed number one"). Before it a typed line could only ever be given food (text-1: TYPED_MOVE): "hey roel can i buy
food?" was heard as an ask, and a held yes handed 1 food over for nothing (joon's play of 2026-12-10, event 1607: a
typed deal, move asks_food, no coin).

Behind the talk stake's key `buy` (needs typed; off, outside --sandbox): when a typed line lands, the listener's nature also
rolls whether it would sell the speaker 1 food at the stall's price (a `decided` roll on its own keyed stream, before
anything reads the words). Whether the line asks to buy is read apart from the villager, in one small call on the
line alone (llm.buy_prompt, kind `buy`).

The two-step buy (Steering 2026-12-11 00:18Z and 00:38Z; research/buy-words/registration.md "Read 3"): a read yes the
seller would sell is answered by the engine's quote ("I can sell you 1 food for N coin. Do you want it?"), which stands
with the player's body as an ask (sell_to) for ASK_WAIT_TICKS; nothing moves until the player's yes to it (the chip's
agree, or a typed yes read by `answers`), and then the chip's sale moves 1 food for the price. A no, a lapse or a
release moves nothing. On a no roll, or where a limit rules a yes out, nothing moves, and no hearing can turn it into
a gift. A line that names buying and is not read as a buy, or that is said to a villager whose quote stands, is heard
as talk: no held yes gives food for it. Anything else answers as before."""
import json
import random

import pytest

from asiimov import live
from asiimov.events import Event
from asiimov.invariants import Checker, deal_violations
from asiimov.llm import BUY_HEAD, BUY_IS, BUY_READ, READING_KINDS, buy_prompt, buy_reads, prompt_hash, schema_for
from asiimov.minds import MindReply, MindRequest, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import BUY_KEY, BUY_MOVE, TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_base import ASK_WAIT_TICKS
from asiimov.sim_talk import quote_line
from asiimov.sim_typed import quote_prompt
from test_contracts import stakes
from test_relay import Rec, say
from test_relay import pair as relay_pair
from test_text1 import Client

LINE = "hey roel can i buy food?"  # joon's own line
YES = json.dumps(BUY_IS)  # the reading's five facts, each as a buy has it
WORDS = '{"answer":"yes","says":"Aye, six coin and it is yours.","next":"carry_on"}'
PLAIN = '{"says":"Morning.","next":"carry_on"}'


class Reads(Rec):
    """The stub, with every answer that carries a buy reading sent through an LLMMind on a served model: the reading
    is `reading`, a hearing (where one is asked) hears `hears`, and the words are WORDS or PLAIN. A `yesno` reading
    (where `answers` is on) reads `yesno`."""

    def __init__(self, reading=YES, hears=None, yesno="yes"):
        super().__init__()
        self.heard, self.yesno, self.yesnos = [], yesno, []

        def serve(body):
            name = body["response_format"]["json_schema"]["name"]
            if name == "buy":
                return reading
            return WORDS if "answer" in body["response_format"]["json_schema"]["schema"]["properties"] else PLAIN

        self.client = Client(serve)
        if hears is not None:
            def hear(req):
                self.heard.append(req)
                return hears, {"model": "hear-model"}
            self.client.hear = hear

    def decide(self, req):
        if req.kind == "answer" and (req.buy is not None or req.owe is not None):
            self.reqs.append(req)
            return self.client.decide(req)
        if req.kind == "yesno":
            self.yesnos.append(req)
            return MindReply(json.dumps({"answer": self.yesno}), "yesno-model", {"temperature": 0}, "stop")
        return super().decide(req)


def pair(mind=None, sells=True, gives=True, buy=1, contracts=False):
    """The body and a villager of another family at its place, each with 6 food and 40 coin, in a typed world of
    private consent (`buy`: with the key). The villager's nature sells (`sells`) and its private decision gives
    (`gives`), or not."""
    mind = mind or Reads()
    sim, me, t, _ = relay_pair(mind=mind, kin=False)
    sim.state["stakes"]["talk"]["buy"] = buy
    if contracts:
        sim.state["stakes"]["contracts"] = {}
    sim._talk_roll_limit = lambda a, sp, action: 1000 if sells else 0
    t["traits"]["agreeableness"] = 900 if gives else 100  # the stub's private decision
    return sim, me, t, mind


def held(a):
    return a["inv"]["food"], a["inv"]["coin"]


def answer(sim, t, action="agree"):
    """The player answers the seller's quote by the chip (agree or decline). Returns that tick's events."""
    n = len(sim.events)
    sim.step([{"kind": "act", "action": action, "target": t["id"]}])
    return sim.events[n:]


def buy(sim, t, line=LINE):
    """The line, its answer (the quote), and the player's yes to the quote: the events of the three ticks."""
    evs = say(sim, t, line)
    return evs + answer(sim, t)


def quotes(sim, me):
    return [q for q in sim.state.get("player", {}).get("asks", []) if q["action"] == "sell_to"]


def test_a_typed_buy_is_quoted_and_moves_coin_for_food_only_on_the_players_yes():
    sim, me, t, mind = pair()
    price, mine, theirs = sim._price(), held(me), held(t)
    evs = say(sim, t, LINE)
    assert held(me) == mine and held(t) == theirs and not [e for e in evs if e.kind == "deal"]  # the quote moves nothing
    reply = next(e for e in evs if e.kind == "reply")
    assert reply.data["answer"] == "yes" and reply.data["gives"] == "nothing"
    assert reply.data["says"] == f"I can sell you 1 food for {price} coin. Do you want it?" == quote_line(price)
    (ask,) = [e for e in evs if e.kind == "ask"]
    assert ask.actor == t["id"] and ask.data == {"action": "sell_to", "to": me["id"], "price": price}
    (q,) = quotes(sim, me)
    assert q["event"] == ask.id and q["until"] == ask.tick + ASK_WAIT_TICKS
    evs = answer(sim, t)
    assert held(me) == (mine[0] + 1, mine[1] - price) and held(t) == (theirs[0] - 1, theirs[1] + price)
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert deal.data == {"move": BUY_MOVE, "from": t["id"], "to": me["id"], "food": 1, "coin": price, "typed": 1,
                         "ok": True}
    yes = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "agree")
    assert ask.id in deal.parents and deal.parents[-1] == yes.id and not quotes(sim, me)
    assert not deal_violations(sim.events)


def test_the_sale_is_decided_by_the_listeners_nature_before_anything_reads_the_words():
    sim, me, t, mind = pair()
    evs = say(sim, t, LINE)
    said = next(e for e in evs if e.kind == "said")
    dec = next(e for e in evs if e.kind == "decided" and e.data["move"] == BUY_MOVE)
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert dec.origin == "chance" and dec.actor == t["id"] and dec.parents == [said.id] and dec.id < ans.id
    assert dec.data["with"] == me["id"] and dec.data["price"] == sim._price() and dec.data["typed"] == 1
    assert dec.data["stream"] == f"buy:{t['id']}:{me['id']}" and dec.data["answer"] == "yes"
    assert ans.data["deal"] == {"move": BUY_MOVE, "price": sim._price(), "decided": dec.id,
                                "quote": quote_line(sim._price())} and ans.data["offered"] == ["yes"]
    ask = next(e for e in evs if e.kind == "ask")
    evs = answer(sim, t)
    deal = next(e for e in evs if e.kind == "deal")
    yes = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "agree")
    assert ask.parents == [ans.id] and deal.parents == [said.id, ask.id, dec.id, yes.id]


def test_the_reading_is_the_line_alone_and_its_yes_is_the_engines_quote_with_no_words_asked():
    sim, me, t, mind = pair(mind=Reads(hears="food"))
    price = sim._price()
    evs = say(sim, t, LINE)
    req = mind.of("answer", t["id"])[-1]
    assert req.buy["line"] == {"who": me["name"], "to": t["name"], "line": LINE} and req.buy["answers"] == ["yes"]
    assert req.buy["says"] == quote_line(price)
    (read,) = mind.client.bodies  # the reading alone: the quote is the engine's line
    assert read["messages"][0]["content"] == buy_prompt(me["name"], t["name"], LINE)
    assert t["soul"] not in read["messages"][0]["content"] and read["temperature"] == 0
    assert read["response_format"]["json_schema"]["schema"]["required"] == [k for k, _ in BUY_READ]
    assert not mind.heard, "a line read as a buy is never heard as an ask for a gift"
    ans = next(e for e in evs if e.kind == "mind_answer")
    out = json.loads(ans.mind["raw_output"])
    assert list(out)[0] == BUY_KEY and out["says"] == quote_line(price) and ans.mind["model"] == "engine"
    assert ans.mind["sampling"]["buy"]["model"] == "hear-model" and ans.mind["sampling"]["buy"]["read"] == BUY_IS
    assert ans.data["typed"]["buy"]["quote"] == quote_line(price) and ans.data["typed"]["withheld"] == "talk"


def test_a_buy_the_villager_wont_sell_moves_nothing_and_is_never_a_gift():
    # its private decision would give, and a hearing would hear an ask: the line was read as a buy, so neither counts
    sim, me, t, mind = pair(mind=Reads(hears="food"), sells=False, gives=True)
    mine, theirs = held(me), held(t)
    evs = say(sim, t, LINE)
    assert held(me) == mine and held(t) == theirs and not [e for e in evs if e.kind == "deal"]
    assert next(e for e in evs if e.kind == "reply").data["answer"] == "no" and not mind.heard
    assert "Your answer is no." in mind.client.bodies[-1]["messages"][0]["content"]


@pytest.mark.parametrize("reading", [json.dumps({**BUY_IS, k: v[1 if v[0] == BUY_IS[k] else 0]}) for k, v in BUY_READ]
                         + ['{"buys":"yes"}', "garbage", RuntimeError("down")],
                         ids=[k for k, _ in BUY_READ] + ["other", "garbage", "down"])
def test_anything_but_a_read_yes_answers_as_before(reading):
    sim, me, t, mind = pair(mind=Reads(reading, hears="food"))
    mine, theirs = held(me), held(t)
    evs = say(sim, t, "Could you spare me a loaf?")
    assert held(me) == (mine[0] + 1, mine[1]) and held(t) == (theirs[0] - 1, theirs[1])  # text-1's gift, as heard
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert deal.data["move"] == "asks_food" and "coin" not in deal.data and len(mind.heard) == 1
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert json.loads(ans.mind["raw_output"])[BUY_KEY] == "no" and "deal" not in ans.data
    assert ("error" in ans.mind["sampling"]["buy"]) == (isinstance(reading, Exception) or reading == "garbage")
    assert not deal_violations(sim.events)


def test_a_buyer_short_of_the_price_is_told_so_and_nothing_is_refused():
    sim, me, t, mind = pair(mind=Reads(hears="food"))
    me["inv"]["coin"] = sim._price() - 1
    mine, theirs = held(me), held(t)
    evs = say(sim, t, LINE)
    assert held(me) == mine and held(t) == theirs and not [e for e in evs if e.kind == "deal"]
    assert not [e for e in evs if e.kind == "decided" and e.data["move"] == BUY_MOVE]
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert ans.data["deal"] == {"move": BUY_MOVE, "price": sim._price(), "withheld": "coin"} and ans.data["offered"] == ["no"]
    assert f"they don't have {sim._price()} coin" in mind.client.bodies[-1]["messages"][0]["content"]
    assert sim._talk_record(t, me["id"])["no"] == 0


def test_a_line_that_names_less_coin_than_the_price_is_never_charged_more():
    sim, me, t, mind = pair()
    price, mine, theirs = sim._price(), held(me), held(t)
    assert price > 1
    evs = say(sim, t, f"I'll give you {price - 1} coin for a loaf.")
    assert held(me) == mine and held(t) == theirs and not [e for e in evs if e.kind == "deal"]
    ans = next(e for e in evs if e.kind == "mind_answer")
    assert ans.data["deal"]["withheld"] == "price"
    assert f"1 food costs {price} coin, and they offer less" in mind.client.bodies[-1]["messages"][0]["content"]
    assert sim._talk_record(t, me["id"])["no"] == 0
    evs = buy(sim, t, f"All right, {price} coin for a loaf.")  # the price, named: the quote, and the sale on a yes
    assert held(me) == (mine[0] + 1, mine[1] - price)


def test_a_second_buy_the_same_day_is_refused_by_the_days_limit_as_a_chips_is():
    sim, me, t, mind = pair()
    buy(sim, t)
    mine = held(me)
    evs = say(sim, t, "can i buy one more food?")
    assert held(me) == mine and not [e for e in evs if e.kind == "deal"]
    assert next(e for e in evs if e.kind == "mind_answer").data["deal"]["withheld"] == "said_yes"


def test_a_line_that_claims_no_debt_is_read_for_a_buy_next():
    # a world of promises reads every typed line for a claimed debt first (contract-1c); on its no, the buy is read
    mind = Reads()
    mind.client.serve = lambda body, serve=mind.client.serve: (
        '{"owes":"no"}' if body["response_format"]["json_schema"]["name"] == "owe" else serve(body))
    sim, me, t, _ = pair(mind=mind, contracts=True)
    price, mine = sim._price(), held(me)
    evs = buy(sim, t)
    assert [b["response_format"]["json_schema"]["name"] for b in mind.client.bodies] == ["owe", "buy"]
    assert held(me) == (mine[0] + 1, mine[1] - price)
    out = json.loads(next(e for e in evs if e.kind == "mind_answer").mind["raw_output"])
    assert out["owes"] == "no" and out[BUY_KEY] == "yes"


def test_a_mind_that_cant_read_gives_and_sells_nothing_on_a_typed_line():
    sim, me, t, mind = pair(mind=Rec())
    mine = held(me)
    evs = say(sim, t, LINE)
    assert mind.of("answer", t["id"])[-1].buy is not None  # the request carries the sale; the stub reads nothing
    assert held(me) == mine and not [e for e in evs if e.kind == "deal"]


def test_a_world_without_the_key_holds_no_sale_and_a_chip_holds_none_either():
    sim, me, t, mind = pair(buy=0)
    evs = say(sim, t, LINE)
    assert mind.of("answer", t["id"])[-1].buy is None
    assert not [e for e in evs if e.kind == "decided" and e.data["move"] == BUY_MOVE]
    assert all("buy" not in (e.data.get("typed") or {}) for e in evs if e.kind == "mind_answer")
    sim, me, t, mind = pair()
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": "A loaf?", "move": "asks_food"}])
    sim.step([])
    assert all(r.buy is None for r in mind.of("answer", t["id"]))  # a chip's line is its chip's move alone
    assert not [e for e in sim.events if e.kind == "decided" and e.data["move"] == BUY_MOVE]


def test_the_key_needs_typed_and_is_0_or_1():
    for talk in ({"buy": 1}, {"typed": 1, "buy": 2}, {"typed": 1, "buy": True}):
        pop = generate_population(3, 8)
        pop["stakes"] = {"talk": talk}
        with pytest.raises(ValueError, match="answers, hands and buy are 0 or 1, and each needs typed"):
            Sim(3, 8, StubMind(), genesis=pop)
    assert live.talk_params("private", True, buy=True) == {"consent": "private", "typed": 1, "hungry_at": 550, "buy": 1}
    assert live.talk_params("private", True) == {"consent": "private", "typed": 1, "hungry_at": 550}


def test_the_reading_is_asked_at_temperature_0_as_five_facts_and_only_all_five_make_a_buy():
    assert "buy" in READING_KINDS
    assert schema_for(MindRequest("buy", 0, 0, "", "", {})) == {
        "type": "object", "properties": {"line": {"type": "string", "enum": ["asks or offers", "only talks"]},
                                         "what": {"type": "string", "enum": ["food", "something else", "nothing"]},
                                         "to": {"type": "string", "enum": ["speaker", "listener", "nobody"]},
                                         "pays": {"type": "string", "enum": ["nothing", "coin", "later or other"]},
                                         "coin_from": {"type": "string", "enum": ["speaker", "listener", "nobody"]}},
        "required": ["line", "what", "to", "pays", "coin_from"], "additionalProperties": False}
    p = buy_prompt("Kaluan", "Roel", LINE)
    assert p.startswith(BUY_HEAD) and f'Kaluan (the speaker) said to Roel (the listener): "{LINE}"' in p
    assert buy_reads(BUY_IS) and not buy_reads({**BUY_IS, "pays": "nothing"}) and not buy_reads({"buys": "yes"})
    assert not buy_reads({**BUY_IS, "coin_from": "listener"})  # the player selling: the villager would pay
    assert not buy_reads(None) and not buy_reads([]) and not buy_reads({k: v for k, v in BUY_IS.items() if k != "to"})
    # the wording the blind read asked (research/buy-words/registration.md in the project files), pinned so that no
    # later edit rewords what was read
    assert prompt_hash(buy_prompt("Kaluan Vota", "Roel Deka", "can i buy food?")) == "8f76e8ae8376f7da"  # read 2's


def test_the_checker_catches_a_gift_on_a_line_read_as_a_buy_and_a_sale_on_one_that_wasnt():
    sim, me, t, mind = pair()
    buy(sim, t)
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    deal = next(e for e in evs if e.kind == "deal")
    ans = evs[evs[deal.parents[1]].parents[0]]
    ans.mind["raw_output"] = json.dumps({**json.loads(ans.mind["raw_output"]), BUY_KEY: "no"})
    assert any("sale on a line not read as a buy" in v for v in deal_violations(evs))
    assert any("a quote that isn't the seller's yes" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    deal = next(e for e in evs if e.kind == "deal")
    deal.parents = deal.parents[:-1]  # no yes of the player's to the quote
    assert any("without the buyer's yes to the seller's quote" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    next(e for e in evs if e.kind == "ask").data["price"] += 1
    assert any("a quote that isn't the seller's yes" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    deal = next(e for e in evs if e.kind == "deal")
    deal.data = {k: v for k, v in deal.data.items() if k != "coin"} | {"move": "asks_food"}
    deal.parents = [deal.parents[0], evs[deal.parents[1]].parents[0], deal.parents[2]]  # on the answer, as a gift is
    assert any("gift on a line read as a buy" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    next(e for e in evs if e.kind == "deal").data["coin"] += 1
    assert any("isn't the sale its answer's request held" in v for v in deal_violations(evs))


@pytest.mark.parametrize("seed", [1, 2])
def test_a_played_world_of_typed_buys_holds_every_invariant_and_replays(seed):
    # a body that keeps asking those in reach to sell it food, every line read as a buy by a served model
    mind = Reads()
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes()
    pop["stakes"]["talk"]["buy"] = 1
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(TICKS_PER_DAY // 2):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts, qs = [], quotes(sim, ag[b])
        if qs and i % 2:  # every other tick a standing quote is taken, or turned down by turns
            acts = [{"kind": "act", "action": ("agree", "decline")[i % 4 == 3], "target": qs[0]["asker"]}]
        elif near and i % 3 == 0:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": LINE}]
        assert not ck.step(acts)
    sim.finish()
    sales = [e for e in sim.events if e.kind == "deal" and e.data["move"] == BUY_MOVE and e.data["ok"]]
    assert sales and all(e.data["typed"] == 1 and e.data["coin"] > 0 for e in sales), "not vacuous: food was sold"
    assert not [e for e in sim.events if e.kind == "deal" and e.data["move"] == "asks_food"]
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


def test_the_price_guard_reads_digits_and_the_words_one_to_ten():
    from asiimov.sim_talk import coin_named
    assert coin_named("3 coin for a loaf?") == [3] and coin_named("two coins, take it") == [2]
    assert coin_named("I'll give you a coin for an egg") == [1] and coin_named("5coins and not one more") == [5]
    assert coin_named("Ten coin or 12 coins?") == [10, 12] and coin_named("TWO COIN") == [2]
    assert coin_named("can i buy food?") == [] and coin_named("eleven coin, a few coins, some coin") == []
    assert coin_named("two loaves for my coin") == []  # a number of something else names no sum


def test_a_sum_named_in_words_under_the_price_is_never_charged_more():
    sim, me, t, mind = pair()
    price, mine = sim._price(), held(me)
    assert price > 2
    evs = say(sim, t, "two coin for a loaf?")
    assert held(me) == mine and next(e for e in evs if e.kind == "mind_answer").data["deal"]["withheld"] == "price"


# ---------------------------------------------------------------- buy x hands (Steering 2026-12-10 16:37Z)
class Hands(Reads):
    """Reads, in a world where `hands` is on too, with a `hands` reading that takes the line for a gift of `n` of
    `what` made as it is said: the one way a line read as a buy could pay twice."""

    def __init__(self, n, what="coin", **k):
        super().__init__(**k)
        self.gift = json.dumps({"act": "gives now", "owed": "no", "hands": what, "count": str(n)})

    def decide(self, req):
        if req.kind == "hands":
            return MindReply(self.gift, "hands-model", {"temperature": 0}, "stop")
        return super().decide(req)


def both(mind, **k):
    sim, me, t, mind = pair(mind=mind, **k)
    sim.state["stakes"]["talk"]["hands"] = 1
    return sim, me, t, mind


@pytest.mark.parametrize("over", [-1, 0, 2], ids=["part", "the price", "more"])
def test_coin_the_line_already_handed_over_counts_toward_the_price(over):
    # "can I buy bread? here's 3 coin": the line's own gift is payment, the sale takes the rest, the extra stays a gift
    sim, me, t, mind = both(Hands(0))
    price = sim._price()
    n = price + over
    mind.gift = json.dumps({"act": "gives now", "owed": "no", "hands": "coin", "count": str(n)})
    mine, theirs = held(me), held(t)
    evs = buy(sim, t, f"can I buy bread? here's {max(n, price)} coin")
    paid = min(n, price)
    assert next(e for e in evs if e.kind == "reply" and e.actor == t["id"]).data["says"] == quote_line(price, paid)
    (gift,) = [e for e in evs if e.kind == "receipt" and e.data.get("action") == "give_coin"]
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert gift.data["ok"] and gift.data["coin"] == n
    assert deal.data == {"move": BUY_MOVE, "from": t["id"], "to": me["id"], "food": 1, "coin": price - paid,
                         "paid": paid, "typed": 1, "ok": True} and gift.id in deal.parents
    # the notes name the whole price (Steering 17:23Z): no mind later reads a cheaper loaf
    said = f"for {price} coin, {paid} of them the coin handed over just before"
    assert me["recent"][-1].endswith(f"bought 1 food from {t['name']} {said}")
    assert any(x.endswith(f"sold 1 food to {me['name']} {said}") for x in t["recent"])
    claim = next(c for c in t["claims"] if c["k"] == "bought_yes")
    assert claim["x"] == str(price)
    spent = max(n, price)  # never more than the price for what it bought; what is past the price was the gift
    assert held(me) == (mine[0] + 1, mine[1] - spent) and held(t) == (theirs[0] - 1, theirs[1] + spent)
    assert not deal_violations(sim.events)


def test_a_played_world_of_lines_read_as_a_gift_and_a_buy_holds_every_invariant_and_replays():
    # every line is taken for a gift of 2 coin by `hands` and for a buy by `buy`: the worst a pair of readings can do
    mind = Hands(2)
    pop = generate_population(1, 30)
    pop["stakes"] = stakes()
    pop["stakes"]["talk"].update(buy=1, hands=1)
    sim = Sim(1, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(1)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(TICKS_PER_DAY // 2):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts, qs = [], quotes(sim, ag[b])
        if qs and i % 2:  # every other tick a standing quote is taken, or turned down by turns
            acts = [{"kind": "act", "action": ("agree", "decline")[i % 4 == 3], "target": qs[0]["asker"]}]
        elif near and i % 3 == 0:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": LINE}]
        assert not ck.step(acts)
    sim.finish()
    sales = [e for e in sim.events if e.kind == "deal" and e.data["move"] == BUY_MOVE and e.data["ok"]]
    assert sales and all(e.data["paid"] == 2 and e.data["coin"] == sim.events[e.parents[2]].data["price"] - 2
                         for e in sales), "not vacuous: food was sold, each sale less the line's own 2 coin"
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()


def test_a_buyer_whose_gift_left_it_just_the_rest_still_buys():
    sim, me, t, mind = both(Hands(0))
    price = sim._price()
    mind.gift = json.dumps({"act": "gives now", "owed": "no", "hands": "coin", "count": str(price - 1)})
    me["inv"]["coin"] = price  # after the gift it holds 1 coin: the rest of the price, and less than the price
    evs = buy(sim, t, f"can I buy bread? here's {price} coin")
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert deal.data["ok"] and deal.data["coin"] == 1 and deal.data["paid"] == price - 1 and me["inv"]["coin"] == 0


def test_food_the_line_handed_over_nets_nothing():
    sim, me, t, mind = both(Hands(1, "food"))
    price, mine = sim._price(), held(me)
    evs = buy(sim, t)
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert deal.data["coin"] == price and "paid" not in deal.data and held(me) == (mine[0], mine[1] - price)
    assert not deal_violations(sim.events)


def gives(evs, a):
    return [e for e in evs if e.kind == "receipt" and e.actor == a["id"] and e.data["action"] == "give_coin"]


def test_a_line_read_as_a_buy_that_buys_nothing_gets_its_own_gift_handed_back():
    # Steering 2026-12-10 17:23Z: "can I buy bread? here's 3 coin" answered no must not leave the player 3 coin poorer
    for case, kw, line in (("refused", {"sells": False}, LINE),  # the seller's roll says no
                           ("withheld", {}, "can I buy bread? here's 2 coin")):  # under the price: the guard's no
        sim, me, t, mind = both(Hands(2), **kw)
        assert sim._price() > 2
        mine, theirs = held(me), held(t)
        evs = say(sim, t, line)
        (gift,), (back,) = gives(evs, me), gives(evs, t)
        ans = next(e for e in evs if e.kind == "mind_answer" and e.actor == t["id"])
        assert back.data == {"action": "give_coin", "ok": True, "why": "gave", "to": me["id"], "coin": 2}, case
        assert back.parents[:2] == [ans.id, gift.id] and not [e for e in evs if e.kind == "deal"]
        assert held(me) == mine and held(t) == theirs, case
        assert not deal_violations(sim.events)
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    del evs[next(e for e in evs if e.kind == "receipt" and e.actor == t["id"] and e.data["action"] == "give_coin").id:]
    assert any("its gift was not handed back" in v for v in deal_violations(evs))


def test_a_seller_hands_back_what_it_still_holds_and_a_failed_deal_hands_back_too():
    sim, me, t, mind = both(Hands(2), sells=False)
    t["inv"]["coin"] = 0  # the gift's 2 coin is all it will hold; one is gone by the answer
    sim.step([{"kind": "act", "action": "say", "target": t["id"], "text": LINE}])
    t["inv"]["coin"] -= 1
    n = len(sim.events)
    sim.step([])
    (back,) = gives(sim.events[n:], t)
    assert back.data["ok"] and back.data["coin"] == 1 and t["inv"]["coin"] == 0
    sim, me, t, mind = both(Hands(2))  # a yes whose deal fails live: the buyer's coin is gone by then
    say(sim, t, LINE)
    orig = sim._settle_talk

    def broke(*a, **k):
        me["inv"]["coin"] = 0
        return orig(*a, **k)
    sim._settle_talk = broke
    n = len(sim.events)
    sim.step([{"kind": "act", "action": "agree", "target": t["id"]}])
    (deal,) = [e for e in sim.events[n:] if e.kind == "deal"]
    (back,) = gives(sim.events[n:], t)
    assert not deal.data["ok"] and deal.data["why"] == "no coin" and back.parents[0] == deal.id
    assert back.data["ok"] and back.data["coin"] == 2 and me["inv"]["coin"] == 2
    assert not deal_violations(sim.events)


def test_the_checker_catches_a_sale_that_charged_the_whole_price_after_the_lines_gift():
    sim, me, t, mind = both(Hands(2))
    buy(sim, t)
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    deal = next(e for e in evs if e.kind == "deal")
    deal.data = {k: v for k, v in deal.data.items() if k != "paid"} | {"coin": deal.data["coin"] + 2}
    assert any("isn't the sale its answer's request held" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    ans = evs[evs[next(e for e in evs if e.kind == "deal").parents[1]].parents[0]]
    for k in ("paid", "gift"):  # nor may the answer's request leave the gift out
        del ans.data["deal"][k], ans.data["typed"]["buy"][k]
    assert any("isn't the sale its answer's request held" in v for v in deal_violations(evs))


# ---------------------------------------------------------------- the two-step buy (Steering 2026-12-11 00:18Z)
NOT_A_BUY = json.dumps({**BUY_IS, "coin_from": "listener"})  # a reading that finds no buy


def test_a_line_that_names_buying_and_isnt_read_as_one_is_heard_as_talk_never_a_free_gift():
    # joon's bug: a missed buy fell back to text-1's held yes and handed the food over for nothing
    for line in (LINE, "how much for bread?", "I'll pay you back, can I have a loaf", "2c for an egg?"):
        sim, me, t, mind = pair(mind=Reads(NOT_A_BUY, hears="food"), gives=True)
        mine, theirs = held(me), held(t)
        evs = say(sim, t, line)
        assert held(me) == mine and held(t) == theirs and not [e for e in evs if e.kind == "deal"], line
        assert not mind.heard and not [e for e in evs if e.kind == "decided" and e.data["move"] == "asks_food"], line
        ans = next(e for e in evs if e.kind == "mind_answer")
        assert ans.data["typed"]["withheld"] == "talk" and "food" not in ans.data.get("offered", []), line
    sim, me, t, mind = pair(mind=Reads(NOT_A_BUY, hears="food"), gives=True)  # no buying words: text-1 as before
    mine = held(me)
    say(sim, t, "Could you spare me a loaf?")
    assert held(me) == (mine[0] + 1, mine[1]) and len(mind.heard) == 1


def test_a_line_to_a_standing_quote_is_its_answer_alone():
    # neither read for a buy (no second quote), nor heard as an ask, nor read by `hands` for a gift
    sim, me, t, mind = both(Hands(3), gives=True)
    mind.gift = json.dumps({"act": "gives now", "owed": "no", "hands": "coin", "count": "3"})
    say(sim, t, "can i buy food?")
    (q,) = quotes(sim, me)
    mine, n, reads = held(me), len(sim.events), len(mind.client.bodies)
    evs = say(sim, t, "hmm, let me think about it")
    assert held(me) == mine and len(mind.client.bodies) == reads and not mind.heard
    assert not [e for e in evs if e.kind in ("mind_hands", "deal", "ask") or (e.kind == "decided")]
    assert quotes(sim, me) == [q]


@pytest.mark.parametrize("how", ["decline", "lapse", "release"])
def test_a_quote_turned_down_lapsed_or_left_moves_nothing_and_hands_the_lines_gift_back(how):
    sim, me, t, mind = both(Hands(2))
    mine, theirs = held(me), held(t)
    evs = say(sim, t, LINE)  # the stand-in `hands` reading hands over 2 coin on it
    assert held(me) == (mine[0], mine[1] - 2) and quotes(sim, me)
    n = len(sim.events)
    if how == "decline":
        answer(sim, t, "decline")
    elif how == "lapse":
        for _ in range(ASK_WAIT_TICKS + 1):
            sim.step([])
    else:
        sim.step([{"kind": "release"}])
    end = next(e for e in sim.events[n:] if e.kind == "receipt" and e.actor == t["id"] and e.data["action"] == "sell_to")
    assert not end.data["ok"] and end.data["why"] == ("declined" if how == "decline" else "not taken")
    (back,) = gives(sim.events[n:], t)
    assert back.parents[0] == end.id and back.data["coin"] == 2
    if how != "lapse":  # (over the hour of a lapse the two may earn or eat)
        assert held(me) == mine and held(t) == theirs
    assert not [e for e in sim.events if e.kind == "deal"] and not quotes(sim, me) and not deal_violations(sim.events)


def test_a_yes_to_the_quote_after_the_two_parted_is_no_sale_and_ends_the_quote_apart():
    """mind thread 2026-12-11 20:23Z (a check-1 world, seed 3): the body walked off after the quote, and its yes was
    filed "not together" (nothing was said) but still settled as a sale: a failed `deal` citing a failed yes, which
    the two-step rule flags. A yes never said is no sale: the quote ends "not together", as an ask's does when the two
    have parted, and the line's gift is handed back where it can be (apart, it can't)."""
    sim, me, t, mind = both(Hands(2))
    mine, theirs = held(me), held(t)
    say(sim, t, LINE)  # the stand-in `hands` reading hands over 2 coin on it
    assert quotes(sim, me) and held(me) == (mine[0], mine[1] - 2)
    me["place"] = "woods" if t["place"] != "woods" else "field"  # the body has walked off
    evs = answer(sim, t)
    yes = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "agree")
    end = next(e for e in evs if e.kind == "receipt" and e.actor == t["id"] and e.data["action"] == "sell_to")
    assert (yes.data["ok"], yes.data["why"]) == (False, "not together")
    assert (end.data["ok"], end.data["why"]) == (False, "not together") and end.parents[-1] == yes.id
    (back,) = gives(evs, t)
    assert back.parents[0] == end.id and (back.data["ok"], back.data["why"]) == (False, "target not here")
    assert held(me) == (mine[0], mine[1] - 2) and held(t) == (theirs[0], theirs[1] + 2)  # nothing moved at the yes
    assert not [e for e in sim.events if e.kind == "deal"] and not quotes(sim, me)
    assert not deal_violations(sim.events)
    # the checker: an end "not together" after a yes that was said, and one apart with no yes apart behind it
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    evs[yes.id].data = {**evs[yes.id].data, "ok": True, "why": "said yes"}
    assert any("said yes to ended with no sale" in v for v in deal_violations(evs))
    evs = [Event(**json.loads(e.to_json())) for e in sim.events]
    evs[end.id].parents = evs[end.id].parents[:-1]
    assert any("that no yes apart answered" in v for v in deal_violations(evs))


def test_a_typed_yes_to_the_quote_is_read_by_answers_and_moves_the_price_once():
    sim, me, t, mind = pair(mind=Hands(0))  # a `hands` reading that reads the buy line as no plain talk (it fails)
    sim.state["stakes"]["talk"].update(answers=1, hands=1)
    price, mine, theirs = sim._price(), held(me), held(t)
    say(sim, t, LINE)
    evs = say(sim, t, f"yes, here's {price} coin")
    (req,) = mind.yesnos
    assert req.prompt == quote_prompt(me["name"], t["name"], quote_line(price), f"yes, here's {price} coin")
    assert not [e for e in evs if e.kind == "mind_hands"]  # a line to a standing quote is its answer, nothing else
    assert held(me) == (mine[0] + 1, mine[1] - price) and held(t) == (theirs[0] - 1, theirs[1] + price)
    deal = next(e for e in evs if e.kind == "deal")
    yes = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "agree")
    assert sim.events[yes.parents[0]].kind == "mind_yesno" and deal.parents[-1] == yes.id
    assert not deal_violations(sim.events)


def test_a_typed_yes_that_names_less_than_is_due_takes_nothing_and_the_quote_stands():
    sim, me, t, mind = pair()
    sim.state["stakes"]["talk"]["answers"] = 1
    price, mine = sim._price(), held(me)
    say(sim, t, LINE)
    evs = say(sim, t, f"ok, {price - 1} coin then")
    yes = next(e for e in evs if e.kind == "receipt" and e.data["action"] == "agree")
    assert not yes.data["ok"] and yes.data["why"] == "price" and held(me) == mine and quotes(sim, me)


def test_a_yes_after_the_seller_ran_short_moves_nothing():
    sim, me, t, mind = pair()
    mine = held(me)
    say(sim, t, LINE)
    t["inv"]["food"] = 1
    evs = answer(sim, t)
    (deal,) = [e for e in evs if e.kind == "deal"]
    assert not deal.data["ok"] and deal.data["why"] == "nothing to spare" and held(me) == mine
    assert not deal_violations(sim.events)


def test_the_quote_reads_the_whole_price_and_what_the_line_handed_over():
    assert quote_line(4) == "I can sell you 1 food for 4 coin. Do you want it?"
    assert quote_line(4, 1) == ("I can sell you 1 food for 4 coin. You've handed me 1 of it already, so that's 3 more."
                                " Do you want it?")
    assert quote_line(4, 4) == quote_line(4, 6) == "I can sell you 1 food for 4 coin, and you've handed me that already. Do you want it?"
    from asiimov.sim_talk import buy_words
    assert all(buy_words(x) for x in ("can i buy food", "How much?", "selling soup, 2c a bowl", "i'll PAY", "3 coins"))
    assert not any(buy_words(x) for x in ("could you spare a loaf", "hello there", "a buyer's market"))


def test_the_quote_reply_reading_is_pinned_as_read_3_asked_it():
    # research/buy-words/registration.md "Read 3" in the project files: no later edit rewords what was read
    p = quote_prompt("Kaluan Vota", "Roel Deka", quote_line(4), "yes please")
    assert p.startswith('Reply with JSON only: {"answer":"yes|no|neither"}')
    assert prompt_hash(p) == "965cf55c4035944a"  # read 3's


def test_a_coin_gift_said_just_after_a_yes_to_the_quote_moves_nothing_and_the_log_says_so():
    # typed-acts' one gift is never two: the yes to the quote handed the seller the price, so "here's the coin" said
    # to them next is the words of that payment (`tapped` coin), and invariants.Taps follows it from the log
    from asiimov.invariants import typed_violations
    sim, me, t, mind = both(Hands(2))
    sim.state["stakes"]["talk"]["answers"] = 1
    say(sim, t, LINE)
    answer(sim, t)
    mine = held(me)
    evs = say(sim, t, "there you go, two coin")
    (r,) = [e for e in evs if e.kind == "mind_hands"]
    assert r.data["tapped"] == ["coin"] and held(me) == mine
    assert not typed_violations(sim)


@pytest.mark.parametrize("act", ["tells", "other"])
def test_a_line_hands_reads_as_plain_talk_gets_no_quote_and_no_sale(act):
    # Steering 2026-12-11 01:56Z: a plain reading may veto an act but never cause one. With `hands` on, a line whose
    # `hands` reading is telling or other is no buy, whatever the buy reading would say: no quote, nothing moves, and
    # it is heard as talk (it names buying), so no held yes gives food for it either
    sim, me, t, mind = both(Hands(0))
    mind.gift = json.dumps({"act": act, "owed": "no", "hands": "nothing", "count": "1"})
    mine, theirs = held(me), held(t)
    evs = say(sim, t, LINE)
    hands = next(e for e in evs if e.kind == "mind_hands")
    ans = next(e for e in evs if e.kind == "mind_answer" and e.actor == t["id"])
    assert hands.data["read"]["act"] == act and hands.parents[0] in ans.parents
    assert not [e for e in evs if e.kind in ("ask", "deal")] and not quotes(sim, me)
    assert "buy" not in (ans.data.get("typed") or {}) and not [r for r in mind.reqs if r.buy is not None]
    assert held(me) == mine and held(t) == theirs
    assert not deal_violations(sim.events)


def test_the_log_check_finds_a_quote_to_a_line_read_as_plain_talk():
    sim, me, t, mind = both(Hands(0))
    mind.gift = json.dumps({"act": "tells", "owed": "no", "hands": "nothing", "count": "1"})
    sim._buy_plain = lambda *a: None  # the veto taken out
    sim._plain_line = lambda *a: None  # and the plain gate, which every listener has since the unasked-food fix
    say(sim, t, LINE)
    assert quotes(sim, me)
    assert any("read as plain talk" in v for v in deal_violations(sim.events))


def test_a_buy_line_to_one_whose_own_ask_stands_gets_no_quote():
    # check 1 v4-3 on a side-work world (2026-12-11): the villager's own ask of the body stood; the line was read as
    # a buy and its reply said the quote, but no quote could stand beside that ask, so the words said a sale the
    # ledger never held. While its own ask stands, a line to it is that ask's answer alone: no buy is read
    from test_typed_acts import asked
    sim, t, me, q, check = asked(talk={"answers": 1, "hands": 1, "buy": 1}, mind=Reads(yesno="neither"))
    sim._talk_roll_limit = lambda a, sp, action: 1000
    mind = sim.mind
    evs = []
    for x in check.step([{"kind": "act", "action": "say", "target": t["id"], "text": LINE}]) or ():
        raise AssertionError(x)
    for _ in range(2):
        assert check.step([]) == []
    evs = [e for e in sim.events if e.id > q.id]
    assert not [r for r in mind.reqs if r.buy is not None] and not quotes(sim, me)
    assert not [e for e in evs if e.kind == "reply" and e.data.get("says", "").startswith("I can sell you")]
    # and a "yes" said next answers its own ask, as offered: nothing is sold, no coin leaves the body
    mind.yesno = "yes"
    coin = me["inv"]["coin"]
    assert check.step([{"kind": "act", "action": "say", "target": t["id"], "text": "yes"}]) == []
    for _ in range(2):
        assert check.step([]) == []
    evs = [e for e in sim.events if e.id > q.id]
    assert not [e for e in evs if e.kind == "deal" and e.data.get("move") == BUY_MOVE] and me["inv"]["coin"] == coin
    assert any(e.kind == "receipt" and e.data["action"] == "ask_food" and e.data["ok"] for e in evs)  # its own ask


def test_a_quote_whose_ask_cannot_stand_is_not_spoken():
    # Steering 2026-12-11 04:03Z: the quote's words come from the same decision that files it. Planted: an ask of the
    # seller's own comes to stand with the body after the answer was asked and before it lands. No quote is said,
    # none stands, nothing moves, and a coin gift the line made goes back
    sim, me, t, mind = both(Hands(2))
    mine, theirs = held(me), held(t)
    land = sim._answer_line

    def planted(a, occ, eid, out):
        sim.state["player"].setdefault("asks", []).append(
            {"asker": a["id"], "action": "ask_food", "event": eid, "src": eid, "until": sim.state["tick"] + 6})
        return land(a, occ, eid, out)
    sim._answer_line = planted
    evs = say(sim, t, "can I buy some food? here, have some coin")
    reply = next(e for e in evs if e.kind == "reply" and e.actor == t["id"])
    assert reply.data["says"] == "" and not [e for e in evs if e.kind == "ask"] and not quotes(sim, me)
    assert not [e for e in evs if e.kind == "deal" and e.data.get("move") == BUY_MOVE]
    back = [e for e in evs if e.kind == "receipt" and e.actor == t["id"] and e.data["action"] == "give_coin"]
    assert back and back[0].data["ok"] and held(me) == mine and held(t) == theirs


def test_the_log_check_finds_a_quote_spoken_that_no_ask_holds():
    sim, me, t, mind = pair()
    sim._quote = lambda *x: None  # the words are said and the ask is never filed: the split the check guards
    say(sim, t, LINE)
    assert any("no sell_to ask holds" in v for v in deal_violations(sim.events))
