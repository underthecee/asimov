"""Every character the client's scripts put on screen is one Godot 4.3's bundled font can draw.

The web export (and Linux) has no system font to fall back on: a character missing from ThemeDB.fallback_font
(Open Sans SemiBold) draws as a box. An arrow (U+2192) in the words heard did exactly that. This reads every
string literal in client/godot/scripts/*.gd, `\\uXXXX` escapes decoded, and holds its non-ASCII characters to
the ones that font has. test_inhabit.gd checks the same list against the real font in Godot."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "client", "godot", "scripts")
FONT_HAS = set("·…—–“”−’›×•")
ARROW = "→"


def literals(line):
    """The string literals on one line of GDScript, escapes decoded; a # outside a string ends the line."""
    out, buf, quote, i = [], [], None, 0
    while i < len(line):
        ch = line[i]
        if quote is None:
            if ch == "#":
                break
            if ch in "\"'":
                quote, buf = ch, []
            i += 1
            continue
        if ch == "\\" and i + 1 < len(line):
            nxt = line[i + 1]
            m = re.match(r"[0-9a-fA-F]{4}", line[i + 2:i + 6]) if nxt == "u" else None
            if m:
                buf.append(chr(int(m.group(0), 16)))
                i += 6
                continue
            buf.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
            i += 2
            continue
        if ch == quote:
            out.append("".join(buf))
            quote = None
        else:
            buf.append(ch)
        i += 1
    return out


def scripts():
    for path in sorted(glob.glob(os.path.join(SCRIPTS, "*.gd"))):
        rel = os.path.relpath(path, ROOT)
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                yield rel, lineno, literals(line)


def test_scanner():
    assert literals('var c := "#f0c060"  # a comment with "quotes" and →') == ["#f0c060"]
    assert literals('# only a comment: "\\u2192"') == []
    assert literals('to = " \\u2192 " + x') == [f" {ARROW} "]
    assert literals('x = "say \\"hi\\"" + \'it\\\'s\' + "a\\\\"  # "') == ['say "hi"', "it's", "a\\"]
    assert literals("s = 'a # b'") == ["a # b"]


def test_scripts_scanned():
    assert sum(1 for _ in scripts()) > 1000


def test_every_glyph_is_in_the_fallback_font():
    bad = []
    for rel, lineno, lits in scripts():
        for cp in sorted({ord(ch) for s in lits for ch in s if ord(ch) > 127}):
            if chr(cp) not in FONT_HAS:
                bad.append(f"{rel}:{lineno} uses U+{cp:04X}, which Godot 4.3's fallback font (Open Sans SemiBold) "
                           f"lacks: it draws as a box on Web/Linux")
    assert not bad, "\n".join(bad)


def test_no_arrow():
    hits = [f"{rel}:{lineno}" for rel, lineno, lits in scripts() if any(ARROW in s for s in lits)]
    assert not hits, f"an arrow (U+2192) draws as a box on Web/Linux: {hits}"
