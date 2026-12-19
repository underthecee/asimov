"""Engine 157 (E2B), P1-2: two goods a side, coin a trade's listener adds, and later halves of the world's goods.

Plan 02 F22 (p1#857 → p1#860): "Would you take 4 coin and 1 food for it?" went unheld, as a deal reading held one good
a side and the prompt sent any mix to "something else". Now the reading names a second good of the speaker's own
(`plus_what`, `plus_count`; interpret.READ_PLUS), the act record holds it and an offers_trade's `price` is the coin
the listener adds (acts.DEAL_TWO_GOODS), so deal_sides gives two-key sides and the dialogue deal settles both goods in
one `deal`. An offer's promised part may count the world's goods (contracts.LATER_GOODS). Each seam set back to False
is Engine 156 again: the same line unheld, the reading out of form, a later half of wood refused.
"""
import dataclasses
import json

import pytest

from asiimov import acts, contracts, interpret, persist
from asiimov.acts import act_words, deal_sides, from_interpret
from asiimov.contracts import COUNTS, later_ok
from asiimov.interpret import NO_PLACE, interpret_prompt, interpret_read, interpret_schema
from asiimov.invariants import Checker, deal_violations, goods_violations, state_violations, wants_violations
from asiimov.minds import MindReply, MindRequest
from asiimov.replay import replay
from asiimov.sim_base import TICKS_PER_DAY
from asiimov.sim_talk import DEAL_MOVE
from asiimov.world import core_v2_stakes
from test_dialogue_deals import LEGACY_GOODS, DealMind, _deal_read, _meet, _say, _start_world

WHERE = interpret.places("Ann", "Bo")


def _plus_read(act, *, what, count, price=NO_PLACE, back_what=NO_PLACE, back_count=NO_PLACE, plus_what=NO_PLACE,
               plus_count=NO_PLACE, by=None, quote="deal"):
    by = by or ("listener" if act == "offers_buy" else "speaker")
    return {**_deal_read(act, by=by, what=what, count=count, price=price, back_what=back_what,
                         back_count=back_count, quote=quote), "plus_what": plus_what, "plus_count": plus_count}


# ---- the reading, the record, its words and its sides (pure)

def test_reading_takes_the_plus_fields_only_in_deal_mode_and_both_or_neither():
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1")
    assert interpret_read(read, WHERE, deals=True) == read
    assert interpret_read({k: v for k, v in read.items() if k != "plus_count"}, WHERE, deals=True) is None
    assert interpret_read(read, WHERE, deals=False) is None  # no deal fields asked, none taken
    assert interpret_read(read, WHERE, legacy=True, deals=True) is None
    plain = _deal_read("offers_buy", by="listener", what="tools", count="1", price="4")
    assert interpret_read(plain, WHERE, deals=True) == plain  # an older reading (a stub's, a log's) reads as before
    assert interpret_read({**read, "plus_what": "coin"}, WHERE, deals=True) is None  # coin is never the plus good


def test_reading_seam_off_is_156(monkeypatch):
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1")
    on = interpret_prompt("Ann", "Bo", "4 coin and 1 food for a tool?", [], [], "Day 1, 08:00", WHERE, 8, deals=True)
    assert '"plus_what":"food|wood|tools|hoe|axe|remedy|not said"' in on and "plus_count" in on
    assert 'use what="something else" only for a deal these fields can\'t hold' in on
    assert set(interpret_schema(WHERE, deals=True)["required"]) >= {"plus_what", "plus_count"}
    monkeypatch.setattr(interpret, "READ_PLUS", False)
    off = interpret_prompt("Ann", "Bo", "4 coin and 1 food for a tool?", [], [], "Day 1, 08:00", WHERE, 8, deals=True)
    assert "plus_what" not in off and "plus_count" not in off
    assert ' use offers_buy with what="something else";' in off and ", with no coin (" in off
    assert "plus_what" not in interpret_schema(WHERE, deals=True)["properties"]
    assert interpret_read(read, WHERE, deals=True) is None  # a reading with the fields is out of form, as in 156


