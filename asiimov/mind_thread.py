"""Opt-in per-villager chat history for the thread ablation. No simulation state."""
import math
import re
import threading
from collections import defaultdict
from copy import copy
from dataclasses import dataclass, field

from .claims import day_name
from .llm import LLMMind, ROLE_KINDS, route_key
from .memory import ANCHORS_HEADING, SCHEMA
from .minds import MindReply, MindRequest
from .sim import _parse
from .sim_base import TICKS_PER_DAY
from .sim_talk import clip_reply

# Life calls have a different second sentence and grammar. Keep the shared village
# rules fixed, and always send the engine's exact instructions for this call.
_RULES = "\n".join(line for line in SCHEMA.splitlines() if not line.startswith("For kind="))
_CHARACTER = ROLE_KINDS["voice"] + ROLE_KINDS["turn"]
_SPEECH = ("answer", "pass", "heard", "plea", "plea_back", "choose", "turn")
_TOPICS = ("food", "coin", "work", "market", "family", "home", "harvest", "promise")
_COUNTS = {"plan": ("plan", "plan blocks"), "reflect": ("core", "core memories"), "dawn": ("waits", "waits")}
_SLOW = ("# Core memories", "# People I know", "# What I believe")
_LEDGER = ("# My promises", "# Earlier", "# Today", "# What I've been told")
_DIGEST = ("# Earlier", "# My promises", "# How I feel")
_OVERRIDE = "[ENGINE LEDGER TRUTH — OVERRIDES EARLIER TURNS]"


def split_prompt_sections(prompt: str) -> dict:
    """Keep whole sections keyed by heading, including empty ones and internal blank lines."""
    sections = {part.partition("\n")[0]: part for part in re.split(r"\n\n(?=# )", prompt)}
    instructions = sections.pop("# How you act", "")
    # The name is the heading immediately before the trait anchors, never an
    # arbitrary unrecognized section (e.g. a new ledger or intentions block).
    identity = ""
    if ANCHORS_HEADING in sections:
        headings = list(sections)
        i = headings.index(ANCHORS_HEADING)
        if i:
            identity = sections.pop(headings[i - 1]) + "\n\n"
        identity += sections.pop(ANCHORS_HEADING)
    slow = {k: sections.pop(k) for k in _SLOW if k in sections}
    return {"rules": _RULES, "identity": identity, "format": instructions,
            "slow": slow, "dynamic": sections}


def _ledger(dynamic: dict) -> str:
    """Lift only holdings and ledger corrections from Now, never a speaker's quoted claims."""
    facts = [_OVERRIDE]
    now = next((v for k, v in dynamic.items() if k.startswith("# Now (")), "")
    sentences = re.split(r'(?<=[.!?])\s+|\n', re.sub(r'"[^"\n]*"', "", now))
    for sentence in sentences:
        if re.search(r"^(?:You carry |You hold |Inventory:)|nothing changed hands|didn't have|"
                     r"owe (?:you|them) nothing|no promise stands", sentence, re.IGNORECASE):
            facts.append(sentence)
    # Keep attribution on reports and diary entries. Move these sections here
    # rather than sending a second copy in the rest of the delta.
    facts.extend(dynamic.pop(k) for k in _LEDGER if k in dynamic)
    return "\n".join(facts)


def _summary(req: MindRequest, out: dict, words: list[str]) -> str:
    """Describe the model's choice, never infer a ledger outcome or quote free text."""
    facts = []
    if words:
        topics = [topic for topic in _TOPICS if topic in words]
        target = out.get("say_to")
        to = f" to {target}" if target in req.view.get("life", {}).get("say_to", ()) else ""
        facts.append("drafted a line" + to + (" mentioning " + ", ".join(topics) if topics else ""))
    if req.kind == "answer":
        if out.get("answer") in ("yes", "no"):
            facts.append("answered " + out["answer"])
        if out.get("next") in ("stay", "carry_on", "leave"):
            facts.append("chose to " + out["next"].replace("_", " "))
    elif req.kind in ("turn", "choose", "deliberate"):
        action = out.get("act" if req.kind == "choose" else "action")
        menu = req.view.get("life", req.view).get("offer", ())
        if req.kind == "choose":
            menu = req.view.get("choose", {}).get("acts", ())
        if isinstance(action, str) and action in menu:
            facts.append("selected " + action.replace("_", " "))
    elif req.kind in _COUNTS:
        key, noun = _COUNTS[req.kind]
        if isinstance(out.get(key), list):
            facts.append(f"proposed {len(out[key])} {noun}")
    return "The villager " + " and ".join(facts) + "." if facts else f"No speech recorded for {req.kind}."


