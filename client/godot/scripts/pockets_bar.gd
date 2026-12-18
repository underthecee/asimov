# Lane 4 slice C: your pockets, a small warm strip at the foot of the clean view: your food and coin, and each thing
# in your hands (--things worlds), from the view the server sent your body. A thing is a chip: with a conversation
# open on someone the server lets you hand things to, a press hands it to them (C3's second press still gives it);
# otherwise it opens the E list on that thing. In a --goods world (economy-1) your goods follow your coin, each its
# picture and count from the welcome's table (goods_table.gd; a good with no picture yet is a labelled badge); a
# world without goods shows exactly what it did. The strip keeps to the bottom 50 pixels, right of the keys' plate,
# so the lower right stays clear for the E list (check_frame.py --clean); on a narrow screen it slides left over the
# keys' plate's tail and packs tighter rather than run off the right edge.
# Lane 7 slice B: in a goods world the body's own state follows its goods: a sick badge while it is sick, and a
# faded badge for each good its work lacks today (the view's `need`: its work goes at half pace).
extends PanelContainer

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const WorkUI := preload("res://scripts/work_ui.gd")

const H := 42.0           # the strip's height
const FOOT := 8.0         # its gap to the bottom edge: it spans h - 50 to h - 8
const LEFT_MIN := 180.0   # never left of this (the keys' plate, check_frame.py's bottom-left region)
const WANT_W := 380.0
const NARROW := 760.0     # a screen narrower than this: a 10 px right margin and tighter padding
const SLIDE_ROOM := 200.0 # less room than this right of the keys' plate: the strip slides over its tail
# the widest the keys' plate at the bottom left gets in the clean view (map_view._draw_game_hud): the strip starts right of it.
# §1.5 #4: E's word there is game_rules.e_label's, of which "work" is the widest (tests/test_game.gd measures them)
const KEY_HINTS := [["Enter", "say your kept line"], ["WASD", "walk"], ["E", "work"], ["M", "map"], ["J", "journal"]]

var ctl = null            # ctl_inhabitant
var _row: HBoxContainer
var _food: Label
var _coin: Label
var _goods: HBoxContainer  # economy-1: a badge a good, hidden in a world without goods
var _body: HBoxContainer   # slice B: sick, and the goods the body's work lacks today; hidden without goods
var _key := ""
var _narrow := false


static func layout_rect(viewport: Vector2, want_w := WANT_W, left_min := LEFT_MIN) -> Rect2:
	## Where the strip goes in a viewport of this size: centred along the foot, never left of `left_min` (nor of
	## LEFT_MIN), kept on the screen, its top 50 pixels above the bottom edge. Where `left_min` leaves it less than
	## SLIDE_ROOM (a narrow screen), it slides left over the keys' plate's tail as far as its want needs, never
	## left of LEFT_MIN, rather than run off the right edge and cut its counts.
	var lo := maxf(left_min, LEFT_MIN)
	var right := viewport.x - (10.0 if viewport.x < NARROW else 14.0)
	if right - lo < minf(want_w, SLIDE_ROOM):
		lo = maxf(LEFT_MIN, minf(lo, right - want_w))
	var w := clampf(want_w, 120.0, maxf(120.0, right - lo))
	var x := maxf(lo, (viewport.x - w) / 2.0)
	if x + w > right:
		x = maxf(lo, right - w)
	return Rect2(Vector2(x, viewport.y - FOOT - H), Vector2(w, H))


static func good_texture(kind: String) -> Texture2D:
	## A good's 16 px picture from art.gd's goods sheet, as a texture; null for a good with none yet.
	var sheet := Art.tex("goods")
	if sheet == null or not Art.GOODS.has(kind):
		return null
	var at := AtlasTexture.new()
	at.atlas = sheet
	at.region = Rect2(int(Art.GOODS[kind]) * 16, 0, 16, 16)
	return at


static func goods_items(goods: Dictionary, tbl) -> Array:
	## Your goods as badges, in the table's order: [{id, n, label, icon (has a picture)}]; [] without goods.
	var t = tbl if tbl != null else GoodsTable.new()
	var out := []
	for id in t.sorted_ids(goods):
		var n := int(goods[id])
		out.append({"id": id, "n": n, "label": t.label(id, n), "icon": good_texture(id) != null})
	return out


