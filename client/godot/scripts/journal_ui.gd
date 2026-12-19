# Lane 4 slice C: the pocket journal (J or Tab), a page of paper over the clean view with three tabs: the promises
# that stand (promise_list.gd's own lines, meetings with their place and hour), the people your body has met (seen
# awake beside it, or spoken with: where you last saw them and how many words passed), and the last words heard
# (a ring of HEARD_MAX lines, with their time; in a --goods world also what you made, used and bought, and a seller
# who had none, goods_table.gd's words; and a line of yours that held nothing, the feed's words, C-E1b). Everything
# in it came to this body: the views, the events and the words the server sent it. The data half is plain functions
# over those, so tests/test_journal.gd runs headless.
# Aorangi Wave B (03-client-ux-spec.md §2.3, §2.4; PD3): the Promises tab opens on your word as a ledger, the
# tallies of your own kept, late, broken and made-good promises (and the word kept and broken to you), then the
# households' signs (view.standing.signs, E156), a line a household, worded here from the sign's kind, its `with` and
# the event it cites (chronicle.gd's sign_line: Engine 156 sends no line of its own), a sign of a kind it has no words
# for left out: never a tier, a score or a count of anyone's regard. A fourth tab, Household, is the day-book: an entry
# a village day, newest first, headed by that day's dawn card as it was said, then the day's facts (chronicle.gd's
# row: made, sold, the purse's change, promises kept and broken, the tasks done, what was said of you) and its
# chapters' beats; away from the plaza, the chest's last reading leads it.
# Wave E C-EI (Engine 157, each only where the engine sends it, so against Engine 156 the page is as it was): a field
# you worked for someone goes in the Heard Log as work, in the feed's words ("Worked the field for Rodelu: 3 food",
# work_ui.produce_for_feed_line: the food stays in your pack, so never "gave"); your gifts to the village go in the
# day-book under their day ("Gave 5 coin to the village chest", "Gave 1 food to the granary"); and the kept reading
# says the granary where the reading had one (notice_board.reading_line).
extends Control

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Chronicle := preload("res://scripts/chronicle.gd")
const NoticeBoard := preload("res://scripts/notice_board.gd")
const WorkUI := preload("res://scripts/work_ui.gd")
const Almanac := preload("res://scripts/almanac.gd")

const TABS := ["promises", "people", "log", "household"]
const TAB_NAME := {"promises": "Promises", "people": "People Met", "log": "Heard Log", "household": "Household"}
# Your promise events, by what the Promises tab's tally counts them as. Wave E C-E1b (Aorangi Wave D 02 §2.2): an
# `unheld` (a line of yours that held nothing) is "talk": honesty about what your words did, written in the Heard Log
# beside the line, never a count in the ledger (no debt, no fault, no word kept or broken).
const WORD_KINDS := {"kept": "kept", "missed": "late", "breach": "broken", "mended": "mended", "unheld": "talk"}
const HEARD_A_DAY := 2   # the day-book's heard lines a day at most
const HEARD_MAX := 200
const TALK := ["said", "reply", "talk"]

var ctl = null              # ctl_inhabitant
var people := {}            # id -> {name, role, first_tick, last_tick, last_place, exchanges}
var heard_log := []         # [tick, line], oldest first, at most HEARD_MAX
var tab := "promises"
var _taken := {}            # event ids already taken in (the backlog and the ticks overlap)
var _heard_keys := []       # the last heard lines' keys: a word-for-word repeat isn't logged twice
var _paper: PanelContainer
var _tabs := {}
var _body: RichTextLabel
var _people_box: VBoxContainer
var _people_scroll: ScrollContainer
var _key := ""
var _last_prices := {}      # economy-1 step 3a: each good's price in the last view that carried prices


# ---------------------------------------------------------------- data

func take_view(v: Dictionary, me_id: int, names: Dictionary = {}) -> void:
	## Those beside your body while it is awake: at its place, or within reach of it in the open.
	if v.is_empty() or v.get("asleep", false):
		return
	var tick := int(v.get("tick", 0))
	for p in v.get("present", []) + Words.in_reach(v):
		if not (p is Dictionary) or p.get("id") == null:
			continue
		var id := int(p["id"])
		if id == me_id:
			continue
		_meet(id, str(p.get("name", names.get(id, ""))), str(p.get("role", "")), tick, v.get("place"))


