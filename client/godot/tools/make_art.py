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
leaves out its outline where every hair style covers the head, so an older client drawing base last still reads.

Pass 2 (Lane 6): the cottage and the workshop are 96 px, the stall 64, the well 48 and the trees 64x80, each with
its foot (the row a body in front of it stands past) where art.gd's *_FOOT says; edge_dirt, curb_cobble and
path_tile dress the ground's edges and paths, props.png the yards, and things_hd.png draws things at 32 px on the
map (things.png stays 16 px: the pockets strip cuts it)."""
import math
import os
import random
import struct
import sys
import zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "art")

# ---------------------------------------------------------------------------------------------- the image kit

INK = (59, 36, 24)          # the outline: a warm espresso brown (#3b2418), never pure black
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


# Client Track 1 (tactile pixel art): the close-up's ground, hand-pixeled. Every tone of the meadow keeps green well
# ahead of red and blue (g > r + 50, g > b + 80), so check_frame.py's grass count reads it as grass at any hour.
MEADOW_BASE = (106, 176, 74)
MEADOW_WARM = (128, 184, 68)    # sun-warmed moss
MEADOW_COOL = (88, 162, 80)     # a damp hollow
MD1, MD2, MD3 = (96, 164, 68), (86, 152, 62), (74, 138, 56)       # blades' shade, roots, the shadow under a tuft
ML1, ML2, ML3 = (116, 184, 80), (128, 196, 88), (142, 206, 98)    # blades' light, their tips, a sunlit tip
SPECKS = ((248, 246, 232), (250, 214, 96), (240, 152, 192), (184, 164, 240))  # tiny wildflowers: daisy, buttercup, clover, violet


def clamp8(c):
    return tuple(max(0, min(255, int(round(v)))) for v in c)


def shade(c, d):
    """`c` lighter (d > 0) or darker by `d` levels on every channel."""
    return clamp8(v + d for v in c)


def lattice_noise(seed, shared=None, period=32, step=8):
    """Smooth value noise over a `period` px tile that wraps, from a lattice `step` px apart: a value in -1..1 for
    each pixel, as rows. With `shared`, the lattice points on the tile's edge row and column come from `shared`
    instead of `seed`, so any two tiles made with the same `shared` meet along any edge without a seam, in any order
    (the close-up lays its grass variants by a hash: art.gd grass_kind)."""
    n = period // step
    own = random.Random("noise~" + seed)
    edge = random.Random("noise~" + (shared if shared is not None else seed))
    lat = [[0.0] * n for _ in range(n)]
    for j in range(n):
        for i in range(n):
            ve, vo = edge.uniform(-1.0, 1.0), own.uniform(-1.0, 1.0)  # both drawn every time: the streams stay aligned
            lat[j][i] = ve if shared is not None and (i == 0 or j == 0) else vo

    def s(t):
        return t * t * (3.0 - 2.0 * t)
    rows = []
    for y in range(period):
        fy = (y + 0.5) / step
        j0 = int(math.floor(fy))
        ty = s(fy - j0)
        j0, j1 = j0 % n, (j0 + 1) % n
        row = []
        for x in range(period):
            fx = (x + 0.5) / step
            i0 = int(math.floor(fx))
            tx = s(fx - i0)
            i0, i1 = i0 % n, (i0 + 1) % n
            a = lat[j0][i0] + (lat[j0][i1] - lat[j0][i0]) * tx
            b = lat[j1][i0] + (lat[j1][i1] - lat[j1][i0]) * tx
            row.append(a + (b - a) * ty)
        rows.append(row)
    return rows


def meadow_turf(seed, shared="meadow"):
    """The meadow under everything that grows on it: a tone that wanders between sun-warmed moss and damp cool
    hollows over a few tiles' worth of blotches (two octaves of lattice_noise, their edges shared by every
    variant), and a fine grain of lighter and darker blades."""
    rng = random.Random("turf~" + seed)
    big = lattice_noise(seed + "~8", shared + "~8", 32, 8)
    small = lattice_noise(seed + "~4", shared + "~4", 32, 4)
    img = Img(32, 32)
    for y in range(32):
        for x in range(32):
            m = (big[y][x] * 0.8 + small[y][x] * 0.35) * 1.25
            c = mix(MEADOW_BASE, MEADOW_WARM, min(1.0, m)) if m > 0 else mix(MEADOW_BASE, MEADOW_COOL, min(1.0, -m))
            n = rng.random()
            if n < 0.11:
                c = mix(c, MD1, 0.85)
            elif n < 0.21:
                c = mix(c, ML1, 0.75)
            elif n < 0.235:
                c = mix(c, MD2, 0.7)
            img.set(x, y, c)
    return img


# A tuft: (dx, dy, tone) from its root; three blades fanning out over the little shadow they cast.
TUFT_BIG = ((-1, 0, MD3), (0, 0, MD2), (1, 0, MD3), (2, 0, MD3),
            (-1, -1, MD1), (-2, -2, ML1), (-2, -3, ML2), (-3, -4, ML3),
            (0, -1, MEADOW_BASE), (0, -2, ML1), (0, -3, ML2), (1, -4, ML3), (1, -5, ML2),
            (1, -1, MD1), (2, -2, ML1), (3, -3, ML2), (3, -4, ML3))
TUFT_SMALL = ((0, 0, MD2), (1, 0, MD3), (0, -1, MD1), (-1, -2, ML1), (-1, -3, ML3), (1, -1, MD1), (1, -2, ML2), (2, -3, ML3))
CLOVER = ((0, 0, (90, 164, 76)), (1, 0, (108, 184, 86)), (0, 1, (108, 184, 86)), (2, 1, (90, 164, 76)), (1, 2, (90, 164, 76)),
          (0, 2, (108, 184, 86)), (1, 1, MD3), (2, 2, (120, 194, 94)))


def stamp(img, x, y, cells, wrap=False):
    for dx, dy, c in cells:
        if wrap:
            img.set((x + dx) % img.w, (y + dy) % img.h, c)
        else:
            img.set(x + dx, y + dy, c)


def blade(img, rng, x, y, tall=None):
    """One blade of grass from its root at (x, y): a dark root, a lit middle and a tip that leans."""
    tall = tall or rng.choice((2, 3, 3, 4))
    lean = rng.choice((-1, 0, 0, 1))
    tip = ML3 if rng.random() < 0.3 else ML2
    img.set(x, y, MD2)
    for i in range(1, tall + 1):
        img.set(x + (lean if i == tall and tall > 1 else 0), y - i, tip if i == tall else (ML1 if i == tall - 1 else MD1))


def wild_speck(img, x, y, col):
    """A wildflower too small to pick: one bloom pixel, a lighter petal over it and its stem's shade under it."""
    img.set(x, y + 1, MD2)
    img.set(x, y, col)
    img.set(x, y - 1, mix(col, (255, 255, 255), 0.35))
    if col != SPECKS[1]:
        img.set(x + 1, y, mix(col, MEADOW_BASE, 0.45))


def soft_grass(seed, tufts=0, flowers=(), blades=16, specks=1, clover=0):
    """The close-up's meadow (64 px a tile on screen at most, so 32 px of art): meadow_turf, blades and tufts that
    stand up off it, a clover or two and wildflower specks. Values stay close together, so people and words read
    over it; nothing crosses the tile's edge, so the variants lie side by side in any order."""
    rng = random.Random("soft~" + seed)
    img = meadow_turf(seed)
    for _ in range(blades):
        blade(img, rng, rng.randrange(1, 31), rng.randrange(5, 32))
    for _ in range(clover):
        stamp(img, rng.randrange(1, 28), rng.randrange(1, 28), CLOVER)
    for i in range(tufts):
        x, y = rng.randrange(4, 28), rng.randrange(6, 31)
        stamp(img, x, y, TUFT_BIG if i % 2 == 0 else TUFT_SMALL)
    for _ in range(specks):
        wild_speck(img, rng.randrange(2, 30), rng.randrange(2, 30), SPECKS[rng.randrange(len(SPECKS))])
    for col, n in flowers:  # a bloom of four petals round its eye, on a little stem
        for _ in range(n):
            x, y = rng.randrange(3, 29), rng.randrange(3, 28)
            img.set(x, y + 2, MD2)
            img.set(x, y + 1, MD1)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                img.set(x + dx, y + dy, col)
            img.set(x - 1, y - 1, mix(col, MEADOW_BASE, 0.55))
            img.set(x, y - 1, mix(col, (255, 255, 255), 0.4))
            img.set(x, y, (250, 214, 96) if col != (250, 214, 96) else (236, 150, 64))
    return img


def pebble(img, rng, x, y, ground_shade, warm=None):
    """A pebble on bare ground: a body two or three pixels across, lit on its top left, its own shadow below right."""
    warm = rng.random() < 0.5 if warm is None else warm
    body = (160, 146, 128) if warm else (150, 146, 140)
    body = shade(body, rng.randrange(-10, 11))
    w = rng.choice((2, 2, 3))
    for dx in range(w):
        img.set(x + dx, y, body)
    img.set(x, y, shade(body, 34))
    if w == 3:
        img.set(x + 1, y - 1, shade(body, 22))
        img.set(x + 2, y, shade(body, -18))
    else:
        img.set(x + 1, y, shade(body, -16))
    for dx in range(1, w + 1):
        c = img.get(x + dx, y + 1)
        if c is not None:
            img.set(x + dx, y + 1, mix(c[:3], ground_shade, 0.4))


def earth_tile(seed, base, dark, light, deep, pebbles=6, straw=3, cracks=1, grain=0.16, wander=10):
    """Packed earth for a yard or a lane: its tone wanders a little (lattice_noise), a fine grain of crumbs, small
    pebbles each with its own shadow, a few wisps of dry straw and a hairline crack. The tile repeats with itself,
    so the noise wraps on its own lattice and every mark wraps too."""
    rng = random.Random("earth~" + seed)
    big = lattice_noise(seed, None, 32, 8)
    small = lattice_noise(seed + "~4", None, 32, 4)
    img = Img(32, 32)
    for y in range(32):
        for x in range(32):
            c = shade(base, (big[y][x] * 0.6 + small[y][x] * 0.5) * wander)
            n = rng.random()
            if n < grain * 0.55:
                c = mix(c, dark, 0.8)
            elif n < grain:
                c = mix(c, light, 0.75)
            img.set(x, y, c)
    for _ in range(cracks):  # a hairline crack, wandering
        x, y = rng.randrange(32), rng.randrange(32)
        for _ in range(rng.randrange(3, 6)):
            img.set(x % 32, y % 32, mix(img.get(x % 32, y % 32)[:3], deep, 0.6))
            x += 1
            y += rng.choice((-1, 0, 0, 1))
    for _ in range(straw):  # a wisp of dry straw
        x, y = rng.randrange(32), rng.randrange(32)
        d = rng.choice((-1, 1))
        img.set(x % 32, y % 32, (214, 188, 118))
        img.set((x + 1) % 32, (y + d) % 32, (196, 168, 100))
        img.set((x + 2) % 32, (y + d) % 32, (226, 204, 138))
    for _ in range(pebbles):
        x, y = rng.randrange(1, 29), rng.randrange(1, 30)
        pebble(img, rng, x, y, deep)
    return img


def dirt_tile(seed, base, dark, light, pebbles, n=150):
    """The yards' and lanes' bare ground (earth_tile), `n` the grain: the far view's busier, the close-up's calm."""
    deep = mix(base, (70, 46, 30), 0.55)
    far = n >= 150
    return earth_tile(seed, base, dark, light, deep, pebbles=pebbles, straw=2 if far else 1,
                      cracks=1 if far else 0, grain=n / 1024.0 * 1.15, wander=7 if far else 4)


def cobble_tile(seed, stone, joint, lit, shade_c, var=10, moss=2):
    """Hand-laid plaza flagstones: four courses of uneven stones that wrap along x, each its own warm or cool tone,
    rounded at its corners, lit on its top and left, shaded on its bottom and right, a pit or two in its face;
    the mortar between is a little uneven itself, a fleck of moss in a joint here and there."""
    rng = random.Random("cobble~" + seed)
    img = Img(32, 32)
    hues = ((8, 4, -6), (-4, -2, 4), (10, 6, -10), (0, 0, 0), (4, 0, -2))  # sandstone, slate, ochre, plain, rose
    joints = set()
    for y in range(32):
        for x in range(32):
            img.set(x, y, shade(joint, rng.randrange(-6, 7)))
            joints.add((x, y))
    y = 0
    for rh in (8, 8, 8, 8):
        x0 = rng.randrange(0, 6)
        x = x0
        while x < x0 + 32:
            w = rng.choice((6, 7, 8, 9, 10))
            if x0 + 32 - (x + w) < 5:
                w = x0 + 32 - x
            tone = rng.randrange(-var, var + 1)
            hue = hues[rng.randrange(len(hues))]
            base = clamp8(stone[i] + tone + hue[i] * (var / 10.0) for i in range(3))
            x1, y1 = x + w - 2, y + rh - 2
            for yy in range(y, y1 + 1):
                for xx in range(x, x1 + 1):
                    if (xx in (x, x1)) and (yy in (y, y1)):
                        continue  # the stone's rounded corners
                    k = (yy - y) / max(1, y1 - y)  # a soft fall of light down the stone's face
                    c = shade(base, int(round((0.5 - k) * var * 0.6)))
                    if yy == y or xx == x:
                        c = clamp8(a + b - s for a, b, s in zip(base, lit, stone))
                    elif yy == y1 or xx == x1:
                        c = clamp8(a + b - s for a, b, s in zip(base, shade_c, stone))
                    img.set(xx % 32, yy, c)
                    joints.discard((xx % 32, yy))
            for _ in range(rng.randrange(0, 3)):  # a pit in the stone's face, lit on its lower edge
                px, py = rng.randrange(x + 1, max(x + 2, x1)), rng.randrange(y + 1, max(y + 2, y1))
                img.set(px % 32, py, shade(base, -int(var * 1.4) - 6))
                img.set(px % 32, py + 1, shade(base, int(var * 0.8) + 4))
            x += w
        y += rh
    spots = sorted(joints)
    for _ in range(moss):  # moss in a joint
        x, y = spots[rng.randrange(len(spots))]
        img.set(x, y, (104, 142, 72))
        if ((x + 1) % 32, y) in joints:
            img.set((x + 1) % 32, y, (88, 124, 62))
    return img


