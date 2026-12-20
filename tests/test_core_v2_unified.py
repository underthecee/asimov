"""Run the live Core v2 preset through the real ledger, restart it mid-confirmation and replay from disk."""
import hashlib
import json
import sys
from collections import Counter

import pytest

from asiimov import acts, live, persist, run
from asiimov.events import read_jsonl, write_jsonl
from asiimov.interpret import INTERPRET_LINE, NO_PLACE, OFF_LIST
from asiimov.invariants import (Checker, acts_violations, cause_violations, deal_violations, declared_violations,
                                paid_violations, promise_violations, sayback_violations, typed_violations,
                                wants_violations)
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY as DAY, Sim
from test_contracts import promise as offer
from test_plansteps_and_reconnect import Trial, reply
from test_twoway import CHAT, promise, slow

FOOD = dict(CHAT, act="asks", by="listener", what="food")
COIN = dict(CHAT, act="gives", what="coin")
# Tick -> listener, actual player words, scripted reading. Only the standing question reads a yes or no.
LINES = {
    55: (1, "I'll bring you 1 food today at 6 pm.", promise("food", hour="18")),
    56: (1, "Yes.", None),
    DAY + 54: (9, "Hello! How are you today?", CHAT),
    DAY + 56: (3, "Here, take 1 coin.", COIN),
    DAY + 60: (3, "Do you remember our deal?", CHAT),
    DAY + 62: (3, "I am paying you back one coin.", COIN),
    DAY + 64: (3, "Here, take 9 food.", dict(COIN, what="food", count="9")),
    DAY + 66: (8, "I won't bring coins tomorrow.", promise("coin", day="tomorrow", hour=NO_PLACE)),
    DAY + 67: (8, "No, I didn't promise that.", None),
    DAY + 68: (8, "I will meet you at the castle at 6pm.",
               promise("meeting", by="both", where=OFF_LIST, day=NO_PLACE, hour="18")),
    DAY + 82: (4, "Can you spare some cheese for my dinner?", FOOD),
    DAY + 85: (5, "Can I buy one loaf of bread?", FOOD),
    DAY + 87: (5, "Yes, I'll take it.", None),
    DAY + 89: (6, "I will bring you ten coins today at 4pm.", promise("coin", count="10", hour="16")),
    DAY + 90: (6, "Yes.", None),
    DAY + 92: (9, "I will meet you in the woods today at 6pm.",
               promise("meeting", by="both", where="the woods", hour="18")),
    DAY + 97: (6, "Here, take 10 coin.", dict(COIN, count="10")),
    2 * DAY + 64: (3, "What happened between us yesterday?", CHAT),
}


def script():
    def arrive(who):
        return [dict(kind="possess", agent=who), dict(kind="act", action="go_to", place="plaza")]

    return {**{tick: [dict(kind="act", action="say", target=who, text=text)]
               for tick, (who, text, _) in LINES.items()},
            36: arrive(0), 104: [dict(kind="release")],
            DAY + 40: arrive(2), DAY + 58: [offer({"id": 3}, mine={"coin": 3}, due=DAY + 72)],
            DAY + 74: [dict(kind="act", action="settle", target=3)], DAY + 120: [dict(kind="release")],
            2 * DAY + 40: arrive(2), 2 * DAY + 68: [dict(kind="release")],
            2 * DAY + 76: [dict(kind="fire", family=i) for i in (0, 1)]}


def population(seed, agents):
    """Plant one unaffordable meal, one short gift and overlapping waking hours, all recorded in genesis."""
    pop = generate_population(seed, agents)
    for a in pop["agents"]:
        a["start"].update(food=15, coin=50)
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0, sleep_need_min=420)
    hungry = pop["agents"][0]
    hungry["start"].update(food=0, coin=0)
    hungry["body"]["metabolism"] = 1300
    hungry["cognition"]["deliberation_threshold"] = 400
    pop["agents"][2]["start"]["food"] = 3
    pop["agents"][9]["need_weights"]["belonging"] = 400
    return pop


