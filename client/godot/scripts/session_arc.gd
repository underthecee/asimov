# Lane 4 slice C: a session's beginning and end. On arriving in the clean view the game's name and the village's
# premise rise at the top of the screen for a few seconds (only where the arrival card may show: never in a launch
# that saves a frame, opens a deal or the panels). Esc opens a menu on paper: the sound, the keys, the map, the
# journal, another body, stepping out. Stepping out (or the connection ending) shows "Your time as <Name>": whom
# you met and spoke with, the promises made, kept and broken, the goods that changed hands, and the people you
# spoke of, all counted from the events this body was sent since the session began. Aorangi Wave B (01 §7.4, 03
# §2.5): under the counts, the session's chronicle (chronicle.gd, built by ctl_inhabitant.chronicle_now): what turned,
# your days with their chapters' beats, and what stands open, each line citing its event; the menu's "Your days" opens
# the Journal's day-book.
extends Control

signal menu_closed  # the menu went (Esc, a pick, M or J over it): ctl_inhabitant brings up a vignette it held back

const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const TalkBox := preload("res://scripts/talk_box.gd")
const Card := preload("res://scripts/onboard_card.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Chronicle := preload("res://scripts/chronicle.gd")

const GAME_TITLE := "AORANGI"  # scripts/web_play.py's GAME_TITLE: a working title until the real one is chosen
const PREMISE := "Aorangi. Everyone here keeps their own day, their own word and their own memory."
const BEAT_S := 3.0
const RECAP_ROOM := 14  # the chronicle's most lines in the recap, under its headings (the Journal's day-book has it all)
const RECAP_DAYS := 3   # ... of which the latest days at most
const RECAP_OPEN := 4   # ... and what stands open, at most

var ctl = null               # ctl_inhabitant
var beat_on := false         # the arrival beat may show in this launch
var start_tick := -1         # the view tick the session began at: the recap counts from here
var stats := {}
var _beat_at := -99.0
var _beat_name := ""
var _menu: PanelContainer
var _recap: PanelContainer
var _recap_text: RichTextLabel
var _recap_buttons: HBoxContainer
var _mute: CheckButton
var _volume: HSlider
var _amb: CheckButton
var _amb_vol: HSlider
var _shown_recap := false
var _taken := {}
var _met := {}
var _spoke := {}
var _spoke_of := {}


static func beat_enabled(args: Dictionary, game: bool) -> bool:
	## The arrival beat: in the clean view, off for every launch the arrival card is off for (onboard_card.OFF)
	## and for --brief 0.
	if not game:
		return false
	for k in Card.OFF:
		if args.has(k):
			return false
	return str(args.get("brief", "1")) != "0"


static func named(text: String, names: Dictionary, me: int, to := -1) -> Array:
	## The known villagers a line names: spoken to (talk_box.addressed), or named whole anywhere in it. A name
	## that speaks to `to`, whom the line was said to, is theirs (of two Aris, the one listening was meant).
	var out := TalkBox.addressed(text, names, me)
	if out.has(to):
		out = [to]
	var low := " %s " % text.to_lower()
	for id in names:
		var full := str(names[id]).to_lower()
		if int(id) != me and full.contains(" ") and not out.has(int(id)):
			var at := low.find(full)
			if at > 0 and not low[at - 1].is_valid_identifier() and not low[at + full.length()].is_valid_identifier():
				out.append(int(id))
	return out


static func empty_stats() -> Dictionary:
	return {"people_met": 0, "spoke_with": 0, "promises_made": 0, "promises_kept": 0, "promises_broken": 0,
			"goods_exchanged": 0, "spoke_of": []}


func reset(tick: int) -> void:
	start_tick = tick
	stats = empty_stats()
	_shown_recap = false
	_taken = {}
	_met = {}
	_spoke = {}
	_spoke_of = {}
	if _menu != null:
		_menu.visible = false
	if _recap != null:
		_recap.visible = false
	if _recap_text != null:
		_recap_text.text = ""


func take_view(v: Dictionary, me_id: int) -> void:
	## Those beside your body while it is awake count as met.
	if v.is_empty() or v.get("asleep", false):
		return
	if start_tick < 0:
		reset(int(v.get("tick", 0)))
	if int(v.get("tick", 0)) < start_tick:
		return
	for p in v.get("present", []) + Words.in_reach(v):
		if not (p is Dictionary) or p.get("id") == null:
			continue
		if int(p["id"]) != me_id and not p.get("asleep", false):
			_met[int(p["id"])] = true
	stats["people_met"] = _met.size()


func take_events(events: Array, me_id: int, start: int, names: Dictionary, words_fn := Callable()) -> Dictionary:
	## Count what happened to this body at or after tick `start`: those spoken with (a line said to them or an
	## answer from them), the promises made, kept or made good, and broken, the lines that moved goods, and the
	## known villagers your own lines named, beyond whom they were said to. Each event counts once. economy-1: what
	## you made and what you bought (a receipt that carries goods) count as goods that changed hands too.
	## `words_fn(text) -> ids` names the villagers in a line (default: named()).
	if start_tick < 0 or start != start_tick:
		reset(start)
	var me := {"id": me_id, "name": str(names.get(me_id, ""))}
	for e in events:
		if int(e.get("tick", 0)) < start:
			continue
		if e.get("id") != null:
			if _taken.has(int(e["id"])):
				continue
			_taken[int(e["id"])] = true
		var kind := str(e.get("kind", ""))
		var d: Dictionary = e.get("data", {})
		var actor := int(e["actor"]) if e.get("actor") != null else -1
		var with := int(d["with"]) if typeof(d.get("with")) in [TYPE_INT, TYPE_FLOAT] else -1
		var to := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
		match kind:
			"said", "reply":
				var other := with if actor == me_id else (actor if with == me_id else -1)
				if other >= 0 and other != me_id:
					_spoke[other] = true
					_met[other] = true
				if kind == "said" and actor == me_id:
					var text := str(d.get("text", ""))
					var ids: Array = words_fn.call(text) if words_fn.is_valid() else named(text, names, me_id, with)
					for id in ids:
						if int(id) != with and int(id) != me_id and names.has(int(id)):
							_spoke_of[int(id)] = true
			"contract":
				var parties = d.get("parties", [])
				if parties is Array and parties.any(func(p): return int(p) == me_id):
					stats["promises_made"] += 1
			"kept", "mended":
				if actor == me_id or to == me_id:
					stats["promises_kept"] += 1
			"breach":
				if actor == me_id or to == me_id:
					stats["promises_broken"] += 1
		var moved := Words.goods_line(e, me, names) != ""
		if not moved and actor == me_id and not GoodsTable.goods_of(e).is_empty():
			moved = kind == "made" or (kind == "receipt" and bool(d.get("ok", false)))
		if moved:
			stats["goods_exchanged"] += 1
	stats["people_met"] = _met.size()
	stats["spoke_with"] = _spoke.size()
	var of := _spoke_of.keys()
	of.sort()
	stats["spoke_of"] = of
	return stats


static func recap_lines(s: Dictionary, names: Dictionary) -> Array:
	## The recap in plain lines.
	var n := func(x: int, one: String, many: String) -> String: return one if x == 1 else many % x
	var out := [
		"People met: %d" % int(s.get("people_met", 0)),
		"Spoke with: %d" % int(s.get("spoke_with", 0)),
		"Promises made: %d  ·  kept: %d  ·  broken: %d" % [int(s.get("promises_made", 0)), int(s.get("promises_kept", 0)),
				int(s.get("promises_broken", 0))],
		"Goods that changed hands: %s" % n.call(int(s.get("goods_exchanged", 0)), "once", "%d times"),
	]
	var of: Array = s.get("spoke_of", [])
	out.append("People you spoke of: %s" % (", ".join(of.map(func(id): return str(names.get(int(id), "someone")))) if not of.is_empty() else "nobody"))
	return out


static func chronicle_lines(ch: Dictionary, tbl = null, room := RECAP_ROOM) -> Array:
	## The recap's chronicle (`ch` from chronicle.build) in BBCode lines: "What turned", the turning points with their
	## day and hour; "Your days", a line a day (chronicle.day_line), the latest RECAP_DAYS, each followed by its
	## chapters' beats that aren't turning points already, one a chapter; "Still open", the open threads. Every line
	## is the chronicle's own and cites its event. At most `room` lines under the headings: the oldest day's beats go
	## first, then the oldest days. [] for an empty chronicle.
	var esc := func(x) -> String: return str(x).replace("[", "[lb]")
	var turning := []
	var cited := {}
	for x in ch.get("turning_points", []):
		cited[int(x["event"])] = true
		turning.append("%s · %s" % [str(x["when"]), esc.call(x["line"])])
	var open := []
	for t in (ch.get("open_threads", []) as Array).slice(0, RECAP_OPEN):
		open.append(esc.call(t["line"]))
	var rows: Array = ch.get("day_rows", [])
	var days := []
	for r in rows.slice(maxi(0, rows.size() - RECAP_DAYS)):
		var d := int(r["day"])
		var facts := Chronicle.day_line(r, tbl)
		var beats := []
		for c in ch.get("chapters", []):
			if int(c["day"]) != d:
				continue
			for b in c["beats"]:
				if not cited.has(int(b["event"])):
					beats.append("   %s: %s" % [str(c["label"]), esc.call(b["line"])])
					break
		if facts != "" or not beats.is_empty():
			days.append({"head": "Day %d%s" % [d + 1, (" · " + esc.call(facts)) if facts != "" else ""], "facts": facts != "",
					"beats": beats})
	var budget := maxi(0, room - turning.size() - open.size())
	var count := func(xs: Array) -> int: return xs.reduce(func(n, x): return n + 1 + (x["beats"] as Array).size(), 0)
	for x in days:
		while count.call(days) > budget and not (x["beats"] as Array).is_empty():
			(x["beats"] as Array).pop_back()
	days = days.filter(func(x): return x["facts"] or not (x["beats"] as Array).is_empty())  # no bare "Day 3"
	while count.call(days) > budget and not days.is_empty():
		days.pop_front()
	var out := []
	if not turning.is_empty():
		out.append("[b]What turned[/b]")
		out.append_array(turning)
	if not days.is_empty():
		out.append("[b]Your days[/b]")
		for x in days:
			out.append(x["head"])
			out.append_array(x["beats"])
	if not open.is_empty():
		out.append("[b]Still open[/b]")
		out.append_array(open)
	return out


# ---------------------------------------------------------------- the screens

func build() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_menu = _paper()
	var mcol: VBoxContainer = _menu.get_child(0)
	mcol.add_child(_title("Menu"))
	var sound := _audio_row(mcol, "Sound", -40.0, 6.0)
	_mute = sound[0]
	_mute.toggled.connect(_set_sound)
	_volume = sound[1]
	_volume.value_changed.connect(_set_volume)
	var amb := _audio_row(mcol, "Ambience", -40.0, 0.0)  # the day's breeze and birds, the night's crickets
	_amb = amb[0]
	_amb.toggled.connect(_set_ambience)
	_amb_vol = amb[1]
	_amb_vol.value_changed.connect(_set_ambience_db)
	var keys := _text()
	keys.text = "[b]WASD[/b] walk  ·  [b]Enter[/b] talk  ·  [b]E[/b] give, deal, use  ·  [b]Y[/b] / [b]N[/b] answer an ask\n" \
			+ "[b]Click[/b] someone to walk up and talk  ·  [b]M[/b] map  ·  [b]J[/b] journal  ·  [b]O[/b] objectives  ·  [b]Esc[/b] back"
	mcol.add_child(keys)
	var row := HFlowContainer.new()
	row.add_theme_constant_override("h_separation", 8)
	row.add_theme_constant_override("v_separation", 8)
	mcol.add_child(row)
	for pair in [["Map (M)", "map"], ["Journal (J)", "journal"], ["Your days", "days"], ["Switch body", "switch"], ["Step out", "out"],
			["Resume", "resume"]]:
		var b := Look.verb_button(pair[0], pair[1] == "resume", HORIZONTAL_ALIGNMENT_LEFT)
		b.pressed.connect(_menu_pick.bind(pair[1]))
		row.add_child(b)
	_recap = _paper()
	var rcol: VBoxContainer = _recap.get_child(0)
	rcol.add_child(_title(""))
	_recap_text = _text()
	rcol.add_child(_recap_text)
	_recap_buttons = HBoxContainer.new()
	_recap_buttons.add_theme_constant_override("separation", 8)
	rcol.add_child(_recap_buttons)


func _audio_row(parent: VBoxContainer, text: String, lo: float, hi: float) -> Array:
	## A menu row of a check and a slider in dB, neither taking the keys: [CheckButton, HSlider].
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	parent.add_child(row)
	var check := CheckButton.new()
	check.text = text
	check.focus_mode = Control.FOCUS_NONE
	check.add_theme_color_override("font_color", Look.DOCK_TEXT)
	check.add_theme_color_override("font_hover_color", Look.DOCK_TEXT)
	check.add_theme_color_override("font_pressed_color", Look.DOCK_BRACKET)
	row.add_child(check)
	var slider := HSlider.new()
	slider.min_value = lo
	slider.max_value = hi
	slider.step = 1.0
	slider.custom_minimum_size = Vector2(180, 0)
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	slider.focus_mode = Control.FOCUS_NONE
	row.add_child(slider)
	return [check, slider]


func _set_ambience(on: bool) -> void:
	if ctl != null and ctl.get("sfx") != null:
		ctl.sfx.set_ambience_on(on)


func _set_ambience_db(db: float) -> void:
	if ctl != null and ctl.get("sfx") != null:
		ctl.sfx.set_ambience_db(db)


func _set_sound(on: bool) -> void:
	if ctl != null and ctl.get("sfx") != null:
		ctl.sfx.set_muted(not on)


func _set_volume(db: float) -> void:
	if ctl != null and ctl.get("sfx") != null:
		ctl.sfx.set_volume_db(db)


func _paper() -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", Look.dock_box(30.0, 26.0))
	p.set_anchors_preset(Control.PRESET_CENTER)
	p.mouse_filter = Control.MOUSE_FILTER_STOP
	p.visible = false
	p.draw.connect(func(): Look.brackets(p, Rect2(Vector2.ZERO, p.size), Look.DOCK_BRACKET, 8.0, 14.0, 2.0))
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 14)
	col.custom_minimum_size = Vector2(460, 0)
	p.add_child(col)
	add_child(p)
	return p


