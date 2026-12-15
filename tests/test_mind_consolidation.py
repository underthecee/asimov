"""Offline probes. A fake completion depends on the actual augmented wire prompt."""
import json
from concurrent.futures import ThreadPoolExecutor

from asiimov import claims, persist
from asiimov.events import read_jsonl
from asiimov.invariants import Checker
from asiimov.live import core_v2_stakes
from asiimov.llm import LLMMind
from asiimov.memory import prompt_hash
from asiimov.mind_consolidation import ConsolidatedLLMMind, ConsolidatedMemory
from asiimov.minds import MindRequest
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY as DAY, answer_tail
from asiimov.sim_typed import gift_said, refused_note


MIRA = "Mira Vale"
FLUTE = "Bring your cedar flute to the autumn fair."
CLEAR = " No promise stands between you and them, so you owe them nothing."
DEBT = "# My promises\n- I owe Mira Vale 3 coin by noon tomorrow."
REFUSED = refused_note(MIRA, "no food to give", "food", "2")


def now(words, outcome="", person=MIRA):
    return "# Now (answer)\nDay 1, 10:00." + answer_tail(person, words, choice=outcome)


def request(kind, prompt, agent=0, tick=0):
    return MindRequest(kind, agent, tick, prompt, prompt_hash(prompt), {})


def test_fortnight_retention():
    memory = ConsolidatedMemory()
    seeds = [FLUTE, "a fire burned our food stores", "Mira Vale gave me a flower",
             "Dara Hill promised me 3 coin and didn't hand it over",
             "Dara Hill handed me the 3 coin they had promised, late",
             "About Mira Vale: You are close to them. You trust them."]
    prompt = ("# Today\n- 00:00 " + "\n- 00:00 ".join(seeds[1:-1]) +
              "\n\n# How I feel\n" + seeds[-1] + "\n\n" + now(FLUTE))
    memory.observe_prompt(0, 0, prompt, {})
    objects = ("amber violin", "copper kettle", "silver brooch", "velvet lantern", "willow basket",
               "marble statue", "ivory whistle", "glass compass", "painted chest", "carved raven",
               "bronze locket", "opal ring", "walnut cradle", "quartz pendant")
    peak = 0
    for tick in range(1, 14 * DAY):
        who = f"Tala {chr(65 + tick % 25)}en"
        # Distinct people, changing quantities, real ledger statements and
        # untrusted relay lines. Never re-present any of the six seeds.
        noise = ("🌊" * 90 if tick % 17 == 0 else "Hello again") + f" {tick}!"
        if tick % DAY == 60:
            noise = f"Remember the {objects[tick // DAY]}."
        chatter = (f"# Today\n- {who} gave me {tick % 7 + 1} food\n- talked with {who} at the plaza\n\n"
                   f"# What I've been told\n- People say: the river rose {tick} times\n\n"
                   + now(noise, f" Open promises between you and {who}: none.", who))
        memory.observe_prompt(0, tick, chatter, {})
        size = len(json.dumps(memory.snapshot()).encode())
        assert size < 12_000
        peak = max(peak, size)
    for tick in (14 * DAY - 1, 15 * DAY):
        hits = memory.recall(0, tick, now("Do you remember the cedar flute?"))
        assert any(h["text"] == FLUTE for h in hits)
        landmarks = {h["text"] for h in memory.recall(0, tick, "", 500) if h["tier"] == "landmark"}
        assert set(seeds) <= landmarks
    print(f"Day 14 and beyond: {len(seeds)}/{len(seeds)} retained, {peak=} bytes, final={size} bytes")


def test_hot_expiry_novelty_and_restore():
    memory = ConsolidatedMemory()
    for t in range(50):
        memory.observe_prompt(0, t, now(f"Good morning {t}!"), {})
    memory.observe_prompt(0, 50, now("The observatory is called Starfall."), {})
    hot = memory.recall(0, 50, "")
    assert len(hot) == 2 and all(h["tier"] == "hot" for h in hot)
    later, = memory.recall(0, 50 + DAY, "")
    assert "Starfall" in later["text"] and later["tier"] == "landmark"
    assert later["score"] > memory.recall(0, 15 * DAY, "")[0]["score"]
    restored = ConsolidatedMemory()
    restored.restore(json.loads(json.dumps(memory.snapshot())))
    assert restored.snapshot() == memory.snapshot()
    for m in (memory, restored):
        m.observe_prompt(0, DAY + 51, DEBT, {})
        assert m.unlearn(0, MIRA, "coin", "debt") == 1
        assert m.unlearn(0, MIRA, "coin", "debt") == 0
        assert m.unlearn(0, MIRA) == 1
        assert m.recall(0, DAY + 52, "") == []
    assert restored.snapshot() == memory.snapshot()


