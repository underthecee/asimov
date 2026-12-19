"""scripts/check1_ledger.py: check 1 (prompt vs ledger) on Engine 156, the sealed kit's rules plus E155/E156's.

The world tests run the tool as its users do: one world a subprocess, the kit's local fake model server ($0, no
network beyond loopback), the sealed kit read and never written. One self-test world of each standing set must read
0 contradictions, 0 unparsed and 0 unknown lines, replay identical, breach no invariant, and catch every
contradiction it plants in real prompts: an aim's "since then" lied about, a fake maker, a bogus "between you", a
"heard this already" from someone who never told it, a wrong "Here: N people". An existing world's log is read by
replay too. The rest are fast: the kit is untouched, the tool's words of time are the engine's, the census owns every
kind of line Engine 156 says and nothing new, and the hooks keep the engine's interpret signature and put every
wrapper back.
"""
import hashlib
import importlib.util
import inspect
import json
import os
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
    return subprocess.run([sys.executable, "-I", str(TOOL), *args], cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=timeout)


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


def test_the_census_owns_engine_156s_lines_and_nothing_new():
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
    assert own("head", "# What I mean to do") == "aims"
    assert own("head", "# Today's plan") == own("head", "# My intentions") == "state"  # read by this tool alone
    assert own("head", "# People I know") == "relnote"  # its affinities by state/, its tags and notes sealed
    # an Engine 157 line, a section or an instruction no rule has taken: unknown until an entry takes it
    assert own("now", "Your goat is hungry.") is None
    assert own("head", "# My goats") is None
    assert own("act", "- goat_who: the goat you feed now.") is None


def test_the_hooks_keep_the_engines_interpret_signature_and_put_everything_back():
    """Engine 134's `tapped` made the sealed 7-argument wrapper a TypeError on every interpret filing."""
    from asiimov import memory as M, sim as S, sim_choose as CH, sim_interpret as SIN, sim_living as LV
    from asiimov import sim_talk as TK, sim_voice as V
    T = _tool()
    old = sys.dont_write_bytecode
    try:
        B = T.load_kit_module(T.BASE_TOOL, "c1_sealed_under_test")
    finally:
        sys.dont_write_bytecode = old
    names = [(SIN.Interpret, "_interp_file"), (SIN.Interpret, "_interp_said"), (S.Sim, "__init__"),
             (S, "assemble_prompt"), (V, "assemble_prompt"), (CH, "assemble_prompt"), (S, "assemble_decide"),
             (TK, "assemble_decide"), (LV, "life_prompt")]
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
        for cls in ("between", "makers", "tithe", "here", "heard", "state", "choose", "now", "note"):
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
        "a wrong choose fact": ("choose/holds", "choose/price"),
    }
    for what, fams in named.items():
        assert all(tried.get(f, 0) > 0 for f in fams), (what, {f: tried.get(f, 0) for f in fams})


def test_an_existing_world_is_read_by_replay(tmp_path):
    """--log: a log asiimov.run wrote, replayed with every prompt read (no model); a log cut short fails."""
    world = tmp_path / "world"
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    run = subprocess.run([sys.executable, "-m", "asiimov.run", "--agents", "12", "--days", "2", "--seed", "2",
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


def test_decide_at_none_only_applies_to_decide_prompts():
    """known/decide_at_none only covers the decide prompt builder; non-decide 'You are at None.' fails state/place."""
    from asiimov.minds import StubMind
    from asiimov.sim import Sim
    T = _tool()
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        B = T.load_kit_module(T.BASE_TOOL, "c1_sealed_decide_none")
    finally:
        sys.dont_write_bytecode = old
    _, Modern, _ = T.make_classes(B)
    sim = Sim(1, 2, StubMind())
    sim.state["agents"][0]["place"] = None
    sim.state["agents"][0]["route"] = None
    chk = Modern(B.Log(sim.events, sim.events[0], None))
    chk.live = sim
    for i, kind in enumerate(("turn", "deliberate", "decide")):
        chk.state_facts(0, "You are at None.", {"agent": 0, "kind": kind, "tick": i + 1, "idx": i + 1})
    res = chk.results()["by_class"]
    assert res.get("state", {}).get("place", 0) == 2
    assert res.get("known", {}).get("decide_at_none", 0) == 1


def test_empty_run_and_typo_job_fail_closed(tmp_path):
    """A run matching zero jobs (e.g., typoed --job) reports skipped and exits non-zero."""
    r = _run(["--set", "paid", "--job", "smal36", "--json"], tmp_path)
    data = json.loads(r.stdout)
    assert r.returncode == 1
    assert data["sets"] == {}
    assert data["skipped"] == []
