# Headless, no server:  godot --headless --path client/godot --script res://tests/test_pockets.gd
# The pockets strip (pockets_bar.gd; Lane 4 slice C): it keeps to the foot of the screen, right of the keys' plate,
# and out of the lower right (check_frame.py --clean keeps it clear), at any window size; what you carry is a chip a
# kind; none of its buttons takes the keys; and a click on a carried thing puts it down or uses it, never hands it to
# anyone and never opens a list (2026-12-19).
# Lane 7 slice B: the strip's sick and need badges, and the goods stall's page (stall_ui.gd): which of the market's
# stalls is the goods stall, its rows only at the market, where the page sits, its chips, its crates of wares.
# 2026-12-20 (Stardew's shop): its buys and sales are clicked chips, Esc alone puts it away, and no number, Shift or E
# is a key on it (_no_e_hint clicks them for real).
# Playtest P1-1 (_remedy_click): while the view offers take_remedy, your remedy and the sick badge are chips, and a real
# click on either sends take_remedy through the controller; without the offer they are badges no click acts on.
# Playtest P2-2 (_no_e_hint): no word on the stall's page names E, a number or Shift; E is no key on it at all.
extends SceneTree

const Pockets := preload("res://scripts/pockets_bar.gd")
const Look := preload("res://scripts/game_look.gd")
const Art := preload("res://scripts/art.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

var bad := []


class FakeClient extends RefCounted:
	var view := {}
	var welcome := {}


class FakeCtl extends RefCounted:
	## What the stall's page reads of ctl_inhabitant, and the one call it makes.
	var client := FakeClient.new()
	var goods_tbl = null
	var pending := {}
	var calls := []
	var e_items := []
	var hover := {}
	var names := {4: "Ari Kaor"}
	var chosen := []   # what a pockets chip's press sent: [action, target, label, thing]
	var notes := []
	var good_labels := []  # each _choose_good's label, in step with `calls`

	func _choose_good(action: String, good: String, label: String) -> void:
		calls.append([action, good])
		good_labels.append(label)

	func _choose(action: String, target: int, _place: String, label: String, thing: int = -1, _good := "") -> void:
		chosen.append([action, target, label, thing])

	func _chat_note(text: String, _colour := Color.WHITE) -> void:
		notes.append(text)


static func key(code: int, shift := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.pressed = true
	ev.shift_pressed = shift
	return ev


static func _tap(page: Node, name: String) -> bool:
	## A click on the page's chip `name`, as one on an enabled chip goes (its pressed signal): false where there is no
	## such chip or it is greyed, which a click does nothing on.
	var b = page.find_child(name, true, false)
	if not (b is BaseButton) or (b as BaseButton).disabled:
		return false
	(b as BaseButton).pressed.emit()
	return true


static func _has_static(script: Script, name: String) -> bool:
	for m in script.get_script_method_list():
		if str(m.get("name", "")) == name:
			return true
	return false


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _slice_b() -> void:
	var tbl := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "wood", "price": 2, "maker_role": "farmer", "use": "work", "user_roles": ["crafter"]},
		{"id": "tools", "price": 3, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]},
		{"id": "remedy", "price": 4, "maker_role": "healer", "use": "sick", "user_roles": []}]}})

	# the strip: a sick badge, then a faded badge for each good the body's work lacks; nothing without goods
	var items := Pockets.body_items({"sick": 2, "need": ["tools"]}, tbl)
	check(items.size() == 2 and items[0]["kind"] == "sick" and items[0]["tip"] == "Sick, 2 days left", "the sick badge: %s" % [items])
	check(items[1]["kind"] == "need" and items[1]["id"] == "tools" and items[1]["tip"] == "No tools today: work at half pace",
			"the need badge: %s" % [items])
	check(Pockets.body_items({"sick": 1}, tbl)[0]["tip"] == "Sick, 1 day left", "one day left")
	check(Pockets.body_items({"sick": 2, "need": ["tools"]}, GoodsTable.new()).is_empty() and Pockets.body_items({"sick": 2}, null).is_empty(),
			"body badges in a world without goods")
	check(Pockets.body_items({"sick": 0, "need": []}, tbl).is_empty(), "badges for a well body with all it needs")
	var sick := Pockets.emote_texture("sick")
	check(sick != null and (sick as AtlasTexture).region == Rect2(Art.EMOTES["sick"] * 16, 0, 16, 16) and Art.EMOTES["sick"] == 10,
			"the sick badge isn't the emote sheet's sick cell")
	var bar = Pockets.new()
	bar.build()
	root.add_child(bar)
	bar.show_body({"sick": 3, "need": ["wood", "tools"]}, tbl)
	var kids: Array = bar._body.get_children()
	check(bar._body.visible and kids.size() == 3, "body badges: %d" % kids.size())
	check(kids[1].get_child(0).modulate.a < 0.5 and kids[1].modulate.a == 1.0 and kids[0].get_child(0).modulate.a == 1.0,
			"the need badge isn't a ghost with a clear foot")
	var foot := kids[1].get_theme_stylebox("panel") as StyleBoxFlat
	check(foot != null and foot.border_width_bottom >= 2 and foot.border_color.r > foot.border_color.g, "the need badge's warm red foot")
	check(kids[2].tooltip_text == "No tools today: work at half pace", "the need badge's words: %s" % kids[2].tooltip_text)
	bar.show_body({}, tbl)
	check(not bar._body.visible, "the body badges stay up when well")
	bar.show_goods({}, tbl)
	check(bar._row.get_children().filter(func(c): return c.visible).size() == 4, "a well body without goods shows more than food and coin")
	check(bar.find_children("*", "BaseButton", true, false).is_empty(), "a body badge is a button")
	bar.free()

	# which of the market's three stalls is the goods stall: the one farthest from the food stall (a thing)
	var places := {"market": {"anchor": [18, 3], "rect": [14, 0, 8, 6]}}
	var r: Array = places["market"]["rect"]
	var sprites := Art.place_sprites("market", Rect2(r[0], r[1], r[2], r[3]), 1.0)
	var spot := StallUI.spot_tiles(places, [{"id": 7, "kind": "stall", "pos": [14, 2]}])
	check(spot["i"] == 2 and spot["rect"] == sprites[2]["rect"], "the food stall at the west end: %s" % [spot])
	spot = StallUI.spot_tiles(places, [{"id": 7, "kind": "stall", "pos": [21, 2]}, {"id": 8, "kind": "flower", "pos": [14, 2]}])
	check(spot["i"] == 0 and spot["rect"] == sprites[0]["rect"], "the food stall at the east end: %s" % [spot])
	check(StallUI.spot_tiles(places, [])["i"] == 2, "no food stall: the last")
	check(StallUI.spot_tiles({"plaza": {"rect": [0, 0, 10, 10]}}, []).is_empty(), "a stall without a market")
	var to_screen := func(p: Vector2) -> Vector2: return (p - Vector2(10, 0)) * 40.0 + Vector2(5, 7)
	var sr := StallUI.screen_rect(places, [], to_screen, 40.0)
	check(sr.position == to_screen.call(sprites[2]["rect"].position) and sr.size == sprites[2]["rect"].size * 40.0, "the stall on screen: %s" % sr)

	# the rows: the view's stall only, which comes only at the market
	var people := [{"id": 1, "role": "farmer"}, {"id": 2, "role": "crafter"}, {"id": 3, "role": "crafter"}]
	var at_market := {"tick": 80, "coin": 9, "goods": {"tools": 1}, "prices": {"wood": 2, "tools": 4, "remedy": 4},
			"stall": {"wood": 5, "tools": 0, "remedy": 2}, "offer": {"buy_at_stall": ["wood", "remedy"], "sell_at_stall": ["tools"]}}
	var rows := GoodsTable.stall_rows(at_market, people, tbl)
	check(rows.map(func(x): return x["id"]) == ["wood", "tools", "remedy"], "the rows: %s" % [rows])
	var words := StallUI.row_texts(rows[1])
	check(words["name"] == "Tools" and words["stock"] == "Stall: 0" and words["held"] == "You: 1" and words["buy"] == "Buy · 4 coin",
			"a row's words: %s" % [words])
	check(words["sell"].begins_with("Sell · ") and words["sell"].ends_with(" coin"), "the sell chip: %s" % words["sell"])
	check(words["buy_tip"] == "Buy 1 tools for 4 coin" and words["sell_tip"] == "Sell 1 tools to the stall",
			"the chips' tooltips name no key: %s / %s" % [words["buy_tip"], words["sell_tip"]])
	check(StallUI.row_texts({"label": "remedy", "stock": 1, "held": 0, "price": 5, "pays": 4, "pays_exact": false})["sell"] == "Sell · 4 coin now",
			"an inexact pay")
	check(StallUI.chip_name("buy", "wood") == "BuyWood" and StallUI.chip_name("sell", "big_axe") == "SellBigAxe",
			"the chips' names: %s %s" % [StallUI.chip_name("buy", "wood"), StallUI.chip_name("sell", "big_axe")])
	var away := at_market.duplicate()
	away.erase("stall")
	check(GoodsTable.stall_rows(away, people, tbl).is_empty(), "rows away from the market")

	# where the page sits: right of the status plate, above the pockets strip and clear of the keys' plate
	for view in [Vector2(1280, 800), Vector2(640, 400), Vector2(1024, 640), Vector2(1600, 900)]:
		for rows_h in [60.0, 200.0, 2000.0]:
			var pr := StallUI.layout_rect(view, rows_h)
			check(pr.end.x <= view.x - 14.0 + 0.01 and pr.position.y >= 96.0 and pr.end.y <= view.y - 60.0 + 0.01,
					"the page at %s (%s): %s" % [view, rows_h, pr])
			check(not pr.intersects(Rect2(24, 24, 176, 60)) and not pr.intersects(Rect2(20, view.y - 46, 140, 30)),
					"the page covers the status or the keys' plate at %s: %s" % [view, pr])
			check(not pr.intersects(Pockets.layout_rect(view, 380.0, 180.0)), "the page covers the pockets strip at %s" % view)

	# the page: closed by default, opens only with the stall in the view, closes the moment a view comes without it
	GoodsTable.use(tbl)
	var ctl := FakeCtl.new()
	ctl.goods_tbl = tbl
	ctl.client.welcome = {"world": {"people": people}}
	var page = StallUI.new()
	page.ctl = ctl
	page.build()
	root.add_child(page)
	check(not page.visible and not page.is_open(), "the page opens by itself")
	check(page.get_theme_stylebox("panel") != null and page.mouse_filter == Control.MOUSE_FILTER_STOP, "the page isn't paper that takes the pointer")
	ctl.client.view = away
	page.open()
	check(not page.is_open(), "the page opened away from the market")
	ctl.client.view = at_market
	ctl.e_items = [{"label": "Buy food at the stall", "action": "use", "thing": 9}]  # the panels' list, were it open
	ctl.hover = {"kind": "goods_stall", "label": "Click to trade · Goods stall"}
	page.open()
	check(page.is_open() and page.rows.size() == 3, "the page at the market: %d rows" % page.rows.size())
	check(ctl.e_items.is_empty() and ctl.hover.is_empty(), "opening the stall page left an E list or hover behind")
	var chips: Array = page.find_children("*", "BaseButton", true, false)
	check(chips.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a stall chip takes the keys")
	check(chips.size() == 7, "the page's chips (two a row and the close): %d" % chips.size())
	# the chips, clicked (2026-12-20, a Stardew shop): a row's Buy and Sell; one the stall can't serve is greyed, and a
	# click on it does nothing. No key buys or sells: 1 to 9, Shift, 0, E, Space and the map's keys all pass through
	check(_tap(page, "BuyWood") and ctl.calls == [["buy_at_stall", "wood"]], "a click on wood's Buy: %s" % [ctl.calls])
	check(not _tap(page, "BuyTools") and ctl.calls.size() == 1, "a click bought tools the stall hasn't: %s" % [ctl.calls])
	check(_tap(page, "SellTools") and ctl.calls[-1] == ["sell_at_stall", "tools"], "a click on tools' Sell: %s" % [ctl.calls])
	check(not _tap(page, "SellWood") and ctl.calls.size() == 2, "a click sold wood you don't have: %s" % [ctl.calls])
	check(_tap(page, "BuyRemedy") and ctl.calls[-1] == ["buy_at_stall", "remedy"], "a click on the remedy's Buy: %s" % [ctl.calls])
	check(not _tap(page, "BuyFood") and page.find_children("*", "BaseButton", true, false).size() == 7, "a chip for a row the stall hasn't")
	for code in [KEY_1, KEY_2, KEY_3, KEY_9, KEY_0, KEY_E, KEY_SPACE, KEY_M, KEY_W]:
		check(not page.key(key(code)) and not page.key(key(code, true)) and page.is_open(), "the page took key %s" % OS.get_keycode_string(code))
	check(ctl.calls.size() == 3, "a key bought or sold: %s" % [ctl.calls])
	var echo := key(KEY_ESCAPE)
	echo.echo = true
	check(not page.key(echo) and page.is_open(), "a held Esc's echo put the page away")
	check(page.key(key(KEY_ESCAPE)) and not page.is_open(), "Esc didn't put the page away")
	check(not page.key(key(KEY_ESCAPE)) and ctl.calls.size() == 3, "a closed page took Esc: %s" % [ctl.calls])
	# a view's prices: shifts after the first; a view without the stall closes an open page at once
	page.open()
	check(page.take_view(at_market).is_empty(), "shifts from the first prices")
	var quoted := at_market.duplicate(true)
	quoted["sell_prices"] = {"tools": 3, "remedy": 2}
	check(page.take_view(quoted).is_empty(), "a new sell price changed the buy price")
	chips = page.find_children("*", "BaseButton", true, false)
	var chip := func(n: String) -> Button: return page.find_child(n, true, false) as Button
	check(chip.call("BuyRemedy") != null and chip.call("BuyRemedy").text == "Buy · 4 coin" and not chip.call("BuyRemedy").disabled
			and chip.call("SellRemedy").text == "Sell · 2 coin" and chip.call("SellRemedy").disabled,
			"both prices should be visible with no remedy to sell")
	check(chip.call("BuyTools") != null and chip.call("BuyTools").text == "Buy · 4 coin" and chip.call("BuyTools").disabled
			and chip.call("SellTools").text == "Sell · 3 coin" and not chip.call("SellTools").disabled,
			"both prices should be visible when the stall has no tools")
	check(chips.all(func(b): return not RegEx.create_from_string("^\\d|Shift|\\(\\d").search(str(b.text) + str(b.tooltip_text))),
			"a chip names a key: %s" % [chips.map(func(b): return [b.text, b.tooltip_text])])
	var dearer := at_market.duplicate(true)
	dearer["prices"]["wood"] = 3
	check(page.take_view(dearer) == [{"id": "wood", "was": 2, "now": 3}] and page.is_open(), "a price shift: %s" % [page.take_view(dearer)])
	page.take_view(away)
	check(not page.is_open() and page.take_view(away).is_empty(), "the page stayed open, or shifted, away from the market")
	# P0-3: the page's foot says how the last buy or sale went, from the engine's receipt and never the press: what
	# changed hands and the coin it moved, or why not in plain words (the press's good names a refusal, which names
	# none); the next receipt replaces it, only an open page takes one, and putting it away clears it
	var hoes := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "hoe", "label": "hoe", "plural": "hoes", "price": 4, "maker_role": "crafter", "use": "work"},
		{"id": "axe", "label": "axe", "plural": "axes", "price": 4, "maker_role": "crafter", "use": "work"}]}})
	var sold := {"kind": "receipt", "actor": 0, "data": {"action": "sell_at_stall", "ok": true, "why": "sold good",
			"goods": {"axe": 1}, "coin": 3}}
	var bought := {"kind": "receipt", "actor": 0, "data": {"action": "buy_at_stall", "ok": true, "why": "bought good",
			"goods": {"hoe": 1}, "coin": 4}}
	var none := {"kind": "receipt", "actor": 0, "data": {"action": "buy_at_stall", "ok": false, "why": "none to sell"}}
	check(StallUI.receipt_words(sold, hoes) == "Sold 1 axe · +3 coin", "a sale's foot: %s" % StallUI.receipt_words(sold, hoes))
	check(StallUI.receipt_words(bought, hoes) == "Bought 1 hoe · -4 coin", "a buy's foot: %s" % StallUI.receipt_words(bought, hoes))
	check(StallUI.receipt_words(none, hoes, "hoe") == "The stall has no hoes left.", "none left: %s" % StallUI.receipt_words(none, hoes, "hoe"))
	check(StallUI.receipt_words(none, hoes) == "The stall has none of that left.", "none left, no press: %s" % StallUI.receipt_words(none, hoes))
	for pair in [["no coin", "You don't have enough coin for 1 hoe."], ["nothing to sell", "You have no hoes to sell."],
			["stall full", "The stall holds all the hoes it can."], ["not at market", "You're no longer at the market."],
			["not offered", "The stall doesn't trade in hoes now."], ["a reason from tomorrow", "That didn't go through."]]:
		var no := {"kind": "receipt", "actor": 0, "data": {"action": "sell_at_stall", "ok": false, "why": pair[0]}}
		check(StallUI.receipt_words(no, hoes, "hoe") == pair[1], "%s: %s" % [pair[0], StallUI.receipt_words(no, hoes, "hoe")])
	check(StallUI.receipt_words({"kind": "receipt", "data": {"action": "sell_at_stall", "ok": true, "why": "sold good"}}, hoes) == "",
			"a sale that moved nothing has words")
	ctl.client.view = at_market
	page.take_receipt(sold)
	page.open()
	check(page.foot_text() == "", "a receipt while the page was away is on its foot: %s" % page.foot_text())
	_tap(page, "BuyRemedy")  # a remedy, clicked: a refusal of it is named by it
	page.take_receipt(none)
	check(page.foot_text() == "The stall has no remedy left.", "the press's good: %s" % page.foot_text())
	page.take_receipt(sold)
	check(page.foot_text() == "Sold 1 axe · +3 coin" and page._foot.visible, "the next receipt didn't replace it: %s" % page.foot_text())
	ctl.pending = {"id": "a1"}
	_tap(page, "BuyWood")  # wood, clicked while the last act is still pending: it doesn't go out, so it names nothing
	page.take_receipt(none)
	check(page.foot_text() == "The stall has no remedy left.", "a press that didn't go out named the refusal: %s" % page.foot_text())
	ctl.pending = {}
	page.close()
	check(page.foot_text() == "" and not page._foot.visible, "putting the page away kept its foot: %s" % page.foot_text())
	page.open()
	check(page.foot_text() == "", "a page opened again kept the last foot: %s" % page.foot_text())
	page.close()
	page.free()

	# the crates: filled from the stall's stock at the market, covered and unnamed anywhere else
	var open_c := StallUI.crates(at_market, tbl)
	check(open_c == [{"id": "wood", "open": true, "n": 5}, {"id": "tools", "open": true, "n": 0}, {"id": "remedy", "open": true, "n": 2}],
			"the crates at the market: %s" % [open_c])
	check(StallUI.crates(away, tbl).all(func(c): return not c["open"] and c["id"] == "" and c["n"] == 0), "a crate away from the market shows its stock")
	check(StallUI.crates(at_market, GoodsTable.new()).is_empty(), "crates without goods")
	var props := StallUI.props(away, places, [], to_screen, 40.0, Vector2(1280, 800))
	check(props.size() == 3 and props.all(func(e): return e.has("y") and e.has("draw") and e["rect"].intersects(sr.grow(40.0))),
			"the crates stand beside the goods stall: %s" % [props.map(func(e): return e["rect"])])
	check(StallUI.props(at_market, {}, [], to_screen, 40.0, Vector2(1280, 800)).is_empty(), "crates without a market")
	GoodsTable.use(null)
	check(StallUI.props(at_market, places, [], to_screen, 40.0, Vector2(1280, 800)).is_empty(), "crates in a world without goods")


