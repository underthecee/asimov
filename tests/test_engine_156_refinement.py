"""Engine 156, P0 (plan 02 §4: blind playtests p1-p3 and probe P-C). Each item is played for real (`Play`'s seeded core-v2
world, test_engine_154_promises' living pair, or the ask, supply and side-work scenes the earlier engines' tests use),
and its invariant is shown catching the log the same play writes with the item's seam set back to 155.

P0-1 honest unheld replies: no note or fallback scripts "one thing at a time"; every reply on an unheld turn carries
     `held`, the villager's own words too; own words that accept are said as the engine's line, with `guard` "accept";
     that line names the price of the one good a request asks of a maker ("I sell the hoe for 5 coin.").
P0-2 every handover settles what it covers: the Give-food / Give-coin chip, and a typed give, settle a two-way promise
     they cover (probe P-C: "1 food today at 11", then the chip: kept, no breach).
P0-3 talk about a handover just made is no give to refuse (a); a gift put as a question waits for a yes (b).
P0-4 silence isn't refusal: an ask nobody answered lapses "no answer" with no claim; only an act aimed at the asker
     declines it; no supply ask reaches a resting body.
P0-5 work where you stand: `work` beside a source the body can work is work there.
"""
import json

import pytest

from asiimov import (lexicon as L, persist, sim_economy as SE, sim_interpret as SIN, sim_player as SP, sim_talk as ST,
                     sim_twoway as SW, sim_typed as STY)
from asiimov.claims import RELAY
from asiimov.inhabitant import view
from asiimov.invariants import (Checker, _engine_154_violations, answer_violations, claim_violations, paid_violations,
                                source_log_violations, source_violations, typed_violations)
from asiimov.minds import MindReply, StubMind
from asiimov.replay import replay
from asiimov.sim import ASK_WAIT_TICKS, TICKS_PER_DAY, Sim
from asiimov.sim_base import SAY_MAX
from asiimov.sim_twoway import (UNHELD_ANSWER, UNHELD_ASK, UNHELD_FOLLOW, UNHELD_SAY, tw_unheld_line, tw_unheld_say,
                                unheld_sells)
from asiimov.world import core_v2_stakes
from test_dialogue_deals import DealMind, _deal_read
from test_engine_154_promises import _end_clean
from test_engine_155_fluency import PLAYTEST, _unheld_turn
from test_engine_155_promises import Play, settled
from test_goods_side import one, trees, world as side_world
from test_twoway import of


class Mind156(DealMind):
    """DealMind (a yes to every quote), whose answer to a line names the words set for that line (`answers`)."""

    def __init__(self, answers=None, **kw):
        super().__init__(yesnos={"yes": "yes"}, **kw)
        self.answers = dict(answers or {})

    def decide(self, req):
        rep = super().decide(req)
        if req.kind == "answer":
            for needle, over in self.answers.items():
                if f'said to you: "{needle}"' in req.prompt:
                    out = {**json.loads(rep.raw_output), **over}
                    return MindReply(json.dumps(out, sort_keys=True), rep.model, rep.sampling, rep.finish_reason)
        return rep


class Play156(Play):
    """test_engine_155_promises' Play (seed 4, 12 agents, core v2, the body taken at tick 60), with Mind156."""

    def __init__(self, path, body, target, mind=None):
        self.sim = persist.start(str(path), 4, 12, mind or Mind156(), **core_v2_stakes(living_who=3)).sim
        self.sim.run_until(60)
        self.check = Checker(self.sim)
        self.a, self.t = (self.sim.state["agents"][i] for i in (body, target))
        self.faults, self.expected = [], []
        assert self.check.step([{"kind": "possess", "agent": body}]) == []

    def answered(self, line, read, ticks=4):
        """Say `line` (read as `read`) and step until its answer is said: the events, and its reply."""
        events = self.say(line, read)
        for _ in range(ticks):
            events += self.step()
        reply, = [e for e in events if e.kind == "reply" and e.actor == self.t["id"]]
        return events, reply


# ---------------------------------------------------------------------------------------------------------------------
# P0-1 honest unheld replies
# ---------------------------------------------------------------------------------------------------------------------

