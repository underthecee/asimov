"""The client's pixel art (V-pass, joon 2026-11-16: "cute design features ... help with immersion"; Lane 4 slice B:
a warm 32 px look in the spirit of Stardew Valley and MapleStory, every pixel still ours).

Drawn here from shapes and seeded scatter, so every pixel is ours (no third-party art, nothing to license) and a
second run writes the same bytes: the PNG writer is stdlib (zlib, struct), no Pillow. Writes client/godot/art/*.png;
the client loads them at runtime (Image.load_from_file), so they need no editor import. Run from the repo root:

    python client/godot/tools/make_art.py
    python client/godot/tools/make_art.py --contact OUT.png     also a 4x contact sheet of the main pictures

Layers named *_skin, *_tunic, *_hair_N, *_tint and cottage_roof are greyscale: the client colours them with
modulate (a skin tone, a role's tunic, a hair colour, a family's roof), so their shades survive the tint. The
character sheets (char_*.png) are 8 columns x 5 rows of 32 px cells: rows south, west, east, north, asleep;
columns idle (2), walk (4), carry idle, carry walk. Layers draw skin, tunic, base, hair (hair last); the base
leaves out its outline where every hair style covers the head, so an older client drawing base last still reads."""
import math
import os
import random
import struct
import sys
import zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "art")

# ---------------------------------------------------------------------------------------------- the image kit

INK = (58, 38, 40)          # the outline: a warm dark brown, never pure black
INK_SOFT = (96, 64, 54)
CREAM = (246, 234, 206)