func _wear() -> void:
	# §1.5 #9: view.wear is the life left in the one in hand, the rest of a stack being whole: the bar sits under the
	# good's picture alone (its first pip), never under its count, and the tooltip says it is the one in use's
	check(Pockets.wear_tip(2, "hoes", 59) == "2 hoes · the one in use has 59 of 100 left", "the wear tooltip: %s" % Pockets.wear_tip(2, "hoes", 59))
	check(Pockets.wear_tip(1, "hoe", 140) == "1 hoe · the one in use has 100 of 100 left", "the tooltip's top: %s" % Pockets.wear_tip(1, "hoe", 140))
	var tbl := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "tools", "label": "tools", "plural": "tools", "price": 3, "maker_role": "crafter", "use": "work"},
		{"id": "hoe", "label": "hoe", "plural": "hoes", "price": 4, "maker_role": "crafter", "use": "work"}]}})
	var bar = Pockets.new()
	bar.build()
	root.add_child(bar)
	bar.visible = true
	bar.show_goods({"tools": 2, "hoe": 3}, tbl, {"tools": 59, "hoe": 20})
	await process_frame
	await process_frame
	var kids: Array = bar._goods.get_children()
	check(kids.size() == 2, "a badge a worn good: %d" % kids.size())
	var bars: Array = bar.find_children("WearBar", "Control", true, false)
	check(bars.size() == 2, "a bar a worn good: %d" % bars.size())
	if kids.size() == 2 and bars.size() == 2:
		# tools has a picture: the bar under it, as wide as it, and the count beside the two, with the tooltip
		var pip: Control = bars[0].get_parent()
		var pic: Control = pip.get_child(0)
		var count: Control = kids[0].get_child(1)
		check(pic is TextureRect and pip.get_child_count() == 2 and kids[0].get_child(0) == pip, "the tools pip: %s" % [pip.get_children()])
		check(count is Label and (count as Label).text == "2" and count.tooltip_text == "2 tools · the one in use has 59 of 100 left"
				and pic.tooltip_text == count.tooltip_text, "the tools count: %s" % [count])
		var br: Rect2 = bars[0].get_global_rect()
		check(br.size.x <= pic.get_global_rect().size.x + 0.5 and br.position.y >= pic.get_global_rect().end.y - 0.5,
				"the bar isn't under the picture alone: %s / %s" % [br, pic.get_global_rect()])
		check(count.get_global_rect().position.x >= br.end.x - 0.5, "the bar runs under the count: %s / %s" % [br, count.get_global_rect()])
		# a hoe has no picture yet: its pill is the pip, the bar under it, the warning red at 20
		var pill: Control = bars[1].get_parent().get_child(0)
		check(pill is Label and (pill as Label).text == "hoes 3" and pill.tooltip_text == "3 hoes · the one in use has 20 of 100 left",
				"the hoe's pill: %s" % [pill])
	bar.show_goods({"tools": 2}, tbl)
	check(bar.find_children("WearBar", "Control", true, false).is_empty() and bar._goods.get_child_count() == 2,
			"an unworn good got a bar, or lost its picture and count")
	bar.free()


