"""contract-2 (bet (e); plan/contract-1-spec.md V1 to V4, Steering 2026-12-03 08:25Z and 08:35Z): a villager proposes.

T1, food later for nothing, is the one term built. A villager the player asks for food with a typed line, which has no
food to spare but a held yes about that player today and food coming by the due time (a farmer with work left, or
the stall's price in hand), is offered the promise in its answer. The decision was made apart from the words, as
every typed give's is (text-1); the answer's `gives` reads only whether the words ask for food. A heard ask then opens
a contract the villager made, kept by the rules every villager clause is kept by. And a villager that breaks its word
means to make good: always for "couldn't" and "late", on one keyed draw at half its keep odds for "wouldn't"; it hands
over what it owed when the two next meet with it in hand, for two days. All behind the stake's `propose`."""
import json
import random
from types import SimpleNamespace

import pytest

from asiimov import persist
from asiimov.contracts import DUE_MIN, OWE_NOTHING, PROPOSE_LEAST, SLOTS
from asiimov.events import Event
from asiimov.memory import prompt_hash
from asiimov.invariants import Checker, deal_violations, promise_violations, state_violations
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim, typed_choice, typed_told
from test_contracts import own_food, pair, promise, put, stakes
from test_relay import Rec, say

ASK = "Could you spare me something to eat?"


class Gives(Rec):
    """The stub, whose private decisions are yes and whose answers hear `heard` in a typed line that offers a give."""

    def __init__(self, heard="food"):
        super().__init__()
        self.heard = heard

    def decide(self, req):
        reply = super().decide(req)
        if req.kind == "decide":
            return type(reply)('{"answer":"yes"}', reply.model, reply.sampling, reply.finish_reason)
        if req.kind == "answer" and req.view.get("gives"):
            out = {"gives": self.heard, "says": "I'll see what I can do.", "next": "carry_on"}
            return type(reply)(json.dumps(out), reply.model, reply.sampling, reply.finish_reason)
        return reply


def short(heard="food", propose=1, food=0, coin=40, base=1000, **kw):
    """pair()'s two, the villager with `food` (below what it can spare) and `coin` (40: the stall's price in hand).
    `base`: T1's nature draw's base (1000: every draw is yes)."""
    mind = Gives(heard)
    sim, me, t, _ = pair(mind=mind, **({"propose": propose, "propose_base": base} if propose is not None else {}), **kw)
    t["inv"]["food"], t["inv"]["coin"] = food, coin
    return sim, me, t, mind


def answer(evs):
    return next(e for e in evs if e.kind == "mind_answer")


def test_t1_is_offered_and_a_heard_ask_opens_a_promise_the_villager_made():
    sim, me, t, mind = short()
    evs = say(sim, t, ASK)
    a = answer(evs)
    term = a.data["typed"]["promise"]
    assert term["what"] == {"food": 1} and term["due"] % TICKS_PER_DAY in SLOTS
    assert term["due"] - a.tick >= PROPOSE_LEAST - 1 and a.data["typed"]["held"] == "yes"
    req = mind.of("answer", t["id"])[-1]
    assert "you promise them 1 food by" in req.prompt and "so you owe them nothing" not in req.prompt.split("# Now")[-1]
    assert set(req.told) == {"food", "nothing"} and "you promise them 1 food" in req.told["food"]
    con = [e for e in evs if e.kind == "contract"]
    assert len(con) == 1 and con[0].actor == t["id"] and con[0].data["proposed"] == 1
    assert con[0].data["clauses"] == [{"by": t["id"], "to": me["id"], "kind": "hand", "what": {"food": 1},
                                       "due": term["due"], "state": "open", "event": None}]
    assert not [e for e in evs if e.kind == "deal"]  # nothing moved now
    assert sim._owed(t["id"], me["id"]) and not promise_violations(sim.events) and not deal_violations(sim.events)