def test_p0_1_no_note_or_fallback_scripts_one_thing_at_a_time():
    for why, note in UNHELD_ANSWER.items():
        assert "one thing at a time" not in note and "one item at a time" not in note, why
    for why in ("request", "mixed"):
        assert UNHELD_ANSWER[why].endswith(UNHELD_ASK), why
    assert "neither of them" in UNHELD_ANSWER["mixed"] and "nothing changed hands" in UNHELD_ANSWER["request"]
    for why in ("", "unsure", "request", "mixed"):
        assert UNHELD_SAY[why] == UNHELD_FOLLOW == tw_unheld_say(why)
    for why, words in UNHELD_SAY.items():  # 154's bar for every engine line, kept
        assert "one thing at a time" not in words and len(words) <= SAY_MAX and words == " ".join(words.split()), why
        for bad in ("expect", "deal is set", "see you", "agreed", "thank", "works for me", "booked.", "your word"):
            assert bad not in words.lower(), (why, bad)


def test_p0_1_the_engine_line_names_the_price_of_the_one_good_asked_of_its_maker():
    assert unheld_sells({"what": "coin", "back_what": "hoe"}, ["tools", "hoe", "axe"]) == "hoe"
    assert unheld_sells({"what": "hoe", "back_what": "axe"}, ["tools", "hoe", "axe"]) is None  # two goods: no price
    assert unheld_sells({"what": "wood"}, ["tools", "hoe", "axe"]) is None  # not its trade's
    assert unheld_sells(None, ["hoe"]) is None
    assert tw_unheld_line("request", "hoe", 5) == "I sell the hoe for 5 coin." == tw_unheld_line("mixed", "hoe", 5)
    assert tw_unheld_line("shape", "hoe", 5) == UNHELD_SAY["shape"] and tw_unheld_line("request") == UNHELD_FOLLOW


@pytest.mark.parametrize("says,held", [
    ("I'll take that. 4 coin and 1 food for the hoe sounds fair.", "accept"),  # p1#871, the line the spec quotes
    ("A hoe? Make me a proper offer first.", None),  # its own words, said as they are, marked
    ("", None),  # no words: the engine's line
])
def test_p0_1_vonenes_hoe_is_answered_honestly(tmp_path, says, held):
    """p1#857: "Would you take 4 coin and 1 food for it?" held nothing (a request). The crafter's yes would have left the
    player sure it owned a hoe; it is said as the engine's line, which names the hoe's price now."""
    line = "Would you take 4 coin and 1 food for the hoe?"
    p = Play156(tmp_path, 11, 0, Mind156(answers={line: {"says": says}}))
    events, reply = p.answered(line, _deal_read("offers_trade", what="coin", count="4", back_what="hoe",
                                                back_count="1", quote=line))
    unheld, = of(events, "unheld")
    assert unheld.data["why"] == "request" and not of(events, "deal")
    price = p.sim._good_price("hoe")
    words = says if says and held is None else f"I sell the hoe for {price} coin."
    assert reply.data["says"] == words and reply.data["held"] == "unheld"
    assert reply.data.get("guard") == held
    assert json.loads(p.sim.events[reply.parents[0]].mind["raw_output"])["says"] == says  # the mind's own, verbatim
    assert not any("sounds fair" in x for x in p.a["recent"] + p.t["recent"])  # nobody remembers a yes not said
    assert not answer_violations(p.sim.events)
    p.verify()


@pytest.mark.parametrize("says", [
    "We have a deal.",
    "I accept your offer.",
    "I'll take you up on that.",
    "Okay, I'll take 2 food.",
    "That works for me.",
    "I accept.",
    "Done.",
    "I'll buy it.",
    "I'll take the hoe.",
    "It's yours for 4 coin.",
    "Very well, the hoe is yours.",
    "Count me in.",
    "Alright, let's do it.",
    "That's fair, I'll pay it.",
    "No problem, we have a deal.",
    "I will accept your offer.",
    "I'll accept.",
    "I'll gladly accept.",
    "I'd accept that.",
    "I would accept that.",
    "No problem — we have a deal.",
    "No problem: we have a deal.",
    "No worries — I'll take it.",
    "Never mind the price — it's a deal.",
    "No problem - we have a deal.",
    "Sounds good.",
    "I agree.",
    "Sold!",
    "Done deal.",
    "You've got it.",
    "That works.",
    "I'll take this.",
    "I'll take 2.",
    "I'll pay you 4 coin.",
    "It's all yours.",
    "The hoe's yours.",
    "I'll sell you the hoe for 4 coin.",
])
def test_p0_1_accepts_catches_ordinary_acceptances(says):
    assert L.accepts(says), says