@pytest.mark.parametrize("read, sides, words", [
    (_plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1"),
     ({"coin": 4, "food": 1}, {"tools": 1}), "Ann offers 4 coin and 1 food for 1 of your tools now."),
    (_plus_read("offers_sale", what="wood", count="2", price="5", plus_what="food", plus_count="1"),
     ({"wood": 2, "food": 1}, {"coin": 5}), "Ann offers to sell you 2 wood and 1 food now for 5 coin."),
    (_plus_read("offers_trade", what="wood", count="3", back_what="tools", back_count="1", price="3"),
     ({"wood": 3}, {"tools": 1, "coin": 3}), "Ann offers 3 wood for 1 of your tools and 3 of your coin now."),
    (_plus_read("offers_trade", what="wood", count="3", back_what="tools", back_count="1", price="2",
                plus_what="remedy", plus_count="1"),
     ({"wood": 3, "remedy": 1}, {"tools": 1, "coin": 2}),
     "Ann offers 3 wood and 1 remedy for 1 of your tools and 2 of your coin now."),
])
def test_two_goods_a_side_record_words_and_sides(read, sides, words):
    rec = from_interpret(read, "Ann", "Bo")
    assert rec is not None and acts.act_record(rec, "Ann", "Bo") == rec
    assert deal_sides(rec) == sides
    assert all(len(side) <= 2 for side in sides)
    assert act_words(rec, "Ann", "Bo") == words


@pytest.mark.parametrize("read", [
    _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="tools", plus_count="1"),  # the good again
    _plus_read("offers_trade", what="wood", count="1", back_what="tools", back_count="1", plus_what="tools",
               plus_count="1"),  # what it wants back
    _plus_read("offers_buy", what="tools", count="1", plus_what="food", plus_count="1"),  # a second good, no price said
    _plus_read("offers_sale", what="wood", count="1", price="3", plus_what="food"),  # half the pair
    {**_plus_read("gives", what="food", count="1", plus_what="wood", plus_count="1"), "act": "gives", "by": "speaker"},
])
def test_a_second_good_the_record_cant_hold_is_no_act(read):
    assert from_interpret(read, "Ann", "Bo") is None  # never the first good alone


def test_one_good_records_are_156s(monkeypatch):
    """A reading that names no second good fills the very record it did in 156 (no plus keys), seam on or off."""
    for read in (_plus_read("offers_buy", what="tools", count="1", price="4"),
                 _plus_read("offers_trade", what="wood", count="2", back_what="tools", back_count="1")):
        on = from_interpret(read, "Ann", "Bo")
        monkeypatch.setattr(acts, "DEAL_TWO_GOODS", False)
        monkeypatch.setattr(interpret, "READ_PLUS", False)
        bare = {k: v for k, v in read.items() if k not in interpret.PLUS_FIELDS}
        assert on == from_interpret(bare, "Ann", "Bo") and set(on) == set(acts.FIELDS)
        monkeypatch.undo()


def test_record_seam_off_holds_one_good(monkeypatch):
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1")
    rec = from_interpret(read, "Ann", "Bo")
    monkeypatch.setattr(acts, "DEAL_TWO_GOODS", False)
    assert from_interpret(read, "Ann", "Bo") is None
    assert acts.act_record(rec, "Ann", "Bo") is None and deal_sides(rec) is None
    trade = from_interpret(_plus_read("offers_trade", what="wood", count="3", back_what="tools", back_count="1",
                                      price="3"), "Ann", "Bo")
    assert trade is None  # coin on a trade was no record in 156


def test_later_part_may_count_the_worlds_goods(monkeypatch):
    goods = ("food", "coin", "wood", "tools")
    later = {"give": {}, "want": {"wood": 2}, "due": TICKS_PER_DAY + 108}
    assert later_ok(later, TICKS_PER_DAY, goods) and not later_ok(later, TICKS_PER_DAY)
    assert not later_ok({**later, "want": {"hoe": 1}}, TICKS_PER_DAY, goods)
    assert later_ok({**later, "want": {"food": 1}}, TICKS_PER_DAY, COUNTS)


# ---- played: a core-v2 world, the held farmer, a crafter (test_dialogue_deals' scene)

