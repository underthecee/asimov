"""Read a loop world's log (asiimov.loop): what became of each seed, and how the village lived.

    python -m asiimov.looptrace runs/loop-stub [--out report.md]

For each seed: the chain of spoken lines that carry it (by the seed's key words), who came to know it and at how
many hands' remove, whether a message reached the one it was for, the notebook lines and thoughts that hold it, and
what those who knew then did to the one it is about. Then the whole village: turns, speech, acts, food.

Key words find a seed that was passed on in its own words. A line that names the seed's villager without them is
listed apart ("names them, other words"): a reader judges those, since a retelling can change every word.
"""
import argparse
import json
import os
import re
from collections import Counter, defaultdict

TICKS_PER_DAY = 144


def when(t: int) -> str:
    m = (t % TICKS_PER_DAY) * 10
    return f"D{t // TICKS_PER_DAY} {m // 60:02d}:{m % 60:02d}"


def load(out: str) -> list:
    with open(os.path.join(out, "events.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


def trace(ev: list) -> dict:
    g = ev[0]["data"]
    agents = g["population"]["agents"]
    names = {a["id"]: a["name"] for a in agents}
    seeds_cfg = g["population"]["stakes"]["loop"]["seeds"]
    said = [e for e in ev if e["kind"] == "said"]
    turns = [e for e in ev if e["kind"] == "mind_turn"]
    days = max(1, (ev[-1]["tick"] + TICKS_PER_DAY - 1) // TICKS_PER_DAY)
    out_of = {}  # a turn's parsed reply, by event id
    for e in turns:
        try:
            o = json.loads(e["mind"]["raw_output"])
            out_of[e["id"]] = o if isinstance(o, dict) else None
        except ValueError:
            out_of[e["id"]] = None
    by_id = {e["id"]: e for e in ev}

    def turn_of(e):  # the turn an act came from, through its parents
        seen = set()
        while e is not None and e["kind"] != "mind_turn":
            p = next((q for q in e["parents"] if q not in seen), None)
            seen.add(e["id"])
            e = by_id.get(p) if p is not None else None
        return e

    seeds = []
    for se in (e for e in ev if e["kind"] == "seed"):
        cfg = seeds_cfg[se["data"]["seed"]]
        keys = [k.lower() for k in cfg["key"]]
        x = se["data"]["about"]
        hit = lambda text: any(k in text.lower() for k in keys)  # noqa: E731
        first = names[x].split()[0].lower() if x is not None else None
        hop = {se["actor"]: 0}
        heard = {}  # villager -> (tick, from, hop)
        chain, other = [], []
        for e in said:
            if e["tick"] < se["tick"]:
                continue
            text, a, b = e["data"]["text"], e["actor"], e["data"]["with"]
            if hit(text):
                h = hop.get(a)
                chain.append({"tick": e["tick"], "from": a, "to": b, "text": text, "hop": None if h is None else h + 1})
                if b not in hop:
                    hop[b] = (h if h is not None else 0) + 1
                    heard[b] = {"tick": e["tick"], "from": a, "hop": hop[b]}
            elif first and re.search(rf"\b{re.escape(first)}\b", text.lower()) and b != x and a != x:
                other.append({"tick": e["tick"], "from": a, "to": b, "text": text})
        knows_at = {se["actor"]: se["tick"], **{v: h["tick"] for v, h in heard.items()}}
        delivered = heard.get(x) if x is not None else None
        notes = [{"tick": e["tick"], "who": e["actor"], "add": e["data"]["add"]} for e in ev
                 if e["kind"] == "notebook" and e["tick"] >= se["tick"] and hit(e["data"]["add"])]
        thoughts = []
        for e in turns:
            th = (e["mind"]["sampling"] or {}).get("thought", "")
            if e["tick"] >= se["tick"] and th and hit(th):
                o = out_of[e["id"]] or {}
                thoughts.append({"tick": e["tick"], "who": e["actor"], "action": o.get("action"),
                                 "target": o.get("target"), "say": o.get("say", "")})
        acts = []  # what someone who knew then did to the one it is about
        if x is not None:
            for e in ev:
                if e["kind"] == "receipt" and e["tick"] >= se["tick"] and e["actor"] in knows_at \
                        and e["tick"] >= knows_at[e["actor"]] and e["actor"] != x:
                    t = turn_of(e)
                    o = out_of.get(t["id"]) if t else None
                    if o and o.get("target") == x and e["data"]["action"] == o.get("action"):
                        acts.append({"tick": e["tick"], "who": e["actor"], "action": e["data"]["action"],
                                     "ok": e["data"]["ok"], "why": e["data"]["why"], "hop": hop.get(e["actor"])})
        seeds.append({"id": se["data"]["id"], "tick": se["tick"], "from": se["actor"], "to": se["data"]["to"],
                      "about": x, "text": se["data"]["text"], "chain": chain, "heard": heard, "delivered": delivered,
                      "notes": notes, "thoughts": thoughts, "acts": acts, "other": other,
                      "later_days": sorted({c["tick"] // TICKS_PER_DAY for c in chain if c["tick"] // TICKS_PER_DAY
                                            > se["tick"] // TICKS_PER_DAY})})

    # the village
    n = len(agents)
    replies = sum(1 for i, e in enumerate(said) if any(
        f["actor"] == e["data"]["with"] and f["data"]["with"] == e["actor"] and 0 < f["tick"] - e["tick"] <= 2
        for f in said[i + 1:i + 60]))
    firsts = {a["id"]: a["name"].split()[0].lower() for a in agents}
    third = 0
    for e in said:
        low = e["data"]["text"].lower()
        if any(re.search(rf"\b{re.escape(f)}\b", low) for i, f in firsts.items()
               if i not in (e["actor"], e["data"]["with"])):
            third += 1
    acts = Counter((out_of[e["id"]] or {}).get("action", "(unparsed)") for e in turns)
    fails = Counter((e["data"]["action"], e["data"]["why"]) for e in ev if e["kind"] == "receipt" and not e["data"]["ok"])
    minds = [e for e in ev if e["origin"] == "mind"]
    comp = [e["mind"]["sampling"].get("completion_tokens") for e in minds if e["mind"]["sampling"].get("completion_tokens")]
    lat = sorted(e["mind"]["sampling"]["latency_s"] for e in minds if e["mind"]["sampling"].get("latency_s"))
    eats = Counter(e["tick"] // TICKS_PER_DAY for e in ev if e["kind"] == "eat")
    gifts = [e for e in ev if e["kind"] == "receipt" and e["data"]["action"] in ("give_food", "give_coin")
             and e["data"]["ok"] and e["data"]["why"] == "gave"]
    village = {
        "villagers": n, "days": days, "mind_calls": dict(Counter(e["data"]["kind"] for e in minds)),
        "turns_per_villager_day": round(len(turns) / (n * days), 1),
        "turns_that_speak": sum(1 for e in turns if (out_of[e["id"]] or {}).get("say") and
                                (out_of[e["id"]] or {}).get("say_to") is not None),
        "said": len(said), "said_per_day": [sum(1 for e in said if e["tick"] // TICKS_PER_DAY == d) for d in range(days)],
        "pairs_that_spoke": len({frozenset((e["actor"], e["data"]["with"])) for e in said}),
        "said_answered_within_2_ticks": replies, "said_naming_a_third_villager": third,
        "actions": dict(acts.most_common()), "failed_acts": {f"{a}: {w}": c for (a, w), c in fails.most_common(12)},
        "unparsed_turns": sum(1 for e in turns if out_of[e["id"]] is None),
        "cut_off": sum(1 for e in minds if e["mind"].get("finish_reason") == "length"),
        "turn_caps": sum(1 for e in ev if e["kind"] == "turn_cap"),
        "notebook_adds": sum(1 for e in ev if e["kind"] == "notebook" and e["data"]["add"]),
        "villagers_with_notes": len({e["actor"] for e in ev if e["kind"] == "notebook" and e["data"]["add"]}),
        "meals_per_villager_day": [round(eats[d] / n, 2) for d in range(days)],
        "produce_events": sum(1 for e in ev if e["kind"] == "produce"),
        "gifts": len(gifts), "thefts": sum(1 for e in ev if e["kind"] == "receipt" and e["data"]["action"] == "steal"),
        "completion_tokens_mean": round(sum(comp) / len(comp)) if comp else None,
        "latency_p50_s": lat[len(lat) // 2] if lat else None, "latency_p95_s": lat[int(len(lat) * .95)] if lat else None,
        "thoughts_recorded": sum(1 for e in minds if e["mind"]["sampling"].get("thought")),
    }
    return {"model": next((e["mind"]["model"] for e in minds), None), "names": names, "seeds": seeds, "village": village}


def report(t: dict) -> str:
    nm = lambda i: t["names"][i] if i is not None else "nobody"  # noqa: E731
    names = {int(k): v for k, v in t["names"].items()}
    t = {**t, "names": names}
    v = t["village"]
    lines = [f"# Loop world: what travelled ({t['model']})", ""]
    relays = [s for s in t["seeds"] if s["id"].startswith("relay")]
    lines += [f"- Messages delivered to the one they were for: **{sum(1 for s in relays if s['delivered'])} of {len(relays)}**",
              f"- Villagers who learned a seed only by being told (beyond the first listener): "
              f"**{sum(max(0, len(s['heard']) - 1) for s in t['seeds'])}** across {len(t['seeds'])} seeds",
              f"- Seeds still being spoken of on a later day: **{sum(1 for s in t['seeds'] if s['later_days'])} of {len(t['seeds'])}**",
              f"- Acts aimed at a seed's villager by someone who had heard it: **{sum(len(s['acts']) for s in t['seeds'])}**", ""]
    for s in t["seeds"]:
        lines += [f"## {s['id']}", f"{when(s['tick'])}: {nm(s['from'])} to {nm(s['to'])}: \"{s['text']}\"", ""]
        if s["about"] is not None and s["id"].startswith("relay"):
            d = s["delivered"]
            lines.append(f"**Delivered to {nm(s['about'])}: " + (
                f"yes**, {when(d['tick'])} by {nm(d['from'])}, hand {d['hop']}, "
                f"{(d['tick'] - s['tick']) * 10 // 60} h {(d['tick'] - s['tick']) * 10 % 60} min after." if d else "no.**"))
        lines.append(f"Knew it by the end: {len(s['heard']) + 1} ({', '.join(nm(i) for i in [s['from']] + list(s['heard']))}).")
        lines += ["", "Lines that carry it:"] + [
            f"- {when(c['tick'])} {nm(c['from'])} to {nm(c['to'])} (hand {c['hop']}): \"{c['text']}\"" for c in s["chain"]]
        if s["notes"]:
            lines += ["", "Notebook:"] + [f"- {when(x['tick'])} {nm(x['who'])}: {x['add']}" for x in s["notes"]]
        if s["acts"]:
            lines += ["", f"Acts toward {nm(s['about'])} by those who knew:"] + [
                f"- {when(x['tick'])} {nm(x['who'])} (hand {x['hop']}): {x['action']} ({'ok' if x['ok'] else 'failed'}: {x['why']})"
                for x in s["acts"]]
        if s["thoughts"]:
            later = [x for x in s["thoughts"] if x["tick"] // TICKS_PER_DAY > s["tick"] // TICKS_PER_DAY]
            lines += ["", f"Thoughts that name it: {len(s['thoughts'])} ({len(later)} on a later day)."] + [
                f"- {when(x['tick'])} {nm(x['who'])} then chose {x['action']}"
                + (f" toward {nm(x['target'])}" if isinstance(x["target"], int) else "")
                + (f", saying \"{x['say']}\"" if x["say"] else "") for x in later[:12]]
        if s["other"]:
            lines += ["", f"Names {nm(s['about'])}, other words ({len(s['other'])}; first 12):"] + [
                f"- {when(c['tick'])} {nm(c['from'])} to {nm(c['to'])}: \"{c['text']}\"" for c in s["other"][:12]]
        lines.append("")
    lines += ["## The village", ""] + [f"- {k.replace('_', ' ')}: {json.dumps(val)}" for k, val in v.items()]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--out", help="write the report here (default: RUN/report.md) and RUN/trace.json")
    args = ap.parse_args()
    t = trace(load(args.run))
    text = report(t)
    with open(args.out or os.path.join(args.run, "report.md"), "w") as f:
        f.write(text)
    with open(os.path.join(args.run, "trace.json"), "w") as f:
        json.dump(t, f, indent=1)
    print(text)


if __name__ == "__main__":
    main()