func _pocket_click() -> void:
	## A press on the chip of a thing in your hands, on the strip in the tree: the engine's own `drop` (or `use`),
	## never a hand-over to whom stands beside you, and never a list.
	var pb = Pockets.new()
	pb.build()
	root.add_child(pb)
	await process_frame
	var pc := FakeCtl.new()
	pc.client.view = {"tick": 50, "food": 1, "coin": 2, "carried": [{"id": 30, "kind": "flower"}],
			"offer": {"drop": [30], "hand": [4]}, "present": [{"id": 4, "pos": [1, 1]}]}
	pb.ctl = pc
	pb._process(0.0)
	var flower: Array = pb.find_children("*", "BaseButton", true, false)
	check(flower.size() == 1, "the flower in hand has no chip: %d" % flower.size())
	if flower.size() == 1:
		flower[0].emit_signal("pressed")
		check(pc.chosen == [["drop", -1, "Put down the flower", 30]], "a click on the flower in hand: %s" % [pc.chosen])
		pc.client.view["offer"] = {"hand": [4]}
		flower[0].emit_signal("pressed")
		check(pc.chosen.size() == 1 and pc.notes == ["Nothing to do with that here."], "a flower only handed: %s %s" % [pc.chosen, pc.notes])
		check(pc.chosen.all(func(c): return str(c[0]) != "hand") and pc.e_items.is_empty(), "a pockets click handed or listed")
	pb.free()


