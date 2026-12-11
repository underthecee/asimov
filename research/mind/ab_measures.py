"""mind-wants A/B, the day's paid run (Steering 2026-12-11 13:46Z, plan/three-cores-steering.md "the paid run gains a
`wants` arm"): the five registered measures of each log, `both` against `wants`. Frozen before any new log is read;
results/raw/mind/wants/ab-registration.md (project files) names this file's sha256 and every definition below. Nothing
here is refitted after a log is read.

Usage: python3 -I research/mind/ab_measures.py --checkout CO [--examples N] LOG [LOG ...]
  CO: the run's commit checked out (the replay that gives what each villager still holds at the end). Prints one JSON
  line per log, then one per arm (logs pooled by the living stake's triggers value).

The measures (a living villager: one the living stake names; a villager-day: living villagers x the log's days):
  M1 held_cause   Of a living villager's own turns (mind_turn), the share whose one parent is something it holds: a line
                  said to it (spoken), the person its own seek found (arrived), the ledger (tension), a want (need,
                  what someone did to it, someone it notices, kin), an intention (aim), or a moment it set itself that
                  names a person (see), its hunger (hungry), or words that are not a chore (noon, dusk, free). Not
                  held: the clock (no parent), a moment with no words or with a chore's words, anything else.
  M2 intentions   An intention is (villager, the event that set it, when, whom): under `wants` an aim, under `both` a
                  moment it set itself (the nearest thing it holds). Carried: acted on while held (a turn its trigger
                  woke for it: a fired moment, a woken aim) or ended by the villager's own word (done, or dropped
                  with words of why). Each also ends one way: done, dropped (with or without a why), changed, lapsed,
                  crowded, fired (a moment), held at the end, or vanished (set, never ended in the log, not held at
                  the end: replaced or crowded out silently). Bar 2 is 0 vanished.
  M3 chores       An intention's words are a chore when it names no person and they open with, or hold in their first 40
                  characters after a space, one of CHORE_VERBS (the diagnosis's list, results/raw/mind/diagnosis.md).
                  Cross-day repeats: (villager, the words lowercased with spaces collapsed and end stops cut) set on
                  2 or more days; counted as pairs and as days beyond the first. The same for chore-worded intentions
                  whether or not they name a person.
  M4 ungrounded   Lines villagers say (a `reply` to the player's body, a `spoke` on a turn), cut into sentences. A debt
                  claim is a sentence matching DEBT_RX and not NEG_RX. It is about the speaker and the first other
                  villager whose full name it holds, else the speaker and the listener. It is ungrounded when no
                  `contract` event before the line has both as parties. Counted per 100 villager lines.
  M5 exchanges    Lines a living villager says to another villager (a `spoke` whose listener is not the body a player
                  holds then) a living villager-day; of them the lines that open (no `re`) and the share of those
                  answered (a `spoke` back citing it); lines to the player's body (a `spoke` to it, or a `reply`) a
                  living villager-day.
Info (not registered, reported): turn kinds, own acts and mind calls a living villager-day; with --checkout, the
  villager-ticks (every villager, living or not) with no food and hunger at or over 800, a villager-day (Review of #248,
  note 1: the stub left the coinless hungry to wait).
"""
import argparse
import collections
import json
import re
import sys

TPD = 144
CHORE_VERBS = ("review", "assess", "evaluate", "reflect", "consider", "decide", "check", "take a break", "rest", "prepare",
               "plan", "think", "relax", "continue", "ensure", "see if", "make sure", "enjoy")
DEBT_RX = re.compile(r"\b(?:owes?|owed|owing|debts?|repa(?:y|id)|pa(?:y|id) (?:me|you|him|her|them|us) back|promised|"
                     r"promises? (?:me|you))\b", re.I)
NEG_RX = re.compile(r"\b(?:nothing|no|not|never|none|nobody)\b|n't\b", re.I)
SENT_RX = re.compile(r"(?<=[.!?])\s+")
HELD = ("spoken", "arrived", "tension", "aim", "moment:see", "moment:hungry", "moment:words")


