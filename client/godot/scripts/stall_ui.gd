# Lane 7 slice B: the goods stall, a page of warm paper at the right of the clean view while your body stands at the
# market of a --goods --goods-stall world (economy-1 step 3a). A row a good, from goods_table.stall_rows: its
# picture, what the stall holds, what you hold, and two chips, buy at today's price and sell for what the stall pays.
# 1 to 9 buy the row's good, Shift and 1 to 9 sell it, E or Esc put the page away. Each press goes through the
# controller's _choose_good, as the E list's would. The stall's stock is the view's `stall`, which the server sends
# only at the market: the page closes the moment a view comes without it, and never keeps a count of its own.
# Over the map, crates of wares stand beside the goods stall (props): filled from the view's stock at the market,
# covered everywhere else, so the map never shows stock the body can't see.
# P0-3: a foot line under the rows says how the last buy or sale went, from the engine's receipt and never from the
# press ("Sold 1 axe · +3 coin", "Bought 1 hoe · -4 coin", "The stall has no hoes left."); the next receipt
# replaces it, and putting the page away clears it.
# Engine 157 (P1-4, HELD_NO_AUTOSELL): no rule sells the food of a body you hold, so while the view offers `sell_food`
# with food to spare, a food row stands above the goods: what you hold and keep, a chip that sells 1 (0) and one that
# sells all you can spare (Shift+0). A press emits `sell_food(count)`, which the controller sends: the page itself
# sends nothing. Without the offer (E156, or nothing to spare) there is no row, and 0 and Shift+0 are not the page's.
extends PanelContainer

signal sell_food(count: int)  # a press on the food row: the controller sends sell_food naming this `count`

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")

const TOP := 96.0        # the page's top edge, under the status plate's row
const RIGHT := 14.0      # its gap to the right edge
const FOOT := 60.0       # its least gap to the bottom edge: clear of the pockets strip
const ICON := 24.0
const CRATE := 0.5       # a crate of wares, in tiles across
const CHROME := 138.0    # the page's height besides its rows: the title, the receipt's and the keys' lines, the margins
const SELL_FOOD := "sell_food"  # Engine 157 (P1-4): the act the food row asks for, whose receipt the foot words too

var ctl = null           # ctl_inhabitant
var rows: Array = []     # the rows shown now (goods_table.stall_rows)
var food := {}           # Engine 157: the food row's numbers now (food_sell_of), {} while there is none
var _last_prices := {}
var _list: VBoxContainer
var _scroll: ScrollContainer
var _key := ""
var _view := Vector2.ZERO
var _foot: Label         # P0-3: the last receipt's words, under the rows
var _pressed := ""       # the good the last press that went out named (a refusal's receipt names none)


# ---------------------------------------------------------------- where the goods stall is (pure, tests/test_pockets.gd)

static func spot_tiles(places: Dictionary, things: Array) -> Dictionary:
	## Which of the market's three stalls (art.gd place_sprites, in tiles) is the goods stall: {i, rect}. The food
	## stall is a thing of kind "stall" (a fixture, in every view of a --things world); the goods stall is the one
	## farthest from it, else the last. {} without a market.
	if not places.has("market"):
		return {}
	var r: Array = places["market"]["rect"]
	var sprites := Art.place_sprites("market", Rect2(float(r[0]), float(r[1]), float(r[2]), float(r[3])), 1.0)
	if sprites.size() < 3:
		return {}
	var foods := []
	for t in things:
		if t is Dictionary and str(t.get("kind", "")) == "stall" and t.get("pos") is Array:
			foods.append(Vector2(float(t["pos"][0]), float(t["pos"][1])) + Vector2(0.5, 0.5))
	var best := 2
	if not foods.is_empty():
		var far := -1.0
		for i in 3:
			var c: Vector2 = (sprites[i]["rect"] as Rect2).get_center()
			var near := INF
			for f in foods:
				near = minf(near, c.distance_to(f))
			if near > far + 0.001:
				far = near
				best = i
	return {"i": best, "rect": sprites[best]["rect"]}


