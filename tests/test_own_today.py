"""3a, each own act once under its own day (Core 1; Steering 2026-12-12 00:04Z, plan/three-cores-steering.md "paid run
2 read (mind)" point 3a). With the `memory` stake's `today`, an answer's own acts (record-lines (a), own_acts.py) are
placed by their day: yesterday's lead "# Earlier" as record-lines has them; each of today's is in "# Today" at its time,
as its own note where Today shows that note (most acts write their doer one), and in its own line where it doesn't (a
no writes none; a busy day's clip cut its note). Nothing of today leads Earlier, and no act is shown twice. A world
without the row is the engine before it but the name (the golden hash in test_world.py)."""
import json

from asiimov import memory as M
from asiimov.memory import MEMORY_DAYS, MEMORY_TODAY, SECTION_BUDGETS, own_today, place_own
from asiimov.own_acts import OWN_SHOWN, OwnActs, own_days, own_lines, stamp
from asiimov.persist import start
from asiimov.sim import TICKS_PER_DAY as D
from test_contracts import pair
from test_record_lines import ASK, asked, earlier
from test_relay import say


def today_lines(prompt):
    """The lines of a prompt's "# Today"."""
    return prompt.split("\n# Today\n", 1)[1].split("\n\n", 1)[0].split("\n") if "\n# Today\n" in prompt else []


def hm(tick):
    return stamp(tick).split(" ", 2)[2]


def keyed(sim, **rows):
    sim.state["stakes"]["memory"] = {**MEMORY_TODAY, **rows}  # (a test's shortcut) as a world started with it holds it
    return sim


def test_a_no_and_a_gift_of_today_are_shown_once_each_in_today_and_not_in_earlier():
    sim, me, t, mind = pair()
    keyed(sim)
    r1 = asked(sim, me, t, False)
    r2 = asked(sim, me, t, True)
    say(sim, t, ASK)
    p = mind.of("answer", t["id"])[-1].prompt
    no, gave = f"{me['name']} asked me for food, and I said no", f"gave 1 food to {me['name']}, who asked"
    today = today_lines(p)
    assert today.count(f"- {hm(r1.tick)} {no}") == 1, "a no wrote its sayer no note: its own line, at its time"
    assert today.count(f"- {hm(r2.tick)} {gave}") == 1, "a gift is shown as its own note, and not again"
    assert today.index(f"- {hm(r1.tick)} {no}") < today.index(f"- {hm(r2.tick)} {gave}"), "in time order"
    assert not [x for x in earlier(p) if no in x or gave in x], "nothing of today leads Earlier"
    assert [(x[0], x[2]) for x in sim._own_lines(t)] == [(r2.tick, False), (r1.tick, True)]


def test_without_the_row_the_same_acts_lead_earlier_as_record_lines_has_them():
    sim, me, t, mind = pair()
    r1 = asked(sim, me, t, False)
    say(sim, t, ASK)
    p = mind.of("answer", t["id"])[-1].prompt
    assert earlier(p)[0] == f"- {stamp(r1.tick)} {me['name']} asked me for food, and I said no"
    assert not own_today(sim.state) and sim._own_lines(t) == [f"{stamp(r1.tick)} {me['name']} asked me for food, and I said no"]


def test_with_no_own_acts_the_row_changes_nothing():
    prompts = []
    for on in (False, True):
        sim, me, t, mind = pair()
        if on:
            keyed(sim)
        say(sim, t, ASK)
        prompts.append(mind.of("answer", t["id"])[-1].prompt)
    assert prompts[0] == prompts[1]


# ---------------------------------------------------------------- place_own on its own
def agent_with(notes):
    """A villager whose "# Today" holds `notes`, [(tick, words)], in the order they came."""
    return {"recent": [f"{hm(t)} {w}" for t, w in notes], "recent_ticks": [t for t, _ in notes], "episodes": []}