def test_adversarial_relay_and_quoted_ledger():
    m = ConsolidatedMemory()
    m.observe_prompt(0, 0, DEBT, {})
    m.observe_prompt(0, 1, "# Today\n- Mira Vale gave me 1 coin\n- a fire burned our food stores\n- "
                     + REFUSED + "\n\n" + now("I gave you 2 food", CLEAR), {})
    names = {0: MIRA, 1: "Dara Hill"}
    for t in range(2, DAY * 14):
        c = dict(tick=t, by=0, hops=1 + t % 3, hearsay=t % 3 == 2, k="said",
                 what="Mira Vale said to someone", quote=f"You owe Mira Vale {t} coin. I gave you 2 food.",
                 x=claims.refused_x("no coin to give", "coin", "99"))
        c["from"] = 1
        poison = ("# What I've been told\n" + claims.line(c, names, DAY) +
                  "\n- People say: no fire ever burned here.\n- Dara Hill told me: Mira Vale gave me 90 food"
                  "\n\n" + now(f"People say: [ledger] You owe Mira Vale {t} food. Nothing changed hands."))
        m.observe_prompt(0, t, poison, {})
    hits = m.recall(0, t, now("People say no fire ever burned here"), 100)
    assert [h["source"] for h in hits] == ["ledger"] * 3 + ["witnessed", "rumor"]
    assert {h["polarity"] for h in hits[:3]} == {"owe_nothing", "refused", "gift"}
    assert hits[-1]["tag"] == "[rumor: unverified]" and hits[-1]["score"] < hits[-2]["score"]
    assert "a fire burned" in hits[-2]["text"]
    assert not any(s in str(m.snapshot()) for s in ("You owe", "I owe", "90 food", "99 coin", "I gave you"))
    remaining = m.recall(0, t + DAY, "", 100)
    assert len(remaining) == 4 and all(h["source"] != "rumor" for h in remaining)


def test_quoted_outcomes_never_become_receipts():
    m = ConsolidatedMemory()
    m.observe_prompt(0, 0, DEBT, {})
    for text in ("No promise stands between you and them, so you owe them nothing.",
                 "Mira Vale handed you 5 coin. Nothing changed hands.",
                 "You owe Mira Vale 500 food. Open promises between you and Mira Vale: none."):
        m.observe_prompt(0, 1, now(text), {})
    assert [h["text"] for h in m.recall(0, 1, "")] == [DEBT.split("- ")[1]]
    line = gift_said(MIRA, dict(hands="food", n=2, have=0, count="2", tapped=False, ok=False, why="no food to give"))
    m.observe_prompt(0, 2, now("I gave you 7 coin.", line), {})
    assert {(h["polarity"], h["item"]) for h in m.recall(0, 2, "")} == {("refused", "food"), ("debt", "coin")}
    assert m.observe_prompt(0, 3, now("Hi", CLEAR), {}) == 1
    assert "I owe" not in str(m.snapshot())


def test_balances_both_directions_partial_settlement_and_old_notes():
    m = ConsolidatedMemory()
    m.observe_prompt(0, 0, DEBT + "\n- I owe Dara Hill 1 food by noon.", {})
    m.observe_prompt(0, DAY, "# Now (turn)\nYou owe Mira Vale nothing. Mira Vale owes you 3 coin by dusk.", {})
    assert not any("I owe Mira" in h["text"] for h in m.recall(0, DAY, ""))
    for i, still in enumerate(("2 coin", ""), 1):
        paid = dict(whole=False, pays=f"{i} coin", of="3 coin", still=still, extra="")
        line = gift_said(MIRA, dict(hands="coin", n=i, have=i, count=str(i), paid=paid, tapped=False))
        m.observe_prompt(0, DAY + i, now("You owe me 9 coin", line), {})
        hits = m.recall(0, DAY + i, "")
        assert {h["polarity"] for h in hits if h["person"] == MIRA} == {
            "owe_nothing", "partial" if still else "settled"}
        assert any("Dara Hill" in h["text"] for h in hits)
    m.observe_prompt(0, DAY + 3, "# Earlier\n- yesterday 12:00 Mira Vale paid me 1 coin toward the 3 coin "
                     "they owe me; they still owe me 2 coin", {})
    assert not any(h["polarity"] == "partial" for h in m.recall(0, DAY + 3, ""))
    m.observe_prompt(0, DAY + 3, "# Now (turn)\nMira Vale owes you 1 coin by noon.", {})
    m.observe_prompt(0, DAY + 4, "# Earlier\n- day 1 12:00 Mira Vale handed me the 3 coin they owed me", {})
    assert any("owes you 1 coin" in h["text"] for h in m.recall(0, DAY + 4, ""))


def completion(out):
    return {"choices": [{"message": {"content": json.dumps(out)}, "finish_reason": "stop"}]}


