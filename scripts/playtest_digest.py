"""After a playtest: what the player did and met, how long the world took to answer, and where it couldn't.

    python3 scripts/playtest_digest.py RUN_DIR [--out FILE.md] [--json] [--agent ID] [--pack OUT.json.gz]

RUN_DIR is a live run's directory (asiimov.live, or the one scripts/web_play.py --launch made). The digest reads
events.jsonl (or events.jsonl.gz) and, when present, runner.jsonl, run.json and narration.jsonl, all read-only:
nothing is ever written inside RUN_DIR, and an --out or --pack that resolves inside it is refused (exit 2). A
torn last line (a world still running, or a kill) is skipped.

Sections: the session overview (each possess to its release, with the wall time from the runner's inhabit to
leave), timing (act received->applied, tick wall time, the click on a line said to its reply), the moments of
each session in order, the could-nots (refused acts in the world, intents the runner refused, engine errors,
and the narrator's dropped and fallback lines, which are narration, not world), honesty, civic and rest (below),
and the commands that turn the run into a playback pack and play it. --pack runs that first command too; if it
fails, the digest is still written and the exit code is 3.

A session's events run from its possess to its release by event id (`start_event`, `end_event`; none while the body
is still held when the log stops), so where a release and the next possess share a tick (a "Continue as", a server
reopen) each falls in its own session and no event is in two. What the sidecar names by tick alone (a rest, an intent
the log never applied) goes to the session whose ticks hold it, the later one at a tick two share: that tick runs
under the next hold. A moment names its act's object: the work source (its kind, id and tile, from the `sources`
event), the stall's good, a sale's or a gift's amount, and a family's home as whose it is ("your home", "the Arden
home"), never a raw place id.

Honesty, civic and rest read the sessions' ticks only, and each part is left out, of the JSON too, when the run has
none of it, so an older log's digest is as it was. Honesty: the player's lines that held nothing (`unheld`, by why,
with the line said), the replies to them the engine guarded (`guard`), and the say-backs that closed with no promise
(`sayback_closed`, by why). Civic (Engine 157): the watch paid from the chest (`produce` from "chest"), work done for
another villager (`produce` with `for`), the granary's buys and meals (`store_in`, `store_out`), gifts to the chest
(`chest_gift`), the chest's spending (`chest_spent`) and the market's commission (a payee whose share is 0 was paid
nothing). Rest (Wave F): the runner's night fast-forwards (runner.jsonl `rest`, on=1 to on=0; an on=1 repeated while
resting is the same rest), which set the pace only and are never world. A wall time that is no finite number, or a
span that runs backwards, reads as unknown ("?"), never as a negative or a crash.

Standard library only, and nothing from `asiimov`: the digest reads any run without loading an engine. A promise's
reckoning (PRIVATE, on its breach and its mend) is never read into a digest; every other `why` (a missed delivery's,
a line's that held nothing, a say-back's close, a granary meal's) is the world's own word, and is.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS = {72: "noon", 108: "dusk"}  # asiimov.contracts.SLOTS: the ticks of a day a promise may fall due at
TICKS_PER_DAY = 144                # asiimov.sim.TICKS_PER_DAY, when genesis doesn't say
FIRST_DAY = 1                      # asiimov.claims.FIRST_DAY: days count from 1
PRIVATE = ("why", "paid", "cost", "mend", "short", "back")  # a breach's (and a mend's) reckoning: never in a digest
RECKONED = ("kept", "breach", "mended")  # the events PRIVATE is dropped from (kept carries none of it today)
CHEST_GIFT = (1, "coin")  # asiimov.sim_player._do_give_chest (Engine 157): a gift naming no count or what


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


def shelf_words(side: dict) -> str:
    """The village shelf's goods (Engine 158, F-C) in words: "3 wood, 1 remedy"."""
    parts = [f"{num(side.get(g))} {g if g != 'remedy' or num(side.get(g)) == 1 else 'remedies'}"
             for g in ("wood", "remedy") if num(side.get(g))]
    return ", ".join(parts) or "nothing"


def pct(xs: list, p: float):
    """s16b.py's percentile: the value at int(n * p), clamped."""
    return round(xs[min(len(xs) - 1, int(len(xs) * p))], 2) if xs else None


