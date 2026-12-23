"""mind-wants (Core 1, joon 2026-12-11 12:40Z; Steering 12:53Z; plan/mind-wants-design.md): under the living stake's
triggers "wants" a villager's own turn comes only from something it holds (the ledger's tensions, an intention, what
someone did to it, someone it feels strongly about here, a need past its line), each a `trigger` event the turn cites,
and the intentions it sets are kept until done, dropped, changed, lapsed or crowded, each a `life` event. A world
without the value is engine 118's but the name (the golden hash in test_world.py; test_living.py's worlds)."""
import dataclasses
import json

from asiimov import sim as S
from asiimov.invariants import Checker, living_violations, wants_violations
from asiimov.llm import schema_for
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_living import (KIN_SPARE, LIVING_DEFAULTS, LIVING_FEEL, LIVING_MORE, LIVING_WANTS, WAITS, kin_line,
                                living_check, living_stake, new_life)
from test_living import Turns, stepped, through_json
from test_relay import stakes as relay_stakes
from test_talk1 import hold, say

CAUSES = ("tension", "want", "aim")


def village(seed=3, n=40, mind=None, contracts=True, **rows):
    """A village with promises between villagers and the layer under "wants", no player."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), **({"contracts": {"propose": 1, "between": 1}} if contracts else {}),
                     "meet": dict(S.MEET), "living": {**living_stake(pop, seed, 0, "wants"), **rows}}
    return Sim(seed, n, mind or StubMind(), genesis=pop)


def played(seed=5, n=40, mind=None, triggers="wants", **rows):
    """A wanting world at midday with promises, an awake adult body possessed and a villager of another family kept
    beside it, both fed and with coin. Returns (sim, the body, the villager)."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), "contracts": {}, "meet": dict(S.MEET),
                     "living": {**living_stake(pop, seed, 0, triggers), "turn_gap": 0, "max_turns": 999, **rows}}
    sim = Sim(seed, n, mind or Turns(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    b = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": b}])
    me = sim.state["agents"][b]
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in sim.state["agents"] if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"]
             and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["sleep_tick"] = t["sleep_tick"] = sim.state["tick"] + 400
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    return sim, me, t


def caused(sim, e) -> bool:
    """Bar 1: an own turn's cause, as the log gives it."""
    p = sim.events[e.parents[0]] if len(e.parents) == 1 else None
    return p is not None and (p.kind == "trigger" and p.actor == e.actor and p.data["when"] in CAUSES
                              or p.kind == "spoke" and p.data["to"] == e.actor
                              or p.kind == "mind_turn" and p.actor == e.actor)


def test_the_wants_stake_brings_its_row_and_feelings_and_is_checked():
    pop = generate_population(17, 25)
    cfg = living_stake(pop, 17, 0, "wants", feel=False)
    assert cfg == {**LIVING_DEFAULTS, **LIVING_MORE, **LIVING_FEEL, **LIVING_WANTS, "triggers": "wants"}
    assert living_check(cfg) is None and new_life(cfg)["aims"] == []
    both = living_stake(pop, 17, 0, "both")
    assert "keep" not in both and "aims" not in new_life(both) and living_check(both) is None
    assert living_check({**cfg, "triggers": "both"}), "the row is wants' alone"
    assert living_check({k: v for k, v in cfg.items() if k != "keep"}), "wants needs its row"
    assert living_check({**cfg, "feel": 0}) and living_check({**cfg, "keep": 0})


def test_a_wanting_village_turns_only_on_what_it_holds_keeps_its_intentions_and_replays(tmp_path):
    sim = village(seed=3)
    check = Checker(sim)
    while sim.state["tick"] < 3 * TICKS_PER_DAY:
        bad = check.step([])
        assert bad == [], bad
    sim.finish()
    ev = sim.events
    turns = [e for e in ev if e.kind == "mind_turn"]
    assert turns and all(caused(sim, e) for e in turns), "bar 1: every own turn cites what it holds"
    assert not [e for e in ev if e.kind == "mind_dawn"], "no dawn call"
    assert not [e for e in ev if e.kind == "trigger" and e.data["when"] in WAITS], "no moment it set, no clock"
    kinds = {e.data.get("kind", e.data["when"]) for e in ev if e.kind == "trigger"}
    assert {"aim", "person", "hungry_coin"} <= kinds, kinds
    sets = [e for e in ev if e.kind == "life" and "aim" in e.data]
    ends = [e for e in ev if e.kind == "life" and "aim_end" in e.data]
    held = sum(len(a["life"]["aims"]) for a in sim.state["agents"])
    assert sets and {e.data["aim_end"]["why"] for e in ends} >= {"done"}
    assert len(sets) == len(ends) + held, "bar 2: every intention ends logged or is held"
    assert wants_violations(sim) == [] and living_violations(sim) == []
    back = through_json(sim, tmp_path)
    assert wants_violations(back) == []


def test_hunger_wakes_a_wanting_villager_for_its_own_turn_not_a_deliberation():
    mind = Turns()
    sim, me, t = played(mind=mind)
    t["inv"]["food"], t["needs"]["hunger"] = 0, 950
    mind.reqs.clear()
    new = stepped(sim, n=3)
    woke = [e for e in new if e.kind == "trigger" and e.actor == t["id"]]
    assert [e.data["kind"] for e in woke] == ["hungry_coin"] and woke[0].data["who"] is None
    w = t["need_weights"]["hunger"]
    assert woke[0].data["pressure"] == woke[0].data["need"] // 2 + w and t["life"]["raised"]["hungry"] == woke[0].tick
    turn = next(r for r in mind.of("turn", t["id"]))
    assert "Why it is your turn: you are hungry with no food, and carry enough coin to buy some." in turn.prompt
    assert not [r for r in mind.of("deliberate", t["id"])], "no deliberation asked for its hunger"
    assert not [e for e in stepped(sim, n=6) if e.kind == "trigger" and e.actor == t["id"]], "once in press ticks"


def test_what_someone_did_wakes_it_once_and_an_intention_set_then_wakes_it_about_them_until_done():
    said = {}

    def turn(req):
        lf = req.view["life"]
        if lf["why"] == "want" and lf.get("kind") == "gift":
            said["gift"] = req
            return {"say_to": lf["who_name"], "say": "Thank you.", "action": "talk", "aim_who": lf["who_name"],
                    "aim": "make them a proper meal in return"}
        if lf["why"] == "aim":
            said.setdefault("aim", req)
            return {"aim_who": lf["who_name"], "aim": "done"}
        return {}
    mind = Turns(turn)
    sim, me, t = played(mind=mind)
    t["cognition"]["deliberation_threshold"] = 0
    new = stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}])
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}  # the give ended it
    new += stepped(sim, n=2)
    woke = [e for e in new if e.kind == "trigger" and e.actor == t["id"]]
    gift = next(e for e in new if e.kind == "receipt" and e.actor == me["id"] and e.data["why"] == "gave")
    assert woke[0].data["kind"] == "gift" and woke[0].data["cites"] == gift.id and woke[0].parents == [gift.id]
    assert woke[0].data["pressure"] == 400 + t["traits"]["agreeableness"] // 4
    assert (f"Why it is your turn: {me['name']} gave you 1 food, and {me['name']} is here with you.") in said["gift"].prompt
    assert not [r for r in mind.of("deliberate", t["id"])], "what was done to it is its own turn's"
    aim = next(e for e in new if e.kind == "life" and "aim" in e.data)
    assert aim.data["aim"] == {"who": me["id"], "do": "make them a proper meal in return", "since": aim.tick}
    assert t["life"]["aims"] == [{**aim.data["aim"], "event": aim.id}]
    later = stepped(sim, n=sim.state["stakes"]["living"]["press"] + 2)
    assert not [e for e in later if e.kind == "trigger" and e.data.get("kind") == "gift"], "a gift wakes it once"
    shown = said["aim"].prompt
    assert f"# What I mean to do\n- {me['name']}: make them a proper meal in return (set today at" in shown
    assert f"Why it is your turn: about {me['name']}, you meant to: make them a proper meal in return (set today at" \
        in shown and shown.count("# What I am waiting for") == 0
    when = next(e for e in later if e.kind == "trigger" and e.data["when"] == "aim")
    assert when.tick - aim.tick >= sim.state["stakes"]["living"]["press"] and when.parents == [aim.id]
    end = next(e for e in later if e.kind == "life" and "aim_end" in e.data)
    assert end.data["aim_end"] == {"who": me["id"], "why": "done", "set": aim.id} and t["life"]["aims"] == []
    assert schema_for(said["aim"])["properties"]["aim_who"]["enum"][-1] == "nobody"