class Img:
    def __init__(self, w, h, fill=None):
        self.w, self.h = w, h
        self.px = [fill] * (w * h)

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y * self.w + x]
        return None

    def set(self, x, y, c):
        if c is not None and len(c) == 3:
            c = c + (255,)
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = c

    def rect(self, x0, y0, x1, y1, c):
        """Fills x0..x1, y0..y1 inclusive."""
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.set(x, y, c)

    def ellipse(self, cx, cy, rx, ry, c):
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                    self.set(x, y, c)

    def line(self, x0, y0, x1, y1, c):
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(n + 1):
            self.set(round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n), c)

    def blit(self, other, dx, dy):
        for y in range(other.h):
            for x in range(other.w):
                c = other.px[y * other.w + x]
                if c is not None and c[3] > 0:
                    self.set(x + dx, y + dy, over(self.get(x + dx, y + dy), c))

    def outline(self, c=INK, diag=False):
        """Rings every opaque shape with `c` on its transparent neighbours."""
        add = []
        nb = [(1, 0), (-1, 0), (0, 1), (0, -1)] + ([(1, 1), (-1, 1), (1, -1), (-1, -1)] if diag else [])
        for y in range(self.h):
            for x in range(self.w):
                if self.get(x, y) is None and any((self.get(x + a, y + b) or (0, 0, 0, 0))[3] > 0 for a, b in nb):
                    add.append((x, y))
        for x, y in add:
            self.set(x, y, c)
        return self

    def mirror(self):
        out = Img(self.w, self.h)
        for y in range(self.h):
            for x in range(self.w):
                out.px[y * self.w + x] = self.px[y * self.w + self.w - 1 - x]
        return out

    def scaled(self, k):
        out = Img(self.w * k, self.h * k)
        for y in range(out.h):
            for x in range(out.w):
                out.px[y * out.w + x] = self.px[(y // k) * self.w + x // k]
        return out

    def save(self, path):
        raw = bytearray()
        for y in range(self.h):
            raw.append(0)
            for x in range(self.w):
                c = self.px[y * self.w + x] or (0, 0, 0, 0)
                raw += bytes(c)

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
        with open(path, "wb") as f:
            f.write(png)


def over(dst, src):
    """`src` (RGBA) over `dst`."""
    if dst is None or src[3] == 255:
        return src
    a = src[3] / 255.0
    da = dst[3] / 255.0
    oa = a + da * (1 - a)
    if oa <= 0:
        return None
    return tuple(int(round((src[i] * a + dst[i] * da * (1 - a)) / oa)) for i in range(3)) + (int(round(oa * 255)),)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def grey(v):
    return (v, v, v)


def tile_noise(img, rng, cols, n):
    for _ in range(n):
        img.set(rng.randrange(img.w), rng.randrange(img.h), rng.choice(cols))


# --------------------------------------------------------------------------------------------- the characters
# A figure is a dict (x, y) -> (layer, colour): "skin", "tunic" and "hair" hold greys for the client to tint,
# "base" holds real colours (outline, eyes, cheeks, collar, belt, legs, boots).

SKIN_G = (255, 232, 206)          # skin: lit, shade, deep shade
TUNIC_G = (255, 232, 200, 172)    # tunic: highlight, cloth, shade, deep fold
HAIR_G = (255, 226, 188, 150, 84)  # hair: shine, hair, shade, deep, outline
EYE = (52, 34, 50)
IRIS = (104, 74, 116)
GLINT = (255, 255, 255)
CHEEK = (242, 150, 150)
MOUTH = (176, 92, 92)
COLLAR = (240, 228, 200)
COLLAR_S = (204, 188, 160)
BELT = (104, 66, 46)
BUCKLE = (236, 196, 96)
PANTS = (92, 78, 98)
PANTS_L = (116, 100, 120)
BOOT = (120, 78, 52)
BOOT_L = (150, 104, 70)
SOLE = (74, 48, 36)

HEAD = (16.0, 11.5, 7.0, 6.5)     # cx, cy, rx, ry of the head in a 32 px cell, standing


def in_ell(x, y, cx, cy, rx, ry):
    return ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0


def head_cells(dx=0, dy=0, cx=HEAD[0], cy=HEAD[1], rx=HEAD[2], ry=HEAD[3]):
    cx, cy = cx + dx, cy + dy
    return [(x, y) for y in range(int(cy - ry) - 1, int(cy + ry) + 2) for x in range(int(cx - rx) - 1, int(cx + rx) + 2)
            if in_ell(x, y, cx, cy, rx, ry)]


def put(fig, x, y, layer, c):
    fig[(x, y)] = (layer, c)


def draw_head(fig, facing, dx, dy, closed=False):
    cx, cy = HEAD[0] + dx, HEAD[1] + dy
    for x, y in head_cells(dx, dy):
        v = SKIN_G[0]
        if x >= cx + 3.5 or y >= cy + 4.5:
            v = SKIN_G[1]
        if (x >= cx + 5.5 and y >= cy) or y >= cy + 5.5:
            v = SKIN_G[2]
        if facing == "west" and x >= cx + 2:  # the far side of a face in profile is in shade
            v = SKIN_G[1]
        put(fig, x, y, "skin", grey(v))
    ey = int(cy) - 1  # the eyes' top row
    if facing == "south":
        for ex in (int(cx) - 4, int(cx) + 2):
            if closed:
                for i in range(2):
                    put(fig, ex + i, ey + 2, "base", EYE)
                put(fig, ex - 1 if ex < cx else ex + 2, ey + 1, "base", EYE)
                continue
            put(fig, ex, ey, "base", GLINT)
            put(fig, ex + 1, ey, "base", EYE)
            put(fig, ex, ey + 1, "base", EYE)
            put(fig, ex + 1, ey + 1, "base", EYE)
            put(fig, ex, ey + 2, "base", IRIS)
            put(fig, ex + 1, ey + 2, "base", IRIS)
        put(fig, int(cx) - 5, ey + 3, "base", CHEEK)
        put(fig, int(cx) + 4, ey + 3, "base", CHEEK)
        put(fig, int(cx) - 1, ey + 4, "base", MOUTH)
        put(fig, int(cx), ey + 4, "base", MOUTH)
    elif facing == "west":
        ex = int(cx) - 6
        if closed:
            put(fig, ex, ey + 2, "base", EYE)
            put(fig, ex + 1, ey + 2, "base", EYE)
        else:
            put(fig, ex, ey, "base", GLINT)
            put(fig, ex + 1, ey, "base", EYE)
            put(fig, ex, ey + 1, "base", EYE)
            put(fig, ex + 1, ey + 1, "base", EYE)
            put(fig, ex, ey + 2, "base", IRIS)
            put(fig, ex + 1, ey + 2, "base", IRIS)
        put(fig, ex + 2, ey + 3, "base", CHEEK)
        put(fig, ex - 1, ey + 4, "base", MOUTH)
        put(fig, int(cx) - 8, ey + 2, "skin", grey(SKIN_G[0]))  # the nose's tip past the round of the head


def hair_cells(style, facing, dx=0, dy=0):
    """Where a hair style covers, as {(x, y): grey}, around a head at HEAD moved by (dx, dy)."""
    cx, cy, rx, ry = HEAD[0] + dx, HEAD[1] + dy, HEAD[2], HEAD[3]
    out = {}
    for y in range(int(cy - ry) - 2, int(cy + ry) + 10):
        for x in range(int(cx - rx) - 3, int(cx + rx) + 4):
            r = y - (cy - ry)  # rows below the head's top
            cap = in_ell(x, y, cx, cy - 0.6, rx + 0.8, ry + 0.6)
            inside = in_ell(x, y, cx, cy, rx, ry)
            on = False
            if facing in ("south", "north"):
                side = x < cx - 4.5 or x >= cx + 4.5
                if facing == "north":
                    on = cap and r < (ry * 2 - 3)
                    if style == 0 and r < ry * 2 + 0.5 and cx - rx - 1 <= x < cx + rx + 1 and r > 2:
                        on = on or (in_ell(x, y, cx, cy, rx + 1, ry + 1.5) and r < 14)
                    if style == 1:
                        on = on or (cx - rx - 1.5 <= x < cx + rx + 1.5 and 3 <= r <= 17 - abs(math.sin(x * 1.3)) * 1.5)
                    if style == 2:
                        on = cap and r < 9
                elif style == 0:  # a bob with a straight fringe to the brows
                    on = cap and (r < 4.6 or (side and r < 11) or (r < 5.6 and abs(x + 0.5 - cx) > 1))
                    on = on or (r >= 0 and r < 12 and (cx - rx - 1 <= x < cx - rx + 1.5 or cx + rx - 1.5 <= x < cx + rx + 1)
                                and in_ell(x, y, cx, cy, rx + 1.2, ry + 1.6))
                elif style == 1:  # wavy to the shoulders, swept from a side part
                    fringe = 4.0 + (x - (cx - rx)) * 0.22
                    on = cap and (r < fringe or (side and r < 12))
                    on = on or (3 <= r <= 15 - abs(math.sin(x * 1.3)) * 1.5
                                and (cx - rx - 2 <= x < cx - rx + 2 or cx + rx - 2 <= x < cx + rx + 2))
                else:  # short, a tuft on top and a side part
                    fringe = 4.2 - (x - (cx - rx)) * 0.16
                    on = cap and (r < fringe or (side and r < 6.5 and (x < cx - 5.5 or x >= cx + 5.5)))
                    on = on or ((cx + 0.5 <= x < cx + 3.5) and -2 <= r < 0.5 and x - cx < 3.5 - (r + 2))
            else:  # west: the back of the head is hair, the face is open in front
                back = x >= cx - 1.5
                if style == 0:
                    on = cap and (r < 4.6 or (back and r < 11.5) or (x >= cx + 3 and r < 12.5))
                elif style == 1:
                    on = cap and (r < 4.0 or back)
                    on = on or (x >= cx - 0.5 and x < cx + rx + 2 and 6 <= r <= 15 - abs(math.sin(y * 1.1)))
                else:
                    on = cap and (r < 3.6 or (x >= cx + 0.5 and r < 7.5))
                    on = on or ((cx - 1.5 <= x < cx + 1.5) and -2 <= r < 0.5)
            if not on:
                continue
            v = HAIR_G[1]
            if (r < 2.5 and x < cx + 1) or (r < 1.5):
                v = HAIR_G[0] if (x + y) % 3 else HAIR_G[1]
            if x >= cx + rx - 2.5 or r > ry * 2 - 1:
                v = HAIR_G[2]
            if (x + 2 * y) % 7 == 0 and r > 3:
                v = HAIR_G[2]  # a strand
            if not inside and r > 5 and x >= cx + 2:
                v = HAIR_G[3]
            out[(x, y)] = grey(v)
    # the fringe's lower edge sits in a little shade, so it lies on the brow instead of floating
    for (x, y) in list(out):
        if (x, y + 1) not in out and in_ell(x, y + 1, cx, cy, rx, ry):
            out[(x, y)] = grey(HAIR_G[2])
    return out


def draw_body(fig, facing, bob, legs, arms, carry):
    """Torso, arms, legs and boots below a head. legs: (left foot lift, right foot lift) or a side stride."""
    y0 = 18 + bob
    if facing in ("south", "north"):
        for y in range(y0, 26):
            row = y - y0
            x0, x1 = (11, 20) if row < 4 else (10, 21)
            for x in range(x0, x1 + 1):
                v = TUNIC_G[1]
                if x <= x0 + 1:
                    v = TUNIC_G[0]
                if x >= x1 - 1:
                    v = TUNIC_G[2]
                if row >= 3 and x in (14, 17):
                    v = TUNIC_G[2]  # folds
                if y == 25:
                    v = TUNIC_G[3]  # the hem
                put(fig, x, y, "tunic", grey(v))
        if facing == "south":
            for x in (13, 14, 17, 18):
                put(fig, x, y0, "base", COLLAR)
            put(fig, 15, y0 + 1, "base", COLLAR_S)
            put(fig, 16, y0 + 1, "base", COLLAR_S)
            put(fig, 15, y0, "skin", grey(SKIN_G[2]))
            put(fig, 16, y0, "skin", grey(SKIN_G[2]))
        else:
            for x in range(13, 19):
                put(fig, x, y0, "base", COLLAR_S)
        by = 23 + bob if bob < 1 else 24
        for x in range(10 if by >= 23 + bob and bob == 0 and False else 11, 21):
            put(fig, x, by, "base", BELT)
        if facing == "south":
            put(fig, 15, by, "base", BUCKLE)
            put(fig, 16, by, "base", BUCKLE)
        # arms
        for side, xs in (("l", (9, 10)), ("r", (21, 22))):
            if carry:
                ax = (8, 9) if side == "l" else (22, 23)
                for y in range(8 + bob, y0 + 2):
                    for x in ax:
                        v = TUNIC_G[2] if x in (8, 23) else TUNIC_G[1]
                        put(fig, x, y, "tunic", grey(v))
                for y in (6 + bob, 7 + bob):
                    for x in ax:
                        put(fig, x, y, "skin", grey(SKIN_G[0] if x in (9, 22) else SKIN_G[1]))
                continue
            dy = arms[0] if side == "l" else arms[1]
            for y in range(y0 + 1, y0 + 5 + dy):
                for x in xs:
                    v = TUNIC_G[0] if x == 9 else (TUNIC_G[3] if x == 22 else TUNIC_G[2])
                    put(fig, x, y, "tunic", grey(v))
            for y in (y0 + 5 + dy, y0 + 6 + dy):
                for x in xs:
                    put(fig, x, y, "skin", grey(SKIN_G[1] if x in (10, 22) else SKIN_G[0]))
        # legs
        for i, xs in enumerate(((12, 13, 14), (17, 18, 19))):
            lift = legs[i]
            foot = 30 - lift
            for y in range(26, foot + 1):
                for x in xs:
                    if y >= foot - 1:
                        c = SOLE if y == foot else (BOOT_L if x == xs[0] else BOOT)
                    else:
                        c = PANTS_L if x == xs[0] else PANTS
                    put(fig, x, y, "base", c)
    else:  # west, in profile: one arm in front, the legs a stride
        for y in range(y0, 26):
            row = y - y0
            x0, x1 = (12, 19) if row < 4 else (11, 20)
            for x in range(x0, x1 + 1):
                v = TUNIC_G[1]
                if x <= x0 + 1:
                    v = TUNIC_G[0]
                if x >= x1 - 1:
                    v = TUNIC_G[2]
                if y == 25:
                    v = TUNIC_G[3]
                put(fig, x, y, "tunic", grey(v))
        for x in (12, 13, 14):
            put(fig, x, y0, "base", COLLAR)
        for x in range(12, 20):
            put(fig, x, 23 + bob if bob <= 0 else 24, "base", BELT)
        stride = legs[0]  # -1, 0, 1
        for lx, d, dark in ((16, -stride, True), (13, stride, False)):
            for y in range(26, 31):
                for x in range(lx + d, lx + d + 3):
                    if y >= 29:
                        c = SOLE if y == 30 else (BOOT if dark else BOOT_L)
                        if y == 30 and x == lx + d:
                            c = SOLE
                    else:
                        c = PANTS if dark else PANTS_L
                    put(fig, x, y, "base", c)
            put(fig, lx + d - 1, 30, "base", SOLE)  # the toe, pointing the way it walks
            put(fig, lx + d - 1, 29, "base", BOOT if dark else BOOT_L)
        if carry:  # the arm held out in front, the thing in the hands
            for y in (y0 + 1, y0 + 2):
                for x in range(10, 16):
                    put(fig, x, y, "tunic", grey(TUNIC_G[0] if y == y0 + 1 else TUNIC_G[2]))
            for y in (y0 + 1, y0 + 2):
                for x in (8, 9):
                    put(fig, x, y, "skin", grey(SKIN_G[0]))
        else:
            dx = arms[0]
            for y in range(y0 + 1, y0 + 5):
                for x in (14 + dx, 15 + dx):
                    put(fig, x, y, "tunic", grey(TUNIC_G[0] if x == 14 + dx else TUNIC_G[2]))
            for y in (y0 + 5, y0 + 6):
                for x in (14 + dx, 15 + dx):
                    put(fig, x, y, "skin", grey(SKIN_G[0] if x == 14 + dx else SKIN_G[1]))


def figure(facing, col, style):
    """One standing cell: ({(x, y): (layer, colour)}, hair cells)."""
    fig = {}
    f = "west" if facing in ("west", "east") else facing
    carry = col in (6, 7)
    bob, legs, arms = 0, (0, 0), (0, 0)
    if col == 1:
        bob = 1
    elif col in (2, 3, 4, 5) or col == 7:
        step = (col - 2) % 4 if col != 7 else 0
        bob = {0: 0, 1: -1, 2: 0, 3: -1}[step]
        if f == "west":
            legs = ({0: 1, 1: 0, 2: -1, 3: 0}[step], 0)
            arms = ({0: -1, 1: 0, 2: 1, 3: 0}[step], 0)
        else:
            legs = {0: (1, 0), 1: (0, 0), 2: (0, 1), 3: (0, 0)}[step]
            arms = {0: (1, -1), 1: (0, 0), 2: (-1, 1), 3: (0, 0)}[step]
    hb = bob if col != 1 else 0  # breathing moves the chest, not the head
    draw_body(fig, f, bob, legs, arms, carry)
    if f != "north":
        draw_head(fig, f, 0, hb)
    else:
        for x, y in head_cells(0, hb):
            put(fig, x, y, "skin", grey(SKIN_G[1]))
    hair = hair_cells(style, f, 0, hb if col != 1 else 0)
    if col == 1:  # breathing out: the long ends of the hair settle a pixel with the chest
        hair = {(x, y + (1 if y >= HEAD[1] + HEAD[3] else 0)): v for (x, y), v in hair.items()}
    if facing == "east":
        fig = {(31 - x, y): v for (x, y), v in fig.items()}
        hair = {(31 - x, y): v for (x, y), v in hair.items()}
    return fig, hair


def sleeper(style):
    """The asleep cell: lying on a side, curled, the head on the left, eyes closed."""
    fig = {}
    dx, dy = -6, 9
    # the body, curled: a rounded tunic with the knees drawn up
    for x, y in head_cells(0, 0, 20.0, 24.5, 7.0, 4.5):
        v = TUNIC_G[1]
        if y <= 21:
            v = TUNIC_G[0]
        if y >= 27:
            v = TUNIC_G[2]
        if x in (18, 22) and y >= 23:
            v = TUNIC_G[2]
        put(fig, x, y, "tunic", grey(v))
    for y in range(25, 29):
        for x in range(26, 30):
            put(fig, x, y, "base", PANTS if y < 27 else BOOT)
    put(fig, 29, 28, "base", SOLE)
    put(fig, 26, 28, "base", SOLE)
    for x in range(14, 27):
        put(fig, x, 26, "base", BELT) if 16 <= x <= 25 and (x, 26) in fig else None
    for x, y in ((14, 24), (15, 24), (14, 25), (15, 25)):  # the hands under the chin
        put(fig, x, y, "skin", grey(SKIN_G[0]))
    draw_head(fig, "south", dx, dy, closed=True)
    hair = hair_cells(style, "south", dx, dy)
    hair = {k: v for k, v in hair.items() if k[1] < HEAD[1] + dy + 3 or k[0] < HEAD[0] + dx - 3}
    return fig, hair


def body_mask(fig):
    return {k for k in fig}


def split(fig, hair, cell):
    """Layers of one cell: {layer: Img}. Outline: around everything, in the base layer, except where all three
    hair styles cover (`cell` carries the common hair cells); the hair carries its own tinted outline."""
    layers = {n: Img(32, 32) for n in ("base", "skin", "tunic", "hair")}
    for (x, y), (layer, c) in fig.items():
        layers[layer].set(x, y, c)
    for (x, y), c in hair.items():
        if fig.get((x, y), ("", None))[0] == "base" and fig[(x, y)][1] in (EYE, GLINT, IRIS):
            continue  # hair never covers an eye
        layers["hair"].set(x, y, c)
    solid = set(fig) | set(hair)
    nb = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for y in range(32):
        for x in range(32):
            if (x, y) in solid:
                continue
            near_body = any((x + a, y + b) in fig for a, b in nb)
            near_hair = any((x + a, y + b) in hair for a, b in nb)
            if near_hair:
                layers["hair"].set(x, y, grey(HAIR_G[4]))
            if near_body and not near_hair and (x, y) not in cell["common"]:
                layers["base"].set(x, y, INK)
            elif near_body and not near_hair:
                pass
    # the body's own outline under the hair, for whatever the hair leaves open (drawn under it in art.gd)
    for y in range(32):
        for x in range(32):
            if (x, y) in fig or (x, y) in cell["common"]:
                continue
            if any((x + a, y + b) in fig for a, b in nb) and layers["base"].get(x, y) is None and (x, y) not in hair:
                layers["base"].set(x, y, INK)
    return layers


def char_sheets():
    """{name: Img 256x160}: char_base, char_skin, char_tunic, char_hair_0..2."""
    sheets = {n: Img(256, 160) for n in ("char_base", "char_skin", "char_tunic", "char_hair_0", "char_hair_1", "char_hair_2")}
    for row, facing in enumerate(("south", "west", "east", "north", "sleep")):
        for col in range(8):
            per = []
            for style in range(3):
                per.append(sleeper(style) if facing == "sleep" else figure(facing, col, style))
            common = set(per[0][1]) & set(per[1][1]) & set(per[2][1])
            for style in range(3):
                fig, hair = per[style]
                layers = split(fig, hair, {"common": common})
                if style == 0:
                    for n in ("base", "skin", "tunic"):
                        sheets["char_" + n].blit(layers[n], col * 32, row * 32)
                sheets["char_hair_%d" % style].blit(layers["hair"], col * 32, row * 32)
    return sheets


def cell(img, cx, cy, w, h):
    out = Img(w, h)
    for y in range(h):
        for x in range(w):
            out.px[y * w + x] = img.get(cx * w + x, cy * h + y)
    return out


# ----------------------------------------------------------------------------------------------- the portraits

P_HEAD = (32.0, 27.0, 15.0, 14.5)


def portrait_layers(style, expr):
    fig = {}
    cx, cy, rx, ry = P_HEAD
    # shoulders and tunic
    for y in range(44, 64):
        half = 12 + min(y - 44, 6) * 2.6 + (y - 50) * 0.4 if y >= 50 else 12 + (y - 44) * 2.6
        for x in range(int(cx - half), int(cx + half) + 1):
            if y == 44 and abs(x + 0.5 - cx) > half - 2:
                continue
            v = TUNIC_G[1]
            if x < cx - half + 4:
                v = TUNIC_G[0]
            if x > cx + half - 6:
                v = TUNIC_G[2]
            if x > cx + half - 3:
                v = TUNIC_G[3]
            if abs(x + 0.5 - (cx - 9)) < 0.8 and y > 50 or abs(x + 0.5 - (cx + 10)) < 0.8 and y > 52:
                v = TUNIC_G[2]
            put(fig, x, y, "tunic", grey(v))
    # neck and the open collar
    for y in range(39, 49):
        for x in range(26, 38):
            if y < 46 or abs(x + 0.5 - cx) < 4.5 - (y - 46) * 1.4:
                put(fig, x, y, "skin", grey(SKIN_G[2] if y < 43 else SKIN_G[1]))
    for y in range(44, 52):
        for x in range(18, 47):
            d = abs(x + 0.5 - cx)
            if 5.0 - (y - 44) * 0.6 <= d <= 7.5 - (y - 44) * 0.25 + (2 if y < 46 else 0) and d > 2:
                put(fig, x, y, "base", COLLAR if x < cx else COLLAR_S)
    put(fig, 31, 54, "base", BUCKLE)
    put(fig, 32, 54, "base", BUCKLE)
    put(fig, 31, 55, "base", (196, 150, 70))
    put(fig, 32, 55, "base", (196, 150, 70))
    # the head
    for x, y in head_cells(0, 0, cx, cy, rx, ry):
        v = SKIN_G[0]
        if x >= cx + 8 or y >= cy + 10:
            v = SKIN_G[1]
        if (x >= cx + 12 and y >= cy - 2) or y >= cy + 12.5:
            v = SKIN_G[2]
        put(fig, x, y, "skin", grey(v))
    for ex in (int(cx - rx - 1), int(cx + rx)):  # ears
        for y in range(27, 33):
            put(fig, ex, y, "skin", grey(SKIN_G[1]))
    # the face, by expression
    lx, rx_ = 22, 38   # the eyes' left columns
    ey = 28
    brow = BELT

    def eye_open(x, y, w=4, h=5, look=(0, 0), wide=False):
        for j in range(h):
            for i in range(w):
                put(fig, x + i, y + j, "base", EYE if j < h - 2 else IRIS)
        if wide:
            for j in range(h):
                for i in range(w):
                    put(fig, x + i, y + j, "base", (250, 248, 244))
            for j in range(2):
                for i in range(2):
                    put(fig, x + 1 + i + look[0], y + 2 + j + look[1], "base", EYE)
            return
        put(fig, x + look[0] + (0 if look[0] <= 0 else 1), y + look[1], "base", GLINT)
        put(fig, x + look[0] + 1 + (0 if look[0] <= 0 else 1), y + 1 + look[1], "base", GLINT if w > 3 else EYE)

    if expr == 1:  # happy: eyes curved shut, an open smile
        for x0 in (lx, rx_):
            for i, dy_ in enumerate((2, 1, 1, 2)):
                put(fig, x0 + i, ey + dy_, "base", EYE)
            put(fig, x0 - 1, ey + 3, "base", EYE)
            put(fig, x0 + 4, ey + 3, "base", EYE)
        for x in range(28, 36):
            put(fig, x, 36, "base", MOUTH)
        for x in range(29, 35):
            put(fig, x, 37, "base", (120, 56, 64))
        for x in range(30, 34):
            put(fig, x, 38, "base", (236, 128, 136))
        put(fig, 27, 35, "base", MOUTH)
        put(fig, 36, 35, "base", MOUTH)
        for b in ((lx, 24), (rx_, 24)):
            for i in range(4):
                put(fig, b[0] + i, b[1] - (1 if i in (1, 2) else 0), "base", brow)
    elif expr == 2:  # thinking: a glance up and aside, a pursed mouth, a hand at the chin
        eye_open(lx, ey, look=(1, 0))
        eye_open(rx_, ey, look=(1, 0))
        for i in range(4):
            put(fig, lx + i, 24, "base", brow)
            put(fig, rx_ + i, 23 - (1 if i >= 2 else 0), "base", brow)
        for x in (34, 35):
            put(fig, x, 36, "base", MOUTH)
        put(fig, 36, 36, "base", MOUTH)
        for y in range(40, 50):  # the hand at the chin
            for x in range(36, 45):
                if in_ell(x, y, 40.5, 43.5, 4.6, 4.2):
                    put(fig, x, y, "skin", grey(SKIN_G[0] if x < 41 else SKIN_G[1]))
        for y in range(47, 64):  # and its sleeve
            for x in range(36 + (y - 47) // 3, 46 + (y - 47) // 3):
                if x < 56:
                    put(fig, x, y, "tunic", grey(TUNIC_G[0] if x < 39 + (y - 47) // 3 else TUNIC_G[2]))
    elif expr == 3:  # worried: brows up in the middle, a small wavering frown, a bead of sweat
        eye_open(lx, ey + 1, h=4)
        eye_open(rx_, ey + 1, h=4)
        for i in range(5):
            put(fig, lx - 1 + i, 24 - (i // 2), "base", brow)
            put(fig, rx_ + i, 22 + (i // 2), "base", brow)
        for x, y in ((29, 37), (30, 36), (31, 36), (32, 37), (33, 36), (34, 37)):
            put(fig, x, y, "base", MOUTH)
        for x, y in ((47, 22), (47, 23), (46, 24), (47, 24), (48, 24)):
            put(fig, x, y, "base", (150, 206, 240))
        put(fig, 47, 22, "base", (226, 244, 255))
    elif expr == 4:  # surprised: wide eyes, brows high, an O
        eye_open(lx, ey - 1, w=4, h=6, wide=True)
        eye_open(rx_, ey - 1, w=4, h=6, wide=True)
        for x0 in (lx, rx_):
            for i in range(4):
                put(fig, x0 + i, 21 - (1 if i in (1, 2) else 0), "base", brow)
        for x, y in ((31, 35), (32, 35), (30, 36), (33, 36), (30, 37), (33, 37), (31, 38), (32, 38)):
            put(fig, x, y, "base", MOUTH)
        for x, y in ((31, 36), (32, 36), (31, 37), (32, 37)):
            put(fig, x, y, "base", (120, 56, 64))
    else:  # neutral: a soft smile
        eye_open(lx, ey)
        eye_open(rx_, ey)
        for x0 in (lx, rx_):
            for i in range(4):
                put(fig, x0 + i, 24, "base", brow)
        for x in range(30, 34):
            put(fig, x, 36, "base", MOUTH)
        put(fig, 29, 35, "base", MOUTH)
        put(fig, 34, 35, "base", MOUTH)
    blush = 3 if expr == 1 else 2
    for x0 in (lx - 2, rx_ + 2):
        for i in range(blush + 1):
            put(fig, x0 + i, 34, "base", CHEEK)
    put(fig, 32, 32, "skin", grey(SKIN_G[1]))  # the nose
    put(fig, 32, 33, "skin", grey(SKIN_G[2]))
    hair = portrait_hair(style)
    layers = {n: Img(64, 64) for n in ("base", "skin", "tunic", "hair")}
    for (x, y), (layer, c) in fig.items():
        layers[layer].set(x, y, c)
    for (x, y), c in hair.items():
        if fig.get((x, y), ("", None))[0] == "base":
            continue
        if fig.get((x, y), ("", None))[0] == "skin" and expr == 2 and x >= 36 and y >= 40:
            continue  # the hand is in front of the hair
        layers["hair"].set(x, y, c)
    nb = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for y in range(64):
        for x in range(64):
            if (x, y) in fig or (x, y) in hair:
                continue
            if any((x + a, y + b) in hair for a, b in nb):
                layers["hair"].set(x, y, grey(HAIR_G[4]))
            elif any((x + a, y + b) in fig for a, b in nb):
                layers["base"].set(x, y, INK)
    # inner lines: where skin meets the tunic, and the hand's edge on the face
    for y in range(64):
        for x in range(64):
            k = fig.get((x, y))
            if k and k[0] == "skin" and y >= 40 and any(fig.get((x + a, y + b), ("",))[0] == "tunic" for a, b in nb):
                layers["base"].set(x, y, INK_SOFT)
                layers["skin"].set(x, y, None)
    return layers


def portrait_hair(style):
    cx, cy, rx, ry = P_HEAD
    out = {}
    for y in range(4, 64):
        for x in range(8, 57):
            r = y - (cy - ry)
            cap = in_ell(x, y, cx, cy - 1.5, rx + 2.2, ry + 1.8)
            dxc = x + 0.5 - cx
            if style == 0:  # a bob: a straight fringe at the brows, sides to the jaw
                on = cap and (r < 9.5 or abs(dxc) > 11.5 and r < 26)
                on = on or (abs(dxc) > rx - 1.5 and abs(dxc) < rx + 3 and 6 < r < 28)
                if r >= 8 and r < 10.5 and int(x) % 5 == 0:
                    on = False  # the fringe's ends
            elif style == 1:  # wavy past the shoulders, a side part
                fringe = 7.5 + (x - (cx - rx)) * 0.28
                on = cap and (r < fringe or abs(dxc) > 12)
                on = on or (abs(dxc) > rx - 2.5 and abs(dxc) < rx + 4.5 - abs(math.sin(y * 0.45)) * 1.5 and 5 < r < 42)
            else:  # short, a tuft and a side part
                fringe = 8.0 - (x - (cx - rx)) * 0.16
                on = cap and (r < fringe or (abs(dxc) > 13 and r < 14))
                on = on or (0 <= dxc < 7 and -4 <= r < 1 and dxc < 7 - (r + 4) * 1.2)
            if not on:
                continue
            v = HAIR_G[1]
            if 2 <= r <= 4.5 and -11 < dxc < 2:
                v = HAIR_G[0]  # the shine
            if dxc > rx - 4 or r > 30:
                v = HAIR_G[2]
            if (x + 2 * y) % 9 == 0 and r > 4:
                v = HAIR_G[2]
            if style == 1 and r > 22 and abs(dxc) > rx - 1:
                v = HAIR_G[3] if (y // 3) % 2 else HAIR_G[2]
            out[(x, y)] = grey(v)
    for (x, y) in list(out):
        if (x, y + 1) not in out and in_ell(x, y + 1, cx, cy, rx, ry):
            out[(x, y)] = grey(HAIR_G[3])
    return out


def portrait_sheets():
    sheets = {n: Img(320, 64) for n in ("portrait_base", "portrait_skin", "portrait_tunic", "portrait_hair_0",
                                        "portrait_hair_1", "portrait_hair_2")}
    for expr in range(5):
        for style in range(3):
            layers = portrait_layers(style, expr)
            if style == 0:
                for n in ("base", "skin", "tunic"):
                    sheets["portrait_" + n].blit(layers[n], expr * 64, 0)
            sheets["portrait_hair_%d" % style].blit(layers["hair"], expr * 64, 0)
    return sheets


# ------------------------------------------------------------------------------------------------ the ground

GRASS = (98, 170, 68)
GRASS_D = (80, 148, 56)
GRASS_DD = (66, 128, 50)
GRASS_L = (122, 190, 82)
GRASS_LL = (146, 206, 98)


def grass_tile(seed, blades=26, clover=2, flowers=()):
    rng = random.Random(seed)
    img = Img(32, 32, GRASS + (255,))
    tile_noise(img, rng, [GRASS_D, GRASS_L], 120)
    for _ in range(blades):  # a blade: a dark root and a light tip leaning a little
        x, y = rng.randrange(32), rng.randrange(32)
        lean = rng.choice((-1, 0, 1))
        img.set(x, y, GRASS_DD)
        img.set(x, (y - 1) % 32, GRASS_D)
        img.set((x + lean) % 32, (y - 2) % 32, GRASS_L)
        img.set((x + lean) % 32, (y - 3) % 32, GRASS_LL)
    for _ in range(clover):  # a clover: three round leaves
        x, y = rng.randrange(2, 29), rng.randrange(2, 29)
        for a, b in ((0, 0), (1, 0), (0, 1), (2, 1), (1, 2), (0, 2)):
            img.set(x + a, y + b, (88, 162, 74) if (a + b) % 2 else (108, 182, 86))
        img.set(x + 1, y + 1, GRASS_DD)
    for col, n in flowers:
        for _ in range(n):
            x, y = rng.randrange(2, 30), rng.randrange(2, 30)
            img.set(x, y + 1, GRASS_DD)
            img.set(x, y, col)
            img.set(x - 1, y, mix(col, GRASS, 0.35))
            img.set(x + 1, y, mix(col, GRASS, 0.35))
            img.set(x, y - 1, mix(col, (255, 255, 255), 0.3))
            if col != (248, 248, 236):
                continue
            img.set(x, y, (246, 204, 80))  # a daisy's eye
    return img


def soft_grass(seed, tufts=0, flowers=()):
    """The close-up's calmer grass: values close together, so people and words read over it."""
    rng = random.Random(seed)
    img = Img(32, 32, (106, 176, 74, 255))
    tile_noise(img, rng, [(96, 164, 68), (116, 184, 80)], 140)
    for _ in range(tufts):
        x, y = rng.randrange(3, 29), rng.randrange(4, 30)
        for dx, dy, c in ((0, 0, (86, 152, 62)), (0, -1, (124, 192, 86)), (2, 0, (86, 152, 62)), (2, -1, (124, 192, 86)),
                          (1, -1, (96, 164, 68)), (1, -2, (138, 202, 94)), (-1, -2, (124, 192, 86)), (3, -2, (124, 192, 86))):
            img.set(x + dx, y + dy, c)
    for col, n in flowers:
        for _ in range(n):
            x, y = rng.randrange(3, 29), rng.randrange(3, 29)
            img.set(x, y + 1, (80, 146, 60))
            for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1)):
                img.set(x + dx, y + dy, col)
            img.set(x, y, mix(col, (250, 210, 90), 0.6))
    return img


def dirt_tile(seed, base, dark, light, pebbles, n=150):
    rng = random.Random(seed)
    img = Img(32, 32, base + (255,))
    tile_noise(img, rng, [dark, light], n)
    for _ in range(pebbles):
        x, y = rng.randrange(32), rng.randrange(32)
        img.set(x, y, (156, 142, 128))
        img.set((x + 1) % 32, y, (128, 114, 102))
        img.set(x, (y - 1) % 32, (194, 182, 166))
    return img


def cobble_tile(seed, stone, joint, lit, shade, var=10):
    """Hand-laid plaza stones: rows of uneven stones, each lit on its top left and shaded on its bottom right."""
    rng = random.Random(seed)
    img = Img(32, 32, joint + (255,))
    y = 0
    for rh in (8, 8, 8, 8):
        x0 = rng.randrange(0, 6)
        x = x0
        while x < x0 + 32:
            w = rng.choice((7, 8, 9, 10))
            if x + w > x0 + 32:
                w = x0 + 32 - x
            tone = rng.randrange(-var, var + 1)
            base = tuple(max(0, min(255, c + tone)) for c in stone)
            for yy in range(y, y + rh - 1):
                for xx in range(x, x + w - 1):
                    corner = (xx in (x, x + w - 2)) and (yy in (y, y + rh - 2))
                    if corner:
                        continue
                    c = base
                    if yy == y or xx == x:
                        c = tuple(max(0, min(255, a + b - s)) for a, b, s in zip(base, lit, stone))
                    elif yy == y + rh - 2 or xx == x + w - 2:
                        c = tuple(max(0, min(255, a + b - s)) for a, b, s in zip(base, shade, stone))
                    img.set(xx % 32, yy, c)
            x += w
        y += rh
    return img


def crops_tile():
    rng = random.Random("crops")
    img = Img(32, 32, (150, 104, 66, 255))
    for y in range(32):
        r = y % 8
        for x in range(32):
            if r in (0, 1):
                c = (120, 80, 50)       # a furrow
            elif r in (2, 3):
                c = (168, 120, 78)      # the ridge's lit side
            else:
                c = (150, 104, 66)
            img.set(x, y, c)
    tile_noise(img, rng, [(134, 92, 58), (176, 130, 86)], 60)
    for row in range(4):
        for i in range(4):
            x, y = i * 8 + 3 + (row % 2) * 4, row * 8 + 5
            leaf, dark = ((110, 186, 76), (70, 136, 52)) if (row + i) % 3 else ((136, 200, 84), (86, 150, 56))
            for dx, dy, c in ((0, 0, dark), (0, -1, leaf), (-1, -1, leaf), (1, -1, leaf), (-2, -2, leaf), (2, -2, leaf),
                              (0, -2, dark), (-1, -3, leaf), (1, -3, leaf), (0, -4, (160, 214, 104))):
                img.set((x + dx) % 32, (y + dy) % 32, c)
            if (row + i) % 4 == 1:
                img.set(x % 32, (y + 1) % 32, (236, 140, 60))  # a carrot's shoulder
    return img


def woods_tile(seed, base, dark, light, leaves, n=170):
    rng = random.Random(seed)
    img = Img(32, 32, base + (255,))
    tile_noise(img, rng, [dark, light], n)
    for _ in range(leaves):
        x, y = rng.randrange(32), rng.randrange(32)
        c = rng.choice(((190, 120, 60), (206, 152, 70), (150, 96, 56)))
        img.set(x, y, c)
        img.set((x + 1) % 32, y, mix(c, base, 0.4))
    for _ in range(2):  # a twig
        x, y = rng.randrange(32), rng.randrange(32)
        for i in range(4):
            img.set((x + i) % 32, (y + i // 2) % 32, (110, 80, 56))
    return img


# --------------------------------------------------------------------------------------------- the buildings


def shingles(img, x0, y0, x1, y1, row_h, tones, gap, seed, half_at=None):
    """Scalloped shingles in rows over x0..x1, y0..y1 (only where `half_at(y)` gives a row's extent)."""
    rng = random.Random(seed)
    for y in range(y0, y1 + 1):
        lo, hi = half_at(y) if half_at else (x0, x1)
        r = (y - y0) % row_h
        off = ((y - y0) // row_h) % 2 * 3
        for x in range(lo, hi + 1):
            k = (x - lo + off) % 6
            c = tones[1]
            if r == 0:
                c = tones[0]
            if r >= row_h - 2 and k in (0, 5):
                c = gap
            elif r == row_h - 1:
                c = tones[2]
            if k == 5 and r < row_h - 2:
                c = tones[2]
            img.set(x, y, c)
    _ = rng


def cottage():
    base = Img(64, 64)
    roof = Img(64, 64)
    glow = Img(64, 64)
    # stone chimney (its top shows over the roof)
    for y in range(4, 30):
        for x in range(44, 52):
            c = (150, 140, 132) if (x + (y // 3) * 2) % 5 else (120, 110, 104)
            if (y % 3) == 0:
                c = (116, 106, 100)
            if x == 44:
                c = (172, 162, 152)
            base.set(x, y, c)
    for x in range(43, 53):
        base.set(x, 4, (110, 100, 96))
        base.set(x, 5, (176, 166, 156))
    # walls: plaster and timber
    for y in range(30, 53):
        for x in range(8, 56):
            c = CREAM if x < 44 else (226, 212, 184)
            if (x * 7 + y * 13) % 23 == 0:
                c = (232, 218, 190)
            base.set(x, y, c)
    beam, beam_d = (122, 80, 52), (92, 58, 38)
    for x0 in (8, 31, 54):
        base.rect(x0, 30, x0 + 1, 52, beam)
        base.set(x0 + 1, 31, beam_d)
    base.rect(8, 30, 55, 31, beam)
    base.rect(8, 51, 55, 52, beam_d)
    for i in range(10):  # braces
        base.set(10 + i, 50 - i * 2, beam)
        base.set(10 + i, 49 - i * 2, beam)
    # foundation stones
    rng = random.Random("found")
    for y in range(53, 61):
        for x in range(6, 58):
            base.set(x, y, (132, 124, 118))
    x = 6
    while x < 58:
        w = rng.choice((5, 6, 7))
        for yy in range(53, 61):
            for xx in range(x, min(x + w - 1, 58)):
                r = yy - 53
                c = (166, 158, 148) if r in (0, 4) else (148, 140, 132)
                if r in (3, 7):
                    c = (112, 104, 98)
                base.set(xx, yy, c)
        x += w
    base.rect(6, 56, 57, 56, (112, 104, 98))
    # window, mullioned, with a flower box
    base.rect(13, 35, 28, 46, beam_d)
    for y in range(36, 46):
        for x in range(14, 28):
            pane = (126, 160, 178) if (x + y) % 9 else (168, 196, 208)
            if y < 39 and x < 19:
                pane = (176, 204, 214)
            base.set(x, y, pane)
            glow.set(x, y, (255, 206, 120) if (x + y) % 7 else (255, 230, 160))
    base.rect(20, 36, 21, 45, beam)
    base.rect(14, 40, 27, 40, beam)
    for x in range(20, 22):
        for y in range(36, 46):
            glow.set(x, y, None)
    for x in range(14, 28):
        glow.set(x, 40, None)
    base.rect(12, 47, 29, 49, (150, 98, 60))
    base.rect(12, 49, 29, 49, beam_d)
    for i, col in enumerate(((232, 84, 92), (250, 206, 90), (240, 140, 186), (232, 84, 92), (250, 206, 90), (240, 140, 186))):
        fx = 14 + i * 3
        base.set(fx, 45, col)
        base.set(fx + 1, 46, col)
        base.set(fx - 1, 46, mix(col, (255, 255, 255), 0.3))
        base.set(fx, 46, (90, 150, 64))
    # the door: arched planks, a ring handle, a step
    for y in range(36, 53):
        for x in range(36, 48):
            if y < 40 and ((x + 0.5 - 42) / 6) ** 2 + ((y + 0.5 - 40) / 4) ** 2 > 1:
                continue
            c = (150, 98, 60) if (x - 36) % 3 else (118, 74, 46)
            if x == 36 or x == 47:
                c = beam_d
            base.set(x, y, c)
    base.set(45, 45, (236, 196, 96))
    base.set(45, 46, (184, 140, 64))
    base.rect(35, 53, 48, 54, (176, 168, 158))
    base.set(42, 38, (255, 230, 160))  # the door's little window
    base.set(41, 38, (168, 196, 208))
    glow.set(42, 38, (255, 230, 160))
    glow.set(41, 38, (255, 214, 130))
    base.outline()
    # the roof: shingles over a trapezoid, a ridge, eaves
    def extent(y):
        half = 13 + (y - 8) * 1.18
        return int(32 - half), int(31 + half)
    shingles(roof, 0, 9, 63, 31, 4, (grey(255), grey(226), grey(196)), grey(120), "roof", extent)
    for y in range(29, 33):
        lo, hi = extent(min(y, 31))
        for x in range(lo, hi + 1):
            roof.set(x, y, grey(176 if y < 31 else 150))
    lo, hi = extent(9)
    for x in range(lo, hi + 1):
        roof.set(x, 8, grey(255))
    for y in range(8, 33):  # the shaded right side of the roof
        lo, hi = extent(min(y, 31))
        for x in range(hi - 3, hi + 1):
            c = roof.get(x, y)
            if c:
                roof.set(x, y, grey(max(0, c[0] - 40)))
    # the chimney stands in front of the roof's back slope: leave its column clear above the eaves
    for y in range(4, 20):
        for x in range(44, 52):
            roof.set(x, y, None)
    roof.outline(grey(90))
    for y in range(4, 20):  # and the chimney's own edge, in the base layer
        for x in (43, 52):
            if base.get(x, y) is None:
                base.set(x, y, INK)
    # glow: warm spill around the window and door, soft
    for y in range(28, 60):
        for x in range(4, 56):
            if glow.get(x, y):
                continue
            d = min(math.hypot((x - 21) / 1.3, y - 41), math.hypot(x - 42, y - 44) * 1.4)
            a = int(max(0, 1 - d / 12) ** 2 * 120)
            if a > 6:
                glow.set(x, y, (255, 196, 110, a))
    return base, roof, glow


def stall():
    img = Img(48, 48)
    wood, wood_d, wood_l = (146, 96, 58), (102, 66, 42), (176, 124, 80)
    for x0 in (6, 39):  # posts
        img.rect(x0, 14, x0 + 2, 45, wood)
        img.rect(x0 + 2, 14, x0 + 2, 45, wood_d)
    # counter
    for y in range(29, 41):
        for x in range(3, 45):
            c = wood if (y - 29) % 4 else wood_d
            if y == 29:
                c = wood_l
            img.set(x, y, c)
    img.rect(3, 29, 44, 30, wood_l)
    img.rect(3, 40, 44, 41, wood_d)
    # baskets with apples, greens and bread
    for i, (fill, fill_d) in enumerate((((222, 70, 70), (172, 44, 50)), ((114, 186, 76), (74, 140, 54)), ((222, 168, 96), (180, 124, 62)))):
        bx = 6 + i * 13
        for y in range(23, 29):
            for x in range(bx, bx + 11):
                img.set(x, y, (196, 150, 90) if (x + y) % 2 else (168, 124, 72))
        img.rect(bx, 23, bx + 10, 23, (214, 172, 110))
        for j in range(5):
            cx_ = bx + 1 + j * 2
            img.ellipse(cx_ + 0.5, 21.5 + (j % 2), 1.6, 1.6, fill)
            img.set(cx_, 21 + (j % 2), mix(fill, (255, 255, 255), 0.4))
            img.set(cx_ + 1, 23, fill_d)
    # the striped awning with a scalloped edge
    for y in range(4, 16):
        for x in range(2, 46):
            stripe = ((x - 2) // 5) % 2
            c = (220, 76, 72) if stripe == 0 else (250, 240, 220)
            if y < 6:
                c = mix(c, (255, 255, 255), 0.18)
            if y >= 13:
                c = mix(c, (60, 30, 30), 0.15)
            img.set(x, y, c)
    for x in range(2, 46):
        k = (x - 2) % 5
        if k in (1, 2, 3):
            img.set(x, 16, (220, 76, 72) if ((x - 2) // 5) % 2 == 0 else (250, 240, 220))
        if k == 2:
            img.set(x, 17, (186, 58, 58) if ((x - 2) // 5) % 2 == 0 else (220, 206, 184))
    img.rect(1, 3, 46, 3, (132, 84, 52))
    img.outline()
    return img


def well():
    img = Img(32, 32)
    wood, wood_d = (140, 92, 56), (98, 62, 40)
    for x0 in (6, 24):
        img.rect(x0, 7, x0 + 1, 21, wood)
        img.set(x0 + 1, 8, wood_d)
    img.rect(6, 10, 25, 10, wood_d)  # the crossbar
    img.line(16, 11, 16, 14, (210, 190, 140))  # the rope
    img.rect(14, 15, 18, 18, (150, 98, 60))  # the bucket
    img.rect(14, 15, 18, 15, (186, 132, 82))
    img.rect(14, 17, 18, 17, (98, 98, 110))
    # a little shingled roof
    for y in range(1, 8):
        half = 4 + (y - 1) * 2
        for x in range(16 - half, 16 + half):
            c = (176, 96, 70) if (x + (y % 2) * 2) % 4 else (136, 70, 52)
            if y == 1:
                c = (206, 124, 92)
            if y == 7:
                c = (120, 62, 46)
            img.set(x, y, c)
    # the stone ring, water within
    for y in range(18, 30):
        for x in range(3, 29):
            if not in_ell(x, y, 16, 24, 13, 6):
                continue
            stone = (168, 160, 152) if ((x // 4) + (y // 3)) % 2 else (146, 138, 132)
            if (x % 4 == 0) or (y % 3 == 0):
                stone = (118, 110, 106)
            img.set(x, y, stone)
    for y in range(19, 23):
        for x in range(7, 25):
            if in_ell(x, y, 16, 21, 8.5, 2.3):
                img.set(x, y, (74, 140, 200) if (x + y) % 5 else (150, 206, 246))
    img.set(13, 20, (226, 244, 255))
    img.set(19, 21, (226, 244, 255))
    img.outline()
    return img


def workshop():
    img = Img(64, 64)
    wood, wood_d, wood_l = (128, 84, 54), (92, 58, 38), (158, 108, 70)
    # stone chimney with the hearth's glow, at the left
    for y in range(4, 54):
        for x in range(6, 16):
            c = (150, 140, 132) if (x + (y // 3) * 2) % 5 else (122, 112, 106)
            if y % 3 == 0:
                c = (112, 104, 98)
            img.set(x, y, c)
    img.rect(5, 4, 16, 5, (172, 164, 154))
    # walls: dark planks
    for y in range(28, 56):
        for x in range(16, 58):
            c = wood if (x - 16) % 4 else wood_d
            if (x * 5 + y * 3) % 17 == 0:
                c = wood_l
            img.set(x, y, c)
    # the wide open door: a hearth's warm light, an anvil
    for y in range(34, 56):
        for x in range(26, 44):
            img.set(x, y, (70, 46, 36) if y < 44 else (88, 60, 44))
    img.rect(25, 33, 44, 33, wood_d)
    img.ellipse(30, 47, 3, 3, (232, 120, 48))
    img.ellipse(30, 47, 1.6, 1.6, (255, 206, 96))
    img.rect(34, 46, 41, 47, (96, 98, 110))   # the anvil
    img.rect(36, 48, 39, 51, (76, 78, 90))
    img.rect(33, 46, 34, 46, (130, 132, 146))
    # a tool rack on the wall
    img.rect(47, 36, 56, 37, wood_l)
    for i, c in enumerate(((180, 180, 190), (150, 104, 60), (180, 180, 190))):
        img.line(48 + i * 3, 38, 48 + i * 3, 44, (150, 104, 60))
        img.rect(47 + i * 3, 38, 49 + i * 3, 39, c)
    # the roof: dark shingles (not tinted)
    def extent(y):
        half = 14 + (y - 10) * 1.3
        return max(14, int(37 - half)), min(63, int(36 + half))
    shingles(img, 0, 10, 63, 29, 4, ((176, 108, 84), (150, 92, 72), (124, 72, 56)), (82, 46, 38), "ws", extent)
    for x in range(extent(10)[0], extent(10)[1] + 1):
        img.set(x, 9, (176, 112, 88))
    for y in range(4, 12):  # the chimney over the roof
        for x in range(6, 16):
            img.set(x, y, (150, 140, 132) if (x + y) % 4 else (120, 110, 104))
    # crates and a barrel outside
    for bx, by in ((46, 52), (53, 52), (50, 46)):
        img.rect(bx, by, bx + 6, by + 6, (196, 150, 90))
        img.rect(bx, by, bx + 6, by, (220, 178, 116))
        img.line(bx, by, bx + 6, by + 6, (150, 104, 60))
        img.rect(bx + 6, by, bx + 6, by + 6, (150, 104, 60))
    img.ellipse(20, 55, 3.5, 4.5, (150, 98, 60))
    img.rect(17, 53, 23, 53, (96, 98, 110))
    img.rect(17, 57, 23, 57, (96, 98, 110))
    img.outline()
    return img


def fence():
    img = Img(32, 32)
    wood, wood_d, wood_l = (166, 116, 72), (118, 78, 50), (198, 150, 98)
    for y in (12, 20):
        img.rect(0, y, 31, y + 2, wood)
        img.rect(0, y, 31, y, wood_l)
        img.rect(0, y + 2, 31, y + 2, wood_d)
        for x in range(0, 32, 7):
            img.set(x + 3, y + 1, wood_d)  # grain
    for x0 in (3, 25):
        img.rect(x0, 8, x0 + 3, 29, wood)
        img.rect(x0, 8, x0, 29, wood_l)
        img.rect(x0 + 3, 8, x0 + 3, 29, wood_d)
        img.rect(x0, 8, x0 + 3, 8, (214, 170, 116))
        img.set(x0 + 1, 7, wood_l)
        img.set(x0 + 2, 7, wood)
    img.outline()
    return img


def tree_parts():
    trunk = Img(48, 64)
    crown = Img(48, 64)
    bark, bark_d, bark_l = (122, 84, 56), (86, 58, 40), (150, 108, 72)
    for y in range(32, 62):
        flare = max(0, y - 54)
        for x in range(19 - flare, 29 + flare):
            c = bark
            if x <= 20 - flare:
                c = bark_l
            if x >= 26 + flare:
                c = bark_d
            if (x * 3 + y) % 7 == 0 and 20 < x < 27:
                c = bark_d  # the bark's grain
            trunk.set(x, y, c)
    trunk.rect(22, 44, 23, 46, bark_d)  # a knot
    trunk.set(22, 44, (70, 46, 32))
    trunk.outline()
    rng = random.Random("crown")
    leaf = [(52, 112, 60), (68, 136, 66), (90, 160, 76), (118, 184, 88), (150, 204, 104)]
    blobs = [(24, 16, 14), (13, 24, 10), (35, 24, 10), (18, 32, 10), (30, 33, 11), (24, 26, 13), (10, 31, 7), (38, 31, 7)]
    for y in range(64):
        for x in range(48):
            best = None
            for bx, by, br in blobs:
                d = math.hypot(x + 0.5 - bx, (y + 0.5 - by) * 1.1)
                if d <= br:
                    # light from the upper left: lighter toward each blob's upper left, darker toward its bottom
                    t = ((x - bx) * 0.5 + (y - by) * 0.9) / br
                    best = t if best is None else min(best, t)
            if best is None:
                continue
            k = 2 - best * 2.0 + (rng.random() - 0.5) * 0.9
            crown.set(x, y, leaf[max(0, min(4, int(round(k))))])
    for _ in range(26):  # dapples of light
        x, y = rng.randrange(8, 34), rng.randrange(5, 26)
        if crown.get(x, y):
            crown.set(x, y, leaf[4])
            if crown.get(x + 1, y):
                crown.set(x + 1, y, leaf[3])
    crown.outline((36, 70, 44))
    return trunk, crown


def lantern():
    img = Img(16, 32)
    wood, wood_d = (110, 74, 50), (80, 52, 36)
    img.rect(6, 9, 7, 29, wood)
    img.rect(7, 9, 7, 29, wood_d)
    img.rect(4, 28, 9, 30, (124, 118, 112))
    img.rect(6, 6, 13, 7, wood)
    img.rect(11, 8, 11, 8, (60, 56, 62))
    # the lantern: an iron frame round warm glass
    img.rect(9, 9, 13, 9, (60, 56, 62))
    img.rect(9, 10, 13, 15, (255, 214, 120))
    img.rect(10, 11, 12, 13, (255, 240, 180))
    img.rect(9, 10, 9, 15, (60, 56, 62))
    img.rect(13, 10, 13, 15, (60, 56, 62))
    img.rect(9, 16, 13, 16, (60, 56, 62))
    img.set(11, 17, (60, 56, 62))
    img.outline()
    return img


def parchment():
    rng = random.Random("parch")
    img = Img(48, 48, (238, 222, 184, 255))
    tile_noise(img, rng, [(230, 212, 172), (244, 232, 198), (226, 206, 164)], 380)
    for y in range(48):
        for x in range(48):
            d = min(x, y, 47 - x, 47 - y)
            if d <= 2:
                img.set(x, y, ((92, 60, 40), (150, 102, 64), (124, 82, 52))[d])
            elif d == 3:
                img.set(x, y, (200, 172, 128))
            elif d == 6:
                img.set(x, y, (152, 112, 78))  # an ink line inside the frame
    for cx_, cy_ in ((6, 6), (41, 6), (6, 41), (41, 41)):  # a brass stud at each corner
        img.rect(cx_ - 1, cy_ - 1, cx_ + 1, cy_ + 1, (214, 172, 86))
        img.set(cx_ - 1, cy_ - 1, (248, 220, 140))
        img.set(cx_ + 1, cy_ + 1, (150, 110, 50))
    img.set(0, 0, None)
    img.set(47, 0, None)
    img.set(0, 47, None)
    img.set(47, 47, None)
    return img


def map_pin():
    img = Img(16, 24)
    img.ellipse(8.5, 21.5, 4.5, 1.6, (40, 24, 20, 90))
    img.line(8, 12, 8, 20, (150, 140, 130))
    img.set(8, 20, (110, 100, 96))
    img.ellipse(8, 7, 6, 6, (196, 46, 56))
    img.ellipse(7, 6, 3.5, 3.5, (226, 76, 80))
    img.rect(5, 3, 6, 4, (255, 170, 160))
    img.rect(6, 12, 10, 13, (214, 172, 86))
    img.set(6, 12, (248, 220, 140))
    for y in range(24):
        for x in range(16):
            c = img.get(x, y)
            if c and c[3] == 255 and y < 15:
                pass
    shape = Img(16, 24)
    for y in range(15):
        for x in range(16):
            shape.px[y * 16 + x] = img.get(x, y)
    shape.outline()
    for y in range(15, 24):
        for x in range(16):
            shape.px[y * 16 + x] = img.get(x, y)
    return shape


def icon(kind, size=16):
    img = Img(size, size)
    if kind == "food":  # an apple with a leaf
        img.ellipse(8, 9.5, 5.5, 5.2, (214, 58, 62))
        img.ellipse(6.5, 8, 2.6, 2.4, (238, 96, 90))
        img.set(5, 7, (255, 190, 176))
        img.rect(10, 12, 12, 13, (170, 40, 50))
        img.line(8, 3, 8, 5, (110, 72, 46))
        img.set(9, 3, (96, 168, 72))
        img.set(10, 2, (96, 168, 72))
        img.set(10, 3, (126, 196, 86))
        img.set(11, 2, (126, 196, 86))
    elif kind == "coin":
        img.ellipse(8, 8, 6, 6, (226, 170, 56))
        img.ellipse(8, 8, 4.6, 4.6, (250, 208, 92))
        img.ellipse(7.5, 7.5, 3, 3, (254, 226, 128))
        img.rect(7, 5, 8, 10, (206, 150, 46))
        img.set(6, 5, (255, 246, 200))
        img.set(5, 6, (255, 246, 200))
    elif kind == "sun":
        for i in range(8):
            a = i * math.pi / 4
            img.line(round(8 + math.cos(a) * 5), round(8 + math.sin(a) * 5), round(8 + math.cos(a) * 7), round(8 + math.sin(a) * 7), (250, 196, 70))
        img.ellipse(8, 8, 4.2, 4.2, (252, 210, 80))
        img.ellipse(7.3, 7.3, 2.2, 2.2, (255, 238, 150))
    elif kind == "moon":
        img.ellipse(8, 8, 6, 6, (226, 228, 250))
        img.ellipse(5.7, 7.3, 1.2, 1.2, (196, 200, 232))
        img.ellipse(8.5, 11, 1, 1, (196, 200, 232))
        cut = Img(16, 16)
        cut.ellipse(11, 6, 5.2, 5.2, (1, 1, 1))
        for y in range(16):
            for x in range(16):
                if cut.get(x, y):
                    img.set(x, y, None)
                    img.px[y * 16 + x] = None
    img.outline()
    return img


def marker():
    img = Img(16, 16)
    for y in range(3, 11):
        half = 6 - (y - 3) * 0.8
        for x in range(16):
            if abs(x + 0.5 - 8) <= half:
                img.set(x, y, (250, 214, 90) if x < 8 else (226, 176, 60))
    img.set(5, 4, (255, 244, 190))
    img.set(6, 4, (255, 244, 190))
    img.outline()
    return img


# ------------------------------------------------------------------------------------- emotes, things, map icons


def bubble(img, ox, kind):
    """One 16 px emote: a cream bubble with a tail, and its picture inside (pale green for the sick)."""
    paper, edge = ((226, 242, 214) if kind == "sick" else (252, 246, 232)), INK
    if kind == "thinking":  # a cloud and two little puffs
        for cx_, cy_, r in ((6, 6, 3.6), (10, 5, 3.6), (8, 8, 4.0), (11, 8, 3.0)):
            img_ell(img, ox, cx_, cy_, r, r * 0.9, paper)
        img_ell(img, ox, 3.5, 13, 1.4, 1.2, paper)
        img_ell(img, ox, 1.5, 15, 0.8, 0.8, paper)
    else:
        for y in range(1, 12):
            for x in range(1, 15):
                if (x in (1, 14)) and (y in (1, 11)):
                    continue
                img.set(ox + x, y, paper)
        for i, (x, y) in enumerate(((5, 12), (6, 12), (5, 13))):
            img.set(ox + x, y, paper)
    pic = Img(16, 16)
    red, red_d = (226, 72, 86), (176, 44, 64)
    if kind == "talk":
        for x in (4, 7, 10):
            pic.rect(x, 6, x + 1, 7, (110, 96, 110))
    elif kind in ("heart", "broken"):
        col, col_d = ((226, 72, 86), (176, 44, 64)) if kind == "heart" else ((236, 128, 112), (196, 92, 84))
        for y, (a, b) in enumerate(((4, 6), (3, 7), (3, 12), (4, 11), (5, 10), (6, 9), (7, 8))):
            pic.rect(a, 3 + y, b, 3 + y, col)
        pic.rect(9, 3, 11, 3, col)
        pic.rect(8, 4, 12, 4, col)
        pic.set(4, 4, (255, 200, 200))
        pic.set(11, 6, col_d)
        if kind == "broken":
            for x, y in ((8, 3), (7, 5), (8, 6), (7, 7), (8, 8)):
                pic.set(x, y, (252, 246, 232))
    elif kind == "exclaim":
        pic.rect(7, 2, 8, 7, red)
        pic.rect(7, 9, 8, 10, red)
        pic.set(7, 2, (255, 160, 160))
    elif kind == "question":
        blue = (72, 120, 210)
        for x, y in ((6, 3), (7, 2), (8, 2), (9, 3), (9, 4), (8, 5), (7, 6), (7, 7), (7, 9), (7, 10)):
            pic.set(x, y, blue)
            pic.set(x + 1, y, blue) if (x, y) in ((7, 6), (7, 7), (7, 9), (7, 10)) else None
    elif kind == "zzz":
        blue = (96, 120, 200)
        for ox_, oy, s in ((3, 6, 4), (8, 3, 3)):
            pic.rect(ox_, oy, ox_ + s - 1, oy, blue)
            pic.line(ox_ + s - 1, oy + 1, ox_, oy + s - 2, blue)
            pic.rect(ox_, oy + s - 1, ox_ + s - 1, oy + s - 1, blue)
    elif kind == "coin":
        pic.ellipse(8, 6.5, 4, 4, (226, 170, 56))
        pic.ellipse(8, 6.5, 2.8, 2.8, (250, 208, 92))
        pic.rect(8, 5, 8, 8, (206, 150, 46))
        pic.set(6, 4, (255, 246, 200))
    elif kind == "food":
        pic.ellipse(8, 7, 3.8, 3.6, (214, 58, 62))
        pic.set(6, 5, (255, 190, 176))
        pic.set(8, 2, (110, 72, 46))
        pic.set(9, 2, (96, 168, 72))
    elif kind == "promise":  # a sky-blue ribbon knot
        blue, blue_d = (110, 176, 232), (66, 126, 196)
        pic.rect(7, 5, 8, 7, blue_d)
        for x, y in ((4, 3), (5, 4), (6, 5), (4, 4), (4, 5), (4, 6), (5, 6), (4, 7), (5, 7), (6, 7),
                     (11, 3), (10, 4), (9, 5), (11, 4), (11, 5), (11, 6), (10, 6), (11, 7), (10, 7), (9, 7)):
            pic.set(x, y, blue)
        for x, y in ((6, 8), (5, 9), (5, 10), (9, 8), (10, 9), (10, 10)):
            pic.set(x, y, blue_d)
    elif kind == "thinking":
        for x in (5, 8, 11):
            pic.rect(x, 6, x, 7, (110, 96, 110))
    elif kind == "sick":  # a dizzy green swirl and a bead of sweat
        swirl = (92, 150, 88)
        for x, y in ((5, 3), (6, 3), (7, 3), (8, 3), (4, 4), (9, 4), (3, 5), (6, 5), (7, 5), (10, 5), (3, 6), (5, 6),
                     (8, 6), (10, 6), (3, 7), (5, 7), (6, 7), (8, 7), (10, 7), (4, 8), (9, 8), (5, 9), (6, 9), (7, 9), (8, 9)):
            pic.set(x, y, swirl)
        pic.set(7, 5, (140, 196, 120))
        pic.set(12, 4, (120, 176, 226))
        pic.rect(11, 5, 13, 6, (120, 176, 226))
        pic.set(12, 7, (88, 138, 200))
        pic.set(13, 6, (88, 138, 200))
        pic.set(11, 5, (214, 236, 252))
    img.blit(pic, ox, 0)
    # the bubble's edge
    sub = Img(16, 16)
    for y in range(16):
        for x in range(16):
            sub.px[y * 16 + x] = img.get(ox + x, y)
    sub.outline(edge)
    for y in range(16):
        for x in range(16):
            img.px[y * img.w + ox + x] = sub.px[y * 16 + x]
    _ = red_d


def img_ell(img, ox, cx, cy, rx, ry, c):
    for y in range(16):
        for x in range(16):
            if in_ell(x, y, cx, cy, rx, ry):
                img.set(ox + x, y, c)


EMOTES = ("talk", "heart", "exclaim", "question", "zzz", "coin", "food", "promise", "broken", "thinking", "sick")
THINGS = ("berries", "flower", "stall", "bench", "bed")
GOODS = ("wood", "tools", "remedy")
MAP_ICONS = ("plaza", "market", "workshop", "field", "woods", "home", "you")


def emote_sheet():
    img = Img(16 * len(EMOTES), 16)
    for i, k in enumerate(EMOTES):
        bubble(img, i * 16, k)
    return img


def goods_cell(kind):
    """economy-1: a good's 16 px icon (art.gd GOODS), warm and outlined like the things."""
    img = Img(16, 16)
    if kind == "wood":  # three split logs, stacked, their round cut ends to the right, a rope round the middle
        bark, bark_d, bark_l, gap = (150, 98, 60), (118, 74, 46), (186, 132, 82), (84, 52, 36)
        face, ring = (236, 200, 138), (196, 148, 94)
        for x0, x1, y0 in ((4, 10, 2), (2, 11, 6), (3, 12, 10)):
            img.rect(x0, y0, x1, y0 + 3, bark)
            img.rect(x0, y0, x1, y0, bark_l)
            img.rect(x0, y0 + 3, x1, y0 + 3, gap if y0 < 10 else bark_d)
            for x in range(x0 + 2, x1 - 1, 3):
                img.set(x, y0 + 2, bark_d)
            img.rect(x1 + 1, y0, x1 + 2, y0 + 3, face)
            img.rect(x1 + 3, y0 + 1, x1 + 3, y0 + 2, face)
            img.set(x1 + 2, y0 + 1, ring)
            img.set(x1 + 2, y0 + 2, ring)
            img.rect(x1 + 1, y0, x1 + 1, y0 + 3, ring)
        for y in range(2, 14):
            img.set(6, y, (212, 180, 112))
            img.set(7, y, (156, 124, 72))
    elif kind == "tools":  # a forged hammer: an ash handle up to an iron head, a glint on its face
        handle, handle_d = (190, 136, 86), (134, 90, 54)
        for y in range(16):
            for x in range(16):
                qx, qy = x + 0.5, y + 0.5
                u, v = (qx - 3.5 - (13.0 - qy)) / 1.4142, (qx - 3.5 + (13.0 - qy)) / 1.4142  # across, along the handle
                if abs(u) <= 0.95 and 0.0 <= v <= 11.0:
                    img.set(x, y, handle if u < 0.2 else handle_d)
                a, b = (qx - 10.5 + qy - 5.5) / 1.4142, (qx - 10.5 - (qy - 5.5)) / 1.4142  # along the head, along the handle
                if abs(a) <= 4.3 and abs(b) <= 1.9:
                    img.set(x, y, (204, 208, 220) if b > 0.7 else ((106, 110, 126) if b < -0.7 else (156, 160, 176)))
        img.set(11, 3, (246, 248, 255))
        img.set(12, 3, (226, 230, 244))
        img.set(3, 12, (110, 72, 46))
    elif kind == "remedy":  # a corked phial of green-gold elixir, a leaf and a sparkle
        img.ellipse(7.5, 10.5, 4.6, 4.2, (206, 230, 226))
        img.rect(6, 4, 8, 6, (206, 230, 226))
        for y in range(9, 15):
            for x in range(16):
                if img.get(x, y) is not None:
                    img.set(x, y, (150, 198, 72) if y > 10 else (196, 224, 104))
        img.rect(5, 12, 9, 13, (124, 172, 60))
        img.set(5, 10, (244, 252, 230))
        img.set(4, 11, (244, 252, 230))
        img.set(8, 11, (236, 246, 160))
        img.rect(5, 2, 9, 3, (178, 124, 78))
        img.rect(5, 3, 9, 3, (140, 94, 58))
        img.set(11, 4, (96, 168, 72))
        img.set(12, 3, (126, 196, 86))
        img.set(11, 3, (126, 196, 86))
        img.set(13, 8, (255, 246, 190))
    img.outline()
    if kind == "remedy":  # the sparkle sits on the outline, its own light
        for x, y in ((13, 7), (13, 9), (12, 8), (14, 8)):
            img.set(x, y, (250, 226, 120))
    return img


def goods_sheet():
    img = Img(16 * len(GOODS), 16)
    for i, k in enumerate(GOODS):
        img.blit(goods_cell(k), i * 16, 0)
    return img


def thing_cell(kind):
    img = Img(16, 16)
    if kind == "berries":
        img.ellipse(8, 9, 6.5, 5.5, (66, 134, 62))
        img.ellipse(6.5, 7.5, 3.5, 3, (92, 160, 76))
        for x, y in ((5, 9), (9, 7), (11, 10), (7, 12), (10, 12)):
            img.rect(x, y, x + 1, y + 1, (214, 52, 92))
            img.set(x, y, (255, 150, 180))
    elif kind == "flower":
        img.line(8, 8, 8, 14, (76, 146, 62))
        img.rect(9, 11, 10, 11, (96, 168, 72))
        for a in range(5):
            ang = a * 2 * math.pi / 5 - math.pi / 2
            img.ellipse(8 + math.cos(ang) * 3, 6 + math.sin(ang) * 3, 1.8, 1.8, (244, 150, 196))
        img.ellipse(8, 6, 1.5, 1.5, (250, 214, 90))
    elif kind == "stall":
        img.rect(2, 8, 13, 13, (150, 98, 60))
        img.rect(2, 8, 13, 8, (186, 132, 82))
        img.rect(3, 9, 3, 14, (110, 72, 46))
        img.rect(12, 9, 12, 14, (110, 72, 46))
        for x in range(1, 15):
            img.rect(x, 3, x, 6, (220, 76, 72) if (x // 2) % 2 else (250, 240, 220))
        img.set(5, 7, (222, 70, 70))
        img.set(8, 7, (114, 186, 76))
        img.set(10, 7, (222, 168, 96))
    elif kind == "bench":
        img.rect(1, 6, 14, 7, (176, 124, 80))
        img.rect(1, 9, 14, 10, (150, 98, 60))
        img.rect(1, 9, 14, 9, (186, 132, 82))
        img.rect(2, 11, 3, 14, (110, 72, 46))
        img.rect(12, 11, 13, 14, (110, 72, 46))
        img.rect(2, 4, 3, 8, (110, 72, 46))
        img.rect(12, 4, 13, 8, (110, 72, 46))
    elif kind == "bed":
        img.rect(1, 4, 14, 13, (150, 98, 60))
        img.rect(2, 5, 13, 12, (236, 232, 222))
        img.rect(2, 8, 13, 12, (110, 150, 210))
        img.rect(2, 8, 13, 8, (150, 186, 236))
        img.rect(3, 5, 7, 7, (252, 250, 244))
        img.rect(1, 13, 1, 14, (110, 72, 46))
        img.rect(14, 13, 14, 14, (110, 72, 46))
    img.outline()
    return img


def things_sheet():
    img = Img(80, 16)
    for i, k in enumerate(THINGS):
        img.blit(thing_cell(k), i * 16, 0)
    return img


def map_icon_cell(kind):
    img = Img(16, 16)
    if kind == "plaza":  # the well
        img.ellipse(8, 10, 6, 3.5, (160, 152, 144))
        img.ellipse(8, 9.5, 4, 1.8, (74, 140, 200))
        img.rect(3, 3, 4, 9, (140, 92, 56))
        img.rect(11, 3, 12, 9, (140, 92, 56))
        img.rect(2, 2, 13, 3, (176, 96, 70))
    elif kind == "market":
        img.rect(2, 8, 13, 13, (150, 98, 60))
        for x in range(1, 15):
            img.rect(x, 2, x, 6, (220, 76, 72) if (x // 2) % 2 else (250, 240, 220))
        img.set(5, 7, (222, 70, 70))
        img.set(9, 7, (114, 186, 76))
    elif kind == "workshop":  # a hammer over an anvil
        img.rect(3, 10, 12, 11, (96, 98, 110))
        img.rect(5, 12, 10, 13, (76, 78, 90))
        img.rect(2, 10, 3, 10, (130, 132, 146))
        img.line(5, 2, 10, 7, (150, 104, 60))
        img.rect(8, 1, 12, 3, (170, 172, 184))
    elif kind == "field":
        for x in (4, 8, 12):
            img.line(x, 13, x, 5, (196, 160, 70))
            img.rect(x - 1, 3, x + 1, 6, (236, 196, 92))
            img.set(x, 2, (250, 224, 140))
        img.rect(1, 13, 14, 14, (150, 104, 66))
    elif kind == "woods":
        img.ellipse(8, 6.5, 5.5, 5, (68, 136, 66))
        img.ellipse(6.5, 5, 2.5, 2.2, (118, 184, 88))
        img.rect(7, 11, 8, 14, (122, 84, 56))
    elif kind == "home":
        img.rect(3, 8, 12, 14, (246, 234, 206))
        img.rect(7, 10, 9, 14, (150, 98, 60))
        img.rect(4, 9, 5, 10, (126, 160, 178))
        for y in range(2, 8):
            half = 1 + (y - 2) * 1.2
            for x in range(16):
                if abs(x + 0.5 - 8) <= half + 0.5:
                    img.set(x, y, (200, 92, 72) if y > 2 else (226, 120, 96))
        img.rect(11, 2, 12, 5, (150, 140, 132))
    elif kind == "you":  # a golden star
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 6.5 if i % 2 == 0 else 2.8
            pts.append((8 + math.cos(a) * r, 8.5 + math.sin(a) * r))
        for y in range(16):
            for x in range(16):
                if point_in(pts, x + 0.5, y + 0.5):
                    img.set(x, y, (250, 210, 80) if x < 8 else (230, 176, 56))
        img.set(7, 5, (255, 246, 200))
    img.outline()
    return img


def point_in(pts, x, y):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def map_icons_sheet():
    img = Img(112, 16)
    for i, k in enumerate(MAP_ICONS):
        img.blit(map_icon_cell(k), i * 16, 0)
    return img


# ----------------------------------------------------------------------------------------------------- output


def tinted(layer, col):
    out = Img(layer.w, layer.h)
    for i, c in enumerate(layer.px):
        if c is not None:
            out.px[i] = tuple(c[j] * col[j] // 255 for j in range(3)) + (c[3],)
    return out


SAMPLE_SKIN = (247, 205, 168)
SAMPLE_HAIR = (74, 50, 42)
SAMPLE_TUNIC = (140, 199, 89)  # art.gd ROLE_TINT farmer


def villager_layers(chars):
    """The map-scale villager (playback, god view): the south idle cell, hair and skin coloured; the tunic tints."""
    base = Img(32, 32)
    for name, col in (("char_skin", SAMPLE_SKIN), ("char_base", None), ("char_hair_0", SAMPLE_HAIR)):
        layer = cell(chars[name], 0, 0, 32, 32)
        base.blit(tinted(layer, col) if col else layer, 0, 0)
    return base, cell(chars["char_tunic"], 0, 0, 32, 32)


def build():
    """{name: Img}: every picture the client loads."""
    out = {}
    chars = char_sheets()
    out.update(chars)
    for n in ("base", "skin", "tunic", "hair_0", "hair_1", "hair_2"):
        out["person_" + n] = cell(chars["char_" + n], 0, 0, 32, 32)
    out["villager_base"], out["villager_tint"] = villager_layers(chars)
    out.update(portrait_sheets())
    out["emote"] = emote_sheet()
    out["things"] = things_sheet()
    out["goods"] = goods_sheet()
    out["map_icons"] = map_icons_sheet()
    out["cottage_base"], out["cottage_roof"], out["cottage_glow"] = cottage()
    out["house_base"], out["house_roof"] = out["cottage_base"], out["cottage_roof"]  # the names older clients load
    out["stall"] = stall()
    out["well"] = well()
    out["workshop"] = workshop()
    out["fence"] = fence()
    out["tree_trunk"], out["tree_crown"] = tree_parts()
    tree = Img(48, 64)
    tree.blit(out["tree_trunk"], 0, 0)
    tree.blit(out["tree_crown"], 0, 0)
    out["tree"] = tree
    out["lantern"] = lantern()
    out["grass"] = grass_tile("grass", flowers=[((248, 248, 236), 1), ((246, 150, 190), 1)])
    out["soft_grass_0"] = soft_grass("g0")
    out["soft_grass_1"] = soft_grass("g1", tufts=1)
    out["soft_grass_2"] = soft_grass("g2", tufts=3)
    out["soft_grass_3"] = soft_grass("g3", tufts=2, flowers=[((248, 248, 236), 2), ((250, 214, 80), 1)])
    out["soft_grass_4"] = soft_grass("g4", tufts=2, flowers=[((150, 170, 246), 2), ((246, 170, 206), 1)])
    out["dirt"] = dirt_tile("dirt", (194, 154, 104), (174, 134, 88), (210, 174, 124), 6)
    out["soft_dirt"] = dirt_tile("sdirt", (204, 170, 122), (194, 158, 110), (214, 182, 136), 3, 110)
    out["cobble"] = cobble_tile("cobble", (170, 164, 158), (110, 102, 98), (206, 200, 192), (138, 130, 124), 14)
    out["soft_cobble"] = cobble_tile("scobble", (184, 180, 176), (150, 144, 140), (202, 198, 194), (166, 160, 156), 6)
    out["woodsfloor"] = woods_tile("woods", (72, 126, 64), (58, 106, 54), (92, 148, 74), 10)
    out["soft_woods"] = woods_tile("swoods", (86, 148, 76), (76, 136, 68), (98, 160, 84), 4, 110)
    out["crops"] = crops_tile()
    out["parchment"] = parchment()
    out["map_pin"] = map_pin()
    for k in ("food", "coin", "sun", "moon"):
        out["icon_" + k] = icon(k)
    out["marker"] = marker()
    return out


def contact(pics, path):
    """A 4x contact sheet: the layered pictures composed with sample colours, then everything else."""
    show = []
    chars = Img(256, 160)
    for n, col in (("char_skin", SAMPLE_SKIN), ("char_tunic", SAMPLE_TUNIC), ("char_base", None), ("char_hair_0", SAMPLE_HAIR)):
        chars.blit(tinted(pics[n], col) if col else pics[n], 0, 0)
    show.append(chars)
    for style, (hc, tc, sc) in enumerate((((150, 84, 48), (186, 140, 230), (232, 184, 146)),
                                          ((226, 186, 96), (115, 140, 230), (198, 146, 108)))):
        c2 = Img(256, 160)
        for n, col in (("char_skin", sc), ("char_tunic", tc), ("char_base", None), ("char_hair_%d" % (style + 1), hc)):
            c2.blit(tinted(pics[n], col) if col else pics[n], 0, 0)
        show.append(c2)
    for style, (hc, tc, sc) in enumerate(((SAMPLE_HAIR, SAMPLE_TUNIC, SAMPLE_SKIN), ((150, 84, 48), (242, 158, 77), (198, 146, 108)),
                                          ((226, 186, 96), (115, 217, 204), (150, 104, 76)))):
        p = Img(320, 64)
        for n, col in (("portrait_skin", sc), ("portrait_tunic", tc), ("portrait_base", None), ("portrait_hair_%d" % style, hc)):
            p.blit(tinted(pics[n], col) if col else pics[n], 0, 0)
        show.append(p)
    house = Img(64, 64)
    house.blit(pics["cottage_base"], 0, 0)
    house.blit(tinted(pics["cottage_roof"], (210, 120, 110)), 0, 0)
    show.append(house)
    night = Img(64, 64)
    night.blit(tinted(house, (120, 120, 170)), 0, 0)
    night.blit(pics["cottage_glow"], 0, 0)
    show.append(night)
    vill = Img(32, 32)
    vill.blit(tinted(pics["villager_tint"], (115, 140, 230)), 0, 0)
    vill.blit(pics["villager_base"], 0, 0)
    show.append(vill)
    for n in ("tree", "workshop", "stall", "well", "fence", "lantern", "emote", "things", "goods", "map_icons", "map_pin",
              "parchment", "icon_food", "icon_coin", "icon_sun", "icon_moon", "marker"):
        show.append(pics[n])
    ground = Img(32 * 8, 64)
    for i, n in enumerate(("grass", "soft_grass_0", "soft_grass_1", "soft_grass_2", "soft_grass_3", "soft_grass_4",
                           "dirt", "soft_dirt")):
        ground.blit(pics[n], i * 32, 0)
    for i, n in enumerate(("cobble", "soft_cobble", "woodsfloor", "soft_woods", "crops")):
        ground.blit(pics[n], i * 32, 32)
    show.append(ground)
    k, pad, width = 4, 8, 1320
    rows, row, x, h = [], [], 0, 0
    for im in show:  # shelves, left to right
        if row and x + im.w * k + pad > width:
            rows.append((row, h))
            row, x, h = [], 0, 0
        row.append(im)
        x += im.w * k + pad
        h = max(h, im.h * k)
    rows.append((row, h))
    sheet = Img(width, sum(h + pad for _, h in rows) + pad, (92, 104, 96, 255))
    y = pad
    for row, h in rows:
        x = pad
        for im in row:
            sheet.blit(im.scaled(k), x, y)
            x += im.w * k + pad
        y += h + pad
    sheet.save(path)


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    pics = build()
    for name in sorted(pics):
        pics[name].save(os.path.join(OUT, name + ".png"))
    print(f"wrote {len(pics)} images to {OUT}")
    if "--contact" in argv:
        path = argv[argv.index("--contact") + 1]
        contact(pics, path)
        print("contact sheet:", path)


if __name__ == "__main__":
    main(sys.argv[1:])
