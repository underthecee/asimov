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
const Words := preload("res://scripts/inhabit_ui.gd")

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

	# 10. §1.5 #2: a source that can't be worked says why, in the hover pill's words: the client's own check (what
	# the view shows, in the engine's order) and the engine's refusal (a work_at receipt's reason), plainly
	var at := {"tick": 60, "pos": [11, 8], "asleep": false}
	check(WorkUI.cant_reason({}, at) == "nothing there", "a source gone: " + WorkUI.cant_reason({}, at))
	check(WorkUI.cant_reason(tree, at.merged({"asleep": true}, true)) == "asleep", "asleep")
	check(WorkUI.cant_reason(tree, at.merged({"pos": [9, 8]}, true)) == "not in reach", "three tiles off")
	check(WorkUI.cant_reason(tree, at.merged({"pos": [11, 7]}, true)) == "all you can carry", "a diagonal is in reach (worldmap.REACH)")
	check(WorkUI.cant_reason(empty_tree, at.merged({"pos": [13, 8]}, true)) == "nothing left", "empty")
	check(WorkUI.cant_reason(full_plot, at.merged({"pos": [5, 6]}, true)) == "no room", "full")
	check(WorkUI.refusal_line(empty_tree, tbl, "nothing left") == "Can't cut wood: it's empty, with nothing left to work.",
			"empty, in words: " + WorkUI.refusal_line(empty_tree, tbl, "nothing left"))
	check(WorkUI.refusal_line(full_plot, tbl, "no room") == "Can't work the plot: it's full, with no room for another worker.",
			"full, in words: " + WorkUI.refusal_line(full_plot, tbl, "no room"))
	check(WorkUI.refusal_line(tree, tbl, "not in reach") == "Can't cut wood: it's too far, so walk up beside it first.", "too far, in words")
	check(WorkUI.refusal_line(tree, tbl, "all you can carry") == "Can't cut wood: you already carry all you can of what it gives.",
			"a full pack, in words")
	check(WorkUI.refusal_line({}, tbl, "nothing there") == "Can't work there: it isn't there any more.", "gone, in words")
	check(WorkUI.refusal_line(tree, tbl, "not offered") == "Can't cut wood: it can't be worked right now.", "not offered, in words")
	check(WorkUI.refusal_line(tree, tbl, "asleep") == "Can't cut wood: you're asleep.", "asleep, in words")
	# the engine's refusal in the feed and the chat: the source's kind from the receipt, its words from the table in play
	WorkUI.current = tbl
	var me := {"id": 1, "name": "Anis Kaorri"}
	var no := {"id": 900, "tick": 60, "kind": "receipt", "actor": 1, "origin": "player",
			"data": {"action": "work_at", "ok": false, "why": "no room", "source": 9, "kind": "plot"}}
	var said := Words.describe(no, me, {})
	check(said.contains("Can't work the plot: it's full, with no room for another worker."), "the receipt's words: " + said)
	no["data"] = {"action": "work_at", "ok": false, "why": "nothing there", "source": 99}
	said = Words.describe(no, me, {})
	check(said.contains("Can't work there: it isn't there any more."), "a gone source's receipt: " + said)
	WorkUI.current = {}

	# 11. §1.5 #3: the source a click on the deck's work row means, in sight: of the kind your trade works at the
	# task's place (the table's job and place; none for the market's trade task), one you can start on now first,
	# then one with stock and room, then the nearest, then the lower id
	var jobs := WorkUI.from_welcome({"world": {"sources": [
		{"kind": "tree", "name": "timber tree", "label": "cut wood", "job": "woodcutter", "place": "woods", "room": 2, "stock": 4},
		{"kind": "plot", "name": "field plot", "label": "work the plot", "job": "farmer", "place": "field", "room": 2}]}})
	var wood := {"place": "woods", "pos": [10, 10], "sources": [
		{"id": 4.0, "kind": "tree", "pos": [10.0, 14.0], "stock": 3, "room": 2, "working": 0},  # open, 4 off
		{"id": 5.0, "kind": "tree", "pos": [11.0, 10.0], "stock": 0, "room": 2, "working": 0},  # empty, beside you
		{"id": 6.0, "kind": "tree", "pos": [10.0, 12.0], "stock": 2, "room": 1, "working": 1},  # full, 2 off
		{"id": 7.0, "kind": "tree", "pos": [13.0, 10.0], "stock": 2, "room": 2, "working": 1},  # open, 3 off
		{"id": 8.0, "kind": "plot", "pos": [10.0, 11.0], "room": 2, "working": 0}]}  # a farmer's, beside you
	var here := Vector2(10, 10)
	var pick := func(v: Dictionary, role: String, place: String) -> int:
		return int(WorkUI.task_source(v, jobs, role, place, here).get("id", -1))
	check(pick.call(wood, "woodcutter", "woods") == 7, "the nearest tree with stock and room: %d" % pick.call(wood, "woodcutter", "woods"))
	check(pick.call(wood.merged({"offer": {"work_at": [4.0]}}, true), "woodcutter", "woods") == 4, "one you can start on now comes first")
	check(pick.call(wood, "farmer", "field") == 8, "a farmer's plot")
	check(pick.call(wood, "woodcutter", "field") == -1 and pick.call(wood, "crafter", "market") == -1,
			"a source for a task elsewhere, or for the market's trade task")
	check(WorkUI.task_source(wood, tbl, "woodcutter", "woods", here).is_empty(), "a table with no job or place picked a source")
	var shut := wood.merged({"sources": [wood["sources"][2], wood["sources"][1]]}, true)
	check(pick.call(shut, "woodcutter", "woods") == 5, "none open: the nearest, so the walk ends where it says why")
	var tie := wood.merged({"sources": [{"id": 9, "kind": "tree", "pos": [12, 10], "stock": 1},
			{"id": 3, "kind": "tree", "pos": [8, 10], "stock": 1}]}, true)
	check(pick.call(tie, "woodcutter", "woods") == 3, "as near: the lower id")
	check(pick.call({"place": "woods"}, "woodcutter", "woods") == -1, "nothing in sight")

	_work_for(gt)

	if bad.is_empty():
		print("work ui: ok (sources, hover, work_at E-list, work progress, tool wear, worn floater, click nav, JSON floats, split goods, "
				+ "source pictures, stock pips, spent and hovered sources, why a source can't be worked, the work row's source, "
				+ "Engine 157's work for someone: its E-list items, their order and cap, the feed's lines)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _work_for(gt) -> void:
	# 12. Engine 157 (P1-1): at a field plot (a source whose table row names no good) the view offers whom its work may
	# be for (`offer.work_for`, sorted ids: family and those met face to face). The E list keeps its own work_at items,
	# exactly as before and first, then up to 3 "Work the field for NAME" items on the first such source offered: kin
	# in `view.kin`'s order, then those here nearest first; an id the view gives no name for is left out.
	# The source table as the engine's welcome sends it (inhabitant.welcome): a tree's row names the good it gives.
	var tbl := WorkUI.from_welcome({"world": {"sources": [
		{"kind": "plot", "name": "the field plot", "label": "Work this plot", "doing": "working the plot", "job": "farmer",
			"place": "field", "per": 1, "room": 2, "effort": 300},
		{"kind": "tree", "name": "the tree", "label": "Cut wood from this tree", "doing": "cutting wood", "job": "woodcutter",
			"place": "woods", "per": 1, "room": 2, "effort": 300, "good": "wood", "gives": 2, "stock": 20, "regrow": 12}]}})
	var tree := {"id": 7, "kind": "tree", "pos": [11, 10], "room": 2, "working": 0, "stock": 3}
	var plot := {"id": 3, "kind": "plot", "pos": [10, 11], "room": 2, "working": 0}
	var plot2 := {"id": 4, "kind": "plot", "pos": [9, 10], "room": 2, "working": 0}
	var field := {"tick": 60, "place": "field", "pos": [10, 10], "asleep": false, "food": 2, "coin": 5,
			"kin": [{"id": 9, "name": "Ana Kaor", "home": "home_2"}, {"id": 5, "name": "Rodelu Kaor", "home": "home_2"},
				{"id": 21, "name": "Tui Kaor", "home": "home_2"}],
			"present": [{"id": 12, "name": "Mere Tane", "role": "farmer", "kin": false, "pos": [13, 10]},
				{"id": 6, "name": "Hemi Ora", "role": "farmer", "kin": false, "pos": [11, 10]},
				{"id": 9, "name": "Ana Kaor", "role": "farmer", "kin": true, "pos": [10, 11]},
				{"id": 2, "name": "Wiremu Ora", "role": "woodcutter", "kin": false, "pos": [10, 12]}],
			"sources": [tree, plot, plot2],
			"offer": {"work_at": [7, 3, 4], "work": []}}
	var e156 := WorkUI.offer_items(field, tbl)
	var main_items := [{"label": "Cut wood from this tree (3 left)", "action": "work_at", "target": -1, "source": 7},
			{"label": "Work this plot", "action": "work_at", "target": -1, "source": 3},
			{"label": "Work this plot", "action": "work_at", "target": -1, "source": 4}]
	check(e156 == main_items and WorkUI.offer_items(field, tbl, true) == main_items,
			"offer_items without work_for isn't main's: %s" % [e156])
	check(WorkUI.offer_items(field.merged({"offer": {"work_at": [7, 3, 4], "work_for": []}}, true), tbl) == main_items
			and WorkUI.offer_items(field.merged({"offer": {"work_at": [7, 3, 4], "work_for": []}}, true), tbl, true) == main_items,
			"an empty work_for added items")
	check(WorkUI.work_for_items(field, tbl).is_empty() and WorkUI.work_for_people(field).is_empty() and WorkUI.work_for_ids(field).is_empty(),
			"E156: work for someone without the offer")

	# kin first in view.kin's order (9 before 5, not by id), then those here nearest first; Tui (21) is kin but not
	# offered; 30 is offered but the view names nobody by it; Ana (9) is kin and here: once, as kin; cut at 3
	var v := field.merged({"offer": {"work_at": [7, 3, 4], "work_for": [2, 5, 6, 9, 12, 30], "work": []}}, true)
	var who := WorkUI.work_for_people(v)
	check(who.map(func(p): return p["id"]) == [9, 5, 6], "kin first, then the nearest, three at most: %s" % [who])
	check(who.map(func(p): return p["name"]) == ["Ana Kaor", "Rodelu Kaor", "Hemi Ora"], "the names: %s" % [who])
	check(WorkUI.offer_items(v, tbl) == main_items,
			"default include_for=false keeps main's list even with offer.work_for: %s" % [WorkUI.offer_items(v, tbl)])
	var items := WorkUI.offer_items(v, tbl, true)
	check(items.size() == 6 and items.slice(0, 3) == main_items, "the E list's own items moved: %s" % [items])
	var want := [{"label": "Work the field for Ana Kaor", "action": "work_at", "target": -1, "source": 3, "for": 9},
			{"label": "Work the field for Rodelu Kaor", "action": "work_at", "target": -1, "source": 3, "for": 5},
			{"label": "Work the field for Hemi Ora", "action": "work_at", "target": -1, "source": 3, "for": 6}]
	check(items.slice(3) == want, "the work-for items (on the first field plot offered, 3): %s" % [items.slice(3)])
	check(WorkUI.work_for_items(v, tbl) == want, "work_for_items isn't offer_items' tail")
	check(items.all(func(it): return not str(it["label"]).contains("gave") and it.has("target")), "an item without a target, or one that gives")

	# without the kin, those here by distance: Hemi (6) and Ana (9) a tile off (the lower id first), Wiremu (2) two
	# off; Mere (12), three off, is cut. No pos to measure from: by id
	var strangers := v.merged({"kin": []}, true)
	check(WorkUI.work_for_people(strangers).map(func(p): return p["id"]) == [6, 9, 2], "by distance: %s" % [WorkUI.work_for_people(strangers)])
	var tied := strangers.merged({"present": [{"id": 12, "name": "Mere Tane", "pos": [11, 11]}, {"id": 6, "name": "Hemi Ora", "pos": [9, 9]},
			{"id": 2, "name": "Wiremu Ora", "pos": [11, 9]}]}, true)
	check(WorkUI.work_for_people(tied).map(func(p): return p["id"]) == [2, 6, 12], "the same distance: by id: %s" % [WorkUI.work_for_people(tied)])
	var lost := strangers.duplicate(true)
	lost.erase("pos")
	check(WorkUI.work_for_people(lost).map(func(p): return p["id"]) == [2, 6, 9], "no pos: by id: %s" % [WorkUI.work_for_people(lost)])
	var unplaced := strangers.merged({"present": [{"id": 12, "name": "Mere Tane", "pos": [13, 10]}, {"id": 6, "name": "Hemi Ora"},
			{"id": 2, "name": "Wiremu Ora", "pos": "here"}]}, true)
	check(WorkUI.work_for_people(unplaced).map(func(p): return p["id"]) == [12, 2, 6], "one with no tile goes last: %s" % [WorkUI.work_for_people(unplaced)])

	# each once: an id offered twice, or here twice, or kin and here; a name the view doesn't give is left out
	var twice := field.merged({"kin": [{"id": 5, "name": "Rodelu Kaor"}, {"id": 5, "name": "Rodelu Kaor"}, {"id": 8, "home": "home_2"},
				{"id": 11, "name": null}, "junk", {"name": "No Id"}],
			"present": [{"id": 6, "name": "Hemi Ora", "pos": [11, 10]}, {"id": 6, "name": "Hemi Ora", "pos": [11, 10]},
				{"id": 5, "name": "Rodelu Kaor", "pos": [10, 11]}, {"id": 30}],
			"offer": {"work_at": [3], "work_for": [6, 5, 5, 8, 11, 30, "x", -1, null]}}, true)
	var once := WorkUI.offer_items(twice, tbl, true)
	check(once.map(func(it): return it.get("for", -1)) == [-1, 5, 6], "each once, only those named: %s" % [once])
	check(WorkUI.work_for_ids(twice) == [6, 5, 8, 11, 30], "work_for_ids: %s" % [WorkUI.work_for_ids(twice)])

	# only a source that yields food: a tree (its row names wood) gets none; a kind the table doesn't know gets none;
	# no work_at offered at all: no items (the engine offers work_for only with one)
	var trees := v.merged({"offer": {"work_at": [7], "work_for": [5, 6]}}, true)
	check(WorkUI.offer_items(trees, tbl, true).map(func(it): return it.has("for")) == [false], "a tree got work-for items: %s" % [WorkUI.offer_items(trees, tbl, true)])
	check(not WorkUI.gives_food(tree, tbl) and WorkUI.gives_food(plot, tbl) and not WorkUI.gives_food({"kind": "quarry"}, tbl)
			and not WorkUI.gives_food(plot, {}) and not WorkUI.gives_food({}, tbl), "gives_food")
	check(WorkUI.offer_items(v, {}, true).filter(func(it): return it.has("for")).is_empty(), "work-for items without a table to say what a source gives")
	check(WorkUI.offer_items(v.merged({"offer": {"work_for": [5, 6]}}, true), tbl, true).is_empty(), "work-for items with no work_at")
	var later := v.merged({"offer": {"work_at": [7, 4, 3], "work_for": [5]}}, true)
	check(WorkUI.work_for_items(later, tbl).map(func(it): return int(it["source"])) == [4], "not the first field plot in the offer's order")

	# the engine's JSON: float ids and positions, int out
	var jv: Dictionary = JSON.parse_string(JSON.stringify(v))
	check(typeof(jv["offer"]["work_for"][0]) == TYPE_FLOAT, "JSON.parse_string should yield float ids")
	var jitems := WorkUI.offer_items(jv, tbl, true)
	check(jitems.slice(3) == want and jitems.slice(3).all(func(it): return typeof(it["for"]) == TYPE_INT and typeof(it["source"]) == TYPE_INT),
			"work-for items from the engine's JSON: %s" % [jitems.slice(3)])

	# the E list (Game.items): keeps work-for items off until C-EI routes `for` and opts in, and drops generic "work"
	# beside work_at; the ids of work_for (and Engine 157's sell_food count) are never read as a person to act on
	var e_list := Game.items(v.merged({"offer": {"work_at": [7, 3, 4], "work_for": [2, 5, 6, 9, 12, 30], "work": [], "sell_food": [5]}}, true),
			6, {6: "Hemi Ora", 5: "Rodelu Kaor"}, -1, {}, gt, true, tbl)
	var e_work := e_list.filter(func(x): return str(x["action"]) == "work_at")
	check(e_work == main_items, "the E list showed work-for items before C-EI opted in: %s" % [e_work])
	check(not e_list.any(func(x): return str(x["action"]) in ["work", "work_for", "sell_food"]),
			"the E list kept generic work beside work_at, or made an act of work_for or sell_food: %s" % [e_list])

	# the feed's words: the produce that names whom the field was worked for, and the receipt's start line; the food
	# stays in your pack, so never "gave"
	var names := {5: "Rodelu", 9: "Ana Kaor"}
	var made := {"id": 40, "tick": 70, "kind": "produce", "actor": 1, "origin": "rule", "data": {"food": 3, "source": 3, "for": 5}}
	check(WorkUI.produce_for_feed_line(made, names) == "Worked the field for Rodelu: 3 food", "produce for: %s" % WorkUI.produce_for_feed_line(made, names))
	var none_made := made.duplicate(true)
	none_made["data"]["food"] = 0
	check(WorkUI.produce_for_feed_line(none_made, names) == "Worked the field for Rodelu", "no food: %s" % WorkUI.produce_for_feed_line(none_made, names))
	none_made["data"].erase("food")
	check(WorkUI.produce_for_feed_line(none_made, names) == "Worked the field for Rodelu", "a produce without food")
	for line in [WorkUI.produce_for_feed_line(made, names), WorkUI.produce_for_feed_line(none_made, names)]:
		check(not line.to_lower().contains("gave"), "the food was handed over: %s" % line)
	var own := made.duplicate(true)
	own["data"].erase("for")
	check(WorkUI.produce_for_feed_line(own, names) == "", "a produce for yourself has the work-for line")
	check(WorkUI.produce_for_feed_line({"kind": "receipt", "actor": 1, "data": {"food": 3, "for": 5}}, names) == ""
			and WorkUI.produce_for_feed_line({"kind": "produce", "data": "x"}, names) == ""
			and WorkUI.produce_for_feed_line({}, names) == "", "a work-for line for what isn't one")
	check(WorkUI.produce_for_feed_line(made.merged({"data": {"food": 2, "source": 3, "for": 77}}, true), names) == "Worked the field for someone: 2 food",
			"an unnamed one")
	var jmade: Dictionary = JSON.parse_string(JSON.stringify(made))
	check(WorkUI.produce_for_feed_line(jmade, names) == "Worked the field for Rodelu: 3 food"
			and WorkUI.produce_for_feed_line(jmade, {"5": "Rodelu"}) == "Worked the field for Rodelu: 3 food", "JSON floats, string-keyed names")
	var started := {"id": 41, "tick": 60, "kind": "receipt", "actor": 1, "origin": "rule",
			"data": {"action": "work_at", "ok": true, "why": "started", "source": 3, "kind": "plot", "effort": 300, "for": 5}}
	check(WorkUI.work_for_start_line(started, names) == "Started on the field for Rodelu.", "the start line: %s" % WorkUI.work_for_start_line(started, names))
	var plain := started.duplicate(true)
	plain["data"].erase("for")
	var refused := {"kind": "receipt", "actor": 1, "data": {"action": "work_at", "ok": false, "why": "no room", "source": 3, "for": 5}}
	check(WorkUI.work_for_start_line(plain, names) == "" and WorkUI.work_for_start_line(refused, names) == ""
			and WorkUI.work_for_start_line({"kind": "receipt", "data": {"action": "sell_food", "ok": true, "for": 5}}, names) == ""
			and WorkUI.work_for_start_line(made, names) == "" and WorkUI.work_for_start_line({}, names) == "",
			"a start line for a receipt without for, a refusal, another act, a produce")
	check(WorkUI.work_for_start_line(JSON.parse_string(JSON.stringify(started)), names) == "Started on the field for Rodelu.", "the start line from JSON")
