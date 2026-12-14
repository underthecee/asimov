"""The start page as a title screen: its art route, its backdrop, its title and story, and its villager previews."""
import asyncio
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
    for key in ("<kbd>Enter</kbd>", "<kbd>E</kbd>", "<kbd>M</kbd>", "<kbd>J</kbd>", "<kbd>H</kbd>", "<kbd>Esc</kbd>"):
        assert key in p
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
    for key in ("<kbd>Enter</kbd>", "<kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd>", "<kbd>E</kbd>", "<kbd>M</kbd>",
                "<kbd>J</kbd>", "<kbd>H</kbd>", "<kbd>Esc</kbd>"):
        assert key in keys, key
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