static func screen_rect(places: Dictionary, things: Array, to_screen: Callable, k: float) -> Rect2:
	## The goods stall on screen, as map_view draws the market; an empty rect without one.
	var spot := spot_tiles(places, things)
	if spot.is_empty():
		return Rect2()
	var tr: Rect2 = spot["rect"]
	return Rect2(to_screen.call(tr.position), tr.size * k)


static func crates(v: Dictionary, tbl) -> Array:
	## The crates beside the goods stall, one a good in the table's order (three at most): {id, open, n}. Open with
	## its count only while the view holds the stall's stock (at the market); else covered, its good unsaid.
	var t = tbl if tbl != null else GoodsTable.current
	if t == null or t.is_empty():
		return []
	var stall = v.get("stall")
	var out := []
	for id in t.order.slice(0, 3):
		if stall is Dictionary:
			out.append({"id": id, "open": true, "n": int(stall.get(id, 0))})
		else:
			out.append({"id": "", "open": false, "n": 0})
	return out


static func props(v: Dictionary, places: Dictionary, things: Array, to_screen: Callable, k: float, screen: Vector2) -> Array:
	## Layer 2 of the clean view (map_view.props): the crates of wares in front of the goods stall, each a stand
	## entry {y, rect, draw} sorted in with the people. Only in a world whose goods have a stall.
	var t = GoodsTable.current
	if t == null or t.is_empty() or not places.has("market"):
		return []
	var sr := screen_rect(places, things, to_screen, k)
	if sr.size.x <= 0.0 or not sr.grow(k * 2.0).intersects(Rect2(Vector2.ZERO, screen)):
		return []
	var list := crates(v, t)
	var px := k * CRATE
	var foot := sr.position.y + sr.size.y * Art.STALL_FOOT + px * 0.35
	var out := []
	for i in list.size():
		var c: Dictionary = list[i]
		var x := sr.position.x + sr.size.x * (0.2 + 0.3 * float(i))
		var box := Rect2(Vector2(x - px / 2.0, foot - px * 0.8), Vector2(px, px * 0.8))
		out.append({"y": foot, "rect": box, "draw": func(ci: CanvasItem, a: float): _crate(ci, box, c, a)})
	return out


static func _crate(ci: CanvasItem, box: Rect2, c: Dictionary, a: float) -> void:
	## One crate: slatted wood; open, its good heaped on it (or the bare floor of an empty one); covered, a cloth.
	Art.shadow(ci, Vector2(box.get_center().x, box.end.y), box.size.x * 0.55, box.size.y * 0.16, 0.22 * a)
	var wood := Color(0.55, 0.36, 0.2, a)
	var dark := Color(0.32, 0.2, 0.11, a)
	ci.draw_rect(box, wood)
	ci.draw_rect(box, dark, false, maxf(1.0, box.size.x * 0.06))
	ci.draw_line(Vector2(box.position.x, box.get_center().y), Vector2(box.end.x, box.get_center().y), dark, maxf(1.0, box.size.x * 0.04))
	var lid := Rect2(box.position - Vector2(box.size.x * 0.06, box.size.y * 0.32), Vector2(box.size.x * 1.12, box.size.y * 0.36))
	if not c["open"]:
		ci.draw_rect(lid, Color(0.78, 0.68, 0.5, a))  # covered: a canvas over it, the same on every crate
		ci.draw_rect(lid, Color(0.47, 0.36, 0.24, a), false, 1.0)
		return
	if int(c["n"]) <= 0:
		ci.draw_rect(lid.grow(-lid.size.y * 0.2), Color(0.24, 0.15, 0.08, a))  # empty: you see its floor
		return
	var s := box.size.x * 0.7
	var heap := Rect2(Vector2(box.get_center().x - s / 2.0, box.position.y - s * 0.62), Vector2(s, s))
	if not Art.good_icon(ci, str(c["id"]), heap):
		ci.draw_circle(heap.get_center(), s * 0.3, Color(0.86, 0.7, 0.36, a))


