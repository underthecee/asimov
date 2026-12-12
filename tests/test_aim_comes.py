"""aim_comes (Core 1; Steering 2026-12-12 00:04Z, plan/three-cores-steering.md point 3b): aim_on extends to comes. Under
the living stake's triggers "wants" with aim_on's row and aim_comes' (both on aim_on's key), where the ledger holds an
open promise to come between a wanting villager and someone it may name, its turn also offers "my promise to come to
NAME" or "NAME's promise to come to me". An intention on such a side ends "settled" at the tick's end once no promise
to come is open that way, kept or broken, citing the `kept` or `breach` that ended the last of them, and its holder's
day says so. Paid run 2: in the arm with `cause`, 16 of 26 comes kept left a meeting intention open an hour or more,
22 of 44 written by the turn that asked about the come (results/raw/mind/paid-run-2/README.md). A world with aim_on's
row alone (engine 124's) offers no promise to come and reads as before."""
import dataclasses
import json

import pytest

from asiimov import sim as S
from asiimov.claims import COME
from asiimov.invariants import Checker, wants_violations
from asiimov.llm import schema_for
from asiimov.minds import MindReply
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_living import (COME_MINE, COME_THEIRS, LIVING_AIM_COMES, LIVING_AIM_ON, aim_on_line, come_said, how,
                                living_check, living_stake)
from test_contracts import stakes
from test_plans import Plans
from test_talk1 import hold

AIM = "meet them as promised"


class Meeting(Plans):
    """Plans' stub (the villager says yes to the body's line and the reading reads it, place and time), whose chosen
    villager's turns, offered a promise to come with the body, set an intention on it and say `keep`."""

    def __init__(self, keep="yes", **kw):
        super().__init__(**kw)
        self.keep, self.who, self.body, self.pick = keep, None, None, "mine"

    def decide(self, req):
        reply = super().decide(req)
        if req.kind != "turn" or req.agent_id != self.who:
            return reply
        out = json.loads(reply.raw_output)
        offered = req.view["life"].get("aim_on") or []
        side = f"my promise to come to {self.body}" if self.pick == "mine" else f"{self.body}'s promise to come to me"
        if side in offered:
            out.update({"aim_who": self.body, "aim": AIM, "aim_on": side})
        if req.view["life"].get("kind") == "promise":
            out["keep"] = self.keep
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")


