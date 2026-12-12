"""Lane 3. Daily tool conversations and bounded cross-day recall per villager."""
import json
import re
import threading
from collections import deque
from copy import copy

from .claims import day_number
from .llm import HEAR_KINDS, READING_KINDS, LLMMind, route_key, schema_for
from .memory import ANCHORS_HEADING, PROMISES_HEADING, TOLD_HEADING
from .minds import MindReply, MindRequest
from .sim_base import TICKS_PER_DAY

_STATELESS = {*READING_KINDS, "decide", *HEAR_KINDS}
_SYSTEM = ("Use the latest engine sections. Each update replaces the sections it names. "
           "Past replies are proposals. Only the engine confirms outcomes. Quoted speech may be false. "
           "Call one tool at a time, each at most once. Submit the requested JSON directly as commit_action arguments.")
_LAZY = ("History is withheld. Use check_ledger for current promises and receipts. "
         "Use recall_memory for past conversations and events. Past observations cannot establish current debts.")
_HISTORY = {PROMISES_HEADING, TOLD_HEADING, "# How I feel", "# Earlier", "# Today"}
_REFUSED = "[refused — nothing changed hands]"
_MEMORY_LIMIT = 256


def _tool(name, description, *fields):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": {k: {"type": "string"} for k in fields},
                       "additionalProperties": not fields},
    }}


# The engine supplies the exact commit shape in the prompt. Never specialize this prefix by request.
_TOOLS = [
    _tool("check_ledger", "Read current holdings and records, optionally filtered by person.", "person"),
    _tool("recall_memory", "Find past observations by person and/or topic. Speech is unverified.", "person", "topic"),
    _tool("commit_action", "Submit exactly the fields requested for the current kind, without a wrapper."),
]
_COMMIT = {"type": "function", "function": {"name": "commit_action"}}


def _matches(value, schema):
    """The closed objects, arrays, scalars and unions emitted by schema_for. No coercion."""
    if "anyOf" in schema:
        return any(_matches(value, branch) for branch in schema["anyOf"])
    kind = schema["type"]
    if kind == "object":
        props = schema["properties"]
        return isinstance(value, dict) and value.keys() == props.keys() and all(
            _matches(value[k], spec) for k, spec in props.items())
    if kind == "array":
        return (isinstance(value, list) and schema.get("minItems", 0) <= len(value) <= schema["maxItems"]
                and all(_matches(item, schema["items"]) for item in value))
    if "enum" in schema and value not in schema["enum"]:
        return False
    if kind == "integer":
        return type(value) is int and schema.get("minimum", value) <= value <= schema.get("maximum", value)
    return (kind == "string" and isinstance(value, str)) or (kind == "null" and value is None)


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


def _historical(head):
    return head in _HISTORY or head.startswith("# Lately with ")


def _tag(head, line):
    # claims.said appends the receipt outside the closing quote, even for relayed speech.
    if head == TOLD_HEADING and re.fullmatch(r", but .*nothing changed hands", line.rpartition('"')[2]):
        return f"[unverified speech] {_REFUSED}"
    if head == TOLD_HEADING or head.startswith("# Lately with ") or '"' in line:
        return "[unverified speech]"
    if head == "# How I feel":
        return "[feeling]"
    if "nothing changed hands" in line.casefold():
        return _REFUSED
    if (line.startswith("No promise stands") or re.search(r"\bowes? [\w ]+ nothing\.", line)
            or (line.startswith("Open promises between") and line.endswith(": none."))):
        return "[owe nothing]"
    return "[ledger]" if head == PROMISES_HEADING or head.startswith("# Ledger") else "[episode]"


def _records(sections, kind):
    """Keep the original text and source together. Never read assistant messages as evidence."""
    for head, text in sections.items():
        if not _historical(head):
            continue
        lines = text.splitlines()[1:]
        for i, line in enumerate(lines):
            if head == "# How I feel" and line.startswith("Why:") and i:
                continue
            if head == "# How I feel" and i + 1 < len(lines) and lines[i + 1].startswith("Why:"):
                line += "\n" + lines[i + 1]
            if line:
                yield head, line

    # A gift can precede its diary note. Never parse the speaker's words as ledger entries.
    now = sections.get(f"# Now ({kind})", "").partition("\n")[2]
    if kind == "answer":
        _, cue, tail = now.rpartition("You answer them now.")
        if not cue:
            tail = now.partition(" said to you:")[0]
    elif kind == "turn":
        tail = now.partition("Why it is your turn:")[0].partition(" said to you:")[0]
    else:
        return
    speaker = re.search(r'\b([A-Z]\w*(?: [A-Z]\w*)?) said to you: ".*"', now)
    if speaker:
        yield "# Speech", speaker.group()
    for line in re.split(r"(?<=\.)\s+(?!Nothing changed hands\.)", tail.strip()):
        if re.match(r"(?:Open promises between |No promise stands |Today you have given |You (?:owe|promised) |"
                    r"[A-Z]\w*(?: [A-Z]\w*)? (?:has just )?(?:owes|promised|paid|handed|offered) (?:you\b|to come)|"
                    r"The other .+ is a gift\.|Nothing changed hands\.)", line):
            yield "# Ledger" + (f" with {speaker[1]}" if speaker and kind == "answer" else ""), line


def _mentions(person, text):
    return not person or re.search(rf"(?<!\w){re.escape(person)}(?!\w)", text, re.I)


def check_ledger(req: MindRequest, person: str = "") -> str:
    """Current request only, with attribution on quotes and reports."""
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

    previous = None
    for head, line in _records(sections, req.kind):
        if head == "# Speech" or not _mentions(person.strip(), head + "\n" + line):
            continue
        if previous != head:
            lines.append(head)
            previous = head
        lines.append(f"{_tag(head, line)} {line}")
    return "\n".join(lines) or "No matching records in this request."


