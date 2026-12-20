"""scripts/check1_ledger.py: check 1 (prompt vs ledger) on Engine 157, the sealed kit's rules plus E155 to E157's.

The world tests run the tool as its users do: one world a subprocess, the kit's local fake model server ($0, no
network beyond loopback), the sealed kit read and never written. One self-test world of each standing set must read
0 contradictions, 0 unparsed and 0 unknown lines, replay identical, breach no invariant, and catch every
contradiction it plants in real prompts: an aim's "since then" lied about, a fake maker, a bogus "between you", a
"heard this already" from someone who never told it, a wrong "Here: N people", a compacted talk row with a talk too
many, a season a day off, a keep field in a turn about no promise. An existing world's log is read by replay too, and
a world with Engine 157's keys (core-v2, civic, standing, market commission) is read by replay with a plant in every
prompt: its kept words heard of, its commission, its lifetime lines and a promise turn's keep field. So are two
worlds with a trade aim's row (aim_trade), a stand-in mind that names trade sides in its aims and a held body's civic
acts: the trade sides a turn owes and an aim's end once its good moved, the reconnect turn, the feel blocks' days ago
and four causes, a gift to the village and work for someone as notes and as the claims of those who saw or got it,
the market's sale of food and the granary's meals. So are three played --core-v2 worlds, a held body talking to
villagers ($0: StubMind, or a stand-in reader of the body's lines): the gate's "Nothing changes hands in this talk."
where mind_interpret reads the lines (G-a), and where a line asked for what the engine couldn't hold, with the note
said before it (G-b, G-c). The same worlds read a reply that may settle a debt and so is told no such sentence, a
typed payment's line and a refused promise (contracts.py:747). So is a --core-v2 --civic world with Engine 158's
hearth through a hard winter: its hearth and shelf notes, each against its event, and each turned into another. The
KNOWN faults are Engine 157's and older (KNOWN_UNTIL): Engine 158 fixed both. The rest are fast: the kit is untouched,
the tool's words of time are the engine's, the census owns every kind of line Engine 157 says (the notes and refusals
read from the engine's own words) and nothing new, the season is owed from Engine 157 on (a 156 log reads as it did),
and the hooks keep the engine's interpret signature and put every wrapper back.
"""
import collections
import hashlib
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "scripts" / "check1_ledger.py"
KIT = ROOT / "docs" / "handoff" / "check1-kit"
T_BASE = "results/tools/c1-ledger/c1_ledger-v4-12-apart-aimon-comes-refgift-today.py"  # the sealed tool it runs
SETS = ("paid", "wants", "aimcomes")


def _tool():
    """The tool as a module, without writing bytecode anywhere (it reads the kit, which stays as sealed)."""
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("check1_ledger_under_test", TOOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = old


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run(args, tmp, timeout=900):
    env = {**os.environ, "TMPDIR": str(tmp)}
    return subprocess.run([sys.executable, "-I", "-B", str(TOOL), *args], cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=timeout)


def _sealed(T, name):
    old = sys.dont_write_bytecode
    try:
        return T.load_kit_module(T.BASE_TOOL, name)
    finally:
        sys.dont_write_bytecode = old


# ------------------------------------------------------------------------------------------------ the kit
def test_the_kit_is_untouched():
    """Every file KIT-SHA256SUMS lists hashes as listed, no bytecode sits in the kit, and git sees no file of it
    changed, added or ignored (the kit's own results/tools/c1-ledger/SHA256SUMS is one KIT-SHA256SUMS leaves out)."""
    listed = {}
    for ln in (KIT / "KIT-SHA256SUMS").read_text().splitlines():
        if ln.strip():
            sha, rel = ln.split(None, 1)
            listed[rel.strip().removeprefix("./")] = sha
    assert len(listed) > 30 and T_BASE in listed
    bad = [rel for rel, sha in listed.items() if _sha(KIT / rel) != sha]
    assert not bad, bad[:10]
    assert not list(KIT.rglob("__pycache__"))
    git = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--ignored", "--", str(KIT)],
                         capture_output=True, text=True)
    if git.returncode == 0:  # a checkout without git still has the hashes above
        assert git.stdout == "", git.stdout[:2000]


def test_the_tool_reads_the_files_the_kit_seals():
    T = _tool()
    sums = {ln.split(None, 1)[1].strip().removeprefix("./"): ln.split(None, 1)[0]
            for ln in (KIT / "KIT-SHA256SUMS").read_text().splitlines() if ln.strip()}
    for rel, sha in T.PINS.items():
        assert sums[rel] == sha == _sha(KIT / rel), rel


# ------------------------------------------------------------------------------------------------ its words
def test_the_tools_words_of_time_are_the_engines():
    from asiimov.sim_living import clock_words, when_words
    from asiimov.sim_voice import heard_when
    T = _tool()
    for now in (0, 143, 144, 300, 700, 1000):
        for t in range(0, now + 1, 7):
            assert T.when_words(t, now) == when_words(t, now)
            assert T.heard_when(t, now) == heard_when(t, now)
            assert T.clock(t) == clock_words(t)


def test_cut_out_takes_a_sentence_and_the_space_beside_it():
    T = _tool()
    s = "A said hi. You heard this already, from B at 09:00. You know C."
    a = s.index("You heard")
    b = s.index(" You know")
    assert T.cut_out(s, a, b) == "A said hi. You know C."
    assert T.cut_out("Only this. Then.", 0, len("Only this.")) == "Then."