func _click(c: Control) -> void:
	## A real left click at the middle of `c`, through the window's own input (a pointer move, a press, a release).
	var at := c.get_global_rect().get_center()
	var mv := InputEventMouseMotion.new()
	mv.position = at
	mv.global_position = at
	root.push_input(mv)
	for down in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_LEFT
		ev.pressed = down
		ev.position = at
		ev.global_position = at
		root.push_input(ev)


func _remedy_click() -> void:
	## P1-1: sick with a remedy in your pockets, and the view offering take_remedy: the remedy and the sick badge are
	## chips (its picture, its count; the sick emote) that say what a click does, and a real click on either sends the
	## engine's own take_remedy through the controller, as a goods act (_choose_good, no good named), never a thing's
	## act, a note or a list. The offer gone: a press before the strip redraws sends nothing, and once it redraws both
	## are the plain badges they were, no button among them, a click on them sending nothing. The offer back: chips.
	var tbl := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "wood", "price": 2, "maker_role": "farmer", "use": "work", "user_roles": ["crafter"]},
		{"id": "remedy", "label": "remedy", "plural": "remedies", "price": 4, "maker_role": "healer", "use": "sick", "user_roles": []}]}})
	check(Pockets.remedy_offered({"take_remedy": []}) and not Pockets.remedy_offered({"buy_good": [4], "use": [9]})
			and not Pockets.remedy_offered({}) and not Pockets.remedy_offered(null) and not Pockets.remedy_offered([]), "remedy_offered")
	check(Pockets.remedy_tip(1, "remedy") == "1 remedy · Click to take a remedy" and Pockets.remedy_tip(2, "remedies") == "2 remedies · Click to take a remedy",
			"the remedy chip's words: %s / %s" % [Pockets.remedy_tip(1, "remedy"), Pockets.remedy_tip(2, "remedies")])
	var taking := Pockets.body_items({"sick": 2, "need": ["wood"]}, tbl, true)
	check(taking.size() == 2 and taking[0]["kind"] == "sick" and taking[0]["tip"] == "Sick, 2 days left · Click to take a remedy"
			and bool(taking[0]["take"]) and taking[1]["kind"] == "need" and not bool(taking[1]["take"]), "the badges with a remedy offered: %s" % [taking])
	var plain := Pockets.body_items({"sick": 1}, tbl)
	check(plain.size() == 1 and plain[0]["tip"] == "Sick, 1 day left" and not bool(plain[0]["take"]), "the sick badge with no offer: %s" % [plain])
	var was_size: Vector2i = root.size
	root.size = Vector2i(1280, 800)  # a screen's size: the strip at its foot, where a click lands on what it drew
	var pb = Pockets.new()
	pb.build()
	root.add_child(pb)
	var pc := FakeCtl.new()
	pc.goods_tbl = tbl
	pc.client.view = {"tick": 50, "food": 2, "coin": 3, "goods": {"wood": 1, "remedy": 1}, "sick": 2, "need": [], "offer": {"take_remedy": []}}
	pb.ctl = pc
	for _i in 4:
		await process_frame
	var chips: Array = pb.find_children("*", "BaseButton", true, false)
	var remedy = pb.find_child("Remedy", true, false)
	var badge = pb.find_child("Sick", true, false)
	check(pb.visible and chips.size() == 2 and remedy is Button and badge is Button, "the remedy and the sick badge as chips: %s"
			% [chips.map(func(b): return str(b.name))])
	if chips.size() == 2 and remedy is Button and badge is Button:
		check(remedy.get_parent() == pb._goods and remedy.text == "1" and remedy.icon != null
				and remedy.tooltip_text == "1 remedy · Click to take a remedy", "the remedy chip: '%s' '%s'" % [remedy.text, remedy.tooltip_text])
		check(badge.get_parent() == pb._body and badge.icon != null and badge.tooltip_text == "Sick, 2 days left · Click to take a remedy",
				"the sick chip: '%s'" % badge.tooltip_text)
		check(chips.all(func(b): return b.focus_mode == Control.FOCUS_NONE and b.mouse_filter == Control.MOUSE_FILTER_STOP and not b.disabled),
				"a remedy chip takes the keys, or no click")
		check(pb._goods.get_children().filter(func(c): return c is TextureRect).size() == 1, "the wood badge went with the remedy's chip")
		_click(remedy)
		check(pc.calls == [["take_remedy", ""]] and pc.good_labels == ["Take a remedy"], "a click on your remedy: %s %s" % [pc.calls, pc.good_labels])
		_click(badge)
		check(pc.calls == [["take_remedy", ""], ["take_remedy", ""]], "a click on the sick badge: %s" % [pc.calls])
		check(pc.chosen.is_empty() and pc.notes.is_empty() and pc.e_items.is_empty(), "a remedy click went another way: %s %s" % [pc.chosen, pc.notes])
		pc.client.view["offer"] = {}  # taken, or well again: the offer is gone before the strip redraws
		remedy.emit_signal("pressed")
		badge.emit_signal("pressed")
		check(pc.calls.size() == 2 and pc.chosen.is_empty() and pc.notes.is_empty(), "a press with the offer gone: %s %s" % [pc.calls, pc.notes])
	# no offer (still sick, the remedy still in your pockets): the badges as before, and a click on them sends nothing
	pc.client.view["offer"] = {}
	for _i in 3:
		await process_frame
	check(pb.find_children("*", "BaseButton", true, false).is_empty() and pb.find_child("Remedy", true, false) == null
			and pb.find_child("Sick", true, false) == null, "a badge is a button with no offer")
	var pics: Array = pb._goods.get_children().filter(func(c): return c is TextureRect)
	var sick_badge: Control = pb._body.get_child(0) if pb._body.get_child_count() > 0 else null
	check(pics.size() == 2 and (pics[1] as Control).tooltip_text == "1 remedy" and sick_badge is PanelContainer
			and sick_badge.tooltip_text == "Sick, 2 days left", "the plain badges: %s, %s" % [pics.map(func(c): return c.tooltip_text), sick_badge])
	if pics.size() == 2 and sick_badge != null:
		_click(pics[1])
		_click(sick_badge)
		check(pc.calls.size() == 2 and pc.chosen.is_empty() and pc.notes.is_empty(), "a click on a plain badge sent %s %s" % [pc.calls, pc.notes])
	# the offer back: chips again
	pc.client.view["offer"] = {"take_remedy": []}
	for _i in 3:
		await process_frame
	check(pb.find_children("*", "BaseButton", true, false).size() == 2, "the offer back, and no chips")
	pb.free()
	root.size = was_size


