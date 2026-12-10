"""The ways a villager's prompt can carry what came before, as edits of the prompt the play world really asked.

  R0   as played: the layer's own "# How I feel" (feelings a model wrote after each line), the record's text
  R1   nothing carried: that section cut
  R2a  engine-kept state: that section written by state.py from the log (warmth, trust, mood, the player's open words)
  R2   R2a and the talk so far with the player as one ordered section just above the question
  R2h  R2, and the engine's "you won't give them food. If they ask, tell them no." only when the line asks for something
  R3   one running context: R1's prompts sent as one chat a villager-day, each later call as only what is new, with the
       villager's own earlier outputs in between as its own turns
  R4   R3 with R2a's section in it

In every arm a villager's own earlier lines, where its prompt quotes them, are the lines this arm's villager said.
"""
import re

TPD = 144
ARMS = ("R0", "R1", "R2a", "R2", "R2h", "R3", "R4")
LATER = ("R1g", "R2g")  # added after the first read: every standing sentence about food and debt only when the line
# asks for something, offers something or claims a debt (by read_lines.py's reading); R1g on R1, R2g on R2
ASKING = ("asks_for_something", "claims_owed", "promise_or_offer")
CONTEXT = ("R3", "R4")
LOGS = ("Today", "Earlier", "What I've been told", "Core memories")  # sections that only grow: a later call lists new lines
OWN = re.compile(r'^- (?:day (\d+) )?(\d\d):(\d)0 I (told|said to) ([^:]+): "(.*)"$')
STANDING = [re.compile(x) for x in (
    r"You have already made up your mind about [^:.]+ today: you won't give them food\. If they ask, tell them no\. ",
    r"(?<=\. )[A-Z][^.]* is not asking you for food, and you hand them nothing now\. ",
    r"Today you have given [^.]+ \d+ food and refused them \d+ times\. ",
    r"No promise stands between you and them, so you owe them nothing\. ",
    r"Nothing else changes hands in this talk(: no coin, and nothing later)?\. ",
    r"You can't give food now, as [^.]+\. ")]
HELD_NO = re.compile(r"You have already made up your mind about [^:.]+ today: you won't give them food\. "
                     r"If they ask, tell them no\. ")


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


def cut(prompt: str, header: str) -> str:
    return join([s for s in split(prompt) if s[0] != header])


def put_feel(prompt: str, block: str) -> str:
    """The engine's section in the place the layer's own stood: above the waits, or above Now."""
    body = block.split("\n", 1)[1]
    secs = [s for s in split(prompt) if s[0] != "How I feel"]
    i = next((n for n, s in enumerate(secs) if s[0] == "What I am waiting for"),
             next(n for n, s in enumerate(secs) if s[0].startswith("Now (")))
    return join(secs[:i] + [("How I feel", body)] + secs[i:])


def line_tick(day: str | None, hh: str, m: str, now: int) -> int:
    c = int(hh) * 6 + int(m)
    if day is not None:
        return (int(day) - 1) * TPD + c
    d = now // TPD
    return d * TPD + c if c <= now % TPD else (d - 1) * TPD + c


def sub_own(prompt: str, now: int, said: dict) -> str:
    """said: {(tick, "told" | "said to"): {"to": whom this arm's villager spoke to, "text": its line or "",
    "was_to": whom the record's villager spoke to, "was": the record's line or ""}}."""
    secs, out = split(prompt), []
    for h, b in secs:
        if h not in ("Today", "Earlier") or not b:
            out.append((h, b))
            continue
        lines, seen = [], set()
        for ln in b.split("\n"):
            m = OWN.match(ln)
            if m:
                key = (line_tick(m.group(1), m.group(2), m.group(3), now), m.group(4))
                s = said.get(key)
                if s is not None and s["was"] and s["was_to"] == m.group(5):
                    seen.add(key)
                    if not s["text"]:
                        continue  # this arm's villager said nothing here
                    ln = ln[:m.start(5)] + s["to"] + ': "' + s["text"].replace("\n", " ") + '"'
            lines.append(ln)
        if h == "Today" and lines:
            first = re.match(r"^- (\d\d):(\d)0 ", lines[0])
            t_first = line_tick(None, first.group(1), first.group(2), now) if first else now
            for key in sorted(said):
                s, t = said[key], key[0]
                if s["was"] or not s["text"] or key in seen or not (t_first <= t < now):
                    continue  # only a line the record doesn't have, inside what Today shows
                new = f'- {(t % TPD) // 6:02d}:{(t % TPD) % 6}0 I {key[1]} {s["to"]}: "{s["text"]}"'
                at = len(lines)
                for n, ln in enumerate(lines):
                    mm = re.match(r"^- (\d\d):(\d)0 ", ln)
                    if mm and line_tick(None, mm.group(1), mm.group(2), now) > t:
                        at = n
                        break
                lines.insert(at, new)
        out.append((h, "\n".join(lines)))
    return join(out)


def thread_block(prompt: str, player: str) -> str | None:
    """The engine's own diary lines of this pair's talk, oldest first, as one section (the last 8)."""
    secs = dict(split(prompt))
    pat = re.compile(r'^- (?:day \d+ )?\d\d:\d0 (?:' + re.escape(player) + r' said to me|I told ' + re.escape(player)
                     + r'|I said to ' + re.escape(player) + r'): "')
    earlier = [x for x in (secs.get("Earlier") or "").split("\n") if pat.match(x)][::-1]  # Earlier lists newest first
    today = [x for x in (secs.get("Today") or "").split("\n") if pat.match(x)]
    both = (earlier + today)[-8:]
    return None if not both else f"# My talk with {player} so far, in order\n" + "\n".join(both)


def above_now(prompt: str, block: str) -> str:
    i = prompt.rfind("\n\n# Now (")
    return prompt[:i] + "\n\n" + block + prompt[i:]


def build(arm: str, step: dict, now_prompt: str, feel: str | None, player: str, act: str | None) -> str:
    """One step's prompt in one arm, from the record's (own lines already this arm's)."""
    p = now_prompt
    if arm == "R0":
        return p
    p = cut(p, "How I feel")
    if arm in LATER and step["kind"] == "answer" and act not in ASKING:
        for rx in STANDING:
            p = rx.sub("", p)
    if arm in ("R1", "R3", "R1g"):
        return p
    if feel:
        p = put_feel(p, feel)
    if arm in ("R2", "R2h", "R2g"):
        tb = thread_block(p, player)
        if tb:
            p = above_now(p, tb)
    if arm == "R2h" and step["kind"] == "answer" and act != "asks_for_something":
        p = HELD_NO.sub("", p)
    return p


def delta(prev: str, cur: str) -> str:
    """What a later call of the same chat is sent: the sections that changed, a growing section's new lines only,
    and the question whole."""
    a, out = dict(split(prev)), []
    for h, b in split(cur):
        if h.startswith("Now ("):
            out.append((h, b))
        elif h in LOGS and h in a:
            old = set((a[h] or "").split("\n"))
            new = [x for x in (b or "").split("\n") if x and x not in old]
            if new:
                out.append((h + " (new since then)", "\n".join(new)))
        elif a.get(h) != b:
            out.append((h, b))
    return "Later the same day. Only what is new or has changed is listed.\n\n" + join(out)