func _title(text: String) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_color_override("font_color", Look.DOCK_TEXT)
	l.add_theme_font_override("font", Look.bold())
	l.add_theme_font_size_override("font_size", Look.FS + 6)
	return l


func _text() -> RichTextLabel:
	var r := RichTextLabel.new()
	r.bbcode_enabled = true
	r.fit_content = true
	r.scroll_active = false
	r.focus_mode = Control.FOCUS_NONE
	r.add_theme_color_override("default_color", Look.DOCK_MUTED)
	r.add_theme_font_override("bold_font", Look.bold())
	r.add_theme_font_size_override("normal_font_size", Look.FS_SMALL + 1)
	r.add_theme_font_size_override("bold_font_size", Look.FS_SMALL + 1)
	r.add_theme_constant_override("line_separation", 6)
	return r


func _centre(p: PanelContainer) -> void:
	var s := p.get_combined_minimum_size()
	p.offset_left = -s.x / 2.0
	p.offset_right = s.x / 2.0
	p.offset_top = -s.y / 2.0 - 20.0
	p.offset_bottom = s.y / 2.0 - 20.0


func arrive(name: String) -> void:
	## The arrival beat, once a session: the title and the premise, fading in and out at the top.
	if beat_on and _beat_name == "":
		_beat_name = name
		_beat_at = Time.get_ticks_msec() / 1000.0