def stats(xs: list) -> dict:
    xs = sorted(xs)
    return {"p50": pct(xs, .5), "p95": pct(xs, .95), "n": len(xs)}


def finite(x) -> bool:
    """A real number to do sums with: not a bool, NaN or an infinity (JSON's NaN and Infinity parse), nor an int
    too large for a float."""
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def span(w0, w1):
    """The wall seconds from `w0` to `w1`, or None where either is not a finite number or the end comes first (the
    wall clock stepped back): never a negative or non-finite duration."""
    d = w1 - w0 if finite(w0) and finite(w1) else None
    return round(d, 3) if finite(d) and d >= 0 else None


def wall_words(s) -> str:
    if not finite(s) or s < 0:
        return "?"
    s = int(round(s))
    return f"{s // 3600}h {s % 3600 // 60:02d}m {s % 60:02d}s" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def public(e: dict) -> dict:
    """Event `e`'s data as the digest may read it: a promise's reckoning (PRIVATE) is dropped from its kept, breach
    and mended events, and nothing else is."""
    d = e.get("data") or {}
    return {k: v for k, v in d.items() if k not in PRIVATE} if e.get("kind") in RECKONED else d


def is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def num(x) -> int:
    """An amount the log names, or 0 where it names none (or something that isn't one)."""
    return x if is_int(x) else 0


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def tally(xs) -> dict:
    """How many of each, by name ("?" for none), in name order."""
    out = {}
    for x in xs:
        k = "?" if x is None else str(x)
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def tally_words(t: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in t.items())


def payees(d: dict) -> list[tuple[int, int]]:
    """Who a commission paid, and how much: its `to` ([[id, share], ...], Engine 157 K3), or a `payees` list of the
    same pairs or of bare ids (a share of 0)."""
    out, lists = [], [d.get(k) for k in ("to", "payees") if isinstance(d.get(k), list)]
    for p in next((xs for xs in lists if xs), ()):
        aid, share = (p[0], p[1] if len(p) > 1 else 0) if isinstance(p, (list, tuple)) and p else (p, 0)
        if is_int(aid):
            out.append((aid, num(share)))
    return out