# ---------------------------------------------------------------- the page

func build() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	add_theme_stylebox_override("panel", Look.parchment_panel())
	mouse_filter = Control.MOUSE_FILTER_STOP
	visible = false
	anchor_left = 1.0
	anchor_right = 1.0
	anchor_top = 0.0
	anchor_bottom = 0.0
	offset_top = TOP
	offset_right = -RIGHT
	offset_bottom = TOP
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 8)
	add_child(col)
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 10)
	col.add_child(head)
	var title := Label.new()
	title.text = "Goods Stall"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	title.add_theme_font_override("font", Look.bold())
	title.add_theme_font_size_override("font_size", Look.FS + 5)
	head.add_child(title)
	var close_b := Look.chip("×")
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.tooltip_text = "Put the stall away (E or Esc)"
	close_b.pressed.connect(close)
	head.add_child(close_b)
	_scroll = ScrollContainer.new()
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	col.add_child(_scroll)
	_list = VBoxContainer.new()
	_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_list.add_theme_constant_override("separation", 8)
	_scroll.add_child(_list)
	_foot = Label.new()
	_foot.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
	_foot.add_theme_font_size_override("font_size", Look.FS_SMALL + 1)
	_foot.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_foot.visible = false
	_foot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_foot)
	var hint := Label.new()
	hint.text = "1-9 buy · Shift+1-9 sell · E / Esc close"
	hint.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
	hint.add_theme_font_size_override("font_size", Look.FS_SMALL)
	col.add_child(hint)


func _table():
	return ctl.get("goods_tbl") if ctl != null else null


func _people() -> Array:
	var world = ctl.client.welcome.get("world", {}) if ctl != null and ctl.client != null else {}
	var people = world.get("people", []) if world is Dictionary else []
	return people if people is Array else []


static func list_h(view: Vector2, rows_h: float) -> float:
	## How tall the rows' box is: all of them, or what the screen leaves above the pockets strip (then it scrolls).
	return minf(rows_h, maxf(80.0, view.y - TOP - FOOT - CHROME))


static func layout_rect(view: Vector2, rows_h: float) -> Rect2:
	## Where the page goes on a screen of this size: as wide as the conversation stage, at its right, from TOP down
	## to no lower than FOOT above the bottom edge (the pockets strip and the keys' plate stay clear).
	var w := ConvoStage.width_for(view.x)
	return Rect2(Vector2(view.x - RIGHT - w, TOP), Vector2(w, CHROME + list_h(view, rows_h)))


func relayout() -> void:
	if not is_inside_tree():
		return
	var view := get_viewport_rect().size
	var r := layout_rect(view, _list.get_combined_minimum_size().y)
	offset_left = r.position.x - view.x
	offset_top = TOP
	offset_bottom = TOP
	_scroll.custom_minimum_size.y = list_h(view, _list.get_combined_minimum_size().y)


func open() -> void:
	## The page on the goods stall: only while the view holds its stock (at the market) in a world with goods.
	if ctl == null or ctl.client == null or not ctl.client.view.has("stall"):
		return
	var tbl = _table()
	if tbl == null or tbl.is_empty():
		return
	var convo = ctl.get("convo")
	if convo != null and convo.visible:
		convo.close()
	if "e_items" in ctl:
		ctl.e_items = []
	if "e_head" in ctl:
		ctl.e_head = ""
	if "e_sofar" in ctl:
		ctl.e_sofar = ""
	if "deal" in ctl:
		ctl.deal = {}
	if "hover" in ctl:
		ctl.hover = {}
	var was := visible
	visible = true
	_key = ""
	_refresh(ctl.client.view)
	if not was:
		print("stall: open")
		if ctl.get("sfx") != null:
			ctl.sfx.play("page")


