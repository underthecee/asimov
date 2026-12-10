"""mindstate: a research layer over living.py. Not for merge and it has no engine number (sim.py is untouched).

Built for the two live tests joon chose on 2026-12-10 15:35Z (results/raw/living/latent-state/read.md, section 9):
one stream per character against per-call prompts with the same engine-kept state, and what wakes a villager.
Each part is a key of the `living` stake, so an arm is a config and every arm writes the same log:

  feel     "engine": what a villager feels about each person is a small state the engine keeps and no model writes:
           warmth, trust and familiarity a person (integers), and a mood that fades by the tick. Events move it (a
           line said to it, read into an act and a tone by one soul-free call, kind `sense`; a gift; an ask turned
           down; a word kept, broken or made good; a chat), scaled by the villager's own traits, each kept with its
           cause. It is shown in every call as "# How I feel", with what the ledger holds open between the two.
           The layer's own feeling call (`appraise`) is not asked. "model" (default): the layer as it was.
  gate     1: an answer's standing sentences about food and debt ("you won't give them food. If they ask, tell them
           no." and its kin) are shown only where the line asks for something, offers something or claims a debt,
           by the `sense` reading. The hearing still reads the engine's own prompt.
  lock     1: no chance chat for a villager in an exchange (a line said to it or by it in the last LOCK_TICKS), and
           none with a body a player holds.
  mind     "stream": a living villager's answer and turn calls are one running chat: who it is, then what happened
           around it in order with its own earlier replies as its own turns, then now. "calls" (default): each call
           is its own prompt, as the engine and the layer build it.
  talk     1: a turn's menu has `talk`, which does nothing but say the turn's words. Without it a follow-up on coin
           borrowed the menu's one ask, ask_food (51 of 121 own turns in joon's play world).
  triggers "tension": the engine wakes a villager for the top open tension it can read off the ledger, its body and
           its day (a word broken to it by someone here or findable, its own word about to fall due with nothing to
           hand over, a gift or a slight it has not answered, a meal it cannot pay for), in place of moments the
           villager sets.

Private state is in a["life"]; every write a reading or an occasion causes is a `life` event.
"""
import json
import re

from . import llm
from .living import ATTEMPT, NOBODY, LifeMind, LifeStub, LivingSim
from .memory import prompt_hash, tokens
from .minds import MindReply, MindRequest, ReplayDivergence, ReplayMind
from .sim import ENGINE_VERSION, SAY_MAX, TICKS_PER_DAY, Sim, _quotable, offer_side

STATE_DEFAULTS = {"feel": "model", "gate": 0, "lock": 0, "mind": "calls", "talk": 0,
                  "max_sense": 40,   # line readings per villager and day
                  "window": 6000}    # mind "stream": characters of earlier turns kept in the chat
ATTEMPT["sense"] = 14  # how replay finds the reading (minds.mind_key)
SENSE_TOKENS = 40
LOCK_TICKS = 3
KIN = {"w": 350, "t": 250, "f": 600}
MOOD_KEEP = 920                      # per mille a tick: half of a mood is gone in about 80 minutes
DAY_KEEP_W, DAY_KEEP_T = 700, 850    # per mille of the distance from baseline kept over a night
CAUSES = 6
ACTS = ["greeting", "asks_for_something", "promise_or_offer", "claims_owed", "question", "complaint", "insult",
        "statement", "unclear"]
TONES = ["kind", "plain", "rude"]
ASKING = ("asks_for_something", "claims_owed", "promise_or_offer")
OWING = ["no", "yes"]
SENSE_SCHEMA = {"type": "object", "properties": {"act": {"type": "string", "enum": ACTS},
                                                 "tone": {"type": "string", "enum": TONES},
                                                 "owing": {"type": "string", "enum": OWING}},
                "required": ["act", "tone", "owing"], "additionalProperties": False}
SENSE_HEAD = ('Reply with JSON only: {"act":"' + "|".join(ACTS) + '","tone":"' + "|".join(TONES) + '","owing":"'
              + "|".join(OWING) + '"}\n'
              "One person in a village says a line to another. Read only the line.\n"
              "act is what the line mainly does: greeting (a hello, a name called out, small talk); asks_for_something "
              "(wants food, coin, a thing or a favour from the listener); promise_or_offer (the speaker says they will "
              "give, pay or do something, or that they have now done it); claims_owed (says the listener owes the "
              "speaker something or must hand it over); question (asks about the listener, the world, or how things "
              "stand between the two, also whether the speaker owes anything); complaint (objects to how the speaker is being "
              "treated); insult (swears at or insults the listener); statement (anything else that can be "
              "understood); unclear (cannot be understood).\n"
              "tone is how it is said to the listener: kind, plain or rude.\n"
              "owing is yes if the line is about a debt or a promise between the two (who owes what, whether a word "
              "was kept), and no if it is not.\n")
# The sentences an answer's "# Now" states whatever the line was (research/latent-state/arms.py's STANDING), in two
# kinds: on food and goods, shown only where the line asks, offers or claims; and the ledger's "nothing is owed",
# shown there and where the line is about a debt or a promise between the two (the reading's `owing`). What the
# ledger holds open ("X owes you 3 coin by dusk") is no standing sentence: it is always shown.
STANDING_GOODS = [re.compile(x) for x in (
    r"You have already made up your mind about [^:.]+ today: you won't give them food\. If they ask, tell them no\. ",
    r"(?<=\. )[A-Z][^.]* is not asking you for food, and you hand them nothing now\. ",
    r"Today you have given [^.]+ \d+ food and refused them \d+ times\. ",
    r"Nothing else changes hands in this talk(: no coin, and nothing later)?\. ",
    r"You can't give food now, as [^.]+\. ")]