class Script(Trial):
    def __init__(self, crash=False):
        self.crash, self.requests = crash, []

    def decide(self, req):
        if self.crash and req.tick == DAY + 90 and req.kind == "yesno":
            raise RuntimeError("interrupted confirmation")
        if req.kind in ("decide", "answer"):
            self.requests.append(req)
        if req.kind == "interpret" and req.attempt == INTERPRET_LINE:
            who, text, read = LINES[req.tick]
            assert req.agent_id == who and text in req.prompt and read is not None
            return reply(**dict(read, quote=text))
        if req.kind == "decide":
            return reply(answer="yes")
        if req.kind == "answer":
            out = json.loads(super().decide(req).raw_output)
            if req.tick == DAY + 61:
                side, = req.view["agenda"]
                out.update(aim="collect coin", aim_on=side)
            if "actions" in req.view.get("declare", {}):
                out.update(action="come", day="today", hour="18", where="the woods")
            return reply(**dict(out, next="stay"))
        if req.kind == "plan":
            # A seek is filed just before these villagers would leave, testing the single tick wait.
            if req.tick >= 2 * DAY and req.agent_id >= 9:
                return reply(plan=[dict(activity="socialize", start_h=0, end_h=13),
                                   dict(activity="home", start_h=13, end_h=24)])
            return reply(plan=[dict(activity="socialize", start_h=0, end_h=24)])
        if req.kind == "deliberate":
            if req.view["occasion"]["why"] != "fire":
                return reply(action="wait")
            targets = [x["id"] for x in req.view["present"] if x["id"] >= 9]
            if targets:
                return reply(action="wait", goal="check in", then=[dict(do="seek", target=min(targets))])
        if req.kind == "turn" and req.view["life"]["why"] != "step":
            return reply(action="wait")  # the rule resolves hunger at the deadline
        return super().decide(req)


def launch(path, monkeypatch, seed, order, *flags):
    worlds = []

    async def capture(runner, *args, **kwargs):
        worlds.append(runner.sim)

    monkeypatch.setattr(live, "serve", capture)
    live.main(["--out", str(path), "--agents", "25", "--seed", str(seed), "--order", order, *flags])
    sim, = worlds
    assert sim.events[0].data["order"] == order
    return sim