func close() -> void:
	if not visible:
		return
	visible = false
	_foot.text = ""
	_foot.visible = false
	print("stall: close")


func foot_text() -> String:
	## What the page's foot says now ("" with no receipt since it opened).
	return _foot.text if _foot != null else ""


func take_receipt(e: Dictionary) -> void:
	## P0-3: a stall receipt of yours, as the engine sent it: its words go in the foot while the page is open,
	## in place of the last ones.
	if not visible or _foot == null:
		return
	_foot.text = receipt_words(e, _table(), _pressed)
	_foot.visible = _foot.text != ""


static func receipt_words(e: Dictionary, tbl, pressed := "") -> String:
	## A stall receipt in the foot's words: what changed hands and the coin it moved, or why not in plain words.
	## `pressed`: the good the last press named, for a refusal (its receipt names no good).
	var d = e.get("data", {})
	if not d is Dictionary:
		return ""
	if str(d.get("action", "")) == SELL_FOOD:
		return food_receipt_words(e)
	var g := GoodsTable.goods_of(e)
	var coin := GoodsTable._n(d.get("coin", 0))
	if bool(d.get("ok", false)):
		var what := GoodsTable.format_goods(g, tbl)
		if what == "":
			return ""
		if str(d.get("why", "")) == "sold good":
			return "Sold %s · +%d coin" % [what, coin]
		return "Bought %s · -%d coin" % [what, coin]
	var good := str(g.keys()[0]) if not g.is_empty() else pressed
	var many := ""
	if good != "":
		many = tbl.label(good, 2) if tbl != null else good.replace("_", " ")
	var one := ""
	if good != "":
		one = tbl.label(good, 1) if tbl != null else good.replace("_", " ")
	match str(d.get("why", "")):
		"none to sell":
			return "The stall has no %s left." % many if many != "" else "The stall has none of that left."
		"no coin":
			return "You don't have enough coin for 1 %s." % one if one != "" else "You don't have enough coin for that."
		"nothing to sell":
			return "You have no %s to sell." % many if many != "" else "You have none of that to sell."
		"stall full":
			return "The stall holds all the %s it can." % many if many != "" else "The stall holds all of that it can."
		"not at market":
			return "You're no longer at the market."
		"not offered":
			return "The stall doesn't trade in %s now." % many if many != "" else "The stall doesn't trade in that now."
	return "That didn't go through."


# ---------------------------------------------------------------- Engine 157 (P1-4): your food to spare (pure)

static func _num(x) -> int:
	## A count as the view or a receipt gives it (an int, or a float after JSON.parse_string), else -1: not known.
	return int(x) if typeof(x) in [TYPE_INT, TYPE_FLOAT] else -1


static func food_sell_of(v: Dictionary) -> Dictionary:
	## The food row's numbers, {have, keep, surplus, price} (-1 for one not known), or {} when there is no row: only
	## while the view offers `sell_food` (at the market, to a body you hold) with food to spare (surplus > 0). Each is
	## `view.food_sell`'s where the view carries one, else read off what Engine 157 sends: the offer's own count
	## (`offer.sell_food`: [surplus]), the view's `food` (what you keep being the rest), and what the market pays for
	## it, a coin under `food_price` (sim_economy._sell_price, with the stall or without it).
	var offer = v.get("offer")
	if not (offer is Dictionary) or not (offer as Dictionary).has(SELL_FOOD):
		return {}
	var fs = v.get("food_sell")
	var f: Dictionary = fs if fs is Dictionary else {}
	var surplus := _num(f.get("surplus"))
	var said = offer[SELL_FOOD]
	if surplus < 0 and said is Array and not (said as Array).is_empty():
		surplus = _num(said[0])
	if surplus <= 0:
		return {}
	var have := _num(f.get("have"))
	if have < 0:
		have = _num(v.get("food"))
	var keep := _num(f.get("keep"))
	if keep < 0 and have >= surplus:
		keep = have - surplus
	var price := _num(f.get("price"))
	if price < 0 and _num(v.get("food_price")) > 0:
		price = _num(v.get("food_price")) - 1
	return {"have": have, "keep": keep, "surplus": surplus, "price": price}


