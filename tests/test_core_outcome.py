"""core-outcome (Steering 2026-12-11 04:52Z, plan/living-main-steering.md "Turns off the critical path, Ritaro's stale
wait, and the refused gift"): a core memory of a promise says what came of it, from the ledger, in every prompt that
shows the line; a dawn's "# How I feel" gives the Why lines a turn's has. Ritaro's dawn (seed 18, t184, the living
speed run) showed a loan in its core memories and nothing of the payment that ended it, and set a wait to collect."""
import json

from asiimov.memory import CORE_HEADING, assemble_prompt, core_section
from asiimov.minds import MindReply, StubMind
from asiimov.sim import TICKS_PER_DAY

from asiimov.invariants import Checker
from test_between import village as between_village
from test_contracts import DUSK, force, promise
from test_living import Turns, played, stepped, through_json


def core_of(sim, a):
    """The "# Core memories" section of an answer's prompt to `a`, as the world builds it."""
    p, _ = assemble_prompt(a, sim.state, "answer", "x")
    return p.split(CORE_HEADING, 1)[1].split("\n\n", 1)[0]


def remember(sim, a, line):
    """`a` keeps `line` as its reflection would (Sim._fall_asleep's link), as the newest core memory."""
    refs = sim._core_link(a, line, -TICKS_PER_DAY)
    a["core_refs"] = (a.get("core_refs") or [[] for _ in a["core"]]) + [refs]
    a["core"] = a["core"] + [line]
    return refs


def owed(mind=None, due=DUSK, **rows):
    """The body has promised the villager 3 coin by `due` for 1 food now: an open clause the body owes."""
    sim, me, t = played(mind=mind or StubMind(), **rows)
    force(sim, True)
    stepped(sim, [promise(t, want={"food": 1}, mine={"coin": 3}, due=due)], 2)
    assert sim._owed(me["id"], t["id"])
    return sim, me, t


def test_a_kept_promise_in_a_core_memory_says_it_was_paid_and_when():
    sim, me, t = owed()
    refs = remember(sim, t, f"{me['name']} took 1 food from me and promised me 3 coin by dusk")
    assert [(x["by"], x["to"], x["what"], x["end"]) for x in refs] == [(me["id"], t["id"], {"coin": 3}, None)]
    assert f"(What came of it: {me['name']} still owes me 3 coin by dusk today.)" in core_of(sim, t)
    # the body's own memory says it in its own words
    remember(sim, me, f"I promised {t['name']} 3 coin by dusk")
    assert f"(What came of it: I still owe {t['name']} 3 coin by dusk today.)" in core_of(sim, me)
    new = stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"]}], 1)
    kept = next(e for e in new if e.kind == "kept")
    m = (kept.tick % TICKS_PER_DAY) * 10
    at = f"on Day {kept.tick // TICKS_PER_DAY + 1} at {m // 60:02d}:{m % 60:02d}"
    assert t["core_refs"][-1][0]["end"] == ["kept", kept.tick]
    assert f"(What came of it: {me['name']} paid me the 3 coin {at}.)" in core_of(sim, t)
    assert f"(What came of it: I paid {t['name']} the 3 coin {at}.)" in core_of(sim, me)


def test_a_broken_promise_says_so_until_it_is_made_good():
    sim, me, t = owed(max_turns=0)  # no own turns: one would walk the villager off before the body can make good
    remember(sim, t, f"{me['name']} owes me 3 coin")
    r, k = sim._owed(me["id"], t["id"])[0]
    due = r["clauses"][k]["due"]
    me["inv"]["coin"] = 0  # it can't pay: the word breaks at its due time
    new = stepped(sim, n=due - sim.state["tick"] + 2)
    b = next(e for e in new if e.kind == "breach")
    assert t["core_refs"][-1][0]["end"] == ["broke", b.tick]
    assert f"{me['name']} broke this promise on Day 1 at" in core_of(sim, t) and "has not made good" in core_of(sim, t)
    me["inv"]["coin"] = 10
    new = stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"]}], 1)
    mid = next(e for e in new if e.kind == "mended")
    assert t["core_refs"][-1][0]["end"] == ["mended", mid.tick]
    assert f"{me['name']} broke this promise, then made good on Day 1 at" in core_of(sim, t)