def check_story(sim):
    events = sim.events

    def at(tick, kind, **fields):
        e, = [x for x in events if x.tick == tick and x.kind == kind and all(x.data.get(k) == v for k, v in fields.items())]
        return e

    for tick, (who, text, read) in LINES.items():
        line = at(tick, "said", text=text, **{"with": who})
        reading = at(tick, "mind_interpret", line=line.id) if read else at(tick, "mind_yesno")
        assert reading.parents[0] == line.id and reading.actor == who
    assert not any(e.kind == "mind_hands" for e in events)
    assert [r.tick for r in sim.mind.requests if r.kind == "decide"] == [DAY + 82, DAY + 85]
    agents = sim.state["agents"]
    for req in sim.mind.requests:
        if req.kind == "decide":
            who, text, _ = LINES[req.tick]
            rec = req.view["decide"]["act"]
            assert not acts.prompt_faults(req.prompt, rec, agents[2]["name"], agents[who]["name"], text)
            assert text not in str(req.view) and "quote" not in rec
    assert at(DAY + 83, "deal", move="asks_food", ok=True).data["food"] == 1
    sale = at(DAY + 86, "ask", action="sell_to")
    sold = at(DAY + 87, "deal", move="wants_to_buy_food", ok=True)
    assert sale.id in sold.parents and sold.data["coin"] == sale.data["price"]
    assert at(DAY + 56, "receipt", why="gave", to=3).data["coin"] == 1
    refused = at(DAY + 64, "receipt", why="no food to give", to=3)
    assert not refused.data["ok"] and sim._of_player_act(refused.id)

    denied = at(DAY + 66, "ask", action="sayback")
    assert denied.id in at(DAY + 67, "sayback_closed", why="declined").parents
    assert not any(e.kind == "contract" and denied.id in e.parents for e in events)
    invalid = at(DAY + 68, "unheld", why="place")
    assert not any(e.kind == "ask" and invalid.data["line"] in e.parents for e in events)
    assert not any(e.kind == "reply" and invalid.id in e.parents for e in events)
    answer, = [r for r in sim.mind.requests if r.kind == "answer" and r.tick == DAY + 69 and r.agent_id == 8]
    assert "the place they named isn't one in the village" in answer.prompt
    coin = at(DAY + 90, "contract", confirmed=at(DAY + 90, "mind_yesno", read="yes").id)
    assert coin.data["clauses"][0]["what"] == {"coin": 10}
    assert at(DAY + 97, "kept", contract=coin.id).data["gives"] == {"coin": 10}
    dec = at(DAY + 93, "declared", act="come")
    meeting = at(DAY + 93, "contract", declared=dec.id)
    assert [(c["by"], c["to"], c["place"], c["at"]) for c in meeting.data["clauses"]] == [
        (9, 2, "woods", DAY + 108)]
    hungry = at(56, "contract", confirmed=at(56, "mind_yesno", read="yes").id)
    drop, = [e for e in events if e.kind == "resolved" and e.data["contract"] == hungry.id]
    breach, = [e for e in events if e.kind == "breach" and e.data["contract"] == hungry.id]
    assert drop.data["cause"] == breach.data["cause"] == "hungry" and drop.id in breach.parents
    assert "because I was hungry" in breach.data["actor_note"]

    part = at(DAY + 62, "receipt", why="paid", to=3)
    assert part.data["pays"] == 1
    mend = at(DAY + 74, "mended", contract=part.data["toward"][0])
    assert mend.data["payments"] == [part.id] and mend.data["gives"] == {"coin": 3}
    aim, = [e for e in events if e.kind == "life" and e.data.get("aim", {}).get("do") == "collect coin"]
    assert aim.actor == 3 and aim.data["aim"]["on"] == "theirs" and events[aim.parents[0]].kind == "mind_answer"
    end, = [e for e in events if e.data.get("aim_end", {}).get("set") == aim.id]
    assert end.parents == [mend.id] and end.data["aim_end"]["why"] == "settled"
    later, = [r for r in sim.mind.requests if r.kind == "answer" and r.tick == 2 * DAY + 65]
    assert f"Lifetime from {agents[2]['name']} to you — gifts 1, loans 0, promises broken 1, made good 1." in later.prompt
    assert "remaining 2 coin" in later.prompt
    wait, = [e for e in events if e.kind == "step_wait"]
    trigger = events[wait.parents[0]]
    assert trigger.data["when"] == "step" and trigger.tick + 1 == wait.tick and trigger.data["who"] == wait.actor
    assert any(e.kind == "mind_turn" and e.parents == [trigger.id] and e.tick == wait.tick for e in events)
    assert any(e.kind == "intent_step" and e.data["do"] == "seek" for e in events)
    assert any(e.kind == "trigger" and e.data.get("kind") == "reconnect" for e in events)


def check_restart(path, seed, order, log, final_hash):
    run = persist.start(str(path), seed, 25, Script(crash=True), order, script(), workers=4, days=3,
                        **live.core_v2_stakes())
    slow(run.sim)  # reply readings are still pending at their due tick, regardless of thread scheduling
    cut = DAY + (90 if order == "id" else 89)
    run.advance(cut)
    run._snapshot()  # one outstanding draft, plus unsnapshotted tail in the shuffled case
    with pytest.raises(RuntimeError, match="interrupted confirmation"):
        run.advance(DAY + 91)
    run.log.close()
    assert any(e.kind == "said" and e.tick == DAY + 90 for e in read_jsonl(path / "crash.jsonl"))
    resumed = persist.resume(str(path), Script(), workers=4)
    resumed.advance(3 * DAY)
    resumed.finish()
    assert (path / "events.jsonl").read_bytes() == log and resumed.sim.state_hash() == final_hash