func _no_e_hint() -> void:
	## P2-2, and 2026-12-20's Stardew shop: the stall's page names no E, number or Shift (the clean view teaches none):
	## its keys line says to click and Esc, its tooltips name no key, and E, 1 or 0 do nothing on it; a real click on a
	## chip buys or sells, and Esc puts it away. Its source holds no E-close words to show anywhere.
	var tbl := GoodsTable.from_welcome({"world": {"goods": [
		{"id": "wood", "price": 2, "maker_role": "farmer", "use": "work", "user_roles": ["crafter"]}]}})
	GoodsTable.use(tbl)
	var ctl := FakeCtl.new()
	ctl.goods_tbl = tbl
	ctl.client.view = {"tick": 80, "coin": 9, "food": 6, "goods": {}, "prices": {"wood": 2}, "stall": {"wood": 5},
			"offer": {"buy_at_stall": ["wood"], "sell_food": [2]}, "food_price": 3}
	var page = StallUI.new()
	page.ctl = ctl
	page.build()
	root.add_child(page)
	var was_size := root.size
	root.size = Vector2i(1024, 640)
	page.open()
	check(page.is_open() and not page.food.is_empty(), "the stall page with its food row didn't open")
	for _i in 3:
		await process_frame
	var said := []
	for c in [page] + page.find_children("*", "Control", true, false):
		said.append(str((c as Control).tooltip_text))
		if c is Label or c is Button:
			said.append(str(c.text))
	check(said.has(StallUI.HINT) and StallUI.HINT == "Click to buy or sell · Esc to close" and said.has(StallUI.CLOSE_TIP)
			and StallUI.CLOSE_TIP == "Put the stall away (Esc)", "the stall's keys line and close tip: %s" % [said])
	var keyish := RegEx.create_from_string("\\(\\d\\)|Shift|\\b\\d-\\d\\b|^\\d (Buy|Sell)")
	for s in said:
		check(not ("E / " in s or "E or " in s or "(E)" in s or "E close" in s), "the stall's page names E: '%s'" % s)
		check(keyish.search(s) == null, "the stall's page names a number key or Shift: '%s'" % s)
	var src := FileAccess.get_file_as_string("res://scripts/stall_ui.gd")
	var rx := RegEx.create_from_string("\"[^\"\\n]*\\bE (/|or) [^\"\\n]*\"")
	check(src != "" and rx.search(src) == null, "stall_ui.gd still says an E-close: %s" % (rx.search(src).get_string() if rx.search(src) != null else ""))
	check(not page.key(key(KEY_E)) and not page.key(key(KEY_1)) and not page.key(key(KEY_0)) and page.is_open() and ctl.calls.is_empty(),
			"E, 1 or 0 did something on the page: %s" % [ctl.calls])
	var sold := []
	page.sell_food.connect(func(n): sold.append(n))
	var buy = page.find_child("BuyWood", true, false)
	var one = page.find_child("SellFood1", true, false)
	check(buy is Button and one is Button and (buy as Button).get_global_rect().size.x > 0.0, "the chips aren't drawn: %s %s" % [buy, one])
	if buy is Button and one is Button:
		_click(buy)  # a real click, through the window's input
		_click(one)
		await process_frame
		check(ctl.calls == [["buy_at_stall", "wood"]] and sold == [1], "a real click on Buy and on Sell 1: %s %s" % [ctl.calls, sold])
	var gone := key(KEY_ESCAPE)
	check(page.key(gone) and not page.is_open(), "Esc didn't put the page away")
	page.free()
	root.size = was_size
	GoodsTable.use(null)