static func items(carried: Array) -> Array:
	## The things in your hands, one chip a kind with its count: [{kind, id (the lowest), n}], in the view's order.
	var out := []
	var at := {}
	for c in carried:
		var kind := str(c.get("kind", ""))
		if at.has(kind):
			out[at[kind]]["n"] += 1
			out[at[kind]]["id"] = mini(int(out[at[kind]]["id"]), int(c["id"]))
			continue
		at[kind] = out.size()
		out.append({"kind": kind, "id": int(c["id"]), "n": 1})
	return out


static func thing_texture(kind: String) -> Texture2D:
	## A thing's 16 px picture from art.gd's sheet, as a texture a button can hold; null for a kind with none.
	var sheet := Art.tex("things")
	if sheet == null or not Art.THINGS.has(kind):
		return null
	var at := AtlasTexture.new()
	at.atlas = sheet
	at.region = Rect2(int(Art.THINGS[kind]) * 16, 0, 16, 16)
	return at


func build() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	var sb := Look.box(Color(Look.DOCK_INK, 0.92), Color(Look.DOCK_BRACKET, 0.45), 2, 1, 6)
	sb.set_content_margin_all(6)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	add_theme_stylebox_override("panel", sb)
	mouse_filter = Control.MOUSE_FILTER_STOP
	_row = HBoxContainer.new()
	_row.add_theme_constant_override("separation", 8)
	_row.alignment = BoxContainer.ALIGNMENT_CENTER
	add_child(_row)
	_food = _count(_row, "icon_food")
	_coin = _count(_row, "icon_coin")
	_goods = HBoxContainer.new()
	_goods.add_theme_constant_override("separation", 6)
	_goods.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_goods.visible = false
	_row.add_child(_goods)
	_body = HBoxContainer.new()
	_body.add_theme_constant_override("separation", 6)
	_body.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_body.visible = false
	_row.add_child(_body)
	visible = false


func _count(row: HBoxContainer, icon: String) -> Label:
	var t := TextureRect.new()
	t.texture = Art.tex(icon)
	t.custom_minimum_size = Vector2(20, 20)
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(t)
	var l := Label.new()
	l.add_theme_color_override("font_color", Look.DOCK_TEXT)
	l.add_theme_font_override("font", Look.bold())
	l.add_theme_font_size_override("font_size", Look.FS)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(l)
	return l


func _process(_delta: float) -> void:
	if ctl == null or ctl.client == null:
		return
	var v: Dictionary = ctl.client.view
	var convo = ctl.get("convo")
	var convo_open: bool = convo != null and convo.has_method("is_open") and convo.is_open()
	visible = not v.is_empty() and not convo_open
	if not visible:
		return
	var carried: Array = v.get("carried", [])
	var goods = v.get("goods", {})
	var tbl = ctl.get("goods_tbl")
	var narrow := get_viewport_rect().size.x < NARROW
	if narrow != _narrow:
		_narrow = narrow
		_pad(narrow)
	var words_only := bool(ctl.get("words_only"))
	var wear = v.get("wear", {})
	var key := JSON.stringify([int(v.get("food", 0)), int(v.get("coin", 0)), carried, goods,
			tbl.rows.size() if tbl != null else 0, int(v.get("sick", 0)), v.get("need", []), wear, words_only])
	if key != _key:
		_key = key
		_food.text = str(int(v.get("food", 0)))
		_coin.text = str(int(v.get("coin", 0)))
		show_goods(goods if goods is Dictionary else {}, tbl, wear if wear is Dictionary else {})
		show_body(v, tbl)
		for c in _row.get_children().slice(6):
			_row.remove_child(c)
			c.queue_free()
		for it in items(carried):
			var b := Look.chip("%s%s" % [str(it["kind"]), " ×%d" % int(it["n"]) if int(it["n"]) > 1 else ""])
			b.icon = thing_texture(str(it["kind"]))
			b.tooltip_text = "See what you can do with it." if words_only else "Hand it to whom you are talking with, or see what you can do with it."
			b.pressed.connect(_on_item.bind(int(it["id"]), str(it["kind"])))
			_row.add_child(b)
	var want := 0.0
	for c in _row.get_children():
		if (c as Control).visible:
			want += (c as Control).get_combined_minimum_size().x + float(_row.get_theme_constant("separation"))
	var keys_w: float = Look.keys_width(KEY_HINTS) + 24.0 + 12.0 + 14.0
	var r := layout_rect(get_viewport_rect().size, want + 24.0, keys_w)
	if position != r.position or size != r.size:
		position = r.position
		size = r.size


