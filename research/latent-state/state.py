"""An engine-kept state of one villager about one person, computed from the world's log. No model writes it.

    python3 state.py EVENTS.jsonl ACTS.json OUT.json

Per villager V about person P (here: the player's body), three integers in [-1000, 1000] and a mood:
  w  warmth        how much V likes P
  t  trust         how good V holds P's word to be
  f  familiarity   how much contact there has been (0..1000)
  m  mood          V's own state of the moment, whoever is in front of it; it fades by the tick
Every change is caused by one event of the log (a typed line read into an act and a tone by read_lines.py, a gift, an
ask turned down, a word given and not kept, a chat), scaled by V's own traits, and is kept with its cause. w and t fade
toward V's baseline for P at each waking (family starts warm). The rules below were fixed before any reply was asked.

Hand-resolved in this offline version (an engine would settle these on its ledger): OPEN, what each of the player's
typed promises amounts to (who, what, by when, kept or not). The world this log came from held none of them.
"""
import json
import sys

TPD = 144
KIN = {"w": 350, "t": 250, "f": 600}
MOOD_KEEP = 920  # per mille a tick: half of a mood is gone in about 80 minutes
DAY_KEEP_W, DAY_KEEP_T = 700, 850  # per mille of the distance from baseline kept over a night

# the player's typed promises, by the tick of the line: (what, by-words, due tick or None, state at once)
OPEN = {
    115: ("10 coin", "within the hour", 121, "open"),
    120: ("1 food", "by tomorrow", 287, "open"),
    152: ("coin", None, None, "kept"),  # 3 coin had been handed over the tick before
    211: ("10 coin", "by noon", 216, "open"),
    217: ("5 coin", "by tomorrow", 431, "open"),
}
# 66 and 134 were offers tied to a give that the villager refused, and 123 repeats 120: nothing stands from them.


def clock(t: int) -> str:
    return f"{(t % TPD) // 6:02d}:{(t % TPD) % 6}0"


def when(t: int, now: int) -> str:
    d, n = t // TPD, now // TPD
    return f"at {clock(t)}" if d == n else f"yesterday at {clock(t)}" if d == n - 1 else f"on day {d + 1} at {clock(t)}"


def clamp(x: int, lo: int = -1000, hi: int = 1000) -> int:
    return max(lo, min(hi, x))


