"""Loop mode: a ceiling experiment, not the product's engine (joon 2026-12-03: "disregard the latency part and just
see what is possible if we let them think and act"). Not for merge and it has no engine number: sim.py is untouched,
so a world without the `loop` stake is engine 48's, byte for byte.

A LoopSim is the same world (map, food, coin, market, trades, the ledger's verbs) with four constraints lifted:

  1. A free turn. Every villager's mind is asked each waking hour (`beat`), and at once when someone speaks to it,
     when something happens to it, or when a step it chose ends. No occasion appraisal, no cooldown; a day's
     turns are capped only as a guard (`max_turns`).
  2. Speech between villagers. A turn may say one free line to one person here and awake (`said`); the listener
     hears those words, keeps them, and gets its own turn. The chance `talk` of the engine (no content, thief
     gossip by rule) is off, so whatever travels is carried by a mind's own words.
  3. A notebook. Lines the villager writes for itself, shown back on every turn, plan and reflection, and kept
     across days. Nothing else of the mind's own persists but the engine's two core memories a day.
  4. Room to think. Prompts carry a roster of the village, more of today and of earlier days; the LLM client
     (LoopMind) can turn the model's thinking on and records the thought beside the reply.

Kept: words move nothing. Food and coin change hands only through the verb table's actions, each with its receipt.

Seeds (`seeds` in the stake, so they are in genesis): scripted lines one villager says to another on day 1, the way
a player would. looptrace.py reads what became of each.

    python -m asiimov.loop run --out runs/loop-stub --agents 30 --days 3 --seed 17 --mind stub
    python -m asiimov.loop replay runs/loop-stub
"""
import argparse
import json
import os
import re
import time

from .events import Event
from .llm import LLMMind, schema_for
from .memory import _fit_lines, prompt_hash, render_files, schema_text, tokens
from .minds import MindReply, MindRequest, ReplayMind, StubMind
from .params import generate_population
from .sim import (DEFAULT_STAKES, DEFAULT_STEP_TICKS, ID_REF, NO_COIN_LINE, OCCASION_TICKS, OCCASIONS, TICKS_PER_DAY,
                  Sim, _clamp, _parse, _quotable, action_clauses, carry_words)
from .verbs import DELIBERATE_ACTIONS, NO_TARGET, PERSON_ACTIONS, VERBS

SAY_CHARS = 240     # a spoken line (the engine's player line is 140: too short to pass a message on whole)
NOTE_CHARS = 200    # a notebook line
LOOP_DEFAULTS = {
    "beat": 6,          # ticks between a villager's free turns (6 = each hour), all on the same ticks so calls
                        # batch. 0: an ablation, no free turn: a turn comes only when something sets it off
    "react": 2,         # between beats, a turn set off by a line or an event comes on these ticks only (2 = within 20 minutes)
    "max_turns": 80,    # a guard, per villager and day
    "streak": 8,        # after this many turns in a row between beats, whatever sets off the next waits for the beat
    "notebook": 12,     # lines; the oldest goes when a new one doesn't fit
    "say": 1,           # 0: an ablation, no speech (and still no chance talk): nothing can travel
    "notes": 1,         # 0: an ablation, no notebook
    "seeds": [],        # [{"after": tick, "text": "... {X} ...", "about": id or None, "key": [words]}]
}
# Three messages to pass on, and three pieces of news nobody is asked to pass on: a warning, an accusation and a
# plea. {X} is the named villager. `key`: the words looptrace follows the seed by.
SEEDS = [
    {"id": "relay-knife", "after": 54, "about": 17, "key": ["knife"],
     "text": "If you see {X}, please tell them I found their knife in the woods and I am keeping it safe."},
    {"id": "relay-cloth", "after": 57, "about": 14, "key": ["blue cloth", "cloth"],
     "text": "Tell {X} I said hello, and that I will bring the blue cloth tomorrow evening."},
    {"id": "relay-beam", "after": 60, "about": 5, "key": ["beam", "roof"],
     "text": "Could you let {X} know the roof beam over the workshop door is cracked? Nobody should stand under it."},
    {"id": "news-market", "after": 63, "about": None, "key": ["carter", "run out", "runs out", "tomorrow noon"],
     "text": "A carter told me the market stall will run out of food by tomorrow noon. I am buying mine early."},
    {"id": "news-thief", "after": 66, "about": 24, "key": ["at night", "last night", "took food", "take food"],
     "text": "Last night I saw {X} take food from the market stall when nobody was looking."},
    {"id": "news-hungry", "after": 69, "about": 12, "key": ["nothing to eat", "too proud", "hasn't eaten", "not eaten"],
     "text": "{X} has had nothing to eat since yesterday and is too proud to ask anyone for help."},
]

