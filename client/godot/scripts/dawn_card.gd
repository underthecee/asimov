# Aorangi Wave B (03-client-ux-spec.md §2.5): the dawn card. On the first awake view of a village day that began
# while you were here (never on arrival: the opening vignette has that), a parchment card in the objectives deck's
# slot, top right and 276 px wide, says in at most five lines what the night left and the day holds, each a fact
# from what the client already holds: the tithe you paid at midnight, what falls due today, a word heard about you,
# a goods price the stall moved, winter's countdown (with the village's custom on harvest day), and yesterday's tasks.
# Wave E C-E3 (Engine 157): the morning after you read the notice board, what its spend line said the chest did, in
# words with no number in them ("The chest paid the watch and stocked the granary.", chronicle.civic_recap), from the
# reading you read (ctx.board_read, notice_board.last_read). Not read yesterday, or no last_day (Engine 156): no line.
# It never stands in the way: the card and its words let the pointer through (only its × chip takes a click),
# nothing in it takes the keys, it fades after DWELL_S or at your first act or step, it waits while an ask banner is
# up (the banner is centred and, on a narrow screen, reaches this slot), and it asks for no more than a soft "page"
# sound. At 1 tick a second a village day lasts about 2.4 minutes, so a card that blocked would nag (§2.5).
# lines_for() is pure, so tests/test_dawn_card.gd reads every line headless, against the engine's own days too; the
# Control follows now_fn's clock.
extends PanelContainer

signal opened(day: int)
signal closed(day: int, why: String)