@pytest.mark.parametrize("says", [
    "I don't think that sounds fair.",
    "I'll give you nothing.",
    "I can't say it's a deal.",
    "I'd never say it's a deal.",
    "Agreed? Not yet.",
    "No deal.",
    "I don't accept your offer.",
    "I sell the hoe for 5 coin.",
    "I won't accept your offer.",
    "I can't accept that.",
    "I don't agree.",
    "I already sold it yesterday.",
    "You've got it wrong.",
    "It's not a done deal.",
    "That never works.",
    "He works at the field.",
    "The hoe's not yours.",
])
def test_p0_1_accepts_skips_negated_refusals(says):
    assert not L.accepts(says), says


@pytest.mark.parametrize("says", [
    "I will accept your offer.",
    "No problem — we have a deal.",
    "Sounds good.",
])
def test_p0_1_newly_caught_acceptances_are_guarded_on_unheld_turn(tmp_path, says):
    line = PLAYTEST[0][0]
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says, "next": "stay"})
    assert reply.data["held"] == "unheld" and reply.data.get("guard") == "accept"
    assert reply.data["says"] == UNHELD_SAY["shape"]
    assert not answer_violations(sim.events) and _engine_154_violations(sim.events) == []
    _end_clean(sim)


@pytest.mark.parametrize("line,says", PLAYTEST)
def test_p0_1_own_words_on_an_unheld_turn_carry_held(tmp_path, line, says):
    sim, me, other, ans, events, unheld, reply, m = _unheld_turn(tmp_path, line, {"says": says, "next": "stay"})
    assert reply.data["says"] == says and reply.data["held"] == "unheld" and "guard" not in reply.data
    assert UNHELD_ANSWER["shape"].strip() in ans.prompt
    assert not answer_violations(sim.events) and _engine_154_violations(sim.events) == []
    _end_clean(sim)


def test_p0_1_the_checker_holds_155s_unmarked_own_words_and_its_said_yes(tmp_path, monkeypatch):
    """The same plays with UNHELD_HONEST off (155): its own words with no `held`, and a yes said as it was. 156's rules
    find both, from the log alone."""
    monkeypatch.setattr(SW, "UNHELD_HONEST", False)
    line, says = PLAYTEST[1]
    sim, *_, reply, m = _unheld_turn(tmp_path, line, {"says": says})
    yes = "Sounds fair, it's a deal."
    sim2, *_, reply2, m2 = _unheld_turn(tmp_path, line, {"says": yes}, name="yes")
    assert "held" not in reply.data and reply2.data["says"] == yes and "held" not in reply2.data
    assert not answer_violations(sim.events) and not answer_violations(sim2.events)
    monkeypatch.setattr(SW, "UNHELD_HONEST", True)
    assert any(v.startswith(f"event {reply.id}: a reply to a line that held nothing") and "`held`" in v
               for v in answer_violations(sim.events))
    assert any(f"event {reply2.id}:" in v and UNHELD_SAY["shape"] in v for v in _engine_154_violations(sim2.events))


@pytest.mark.parametrize("text,yes", [
    ("I'll take that.", True), ("I'll take it, thanks", True), ("It's a deal!", True), ("Deal.", True),
    ("That sounds fair to me.", True), ("Agreed.", True), ("You have yourself a deal.", True),
    ("Here you go.", True), ("I'll give you 2 food for it.", True),
    ("I can't take that.", False), ("I won't take it.", False), ("No deal.", False), ("That isn't a deal.", False),
    ("I'm not interested in food.", False), ("Make me a proper offer first.", False), ("", False),
])
def test_p0_1_acceptance_words(text, yes):
    assert L.accepts(text) is yes


# ---------------------------------------------------------------------------------------------------------------------
# P0-2 every handover settles what it covers
# ---------------------------------------------------------------------------------------------------------------------

def chip_settled(events, con, action):
    """test_engine_155_promises.settled for a chip: the chip's act has its own receipt ("started") beside the settle
    that cites it first, so the settle is told by its action."""
    word, = of(events, "kept")
    act = word.parents[-1]
    cites = [e for e in of(events, "receipt") if e.parents[0] == act]
    receipt, = [e for e in cites if e.data["action"] == "settle"]
    assert [e.data for e in cites if e is not receipt] == [{"action": action, "ok": True, "why": "started"}]
    assert word.data["contract"] == con.id and word.data["gives"] == con.data["clauses"][0]["what"]
    assert receipt.parents[:2] == [act, word.id]
    assert receipt.data == {"action": "settle", "ok": True, "why": "settled", "to": 0}
    return word


