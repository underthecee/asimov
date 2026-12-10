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
            glow.set(x, y, (255, 210, 124) if (x + y) % 7 else (255, 232, 164))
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
    # the awning: stripes, lit at the top, shaded underneath, a scalloped edge, a rail
    for y in range(5, 20):
        for x in range(1, 63):
            stripe = ((x - 1) // 6) % 2
            c = (222, 74, 70) if stripe == 0 else (250, 240, 220)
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
    # the stone ring, the water within
    for y in range(27, 46):
        for x in range(3, 45):
            if not in_ell(x, y, 24, 36, 20.5, 9.5):
                continue
            course = (y - 27) // 4
            k = (x + course * 3) // 6
            stone = (180, 172, 162) if (k + course) % 2 else (158, 150, 142)
            if (x + course * 3) % 6 == 0 or (y - 27) % 4 == 0:
                stone = (116, 108, 102)
            elif y >= 41:
                stone = mix(stone, (90, 84, 80), 0.3)
            img.set(x, y, stone)
    for y in range(28, 35):
        for x in range(8, 41):
            if in_ell(x, y, 24, 31.5, 14.5, 3.6):
                img.set(x, y, (62, 120, 180) if (x * 3 + y) % 7 else (130, 190, 236))
    img.rect(18, 30, 20, 30, (226, 244, 255))
    img.rect(29, 32, 30, 32, (196, 226, 250))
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
            img.set(x, y, (196, 170, 110) if (x + y) % 5 else (236, 200, 130))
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
    img.outline()
    return img


def props_sheet():
    img = Img(32 * len(PROPS), 32)
    for i, k in enumerate(PROPS):
        img.blit(prop_cell(k), i * 32, 0)
    return img


SOFT = ((106, 176, 74), (96, 164, 68), (116, 184, 80), (86, 152, 62), (126, 194, 88))  # soft_grass's tones


def edge_dirt():
    """64x32 (art.gd _edge): grass growing over the edge of bare ground. Left cell: a run along an edge, the
    ground below its middle row, seamless left to right: a ragged lip of tufts and the earth's shade under it.
    Right cell: a round tuft that rounds a corner."""
    img = Img(64, 32)
    rng = random.Random("edge_dirt")
    lip = []
    for x in range(32):  # how far the grass reaches over the edge, column by column, smooth and wrapping
        lip.append(rng.choice((1, 2, 2, 3, 3, 4)))
    lip = [max(1, round((lip[(x - 1) % 32] + lip[x] * 2 + lip[(x + 1) % 32]) / 4)) for x in range(32)]
    for x in range(32):
        bottom = 16 + lip[x]
        for y in range(13, bottom):
            c = SOFT[0] if (x + y) % 3 else SOFT[1]
            if y == bottom - 1:
                c = SOFT[3]
            elif y < 15 and rng.random() < 0.25:
                c = SOFT[2]
            a = 255 if y >= 15 else (150 if y == 14 else 80)  # the roots fade into the grass above
            img.set(x, y, c + (a,))
        img.set(x, bottom, (92, 64, 36, 90))  # the earth's shade under the lip
        img.set(x, bottom + 1, (92, 64, 36, 40))
    for _ in range(9):  # longer blades leaning out over the ground
        x = rng.randrange(32)
        y = 16 + lip[x]
        lean = rng.choice((-1, 1))
        img.set(x, y, SOFT[3])
        img.set((x + lean) % 32, y + 1, SOFT[2])
        img.set((x + lean) % 32, y + 2, (92, 64, 36, 60))
    for y in range(32):  # a corner tuft, round, lit on its upper left
        for x in range(32):
            d = math.hypot(x + 0.5 - 16, (y + 0.5 - 16) * 1.05)
            if d > 8.5:
                continue
            t = ((x - 16) * 0.6 + (y - 16) * 0.8) / 8.5
            c = SOFT[3] if t > 0.55 else (SOFT[0] if t > -0.3 else SOFT[4])
            if rng.random() < 0.2:
                c = SOFT[1]
            img.set(32 + x, y, c + (255 if d < 7.5 else 160,))
    for y in range(32):
        for x in range(32):
            if img.get(32 + x, y) is None and 8.5 <= math.hypot(x + 0.5 - 17, (y + 0.5 - 17.5) * 1.05) <= 10:
                img.set(32 + x, y, (70, 60, 30, 60))
    return img


def curb_cobble():
    """64x32 (art.gd _edge): the plaza's curb. Left cell: a course of dressed stones along an edge, astride its
    middle row, seamless left to right, lit on top with a shadow cast below; right cell: a corner stone."""
    img = Img(64, 32)
    rng = random.Random("curb")
    x = 0
    while x < 32:
        w = rng.choice((7, 8, 8, 9)) if x + 9 < 32 else 32 - x
        tone = rng.randrange(-8, 9)
        for y in range(12, 21):
            for xx in range(x, x + w - 1):
                c = (184, 176, 166)
                if y == 12:
                    c = (220, 212, 200)
                elif y == 13:
                    c = (200, 192, 182)
                elif y >= 19:
                    c = (140, 132, 124)
                if xx == x and 13 <= y < 19:
                    c = (204, 196, 186)
                img.set(xx, y, tuple(max(0, min(255, v + tone)) for v in c))
        for y in range(12, 21):
            img.set(x + w - 1, y, (112, 104, 98))
        x += w
    for xx in range(32):
        img.set(xx, 11, (96, 88, 84))
        img.set(xx, 21, (96, 88, 84))
        img.set(xx, 22, (40, 36, 30, 90))
        img.set(xx, 23, (40, 36, 30, 40))
    for y in range(10, 23):  # the corner stone
        for xx in range(10, 23):
            c = (192, 184, 174)
            if y == 10 or xx == 10:
                c = (96, 88, 84)
            elif y == 22 or xx == 22:
                c = (96, 88, 84)
            elif y == 11 or xx == 11:
                c = (224, 216, 204)
            elif y >= 20 or xx >= 20:
                c = (144, 136, 128)
            img.set(32 + xx, y, c)
    img.rect(32 + 14, 14, 32 + 18, 18, (204, 196, 186))
    img.rect(32 + 15, 15, 32 + 17, 17, (176, 168, 158))
    for xx in range(10, 24):
        img.set(32 + xx, 23, (40, 36, 30, 80))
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
    for n in ("tree", "workshop", "stall", "well", "fence", "lantern", "things_hd", "props", "edge_dirt", "curb_cobble",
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
