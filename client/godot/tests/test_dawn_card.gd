# Headless, no server:  godot --headless --path client/godot --script res://tests/test_dawn_card.gd
# The dawn card (dawn_card.gd; 03-client-ux-spec.md §2.5). Its lines from events shaped as the protocol sends them
# (the tithe paid at midnight, a promise due today read as promise_list words it, a line heard about you, a stall
# price moved, winter's countdown and harvest day's custom, yesterday's tasks; at most five, the stall's dropped
# first). Then four village days as the engine ran them (tests/fixtures/days.json, make_days_fixture.py): fed
# message by message, a card comes up on the first awake view of each new day and never on the arrival's, each
# card's tithe line names the engine's own tithe and cites its event, and harvest day's custom names the order
# the engine wrote. Then the card itself: the deck's slot, nothing that takes the keys, the pointer through all
# but its × chip, its fade in, its 7 s, an act or a step or the chip putting it away, waiting under an ask, a day
# never carded twice, the lines fitted above MAX_BOTTOM, one soft "page" and every word in the font's glyphs.
extends SceneTree

const Dawn := preload("res://scripts/dawn_card.gd")
const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const PD := 144
const ME := 0
const NAMES := {0: "Bane Deka", 1: "Ari Tane", 2: "Ande Moss", 3: "Ismi Anan"}
const YEAR := {"yields": [4, 4, 4, 4, 5, 0, 0], "prices": [3, 4, 5, 6]}

var bad := []
var words := []
var clock := 100.0
var opened_days := []
var closed_why := []


class FakeSfx:
	var played := []

	func play(n: String) -> void:
		played.append(n)


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func texts(lines: Array) -> Array:
	var out := []
	for l in lines:
		out.append(str(l["text"]))
		if not words.has(str(l["text"])):
			words.append(str(l["text"]))
	return out


func keys(lines: Array) -> Array:
	return lines.map(func(l): return str(l["key"]))


func ev(id: int, tick: int, kind: String, actor, data: Dictionary) -> Dictionary:
	return {"id": id, "tick": tick, "kind": kind, "origin": "rule", "actor": actor, "data": data, "parents": []}


func _init() -> void:
	_test_tithe()
	_test_due()
	_test_heard()
	_test_stall()
	_test_winter()
	_test_yesterday_and_five()
	_test_engine_days()
	await _test_card()
	await _test_fit()
	_test_glyphs()
	_finish()


func _finish() -> void:
	if bad.is_empty():
		print("dawn_card: ok (tithe, due, heard, stall, winter and harvest's custom, yesterday, five at most; four engine " +
				"days carded at their first awake views with the engine's tithes and order; the slot, no focus, the pointer " +
				"through, fade, 7 s, act, step, ×, the ask, once a day, the fit, one page sound, glyphs)")
	else:
		for x in bad.slice(0, 40):
			printerr("FAIL: ", x)
		if bad.size() > 40:
			printerr("... and %d more" % (bad.size() - 40))
	quit(0 if bad.is_empty() else 1)


# ---------------------------------------------------------------- the lines

func _test_tithe() -> void:
	var day := 2
	var evs := [ev(500, PD, "tithe", ME, {"coin": 5}), ev(900, 2 * PD, "tithe", ME, {"coin": 7}),
			ev(900, 2 * PD, "tithe", ME, {"coin": 7}), ev(901, 2 * PD, "tithe", 1, {"coin": 4}),
			ev(902, 2 * PD + 3, "receipt", ME, {"action": "seek", "ok": true})]
	var lines := Dawn.lines_for(day, evs, ME, NAMES, [], {}, {})
	check(texts(lines) == ["Overnight you paid 7 coin to the village chest."] and int(lines[0]["event"]) == 900,
			"the tithe: %s" % [lines])
	check(texts(Dawn.lines_for(1, evs, ME, NAMES, [], {}, {})) == ["Overnight you paid 5 coin to the village chest."],
			"the day before's tithe")
	check(Dawn.lines_for(3, evs, ME, NAMES, [], {}, {}).is_empty() and Dawn.lines_for(2, [], ME, NAMES, [], {}, {}).is_empty()
			and Dawn.lines_for(2, [ev(903, 2 * PD, "tithe", ME, {"coin": 0})], ME, NAMES, [], {}, {}).is_empty(), "no tithe, no line")
	check(Dawn.title_for(2) == "Dawn · Day 3", "the title: %s" % Dawn.title_for(2))
	words.append(Dawn.title_for(2))