def test_the_census_owns_engine_157s_lines_and_nothing_new():
    T = _tool()
    own = T.owner_of
    assert own("now", "Hunger 9/9.") == "state"
    assert own("now", "Makers: crafters (you, N and 9 more), healers (N), woodcutters (N).") == "makers"
    assert own("now", "At midnight the village chest takes 9 in 9 of the coin you hold over 9.") == "tithe"
    assert own("now", "Here: 9 people.") == own("now", "Here with you: P+ and 9 others.") == "here"
    assert own("now", "Today between you: they gave you 9 X (9:9); nothing else changed hands.") == "between"
    assert own("now", "You heard this already, from N at 9:9.") == "heard"
    assert own("now", "Why it is your turn: about N, you meant to: G (set yesterday); since then: x.") == "life"
    assert own("now", "Your action happens now. work goes to your work.") == "say"
    assert own("now", "Your hoe is nearly worn out.") == "unread"
    assert own("now", "You just offered N X.") == "unread"
    assert own("now", "You just offered to sell 9 X.") == "unread"
    assert own("now", "You just offered to trade 9 X.") == "unread"
    # Engine 157's own lines a 158 re-roll said first in the standing sets: an ask the holder awaits (sim_talk.py:1554)
    # and a tapped gift (sim_typed.gift_said, sim_typed.py:144), with an answer tail's lowercase suffixes joined on
    assert own("now", "You just asked N for 9 X, and have not yet heard their answer.") == "unread"
    assert own("now", "N has just handed you coin. says is what you say back to N, aloud, in one line.") == "unread"
    assert own("head", "# What I mean to do") == "aims"
    assert own("head", "# Today's plan") == own("head", "# My intentions") == "state"  # read by this tool alone
    assert own("head", "# People I know") == "relnote"  # its affinities by state/, its tags and notes sealed
    # Engine 157's lines, and the E156-era ones first read with it, each owned by the rule that reads it
    assert own("now", "Season: day 9 of 9 in the year; the harvest is in 9 days, then 9 days of winter (fields yield "
                      "nothing); your share of the household's winter meals is 9.") == "season"
    assert own("now", "Season: day 9 of 9 in the year.") == "season"
    assert own("now", "At the market you get 9 X for each meal sold while you are at work there; there is no "
                      "wage.") == "commission"
    assert own("now", "N is here.") == "here"
    assert own("now", "N, N are sick at home and the house has no remedies.") == "choose"
    assert own("now", "That promise stands. says is what you say back to N, aloud, in one line.") == "tail"
    assert own("act", "- keep: yes if you will keep the promise this turn is about, no if you will not.") == "keep"
    assert own("act", T.TRADE_LINE) == own("act", T.TRADE_LINE + T.TRADE_TAIL) == "trade"  # F3b's trade-only line
    assert own("act", "- aim_on: if that aim is about one of these, which one it is about; else none.") == "say"
    assert own("now", "Why it is your turn: you last spoke with N at least a day ago.") == "life"  # reconnect
    # the gate's sentence (G-a, G-b) and a typed payment's line (sim_typed.gift_said), each read by its rule
    assert own("now", "Nothing changes hands in this talk.") == own("now", "You answer N now.") == "feel"
    for s in ("N has just paid you the 9 X they owed you.", "N paid you the 9 X they owed you just now.",
              "N paid you 9 X just now, toward the 9 X they owe you; they still owe you 9 X.",
              "N has just paid you 9 X, the last of the 9 X they owed you.", "The other 9 X is a gift.",
              "The other 9 X+ is a gift.", "N has just paid you the 9 hoe they owed you."):
        assert own("now", s) == "typed_paid", s
    # G-c: every sentence of the notes said where the engine couldn't hold what a line asked, and the refusal of a
    # promise for each reason the engine has words for (contracts.py:747), read from the engine's own words
    from asiimov import contracts as CT, sim as S, sim_twoway as TW
    notes = {s for x in [*TW.UNHELD_ANSWER.values(), TW.UNHELD_ASK, TW._NOT_BOOKED, S.BRING_UNHELD]
             for s in T.sentences(x)}
    assert len(notes) >= 5 and "Tell them no." not in notes
    for s in notes:  # each owned: unheld_note's, but for one instruction OWNERS took already (say)
        assert own("now", s) in ("unheld_note", "say"), s
    assert [s for s in notes if own("now", s) == "say"] == [
        "Do not claim a debt was paid, or agree to a new deal or promise."]
    for r in [*CT.LATER_WHY.values(), *S.OFFER_WHY.values()]:
        assert own("now", f"You can't agree to this, as {r}.") == "promise_refusal", r
    assert own("now", "You can't agree to this now.") == "promise_refusal"
    assert own("now", "Tell them no.") == "say"
    # a line, a section or an instruction no rule has taken: unknown until an entry takes it
    assert own("now", "You can't agree to this, as the goat ate it.") is None
    assert own("now", "The goat paid you 9 X.") is None
    assert own("now", "N paid you 9 X for the bread.") is None
    assert own("now", "Your goat is hungry.") is None
    assert own("now", "Season of goats: day 9.") is None
    assert own("head", "# My goats") is None
    assert own("act", "- goat_who: the goat you feed now.") is None


def test_the_season_is_read_against_the_year_and_owed_from_engine_157_on():
    """F8a's sentence as the engine says it reads true and a day off is season/day; an Engine 157 economy line
    without it is season/missing, and an older engine's owes none (a 156 log reads as it always did)."""
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    B = _sealed(T, "c1_sealed_season")
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 2, StubMind())
    body = sim._economy(sim.state["agents"][0])
    m = re.search(r" Season: day 1 of [^.]*\.", body)
    assert m, body
    ctx = {"agent": 0, "kind": "turn", "tick": sim.state["tick"], "idx": len(sim.events)}
    for engine, text, want in ((157, body, {}), (157, body[:m.start()] + body[m.end():], {"missing": 1}),
                               (156, body[:m.start()] + body[m.end():], {}),
                               (157, body.replace("Season: day 1 of", "Season: day 2 of"), {"day": 1})):
        chk = Modern(B.Log(sim.events, sim.events[0], None))
        chk.live, chk.engine = sim, engine
        chk.season_check(0, text, ctx)
        assert {s: n for (c, s), n in chk.count.items() if c == "season" and s != "lines"} == want, (engine, text)


def test_the_hooks_keep_the_engines_interpret_signature_and_put_everything_back():
    """Engine 134's `tapped` made the sealed 7-argument wrapper a TypeError on every interpret filing."""
    from asiimov import memory as M, sim as S, sim_choose as CH, sim_interpret as SIN, sim_living as LV
    from asiimov import sim_talk as TK, sim_voice as V
    T = _tool()
    B = _sealed(T, "c1_sealed_under_test")
    names = [(SIN.Interpret, "_interp_file"), (SIN.Interpret, "_interp_said"), (S.Sim, "__init__"),
             (S.Sim, "_request"), (S, "assemble_prompt"), (V, "assemble_prompt"), (CH, "assemble_prompt"),
             (S, "assemble_decide"), (TK, "assemble_decide"), (LV, "life_prompt")]
    before = [getattr(o, n) for o, n in names]
    engine = list(inspect.signature(SIN.Interpret._interp_file).parameters.values())
    with T.Hooks(B, None, {}, 0, T.make_classes(B)):
        wrapped = list(inspect.signature(SIN.Interpret._interp_file).parameters.values())
        assert [(p.name, p.default) for p in wrapped[1:]] == [(p.name, p.default) for p in engine[1:]]
        assert S.assemble_prompt is not M.assemble_prompt
    assert [getattr(o, n) for o, n in names] == before


# ------------------------------------------------------------------------------------------------ worlds
@pytest.fixture(scope="module")
def selftest(tmp_path_factory):
    """One self-test world of each set (seed 3, the fake model, fly; every third prompt planted)."""
    tmp = tmp_path_factory.mktemp("c1")
    out = tmp / "out"
    r = _run(["--set", "all", "--job", "mutate34", "--seeds", "3", "--minds", "fake", "--arms", "fly", "--jobs", "3",
              "--out", str(out), "--json"], tmp)
    assert r.stdout, r.stderr[-3000:]
    return json.loads(r.stdout), r.returncode, out