STANDING_DEBT = [re.compile(x) for x in (
    r"No promise stands between you and them, so you owe them nothing\. ",
    r"(?<=\. )You owe [^.]+ nothing\. ",
    r"(?<=\. )[A-Z][^.]* owes you nothing\. ")]
SEP = "\n\n<<<{}>>>\n"
SEP_RX = re.compile(r"\n\n<<<(system|user|assistant)>>>\n")
STREAM_HOW = ("# How you act\n"
              "You are one person living in a village. This is your own life: what you want, and what you do about it, "
              "is up to you.\n"
              "Below, each message is what happened around you since you last spoke or acted, in order, and each of "
              "your replies is what you said and did then. The last message is now.\n"
              "Reply with JSON only, in the form the last message gives.\n"
              "You only know what is written here. What people tell you may be true or not.")
HEAD_SECTIONS = ("Core memories", "People I know", "What I believe", "Earlier")
REPLY_NOW = "How to reply now"
# what an occasion does to the one it lands on, about the one who did it: (warmth, trust, mood, words)
OCCASION_FEEL = {
    "gift": (200, 80, 150, "they gave me {detail} {when}"),
    "refused": (-40, 0, -60, "they turned me down {when} when I asked for food"),
    "let_down": (-50, -150, -40, "they promised me {detail} and it did not come"),
    "repaid": (40, 100, 60, "they handed me the {detail} they owed me {when}"),
    "came": (30, 80, 40, "they came to find me {when}, as they promised"),
    "came_late": (0, 40, 0, "they came to find me late {when}, making good their word"),
    "no_show": (-50, -150, -40, "they never came, though they promised me"),
    "robbed": (-300, -300, -300, "they robbed me {when}"),
    "rob_tried": (-200, -250, -150, "they tried to rob me {when}"),
}
OCCASION_MOOD = {"food_missing": -100, "fire": -200}


def new_state() -> dict:
    return {"rel": {}, "mood": {"m": 0, "tick": 0, "why": None}, "senses": 0, "sense_day": -1, "sense": None,
            "spoke_at": -99, "seen": [], "outs": [], "seq": 0, "raised": {}}


