# Aorangi Wave B (03-client-ux-spec.md §2.2): the notice board at the plaza. The E item "Read the notice board"
# opens a parchment page in the stall page's slot (top right, from y = TOP, the conversation stage's width), and E or
# Esc or its × chip put it away. It posts only what is true: the chest's coin as the engine holds it (the view's
# reading, sent only at the plaza, so the page closes the moment a view comes without it), last night's tithes when
# the protocol sends them, the granary when an E156 world keeps one, and your own tithes this year, the client's sum
# of your `tithe` events. No civic meter, no progress bar: the overflow above the reserve has no use in the world
# yet (D7), and when it gets one the board takes a `spent_line`. Nothing in it takes the keys.
# lines_for() is pure, so tests/test_notice_board.gd reads it headless; tithes_this_year() sums the engine's own
# tithes in the test (fixtures/days.json).
extends PanelContainer

signal opened
signal closed

const Look := preload("res://scripts/game_look.gd")
const Almanac := preload("res://scripts/almanac.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")

const TOP := 96.0        # stall_ui.TOP: the page's top edge, under the status plate's row
const RIGHT := 14.0      # stall_ui.RIGHT: its gap to the right edge
const DAY := 144         # asiimov.sim_base.TICKS_PER_DAY, where a caller says none
const TITLE := "Notice Board"
const HINT := "E / Esc close"

var sfx = null           # an Sfx with play(name): "page" as it opens, as the stall page's

var _built := false
var _lines: Array = []
var _my_tithes := -1
var _spent := ""
var _view := Vector2.ZERO
var _title: Label
var _close_b: Button
var _rows: VBoxContainer
var _hint: Label


# ---------------------------------------------------------------- what it posts (pure)

static func lines_for(civic: Dictionary, my_tithes: int, spent_line: String = "") -> Array:
	## The board's lines, in order, each a value the engine holds or your own events' sum:
	##   "Village chest: 312 coin"          the reading's chest: view.chest.coin (03 §3.2) or view.civic.chest (01 §5.4)
	##   "Tithes last night: 41 coin"       view.chest.tithe_last, or view.civic.last_night.tithed, when sent
	##   "Granary: 66 of 66 food"           view.civic.granary {food, target}, in a world that keeps one (E156)
	##   "Your tithes this year: 23 coin"   `my_tithes` (tithes_this_year()); left out when below 0 (not known)
	##   `spent_line`                       as given, when not "" (D7: "Spent at dusk: 58 coin on …")
	## [] when the reading holds no chest (away from the plaza, or a world without one): nothing is posted.
	var chest := chest_of(civic)
	if chest < 0:
		return []
	var out := ["Village chest: %d coin" % chest]
	var last := _count(civic.get("tithe_last"))
	if last < 0 and civic.get("last_night") is Dictionary:
		last = _count(civic["last_night"].get("tithed"))
	if last >= 0:
		out.append("Tithes last night: %d coin" % last)
	var g = civic.get("granary")
	if g is Dictionary and _count(g.get("food")) >= 0:
		out.append(("Granary: %d of %d food" % [_count(g["food"]), _count(g.get("target"))]) if _count(g.get("target")) > 0
				else "Granary: %d food" % _count(g["food"]))
	if my_tithes >= 0:
		out.append("Your tithes this year: %d coin" % my_tithes)
	if spent_line.strip_edges() != "":
		out.append(spent_line.strip_edges())
	return out


static func chest_of(civic: Dictionary) -> int:
	## The chest's coin in a reading ({coin} as view.chest, or {chest} as view.civic), else -1.
	var c := _count(civic.get("coin"))
	return c if c >= 0 else _count(civic.get("chest"))


static func civic_of(v: Dictionary) -> Dictionary:
	## The view's reading of the chest: `chest` (03 §3.2), else `civic` (01 §5.4), else {} (not at the plaza).
	for k in ["chest", "civic"]:
		if v.get(k) is Dictionary and chest_of(v[k]) >= 0:
			return v[k]
	return {}


static func tithes_this_year(evs: Array, me_id: int, tick: int, year: Dictionary, per_day: int = DAY) -> int:
	## Your tithes this year: the coin of your own `tithe` events (each once) from the first day of the year `tick`
	## falls in up to `tick`. A world without a year counts every tithe up to `tick`.
	var pd := maxi(1, per_day)
	var n := Almanac.year_length(year)
	var day := Almanac.day_index(tick, pd)
	var from := (day - posmod(day, n)) * pd if n > 0 else 0
	var seen := {}
	var k := 0
	for e in evs:
		if not e is Dictionary or str(e.get("kind", "")) != "tithe" or _count(e.get("actor")) != me_id:
			continue
		var t := _count(e.get("tick"))
		var id := _count(e.get("id"))
		if t < from or t > tick or (id >= 0 and seen.has(id)):
			continue
		seen[id] = true
		var d = e.get("data")
		k += maxi(0, _count(d.get("coin")) if d is Dictionary else 0)
	return k


static func reading_line(chest: int, tick: int, per_day: int = DAY) -> String:
	## The last reading, as the Journal's Household tab keeps it away from the plaza (03 §2.2): "Chest 312 coin · read
	## Day 2, 14:00". "" with no reading.
	if chest < 0 or tick < 0:
		return ""
	var pd := maxi(1, per_day)
	var m := Almanac._fdiv(posmod(tick, pd) * 1440, pd)
	return "Chest %d coin · read Day %d, %02d:%02d" % [chest, Almanac.day_index(tick, pd) + 1, m / 60, m % 60]


