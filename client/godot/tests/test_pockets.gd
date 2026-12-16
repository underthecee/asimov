# Headless, no server:  godot --headless --path client/godot --script res://tests/test_pockets.gd
# The pockets strip (pockets_bar.gd; Lane 4 slice C): it keeps to the foot of the screen, right of the keys' plate,
# and out of the lower right where the E list opens (check_frame.py --clean), at any window size; what you carry
# is a chip a kind; and none of its buttons takes the keys.
# Lane 7 slice B: the strip's sick and need badges, and the goods stall's page (stall_ui.gd): which of the market's
# stalls is the goods stall, its rows only at the market, where the page sits, its keys, its crates of wares.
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
	var e_head := ""
	var e_sofar := ""
	var deal := {}
	var hover := {}

	func _choose_good(action: String, good: String, _label: String) -> void:
		calls.append([action, good])


static func key(code: int, shift := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.pressed = true
	ev.shift_pressed = shift
	return ev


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
	var words := StallUI.row_texts(rows[1], 1)
	check(words["name"] == "Tools" and words["stock"] == "Stall: 0" and words["held"] == "You: 1" and words["buy"] == "2 Buy · 4 coin",
			"a row's words: %s" % [words])
	check(words["sell"].begins_with("Sell · ") and words["sell"].ends_with(" coin"), "the sell chip: %s" % words["sell"])
	check(StallUI.row_texts({"label": "remedy", "stock": 1, "held": 0, "price": 5, "pays": 4, "pays_exact": false}, 2)["sell"] == "Sell · up to 4 coin",
			"an inexact pay")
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
	ctl.e_items = [{"label": "Buy food at the stall", "action": "use", "thing": 9}]
	ctl.e_head = "Deal with Ari"
	ctl.e_sofar = "Give 1 coin"
	ctl.deal = {"shape": "buy"}
	ctl.hover = {"kind": "goods_stall", "label": "Click to trade · Goods stall"}
	page.open()
	check(page.is_open() and page.rows.size() == 3, "the page at the market: %d rows" % page.rows.size())
	check(ctl.e_items.is_empty() and ctl.deal.is_empty() and ctl.e_head == "" and ctl.e_sofar == "" and ctl.hover.is_empty(),
			"opening the stall page left an E list, deal or hover behind")
	var chips: Array = page.find_children("*", "BaseButton", true, false)
	check(chips.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a stall chip takes the keys")
	check(chips.size() == 7, "the page's chips (two a row and the close): %d" % chips.size())
	# the keys: 1 to 9 buy, Shift sells, a row the stall can't serve does nothing, E and Esc put it away
	check(page.key(key(KEY_1)) and ctl.calls == [["buy_at_stall", "wood"]], "1 buys wood: %s" % [ctl.calls])
	check(page.key(key(KEY_2)) and ctl.calls.size() == 1, "2 bought tools the stall hasn't: %s" % [ctl.calls])
	check(page.key(key(KEY_2, true)) and ctl.calls[-1] == ["sell_at_stall", "tools"], "Shift+2 sells tools: %s" % [ctl.calls])
	check(page.key(key(KEY_1, true)) and ctl.calls.size() == 2, "Shift+1 sold wood you don't have: %s" % [ctl.calls])
	check(page.key(key(KEY_3)) and ctl.calls[-1] == ["buy_at_stall", "remedy"], "3 buys a remedy: %s" % [ctl.calls])
	check(page.key(key(KEY_9)) and ctl.calls.size() == 3, "9 with three rows: %s" % [ctl.calls])
	check(not page.key(key(KEY_M)) and not page.key(key(KEY_W)), "the page took a key it has no use for")
	var echo := key(KEY_1)
	echo.echo = true
	check(not page.key(echo) and ctl.calls.size() == 3, "a held key bought again")
	check(page.key(key(KEY_E)) and not page.is_open(), "E didn't put the page away")
	check(not page.key(key(KEY_1)) and ctl.calls.size() == 3, "a closed page took 1")
	page.open()
	check(page.key(key(KEY_ESCAPE)) and not page.is_open(), "Esc didn't put the page away")
	# a view's prices: shifts after the first; a view without the stall closes an open page at once
	page.open()
	check(page.take_view(at_market).is_empty(), "shifts from the first prices")
	var quoted := at_market.duplicate(true)
	quoted["sell_prices"] = {"tools": 3, "remedy": 2}
	check(page.take_view(quoted).is_empty(), "a new sell price changed the buy price")
	chips = page.find_children("*", "BaseButton", true, false)
	check(chips.any(func(b): return b.text == "3 Buy · 4 coin" and not b.disabled)
			and chips.any(func(b): return b.text == "Sell · 2 coin" and b.disabled),
			"both prices should be visible with no remedy to sell")
	check(chips.any(func(b): return b.text == "2 Buy · 4 coin" and b.disabled)
			and chips.any(func(b): return b.text == "Sell · 3 coin" and not b.disabled),
			"both prices should be visible when the stall has no tools")
	var dearer := at_market.duplicate(true)
	dearer["prices"]["wood"] = 3
	check(page.take_view(dearer) == [{"id": "wood", "was": 2, "now": 3}] and page.is_open(), "a price shift: %s" % [page.take_view(dearer)])
	page.take_view(away)
	check(not page.is_open() and page.take_view(away).is_empty(), "the page stayed open, or shifted, away from the market")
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


func _init() -> void:
	for view in [Vector2(1280, 800), Vector2(1024, 640), Vector2(1600, 900), Vector2(800, 600), Vector2(2560, 1440), Vector2(640, 480)]:
		for want in [120.0, 380.0, 900.0]:
			for left in [0.0, 180.0, 420.0]:
				var r := Pockets.layout_rect(view, want, left)
				var w: float = view.x
				var h: float = view.y
				var deal_free := Rect2(Vector2(w - 330, h - 290), Vector2(316, 230))  # check_frame.py's lower right
				check(r.position.y >= h - 52 and r.end.y <= h, "%s: the strip leaves the foot: %s" % [view, r])
				check(r.size.y >= 40 and r.size.y <= 44, "%s: the strip's height %s" % [view, r.size.y])
				check(r.position.x >= 180 and r.position.x >= left, "%s (left %s): the strip starts at %s" % [view, left, r.position.x])
				check(not r.intersects(deal_free), "%s: the strip enters the E list's corner: %s" % [view, r])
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

	# words-only switch: suppresses pockets hand-over to a conversation partner
	check(Pockets.can_hand(false, true, 4, {"hand": [4]}), "pockets can_hand off when buttons enabled")
	check(not Pockets.can_hand(true, true, 4, {"hand": [4]}), "pockets can_hand stayed on under words-only")
	check(not Pockets.can_hand(false, false, 4, {"hand": [4]}), "pockets can_hand without open convo")

	_slice_b()

	if bad.is_empty():
		print("pockets: ok (at the foot, right of the keys, clear of the E list's corner at every size; a chip a kind; no chip takes the keys;"
				+ " sick and need badges; the goods stall's page, its spot, its keys and its crates)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