def test_each_standing_set_reads_clean(selftest):
    from asiimov.sim import ENGINE_VERSION
    summary, code, out = selftest
    assert summary["engine"] == str(ENGINE_VERSION)
    for s in SETS:
        st = summary["sets"][s]
        assert st["crashed"] == [] and st["worlds"] == 1, st["crashed"]
        assert st["replay"] == {"identical": 1}
        assert st["invariant_breaches"] == 0 and st["errors"] == 0
        assert st["bad"] == {}, st["bad"]  # no contradiction, nothing unparsed, no unknown line
        assert st["passed"], s
    assert code == 0
    assert (out / "summary.json").exists() and (out / "worlds.jsonl").exists() and (out / "shapes.json").exists()


def test_only_registered_faults_are_known(selftest):
    T = _tool()
    for s in SETS:
        assert set(selftest[0]["sets"][s]["known"]) <= {f"known/{k}" for k in T.KNOWN}


def test_the_rules_read_lines(selftest):
    """Each rule read real lines: a check that read nothing would pass on any engine."""
    for s in SETS:
        lines = selftest[0]["sets"][s]["lines"]
        for cls in ("between", "makers", "tithe", "here", "heard", "state", "choose", "now", "note",
                    "compact", "season", "keep"):  # the last three: Engine 157's F7, F8a and every turn's keep field
            assert lines.get(cls, 0) > 0, (s, cls)
    for s in ("wants", "aimcomes"):  # the sets whose worlds hold aims
        assert selftest[0]["sets"][s]["lines"]["since"] > 0


def test_every_planted_contradiction_is_caught(selftest):
    T = _tool()
    tried, controls = {}, {}
    for s in SETS:
        st = selftest[0]["sets"][s]
        assert st["plants_caught"], st["mutations_missed"]
        for k, (c, n) in st["mutations"].items():
            if k.startswith(T.PLANTS):
                assert c == n, (s, k, st["mutations_missed"].get(k))
                tried[k] = tried.get(k, 0) + n
        for k, (flagged, n) in st["controls"].items():  # the same fact in other true words: never reported
            assert flagged == 0, (s, k, st["mutations_missed"].get(k))
            controls[k] = controls.get(k, 0) + n
    assert controls.get("here/people_true", 0) > 0, controls  # "Here: N people." with N right is read as true
    named = {
        "an aim's since then lied about": ("since/block_changed", "since/why_changed"),
        "an aim's since then dropped or added": ("since/block_dropped", "since/block_added", "since/why_dropped"),
        "a fake maker": ("makers/fake",),
        "a bogus between you": ("between/added", "between/changed", "between/day", "between/turn_changed"),
        "a between you dropped": ("between/dropped", "between/turn_dropped"),
        "a fake heard already": ("heard/added", "heard/teller", "heard/when"),
        "a wrong Here: N people": ("here/people", "here/count", "here/life_more", "here/life_name"),
        "a wrong tithe": ("tithe/rate", "tithe/added", "tithe/dropped"),
        "a wrong state fact": ("state/hunger", "state/carry", "state/place", "state/family", "state/price"),
        "a wrong affinity, plan or intention": ("state/affinity", "state/plan", "state/intent"),
        "a wrong choose fact": ("choose/holds", "choose/price", "choose/sick_names"),
        "a compacted talk row lied about": ("compact/count", "compact/partner", "compact/last", "compact/day"),
        "a wrong season": ("season/day", "season/share", "season/harvest", "season/dropped"),
        "a keep field in a turn about no promise": ("keep/added",),
        "a lifetime line where the world keeps none": ("lifetime/added",),
        "an N is here. of one met face to face": ("here/fact_met",),
    }
    for what, fams in named.items():
        assert all(tried.get(f, 0) > 0 for f in fams), (what, {f: tried.get(f, 0) for f in fams})


def test_an_existing_world_is_read_by_replay(tmp_path):
    """--log: a log asiimov.run wrote, replayed with every prompt read (no model); a log cut short fails."""
    world = tmp_path / "world"
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-B", "-m", "asiimov.run", "--agents", "12", "--days", "2", "--seed", "2",
                          "--goods", "--goods-stall", "--living", "--living-triggers", "wants", "--contracts",
                          "--contracts-between", "--typed", "--sandbox", "--out", str(world)],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-2000:]
    r = _run(["--log", str(world / "events.jsonl"), "--json"], tmp_path)
    st = json.loads(r.stdout)["sets"]["log"]
    assert r.returncode == 0 and st["passed"] and st["replay"] == {"identical": 1} and st["bad"] == {}
    assert st["lines"]["between"] > 0 and st["lines"]["since"] > 0 and st["lines"]["state"] > 0
    cut = tmp_path / "cut.jsonl"
    cut.write_text("".join((world / "events.jsonl").read_text().splitlines(True)[:-1]))  # no `end`
    r = _run(["--log", str(cut), "--json"], tmp_path)
    st = json.loads(r.stdout)["sets"]["log"]
    assert r.returncode == 1 and not st["passed"] and list(st["replay"])[0].startswith("differs")


def test_a_world_with_engine_157s_keys_reads_clean_and_catches_every_plant(tmp_path):
    """--log --mutate 1 on a world with Engine 157's keys (--core-v2 --civic --standing --market-commission), which
    no standing set's world has: its kept words heard of (K2), a trader's commission (K3), the feel blocks' lifetime
    lines (persistence) and a promise turn's keep field are read with the season and the compacted talk rows, none is
    reported, and every contradiction planted in them, in every prompt, is caught."""
    world = tmp_path / "world"
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-B", "-m", "asiimov.run", "--agents", "12", "--days", "3", "--seed", "31",
                          "--core-v2", "--civic", "--standing", "--market-commission", "--out", str(world)],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-2000:]
    r = _run(["--log", str(world / "events.jsonl"), "--mutate", "1", "--json"], tmp_path)
    st = json.loads(r.stdout)["sets"]["log"]
    assert st["replay"] == {"identical": 1} and st["bad"] == {} and st["known"] == {}, st["bad"]
    assert r.returncode == 0 and st["passed"]
    for cls in ("kept", "commission", "lifetime", "keep", "season", "compact", "between", "since", "state"):
        assert st["lines"].get(cls, 0) > 0, cls
    T = _tool()
    ours = {k: v for k, v in st["mutations"].items() if k.startswith(T.PLANTS)}
    assert all(c == n for c, n in ours.values()), {k: (v, st["mutations_missed"].get(k)) for k, v in ours.items()
                                                    if v[0] < v[1]}
    for fam in ("kept/teller", "kept/victim", "kept/who", "kept/both", "commission/rate", "commission/dropped",
                "commission/added", "lifetime/count", "lifetime/dropped", "lifetime/added", "keep/added",
                "keep/dropped", "season/day", "season/share", "season/harvest", "season/dropped", "compact/count",
                "compact/partner", "compact/last"):
        assert ours.get(fam, (0, 0))[1] > 0, fam
    assert all(f == 0 for f, _ in st["controls"].values()), st["controls"]


