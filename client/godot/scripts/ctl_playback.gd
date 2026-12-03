# Recorded mode: a log or a playback pack, played along the timeline. Click a place to see who is there and what
# they hold (the pack's own rows; nothing is worked out here).
extends "res://scripts/ctl.gd"

const PICKED_W := 380.0  # recorded mode: the "who is here" column
var replay_tick := 0.0      # recorded mode: where the scrubber is
var playing := false
var picked := ""            # recorded mode: the place clicked, shown in the "who is here" panel
var announced := false      # recorded mode: "playing" printed once, for the export's smoke test
var map_rects := {}         # place name -> its rect on screen, for clicks (map_view.gd writes it as it draws)


func open(log_path: String, args: Dictionary) -> void:
	model = WorldModel.new()
	var err := model.load_file(log_path)
	if err != "":
		ui["status"].text = err
		printerr("playback: " + err)
	else:
		ui["status"].text = "recorded world, engine %s, %d events%s" % [model.engine, model.events.size(),
				"" if not model.holdings.is_empty() else " (a bare log: no holdings)"]
		print("playback: ready, engine %s, %d villagers, view ticks 0-%d" % [model.engine, model.agents.size(), model.last_tick + 1])
	replay_tick = float(args.get("at", "0"))
	picked = str(args.get("pick", ""))
	_build_playback_ui()


func _build_playback_ui() -> void:
	## Recorded mode: no divine verbs, and a panel for the place clicked.
	for k in ["family", "fire", "menu_scroll"]:
		ui[k].visible = false
	ui["status"].visible = false  # its text heads the panel instead, clear of the map
	var box := PanelContainer.new()  # the right-hand column; the map keeps the rest (PICKED_W in _draw)
	box.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	box.offset_left = -PICKED_W
	box.offset_top = 8
	box.offset_right = -8
	box.offset_bottom = -48
	ui["layer"].add_child(box)
	var body := RichTextLabel.new()  # scrolls when a place is crowded
	body.bbcode_enabled = true
	box.add_child(body)
	ui["picked"] = body


func _refresh_picked() -> void:
	## Who is at the picked place at the tick shown, and what each holds: the pack's rows, nothing worked out here.
	if not ui.has("picked"):
		return
	var lines := ["[color=#9fb4d8]%s[/color]" % ui["status"].text, ""]
	if not model.places.has(picked):
		ui["picked"].text = "\n".join(lines + ["Click a place to see who is there."])
		return
	var t := int(tick_shown())
	var ids := model.present(picked, t)
	lines.append("[b]%s[/b]: %d here" % [picked.replace("_", " "), ids.size()])
	for id in ids:
		var a: Dictionary = model.agents[id]
		var h := model.holding_at(id, t)
		lines.append("%s, %s, %s%s" % [a["name"], a.get("role", ""), model.state_at(id, t)[3],
				"" if h.is_empty() else ": %d food, %d coin" % [h[1], h[2]]])
	ui["picked"].text = "\n".join(lines)


func process(delta: float) -> void:
	if playing:
		replay_tick = minf(replay_tick + delta * 6.0, model.last_tick + 1)
		if not announced and replay_tick >= 10.0:
			announced = true
			print("playback: playing, view tick %d" % int(replay_tick))
	_refresh_picked()


func unhandled_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		picked = ""  # recorded mode: a click picks the place under it, or nothing
		for name in map_rects:
			if map_rects[name].has_point(ev.position):
				picked = name


func toggle_play() -> void:
	playing = not playing


func scrub(v: float) -> void:
	replay_tick = v


func tick_shown() -> float:
	return replay_tick
