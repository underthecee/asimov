"""Opt-in per-villager chat history for the thread ablation. No simulation state."""
import re
import threading
from collections import defaultdict
from copy import copy
from dataclasses import dataclass, field

from .llm import LLMMind, ROLE_KINDS, route_key
from .memory import ANCHORS_HEADING, SCHEMA
from .minds import MindReply, MindRequest
from .sim_base import TICKS_PER_DAY

# Life calls have a different second sentence and grammar. Keep the shared village
# rules fixed, and always send the engine's exact instructions for this call.
_RULES = "\n".join(line for line in SCHEMA.splitlines() if not line.startswith("For kind="))
_CHARACTER = ROLE_KINDS["voice"] + ROLE_KINDS["turn"]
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


@dataclass
class _Thread:
    lock: threading.Lock = field(default_factory=threading.Lock)
    day: int = -1
    compactions: int = 0
    digest: str = ""
    turns: list = field(default_factory=list)  # (user, assistant, slow sections actually sent)


class ThreadedLLMMind(LLMMind):
    def __init__(self, *args, thread_mode: str = "daily_sanitized", max_turns: int = 12, **kwargs):
        if thread_mode not in ("daily_sanitized", "unbounded"):
            raise ValueError("thread_mode must be daily_sanitized or unbounded")
        if type(max_turns) is not int or max_turns < 1:
            raise ValueError("max_turns must be a positive integer")
        super().__init__(*args, **kwargs)
        self.thread_mode = thread_mode
        self.max_turns = max_turns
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
        messages.append(user)
        reply, cached = self._complete(req, messages)

        # A failed call must leave the last successful context intact.
        history.append((user, {"role": "assistant", "content": reply.raw_output}, changed))
        thread.turns, thread.digest = history, digest
        thread.day = max(day, thread.day)
        thread.compactions += int(rollover)
        reply.sampling["thread"] = {"mode": self.thread_mode, "turns": len(history), "day": day,
                                    "compactions": thread.compactions, "cached_tokens": cached}
        return reply

    def _complete(self, req: MindRequest, messages: list) -> tuple[MindReply, int | None]:
        # Use LLMMind's body/served, lane, hold, transport and sampling verbatim.
        # A shallow copy shares its semaphore and hold state but isolates this
        # call's post hook and metrics: another worker may append to self.calls.
        client = copy(self)
        client.routes = None  # already resolved, including a route to self
        client.calls = []
        cached = None

        def post(path, body):
            nonlocal cached
            body["messages"] = messages
            response = self.post(path, body)
            usage = response.get("usage") or {}
            if isinstance(usage, dict):
                cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
            return response

        client.post = post
        reply = LLMMind._ask(client, req)
        self.calls.append({**client.calls[0], "cached_tokens": cached})
        return reply, cached