# A $0 world for Engine 158's hearth (F-C, argv: out): a --core-v2 --civic world, seed 6, through a hard winter, the
# shelf holding one wood and each winter morning's chance case falling (winter_pm 999)
HEARTH_WORLD = r'''
import sys
from asiimov import persist
from asiimov.minds import StubMind
from asiimov.sim import HEARTH
from asiimov.world import core_v2_stakes
hearth = {**HEARTH, "shelf": {"wood": 1, "remedy": 3}, "winter_pm": 999}
run = persist.start(sys.argv[1], 6, 25, StubMind(), days=7, **{**core_v2_stakes(civic=True), "hearth": hearth})
run.advance(7 * 144)
run.finish()
'''


def test_engine_158s_hearth_notes_read_clean_and_every_plant_in_them_is_caught(tmp_path):
    """--log --mutate 1 on HEARTH_WORLD: "lit the hearth" (the household's own wood), "lit the hearth with wood from
    the village shelf", "the hearth was cold tonight" and "took a remedy from the village shelf" are each read
    against its event, none is reported, nothing is known (Engine 158 fixed both KNOWN faults), and every hearth note
    turned into another (own wood as the shelf's and back, a cold one as lit) is caught."""
    world, out = tmp_path / "world", tmp_path / "out"
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-B", "-c", HEARTH_WORLD, str(world)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-2000:]
    r = _run(["--log", str(world / "events.jsonl"), "--mutate", "1", "--out", str(out), "--json"], tmp_path)
    st = json.loads(r.stdout)["sets"]["log"]
    assert st["replay"] == {"identical": 1} and st["bad"] == {} and st["known"] == {}, st["bad"]
    assert r.returncode == 0 and st["passed"] and st["plants_caught"]
    cover = json.loads((out / "worlds.jsonl").read_text().splitlines()[0])["cover"]
    for k in ("note/hearth_lit", "note/hearth_shelf", "note/hearth_cold", "note/shelf_remedy"):
        assert cover.get(k, 0) > 0, k  # a rule that read nothing would pass on any engine
    T = _tool()
    ours = {k: v for k, v in st["mutations"].items() if k.startswith(T.PLANTS)}
    assert all(c == n for c, n in ours.values()), {k: (v, st["mutations_missed"].get(k)) for k, v in ours.items()
                                                    if v[0] < v[1]}
    for fam in ("note/hearth_shelf", "note/hearth_own", "note/hearth_cold"):
        assert ours.get(fam, (0, 0))[1] > 0, fam


# A $0 world for Engine 157's own lines (argv: out seed agents body days for, `for` -1 for one beside the body): a
# stand-in mind that names a trade side in its aims, which StubMind never does, in a world with aim_trade; a held
# body that gives the village chest 2 coin, then the store 1 food, works the field plot for a villager of another
# household, hands them its food, sells food at the market and lets the body go.
WORLD_157 = r'''
import json, re, sys
from asiimov import persist
from asiimov.inhabitant import view
from asiimov.minds import MindReply, StubMind
from asiimov.world import core_v2_stakes


class TradeMind(StubMind):
    def decide(self, req):
        r = super().decide(req)
        side = req.kind == "turn" and next((x for x in req.view["life"].get("aim_on", ())
                                            if x.startswith(("selling ", "buying "))), None)
        out = json.loads(r.raw_output) if side else {}
        if not side or out.get("aim_who", "nobody") != "nobody":
            return r
        m = re.match(r"^selling (.+?) ([a-z]+)$", side) or re.match(r"^buying [a-z]+ from (.+)$", side)
        out.update(aim_who=m.group(1), aim="trade with them", aim_on=side)
        return MindReply(json.dumps(out), r.model, r.sampling, r.finish_reason)


out, (seed, agents, body, days, other) = sys.argv[1], map(int, sys.argv[2:7])
run = persist.start(out, seed, agents, TradeMind(), "id", days=days,
                    **core_v2_stakes(living_who=0, civic=True, standing=True, market_commission=True,
                                     living_aim_trade=True))
sim, step, t_work = run.sim, "possess", 0
me = sim.state["agents"][body]
fam = sim.state["families"][me["family"]]["members"]
run.advance(48)
while sim.state["tick"] < days * 144:
    t, acts = sim.state["tick"], []
    if step == "possess":
        acts, step = [{"kind": "possess", "agent": body}], "plaza"
    elif step == "plaza" and me["route"] is None:
        if me["place"] == "plaza":
            acts, step = [{"kind": "act", "action": "give_chest", "count": 2}], "food"
        else:
            acts = [{"kind": "act", "action": "go_to", "place": "plaza"}]
    elif step == "food":
        acts, step = [{"kind": "act", "action": "give_chest", "count": 1, "what": "food"}], "plot"
    elif step == "plot":
        plot = next(r for r in sim.state["sources"]["list"] if r["kind"] == "plot")
        if plot["id"] in view(sim, body)["offer"].get("work_at", []):
            if other < 0:
                other = next((a["id"] for a in sim.state["agents"] if a["id"] not in fam and not a["asleep"]
                              and sim._near(me, a)), next(a["id"] for a in sim.state["agents"] if a["id"] not in fam))
            acts, step, t_work = [{"kind": "act", "action": "work_at", "source": plot["id"], "for": other}], "work", t
        elif me["route"] is None:
            acts = [{"kind": "act", "action": "walk", "to": plot["at"]}]
    elif step == "work":
        if sum(e.kind == "produce" and "for" in e.data for e in sim.events) >= 2 or t - t_work > 120:
            acts, step = [{"kind": "act", "action": "give_food", "target": other}], "market"
    elif step == "market" and me["route"] is None:
        if me["place"] == "market":
            acts, step = [{"kind": "act", "action": "sell_food", "count": 1}], "release"
        else:
            acts = [{"kind": "act", "action": "go_to", "place": "market"}]
    elif step == "release":
        acts, step = [{"kind": "release"}], "free"
    run.player[t] = acts
    run.advance(t + 1)
run.finish()
'''


