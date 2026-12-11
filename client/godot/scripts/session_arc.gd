# Lane 4 slice C: a session's beginning and end. On arriving in the clean view the game's name and the village's
# premise rise at the top of the screen for a few seconds (only where the arrival card may show: never in a launch
# that saves a frame, opens a deal or the panels). Esc opens a menu on paper: the sound, the keys, the map, the
# journal, another body, stepping out. Stepping out (or the connection ending) shows "Your time as <Name>": whom
# you met and spoke with, the promises made, kept and broken, the goods that changed hands, and the people you
# spoke of, all counted from the events this body was sent since the session began.
extends Control

const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const TalkBox := preload("res://scripts/talk_box.gd")
const Card := preload("res://scripts/onboard_card.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

const GAME_TITLE := "AORANGI"  # scripts/web_play.py's GAME_TITLE: a working title until the real one is chosen
const PREMISE := "Aorangi. Everyone here keeps their own day, their own word and their own memory."
const BEAT_S := 3.0

var ctl = null               # ctl_inhabitant
var beat_on := false         # the arrival beat may show in this launch
var intro_on := false        # the opening exposition card may show in this launch
var start_tick := -1         # the view tick the session began at: the recap counts from here
var stats := {}
var _beat_at := -99.0
var _beat_name := ""
var _menu: PanelContainer
var _recap: PanelContainer
var _intro: PanelContainer
var _intro_title: Label
var _intro_sub: Label
var _intro_premise: RichTextLabel
var _intro_body: RichTextLabel
var _intro_hook: RichTextLabel
var _intro_controls: RichTextLabel
var _intro_btn: Button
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
	_taken = {}
	_met = {}
	_spoke = {}
	_spoke_of = {}


func take_view(v: Dictionary, me_id: int) -> void:
	## Those beside your body while it is awake count as met.
	if v.is_empty() or v.get("asleep", false):
		return
	if start_tick < 0:
		reset(int(v.get("tick", 0)))
	if int(v.get("tick", 0)) < start_tick:
		return
	for p in v.get("present", []) + Words.in_reach(v):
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
			+ "[b]Click[/b] someone to walk up and talk  ·  [b]M[/b] map  ·  [b]J[/b] journal  ·  [b]Esc[/b] back"
	mcol.add_child(keys)
	var row := HFlowContainer.new()
	row.add_theme_constant_override("h_separation", 8)
	row.add_theme_constant_override("v_separation", 8)
	mcol.add_child(row)
	for pair in [["Map (M)", "map"], ["Journal (J)", "journal"], ["Switch body", "switch"], ["Step out", "out"], ["Resume", "resume"]]:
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
	_build_intro()


func _build_intro() -> void:
	## Opening exposition card: Twilight Brackets plate centred over the waking village, non-blocking to keys.
	_intro = _paper()
	_intro.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var col: VBoxContainer = _intro.get_child(0)
	col.custom_minimum_size = Vector2(500, 0)
	col.add_theme_constant_override("separation", 10)
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var head := HBoxContainer.new()
	head.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(head)
	_intro_title = _title(GAME_TITLE)
	_intro_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_intro_title.add_theme_font_size_override("font_size", Look.FS + 10)
	_intro_title.mouse_filter = Control.MOUSE_FILTER_IGNORE
	head.add_child(_intro_title)
	_intro_sub = Label.new()
	_intro_sub.add_theme_color_override("font_color", Look.DOCK_BRACKET)
	_intro_sub.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_intro_sub.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	_intro_sub.mouse_filter = Control.MOUSE_FILTER_IGNORE
	head.add_child(_intro_sub)
	var rule := ColorRect.new()
	rule.custom_minimum_size = Vector2(0, 1)
	rule.color = Color(Look.DOCK_BRACKET, 0.55)
	rule.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(rule)
	_intro_premise = _text()
	_intro_premise.add_theme_color_override("default_color", Look.DOCK_TEXT)
	_intro_premise.add_theme_font_size_override("normal_font_size", Look.FS)
	_intro_premise.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_intro_premise)
	_intro_body = _text()
	_intro_body.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_intro_body)
	_intro_hook = _text()
	_intro_hook.add_theme_color_override("default_color", Look.DOCK_TEXT)
	_intro_hook.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_intro_hook)
	_intro_controls = _text()
	_intro_controls.add_theme_font_size_override("normal_font_size", Look.FS_SMALL)
	_intro_controls.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_intro_controls)
	var foot := HBoxContainer.new()
	foot.add_theme_constant_override("separation", 12)
	foot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(foot)
	_intro_btn = Look.verb_button("Step into Aorangi", true, HORIZONTAL_ALIGNMENT_LEFT)
	_intro_btn.pressed.connect(_on_intro_step)
	foot.add_child(_intro_btn)
	var hint := Label.new()
	hint.text = "Enter · Space · Esc · Walk"
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hint.add_theme_color_override("font_color", Color(Look.DOCK_MUTED, 0.78))
	hint.add_theme_font_size_override("font_size", Look.FS_SMALL - 1)
	hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
	foot.add_child(hint)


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
	for p in [_menu, _recap, _intro]:
		if p != null and p.visible:
			_centre(p)