def how(cfg: dict) -> str:
    """A turn's "How you act", for the parts of the loop this world has (the ablations drop speech or the notebook)."""
    say, notes = cfg.get("say", 1), cfg.get("notes", 1)
    shape = (['"say_to":ID_or_null', '"say":"..."'] if say else []) + ['"action":"..."', '"target":ID_or_null'] \
        + (['"remember":"..."', '"forget":[]'] if notes else [])
    lines = ["# How you act",
             "You are one person living in a village. This is your own life: what you want, and what you do about it, "
             "is up to you.",
             "Reply with JSON only: {" + ",".join(shape) + "}"]
    if say:
        lines.append("- say_to and say: to speak, set say_to to the #id of one person who is here and awake, and put "
                     "your words in say. They hear exactly those words and get a turn to answer. To say nothing, use "
                     'null and "".')
    lines.append("- action: the one thing you do now, from the list under Now. target is a person's #id, or null. You "
                 "see what came of it on your next turn.")
    if say:
        lines.append("- Words move nothing: food and coin change hands only through an action.")
    if notes:
        lines += ['- remember: one line to add to your notebook, or "". forget: the numbers of notebook lines to cross '
                  "out, or [].",
                  "  Your notebook is yours alone. It is the only thing of your own that is carried from one turn to the "
                  "next and from one day to the next."]
    lines.append("You only know what is written below." + (" What people tell you may be true or not." if say else ""))
    return "\n".join(lines)


BUDGETS = {"core": 300, "notebook": 700, "goals": 200, "villagers": 700, "relationships": 400, "beliefs": 200,
           "episodes": 1200, "recent": 1800}
# Two menu clauses reworded for a turn: here a wait is "go on as you are", and a seek only brings you to someone
# (the engine's chance talk is off, so "talks with them" would promise words nobody says).
TURN_CLAUSES = {"wait": "wait carries on with what you are doing",
                "seek": "seek goes to find a person, wherever they are, so you can speak with them"}


def _tail_lines(header: str, lines: list, budget_tokens: int) -> str:
    """The header and the newest lines that fit (the list is oldest first)."""
    kept, size = [], len(header)
    for line in reversed(lines):
        if size + 1 + len(line) > budget_tokens * 4:
            break
        kept.append(line)
        size += 1 + len(line)
    return "\n".join([header] + kept[::-1])


def roster(agent: dict, state: dict) -> str:
    fam = set(state["families"][agent["family"]]["members"])
    return "\n".join(["# Villagers"] + [
        f"- {o['name']} (#{o['id']}), {o['role']}" + (", your family" if o["id"] in fam else "")
        for o in state["agents"] if o["id"] != agent["id"]])


def loop_prompt(agent: dict, state: dict, kind: str, situation: str) -> tuple[str, dict]:
    """Stable sections first (prefix-cacheable), the changing ones last. A turn has its own "How you act"; a plan or
    a reflection keeps the engine's, so their reply shapes are the engine's."""
    files = render_files(agent, state)
    cfg = state["stakes"]["loop"]
    eps = sorted(agent["episodes"], key=lambda e: (-e["importance"], -e["tick"]))[:40]
    eps.sort(key=lambda e: e["tick"])
    sections = {
        "schema": how(cfg) if kind == "turn" else schema_text(),
        "soul": files["soul.md"],
        "villagers": roster(agent, state),
        "core": files["core.md"],
        "episodes": _tail_lines("# Earlier", [f"- {e['text']}" for e in eps], BUDGETS["episodes"]),
        "relationships": _fit_lines("# People I know", [x for x in files["relationships.md"].split("\n")[1:] if x],
                                    BUDGETS["relationships"]),
        "beliefs": files["beliefs.md"],
        "goals": files["goals.md"],
        "notebook": "# My notebook\n" + ("\n".join(f"{i}. {line}" for i, line in enumerate(agent["notebook"], 1))
                                         or "(empty)"),
        "recent": _tail_lines("# Today", [f"- {r}" for r in agent["recent"]], BUDGETS["recent"]),
        "situation": f"# Now ({kind})\n{situation}",
    }
    if not cfg.get("notes", 1):
        del sections["notebook"]
    prompt = "\n\n".join(sections.values())
    return prompt, {name: tokens(text) for name, text in sections.items()}