func show_goods(goods: Dictionary, tbl, wear: Dictionary = {}) -> void:
	## economy-1: a badge a good you have, after your coin: its picture and count, or for a good with no picture
	## yet a small pill with its name and count. In a wear world (engine 98+), a tool with durability in `wear`
	## shows a thin 3px life bar under its picture alone (green -> amber -> red when low): `wear` is the life left
	## in the one in hand, the rest of the stack being whole (§1.5 #9), as its tooltip says. Nothing without goods.
	for c in _goods.get_children():
		_goods.remove_child(c)
		c.queue_free()
	for it in goods_items(goods, tbl):
		var gid := str(it["id"])
		var has_wear := wear.has(gid)
		var pct := clampi(int(wear.get(gid, 100)), 0, 100)
		var tip := wear_tip(int(it["n"]), str(it["label"]), pct) if has_wear else "%d %s" % [int(it["n"]), str(it["label"])]
		var host: Control = _goods
		var pip_host: Control = _goods  # where the picture (or the pill) goes: over the bar, for a worn good
		if has_wear:
			var badge := HBoxContainer.new()  # one child of the strip a worn good: its pip over the bar, then its count
			badge.add_theme_constant_override("separation", 4)
			badge.alignment = BoxContainer.ALIGNMENT_CENTER
			badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_goods.add_child(badge)
			var pip := VBoxContainer.new()
			pip.add_theme_constant_override("separation", 1)
			pip.alignment = BoxContainer.ALIGNMENT_CENTER
			pip.mouse_filter = Control.MOUSE_FILTER_IGNORE
			badge.add_child(pip)
			host = badge
			pip_host = pip
		if it["icon"]:
			var t := TextureRect.new()
			t.texture = good_texture(gid)
			t.custom_minimum_size = Vector2(18, 18)
			t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			t.tooltip_text = tip
			pip_host.add_child(t)
			var l := _label(str(int(it["n"])))
			if has_wear and pct <= WorkUI.LOW_WEAR:
				l.add_theme_color_override("font_color", Look.BAD)
			l.tooltip_text = tip
			host.add_child(l)
		else:
			var pill := _label("%s %d" % [str(it["label"]), int(it["n"])])
			var sb := Look.box(Color(Look.DOCK_INK.lightened(0.08)),
					Look.BAD if (has_wear and pct <= WorkUI.LOW_WEAR) else Color(Look.DOCK_BRACKET, 0.45), 2, 1, 0)
			sb.content_margin_left = 6
			sb.content_margin_right = 6
			pill.add_theme_stylebox_override("normal", sb)
			pill.add_theme_font_size_override("font_size", Look.FS_SMALL)
			pill.tooltip_text = tip
			pip_host.add_child(pill)
		if has_wear:
			var bar := Control.new()
			bar.name = "WearBar"
			bar.custom_minimum_size = Vector2(18 if it["icon"] else 26, 3)
			bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
			var p_val := pct
			bar.draw.connect(func():
				bar.draw_rect(Rect2(Vector2.ZERO, bar.size), Color(0.14, 0.16, 0.22, 0.9))
				bar.draw_rect(Rect2(Vector2.ZERO, Vector2(bar.size.x * float(p_val) / 100.0, bar.size.y)), WorkUI.wear_color(p_val)))
			pip_host.add_child(bar)
	_goods.visible = _goods.get_child_count() > 0


static func wear_tip(n: int, label: String, pct: int) -> String:
	## §1.5 #9: a worn good's tooltip: how many, and the life left in the one in use, of 100 (view.wear's scale).
	return "%d %s · the one in use has %d of 100 left" % [n, label, clampi(pct, 0, 100)]


static func emote_texture(name: String) -> Texture2D:
	## One of art.gd's emotes (EMOTES: "sick" is its eleventh cell), 16 px, as a texture; null with none.
	var sheet := Art.tex("emote")
	if sheet == null or not Art.EMOTES.has(name):
		return null
	var at := AtlasTexture.new()
	at.atlas = sheet
	at.region = Rect2(int(Art.EMOTES[name]) * 16, 0, 16, 16)
	return at


