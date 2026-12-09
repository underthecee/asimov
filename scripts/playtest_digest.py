"""After a playtest: what the player did and met, how long the world took to answer, and where it couldn't.

    python3 scripts/playtest_digest.py RUN_DIR [--out FILE.md] [--json] [--agent ID] [--pack OUT.json.gz]

RUN_DIR is a live run's directory (asiimov.live, or the one scripts/web_play.py --launch made). The digest reads
events.jsonl (or events.jsonl.gz) and, when present, runner.jsonl, run.json and narration.jsonl, all read-only:
nothing is ever written inside RUN_DIR, and an --out or --pack that resolves inside it is refused (exit 2). A
torn last line (a world still running, or a kill) is skipped.

Sections: the session overview (each possess to its release, with the wall time from the runner's inhabit to
leave), timing (act received->applied, tick wall time, the click on a line said to its reply), the moments of
each session in order, the could-nots (refused acts in the world, intents the runner refused, engine errors,
and the narrator's dropped and fallback lines, which are narration, not world), and the commands that turn the
run into a playback pack and play it. --pack runs that first command too; if it fails, the digest is still
written and the exit code is 3.

Standard library only, and nothing from `asiimov`: the digest reads any run without loading an engine.
"""
import argparse
import json
import os
import subprocess
import sys
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS = {72: "noon", 108: "dusk"}  # asiimov.contracts.SLOTS: the ticks of a day a promise may fall due at
TICKS_PER_DAY = 144                # asiimov.sim.TICKS_PER_DAY, when genesis doesn't say
FIRST_DAY = 1                      # asiimov.claims.FIRST_DAY: days count from 1
PRIVATE = ("why", "paid", "cost", "mend", "short", "back")  # a breach's (and a mend's) reckoning: never in a digest


# ------------------------------------------------------------------ reading
def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        data = f.read()
    if not path.endswith(".gz"):
        return data
    # zlib, not gzip.open: a gzip cut off mid-stream (copied while written) keeps what it holds
    z, out = zlib.decompressobj(16 + zlib.MAX_WBITS), bytearray()
    while data:
        try:
            out += z.decompress(data)
        except zlib.error:
            break
        data = z.unused_data  # a further member, as gzip -c a >> b makes
        if data:
            z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    return bytes(out)


def read_jsonl(path: str) -> list[dict]:
    """The records of a .jsonl(.gz) file; a torn last line is skipped, a broken line before it is an error."""
    lines = _read_bytes(path).split(b"\n")
    out = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            if any(l.strip() for l in lines[i + 1:]):
                raise ValueError(f"{path}: line {i + 1} is not JSON")
    return out


def load_run(run_dir: str) -> dict:
    ev = os.path.join(run_dir, "events.jsonl")
    if not os.path.exists(ev) and os.path.exists(ev + ".gz"):
        ev += ".gz"
    if not os.path.exists(ev):
        raise FileNotFoundError(f"{run_dir}: no events.jsonl or events.jsonl.gz")
    opt = lambda name: read_jsonl(os.path.join(run_dir, name)) if os.path.exists(os.path.join(run_dir, name)) else []
    cfg = {}
    if os.path.exists(os.path.join(run_dir, "run.json")):
        with open(os.path.join(run_dir, "run.json"), "rb") as f:
            cfg = json.loads(f.read())
    return {"events": read_jsonl(ev), "runner": opt("runner.jsonl"), "narration": opt("narration.jsonl"), "run": cfg}