@pytest.mark.parametrize("seed", [1, 3, 4, 5, 6])
@pytest.mark.parametrize("order", ["id", "shuffle"])
def test_unified(tmp_path, monkeypatch, seed, order):
    monkeypatch.setattr(persist, "generate_population", population)
    sim = launch(tmp_path / "live", monkeypatch, seed, order, "--core-v2")
    s = sim.state["stakes"]
    assert s["living"]["triggers"] == "wants"
    assert all(s["living"][k] == 1 for k in ("feel", "aim_on", "aim_comes", "persistence", "plan_steps", "proactive"))
    assert all(s["talk"][k] == 1 for k in ("acts", "interpret", "twoway", "sayback", "declare", "answers", "hands", "buy"))
    assert s["memory"]["today"] == s["contracts"]["cause"] == s["hold"]["free"] == 1
    sim.mind = Script()
    check, player = Checker(sim), script()
    for tick in range(3 * DAY):
        assert check.step(player.get(tick, [])) == []
    sim.finish()
    events = sim.events
    assert wants_violations(sim) == cause_violations(events) == typed_violations(sim) == []
    assert sayback_violations(events) == promise_violations(events) == acts_violations(events) == []
    assert paid_violations(sim) == deal_violations(events) == declared_violations(events) == []
    check_story(sim)
    src, dst = tmp_path / "original.jsonl", tmp_path / "replayed.jsonl"
    write_jsonl(events, src)
    back = replay(list(read_jsonl(src)))
    write_jsonl(back.events, dst)
    log = src.read_bytes()
    assert dst.read_bytes() == log and back.state_hash() == sim.state_hash()
    check_restart(tmp_path / "restart", seed, order, log, sim.state_hash())
    counts = Counter(e.kind for e in events)
    print(json.dumps(dict(seed=seed, order=order, ticks=sim.state["tick"], events=len(events), contracts=counts["contract"],
                          saybacks=sum(e.kind == "ask" and e.data["action"] == "sayback" for e in events),
                          turns=counts["mind_turn"], aims=sum(e.kind == "life" and "aim" in e.data for e in events),
                          breaches=counts["breach"], steps=counts["intent_step"], waits=counts["step_wait"],
                          reconnects=sum(e.kind == "trigger" and e.data.get("kind") == "reconnect" for e in events),
                          violations=0, replay="exact", resume="exact", sha256=hashlib.sha256(log).hexdigest())))


def test_engine_130_controls(tmp_path, monkeypatch, before_139):
    # Pinned from origin/main 558e1ed. Only the genesis engine field is normalized for this comparison.
    def digest(sim):
        sim.finish()
        log = "".join(e.to_json() + "\n" for e in sim.events).encode()
        return hashlib.sha256(log.replace(f'"engine":"{ENGINE_VERSION}"'.encode(), b'"engine":"130"', 1)).hexdigest()

    plain = Sim(3, 20, StubMind())
    plain.run(2, {DAY + 60: [dict(kind="fire", family=2)]})
    if before_139:
        assert digest(plain) == "546ed721ac75040fc0af2e9c24eeb36547a92153218bf00ac55659653dde1d1d"
    else:
        assert digest(plain) == "7f21cf82178f1c41e2e4bd457076906f8a54e3ae04b3a5a44fa488218c8cd8d1"
    sandbox = launch(tmp_path / "sandbox", monkeypatch, 1, "id", "--sandbox")
    sandbox.run(3)
    if before_139:
        assert digest(sandbox) == "58986e81045b88ab575f6bfc01a5d7a73dc836023834f659b327f573e0232334"
    else:  # Engine 158: its prompts re-roll the stub's replies (157's, as no_engine_158 gives: 37d8cd9d...)
        assert digest(sandbox) == "024b916e2e8407e1043cc84b595da72c5931de3014253ca39c680990ff0a579a"


def test_batch_and_live_start_the_same_world(tmp_path, monkeypatch):
    flags = ["--core-v2", "--living-who", "3"]
    sim = launch(tmp_path / "live", monkeypatch, 33, "shuffle", *flags)
    assert len(sim.state["stakes"]["living"]["who"]) == 3
    sim.run(1)
    sim.finish()
    write_jsonl(sim.events, tmp_path / "live.jsonl")
    monkeypatch.setattr(sys, "argv", ["run", *flags, "--agents", "25", "--seed", "33", "--order", "shuffle",
                                     "--days", "1", "--out", str(tmp_path / "batch")])
    run.main()
    assert (tmp_path / "live.jsonl").read_bytes() == (tmp_path / "batch" / "events.jsonl").read_bytes()


def play_lines(tmp_path, monkeypatch, lines, *, chip=False, flags=("--core-v2",)):
    """One held speaker in the plaza. Keep the ledger and every receipt real."""
    monkeypatch.setattr(persist, "generate_population", population)
    sim = launch(tmp_path / "pair", monkeypatch, 1, "shuffle", *flags)
    sim.mind = Script()
    check = Checker(sim)
    for tick in range(54):
        actions = script()[DAY + 40] if tick == 40 else []
        assert check.step(actions) == []
    first = len(sim.events)
    if chip:
        assert check.step([dict(kind="act", action="give_coin", target=3)]) == []
    for text, read in lines:
        monkeypatch.setitem(LINES, sim.state["tick"], (3, text, read))
        assert check.step([dict(kind="act", action="say", target=3, text=text)]) == []
        assert check.step() == []
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
    return sim, sim.events[first:]