CROP_LEAF, CROP_LEAF_D, CROP_LEAF_L, CROP_TIP = (104, 184, 72), (70, 136, 52), (136, 204, 88), (166, 220, 110)
CROP_STEM = (92, 160, 62)
WHEAT, WHEAT_D, WHEAT_L = (232, 194, 92), (204, 158, 62), (252, 228, 146)


def crop_plant(img, x, y, kind, rng):
    """One plant standing on a ridge with its foot at (x, y), wrapping round the tile: a leafy sprout, a stalk of
    wheat gold at its ear, or a flowering stalk."""
    def put_(dx, dy, c):
        img.set((x + dx) % 32, (y + dy) % 32, c)
    put_(0, 1, (112, 76, 48))  # the soil heaped at its foot
    put_(-1, 1, (128, 88, 56))
    if kind == "sprout":  # a lush leafy rosette
        for dx, dy, c in ((0, 0, CROP_LEAF_D), (-1, 0, CROP_LEAF_D), (1, 0, CROP_LEAF_D), (0, -1, CROP_STEM),
                          (-1, -1, CROP_LEAF), (1, -1, CROP_LEAF), (-2, -1, CROP_LEAF_D), (2, -1, CROP_LEAF_D),
                          (-2, -2, CROP_LEAF), (2, -2, CROP_LEAF), (-3, -2, CROP_LEAF_L), (3, -3, CROP_LEAF_L),
                          (0, -2, CROP_LEAF_D), (-1, -3, CROP_LEAF), (1, -3, CROP_LEAF), (-1, -4, CROP_LEAF_L),
                          (1, -4, CROP_TIP), (0, -3, CROP_LEAF_L)):
            put_(dx, dy, c)
    elif kind == "wheat":  # two stalks, a blade of leaf off one, gold at the ears
        for sx, top in ((0, -5), (2, -4)):
            for dy in range(top + 2, 1):
                put_(sx, dy, CROP_STEM if dy > top + 3 else (150, 182, 74))
            put_(sx, top + 1, WHEAT_D)
            put_(sx, top, WHEAT)
            put_(sx, top - 1, WHEAT_L)
            put_(sx - 1, top + 1, WHEAT)
            put_(sx + 1, top, WHEAT_D)
        put_(-1, -1, CROP_LEAF)
        put_(-2, -2, CROP_LEAF_L)
        put_(1, 0, CROP_LEAF_D)
    else:  # a flowering stalk: leaves up a stem, a pale flower with a golden eye
        for dy in range(-3, 1):
            put_(0, dy, CROP_STEM)
        for dx, dy, c in ((-1, -1, CROP_LEAF), (1, -2, CROP_LEAF), (-2, -2, CROP_LEAF_L), (2, -3, CROP_LEAF_L),
                          (-1, 0, CROP_LEAF_D), (1, 0, CROP_LEAF_D)):
            put_(dx, dy, c)
        petal = (236, 230, 240) if rng.random() < 0.6 else (206, 190, 236)
        for dx, dy in ((-1, -4), (1, -4), (0, -5)):
            put_(dx, dy, petal)
        put_(0, -4, (240, 204, 96))