def meeting(keep="yes", comes=True, mine=0, seed=5):
    """A world with promises to come (vows, plans, `cause`) and the layer under "wants" with aim_on's key, at midday: an
    awake adult body possessed and a villager of another family held beside it, which the mind scripts. `comes`: with
    aim_comes' row (False: engine 124's row alone); `mine`: the body's line makes it a meeting, its half too."""
    mind = Meeting(keep)
    pop = generate_population(seed, 40)
    living = living_stake(pop, seed, 0, "wants", aim_on=True)
    if not comes:
        living.pop("aim_comes")
    pop["stakes"] = {**stakes(propose=1, vows=1, plans=1, cause=1, **({"plans_mine": 1} if mine else {})),
                     "meet": dict(S.MEET), "living": living}
    pop["stakes"]["relay"]["come"] = dict(COME)
    sim = Sim(seed, 40, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    ag = sim.state["agents"]
    me = next(a for a in ag if not a["asleep"] and a["place"] is not None and a["sleep_tick"] > sim.state["tick"] + 40
              and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in ag if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"] and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    mind.who, mind.body = t["id"], me["name"]
    return sim, me, t, mind


def until(sim, check, done, most=400):
    """Step, every invariant holding, until `done(events since)` or `most` ticks. Returns the events since."""
    n = len(sim.events)
    for _ in range(most):
        bad = check.step([])
        assert bad == [], bad
        if done(sim.events[n:]):
            break
    return sim.events[n:]


def promised(sim, me, t):
    """The body says the plans line; the villager says yes; the reading books its promise to come. Then let go."""
    check, n = Checker(sim), len(sim.events)
    bad = check.step([{"kind": "act", "action": "say", "target": t["id"], "text": sim.mind.line}])
    assert bad == [], bad
    evs = sim.events[n:] + until(sim, check, lambda ev: any(e.kind == "contract" for e in ev), 6)
    con = next(e for e in evs if e.kind == "contract")
    t["override"] = None
    return check, con


def test_the_row_rides_aim_ons_key_and_is_checked():
    pop = generate_population(3, 20)
    on = living_stake(pop, 3, 0, "wants", aim_on=True)
    assert on["aim_on"] == 1 and on["aim_comes"] == 1 and living_check(on) is None
    old = {k: v for k, v in on.items() if k != "aim_comes"}  # engine 124's row
    assert living_check(old) is None
    assert living_check({k: v for k, v in on.items() if k != "aim_on"}) is not None, "only with aim_on's"
    assert living_check({**on, "aim_comes": 2}) is not None
    assert "aim_comes" not in living_stake(pop, 3, 0, "wants") and set(LIVING_AIM_COMES) == {"aim_comes"}
    assert set(LIVING_AIM_ON) == {"aim_on"}


def test_the_line_is_aim_ons_where_only_goods_are_offered():
    goods = ["what I owe Rine Tal", "what Ola Ben owes me"]
    assert aim_on_line(goods) == ("- aim_on: if that aim is about what is owed between you and them, which side it "
                                  "is about; else none. Once nothing is owed on that side, the aim ends.")
    assert come_said(COME_MINE, "Rine Tal") == "my promise to come to Rine Tal"
    assert come_said(COME_THEIRS, "Ola Ben") == "Ola Ben's promise to come to me"
    comes = how("turn", False, True, False, ["my promise to come to Rine Tal"])
    assert '"aim_on":"my promise to come to Rine Tal|none"' in comes
    assert ("- aim_on: if that aim is about a promise to come between you and them, which one it is about; else none. "
            "Once that promise is over, kept or broken, the aim ends.") in comes
    both = how("turn", False, True, False, [goods[0], "Ola Ben's promise to come to me"])
    assert ("- aim_on: if that aim is about what is owed between you and them, or about a promise to come between "
            "you, which one it is about; else none. Once nothing is owed on that side, or that promise is over, kept "
            "or broken, the aim ends.") in both


@pytest.mark.parametrize("keep", ["yes", "no"])
def test_an_intention_on_a_promise_to_come_ends_once_it_is_kept_or_broken(keep):
    sim, me, t, mind = meeting(keep)
    check, con = promised(sim, me, t)
    (c,) = con.data["clauses"]
    assert (c["by"], c["to"], c["kind"]) == (t["id"], me["id"], "come")
    evs = until(sim, check, lambda ev: any(e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data
                                           for e in ev), 400)
    ev = sim.events
    side = f"my promise to come to {me['name']}"
    turns = [r for r in mind.of("turn", t["id"]) if side in (r.view["life"].get("aim_on") or [])]
    assert turns, "its turn offered its promise to come"
    for r in turns:
        assert schema_for(r)["properties"]["aim_on"]["enum"][-1] == "none" and side in r.prompt
        assert "about a promise to come between you" in r.prompt
    (aim,) = [e for e in ev if e.kind == "life" and e.actor == t["id"] and (e.data.get("aim") or {}).get("on") == COME_MINE]
    assert aim.data["aim"] == {"who": me["id"], "do": AIM, "since": aim.tick, "on": COME_MINE}
    assert ev[aim.parents[0]].kind == "mind_turn"
    end = next(e for e in evs if e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data)
    closer = ev[end.parents[0]]
    assert end.data["aim_end"] == {"who": me["id"], "why": "settled", "set": aim.id, "on": COME_MINE}
    assert closer.kind == ("kept" if keep == "yes" else "breach") and closer.actor == t["id"]
    assert (closer.data["contract"], closer.data["to"]) == (con.id, me["id"]) and end.tick == closer.tick
    assert f"my promise to come to {me['name']} is over; I no longer mean to: {AIM}" in " ".join(t["recent"])
    assert t["life"]["aims"] == []
    assert not [e for e in sim.events[end.id:] if e.kind == "trigger" and e.actor == t["id"]
                and e.data.get("when") == "aim" and e.data.get("who") == me["id"]], "it wakes its holder no more"


@pytest.mark.parametrize("keep", ["yes", "no"])
def test_a_meeting_offers_both_halves_and_an_intention_on_the_bodys_ends_with_it(keep):
    """The body's half of a meeting is judged by what the villager saw (Contracts._mine_after), and the body stays away.
    Where the villager came and waited alone, the body's word is broken. Where it never came, the body's half falls away
    with that breach (void, no event of its own), and the intention on it ends citing the villager's breach."""
    sim, me, t, mind = meeting(keep, mine=1)
    mind.line, mind.pick = "Meet me in the woods at dusk.", "theirs"
    check, con = promised(sim, me, t)
    assert {(c["by"], c["to"]) for c in con.data["clauses"]} == {(t["id"], me["id"]), (me["id"], t["id"])}
    evs = until(sim, check, lambda ev: any(e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data
                                           for e in ev), 400)
    offered = {x for r in mind.of("turn", t["id"]) for x in r.view["life"].get("aim_on") or []}
    assert {f"my promise to come to {me['name']}", f"{me['name']}'s promise to come to me"} <= offered
    ev = sim.events
    (aim,) = [e for e in ev if e.kind == "life" and e.actor == t["id"] and (e.data.get("aim") or {}).get("on") == COME_THEIRS]
    end = next(e for e in evs if e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data)
    assert end.data["aim_end"] == {"who": me["id"], "why": "settled", "set": aim.id, "on": COME_THEIRS}
    closer = ev[end.parents[0]]
    assert closer.kind == "breach" and closer.data["contract"] == con.id and end.tick == closer.tick
    assert closer.actor == (me["id"] if keep == "yes" else t["id"])
    mine = [e for e in ev if e.kind in ("kept", "breach") and e.actor == me["id"] and e.data["contract"] == con.id]
    assert len(mine) == (1 if keep == "yes" else 0), "void: the body's half has no event of its own"
    assert f"{me['name']}'s promise to come to me is over; I no longer mean to: {AIM}" in " ".join(t["recent"])
    assert t["life"]["aims"] == [] and wants_violations(sim) == []


def test_engine_124s_row_offers_no_promise_to_come():
    sim, me, t, mind = meeting(comes=False)
    check, con = promised(sim, me, t)
    until(sim, check, lambda ev: any(e.kind in ("kept", "breach") and e.actor == t["id"] for e in ev), 400)
    for r in mind.reqs:
        if r.kind == "turn":
            assert not any("promise to come" in x for x in r.view["life"].get("aim_on") or [])
            assert "promise to come between you" not in r.prompt
    assert not [e for e in sim.events if e.kind == "life" and (e.data.get("aim") or {}).get("on") in (COME_MINE, COME_THEIRS)]


def test_the_checker_holds_a_promise_to_come_to_the_log():
    sim, me, t, mind = meeting()
    check, con = promised(sim, me, t)
    until(sim, check, lambda ev: any(e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data for e in ev), 400)
    ev = list(sim.events)
    aim = next(e for e in ev if e.kind == "life" and e.actor == t["id"] and (e.data.get("aim") or {}).get("on") == COME_MINE)
    end = next(e for e in ev if e.kind == "life" and e.actor == t["id"] and "aim_end" in e.data)
    assert wants_violations(sim) == []

    def bad(events):
        sim.events = events
        try:
            return wants_violations(sim)
        finally:
            sim.events = ev
    # an intention named on a promise to come the log doesn't hold (the body's to it: none was made)
    turned = dataclasses.replace(aim, data={"aim": {**aim.data["aim"], "on": COME_THEIRS}})
    assert any(f"event {aim.id}: an intention" in x for x in bad(ev[:aim.id] + [turned] + ev[aim.id + 1:]))
    # settled citing anything but what ended the promise
    wrong = dataclasses.replace(end, parents=[aim.id])
    assert any(f"event {end.id}: an intention ended" in x for x in bad(ev[:end.id] + [wrong] + ev[end.id + 1:]))