def _situation(req: MindRequest, dynamic: dict) -> str:
    """Only the engine's leading location and final mood line, never quoted claims."""
    minutes = req.tick % TICKS_PER_DAY * 1440 // TICKS_PER_DAY
    clock = f"{day_name(req.tick, TICKS_PER_DAY)}, {minutes // 60:02d}:{minutes % 60:02d}."
    facts = [clock]
    now = dynamic.get(f"# Now ({req.kind})", "").partition("\n")[2]
    if now.startswith(clock + " You are "):
        facts.append(now[len(clock) + 1:].partition(".")[0] + ".")
    elif req.view.get("at_market"):
        facts.append("You are at market.")
    if "hunger" in req.view:
        facts.append(f"Hunger {req.view['hunger']}/1000.")
    if "market_food" in req.view:
        facts.append(f"The market has {req.view['market_food']} food.")
    mood = dynamic.get("# How I feel", "").rpartition("\n")[2]
    if mood.startswith("You feel "):
        facts.append(mood)
    return "[HERE AND NOW] " + " ".join(facts) + " Let a relevant detail shape your words if it fits."


@dataclass
class _Thread:
    lock: threading.Lock = field(default_factory=threading.Lock)
    day: int = -1
    compactions: int = 0
    digest: str = ""
    turns: list = field(default_factory=list)  # (user, assistant, slow sections actually sent)
    recent: str = ""  # the hybrid's only raw reply
    signatures: list[set[tuple[str, ...]]] = field(default_factory=list)
    echo: int = 0

    def observe(self, words: list[str], window: int):
        # One set per spoken line. Repetition within a line cannot trigger a hint.
        grams = {tuple(words[i:i + n]) for n in (3, 4) for i in range(len(words) - n + 1)}
        self.echo = max((len(g) for prior in self.signatures for g in grams & prior), default=0)
        self.signatures.append(grams)
        del self.signatures[:-window]


