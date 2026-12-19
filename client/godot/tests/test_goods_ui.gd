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
const Offer := preload("res://scripts/offer_box.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const FIXTURE := "res://tests/fixtures/economy-1.json"

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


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

	_economy(names)
	_signs()

	if bad.is_empty():
		print("goods ui: ok (the table either way, the words, the pockets' badges and pills, the narrow strip, the journal, the stage, the recap; economy-1: the engine's fixture, the stall, its pay, the body's note, receipts, floats, sounds, offers of goods;"
				+ " a loss in plain words, a gain in green)")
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
	check(GoodsTable.body_note(sick, t) == "Sick: 2 days left. Take a remedy (E).", "sick note: %s" % GoodsTable.body_note(sick, t))
	var sick1 := sick.duplicate(true)
	sick1["sick"] = 1
	sick1["offer"].erase("take_remedy")
	check(GoodsTable.body_note(sick1, t) == "Sick: 1 day left; your work goes at half pace.", "sick note, no remedy")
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
