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
const LiveClient := preload("res://scripts/live_client.gd")
const Art := preload("res://scripts/art.gd")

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
	check(not e_wo.any(func(x): return str(x["action"]) == "work"),
			"E list duplicated generic work alongside work_at: " + str(e_wo))
	var v_no_src := {"tick": 60, "place": "woods", "asleep": false, "present": [], "food": 2, "coin": 5,
			"offer": {"work": []}}
	var e_no_src := Game.items(v_no_src, -1, {}, -1, {}, gt, false, tbl)
	check(e_no_src.any(func(x): return str(x["action"]) == "work"),
			"E list dropped generic work when no work_at was offered: " + str(e_no_src))

	# 4. Timed work progress bar data (`view.work`).
	var prog := WorkUI.work_progress(v, tbl)
	check(int(prog["source"]) == 7 and is_equal_approx(float(prog["ratio"]), 0.5)
			and prog["label"] == "Cutting wood", "work_progress: " + str(prog))
	check(WorkUI.work_progress({}, tbl).is_empty(), "empty view had work_progress")
	var stalled := v.duplicate()
	stalled.erase("work")
	var reasons := {"busy": "all sources occupied", "empty": "sources depleted", "full": "carry limit reached"}
	for reason in reasons:
		stalled["work_waiting"] = reason
		check(WorkUI.work_progress(stalled, tbl).is_empty(), "waiting showed a work bar: " + reason)
		check(reasons[reason] in Game.status_parts(stalled, {}, 144)["note"], "missing wait reason: " + reason)
	stalled["work"] = v["work"]
	check(WorkUI.work_progress(stalled, tbl).is_empty(), "old progress overrode the waiting state")
	var walking := v.duplicate()
	walking["route"] = {"to": "market"}
	check(WorkUI.work_progress(walking, tbl).is_empty(), "work bar during a walk")
	walking["route"] = null
	walking["activity"] = "visit"
	check(WorkUI.work_progress(walking, tbl).is_empty(), "work bar after stepping away")
	walking["work_waiting"] = "busy"
	check(Game.status_parts(walking, {}, 144)["note"] == "", "waiting note after stepping away")
	check(Game.status_parts(v, {}, 144)["note"] == "", "waiting note during active work")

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

	# 8. F1 regression: JSON.parse_string() yields float IDs (7.0, 4.0); work_at lookup, hover, draw_sources,
	# and click-to-work must match them cleanly against integer source IDs.
	var jv: Dictionary = JSON.parse_string(JSON.stringify(v))
	check(typeof(jv["offer"]["work_at"][0]) == TYPE_FLOAT, "JSON.parse_string should yield float IDs")
	var jw_ids := WorkUI.work_at_ids(jv)
	check(jw_ids == [7] and jw_ids.has(7), "work_at_ids didn't normalize JSON floats: " + str(jw_ids))
	check(WorkUI.has_id(jv["offer"]["work_at"], 7) and not WorkUI.has_id(jv["offer"]["work_at"], 9),
			"has_id failed on JSON float array")
	var jpicked := ClickNav.pick(Vector2(504, 342), frame, 1, [], [], Rect2(), jv["sources"])
	check(ClickNav.hover_label(jpicked, {}, [], [], [], jv["sources"], tbl, jv["offer"]["work_at"]) == "Click to cut wood · 3 left",
			"hover_label failed with raw JSON float work_at array")
	check(ClickNav.hover_label(jpicked, {}, [], [], [], jv["sources"], tbl, jw_ids) == "Click to cut wood · 3 left",
			"hover_label failed with normalized work_at_ids")

	# 9. F2 regression: in a --goods-split world (hoe/axe), offer.buy_goods is a Dictionary {maker_id: [goods]}.
	# LiveClient.menu() and Game.items() must NOT abort or drop give_food/give_coin, and JSON float buy_good IDs
	# must still expose each good the maker produces.
	var split_raw := """{
		"tick": 60, "place": "workshop", "asleep": false, "food": 3, "coin": 12, "food_price": 4,
		"present": [{"id": 4, "name": "Ari Kaor", "role": "crafter", "asleep": false}],
		"prices": {"hoe": 4, "axe": 4, "wood": 2},
		"sources": [{"id": 7, "kind": "tree", "pos": [12, 8], "room": 2, "working": 0, "stock": 3}],
		"offer": {
			"give_food": [4],
			"give_coin": [4],
			"buy_good": [4],
			"buy_goods": {"4": ["hoe", "axe"]},
			"work_at": [7],
			"offer": [4]
		}
	}"""
	var sv: Dictionary = JSON.parse_string(split_raw)
	var smenu := LiveClient.menu(sv)
	var smenu_acts := smenu.map(func(x): return str(x["action"]))
	check(smenu_acts.has("give_food") and smenu_acts.has("give_coin"),
			"F2: LiveClient.menu dropped give_food/give_coin in split world: " + str(smenu_acts))
	check(not smenu_acts.has("buy_goods") and not smenu_acts.has("work_at"),
			"F2: LiveClient.menu leaked non-person offer keys: " + str(smenu_acts))
	var se := Game.items(sv, 4, {4: "Ari Kaor"}, 4, {4: "crafter"}, gt, true, tbl)
	var se_acts := se.map(func(x): return str(x["action"]))
	check(se_acts.has("give_food") and se_acts.has("give_coin"),
			"F2: Game.items dropped give_food/give_coin in split world: " + str(se))
	var buys := se.filter(func(x): return str(x["action"]) == "buy_good")
	check(buys.size() == 2 and buys[0].get("good") == "hoe" and buys[1].get("good") == "axe"
			and "Buy 1 hoe from Ari Kaor · 4 coin" == buys[0]["label"]
			and "Buy 1 axe from Ari Kaor · 4 coin" == buys[1]["label"],
			"F2: split-world buy_goods items: " + str(buys))
	check(se_acts.has("work_at"), "F2: Game.items dropped work_at in split world: " + str(se))

	# 10. Client Track 1: sources drawn as their pictures (sources.png), by the words in their kind, name or place;
	# stock as pixel pips; spent ones dim; a golden ring when they can be worked, lit under the pointer.
	check(Art.source_frame("tree") == 1 and Art.source_frame("plot") == 0 and Art.source_frame("forge") == 2
			and Art.source_frame("market") == 3 and Art.source_frame("quarry_rock") == 3, "Art.source_frame mapping")
	check(WorkUI.source_art(tree, tbl) == "woods" and WorkUI.source_art(full_plot, tbl) == "field", "source_art for the engine's kinds")
	var odd_tbl := {"quarry": {"kind": "quarry", "name": "stone pile", "place": "workshop"}, "mystery": {"kind": "mystery"},
			"log_pile": {"kind": "log_pile", "name": "log pile", "place": "market"}}
	check(WorkUI.source_art({"kind": "quarry"}, odd_tbl) == "workshop" and WorkUI.source_art({"kind": "mystery"}, odd_tbl) == "market"
			and WorkUI.source_art({"kind": "mystery", "place": "field"}, odd_tbl) == "field"
			and WorkUI.source_art({"kind": "log_pile"}, odd_tbl) == "woods", "source_art doesn't read the name, then the place")
	var st_tree := WorkUI.source_state(tree, tbl, [7], -1)
	check(st_tree["art"] == "woods" and is_equal_approx(float(st_tree["frac"]), 0.75) and st_tree["ready"] and st_tree["highlighted"]
			and not st_tree["empty"] and not st_tree["hovered"] and not st_tree["lit"], "source_state ready: " + str(st_tree))
	var st_hover := WorkUI.source_state(tree, tbl, [], -1, 7)
	check(st_hover["hovered"] and st_hover["lit"] and not st_hover["ready"] and not st_hover["highlighted"], "source_state hovered: " + str(st_hover))
	var st_empty := WorkUI.source_state(empty_tree, tbl, [8], -1, 8)
	check(st_empty["empty"] and float(st_empty["frac"]) == 0.0 and not st_empty["ready"] and st_empty["hovered"], "source_state depleted: " + str(st_empty))
	var st_plot := WorkUI.source_state(full_plot, tbl, [], 9)
	check(st_plot["art"] == "field" and float(st_plot["frac"]) == 1.0 and not st_plot["stock"]["has"] and st_plot["active"] and st_plot["lit"]
			and st_plot["highlighted"], "source_state active plot: " + str(st_plot))
	var dim := Art.source_look(float(st_empty["frac"]), 2.0, false, true)
	check(dim["spent"] and dim["breath"] == 0.0 and (dim["tint"] as Color).v < 0.8 and dim["ring"] == 1.0, "a hovered spent source: " + str(dim))
	check(Art.source_look(0.75, 2.0, true)["ring"] >= 0.68 and Art.source_look(0.75, 2.0, false)["ring"] == 0.0, "the ready ring")
	var pips := {[3, 4]: Vector2i(3, 4), [0, 4]: Vector2i(0, 4), [10, 20]: Vector2i(3, 6), [1, 20]: Vector2i(1, 6), [20, 20]: Vector2i(6, 6), [0, 20]: Vector2i(0, 6)}
	for lc in pips:
		var pf := WorkUI.pip_fill({"has": true, "left": lc[0], "cap": lc[1]})
		check(pf == pips[lc], "pip_fill(%s) is %s, not %s" % [lc, pf, pips[lc]])
	check(WorkUI.pip_fill(WorkUI.stock_of(full_plot, tbl)) == Vector2i.ZERO, "a plot without a stock has pips")
	check(WorkUI.stock_of({"kind": "tree", "stock": 9}, tbl)["cap"] == 9, "stock_of's cap is under what's left")
	var k := 40.0
	var to_screen := func(p: Vector2) -> Vector2: return p * k
	var srcs := [tree, empty_tree, full_plot, {"id": 11, "kind": "tree"}, "junk"]
	var sprites := WorkUI.source_sprites(srcs, tbl, [7], 9, to_screen, k, 1.0, 8)
	var sprites_ok := sprites.size() == 3
	for e in sprites:
		sprites_ok = sprites_ok and e.has_all(["id", "at", "y", "rect", "draw"]) and e["draw"] is Callable \
				and is_equal_approx(float(e["y"]), (e["at"] as Vector2).y + k * 0.3)
	check(sprites_ok, "source_sprites: " + str(sprites))
	var drawn := {}
	var canvas := Node2D.new()
	canvas.draw.connect(func():
		drawn["hover"] = WorkUI.draw_sources(canvas, srcs, tbl, [7], 9, to_screen, k, k * 0.9, 1.5, 8)
		drawn["plain"] = WorkUI.draw_sources(canvas, jv["sources"], tbl, jw_ids, -1, to_screen, k, k * 0.9, 1.5)  # the old call, JSON floats
		WorkUI.draw_stock(canvas, Vector2(50, 50), WorkUI.stock_of(tree, tbl), k)
		WorkUI.draw_stock(canvas, Vector2(50, 90), {"has": false}, k))
	root.add_child(canvas)
	await process_frame
	await process_frame
	var want := {7: Vector2(12.5, 8.5) * k, 8: Vector2(14.5, 8.5) * k, 9: Vector2(5.5, 5.5) * k}
	check(drawn.get("hover") == want, "draw_sources' screen spots: %s" % [drawn.get("hover")])
	check(drawn.get("plain") == {7: Vector2(12.5, 8.5) * k, 9: Vector2(5.5, 5.5) * k}, "draw_sources with JSON floats: %s" % [drawn.get("plain")])
	var hit := ClickNav.pick(want[7] + Vector2(0, -k * 0.3), {"lo": Vector2.ZERO, "k": k, "origin": Vector2.ZERO, "feet": {}, "things": {},
			"sources": drawn.get("hover", {})}, 1, [], [], Rect2(), srcs.slice(0, 4))
	check(hit["kind"] == "source" and int(hit["id"]) == 7, "a click on a drawn source's picture misses it: " + str(hit))
	canvas.free()

	if bad.is_empty():
		print("work ui: ok (sources, hover, work_at E-list, work progress, tool wear, worn floater, click nav, JSON floats, split goods, "
				+ "source pictures, stock pips, spent and hovered sources)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
