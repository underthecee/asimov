"""A read of one live play world (research/living/play.py): python research/living/digest.py RUN_DIR

What the player said and was told, what the living villagers did on their own and hold about the player, call speed
by kind from runner.jsonl, and line-to-reply to the end of the answering tick (an upper bound: an early ack shows the
answer sooner). A star marks a living villager."""
import collections, json, statistics, sys
out = sys.argv[1]
ev = [json.loads(l) for l in open(out + "/events.jsonl") if l.strip()]
side = [json.loads(l) for l in open(out + "/runner.jsonl") if l.strip()]
g = ev[0]["data"]; pop = g["population"]
names = {a["id"]: a["name"] for a in pop["agents"]}
who = (pop.get("stakes", {}).get("living") or {}).get("who") or []
who = who if isinstance(who, list) else list(names)
nm = lambda i: (names.get(i, str(i)) + ("*" if i in who else "")) if i is not None else "-"
clock = lambda t: "d%d %02d:%02d" % (t // 144 + 1, (t % 144) // 6, (t % 6) * 10)
q = lambda xs, p: round(sorted(xs)[min(len(xs) - 1, int(len(xs) * p))], 2) if xs else None
bodies = [(e["tick"], e["data"].get("agent")) for e in ev if e["kind"] == "possess"]
print("WORLD", out, "events", len(ev), "last", clock(ev[-1]["tick"]), "living", [nm(i) for i in who])
print("BODIES", [(clock(t), nm(b)) for t, b in bodies])
print("SESSIONS", [(r["kind"], r.get("agent"), round(r["wall"] - side[0]["wall"])) for r in side if r["kind"] in ("inhabit", "leave", "close", "open")])
me = set(b for _, b in bodies)
by = {e["id"]: e for e in ev}
print("\nTRANSCRIPT (everything said by or to the player's body, and what was done to it)")
n = 0
for e in ev:
    k, d, a = e["kind"], e["data"], e["actor"]
    line = None
    if k == "said" and a in me: line = 'YOU -> %s: "%s"' % (nm(d.get("with")), d.get("text"))
    elif k == "reply" and d.get("with") in me: line = '%s answers: "%s"%s' % (nm(a), d.get("says"), " [apart]" if d.get("apart") else "")
    elif k == "spoke" and d.get("to") in me: line = '%s %s: "%s"' % (nm(a), "ANSWERS YOU (own turn)" if d.get("depth") else "WALKS UP UNPROMPTED", d.get("text"))
    elif k == "voiced" and d.get("to") in me: line = '%s tells you (relay): "%s"' % (nm(a), d.get("says"))
    elif k in ("deal", "contract", "kept", "breach", "missed", "mended", "offered", "came", "handback", "sleep", "wake") and (a in me or any(d.get(x) in me for x in ("with", "to", "from", "target")) or any(p in me for p in d.get("parties", []))):
        line = "[%s %s %s]" % (k, nm(a), json.dumps(d)[:150])
    elif k == "receipt" and a in me and not d.get("ok"): line = "[your %s failed: %s]" % (d.get("action"), d.get("why"))
    elif k == "receipt" and a not in me and d.get("ok") and (d.get("to") in me or d.get("target") in me) and d.get("action") in ("seek", "give_food", "give_coin", "ask_food", "buy_from", "steal"):
        line = "[%s does %s to you]" % (nm(a), d.get("action"))
    if line:
        n += 1
        if n <= 140: print(clock(e["tick"]), line[:420])
print("transcript lines", n)
sp = [e for e in ev if e["kind"] == "spoke"]
print("\nOWN LINES by living villagers:", len(sp), "of which opened unprompted", sum(1 for e in sp if not e["data"].get("depth")), "to the player", sum(1 for e in sp if e["data"]["to"] in me))
for e in [e for e in sp if not e["data"].get("depth") and e["data"]["to"] not in me][:10]:
    print("  ", clock(e["tick"]), nm(e["actor"]), "->", nm(e["data"]["to"]), ":", e["data"]["text"][:200])
print("\nWHAT THE LIVING HOLD ABOUT THE PLAYER")
for e in ev:
    if e["kind"] == "life":
        d = e["data"]; f = d.get("feeling"); w = d.get("wait")
        if f and f.get("about") in me: print("  ", clock(e["tick"]), nm(e["actor"]), "feels", f.get("feeling"), "| because", str(f.get("because"))[:160])
        if w and w.get("who") in me: print("  ", clock(e["tick"]), nm(e["actor"]), "waits to:", str(w.get("do"))[:160])
        for w in d.get("waits") or []:
            if w.get("who") in me: print("  ", clock(e["tick"]), nm(e["actor"]), "plans at dawn:", str(w.get("do"))[:160])
print("\nCALLS")
lat = collections.defaultdict(list); fin = collections.Counter()
for r in side:
    if r["kind"] == "calls":
        for c in r["calls"]:
            lat[c.get("kind")].append(c.get("latency_s") or 0); fin[c.get("finish_reason")] += 1
for k, v in sorted(lat.items(), key=lambda x: -len(x[1])): print("  %-11s n %4d  p50 %5.2f  p95 %5.2f  max %5.2f" % (k, len(v), q(v, .5), q(v, .95), max(v)))
print("  finish reasons", dict(fin))
steps = {r["tick"]: r for r in side if r["kind"] == "step"}
t0 = bodies[0][0] if bodies else 0
ws = [r["wall_s"] for t, r in steps.items() if t >= t0]
print("TICKS since you joined: n %d, tick work p50 %s s, p95 %s s, max %s s, over 10 s: %d" % (len(ws), q(ws, .5), q(ws, .95), max(ws) if ws else None, sum(1 for x in ws if x > 10)))
rec = {r["id"]: r["wall"] for r in side if r["kind"] == "received"}
app = {r["event"]: r["id"] for r in side if r["kind"] == "applied" and "event" in r}
ltr = []
said = [e for e in ev if e["kind"] == "said" and e["actor"] in me]
for s in said:
    iid = next((app[p] for p in [s["id"]] + s["parents"] if p in app), None)
    rep = next((e for e in ev if e["id"] > s["id"] and e["kind"] in ("reply", "spoke") and e["actor"] == s["data"].get("with") and (e["data"].get("with") in me or e["data"].get("to") in me) and e["tick"] - s["tick"] <= 6), None)
    if iid in rec and rep is not None and rep["tick"] in steps: ltr.append(round(steps[rep["tick"]]["wall"] - rec[iid], 1))
print("YOUR LINES", len(said), "answered", sum(1 for s in said if any(e["id"] > s["id"] and e["kind"] == "reply" and e["actor"] == s["data"].get("with") and e["data"].get("with") in me and e["tick"] - s["tick"] <= 6 for e in ev)), "| line-to-reply s (to the end of the answering tick):", sorted(ltr), "p50", q(ltr, .5), "p95", q(ltr, .95))
ref = collections.Counter()
for e in ev:
    if e["kind"] == "receipt" and not e["data"].get("ok") and e["parents"] and by.get(e["parents"][0], {}).get("kind") == "mind_turn": ref[(e["data"].get("action"), e["data"].get("why"))] += 1
print("TURN ACTS REFUSED", ref.most_common(8))
kinds = collections.Counter(e["kind"] for e in ev)
print("KINDS", {k: kinds[k] for k in ("mind_turn", "mind_appraise", "mind_dawn", "mind_answer", "mind_decide", "spoke", "said", "reply", "life", "trigger", "handback", "talk", "voiced")})