func _test_due() -> void:
	var day := 2
	var noon := day * PD + 72
	var dusk := day * PD + 108
	var contract := ev(800, PD + 60, "contract", 1, {"parties": [ME, 1], "with": 1, "clauses": [
			{"by": ME, "to": 1, "kind": "hand", "what": {"food": 2}, "due": dusk, "state": "open"},
			{"by": 1, "to": ME, "kind": "hand", "what": {"coin": 3}, "due": noon, "state": "open"}]})
	var lines := Dawn.lines_for(day, [contract], ME, NAMES, [], {}, {})
	check(texts(lines) == ["Due today: Ari owes you 3 coin by noon · 1 more."], "due, read off the events: %s" % [texts(lines)])
	# past noon, only the dusk clause is still to come; and once the noon clause is kept, it is no longer due
	check(texts(Dawn.lines_for(day, [contract], ME, NAMES, [], {}, {}, {}, {"tick": noon + 1})) == ["Due today: 2 food to Ari by dusk."],
			"past noon: %s" % [texts(Dawn.lines_for(day, [contract], ME, NAMES, [], {}, {}, {}, {"tick": noon + 1}))])
	var kept := ev(810, PD + 100, "kept", 1, {"contract": 800, "clause": 1, "to": ME, "gives": {"coin": 3}})
	check(texts(Dawn.lines_for(day, [contract, kept], ME, NAMES, [], {}, {})) == ["Due today: 2 food to Ari by dusk."],
			"a kept clause isn't due")
	check(Dawn.lines_for(day - 1, [contract], ME, NAMES, [], {}, {}).is_empty() and Dawn.lines_for(day + 1, [contract], ME, NAMES, [], {}, {}).is_empty(),
			"due another day: no line")
	# promises given (the book's clauses) are read instead of the events; a meeting says its place and hour
	var visit := {"by": ME, "to": 3, "kind": "come", "what": {}, "due": noon, "at": noon, "place": "plaza", "time": "noon", "state": "open"}
	check(texts(Dawn.lines_for(day, [contract], ME, NAMES, [visit], {}, {})) == ["Due today: a visit to Ismi at the plaza at noon."],
			"a visit: %s" % [texts(Dawn.lines_for(day, [contract], ME, NAMES, [visit], {}, {}))])
	var theirs := {"by": 2, "to": ME, "kind": "hand", "what": {"food": 1, "coin": 2}, "due": dusk, "state": "open"}
	var neither := {"by": 1, "to": 2, "kind": "hand", "what": {"food": 1}, "due": noon, "state": "open"}
	var done := {"by": ME, "to": 1, "kind": "hand", "what": {"food": 1}, "due": noon, "state": "done"}
	check(texts(Dawn.lines_for(day, [], ME, NAMES, [theirs, neither, done], {}, {})) == ["Due today: Ande owes you 1 food and 2 coin by dusk."],
			"theirs, not another's, not one done: %s" % [texts(Dawn.lines_for(day, [], ME, NAMES, [theirs, neither, done], {}, {}))])
	# at one hour, your own word first
	var mine_dusk := {"by": ME, "to": 2, "kind": "hand", "what": {"coin": 4}, "due": dusk, "state": "open"}
	check(texts(Dawn.lines_for(day, [], ME, NAMES, [theirs, mine_dusk], {}, {})) == ["Due today: 4 coin to Ande by dusk · 1 more."],
			"your word first at one hour")
	check(int(Dawn.lines_for(day, [contract], ME, NAMES, [], {}, {})[0].get("event", -1)) == -1, "a due line cites no one event")