func _meet(id: int, name: String, role: String, tick: int, place) -> void:
	if name == "":
		return  # someone the body has no name for isn't written down
	if not people.has(id):
		people[id] = {"name": name, "role": role, "first_tick": tick, "last_tick": tick, "last_place": place, "exchanges": 0}
	var p: Dictionary = people[id]
	p["name"] = name
	if role != "":
		p["role"] = role
	if tick >= int(p["last_tick"]):
		p["last_tick"] = tick
		if place != null or p["last_place"] == null:
			p["last_place"] = place


func take_events(evs: Array, me_id: int, names: Dictionary, roles: Dictionary = {}, tbl = null) -> void:
	## Your talk: each line you said to someone and each answer to you counts an exchange with them; every line
	## said aloud near you goes in the log, and so does each change to your goods (economy-1; `tbl` the welcome's
	## goods table, null for none).
	for e in evs:
		if e.get("id") != null:
			if _taken.has(int(e["id"])):
				continue
			_taken[int(e["id"])] = true
		var kind := str(e.get("kind", ""))
		var worked := WorkUI.produce_for_feed_line(e, names) if e.get("actor") != null and int(e["actor"]) == me_id else ""
		if worked != "":  # Engine 157 (C-EI): a field worked for someone, as work: the food is in your own pack
			_log(int(e.get("tick", 0)), "[i]%s[/i]" % worked.replace("[", "[lb]"))
			continue
		var goods := GoodsTable.describe_event(e, me_id, names, tbl)
		if goods != "":
			_log(int(e.get("tick", 0)), "[i]%s[/i]" % goods.replace("[", "[lb]"))
			continue
		if WORD_KINDS.get(kind, "") == "talk":  # C-E1b: your line that held nothing, in the feed's words (no exchange)
			var held_not := Words.unheld_line(e, me_id, names)
			if held_not != "":
				_log(int(e.get("tick", 0)), "[i]%s[/i]" % held_not.replace("[", "[lb]"))
			continue
		if not kind in TALK and kind != "voiced":
			continue
		var d: Dictionary = e.get("data", {})
		var actor := int(e["actor"]) if e.get("actor") != null else -1
		var with := int(d["with"]) if typeof(d.get("with")) in [TYPE_INT, TYPE_FLOAT] else -1
		var other := with if actor == me_id else (actor if with == me_id else -1)
		var tick := int(e.get("tick", 0))
		if other >= 0 and kind in TALK and names.has(other):
			_meet(other, str(names[other]), str(roles.get(other, "")), tick, null)
			if kind != "talk":
				people[other]["exchanges"] = int(people[other]["exchanges"]) + 1
		var words := str(d.get("text" if kind == "said" else "says", "")) if kind != "talk" else ""
		if words == "":
			continue
		var who := "You" if actor == me_id else str(names.get(actor, "Someone"))
		var to_id := with if kind != "voiced" else (int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1)
		var to := "" if to_id < 0 else (" to you" if to_id == me_id else " to %s" % str(names.get(to_id, "someone")))
		_log(tick, "[b]%s[/b]%s: “%s”" % [who.replace("[", "[lb]"), to.replace("[", "[lb]"), words.replace("[", "[lb]")])


func take_prices(v: Dictionary, tbl = null) -> void:
	## economy-1 step 3a: a good whose price moved since the last view goes in the log ("Tools now cost 2 coin
	## (was 1)."). Prices are the village's, said in every view of a world with a goods stall; the first view only
	## sets what they were.
	if not v.get("prices") is Dictionary:
		return
	var now: Dictionary = v["prices"]
	var t = tbl if tbl != null else GoodsTable.current
	for x in GoodsTable.price_shifts(_last_prices, now, t):
		var id := str(x["id"])
		var many: String = t.label(id, 2) if t != null else id.replace("_", " ")
		var one: String = t.label(id, 1) if t != null else many
		var name := many.left(1).to_upper() + many.substr(1)
		_log(int(v.get("tick", 0)), "[i]%s now cost%s %d coin (was %d).[/i]" % [name.replace("[", "[lb]"),
				"s" if many == one else "", int(x["now"]), int(x["was"])])
	_last_prices = now.duplicate()