def paid(d: dict) -> list[tuple[int, int]]:
    """The payees a commission paid coin: one whose share is 0 or less (the even split's remainder can leave a trader
    on duty 0, and a bare id names no share) was paid nothing, so is no paid trader and no "paid 0 coin" moment."""
    return [(aid, share) for aid, share in payees(d) if share > 0]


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
        # a family's home by its place id: its `home`, or (a log older than that key) asiimov.params' home_<family id>
        self.homes = {}
        for f in self.families.values():
            home = f.get("home", f"home_{f.get('id')}" if is_int(f.get("id")) else None)
            if isinstance(home, str):
                self.homes.setdefault(home, f)
        self.surnames = tally(f.get("surname") for f in self.families.values())
        # make-work-real: the world's work sources by id, as the `sources` event after genesis lists them
        self.sources = {}
        for e in self.events:
            if e.get("kind") == "sources":
                for r in (e.get("data") or {}).get("sources") or ():
                    if isinstance(r, dict) and is_int(r.get("id")):
                        self.sources.setdefault(r["id"], r)

    def name(self, aid) -> str:
        a = self.agents.get(aid) if is_int(aid) else None  # (an id of another shape, in an odd log, names nobody)
        return f"{a['name']} (#{aid})" if a else f"#{aid}"

    def who(self, aid, body) -> str:
        return "you" if aid == body else self.name(aid)

    def clock(self, tick) -> str:
        return clock(tick, self.tpd)

    def place(self, place, body=None) -> str:
        """A place as the digest says it: a family's home by whose it is ("your home", the body's own family's; "the
        Arden home", another's, with its id where two families share the surname), any other by its own name."""
        f = self.homes.get(place) if isinstance(place, str) else None
        if f is None:
            return str(place)
        mine = (self.agents.get(body) or {}).get("family") if is_int(body) else None
        if is_int(mine) and mine == f.get("id"):
            return "your home"
        surname = f.get("surname")
        if not isinstance(surname, str) or not surname:
            return place
        return f"the {surname} home" + (f" ({place})" if self.surnames.get(surname, 0) > 1 else "")

    def source(self, sid) -> str:
        """A work source as the digest says it: its kind, id and tile from the `sources` event ("tree #3 at (-6,
        -42)"), or its id alone where the log lists no such source."""
        r = self.sources.get(sid) if is_int(sid) else None
        if r is None:
            return f"source #{sid}"
        at = r.get("at")
        tile = f" at ({at[0]}, {at[1]})" if isinstance(at, list) and len(at) == 2 and all(map(is_int, at)) else ""
        kind = r.get("kind")
        return f"{kind if isinstance(kind, str) and kind else 'source'} #{sid}{tile}"

    @staticmethod
    def amount(action, d: dict) -> str | None:
        """What a sale of food or a gift to the village names (Engine 157's `count`, and the gift's `what`), with the
        engine's own reading where it names none: a gift is CHEST_GIFT, a sale sells the body's surplus."""
        count, what = d.get("count"), d.get("what")
        if action == "give_chest":
            return f"{count if is_int(count) else CHEST_GIFT[0]} {what if isinstance(what, str) else CHEST_GIFT[1]}"
        if action == "sell_food":
            return f"{count} food" if is_int(count) else "the surplus"
        if count is not None or what is not None:
            return " ".join(str(x) for x in (count, what) if x is not None)
        return None

    # -------------------------------------------------------------- sessions
    def sessions(self) -> list[dict]:
        """Each hold of a body: its possess to its release, in ticks (what the overview shows, and what a sidecar
        record is placed by) and in event ids (`start_event`, `end_event`: what its events are). A possess while one
        is held (no release before it, in an odd log) ends that one at the event before it; one still held when the
        log stops runs to its end, and has no `end_event`."""
        out, cur = [], None
        # the end of the log: its last event, or the last tick the runner stepped (a quiet tick logs nothing)
        last = max([e["tick"] for e in self.events] + [r["tick"] for r in self.side if r.get("kind") == "step"], default=0)
        for e in self.events:
            if e["kind"] == "possess":
                if cur is not None:
                    cur.update(end_tick=e["tick"], end_event=e["id"] - 1 if is_int(e["id"]) else None)
                    out.append(cur)
                aid = e["data"].get("agent", e.get("actor"))
                a = self.agents.get(aid, {})
                cur = {"agent": aid, "name": a.get("name"), "role": a.get("role"), "start_tick": e["tick"],
                       "end_tick": None, "start_event": e["id"] if is_int(e.get("id")) else None, "end_event": None,
                       "released": False, "wall_s": None}
            elif e["kind"] == "release" and cur is not None:
                cur.update(end_tick=e["tick"], end_event=e["id"] if is_int(e.get("id")) else None, released=True)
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
        (reopened while held) is tied to the session already open for it. A session once timed is taken, even where
        its time is unknown (the clock stepped back): a later inhabit never times it again from a part of it."""
        side, timed = self.side, set()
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
            cands = [j for j, s in enumerate(sessions) if j not in timed and s["agent"] == aid
                     and (tick is None or s["start_tick"] == tick)]
            if cands and leave is not None:
                timed.add(cands[0])
                sessions[cands[0]]["wall_s"] = span(r.get("wall"), leave.get("wall"))

    @staticmethod
    def _holds(s: dict, e: dict) -> bool:
        """Whether event `e` is in session `s`: from its possess to its release by event id, so a release and the next
        possess in one tick each fall in their own session, and no event falls in two."""
        i = e.get("id")
        return is_int(i) and is_int(s.get("start_event")) and s["start_event"] <= i and (
            s.get("end_event") is None or (is_int(s["end_event"]) and i <= s["end_event"]))

    @staticmethod
    def _at_tick(sessions: list[dict], tick, agent=None) -> dict | None:
        """The session whose ticks hold `tick` (and whose body is `agent`, when one is named), for what the sidecar
        names by tick alone: at a tick two sessions share (a release, then the next possess), the later. A tick's
        player acts apply first, so that tick runs under the next hold."""
        found = None
        for s in sessions:
            if is_int(tick) and s["start_tick"] <= tick <= s["end_tick"] and agent in (None, s["agent"]):
                found = s
        return found

    # -------------------------------------------------------------- timing
    def timing(self, sessions: list[dict]) -> dict:
        side = self.side
        got = {}
        for r in side:
            if r.get("kind") == "received" and r["id"] not in got and not str(r["id"]).startswith("~"):
                got[r["id"]] = r
        done, applied = {}, {}
        for r in side:
            if r.get("kind") == "applied" and r["id"] in got and r["id"] not in done:
                done[r["id"]] = r["wall"] - got[r["id"]]["wall"]
                applied[r["id"]] = r.get("event")  # the act's own event: whose line it was, exactly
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
            body = self._body_at(sessions, r["tick"], applied.get(r["id"]))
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

    def _body_at(self, sessions, tick, event=None):
        """The body that held `event` (an act's own event, as the runner's `applied` names it), or where the log holds
        no such event, the body whose session's ticks hold `tick` (_at_tick)."""
        e = self.by_id.get(event) if is_int(event) else None
        if e is not None:
            s = next((s for s in sessions if self._holds(s, e)), None)
        else:
            s = self._at_tick(sessions, tick)
        return s["agent"] if s is not None else None

    # -------------------------------------------------------------- moments
    def moments(self, s: dict) -> list[dict]:
        body, out = s["agent"], []
        for e in self.events:
            if not self._holds(s, e):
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
        k, d, actor = e["kind"], public(e), e.get("actor")
        n = lambda aid: self.who(aid, body)
        if k == "possess" and d.get("agent", actor) == body:
            return f"took over {self.name(body)}"
        if k == "release" and d.get("agent", actor) == body:
            return f"let go of {self.name(body)}"
        if k == "act" and actor == body:
            a = d.get("action", "?")
            if a == "walk":
                return "walked"
            bits = [f"you chose {str(a).replace('_', ' ')}"]
            if d.get("target") is not None:
                bits.append(f"→ {n(d['target'])}")
            if d.get("place"):
                bits.append(f"to {self.place(d['place'], body)}")
            if d.get("source") is not None:  # make-work-real: the source a work_at names
                bits.append(self.source(d["source"]))
            if d.get("good") is not None:  # the good a stall act names (or a maker's buy, beside its maker)
                bits.append(f"({d['good']})")
            if d.get("thing") is not None:
                bits.append(f"(thing #{d['thing']})")
            if d.get("for") is not None:  # Engine 157 P1-1: work_at for another villager
                bits.append(f"for {n(d['for'])}")
            if "give" in d or "want" in d:
                bits.append(f"(give {side_words(d.get('give'))}, want {side_words(d.get('want'))})")
            amount = self.amount(a, d)  # Engine 157: a sale of food's, or a gift to the village's
            if amount:
                bits.append(f"({amount})")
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
            if k == "reply" and d.get("guard"):  # Engine 156: a yes to a line that held nothing is never said
                out += " (the engine's words, in place of a yes)" if d["guard"] == "accept" else f" (guard {d['guard']})"
            return out + (" (out of earshot)" if d.get("apart") else "")
        if k == "ask" and body in (d.get("with"), d.get("to")):
            if d.get("action") == "sayback" and isinstance(d.get("question"), str):
                return f"{n(actor)} asked you to confirm: {json.dumps(d['question'], ensure_ascii=False)}"
            return f"{n(actor)} asked you to {str(d.get('action', '?')).replace('_', ' ')}"
        if k == "unheld" and actor == body:
            return f"your line to {n(d.get('to'))} held nothing ({d.get('why', '?')})"
        if k == "sayback_closed" and self._asked(e) == body:
            return f"{n(actor)}'s say-back closed with no promise ({d.get('why', '?')})"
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
            by, to, c = n(d.get("by", actor)), n(d.get("to")), f"promise #{d.get('contract')}"
            if k == "kept":
                return f"{by} kept {c}: handed {side_words(d.get('gives'))} to {to}"
            if k == "breach":
                return f"{by} broke {c}: owed {to} {side_words(d.get('owed'))}"
            if k == "missed":  # its why is the world's: it waited alone, the body was held, or the one owing was sick
                when = f", next try {due_words(d['due'], self.tpd)}" if is_int(d.get("due")) else ""
                why, keep = d.get("why"), "come for" if d.get("come") else "keep"
                if why == "alone":
                    return f"{by} waited with what {c} holds, and {to} didn't come: owed when the two next meet"
                if why == "held":
                    return f"{by} couldn't {keep} {c} while held{when}"
                if why == "sick":
                    return f"{by} was sick and couldn't {keep} {c}{when}"
                if why is not None:
                    return f"{by} couldn't {keep} {c} ({why}){when}"
                return f"{by} couldn't find {to} to keep {c}{when}"
            return f"{by} made good on {c}: handed {side_words(d.get('gives'))} to {to}"
        # Engine 157: the village chest and granary, as the body met them (Engine 158, F-C: the healers' stipend, and
        # the village shelf's wood and remedies)
        if k == "produce" and d.get("from") == "chest" and actor == body:
            if d.get("for") == "healer":
                return f"the village chest paid you {num(d.get('coin'))} coin, the healers' stipend"
            return f"the village chest paid you {num(d.get('coin'))} coin for the watch"
        if k == "produce" and is_int(d.get("for")) and body in (actor, d["for"]):
            return f"{n(actor)} worked for {n(d['for'])}: {side_words(d)}"
        if k == "chest_gift" and actor == body:
            if d.get("food"):
                return f"you gave {num(d['food'])} food to the village granary" + (
                    f" (it holds {d['store']})" if is_int(d.get("store")) else "")
            return f"you gave {num(d.get('coin'))} coin to the village chest" + (
                f" (it holds {d['chest']})" if is_int(d.get("chest")) else "")
        if k == "store_out" and actor == body:
            if num(d.get("wood")):
                return f"you took {num(d['wood'])} wood from the village shelf for the hearth"
            if num(d.get("remedy")):
                return f"you took {'a remedy' if num(d['remedy']) == 1 else shelf_words(d)} from the village shelf " \
                       f"({d.get('why', '?')})"
            if d.get("why") == "kin":
                return "you ate a meal from the village granary"
            return f"the village granary gave you {num(d.get('food'))} food ({d.get('why', '?')})"
        if k == "commission":
            share = sum(s for aid, s in paid(d) if aid == body)
            if share:
                meals = num(d.get("meals"))
                return f"you were paid {share} coin commission on {plural(meals, 'meal')} sold at the market"
        if k == "fire":
            f = self.families.get(d.get("family"))
            return f"fire at the {f['surname']} home (family {d.get('family')})" if f else f"fire (family {d.get('family')})"
        if k == "meet" and body in (actor, d.get("with")):
            at = f" at {self.place(d['place'], body)}" if d.get("place") else ""
            return f"{n(actor)} met {n(d.get('with'))}{at}"
        return None

    def _clause(self, c: dict) -> str:
        by, to = self.name(c.get("by")), self.name(c.get("to"))
        what = "comes to" if c.get("kind") == "come" else f"hands {side_words(c.get('what'))} to"
        when = due_words(c["due"], self.tpd) if c.get("due") is not None else "now"
        return f"{by} {what} {to} {when}" + (" (done)" if c.get("state") == "done" else "")

    def _ask_of(self, e: dict) -> dict | None:
        """The say-back ask a `sayback_closed` closes: the event it cites first (TwoWay._tw_finish), if an ask."""
        ps = e.get("parents") or ()
        q = self.by_id.get(ps[0]) if ps and is_int(ps[0]) else None
        return q if q is not None and q.get("kind") == "ask" else None

    def _asked(self, e: dict):
        """Who a `sayback_closed`'s ask was put to: the player's body (its close names nobody)."""
        q = self._ask_of(e)
        return (q.get("data") or {}).get("to") if q is not None else None

    # -------------------------------------------------------------- honesty, civic and rest
    def _in_sessions(self, sessions: list[dict]):
        """Each event in a session (_holds), once, with that session's body."""
        seen = set()
        for s in sessions:
            for e in self.events:
                if self._holds(s, e) and e["id"] not in seen:
                    seen.add(e["id"])
                    yield e, s["agent"]

    def honesty(self, sessions: list[dict]) -> dict | None:
        """The body's lines that held nothing, with the line said; the replies to it the engine guarded; and the
        say-backs put to it that closed with no promise. None when the sessions hold none of them."""
        lines, guards, closed = [], [], []
        for e, body in self._in_sessions(sessions):
            k, d, at = e["kind"], public(e), {"tick": e["tick"], "clock": self.clock(e["tick"]), "event": e["id"]}
            if k == "unheld" and e.get("actor") == body:
                said = self.by_id.get(d.get("line")) if is_int(d.get("line")) else None
                text = (said.get("data") or {}).get("text") if said is not None and said.get("kind") == "said" else None
                lines.append({**at, "agent": body, "to": d.get("to"), "why": d.get("why"), "line": d.get("line"),
                              **({"said": text} if isinstance(text, str) else {}),
                              "text": f"to {self.name(d.get('to'))}, {d.get('why', '?')}"
                                      + (f": {json.dumps(text, ensure_ascii=False)}" if isinstance(text, str) else "")})
            elif k == "reply" and d.get("with") == body and d.get("guard"):
                guards.append(d["guard"])
            elif k == "sayback_closed" and self._asked(e) == body:
                ask = self._ask_of(e)
                q = (ask.get("data") or {}).get("question")
                closed.append({**at, "agent": e.get("actor"), "to": body, "why": d.get("why"),
                               "ask": ask["id"], **({"question": q} if isinstance(q, str) else {}),
                               "text": f"{self.name(e.get('actor'))}"
                                       + (f" asked {json.dumps(q, ensure_ascii=False)}" if isinstance(q, str) else "")
                                       + f": {d.get('why', '?')}"})
        if not (lines or guards or closed):
            return None
        return {"unheld": {"n": len(lines), "why": tally(x["why"] for x in lines), "lines": lines},
                "guarded": {"n": len(guards), "guard": tally(guards)},
                "sayback_closed": {"n": len(closed), "why": tally(x["why"] for x in closed), "closed": closed}}

    def civic(self, sessions: list[dict]) -> dict | None:
        """The village's chest and granary while the player was in the world (Engine 157). None when the sessions
        hold none of it. Engine 158 (F-C): with the hearth stake, the healers' stipend (`stipend`) and the village
        shelf's buys (`shelf_in`, wood and remedies for coin) and draws (`shelf_out`, by why), each a part only where
        the sessions hold one, so a world without them reads as Engine 157's."""
        c = {"watch_pay": {"n": 0, "coin": 0, "below_wage": 0}, "worked_for": {"n": 0, "food": 0, "coin": 0},
             "granary_in": {"n": 0, "food": 0, "coin": 0}, "granary_out": {"n": 0, "food": 0, "why": []},
             "chest_gifts": {"n": 0, "coin": 0, "food": 0}, "chest_spent": {"n": 0, "coin": 0, "for": []},
             "commission": {"n": 0, "coin": 0, "meals": 0, "payees": set()},
             "stipend": {"n": 0, "coin": 0}, "shelf_in": {"n": 0, "wood": 0, "remedy": 0, "coin": 0},
             "shelf_out": {"n": 0, "wood": 0, "remedy": 0, "why": []}}

        def add(part, **amounts):
            c[part]["n"] += 1
            for key, x in amounts.items():
                c[part][key] += num(x)

        for e, _ in self._in_sessions(sessions):
            k, d = e["kind"], public(e)
            if k == "produce" and d.get("from") == "chest" and d.get("for") == "healer":
                add("stipend", coin=d.get("coin"))
            elif k == "produce" and d.get("from") == "chest":
                add("watch_pay", coin=d.get("coin"))
            elif k == "receipt" and d.get("action") == "watch" and d.get("ok") is False:
                c["watch_pay"]["below_wage"] += 1  # the chest held less than the wage
            elif k == "produce" and d.get("for") is not None:
                add("worked_for", food=d.get("food"), coin=d.get("coin"))
            elif k == "store_in" and "food" not in d:  # the shelf's buy: a good keyed by name, as food is
                add("shelf_in", wood=d.get("wood"), remedy=d.get("remedy"), coin=d.get("coin"))
            elif k == "store_in":
                add("granary_in", food=d.get("food"), coin=d.get("coin"))
            elif k == "store_out" and "food" not in d:
                add("shelf_out", wood=d.get("wood"), remedy=d.get("remedy"))
                c["shelf_out"]["why"].append(d.get("why"))
            elif k == "store_out":
                add("granary_out", food=d.get("food"))
                c["granary_out"]["why"].append(d.get("why"))
            elif k == "chest_gift":
                add("chest_gifts", coin=d.get("coin"), food=d.get("food"))
            elif k == "chest_spent":
                add("chest_spent", coin=d.get("coin"))
                if d.get("for") is not None:
                    c["chest_spent"]["for"].append(d["for"])
            elif k == "commission":
                add("commission", coin=d.get("coin"), meals=d.get("meals"))
                c["commission"]["payees"].update(aid for aid, _ in paid(d))
        for part in ("stipend", "shelf_in", "shelf_out"):  # Engine 158's parts: only where there was one
            if not c[part]["n"]:
                del c[part]
        if not any(part["n"] for part in c.values()):
            return None
        if "shelf_out" in c:
            c["shelf_out"]["why"] = tally(c["shelf_out"]["why"])
        c["granary_out"]["why"] = tally(c["granary_out"]["why"])
        c["chest_spent"]["for"] = tally(c["chest_spent"]["for"])
        c["commission"]["payees"] = len(c["commission"]["payees"])
        return c

    def rest(self, sessions: list[dict]) -> dict | None:
        """The runner's rests (Wave F night fast-forward: pace only, never world): each `rest` on=1 to the next on=0
        in the sidecar, in the session whose ticks hold its start (_at_tick: at a tick two share, the later). An on=1
        while a rest is open is that rest asked again, and changes nothing. One with no on=0 before the runner opens
        again (its `open`: a kill, then a resume) or the end of the sidecar has no end recorded (a world still
        resting, or a kill). An end recorded before its start (in ticks, or the wall clock stepped back) gives no
        length: never a negative one. None when the sessions hold none."""
        rests, cur = [], None
        for r in self.side:
            if r.get("kind") == "open" and cur is not None:  # a new runner: the rest the last one was in never ended
                rests.append((cur, None))
                cur = None
            if r.get("kind") != "rest" or r.get("on") not in (0, 1):
                continue
            if r["on"] == 1:
                if cur is None:  # a repeat keeps the rest's own start
                    cur = r
            elif cur is not None:
                rests.append((cur, r))
                cur = None
        if cur is not None:
            rests.append((cur, None))
        out = []
        for on, off in rests:
            start, end = on.get("tick"), (off or {}).get("tick")
            s = self._at_tick(sessions, start, on.get("agent"))
            if s is None:
                continue
            out.append({"agent": s["agent"], "start_tick": start, "start_clock": self.clock(start), "until": on.get("until"),
                        "ended": off is not None, "end_tick": end, "end_clock": self.clock(end) if is_int(end) else None,
                        "why": (off or {}).get("why"), "ticks": end - start if is_int(end) and end >= start else None,
                        "wall_s": span(on.get("wall"), (off or {}).get("wall"))})
        if not out:
            return None
        return {"n": len(out), "ticks": sum(x["ticks"] for x in out if x["ticks"] is not None),
                "why": tally(x["why"] for x in out if x["ended"]), "open": sum(1 for x in out if not x["ended"]),
                "rests": out}

    # -------------------------------------------------------------- could-nots
    def could_nots(self, sessions: list[dict]) -> dict:
        receipts = []
        for s in sessions:
            for e in self.events:
                d = e.get("data") or {}
                if e["kind"] == "receipt" and e.get("actor") == s["agent"] and d.get("ok") is False \
                        and self._holds(s, e):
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
        out = {"run_dir": self.run_dir,
               "overview": {"engine": self.g.get("engine"), "seed": self.g.get("seed"), "agents": len(self.agents),
                            "stakes": self.stakes, "mind": self.cfg.get("mind"), "model": self.cfg.get("model"),
                            "agent_filter": self.agent_filter},
               "sessions": sessions, "timing": timing, "could_nots": self.could_nots(sessions)}
        for key, part in (("honesty", self.honesty(sessions)), ("civic", self.civic(sessions)),
                          ("rest", self.rest(sessions))):
            if part is not None:  # an older log has none of it, and its digest is as it was
                out[key] = part
        out["commands"] = self.commands()
        return out