def test_engine_157s_own_lines_read_clean_and_every_plant_in_them_is_caught(tmp_path):
    """--log --mutate 1 on two WORLD_157 worlds (between them, every line below is said): none of their lines is
    reported, and every contradiction planted in them, in every prompt, is caught. Read: a turn's trade sides
    (F3b) and an aim's end once its good moved (its note), the reconnect turn, a feel block's days ago and its four
    causes (persistence), a gift to the village and work done for someone (the notes of who did it, the claims of
    who saw or got it), the market's sale of food and a meal from the village granary (E2B, K1)."""
    T = _tool()
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    cover, tried = collections.Counter(), collections.Counter()
    for seed, agents, days, other in ((6, 16, 6, -1), (4, 20, 5, 8)):
        world, out = tmp_path / f"world{seed}", tmp_path / f"out{seed}"
        run = subprocess.run([sys.executable, "-B", "-c", WORLD_157, str(world), str(seed), str(agents), "3",
                              str(days), str(other)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        assert run.returncode == 0, run.stderr[-2000:]
        r = _run(["--log", str(world / "events.jsonl"), "--mutate", "1", "--out", str(out), "--json"], tmp_path)
        st = json.loads(r.stdout)["sets"]["log"]
        assert st["replay"] == {"identical": 1} and st["bad"] == {} and st["known"] == {}, (seed, st["bad"])
        assert r.returncode == 0 and st["passed"], seed
        ours = {k: v for k, v in st["mutations"].items() if k.startswith(T.PLANTS)}
        assert all(c == n for c, n in ours.values()), {k: (v, st["mutations_missed"].get(k)) for k, v in ours.items()
                                                        if v[0] < v[1]}
        assert all(f == 0 for f, _ in st["controls"].values()), st["controls"]
        tried.update({k: n for k, (_, n) in ours.items()})
        cover.update(json.loads((out / "worlds.jsonl").read_text().splitlines()[0])["cover"])
    for k in ("trade/offered", "note/trade_settled", "note/trade_sold", "note/trade_bought", "life/want_reconnect",
              "feel/days_ago", "feel/history", "claim/gave_chest", "claim/worked_for", "note/chest_gave",
              "note/sold_food", "note/granary_kin", "note/worked_out", "note/worked_in"):
        assert cover[k] > 0, k  # a rule that read nothing would pass on any engine
    for fam in ("trade/turned", "trade/good", "trade/who", "trade/dropped", "trade/dropped_all", "trade/added",
                "trade/tail", "trade/line", "note/trade_count", "note/trade_verb", "note/trade_who",
                "life/reconnect_who", "feel/days_ago", "feel/history_dropped", "feel/history_when",
                "note/civic_gift_count", "note/civic_gift_into", "note/civic_sold", "note/civic_worked_for",
                "note/civic_worked_at", "note/civic_worked_by", "note/civic_granary", "claim/civic_seen",
                "claim/civic_where"):
        assert tried[fam] > 0, fam


# A $0 played --core-v2 world (argv: out seed agents body days lines gap mode [to]). The held body says `lines` lines,
# `gap` ticks apart or more between 08:00 and 18:00, to those beside it at the plaza. plain: StubMind reads them (as
# chat). rich: a stand-in reader reads the body's six lines as the model is asked to (chat, tells, a price inquiry, an
# ask for food, an answer yes, a gift of coin, which pays toward what the giver owes where it owes); then the body asks
# for a delivery none can promise and offers one about to eat 1 coin now for all the food it can spare later. follow:
# StubMind; the body greets `to`, one who owes it, `lines` times wherever it goes.
PLAYED = r'''
import json, sys
from asiimov import persist
from asiimov.minds import MindReply, StubMind
from asiimov.world import core_v2_stakes

PLAIN = ["Good morning! How are you today?", "Do you have any food to spare today?", "What are you working on?",
         "The weather is fine today.", "Have you seen anything interesting lately?", "I hope your family is well."]
RICH = [("Good morning! How are you today?", {"act": "chat"}),
        ("I heard the market has bread today.", {"act": "tells", "what": "nothing"}),
        ("How much would you charge for 1 food?", {"act": "offers_buy", "what": "food", "count": "1"}),
        ("Could you spare 1 food for me?", {"act": "asks", "what": "food", "count": "1"}),
        ("Yes, that sounds right to me.", {"act": "answers", "answer": "yes"}),
        ("Here, take 1 coin.", {"act": "gives", "what": "coin", "count": "1"})]
BRING = ("Could you bring me 1 food tomorrow?", {"act": "proposes", "by": "listener", "what": "food", "count": "1",
                                              "sure": "unsure"})
READS = dict(RICH + [BRING])


class Reader(StubMind):
    """StubMind, but each line of READS is read as READS says (StubMind reads none of them so)."""
    sim = None

    def decide(self, req):
        r = super().decide(req)
        text = req.kind == "interpret" and self.sim.events[req.view["interpret"]["line"]].data.get("text")
        if text not in READS:
            return r
        return MindReply(json.dumps({**json.loads(r.raw_output), **READS[text]}), r.model, r.sampling, r.finish_reason)


out, (seed, agents, body, days, lines, gap), mode = sys.argv[1], map(int, sys.argv[2:8]), sys.argv[8]
to = int(sys.argv[9]) if mode == "follow" else -1
mind = Reader() if mode == "rich" else StubMind()
run = persist.start(out, seed, agents, mind, "id", days=days, **core_v2_stakes())
sim = mind.sim = run.sim
ag = sim.state["agents"]
me = ag[body]
run.advance(48)
step, last, said = "possess", -99, 0


def near():
    return [x for x in ag if x["id"] != body and not x["asleep"] and sim._near(me, x)]


def due(t):  # the first noon or dusk five hours off or more
    return min(d * 144 + s for d in (t // 144, t // 144 + 1) for s in (72, 108) if d * 144 + s - t >= 30)


while sim.state["tick"] < days * 144:
    t, acts = sim.state["tick"], []
    hour = (t % 144) // 6
    if step == "possess":
        acts, step = [{"kind": "possess", "agent": body}], "plaza" if to < 0 else "follow"
    elif step == "plaza" and me["route"] is None:
        if me["place"] == "plaza":
            step = "talk"
        else:
            acts = [{"kind": "act", "action": "go_to", "place": "plaza"}]
    elif step == "talk" and 8 <= hour < 18 and t - last >= gap and me["place"] == "plaza":
        if said == lines:
            step = "bring" if mode == "rich" else "done"
        elif near():
            pick = near()[said % len(near())]
            text = RICH[said % len(RICH)][0] if mode == "rich" else PLAIN[said % len(PLAIN)]
            acts, said, last = [{"kind": "act", "action": "say", "target": pick["id"], "text": text}], said + 1, t
    elif step == "bring" and 8 <= hour < 18 and t - last >= gap and near():  # a delivery none can promise
        acts, step, last = [{"kind": "act", "action": "say", "target": near()[0]["id"], "text": BRING[0]}], "offer", t
    elif step == "offer" and 8 <= hour < 16 and t - last >= gap and me["inv"]["coin"] >= 1:
        # 1 coin now for all the food one about to eat can spare, by a later noon or dusk: in its tick its hunger
        # grows, it eats, then it answers, and the meal leaves it nothing to spare (contracts.py:747's refusal)
        v = next((x for x in near() if 2 <= x["inv"]["food"] <= 4 and not sim._between(body, x["id"])
                  and x["needs"]["hunger"] + x["body"]["metabolism"] // 100 >= 500 and t < x["sleep_tick"]), None)
        if v is not None:
            acts, step = [{"kind": "act", "action": "offer", "target": v["id"], "give": {"coin": 1}, "want": {},
                           "later": {"give": {}, "want": {"food": v["inv"]["food"] - 1}, "due": due(t)}}], "done"
    elif step == "follow" and me["route"] is None and not ag[to]["asleep"]:  # greet `to` wherever it goes
        if sim._near(me, ag[to]) and t - last >= gap and said < lines:
            acts, said, last = [{"kind": "act", "action": "say", "target": to, "text": PLAIN[0]}], said + 1, t
        elif not sim._near(me, ag[to]) and ag[to]["place"] not in (None, me["place"]):
            acts = [{"kind": "act", "action": "go_to", "place": ag[to]["place"]}]
    run.player[t] = acts
    run.advance(t + 1)
run.finish()
print(json.dumps({"said": said, "step": step}))
'''


def _played(tmp_path, *argv):
    """A PLAYED world read by replay with a plant in every prompt (--log --mutate 1): it reads clean, every plant of
    this tool's is caught and no control is reported. Its summary, its coverage and what the body did."""
    world, out = tmp_path / "world", tmp_path / "out"
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-B", "-c", PLAYED, str(world), *map(str, argv)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-2000:]
    r = _run(["--log", str(world / "events.jsonl"), "--mutate", "1", "--out", str(out), "--json"], tmp_path)
    st = json.loads(r.stdout)["sets"]["log"]
    assert st["replay"] == {"identical": 1} and st["bad"] == {} and st["known"] == {}, st["bad"]
    assert r.returncode == 0 and st["passed"] and st["plants_caught"]
    T = _tool()
    ours = {k: v for k, v in st["mutations"].items() if k.startswith(T.PLANTS)}
    assert all(c == n for c, n in ours.values()), {k: (v, st["mutations_missed"].get(k)) for k, v in ours.items()
                                                    if v[0] < v[1]}
    assert all(f == 0 for f, _ in st["controls"].values()), st["controls"]
    cover = collections.Counter(json.loads((out / "worlds.jsonl").read_text().splitlines()[0])["cover"])
    return st, cover, json.loads(run.stdout.strip().splitlines()[-1])


def test_a_played_core_v2_worlds_plain_talk_is_told_its_gate(tmp_path):
    """G-a: twelve lines said at the plaza in a --core-v2 world, each read by mind_interpret as chat and answered
    with the gate's "Nothing changes hands in this talk.": none is reported (the sealed rule, which knows only
    mind_hands, reported each as unread), and the sentence dropped from each answer, by the sealed plant and by
    this tool's, is caught: 12/12."""
    st, cover, did = _played(tmp_path, 1, 25, 23, 3, 12, 8, "plain")
    assert did == {"said": 12, "step": "done"}
    assert st["mutations"]["feel/gate"] == [12, 12]
    assert st["mutations"]["feel/gate_unified_dropped"] == [12, 12]
    assert st["mutations"]["feel/gate_settle_stray"][1] > 0
    assert cover["feel/gate"] == 12 and cover["feel/gate_unified"] >= 12


def test_a_richer_played_world_reads_clean_and_every_plant_in_it_is_caught(tmp_path):
    """G-a to G-c and contracts.py:747 on 24 lines a stand-in reader reads (chat, tells, a price inquiry, an ask for
    food, an answer yes, a gift of coin that pays part of a debt), a delivery none can promise and a refused
    promise. No line is reported, and every plant in them is caught: the gate's sentence dropped where it is owed
    and added where the line was no plain talk, the note swapped, dropped and added, a payment's sum, goods, rest,
    form and payer, and the refusal's reason changed, the refusal dropped and one added."""
    st, cover, did = _played(tmp_path, 7, 25, 18, 3, 24, 6, "rich")
    assert did == {"said": 24, "step": "done"}
    c, n = st["mutations"]["feel/gate"]
    assert c == n > 0
    for k in ("feel/gate_unified", "feel/gate_unheld_unheld", "feel/gate_unheld_bring", "feel/gate_before_gift",
              "unheld_note/unheld", "unheld_note/bring", "census/unheld_note", "typed_paid/still", "census/typed_paid",
              "promise_refusal/nothing_to_spare", "census/promise_refusal"):
        assert cover[k] > 0, k  # a rule that read nothing would pass on any engine
    for fam in ("feel/gate_unified_dropped", "feel/gate_unified_added", "feel/gate_unheld_dropped",
                "unheld_note/swapped", "unheld_note/dropped", "unheld_note/added", "typed_paid/pays", "typed_paid/of",
                "typed_paid/still", "typed_paid/form", "typed_paid/who", "promise_refusal/reason",
                "promise_refusal/dropped", "promise_refusal/added"):
        assert st["mutations"].get(fam, (0, 0))[1] > 0, fam


def test_a_reply_that_may_settle_a_debt_is_told_no_gate(tmp_path):
    """A held body greets one who owes it and holds the goods: the answers that may settle the debt now (declare's
    `settle`) are told no "Nothing changes hands in this talk.", none is reported, and the sentence added to each
    is caught."""
    st, cover, did = _played(tmp_path, 7, 25, 15, 2, 6, 6, "follow", 18)
    assert did["said"] == 6
    assert cover["feel/gate_settle"] > 0
    assert st["mutations"]["feel/gate_settle_what"][1] > 0
    c, n = st["mutations"]["feel/gate_settle_added"]
    assert c == n == cover["feel/gate_settle"]


def test_decide_at_none_only_applies_to_decide_prompts():
    """known/decide_at_none only covers the decide prompt builder, and only to Engine 157 (KNOWN_UNTIL): a non-decide
    'You are at None.' fails state/place, and from Engine 158 on (sim_talk.DECIDE_WHERE) so does a decide prompt's."""
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    B = _sealed(T, "c1_sealed_decide_none")
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 2, StubMind())
    sim.state["agents"][0]["place"] = None
    sim.state["agents"][0]["route"] = None
    assert T.KNOWN_UNTIL == 157
    for engine, place, known in ((157, 2, 1), (158, 3, 0)):
        chk = Modern(B.Log(sim.events, sim.events[0], None))
        chk.live, chk.engine = sim, engine
        for i, kind in enumerate(("turn", "deliberate", "decide")):
            chk.state_facts(0, "You are at None.", {"agent": 0, "kind": kind, "tick": i + 1, "idx": i + 1})
        res = chk.results()["by_class"]
        assert res.get("state", {}).get("place", 0) == place, engine
        assert res.get("known", {}).get("decide_at_none", 0) == known, engine


def test_the_choose_clock_is_known_only_to_engine_157():
    """The goods choose call's 'Day 0, 03:00.' at Day 1, 03:10 is known/choose_clock to Engine 157 (KNOWN_UNTIL)
    and from Engine 158 on (sim_choose.CHOOSE_CLOCK) the clock fault it is, now/clock; the right clock reads clean."""
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    B = _sealed(T, "c1_sealed_choose_clock")
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 2, StubMind())
    for engine, head, want in ((157, "Day 0, 03:00.", {("known", "choose_clock")}),
                               (158, "Day 0, 03:00.", {("now", "clock")}), (158, "Day 1, 03:10.", set())):
        chk = Modern(B.Log(sim.events, sim.events[0], None))
        chk.engine = engine  # no live world: the clock alone
        chk.choose(f"# Now (choose)\n{head}\n", 0, 19, 1)
        assert {(c, s) for (c, s), n in chk.count.items() if s != "lines" and n} == want, (engine, head)