def test_t1_is_decided_by_a_keyed_draw_on_the_villagers_nature_and_the_mind_is_not_asked():
    for base, yes in ((1000, True), (-1000, False)):
        sim, me, t, mind = short(base=base)
        evs = say(sim, t, ASK)
        assert not mind.of("decide", t["id"])  # Steering 2026-12-05 05:19Z: 32B said yes to T1 2 of 96
        [d] = [e for e in evs if e.kind == "decided"]
        assert d.origin == "chance" and d.actor == t["id"] and d.data["t1"] == 1 and d.data["stream"].startswith("t1:")
        assert d.data["limit"] == sim._t1_limit(t, me) and d.data["roll"] == sim.rng.at(d.data["stream"], d.data["index"], 0, 999)
        assert d.data["answer"] == ("yes" if yes else "no") == ("yes" if d.data["roll"] < d.data["limit"] else "no")
        assert bool([e for e in evs if e.kind == "contract"]) == yes
        assert not promise_violations(sim.events) and not deal_violations(sim.events)


def test_t1_limit_is_the_base_half_the_agreeableness_and_a_quarter_of_the_affinity():
    sim, me, t, _ = short(base=250)
    t["traits"]["agreeableness"] = 500
    t["relationships"].setdefault(str(me["id"]), {"affinity": 0, "note": ""})["affinity"] = 200
    assert sim._t1_limit(t, me) == 250 + 250 + 50
    t["traits"]["agreeableness"], t["relationships"][str(me["id"])]["affinity"] = 1000, 1000
    assert sim._t1_limit(t, me) == 1000
    stranger = next(x for x in sim.state["agents"] if str(x["id"]) not in t["relationships"] and x is not t)
    assert sim._t1_limit(t, stranger) == 250 + 500 and str(stranger["id"]) not in t["relationships"]  # reads, writes nothing


def test_t1s_hearing_is_asked_on_text1s_plain_held_yes_prompt_byte_for_byte():
    """Steering 05:19Z: on T1's own sentence the hearing heard no ask (0 of 72); it is asked on the plain held yes
    for the same line and listener, which the pilot read passed. The same world, once with food to spare."""
    sim, me, t, mind = short()
    say(sim, t, ASK)
    req = mind.of("answer", t["id"])[-1]
    # (record-lines, 82: the plain tail's owe-nothing sentence says "No promise stands between you and them")
    assert req.hear is not None and "promise" not in req.hear.split("# Now")[-1].replace(OWE_NOTHING, "")
    plain_sim, pme, pt, pmind = short(food=6)
    say(plain_sim, pt, ASK)
    preq = pmind.of("answer", pt["id"])[-1]
    assert preq.hear is None and "promise" not in (preq.view["typed"])
    assert req.hear.replace("You carry 0 food", "You carry 6 food", 1) == preq.prompt
    ans = next(e for e in sim.events if e.kind == "mind_answer" and e.actor == t["id"])
    assert ans.data["typed"]["hear"] == prompt_hash(req.hear)
    # the words are still written on T1's told sentence
    assert "you promise them 1 food" in req.told["food"]


def test_an_llm_mind_hears_t1_on_the_plain_prompt_and_writes_its_words_on_t1s():
    from asiimov.llm import hear_prompt
    from test_text1 import Minds, server
    mind = Minds(server('{"gives":"food"}', '{"says":"By dusk, then.","tell":"nobody","next":"carry_on"}'))
    sim, me, t, _ = pair(mind=mind, propose=1, propose_base=1000)
    t["inv"]["food"], t["inv"]["coin"] = 0, 40
    say(sim, t, ASK)
    [areq] = mind.of("answer", t["id"])
    hear, words = mind.client.bodies
    assert hear["messages"][0]["content"] == hear_prompt(areq.hear) != hear_prompt(areq.prompt)
    assert words["messages"][0]["content"] == areq.told["food"] and "you promise them 1 food" in areq.told["food"]
    [con] = [e for e in sim.events if e.kind == "contract"]
    assert con.data["proposed"] == 1 and not promise_violations(sim.events)


def test_words_that_ask_for_nothing_promise_nothing():
    sim, me, t, _ = short(heard="nothing")
    evs = say(sim, t, "Nice weather today.")
    assert "promise" in answer(evs).data["typed"] and not [e for e in evs if e.kind == "contract"]
    assert not sim._between(me["id"], t["id"])


def test_with_food_to_spare_the_give_is_the_give_of_before():
    sim, me, t, _ = short(food=6)
    evs = say(sim, t, ASK)
    assert "promise" not in answer(evs).data["typed"]
    assert [e for e in evs if e.kind == "deal" and e.data["ok"]] and not [e for e in evs if e.kind == "contract"]


