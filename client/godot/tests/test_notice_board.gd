# Headless, no server:  godot --headless --path client/godot --script res://tests/test_notice_board.gd
# The notice board (notice_board.gd; 03-client-ux-spec.md §2.2). Its lines from both shapes of the reading (view.chest,
# 03 §3.2; view.civic, 01 §5.4), with last night's tithes, the granary and a spent line only when there is one, and
# nothing posted without a chest; JSON's float numbers; your tithes this year summed from your own tithe events,
# against the tithes the engine took over four days (tests/fixtures/days.json) and across a year's turn; the
# Journal's reading line. Then the page: the stall page's slot (top right from y = 96, the stage's width), nothing
# that takes the keys, the × chip (clicked for real), Esc putting it away and no other key taken (E neither: Esc is its
# only key, 2026-12-20), one "page" sound, following the reading and closing when a view comes without one, and every
# word in the font's glyphs.
# Wave E C-E3 (Engine 157): the spend line from view.chest.last_day (its parts above zero, in order, gifts naming their
# good, never a time of day), the float kept, the granary in the reading line, the kept reading (reading_of); the give
# chips gated on view.offer.give_chest, the purse and the granary; the keys line; a give_chest receipt in plain words,
# each refusal too. Then the page with chips: a real click on a chip saying (what, count) on `give` and sending nothing
# (it holds no ctl), no number a key (2026-12-20, a Stardew shop: 1 to 4 are the map's, with chips or without, and no
# label or tooltip names one), the foot from the receipt, Esc putting it away, the last reading kept with its tick;
# and against Engine 156 (no offer, no last_day, no float, no granary) the page as before: no chips, the keys line Esc's.
extends SceneTree