def test_an_intention_changes_drops_crowds_and_lapses_each_logged_and_the_checker_reads_them():
    sim, me, t = played()
    stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}], 3)
    turn = next(e for e in sim.events if e.kind == "mind_turn" and e.actor == t["id"])
    others = [o["id"] for o in sim.state["agents"] if o["id"] not in (t["id"], me["id"])][:5]
    e0 = len(sim.events)
    sim._aim_reply(t, turn.id, me["id"], "ask them   about the well")
    sim._aim_reply(t, turn.id, me["id"], "ask them about the well")  # the same words: nothing moves
    sim._aim_reply(t, turn.id, me["id"], "help them dig")
    sim._aim_reply(t, turn.id, me["id"], "Drop: they have help enough")
    sim._aim_reply(t, turn.id, me["id"], "done")  # nothing held for them: nothing moves
    for o in others:
        sim._aim_reply(t, turn.id, o, f"visit #{o}")
    ends = [e.data["aim_end"] for e in sim.events[e0:] if e.kind == "life" and "aim_end" in e.data]
    assert [x["why"] for x in ends] == ["changed", "dropped", "crowded"] and ends[1]["words"] == "they have help enough"
    assert [x["who"] for x in t["life"]["aims"]] == others[1:] and wants_violations(sim, e0) == []
    # held `keep` days: each lapses at a wake
    while t["life"]["aims"]:
        bad = Checker(sim).step([])
        assert bad == [], bad
        me["sleep_tick"] = sim.state["tick"] + 400
        assert sim.state["tick"] < 8 * TICKS_PER_DAY
    lapsed = [e for e in sim.events if e.kind == "life" and (e.data.get("aim_end") or {}).get("why") == "lapsed"]
    assert len(lapsed) >= 4 and all(e.tick - sim.events[e.parents[0]].tick > 2 * TICKS_PER_DAY for e in lapsed)
    assert wants_violations(sim) == []
    # planted: an intention gone from its state with nothing logged, and an own turn with no cause
    sim._aim_reply(t, turn.id, me["id"], "say sorry")
    gone = t["life"]["aims"].pop()
    assert any("its intentions are not what the log gives" in x for x in wants_violations(sim))
    t["life"]["aims"].append(gone)
    e1 = len(sim.events)
    sim.events.append(dataclasses.replace(turn, id=e1, parents=[], tick=sim.state["tick"]))
    assert any("an own turn with no cause it holds" in x for x in wants_violations(sim, e1))


