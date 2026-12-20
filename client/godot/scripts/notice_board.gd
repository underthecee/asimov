# Aorangi Wave B (03-client-ux-spec.md §2.2): the notice board at the plaza. A click on the board standing there
# (map_view.notice_board_rect, 2026-12-19; before, the E item "Read the notice board") opens a parchment page in
# the stall page's slot (top right, from y = TOP, the conversation stage's width), and Esc or its × chip put it away
# (E still does, unsaid: the clean view teaches no E, playtest P2-2). It posts only what is true: the chest's coin as
# the engine holds it (the view's reading, sent only at the plaza, so the page closes the moment a view comes without
# it), last night's tithes when the protocol sends them, the granary when an E156 world keeps one, and your own
# tithes this year, the client's sum of your `tithe` events. No civic meter, no progress bar: the overflow above the
# reserve has no use in the world yet (D7), and when it gets one the board takes a `spent_line`. Nothing in it takes
# the keyboard's focus.
# Wave E C-E3 (Engine 157, blueprint §2.5), each only when the view carries its field, so that against Engine 156 the
# page is PR #299's: view.chest's `float` ("Float kept: 60 coin"); its `last_day` as the spend line ("Yesterday the
# chest: took 41 in tithes · paid the watch 30 · …", spent_line_for: the parts above zero, and never a time of day:
# the watch is paid through the day, not at 23:50); and, with view.offer.give_chest, chips that give the village coin
# ("Give 1 coin", 5 or 10, each while you hold that much: keys 1 to 3) or one food to the granary (key 4, where
# view.chest keeps one). A chip only says what you chose, as `give(what, count)`: the board holds no ctl and sends
# nothing. The foot says how it went, from the engine's receipt (take_receipt, receipt_line), never from the press.
# The page keeps the last reading it showed (last_read, the dawn card's "read yesterday"); reading_line says a kept
# reading's granary, and reading_of keeps one as the Journal keeps it.
# Wiring (ctl_inhabitant, C-E2/C-EI): open(civic, my_tithes, "", client.view), so the chips and the reading's tick
# come with the first view; keep board and convo one-at-a-time (like stall) before setting board.digit_keys = true,
# so keys 1-4 never steal the chat line's digits; give -> live_client.act_args("give_chest", {"what": what,
# "count": count}); your give_chest receipts -> take_receipt(e); chest_read = reading_of(civic, tick) and the
# Journal's reading_line(..., chest_read.granary); dawn_card's ctx.board_read = last_read(); forget() for another body.
# lines_for() is pure, so tests/test_notice_board.gd reads it headless; tithes_this_year() sums the engine's own
# tithes in the test (fixtures/days.json).
extends PanelContainer

signal opened
signal closed
signal give(what: String, count: int)   # Engine 157: a give chip or its key: {"action": "give_chest", what, count}