static func body_items(v: Dictionary, tbl) -> Array:
	## The body's own badges after its goods, from its view: {kind: "sick", n, tip} while sick, then {kind: "need",
	## id, tip} a good its work lacks today. [] in a world without goods.
	if tbl == null or tbl.is_empty():
		return []
	var out := []
	var sick := int(v.get("sick", 0)) if typeof(v.get("sick", 0)) in [TYPE_INT, TYPE_FLOAT] else 0
	if sick > 0:
		out.append({"kind": "sick", "n": sick, "tip": "Sick, %d %s left" % [sick, "day" if sick == 1 else "days"]})
	var need = v.get("need", [])
	if need is Array:
		for id in need:
			out.append({"kind": "need", "id": str(id), "tip": "No %s today: work at half pace" % tbl.label(str(id), 2)})
	return out


func show_body(v: Dictionary, tbl) -> void:
	## Slice B: the sick badge and a faded badge with a warm red foot for each good the body's work lacks today.
	for c in _body.get_children():
		_body.remove_child(c)
		c.queue_free()
	for it in body_items(v, tbl):
		var badge := PanelContainer.new()
		var sb := StyleBoxFlat.new()
		sb.bg_color = Color(0, 0, 0, 0)
		sb.content_margin_left = 1
		sb.content_margin_right = 1
		if str(it["kind"]) == "need":
			sb.border_width_bottom = 2
			sb.border_color = Color(Look.BAD, 0.9)
		badge.add_theme_stylebox_override("panel", sb)
		badge.tooltip_text = str(it["tip"])
		badge.mouse_filter = Control.MOUSE_FILTER_PASS
		var pic := emote_texture("sick") if str(it["kind"]) == "sick" else good_texture(str(it["id"]))
		if pic != null:
			var t := TextureRect.new()
			t.texture = pic
			t.custom_minimum_size = Vector2(18, 18)
			t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			t.mouse_filter = Control.MOUSE_FILTER_IGNORE
			badge.add_child(t)
		else:
			var l := _label(str(it.get("id", "sick")).replace("_", " "))
			l.add_theme_font_size_override("font_size", Look.FS_SMALL)
			l.mouse_filter = Control.MOUSE_FILTER_IGNORE
			badge.add_child(l)
		if str(it["kind"]) == "need":
			badge.get_child(0).modulate.a = 0.4  # a ghost of the good; its red foot stays clear
		_body.add_child(badge)
	_body.visible = _body.get_child_count() > 0


func _label(text: String) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_color_override("font_color", Look.DOCK_TEXT)
	l.add_theme_font_override("font", Look.bold())
	l.add_theme_font_size_override("font_size", Look.FS)
	l.mouse_filter = Control.MOUSE_FILTER_PASS
	return l


func _pad(narrow: bool) -> void:
	## A narrow screen packs the strip a little tighter.
	var sb := get_theme_stylebox("panel") as StyleBoxFlat
	if sb != null:
		sb.content_margin_left = 6 if narrow else 12
		sb.content_margin_right = 6 if narrow else 12
	_row.add_theme_constant_override("separation", 5 if narrow else 8)


static func can_hand(words_only: bool, convo_open: bool, target_id: int, offer: Dictionary) -> bool:
	## Whether pressing a carried thing hands it to the conversation partner: off under --words-only 1.
	if words_only or not convo_open or target_id < 0:
		return false
	var hand = offer.get("hand", [])
	return hand is Array and hand.any(func(x): return int(x) == target_id)


func _on_item(id: int, kind: String) -> void:
	## A thing pressed: handed to whom you are talking with, where the server lets you (unless --words-only 1); else its E list.
	if ctl == null:
		return
	var convo = ctl.get("convo")
	var to: int = int(convo.target_id) if convo != null and convo.visible else -1
	if can_hand(bool(ctl.get("words_only")), convo != null and convo.visible, to, ctl.client.view.get("offer", {})):
		var label := str(Words.THING_HAND.get(kind, "Hand %s to %%s" % kind)) % str(ctl.names.get(to, "them"))
		ctl._choose("hand", to, "", label, id)
		return
	ctl._e_for_thing(id)
