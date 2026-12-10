"""What every mind call of a recorded world was shown, rebuilt by replaying its log, and the living villagers' loop
as a file a person can read.

A world's log holds each call's raw output and the hash of its prompt, not the prompt. Replaying the log (no model is
called; every event and every prompt hash is checked against the record) rebuilds each prompt exactly. Run this with
the code the world ran on (the log replays on no other):

    PYTHONPATH=<checkout at the world's commit> python research/living/loop_log.py RUN_DIR OUT_DIR [--marks marks.json]

Writes OUT_DIR/calls.jsonl (one line per call: tick, agent, kind, prompt, view, raw_output, the id of the event it
landed as) and OUT_DIR/loop.md. A world that was stopped (no end event) loses its last tick, as it would on reopening.
--marks: {"TICK:AGENT:KIND": "a reader's note"} lines, printed with that step.
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict

from asiimov import living
from asiimov.events import Event
from asiimov.minds import MindReply, ReplayDivergence, ReplayMind, mind_key
from asiimov.sim import TICKS_PER_DAY

LIFE_HEADS = ("# Myself", "# How I feel", "# What comes to mind", "# What I am waiting for")


class Capture(ReplayMind):
    """ReplayMind that keeps each request, and answers the calls a stopped world never got an answer to."""

    def __init__(self, mind_events):
        super().__init__(mind_events)
        self.rows = []

    def decide(self, req):
        ev = self.record.get(mind_key(req.tick, req.agent_id, req.attempt))
        row = {"tick": req.tick, "agent": req.agent_id, "kind": req.kind, "attempt": req.attempt,
               "prompt_hash": req.prompt_hash, "prompt": req.prompt, "view": req.view}
        self.rows.append(row)
        if ev is None:  # filed in the world's last ticks; the answer never landed
            row.update(raw_output=None, event=None, landed=None)
            return MindReply("", "none", {}, "error")
        row.update(raw_output=ev.mind["raw_output"], event=ev.id, landed=ev.tick, model=ev.mind["model"],
                   finish_reason=ev.mind.get("finish_reason"))
        return super().decide(req)


class Replayed(living.LivingSim):
    """The play switch `awake` (a held body is not sent to bed) reads who is held when a tick starts. A live world
    takes a join or a leave the moment it arrives, before the tick; a replay hands it to the tick itself. So here the
    switch looks at who is held once the tick's own (not late) joins and leaves are counted, as the live world did.
    The log checks it: every event of the replay must equal the record."""

    def step(self, player_actions=(), during=None):
        cfg, held = self._life(), self.state.get("player", {}).get("agent")
        for act in player_actions:
            if not act.get("late") and act.get("kind") in ("possess", "release"):
                held = act.get("agent") if act["kind"] == "possess" else None
        if cfg and cfg.get("awake") and held is not None:
            b = self.state["agents"][held]
            if not b["asleep"] and b["sleep_tick"] is not None:
                b["sleep_tick"] = max(b["sleep_tick"], self.state["tick"] + 2)
                b["needs"]["fatigue"] = min(b["needs"]["fatigue"], 700)
        return living.Sim.step(self, player_actions) if during is None else living.Sim.step(self, player_actions, during)


def load(run_dir: str) -> list:
    with open(os.path.join(run_dir, "events.jsonl"), "rb") as f:
        lines = f.read().split(b"\n")[:-1]
    events = [Event(**json.loads(l)) for l in lines]
    if events[-1].kind != "end":
        last = events[-1].tick
        while events[-1].tick == last:
            events.pop()
    return events


def capture(events: list, run_dir: str = ""):
    """Replay as far as the log replays. The person's acts come from run.json where the world has one (what the live
    server itself reopens a world from), else from the log's player events. Returns (sim, rows, why it stopped early)."""
    genesis = events[0]
    whole = events[-1].kind == "end"
    body = events[:-1] if whole else events
    pop = genesis.data["population"]
    player = defaultdict(list)
    cfg = os.path.join(run_dir, "run.json")
    if run_dir and os.path.exists(cfg) and "player" in json.load(open(cfg)):
        for t, act in json.load(open(cfg))["player"]:
            player[t].append(act)
    else:
        for e in body:
            if e.origin == "player":
                player[e.tick].append({"kind": e.kind, **e.data})
    mind = Capture([e for e in body if e.origin == "mind"])
    sim = Replayed(genesis.data["seed"], len(pop["agents"]), mind, genesis=pop, expected=body,
                           order=genesis.data["order"])
    try:
        while len(sim.events) < len(body):
            sim.step(list(player.get(sim.state["tick"], [])))
    except ReplayDivergence as e:
        t = sim.state["tick"]
        return sim, [r for r in mind.rows if r["tick"] < t], f"stopped at {clock(t)}: {e}"
    return sim, mind.rows, ""