func _test_heard() -> void:
	var day := 2
	var yesterday := PD + 106
	var evs := [ev(600, 60, "voiced", 2, {"to": 1, "says": "Bane Deka is old news.", "turn": "pass"}),
			ev(700, yesterday, "voiced", 2, {"to": 1, "says": "Bane Deka kept their word to me.", "turn": "pass"})]
	check(texts(Dawn.lines_for(day, evs, ME, NAMES, [], {}, {})) == ["Heard: Ande said “Bane Deka kept their word to me.”"]
			and int(Dawn.lines_for(day, evs, ME, NAMES, [], {}, {})[0]["event"]) == 700, "heard yesterday: %s" % [texts(Dawn.lines_for(day, evs, ME, NAMES, [], {}, {}))])
	# the latest that names you wins; not said apart, not your own, not another's name, not a name inside a word
	var more := evs + [ev(720, 2 * PD + 10, "voiced", 3, {"to": 1, "says": "bane gave me bread", "turn": "heard"}),
			ev(730, 2 * PD + 20, "voiced", 2, {"to": 1, "says": "Bane broke their word", "apart": true}),
			ev(731, 2 * PD + 21, "voiced", ME, {"to": 1, "says": "I am Bane Deka", "turn": "pass"}),
			ev(732, 2 * PD + 22, "voiced", 1, {"to": 2, "says": "Ari is kind", "turn": "pass"}),
			ev(733, 2 * PD + 23, "voiced", 1, {"to": 2, "says": "Banes and Debanes", "turn": "pass"})]
	check(texts(Dawn.lines_for(day, more, ME, NAMES, [], {}, {})) == ["Heard: Ismi said “bane gave me bread”"],
			"the latest heard: %s" % [texts(Dawn.lines_for(day, more, ME, NAMES, [], {}, {}))])
	# a first name someone else shares isn't you
	var two_banes := NAMES.duplicate()
	two_banes[4] = "Bane Oru"
	check(texts(Dawn.lines_for(day, more, ME, two_banes, [], {}, {})) == ["Heard: Ande said “Bane Deka kept their word to me.”"],
			"a shared first name: %s" % [texts(Dawn.lines_for(day, more, ME, two_banes, [], {}, {}))])
	# a talk overheard in which someone took up that you are a thief; and a long line, clipped
	var thief := more + [ev(740, 2 * PD + 30, "talk", 1, {"with": 2, "place": "plaza", "gossip": [[2, "thief:0"]]})]
	check(texts(Dawn.lines_for(day, thief, ME, NAMES, [], {}, {})) == ["Heard: Ande was told you are a thief."], "gossip about you")
	var other_thief := more + [ev(741, 2 * PD + 31, "talk", 1, {"with": 2, "place": "plaza", "gossip": [[2, "thief:3"]]})]
	check(texts(Dawn.lines_for(day, other_thief, ME, NAMES, [], {}, {})) == ["Heard: Ismi said “bane gave me bread”"], "gossip about another")
	var long := [ev(750, 2 * PD + 40, "voiced", 2, {"to": 1, "says": "Bane Deka " + "carried the wood the whole way up the hill and back again ".repeat(3)})]
	var l: String = texts(Dawn.lines_for(day, long, ME, NAMES, [], {}, {}))[0]
	check(l.begins_with("Heard: Ande said “Bane Deka carried") and l.ends_with("…”") and l.length() <= Dawn.LINE_MAX, "a long line: %s" % l)
	check(Dawn.lines_for(day, [ev(760, 3 * PD + 1, "voiced", 2, {"to": 1, "says": "Bane Deka"})], ME, NAMES, [], {}, {}, {}, {"tick": 2 * PD + 50}).is_empty(),
			"not what is yet to be said")


func _test_stall() -> void:
	var tbl := GoodsTable.from_welcome({"world": {"goods": [{"id": "axe", "label": "axe", "plural": "axes", "price": 3},
			{"id": "rope", "label": "rope", "plural": "ropes", "price": 2}, {"id": "remedy", "label": "remedy", "plural": "remedies", "price": 5}]}})
	var was := {"axe": 3, "rope": 2, "remedy": 5}
	var one := Dawn.lines_for(2, [], ME, NAMES, [], {"was": was, "now": {"axe": 4, "rope": 2, "remedy": 5}}, {}, {}, {"tbl": tbl})
	check(texts(one) == ["Stall: axes now 4 coin."], "a price moved: %s" % [texts(one)])
	var three := Dawn.lines_for(2, [], ME, NAMES, [], {"was": was, "now": {"axe": 4, "rope": 3, "remedy": 6}}, {}, {}, {"tbl": tbl})
	check(texts(three) == ["Stall: axes now 4 coin, ropes 3 coin · 1 more."], "three moved: %s" % [texts(three)])
	check(Dawn.lines_for(2, [], ME, NAMES, [], {"was": {}, "now": was}, {}, {}, {"tbl": tbl}).is_empty()
			and Dawn.lines_for(2, [], ME, NAMES, [], {"was": was, "now": was}, {}, {}, {"tbl": tbl}).is_empty()
			and Dawn.lines_for(2, [], ME, NAMES, [], {"now": was}, {}, {}, {"tbl": tbl}).is_empty(), "nothing moved, or nothing to compare")