func take_heard(m: Dictionary) -> void:
	## Words spoken near you (the server's `heard`): a line each, thinking aloud left out.
	var key := JSON.stringify(m.get("lines", []))
	if _heard_keys.has(key):
		return
	_heard_keys.append(key)
	if _heard_keys.size() > 40:
		_heard_keys.pop_front()
	for x in m.get("lines", []):
		if str(x.get("to", "")) == "self":
			continue
		var to := ""
		if x.get("to_name") != null and str(x.get("to_name", "")) != "":
			to = " to " + ("you" if bool(x.get("to_me", false)) else str(x["to_name"]))
		_log(int(m.get("tick", 0)), "[b]%s[/b]%s: “%s”" % [str(x.get("name", "Someone")).replace("[", "[lb]"),
				to.replace("[", "[lb]"), str(x.get("text", "")).replace("[", "[lb]")])


func _log(tick: int, line: String) -> void:
	heard_log.append([tick, line])
	if heard_log.size() > HEARD_MAX:
		heard_log = heard_log.slice(-HEARD_MAX)


func people_rows(me: Dictionary) -> Array:
	## The people met: those you spoke with first, then the rest, each the last seen first: [{id, name, role, place
	## (in words), exchanges, line}]. Names, never ids.
	var ids := people.keys()
	var key := func(id): return [0 if int(people[id]["exchanges"]) > 0 else 1, -int(people[id]["last_tick"]), str(people[id]["name"])]
	ids.sort_custom(func(a, b): return key.call(a) < key.call(b))
	var out := []
	for id in ids:
		var p: Dictionary = people[id]
		var place := Words.place(p["last_place"], me) if p["last_place"] != null else ""
		var n := int(p["exchanges"])
		var line := ("Last seen at %s" % place) if place != "" else "Met on the way"
		line += "  ·  " + ("no words yet" if n == 0 else ("1 exchange" if n == 1 else "%d exchanges" % n))
		var place_id := str(p["last_place"]) if p["last_place"] != null else ""
		out.append({"id": int(id), "name": str(p["name"]), "role": str(p["role"]), "place": place, "place_id": place_id, "exchanges": n, "line": line})
	return out


static func people_key(rows: Array) -> Array:
	## What the People tab shows of its rows (people_rows): when it is the same the page isn't rebuilt, so a
	## glimpse that only moves someone's last tick leaves it be.
	return rows.map(func(r): return [r["id"], r["name"], r["role"], r["place"], r.get("place_id", ""), r["exchanges"]])


func log_rows(per_day: int) -> Array:
	## The log as lines, oldest first, each with its clock time: "08:20  [b]Ari[/b]: “...”".
	return heard_log.map(func(x): return "[color=#%s]%s[/color]  %s" % [Look.PARCHMENT_MUTED.to_html(false),
			Words.clock(int(x[0]), per_day).split(", ")[1], x[1]])