def test_word_of_what_someone_said_and_a_line_with_no_promise_link_nothing():
    sim, me, t = owed()
    assert remember(sim, t, f"{me['name']} told me they promised me 3 coin") == []
    assert remember(sim, t, f"{me['name']} talked with me at the market") == []
    assert remember(sim, t, "I promised myself a rest") == []  # names nobody
    assert "What came of it" not in core_of(sim, t)


def test_a_section_without_links_is_the_bytes_it_was_and_a_clip_never_cuts_an_outcome():
    sim, me, t = owed()
    t["core"] = [f"line {i} " + "x" * 192 for i in range(6)]
    before = CORE_HEADING + core_of(sim, t)
    assert "core_refs" not in t and before == core_section(t, sim.state, 300) and "line 0" not in before
    remember(sim, t, f"{me['name']} took 1 food from me and promised me 3 coin by dusk")
    shown = core_of(sim, t)
    assert shown.rstrip().endswith("by dusk today.)") and shown.count("\n- ") < len(t["core"]), "clipped, as before"


def test_a_line_that_holds_a_newline_keeps_the_outcome_on_its_own_entry_and_an_edit_never_cuts_it():
    """Review of #237, F1: a reflection's line may hold a newline; the outcome still follows the promise's line, not
    the line the newline pushed into its place. And an edit that leaves core as it was doesn't clip it again."""
    sim, me, t = owed()
    t["core"] = ["I walked to the well\nand back home"]
    t["core_refs"] = [[]]
    remember(sim, t, f"{me['name']} took 1 food from me and promised me 3 coin by dusk")
    shown = core_of(sim, t)
    assert "home (What came of it" not in shown and "by dusk (What came of it:" in shown
    t["core"] = [f"line {i}\n" + "x" * 190 for i in range(5)] + t["core"][-1:]
    t["core_refs"] = [[] for _ in range(5)] + t["core_refs"][-1:]
    p, _ = assemble_prompt(t, sim.state, "answer", "x", edit=lambda s: s)
    assert p.split(CORE_HEADING, 1)[1].split("\n\n", 1)[0].rstrip().endswith("by dusk today.)")


class Reflects(Turns):
    """The stub, whose reflection keeps the day's notes that speak of a promise, as 32B's did."""

    def decide(self, req):
        if req.kind != "reflect":
            return super().decide(req)
        core = [r[6:] for r in req.view["recent"] if "owe" in r or "promised" in r][:2]
        return MindReply(json.dumps({"core": core, "summary": "a day"}), "reflects-test", {"temperature": 0}, "stop")


def test_a_reflection_links_its_promise_lines_logs_them_and_replays(tmp_path):
    sim = between_village(n=40)
    sim.mind = Reflects()
    check = Checker(sim)
    while sim.state["tick"] < 2 * TICKS_PER_DAY:
        bad = check.step([])
        assert bad == [], bad
    sim.finish()
    sleeps = [e for e in sim.events if e.kind == "sleep" and e.data.get("refs")]
    assert sleeps, "a night's promise line is linked, in the log"
    linked = [a for a in sim.state["agents"] if any(a.get("core_refs", ()))]
    assert linked and all("What came of it:" in core_section(a, sim.state) for a in linked)
    ends = {x["end"][0] for a in linked for r in a["core_refs"] for x in r if x["end"]}
    assert "kept" in ends
    through_json(sim, tmp_path)


def test_a_dawn_gives_the_why_lines_of_the_people_its_latest_causes_name():
    sim, me, t = played(mind=Turns(), feel=1)
    force(sim, True)
    stepped(sim, [promise(t, want={"food": 1}, mine={"coin": 3}, due=DUSK)], 2)
    stepped(sim, [{"kind": "act", "action": "settle", "target": t["id"]}], 1)
    assert t["life"]["causes"].get(str(me["id"])), "the payment is a cause t keeps"
    block = sim._feel_block(t, sim._dawn_about(t))
    assert f"About {me['name']}:" in block and f"Why: {me['name']} handed you the 3 coin" in block
    assert sim._dawn_about(me) == [] or me["id"] not in sim._dawn_about(me)
