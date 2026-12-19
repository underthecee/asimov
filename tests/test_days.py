"""Remembered days (Core 1; Steering 2026-12-11 15:31Z, plan/three-cores-steering.md; check 6's diagnosis,
results/raw/mind/check6-diagnosis/README.md): in a world whose `memory` stake has `days`, every prompt names the day of
what a villager remembers as its own clock line names days, at the tick it is built ("today", "yesterday", the clock's
"Day N" further off), and lists "# Earlier" in time order. The lines each section keeps are the lines it kept without
the stake, at the same budgets: only the leads and the order change. A world without the stake is the engine before it
but the name (the golden hash in test_world.py)."""
import collections
import json
import re

from asiimov import sim as S
from asiimov.claims import day_name
from asiimov.invariants import Checker
from asiimov.memory import MEMORY_DAYS, STAMP, assemble_prompt, core_section, day_word, days_named, name_days
from asiimov.params import generate_population
from asiimov.persist import start
from asiimov.sim import TICKS_PER_DAY as D, Sim
from asiimov.sim_living import living_stake
from test_living import Turns, through_json
from test_relay import stakes as relay_stakes

CLOCK = re.compile(r"# Now \([a-z_]+\)\nDay (\d+), \d\d:\d\d\.")
NAMED = re.compile(r"- (today|yesterday|Day \d+) (\d\d:\d\d(?:–\d\d:\d\d)?)(?= |$)")  # (F7's run of talks: a span)
TOLD = re.compile(r"- (Today|Yesterday|Day \d+): ")
OUTCOME = re.compile(r"\b(today|yesterday) at (\d\d:\d\d)\b")
MEMORY = ("# Core memories", "# Earlier", "# Today", "# What I've been told", "# Lately with")


def test_a_day_is_named_as_the_clock_line_of_the_same_prompt_names_it():
    now = 2 * D + 80  # the clock says Day 3
    assert day_name(now, D) == "Day 3"
    assert [day_word(d, now) for d in (2, 1, 0)] == ["today", "yesterday", "Day 1"]
    assert day_word(0, D - 1) == "today" and day_word(0, D) == "yesterday", "a day turns at midnight, as the clock's"


def test_only_the_engines_leads_change_and_earlier_is_listed_oldest_first():
    now = D + 82  # Day 2, 13:40
    earlier = ('# Earlier\n- day 2 10:50 Ana asked me for food, and I said no\n- day 1 19:10 went to find Ana\n'
               '- day 1 16:30 Ana said to me: "day 1 16:30 was a fine time"\n- And 2 more.\n- day 2 09:50 rested\n'
               '- day 1 19:10 waited')
    assert name_days("episodes", earlier, now) == (
        '# Earlier\n- yesterday 16:30 Ana said to me: "day 1 16:30 was a fine time"\n- yesterday 19:10 went to find Ana\n'
        '- yesterday 19:10 waited\n- today 09:50 rested\n- today 10:50 Ana asked me for food, and I said no\n'
        '- And 2 more.'), "oldest first, a minute's lines in the order they came, the words after a lead untouched"
    assert name_days("recent", "# Today\n- day 1 23:50 ate\n- 08:00 woke", now) == \
        "# Today\n- yesterday 23:50 ate\n- 08:00 woke", "today's own notes keep their bare time under # Today"
    assert name_days("told", "# What I've been told\n- Day 2: x\n- Day 1: y", now) == \
        "# What I've been told\n- Today: x\n- Yesterday: y"
    assert name_days("lately", '# Lately with Ana\n- day 1 17:00 Ana: "Meet me."', 3 * D) == \
        '# Lately with Ana\n- Day 1 17:00 Ana: "Meet me."', "further off, the clock's own Day N"
    assert name_days("situation", "# Now (answer)\n- day 1 10:00 x", now) == "# Now (answer)\n- day 1 10:00 x"


