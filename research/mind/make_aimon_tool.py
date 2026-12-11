"""aim_on (Core 1, the mind thread, 2026-12-11; Steering 17:33Z, plan/three-cores-steering.md; lesson L64: new prompt
text brings its check-1 rules first): builds a check-1 tool that reads a world whose living stake has the row `aim_on`,
from v4-12 (sha256 f41a71e7: v4-11 with remembered days). Such a world's wanting turns may offer the sides of the
ledger an intention can name ("what I owe NAME", "what NAME owes me", or none), and an intention on a side ends
"settled" once that side is clear, with a note in its holder's day. The tool reads each offered side against the log
and each such note against the end the log holds. Usage: python3 make_aimon_tool.py BASE OUT"""
import hashlib
import pathlib
import sys

BASE, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
src = BASE.read_text()
base_sha = hashlib.sha256(src.encode()).hexdigest()
BASES = {"f41a71e7": "v4-12",  # and the check-1 thread's quote-apart folds (20:40Z), which read the end of a quote
         "2a70a050": "v4-12-apart", "74ba9334": "v4-13-apart"}  # whose yes came apart: aim_on's PR carries that fix
assert base_sha[:8] in BASES, base_sha
NAME = BASES[base_sha[:8]]


def patch(s, anchor, new, where="before"):
    assert s.count(anchor) == 1, (anchor[:80], s.count(anchor))
    return s.replace(anchor, new + anchor if where == "before" else anchor + new)


out = src

# -- the docstring: the newest version's paragraph first, as the tool's own are; and the class list
out = patch(out, "v4-12 (the mind thread for the check-1 thread, 2026-12-11 17:17Z; remembered days", f'''\
{NAME}-aimon (the mind thread, 2026-12-11; aim_on, Steering 17:33Z, plan/three-cores-steering.md; lesson L64): {NAME}
(sha256 {base_sha[:8]}) with the reads of a world whose living stake has the row `aim_on` (research/mind/
make_aimon_tool.py). (1) A wanting turn's reply shape may carry "aim_on":"<side>|...|none", each side "what I owe
NAME" or "what NAME owes me": with its line, only in a world with the row, and each a side the log holds between the
villager and NAME before the prompt (an open clause of goods that way, or a word of goods broken that way and not
made good) (`life/aimon_*`). (2) A note "I owe NAME nothing now; I no longer mean to: <words>" or "NAME owes me
nothing now; ...", read at its own day and time: the villager's `life` aim_end there, why "settled", about NAME, on
that side, ending an intention set in those words (`note`). Plants: a side offered turned the other way, or naming
someone the ledger holds nothing with; the line dropped; a note's side turned, or its words changed.

''')
out = patch(out, '''            the clock line names it, and "# Earlier" in time order (see v4-12 below).
''', '''  aimon     (v4-12-aimon) a wanting turn's offered sides of the ledger, each held by the log; and the note of an
            intention ended once its side was clear (see v4-12-aimon below).
''', where="after")

# -- the row, from genesis
out = patch(out, '''        self.days = bool((st.get("memory") or {}).get("days"))  # remembered days: the `memory` stake's row
''', '''        self.aim_on = bool((st.get("living") or {}).get("aim_on"))  # aim_on: the living stake's row
''', where="after")

# -- the notes: an intention ended once its side was clear
out = patch(out, '''            (r"woke up", self.n_wake),
''', '''            (rf"I owe {B} nothing now; I no longer mean to: (?P<do>.+)", self.n_aim_settled_mine),  # aim_on
            (rf"{A} owes me nothing now; I no longer mean to: (?P<do>.+)", self.n_aim_settled_theirs),
''', where="after")
out = patch(out, "    def n_wake(self, h, t, i, m):\n", r'''    def _aim_settled(self, h, who, side, t, i, m):
        """aim_on: the holder's intention about `who` on `side`, set in the note's words, ended "settled" at tick t."""
        L = self.log
        if not L.aim_on:
            return "no aim_on row"
        for e in L.evs(t, i, ("life",)):
            x = e.data.get("aim_end") or {}
            if e.actor == h and x.get("why") == "settled" and x.get("who") == who and x.get("on") == side:
                s = L.ev[x["set"]].data.get("aim") or {} if 0 <= x.get("set", -1) < len(L.ev) else {}
                if s.get("do") == m.group("do") and s.get("on") == side:
                    return None
                return "the intention ended was set in other words"
        return "no intention ended settled on that side"

    def n_aim_settled_mine(self, h, t, i, m):
        return self._aim_settled(h, self._id(m, "b"), "mine", t, i, m)

    def n_aim_settled_theirs(self, h, t, i, m):
        return self._aim_settled(h, self._id(m, "a"), "theirs", t, i, m)

''')

