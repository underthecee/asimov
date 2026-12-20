#!/usr/bin/env python3
"""Close a copy of an open live world, so asiimov.replay, `asiimov.soak --check` and check1 can read it.

    python scripts/close_live_copy.py SRC_RUN_DIR DST_RUN_DIR [--json] [--replay]

A live world stays open when its server stops (asiimov.live's LiveRunner.close writes no end event, so the world can
be reopened), and replay, soak --check and check1 refuse a log with no end. This copies SRC to DST and closes the
copy the way asiimov.live reopens a world: persist.resume with the stub mind (the newest valid snapshot, then the
recorded tail re-driven against the log, every event checked), the last recorded tick (which resume drops, as it may
be partial) run again, then finish() for the end event: at the view tick when the stop's close took a snapshot there,
else just after the last recorded tick, where a reopen picks up (a tick that left no event leaves no trace to re-run).
The copy's log must be the source's whole lines byte for byte, then that one end line; with --replay, asiimov.replay
must also re-run it to the end's hash. SRC is only ever read: the copy is built beside DST and moved there only once
every check passes.

Refused (exit 2, nothing written): a SRC that is missing or no run directory, an empty log, a log that is already
closed (it ends with an end event: replay it as it is), a log another engine wrote, a world another mind ran (its
last tick is re-run with the stub, which reproduces only a stub world's log); and a DST that is SRC or inside it, or
that exists and isn't an empty directory. Failed (exit 1, no DST): the copy's log not the source's (the source's
last tick was cut off mid-write, or its world was still running and changed under the copy), resume refusing the
copy, or replay diverging. A line cut off mid-write after the last whole tick is dropped, as resume drops it, and
reported (`torn_bytes`).

Prints what it did (--json: one JSON object): the source's lines and last tick, the tick resume picked up at, the
end's tick and hash, the prefix check and the replay check.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from asiimov import persist  # noqa: E402
from asiimov.events import read_jsonl  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.replay import replay  # noqa: E402
from asiimov.sim import ENGINE_VERSION  # noqa: E402

COPY_SKIP = (".lock", "*.tmp")  # a gateway's world lock (web_play.world_lock), and a write that never finished
SNIPPET = 200                   # how much of a differing line a failure quotes


class Refused(Exception):
    """An input this won't close (exit 2). Nothing was written."""


class Failed(Exception):
    """A close that was tried and didn't check out (exit 1). No DST was made."""


def _inside(path: str, root: str) -> bool:
    """Whether `path` (there or not) is `root` or under it, by the file system's own identity: a link, or a second
    spelling of one directory on a case-blind disk, is caught where comparing names would miss it."""
    p = os.path.abspath(path)
    while True:
        try:
            if os.path.exists(p) and os.path.samefile(p, root):
                return True
        except OSError:
            pass
        up = os.path.dirname(p)
        if up == p:
            return False
        p = up


