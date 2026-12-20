# Headless, no server:  godot --headless --path client/godot --script res://tests/test_click_nav.gd
# Click-to-play (click_nav.gd; Lane 4 slice C): what a click is on (you, someone, a thing, the ground) from where the
# map drew them, the way a click walks (x first, then y, as the engine's route_pos), when it has arrived, and the
# browser's first press, which only gives the page the keys.
# Lane 7 slice B: the goods stall as something to click (after people and things), arriving at it as soon as you stand
# at the market, and the words by the pointer that say what a click would do.
# 2026-12-19: the notice board at the plaza the same way (after the stall; map_view.notice_board_rect, drawn while the
# view reads the chest), arrived at as soon as the view reads it or beside it. A click is the act: there is no list.
# 2026-12-20, Stardew's grammar: the pill says the act a click does from afar too ("Click to walk & talk · Cy Moss",
# "Click to cut wood"), and Space's pick of the one best thing in reach (nearby_target): work offered here before a
# thing beside you, the goods stall's page, the notice board's, and whoever nearest can hear you; else nothing.
extends SceneTree

const ClickNav := preload("res://scripts/click_nav.gd")
const MapView := preload("res://scripts/map_view.gd")
const VerbWords := preload("res://scripts/verb_words.gd")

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

	# the goods stall: under people and things, over the ground; arrived at as soon as you stand at the market
	var stall := Rect2(Vector2(80, 60), Vector2(120, 120))
	p = ClickNav.pick(Vector2(190, 70), frame, 1, [4, 5], things, stall)
	check(p["kind"] == "goods_stall" and p["id"] == -1 and p["tile"] == ClickNav.tile_at(stall.get_center(), frame), "a click on the goods stall: %s" % [p])
	p = ClickNav.pick(Vector2(105, 95), frame, 1, [4, 5], things, stall)
	check(p["kind"] == "thing" and p["id"] == 30, "a thing before the stall: %s" % [p])
	p = ClickNav.pick(Vector2(220, 200), frame, 1, [4, 5], things, Rect2(Vector2(150, 150), Vector2(200, 100)))
	check(p["kind"] == "self", "you before the stall: %s" % [p])
	p = ClickNav.pick(Vector2(300, 205), frame, 1, [4, 5], things, Rect2(Vector2(150, 150), Vector2(200, 100)))
	check(p["kind"] == "person" and p["id"] == 5, "someone before the stall: %s" % [p])
	p = ClickNav.pick(Vector2(500, 60), frame, 1, [4, 5], things, stall)
	check(p["kind"] == "ground", "the ground beside the stall: %s" % [p])
	check(ClickNav.pick(Vector2(190, 70), frame, 1, [], things)["kind"] == "ground", "a stall in a world without one")
	nav.set_goal({"kind": "goods_stall", "id": -1, "tile": Vector2i(8, 0)})
	check(nav.active() and nav.step_dir(Vector2i(0, 0)) == Vector2i(1, 0), "walking to the stall")
	check(nav.arrived(Vector2i(0, 0), [], []).is_empty(), "at the stall from afar")
	check(nav.arrived(Vector2i(3, 0), [], [], true)["kind"] == "goods_stall", "at the market, not at the stall")
	check(nav.arrived(Vector2i(7, 0), [], [])["kind"] == "goods_stall", "beside the stall")
	nav.cancel()

	# the notice board: under people, things, work sources and the stall, over the ground; arrived at as soon as the
	# view reads the chest (at the plaza: `at_board`), or beside it
	var board := Rect2(Vector2(400, 120), Vector2(60, 64))
	p = ClickNav.pick(Vector2(430, 150), frame, 1, [4, 5], things, stall, [], board)
	check(p["kind"] == "notice_board" and p["id"] == -1 and p["tile"] == ClickNav.tile_at(board.get_center(), frame),
			"a click on the notice board: %s" % [p])
	p = ClickNav.pick(Vector2(300, 230), frame, 1, [4, 5], things, Rect2(), [], Rect2(Vector2(280, 200), Vector2(60, 64)))
	check(p["kind"] == "person" and p["id"] == 5, "someone before the board: %s" % [p])
	p = ClickNav.pick(Vector2(105, 95), frame, 1, [4, 5], things, Rect2(), [], Rect2(Vector2(80, 60), Vector2(60, 64)))
	check(p["kind"] == "thing" and p["id"] == 30, "a thing before the board: %s" % [p])
	var framed := frame.duplicate()
	framed["sources"] = {9: Vector2(430, 180)}
	p = ClickNav.pick(Vector2(430, 178), framed, 1, [4, 5], things, Rect2(), [{"id": 9, "kind": "plot", "pos": [20, 14]}], board)
	check(p["kind"] == "source" and p["id"] == 9, "a plot before the board: %s" % [p])
	p = ClickNav.pick(Vector2(430, 150), frame, 1, [4, 5], things, board, [], board)
	check(p["kind"] == "goods_stall", "the stall before the board: %s" % [p])
	p = ClickNav.pick(Vector2(500, 60), frame, 1, [4, 5], things, stall, [], board)
	check(p["kind"] == "ground", "the ground beside the board: %s" % [p])
	check(ClickNav.pick(Vector2(430, 150), frame, 1, [], things)["kind"] == "ground", "a board away from the plaza")
	nav.set_goal({"kind": "notice_board", "id": -1, "tile": Vector2i(8, 0)})
	check(nav.active() and nav.step_dir(Vector2i(0, 0)) == Vector2i(1, 0), "walking to the board")
	check(nav.arrived(Vector2i(0, 0), [], []).is_empty(), "at the board from afar")
	check(nav.arrived(Vector2i(3, 0), [], [], false, true)["kind"] == "notice_board", "the chest read, not at the board")
	check(nav.arrived(Vector2i(3, 0), [], [], true, false).is_empty(), "at the market is at the board")
	check(nav.arrived(Vector2i(7, 0), [], [])["kind"] == "notice_board", "beside the board")
	nav.cancel()
	# where the map draws it: at the top of the plaza, a tile and a half wide and 1.6 tall, its foot 2 tiles in
	var to_screen := func(t: Vector2) -> Vector2: return (t - Vector2(10, 10)) * 40.0
	var br := MapView.notice_board_rect({"plaza": {"rect": [0, 0, 10, 8]}}, to_screen, 40.0)
	check(br.is_equal_approx(Rect2(Vector2(-230, -384), Vector2(60, 64))), "the board's rect: %s" % [br])
	var small := MapView.notice_board_rect({"plaza": {"rect": [0, 0, 4, 4]}}, to_screen, 40.0)
	check(small.is_equal_approx(Rect2(Vector2(-344, -424), Vector2(48, 64))), "a small plaza's board: %s" % [small])
	check(MapView.notice_board_rect({}, to_screen, 40.0) == Rect2() and MapView.notice_board_rect({"plaza": {"rect": [0, 0]}}, to_screen, 40.0) == Rect2(),
			"a board with no plaza")

	# what a click would do, by the pointer
	var names := {4: "Ari Kaor", 5: "Bo Lin", 6: "Cy Moss"}
	var tl := [{"id": 30, "kind": "berries", "pos": [1, 1]}, {"id": 31, "kind": "bench", "pos": [2, 1]}, {"id": 32, "kind": "kite_new", "pos": [3, 1]}]
	check(ClickNav.hover_label({"kind": "person", "id": 4}, names, [4], [], tl) == "Click to talk · Ari Kaor", "hover on a hearer")
	check(ClickNav.hover_label({"kind": "person", "id": 5}, names, [4], [5], tl) == "Click to call · Bo Lin", "hover on a passer")
	check(ClickNav.hover_label({"kind": "person", "id": 6}, names, [4], [5], tl) == "Click to walk & talk · Cy Moss", "hover on someone far: %s"
			% ClickNav.hover_label({"kind": "person", "id": 6}, names, [4], [5], tl))
	for who in [4, 5, 6]:
		check(not ClickNav.hover_label({"kind": "person", "id": who}, names, [4], [5], tl).contains("walk over"), "a pill says 'walk over'")
	check(ClickNav.hover_label({"kind": "thing", "id": 30}, names, [], [], tl) == "Click to use · Berry bush", "hover on berries: %s"
			% ClickNav.hover_label({"kind": "thing", "id": 30}, names, [], [], tl))
	check(ClickNav.hover_label({"kind": "thing", "id": 31}, names, [], [], tl) == "Click to use · Your bench", "hover on a bench")
	check(ClickNav.hover_label({"kind": "thing", "id": 32}, names, [], [], tl) == "Click to use · Kite new", "hover on a new kind")
	# playtest P2-5: your bed says what a click on it does, rest (VerbWords.THING_USE's "Rest in your bed"), not "use"
	var beds := tl + [{"id": 33, "kind": "bed", "pos": [4, 1]}]
	var bed_hover := ClickNav.hover_label({"kind": "thing", "id": 33}, names, [], [], beds)
	check(bed_hover == "Click to rest · Your bed" and VerbWords.THING_USE.get("bed", "") == "Rest in your bed", "hover on your bed: %s" % bed_hover)
	check(ClickNav.hover_label({"kind": "thing", "id": 31}, names, [], [], beds) == "Click to use · Your bench", "a bed changed the bench's hover")
	check(ClickNav.hover_label({"kind": "goods_stall", "id": -1}, names, [], [], tl) == "Click to trade · Goods stall", "hover on the stall")
	check(ClickNav.hover_label({"kind": "notice_board", "id": -1}, names, [], [], tl) == "Click to read · Notice board", "hover on the board")
	for none in [{"kind": "self", "id": 1}, {"kind": "ground", "id": -1}, {}]:
		check(ClickNav.hover_label(none, names, [4], [5], tl) == "", "hover words for %s" % [none])
	# a work source from afar: the act the click walks there to do, never "Click to walk"; full or empty as it is
	var src_tbl := {"tree": {"label": "cut wood", "name": "timber tree", "job": "woodcutter", "room": 2}}
	var far_tree := [{"id": 50, "kind": "tree", "pos": [9, 9], "stock": 3, "room": 2, "working": 0}]
	var far_says := ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, far_tree, src_tbl, [])
	check(far_says.begins_with("Click to cut wood") and not far_says.contains("walk"), "hover on a far tree: %s" % far_says)
	var full_tree := [{"id": 50, "kind": "tree", "pos": [9, 9], "stock": 3, "room": 2, "working": 2}]
	check(ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "crafter").ends_with("· full")
			and ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "woodcutter").begins_with("Click to cut wood")
			and ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "crafter", 50).begins_with("Click to cut wood"),
			"a full tree's pill, as its click: someone else's trade %s, yours %s, your work's %s" % [
				ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "crafter"),
				ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "woodcutter"),
				ClickNav.hover_label({"kind": "source", "id": 50}, names, [], [], tl, full_tree, src_tbl, [], "crafter", 50)])

	# Space (2026-12-20): the one best thing in reach, in its order, nearest first; nothing when nothing is in reach
	var here := {"pos": [10, 10], "present": [{"id": 4, "pos": [13, 10]}, {"id": 5, "pos": [11, 10]}], "seen": [{"id": 6, "pos": [10, 11]}]}
	var srcs := [{"id": 40, "kind": "plot", "pos": [10, 13]}, {"id": 41, "kind": "plot", "pos": [10, 11]}]
	var near_things := [{"id": 30, "kind": "flower", "pos": [11, 11], "reach": true}, {"id": 31, "kind": "bench", "pos": [10, 11], "reach": true},
			{"id": 32, "kind": "kite", "pos": [10, 10], "reach": false}]
	check(ClickNav.nearby_target(here, [4, 5], near_things, srcs, [40, 41], true, true) == {"kind": "source", "id": 41}, "Space: the nearer plot first: %s"
			% [ClickNav.nearby_target(here, [4, 5], near_things, srcs, [40, 41], true, true)])
	check(ClickNav.nearby_target(here, [4, 5], near_things, srcs, [40.0], true, true) == {"kind": "source", "id": 40}, "Space: JSON's float ids")
	var at_work: Dictionary = here.merged({"work": {"source": 41, "kind": "plot", "progress": 3, "of": 300}})
	check(ClickNav.nearby_target(at_work, [4, 5], near_things, srcs, [41], true, true) == {"kind": "thing", "id": 31},
			"Space: the plot your work holds again: %s" % [ClickNav.nearby_target(at_work, [4, 5], near_things, srcs, [41], true, true)])
	check(ClickNav.nearby_target(here, [4, 5], near_things, srcs, [], true, true) == {"kind": "thing", "id": 31}, "Space: the nearer thing in reach")
	check(ClickNav.nearby_target(here, [4, 5], [near_things[2]], srcs, [], true, true) == {"kind": "goods_stall", "id": -1}, "Space: a thing out of reach")
	check(ClickNav.nearby_target(here, [4, 5], [], srcs, [], false, true) == {"kind": "notice_board", "id": -1}, "Space: the board")
	check(ClickNav.nearby_target(here, [4, 5, 6], [], srcs, [], false, false) == {"kind": "person", "id": 5}, "Space: the nearest hearer: %s"
			% [ClickNav.nearby_target(here, [4, 5, 6], [], srcs, [], false, false)])
	check(ClickNav.nearby_target(here, [6, 4], [], [], [], false, false) == {"kind": "person", "id": 6}, "Space: one seen walking by, beside you")
	var tie := {"pos": [10, 10], "present": [{"id": 8, "pos": [11, 10]}, {"id": 7, "pos": [9, 10]}]}
	check(ClickNav.nearby_target(tie, [8, 7], [], [], [], false, false) == {"kind": "person", "id": 7}, "Space: a tie goes to the lower id")
	check(ClickNav.nearby_target({"pos": [10, 10], "present": []}, [9], [], [], [], false, false) == {"kind": "person", "id": 9},
			"Space: a hearer with no tile known (in reach, not drawn)")
	check(ClickNav.nearby_target(here, [], [], srcs, [], false, false).is_empty() and ClickNav.nearby_target({}, [], [], [], [], false, false).is_empty(),
			"Space with nothing in reach picked something")

	# a browser's first press only gives the page the keys; a desktop's walks
	var web := ClickNav.new()
	check(web.consume_web_focus(true) and not web.consume_web_focus(true) and not web.consume_web_focus(true), "the browser's presses")
	var desk := ClickNav.new()
	check(not desk.consume_web_focus(false) and desk.consume_web_focus(true), "a desktop press was swallowed")
	# P0-1: the opening vignette put away (by a key or its button) already gave the page the keys: the first map
	# click after it walks
	var after_intro := ClickNav.new()
	after_intro.mark_web_focused()
	check(not after_intro.consume_web_focus(true) and not after_intro.consume_web_focus(true),
			"the first press after the vignette was put away was swallowed")
	var desk_intro := ClickNav.new()
	desk_intro.mark_web_focused()
	check(not desk_intro.consume_web_focus(false), "a desktop press after the vignette was swallowed")

	if bad.is_empty():
		print("click nav: ok (you, someone, a thing, the goods stall, the notice board, the ground; x then y; arriving beside"
				+ " them, at the market or where the chest is read; the board's rect;"
				+ " the words by the pointer, your bed's 'Click to rest', a far villager's 'walk & talk', a far source's act;"
				+ " Space's pick in reach, its order, nearest and ties; the browser's first press, and none swallowed after the vignette)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