const Look := preload("res://scripts/game_look.gd")
const Almanac := preload("res://scripts/almanac.gd")
const Chronicle := preload("res://scripts/chronicle.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

const WIDTH := 276.0          # task_deck.WIDTH: the deck's slot
const MARGIN := 14.0          # task_deck.MARGIN: from the screen's top and right edges
const MAX_BOTTOM := 260.0     # task_deck.MAX_BOTTOM: the card ends above this (check_frame's lower right stays clear)
const MAX_LINES := 5
const LINE_MAX := 96          # a line's most letters
const DWELL_S := 7.0
const FADE_S := 0.2           # eases of 0.2 s or less (§2, principle 5)
const GRACE_S := 0.5          # an act or step this soon after the card came up was under way already: it stays
const BACK_MIN_S := 2.0       # a card an ask put back comes back for at least this long
const DAY := 144              # asiimov.sim_base.TICKS_PER_DAY, where a caller says none
const FS_LINE := 14           # Look.FS_SMALL + 1, as the deck's rows and the chips
const PAD_X := 12.0
const PAD_TOP := 8.0
const PAD_BOTTOM := 10.0
const COL_SEP := 4
const ROW_SEP := 3
const KEYS := ["tithe", "civic", "due", "heard", "stall", "winter", "yesterday"]        # the order lines are said in
const DROP_FIRST := ["civic", "stall", "heard", "yesterday", "winter", "tithe", "due"]  # past MAX_LINES (or the slot), these go first

var now_fn: Callable = Callable()  # seconds; tests set it, else the wall clock
var sfx = null                     # an Sfx with play(name): "page" as the card opens (nothing louder)
var cards := {}                    # day -> the lines its card said (the head of that day's Household entry, §2.5)

var _built := false
var _arrival_day := -1     # the day the session arrived on: no card for it (the vignette's)
var _done := {}            # day -> true: a card was shown (or let go, having no line) for it
var _day := -1             # the day of the card up now, or waiting
var _lines: Array = []
var _state := "closed"     # closed | waiting (an ask is up) | open | fading
var _ask_up := false
var _shown_at := -99.0     # when the card (last) came up
var _left := DWELL_S       # how long it stays up from then
var _fade_at := -99.0      # when its fade out began
var _fade_from := 1.0      # opacity when its fade out began (avoids jumping to 1.0 if dismissed mid fade-in)
var _why := ""

var _col: VBoxContainer
var _title: Label
var _close_b: Button
var _rows: VBoxContainer
var _probe: Label          # measures a line's height at the card's width: a hidden child, so it has the card's theme


# ---------------------------------------------------------------- the lines (pure)

static func lines_for(day: int, evs: Array, me_id: int, names: Dictionary, promises: Array, prices: Dictionary,
		year: Dictionary, tasks_summary: Dictionary = {}, ctx: Dictionary = {}) -> Array:
	## The card for village day `day` (the engine's day, tick // ticks_per_day: 0 for Day 1): at most MAX_LINES lines,
	## each {key, text} and, where one event is its source, its `event` id. In order, each only when it has a fact:
	##   tithe      "Overnight you paid 7 coin to the village chest." (your `tithe` events at day's midnight)
	##   civic      "The chest paid the watch and stocked the granary." (Engine 157: ctx.board_read, the notice board's
	##              last reading you read, notice_board.last_read(); only when you read it yesterday and its last_day
	##              has a part above zero, said by chronicle.civic_recap with no number in it)
	##   due        "Due today: 2 food to Ari by dusk." / "Due today: Ari owes you 3 coin by noon." (open promises
	##              that fall due today, as promise_list words them: `promises` are clauses as onboard_card.stakes or
	##              promise_list's book holds them, {by, to, kind, what, due, state, ...}; none given, read off `evs`)
	##   heard      "Heard: Ande said “Bane kept their word.”" (chronicle.heard since yesterday's start: the latest)
	##   stall      "Stall: axes now 4 coin." (`prices` {"was": an earlier view's prices, "now": this view's})
	##   winter     "Winter in 2 days." (almanac.status_clause); on harvest day, given ctx.family and ctx.food, the
	##              village's custom: "Harvest day · neighbours lay in 6 food for winter · you hold 4."
	##   yesterday  "Yesterday: 3 of 4 tasks done." (`tasks_summary` {done: a count or the titles, of: tasks dealt})
	## Past MAX_LINES the civic line goes first, then the stall's, heard, yesterday and winter (DROP_FIRST). `ctx`, all
	## optional: per_day (144), tick (the view's: a promise already past due today isn't due), me (welcome.world.me:
	## place words, and its role for the custom), family (welcome.world.family), me_role, food (view.food), tbl (a goods
	## table; else goods_table's table in play), board_read (notice_board.last_read(): {tick, last_day, ...}).
	var pd := maxi(1, _int(ctx.get("per_day"), DAY))
	var found := {"tithe": _tithe_line(day, evs, me_id, pd), "civic": _civic_line(day, ctx, pd),
			"due": _due_line(day, evs, me_id, names, promises, pd, ctx),
			"heard": _heard_line(day, evs, me_id, names, pd, ctx), "stall": _stall_line(prices, ctx.get("tbl")),
			"winter": _winter_line(day, me_id, year, ctx), "yesterday": _yesterday_line(tasks_summary)}
	var out := {}
	for k in found:
		if not found[k].is_empty():
			out[k] = found[k]
	for k in DROP_FIRST:
		if out.size() <= MAX_LINES:
			break
		out.erase(k)
	var lines := []
	for k in KEYS:
		if out.has(k):
			lines.append(out[k])
	return lines


static func title_for(day: int) -> String:
	## The card's head: "Dawn · Day 3" (the day counted from 1, as the clock counts it).
	return "Dawn · Day %d" % (day + 1)


static func _tithe_line(day: int, evs: Array, me_id: int, pd: int) -> Dictionary:
	var k := 0
	var eid := -1
	var seen := {}
	for e in evs:
		if not e is Dictionary or str(e.get("kind", "")) != "tithe" or _int(e.get("actor")) != me_id:
			continue
		var tick := _int(e.get("tick"), -1)
		var id := _int(e.get("id"))
		if tick < 0 or Almanac.day_index(tick, pd) != day or (id >= 0 and seen.has(id)):
			continue
		seen[id] = true
		var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
		k += maxi(0, _int(d.get("coin"), 0))
		if eid < 0:
			eid = id
	if k <= 0:
		return {}
	return _line("tithe", "Overnight you paid %d coin to the village chest." % k, eid)


static func _civic_line(day: int, ctx: Dictionary, pd: int) -> Dictionary:
	## What the chest did, as you read it at the notice board yesterday (ctx.board_read): its tick says when you read
	## it; a reading kept without one (read before any view came) was read the day after the last whole day it posts.
	## Read another day, or a day with nothing in it: {}. The words name no number (chronicle.civic_recap), so the card
	## says nothing the board didn't post.
	var r = ctx.get("board_read")
	if not r is Dictionary or not (r as Dictionary).get("last_day") is Dictionary:
		return {}
	var last: Dictionary = r["last_day"]
	var at := _int(r.get("tick"), -1)
	var read_day := -1
	if at >= 0:
		read_day = Almanac.day_index(at, pd)
	elif typeof(last.get("day")) in [TYPE_INT, TYPE_FLOAT] and int(last["day"]) >= 0:
		read_day = int(last["day"]) + 1
	if read_day < 0 or read_day != day - 1:
		return {}
	var text := Chronicle.civic_recap(last)
	return _line("civic", text, -1) if text != "" else {}


static func _due_line(day: int, evs: Array, me_id: int, names: Dictionary, promises: Array, pd: int, ctx: Dictionary) -> Dictionary:
	var open := promises
	if open.is_empty():
		var st := Card.stakes(evs, me_id)
		open = st["owe"] + st["owed"]
	var now := _int(ctx.get("tick"), day * pd)
	var me_d: Dictionary = ctx.get("me") if ctx.get("me") is Dictionary else {"id": me_id}
	var today := []
	for c in open:
		if not c is Dictionary or str(c.get("state", "open")) != "open" or not typeof(c.get("due")) in [TYPE_INT, TYPE_FLOAT]:
			continue
		var by := _int(c.get("by"))
		var to := _int(c.get("to"))
		var due := int(c["due"])
		if (by == me_id) == (to == me_id) or Almanac.day_index(due, pd) != day or due < now:
			continue
		today.append(c)
	if today.is_empty():
		return {}
	# the soonest first; at the same hour, your own word before what is owed you
	today.sort_custom(func(a, b): return [int(a["due"]), 0 if _int(a.get("by")) == me_id else 1] < [int(b["due"]), 0 if _int(b.get("by")) == me_id else 1])
	var c: Dictionary = today[0]
	var mine := _int(c.get("by")) == me_id
	var them := _first(names, _int(c.get("to")) if mine else _int(c.get("by")))
	var what := Promises.goods(c)
	if what == "":
		what = "something"
	var when := (" " + _today_words(Promises.by(c, day * pd, names, me_d))) if pd == DAY else ""
	var text := ("Due today: %s to %s%s." % [what, them, when]) if mine else ("Due today: %s owes you %s%s." % [them, what, when])
	if today.size() > 1:
		text = text.trim_suffix(".") + " · %d more." % (today.size() - 1)
	return _line("due", text, -1)


static func _heard_line(day: int, evs: Array, me_id: int, names: Dictionary, pd: int, ctx: Dictionary) -> Dictionary:
	var hs := Chronicle.heard(evs, me_id, names, maxi(0, (day - 1) * pd), _int(ctx.get("tick"), (day + 1) * pd - 1))
	if hs.is_empty():
		return {}
	return _line("heard", "Heard: " + str(hs[-1]["line"]), int(hs[-1]["event"]))


static func _stall_line(prices: Dictionary, tbl) -> Dictionary:
	var was = prices.get("was")
	var now = prices.get("now")
	if not was is Dictionary or not now is Dictionary:
		return {}
	var t = tbl if tbl != null else GoodsTable.current
	var shifts := GoodsTable.price_shifts(was, now, t)
	if shifts.is_empty():
		return {}
	var parts := []
	for x in shifts.slice(0, 2):
		var id := str(x["id"])
		var many: String = t.label(id, 2) if t != null else id.replace("_", " ")
		parts.append("%s %s%d coin" % [many, "now " if parts.is_empty() else "", int(x["now"])])
	var text := "Stall: " + ", ".join(parts)
	if shifts.size() > 2:
		text += " · %d more" % (shifts.size() - 2)
	return _line("stall", text + ".", -1)


static func _winter_line(day: int, me_id: int, year: Dictionary, ctx: Dictionary) -> Dictionary:
	var text := str(Almanac.status_clause(day, year)["text"])
	if text == "":
		return {}
	var me_d: Dictionary = ctx.get("me") if ctx.get("me") is Dictionary else {}
	if Almanac.is_harvest(day, year) and ctx.get("family") is Array and typeof(ctx.get("food")) in [TYPE_INT, TYPE_FLOAT]:
		var role := str(ctx.get("me_role", me_d.get("role", "")))
		var custom := Almanac.custom_line(Almanac.winter_order(me_id, ctx["family"], year, day, role), int(ctx["food"]))
		if custom != "":
			text = custom
	return _line("winter", text + ".", -1)


static func _yesterday_line(s: Dictionary) -> Dictionary:
	var done_v = s.get("done")
	var done := (done_v as Array).size() if done_v is Array else maxi(0, _int(done_v, 0))
	var of := _int(s.get("of"), -1)
	if of > 0:
		return _line("yesterday", "Yesterday: %d of %d tasks done." % [mini(done, of), of], -1)
	if done > 0:
		return _line("yesterday", "Yesterday: %d %s done." % [done, "task" if done == 1 else "tasks"], -1)
	return {}


static func _line(key: String, text: String, eid: int) -> Dictionary:
	var out := {"key": key, "text": Chronicle.clip(text, LINE_MAX)}
	if eid >= 0:
		out["event"] = eid
	return out


static func _today_words(w: String) -> String:
	## "by dusk today", said on the day itself: "by dusk".
	return w.trim_suffix(" today")


static func _first(names: Dictionary, id: int) -> String:
	var full := str(names.get(id, names.get(str(id), ""))).strip_edges()
	return full.split(" ")[0] if full != "" else "someone"


static func _int(x, d := -1) -> int:
	if typeof(x) in [TYPE_INT, TYPE_FLOAT]:
		return int(x)
	if typeof(x) == TYPE_STRING and str(x).is_valid_int():
		return str(x).to_int()
	return d


# ---------------------------------------------------------------- when it shows

func arrive(day: int) -> void:
	## The session arrived on `day` (the welcome's view): no card for it, nor for any day before it.
	_arrival_day = day


func reset() -> void:
	## Another session (a second welcome, another body): no card up, none said, no arrival marked yet.
	close_now()
	cards = {}
	_done = {}
	_arrival_day = -1
	_day = -1
	_lines = []
	_ask_up = false


func take_view(v: Dictionary, per_day: int = DAY) -> int:
	## Each view as it comes: the day to build a card for when this is the first awake view of a day that began after
	## the arrival, else -1. A day slept through gets its card at the first view awake; a day never gets two. A view
	## at a day's very first tick comes before that midnight is stepped (the view after a tick reads the next tick),
	## so its tithe isn't in yet: the card waits a tick for it.
	if v.is_empty() or not typeof(v.get("tick")) in [TYPE_INT, TYPE_FLOAT]:
		return -1
	var pd := maxi(1, per_day)
	var tick := int(v["tick"])
	var day := Almanac.day_index(tick, pd)
	if _arrival_day < 0:
		arrive(day)  # no arrival was marked: the first view is the arrival
		return -1
	if day <= _arrival_day or posmod(tick, pd) == 0 or v.get("asleep", false) or _done.has(day):
		return -1
	return day


func show_day(day: int, lines: Array) -> bool:
	## Puts up the card for `day` with `lines` (lines_for()): true when it opened, or waits for an ask to go. False for
	## the arrival day or before, a day already carded, or no lines (the day is let go: no card for it later either).
	## The lines are the first MAX_LINES; where they'd run below MAX_BOTTOM, DROP_FIRST's go until they fit.
	build()
	if day <= _arrival_day or _done.has(day):
		return false
	_done[day] = true
	if lines.is_empty():
		return false
	if _state != "closed":
		close_now()
	_day = day
	_lines = fit(lines)
	cards[day] = _lines.duplicate(true)
	_render()
	_left = DWELL_S
	if _ask_up:
		_state = "waiting"
		visible = false
		return true
	_open_now()
	return true


func set_ask_up(up: bool) -> void:
	## An ask banner went up or down. While one is up the card waits, unseen (one up already steps aside and keeps
	## what time it had left, at least BACK_MIN_S); when the ask goes, the card comes back. One fading goes on fading.
	## (ctl_inhabitant holds it the same way while a page sits over its slot: the goods stall's, the notice board's.)
	_ask_up = up
	if up and _state == "open":
		_left = maxf(BACK_MIN_S, _left - (_now() - _shown_at))
		_state = "waiting"
		visible = false
	elif not up and _state == "waiting":
		_open_now()


func dismiss(why := "act") -> void:
	## Your first act or step since it came up (or its × chip, why "close"): the card fades now. An act or step in
	## its first GRACE_S was under way already and leaves it; a card waiting on an ask isn't put away by the answer.
	if _state != "open" or (why != "close" and _now() - _shown_at < GRACE_S):
		return
	_why = why
	_fade_from = fade_alpha()
	_state = "fading"
	_fade_at = _now()


func close_now() -> void:
	## Gone at once (another body, a dropped connection, a newer card): no fade.
	if _state == "closed":
		return
	var why := _why if _why != "" else "closed"
	_state = "closed"
	visible = false
	modulate.a = 1.0
	_fade_from = 1.0
	_why = ""
	closed.emit(_day, why)


func is_open() -> bool:
	## Up, or fading out: the deck stays hidden while it is (ctl_inhabitant._sync_deck_visibility).
	return _state in ["open", "fading"]


func is_waiting() -> bool:
	return _state == "waiting"


func day_shown() -> int:
	return _day


func lines_now() -> Array:
	return _lines.duplicate(true)


func fade_alpha() -> float:
	var now := _now()
	match _state:
		"open":
			return clampf((now - _shown_at) / FADE_S, 0.0, 1.0)
		"fading":
			return clampf(_fade_from * (1.0 - (now - _fade_at) / FADE_S), 0.0, 1.0)
	return 0.0


# ---------------------------------------------------------------- the card

func _ready() -> void:
	build()


func build() -> void:
	## The card's controls, once. Safe headless and under a CanvasLayer, a Control or nothing: it anchors itself to
	## its parent's (or the screen's) top right, in the objectives deck's slot.
	if _built:
		return
	_built = true
	name = "DawnCard"
	visible = false
	focus_mode = Control.FOCUS_NONE
	mouse_filter = Control.MOUSE_FILTER_IGNORE  # the pointer goes through to the map: only the × chip takes it
	var sb := Look.parchment_panel()
	sb.content_margin_left = PAD_X
	sb.content_margin_right = PAD_X
	sb.content_margin_top = PAD_TOP
	sb.content_margin_bottom = PAD_BOTTOM
	add_theme_stylebox_override("panel", sb)
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	anchor_left = 1.0
	anchor_right = 1.0
	anchor_top = 0.0
	anchor_bottom = 0.0
	grow_horizontal = Control.GROW_DIRECTION_BEGIN
	grow_vertical = Control.GROW_DIRECTION_END
	offset_left = -MARGIN - WIDTH
	offset_right = -MARGIN
	offset_top = MARGIN
	offset_bottom = MARGIN
	custom_minimum_size = Vector2(WIDTH, 0)
	_col = VBoxContainer.new()
	_col.add_theme_constant_override("separation", COL_SEP)
	_quiet(_col)
	add_child(_col)
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 8)
	_quiet(head)
	_col.add_child(head)
	_title = Label.new()
	_title.name = "Title"
	_quiet(_title)
	_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_title.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_title.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	_title.add_theme_font_override("font", Look.bold())
	_title.add_theme_font_size_override("font_size", Look.FS)
	head.add_child(_title)
	_close_b = Look.chip("×")
	_close_b.name = "Close"
	_close_b.focus_mode = Control.FOCUS_NONE
	_close_b.mouse_filter = Control.MOUSE_FILTER_STOP
	_close_b.tooltip_text = "Put the card away"
	_close_b.pressed.connect(dismiss.bind("close"))
	head.add_child(_close_b)
	_rows = VBoxContainer.new()
	_rows.name = "Lines"
	_rows.add_theme_constant_override("separation", ROW_SEP)
	_quiet(_rows)
	_col.add_child(_rows)
	_probe = _line_label("")
	_probe.name = "Probe"
	_probe.visible = false  # never laid out nor drawn: a container passes over a hidden child
	add_child(_probe)


