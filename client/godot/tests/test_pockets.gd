# Headless, no server:  godot --headless --path client/godot --script res://tests/test_pockets.gd
# The pockets strip (pockets_bar.gd; Lane 4 slice C): it keeps to the foot of the screen, right of the keys' plate,
# and out of the lower right where the E list opens (check_frame.py --clean), at any window size; what you carry
# is a chip a kind; and none of its buttons takes the keys.
extends SceneTree

const Pockets := preload("res://scripts/pockets_bar.gd")
const Look := preload("res://scripts/game_look.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	for view in [Vector2(1280, 800), Vector2(1024, 640), Vector2(1600, 900), Vector2(800, 600), Vector2(2560, 1440), Vector2(640, 480)]:
		for want in [120.0, 380.0, 900.0]:
			for left in [0.0, 180.0, 420.0]:
				var r := Pockets.layout_rect(view, want, left)
				var w: float = view.x
				var h: float = view.y
				var deal_free := Rect2(Vector2(w - 330, h - 290), Vector2(316, 230))  # check_frame.py's lower right
				check(r.position.y >= h - 52 and r.end.y <= h, "%s: the strip leaves the foot: %s" % [view, r])
				check(r.size.y >= 40 and r.size.y <= 44, "%s: the strip's height %s" % [view, r.size.y])
				check(r.position.x >= 180 and r.position.x >= left, "%s (left %s): the strip starts at %s" % [view, left, r.position.x])
				check(not r.intersects(deal_free), "%s: the strip enters the E list's corner: %s" % [view, r])
				check(not r.intersects(Rect2(Vector2(20, h - 46), Vector2(140, 30))), "%s: the strip covers the keys' plate" % view)
				if 180.0 + want + 14.0 <= w and left <= 180.0:
					check(r.end.x <= w - 14.0, "%s: the strip runs off the screen: %s" % [view, r])
	var r := Pockets.layout_rect(Vector2(1280, 800))
	check(absf(r.get_center().x - 640.0) < 1.0, "on a wide screen the strip isn't centred: %s" % r)

	# a chip a kind, with its count
	var it := Pockets.items([{"id": 31, "kind": "flower"}, {"id": 30, "kind": "flower"}, {"id": 40, "kind": "berries"}])
	check(it == [{"kind": "flower", "id": 30, "n": 2}, {"kind": "berries", "id": 40, "n": 1}], "items: %s" % [it])
	check(Pockets.items([]).is_empty(), "items of empty hands")
	check(Pockets.thing_texture("flower") != null and Pockets.thing_texture("a_kind_from_tomorrow") == null, "thing textures")

	# built, with things in its hands: no button takes the keys
	var bar = Pockets.new()
	bar.build()
	root.add_child(bar)
	for kind in ["flower", "berries"]:
		var b := Look.chip(kind)
		bar._row.add_child(b)
	var buttons := bar.find_children("*", "BaseButton", true, false)
	check(buttons.size() == 2 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a pockets chip takes the keys")
	check(not bar.visible, "the strip shows before there is a view")
	bar.free()

	if bad.is_empty():
		print("pockets: ok (at the foot, right of the keys, clear of the E list's corner at every size; a chip a kind; no chip takes the keys)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