def test_answer_only_owners_are_caught_in_turns_fragments_and_extras():
    """B1: unheld_note, promise_refusal and typed_paid never pass silently in non-answer prompts, as lone/incomplete
    fragments, as unparseable payment lines, or as duplicate/extra notes."""
    from asiimov import sim as S, sim_twoway as TW
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    B = _sealed(T, "c1_sealed_b1")
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 4, StubMind())
    n1 = sim.state["agents"][1]["name"]
    paid_line = f"{n1} paid you 1 coin just now, toward the 2 coin they owe you; they still owe you 1 coin."
    refusal_line = "You can't agree to this, as you have no food to spare. Tell them no."

    def bads(fn):
        chk = Modern(Modern.Log(sim.events, sim.events[0], None))
        chk.live = sim
        fn(chk)
        return {(c, s): v for (c, s), v in chk.count.items() if s != "lines"}

    ctx_turn = {"agent": 0, "kind": "turn", "tick": 5, "idx": len(sim.events)}
    for line, cls in (
        (TW.UNHELD_ANSWER["goods"].strip(), "unheld_note"),
        (TW.UNHELD_ANSWER["duplicate"].strip(), "unheld_note"),
        (S.BRING_UNHELD.strip(), "unheld_note"),
        (refusal_line, "promise_refusal"),
        (paid_line, "typed_paid"),
    ):
        got = bads(lambda chk, ln=line: chk.tail(0, "turn", f"Day 1, 00:50. {ln}", ctx_turn))
        assert got.get((cls, "not_answer"), 0) >= 1, (line, got)

    base = f'{n1} said to you: "hi". You answer {n1} now. Nothing changes hands in this talk.'
    ctx_ans = {"agent": 0, "kind": "answer", "tick": 5, "idx": len(sim.events)}
    for extra, cls, sub in (
        (" No new promise was recorded from that line; nothing changed hands.", "unheld_note", "stray"),
        (TW.UNHELD_ASK, "unheld_note", "stray"),
        (TW._NOT_BOOKED, "unheld_note", "stray"),
        (" The other 1 coin is a gift.", "typed_paid", "stray"),
        (" You can't agree to this, as you have no food to spare.", "promise_refusal", "stray"),
    ):
        got = bads(lambda chk, ex=extra: chk.tail(0, "answer", base + ex, ctx_ans))
        assert got.get((cls, sub), 0) >= 1, (extra, got)

    # An unparseable payment line is no longer swallowed by OWNERS ("typed_paid"); census reports it as unknown/now.
    prompt = f"# Now\nDay 1, 00:50. {base} {n1} paid you 2 coin for the bread.\n"
    got = bads(lambda chk: chk.check(prompt, 0, "answer", 5, len(sim.events)))
    assert got.get(("unknown", "now"), 0) >= 1, got

    # Second unheld note, second payment line, and second refusal line are all caught as extra.
    got = bads(lambda chk: chk.unheld_note(
        0, base + TW.UNHELD_ANSWER["goods"] + TW.UNHELD_ANSWER["terms"], ctx_ans, TW.UNHELD_ANSWER["goods"]))
    assert got.get(("unheld_note", "extra"), 0) >= 1, got
    got = bads(lambda chk: chk.typed_paid(0, f"{base} {paid_line} {paid_line}", ctx_ans))
    assert got.get(("typed_paid", "extra"), 0) >= 1, got
    got = bads(lambda chk: chk.promise_refusal(0, f"{base} {refusal_line} {refusal_line}", ctx_ans))
    assert got.get(("promise_refusal", "extra"), 0) >= 1, got