def _scale(x: int, per_mille: int) -> int:
    return (abs(x) * per_mille // 1000) * (1 if x >= 0 else -1)


def _clamp(x: int, lo: int = -1000, hi: int = 1000) -> int:
    return max(lo, min(hi, x))


def _clock(t: int) -> str:
    return f"{(t % TICKS_PER_DAY) // 6:02d}:{(t % TICKS_PER_DAY) % 6}0"


def _when(t: int, now: int) -> str:
    d, n = t // TICKS_PER_DAY, now // TICKS_PER_DAY
    return f"at {_clock(t)}" if d == n else f"yesterday at {_clock(t)}" if d == n - 1 else f"on day {d + 1} at {_clock(t)}"


def warmth_words(w: int, f: int, n: str) -> str:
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


def trust_words(t: int) -> str:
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


def sense_prompt(who: str, to: str, line: str) -> str:
    return SENSE_HEAD + f'{who} says to {to}: "{line}"'


def split(prompt: str) -> list:
    """[(header, body)]; body is None where a header has no line after it at all."""
    parts = prompt.split("\n\n# ")
    parts[0] = parts[0][2:] if parts[0].startswith("# ") else parts[0]
    out = []
    for x in parts:
        h, nl, b = x.partition("\n")
        out.append((h, b if nl else None))
    return out


def join(secs: list) -> str:
    return "\n\n".join(f"# {h}" if b is None else f"# {h}\n{b}" for h, b in secs)


def messages(prompt: str) -> list:
    """A stream prompt as the chat a server is sent; any other prompt is one user message."""
    parts = SEP_RX.split(prompt)
    if len(parts) == 1:
        return [{"role": "user", "content": prompt}]
    out = [{"role": "system", "content": parts[0]}]
    for role, text in zip(parts[1::2], parts[2::2]):
        out.append({"role": role, "content": text})
    return out


def unstream(prompt: str) -> str:
    """The engine's own form of a stream prompt's head and "# Now", for a hearing: the reply rules as the engine wrote
    them (kept whole in the last message) and the question. Everything a hearing leaves out is left out."""
    if not SEP_RX.search(prompt):
        return prompt
    last = SEP_RX.split(prompt)[-1]
    secs = dict(split(last))
    now = next(h for h in secs if h.startswith("Now ("))
    return join([("How you act", secs[REPLY_NOW]), (now, secs[now])])


# ---------------------------------------------------------------------- the layer
class StateSim(LivingSim):
    def __init__(self, seed: int, n_agents: int, mind, genesis: dict | None = None, expected: list | None = None,
                 order: str = "id", workers: int = 1, living: dict | None = None):
        if living is not None:
            living = {**STATE_DEFAULTS, **living}
        self._focus, self._main, self._own, self._reason = None, None, None, {}
        super().__init__(seed, n_agents, mind, genesis=genesis, expected=expected, order=order, workers=workers,
                         living=living)
        if self._life() is not None:
            for a in self.state["agents"]:
                a["life"].update(new_state())

    def _engine(self) -> bool:
        cfg = self._life()
        return cfg is not None and cfg.get("feel") == "engine"

    def _streams(self, a: dict) -> bool:
        cfg = self._life()
        return cfg is not None and cfg.get("mind") == "stream" and self._alive(a)

    # ------------------------------------------------------------------ the state, and what moves it
    def _kin(self, a: dict, other: int) -> bool:
        return other in self.state["families"][a["family"]]["members"]

    def _base(self, a: dict, other: int) -> tuple:
        return (KIN["w"], KIN["t"]) if self._kin(a, other) else (0, 0)

    def _about(self, a: dict, other: int) -> dict:
        r = a["life"]["rel"].get(str(other))
        if r is None:
            w, t = self._base(a, other)
            r = a["life"]["rel"][str(other)] = {"w": w, "t": t, "f": KIN["f"] if self._kin(a, other) else 0,
                                                "asks": 0, "talks": 0, "day": -1, "why": []}
        day = self.state["tick"] // TICKS_PER_DAY
        if r["day"] != day:
            r.update({"day": day, "asks": 0, "talks": 0})
        return r

    def _mood(self, a: dict) -> int:
        """The mood as it is now: what was left at its last write, faded by the ticks since."""
        md, m = a["life"]["mood"], a["life"]["mood"]["m"]
        for _ in range(min(200, self.state["tick"] - md["tick"])):
            if m == 0:
                break
            m = _scale(m, MOOD_KEEP)
        return m

    def _feel(self, a: dict, who, parent, dw: int = 0, dt: int = 0, df: int = 0, dm: int = 0, why: str | None = None,
              log: bool = True):
        """One event's mark on `a`: on what it feels about `who` (warmth and mood scaled by its own nature) and on its
        mood. `who` None: the mood alone. Kept with its cause; a `life` event carries it unless `log` is False (a
        chance chat, whose own event is the cause)."""
        tr, tick, lf = a["traits"], self.state["tick"], a["life"]
        gpos = 500 + tr["agreeableness"]  # per mille: a warm person takes kindness further
        gneg = 500 + (1000 - tr["agreeableness"]) // 2 + tr["emotionality"] // 2
        dw, dm = (_scale(x, gpos if x >= 0 else gneg) for x in (dw, dm))
        if who is not None:
            r = self._about(a, who)
            r["w"], r["t"], r["f"] = _clamp(r["w"] + dw), _clamp(r["t"] + dt), _clamp(r["f"] + df, 0)
            if why and (dw or dt):
                r["why"] = ([c for c in r["why"] if c["text"] != why] + [{"tick": tick, "wt": abs(dw) + abs(dt),
                                                                           "text": why}])[-CAUSES:]
        if dm:
            lf["mood"] = {"m": _clamp(self._mood(a) + dm), "tick": tick,
                          "why": {"tick": tick, "text": why, "who": who} if why and abs(dm) >= 60 else
                          lf["mood"]["why"]}
        if log and (dw or dt or dm or df):
            self._emit("life", "rule", a["id"], {"feel": {"about": who, "w": dw, "t": dt, "f": df, "m": dm,
                                                           **({"why": why} if why else {})}},
                       [parent] if parent is not None else [])

    def _wake(self, a: dict, occupancy: dict):
        """A new day: warmth and trust fade toward what they were to begin with (family starts warm)."""
        if self._engine() and "life" in a:
            n = 0
            for k, r in a["life"]["rel"].items():
                w0, t0 = self._base(a, int(k))
                w, t = w0 + _scale(r["w"] - w0, DAY_KEEP_W), t0 + _scale(r["t"] - t0, DAY_KEEP_T)
                n += (w, t) != (r["w"], r["t"])
                r["w"], r["t"] = w, t
            if n:
                self._emit("life", "rule", a["id"], {"rested": n}, [])
        super()._wake(a, occupancy)

    def _occasion(self, a, why, salience, who=None, event=None, detail=""):
        if not self._engine():
            return super()._occasion(a, why, salience, who, event, detail)
        if "life" in a and self._alive(a):
            now = self.state["tick"]
            if why in OCCASION_FEEL and who is not None and who != a["id"]:
                dw, dt, dm, words = OCCASION_FEEL[why]
                self._feel(a, who, event, dw, dt, 0, dm, words.format(detail=detail or "what", when=_when(now, now)))
                if why == "gift":  # kept for the tension "something it has not answered" (the `life` event above)
                    self._about(a, who)["open"] = {"tick": now, "kind": "thanks", "event": event,
                                                   "text": f"gave you {detail or 'something'}"}
            elif why in OCCASION_MOOD:
                self._feel(a, None, event, dm=OCCASION_MOOD[why])
        Sim._occasion(self, a, why, salience, who, event, detail)  # the layer's own inbox is for its feeling call

    def _emit(self, kind, origin, actor, data, parents=(), mind=None) -> int:
        eid = super()._emit(kind, origin, actor, data, parents, mind)
        cfg = self.state.get("stakes", {}).get("living")
        if cfg is None or cfg.get("feel") != "engine" and not cfg.get("lock"):
            return eid
        agents, tick = self.state["agents"], self.state["tick"]
        if kind in ("said", "spoke", "reply"):
            to = data.get("to") if kind == "spoke" else data.get("with")
            for i in (actor, to):
                if isinstance(i, int) and 0 <= i < len(agents) and "life" in agents[i]:
                    agents[i]["life"]["spoke_at"] = tick
            if kind != "said" and isinstance(to, int) and "life" in agents[actor] and self._alive(agents[actor]) \
                    and cfg.get("feel") == "engine":
                self._about(agents[actor], to)["spoke"] = tick  # when it last spoke to them (the event is the record)
        if cfg.get("feel") != "engine":
            return eid
        if kind == "talk":  # a chat: a little familiarity each time, a little warmth the first few of a day
            for x, y in ((actor, data.get("with")), (data.get("with"), actor)):
                if isinstance(x, int) and isinstance(y, int) and "life" in agents[x] and self._alive(agents[x]):
                    r = self._about(agents[x], y)
                    self._feel(agents[x], y, eid, dw=5 if r["talks"] < 6 else 0, df=15, log=False)
                    r["talks"] += 1
        elif kind in ("deal", "kept") and data.get("ok", True) and isinstance(data.get("to"), int):
            giver = agents[data["from"]] if kind == "deal" and isinstance(data.get("from"), int) else agents[actor]
            if "life" in giver and self._alive(giver) and data["to"] != giver["id"]:
                self._feel(giver, data["to"], eid, dw=20, log=False)  # one warms a little to whom one gives
        return eid

    # ------------------------------------------------------------------ the reading of a line
    def _sense_req(self, a: dict, attempt: int):
        """The reading of the last line in a villager's inbox, as a request: (request, the line's item, tokens). A line
        is said while a tick's replies apply (a player's line too: Sim._player_deliberate) and its answer is asked
        for the tick after, so the reading, asked in the layer's round at the end of the line's own tick, is in
        place before the answer's prompt is built."""
        lf, cfg, agents, tick = a["life"], self._life(), self.state["agents"], self.state["tick"]
        items, lf["inbox"] = lf["inbox"], []
        if lf["sense_day"] != tick // TICKS_PER_DAY:
            lf["sense_day"], lf["senses"] = tick // TICKS_PER_DAY, 0
        items = [i for i in items if i["event"] is not None and i["who"] is not None
                 and self.events[i["event"]].kind in ("said", "spoke")]
        if not items or lf["senses"] >= cfg["max_sense"]:
            return None
        it = items[-1]  # one line lands on a listener a tick from a player; of a villager's too, the last is read
        lf["senses"] += 1
        line = _quotable(" ".join(str(self.events[it["event"]].data["text"]).split()), 240)
        prompt = sense_prompt(agents[it["who"]]["name"], a["name"], line)
        view = {"role": a["role"], "traits": json.loads(json.dumps(a["traits"])),
                "sense": {"who": it["who"], "event": it["event"], "line": line}}
        return MindRequest("sense", a["id"], tick, prompt, prompt_hash(prompt), view, attempt=attempt), it, tokens(prompt)

    def _appraise_file(self, a: dict):
        if not self._engine():
            return super()._appraise_file(a)
        got = self._sense_req(a, ATTEMPT["sense"])
        if got is not None:
            req, it, n = got
            self.lives.append((a["id"], "sense", req, [it["event"]], n,
                               lambda eid, out, a=a, it=it: self._sense_apply(a, eid, out, it)))

    def _sense_apply(self, a: dict, eid: int, out: dict | None, it: dict):
        out = out or {}
        act, tone = out.get("act"), out.get("tone")
        if act not in ACTS or tone not in TONES:
            return  # a failed reading moves nothing
        who, lf, now = it["who"], a["life"], self.state["tick"]
        owing = int(out.get("owing") == "yes")
        lf["sense"] = {"event": it["event"], "who": who, "detail": _quotable(self.events[it["event"]].data["text"], SAY_MAX),
                       "act": act, "tone": tone, "owing": owing}
        r, when = self._about(a, who), _when(now, now)
        self._emit("life", "rule", a["id"], {"sense": {"of": it["event"], "act": act, "tone": tone, "owing": owing}}, [eid])
        self._feel(a, who, eid, df=40 if act == "greeting" else 20)
        if act == "insult":
            self._feel(a, who, eid, dw=-150, dm=-250, why=f"they swore at me {when}")
        elif tone == "rude":
            self._feel(a, who, eid, dw=-60, dm=-120, why=f"they were rude to me {when}")
        if act == "insult" or tone == "rude":  # kept for the tension "something it has not answered"
            r["open"] = {"tick": now, "kind": "slight", "event": it["event"],
                         "text": "swore at you" if act == "insult" else "was rude to you"}
        elif tone == "kind":
            self._feel(a, who, eid, dw=30, dm=40, why=f"they were kind to me {when}")
        if act == "asks_for_something":
            if r["asks"] >= 1:
                self._feel(a, who, eid, dw=-30, why="they keep asking me for things today")
            r["asks"] += 1
        if act == "claims_owed" and not self._ledger_holds(a["id"], who):
            self._feel(a, who, eid, dw=-40, dt=-60, why=f"they said {when} that I owe them, and nothing between us says so")
        if act == "complaint" and tone != "rude":
            self._feel(a, None, eid, dm=-30)
        if act == "unclear":
            self._feel(a, None, eid, dm=-10)

    def _ledger_holds(self, by: int, to: int) -> bool:
        """Whether the ledger holds something `by` owes `to`: an open clause, or a word broken and not made good."""
        if self._contract_params() is None:
            return False
        return bool(self._owed(by, to)) or bool(self._unmended(by, to))

    # ------------------------------------------------------------------ what a call is shown
    def _ledger_lines(self, a: dict, o: dict) -> list:
        if self._contract_params() is None:
            return []
        n = o["name"]
        out = [f"- {n} owes me {x}." for x in self._owed_said(o["id"], a["id"])]
        out += [f"- I owe {n} {x}." for x in self._owed_said(a["id"], o["id"])]
        for by, to, line in ((o, a, f"- {n} promised me {{}} and has not handed it over."),
                             (a, o, f"- I promised {n} {{}} and have not handed it over.")):
            for bid in self._unmended(by["id"], to["id"])[-2:]:
                owed = self.events[bid].data.get("owed")
                out.append(line.format(offer_side(owed)) if owed else
                           (f"- {n} promised to come and find me, and did not." if by is o else
                            f"- I promised to come and find {n}, and did not."))
        return out

    def _notable(self, a: dict, other: int) -> int:
        r = a["life"]["rel"].get(str(other))
        if r is None:
            return 0
        w0, t0 = self._base(a, other)
        return abs(r["w"] - w0) + abs(r["t"] - t0)

    def _focus_ids(self, a: dict, main, present) -> list:
        """Whom the block speaks of: the one the call is about, then up to two more who are here and matter."""
        rest = sorted((i for i in present if i != main and i != a["id"]
                       and (self._notable(a, i) >= 100 or self._ledger_holds(a["id"], i) or self._ledger_holds(i, a["id"]))),
                      key=lambda i: (-self._notable(a, i), i))[:2]
        self._main = main if main is not None and main != a["id"] else None
        return ([main] if self._main is not None else []) + rest

    def _feel_block(self, a: dict) -> str:
        agents, now, lf = self.state["agents"], self.state["tick"], a["life"]
        wake = a.get("wake_tick") or 0
        lines = []
        for n, i in enumerate(self._focus or []):
            o, r = agents[i], self._about(a, i)
            rank = sorted(r["why"], key=lambda c: (-(c["wt"] * (1000 if c["tick"] >= wake else DAY_KEEP_W)), -c["tick"]))[:2]
            why = [c["text"] for c in sorted(rank, key=lambda c: c["tick"])]
            if self._kin(a, i):
                why = ["they are my family"] + why[:1]
            ledger = self._ledger_lines(a, o)
            if n and not why and not ledger:
                continue
            lines.append(f"- About {o['name']}: {warmth_words(r['w'], r['f'], o['name'])}{trust_words(r['t'])}"
                         + ((", because " + " and ".join(why)) if why else "") + ".")
            # the ledger's word on the two, always, for the one the call is about: where nothing is open it says so,
            # plainly (the outside review, 2026-12-10: a flat anchor in place of the answer's "so you owe them nothing")
            lines += ledger or ([f"- Nothing is owed between {o['name']} and me."]
                                if not n and i == self._main and self._contract_params() is not None else [])
        mw = mood_words(self._mood(a))
        if mw:
            mc = lf["mood"]["why"]
            said = ""
            if mc and mc.get("text") and now - mc["tick"] <= 36:
                name = agents[mc["who"]]["name"] if mc.get("who") is not None else "someone"
                said = mc["text"].replace("they were ", name + " was ", 1).replace("they ", name + " ", 1)
            lines.append(f"- Right now I am {mw}" + (f": {said}." if said else "."))
        return "\n".join(["# How I feel"] + lines) if lines else ""

    def _life_block(self, a: dict, query: str = "", skip=(), private: bool = False) -> str:
        rest = super()._life_block(a, query, skip, private)  # in an engine world the layer keeps no feelings of its own
        if not self._engine():
            return rest
        feel = self._feel_block(a)
        return "\n\n".join(x for x in (feel, rest) if x)

    def _decide_prompt(self, t: dict, sp: dict, move: str, price, facts: list) -> tuple[str, dict]:
        self._focus, self._main = [sp["id"]], sp["id"]
        try:
            return super()._decide_prompt(t, sp, move, price, facts)
        finally:
            self._focus = self._main = None

    def _wrap(self, a: dict, req: MindRequest) -> int:
        cfg = self._life()
        occ = req.view.get("occasion") or {}
        self._focus = self._focus_ids(a, occ.get("who"), [p["id"] for p in req.view.get("present", [])]) \
            if self._engine() else None
        try:
            n = super()._wrap(a, req)
        finally:
            self._focus = None
        if req.kind != "answer":
            return n
        if req.hear is None and (cfg.get("gate") or self._streams(a)):
            req.hear = req.prompt  # the hearing reads the engine's own prompt, whatever the words are asked on
        edits = []
        sense = a["life"].get("sense")
        # the reading of this very line (an offer is no line: it has no reading, and its answer's prompt is whole)
        if cfg.get("gate") and sense is not None and (sense["who"], sense["detail"]) == (occ.get("who"), occ.get("detail")) \
                and sense["act"] not in ASKING:
            edits.append(lambda p, debt=not sense["owing"]: self._ungated(p, debt))
        if self._streams(a):
            name = self.state["agents"][occ["who"]]["name"] if occ.get("who") is not None else "Someone"
            self._asked(a, f"{name} is waiting for your answer.")
            edits.append(lambda p, a=a: self._stream_form(a, p))
        if edits:
            def edit(p):
                for f in edits:
                    p = f(p)
                return p
            req.prompt = edit(req.prompt)
            req.prompt_hash = prompt_hash(req.prompt)
            if req.told:
                req.told = {g: edit(p) for g, p in req.told.items()}
            if req.owe is not None:
                if "prompt" in req.owe:
                    req.owe["prompt"] = edit(req.owe["prompt"])
                if "told" in req.owe:
                    req.owe["told"] = {g: edit(p) for g, p in req.owe["told"].items()}
        return n

    @staticmethod
    def _ungated(prompt: str, debt: bool = True) -> str:
        i = prompt.rfind("\n\n# Now (")
        head, now = (prompt[:i], prompt[i:]) if i >= 0 else ("", prompt)
        for rx in STANDING_GOODS + (STANDING_DEBT if debt else []):
            now = rx.sub("", now)
        return head + now

    def _asked(self, a: dict, ask: str):
        """A stream call is being built: its place in the villager's chat is taken now, so what happens while the
        tick's replies apply (a line said to it this very tick) comes after its reply there, as it did."""
        a["life"]["seq"] += 1
        self._reason[a["id"]] = (ask, a["life"]["seq"])

    def _file(self, a: dict, kind: str, view: dict, situation: str, parents, apply, query: str = ""):
        lf = view.get("life", {})
        present = [p["id"] for p in view.get("present", [])]
        self._focus = self._focus_ids(a, lf.get("who"), present) if self._engine() else None
        try:
            req, parents, n, apply = super()._file(a, kind, view, situation, parents, apply, query)
        finally:
            self._focus = None
        if kind == "turn" and self._streams(a):
            m = re.search(r"\nWhy it is your turn: (.*)\.\nYour action happens now\.", situation, re.S)
            self._asked(a, "It is your turn: " + (m.group(1) if m else "you may act") + ".")
            req.prompt = self._stream_form(a, req.prompt)
            req.prompt_hash = prompt_hash(req.prompt)
        return req, parents, n, apply

    # ------------------------------------------------------------------ mind "stream": one chat a villager
    def _note(self, aid: int, text: str):
        super()._note(aid, text)
        a = self.state["agents"][aid]
        if "life" not in a or not self._streams(a):
            return
        if self._own == (aid, self.state["tick"]) and text.startswith(("I told ", "I said to ")):
            return  # its own words of this reply: they are in the chat as its own turn
        lf = a["life"]
        lf["seq"] += 1
        lf["seen"] = (lf["seen"] + [{"n": lf["seq"], "tick": self.state["tick"], "text": text}])[-80:]

    def _keep_out(self, a: dict, kind: str, out: dict | None, keys: tuple):
        ask, n = self._reason.pop(a["id"], ("", None))
        if n is None or not self._streams(a) or not isinstance(out, dict):
            return  # no words came back (a failed call): the chat keeps no turn for it
        lf = a["life"]
        kept = {k: out[k] for k in keys if k in out}
        lf["outs"] = (lf["outs"] + [{"n": n, "tick": self.state["tick"], "kind": kind, "ask": ask, "out": kept}])[-24:]

    def _answer_line(self, a: dict, occ: dict, eid: int, out: dict | None):
        self._keep_out(a, "answer", out, ("says", "tell", "next"))
        self._own = (a["id"], self.state["tick"])
        try:
            return super()._answer_line(a, occ, eid, out)
        finally:
            self._own = None

    def _turn_apply(self, a: dict, eid: int, out: dict | None, ctx: dict):
        o = out if isinstance(out, dict) else {}
        quiet = not (isinstance(o.get("say"), str) and o["say"].strip() and o.get("say_to") in ctx["say_to"]) \
            and o.get("action") in ("wait", "talk", None)
        # a turn in which it neither spoke nor did anything is no turn of the chat: shown back, its own silence is
        # what it would copy (the re-ask's running-context arms went quiet on their own turns; the outside review)
        self._keep_out(a, "turn", None if quiet else out,
                       ("thought", "say_to", "say", "action", "target", "wait_for", "wait_who", "wait_do"))
        self._own = (a["id"], self.state["tick"])
        try:
            return super()._turn_apply(a, eid, out, ctx)
        finally:
            self._own = None

    def _seen_lines(self, seen: list) -> str:
        day = self.state["tick"] // TICKS_PER_DAY
        return "\n".join(f"- {_clock(x['tick'])} {x['text']}" if x["tick"] // TICKS_PER_DAY == day
                         else f"- day {x['tick'] // TICKS_PER_DAY + 1} {_clock(x['tick'])} {x['text']}" for x in seen)

    def _stream_form(self, a: dict, prompt: str) -> str:
        """The engine's prompt for this call as the last message of the villager's one chat. The head keeps who it is
        and what it holds for long; its day ("# Today") is the chat itself: what it saw, in order, and its own
        earlier replies as its own turns; the last message is what is new, what it feels and waits for, the reply's
        rules as the engine wrote them, and the question."""
        cfg, lf, now = self._life(), a["life"], self.state["tick"]
        secs = split(prompt)
        how = secs[0][1]
        head = [s for s in secs[1:3]] + [s for s in secs[3:] if s[0] in HEAD_SECTIONS]
        last = [s for s in secs[3:] if s[0] not in HEAD_SECTIONS and s[0] != "Today"]
        outs, size = [], 0
        for o in reversed(lf["outs"]):
            size += len(json.dumps(o["out"])) + len(o["ask"]) + 40
            if size > cfg["window"]:
                break
            outs.insert(0, o)
        seen = [dict(s) for s in lf["seen"]]
        # today's own notes the stream has no reply for are not lost: all the chat lacks is the notes' clock times
        parts, floor = [], 0
        for i, o in enumerate(outs):
            before = [s for s in seen if floor < s["n"] < o["n"]]
            if i == 0:
                before = [s for s in seen if s["n"] < o["n"]][-40:]
            text = (self._seen_lines(before) + "\n" if before else "") + f"{_clock(o['tick'])}. {o['ask']}"
            parts.append(SEP.format("user") + text)
            parts.append(SEP.format("assistant") + json.dumps(o["out"]))
            floor = o["n"]
        new = [s for s in seen if s["n"] > floor][-40:]
        now_i = next(i for i, s in enumerate(last) if s[0].startswith("Now ("))
        tail = ([("Since then", self._seen_lines(new))] if new else []) + last[:now_i] + [(REPLY_NOW, how)] + last[now_i:]
        return STREAM_HOW + "\n\n" + join(head) + "".join(parts) + SEP.format("user") + join(tail)

    # ------------------------------------------------------------------ lock: one writer for a body in an exchange
    def _talk_pairs(self):
        cfg = self._life()
        if cfg is None or not cfg.get("lock"):
            return super()._talk_pairs()
        tick, held = self.state["tick"], self.state.get("player", {}).get("agent")
        hidden = []
        for a in self.state["agents"]:
            busy = a["id"] == held or ("life" in a and tick - a["life"].get("spoke_at", -99) <= LOCK_TICKS)
            if busy and a["place"] is not None:
                hidden.append((a, a["place"]))
                a["place"] = None  # out of the draw for this tick only; nothing reads it before it is put back
        try:
            return super()._talk_pairs()
        finally:
            for a, place in hidden:
                a["place"] = place

    # ------------------------------------------------------------------ triggers "tension"
    def _tension(self, a: dict, occupancy: dict) -> dict | None:
        """What the engine wakes this villager for now, read off the ledger, its body and its day, the most pressing
        first: someone here broke their word to it or is late with what they owe it; its own word to someone here falls
        due within three hours and it does not hold what it owes; someone here gave it something or was rude to it today
        and it has not spoken to them since; it is hungry with no food and not the coin for a meal, or holds fewer meals
        than it will eat before bed and not the coin to buy the rest (the outside review's "pre-dusk shortfall"); then the first two again for
        someone who is not here, whom it could go and find when nothing else holds it. One tension is raised at most
        every 18 ticks."""
        agents, tick, lf = self.state["agents"], self.state["tick"], a["life"]
        on = self._contract_params() is not None
        idle = not (a["activity"] == "work" or a["override"] is not None or a["intent"] is not None)
        cands = []
        for o in agents:
            if o["id"] == a["id"] or o["asleep"]:
                continue
            n, here = o["name"], self._near(a, o)
            if not here and not idle:
                continue
            where = f", and {n} is here with you" if here else f". {n} is not here; you could go and find them"
            if on:
                broken = self._unmended(o["id"], a["id"])
                late = [(r, i) for r, i in self._owed(o["id"], a["id"])
                        if r["clauses"][i]["due"] < tick and r["clauses"][i]["kind"] != "come"]
                if broken or late:
                    owed = self.events[broken[-1]].data.get("owed") if broken else late[0][0]["clauses"][late[0][1]]["what"]
                    said = (f"{n} promised you {offer_side(owed)} and has not handed it over" if owed
                            else f"{n} promised to come and find you, and did not")
                    cands.append((0 if here else 4, o["id"], f"owed:{o['id']}", o["id"], said + where,
                                  [broken[-1]] if broken else [late[0][0]["id"]]))
                mine = [(r, i) for r, i in self._owed(a["id"], o["id"])
                        if r["clauses"][i]["kind"] != "come" and 0 <= r["clauses"][i]["due"] - tick <= 18
                        and not self._has(a, r["clauses"][i]["what"])]
                if mine:
                    c = mine[0][0]["clauses"][mine[0][1]]
                    cands.append((1 if here else 5, o["id"], f"owing:{o['id']}", o["id"],
                                  f"you owe {n} {offer_side(c['what'])} {self._plan_x(c, True)}, and you do not have it"
                                  + where, [mine[0][0]["id"]]))
            r = lf["rel"].get(str(o["id"]))
            op = r.get("open") if r else None
            if here and op and op["tick"] > r.get("spoke", -1) and tick - op["tick"] <= TICKS_PER_DAY:
                cands.append((2, o["id"], f"{op['kind']}:{o['id']}", o["id"],
                              f"{n} {op['text']} {_when(op['tick'], tick)} and you have not spoken to them since, "
                              f"and {n} is here with you", [op["event"]]))
        if a["needs"]["hunger"] >= 600 and a["inv"]["food"] == 0 and a["inv"]["coin"] < self._price():
            cands.append((3, a["id"], "hungry", None, "you are hungry, and you have no food and not the coin for a meal", []))
        # a shortfall before bed it cannot buy its way out of: the plea rule's own count of meals (_between_ask), and
        # the coin for the ones it lacks. A shortfall the market trip of its day covers is no tension.
        meals = self._meals_left_today(a)
        lack = meals - a["inv"]["food"]
        if lack > 0 and a["inv"]["coin"] < self._price() * lack and not (a["needs"]["hunger"] >= 600 and a["inv"]["food"] == 0):
            cands.append((3, a["id"], "short", None, f"you have {a['inv']['food']} food and {a['inv']['coin']} coin, you will "
                          f"want {meals} meal{'s' if meals != 1 else ''} before you sleep, and food costs {self._price()} "
                          "coin", []))
        for _, _, key, who, text, parents in sorted(cands, key=lambda c: c[:3]):
            if tick - lf["raised"].get(key, -999) >= 18:
                lf["raised"][key] = tick
                return {"who": who, "do": text, "parents": [x for x in parents if x is not None], "key": key.split(":")[0]}
        return None


# ---------------------------------------------------------------------- minds
_layer_schema_for = llm.schema_for  # living's, which already stands in for the engine's


def schema_for(req: MindRequest) -> dict:
    return SENSE_SCHEMA if req.kind == "sense" else _layer_schema_for(req)


llm.schema_for = schema_for


class StreamHearer(llm.Hearer):
    """The hearing of a typed ask, in a world whose answers may be gated or asked as a stream: it reads the engine's
    own prompt for the line (the request's `hear`, kept by StateMind for the calls a reading makes in its place), as
    in any world; failing that, the engine's head and "# Now" out of the stream."""

    def __call__(self, req: MindRequest) -> tuple:
        try:
            src = req.hear if req.hear is not None else getattr(self.client._tl, "hear", None) or unstream(req.prompt)
            prompt = llm.hear_prompt(src)
            reply = self.client.decide(MindRequest("hear", req.agent_id, req.tick, prompt, prompt_hash(prompt),
                                                   {"gives": list(req.view["gives"])}))
            if reply.finish_reason == "error":
                return None, {"model": reply.model, **reply.sampling}
            out = json.loads(reply.raw_output)
            gives = out.get("gives") if isinstance(out, dict) else None
            return (gives if isinstance(gives, str) else None), {"model": reply.model, **reply.sampling}
        except (RuntimeError, ValueError, RecursionError) as e:
            return None, {"model": self.model, "error": f"{type(e).__name__}: {str(e)[:120]}"}


class StateMind(LifeMind):
    """The model client for a mindstate world: the line reading is asked cold and short, and a stream prompt is sent as
    the chat it is."""

    def body(self, req: MindRequest) -> dict:
        b = super().body(req)
        if req.kind == "sense":
            b["temperature"], b["max_tokens"] = 0, SENSE_TOKENS
        b["messages"] = messages(req.prompt)
        return b

    def _decide(self, req: MindRequest) -> MindReply:
        if req.kind != "answer" or req.hear is None:
            return super()._decide(req)
        self._tl.hear = req.hear  # an owe reading asks the answer again as a request of its own, which carries none
        try:
            return super()._decide(req)
        finally:
            self._tl.hear = None


class StateStub(LifeStub):
    """Tier 0: the line reading by rule and a turn the engine woke it for, for the harness's own tests. Not a mind."""

    def decide(self, req: MindRequest) -> MindReply:
        if req.kind == "turn" and req.view["life"].get("owes"):  # someone here it owes: it hands that over
            who = req.view["life"]["owes"][0]
            return MindReply(json.dumps({"thought": "owing", "say_to": who if who in req.view["life"]["say_to"] else NOBODY,
                                         "say": "Here is what I owe you.", "action": "settle", "target": who},
                                        sort_keys=True), self.model, {"temperature": 0}, "stop")
        if req.kind == "turn" and req.view["life"].get("why") == "tension":
            lf = req.view["life"]
            people = self.names(req, lf.get("who"))
            out = {"thought": "tension", "say_to": NOBODY, "say": "", "action": "wait", "target": NOBODY}
            if people and people in lf["say_to"]:
                out.update({"say_to": people, "say": "You gave me your word. When will you make it good?"})
            elif people and "seek" in lf["offer"] and people in lf["people"]:
                out.update({"action": "seek", "target": people})
            return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")
        if req.kind != "sense":
            return super().decide(req)
        line = req.view["sense"]["line"].lower()
        act = ("insult" if any(w in line for w in ("liar", "cheat", "tight-fisted", "fool")) else
               "asks_for_something" if any(w in line for w in ("spare", "give me", "could you")) else
               "claims_owed" if "you owe" in line else
               "promise_or_offer" if any(w in line for w in ("i promise", "i'll pay", "i'll bring", "my word")) else
               "greeting" if any(w in line for w in ("morning", "hello", "hey", "evening")) else
               "question" if "?" in line else "statement")
        tone = "rude" if act == "insult" else "kind" if any(w in line for w in ("sorry", "thank", "please")) else "plain"
        owing = "yes" if any(w in line for w in ("owe", "my word", "coin", "promise")) else "no"
        return MindReply(json.dumps({"act": act, "tone": tone, "owing": owing}, sort_keys=True), self.model,
                         {"temperature": 0}, "stop")

    @staticmethod
    def names(req: MindRequest, who) -> str | None:
        """The name a view gives the villager `who` (a turn's view lists the people it may name, by name)."""
        return req.view["life"].get("who_name") if who is not None else None


class MixMind:
    """A test world's minds: the villagers in `who` are asked of `inner` (the model), everyone else of `rest` (a
    stub), so a world costs what its few living villagers cost. Each reply is logged and replayed like any mind's."""

    def __init__(self, inner, rest, who):
        self.inner, self.rest, self.who = inner, rest, set(who)
        self.model = getattr(inner, "model", None)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def decide(self, req: MindRequest) -> MindReply:
        return (self.inner if req.agent_id in self.who else self.rest).decide(req)


def replay(events: list) -> StateSim:
    """living.replay for a mindstate world: no model is called, every event checked."""
    from collections import defaultdict
    genesis, end = events[0], events[-1]
    if genesis.data.get("engine") != ENGINE_VERSION or end.kind != "end":
        raise ReplayDivergence("not a whole log of this engine")
    pop = genesis.data["population"]
    player = defaultdict(list)
    for e in events:
        if e.origin == "player":
            player[e.tick].append({"kind": e.kind, **e.data})
    sim = StateSim(genesis.data["seed"], len(pop["agents"]), ReplayMind([e for e in events if e.origin == "mind"]),
                   genesis=pop, expected=events, order=genesis.data["order"])
    sim.run_until(end.tick, player)
    for act in player.get(end.tick, []):
        sim.take(act)
    sim.finish()
    if len(sim.events) != len(events):
        raise ReplayDivergence(f"replay produced {len(sim.events)} events, log has {len(events)}")
    return sim
