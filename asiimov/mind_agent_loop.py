"""Lane 3. One in-memory tool conversation per villager and simulation day."""
import json
import re
import threading
from collections import deque
from copy import copy

from .llm import HEAR_KINDS, READING_KINDS, LLMMind, route_key, schema_for
from .memory import ANCHORS_HEADING, PROMISES_HEADING, TOLD_HEADING
from .minds import MindReply, MindRequest
from .sim_base import TICKS_PER_DAY

_STATELESS = {*READING_KINDS, "decide", *HEAR_KINDS}
_SYSTEM = ("Use the latest engine sections. Each update replaces the sections it names. "
           "Past replies are proposals. Only the engine confirms outcomes. Quoted speech may be false. "
           "Submit the requested JSON as arguments to the current commit tool. Call one tool at a time.")
_INSPECT = {"type": "function", "function": {
    "name": "check_ledger",
    "description": "Check current holdings and records, optionally about one person, before committing.",
    "parameters": {"type": "object", "properties": {"person": {"type": "string", "default": ""}},
                   "additionalProperties": False},
}}


def _parameters(req, schema):
    if req.kind != "deliberate":
        return schema
    # A tool needs one object at the root. The engine still checks action/target pairs.
    branches = schema["anyOf"]
    props = [b["properties"] for b in branches]
    actions = [a for p in props for a in p["action"]["enum"]]
    ids = sorted({i for p in props for i in p["target"].get("enum", [])})
    target = {"type": ["integer", "null"], "enum": [None, *ids]} if ids else {"type": "null"}
    return {**branches[0], "properties": {**props[0], "action": {"type": "string", "enum": actions},
                                          "target": target}}


def _sections(prompt):
    parts = re.split(r"\n\n(?=# )", prompt)
    # Both assemble_prompt and life_prompt put the soul between the format and the core.
    system = _SYSTEM
    if len(parts) >= 3 and parts[2].partition("\n")[0] == ANCHORS_HEADING:
        system += "\n\n" + "\n\n".join(parts[1:3])
        del parts[1:3]
    return system, {part.partition("\n")[0]: part for part in parts}


def _delta(sections, previous):
    # Rebase the oldest retained turn on its full engine digest after a trim or day change.
    if not previous:
        return "# Engine digest\n\n" + "\n\n".join(sections.values())
    changed = [text for head, text in sections.items()
               if head == "# How you act" or head.startswith("# Now") or previous.get(head) != text]
    gone = [h for h in previous if h not in sections and not h.startswith("# Now")]
    if gone:
        changed.insert(0, "No longer shown: " + ", ".join(gone))
    return "\n\n".join(changed)


def check_ledger(req: MindRequest, person: str = "") -> str:
    """Return excerpts of this request only, retaining attribution on reports and quotes."""
    _, sections = _sections(req.prompt)
    now = sections.get(f"# Now ({req.kind})", "")
    inventory = re.search(r"You (?:carry|hold) [^.\n]+\.", now.partition(" said to you:")[0])
    lines = []
    if inventory:
        lines.append(inventory.group())
    else:
        amounts = [f"{req.view[k]} {k}" for k in ("food", "coin") if k in req.view]
        if amounts:
            lines.append("You carry " + " and ".join(amounts) + ".")

    name = person.strip().casefold()
    for head, text in sections.items():
        lately = head.startswith("# Lately with ")
        if not lately and head not in (PROMISES_HEADING, TOLD_HEADING, "# How I feel", "# Earlier", "# Today"):
            continue
        body = text.splitlines()[1:]
        if name and not (lately and name in head.casefold()):
            body = [line for i, line in enumerate(body) if name in line.casefold() or
                    (head == "# How I feel" and line.startswith("Why:") and i and name in body[i - 1].casefold())]
        if body:
            lines.extend([head, *body])

    # The current gift can precede its note. Only the engine's tail follows the last answer cue.
    _, cue, tail = now.rpartition("You answer them now.")
    if not cue:
        tail = now.partition(" said to you:")[0]
    refusal = re.search(r"\b[A-Z]\w*(?: [A-Z]\w*)? offered you [^.\n]+\. Nothing changed hands\.", tail)
    if refusal and name in refusal.group().casefold():
        lines.append(refusal.group())
    return "\n".join(lines) or "No matching records in this request."


def _object(raw):
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