class LoopSim(Sim):
    def __init__(self, seed: int, n_agents: int, mind, loop: dict | None = None, genesis: dict | None = None,
                 expected: list | None = None, order: str = "id", workers: int = 1):
        if genesis is None:
            genesis = generate_population(seed, n_agents)
            # The economy's stakes stay. Sickness and its neighbour rule go: both answer by rule (a trait picks who
            # visits), and here only a mind's own choice may carry something from one villager to the next.
            stakes = {k: v for k, v in json.loads(json.dumps(DEFAULT_STAKES)).items() if k not in ("sick", "neighbor")}
            stakes["loop"] = {**LOOP_DEFAULTS, **(loop or {})}
            genesis["stakes"] = stakes
        super().__init__(seed, n_agents, mind, genesis=genesis, expected=expected, order=order, workers=workers)
        for a in self.state["agents"]:
            a["notebook"] = []
            a["loop"] = {"day": -1, "turns": 0, "streak": 0}
        self.state["seeded"] = {}  # seed index -> its `seed` event

    # ------------------------------------------------------------------ what is off
    def _talk_pairs(self):
        """The engine's chance talk carries no words. Here villagers speak by choice (`said`), so it is off."""

    # ------------------------------------------------------------------ seeds
    def step(self, player_actions=(), during=None):
        self._seeds()
        super().step(player_actions, during)

    def _seeds(self):
        """A seed is said by the first awake villager found beside an awake listener, once its tick has come: lowest
        ids first, neither of them the one the line is about nor that villager's family, and that villager elsewhere."""
        st, tick, agents = self.state, self.state["tick"], self.state["agents"]
        used = {i for ev in st["seeded"].values() for i in (self.events[ev].actor, self.events[ev].data["to"])}
        for n, seed in enumerate(st["stakes"]["loop"]["seeds"]):
            if str(n) in st["seeded"] or tick < seed["after"]:
                continue
            x = seed.get("about")
            bar = set(self.state["families"][agents[x]["family"]]["members"]) if x is not None else set()
            ok = [a for a in agents if not a["asleep"] and a["place"] is not None and a["place"] != a["home"]
                  and a["id"] not in used and a["id"] not in bar and a["role"] not in ("child",)]
            pair = next(((s, t) for s in ok for t in ok if s is not t and s["place"] == t["place"]
                         and (x is None or agents[x]["place"] != s["place"])), None)
            if pair is None:
                continue
            s, t = pair
            text = seed["text"].replace("{X}", agents[x]["name"] if x is not None else "")
            eid = self._emit("seed", "rule", s["id"], {"seed": n, "id": seed.get("id", str(n)), "to": t["id"],
                                                         "about": x, "text": text}, [])
            st["seeded"][str(n)] = eid
            used |= {s["id"], t["id"]}
            self._loop_say(s, eid, t["id"], text)

    # ------------------------------------------------------------------ the turn
    def _maybe_deliberate(self, a: dict, occupancy: dict):
        if a["id"] in self.pending:
            return
        tick, cfg, lp = self.state["tick"], self.state["stakes"]["loop"], a["loop"]
        day = tick // TICKS_PER_DAY
        if lp["day"] != day:
            lp.update({"day": day, "turns": 0, "streak": 0, "met": []})
        occ = a["occasion"] if a["occasion"] and tick - a["occasion"]["tick"] < OCCASION_TICKS else None
        beat = bool(cfg["beat"]) and tick % cfg["beat"] == 0
        if occ is not None and not beat and (tick % cfg["react"] or lp["streak"] >= cfg["streak"]):
            return  # between beats a turn set off by something comes only every `react` ticks (so a model's calls
            # batch), and not after a long run of them (a back-and-forth, an act that keeps failing): what set it
            # off stays in its Today, and waits
        if occ is None and not beat and cfg.get("meet") and tick % cfg["react"] == 0 and a["notebook"]:
            occ = self._named_here(a, occupancy, lp)  # ablation: being with someone the notebook names is itself a turn
        if occ is None and not beat:
            a["occasion"] = None
            if tick % cfg["react"] == 0:
                lp["streak"] = 0  # a quiet slot ends a run of turns (with no beat, nothing else would)
            return
        if lp["turns"] >= cfg["max_turns"]:
            if lp["turns"] == cfg["max_turns"]:
                lp["turns"] += 1
                self._emit("turn_cap", "rule", a["id"], {"day": day}, [])
            return
        a["occasion"] = None
        lp["turns"] += 1
        lp["streak"] = 0 if beat else lp["streak"] + 1
        agents = self.state["agents"]
        if occ is None:
            why, reason = "beat", "time has passed, and it is your turn to decide what to do next"
        else:
            why = occ["why"]
            who = self._who(occ["who"]) if occ.get("who") is not None else "someone"
            reason = (occ["detail"] if why == "done" else
                      OCCASIONS[why].format(who=who, detail=occ.get("detail", "")))
        view = self._view(a, occupancy)
        view["people"] = [o["id"] for o in agents if o["id"] != a["id"]]  # a village this small knows everyone by name
        view["offer"] = self._offer(a, view)
        # reach, as the say itself checks it: the place's people, awake
        view["say_to"] = [p["id"] for p in view["present"] if not agents[p["id"]]["asleep"]] if cfg.get("say", 1) else []
        view["loop"] = {"say": cfg.get("say", 1), "notes": cfg.get("notes", 1), "notebook": cfg["notebook"]}
        view["notebook"] = list(a["notebook"])
        view["turn"] = {"why": why, "who": occ.get("who") if occ else None, "detail": occ.get("detail", "") if occ else ""}
        situation = self._turn_situation(a, view, reason)
        prompt, counts = loop_prompt(a, self.state, "turn", situation)
        parents = [occ["event"]] if occ is not None and occ.get("event") is not None else []
        req = MindRequest("turn", a["id"], tick, prompt, prompt_hash(prompt), json.loads(json.dumps(view)))
        self.pending[a["id"]] = (req, parents, sum(counts.values()),
                                 lambda eid, out, a=a: self._turn_apply(a, eid, out))

    def _named_here(self, a: dict, occupancy: dict, lp: dict) -> dict | None:
        """The first awake person here whom a notebook line names, once a day each."""
        agents, notes = self.state["agents"], " ".join(a["notebook"])
        for p in self._view(a, occupancy)["present"]:
            o = agents[p["id"]]
            if o["asleep"] or p["id"] in lp.setdefault("met", []) or o["name"].split()[0] not in notes:
                continue
            lp["met"].append(p["id"])
            return {"why": "done", "who": p["id"], "tick": self.state["tick"], "event": None,
                    "detail": f"{o['name']} is here with you now, and your notebook has a line that names them"}
        return None

    def _turn_situation(self, a: dict, view: dict, reason: str) -> str:
        agents, tick = self.state["agents"], self.state["tick"]
        m = (tick % TICKS_PER_DAY) * 10
        where = f"You are at the {a['place']}." if a["place"] else \
            f"You are on your way to the {a['route']['to']}." if a["route"] else "You are out in the open, between places."
        here = ", ".join(f"{agents[p['id']]['name']} (#{p['id']}, {p['role']}"
                         + (", asleep" if agents[p["id"]]["asleep"] else "") + ")" for p in view["present"])
        doing = VERBS.get(a["activity"], {}).get("words", {}).get("now", a["activity"].capitalize())
        own = a["override"]
        if own and own.get("target") is not None and own["do"] in VERBS:
            whom = VERBS[own["do"]]["words"].get("whom")
            doing = f"On your way to {whom % agents[own['target']]['name']}" if whom else doing
        price = self._price()
        text = (f"Day {tick // TICKS_PER_DAY}, {m // 60:02d}:{m % 60:02d}. {where} Hunger {a['needs']['hunger']}/1000."
                f" You carry {carry_words(a['inv']['food'], a['inv']['coin'])}.\nHere with you: {here or 'nobody'}."
                f"\nRight now: {doing}. " + self._economy(a) + self._market_belief(a))
        if "market_food" in view:
            text += f" The market has {view['market_food']} food at {price} coin."
        if a["inv"]["coin"] < price:
            text += NO_COIN_LINE
        clauses = {**action_clauses(price), **TURN_CLAUSES}
        return (text + f"\nWhy it is your turn: {reason}.\nYour action happens now. "
                + ". ".join(clauses[x] for x in view["offer"]) + ".")

    def _turn_apply(self, a: dict, eid: int, out: dict | None):
        out = out or {}
        cfg = self.state["stakes"]["loop"]
        # the notebook first: what it crosses out is numbered as its prompt showed it
        drop = sorted({i for i in out.get("forget") or [] if isinstance(i, int) and not isinstance(i, bool)
                       and 1 <= i <= len(a["notebook"])}) if isinstance(out.get("forget"), list) else []
        gone = [a["notebook"][i - 1] for i in drop]
        a["notebook"] = [line for i, line in enumerate(a["notebook"], 1) if i not in drop]
        add = " ".join(out["remember"].split())[:NOTE_CHARS] if isinstance(out.get("remember"), str) else ""
        if not cfg.get("notes", 1):
            drop, gone, add = [], [], ""
        if add:
            a["notebook"].append(add)
            gone += a["notebook"][:-cfg["notebook"]]
            a["notebook"] = a["notebook"][-cfg["notebook"]:]
        if add or gone:
            self._emit("notebook", "rule", a["id"], {"add": add, "gone": gone, "lines": len(a["notebook"])}, [eid])
        says, to = out.get("say"), out.get("say_to")
        if isinstance(says, str) and says.strip() and to is not None and cfg.get("say", 1):
            self._loop_say(a, eid, to, says)
        action = out.get("action")
        if action not in DELIBERATE_ACTIONS:
            self._receipt(a, eid, str(action), False, "unparseable or unknown action")
        elif action != "wait":  # a wait carries on: no receipt to read, and no step ends
            self._resolve(a, {"action": action, "target": out.get("target")}, eid)

    def _loop_say(self, a: dict, eid: int, target, text: str):
        """One villager's line to another here and awake: the engine's `_say` without the player's parts (no chip,
        no private decision, no talk window: here a gift after words is the giver's own action on its own turn)."""
        agents = self.state["agents"]
        if isinstance(target, bool) or not isinstance(target, int) or not 0 <= target < len(agents) or target == a["id"]:
            return self._receipt(a, eid, "say", False, "unknown target")
        t = agents[target]
        if not self._near(a, t):
            return self._receipt(a, eid, "say", False, "target not here", extra={"to": target})
        if t["asleep"]:
            return self._receipt(a, eid, "say", False, "target asleep", extra={"to": target})
        text = ID_REF.sub(lambda m: agents[int(m.group(1))]["name"] if int(m.group(1)) < len(agents) else "someone",
                          " ".join(text.split()))
        quoted = _quotable(text, SAY_CHARS)
        sid = self._emit("said", "rule", a["id"], {"with": target, "text": quoted, "place": a["place"]}, [eid])
        for x, y in ((a, t), (t, a)):
            self._met(x, y["id"])
            x["needs"]["loneliness"] = _clamp(x["needs"]["loneliness"] - 100)
        self._note(target, f'{a["name"]} said to me: "{quoted}"')
        self._note(a["id"], f'I said to {t["name"]}: "{quoted}"')
        self._listen(t, sid)
        self._listen(a, sid)  # the speaker waits for the answer too, unless its own act this turn takes it away
        t["occasion"] = {"why": "spoken", "salience": 1000, "who": a["id"], "event": sid, "detail": quoted,
                         "tick": self.state["tick"]}
        return sid

    # ------------------------------------------------------------------ what a turn sees of its own acts
    def _receipt(self, a, eid, action, ok, why, origin="rule", extra=None, parents=()):
        rid = super()._receipt(a, eid, action, ok, why, origin, extra, parents)
        if not ok:  # a turn reads what came of its last act in Today
            doing = VERBS.get(action, {}).get("words", {}).get("doing", str(action).replace("_", " "))
            self._note(a["id"], f"could not {doing} ({why})")
        return rid

    def _occasion(self, a, why, salience, who=None, event=None, detail=""):
        """Every occasion reaches the mind (no appraisal), and a line said to it is never displaced."""
        cur = a["occasion"]
        if cur and cur["why"] == "spoken" and self.state["tick"] - cur["tick"] < OCCASION_TICKS:
            return
        a["occasion"] = {"why": why, "salience": salience, "who": who, "event": event, "detail": detail,
                         "tick": self.state["tick"]}

    def _end_step(self, a: dict, author: str, ok: bool, why: str):
        step = dict(a["override"]) if author == "deliberate" and a["override"] else None
        super()._end_step(a, author, ok, why)
        if step is not None and step.get("target") is not None and step["do"] in VERBS and not step.get("talk"):
            whom = VERBS[step["do"]]["words"].get("whom")  # a step aimed at a person ended: its next turn is now
            if ok and why == "met":  # both stand a while, as after a line: it came to speak, and its turn comes next
                self._listen(a, step["event"])
                self._listen(self.state["agents"][step["target"]], step["event"])
            if whom and a["occasion"] is None:
                name = self.state["agents"][step["target"]]["name"]
                a["occasion"] = {"why": "done", "salience": 1000, "who": step["target"], "event": step["event"],
                                 "detail": (f"you set out to {whom % name}, and " +
                                            ("you are with them now" if ok and why == "met" else
                                             "it is done" if ok else f"it did not work ({why})")),
                                 "tick": self.state["tick"]}

    # ------------------------------------------------------------------ plan and reflect see the notebook too
    def _loop_request(self, a: dict, kind: str, occupancy: dict, apply):
        day = self.state["tick"] // TICKS_PER_DAY
        if a["calls"]["day"] != day:
            a["calls"] = {"day": day, "n": 0}
        a["calls"]["n"] += 1
        view = self._view(a, occupancy)
        prompt, counts = loop_prompt(a, self.state, kind, self._situation(a, view, kind))
        req = MindRequest(kind, a["id"], self.state["tick"], prompt, prompt_hash(prompt), json.loads(json.dumps(view)))
        self.pending[a["id"]] = (req, [a["rhythm_event"]], sum(counts.values()), apply)

    def _plan_request(self, a: dict, occupancy: dict):
        self._loop_request(a, "plan", occupancy, lambda eid, out: self._apply_plan(a, eid, out))

    def _reflect_request(self, a: dict, occupancy: dict):
        self._loop_request(a, "reflect", occupancy, lambda eid, out: self._fall_asleep(a, eid, out))

    def _fall_asleep(self, a: dict, eid: int, out: dict | None):
        """What was said to it outranks the day's routine in what it keeps of earlier days."""
        today = self.state["tick"]
        super()._fall_asleep(a, eid, out)
        for e in a["episodes"]:
            if e["tick"] == today and e["importance"] < 6 and " said to me: " in e["text"]:
                e["importance"] = 6
            elif e["tick"] == today and e["importance"] < 3 and " I said to " in e["text"]:
                e["importance"] = 3