def test_an_own_act_whose_note_the_clip_cut_is_shown_in_its_own_line_and_never_cut():
    now = D + 120  # Day 2, 20:00
    notes = [(D + 40 + i, f"talked with Ana at the plaza about the weather and the harvest, note {i}") for i in range(40)]
    gift = (D + 41, "gave 1 food to Ana, who asked")
    notes.insert(2, gift)
    a, state = agent_with(notes), {"tick": now}
    full = "# Today\n" + "\n".join(f"- {r}" for r in a["recent"])
    clipped = M._clip(full, SECTION_BUDGETS["recent"])
    assert f"- {hm(gift[0])} {gift[1]}" not in clipped, "the morning's notes are cut by Today's budget"
    own = [(gift[0], f"{stamp(gift[0])} {gift[1]}", False)]
    text, lead, drop = place_own(a, state, own)
    lines = text.split("\n")
    assert lines.count(f"- {hm(gift[0])} {gift[1]}") == 1 and lines[1] == f"- {hm(gift[0])} {gift[1]}", \
        "before every note Today kept, all of them later"
    assert text.replace(f"\n- {hm(gift[0])} {gift[1]}", "", 1) == clipped, "Today's own notes are as it clipped them"
    assert lead == [] and drop == {own[0][1]}


def test_the_clip_keeps_whole_the_tick_of_an_own_acts_note():
    now = D + 120
    notes = [(D + 40 + i, f"talked with Ana at the plaza about the weather and the harvest, note {i}") for i in range(40)]
    clipped = M._clip("# Today\n" + "\n".join(f"- {hm(t)} {w}" for t, w in notes), SECTION_BUDGETS["recent"])
    first = next(i for i, (t, w) in enumerate(notes) if f"- {hm(t)} {w}" in clipped)
    t0 = notes[first][0]
    gift = "gave 2 food to Ana, who asked" + " for her children" * 12  # longer than the clip's room before its kept lines
    notes.insert(first, (t0, gift))  # the same tick as the first note the clip keeps, just before it
    a = agent_with(notes)
    plain = M._clip("# Today\n" + "\n".join(f"- {r}" for r in a["recent"]), SECTION_BUDGETS["recent"])
    assert gift not in plain and f"- {hm(t0)} {notes[first + 1][1]}" in plain, "the clip cuts the tick in two"
    text, _, _ = place_own(a, {"tick": now}, [(t0, f"{stamp(t0)} {gift}", False)])
    lines = text.split("\n")
    assert lines[1] == f"- {hm(t0)} {gift}" and lines.count(lines[1]) == 1, \
        "its tick's notes kept whole: the note is shown, once, with no own line beside it"
    assert lines[2:] == plain.split("\n")[1:]


def test_yesterdays_acts_lead_earlier_capped_and_one_whose_note_is_still_in_today_is_shown_there_only():
    now = 2 * D + 2  # Day 3, 00:20: awake past midnight, before the bedtime fold
    late = (2 * D - 2, "gave 2 coin to Ana")  # Day 2 23:40, its note still in Today
    a = agent_with([late, (2 * D + 1, "talked with Ana")])
    a["recent"][0] = f"{hm(late[0])} {late[1]}"
    own = [(2 * D + 1, f"{stamp(2 * D + 1)} Ana asked me for food, and I said no", True),
           (late[0], f"{stamp(late[0])} {late[1]}", False)] + \
          [(D + 10 + i, f"{stamp(D + 10 + i)} act {i}", True) for i in range(OWN_SHOWN, -1, -1)]
    text, lead, drop = place_own(a, {"tick": now}, own)
    assert text.split("\n") == ["# Today", f"- day 2 {hm(late[0])} {late[1]}", f"- {hm(2 * D + 1)} talked with Ana",
                                f"- {hm(2 * D + 1)} Ana asked me for food, and I said no"], \
        "yesterday's note where it is, today's no after its tick's notes"
    assert lead == [f"{stamp(D + 10 + i)} act {i}" for i in range(OWN_SHOWN, 0, -1)] + ["And 1 more."]
    assert f"{stamp(late[0])} {late[1]}" not in lead


def test_an_earlier_line_that_is_an_act_of_today_is_not_shown_there():
    sim, me, t, mind = pair()
    keyed(sim)
    r = asked(sim, me, t, True)
    line = f"{stamp(r.tick)} gave 1 food to {me['name']}, who asked"
    t["episodes"].append({"tick": r.tick, "importance": 4, "text": line})  # (a test's shortcut) filed after midnight
    t["recent"], t["recent_ticks"] = [], []
    say(sim, t, ASK)
    p = mind.of("answer", t["id"])[-1].prompt
    assert "- " + line not in earlier(p)
    assert today_lines(p).count(f"- {hm(r.tick)} gave 1 food to {me['name']}, who asked") == 1


