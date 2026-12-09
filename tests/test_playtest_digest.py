"""scripts/playtest_digest.py: a playtest's digest, read-only over the run directory."""
import ast
import gzip
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "playtest_digest.py")
spec = importlib.util.spec_from_file_location("playtest_digest", SCRIPT)
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)


def _run(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, SCRIPT, *map(str, args)], capture_output=True, text=True, cwd=ROOT)


def _tree(root) -> dict:
    """Every file under root: its bytes' hash and mtime."""
    out = {}
    for d, _, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = (hashlib.sha256(fh.read()).hexdigest(), os.stat(p).st_mtime_ns)
    return out


# ---------------------------------------------------------------------- a synthetic session
AGENTS = [("Ada", "farmer"), ("Bo", "trader"), ("Cy", "guard"), ("Di", "healer")]


def _world(tmp_path):
    """Two sessions (Bo #1 for 10-224, Di #3 for 230-231) with talk, a deal, a promise broken and mended, a fire
    and a refused act, a runner sidecar and a narration file, each with a torn last line."""
    events = []

    def ev(tick, kind, actor, data, origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": [], "mind": None})
        return len(events) - 1

    ev(0, "genesis", None, {"engine": "82", "seed": 5, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r} for i, (n, r) in enumerate(AGENTS)],
                                           "families": [{"id": 0, "surname": "Arden", "members": [0, 1, 2, 3]}],
                                           "stakes": {"trade": {}, "contracts": {}}}}, "chance")
    ev(0, "day_rhythm", 0, {"wake_tick": 40}, "chance")
    ev(10, "possess", 1, {"agent": 1}, "player")
    ev(10, "act", 1, {"action": "walk", "to": [1, 1]}, "player")
    ev(10, "act", 1, {"action": "walk", "to": [1, 2]}, "player")
    ev(11, "act", 1, {"action": "walk", "to": [1, 3]}, "player")
    ev(11, "act", 1, {"action": "say", "target": 0, "text": "hi Ada"}, "player")
    ev(11, "said", 1, {"with": 0, "text": "hi Ada", "place": "plaza"})
    r_ada = ev(12, "reply", 0, {"with": 1, "says": "Hello Bo", "next": "carry_on"})
    ev(13, "reply", 2, {"with": 1, "says": "far", "next": "carry_on", "apart": True})
    ev(13, "act", 1, {"action": "offer", "target": 0, "give": {"coin": 1}, "want": {"food": 2}}, "player")
    ev(13, "offered", 1, {"with": 0, "gives": {"coin": 1}, "gets": {"food": 2}, "place": "plaza"})
    ev(13, "deal", 0, {"move": "offer", "from": 1, "to": 0, "gives": {"coin": 1}, "gets": {"food": 2}, "ok": True})
    c = ev(14, "contract", 0, {"parties": [0, 1], "with": 1, "clauses": [
        {"by": 0, "to": 1, "kind": "hand", "what": {"food": 1}, "due": 216, "state": "open", "event": None},
        {"by": 1, "to": 0, "kind": "hand", "what": {"coin": 1}, "due": None, "state": "done", "event": 12}]})
    b = ev(216, "breach", 0, {"contract": c, "clause": 0, "to": 1, "owed": {"food": 1}, "why": "SECRETWHY",
                              "paid": 43210, "cost": 98765, "short": {"food": 1}, "mend": True})
    ev(220, "mended", 0, {"contract": c, "clause": 0, "to": 1, "gives": {"food": 1}, "breach": b, "back": 49382})
    ev(221, "fire", None, {"family": 0}, "player")
    r_late = ev(221, "reply", 0, {"with": 1, "says": "fine", "next": "carry_on"})
    ev(222, "act", 1, {"action": "say", "target": 3, "text": "wake up"}, "player")
    ev(222, "receipt", 1, {"action": "say", "ok": False, "why": "target asleep", "to": 3})
    ev(222, "receipt", 0, {"action": "buy_food", "ok": False, "why": "no food"})  # not the body's
    ev(223, "meet", 2, {"with": 1, "place": "plaza"})
    ev(223, "ask", 2, {"action": "give_food", "to": 1})
    ev(224, "release", 1, {"agent": 1}, "player")
    ev(225, "said", 2, {"with": 0, "text": "between them", "place": "plaza"})
    ev(230, "possess", 3, {"agent": 3}, "player")
    ev(230, "act", 3, {"action": "walk", "to": [0, 0]}, "player")
    ev(231, "release", 3, {"agent": 3}, "player")
    with open(tmp_path / "events.jsonl", "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
        f.write('{"id": 99, "tick": 232, "ki')  # torn

    side = [
        {"wall": 1000.0, "kind": "open"},
        {"wall": 1000.5, "kind": "inhabit", "agent": 1, "client": "c1", "claimed": False},
        {"wall": 1000.5, "kind": "received", "id": "~possess-10-0", "client": "runner", "tick": 10, "slot": 0,
         "act": {"kind": "possess", "agent": 1}},
        {"wall": 1001.0, "kind": "received", "id": "w1", "client": "c1", "tick": 10, "act": {"kind": "act", "action": "walk"}},
        {"wall": 1001.2, "kind": "applied", "id": "w1", "tick": 10},
        {"wall": 1001.3, "kind": "received", "id": "w2", "client": "c1", "tick": 10, "act": {"kind": "act", "action": "walk"}},
        {"wall": 1001.4, "kind": "applied", "id": "w2", "tick": 10},
        {"wall": 1001.9, "kind": "step", "tick": 10, "wall_s": 0.5, "lat_max_s": 1.5, "calls": 1},
        {"wall": 1002.0, "kind": "received", "id": "s1", "client": "c1", "tick": 11,
         "act": {"kind": "act", "action": "say", "target": 0, "text": "hi Ada"}},
        {"wall": 1003.0, "kind": "applied", "id": "s1", "tick": 11},
        {"wall": 1003.0, "kind": "step", "tick": 11, "wall_s": 1.0, "lat_max_s": 2.5, "calls": 2},
        {"wall": 1004.0, "kind": "step", "tick": 12, "wall_s": 2.0, "lat_max_s": 0, "calls": 0},
        {"wall": 1004.5, "kind": "received", "id": "s3", "client": "c1", "tick": 13,
         "act": {"kind": "act", "action": "say", "target": 2, "text": "you there"}},
        {"wall": 1005.0, "kind": "applied", "id": "s3", "tick": 13},
        {"wall": 1005.0, "kind": "step", "tick": 13, "wall_s": 0.25, "lat_max_s": 0, "calls": 0},
        {"wall": 1006.5, "kind": "sent", "reply": r_ada, "tick": 12},  # the held reply went out 4.5 s after the click
        {"wall": 1200.0, "kind": "received", "id": "s4", "client": "c1", "tick": 221,
         "act": {"kind": "act", "action": "say", "target": 0, "text": "and now?"}},
        {"wall": 1200.3, "kind": "applied", "id": "s4", "tick": 221},
        {"wall": 1201.5, "kind": "sent", "reply": r_late, "tick": 221},
        {"wall": 1300.0, "kind": "received", "id": "s2", "client": "c1", "tick": 222,
         "act": {"kind": "act", "action": "say", "target": 3, "text": "wake up"}},
        {"wall": 1300.4, "kind": "applied", "id": "s2", "tick": 222},
        {"wall": 1300.5, "kind": "rejected", "id": "x1", "client": "c1", "reason": "bad_args"},
        {"wall": 1300.6, "kind": "engine_error", "tick": 222, "error": "RuntimeError('boom')"},
        {"wall": 1600.5, "kind": "leave", "agent": 1, "client": "c1"},
    ]
    with open(tmp_path / "runner.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in side)
        f.write('{"wall": 17')
    narr = [{"player": 1, "dropped": True, "fallback": False}, {"player": 1, "dropped": False, "fallback": True},
            {"player": 1, "dropped": False, "fallback": False}, {"player": 3, "dropped": True, "fallback": False}]
    with open(tmp_path / "narration.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in narr)
        f.write('{"player": 1, "dro')
    with open(tmp_path / "run.json", "w") as f:
        json.dump({"seed": 5, "agents": 4, "mind": "llm", "model": "test-model"}, f)


def test_no_asiimov_imports():
    tree = ast.parse(open(SCRIPT).read())
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not [m for m in names if m == "asiimov" or m.startswith("asiimov.")]
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]  # nor relative ones


def test_refuses_output_inside_run_dir(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    _world(run)
    before = _tree(run)
    os.symlink(run, tmp_path / "alias")
    for args in (["--out", run / "digest.md"], ["--pack", run / "p.json.gz"],
                 ["--out", run / "sub" / "digest.md"], ["--out", tmp_path / "alias" / "digest.md"]):
        r = _run(run, *args)
        assert r.returncode == 2, (args, r.stderr)
        assert "inside the run directory" in r.stderr
        assert r.stdout == ""
    assert _tree(run) == before
    assert not (run / "sub").exists()


def test_synthetic_session_digest_and_latency(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    _world(run)
    before = _tree(run)
    out = tmp_path / "out" / "digest.md"
    r = _run(run, "--out", out)
    assert r.returncode == 0, r.stderr
    md = out.read_text(encoding="utf-8")
    lines = md.splitlines()
    for want in [
        "- Engine 82, seed 5, 4 villagers",
        "- Stakes: contracts, trade",
        "- Mind: llm (model test-model)",
        "- Sessions: 2",
        "| 1 | Bo (#1) | trader | Day 1 01:40 | Day 2 13:20 | 10–224 | 10m 00s |",
        "| 2 | Di (#3) | healer | Day 2 14:20 | Day 2 14:30 | 230–231 | ? |",
        "- Act received → applied: p50 0.40 s, p95 1.00 s (n=6)",
        "- Tick wall: p50 1.00 s, p95 2.00 s (n=4), slowest mind call 2.50 s",
        "- Click → reply: p50 1.50 s, p95 4.50 s (n=3)",
        "### Session 1: Bo (#1), Day 1 01:40 – Day 2 13:20",
        "- Day 1 01:40 took over Bo (#1)",
        "- Day 1 01:40 walked 3 steps",
        '- Day 1 01:50 you chose say → Ada (#0) "hi Ada"',
        '- Day 1 01:50 you said to Ada (#0): "hi Ada"',
        '- Day 1 02:00 Ada (#0) replied: "Hello Bo"',
        '- Day 1 02:10 Cy (#2) replied: "far" (out of earshot)',
        "- Day 1 02:10 you offered Ada (#0): gives 1 coin, gets 2 food",
        "- Day 1 02:10 deal you → Ada (#0): gives 1 coin, gets 2 food: ok",
        "- Day 1 02:20 promise #13 between Ada (#0) and Bo (#1): Ada (#0) hands 1 food to Bo (#1) by noon on Day 2; "
        "Bo (#1) hands 1 coin to Ada (#0) now (done)",
        "- Day 2 12:00 Ada (#0) broke promise #13: owed you 1 food",
        "- Day 2 12:40 Ada (#0) made good on promise #13: handed 1 food to you",
        "- Day 2 12:50 fire at the Arden home (family 0)",
        "- Day 2 13:10 Cy (#2) met you at plaza",
        "- Day 2 13:10 Cy (#2) asked you to give food",
        "- Day 2 13:20 let go of Bo (#1)",
        "### Session 2: Di (#3), Day 2 14:20 – Day 2 14:30",
        "- Day 2 14:20 walked 1 step",
        "- Day 2 13:00 Bo (#1) say: target asleep (to #3)",
        "- bad_args (client c1, intent x1)",
        "- tick 222: RuntimeError('boom')",
        "### narration (not world)",
        "- 2 dropped, 1 fallback, of 4 narrated exchanges",
        f"python3 client/godot/tools/make_playback.py {run} run-playback.json.gz",
        "godot --path client/godot -- --log run-playback.json.gz",
        "cp run-playback.json.gz client/godot/bundled/playback.json.gz && godot --headless --path client/godot "
        "--export-release Web",
    ]:
        assert want in lines, want
    # the walks before the line said collapse into one; the line said is its own moment
    s1 = md.split("### Session 1")[1].split("### Session 2")[0]
    assert s1.count("walked") == 1
    for private in ("SECRETWHY", "43210", "98765", "49382", "mend", "short"):
        assert private not in md, private
    assert "no food" not in md and "between them" not in md  # neither the body's nor in a session
    assert _tree(run) == before

    # JSON, and one villager's sessions
    r = _run(run, "--json", "--agent", 1)
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert [s["agent"] for s in d["sessions"]] == [1]
    s = d["sessions"][0]
    assert (s["start_tick"], s["end_tick"], s["start_clock"], s["end_clock"], s["wall_s"]) == \
        (10, 224, "Day 1 01:40", "Day 2 13:20", 600.0)
    assert d["timing"]["click_to_reply_s"] == {"p50": 1.5, "p95": 4.5, "n": 3}
    assert d["timing"]["act_latency_s"] == {"p50": 0.4, "p95": 1.0, "n": 6}
    assert d["timing"]["tick_wall_s"] == {"p50": 1.0, "p95": 2.0, "n": 4, "max_lat_s": 2.5}
    assert d["could_nots"]["receipts"] == [{"agent": 1, "tick": 222, "clock": "Day 2 13:00", "action": "say",
                                            "why": "target asleep", "event": 19, "to": 3}]
    assert d["could_nots"]["narration"] == {"label": "narration (not world)", "records": 3, "dropped": 1, "fallback": 1}
    assert d["overview"]["stakes"] == ["contracts", "trade"] and d["overview"]["agents"] == 4
    assert "SECRETWHY" not in r.stdout and "98765" not in r.stdout
    r = _run(run, "--agent", 3)
    assert "### Session 1: Di (#3)" in r.stdout and "Bo (#1) say: target asleep" not in r.stdout
    assert _tree(run) == before

    # a gzipped log, cut off mid-stream as one copied while it is written: what it holds still reads
    gz = tmp_path / "gz"
    gz.mkdir()
    (gz / "events.jsonl.gz").write_bytes(gzip.compress((run / "events.jsonl").read_bytes())[:-12])
    r = _run(gz, "--json")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["overview"]["engine"] == "82" and d["sessions"][0]["agent"] == 1


def test_real_engine_smoke_leaves_run_dir_untouched(tmp_path_factory):
    from asiimov.live import LiveRunner
    from asiimov.minds import StubMind
    run = tmp_path_factory.mktemp("run")
    runner = LiveRunner(str(run), StubMind(), seed=1, agents=8)
    assert runner.inhabit(2, "t") is None
    target = next(a["id"] for a in runner.sim.state["agents"] if a["asleep"] and a["id"] != 2)
    assert runner.submit({"id": "i1", "verb": "act", "seen_tick": 0,
                          "args": {"action": "say", "target": target, "text": "hello"}},
                         client="t", scope="inhabitant") is None
    for _ in range(3):
        runner.step()
    runner.close()
    before = _tree(run)
    out = tmp_path_factory.mktemp("out")
    r = _run(run, "--out", out / "d.md", "--pack", out / "p.json.gz")
    assert r.returncode == 0, r.stderr
    md = (out / "d.md").read_text(encoding="utf-8")
    assert "- Sessions: 1" in md
    assert "took over" in md and "(#2)" in md
    assert 'you chose say → ' in md and '"hello"' in md
    assert "(#2) say: asleep" in md  # the could-not, with the engine's why
    assert (out / "p.json.gz").stat().st_size > 0
    r = _run(run, "--json")
    d = json.loads(r.stdout)
    assert d["sessions"][0]["agent"] == 2 and d["could_nots"]["receipts"][0]["why"]
    assert d["timing"]["act_latency_s"]["n"] == 1
    assert _tree(run) == before


def test_refuses_case_variant_output_inside_run_dir(tmp_path):
    run = tmp_path / "rundir"
    run.mkdir()
    ev = run / "events.jsonl"
    orig = '{"id":0,"tick":0,"kind":"genesis","origin":"chance","actor":null,"data":{"engine":"82","seed":1,"order":"id","ticks_per_day":144,"map":{},"population":{"agents":[],"families":[],"stakes":{}}},"parents":[],"mind":null}\n'
    ev.write_text(orig, encoding="utf-8")
    upper_dir = tmp_path / "RUNDIR"
    if upper_dir.exists() and os.path.samefile(upper_dir, run):
        for flag, target in (("--out", upper_dir / "EVENTS.JSONL"), ("--out", upper_dir / "sub" / "d.md"),
                             ("--pack", upper_dir / "P.JSON.GZ")):
            r = _run(run, flag, target)
            assert r.returncode == 2, (flag, target, r.stdout, r.stderr)
        assert ev.read_text(encoding="utf-8") == orig
    assert pd._inside(str(run / "sub" / "x.md"), str(run))
    assert not pd._inside(str(tmp_path / "rundir-other" / "x.md"), str(run))