func _test_winter() -> void:
	var fam := [{"id": 1, "name": "Ari Tane", "role": "farmer"}, {"id": 2, "name": "Ande Moss", "role": "trader"}]
	var want := {3: ["Winter in 2 days."], 4: ["Harvest day · winter tomorrow."], 5: ["Winter · 2 days left."], 6: ["Winter · last day."]}
	for day in 14:
		var got := texts(Dawn.lines_for(day, [], ME, NAMES, [], {}, YEAR))
		check(got == want.get(day % 7, []), "Day %d's winter line: %s" % [day + 1, got])
	var ctx := {"family": fam, "food": 4, "me_role": "farmer"}
	check(texts(Dawn.lines_for(4, [], ME, NAMES, [], {}, YEAR, {}, ctx)) == ["Harvest day · neighbours lay in 6 food for winter · you hold 4."],
			"harvest day's custom: %s" % [texts(Dawn.lines_for(4, [], ME, NAMES, [], {}, YEAR, {}, ctx))])
	check(texts(Dawn.lines_for(4, [], ME, NAMES, [], {}, YEAR, {}, {"family": fam, "food": 4, "me": {"id": ME, "role": "farmer"}}))
			== ["Harvest day · neighbours lay in 6 food for winter · you hold 4."], "the role from welcome.world.me")
	check(texts(Dawn.lines_for(4, [], ME, NAMES, [], {}, YEAR, {}, {"family": fam, "food": 4, "me_role": "elder"})) == ["Harvest day · winter tomorrow."],
			"an elder lays in nothing")
	check(texts(Dawn.lines_for(3, [], ME, NAMES, [], {}, YEAR, {}, ctx)) == ["Winter in 2 days."], "the custom only on harvest day")
	check(Dawn.lines_for(4, [], ME, NAMES, [], {}, {}).is_empty(), "no year, no winter line")