def chore_words(do: str) -> bool:
    d = (do or "").lower()
    return any(d.startswith(v) or (" " + v) in d[:40] for v in CHORE_VERBS)


def norm(do: str) -> str:
    return " ".join((do or "").lower().split()).rstrip(".!;,")


def cause(e, by_id):
    if not e["parents"]:
        return "beat"
    p = by_id.get(e["parents"][0]) if len(e["parents"]) == 1 else None
    if p is None:
        return "other"
    d = p["data"]
    if p["kind"] == "trigger" and p["actor"] == e["actor"]:
        w = d.get("when")
        if w == "want":
            return "want:" + str(d.get("kind"))
        if w in ("tension", "aim"):
            return w
        if w in ("see", "hungry"):
            return "moment:" + w
        return "moment:chore" if not d.get("do") or chore_words(d["do"]) else "moment:words"
    if p["kind"] == "spoke" and d.get("to") == e["actor"]:
        return "spoken"
    if p["kind"] == "mind_turn" and p["actor"] == e["actor"]:
        return "arrived"
    return "other"


def measure(path, checkout, examples):
    with open(path) as f:
        ev = [json.loads(line) for line in f if line.strip()]
    by_id = {e["id"]: e for e in ev}
    pop = ev[0]["data"]["population"]
    cfg = pop["stakes"].get("living")
    if cfg is None:
        return {"log": path, "living": None}
    agents = pop["agents"]
    names = {a["id"]: a["name"] for a in agents}
    named = set(names) if cfg["who"] == "all" else set(cfg["who"])
    last = ev[-1]["tick"]
    vdays = len(named) * (last + 1) / TPD
    # M1
    kinds, acts = collections.Counter(), collections.Counter()
    for e in ev:
        if e["kind"] == "mind_turn" and e["actor"] in named:
            c = cause(e, by_id)
            kinds[c] += 1
            try:
                out = json.loads(e["mind"]["raw_output"])
            except (ValueError, TypeError, KeyError):
                out = {}
            acts[out.get("action") if isinstance(out, dict) else None] += 1
    turns = sum(kinds.values())
    held = sum(v for k, v in kinds.items() if k in HELD or k.startswith("want:"))
    # M2 and M3: what each villager holds, as set, fired, lapsed and ended
    sets, fate = {}, {}
    for e in ev:
        d = e["data"]
        if e["kind"] == "life" and ("wait" in d or "waits" in d):
            for tr in ([d["wait"]] if "wait" in d else d["waits"]):
                k = (e["actor"], tr["event"], tr["when"], tr["who"])
                sets.setdefault(k, (e["tick"], tr.get("do") or "", tr["who"]))
        elif e["kind"] == "life" and "lapsed" in d:
            for k in sets:
                if k[0] == e["actor"] and k[1] in d["lapsed"]:
                    fate.setdefault(k, "lapsed")
        elif e["kind"] == "trigger" and "set" in d:
            fate.setdefault((e["actor"], d["set"], d["when"], d["who"]), "fired")
        elif e["kind"] == "life" and "aim" in d:
            x = d["aim"]
            sets[(e["actor"], e["id"], "aim", x["who"])] = (e["tick"], x["do"], x["who"])
        elif e["kind"] == "life" and "aim_end" in d:
            x = d["aim_end"]
            why = "dropped_with_reason" if x["why"] == "dropped" and x.get("words") else x["why"]
            fate[(e["actor"], x["set"], "aim", x["who"])] = why
    holding, starving = set(), None
    if checkout:
        sys.path.insert(0, checkout)
        from asiimov import sim as S
        from asiimov.events import read_jsonl
        from asiimov.replay import replay
        starving, step = [0], S.Sim.step

        def counted(self, *args, **kw):
            out = step(self, *args, **kw)
            starving[0] += sum(1 for x in self.state["agents"] if x["inv"]["food"] == 0 and x["needs"]["hunger"] >= 800)
            return out
        S.Sim.step = counted
        try:
            sim = replay(list(read_jsonl(path)))
        finally:
            S.Sim.step = step
        for a in sim.state["agents"]:
            lf = a.get("life") or {}
            holding |= {(a["id"], t["event"], t["when"], t["who"]) for t in lf.get("triggers", ())}
            holding |= {(a["id"], x["event"], "aim", x["who"]) for x in lf.get("aims", ())}
    woke = {(e["actor"], e["parents"][0], "aim", e["data"]["who"]) for e in ev
            if e["kind"] == "trigger" and e["data"].get("when") == "aim" and e["parents"]}
    ends, carried = collections.Counter(), 0
    for k in sets:
        end = fate.get(k) or ("held_at_end" if k in holding else "vanished" if checkout else "unended")
        ends[end] += 1
        carried += end in ("done", "dropped_with_reason", "fired") or k in woke
    chores, worded = collections.defaultdict(set), collections.defaultdict(set)
    n_chore = n_worded = 0
    for (actor, _, _, _), (tick, do, who) in sets.items():
        if chore_words(do):
            n_worded += 1
            worded[(actor, norm(do))].add(tick // TPD)
            if who is None:
                n_chore += 1
                chores[(actor, norm(do))].add(tick // TPD)
    rep = lambda m: (sum(1 for v in m.values() if len(v) >= 2), sum(len(v) - 1 for v in m.values()))  # noqa: E731
    # M4 and M5
    body, held_by = None, []  # the body a player holds, by event id
    for e in ev:
        if e["kind"] == "possess":
            held_by.append((e["id"], e["data"].get("agent")))
        elif e["kind"] == "release":
            held_by.append((e["id"], None))

    def body_at(i):
        b = None
        for j, x in held_by:
            if j >= i:
                break
            b = x
        return b
    pairs = collections.defaultdict(list)
    for e in ev:
        if e["kind"] == "contract":
            ps = e["data"].get("parties") or []
            if len(ps) == 2:
                pairs[frozenset(ps)].append(e["id"])
    full = sorted(((n, i) for i, n in names.items()), key=lambda x: -len(x[0]))
    lines = claims = ungrounded = 0
    shown = []
    to_v = to_p = opened = answered = 0
    answered_ids = {e["data"].get("re") for e in ev if e["kind"] == "spoke" and e["data"].get("re") is not None}
    for e in ev:
        if e["kind"] == "spoke":
            sp, li, text = e["actor"], e["data"].get("to"), e["data"].get("text") or ""
        elif e["kind"] == "reply":
            sp, li, text = e["actor"], e["data"].get("with"), e["data"].get("says") or ""
        else:
            continue
        b = body_at(e["id"])
        if sp == b:
            continue  # the player's own words
        lines += 1
        if e["kind"] == "spoke" and sp in named:
            if li == b:
                to_p += 1
            else:
                to_v += 1
                if e["data"].get("re") is None:
                    opened += 1
                    answered += e["id"] in answered_ids
        elif e["kind"] == "reply" and sp in named:
            to_p += 1
        for s in SENT_RX.split(text):
            if not DEBT_RX.search(s) or NEG_RX.search(s):
                continue
            claims += 1
            other = next((i for n, i in full if n in s and i not in (sp, li)), li)
            if not any(c < e["id"] for c in pairs.get(frozenset((sp, other)), ())):
                ungrounded += 1
                if len(shown) < examples:
                    shown.append({"tick": e["tick"], "speaker": names.get(sp), "about": names.get(other), "line": s[:200]})
    calls = collections.Counter(e["kind"] for e in ev if e["kind"].startswith("mind_") and e["actor"] in named)
    r2 = lambda x: round(x, 3)  # noqa: E731
    return {
        "log": path, "triggers": cfg["triggers"], "living": len(named), "days": r2((last + 1) / TPD),
        "M1": {"own_turns": turns, "held": held, "held_share": r2(held / turns) if turns else None,
               "kinds": dict(sorted(kinds.items()))},
        "M2": {"set": len(sets), "carried": carried, "carried_share": r2(carried / len(sets)) if sets else None,
               "vanished": ends["vanished"], "ends": dict(sorted(ends.items()))},
        "M3": {"chores": n_chore, "chore_share": r2(n_chore / len(sets)) if sets else None,
               "chore_repeat_pairs": rep(chores)[0], "chore_repeat_days": rep(chores)[1],
               "chore_worded": n_worded, "worded_repeat_pairs": rep(worded)[0], "worded_repeat_days": rep(worded)[1]},
        "M4": {"villager_lines": lines, "debt_claims": claims, "ungrounded": ungrounded,
               "ungrounded_per_100_lines": r2(100 * ungrounded / lines) if lines else None, "examples": shown},
        "M5": {"lines_to_villagers_vday": r2(to_v / vdays) if vdays else None,
               "opened_vday": r2(opened / vdays) if vdays else None,
               "answered_share": r2(answered / opened) if opened else None,
               "lines_to_player_vday": r2(to_p / vdays) if vdays else None},
        "info": {"acts": dict(acts.most_common()), "calls_vday": {k: r2(v / vdays) for k, v in sorted(calls.items())}
                 if vdays else {},
                 **({"starving_ticks_per_villager_day": r2(starving[0] / (len(agents) * (last + 1) / TPD))}
                    if starving is not None else {})},
    }


def pool(rows):
    """An arm's logs pooled: counts summed, shares from the sums."""
    s = collections.Counter()
    for r in rows:
        vd = r["living"] * r["days"]
        s["vdays"] += vd
        s["turns"] += r["M1"]["own_turns"]
        s["held"] += r["M1"]["held"]
        s["set"] += r["M2"]["set"]
        s["carried"] += r["M2"]["carried"]
        s["vanished"] += r["M2"]["vanished"]
        for k in ("chores", "chore_repeat_pairs", "chore_repeat_days", "chore_worded", "worded_repeat_pairs",
                  "worded_repeat_days"):
            s[k] += r["M3"][k]
        for k in ("villager_lines", "debt_claims", "ungrounded"):
            s[k] += r["M4"][k]
        s["to_v"] += r["M5"]["lines_to_villagers_vday"] * vd if r["M5"]["lines_to_villagers_vday"] is not None else 0
        s["to_p"] += r["M5"]["lines_to_player_vday"] * vd if r["M5"]["lines_to_player_vday"] is not None else 0
    q = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
    return {"logs": len(rows), "villager_days": round(s["vdays"], 2),
            "M1_held_share": q(s["held"], s["turns"]), "M1_own_turns": s["turns"],
            "M2_carried_share": q(s["carried"], s["set"]), "M2_set": s["set"], "M2_vanished": s["vanished"],
            "M3_chores": s["chores"], "M3_chore_repeat_pairs": s["chore_repeat_pairs"],
            "M3_chore_repeat_days": s["chore_repeat_days"], "M3_chore_worded": s["chore_worded"],
            "M3_worded_repeat_pairs": s["worded_repeat_pairs"],
            "M4_ungrounded_per_100_lines": q(100 * s["ungrounded"], s["villager_lines"]), "M4_ungrounded": s["ungrounded"],
            "M4_debt_claims": s["debt_claims"], "M5_lines_to_villagers_vday": q(round(s["to_v"]), s["vdays"]),
            "M5_lines_to_player_vday": q(round(s["to_p"]), s["vdays"])}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", default=None)
    ap.add_argument("--examples", type=int, default=20)
    ap.add_argument("logs", nargs="+")
    a = ap.parse_args()
    rows = [measure(p, a.checkout, a.examples) for p in a.logs]
    for r in rows:
        print(json.dumps(r))
    arms = collections.defaultdict(list)
    for r in rows:
        if r.get("living"):
            arms[r["triggers"]].append(r)
    for t, rs in sorted(arms.items()):
        print(json.dumps({"arm": t, **pool(rs)}))
