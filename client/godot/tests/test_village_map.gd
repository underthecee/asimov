# Headless, no server:  godot --headless --path client/godot --script res://tests/test_village_map.gd
# The village map (village_map.gd; Lane 4 slice C): the meetings your promises hold (a pin each, with its hour),
# how the places fit the paper, where the edge's chevron sits, and that the map is drawn from the welcome's places
# and your own body only: its drawing never reads where anyone else stands.
extends SceneTree

const VillageMap := preload("res://scripts/village_map.gd")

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