func beat_alpha(now: float) -> float:
	var el := now - _beat_at
	if el < 0.0 or el > BEAT_S:
		return 0.0
	return clampf(el / 0.5, 0.0, 1.0) * clampf((BEAT_S - el) / 0.8, 0.0, 1.0)


func _process(_delta: float) -> void:
	var a := beat_alpha(Time.get_ticks_msec() / 1000.0)
	if a > 0.0 or _beat_at > 0.0:
		queue_redraw()
		if a <= 0.0 and Time.get_ticks_msec() / 1000.0 - _beat_at > BEAT_S:
			_beat_at = -99.0
	for p in [_menu, _recap]:
		if p != null and p.visible:
			_centre(p)


static func beat_span(view_w: float, card_open: bool) -> Vector2:
	## The arrival beat's band across the screen, [left, width]: the whole width, or, while the arrival card is up
	## (map_view._draw_game_brief: min(440, 42%) wide, 16 from the right), what is left of it, so neither covers
	## the other (160 wide at least, where the screen leaves that much beside the card; never under it).
	if not card_open:
		return Vector2(0.0, view_w)
	var card := minf(440.0, view_w * 0.42) + 16.0
	return Vector2(0.0, maxf(0.0, minf(maxf(160.0, view_w - card - 16.0), view_w - card)))


