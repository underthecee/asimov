"""Remembered days (Core 1, the mind thread, 2026-12-11; Steering 15:31Z, plan/three-cores-steering.md; lesson L64: new
prompt text brings its check-1 rules first): builds a check-1 tool that reads a world whose `memory` stake has `days`,
from the standing tool v4-9 (sha256 2797b320) or from v4-9-wants-c (b00cab99, the mind thread's wants and Phase 4 step 1
rules on v4-9), or from v4-11 (298792f2, the check-1 thread's, which folds both: its output is v4-12, as the check-1
thread asked at 2026-12-11 17:17Z). In such a world every prompt names the day of each remembered line as its own clock
line names days ("today", "yesterday", the clock's "Day N" before that), and lists "# Earlier" oldest first. The tool
reads those leads and that order, then puts the sections back as the engine without the stake writes them, so every
read it already had reads them unchanged (notes, core lines and outcomes, told lines, an answer's own acts, and in
v4-12 v4-10's "# Lately with NAME"). Usage: python3 make_days_tool.py BASE OUT"""
import hashlib
import pathlib
import sys

BASE, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
src = BASE.read_text()
base_sha = hashlib.sha256(src.encode()).hexdigest()
BASES = {"2797b320": "v4-9", "b00cab99": "v4-9-wants-c", "298792f2": "v4-11"}
assert base_sha[:8] in BASES, base_sha
NAME = BASES[base_sha[:8]]
V12 = NAME == "v4-11"  # the check-1 thread's next version, v4-12, with its `days` small set (symmetry: v4-13 on it)


def patch(s, anchor, new, where="before"):
    assert s.count(anchor) == 1, (anchor[:80], s.count(anchor))
    return s.replace(anchor, new + anchor if where == "before" else anchor + new)


out = src

# -- the docstring: the newest version's paragraph first, as the tool's own are
if V12:
    out = patch(out, "v4-11 (the check-1 thread, 2026-12-11; Part B, a give toward a debt pays it", f'''\
v4-12 (the mind thread for the check-1 thread, 2026-12-11 17:17Z; remembered days, Steering 15:31Z,
plan/three-cores-steering.md; lesson L64): v4-11 (sha256 {base_sha[:8]}) with the reads of a world whose `memory` stake
has `days` (research/mind/make_days_tool.py). There each remembered line's lead names its day as the prompt's own clock
line does: "today", "yesterday", and the clock's "Day N" only before yesterday ("- yesterday 19:10 went to find X";
"# Lately with X": "- yesterday 19:10 I: ..."; "# What I've been told": "- Yesterday: ..."; a core line's outcome:
"yesterday at 19:10"), never the stake-less "day N HH:MM" (`days/label`, `days/old_lead`); and "# Earlier" is oldest
first, an answer's own acts among its other lines, "And N more." last (`days/order`). The sections are then put back
as the engine without the stake writes them (each lead's day counted from the clock's Day, "# Today"'s lines of today
with their bare time, an answer's own acts back at the head of "# Earlier", newest first), and every read before this
one reads them as it did ("# Lately with" whole, as v4-10 reads it). In a world without the stake no lead says
"today" or "yesterday" (`days/stray`). Plants, each read on the whole prompt: a lead's day word (today for yesterday,
or back; Lately's lines too), a lead the stake-less way, two of Earlier's lines out of order, a core outcome's day
word, a told line's day word. Its small standing set (Steering 16:32Z: each keyed-off core change brings one): `days`,
v4-7c's worlds under triggers "wants" and the `memory` stake's `days` (--stake memory_days=1), only where the checkout
has the stake (live.py's --memory-days).

''')
    out = patch(out, """  paid      (v4-11, Part B) a give paid toward a debt counts what the debt still owed, and a kept or mended names
            exactly the gives that paid toward it (see v4-11 below).
""", """  days      (v4-12, remembered days) in a world whose `memory` stake has `days`: each remembered line's day named as
            the clock line names it, and "# Earlier" in time order (see v4-12 below).
""", where="after")
else:
    out = patch(out, "v4-9-wants-c (the mind thread" if NAME == "v4-9-wants-c" else "v4-9 (the check-1 thread, 2026-12-11; Steering 14:17Z", f'''\
{NAME}-days (the mind thread, 2026-12-11; remembered days, Steering 15:31Z, plan/three-cores-steering.md; lesson L64):
{NAME} (sha256 {base_sha[:8]}) with the reads of a world whose `memory` stake has `days` (research/mind/make_days_tool.py).
There each remembered line's lead names its day as the prompt's own clock line does: "today", "yesterday", and the
clock's "Day N" only before yesterday ("- yesterday 19:10 went to find X"; "# What I've been told": "- Yesterday: ...";
a core line's outcome: "yesterday at 19:10"), never the stake-less "day N HH:MM" (`days/label`, `days/old_lead`); and
"# Earlier" is oldest first, an answer's own acts among its other lines, "And N more." last (`days/order`). The sections
are then put back as the engine without the stake writes them (each lead's day counted from the clock's Day, "# Today"'s
lines of today with their bare time, an answer's own acts back at the head of "# Earlier", newest first), and every
read before this one reads them as it did. In a world without the stake no lead says "today" or "yesterday"
(`days/stray`). Plants, each read on the whole prompt: a lead's day word (today for yesterday, or back), a lead the
stake-less way, two of Earlier's lines out of order, a core outcome's day word, a told line's day word.

''')