def test_chips_leave_no_gift_marker_without_typed_hands(tmp_path, monkeypatch):
    flags = ("--interpret", "--twoway", "--typed", "--typed-answers", "--talk-acts",
             "--sayback", "--consent", "private", "--contracts", "--hold", "--hold-free")
    sim, events = play_lines(tmp_path, monkeypatch, [("Good morning!", CHAT)], chip=True, flags=flags)
    reading, = [e for e in events if e.kind == "mind_interpret" and e.data["attempt"] == INTERPRET_LINE]
    assert "tapped" not in reading.data and not typed_violations(sim)
    monkeypatch.setitem(reading.data, "tapped", ["coin"])
    assert typed_violations(sim)


def test_rejected_readings_never_send_a_gift_or_decide_an_ask(tmp_path, monkeypatch):
    sim, events = play_lines(tmp_path, monkeypatch, [
        ("Can you spare four apples?", dict(FOOD, count="4")),
        ("Here, have a spoon.", dict(COIN, what="something else")),
        ("I might bring cheese later.", dict(promise("food"), sure="unsure")),
        ("Here, take 21 coins.", dict(COIN, count="21")),
        ("Tell the baker hello.", CHAT),
    ])
    assert [e.data["why"] for e in events if e.kind == "unheld"] == ["request", "request", "unsure", "unsure"]
    assert len([e for e in events if e.kind == "reply" and e.actor == 3]) == 5
    assert not any(e.kind in ("mind_decide", "mind_hands", "ask", "deal") and e.actor == 3 for e in events)
    assert not any(e.kind == "receipt" and e.actor == 2 and e.data["action"] != "say" for e in events)
    assert not typed_violations(sim)


def test_a_sale_needs_the_price_and_a_separate_yes(tmp_path, monkeypatch):
    sim, events = play_lines(tmp_path, monkeypatch, [
        ("Can I buy a meal for one coin?", FOOD),
        ("Can I buy a meal at your price?", FOOD),
        ("No, thanks.", None),
    ])
    refused, = [e for e in events if e.kind == "mind_answer" and e.data.get("deal", {}).get("withheld") == "price"]
    quote, = [e for e in events if e.kind == "ask" and e.data["action"] == "sell_to"]
    assert quote.tick > refused.tick and quote.data["price"] > 1
    assert len([e for e in events if e.kind == "mind_decide"]) == 1  # same seller, same price, held decision
    assert not any(e.kind == "deal" and e.actor == 3 for e in events)
    assert all(r.buy is None for r in sim.mind.requests)
    decision, = [e for e in events if e.kind == "mind_decide"]
    reading = sim.events[decision.parents[1]]
    monkeypatch.setitem(reading.data["act"], "count", "2")
    assert typed_violations(sim) and acts_violations(sim.events)
    answer = sim.events[quote.parents[0]]
    monkeypatch.setitem(sim.events[answer.parents[1]].data["act"], "price", "1")
    assert deal_violations(sim.events)


def test_chip_then_words_and_repeat_promises_are_not_double_counted(tmp_path, monkeypatch):
    word = ("I'll give you ten coins today at 4pm.", promise("coin", count="10", hour="16"))
    sim, events = play_lines(tmp_path, monkeypatch, [
        ("Here, take the coin.", COIN), word, ("Yes.", None), word,
    ], chip=True)
    chip, = [e for e in events if e.kind == "receipt" and e.actor == 2 and e.data["action"] == "give_coin"
             and e.data["why"] == "gave"]
    assert chip.data["ok"] and sim.events[chip.parents[0]].kind == "act"
    assert any(e.kind == "mind_interpret" and e.data.get("tapped") == ["coin"] for e in events)
    assert sum(e.kind == "contract" and "confirmed" in e.data for e in events) == 1
    assert sum(e.kind == "unheld" and e.data["why"] == "duplicate" for e in events) == 1