const Board := preload("res://scripts/notice_board.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const PD := 144
# Engine 157's view.chest.last_day (G6) and the line the board posts for it (blueprint §2.5)
const LAST := {"day": 1, "tithed": 41, "watch": 30, "granary": {"food": 12, "coin": 36}, "alms": {"coin": 3, "food": 0},
		"upkeep": 58, "gifts": {"coin": 0, "food": 0}}
const SPENT := "Yesterday the chest: took 41 in tithes · paid the watch 30 · bought 12 food for the granary (36) · alms 3 · upkeep 58"
const ZERO := {"day": 1, "tithed": 0, "watch": 0, "granary": {"food": 0, "coin": 0}, "alms": {"coin": 0, "food": 0},
		"upkeep": 0, "gifts": {"coin": 0, "food": 0}}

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


func key_ev(code: int, physical := false, echo := false) -> InputEventKey:
	var k := InputEventKey.new()
	k.pressed = true
	k.echo = echo
	if physical:
		k.physical_keycode = code
	else:
		k.keycode = code
	return k


func click(c) -> bool:
	## A real left click at the middle of `c` as drawn (a pointer move, a press, a release through the window's input):
	## false where `c` isn't a drawn control.
	if not (c is Control) or (c as Control).get_global_rect().size.x <= 0.0:
		return false
	var at := (c as Control).get_global_rect().get_center()
	var mv := InputEventMouseMotion.new()
	mv.position = at
	mv.global_position = at
	root.push_input(mv)
	for down in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_LEFT
		ev.pressed = down
		ev.position = at
		ev.global_position = at
		root.push_input(ev)
	return true


func shown_lines(board) -> Array:
	return (board.find_child("Lines", true, false) as Control).get_children().map(func(l): return (l as Label).text)


func chip_texts(board) -> Array:
	return (board.find_child("Gives", true, false) as Control).get_children().map(func(b): return (b as Button).text)


func _init() -> void:
	root.size = Vector2i(1024, 768)  # the hosts' size: a real click lands on a page drawn inside the window
	_test_lines()
	_test_tithes()
	_test_spent()
	_test_e157_lines()
	_test_chips()
	_test_receipts()
	await _test_page()
	await _test_gives()
	await _test_no_e_hint()
	_test_glyphs()
	_finish()


func _finish() -> void:
	if bad.is_empty():
		print("notice_board: ok (both readings, last night, the granary, a spent line, nothing without a chest, floats; your " +
				"tithes this year against the engine's over four days and across a year's turn; the reading line; the slot, " +
				"no focus, × clicked, Esc alone its key, one page sound, the view's reading, glyphs; E157: the spend line's parts " +
				"above zero in order, gifts, never a time; the float; the granary's reading line; the kept reading; the give chips " +
				"by offer, purse and granary; the receipt's words; the chips clicked for real saying (what, count), no number a key, " +
				"no ctl, the foot, Esc; E156's page unchanged; P2-2: no word on the page or in its source names E or a number key)")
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


func _test_spent() -> void:
	# Engine 157: view.chest.last_day as the spend line, the parts above zero in the board's order
	check(said([Board.spent_line_for(LAST)]) == [SPENT], "the spend line: %s" % Board.spent_line_for(LAST))
	check(Board.spent_line_for({}) == "" and Board.spent_line_for({"day": 3}) == "" and Board.spent_line_for(ZERO) == "",
			"no last_day, or nothing above zero in it: '%s'" % Board.spent_line_for(ZERO))
	var alone := [
		[{"tithed": 41}, "Yesterday the chest: took 41 in tithes"],
		[{"watch": 30}, "Yesterday the chest: paid the watch 30"],
		[{"granary": {"food": 12, "coin": 36}}, "Yesterday the chest: bought 12 food for the granary (36)"],
		[{"granary": {"food": 4, "coin": 0}}, "Yesterday the chest: put 4 food in the granary"],
		[{"granary": {"food": 0, "coin": 9}}, "Yesterday the chest: spent 9 on the granary"],
		[{"alms": {"coin": 3, "food": 0}}, "Yesterday the chest: alms 3"],
		[{"alms": {"coin": 0, "food": 2}}, "Yesterday the chest: alms 2 food"],
		[{"alms": {"coin": 3, "food": 2}}, "Yesterday the chest: alms 3 coin and 2 food"],
		[{"upkeep": 58}, "Yesterday the chest: upkeep 58"],
		[{"gifts": {"coin": 5, "food": 0}}, "Yesterday the chest: gifts 5 coin"],
		[{"gifts": {"coin": 0, "food": 1}}, "Yesterday the chest: gifts 1 food"],
		[{"gifts": {"coin": 5, "food": 1}}, "Yesterday the chest: gifts 5 coin and 1 food"],
	]
	for c in alone:
		var last: Dictionary = ZERO.duplicate(true)
		last.merge(c[0], true)
		check(said([Board.spent_line_for(last)]) == [c[1]], "%s alone: '%s'" % [c[0], Board.spent_line_for(last)])
	# the whole day, gifts and food alms too, in order
	var full: Dictionary = LAST.duplicate(true)
	full["alms"] = {"coin": 3, "food": 2}
	full["gifts"] = {"coin": 5, "food": 1}
	check(said([Board.spent_line_for(full)]) == ["Yesterday the chest: took 41 in tithes · paid the watch 30 · bought 12 food for the "
			+ "granary (36) · alms 3 coin and 2 food · upkeep 58 · gifts 5 coin and 1 food"], "the whole day: %s" % Board.spent_line_for(full))
	# JSON's floats; parts that aren't counts (a string, below zero, null, a bare number where a pair is due) are left out
	check(Board.spent_line_for({"tithed": 41.0, "watch": 30.0, "granary": {"food": 12.0, "coin": 36.0}, "alms": {"coin": 3.0},
			"upkeep": 58.0}) == SPENT, "JSON's floats")
	check(Board.spent_line_for({"tithed": "41", "watch": -30, "granary": 12, "alms": 3, "upkeep": null, "gifts": [5]}) == ""
			and Board.spent_line_for({"tithed": -1, "watch": 2}) == "Yesterday the chest: paid the watch 2", "parts that aren't counts")
	# never a time of day (C11: the watch is paid through the day, not at 23:50)
	for w in words:
		var s := str(w)
		if s.begins_with("Yesterday the chest: "):
			var rest := s.trim_prefix("Yesterday the chest: ")
			check(not ":" in rest and not "23:50" in s and not " at " in s and not "dusk" in s, "a time of day in '%s'" % s)


func _test_e157_lines() -> void:
	# Engine 157's view.chest (G6): the float kept, the granary, the spend line from last_day
	var chest := {"coin": 312, "tithe_last": 41, "float": 60, "granary": {"food": 54, "target": 66}, "last_day": LAST}
	check(said(Board.lines_for(chest, 23)) == ["Village chest: 312 coin", "Float kept: 60 coin", "Tithes last night: 41 coin",
			"Granary: 54 of 66 food", "Your tithes this year: 23 coin", SPENT], "E157's board: %s" % [Board.lines_for(chest, 23)])
	# a spent line given stands in for last_day's; a blank one doesn't
	check(Board.lines_for(chest, 23, "Spent at dusk: 58 coin on the well")[-1] == "Spent at dusk: 58 coin on the well"
			and Board.lines_for(chest, 23, "Spent at dusk: 58 coin on the well").count(SPENT) == 0
			and Board.lines_for(chest, 23, "   ")[-1] == SPENT, "a spent line given")
	# each only when sent: a float of 0 is said (the chest keeps nothing back), one that isn't a count isn't
	check(said(Board.lines_for({"coin": 5, "float": 0}, -1)) == ["Village chest: 5 coin", "Float kept: 0 coin"]
			and Board.lines_for({"coin": 5, "float": "60"}, -1) == ["Village chest: 5 coin"]
			and Board.lines_for({"coin": 5, "float": -1}, -1) == ["Village chest: 5 coin"]
			and Board.lines_for({"coin": 5, "float": 60.0}, -1) == ["Village chest: 5 coin", "Float kept: 60 coin"], "the float")
	check(Board.lines_for({"coin": 5, "last_day": ZERO}, -1) == ["Village chest: 5 coin"]
			and Board.lines_for({"coin": 5, "last_day": "41"}, -1) == ["Village chest: 5 coin"], "a last_day with nothing in it")
	# Engine 157 never puts the chest in view.civic (G8): the 01 §5.4 reading is read as PR #299 read it
	check(Board.lines_for({"chest": 263, "float": 60, "last_day": LAST}, -1) == ["Village chest: 263 coin"], "the 01 §5.4 reading")
	# Engine 156's view.chest {coin, tithe_last}: PR #299's board, line for line
	check(Board.lines_for({"coin": 312, "tithe_last": 41}, 23) == ["Village chest: 312 coin", "Tithes last night: 41 coin",
			"Your tithes this year: 23 coin"] and Board.lines_for({"coin": 312}, -1) == ["Village chest: 312 coin"], "E156's board")
	# the Journal's reading line with the reading's granary; Engine 156's without one
	check(said([Board.reading_line(312, PD + 84, PD, {"food": 54, "target": 66})]) == ["Chest 312 coin · granary 54/66 · read Day 2, 14:00"],
			"the reading with its granary: %s" % Board.reading_line(312, PD + 84, PD, {"food": 54, "target": 66}))
	check(said([Board.reading_line(312, PD + 84, PD, {"food": 54})]) == ["Chest 312 coin · granary 54 food · read Day 2, 14:00"]
			and Board.reading_line(312, PD + 84, PD, {"food": 54, "target": 0}) == "Chest 312 coin · granary 54 food · read Day 2, 14:00"
			and Board.reading_line(0, PD + 84, PD, {"food": 0, "target": 66}) == "Chest 0 coin · granary 0/66 · read Day 2, 14:00",
			"a granary without its target, an empty one")
	for g in [{}, {"target": 66}, {"food": "54"}, {"food": -2, "target": 66}]:
		check(Board.reading_line(312, PD + 84, PD, g) == "Chest 312 coin · read Day 2, 14:00", "no granary %s: %s" % [g, Board.reading_line(312, PD + 84, PD, g)])
	check(Board.reading_line(312, PD + 84) == "Chest 312 coin · read Day 2, 14:00" and Board.reading_line(-1, 5, PD, {"food": 4}) == ""
			and Board.reading_line(4, -1, PD, {"food": 4}) == "", "E156's reading line")
	# the reading kept once read: Engine 156's chest_read shape, Engine 157's fields beside it
	check(Board.reading_of({"coin": 312, "tithe_last": 41}, 500) == {"chest": 312, "tick": 500}, "E156's kept reading: %s" % [Board.reading_of({"coin": 312, "tithe_last": 41}, 500)])
	check(Board.reading_of(chest, 700) == {"chest": 312, "tick": 700, "granary": {"food": 54, "target": 66}, "float": 60, "last_day": LAST},
			"E157's kept reading: %s" % [Board.reading_of(chest, 700)])
	check(Board.reading_of({"chest": 263, "float": 60, "last_day": LAST, "granary": {"food": 66, "target": 66}})
			== {"chest": 263, "tick": -1, "granary": {"food": 66, "target": 66}} and Board.reading_of({"tithe_last": 3}, 5).is_empty(),
			"the 01 §5.4 reading kept, no chest kept")
	var kept := Board.reading_of(chest, 700)
	kept["last_day"]["watch"] = 0
	check(int(chest["last_day"]["watch"]) == 30, "the kept reading shares its last_day with the view's")


func _test_chips() -> void:
	# Engine 157 at the plaza (view.offer.give_chest): coin chips by the purse, the food chip by the granary and food
	var v := {"tick": 700, "place": "plaza", "coin": 12, "food": 2, "chest": {"coin": 312, "granary": {"food": 54, "target": 66}},
			"offer": {"give_chest": [], "hail": []}}
	var chips := Board.give_chips(v)
	check(chips.map(func(c): return [c["label"], c["what"], c["count"], Board.chip_name(c)]) == [["Give 1 coin", "coin", 1, "GiveCoin1"],
			["Give 5 coin", "coin", 5, "GiveCoin5"], ["Give 10 coin", "coin", 10, "GiveCoin10"], ["Give 1 food to the granary", "food", 1, "GiveFood1"]]
			and chips.all(func(c): return not (c as Dictionary).has("key")), "the chips: %s" % [chips])
	said(chips.map(func(c): return c["label"]))
	var by_coin := {0: [], 1: [1], 4: [1], 5: [1, 5], 9: [1, 5], 10: [1, 5, 10], 250: [1, 5, 10]}
	for coin in by_coin:
		var w := v.duplicate(true)
		w["coin"] = coin
		w["food"] = 0
		check(Board.give_chips(w).map(func(c): return int(c["count"])) == by_coin[coin], "%d coin: %s" % [coin, Board.give_chips(w)])
	var f := v.duplicate(true)
	f["coin"] = 10.0
	f["food"] = 1.0
	check(Board.give_chips(f).size() == 4, "JSON's floats")
	f["coin"] = "12"
	check(Board.give_chips(f).map(func(c): return c["what"]) == ["food"], "a purse that isn't a count: %s" % [Board.give_chips(f)])
	# the food chip: only where view.chest keeps a granary, and only with food in hand
	var nf := v.duplicate(true)
	nf["food"] = 0
	check(not Board.give_chips(nf).any(func(c): return c["what"] == "food"), "a food chip with no food")
	var ng := v.duplicate(true)
	(ng["chest"] as Dictionary).erase("granary")
	ng["civic"] = {"day_of_year": 3, "granary": {"food": 5, "target": 66}}
	check(Board.give_chips(ng).map(func(c): return c["what"]) == ["coin", "coin", "coin"], "a food chip without view.chest.granary")
	# no offer, no chips: Engine 156 (other offers), the offer absent or null, no purse and no food
	var e156 := {"tick": 700, "place": "plaza", "coin": 25, "food": 3, "chest": {"coin": 312, "tithe_last": 41}, "offer": {"hail": [3], "offer": [3]}}
	check(Board.give_chips(e156).is_empty() and not Board.offered(e156) and Board.give_chips({}).is_empty()
			and Board.give_chips({"coin": 25, "food": 3, "chest": {"coin": 4, "granary": {"food": 1}}, "offer": {"give_chest": null}}).is_empty()
			and Board.give_chips({"coin": 25, "offer": []}).is_empty(), "chips without the offer")
	var broke := v.duplicate(true)
	broke["coin"] = 0
	broke["food"] = 0
	check(Board.offered(broke) and Board.give_chips(broke).is_empty(), "the offer and nothing to give: %s" % [Board.give_chips(broke)])
	# the keys line: Esc's alone with no chips; with chips up, that they are clicked (no number is a key, 2026-12-20)
	var ff := v.duplicate(true)
	ff["coin"] = 0
	var hints := [[[], "Esc to close"], [chips, "Click to give · Esc to close"],
			[chips.slice(0, 2), "Click to give · Esc to close"], [chips.slice(0, 1), "Click to give · Esc to close"],
			[Board.give_chips(ff), "Click to give · Esc to close"]]
	for h in hints:
		check(said([Board.hint_for(h[0])]) == [h[1]], "the keys line: %s" % Board.hint_for(h[0]))
	check(Board.hint_for([]) == Board.HINT and Board.hint_for(chips) == Board.GIVE_HINT and not "1" in Board.GIVE_HINT,
			"hint_for: '%s' / '%s'" % [Board.hint_for([]), Board.hint_for(chips)])


func _test_receipts() -> void:
	var ok := func(what: String, count) -> Dictionary:
		return {"id": 900, "tick": 700, "kind": "receipt", "origin": "rule", "actor": 0, "parents": [899, 898],
				"data": {"action": "give_chest", "ok": true, "why": "gave to the village", "what": what, "count": count}}
	var no := func(why: String) -> Dictionary:
		return {"id": 901, "tick": 701, "kind": "receipt", "origin": "rule", "actor": 0, "parents": [897],
				"data": {"action": "give_chest", "ok": false, "why": why}}
	check(said([Board.receipt_line(ok.call("coin", 5))]) == ["You gave 5 coin to the village chest."]
			and said([Board.receipt_line(ok.call("coin", 1))]) == ["You gave 1 coin to the village chest."]
			and said([Board.receipt_line(ok.call("food", 1))]) == ["You gave 1 food to the granary."]
			and Board.receipt_line(ok.call("food", 2)) == "You gave 2 food to the granary."
			and Board.receipt_line(ok.call("coin", 10.0)) == "You gave 10 coin to the village chest.", "a gift's words")
	var refusals := {"not offered": "The village isn't taking gifts now.", "not at plaza": "You're no longer at the plaza.",
			"no coin to give": "You don't have enough coin for that gift.", "no food to give": "You don't have enough food for that gift.",
			"busy": "The gift didn't go through.", "": "The gift didn't go through."}
	for why in refusals:
		check(said([Board.receipt_line(no.call(why))]) == [refusals[why]], "'%s': %s" % [why, Board.receipt_line(no.call(why))])
	# its data alone; Wave D's G5 shape ({coin|food, chest|store}); a gift naming neither
	check(Board.receipt_line({"action": "give_chest", "ok": true, "what": "food", "count": 1}) == "You gave 1 food to the granary."
			and Board.receipt_line({"data": {"action": "give_chest", "ok": true, "why": "gave", "coin": 5, "chest": 317}}) == "You gave 5 coin to the village chest."
			and Board.receipt_line({"data": {"action": "give_chest", "ok": true, "why": "gave", "food": 1, "store": 55}}) == "You gave 1 food to the granary."
			and said([Board.receipt_line({"data": {"action": "give_chest", "ok": true}})]) == ["You gave a gift to the village."], "other shapes")
	# any other receipt or event: no words
	check(Board.receipt_line({"data": {"action": "give_coin", "ok": true, "why": "gave", "to": 2, "coin": 3}}) == ""
			and Board.receipt_line({"data": {"action": "buy_at_stall", "ok": false, "why": "no coin"}}) == ""
			and Board.receipt_line({"kind": "chest_gift", "data": {"coin": 5, "chest": 317}}) == "" and Board.receipt_line({}) == "",
			"another receipt's words")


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
	# keys: another key is the map's (E too: 2026-12-20, Esc is the page's only key); Esc puts it away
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
	check(not board.key(e_key) and board.is_open(), "E put the page away")
	check(board.key(esc) and not board.is_open(), "Esc after E")
	board.open({"coin": 5}, 0)
	await process_frame
	await process_frame
	check(click(board.find_child("Close", true, false)), "the × chip isn't drawn")
	await process_frame
	check(not board.is_open(), "a real click on the × chip")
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


func _test_gives() -> void:
	var host := Control.new()
	host.size = Vector2(1024, 768)
	root.add_child(host)
	var board := Board.new()
	var sfx := FakeSfx.new()
	board.sfx = sfx
	var gave := []
	board.give.connect(func(what: String, count: int): gave.append([what, count]))
	host.add_child(board)
	await process_frame
	# the board holds no ctl: a chip only says what was chosen, and `give` is the only way anything leaves it
	check(not board.get_property_list().any(func(p): return str(p["name"]) == "ctl"), "the board holds a ctl")
	# Engine 156 at the plaza: no offer, so no chips, 1 to 4 are the map's and the keys line is PR #299's
	var e156 := {"tick": 500, "place": "plaza", "coin": 25, "food": 3, "chest": {"coin": 312, "tithe_last": 41}, "offer": {"hail": [3]}}
	check(board.open(Board.civic_of(e156), 23, "", e156) and board.chips_now().is_empty(), "E156: the board with chips")
	await process_frame
	await process_frame
	var gives := board.find_child("Gives", true, false) as Control
	var hint := board.find_child("Hint", true, false) as Label
	check(not gives.visible and gives.get_child_count() == 0 and hint.text == Board.HINT and hint.autowrap_mode == TextServer.AUTOWRAP_OFF,
			"E156's page: chips %s, keys '%s'" % [gives.visible, hint.text])
	check(shown_lines(board) == ["Village chest: 312 coin", "Tithes last night: 41 coin", "Your tithes this year: 23 coin"], "E156's lines: %s" % [shown_lines(board)])
	for k in [KEY_1, KEY_2, KEY_3, KEY_4]:
		check(not board.key(key_ev(k)) and not board.key(key_ev(k, true)) and board.is_open(), "E156: key %d taken by the board" % (k - KEY_0))
	check(gave.is_empty() and board.last_read() == {"chest": 312, "tick": 500}, "E156: %s, kept %s" % [gave, board.last_read()])
	var e156_h := board.get_rect().size.y
	# Engine 157 at the plaza, 12 coin and 2 food in hand: the chips, under the lines
	var v := {"tick": 700, "place": "plaza", "coin": 12, "food": 2, "offer": {"give_chest": []},
			"chest": {"coin": 312, "tithe_last": 41, "float": 60, "granary": {"food": 54, "target": 66}, "last_day": LAST}}
	board.take_view(v, 23)
	await process_frame
	await process_frame
	check(chip_texts(board) == ["Give 1 coin", "Give 5 coin", "Give 10 coin", "Give 1 food to the granary"] and gives.visible
			and gives.get_children().map(func(b): return str(b.name)) == ["GiveCoin1", "GiveCoin5", "GiveCoin10", "GiveFood1"],
			"the chips: %s, named %s, shown %s" % [chip_texts(board), gives.get_children().map(func(b): return str(b.name)), gives.visible])
	# no number is a key (2026-12-20, a Stardew shop): the chips are clicked, 1 to 4 pass through to the map (never a
	# typed line's digits), and no tooltip or keys line names a key but Esc
	check(board.get("digit_keys") == null and hint.text == Board.GIVE_HINT and hint.autowrap_mode == TextServer.AUTOWRAP_OFF,
			"the board's keys: digit_keys %s, '%s'" % [board.get("digit_keys"), hint.text])
	for b in gives.get_children():
		for tag in ["(1)", "(2)", "(3)", "(4)", "Shift", "key"]:
			check(not (b as Button).tooltip_text.contains(tag), "a chip's tooltip names a key: %s" % (b as Button).tooltip_text)
	for k in [KEY_1, KEY_2, KEY_3, KEY_4]:
		check(not board.key(key_ev(k)) and not board.key(key_ev(k, true)) and board.is_open(),
				"key %d taken by the board" % (k - KEY_0))
	check(gave.is_empty(), "a key gave %s" % [gave])
	check(click(board.find_child("GiveCoin5", true, false)), "the 5 coin chip isn't drawn")
	await process_frame
	check(gave == [["coin", 5]] and board.is_open(), "a real click on the 5 coin chip gave %s" % [gave])
	gave.clear()
	board.take_view(v, 23)
	await process_frame
	check(shown_lines(board) == ["Village chest: 312 coin", "Float kept: 60 coin", "Tithes last night: 41 coin", "Granary: 54 of 66 food",
			"Your tithes this year: 23 coin", SPENT], "E157's lines: %s" % [shown_lines(board)])
	check(hint.text == "Click to give · Esc to close", "the keys line: %s" % hint.text)
	words.append_array(chip_texts(board) + [hint.text] + gives.get_children().map(func(b): return (b as Button).tooltip_text))
	for c in [board] + board.find_children("*", "Control", true, false):
		check(c.focus_mode == Control.FOCUS_NONE, "%s takes the keys" % c.name)
	for b in gives.get_children():
		check((b as Button).mouse_filter == Control.MOUSE_FILTER_STOP and not (b as Button).disabled, "%s takes no click" % b.name)
	var r := board.get_rect()
	check(is_equal_approx(r.size.x, ConvoStage.width_for(1024.0)) and is_equal_approx(r.end.x, 1024.0 - Board.RIGHT)
			and r.size.y > e156_h and r.end.y < 768.0 - 60.0, "the page with its chips: %s (E156's height %s)" % [r, e156_h])
	# each chip, clicked for real: the coin chips and the food chip, then the 5 coin chip again
	for n in ["GiveCoin1", "GiveCoin5", "GiveCoin10", "GiveFood1", "GiveCoin5"]:
		check(click(board.find_child(n, true, false)), "%s isn't drawn" % n)
		await process_frame
	check(gave == [["coin", 1], ["coin", 5], ["coin", 10], ["food", 1], ["coin", 5]] and board.is_open(), "what was given: %s" % [gave])
	check(not board.key(key_ev(KEY_1, false, true)) and gave.size() == 5, "a held key's echo gave again")
	# the same chips again: the same buttons (a press is never lost to a view's redraw)
	var ids := gives.get_children().map(func(b): return b.get_instance_id())
	board.take_view(v)
	check(gives.get_children().map(func(b): return b.get_instance_id()) == ids, "the chips rebuilt for the same view")
	# the receipt, never the press, in the foot; another receipt leaves it; a refusal in plain words
	check(board.foot_text() == "" and not (board.find_child("Foot", true, false) as Label).visible, "a foot before any receipt")
	board.take_receipt({"id": 910, "tick": 700, "kind": "receipt", "actor": 0, "parents": [909],
			"data": {"action": "give_chest", "ok": true, "why": "gave to the village", "what": "coin", "count": 5}})
	check(board.foot_text() == "You gave 5 coin to the village chest.", "the foot: %s" % board.foot_text())
	board.take_receipt({"id": 911, "tick": 701, "kind": "receipt", "actor": 0, "data": {"action": "seek", "ok": true}})
	check(board.foot_text() == "You gave 5 coin to the village chest.", "another receipt in the foot: %s" % board.foot_text())
	# 7 coin left and no food: 10 coin and the food chip go; their keys give nothing and still aren't the map's
	var less := v.duplicate(true)
	less["tick"] = 702
	less["coin"] = 7
	less["food"] = 0
	board.take_view(less)
	check(chip_texts(board) == ["Give 1 coin", "Give 5 coin"] and hint.text == "Click to give · Esc to close", "7 coin, no food: %s, '%s'"
			% [chip_texts(board), hint.text])
	check(not board.key(key_ev(KEY_3)) and not board.key(key_ev(KEY_4)) and gave.size() == 5, "a key gave: %s" % [gave])
	check(not board.key(key_ev(KEY_5)) and not board.key(key_ev(KEY_9)) and not board.key(key_ev(KEY_W)) and board.is_open(), "5, 9 or W taken")
	check(board.foot_text() == "You gave 5 coin to the village chest.", "a view put the foot away")
	board.take_receipt({"data": {"action": "give_chest", "ok": false, "why": "no coin to give"}})
	check(board.foot_text() == "You don't have enough coin for that gift.", "a refusal's foot: %s" % board.foot_text())
	# the last reading shown, with the tick of its view: what the dawn card says the next morning
	check(board.last_read() == {"chest": 312, "tick": 702, "granary": {"food": 54, "target": 66}, "float": 60, "last_day": LAST},
			"the reading kept: %s" % [board.last_read()])
	# Esc puts it away, the chips and the foot with it (E is no key of the page's); shut, 1 is the map's
	check(not board.key(key_ev(KEY_E, true)) and board.is_open(), "E put the page away")
	check(board.key(key_ev(KEY_ESCAPE)) and not board.is_open() and board.chips_now().is_empty() and board.foot_text() == "", "Esc with chips up")
	check(not board.key(key_ev(KEY_1)) and gave.size() == 5, "1 taken while shut")
	check(board.last_read()["tick"] == 702, "putting the page away forgot what was read")
	# opened again with the view: no old foot; Esc puts it away
	check(board.open(Board.civic_of(v), 23, "", v) and board.foot_text() == "" and chip_texts(board).size() == 4, "opened again")
	check(board.key(key_ev(KEY_ESCAPE)) and not board.is_open(), "Esc with chips up")
	# opened with no view (Engine 156's call): no chips until a view comes, and no tick for the reading yet
	check(board.open(Board.civic_of(v), 23) and board.chips_now().is_empty() and not gives.visible and board.last_read()["tick"] == -1
			and not board.key(key_ev(KEY_1)), "opened without a view: %s" % [board.chips_now()])
	board.take_view(v)
	check(board.chips_now().size() == 4 and gives.visible and board.last_read()["tick"] == 700, "the first view's chips")
	# a view that offers no gift any more (the purse emptied): the chips go, the keys line is PR #299's, 1 the map's
	var none := v.duplicate(true)
	(none["offer"] as Dictionary).erase("give_chest")
	board.take_view(none)
	check(board.chips_now().is_empty() and not gives.visible and hint.text == Board.HINT, "no offer, chips up")
	for k in [KEY_1, KEY_2, KEY_3, KEY_4]:
		check(not board.key(key_ev(k)) and not board.key(key_ev(k, true)), "no offer: key %d taken" % (k - KEY_0))
	# walking off the plaza: the page closes; forget() for another body
	board.take_view({"tick": 703, "place": "market", "coin": 12, "offer": {"give_chest": []}})
	check(not board.is_open() and not board.last_read().is_empty(), "left the plaza")
	board.forget()
	check(board.last_read().is_empty(), "forgot: %s" % [board.last_read()])
	check(gave.size() == 5 and sfx.played == ["page", "page", "page"], "gifts %s, sounds %s" % [gave, sfx.played])
	# Engine 156's view again: no chips, no float, no spend line, and the page back to its Engine 156 height
	check(board.open(Board.civic_of(e156), 23, "", e156) and board.chips_now().is_empty() and board.lines_now().size() == 3, "E156 after E157")
	await process_frame
	await process_frame
	check(is_equal_approx(board.get_rect().size.y, e156_h) and hint.text == Board.HINT and hint.get_line_count() == 1,
			"the page after its chips: %s, keys on %d lines (E156's height %s)" % [board.get_rect(), hint.get_line_count(), e156_h])
	host.free()


func _page_words(board) -> Array:
	## Every word the page shows or a pointer over it reads: its labels', its chips' and their tooltips.
	var out := []
	for c in [board] + board.find_children("*", "Control", true, false):
		if c is Label:
			out.append((c as Label).text)
		elif c is Button:
			out.append((c as Button).text)
		if (c as Control).tooltip_text != "":
			out.append((c as Control).tooltip_text)
	return out


func _test_no_e_hint() -> void:
	# Playtest P2-2, and 2026-12-20's Stardew shop: the clean view teaches no E and no number key, so nothing on the page
	# says one (the keys line, the × chip's tooltip, a chip's), with no chips and with chips; E is no key of the page's.
	var host := Control.new()
	host.size = Vector2(1024, 768)
	root.add_child(host)
	var board := Board.new()
	board.sfx = FakeSfx.new()
	host.add_child(board)
	await process_frame
	var v := {"tick": 700, "place": "plaza", "coin": 12, "food": 2, "offer": {"give_chest": []},
			"chest": {"coin": 312, "tithe_last": 41, "float": 60, "granary": {"food": 54, "target": 66}, "last_day": LAST}}
	var seen := []
	var keyish := RegEx.create_from_string("\\(\\d\\)|\\b\\d-\\d\\b|Shift|^\\d give")
	for step in ["no chips", "chips"]:
		var shown := board.open({"coin": 312, "tithe_last": 41}, 23) if step == "no chips" else board.open(Board.civic_of(v), 23, "", v)
		await process_frame
		await process_frame
		var said_now := _page_words(board)
		check(shown and board.is_open() and said_now.size() >= 5, "%s: the page with %s" % [step, said_now])
		check(said_now.has(Board.HINT if step == "no chips" else Board.GIVE_HINT)
				and said_now.has("Put the notice board away (Esc)"), "%s: the keys line and the × chip's tooltip in %s" % [step, said_now])
		if step != "no chips":
			check(said_now.has("Give 1 coin to the village chest"), "%s: a chip's tooltip in %s" % [step, said_now])
		for w in said_now:
			for e in ["E / ", "E or ", "(E)", "E close", "E to "]:
				check(not str(w).contains(e), "%s: '%s' says '%s'" % [step, w, e])
			check(keyish.search(str(w)) == null, "%s: '%s' names a number key" % [step, w])
		seen.append_array(said_now)
		# E is no key of the page's: Esc alone puts it away
		check(not board.key(key_ev(KEY_E, step == "chips")) and board.is_open(), "%s: E put the page away" % step)
		check(board.key(key_ev(KEY_ESCAPE)) and not board.is_open(), "%s: Esc didn't put the page away" % step)
	for w in seen:
		if str(w) != "" and not words.has(str(w)):
			words.append(str(w))
	host.free()
	# and no string in the board's source names E as a way to close it: no hint can come back unsaid by these tests
	var src := FileAccess.get_file_as_string("res://scripts/notice_board.gd")
	var re := RegEx.new()
	re.compile("\"[^\"\n]*\\bE (/|or) [^\"\n]*\"")
	check(src.length() > 1000, "notice_board.gd's source unread: %d" % src.length())
	check(re.search_all(src).is_empty(), "notice_board.gd says E: %s" % [re.search_all(src).map(func(m): return m.get_string())])


func _test_glyphs() -> void:
	check(words.size() >= 12, "words said: %d" % words.size())
	for w in words:
		var s := str(w)
		for i in s.length():
			var cp: int = s.unicode_at(i)
			if cp > 127:
				check(FONT_HAS.contains(s[i]), "%s uses U+%04X, outside test_client_glyphs' set" % [s, cp])
			check(ThemeDB.fallback_font.has_char(cp), "the fallback font lacks U+%04X in %s" % [cp, s])