def _deal(tmp_path, monkeypatch, line, read, who="crafter"):
    yes = "Deal, then."
    mind = DealMind(interprets={line: read}, yesnos={yes: "yes"})
    run, sim, check, me, roles = _start_world(tmp_path, monkeypatch, mind)
    t = roles[who]
    _meet(sim, check, me, t)
    return run, sim, check, me, t, mind, yes


def test_four_coin_and_a_food_for_a_tool_is_one_deal(tmp_path, monkeypatch):
    """p1#857: "Would you take 4 coin and 1 food for it?" is held: one decision, one quote, one `deal` of both goods."""
    line = "Would you take 4 coin and 1 food for a tool?"
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1", quote=line)
    run, sim, check, me, t, mind, yes = _deal(tmp_path, monkeypatch, line, read)
    _say(check, t, line)
    m, = [e for e in sim.events if e.kind == "mind_interpret" and e.data.get("read", {}).get("quote") == line]
    assert m.data["act"]["plus_what"] == "food" and m.data["act"]["plus_count"] == "1"
    assert f"{me['name']} offers 4 coin and 1 food for 1 of your tools now." in mind.decides[-1].prompt
    assert check.step() == []
    quote, = [e for e in sim.events if e.kind == "ask" and e.data.get("action") == "deal_quote"]
    assert quote.data["gives"] == {"coin": 4, "food": 1} and quote.data["gets"] == {"tools": 1}
    before = {k: (me["inv"][k], t["inv"][k]) for k in ("coin", "food", "tools")}
    _say(check, t, yes)
    deal, = [e for e in sim.events if e.kind == "deal" and e.data.get("ok") and e.data.get("move") == DEAL_MOVE]
    assert deal.data["gives"] == {"coin": 4, "food": 1} and deal.data["gets"] == {"tools": 1}
    assert deal.parents[1] == quote.id and (deal.data["from"], deal.data["to"]) == (me["id"], t["id"])
    assert me["inv"]["coin"] == before["coin"][0] - 4 and me["inv"]["tools"] == before["tools"][0] + 1
    assert not deal_violations(sim.events) and not goods_violations(sim) and not state_violations(sim)
    for _ in range(3):
        assert check.step() == []
    run.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_trade_with_coin_the_listener_adds(tmp_path, monkeypatch):
    """ "My 2 wood for 1 tool plus 3 coin": the trade's price is the crafter's coin, beside the tool."""
    line = "My 2 wood for 1 tool plus 3 coin?"
    read = _plus_read("offers_trade", what="wood", count="2", back_what="tools", back_count="1", price="3", quote=line)
    run, sim, check, me, t, mind, yes = _deal(tmp_path, monkeypatch, line, read)
    _say(check, t, line)
    assert check.step() == []
    before = {k: (me["inv"][k], t["inv"][k]) for k in ("coin", "wood", "tools")}
    _say(check, t, yes)
    deal, = [e for e in sim.events if e.kind == "deal" and e.data.get("ok") and e.data.get("move") == DEAL_MOVE]
    assert deal.data["gives"] == {"wood": 2} and deal.data["gets"] == {"tools": 1, "coin": 3}
    assert me["inv"]["coin"] == before["coin"][0] + 3 and me["inv"]["tools"] == before["tools"][0] + 1
    assert me["inv"]["wood"] == before["wood"][0] - 2
    assert not deal_violations(sim.events) and not goods_violations(sim) and not state_violations(sim)
    for _ in range(3):
        assert check.step() == []


def test_seam_off_the_same_line_is_unheld_and_nothing_moves(tmp_path, monkeypatch):
    monkeypatch.setattr(acts, "DEAL_TWO_GOODS", False)
    line = "Would you take 4 coin and 1 food for a tool?"
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1", quote=line)
    run, sim, check, me, t, mind, yes = _deal(tmp_path, monkeypatch, line, read)
    inv = (dict(me["inv"]), dict(t["inv"]))
    _say(check, t, line)
    m, = [e for e in sim.events if e.kind == "mind_interpret" and e.data.get("read", {}).get("quote") == line]
    assert m.data["act"] == {}
    for _ in range(2):
        assert check.step() == []
    assert not [e for e in sim.events if e.kind == "ask" and e.data.get("action") == "deal_quote"]
    assert (me["inv"]["tools"], t["inv"]["tools"]) == (inv[0]["tools"], inv[1]["tools"])