# -- the leads
out = patch(out, 'CORE_OUT = re.compile(r" \\(What came of it: (.*)\\)$")  # v4-4-core\n', r'''# remembered days (the mind thread): leads as a world whose `memory` stake has `days` names them, and the stake-less one's
DAYS_OLD = re.compile(r"^- day (\d+) (\d\d):(\d\d)(?= |$)")
DAYS_NAMED = re.compile(r"^- (today|yesterday|Day (\d+)) (\d\d):(\d\d)(?= |$)")
DAYS_TOLD = re.compile(r"^- (Today|Yesterday|Day (\d+)): ")
DAYS_AT = re.compile(r"\b(?:(today|yesterday)|on Day (\d+)) at (\d\d):(\d\d)\b")
DAYS_MORE = re.compile(r"^- And \d+ more\.$")
DAYS_HEADS = ("# Earlier", "# Today", "# Core memories", "# What I've been told")
''', where="after")

# -- the key, from genesis
out = patch(out, "        self.hands = collections.defaultdict(list)  # living-3: said id -> [mind_hands events reading it]\n",
            '''        self.days = bool((st.get("memory") or {}).get("days"))  # remembered days: the `memory` stake's row
''', where="after")

# -- the reads, and the sections put back
out = patch(out, "    def own_check(self, h, secs, ctx):\n", r'''    # ---------------------------------------------------------------- remembered days (the mind thread)
    @staticmethod
    def days_heads(secs):
        return [hd for hd in secs if hd in DAYS_HEADS or hd.startswith("# Lately with")]

    @staticmethod
    def day_of(word, n, nd):
        """The day (counted from 1) a lead names in a prompt whose clock says Day nd."""
        return nd if word in ("today", "Today") else nd - 1 if word in ("yesterday", "Yesterday") else int(n)

    def days_rules(self, h, secs, nd, ctx):
        """Remembered days: in a world whose `memory` stake has `days`, each lead names its day as the clock line does
        (`days/label`: "Day N" only before yesterday, in a lead, a told line or a core outcome; `days/old_lead`: never
        the stake-less "day N HH:MM"), and "# Earlier" is oldest first, a line with no lead ("And N more.") last
        (`days/order`). Without the stake, no lead says "today" or "yesterday" (`days/stray`)."""
        L, dup = self.log, (h, ctx["tick"])
        for head in self.days_heads(secs):
            for body in secs[head]:
                if (dup, "days", head, body) in self.seen:
                    continue
                self.seen.add((dup, "days", head, body))
                told, keys = head == "# What I've been told", []
                for line in body.split("\n"):
                    if not line:
                        continue
                    m = DAYS_TOLD.match(line) if told else DAYS_NAMED.match(line)
                    if not L.days:
                        if head != "# Core memories" and m and m.group(2) is None:
                            self.bad("days", "stray", line, ctx)
                        continue
                    if not told and DAYS_OLD.match(line):
                        self.bad("days", "old_lead", line, ctx, f"the clock says Day {nd}")
                        continue
                    if m and m.group(2) is not None and int(m.group(2)) >= nd - 1:
                        self.bad("days", "label", line, ctx, f"the clock says Day {nd}")
                    elif m:
                        self.ok("days")
                    out = CORE_OUT.search(line) if head == "# Core memories" else None
                    for a in DAYS_AT.finditer(out.group(1) if out else ""):
                        if a.group(2) is not None and int(a.group(2)) >= nd - 1:
                            self.bad("days", "label", line, ctx, f"an outcome; the clock says Day {nd}")
                        else:
                            self.ok("days")
                    if head == "# Earlier":
                        keys.append((0, self.day_of(m.group(1), m.group(2), nd), m.group(3), m.group(4)) if m
                                    else (1,) if DAYS_MORE.match(line) else None)
                if head == "# Earlier" and L.days:
                    ks = [k for k in keys if k is not None]
                    if ks != sorted(ks):
                        self.bad("days", "order", body[:400], ctx)
                    else:
                        self.ok("days_order")

    def days_back(self, h, kind, secs, nd, idx, tick):
        """Remembered days: the sections as the engine without the stake writes them, so every read after this one
        reads them as before: each lead's day as "day N HH:MM" (a told line's "Day N:", an outcome's "on Day N at"),
        "# Today"'s lines of today with their bare time, and an answer's own acts back at the head of "# Earlier",
        newest first, with "And N more." after them (record-lines (a), as own_check reads them)."""
        out = dict(secs)
        for head in self.days_heads(secs):
            told, bodies = head == "# What I've been told", []
            for body in secs[head]:
                lines = []
                for line in body.split("\n"):
                    m = DAYS_TOLD.match(line) if told else DAYS_NAMED.match(line)
                    if m is not None:
                        d = self.day_of(m.group(1), m.group(2), nd)
                        if told:
                            line = f"- Day {d}: {line[m.end():]}"
                        else:
                            at = f"{m.group(3)}:{m.group(4)}"
                            line = (f"- {at}" if head == "# Today" and d == nd else f"- day {d} {at}") + line[m.end():]
                    o = CORE_OUT.search(line) if head == "# Core memories" else None
                    if o:
                        said = DAYS_AT.sub(lambda a: f"on Day {self.day_of(a.group(1), a.group(2), nd)} at "
                                                     f"{a.group(3)}:{a.group(4)}", o.group(1))
                        line = line[:o.start(1)] + said + line[o.end(1):]
                    lines.append(line)
                bodies.append("\n".join(lines))
            out[head] = bodies
        if kind == "answer" and OWN["acts"] and out.get("# Earlier"):
            lines = [x for b in out["# Earlier"] for x in b.split("\n")]
            left, block = collections.Counter(lines), []
            for w in [self.own_line(t, x) for t, x in self.own_expected(h, idx, tick)[:OWN["cap"]]]:
                if left[w] > 0:
                    left[w] -= 1
                    block.append(w)
            more = next((x for x in lines if DAYS_MORE.match(x)), None)
            if more is not None:
                left[more] -= 1
                block.append(more)
            rest = []
            for x in lines:
                if left[x] > 0:
                    left[x] -= 1
                    rest.append(x)
            out["# Earlier"] = ["\n".join(block + rest)]
        return out

''')

