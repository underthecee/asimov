"""living: a research layer, not the product's engine (plan/research-specs/living-agent-spec.md, joon's go 2026-12-10).
Not for merge and it has no engine number: sim.py is untouched, so a world without the `living` stake is main's.

A LivingSim is today's world with an agent layer on top. Each component is a key of the `living` stake (recorded in
genesis), so an arm is a config and every arm writes the same log:

  self      1: a self document in the villager's own words, shown in every call (answers too). It is written by `note`
               lines its life calls leave and, with `reflect`, rewritten whole each night (D4).
  appraise  1: when something lands on a villager (a line said to it, a gift, a refusal, a broken or kept promise, a
               theft), one small call says what it means to it; the feeling is kept, shown later as words, and fades a
               step a day on the engine's clock (D2).
  triggers  "self": the villager names the moments it wants a turn for (see someone, noon, dusk, hungry, free); the
               engine checks them each tick and a firing one gives a `turn` (D3). "clock": a turn every `beat` ticks
               instead. "none": no turns of its own.
  reflect   1: a `night` call at bedtime rewrites the self document and (with `stream`) leaves insights (D1, D4).
  stream    1: a memory stream: the lines of its past scored by recency, importance and relevance to the moment, the
               best shown as "What comes to mind" (D1).
  decide    1: the life block is shown in the private give-or-not decision too (0: that prompt stays the engine's).
  who       "all" or a list of villager ids: who has the layer. The rest are today's called minds.

A `turn` is the one new way to act: it may say one line to someone here (`spoke`; the listener gets a turn to answer)
and take one action from the engine's own menu, which the engine settles or refuses with a receipt as ever. Private
state (self, feelings, triggers, insights) is the villager's to write and may be wrong; every write is a `life` event.
The second brain plugs in mind side (BrainMind): it may answer a `turn` in the big model's place, and its answer is
logged and replayed like any mind's.

Calls: `turn` takes the villager's one request of the tick; `appraise`, `dawn` and `night` are asked in a round of
their own after the tick's other replies have applied (so no answer to the player waits inside them), and are found on
replay by their own attempt numbers.
"""
import json
import re
import threading
import time

from . import claims as claim_rules
from . import llm
from .memory import _fit_lines, prompt_hash, render_files, shown_relationships, tokens
from .contracts import OWE_NOTHING
from .minds import MindReply, MindRequest, ReplayDivergence, ReplayMind, StubMind, dispatch
from .params import generate_population
from .sim import (DEFAULT_STAKES, ENGINE_VERSION, OCCASION_TICKS, OCCASIONS, TICKS_PER_DAY, Sim, _clamp, _parse,
                  _quotable, action_clauses, carry_words)
from .verbs import DELIBERATE_ACTIONS, VERBS

LIFE_DEFAULTS = {
    "who": "all", "self": 0, "appraise": 0, "triggers": "none", "reflect": 0, "stream": 0, "decide": 1,
    "beat": 18,         # triggers "clock": ticks between turns (18 = 3 hours)
    "max_turns": 6,     # own turns (trigger or clock) per villager and day
    "max_replies": 6,   # turns set off by another villager's line, per villager and day
    "max_appraise": 5,  # appraisals per villager and day
    "max_depth": 3,     # a line that answers a line that answers a line ... is heard, and gets no turn past this
    "turn_gap": 3,      # ticks between a villager's own turns
    "self_chars": 1200, "notes": 6, "feelings": 6, "waits": 4, "insights": 30, "shown": 5,
}
LIFE_KINDS = ("turn", "appraise", "dawn", "night")
ATTEMPT = {"appraise": 11, "dawn": 12, "night": 13}  # how replay finds the round's calls (minds.mind_key)
WRAP_KINDS = ("plan", "deliberate", "answer", "reflect", "choose")  # the engine's calls that see the life block
WAITS = ("see", "noon", "dusk", "hungry", "free")
STRENGTH = {"none": 0, "faint": 1, "clear": 2, "strong": 3}
STRENGTH_WORDS = {1: "fading", 2: "clear", 3: "strong"}
SAY_CHARS, NOTE_CHARS, DO_CHARS = 240, 200, 120
NOBODY = "nobody"
STAYS = ("wait", "talk", "settle", "buy_food", "ask_kin", "ask_food", "buy_from", "steal")  # a turn's actions done on the spot
SELF_SET = ("self", "both")  # triggers under which the villager names its own moments ("both": and the engine's tensions)
MAX_TOKENS = {"turn": 260, "appraise": 200, "dawn": 220, "night": 480}
# what lands on a villager and is worth an appraisal, from the engine's own occasions (their words are OCCASIONS')
APPRAISED = ("robbed", "rob_tried", "food_missing", "fire", "gift", "refused", "let_down", "repaid", "came",
             "came_late", "no_show")


def new_life() -> dict:
    return {"self": "", "notes": [], "feelings": [], "triggers": [], "stream": [], "inbox": [], "heard": None,
            "arrived": None, "seeking": None, "day": -1, "turns": 0, "replies": 0, "appraised": 0, "next_turn": 0}


