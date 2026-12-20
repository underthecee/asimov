"""scripts/playtest_digest.py: a playtest's digest, read-only over the run directory."""
import ast
import gzip
import hashlib
import importlib.util
import json
import os
import re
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


def test_an_older_log_has_no_honesty_civic_or_rest_section(tmp_path):
    """The legacy session above has none of the new events (its breach and mend are older than them), so its digest
    carries no honesty, civic or rest part, in Markdown or in JSON, and the JSON keeps its keys in their order."""
    run = tmp_path / "run"
    run.mkdir()
    _world(run)
    r = _run(run)
    assert r.returncode == 0, r.stderr
    assert "Honesty" not in r.stdout and "### Civic" not in r.stdout and "### Rest" not in r.stdout
    assert [x for x in r.stdout.splitlines() if x.startswith("## ")] == [
        "## Session overview", "## Timing", "## Moments", "## Could-nots", "## Replay & clip"]
    d = json.loads(_run(run, "--json").stdout)
    assert list(d) == ["run_dir", "overview", "sessions", "timing", "could_nots", "commands"]


# ---------------------------------------------------------------------- Engines 155-157 and Wave F
SECRETS = ("SECRETWHY", "SECRETNOTE", "43210", "98765", "77777", "49382")  # a breach's and a mend's reckoning
WORLD_AGENTS = [("Ada", "farmer"), ("Bo", "trader"), ("Cy", "guard"), ("Di", "healer"), ("Eli", "child"),
                ("Fen", "trader")]


