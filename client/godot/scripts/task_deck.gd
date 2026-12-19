# Client Track 2 (game feel): the objectives deck, a compact card at the top right of the clean view holding three
# live tasks, each read off the engine's own view and the events this body was sent, never invented:
#   1. "stake": the pressing stake: a promise open between you and someone (owed to you, then by you, the soonest
#      due first, as story_thread.gd orders them), a word broken and not made good, kin who need you (feverish, or
#      out of food), your own fever or hunger; with none of those, the promise you have yet to make and keep.
#   2. "work": your trade's work at its place (sim_base.WORKPLACE), a progress bar while `view.work` runs, done when
#      a `produce` or `made` of yours lands; then the market, to sell or trade what you made (where the shift is
#      already done when the deck is first dealt, it starts there); then work again. Children and elders, who have
#      no trade, walk between the plaza and the market.
#   3. "social": the village's word: an ask waiting on you, kin or a neighbour beside you to talk with, someone in
#      reach to strike a deal with; else somewhere to find people.
# A task that newly completes pops its check (a scale and a gold flash, POP_S), says "Completed: ..." on the card's
# foot line, swaps its detail for what was done ("You ate", "Promise kept": done_detail, never the open state beside
# the tick) and emits task_completed; its slot then moves on to the next task after HOLD_S. A task completed while
# the deck is out of sight (under the stall page, the journal, a map, the menu or the vignette) is ticked and
# task_completed goes at once, but its pop, its line and its hold wait until the deck is seen again (Client PR A,
# P0-3); a village day that turns first drops it. The header counts the
# slots met at least once this village day ("OBJECTIVES · 1/3"). A click on a row emits focus_requested with where
# the task points ({"agent_id": id} and/or {"place": name}) for a waypoint. Collapsible from its header button or
# toggle_collapsed() (ctl_inhabitant binds O, never Tab: Tab is the journal's). Where the ask banner at the top centre
# would meet it (a narrow screen, a long ask), the card starts below the banner (dodge(); the banner wins).
# Aorangi Wave B (03-client-ux-spec.md §2.5): over the tasks, one quiet stakes line when the controller gives one
# (set_stakes: the village's custom as winter nears, almanac.custom_line); while it shows, the foot line goes and a
# completion's toast says itself in the stakes line's room instead, so the card still ends above MAX_BOTTOM. No line,
# no change: an E155 world's deck.
# Drawn with game_look.gd's Twilight Brackets kit: the plate, pale-gold corner brackets, cream words at 7:1 and
# sky-slate at 4.5:1 on it, the arrows and checks drawn as shapes (the web export's font has no arrow or check
# glyphs), and no Control that ever takes the keys. tests/test_task_deck.gd runs it all headless.
#
# `snap` (make_snap() builds one from what ctl_inhabitant holds): the engine's view of this body at its top level
# (tick, place, food, coin, hunger, asks, present, seen, kin, work, goods, need, sick, offer, ...), plus, optionally,
# "me" (welcome.world.me), "names" (id -> name), "events" (every event this body was sent), "ticks_per_day" and
# "family" (welcome.world.family). update_from_snap's `recent_events` are new events since the last call; events
# are kept by id, so passing the whole list each time (or both) counts each one once.
extends PanelContainer

signal task_completed(task_id: String, title: String)
signal focus_requested(target: Dictionary)
signal collapsed_changed(collapsed: bool)

const Look := preload("res://scripts/game_look.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Game := preload("res://scripts/game_rules.gd")
const WorkUI := preload("res://scripts/work_ui.gd")

const WIDTH := 276.0
const MARGIN := 14.0           # from the screen's top and right edges
const MAX_BOTTOM := 260.0      # the card ends above this: check_frame.py's lower-right list region stays clear
const SLOTS := ["stake", "work", "social"]
const POP_S := 0.45            # a newly ticked check pops and the row flashes gold for this long
const FLASH_ALPHA := 0.1       # the flash at its height: a row's words keep 7:1 on the plate through it
const HOVER_FILL := Color(1, 1, 1, 0.05)  # a row under the pointer
const TOAST_S := 3.5           # the foot line says what was completed for this long
const HOLD_S := 2.5            # a completed task stays ticked this long before its slot moves on (seen, that is)
const ASK_GAP := 12.0          # the card's gap below the ask banner when it dodges it (as the arrival card's)
const FRESH_SLACK := 2         # an event completes a task only if it is no more than this many ticks older than it
const EVENTS_MAX := 4000       # events kept; past it the oldest go first, contracts and breaches last
const HUNGRY := 550            # inhabit_ui.hunger_word: "hungry" from here
const DAY := 144               # asiimov.sim_base.TICKS_PER_DAY, when the snapshot doesn't say
const HEAD := "OBJECTIVES"
const DONE_LINE := "Completed: "
const HINT := "Click a task to find it  ·  O hides this"
const TALK_KINDS := ["said", "reply", "talk", "voiced"]
const TRADE_ACTS := ["buy_food", "buy_from", "buy_good", "stall_buy", "buy_at_stall", "sell_at_stall", "sell_good"]
const MAKE_KINDS := ["produce", "made"]   # a unit of work landed: food or a wage (sim.py), or a good (sim_economy.py)
# Where each trade's day is spent: asiimov/sim_base.py WORKPLACE (the woodcutter's from goods.JOBS).
const ROLE_PLACE := {"farmer": "field", "woodcutter": "woods", "crafter": "workshop", "trader": "market",
		"healer": "plaza", "guard": "plaza", "child": "plaza", "elder": "plaza"}
const NO_TRADE := ["child", "elder"]  # sim_work: no work at a workplace
const DOING := {"tree": "Cutting wood", "plot": "Working the plot"}  # asiimov/goods.py SOURCE_WORDS "doing"
# What a ticked task's row says under its title (done_detail), in place of its open detail, which by then has gone
# stale ("Out of food · 3 coin at the market" beside the tick after you ate, Wave E playtest §3.8): what was done, in
# words that hold for every way a task of that kind completes, through its hold and while it waits out of sight to be
# seen. DONE_BY says it closer where what completed it (_completed) tells more.
const DONE_DETAIL := {"owed": "Promise kept", "owe": "Promise kept", "broke": "Made good", "broken_by": "Made good",
		"kin_sick": "You checked on them", "kin_food": "Food brought", "self_sick": "Fever easing", "hunger": "You got food",
		"word": "Promise kept", "help": "A hand lent", "work": "Work done", "trade": "Trade made", "walk": "Arrived",
		"ask": "Answered", "talk": "You talked", "deal": "Deal struck", "mingle": "You talked"}
const DONE_BY := {"hunger": {"eat": "You ate", "fed": "You ate", "receipt:buy_food": "You bought food"},
		"kin_sick": {"recover": "Their fever passed"}, "word": {"mended": "Made good"},
		"ask": {"receipt:agree": "You said yes", "receipt:decline": "You said no"}}

var now_fn: Callable = Callable()  # seconds, for the animations and holds; tests set it, else the wall clock

var _built := false
var _collapsed := false
var _me_id := -1
var _tasks: Array = [{}, {}, {}]
var _events: Array = []        # every event taken in, oldest first
var _seqs: Array = []          # ... and the order each arrived in (1, 2, ...)
var _seq := 0
var _seen := {}                # event id (or, without one, its text) -> true
var _cx_seq := -1              # _seq when _stakes was worked out
var _stakes := {}
var _prev_v := {}              # the view of the last update: what changed since
var _day := -1                 # the village day _met and _done_ids are for
var _met := {}                 # slot -> true: a task of it was completed this village day
var _done_ids := {}            # task id -> true: completed this village day, not dealt again today
var _pop_at: Array = [-99.0, -99.0, -99.0]
var _toast := ""
var _toast_at := -99.0
var _hover := -1
var _foot_toast := false       # the foot line shows a completion now, not the hint
var _last_snap := {}
var _unseen: Array = []        # slots whose task was completed while the deck was hidden, in the order completed
var _stake_line := ""          # the stakes line over the tasks (set_stakes), "" for none
var _stake_toast := false      # the stakes line's room says a completion now (a toast while a stakes line is up)

var _col: VBoxContainer
var _head: Button
var _stakes_l: Label
var _rows_box: VBoxContainer
var _rows: Array = []          # [{panel, style, mark, title, detail, bar}]
var _foot: Label

static var _caps: FontVariation = null


# ---------------------------------------------------------------- the public face

func _ready() -> void:
	build()


func build() -> void:
	## The card's controls, once (also from _ready). Safe headless and under a CanvasLayer, a Control or nothing:
	## it anchors itself to its parent's (or the screen's) top right.
	if _built:
		return
	_built = true
	name = "TaskDeck"
	focus_mode = Control.FOCUS_NONE
	mouse_filter = Control.MOUSE_FILTER_STOP
	add_theme_stylebox_override("panel", _panel_style())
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
	draw.connect(_draw_frame)
	_col = VBoxContainer.new()
	_col.add_theme_constant_override("separation", 3)
	_quiet(_col)
	add_child(_col)
	_head = Button.new()
	_head.name = "ObjectivesHeader"
	_head.text = header_text(0, false)
	_head.focus_mode = Control.FOCUS_NONE
	_head.flat = false
	_head.alignment = HORIZONTAL_ALIGNMENT_LEFT
	_head.custom_minimum_size = Vector2(0, 24)
	_head.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	_head.add_theme_font_override("font", _caps_font())
	_head.add_theme_font_size_override("font_size", Look.FS_SMALL)
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color", "font_hover_pressed_color",
			"font_disabled_color"]:
		_head.add_theme_color_override(k, Color(0, 0, 0, 0))  # drawn by _draw_head: the chevron is a shape, not a glyph
	var plain := StyleBoxEmpty.new()
	plain.content_margin_left = 4
	plain.content_margin_right = 4
	var lit := StyleBoxFlat.new()
	lit.bg_color = Color(Look.DOCK_BRACKET, 0.1)
	lit.set_corner_radius_all(2)
	lit.content_margin_left = 4
	lit.content_margin_right = 4
	for st in ["normal", "disabled", "focus"]:
		_head.add_theme_stylebox_override(st, plain)
	for st in ["hover", "pressed", "hover_pressed"]:
		_head.add_theme_stylebox_override(st, lit)
	_head.pressed.connect(toggle_collapsed)
	_head.draw.connect(_draw_head)
	_col.add_child(_head)
	_stakes_l = Label.new()
	_stakes_l.name = "StakesLine"
	_quiet(_stakes_l)
	_stakes_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_stakes_l.custom_minimum_size = Vector2(WIDTH - 20.0, 0)  # the plate's inner width: wrapped there from the start
	_stakes_l.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_stakes_l.add_theme_color_override("font_color", Look.WARM)
	_stakes_l.visible = false
	_col.add_child(_stakes_l)
	_rows_box = VBoxContainer.new()
	_rows_box.name = "Tasks"
	_rows_box.add_theme_constant_override("separation", 2)
	_quiet(_rows_box)
	_col.add_child(_rows_box)
	for i in SLOTS.size():
		_rows.append(_make_row(i))
	_foot = Label.new()
	_foot.name = "Toast"
	_foot.text = HINT
	_quiet(_foot)
	_foot.clip_text = true
	_foot.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_foot.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_foot.add_theme_color_override("font_color", Look.MUTED)
	_col.add_child(_foot)
	_render()