def test_p0_2_probe_pc_the_give_food_chip_keeps_a_two_way_food_promise(tmp_path):
    """Probe P-C: Play(11, 0), seed 4, 12 agents, core v2 to tick 60; the player's two-way "1 food today at 11", then
    the Give-food chip. It is kept (a settle), not a gift beside the promise that later breaks."""
    p = Play(tmp_path, 11, 0)
    con = p.promise("food", 1)
    events = p.step(action="give_food")
    chip_settled(events, con, "give_food")
    assert not of(events, "deal") and not p.sim._owed(11, 0)
    assert not [e for e in of(events, "receipt") if e.data.get("why") == "gave"]
    p.past_due(con)
    assert not of(p.sim.events, "breach")
    p.verify()


@pytest.mark.parametrize("how", ["chip", "typed"])
def test_p0_2_a_give_past_what_it_covers_settles_it_and_gifts_the_rest(tmp_path, how):
    p = Play(tmp_path, 11, 0)
    con = p.promise("coin", 2)
    if how == "chip":  # Give-coin hands a meal's price
        n, events = p.sim._gift_coin(), p.step(action="give_coin")
    else:
        line = "Here, take 5 coin."
        n, events = 5, p.say(line, _deal_read("gives", what="coin", count="5", quote=line))
    word = chip_settled(events, con, "give_coin") if how == "chip" else settled(events, con)
    gift, = of(events, "deal")
    assert gift.data["gives"] == {"coin": n - 2} and gift.parents == [word.parents[-1], word.id]
    p.past_due(con)
    assert not of(p.sim.events, "breach")
    p.verify()


def test_p0_2_the_checker_holds_155s_gift_beside_the_promise_it_covered(tmp_path, monkeypatch):
    monkeypatch.setattr(ST, "GIVE_SETTLES", False)  # 155: the chip's food was a gift, and the promise later broke
    p = Play(tmp_path, 11, 0)
    con = p.promise("food", 1)
    gift, = [e for e in of(p.step(action="give_food"), "receipt") if e.data.get("why") == "gave"]
    p.past_due(con)
    assert of(p.sim.events, "breach") and p.faults == [] and not paid_violations(p.sim)
    monkeypatch.setattr(ST, "GIVE_SETTLES", True)
    assert any(v.startswith(f"event {gift.id}: the player's give of 1 food") for v in paid_violations(p.sim))


# ---------------------------------------------------------------------------------------------------------------------
# P0-3 talk about a handover, and a gift put as a question
# ---------------------------------------------------------------------------------------------------------------------

def _handed_all_wood(p):
    """p3#1918's shape: the body hands over 2 wood it promised and its other 2 as a gift, then says something else."""
    con = p.promise("wood", 2)
    settled(p.give(wood=2), con)
    p.give(wood=2)
    assert p.a["inv"]["wood"] == 0
    q = "How is the work going?"
    p.say(q, _deal_read("asks", by="listener", what="food", count="1", quote=q))
    for _ in range(3):
        p.step()


def test_p0_3a_talk_of_a_handover_just_made_is_not_a_give_refused(tmp_path):
    p = Play(tmp_path, 11, 0)
    _handed_all_wood(p)
    line = "That was the 2 wood I promised you."
    events = p.say(line, _deal_read("gives", what="wood", count="2", quote=line))
    for _ in range(3):
        events += p.step()
    reading, = [e for e in of(events, "mind_interpret") if e.data.get("line") is not None]
    assert not [e for e in of(events, "receipt") if reading.id in e.parents]  # nothing refused, nothing moved
    assert not of(events, "deal") and not any("didn't have it" in x for x in p.t["recent"])
    assert of(events, "reply")  # the listener answers it as words
    p.verify()