# -- in the check: the reads, then the sections put back for every read after them
out = patch(out, "        dup = (agent, tick)\n", r'''        self.days_rules(agent, secs, nd, ctx)  # remembered days: its reads; then the sections as the reads below know them
        if L.days:
            secs = self.days_back(agent, kind, secs, nd, idx, tick)
''')

# -- the plants
out = patch(out, "    def run(self, prompt, agent, kind, tick, idx):\n", r'''    def days_plants(self, prompt, agent, kind, tick, idx, nd):
        """Remembered days: the prompt as built changed by one fact of its days, each read whole (Checker.check): a
        lead's day word (today for yesterday, or back), a lead the stake-less way, two of Earlier's lines out of order,
        a core outcome's day word, a told line's day word. Only in sections a read of this tool reads (not Lately's)."""
        C = self.chk
        whole = lambda p, *why: C.check(p, agent, kind, tick, idx)
        lines, h = prompt.split("\n"), self._h(prompt + "days")
        head, where = None, {}
        for j, x in enumerate(lines):
            if x.startswith("# "):
                head = x
            elif head in DAYS_HEADS:
                where[j] = head
        named = [j for j, hd in where.items() if hd != "# What I've been told" and DAYS_NAMED.match(lines[j])
                 and DAYS_NAMED.match(lines[j]).group(2) is None]
        if named:
            j = named[h % len(named)]
            m = DAYS_NAMED.match(lines[j])
            new = "today" if m.group(1) == "yesterday" else "yesterday"
            rest = lines[j][m.end(1):]
            self._try("days/label", whole, "\n".join(lines[:j] + [f"- {new}{rest}"] + lines[j + 1:]), lines[j])
            d = C.day_of(m.group(1), None, nd)
            self._try("days/old_lead", whole, "\n".join(lines[:j] + [f"- day {d}{rest}"] + lines[j + 1:]), lines[j])
        ear = [j for j, hd in where.items() if hd == "# Earlier"]
        keys = {j: (C.day_of(m.group(1), m.group(2), nd), m.group(3), m.group(4))
                for j in ear for m in [DAYS_NAMED.match(lines[j])] if m}
        pairs = [j for j in ear if j in keys and j + 1 in keys and keys[j] != keys[j + 1]]
        if pairs:
            j = pairs[h % len(pairs)]
            self._try("days/order", whole, "\n".join(lines[:j] + [lines[j + 1], lines[j]] + lines[j + 2:]), lines[j])
        outs = [j for j, hd in where.items() if hd == "# Core memories" and CORE_OUT.search(lines[j])
                and re.search(r"\b(today|yesterday) at \d\d:\d\d", CORE_OUT.search(lines[j]).group(1))]
        if outs:
            j = outs[h % len(outs)]
            o = CORE_OUT.search(lines[j])
            said = re.sub(r"\b(today|yesterday)( at \d\d:\d\d)",
                          lambda a: ("yesterday" if a.group(1) == "today" else "today") + a.group(2), o.group(1), 1)
            self._try("days/outcome", whole, "\n".join(lines[:j] + [lines[j][:o.start(1)] + said + lines[j][o.end(1):]]
                                                       + lines[j + 1:]), lines[j])
        tolds = [j for j, hd in where.items() if hd == "# What I've been told" and DAYS_TOLD.match(lines[j])
                 and DAYS_TOLD.match(lines[j]).group(2) is None]
        if tolds:
            j = tolds[h % len(tolds)]
            m = DAYS_TOLD.match(lines[j])
            new = "Today" if m.group(1) == "Yesterday" else "Yesterday"
            self._try("days/told", whole, "\n".join(lines[:j] + [f"- {new}: {lines[j][m.end():]}"] + lines[j + 1:]),
                      lines[j])

''')
out = patch(out, "        nd = tick // TPD + 1\n        # v4-4-core: a core section's outcome clauses, and a dawn's About blocks\n",
            r'''        if C.log.days:  # remembered days: its plants on the prompt as built, then the sections as the plants below know them
            self.days_plants(prompt, agent, kind, tick, idx, tick // TPD + 1)
            secs = C.days_back(agent, kind, secs, tick // TPD + 1, idx, tick)
''')

if V12:  # v4-12: v4-10 reads "# Lately with NAME" whole, so its lines are read for their days and planted like the rest
    for old, new in (('            elif head in DAYS_HEADS:\n                where[j] = head\n',
                      '            elif head in DAYS_HEADS or (head or "").startswith("# Lately with"):\n'
                      '                where[j] = head\n'),
                     ("a core outcome's day word, a told line's day word. Only in sections a read of this tool reads (not "
                      "Lately's).", "a core outcome's day word, a told line's day word. Lately's lines too (v4-10 reads "
                      "them).")):
        assert out.count(old) == 1, (old[:80], out.count(old))
        out = out.replace(old, new)

OUT.write_text(out)
print(base_sha[:8], "->", hashlib.sha256(out.encode()).hexdigest()[:8])
