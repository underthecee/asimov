"""The start page as a title screen: its art route, its backdrop, its title and story, and its villager previews."""
import asyncio
import html
import json
import os
import re
import shutil
import struct
import subprocess

import pytest

from tests.test_web_play import gateway, http, wp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VISTA = os.path.join(ROOT, "client", "web", "hill_vista.jpg")
SPLASH = os.path.join(ROOT, "client", "godot", "splash", "boot_splash.png")
LOOKS = {0: (1, 0, 4), 1: (0, 2, 1), 2: (3, 0, 3), 3: (2, 0, 0), 4: (1, 1, 2), 5: (0, 0, 4), 29: (0, 0, 1), 99: (2, 1, 0)}


def fetch(*reqs, build=None):
    """Each (path, method, headers) asked of a fresh gateway with no upstream, in turn."""
    async def main():
        gw, port = await gateway("ws://127.0.0.1:1/", build=build)
        try:
            return [await http(port, p, m, h) for p, m, h in reqs]
        finally:
            await gw.stop()
    return asyncio.run(main())


def page(build=None):
    status, hdrs, body = fetch(("/", "GET", None), build=build)[0]
    assert status == 200
    return hdrs, body.decode()


# ---------------------------------------------------------------------- /art/
@pytest.mark.parametrize("build", [None, "missing"])
def test_the_vista_is_served_with_an_etag_and_revalidates(tmp_path, build):
    b = None if build is None else str(tmp_path / build)
    (s, h, body), = fetch(("/art/hill_vista.jpg", "GET", None), build=b)
    assert s == 200 and h["content-type"] == "image/jpeg" and h["cache-control"] == "no-cache"
    with open(VISTA, "rb") as f:
        assert body == f.read()
    assert int(h["content-length"]) == len(body)
    etag = h["etag"]
    assert re.fullmatch(r'"\d+-\d+"', etag)
    (s304, h304, b304), (sh, hh, bh) = fetch(("/art/hill_vista.jpg", "GET", {"If-None-Match": etag}),
                                             ("/art/hill_vista.jpg", "HEAD", None), build=b)
    assert s304 == 304 and b304 == b"" and h304["etag"] == etag
    assert sh == 200 and bh == b"" and hh["content-length"] == str(len(body)) and hh["content-type"] == "image/jpeg"