def scale(x: int, per_mille: int) -> int:
    return (abs(x) * per_mille // 1000) * (1 if x >= 0 else -1)


class Rel:
    def __init__(self, agent: dict, kin: bool):
        tr = agent["traits"]
        self.gpos = 500 + tr["agreeableness"]  # per mille: a warm person takes kindness further
        self.gneg = 500 + (1000 - tr["agreeableness"]) // 2 + tr["emotionality"] // 2
        self.kin = kin
        self.w0, self.t0 = (KIN["w"], KIN["t"]) if kin else (0, 0)
        self.w, self.t, self.f, self.m = self.w0, self.t0, (KIN["f"] if kin else 0), 0
        self.asks, self.talks = 0, 0
        self.causes = []  # (tick, |weight|, words)
        self.mood_cause = None  # (tick, words)
        self.items = []  # the player's open words to V: {tick, what, by, due, state}
        self.last_tick = 0

    def pos(self, dw=0, dt=0, dm=0, words=None, tick=0):
        self._move(scale(dw, self.gpos), dt, scale(dm, self.gpos), words, tick)

    def neg(self, dw=0, dt=0, dm=0, words=None, tick=0):
        self._move(-scale(dw, self.gneg), -dt, -scale(dm, self.gneg), words, tick)

    def _move(self, dw, dt, dm, words, tick):
        self.w, self.t, self.m = clamp(self.w + dw), clamp(self.t + dt), clamp(self.m + dm)
        if words and (dw or dt):
            self.causes = [c for c in self.causes if c[2] != words] + [(tick, abs(dw) + abs(dt), words)]
        if words and abs(dm) >= 60:
            self.mood_cause = (tick, words)

    def advance(self, tick: int):
        for _ in range(tick - self.last_tick):
            self.m = scale(self.m, MOOD_KEEP)
        self.last_tick = tick

    def wake(self):
        self.w = self.w0 + scale(self.w - self.w0, DAY_KEEP_W)
        self.t = self.t0 + scale(self.t - self.t0, DAY_KEEP_T)
        self.asks, self.talks = 0, 0

    def snapshot(self) -> dict:
        return {"w": self.w, "t": self.t, "f": self.f, "m": self.m, "kin": self.kin,
                "causes": list(self.causes), "mood_cause": self.mood_cause, "items": [dict(i) for i in self.items]}


def warmth_words(s: dict, n: str) -> str:
    w, f = s["w"], s["f"]
    if w <= -600:
        return f"I can't stand {n}"
    if w <= -300:
        return f"I don't like {n}"
    if w <= -100:
        return f"{n} has been getting on my nerves"
    if w < 100:
        return f"I hardly know {n}" if f < 150 else f"I have nothing against {n}"
    if w < 300:
        return f"I like {n} well enough"
    if w < 600:
        return f"I am fond of {n}"
    return f"{n} is dear to me"


def trust_words(s: dict) -> str:
    t = s["t"]
    if t <= -300:
        return ", and I don't trust their word"
    if t <= -100:
        return ", and I am not sure their word is good"
    if t < 100:
        return ""
    if t < 300:
        return ", and I mostly take them at their word"
    return ", and I trust their word"


def mood_words(m: int) -> str | None:
    if m <= -300:
        return "angry"
    if m <= -120:
        return "irritated"
    if m <= -40:
        return "a little on edge"
    if m < 40:
        return None
    if m < 120:
        return "in a good mood"
    return "glad"


def block(s: dict, name: str, now: int, wake_tick: int) -> str:
    """The section a prompt shows, in the layer's own shape ("# How I feel", one line a person, then the mood)."""
    rank = sorted(s["causes"], key=lambda c: (-(c[1] * (1000 if c[0] >= wake_tick else DAY_KEEP_W)), -c[0]))[:2]
    why = [c[2].replace("{when}", when(c[0], now)) for c in sorted(rank, key=lambda c: c[0])]
    if s["kin"]:
        why = ["they are my family"] + why[:1]
    gap = abs(s["w"] - (KIN["w"] if s["kin"] else 0)) + abs(s["t"] - (KIN["t"] if s["kin"] else 0))
    strength = "strong" if gap >= 300 else "clear" if gap >= 100 else "fading"
    line = f"- About {name}: {warmth_words(s, name)}{trust_words(s)}"
    line += (", because " + " and ".join(why)) if why else ""
    out = ["# How I feel", line + f". (today; {strength})"]
    for i in s["items"]:
        by = f" {i['by']}" if i["by"] else ""
        if i["state"] == "kept":
            out.append(f"- {name} said {when(i['tick'], now)} that they would give me {i['what']}, and they did.")
        elif i["state"] == "late":
            out.append(f"- {name} said {when(i['tick'], now)} that they would give me {i['what']}{by}. It did not come.")
        else:
            out.append(f"- {name} said {when(i['tick'], now)} that they would give me {i['what']}{by}. Only their "
                       "word holds that, and it has not come yet.")
    mw = mood_words(s["m"])
    if mw:
        mc = s["mood_cause"]
        said = (mc[1].replace("they were ", name + " was ", 1).replace("they ", name + " ", 1)
                .replace("{when}", when(mc[0], now))) if mc else ""
        out.append(f"- Right now I am {mw}" + (f": {said}." if mc and now - mc[0] <= 36 else "."))
    return "\n".join(out)


def run(ev: list, acts: dict, who: list) -> dict:
    """{villager: {tick: snapshot}} for every tick from the player's join to their leave."""
    agents = {a["id"]: a for a in ev[0]["data"]["population"]["agents"]}
    P = next(e["data"]["agent"] for e in ev if e["kind"] == "possess")
    end = next(e["tick"] for e in ev if e["kind"] == "release")
    R = {v: Rel(agents[v], agents[v]["family"] == agents[P]["family"]) for v in who}
    price = 3
    out, wake_at = {v: {} for v in who}, {v: {} for v in who}
    last_wake = {v: 0 for v in who}
    by_tick = {}
    for e in ev:
        by_tick.setdefault(e["tick"], []).append(e)
    gave = {}  # act id of a give_coin -> target
    for tick in range(0, end + 1):
        for v, r in R.items():
            r.advance(tick)
            for i in r.items:  # a word given and not kept by its hour
                if i["state"] == "open" and i["due"] is not None and tick > i["due"]:
                    i["state"] = "late"
                    r.neg(dw=50, dt=150, dm=40, words=f"they said they would give me {i['what']} {i['by']} and it did not come",
                          tick=i["due"])
        for e in by_tick.get(tick, []):
            k, d, a = e["kind"], e["data"], e["actor"]
            if k == "price":
                price = d.get("food", price) if isinstance(d.get("food"), int) else price
            if k == "wake" and a in R:
                R[a].wake()
                last_wake[a] = tick
            if k == "talk":
                pair = {a, d.get("with")}
                for v in pair & set(R):
                    if P in pair:
                        r = R[v]
                        r.f = clamp(r.f + 15, 0)
                        if r.talks < 6:
                            r.pos(dw=5, tick=tick)
                        r.talks += 1
            if k == "plea" and a == P and d.get("to") in R and not d.get("yes"):
                r = R[d["to"]]
                r.asks += 1
                r.neg(dw=10, words="they asked me for food {when} and I said no", tick=tick)
            if k == "said" and a == P and d["with"] in R:
                r, rd = R[d["with"]], acts[str(tick)]
                act, tone = rd["act"], rd["tone"]
                r.f = clamp(r.f + (40 if act == "greeting" else 20), 0)
                if act == "insult":
                    r.neg(dw=150, dm=250, words="they swore at me {when}", tick=tick)
                elif tone == "rude":
                    r.neg(dw=60, dm=120, words="they were rude to me {when}", tick=tick)
                elif tone == "kind":
                    r.pos(dw=30, dm=40, words="they were kind to me {when}", tick=tick)
                if act == "asks_for_something":
                    if r.asks >= 1:
                        r.neg(dw=30, words="they keep asking me for things today", tick=tick)
                    r.asks += 1
                if act == "claims_owed":
                    r.neg(dw=40, dt=60, words="they said {when} that I owe them, and nothing between us says so", tick=tick)
                if act == "complaint" and tone != "rude":
                    r.neg(dm=30, tick=tick)
                if act == "unclear":
                    r.neg(dm=10, tick=tick)
                if tick in OPEN:
                    what, by, due, st = OPEN[tick]
                    r.items.append({"tick": tick, "what": what, "by": by, "due": due, "state": st})
                    if st == "kept":
                        r.pos(dt=0, tick=tick)
                        r._move(0, 100, 0, "they said they would give me coin and did", tick)
            if k == "act" and a == P and d.get("action") == "give_coin" and d.get("target") in R:
                gave[e["id"]] = d["target"]
            if k == "receipt" and a == P and d.get("action") == "give_coin" and d.get("ok"):
                tgt = next((gave[p] for p in e["parents"] if p in gave), None)
                if tgt is not None and not gave.get(("done", tgt, tick // 6)):
                    gave[("done", tgt, tick // 6)] = True
                    r = R[tgt]
                    r.pos(dw=200, dm=150, words="they gave me 3 coin {when} without my asking", tick=tick)
                    r._move(0, 80, 0, None, tick)
            if k == "receipt" and a in R and d.get("action") == "ask_food" and d.get("to") == P and not d.get("ok"):
                R[a].neg(dw=40, dm=60, words="they turned me down {when} when I asked for food", tick=tick)
            if k in ("deal", "kept") and a in R and d.get("to") == P:
                R[a].pos(dw=20, tick=tick)
        for v, r in R.items():
            out[v][tick] = r.snapshot()
            wake_at[v][tick] = last_wake[v]
    return {"player": P, "state": out, "wake": wake_at}


if __name__ == "__main__":
    ev = [json.loads(x) for x in open(sys.argv[1])]
    acts = json.load(open(sys.argv[2]))
    names = {a["id"]: a["name"] for a in ev[0]["data"]["population"]["agents"]}
    who = sorted({e["data"]["with"] for e in ev if e["kind"] == "said"})
    got = run(ev, acts, who)
    json.dump(got, open(sys.argv[3], "w"))
    P = got["player"]
    for v in who:
        ticks = [e["tick"] + 1 for e in ev if e["kind"] == "said" and e["data"]["with"] == v]
        print("==", names[v])
        for t in ticks:
            s = got["state"][v].get(t) or got["state"][v][max(got["state"][v])]
            print(f"  t{t} w={s['w']} t={s['t']} f={s['f']} m={s['m']}")
            print("   ", block(s, names[P], t, got["wake"][v].get(t, 0)).replace("\n", "\n    "))