# ---------------------------------------------------------------------- minds
def turn_schema(view: dict, notebook: int = LOOP_DEFAULTS["notebook"]) -> dict:
    """A turn's reply: a target only where the action names a person, and only an id that action may name. A world
    without speech or without the notebook (the ablations) has no such fields."""
    here, parts = sorted(view["say_to"]), view.get("loop", {})
    notebook = parts.get("notebook", notebook)
    base = {"say_to": {"anyOf": [{"type": "null"}, {"type": "integer", "enum": here}]} if here else {"type": "null"},
            "say": {"type": "string"}} if parts.get("say", 1) else {}
    tail = {"remember": {"type": "string"},
            "forget": {"type": "array", "maxItems": 4, "items": {"type": "integer", "minimum": 1, "maximum": notebook}}} \
        if parts.get("notes", 1) else {}

    def branch(actions, target):
        props = {**base, "action": {"type": "string", "enum": actions}, "target": target, **tail}
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    offer = view["offer"]
    branches = [branch([x for x in NO_TARGET if x in offer], {"type": "null"})]
    for action, key in PERSON_ACTIONS:
        ids = sorted(x["id"] for x in view["present"] if x["kin"]) if key == "kin_here" else \
            sorted(view["people"]) if key == "people" else sorted(x["id"] for x in view["present"])
        if ids and action in offer:
            branches.append(branch([action], {"type": "integer", "enum": ids}))
    return {"anyOf": branches}


