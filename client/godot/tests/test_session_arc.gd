# Headless, no server:  godot --headless --path client/godot --script res://tests/test_session_arc.gd
# A session's beginning and end (session_arc.gd; Lane 4 slice C): when the arrival beat shows (across the whole
# screen: no arrival card is drawn beside it), the recap's counts from this session's events only (each counted
# once), the people a line named beyond whom it was said to, its words; and the menu and recap, whose buttons never
# take the keys. Wave B (01 §7.4, 03 §2.5): the recap's chronicle (what turned, your days, what stands open) within its
# room, the menu's Your days, and the menu saying once that it went.
extends SceneTree

const Arc := preload("res://scripts/session_arc.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Chronicle := preload("res://scripts/chronicle.gd")
const Sfx := preload("res://scripts/sfx.gd")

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
	var w := func(t): return float(t.length())
	check(Arc.wrap_words("Everyone here keeps their own day", 15.0, w) == ["Everyone here", "keeps their own", "day"],
			"the beat's rows: %s" % [Arc.wrap_words("Everyone here keeps their own day", 15.0, w)])
	check(Arc.wrap_words("", 9.0, w) == [], "no words")
	# a word wider than the band (a long name with no space) breaks between letters: no row runs past the band
	check(Arc.wrap_words("Aorangi.", 3.0, w) == ["Aor", "ang", "i."], "a long word: %s" % [Arc.wrap_words("Aorangi.", 3.0, w)])
	var named := Arc.wrap_words("You are Ariadnemarysolveigkatherinekaor.", 12.0, w)
	check(named.all(func(r): return str(r).length() <= 12) and "".join(named).replace(" ", "") == "YouareAriadnemarysolveigkatherinekaor.",
			"a long name's rows: %s" % [named])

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

	# Wave B (01 §7.4, 03 §2.5): the recap's chronicle under the counts: what turned (its day and hour), your days (the
	# latest RECAP_DAYS, a line each and a beat a chapter not told already) and what stands open, within its room
	var ch := {
		"turning_points": [{"event": 20, "tick": 160, "when": "Day 2, 02:40", "kind": "kept", "rank": 1, "line": "You handed Ari Kaor 2 food, as promised."}],
		"chapters": [
			{"day": 0, "label": "Morning", "beats": [{"event": 11, "line": "You promised Ari Kaor 2 food by dusk on Day 2."}]},
			{"day": 1, "label": "Small hours", "beats": [{"event": 20, "line": "You handed Ari Kaor 2 food, as promised."},
					{"event": 21, "line": "Bo Lumi bought food from you."}]},
			{"day": 1, "label": "Evening", "beats": [{"event": 25, "line": "You gave [Cal] food when they asked."}]},
			{"day": 2, "label": "Morning", "beats": [{"event": 30, "line": "Cal Vota got well."}]},
			{"day": 3, "label": "Noon", "beats": [{"event": 40, "line": "You drew 1 food from the village granary."}]}],
		"open_threads": [{"kind": "owed", "line": "Bo Lumi owes you 3 coin by dusk on Day 4."}],
		"day_rows": [
			{"day": 0, "made": {"food": 3}, "sold": {}, "coin_delta": 4, "kept": 0, "broken": 0, "tasks_n": 1},
			{"day": 1, "made": {}, "sold": {"food": 1}, "coin_delta": null, "kept": 1, "broken": 0, "tasks_n": 0},
			{"day": 2, "made": {}, "sold": {}, "coin_delta": null, "kept": 0, "broken": 0, "tasks_n": 0},
			{"day": 3, "made": {"food": 2}, "sold": {}, "coin_delta": -1, "kept": 0, "broken": 0, "tasks_n": 2}]}
	var told := Arc.chronicle_lines(ch)
	check(told == ["[b]What turned[/b]", "Day 2, 02:40 · You handed Ari Kaor 2 food, as promised.",
			"[b]Your days[/b]", "Day 2 · sold 1 food · 1 promise kept", "   Small hours: Bo Lumi bought food from you.",
			"   Evening: You gave [lb]Cal] food when they asked.", "Day 3", "   Morning: Cal Vota got well.",
			"Day 4 · made 2 food · coin −1 · 2 tasks done", "   Noon: You drew 1 food from the village granary.",
			"[b]Still open[/b]", "Bo Lumi owes you 3 coin by dusk on Day 4."], "the recap's chronicle: %s" % [told])
	# a small room: the oldest day's beats go first, a day left with nothing goes, then the oldest days
	var tight := Arc.chronicle_lines(ch, null, 6)
	check(tight == ["[b]What turned[/b]", "Day 2, 02:40 · You handed Ari Kaor 2 food, as promised.", "[b]Your days[/b]",
			"Day 2 · sold 1 food · 1 promise kept", "Day 4 · made 2 food · coin −1 · 2 tasks done", "   Noon: You drew 1 food from the village granary.",
			"[b]Still open[/b]", "Bo Lumi owes you 3 coin by dusk on Day 4."], "the chronicle in a small room: %s" % [tight])
	check(Arc.chronicle_lines(ch, null, 2) == ["[b]What turned[/b]", "Day 2, 02:40 · You handed Ari Kaor 2 food, as promised.",
			"[b]Still open[/b]", "Bo Lumi owes you 3 coin by dusk on Day 4."], "no room for days: %s" % [Arc.chronicle_lines(ch, null, 2)])
	check(Arc.chronicle_lines({}).is_empty() and Arc.chronicle_lines({"turning_points": [], "day_rows": [ch["day_rows"][2]]}).is_empty(),
			"an empty chronicle said something")
	# ...and from the chronicle itself (chronicle.build), every line its own
	var built := Chronicle.build([
		{"id": 50, "tick": 30, "kind": "contract", "actor": 4, "data": {"parties": [4, 1], "clauses": [
			{"by": 1, "to": 4, "kind": "hand", "what": {"food": 2}, "due": 108, "state": "open"}]}},
		{"id": 51, "tick": 40, "kind": "produce", "actor": 1, "data": {"food": 3}},
		{"id": 52, "tick": 90, "kind": "kept", "actor": 1, "data": {"contract": 50, "clause": 0, "to": 4, "gives": {"food": 2}}}],
		1, 0, 143, names, {1: "farmer", 4: "farmer"}, null, {}, 144, {}, {"purse": {0: 5, 144: 9}})
	var bl := Arc.chronicle_lines(built)
	check(bl.size() >= 5 and bl[0] == "[b]What turned[/b]" and bl.has("[b]Your days[/b]") and bl.has("Day 1 · made 3 food · coin +4 · 1 promise kept")
			and bl.any(func(l): return str(l).ends_with("· You handed Ari Kaor 2 food, as promised.")), "the built chronicle's lines: %s" % [bl])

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
	check(buttons.size() >= 7 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a menu button takes the keys")
	check(buttons.any(func(b): return b is Button and b.text == "Your days"), "no Your days in the menu")
	var rts: Array = ui._menu.find_children("*", "RichTextLabel", true, false)
	var keys_txt := "\n".join(rts.map(func(r): return str(r.text)))
	for want in ["[b]WASD[/b]", "[b]Click[/b]", "[b]Space[/b]", "[b]Enter[/b]", "[b]M[/b]", "[b]J[/b]", "[b]Esc[/b]"]:
		check(keys_txt.contains(want), "menu keys missing %s: %s" % [want, keys_txt])
	for stale in ["[b]E[/b]", "[b]Y[/b]", "[b]N[/b]", "[b]O[/b]", "[b]H[/b]", "[b]0[/b]", "1-9", "1–9", "Shift", "Y/N"]:
		check(not keys_txt.contains(stale), "menu keys kept stale %s: %s" % [stale, keys_txt])
	# Stardew's grammar (2026-12-20), the one the start page's Controls drawer has word for word (tests/test_entry_page.py):
	# every key the menu names is one of the seven, and no number at all
	check(rts.any(func(r): return str(r.text) == Arc.KEYS_TEXT), "the menu's keys aren't Arc.KEYS_TEXT: %s" % keys_txt)
	var menu_keys := {}
	var bold := RegEx.create_from_string("\\[b\\](.*?)\\[/b\\]")
	for m in bold.search_all(Arc.KEYS_TEXT):
		menu_keys[m.get_string(1)] = true
	check(menu_keys.keys().size() == 7 and ["WASD", "Click", "Space", "Enter", "M", "J", "Esc"].all(func(k): return menu_keys.has(k)),
			"the menu names other keys: %s" % [menu_keys.keys()])
	check(RegEx.create_from_string("\\d").search(Arc.KEYS_TEXT) == null, "a number in the menu's keys: %s" % Arc.KEYS_TEXT)
	check(Arc.KEYS_TEXT.split("\n") == PackedStringArray([
			"[b]WASD[/b] / [b]Click[/b] move  ·  [b]Click[/b] / [b]Space[/b] act & talk: a villager, a field, a tree, a thing, a stall,"
				+ " the notice board or your bed",
			"[b]Enter[/b] talk  ·  [b]M[/b] map  ·  [b]J[/b] journal  ·  [b]Esc[/b] close / menu"]), "the menu's keys: %s" % Arc.KEYS_TEXT)
	# playtest P2-6 and PR #317 note 2: what a click or Space acts on, trees and the things in reach among them
	for want in ["a villager", "a field", "a tree", "a thing", "a stall", "the notice board", "your bed"]:
		check(keys_txt.contains(want), "menu keys missing '%s': %s" % [want, keys_txt])
	check(not keys_txt.contains("a field, stall, board, or thing") and not keys_txt.contains("someone to talk, or plots"),
			"menu keys kept an old click line: %s" % keys_txt)
	# the menu going says so, once a close (ctl_inhabitant brings up a vignette it held back)
	var gone := [0]
	ui.menu_closed.connect(func(): gone[0] += 1)
	ui.close_menu()
	check(gone[0] == 0, "a closed menu closed again")
	ui.toggle_menu()
	ui.toggle_menu()
	check(gone[0] == 1, "Esc over the menu: %d" % gone[0])
	ui.toggle_menu()
	ui.close_menu()
	ui.close_menu()
	check(gone[0] == 2 and not ui.menu_open(), "a close, then another: %d" % gone[0])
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
		print("session arc: ok (the beat in the clean view, the recap's counts once each from this session, the people named, no button takes the keys,"
				+ " the menu's keys are Stardew's seven, word for word the start page's, and name a villager, a field, a tree, a thing,"
				+ " a stall, the notice board and your bed)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