const Look := preload("res://scripts/game_look.gd")
const Almanac := preload("res://scripts/almanac.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Chronicle := preload("res://scripts/chronicle.gd")

const TOP := 96.0        # stall_ui.TOP: the page's top edge, under the status plate's row
const RIGHT := 14.0      # stall_ui.RIGHT: its gap to the right edge
const DAY := 144         # asiimov.sim_base.TICKS_PER_DAY, where a caller says none
const TITLE := "Notice Board"
const HINT := "Esc close"  # P2-2: E closes the page too, but no hint names it (the clean view teaches no E)
const GIVE_COIN := [1, 5, 10]   # Engine 157: the coin chips, keys 1 to 3
const FOOD_KEY := 4             # the food chip's key: one food to the granary

var sfx = null           # an Sfx with play(name): "page" as it opens, as the stall page's
var digit_keys := false  # opt-in: enable only once ctl_inhabitant keeps board and convo one-at-a-time, so 1–4 never steal typed digits

var _built := false
var _lines: Array = []
var _my_tithes := -1
var _spent := ""
var _view := Vector2.ZERO
var _chips: Array = []   # the give chips shown now (give_chips)
var _chips_key := ""     # what the chip row was built for: rebuilt only when that changes, so a press isn't lost
var _read := {}          # the last reading the page showed (last_read)
var _title: Label
var _close_b: Button
var _rows: VBoxContainer
var _gives: HFlowContainer
var _foot: Label
var _hint: Label


# ---------------------------------------------------------------- what it posts (pure)

static func lines_for(civic: Dictionary, my_tithes: int, spent_line: String = "") -> Array:
	## The board's lines, in order, each a value the engine holds or your own events' sum:
	##   "Village chest: 312 coin"          the reading's chest: view.chest.coin (03 §3.2) or view.civic.chest (01 §5.4)
	##   "Float kept: 60 coin"              view.chest.float, what the chest keeps back (Engine 157), when sent
	##   "Tithes last night: 41 coin"       view.chest.tithe_last, or view.civic.last_night.tithed, when sent
	##   "Granary: 66 of 66 food"           the reading's granary {food, target}, in a world that keeps one
	##   "Your tithes this year: 23 coin"   `my_tithes` (tithes_this_year()); left out when below 0 (not known)
	##   `spent_line`                       as given, when not ""; else view.chest.last_day's (spent_line_for, Engine 157)
	## [] when the reading holds no chest (away from the plaza, or a world without one): nothing is posted. Engine 157
	## sends the float and last_day in view.chest only (G8), so the 01 §5.4 reading (view.civic) is read as PR #299 read it.
	var chest := chest_of(civic)
	if chest < 0:
		return []
	var out := ["Village chest: %d coin" % chest]
	var kept := _count(civic.get("float")) if _is_chest(civic) else -1
	if kept >= 0:
		out.append("Float kept: %d coin" % kept)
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
	var spent := spent_line.strip_edges()
	if spent == "":
		spent = spent_line_for(last_day_of(civic))
	if spent != "":
		out.append(spent)
	return out


static func spent_line_for(last: Dictionary) -> String:
	## Engine 157: yesterday's spending as the engine summed it (view.chest.last_day, read by chronicle.chest_day), its
	## parts above zero in the board's order: "Yesterday the chest: took 41 in tithes · paid the watch 30 · bought 12
	## food for the granary (36) · alms 3 · upkeep 58 · gifts 5 coin". Its numbers are coin unless they say food; a
	## gift names its good, the giver's choice. Never a time of day (the watch is paid through the day, C11). "" with
	## no part above zero, or no last_day (Engine 156).
	var c := Chronicle.chest_day(last)
	var parts := []
	if c["tithed"] > 0:
		parts.append("took %d in tithes" % c["tithed"])
	if c["watch"] > 0:
		parts.append("paid the watch %d" % c["watch"])
	if c["granary_food"] > 0:
		parts.append(("bought %d food for the granary (%d)" % [c["granary_food"], c["granary_coin"]]) if c["granary_coin"] > 0
				else "put %d food in the granary" % c["granary_food"])
	elif c["granary_coin"] > 0:
		parts.append("spent %d on the granary" % c["granary_coin"])
	var alms := _coin_food(c["alms_coin"], c["alms_food"], false)
	if alms != "":
		parts.append("alms " + alms)
	if c["upkeep"] > 0:
		parts.append("upkeep %d" % c["upkeep"])
	var gifts := _coin_food(c["gift_coin"], c["gift_food"], true)
	if gifts != "":
		parts.append("gifts " + gifts)
	return ("Yesterday the chest: " + " · ".join(parts)) if not parts.is_empty() else ""


static func last_day_of(civic: Dictionary) -> Dictionary:
	## The reading's last_day (Engine 157: view.chest's only), else {}.
	return civic["last_day"] if _is_chest(civic) and civic.get("last_day") is Dictionary else {}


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


static func reading_of(civic: Dictionary, tick: int = -1) -> Dictionary:
	## A reading as the client keeps it once read (the Journal's last reading, the dawn card's "read yesterday"):
	## {chest, tick} as Engine 156's chest_read is, and, where the reading has them, its granary {food, target} and
	## (view.chest's, Engine 157) its float and last_day. {} with no chest.
	var chest := chest_of(civic)
	if chest < 0:
		return {}
	var out := {"chest": chest, "tick": tick}
	var g = civic.get("granary")
	if g is Dictionary and _count(g.get("food")) >= 0:
		out["granary"] = (g as Dictionary).duplicate(true)
	if _is_chest(civic) and _count(civic.get("float")) >= 0:
		out["float"] = _count(civic["float"])
	if not last_day_of(civic).is_empty():
		out["last_day"] = last_day_of(civic).duplicate(true)
	return out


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


static func reading_line(chest: int, tick: int, per_day: int = DAY, granary: Dictionary = {}) -> String:
	## The last reading, as the Journal's Household tab keeps it away from the plaza (03 §2.2): "Chest 312 coin · read
	## Day 2, 14:00", and with the reading's granary {food, target} (Engine 157: view.chest's), "Chest 312 coin ·
	## granary 54/66 · read Day 2, 14:00". "" with no reading.
	if chest < 0 or tick < 0:
		return ""
	var pd := maxi(1, per_day)
	var m := Almanac._fdiv(posmod(tick, pd) * 1440, pd)
	var food := _count(granary.get("food"))
	var store := ""
	if food >= 0:
		store = (" · granary %d/%d" % [food, _count(granary.get("target"))]) if _count(granary.get("target")) > 0 else " · granary %d food" % food
	return "Chest %d coin%s · read Day %d, %02d:%02d" % [chest, store, Almanac.day_index(tick, pd) + 1, m / 60, m % 60]


static func offered(v: Dictionary) -> bool:
	## Whether the view offers a gift to the village (Engine 157: view.offer.give_chest, at the plaza in a world whose
	## civic stake takes gifts, while you hold coin or food). Never in an Engine 156 world.
	return v.get("offer") is Dictionary and (v["offer"] as Dictionary).get("give_chest") != null


static func give_chips(v: Dictionary) -> Array:
	## The give chips a view offers, each {label, what, count, key}: "Give 1 coin", "Give 5 coin" and "Give 10 coin"
	## (keys 1 to 3), each while you hold that much coin (view.coin), and "Give 1 food to the granary" (key 4) where the
	## chest keeps a granary (view.chest.granary) and you hold food (view.food). [] without view.offer.give_chest.
	if not offered(v):
		return []
	var out := []
	var coin := _count(v.get("coin"))
	for i in GIVE_COIN.size():
		var k: int = GIVE_COIN[i]
		if coin >= k:
			out.append({"label": "Give %d coin" % k, "what": "coin", "count": k, "key": i + 1})
	var c = v.get("chest")
	if c is Dictionary and (c as Dictionary).get("granary") is Dictionary and _count(v.get("food")) >= 1:
		out.append({"label": "Give 1 food to the granary", "what": "food", "count": 1, "key": FOOD_KEY})
	return out


static func hint_for(chips: Array, with_digits: bool = true) -> String:
	## The page's keys: "Esc close", and with give chips up, theirs first: "1-3 give coin · 4 give food · Esc close"
	## (the coin chips shown are always keys 1 up: each needs the coin the one before it does, and more).
	if not with_digits:
		return HINT
	var coin := []
	var food := false
	for c in chips:
		if not c is Dictionary:
			continue
		if str(c.get("what", "")) == "coin":
			coin.append(int(c.get("key", 0)))
		elif str(c.get("what", "")) == "food":
			food = true
	var parts := []
	if not coin.is_empty():
		parts.append(("%d give coin" % coin[0]) if coin.size() == 1 else "%d-%d give coin" % [coin[0], coin[-1]])
	if food:
		parts.append("%d give food" % FOOD_KEY)
	parts.append(HINT)
	return " · ".join(parts)


static func receipt_line(e: Dictionary) -> String:
	## Your give_chest receipt (Engine 157) in the foot's words, from what the engine says and never from the press:
	## "You gave 5 coin to the village chest." / "You gave 1 food to the granary."; a refusal in plain words from its
	## `why` ("not offered", "not at plaza", "no coin to give", "no food to give"; its receipt names no good or count).
	## `e` is the receipt event (or its data). "" for any other receipt.
	var d: Dictionary = e.get("data") if e.get("data") is Dictionary else e
	if str(d.get("action", "")) != "give_chest":
		return ""
	if bool(d.get("ok", false)):
		var what := str(d.get("what", ""))
		if what == "":
			what = "coin" if _count(d.get("coin")) >= 0 else ("food" if _count(d.get("food")) >= 0 else "")
		var n := _count(d.get("count"))
		if n < 0 and what != "":
			n = _count(d.get(what))
		match what:
			"coin":
				return ("You gave %d coin to the village chest." % n) if n > 0 else "You gave coin to the village chest."
			"food":
				return ("You gave %d food to the granary." % n) if n > 0 else "You gave food to the granary."
		return "You gave a gift to the village."
	match str(d.get("why", "")):
		"not offered":
			return "The village isn't taking gifts now."
		"not at plaza":
			return "You're no longer at the plaza."
		"no coin to give":
			return "You don't have enough coin for that gift."
		"no food to give":
			return "You don't have enough food for that gift."
	return "The gift didn't go through."


static func _coin_food(coin: int, food: int, coin_says: bool) -> String:
	## "3" (coin, or "3 coin" where `coin_says`), "2 food", "3 coin and 2 food"; "" for none.
	if coin > 0 and food > 0:
		return "%d coin and %d food" % [coin, food]
	if coin > 0:
		return ("%d coin" if coin_says else "%d") % coin
	return ("%d food" % food) if food > 0 else ""


static func _is_chest(civic: Dictionary) -> bool:
	## Whether a reading is view.chest's ({coin}), where Engine 157 puts its float and last_day.
	return _count(civic.get("coin")) >= 0


static func _count(x) -> int:
	## A whole count from JSON (its numbers are floats), else -1.
	if typeof(x) in [TYPE_INT, TYPE_FLOAT] and float(x) >= 0.0:
		return int(x)
	return -1


# ---------------------------------------------------------------- the page

func _ready() -> void:
	build()


func build() -> void:
	## The page's controls, once: hidden until opened. Nothing in it takes the keyboard's focus.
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
	_close_b.tooltip_text = "Put the notice board away (Esc)"
	_close_b.pressed.connect(close)
	head.add_child(_close_b)
	_rows = VBoxContainer.new()
	_rows.name = "Lines"
	_rows.add_theme_constant_override("separation", 6)
	_quiet(_rows)
	col.add_child(_rows)
	_gives = HFlowContainer.new()  # Engine 157: the give chips, shown only while the view offers a gift
	_gives.name = "Gives"
	_gives.add_theme_constant_override("h_separation", 8)
	_gives.add_theme_constant_override("v_separation", 6)
	_gives.visible = false
	_quiet(_gives)
	col.add_child(_gives)
	_foot = Label.new()  # the last give's receipt, in words
	_foot.name = "Foot"
	_foot.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
	_foot.add_theme_font_size_override("font_size", Look.FS_SMALL + 1)
	_foot.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_foot.visible = false
	_quiet(_foot)
	col.add_child(_foot)
	_hint = Label.new()
	_hint.name = "Hint"
	_hint.text = HINT
	_hint.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
	_hint.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_quiet(_hint)
	col.add_child(_hint)


func open(civic: Dictionary, my_tithes: int, spent_line: String = "", v: Dictionary = {}) -> bool:
	## Reads the board: true when it opened (or, open already, took the new reading). False, and closed, when the
	## reading holds no chest: there is nothing posted to read. `v` is the view the reading came in (Engine 157): its
	## tick says when you read it (last_read), and its offer and purse give the chips; without it, no chips until a
	## view comes (take_view).
	build()
	var lines := lines_for(civic, my_tithes, spent_line)
	if lines.is_empty():
		close()
		return false
	_my_tithes = my_tithes
	_spent = spent_line
	_read = reading_of(civic, _count(v.get("tick")))
	_chips = give_chips(v)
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
	## body left the plaza). `my_tithes` is the sum now (-2: keep the last). The view's offer and purse set the chips.
	if not visible:
		return
	var civic := civic_of(v)
	if civic.is_empty():
		close()
		return
	open(civic, _my_tithes if my_tithes == -2 else my_tithes, _spent, v)


func take_receipt(e: Dictionary) -> void:
	## Your give_chest receipt, as the engine sent it: its words go in the foot while the page is open, in place of the
	## last ones. Any other receipt leaves the foot as it is.
	if not visible or _foot == null:
		return
	var line := receipt_line(e)
	if line == "":
		return
	_foot.text = line
	_foot.size = Vector2(_inner(), 0)  # wrapped at the page's width from the start, never a letter a row
	_foot.visible = true


func foot_text() -> String:
	## What the page's foot says now ("" with no receipt since it opened).
	return _foot.text if _foot != null and _foot.visible else ""


func key(ev: InputEventKey) -> bool:
	## A key while the page is open: Esc puts it away (true: the page took it), and so does E, which no hint names
	## (P2-2). Digit keys 1 to 4 are only active when digit_keys is true (default false so open conversations keep 1
	## to 3); with give chips up and digit_keys on, 1 to 3 give that coin chip's coin and 4 the food chip's food, and
	## one of those keys with its chip not shown gives nothing and still isn't the map's. Any other key is the map's,
	## as every key but E and Esc is with no chips (Engine 156).
	if not visible or not ev.pressed or ev.echo:
		return false
	if ev.keycode in [KEY_ESCAPE, KEY_E] or ev.physical_keycode == KEY_E:
		close()
		return true
	if not digit_keys or _chips.is_empty():
		return false
	var n: int = ev.physical_keycode if ev.physical_keycode >= KEY_1 and ev.physical_keycode <= KEY_9 else ev.keycode
	if n < KEY_1 or n > KEY_1 + FOOD_KEY - 1:
		return false
	for c in _chips:
		if int(c["key"]) == n - KEY_1 + 1:
			_give(str(c["what"]), int(c["count"]))
			break
	return true


func close() -> void:
	if not visible:
		return
	visible = false
	_chips = []
	if _foot != null:
		_foot.text = ""
		_foot.visible = false
	closed.emit()


func is_open() -> bool:
	return visible


func lines_now() -> Array:
	return _lines.duplicate()


func chips_now() -> Array:
	## The give chips shown now (give_chips), [] with none or the page shut.
	return _chips.duplicate(true)


func last_read() -> Dictionary:
	## The last reading the page showed (reading_of, with the tick of the view it came in, -1 when none came): what
	## you read at the board, for the dawn card the next morning. {} before any, or after forget().
	return _read.duplicate(true)


func forget() -> void:
	## Another body or session: no reading is yours yet.
	_read = {}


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
	var inner := _inner()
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
	_render_gives(inner)


func _render_gives(inner: float) -> void:
	## The give chips under the lines and the keys line to match. The chips are rebuilt only when they change, so a
	## press isn't lost to a view's redraw; with none (Engine 156) the row is hidden and the keys line is PR #299's.
	var sig := str(digit_keys) + "|" + JSON.stringify(_chips)
	if sig != _chips_key:
		_chips_key = sig
		for c in _gives.get_children():
			_gives.remove_child(c)
			c.queue_free()
		for c in _chips:
			var b := Look.chip(str(c["label"]))
			b.name = "Give%d" % int(c["key"])
			b.focus_mode = Control.FOCUS_NONE
			var key_tag := (" (%d)" % int(c["key"])) if digit_keys else ""
			b.tooltip_text = ("Give %d coin to the village chest%s" % [int(c["count"]), key_tag]) if str(c["what"]) == "coin" \
					else "Give %d food to the village granary%s" % [int(c["count"]), key_tag]
			b.pressed.connect(_give.bind(str(c["what"]), int(c["count"])))
			_gives.add_child(b)
	_gives.visible = not _chips.is_empty()
	_hint.text = hint_for(_chips, digit_keys)
	if _chips.is_empty() or not digit_keys:
		_hint.autowrap_mode = TextServer.AUTOWRAP_OFF
	else:
		_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART  # the longer keys line wraps on a narrow page
		_hint.size = Vector2(inner, 0)
	if _foot.visible:
		_foot.size = Vector2(inner, 0)


func _give(what: String, count: int) -> void:
	## A chip pressed, or its key: what you chose goes to whoever listens (ctl_inhabitant sends it); nothing here.
	give.emit(what, count)


func _inner() -> float:
	## The page's width inside its paper's margins (40 at least: before its first layout it has none).
	var sb := get_theme_stylebox("panel")
	return maxf(40.0, size.x - sb.get_margin(SIDE_LEFT) - sb.get_margin(SIDE_RIGHT))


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
