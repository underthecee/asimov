# Headless, no server:  godot --headless --path client/godot --script res://tests/test_journal.gd
# The pocket journal (journal_ui.gd; Lane 4 slice C): whom your body met awake and spoke with (by name, never by a
# number), each event taken in once however often it comes, the heard log with its times and its cap, and the page:
# its tabs open with their console line and none of its buttons takes the keys.
extends SceneTree

const Journal := preload("res://scripts/journal_ui.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota"}
	var me := {"id": 1, "name": "Mimi Sasa", "home": "home_1"}
	var j = Journal.new()
	# beside you while you are awake: at your place, or in reach in the open; asleep, nobody is met
	j.take_view({"tick": 50, "asleep": true, "place": "plaza", "present": [{"id": 6, "name": "Cal Vota", "role": "guard"}]}, 1, names)
	check(j.people.is_empty(), "met someone while asleep")
	j.take_view({"tick": 60, "asleep": false, "place": "plaza", "present": [{"id": 4, "name": "Ari Kaor", "role": "farmer"}, {"id": 1, "name": "Mimi Sasa"}],
			"seen": [{"id": 5, "name": "Bo Lumi", "role": "trader", "reach": true}, {"id": 6, "name": "Cal Vota", "role": "guard"}]}, 1, names)
	check(j.people.keys() == [4, 5], "met: %s" % [j.people.keys()])
	check(j.people[4]["first_tick"] == 60 and j.people[4]["last_place"] == "plaza" and j.people[4]["role"] == "farmer", "Ari: %s" % [j.people[4]])
	j.take_view({"tick": 70, "asleep": false, "place": "market", "present": [{"id": 4, "name": "Ari Kaor", "role": "farmer"}]}, 1, names)
	check(j.people[4]["first_tick"] == 60 and j.people[4]["last_tick"] == 70 and j.people[4]["last_place"] == "market", "Ari later: %s" % [j.people[4]])
	# your talk: an exchange a line, taken once however often the events come
	var evs := [
		{"id": 1, "tick": 71, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Fine day."}},
		{"id": 2, "tick": 72, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "It is."}},
		{"id": 3, "tick": 72, "kind": "said", "actor": 1, "data": {"with": 6, "text": "Hello Cal."}},
		{"id": 4, "tick": 73, "kind": "voiced", "actor": 5, "data": {"to": 6, "says": "Mimi asked after you."}},
		{"id": 5, "tick": 73, "kind": "reply", "actor": 6, "data": {"with": 5, "says": "Not for you."}},
	]
	j.take_events(evs, 1, names, {6: "guard"})
	j.take_events(evs, 1, names, {6: "guard"})
	check(j.people[4]["exchanges"] == 2 and j.people[6]["exchanges"] == 1 and j.people[6]["role"] == "guard", "exchanges: %s" % [j.people])
	check(j.heard_log.size() == 5, "the log took %d lines (an event twice?)" % j.heard_log.size())
	var rows: Array = j.people_rows(me)
	check(rows.map(func(r): return r["name"]) == ["Ari Kaor", "Cal Vota", "Bo Lumi"], "people, those spoken with first, the last seen first: %s" % [rows.map(func(r): return r["name"])])
	check(rows[0]["line"] == "Last seen at the market  ·  2 exchanges" and rows[1]["line"] == "Met on the way  ·  1 exchange"
			and rows[2]["line"] == "Last seen at the plaza  ·  no words yet", "people's lines: %s" % [rows.map(func(r): return r["line"])])
	check(rows[0]["place_id"] == "market" and rows[1]["place_id"] == "" and rows[2]["place_id"] == "plaza",
			"people place_ids for map pin: %s" % [rows.map(func(r): return r.get("place_id"))])
	j.take_view({"tick": 75, "asleep": false, "place": "plaza", "present": [{"id": 5, "name": "Bo Lumi", "role": "trader"}]}, 1, names)
	check(j.people_rows(me).map(func(r): return r["name"]) == ["Ari Kaor", "Cal Vota", "Bo Lumi"], "seen later, never spoken to, came first")
	for r in rows:
		for k in ["name", "line", "role", "place"]:
			check(not str(r[k]).is_valid_int() and not "#" in str(r[k]), "a number for a name in %s" % [r])
	# someone the body has no name for isn't written down
	j.take_view({"tick": 80, "asleep": false, "place": "plaza", "present": [{"id": 9, "name": ""}]}, 1, {})
	check(not j.people.has(9), "a nameless villager was written down")
	# the heard log: words near you with their time, thinking aloud left out, a repeat once, at most HEARD_MAX
	j.take_heard({"tick": 84, "lines": [{"who": 5, "name": "Bo Lumi", "to_name": "Ari Kaor", "text": "Seen the [b]fire[/b]?"},
			{"who": 5, "name": "Bo Lumi", "to": "self", "text": "hm"}]})
	j.take_heard({"tick": 84, "lines": [{"who": 5, "name": "Bo Lumi", "to_name": "Ari Kaor", "text": "Seen the [b]fire[/b]?"},
			{"who": 5, "name": "Bo Lumi", "to": "self", "text": "hm"}]})
	var log: Array = j.log_rows(144)
	check(log.size() == 6 and "14:00" in log[-1] and "Bo Lumi[/b] to Ari Kaor" in log[-1] and "[lb]b]fire" in log[-1],
			"the heard log: %s" % [log.slice(-2)])
	check("11:50" in log[0] and "[b]You[/b] to Ari Kaor" in log[0], "your line in the log: %s" % log[0])
	for i in Journal.HEARD_MAX + 30:
		j.take_heard({"tick": 90, "lines": [{"who": 4, "name": "Ari Kaor", "text": "line %d" % i}]})
	check(j.heard_log.size() == Journal.HEARD_MAX and "line %d" % (Journal.HEARD_MAX + 29) in str(j.heard_log[-1][1]), "the log's cap")
	j.free()

	# the page: its tabs, its console line, and no button that takes the keys
	var page = Journal.new()
	page.build()
	root.add_child(page)
	var buttons: Array = page.find_children("*", "BaseButton", true, false)
	check(buttons.size() == 4 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a journal button takes the keys")
	check(not page.visible, "the journal opens by itself")
	page.open_page("people")
	check(page.visible and page.tab == "people", "J didn't open the people")
	page.toggle("people")
	check(not page.visible, "J again didn't close it")
	page.toggle("log")
	check(page.visible and page.tab == "log", "Tab to the log")
	page.open_page("nonsense")
	check(page.tab == "log", "an unknown tab was opened")
	page.close_page()
	page.free()

	# economy-1 step 3a: a price that moved goes in the log once, in plain words; the first view only sets them
	var gt = GoodsTable.from_welcome({"world": {"goods": [{"id": "wood", "label": "wood", "plural": "wood", "price": 1},
			{"id": "tools", "label": "tool", "plural": "tools", "price": 1}, {"id": "remedy", "label": "remedy", "plural": "remedies", "price": 3}]}})
	var pj = Journal.new()
	pj.take_prices({"tick": 10, "prices": {"wood": 1, "tools": 1, "remedy": 3}}, gt)
	check(pj.heard_log.is_empty(), "the first prices were logged as a change")
	pj.take_prices({"tick": 11, "food": 2}, gt)
	pj.take_prices({"tick": 12, "prices": {"wood": 2, "tools": 3, "remedy": 3}}, gt)
	pj.take_prices({"tick": 13, "prices": {"wood": 2, "tools": 3, "remedy": 3}}, gt)
	var lines: Array = pj.heard_log.map(func(x): return x[1])
	check(lines == ["[i]Wood now costs 2 coin (was 1).[/i]", "[i]Tools now cost 3 coin (was 1).[/i]"] and int(pj.heard_log[0][0]) == 12, "the prices logged: %s" % [lines])
	GoodsTable.use(gt)
	pj.take_prices({"tick": 14, "prices": {"wood": 2, "tools": 3, "remedy": 4}})
	GoodsTable.use(null)
	check(str(pj.heard_log[-1][1]) == "[i]Remedies now cost 4 coin (was 3).[/i]", "a price with the table in play: %s" % [pj.heard_log[-1]])
	var none = Journal.new()
	none.take_prices({"tick": 10, "food": 1})
	none.take_prices({"tick": 11, "food": 1})
	check(none.heard_log.is_empty() and none._last_prices.is_empty(), "prices in a world without a goods stall")
	pj.free()
	none.free()

	if bad.is_empty():
		print("journal: ok (met awake, by name; each event once; the heard log's times and cap; the tabs; no button takes the keys)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