@pytest.mark.parametrize("how", ["no stake", "no price, no farm", "broke word", "bad terms"])
def test_nothing_is_offered_where_a_limit_stands(how):
    sim, me, t, mind = short(propose=None if how == "no stake" else 1, coin=0 if how == "no price, no farm" else 40)
    if how == "no price, no farm":
        t["role"] = next(r for r in WORKPLACE if r != "farmer")
    if how == "broke word":
        # Only this pair's history was stubbed. Both the proposal rule and its standing now read this query.
        breach = SimpleNamespace(event=1, by=t["id"], to=me["id"])
        sim._unmended = lambda by, to=None: [breach.event] if (by, to) == (breach.by, breach.to) else []
        sim._breach_row = lambda bid: breach
    if how == "bad terms":
        t["relationships"].setdefault(str(me["id"]), {"affinity": 0})["affinity"] = -500
    evs = say(sim, t, ASK)
    a = answer(evs)
    assert "promise" not in a.data["typed"] and a.data["typed"].get("withheld") in ("food", "terms")
    assert not [e for e in evs if e.kind == "contract"]
    if how == "no stake":  # as contract-1: no decision drawn for a villager with nothing to spare
        assert not mind.of("decide", t["id"])


def test_one_proposal_a_villager_a_day_and_never_beside_an_open_promise():
    sim, me, t, _ = short()
    say(sim, t, ASK)
    assert sim._between(me["id"], t["id"])
    a = answer(say(sim, t, ASK))
    assert "promise" not in a.data["typed"]  # one is open
    rec = sim._between(me["id"], t["id"])[0]
    t["inv"]["food"] = 1
    sim._perform(rec, 0, [rec["id"]])  # kept early
    t["inv"]["food"] = 0
    a = answer(say(sim, t, ASK))
    assert "promise" not in a.data["typed"] and sim._proposed_today(t)  # and it has proposed today
    sim.state["tick"] += TICKS_PER_DAY  # the next day it may again
    t["inv"]["food"] = 0
    assert sim._proposal(t, me) is not None


def test_the_villager_keeps_it_by_buying_the_food_it_promised():
    sim, me, t, _ = short()
    say(sim, t, ASK)
    rec = sim._between(me["id"], t["id"])[0]
    due = rec["clauses"][0]["due"]
    t["override"] = None  # the test's hold let go: its day is its own
    t["sleep_tick"] = due + 40
    food, n0 = me["inv"]["food"], len(sim.events)
    ck = Checker(sim)
    while sim.state["tick"] <= due + 1 and rec in sim.state["contracts"]["open"]:
        assert not ck.step([])
    kinds = [e.kind for e in sim.events if e.data.get("contract") == rec["id"]]
    assert "weighed" in kinds
    if "kept" in kinds:  # (bought on the errand's first leg, or got by its own day first), besides the body's own day's
        assert me["inv"]["food"] == food + 1 + own_food(sim, me, n0)
    else:  # its nature's roll said no: a breach, which it means to make good only on its draw
        b = next(e for e in sim.events if e.kind == "breach" and e.data["contract"] == rec["id"])
        assert b.data["why"] == "wouldn't" and "mend_roll" in b.data


def test_a_proposed_promise_is_never_the_players_own_word():
    sim, me, t, _ = short()
    say(sim, t, ASK)
    rec = sim._between(me["id"], t["id"])[0]
    sim.step([{"kind": "possess", "agent": t["id"]}])  # the player takes the body that promised
    assert not sim._own_word(rec, rec["clauses"][0])


def broken(why, seed=5):
    """A promise of 1 food from the villager to the player, broken past due for `why`."""
    sim, me, t, mind = pair(propose=1)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    rec = sim._between(me["id"], t["id"])[0]
    i = next(i for i, c in enumerate(rec["clauses"]) if c["state"] == "open")
    c = rec["clauses"][i]
    c["will"] = 0 if why == "wouldn't" else 1
    c.setdefault("weighed", rec["id"])
    t["inv"]["food"], t["inv"]["coin"] = 0, 0
    sim.state["tick"] = c["due"] + 1
    sim._contracts_due()
    b = next(e for e in sim.events if e.kind == "breach" and e.data["contract"] == rec["id"])
    return sim, me, t, b