static func word_tally(evs: Array, me_id: int) -> Dictionary:
	## Your word as a ledger (03 §2.3), from the engine's own promise events, each once: your `kept`, `missed` (late),
	## `breach` (broken) and `mended` (made good), where you are the actor; and owed to you, the `kept` and `breach`
	## where you were the one promised (`to`). {kept, late, broken, mended, owed_kept, owed_broken}. A "talk" kind
	## (`unheld`) is never counted. A `missed` counts as late only with no `why` (Wave D 02 §2.2's rule): the only one
	## the engine sends is a delivery whose time ran out with nobody found to hand it to (contracts._deliver_ended), due
	## again at the next slot, or when the two next meet. One with a `why` (you waited alone with the goods, were too
	## sick, or were holding the body) says why its time moved, and isn't counted. "Late" is no verdict of fault: the
	## engine calls the no-why miss no fault of the one who owes, as it does the others.
	var t := {"kept": 0, "late": 0, "broken": 0, "mended": 0, "owed_kept": 0, "owed_broken": 0}
	if me_id < 0:
		return t
	var seen := {}
	for e in evs:
		if not e is Dictionary or not t.has(WORD_KINDS.get(str(e.get("kind", "")), "")):
			continue  # the ledger's kinds only: a "talk" one (unheld) is no count of your word
		if typeof(e.get("id")) in [TYPE_INT, TYPE_FLOAT]:
			if seen.has(int(e["id"])):
				continue
			seen[int(e["id"])] = true
		var kind := str(e["kind"])
		var d = e.get("data")
		var actor := int(e["actor"]) if typeof(e.get("actor")) in [TYPE_INT, TYPE_FLOAT] else -1
		var to := int(d["to"]) if d is Dictionary and typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
		if actor == me_id:
			if kind == "missed" and d is Dictionary and d.get("why") != null and str(d["why"]) != "":
				continue  # E156-now (Wave D blueprint §2.2): its why (alone, sick, held) says why the time moved; not counted late
			t[WORD_KINDS[kind]] += 1
		elif to == me_id and kind in ["kept", "breach"]:
			t["owed_kept" if kind == "kept" else "owed_broken"] += 1
	return t


static func tally_lines(t: Dictionary) -> Array:
	## The Promises tab's header strips: "Your word: 4 kept · 1 late · 0 broken · 1 made good" once your word was kept,
	## late, broken or made good anywhere, and "Owed to you: 2 kept · 1 broken" once anyone's word to you came to either.
	## Counts of your own promise events only: no tier, no score, no bar (PD3).
	var out := []
	var k := int(t.get("kept", 0))
	var l := int(t.get("late", 0))
	var b := int(t.get("broken", 0))
	var m := int(t.get("mended", 0))
	if k + l + b + m > 0:
		out.append("Your word: %d kept · %d late · %d broken · %d made good" % [k, l, b, m])
	var ok := int(t.get("owed_kept", 0))
	var ob := int(t.get("owed_broken", 0))
	if ok + ob > 0:
		out.append("Owed to you: %d kept · %d broken" % [ok, ob])
	return out


static func sign_lines(signs: Array, names: Dictionary = {}, evs: Array = [], me_id: int = -1, pd: int = Chronicle.DAY) -> Array:
	## The households' signs (view.standing.signs, E156; PD3), a line a household, the newest first: its latest sign
	## (by tick, then event) worded via Chronicle.sign_line (explicit `line` if present, else Engine 156's real shape
	## {event, tick, kind, word, with, family}), after the house: "The Mika house: You kept your word to Deanba
	## (Day 5, 07:40)." Only a sign's own fields are read: never standing's tier, its cloud or its counts.
	var ev_by_id := {}
	for e in evs:
		if e is Dictionary and e.get("id") != null:
			ev_by_id[int(e["id"])] = e
	var latest := {}
	for s in signs:
		if not s is Dictionary:
			continue
		var line := Chronicle.sign_line(s, names, ev_by_id, me_id, pd, true)
		if line == "":
			continue
		var fam = s.get("family")
		var house := Chronicle.sign_house(s, names)
		var key := ("f%d" % int(fam)) if typeof(fam) in [TYPE_INT, TYPE_FLOAT] else "h" + house
		if key == "h":
			continue
		var at := [int(s["tick"]) if typeof(s.get("tick")) in [TYPE_INT, TYPE_FLOAT] else -1,
				int(s["event"]) if typeof(s.get("event")) in [TYPE_INT, TYPE_FLOAT] else -1]
		if not latest.has(key) or at > latest[key][0]:
			latest[key] = [at, house, line]
	var rows := latest.values()
	rows.sort_custom(func(a, b): return a[0] > b[0])
	var out := []
	for r in rows:
		var house := str(r[1])
		var line := str(r[2])
		out.append(("%s: %s" % [house.left(1).to_upper() + house.substr(1), line]) if house != "" else line)
	return out