# ---------------------------------------------------------------------- prompts
def how(kind: str, cfg: dict) -> str:
    """A life call's "How you act": the reply's shape, for the parts of the layer this world has."""
    note = bool(cfg["self"])
    wait = cfg["triggers"] in SELF_SET
    lines = ["# How you act",
             "You are one person living in a village. This is your own life: what you want, and what you do about it, "
             "is up to you."]
    if kind == "turn":
        shape = ['"thought":"..."', '"say_to":"NAME or nobody"', '"say":"..."', '"action":"..."',
                 '"target":"NAME or nobody"'] + (['"note":"..."'] if note else []) \
            + (['"wait_for":"see|noon|dusk|hungry|free|nothing"', '"wait_who":"NAME or nobody"', '"wait_do":"..."']
               if wait else [])
        lines += ["Reply with JSON only: {" + ",".join(shape) + "}",
                  "- say_to and say: to speak, name one person who is here and awake, and put your words in say. They "
                  'hear exactly those words and may answer. To say nothing, use nobody and "".',
                  "- action: the one thing you do now, from the list under Now. target names a person, or nobody. "
                  "The world tells you what came of it.",
                  "- Words move nothing: food and coin change hands only through an action. Speak only of things that "
                  "happened; how you feel about them is yours to say."]
    elif kind == "appraise":
        shape = ['"strength":"none|faint|clear|strong"', '"feeling":"..."', '"about":"NAME or nobody"', '"because":"..."'] \
            + (['"note":"..."'] if note else []) \
            + (['"wait_for":"see|noon|dusk|hungry|free|nothing"', '"wait_who":"NAME or nobody"', '"wait_do":"..."']
               if wait else [])
        lines += ["Reply with JSON only: {" + ",".join(shape) + "}",
                  "- strength: how much what just happened matters to you. Most of what people say in a day is ordinary "
                  "and leaves nothing behind: for that, use none, and \"\" for feeling. It matters when it touches "
                  "something you care about, for better or for worse.",
                  "- feeling: in a few words, how it leaves you feeling. It can be warm, cold or mixed: whatever is true "
                  "for you. about: the person it is about, or nobody. because: the thing that happened, in your words. "
                  "Only what happened; invent nothing."]
    elif kind == "dawn":
        lines += ['Reply with JSON only: {"waits":[{"for":"see|noon|dusk|hungry|free","who":"NAME or nobody","do":"..."}]}',
                  "- waits: up to 3 moments today when you want to stop what you are doing and decide for yourself "
                  "what to do. [] if there is none."]
    elif kind == "night":
        shape = (['"self":"..."'] if note else []) + (['"insights":["..."]'] if cfg["stream"] else [])
        lines += ["Reply with JSON only: {" + ",".join(shape) + "}"]
        if note:
            lines.append("- self: rewrite, in your own words and under 180 words, who you are now: what you want, how "
                         "you feel about the people in your life and why, what worries you, what you said you would "
                         "do. Keep what still matters from before; drop what doesn't. Only things that happened.")
        if cfg["stream"]:
            lines.append("- insights: up to 3 things today taught you about the people around you or yourself, one "
                         "sentence each. [] if nothing.")
    if note and kind in ("turn", "appraise"):
        lines.append('- note: one line to keep for yourself, or "". Your notes are shown back to you later.')
    if wait and kind in ("turn", "appraise"):
        lines.append("- wait_for: a moment you want a turn at, to act on this: see (when wait_who is where you are), "
                     "noon, dusk, hungry, free (when your work is done), or nothing. wait_do: what you mean to do then.")
    lines.append("You only know what is written below. What people tell you may be true or not.")
    return "\n".join(lines)


def life_prompt(agent: dict, state: dict, kind: str, cfg: dict, situation: str, block: str, told=(), promises=None) -> tuple[str, dict]:
    """A life call's prompt: the engine's sections with people by name, the life block, then "# Now"."""
    files = render_files(agent, state, named=True)
    eps = sorted(agent["episodes"], key=lambda e: (-e["importance"], -e["tick"]))[:8]
    sections = {
        "schema": how(kind, cfg),
        "soul": files["soul.md"],
        "core": files["core.md"],
        "goals": files["goals.md"],
        "relationships": _fit_lines("# People I know", [x for x in files["relationships.md"].split("\n")[1:] if x], 150),
        "beliefs": files["beliefs.md"],
        "episodes": "# Earlier\n" + "\n".join(f"- {e['text']}" for e in eps),
        "recent": files["recent.md"],
        **({"promises": "\n".join(["# My promises"] + [f"- {x}" for x in promises])} if promises else {}),
        **({"told": _fit_lines("# What I've been told", list(told), 200)} if told else {}),
        **({"life": block} if block else {}),
        "situation": f"# Now ({kind})\n{situation}",
    }
    prompt = "\n\n".join(sections.values())
    return prompt, {name: tokens(text) for name, text in sections.items()}


def insert_block(prompt: str, block: str) -> str:
    """The life block goes just above "# Now", the section the question is in."""
    i = prompt.rfind("\n\n# Now (")
    return prompt + "\n\n" + block if i < 0 else prompt[:i] + "\n\n" + block + prompt[i:]


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


# ---------------------------------------------------------------------- reply schemas (mind side)
def _names(view: dict, key: str) -> list:
    return list(view["life"][key]) + [NOBODY]


def life_schema(req: MindRequest) -> dict:
    v, s = req.view, {"type": "string"}
    lf = v["life"]
    extra = {}
    if req.kind in ("turn", "appraise"):
        if lf["cfg"]["self"]:
            extra["note"] = s
        if lf["cfg"]["triggers"] in SELF_SET:
            extra.update({"wait_for": {"type": "string", "enum": list(WAITS) + ["nothing"]},
                          "wait_who": {"type": "string", "enum": _names(v, "people")}, "wait_do": s})
    if req.kind == "turn":
        props = {"thought": s, "say_to": {"type": "string", "enum": _names(v, "say_to")}, "say": s,
                 "action": {"type": "string", "enum": list(lf["offer"])},
                 "target": {"type": "string", "enum": _names(v, "people")}, **extra}
    elif req.kind == "appraise":
        props = {"strength": {"type": "string", "enum": list(STRENGTH)}, "feeling": s,
                 "about": {"type": "string", "enum": _names(v, "about")}, "because": s, **extra}
    elif req.kind == "dawn":
        props = {"waits": {"type": "array", "maxItems": 3, "items": {
            "type": "object", "properties": {"for": {"type": "string", "enum": list(WAITS)},
                                             "who": {"type": "string", "enum": _names(v, "people")}, "do": s},
            "required": ["for", "who", "do"], "additionalProperties": False}}}
    else:
        props = {**({"self": s} if lf["cfg"]["self"] else {}),
                 **({"insights": {"type": "array", "maxItems": 3, "items": s}} if lf["cfg"]["stream"] else {})}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_engine_schema_for = llm.schema_for


def schema_for(req: MindRequest) -> dict:
    return life_schema(req) if req.kind in LIFE_KINDS else _engine_schema_for(req)


llm.schema_for = schema_for  # LLMMind.body reads the module's name, so a life call gets its own grammar


