# Headless, no server:  godot --headless --path client/godot --script res://tests/test_goods_ui.gd
# economy-1 step 1 on the client: the welcome's goods as a table (a list of rows or a map of them; none in a world
# without goods), the words for made, spent, a supply buy and "none to sell", the pockets' badges (a picture where
# art.gd has one, a labelled pill for a good from tomorrow, nothing at all without goods) and where the strip sits
# on a narrow screen; the journal's log lines and its People tab's key; the stage's goods lines and E heading;
# the recap's count of goods made and bought.
extends SceneTree

const GoodsTable := preload("res://scripts/goods_table.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const Journal := preload("res://scripts/journal_ui.gd")
const Arc := preload("res://scripts/session_arc.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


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
	var keys_w: float = Look.keys_width(Pockets.KEY_HINTS) + 24.0 + 12.0 + 14.0
	for vp in [Vector2(1280, 800), Vector2(1600, 900)]:
		for want in [120.0, 300.0, 600.0]:
			var r: Rect2 = Pockets.layout_rect(vp, want, keys_w)
			check(r.position.y >= vp.y - 52 and r.end.y <= vp.y and r.end.x <= vp.x - 14.0 and r.position.x >= keys_w, "the strip at %s: %s" % [vp, r])
			check(not r.intersects(Rect2(vp - Vector2(330, 290), Vector2(316, 230))), "the strip enters the E list's corner at %s: %s" % [vp, r])
	for vp in [Vector2(640, 360), Vector2(640, 480), Vector2(720, 400)]:
		for want in [140.0, 260.0]:
			var r: Rect2 = Pockets.layout_rect(vp, want, keys_w)
			check(r.end.x <= vp.x - 10.0 and r.position.x >= 180.0 and r.position.y >= vp.y - 52 and r.size.x >= want,
					"the strip runs off a narrow screen %s: %s" % [vp, r])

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

	# the stage: a buy from them or their shortage is in the thread; the E list says whom it is with; narrow screens
	var seen := [evs[2], {"id": 20, "tick": 85, "kind": "receipt", "actor": 1, "data": {"action": "trade", "ok": true, "why": "supplied", "to": 4, "coin": 1, "goods": {"tools": 1}}},
			{"id": 21, "tick": 86, "kind": "receipt", "actor": 1, "data": {"ok": true, "target": 5, "goods": {"tools": 1}}},
			{"id": 22, "tick": 86, "kind": "receipt", "actor": 1, "data": {"ok": true, "action": "walk"}}]
	check(ConvoStage.goods_events(seen, 1, 4).map(func(e): return int(e["id"])) == [12, 20], "the stage's goods lines with Ari")
	check(ConvoStage.e_heading([{"target": 4}, {"target": 4}], 4, -1, names) == "With Ari Kaor (1–2, E to close)", "E heading: %s" % ConvoStage.e_heading([{"target": 4}, {"target": 4}], 4, -1, names))
	check(ConvoStage.e_heading([{"target": 9}], 4, 9, {}) == "Here (1, E to close)" and ConvoStage.e_heading([{"label": "x"}], 4, 4, names) == "Here (1, E to close)",
			"E heading with nobody named")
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

	if bad.is_empty():
		print("goods ui: ok (the table either way, the words, the pockets' badges and pills, the narrow strip, the journal, the stage, the recap)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
