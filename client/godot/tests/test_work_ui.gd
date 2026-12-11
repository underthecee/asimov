# Headless, no server:  godot --headless --path client/godot --script res://tests/test_work_ui.gd
# Make-work-real client UI (work_ui.gd, click_nav.gd, game_rules.gd, pockets_bar.gd, goods_table.gd):
# table-driven source parsing, hover labels, offer.work_at E-list items, timed work progress bar,
# tool durability (`view.wear`), worn-tool spent event floater/sound, and click-nav source picking.
extends SceneTree

const WorkUI := preload("res://scripts/work_ui.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Game := preload("res://scripts/game_rules.gd")
const ClickNav := preload("res://scripts/click_nav.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const Look := preload("res://scripts/game_look.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# 1. Source table from welcome.world.sources (table-driven, zero hardcoded kinds).
	var welcome := {"world": {
		"goods": [
			{"id": "wood", "label": "wood", "plural": "wood", "price": 2, "maker_role": "woodcutter", "use": "make", "user_roles": ["crafter"]},
			{"id": "hoe", "label": "hoe", "plural": "hoes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]},
			{"id": "axe", "label": "axe", "plural": "axes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["woodcutter"]},
		],
		"sources": [
			{"kind": "tree", "name": "timber tree", "label": "cut wood", "doing": "cutting wood", "room": 2, "stock": 4, "effort": 300},
			{"kind": "plot", "name": "field plot", "label": "work the plot", "doing": "working the plot", "room": 2, "effort": 300},
		],
	}}
	var tbl := WorkUI.from_welcome(welcome)
	var gt := GoodsTable.from_welcome(welcome)
	check(tbl.has("tree") and tbl.has("plot") and WorkUI.from_welcome({}).is_empty(), "from_welcome sources")
	check(WorkUI.source_name({"kind": "tree"}, tbl) == "Timber tree", "source_name")
	check(WorkUI.source_verb({"kind": "tree"}, tbl) == "Cut wood", "source_verb")
	check(WorkUI.source_doing("plot", tbl) == "Working the plot", "source_doing")
	check(WorkUI.source_name({"kind": "quarry_rock"}, tbl) == "Quarry rock", "unknown kind fallback")

	# 2. Hover labels (in reach, out of reach, empty, full).
	var tree := {"id": 7, "kind": "tree", "pos": [12, 8], "room": 2, "working": 0, "stock": 3}
	var empty_tree := {"id": 8, "kind": "tree", "pos": [14, 8], "room": 2, "working": 0, "stock": 0}
	var full_plot := {"id": 9, "kind": "plot", "pos": [5, 5], "room": 2, "working": 2}
	check(WorkUI.hover_label(tree, tbl, true) == "Click to cut wood · 3 left", "hover ready: " + WorkUI.hover_label(tree, tbl, true))
	check(WorkUI.hover_label(tree, tbl, false) == "Click to walk · Timber tree · 3 left", "hover walk: " + WorkUI.hover_label(tree, tbl, false))
	check(WorkUI.hover_label(empty_tree, tbl, false) == "Timber tree · empty", "hover empty")
	check(WorkUI.hover_label(full_plot, tbl, false) == "Field plot · full", "hover full")

	# 3. E-list offer_items and Game.items integration (works in --words-only too!).
	var v := {"tick": 60, "place": "woods", "asleep": false, "present": [], "food": 2, "coin": 5,
			"sources": [tree, full_plot],
			"offer": {"work_at": [7], "work": []},
			"work": {"source": 7, "kind": "tree", "progress": 150, "of": 300},
			"wear": {"hoe": 20, "axe": 80}}
	var witems := WorkUI.offer_items(v, tbl)
	check(witems.size() == 1 and witems[0]["action"] == "work_at" and int(witems[0]["source"]) == 7
			and "Cut wood" in witems[0]["label"] and "3 left" in witems[0]["label"], "offer_items: " + str(witems))
	var e_wo := Game.items(v, -1, {}, -1, {}, gt, false, tbl)
	check(e_wo.any(func(x): return str(x["action"]) == "work_at" and int(x.get("source", -1)) == 7),
			"words-only E list dropped work_at: " + str(e_wo))

	# 4. Timed work progress bar data (`view.work`).
	var prog := WorkUI.work_progress(v, tbl)
	check(int(prog["source"]) == 7 and is_equal_approx(float(prog["ratio"]), 0.5)
			and prog["label"] == "Cutting wood", "work_progress: " + str(prog))
	check(WorkUI.work_progress({}, tbl).is_empty(), "empty view had work_progress")

	# 5. Tool wear (`view.wear`), colour thresholds, and pockets_bar show_goods with wear.
	var wear := WorkUI.wear_items(v, gt)
	check(wear.size() == 2 and wear[0]["id"] == "hoe" and int(wear[0]["pct"]) == 20 and wear[0]["low"]
			and wear[1]["id"] == "axe" and int(wear[1]["pct"]) == 80 and not wear[1]["low"], "wear_items: " + str(wear))
	check(WorkUI.wear_color(20) == Look.BAD and WorkUI.wear_color(40) == Look.WARM and WorkUI.wear_color(80) == Look.GOOD,
			"wear_color thresholds")
	var pb := Pockets.new()
	pb.build()
	root.add_child(pb)
	pb.show_goods({"hoe": 1, "axe": 1}, gt, {"hoe": 20, "axe": 80})
	check(pb._goods.visible and pb._goods.get_child_count() == 2, "pockets wear badges not built")
	pb.free()

	# 6. Worn-out `spent` event (`on: "worn"`) describes, floats bad, and plays broken SFX.
	var worn_ev := {"kind": "spent", "actor": 1, "data": {"goods": {"hoe": 1}, "on": "worn", "source": 9}}
	check(GoodsTable.describe_event(worn_ev, 1, {}, gt) == "Wore out 1 hoe.", "worn describe: " + GoodsTable.describe_event(worn_ev, 1, {}, gt))
	var fl := GoodsTable.floater(worn_ev, 1, gt)
	check(fl.get("kind") == "bad" and "Hoe worn out" in str(fl.get("text", "")), "worn floater: " + str(fl))
	check(GoodsTable.sound_for(worn_ev, 1) == "broken", "worn sound: " + GoodsTable.sound_for(worn_ev, 1))

	# 7. ClickNav picks drawn sources, hovers them, and arrives beside them.
	var frame := {"lo": Vector2.ZERO, "k": 40.0, "origin": Vector2.ZERO, "feet": {}, "things": {}, "sources": {7: Vector2(500, 340)}}
	var picked := ClickNav.pick(Vector2(504, 342), frame, 1, [], [], Rect2(), [tree])
	check(picked["kind"] == "source" and int(picked["id"]) == 7 and picked["tile"] == Vector2i(12, 8), "pick source: " + str(picked))
	check(ClickNav.hover_label(picked, {}, [], [], [], [tree], tbl, [7]) == "Click to cut wood · 3 left", "click_nav hover source")
	var nav := ClickNav.new()
	nav.set_goal(picked, 0.0)
	check(nav.arrived(Vector2i(10, 8), [], []).is_empty(), "arrived too far from source")
	check(nav.arrived(Vector2i(11, 8), [], [])["kind"] == "source", "didn't arrive beside source")

	if bad.is_empty():
		print("work ui: ok (sources, hover, work_at E-list, work progress, tool wear, worn floater, click nav)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