def _schedule_run(path, line, read, yes, sched=None):
    mind = DealMind(interprets={line: read}, yesnos={yes: "yes"})
    return persist.start(str(path), 1, 25, mind, "id", days=3, player=sched,
                         **core_v2_stakes(living_who=3, talk_declare=False, **LEGACY_GOODS))


def test_two_good_deal_replays_and_resumes_byte_identical(tmp_path):
    line = "Would you take 4 coin and 1 food for a tool?"
    read = _plus_read("offers_buy", what="tools", count="1", price="4", plus_what="food", plus_count="1", quote=line)
    yes = "Deal, then."
    run1 = _schedule_run(tmp_path / "full", line, read, yes)
    run1.advance(48)
    sim1 = run1.sim
    agents = sim1.state["agents"]
    me = next(a for a in agents if a["role"] == "farmer" and not a["asleep"] and a["inv"]["coin"] >= 15
              and a["inv"]["food"] >= 2)
    crafter = next(a for a in agents if a["role"] == "crafter" and a["family"] != me["family"] and not a["asleep"]
                   and a["place"] == "workshop" and a["inv"]["tools"] >= 2)

    def adv(acts_list):
        t = sim1.state["tick"]
        run1.player[t] = acts_list
        run1.advance(t + 1)

    adv([{"kind": "possess", "agent": me["id"]}])
    while not sim1._near(me, crafter):
        if crafter["place"] is not None and (me["route"] is None or me["route"]["to"] != crafter["place"]):
            adv([{"kind": "act", "action": "go_to", "place": crafter["place"]}])
        else:
            adv([])
    adv([{"kind": "act", "action": "say", "target": crafter["id"], "text": line}])
    adv([])
    yes_tick = sim1.state["tick"]
    adv([{"kind": "act", "action": "say", "target": crafter["id"], "text": yes}])
    adv([])
    end_tick = sim1.state["tick"]
    assert [e for e in sim1.events if e.kind == "deal" and e.data.get("gives") == {"coin": 4, "food": 1}]
    sched = {k: list(v) for k, v in run1.player.items()}
    run1.finish()
    rep = replay(sim1.events)
    assert rep.state_hash() == sim1.state_hash()

    run2 = _schedule_run(tmp_path / "split", line, read, yes, sched=sched)
    run2.advance(yes_tick)
    run2._snapshot()

    class CrashOnYes(DealMind):
        def decide(self, req: MindRequest) -> MindReply:
            if req.kind == "yesno":
                raise RuntimeError("interrupted two-good deal")
            return super().decide(req)

    run2.sim.mind = CrashOnYes(interprets={line: read}, yesnos={yes: "yes"})
    with pytest.raises(RuntimeError, match="interrupted two-good deal"):
        run2.advance(yes_tick + 1)
    run2.log.close()
    resumed = persist.resume(str(tmp_path / "split"), DealMind(interprets={line: read}, yesnos={yes: "yes"}))
    resumed.advance(end_tick)
    resumed.finish()
    assert (tmp_path / "full" / "events.jsonl").read_bytes() == (tmp_path / "split" / "events.jsonl").read_bytes()
    assert resumed.sim.state_hash() == sim1.state_hash()


