"""mind-wants: bars 1 and 2 of plan/three-cores-steering.md counted from a log, and the exchanges a villager-day.

Usage: python3 research/mind/count.py [--no-replay] LOG [LOG ...]   (events.jsonl of any living world)

Bar 1. Every own turn (a mind_turn of a villager the stake names) cites what it holds: a trigger of its own that the
ledger (tension), an intention (aim), what was done to it, someone it noticed or a need (want) woke it for; the line
it answers (spoken); or the turn whose seek found the one it is with (arrived). A moment it set itself (moment:see,
noon, dusk, hungry, free) and the clock (beat) are counted apart: under "both" they are causes the engine has, and the
diagnosis found them mostly the clock's or chores (results/raw/mind/diagnosis.md). `uncaused` is every own turn
outside the first set; under "wants" it must be 0.

Bar 2. Every intention set (a `life` aim) ends in a logged end (`life` aim_end: done, dropped, changed, lapsed,
crowded) or is held when the log ends. With the log replayed on this checkout (same engine), the held ones are the
world's own state and invariants.wants_violations re-derives every intention from the log: `vanished` is what the
state lost with nothing logged, and must be 0. `acted on`: a turn about its person, or a line to them, while held.

Exchanges. Lines a living villager said on its own turns (spoke with no `re`) and answers (with `re`), a living
villager-day; and how many of them went to another villager rather than a player's body.
"""
import collections
import json
import sys

ROUTINE = ("rest", "wait", "go_market", "work", "explore", "home")
CAUSED = ("tension", "want", "aim", "spoken", "arrived")
TPD = 144


def load(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def cause_of(e, by_id):
    """An own turn's cause, from its one parent."""
    p = by_id.get(e["parents"][0]) if len(e["parents"]) == 1 else None
    if not e["parents"]:
        return "beat", None
    if p is None:
        return "other", None
    d = p["data"]
    if p["kind"] == "trigger" and p["actor"] == e["actor"]:
        w = d.get("when")
        if w == "want":
            return f"want:{d.get('kind')}", d.get("who")
        if w in ("tension", "aim"):
            return w, d.get("who")
        return f"moment:{w}", d.get("who")
    if p["kind"] == "spoke" and d.get("to") == e["actor"]:
        return "spoken", p["actor"]
    if p["kind"] == "mind_turn" and p["actor"] == e["actor"]:
        return "arrived", None
    return "other", None


def count(path, do_replay=True):
    ev = load(path)
    by_id = {e["id"]: e for e in ev}
    g = ev[0]["data"]
    cfg = g["population"]["stakes"].get("living")
    if cfg is None:
        return {"log": path, "living": None}
    agents = g["population"]["agents"]
    named = {a["id"] for a in agents} if cfg["who"] == "all" else set(cfg["who"])
    last = ev[-1]["tick"]
    vdays = len(named) * (last + 1) / TPD
    causes, acts, kinds = collections.Counter(), collections.Counter(), collections.Counter()
    turns_about = collections.defaultdict(list)  # (villager, person) -> ticks of its turns about them
    for e in ev:
        if e["kind"] == "mind_turn" and e["actor"] in named:
            c, who = cause_of(e, by_id)
            causes[c.split(":")[0] if c.startswith(("want", "moment")) else c] += 1
            kinds[c] += 1
            if who is not None:
                turns_about[(e["actor"], who)].append(e["tick"])
            try:
                out = json.loads(e["mind"]["raw_output"])
            except (ValueError, TypeError, KeyError):
                out = {}
            acts[out.get("action") if isinstance(out, dict) else None] += 1
    lines = [e for e in ev if e["kind"] == "spoke" and e["actor"] in named]
    own = [e for e in lines if e["data"].get("re") is None]
    players = {e["data"]["agent"] for e in ev if e["kind"] == "possess"}
    said_to = collections.defaultdict(list)
    for e in lines:
        said_to[(e["actor"], e["data"]["to"])].append(e["tick"])
    sets = [e for e in ev if e["kind"] == "life" and "aim" in e["data"]]
    ends = {e["data"]["aim_end"]["set"]: e for e in ev if e["kind"] == "life" and "aim_end" in e["data"]}
    why = collections.Counter(x["data"]["aim_end"]["why"] for x in ends.values())
    acted = 0
    for s in sets:
        who, t0 = s["data"]["aim"]["who"], s["tick"]
        t1 = ends[s["id"]]["tick"] if s["id"] in ends else last + 1
        acted += any(t0 < t <= t1 for t in turns_about[(s["actor"], who)] + said_to[(s["actor"], who)])
    total = sum(causes.values())
    res = {
        "log": path, "triggers": cfg["triggers"], "living": len(named), "days": round((last + 1) / TPD, 2),
        "own turns": total, "dawn calls": sum(1 for e in ev if e["kind"] == "mind_dawn"),
        "turn causes": dict(sorted(causes.items())), "turn kinds": dict(sorted(kinds.items())),
        "uncaused": total - sum(causes[c] for c in CAUSED),
        "routine acts": sum(acts[a] for a in ROUTINE), "acts": dict(acts.most_common()),
        "own lines a living villager-day": round(len(own) / vdays, 2) if vdays else None,
        "answers a living villager-day": round((len(lines) - len(own)) / vdays, 2) if vdays else None,
        "lines to villagers": sum(1 for e in lines if e["data"]["to"] not in players),
        "intentions set": len(sets), "ended": dict(sorted(why.items())), "not ended": len(sets) - len(ends),
        "acted on": acted,
    }
    if do_replay and cfg["triggers"] == "wants":
        from asiimov.events import read_jsonl
        from asiimov.invariants import wants_violations
        from asiimov.replay import replay
        sim = replay(list(read_jsonl(path)))
        held = sum(len(a["life"].get("aims", ())) for a in sim.state["agents"])
        bad = wants_violations(sim)
        res.update({"held at end (state)": held, "vanished": len(sets) - len(ends) - held,
                    "wants_violations": len(bad), **({"first violations": bad[:5]} if bad else {})})
    return res


if __name__ == "__main__":
    args = sys.argv[1:]
    rep = "--no-replay" not in args
    for p in [a for a in args if a != "--no-replay"]:
        print(json.dumps(count(p, rep), indent=1))