def _stat_line(label: str, s: dict) -> str:
    if not s or not s.get("n"):
        return f"- {label}: no data"
    return f"- {label}: p50 {s['p50']:.2f} s, p95 {s['p95']:.2f} s (n={s['n']})"


def _counted(line: str, t: dict) -> str:
    return line + (f" ({tally_words(t)})" if t else "")


def honesty_civic_rest(d: dict) -> list[str]:
    """The digest's honesty, civic and rest section: no lines at all for a run that has none of it."""
    h, c, r = d.get("honesty"), d.get("civic"), d.get("rest")
    if not (h or c or r):
        return []
    L = ["", "## Honesty, civic & rest"]
    if h:
        L += ["", "### Honesty", ""]
        u, g, s = h["unheld"], h["guarded"], h["sayback_closed"]
        if u["n"]:
            L.append(_counted(f"- Lines that held nothing: {u['n']}", u["why"]))
            L += [f"  - {x['clock']} {x['text']}" for x in u["lines"]]
        if g["n"]:
            L.append(_counted(f"- Replies the engine guarded: {g['n']}", g["guard"]))
        if s["n"]:
            L.append(_counted(f"- Say-backs closed with no promise: {s['n']}", s["why"]))
            L += [f"  - {x['clock']} {x['text']}" for x in s["closed"]]
    if c:
        L += ["", "### Civic", ""]
        w, f, gi, go = c["watch_pay"], c["worked_for"], c["granary_in"], c["granary_out"]
        gifts, spent, com = c["chest_gifts"], c["chest_spent"], c["commission"]
        if w["n"]:
            L.append(f"- Watch pay from the village chest: {plural(w['n'], 'payment')}, {w['coin']} coin"
                     + (f" ({w['below_wage']} below the wage: the chest ran low)" if w["below_wage"] else ""))
        if f["n"]:
            L.append(f"- Work done for another villager: {plural(f['n'], 'time')}, "
                     + side_words({"food": f["food"], "coin": f["coin"]}))
        if gi["n"]:
            L.append(f"- Granary bought in: {gi['food']} food for {gi['coin']} coin ({plural(gi['n'], 'night')})")
        if go["n"]:
            L.append(_counted(f"- Granary handed out: {go['food']} food", go["why"]))
        if c.get("stipend"):  # Engine 158 (F-C)
            L.append(f"- Healers' stipend from the village chest: {plural(c['stipend']['n'], 'payment')}, "
                     f"{c['stipend']['coin']} coin")
        if c.get("shelf_in"):
            si = c["shelf_in"]
            L.append(f"- Village shelf bought in: {shelf_words(si)} for {si['coin']} coin ({plural(si['n'], 'buy')})")
        if c.get("shelf_out"):
            so = c["shelf_out"]
            L.append(_counted(f"- Village shelf handed out: {shelf_words(so)}", so["why"]))
        if gifts["n"]:
            L.append(f"- Gifts to the village chest and granary: {gifts['n']} "
                     f"({side_words({'coin': gifts['coin'], 'food': gifts['food']})})")
        if spent["n"]:
            L.append(_counted(f"- Chest spent: {spent['coin']} coin, {plural(spent['n'], 'time')}", spent["for"]))
        if com["n"]:
            L.append(f"- Market commission: {com['coin']} coin on {plural(com['meals'], 'meal')}, "
                     f"{plural(com['n'], 'sale')}, to {plural(com['payees'], 'trader')}")
    if r:
        L += ["", "### Rest", ""]
        L.append(_counted(f"- Rests: {r['n']}, {plural(r['ticks'], 'tick')} rested", r["why"])
                 + (f", {r['open']} with no end recorded" if r["open"] else ""))
        for x in r["rests"]:
            if not x["ended"]:
                L.append(f"  - {x['start_clock']} – no end recorded")
                continue
            span = f"{x['end_clock'] or '?'}: {plural(x['ticks'], 'tick') if x['ticks'] is not None else '? ticks'}"
            L.append(f"  - {x['start_clock']} – {span}"
                     + (f" in {wall_words(x['wall_s'])}" if x["wall_s"] is not None else "") + f", {x['why'] or '?'}")
    return L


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
    L += honesty_civic_rest(d)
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
