# Headless, no server:  godot --headless --path client/godot --script res://tests/test_village_map.gd
# The village map (village_map.gd; Lane 4 slice C): the meetings your promises hold (a pin each, with its hour),
# how the places fit the paper, where the edge's chevron sits, and that the map is drawn from the welcome's places
# and your own body only: its drawing never reads where anyone else stands. Wave B (03 §2.1): the almanac strip in the
# page's margin with a year (E156), none and the meadow as before without (E155).
extends SceneTree

const VillageMap := preload("res://scripts/village_map.gd")
const Almanac := preload("res://scripts/almanac.gd")
const Look := preload("res://scripts/game_look.gd")

const DAY := 144

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var places := {"plaza": {"anchor": [20, 20], "rect": [15, 15, 10, 10]}, "market": {"anchor": [40, 20], "rect": [36, 16, 8, 8]},
			"woods": {"anchor": [5, 40], "rect": [0, 35, 10, 10]}, "home_3": {"anchor": [50, 50], "rect": [47, 47, 6, 6]}}
	var now := DAY + 60  # Day 2, 10:00
	var book := {
		10: [{"by": 4, "to": 1, "kind": "come", "state": "open", "place": "woods", "at": DAY + 108, "time": "dusk", "due": 2 * DAY - 1, "what": {}},
			{"by": 1, "to": 4, "kind": "come", "state": "open", "place": "woods", "at": DAY + 108, "time": "dusk", "due": 2 * DAY - 1, "what": {}, "mine": 1}],
		11: [{"by": 5, "to": 1, "kind": "come", "state": "open", "place": "market", "at": DAY + 72, "time": "noon", "due": 2 * DAY - 1, "what": {}}],
		12: [{"by": 6, "to": 1, "kind": "come", "state": "done", "place": "plaza", "at": DAY + 70, "time": "noon", "due": 2 * DAY - 1, "what": {}}],
		13: [{"by": 7, "to": 1, "kind": "come", "state": "open", "place": "moon", "at": DAY + 70, "time": "noon", "due": 2 * DAY - 1, "what": {}}],
		14: [{"by": 1, "to": 8, "kind": "hand", "state": "open", "what": {"coin": 2}, "due": DAY + 108}],
		15: [{"by": 9, "to": 1, "kind": "come", "state": "open", "due": 2 * DAY - 1, "what": {}}],
	}
	var pins := VillageMap.meeting_pins(book, places, now)
	check(pins.map(func(p): return p["place"]) == ["market", "woods"], "the pins: %s" % [pins.map(func(p): return p["place"])])
	check(pins[0]["label"] == "Market · at noon today" and pins[0]["with"] == 5, "the market's pin: %s" % [pins[0]])
	check(pins[1]["label"] == "Woods · at dusk today" and pins[1]["anchor"] == Vector2(5, 40), "the woods' pin: %s" % [pins[1]])
	check(VillageMap.meeting_pins({}, places, now).is_empty() and VillageMap.meeting_pins(book, {}, now).is_empty(), "pins from nothing")
	check(VillageMap.title("home_3") == "Home 3" and VillageMap.title("plaza") == "Plaza", "titles")

	# slice B: what you owe soonest, on the status plate, from your own book only
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 8: "Bo Lin"}
	var owe := {20: [{"by": 1, "to": 8, "kind": "hand", "state": "open", "what": {"food": 2}, "due": DAY + 108}],
		21: [{"by": 4, "to": 1, "kind": "hand", "state": "open", "what": {"coin": 3}, "due": DAY + 100}]}
	check(VillageMap.due_line(owe, 1, names, DAY + 100) == "Due by dusk: 2 food to Bo", "the hand due: %s" % VillageMap.due_line(owe, 1, names, DAY + 100))
	check(VillageMap.due_line(owe, 1, names, DAY + 60) == "", "due line 48 ticks off: %s" % VillageMap.due_line(owe, 1, names, DAY + 60))
	check(VillageMap.due_line(owe, 1, names, DAY + 109) == "", "a due line past its time")
	check(VillageMap.due_line(owe, 4, names, DAY + 95) == "Due by 16:40: 3 coin to Mimi", "their clause, from their side: %s" % VillageMap.due_line(owe, 4, names, DAY + 95))
	check(VillageMap.due_line({}, 1, names, DAY + 100) == "", "a due line from an empty book")
	var meet := {30: [{"by": 1, "to": 4, "kind": "come", "state": "open", "place": "plaza", "at": DAY + 104, "time": "dusk", "due": 2 * DAY - 1, "what": {}, "mine": 1}],
		31: [{"by": 1, "to": 8, "kind": "hand", "state": "open", "what": {"food": 1}, "due": DAY + 108}],
		32: [{"by": 1, "to": 8, "kind": "hand", "state": "done", "what": {"food": 1}, "due": DAY + 100}]}
	check(VillageMap.due_line(meet, 1, names, DAY + 100) == "Due by 17:20: meet Ari at the plaza", "the meeting due first: %s" % VillageMap.due_line(meet, 1, names, DAY + 100))
	check(VillageMap.due_line(book, 1, names, DAY + 100) == "Due by dusk: meet Ari in the woods", "the first book's: %s" % VillageMap.due_line(book, 1, names, DAY + 100))
	# the places that pulse: a meeting within two hours, the one you stand at included
	var soon := VillageMap.pulse_pins(VillageMap.meeting_pins(book, places, DAY + 100), DAY + 100)
	check(soon.map(func(p): return p["place"]) == ["woods"], "the pulsing places: %s" % [soon.map(func(p): return p["place"])])
	check(VillageMap.pulse_pins(VillageMap.meeting_pins(book, places, DAY + 60), DAY + 60)[0]["place"] == "market"
			and VillageMap.pulse_pins(VillageMap.meeting_pins(book, places, DAY + 60), DAY + 60).size() == 1, "the market's meeting at 10:00")
	var src_pulse := FileAccess.get_file_as_string("res://scripts/village_map.gd")
	var body := src_pulse.substr(src_pulse.find("static func draw_place_pulse"))
	body = body.substr(0, body.find("\nfunc "))
	check("pulse_pins(pins, now)" in body and not "me_place:" in body.substr(body.find("for pin")) and not "continue" in body,
			"draw_place_pulse skips a pin (the place you stand at must pulse too)")

	# the places fit the paper, whole and centred
	var area := Rect2(100, 50, 600, 400)
	var f := VillageMap.fit(places, area)
	for name in places:
		var r: Array = places[name]["rect"]
		var a := VillageMap.at(f, Vector2(r[0], r[1]))
		var b := VillageMap.at(f, Vector2(r[0] + r[2], r[1] + r[3]))
		check(area.grow(0.5).has_point(a) and area.grow(0.5).has_point(b), "%s is off the paper: %s %s" % [name, a, b])

	# Wave B (03 §2.1): the almanac strip in the page's margin under the title, with a year (E156); with none (E155),
	# no strip and the meadow keeps the whole page as before
	var year := {"yields": [4, 4, 4, 4, 5, 0, 0], "prices": [3, 4, 5, 6]}
	for paper in [Rect2(150, 60, 980, 680), Rect2(24, 40, 976, 560), Rect2(0, 0, 300, 400)]:
		var whole := Rect2(paper.position + Vector2(28, 58), paper.size - Vector2(56, 86))
		check(VillageMap.strip_rect(paper, 2, null) == Rect2() and VillageMap.strip_rect(paper, 2, {}) == Rect2()
				and VillageMap.strip_rect(paper, 2, {"prices": [3]}) == Rect2(), "%s: a strip with no year" % paper)
		check(VillageMap.area_rect(paper) == whole and VillageMap.area_rect(paper, Rect2()) == whole, "%s: the meadow with no strip moved" % paper)
		var strip := VillageMap.strip_rect(paper, 2, year)
		var meadow := VillageMap.area_rect(paper, strip)
		check(paper.encloses(strip) and strip.size.y == VillageMap.STRIP_H and strip.position.y >= paper.position.y + 44.0
				and absf(strip.get_center().x - paper.get_center().x) <= 0.5 and strip.size.x >= 220.0, "the strip %s on the page %s" % [strip, paper])
		check(meadow.position.y >= strip.end.y and is_equal_approx(meadow.size.y, whole.size.y - VillageMap.STRIP_H)
				and meadow.position.x == whole.position.x and meadow.size.x == whole.size.x and is_equal_approx(meadow.end.y, whole.end.y),
				"%s: the meadow %s under the strip %s" % [paper, meadow, strip])
		var ops: Array = Almanac.strip_ops(strip, 2, year)
		var discs: Array = ops.filter(func(o): return o[0] == "circle" and float(o[2]) >= 5.0)  # a disc a day (the sheaf's dots are small)
		var rings: Array = ops.filter(func(o): return o[0] == "arc" and discs.size() == 7 and float(o[2]) > float(discs[2][2]) + 0.5)
		check(discs.size() == 7 and ops.any(func(o): return o[0] == "text" and o[2] == "Day 3 of 7 · the growing season"),
				"%s: the strip's days and words: %d discs in %d strokes" % [paper, discs.size(), ops.size()])
		check(not rings.is_empty() and rings.all(func(o): return (o[1] as Vector2).distance_to(discs[2][1]) < 0.5), "%s: today's ring isn't on Day 3" % paper)
		for o in ops:
			match str(o[0]):
				"circle", "arc":
					check(strip.grow(1.0).encloses(Rect2(o[1] - Vector2(o[2], o[2]), Vector2(o[2], o[2]) * 2.0)), "%s: a disc off the strip: %s" % [paper, o])
				"line":
					check(strip.grow(1.0).has_point(o[1]) and strip.grow(1.0).has_point(o[2]), "%s: a stroke off the strip: %s" % [paper, o])
				"text":
					check(strip.grow(1.0).has_point(o[1]) and o[1].x + Look.width(str(o[2]), int(o[3])) <= strip.end.x + 1.0,
							"%s: the strip's words run off it: %s" % [paper, o])
	check(VillageMap.strip_rect(Rect2(150, 60, 980, 680), 5, year) != Rect2() and Almanac.strip_caption(5, year) == "Day 6 of 7 · winter",
			"the strip in winter: %s" % Almanac.strip_caption(5, year))

	# the chevron: on the screen's edge, toward the place, from your body
	var size := Vector2(1000, 600)
	var e := VillageMap.edge_point(size, Vector2(500, 300), Vector2(3000, 300))
	check(is_equal_approx(e.x, 1000 - VillageMap.EDGE) and is_equal_approx(e.y, 300), "a place far east: %s" % e)
	e = VillageMap.edge_point(size, Vector2(500, 300), Vector2(500, -900))
	check(is_equal_approx(e.y, VillageMap.EDGE) and is_equal_approx(e.x, 500), "a place far north: %s" % e)
	e = VillageMap.edge_point(size, Vector2(500, 300), Vector2(600, 350))
	check(e == Vector2(600, 350), "a place on the screen: %s" % e)

	# body-limited: the map draws from the welcome's places, your body, your book and your family's homes; never
	# from where anyone else stands (the view's present / seen, or the god scope's model)
	var src := FileAccess.get_file_as_string("res://scripts/village_map.gd")
	for word in ["model.", "WorldModel", "\"agents\"", "\"present\"", "\"seen\"", "feet"]:
		check(not word in src.replace("frame.get(\"feet\"", ""), "village_map.gd reads %s" % word)

	var m = VillageMap.new()
	m.build()
	root.add_child(m)
	check(not m.visible, "the map opens by itself")
	m.toggle()
	check(m.visible, "M didn't open the map")
	m.open_pin("market", "Last saw Ari")
	check(m.visible and m.pinned_place == "market" and m.pinned_label == "Last saw Ari", "open_pin didn't set pin")
	m.toggle()
	check(not m.visible and m.pinned_place == "", "closing map didn't clear pin")
	m.free()

	if bad.is_empty():
		print("village map: ok (the meetings' pins with their hours, the places on the paper, the edge's chevron, what you owe soonest,"
				+ " the places that pulse, nobody else's whereabouts)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