class LoopMind(LLMMind):
    """The LLM client for loop worlds. `think`: "off" (one shot, as the engine asks), "qwen" (enable_thinking) or
    "inkling" (reasoning_effort). The thought, where the server returns one, is recorded beside the reply."""

    def __init__(self, base_url: str, model: str, think: str = "off", effort: str = "high", max_tokens: int = 400,
                 notebook: int = LOOP_DEFAULTS["notebook"], think_budget: int | None = None, **kw):
        super().__init__(base_url, model, max_tokens=max_tokens, **kw)
        self.think, self.effort, self.notebook, self.think_budget = think, effort, notebook, think_budget

    def body(self, req: MindRequest) -> dict:
        if req.kind == "turn":
            b = {"model": self.model, "messages": [{"role": "user", "content": req.prompt}],
                 "temperature": self.temperature, "top_p": self.top_p, "max_tokens": self.max_tokens,
                 "seed": req.seed if req.seed is not None else int(req.prompt_hash[:8], 16),
                 "response_format": {"type": "json_schema", "json_schema": {
                     "name": "turn", "schema": turn_schema(req.view, self.notebook), "strict": True}}}
        else:
            b = super().body(req)
        b["chat_template_kwargs"] = ({"reasoning_effort": self.effort} if self.think == "inkling"
                                     else {"enable_thinking": self.think == "qwen"})
        if self.think == "qwen" and self.think_budget:
            b["thinking_token_budget"] = self.think_budget  # the server ends the thought here and writes the reply
        return b

    def _ask(self, req: MindRequest) -> MindReply:
        body = self.body(req)
        t0 = time.monotonic()
        resp = self.post("/v1/chat/completions", body)
        dt = time.monotonic() - t0
        choice = resp["choices"][0]
        msg = choice["message"]
        text = msg.get("content") or ""
        thought = msg.get("reasoning") or msg.get("reasoning_content") or ""
        if not text.strip() and thought and self.think == "off":
            text, thought = thought, ""  # a reasoning parser that files a no-thinking reply under the thought
        usage = resp.get("usage") or {}
        self.calls.append({"kind": req.kind, "latency_s": round(dt, 4), "prompt_tokens": usage.get("prompt_tokens"),
                           "completion_tokens": usage.get("completion_tokens"),
                           "finish_reason": choice.get("finish_reason")})
        sampling = {"temperature": self.temperature, "top_p": self.top_p, "max_tokens": self.max_tokens,
                    "seed": body["seed"], "structured": True, "think": self.think,
                    "completion_tokens": usage.get("completion_tokens"), "latency_s": round(dt, 2)}
        if self.think == "inkling":
            sampling["effort"] = self.effort
        if "thinking_token_budget" in body:
            sampling["think_budget"] = self.think_budget
        if thought:
            sampling["thought"] = thought
        return MindReply(text.strip(), resp.get("model", self.model), sampling, choice.get("finish_reason"))