def test_the_villager_layers_are_served_as_png():
    for name in ("person_base", "person_skin", "person_tunic", "person_hair_0", "person_hair_1", "person_hair_2"):
        (s, h, body), = fetch((f"/art/{name}.png", "GET", None))
        assert s == 200 and h["content-type"] == "image/png", name
        assert body[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("path", ["/art/../web_play.py", "/art/..%2Fweb_play.py", "/art/grass.png",
                                  "/art/person_base.png.import", "/art/sub/hill_vista.jpg", "/art/missing.png",
                                  "/art/", "/art/%2e%2e/scripts/web_play.py", "/art/HILL_VISTA.JPG"])
def test_only_the_allowlisted_art_is_served(path):
    (s, h, body), = fetch((path, "GET", None))
    assert s == 404 and body == b"not found\n"


def test_an_allowlisted_name_outside_its_root_is_refused(tmp_path, monkeypatch):
    (tmp_path / "art").mkdir()
    (tmp_path / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\nsecret")
    os.symlink(tmp_path / "secret.png", tmp_path / "art" / "person_base.png")
    monkeypatch.setitem(wp.ENTRY_ART, "person_base.png", (str(tmp_path / "art"), "image/png"))
    (s, _, body), = fetch(("/art/person_base.png", "GET", None))
    assert s == 404 and b"secret" not in body


# ---------------------------------------------------------------------- the page
def test_the_page_names_the_working_title_and_tells_the_story():
    hdrs, p = page()
    assert "{{" not in p
    h1 = re.search(r"<h1>(.*?)</h1>", p, re.S).group(1)
    assert h1 == wp.GAME_TITLE
    assert f"<title>{wp.GAME_TITLE}</title>" in p
    assert "backdrop-filter" not in p and "worldbox" not in p
    assert "The village is live" not in p and "working title" not in p
    assert p.count("Enter Village") == 1 and wp.START_PAGE.count("Enter Village") == 1
    assert "innerHTML" not in p and "onclick" not in p and "style=" not in p
    for key in ("<kbd>Enter</kbd>", "<kbd>Space</kbd>", "<kbd>M</kbd>", "<kbd>J</kbd>", "<kbd>Esc</kbd>"):
        assert key in p
    # the clean view has no E list, arrival card (H), numbered choice or Y/N keys (2026-12-19), and its pages take no
    # number key (2026-12-20): none are offered
    for gone in ("<kbd>E</kbd>", "<kbd>H</kbd>", "<kbd>O</kbd>", "<kbd>Y</kbd>", "<kbd>N</kbd>", "<kbd>0</kbd>", "<kbd>1</kbd>",
                 "<kbd>9</kbd>", "<kbd>Shift</kbd>", "arrival card", "use, take or work"):
        assert gone not in p, gone
    for i in ("spots", "situation", "spotbox", "who", "whonum", "enter", "invitebox", "mobile"):
        assert p.count(f'id="{i}"') == 1, i
    csp = hdrs["content-security-policy"]
    assert csp.startswith("default-src 'self'; script-src 'nonce-") and csp.endswith("; connect-src 'self'")
    assert "https://" not in p and "http://" not in p


def test_the_controls_wait_in_a_drawer_and_the_valley_stays_open():
    _, p = page()
    drawers = re.findall(r'<details class="controls-drawer"><summary>Controls</summary>(.*?)</details>', p, re.S)
    assert len(drawers) == 1 and p.count("<details") == 1
    keys = drawers[0]
    for key in ("<kbd>Enter</kbd>", "<kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd>", "<kbd>Space</kbd>", "<kbd>M</kbd>",
                "<kbd>J</kbd>", "<kbd>Esc</kbd>"):
        assert key in keys, key
    # the clean view's controls, Stardew's grammar (2026-12-20): move, act & talk, talk, map, journal, close; talk is
    # typed and the world clicked (or Space on what is in reach). Nothing of the E list, the arrival card, the numbered
    # choices, the Y/N answer keys or a page's number keys
    rows = [html.unescape(re.sub(r"<[^>]+>", "", r.replace("</td><td>", " | ")))
            for r in re.findall(r"<tr>(.*?)</tr>", keys, re.S)]
    assert rows == ["WASD / Click | move",
                    "Click / Space | act & talk: a villager, a field, a tree, a thing, a stall, the notice board or your bed",
                    "Enter | talk to whoever is nearest: type freely, Enter to send, Esc to close", "M | map", "J | journal",
                    "Esc | close / menu"], rows
    more = re.findall(r'<p class="more">(.*?)</p>', keys, re.S)
    assert [re.sub(r"<[^>]+>", "", m) for m in more] == ["R rejoin · wheel zooms · F11 full screen"], more
    for gone in ("<kbd>E</kbd>", "<kbd>H</kbd>", "<kbd>O</kbd>", "<kbd>Y</kbd>", "<kbd>N</kbd>", "<kbd>0</kbd>", "<kbd>1</kbd>",
                 "<kbd>9</kbd>", "Shift", "1-9", "1–9", "Y/N", "arrival card", "choice", "answer"):
        assert gone not in keys, gone
    # and it says every key the game's own foot shows (map_view.game_hints) and the talk's own way out
    # (convo_stage.TYPING_HINT), so the page and the client can't drift apart again
    scripts = os.path.join(ROOT, "client", "godot", "scripts")
    with open(os.path.join(scripts, "map_view.gd"), encoding="utf-8") as f:
        gd = f.read()
    hints = gd[gd.index("static func game_hints("):]
    hints = hints[:hints.index("\n\n\n")]
    shown = set(re.findall(r'\["([^"]+)",', hints))
    assert shown == {"Enter", "Esc", "WASD", "Space", "M", "J"}, shown
    for key in shown:
        assert ("".join(f"<kbd>{c}</kbd>" for c in key) if key == "WASD" else f"<kbd>{key}</kbd>") in keys, key
    with open(os.path.join(scripts, "convo_stage.gd"), encoding="utf-8") as f:
        typing = re.search(r'^const TYPING_HINT := "([^"]+)"', f.read(), re.M).group(1)
    assert typing.split("  ·  ") == ["Enter to send", "Esc to close"], typing
    for part in typing.split("  ·  "):
        key, does = part.split(" ", 1)
        assert f"<kbd>{key}</kbd> {does}" in keys, part
    # and the in-game menu (Esc, session_arc.KEYS_TEXT) and docs/web-play.md's table say the drawer's rows word for word,
    # as far as each of their parts goes, with the same keys (tests/test_session_arc.gd pins the menu's seven)
    with open(os.path.join(scripts, "session_arc.gd"), encoding="utf-8") as f:
        arc = f.read()
    menu = arc[arc.index("const KEYS_TEXT := "):]
    menu = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', menu[:menu.index("\n\n")]))
    parts = [re.sub(r"\[/?b\]", "", part) for line in menu.split("\\n") for part in line.split("  ·  ")]
    assert len(parts) == len(rows) == 6, parts
    for part, row in zip(parts, rows):
        assert row.replace(" | ", " ", 1).startswith(part), (part, row)
    assert set(re.findall(r"\[b\]([^\[]+)\[/b\]", menu)) == shown | {"Click"}, menu
    with open(os.path.join(ROOT, "docs", "web-play.md"), encoding="utf-8") as f:
        doc = f.read()
    block = doc[doc.index("| Keys | Does |"):]
    table = re.findall(r"^\| (.+?) \| (.+?) \|$", block[:block.index("\n\n")], re.M)
    assert table[:2] == [("Keys", "Does"), ("---", "---")] and len(table) == 2 + len(rows), table
    for (key, does), row in zip(table[2:], rows):
        assert row.startswith(f"{key.replace('**', '')} | {does}"), (key, does, row)
    outside = p.replace(drawers[0], "")
    assert "<kbd>" not in outside and "<aside" not in p and "How to get around" not in outside
    # zero-chrome horizon dock under the title; narrower while the gate is shut
    css = re.search(r"<style[^>]*>(.*?)</style>", p, re.S).group(1)
    assert re.search(r"(?m)^\.dock\{[^}]*background:none", css) and ".dock.locked{max-width:440px}" in css
    assert re.search(r'body\.vista \.hero\{[^}]*url\("/art/hill_vista\.jpg"\) center bottom/cover', css)
    dock = p[p.index('<div class="dock" id="dock">'):p.index("</main>")]
    for i in ("invitebox", "spotbox", "playbox", "situation", "spots", "who", "enter"):
        assert f'id="{i}"' in dock, i
    assert p.index("</header>") < p.index('id="dock"')
    js = re.search(r"<script[^>]*>(.*?)</script>", p, re.S).group(1)
    assert '$("dock").classList.toggle("locked", needInvite);' in js


def test_the_cards_say_who_you_would_play_and_never_the_enter_button():
    js = re.search(r"<script[^>]*>(.*?)</script>", wp.START_PAGE, re.S).group(1)
    assert '"Play as " + x.name' in js
    assert 'document.createElement("canvas")' in js and "image-rendering:pixelated" in wp.START_PAGE
    assert '"multiply"' in js and '"destination-in"' in js and "imageSmoothingEnabled = false" in js


def test_the_cards_say_what_is_alive_for_them_from_the_record():
    # each card carries the gateway's hook (Observer.situation: the engine's own events, said to you), as text; the
    # line under the row says the chosen villager's whole reading, and the list stays one label away
    js = re.search(r"<script[^>]*>(.*?)</script>", wp.START_PAGE, re.S).group(1)
    assert 'h.className = "hook";' in js and "h.textContent = x.hook;" in js
    assert "x.hook]" in js  # a changed hook redraws the row
    assert "w.you" in js and "s.stakes.who" in js
    assert '<label for="who" id="anyone" class="hidden">or anyone</label>' in wp.START_PAGE


def test_the_vista_class_follows_the_file(tmp_path, monkeypatch):
    _, p = page()
    assert '<body class="vista">' in p and 'url("/art/hill_vista.jpg")' in p
    assert re.search(r'body\.vista \.hero\{[^}]*url\("/art/hill_vista\.jpg"\)', p)
    monkeypatch.setattr(wp, "WEB_ART", str(tmp_path))
    _, p = page()
    assert '<body class="">' in p
    # the one mention left is under a selector nothing matches, so the browser never asks for it
    for m in re.finditer("hill_vista", p):
        rule = p[p.rindex("}", 0, m.start()) + 1:m.start()]
        assert rule.lstrip().startswith("body.vista"), rule
    assert "linear-gradient" in p[p.index(".hero{"):]


def test_look_matches_the_frozen_fixture(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    js = re.search(r"<script[^>]*>(.*?)</script>", wp.START_PAGE, re.S).group(1)
    fn = re.search(r"function look\(id\) \{.*?\n\}", js, re.S).group(0)
    consts = "\n".join(re.findall(r"^const (?:ROLE_TINT|SKIN|HAIR|HAIR_OLD) = .*;$", js, re.M))
    f = tmp_path / "look.js"
    f.write_text(fn + "\n" + consts + "\nconst out = {};\nfor (const i of " + json.dumps(list(LOOKS)) +
                 ") { const k = look(i); out[i] = [k.skin, k.style, k.hair]; }\n"
                 "console.log(JSON.stringify({out, ROLE_TINT, SKIN, HAIR, HAIR_OLD}));\n")
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert {int(k): tuple(v) for k, v in got["out"].items()} == LOOKS
    # the palette is art.gd's, to the byte
    art = open(os.path.join(ROOT, "client", "godot", "scripts", "art.gd")).read()
    c8 = lambda s: ["#%02x%02x%02x" % tuple(map(int, t)) for t in re.findall(r"Color8\((\d+), (\d+), (\d+)\)", s)]
    assert got["SKIN"] == c8(re.search(r"^const SKIN := \[(.*)\]$", art, re.M).group(1))
    assert got["HAIR"] == c8(re.search(r"^const HAIR := \[(.*)\]$", art, re.M).group(1))
    assert [got["HAIR_OLD"]] == c8(re.search(r"^const HAIR_OLD := (.*)$", art, re.M).group(1))
    tint = re.search(r"^const ROLE_TINT := \{(.*?)\}$", art, re.M | re.S).group(1)
    want = {r: "#%02x%02x%02x" % tuple(int(float(v) * 255 + 0.5) for v in (a, b, c))
            for r, a, b, c in re.findall(r'"(\w+)": Color\(([\d.]+), ([\d.]+), ([\d.]+)\)', tint)}
    assert got["ROLE_TINT"] == want


# ---------------------------------------------------------------------- the premise and the cards (Client Track 2)
def _css(p):
    return re.search(r"<style[^>]*>(.*?)</style>", p, re.S).group(1)


def _js(p):
    return re.search(r"<script[^>]*>(.*?)</script>", p, re.S).group(1)


def _colour(s):
    """(r, g, b, alpha) of a CSS "#rrggbb" or "rgba(r,g,b,a)"."""
    s = s.strip()
    if s.startswith("#"):
        return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    m = re.fullmatch(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", s)
    return int(m[1]), int(m[2]), int(m[3]), float(m[4])


def _over(c, under=(255, 255, 255)):
    """A see-through colour as it shows over `under` (white: the brightest sky behind it)."""
    return tuple(c[3] * a + (1 - c[3]) * b for a, b in zip(c[:3], under))


def _ratio(a, b):
    """The WCAG contrast ratio of two opaque colours (game_look.gd contrast)."""
    def lum(rgb):
        ch = [(v / 255) / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb[:3]]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_the_premise_sets_the_scene_in_two_sentences():
    _, p = page()
    head = p[p.index('<header class="lockup">'):p.index("</header>")]
    found = re.findall(r'<p class="premise" id="premise">(.*?)</p>', p, re.S)
    assert len(found) == 1 and p.count('class="premise"') == 1
    text = found[0]
    assert text in head and head.index("</h1>") < head.index('class="premise"')  # under the title, above the valley
    assert "<" not in text and "{{" not in text and "  " not in text
    sentences = re.split(r"(?<=\.)\s+", text.strip())
    assert len(sentences) == 2 and all(s.endswith(".") for s in sentences), sentences
    low = text.lower()
    for words in ("highland village", "runs on its own", "their own ledger", "their own memory", "favours are remembered",
                  "word travels mouth to mouth", "whatever you promise", "hold you to it"):
        assert words in low, words
    assert wp.GAME_TITLE.lower() not in low  # the name stays GAME_TITLE's alone, in the h1; the story says "the village"
    assert p.index("</header>") < p.index('id="dock"')


def test_the_premise_and_the_role_tags_read_over_any_sky():
    css = _css(wp.START_PAGE)
    assert "backdrop-filter" not in css
    root = re.search(r"(?m)^:root\{(.*?)\}", css, re.S).group(1)
    var = {n: _colour(re.search(r"--%s:([^;}]+)" % n, root).group(1)) for n in ("plate", "cream", "gold")}
    plate = _over(var["plate"])  # the twilight plate at its most see-through: over a white sky
    assert var["plate"][3] >= 0.8 and var["plate"][:3] == (18, 30, 44)  # game_look.gd PLATE, RGB 18 30 44
    assert _ratio(var["cream"], plate) >= 7.0 and _ratio(var["gold"], plate) >= 4.5
    premise = re.search(r"(?m)^\.premise\{(.*?)\}", css, re.S).group(1)
    assert "color:var(--cream)" in premise and premise.rstrip().endswith("var(--plate)")
    assert premise.count("linear-gradient(var(--gold),var(--gold))") == 8  # four pale-gold corner brackets, two arms each
    role = re.search(r"(?m)^button\.spot \.role\{(.*?)\}", css, re.S).group(1)
    assert "color:var(--gold)" in role and "background:var(--plate)" in role and "text-transform:uppercase" in role
    calling = re.search(r"(?m)^button\.spot \.calling\{(.*?)\}", css, re.S).group(1)
    assert "-webkit-line-clamp:2" in calling and "text-shadow" in calling


def test_the_cards_name_each_trade_and_where_it_works():
    from asiimov.sim_base import WORKPLACE
    cards = json.loads(re.search(r"^const ROLE_CARD = (\{.*\});$", _js(wp.START_PAGE), re.M).group(1))
    art = open(os.path.join(ROOT, "client", "godot", "scripts", "art.gd")).read()
    tint = re.search(r"^const ROLE_TINT := \{(.*?)\}$", art, re.M | re.S).group(1)
    assert set(cards) == set(re.findall(r'"(\w+)": Color', tint))  # every villager the client draws
    deck = open(os.path.join(ROOT, "client", "godot", "scripts", "task_deck.gd")).read()
    deck_place = json.loads(re.search(r"^const ROLE_PLACE := (\{.*?\})$", deck, re.M | re.S).group(1))
    for role, (place, calling) in cards.items():
        assert place == WORKPLACE[role] == deck_place[role], role
        assert place in calling and calling[0].isupper() and calling.endswith(".") and len(calling) <= 48, calling
        assert "<" not in calling and "{{" not in calling


def test_a_card_carries_its_trade_and_what_is_alive_for_them(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    js = _js(wp.START_PAGE)
    parts = [re.search(r"^const ROLE_CARD = .*;$", js, re.M).group(0)]
    for fn in (r"function cap\(s\) \{", r"function first\(name\) \{", r"function spotCard\(x\) \{"):
        parts.append(re.search(fn + r".*?\n\}\n", js, re.S).group(0))
    f = tmp_path / "card.js"
    f.write_text("""
const mk = (tag) => ({ tag, kids: [], dataset: {}, attrs: {}, className: "", textContent: "",
  setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.kids.push(c); } });
const document = { createElement: (tag) => mk(tag) };
const drawn = [];
const portrait = (c, id, role) => { drawn.push([id, role]); };
""" + "\n".join(parts) + """
const show = (b) => ({ tag: b.tag, cls: b.className, label: b.attrs["aria-label"], id: b.dataset.id,
  kids: b.kids.map((k) => [k.tag, k.className, k.textContent]) });
console.log(JSON.stringify({
  farmer: show(spotCard({ id: 3, name: "Ann Reed", role: "farmer", hook: "Nebane owes her 6 coin by dusk today." })),
  quiet: show(spotCard({ id: 4, name: "Tam Oru", role: "woodcutter" })),
  smith: show(spotCard({ id: 5, name: "Kel Varo", role: "smith", hook: "<b>x</b>" })),
  proto: show(spotCard({ id: 7, name: "Odd", role: "__proto__" })),
  none: show(spotCard({ id: 6, name: "Ru" })),
  drawn,
}));
""")
    r = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    calling = {k: v[1] for k, v in json.loads(re.search(r"^const ROLE_CARD = (\{.*\});$", js, re.M).group(1)).items()}
    assert got["farmer"] == {"tag": "button", "cls": "spot", "id": "3",
                             "label": "Play as Ann Reed, farmer. Nebane owes her 6 coin by dusk today.",
                             "kids": [["canvas", "", ""], ["span", "who", "Ann"], ["span", "role", "Farmer"],
                                      ["span", "calling", calling["farmer"]],
                                      ["span", "hook", "Nebane owes her 6 coin by dusk today."]]}
    # no stake alive for them: no hook, never an invented one
    assert got["quiet"]["kids"] == [["canvas", "", ""], ["span", "who", "Tam"], ["span", "role", "Woodcutter"],
                                    ["span", "calling", calling["woodcutter"]]]
    assert got["quiet"]["label"] == "Play as Tam Oru, woodcutter"
    # a trade the page doesn't know keeps its tag and says nothing it doesn't know; the hook stays text
    assert got["smith"]["kids"][2:] == [["span", "role", "Smith"], ["span", "hook", "<b>x</b>"]]
    assert got["proto"]["kids"][2:] == [["span", "role", "__proto__"]]
    assert got["none"]["kids"][2:] == [["span", "role", "Villager"]] and got["none"]["label"] == "Play as Ru"
    assert got["drawn"] == [[3, "farmer"], [4, "woodcutter"], [5, "smith"], [7, "__proto__"], [6, ""]]


# ---------------------------------------------------------------------- the files
def test_the_vista_is_a_jpeg():
    with open(VISTA, "rb") as f:
        data = f.read()
    assert data[:3] == b"\xff\xd8\xff" and data[-2:] == b"\xff\xd9"
    i = 2
    while i < len(data):  # walk the segments to the frame header
        assert data[i] == 0xFF
        marker = data[i + 1]
        (n,) = struct.unpack(">H", data[i + 2:i + 4])
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            assert w >= 1024 and h >= 512 and w > h
            break
        i += 2 + n
    else:
        pytest.fail("no frame header")


def test_the_boot_splash_is_a_png_godot_points_at():
    with open(SPLASH, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    w, h = struct.unpack(">II", data[16:24])
    assert w > 0 and h > 0
    proj = open(os.path.join(ROOT, "client", "godot", "project.godot")).read()
    app = proj[proj.index("[application]"):proj.index("\n[", proj.index("[application]"))]
    assert 'boot_splash/image="res://splash/boot_splash.png"' in app
    assert "boot_splash/bg_color=Color(0.29, 0.53, 0.77, 1)" in app