func update_from_snap(snap: Dictionary, my_id: int, recent_events: Array = []) -> void:
	## Takes in the newest snapshot and events, completes what they complete (a pop, the foot line, task_completed),
	## keeps each slot's task while it still stands, deals the next one where it doesn't, and redraws.
	build()
	if my_id != _me_id:
		reset()
		_me_id = my_id
	var se = snap.get("events")
	if se is Array:
		_take(se)
	_take(recent_events)
	var cx := _context(snap, my_id)
	var day := int(cx["tick"]) / int(cx["per_day"])
	if day != _day:
		_day = day
		_met = {}
		_done_ids = {}
		_drop_unseen()  # a completion still waiting to be seen went with its day: the new day's task is dealt
	var now := _now()
	for i in SLOTS.size():
		_tasks[i] = _step(i, _tasks[i], cx, now)
	_prev_v = {}
	for k in ["hunger", "food", "sick", "place", "route", "activity", "asleep", "work", "work_waiting"]:
		var x = (cx["v"] as Dictionary).get(k)
		if x != null:
			_prev_v[k] = x.duplicate(true) if (x is Dictionary or x is Array) else x
	_last_snap = snap
	_render()


func set_stakes(text: String) -> void:
	## The stakes line over the tasks (03 §2.5), or "" for none: while it shows, the foot line goes, and a completion's
	## toast takes the stakes line's room (at its height) until the toast is over.
	build()
	var t := text.strip_edges()
	if t == _stake_line:
		return
	_stake_line = t
	_render()


func stakes_line() -> String:
	return _stake_line


func tasks_snapshot() -> Array:
	## The three tasks as they stand: [{id, slot, title, detail, done, progress (-1: no bar, else 0..1),
	## target ({"agent_id": id} and/or {"place": name}, or {})}], in slot order; [] before the first update.
	var out := []
	for t in _tasks:
		if not (t as Dictionary).is_empty():
			out.append(_public(t))
	return out


func is_collapsed() -> bool:
	return _collapsed


func toggle_collapsed() -> void:
	set_collapsed(not _collapsed)


func set_collapsed(b: bool) -> void:
	## Only the header while collapsed; the tasks keep following the world underneath.
	build()
	if b == _collapsed:
		return
	_collapsed = b
	_rows_box.visible = not b
	_render()  # the foot line and the stakes line follow
	collapsed_changed.emit(b)


func request_focus(i: int) -> bool:
	## What a click on row `i` does: focus_requested with where its task points (false when it points nowhere).
	if i < 0 or i >= _tasks.size() or (_tasks[i] as Dictionary).is_empty():
		return false
	var target: Dictionary = _tasks[i].get("target", {})
	if target.is_empty():
		return false
	focus_requested.emit(target.duplicate())
	return true


func met_today() -> int:
	## How many of the three slots had a task completed this village day: the header's count.
	return _met.size()


func reset() -> void:
	## Forget everything (another body, or a second welcome): no tasks, no events, nothing met.
	_tasks = [{}, {}, {}]
	_events = []
	_seqs = []
	_seq = 0
	_seen = {}
	_cx_seq = -1
	_stakes = {}
	_prev_v = {}
	_day = -1
	_met = {}
	_done_ids = {}
	_pop_at = [-99.0, -99.0, -99.0]
	_toast = ""
	_toast_at = -99.0
	_unseen = []
	_me_id = -1
	_stake_line = ""
	if _built:
		_render()


func unseen() -> Array:
	## The slots whose task was completed while the deck was out of sight and is still waiting to be seen.
	return _unseen.duplicate()


static func top_for(screen_w: float, ask: Rect2) -> float:
	## Where the card's top goes on a screen `screen_w` wide: MARGIN, or ASK_GAP below the ask banner (`ask`, as
	## map_view draws it at the top centre, eased in; empty with none) wherever the two would meet across the screen:
	## a long ask on a narrow screen (with the widest banner, 548 px, below about 1152 px). The banner wins the top:
	## a yes or no waiting on you is time-critical, and the deck isn't.
	if ask.size.x <= 0.0 or ask.size.y <= 0.0:
		return MARGIN
	if ask.end.x + ASK_GAP <= screen_w - MARGIN - WIDTH:
		return MARGIN
	return ask.end.y + ASK_GAP


func dodge(ask: Rect2, screen_w := -1.0) -> void:
	## The card's top for the ask banner now (top_for); the controller calls it each frame. `screen_w`: the width
	## the card is anchored in (its parent's), else the viewport's.
	build()
	var w := screen_w
	if w < 0.0:
		if not is_inside_tree():
			return
		var up := get_parent()
		w = (up as Control).size.x if up is Control else get_viewport_rect().size.x
	var top := top_for(w, ask)
	if not is_equal_approx(offset_top, top):
		offset_top = top
		offset_bottom = top