def test_typed_paid_rejects_stale_and_other_payer_payments():
    """B2: typed_paid rejects both a stale payment from the speaker and a real earlier payment from someone else."""
    from asiimov.events import Event
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    B = _sealed(T, "c1_sealed_b2")
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 4, StubMind())
    evs = list(sim.events)
    if "talk" not in (evs[0].data.get("population", {}).get("stakes") or {}):
        pop = dict(evs[0].data["population"])
        pop["stakes"] = {**pop.get("stakes", {}), "talk": {"typed": 1, "hands": 1, "acts": 1, "sayback": 1}}
        evs[0] = Event(0, 0, "genesis", "rule", None, {**evs[0].data, "population": pop}, [])

    def add(tick, kind, actor, data, parents=()):
        e = Event(len(evs), tick, kind, "rule", actor, data, list(parents))
        evs.append(e)
        return e.id

    h, sp, other = 0, 1, 2
    ns, no = sim.state["agents"][sp]["name"], sim.state["agents"][other]["name"]
    c_sp = add(10, "contract", h, {"parties": [h, sp], "with": sp, "clauses": [
        {"by": sp, "to": h, "kind": "hand", "what": {"coin": 2}, "due": 72, "state": "open", "event": None}]})
    c_ot = add(10, "contract", h, {"parties": [h, other], "with": other, "clauses": [
        {"by": other, "to": h, "kind": "hand", "what": {"coin": 2}, "due": 72, "state": "open", "event": None}]})
    s_old_sp = add(20, "said", sp, {"with": h, "text": "Here is 1 coin"})
    mh_sp = add(20, "mind_hands", h, {"read": {"hands": "coin", "count": "1", "owed": "no"}}, [s_old_sp])
    add(20, "receipt", sp, {"action": "give_coin", "to": h, "coin": 1, "pays": 1, "toward": [c_sp, 0],
                            "ok": True, "why": "paid"}, [mh_sp])
    s_old_ot = add(25, "said", other, {"with": h, "text": "Here is 1 coin"})
    mh_ot = add(25, "mind_hands", h, {"read": {"hands": "coin", "count": "1", "owed": "no"}}, [s_old_ot])
    add(25, "receipt", other, {"action": "give_coin", "to": h, "coin": 1, "pays": 1, "toward": [c_ot, 0],
                               "ok": True, "why": "paid"}, [mh_ot])
    # Later plain greeting from `sp` to `h`: no gift reading on this line.
    s_now = add(40, "said", sp, {"with": h, "text": "Good morning!"})
    add(40, "mind_interpret", h, {"attempt": "line", "read": {"act": "chat"}}, [s_now])
    idx = len(evs)
    chk = Modern(Modern.Log(evs, evs[0], None))
    chk.live = sim
    chk.request_now = (h, "answer", {"occasion": {"why": "spoken", "who": sp}}, [s_now])
    ctx = {"agent": h, "kind": "answer", "tick": 40, "idx": idx}

    stale = f'{ns} said to you: "Good morning!". You answer {ns} now. {ns} paid you 1 coin just now, toward the 2 coin they owe you; they still owe you 1 coin.'
    chk.typed_paid(h, stale, ctx)
    assert chk.count.get(("typed_paid", "no_payment"), 0) == 1, dict(chk.count)

    chk2 = Modern(Modern.Log(evs, evs[0], None))
    chk2.live = sim
    chk2.request_now = (h, "answer", {"occasion": {"why": "spoken", "who": sp}}, [s_now])
    wrong = f'{ns} said to you: "Good morning!". You answer {ns} now. {no} paid you 1 coin just now, toward the 2 coin they owe you; they still owe you 1 coin.'
    chk2.typed_paid(h, wrong, ctx)
    assert chk2.count.get(("typed_paid", "who"), 0) == 1, dict(chk2.count)

    # Non-debt receipts (plain gift "gave" without `toward`, and "offer") return None from paid_said without KeyError.
    s_gift = add(45, "said", sp, {"with": h, "text": "Here, take 1 coin."})
    mh_gift = add(45, "mind_hands", h, {"read": {"hands": "coin", "count": "1", "owed": "no"}}, [s_gift])
    add(45, "receipt", sp, {"action": "give_coin", "to": h, "coin": 1, "ok": True, "why": "gave"}, [mh_gift])
    offer_rid = add(46, "receipt", sp, {"action": "offer", "to": h, "ok": True, "why": "offered"})
    idx_gift = len(evs)
    chk3 = Modern(Modern.Log(evs, evs[0], None))
    chk3.live = sim
    assert chk3.paid_said(offer_rid) is None
    chk3.request_now = (h, "answer", {"occasion": {"why": "spoken", "who": sp}}, [s_gift])
    gift_as_paid = (f'{ns} said to you: "Here, take 1 coin.". You answer {ns} now. '
                    f'{ns} paid you 1 coin just now, toward the 2 coin they owe you; they still owe you 1 coin.')
    chk3.typed_paid(h, gift_as_paid, {"agent": h, "kind": "answer", "tick": 45, "idx": idx_gift})
    assert chk3.count.get(("typed_paid", "no_payment"), 0) == 1, dict(chk3.count)