func fit(lines: Array) -> Array:
	## The first MAX_LINES of `lines`, less DROP_FIRST's until the card ends above MAX_BOTTOM (one line always stays).
	build()
	var out := lines.slice(0, MAX_LINES)
	while out.size() > 1 and MARGIN + card_height(out) > MAX_BOTTOM:
		var drop := out.size() - 1
		for k in DROP_FIRST:
			var at := -1
			for i in out.size():
				if str(out[i].get("key", "")) == k:
					at = i
					break
			if at >= 0:
				drop = at
				break
		out.remove_at(drop)
	return out


func card_height(lines: Array) -> float:
	## How tall the card is with these lines: its paper's margins, the head row, and each line wrapped at its width.
	## Measured as laid out once the card is in the tree (out of it, a label hasn't its font size yet).
	build()
	var h := PAD_TOP + PAD_BOTTOM + maxf(_close_b.get_combined_minimum_size().y, _title.get_combined_minimum_size().y)
	for i in lines.size():
		_probe.text = str(lines[i].get("text", ""))
		_probe.size = Vector2(WIDTH - 2.0 * PAD_X, 0)
		h += COL_SEP if i == 0 else ROW_SEP
		h += _probe.get_minimum_size().y
	return h


func _render() -> void:
	_title.text = title_for(_day)
	for c in _rows.get_children():
		_rows.remove_child(c)
		c.queue_free()
	for i in _lines.size():
		var l := _line_label(str(_lines[i].get("text", "")))
		l.name = "Line%d" % i
		_rows.add_child(l)
	# the height follows the lines: the slot's top edge stays put and the card is as tall as they need (never
	# reset_size() here, which would keep the height the lines had before they were given their width)
	offset_top = MARGIN
	offset_bottom = MARGIN