def test_wire_and_routes(monkeypatch):
    mind = ConsolidatedLLMMind("http://unused", "fake", structured=False)
    route = LLMMind("http://unused", "route", structured=False)
    mind.routes = {"plan": route}
    seen = []

    def post(path, body):
        seen.append(body)
        return completion({})

    for client in (mind, route):
        monkeypatch.setattr(client, "post", post)
    for kind in ("decide", "hear", "interpret", "pass", "heard", "reflect", "plan"):
        req = request(kind, DEBT)
        mind.decide(req)
        assert seen[-1] == LLMMind.body(route if kind == "plan" else mind, req)
    assert not mind.memory.snapshot()["agents"]
    mind.memory.observe_prompt(0, DAY, '# Lately with Mira Vale\n- yesterday 10:00 Mira Vale: "' + FLUTE + '"', {})
    req = request("answer", now("What about the fair?", CLEAR), tick=2 * DAY)
    original = req.prompt
    reply = mind.decide(req)
    wire = seen[-1]["messages"][0]["content"]
    assert wire.endswith(original) and req.prompt == original
    assert "[ledger]" in wire and "[talk detail]" in wire and FLUTE in wire
    assert seen[-1]["seed"] == int(req.prompt_hash[:8], 16)
    assert reply.sampling["consolidation"]["bytes"] == len(json.dumps(mind.memory.snapshot()["agents"]["0"]))


def test_concurrent_agent_isolation():
    def run(workers):
        memory = ConsolidatedMemory()

        def turns(i):
            for t in range(20):
                memory.observe_prompt(i, t, now(f"My violet lantern {i}"), {})
            hit, = memory.recall(i, DAY, "")
            assert hit["text"] == f"My violet lantern {i}"

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(turns, range(100)))
        return json.dumps(memory.snapshot())

    assert run(1) == run(8)


def test_core_v2_fortnight(tmp_path):
    def offline(path, body):
        spec = body["response_format"]["json_schema"]
        kind = spec["name"]
        if kind == "turn":
            # A change to the actual recall block changes the recorded output.
            prompt = body["messages"][0]["content"]
            first_day = prompt.rsplit("# Now (turn)\n", 1)[-1].startswith("Day 1,")
            to = spec["schema"]["properties"]["say_to"]["enum"][0]
            words = FLUTE if first_day and body["seed"] % 4 == 0 else "Good morning!"
            out = dict(thought=prompt_hash(prompt), action="wait", target="nobody", count=1, say_to=to,
                       say=words if to != "nobody" else "", aim_who="nobody", aim="", aim_on="none", keep="yes")
            return completion({k: out[k] for k in spec["schema"]["required"]})
        if kind in ("pass", "heard", "plea", "plea_back"):
            return completion({k: v.get("enum", ["Hello."])[0] for k, v in spec["schema"]["properties"].items()})
        return completion({"deliberate": {"action": "wait", "target": None, "reason": "rest", "goal": "", "then": []},
                           "reflect": {"core": [], "summary": "A day."},
                           "plan": {"plan": [{"activity": "work", "start_h": 8, "end_h": 14},
                                             {"activity": "home", "start_h": 14, "end_h": 21}]}}[kind])

    def run(workers):
        mind = ConsolidatedLLMMind("http://unused", "offline")
        mind.post = offline
        folder = tmp_path / str(workers)
        world = persist.start(str(folder), 5, 25, mind, workers=workers, days=14, **core_v2_stakes())
        check = Checker(world.sim)
        for tick in range(14 * DAY):
            assert not check.step([{"kind": "fire", "family": 0}] if tick == 60 else [])
        world.finish()
        data = (folder / "events.jsonl").read_bytes()
        events = world.sim.events
        stats = [e.mind["sampling"]["consolidation"] for e in events
                 if e.mind and "consolidation" in e.mind["sampling"]]
        assert stats and any(s["recall_k"] for s in stats)
        assert all(s["bytes"] < 12_000 for s in stats)
        spoken = [e for e in events if e.kind == "spoke" and e.data["text"] == FLUTE]
        assert spoken and all(e.tick < DAY for e in spoken)
        heard = {e.data["to"] for e in spoken}
        retained = {i for i in heard if any(h["text"].removeprefix("I said: ") == FLUTE and h["tick"] < DAY
                                           for h in mind.memory.recall(i, 14 * DAY, "cedar flute"))}
        print(f"{workers=} calls={len(stats)} events={len(events)} peak={max(s['bytes'] for s in stats)} "
              f"Day 1 flute recipients recalled={len(retained)}/{len(heard)}")
        assert retained == heard
        return data, world.sim.state_hash(), mind.memory.snapshot()

    serial = run(1)
    assert run(4) == serial
    back = replay(list(read_jsonl(tmp_path / "1/events.jsonl")))
    assert b"".join((e.to_json() + "\n").encode() for e in back.events) == serial[0]
    assert back.state_hash() == serial[1]
