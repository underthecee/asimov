# The client: draws the map from genesis, villagers from events, a timeline with a scrubber, and sends fire.
#   godot --path client/godot -- --url ws://127.0.0.1:8765/     live, against python -m asiimov.live
#   ... --url URL --inhabit 3 [--token T]                         live as villager 3, full screen: the map around
#                                                                 its body, and a chat line (Enter); F11 or
#                                                                 --windowed 1 for a window
#   ... --url URL --inhabit 3 --deal 1                            (dev, screenshots) with "Offer a deal" open on
#                                                                 its terms; nothing is sent
#   ... --url URL --inhabit 3 --panels 1                          the same in panels: what it sees, in words, and
#                                                                 its action menu
#   ... --ui-scale 1.5                                            everything larger (default 1.25, times the screen's
#                                                                 own scale); Ctrl/Cmd + and - change it while playing
#   godot --path client/godot -- --log runs/demo/events.jsonl   a recorded log
#   ... --log PACK.json.gz                                        a playback pack (tools/make_playback.py): the log
#                                                                 plus the engine's holdings; click a place to see
#                                                                 who is there and what they hold
#   an exported build with res://bundled/playback.json.gz plays that pack when given no --url or --log (G7)
#   ... --log LOG --at TICK --screenshot out.png                  save one frame and quit (needs a display: xvfb-run;
#                                                                 live, it waits about 3 s first)
# Interpolation between ticks is for drawing only. Nothing drawn here is sent to the engine.
# This file is the window: the launch's arguments, the scale, the bar along the bottom and each frame. The launch
# picks one controller (ctl.gd): ctl_playback.gd for a log or a pack, ctl_inhabitant.gd with --inhabit, else
# ctl_god.gd. map_view.gd draws the map under the panels.
extends Node2D