def _world157(tmp_path):
    """Bo (#1) held for ticks 10-300, then Cy (#2) from 310 until the log stops (a crash: no release, no end, a torn
    last line). Lines that held nothing, an engine-guarded reply, a say-back that ran out, work done for another,
    the watch paid from the chest (twice below the wage), granary buys and meals, gifts, the chest's upkeep, a
    commission, a promise missed for each why and then broken and made good (with its reckoning, which must never
    show), and the runner's rests, each way one can end, with one still open."""
    events = []

    def ev(tick, kind, actor, data, parents=(), origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": list(parents), "mind": None})
        return len(events) - 1

    ev(0, "genesis", None, {"engine": "157", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": [{"id": 0, "surname": "Arden", "members": [0, 1, 2, 3, 4, 5]}],
                                           "stakes": {"civic": {"float": 60}, "market": {"commission": 2}}}},
       origin="chance")
    hold = ev(10, "possess", 1, {"agent": 1}, origin="player")
    ids = {}

    def line(tick, text, why=None):
        act = ev(tick, "act", 1, {"action": "say", "target": 0, "text": text}, [hold], "player")
        said = ev(tick, "said", 1, {"with": 0, "text": text, "place": "field"}, [act])
        read = ev(tick, "mind_interpret", 0, {"act": {}}, [said])
        return said, (ev(tick, "unheld", 1, {"to": 0, "why": why, "line": said}, [said, read]) if why else None)

    ids["said_req"], ids["unheld_req"] = line(11, "Take 2 coins for a remedy.", "request")
    ev(12, "reply", 0, {"with": 1, "says": "I don't follow.", "next": "carry_on", "held": "unheld", "guard": "accept"})
    ids["said_busy"], _ = line(13, "I'll come see you tomorrow", "busy")
    ev(13, "reply", 0, {"with": 1, "says": "Not now.", "next": "carry_on", "held": "unheld"})
    said, _ = line(14, "I'll bring you 1 food tomorrow at 12")
    ev(14, "reply", 0, {"with": 1, "says": "Do you mean you'll bring me 1 food at 12:00 tomorrow?", "next": "carry_on"})
    ask = ids["ask"] = ev(14, "ask", 0, {"action": "sayback", "to": 1, "question": "Do you mean you'll bring me 1 food at 12:00 "
                                                                       "tomorrow?", "until": 26}, [said])
    c = ids["contract"] = ev(15, "contract", 0, {"parties": [0, 1], "with": 1, "clauses": [
        {"by": 0, "to": 1, "kind": "hand", "what": {"food": 1}, "due": 216, "state": "open", "event": None},
        {"by": 1, "to": 0, "kind": "hand", "what": {"coin": 1}, "due": 216, "state": "open", "event": None}]})
    work = ev(20, "act", 1, {"action": "work_at", "place": "field", "for": 0}, [hold], "player")
    ev(20, "receipt", 1, {"action": "work_at", "ok": True, "why": "worked", "for": 0}, [work])
    ev(20, "produce", 1, {"food": 2, "source": 3, "for": 0}, [work])
    ev(21, "produce", 3, {"food": 1, "source": 4, "for": 1})
    ev(21, "produce", 0, {"food": 5, "source": 1})  # ordinary work: no moment, nothing civic
    ids["closed"] = ev(26, "sayback_closed", 0, {"why": "expired"}, [ask])
    ev(27, "sayback_closed", 0, {"why": "dropped"})  # cites no ask: put to nobody known
    ev(28, "sayback_closed", 0, {"why": "dropped"}, [said])  # cites a line, not an ask
    ev(29, "unheld", 1, {"to": 0, "why": "mixed", "line": 99999})  # its line isn't in the log
    pay = ev(30, "produce", 2, {"coin": 6, "from": "chest"})
    ev(31, "produce", 2, {"coin": 4, "from": "chest"}, [pay])
    ev(31, "receipt", 2, {"action": "watch", "ok": False, "why": "chest short", "short": 2}, [pay + 1])
    ev(40, "chest_gift", 1, {"coin": 5, "chest": 125}, [hold])
    ev(41, "chest_gift", 1, {"food": 2, "store": 6}, [hold])
    ev(72, "missed", 0, {"contract": c, "clause": 0, "to": 1, "due": 216, "why": "sick"}, [c])
    ev(108, "missed", 1, {"contract": c, "clause": 1, "to": 0, "due": 252, "why": "held"}, [c])
    ev(143, "store_in", None, {"food": 3, "coin": 6, "price": 2, "rot": 5, "room": 4, "chest": 119, "store": 9})
    ev(143, "chest_spent", None, {"coin": 40, "chest": 60, "for": "upkeep"})
    kin = ev(150, "store_out", 4, {"food": 1, "why": "kin", "store": 8})
    ev(150, "eat", 4, {"granary": 1}, [kin])
    buy = ev(151, "receipt", 1, {"action": "buy_food", "ok": False, "why": "no stock"})
    ev(151, "store_out", 1, {"food": 1, "why": "alms", "store": 7}, [buy])
    sold = ev(160, "receipt", 0, {"action": "buy_food", "ok": True, "why": "bought", "food": 2})
    ev(160, "commission", None, {"coin": 4, "meals": 2, "to": [[1, 2], [5, 2]]}, [sold])
    ev(161, "commission", None, {"coin": 2, "meals": 1, "to": [[5, 2]]}, [sold])
    ev(162, "commission", None, {"coin": 3, "meals": 1, "payees": [[1, 3]]}, [sold])
    c2 = ids["contract2"] = ev(170, "contract", 0, {"parties": [0, 1], "with": 1, "clauses": [
        {"by": 0, "to": 1, "kind": "come", "what": {}, "due": 216, "state": "open", "event": None}]})
    ev(216, "missed", 0, {"contract": c, "clause": 0, "to": 1, "due": None, "why": "alone"}, [c])
    ev(217, "missed", 0, {"contract": c2, "clause": 0, "to": 1, "due": 360, "why": "held", "come": 1}, [c2])
    ev(218, "missed", 0, {"contract": c, "clause": 0, "to": 1, "due": 288}, [c])
    ev(219, "missed", 0, {"contract": c, "clause": 0, "to": 1, "due": 396, "why": "sick",
                          "other": {"place": "plaza", "activity": "visit"}}, [c])
    b = ev(220, "breach", 0, {"contract": c, "clause": 0, "to": 1, "owed": {"food": 1}, "why": "SECRETWHY",
                              "paid": 43210, "cost": 98765, "short": {"food": 77777}, "mend": 1,
                              "actor_note": "SECRETNOTE"}, [c])
    ev(221, "mended", 0, {"contract": c, "clause": 0, "to": 1, "gives": {"food": 1}, "breach": b, "back": 49382}, [b])
    ev(222, "kept", 0, {"contract": c2, "clause": 0, "to": 1, "gives": {}}, [c2])
    ev(300, "release", 1, {"agent": 1}, [hold], "player")
    ev(305, "said", 3, {"with": 0, "text": "between them", "place": "plaza"})
    ev(305, "produce", 2, {"coin": 6, "from": "chest"})  # between the sessions: in neither
    hold2 = ev(310, "possess", 2, {"agent": 2}, origin="player")
    ev(320, "produce", 2, {"coin": 6, "from": "chest"}, [hold2])
    ev(321, "produce", 2, {"coin": 3, "from": "chest"}, [hold2])
    ev(321, "receipt", 2, {"action": "watch", "ok": False, "why": "chest short", "short": 3}, [len(events) - 1])
    ev(420, "wake", 0, {"place": "home"})
    with open(tmp_path / "events.jsonl", "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
        f.write('{"id": 999, "tick": 421, "ki')  # torn: the world was killed
    side = [{"wall": 1000.0, "kind": "open"},
            {"wall": 1001.0, "kind": "rest", "on": 1, "tick": 5, "until": 36},  # before any session
            {"wall": 1002.0, "kind": "rest", "on": 0, "tick": 6, "why": "dawn"},
            {"wall": 2000.0, "kind": "rest", "on": 1, "tick": 126, "until": 180},
            {"wall": 2021.5, "kind": "rest", "on": 0, "tick": 180, "why": "dawn"},
            {"wall": 2100.0, "kind": "rest", "on": 1, "tick": 270, "until": 324},
            {"wall": 2103.0, "kind": "rest", "on": 0, "tick": 277, "why": "woken"},
            {"wall": 2104.0, "kind": "rest", "on": 1, "tick": 280, "until": 324},
            {"wall": 2104.5, "kind": "rest", "on": 0, "tick": 281, "why": "act"},
            {"wall": 2105.0, "kind": "rest", "on": 1, "tick": 282, "until": 324},
            {"wall": 2105.5, "kind": "rest", "on": 0, "tick": 283, "why": "disturbed"},
            {"wall": 2106.0, "kind": "rest", "on": 1, "tick": 284, "until": 324},
            {"wall": 2106.5, "kind": "rest", "on": 0, "tick": 285, "why": "paused"},
            {"wall": 2107.0, "kind": "rest", "on": 1, "tick": 286, "until": 324},
            {"wall": 2110.0, "kind": "rest", "on": 0, "tick": 300, "why": "left"},
            {"wall": 2111.0, "kind": "rest", "on": 0, "tick": 301, "why": "dawn"},  # an end with no start: nothing
            {"wall": 2112.0, "kind": "rest", "on": "yes", "tick": 302},  # not a rest line it can read
            {"wall": 2200.0, "kind": "rest", "on": 1, "tick": 290, "agent": 3},  # another body's: not this session's
            {"wall": 2201.0, "kind": "rest", "on": 0, "tick": 291, "why": "dawn", "agent": 3},
            {"wall": 2300.0, "kind": "rest", "on": 1, "tick": 400, "until": 468}]  # still resting when it stopped
    with open(tmp_path / "runner.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in side)
        f.write('{"wall": 2301.0, "kind": "rest", "on"')  # torn
    return ids


def test_honesty_civic_and_rest_from_engines_155_to_157_and_wave_f(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    ids = _world157(run)
    before = _tree(run)
    r = _run(run)
    assert r.returncode == 0, r.stderr
    md, c, c2 = r.stdout, ids["contract"], ids["contract2"]
    lines = md.splitlines()
    s1 = md.split("### Session 1")[1].split("### Session 2")[0]
    s2 = md.split("### Session 2")[1].split("## Could-nots")[0]
    for want in [
        # moments: the lines that held nothing, the guarded reply, the say-back and its close
        "- Day 1 01:50 your line to Ada (#0) held nothing (request)",
        '- Day 1 02:00 Ada (#0) replied: "I don\'t follow." (the engine\'s words, in place of a yes)',
        '- Day 1 02:10 Ada (#0) replied: "Not now."',
        "- Day 1 02:10 your line to Ada (#0) held nothing (busy)",
        '- Day 1 02:20 Ada (#0) asked you to confirm: "Do you mean you\'ll bring me 1 food at 12:00 tomorrow?"',
        "- Day 1 04:20 Ada (#0)'s say-back closed with no promise (expired)",
        "- Day 1 04:50 your line to Ada (#0) held nothing (mixed)",
        # work for another, both ways, and the act that chose it
        "- Day 1 03:20 you chose work at to field for Ada (#0)",
        "- Day 1 03:20 you worked for Ada (#0): 2 food",
        "- Day 1 03:30 Di (#3) worked for you: 1 food",
        # the chest and the granary as the body met them
        "- Day 1 06:40 you gave 5 coin to the village chest (it holds 125)",
        "- Day 1 06:50 you gave 2 food to the village granary (it holds 6)",
        "- Day 2 01:10 the village granary gave you 1 food (alms)",
        "- Day 2 02:40 you were paid 2 coin commission on 2 meals sold at the market",
        "- Day 2 03:00 you were paid 3 coin commission on 1 meal sold at the market",
        # a missed delivery says why, in the world's words
        f"- Day 1 12:00 Ada (#0) was sick and couldn't keep promise #{c}, next try by noon on Day 2",
        f"- Day 1 18:00 you couldn't keep promise #{c} while held, next try by dusk on Day 2",
        f"- Day 2 12:00 Ada (#0) waited with what promise #{c} holds, and you didn't come: owed when the two next meet",
        f"- Day 2 12:10 Ada (#0) couldn't come for promise #{c2} while held, next try by noon on Day 3",
        f"- Day 2 12:20 Ada (#0) couldn't find you to keep promise #{c}, next try by bedtime on Day 3",
        f"- Day 2 12:30 Ada (#0) was sick and couldn't keep promise #{c}, next try by dusk on Day 3",
        f"- Day 2 12:40 Ada (#0) broke promise #{c}: owed you 1 food",
        f"- Day 2 12:50 Ada (#0) made good on promise #{c}: handed 1 food to you",
        # Cy's session: the watch paid from the chest, once below the wage
        "- Day 3 05:20 the village chest paid you 6 coin for the watch",
        "- Day 3 05:30 the village chest paid you 3 coin for the watch",
        "- Day 3 05:30 Cy (#2) watch: chest short",
        # the section
        "## Honesty, civic & rest",
        "- Lines that held nothing: 3 (busy 1, mixed 1, request 1)",
        '  - Day 1 01:50 to Ada (#0), request: "Take 2 coins for a remedy."',
        '  - Day 1 02:10 to Ada (#0), busy: "I\'ll come see you tomorrow"',
        "  - Day 1 04:50 to Ada (#0), mixed",
        "- Replies the engine guarded: 1 (accept 1)",
        "- Say-backs closed with no promise: 1 (expired 1)",
        '  - Day 1 04:20 Ada (#0) asked "Do you mean you\'ll bring me 1 food at 12:00 tomorrow?": expired',
        "- Watch pay from the village chest: 4 payments, 19 coin (2 below the wage: the chest ran low)",
        "- Work done for another villager: 2 times, 3 food",
        "- Granary bought in: 3 food for 6 coin (1 night)",
        "- Granary handed out: 2 food (alms 1, kin 1)",
        "- Gifts to the village chest and granary: 2 (2 food, 5 coin)",
        "- Chest spent: 40 coin, 1 time (upkeep 1)",
        "- Market commission: 9 coin on 4 meals, 3 sales, to 2 traders",
        "- Rests: 7, 78 ticks rested (act 1, dawn 1, disturbed 1, left 1, paused 1, woken 1), 1 with no end recorded",
        "  - Day 1 21:00 – Day 2 06:00: 54 ticks in 0m 22s, dawn",
        "  - Day 2 21:00 – Day 2 22:10: 7 ticks in 0m 03s, woken",
        "  - Day 2 22:40 – Day 2 22:50: 1 tick in 0m 00s, act",
        "  - Day 2 23:00 – Day 2 23:10: 1 tick in 0m 00s, disturbed",
        "  - Day 2 23:20 – Day 2 23:30: 1 tick in 0m 00s, paused",
        "  - Day 2 23:40 – Day 3 02:00: 14 ticks in 0m 03s, left",
        "  - Day 3 18:40 – no end recorded",
    ]:
        assert want in lines, want
    assert md.index("## Could-nots") < md.index("## Honesty, civic & rest") < md.index("## Replay & clip")
    assert "worked for" not in s2 and "watch" not in s1  # Cy's watch pay isn't Bo's to meet, nor Bo's work Cy's
    assert "5 food" not in s1  # ordinary work is no moment
    assert "between them" not in md and "say-back closed with no promise (dropped)" not in md
    for secret in SECRETS:
        assert secret not in md, secret
    assert _tree(run) == before

    d = json.loads(_run(run, "--json").stdout)
    assert list(d) == ["run_dir", "overview", "sessions", "timing", "could_nots", "honesty", "civic", "rest",
                       "commands"]
    h = d["honesty"]
    assert h["unheld"]["n"] == 3 and h["unheld"]["why"] == {"busy": 1, "mixed": 1, "request": 1}
    assert h["unheld"]["lines"][0] == {
        "tick": 11, "clock": "Day 1 01:50", "event": ids["unheld_req"], "agent": 1, "to": 0, "why": "request",
        "line": ids["said_req"], "said": "Take 2 coins for a remedy.",
        "text": 'to Ada (#0), request: "Take 2 coins for a remedy."'}
    assert "said" not in h["unheld"]["lines"][2] and h["unheld"]["lines"][2]["line"] == 99999
    assert h["guarded"] == {"n": 1, "guard": {"accept": 1}}
    assert h["sayback_closed"]["n"] == 1 and h["sayback_closed"]["why"] == {"expired": 1}
    closed, = h["sayback_closed"]["closed"]
    assert (closed["event"], closed["agent"], closed["to"], closed["why"], closed["ask"]) == \
        (ids["closed"], 0, 1, "expired", ids["ask"])
    assert d["civic"] == {
        "watch_pay": {"n": 4, "coin": 19, "below_wage": 2}, "worked_for": {"n": 2, "food": 3, "coin": 0},
        "granary_in": {"n": 1, "food": 3, "coin": 6}, "granary_out": {"n": 2, "food": 2, "why": {"alms": 1, "kin": 1}},
        "chest_gifts": {"n": 2, "coin": 5, "food": 2}, "chest_spent": {"n": 1, "coin": 40, "for": {"upkeep": 1}},
        "commission": {"n": 3, "coin": 9, "meals": 4, "payees": 2}}
    rest = d["rest"]
    assert (rest["n"], rest["ticks"], rest["open"]) == (7, 78, 1)
    assert rest["why"] == {"act": 1, "dawn": 1, "disturbed": 1, "left": 1, "paused": 1, "woken": 1}
    assert rest["rests"][0] == {"agent": 1, "start_tick": 126, "start_clock": "Day 1 21:00", "until": 180,
                                "ended": True, "end_tick": 180, "end_clock": "Day 2 06:00", "why": "dawn",
                                "ticks": 54, "wall_s": 21.5}
    assert rest["rests"][-1] == {"agent": 2, "start_tick": 400, "start_clock": "Day 3 18:40", "until": 468,
                                 "ended": False, "end_tick": None, "end_clock": None, "why": None, "ticks": None,
                                 "wall_s": None}
    text = json.dumps(d)
    for secret in SECRETS:
        assert secret not in text, secret
    assert d["sessions"][1]["released"] is False and d["sessions"][1]["end_tick"] == 420  # the crash's last tick

    # one villager's sessions: each part reads only their ticks, and a part they have none of is left out
    d1 = json.loads(_run(run, "--json", "--agent", 1).stdout)
    assert d1["civic"]["watch_pay"] == {"n": 2, "coin": 10, "below_wage": 1}
    assert (d1["rest"]["n"], d1["rest"]["open"], d1["honesty"]["unheld"]["n"]) == (6, 0, 3)
    d2 = json.loads(_run(run, "--json", "--agent", 2).stdout)
    assert "honesty" not in d2 and d2["civic"]["watch_pay"] == {"n": 2, "coin": 9, "below_wage": 1}
    assert {k for k, v in d2["civic"].items() if v["n"]} == {"watch_pay"}
    assert (d2["rest"]["n"], d2["rest"]["open"], d2["rest"]["ticks"]) == (1, 1, 0)
    md2 = _run(run, "--agent", 2).stdout
    assert "### Honesty" not in md2 and "- Rests: 1, 0 ticks rested, 1 with no end recorded" in md2
    assert _tree(run) == before

    # copied while written: a gzipped log cut off mid-stream still reads up to where it stops
    gz = tmp_path / "gz"
    gz.mkdir()
    (gz / "events.jsonl.gz").write_bytes(gzip.compress((run / "events.jsonl").read_bytes())[:-40])
    (gz / "runner.jsonl").write_bytes((run / "runner.jsonl").read_bytes())
    r = _run(gz, "--json")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["honesty"]["unheld"]["n"] == 3


def test_the_hearth_shelf_and_the_stipend_are_neither_granary_nor_watch(tmp_path):
    """Engine 158 (F-C): the healers' stipend is a produce of coin from the chest "for" "healer", and the village
    shelf's buys and draws are a store_in or store_out of wood or a remedy (no food). The digest tells each apart from
    the watch's wage and the granary's food, as a part of its own that a world without them doesn't carry, and never
    says "None" food for them."""
    run = tmp_path / "run"
    run.mkdir()
    events = []

    def ev(tick, kind, actor, data, parents=(), origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": list(parents), "mind": None})
        return len(events) - 1

    ev(0, "genesis", None, {"engine": "158", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": [{"id": 0, "surname": "Arden", "members": [0, 1, 2, 3, 4, 5]}],
                                           "stakes": {"civic": {"float": 60}, "hearth": {"at": 108}}}},
       origin="chance")
    hold = ev(10, "possess", 3, {"agent": 3}, origin="player")
    ev(108, "produce", 3, {"coin": 18, "from": "chest", "for": "healer"})
    ev(109, "produce", 2, {"coin": 6, "from": "chest"})
    ev(143, "store_in", None, {"food": 3, "coin": 6, "price": 2, "rot": 5, "room": 4, "chest": 119, "store": 9})
    ev(143, "store_in", None, {"wood": 4, "coin": 4, "price": 1, "room": 9, "chest": 115, "store": 4})
    ev(143, "store_in", None, {"remedy": 1, "coin": 3, "price": 3, "room": 3, "chest": 112, "store": 1})
    out = ev(150, "store_out", 4, {"remedy": 1, "why": "sick", "to": 4, "store": 0})
    ev(150, "spent", 4, {"goods": {"remedy": 1}, "on": "sick"}, [out])
    out = ev(252, "store_out", 0, {"wood": 1, "why": "hearth", "household": 0, "store": 3})
    ev(252, "spent", None, {"goods": {"wood": 1}, "on": "hearth", "household": 0, "store": 1}, [out])
    ev(300, "release", 3, {"agent": 3}, [hold], "player")
    with open(run / "events.jsonl", "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
    r = _run(run)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    for want in ["- Day 1 18:00 the village chest paid you 18 coin, the healers' stipend",
                 "- Healers' stipend from the village chest: 1 payment, 18 coin",
                 "- Watch pay from the village chest: 1 payment, 6 coin",
                 "- Granary bought in: 3 food for 6 coin (1 night)",
                 "- Village shelf bought in: 4 wood, 1 remedy for 7 coin (2 buys)",
                 "- Village shelf handed out: 1 wood, 1 remedy (hearth 1, sick 1)"]:
        assert want in lines, want
    assert "None" not in r.stdout and "Granary handed out" not in r.stdout
    c = json.loads(_run(run, "--json").stdout)["civic"]
    assert c["stipend"] == {"n": 1, "coin": 18} and c["watch_pay"] == {"n": 1, "coin": 6, "below_wage": 0}
    assert c["granary_in"] == {"n": 1, "food": 3, "coin": 6} and c["granary_out"]["n"] == 0
    assert c["shelf_in"] == {"n": 2, "wood": 4, "remedy": 1, "coin": 7}
    assert c["shelf_out"] == {"n": 2, "wood": 1, "remedy": 1, "why": {"hearth": 1, "sick": 1}}
    assert pd.shelf_words({"wood": 2, "remedy": 3}) == "2 wood, 3 remedies" and pd.shelf_words({}) == "nothing"


def test_private_reckoning_is_dropped_from_breach_and_mend_only():
    """PRIVATE is the reckoning of a promise's breach and its mend; every other event's `why` is the world's word."""
    breach = {"kind": "breach", "data": {"contract": 3, "to": 1, "owed": {"food": 1}, "why": "wouldn't", "paid": 4,
                                         "cost": 9, "short": {"food": 1}, "mend": 1}}
    mended = {"kind": "mended", "data": {"contract": 3, "to": 1, "gives": {"food": 1}, "breach": 7, "back": 4}}
    assert pd.public(breach) == {"contract": 3, "to": 1, "owed": {"food": 1}}
    assert pd.public(mended) == {"contract": 3, "to": 1, "gives": {"food": 1}, "breach": 7}
    assert set(pd.PRIVATE) == {"why", "paid", "cost", "mend", "short", "back"}
    for kind, data in (("missed", {"why": "held", "due": 3}), ("unheld", {"why": "request", "line": 2}),
                       ("sayback_closed", {"why": "declined"}), ("store_out", {"why": "alms", "food": 1}),
                       ("receipt", {"why": "chest short", "short": 2}), ("deal", {"why": "no food"})):
        assert pd.public({"kind": kind, "data": data}) == data, kind
    assert pd.public({"kind": "breach"}) == {} and pd.public({"kind": "breach", "data": None}) == {}


class _YesMind:
    """DealMind (tests/test_dialogue_deals.py) whose spoken answers say yes, so an answer to a line that held
    nothing is guarded (Engine 156: its yes is never said). Built on first use: it imports the engine."""
    @staticmethod
    def make(**kw):
        from asiimov.minds import MindReply
        from test_dialogue_deals import DealMind

        class YesMind(DealMind):
            def decide(self, req):
                rep = super().decide(req)
                if req.kind != "answer":
                    return rep
                out = json.loads(rep.raw_output)
                out["says"] = "It's a deal, I'll take it."
                return MindReply(json.dumps(out, sort_keys=True), rep.model, rep.sampling, rep.finish_reason)
        return YesMind(**kw)


REQUEST, PROMISE = "Take 2 coins for a remedy.", "I'll bring you 1 food tomorrow at 12"


def real_talk_run(run) -> dict:
    """A live core-v2 run of the engine (StubMind-based, $0): the healer #4 is held at tick 60 and asks the guard #9
    to take coin for a remedy (it holds nothing: "request"; the guard's yes is guarded), promises food (a say-back),
    and says no (declined); the hold rests by the runner's own sidecar (on, then off for an act) and leaves."""
    from asiimov.live import LiveRunner
    from asiimov.world import core_v2_stakes
    from test_dialogue_deals import _deal_read
    mind = _YesMind.make(interprets={REQUEST: _deal_read("gives", what="coin", count="2", quote=REQUEST),
                                     PROMISE: dict(_deal_read("promises", what="food", day="tomorrow", hour="12",
                                                              quote=PROMISE), also="nothing")},
                         yesnos={"No.": "no"})
    r = LiveRunner(str(run), mind, seed=4, agents=12, **core_v2_stakes(living_who=3))
    while r.sim.state["tick"] < 60:
        r.step()
    assert r.inhabit(4, "t") is None
    r.step()
    r._side("rest", on=1, tick=r.sim.state["tick"], until=180)  # as the hub's rest op writes it (Wave F)
    for i, text in enumerate((REQUEST, PROMISE, "No.")):
        assert r.submit({"id": f"s{i}", "verb": "act", "seen_tick": r.sim.state["tick"],
                         "args": {"action": "say", "target": 9, "text": text}}, client="t", scope="inhabitant") is None
        if i == 0:
            r._side("rest", on=0, tick=r.sim.state["tick"], why="act")
        for _ in range(3):
            r.step()
    r.leave("t")
    r.step()
    r.step()
    r.close()
    return {"body": 4, "listener": 9}


def test_real_engine_lines_that_held_nothing_and_a_declined_say_back(tmp_path_factory):
    run = tmp_path_factory.mktemp("talk")
    real_talk_run(run)
    before = _tree(run)
    r = _run(run)
    assert r.returncode == 0, r.stderr
    md = r.stdout
    name = next(x for x in md.splitlines() if x.startswith("| 1 |")).split("|")[2].strip()  # "Name (#4)"
    other = md.split("your line to ")[1].split(" held nothing")[0]
    assert name.endswith("(#4)") and other.endswith("(#9)")
    for want in (f"your line to {other} held nothing (request)", "(the engine's words, in place of a yes)",
                 f"{other} asked you to confirm: \"", f"{other}'s say-back closed with no promise (declined)",
                 "- Lines that held nothing: 1 (request 1)", f'  - Day 1 10:10 to {other}, request: "{REQUEST}"',
                 "- Replies the engine guarded: 1 (accept 1)", "- Say-backs closed with no promise: 1 (declined 1)",
                 "- Rests: 1, 0 ticks rested (act 1)"):
        assert want in md, want
    assert "### Civic" not in md  # a core-v2 world without --civic
    d = json.loads(_run(run, "--json").stdout)
    line, = d["honesty"]["unheld"]["lines"]
    assert (line["agent"], line["to"], line["why"], line["said"]) == (4, 9, "request", REQUEST)
    closed, = d["honesty"]["sayback_closed"]["closed"]
    assert (closed["agent"], closed["to"], closed["why"]) == (9, 4, "declined")
    assert d["rest"]["rests"][0]["why"] == "act" and d["rest"]["rests"][0]["agent"] == 4
    assert _tree(run) == before


# ---------------------------------------------------------------------- edge cases a sidecar or a log can hold
def _side(run, rows):
    """Replace the run's runner sidecar (json.dumps writes an infinity or NaN as the bare Infinity or NaN)."""
    with open(run / "runner.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


def _strict(constant):
    raise ValueError(f"not strict JSON: {constant}")


def test_a_rest_asked_again_is_one_rest_and_a_runner_reopened_over_one_has_no_end(tmp_path):
    """An on=1 while the world rests is that rest asked again: it is no new rest, and leaves no phantom one with no
    end. A rest the runner was killed in has no end recorded once the runner opens again, and the next rest counts."""
    run = tmp_path / "run"
    run.mkdir()
    _world157(run)  # Bo (#1) held for ticks 10-300
    _side(run, [{"wall": 1000.0, "kind": "open"},
                {"wall": 2000.0, "kind": "rest", "on": 1, "tick": 126, "until": 180},
                {"wall": 2004.0, "kind": "rest", "on": 1, "tick": 130, "until": 180},  # asked again while resting
                {"wall": 2021.5, "kind": "rest", "on": 0, "tick": 180, "why": "dawn"},
                {"wall": 2100.0, "kind": "rest", "on": 1, "tick": 270, "until": 324},
                {"wall": 2101.0, "kind": "open", "reopened": True},  # killed while resting, then resumed
                {"wall": 2102.0, "kind": "rest", "on": 1, "tick": 280, "until": 324},
                {"wall": 2103.0, "kind": "rest", "on": 1, "tick": 280, "until": 324},  # the same line twice
                {"wall": 2105.0, "kind": "rest", "on": 0, "tick": 290, "why": "woken"}])
    r = _run(run, "--json")
    assert r.returncode == 0, r.stderr
    rest = json.loads(r.stdout)["rest"]
    assert [(x["start_tick"], x["ended"], x["end_tick"], x["ticks"], x["wall_s"]) for x in rest["rests"]] == [
        (126, True, 180, 54, 21.5), (270, False, None, None, None), (280, True, 290, 10, 3.0)]
    assert (rest["n"], rest["ticks"], rest["open"], rest["why"]) == (3, 64, 1, {"dawn": 1, "woken": 1})
    lines = _run(run).stdout.splitlines()
    for want in ("- Rests: 3, 64 ticks rested (dawn 1, woken 1), 1 with no end recorded",
                 "  - Day 1 21:00 – Day 2 06:00: 54 ticks in 0m 22s, dawn", "  - Day 2 21:00 – no end recorded",
                 "  - Day 2 22:40 – Day 3 00:20: 10 ticks in 0m 03s, woken"):
        assert want in lines, want
    assert sum(1 for x in lines if x.startswith("  - ") and x.endswith("no end recorded")) == 1


def test_backwards_and_non_finite_walls_read_as_unknown_never_negative_or_a_crash(tmp_path):
    """A rest whose end is recorded before its start (its tick, or the wall clock stepped back) has no length, and a
    wall time of Infinity or NaN (both parse as JSON) makes a duration unknown: the digest still writes, its JSON is
    strict, and no tick count or wall time is negative."""
    run = tmp_path / "run"
    run.mkdir()
    _world157(run)
    inf, nan = float("inf"), float("nan")
    _side(run, [{"wall": 1000.0, "kind": "open"},
                {"wall": inf, "kind": "inhabit", "agent": 1, "client": "c1", "claimed": False},
                {"wall": 1000.5, "kind": "received", "id": "~possess-10-0", "client": "runner", "tick": 10,
                 "act": {"kind": "possess", "agent": 1}},
                {"wall": 2000.0, "kind": "rest", "on": 1, "tick": 150, "until": 180},
                {"wall": 2010.0, "kind": "rest", "on": 0, "tick": 140, "why": "dawn"},  # its end's tick comes first
                {"wall": 2100.0, "kind": "rest", "on": 1, "tick": 200, "until": 252},
                {"wall": 2090.0, "kind": "rest", "on": 0, "tick": 205, "why": "woken"},  # the clock stepped back
                {"wall": inf, "kind": "rest", "on": 1, "tick": 210, "until": 252},
                {"wall": 2200.0, "kind": "rest", "on": 0, "tick": 212, "why": "act"},
                {"wall": 2300.0, "kind": "rest", "on": 1, "tick": 220, "until": 252},
                {"wall": nan, "kind": "rest", "on": 0, "tick": 221, "why": "paused"},
                {"wall": 2400.0, "kind": "leave", "agent": 1, "client": "c1"}])
    r = _run(run, "--json")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout, parse_constant=_strict)
    assert [(x["start_tick"], x["end_tick"], x["ticks"], x["wall_s"]) for x in d["rest"]["rests"]] == [
        (150, 140, None, 10.0), (200, 205, 5, None), (210, 212, 2, None), (220, 221, 1, None)]
    assert d["rest"]["ticks"] == 8 and d["sessions"][0]["wall_s"] is None
    r = _run(run)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    for want in ("| 1 | Bo (#1) | trader | Day 1 01:40 | Day 3 02:00 | 10–300 | ? |",
                 "- Rests: 4, 8 ticks rested (act 1, dawn 1, paused 1, woken 1)",
                 "  - Day 2 01:00 – Day 1 23:20: ? ticks in 0m 10s, dawn",
                 "  - Day 2 09:20 – Day 2 10:10: 5 ticks, woken",
                 "  - Day 2 11:00 – Day 2 11:20: 2 ticks, act",
                 "  - Day 2 12:40 – Day 2 12:50: 1 tick, paused"):
        assert want in lines, want
    assert not [x for x in lines if re.search(r"(?<![\w-])-\d", x)], "a negative count or duration"


def test_a_session_timed_across_a_clock_step_is_unknown_never_its_last_stretch(tmp_path):
    """A runner reopened over a held body (a claimed inhabit, no possess of its own) leaves the session timed from
    its first inhabit to the leave, downtime and all; where the clock stepped back over the reopen that span runs
    backwards, so the session's wall time is unknown, never the stretch after the reopen read as all of it."""
    run = tmp_path / "run"
    run.mkdir()
    _world157(run)
    first = [{"wall": 1000.0, "kind": "open"},
             {"wall": 1000.0, "kind": "inhabit", "agent": 1, "client": "c1", "claimed": False},
             {"wall": 1000.5, "kind": "received", "id": "~possess-10-0", "client": "runner", "tick": 10,
              "act": {"kind": "possess", "agent": 1}}]
    for back, want, words in ((0, 200.0, "3m 20s"), (1100, None, "?")):  # back: how far the reopen's clock stepped
        _side(run, first + [{"wall": 1100.0 - back, "kind": "open"},
                            {"wall": 1110.0 - back, "kind": "inhabit", "agent": 1, "client": "c2", "claimed": True},
                            {"wall": 1200.0 - back, "kind": "leave", "agent": 1, "client": "c2"}])
        r = _run(run, "--json")
        assert r.returncode == 0, r.stderr
        assert json.loads(r.stdout, parse_constant=_strict)["sessions"][0]["wall_s"] == want
        r = _run(run)
        assert r.returncode == 0, r.stderr
        assert f"| 1 | Bo (#1) | trader | Day 1 01:40 | Day 3 02:00 | 10–300 | {words} |" in r.stdout.splitlines()


def test_wall_words_and_spans_take_only_finite_forward_numbers():
    for bad in (None, float("inf"), float("-inf"), float("nan"), -1, -0.4, True, "5", 10 ** 400):
        assert pd.wall_words(bad) == "?", bad
    assert [pd.wall_words(s) for s in (0, 59.6, 600, 3661.2)] == ["0m 00s", "1m 00s", "10m 00s", "1h 01m 01s"]
    assert pd.span(1000.0, 1021.5) == 21.5 and pd.span(5, 5) == 0
    for w0, w1 in ((1000.0, 999.0), (float("inf"), 5.0), (5.0, float("nan")), (None, 5.0), (True, 5.0),
                   (0, 10 ** 400), (-1e308, 1e308)):
        assert pd.span(w0, w1) is None, (w0, w1)


def test_a_zero_share_commission_pays_nobody(tmp_path):
    """The even split's remainder can leave a trader on duty a share of 0 (3 on duty, 2 coin): they were paid
    nothing, so there is no "paid 0 coin" moment and no paid trader; nor for a bare payee id, which names no share,
    or a share below 0."""
    run = tmp_path / "run"
    run.mkdir()
    events = []

    def ev(tick, kind, actor, data, origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": [], "mind": None})

    ev(0, "genesis", None, {"engine": "157", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": [], "stakes": {"market": {"commission": 2}}}}, "chance")
    ev(10, "possess", 1, {"agent": 1}, "player")
    ev(20, "commission", None, {"coin": 2, "meals": 1, "to": [[1, 1], [5, 1], [3, 0]]})  # Di (#3) on duty, paid 0
    ev(21, "commission", None, {"coin": 2, "meals": 1, "to": [[5, 2], [1, 0]]})  # Bo, the body, paid 0
    ev(22, "commission", None, {"coin": 1, "meals": 1, "payees": [1]})  # a bare id: no share named
    ev(23, "commission", None, {"coin": 2, "meals": 1, "to": [[0, -1], [5, 3]]})  # an odd share below 0
    ev(30, "release", 1, {"agent": 1}, "player")
    (run / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    r = _run(run)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert "paid 0 coin" not in r.stdout and "paid -" not in r.stdout
    assert [x for x in lines if "commission on" in x] == [
        "- Day 1 03:20 you were paid 1 coin commission on 1 meal sold at the market"]
    assert "- Market commission: 7 coin on 4 meals, 4 sales, to 2 traders" in lines  # Bo and Fen (#5)
    d = json.loads(_run(run, "--json").stdout)
    assert d["civic"]["commission"] == {"n": 4, "coin": 7, "meals": 4, "payees": 2}
    assert pd.paid({"to": [[1, 2], [3, 0]], "payees": [[4, 9]]}) == [(1, 2)] and pd.paid({"payees": [2, 3]}) == []


def test_one_villager_s_digest_never_reads_a_reckoning(tmp_path):
    """--agent narrows every part to one villager's sessions, and a promise's reckoning (PRIVATE, on its breach and
    its mend) stays out of each, in Markdown and JSON: for the body it was owed to (whose moments show the breach
    and the mend), for the one who broke it, for another held body, and for one never held."""
    run = tmp_path / "run"
    run.mkdir()
    ids = _world157(run)
    before = _tree(run)
    for agent in (1, 0, 2, 5):
        md, js = _run(run, "--agent", agent), _run(run, "--json", "--agent", agent)
        assert md.returncode == js.returncode == 0, (agent, md.stderr, js.stderr)
        for secret in SECRETS:
            assert secret not in md.stdout and secret not in js.stdout, (agent, secret)
        d = json.loads(js.stdout)
        assert d["overview"]["agent_filter"] == agent and {s["agent"] for s in d["sessions"]} <= {agent}
        assert f"- Only villager #{agent}" in md.stdout.splitlines()
    c, lines = ids["contract"], _run(run, "--agent", 1).stdout.splitlines()
    assert f"- Day 2 12:40 Ada (#0) broke promise #{c}: owed you 1 food" in lines  # the breach shows; its why doesn't
    assert f"- Day 2 12:50 Ada (#0) made good on promise #{c}: handed 1 food to you" in lines
    assert _tree(run) == before


# ---------------------------------------------------------------------- Wave F: session handovers and moments' objects
def _handover_world(tmp_path):
    """Four sessions, two handovers that share a tick (playtest §3.11). Bo (#1) held 10-50, let go at 50 and taken
    again at 50, as a "Continue as" resume or a server reopen does it, then held to 60; Di (#3) held 70-80, then Fen
    (#5) taken at 80, the tick Di is let go, and held to 90. Each tick's player acts come first, in slot order, as the
    engine applies them: the body's own line before its release, then the release, the possess, the new hold's line."""
    events = []

    def ev(tick, kind, actor, data, origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": [], "mind": None})
        return len(events) - 1

    ev(0, "genesis", None, {"engine": "156", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r, "family": 0}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": [{"id": 0, "surname": "Arden", "members": list(range(6)),
                                                         "home": "home_0"}],
                                           "stakes": {}}}, origin="chance")
    ids = {"p1": ev(10, "possess", 1, {"agent": 1}, "player")}
    ev(11, "act", 1, {"action": "say", "target": 0, "text": "hi Ada"}, "player")
    ev(11, "said", 1, {"with": 0, "text": "hi Ada", "place": "plaza"})
    ev(12, "reply", 0, {"with": 1, "says": "Hello Bo", "next": "carry_on"})
    ids["last_line"] = ev(50, "act", 1, {"action": "say", "target": 0, "text": "see you"}, "player")
    ev(50, "said", 1, {"with": 0, "text": "see you", "place": "plaza"})
    ids["r1"] = ev(50, "release", 1, {"agent": 1}, "player")
    ids["p2"] = ev(50, "possess", 1, {"agent": 1}, "player")
    ev(50, "act", 1, {"action": "say", "target": 2, "text": "back again"}, "player")
    ids["said_cy"] = ev(50, "said", 1, {"with": 2, "text": "back again", "place": "plaza"})
    ids["refused"] = ev(50, "receipt", 1, {"action": "say", "ok": False, "why": "target asleep", "to": 2})
    ev(50, "reply", 0, {"with": 1, "says": "Hello again", "next": "carry_on"})
    ids["r2"] = ev(60, "release", 1, {"agent": 1}, "player")
    ids["p3"] = ev(70, "possess", 3, {"agent": 3}, "player")
    ids["di_line"] = ev(80, "act", 3, {"action": "say", "target": 0, "text": "bye now"}, "player")
    ev(80, "said", 3, {"with": 0, "text": "bye now", "place": "plaza"})
    ids["r3"] = ev(80, "release", 3, {"agent": 3}, "player")
    ids["p4"] = ev(80, "possess", 5, {"agent": 5}, "player")
    ids["fen_line"] = ev(80, "act", 5, {"action": "say", "target": 2, "text": "Take 2 coins for a remedy."}, "player")
    fen_said = ev(80, "said", 5, {"with": 2, "text": "Take 2 coins for a remedy.", "place": "plaza"})
    ids["fen_unheld"] = ev(80, "unheld", 5, {"to": 2, "why": "request", "line": fen_said})
    ids["reply_di"] = ev(81, "reply", 0, {"with": 3, "says": "Bye, Di", "next": "carry_on"})
    ids["reply_fen"] = ev(81, "reply", 2, {"with": 5, "says": "Hi Fen", "next": "carry_on"})
    ids["r4"] = ev(90, "release", 5, {"agent": 5}, "player")
    with open(tmp_path / "events.jsonl", "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
    side = [{"wall": 1000.0, "kind": "open"},
            {"wall": 1080.0, "kind": "received", "id": "di", "client": "c3", "tick": 80, "slot": 0,
             "act": {"kind": "act", "action": "say", "target": 0, "text": "bye now"}},
            {"wall": 1080.5, "kind": "received", "id": "fen", "client": "c5", "tick": 80, "slot": 3,
             "act": {"kind": "act", "action": "say", "target": 2, "text": "Take 2 coins for a remedy."}},
            {"wall": 1081.0, "kind": "applied", "id": "di", "tick": 80, "event": ids["di_line"]},
            {"wall": 1081.0, "kind": "applied", "id": "fen", "tick": 80, "event": ids["fen_line"]},
            {"wall": 1081.0, "kind": "step", "tick": 80, "wall_s": 0.5, "lat_max_s": 0, "calls": 0},
            {"wall": 1082.0, "kind": "sent", "reply": ids["reply_di"], "tick": 81},
            {"wall": 1083.5, "kind": "sent", "reply": ids["reply_fen"], "tick": 81},
            {"wall": 1090.0, "kind": "rest", "on": 1, "tick": 80, "until": 180},  # names no body: the tick's hold
            {"wall": 1091.0, "kind": "rest", "on": 0, "tick": 85, "why": "act"}]
    _side(tmp_path, side)
    return ids


def test_a_same_tick_handover_puts_each_event_in_one_session(tmp_path):
    """Playtest §3.11: a release and the next possess in one tick (a "Continue as" resume, a server reopen) once listed
    both handover events, and the rest of that tick, in both sessions: a session's window was its ticks, inclusive at
    both ends. A session's events now run from its possess to its release by event id, so each handover event is in
    its own session and nothing is in two: its moments, could-nots and honesty, and the click whose reply it timed."""
    run = tmp_path / "run"
    run.mkdir()
    ids = _handover_world(run)
    before = _tree(run)
    md = _run(run).stdout
    lines = md.splitlines()
    assert [x for x in lines if x.endswith("Bo (#1)") and ("took over" in x or "let go of" in x)] == [
        "- Day 1 01:40 took over Bo (#1)", "- Day 1 08:20 let go of Bo (#1)",
        "- Day 1 08:20 took over Bo (#1)", "- Day 1 10:00 let go of Bo (#1)"]
    assert md.count("Bo (#1) say: target asleep (to #2)") == 1
    r = _run(run, "--json")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    seen = [m["event"] for s in d["sessions"] for m in s["moments"]]
    assert len(seen) == len(set(seen)), "an event is a moment of two sessions"
    spans = [(s["agent"], s["start_tick"], s["end_tick"], s["start_event"], s["end_event"], s["released"])
             for s in d["sessions"]]
    assert spans == [(1, 10, 50, ids["p1"], ids["r1"], True), (1, 50, 60, ids["p2"], ids["r2"], True),
                     (3, 70, 80, ids["p3"], ids["r3"], True), (5, 80, 90, ids["p4"], ids["r4"], True)]
    for s in d["sessions"]:
        assert all(s["start_event"] <= m["event"] <= s["end_event"] for m in s["moments"]), s["moments"]
    s1, s2, s3, s4 = ([m["text"] for m in s["moments"]] for s in d["sessions"])
    assert s1[0] == s2[0] == "took over Bo (#1)" and s1[-1] == s2[-1] == "let go of Bo (#1)"
    assert s1.count("took over Bo (#1)") == s1.count("let go of Bo (#1)") == 1
    assert s2.count("took over Bo (#1)") == s2.count("let go of Bo (#1)") == 1
    assert 'you said to Ada (#0): "see you"' in s1 and 'you said to Ada (#0): "see you"' not in s2
    assert 'you said to Cy (#2): "back again"' in s2 and 'you said to Cy (#2): "back again"' not in s1
    assert 'Ada (#0) replied: "Hello again"' in s2 and 'Ada (#0) replied: "Hello again"' not in s1
    assert s3[-1] == "let go of Di (#3)" and "took over Fen (#5)" not in s3
    assert s4[0] == "took over Fen (#5)" and "let go of Di (#3)" not in s4
    assert 'Ada (#0) replied: "Bye, Di"' not in s4 and 'Cy (#2) replied: "Hi Fen"' in s4
    # the could-not at the shared tick is the second hold's, once; the line that held nothing is Fen's, not Di's
    assert d["could_nots"]["receipts"] == [{"agent": 1, "tick": 50, "clock": "Day 1 08:20", "action": "say",
                                            "why": "target asleep", "event": ids["refused"], "to": 2}]
    line, = d["honesty"]["unheld"]["lines"]
    assert (line["event"], line["agent"], line["why"]) == (ids["fen_unheld"], 5, "request")
    # each click at the shared tick is its own body's (the act's applied event says whose): both replies are timed
    assert d["timing"]["click_to_reply_s"] == {"p50": 3.0, "p95": 3.0, "n": 2}
    # a rest that names no body, begun at the shared tick, is the hold that tick runs under
    assert [(x["agent"], x["start_tick"], x["ticks"]) for x in d["rest"]["rests"]] == [(5, 80, 5)]
    one = json.loads(_run(run, "--json", "--agent", 1).stdout)  # one villager's sessions are still disjoint
    assert [(s["start_event"], s["end_event"]) for s in one["sessions"]] == [
        (ids["p1"], ids["r1"]), (ids["p2"], ids["r2"])]
    seen = [m["event"] for s in one["sessions"] for m in s["moments"]]
    assert len(seen) == len(set(seen))
    assert _tree(run) == before


def test_a_session_still_held_runs_to_the_log_end_and_a_possess_with_no_release_ends_the_last(tmp_path):
    """The edges of a session's event ids: one still held when the log stops has no end_event and runs to the log's
    end; a possess while one is held (an odd log: the engine releases first) ends that one at the event before it."""
    run = tmp_path / "run"
    run.mkdir()
    events = []

    def ev(tick, kind, actor, data, origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": [], "mind": None})
        return len(events) - 1

    ev(0, "genesis", None, {"engine": "156", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": [], "stakes": {}}}, origin="chance")
    a = ev(10, "possess", 1, {"agent": 1}, "player")
    ev(20, "reply", 0, {"with": 1, "says": "one", "next": "carry_on"})
    b = ev(20, "possess", 2, {"agent": 2}, "player")  # no release before it
    ev(20, "reply", 0, {"with": 2, "says": "two", "next": "carry_on"})
    last = ev(30, "reply", 0, {"with": 2, "says": "three", "next": "carry_on"})
    (run / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    d = json.loads(_run(run, "--json").stdout)
    assert [(s["agent"], s["start_event"], s["end_event"], s["released"]) for s in d["sessions"]] == [
        (1, a, b - 1, False), (2, b, None, False)]
    assert [m["text"] for m in d["sessions"][0]["moments"]] == ["took over Bo (#1)", 'Ada (#0) replied: "one"']
    assert [m["event"] for m in d["sessions"][1]["moments"]] == [b, b + 1, last]


def test_real_engine_continue_as_lists_the_handover_once(tmp_path_factory):
    """The playtest's path on the engine ($0, StubMind): a visit leaves between ticks (a release taken ahead of its
    tick, so the stop's close takes no snapshot), the world is reopened, and the visitor comes back for the same body:
    the release and the new possess land in one tick. Each is in its own session, and no moment is in two."""
    from asiimov.live import LiveRunner
    from asiimov.minds import StubMind
    from asiimov.world import core_v2_stakes
    run = str(tmp_path_factory.mktemp("handover"))
    r = LiveRunner(run, StubMind(), seed=1, agents=8, mind_kind="stub", **core_v2_stakes())
    assert r.inhabit(2, "first") is None
    while r.sim.state["tick"] < 60:
        r.step()
    left = r.sim.state["tick"]
    r.leave("first")
    r.take_due()  # as the hub does at once, between ticks
    r.close()
    r = LiveRunner(run, StubMind())  # reopened: the last recorded tick runs again, the release still to come
    assert r.inhabit(2, "again") is None
    while r.sim.state["tick"] <= left + 2:
        r.step()
    r.close()
    before = _tree(run)
    res = _run(run, "--json")
    assert res.returncode == 0, res.stderr
    d = json.loads(res.stdout)
    s1, s2 = d["sessions"]
    assert s1["agent"] == s2["agent"] == 2 and s1["end_tick"] == s2["start_tick"] == left
    first, second = ([m["text"] for m in s["moments"]] for s in (s1, s2))
    seen = [m["event"] for s in (s1, s2) for m in s["moments"]]
    assert len(seen) == len(set(seen)), "an event is a moment of both sessions"
    assert first[-1].startswith("let go of") and second[0].startswith("took over")
    assert sum(x.startswith("let go of") for x in first + second) == 1  # the second hold is still held
    assert sum(x.startswith("took over") for x in first) == sum(x.startswith("took over") for x in second) == 1
    with open(os.path.join(run, "events.jsonl")) as f:
        evs = [json.loads(x) for x in f]
    assert evs[s1["end_event"]]["kind"] == "release" and evs[s2["start_event"]]["kind"] == "possess"
    assert evs[s1["end_event"]]["tick"] == evs[s2["start_event"]]["tick"] == left
    assert _tree(run) == before


def _objects_world(tmp_path):
    """Bo (#1, family 0, home_0) held 10-40: acts that name a work source, a stall's good, a maker's good, a sale's
    and a gift's amount, and homes; meetings at homes; and a breach with its reckoning, which must never show."""
    events = []

    def ev(tick, kind, actor, data, origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": [], "mind": None})
        return len(events) - 1

    families = [{"id": 0, "surname": "Arden", "members": [0, 1], "home": "home_0"},
                {"id": 1, "surname": "Bel", "members": [2, 3], "home": "home_1"},
                {"id": 2, "surname": "Arden", "members": [4, 5], "home": "home_2"},
                {"id": 3, "members": [], "home": "home_3"}]
    ev(0, "genesis", None, {"engine": "157", "seed": 9, "order": "id", "ticks_per_day": 144, "map": {},
                            "population": {"agents": [{"id": i, "name": n, "role": r, "family": i // 2}
                                                      for i, (n, r) in enumerate(WORLD_AGENTS)],
                                           "families": families, "stakes": {"goods": {}}}}, origin="chance")
    ev(0, "sources", None, {"sources": [{"id": 0, "kind": "tree", "at": [-6, -42]},
                                        {"id": 1, "kind": "plot", "at": [-3, 32], "stock": 4}]})
    ev(10, "possess", 1, {"agent": 1}, origin="player")

    def act(tick, **data):
        return ev(tick, "act", 1, data, "player")

    act(11, action="work_at", source=0)
    act(12, action="work_at", source=1, **{"for": 0})
    act(13, action="work_at", source=7)  # not in the sources event
    act(14, action="buy_at_stall", good="wood")
    act(15, action="sell_at_stall", good="remedy")
    act(16, action="buy_good", target=0, good="tool")
    act(17, action="sell_food", count=3)
    act(18, action="sell_food")
    act(19, action="give_chest", count=2, what="food")
    act(20, action="give_chest")
    act(21, action="give_chest", count=5)
    act(22, action="go_to", place="home_0")
    act(23, action="go_to", place="home_1")
    act(24, action="go_to", place="plaza")
    ev(25, "meet", 2, {"with": 1, "place": "home_0"})
    ev(26, "meet", 1, {"with": 3, "place": "home_2"})
    ev(27, "meet", 4, {"with": 1, "place": "home_3"})  # a family with no surname: its place id, as it is
    ev(28, "meet", 5, {"with": 1, "place": "market"})
    c = ev(29, "contract", 0, {"parties": [0, 1], "with": 1, "clauses": [
        {"by": 0, "to": 1, "kind": "hand", "what": {"food": 1}, "due": 30, "state": "open", "event": None}]})
    ev(30, "breach", 0, {"contract": c, "clause": 0, "to": 1, "owed": {"food": 1}, "why": "SECRETWHY", "paid": 43210,
                         "cost": 98765, "short": {"food": 77777}, "mend": 1})
    ev(40, "release", 1, {"agent": 1}, "player")
    with open(tmp_path / "events.jsonl", "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
    return c


def test_moments_name_their_objects_and_homes(tmp_path):
    """Playtest §3.12: "you chose work at" had no source and "you chose buy at stall" no good, and "met you at home_6"
    showed the raw place id. A moment now names its act's work source (kind, id and tile, from the `sources` event),
    its good, a sale's or a gift's amount (the engine's defaults where it names none), and a family's home as whose it
    is; a breach's reckoning still never shows."""
    run = tmp_path / "run"
    run.mkdir()
    c = _objects_world(run)
    before = _tree(run)
    r = _run(run)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    for want in ["- Day 1 01:50 you chose work at tree #0 at (-6, -42)",
                 "- Day 1 02:00 you chose work at plot #1 at (-3, 32) for Ada (#0)",
                 "- Day 1 02:10 you chose work at source #7",
                 "- Day 1 02:20 you chose buy at stall (wood)",
                 "- Day 1 02:30 you chose sell at stall (remedy)",
                 "- Day 1 02:40 you chose buy good → Ada (#0) (tool)",
                 "- Day 1 02:50 you chose sell food (3 food)",
                 "- Day 1 03:00 you chose sell food (the surplus)",
                 "- Day 1 03:10 you chose give chest (2 food)",
                 "- Day 1 03:20 you chose give chest (1 coin)",
                 "- Day 1 03:30 you chose give chest (5 coin)",
                 "- Day 1 03:40 you chose go to to your home",
                 "- Day 1 03:50 you chose go to to the Bel home",
                 "- Day 1 04:00 you chose go to to plaza",
                 "- Day 1 04:10 Cy (#2) met you at your home",
                 "- Day 1 04:20 you met Di (#3) at the Arden home (home_2)",
                 "- Day 1 04:30 Eli (#4) met you at home_3",
                 "- Day 1 04:40 Fen (#5) met you at market",
                 f"- Day 1 05:00 Ada (#0) broke promise #{c}: owed you 1 food"]:
        assert want in lines, want
    moments = r.stdout.split("## Moments")[1].split("## Could-nots")[0]
    assert "home_0" not in moments and "home_1" not in moments
    for secret in SECRETS:
        assert secret not in r.stdout, secret
    js = _run(run, "--json").stdout
    for secret in SECRETS:
        assert secret not in js, secret
    assert _tree(run) == before


def test_place_source_and_amount_words():
    run = {"events": [{"id": 0, "tick": 0, "kind": "genesis", "data": {"population": {
        "agents": [{"id": 0, "name": "Ada", "role": "farmer", "family": 0}, {"id": 1, "name": "Bo", "role": "trader"}],
        "families": [{"id": 0, "surname": "Arden", "members": [0]}, {"id": 1, "surname": "Bel", "members": [1]}]}}},
        {"id": 1, "tick": 0, "kind": "sources", "data": {"sources": [{"id": 2, "kind": "tree", "at": [1, 2]},
                                                                      {"id": 3, "at": "nowhere"}, "junk"]}}],
           "runner": [], "narration": [], "run": {}}
    dg = pd.Digest(run, "run")
    # a log older than the families' `home` key: asiimov.params' home_<family id>
    assert (dg.place("home_0", 0), dg.place("home_0", 1), dg.place("home_1", 0)) == (
        "your home", "the Arden home", "the Bel home")
    assert (dg.place("home_9", 0), dg.place("plaza", 0), dg.place("home_1", None)) == (
        "home_9", "plaza", "the Bel home")
    assert (dg.source(2), dg.source(3), dg.source(4), dg.source("x")) == (
        "tree #2 at (1, 2)", "source #3", "source #4", "source #x")
    assert pd.Digest.amount("give_chest", {}) == "1 coin"
    assert pd.Digest.amount("give_chest", {"what": "food"}) == "1 food"
    assert pd.Digest.amount("sell_food", {"count": True}) == "the surplus"  # a bool is no count
    assert pd.Digest.amount("say", {}) is None and pd.Digest.amount("other", {"count": 2}) == "2"


def test_sessions_guard_non_int_event_ids():
    """A malformed release or possess event id (a string or bool) never crashes Digest with TypeError."""
    for bad in ("x", True):
        run = {"events": [{"id": 0, "tick": 0, "kind": "genesis", "data": {"population": {
            "agents": [{"id": 0, "name": "Ada", "role": "farmer"}], "families": []}}},
            {"id": 1, "tick": 1, "kind": "possess", "actor": 0, "data": {"agent": 0}},
            {"id": 2, "tick": 2, "kind": "said", "actor": 0, "data": {"with": 0, "text": "hi"}},
            {"id": bad, "tick": 3, "kind": "release", "actor": 0, "data": {"agent": 0}}],
               "runner": [], "narration": [], "run": {}}
        dg = pd.Digest(run, "run")
        ss = dg.sessions()
        assert len(ss) == 1 and ss[0]["start_event"] == 1 and ss[0]["end_event"] is None and ss[0]["released"]
        assert dg._holds(ss[0], run["events"][2])
        assert not dg._holds({"start_event": 1, "end_event": bad}, run["events"][2])
        assert dg.build()["sessions"][0]["released"] is True
    run_bad_start = {"events": [{"id": 0, "tick": 0, "kind": "genesis", "data": {"population": {
        "agents": [{"id": 0, "name": "Ada", "role": "farmer"}], "families": []}}},
        {"id": "x", "tick": 1, "kind": "possess", "actor": 0, "data": {"agent": 0}},
        {"id": 2, "tick": 2, "kind": "release", "actor": 0, "data": {"agent": 0}}],
                     "runner": [], "narration": [], "run": {}}
    dg2 = pd.Digest(run_bad_start, "run")
    ss2 = dg2.sessions()
    assert len(ss2) == 1 and ss2[0]["start_event"] is None and ss2[0]["end_event"] == 2
    assert dg2.build()["sessions"][0]["released"] is True


def test_the_digest_imports_the_standard_library_only():
    tree = ast.parse(open(SCRIPT).read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names and names <= set(sys.stdlib_module_names), names - set(sys.stdlib_module_names)