static func header_text(met: int, collapsed: bool) -> String:
	return "%s · %d/%d %s" % [HEAD, met, SLOTS.size(), ">" if collapsed else "v"]


static func make_snap(me: Dictionary, view: Dictionary, events: Array = [], names: Dictionary = {}, per_day := DAY,
		family: Array = []) -> Dictionary:
	## The snapshot this deck and intro_vignette.gd read, from what ctl_inhabitant holds: client.view at the top
	## level, with client.me, the names it knows, client.seen_events, client.ticks_per_day() and the family.
	var out := view.duplicate()
	out["me"] = me
	out["names"] = names
	out["events"] = events
	out["ticks_per_day"] = per_day
	out["family"] = family
	return out


# ---------------------------------------------------------------- reading a snapshot (shared with intro_vignette.gd)

static func view_of(snap: Dictionary) -> Dictionary:
	## The engine's view in a snapshot: its "view" when it nests one (a welcome), else the snapshot itself.
	var v = snap.get("view")
	return v if v is Dictionary else snap


static func me_of(snap: Dictionary, my_id: int) -> Dictionary:
	## Who this body is: the snapshot's "me" (or a welcome's world.me), else its row in people/agents/villagers,
	## else what the snapshot says at its top level; always with its id.
	var me = snap.get("me")
	if not me is Dictionary:
		var w = snap.get("world")
		me = w.get("me") if w is Dictionary else null
	if me is Dictionary and not me.is_empty():
		var out: Dictionary = me.duplicate()
		if out.get("id") == null:
			out["id"] = my_id
		return out
	for key in ["people", "agents", "villagers"]:
		var rows = snap.get(key)
		if rows is Array:
			for p in rows:
				if p is Dictionary and _int(p.get("id"), -2) == my_id:
					return p.duplicate()
	var out := {"id": my_id}
	for k in ["name", "role", "family", "home"]:
		if snap.get(k) != null:
			out[k] = snap[k]
	return out


static func names_of(snap: Dictionary) -> Dictionary:
	## id -> name for everyone the snapshot names: its "names" first, then whom the view lists (present, seen,
	## kin, asks) and the welcome's people and family.
	var out := {}
	var given = snap.get("names")
	if given is Dictionary:
		for k in given:
			if _int(k, -1) >= 0 and given[k] != null:
				out[_int(k)] = str(given[k])
	var v := view_of(snap)
	var rows := []
	for src in [snap.get("people"), snap.get("family"), v.get("present"), v.get("seen"), v.get("kin")]:
		if src is Array:
			rows.append_array(src)
	var w = snap.get("world")
	if w is Dictionary:
		for src in [w.get("people"), w.get("family")]:
			if src is Array:
				rows.append_array(src)
	for p in rows:
		if p is Dictionary and _int(p.get("id"), -1) >= 0 and p.get("name") != null and not out.has(_int(p["id"])):
			out[_int(p["id"])] = str(p["name"])
	var asks = v.get("asks")
	if asks is Array:
		for q in asks:
			if q is Dictionary and _int(q.get("from"), -1) >= 0 and q.get("name") != null and not out.has(_int(q["from"])):
				out[_int(q["from"])] = str(q["name"])
	var me = snap.get("me")
	if me is Dictionary and _int(me.get("id"), -1) >= 0 and me.get("name") != null and not out.has(_int(me["id"])):
		out[_int(me["id"])] = str(me["name"])
	return out


static func per_day_of(snap: Dictionary) -> int:
	var n = snap.get("ticks_per_day")
	if n == null and snap.get("world") is Dictionary:
		n = snap["world"].get("ticks_per_day")
	return maxi(1, _int(n, DAY))


static func events_of(snap: Dictionary) -> Array:
	var e = snap.get("events")
	return e if e is Array else []


static func role_place(role: String) -> String:
	## Where a trade's day is spent (sim_base.WORKPLACE); the plaza for any other.
	return str(ROLE_PLACE.get(role, "plaza"))


static func place_words(place) -> String:
	## A place in words, as inhabit_ui.place says one: "the field", "the market".
	if place == null or str(place) == "":
		return "the open"
	return "the " + str(place).replace("_", " ")


static func work_title(role: String, v: Dictionary = {}) -> String:
	## A trade's shift in a few words, at its own place. A healer makes remedies only where the world has them.
	var goods = v.get("goods")
	match role:
		"farmer":
			return "Work the plots in the field"
		"woodcutter":
			return "Cut wood in the woods"
		"crafter":
			return "Work at the workshop bench"
		"trader":
			return "Mind your stall at the market"
		"guard":
			return "Keep watch at the plaza"
		"healer":
			if goods is Dictionary and goods.has("remedy"):
				return "Make remedies at the plaza"
	return "Work your shift at %s" % place_words(role_place(role))


static func goods_words(what) -> String:
	## A clause's counts in words: "5 coin", "2 food", "1 food and 3 coin", "1 wood" (as onboard_card says them).
	var parts := []
	if what is Dictionary:
		var keys: Array = what.keys().filter(func(k): return not str(k) in ["food", "coin", "things"])
		keys.sort()
		for k in ["food", "coin"] + keys:
			if _int(what.get(k), 0) > 0:
				parts.append("%d %s" % [_int(what[k]), str(k).replace("_", " ")])
	if parts.is_empty():
		return "something"
	if parts.size() == 1:
		return parts[0]
	return "%s and %s" % [", ".join(parts.slice(0, parts.size() - 1)), parts[-1]]


static func first_name(cx: Dictionary, id: int) -> String:
	var full := str(cx["names"].get(id, ""))
	if full == "" and cx["people"].has(id):
		full = str(cx["people"][id].get("name", ""))
	full = full.strip_edges()
	return full.split(" ")[0] if full != "" else "someone"


static func context(snap: Dictionary, my_id: int, events: Array = [], stakes = null) -> Dictionary:
	## What every pick reads, worked out once: the view, who you are, names, the day's length, who is awake beside
	## you or in reach (`near`), everyone in sight (`people`), your kin, the stakes (onboard_card.stakes) and each
	## contract's clauses and each breach's two sides from the events.
	var v := view_of(snap)
	var me := me_of(snap, my_id)
	var ev: Array = events if not events.is_empty() else events_of(snap)
	var near := []
	var people := {}
	var kin := {}
	for src in [v.get("kin"), snap.get("family")]:
		if src is Array:
			for k in src:
				if k is Dictionary and _int(k.get("id"), -1) >= 0:
					kin[_int(k["id"])] = true
	var present = v.get("present")
	if present is Array:
		for p in present:
			if p is Dictionary and _int(p.get("id"), -1) >= 0:
				var id := _int(p["id"])
				people[id] = p
				if p.get("kin", false):
					kin[id] = true
				if not p.get("asleep", false):
					near.append(id)
	var seen = v.get("seen")
	if seen is Array:
		for p in seen:
			if p is Dictionary and _int(p.get("id"), -1) >= 0:
				var id := _int(p["id"])
				if not people.has(id):
					people[id] = p
				if p.get("reach", false) and not p.get("asleep", false) and not near.has(id):
					near.append(id)
	near.erase(my_id)
	kin.erase(my_id)
	var clause_of := {}   # contract id -> {clause index -> [by, to, what]}
	var breach_of := {}   # breach id -> [by, to]
	for e in ev:
		if not e is Dictionary:
			continue
		var d = e.get("data")
		if not d is Dictionary:
			continue
		match str(e.get("kind", "")):
			"contract":
				var cs = d.get("clauses")
				if cs is Array:
					var cid := _int(e.get("id"), -1)
					clause_of[cid] = {}
					for i in cs.size():
						if cs[i] is Dictionary:
							clause_of[cid][i] = [_int(cs[i].get("by")), _int(cs[i].get("to")),
									cs[i].get("what") if cs[i].get("what") is Dictionary else {}]
			"breach":
				var c = clause_of.get(_int(d.get("contract"), -1), {}).get(_int(d.get("clause"), -1))
				breach_of[_int(e.get("id"), -1)] = [_int(c[0]), _int(c[1])] if c != null \
						else [_int(e.get("actor")), _int(d.get("to"))]
	return {"v": v, "me": me, "me_id": my_id, "role": str(me.get("role", "")), "names": names_of(snap),
			"per_day": per_day_of(snap), "tick": _int(v.get("tick"), 0), "events": ev, "near": near,
			"people": people, "kin": kin, "clause_of": clause_of, "breach_of": breach_of,
			"stakes": stakes if stakes is Dictionary else Card.stakes(ev, my_id, _int(me.get("family"), -1))}