static func market_surplus_nudge(v: Dictionary) -> String:
	## What the E list leads with at the market while you hold food to spare, "Sell your spare food (5)": it opens this
	## page, and never sells by itself. "" when there would be no food row (food_sell_of).
	var f := food_sell_of(v)
	return ("Sell your spare food (%d)" % int(f["surplus"])) if not f.is_empty() else ""


static func food_texts(f: Dictionary) -> Dictionary:
	## The food row's words: {name, held, one, all, one_tip, all_tip}, `all` and its tip "" with only 1 to spare (one
	## chip sells it, and Shift+0 sells the same 1). Without a price, the chips say no coin.
	var surplus := int(f.get("surplus", 0))
	var price := int(f.get("price", -1))
	var have := int(f.get("have", -1))
	var keep := int(f.get("keep", -1))
	var held := "%d food to spare" % surplus
	if have >= 0:
		held = ("You hold %d food" % have) + ((" · keep %d" % keep) if keep >= 0 else "")
	var out := {"name": "Food", "held": held, "one": "Sell 1" + ((" · +%d" % price) if price >= 0 else ""),
			"one_tip": "Sell 1 food to the market%s (0)" % ((" for %d coin" % price) if price >= 0 else ""),
			"all": "", "all_tip": ""}
	if surplus > 1:
		out["all"] = ("Sell %d" % surplus) + ((" · +%d" % (surplus * price)) if price >= 0 else "")
		out["all_tip"] = "Sell the %d food you can spare%s (Shift+0)" % [surplus,
				(" for %d coin" % (surplus * price)) if price >= 0 else ""]
	return out


static func food_receipt_words(e: Dictionary) -> String:
	## A sell_food receipt in the foot's words: "Sold 5 food · +10 coin", or why not ("not that much" says what you
	## hold, where the receipt does).
	var d = e.get("data", {})
	if not d is Dictionary:
		return ""
	if bool(d.get("ok", false)):
		var n := _num(d.get("food"))
		if n <= 0:
			return ""
		var coin := _num(d.get("coin"))
		return ("Sold %d food · +%d coin" % [n, coin]) if coin >= 0 else ("Sold %d food" % n)
	match str(d.get("why", "")):
		"not at market":
			return "You're no longer at the market."
		"nothing to sell":
			return "You have no food to sell."
		"not that much":
			var held := _num(d.get("food"))
			return ("You only have %d food to sell." % held) if held > 0 else "You don't have that much food to sell."
	return "That didn't go through."


static func is_page_receipt(action: String) -> bool:
	## Whether a receipt of yours for `action` is one this page's foot words (take_receipt): the goods stall's acts,
	## and a sale of food.
	return action in GoodsTable.STALL_ACTS or action == SELL_FOOD


func is_open() -> bool:
	return visible


func take_view(v: Dictionary) -> Array:
	## Each view: the price shifts since the last ({id, was, now}, for the controller to float), and the page
	## follows the view, or closes at once if it came without the stall (the body left the market).
	var shifts := []
	if v.get("prices") is Dictionary:
		shifts = GoodsTable.price_shifts(_last_prices, v["prices"], _table())
		_last_prices = (v["prices"] as Dictionary).duplicate()
	if visible:
		if not v.has("stall"):
			close()
		else:
			_refresh(v)
	return shifts