def test_an_intention_in_plain_words_that_opens_with_drop_or_done_is_set_not_read_as_an_ending():
    """Review of #248, F1: only "done" or "drop" alone, or followed by a colon (a stop, a spaced dash) and the why,
    ends the one held; "drop by", "drop off", "done with ..." are intentions like any other."""
    sim, me, t = played()
    stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}], 3)
    turn = next(e for e in sim.events if e.kind == "mind_turn" and e.actor == t["id"])
    e0 = len(sim.events)
    sim._aim_reply(t, turn.id, me["id"], "Drop off some bread for them")  # nothing held: it is set
    assert [x["do"] for x in t["life"]["aims"] if x["who"] == me["id"]] == ["Drop off some bread for them"]
    sim._aim_reply(t, turn.id, me["id"], "Drop by their house to say sorry")  # one held: it changes, not drops
    sim._aim_reply(t, turn.id, me["id"], "Done with the chores, then help them")
    sim._aim_reply(t, turn.id, me["id"], "done, they have their bread")
    sim._aim_reply(t, turn.id, me["id"], "drop")  # nothing held for them: nothing moves
    ends = [e.data["aim_end"] for e in sim.events[e0:] if e.kind == "life" and "aim_end" in e.data]
    assert [x["why"] for x in ends] == ["changed", "changed", "done"] and ends[2]["words"] == "they have their bread"
    assert not [x for x in t["life"]["aims"] if x["who"] == me["id"]] and wants_violations(sim, e0) == []


def test_a_turn_reply_has_its_intention_fields_only_under_wants():
    sim, me, t = played()
    t["inv"]["food"], t["needs"]["hunger"] = 0, 950
    mind = sim.mind
    stepped(sim, n=2)
    req = mind.of("turn", t["id"])[0]
    props = schema_for(req)["properties"]
    assert req.view["life"]["aims"] == 1 and {"aim_who", "aim"} <= set(props) and "wait_for" not in props
    assert json.loads(json.dumps(props["aim"])) == {"type": "string"}
    assert 'aim_who and aim: someone you now mean to do something about' in req.prompt