# ---------------------------------------------------------------- the picks (pure)

static func pick_stake(cx: Dictionary, done_ids: Dictionary = {}) -> Dictionary:
	## The pressing stake, most pressing first: a promise open between you and someone (owed to you, then by you,
	## the soonest due), a word broken and not made good, kin who need you (feverish, then out of food), your own
	## fever, your hunger; with none, the promise you have yet to make and keep (quiet: it gives way to any other).
	var st: Dictionary = cx["stakes"]
	for side in ["owed", "owe"]:
		var c := _soonest(st.get(side, []))
		if not c.is_empty():
			return debt_task(cx, side, c)
	for them in st.get("broke_to", []):
		return _task("stake:broke:%d" % int(them), "stake", "broke", "Make good with %s" % first_name(cx, int(them)),
				"You broke your word to them", {"agent_id": int(them)})
	for them in st.get("broken_by", []):
		return _task("stake:broken_by:%d" % int(them), "stake", "broken_by", "Settle with %s" % first_name(cx, int(them)),
				"They broke their word to you", {"agent_id": int(them)})
	var v: Dictionary = cx["v"]
	var goods = v.get("goods")
	var remedy: bool = goods is Dictionary and _int(goods.get("remedy"), 0) > 0
	for id in cx["people"]:
		var p: Dictionary = cx["people"][id]
		if cx["kin"].has(id) and p.get("sick", false) and _awake(p):
			return _task("stake:kin_sick:%d" % id, "stake", "kin_sick",
					("Bring remedy to %s" if remedy else "Check on %s") % first_name(cx, id),
					"Kin with a fever" + (" · you carry a remedy" if remedy else " · try the market"),
					{"agent_id": id})
	for id in cx["near"]:
		var p: Dictionary = cx["people"].get(id, {})
		if cx["kin"].has(id) and p.has("has_food") and not p.get("has_food", true):
			return _task("stake:kin_food:%d" % id, "stake", "kin_food", "Bring food to %s" % first_name(cx, id),
					"Your kin has no food left", {"agent_id": id})
	if _ill(v.get("sick")):
		var days := _int(v.get("sick"), 1) if not v.get("sick") is bool else 1
		return _task("stake:self_sick", "stake", "self_sick", "Take a remedy" if remedy else "Find a remedy",
				"Fever · %d %s left" % [days, "day" if days == 1 else "days"] + ("" if remedy else " · try the market"),
				{} if remedy else {"place": "market"})
	if hungry(v) and not (done_ids.has("stake:hunger") and _int(v.get("hunger"), 0) < HUNGRY):
		var food := _int(v.get("food"), 0)
		var price := _int(v.get("food_price"), 0)
		var detail := "Hungry · you carry %d food" % food if food > 0 else (
				"Out of food · %d coin at the market" % price if price > 0 else "Out of food · try the market")
		return _task("stake:hunger", "stake", "hunger", "Eat or buy food", detail, {} if food > 0 else {"place": "market"})
	var word := _task("stake:word", "stake", "word", "Make a promise, then keep it",
			"Every promise is remembered", {})
	if done_ids.has("stake:word"):
		word = _task("stake:help", "stake", "help", "Lend a neighbour a hand", "Give someone food or coin", {})
	word["quiet"] = true
	return word


static func debt_task(cx: Dictionary, side: String, c: Dictionary) -> Dictionary:
	## A promise open between you and someone, as a task: collect what is owed you, or bring what you owe; a
	## meeting to keep. Its detail is when it falls due; a part paid shows as progress.
	var owed := side == "owed"
	var them := _int(c.get("by") if owed else c.get("to"))
	var who := first_name(cx, them)
	var title := ""
	if str(c.get("kind", "")) == "come":
		var meet: bool = c.get("at") != null and str(c.get("tw", "")) != "soon"
		if owed:
			title = ("Meet %s" if meet else "Expect a visit from %s") % who
		else:
			title = ("Meet %s" if meet else "Visit %s") % who
	else:
		var what: Dictionary = c.get("what") if c.get("what") is Dictionary else {}
		if owed:
			title = "Collect %s from %s" % [goods_words(what), who]
		else:
			var verb := "Repay" if _int(what.get("coin"), 0) > 0 else ("Bring" if _int(what.get("food"), 0) > 0 else "Hand over")
			title = "%s %s to %s" % [verb, goods_words(what), who]
	var short := {}
	for k in cx["names"]:
		short[k] = first_name(cx, int(k))
	var when := Card.when(c, int(cx["tick"]), short, cx["me"])
	var detail := ("Due " + when) if when.begins_with("by ") else (when.left(1).to_upper() + when.substr(1))
	var target := {"agent_id": them}
	if c.get("place") != null and str(c["place"]) != "":
		target["place"] = str(c["place"])
	var t := _task("stake:%s:%d" % [side, them], "stake", side, title, detail, target)
	var paid := _paid_share(cx, c, them, owed)
	if paid.y > 0:
		t["progress"] = clampf(paid.x / paid.y, 0.0, 1.0)
		t["detail"] = "%d of %d paid · %s" % [int(paid.x), int(paid.y), when]
	return t


static func pick_work(cx: Dictionary, stage := 0) -> Dictionary:
	## Your trade's task at `stage`: 0 the shift at its place, 1 the market to sell or trade what you made. Those
	## with no trade walk to the plaza (0) or the market (1).
	var role: String = cx["role"]
	var v: Dictionary = cx["v"]
	var here := str(v.get("place", "")) if v.get("place") != null else ""
	if role in NO_TRADE:
		var to := "plaza" if stage % 2 == 0 else "market"
		if here == to:  # already there: the other one, so the walk can be made
			to = "market" if to == "plaza" else "plaza"
		return _task("work:walk:%s" % to, "work", "walk", "Spend time at the plaza" if to == "plaza" else "Visit the market",
				_heading(v, to), {"place": to})
	if stage % 2 == 1:
		var title := "Strike a trade at the market" if role == "trader" else "Trade or use your craft"
		var detail := "Sell at the stall or strike a deal" if here == "market" else _heading(v, "market")
		return _task("work:trade:%s" % role, "work", "trade", title, detail, {"place": "market"})
	var place := role_place(role)
	var t := _task("work:shift:%s" % role, "work", "work", work_title(role, v), _work_detail(v, place), {"place": place})
	t["progress"] = work_ratio(v)
	return t


static func work_ratio(v: Dictionary) -> float:
	## How far the unit of work at a source has come, 0..1, or -1 while there is none (work_ui.work_progress).
	var w := WorkUI.work_progress(v, {})
	return float(w["ratio"]) if not w.is_empty() else -1.0


