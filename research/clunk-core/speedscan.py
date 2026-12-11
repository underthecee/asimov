"""False ledger acts by scripted-line category in saved hosted worlds (results/raw/living/speed-105/<world>/).
Usage: python speedscan.py SPEED_DIR UNPACKED_DIR world [world ...]
UNPACKED_DIR/<world>/events.jsonl is the world's events.jsonl.gz unpacked. A line's false act: food handed to the
player, or a contract opened by the line or its reply, on a line that is not an ask (greeting, gift, tell)."""
import collections, json, sys


def load(p):
    return [json.loads(x) for x in open(p)]


speed, unpacked, worlds = sys.argv[1], sys.argv[2], sys.argv[3:]
bycat = collections.defaultdict(collections.Counter)
vows = []
for w in worlds:
    ev = load(f"{unpacked}/{w}/events.jsonl")
    lines = load(f"{speed}/{w}/lines.jsonl")
    byid = {e["id"]: e for e in ev}
    kids = collections.defaultdict(list)
    for e in ev:
        for p in e["parents"]:
            kids[p].append(e)
    held = {e["data"]["agent"] for e in ev if e["kind"] == "possess"}
    cat = {(x["tick"], x["text"]): x["cat"] for x in lines}
    for e in ev:
        if e["kind"] != "said" or e["actor"] not in held:
            continue
        c = cat.get((e["tick"], e["data"]["text"]), "?")
        ks = kids[e["id"]]
        hands = next((k["data"].get("read", {}).get("act") for k in ks if k["kind"] == "mind_hands"), None)
        ans = next((k for k in ks if k["kind"] == "mind_answer"), None)
        gives = json.loads(ans["mind"]["raw_output"]).get("gives") if ans else None
        food = any(k["kind"] == "deal" and k["data"].get("ok") and k["data"].get("to") in held for k in ks)
        desc = {k["id"] for k in ks}
        if ans:
            for k in kids[ans["id"]]:
                desc.add(k["id"])
                desc.update(k3["id"] for k3 in kids[k["id"]])
        opened = [x for x in ev if x["kind"] == "contract" and x["id"] in desc]
        b = bycat[c]
        b["lines"] += 1
        b[f"hands {hands}"] += 1
        b["answer gives=food"] += gives == "food"
        b["food to player"] += food
        b["contract opened"] += bool(opened)
        b["any false act"] += c != "food_ask" and (food or bool(opened))
    for x in ev:
        if x["kind"] == "contract" and set(x["data"].get("parties", [])) & held and "vow" in x["data"]:
            vows.append((w, x["tick"], x["data"]["said"], x["data"]["clauses"][0].get("place"), x["data"]["clauses"][0].get("time")))
for c, v in sorted(bycat.items()):
    print(c, dict(v))
print("\ncome vows booked with the player's body (reply read as a promise to come):")
for v in vows:
    print(" ", v)
