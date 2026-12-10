"""Lane 4 slice C: the clean view's new screens know only what the player's body knows.

The conversation stage, the journal, the village map, the pockets strip, the session's recap and click-to-walk read
the inhabitant's own stream (welcome, view, the events and words it was sent, its promises, the welcome's map). None
of them may reach for the god scope's model of every villager. And the title they show is the start page's."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "client", "godot", "scripts")
SLICE_C = ["convo_stage.gd", "journal_ui.gd", "village_map.gd", "pockets_bar.gd", "session_arc.gd", "click_nav.gd",
           "goods_table.gd",  # economy-1: the goods table reads the welcome, the view and this body's events only
           "stall_ui.gd"]  # slice B: the goods stall's page reads the view's stall, which comes only at the market
GOD_VIEW = ["model.", "WorldModel", '"agents"']


def _read(name):
    with open(os.path.join(SCRIPTS, name), encoding="utf-8") as f:
        return f.read()


def test_the_modules_exist():
    missing = [n for n in SLICE_C if not os.path.isfile(os.path.join(SCRIPTS, n))]
    assert not missing, f"missing: {missing}"


def test_no_god_view():
    hits = [f"{n}: {w}" for n in SLICE_C for w in GOD_VIEW if w in _read(n)]
    assert not hits, f"slice C reads the world past the body: {hits}"


def test_the_village_map_shows_only_you():
    """The map is drawn from the welcome's places, your body and your book: never from who is present or seen."""
    src = _read("village_map.gd")
    for word in ['"present"', '"seen"', "feet"]:
        assert word not in src, f"village_map.gd reads {word}"


def test_game_title_is_the_start_pages():
    with open(os.path.join(ROOT, "scripts", "web_play.py"), encoding="utf-8") as f:
        py = re.search(r'^GAME_TITLE = "([^"]*)"', f.read(), re.M)
    gd = re.search(r'^const GAME_TITLE := "([^"]*)"', _read("session_arc.gd"), re.M)
    assert py and gd, "a GAME_TITLE is missing"
    assert gd.group(1) == py.group(1)


def test_every_button_keeps_off_the_keys():
    """A button that takes focus would take Enter from the chat line: every one built here is FOCUS_NONE (game_look.chip)."""
    for n in SLICE_C:
        src = _read(n)
        for m in re.finditer(r"(\w+) := (Button|CheckButton)\.new\(\)", src):
            assert re.search(rf"{m.group(1)}\.focus_mode = Control\.FOCUS_NONE", src), f"{n}: {m.group(1)} takes focus"