static func pick_social(cx: Dictionary, done_ids: Dictionary = {}) -> Dictionary:
	## The village's word: the ask waiting on you that lapses first, kin awake beside you, a neighbour to greet,
	## someone in reach to strike a deal with; else where people gather (quiet).
	var v: Dictionary = cx["v"]
	var best := {}
	var asks = v.get("asks")
	if asks is Array:
		for q in asks:
			if q is Dictionary and _int(q.get("from"), -1) >= 0 and (best.is_empty() or _int(q.get("until"), 0) < _int(best.get("until"), 0)):
				best = q
	if not best.is_empty():
		var from := _int(best["from"])
		var line := str(Game.ask_prompt({"asks": [best]}).get("line", ""))
		return _task("social:ask:%d" % from, "social", "ask", "Answer %s" % first_name(cx, from),
				(line if line != "" else "They asked you something") + " · Y or N", {"agent_id": from})
	for id in cx["near"]:
		if cx["kin"].has(id) and not done_ids.has("social:talk:%d" % id):
			return _task("social:talk:%d" % id, "social", "talk", "Talk with %s" % first_name(cx, id),
					"Your kin is here · Enter to talk", {"agent_id": id})
	var hi := Card.greet(v, cx["names"], -1, int(cx["me_id"]))
	if not hi.is_empty() and not done_ids.has("social:talk:%d" % int(hi["id"])):
		return _task("social:talk:%d" % int(hi["id"]), "social", "talk", "Say hello to %s" % first_name(cx, int(hi["id"])),
				"Here with you · Enter to talk", {"agent_id": int(hi["id"])})
	var offer = v.get("offer")
	if offer is Dictionary and offer.get("offer") is Array:
		for x in offer["offer"]:
			var id := _int(x, -1)
			if id >= 0 and id != int(cx["me_id"]) and not done_ids.has("social:deal:%d" % id):
				return _task("social:deal:%d" % id, "social", "deal", "Strike a deal with %s" % first_name(cx, id),
						"In reach · E to offer a deal", {"agent_id": id})
	var at := str(v.get("place", "")) if v.get("place") != null else ""
	var t := _task("social:mingle", "social", "mingle", "Find someone to talk to",
			"People gather at the plaza" if at != "plaza" else "Walk up to anyone and press Enter",
			{"place": "plaza"} if at != "plaza" else {})
	t["quiet"] = true
	return t


static func hungry(v: Dictionary) -> bool:
	## Your body is hungry (inhabit_ui.hunger_word) or carries no food at all.
	if v.get("hunger") != null and _int(v["hunger"], 0) >= HUNGRY:
		return true
	return v.get("food") != null and _int(v["food"], 1) <= 0


static func done_detail(kind: String, why := "") -> String:
	## The detail of a task of `kind` once ticked (DONE_DETAIL, closer by DONE_BY): `why` is what completed it, as
	## _completed says it ("eat", "kept", "receipt:buy_food", or the view's "fed", "food", "well", "unit", "here").
	var by = DONE_BY.get(kind, {})
	if by is Dictionary and by.has(why):
		return str(by[why])
	return str(DONE_DETAIL.get(kind, "Done"))


# ---------------------------------------------------------------- following the tasks

func _step(i: int, t: Dictionary, cx: Dictionary, now: float) -> Dictionary:
	## Slot i's task after this update: completed by what just happened, kept while it stands (a quiet one gives way
	## to anything real), else the next one dealt.
	if t.is_empty():
		var stage := 1 if i == 1 and _shift_done_today(cx) else 0
		return _deal(i, cx, stage)
	if t.get("done", false):
		if float(t.get("done_at", 0.0)) < 0.0:
			return t  # ticked while the deck was hidden: it holds its slot until it has been seen (_reveal)
		if now - float(t.get("done_at", now)) >= HOLD_S:
			return _deal(i, cx, int(t.get("stage", 0)) + 1)
		return t
	var why := _completed(t, cx)
	if why != "":
		return _complete(i, t, now, why)
	var again := _again(i, t, cx)
	if again.is_empty():
		return _deal(i, cx, int(t.get("stage", 0)))
	if again.get("quiet", false):
		var other := _pick(i, cx, int(t.get("stage", 0)))
		if not other.get("quiet", false) and str(other["id"]) != str(again["id"]):
			return _fresh(other, cx, int(t.get("stage", 0)))
	return again


func _pick(i: int, cx: Dictionary, stage: int) -> Dictionary:
	match SLOTS[i]:
		"stake":
			return pick_stake(cx, _done_ids)
		"work":
			return pick_work(cx, stage)
	return pick_social(cx, _done_ids)


func _deal(i: int, cx: Dictionary, stage: int) -> Dictionary:
	return _fresh(_pick(i, cx, stage), cx, stage)


func _fresh(t: Dictionary, cx: Dictionary, stage: int) -> Dictionary:
	## A task as dealt now: completed only by what happens from here on.
	t["since_tick"] = int(cx["tick"])
	t["since_seq"] = _seq
	t["stage"] = stage
	t["done"] = false
	t["done_at"] = -1.0
	return t


func _again(i: int, t: Dictionary, cx: Dictionary) -> Dictionary:
	## `t` as it stands now (its words and bar brought up to date), or {} when it no longer does.
	var p := _pick(i, cx, int(t.get("stage", 0)))
	var keep := {}
	if str(p.get("id", "")) == str(t["id"]):
		keep = p
	else:
		keep = _still(t, cx)
	if keep.is_empty():
		return {}
	for k in ["since_tick", "since_seq", "stage", "done", "done_at"]:
		keep[k] = t[k]
	return keep


func _still(t: Dictionary, cx: Dictionary) -> Dictionary:
	## A task the pick no longer leads with, while what it follows still stands: re-said from the world, else {}.
	var key := str(t["id"]).get_slice(":", 2)
	var id := key.to_int() if key.is_valid_int() else -1
	var st: Dictionary = cx["stakes"]
	match str(t.get("kind", "")):
		"owed", "owe":
			var side := str(t["kind"])
			var mine: Array = st.get(side, []).filter(func(c): return _int(c.get("by") if side == "owed" else c.get("to")) == id)
			return debt_task(cx, side, _soonest(mine)) if not mine.is_empty() else {}
		"broke":
			return t.duplicate() if st.get("broke_to", []).has(id) else {}
		"broken_by":
			return t.duplicate() if st.get("broken_by", []).has(id) else {}
		"kin_sick":
			var p = cx["people"].get(id)
			return t.duplicate() if p is Dictionary and p.get("sick", false) else {}
		"kin_food":
			var p = cx["people"].get(id)
			return t.duplicate() if p is Dictionary and p.has("has_food") and not p.get("has_food", true) else {}
		"self_sick":
			return t.duplicate() if _ill(cx["v"].get("sick")) else {}
		"hunger":
			return t.duplicate() if hungry(cx["v"]) else {}
		"ask":
			var asks = cx["v"].get("asks")
			var waiting: bool = asks is Array and asks.any(func(q): return q is Dictionary and _int(q.get("from"), -1) == id)
			return t.duplicate() if waiting else {}
		"talk":
			return t.duplicate() if cx["near"].has(id) else {}
		"deal":
			var offer = cx["v"].get("offer")
			return t.duplicate() if offer is Dictionary and offer.get("offer") is Array \
					and offer["offer"].any(func(x): return _int(x, -1) == id) else {}
		"walk":
			var keep := t.duplicate()
			var to := str(t["target"].get("place", ""))
			keep["detail"] = "You're here" if str(cx["v"].get("place", "")) == to else _heading(cx["v"], to)
			return keep
		"word", "help", "mingle":
			return t.duplicate()
	return {}


func _completed(t: Dictionary, cx: Dictionary) -> String:
	## What has happened since `t` was dealt that completes it, "" for nothing yet: an event of the kind it waits on
	## (taken in after it, and no more than FRESH_SLACK ticks older), said as its kind ("eat", "kept"; a receipt as
	## "receipt:" and its action), or the view's own change since the last update ("fed": hunger fell below HUNGRY,
	## "food": food in hand where there was none, "well": the fever gone, "unit": a unit of work done, "here": arrived).
	var me := int(cx["me_id"])
	var key := str(t["id"]).get_slice(":", 2)
	var them := key.to_int() if key.is_valid_int() else -1
	var v: Dictionary = cx["v"]
	var pv := _prev_v
	var kind := str(t.get("kind", ""))
	for j in range(_events.size() - 1, -1, -1):  # newest first: stop at what came in before the task was dealt
		if int(_seqs[j]) <= int(t.get("since_seq", 0)):
			break
		var e = _events[j]
		if not e is Dictionary or _int(e.get("tick"), 0) < int(t.get("since_tick", 0)) - FRESH_SLACK:
			continue
		if _completes(kind, them, e, me, cx):
			var ek := str(e.get("kind", ""))
			var d = e.get("data")
			return "receipt:" + str(d.get("action", "")) if ek == "receipt" and d is Dictionary else ek
	if pv.is_empty():
		return ""
	match kind:
		"hunger":
			if _int(pv.get("hunger"), 0) >= HUNGRY and _int(v.get("hunger"), 0) < HUNGRY:
				return "fed"
			if pv.get("food") != null and _int(pv["food"], 0) <= 0 and _int(v.get("food"), 0) > 0:
				return "food"
		"self_sick":
			if _ill(pv.get("sick")) and v.get("sick") != null and not _ill(v.get("sick")):
				return "well"
		"work":
			var was := work_ratio(pv)
			var w = v.get("work")
			var pw = pv.get("work")
			var same: bool = w is Dictionary and pw is Dictionary and _int(w.get("source"), -1) == _int(pw.get("source"), -2)
			if same and was >= 0.5 and work_ratio(v) >= 0.0 and work_ratio(v) < was:  # a unit done, the next begun
				return "unit"
		"walk":
			var to := str(t["target"].get("place", ""))
			if str(v.get("place", "")) == to and str(pv.get("place", "")) != to:
				return "here"
	return ""