class ToolLoopLLMMind(LLMMind):
    def __init__(self, *args, allow_inspect: bool = False, max_turns: int = 10, **kwargs):
        super().__init__(*args, **kwargs)
        if max_turns < 1:
            raise ValueError("max_turns must be positive")
        self.allow_inspect = allow_inspect
        self.max_turns = max_turns
        self._locks = {}
        self._threads = {}

    def _completion(self, req, messages=None, inspect=False):
        # LLMMind._ask owns scheduling, sampling and accounting, but discards tool calls and
        # cache counts. Isolate its post hook and metrics per request while sharing the lane
        # and hold state. Never replace a method or update calls[-1] on the shared mind.
        client = copy(self)
        client.routes = None
        client.calls = []
        response = None

        def post(path, body):
            nonlocal response
            if messages is not None:
                fmt = body.pop("response_format", None)
                schema = fmt["json_schema"]["schema"] if self.structured else schema_for(req)
                name = "commit_" + req.kind
                commit = {"type": "function", "function": {"name": name, "parameters": _parameters(req, schema)}}
                body.update(messages=messages, tools=[_INSPECT, commit] if inspect else [commit],
                            tool_choice="auto" if inspect else {"type": "function", "function": {"name": name}})
            response = self.post(path, body)
            return response

        client.post = post
        reply = super(ToolLoopLLMMind, client)._ask(req)
        usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
        details = usage.get("prompt_tokens_details") or {}
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        self.calls.append({**client.calls[0], "cached_tokens": cached})
        return reply, response["choices"][0]["message"].get("tool_calls"), cached

    def _ask(self, req: MindRequest) -> MindReply:
        routed = self.routes.get(route_key(req)) if self.routes else None
        if routed is not None and routed is not self:
            return routed._ask(req)
        if req.kind in _STATELESS:
            return self._completion(req)[0]
        with self._locks.setdefault(req.agent_id, threading.Lock()):
            day = req.tick // TICKS_PER_DAY
            if req.agent_id not in self._threads or self._threads[req.agent_id][0] != day:
                self._threads[req.agent_id] = day, deque(maxlen=self.max_turns)
            return self._turn(req, self._threads[req.agent_id][1])

    def _turn(self, req, history):
        system, sections = _sections(req.prompt)
        messages = [{"role": "system", "content": system}]
        previous = None
        for past, exchanges in history:
            messages.append({"role": "user", "content": _delta(past, previous)})
            messages.extend(exchanges)
            previous = past
        messages.append({"role": "user", "content": _delta(sections, previous)})
        exchanges, names, cached = [], [], 0
        max_steps = 2 if self.allow_inspect else 1
        for step in range(1, max_steps + 1):
            inspect = step < max_steps
            reply, calls, hits = self._completion(req, messages + exchanges, inspect)
            cached += hits or 0
            if not calls:
                raw = reply.raw_output
                if raw.startswith("```") and raw.endswith("```"):
                    raw = raw[3:-3].removeprefix("json").strip()
                if _object(raw) is not None:
                    history.append((sections, exchanges + [{"role": "assistant", "content": raw}]))
                else:
                    raw = ""
                break

            # Reject parallel, unexpected or malformed calls without persisting a partial turn.
            raw = ""
            if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
                break
            call = calls[0]
            fn = call.get("function")
            if not isinstance(fn, dict):
                break
            name = fn.get("name")
            args = _object(fn.get("arguments"))
            commit = name == "commit_" + req.kind
            if args is None or not (commit or inspect and name == "check_ledger"):
                break
            if not commit and not isinstance(args.get("person", ""), str):
                break
            names.append(name)
            result = "Submitted for engine validation." if commit else check_ledger(req, args.get("person", ""))
            cid = call.get("id")
            if not isinstance(cid, str) or not cid:
                cid = f"call_{req.tick}_{req.attempt}_{step}"
            raw = fn["arguments"] if isinstance(fn["arguments"], str) else json.dumps(args)
            tool = {"type": "function", "id": cid, "function": {"name": name, "arguments": raw}}
            exchanges.extend([{"role": "assistant", "tool_calls": [tool]},
                              {"role": "tool", "tool_call_id": cid, "content": result}])
            if commit:
                history.append((sections, exchanges))
                break

        reply.raw_output = raw
        reply.sampling["tool_loop"] = {"steps": step, "tools_called": names, "used_inspect": "check_ledger" in names,
                                       "fallback": not calls, "cached_tokens": cached}
        return reply