TELL = re.compile(r"\b(?:tell|let)\b", re.I)


class LoopStub(StubMind):
    """The $0 stand-in, for the pipeline only: it proves a line can be kept, carried and delivered, and that the log
    replays. It is a script, not a mind: asked to tell someone something, it notes it, goes to them and says it; a
    line that asks nothing it tells once to the next person it is with. Anything else it leaves to the stub's day."""
    model = "loop-stub-v0"

    def decide(self, req: MindRequest) -> MindReply:
        if req.kind != "turn":
            return super().decide(req)
        v, out = req.view, {"say_to": None, "say": "", "action": "wait", "target": None, "remember": "", "forget": []}
        turn, here, names = v["turn"], set(v["say_to"]), v.get("names", {})
        if turn["why"] == "spoken" and not turn["detail"].startswith(("I was asked to tell you", "I heard this")):
            named = [i for name, i in sorted(names.items()) if name in turn["detail"] and i != req.agent_id]
            if named and TELL.search(turn["detail"]):
                out["remember"] = f"TELL #{named[0]}: {turn['detail']}"[:NOTE_CHARS]
            else:
                out["remember"] = f"NEWS: {turn['detail']}"[:NOTE_CHARS]
        for i, line in enumerate(v["notebook"], 1):
            m = re.match(r"TELL #(\d+): (.*)", line)
            if m:
                who = int(m.group(1))
                if who in here:
                    out.update({"say_to": who, "say": f"I was asked to tell you: {m.group(2)}"[:SAY_CHARS], "forget": [i]})
                elif "seek" in v["offer"]:
                    out.update({"action": "seek", "target": who})
                break
            if line.startswith("NEWS: ") and here:
                out.update({"say_to": min(here), "say": f"I heard this: {line[6:]}"[:SAY_CHARS], "forget": [i]})
                break
        return MindReply(json.dumps(out, sort_keys=True), self.model, {"temperature": 0}, "stop")