func _draw() -> void:
	var a := beat_alpha(Time.get_ticks_msec() / 1000.0)
	if a <= 0.0:
		return
	# Frameless arrival beat matching the Frame B landing screen: bare shadowed title, pale-gold hairline, the
	# premise, and on a line of its own whom you have stepped into.
	var view := get_viewport_rect().size
	var span := beat_span(view.x, ctl != null and bool(ctl.get("brief_open")))
	var mid := span.x + span.y / 2.0
	var room := span.y - 40.0
	var big := Look.FS + 25
	while big > Look.FS and Look.width(GAME_TITLE, big, Look.bold()) > room:  # a narrow band: a smaller title, never
		big -= 2                                                                # one running under the card
	var tw := Look.width(GAME_TITLE, big, Look.bold())
	var top := 82.0 - 8.0 * (1.0 - a)
	var sh := Color(0.03, 0.06, 0.09, 0.72 * a)
	var tx := mid - tw / 2.0
	var ty := top + big
	draw_string(Look.bold(), Vector2(tx, ty + 2.0), GAME_TITLE, HORIZONTAL_ALIGNMENT_LEFT, -1, big, sh)
	draw_string(Look.bold(), Vector2(tx, ty), GAME_TITLE, HORIZONTAL_ALIGNMENT_LEFT, -1, big, Color(Look.DOCK_TEXT, a))
	var rule_y := ty + 14.0
	draw_line(Vector2(mid - 36.0, rule_y), Vector2(mid + 36.0, rule_y), Color(Look.DOCK_BRACKET, 0.85 * a), 1.5)
	var y := rule_y + Look.FS + 12.0
	var rows := []  # [text, font, size]
	var fs := Look.FS if Look.width(PREMISE, Look.FS) <= room else Look.FS_SMALL
	for row in wrap_words(PREMISE, room, func(t): return Look.width(t, fs)):
		rows.append([row, ThemeDB.fallback_font, fs])
	if _beat_name != "":
		var you := "You are %s." % _beat_name
		for row in wrap_words(you, room, func(t): return Look.width(t, Look.FS, Look.bold())):
			rows.append([row, Look.bold(), Look.FS])
	for r in rows:
		var sx := mid - Look.width(r[0], r[2], r[1]) / 2.0
		draw_string(r[1], Vector2(sx, y + 1.5), r[0], HORIZONTAL_ALIGNMENT_LEFT, -1, r[2], sh)
		draw_string(r[1], Vector2(sx, y), r[0], HORIZONTAL_ALIGNMENT_LEFT, -1, r[2], Color(Look.DOCK_TEXT, 0.94 * a))
		y += r[2] + 10.0


