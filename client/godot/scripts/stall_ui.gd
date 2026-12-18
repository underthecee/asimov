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
extends PanelContainer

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

var ctl = null           # ctl_inhabitant
var rows: Array = []     # the rows shown now (goods_table.stall_rows)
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
	## A key while the page is open: E or Esc puts it away; 1 to 9 buy that row's good, Shift with them sells it.
	## True for a key the page took.
	if not is_open() or not ev.pressed or ev.echo:
		return false
	if ev.keycode in [KEY_ESCAPE, KEY_E] or ev.physical_keycode == KEY_E:
		close()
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


static func row_texts(row: Dictionary, i: int) -> Dictionary:
	## A row's words: {name, stock, held, buy, sell}.
	var label := str(row["label"])
	return {"name": label.left(1).to_upper() + label.substr(1), "stock": "Stall: %d" % int(row["stock"]),
			"held": "You: %d" % int(row["held"]), "buy": "%d Buy · %d coin" % [i + 1, int(row["price"])],
			"sell": ("Sell · %d coin" if bool(row["pays_exact"]) else "Sell · %d coin now") % int(row["pays"])}


func _refresh(v: Dictionary) -> void:
	rows = GoodsTable.stall_rows(v, _people(), _table())
	var busy: bool = ctl != null and not ctl.pending.is_empty()
	var sig := JSON.stringify([rows, busy])
	if sig == _key:
		return
	_key = sig
	for c in _list.get_children():
		_list.remove_child(c)
		c.queue_free()
	for i in rows.size():
		_list.add_child(_row(rows[i], i, busy))
	relayout()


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
