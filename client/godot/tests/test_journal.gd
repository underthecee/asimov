# Headless, no server:  godot --headless --path client/godot --script res://tests/test_journal.gd
# The pocket journal (journal_ui.gd; Lane 4 slice C): whom your body met awake and spoke with (by name, never by a
# number), each event taken in once however often it comes, the heard log with its times and its cap, and the page:
# its tabs open with their console line and none of its buttons takes the keys. Aorangi Wave B (03 §2.3, §2.4; PD3):
# the Promises tab's tallies of your word and the households' signs (never a tier word or a count), and the Household
# tab's day-book. Wave E C-E1b: a line of yours that held nothing (`unheld`) goes in the heard log, never the tally.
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
	check(buttons.size() == Journal.TABS.size() + 1 and Journal.TABS.size() == 4
			and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a journal button takes the keys")
	check(not page.visible, "the journal opens by itself")
	page.open_page("people")
	check(page.visible and page.tab == "people", "J didn't open the people")
	page.toggle("people")
	check(not page.visible, "J again didn't close it")
	page.toggle("log")
	check(page.visible and page.tab == "log", "Tab to the log")
	page.open_page("nonsense")
	check(page.tab == "log", "an unknown tab was opened")
	page.open_page("household")
	check(page.visible and page.tab == "household" and Journal.TAB_NAME["household"] == "Household", "the Household tab")
	page.close_page()
	page.free()

	# Wave B (03 §2.3; PD3): your word as a ledger, the engine's own promise events, each once however often they come;
	# owed to you apart (the kept and broken to you); someone else's word to someone else isn't yours
	var wevs := [
		{"id": 30, "tick": 100, "kind": "kept", "actor": 1, "data": {"to": 4, "contract": 20}},
		{"id": 31, "tick": 101, "kind": "kept", "actor": 1, "data": {"to": 5, "contract": 21}},
		{"id": 32, "tick": 102, "kind": "missed", "actor": 1, "data": {"to": 4, "contract": 22}},
		{"id": 33, "tick": 103, "kind": "breach", "actor": 1, "data": {"to": 6, "contract": 23}},
		{"id": 34, "tick": 104, "kind": "mended", "actor": 1, "data": {"to": 6, "contract": 23}},
		{"id": 35, "tick": 105, "kind": "kept", "actor": 4, "data": {"to": 1, "contract": 24}},
		{"id": 36, "tick": 106, "kind": "breach", "actor": 5, "data": {"to": 1, "contract": 25}},
		{"id": 37, "tick": 106, "kind": "breach", "actor": 5, "data": {"to": 6, "contract": 26}},
		{"id": 38, "tick": 107, "kind": "said", "actor": 1, "data": {"with": 4, "text": "kept"}},
	]
	var tally := Journal.word_tally(wevs + wevs, 1)
	check(tally == {"kept": 2, "late": 1, "broken": 1, "mended": 1, "owed_kept": 1, "owed_broken": 1}, "your word's tally: %s" % [tally])
	check(Journal.tally_lines(tally) == ["Your word: 2 kept · 1 late · 1 broken · 1 made good", "Owed to you: 1 kept · 1 broken"],
			"the tallies: %s" % [Journal.tally_lines(tally)])
	check(Journal.tally_lines(Journal.word_tally([], 1)).is_empty() and Journal.tally_lines(Journal.word_tally(wevs, -1)).is_empty(),
			"a tally with no word given")
	check(Journal.tally_lines(Journal.word_tally(wevs.slice(5, 7), 1)) == ["Owed to you: 1 kept · 1 broken"],
			"only words owed to you: %s" % [Journal.tally_lines(Journal.word_tally(wevs.slice(5, 7), 1))])
	# E156-now (Wave D blueprint §2.2): a missed counts late only with no `why` (a delivery whose time ran out with
	# nobody found to hand it to: contracts._deliver_ended); one with a why (you waited alone, were too sick, or held
	# the body) says why its time moved and isn't counted. Neither is a verdict of fault: the engine calls the no-why
	# miss no fault of the one who owes too.
	var whys := wevs + [
		{"id": 39, "tick": 115, "kind": "missed", "actor": 1, "data": {"to": 4, "contract": 27, "due": null, "why": "alone"}},
		{"id": 40, "tick": 116, "kind": "missed", "actor": 1, "data": {"to": 5, "contract": 28, "due": 252, "why": "sick"}},
		{"id": 41, "tick": 117, "kind": "missed", "actor": 1, "data": {"to": 6, "contract": 29, "due": 274, "why": "held", "come": 1}},
		{"id": 42, "tick": 118, "kind": "missed", "actor": 1, "data": {"to": 6, "contract": 30, "due": null}}]
	var wt := Journal.word_tally(whys, 1)
	check(wt["late"] == 2 and wt["kept"] == 2 and wt["broken"] == 1, "a missed with a why counted late: %s" % [wt])
	# Wave E C-E1b (Aorangi Wave D 02 §2.2): a line of yours that held nothing (`unheld`, Engine 156) is "talk", honesty
	# about what your words did: written in the Heard Log in the feed's words, never a count of your word (no debt, no
	# fault), and no exchange with anyone
	check(Journal.WORD_KINDS["unheld"] == "talk" and Journal.WORD_KINDS["missed"] == "late" and Journal.WORD_KINDS.size() == 5,
			"the word kinds: %s" % [Journal.WORD_KINDS])
	var held_not := [
		{"id": 50, "tick": 120, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": "request", "line": 49}},
		{"id": 51, "tick": 121, "kind": "unheld", "actor": 1, "data": {"to": 5, "why": "a_future_reason", "line": 48}},
		{"id": 52, "tick": 122, "kind": "unheld", "actor": 4, "data": {"to": 1, "why": "terms", "line": 47}},  # Ari's line, not yours
		{"id": 53, "tick": 123, "kind": "unheld", "actor": 1, "data": {"why": "terms", "line": 46}},  # to nobody
		{"id": 54, "tick": 124, "kind": "unheld", "actor": 1, "data": {"to": 7, "line": 45}},  # someone with no name yet, no why
		{"id": 55, "tick": 125, "kind": "unheld", "actor": 1.0, "data": {"to": 6.0, "why": null, "line": 44}}]  # ids as JSON floats
	check(Journal.word_tally(wevs + held_not, 1) == tally and Journal.word_tally(held_not, 1) == Journal.word_tally([], 1)
			and Journal.word_tally(held_not, 4) == Journal.word_tally([], 4), "an unheld counted in your word's tally: %s" % [Journal.word_tally(held_not, 1)])
	var hj = Journal.new()
	hj.take_events(held_not, 1, names)
	hj.take_events(held_not, 1, names)  # each once, however often it comes
	var held_log: Array = hj.heard_log.map(func(x): return x[1])
	check(held_log == ["[i]Ari Kaor didn't take that as a promise: words alone can't settle a request or trade.[/i]",
			"[i]Bo Lumi didn't take that as a promise: nothing was set from it.[/i]",
			"[i]Someone didn't take that as a promise: they couldn't tell what you meant.[/i]",
			"[i]Cal Vota didn't take that as a promise: they couldn't tell what you meant.[/i]"]
			and hj.heard_log.map(func(x): return int(x[0])) == [120, 121, 124, 125], "the unheld lines in the log: %s" % [hj.heard_log])
	check(hj.people.is_empty() and not held_log.any(func(l): return "7" in l or "#" in l), "an unheld counted an exchange, or named a number: %s" % [hj.people])
	hj.take_events([{"id": 56, "tick": 126, "kind": "unheld", "actor": 1, "data": {"to": 9, "why": "terms", "line": 43}}], 1, {9: "[b]Dee[/b] Vale"})
	check(str(hj.heard_log[-1][1]) == "[i][lb]b]Dee[lb]/b] Vale didn't take that as a promise: it needs a plain day, hour and place.[/i]",
			"an unheld's name drew as markup: %s" % hj.heard_log[-1][1])
	hj.free()
	# the households' signs (view.standing, E156): a line a household, its latest, the newest first, in the engine's
	# words; never standing's tier, its cloud or its counts
	var standing := {"tier": "trusted", "cloud": "warm", "households_other": 83, "spoken_of": 61, "signs": [
		{"family": 2, "house": "the Mika house", "word": "kept", "event": 40, "tick": 150, "kind": "kept", "line": "You kept your word to Deanba (Day 2, 01:00)."},
		{"family": 2, "house": "the Mika house", "word": "late", "event": 44, "tick": 170, "kind": "missed", "line": "You were late with Deanba's food (Day 2, 03:20)."},
		{"family": 3, "house": "the Sala house", "word": "noted", "event": 42, "tick": 160, "kind": "gift", "line": "You gave Tavi food when asked (Day 2, 02:30)."},
		{"family": 5, "house": "the Oro house", "word": "noted", "event": 46, "tick": 172, "line": "  "},
		"not a sign"]}
	var told := Journal.sign_lines(standing["signs"])
	check(told == ["The Mika house: You were late with Deanba's food (Day 2, 03:20).", "The Sala house: You gave Tavi food when asked (Day 2, 02:30)."],
			"the signs: %s" % [told])
	for l in told + Journal.tally_lines(tally):
		for w in ["trusted", "warm", "83", "61", "tier", "standing"]:
			check(not w in str(l).to_lower(), "a Promises line says %s: %s" % [w, l])
	# real Engine 156 shape (no `line`, no `house`): worded from kind, with, tick, names, and matching events
	var rnames := {6: "Deanba Mika", 7: "Tavi Sala", 8: "Ari Oran", 9: "Kalu Tane", 10: "Bo Vero"}
	var revs := [
		{"id": 60, "tick": 150, "kind": "kept", "actor": 1, "data": {"to": 6}},
		{"id": 61, "tick": 155, "kind": "breach", "actor": 1, "data": {"to": 6}},
		{"id": 62, "tick": 160, "kind": "mended", "actor": 1, "data": {"to": 6}},
		{"id": 63, "tick": 165, "kind": "receipt", "actor": 1, "data": {"action": "give_food", "ok": true, "why": "gave", "to": 7, "food": 2}},
		{"id": 64, "tick": 170, "kind": "receipt", "actor": 8, "data": {"action": "give_food", "ok": true, "why": "gave", "to": 1, "food": 1}},
		{"id": 65, "tick": 175, "kind": "receipt", "actor": 1, "data": {"action": "give_coin", "ok": true, "why": "gave", "to": 9, "coin": 4}},
		{"id": 66, "tick": 180, "kind": "receipt", "actor": 10, "data": {"action": "give_coin", "ok": true, "why": "gave", "to": 1, "coin": 3}},
	]
	var rsigns := [
		{"event": 60, "tick": 150, "kind": "kept", "word": "well", "with": 6, "family": 2},
		{"event": 61, "tick": 155, "kind": "breach", "word": "ill", "with": 6, "family": 2},
		{"event": 62, "tick": 160, "kind": "mended", "word": "well", "with": 6, "family": 2},
		{"event": 63, "tick": 165, "kind": "give_food", "word": "well", "with": 7, "family": 3},
		{"event": 64, "tick": 170, "kind": "give_food", "word": "well", "with": 8, "family": 4},
		{"event": 65, "tick": 175, "kind": "give_coin", "word": "well", "with": 9, "family": 5},
		{"event": 66, "tick": 180, "kind": "give_coin", "word": "well", "with": 10, "family": 6},
	]
	var rtold := Journal.sign_lines(rsigns, rnames, revs, 1, 144)
	check(rtold == [
		"The Vero house: Bo gave you 3 coin (Day 2, 06:00).",
		"The Tane house: You gave Kalu 4 coin (Day 2, 05:10).",
		"The Oran house: Ari gave you food (Day 2, 04:20).",
		"The Sala house: You gave Tavi 2 food (Day 2, 03:30).",
		"The Mika house: You made good your word to Deanba (Day 2, 02:40).",
	], "real E156 signs: %s" % [rtold])
	var kept_only := Journal.sign_lines([rsigns[0], rsigns[1]], rnames, revs, 1, 144)
	check(kept_only == ["The Mika house: You broke your word to Deanba (Day 2, 01:50)."], "real breach sign: %s" % [kept_only])
	check(Journal.sign_lines([rsigns[0]], rnames, revs, 1, 144) == ["The Mika house: You kept your word to Deanba (Day 2, 01:00)."], "real kept sign")
	for l in rtold:
		for w in ["trusted", "warm", "83", "61", "tier", "standing"]:
			check(not w in str(l).to_lower(), "a real sign line says %s: %s" % [w, l])
	# the Household tab's day-book (03 §2.4): an entry a day, newest first, headed by that day's dawn card, then its
	# facts, at most HEARD_A_DAY of what was said of you (the latest) and its beats; the chest's reading leads it
	var drows := [
		{"day": 0, "made": {"food": 3}, "sold": {}, "coin_delta": 4, "kept": 1, "broken": 0, "tasks_n": 0, "heard": []},
		{"day": 1, "made": {}, "sold": {"food": 2}, "coin_delta": -2, "kept": 0, "broken": 1, "tasks_n": 2,
				"heard": [{"event": 50, "tick": 150, "line": "Ari said “one”"}, {"event": 51, "tick": 151, "line": "Bo said “two”"},
						{"event": 52, "tick": 152, "line": "Cal said “[b]three”"}]},
		{"day": 2, "made": {}, "sold": {}, "coin_delta": null, "kept": 0, "broken": 0, "tasks_n": 0, "heard": []},
	]
	var cards := {1: [{"key": "tithe", "text": "The tithe took 3 coin at midnight."}, {"key": "due", "text": "Due today: 2 food to Ari."}]}
	var chs := [{"day": 1, "label": "Morning", "beats": [{"event": 33, "line": "You broke your word to Cal."}]}]
	var hl := Journal.household_lines(drows, cards, "Chest 41 coin · read Day 1, 08:00", chs)
	var plain := hl.map(func(l): return _plain(str(l)))
	check(plain == ["Chest 41 coin · read Day 1, 08:00", "", "Day 2", "The tithe took 3 coin at midnight.", "Due today: 2 food to Ari.",
			"Sold 2 food · coin −2 · 1 broken · 2 tasks done", "Heard: Bo said “two”", "Heard: Cal said “[b]three”",
			"Morning  You broke your word to Cal.", "", "Day 1", "Made 3 food · coin +4 · 1 promise kept"], "the day-book: %s" % [plain])
	check("[lb]b]three" in str(hl[7]) and str(hl[2]) == "[b]Day 2[/b]" and str(hl[3]).begins_with("[i]"), "the day-book's markup: %s" % [hl.slice(0, 8)])
	var bare := Journal.household_lines(drows, {})
	check(bare.size() == 7 and _plain(str(bare[0])) == "Day 2" and _plain(str(bare[1])).begins_with("Sold 2 food"),
			"the day-book with no reading or card starts on its latest day with something in it: %s" % [bare])
	check(Journal.household_lines([], {}).is_empty() and Journal.household_lines([drows[2]], {}).is_empty(), "a day-book of empty days")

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

	# Wave E C-EI (Engine 157): a field worked for someone is work in the Heard Log (never "gave"); your gifts to the
	# village go in the day-book under their day, each once; with none the page is as it was
	var ji = Journal.new()
	ji.take_events([{"id": 9001, "kind": "produce", "tick": 80, "actor": 0, "data": {"food": 3, "source": 30, "for": 3}},
			{"id": 9002, "kind": "produce", "tick": 81, "actor": 0, "data": {"food": 2}}], 0, {3: "Roellen Kaorri"})
	var ji_log: Array = ji.heard_log.map(func(r): return str(r[1]))
	check(ji_log.size() == 1 and "Worked the field for Roellen Kaorri: 3 food" in ji_log[0] and not "gave" in ji_log[0].to_lower(),
			"the Heard Log's work-for line: %s" % [ji_log])
	ji.free()
	var ji_g := [{"id": 9003, "kind": "chest_gift", "tick": 90, "actor": 0, "data": {"coin": 5, "chest": 317}},
			{"id": 9004, "kind": "chest_gift", "tick": 150, "actor": 0, "data": {"food": 1, "store": 55}},
			{"id": 9003, "kind": "chest_gift", "tick": 90, "actor": 0, "data": {"coin": 5, "chest": 317}},
			{"id": 9005, "kind": "chest_gift", "tick": 151, "actor": 6, "data": {"coin": 2, "chest": 319}}]
	var ji_days := Journal.gift_lines(ji_g, 0, 144)
	check(ji_days == {0: ["Gave 5 coin to the village chest"], 1: ["Gave 1 food to the granary"]}, "gift_lines: %s" % [ji_days])
	var ji_rows := [{"day": 0, "made": {"food": 3}}, {"day": 1, "made": {}}]
	check(Journal.household_lines(ji_rows, {}, "", [], null, ji_days) == ["[b]Day 2[/b]", "Gave 1 food to the granary", "",
			"[b]Day 1[/b]", "Made 3 food", "Gave 5 coin to the village chest"], "the day-book's gifts")
	check(Journal.household_lines(ji_rows, {}, "", []) == ["[b]Day 1[/b]", "Made 3 food"], "the day-book without gifts")

	if bad.is_empty():
		print("journal: ok (met awake, by name; each event once; the heard log's times and cap; the tabs; no button takes the keys;"
				+ " your word's tallies, the households' signs without a tier or a count, the day-book newest first)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


static func _plain(bb: String) -> String:
	## A BBCode line's words: its tags out, an escaped "[lb]" back to "[".
	var re := RegEx.new()
	re.compile("\\[(/?)(b|i|color(=#[0-9a-f]+)?)\\]")
	return re.sub(bb, "", true).replace("[lb]", "[")