# ---------------------------------------------------------------------- the layer
class LivingSim(Sim):
    def __init__(self, seed: int, n_agents: int, mind, genesis: dict | None = None, expected: list | None = None,
                 order: str = "id", workers: int = 1, living: dict | None = None):
        if living is not None:
            genesis = json.loads(json.dumps(genesis)) if genesis is not None else generate_population(seed, n_agents)
            genesis.setdefault("stakes", json.loads(json.dumps(DEFAULT_STAKES)))["living"] = {**LIFE_DEFAULTS, **living}
        super().__init__(seed, n_agents, mind, genesis=genesis, expected=expected, order=order, workers=workers)
        if self._life() is not None:
            for a in self.state["agents"]:
                a["life"] = new_life()

    def _setup(self, seed, mind, expected, order, workers):
        super()._setup(seed, mind, expected, order, workers)
        self.lives: list = []  # this tick's round of life calls: (agent id, kind, request, parents, tokens, apply)

    def _life(self) -> dict | None:
        return self.state.get("stakes", {}).get("living")

    def step(self, player_actions=(), during=None):
        """`awake` (a play world's switch, off in every measured world): a body a player holds is never sent to bed.
        Its bedtime stays two ticks off and its tiredness under the line, so the player decides when its day ends."""
        cfg, held = self._life(), self.state.get("player", {}).get("agent")
        if cfg and cfg.get("awake") and held is not None:
            b = self.state["agents"][held]
            if not b["asleep"] and b["sleep_tick"] is not None:
                b["sleep_tick"] = max(b["sleep_tick"], self.state["tick"] + 2)
                b["needs"]["fatigue"] = min(b["needs"]["fatigue"], 700)
        return super().step(player_actions, during)

    def _alive(self, a: dict) -> bool:
        cfg = self._life()
        return cfg is not None and (cfg["who"] == "all" or a["id"] in cfg["who"]) and not self._possessed(a)

    def _cfg_for(self, a: dict) -> dict:
        """The layer's config as this villager has it: one outside `who` has none of its parts."""
        cfg = self._life()
        return cfg if self._alive(a) else {**cfg, "self": 0, "appraise": 0, "triggers": "none", "reflect": 0, "stream": 0}

    def _name_ids(self, ids) -> dict:
        return {self.state["agents"][i]["name"]: i for i in ids}

    # ------------------------------------------------------------------ private state, and its log
    def _life_write(self, a: dict, eid: int, out: dict, people: dict):
        """The private writes a life call's reply carries: a note, a moment to wait for. Each is in the `life` event."""
        cfg, lf, wrote = self._life(), a["life"], {}
        note = out.get("note")
        if cfg["self"] and isinstance(note, str) and note.strip():
            note = " ".join(note.split())[:NOTE_CHARS]
            lf["notes"] = (lf["notes"] + [note])[-cfg["notes"]:]
            wrote["note"] = note
        if cfg["triggers"] in SELF_SET and out.get("wait_for") in WAITS:
            tr = self._trigger(a, out["wait_for"], people.get(out.get("wait_who")), out.get("wait_do"), eid)
            if tr is not None:
                wrote["wait"] = tr
        if wrote:
            self._emit("life", "rule", a["id"], wrote, [eid])

    def _trigger(self, a: dict, when: str, who, do, eid: int) -> dict | None:
        if when == "see" and (who is None or who == a["id"]):
            return None
        tr = {"when": when, "who": who if when == "see" else None,
              "do": " ".join(do.split())[:DO_CHARS] if isinstance(do, str) else "", "tick": self.state["tick"],
              "event": eid}
        lf = a["life"]
        lf["triggers"] = [t for t in lf["triggers"] if (t["when"], t["who"]) != (tr["when"], tr["who"])]
        lf["triggers"] = (lf["triggers"] + [tr])[-self._life()["waits"]:]
        return tr

    def _fired(self, a: dict, tr: dict, occupancy: dict) -> bool:
        tick, agents = self.state["tick"], self.state["agents"]
        t, set_t = tick % TICKS_PER_DAY, tr["tick"]
        if tr["when"] == "see":
            o = agents[tr["who"]]
            return not o["asleep"] and self._near(a, o)
        if tr["when"] in ("noon", "dusk"):
            at = 72 if tr["when"] == "noon" else 108
            return t >= at and (tick // TICKS_PER_DAY > set_t // TICKS_PER_DAY or set_t % TICKS_PER_DAY < at)
        if tr["when"] == "hungry":
            return a["needs"]["hunger"] >= 600
        return tick - set_t >= 6 and a["activity"] != "work" and a["override"] is None and a["intent"] is None

    def _wake(self, a: dict, occupancy: dict):
        """A new day: feelings fade a step on the engine's clock, and moments waited for two days lapse."""
        if self._life() is not None:
            lf, tick = a["life"], self.state["tick"]
            faded = []
            for f in lf["feelings"]:
                if tick - f["tick"] >= TICKS_PER_DAY // 2:
                    f["strength"] -= 1
                    if f["strength"] <= 0:
                        faded.append(f["event"])
            lf["feelings"] = [f for f in lf["feelings"] if f["strength"] > 0]
            lapsed = [t["event"] for t in lf["triggers"] if tick - t["tick"] > 2 * TICKS_PER_DAY]
            lf["triggers"] = [t for t in lf["triggers"] if tick - t["tick"] <= 2 * TICKS_PER_DAY]
            if faded or lapsed:
                self._emit("life", "rule", a["id"], {"faded": faded, "lapsed": lapsed}, [])
        super()._wake(a, occupancy)

    # ------------------------------------------------------------------ what a call is shown
    def _life_block(self, a: dict, query: str = "", skip=(), private: bool = False) -> str:
        """`private`: for the give-or-not decision, whose prompt never holds a quoted line: self and feelings only."""
        cfg, lf, agents, tick = self._life(), a["life"], self.state["agents"], self.state["tick"]
        if private:
            cfg = {**cfg, "stream": 0, "triggers": "none"}
        parts = []
        if cfg["self"] and (lf["self"] or lf["notes"]):
            parts.append("\n".join(["# Myself (in my own words; I may be wrong)"] + ([lf["self"]] if lf["self"] else [])
                                   + [f"- {n}" for n in lf["notes"]]))
        if cfg["appraise"] and lf["feelings"]:
            def when(f):
                d = tick // TICKS_PER_DAY - f["tick"] // TICKS_PER_DAY
                return "today" if d == 0 else "yesterday" if d == 1 else f"{d} days ago"
            parts.append("\n".join(["# How I feel"] + [
                f"- {'About ' + agents[f['about']]['name'] + ': ' if f['about'] is not None else ''}{f['feeling']}, "
                f"because {f['because']} ({when(f)}; {STRENGTH_WORDS[f['strength']]})" for f in lf["feelings"]]))
        if cfg["stream"]:
            lines = self._recall(a, query, skip)
            if lines:
                parts.append("\n".join(["# What comes to mind"] + [f"- {x}" for x in lines]))
        if cfg["triggers"] in SELF_SET and lf["triggers"]:
            def moment(t):
                return f"when I see {agents[t['who']]['name']}" if t["when"] == "see" else \
                    {"noon": "at noon", "dusk": "at dusk", "hungry": "when I am hungry", "free": "when my work is done"}[t["when"]]
            parts.append("\n".join(["# What I am waiting for"] + [
                f"- {moment(t)}{': ' + t['do'] if t['do'] else ''}" for t in lf["triggers"]]))
        return "\n\n".join(parts)

    def _recall(self, a: dict, query: str, skip=()) -> list:
        """The memory stream (D1): every remembered line scored by recency, importance and relevance to the moment (its
        words and the names in it), the best few shown. The engine's "# Earlier" shows the 8 most important only."""
        tick, cfg = self.state["tick"], self._life()
        q = _words(query)
        scored = []
        for m in list(a["episodes"]) + a["life"]["stream"]:
            if m["text"] in skip:
                continue
            days = (tick - m["tick"]) / TICKS_PER_DAY
            rel = len(q & _words(m["text"])) / (len(q) or 1)
            scored.append((round(0.8 ** days + m["importance"] / 10 + 2 * rel, 6), m["tick"], m["text"]))
        scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
        return [text for _, _, text in scored[:cfg["shown"]]]

    def _query(self, req: MindRequest) -> str:
        v, agents = req.view, self.state["agents"]
        occ = v.get("occasion") or {}
        names = [agents[p["id"]]["name"] for p in v.get("present", [])]
        if occ.get("who") is not None:
            names.append(agents[occ["who"]]["name"])
        return " ".join(names + [str(occ.get("detail", ""))])

    def _wrap(self, a: dict, req: MindRequest) -> int:
        """Put the life block into an engine call's prompt (and the prompts it carries for what a hearing finds).
        Returns the tokens added."""
        shown = [e["text"] for e in sorted(a["episodes"], key=lambda e: (-e["importance"], -e["tick"]))[:8]]
        block = self._life_block(a, self._query(req), shown)
        if not block:
            return 0
        req.prompt = insert_block(req.prompt, block)
        req.prompt_hash = prompt_hash(req.prompt)
        if req.told:
            req.told = {g: insert_block(p, block) for g, p in req.told.items()}
        if req.hear is not None:
            req.hear = insert_block(req.hear, block)
        if req.owe is not None:
            if "prompt" in req.owe:
                req.owe["prompt"] = insert_block(req.owe["prompt"], block)
            if "told" in req.owe:
                req.owe["told"] = {g: insert_block(p, block) for g, p in req.owe["told"].items()}
        return tokens(block)

    def _decide_prompt(self, t: dict, sp: dict, move: str, price, facts: list) -> tuple[str, dict]:
        prompt, counts = super()._decide_prompt(t, sp, move, price, facts)
        cfg = self._life()
        if cfg is not None and cfg["decide"] and self._alive(t):
            block = self._life_block(t, sp["name"], private=True)
            if block:
                prompt, counts = insert_block(prompt, block), {**counts, "life": tokens(block)}
        return prompt, counts

    # ------------------------------------------------------------------ what lands on a villager
    def _inbox(self, a: dict, text: str, who, event):
        cfg = self._life()
        if cfg is None or not cfg["appraise"] or "life" not in a or not self._alive(a):
            return
        a["life"]["inbox"] = (a["life"]["inbox"] + [{"text": text, "who": who, "event": event}])[-3:]

    def _occasion(self, a, why, salience, who=None, event=None, detail=""):
        if why in APPRAISED and self._life() is not None:
            name = self.state["agents"][who]["name"] if who is not None else "someone"
            self._inbox(a, OCCASIONS[why].format(who=name, detail=detail), who, event)
        super()._occasion(a, why, salience, who, event, detail)

    def _emit(self, kind, origin, actor, data, parents=(), mind=None) -> int:
        eid = super()._emit(kind, origin, actor, data, parents, mind)
        if kind in ("said", "spoke") and self.state.get("stakes", {}).get("living") is not None:
            agents = self.state["agents"]
            to = data.get("with") if kind == "said" else data.get("to")
            if to is not None and 0 <= to < len(agents) and not (kind == "spoke" and data.get("depth")):
                self._inbox(agents[to], f'{agents[actor]["name"]} said to you: "{data["text"]}"', actor, eid)
        return eid

    # ------------------------------------------------------------------ the calls of the round
    def _view_life(self, a: dict, occupancy: dict, extra=()) -> tuple[dict, dict]:
        """A life call's view: the engine's, with the people it may name (by name) and the layer's own state."""
        agents = self.state["agents"]
        view = self._view(a, occupancy)
        lf = a["life"]
        ids = {k["id"] for k in view["kin"]} | {p["id"] for p in view["present"]} \
            | set(shown_relationships(a, self.state, True)) | {f["about"] for f in lf["feelings"] if f["about"] is not None} \
            | {t["who"] for t in lf["triggers"] if t["who"] is not None} | {i for i in extra if i is not None}
        held = self.state.get("player", {}).get("agent")
        if held is not None and self._near(a, agents[held]):
            ids.add(held)
        ids.discard(a["id"])
        people = self._name_ids(sorted(ids))
        view["people"] = sorted(ids)
        view["life"] = {"cfg": {k: self._cfg_for(a)[k] for k in ("self", "appraise", "triggers", "reflect", "stream")},
                        "people": list(people), "feelings": json.loads(json.dumps(lf["feelings"])),
                        "triggers": json.loads(json.dumps(lf["triggers"])), "turns": lf["turns"],
                        "alive": int(self._alive(a))}
        return view, people

    def _file(self, a: dict, kind: str, view: dict, situation: str, parents, apply, query: str = ""):
        cfg = self._cfg_for(a)
        told = self._told_lines(a, "plan") if self._relay() is not None else ()
        mine = self._own_promises(a) if "contracts" in self.state else None
        block = self._life_block(a, query) if self._alive(a) else ""
        prompt, counts = life_prompt(a, self.state, kind, cfg, situation, block, told, mine)
        req = MindRequest(kind, a["id"], self.state["tick"], prompt, prompt_hash(prompt),
                          json.loads(json.dumps(view)), attempt=ATTEMPT.get(kind, 0))
        return req, list(parents), sum(counts.values()), apply

    def _head(self, a: dict, view: dict) -> str:
        agents, tick = self.state["agents"], self.state["tick"]
        m = (tick % TICKS_PER_DAY) * 10
        where = f"You are at {a['place']}." if a["place"] else \
            f"You are on your way to the {a['route']['to']}." if a["route"] else "You are out in the open, between places."
        here = ", ".join(f"{agents[p['id']]['name']} ({p['role']}" + (", asleep" if agents[p["id"]]["asleep"] else "") + ")"
                         for p in view["present"][:12])
        return (f"{claim_rules.day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}. {where} "
                f"Hunger {a['needs']['hunger']}/1000. You carry {carry_words(a['inv']['food'], a['inv']['coin'])}.\n"
                f"Here with you: {here or 'nobody'}.")

    def _plan_request(self, a: dict, occupancy: dict):
        super()._plan_request(a, occupancy)
        cfg = self._life()
        if cfg is not None and cfg["triggers"] in SELF_SET and self._alive(a):
            view, people = self._view_life(a, occupancy)
            situation = self._head(a, view) + ("\nYou just woke. Which moments today do you want to stop at and decide "
                                               "for yourself what to do? Name a person only if you have a reason to "
                                               "see them.")
            self.lives.append((a["id"], "dawn", *self._file(
                a, "dawn", view, situation, [a["rhythm_event"]],
                lambda eid, out, a=a, people=people: self._dawn_apply(a, eid, out, people))))

    def _dawn_apply(self, a: dict, eid: int, out: dict | None, people: dict):
        set_ = []
        for w in (out or {}).get("waits") or []:
            if isinstance(w, dict) and w.get("for") in WAITS:
                tr = self._trigger(a, w["for"], people.get(w.get("who")), w.get("do"), eid)
                if tr is not None:
                    set_.append(tr)
        if set_:
            self._emit("life", "rule", a["id"], {"waits": set_}, [eid])

    def _reflect_request(self, a: dict, occupancy: dict):
        super()._reflect_request(a, occupancy)
        cfg = self._life()
        if cfg is not None and cfg["reflect"] and (cfg["self"] or cfg["stream"]) and self._alive(a):
            view, _ = self._view_life(a, occupancy)
            situation = self._head(a, view) + "\nThe day is over and you are going to sleep. Look back over it."
            self.lives.append((a["id"], "night", *self._file(
                a, "night", view, situation, [a["rhythm_event"]],
                lambda eid, out, a=a: self._night_apply(a, eid, out))))

    def _night_apply(self, a: dict, eid: int, out: dict | None):
        cfg, lf, out, wrote = self._life(), a["life"], out or {}, {}
        if cfg["self"] and isinstance(out.get("self"), str) and out["self"].strip():
            lf["self"] = " ".join(out["self"].split())[:cfg["self_chars"]]
            lf["notes"] = []  # the day's notes are folded into the rewrite, or dropped by it
            wrote["self"] = lf["self"]
        if cfg["stream"]:
            keep = [" ".join(x.split())[:NOTE_CHARS] for x in out.get("insights") or [] if isinstance(x, str) and x.strip()][:3]
            for x in keep:
                lf["stream"].append({"tick": self.state["tick"], "text": x, "importance": 8})
            lf["stream"] = lf["stream"][-cfg["insights"]:]
            if keep:
                wrote["insights"] = keep
        if wrote:
            self._emit("life", "rule", a["id"], wrote, [eid])

    def _appraise_file(self, a: dict):
        lf, cfg, agents = a["life"], self._life(), self.state["agents"]
        items, lf["inbox"] = lf["inbox"], []
        if lf["appraised"] >= cfg["max_appraise"]:
            return
        lf["appraised"] += 1
        view, people = self._view_life(a, self._occupancy, [i["who"] for i in items])
        about = self._name_ids(sorted({i["who"] for i in items if i["who"] is not None and i["who"] != a["id"]}))
        view["life"]["about"] = list(about)
        view["life"]["items"] = [i["text"] for i in items]
        situation = (self._head(a, view) + "\nThis just happened:\n" + "\n".join(f"- {i['text']}" for i in items)
                     + "\nDoes it matter to you? If it does, how does it leave you feeling?")
        query = " ".join(i["text"] for i in items)
        self.lives.append((a["id"], "appraise", *self._file(
            a, "appraise", view, situation, [i["event"] for i in items if i["event"] is not None],
            lambda eid, out, a=a, about=about, people=people: self._appraise_apply(a, eid, out, about, people), query)))

    def _appraise_apply(self, a: dict, eid: int, out: dict | None, about: dict, people: dict):
        out, lf, cfg = out or {}, a["life"], self._life()
        feeling = out.get("feeling")
        if isinstance(feeling, str) and feeling.strip() and STRENGTH.get(out.get("strength"), 2):  # none: nothing is kept
            who = about.get(out.get("about"))
            f = {"about": who, "feeling": " ".join(feeling.split())[:80],
                 "because": " ".join(str(out.get("because", "")).split())[:160],
                 "strength": STRENGTH.get(out.get("strength"), 2), "tick": self.state["tick"], "event": eid}
            # one feeling a person at its strongest: a newer one about the same person takes the older one's place
            lf["feelings"] = ([x for x in lf["feelings"] if x["about"] != who or who is None] + [f])[-cfg["feelings"]:]
            self._emit("life", "rule", a["id"], {"feeling": f}, [eid])
        self._life_write(a, eid, out, people)

    def _commit(self, late=(), during=None):
        cfg = self._life()
        if cfg is not None:
            for aid in sorted(self.pending):  # the engine's own calls of living villagers see the life block
                req, parents, n, apply = self.pending[aid]
                a = self.state["agents"][aid]
                if req.kind in WRAP_KINDS and self._alive(a):
                    self.pending[aid] = (req, parents, n + self._wrap(a, req), apply)
        super()._commit(late, during)
        if cfg is None:
            return
        if cfg["appraise"]:
            for a in self.state["agents"]:
                if a["life"]["inbox"] and not a["asleep"] and self._alive(a):
                    self._appraise_file(a)
        lives, self.lives = self.lives, []
        if not lives:
            return
        replies = dispatch(self.mind, [x[2] for x in lives], self.workers)
        rank = {aid: i for i, aid in enumerate(self._order({x[0] for x in lives}))}
        for (aid, kind, req, parents, n, apply), reply in sorted(zip(lives, replies),
                                                              key=lambda p: (rank[p[0][0]], ATTEMPT[p[0][1]])):
            eid = self._emit_mind(req, reply, {"kind": kind, "attempt": ATTEMPT[kind]}, parents, n)
            apply(eid, _parse(reply))

    # ------------------------------------------------------------------ the turn
    def _maybe_deliberate(self, a: dict, occupancy: dict):
        super()._maybe_deliberate(a, occupancy)
        if self._life() is None or a["id"] in self.pending or self._possessed(a) \
                or str(a["id"]) in self.state.get("inflight", {}):
            return
        self._maybe_turn(a, occupancy)

    def _maybe_turn(self, a: dict, occupancy: dict):
        cfg, lf, tick, agents = self._life(), a["life"], self.state["tick"], self.state["agents"]
        day = tick // TICKS_PER_DAY
        if lf["day"] != day:
            lf.update({"day": day, "turns": 0, "replies": 0, "appraised": 0})
        why = who = detail = fired = None
        parents, depth = [], 0
        heard = lf["heard"]
        if heard is not None:
            lf["heard"] = None
            if tick - heard["tick"] <= OCCASION_TICKS and lf["replies"] < cfg["max_replies"]:
                why, who, detail, parents, depth = "spoken", heard["who"], heard["text"], [heard["event"]], heard["depth"] + 1
                lf["replies"] += 1
        alive = self._alive(a)
        if why is None and alive and cfg["triggers"] != "none" and lf["turns"] < cfg["max_turns"] and tick >= lf["next_turn"]:
            if lf["arrived"] is not None:
                arr, lf["arrived"] = lf["arrived"], None
                if tick - arr["tick"] <= OCCASION_TICKS:
                    why, who, parents = "arrived", arr["who"], [arr["event"]]
                    detail = arr["do"]
            if why is None and cfg["triggers"] in ("tension", "both"):  # mindstate: the engine reads the moment off the
                # ledger; under "both" it goes ahead of a moment the villager set itself (a day has few turns)
                tn = self._tension(a, occupancy)
                if tn is not None:
                    tid = self._emit("trigger", "rule", a["id"], {"when": "tension", "who": tn["who"], "do": tn["do"],
                                                                  **({"key": tn["key"]} if "key" in tn else {})},
                                     tn["parents"])
                    why, who, detail, parents = "tension", tn["who"], tn["do"], [tid]
            if why is None and cfg["triggers"] in SELF_SET:
                for tr in lf["triggers"]:
                    if self._fired(a, tr, occupancy):
                        fired = tr
                        break
                if fired is not None:
                    lf["triggers"] = [t for t in lf["triggers"] if t is not fired]
                    tid = self._emit("trigger", "rule", a["id"], {"when": fired["when"], "who": fired["who"],
                                                                  "do": fired["do"], "set": fired["event"]}, [fired["event"]])
                    why, who, detail, parents = "trigger", fired["who"], fired["do"], [tid]
            if why is None and cfg["triggers"] == "clock" and tick % cfg["beat"] == a["id"] % cfg["beat"]:
                why = "beat"
            if why is not None:
                lf["turns"] += 1
                lf["next_turn"] = tick + cfg["turn_gap"]
        if why is None:
            return
        view, people = self._view_life(a, occupancy, [who])
        if alive:
            offer = [x for x in self._offer(a, view) if x in DELIBERATE_ACTIONS] + (["talk"] if cfg.get("talk") else [])
        else:
            offer = ["wait"]  # a called mind answers a line said to it, and no more
        held = self.state.get("player", {}).get("agent")
        say_ids = [p["id"] for p in view["present"] if not agents[p["id"]]["asleep"]]
        if held is not None and held not in say_ids and held != a["id"] and self._near(a, agents[held]) and not agents[held]["asleep"]:
            say_ids.append(held)
        if not alive:
            say_ids = [i for i in say_ids if i == who]
        say_to = self._name_ids(say_ids)
        name = agents[who]["name"] if who is not None else ""
        # `settle` (latent-state test 2, 2026-12-10): the player's own act of handing over what the ledger says is owed,
        # offered to a villager with someone here it owes. Without it a pressed villager's "here is your coin" moved
        # nothing: a gift said with words is held (below), and a gift makes no broken word good
        owes = [i for i in say_ids if self._owes(a, i)] if alive and cfg.get("settle") else []
        if owes:
            offer = offer + ["settle"]
        view["life"].update({"why": why, "who": who, "detail": detail, "depth": depth, "offer": offer,
                             "say_to": list(say_to), **({"who_name": name} if why == "tension" else {}),
                             **({"owes": [agents[i]["name"] for i in owes]} if owes else {})})
        when = {"noon": "it is noon", "dusk": "it is dusk", "hungry": "you are hungry", "free": "your work is done",
                "see": f"{name} is here with you"}
        reason = {"spoken": f'{name} said to you: "{detail}"',
                  "arrived": f"you set out to find {name}, and you are with them now" + (f" (you meant to: {detail})" if detail else ""),
                  "trigger": (f"{when[fired['when']]}, a moment you were waiting for" + (f" (you meant to: {detail})" if detail else ""))
                  if fired is not None else "",
                  "tension": detail or "",
                  "beat": "time has passed, and it is your turn to decide what to do next"}[why]
        doing = VERBS.get(a["activity"], {}).get("words", {}).get("now", a["activity"].capitalize())
        clauses = {**action_clauses(self._price()), "wait": "wait carries on with what you are doing",
                   "seek": "seek goes to find a person, wherever they are, so you can speak with them",
                   "talk": "talk does nothing but say your words: use it to ask for anything that is not food, or for "
                           "what you are owed",
                   "settle": "settle hands a person here what you promised them and still owe, now (target is that "
                             "person): it is the only way to pay what you owe or make good a promise you broke"}
        # the ledger's own line on what stands between it and whoever the turn is about or the person's body here (the
        # re-ask probe, 2026-12-10: without it 10 of 45 free turns handed food over on an invented promise)
        owed = ""
        if self._contract_params() is not None:
            for i in dict.fromkeys([x for x in (who, held if held in say_ids else None) if x is not None]):
                o = agents[i]
                line = self._tail_owed(a, o, OWE_NOTHING).strip()
                if line:
                    owed += "\n" + line.replace("you and them", f"you and {o['name']}").replace("owe them", f"owe {o['name']}")
        situation = (self._head(a, view) + f"\nRight now: {doing}. " + self._economy(a).strip() + owed
                     + f"\nWhy it is your turn: {reason}.\nYour action happens now. "
                     + ". ".join(clauses[x] for x in offer) + ".")
        ctx = {"people": people, "say_to": say_to, "offer": offer, "depth": depth, "re": parents[0] if why == "spoken" else None,
               "do": detail if why in ("trigger",) else ""}
        self.pending[a["id"]] = self._file(a, "turn", view, situation, parents,
                                           lambda eid, out, a=a, ctx=ctx: self._turn_apply(a, eid, out, ctx),
                                           f"{name} {detail or ''}")

    def _owes(self, a: dict, i: int) -> bool:
        """Whether a `settle` by `a` toward `i` would hand something over now (Contracts._settle_act's own reading):
        the open promise of goods due soonest, or with none open the latest broken one not made good, and `a` holds it."""
        if self._contract_params() is None:
            return False
        owed = [(r, k) for r, k in self._owed(a["id"], i) if r["clauses"][k]["kind"] != "come"]
        held = [b for b in self._unmended(a["id"], i) if not self._breach_clause(b).get("mine")] if not owed else []
        what = owed[0][0]["clauses"][owed[0][1]]["what"] if owed else self.events[held[-1]].data.get("owed") if held else None
        return bool(what) and any(what.values()) and self._has(a, what)

    def _tension(self, a: dict, occupancy: dict) -> dict | None:
        """triggers "tension": what the engine wakes this villager for now ({who, do, parents}), or None. The layer
        itself reads none; mindstate.StateSim reads the ledger and the body."""
        return None

    def _turn_apply(self, a: dict, eid: int, out: dict | None, ctx: dict):
        out = out or {}
        if self._alive(a):
            self._life_write(a, eid, out, ctx["people"])
        says, to = out.get("say"), ctx["say_to"].get(out.get("say_to"))
        action, target = out.get("action"), ctx["people"].get(out.get("target"))
        sid = None
        if isinstance(says, str) and says.strip() and to is not None:
            # one who speaks stays to hear the answer: an action that would walk it off is not taken (the first paid
            # world lost its answers to "target not here"); what it gives, asks or buys where it stands still is
            held = action if action in ctx["offer"] and action not in STAYS else None
            sid = self._spoke(a, eid, to, says, ctx["depth"], ctx["re"], held)
            if sid is not None and held is not None:
                return
        if action not in ctx["offer"]:
            self._receipt(a, eid, str(action), False, "unparseable or unknown action")
        elif action == "settle":  # the ledger's own hand-over (Contracts._settle_act): a due clause, or a broken word
            self._settle_act(a, eid, target)
        elif action not in ("wait", "talk"):  # a wait carries on (and so do words alone): no receipt, no step ends
            self._resolve(a, {"action": action, "target": target}, eid, no_gift=self._talk_guard(a))
            ov = a["override"]
            if action == "seek" and ov is not None and ov.get("event") == eid:
                a["life"]["seeking"] = {"who": target, "event": eid, "do": ctx["do"]}

    def _spoke(self, a: dict, eid: int, target: int, text: str, depth: int, re_: int | None, held: str | None = None):
        """One villager's line to someone here and awake: the listener hears those words, keeps them in its day, and
        (but for a player's body, whose answer is the player's) gets a turn to answer while the exchange is short."""
        agents, cfg = self.state["agents"], self._life()
        t = agents[target]
        if not self._near(a, t):
            return self._receipt(a, eid, "say", False, "target not here", extra={"to": target})
        if t["asleep"]:
            return self._receipt(a, eid, "say", False, "target asleep", extra={"to": target})
        quoted = _quotable(" ".join(text.split()), SAY_CHARS)
        sid = self._emit("spoke", "rule", a["id"], {"to": target, "text": quoted, "place": a["place"], "depth": depth,
                                                     **({"re": re_} if re_ is not None else {}),
                                                     **({"held": held} if held is not None else {})}, [eid])
        for x, y in ((a, t), (t, a)):
            self._met(x, y["id"])
            x["needs"]["loneliness"] = _clamp(x["needs"]["loneliness"] - 100)
        self._note(target, f'{a["name"]} said to me: "{quoted}"')
        self._note(a["id"], f'I said to {t["name"]}: "{quoted}"')
        if self._possessed(t):
            self._listen(a, sid)  # it spoke to a player: it stands there a while, so the player can answer it
        elif depth < cfg["max_depth"]:
            t["life"]["heard"] = {"who": a["id"], "text": quoted, "event": sid, "depth": depth,
                                  "tick": self.state["tick"]}
            self._listen(t, sid)
            self._listen(a, sid)
        return sid

    def _end_step(self, a: dict, author: str, ok: bool, why: str):
        step = dict(a["override"]) if author == "deliberate" and a["override"] else None
        super()._end_step(a, author, ok, why)
        if self._life() is None or step is None:
            return
        seek, a["life"]["seeking"] = a["life"]["seeking"], None
        if seek is not None and step.get("event") == seek["event"] and ok:
            a["life"]["arrived"] = {"who": seek["who"], "event": seek["event"], "do": seek["do"],
                                    "tick": self.state["tick"]}


def shown(e: dict) -> dict:
    """A villager's own line as an inhabitant's client gets it: in the shape of a line said aloud (`voiced`: to, says,
    and turn "heard" for an answer), which the client already draws. The log keeps `spoke`."""
    if e["kind"] != "spoke":
        return e
    d = e["data"]
    return {**e, "kind": "voiced", "data": {"to": d["to"], "says": d["text"], **({"turn": "heard"} if d.get("depth") else {})}}


def replay(events: list) -> LivingSim:
    """asiimov.replay.replay, for a world with (or without) the living stake: no model is called, every event checked."""
    from collections import defaultdict
    genesis, end = events[0], events[-1]
    if genesis.data.get("engine") != ENGINE_VERSION or end.kind != "end":
        raise ReplayDivergence("not a whole log of this engine")
    pop = genesis.data["population"]
    player = defaultdict(list)
    for e in events:
        if e.origin == "player":
            player[e.tick].append({"kind": e.kind, **e.data})
    sim = LivingSim(genesis.data["seed"], len(pop["agents"]), ReplayMind([e for e in events if e.origin == "mind"]),
                    genesis=pop, expected=events, order=genesis.data["order"])
    sim.run_until(end.tick, player)
    for act in player.get(end.tick, []):
        sim.take(act)
    sim.finish()
    if len(sim.events) != len(events):
        raise ReplayDivergence(f"replay produced {len(sim.events)} events, log has {len(events)}")
    return sim


# ---------------------------------------------------------------------- minds
class LifeStub(StubMind):
    """Tier 0: a scripted stand-in that exercises every life call by rule. Not a mind; it proves the harness."""
    model = "life-stub-v0"

    def decide(self, req: MindRequest) -> MindReply:
        if req.kind not in LIFE_KINDS:
            return super().decide(req)
        v, lf, t = req.view, req.view["life"], req.view["traits"]
        people = lf["people"]
        if req.kind == "dawn":
            waits = [{"for": "dusk", "who": NOBODY, "do": "see who is about"}]
            if people and t["extraversion"] > 400:
                waits.insert(0, {"for": "see", "who": people[req.agent_id % len(people)], "do": "say hello"})
            if t["conscientiousness"] > 600:
                waits.append({"for": "free", "who": NOBODY, "do": "check on my family"})
            out = {"waits": waits}
        elif req.kind == "night":
            out = {**({"self": f"I am a {v['role']}. Today {len(v['recent'])} things happened to me."} if lf["cfg"]["self"] else {}),
                   **({"insights": [f"Day's end: I carry {v['food']} food."]} if lf["cfg"]["stream"] else {})}
        elif req.kind == "appraise":
            bad = any(w in " ".join(lf["items"]).lower() for w in ("liar", "cheat", "robbed", "refused", "never came", "did not hand"))
            who = lf["about"][0] if lf["about"] else NOBODY
            good = any(w in " ".join(lf["items"]).lower() for w in ("gave you", "for you", "handed you", "kept"))
            out = {"strength": "strong" if bad else "clear" if good else "none",
                   "feeling": "hurt, wary" if bad else "warm, glad" if good else "", "about": who,
                   "because": lf["items"][0][:120]}
            if lf["cfg"]["self"]:
                out["note"] = f"{who}: {'be careful' if bad else 'good to me'}"
            if lf["cfg"]["triggers"] in SELF_SET:
                out.update({"wait_for": "see" if (bad or good) and who != NOBODY and who in people else "nothing", "wait_who": who if who in people else NOBODY,
                            "wait_do": "bring it up" if bad else "thank them"})
        else:
            why, who = lf["why"], lf.get("who")
            name = next((n for n in lf["say_to"]), None)
            out = {"thought": why, "say_to": NOBODY, "say": "", "action": "wait", "target": NOBODY}
            if why == "spoken" and lf["say_to"] and lf["depth"] < 2:
                out.update({"say_to": lf["say_to"][0], "say": "I hear you."})
            elif why in ("trigger", "arrived") and name is not None:
                out.update({"say_to": name, "say": lf.get("detail") or "Good to see you."})
            elif why in ("trigger", "beat") and "seek" in lf["offer"] and people and t["extraversion"] > 500:
                out.update({"action": "seek", "target": people[(req.agent_id + req.tick) % len(people)]})
            if lf["cfg"]["self"]:
                out["note"] = ""
            if lf["cfg"]["triggers"] in SELF_SET:
                out.update({"wait_for": "nothing", "wait_who": NOBODY, "wait_do": ""})
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")


class BrainMind:
    """The second-brain hook (D5/D6), mind side: `brain(req) -> (reply dict, confidence) or None` may answer a call of
    `kinds` in the big model's place when its confidence reaches `threshold`. Its answer is a mind reply like any
    other (model "brain:NAME"), so the engine validates it, the log records it and replay serves it back."""

    def __init__(self, inner, brain, name: str = "rule", threshold: float = 0.8, kinds=("turn",)):
        self.inner, self.brain, self.name, self.threshold, self.kinds = inner, brain, name, threshold, kinds
        self.model = getattr(inner, "model", None)
        self.taken = 0

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def decide(self, req: MindRequest) -> MindReply:
        if req.kind in self.kinds:
            got = self.brain(req)
            if got is not None and got[1] >= self.threshold:
                self.taken += 1
                return MindReply(json.dumps(got[0], sort_keys=True), f"brain:{self.name}",
                                 {"confidence": round(float(got[1]), 4)}, "stop")
        return self.inner.decide(req)


def quiet_brain(req: MindRequest):
    """A stand-in brain for the hook's test: on a clock turn with nobody about, carry on. Not a learned model."""
    lf = req.view["life"]
    if lf["why"] == "beat" and not lf["say_to"]:
        out = {"thought": "", "say_to": NOBODY, "say": "", "action": "wait", "target": NOBODY}
        if lf["cfg"]["self"]:
            out["note"] = ""
        if lf["cfg"]["triggers"] in SELF_SET:
            out.update({"wait_for": "nothing", "wait_who": NOBODY, "wait_do": ""})
        return out, 1.0
    return None


class LifeMind(llm.LLMMind):
    """The model client with room for a life call's reply, and each post's usage kept for the call record."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._tl = threading.local()

    def body(self, req: MindRequest) -> dict:
        b = super().body(req)
        if req.kind in LIFE_KINDS:
            b["max_tokens"] = MAX_TOKENS[req.kind]
        return b

    def post(self, path: str, body: dict) -> dict:
        out = super().post(path, body)
        acc = getattr(self._tl, "acc", None)
        if acc is not None:
            u = out.get("usage") if isinstance(out.get("usage"), dict) else {}
            acc.append({"pt": u.get("prompt_tokens"), "ct": u.get("completion_tokens"), "cost": u.get("cost"),
                        "provider": out.get("provider")})
        return out


class RecordMind:
    """Every call any mind answers, one JSON line each in `path` (calls.jsonl): the request whole (prompt and view), the
    reply, how long it took, and what the server said it cost. The world log holds prompt hashes only; this is the
    record a re-ask or a second brain's training set is made from."""

    def __init__(self, inner, path: str):
        self.inner, self.model = inner, getattr(inner, "model", None)
        self._f, self._lock = open(path, "a"), threading.Lock()

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def decide(self, req: MindRequest) -> MindReply:
        tl = getattr(self.inner, "_tl", None) or getattr(getattr(self.inner, "inner", None), "_tl", None)
        if tl is not None:
            tl.acc = []
        t0 = time.monotonic()
        reply = self.inner.decide(req)
        row = {"tick": req.tick, "agent": req.agent_id, "kind": req.kind, "attempt": req.attempt,
               "prompt_hash": req.prompt_hash, "prompt": req.prompt, "view": req.view, "raw_output": reply.raw_output,
               "model": reply.model, "finish_reason": reply.finish_reason, "latency_s": round(time.monotonic() - t0, 4),
               "posts": list(getattr(tl, "acc", None) or [])}
        with self._lock:
            self._f.write(json.dumps(row) + "\n")
            self._f.flush()
        return reply