static func gift_lines(evs: Array, me_id: int, per_day: int = Chronicle.DAY) -> Dictionary:
	## Engine 157 (C-EI): your gifts to the village by day, {day: [line]} in the order given, each `chest_gift` of yours
	## once (by id): "Gave 5 coin to the village chest" ({coin, chest}), "Gave 1 food to the granary" ({food, store}).
	## {} with none, as against Engine 156, which sends no gifts.
	var out := {}
	var seen := {}
	var pd := maxi(1, per_day)
	for e in evs:
		if not e is Dictionary or str(e.get("kind", "")) != "chest_gift" or e.get("actor") == null or int(e["actor"]) != me_id:
			continue
		if typeof(e.get("id")) in [TYPE_INT, TYPE_FLOAT]:
			if seen.has(int(e["id"])):
				continue
			seen[int(e["id"])] = true
		var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
		var line := ""
		if typeof(d.get("coin")) in [TYPE_INT, TYPE_FLOAT] and int(d["coin"]) > 0:
			line = "Gave %d coin to the village chest" % int(d["coin"])
		elif typeof(d.get("food")) in [TYPE_INT, TYPE_FLOAT] and int(d["food"]) > 0:
			line = "Gave %d food to the granary" % int(d["food"])
		if line == "" or not typeof(e.get("tick")) in [TYPE_INT, TYPE_FLOAT]:
			continue
		var day := Almanac.day_index(int(e["tick"]), pd)
		if not out.has(day):
			out[day] = []
		out[day].append(line)
	return out


static func household_lines(rows: Array, cards: Dictionary, reading: String = "", chapters: Array = [], tbl = null,
		gifts: Dictionary = {}) -> Array:
	## The Household tab's day-book (03 §2.4), BBCode lines, an entry a village day, newest first: "Day 3" in bold,
	## that day's dawn card as it was said (dawn_card.cards), the day's facts (chronicle.day_line), your gifts to the
	## village that day (gift_lines, Engine 157), what was said of you (HEARD_A_DAY at most) and its chapters' beats.
	## `rows` and `chapters` are chronicle.build's; `reading`, the chest's last reading away from the plaza
	## (notice_board.reading_line), leads the page. Facts only: no forecast, no need. [] with nothing to write.
	var muted := Look.PARCHMENT_MUTED.to_html(false)
	var esc := func(x) -> String: return str(x).replace("[", "[lb]")
	var out := []
	if reading != "":
		out.append("[color=#%s]%s[/color]" % [muted, esc.call(reading)])
	var days := rows.duplicate()
	days.reverse()
	for r in days:
		var d := int(r["day"])
		var entry := []
		var card = cards.get(d)
		if card is Array:
			for l in card:
				entry.append("[i][color=#%s]%s[/color][/i]" % [muted, esc.call(l.get("text", "") if l is Dictionary else l)])
		var facts := Chronicle.day_line(r, tbl)
		if facts != "":
			entry.append(esc.call(facts.left(1).to_upper() + facts.substr(1)))
		var gave = gifts.get(d)
		if gave is Array:
			for g in gave:
				entry.append(esc.call(g))
		var heard: Array = r.get("heard", [])
		for h in heard.slice(maxi(0, heard.size() - HEARD_A_DAY)):
			entry.append("Heard: %s" % esc.call(h["line"]))
		for c in chapters:
			if int(c["day"]) != d:
				continue
			for b in c["beats"]:
				entry.append("[color=#%s]%s[/color]  %s" % [muted, str(c["label"]), esc.call(b["line"])])
		if entry.is_empty():
			continue
		if not out.is_empty():
			out.append("")
		out.append("[b]Day %d[/b]" % (d + 1))
		out.append_array(entry)
	return out


# ---------------------------------------------------------------- the page

