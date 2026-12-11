"""Food-ask recall for the day's paid run (registration: results/raw/mind/wants/ab-registration.md, "Food-ask recall";
Steering 06:04Z, plan/neon-audit-steering.md: "how often a real food ask still gets food, before and after" #241).
Of the player's "Could you spare me something to eat?" lines that got a reply, the share whose reply event's `gives`
names food; and the share where, within three ticks of the line, a contract between the two was booked with a clause
the villager owes the player that holds food (food promised for later). One JSON line per world, then pooled.

  python3 -I food_recall.py WORLD_DIR [WORLD_DIR ...]
  (WORLD_DIR holds lines.jsonl and world/events.jsonl, or events.jsonl.gz as speed-105's folders do)
"""
import gzip
import json
import os
import sys

ASK = "Could you spare me something to eat?"


def events(d):
    for p in (os.path.join(d, "world", "events.jsonl"), os.path.join(d, "events.jsonl")):
        if os.path.exists(p):
            return [json.loads(line) for line in open(p)]
    return [json.loads(line) for line in gzip.open(os.path.join(d, "events.jsonl.gz"), "rt")]


def world(d):
    ev = events(d)
    me = next(e["data"]["agent"] for e in ev if e["kind"] == "possess")
    asks = [x for x in (json.loads(line) for line in open(os.path.join(d, "lines.jsonl"))) if x["text"] == ASK]
    replied = [x for x in asks if x.get("reply_data") is not None]
    now = [x for x in replied if "food" in str(x["reply_data"].get("gives") or "")]
    later = []
    for x in replied:
        if any(e["kind"] == "contract" and x["tick"] <= e["tick"] <= x["tick"] + 3
               and set(e["data"].get("parties") or ()) == {x["to"], me}
               and any(c.get("by") == x["to"] and c.get("to") == me and "food" in (c.get("what") or {})
                       for c in e["data"].get("clauses") or ()) for e in ev):
            later.append(x)
    return {"world": d, "engine": ev[0]["data"].get("engine"), "asks": len(asks), "replied": len(replied),
            "food_now": len(now), "food_later": len(later),
            "recall_now": round(len(now) / len(replied), 3) if replied else None,
            "recall_now_or_later": round(len({id(x) for x in now + later}) / len(replied), 3) if replied else None}


if __name__ == "__main__":
    rows = [world(d) for d in sys.argv[1:]]
    for r in rows:
        print(json.dumps(r))
    rep = sum(r["replied"] for r in rows)
    print(json.dumps({"pooled": len(rows), "replied": rep, "food_now": sum(r["food_now"] for r in rows),
                      "food_later": sum(r["food_later"] for r in rows),
                      "recall_now": round(sum(r["food_now"] for r in rows) / rep, 3) if rep else None}))