# ------------------------------------------------------------------ words
def clock(tick: int, tpd: int) -> str:
    m = tick % tpd * (24 * 60 // tpd)
    return f"Day {tick // tpd + FIRST_DAY} {m // 60:02d}:{m % 60:02d}"


def due_words(due: int, tpd: int) -> str:
    return f"by {SLOTS.get(due % tpd, 'bedtime')} on Day {due // tpd + FIRST_DAY}"


def side_words(side) -> str:
    if not isinstance(side, dict):
        return "nothing"
    parts = [f"{side[k]} {k}" for k in ("food", "coin") if side.get(k)]
    parts += [f"thing #{t}" for t in side.get("things", ())]
    return ", ".join(parts) or "nothing"


def pct(xs: list, p: float):
    """s16b.py's percentile: the value at int(n * p), clamped."""
    return round(xs[min(len(xs) - 1, int(len(xs) * p))], 2) if xs else None


def stats(xs: list) -> dict:
    xs = sorted(xs)
    return {"p50": pct(xs, .5), "p95": pct(xs, .95), "n": len(xs)}


def wall_words(s) -> str:
    if s is None:
        return "?"
    s = int(round(s))
    return f"{s // 3600}h {s % 3600 // 60:02d}m {s % 60:02d}s" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


class Digest:
    def __init__(self, run: dict, run_dir: str, agent: int | None = None, pack: str | None = None):
        self.run_dir, self.agent_filter, self.pack = run_dir, agent, pack
        self.events, self.side, self.narr, self.cfg = run["events"], run["runner"], run["narration"], run["run"]
        g = self.events[0] if self.events and self.events[0].get("kind") == "genesis" else {"data": {}}
        self.g = g["data"]
        self.tpd = self.g.get("ticks_per_day") or TICKS_PER_DAY
        pop = self.g.get("population") or {}
        self.agents = {a["id"]: a for a in pop.get("agents", [])}
        self.families = {f["id"]: f for f in pop.get("families", [])}
        self.stakes = sorted(self.g.get("stakes") or pop.get("stakes") or {})
        self.by_id = {e["id"]: e for e in self.events}

    def name(self, aid) -> str:
        a = self.agents.get(aid)
        return f"{a['name']} (#{aid})" if a else f"#{aid}"

    def who(self, aid, body) -> str:
        return "you" if aid == body else self.name(aid)

    def clock(self, tick) -> str:
        return clock(tick, self.tpd)

    # -------------------------------------------------------------- sessions
    def sessions(self) -> list[dict]:
        out, cur = [], None
        # the end of the log: its last event, or the last tick the runner stepped (a quiet tick logs nothing)
        last = max([e["tick"] for e in self.events] + [r["tick"] for r in self.side if r.get("kind") == "step"], default=0)
        for e in self.events:
            if e["kind"] == "possess":
                if cur is not None:
                    cur["end_tick"] = e["tick"]
                    out.append(cur)
                aid = e["data"].get("agent", e.get("actor"))
                a = self.agents.get(aid, {})
                cur = {"agent": aid, "name": a.get("name"), "role": a.get("role"), "start_tick": e["tick"],
                       "end_tick": None, "released": False, "wall_s": None}
            elif e["kind"] == "release" and cur is not None:
                cur.update(end_tick=e["tick"], released=True)
                out.append(cur)
                cur = None
        if cur is not None:
            cur["end_tick"] = last
            out.append(cur)
        for s in out:
            s["start_clock"], s["end_clock"] = self.clock(s["start_tick"]), self.clock(s["end_tick"])
        self._walls(out)
        return out

    def _walls(self, sessions: list[dict]):
        """Each session's wall time, from the runner's inhabit for its body to the next leave. An inhabit is
        tied to the session its possess opened (the runner's `received` for it names the tick); a claimed body
        (reopened while held) is tied to the session already open for it."""
        side = self.side
        for i, r in enumerate(side):
            if r.get("kind") != "inhabit":
                continue
            aid, tick = r.get("agent"), None
            for q in side[i + 1:]:
                act = q.get("act") or {}
                if q.get("kind") == "received" and act.get("kind") == "possess" and act.get("agent") == aid:
                    tick = q.get("tick")
                    break
                if q.get("kind") in ("inhabit", "leave"):
                    break
            leave = next((q for q in side[i + 1:] if q.get("kind") == "leave" and q.get("agent") == aid), None)
            cands = [s for s in sessions if s["agent"] == aid and s["wall_s"] is None
                     and (tick is None or s["start_tick"] == tick)]
            if cands and leave is not None:
                cands[0]["wall_s"] = round(leave["wall"] - r["wall"], 3)

    # -------------------------------------------------------------- timing
    def timing(self, sessions: list[dict]) -> dict:
        side = self.side
        got = {}
        for r in side:
            if r.get("kind") == "received" and r["id"] not in got and not str(r["id"]).startswith("~"):
                got[r["id"]] = r
        done = {}
        for r in side:
            if r.get("kind") == "applied" and r["id"] in got and r["id"] not in done:
                done[r["id"]] = r["wall"] - got[r["id"]]["wall"]
        steps = [r for r in side if r.get("kind") == "step"]
        tick_wall = stats([r["wall_s"] for r in steps if "wall_s" in r])
        tick_wall["max_lat_s"] = round(max((r.get("lat_max_s", 0) for r in steps), default=0), 2) if steps else None
        step_wall = {}
        for r in steps:
            step_wall.setdefault(r["tick"], r["wall"])
        sent = {}
        for r in side:
            if r.get("kind") == "sent":
                sent.setdefault(r.get("reply"), r["wall"])
        replies = [e for e in self.events if e["kind"] == "reply"]
        clicks = []
        for r in got.values():
            act = r.get("act") or {}
            t = act.get("target")
            if act.get("action") != "say" or not isinstance(t, int) or isinstance(t, bool):
                continue
            body = self._body_at(sessions, r["tick"])
            if body is None:
                continue
            e = next((e for e in replies if e.get("actor") == t and e["data"].get("with") == body
                      and e["tick"] >= r["tick"]), None)
            if e is None:
                continue
            wall = sent.get(e["id"], step_wall.get(e["tick"]))
            if wall is not None:
                clicks.append(wall - r["wall"])
        return {"act_latency_s": stats(list(done.values())), "tick_wall_s": tick_wall,
                "click_to_reply_s": stats(clicks)}

    @staticmethod
    def _body_at(sessions, tick):
        for s in sessions:
            if s["start_tick"] <= tick <= s["end_tick"]:
                return s["agent"]
        return None

    # -------------------------------------------------------------- moments
    def moments(self, s: dict) -> list[dict]:
        body, out = s["agent"], []
        for e in self.events:
            if not s["start_tick"] <= e["tick"] <= s["end_tick"]:
                continue
            text = self._moment(e, body)
            if text is None:
                continue
            walk = e["kind"] == "act" and e["data"].get("action") == "walk"
            if walk and out and out[-1].get("walk"):
                out[-1]["walk"] += 1
                n = out[-1]["walk"]
                out[-1]["text"] = f"walked {n} step" + ("s" if n != 1 else "")
                continue
            out.append({"tick": e["tick"], "clock": self.clock(e["tick"]), "event": e["id"], "kind": e["kind"],
                        "text": "walked 1 step" if walk else text, **({"walk": 1} if walk else {})})
        for m in out:
            m.pop("walk", None)
        return out

    def _moment(self, e: dict, body: int) -> str | None:
        k, d, actor = e["kind"], e.get("data") or {}, e.get("actor")
        n = lambda aid: self.who(aid, body)
        if k == "possess" and d.get("agent", actor) == body:
            return f"took over {self.name(body)}"
        if k == "release" and d.get("agent", actor) == body:
            return f"let go of {self.name(body)}"
        if k == "act" and actor == body:
            a = d.get("action", "?")
            if a == "walk":
                return "walked"
            bits = [f"you chose {a.replace('_', ' ')}"]
            if d.get("target") is not None:
                bits.append(f"→ {n(d['target'])}")
            if d.get("place"):
                bits.append(f"to {d['place']}")
            if d.get("thing") is not None:
                bits.append(f"(thing #{d['thing']})")
            if "give" in d or "want" in d:
                bits.append(f"(give {side_words(d.get('give'))}, want {side_words(d.get('want'))})")
            if d.get("text"):
                bits.append(json.dumps(d["text"], ensure_ascii=False))
            return " ".join(bits)
        if k == "said" and actor == body:
            return f"you said to {n(d.get('with'))}: {json.dumps(d.get('text', ''), ensure_ascii=False)}"
        if k in ("reply", "voiced") and d.get("with" if k == "reply" else "to") == body:
            verb = "replied" if k == "reply" else "said"
            out = f"{n(actor)} {verb}: {json.dumps(d.get('says', ''), ensure_ascii=False)}"
            if k == "reply" and d.get("gives"):
                out += f" (gives {side_words(d['gives'])})"
            return out + (" (out of earshot)" if d.get("apart") else "")
        if k == "ask" and body in (d.get("with"), d.get("to")):
            return f"{n(actor)} asked you to {str(d.get('action', '?')).replace('_', ' ')}"
        if k == "offered" and body in (actor, d.get("with")):
            return f"{n(actor)} offered {n(d.get('with'))}: gives {side_words(d.get('gives'))}, " \
                   f"gets {side_words(d.get('gets'))}"
        if k == "deal" and body in (actor, d.get("from"), d.get("to")):
            how = "ok" if d.get("ok") else f"refused ({d.get('why', '?')})"
            return f"deal {n(d.get('from', actor))} → {n(d.get('to'))}: gives {side_words(d.get('gives'))}, " \
                   f"gets {side_words(d.get('gets'))}: {how}"
        if k == "contract" and body in (d.get("parties") or ()):
            clauses = "; ".join(self._clause(c) for c in d.get("clauses", ()))
            return f"promise #{e['id']} between {' and '.join(self.name(p) for p in d['parties'])}: {clauses}"
        if k in ("kept", "breach", "missed", "mended") and body in (actor, d.get("by"), d.get("to")):
            d = {x: v for x, v in d.items() if x not in PRIVATE}
            by, to, c = n(d.get("by", actor)), n(d.get("to")), f"promise #{d.get('contract')}"
            if k == "kept":
                return f"{by} kept {c}: handed {side_words(d.get('gives'))} to {to}"
            if k == "breach":
                return f"{by} broke {c}: owed {to} {side_words(d.get('owed'))}"
            if k == "missed":
                when = f", next try {due_words(d['due'], self.tpd)}" if d.get("due") is not None else ""
                return f"{by} couldn't find {to} to keep {c}{when}"
            return f"{by} made good on {c}: handed {side_words(d.get('gives'))} to {to}"
        if k == "fire":
            f = self.families.get(d.get("family"))
            return f"fire at the {f['surname']} home (family {d.get('family')})" if f else f"fire (family {d.get('family')})"
        if k == "meet" and body in (actor, d.get("with")):
            return f"{n(actor)} met {n(d.get('with'))}" + (f" at {d['place']}" if d.get("place") else "")
        return None

    def _clause(self, c: dict) -> str:
        by, to = self.name(c.get("by")), self.name(c.get("to"))
        what = "comes to" if c.get("kind") == "come" else f"hands {side_words(c.get('what'))} to"
        when = due_words(c["due"], self.tpd) if c.get("due") is not None else "now"
        return f"{by} {what} {to} {when}" + (" (done)" if c.get("state") == "done" else "")

    # -------------------------------------------------------------- could-nots
    def could_nots(self, sessions: list[dict]) -> dict:
        receipts = []
        for s in sessions:
            for e in self.events:
                d = e.get("data") or {}
                if e["kind"] == "receipt" and e.get("actor") == s["agent"] and d.get("ok") is False \
                        and s["start_tick"] <= e["tick"] <= s["end_tick"]:
                    receipts.append({"agent": s["agent"], "tick": e["tick"], "clock": self.clock(e["tick"]),
                                     "action": d.get("action"), "why": d.get("why"), "event": e["id"],
                                     **({"to": d["to"]} if d.get("to") is not None else {})})
        rejected = [{"reason": r.get("reason"), "client": r.get("client"), "id": r.get("id")}
                    for r in self.side if r.get("kind") == "rejected"]
        errors = [{"tick": r.get("tick"), "error": r.get("error")} for r in self.side if r.get("kind") == "engine_error"]
        narr = [r for r in self.narr if self.agent_filter is None or r.get("player") == self.agent_filter]
        return {"receipts": receipts, "rejected": rejected, "engine_errors": errors,
                "narration": {"label": "narration (not world)", "records": len(narr),
                              "dropped": sum(1 for r in narr if r.get("dropped") is True),
                              "fallback": sum(1 for r in narr if r.get("fallback") is True)}}

    # -------------------------------------------------------------- the whole
    def commands(self) -> list[str]:
        out = self.pack or f"{os.path.basename(os.path.normpath(self.run_dir)) or 'run'}-playback.json.gz"
        return [f"python3 client/godot/tools/make_playback.py {self.run_dir} {out}",
                f"godot --path client/godot -- --log {out}",
                f"cp {out} client/godot/bundled/playback.json.gz && godot --headless --path client/godot --export-release Web"]

    def build(self) -> dict:
        sessions = self.sessions()
        timing = self.timing(sessions)
        if self.agent_filter is not None:
            sessions = [s for s in sessions if s["agent"] == self.agent_filter]
        for s in sessions:
            s["moments"] = self.moments(s)
        return {"run_dir": self.run_dir,
                "overview": {"engine": self.g.get("engine"), "seed": self.g.get("seed"), "agents": len(self.agents),
                             "stakes": self.stakes, "mind": self.cfg.get("mind"), "model": self.cfg.get("model"),
                             "agent_filter": self.agent_filter},
                "sessions": sessions, "timing": timing, "could_nots": self.could_nots(sessions),
                "commands": self.commands()}


def _stat_line(label: str, s: dict) -> str:
    if not s or not s.get("n"):
        return f"- {label}: no data"
    return f"- {label}: p50 {s['p50']:.2f} s, p95 {s['p95']:.2f} s (n={s['n']})"


def markdown(d: dict) -> str:
    o, L = d["overview"], []
    L += [f"# Playtest digest: {d['run_dir']}", "", "## Session overview", ""]
    L.append(f"- Engine {o['engine']}, seed {o['seed']}, {o['agents']} villagers")
    L.append(f"- Stakes: {', '.join(o['stakes']) or 'none'}")
    L.append(f"- Mind: {o['mind'] or 'unknown'}" + (f" (model {o['model']})" if o["model"] else ""))
    if o["agent_filter"] is not None:
        L.append(f"- Only villager #{o['agent_filter']}")
    L.append(f"- Sessions: {len(d['sessions'])}")
    if d["sessions"]:
        L += ["", "| # | Villager | Role | From | To | Ticks | Wall |", "|---|---|---|---|---|---|---|"]
        for i, s in enumerate(d["sessions"], 1):
            to = s["end_clock"] + ("" if s["released"] else " (still held)")
            L.append(f"| {i} | {s['name']} (#{s['agent']}) | {s['role']} | {s['start_clock']} | {to} | "
                     f"{s['start_tick']}–{s['end_tick']} | {wall_words(s['wall_s'])} |")
    t = d["timing"]
    L += ["", "## Timing", ""]
    L.append(_stat_line("Act received → applied", t["act_latency_s"]))
    tw = t["tick_wall_s"]
    L.append(_stat_line("Tick wall", tw) + (f", slowest mind call {tw['max_lat_s']:.2f} s"
                                            if tw.get("n") and tw.get("max_lat_s") is not None else ""))
    L.append(_stat_line("Click → reply", t["click_to_reply_s"]))
    L += ["", "## Moments"]
    for i, s in enumerate(d["sessions"], 1):
        L += ["", f"### Session {i}: {s['name']} (#{s['agent']}), {s['start_clock']} – {s['end_clock']}", ""]
        L += [f"- {m['clock']} {m['text']}" for m in s["moments"]] or ["- nothing happened"]
    c = d["could_nots"]
    L += ["", "## Could-nots", "", "### Refused in the world", ""]
    names = {s["agent"]: f"{s['name']} (#{s['agent']})" for s in d["sessions"]}
    L += [f"- {r['clock']} {names.get(r['agent'], '#' + str(r['agent']))} {r['action']}: {r['why']}"
          + (f" (to #{r['to']})" if "to" in r else "") for r in c["receipts"]] or ["- none"]
    L += ["", "### Refused by the runner", ""]
    L += [f"- {r['reason']} (client {r['client']}, intent {r['id']})" for r in c["rejected"]] or ["- none"]
    L += ["", "### Engine errors", ""]
    L += [f"- tick {r['tick']}: {r['error']}" for r in c["engine_errors"]] or ["- none"]
    nr = c["narration"]
    L += ["", f"### {nr['label']}", "",
          f"- {nr['dropped']} dropped, {nr['fallback']} fallback, of {nr['records']} narrated exchanges"]
    L += ["", "## Replay & clip", "", "```"]
    L += [d["commands"][0], "# desktop", d["commands"][1], "# web export", d["commands"][2], "```", ""]
    return "\n".join(L)


def _inside(path: str, root: str) -> bool:
    p, r = os.path.realpath(path), os.path.realpath(root)
    if p == r or p.startswith(r.rstrip(os.sep) + os.sep):
        return True
    if not os.path.exists(r):
        return False
    # Identity check via os.path.samefile handles case-insensitive filesystems (macOS/Windows) where realpath
    # preserves the caller's letter case instead of the on-disk case.
    cur = p
    while True:
        if os.path.exists(cur):
            try:
                if os.path.samefile(cur, r):
                    return True
            except OSError:
                pass
        parent = os.path.dirname(cur)
        if parent == cur:
            return False
        cur = parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("--out", help="write the digest here (default: stdout)")
    ap.add_argument("--json", action="store_true", help="JSON instead of Markdown")
    ap.add_argument("--agent", type=int, help="only this villager's sessions")
    ap.add_argument("--pack", help="also build the playback pack here (make_playback.py)")
    args = ap.parse_args(argv)
    for flag, path in (("--out", args.out), ("--pack", args.pack)):
        if path is not None and _inside(path, args.run_dir):
            print(f"playtest_digest: {flag} {path} is inside the run directory {args.run_dir}; "
                  "nothing is written there", file=sys.stderr)
            return 2
    try:
        run = load_run(args.run_dir)
    except (OSError, ValueError) as e:
        print(f"playtest_digest: {e}", file=sys.stderr)
        return 1
    code = 0
    if args.pack:
        os.makedirs(os.path.dirname(os.path.abspath(args.pack)), exist_ok=True)
        r = subprocess.run([sys.executable, os.path.join(REPO_ROOT, "client", "godot", "tools", "make_playback.py"),
                            os.path.abspath(args.run_dir), os.path.abspath(args.pack)], cwd=REPO_ROOT)
        if r.returncode != 0:
            print(f"playtest_digest: make_playback.py exited {r.returncode}; the digest is written anyway",
                  file=sys.stderr)
            code = 3
    d = Digest(run, args.run_dir, args.agent, args.pack).build()
    text = json.dumps(d, indent=1, ensure_ascii=False) + "\n" if args.json else markdown(d)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