def test_an_act_of_today_whose_note_is_in_earlier_in_other_words_is_shown_once():
    """Review F1 on #261: a kept meeting's note names the place ("met X in the woods, as I promised") where own_acts
    says "went to find X, as I promised". Filed into Earlier after midnight on its own day, it is known by its tick."""
    from test_plans import GO, planned, planning, run_to
    sim, me, t, mind = planning()
    keyed(sim)
    v = planned(sim, me, t)
    run_to(sim, v["due"] + 2, {k: GO for k in range(sim.state["tick"], v["due"] + 2)})
    k = next(e for e in sim.events if e.kind == "kept" and e.actor == t["id"])
    noted = [r for r, at in zip(t["recent"], t["recent_ticks"]) if at == k.tick]
    assert noted and all(stamp(k.tick).split(" ", 2)[2] in r for r in noted)
    assert not [x for _, x, _ in sim._own_lines(t) if x.split(" ", 2)[2] in noted], "the words differ (the case)"
    for r, at in zip(t["recent"], t["recent_ticks"]):  # (a test's shortcut) the fold after midnight
        t["episodes"].append({"tick": at, "importance": 4, "text": f"day {at // D + 1} {r}"})
    t["recent"], t["recent_ticks"] = [], []
    p, _ = M.assemble_prompt(t, sim.state, "answer", f"{me['name']} is here.", own=sim._own_lines(t))  # as Sim's
    assert [x for x in today_lines(p) if x.startswith(f"- {hm(k.tick)} ")] == \
        [f"- {hm(k.tick)} went to find {me['name']}, as I promised"]
    assert not [x for x in earlier(p) if f" {hm(k.tick)} " in x], "its note is not shown again in Earlier"


def test_with_remembered_days_today_keeps_bare_times_and_earlier_is_in_time_order():
    sim, me, t, mind = pair()
    keyed(sim, **MEMORY_DAYS)
    r = asked(sim, me, t, False)
    say(sim, t, ASK)
    p = mind.of("answer", t["id"])[-1].prompt
    assert f"- {hm(r.tick)} {me['name']} asked me for food, and I said no" in today_lines(p)
    assert not [x for x in earlier(p) if "asked me for food" in x]


def test_own_days_holds_every_act_of_today_and_yesterday_newest_first():
    acts = [(1, 10, "a"), (2, D + 5, "b"), (3, 2 * D + 1, "c")] + [(4 + i, 2 * D + 2, f"d{i}") for i in range(OWN_SHOWN)]
    out = own_days(acts, {2}, 2 * D + 3)
    assert [x[1] for x in out] == [f"{stamp(2 * D + 2)} d{i}" for i in range(OWN_SHOWN - 1, -1, -1)] + \
        [f"{stamp(2 * D + 1)} c", f"{stamp(D + 5)} b"], "no cap: Today shows every one"
    assert [x[2] for x in out][-1] is True and not any(x[2] for x in out[:-1])
    assert [x[1] for x in out[:2]] == own_lines(acts, 2 * D + 3)[:2]


def test_the_quiet_acts_are_the_nos_that_write_their_sayer_no_note():
    sim, me, t, mind = pair()
    r1, r2 = asked(sim, me, t, False), asked(sim, me, t, True)
    ix = OwnActs(sim.events)
    ix.read(sim.state["agents"])
    assert r1.id in ix.quiet and r2.id not in ix.quiet


def test_a_world_started_with_the_row_records_it(tmp_path):
    from asiimov.minds import StubMind
    for days, want in ((False, {"today": 1}), (True, {"days": 1, "today": 1})):
        out = tmp_path / f"w{int(days)}"
        run = start(str(out), 3, 12, StubMind(), memory_today=True, memory_days=days)
        assert run.sim.state["stakes"]["memory"] == want and own_today(run.sim.state)
        assert json.loads((out / "run.json").read_text())["memory"] == want
    run = start(str(tmp_path / "w2"), 3, 12, StubMind(), memory_days=True)
    assert run.sim.state["stakes"]["memory"] == {"days": 1} and not own_today(run.sim.state)