func key(ev: InputEventKey) -> bool:
	## A key while the page is open: E or Esc puts it away; 1 to 9 buy that row's good, Shift with them sells it;
	## with a food row (Engine 157), 0 sells 1 food and Shift+0 all you can spare. True for a key the page took.
	if not is_open() or not ev.pressed or ev.echo:
		return false
	if ev.keycode in [KEY_ESCAPE, KEY_E] or ev.physical_keycode == KEY_E:
		close()
		return true
	if not food.is_empty() and (ev.physical_keycode == KEY_0 or ev.keycode == KEY_0):
		_sell_food_press(int(food["surplus"]) if ev.shift_pressed else 1)
		return true
	var n: int = ev.physical_keycode if ev.physical_keycode >= KEY_1 and ev.physical_keycode <= KEY_9 else ev.keycode
	if n < KEY_1 or n > KEY_9:
		return false
	var i: int = n - KEY_1
	if i >= rows.size():
		return true  # a number with no row: nothing to do, and it walks nowhere either
	var row: Dictionary = rows[i]
	if ev.shift_pressed:
		if bool(row["can_sell"]):
			_sell(row)
	elif bool(row["can_buy"]):
		_buy(row)
	return true


func _buy(row: Dictionary) -> void:
	_press(row)
	ctl._choose_good("buy_at_stall", str(row["id"]), "Buy 1 %s at the goods stall" % str(row["label"]))


func _sell(row: Dictionary) -> void:
	_press(row)
	ctl._choose_good("sell_at_stall", str(row["id"]), "Sell 1 %s to the goods stall" % str(row["label"]))


func _press(row: Dictionary) -> void:
	## The good a press names, kept for its receipt's words: only a press that goes out (none while one is pending).
	if ctl != null and ctl.pending.is_empty():
		_pressed = str(row["id"])


func _sell_food_press(n: int) -> void:
	## A press on the food row (a chip, 0 or Shift+0): emitted for the controller to send, which says why not while
	## an act is pending, as for a good (_choose_good). The page sends nothing itself.
	if n > 0:
		sell_food.emit(n)


static func row_texts(row: Dictionary, i: int) -> Dictionary:
	## A row's words: {name, stock, held, buy, sell}.
	var label := str(row["label"])
	return {"name": label.left(1).to_upper() + label.substr(1), "stock": "Stall: %d" % int(row["stock"]),
			"held": "You: %d" % int(row["held"]), "buy": "%d Buy · %d coin" % [i + 1, int(row["price"])],
			"sell": ("Sell · %d coin" if bool(row["pays_exact"]) else "Sell · %d coin now") % int(row["pays"])}


func _refresh(v: Dictionary) -> void:
	rows = GoodsTable.stall_rows(v, _people(), _table())
	food = food_sell_of(v)
	var busy: bool = ctl != null and not ctl.pending.is_empty()
	var sig := JSON.stringify([rows, busy] if food.is_empty() else [rows, busy, food])
	if sig == _key:
		return
	_key = sig
	for c in _list.get_children():
		_list.remove_child(c)
		c.queue_free()
	if not food.is_empty():
		_list.add_child(_food_row(food, busy))  # Engine 157: above the goods, whose keys stay 1 to 9
	for i in rows.size():
		_list.add_child(_row(rows[i], i, busy))
	relayout()