static func wrap_words(text: String, room: float, width_of: Callable) -> Array:
	## `text` in rows no wider than `room` by `width_of`, broken between words; a word wider than the room on its
	## own (a long name with no space in it) is broken between letters, so no row runs past the band.
	var rows := []
	var row := ""
	var words := []
	for w in text.split(" ", false):
		if float(width_of.call(w)) <= room:
			words.append(w)
			continue
		var piece := ""
		for ch in w:
			if piece != "" and float(width_of.call(piece + ch)) > room:
				words.append(piece)
				piece = ""
			piece += ch
		if piece != "":
			words.append(piece)
	for w in words:
		var next: String = w if row == "" else row + " " + w
		if row != "" and float(width_of.call(next)) > room:
			rows.append(row)
			row = w
		else:
			row = next
	if row != "":
		rows.append(row)
	return rows


func menu_open() -> bool:
	return _menu != null and _menu.visible


func recap_open() -> bool:
	return _recap != null and _recap.visible


func toggle_menu() -> void:
	if menu_open():
		close_menu()
		return
	if ctl != null and ctl.get("sfx") != null:
		_mute.set_pressed_no_signal(not ctl.sfx.is_muted())
		_volume.set_value_no_signal(ctl.sfx.get_volume_db())
		_amb.set_pressed_no_signal(ctl.sfx.is_ambience_on())
		_amb_vol.set_value_no_signal(ctl.sfx.get_ambience_db())
		ctl.sfx.play("page")
	_menu.visible = true
	_centre(_menu)
	print("menu: open")