def villager(state):
    """A villager with an outcome to its core line, Earlier past its budget, and notes on both sides of midnight."""
    a = state["agents"][0]
    a["core"], a["core_refs"] = ["Ana promised to meet me and came late", "12:00 day 1 was busy"], [
        [{"c": 1, "k": 0, "by": 1, "to": 0, "kind": "come", "what": {}, "end": ["mended", D + 48]}], []]
    a["episodes"] = [{"tick": t, "importance": imp, "text": f"day {t // D + 1} {(t % D) * 10 // 60:02d}:"
                      f"{(t % D) * 10 % 60:02d} " + ("Ana said to me: \"" + "words " * 50 + "\"" if imp == 3 else f"note {t}")}
                     for t, imp in ((20, 1), (30, 3), (40, 8), (50, 3), (60, 4), (70, 3), (80, 9), (90, 3), (100, 2),
                                    (110, 3), (D + 10, 5), (D + 30, 3), (D + 40, 1))]
    a["recent"], a["recent_ticks"] = ["23:50 ate late", "08:00 woke"], [D + 143, 2 * D + 48]
    return a


def sections(prompt: str) -> dict:
    return {p.split("\n", 1)[0]: p for p in ("\n\n" + prompt).split("\n\n# ")[1:] for p in ["# " + p]}


def absolute(text: str, now: int) -> list:
    """A key-on section's lines with every lead and outcome day put back as the stake-less engine says them."""
    day = now // D + 1
    num = {"today": day, "yesterday": day - 1, "Today": day, "Yesterday": day - 1}

    def lead(m):
        w = m.group(1)
        return f"- day {num[w] if w in num else w.split()[1]} {m.group(2)}"

    def told(m):
        w = m.group(1)
        return f"- Day {num[w] if w in num else w.split()[1]}: "
    out = []
    for x in text.split("\n")[1:]:
        x = NAMED.sub(lead, x, count=1) if NAMED.match(x) else TOLD.sub(told, x, count=1) if TOLD.match(x) else x
        out.append(OUTCOME.sub(lambda m: f"on Day {num[m.group(1)]} at {m.group(2)}", x))
    return out


def test_a_prompt_keeps_the_lines_it_kept_without_days_named_at_the_same_budget():
    on, off = (generate_population(3, 4) for _ in range(2))
    sims = [Sim(3, 4, Turns(), genesis={**p, "stakes": {**json.loads(json.dumps(S.DEFAULT_STAKES)),
                                                          **({"memory": dict(MEMORY_DAYS)} if k else {})}})
            for p, k in ((on, True), (off, False))]
    for sim in sims:
        sim.state["tick"] = 2 * D + 82  # Day 3, 13:40
        villager(sim.state)
    own = ["day 3 10:50 Ana asked me for food, and I said no", "day 3 09:50 handed Ana the 3 coin I owed",
           "day 2 19:10 went to find Ana, as I promised", "And 4 more."]
    got = [sections(assemble_prompt(sim.state["agents"][0], sim.state, "answer", "Day 3, 13:40. Here.", own=own)[0])
           for sim in sims]
    keyed, plain = got
    assert days_named(sims[0].state) and not days_named(sims[1].state)
    for head in ("# Core memories", "# Earlier", "# Today"):
        k, p = absolute(keyed[head], sims[0].state["tick"]), plain[head].split("\n")[1:]
        assert sorted(k) == sorted(p), head
        assert (k == p) is (head != "# Earlier"), "only Earlier's order changes"
    lines = keyed["# Earlier"].split("\n")[1:]
    assert lines[0].startswith("- Day 1 ") and lines[-1] == "- And 4 more."
    assert len(lines) - len(own) < 8, "Earlier's budget cut lines, so which it kept is tested"
    assert "- yesterday 19:10 went to find Ana, as I promised" in lines and "- today 10:50 Ana asked me" in "\n".join(lines)
    assert [x for x in lines if x.startswith("- today")] == ["- today 09:50 handed Ana the 3 coin I owed",
                                                              "- today 10:50 Ana asked me for food, and I said no"]
    assert keyed["# Today"] == "# Today\n- yesterday 23:50 ate late\n- 08:00 woke"
    ana = sims[0].state["agents"][1]["name"]
    assert keyed["# Core memories"].split("\n")[1:] == [
        f"- Ana promised to meet me and came late (What came of it: {ana} broke this promise, then made good yesterday "
        "at 08:00.)", "- 12:00 day 1 was busy"], "an outcome's day as the clock names it; a mind's own words as written"
    me = sims[0].state["agents"][0]
    assert core_section(me, sims[0].state, now=D + 82).endswith("then made good today at 08:00.)\n- 12:00 day 1 was busy")
    assert core_section(me, sims[0].state, now=3 * D).endswith("then made good on Day 2 at 08:00.)\n- 12:00 day 1 was busy")
    assert core_section(me, sims[0].state) == core_section(me, sims[1].state), "without `now`, as before"