def test_offer_act_with_a_later_half_of_wood(tmp_path, monkeypatch):
    """The keyed offer (the client's Trade panel) may promise a good for later: a tool now for 1 wood by dusk is
    put, answered and booked as contract-1 books any promise, a `hand` clause of wood. 156 refused the act outright.
    Every tick is Checker-clean: its contract-state check reads an open clause's counts as LATER_GOODS has them."""
    mind = DealMind()
    run, sim, check, me, roles = _start_world(tmp_path, monkeypatch, mind)
    t = roles["crafter"]
    _meet(sim, check, me, t)
    day = sim.state["tick"] // TICKS_PER_DAY
    later = {"give": {"wood": 1}, "want": {}, "due": day * TICKS_PER_DAY + 108}
    act = {"kind": "act", "action": "offer", "target": t["id"], "give": {}, "want": {"tools": 1}, "later": later}
    monkeypatch.setattr(contracts, "LATER_GOODS", False)  # 156: a later part of food and coin only
    with pytest.raises(ValueError, match="later goes only on an offer"):
        sim._player(dict(act))
    monkeypatch.setattr(contracts, "LATER_GOODS", True)
    n = len(sim.events)
    assert check.step([act]) == []
    assert check.step() == []
    offered, = [e for e in sim.events[n:] if e.kind == "offered"]
    assert offered.data["later"] == later
    booked, = [e for e in sim.events[n:] if e.kind == "contract"]  # its yes: the wood is the player's word, by dusk
    clause, = [c for c in booked.data["clauses"] if c["state"] == "open"]
    assert clause == {"by": me["id"], "to": t["id"], "kind": "hand", "what": {"wood": 1}, "due": later["due"],
                      "state": "open", "event": None}
    assert not deal_violations(sim.events) and not goods_violations(sim)
    wood, n = (me["inv"]["wood"], t["inv"]["wood"]), len(sim.events)
    assert check.step([{"kind": "act", "action": "offer", "target": t["id"], "give": {"wood": 1}, "want": {}}]) == []
    # (handed over)
    kept, = [e for e in sim.events[n:] if e.kind == "kept"]  # 155's covered handover keeps a good's word too
    assert kept.data == {"contract": booked.id, "clause": 0, "to": t["id"], "gives": {"wood": 1}}
    assert (me["inv"]["wood"], t["inv"]["wood"]) == (wood[0] - 1, wood[1] + 1) and sim._contract(booked.id) is None
    assert not deal_violations(sim.events) and not goods_violations(sim)


# ---- F3b (aim_trade): an intention to sell or buy a good ends once that good has moved between the two

def _trade_world(tmp_path, monkeypatch, mind, aim_trade=True):
    """Seed 4, 25 villagers, core v2 with every household's adult living (living_who=25), and (unless asked
    otherwise) the living stake's aim_trade row, which E2A's flag plumbing records; here it is set where
    persist.start makes the stake. The crafter (1, living) is at its workshop with 2 hoes; the body is a farmer."""
    from asiimov import sim_living as SL
    real = SL.living_stake
    monkeypatch.setattr(persist, "living_stake", lambda *a, **k: real(*a, **{**k, "aim_trade": aim_trade}))
    run = persist.start(str(tmp_path), 4, 25, mind, "id", days=3, **core_v2_stakes(living_who=25))
    sim, check = run.sim, Checker(run.sim)
    for _ in range(48):
        assert check.step() == []
    agents = sim.state["agents"]
    crafter = agents[1]
    assert crafter["role"] == "crafter" and crafter["inv"]["hoe"] == 2 and sim._wanting(crafter)
    me = next(a for a in agents if a["role"] == "farmer" and a["family"] != crafter["family"] and not a["asleep"]
              and a["inv"]["coin"] >= 10)
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    _meet(sim, check, me, crafter)
    return run, sim, check, me, crafter


class AimMind(DealMind):
    """DealMind whose first answer offered a trade on its agenda sets an intention on it (aim_on: that trade)."""

    def __init__(self, aim="sell them a hoe", **kw):
        super().__init__(**kw)
        self.aim, self.set_on, self.agendas = aim, None, []

    def decide(self, req):
        rep = super().decide(req)
        if req.kind == "answer" and req.view.get("agenda") is not None:
            self.agendas.append(dict(req.view["agenda"]))
            trades = [s for s in req.view["agenda"] if s.startswith("selling ")]
            if trades and self.set_on is None:
                self.set_on = trades[0]
                out = {**json.loads(rep.raw_output), "aim": self.aim, "aim_on": trades[0]}
                return MindReply(json.dumps(out, sort_keys=True), rep.model, rep.sampling, rep.finish_reason)
        return rep