func _food_row(f: Dictionary, busy: bool) -> Control:
	## Engine 157 (P1-4): the food to spare, as a goods row is drawn: its picture, what you hold and keep, a chip that
	## sells 1 (0) and one that sells all you can spare (Shift+0), left off with only 1 to spare.
	var words := food_texts(f)
	var box := PanelContainer.new()
	box.name = "FoodRow"
	var sb := Look.box(Color(Look.PARCHMENT.darkened(0.06)), Color(Look.PARCHMENT_EDGE, 0.4), 6, 1, 0)
	sb.set_content_margin_all(6)
	box.add_theme_stylebox_override("panel", sb)
	var flow := HFlowContainer.new()
	flow.add_theme_constant_override("h_separation", 10)
	flow.add_theme_constant_override("v_separation", 6)
	box.add_child(flow)
	var pic := Art.tex("icon_food")
	if pic != null:
		var t := TextureRect.new()
		t.texture = pic
		t.custom_minimum_size = Vector2(ICON, ICON)
		t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		t.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		t.mouse_filter = Control.MOUSE_FILTER_IGNORE
		flow.add_child(t)
	var lbl := _label(str(words["name"]), Look.PARCHMENT_INK, true)
	lbl.custom_minimum_size.x = 64.0
	flow.add_child(lbl)
	flow.add_child(_label(str(words["held"]), Look.PARCHMENT_MUTED))
	var sell_chips := [[str(words["one"]), str(words["one_tip"]), 1]]
	if str(words["all"]) != "":
		sell_chips.append([str(words["all"]), str(words["all_tip"]), int(f["surplus"])])
	for c in sell_chips:
		var b := Look.chip(str(c[0]))
		b.focus_mode = Control.FOCUS_NONE
		b.disabled = busy
		b.tooltip_text = str(c[1])
		b.pressed.connect(_sell_food_press.bind(int(c[2])))
		flow.add_child(b)
	return box


func _row(row: Dictionary, i: int, busy: bool) -> Control:
	var words := row_texts(row, i)
	var box := PanelContainer.new()
	var sb := Look.box(Color(Look.PARCHMENT.darkened(0.06)), Color(Look.PARCHMENT_EDGE, 0.4), 6, 1, 0)
	sb.set_content_margin_all(6)
	box.add_theme_stylebox_override("panel", sb)
	var flow := HFlowContainer.new()
	flow.add_theme_constant_override("h_separation", 10)
	flow.add_theme_constant_override("v_separation", 6)
	box.add_child(flow)
	var pic := Pockets.good_texture(str(row["id"]))
	if pic != null:
		var t := TextureRect.new()
		t.texture = pic
		t.custom_minimum_size = Vector2(ICON, ICON)
		t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		t.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		t.mouse_filter = Control.MOUSE_FILTER_IGNORE
		flow.add_child(t)
	var lbl := _label(str(words["name"]), Look.PARCHMENT_INK, true)
	lbl.custom_minimum_size.x = 64.0
	flow.add_child(lbl)
	flow.add_child(_label(str(words["stock"]), Look.PARCHMENT_MUTED))
	flow.add_child(_label(str(words["held"]), Look.PARCHMENT_MUTED))
	var buy := Look.chip(str(words["buy"]))
	buy.focus_mode = Control.FOCUS_NONE
	buy.disabled = busy or not bool(row["can_buy"])
	buy.tooltip_text = "Buy 1 %s for %d coin (%d)" % [str(row["label"]), int(row["price"]), i + 1]
	buy.pressed.connect(_buy.bind(row))
	flow.add_child(buy)
	var sell := Look.chip(str(words["sell"]))
	sell.focus_mode = Control.FOCUS_NONE
	sell.disabled = busy or not bool(row["can_sell"])
	sell.tooltip_text = "Sell 1 %s to the stall (Shift+%d)" % [str(row["label"]), i + 1]
	sell.pressed.connect(_sell.bind(row))
	flow.add_child(sell)
	return box


func _label(text: String, col: Color, bold := false) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_color_override("font_color", col)
	if bold:
		l.add_theme_font_override("font", Look.bold())
	l.add_theme_font_size_override("font_size", Look.FS if bold else Look.FS_SMALL + 1)
	l.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _process(_delta: float) -> void:
	if not visible or ctl == null or ctl.client == null:
		return
	var v: Dictionary = ctl.client.view
	if not v.has("stall"):
		close()
		return
	_refresh(v)  # a pending act greys the chips, and its answer brings them back
	# the rows' height is known once they are laid out (a row wraps on a narrow screen): the box follows it
	if get_viewport_rect().size != _view or not is_equal_approx(_scroll.custom_minimum_size.y,
			list_h(get_viewport_rect().size, _list.get_combined_minimum_size().y)):
		_view = get_viewport_rect().size
		relayout()
