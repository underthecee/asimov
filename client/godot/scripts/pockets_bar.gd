# Lane 4 slice C: your pockets, a small warm strip at the foot of the clean view: your food and coin, and each thing
# in your hands (--things worlds), from the view the server sent your body. A thing is a chip: with a conversation
# open on someone the server lets you hand things to, a press hands it to them (C3's second press still gives it);
# otherwise it opens the E list on that thing. The strip keeps to the bottom 50 pixels, right of the keys' plate,
# so the lower right stays clear for the E list (check_frame.py --clean).
extends PanelContainer

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")

const H := 42.0           # the strip's height
const FOOT := 8.0         # its gap to the bottom edge: it spans h - 50 to h - 8
const LEFT_MIN := 180.0   # never left of this (the keys' plate, check_frame.py's bottom-left region)
const WANT_W := 380.0
# the widest the keys' plate at the bottom left gets in the clean view (map_view._draw_game_hud): the strip starts right of it
const KEY_HINTS := [["Enter", "say your kept line"], ["WASD", "walk"], ["E", "use"], ["M", "map"], ["J", "journal"]]

var ctl = null            # ctl_inhabitant
var _row: HBoxContainer
var _food: Label
var _coin: Label
var _key := ""


static func layout_rect(viewport: Vector2, want_w := WANT_W, left_min := LEFT_MIN) -> Rect2:
	## Where the strip goes in a viewport of this size: centred along the foot, never left of `left_min` (nor of
	## LEFT_MIN), kept on the screen, its top 50 pixels above the bottom edge.
	var lo := maxf(left_min, LEFT_MIN)
	var w := clampf(want_w, 120.0, maxf(120.0, viewport.x - lo - 14.0))
	var x := maxf(lo, (viewport.x - w) / 2.0)
	if x + w > viewport.x - 14.0:
		x = maxf(lo, viewport.x - 14.0 - w)
	return Rect2(Vector2(x, viewport.y - FOOT - H), Vector2(w, H))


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
	var sb := Look.parchment_flat(10)
	sb.set_content_margin_all(6)
	sb.content_margin_left = 12
	sb.content_margin_right = 12
	sb.shadow_size = 4
	add_theme_stylebox_override("panel", sb)
	mouse_filter = Control.MOUSE_FILTER_STOP
	_row = HBoxContainer.new()
	_row.add_theme_constant_override("separation", 8)
	_row.alignment = BoxContainer.ALIGNMENT_CENTER
	add_child(_row)
	_food = _count(_row, "icon_food")
	_coin = _count(_row, "icon_coin")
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
	l.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	l.add_theme_font_override("font", Look.bold())
	l.add_theme_font_size_override("font_size", Look.FS)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(l)
	return l


func _process(_delta: float) -> void:
	if ctl == null or ctl.client == null:
		return
	var v: Dictionary = ctl.client.view
	visible = not v.is_empty()
	if not visible:
		return
	var carried: Array = v.get("carried", [])
	var key := JSON.stringify([int(v.get("food", 0)), int(v.get("coin", 0)), carried])
	if key != _key:
		_key = key
		_food.text = str(int(v.get("food", 0)))
		_coin.text = str(int(v.get("coin", 0)))
		for c in _row.get_children().slice(4):
			_row.remove_child(c)
			c.queue_free()
		for it in items(carried):
			var b := Look.chip("%s%s" % [str(it["kind"]), " ×%d" % int(it["n"]) if int(it["n"]) > 1 else ""])
			b.icon = thing_texture(str(it["kind"]))
			b.tooltip_text = "Hand it to whom you are talking with, or see what you can do with it."
			b.pressed.connect(_on_item.bind(int(it["id"]), str(it["kind"])))
			_row.add_child(b)
	var want := 0.0
	for c in _row.get_children():
		want += (c as Control).get_combined_minimum_size().x + 8.0
	var keys_w: float = Look.keys_width(KEY_HINTS) + 24.0 + 12.0 + 14.0
	var r := layout_rect(get_viewport_rect().size, want + 24.0, keys_w)
	if position != r.position or size != r.size:
		position = r.position
		size = r.size


func _on_item(id: int, kind: String) -> void:
	## A thing pressed: handed to whom you are talking with, where the server lets you; else its E list.
	if ctl == null:
		return
	var convo = ctl.get("convo")
	var to: int = int(convo.target_id) if convo != null and convo.visible else -1
	var hand: Array = ctl.client.view.get("offer", {}).get("hand", [])
	if to >= 0 and hand.any(func(x): return int(x) == to):
		var label := str(Words.THING_HAND.get(kind, "Hand %s to %%s" % kind)) % str(ctl.names.get(to, "them"))
		ctl._choose("hand", to, "", label, id)
		return
	ctl._e_for_thing(id)
