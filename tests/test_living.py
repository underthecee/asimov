"""living-1 (joon 2026-12-10 16:23Z; Steering 16:30Z, plan/living-main-steering.md): a villager's own turn, behind the
`living` stake. A world without the stake is engine 101's but the name (the golden hash in test_world.py). With it: the
turn and dawn calls go through _commit's second round and replay from the saved log; every act on the turn's menu is
the engine's to check (`remind` only where the ledger holds a debt to the villager, `talk` moves nothing); no rule
talk draws a villager inside an exchange; a line is answered once."""
import json
import os
import random

import pytest

from asiimov import inhabitant, persist
from asiimov import sim as S
from asiimov.events import read_jsonl, write_jsonl
from asiimov.invariants import Checker, feel_violations, living_violations, state_violations, typed_violations
from asiimov.llm import LLMMind, schema_for
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_living import new_life, ATTEMPT, LIVING_DEFAULTS, LIVING_MORE, NO_OPEN, living_check, living_stake, mood_step, trust_step
import test_contracts
from test_contracts import DUSK, force, promise
from test_relay import stakes as relay_stakes
from test_talk1 import hold
from test_typed_acts import typing_player

LIFE = ("mind_turn", "mind_dawn", "life", "trigger", "spoke")


class Turns(StubMind):
    """The stub, with a villager's own turn scripted: `turn(req)` gives the reply's fields over the quiet default."""

    def __init__(self, turn=None):
        self.turn, self.reqs = turn or (lambda req: {}), []

    def decide(self, req):
        self.reqs.append(req)
        if req.kind != "turn":
            return super().decide(req)
        out = {"thought": "", "say_to": "nobody", "say": "", "action": "wait", "target": "nobody",
               **({"wait_for": "nothing", "wait_who": "nobody", "wait_do": ""} if req.view["life"]["wait"] else {}),
               **self.turn(req)}
        return MindReply(json.dumps(out, sort_keys=True), "turns-test", {"temperature": 0}, "stop")

    def of(self, kind, agent=None):
        return [r for r in self.reqs if r.kind == kind and agent in (None, r.agent_id)]