def test_p0_3a_the_checker_holds_155s_refusal_of_that_talk(tmp_path, monkeypatch):
    monkeypatch.setattr(STY, "NARRATION_GUARD", False)
    p = Play(tmp_path, 11, 0)
    _handed_all_wood(p)
    line = "That was the 2 wood I promised you."
    refused, = [e for e in of(p.say(line, _deal_read("gives", what="wood", count="2", quote=line)), "receipt")
                if e.data.get("why") == "no wood to give"]
    assert p.faults == [] and not typed_violations(p.sim)
    monkeypatch.setattr(STY, "NARRATION_GUARD", True)
    assert any(v.startswith(f"event {refused.id}: a typed give of wood refused") for v in typed_violations(p.sim))


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_p0_3b_a_gift_put_as_a_question_waits_for_a_yes(tmp_path, answer):
    p = Play156(tmp_path, 11, 0, Mind156(decide_answer=answer))
    wood = p.a["inv"]["wood"], p.t["inv"]["wood"]
    line = "Would you like 2 wood?"
    events, reply = p.answered(line, _deal_read("gives", what="wood", count="2", quote=line))
    decide, = of(events, "mind_decide")
    assert decide.data["gives"] == {"wood": 2} and decide.data["gets"] == {} and not of(events, "deal")
    assert (p.a["inv"]["wood"], p.t["inv"]["wood"]) == wood  # nothing moved on the question
    if answer == "yes":
        assert reply.data["says"] == "I'd take 2 wood from you. Do you want to hand it over?"
        quote, = of(events, "ask")
        assert quote.data == {"action": ST.DEAL_QUOTE, "to": 11, "gives": {"wood": 2}, "gets": {}}
        gift, = of(p.step(action="say", text="yes"), "deal")
        assert gift.data["gives"] == {"wood": 2} and gift.data["gets"] == {} and gift.data["ok"]
        assert (p.a["inv"]["wood"], p.t["inv"]["wood"]) == (wood[0] - 2, wood[1] + 2)
        assert any(x.endswith(f"{p.a['name']} gave me 2 wood") for x in p.t["recent"])
    else:
        assert not of(events, "ask") and any("didn't take my offer of 2 wood" in x for x in p.a["recent"])
    p.verify()


def test_p0_3b_the_checker_holds_155s_gift_moved_on_the_question(tmp_path, monkeypatch):
    monkeypatch.setattr(SIN, "QUESTION_GIFTS", False)  # 155: the wood moved on the question itself
    p = Play(tmp_path, 11, 0)
    line = "Would you like 2 wood?"
    gift, = of(p.say(line, _deal_read("gives", what="wood", count="2", quote=line)), "deal")
    assert p.faults == [] and not paid_violations(p.sim)
    monkeypatch.setattr(SIN, "QUESTION_GIFTS", True)
    assert any(v.startswith(f"event {gift.id}: a gift of wood to 0 read from a line put as a question")
               for v in paid_violations(p.sim))


@pytest.mark.parametrize("text,question", [("Would you like 2 wood?", True), ('Want some wood?"', True),
                                           ("Here, take 2 wood.", False), ("Take it?!", False), (None, False)])
def test_p0_3b_a_line_put_as_a_question(text, question):
    assert SIN.put_as_question(text) is question


# ---------------------------------------------------------------------------------------------------------------------
# P0-4 silence isn't refusal (test_relay's supply buy: a farmer comes to the player's crafter body for tools)
# ---------------------------------------------------------------------------------------------------------------------

def _supply(rest=False):
    sim = Sim(1, 100, StubMind())
    sim.state["stakes"]["relay"] = json.loads(json.dumps(RELAY))
    sim.run_until(TICKS_PER_DAY + 60)
    ag = sim.state["agents"]
    b = next(b for b in ag if b["role"] == "crafter" and not b["asleep"] and b["place"] not in (None, b["home"]))
    sim.step([{"kind": "possess", "agent": b["id"]}])
    if rest:
        sim.step([{"kind": "act", "action": "rest"}])
        while b["place"] is None or b["route"] is not None:
            sim.step([])
    a = next(a for a in ag if a["role"] == "farmer" and a["family"] != b["family"] and not a["asleep"])
    a["place"], a["route"] = b["place"], None
    a["inv"]["coin"], a["override"], a["intent"] = 50, None, None
    a["supplied"], a["trade_try"] = {"crafter": -1}, {}
    a.setdefault("suppliers", {})["crafter"] = b["id"]
    a.setdefault("supply_failed", {})["crafter"] = 0
    sim._trade_due(a)
    return sim, a, b


def _trade_receipts(sim, a, n0):
    return [e for e in sim.events[n0:] if e.kind == "receipt" and e.actor == a["id"] and e.data["action"] == "trade"]