func build() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	visible = false
	var dim := ColorRect.new()
	dim.color = Color(0.03, 0.03, 0.06, 0.45)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(dim)
	_paper = PanelContainer.new()
	_paper.add_theme_stylebox_override("panel", Look.parchment_panel())
	_paper.set_anchors_preset(Control.PRESET_CENTER)
	_paper.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_paper)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 10)
	_paper.add_child(col)
	var head := HBoxContainer.new()
	col.add_child(head)
	var title := Label.new()
	title.text = "Journal"
	title.add_theme_color_override("font_color", Look.PARCHMENT_INK)
	title.add_theme_font_override("font", Look.bold())
	title.add_theme_font_size_override("font_size", Look.FS + 5)
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(title)
	for t in TABS:
		var b := Look.chip(TAB_NAME[t])
		b.toggle_mode = true
		b.pressed.connect(func(): show_tab(t))
		head.add_child(b)
		_tabs[t] = b
	var close := Look.chip("×")
	close.tooltip_text = "Close (J or Esc)"
	close.pressed.connect(close_page)
	head.add_child(close)
	_body = RichTextLabel.new()
	_body.bbcode_enabled = true
	_body.scroll_active = true
	_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_body.add_theme_color_override("default_color", Look.PARCHMENT_INK)
	_body.add_theme_font_size_override("normal_font_size", Look.FS)
	_body.add_theme_font_size_override("bold_font_size", Look.FS)
	_body.add_theme_font_override("bold_font", Look.bold())
	_body.add_theme_constant_override("line_separation", 5)
	_body.focus_mode = Control.FOCUS_NONE
	col.add_child(_body)
	_people_scroll = ScrollContainer.new()
	_people_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_people_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_people_scroll.focus_mode = Control.FOCUS_NONE
	col.add_child(_people_scroll)
	_people_box = VBoxContainer.new()
	_people_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_people_box.add_theme_constant_override("separation", 6)
	_people_scroll.add_child(_people_box)


func open_page(which := "") -> void:
	if which in TABS:
		tab = which
	var was := visible
	visible = true
	if ctl != null and ctl.get("journal_unread") != null:
		ctl.journal_unread = false
	_key = ""
	_refresh()
	print("journal: open %s" % tab)
	if not was and ctl != null and ctl.get("sfx") != null:
		ctl.sfx.play("page")


func close_page() -> void:
	if visible:
		visible = false
		if ctl != null and ctl.get("sfx") != null:
			ctl.sfx.play("page")


func toggle(which := "") -> void:
	if visible and (which == "" or which == tab):
		close_page()
	else:
		open_page(which)


func show_tab(which: String) -> void:
	if which != tab or not visible:
		open_page(which)
	else:
		_refresh()


func _gui_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		close_page()  # a click off the page puts it away
		accept_event()


func _process(_delta: float) -> void:
	if visible:
		_refresh()