func close_menu() -> void:
	var was := _menu.visible
	_menu.visible = false
	if was:
		menu_closed.emit()


func _menu_pick(what: String) -> void:
	close_menu()
	match what:
		"map":
			ctl.vmap.open()
		"journal":
			ctl.journal.open_page("promises")
		"days":
			ctl.journal.open_page("household")  # Aorangi Wave B (03 §2.5): one parchment entry a day
		"switch":
			_leave()
		"out":
			show_recap(false)


func _leave() -> void:
	## Another body: in a browser, the start page (the village's list of whom to play); on the desktop, how.
	if OS.has_feature("web") and Engine.has_singleton("JavaScriptBridge"):
		Engine.get_singleton("JavaScriptBridge").call("eval", "location.href='/'", true)
	elif ctl != null:
		ctl._chat_note("To play someone else, start the client again with another --inhabit.")


func show_recap(down: bool) -> void:
	## "Your time as <Name>". `down`: the connection ended (shown once).
	if ctl == null or ctl.client == null or (down and _shown_recap):
		return
	_shown_recap = true
	close_menu()
	var me: Dictionary = ctl.client.me
	var me_id := int(me.get("id", -1))
	if start_tick >= 0:
		take_events(ctl.client.seen_events, me_id, start_tick, ctl.names)
	var head: Label = _recap.get_child(0).get_child(0)
	head.text = "Your time as %s" % str(me.get("name", "a villager"))
	var lines := recap_lines(stats if not stats.is_empty() else empty_stats(), ctl.names)
	var ch: Dictionary = ctl.chronicle_now() if ctl.has_method("chronicle_now") else {}
	var told := chronicle_lines(ch, ctl.get("goods_tbl"))
	_recap_text.text = ("[color=#%s]The connection to the village ended.[/color]\n" % Look.BAD.to_html(false) if down else "") \
			+ "\n".join(lines) + ("\n\n" + "\n".join(told) if not told.is_empty() else "")
	for c in _recap_buttons.get_children():
		_recap_buttons.remove_child(c)
		c.queue_free()
	var web := OS.has_feature("web")
	for pair in ([["Return to Aorangi", "leave"], ["Switch body", "leave"]] if web else [["Close", "quit"], ["Rejoin", "rejoin" if down else "back"]]):
		var b := Look.verb_button(pair[0], pair[1] in ["leave", "rejoin", "back"], HORIZONTAL_ALIGNMENT_LEFT)
		b.pressed.connect(_recap_pick.bind(pair[1]))
		_recap_buttons.add_child(b)
	_recap.visible = true
	_centre(_recap)
	print("recap: shown")


func hide_recap() -> void:
	_recap.visible = false


func _recap_pick(what: String) -> void:
	match what:
		"leave":
			_leave()
		"quit":
			get_tree().quit()
		"rejoin":
			get_tree().reload_current_scene()
		"back":
			hide_recap()