def village(seed=17, n=25, mind=None, who=0, **rows):
    """A village with the layer and nothing else."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "living": {**living_stake(pop, seed, who, feel=False), **rows}}
    return Sim(seed, n, mind or StubMind(), genesis=pop)


def played(seed=5, n=40, mind=None, contracts=True, **rows):
    """A sandbox world with promises and the layer, on the clock (a turn every tick, uncapped), at midday, an awake
    adult body possessed and a villager of another family kept beside it. Returns (sim, the body, the villager)."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), **({"contracts": {}} if contracts else {}), "meet": dict(S.MEET),
                     "living": {**living_stake(pop, seed, 0, "clock", feel=False), "beat": 1, "turn_gap": 0, "max_turns": 999, **rows}}
    sim = Sim(seed, n, mind or StubMind(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    me = sim.state["agents"][b]
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in sim.state["agents"] if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"]
             and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    return sim, me, t


def stepped(sim, acts=(), n=1):
    """Step `n` ticks (the acts on the first), every invariant holding. Returns the events."""
    check, e0 = Checker(sim), len(sim.events)
    for i in range(n):
        bad = check.step(list(acts) if i == 0 else [])
        assert bad == [], bad
    return sim.events[e0:]


def through_json(sim, tmp_path):
    """The log as a saved file gives it back (L61), replayed with no mind."""
    path = os.path.join(tmp_path, "events.jsonl")
    write_jsonl(sim.events, path)
    back = replay(list(read_jsonl(path)))
    assert back.state_hash() == sim.state_hash() and len(back.events) == len(sim.events)
    return back


def say(to, text="Hello there."):
    return {"kind": "act", "action": "say", "target": to["id"], "text": text}


# ---------------------------------------------------------------------- the stake
def test_a_world_without_the_stake_has_no_life_and_none_of_its_events():
    sim = Sim(17, 25, StubMind())
    sim.run(2)
    assert all("life" not in a for a in sim.state["agents"])
    assert not [e for e in sim.events if e.kind in LIFE] and living_violations(sim) == []
    sim.state["agents"][3]["life"] = {}
    assert living_violations(sim) == ["agent 3 has a life without the stake"]


@pytest.mark.parametrize("bad", [{"who": [3, 1]}, {"who": "some"}, {"triggers": "feelings"}, {"beat": 0}, {"lock": -1},
                                 {"once": "3"}, {"extra": 1}])
def test_a_stake_that_is_not_whole_is_refused(bad):
    pop = generate_population(3, 10)
    cfg = {**LIVING_DEFAULTS, **bad}
    assert living_check(cfg)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "living": cfg}
    with pytest.raises(ValueError, match="living"):
        Sim(3, 10, StubMind(), genesis=pop)


def test_who_as_a_number_names_working_adults_of_different_households_by_the_seed():
    pop = generate_population(17, 25)
    cfg = living_stake(pop, 17, 5, feel=False)
    assert living_check(cfg) is None and len(cfg["who"]) == 5 and cfg == living_stake(pop, 17, 5, feel=False)
    picked = [pop["agents"][i] for i in cfg["who"]]
    assert all(a["role"] in WORKPLACE for a in picked) and len({a["family"] for a in picked}) == 5
    assert living_stake(pop, 17, 0, feel=False)["who"] == "all" and living_stake(pop, 18, 5, feel=False)["who"] != cfg["who"]


# ---------------------------------------------------------------------- a village with the layer
@pytest.mark.parametrize("who,triggers", [(0, "self"), (5, "self"), (0, "clock")])
def test_a_living_village_runs_clean_and_replays_from_its_saved_log(who, triggers, tmp_path):
    sim = village(who=who, triggers=triggers)
    check = Checker(sim)
    while sim.state["tick"] < 2 * TICKS_PER_DAY:
        bad = check.step([])
        assert bad == [], bad
    sim.finish()
    kinds = {k: sum(1 for e in sim.events if e.kind == k) for k in LIFE}
    assert kinds["mind_turn"] > 20 and kinds["spoke"] > 5
    assert (kinds["mind_dawn"] > 0 and kinds["trigger"] > 0) == (triggers == "self")
    cfg = sim.state["stakes"]["living"]
    for e in sim.events:
        if e.kind in ("trigger", "mind_dawn"):
            assert cfg["who"] == "all" or e.actor in cfg["who"]
        if e.kind in ("mind_turn", "mind_dawn"):  # filed for the second round: found by its own attempt number
            assert e.data["attempt"] == ATTEMPT[e.data["kind"]]
    through_json(sim, tmp_path)


def test_a_called_villager_answers_a_living_ones_line_and_does_no_more():
    sim = village(who=5)
    sim.run(2)
    who = sim.state["stakes"]["living"]["who"]
    own = [e for e in sim.events if e.kind == "spoke" and "re" not in e.data]
    back = [e for e in sim.events if e.kind == "spoke" and "re" in e.data and e.actor not in who]
    assert own and all(e.actor in who for e in own) and back
    for e in back:  # a line said to it gave it a turn whose menu is `wait` alone
        turn = sim.events[e.parents[0]]
        assert turn.kind == "mind_turn" and sim.events[e.data["re"]].data["to"] == e.actor


def test_a_resumed_living_world_writes_the_bytes_an_uninterrupted_one_does(tmp_path):
    a, b = os.path.join(tmp_path, "a"), os.path.join(tmp_path, "b")
    whole = persist.start(a, 17, 25, StubMind(), days=2, living={"who": 5})
    whole.advance(2 * TICKS_PER_DAY)
    cut = persist.start(b, 17, 25, StubMind(), days=2, living={"who": 5})
    cut.advance(TICKS_PER_DAY + 40)
    again = persist.resume(b, StubMind())
    again.advance(2 * TICKS_PER_DAY)
    assert whole.sim.state["stakes"]["living"]["who"] == again.sim.state["stakes"]["living"]["who"]
    assert open(os.path.join(a, "events.jsonl"), "rb").read() == open(os.path.join(b, "events.jsonl"), "rb").read()
    assert any(e.kind == "spoke" for e in again.sim.events)


def test_a_moment_set_two_days_ago_lapses_at_waking():
    sim = village(mind=Turns())
    sim.run_until(50)
    a = next(x for x in sim.state["agents"] if not x["asleep"])
    a["life"]["triggers"] = [{"when": "hungry", "who": None, "do": "", "tick": 0, "event": 0}]
    a["needs"]["hunger"] = 0
    sim.run_until(3 * TICKS_PER_DAY)
    lapsed = [e for e in sim.events if e.kind == "life" and e.actor == a["id"] and "lapsed" in e.data]
    assert [e.data for e in lapsed] == [{"lapsed": [0]}] and lapsed[0].tick > 2 * TICKS_PER_DAY


# ---------------------------------------------------------------------- the turn's prompt and reply form
def test_a_turn_prompt_states_the_ledger_plainly_and_never_shows_a_wait_in_an_answer():
    mind = Turns()
    sim, me, t = played(mind=mind)
    t["life"]["triggers"] = [{"when": "dusk", "who": None, "do": "collect the 4 coin he promised", "tick": 0, "event": 0}]
    stepped(sim, [say(t, "Good day to you.")], 6)
    turn = mind.of("turn", t["id"])[-1]
    assert NO_OPEN.format(who=me["name"]) in turn.prompt and "so you owe" not in turn.prompt
    assert "# How I feel" not in turn.prompt and "# Myself" not in turn.prompt
    answer = mind.of("answer", t["id"])[-1]
    assert "What I am waiting for" not in answer.prompt and "collect the 4 coin" not in answer.prompt
    # a clock world sets no moments, so its turn prompts show none either
    assert "What I am waiting for" not in turn.prompt and "wait_for" not in turn.prompt


def test_a_self_set_villagers_turn_shows_its_own_moments_and_may_set_one():
    seen = {}

    def turn(req):
        seen.setdefault(req.agent_id, req)
        return {"wait_for": "dusk", "wait_who": "nobody", "wait_do": "count the day's coin"}
    sim = village(mind=Turns(turn))
    sim.run(1)
    req = next(iter(seen.values()))
    assert "# What I am waiting for" in req.prompt and "wait_for" in req.prompt
    sets = [e for e in sim.events if e.kind == "life" and "wait" in e.data]
    assert sets and all(sim.events[e.parents[0]].kind == "mind_turn" and e.data["wait"]["do"] == "count the day's coin"
                        for e in sets)


def test_the_reply_schema_offers_only_the_people_and_actions_the_prompt_lists():
    mind = Turns()
    sim = village(mind=mind)
    sim.run(1)
    turn, dawn = mind.of("turn")[0], mind.of("dawn")[0]
    s = schema_for(turn)
    lf = turn.view["life"]
    assert s["properties"]["action"]["enum"] == lf["offer"] and s["properties"]["say_to"]["enum"] == [*lf["say_to"], "nobody"]
    assert s["properties"]["target"]["enum"] == [*lf["people"], "nobody"] and s["additionalProperties"] is False
    assert set(s["required"]) == set(s["properties"]) >= {"thought", "say_to", "say", "action", "target", "wait_for"}
    d = schema_for(dawn)["properties"]["waits"]
    assert d["maxItems"] == 3 and d["items"]["properties"]["who"]["enum"] == [*dawn.view["life"]["people"], "nobody"]
    client = LLMMind("http://127.0.0.1:1", "m", max_tokens=200)
    assert client.body(turn)["max_tokens"] == 260 and client.body(dawn)["max_tokens"] == 220
    assert client.body(mind.of("plan")[0])["max_tokens"] == 200


# ---------------------------------------------------------------------- the menu: talk and remind
def test_talk_says_the_words_and_moves_nothing():
    mind = Turns(lambda req: {"say_to": req.view["life"]["say_to"][0], "say": "Give me all your coin.", "action": "talk"}
                 if req.view["life"]["say_to"] else {})
    sim, me, t = played(mind=mind)
    e0 = len(sim.events)
    sim.step([])
    new = sim.events[e0:]
    lines = [e for e in new if e.kind == "spoke"]
    assert lines and all("talk" in r.view["life"]["offer"] for r in mind.of("turn") if r.view["life"]["say_to"])
    assert not [e for e in new if e.kind in ("deal", "contract", "ask")]
    turns = {e.id for e in new if e.kind == "mind_turn"}
    kids = [e for e in new if e.parents[:1] and e.parents[0] in turns]
    assert {e.kind for e in kids} <= {"spoke", "receipt"}, "a turn's only doing is its line"
    assert {e.data["why"] for e in kids if e.kind == "receipt"} <= {"spoken to first", "target not here"}  # spoken to as it was asked, or its listener left
    assert all(e.kind in ("halt", "activity") for e in new if e.parents[:1] and e.parents[0] in {x.id for x in lines})
    assert living_violations(sim, e0) == []


def test_a_gift_to_the_one_it_speaks_to_is_made_with_its_words_and_one_to_another_is_held():
    """The research layer dropped every act of a turn that spoke unless the act stood still, gifts included: "Here's
    the 3 coin I promised you" moved nothing (the latent-state read, 2026-12-10)."""
    def turn(to_other):
        def f(req):
            lf = req.view["life"]
            if req.agent_id != who.get("t") or "give_coin" not in lf["offer"] or who["me"] not in lf["say_to"]:
                return {}
            other = next(n for n in lf["people"] if n != who["me"])
            return {"say_to": who["me"], "say": "Here, this is for you.", "action": "give_coin",
                    "target": other if to_other else who["me"]}
        return f
    for to_other in (False, True):
        who = {}
        sim, me, t = played(mind=Turns(turn(to_other)))
        who.update(t=t["id"], me=me["name"])
        coin = me["inv"]["coin"]
        new = stepped(sim, n=3)
        lines = [e for e in new if e.kind == "spoke" and e.actor == t["id"] and e.data["to"] == me["id"]]
        gifts = [e for e in new if e.kind == "receipt" and e.actor == t["id"] and e.data["action"] == "give_coin"
                 and e.data["ok"]]
        assert lines
        if to_other:
            assert all(e.data.get("held") == "give_coin" for e in lines) and not gifts and me["inv"]["coin"] == coin
        else:
            assert not any("held" in e.data for e in lines) and gifts and me["inv"]["coin"] > coin


def test_talk_with_no_words_is_refused_and_an_action_off_the_menu_is_unknown():
    acts = {"n": 0}

    def turn(req):
        acts["n"] += 1
        return {"action": "talk"} if acts["n"] % 2 else {"action": "remind", "target": "nobody", "say": "Pay up."}
    sim, me, t = played(mind=Turns(turn))
    new = stepped(sim, n=2)
    whys = {(e.data["action"], e.data["why"]) for e in new if e.kind == "receipt" and not e.data["ok"]
            and sim.events[e.parents[0]].kind == "mind_turn"}
    assert ("talk", "no words") in whys and ("remind", "unparseable or unknown action") in whys
    assert not [e for e in new if e.kind == "spoke"]


def owed_world(mind):
    """The body has promised the villager 3 coin by dusk for 1 food now: an open clause the body owes."""
    sim, me, t = played(mind=mind)
    force(sim, True)
    stepped(sim, [promise(t, want={"food": 1}, mine={"coin": 3}, due=DUSK)], 2)
    assert sim._owed(me["id"], t["id"])
    return sim, me, t


def test_remind_is_offered_only_where_the_ledger_holds_a_debt_and_cites_it():
    def turn(req):
        lf = req.view["life"]
        return {"action": "remind", "target": lf["say_to"][0], "say": "You still owe me that coin."} \
            if "remind" in lf["offer"] else {}
    mind = Turns(turn)
    sim, me, t = owed_world(mind)
    mind.reqs.clear()
    new = stepped(sim, n=5)  # past the exchange the offer opened
    offered = [r for r in mind.of("turn") if "remind" in r.view["life"]["offer"]]
    assert offered and {r.agent_id for r in offered} == {t["id"]}, "only the one the ledger says is owed"
    assert f"You owe" not in offered[0].prompt.split("# Now")[1].split("Why it is your turn")[0].replace(
        f"{me['name']} owes you", "") and f"{me['name']} owes you 3 coin" in offered[0].prompt
    line = next(e for e in new if e.kind == "spoke" and e.data.get("owed"))
    cid = sim._owed(me["id"], t["id"])[0][0]["id"]
    assert line.actor == t["id"] and line.data["to"] == me["id"] and line.data["owed"] == [cid] and cid in line.parents
    assert me["inv"]["coin"] == 40 and not [e for e in new if e.kind in ("deal", "kept", "contract")]
    # the body sees it as a line said aloud to it
    seen = inhabitant.scrub(inhabitant._ev(line) | {"id": line.id, "tick": line.tick, "origin": line.origin}, me["id"])
    assert seen["kind"] == "voiced" and seen["data"] == {"to": me["id"], "says": "You still owe me that coin."}
    # once the debt is paid, remind leaves the menu
    stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"]}], 1)
    assert not sim._owed(me["id"], t["id"])
    mind.reqs.clear()
    stepped(sim, n=6)
    assert mind.of("turn", t["id"]) and not [r for r in mind.of("turn") if "remind" in r.view["life"]["offer"]]


def test_a_remind_of_someone_who_owes_nothing_is_refused_and_says_nothing():
    def turn(req):
        lf = req.view["life"]
        other = [n for n in lf["say_to"] if n != lf["say_to"][0]]
        return {"action": "remind", "target": other[0] if other else "nobody", "say": "You owe me."} \
            if "remind" in lf["offer"] else {}
    mind = Turns(turn)
    sim, me, t = owed_world(mind)
    third = next(o for o in sim.state["agents"] if o["place"] == me["place"] and o["id"] not in (me["id"], t["id"])
                 and not o["asleep"])
    hold(sim, third["id"])
    new = stepped(sim, n=5)
    refused = [e for e in new if e.kind == "receipt" and e.data["action"] == "remind"]
    assert refused and all(not e.data["ok"] and e.data["why"] == "nothing owed by them" for e in refused)
    assert not [e for e in new if e.kind == "spoke" and e.actor == t["id"]]


@pytest.mark.parametrize("broken", [False, True])
def test_a_remind_of_a_debt_paid_as_its_call_was_out_is_refused_and_says_nothing(broken):
    """Review of #219, F1: what is owed is read when the turn is filed, and a player's late act of the same tick
    lands before the reply does. The reminder of a debt just paid (an open clause, or a broken word just made good)
    is not said; the Checker reads a remind against what was owed as its line was written."""
    def turn(req):
        lf = req.view["life"]
        return {"action": "remind", "target": lf["say_to"][0], "say": "You still owe me that coin."} \
            if "remind" in lf["offer"] else {}

    def world():
        mind = Turns(turn)
        sim, me, t = owed_world(mind)
        if broken:  # past dusk unpaid: the body's word to the villager is broken
            while not [e for e in sim.events if e.kind == "breach" and e.actor == me["id"]]:
                stepped(sim)
            me["sleep_tick"] = sim.state["tick"] + 400
        return sim, me, t, mind
    sim, me, t, mind = world()  # a dry run finds a tick whose turn of the villager's offers remind
    at = None
    while at is None:
        n = len(mind.reqs)
        stepped(sim)
        if any(r.kind == "turn" and r.agent_id == t["id"] and "remind" in r.view["life"]["offer"] for r in mind.reqs[n:]):
            at = sim.state["tick"] - 1
    sim, me, t, mind = world()  # the same world, the player paying late in that tick
    while sim.state["tick"] < at:
        stepped(sim)
    new = stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"], "late": True}])
    new += stepped(sim)  # turns-later: the turn lands a tick after it was filed
    assert [e for e in new if e.kind in ("kept", "mended")] and not sim._owes_me(t, me)
    assert not [e for e in new if e.kind == "spoke" and e.data.get("owed")]
    assert [e.data["why"] for e in new if e.kind == "receipt" and e.data["action"] == "remind"] == ["nothing owed by them"]
    # a reminder of it written all the same is one the Checker names
    paid = next(e for e in new if e.kind in ("kept", "mended"))
    cited = paid.data["breach"] if broken else paid.data["contract"]
    turn_id = next(e.id for e in new if e.kind == "mind_turn" and e.actor == t["id"])
    e0 = len(sim.events)
    sim._emit("spoke", "rule", t["id"], {"to": me["id"], "text": "You still owe me.", "place": t["place"], "depth": 0,
                                         "owed": [cited]}, [turn_id, cited])
    assert any("a remind cites" in x for x in living_violations(sim, e0))


def test_an_arrival_is_a_turn_only_while_the_one_found_is_still_here_and_a_new_seek_ends_it():
    """Check 1 at living-3 (a fake-mind world): a villager found someone, took another turn and walked on, and its
    next turn still said "you set out to find X, and you are with them now". The arrival is a turn only where X is
    here as the turn lists people; a new seek of its own ends any arrival not yet taken up."""
    sim, me, t = played(mind=Turns())
    stepped(sim, n=2)
    away = next(o for o in sim.state["agents"] if o["place"] not in (None, t["place"]) and not o["asleep"])
    for who, turns in ((away["id"], False), (me["id"], True)):
        e = len(sim.events) - 1
        t["life"].update({"arrived": {"who": who, "event": e, "do": "", "tick": sim.state["tick"]},
                          "next_turn": 0, "heard": None})
        t["occasion"] = None
        n0 = len(sim.lives)
        sim._maybe_turn(t, sim._occupancy)
        filed = [x for x in sim.lives[n0:] if x[0] == t["id"] and list(x[2]) == [e]]
        assert t["life"]["arrived"] is None and bool(filed) == turns
        del sim.lives[n0:]
    t["life"]["arrived"] = {"who": me["id"], "event": 0, "do": "", "tick": sim.state["tick"]}
    ctx = {"people": {me["name"]: me["id"]}, "say_to": {}, "offer": ["seek", "wait"], "depth": 0, "owing": {},
           "tick": sim.state["tick"] - 1, "re": None, "do": "", "fired": None}
    sim._turn_apply(t, 0, {"say_to": "nobody", "say": "", "action": "seek", "target": away["name"]}, ctx)
    assert t["life"]["arrived"] is None


def test_a_line_that_could_not_be_said_leaves_the_turns_act_to_be_done():
    """Review of #219, F2: the listener fell asleep as the call was out. The line fails with its receipt, and the
    act the turn chose is carried out as if it had said nothing (it was dropped, with no receipt of its own)."""
    sim, me, t = played(mind=Turns())
    stepped(sim, n=8)
    other = next(o for o in sim.state["agents"] if o["place"] == t["place"] and o["id"] not in (me["id"], t["id"])
                 and not o["asleep"])
    ctx = {"people": {other["name"]: other["id"], me["name"]: me["id"]}, "say_to": {other["name"]: other["id"]},
           "offer": ["seek", "talk", "wait"], "depth": 0, "owing": {}, "tick": sim.state["tick"] - 1, "re": None,
           "do": "", "fired": None}
    t["life"]["spoke_at"], other["asleep"], e0 = -99, True, len(sim.events)
    sim._turn_apply(t, 0, {"say_to": other["name"], "say": "See you later.", "action": "seek", "target": me["name"]}, ctx)
    assert [(e.data["action"], e.data["ok"], e.data["why"]) for e in sim.events[e0:] if e.kind == "receipt"] \
        == [("say", False, "target asleep"), ("seek", True, "started")]
    assert not [e for e in sim.events[e0:] if e.kind == "spoke"] and t["override"]["do"] == "seek"


# ---------------------------------------------------------------------- one writer a body, one responder a line
def test_no_rule_talk_draws_a_villager_inside_an_exchange():
    sim, me, t = played(mind=Turns(), lock=3)
    for a in sim.state["agents"]:
        a["traits"]["extraversion"] = 1000  # everyone talks as often as the dice allow
    e0 = len(sim.events)
    for _ in range(8):
        stepped(sim, [say(t)], 1)
    chats = [e for e in sim.events[e0:] if e.kind in ("talk", "snub")]
    assert chats and not [e for e in chats if t["id"] in (e.actor, e.data["with"])]
    stepped(sim, n=4)  # the exchange is over at lock + 1 ticks: the dice may draw it again
    assert living_violations(sim, e0) == []
    # the invariant reads the log: a chat planted inside the exchange is caught
    sid = stepped(sim, [say(t)], 1)
    sim._emit("talk", "chance", t["id"], {"with": me["id"], "place": t["place"], "gossip": []}, [])
    assert any("inside an exchange" in v for v in living_violations(sim, e0))


def test_without_the_row_the_dice_chat_for_a_villager_mid_exchange():
    sim, me, t = played(mind=Turns())
    sim.state["stakes"]["living"]["lock"] = -1  # the comparison arm: the rule switched off in state
    for a in sim.state["agents"]:
        a["traits"]["extraversion"] = 1000
    e0 = len(sim.events)
    for _ in range(8):
        sim.step([say(t)])
    assert [e for e in sim.events[e0:] if e.kind in ("talk", "snub") and t["id"] in (e.actor, e.data["with"])]


def speaks(req):
    lf = req.view["life"]
    return {"say_to": lf["say_to"][0], "say": "A word, if you have a moment.", "action": "talk"} if lf["say_to"] else {}


def test_a_villagers_own_turn_waits_while_it_is_in_an_exchange():
    mind = Turns(speaks)
    sim, me, t = played(mind=mind, once=3)
    e0 = len(sim.events)
    stepped(sim, [say(t)], 1)   # the line lands on t
    tick = sim.state["tick"]
    stepped(sim, n=1)           # t's answer
    reply = next(e for e in sim.events[e0:] if e.kind == "reply" and e.actor == t["id"])
    stepped(sim, n=3)
    own = [e for e in sim.events[e0:] if e.kind == "spoke" and e.actor == t["id"]]
    assert not [e for e in own if e.tick <= reply.tick + 3], "no own line inside the exchange"
    stepped(sim, n=2)
    own = [e for e in sim.events[e0:] if e.kind == "spoke" and e.actor == t["id"]]
    assert own and own[0].tick == reply.tick + 5 and tick <= reply.tick  # turns-later: filed at + 4, landing a tick on
    assert living_violations(sim, e0) == []


def test_a_turn_a_line_overtook_lands_silent_and_replays_from_the_saved_log(tmp_path):
    """The turn is filed in the tick's loop; the player's line reaches the villager at the tick's fixed point, before
    any reply applies (a late act). The line is answered by the answer alone. Nothing here is planted in state, so
    the saved log replays (L61)."""
    pop = generate_population(5, 40)
    pop["stakes"] = {**relay_stakes(True), "contracts": {},
                     "living": {**living_stake(pop, 5, 0, "clock", feel=False), "beat": 1, "turn_gap": 0, "max_turns": 999}}
    sim = Sim(5, 40, Turns(speaks), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    check = Checker(sim)
    assert check.step([{"kind": "possess", "agent": b}]) == []
    me = sim.state["agents"][b]
    e0 = len(sim.events)
    for _ in range(24):  # a line at the fixed point of every sixth tick, to whoever stands beside the body
        t = next((o for o in sim.state["agents"] if o["place"] == me["place"] and not o["asleep"] and o["id"] != b), None)
        acts = [{**say(t, "Wait, before you go."), "late": True}] if t is not None and sim.state["tick"] % 6 == 0 else []
        bad = check.step(acts)
        assert bad == [], bad
    new = sim.events[e0:]
    silent = [e for e in new if e.kind == "receipt" and e.data["why"] == "spoken to first"]
    said = {(e.data["with"], e.tick) for e in new if e.kind == "said"}
    assert said and any((e.actor, e.tick) in said for e in silent), "a turn filed before the line reached it"
    for e in silent:
        assert sim.events[e.parents[0]].kind == "mind_turn" and not e.data["ok"]
    for who, tick in said:  # the villager a line reached says no line of its own that tick or inside the exchange
        assert not [e for e in new if e.kind == "spoke" and e.actor == who and "re" not in e.data and 0 <= e.tick - tick <= 3]
    assert [e for e in new if e.kind == "reply"], "and the answer answers the line"
    sim.finish()
    through_json(sim, tmp_path)


def test_a_silent_turn_keeps_the_moment_it_was_for():
    mind = Turns(speaks)
    pop = generate_population(5, 40)
    pop["stakes"] = {**relay_stakes(True), "contracts": {}, "living": living_stake(pop, 5, 0, feel=False)}
    sim = Sim(5, 40, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    me = sim.state["agents"][b]
    t = next(o for o in sim.state["agents"] if o["place"] == me["place"] and not o["asleep"] and o["id"] != b
             and o["role"] in WORKPLACE)
    hold(sim, t["id"], b)
    for _ in range(4):
        sim.step([])
    t["life"].update({"triggers": [{"when": "see", "who": b, "do": "ask after the harvest", "tick": sim.state["tick"],
                                    "event": 0}], "next_turn": 0, "turns": 0})
    e0 = len(sim.events)
    check = Checker(sim)
    for acts in ([{**say(t, "Wait, before you go."), "late": True}], []):  # turns-later: the turn lands a tick on
        bad = check.step(acts)
        assert bad == [], bad
    new = sim.events[e0:]
    turn = next(e for e in new if e.kind == "mind_turn" and e.actor == t["id"])
    silent = next(e for e in new if e.kind == "receipt" and e.parents[:1] == [turn.id])
    assert silent.data["why"] == "spoken to first" and not silent.data["ok"] and silent.data["kept"] == 0
    assert not [e for e in new if e.kind == "spoke" and e.actor == t["id"]]
    assert [x["do"] for x in t["life"]["triggers"]] == ["ask after the harvest"], "the moment is kept for a later turn"
    stepped(sim, n=1)
    assert [e for e in sim.events[e0:] if e.kind == "reply" and e.actor == t["id"]], "the answer answers the line"
    stepped(sim, n=6)
    later = [e for e in sim.events[e0:] if e.kind == "spoke" and e.actor == t["id"] and e.data["to"] == b]
    assert later, "and its own turn comes once the exchange is over"


def test_a_body_a_player_holds_takes_no_turn_and_is_spoken_to_as_a_line_said_aloud():
    mind = Turns(speaks)
    sim, me, t = played(mind=mind)
    mind.reqs.clear()
    new = stepped(sim, n=3)
    assert not mind.of("turn", me["id"]) and not mind.of("dawn", me["id"])
    to_me = [e for e in new if e.kind == "spoke" and e.data["to"] == me["id"]]
    assert to_me
    e = to_me[0]
    ev = {"id": e.id, "tick": e.tick, "kind": e.kind, "origin": e.origin, "actor": e.actor, "data": e.data,
          "parents": e.parents}
    assert inhabitant.witnessed(ev, me["id"], set(), e.tick + 5)  # it names the body: kept in a backlog too
    assert inhabitant.scrub(ev, me["id"])["kind"] == "voiced"
    # one who spoke to a player stands there for its answer
    speaker = sim.state["agents"][e.actor]
    assert speaker["override"] is not None and speaker["override"]["do"] == "stay"


def test_the_stub_and_a_failed_reply_keep_every_invariant(tmp_path):
    class Broken(StubMind):
        def decide(self, req):
            if req.kind in ("turn", "dawn") and (req.tick + req.agent_id) % 3 == 0:
                raw = ["", "[]", '{"say_to": 3, "say": ["x"], "action": null, "target": {}, "wait_for": "see", "wait_who": 7}',
                       '{"waits": "noon"}', '{"waits": [{"for": "see", "who": ["x"], "do": 5}, 4]}'][req.tick % 5]
                return MindReply(raw, "broken", {}, "stop")
            return super().decide(req)
    sim = village(mind=Broken())
    check = Checker(sim)
    while sim.state["tick"] < TICKS_PER_DAY + 40:
        bad = check.step([])
        assert bad == [], bad
    sim.finish()
    assert state_violations(sim) == []
    through_json(sim, tmp_path)


# ---------------------------------------------------------------------- beside typed-acts (engine 100)
@pytest.mark.parametrize("triggers", ["self", "clock", "both"])
def test_typed_readings_and_villagers_own_turns_share_a_ticks_second_round_and_replay(triggers, tmp_path):
    """typed-acts' readings and the layer's calls are asked in one round of a tick (Sim._commit): with both on and
    typed-acts' scripted typing player, every invariant holds, a reading lands before the tick's turns, and the
    saved log replays (L61)."""
    pop = generate_population(2, 30)
    pop["stakes"] = {**test_contracts.stakes(), "hold": {"on": 1, "free": 1},
                     "talk": {"consent": "private", "typed": 1, "answers": 1, "hands": 1},
                     "living": living_stake(pop, 2, 0, triggers, feel=False)}
    sim = Sim(2, 30, StubMind(), genesis=pop)
    sim.run_until(46)
    me = next(a for a in sim.state["agents"] if not a["asleep"] and a["role"] in WORKPLACE)
    check, r = Checker(sim), random.Random(2)
    assert check.step([{"kind": "possess", "agent": me["id"]}]) == []
    for i in range(2 * TICKS_PER_DAY):
        acts = typing_player(sim, me, r)
        assert check.step(acts) == [], (sim.state["tick"], acts)
        if i % 97 == 0:
            again = Sim.restore(json.loads(json.dumps(sim.snapshot())), sim.events, sim.mind)
            assert again.state_hash() == sim.state_hash()
    reads = {e.tick: e.id for e in sim.events if e.kind in ("mind_yesno", "mind_hands")}
    turns = [e for e in sim.events if e.kind in ("mind_turn", "mind_dawn")]
    shared = [e for e in turns if e.tick in reads]
    assert shared, "vacuous: no tick held a reading and a turn"
    assert all(reads[e.tick] < e.id for e in shared)  # the reading lands first, as the two PRs each wrote it
    assert typed_violations(sim) == [] and living_violations(sim) == [] and check.taps.skipped == 0
    sim.finish()
    through_json(sim, tmp_path)


# ---------------------------------------------------------------------- living-2: a villager's own settle, and tensions
def ledger_village(seed=3, n=40, mind=None, triggers="both", **rows):
    """A village with promises between villagers (contract-3) and the layer, no player."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), "contracts": {"propose": 1, "between": 1}, "meet": dict(S.MEET),
                     "living": {**living_stake(pop, seed, 0, triggers, feel=False), **rows}}
    return Sim(seed, n, mind or StubMind(), genesis=pop)


def owing_world(mind, **rows):
    """The villager has promised the body 3 coin by dusk for 1 food now: an open clause the villager owes."""
    sim, me, t = played(mind=mind, **rows)
    force(sim, True)
    stepped(sim, [promise(t, give={"food": 1}, theirs={"coin": 3}, due=DUSK)], 2)
    assert sim._owed(t["id"], me["id"])
    return sim, me, t


def settles(req):
    lf = req.view["life"]
    return {"action": "settle", "target": lf["owes"][0], "say_to": lf["owes"][0], "say": "Here is the coin I promised."} \
        if "settle" in lf["offer"] else {}


def test_a_living_1_stake_is_still_whole_and_has_no_settle_and_no_tension():
    pop = generate_population(17, 25)
    old = dict(LIVING_DEFAULTS)
    assert living_check(old) is None and living_check({**old, "triggers": "both"})
    assert living_check({**old, **LIVING_MORE, "triggers": "both"}) is None
    assert living_check({**old, "settle": 1}) and living_check({**old, **LIVING_MORE, "settle": 2}) \
        and living_check({**old, **LIVING_MORE, "press": 0})
    assert living_stake(pop, 17, feel=False) == {**old, **LIVING_MORE}
    mind = Turns(settles)
    sim, me, t = owing_world(mind)
    cfg = sim.state["stakes"]["living"]
    for k in LIVING_MORE:
        del cfg[k]
    for a in sim.state["agents"]:
        del a["life"]["raised"]
    mind.reqs.clear()
    new = stepped(sim, n=6)
    assert mind.of("turn", t["id"]) and not [r for r in mind.of("turn") if "settle" in r.view["life"]["offer"]]
    assert not [e for e in new if e.kind in ("kept", "mended")] and sim._owed(t["id"], me["id"])


def test_settle_is_offered_where_the_villager_owes_someone_here_and_hands_over_what_the_ledger_says():
    mind = Turns(settles)
    sim, me, t = owing_world(mind)
    mind.reqs.clear()
    coin = me["inv"]["coin"]
    new = stepped(sim, n=5)  # past the exchange the offer opened
    offered = [r for r in mind.of("turn") if "settle" in r.view["life"]["offer"]]
    assert offered and {r.agent_id for r in offered} == {t["id"]} and offered[0].view["life"]["owes"] == [me["name"]]
    now = offered[0].prompt.split("# Now")[1]
    assert f"You owe {me['name']} 3 coin" in now and "settle hands the person in target" in now
    kept = [e for e in new if e.kind == "kept"]
    line = next(e for e in new if e.kind == "spoke" and e.actor == t["id"])
    receipt = next(e for e in new if e.kind == "receipt" and e.data["action"] == "settle")
    assert len(kept) == 1 and kept[0].actor == t["id"] and kept[0].data["gives"] == {"coin": 3} \
        and kept[0].data["to"] == me["id"] and me["inv"]["coin"] == coin + 3
    assert receipt.data["ok"] and receipt.data["why"] == "settled" and receipt.actor == t["id"]
    assert line.data["to"] == me["id"] and "held" not in line.data, "the words and the hand-over are one turn's"
    assert receipt.parents[0] == line.parents[0] and not sim._owed(t["id"], me["id"])
    # nothing is owed any more: settle leaves the menu
    mind.reqs.clear()
    stepped(sim, n=6)
    assert mind.of("turn", t["id"]) and not [r for r in mind.of("turn") if "settle" in r.view["life"]["offer"]]


def test_settle_is_not_offered_to_a_villager_that_does_not_hold_what_it_owes_and_makes_good_a_broken_word_once_it_does():
    go = []
    mind = Turns(lambda req: settles(req) if go else {})
    sim, me, t = owing_world(mind)
    mind.reqs.clear()
    for _ in range(TICKS_PER_DAY):
        t["inv"]["coin"] = 0
        assert not sim._owes(t, me["id"])
        stepped(sim)
        me["sleep_tick"] = t["sleep_tick"] = sim.state["tick"] + 400
        if [e for e in sim.events if e.kind == "breach" and e.actor == t["id"]]:
            break
    offered = [r for r in mind.of("turn") if "settle" in r.view["life"]["offer"]]
    assert mind.of("turn", t["id"]) and all(r.agent_id == t["id"] and "You carry" in r.prompt and " 0 coin" not in r.prompt.split("# Now")[1].split("\n")[1] for r in offered)
    assert sim._unmended(t["id"], me["id"]) and not sim._owed(t["id"], me["id"])
    t["inv"]["coin"] = 5
    go.append(1)
    new = []
    for _ in range(8):
        new += stepped(sim)
        if [e for e in new if e.kind == "mended"]:
            break
    mended = [e for e in new if e.kind == "mended"]
    receipt = [e for e in new if e.kind == "receipt" and e.data["action"] == "settle"]
    assert len(mended) == 1 and receipt and receipt[0].data["why"] == "made good" and receipt[0].actor == t["id"] \
        and receipt[0].parents[0] == next(e.id for e in new if e.kind == "mind_turn" and e.actor == t["id"]
                                          and '"settle"' in e.mind["raw_output"])
    assert not sim._unmended(t["id"], me["id"])


def test_a_settle_toward_someone_it_owes_nothing_is_refused_by_the_ledger():
    def turn(req):
        lf = req.view["life"]
        other = [n for n in lf["say_to"] if n not in lf.get("owes", ())]
        return {"action": "settle", "target": other[0] if other else "nobody"} if "settle" in lf["offer"] else {}
    mind = Turns(turn)
    sim, me, t = owing_world(mind)
    third = next(o for o in sim.state["agents"] if o["place"] == me["place"] and o["id"] not in (me["id"], t["id"])
                 and not o["asleep"])
    hold(sim, third["id"])
    new = stepped(sim, n=5)
    refused = [e for e in new if e.kind == "receipt" and e.data["action"] == "settle"]
    assert refused and all(not e.data["ok"] and e.data["why"] == "nothing owed" for e in refused)
    assert sim._owed(t["id"], me["id"]) and not [e for e in new if e.kind == "kept"]


@pytest.mark.parametrize("gone", ["paid", "goods"])
def test_a_settle_that_lands_after_the_debt_is_paid_or_the_goods_are_gone_moves_nothing(gone):
    """Steering 2026-12-11 00:45Z (1): a settle is read against the ledger as its reply lands, not as its turn was
    filed. Between the two, the clause is kept by the villager's own errand (`paid`, Contracts._perform as the rule's
    delivery calls it) or the coin it owed has left its hands (`goods`): the settle moves nothing and its receipt
    fails with the ledger's reason."""
    seen = []

    def turn(req):
        out = settles(req)
        if out and not seen:
            seen.append(req.view["life"]["owes"])
        return out
    mind = Turns(turn)
    sim, me, t = owing_world(mind)
    land = sim._life_land

    def landing(aid, f, req, reply, out, acted):  # turns-later: after the turn was filed and asked, just before it lands
        if req.kind == "turn" and aid == t["id"] and seen and len(seen) == 1:
            seen.append("landing")
            if gone == "paid":
                rec, i = sim._owed(t["id"], me["id"])[0]
                sim._perform(rec, i, [])
            else:
                t["inv"]["coin"] = 0
        return land(aid, f, req, reply, out, acted)
    sim._life_land = landing
    coin, new = me["inv"]["coin"], []
    for _ in range(6):
        e0 = len(sim.events)
        sim.step([])  # stepped's Checker would read the change made inside the tick as a ledger fault
        new += sim.events[e0:]
        assert living_violations(sim, e0) == [] and state_violations(sim) == []
        if "landing" in seen:
            break
    assert seen == [[me["name"]], "landing"]
    receipt = [e for e in new if e.kind == "receipt" and e.data["action"] == "settle" and e.actor == t["id"]]
    assert len(receipt) == 1 and not receipt[0].data["ok"]
    assert receipt[0].data["why"] == ("nothing owed" if gone == "paid" else "nothing to give")
    kept = [e for e in new if e.kind == "kept"]
    if gone == "paid":  # the errand's one hand-over, and no second
        assert len(kept) == 1 and kept[0].parents == [kept[0].data["contract"]] and me["inv"]["coin"] == coin + 3
    else:
        assert not kept and me["inv"]["coin"] == coin and sim._owed(t["id"], me["id"])


def test_a_villagers_give_on_its_own_turn_pays_its_debt():
    """part B (Steering 2026-12-11 15:35Z, plan/three-cores-steering.md "plan-step gives"; 16:13Z: general, however
    the give arose, which SUPERSEDES living-2's rule that a villager's gift never counts against its debt, Steering
    2026-12-10 17:41Z C): a villager that owes the body 3 coin and gives it coin on its own turn pays that debt, as
    the engine picks it (in `settle`'s order, among the debts that still owe coin); what is past the debt is a gift.
    Settle stays on the living menu."""
    mind = Turns(lambda req: {"action": "give_coin", "target": req.view["life"]["owes"][0],
                              "say_to": req.view["life"]["owes"][0], "say": "Here, have some coin."}
                 if "settle" in req.view["life"]["offer"] and "give_coin" in req.view["life"]["offer"] else {})
    sim, me, t = owing_world(mind)
    (rec, i), = sim._owed(t["id"], me["id"])
    coin, new = me["inv"]["coin"], []
    for _ in range(12):
        new += stepped(sim)
        if [e for e in new if e.kind == "receipt" and e.data["action"] == "give_coin" and e.actor == t["id"]
                and e.data["why"] in ("gave", "paid")]:
            break
    gave = [e for e in new if e.kind == "receipt" and e.data["action"] == "give_coin" and e.actor == t["id"]
            and e.data["why"] in ("gave", "paid")]
    assert gave and gave[0].data["ok"] and gave[0].data["why"] == "paid" and me["inv"]["coin"] > coin
    assert gave[0].data["toward"] == [rec["id"], i] and gave[0].data["pays"] == min(3, gave[0].data["coin"])
    if gave[0].data["coin"] >= 3:
        kept = [e for e in new if e.kind == "kept"]
        assert kept and kept[0].data["payments"] == [gave[0].id] and not sim._owed(t["id"], me["id"])
    else:
        assert rec["clauses"][i]["what"] == {"coin": 3 - gave[0].data["coin"]}


def presses(req):
    lf = req.view["life"]
    return {"action": "remind", "target": lf["who_name"], "say": "You promised me 3 coin."} \
        if lf["why"] == "tension" and "remind" in lf["offer"] else {}


def test_a_word_broken_to_a_villager_wakes_it_to_press_for_what_it_is_owed_once_in_press_ticks():
    mind = Turns(presses)
    sim, me, t = owed_world(mind)  # the body owes the villager 3 coin by dusk
    cfg = sim.state["stakes"]["living"]
    cfg.update({"triggers": "both", "press": 9})
    while not [e for e in sim.events if e.kind == "breach" and e.actor == me["id"]]:
        stepped(sim)
        me["sleep_tick"] = t["sleep_tick"] = sim.state["tick"] + 400
    assert not [e for e in sim.events if e.kind == "trigger" and e.data["when"] == "tension"], "nothing is late before dusk"
    bid = sim._unmended(me["id"], t["id"])[-1]
    mind.reqs.clear()
    new = stepped(sim, n=12)
    woke = [e for e in new if e.kind == "trigger" and e.data["when"] == "tension"]
    assert [e.actor for e in woke] == [t["id"]] * len(woke) and len(woke) == 2
    assert woke[1].tick - woke[0].tick >= 9 and t["life"]["raised"] == {f"owed:{me['id']}": woke[1].tick}
    assert woke[0].data == {"when": "tension", "who": me["id"], "do": "", "key": f"owed:{me['id']}", "cites": bid} \
        and woke[0].parents == [bid]
    turn = next(r for r in mind.of("turn", t["id"]) if r.view["life"]["why"] == "tension")
    assert (f"Why it is your turn: {me['name']} promised you 3 coin and has not handed it over, and {me['name']} is "
            f"here with you.") in turn.prompt
    said = [e for e in new if e.kind == "spoke" and e.data.get("owed")]
    assert said and said[0].data["owed"] == [bid] and said[0].data["to"] == me["id"]
    # once it is made good the tension is gone
    stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"]}], 1)
    assert not sim._unmended(me["id"], t["id"])
    later = stepped(sim, n=12)
    assert not [e for e in later if e.kind == "trigger" and e.data["when"] == "tension"]
    # and a tension the ledger does not state is one the Checker names
    e0 = len(sim.events)
    sim._emit("trigger", "rule", t["id"], {"when": "tension", "who": me["id"], "do": "", "key": f"owed:{me['id']}",
                                           "cites": bid}, [bid])
    t["life"]["raised"][f"owed:{me['id']}"] = sim.state["tick"]
    assert any("a tension" in x for x in living_violations(sim, e0))


def test_a_word_of_its_own_falling_due_wakes_a_villager_that_does_not_hold_what_it_owes():
    mind = Turns()
    sim, me, t = owing_world(mind)  # the villager owes the body 3 coin by dusk
    cfg = sim.state["stakes"]["living"]
    cfg.update({"triggers": "both", "soon": 12})
    r, i = sim._owed(t["id"], me["id"])[0]
    due, new = r["clauses"][i]["due"], []
    while sim.state["tick"] < due:
        t["inv"]["coin"] = 0
        new += stepped(sim)
        me["sleep_tick"] = t["sleep_tick"] = sim.state["tick"] + 400
    woke = [e for e in new if e.kind == "trigger" and e.data["when"] == "tension"]
    assert woke and all(e.actor == t["id"] and e.data["key"] == f"owing:{me['id']}" and due - e.tick <= 12 for e in woke)
    turn = next(r for r in mind.of("turn", t["id"]) if r.view["life"]["why"] == "tension")
    assert f"Why it is your turn: you owe {me['name']} 3 coin by dusk today, and you do not have it, and {me['name']} is here with you." \
        in turn.prompt
    # self-set moments stay under "both": the turn's reply may set one, and the dawn call is asked
    assert turn.view["life"]["wait"] == 1


def test_a_village_with_tensions_and_settle_runs_clean_and_replays_from_its_saved_log(tmp_path):
    sim = ledger_village(seed=7)  # living-3 moved seed 3's made-good settle past day 3; engine 139 displaced ids moved seed 6's
    check = Checker(sim)
    while sim.state["tick"] < 3 * TICKS_PER_DAY:
        bad = check.step([])
        assert bad == [], bad
    sim.finish()
    woke = [e.data["key"].split(":")[0] for e in sim.events if e.kind == "trigger" and e.data["when"] == "tension"]
    paid = [e.data["why"] for e in sim.events if e.kind == "receipt" and e.data["action"] == "settle" and e.data["ok"]]
    assert woke.count("owed") >= 5 and woke.count("owing") >= 5 and "settled" in paid and "made good" in paid
    assert [e for e in sim.events if e.kind == "mind_dawn"], "self-set moments beside the tensions"
    through_json(sim, tmp_path)


def test_a_tension_is_read_against_a_clauses_due_time_as_a_missed_delivery_left_it():
    """A delivery that finds nobody moves its clause's due time (a `missed` event names the new one, or none: owed
    when the two next meet). The Checker reads a tension against that time, not the contract's first (the first
    check-1 set with tensions on: seed 3, 25 villagers, 2 lines)."""
    from types import SimpleNamespace as E
    from asiimov.invariants import _clause_dues
    clause = {"by": 4, "to": 7, "kind": "hand", "what": {"food": 1}, "due": 100, "state": "open"}
    ev = [E(kind="contract", data={"clauses": [clause, {**clause, "by": 7, "to": 4, "due": 90}]}),
          E(kind="missed", data={"contract": 0, "clause": 0, "to": 7, "due": 172}),
          E(kind="missed", data={"contract": 0, "clause": 0, "to": 7, "due": None}),
          E(kind="kept", data={"contract": 0, "clause": 0})]
    assert _clause_dues(ev, 0, 4, 7, 1) == [100] and _clause_dues(ev, 0, 4, 7, 2) == [172]
    assert _clause_dues(ev, 0, 4, 7, 3) == [None] and _clause_dues(ev, 0, 4, 7, 4) == []
    assert _clause_dues(ev, 0, 7, 4, 4) == [90] and _clause_dues(ev, 0, 4, 9, 4) == []


def test_a_turn_that_answers_a_line_past_the_last_depth_is_one_the_checker_names():
    """A line at the stake's last depth is heard and sets no turn. The check-1 tool reads "X said to you" by its
    words, and two lines with the same words (a stub's, a fake model's "fine") can't be told apart there, so the
    Checker reads the turn's own parent."""
    sim = village()
    stepped(sim, n=TICKS_PER_DAY // 2)
    deep = sim.state["stakes"]["living"]["max_depth"]
    mind = {"model": "t", "prompt_hash": "", "prompt_tokens": 0, "output_tokens": 0, "sampling": {}, "finish_reason": "stop",
            "raw_output": "{}"}
    for depth, to, bad in ((deep - 1, 2, False), (deep, 2, True), (0, 3, True)):
        e0 = len(sim.events)
        said = sim._emit("mind_turn", "mind", 1, {"kind": "turn", "attempt": ATTEMPT["turn"]}, [], mind=mind)
        sid = sim._emit("spoke", "rule", 1, {"to": to, "text": "fine", "place": None, "depth": depth}, [said])
        sim._emit("mind_turn", "mind", 2, {"kind": "turn", "attempt": ATTEMPT["turn"]}, [sid], mind=mind)
        assert any("a turn answers line" in x for x in living_violations(sim, e0)) == bad


# ---------------------------------------------------------------------- living-3: what a villager feels, and the gate
def test_a_world_without_the_feel_row_keeps_no_feelings_and_a_new_one_has_it():
    pop = generate_population(17, 25)
    assert living_stake(pop, 17)["feel"] == 1 and "feel" not in living_stake(pop, 17, feel=False)
    assert living_check({**living_stake(pop, 17), "feel": 2})
    sim = village()
    assert all("trust" not in a["life"] for a in sim.state["agents"])
    sim.run_until(TICKS_PER_DAY)
    assert not [e for e in sim.events if e.kind == "life" and "feel" in e.data]


def test_a_broken_word_lowers_trust_and_mood_by_the_villagers_nature_and_its_turn_says_why():
    mind = Turns()
    sim, me, t = played(mind=mind, feel=1)
    force(sim, True)
    stepped(sim, [promise(t, want={"food": 1}, mine={"coin": 3}, due=DUSK)], 2)
    me["inv"]["coin"] = 0
    new = []
    while not [e for e in new if e.kind == "breach" and e.actor == me["id"]]:
        new += stepped(sim)
        me["inv"]["coin"] = 0
        me["sleep_tick"] = sim.state["tick"] + 400
    bid = next(e.id for e in new if e.kind == "breach" and e.actor == me["id"])
    moves = [e for e in sim.events if e.kind == "life" and "feel" in e.data and e.parents == [bid]]
    assert {e.data["feel"] for e in moves} == {"trust", "mood"} and all(e.actor == t["id"] for e in moves)
    trust = next(e for e in moves if e.data["feel"] == "trust")
    assert trust.data["by"] == trust_step(t, -1) and t["life"]["trust"][str(me["id"])] == trust_step(t, -1)
    assert t["life"]["known"][str(me["id"])] >= 1, "they spoke when the promise was made"
    mind.reqs.clear()
    stepped(sim, n=3)
    turn = [r for r in mind.of("turn", t["id"]) if r.view["life"]["who"] == me["id"]] or mind.of("turn", t["id"])
    feel = turn[-1].prompt.split("# How I feel\n")[1].split("\n\n")[0]
    if turn[-1].view["life"]["who"] == me["id"]:
        assert f"About {me['name']}:" in feel and "You don't trust them." in feel or "not sure you can count" in feel
        assert f"{me['name']} did not hand you the 3 coin they promised you (today at" in feel
    assert feel.splitlines()[-1].startswith("You feel")


def test_a_night_halves_the_mood_and_the_checker_reads_every_feeling_from_the_log():
    sim, me, t = played(feel=1)
    check = Checker(sim)
    assert check.step([{"kind": "act", "action": "give_food", "target": t["id"]}]) == []
    while not [e for e in sim.events if e.kind == "wake" and e.actor == t["id"] and e.tick > sim.events[-1].tick - 2]:
        assert check.step([]) == []
        me["sleep_tick"] = sim.state["tick"] + 400
        assert sim.state["tick"] < 4 * TICKS_PER_DAY
    assert check.step([]) == []
    sim.finish()
    feels = [e for e in sim.events if e.kind == "life" and "feel" in e.data]
    gift = next(e for e in feels if e.data["why"] == "gift" and e.actor == t["id"])
    assert gift.data["feel"] == "mood" and gift.data["by"] == mood_step(t, 1) and gift.data["who"] == me["id"]
    nights = [e for e in feels if e.data["why"] == "night" and e.actor == t["id"]]
    assert nights and all(e.parents == [] and e.tick > gift.tick for e in nights)
    assert {e.data["feel"] for e in feels} >= {"known", "mood"} and feel_violations(sim) == []
    # a planted error: a stored trust the log doesn't give, and a move that cites the wrong event
    t["life"]["trust"]["0"] = t["life"]["trust"].get("0", 0) + 7
    assert any("its feelings are not what the log gives" in x for x in feel_violations(sim))
    t["life"]["trust"]["0"] -= 7
    if not t["life"]["trust"]["0"]:
        del t["life"]["trust"]["0"]
    e0 = len(sim.events)  # a trust move that cites the gift's own feeling, not a kept word
    sim._emit("life", "rule", t["id"], {"feel": "trust", "who": me["id"], "by": 120, "why": "repaid"}, [gift.id])
    assert any("a feeling trust" in x for x in feel_violations(sim, e0))


def test_a_word_kept_alone_moves_no_trust_and_the_checker_asks_none():
    """Review of #224, F1: a promise to meet kept alone (plans-1: the villager waited its hour, the other never came)
    is no occasion (Contracts._perform), so nothing moves, and the Checker owes no move for it."""
    from test_plans import planning, planned, run_to
    sim, me, t, mind = planning()
    cfg = living_stake({"agents": sim.state["agents"]}, 5, 0, "none", True)  # a new living world: everyone, feel on
    sim.state["stakes"]["living"] = cfg
    for a in sim.state["agents"]:
        a["life"] = new_life(cfg)
    c = planned(sim, me, t)
    n = len(sim.events)
    run_to(sim, c["due"] + 3)
    assert [e for e in sim.events[n:] if e.kind == "kept" and e.data.get("alone")]
    assert not [e for e in sim.events[n:] if e.kind == "life" and e.data.get("feel") == "trust"]
    assert feel_violations(sim) == []


def gated(hands, text="Nice weather today.", buy=0):
    """A held body and a living villager (feel) beside it, in a typed world with `hands`; the body says `text` and
    the `hands` reading reads it as `hands` (None: the stub's own stand-in). Returns the villager's answer request."""
    from test_typed_acts import Reads
    pop = generate_population(5, 40)
    pop["stakes"] = {**test_contracts.stakes(), "hold": {"on": 1, "free": 1},
                     "talk": {"consent": "private", "typed": 1, "answers": 1, "hands": 1, **({"buy": 1} if buy else {})},
                     "living": {**living_stake(pop, 5, 0, "self"), "max_turns": 0}}
    mind = Reads(hands=hands)
    sim = Sim(5, 40, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    me = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
              and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in sim.state["agents"] if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"]
             and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    stepped(sim, [say(t, text)], 3)
    return [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t["id"]][-1], sim, me, t


def test_a_line_read_as_plain_talk_is_answered_with_the_ledger_and_nothing_changing_hands():
    req, sim, me, t = gated(None)  # the stub reads a line that isn't "Here, take ..." as `other`
    tail = req.prompt.split(f"You answer {me['name']} now.")[1]
    assert tail.startswith(" Open promises between you and " + me["name"] + ": none. Nothing changes hands in this talk.")
    assert "made up your mind" not in req.prompt and "is not asking you for food" not in req.prompt
    assert "gives" not in req.view and req.view["typed"]["plain"] == next(
        e.id for e in sim.events if e.kind == "mind_hands" and e.actor == t["id"])
    assert "# How I feel\nAbout " + me["name"] + ":" in req.prompt


def test_a_plain_line_in_a_world_with_buy_is_never_a_sale():
    """Review of #224 at 1c42ef6, F1, and Steering 2026-12-11 01:56Z: with `buy` on too, a line `hands` read as plain
    talk gets the gated tail and no sale prompt, and nothing moves: plain stops an act, never causes one."""
    req, sim, me, t = gated(None, "Can I buy some food from you for 3 coin?", buy=1)
    assert " Nothing changes hands in this talk." in req.prompt and req.view["typed"]["plain"] is not None
    assert req.buy is None and "buy" not in req.view["typed"]
    said = next(e for e in sim.events if e.kind == "said" and e.actor == me["id"])
    assert not [e for e in sim.events[said.id:] if e.kind == "deal" or (e.kind == "receipt" and e.data.get("ok")
                and e.data.get("action") in ("give_food", "give_coin", "sell_food") and t["id"] in (e.actor, e.data.get("to")))]


def test_a_line_read_as_anything_else_keeps_todays_tail():
    req, sim, me, t = gated({"act": "asks for", "owed": "no", "hands": "food", "count": "1"}, "Could you spare some bread?")
    assert "plain" not in req.view["typed"] and "Nothing else changes hands in this talk" in req.prompt


@pytest.mark.parametrize("triggers", ["self", "both"])
def test_a_village_that_keeps_feelings_runs_clean_and_replays_from_its_saved_log(triggers, tmp_path):
    sim = ledger_village(triggers=triggers, feel=1)
    check = Checker(sim)
    for _ in range(2 * TICKS_PER_DAY):
        assert check.step([]) == []
    sim.finish()
    feels = [e for e in sim.events if e.kind == "life" and "feel" in e.data]
    assert {e.data["feel"] for e in feels} >= {"known", "mood", "trust"}, "vacuous: the ledger moved no trust"
    assert feel_violations(sim) == [] and state_violations(sim) == []
    through_json(sim, tmp_path)