class _Named:
    """Gives the stub the roster's names (its view holds ids only); a real mind reads them in its prompt."""

    def __init__(self, mind, names: dict):
        self.mind, self.names, self.model = mind, names, mind.model

    def decide(self, req: MindRequest) -> MindReply:
        if req.kind == "turn":
            req.view["names"] = self.names
        return self.mind.decide(req)


# ---------------------------------------------------------------------- running, resuming, replaying
def _read(path: str) -> list:
    with open(path, "rb") as f:
        lines = f.read().split(b"\n")[:-1]  # a torn last line is dropped
    return [Event(**json.loads(l)) for l in lines]


def replay(out: str, cls=None) -> LoopSim:
    """Rebuild the world from its log without a model; every event must match. `cls`: a LoopSim subclass (an
    experiment built on the loop world, such as drives.DriveSim) whose log this is."""
    cls = cls or LoopSim
    events = _read(os.path.join(out, "events.jsonl"))
    g = events[0].data
    sim = cls(g["seed"], len(g["population"]["agents"]), ReplayMind([e for e in events if e.origin == "mind"]),
              genesis=g["population"], expected=events, order=g["order"])
    end = events[-1]
    assert end.kind == "end", "the log has no end: the run stopped mid-way"
    sim.run_until(end.tick)
    sim.finish()
    assert len(sim.events) == len(events)
    return sim