def test_a_villager_that_couldnt_makes_good_when_it_next_meets_them_with_the_goods():
    sim, me, t, b = broken("couldn't")
    assert b.data["why"] == "couldn't" and b.data["mend"] == 1 and "mend_roll" not in b.data
    sim._mends_due()
    assert not [e for e in sim.events if e.kind == "mended"]  # nothing in hand yet
    t["inv"]["food"] = 2
    food = me["inv"]["food"]
    sim._mends_due()
    assert not [e for e in sim.events if e.kind == "mended"]  # the breach's own tick: not at once (Review of #145)
    sim.state["tick"] += 1
    sim._mends_due()
    m = [e for e in sim.events if e.kind == "mended"]
    assert len(m) == 1 and m[0].parents == [b.id] and me["inv"]["food"] == food + 1
    assert sim._broken_to(me, t["id"]) is None and f"late:{t['id']}" in me["beliefs"]
    assert not sim.state["contracts"]["mending"] and not promise_violations(sim.events)
    # the log's check of a mend by rule: its breach meant to make good, and it came from the tick after
    b.data["mend"] = 0
    assert any("mended by rule" in v for v in promise_violations(sim.events))
    b.data["mend"], m[0].tick = 1, b.tick
    assert any("mended by rule" in v for v in promise_violations(sim.events))
    m[0].tick = b.tick + 2 * TICKS_PER_DAY + 1
    assert any("mended by rule" in v for v in promise_violations(sim.events))


def test_wouldnt_is_one_keyed_draw_at_half_its_keep_odds_and_mending_ends_after_two_days():
    sim, me, t, b = broken("wouldn't")
    r = b.data["mend_roll"]
    assert r["limit"] == sim._keep_limit(t, me) // 2 and r["roll"] == sim.rng.at(r["stream"], r["index"], 0, 999)
    assert b.data["mend"] == int(r["roll"] < r["limit"])
    if not b.data["mend"]:
        return
    sim.state["tick"] = b.tick + 2 * TICKS_PER_DAY + 1
    t["inv"]["food"] = 2
    sim._mends_due()
    assert not [e for e in sim.events if e.kind == "mended"] and not sim.state["contracts"]["mending"]


def test_without_propose_a_breach_is_as_before():
    sim, me, t, mind = pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    rec = sim._between(me["id"], t["id"])[0]
    c = next(c for c in rec["clauses"] if c["state"] == "open")
    c["will"], c["weighed"] = 1, rec["id"]
    t["inv"]["food"] = 0
    sim.state["tick"] = c["due"] + 1
    sim._contracts_due()
    b = next(e for e in sim.events if e.kind == "breach")
    assert "mend" not in b.data and "mending" not in sim.state["contracts"]


def test_the_t1_words_state_the_promise_and_drop_owing_nothing():
    said = typed_choice("yes", None, "Ana", 0, 1, "by dusk today")
    assert "you promise them 1 food by dusk today and hand them nothing now" in said and "owe them nothing" not in said
    told = typed_told("food", "Ana", 0, 1, "by dusk today")
    assert told.startswith(" Ana is asking you for food") and "owe them nothing" not in told
    assert typed_told("nothing", "Ana", 0, 1, "by dusk today") == typed_told("nothing", "Ana", 0, 1)


def test_the_stake_is_a_part_of_contracts(tmp_path):
    with pytest.raises(ValueError):
        persist.start(str(tmp_path / "a"), 1, 10, Rec(), propose=True)
    run = persist.start(str(tmp_path / "b"), 1, 10, Rec(), contracts=True, propose=True)
    assert run.sim.state["stakes"]["contracts"] == {"propose": 1}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_played_world_of_asks_holds_every_invariant_and_replays(seed):
    # a body that asks those in reach for food every few ticks, in a world that proposes, with every decision yes
    # and every ask heard: villagers with nothing to spare promise, and keep, break or make good by the rules
    mind = Gives()
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1)
    sim = Sim(seed, 30, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 30)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck, rng = Checker(sim), random.Random(seed)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(2 * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = []
        if near and i % 3 == 0 and not ag[b]["asleep"]:
            acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": ASK}]
        assert not ck.step(acts)
    sim.finish()
    made = [e for e in sim.events if e.kind == "contract" and e.data.get("proposed")]
    assert made, "not vacuous: villagers proposed"
    assert not promise_violations(sim.events) and not deal_violations(sim.events, possessed=b)
    assert replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
