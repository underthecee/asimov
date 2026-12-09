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
	m.toggle()
	check(not m.visible, "M again didn't close it")
	m.free()

	if bad.is_empty():
		print("village map: ok (the meetings' pins with their hours, the places on the paper, the edge's chevron, nobody else's whereabouts)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