class ThreadedLLMMind(LLMMind):
    """History affects assistant messages only. Daily rollover remains engine-only.

    echo_window counts prior lines across days. A matching trigram or four-gram
    cues the next speech call. Salt and decoding penalties are independent.
    """
    def __init__(self, *args, thread_mode: str = "daily_sanitized", max_turns: int = 12,
                 history_mode: str = "raw_assistant", echo_window: int = 0, situational_salt: bool = False,
                 frequency_penalty: float | None = None, repetition_penalty: float | None = None, **kwargs):
        if thread_mode not in ("daily_sanitized", "unbounded"):
            raise ValueError("thread_mode must be daily_sanitized or unbounded")
        if type(max_turns) is not int or max_turns < 1:
            raise ValueError("max_turns must be a positive integer")
        if history_mode not in ("raw_assistant", "distilled_third_person", "hybrid_recent_1"):
            raise ValueError("invalid history_mode")
        if type(echo_window) is not int or echo_window < 0:
            raise ValueError("echo_window must be a nonnegative integer")
        if type(situational_salt) is not bool:
            raise ValueError("situational_salt must be boolean")
        if frequency_penalty is not None and (type(frequency_penalty) not in (int, float)
                                              or not -2 <= frequency_penalty <= 2):
            raise ValueError("frequency_penalty must be in [-2, 2]")
        if repetition_penalty is not None and (type(repetition_penalty) not in (int, float)
                                               or not math.isfinite(repetition_penalty) or repetition_penalty <= 0):
            raise ValueError("repetition_penalty must be finite and positive")
        super().__init__(*args, **kwargs)
        self.thread_mode = thread_mode
        self.max_turns = max_turns
        self.history_mode = history_mode
        self.echo_window = echo_window
        self.situational_salt = situational_salt
        self.penalties = {}
        if frequency_penalty is not None:
            self.penalties["frequency_penalty"] = frequency_penalty
        if repetition_penalty is not None:
            self.penalties["repetition_penalty"] = repetition_penalty
        self._threads = defaultdict(_Thread)
        self._registry_lock = threading.Lock()

    def _ask(self, req: MindRequest) -> MindReply:
        if req.kind not in _CHARACTER:  # all readings (including both hearings) and private decisions
            return super()._ask(req)
        routed = self.routes.get(route_key(req)) if self.routes else None
        if routed is not None and routed is not self:
            return routed._ask(req)
        with self._registry_lock:
            thread = self._threads[req.agent_id]
        with thread.lock:
            return self._turn(req, thread)

    def _turn(self, req: MindRequest, thread: _Thread) -> MindReply:
        day = req.tick // TICKS_PER_DAY
        daily = self.thread_mode == "daily_sanitized"
        rollover = daily and 0 <= thread.day < day
        history = thread.turns
        if daily:
            # Count the new turn in the window. Recompute what is still visible
            # so eviction of the only copy of a slow section triggers a resend.
            history = [] if rollover else history[max(0, len(history) + 1 - self.max_turns):]
        parts = split_prompt_sections(req.prompt)
        system = "\n\n".join(filter(None, (parts["rules"], parts["identity"])))
        messages = [{"role": "system", "content": system}]
        visible = {}
        for user, assistant, sent in history:
            messages.extend((user, assistant))
            visible.update(sent)
        if history and self.history_mode == "hybrid_recent_1":
            messages[-1] = {"role": "assistant", "content": thread.recent}
        changed = {k: v for k, v in parts["slow"].items() if visible.get(k) != v}
        dynamic = parts["dynamic"]
        digest = "\n\n".join(dynamic[k] for k in _DIGEST if k in dynamic) if daily else ""
        delta = []
        if rollover and thread.digest:
            delta.append("[PRIOR DAY ENGINE RECORD]\n" + thread.digest)
        if daily:
            delta.append(_ledger(dynamic))
        delta.extend((parts["format"], *changed.values(), *dynamic.values()))
        user = {"role": "user", "content": "\n\n".join(filter(None, delta))}
        # Current-call guidance expires. Do not reissue yesterday's cue as today's.
        hints = []
        speech = req.kind in _SPEECH
        if speech and self.situational_salt:
            hints.append(_situation(req, dynamic))
        echo = thread.echo if speech else 0
        if echo:
            hints.append("[VARIETY] Your last line reused a phrase. Change the wording and rhythm, "
                         "keeping the facts, commitments and required format.")
        messages.append({"role": "user", "content": "\n\n".join([user["content"], *hints])})
        reply, cached = self._complete(req, messages)

        # A failed call must leave the last successful context intact.
        assistant = self._remember(req, reply, thread)
        history.append((user, {"role": "assistant", "content": assistant}, changed))
        thread.turns, thread.digest = history, digest
        thread.day = max(day, thread.day)
        thread.compactions += int(rollover)
        reply.sampling["thread"] = {"mode": self.thread_mode, "turns": len(history), "day": day,
                                    "compactions": thread.compactions, "cached_tokens": cached}
        if self.history_mode != "raw_assistant" or self.echo_window or self.situational_salt or self.penalties:
            reply.sampling["thread"].update(history_mode=self.history_mode, echo_window=self.echo_window,
                                            echo_ngram=echo, situational_salt=self.situational_salt)
        return reply

    def _remember(self, req: MindRequest, reply: MindReply, thread: _Thread) -> str:
        if self.history_mode == "raw_assistant" and not (self.echo_window and req.kind in _SPEECH):
            return reply.raw_output
        out = _parse(reply) or {}
        line = out.get("say" if req.kind == "turn" else "says") if req.kind in _SPEECH else None
        words = re.findall(r"\w+", clip_reply(" ".join(line.split())).casefold()) if isinstance(line, str) else []
        if words and self.echo_window:
            thread.observe(words, self.echo_window)
        if self.history_mode == "hybrid_recent_1":
            thread.recent = reply.raw_output
        return reply.raw_output if self.history_mode == "raw_assistant" else _summary(req, out, words)

    def _complete(self, req: MindRequest, messages: list) -> tuple[MindReply, int | None]:
        # A shallow copy shares its semaphore and hold state but isolates this
        # call's post hook and metrics: another worker may append to self.calls.
        client = copy(self)
        client.routes = None  # already resolved, including a route to self
        client.calls = []
        cached = None
        penalties = self.penalties.copy() if req.kind in _SPEECH else {}
        if req.frequency_penalty_milli:
            penalties.pop("frequency_penalty", None)  # engine retry wins

        def post(path, body):
            nonlocal cached
            body["messages"] = messages
            body.update(penalties)
            response = self.post(path, body)
            usage = response.get("usage") or {}
            if isinstance(usage, dict):
                cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
            return response

        client.post = post
        reply = LLMMind._ask(client, req)
        reply.sampling.update(penalties)
        self.calls.append({**client.calls[0], "cached_tokens": cached})
        return reply, cached