func _refresh() -> void:
	if ctl == null or ctl.client == null:
		return
	var view := get_viewport_rect().size
	var w := minf(view.x - 48.0, 760.0)
	var h := minf(view.y - 90.0, 560.0)
	_paper.offset_left = -w / 2.0
	_paper.offset_right = w / 2.0
	_paper.offset_top = -h / 2.0 - 14.0
	_paper.offset_bottom = h / 2.0 - 14.0
	var now := int(ctl.client.view.get("tick", 0))
	var key := ""
	var wn = ctl.get("_welcome_n")
	var wel: int = int(wn) if wn != null else 0
	var sg = ctl.get("signs_seen")
	var signs: Array = sg if sg is Array else []
	match tab:
		"promises":
			key = JSON.stringify([tab, wel, now, ctl.promises.size(), ctl.promises_at, ctl.client.seen_events.size(), signs.size(), ctl.names.size()])
		"household":
			var dw = ctl.get("dawn")
			key = JSON.stringify([tab, wel, now, ctl.client.seen_events.size(), dw.cards.size() if dw != null else 0, ctl.get("chest_read")])
		"log":
			key = JSON.stringify([tab, heard_log.size(), heard_log.back() if not heard_log.is_empty() else ""])
		_:
			key = JSON.stringify([tab, people_key(people_rows(ctl.client.me))])
	if key == _key:
		return
	_key = key
	for t in _tabs:
		_tabs[t].set_pressed_no_signal(t == tab)
	_body.visible = tab != "people"
	_people_scroll.visible = tab == "people"
	var me_id := int(ctl.client.me.get("id", -1))
	match tab:
		"promises":
			var head := tally_lines(word_tally(ctl.client.seen_events, me_id))
			var told := sign_lines(signs, ctl.names, ctl.client.seen_events, me_id, ctl.client.ticks_per_day())
			var top := ""
			if not head.is_empty() or not told.is_empty():
				top = "\n".join(head.map(func(l): return "[b]%s[/b]" % l) + told.map(func(l): return "[color=#%s]%s[/color]" % [
						Look.PARCHMENT_MUTED.to_html(false), str(l).replace("[", "[lb]")])) + "\n\n"
			var lines := Promises.lines(ctl.promises, me_id, ctl.names, now)
			_body.text = top + ("\n".join(lines.map(func(l): return Look.ink(str(l)))) if not lines.is_empty() else \
					"[color=#%s]No promises stand between you and anyone. A deal on credit, a promise to meet: they are written here.[/color]" % Look.PARCHMENT_MUTED.to_html(false))
		"household":
			var ch: Dictionary = ctl.chronicle_now() if ctl.has_method("chronicle_now") else {}
			var dw = ctl.get("dawn")
			var reading := ""
			var cr = ctl.get("chest_read")
			if cr is Dictionary and not cr.is_empty() and NoticeBoard.civic_of(ctl.client.view).is_empty():
				reading = NoticeBoard.reading_line(int(cr["chest"]), int(cr["tick"]), ctl.client.ticks_per_day(),
						cr["granary"] if cr.get("granary") is Dictionary else {})  # Engine 157: the granary the reading had
			var lines := household_lines(ch.get("day_rows", []), dw.cards if dw != null else {}, reading, ch.get("chapters", []),
					ctl.get("goods_tbl"), gift_lines(ctl.client.seen_events, me_id, ctl.client.ticks_per_day()))
			_body.text = "\n".join(lines) if not lines.is_empty() else \
					"[color=#%s]Your days are written here, one a day: what you made and sold, your purse, the promises kept and broken.[/color]" % Look.PARCHMENT_MUTED.to_html(false)
		"log":
			var rows := log_rows(ctl.client.ticks_per_day())
			_body.text = "\n".join(rows) if not rows.is_empty() else \
					"[color=#%s]Nothing heard yet. What is said near you is written here.[/color]" % Look.PARCHMENT_MUTED.to_html(false)
			_body.scroll_to_line(maxi(0, _body.get_line_count() - 1))
		"people":
			for c in _people_box.get_children():
				_people_box.remove_child(c)
				c.queue_free()
			var rows := people_rows(ctl.client.me)
			if rows.is_empty():
				var l := Label.new()
				l.text = "Nobody met yet. Those you meet awake are written here."
				l.add_theme_color_override("font_color", Look.PARCHMENT_MUTED)
				_people_box.add_child(l)
			for r in rows:
				_people_box.add_child(_person_row(r))


func _person_row(r: Dictionary) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	var face := Control.new()
	face.custom_minimum_size = Vector2(44, 44)
	face.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	var role := str(r["role"])
	var id := int(r["id"])
	face.draw.connect(func():
		face.draw_style_box(Look.box(Color(Look.PARCHMENT.darkened(0.08)), Color(Look.PARCHMENT_EDGE, 0.7), 6, 2, 0), Rect2(Vector2.ZERO, face.size))
		Art.portrait(face, Rect2(Vector2(2, 2), face.size - Vector2(4, 4)), role, id))
	row.add_child(face)
	var text := RichTextLabel.new()
	text.bbcode_enabled = true
	text.fit_content = true
	text.scroll_active = false
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.focus_mode = Control.FOCUS_NONE
	text.add_theme_color_override("default_color", Look.PARCHMENT_INK)
	text.add_theme_font_override("bold_font", Look.bold())
	text.add_theme_font_size_override("normal_font_size", Look.FS_SMALL + 1)
	text.add_theme_font_size_override("bold_font_size", Look.FS)
	text.text = "[b]%s[/b]%s\n[color=#%s]%s[/color]" % [str(r["name"]).replace("[", "[lb]"),
			"  ·  " + role if role != "" else "", Look.PARCHMENT_MUTED.to_html(false), str(r["line"])]
	row.add_child(text)
	var pid := str(r.get("place_id", ""))
	if pid != "" and ctl != null and ctl.has_method("pin_place"):
		var map_b := Look.chip("Map")
		map_b.tooltip_text = "Show %s on the village map" % str(r["place"])
		map_b.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		map_b.pressed.connect(ctl.pin_place.bind(pid, str(r["name"])))
		row.add_child(map_b)
	return row
