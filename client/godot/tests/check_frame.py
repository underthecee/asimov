"""Screenshot smoke check for the V-pass (Steering 2026-11-16 08:53Z): the inhabitant frame must draw the map
with its art and the state, plan and talk panels, not merely a non-blank frame.

    python client/godot/tests/check_frame.py SHOT.png
    python client/godot/tests/check_frame.py SHOT.png --clean    the clean view (the default launch): the map is the
                                                                 whole frame, with a status line and no panels

Regions are the client's fixed layout at its default 1280x800 window: the map at the left, "What's happening"
and "Said near you" in the middle, "You" / "Today's plan" / "Here with you" at the right."""
import sys

from PIL import Image


def _counts(img, box):
    return img.crop(box).getcolors(1 << 24) or []


def text_pixels(img, box) -> int:
    """Light pixels (the panels' text, white or pale blue) inside box: well above the grey background."""
    return sum(n for n, (r, g, b) in _counts(img, box) if (r + g + b) / 3 > 140)


def colours(img, box) -> int:
    return len(_counts(img, box))


def clean(path: str, deal: bool = False) -> int:
    """The clean view (joon 2026-12-07): art in every quarter of the frame, the grass and the status line at the top
    left on its plate, the keys as keycaps at the bottom left, and no panel: the panels' grey background fills no
    column of the frame."""
    img = Image.open(path).convert("RGB")
    w, h = img.size
    fails = []
    for name, box in {"top left": (0, 0, w // 2, h // 2), "top right": (w // 2, 0, w, h // 2),
                      "bottom left": (0, h // 2, w // 2, h), "bottom right": (w // 2, h // 2, w, h)}.items():
        if colours(img, box) < 40:
            fails.append(f"no map art in the {name} quarter")
    greens = sum(n for n, (r, g, b) in _counts(img, (0, 0, w, h)) if g > r + 30 and g > b + 30)
    if greens < w * h // 10:
        fails.append(f"the map has no grass ({greens} green pixels)")
    if text_pixels(img, (0, 0, 420, 70)) < 60:
        fails.append("no status line at the top left")
    # the polish (game_look.gd): the status is on a dark plate, and the keys are drawn as keycaps on one at the foot
    dark = lambda box: sum(n for n, (r, g, b) in _counts(img, box) if (r + g + b) / 3 < 80)
    if dark((24, 24, 200, 84)) < 176 * 60 // 2:
        fails.append("the status line has no plate under it")
    foot = (20, h - 46, 160, h - 16)
    caps = sum(n for n, (r, g, b) in _counts(img, foot) if r > 225 and g > 220 and 200 < b < 235)
    if dark(foot) < 140 * 30 // 4 or caps < 300:
        fails.append(f"no keycaps on a plate at the bottom left ({dark(foot)} dark, {caps} cap pixels)")
    grey = sum(n for n, (r, g, b) in _counts(img, (w * 2 // 3, 0, w, h)) if abs(r - g) < 4 and abs(g - b) < 4 and 60 < r < 90)
    if grey > (w // 3) * h // 2:
        fails.append("the right of the frame is the panels' grey background")
    # --deal (a frame taken with the client's --deal 1): the E list is open on a deal's terms, a plate at the lower
    # right with its picks as keycaps, and the foot's keys say Backspace goes back (a wider plate than the usual three)
    side = (w - 330, h - 290, w - 14, h - 60)
    side_caps = sum(n for n, (r, g, b) in _counts(img, side) if r > 225 and g > 220 and 200 < b < 235)
    side_dark = dark(side)
    if deal and (side_dark < 30000 or side_caps < 600 or text_pixels(img, side) < 300):
        fails.append(f"no deal list at the lower right ({side_dark} dark, {side_caps} cap pixels)")
    if not deal and side_dark > 30000 and side_caps > 600:
        fails.append("a list is open at the lower right of a frame that should show none")
    for f in fails:
        print("FAIL:", f)
    print(("clean frame ok" + (", with the deal list" if deal else "")) if not fails else f"{len(fails)} checks failed", f"({w}x{h})")
    return 1 if fails else 0


def main(path: str) -> int:
    img = Image.open(path).convert("RGB")
    w, h = img.size
    fails = []
    if colours(img, (0, 0, 420, 580)) < 40:
        fails.append("the map has no art (too few colours)")
    greens = sum(n for n, (r, g, b) in _counts(img, (0, 0, 420, 580)) if g > r + 30 and g > b + 30)
    if greens < 20000:
        fails.append(f"the map has no grass ({greens} green pixels)")
    for name, box in {"state (You)": (880, 0, w, 180), "plan (Today's plan)": (880, 180, w, 240),
                      "feed (What's happening)": (420, 0, 870, 60), "talk (Said near you)": (420, 480, 870, 560)}.items():
        n = text_pixels(img, box)
        if n < 60:
            fails.append(f"no {name} panel text ({n} light pixels)")
    for f in fails:
        print("FAIL:", f)
    print("frame ok" if not fails else f"{len(fails)} checks failed", f"({w}x{h})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(clean(sys.argv[1], "--deal" in sys.argv[2:]) if "--clean" in sys.argv[2:] else main(sys.argv[1]))