def crops_tile():
    """The field (art.gd _fill, crop_tint ripens it): rows of tilled soil eight pixels apart, a dark damp furrow, a
    lit ridge with crumbs and clods, and on each ridge a mix of leafy sprouts, golden-eared wheat and flowering
    stalks. Its greenest leaf keeps green far ahead under every tint (test_art.gd: by more than 30)."""
    rng = random.Random("crops~2")
    img = Img(32, 32)
    soil = {0: (110, 72, 44), 1: (124, 84, 52), 2: (176, 128, 84), 3: (164, 116, 74), 4: (152, 106, 68),
            5: (150, 104, 66), 6: (146, 100, 64), 7: (136, 92, 58)}
    for y in range(32):
        for x in range(32):
            img.set(x, y, soil[y % 8])
    for _ in range(90):  # crumbs on the ridges, damp dark in the furrows
        x, y = rng.randrange(32), rng.randrange(32)
        r = y % 8
        c = img.get(x, y)[:3]
        if r in (0, 1):
            img.set(x, y, shade(c, rng.choice((-10, 8))))
        else:
            img.set(x, y, shade(c, rng.choice((-14, 14, 20))))
    for _ in range(10):  # a clod, lit on top
        x, y = rng.randrange(32), rng.choice((3, 4, 5, 11, 12, 13, 19, 20, 21, 27, 28, 29))
        img.set(x, y, (186, 140, 96))
        img.set((x + 1) % 32, y, (160, 112, 72))
        img.set(x, y + 1, (126, 86, 54))
    kinds = (("sprout", "wheat", "sprout", "sprout"), ("sprout", "sprout", "flower", "sprout"),
             ("wheat", "sprout", "sprout", "wheat"), ("sprout", "sprout", "wheat", "sprout"))
    for row in range(4):
        for i in range(4):
            x, y = i * 8 + 3 + (row % 2) * 4, row * 8 + 5
            crop_plant(img, x, y, kinds[row][i], rng)
    img.set(11, 30, (236, 140, 60))  # a carrot's shoulder or two, peeping out of the soil
    img.set(12, 30, (214, 116, 50))
    img.set(27, 14, (236, 140, 60))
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
    """Scalloped shingles in rows over x0..x1, y0..y1 (only where `half_at(y)` gives a row's extent), each
    shingle a shade apart from its neighbours so the roof reads as laid by hand."""
    rng = random.Random(seed)
    jit = [rng.randrange(-2, 3) * 4 for _ in range(97)]
    for y in range(y0, y1 + 1):
        lo, hi = half_at(y) if half_at else (x0, x1)
        r = (y - y0) % row_h
        row = (y - y0) // row_h
        off = row % 2 * 3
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
            if c != gap:
                j = jit[((x - lo + off) // 6 * 7 + row * 13) % 97]
                c = tuple(max(0, min(255, v + j)) for v in c)
            img.set(x, y, c)


def stones(img, x0, y0, x1, y1, seed, tones=((176, 168, 158), (150, 142, 134), (110, 102, 96)), row_h=4):
    """Rough-laid stones in courses over x0..x1, y0..y1: each lit along its top, shaded at its foot, mortar between."""
    rng = random.Random(seed)
    y, row = y0, 0
    while y <= y1:
        h = min(row_h, y1 - y + 1)
        x = x0 - (row % 2) * 3
        while x <= x1:
            w = rng.choice((5, 6, 7, 8))
            tone = rng.randrange(-10, 11)
            for yy in range(y, y + h - 1):
                for xx in range(max(x, x0), min(x + w - 1, x1 + 1)):
                    r = yy - y
                    c = tones[0] if r == 0 else (mix(tones[1], tones[2], 0.45) if r == h - 2 and h > 2 else tones[1])
                    if xx == x and r > 0:
                        c = mix(tones[0], tones[1], 0.5)
                    img.set(xx, yy, tuple(max(0, min(255, v + tone)) for v in c))
            if x0 <= x + w - 1 <= x1:
                for yy in range(y, y + h):
                    img.set(x + w - 1, yy, tones[2])
            x += w
        for xx in range(x0, x1 + 1):
            img.set(xx, y + h - 1, tones[2])
        y += h
        row += 1


def leaves(img, rng, x0, y0, x1, y1, n, tones=((52, 112, 60), (74, 142, 66), (104, 172, 82))):
    """Ivy or a hedge's edge: `n` little leaves in the box, each lit on its top left."""
    for _ in range(n):
        x, y = rng.randrange(x0, x1 + 1), rng.randrange(y0, y1 + 1)
        img.set(x, y, tones[1])
        img.set(x + 1, y, tones[0])
        img.set(x, y + 1, tones[0])
        img.set(x - 1, y - 1 if rng.random() < 0.5 else y, tones[2])


def flowers_row(img, rng, x0, x1, y, cols):
    """A row of blooms over a box or a bed: leaves under, a flower of three to five pixels in one of `cols`."""
    for x in range(x0, x1 + 1):
        img.set(x, y + 1, (74, 140, 60) if x % 2 else (94, 162, 70))
    x = x0 + 1
    while x < x1:
        c = cols[rng.randrange(len(cols))]
        img.set(x, y, c)
        img.set(x - 1, y, mix(c, (60, 30, 40), 0.25))
        img.set(x + 1, y, mix(c, (60, 30, 40), 0.25))
        img.set(x, y - 1, mix(c, (255, 255, 255), 0.35))
        img.set(x, y + 1, (250, 214, 96) if c != (250, 214, 96) else (236, 130, 60))
        x += rng.choice((3, 3, 4))


def grain(img, x0, y0, x1, y1, woods, seed, along="x", amount=9, knots=1):
    """Wood grain over every pixel of `woods` in the box x0..x1, y0..y1: streaks running `along` the timber, each a
    few levels lighter or darker and wavering a little, and a knot or two. Shapes and edges stay as drawn."""
    rng = random.Random("grain~" + seed)
    woods = {tuple(c) for c in woods}
    streak = [rng.choice((-1, -1, 0, 0, 0, 1)) for _ in range(97)]
    spots = []
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            c = img.get(x, y)
            if c is None or c[:3] not in woods:
                continue
            u, v = (x, y) if along == "x" else (y, x)  # u along the grain, v across it
            wav = int(round(math.sin(u * 0.31 + v * 1.3) * 0.9))
            d = streak[(v + wav) % 97] * amount
            if d:
                img.set(x, y, shade(c[:3], d))
            spots.append((x, y))
    for _ in range(knots if spots else 0):
        x, y = spots[rng.randrange(len(spots))]
        c = img.get(x, y)[:3]
        img.set(x, y, shade(c, -amount * 3))
        if (x, y - 1) in spots or (x - 1, y) in spots:
            img.set(x - 1 if along == "x" else x, y - 1 if along == "x" else y, shade(c, amount))


def plaster(img, x0, y0, x1, y1, tones, seed, amount=7):
    """Lime plaster's soft unevenness over the pixels of `tones` in the box: a slow wander of light, a few flecks."""
    tones = {tuple(c) for c in tones}
    m = lattice_noise("plaster~" + seed, None, 32, 8)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            c = img.get(x, y)
            if c is not None and c[:3] in tones:
                img.set(x, y, shade(c[:3], m[y % 32][x % 32] * amount - (y - y0) * 0.12))


def leaf_clumps(img, rng, box, n, lit, mid, dark, keep=None):
    """Leafy texture over foliage already drawn in `box`: little clumps, a lit leaf over a darker one, so a crown or
    a bush reads as leaves instead of a flat blob. `keep`: a test a pixel's colour must pass to be painted."""
    x0, y0, x1, y1 = box
    for _ in range(n):
        x, y = rng.randrange(x0, x1 + 1), rng.randrange(y0, y1 + 1)
        c = img.get(x, y)
        if c is None or c[3] < 255 or (keep and not keep(c[:3])) or img.get(x + 1, y + 1) is None:
            continue
        img.set(x, y, lit)
        img.set(x - 1, y + 1, mid)
        img.set(x + 1, y + 1, dark)


def cottage():
    """96 px: a cottage at the back of its yard (its threshold at row 93, art.gd COTTAGE_FOOT). The base has the
    stone chimney, plaster and timber walls, a mullioned window with shutters and a flower box, an arched oak door
    with iron hinges, a wall lamp, ivy, a stone foundation and steps; the roof (greyscale, tinted per family)
    has hand-laid shingles, a ridge and deep eaves; the glow is the windows' light at night."""
    S = 96
    base, roof, glow = Img(S, S), Img(S, S), Img(S, S)
    beam, beam_d, beam_l = (122, 80, 52), (86, 54, 34), (152, 106, 70)
    rng = random.Random("cottage96")
    # the chimney: stone, on the roof's back slope, a cap on top
    stones(base, 64, 5, 75, 44, "chim", row_h=4)
    base.rect(62, 2, 77, 2, (196, 188, 178))
    base.rect(62, 3, 77, 3, (160, 150, 142))
    base.rect(62, 4, 77, 4, (112, 104, 98))
    base.rect(66, 1, 73, 1, (70, 62, 60))  # its dark mouth
    # walls: plaster, a shade warmer on the right, flecked
    for y in range(46, 80):
        for x in range(12, 84):
            c = CREAM if x < 70 else (230, 216, 188)
            n = rng.random()
            if n < 0.05:
                c = (234, 220, 192)
            elif n < 0.08:
                c = (250, 242, 220)
            base.set(x, y, c)
    for y in range(46, 52):  # the shadow under the eaves
        for x in range(12, 84):
            base.set(x, y, mix(base.get(x, y)[:3], (138, 104, 80), 0.5 - (y - 46) * 0.08))
    # the timber frame: posts, a head beam, a sill, braces in the left panel
    for x0 in (12, 47, 82):
        base.rect(x0, 50, x0 + 1, 79, beam)
        base.rect(x0 + 1, 50, x0 + 1, 79, beam_d)
    base.rect(12, 50, 83, 51, beam)
    base.rect(12, 51, 83, 51, beam_d)
    base.rect(12, 76, 83, 79, beam)
    base.rect(12, 76, 83, 76, beam_l)
    base.rect(12, 79, 83, 79, beam_d)
    for x in range(14, 83, 6):
        base.set(x, 78, beam_d)  # grain
    for i in range(4):
        base.set(48 + i, 72 + i, beam)
        base.set(81 - i, 72 + i, beam)
    # the window, mullioned, with green shutters, cream curtains and a flower box
    base.rect(18, 54, 42, 72, beam_d)
    for y in range(55, 72):
        for x in range(19, 42):
            pane = (118, 156, 178)
            if (x - 19) + (y - 55) < 7:
                pane = (186, 214, 226)  # the sky in the glass
            elif (x - y) % 9 == 0:
                pane = (158, 190, 206)
            if y >= 70:
                pane = (94, 126, 150)
            base.set(x, y, pane)
            near = max(0.0, 1.0 - math.hypot((x - 30) / 12.0, (y - 66) / 9.0))
            glow.set(x, y, mix((255, 204, 116), (255, 240, 182), near) if (x + y) % 7 else (255, 236, 172))
    for i in range(5):  # curtains gathered at the top corners
        for j in range(5 - i):
            for x in (19 + j, 41 - j):
                base.set(x, 55 + i, (244, 232, 206) if j < 4 - i else (214, 196, 168))
                glow.set(x, 55 + i, None)
    base.rect(30, 55, 31, 71, beam)
    base.rect(19, 63, 41, 63, beam)
    for x in (30, 31):
        for y in range(55, 72):
            glow.set(x, y, None)
    for x in range(19, 42):
        glow.set(x, 63, None)
    for sx in (14, 43):  # shutters: painted slats
        for y in range(54, 73):
            for x in range(sx, sx + 4):
                c = (92, 140, 118) if (y - 54) % 3 else (70, 112, 94)
                if x == sx:
                    c = (120, 168, 142)
                base.set(x, y, c)
    base.rect(16, 73, 44, 76, (154, 100, 62))
    base.rect(16, 73, 44, 73, (186, 132, 84))
    base.rect(16, 76, 44, 76, beam_d)
    flowers_row(base, rng, 17, 43, 71, ((232, 84, 92), (250, 214, 96), (240, 140, 186), (236, 236, 244)))
    # the door: an arch of oak planks, iron hinges and a ring, a little window, a frame
    for y in range(54, 80):
        for x in range(53, 68):
            if y < 60 and ((x + 0.5 - 60.5) / 7.5) ** 2 + ((y + 0.5 - 60.5) / 6.5) ** 2 > 1:
                continue
            c = beam_d
            if 54 <= x <= 66 and (y >= 60 or ((x + 0.5 - 60.5) / 6.5) ** 2 + ((y + 0.5 - 60.5) / 5.5) ** 2 <= 1):
                c = (150, 98, 60) if (x - 54) % 3 else (116, 74, 46)
                if (x - 54) % 3 == 1:
                    c = (164, 110, 68)
            base.set(x, y, c)
    for hy in (61, 73):  # hinges
        base.rect(54, hy, 59, hy, (64, 60, 68))
        base.set(59, hy + 1, (64, 60, 68))
        base.set(54, hy - 1, (112, 108, 118))
    base.set(64, 68, (236, 196, 96))  # the ring
    base.set(65, 69, (236, 196, 96))
    base.set(64, 70, (184, 140, 64))
    base.set(63, 69, (184, 140, 64))
    base.rect(59, 57, 62, 59, (64, 60, 68))
    base.rect(60, 58, 61, 58, (168, 196, 208))
    glow.rect(60, 58, 61, 58, (255, 226, 150))
    # a lamp on the wall by the door
    base.rect(70, 57, 72, 57, (64, 60, 68))
    base.rect(71, 58, 74, 62, (64, 60, 68))
    base.rect(72, 59, 73, 61, (255, 214, 120))
    glow.rect(72, 59, 73, 61, (255, 236, 170))
    base.set(72, 63, (64, 60, 68))
    # a small window right of the door
    base.rect(73, 65, 80, 72, beam_d)
    for y in range(66, 72):
        for x in range(74, 80):
            base.set(x, y, (186, 214, 226) if x + y < 142 else (118, 156, 178))
            glow.set(x, y, (255, 210, 124))
    base.rect(76, 66, 76, 71, beam)
    glow.rect(76, 66, 76, 71, None)
    # the day's warm hint inside the glass: a lamp left lit low in the room, a sheen across the panes
    for y in range(64, 70):
        for x in range(19, 42):
            c = base.get(x, y)
            if c and c[:3] in ((118, 156, 178), (158, 190, 206)):
                base.set(x, y, mix(c[:3], (246, 206, 140), 0.14 + 0.03 * (y - 64)))
    for i in range(3):
        base.set(33 + i, 56 + i, (214, 232, 240))
    # trailing leaves over the flower box's front
    for x in range(17, 44, 3):
        for d in range(1 + (x * 7) % 3):
            base.set(x + (d % 2), 74 + d, (78, 146, 62) if d % 2 else (98, 166, 72))
    # ivy up the left corner
    leaves(base, rng, 12, 54, 17, 79, 34)
    leaves(base, rng, 12, 48, 14, 56, 6)
    # the foundation, the threshold and two steps
    stones(base, 10, 80, 85, 89, "found", row_h=5)
    for y in range(80, 86):
        for x in range(52, 69):
            base.set(x, y, (206, 196, 182) if y == 80 else ((188, 178, 164) if y < 85 else (150, 140, 128)))
    for y in range(86, 93):
        for x in range(49, 72):
            top = y in (86, 90)
            base.set(x, y, (214, 204, 190) if top else ((186, 176, 162) if y not in (89, 92) else (140, 130, 120)))
    for x in range(10, 86, 9):
        base.set(x, 89, (118, 140, 84))  # a tuft at the foundation's foot
        base.set(x + 1, 88, (138, 168, 96))
    for x in range(11, 85, 5):  # moss on the foundation's top course
        if base.get(x, 80) and not 50 <= x <= 70:
            base.set(x, 80, (112, 146, 80))
            base.set(x + 1, 80, (96, 130, 70))
    grain(base, 12, 50, 83, 51, (beam, beam_d), "cottage beam", "x", 10, 2)
    grain(base, 12, 76, 83, 79, (beam, beam_l, beam_d), "cottage sill", "x", 9, 2)
    for x0 in (12, 47, 82):
        grain(base, x0, 52, x0 + 1, 75, (beam, beam_d), "cottage post %d" % x0, "y", 8, 1)
    grain(base, 53, 54, 67, 79, ((150, 98, 60), (116, 74, 46), (164, 110, 68)), "cottage door", "y", 8, 2)
    grain(base, 16, 73, 44, 76, ((154, 100, 62), (186, 132, 84)), "cottage box", "x", 8, 1)
    plaster(base, 12, 52, 83, 79, (CREAM, (230, 216, 188), (234, 220, 192), (250, 242, 220)), "cottage")
    base.outline()
    # the roof: a ridge, shingles in courses, deep eaves, its right end in shade
    def extent(y):
        half = 22 + (min(y, 47) - 12) * 0.72
        return int(48 - half), int(47 + half)
    shingles(roof, 0, 13, 95, 44, 5, (grey(255), grey(226), grey(194)), grey(118), "roof96", extent)
    for y in (11, 12):
        lo, hi = extent(12)
        for x in range(lo, hi + 1):
            roof.set(x, y, grey(248 if y == 11 else 214))
    for y in range(45, 48):  # the eaves' board
        lo, hi = extent(y)
        for x in range(lo, hi + 1):
            roof.set(x, y, grey((186, 160, 132)[y - 45]))
    for y in range(11, 48):
        lo, hi = extent(y)
        for x in range(hi - 4, hi + 1):
            c = roof.get(x, y)
            if c:
                roof.set(x, y, grey(max(0, c[0] - 44)))
    wrng = random.Random("roof96~weather")
    for y in range(13, 45):
        for x in range(96):
            c = roof.get(x, y)
            if c is not None and c[0] > 130:
                d = int(round((28 - y) * 0.35))
                if wrng.random() < 0.035:
                    d -= 14  # a weathered shingle's darker fleck
                roof.set(x, y, grey(max(0, min(255, c[0] + d))))
    for y in range(11, 36):  # the chimney stands over the back slope
        for x in range(64, 76):
            roof.set(x, y, None)
    roof.outline(grey(84))
    for y in range(1, 36):
        for x in (63, 76):
            if base.get(x, y) is None and roof.get(x, y) is None:
                base.set(x, y, INK)
    for x in range(62, 78):
        if base.get(x, 1) is None:
            base.set(x, 1, INK)
    # glow: warm spill round the windows and the door, soft
    for y in range(44, 96):
        for x in range(4, 92):
            if glow.get(x, y):
                continue
            d = min(math.hypot((x - 30) / 1.3, y - 63), math.hypot(x - 61, y - 66) * 1.4, math.hypot(x - 76, y - 66) * 1.6)
            a = int(max(0, 1 - d / 17) ** 2 * 120)
            if a > 6:
                glow.set(x, y, (255, 196, 110, a))
    return base, roof, glow


def stall():
    """64 px: a market stall (its foot at row 61, art.gd STALL_FOOT): a striped awning, produce in baskets on
    the counter, a cloth along its front, a little sign."""
    img = Img(64, 64)
    wood, wood_d, wood_l = (146, 96, 58), (102, 66, 42), (180, 128, 82)
    rng = random.Random("stall64")
    for x0 in (7, 54):  # posts
        img.rect(x0, 16, x0 + 2, 60, wood)
        img.rect(x0, 16, x0, 60, wood_l)
        img.rect(x0 + 2, 16, x0 + 2, 60, wood_d)
    # the counter and its front
    img.rect(3, 38, 60, 40, wood_l)
    img.rect(3, 40, 60, 40, wood)
    for y in range(41, 58):
        for x in range(4, 60):
            c = wood if (x - 4) % 6 else wood_d
            if (x - 4) % 6 == 1:
                c = mix(wood, wood_l, 0.5)
            img.set(x, y, c)
    for y in range(41, 49):  # a cloth over its front, scalloped
        for x in range(4, 60):
            if y == 48 and (x - 4) % 8 in (0, 7):
                continue
            c = (244, 232, 206) if y < 47 else (226, 208, 176)
            if y == 42:
                c = (214, 80, 74)
            img.set(x, y, c)
    img.rect(4, 58, 59, 60, wood_d)
    for x in range(4, 60):  # the cloth's embroidered band
        if x % 3 == 0:
            img.set(x, 45, (214, 80, 74))
        elif x % 3 == 1:
            img.set(x, 45, (96, 140, 196))
    # baskets with apples, cabbages, bread and pumpkins
    goods = (((222, 64, 66), (170, 40, 48)), ((126, 196, 84), (80, 146, 58)), ((228, 176, 104), (184, 128, 66)), ((240, 146, 56), (196, 104, 40)))
    for i, (fill, fill_d) in enumerate(goods):
        bx = 6 + i * 13
        for y in range(31, 38):
            for x in range(bx, bx + 12):
                img.set(x, y, (200, 154, 92) if (x + y) % 2 else (170, 126, 74))
        img.rect(bx, 31, bx + 11, 31, (220, 180, 116))
        img.rect(bx, 37, bx + 11, 37, (140, 100, 60))
        for j in range(4):
            cx_ = bx + 2 + j * 2.6
            cy_ = 29.0 - (j % 2)
            img.ellipse(cx_, cy_, 2.0, 2.0, fill)
            img.set(int(cx_) - 1, int(cy_) - 1, mix(fill, (255, 255, 255), 0.45))
            img.set(int(cx_) + 1, int(cy_) + 1, fill_d)
            if i == 0 and j % 2 == 0:  # an apple's stalk
                img.set(int(cx_), int(cy_) - 2, (110, 72, 46))
            elif i == 1:  # a cabbage's veins
                img.set(int(cx_), int(cy_), (92, 160, 66))
                img.set(int(cx_) - 1, int(cy_) + 1, (160, 216, 112))
            elif i == 2 and j % 2 == 1:  # a loaf's scored crust
                img.set(int(cx_), int(cy_) - 1, (172, 112, 56))
                img.set(int(cx_) - 1, int(cy_), (246, 214, 150))
            elif i == 3:  # a pumpkin's ribs and stalk
                img.set(int(cx_), int(cy_), (206, 112, 42))
                img.set(int(cx_), int(cy_) - 2, (96, 140, 60))
    # the awning: stripes, lit at the top, shaded underneath, a scalloped edge, a rail
    for y in range(5, 20):
        for x in range(1, 63):
            stripe = ((x - 1) // 6) % 2
            c = (222, 74, 70) if stripe == 0 else (250, 240, 220)
            k = (x - 1) % 6
            if 8 <= y < 16:  # each stripe's soft fold: lit in its middle, a crease at its edge
                c = shade(c, (-16, -4, 6, 6, 0, -8)[k])
            if y < 8:
                c = mix(c, (255, 255, 255), 0.2)
            if y >= 16:
                c = mix(c, (70, 30, 30), 0.18)
            img.set(x, y, c)
    for x in range(1, 63):
        k = (x - 1) % 6
        stripe = ((x - 1) // 6) % 2
        if k in (1, 2, 3, 4):
            img.set(x, 20, (222, 74, 70) if stripe == 0 else (250, 240, 220))
        if k in (2, 3):
            img.set(x, 21, (184, 56, 56) if stripe == 0 else (220, 206, 184))
    img.rect(0, 3, 63, 4, (132, 84, 52))
    img.rect(0, 3, 63, 3, (170, 116, 74))
    # a little sign hung from the awning's edge
    img.line(26, 21, 26, 24, (90, 60, 40))
    img.line(37, 21, 37, 24, (90, 60, 40))
    img.rect(24, 24, 39, 28, (236, 214, 168))
    img.rect(24, 28, 39, 28, (196, 168, 120))
    for x in (27, 29, 31, 33, 35):
        img.set(x, 26, (150, 70, 60))
    for x0 in (7, 54):
        grain(img, x0, 16, x0 + 2, 60, (wood, wood_l, wood_d), "stall post %d" % x0, "y", 9, 1)
    grain(img, 4, 49, 59, 57, (wood, wood_d, mix(wood, wood_l, 0.5)), "stall front", "y", 8, 3)
    grain(img, 3, 38, 60, 40, (wood, wood_l), "stall counter", "x", 8, 1)
    _ = rng
    img.outline()
    return img


def well():
    """48 px: the plaza's well (its foot at row 45, art.gd WELL_FOOT): a shingled roof on two posts, a crank, a
    rope and bucket, a ring of stones round dark water."""
    img = Img(48, 48)
    wood, wood_d, wood_l = (140, 92, 56), (96, 60, 38), (172, 120, 76)
    for x0 in (8, 37):
        img.rect(x0, 10, x0 + 2, 32, wood)
        img.rect(x0, 10, x0, 32, wood_l)
        img.rect(x0 + 2, 10, x0 + 2, 32, wood_d)
    img.rect(8, 15, 39, 16, wood_d)  # the crossbar, a roll of rope on it
    img.rect(20, 14, 27, 17, (206, 184, 136))
    for x in range(20, 28, 2):
        img.set(x, 15, (170, 148, 104))
    img.rect(40, 15, 43, 15, (64, 60, 68))  # the crank
    img.rect(43, 15, 43, 19, (64, 60, 68))
    img.line(24, 18, 24, 23, (206, 184, 136))  # the rope, the bucket
    img.rect(21, 23, 27, 28, (150, 98, 60))
    img.rect(21, 23, 27, 23, (186, 132, 82))
    img.rect(21, 25, 27, 25, (96, 98, 110))
    img.rect(21, 28, 27, 28, (96, 98, 110))
    def extent(y):
        half = 6 + (y - 1) * 1.9
        return int(24 - half), int(23 + half)
    shingles(img, 0, 2, 47, 11, 3, ((214, 128, 94), (180, 98, 72), (140, 72, 54)), (100, 50, 40), "well", extent)
    lo, hi = extent(2)
    img.rect(lo, 1, hi, 1, (226, 150, 112))
    lo, hi = extent(11)
    img.rect(lo, 12, hi, 12, (110, 60, 46))
    # the stone ring: dressed blocks in courses, each its own tone, lit along its top, mortar between, moss low down
    srng = random.Random("well48~stones")
    tones = {}
    for y in range(27, 46):
        for x in range(3, 45):
            if not in_ell(x, y, 24, 36, 20.5, 9.5):
                continue
            course = (y - 27) // 4
            r = (y - 27) % 4
            k = (x + course * 3) // 6
            if (course, k) not in tones:
                tones[(course, k)] = srng.choice(((184, 176, 164), (166, 158, 150), (176, 166, 150), (156, 152, 148)))
            stone = shade(tones[(course, k)], srng.choice((0, 0, 0, -6, 5)))
            if r == 1:
                stone = shade(stone, 18)  # lit along its top
            elif r == 3:
                stone = shade(stone, -16)
            if (x + course * 3) % 6 == 0 or r == 0:
                stone = (112, 104, 98)  # mortar
            elif y >= 41:
                stone = mix(stone, (90, 84, 80), 0.3)
            if y >= 40 and r == 1 and srng.random() < 0.3:
                stone = (108, 144, 76)  # moss on the low courses
            img.set(x, y, stone)
    for y in range(27, 37):  # the rim's capstones round the water
        for x in range(6, 43):
            if in_ell(x, y, 24, 31.5, 17.0, 5.6) and not in_ell(x, y, 24, 31.5, 14.6, 3.7):
                img.set(x, y, (206, 198, 186) if y < 31 else ((188, 180, 170) if y < 34 else (150, 142, 134)))
                if (x + y) % 7 == 0:
                    img.set(x, y, (120, 112, 106))
    for y in range(28, 35):  # the water: deep and dark under the far rim, lighter toward you
        for x in range(8, 41):
            if in_ell(x, y, 24, 31.5, 14.5, 3.6):
                t = (y - 28) / 6.0
                c = mix((36, 78, 132), (78, 140, 196), t)
                if (x * 3 + y) % 9 == 0:
                    c = mix(c, (150, 204, 240), 0.6)
                img.set(x, y, c)
    img.rect(17, 30, 20, 30, (226, 244, 255))
    img.rect(29, 32, 31, 32, (196, 226, 250))
    for x0 in (8, 37):
        grain(img, x0, 10, x0 + 2, 26, (wood, wood_l, wood_d), "well post %d" % x0, "y", 9, 1)
    img.set(21, 26, (222, 196, 140))  # the bucket's hoops catch the light
    img.set(21, 28, (150, 152, 166))
    for x in range(5, 44, 7):
        img.set(x, 45, (118, 140, 84))
    img.outline()
    return img


def workshop():
    """96 px: the workshop (its foot at row 88, art.gd WORKSHOP_FOOT): a stone chimney and forge, plank walls,
    a wide door on a hearth's light and an anvil, a sign, a window, terracotta shingles, crates and a barrel."""
    img = Img(96, 96)
    wood, wood_d, wood_l = (128, 84, 54), (90, 56, 36), (160, 110, 72)
    rng = random.Random("ws96")
    stones(img, 6, 6, 22, 86, "ws_chim", row_h=4)
    img.rect(4, 3, 24, 3, (196, 188, 178))
    img.rect(4, 4, 24, 5, (150, 140, 132))
    img.rect(8, 2, 20, 2, (70, 62, 60))
    for y in range(72, 83):  # the forge's mouth with its embers
        for x in range(9, 20):
            if y < 75 and ((x + 0.5 - 14.5) / 5.5) ** 2 + ((y + 0.5 - 75.5) / 3.5) ** 2 > 1:
                continue
            img.set(x, y, (60, 36, 30))
    for x, y in ((11, 80), (12, 79), (14, 80), (15, 79), (17, 80), (13, 81), (16, 81)):
        img.set(x, y, (255, 160, 64))
    img.set(14, 78, (255, 214, 110))
    # walls of planks between beams
    for y in range(40, 87):
        for x in range(22, 91):
            c = wood if (x - 22) % 5 else wood_d
            if (x - 22) % 5 == 1:
                c = mix(wood, wood_l, 0.5)
            if (x * 5 + y * 3) % 29 == 0:
                c = wood_l
            img.set(x, y, c)
    img.rect(22, 40, 90, 42, wood_d)
    img.rect(22, 84, 90, 86, wood_d)
    img.rect(22, 84, 90, 84, wood)
    # the wide door, open on a hearth's warm light and an anvil
    for y in range(50, 85):
        for x in range(38, 64):
            img.set(x, y, mix((96, 58, 40), (66, 42, 34), (y - 50) / 40) if y < 72 else (92, 62, 44))
    for y in range(52, 70):  # the hearth's glow inside
        for x in range(40, 62):
            d = math.hypot((x - 46) / 1.4, y - 66)
            if d < 9:
                img.set(x, y, mix(img.get(x, y)[:3], (236, 140, 64), (1 - d / 9) * 0.8))
    img.rect(36, 48, 65, 50, wood_l)
    img.rect(36, 48, 37, 85, wood_d)
    img.rect(64, 48, 65, 85, wood_d)
    img.rect(46, 74, 58, 76, (104, 106, 120))  # the anvil
    img.rect(46, 74, 58, 74, (150, 152, 166))
    img.rect(43, 75, 45, 75, (104, 106, 120))
    img.rect(49, 77, 55, 82, (78, 80, 94))
    img.rect(47, 83, 57, 84, (78, 80, 94))
    # a window with a hammer sign under the eaves
    img.rect(70, 52, 86, 64, wood_d)
    for y in range(53, 64):
        for x in range(71, 86):
            near = max(0.0, 1.0 - math.hypot((x - 74) / 9.0, (y - 61) / 7.0))  # the hearth's light inside, warm low left
            c = mix((190, 162, 104), (252, 214, 136), near)
            img.set(x, y, c if (x + y) % 5 else shade(c, 22))
    img.rect(78, 53, 78, 63, wood_d)
    img.rect(71, 58, 85, 58, wood_d)
    img.rect(70, 66, 86, 68, wood_l)
    img.line(72, 44, 72, 47, (64, 60, 68))
    img.line(84, 44, 84, 47, (64, 60, 68))
    # a tool rack
    img.rect(24, 54, 34, 55, wood_l)
    for i in range(3):
        img.line(25 + i * 4, 56, 25 + i * 4, 64, (160, 112, 66))
        img.rect(24 + i * 4, 56, 26 + i * 4, 57, (186, 186, 198))
    # terracotta shingles
    def extent(y):
        half = 20 + (y - 14) * 1.45
        return max(20, int(55 - half)), min(95, int(54 + half))
    shingles(img, 0, 14, 95, 41, 5, ((196, 116, 86), (168, 98, 74), (136, 76, 58)), (86, 46, 38), "ws96", extent)
    lo, hi = extent(14)
    img.rect(lo, 12, hi, 13, (204, 128, 96))
    lo, hi = extent(41)
    img.rect(lo, 42, hi, 43, (108, 62, 48))
    img.rect(70, 44, 86, 50, (226, 200, 150))  # the sign, over the window
    img.rect(70, 50, 86, 50, (176, 146, 100))
    img.rect(75, 45, 81, 46, (90, 90, 104))
    img.rect(77, 47, 78, 49, (130, 92, 56))
    # crates and a barrel outside
    for bx, by in ((70, 78), (79, 78), (74, 70)):
        img.rect(bx, by, bx + 8, by + 8, (200, 154, 92))
        img.rect(bx, by, bx + 8, by, (226, 184, 120))
        img.line(bx, by + 1, bx + 8, by + 8, (156, 108, 62))
        img.rect(bx + 8, by, bx + 8, by + 8, (156, 108, 62))
        img.rect(bx, by + 8, bx + 8, by + 8, (150, 104, 60))
    img.ellipse(29, 83, 5, 6, (150, 98, 60))
    img.rect(24, 79, 34, 79, (96, 98, 110))
    img.rect(24, 86, 34, 86, (96, 98, 110))
    img.ellipse(29, 77.5, 4.5, 1.6, (180, 128, 80))
    for x in range(26, 33, 3):
        img.line(x, 79, x, 88, (124, 80, 50))
    leaves(img, rng, 86, 80, 92, 88, 8)
    # the barrel: lit down its left, deep down its right, its hoops catching the light
    for y in range(77, 90):
        for x in range(24, 35):
            c = img.get(x, y)
            if c and c[:3] == (150, 98, 60):
                img.set(x, y, (176, 120, 74) if x < 27 else ((124, 80, 50) if x > 31 else c[:3]))
    for y in (79, 86):
        img.set(25, y, (160, 162, 176))
        img.set(26, y, (130, 132, 146))
    # nails in the crates' corners
    for bx, by in ((70, 78), (79, 78), (74, 70)):
        for nx, ny in ((bx + 1, by + 1), (bx + 7, by + 1), (bx + 1, by + 7), (bx + 7, by + 7)):
            img.set(nx, ny, (96, 74, 52))
    # a woodpile of split logs by the forge, their cut ends to you
    for cx_, cy_ in ((3, 85), (7, 85), (5, 82), (1, 82), (3, 79)):
        for y in range(cy_ - 1, cy_ + 2):
            for x in range(cx_ - 1, cx_ + 2):
                img.set(x, y, (226, 190, 130))
        img.set(cx_, cy_, (184, 140, 90))
        img.set(cx_ + 1, cy_ + 1, (150, 104, 66))
        img.set(cx_ - 1, cy_ - 1, (240, 212, 160))
        img.set(cx_ + 1, cy_ - 1, (122, 80, 52))
    # nails where the planks meet the beams
    for x in range(24, 90, 5):
        for y in (41, 85):
            if img.get(x, y):
                img.set(x, y, (70, 62, 66))
    grain(img, 22, 43, 90, 83, (wood, wood_d, wood_l, mix(wood, wood_l, 0.5)), "workshop walls", "y", 7, 4)
    grain(img, 22, 40, 90, 42, (wood_d,), "workshop beam", "x", 8, 1)
    grain(img, 36, 48, 65, 50, (wood_l,), "workshop lintel", "x", 8, 1)
    mrng = random.Random("ws96~moss")
    for _ in range(26):  # moss on the low courses of tiles
        x, y = mrng.randrange(20, 95), mrng.randrange(30, 41)
        c = img.get(x, y)
        if c and c[0] > 120 and c[0] > c[1] + 40:
            img.set(x, y, (132, 146, 84))
            if img.get(x + 1, y) and img.get(x + 1, y)[0] > c[1]:
                img.set(x + 1, y, (112, 128, 72))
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
    """64x80: a tree's trunk (its roots' foot at row 77, art.gd TREE_FOOT) and its crown, drawn over it."""
    trunk = Img(64, 80)
    crown = Img(64, 80)
    bark, bark_d, bark_l = (122, 84, 56), (84, 56, 38), (156, 112, 76)
    for y in range(40, 78):
        flare = max(0, y - 68) * 0.9
        for x in range(int(26 - flare), int(38 + flare) + 1):
            c = bark
            if x <= 28 - flare:
                c = bark_l
            if x >= 35 + flare:
                c = bark_d
            if (x * 3 + y) % 7 == 0 and 28 < x < 35:
                c = bark_d  # the bark's grain
            trunk.set(x, y, c)
    for rx, d in ((20, -1), (43, 1)):  # roots
        for i in range(5):
            trunk.set(rx - d * i, 77 - i // 2, bark_d if i % 2 else bark)
    trunk.rect(30, 56, 31, 59, bark_d)  # a knot
    trunk.set(30, 56, (66, 44, 30))
    trunk.set(29, 55, bark_l)
    for y in range(40, 78):  # the bark's ridges: lit streaks that wander down the trunk
        for x in (28 + (y // 9) % 2, 33 - (y // 7) % 2):
            if trunk.get(x, y) and trunk.get(x, y)[:3] == bark and (y * 5 + x) % 4:
                trunk.set(x, y, mix(bark, bark_l, 0.6))
    mrng = random.Random("trunk~moss")
    for y in range(68, 78):  # moss creeping up its foot, on the shaded side
        for x in range(22, 42):
            c = trunk.get(x, y)
            if c and x >= 31 + (77 - y) // 2 and mrng.random() < 0.45:
                trunk.set(x, y, (86, 128, 62) if mrng.random() < 0.6 else (110, 150, 74))
    trunk.outline()
    rng = random.Random("crown80")
    leaf = [(46, 104, 58), (62, 128, 64), (86, 154, 74), (116, 182, 88), (152, 206, 106)]
    blobs = [(32, 20, 18), (16, 30, 13), (47, 30, 13), (23, 42, 13), (41, 43, 14), (32, 33, 17), (11, 42, 9), (53, 42, 9)]
    for y in range(80):
        for x in range(64):
            best = None
            for bx, by, br in blobs:
                d = math.hypot(x + 0.5 - bx, (y + 0.5 - by) * 1.1)
                if d <= br:
                    t = ((x - bx) * 0.5 + (y - by) * 0.9) / br  # lit from the upper left
                    best = t if best is None else min(best, t)
            if best is None:
                continue
            k = 2 - best * 2.0 + (rng.random() - 0.5) * 0.9
            crown.set(x, y, leaf[max(0, min(4, int(round(k))))])
    for _ in range(46):  # dapples of light, little leaf clusters
        x, y = rng.randrange(10, 46), rng.randrange(6, 36)
        if crown.get(x, y):
            crown.set(x, y, leaf[4])
            if crown.get(x + 1, y):
                crown.set(x + 1, y, leaf[3])
            if crown.get(x, y + 1):
                crown.set(x, y + 1, leaf[3])
    for _ in range(30):  # shade in the crown's folds
        x, y = rng.randrange(8, 56), rng.randrange(30, 55)
        if crown.get(x, y) and crown.get(x, y - 1):
            crown.set(x, y, leaf[0])
    # leaf clumps: sunlit ones up and left, shaded ones down and right, so the crown reads as leaves
    leaf_clumps(crown, rng, (6, 4, 40, 34), 70, leaf[4], leaf[3], leaf[2], keep=lambda c: c in (leaf[2], leaf[3], leaf[4]))
    leaf_clumps(crown, rng, (20, 28, 58, 54), 60, leaf[2], leaf[1], leaf[0], keep=lambda c: c in (leaf[0], leaf[1], leaf[2]))
    for _ in range(18):  # deep pockets where the light doesn't reach
        x, y = rng.randrange(10, 54), rng.randrange(22, 50)
        if crown.get(x, y) and crown.get(x, y)[:3] in (leaf[0], leaf[1]) and crown.get(x + 1, y) and crown.get(x, y + 1):
            crown.set(x, y, (36, 80, 48))
            crown.set(x + 1, y, (40, 90, 52))
    for y in range(1, 78):  # the underside of every lobe in its own shade
        for x in range(64):
            c = crown.get(x, y)
            if c and (crown.get(x, y + 2) is None or crown.get(x, y + 1) is None) and y > 24:
                crown.set(x, y, leaf[0] if c[:3] in (leaf[0], leaf[1], leaf[2]) else leaf[1])
    for y in range(1, 79):  # a lit rim on the crown's upper left
        for x in range(1, 63):
            c = crown.get(x, y)
            if c and crown.get(x - 1, y - 1) is None and crown.get(x, y - 1) is None and x < 40 and y < 40:
                crown.set(x, y, leaf[4] if (x + y) % 3 else leaf[3])
    crown.outline((34, 66, 42))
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


def thing_hd_cell(kind):
    """A thing at 32 px, for the map (things_hd.png; art.gd Art.thing): what lies in the village, drawn whole."""
    img = Img(32, 32)
    rng = random.Random("thing32" + kind)
    if kind == "berries":  # a lush bush heavy with crimson berries
        for y in range(8, 30):
            for x in range(3, 29):
                if not in_ell(x, y, 16, 19.5, 13, 10.5):
                    continue
                t = ((x - 16) * 0.5 + (y - 19.5) * 0.9) / 11
                c = (54, 116, 58) if t > 0.45 else ((74, 142, 66) if t > -0.2 else (104, 172, 82))
                if rng.random() < 0.14:
                    c = mix(c, (130, 196, 98), 0.5)
                img.set(x, y, c)
        for x, y in ((8, 15), (13, 12), (19, 14), (23, 18), (10, 21), (16, 19), (21, 23), (13, 25), (7, 24), (24, 24)):
            img.rect(x, y, x + 1, y + 1, (196, 30, 64))
            img.set(x, y, (255, 128, 150))
            img.set(x + 1, y + 1, (130, 18, 46))
    elif kind == "flower":  # a clump of meadow flowers
        for sx, top, col in ((10, 10, (244, 150, 196)), (17, 7, (250, 214, 90)), (23, 12, (186, 160, 240)), (14, 15, (248, 248, 236))):
            img.line(sx, top + 3, sx + (1 if sx < 16 else -1), 28, (70, 140, 60))
            for a in range(5):
                ang = a * 2 * math.pi / 5 - math.pi / 2
                img.ellipse(sx + math.cos(ang) * 2.6, top + math.sin(ang) * 2.6, 1.7, 1.7, col)
            img.set(sx, top, (250, 200, 80) if col != (250, 214, 90) else (220, 120, 50))
            img.set(sx - 1, top - 2, mix(col, (255, 255, 255), 0.5))
        for x, y in ((8, 24), (12, 22), (19, 23), (24, 25), (6, 27), (26, 27)):  # leaves at the foot
            img.rect(x, y, x + 2, y + 1, (86, 158, 70))
            img.set(x, y, (118, 186, 88))
        img.rect(6, 28, 26, 29, (74, 134, 58))
    elif kind == "stall":  # a small counter under a striped awning
        for x0 in (5, 25):
            img.rect(x0, 9, x0 + 1, 29, (110, 72, 46))
        img.rect(3, 18, 28, 19, (190, 138, 88))
        img.rect(4, 20, 27, 28, (150, 98, 60))
        for x in range(4, 28, 4):
            img.rect(x, 20, x, 28, (118, 76, 48))
        for y in range(3, 10):
            for x in range(2, 30):
                c = (222, 74, 70) if ((x - 2) // 4) % 2 == 0 else (250, 240, 220)
                img.set(x, y, mix(c, (255, 255, 255), 0.2) if y < 5 else c)
        for x in range(2, 30):
            if (x - 2) % 4 in (1, 2):
                img.set(x, 10, (190, 58, 58) if ((x - 2) // 4) % 2 == 0 else (222, 208, 186))
        for i, c in enumerate(((222, 64, 66), (126, 196, 84), (228, 176, 104), (240, 146, 56))):
            img.ellipse(7 + i * 6, 16, 2.2, 2.0, c)
            img.set(6 + i * 6, 15, mix(c, (255, 255, 255), 0.45))
    elif kind == "bench":  # a carved oak bench
        img.rect(3, 8, 28, 10, (178, 126, 82))
        img.rect(3, 8, 28, 8, (206, 156, 104))
        img.rect(3, 12, 28, 13, (162, 112, 72))
        img.rect(3, 18, 28, 21, (176, 124, 80))
        img.rect(3, 18, 28, 18, (210, 160, 108))
        img.rect(3, 21, 28, 21, (124, 82, 52))
        for x0 in (5, 25):
            img.rect(x0, 6, x0 + 2, 28, (122, 80, 50))
            img.rect(x0, 6, x0, 28, (150, 104, 66))
        img.rect(2, 16, 4, 17, (122, 80, 50))
        img.rect(27, 16, 29, 17, (122, 80, 50))
        for x in range(8, 24, 5):
            img.set(x, 19, (150, 104, 66))  # grain
    elif kind == "bed":  # a timber bed, a patchwork quilt and a pillow
        img.rect(3, 4, 28, 9, (138, 90, 56))
        img.rect(3, 4, 28, 4, (172, 120, 76))
        img.rect(4, 9, 27, 27, (150, 98, 60))
        img.rect(5, 10, 26, 14, (246, 242, 232))
        img.rect(7, 10, 15, 13, (252, 250, 244))
        img.rect(16, 10, 24, 13, (252, 250, 244))
        patches = ((214, 96, 92), (236, 196, 110), (110, 160, 210), (128, 186, 120))
        for y in range(15, 27):
            for x in range(5, 27):
                img.set(x, y, patches[((x - 5) // 4 + (y - 15) // 4) % 4])
                if (x - 5) % 4 == 0 or (y - 15) % 4 == 0:
                    img.set(x, y, mix(patches[((x - 5) // 4 + (y - 15) // 4) % 4], (255, 255, 255), 0.25))
        img.rect(5, 15, 26, 15, (250, 240, 220))
        img.rect(3, 27, 28, 29, (124, 80, 50))
        img.rect(3, 27, 28, 27, (160, 110, 70))
    img.outline()
    return img


def things_hd_sheet():
    img = Img(32 * len(THINGS), 32)
    for i, k in enumerate(THINGS):
        img.blit(thing_hd_cell(k), i * 32, 0)
    return img


PROPS = ("bush", "barrels", "planter")


def prop_cell(kind):
    """A cosy prop that only dresses the village (art.gd PROPS): nobody can use it."""
    img = Img(32, 32)
    rng = random.Random("prop" + kind)
    if kind == "bush":  # a flowering bush
        for y in range(6, 31):
            for x in range(2, 30):
                if not (in_ell(x, y, 16, 19, 13.5, 11) or in_ell(x, y, 10, 14, 7, 6) or in_ell(x, y, 21, 13, 7, 6)):
                    continue
                t = ((x - 16) * 0.5 + (y - 18) * 0.9) / 12
                c = (50, 110, 56) if t > 0.5 else ((70, 138, 64) if t > -0.25 else (100, 168, 80))
                if rng.random() < 0.12:
                    c = mix(c, (132, 198, 100), 0.5)
                img.set(x, y, c)
        leaf_clumps(img, rng, (4, 8, 26, 22), 34, (132, 198, 100), (100, 168, 80), (70, 138, 64))
        leaf_clumps(img, rng, (8, 18, 28, 28), 26, (100, 168, 80), (70, 138, 64), (50, 110, 56))
        for _ in range(11):
            x, y = rng.randrange(6, 26), rng.randrange(9, 25)
            if img.get(x, y):
                c = rng.choice(((246, 156, 200), (250, 246, 236), (246, 156, 200)))
                img.set(x, y, c)
                img.set(x + 1, y, mix(c, (200, 80, 120), 0.3))
                img.set(x, y - 1, mix(c, (255, 255, 255), 0.4))
                img.set(x + 1, y + 1, (250, 214, 96))
    elif kind == "barrels":  # a barrel and a crate
        img.ellipse(10, 21, 7.5, 9, (150, 98, 60))
        for x in range(4, 17, 3):
            img.line(x, 13, x, 29, (124, 80, 50))
        img.rect(3, 15, 17, 15, (96, 98, 110))
        img.rect(3, 26, 17, 26, (96, 98, 110))
        img.ellipse(10, 12.5, 6.5, 2.2, (184, 132, 84))
        img.ellipse(10, 12.5, 4.5, 1.2, (150, 104, 64))
        img.rect(18, 17, 29, 29, (204, 158, 96))
        img.rect(18, 17, 29, 17, (230, 188, 124))
        img.rect(18, 23, 29, 23, (164, 116, 68))
        img.line(18, 18, 29, 29, (164, 116, 68))
        img.rect(29, 17, 29, 29, (152, 104, 60))
        img.rect(20, 14, 23, 16, (116, 186, 76))  # greens spilling from the crate
        img.set(21, 13, (146, 206, 96))
        for y in range(12, 31):  # the barrel lit down its left, deep down its right
            for x in range(2, 18):
                c = img.get(x, y)
                if c and c[:3] == (150, 98, 60):
                    img.set(x, y, (178, 122, 76) if x < 6 else ((122, 78, 48) if x > 14 else c[:3]))
        for y in (15, 26):  # its hoops catch the light, a rivet in each
            img.set(4, y, (156, 158, 172))
            img.set(5, y, (130, 132, 146))
            img.set(12, y, (70, 72, 84))
        img.set(8, 12, (124, 80, 50))  # the lid's grain
        img.set(12, 13, (124, 80, 50))
        for nx, ny in ((19, 18), (28, 18), (19, 28), (28, 28)):
            img.set(nx, ny, (110, 76, 46))  # the crate's nails
        img.rect(19, 20, 28, 20, (186, 140, 84))
    elif kind == "planter":  # a wooden planter of flowers
        for y in range(19, 30):
            for x in range(3, 29):
                c = (156, 102, 62) if (x - 3) % 6 else (118, 76, 48)
                if y == 19:
                    c = (190, 136, 86)
                if y == 29:
                    c = (110, 70, 44)
                img.set(x, y, c)
        for y in range(12, 19):
            for x in range(4, 28):
                if in_ell(x, y, 16, 18, 12.5, 6.5):
                    img.set(x, y, (78, 146, 64) if (x + y) % 3 else (104, 170, 80))
        for i, x in enumerate(range(6, 27, 4)):
            c = ((232, 84, 92), (250, 214, 96), (186, 160, 240), (246, 156, 200), (250, 246, 236), (232, 84, 92))[i % 6]
            y = 12 + (i % 2) * 2
            img.rect(x, y, x + 1, y + 1, c)
            img.set(x, y, mix(c, (255, 255, 255), 0.4))
        grain(img, 3, 20, 28, 28, ((156, 102, 62), (118, 76, 48)), "planter", "x", 8, 1)
        for x in (5, 11, 18, 24):  # leaves trailing over its rim
            img.set(x, 19, (88, 156, 68))
            img.set(x, 20, (74, 140, 60))
            if x % 2:
                img.set(x + 1, 21, (88, 156, 68))
    img.outline()
    return img


def props_sheet():
    img = Img(32 * len(PROPS), 32)
    for i, k in enumerate(PROPS):
        img.blit(prop_cell(k), i * 32, 0)
    return img


SOFT = ((106, 176, 74), (96, 164, 68), (116, 184, 80), (86, 152, 62), (126, 194, 88))  # soft_grass's tones


def pebble_on(img, rng, x, y):
    """A pebble on a transparent sheet (an edge drawn over the ground): its shadow a see-through shade."""
    warm = rng.random() < 0.5
    body = shade((160, 146, 128) if warm else (150, 146, 140), rng.randrange(-10, 11))
    w = rng.choice((2, 2, 3))
    for dx in range(w):
        img.set(x + dx, y, body)
    img.set(x, y, shade(body, 34))
    img.set(x + w - 1, y, shade(body, -18))
    if w == 3:
        img.set(x + 1, y - 1, shade(body, 22))
    for dx in range(1, w + 1):
        img.set(x + dx, y + 1, (70, 46, 30, 92))


def edge_dirt():
    """64x32 (art.gd _edge): the meadow feathering over the edge of bare ground. Left cell: a run along an edge, the
    ground below its middle row, seamless left to right: a ragged lip of turf in soft_grass's tones, blade tips
    feathering past it, tufts standing along the rim, the earth's soft shade under it and pebbles scattered just
    inside. Right cell: a round tuft that rounds a corner, its blades feathering out all round."""
    img = Img(64, 32)
    rng = random.Random("edge_dirt~2")
    raw = [rng.choice((1, 2, 2, 3, 3, 4, 5)) for _ in range(32)]
    lip = [max(1, round((raw[(x - 2) % 32] + raw[(x - 1) % 32] * 2 + raw[x] * 3 + raw[(x + 1) % 32] * 2 + raw[(x + 2) % 32]) / 9))
           for x in range(32)]
    turf = meadow_turf("edge", "meadow")
    for x in range(32):
        bottom = 16 + lip[x]
        for y in range(12, bottom):
            c = turf.get(x, y)[:3]
            if y == bottom - 1:
                c = MD2  # the lip's shaded underside
            elif y == bottom - 2 and rng.random() < 0.45:
                c = MD1
            a = 255 if y >= 15 else (190 if y == 14 else (110 if y == 13 else 46))  # the roots fade into the grass
            img.set(x, y, c + (a,))
        img.set(x, bottom, (92, 64, 36, 100))  # the earth's shade under the lip
        img.set(x, bottom + 1, (92, 64, 36, 46))
        img.set(x, bottom + 2, (92, 64, 36, 16))
    for _ in range(16):  # blade tips feathering out over the ground past the lip
        x = rng.randrange(32)
        y = 16 + lip[x]
        lean = rng.choice((-1, 0, 1))
        img.set(x, y, MD1 + (255,))
        img.set((x + lean) % 32, y + 1, ML1 + (236,))
        if rng.random() < 0.5:
            img.set((x + lean) % 32, y + 2, ML2 + (176,))
            img.set((x + lean * 2) % 32, y + 3, (92, 64, 36, 56))
        else:
            img.set((x + lean) % 32, y + 2, (92, 64, 36, 64))
    for i, x in enumerate((5, 16, 26)):  # tufts standing along the rim, outward
        stamp(img, x, 15 + min(2, lip[x] // 2), TUFT_BIG if i != 1 else TUFT_SMALL, wrap=True)
    img.set(11, 16, (90, 164, 76))  # a leaf of clover in the lip
    img.set(12, 16, (108, 184, 86))
    taken = set()
    for _ in range(5):  # pebbles scattered just inside
        x, y = rng.randrange(1, 29), rng.randrange(21, 28)
        if y > 16 + max(lip[x], lip[(x + 1) % 32], lip[(x + 2) % 32]) + 2 and not taken & {(x + d, y + e) for d in range(-1, 4) for e in (-1, 0, 1)}:
            pebble_on(img, rng, x, y)
            taken |= {(x + d, y) for d in range(3)}
    for y in range(32):  # a corner tuft, round, lit on its upper left, blades feathering out round its rim
        for x in range(32):
            d = math.hypot(x + 0.5 - 16, (y + 0.5 - 16) * 1.05)
            if d > 8.5:
                continue
            t = ((x - 16) * 0.6 + (y - 16) * 0.8) / 8.5
            c = MD2 if t > 0.6 else (MD1 if t > 0.25 else (MEADOW_BASE if t > -0.3 else (ML1 if t > -0.62 else ML2)))
            r = rng.random()
            if r < 0.14:
                c = mix(c, MD1, 0.7)
            elif r < 0.24:
                c = mix(c, ML2, 0.6)
            img.set(32 + x, y, c + (255 if d < 7.5 else 170,))
    for i in range(14):
        a = i * math.tau / 14 + rng.uniform(-0.15, 0.15)
        for r_, col, al in ((8.6, MD1, 230), (9.6, ML1, 200), (10.5, ML2, 140)):
            if r_ > 9.7 and i % 2:
                continue
            img.set(32 + int(16 + math.cos(a) * r_), int(16 + math.sin(a) * r_ / 1.05), col + (al,))
    for x, y, col in ((13, 12, SPECKS[0]), (19, 14, SPECKS[2]), (15, 18, SPECKS[1])):
        img.set(32 + x, y, col)
        img.set(32 + x, y - 1, mix(col, (255, 255, 255), 0.35))
    for y in range(32):
        for x in range(32):
            if img.get(32 + x, y) is None and 8.5 <= math.hypot(x + 0.5 - 17, (y + 0.5 - 17.5) * 1.05) <= 10:
                img.set(32 + x, y, (70, 60, 30, 60))
    return img


def curb_cobble():
    """64x32 (art.gd _edge): the plaza's curb. Left cell: a course of dressed stones along an edge, astride its
    middle row, seamless left to right: each its own warm tone, chamfered, lit on top with a pit or two, a shadow
    cast inward below, and grass growing up against its outer face. Right cell: a corner stone."""
    img = Img(64, 32)
    rng = random.Random("curb~2")
    hues = ((8, 4, -6), (-4, -2, 4), (10, 6, -10), (0, 0, 0), (4, 0, -2))
    x = 0
    while x < 32:
        w = rng.choice((7, 8, 8, 9)) if x + 9 < 32 else 32 - x
        tone = rng.randrange(-8, 9)
        hue = hues[rng.randrange(len(hues))]
        for y in range(12, 21):
            for xx in range(x, x + w - 1):
                if xx in (x, x + w - 2) and y in (12, 20):
                    continue  # a chamfered corner: the joint shows
                c = (184, 176, 166)
                if y == 12:
                    c = (222, 214, 202)
                elif y == 13:
                    c = (202, 194, 184)
                elif y >= 19:
                    c = (140, 132, 124)
                elif y >= 17:
                    c = (172, 164, 154)
                if xx == x and 13 <= y < 19:
                    c = (204, 196, 186)
                elif xx == x + w - 2 and 13 <= y < 19:
                    c = (160, 152, 144)
                img.set(xx, y, clamp8(c[i] + tone + hue[i] for i in range(3)))
        for _ in range(rng.randrange(1, 3)):  # a pit in its face
            px, py = rng.randrange(x + 1, x + w - 2), rng.randrange(14, 18)
            img.set(px, py, clamp8(v + tone - 26 for v in (184, 176, 166)))
            img.set(px, py + 1, clamp8(v + tone + 12 for v in (184, 176, 166)))
        for y in range(12, 21):
            img.set(x + w - 1, y, (112, 104, 98))
        for y in (12, 20):
            for xx in (x, x + w - 2):
                img.set(xx, y, (112, 104, 98))
        x += w
    for xx in range(32):
        img.set(xx, 11, (96, 88, 84))
        img.set(xx, 21, (96, 88, 84))
        img.set(xx, 22, (40, 36, 30, 96))
        img.set(xx, 23, (40, 36, 30, 44))
        img.set(xx, 24, (40, 36, 30, 14))
    for x0 in (3, 13, 24):  # grass growing up against the curb's outer face
        stamp(img, x0, 10, TUFT_SMALL if x0 != 13 else TUFT_BIG)
    img.set(19, 10, MD2)
    img.set(19, 9, ML1)
    img.set(8, 10, (104, 142, 72))  # moss at its foot
    img.set(9, 10, (88, 124, 62))
    for y in range(10, 23):  # the corner stone
        for xx in range(10, 23):
            c = (194, 186, 174)
            if y == 10 or xx == 10:
                c = (96, 88, 84)
            elif y == 22 or xx == 22:
                c = (96, 88, 84)
            elif y == 11 or xx == 11:
                c = (226, 218, 206)
            elif y >= 20 or xx >= 20:
                c = (146, 138, 128)
            img.set(32 + xx, y, c)
    img.rect(32 + 14, 14, 32 + 18, 18, (206, 198, 186))
    img.rect(32 + 15, 15, 32 + 17, 17, (178, 170, 158))
    img.set(32 + 15, 15, (196, 188, 176))
    img.set(32 + 13, 19, (160, 152, 140))
    for xx in range(10, 24):
        img.set(32 + xx, 23, (40, 36, 30, 84))
        img.set(32 + xx, 24, (40, 36, 30, 30))
    return img


def path_tile():
    """32 px (art.gd path): a footpath, laid along x and seamless along it: packed sand and pebbles with flat
    stepping stones down its middle, its two edges ragged with grass so it sits in the meadow."""
    img = Img(32, 32)
    rng = random.Random("path")
    edge_top = [rng.choice((3, 4, 4, 5)) for _ in range(32)]
    edge_bot = [rng.choice((26, 27, 27, 28)) for _ in range(32)]
    for x in range(32):
        for y in range(edge_top[x], edge_bot[x] + 1):
            n = rng.random()
            c = (214, 182, 132) if n < 0.55 else ((200, 166, 118) if n < 0.85 else (226, 198, 150))
            if y in (edge_top[x], edge_bot[x]):
                c = (176, 146, 100)
            img.set(x, y, c)
        for y in range(edge_top[x] - 2, edge_top[x]):
            img.set(x, y, SOFT[1] + (200 if y == edge_top[x] - 1 else 110,))
        for y in range(edge_bot[x] + 1, edge_bot[x] + 3):
            img.set(x, y, SOFT[3] + (200 if y == edge_bot[x] + 1 else 110,))
    for sx, sy, rx, ry in ((7, 13, 5.2, 4.0), (22, 18, 5.5, 4.2)):  # stepping stones
        for y in range(32):
            for x in range(32):
                if in_ell(x, y, sx, sy, rx, ry):
                    c = (176, 170, 162)
                    if not in_ell(x, y - 1, sx, sy, rx, ry):
                        c = (206, 200, 192)
                    elif not in_ell(x, y + 1, sx, sy, rx, ry):
                        c = (128, 120, 112)
                    elif (x + y) % 5 == 0:
                        c = (164, 158, 150)
                    img.set(x, y, c)
        for x in range(32):
            if in_ell(x, sy + ry, sx, sy, rx, ry):
                img.set(x, int(sy + ry) + 1, (150, 120, 84))
    for _ in range(14):  # pebbles
        x, y = rng.randrange(32), rng.randrange(8, 24)
        if img.get(x, y) and img.get(x, y)[0] > 190:
            img.set(x, y, (156, 142, 128))
            img.set(x, y - 1, (198, 186, 170))
    return img


# Client Track 1: what work is done at, on the map (art.gd SOURCES, Art.draw_source_sprite), each 32 px with its foot
# at row 29 (art.gd SOURCE_FOOT), lit from the upper left and outlined in INK like the things you can use.
SOURCES = ("field", "woods", "workshop", "market")
WOOD, WOOD_D, WOOD_L = (150, 98, 60), (104, 66, 42), (186, 134, 84)
BARK, BARK_D, BARK_L = (128, 86, 56), (92, 60, 40), (158, 112, 74)
CUT, CUT_RING = (228, 194, 136), (196, 152, 98)
IRON, IRON_D, IRON_L, IRON_LL = (104, 106, 120), (76, 78, 92), (150, 152, 166), (200, 202, 214)
BRASS, BRASS_D, BRASS_L = (236, 196, 96), (178, 134, 60), (252, 232, 152)


def soil_mound(img, cx, cy, rx, ry):
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            if in_ell(x, y, cx, cy, rx, ry):
                t = (y + 0.5 - (cy - ry)) / (2 * ry)
                img.set(x, y, (174, 126, 82) if t < 0.3 else ((150, 104, 66) if t < 0.75 else (122, 82, 52)))


def source_cell(kind):
    img = Img(32, 32)
    rng = random.Random("source32" + kind)
    after = []  # (x, y, colour): what stands proud of the outline (awns, sparks, a glint)
    if kind == "field":  # a stand of ripe wheat, golden at the ears, green at the foot, on a heap of tilled soil
        soil_mound(img, 16, 27.5, 13.5, 3.2)
        back = {}
        for x in range(4, 29):  # the stand behind: shaded stalks packed close, dull gold at their ears
            h = 11 + int(round(4 * abs(math.sin(x * 0.83)) + 2 * abs(math.sin(x * 2.1))))
            back[x] = 26 - h
            for y in range(26 - h, 27):
                k = (26 - y) / h
                c = (66, 122, 50) if k < 0.3 else ((88, 136, 56) if k < 0.62 else (124, 140, 62))
                if x % 2:
                    c = shade(c, -12)
                if k > 0.78:
                    c = (182, 140, 58) if (x + y) % 2 else (160, 118, 48)
                img.set(x, y, c)
        stalks = ((5, 15, -1), (9, 19, 0), (13, 17, 1), (16, 21, 0), (20, 18, -1), (23, 20, 1), (26, 15, 0))
        for bx, tall, lean in stalks:  # the stand's front stalks, lit, bright at the ear
            top = 26 - tall
            for y in range(top + 5, 27):
                k = (26 - y) / tall
                x = bx + (lean if k > 0.55 else 0)
                img.set(x, y, (98, 166, 64) if k < 0.35 else ((136, 178, 72) if k < 0.7 else (182, 180, 84)))
            ex = bx + lean
            for jj in range(5):  # the ear: grains in two columns, lit on the left
                y = top + jj
                img.set(ex, y, WHEAT_L if jj < 2 else WHEAT)
                img.set(ex + 1, y, WHEAT if jj % 2 == 0 else WHEAT_D)
            img.set(ex, top + 5, WHEAT_D)
            after += [(ex - 1, top - 1, (240, 222, 156)), (ex + 2, top - 1, (240, 222, 156)), (ex, top - 2, (250, 238, 186))]
        for x0, y0, d in ((7, 25, -1), (12, 24, 1), (19, 25, -1), (24, 24, 1), (15, 23, 1)):  # long leaves from the foot
            for ii in range(4):
                img.set(x0 + d * ii, y0 - ii // 2 - (1 if ii == 3 else 0), (96, 168, 66) if ii < 2 else (136, 200, 88))
        for x in (6, 11, 17, 22, 26):
            img.set(x, 27, (190, 142, 96))  # clods on the heap, lit
    elif kind == "woods":  # a felled log before its stump, an axe bitten into the stump's cut
        for y in range(13, 26):  # the stump: bark in vertical streaks
            for x in range(3, 15):
                if x in (3, 14) and y < 15:
                    continue
                c = BARK
                if x <= 4:
                    c = BARK_L
                elif x >= 12:
                    c = BARK_D
                elif (x + y // 3) % 3 == 0:
                    c = mix(BARK, BARK_D, 0.6)
                img.set(x, y, c)
        for x, y in ((2, 25), (15, 25), (1, 26), (16, 26), (2, 26), (15, 26)):  # roots
            img.set(x, y, BARK_D if x > 8 else BARK)
        for y in range(10, 17):  # its cut face: rings round a heart
            for x in range(2, 16):
                if in_ell(x, y, 8.5, 13.0, 6.0, 2.6):
                    d = math.hypot((x + 0.5 - 8.5) / 6.0, (y + 0.5 - 13.0) / 2.6)
                    img.set(x, y, CUT_RING if 0.45 < d < 0.62 or d > 0.86 else (CUT if d > 0.2 else (184, 138, 88)))
        for x, y, c in ((7, 9, IRON_L), (8, 9, IRON_LL), (9, 9, IRON_L), (10, 9, IRON), (6, 10, IRON_L), (7, 10, IRON),
                        (8, 10, IRON), (9, 10, IRON), (10, 10, IRON_D), (11, 10, IRON_D), (6, 11, IRON_D), (7, 11, IRON),
                        (8, 11, IRON_D), (9, 11, IRON_D), (10, 11, IRON_D)):  # the axe's head, bitten into the cut
            img.set(x, y, c)
        img.set(6, 9, (255, 255, 255))  # the glint on its edge
        after += [(5, 8, (255, 250, 226))]
        for i in range(9):  # the ash handle, up and to the right
            x, y = 10 + i, 9 - i
            img.set(x, y, (196, 144, 92))
            img.set(x + 1, y, (138, 94, 56))
        img.set(19, 0, (138, 94, 56))
        for y in range(19, 27):  # the felled log, lying before it
            for x in range(9, 28):
                t = (y - 19) / 7
                c = BARK_L if t < 0.2 else (BARK if t < 0.65 else BARK_D)
                if y in (21, 24) and (x * 7 + y) % 5 < 3:
                    c = mix(c, BARK_D, 0.55)  # the bark's long grain
                img.set(x, y, c)
        img.set(15, 22, BARK_D)  # a knot
        img.set(16, 22, (70, 46, 32))
        img.set(15, 21, BARK_L)
        for y in range(18, 28):  # its cut end
            for x in range(25, 32):
                if in_ell(x, y, 28.0, 22.5, 2.8, 4.2):
                    d = math.hypot((x + 0.5 - 28.0) / 2.8, (y + 0.5 - 22.5) / 4.2)
                    img.set(x, y, CUT_RING if 0.5 < d < 0.68 or d > 0.88 else CUT)
        for x, y in ((5, 28), (20, 28), (23, 29), (3, 29)):  # chips
            img.set(x, y, (232, 206, 150))
            img.set(x + 1, y, (206, 170, 112))
    elif kind == "workshop":  # an anvil on its oak block, a hammer resting on it and a bar of iron still glowing
        for y in range(20, 29):  # the block
            for x in range(10, 23):
                c = WOOD
                if x <= 11:
                    c = WOOD_L
                elif x >= 21:
                    c = WOOD_D
                elif (x * 3 + y) % 7 == 0:
                    c = mix(WOOD, WOOD_D, 0.6)
                img.set(x, y, c)
        img.rect(10, 20, 22, 20, (214, 172, 114))
        img.rect(10, 25, 22, 25, IRON_D)  # an iron hoop round it
        img.set(11, 25, IRON_L)
        for x in range(12, 21):  # the anvil: feet, waist, body and face, a horn to the left and a heel
            img.set(x, 19, IRON_D)
            img.set(x, 18, IRON if x > 12 else IRON_L)
        for y in (15, 16, 17):
            for x in range(14, 19):
                img.set(x, y, IRON_L if x == 14 else (IRON_D if x == 18 else IRON))
        for y in (11, 12, 13, 14):
            for x in range(9, 25):
                c = (IRON_LL, IRON_L, IRON, IRON_D)[y - 11]
                img.set(x, y, c)
        for x, y, c in ((8, 12, IRON_L), (8, 13, IRON), (7, 12, IRON_L), (7, 13, IRON_D), (6, 12, IRON), (5, 12, IRON_D),
                        (4, 12, IRON_D)):
            img.set(x, y, c)
        img.rect(24, 11, 25, 14, IRON)
        img.set(24, 11, IRON_LL)
        img.set(22, 12, (64, 66, 80))  # the hardy hole
        for x, c in ((12, (255, 150, 60)), (13, (255, 196, 96)), (14, (255, 226, 140)), (15, (255, 176, 76)), (16, (232, 104, 50))):
            img.set(x, 10, c)  # the glowing bar
        img.set(13, 9, (255, 236, 170))
        for i in range(7):  # the hammer: its handle up and right, its head on the face
            img.set(19 + i, 9 - i, (196, 144, 92))
            img.set(20 + i, 9 - i, (138, 94, 56))
        img.rect(17, 8, 19, 10, IRON)
        img.rect(17, 8, 19, 8, IRON_LL)
        img.set(16, 9, IRON_L)
        img.set(16, 10, IRON_D)
        after += [(7, 7, (255, 214, 120)), (10, 5, (255, 236, 160)), (11, 7, (255, 196, 96)), (16, 6, (255, 224, 140))]
    else:  # the market's ledger, open on a brass-cornered crate, a few coins beside it and a quill
        for y in range(16, 29):  # the crate's face: slats between two posts
            for x in range(4, 28):
                c = (200, 154, 92) if (y - 16) % 4 != 3 else (150, 104, 60)
                if (y - 16) % 4 == 0:
                    c = (222, 180, 118)
                if x in (4, 5) or x in (26, 27):
                    c = (176, 128, 76) if x in (4, 26) else (150, 104, 60)
                img.set(x, y, c)
        img.rect(4, 13, 27, 15, (232, 194, 132))  # its top, seen from above
        img.rect(4, 13, 27, 13, (244, 212, 154))
        for bx, by in ((4, 16), (25, 16), (4, 26), (25, 26)):  # brass corners, a rivet in each
            img.rect(bx, by, bx + 2, by + 2, BRASS)
            img.set(bx, by, BRASS_L)
            img.set(bx + 2, by + 2, BRASS_D)
            img.set(bx + 1, by + 1, (150, 104, 50))
        for y in range(6, 14):  # the ledger: a leather cover, cream pages ruled with ink, a ribbon over the edge
            for x in range(5, 21):
                img.set(x, y, (132, 60, 50) if y in (6, 13) or x in (5, 20) else (246, 236, 206))
        for y in range(7, 13):
            img.set(12, y, (204, 186, 150))  # the spine's fold
            img.set(13, y, (222, 206, 172))
            if y % 2 == 0:
                for x in range(7, 11):
                    img.set(x, y, (156, 126, 104) if (x + y) % 5 else (246, 236, 206))
                for x in range(15, 19):
                    img.set(x, y, (156, 126, 104) if (x + y) % 4 else (246, 236, 206))
        for cx_, cy_ in ((5, 6), (20, 6), (5, 13), (20, 13)):
            img.set(cx_, cy_, BRASS)
        for y in range(13, 18):
            img.set(13, y, (204, 54, 62) if y < 17 else (160, 36, 48))
        for k, (cx_, cy_) in enumerate(((23, 13), (24, 11), (23, 9))):  # a little stack of coins, each lit at its rim
            for dx in range(-2, 3):
                img.set(cx_ + dx, cy_ + 1, BRASS_D)
                img.set(cx_ + dx, cy_, BRASS if abs(dx) < 2 else BRASS_D)
            img.set(cx_ - 1, cy_, BRASS_L)
            if k == 2:
                img.set(cx_, cy_, (255, 246, 200))
        for i in range(6):  # the quill
            img.set(16 + i, 7 - i, (240, 238, 232) if i > 1 else (190, 184, 176))
            if i > 1:
                img.set(17 + i, 7 - i, (206, 204, 198))
    img.outline()
    for x, y, c in after:
        img.set(x, y, c)
    return img


def sources_sheet():
    img = Img(32 * len(SOURCES), 32)
    for i, k in enumerate(SOURCES):
        img.blit(source_cell(k), i * 32, 0)
    return img


# Client Track 1: the meadow's own dressing between the places (art.gd MEADOW, Art.meadow_dressing): wildflowers,
# mossy boulders, a weathered signpost, a bramble and a fern. Scenery only, nobody can use them, so they are low,
# muted and outlined softly, never with the things' INK edge or their golden reach halo.
MEADOW_PROPS = ("flowers", "boulders", "post", "bramble", "fern")
LEAF_EDGE = (46, 84, 46)


def meadow_cell(kind):
    img = Img(32, 32)
    rng = random.Random("meadow32" + kind)
    edge = LEAF_EDGE
    if kind == "flowers":  # a clump of wildflowers in a tuft of grass
        for x0, tall, lean in ((9, 7, -1), (12, 9, 0), (15, 10, 1), (18, 8, 0), (21, 7, 1), (24, 5, 1), (7, 5, -1)):
            for i in range(tall):
                img.set(x0 + (lean if i > tall // 2 else 0), 29 - i, MD2 if i < 2 else (MD1 if i < tall - 2 else ML1))
        for x, y, col in ((9, 19, SPECKS[2]), (14, 16, SPECKS[0]), (19, 18, SPECKS[1]), (23, 21, SPECKS[3]),
                          (12, 23, SPECKS[1]), (17, 22, SPECKS[0])):
            for i in range(y + 2, 30):
                img.set(x, i, MD1 if i < 27 else MD2)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                img.set(x + dx, y + dy, col)
            img.set(x - 1, y - 1, mix(col, MEADOW_BASE, 0.5))
            img.set(x, y - 1, mix(col, (255, 255, 255), 0.4))
            img.set(x, y, (250, 210, 90) if col != SPECKS[1] else (230, 140, 60))
        img.rect(7, 29, 25, 29, MD3)
    elif kind == "boulders":  # mossy boulders, one big and two small, half sunk in the turf
        for cx, cy, rx, ry in ((14.5, 21.0, 9.5, 7.5), (25.0, 25.5, 5.0, 3.8), (5.5, 27.0, 3.2, 2.3)):
            for y in range(32):
                for x in range(32):
                    if not in_ell(x, y, cx, cy, rx, ry):
                        continue
                    t = ((x + 0.5 - cx) * 0.55 + (y + 0.5 - cy) * 0.85) / max(rx, ry)
                    c = (192, 186, 176) if t < -0.45 else ((164, 158, 150) if t < 0.1 else ((134, 128, 122) if t < 0.55 else (104, 98, 94)))
                    if rng.random() < 0.08:
                        c = shade(c, rng.choice((-14, 12)))
                    if y + 0.5 < cy - ry * 0.25 + math.sin(x * 1.7) * 1.2 and rng.random() < 0.85:
                        c = (110, 156, 70) if t < -0.2 else ((88, 132, 60) if t < 0.3 else (74, 114, 54))  # the moss cap
                    img.set(x, y, c)
        img.set(10, 16, (146, 190, 92))
        img.set(11, 15, (146, 190, 92))
        img.set(23, 23, (146, 190, 92))
        for x in (4, 9, 19, 22, 28):  # turf round their feet
            img.set(x, 29, MD1)
            img.set(x, 28, ML1)
        edge = (70, 62, 58)
    elif kind == "post":  # a weathered signpost: an arrow board pointing on, grass at its foot
        for y in range(6, 29):
            for x in range(14, 18):
                c = (140, 124, 104)
                if x == 14:
                    c = (172, 156, 132)
                elif x == 17:
                    c = (108, 94, 80)
                if (y * 3 + x) % 7 == 0 and x in (15, 16):
                    c = (118, 104, 88)  # weathered grain
                img.set(x, y, c)
        img.set(15, 5, (172, 156, 132))
        img.set(16, 5, (140, 124, 104))
        for y in range(9, 16):  # the arrow board
            for x in range(4, 29):
                tip = 24 + (3 - abs(y + 0.5 - 12.5))
                if x > tip:
                    continue
                c = (166, 138, 102) if y > 9 else (196, 170, 130)
                if y == 15:
                    c = (124, 100, 74)
                img.set(x, y, c)
        for x in (7, 9, 10, 12, 19, 21, 22):  # its carved, worn letters
            img.set(x, 12, (100, 78, 58))
        img.set(8, 11, (100, 78, 58))
        img.set(20, 13, (100, 78, 58))
        img.set(6, 10, (214, 192, 152))
        stamp(img, 13, 29, TUFT_BIG)
        stamp(img, 20, 29, TUFT_SMALL)
        img.set(10, 28, (150, 146, 140))
        img.set(11, 28, (176, 172, 164))
        edge = INK_SOFT
    elif kind == "bramble":  # a low bramble: dark leaves, arching thorny canes and a few blackberries
        for y in range(10, 31):
            for x in range(2, 31):
                if not (in_ell(x, y, 16, 22.5, 12.5, 7.0) or in_ell(x, y, 10, 18.5, 6.5, 5.0) or in_ell(x, y, 22, 18, 6.5, 5.0)):
                    continue
                t = ((x - 16) * 0.5 + (y - 20) * 0.9) / 11
                c = (46, 94, 52) if t > 0.4 else ((64, 118, 60) if t > -0.25 else (90, 146, 72))
                if rng.random() < 0.12:
                    c = mix(c, (118, 170, 86), 0.5)
                img.set(x, y, c)
        for pts in (((5, 22), (7, 17), (11, 14), (15, 15)), ((27, 21), (25, 16), (21, 13), (17, 14))):  # the canes
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                img.line(ax, ay, bx, by, (132, 74, 70))
        img.set(9, 15, (176, 120, 110))
        img.set(23, 14, (176, 120, 110))
        for x, y in ((8, 20), (13, 18), (20, 21), (24, 19), (16, 24), (11, 25)):
            img.set(x, y, (70, 34, 70))
            img.set(x + 1, y, (52, 24, 52))
            img.set(x, y + 1, (52, 24, 52))
            img.set(x + 1, y + 1, (70, 34, 70))
            img.set(x, y, (150, 100, 150))
        img.set(18, 16, (200, 60, 66))
        img.set(26, 23, (200, 60, 66))
        edge = (34, 64, 40)
    else:  # a fern: fronds arching out of a clump, each a feather of leaflets that tapers to its tip
        fronds = ((-90, 16, 0.0), (-62, 15, 0.035), (-118, 15, -0.035), (-32, 12, 0.07), (-148, 12, -0.07))
        for ang, length, bend in fronds:
            a = math.radians(ang)
            x, y = 16.0, 28.0
            for jj in range(length):
                a += bend
                x += math.cos(a)
                y += math.sin(a)
                rx_, ry_ = int(round(x)), int(round(y))
                taper = 1 if jj > length - 4 else (2 if jj > length - 9 or jj < 2 else 3)
                nx, ny = -math.sin(a), math.cos(a)
                fx, fy = math.cos(a), math.sin(a)
                for sgn in (1, -1):
                    for kk in range(1, taper + 1):  # a leaflet: out from the stem and a little forward
                        lx = int(round(x + nx * sgn * kk + fx * kk * 0.55))
                        ly = int(round(y + ny * sgn * kk + fy * kk * 0.55))
                        lit = (sgn == 1) == (math.cos(a) < 0)
                        c = (124, 192, 86) if lit else (96, 166, 72)
                        if kk == taper:
                            c = (146, 206, 98) if lit else (110, 178, 78)
                        if jj % 2 and kk == 1:
                            c = shade(c, -14)
                        img.set(lx, ly, c)
                img.set(rx_, ry_, (66, 128, 56))
        img.rect(14, 27, 18, 29, (56, 108, 50))
        img.set(15, 26, (66, 128, 56))
        img.set(17, 26, (66, 128, 56))
        edge = (40, 76, 42)
    img.outline(edge)
    return img


def meadow_sheet():
    img = Img(32 * len(MEADOW_PROPS), 32)
    for i, k in enumerate(MEADOW_PROPS):
        img.blit(meadow_cell(k), i * 32, 0)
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
    out["things_hd"] = things_hd_sheet()
    out["props"] = props_sheet()
    out["sources"] = sources_sheet()
    out["meadow_props"] = meadow_sheet()
    out["goods"] = goods_sheet()
    out["map_icons"] = map_icons_sheet()
    out["cottage_base"], out["cottage_roof"], out["cottage_glow"] = cottage()
    out["house_base"], out["house_roof"] = out["cottage_base"], out["cottage_roof"]  # the names older clients load
    out["stall"] = stall()
    out["well"] = well()
    out["workshop"] = workshop()
    out["fence"] = fence()
    out["tree_trunk"], out["tree_crown"] = tree_parts()
    tree = Img(64, 80)
    tree.blit(out["tree_trunk"], 0, 0)
    tree.blit(out["tree_crown"], 0, 0)
    out["tree"] = tree
    out["lantern"] = lantern()
    out["edge_dirt"] = edge_dirt()
    out["curb_cobble"] = curb_cobble()
    out["path_tile"] = path_tile()
    out["grass"] = grass_tile("grass", flowers=[((248, 248, 236), 1), ((246, 150, 190), 1)])
    out["soft_grass_0"] = soft_grass("g0", tufts=1, blades=14, specks=1)  # art.gd grass_kind: the commonest
    out["soft_grass_1"] = soft_grass("g1", tufts=2, blades=16, specks=1)
    out["soft_grass_2"] = soft_grass("g2", tufts=3, blades=18, specks=2, clover=1)
    out["soft_grass_3"] = soft_grass("g3", tufts=2, flowers=[((248, 248, 236), 2), ((250, 214, 80), 1)], specks=2)
    out["soft_grass_4"] = soft_grass("g4", tufts=2, flowers=[((150, 170, 246), 2), ((246, 170, 206), 1)], specks=2)
    out["dirt"] = dirt_tile("dirt", (194, 154, 104), (174, 134, 88), (210, 174, 124), 6)
    out["soft_dirt"] = dirt_tile("sdirt", (204, 170, 122), (194, 158, 110), (214, 182, 136), 3, 110)
    out["cobble"] = cobble_tile("cobble", (172, 164, 156), (110, 102, 98), (208, 200, 190), (138, 130, 122), 14, moss=3)
    out["soft_cobble"] = cobble_tile("scobble", (186, 180, 174), (150, 144, 140), (204, 198, 192), (166, 160, 154), 6, moss=1)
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
    house = Img(96, 96)
    house.blit(pics["cottage_base"], 0, 0)
    house.blit(tinted(pics["cottage_roof"], (210, 120, 110)), 0, 0)
    show.append(house)
    night = Img(96, 96)
    night.blit(tinted(house, (120, 120, 170)), 0, 0)
    night.blit(pics["cottage_glow"], 0, 0)
    show.append(night)
    vill = Img(32, 32)
    vill.blit(tinted(pics["villager_tint"], (115, 140, 230)), 0, 0)
    vill.blit(pics["villager_base"], 0, 0)
    show.append(vill)
    for n in ("tree", "workshop", "stall", "well", "fence", "lantern", "things_hd", "props", "sources", "meadow_props",
              "edge_dirt", "curb_cobble",
              "path_tile", "emote", "things", "goods", "map_icons", "map_pin",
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