func _line_label(text: String) -> Label:
	## A line of the card, wrapped at the card's inner width from the start, so it is never laid out a letter a row.
	var l := Label.new()
	_quiet(l)
	l.text = text
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.add_theme_font_size_override("font_size", FS_LINE)
	l.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	l.size = Vector2(WIDTH - 2.0 * PAD_X, 0)
	return l


func _open_now() -> void:
	_state = "open"
	_why = ""
	_fade_from = 1.0
	_shown_at = _now()
	visible = true
	modulate.a = 0.0
	opened.emit(_day)
	if sfx != null and sfx.has_method("play"):
		sfx.play("page")


func _process(_delta: float) -> void:
	if not _built:
		return
	match _state:
		"open":
			modulate.a = fade_alpha()
			if _now() - _shown_at >= _left:
				_why = "time"
				_fade_from = fade_alpha()
				_state = "fading"
				_fade_at = _now()
		"fading":
			modulate.a = fade_alpha()
			if _now() - _fade_at >= FADE_S:
				close_now()


func _now() -> float:
	return float(now_fn.call()) if now_fn.is_valid() else Time.get_ticks_msec() / 1000.0


static func _quiet(c: Control) -> void:
	## Never takes the keys, and lets the pointer through to the map under it.
	c.focus_mode = Control.FOCUS_NONE
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