def read_source(src: str) -> dict:
    """SRC, read once and never written: its log's whole lines and torn tail, and what its first and last lines and
    run.json say. Refused when it can't be closed."""
    if not os.path.isdir(src):
        raise Refused(f"{src}: no such run directory" if not os.path.exists(src) else f"{src}: not a directory")
    log = os.path.join(src, "events.jsonl")
    for name, there in (("events.jsonl", os.path.isfile(log)),
                        ("run.json", os.path.isfile(os.path.join(src, "run.json"))),
                        ("snapshots/", os.path.isdir(os.path.join(src, "snapshots")))):
        if not there:
            raise Refused(f"{src}: no {name}, so no run directory (asiimov.run and asiimov.live write one)")
    with open(log, "rb") as f:
        data = f.read()
    cut = data.rfind(b"\n") + 1
    whole, torn = data[:cut], data[cut:]
    lines = whole.split(b"\n")[:-1]
    if not any(x.strip() for x in lines):
        raise Refused(f"{src}: its log is empty" + (f" (only {len(torn)} bytes of a line cut off mid-write)"
                                                    if torn else ""))
    try:
        first, last = json.loads(lines[0]), json.loads(lines[-1])
    except ValueError as e:
        raise Refused(f"{src}: its log isn't JSON lines ({e})")
    if not (isinstance(first, dict) and first.get("kind") == "genesis" and isinstance(first.get("data"), dict)):
        raise Refused(f"{src}: its log doesn't start with a genesis event, so it is no world's log")
    engine = first["data"].get("engine")
    if engine != ENGINE_VERSION:
        raise Refused(f"{src}: engine {engine} wrote its log, and this is engine {ENGINE_VERSION}, which can't re-run "
                      "it: close it with that engine's checkout")
    if not (isinstance(last, dict) and type(last.get("tick")) is int and last["tick"] >= 0):
        raise Refused(f"{src}: its last whole line is no event with a tick")
    if last.get("kind") == "end":
        raise Refused(f"{src}: already closed: its log ends with an end event (tick {last['tick']}, hash "
                      f"{(last.get('data') or {}).get('hash')}); replay it as it is")
    try:
        with open(os.path.join(src, "run.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise Refused(f"{src}: its run.json can't be read ({e})")
    if not isinstance(cfg, dict):
        raise Refused(f"{src}: its run.json holds no run's config")
    model, mind = cfg.get("model"), cfg.get("mind")
    if model not in (None, StubMind.model) or mind not in (None, "stub"):
        tag = model if model not in (None, StubMind.model) else mind
        raise Refused(f"{src}: a world run with mind {tag!r}: closing re-runs its last recorded tick with the stub "
                      f"mind ({StubMind.model!r}), which reproduces only a stub world's log")
    return {"data": data, "whole": whole, "torn": torn, "lines": lines, "engine": engine, "model": model,
            "last_tick": last["tick"]}


def check_dst(src: str, dst: str) -> str:
    """The real path DST is made at, once it is known to be safe to fill: not SRC, not inside it, and new or an
    empty directory (its parent is made when missing). Refused otherwise; nothing in it is touched."""
    real_src, real = os.path.realpath(src), os.path.realpath(dst)
    if real == real_src or real.startswith(real_src.rstrip(os.sep) + os.sep) or _inside(dst, src):
        raise Refused(f"{dst}: that is {src} or inside it; the copy must go somewhere else")
    if os.path.islink(dst):
        raise Refused(f"{dst}: a link; pick a new path")
    if os.path.lexists(dst):
        if not os.path.isdir(dst):
            raise Refused(f"{dst}: exists and isn't a directory; pick a new path")
        if os.listdir(dst):
            raise Refused(f"{dst}: exists and isn't empty; pick a new path, or empty it")
    try:
        os.makedirs(os.path.dirname(real), exist_ok=True)
    except OSError as e:
        raise Refused(f"{dst}: its parent can't be made ({type(e).__name__}: {e})")
    return real


def _event(line: bytes):
    """A log line read as an event (a dict), or None."""
    try:
        e = json.loads(line)
    except ValueError:
        return None
    return e if isinstance(e, dict) else None


def _mismatch(src_lines: list, closed: bytes, last_tick: int) -> str:
    """Why the closed copy's log isn't the source's whole lines and one end line, for the failure message."""
    body = closed.split(b"\n")[:-1]
    if body and (_event(body[-1]) or {}).get("kind") == "end":
        body = body[:-1]
    if len(body) > len(src_lines) and body[:len(src_lines)] == src_lines:
        return (f"the copy holds {len(body) - len(src_lines)} more lines than the source before its end: the source's "
                f"last tick ({last_tick}) was cut off mid-write, and its re-run is whole where the log is not (a world "
                "killed mid-tick can't be closed to its own bytes; reopen it with asiimov.live instead)")
    for i, (a, b) in enumerate(zip(src_lines, body)):
        if a != b:
            return (f"line {i + 1} differs: the source has {a[:SNIPPET].decode('utf-8', 'replace')!r}, the copy "
                    f"{b[:SNIPPET].decode('utf-8', 'replace')!r}")
    return f"the copy holds {len(src_lines) - len(body)} fewer lines than the source before its end"


def close_copy(src: str, dst: str, check_replay: bool = False) -> dict:
    """SRC's world copied to DST and closed there (see the module docstring); what was done, for the summary."""
    s = read_source(src)
    real = check_dst(src, dst)
    staging = tempfile.mkdtemp(prefix=f".{os.path.basename(real)}.", suffix=".partial", dir=os.path.dirname(real))
    run, done = None, False
    try:
        shutil.copytree(src, staging, symlinks=False, ignore=shutil.ignore_patterns(*COPY_SKIP), dirs_exist_ok=True)
        log = os.path.join(staging, "events.jsonl")
        with open(log, "rb") as f:
            if f.read() != s["data"]:
                raise Failed(f"{src}: its log changed while it was copied; is its world still running? Stop it first")
        try:
            run = persist.resume(staging, StubMind())
            resumed_at = run.sim.state["tick"]
            run.advance(s["last_tick"] + 1)  # the last recorded tick, which resume dropped, run again
            run.finish()
        except Exception as e:  # ReplayDivergence (its tail doesn't re-run here), no valid snapshot, a broken line
            raise Failed(f"{src}: the copy didn't resume and close ({type(e).__name__}: {e})")
        with open(log, "rb") as f:
            closed = f.read()
        rest = closed[len(s["whole"]):]
        if not (closed.startswith(s["whole"]) and rest.endswith(b"\n") and rest.count(b"\n") == 1):
            why = _mismatch(s["lines"], closed, s["last_tick"])
            raise Failed(f"{src}: the closed copy's log isn't the source's: {why}")
        end = _event(rest)
        if end is None or end.get("kind") != "end":
            raise Failed(f"{src}: the closed copy's last line is no end event")
        end_hash = (end.get("data") or {}).get("hash")
        checked = None
        if check_replay:
            try:
                sim = replay(read_jsonl(log))
            except Exception as e:  # ReplayDivergence, or an engine fault on the way: either way it doesn't check out
                raise Failed(f"{src}: replay of the closed copy failed ({type(e).__name__}: {e})")
            got = sim.state_hash()
            checked = {"events": len(sim.events), "hash": got, "match": got == end_hash}
            if not checked["match"]:
                raise Failed(f"{src}: replay of the closed copy ends at hash {got}, its end says {end_hash}")
        os.replace(staging, real)  # new, or an empty directory: a rename onto it replaces it
        done = True
    finally:
        if run is not None and not run.log.closed:
            run.log.close()
        if not done:
            shutil.rmtree(staging, ignore_errors=True)
    return {"ok": True, "src": os.path.abspath(src), "dst": real, "engine": s["engine"], "model": s["model"],
            "source_lines": len(s["lines"]), "source_last_tick": s["last_tick"], "torn_bytes": len(s["torn"]),
            "resumed_at_tick": resumed_at, "rerun_ticks": max(0, s["last_tick"] + 1 - resumed_at),
            "end_tick": end["tick"], "end_hash": end_hash, "copy_lines": len(s["lines"]) + 1,
            "prefix_byte_identical": True, "replay": checked}


def summary_text(r: dict) -> str:
    rep = r["replay"]
    return "\n".join([
        f"closed a copy of {r['src']} at {r['dst']}",
        f"  source: {r['source_lines']:,} lines, last tick {r['source_last_tick']} (engine {r['engine']})"
        + (f", {r['torn_bytes']} bytes of a line cut off mid-write dropped" if r["torn_bytes"] else ""),
        f"  resumed at tick {r['resumed_at_tick']}, {r['rerun_ticks']} tick(s) run again",
        f"  end: tick {r['end_tick']}, hash {r['end_hash']}",
        f"  log: the source's {r['source_lines']:,} lines byte for byte, then the end",
        "  replay: " + ("not run (--replay checks it)" if rep is None else
                        f"{'match' if rep['match'] else 'MISMATCH'} ({rep['events']:,} events)"),
    ])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="close_live_copy.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("src", help="the open run directory (asiimov.live's --out, or a per-visitor world); only read")
    ap.add_argument("dst", help="where the closed copy goes: a new path, or an empty directory")
    ap.add_argument("--json", action="store_true", help="print one JSON object")
    ap.add_argument("--replay", action="store_true", help="also re-run the closed copy with asiimov.replay")
    args = ap.parse_args(argv)
    try:
        r = close_copy(args.src, args.dst, args.replay)
    except (Refused, Failed) as e:
        code = 2 if isinstance(e, Refused) else 1
        print(f"close_live_copy: {e}", file=sys.stderr)
        if args.json:
            print(json.dumps({"ok": False, "error": str(e), "refused": code == 2}, indent=1))
        return code
    print(json.dumps(r, indent=1) if args.json else summary_text(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
