# Headless, no server:  godot --headless --path client/godot --script res://tests/test_click_nav.gd
# Click-to-play (click_nav.gd; Lane 4 slice C): what a click is on (you, someone, a thing, the ground) from where the
# map drew them, the way a click walks (x first, then y, as the engine's route_pos), when it has arrived, and the
# browser's first press, which only gives the page the keys.
extends SceneTree

const ClickNav := preload("res://scripts/click_nav.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# the map drawn at 40 px a tile, tile (10, 10) at the screen's origin
	var frame := {"lo": Vector2(10, 10), "k": 40.0, "origin": Vector2.ZERO,
			"feet": {1: Vector2(220, 220), 4: Vector2(300, 220), 5: Vector2(300, 240)}, "things": {30: Vector2(100, 100)}}
	var things := [{"id": 30, "kind": "flower", "pos": [12, 12]}]
	check(ClickNav.tile_at(Vector2(0, 0), frame) == Vector2i(10, 10) and ClickNav.tile_at(Vector2(85, 41), frame) == Vector2i(12, 11),
			"tile_at: %s %s" % [ClickNav.tile_at(Vector2(0, 0), frame), ClickNav.tile_at(Vector2(85, 41), frame)])
	var p := ClickNav.pick(Vector2(220, 200), frame, 1, [4, 5], things)
	check(p["kind"] == "self" and p["id"] == 1, "a click on you: %s" % [p])
	p = ClickNav.pick(Vector2(300, 205), frame, 1, [4, 5], things)
	check(p["kind"] == "person" and p["id"] == 5 and p["tile"] == Vector2i(17, 16), "two overlap: the one in front is picked: %s" % [p])
	p = ClickNav.pick(Vector2(300, 185), frame, 1, [4, 5], things)
	check(p["kind"] == "person" and p["id"] == 4, "a click on Ari's head: %s" % [p])
	p = ClickNav.pick(Vector2(105, 95), frame, 1, [4, 5], things)
	check(p["kind"] == "thing" and p["id"] == 30 and p["tile"] == Vector2i(12, 12), "a click on the flower: %s" % [p])
	p = ClickNav.pick(Vector2(500, 60), frame, 1, [4, 5], things)
	check(p["kind"] == "ground" and p["id"] == -1 and p["tile"] == Vector2i(22, 11), "a click on the grass: %s" % [p])
	p = ClickNav.pick(Vector2(500, 60), {}, 1, [], [])
	check(p["kind"] == "ground", "no frame yet: %s" % [p])

	# the way: x first, then y
	check(ClickNav.dir(Vector2i(0, 0), Vector2i(3, -2)) == Vector2i(1, 0), "x isn't first")
	check(ClickNav.dir(Vector2i(3, 0), Vector2i(3, -2)) == Vector2i(0, -1), "y isn't second")
	check(ClickNav.dir(Vector2i(5, 5), Vector2i(-1, 9)) == Vector2i(-1, 0) and ClickNav.dir(Vector2i(2, 2), Vector2i(2, 2)) == Vector2i.ZERO,
			"west, or standing")
	var nav := ClickNav.new()
	check(not nav.active() and nav.step_dir(Vector2i.ZERO) == Vector2i.ZERO and nav.arrived(Vector2i.ZERO, [], []).is_empty(),
			"no goal walks or arrives")
	nav.set_goal({"kind": "self", "id": 1, "tile": Vector2i(0, 0)})
	check(not nav.active(), "a click on yourself walks")
	# the ground: walked to its own tile
	nav.set_goal({"kind": "ground", "id": -1, "tile": Vector2i(3, 2)})
	var at := Vector2i(0, 0)
	var steps := 0
	while nav.arrived(at, [], []).is_empty() and steps < 20:
		at += nav.step_dir(at)
		steps += 1
	check(at == Vector2i(3, 2) and steps == 5, "the ground's walk: at %s in %d steps" % [at, steps])
	check(nav.arrived(at, [], [])["kind"] == "ground", "arriving on the ground")
	nav.cancel()
	check(not nav.active(), "cancel")
	# someone: a tile short of them, or as soon as they can hear you nearby; they walk on and the goal follows
	nav.set_goal({"kind": "person", "id": 4, "tile": Vector2i(5, 0)})
	check(nav.step_dir(Vector2i(0, 0)) == Vector2i(1, 0) and nav.arrived(Vector2i(0, 0), [], []).is_empty(), "walking to Ari")
	check(nav.step_dir(Vector2i(4, 0)) == Vector2i.ZERO and nav.arrived(Vector2i(4, 0), [], [])["id"] == 4, "beside Ari, still walking")
	check(not nav.arrived(Vector2i(3, 0), [4], []).is_empty(), "Ari hears you two tiles off, and you walk on")
	nav.follow({4: Vector2(5, 6)})
	check(nav.goal["tile"] == Vector2i(5, 6) and nav.step_dir(Vector2i(5, 0)) == Vector2i(0, 1), "the goal didn't follow Ari")
	# a thing: in reach, or beside you
	nav.set_goal({"kind": "thing", "id": 30, "tile": Vector2i(2, 2)})
	check(nav.arrived(Vector2i(0, 0), [], [{"id": 30, "reach": true}])["kind"] == "thing", "a thing in reach isn't reached")
	check(nav.arrived(Vector2i(0, 0), [], [{"id": 30}]).is_empty() and not nav.arrived(Vector2i(2, 1), [], []).is_empty(), "a thing's arrival")
	# a walk that never arrives gives up
	nav.set_goal({"kind": "ground", "id": -1, "tile": Vector2i(9, 9)})
	nav.started -= ClickNav.MAX_S + 1.0
	check(nav.arrived(Vector2i.ZERO, [], [])["kind"] == "lost", "a walk that never arrives never gives up")

	# a browser's first press only gives the page the keys; a desktop's walks
	var web := ClickNav.new()
	check(web.consume_web_focus(true) and not web.consume_web_focus(true) and not web.consume_web_focus(true), "the browser's presses")
	var desk := ClickNav.new()
	check(not desk.consume_web_focus(false) and desk.consume_web_focus(true), "a desktop press was swallowed")

	if bad.is_empty():
		print("click nav: ok (you, someone, a thing, the ground; x then y; arriving beside them; the browser's first press)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
