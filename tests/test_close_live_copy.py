"""scripts/close_live_copy.py (T2, 03 playtest §4.4): an open live world's copy, closed the way asiimov.live reopens
one, holds the source's log byte for byte and one end line that replay reproduces; anything else is refused or
fails, and the source is never written ($0: StubMind worlds)."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys

import pytest

from asiimov.events import read_jsonl
from asiimov.live import LiveRunner
from asiimov.minds import ReplayDivergence, StubMind
from asiimov.replay import replay
from asiimov.sim import ENGINE_VERSION
from asiimov.world import core_v2_stakes

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "close_live_copy.py")
spec = importlib.util.spec_from_file_location("close_live_copy", SCRIPT)
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)


def _world(run: str, leave: bool, again: bool = False) -> dict:
    """An open world as asiimov.live leaves it: villager 2 held from tick 0 to 60, then the server stopped."""
    r = LiveRunner(run, StubMind(), seed=1, agents=8, mind_kind="stub", **core_v2_stakes())
    assert r.inhabit(2, "first") is None
    while r.sim.state["tick"] < 60:
        r.step()
    if leave:
        r.leave("first")
        r.take_due()  # as the hub does at once, between ticks: the close takes no snapshot
    r.close()
    if again:  # "Continue as": reopened (the last recorded tick runs again), held to 75 and left the same way
        r = LiveRunner(run, StubMind())
        assert r.inhabit(2, "again") is None
        while r.sim.state["tick"] < 75:
            r.step()
        r.leave("again")
        r.take_due()
        r.close()
    return {"dir": run, "view_tick": r.sim.state["tick"]}


@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    """Three open worlds, never written by a test (each closes a copy): `left`, a visit that left between ticks, so
    the last recorded tick runs again; `stopped`, a server stopped with the body still held (its close took a
    snapshot at the view tick, so nothing runs again); `again`, a left world reopened and visited a second time."""
    base = tmp_path_factory.mktemp("open")
    return {"left": _world(str(base / "left"), True), "stopped": _world(str(base / "stopped"), False),
            "again": _world(str(base / "again"), True, again=True)}


def _tree(path) -> dict:
    """Every file and directory under `path`: mode, size, mtime and content hash. Equal before and after means
    nothing was written, made or removed there."""
    out = {}
    for root, dirs, files in os.walk(path):
        for n in dirs + files:
            p = os.path.join(root, n)
            st = os.lstat(p)
            digest = None
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    digest = hashlib.sha256(f.read()).hexdigest()
            out[os.path.relpath(p, path)] = (st.st_mode, st.st_size, st.st_mtime_ns, digest)
    st = os.lstat(path)
    out["."] = (st.st_mode, st.st_mtime_ns)
    return out


def _close(capsys, *args):
    code = cl.main([str(a) for a in args])
    out, err = capsys.readouterr()
    return code, out, err


def _partials(d) -> list:
    return [n for n in os.listdir(d) if n.endswith(".partial")]


@pytest.mark.parametrize("name, rerun", [("left", 1), ("stopped", 0), ("again", 1)])
def test_a_copy_closes_to_the_source_bytes_and_one_end_line_that_replay_reproduces(worlds, tmp_path, capsys, name,
                                                                                  rerun):
    """The playtest's paths: a visit left between ticks (resume drops the last recorded tick, which runs again with
    the stub, to the same bytes), a server stopped mid-visit (a snapshot at the view tick: nothing runs again), and a
    world visited twice. The copy's log is the source's, then one end: at the view tick when the stop's close took a
    snapshot there, else just after the last recorded tick (as a reopen picks up there; a tick that left no event,
    like `again`'s 74, leaves nothing to re-run). Replay re-runs the copy to the end's hash; the summary says so; the
    source tree is untouched; the copy holds the rest of the run directory."""
    src, view = worlds[name]["dir"], worlds[name]["view_tick"]
    before = _tree(src)
    with open(os.path.join(src, "events.jsonl"), "rb") as f:
        data = f.read()
    lines = data.split(b"\n")[:-1]
    last_tick = json.loads(lines[-1])["tick"]
    dst = tmp_path / "closed"
    code, out, err = _close(capsys, src, dst, "--json", "--replay")
    assert code == 0, err
    r = json.loads(out)
    with open(dst / "events.jsonl", "rb") as f:
        closed = f.read()
    assert closed.startswith(data) and closed[len(data):].endswith(b"\n") and closed[len(data):].count(b"\n") == 1
    end = json.loads(closed[len(data):])
    ends_at = view if rerun == 0 else last_tick + 1
    assert (end["kind"], end["tick"], end["id"]) == ("end", ends_at, len(lines))
    sim = replay(read_jsonl(str(dst / "events.jsonl")))  # checked here too, not only by the tool
    assert sim.state_hash() == end["data"]["hash"]
    assert r == {"ok": True, "src": os.path.abspath(src), "dst": os.path.realpath(dst), "engine": ENGINE_VERSION,
                 "model": StubMind.model, "source_lines": len(lines), "source_last_tick": last_tick, "torn_bytes": 0,
                 "resumed_at_tick": last_tick if rerun else view, "rerun_ticks": rerun, "end_tick": ends_at,
                 "end_hash": end["data"]["hash"], "copy_lines": len(lines) + 1, "prefix_byte_identical": True,
                 "replay": {"events": len(lines) + 1, "hash": end["data"]["hash"], "match": True}}
    assert os.path.exists(os.path.join(src, "snapshots", f"{view:08d}.json")) == (rerun == 0)  # the stop's close
    assert _tree(src) == before
    assert sorted(os.listdir(dst)) == sorted(os.listdir(src)) and not _partials(tmp_path)
    for n in ("run.json", "runner.jsonl"):
        with open(os.path.join(src, n), "rb") as a, open(dst / n, "rb") as b:
            assert a.read() == b.read(), n
    assert set(os.listdir(os.path.join(src, "snapshots"))) <= set(os.listdir(dst / "snapshots"))
    code, out, err = _close(capsys, dst, tmp_path / "twice", "--json")  # its own output: closed already
    assert code == 2 and "already closed" in err and f"tick {ends_at}" in err and not (tmp_path / "twice").exists()


def test_a_line_cut_off_after_the_last_whole_tick_is_dropped_as_resume_drops_it(worlds, tmp_path, capsys):
    """A kill mid-write after the last tick was whole leaves a torn last line: resume drops it, so the copy holds the
    source's whole lines and the end, and the summary counts what was dropped."""
    src = tmp_path / "torn"
    shutil.copytree(worlds["left"]["dir"], src)
    with open(src / "events.jsonl", "rb") as f:
        whole = f.read()
    torn = b'{"actor":2,"data":{"to":'
    with open(src / "events.jsonl", "ab") as f:
        f.write(torn)
    before = _tree(src)
    code, out, err = _close(capsys, src, tmp_path / "closed")
    assert code == 0, err
    assert f"{len(torn)} bytes of a line cut off mid-write dropped" in out and "replay: not run" in out
    closed = (tmp_path / "closed" / "events.jsonl").read_bytes()
    assert closed.startswith(whole) and closed[len(whole):].count(b"\n") == 1 and torn not in closed
    assert _tree(src) == before


def test_a_last_tick_cut_off_mid_write_fails_and_leaves_no_copy(worlds, tmp_path, capsys):
    """A log whose last recorded tick is partial can't be closed to its own bytes: the re-run tick is whole, so the
    copy holds more than the source. It fails (exit 1), says why, and leaves no copy and no partial one."""
    src = tmp_path / "cut"
    shutil.copytree(worlds["left"]["dir"], src)
    lines = (src / "events.jsonl").read_bytes().split(b"\n")[:-1]
    ticks = [json.loads(x)["tick"] for x in lines]
    t = max(x for x in set(ticks) if x > 0 and ticks.count(x) >= 2)
    keep = max(i for i, x in enumerate(ticks) if x == t)  # the tick's last event and all after it go
    (src / "events.jsonl").write_bytes(b"".join(x + b"\n" for x in lines[:keep]))
    before = _tree(src)
    code, out, err = _close(capsys, src, tmp_path / "closed", "--json", "--replay")
    assert code == 1 and json.loads(out) == {"ok": False, "error": err.strip()[len("close_live_copy: "):],
                                             "refused": False}
    assert f"the source's last tick ({t}) was cut off mid-write" in err and "1 more lines" in err
    assert not (tmp_path / "closed").exists() and not _partials(tmp_path) and _tree(src) == before


def _fake(tmp_path, name: str, log: bytes, model=StubMind.model, mind="stub"):
    d = tmp_path / name
    (d / "snapshots").mkdir(parents=True)
    (d / "events.jsonl").write_bytes(log)
    (d / "run.json").write_text(json.dumps({"seed": 1, "agents": 8, "player": [], "mind": mind, "model": model}))
    return d


def _line(kind="genesis", tick=0, **data) -> bytes:
    return json.dumps({"actor": None, "data": data, "id": 0, "kind": kind, "mind": None, "origin": "rule",
                       "parents": [], "tick": tick}, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def test_refusals_write_nothing_and_say_why(worlds, tmp_path, capsys):
    """Exit 2, nothing written anywhere: a destination that is the source or inside it (however spelled), one that
    exists and isn't an empty directory, a link; a source that is missing, no run directory, empty, not a world's
    log, another engine's, another mind's, or already closed."""
    left = worlds["left"]["dir"]
    before = _tree(left)

    def refused(src, dst):
        code, out, err = _close(capsys, src, dst, "--json", "--replay")
        assert code == 2, (code, out, err)
        got = json.loads(out)
        assert got["ok"] is False and got["refused"] is True and f"close_live_copy: {got['error']}\n" == err
        return got["error"]
    full, afile = tmp_path / "full", tmp_path / "afile"
    full.mkdir()
    (full / "mine.txt").write_text("mine")
    afile.write_text("x")
    os.symlink(left, tmp_path / "to_src")
    (tmp_path / "empty_target").mkdir()
    os.symlink(tmp_path / "empty_target", tmp_path / "to_empty")
    assert "is " + left + " or inside it" in refused(left, left)
    assert "or inside it" in refused(left, os.path.join(left, "closed"))
    assert "or inside it" in refused(left, os.path.join(left, "snapshots", "a", "b"))
    assert "or inside it" in refused(left, os.path.join(left, "snapshots", "..", "x"))
    assert "or inside it" in refused(left, tmp_path / "to_src")
    assert "or inside it" in refused(left, tmp_path / "to_src" / "closed")
    assert "a link" in refused(left, tmp_path / "to_empty")
    assert "isn't empty" in refused(left, full)
    assert "isn't a directory" in refused(left, afile)
    assert os.listdir(full) == ["mine.txt"] and (full / "mine.txt").read_text() == "mine" and afile.read_text() == "x"
    assert os.listdir(tmp_path / "empty_target") == [] and _tree(left) == before  # nothing made inside the source

    assert "no such run directory" in refused(tmp_path / "nowhere", tmp_path / "c")
    assert "not a directory" in refused(afile, tmp_path / "c")
    (tmp_path / "bare").mkdir()
    assert "no events.jsonl" in refused(tmp_path / "bare", tmp_path / "c")
    nosnap = _fake(tmp_path, "nosnap", _line(engine=ENGINE_VERSION))
    os.rmdir(nosnap / "snapshots")
    assert "no snapshots/" in refused(nosnap, tmp_path / "c")
    assert "its log is empty" in refused(_fake(tmp_path, "empty", b""), tmp_path / "c")
    assert "its log is empty" in refused(_fake(tmp_path, "blank", b"\n\n"), tmp_path / "c")
    assert "empty (only 9 bytes of a line cut off mid-write)" in refused(
        _fake(tmp_path, "torn_only", b'{"actor":'), tmp_path / "c")
    assert "isn't JSON lines" in refused(_fake(tmp_path, "junk", b"not json\n"), tmp_path / "c")
    assert "doesn't start with a genesis" in refused(_fake(tmp_path, "headless", _line("walk", 3)), tmp_path / "c")
    assert f"engine 155 wrote its log, and this is engine {ENGINE_VERSION}" in refused(
        _fake(tmp_path, "old", _line(engine="155") + _line("walk", 1)), tmp_path / "c")
    assert "no event with a tick" in refused(
        _fake(tmp_path, "tickless", _line(engine=ENGINE_VERSION) + b'{"kind":"walk"}\n'), tmp_path / "c")
    assert "mind 'noisy-stub-v0'" in refused(
        _fake(tmp_path, "noisy", _line(engine=ENGINE_VERSION), model="noisy-stub-v0"), tmp_path / "c")
    assert "mind 'openai'" in refused(
        _fake(tmp_path, "openai", _line(engine=ENGINE_VERSION), model=None, mind="openai"), tmp_path / "c")
    shut = _fake(tmp_path, "shut", _line(engine=ENGINE_VERSION) + _line("end", 9, hash="ab12"))
    assert "already closed: its log ends with an end event (tick 9, hash ab12)" in refused(shut, tmp_path / "c")
    bad_cfg = _fake(tmp_path, "cfg", _line(engine=ENGINE_VERSION))
    (bad_cfg / "run.json").write_text("[1]")
    assert "holds no run's config" in refused(bad_cfg, tmp_path / "c")
    assert not os.path.lexists(tmp_path / "c") and not _partials(tmp_path) and _tree(left) == before


def test_a_new_path_or_an_empty_directory_takes_the_copy_and_two_closes_agree(worlds, tmp_path, capsys):
    """DST may be new (its parents are made) or an empty directory; the summary reads plainly; closing one source
    twice writes the same bytes."""
    src = worlds["stopped"]["dir"]
    empty = tmp_path / "empty"
    empty.mkdir()
    code, out, err = _close(capsys, src, empty)
    assert code == 0, err
    assert out.startswith(f"closed a copy of {os.path.abspath(src)} at {os.path.realpath(empty)}\n")
    assert "0 tick(s) run again" in out and "then the end" in out and "replay: not run (--replay checks it)" in out
    deep = tmp_path / "a" / "b" / "closed"
    code, out, err = _close(capsys, src, deep, "--replay")
    assert code == 0, err
    assert "replay: match" in out
    assert (deep / "events.jsonl").read_bytes() == (empty / "events.jsonl").read_bytes()
    assert not _partials(tmp_path) and not _partials(tmp_path / "a" / "b")


def test_a_failed_check_or_a_source_that_changes_leaves_no_copy(worlds, tmp_path, capsys, monkeypatch):
    """Exit 1 and no DST (nor a partial one) when the checks don't pass: replay diverging, a log that changed while
    it was copied (its world still running), or a copy resume can't reopen (no valid snapshot)."""
    src = worlds["left"]["dir"]
    before = _tree(src)

    def diverge(events):
        raise ReplayDivergence("event 7 differs")
    monkeypatch.setattr(cl, "replay", diverge)
    code, out, err = _close(capsys, src, tmp_path / "c1", "--replay")
    assert code == 1 and "replay of the closed copy failed (ReplayDivergence: event 7 differs)" in err and not out
    assert not (tmp_path / "c1").exists()
    code, out, err = _close(capsys, src, tmp_path / "c1")  # without --replay it isn't run
    assert code == 0 and "replay: not run" in out
    monkeypatch.undo()

    copytree = shutil.copytree

    def racing(a, b, *more, **kw):  # the world writes on while it is copied (shutil recurses through this too)
        out = copytree(a, b, *more, **kw)
        if os.path.exists(os.path.join(b, "events.jsonl")):
            with open(os.path.join(b, "events.jsonl"), "ab") as f:
                f.write(b'{"kind":"walk"}\n')
        return out
    monkeypatch.setattr(cl.shutil, "copytree", racing)
    code, out, err = _close(capsys, src, tmp_path / "c2", "--json")
    assert code == 1 and "its log changed while it was copied" in err and json.loads(out)["ok"] is False
    assert not (tmp_path / "c2").exists()
    monkeypatch.undo()

    broken = tmp_path / "broken"
    shutil.copytree(src, broken)
    for n in os.listdir(broken / "snapshots"):
        (broken / "snapshots" / n).write_text("not json")
    code, out, err = _close(capsys, broken, tmp_path / "c3")
    assert code == 1 and "didn't resume and close (ValueError: no snapshot in" in err
    assert not (tmp_path / "c3").exists() and not _partials(tmp_path) and _tree(src) == before


def test_the_command_line(worlds, tmp_path):
    """Run as a script from anywhere: the repo is found from the script's own path."""
    def run(*args):
        return subprocess.run([sys.executable, "-B", SCRIPT, *map(str, args)], capture_output=True, text=True,
                              cwd=tmp_path)
    src = worlds["again"]["dir"]
    with open(os.path.join(src, "events.jsonl"), "rb") as f:
        last_tick = json.loads(f.read().split(b"\n")[-2])["tick"]
    p = run(src, tmp_path / "closed", "--json", "--replay")
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    assert r["ok"] and r["prefix_byte_identical"] and r["replay"]["match"] and not p.stderr
    assert (r["source_last_tick"], r["resumed_at_tick"], r["end_tick"]) == (last_tick, last_tick, last_tick + 1)
    p = run(tmp_path / "closed", tmp_path / "twice")
    assert p.returncode == 2 and "already closed" in p.stderr and not p.stdout
    p = run("--help")
    assert p.returncode == 0 and "usage: close_live_copy.py" in p.stdout and "--replay" in p.stdout
