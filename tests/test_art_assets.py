"""The client's art (client/godot/tools/make_art.py; Lane 4 slice B): every picture the client loads is there at its
size, the grass is green enough for check_frame.py's clean-view check, a second run writes the same bytes, and a
villager's looks are the formula art.gd and the entry page share. Stdlib only: CI installs no Pillow."""
import hashlib
import os
import re
import struct
import subprocess
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "client", "godot", "art")
MAKE = os.path.join(ROOT, "client", "godot", "tools", "make_art.py")
ART_GD = os.path.join(ROOT, "client", "godot", "scripts", "art.gd")

SIZES = {name: (256, 160) for name in ("char_base", "char_skin", "char_tunic", "char_hair_0", "char_hair_1", "char_hair_2")}
SIZES.update({name: (32, 32) for name in ("person_base", "person_skin", "person_tunic", "person_hair_0", "person_hair_1",
                                          "person_hair_2", "villager_base", "villager_tint", "fence", "grass",
                                          "soft_grass_0", "soft_grass_1", "soft_grass_2", "soft_grass_3", "soft_grass_4",
                                          "dirt", "soft_dirt", "cobble", "soft_cobble", "woodsfloor", "soft_woods", "crops")})
SIZES.update({name: (320, 64) for name in ("portrait_base", "portrait_skin", "portrait_tunic", "portrait_hair_0",
                                           "portrait_hair_1", "portrait_hair_2")})
SIZES.update({"emote": (176, 16), "things": (80, 16), "goods": (48, 16), "map_icons": (112, 16), "cottage_base": (96, 96),
              "cottage_roof": (96, 96), "cottage_glow": (96, 96), "stall": (64, 64), "workshop": (96, 96), "well": (48, 48),
              "tree_trunk": (64, 80), "tree_crown": (64, 80), "lantern": (16, 32), "parchment": (48, 48),
              "things_hd": (160, 32), "props": (96, 32), "edge_dirt": (64, 32), "curb_cobble": (64, 32), "path_tile": (32, 32),
              "map_pin": (16, 24), "icon_food": (16, 16), "icon_coin": (16, 16), "icon_sun": (16, 16), "icon_moon": (16, 16)})
LOOKS = {0: (1, 0, 4), 1: (0, 2, 1), 2: (3, 0, 3), 3: (2, 0, 0), 4: (1, 1, 2), 5: (0, 0, 4), 29: (0, 0, 1), 99: (2, 1, 0)}


def ihdr(path):
    with open(path, "rb") as f:
        head = f.read(33)
    assert head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR", path
    return struct.unpack(">IIBB", head[16:26])  # width, height, bit depth, colour type


def pixels(path):
    """RGBA rows of an 8-bit RGBA PNG (what make_art.py writes), unfiltered."""
    w, h, depth, ctype = ihdr(path)
    assert depth == 8 and ctype == 6, f"{path} isn't 8-bit RGBA"
    with open(path, "rb") as f:
        data = f.read()
    idat, i = b"", 8
    while i < len(data):
        n, tag = struct.unpack(">I4s", data[i:i + 8])
        if tag == b"IDAT":
            idat += data[i + 8:i + 8 + n]
        i += 12 + n
    raw = zlib.decompress(idat)
    stride, out, prev = w * 4, [], bytearray(w * 4)
    for y in range(h):
        ft, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - 4] if x >= 4 else 0
            b, c = prev[x], prev[x - 4] if x >= 4 else 0
            if ft == 1:
                line[x] = (line[x] + a) & 255
            elif ft == 2:
                line[x] = (line[x] + b) & 255
            elif ft == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else (b if pb <= pc else c))) & 255
        out.append([tuple(line[x:x + 4]) for x in range(0, stride, 4)])
        prev = line
    return out


def look(i):
    h = ((i * 7919 + 101) * 2654435761) & 0xFFFFFFFF
    return h % 4, (h >> 8) % 3, (h >> 16) % 5


def test_every_picture_at_its_size():
    for name, size in SIZES.items():
        path = os.path.join(ART, name + ".png")
        assert os.path.exists(path), f"{name}.png is missing"
        assert ihdr(path)[:2] == size, f"{name}.png is {ihdr(path)[:2]}, not {size}"


def test_grass_is_green_enough():
    # check_frame.py --clean counts g > r + 30 and g > b + 30 over the whole frame: the ground carries it
    for name in ["grass"] + [f"soft_grass_{i}" for i in range(5)]:
        px = [p for row in pixels(os.path.join(ART, name + ".png")) for p in row]
        green = sum(1 for r, g, b, a in px if g > r + 30 and g > b + 30)
        assert green >= 0.6 * len(px), f"{name}.png: only {green} of {len(px)} pixels read as grass"


def test_make_art_is_deterministic(tmp_path):
    before = {n: hashlib.sha256(open(os.path.join(ART, n), "rb").read()).hexdigest() for n in sorted(os.listdir(ART)) if n.endswith(".png")}
    env = dict(os.environ)
    out = subprocess.run([sys.executable, MAKE, "--contact", str(tmp_path / "contact.png")], capture_output=True, text=True, env=env)
    assert out.returncode == 0, out.stderr
    after = {n: hashlib.sha256(open(os.path.join(ART, n), "rb").read()).hexdigest() for n in sorted(os.listdir(ART)) if n.endswith(".png")}
    assert before == after, "make_art.py doesn't write the committed pictures byte for byte"
    assert ihdr(str(tmp_path / "contact.png"))[0] > 0


def test_look_matches_art_gd():
    for i, want in LOOKS.items():
        assert look(i) == want, (i, look(i), want)
    src = open(ART_GD, encoding="utf-8").read()
    assert re.search(r"var h: int = \(\(id \* 7919 \+ 101\) \* 2654435761\) & 0xFFFFFFFF", src), "art.gd's look() changed its hash"
    assert '{"skin": h % 4, "style": (h >> 8) % 3, "hair": (h >> 16) % 5}' in src, "art.gd's look() changed its fields"