def clock(tick: int) -> str:
    m = (tick % TICKS_PER_DAY) * 10
    return f"day {tick // TICKS_PER_DAY + 1} {m // 60:02d}:{m % 60:02d}"


def sections(prompt: str) -> dict:
    """A prompt's parts by their "# " heading (text before the first heading under "")."""
    out, head = defaultdict(list), ""
    for line in prompt.split("\n"):
        if line.startswith("# "):
            head = line
        else:
            out[head].append(line)
    return {h: "\n".join(x).strip() for h, x in out.items()}


def quote(text: str) -> str:
    return "\n".join("> " + l if l else ">" for l in text.split("\n"))


def short(e, names) -> str:
    d = {k: v for k, v in e.data.items() if k not in ("stream", "pick_stream", "index", "prompt_tokens", "sections")}
    for k in ("to", "with", "target", "who", "about", "from", "by"):
        if isinstance(d.get(k), int) and not isinstance(d.get(k), bool) and 0 <= d[k] < len(names):
            d[k] = names[d[k]]
    return f"{e.kind}: " + json.dumps(d, ensure_ascii=False)


def write_md(events: list, rows: list, out: str, marks: dict, run_dir: str):
    genesis = events[0]
    pop = genesis.data["population"]
    names = [a["name"] for a in pop["agents"]]
    life = pop["stakes"]["living"]
    who = life["who"] if isinstance(life["who"], list) else list(range(len(names)))
    kids = defaultdict(list)  # what came of an event: the events that name it as a parent
    for e in events:
        for p in e.parents:
            kids[p].append(e)
    by_id = {e.id: e for e in events}
    held = sorted({e.actor for e in events if e.origin == "player" and e.actor is not None})
    L = [f"# The living villagers' loop, step by step", "",
         f"World `{run_dir}`, seed {genesis.data['seed']}, engine {genesis.data['engine']}, "
         f"{clock(events[1].tick)} to {clock(events[-1].tick)}. The person played "
         f"{', '.join(names[i] for i in held) or 'nobody'}. Living villagers: {', '.join(names[i] for i in who)}.", "",
         "Every step below is one call to the villager's mind. **Shown** is what the prompt held that changes from call "
         "to call: the moment (`# Now`), the villager's own carried state (how it feels, what it is waiting for), its "
         "promises as the ledger holds them, and what it has been told. **Out** is the model's raw reply, unedited. "
         "**Then** is what the world did with it. The parts of a prompt that stay the same all day (soul, goals, "
         "people it knows, the reply format) are printed once per villager, with its first step. Every prompt whole is "
         "in `calls.jsonl` beside this file, one JSON line per call, for all 25 villagers.", "",
         "Kinds of step: `dawn` (on waking: which moments of today it wants a turn at), `turn` (its own turn: it "
         "may speak, act, set a new wait), `appraise` (after something happened to it: what it feels), `answer` "
         "(someone spoke to it), `plan` / `deliberate` / `reflect` (the engine's calls, which also see the carried "
         "state), `decide` (a private yes or no on handing something over), `vow` and `heard` (the engine reading a "
         "line for a promise to come, or for what a villager does on hearing news), `pass` (passing news on).", ""]
    if marks:
        L += ["## Where it went wrong (reader's marks)", ""]
        for key, note in marks.items():
            t, a, k = key.split(":")
            L.append(f"- {clock(int(t))}, {names[int(a)]}, {k}: {note}")
        L.append("")
    me = set(held)
    star = lambda i: names[i] + (" (living)" if i in who else "")
    L += ["## Everything said to or by the person, in order", ""]
    for e in events:
        k, d, a = e.kind, e.data, e.actor
        line = None
        if k == "said" and a in me:
            line = f'**You** to {star(d.get("with"))}: "{d.get("text")}"' if isinstance(d.get("with"), int) else \
                f'**You**, to nobody near: "{d.get("text")}"'
        elif k == "reply" and d.get("with") in me:
            line = f'{star(a)} answers: "{d.get("says")}"'
        elif k == "spoke" and d.get("to") in me:
            line = f'{star(a)}, {"answering on its own turn" if d.get("depth") else "walking up unprompted"}: "{d.get("text")}"'
        elif k == "voiced" and d.get("to") in me:
            line = f'{star(a)} passes on: "{d.get("says")}"'
        elif k in ("deal", "contract", "kept", "breach", "missed", "mended", "offered", "came", "handback", "gift",
                   "give") and (a in me or any(d.get(x) in me for x in ("with", "to", "from", "target"))
                                or any(p in me for p in d.get("parties", []) if isinstance(p, int))):
            line = "`" + short(e, names) + "`" + (f" (by {names[a]})" if a is not None else "")
        if line:
            L.append(f"- {clock(e.tick)}: {line}")
    L.append("")
    for aid in who:
        mine = [r for r in rows if r["agent"] == aid]
        L += [f"## {names[aid]}", ""]
        a = pop["agents"][aid]
        L += [f"{a['role']}, household {a['family']}. {len(mine)} calls: "
              + ", ".join(f"{k} {sum(r['kind'] == k for r in mine)}" for k in sorted({r['kind'] for r in mine})) + ".", ""]
        first = True
        for r in mine:
            sec = sections(r["prompt"])
            key = f"{r['tick']}:{aid}:{r['kind']}"
            L += [f"### {clock(r['tick'])} · {r['kind']} · {names[aid]}", ""]
            if key in marks:
                L += [f"**MARK: {marks[key]}**", ""]
            if first:
                fixed = [h for h in sec if h and not h.startswith("# Now") and not h.startswith(LIFE_HEADS)
                         and h not in ("# My promises", "# What I've been told", "# Today", "# Earlier")]
                L += ["**The fixed part of its prompt (shown once):**", "",
                      quote("\n\n".join((h + "\n" + sec[h]).strip() for h in [""] + fixed if h in sec)), ""]
                first = False
            shown = []
            for h in sec:
                if h.startswith(LIFE_HEADS) or h in ("# My promises", "# What I've been told", "# Today") \
                        or h.startswith("# Now"):
                    shown.append((h + "\n" + sec[h]).strip())
            if not any(h.startswith("# Now") for h in sec):  # an engine call: its last part is the moment
                last = list(sec)[-1]
                if (last + "\n" + sec[last]).strip() not in shown:
                    shown.append((last + "\n" + sec[last]).strip())
            L += ["**Shown:**", "", quote("\n\n".join(shown)), ""]
            if r["raw_output"] is None:
                L += ["**Out:** none; the world stopped before the answer landed.", ""]
                continue
            L += ["**Out:**", "", "```", r["raw_output"].strip(), "```", ""]
            ev = by_id[r["event"]]
            mine_kids = [k for k in kids.get(ev.id, []) if r["kind"] != "plan" or k.kind == "plan_receipt"]
            then = [short(k, names) for k in mine_kids]
            for k in mine_kids:  # one step further for a line said: who answered what
                then += ["  " + short(g, names) for g in kids.get(k.id, []) if g.origin != "mind"]
            late = f" (landed {clock(r['landed'])})" if r["landed"] != r["tick"] else ""
            L += [f"**Then{late}:** " + ("nothing recorded under it." if not then else ""), ""]
            L += [f"- `{t}`" for t in then] + ([""] if then else [])
    with open(out, "w") as f:
        f.write("\n".join(L) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--marks")
    args = ap.parse_args(argv)
    events = load(args.run_dir)
    sim, rows, why = capture(events, args.run_dir)
    if why:
        print(f"THE LOG STOPS REPLAYING, calls before that tick are kept: {why}", file=sys.stderr)
        events = [e for e in events if e.tick < sim.state["tick"]]
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "calls.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    marks = json.load(open(args.marks)) if args.marks else {}
    write_md(events, rows, os.path.join(args.out_dir, "loop.md"), marks, os.path.basename(os.path.normpath(args.run_dir)))
    unanswered = sum(r["raw_output"] is None for r in rows)
    print(f"replayed {len(events)} events to {clock(sim.state['tick'])}; {len(rows)} calls rebuilt, every prompt hash "
          f"equal to the log's; {unanswered} filed with no answer in the log")


if __name__ == "__main__":
    main()