def world(days: bool, seed=5, n=30):
    """A wanting village with promises, relay and talk at work, a body the player holds speaking to whoever is with it
    every two hours it is awake, for three days; the stub's own turns. `days`: the `memory` stake's row."""
    pop = generate_population(seed, n)
    pop["stakes"] = {**relay_stakes(True), "contracts": {"propose": 1, "between": 1}, "meet": dict(S.MEET),
                     "living": living_stake(pop, seed, 0, "wants"), **({"memory": dict(MEMORY_DAYS)} if days else {})}
    sim = Sim(seed, n, Turns(), genesis=pop)
    check = Checker(sim)
    body = None
    while sim.state["tick"] < 3 * D:
        acts = []
        if sim.state["tick"] == D // 2:
            body = next(a["id"] for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None)
            acts = [{"kind": "possess", "agent": body}]
        elif body is not None and sim.state["tick"] % 12 == 0:
            me = sim.state["agents"][body]
            to = [a["id"] for a in sim.state["agents"] if a["id"] != body and not a["asleep"] and not me["asleep"]
                  and a["place"] is not None and a["place"] == me["place"]]
            if to:
                acts = [{"kind": "act", "action": "say", "target": to[sim.state["tick"] % len(to)],
                         "text": "Did you come by to see me yesterday?"}]
        bad = check.step(acts)
        assert bad == [], bad
    return sim


def bare(x):
    """An event's data with every prompt's hash (16 hex digits: memory.prompt_hash) taken out."""
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items()}
    if isinstance(x, list):
        return [bare(v) for v in x]
    return "#" if isinstance(x, str) and re.fullmatch(r"[0-9a-f]{16}", x) else x


def test_a_village_with_days_named_does_what_it_did_without_and_each_prompt_keeps_its_lines(tmp_path):
    keyed, plain = world(True), world(False)
    a, b = keyed.events, plain.events
    assert len(a) == len(b)
    for x, y in zip(a[1:], b[1:]):  # the same world: only the prompts' hashes and the state's (its stakes) differ
        assert (x.tick, x.kind, x.actor, x.parents) == (y.tick, y.kind, y.actor, y.parents)
        assert bare(x.data) == bare(y.data) or x.kind == "checkpoint" and {**x.data, "hash": 0} == {**y.data, "hash": 0}
    reqs = list(zip(keyed.mind.reqs, plain.mind.reqs))
    assert reqs and all((r.tick, r.agent_id, r.kind) == (q.tick, q.agent_id, q.kind) for r, q in reqs)
    seen = collections.Counter()
    for r, q in reqs:
        k, p = sections(r.prompt), sections(q.prompt)
        assert list(k) == list(p)
        clock = CLOCK.search(r.prompt)
        for head in k:
            if not head.startswith(MEMORY):
                assert k[head] == p[head], head
                continue
            now = (int(clock.group(1)) - 1) * D  # the day the prompt's own clock says
            assert sorted(absolute(k[head], now)) == sorted(p[head].split("\n")[1:]), (r.kind, head)
            lines = k[head].split("\n")[1:]
            assert not [x for x in lines if STAMP.match(x)], "no lead says a day the old way"
            if head == "# Earlier":
                when = [(int(x.group(1)[4:]) - 1 if x.group(1).startswith("Day") else now // D - (x.group(1) == "yesterday"),
                         x.group(2)) for x in map(NAMED.match, lines) if x]
                assert when == sorted(when), "oldest first"
            seen[(r.kind, head)] += sum(1 for x in lines if NAMED.match(x) or TOLD.match(x))
    assert {("answer", "# Earlier"), ("answer", "# Lately with"), ("turn", "# Earlier"),
            ("reflect", "# Today")} <= {(kind, h) for (kind, h0), n in seen.items() if n for h in MEMORY
                                        if h0.startswith(h)}, seen
    assert any("- yesterday " in r.prompt and r.kind == "answer" for r, _ in reqs)
    keyed.finish()
    back = through_json(keyed, tmp_path)
    assert days_named(back.state)