static func _count(x) -> int:
	## A whole count from JSON (its numbers are floats), else -1.
	if typeof(x) in [TYPE_INT, TYPE_FLOAT] and float(x) >= 0.0:
		return int(x)
	return -1


# ---------------------------------------------------------------- the page

func _ready() -> void:
	build()


func build() -> void:
	## The page's controls, once: hidden until opened. Nothing in it takes the keys.
	if _built:
		return
	_built = true
	name = "NoticeBoard"
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	add_theme_stylebox_override("panel", Look.parchment_panel())
	focus_mode = Control.FOCUS_NONE
	mouse_filter = Control.MOUSE_FILTER_STOP  # a page you read: a click on it doesn't walk the map under it
	visible = false
	anchor_left = 1.0
	anchor_right = 1.0
	anchor_top = 0.0
	anchor_bottom = 0.0
	grow_horizontal = Control.GROW_DIRECTION_BEGIN
	grow_vertical = Control.GROW_DIRECTION_END
	offset_right = -RIGHT
	offset_left = -RIGHT - ConvoStage.width_for(1024.0)
	offset_top = TOP
	offset_bottom = TOP
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 8)
	_quiet(col)
	add_child(col)
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 10)
	_quiet(head)
	col.add_child(head)
	_title = Label.new()
	_title.name = "Title"
	_title.text = TITLE
	_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_title.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	_title.add_theme_font_override("font", Look.bold())
	_title.add_theme_font_size_override("font_size", Look.FS + 5)
	_quiet(_title)
	head.add_child(_title)
	_close_b = Look.chip("×")
	_close_b.name = "Close"
	_close_b.focus_mode = Control.FOCUS_NONE
	_close_b.tooltip_text = "Put the notice board away (E or Esc)"
	_close_b.pressed.connect(close)
	head.add_child(_close_b)
	_rows = VBoxContainer.new()
	_rows.name = "Lines"
	_rows.add_theme_constant_override("separation", 6)
	_quiet(_rows)
	col.add_child(_rows)
	_hint = Label.new()
	_hint.name = "Hint"
	_hint.text = HINT
	_hint.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
	_hint.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_quiet(_hint)
	col.add_child(_hint)


func open(civic: Dictionary, my_tithes: int, spent_line: String = "") -> bool:
	## Reads the board: true when it opened (or, open already, took the new reading). False, and closed, when the
	## reading holds no chest: there is nothing posted to read.
	build()
	var lines := lines_for(civic, my_tithes, spent_line)
	if lines.is_empty():
		close()
		return false
	_my_tithes = my_tithes
	_spent = spent_line
	var was := visible
	visible = true
	relayout()
	_render(lines)
	if not was:
		opened.emit()
		if sfx != null and sfx.has_method("play"):
			sfx.play("page")
	return true


func take_view(v: Dictionary, my_tithes: int = -2) -> void:
	## Each view while it is open: the board follows the reading, or closes at once when a view comes without one (the
	## body left the plaza). `my_tithes` is the sum now (-2: keep the last).
	if not visible:
		return
	var civic := civic_of(v)
	if civic.is_empty():
		close()
		return
	open(civic, _my_tithes if my_tithes == -2 else my_tithes, _spent)


func key(ev: InputEventKey) -> bool:
	## A key while the page is open: E or Esc puts it away (true: the page took it). Any other key is the map's.
	if not visible or not ev.pressed or ev.echo:
		return false
	if ev.keycode in [KEY_ESCAPE, KEY_E] or ev.physical_keycode == KEY_E:
		close()
		return true
	return false


func close() -> void:
	if not visible:
		return
	visible = false
	closed.emit()


func is_open() -> bool:
	return visible


func lines_now() -> Array:
	return _lines.duplicate()


func relayout() -> void:
	## As the stall page lays itself out: the conversation stage's width, at the right, from TOP down.
	if not is_inside_tree():
		return
	var view := get_viewport_rect().size
	if is_instance_valid(get_parent()) and get_parent() is Control:
		view = (get_parent() as Control).size
	_view = view
	offset_right = -RIGHT
	offset_left = -RIGHT - ConvoStage.width_for(view.x)
	offset_top = TOP
	offset_bottom = TOP


func _render(lines: Array) -> void:
	_lines = lines.duplicate()
	for c in _rows.get_children():
		_rows.remove_child(c)
		c.queue_free()
	var sb := get_theme_stylebox("panel")
	var inner := maxf(40.0, size.x - sb.get_margin(SIDE_LEFT) - sb.get_margin(SIDE_RIGHT))
	for i in lines.size():
		var l := Label.new()
		l.name = "Line%d" % i
		l.text = str(lines[i])
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.size = Vector2(inner, 0)  # wrapped at the page's width from the start, never a letter a row
		l.add_theme_color_override("font_color", Look.PARCHMENT_INK)
		l.add_theme_font_size_override("font_size", Look.FS)
		_quiet(l)
		_rows.add_child(l)


func _process(_delta: float) -> void:
	if not visible:
		return
	var view := get_viewport_rect().size
	if is_instance_valid(get_parent()) and get_parent() is Control:
		view = (get_parent() as Control).size
	if view != _view:
		relayout()


static func _quiet(c: Control) -> void:
	c.focus_mode = Control.FOCUS_NONE
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
