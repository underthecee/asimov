# Headless, no server:  godot --headless --path client/godot --script res://tests/test_goods_ui.gd
# economy-1 step 1 on the client: the welcome's goods as a table (a list of rows or a map of them; none in a world
# without goods), the words for made, spent, a supply buy and "none to sell", the pockets' badges (a picture where
# art.gd has one, a labelled pill for a good from tomorrow, nothing at all without goods) and where the strip sits
# on a narrow screen; the journal's log lines and its People tab's key; the stage's goods lines; the recap's count
# of goods made and bought.
# Engine 157 (P1-4): the goods stall's food row (stall_ui.gd), which sells a held body's spare food: when it shows,
# its numbers and words, its chips (which emit sell_food and send nothing), its receipts in the foot, and a page
# without the offer (E156) laid out as before. (The E list's "Sell your spare food" nudge is gone with the list,
# 2026-12-19: the page opens on a click on the goods stall.) 2026-12-20, a Stardew shop: its chips are clicked for
# real (_click_in), no number, Shift or E is a key on it, and Esc alone puts it away. The pockets strip keeps whole and
# beside the keys' plate (two rows of it on a narrow screen) at 640x480, 800x600, 1280x720 and 1600x900.
extends SceneTree

const GoodsTable := preload("res://scripts/goods_table.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const Journal := preload("res://scripts/journal_ui.gd")
const Arc := preload("res://scripts/session_arc.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")
const Offer := preload("res://scripts/offer_box.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const FIXTURE := "res://tests/fixtures/economy-1.json"

var bad := []


class FakeClient extends RefCounted:
	var view := {}
	var welcome := {}


class FakeCtl extends RefCounted:
	## What the stall's page reads of ctl_inhabitant, and the one call it makes (for a good; food goes by its signal).
	var client := FakeClient.new()
	var goods_tbl = null
	var pending := {}
	var calls := []
	var e_items := []
	var e_head := ""
	var e_sofar := ""
	var deal := {}
	var hover := {}

	func _choose_good(action: String, good: String, _label: String) -> void:
		calls.append([action, good])


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


static func _click_in(vp: Viewport, c) -> bool:
	## A real left click at the middle of `c` as drawn in `vp` (a pointer move, a press, a release through its input):
	## false where `c` isn't a drawn control.
	if not (c is Control) or (c as Control).get_global_rect().size.x <= 0.0:
		return false
	var at := (c as Control).get_global_rect().get_center()
	var mv := InputEventMouseMotion.new()
	mv.position = at
	mv.global_position = at
	vp.push_input(mv)
	for down in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_LEFT
		ev.pressed = down
		ev.position = at
		ev.global_position = at
		vp.push_input(ev)
	return true


static func _key(code: int, shift := false, physical := false) -> InputEventKey:
	var ev := InputEventKey.new()
	if physical:
		ev.physical_keycode = code
	else:
		ev.keycode = code
	ev.pressed = true
	ev.shift_pressed = shift
	return ev


func _signs() -> void:
	# §1.5 #1: a goods line is green for what came to you (or a trade, something for something) and in the plate's
	# plain words for what only went: the tithe was painted green as if it were pay
	var Ctl = load("res://scripts/ctl_inhabitant.gd")
	var me := {"id": 0, "name": "Anis Kaorri"}
	var ev := func(kind: String, actor, data: Dictionary) -> Dictionary:
		return {"id": 1, "tick": 144, "kind": kind, "actor": actor, "origin": "rule", "data": data}
	var outs := [ev.call("tithe", 0, {"coin": 8}), ev.call("eat", 0, {"left": 2}), ev.call("purse", 0, {"from": 3, "coin": 2}),
		ev.call("receipt", 0, {"action": "give_coin", "ok": true, "why": "gave", "to": 4, "coin": 2}),
		ev.call("receipt", 0, {"action": "hand", "ok": true, "why": "handed", "to": 4, "kind": "flower"}),
		ev.call("receipt", 0, {"action": "drop", "ok": true, "why": "dropped", "kind": "flower"}),
		ev.call("receipt", 4, {"action": "ask_food", "ok": true, "why": "gave", "to": 0}),
		ev.call("receipt", 4, {"action": "steal", "ok": true, "why": "stolen", "victim": 0, "target": 0}),
		# kin asked you for a good and you gave it (sim_choose: the asker's receipt, `to` you): it left your hands
		ev.call("receipt", 4, {"action": "kin_good", "ok": true, "why": "supplied", "to": 0, "goods": {"tools": 1}, "roll": 120, "limit": 600}),
		ev.call("deal", 0, {"ok": true, "to": 4, "gives": {"coin": 2}, "gets": {}})]
	for e in outs:
		check(Words.goods_sign(e, me) == -1, "an outflow read as a gain: %s" % [e])
	var ins := [ev.call("produce", 0, {"coin": 3}), ev.call("sell", 0, {"food": 1}), ev.call("sell_good", 0, {"goods": {"wood": 1}, "coin": 2}),
		ev.call("receipt", 4, {"action": "give_food", "ok": true, "why": "gave", "to": 0, "food": 1}),
		ev.call("receipt", 0, {"action": "ask_kin", "ok": true, "why": "kin gave food", "to": 3}),
		ev.call("receipt", 0, {"action": "buy_at_stall", "ok": true, "why": "bought good", "goods": {"tools": 1}, "coin": 3}),
		ev.call("receipt", 0, {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"tools": 1}, "coin": 2}),
		ev.call("receipt", 0, {"action": "take", "ok": true, "why": "took", "kind": "flower"}),
		ev.call("receipt", 0, {"action": "kin_good", "ok": true, "why": "supplied", "to": 4, "goods": {"tools": 1}}),  # your kin gave you one
		ev.call("receipt", 4, {"action": "trade", "ok": true, "why": "supplied", "to": 0, "coin": 3, "goods": {"tools": 1}}),  # a sale: a trade
		ev.call("deal", 0, {"ok": true, "to": 4, "gives": {"coin": 2}, "gets": {"food": 1}}),
		ev.call("deal", 4, {"ok": true, "to": 0, "gives": {"coin": 2}, "gets": {}})]
	for e in ins:
		check(Words.goods_sign(e, me) == 1, "a gain or a trade read as a loss: %s" % [e])
	check(Words.goods_sign(ev.call("deal", 4, {"ok": true, "to": 0, "gives": {}, "gets": {"coin": 2}}), me) == -1, "a gift of yours to them")
	# the view's counts, when no event said it: anything grown is green; only shrinking is plain
	var was := {"food": 3, "coin": 9, "things": 1, "goods": {"tools": 1}}
	check(Words.carry_sign(was, {"food": 3, "coin": 1, "things": 1, "goods": {"tools": 1}}) == -1, "the tithe's coin gone")
	check(Words.carry_sign(was, {"food": 2, "coin": 12, "things": 1, "goods": {"tools": 1}}) == 1, "a sale for coin")
	check(Words.carry_sign(was, {"food": 3, "coin": 9, "things": 1, "goods": {"tools": 1, "wood": 1}}) == 1, "a good made")
	check(Words.carry_sign(was, {"food": 3, "coin": 9, "things": 1, "goods": {}}) == -1, "a good used up")
	check(Words.carry_sign(was, was.duplicate(true)) == 0, "nothing changed")
	# and the colours the controller paints them in
	check(Ctl.pin_colour(-1, true) == Look.TEXT.to_html(false) and Ctl.pin_colour(-1, false) == Look.TEXT.to_html(false),
			"a loss's colour: %s" % Ctl.pin_colour(-1, true))
	check(Ctl.pin_colour(1, true) == Look.GOOD.to_html(false) and Ctl.pin_colour(1, false) == "80d080" and Ctl.pin_colour(0, true)
			== Look.GOOD.to_html(false), "a gain's colour: %s" % Ctl.pin_colour(1, true))


func _init() -> void:
	# the table: either encoding, in the welcome's order; empty without goods
	var listed = GoodsTable.from_welcome({"world": {"goods": [{"id": "wood", "price": 1.0, "maker_role": "farmer"},
			{"id": "tools", "price": 1}, {"name": "remedy", "label": "remedy", "plural": "remedies", "price": 2}]}})
	var mapped = GoodsTable.from_welcome({"world": {"goods": {"wood": {"price": 1}, "tools": {"price": 1}, "remedy": {"price": 2, "plural": "remedies"}}}})
	for t in [listed, mapped]:
		check(t.order == ["wood", "tools", "remedy"], "the table's order: %s" % [t.order])
		check(int(t.rows["remedy"]["price"]) == 2 and t.label("remedy", 2) == "remedies" and t.label("remedy") == "remedy", "remedy's row: %s" % [t.rows])
	check(listed.rows["wood"]["maker_role"] == "farmer" and listed.label("wood", 3) == "wood", "wood's row: %s" % [listed.rows["wood"]])
	for w in [{}, {"world": {}}, {"world": {"goods": null}}, {"world": {"goods": "wood"}}]:
		check(GoodsTable.from_welcome(w).is_empty(), "goods from a world without them: %s" % [w])
	var tbl = mapped
	check(tbl.sorted_ids({"wool": 1, "remedy": 1, "tools": 0, "wood": 2.0, "flax": 3}) == ["wood", "remedy", "flax", "wool"], "sorted_ids")
	check(GoodsTable.format_goods({"tools": 2, "wood": 1}, tbl, "+") == "+1 wood, +2 tools", "format: %s" % GoodsTable.format_goods({"tools": 2, "wood": 1}, tbl, "+"))
	check(GoodsTable.format_goods({"spun_wool": 1}, null, "-") == "-1 spun wool", "a good from tomorrow, no table")
	check(GoodsTable.goods_of({"data": {"goods": "x"}}).is_empty() and GoodsTable.goods_of({}).is_empty(), "goods_of a malformed event")

	# the words: yours only, names never ids
	var names := {1: "Mimi Sasa", 4: "Ari Kaor"}
	var say := func(e): return GoodsTable.describe_event(e, 1, names, tbl)
	check(say.call({"kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}}) == "Made 1 tools.", "made")
	check(say.call({"kind": "spent", "actor": 1, "data": {"goods": {"wood": 1}}}) == "Used 1 wood.", "spent wood")
	check(say.call({"kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}}}) == "Took 1 remedy.", "spent remedy")
	check(say.call({"kind": "receipt", "actor": 1, "data": {"action": "trade", "ok": true, "why": "supplied", "to": 4, "coin": 1, "goods": {"tools": 1}}}) == "Bought 1 tools from Ari Kaor.", "a buy, as the engine sends it")
	check(say.call({"kind": "receipt", "actor": 1, "data": {"ok": true, "goods": {"wool": 2}}}) == "Bought 2 wool.", "a buy of a good from tomorrow")
	var none := {"kind": "receipt", "actor": 1, "data": {"action": "trade", "ok": false, "why": "none to sell", "to": 4}}
	check(GoodsTable.is_none_to_sell(none) and say.call(none) == "Ari Kaor had none to sell.", "none to sell: %s" % say.call(none))
	check(say.call({"kind": "receipt", "actor": 1, "data": {"ok": false, "why": "None to sell", "target": 9}}) == "None to sell.", "none to sell, unnamed")
	check(not GoodsTable.is_none_to_sell({"kind": "deal", "data": {"ok": false, "why": "none to sell"}}), "a deal isn't a shortage")
	for e in [{"kind": "made", "actor": 4, "data": {"goods": {"tools": 1}}}, {"kind": "receipt", "actor": 1, "data": {"ok": true}},
			{"kind": "receipt", "actor": 1, "data": {"ok": false, "why": "too far"}}, {"kind": "said", "actor": 1, "data": {"text": "hi"}}]:
		check(say.call(e) == "", "words for %s" % [e])

	# the pockets: a picture where there is one, a pill for a good with none, nothing without goods
	var items: Array = Pockets.goods_items({"remedy": 1, "wool": 2, "wood": 2, "tools": 1}, tbl)
	check(items.map(func(x): return [x["id"], x["n"], x["icon"]]) == [["wood", 2, true], ["tools", 1, true], ["remedy", 1, true], ["wool", 2, false]],
			"pockets' goods: %s" % [items])
	check(Pockets.goods_items({}, tbl).is_empty() and Pockets.goods_items({"wood": 0}, null).is_empty(), "goods shown without goods")
	var bar = Pockets.new()
	bar.build()
	root.add_child(bar)
	var plain: Array = bar._row.get_children().filter(func(c): return c.visible)
	bar.show_goods({}, tbl)
	check(bar._row.get_children().filter(func(c): return c.visible) == plain and plain.size() == 4, "a world without goods shows more than food and coin")
	bar.show_goods({"wood": 2, "tools": 1, "remedy": 1, "wool": 3}, tbl)
	var kids: Array = bar._goods.get_children()
	check(bar._goods.visible and kids.size() == 7, "goods badges: %d" % kids.size())
	check(kids.slice(0, 6).filter(func(c): return c is TextureRect).size() == 3 and kids[6] is Label and kids[6].text == "wool 3",
			"the pill for wool: %s" % [kids.map(func(c): return c.get_class())])
	check(bar.find_children("*", "BaseButton", true, false).is_empty(), "a goods badge is a button")
	bar.show_goods({}, tbl)
	check(not bar._goods.visible, "the goods stay up with none")
	bar.free()
	for vp in [Vector2(1280, 800), Vector2(1600, 900)]:
		var keys_w: float = Pockets.keys_left(vp.x)
		for want in [120.0, 300.0, 600.0]:
			var r: Rect2 = Pockets.layout_rect(vp, want, keys_w)
			check(r.position.y >= vp.y - 52 and r.end.y <= vp.y and r.end.x <= vp.x - 14.0 and r.position.x >= keys_w, "the strip at %s: %s" % [vp, r])
			check(not r.intersects(Rect2(vp - Vector2(330, 290), Vector2(316, 230))), "the strip enters the lower right corner at %s: %s" % [vp, r])
	for vp in [Vector2(640, 360), Vector2(640, 480), Vector2(720, 400)]:
		for want in [140.0, 260.0]:
			var r: Rect2 = Pockets.layout_rect(vp, want, Pockets.keys_left(vp.x))
			check(r.end.x <= vp.x - 10.0 and r.position.x >= 180.0 and r.position.y >= vp.y - 52 and r.size.x >= want,
					"the strip runs off a narrow screen %s: %s" % [vp, r])
	# 2026-12-20: the keys' plate is WASD, Space, Enter, M and J, in one row from KEYS_WRAP up and two below it; at each
	# of these screens a strip as full as play makes it sits whole, on the screen and beside the plate, never over it
	for size in [[Vector2(640, 480), 2, [120.0, 200.0, 260.0, 300.0]], [Vector2(800, 600), 2, [120.0, 260.0, 380.0]],
			[Vector2(1280, 720), 1, [120.0, 260.0, 380.0]], [Vector2(1600, 900), 1, [120.0, 260.0, 380.0, 600.0]]]:
		var vp: Vector2 = size[0]
		var rows: Array = Look.key_rows(Pockets.KEY_HINTS, vp.x)
		var plate := Rect2(Vector2(12.0, vp.y - 10.0 - Look.keys_plate(rows).y), Look.keys_plate(rows))
		check(rows.size() == size[1] and rows.reduce(func(a, r): return a + (r as Array).size(), 0) == 5 and plate.end.x <= vp.x * 0.75
				and plate.position.y >= vp.y - 70.0, "the keys' plate at %s: %d rows, %s" % [vp, rows.size(), plate])
		for want in size[2]:
			var r: Rect2 = Pockets.layout_rect(vp, want, Pockets.keys_left(vp.x))
			var edge: float = vp.x - (10.0 if vp.x < Pockets.NARROW else 14.0)
			check(r.size.x >= want and r.end.x <= edge + 0.01 and r.position.y >= vp.y - 52.0 and r.end.y <= vp.y,
					"the strip is cut at %s (want %s): %s" % [vp, want, r])
			check(not r.intersects(plate), "the strip lies over the keys' plate at %s (want %s): %s / %s" % [vp, want, r, plate])

	# the journal: your goods in the log, each once, by name; the People tab's key ignores a later glimpse
	var j = Journal.new()
	var evs := [
		{"id": 10, "tick": 80, "kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}},
		{"id": 11, "tick": 81, "kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}}},
		{"id": 12, "tick": 82, "kind": "receipt", "actor": 1, "data": {"action": "trade", "ok": false, "why": "none to sell", "to": 4}},
		{"id": 13, "tick": 83, "kind": "made", "actor": 4, "data": {"goods": {"wood": 1}}},
	]
	j.take_events(evs, 1, names, {}, tbl)
	j.take_events(evs, 1, names, {}, tbl)
	var logged: Array = j.heard_log.map(func(x): return str(x[1]))
	check(logged == ["[i]Made 1 tools.[/i]", "[i]Took 1 remedy.[/i]", "[i]Ari Kaor had none to sell.[/i]"], "the journal's goods: %s" % [logged])
	j.take_events([{"id": 14, "tick": 84, "kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}}], 1, names)
	check(j.heard_log.size() == 4, "the journal without a table")
	j.take_view({"tick": 90, "asleep": false, "place": "plaza", "present": [{"id": 4, "name": "Ari Kaor", "role": "farmer"}]}, 1, names)
	var me := {"id": 1, "name": "Mimi Sasa", "home": "home_1"}
	var k1 := JSON.stringify(Journal.people_key(j.people_rows(me)))
	j.take_view({"tick": 95, "asleep": false, "place": "plaza", "present": [{"id": 4, "name": "Ari Kaor", "role": "farmer"}]}, 1, names)
	check(JSON.stringify(Journal.people_key(j.people_rows(me))) == k1 and int(j.people[4]["last_tick"]) == 95, "the People tab's key moved with a glimpse")
	j.take_view({"tick": 99, "asleep": false, "place": "market", "present": [{"id": 4, "name": "Ari Kaor", "role": "farmer"}]}, 1, names)
	check(JSON.stringify(Journal.people_key(j.people_rows(me))) != k1, "the People tab's key missed a new place")
	j.free()

	# the stage: a buy from them or their shortage is in the thread; narrow screens
	var seen := [evs[2], {"id": 20, "tick": 85, "kind": "receipt", "actor": 1, "data": {"action": "trade", "ok": true, "why": "supplied", "to": 4, "coin": 1, "goods": {"tools": 1}}},
			{"id": 21, "tick": 86, "kind": "receipt", "actor": 1, "data": {"ok": true, "target": 5, "goods": {"tools": 1}}},
			{"id": 22, "tick": 86, "kind": "receipt", "actor": 1, "data": {"ok": true, "action": "walk"}}]
	check(ConvoStage.goods_events(seen, 1, 4).map(func(e): return int(e["id"])) == [12, 20], "the stage's goods lines with Ari")
	check(ConvoStage.width_for(1280.0) == clampf(1280.0 * 0.46, 420.0, 620.0) and is_equal_approx(ConvoStage.width_for(960.0), 441.6), "the stage's width on a wide screen")
	for vw in [480.0, 640.0, 720.0, 759.0]:
		check(vw - 14.0 - ConvoStage.width_for(vw) >= 216.0 and ConvoStage.width_for(vw) >= 250.0, "the stage covers the status plate at %s: %s" % [vw, ConvoStage.width_for(vw)])

	# the recap: goods made and bought from this session on, each once, a buy's receipt not twice
	var arc = Arc.new()
	arc.take_events([
		{"id": 30, "tick": 99, "kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}},
		{"id": 31, "tick": 100, "kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}},
		{"id": 32, "tick": 101, "kind": "receipt", "actor": 1, "data": {"ok": true, "why": "bought", "target": 4, "goods": {"wood": 1}}},
		{"id": 33, "tick": 101, "kind": "receipt", "actor": 1, "data": {"ok": true, "goods": {"remedy": 1}}},
		{"id": 34, "tick": 102, "kind": "receipt", "actor": 1, "data": {"ok": false, "why": "none to sell", "goods": {"wood": 1}}},
		{"id": 35, "tick": 103, "kind": "spent", "actor": 1, "data": {"goods": {"wood": 1}}},
		{"id": 36, "tick": 104, "kind": "made", "actor": 4, "data": {"goods": {"wood": 1}}},
	], 1, 100, names)
	check(int(arc.stats["goods_exchanged"]) == 3, "the recap's goods: %s" % arc.stats["goods_exchanged"])
	arc.free()

	_economy(names)
	_signs()
	_food_words()
	await _food_page()

	if bad.is_empty():
		print("goods ui: ok (the table either way, the words, the pockets' badges and pills, the narrow strip, the journal, the stage, the recap; economy-1: the engine's fixture, the stall, its pay, the body's note, receipts, floats, sounds, offers of goods;"
				+ " a loss in plain words, a gain in green; Engine 157's food row: its numbers, words, chips clicked for real and no key, receipts,"
				+ " and E156's page as it was; the remedy's note with the pockets away; the strip whole beside the keys' plate at four screens)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _economy(names: Dictionary) -> void:
	## economy-1 steps 2 to 3b against the engine's own world (tests/test_economy_client_fixture.py writes it).
	var f = JSON.parse_string(FileAccess.get_file_as_string(FIXTURE))
	check(f is Dictionary and f.has("welcome"), "the fixture: %s" % FIXTURE)
	if not f is Dictionary:
		return
	var welcome: Dictionary = f["welcome"]
	var people: Array = welcome["world"]["people"]
	var t = GoodsTable.from_welcome(welcome)
	check(t.order == ["wood", "tools", "remedy"] and t.use_of("wood") == "work" and t.use_of("remedy") == "sick" and t.use_of("x") == "",
			"the uses: %s" % [t.rows])
	check(t.posted("remedy") == 3 and t.maker_good("crafter") == "tools" and t.maker_good("guard") == "" and t.maker_good("") == "",
			"posted, maker_good")
	check(t.users("wood") == ["crafter", "guard"] and t.label("tools", 1) == "tool" and t.label("remedy", 2) == "remedies", "users, labels")
	check(GoodsTable.has_stall(welcome) and not GoodsTable.has_stall({"verbs": {"act": {"action": []}}}) and not GoodsTable.has_stall({}), "has_stall")

	# what the stall pays: the engine's arithmetic, case by case; off the posted price a remedy's is an upper bound
	var exact := 0
	for c in f["stall_pays"]:
		var v := {"prices": {str(c["good"]): int(c["price"])}, "stall": {str(c["good"]): int(c["stock"])}}
		var sp: Dictionary = GoodsTable.stall_pays(v, str(c["good"]), people, t)
		if sp["exact"]:
			exact += 1
			check(int(sp["coin"]) == int(c["pays"]), "the stall pays %s, the engine %d: %s" % [sp["coin"], int(c["pays"]), c])
		else:
			check(str(c["good"]) == "remedy" and int(sp["coin"]) >= int(c["pays"]) and int(sp["coin"]) == int(c["price"]) - 1, "an upper bound: %s %s" % [sp, c])
	check(exact >= 40, "exact cases: %d of %d" % [exact, f["stall_pays"].size()])
	var quoted := {"prices": {"wood": 1, "remedy": 6}, "sell_prices": {"remedy": 3.0}}
	check(GoodsTable.stall_pays(quoted, "remedy", people, t) == {"coin": 3, "exact": true},
			"the server's sell price must replace the remedy estimate")
	check(GoodsTable.stall_pays(quoted, "wood", people, t) == {"coin": 1, "exact": true},
			"a missing sell price must still use the old calculation")

	# the table in play: a caller with none reads it; an empty one is none
	GoodsTable.use(t)
	check(GoodsTable.current == t and GoodsTable.price({}, "remedy") == 3, "use(t)")
	GoodsTable.use(GoodsTable.new())
	check(GoodsTable.current == null and GoodsTable.price({}, "remedy") == 0, "use(empty)")
	GoodsTable.use(null)

	# the stall at the market; none away from it; prices that moved
	var market: Dictionary = f["views"]["market"]
	var away: Dictionary = f["views"]["away"]
	var sick: Dictionary = f["views"]["sick"]
	var rows: Array = GoodsTable.stall_rows(market, people, t)
	check(rows.map(func(r): return r["id"]) == ["wood", "tools", "remedy"], "stall rows: %s" % [rows])
	var by := {}
	for r in rows:
		by[r["id"]] = r
	check(int(by["wood"]["stock"]) == int(market["stall"]["wood"]) and int(by["tools"]["price"]) == int(market["prices"]["tools"]) and int(by["wood"]["held"]) == 2,
			"the wood row: %s" % [by["wood"]])
	check(by["wood"]["can_buy"] == market["offer"].get("buy_at_stall", []).has("wood") and by["remedy"]["can_sell"] == market["offer"].get("sell_at_stall", []).has("remedy")
			and not by["tools"]["can_buy"], "can buy, can sell: %s" % [rows])
	check(by["tools"]["plural"] == "tools" and by["tools"]["label"] == "tool" and by["wood"]["pays_exact"], "row words")
	check(GoodsTable.stall_rows(away, people, t).is_empty() and GoodsTable.stall_rows(market, people, GoodsTable.new()).is_empty(), "a stall away from the market")
	var shift: Dictionary = f["price_shift"]
	var was := {"wood": 1, "tools": int(shift["was"]), "remedy": 3}
	check(GoodsTable.price_shifts(was, market["prices"], t) == [{"id": "tools", "was": int(shift["was"]), "now": int(shift["price"])}],
			"price shifts: %s" % [GoodsTable.price_shifts(was, market["prices"], t)])
	check(GoodsTable.price_shifts({}, market["prices"], t).is_empty() and GoodsTable.price_shifts(market["prices"], market["prices"], t).is_empty(), "no shift")

	# the body's note: sick (with a remedy to take, or not), short of an input, or nothing
	check(GoodsTable.body_note(sick, t) == "Sick: 2 days left. Click your remedy to take it.", "sick note: %s" % GoodsTable.body_note(sick, t))
	# PR #317 note 3: while the talk has put the pockets strip away, the note never says to click it
	check(GoodsTable.body_note(sick, t, false) == "Sick: 2 days left. Close the talk to take your remedy."
			and GoodsTable.body_note(sick, t, true) == GoodsTable.body_note(sick, t), "sick note with the pockets away: %s" % GoodsTable.body_note(sick, t, false))
	var sick1 := sick.duplicate(true)
	sick1["sick"] = 1
	sick1["offer"].erase("take_remedy")
	check(GoodsTable.body_note(sick1, t) == "Sick: 1 day left; your work goes at half pace." and GoodsTable.body_note(sick1, t, false) == GoodsTable.body_note(sick1, t),
			"sick note, no remedy")
	check(GoodsTable.body_note(away, t) == "No wood today: your work goes at half pace. A farmer sells them.", "need note: %s" % GoodsTable.body_note(away, t))
	check(GoodsTable.body_note(market, t) == "" and GoodsTable.body_note(away, GoodsTable.new()) == "" and GoodsTable.body_note({"sick": 2}, t) == "", "no note")
	var fed := away.duplicate(true)
	fed.merge({"hunger": 100}, true)
	check(Words.needs(fed, t) == GoodsTable.body_note(away, t), "needs() without the food first")
	fed["food"] = 0
	fed["hunger"] = 600
	check(Words.needs(fed, t).begins_with("You need food"), "needs(): food first")
	check(Words.needs({"food": 3, "coin": 1, "hunger": 100}) == "", "needs() in a world without goods")

	# receipts: a buy, a sale, a remedy, and each reason in words
	var me := {"id": 1, "name": "Mimi Sasa"}
	var rc := func(action, ok, why, more := {}):
		var d := {"action": action, "ok": ok, "why": why}
		d.merge(more)
		return {"kind": "receipt", "actor": 1, "tick": 5, "data": d}
	var sold = rc.call("sell_at_stall", true, "sold good", {"goods": {"wood": 1}, "coin": 1})
	var bought = rc.call("buy_at_stall", true, "bought good", {"goods": {"tools": 1}, "coin": 4})
	var maker = rc.call("buy_good", true, "bought good", {"to": 4, "goods": {"tools": 1}, "coin": 1})
	var dose = rc.call("take_remedy", true, "took remedy")
	check(GoodsTable.receipt_line(sold, 1, names, t) == "Sold 1 wood to the goods stall for 1 coin.", "sold: %s" % GoodsTable.receipt_line(sold, 1, names, t))
	check(GoodsTable.receipt_line(bought, 1, names, t) == "Bought 1 tool at the goods stall for 4 coin.", "bought at the stall")
	check(GoodsTable.receipt_line(rc.call("stall_buy", true, "bought", {"goods": {"wood": 2}, "coin": 2}), 1, names, t) == "Bought 2 wood at the goods stall for 2 coin.", "a run's stall buy")
	check(GoodsTable.receipt_line(maker, 1, names, t) == "Bought 1 tool from Ari Kaor for 1 coin.", "bought from a maker: %s" % GoodsTable.receipt_line(maker, 1, names, t))
	check(GoodsTable.receipt_line(dose, 1, names, t) == "You take a remedy.", "a remedy")
	var whys := {["buy_at_stall", "none to sell"]: "The goods stall has none left.", ["buy_good", "none to sell"]: "Ari Kaor had none to sell.",
			["sell_at_stall", "stall full"]: "The goods stall has all it can hold.", ["sell_at_stall", "nothing to sell"]: "You have none to sell.",
			["buy_at_stall", "no coin"]: "You don't have the coin for that.", ["sell_at_stall", "not at market"]: "The goods stall is at the market.",
			["buy_good", "makes nothing"]: "Ari Kaor makes nothing to sell.", ["take_remedy", "not sick"]: "You aren't sick, so you keep your remedy.",
			["take_remedy", "no remedy"]: "You have no remedy to take.", ["take_remedy", "already taken"]: "You already took a remedy for this sickness.",
			["buy_at_stall", "not offered"]: "That isn't on offer here."}
	for k in whys:
		var line := GoodsTable.receipt_line(rc.call(k[0], false, k[1], {"to": 4}), 1, names, t)
		check(line == whys[k], "%s: %s" % [k, line])
	check(GoodsTable.receipt_line(rc.call("buy_good", false, "target asleep", {"to": 4}), 1, names, t) == "", "a reason the generic words say")
	check(GoodsTable.receipt_line(rc.call("give_food", true, "gave", {"to": 4}), 1, names, t) == "" and GoodsTable.receipt_line(
			{"kind": "receipt", "actor": 4, "data": {"action": "buy_at_stall", "ok": true, "goods": {"wood": 1}}}, 1, names, t) == "", "not a goods receipt of yours")
	var chat := Words.describe(sold, me, names)
	GoodsTable.use(t)
	check(Words.describe(sold, me, names) == "Sold 1 wood to the goods stall for 1 coin.", "the feed's sale: %s" % Words.describe(sold, me, names))
	check(Words.describe(rc.call("sell_at_stall", false, "stall full"), me, names) == "[color=#e07070]The goods stall has all it can hold.[/color]", "the feed's stall full")
	check(Words.describe(rc.call("buy_good", false, "target asleep", {"to": 4}), me, names) == "Ari Kaor is asleep.", "a generic reason falls through: %s" % Words.describe(rc.call("buy_good", false, "target asleep", {"to": 4}), me, names))
	check(Words.goods_line(sold, me, names) == "Sold 1 wood to the goods stall for 1 coin." and Words.goods_line(bought, me, names) != "", "goods_line moves for a stall act")
	GoodsTable.use(null)
	check(chat == "Sold 1 wood to the goods stall for 1 coin.", "the feed without a table in play: %s" % chat)

	# describe_event: a sale is never a buy; a remedy once; a housemate's remedy; the purse; a maker's sale
	var say := func(e): return GoodsTable.describe_event(e, 1, names, t)
	check(say.call(sold) == "Sold 1 wood to the goods stall for 1 coin." and say.call(bought) == "Bought 1 tool at the goods stall for 4 coin.", "stall words")
	check(say.call(dose) == "", "a remedy's receipt said twice")
	check(say.call(rc.call("buy_at_stall", false, "none to sell")) == "The goods stall has none left.", "the stall's none: %s" % say.call(rc.call("buy_at_stall", false, "none to sell")))
	check(say.call({"kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}, "on": "sick", "from": 4}}) == "Ari Kaor gave you 1 remedy.", "a housemate's remedy")
	check(say.call({"kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}, "on": "sick", "from": 77}}) == "Took 1 remedy from your household.", "an unnamed housemate's remedy")
	check(say.call({"kind": "sell_good", "actor": 1, "data": {"goods": {"tools": 1}, "coin": 3}}) == "Sold 1 tool to the goods stall for 3 coin.", "your sell_good")
	check(say.call({"kind": "purse", "actor": 1, "data": {"from": 4, "coin": 2, "good": "tools"}}) == "Ari Kaor paid 2 coin toward your tools.", "the purse")
	check(say.call({"kind": "purse", "actor": 4, "data": {"from": 1, "coin": 2, "good": "tools"}}) == "", "someone else's purse")
	check(Words.describe({"kind": "sell_good", "actor": 4, "data": {"goods": {"tools": 1}}}, me, names) == "Ari Kaor sells 1 tools to the goods stall.", "another's sell_good: %s" % Words.describe({"kind": "sell_good", "actor": 4, "data": {"goods": {"tools": 1}}}, me, names))

	# floats and sounds: a sale is coin, never the good back; a remedy floats once; the purse is the journal's
	var fl := func(e): return GoodsTable.floater(e, 1, t)
	check(fl.call(sold) == {"text": "+1 coin", "kind": "stall"}, "a sale's float: %s" % [fl.call(sold)])
	check(fl.call(bought) == {"text": "+1 tool", "kind": "stall"} and fl.call(maker) == {"text": "+1 tool", "kind": "goods"}, "a buy's float")
	check(fl.call(dose).is_empty() and fl.call({"kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}}}) == {"text": "Took 1 remedy", "kind": "remedy"}, "a remedy's float")
	check(fl.call({"kind": "made", "actor": 1, "data": {"goods": {"tools": 1}}}) == {"text": "+1 tool", "kind": "goods"}
			and fl.call({"kind": "spent", "actor": 1, "data": {"goods": {"wood": 1}}}) == {"text": "-1 wood", "kind": "goods"}, "made and used")
	check(fl.call(rc.call("sell_at_stall", false, "stall full")) == {"text": "Stall full", "kind": "bad"} and fl.call(rc.call("buy_good", false, "none to sell", {"to": 4}))["kind"] == "bad", "a failure's float")
	check(fl.call({"kind": "sell_good", "actor": 1, "data": {"goods": {"tools": 1}, "coin": 3}}) == {"text": "+3 coin", "kind": "stall"}, "sell_good's float")
	check(fl.call({"kind": "purse", "actor": 1, "data": {"from": 4, "coin": 2, "good": "tools"}}).is_empty() and fl.call({"kind": "made", "actor": 4, "data": {"goods": {"tools": 1}}}).is_empty(), "no float")
	check(GoodsTable.sound_for(sold, 1) == "stall_bell" and GoodsTable.sound_for(bought, 1) == "stall_bell" and GoodsTable.sound_for(maker, 1) == "coin", "sounds of a sale and buys")
	check(GoodsTable.sound_for({"kind": "spent", "actor": 1, "data": {"goods": {"remedy": 1}}}, 1) == "remedy" and GoodsTable.sound_for({"kind": "made", "actor": 1, "data": {"goods": {"wood": 1}}}, 1) == "food", "remedy, made")
	check(GoodsTable.sound_for({"kind": "purse", "actor": 1, "data": {"from": 4}}, 1) == "" and GoodsTable.sound_for(dose, 1) == "" and GoodsTable.sound_for({"kind": "sell_good", "actor": 1, "data": {}}, 1) == "stall_bell", "purse, dose, sell_good")
	check(GoodsTable.sound_for(sold, 4) == "", "a sound for someone else's")

	# the status panel and what changed in your hands
	check(Words.goods_status(market, t) == ["Your goods: 2 wood, 1 remedy.", "Goods cost (coin each): wood 1, tools 4, remedies 3.", "The goods stall has 22 wood, 0 tools, 1 remedy."],
			"goods status: %s" % [Words.goods_status(market, t)])
	check(Words.goods_status(away, t).size() == 2 and Words.goods_status({"food": 1}, t).is_empty(), "goods status away, without goods")
	check(Words.goods_diff({"food": 1, "coin": 2, "things": 0, "goods": {"wood": 2}}, {"food": 1, "coin": 3, "things": 0, "goods": {"wood": 1, "tools": 1}}, t) == "+1 coin, \u22121 wood, +1 tool",
			"goods diff: %s" % Words.goods_diff({"food": 1, "coin": 2, "things": 0, "goods": {"wood": 2}}, {"food": 1, "coin": 3, "things": 0, "goods": {"wood": 1, "tools": 1}}, t))
	check(Words.goods_diff({"food": 1, "coin": 2, "things": 0}, {"food": 2, "coin": 2, "things": 0}) == "+1 food", "goods diff without goods")

	# an offer naming goods: picked as "good:<id>", carried by id, worded after food and coin as the engine words it
	var caps: Dictionary = Offer.caps(market, 4, t)
	check(int(caps["give"]["good:wood"]) == 2 and int(caps["give"]["good:tools"]) == 0 and int(caps["want"]["good:remedy"]) == Offer.MAX, "caps: %s" % [caps])
	check(not Offer.caps(market, 4, GoodsTable.new())["give"].has("good:wood") and not Offer.caps({"food": 1, "coin": 1}, 4, t)["give"].has("good:wood"), "caps without goods")
	var s := Offer.side({"coin": 2, "good:remedy": 1, "good:wood": 3, "flower": 1}, {"flower": [7]}, t)
	check(s == {"coin": 2, "wood": 3, "remedy": 1, "things": [7]}, "side: %s" % [s])
	check(Offer.side({"good:wood": 3}, {}) == {}, "a good picked with no table in play")
	check(not Offer.empty({"tools": 1}) and Offer.empty({"tools": 0}) and Offer.empty({}), "empty with goods")
	check(Offer.words(s, {7: "flower"}, t) == "2 coin, 3 wood, 1 remedy and a flower", "words: %s" % Offer.words(s, {7: "flower"}, t))
	check(Offer.words({"food": 1, "tools": 2, "remedy": 2}, {}, t) == "1 food, 2 tools and 2 remedies", "words: food, then goods in the table's order")
	check(Offer.words({"tools": 1}, {}) == "1 tools" and Offer.words({"food": 2, "coin": 1}, {}) == "2 food and 1 coin", "words with no table")
	check(Offer.summary({"coin": 4}, {"tools": 1}, "Ari Kaor", {}) == "Offer Ari Kaor 4 coin for 1 tools.", "the summary")


# ---------------------------------------------------------------- Engine 157 (P1-4): the food row

const E156_AT_MARKET := {"tick": 80, "place": "market", "food": 9, "coin": 9, "food_price": 3, "goods": {"tools": 1},
		"prices": {"wood": 2, "tools": 4, "remedy": 4}, "stall": {"wood": 5, "tools": 0, "remedy": 2},
		"offer": {"buy_at_stall": ["wood", "remedy"], "sell_at_stall": ["tools"]}}


static func _offering(v: Dictionary, extra: Dictionary) -> Dictionary:
	## The view with these keys added to its offer.
	var out := v.duplicate(true)
	out["offer"].merge(extra, true)
	return out


func _food_words() -> void:
	# The row's numbers: off what Engine 157 sends (the offer's own count, [surplus]; the view's food, so what you keep
	# is the rest; a coin under the food price, what the market pays a farmer), or off view.food_sell where it comes;
	# none without the offer, or with nothing to spare. -1: not known
	var e157 := _offering(E156_AT_MARKET, {"sell_food": [5]})
	check(StallUI.food_sell_of(E156_AT_MARKET).is_empty(), "E156 has a food row: %s" % [StallUI.food_sell_of(E156_AT_MARKET)])
	check(StallUI.food_sell_of(e157) == {"have": 9, "keep": 4, "surplus": 5, "price": 2}, "off the offer: %s" % [StallUI.food_sell_of(e157)])
	var told := _offering(E156_AT_MARKET, {"sell_food": []})
	told["food_sell"] = {"have": 9, "keep": 4, "surplus": 5, "price": 7}
	check(StallUI.food_sell_of(told) == {"have": 9, "keep": 4, "surplus": 5, "price": 7}, "view.food_sell comes first: %s" % [StallUI.food_sell_of(told)])
	var part := e157.duplicate(true)
	part["food_sell"] = {"surplus": 6}
	check(StallUI.food_sell_of(part) == {"have": 9, "keep": 3, "surplus": 6, "price": 2}, "a food_sell with only a surplus: %s" % [StallUI.food_sell_of(part)])
	var unasked := E156_AT_MARKET.duplicate(true)
	unasked["food_sell"] = {"have": 9, "keep": 4, "surplus": 5, "price": 2}
	var spent := e157.duplicate(true)
	spent["food_sell"] = {"surplus": 0}
	for v in [unasked, _offering(E156_AT_MARKET, {"sell_food": [0]}), spent, _offering(E156_AT_MARKET, {"sell_food": []}),
			_offering(E156_AT_MARKET, {"sell_food": "5"}), _offering(E156_AT_MARKET, {"sell_food": [null]}), {"offer": "sell_food"}, {}]:
		check(StallUI.food_sell_of(v).is_empty(), "a food row without the offer or a surplus: %s" % [v])
	check(StallUI.food_sell_of({"offer": {"sell_food": [5]}}) == {"have": -1, "keep": -1, "surplus": 5, "price": -1}, "what isn't known")
	var short := _offering(E156_AT_MARKET, {"sell_food": [5]})
	short["food"] = 3
	check(StallUI.food_sell_of(short)["keep"] == -1, "a keep off a count over what you hold")
	var jv: Dictionary = JSON.parse_string(JSON.stringify(e157))
	var jf := StallUI.food_sell_of(jv)
	check(jf == {"have": 9, "keep": 4, "surplus": 5, "price": 2} and jf.values().all(func(x): return typeof(x) == TYPE_INT), "off the engine's JSON: %s" % [jf])

	# the row's words: what you hold and keep, a chip for 1 and one for the whole surplus (only one with 1 to spare)
	var w := StallUI.food_texts(StallUI.food_sell_of(e157))
	check(w["name"] == "Food" and w["held"] == "You hold 9 food · keep 4" and w["one"] == "Sell 1 · +2" and w["all"] == "Sell 5 · +10",
			"the row's words: %s" % [w])
	check(w["one_tip"] == "Sell 1 food to the market for 2 coin" and w["all_tip"] == "Sell the 5 food you can spare for 10 coin",
			"the chips' tips name a key: %s" % [w])
	var w1 := StallUI.food_texts(StallUI.food_sell_of(_offering(E156_AT_MARKET, {"sell_food": [1]})))
	check(w1["one"] == "Sell 1 · +2" and w1["all"] == "" and w1["all_tip"] == "" and w1["held"] == "You hold 9 food · keep 8", "one to spare: %s" % [w1])
	var wn := StallUI.food_texts({"have": -1, "keep": -1, "surplus": 5, "price": -1})
	check(wn["held"] == "5 food to spare" and wn["one"] == "Sell 1" and wn["all"] == "Sell 5" and wn["all_tip"] == "Sell the 5 food you can spare",
			"words with nothing known but the surplus: %s" % [wn])
	for tip in [w["one_tip"], w["all_tip"], w1["one_tip"], wn["one_tip"], wn["all_tip"]]:
		check(not ("(0)" in str(tip) or "Shift" in str(tip) or RegEx.create_from_string("\\(\\d\\)").search(str(tip)) != null),
				"a food chip's tip names a key: %s" % tip)
	check(StallUI.food_texts(StallUI.food_sell_of(short))["held"] == "You hold 3 food", "no keep known")

	# its receipts in the foot's words, from the receipt alone (a good last pressed names none of them)
	var rc := func(ok: bool, why: String, more := {}) -> Dictionary:
		var d := {"action": "sell_food", "ok": ok, "why": why}
		d.merge(more)
		return {"kind": "receipt", "actor": 1, "tick": 90, "data": d}
	var t := GoodsTable.from_welcome({"world": {"goods": [{"id": "remedy", "label": "remedy", "plural": "remedies", "price": 4}]}})
	var whys := [[rc.call(true, "sold food", {"food": 5, "coin": 10}), "Sold 5 food · +10 coin"],
		[rc.call(true, "sold food", {"food": 1, "coin": 2}), "Sold 1 food · +2 coin"],
		[rc.call(true, "sold food", {"food": 2}), "Sold 2 food"],
		[rc.call(true, "sold food", {"food": 0, "coin": 0}), ""],
		[rc.call(false, "not at market"), "You're no longer at the market."],
		[rc.call(false, "nothing to sell"), "You have no food to sell."],
		[rc.call(false, "not that much", {"food": 3}), "You only have 3 food to sell."],
		[rc.call(false, "not that much"), "You don't have that much food to sell."],
		[rc.call(false, "a reason from tomorrow"), "That didn't go through."],
		[JSON.parse_string(JSON.stringify(rc.call(true, "sold food", {"food": 5, "coin": 10}))), "Sold 5 food · +10 coin"]]
	for pair in whys:
		check(StallUI.receipt_words(pair[0], t, "remedy") == pair[1] and StallUI.food_receipt_words(pair[0]) == pair[1],
				"%s: %s" % [pair[0]["data"], StallUI.receipt_words(pair[0], t, "remedy")])
	check(StallUI.receipt_words({"kind": "receipt", "data": {"action": "sell_at_stall", "ok": false, "why": "nothing to sell"}}, t, "remedy")
			== "You have no remedies to sell.", "a good's refusal isn't worded as before")
	check(StallUI.is_page_receipt("sell_food") and StallUI.is_page_receipt("buy_at_stall") and StallUI.is_page_receipt("sell_at_stall")
			and StallUI.is_page_receipt("stall_buy") and not StallUI.is_page_receipt("work_at") and not StallUI.is_page_receipt("give_food"),
			"the receipts the page's foot takes")


func _shape(page) -> Dictionary:
	## The page as laid out: its rows, its chips' words and states, the rows' box and the page's own size and place.
	var chips: Array = page.find_children("*", "BaseButton", true, false)
	return {"kids": page._list.get_child_count(), "chips": chips.map(func(b): return [b.text, b.disabled]),
			"list": page._list.get_combined_minimum_size(), "scroll": page._scroll.custom_minimum_size, "size": page.size,
			"min": page.get_combined_minimum_size(), "left": page.offset_left, "top": page.offset_top, "rows": page.rows.size()}


func _settled(page) -> Dictionary:
	## The page's shape once its layout stops moving: a row wraps to the page's width a frame or two after it is built,
	## and the rows' box follows it (stall_ui._process).
	var was := {}
	for i in 30:
		await process_frame
		var now := _shape(page)
		if now == was:
			return now
		was = now
	return was


func _food_page() -> void:
	# The page: a row above the goods only while the view offers sell_food with food to spare; a real click on its
	# "Sell 1" chip sells 1 and on "Sell N" the surplus (no chip for it with only 1 to spare); no key sells or buys (0,
	# Shift+0, 1 to 9: 2026-12-20, a Stardew shop); a click emits sell_food(count) and sends nothing; and without the
	# offer the page is laid out as E156's, after the row has come and gone too
	var tbl := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "wood", "price": 2, "maker_role": "farmer", "use": "work", "user_roles": ["crafter"]},
		{"id": "tools", "price": 3, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]},
		{"id": "remedy", "price": 4, "maker_role": "healer", "use": "sick", "user_roles": []}]}})
	GoodsTable.use(tbl)
	var ctl := FakeCtl.new()
	ctl.goods_tbl = tbl
	ctl.client.welcome = {"world": {"people": [{"id": 1, "role": "farmer"}, {"id": 2, "role": "crafter"}, {"id": 3, "role": "crafter"}]}}
	var screen := SubViewport.new()  # a laptop's screen: the headless root is too small for the page
	screen.size = Vector2i(1280, 800)
	root.add_child(screen)
	var page = StallUI.new()
	page.ctl = ctl
	page.build()
	screen.add_child(page)
	var sold := []
	page.sell_food.connect(func(n: int): sold.append(n))
	var show := func(v: Dictionary) -> void:
		ctl.client.view = v  # as the controller has it: the page reads its client's view each frame
		page.take_view(v)
	ctl.client.view = E156_AT_MARKET
	page.open()
	var base: Dictionary = await _settled(page)
	check(page.is_open() and page.food.is_empty() and base["kids"] == 3 and base["rows"] == 3 and (base["chips"] as Array).size() == 7
			and page._list.get_node_or_null("FoodRow") == null, "E156's page: %s" % [base])
	check(not page.key(_key(KEY_0)) and not page.key(_key(KEY_0, true)) and not page.key(_key(KEY_0, false, true)) and sold.is_empty(),
			"E156: the page took 0: %s" % [sold])
	check(not page.key(_key(KEY_1)) and ctl.calls.is_empty(), "E156: 1 bought: %s" % [ctl.calls])
	check(_click_in(screen, page.find_child("BuyWood", true, false)), "E156: no Buy chip for wood drawn")
	await process_frame
	check(ctl.calls == [["buy_at_stall", "wood"]], "E156: a click on wood's Buy: %s" % [ctl.calls])

	# the offer comes: the row above the goods, the goods' rows and keys as they were
	var e157 := _offering(E156_AT_MARKET, {"sell_food": [5]})
	show.call(e157)
	var shown: Dictionary = await _settled(page)
	var row = page._list.get_child(0)
	check(shown["kids"] == 4 and row.name == "FoodRow" and shown["rows"] == 3 and page.food == {"have": 9, "keep": 4, "surplus": 5, "price": 2},
			"the food row above the goods: %s" % [shown])
	var row_words: Array = row.find_children("*", "Label", true, false).map(func(l): return l.text)
	var row_chips: Array = row.find_children("*", "BaseButton", true, false)
	check(row_words.has("Food") and row_words.has("You hold 9 food · keep 4") and row_chips.map(func(b): return b.text) == ["Sell 1 · +2", "Sell 5 · +10"]
			and row_chips.all(func(b): return not b.disabled and b.focus_mode == Control.FOCUS_NONE), "the row: %s %s" % [row_words, row_chips.map(func(b): return b.text)])
	check(row.find_children("*", "TextureRect", true, false).size() == 1, "the row's food picture")
	check((shown["chips"] as Array).size() == 9 and (shown["chips"] as Array).slice(3) == (base["chips"] as Array).slice(1),
			"the goods' chips moved or changed: %s" % [shown["chips"]])
	check((shown["list"] as Vector2).y > (base["list"] as Vector2).y and (shown["size"] as Vector2).y > (base["size"] as Vector2).y,
			"the row added no height: %s %s" % [shown["list"], base["list"]])
	check(row_chips.map(func(b): return str(b.name)) == ["SellFood1", "SellFoodAll"], "the food chips' names: %s" % [row_chips.map(func(b): return b.name)])
	check(_click_in(screen, page.find_child("SellFood1", true, false)), "no Sell 1 chip drawn")
	await process_frame
	check(sold == [1], "a click on Sell 1 sells 1: %s" % [sold])
	check(_click_in(screen, page.find_child("SellFoodAll", true, false)), "no Sell 5 chip drawn")
	await process_frame
	check(sold == [1, 5], "a click on Sell 5 sells the surplus: %s" % [sold])
	for ev in [_key(KEY_0), _key(KEY_0, true), _key(KEY_0, false, true), _key(KEY_0, true, true), _key(KEY_1), _key(KEY_2, true),
			_key(KEY_E), _key(KEY_SPACE), _key(KEY_M)]:
		check(not page.key(ev) and page.is_open(), "the page took a key: %s" % ev.as_text())
	check(sold == [1, 5] and ctl.calls == [["buy_at_stall", "wood"]], "a key sold or bought with the row: %s %s" % [sold, ctl.calls])
	check(_click_in(screen, page.find_child("BuyWood", true, false)) and _click_in(screen, page.find_child("SellTools", true, false)),
			"the goods' chips aren't drawn with the row")
	await process_frame
	check(ctl.calls == [["buy_at_stall", "wood"], ["buy_at_stall", "wood"], ["sell_at_stall", "tools"]], "the goods' chips with the row: %s" % [ctl.calls])
	row_chips[0].pressed.emit()
	row_chips[1].pressed.emit()
	check(sold == [1, 5, 1, 5] and ctl.calls.size() == 3, "the chips: %s %s" % [sold, ctl.calls])

	# while an act is pending: its chips are greyed as a good's, and a click on one does nothing
	ctl.pending = {"id": "a1"}
	await process_frame
	check(page._list.get_child(0).find_children("*", "BaseButton", true, false).all(func(b): return b.disabled), "the food chips while an act is pending")
	_click_in(screen, page.find_child("SellFood1", true, false))
	await process_frame
	check(not page.key(_key(KEY_0)) and sold.size() == 4, "a sale while pending: %s" % [sold])
	ctl.pending = {}

	# one to spare: one chip, and Shift+0 sells that 1
	show.call(_offering(E156_AT_MARKET, {"sell_food": [1]}))
	await process_frame
	var one: Array = page._list.get_child(0).find_children("*", "BaseButton", true, false)
	check(page._list.get_child_count() == 4 and one.map(func(b): return b.text) == ["Sell 1 · +2"] and (_shape(page)["chips"] as Array).size() == 8,
			"one to spare: %s" % [one.map(func(b): return b.text)])
	sold.clear()
	await process_frame
	check(page.find_child("SellFoodAll", true, false) == null and _click_in(screen, page.find_child("SellFood1", true, false)), "with 1 to spare: no Sell 1 chip")
	await process_frame
	check(not page.key(_key(KEY_0, true)) and not page.key(_key(KEY_0)) and sold == [1], "with 1 to spare, a click sells 1 and no key sells: %s" % [sold])

	# nothing to spare, or no offer: no row, 0 isn't the page's, and the page is E156's again, to the pixel
	for v in [E156_AT_MARKET, _offering(E156_AT_MARKET, {"sell_food": [0]}), E156_AT_MARKET.merged({"food_sell": {"have": 9, "keep": 4, "surplus": 5, "price": 2}})]:
		show.call(e157)
		await _settled(page)
		show.call(v)
		var gone: Dictionary = await _settled(page)
		check(gone == base, "the page without the row isn't E156's: %s\n vs %s" % [gone, base])
		sold.clear()
		check(not page.key(_key(KEY_0)) and not page.key(_key(KEY_0, true)) and sold.is_empty() and page.food.is_empty(), "0 after the row went: %s" % [v])

	# its receipts in the foot; the goods' as before
	show.call(e157)
	await process_frame
	page.take_receipt({"kind": "receipt", "actor": 1, "data": {"action": "sell_food", "ok": true, "why": "sold food", "food": 5, "coin": 10}})
	check(page.foot_text() == "Sold 5 food · +10 coin", "a sale's foot: %s" % page.foot_text())
	page.take_receipt({"kind": "receipt", "actor": 1, "data": {"action": "sell_food", "ok": false, "why": "not that much", "food": 3}})
	check(page.foot_text() == "You only have 3 food to sell.", "a refusal's foot: %s" % page.foot_text())
	page.take_receipt({"kind": "receipt", "actor": 1, "data": {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"tools": 1}, "coin": 3}})
	check(page.foot_text() == "Sold 1 tools · +3 coin", "a good's foot after food's: %s" % page.foot_text())
	check(not page.key(_key(KEY_E)) and page.is_open() and page.key(_key(KEY_ESCAPE)) and not page.is_open() and page.foot_text() == "",
			"E put the page away, or Esc with the row didn't")
	sold.clear()
	check(not page.key(_key(KEY_0)) and sold.is_empty(), "a closed page took 0")
	screen.free()
	GoodsTable.use(null)
