# Headless, no server:  godot --headless --path client/godot --script res://tests/test_living_world.gd
# Lane 9 slice B, the living world on the map (map_view.gd): talk between villagers is drawn quieter than a line
# to you or your own, whom you wait on for an answer (a line or an offer) is known once each and in order, one
# turns to face you along the larger axis, and an edge mark for something off the screen sits on the edge toward
# it, inside the margin.
extends SceneTree

const MapView := preload("res://scripts/map_view.gd")
const Look := preload("res://scripts/game_look.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# 1. Bubbles: a line to you and your own are crisp, overheard talk is quiet.
	var to_me := MapView.bubble_style(false, true)
	var mine := MapView.bubble_style(true, false)
	var heard := MapView.bubble_style(false, false)
	for k in ["fill", "edge_alpha", "text_alpha", "border", "shadow"]:
		check(to_me.has(k) and mine.has(k) and heard.has(k), "bubble_style has no %s" % k)
	check(to_me["fill"] is Color and heard["fill"] is Color, "fill isn't a Color")
	check(Color(to_me["fill"], 1.0) == Look.PAPER_WARM and Color(mine["fill"], 1.0) == Look.PAPER_YOU, "a direct bubble lost its paper")
	check(to_me["fill"].a >= 0.95 and mine["fill"].a >= 0.95, "a direct bubble isn't opaque: %s %s" % [to_me["fill"], mine["fill"]])
	check(to_me["border"] == 2 and mine["border"] == 1, "a line to you hasn't the heavier edge")
	check(to_me["text_alpha"] == 1.0 and mine["text_alpha"] == 1.0, "direct words aren't full ink")
	check(to_me["shadow"] > 0 and mine["shadow"] > 0, "a direct bubble has no shadow")
	check(heard["shadow"] == 0, "overheard talk has a shadow")
	check(is_equal_approx(heard["fill"].a, 0.78) and heard["fill"].a < to_me["fill"].a, "overheard paper isn't translucent: %s" % heard["fill"])
	check(heard["fill"].b > heard["fill"].r, "overheard paper isn't cool: %s" % heard["fill"])
	check(is_equal_approx(heard["edge_alpha"], 0.42) and heard["edge_alpha"] < to_me["edge_alpha"], "overheard edge isn't light")
	check(is_equal_approx(heard["text_alpha"], 0.82) and heard["text_alpha"] < 1.0, "overheard ink isn't softer")
	check(MapView.bubble_style(true, true)["border"] == 2, "a line of yours to you isn't warm")

	# 2. Whom you wait on.
	check(MapView.waiting_on({}, {}).is_empty(), "waiting on someone with nothing out")
	var w := MapView.waiting_on({"say_to": 7, "tick": 3}, {4: true, 7: true, 2: true})
	check(Array(w) == [2, 4, 7], "not sorted and unique: %s" % [w])
	check(MapView.waiting_on({"say_to": -1}, {}).is_empty(), "say_to -1 is someone")
	check(MapView.waiting_on({"label": "eat"}, {}).is_empty(), "an act with no say_to is someone")
	check(Array(MapView.waiting_on({}, {-3: true, 5: true})) == [5], "a negative offer id is someone")
	check(Array(MapView.waiting_on({"say_to": 9}, {})) == [9], "say_to alone isn't waited on")
	check(w is Array and (w.is_empty() or w[0] is int), "not ints")

	# 3. Turning to face you: along the larger axis, y down; on one spot, as they were.
	check(MapView.face_toward(Vector2(5, 5), Vector2(2, 5), "down") == "left", "left")
	check(MapView.face_toward(Vector2(5, 5), Vector2(9, 6), "down") == "right", "right")
	check(MapView.face_toward(Vector2(5, 5), Vector2(5, 1), "down") == "up", "up")
	check(MapView.face_toward(Vector2(5, 5), Vector2(4, 9), "left") == "down", "down")
	check(MapView.face_toward(Vector2(5, 5), Vector2(5.005, 5), "right") == "right", "one spot: not the fallback")
	for way in ["left", "right", "up", "down"]:
		check(MapView.FACING_WAY[MapView.FACING_ROW[way]] == way, "FACING_ROW and FACING_WAY disagree on %s" % way)
	check(MapView.FACING_ROW["left"] == 1 and MapView.FACING_ROW["right"] == 2 and MapView.FACING_ROW["up"] == 3
			and MapView.FACING_ROW["down"] == 0, "FACING_ROW isn't Art.facing_of's rows")

	# 4. The edge compass.
	var view := Vector2(1280, 720)
	var on := MapView.compass_point(Vector2(640, 300), view)
	check(on["on_screen"] and on["pos"] == Vector2(640, 300), "on screen: %s" % on)
	check(MapView.compass_point(Vector2(10, 360), view)["on_screen"] == false, "inside the 20px rim is off screen")
	var right := MapView.compass_point(Vector2(3000, 360), view)
	check(not right["on_screen"] and is_equal_approx(right["pos"].x, 1280 - 28.0) and is_equal_approx(right["pos"].y, 360.0)
			and is_equal_approx(right["angle"], 0.0), "right: %s" % right)
	var up := MapView.compass_point(Vector2(640, -900), view)
	check(is_equal_approx(up["pos"].y, 28.0) and is_equal_approx(up["pos"].x, 640.0) and is_equal_approx(up["angle"], -PI / 2.0), "up: %s" % up)
	var m := MapView.compass_point(Vector2(-500, 1500), view, 40.0)
	check(Rect2(Vector2.ZERO, view).grow(-39.9).has_point(m["pos"]), "corner outside the margin: %s" % m)
	check(is_equal_approx(m["pos"].x, 40.0) or is_equal_approx(m["pos"].y, 680.0), "corner not on the margin's edge: %s" % m)
	var dir: Vector2 = Vector2(-500, 1500) - view / 2.0
	check(absf(Vector2.from_angle(m["angle"]).cross(dir.normalized())) < 0.001, "the angle doesn't point at it")
	check(absf((m["pos"] - view / 2.0).normalized().cross(dir.normalized())) < 0.001, "the mark isn't on the line to it")

	if bad.is_empty():
		print("test_living_world: OK")
		quit(0)
	else:
		for b in bad:
			printerr("FAIL: ", b)
		quit(1)