const WorldModel := preload("res://scripts/world_model.gd")
const LiveClient := preload("res://scripts/live_client.gd")
const Ctl := preload("res://scripts/ctl.gd")
const Playback := preload("res://scripts/ctl_playback.gd")
const God := preload("res://scripts/ctl_god.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const MapView := preload("res://scripts/map_view.gd")
const WebArgs := preload("res://scripts/web_args.gd")
const ConnWords := preload("res://scripts/conn_words.gd")
const BUNDLED := "res://bundled/playback.json.gz"  # the world an export carries (CI puts it there before it exports)

var model: WorldModel
var client: LiveClient = null
var ctl: Ctl                # the mode's controller
var map: MapView            # the map, drawn under the panels
var ui := {}
var shot := {}              # --screenshot: {path, frames left}
var ui_scale := 1.25        # P-pass (joon 2026-11-18 "very small and hard to see"): everything x this, on top of
							# the screen's own scale (2 on a Retina Mac); --ui-scale S, and Ctrl/Cmd + / - live
var web := OS.has_feature("web")  # a browser build: the page's address gives the arguments (web_args.gd)
var down := ""              # the first reason the live connection ended


func _ready() -> void:
	var args := _args()
	if web:
		var loc := WebArgs.location()
		args = WebArgs.merge(args, WebArgs.parse_query(loc.get("search", "")), loc.get("protocol", ""), loc.get("host", ""))
	ui_scale = clampf(float(args.get("ui-scale", str(ui_scale))), 0.5, 4.0)
	var log_path: String = args.get("log", "")
	var bundled := log_path == "" and not args.has("url") and FileAccess.file_exists(BUNDLED)
	if bundled:
		log_path = BUNDLED  # an export with a world in it plays that world, with no engine to connect to
	var halt: String = args.get("web-error", "")
	if halt == "" and web and log_path == "" and not args.has("url"):
		halt = "Nothing to play here. Open the village's start page."
	if halt != "":
		_halt(halt)
		return
	map = MapView.new()
	add_child(map)
	if log_path != "":
		ctl = Playback.new()
	elif args.has("inhabit"):
		ctl = Inhabitant.new()
		ctl.game = not args.has("panels")  # before the first layout: the clean view, or the panels
	else:
		ctl = God.new()
	add_child(ctl)
	# The clean view (the default for --inhabit) takes the whole screen; --windowed 1 keeps a window, and so does
	# a launch that saves one frame or shows the panels. F11 goes between the two. Not in a browser: it blocks full
	# screen without a click or key first, and the canvas already fills the page.
	var whole: bool = ctl is Inhabitant and not (args.has("panels") or args.has("windowed") or args.has("screenshot")) \
			and DisplayServer.get_name() != "headless" and not web
	if whole:
		get_window().mode = Window.MODE_FULLSCREEN
	# A Retina screen gets a window sized to it; at scale 1 (CI, aiplay, most monitors) the window keeps its
	# size, from the project or --resolution (Godot strips engine flags from the args, so they can't be read).
	# In a browser the page sizes the canvas, so the window is never resized.
	_apply_scale(not web and DisplayServer.screen_get_scale() > 1.0 and not whole)
	get_window().size_changed.connect(_layout)  # the window, not the viewport: in canvas_items mode the viewport keeps its units
	get_window().dpi_changed.connect(_layout)  # moved to a screen of another scale (review of #92)
	_build_ui()
	ctl.ui = ui
	map.ui = ui
	map.ctl = ctl
	if log_path != "":
		var playback: Playback = ctl
		playback.playing = bundled
		playback.open(log_path, args)
		model = playback.model
		map.playback = playback
	else:
		client = LiveClient.new()
		model = client.model
		client.token = args.get("token", "")
		ctl.client = client
		ctl.model = model
		ctl.setup(args)
		if ctl is Inhabitant:
			map.player = ctl
		client.failed.connect(_on_down)
		client.welcomed.connect(func(_m): print("live: welcome, scope %s, villager %d, view tick %d"
				% [client.scope, client.agent, client.view_tick]))  # web_live_smoke.js reads this line
		client.acked.connect(ctl.on_ack)
		client.connect_to(args.get("url", "ws://127.0.0.1:8765/"))
		ui["status"].text = "connecting"
	map.model = model
	map.client = client
	if args.has("screenshot"):  # live: wait for the welcome and a few ticks first
		shot = {"path": args["screenshot"], "frames": 5 if log_path != "" else 180}


func _args() -> Dictionary:
	var out := {}
	var a := OS.get_cmdline_user_args()
	for i in a.size() - 1:
		if a[i].begins_with("--"):
			out[a[i].substr(2)] = a[i + 1]
	return out


func _on_down(r: String) -> void:
	## The live connection ended. Only the first reason counts: the socket's own close that follows an error
	## message from the server would otherwise word over it.
	if down == "":
		down = r
		print("live: down " + r)  # web_live_smoke.js reads this line
	ui["status"].text = ConnWords.why(down) + (" Press R to try again." if web else "")
	ui["status"].add_theme_color_override("font_color", Color(1.0, 0.94, 0.85))
	ui["status"].add_theme_color_override("font_outline_color", Color(0.08, 0.08, 0.08))
	ui["status"].add_theme_constant_override("outline_size", 4)


func _halt(text: String) -> void:
	## Nothing to play (a web page opened with a bad or empty address): say why and do nothing else.
	set_process(false)
	set_process_input(false)
	set_process_unhandled_input(false)
	var layer := CanvasLayer.new()
	add_child(layer)
	var lbl := Label.new()
	lbl.position = Vector2(24, 24)
	lbl.text = text
	layer.add_child(lbl)
	print("live: halt " + text)


func _apply_scale(fit_window: bool) -> void:
	## P-pass: the UI is drawn at the screen's scale times ui_scale. A Retina Mac reports 2: without it, a window
	## of 1280x800 pixels is a quarter of the screen and its 16 px text reads as 8 pt. The layout is in these
	## scaled units, so a bigger scale gives fewer, larger units, and _layout sizes the columns to them.
	if DisplayServer.get_name() == "headless":  # no screen: a 100x100 window, nothing to scale for
		return
	var w := get_window()
	var s := maxf(DisplayServer.screen_get_scale(w.current_screen), 1.0) * ui_scale
	w.content_scale_mode = Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
	w.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_EXPAND
	if fit_window:
		var room := DisplayServer.screen_get_usable_rect(w.current_screen)
		var want := Vector2(1280, 860) * s
		var got := Vector2i(mini(int(want.x), int(room.size.x * 0.94)), mini(int(want.y), int(room.size.y * 0.92)))
		w.size = got
		w.position = room.position + (room.size - got) / 2
	w.content_scale_size = Vector2i(Vector2(w.size) / s)
	w.content_scale_factor = 1.0
	_layout()


func _layout() -> void:
	## The columns as shares of the (scaled) window, so the panels fit at any scale: the map a third, the right
	## column about a third with room for its buttons, the feed the rest.
	var w := get_window()
	var s := maxf(DisplayServer.screen_get_scale(w.current_screen), 1.0) * ui_scale
	var want := Vector2i(Vector2(w.size) / s)
	if DisplayServer.get_name() != "headless" and w.content_scale_size != want:
		w.content_scale_size = want
	ctl.layout(get_viewport_rect().size.x)
	map.queue_redraw()


func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var bar := HBoxContainer.new()
	bar.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	bar.offset_top = -40
	layer.add_child(bar)
	var play := Button.new()
	play.text = "play/pause"
	play.pressed.connect(ctl.toggle_play)
	bar.add_child(play)
	var slider := HSlider.new()
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.step = 1
	slider.value_changed.connect(ctl.scrub)
	bar.add_child(slider)
	var clock := Label.new()
	bar.add_child(clock)
	var fam := SpinBox.new()
	fam.min_value = 0
	bar.add_child(fam)
	var fire := Button.new()
	fire.text = "fire"
	bar.add_child(fire)
	var status := Label.new()
	status.position = Vector2(8, 8)
	layer.add_child(status)
	var scroll := ScrollContainer.new()  # inhabitant mode: one button per offered action (and person)
	scroll.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	scroll.offset_left = -210
	scroll.offset_top = 8
	scroll.offset_bottom = -48
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	layer.add_child(scroll)
	var menu := VBoxContainer.new()
	menu.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(menu)
	ui = {"slider": slider, "clock": clock, "family": fam, "status": status, "menu": menu, "fire": fire, "play": play,
			"menu_scroll": scroll, "layer": layer}


func _input(ev: InputEvent) -> void:
	# Esc leaves the Talk box, so the keys walk again (a focused box takes W, A, S and D as letters).
	if ev is InputEventKey and ev.pressed and ev.keycode == KEY_ESCAPE and ctl.typing():
		get_viewport().gui_release_focus()
		get_viewport().set_input_as_handled()


func _unhandled_input(ev: InputEvent) -> void:
	if web and down != "" and ev is InputEventKey and ev.pressed and not ev.echo and ev.physical_keycode == KEY_R:
		# In a browser, R after the connection ended reloads the page, which joins again.
		if Engine.has_singleton("JavaScriptBridge"):
			Engine.get_singleton("JavaScriptBridge").call("eval", "location.reload()", true)
		get_viewport().set_input_as_handled()
		return
	if ev is InputEventKey and ev.pressed and (ev.ctrl_pressed or ev.meta_pressed) \
			and ev.keycode in [KEY_EQUAL, KEY_PLUS, KEY_KP_ADD, KEY_MINUS, KEY_KP_SUBTRACT, KEY_0]:
		# P-pass: Ctrl/Cmd + and - make everything larger or smaller, Ctrl/Cmd 0 goes back to the start size.
		ui_scale = 1.25 if ev.keycode == KEY_0 else clampf(ui_scale * (1.1 if ev.keycode in [KEY_EQUAL, KEY_PLUS, KEY_KP_ADD] else 1 / 1.1), 0.6, 3.0)
		_layout()
		get_viewport().set_input_as_handled()
		return
	if ev is InputEventKey and ev.pressed and not ev.echo and ev.keycode == KEY_F11:
		var w := get_window()
		w.mode = Window.MODE_WINDOWED if w.mode == Window.MODE_FULLSCREEN else Window.MODE_FULLSCREEN
		get_viewport().set_input_as_handled()
		return
	ctl.unhandled_input(ev)


func _process(delta: float) -> void:
	ctl.process(delta)
	var newest := client.view_tick if client else model.last_tick + 1
	var s: HSlider = ui["slider"]
	s.max_value = newest
	s.set_value_no_signal(ctl.tick_shown() if not (client and ctl.follow) else newest)
	var t := int(ctl.tick_shown())
	ui["clock"].text = "day %d %02d:%02d (tick %d)" % [t / model.ticks_per_day, (t % model.ticks_per_day) / 6,
			(t % 6) * 10, t]
	map.queue_redraw()
	if not shot.is_empty():
		shot["frames"] -= 1
		if shot["frames"] == 0:
			get_viewport().get_texture().get_image().save_png(shot["path"])
			get_tree().quit()