func _draw() -> void:
	if intro_open():
		return
	var a := beat_alpha(Time.get_ticks_msec() / 1000.0)
	if a <= 0.0:
		return
	# Frameless arrival beat matching the Frame B landing screen: bare shadowed title, pale-gold hairline, premise.
	var view := get_viewport_rect().size
	var big := Look.FS + 25
	var tw := Look.width(GAME_TITLE, big, Look.bold())
	var sub := "%s  You are %s." % [PREMISE, _beat_name] if _beat_name != "" else PREMISE
	var fs := Look.FS if Look.width(sub, Look.FS) <= view.x - 80.0 else Look.FS_SMALL
	var sw := minf(Look.width(sub, fs), view.x - 80.0)
	var top := 82.0 - 8.0 * (1.0 - a)
	var sh := Color(0.03, 0.06, 0.09, 0.72 * a)
	var tx := (view.x - tw) / 2.0
	var ty := top + big
	draw_string(Look.bold(), Vector2(tx, ty + 2.0), GAME_TITLE, HORIZONTAL_ALIGNMENT_LEFT, -1, big, sh)
	draw_string(Look.bold(), Vector2(tx, ty), GAME_TITLE, HORIZONTAL_ALIGNMENT_LEFT, -1, big, Color(Look.DOCK_TEXT, a))
	var rule_y := ty + 14.0
	draw_line(Vector2(view.x / 2.0 - 36.0, rule_y), Vector2(view.x / 2.0 + 36.0, rule_y), Color(Look.DOCK_BRACKET, 0.85 * a), 1.5)
	var sx := (view.x - sw) / 2.0
	var sy := rule_y + Look.FS + 12.0
	draw_string(ThemeDB.fallback_font, Vector2(sx, sy + 1.5), sub, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, sh)
	draw_string(ThemeDB.fallback_font, Vector2(sx, sy), sub, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(Look.DOCK_TEXT, 0.94 * a))


func menu_open() -> bool:
	return _menu != null and _menu.visible


func recap_open() -> bool:
	return _recap != null and _recap.visible


func intro_open() -> bool:
	return _intro != null and _intro.visible


func show_intro(data: Dictionary, quiet := false) -> void:
	## Populate and show the opening exposition card once on arrival (`quiet`: refresh in place after backlog catch-up).
	if _intro == null or data.is_empty():
		return
	var was_open := _intro.visible
	_intro_title.text = str(data.get("title", GAME_TITLE))
	_intro_sub.text = str(data.get("subtitle", ""))
	_intro_premise.text = _bb(str(data.get("premise", PREMISE)))
	var b_lines: Array = data.get("body_lines", [])
	var b_esc := []
	for line in b_lines:
		b_esc.append(_bb(str(line)))
	_intro_body.text = "\n".join(b_esc)
	var warm_hex := Look.WARM.to_html(false)
	var h_label := _bb(str(data.get("hook_label", "")))
	var h_line := _bb(str(data.get("hook_line", "")))
	var h_parts := []
	if h_label != "":
		h_parts.append("[color=#%s][b]%s[/b][/color]" % [warm_hex, h_label])
	if h_line != "":
		h_parts.append(h_line)
	var steps: Array = data.get("quest_steps", [])
	for i in steps.size():
		h_parts.append("  [color=#%s]%d.[/color] %s" % [Look.DOCK_BRACKET.to_html(false), i + 1, _bb(str(steps[i]))])
	_intro_hook.text = "\n".join(h_parts)
	_intro_controls.text = _bb(str(data.get("controls", "")))
	_intro_btn.text = str(data.get("button", "Step into Aorangi"))
	_intro.visible = true
	_centre(_intro)
	if not quiet and not was_open:
		print("intro: shown")


func dismiss_intro() -> bool:
	## Put away the opening exposition card; returns true if it was open.
	if not intro_open():
		return false
	_intro.visible = false
	if ctl != null:
		if ctl.get("orient_at") != null and float(ctl.orient_at) < 0.0:
			ctl.orient_at = Time.get_ticks_msec() / 1000.0
		if ctl.get("sfx") != null:
			ctl.sfx.play("page")
	print("intro: dismissed")
	return true


func _on_intro_step() -> void:
	if ctl != null and ctl.get("nav") != null:
		ctl.nav.consume_web_focus(OS.has_feature("web"))  # clicking Step into Aorangi gives the canvas focus too
	dismiss_intro()


static func _bb(s: String) -> String:
	return s.replace("[", "[lb]")


func toggle_menu() -> void:
	if menu_open():
		close_menu()
		return
	if intro_open():
		_intro.visible = false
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
	_menu.visible = false


func _menu_pick(what: String) -> void:
	close_menu()
	match what:
		"map":
			ctl.vmap.open()
		"journal":
			ctl.journal.open_page("promises")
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
	if intro_open():
		_intro.visible = false
	var me: Dictionary = ctl.client.me
	var me_id := int(me.get("id", -1))
	if start_tick >= 0:
		take_events(ctl.client.seen_events, me_id, start_tick, ctl.names)
	var head: Label = _recap.get_child(0).get_child(0)
	head.text = "Your time as %s" % str(me.get("name", "a villager"))
	var lines := recap_lines(stats if not stats.is_empty() else empty_stats(), ctl.names)
	_recap_text.text = ("[color=#%s]The connection to the village ended.[/color]\n" % Look.BAD.to_html(false) if down else "") \
			+ "\n".join(lines)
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