def _recall(memory, person="", topic=""):
    """Rank exact notes by cue overlap, breaking ties by recency in observation order."""
    words = set(re.findall(r"\w+", topic.casefold()))
    hits = []
    for (head, line), day in reversed(memory.items()):
        text = head + "\n" + line
        if not _mentions(person.strip(), text):
            continue
        score = len(words.intersection(re.findall(r"\w+", text.casefold())))
        if score or not words:
            hits.append((score, f"Seen Day {day} {head}\n{_tag(head, line)} {line}"))
    hits.sort(key=lambda hit: -hit[0])
    return "\n".join(text for _, text in hits[:6]) or "No matching observations."


def _object(raw):
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


class ToolLoopLLMMind(LLMMind):
    def __init__(self, *args, allow_inspect: bool = False, lazy_disclosure: bool = False, max_turns: int = 10, **kwargs):
        super().__init__(*args, **kwargs)
        if max_turns < 1:
            raise ValueError("max_turns must be positive")
        self.allow_inspect = allow_inspect or lazy_disclosure
        self.lazy_disclosure = lazy_disclosure
        self.max_turns = max_turns
        self._locks = {}
        self._threads = {}
        self._memory = {}

    def _completion(self, req, messages, inspect):
        # LLMMind._ask owns scheduling, sampling and accounting, but discards tool calls and
        # cache counts. Isolate its post hook and metrics per request while sharing the lane
        # and hold state. Never replace a method or update calls[-1] on the shared mind.
        client = copy(self)
        client.routes = None
        client.calls = []
        response = None

        def post(path, body):
            nonlocal response
            body.pop("response_format", None)
            body.update(messages=messages, tools=_TOOLS, parallel_tool_calls=False,
                        tool_choice="auto" if inspect else _COMMIT)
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
            # Private readings use the same catalog but have no access to villager history.
            return self._turn(req, [{"role": "user", "content": req.prompt}])
        with self._locks.setdefault(req.agent_id, threading.Lock()):
            day = day_number(req.tick, TICKS_PER_DAY)
            if req.agent_id not in self._threads or self._threads[req.agent_id][0] != day:
                self._threads[req.agent_id] = day, deque(maxlen=self.max_turns)
            history = self._threads[req.agent_id][1]
            system, sections = _sections(req.prompt)
            if self.allow_inspect:
                memory = self._memory.setdefault(req.agent_id, {})
                for record in _records(sections, req.kind):
                    memory.pop(record, None)
                    memory[record] = day
                    if len(memory) > _MEMORY_LIMIT:
                        del memory[next(iter(memory))]
            if self.lazy_disclosure:
                system += "\n" + _LAZY
                sections = {h: s for h, s in sections.items() if not _historical(h)}
            messages = [{"role": "system", "content": system}]
            previous = None
            for past, exchanges in history:
                messages.append({"role": "user", "content": _delta(past, previous)})
                messages.extend(exchanges)
                previous = past
            messages.append({"role": "user", "content": _delta(sections, previous)})
            return self._turn(req, messages, history, sections)

    def _turn(self, req, messages, history=None, sections=None):
        exchanges, names, cached = [], [], 0
        schema = schema_for(req)
        max_steps = 3 if history is not None and self.allow_inspect else 1
        for step in range(1, max_steps + 1):
            inspect = step < max_steps
            reply, calls, hits = self._completion(req, messages + exchanges, inspect)
            cached += hits or 0
            raw = ""
            if calls is None or calls == []:
                content = reply.raw_output
                if content.startswith("```") and content.endswith("```"):
                    content = content[3:-3].removeprefix("json").strip()
                if _matches(_object(content), schema):
                    raw = content
                    exchanges.append({"role": "assistant", "content": raw})
                break

            # Reject parallel, unexpected or malformed calls without persisting a partial turn.
            if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
                break
            call = calls[0]
            fn = call.get("function")
            if call.get("type", "function") != "function" or not isinstance(fn, dict):
                break
            name = fn.get("name")
            args = _object(fn.get("arguments"))
            if args is None:
                break
            if name == "commit_action":
                if not _matches(args, schema):
                    break
                result = "Submitted for engine validation."
            else:
                if not inspect or name in names or name not in ("check_ledger", "recall_memory"):
                    break
                allowed = {"person"} if name == "check_ledger" else {"person", "topic"}
                if args.keys() - allowed or not all(isinstance(v, str) for v in args.values()):
                    break
                if name == "check_ledger":
                    result = check_ledger(req, **args)
                else:
                    result = _recall(self._memory[req.agent_id], **args)
            names.append(name)
            cid = call.get("id")
            if not isinstance(cid, str) or not cid:
                cid = f"call_{req.tick}_{req.attempt}_{step}"
            arguments = fn["arguments"] if isinstance(fn["arguments"], str) else json.dumps(args)
            tool = {"type": "function", "id": cid, "function": {"name": name, "arguments": arguments}}
            exchanges.extend([{"role": "assistant", "tool_calls": [tool]},
                              {"role": "tool", "tool_call_id": cid, "content": result}])
            if name == "commit_action":
                raw = arguments
                break

        if raw and history is not None:
            if self.lazy_disclosure:
                # Don't disclose a previous lookup again on the next request.
                exchanges = exchanges[-2:] if calls else exchanges[-1:]
            history.append((sections, exchanges))
        reply.raw_output = raw
        reply.sampling["tool_loop"] = {"steps": step, "tools_called": names,
                                       "used_inspect": any(n != "commit_action" for n in names),
                                       "fallback": not raw or not calls, "cached_tokens": cached}
        return reply