static func _completes(kind: String, them: int, e: Dictionary, me: int, cx: Dictionary) -> bool:
	## Whether event `e` completes a task of `kind` (about villager `them`) for body `me`.
	var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
	var ek := str(e.get("kind", ""))
	var actor := _int(e.get("actor"), -1)
	match kind:
		"owed", "owe":
			if ek != "kept":
				return false
			var c = cx["clause_of"].get(_int(d.get("contract"), -1), {}).get(_int(d.get("clause"), -1))
			var by := _int(c[0]) if c != null else actor
			var to := _int(c[1]) if c != null else _int(d.get("to"), -1)
			return (by == them and to == me) if kind == "owed" else (by == me and to == them)
		"broke", "broken_by":
			if ek != "mended":
				return false
			var b = cx["breach_of"].get(_int(d.get("breach"), -1))
			var by := _int(b[0]) if b != null else actor
			var to := _int(b[1]) if b != null else _int(d.get("to"), -1)
			return (by == me and to == them) if kind == "broke" else (by == them and to == me)
		"kin_sick":
			return _talked(e, me, them) or (ek == "receipt" and actor == me and d.get("ok", false) and _to(d) == them) \
					or (ek == "recover" and (actor == them or _int(d.get("agent"), -1) == them))
		"kin_food":
			return (ek == "receipt" and actor == me and d.get("ok", false) and str(d.get("action", "")) == "give_food" and _to(d) == them) \
					or (ek == "deal" and d.get("ok", false) and _int(d.get("from"), -1) == me and _to(d) == them
						and d.get("gives") is Dictionary and _int(d["gives"].get("food"), 0) > 0)
		"self_sick":
			return actor == me and ((ek == "receipt" and d.get("ok", false) and str(d.get("action", "")) == "take_remedy")
					or (ek == "spent" and str(d.get("on", "")) == "sick"))
		"hunger":
			return actor == me and (ek == "eat" or (ek == "receipt" and d.get("ok", false) and str(d.get("action", "")) == "buy_food"))
		"word":
			return actor == me and ek in ["kept", "mended"]
		"help":
			return ek == "receipt" and actor == me and d.get("ok", false) and str(d.get("action", "")) in ["give_food", "give_coin", "hand"]
		"work":
			return actor == me and ek in MAKE_KINDS
		"trade":
			if ek == "deal":
				return d.get("ok", false) and (actor == me or _int(d.get("from"), -1) == me or _to(d) == me)
			return actor == me and (ek in ["sell", "sell_good"]
					or (ek == "receipt" and d.get("ok", false) and str(d.get("action", "")) in TRADE_ACTS))
		"ask":
			return ek == "receipt" and actor == me and d.get("ok", false) and str(d.get("action", "")) in ["agree", "decline"] \
					and (_to(d) == them or _int(d.get("target"), -1) == them)
		"talk":
			return _talked(e, me, them)
		"deal":
			var party := actor == me or _int(d.get("from"), -1) == me or _to(d) == me
			var other := actor == them or _int(d.get("from"), -1) == them or _to(d) == them
			return ek == "deal" and d.get("ok", false) and party and other
		"mingle":
			return _talked(e, me, -1)
	return false


func _complete(i: int, t: Dictionary, now: float, why := "") -> Dictionary:
	t["done"] = true
	t["detail"] = done_detail(str(t.get("kind", "")), why)  # what was done, not what stood open (DONE_DETAIL)
	if float(t.get("progress", -1.0)) >= 0.0:
		t["progress"] = 1.0
	_met[SLOTS[i]] = true
	_done_ids[str(t["id"])] = true
	if _hidden():
		# out of sight: ticked now, but its pop, its line and its hold wait until the deck is seen (_reveal);
		# done_at < 0 is what keeps it in its slot meanwhile (_step, _process)
		t["done_at"] = -1.0
		if not _unseen.has(i):
			_unseen.append(i)
	else:
		t["done_at"] = now
		_pop_at[i] = now
		_toast = DONE_LINE + str(t["title"])
		_toast_at = now
	task_completed.emit(str(t["id"]), str(t["title"]))  # the act itself is marked now (the controller's sound)
	return t


func _hidden() -> bool:
	## Out of sight in a tree that draws it. A deck in no tree is only read (tests, tools), and completes as ever.
	return is_inside_tree() and not is_visible_in_tree()


func _notification(what: int) -> void:
	if what == NOTIFICATION_VISIBILITY_CHANGED and not _unseen.is_empty() and is_visible_in_tree():
		_reveal()


func _reveal() -> void:
	## The deck is seen again: each task ticked while it was hidden pops now, the foot line says the first of them
	## (and how many more), and each one's hold runs from now.
	var now := _now()
	var titles := []
	for i in _unseen:
		var t: Dictionary = _tasks[i] if int(i) < _tasks.size() else {}
		if t.get("done", false) and float(t.get("done_at", 0.0)) < 0.0:
			t["done_at"] = now
			_pop_at[i] = now
			titles.append(str(t["title"]))
	_unseen.clear()
	if not titles.is_empty():
		_toast = DONE_LINE + str(titles[0]) + (" · +%d more" % (titles.size() - 1) if titles.size() > 1 else "")
		_toast_at = now
	_render()


func _drop_unseen() -> void:
	## A new village day: a completion still unseen is let go with its day (the slot is dealt afresh).
	for i in _unseen:
		if int(i) < _tasks.size() and (_tasks[i] as Dictionary).get("done", false) and float(_tasks[i].get("done_at", 0.0)) < 0.0:
			_tasks[i] = {}
	_unseen.clear()


func _shift_done_today(cx: Dictionary) -> bool:
	## Whether a unit of your work already landed this village day (before the deck was dealt).
	var me := int(cx["me_id"])
	var today := int(cx["tick"]) / int(cx["per_day"])
	for e in _events:
		if e is Dictionary and _int(e.get("actor"), -1) == me and str(e.get("kind", "")) in MAKE_KINDS \
				and _int(e.get("tick"), -1) / int(cx["per_day"]) == today:
			return true
	return false


func _take(evs: Array) -> void:
	## Takes in events not seen before (by id; one without an id by its whole text), in the order they come.
	for e in evs:
		if not e is Dictionary:
			continue
		var key = _int(e.get("id"), -1) if e.get("id") != null else JSON.stringify(e)
		if _seen.has(key):
			continue
		_seen[key] = true
		_seq += 1
		_events.append(e)
		_seqs.append(_seq)
	if _events.size() > EVENTS_MAX:
		var keep := []
		var keep_seqs := []
		var drop := _events.size() - EVENTS_MAX
		for j in _events.size():
			var k := str(_events[j].get("kind", ""))
			if drop > 0 and not k in ["contract", "breach"]:
				drop -= 1
				continue
			keep.append(_events[j])
			keep_seqs.append(_seqs[j])
		_events = keep
		_seqs = keep_seqs


func _context(snap: Dictionary, my_id: int) -> Dictionary:
	## context() over the events taken in, its stakes worked out again only when an event came in.
	if _cx_seq != _seq:
		_cx_seq = _seq
		_stakes = {}
	var cx := context(snap, my_id, _events, _stakes if not _stakes.is_empty() else null)
	_stakes = cx["stakes"]
	return cx