func _init() -> void:
	for view in [Vector2(1280, 800), Vector2(1024, 640), Vector2(1600, 900), Vector2(800, 600), Vector2(2560, 1440), Vector2(640, 480)]:
		for want in [120.0, 380.0, 900.0]:
			for left in [0.0, 180.0, 420.0]:
				var r := Pockets.layout_rect(view, want, left)
				var w: float = view.x
				var h: float = view.y
				var corner_free := Rect2(Vector2(w - 330, h - 290), Vector2(316, 230))  # check_frame.py's lower right
				check(r.position.y >= h - 52 and r.end.y <= h, "%s: the strip leaves the foot: %s" % [view, r])
				check(r.size.y >= 40 and r.size.y <= 44, "%s: the strip's height %s" % [view, r.size.y])
				# never left of `left`, but on a narrow screen, where it slides over the keys' plate's tail only so far as
				# its want needs to stay whole (never left of LEFT_MIN)
				var slid: bool = w < Pockets.NARROW and r.position.x < left and r.size.x >= minf(want, w - 10.0 - 180.0)
				check(r.position.x >= 180 and (r.position.x >= left or slid), "%s (left %s): the strip starts at %s" % [view, left, r.position.x])
				if w < Pockets.NARROW and want <= w - 10.0 - 180.0:  # a want that fits past LEFT_MIN is whole there
					check(r.size.x >= want and r.end.x <= w - 10.0, "%s (left %s): a narrow screen cut the strip: %s" % [view, left, r])
				check(not r.intersects(corner_free), "%s: the strip enters the lower right corner: %s" % [view, r])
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

	# a click on a carried thing: put down where the server offers it, else used, else nothing; never handed over
	# (a hand-over is said in words), whoever is beside you or in a conversation
	check(Pockets.pocket_act({"drop": [30], "use": [30], "hand": [4]}, 30) == "drop", "a carried flower isn't put down")
	check(Pockets.pocket_act({"use": [40.0], "hand": [4]}, 40) == "use", "a usable thing isn't used (JSON's floats)")
	check(Pockets.pocket_act({"hand": [4], "take": [30]}, 30) == "", "a thing only handed or taken did something")
	check(Pockets.pocket_act({}, 30) == "" and Pockets.pocket_act(null, 30) == "", "no offer did something")
	check(not _has_static(Pockets, "can_hand"), "pockets_bar can still hand a thing to someone")

	_slice_b()
	await _wear()
	await _pocket_click()
	await _remedy_click()
	await _no_e_hint()

	if bad.is_empty():
		print("pockets: ok (at the foot, right of the keys, clear of the lower right corner at every size; a chip a kind; no chip takes the keys;"
				+ " a click puts a thing down or uses it, never hands it;"
				+ " sick and need badges; the goods stall's page, its spot, its clicked chips, its receipt's foot and its crates; wear under the"
				+ " first pip; a click on your remedy or the sick badge takes it while offered, and nothing without the offer; no E, number or"
				+ " Shift on the stall's page, its chips clicked for real)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