def test_a_world_started_with_memory_days_records_the_stake_and_one_without_has_none(tmp_path):
    from asiimov.minds import StubMind
    run = start(str(tmp_path / "on"), 3, 12, StubMind(), mind_kind="stub", memory_days=True)
    assert run.sim.events[0].data["population"]["stakes"]["memory"] == {"days": 1}
    assert json.load(open(tmp_path / "on" / "run.json"))["memory"] == {"days": 1}
    off = start(str(tmp_path / "off"), 3, 12, StubMind(), mind_kind="stub")
    assert off.sim.events[0].data.get("population") is None or "memory" not in off.sim.events[0].data["population"].get("stakes", {})


def test_a_core_line_copied_with_a_day_word_is_stamped_so_the_word_never_lasts():
    sims = []
    for days in (True, False):
        pop = generate_population(3, 4)
        pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), **({"memory": dict(MEMORY_DAYS)} if days else {})}
        sim = Sim(3, 4, Turns(), genesis=pop)
        sim.state["tick"] = 2 * D + 5  # Day 3, 00:50: a reflection after midnight
        a = sim.state["agents"][0]
        a["wake_tick"] = D + 40  # it woke on Day 2
        a["recent"], a["recent_ticks"] = ["23:50 ate late"], [2 * D - 1]
        a["episodes"] = [{"tick": D - 20, "importance": 3, "text": "day 1 20:40 went to find Ana"}]
        sims.append((sim, a))
    (on, a), (off, b) = sims
    # filed after midnight, its prompt's clock read Day 3: its "yesterday" is Day 2, the day the villager woke
    assert on._core_day(a, "yesterday 23:50 ate late") == "day 2 23:50 ate late"
    assert on._core_day(a, "yesterday 09:00 met Ana") == "day 2 09:00 met Ana", "counted from its prompt's own clock"
    assert on._core_day(a, "today 9:00 met Ana") == "day 3 09:00 met Ana"
    # the word alone names the day (Review of #253, F1): a note of another day at the same minute anchors nothing
    assert on._core_day(a, "yesterday 20:40 went to find Ana") == "day 2 20:40 went to find Ana"
    assert on._core_day(a, "Day 1 20:40 went to find Ana") == "day 1 20:40 went to find Ana", "the day it names"
    assert on._core_day(a, "23:50 ate late") == off._core_day(b, "23:50 ate late") == "day 2 23:50 ate late"
    for line in ("I was glad yesterday", "yesterday I met Ana"):
        assert on._core_day(a, line) == line, "a mind's own words are its own"
    assert off._core_day(b, "yesterday 23:50 ate late") == "yesterday 23:50 ate late", "without the stake, as before"
    # F1's case: filed on Day 2 at 21:00, with supper at 19:10 on Day 1 (Earlier) and on Day 2 (today's note)
    a["recent"], a["recent_ticks"] = ["19:10 ate supper at home"], [D + 115]
    a["episodes"].append({"tick": 115, "importance": 1, "text": "day 1 19:10 ate supper at home"})
    assert on._core_day(a, "yesterday 19:10 ate supper at home", D + 126) == "day 1 19:10 ate supper at home"
    assert on._core_day(a, "today 19:10 ate supper at home", D + 126) == "day 2 19:10 ate supper at home"