func _test_yesterday_and_five() -> void:
	check(texts(Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": 3, "of": 4})) == ["Yesterday: 3 of 4 tasks done."], "3 of 4")
	check(texts(Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": ["Work", "Eat"]})) == ["Yesterday: 2 tasks done."]
			and texts(Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": 1})) == ["Yesterday: 1 task done."]
			and texts(Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": 6, "of": 4})) == ["Yesterday: 4 of 4 tasks done."]
			and texts(Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": 0, "of": 3})) == ["Yesterday: 0 of 3 tasks done."]
			and Dawn.lines_for(2, [], ME, NAMES, [], {}, {}, {"done": 0}).is_empty(), "yesterday's counts")
	# all six on harvest day: five said, the stall's dropped, in their order; every cited event is one of the events
	var day := 4
	var evs := [ev(900, day * PD, "tithe", ME, {"coin": 7}),
			ev(800, PD, "contract", 1, {"parties": [ME, 1], "clauses": [{"by": ME, "to": 1, "kind": "hand", "what": {"food": 2}, "due": day * PD + 108, "state": "open"}]}),
			ev(700, day * PD + 2, "voiced", 2, {"to": 1, "says": "Bane Deka kept their word."})]
	var tbl := GoodsTable.from_welcome({"world": {"goods": [{"id": "axe", "label": "axe", "plural": "axes", "price": 3}]}})
	var lines := Dawn.lines_for(day, evs, ME, NAMES, [], {"was": {"axe": 3}, "now": {"axe": 4}}, YEAR, {"done": 3, "of": 4},
			{"tbl": tbl, "family": [{"id": 1, "role": "farmer"}], "food": 2, "me_role": "farmer"})
	check(keys(lines) == ["tithe", "due", "heard", "winter", "yesterday"], "five of six, the stall's dropped: %s" % [keys(lines)])
	check(texts(lines) == ["Overnight you paid 7 coin to the village chest.", "Due today: 2 food to Ari by dusk.",
			"Heard: Ande said “Bane Deka kept their word.”", "Harvest day · neighbours lay in 6 food for winter · you hold 2.",
			"Yesterday: 3 of 4 tasks done."], "the five: %s" % [texts(lines)])
	var ids := evs.map(func(e): return int(e["id"]))
	check(lines.all(func(l): return not l.has("event") or ids.has(int(l["event"]))), "every cited event is real")
	check(lines.all(func(l): return str(l["text"]).length() <= Dawn.LINE_MAX), "a line's length")


# ---------------------------------------------------------------- the engine's days

func _test_engine_days() -> void:
	var f := FileAccess.open("res://tests/fixtures/days.json", FileAccess.READ)
	check(f != null, "no fixture: run client/godot/tests/make_days_fixture.py")
	if f == null:
		return
	var fx: Dictionary = JSON.parse_string(f.get_as_text())
	check(int(fx["ticks_per_day"]) == PD, "the fixture's day")
	var me := int(fx["me"])
	var world: Dictionary = fx["world"]
	var names := {}
	for p in world["people"]:
		names[int(p["id"])] = str(p["name"])
	var truth: Dictionary = fx["truth"]
	var by_tick := {}
	for e in fx["events"]:
		var t := int(e["tick"])
		if not by_tick.has(t):
			by_tick[t] = []
		by_tick[t].append(e)
	# the first awake view of each day, read off the views alone, past the day's first tick
	var first_awake := {}
	for row in fx["views"]:
		var t := int(row[0])
		if int(row[2]) == 0 and t % PD != 0 and not first_awake.has(t / PD):
			first_awake[t / PD] = t
	var card := Dawn.new()
	root.add_child(card)
	card.now_fn = func(): return clock
	var v0: Array = fx["views"][0]
	card.arrive(int(v0[0]) / PD)  # the welcome's view: day 0
	var evs := []
	var shown := {}
	for row in fx["views"].slice(1):
		evs.append_array(by_tick.get(int(row[0]) - 1, []))  # a message's events, then its view
		var v := {"tick": int(row[0]), "place": row[1], "asleep": int(row[2]) == 1, "coin": int(row[3]), "food": int(row[4])}
		var day := card.take_view(v)
		if day < 0:
			continue
		var lines := Dawn.lines_for(day, evs, me, names, [], {}, world["year"], {},
				{"tick": v["tick"], "family": world["family"], "me": world["me"], "food": v["food"]})
		check(card.show_day(day, lines), "day %d's card didn't come up" % day)
		shown[day] = {"tick": v["tick"], "lines": lines, "food": v["food"]}
		clock += 60.0
		card._process(0.0)
	var days := shown.keys()
	days.sort()
	check(days == [1, 2, 3, 4], "cards for days %s, not 1 to 4 (never the arrival's)" % [days])
	for d in days:
		var got: Dictionary = shown[d]
		check(int(got["tick"]) == int(first_awake[d]), "day %d's card at view tick %d, its first awake view is %d" % [d, got["tick"], first_awake[d]])
		var paid: Dictionary = truth["tithe"][str(d)]
		var lines: Array = got["lines"]
		check(not lines.is_empty() and str(lines[0]["text"]) == "Overnight you paid %d coin to the village chest." % int(paid["coin"])
				and int(lines[0].get("event", -1)) == int(paid["event"]), "day %d's tithe: %s, the engine took %s" % [d, lines, paid])
		var want := ["tithe"]
		if d >= 3:
			want.append("winter")
		check(keys(lines) == want, "day %d's lines: %s" % [d, texts(lines)])
	var order := int(truth["stock"]["4"]["order"])
	check(texts(shown[3]["lines"])[-1] == "Winter in 2 days.", "Day 4's countdown: %s" % [texts(shown[3]["lines"])])
	check(texts(shown[4]["lines"])[-1] == "Harvest day · neighbours lay in %d food for winter · you hold %d." % [order, int(shown[4]["food"])],
			"harvest day's custom: %s, the engine ordered %d" % [texts(shown[4]["lines"]), order])
	check(card.cards.keys() == days, "the cards kept: %s" % [card.cards.keys()])
	card.free()


# ---------------------------------------------------------------- the card

func _test_card() -> void:
	var host := Control.new()
	host.size = Vector2(1024, 768)
	root.add_child(host)
	var card := Dawn.new()
	var sfx := FakeSfx.new()
	card.sfx = sfx
	card.now_fn = func(): return clock
	card.opened.connect(func(d): opened_days.append(d))
	card.closed.connect(func(d, why): closed_why.append([d, why]))
	host.add_child(card)
	await process_frame
	# nothing in it takes the keys; only the × chip takes the pointer
	var controls: Array = [card] + card.find_children("*", "Control", true, false)
	check(controls.size() >= 6, "the card's controls: %d" % controls.size())
	for c in controls:
		check(c.focus_mode == Control.FOCUS_NONE, "%s takes the keys" % c.name)
		check(c.mouse_filter == (Control.MOUSE_FILTER_STOP if c.name == "Close" else Control.MOUSE_FILTER_IGNORE),
				"%s's pointer: %d" % [c.name, c.mouse_filter])
	check(card.find_children("Close", "Button", true, false).size() == 1 and (card.find_child("Close", true, false) as Button).text == "×",
			"the × chip")
	# no card on arrival, nor before it; one for a later day, up in the deck's slot
	card.arrive(3)
	var lines := [{"key": "tithe", "text": "Overnight you paid 7 coin to the village chest.", "event": 9}, {"key": "winter", "text": "Winter in 2 days."}]
	check(not card.show_day(3, lines) and not card.show_day(2, lines) and not card.visible, "a card on the arrival day")
	check(card.take_view({"tick": 3 * PD + 50, "asleep": false}) == -1 and card.take_view({"tick": 4 * PD, "asleep": false}) == -1
			and card.take_view({"tick": 4 * PD + 1, "asleep": true}) == -1 and card.take_view({"tick": 4 * PD + 1, "asleep": false}) == 4,
			"take_view: arrival day, a day's first tick, asleep, awake")
	clock = 200.0
	check(card.show_day(4, lines) and card.visible and card.is_open() and opened_days == [4], "the card came up")
	check(sfx.played == ["page"], "the card's sound: %s" % [sfx.played])
	await process_frame
	await process_frame
	check(card.get_rect().position.is_equal_approx(Vector2(1024 - 14 - 276, 14)) and is_equal_approx(card.size.x, 276.0),
			"the deck's slot: %s" % card.get_rect())
	check((card.find_child("Title", true, false) as Label).text == "Dawn · Day 5", "the title")
	var shown := (card.find_child("Lines", true, false) as Control).get_children().map(func(l): return (l as Label).text)
	check(shown == ["Overnight you paid 7 coin to the village chest.", "Winter in 2 days."], "the lines shown: %s" % [shown])
	# its fade in, its 7 s, its fade out
	check(is_equal_approx(card.fade_alpha(), 0.0), "fades in from nothing")
	clock = 200.1
	check(is_equal_approx(card.fade_alpha(), 0.5), "half in at 0.1 s: %s" % card.fade_alpha())
	clock = 206.9
	card._process(0.0)
	check(card.is_open() and is_equal_approx(card.modulate.a, 1.0), "still up at 6.9 s")
	clock = 207.0
	card._process(0.0)
	check(card.is_open() and closed_why.is_empty(), "fading at 7 s")
	clock = 207.1
	check(is_equal_approx(card.fade_alpha(), 0.5), "half out")
	clock = 207.25
	card._process(0.0)
	check(not card.is_open() and not card.visible and closed_why == [[4, "time"]], "gone after its fade: %s" % [closed_why])
	check(not card.show_day(4, lines) and card.take_view({"tick": 4 * PD + 90, "asleep": false}) == -1, "a day carded twice")
	# an act or a step puts it away (not one under way as it came up); the × chip at once
	clock = 300.0
	card.show_day(5, lines)
	clock = 300.3
	card.dismiss("step")
	check(card.is_open() and is_equal_approx(card.fade_alpha(), 1.0), "a step in the first half second put it away")
	clock = 301.0
	card.dismiss("act")
	clock = 301.25
	card._process(0.0)
	check(not card.is_open() and closed_why[-1] == [5, "act"], "an act put it away: %s" % [closed_why])
	clock = 400.0
	card.show_day(6, lines)
	clock = 400.05
	(card.find_child("Close", true, false) as Button).pressed.emit()
	check(is_equal_approx(card.fade_alpha(), 0.25), "fade starts from current fade-in alpha: %s" % card.fade_alpha())
	clock = 400.15
	check(is_equal_approx(card.fade_alpha(), 0.125), "fade continues down smoothly: %s" % card.fade_alpha())
	clock = 400.3
	card._process(0.0)
	check(not card.is_open() and closed_why[-1] == [6, "close"], "the × chip put it away: %s" % [closed_why])
	# under an ask it waits, unseen, and the answer doesn't put it away; it comes up when the ask goes, for 7 s
	clock = 500.0
	card.set_ask_up(true)
	check(card.show_day(7, lines) and card.is_waiting() and not card.visible and not card.is_open(), "waits under an ask")
	clock = 520.0
	card.dismiss("act")
	card._process(0.0)
	check(card.is_waiting(), "the ask's answer put it away")
	card.set_ask_up(false)
	check(card.is_open() and card.visible and opened_days[-1] == 7, "up when the ask went")
	clock = 526.9
	card._process(0.0)
	check(card.is_open(), "its full time after the ask: gone at 6.9 s")
	# an ask while it is up: it steps aside, then comes back with the time it had left
	clock = 527.5
	card.set_ask_up(true)
	check(card.is_waiting() and not card.visible, "stepped aside for an ask")
	clock = 540.0
	card.set_ask_up(false)
	clock = 541.9
	card._process(0.0)
	check(card.is_open(), "back for at least 2 s")
	clock = 542.0
	card._process(0.0)
	clock = 542.25
	card._process(0.0)
	check(not card.is_open() and closed_why[-1] == [7, "time"], "gone after its time left: %s" % [closed_why])
	# no lines: no card, and the day is let go
	check(not card.show_day(8, []) and not card.show_day(8, lines) and card.take_view({"tick": 8 * PD + 9, "asleep": false}) == -1,
			"a day with nothing to say")
	check(sfx.played == ["page", "page", "page", "page", "page"], "one soft page a card (and on its return): %s" % [sfx.played])
	check(Look.contrast(Look.PARCHMENT_INK, Look.PARCHMENT) >= 7.0, "ink on the card's paper")
	host.free()


func _test_fit() -> void:
	var host := Control.new()
	host.size = Vector2(1024, 768)
	root.add_child(host)
	var card := Dawn.new()
	card.now_fn = func(): return clock
	host.add_child(card)
	card.arrive(0)
	var long := "carried the wood up the hill and back down again before the noon bell rang twice over"
	var lines := []
	for k in ["tithe", "due", "heard", "winter", "yesterday"]:
		lines.append({"key": k, "text": "%s: %s." % [k.capitalize(), long]})
	clock = 900.0
	check(card.show_day(1, lines), "the long card")
	await process_frame
	await process_frame
	var kept: Array = card.lines_now()
	check(kept.size() >= 1 and kept.size() < 5, "five long lines all kept: %d" % kept.size())
	check(keys(kept) == keys(lines).filter(func(k): return k in keys(kept)) and not ("heard" in keys(kept) and not "yesterday" in keys(kept)),
			"dropped in DROP_FIRST's order: %s" % [keys(kept)])
	check(card.get_rect().end.y <= Dawn.MAX_BOTTOM + 0.5, "the card ends at %s, below %s" % [card.get_rect().end.y, Dawn.MAX_BOTTOM])
	check(absf(card.size.y - card.card_height(kept)) <= 1.0, "measured %s, laid out %s" % [card.card_height(kept), card.size.y])
	var short := [{"key": "tithe", "text": "Overnight you paid 7 coin to the village chest."}, {"key": "due", "text": "Due today: 2 food to Ari by dusk."},
			{"key": "heard", "text": "Heard: Ande said “Bane Deka kept their word.”"}, {"key": "winter", "text": "Winter in 2 days."},
			{"key": "yesterday", "text": "Yesterday: 3 of 4 tasks done."}]
	clock = 1000.0
	card.show_day(2, short)
	await process_frame
	await process_frame
	check(card.lines_now().size() == 5 and card.get_rect().end.y <= Dawn.MAX_BOTTOM + 0.5,
			"five short lines fit: %d, ending at %s" % [card.lines_now().size(), card.get_rect().end.y])
	check(absf(card.size.y - card.card_height(short)) <= 1.0, "measured %s, laid out %s" % [card.card_height(short), card.size.y])
	host.free()


func _test_glyphs() -> void:
	check(words.size() >= 25, "words said: %d" % words.size())
	for w in words:
		var s := str(w)
		for i in s.length():
			var cp: int = s.unicode_at(i)
			if cp > 127:
				check(FONT_HAS.contains(s[i]), "%s uses U+%04X, outside test_client_glyphs' set" % [s, cp])
			check(ThemeDB.fallback_font.has_char(cp), "the fallback font lacks U+%04X in %s" % [cp, s])