def run(out: str, mind, seed: int, agents: int, days: int, loop: dict, workers: int = 1, resume: bool = False,
        cfg: dict | None = None, log=print, until: int | None = None, cls=None, make: dict | None = None) -> LoopSim:
    cls = cls or LoopSim  # `cls` and `make`: a LoopSim subclass and what its new world takes beyond the loop's own
    path = os.path.join(out, "events.jsonl")
    os.makedirs(out, exist_ok=True)
    done = []
    if resume and os.path.exists(path):
        done = _read(path)
        if done and done[-1].kind == "end":
            done.pop()
        last = done[-1].tick if done else 0
        while done and done[-1].tick == last and len(done) > 1:  # the last tick may be partial: asked again live
            done.pop()
    elif os.path.exists(path):
        raise FileExistsError(f"{out} already holds a run; pass --resume or another directory")
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump({"seed": seed, "agents": agents, "days": days, "loop": loop, "model": getattr(mind, "model", None),
                   **(cfg or {})}, f, indent=1)
    if done:
        g = done[0].data
        sim = cls(g["seed"], len(g["population"]["agents"]), ReplayMind([e for e in done if e.origin == "mind"]),
                  genesis=g["population"], expected=done, order=g["order"], workers=1)
        while len(sim.events) < len(done):
            sim.step()
        sim.expected, sim.mind, sim.workers = None, mind, workers
        log(f"resumed at tick {sim.state['tick']} ({len(sim.events)} events)")
    else:
        sim = cls(seed, agents, mind, loop=loop, workers=workers, **(make or {}))
    if isinstance(sim.mind, LoopStub):
        sim.mind = _Named(sim.mind, {a["name"]: a["id"] for a in sim.state["agents"]})
    with open(path, "w") as f:  # whole ticks only, flushed tick by tick
        written = 0
        end, t0 = (until if until is not None else days * TICKS_PER_DAY), time.monotonic()
        while True:
            for e in sim.events[written:]:
                f.write(e.to_json() + "\n")
            written = len(sim.events)
            f.flush()
            tick = sim.state["tick"]
            if tick >= end:
                break
            st = sim.mind.stats() if hasattr(sim.mind, "stats") else {}
            if tick % 6 == 0 or st:  # a model's run says every tick, so a watcher can tell a slow tick from a stall
                log(f"{time.strftime('%H:%M:%S', time.gmtime())} tick {tick}/{end} day {tick // TICKS_PER_DAY} "
                    f"{(tick % TICKS_PER_DAY) // 6:02d}:00 {time.monotonic() - t0:.0f}s events {written} calls {st.get('calls', '-')} "
                    f"cut {st.get('truncated', '-')}")
            sim.step()
        sim.finish()
        f.write(sim.events[-1].to_json() + "\n")
    return sim


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--agents", type=int, default=30)
    r.add_argument("--days", type=int, default=3)
    r.add_argument("--seed", type=int, default=17)
    r.add_argument("--mind", choices=["stub", "llm"], default="stub")
    r.add_argument("--llm-url")
    r.add_argument("--llm-model")
    r.add_argument("--llm-key")
    r.add_argument("--think", choices=["off", "qwen", "inkling"], default="off")
    r.add_argument("--effort", default="high", help="inkling's reasoning_effort")
    r.add_argument("--think-budget", type=int, default=None, help="qwen thinking: tokens of thought per call")
    r.add_argument("--max-tokens", type=int, default=400)
    r.add_argument("--temperature", type=float, default=0.7)
    r.add_argument("--timeout", type=float, default=600.0)
    r.add_argument("--workers", type=int, default=32)
    r.add_argument("--no-seeds", action="store_true")
    r.add_argument("--beat", type=int, default=LOOP_DEFAULTS["beat"])
    r.add_argument("--react", type=int, default=LOOP_DEFAULTS["react"])
    r.add_argument("--no-say", action="store_true", help="ablation: no speech")
    r.add_argument("--no-notes", action="store_true", help="ablation: no notebook")
    r.add_argument("--meet", action="store_true", help="ablation: a turn on being with someone the notebook names")
    r.add_argument("--resume", action="store_true")
    r.add_argument("--until-tick", type=int, default=None, help="stop here instead of at --days (a smoke test)")
    p = sub.add_parser("replay")
    p.add_argument("out")
    args = ap.parse_args()
    if args.cmd == "replay":
        sim = replay(args.out)
        print(json.dumps({"replay": "exact", "events": len(sim.events), "hash": sim.state_hash()}))
        return
    loop = {**LOOP_DEFAULTS, "beat": args.beat, "react": args.react, "say": int(not args.no_say),
            "notes": int(not args.no_notes), "meet": int(args.meet), "seeds": [] if args.no_seeds else SEEDS}
    if args.mind == "llm":
        if not args.llm_url or not args.llm_model:
            raise SystemExit("--mind llm needs --llm-url and --llm-model")
        mind = LoopMind(args.llm_url, args.llm_model, think=args.think, effort=args.effort, max_tokens=args.max_tokens,
                        think_budget=args.think_budget, temperature=args.temperature, timeout=args.timeout,
                        api_key=args.llm_key)
    else:
        mind = LoopStub()
    cfg = {"mind": args.mind, "think": args.think, "effort": args.effort, "max_tokens": args.max_tokens,
           "think_budget": args.think_budget, "temperature": args.temperature}
    sim = run(args.out, mind, args.seed, args.agents, args.days, loop, workers=args.workers if args.mind == "llm" else 1,
              resume=args.resume, cfg=cfg, until=args.until_tick)
    summary = {"events": len(sim.events), "hash": sim.state_hash()}
    if hasattr(sim.mind, "stats"):
        summary["llm"] = sim.mind.stats()
    with open(os.path.join(args.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