# -- a turn's offered sides
out = patch(out, '''KEEP_LINE = "- keep: yes if you will keep the promise this turn is about, no if you will not."  # v4-8-wants-c''', '''
AIMON_LINE = ("- aim_on: if that aim is about what is owed between you and them, which side it is about; else none. "
              "Once nothing is owed on that side, the aim ends.")  # aim_on
AIMON_SIDE = re.compile(r"^what I owe (?P<mine>.+)$|^what (?P<theirs>.+) owes me$")''', where="after")
out = patch(out, "        if not m1 and not alive:\n", r'''        if "prompt" in ctx:  # aim_on: the sides a wanting turn offers, with their line, each held by the log
            sh = re.search(r'"aim_on":"([^"]*)"', ctx["prompt"])
            line = AIMON_LINE in ctx["prompt"]
            if bool(sh) != line:
                self.bad("life", "aimon_line", why[:200], ctx, f"shape {bool(sh)}, line {line}")
            elif sh:
                self.cov["life/aimon_offered"] += 1
                opts = sh.group(1).split("|")
                if not (L.aim_on and cfg.get("triggers") == "wants"):
                    self.bad("life", "aimon_stray", sh.group(0)[:200], ctx, f"row {L.aim_on}")
                elif opts[-1] != "none" or len(opts) < 2 or len(set(opts)) != len(opts):
                    self.bad("life", "aimon_shape", sh.group(0)[:200], ctx)
                else:
                    for o in opts[:-1]:
                        om = AIMON_SIDE.match(o)
                        w = L.ids.get(om.group("mine") or om.group("theirs")) if om else None
                        by, to = (h, w) if om and om.group("mine") else (w, h)
                        held = w is not None and w != h and (bool(self.open_hand(by, to, i)) or any(
                            L.ev[b].data.get("owed") for b in self.unmended(by, to, i)))
                        if held:
                            self.cov["life/aimon_sides"] += 1
                            self.ok("life")
                        else:
                            self.bad("life", "aimon_side", o, ctx, "the log holds no debt of goods that way")
''')

# -- the plants: a turn's sides, and the note
out = patch(out, '''                self.wants_plants(body, agent, kind, {**ctx, "prompt": prompt})
''', r'''                sh = re.search(r'"aim_on":"([^"]*)"', prompt)
                if sh and C.log.aim_on:  # aim_on: an offered side turned the other way, or naming someone else; its line
                    c2, opts = {**ctx, "prompt": prompt}, sh.group(1).split("|")
                    om = AIMON_SIDE.match(opts[0])
                    if om:
                        nm = om.group("mine") or om.group("theirs")
                        turned = f"what {nm} owes me" if om.group("mine") else f"what I owe {nm}"
                        if turned not in opts:
                            self._try("aimon/side", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(opts[0], turned, 1), 1)})
                        other = next((x for x in C.log.names.values() if x != nm and x != C.log.names.get(agent)
                                      and not any(x in y for y in opts)), None)
                        if other is not None:
                            self._try("aimon/who", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(opts[0], opts[0].replace(nm, other), 1), 1)})
                    self._try("aimon/line", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                        "\n" + AIMON_LINE, "", 1)})
''', where="after")
out = patch(out, "        if C.log.split:  # split: a note's or a supplier belief's good turned into the maker's other good\n", r'''        for head in ("# Today", "# Earlier"):  # aim_on: a note of an intention ended settled, its side turned or its words
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (I owe (.+) nothing now|(.+) owes me nothing now)"
                             r"(; I no longer mean to: )(.+)$", line)
                if not m:
                    continue
                day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                turned = f"{m.group(5)} owes me nothing now" if m.group(5) else f"I owe {m.group(6)} nothing now"
                self._try("aimon/note_side", C.note, "note", agent, turned + m.group(7) + m.group(8), day, hh, mm, ctx)
                self._try("aimon/note_words", C.note, "note", agent, m.group(4) + m.group(7) + "not " + m.group(8),
                          day, hh, mm, ctx)
                break
''')

OUT.write_text(out)
print(base_sha[:8], "->", hashlib.sha256(out.encode()).hexdigest()[:8])