def test_p0_4_an_ask_nobody_answered_lapses_no_answer_with_no_claim():
    sim, a, b = _supply()
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "wait"}])
    ask, = [e for e in sim.events[n0:] if e.kind == "ask" and e.actor == a["id"]]
    for k in range(ASK_WAIT_TICKS + 2):  # the player keeps acting, at nobody: the body isn't idle when the hour ends
        sim.step([{"kind": "act", "action": "wait"}] if k in (0, 3) else [])
    r, = _trade_receipts(sim, a, n0)
    assert r.data == {"action": "trade", "ok": False, "why": ST.NO_ANSWER, "to": b["id"]} and r.parents == [ask.parents[0], ask.id]
    assert r.tick == ask.tick + ASK_WAIT_TICKS and not a.get("claims")
    assert not any("turned" in x or "said no" in x for x in a["recent"])
    assert not claim_violations(sim, a)  # (the scene is set by hand, as test_relay's, so it isn't replayed)


def test_p0_4_an_answer_aimed_at_the_asker_still_declines():
    sim, a, b = _supply()
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "wait"}])
    sim.step([{"kind": "act", "action": "decline", "target": a["id"]}])
    r, = _trade_receipts(sim, a, n0)
    assert r.data["why"] == "refused" and [c["k"] for c in a["claims"]] == ["trade_refused"]
    assert not claim_violations(sim, a)


def test_p0_4_the_checker_holds_155s_refusal_by_an_act_at_nobody(monkeypatch):
    monkeypatch.setattr(SP, "ASKS_LAPSE", False)  # 155: any act declined every standing ask
    sim, a, b = _supply()
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "wait"}])
    sim.step([{"kind": "act", "action": "wait"}])
    r, = _trade_receipts(sim, a, n0)
    assert r.data["why"] == "refused" and [c["k"] for c in a["claims"]] == ["trade_refused"]
    assert not claim_violations(sim, a)
    monkeypatch.setattr(SP, "ASKS_LAPSE", True)
    assert any("a trade refused that no act or answer of the player's" in v for v in claim_violations(sim, a))


@pytest.mark.parametrize("waits", [True, False])
def test_p0_4_no_supply_ask_reaches_a_resting_body(monkeypatch, waits):
    monkeypatch.setattr(SE, "SUPPLY_WAITS", waits)
    sim, a, b = _supply(rest=True)
    assert b["activity"] == "rest"
    n0 = len(sim.events)
    for _ in range(4):
        sim.step([])
    assert bool([e for e in sim.events[n0:] if e.kind == "ask" and e.actor == a["id"]]) is not waits


# ---------------------------------------------------------------------------------------------------------------------
# P0-5 work where you stand (p2: `work` typed in the field walked a trader to the market)
# ---------------------------------------------------------------------------------------------------------------------

def _beside_a_tree(seed):
    sim = side_world(seed)
    me = one(sim, "trader")
    check = Checker(sim)
    for _ in range(48):
        assert check.step() == []
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    tree = trees(sim)[0]
    while tree["id"] not in view(sim, me["id"])["offer"].get("work_at", []):
        assert check.step([{"kind": "act", "action": "walk", "to": tree["at"]}]) == []
    return sim, check, me, tree


@pytest.mark.parametrize("seed", [5, 31])
def test_p0_5_work_beside_a_tree_is_work_there(seed):
    sim, check, me, tree = _beside_a_tree(seed)
    n0 = len(sim.events)
    assert check.step([{"kind": "act", "action": "work"}]) == []
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.actor == me["id"]]
    assert r.data == {"action": "work", "ok": True, "why": "started", "source": tree["id"], "kind": "tree",
                      "as": "work_at", "effort": r.data["effort"]}
    assert me["route"] is None and me["id"] in sim.working_at(tree)  # not off to the market
    for _ in range(6):
        assert check.step() == []
    assert not source_violations(sim) and not source_log_violations(sim.events)
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_p0_5_with_the_seam_off_work_walks_to_the_workplace_and_the_checker_holds_the_resolution(monkeypatch):
    sim, check, me, tree = _beside_a_tree(5)
    monkeypatch.setattr(SP, "WORK_HERE", False)
    n0 = len(sim.events)
    sim.step([{"kind": "act", "action": "work"}])
    r, = [e for e in sim.events[n0:] if e.kind == "receipt" and e.actor == me["id"]]
    assert "as" not in r.data and me["route"]["to"] == "market"
    monkeypatch.setattr(SP, "WORK_HERE", True)
    sim2, check2, me2, tree2 = _beside_a_tree(5)
    check2.step([{"kind": "act", "action": "work"}])
    assert not source_log_violations(sim2.events)
    monkeypatch.setattr(SP, "WORK_HERE", False)  # a work_at resolution in a world whose rule doesn't make one
    assert any("a `work` resolved as work_at" in v for v in source_log_violations(sim2.events))