def test_aim_trade_rides_aim_on_and_says_its_sides():
    from asiimov import sim_living as SL
    assert SL.living_check({**SL.living_stake({"agents": []}, 1, triggers="wants", aim_on=True, aim_trade=True)}) is None
    assert "aim_trade requires aim_on" in SL.living_check(
        {**SL.living_stake({"agents": []}, 1, triggers="wants"), "aim_trade": 1})
    assert "aim_trade" not in SL.living_stake({"agents": []}, 1, triggers="wants", aim_on=False, aim_trade=True)
    assert SL.trade_said("sell:hoe", "Ari") == "selling Ari hoes" and SL.trade_said("buy:wood", "Ari") == "buying wood from Ari"
    assert SL.trade_side("buy:wood") == ("buy", "wood") and SL.trade_side("mine") is None
    goods = SL.aim_on_line(["what I owe Ari"])
    assert goods == ("- aim_on: if that aim is about what is owed between you and them, which side it is about; else "
                     "none. Once nothing is owed on that side, the aim ends.")  # 156's line, with no trade offered
    assert SL.aim_on_line(["selling Ari hoes"]).endswith(SL.TRADE_TAIL)
    assert SL.aim_on_line(["what I owe Ari", "selling Ari hoes"]) == goods + SL.TRADE_TAIL


def test_a_sale_ends_the_intention_to_sell(tmp_path, monkeypatch):
    """Plan 02 P1-3d (p1's three hoe pitches): the crafter means to sell the farmer a hoe, the farmer buys one, and
    that intention ends "settled" at the tick's end, citing the sale, with a note: no fourth pitch."""
    line, yes = "I'll buy a hoe for 5 coin.", "Deal, then."
    read = _plus_read("offers_buy", what="hoe", count="1", price="5", quote=line)
    mind = AimMind(interprets={line: read}, yesnos={yes: "yes"})
    run, sim, check, me, crafter = _trade_world(tmp_path, monkeypatch, mind)
    assert check.step([{"kind": "act", "action": "say", "target": crafter["id"], "text": "Good morning."}]) == []
    for _ in range(3):
        assert check.step() == []  # lane I: the Checker re-derives the trade side from the log (wants_violations)
    said = f"selling {me['name']} hoes"
    assert mind.set_on == said and any(said in ag for ag in mind.agendas)
    aim, = [x for x in crafter["life"]["aims"] if x["who"] == me["id"]]
    assert aim["on"] == "sell:hoe" and aim["do"] == "sell them a hoe"
    assert check.step([{"kind": "act", "action": "say", "target": crafter["id"], "text": line}]) == []
    assert check.step() == []
    assert check.step([{"kind": "act", "action": "say", "target": crafter["id"], "text": yes}]) == []
    deal, = [e for e in sim.events if e.kind == "deal" and e.data.get("ok") and e.data.get("move") == DEAL_MOVE]
    assert deal.data["gets"] == {"hoe": 1}
    end, = [e for e in sim.events if e.kind == "life" and "aim_end" in e.data and e.actor == crafter["id"]]
    assert end.data["aim_end"] == {"who": me["id"], "why": "settled", "set": aim["event"], "on": "sell:hoe"}
    assert end.parents == [deal.id] and end.tick == deal.tick
    assert f"I sold {me['name']} 1 hoe; I no longer mean to: sell them a hoe" in " ".join(crafter["recent"])
    assert not [x for x in crafter["life"]["aims"] if x["who"] == me["id"]]
    for _ in range(2):
        assert check.step() == []
    assert wants_violations(sim) == []  # and read from the log's start
    cut = sim.events.copy()  # an end that cites no move of the good is no settling the log gives
    sim.events[end.id] = dataclasses.replace(end, parents=[aim["event"]])
    assert any(f"event {end.id}: an intention ended" in v for v in wants_violations(sim))
    sim.events[:] = cut
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_without_the_row_no_trade_is_offered(tmp_path, monkeypatch):
    mind = AimMind()
    run, sim, check, me, crafter = _trade_world(tmp_path, monkeypatch, mind, aim_trade=False)
    assert "aim_trade" not in sim.state["stakes"]["living"]
    assert not any(k.startswith(("selling ", "buying ")) for k in sim._aim_sides(crafter, {me["name"]: me["id"]}))