func _now() -> float:
	return float(now_fn.call()) if now_fn.is_valid() else Time.get_ticks_msec() / 1000.0


func _process(_delta: float) -> void:
	if not _built:
		return
	var now := _now()
	var advance := false
	for i in _tasks.size():
		var t: Dictionary = _tasks[i]
		# done_at < 0: ticked while hidden and not seen yet (now - -1 would pass the hold at once): never moves on
		if t.get("done", false) and float(t.get("done_at", 0.0)) >= 0.0 and now - float(t.get("done_at", now)) >= HOLD_S \
				and not _last_snap.is_empty():
			advance = true
	if advance:  # a ticked task moves on even in a paused world, without waiting for the next snapshot
		update_from_snap(_last_snap, _me_id)
		return
	var busy := now - _toast_at < TOAST_S + 0.1
	for i in _rows.size():
		if now - float(_pop_at[i]) < POP_S + 0.05:
			busy = true
	if busy:
		_animate()
	if _foot_toast and now - _toast_at >= TOAST_S:
		_render()  # the toast is over: the hint again


# ---------------------------------------------------------------- drawing

func _render() -> void:
	## Puts the tasks into the rows, the count in the header and the foot line (after a change), then _animate().
	if not _built:
		return
	var now := _now()
	_head.text = header_text(_met.size(), _collapsed)
	_head.queue_redraw()
	for i in _rows.size():
		var r: Dictionary = _rows[i]
		var t: Dictionary = _tasks[i]
		var done: bool = t.get("done", false)
		(r["panel"] as Control).visible = not t.is_empty()
		(r["title"] as Label).text = str(t.get("title", ""))
		(r["detail"] as Label).text = str(t.get("detail", ""))
		if r.get("done_col") != done:
			r["done_col"] = done
			(r["title"] as Label).add_theme_color_override("font_color", Look.GOOD if done else Look.TEXT)
		(r["panel"] as Control).tooltip_text = "%s\n%s" % [t.get("title", ""), t.get("detail", "")] if not t.is_empty() else ""
	var toast_on := _toast != "" and now - _toast_at < TOAST_S
	_foot.text = _toast if toast_on else HINT
	if toast_on != _foot_toast:
		_foot_toast = toast_on
		_foot.add_theme_color_override("font_color", Look.GOOD if toast_on else Look.MUTED)
	# with a stakes line up the foot stays away (03 §2.5: the stakes line takes the hint's room), and a completion's
	# toast says itself in the stakes line's room, held at that line's height so the rows stay put: the card is never
	# taller for a toast, so it never runs past MAX_BOTTOM
	var stake_up := _stake_line != "" and not _collapsed
	var here := stake_up and toast_on
	if here != _stake_toast:
		_stake_toast = here
		_stakes_l.custom_minimum_size.y = _stakes_l.size.y if here else 0.0
		_stakes_l.add_theme_color_override("font_color", Look.GOOD if here else Look.WARM)
	_stakes_l.text = _toast if here else _stake_line
	_stakes_l.visible = stake_up
	_foot.visible = not _collapsed and _stake_line == ""
	_animate()


func _animate() -> void:
	## What moves each frame: a row's gold flash (or the pointer over it), the check's pop, the toast's fade.
	if not _built:
		return
	var now := _now()
	for i in _rows.size():
		var r: Dictionary = _rows[i]
		var done: bool = (_tasks[i] as Dictionary).get("done", false)
		var u := clampf((now - float(_pop_at[i])) / POP_S, 0.0, 1.0)
		var flash := flash_fill(u) if done and u < 1.0 else Color(0, 0, 0, 0)
		var st: StyleBoxFlat = r["style"]
		st.bg_color = flash if flash.a > 0.0 else (HOVER_FILL if _hover == i else Color(0, 0, 0, 0))
		st.border_color = Color(Look.DOCK_BRACKET, 1.0 if flash.a > 0.0 else (0.6 if _hover == i else 0.0))
		(r["panel"] as Control).queue_redraw()
		(r["mark"] as Control).queue_redraw()
		(r["bar"] as Control).queue_redraw()
	var fade := 0.35 + 0.65 * clampf((TOAST_S - (now - _toast_at)) / 0.6, 0.0, 1.0)
	_foot.modulate.a = fade if _foot_toast else 1.0
	_stakes_l.modulate.a = fade if _stake_toast else 1.0
	queue_redraw()


func _make_row(i: int) -> Dictionary:
	var panel := PanelContainer.new()
	panel.name = "Task%d" % i
	panel.focus_mode = Control.FOCUS_NONE
	panel.mouse_filter = Control.MOUSE_FILTER_STOP
	panel.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	var st := StyleBoxFlat.new()
	st.bg_color = Color(0, 0, 0, 0)
	st.border_color = Color(Look.DOCK_BRACKET, 0.0)
	st.border_width_left = 2
	st.set_corner_radius_all(2)
	st.content_margin_left = 6
	st.content_margin_right = 6
	st.content_margin_top = 4
	st.content_margin_bottom = 4
	panel.add_theme_stylebox_override("panel", st)
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	_quiet(h)
	panel.add_child(h)
	var mark := Control.new()
	mark.name = "Check"
	mark.custom_minimum_size = Vector2(16, 18)
	mark.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	_quiet(mark)
	mark.draw.connect(_draw_mark.bind(i))
	h.add_child(mark)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 0)
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_quiet(col)
	h.add_child(col)
	var title := _line(Look.FS_SMALL + 1, Look.TEXT, Look.bold())
	title.name = "Title"
	col.add_child(title)
	var detail := _line(Look.FS_SMALL, Look.MUTED)
	detail.name = "Detail"
	col.add_child(detail)
	var bar := Control.new()
	bar.name = "Bar"
	bar.custom_minimum_size = Vector2(0, 5)
	_quiet(bar)
	bar.draw.connect(_draw_bar.bind(i))
	col.add_child(bar)
	panel.gui_input.connect(_row_input.bind(i))
	panel.mouse_entered.connect(_on_hover.bind(i, true))
	panel.mouse_exited.connect(_on_hover.bind(i, false))
	_rows_box.add_child(panel)
	return {"panel": panel, "style": st, "mark": mark, "title": title, "detail": detail, "bar": bar}


func _on_hover(i: int, on: bool) -> void:
	if on:
		_hover = i
	elif _hover == i:
		_hover = -1
	_animate()


func _row_input(ev: InputEvent, i: int) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		request_focus(i)
		var p: Control = _rows[i]["panel"]
		if p.is_inside_tree():
			p.accept_event()  # a click on the card never walks the body under it


func _line(fs: int, col: Color, font: Font = null) -> Label:
	var l := Label.new()
	_quiet(l)
	l.clip_text = true
	l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	l.autowrap_mode = TextServer.AUTOWRAP_OFF
	l.add_theme_font_size_override("font_size", fs)
	l.add_theme_color_override("font_color", col)
	if font != null:
		l.add_theme_font_override("font", font)
	return l


static func _quiet(c: Control) -> void:
	## Never takes the keys (Enter stays the chat's, WASD your feet's), and lets the pointer through to its row.
	c.focus_mode = Control.FOCUS_NONE
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE


static func flash_fill(u: float) -> Color:
	## A completed row's gold flash, `u` of the way through POP_S: FLASH_ALPHA at its height, gone at its end.
	return Color(Look.DOCK_BRACKET, FLASH_ALPHA * (1.0 - clampf(u, 0.0, 1.0)))


static func _panel_style() -> StyleBoxFlat:
	var sb := Look.box(Color(Look.INK, Look.PLATE_ALPHA), Color(Look.EDGE, 0.35), 2, 1, 6)
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 7
	sb.content_margin_bottom = 8
	return sb


static func _caps_font() -> FontVariation:
	## The header's letter-spaced bold capitals.
	if _caps == null:
		_caps = FontVariation.new()
		_caps.base_font = ThemeDB.fallback_font
		_caps.variation_embolden = 0.6
		_caps.spacing_glyph = 1
	return _caps


