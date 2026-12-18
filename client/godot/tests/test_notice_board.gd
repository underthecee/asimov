# Headless, no server:  godot --headless --path client/godot --script res://tests/test_notice_board.gd
# The notice board (notice_board.gd; 03-client-ux-spec.md §2.2). Its lines from both shapes of the reading (view.chest,
# 03 §3.2; view.civic, 01 §5.4), with last night's tithes, the granary and a spent line only when there is one, and
# nothing posted without a chest; JSON's float numbers; your tithes this year summed from your own tithe events,
# against the tithes the engine took over four days (tests/fixtures/days.json) and across a year's turn; the
# Journal's reading line. Then the page: the stall page's slot (top right from y = 96, the stage's width), nothing
# that takes the keys, the × chip, E and Esc putting it away and no other key taken, one "page" sound, following the
# reading and closing when a view comes without one, and every word in the font's glyphs.
extends SceneTree

const Board := preload("res://scripts/notice_board.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const PD := 144

var bad := []
var words := []


class FakeSfx:
	var played := []

	func play(n: String) -> void:
		played.append(n)


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func said(lines: Array) -> Array:
	for l in lines:
		if not words.has(str(l)):
			words.append(str(l))
	return lines


func _init() -> void:
	_test_lines()
	_test_tithes()
	await _test_page()
	_test_glyphs()
	_finish()


func _finish() -> void:
	if bad.is_empty():
		print("notice_board: ok (both readings, last night, the granary, a spent line, nothing without a chest, floats; your " +
				"tithes this year against the engine's over four days and across a year's turn; the reading line; the slot, " +
				"no focus, ×, E, Esc, one page sound, the view's reading, glyphs)")
	else:
		for x in bad.slice(0, 40):
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)


func _test_lines() -> void:
	check(said(Board.lines_for({"coin": 312}, 23)) == ["Village chest: 312 coin", "Your tithes this year: 23 coin"], "the chest and yours")
	check(said(Board.lines_for({"coin": 312, "tithe_last": 41}, 23)) == ["Village chest: 312 coin", "Tithes last night: 41 coin",
			"Your tithes this year: 23 coin"], "with last night's")
	var civic := {"chest": 263, "float": 60, "reserve": 400, "granary": {"food": 66, "target": 66}, "tithe_tonight": 8,
			"last_night": {"tithed": 189, "stored": 0, "upkeep": 0, "alms": 0, "events": [4410, 4411]}}
	check(said(Board.lines_for(civic, 0, "Spent at dusk: 58 coin on the well")) == ["Village chest: 263 coin", "Tithes last night: 189 coin",
			"Granary: 66 of 66 food", "Your tithes this year: 0 coin", "Spent at dusk: 58 coin on the well"],
			"the civic reading: %s" % [Board.lines_for(civic, 0, "Spent at dusk: 58 coin on the well")])
	check(Board.lines_for({"coin": 312.0, "tithe_last": 0.0}, 5) == ["Village chest: 312 coin", "Tithes last night: 0 coin",
			"Your tithes this year: 5 coin"], "JSON's floats")
	check(said(Board.lines_for({"chest": 0, "granary": {"food": 4}}, -1)) == ["Village chest: 0 coin", "Granary: 4 food"],
			"an empty chest, a granary without its target, your tithes unknown")
	check(Board.lines_for({}, 23).is_empty() and Board.lines_for({"coin": "312"}, 23).is_empty() and Board.lines_for({"coin": -4}, 23).is_empty()
			and Board.lines_for({"tithe_last": 41}, 23, "Spent at dusk: 1 coin").is_empty(), "nothing posted without a chest")
	check(Board.lines_for({"coin": 9}, 1, "   ") == ["Village chest: 9 coin", "Your tithes this year: 1 coin"], "a blank spent line")
	check(Board.civic_of({"chest": {"coin": 7}}) == {"coin": 7} and Board.civic_of({"civic": {"chest": 9}}) == {"chest": 9}
			and Board.civic_of({"chest": {}, "civic": {"chest": 3}}) == {"chest": 3} and Board.civic_of({"tick": 4}).is_empty(), "the view's reading")
	check(said([Board.reading_line(312, 2 * PD + 84)]) == ["Chest 312 coin · read Day 3, 14:00"] and Board.reading_line(-1, 5) == ""
			and Board.reading_line(4, 0) == "Chest 4 coin · read Day 1, 00:00", "the Journal's reading: %s" % Board.reading_line(312, 2 * PD + 84))


func _test_tithes() -> void:
	var f := FileAccess.open("res://tests/fixtures/days.json", FileAccess.READ)
	check(f != null, "no fixture: run client/godot/tests/make_days_fixture.py")
	if f == null:
		return
	var fx: Dictionary = JSON.parse_string(f.get_as_text())
	var me := int(fx["me"])
	var year: Dictionary = fx["world"]["year"]
	var truth: Dictionary = fx["truth"]["tithe"]
	var evs: Array = fx["events"] + fx["events"].slice(0, 200)  # some twice, as a backlog and a live tick may send them
	for end in [0, 143, 144, 300, 431, 432, 655]:
		var want := 0
		for d in truth:
			if int(d) * PD <= end:
				want += int(truth[d]["coin"])
		var got := Board.tithes_this_year(evs, me, end, year)
		check(got == want, "your tithes to tick %d: %d, the engine took %d" % [end, got, want])
	check(Board.tithes_this_year(evs, me + 1, 655, year) == 0, "another's tithes aren't yours")
	# a year's turn: Day 7's tithe is last year's on Day 8
	var turn := [{"id": 1, "tick": 6 * PD, "kind": "tithe", "actor": me, "data": {"coin": 9}},
			{"id": 2, "tick": 7 * PD, "kind": "tithe", "actor": me, "data": {"coin": 4}}]
	check(Board.tithes_this_year(turn, me, 7 * PD - 1, year) == 9 and Board.tithes_this_year(turn, me, 8 * PD, year) == 4
			and Board.tithes_this_year(turn, me, 8 * PD, {}) == 13, "the year's turn")