def test_kin_in_need_wake_a_wanting_villager_with_food_to_spare_and_it_hands_some_over():
    def turn(req):
        lf = req.view["life"]
        if lf.get("kind") == "kin":
            return {"say_to": lf["who_name"], "say": "You look hungry. Take this.", "action": "give_food",
                    "target": lf["who_name"]}
        return {}
    mind = Turns(turn)
    sim, me, t = played(mind=mind)
    ag = sim.state["agents"]
    x, m = next((x, y) for x in ag for y in ag if x is not y and x["family"] == y["family"]
                and x["place"] is not None and x["place"] == y["place"] and not x["asleep"] and not y["asleep"]
                and {x["role"], y["role"]}.isdisjoint({"child", "elder"}) and {x["id"], y["id"]}.isdisjoint({me["id"], t["id"]}))
    hold(sim, x["id"], m["id"])
    x["cognition"]["deliberation_threshold"] = 1000  # no one noticed: the kin want alone
    for k in ("hunger", "fatigue", "loneliness"):
        x["needs"][k] = 0
    x["inv"]["food"], m["inv"]["food"], m["needs"]["hunger"] = KIN_SPARE - 1, 0, 900
    m["cognition"]["deliberation_threshold"] = 1000  # m doesn't go off to buy food by itself
    assert not [e for e in stepped(sim, n=3) if e.kind == "trigger" and e.actor == x["id"]], "no food to spare"
    x["inv"]["food"] = KIN_SPARE + 2
    new = stepped(sim, n=3)
    woke = [e for e in new if e.kind == "trigger" and e.actor == x["id"]]
    assert [(e.data["kind"], e.data["who"]) for e in woke] == [("kin", m["id"])] and woke[0].parents == []
    w = x["need_weights"]["kin_care"]
    assert woke[0].data["need"] >= kin_line(x["need_weights"]) and woke[0].data["pressure"] == woke[0].data["need"] // 2 + w
    req = mind.of("turn", x["id"])[-1]
    assert (f"Why it is your turn: {m['name']} of your family is hungry and has no food, and {m['name']} is here "
            "with you.") in req.prompt
    gave = [e for e in new if e.kind == "receipt" and e.actor == x["id"] and e.data.get("why") == "gave"]
    assert gave and gave[0].data["to"] == m["id"] and m["needs"]["hunger"] < kin_line(x["need_weights"]), "fed"
    press = sim.state["stakes"]["living"]["press"]
    again = [e for e in stepped(sim, n=press + 1) if e.kind == "trigger" and e.actor == x["id"]]
    assert all(e.tick - woke[0].tick >= press for e in again), "once in press ticks, while they stay in need"


def test_a_wanting_villagers_answer_carries_what_it_means_to_do_and_a_both_villagers_never_does():
    for triggers in ("wants", "both"):
        mind = Turns()
        sim, me, t = played(mind=mind, triggers=triggers)
        if triggers == "wants":
            stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}], 3)
            turn = next(e for e in sim.events if e.kind == "mind_turn" and e.actor == t["id"])
            sim._aim_reply(t, turn.id, me["id"], "ask them about the well")
        mind.reqs.clear()
        say(sim, t["id"], "Good day to you.", move=None)
        stepped(sim, n=2)
        answers = mind.of("answer", t["id"])
        assert answers, triggers
        if triggers == "wants":
            assert f"# What I mean to do\n- {me['name']}: ask them about the well (set today at" in answers[0].prompt
        else:
            assert all("# What I mean to do" not in r.prompt for r in answers)


def test_purchase_answer_keeps_the_same_aim_and_feelings_as_plain_talk():
    aim = "return this favor tomorrow"

    def turn(req):
        life = req.view["life"]
        return {"aim": aim, "aim_who": life["who_name"]} if life.get("kind") == "gift" else {}

    mind = Turns(turn)
    sim, me, t = played(mind=mind)
    sim.state["stakes"]["talk"]["buy"] = 1
    t["cognition"]["deliberation_threshold"] = 0
    stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}], 3)
    say(sim, t["id"], "May I buy one food?", move=None)
    stepped(sim, n=2)
    reply = mind.of("answer", t["id"])[-1]
    assert reply.buy["answers"] == ["no"]
    for prompt in (reply.prompt, reply.buy["prompt"]):
        assert aim in prompt and "# How I feel" in prompt