func _draw_frame() -> void:
	Look.brackets(self, Rect2(Vector2.ZERO, size), Look.DOCK_BRACKET, 4.0, 10.0, 1.5, 0.9)


func _draw_head() -> void:
	## "OBJECTIVES · 1/3" in pale gold, a chevron after it (down: open, right: collapsed), and the O keycap.
	var fs := Look.FS_SMALL
	var text := "%s · %d/%d" % [HEAD, _met.size(), SLOTS.size()]
	var base := (_head.size.y + fs) / 2.0 - 2.0
	var w := Look.text(_head, Vector2(5, base), text, fs, Look.DOCK_BRACKET, _caps_font())
	var c := Vector2(5 + w + 10, _head.size.y / 2.0)
	var pts := PackedVector2Array([c + Vector2(-2.5, -4), c + Vector2(2.5, 0), c + Vector2(-2.5, 4)]) if _collapsed \
			else PackedVector2Array([c + Vector2(-4, -2.5), c + Vector2(0, 2.5), c + Vector2(4, -2.5)])
	_head.draw_polyline(pts, Look.DOCK_BRACKET, 1.6, true)
	var cap_w := maxf(Look.width("O", Look.FS_SMALL - 1, Look.bold()) + 12.0, 22.0)
	Look.keycap(_head, Vector2(_head.size.x - cap_w - 2.0, (_head.size.y - 22.0) / 2.0), "O", 0.9)


func _draw_mark(i: int) -> void:
	## The check box: an outline while open (pale gold once its slot is met today), filled gold with a check when
	## done, popping in (game_look.ease_back) for POP_S.
	var m: Control = _rows[i]["mark"]
	var t: Dictionary = _tasks[i]
	if t.is_empty():
		return
	var c := Vector2(m.size.x / 2.0, 10.0)
	var u := clampf((_now() - float(_pop_at[i])) / POP_S, 0.0, 1.0)
	var s := 0.55 + 0.45 * Look.ease_back(u) if t.get("done", false) else 1.0
	m.draw_set_transform(c, 0.0, Vector2(s, s))
	var box := Rect2(Vector2(-6.5, -6.5), Vector2(13, 13))
	if t.get("done", false):
		m.draw_rect(box, Look.DOCK_BRACKET)
		m.draw_polyline(PackedVector2Array([Vector2(-3.5, 0.2), Vector2(-1.0, 2.9), Vector2(3.8, -2.9)]), Look.INK, 2.0, true)
	else:
		var met: bool = _met.has(SLOTS[i])
		m.draw_rect(box, Color(Look.DOCK_BRACKET, 0.95) if met else Color(Look.MUTED, 0.9), false, 1.5)
	m.draw_set_transform(Vector2.ZERO)


func _draw_bar(i: int) -> void:
	## A thin bar under the task while it has a share done (work at a source, a debt part paid).
	var b: Control = _rows[i]["bar"]
	var p := float((_tasks[i] as Dictionary).get("progress", -1.0))
	if p < 0.0:
		return
	var r := Rect2(Vector2(0, 2), Vector2(b.size.x, 3))
	b.draw_rect(r, Color(1, 1, 1, 0.12))
	if p > 0.0:
		b.draw_rect(Rect2(r.position, Vector2(r.size.x * clampf(p, 0.0, 1.0), r.size.y)),
				Look.GOOD if (_tasks[i] as Dictionary).get("done", false) else Look.DOCK_BRACKET)


# ---------------------------------------------------------------- small readers

static func _task(id: String, slot: String, kind: String, title: String, detail: String, target: Dictionary) -> Dictionary:
	return {"id": id, "slot": slot, "kind": kind, "title": title, "detail": detail, "done": false, "progress": -1.0,
			"target": target}


static func _public(t: Dictionary) -> Dictionary:
	return {"id": str(t["id"]), "slot": str(t["slot"]), "title": str(t["title"]), "detail": str(t["detail"]),
			"done": bool(t.get("done", false)), "progress": float(t.get("progress", -1.0)),
			"target": (t.get("target", {}) as Dictionary).duplicate()}


static func _soonest(cs: Array) -> Dictionary:
	## The promise that falls due first; one with no due time left after those that have one (story_thread._soonest).
	var best := {}
	for c in cs:
		if c is Dictionary and (best.is_empty() or (c.get("due") != null and (best.get("due") == null or _int(c["due"]) < _int(best["due"])))):
			best = c
	return best


static func _paid_share(cx: Dictionary, c: Dictionary, them: int, owed: bool) -> Vector2:
	## (paid, whole) of a promise's goods, where its contract clause is the one open clause of that pair and kind;
	## (0, 0) when there is nothing to show (none paid yet, or which clause it is can't be told).
	if str(c.get("kind", "")) == "come" or not c.get("what") is Dictionary:
		return Vector2.ZERO
	var by := them if owed else int(cx["me_id"])
	var to := int(cx["me_id"]) if owed else them
	var hits := []
	for cid in cx["clause_of"]:
		for i in cx["clause_of"][cid]:
			var x: Array = cx["clause_of"][cid][i]
			if int(x[0]) == by and int(x[1]) == to and (x[2] as Dictionary).keys() == (c["what"] as Dictionary).keys():
				hits.append(x[2])
	if hits.size() != 1:
		return Vector2.ZERO
	var whole := 0
	var left := 0
	for k in hits[0]:
		whole += maxi(0, _int(hits[0][k], 0))
		left += maxi(0, _int(c["what"].get(k), 0))
	return Vector2(whole - left, whole) if whole > 0 and left < whole else Vector2.ZERO


static func _work_detail(v: Dictionary, place: String) -> String:
	if v.get("asleep", false):
		return "Asleep · it waits for morning"
	var w := WorkUI.work_progress(v, {})
	if not w.is_empty():
		var doing := str(DOING.get(str(w["kind"]), w["label"]))
		return "%s · %d%%" % [doing, int(round(float(w["ratio"]) * 100.0))]
	var note := WorkUI.waiting_note(v).trim_prefix("Work ")  # "Paused · all sources occupied": the row is narrow
	if note != "":
		return note.left(1).to_upper() + note.substr(1)
	if str(v.get("place", "")) == place:  # a source to work (make work real) is E's; a bench, a stall or a watch runs on
		return "You're here · E to start work" if not WorkUI.work_at_ids(v).is_empty() else "You're here · stay to work"
	return _heading(v, place)


static func _heading(v: Dictionary, place: String) -> String:
	var r = v.get("route")
	if r is Dictionary and str(r.get("to", "")) == place:
		return "On your way to %s" % place_words(place)
	return "Head to %s" % place_words(place)


static func _talked(e: Dictionary, me: int, them: int) -> bool:
	## A line between you and `them` (anyone, with -1): yours to them, or theirs to you.
	if not str(e.get("kind", "")) in TALK_KINDS:
		return false
	var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
	var actor := _int(e.get("actor"), -1)
	var other := _int(d.get("with"), _to(d))
	if actor == me:
		return other >= 0 and other != me and (them < 0 or other == them)
	return other == me and actor >= 0 and (them < 0 or actor == them)


static func _to(d: Dictionary) -> int:
	return _int(d.get("to"), -1)


static func _awake(p: Dictionary) -> bool:
	## As story_thread._seen_awake: one far off and standing in a house isn't taken to be up.
	if p.has("asleep"):
		return not bool(p["asleep"])
	if p.get("route") != null or p.has("track"):
		return true
	return not str(p.get("place", "")).begins_with("house_")


static func _ill(s) -> bool:
	## The view's `sick` is the days the fever has left; a bare true reads as ill too.
	if s is bool:
		return s
	return typeof(s) in [TYPE_INT, TYPE_FLOAT] and int(s) > 0


static func _int(x, d := -1) -> int:
	## A whole number from what JSON gave (a float), a string of digits, else `d`.
	if typeof(x) in [TYPE_INT, TYPE_FLOAT]:
		return int(x)
	if typeof(x) == TYPE_STRING and str(x).is_valid_int():
		return str(x).to_int()
	return d