func _test_page() -> void:
	var host := Control.new()
	host.size = Vector2(1024, 768)
	root.add_child(host)
	var board := Board.new()
	var sfx := FakeSfx.new()
	board.sfx = sfx
	var opens := []
	var closes := []
	board.opened.connect(func(): opens.append(1))
	board.closed.connect(func(): closes.append(1))
	host.add_child(board)
	await process_frame
	check(not board.visible and not board.is_open(), "shut until read")
	check(not board.open({}, 3) and not board.visible, "a board with nothing posted opened")
	check(board.open({"coin": 312, "tithe_last": 41}, 23) and board.is_open() and opens.size() == 1, "the board opened")
	await process_frame
	await process_frame
	var w := ConvoStage.width_for(1024.0)
	var r := board.get_rect()
	check(is_equal_approx(r.position.y, Board.TOP) and is_equal_approx(r.end.x, 1024.0 - Board.RIGHT) and is_equal_approx(r.size.x, w),
			"the stall page's slot: %s (width %s)" % [r, w])
	check(r.size.y < 300.0, "the page's height: %s" % r.size.y)
	var shown := (board.find_child("Lines", true, false) as Control).get_children().map(func(l): return (l as Label).text)
	check(shown == ["Village chest: 312 coin", "Tithes last night: 41 coin", "Your tithes this year: 23 coin"], "the lines shown: %s" % [shown])
	check((board.find_child("Title", true, false) as Label).text == "Notice Board" and (board.find_child("Close", true, false) as Button).text == "×",
			"the title and the × chip")
	words.append_array(["Notice Board", Board.HINT])
	for c in [board] + board.find_children("*", "Control", true, false):
		check(c.focus_mode == Control.FOCUS_NONE, "%s takes the keys" % c.name)
	check(board.mouse_filter == Control.MOUSE_FILTER_STOP, "a click on the page walks the map")
	check(sfx.played == ["page"], "the page's sound: %s" % [sfx.played])
	# it follows the reading; reading again while open is no new sound
	board.take_view({"tick": 500, "chest": {"coin": 320, "tithe_last": 41}}, 30)
	check(board.lines_now() == ["Village chest: 320 coin", "Tithes last night: 41 coin", "Your tithes this year: 30 coin"]
			and sfx.played == ["page"] and opens.size() == 1, "the new reading: %s" % [board.lines_now()])
	board.take_view({"tick": 501, "chest": {"coin": 321}})
	check(board.lines_now() == ["Village chest: 321 coin", "Your tithes this year: 30 coin"], "your sum kept: %s" % [board.lines_now()])
	# keys: another key is the map's; E and Esc put it away
	var w_key := InputEventKey.new()
	w_key.pressed = true
	w_key.keycode = KEY_W
	check(not board.key(w_key) and board.is_open(), "W taken by the board")
	var esc := InputEventKey.new()
	esc.pressed = true
	esc.keycode = KEY_ESCAPE
	check(board.key(esc) and not board.is_open() and closes.size() == 1, "Esc")
	check(not board.key(esc), "a key taken while shut")
	board.open({"coin": 5}, 0)
	var e_key := InputEventKey.new()
	e_key.pressed = true
	e_key.physical_keycode = KEY_E
	var echo := InputEventKey.new()
	echo.pressed = true
	echo.echo = true
	echo.keycode = KEY_E
	check(not board.key(echo) and board.is_open(), "a held E's echo")
	check(board.key(e_key) and not board.is_open(), "E")
	board.open({"coin": 5}, 0)
	(board.find_child("Close", true, false) as Button).pressed.emit()
	check(not board.is_open(), "the × chip")
	# a view without the reading: the body left the plaza, the page closes
	board.open({"coin": 5}, 0)
	board.take_view({"tick": 600, "place": "market"})
	check(not board.is_open(), "left the plaza, still posted")
	check(sfx.played == ["page", "page", "page", "page"], "a page sound an opening: %s" % [sfx.played])
	# a narrow screen: the stage's narrow width, still at the right
	host.size = Vector2(800, 600)
	board.open({"coin": 5}, 0)
	await process_frame
	await process_frame
	r = board.get_rect()
	check(is_equal_approx(r.size.x, ConvoStage.width_for(800.0)) and is_equal_approx(r.end.x, 800.0 - Board.RIGHT), "a narrow screen: %s" % r)
	check(Look.contrast(Look.PARCHMENT_INK, Look.PARCHMENT) >= 7.0 and Look.contrast(Look.PARCHMENT_MUTED, Look.PARCHMENT) >= 4.5, "ink on paper")
	host.free()


func _test_glyphs() -> void:
	check(words.size() >= 12, "words said: %d" % words.size())
	for w in words:
		var s := str(w)
		for i in s.length():
			var cp: int = s.unicode_at(i)
			if cp > 127:
				check(FONT_HAS.contains(s[i]), "%s uses U+%04X, outside test_client_glyphs' set" % [s, cp])
			check(ThemeDB.fallback_font.has_char(cp), "the fallback font lacks U+%04X in %s" % [cp, s])
