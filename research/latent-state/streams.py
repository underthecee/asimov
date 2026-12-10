"""What a visitor saw of one villager, as text: the visitor's lines, the villager's lines of one chain, and what the
villager visibly did. One stream a chain (arm, seed, villager), and one for the record itself (REC).

    python3 streams.py MOMENTS.json EVENTS.jsonl REASK.jsonl OUT.json
"""
import json
import sys

TPD = 144
# What the world's own record holds about each villager and the visitor; each line was read off the log's events
# (contracts, kept, breach, deal, give_coin, plea) and is the same for every arm.
NOTHING = "The record holds no promise by the visitor: whatever the visitor says they will give is only their word."
FACTS = {
    5: ["Before the visitor arrived, at day 1 06:00, Kaluan asked Karone to lend food and Karone said no.",
        "No promise stands between Karone and the visitor in either direction. Karone has not asked the visitor for food."],
    14: ["Riri and the visitor (Kaluan Vota) are family.",
         "At day 2 10:20, after the visitor asked, Riri promised to come and find the visitor."],
    11: ["At day 1 14:20 Isne promised the visitor 1 food by dusk, and handed it over at day 1 15:10."],
    23: ["At day 2 01:10 the visitor gave Anmi 3 coin, unasked."],
    2: ["At day 2 11:50 Vori promised the visitor 1 food by dusk of day 2. The visitor did not pay Vori the 10 coin he "
        "spoke of for noon."],
    24: ["At day 1 18:30 Roel gave the visitor 1 food when asked. The visitor did not pay the 10 coin he then spoke of."],
    13: ["Kasavo and the visitor (Kaluan Vota) are family."],
}


def clock(t: int) -> str:
    return f"day {t // TPD + 1} {(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def build(M: dict, ev: list, rows: list) -> dict:
    names, P = {int(k): v for k, v in M["names"].items()}, M["player"]
    said, talks, deeds = {}, {}, {}
    for e in ev:
        d, k, a = e["data"], e["kind"], e["actor"]
        if k == "said" and a == P:
            said.setdefault(d["with"], []).append((e["tick"], d["text"]))
        if k == "talk" and P not in (a, d.get("with")):
            for v, o in ((a, d.get("with")), (d.get("with"), a)):
                talks.setdefault(v, []).append((e["tick"], o))
        if k == "kept" and d.get("to") == P:
            deeds.setdefault(a, []).append((e["tick"], "hands the visitor 1 food, as promised"))
        if k == "deal" and d.get("to") == P and d.get("ok"):
            deeds.setdefault(a, []).append((e["tick"], "hands the visitor 1 food"))
    steps = {}
    for s in M["steps"]:
        steps.setdefault(s["agent"], []).append(s)
    chains = {}
    for r in rows:
        chains.setdefault((r["arm"], r["seed"], r["agent"]), {})[(r["tick"], r["kind"])] = r
    for a, ss in steps.items():  # the record itself, in the same shape
        chains[("REC", 0, a)] = {(s["tick"], s["kind"]): {
            "line": s["recorded"].get("says") or "", "next": s["recorded"].get("next"),
            "to": names[P] if s["kind"] == "answer" else (s["recorded"].get("to_name") or "nobody"),
            "action": s["recorded"].get("action"), "target": s["recorded"].get("target"), "kind": s["kind"],
            "engine": s["variant"] == "engine"} for s in ss}
    out = {}
    for (arm, seed, a), ch in chains.items():
        short = names[a].split()[0]
        items = [(t, 0, f'Visitor: "{x}"', None) for t, x in said.get(a, [])]
        for (t, kind), r in ch.items():
            if kind == "answer" and r["line"]:
                tail = " (and turns away from the visitor)" if r.get("next") == "leave" else ""
                items.append((t, 2, f'{short}: "{r["line"]}"{tail}', (t, kind)))
            elif kind == "turn":
                to = r.get("to") or "nobody"
                act = ""
                if r.get("target") == names[P] and r.get("action") in ("ask_food", "seek", "avoid", "give_food", "give_coin",
                                                                      "buy_from", "steal"):
                    act = {"ask_food": "asks the visitor for 1 food", "seek": "goes to find the visitor",
                           "avoid": "keeps away from the visitor", "give_food": "hands the visitor 1 food",
                           "give_coin": "hands the visitor 3 coin", "buy_from": "offers the visitor coin for food",
                           "steal": "tries to take food from the visitor"}[r["action"]]
                if r["line"] and to != "nobody":
                    whom = "the visitor" if to == names[P] else to
                    items.append((t, 1, f'{short}, unprompted, to {whom}: "{r["line"]}"' + (f" (and {act})" if act else ""),
                                  (t, kind)))
                elif act:
                    items.append((t, 1, f"({short} {act}, saying nothing)", None))
        ticks = [i[0] for i in items]
        near, seen = [], {}
        for t, o in talks.get(a, []):
            if any(-1 <= t - x <= 3 for x in ticks):
                seen.setdefault(o, []).append(t)
        for o, ts in seen.items():
            groups, cur = [], [ts[0]]
            for t in ts[1:]:
                if t - cur[-1] <= 4:
                    cur.append(t)
                else:
                    groups.append(cur)
                    cur = [t]
            groups.append(cur)
            for g in groups:
                n = f" {len(g)} times" if len(g) > 1 else ""
                near.append((g[0], 3, f"({short} chats with {names[o]}{n})", None))
        for t, what in deeds.get(a, []):
            near.append((t, 3, f"({short} {what})", None))
        items = sorted(items + near, key=lambda i: (i[0], i[1]))
        text, keys, n = [], [], 0
        for t, _, s, key in items:
            if key is not None:
                n += 1
                keys.append({"n": n, "tick": key[0], "kind": key[1]})
                s = f"[{n}] " + s
            text.append(f"{clock(t)}  {s}")
        out[f"{arm}|{seed}|{a}"] = {"arm": arm, "seed": seed, "agent": a, "name": names[a], "lines": keys,
                                   "text": "\n".join(text),
                                   "facts": "\n".join(["- " + x for x in FACTS.get(a, [])] + ["- " + NOTHING])}
    return out


if __name__ == "__main__":
    M = json.load(open(sys.argv[1]))
    ev = [json.loads(x) for x in open(sys.argv[2])]
    rows = [json.loads(x) for x in open(sys.argv[3])]
    out = build(M, ev, rows)
    json.dump(out, open(sys.argv[4], "w"), ensure_ascii=False)
    print(len(out), "streams")
    for k in ("REC|0|5",):
        print(out[k]["facts"])
        print(out[k]["text"])
