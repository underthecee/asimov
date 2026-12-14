# Headless, no server:  godot --headless --path client/godot --script res://tests/test_session_arc.gd
# A session's beginning and end (session_arc.gd; Lane 4 slice C): when the arrival beat shows (where the arrival
# card may), the recap's counts from this session's events only (each counted once), the people a line named
# beyond whom it was said to, its words; and the menu and recap, whose buttons never take the keys.
extends SceneTree

const Arc := preload("res://scripts/session_arc.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Sfx := preload("res://scripts/sfx.gd")
const MapView := preload("res://scripts/map_view.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	check(Arc.GAME_TITLE == "AORANGI", "the title isn't the start page's")
	# the arrival beat: in the clean view, off wherever the arrival card is kept off
	check(Arc.beat_enabled({"inhabit": "3"}, true) and not Arc.beat_enabled({"inhabit": "3"}, false), "the beat outside the clean view")
	check(not Arc.beat_enabled({"inhabit": "3", "brief": "0"}, true), "the beat with --brief 0")
	for k in Card.OFF:
		check(not Arc.beat_enabled({"inhabit": "3", k: "1"}, true), "the beat with --%s" % k)
	# the beat keeps off the arrival card (map_view: min(440, 42%) wide, 16 in from the right)
	check(Arc.beat_span(1600.0, false) == Vector2(0.0, 1600.0), "the beat's band without the card")
	var band := Arc.beat_span(1600.0, true)
	check(band.x == 0.0 and band.y + minf(440.0, 1600.0 * 0.42) + 16.0 <= 1600.0, "the beat under the card: %s" % band)
	check(Arc.beat_span(320.0, true).y >= 160.0, "a narrow screen leaves the beat no room")
	for vw in [200.0, 280.0, 320.0, 390.0, 800.0]:  # however narrow, the band ends before the card begins
		check(Arc.beat_span(vw, true).y <= vw - minf(440.0, vw * 0.42) - 16.0, "the beat under the card at %d" % vw)
	var w := func(t): return float(t.length())
	check(Arc.wrap_words("Everyone here keeps their own day", 15.0, w) == ["Everyone here", "keeps their own", "day"],
			"the beat's rows: %s" % [Arc.wrap_words("Everyone here keeps their own day", 15.0, w)])
	check(Arc.wrap_words("", 9.0, w) == [], "no words")
	# a word wider than the band (a long name with no space) breaks between letters: no row runs past the band
	check(Arc.wrap_words("Aorangi.", 3.0, w) == ["Aor", "ang", "i."], "a long word: %s" % [Arc.wrap_words("Aorangi.", 3.0, w)])
	var named := Arc.wrap_words("You are Ariadnemarysolveigkatherinekaor.", 12.0, w)
	check(named.all(func(r): return str(r).length() <= 12) and "".join(named).replace(" ", "") == "YouareAriadnemarysolveigkatherinekaor.",
			"a long name's rows: %s" % [named])
	# the arrival card on a short screen: the lines that fit, the first always (map_view.brief_fit)
	check(MapView.brief_fit([20.0, 20.0, 20.0, 20.0], 60.0, 1000.0) == 4, "a tall screen drops a line")
	check(MapView.brief_fit([20.0, 20.0, 20.0, 20.0], 60.0, 105.0) == 2, "a short screen: %d" % MapView.brief_fit([20.0, 20.0, 20.0, 20.0], 60.0, 105.0))
	check(MapView.brief_fit([20.0, 20.0], 60.0, 10.0) == 1, "no room keeps the first line")

	# whom a line names: spoken to, or named whole in it
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota", 7: "Ari Deka"}
	check(Arc.named("Have you seen Cal Vota today?", names, 1) == [6], "a full name in a line: %s" % [Arc.named("Have you seen Cal Vota today?", names, 1)])
	check(Arc.named("Bo, have you seen Cal Vota?", names, 1) == [5, 6], "spoken to and named: %s" % [Arc.named("Bo, have you seen Cal Vota?", names, 1)])
	check(Arc.named("Ari, a word?", names, 1, 4) == [4] and Arc.named("Ari, a word?", names, 1).size() == 2, "of two Aris, the listener")
	check(Arc.named("Mimi Sasa is me", names, 1).is_empty() and Arc.named("the calvota", names, 1).is_empty(), "named too much")

	# the recap counts this session's events, each once
	var evs := [
		{"id": 1, "tick": 40, "kind": "said", "actor": 1, "data": {"with": 6, "text": "Before you came."}},
		{"id": 2, "tick": 50, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Ari, have you seen Bo Lumi?"}},
		{"id": 3, "tick": 51, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Not today."}},
		{"id": 4, "tick": 52, "kind": "reply", "actor": 5, "data": {"with": 6, "says": "Not your talk."}},
		{"id": 5, "tick": 53, "kind": "contract", "actor": 4, "data": {"with": 1, "parties": [4, 1], "clauses": []}},
		{"id": 6, "tick": 54, "kind": "contract", "actor": 5, "data": {"with": 6, "parties": [5, 6], "clauses": []}},
		{"id": 7, "tick": 60, "kind": "kept", "actor": 4, "data": {"contract": 5, "clause": 0, "to": 1}},
		{"id": 8, "tick": 61, "kind": "breach", "actor": 1, "data": {"contract": 5, "clause": 1, "to": 4}},
		{"id": 9, "tick": 62, "kind": "mended", "actor": 1, "data": {"contract": 5, "clause": 1, "to": 4}},
		{"id": 10, "tick": 63, "kind": "deal", "actor": 1, "data": {"ok": true, "to": 4, "gives": {"coin": 2}, "gets": {"food": 1}}},
		{"id": 11, "tick": 64, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Thanks, and tell Cal Vota hello."}},
		{"id": 12, "tick": 65, "kind": "something_new", "actor": 1, "data": {"to": 4}},
	]
	var arc = Arc.new()
	arc.take_view({"tick": 45, "asleep": false, "present": [{"id": 4, "name": "Ari Kaor"}, {"id": 7, "name": "Ari Deka", "asleep": true}]}, 1)
	check(arc.start_tick == 45, "the session's start: %d" % arc.start_tick)
	var s: Dictionary = arc.take_events(evs, 1, 45, names)
	s = arc.take_events(evs, 1, 45, names)  # the same events again: nothing counted twice
	check(s["people_met"] == 1, "people met: %d" % s["people_met"])
	check(s["spoke_with"] == 1, "spoke with: %d" % s["spoke_with"])
	check(s["promises_made"] == 1 and s["promises_kept"] == 2 and s["promises_broken"] == 1,
			"promises: %d made, %d kept, %d broken" % [s["promises_made"], s["promises_kept"], s["promises_broken"]])
	check(s["goods_exchanged"] == 1, "goods: %d" % s["goods_exchanged"])
	check(s["spoke_of"] == [5, 6], "spoke of: %s" % [s["spoke_of"]])
	var other = Arc.new()
	var custom: Dictionary = other.take_events(evs, 1, 0, names, func(_t): return [7])
	other.free()
	check(custom["spoke_of"] == [7] and custom["spoke_with"] == 2, "a words_fn: %s" % [custom])
	var lines := Arc.recap_lines(s, names)
	check(lines.size() == 5 and lines[0] == "People met: 1" and lines[3] == "Goods that changed hands: once"
			and lines[4] == "People you spoke of: Bo Lumi, Cal Vota", "the recap's lines: %s" % [lines])
	check(not "\n".join(lines).to_lower().contains("rumour"), "the recap speaks of rumours")
	check(Arc.recap_lines(Arc.empty_stats(), names)[4] == "People you spoke of: nobody", "an empty recap")
	arc.free()

	# the menu and the recap: their buttons never take the keys
	var ui = Arc.new()
	ui.build()
	root.add_child(ui)
	check(not ui.menu_open() and not ui.recap_open(), "the menu or recap opens by itself")
	ui.toggle_menu()
	check(ui.menu_open(), "Esc didn't open the menu")
	ui.toggle_menu()
	check(not ui.menu_open(), "Esc again didn't close it")
	var buttons: Array = ui.find_children("*", "BaseButton", true, false)
	check(buttons.size() >= 6 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a menu button takes the keys")
	var sliders: Array = ui.find_children("*", "Range", true, false)
	check(sliders.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "the volume takes the keys")
	# Lane 7 slice C: the menu's Ambience row follows the sounds and sets them
	var sfx = Sfx.new()
	root.add_child(sfx)
	await process_frame
	var holder := GDScript.new()
	holder.source_code = "extends RefCounted\nvar sfx = null\n"
	holder.reload()
	var ctl = holder.new()
	ctl.sfx = sfx
	ui.ctl = ctl
	var was_on: bool = sfx.is_ambience_on()
	var was_db: float = sfx.get_ambience_db()
	sfx.set_ambience_on(false)
	sfx.set_ambience_db(-25.0)
	ui.toggle_menu()
	var amb: CheckButton = null
	for b in buttons:
		if b is CheckButton and b.text == "Ambience":
			amb = b
	check(amb != null and amb.focus_mode == Control.FOCUS_NONE, "no Ambience toggle in the menu, or it takes the keys")
	var amb_vol: HSlider = amb.get_parent().get_child(1) if amb != null else null
	check(amb_vol != null and amb_vol.focus_mode == Control.FOCUS_NONE and amb_vol.min_value == -40.0 and amb_vol.max_value == 0.0,
			"no Ambience slider from -40 to 0 dB, or it takes the keys")
	if amb != null and amb_vol != null:
		check(not amb.button_pressed and is_equal_approx(amb_vol.value, -25.0), "the menu didn't open on the ambience settings")
		amb.button_pressed = true
		check(sfx.is_ambience_on(), "the toggle didn't switch the ambience on")
		amb_vol.value = -10.0
		check(is_equal_approx(sfx.get_ambience_db(), -10.0), "the slider didn't set the ambience volume")
	ui.toggle_menu()
	sfx.set_ambience_on(was_on)
	sfx.set_ambience_db(was_db)
	sfx.free()
	ui.beat_on = true
	ui.arrive("Mimi Sasa")
	var t: float = Time.get_ticks_msec() / 1000.0
	check(ui.beat_alpha(t + 1.5) > 0.9 and ui.beat_alpha(t + Arc.BEAT_S + 0.1) == 0.0 and ui.beat_alpha(t - 1.0) == 0.0, "the beat's fade")
	ui.free()

	if bad.is_empty():
		print("session arc: ok (the beat where the card may show, the recap's counts once each from this session, the people named, no button takes the keys)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