def test_settle_exemption_reads_declare_not_prompt(tmp_path):
    """B3: settle exemption reads request_now declare['settle'] + world state, never prompt text alone."""
    from asiimov import persist
    from asiimov.minds import StubMind
    from asiimov.world import core_v2_stakes
    T = _tool()
    B = _sealed(T, "c1_sealed_b3")
    _, Modern, _ = T.make_classes(B)
    run = persist.start(str(tmp_path / "w"), 1, 4, StubMind(), "id", days=2, **core_v2_stakes())
    sim = run.sim
    h, sp = 0, 1
    ns = sim.state["agents"][sp]["name"]
    base_body = f'{ns} said to you: "Hello.". You answer {ns} now.'
    plain_prompt = 'For kind=answer: {"says":"..."}'

    def run_gate(req_declare, prompt, body):
        chk = Modern(Modern.Log(sim.events, sim.events[0], None))
        chk.live = sim
        chk.prompt_now = prompt
        chk.request_now = (h, "answer", {"occasion": {"why": "spoken", "who": sp}, "declare": req_declare}, [])
        ctx = {"agent": h, "kind": "answer", "tick": sim.state["tick"], "idx": len(sim.events), "prompt": prompt}
        chk.feel_gate(h, body, ctx)
        return {(c, s): v for (c, s), v in chk.count.items() if s != "lines"}

    # No settle offered by engine: injecting "settle":"no|yes" into prompt must NOT excuse missing gate.
    injected = 'For kind=answer: {"settle":"no|yes","says":"..."}'
    got = run_gate({}, injected, base_body)
    assert got.get(("feel", "gate_settle_stray"), 0) == 1, got

    # Real debt owed by h to sp with 1 food in hand: schema omission and wrong amount must both fail.
    sim.state["agents"][h]["inv"]["food"] = 5
    sim.state["agents"][sp]["asleep"] = False
    cid = len(sim.events)
    sim.state.setdefault("contracts", {"open": [], "mending": []})["open"].append({
        "id": cid, "parties": [sp, h], "made": 0,
        "clauses": [{"by": h, "to": sp, "kind": "hand", "what": {"food": 1}, "due": 72, "state": "open",
                     "event": None}]})
    ok_prompt = ('For kind=answer: {"settle":"no|yes","says":"..."} '
                 '"settle":"yes" hands over the 1 food you owe them right now;')
    assert run_gate({"settle": "1 food"}, ok_prompt, base_body) == {}
    got_missing = run_gate({"settle": "1 food"}, plain_prompt, base_body)
    assert got_missing.get(("feel", "gate_settle_missing"), 0) == 1, got_missing
    bad_amt = ok_prompt.replace("1 food", "2 food")
    got_amt = run_gate({"settle": "1 food"}, bad_amt, base_body)
    assert got_amt.get(("feel", "gate_settle_what"), 0) == 1, got_amt


def test_empty_run_and_typo_job_fail_closed(tmp_path):
    """A run matching zero jobs (e.g., typoed --job) reports skipped and exits non-zero."""
    r = _run(["--set", "paid", "--job", "smal36", "--json"], tmp_path)
    data = json.loads(r.stdout)
    assert r.returncode == 1
    assert data["sets"] == {}
    assert data["skipped"] == []
