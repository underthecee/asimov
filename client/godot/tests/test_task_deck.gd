# Headless, no server:  godot --headless --path client/godot --script res://tests/test_task_deck.gd
# The objectives deck (task_deck.gd; Client Track 2): three tasks read off the engine's own view and events (the
# pressing stake, the trade's work, the village's word), each completed only by what happens after it was dealt
# (never by the backlog it arrived with), the "Completed:" line and task_completed, a ticked task's detail saying
# what was done and never its open one (no "Out of food · 3 coin at the market" beside the tick: Wave E playtest
# §3.8), the slot moving on after the hold, the header's count and collapse, a row's click asking for a waypoint;
# its place on screen clear of check_frame.py's regions at two sizes, its words fitting the rows at 7:1 and 4.5:1 on
# the plate (through the completion flash), no Control in it that takes the keys, and no trouble with no parent or a
# CanvasLayer. Wave B (03 §2.5): the stakes line over the tasks, at its longest still ending above MAX_BOTTOM with a
# toast under it.
extends SceneTree

const Deck := preload("res://scripts/task_deck.gd")
const Look := preload("res://scripts/game_look.gd")
const Almanac := preload("res://scripts/almanac.gd")
const PER_DAY := 144
const FIELDS := ["detail", "done", "id", "progress", "slot", "target", "title"]
const NAMES := {3: "Roellen Kaorri", 5: "Nebane Kaorri", 6: "Saro Talenba", 7: "Tariel Talenba", 8: "Mianro Talenba",
		9: "Rodelu Kaorri"}

var bad := []
var clock := [1000.0]
var completed := []   # [task_id, title], per task_completed
var focused := []     # the target, per focus_requested
var collapsed := []   # per collapsed_changed
var titles := []      # every title and detail seen, measured against the rows at the end
var details := []
var ui: Control
var d = null


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func view(extra := {}) -> Dictionary:
	## A body at home, awake and fed, with food and coin and nobody about.
	var v := {"tick": 60, "place": "home_0", "route": null, "activity": "rest", "asleep": false, "hunger": 100, "food": 3,
			"coin": 9, "food_price": 5, "present": [], "seen": [], "kin": [], "asks": [], "offer": {}}
	v.merge(extra, true)
	return v


func snap(role := "farmer", extra := {}, events := []) -> Dictionary:
	var me := {"id": 0, "name": "Anis Kaorri", "role": role, "family": 0, "home": "home_0"}
	return Deck.make_snap(me, view(extra), events, NAMES, PER_DAY, [])


func contract(id: int, tick: int, by: int, to: int, what: Dictionary, due = 108) -> Dictionary:
	return {"id": id, "tick": tick, "kind": "contract", "actor": by, "origin": "mind",
			"data": {"clauses": [{"by": by, "to": to, "kind": "hand", "what": what, "due": due, "state": "open"}]}}


func ev(id: int, tick: int, kind: String, actor: int, data := {}) -> Dictionary:
	return {"id": id, "tick": tick, "kind": kind, "actor": actor, "origin": "rule", "data": data}


func person(id: int, kin := false, extra := {}) -> Dictionary:
	var p := {"id": id, "name": NAMES[id], "kin": kin, "asleep": false, "has_food": true, "role": "farmer", "pos": [1, 1]}
	p.merge(extra, true)
	return p


func fresh() -> void:
	## A new deck under the sized parent, on our clock, its signals logged.
	if d != null:
		d.free()
	completed.clear()
	focused.clear()
	collapsed.clear()
	d = Deck.new()
	d.now_fn = func(): return clock[0]
	d.task_completed.connect(func(id, title): completed.append([id, title]))
	d.focus_requested.connect(func(t): focused.append(t))
	d.collapsed_changed.connect(func(b): collapsed.append(b))
	ui.add_child(d)


func task(slot: String, deck = null) -> Dictionary:
	var dk = deck if deck != null else d
	for t in dk.tasks_snapshot():
		if t["slot"] == slot:
			if not str(t["title"]) in titles:
				titles.append(str(t["title"]))
			if not str(t["detail"]) in details:
				details.append(str(t["detail"]))
			# Wave E playtest §3.8: a ticked task never keeps its open detail ("Out of food · 3 coin at the market")
			check(not t["done"] or str(t["detail"]) in done_lines(), "a ticked task kept its open detail: %s" % t)
			return t
	return {}


func done_lines() -> Array:
	## Every detail a ticked task may show (task_deck DONE_DETAIL, DONE_BY and the fallback).
	var out := ["Done"]
	out.append_array(Deck.DONE_DETAIL.values())
	for k in Deck.DONE_BY:
		out.append_array((Deck.DONE_BY[k] as Dictionary).values())
	return out


func later(s := Deck.HOLD_S + 0.1) -> void:
	## Time passes on the deck's clock; a held, ticked task moves on (as each frame's _process does).
	clock[0] += s
	d._process(0.0)


func header() -> String:
	return str(d.find_child("ObjectivesHeader", true, false).text)


func foot() -> String:
	return str(d.find_child("Toast", true, false).text)


func click(row: int, button := MOUSE_BUTTON_LEFT) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = button
	e.pressed = true
	(d.find_child("Task%d" % row, true, false) as Control).gui_input.emit(e)


func _init() -> void:
	ui = Control.new()
	ui.size = Vector2(1280, 800)
	root.add_child(ui)
	await process_frame
	_test_quiet_start()
	_test_stakes()
	_test_work()
	_test_social()
	_test_header_and_clicks()
	_test_unseen()
	await _test_ask_dodge()
	await _test_layout()
	await _test_parents()
	if bad.is_empty():
		print("task deck: ok (3 slots from the view and events, completion after dealing only, pop and toast, the hold, " +
				"count and collapse, row focus, completions out of sight held until seen, below a long ask, " +
				"top right at 1280x800 and 1024x640, 7:1 and 4.5:1, no key-takers)")
	else:
		for x in bad:
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)


func _test_quiet_start() -> void:
	fresh()
	check(d.tasks_snapshot().is_empty() and header() == "OBJECTIVES · 0/3 v" and not d.is_collapsed(),
			"before any snapshot: %s %s" % [d.tasks_snapshot(), header()])
	check(Deck.header_text(1, false) == "OBJECTIVES · 1/3 v" and Deck.header_text(2, true) == "OBJECTIVES · 2/3 >",
			"the header's words")
	d.update_from_snap(snap("farmer"), 0)
	var ts: Array = d.tasks_snapshot()
	check(ts.size() == 3 and ts.map(func(t): return t["slot"]) == ["stake", "work", "social"], "three slots in order: %s" % [ts])
	for t in ts:
		var ks: Array = t.keys()
		ks.sort()
		check(ks == FIELDS, "a task's fields: %s" % [ks])
		check(not t["done"] and (t["progress"] == -1.0 or (t["progress"] >= 0.0 and t["progress"] <= 1.0)), "a task's state: %s" % t)
	var st := task("stake")
	check(st["title"] == "Make a promise, then keep it" and st["target"].is_empty(), "nothing pressing: %s" % st)
	var wk := task("work")
	check(wk["title"] == "Work the plots in the field" and wk["target"] == {"place": "field"} and wk["detail"] == "Head to the field"
			and wk["progress"] == -1.0, "a farmer at home: %s" % wk)
	var so := task("social")
	check(so["title"] == "Find someone to talk to" and so["target"] == {"place": "plaza"} and so["detail"] == "People gather at the plaza",
			"nobody about: %s" % so)
	check(foot() == Deck.HINT, "the foot line: %s" % foot())
	# hunger takes the quiet task's place without counting it done
	d.update_from_snap(snap("farmer", {"tick": 61, "hunger": 600}), 0)
	st = task("stake")
	check(st["title"] == "Eat or buy food" and st["detail"] == "Hungry · you carry 3 food" and st["target"].is_empty() and not st["done"],
			"hungry: %s" % st)
	check(completed.is_empty() and header() == "OBJECTIVES · 0/3 v", "the quiet task counted as done: %s" % [completed])
	# fed: done, the check and the line, counted; held, then the next
	d.update_from_snap(snap("farmer", {"tick": 62, "hunger": 200}), 0)
	st = task("stake")
	check(st["done"] and completed == [["stake:hunger", "Eat or buy food"]], "eating didn't complete it: %s %s" % [st, completed])
	check(st["detail"] == "You ate", "fed, the tick beside its open detail: %s" % st)
	check(foot() == "Completed: Eat or buy food" and header() == "OBJECTIVES · 1/3 v" and d.met_today() == 1,
			"after eating: %s / %s" % [foot(), header()])
	later(1.0)
	check(task("stake")["done"], "a done task moved on before the hold")
	later(2.0)
	st = task("stake")
	check(not st["done"] and st["title"] == "Make a promise, then keep it" and completed.size() == 1, "after the hold: %s" % st)
	later(1.5)
	check(foot() == Deck.HINT, "the toast outstayed its time: %s" % foot())
	# a new village day: nothing met yet
	d.update_from_snap(snap("farmer", {"tick": PER_DAY + 10, "hunger": 200}), 0)
	check(header() == "OBJECTIVES · 0/3 v" and d.met_today() == 0, "a new day kept the count: %s" % header())
	# another body: everything forgotten
	d.update_from_snap(snap("crafter", {"tick": PER_DAY + 11}), 1)
	check(task("work")["title"] == "Work at the workshop bench" and d.met_today() == 0, "another body: %s" % task("work"))


func _test_stakes() -> void:
	# a meal from the backlog never completes the hunger dealt after it; one after it does
	fresh()
	d.update_from_snap(snap("farmer", {"hunger": 600}, [ev(900, 50, "eat", 0)]), 0)
	check(task("stake")["title"] == "Eat or buy food" and not task("stake")["done"] and completed.is_empty(),
			"a meal before the task completed it: %s" % [completed])
	d.update_from_snap(snap("farmer", {"tick": 63, "hunger": 600}, [ev(900, 50, "eat", 0)]), 0, [ev(901, 63, "eat", 0)])
	check(completed == [["stake:hunger", "Eat or buy food"]], "a meal after it: %s" % [completed])
	check(task("stake")["detail"] == "You ate", "a meal's tick: %s" % task("stake"))
	# out of food: the market and its price
	fresh()
	d.update_from_snap(snap("farmer", {"food": 0}), 0)
	var st := task("stake")
	check(st["title"] == "Eat or buy food" and st["detail"] == "Out of food · 5 coin at the market" and st["target"] == {"place": "market"},
			"out of food: %s" % st)
	# Wave E playtest §3.8: bought, the tick says so, never "Out of food · 5 coin at the market" beside it
	d.update_from_snap(snap("farmer", {"tick": 61, "food": 2, "coin": 4}), 0,
			[ev(904, 61, "receipt", 0, {"action": "buy_food", "ok": true, "food": 2, "coin": 5})])
	st = task("stake")
	check(st["done"] and st["detail"] == "You bought food" and st["title"] == "Eat or buy food" and completed.size() == 1,
			"bought food: %s %s" % [st, completed])
	check(not st["detail"].contains("Out of food") and not d.find_child("Task0", true, false).tooltip_text.contains("Out of food"),
			"the tick beside \"Out of food\": %s / %s" % [st, d.find_child("Task0", true, false).tooltip_text])
	check((d.find_child("Task0", true, false).find_child("Detail", true, false) as Label).text == "You bought food",
			"the row shows another detail than the snapshot: %s" % (d.find_child("Task0", true, false).find_child("Detail", true, false) as Label).text)
	# §3.8's s3 world: out of food and starving at dawn, the deck out of sight under the dawn card; kin's gift (food 0 to
	# 1, their receipt) ticks it, and the body eats that food before the deck is seen: the row, seen, says what happened
	fresh()
	d.update_from_snap(snap("farmer", {"tick": 320, "food": 0, "hunger": 937, "food_price": 3, "coin": 23}), 0)
	check(task("stake")["detail"] == "Out of food · 3 coin at the market", "s3, out of food: %s" % task("stake"))
	d.visible = false
	d.update_from_snap(snap("farmer", {"tick": 325, "food": 1, "hunger": 1000, "food_price": 3, "coin": 23}), 0,
			[ev(3371, 325, "receipt", 24, {"action": "give_food", "ok": true, "to": 0, "why": "gave"})])
	check(task("stake")["done"] and d.unseen() == [0] and completed == [["stake:hunger", "Eat or buy food"]],
			"s3, the gift didn't tick it out of sight: %s %s" % [task("stake"), completed])
	d.update_from_snap(snap("farmer", {"tick": 326, "food": 0, "hunger": 550, "food_price": 3, "coin": 23}), 0,
			[ev(3377, 326, "eat", 0, {"left": 0})])
	d.visible = true
	st = task("stake")
	check(st["done"] and st["detail"] == "You got food" and foot() == "Completed: Eat or buy food" and completed.size() == 1,
			"s3, seen after the meal: %s / %s" % [st, foot()])
	later()
	check(not task("stake")["done"], "s3, the ticked task never moved on: %s" % task("stake"))
	# a fever, yours: passing in the view, then a kin's ended by their recovering
	fresh()
	d.update_from_snap(snap("farmer", {"sick": 2}), 0)
	check(task("stake")["title"] == "Find a remedy", "a fever: %s" % task("stake"))
	d.update_from_snap(snap("farmer", {"tick": 61, "sick": 0}), 0)
	check(task("stake")["done"] and task("stake")["detail"] == "Fever easing", "a fever passed: %s" % task("stake"))
	fresh()
	d.update_from_snap(snap("farmer", {"present": [person(9, true, {"sick": true})]}), 0)
	check(task("stake")["title"] == "Check on Rodelu", "feverish kin: %s" % task("stake"))
	d.update_from_snap(snap("farmer", {"tick": 64, "present": [person(9, true, {"sick": false})]}), 0, [ev(545, 64, "recover", 9)])
	check(task("stake")["done"] and task("stake")["detail"] == "Their fever passed", "kin over the fever: %s" % task("stake"))
	# the done line for every kind a pick deals, and by what completed it where that says more
	for k in ["owed", "owe", "broke", "broken_by", "kin_sick", "kin_food", "self_sick", "hunger", "word", "help", "work", "trade",
			"walk", "ask", "talk", "deal", "mingle"]:
		check(Deck.DONE_DETAIL.has(k) and Deck.done_detail(k) == Deck.DONE_DETAIL[k], "no done line for %s" % k)
	check(Deck.done_detail("hunger", "eat") == "You ate" and Deck.done_detail("hunger", "fed") == "You ate"
			and Deck.done_detail("hunger", "receipt:buy_food") == "You bought food" and Deck.done_detail("hunger", "food") == "You got food",
			"hunger's done lines")
	check(Deck.done_detail("ask", "receipt:decline") == "You said no" and Deck.done_detail("word", "mended") == "Made good"
			and Deck.done_detail("word", "kept") == "Promise kept" and Deck.done_detail("unknown", "eat") == "Done", "the done lines by cause")
	for x in done_lines():
		check(not str(x).contains("Out of") and not str(x).contains("Hungry") and str(x).length() <= 24, "a done line: %s" % x)
		if not str(x) in details:
			details.append(str(x))  # each one measured against the rows (_test_layout)
	# a promise owed to you, then the one you owe: paid in part, kept, the next
	fresh()
	var owed := contract(500, 40, 5, 0, {"coin": 6})
	var owe := contract(510, 41, 0, 8, {"coin": 3})
	d.update_from_snap(snap("farmer", {}, [owed, owe]), 0)
	st = task("stake")
	check(st["title"] == "Collect 6 coin from Nebane" and st["target"] == {"agent_id": 5} and st["detail"] == "Due by dusk today"
			and st["progress"] == -1.0, "owed to you: %s" % st)
	var part := ev(501, 65, "receipt", 5, {"action": "give_coin", "ok": true, "to": 0, "coin": 2, "toward": [500, 0], "pays": 2})
	d.update_from_snap(snap("farmer", {"tick": 65}, [owed, owe]), 0, [part])
	st = task("stake")
	check(st["title"] == "Collect 4 coin from Nebane" and is_equal_approx(st["progress"], 2.0 / 6.0)
			and st["detail"] == "2 of 6 paid · by dusk today" and not st["done"], "paid in part: %s" % st)
	var kept := ev(502, 70, "kept", 5, {"contract": 500, "clause": 0, "to": 0, "gives": {"coin": 6}})
	d.update_from_snap(snap("farmer", {"tick": 70}, [owed, owe, part]), 0, [kept])
	st = task("stake")
	check(st["done"] and st["progress"] == 1.0 and completed == [["stake:owed:5", "Collect 4 coin from Nebane"]],
			"kept: %s %s" % [st, completed])
	check(st["detail"] == "Promise kept", "kept, its full bar beside \"2 of 6 paid\": %s" % st)
	check(foot() == "Completed: Collect 4 coin from Nebane" and header() == "OBJECTIVES · 1/3 v", "kept: %s / %s" % [foot(), header()])
	d.update_from_snap(snap("farmer", {"tick": 71}, [owed, owe, part, kept]), 0, [kept])
	check(completed.size() == 1, "the same event counted twice: %s" % [completed])
	later()
	st = task("stake")
	check(st["title"] == "Repay 3 coin to Mianro" and st["target"] == {"agent_id": 8} and not st["done"], "then what you owe: %s" % st)
	d.update_from_snap(snap("farmer", {"tick": 75}, [owed, owe, part, kept]), 0,
			[ev(503, 75, "kept", 0, {"contract": 510, "clause": 0, "to": 8, "gives": {"coin": 3}})])
	check(completed.size() == 2 and completed[1] == ["stake:owe:8", "Repay 3 coin to Mianro"], "repaid: %s" % [completed])
	check(task("stake")["done"] and task("stake")["detail"] == "Promise kept", "repaid: %s" % task("stake"))
	check(header() == "OBJECTIVES · 1/3 v", "a slot met twice counted twice: %s" % header())
	# a word broken, made good
	fresh()
	var c2 := contract(520, 40, 0, 8, {"food": 1})
	var breach := ev(521, 50, "breach", 0, {"contract": 520, "clause": 0, "to": 8})
	d.update_from_snap(snap("farmer", {}, [c2, breach]), 0)
	st = task("stake")
	check(st["title"] == "Make good with Mianro" and st["target"] == {"agent_id": 8}, "a word broken: %s" % st)
	d.update_from_snap(snap("farmer", {"tick": 66}, [c2, breach]), 0,
			[ev(522, 66, "mended", 0, {"contract": 520, "clause": 0, "to": 8, "breach": 521, "gives": {"food": 1}})])
	check(completed == [["stake:broke:8", "Make good with Mianro"]], "made good: %s" % [completed])
	check(task("stake")["detail"] == "Made good", "made good, beside \"You broke your word\": %s" % task("stake"))
	# kin out of food, beside you: bring them some
	fresh()
	d.update_from_snap(snap("farmer", {"present": [person(9, true, {"has_food": false})]}), 0)
	st = task("stake")
	check(st["title"] == "Bring food to Rodelu" and st["target"] == {"agent_id": 9}, "kin without food: %s" % st)
	d.update_from_snap(snap("farmer", {"tick": 64, "present": [person(9, true, {"has_food": false})]}), 0,
			[ev(530, 64, "receipt", 0, {"action": "give_food", "ok": true, "to": 9, "food": 1})])
	check(completed.size() == 1 and completed[0][0] == "stake:kin_food:9", "food brought: %s" % [completed])
	check(task("stake")["detail"] == "Food brought", "food brought, beside \"no food left\": %s" % task("stake"))
	# kin with a fever; your own fever, with and without a remedy
	var ctx := Deck.context(snap("farmer", {"present": [person(9, true, {"sick": true})]}), 0)
	st = Deck.pick_stake(ctx)
	check(st["title"] == "Check on Rodelu" and st["detail"] == "Kin with a fever · try the market", "feverish kin: %s" % st)
	_seen(st)
	st = Deck.pick_stake(Deck.context(snap("farmer", {"sick": 2}), 0))
	check(st["title"] == "Find a remedy" and st["detail"] == "Fever · 2 days left · try the market" and st["target"] == {"place": "market"},
			"a fever: %s" % st)
	_seen(st)
	st = Deck.pick_stake(Deck.context(snap("farmer", {"sick": 1, "goods": {"remedy": 1}}), 0))
	check(st["title"] == "Take a remedy" and st["target"].is_empty(), "a fever, a remedy in hand: %s" % st)
	_seen(st)
	# the quiet stake once kept: lend a hand
	fresh()
	d.update_from_snap(snap("farmer"), 0)
	d.update_from_snap(snap("farmer", {"tick": 64}), 0, [ev(540, 64, "kept", 0, {"contract": 999, "clause": 0, "to": 8})])
	check(completed == [["stake:word", "Make a promise, then keep it"]], "a promise kept: %s" % [completed])
	check(task("stake")["detail"] == "Promise kept", "a promise kept: %s" % task("stake"))
	later()
	st = task("stake")
	check(st["title"] == "Lend a neighbour a hand" and st["detail"] == "Give someone food or coin", "after a promise kept: %s" % st)
	d.update_from_snap(snap("farmer", {"tick": 66}), 0, [ev(541, 66, "receipt", 0, {"action": "give_coin", "ok": true, "to": 8, "coin": 1})])
	check(completed.size() == 2 and completed[1][0] == "stake:help", "a hand lent: %s" % [completed])
	check(task("stake")["detail"] == "A hand lent", "a hand lent: %s" % task("stake"))


func _seen(t: Dictionary) -> void:
	if not str(t["title"]) in titles:
		titles.append(str(t["title"]))
	if not str(t["detail"]) in details:
		details.append(str(t["detail"]))


func _test_work() -> void:
	# a farmer's shift: the walk, the bar, the unit done; then the market; then the shift again
	fresh()
	d.update_from_snap(snap("farmer"), 0)
	d.update_from_snap(snap("farmer", {"tick": 61, "place": null, "route": {"to": "field"}, "activity": "walk"}), 0)
	var wk := task("work")
	check(wk["detail"] == "On your way to the field" and wk["progress"] == -1.0 and not wk["done"], "walking to work: %s" % wk)
	var at_work := {"tick": 62, "place": "field", "activity": "work", "work": {"source": 3, "progress": 2, "of": 4, "kind": "plot"}}
	d.update_from_snap(snap("farmer", at_work), 0)
	wk = task("work")
	check(is_equal_approx(wk["progress"], 0.5) and wk["detail"] == "Working the plot · 50%" and not wk["done"], "at work: %s" % wk)
	d.update_from_snap(snap("farmer", at_work.merged({"tick": 64})), 0, [ev(600, 64, "produce", 0, {"food": 2, "source": 3})])
	wk = task("work")
	check(wk["done"] and wk["progress"] == 1.0 and completed == [["work:shift:farmer", "Work the plots in the field"]],
			"a unit of work: %s %s" % [wk, completed])
	check(wk["detail"] == "Work done", "a unit of work, its full bar beside \"Working the plot · 50%%\": %s" % wk)
	check(foot() == "Completed: Work the plots in the field", "the work's line: %s" % foot())
	later()
	wk = task("work")
	check(wk["title"] == "Trade or use your craft" and wk["target"] == {"place": "market"} and wk["detail"] == "Head to the market"
			and wk["progress"] == -1.0, "then the market: %s" % wk)
	d.update_from_snap(snap("farmer", {"tick": 70, "place": "market"}), 0)
	check(task("work")["detail"] == "Sell at the stall or strike a deal", "at the market: %s" % task("work"))
	d.update_from_snap(snap("farmer", {"tick": 71, "place": "market"}), 0, [ev(601, 71, "sell", 0, {"food": 1})])
	check(completed.size() == 2 and completed[1] == ["work:trade:farmer", "Trade or use your craft"], "a sale: %s" % [completed])
	check(task("work")["detail"] == "Trade made", "a sale: %s" % task("work"))
	later()
	check(task("work")["title"] == "Work the plots in the field" and not task("work")["done"], "back to work: %s" % task("work"))
	# a unit done shows in the bar wrapping round at the same source, with no event yet
	fresh()
	d.update_from_snap(snap("farmer", {"place": "field", "activity": "work", "work": {"source": 3, "progress": 3, "of": 4, "kind": "plot"}}), 0)
	d.update_from_snap(snap("farmer", {"tick": 61, "place": "field", "activity": "work", "work": {"source": 3, "progress": 1, "of": 4, "kind": "plot"}}), 0)
	check(completed.size() == 1 and completed[0][0] == "work:shift:farmer", "the bar wrapped: %s" % [completed])
	check(task("work")["detail"] == "Work done" and task("work")["progress"] == 1.0, "the bar wrapped: %s" % task("work"))
	# a shift already worked today: the deck starts at the market
	fresh()
	d.update_from_snap(snap("crafter", {}, [ev(610, 30, "produce", 0, {"coin": 2})]), 0)
	check(task("work")["title"] == "Trade or use your craft" and completed.is_empty(), "a shift done before: %s" % task("work"))
	# at the place: a source to work is E's; a bench runs on
	var here := Deck.pick_work(Deck.context(snap("woodcutter", {"place": "woods", "activity": "work", "offer": {"work_at": [4]}}), 0))
	check(here["detail"] == "You're here · E to start work", "at the woods: %s" % here)
	_seen(here)
	here = Deck.pick_work(Deck.context(snap("crafter", {"place": "workshop", "activity": "work"}), 0))
	check(here["detail"] == "You're here · stay to work", "at the bench: %s" % here)
	_seen(here)
	var paused := Deck.pick_work(Deck.context(snap("woodcutter", {"place": "woods", "activity": "work", "work_waiting": "busy"}), 0))
	check(paused["detail"] == "Paused · all sources occupied", "paused: %s" % paused)
	_seen(paused)
	# every trade at its own place (sim_base.WORKPLACE); no trade, a walk
	var want := {"farmer": ["Work the plots in the field", "field"], "woodcutter": ["Cut wood in the woods", "woods"],
			"crafter": ["Work at the workshop bench", "workshop"], "trader": ["Mind your stall at the market", "market"],
			"guard": ["Keep watch at the plaza", "plaza"], "healer": ["Work your shift at the plaza", "plaza"]}
	for role in want:
		var t := Deck.pick_work(Deck.context(snap(role), 0), 0)
		check(t["title"] == want[role][0] and t["target"] == {"place": want[role][1]}, "%s: %s" % [role, t])
		_seen(t)
		check(Deck.role_place(role) == want[role][1], "%s works at %s" % [role, Deck.role_place(role)])
	var heal := Deck.pick_work(Deck.context(snap("healer", {"goods": {"remedy": 0}}), 0), 0)
	check(heal["title"] == "Make remedies at the plaza", "a healer where remedies are made: %s" % heal)
	_seen(heal)
	var trade := Deck.pick_work(Deck.context(snap("trader"), 0), 1)
	check(trade["title"] == "Strike a trade at the market", "a trader's second task: %s" % trade)
	_seen(trade)
	var kid := Deck.pick_work(Deck.context(snap("child", {"place": "plaza"}), 0), 0)
	check(kid["title"] == "Visit the market" and kid["target"] == {"place": "market"}, "a child at the plaza: %s" % kid)
	var old := Deck.pick_work(Deck.context(snap("elder"), 0), 0)
	check(old["title"] == "Spend time at the plaza" and old["target"] == {"place": "plaza"}, "an elder at home: %s" % old)
	_seen(kid)
	_seen(old)
	fresh()
	d.update_from_snap(snap("elder"), 0)
	d.update_from_snap(snap("elder", {"tick": 61, "place": "plaza"}), 0)
	check(completed.size() == 1 and completed[0][0] == "work:walk:plaza", "an elder's walk: %s" % [completed])
	check(task("work")["detail"] == "Arrived", "an elder's walk, beside \"Head to the plaza\": %s" % task("work"))


func _test_social() -> void:
	# an ask waiting on you: answer it
	fresh()
	var ask := {"from": 6, "name": "Saro Talenba", "action": "give_food", "until": 90, "says": "Could you spare a loaf?"}
	d.update_from_snap(snap("farmer", {"asks": [ask], "present": [person(6)]}), 0)
	var so := task("social")
	check(so["title"] == "Answer Saro" and so["target"] == {"agent_id": 6} and so["detail"].ends_with(" · Y or N")
			and so["detail"].begins_with("Saro Talenba "), "an ask: %s" % so)
	details.erase(so["detail"])  # an ask's own words may run past the row; the tooltip holds them whole
	d.update_from_snap(snap("farmer", {"tick": 63, "asks": [ask], "present": [person(6)]}), 0,
			[ev(700, 63, "receipt", 0, {"action": "agree", "ok": true, "to": 6})])
	check(completed == [["social:ask:6", "Answer Saro"]], "answered: %s" % [completed])
	check(task("social")["detail"] == "You said yes", "answered, beside \"Y or N\": %s" % task("social"))
	# kin beside you: talk with them; a line to them completes it
	fresh()
	d.update_from_snap(snap("farmer", {"place": "plaza", "present": [person(3, true)]}), 0)
	so = task("social")
	check(so["title"] == "Talk with Roellen" and so["detail"] == "Your kin is here · Enter to talk" and so["target"] == {"agent_id": 3},
			"kin here: %s" % so)
	d.update_from_snap(snap("farmer", {"tick": 62, "place": "plaza", "present": [person(3, true)]}), 0,
			[ev(701, 61, "said", 6, {"with": 7, "text": "Not to you"})])
	check(completed.is_empty(), "someone else's line completed it")
	d.update_from_snap(snap("farmer", {"tick": 63, "place": "plaza", "present": [person(3, true)]}), 0,
			[ev(702, 63, "said", 0, {"with": 3, "text": "Morning, Roellen."})])
	check(completed == [["social:talk:3", "Talk with Roellen"]], "talked: %s" % [completed])
	check(task("social")["detail"] == "You talked", "talked, beside \"Enter to talk\": %s" % task("social"))
	# a neighbour to greet; someone in reach to deal with; nobody at the plaza
	var hi := Deck.pick_social(Deck.context(snap("farmer", {"place": "plaza", "present": [person(6)]}), 0))
	check(hi["title"] == "Say hello to Saro" and hi["detail"] == "Here with you · Enter to talk", "a neighbour: %s" % hi)
	_seen(hi)
	fresh()
	d.update_from_snap(snap("farmer", {"offer": {"offer": [7]}}), 0)
	so = task("social")
	check(so["title"] == "Strike a deal with Tariel" and so["target"] == {"agent_id": 7}, "a deal in reach: %s" % so)
	d.update_from_snap(snap("farmer", {"tick": 64, "offer": {"offer": [7]}}), 0,
			[ev(703, 64, "deal", 0, {"move": "offer", "ok": true, "from": 0, "to": 7, "gives": {"coin": 2}})])
	check(completed == [["social:deal:7", "Strike a deal with Tariel"]], "a deal struck: %s" % [completed])
	check(task("social")["detail"] == "Deal struck", "a deal struck, beside \"E to offer a deal\": %s" % task("social"))
	var alone := Deck.pick_social(Deck.context(snap("farmer", {"place": "plaza"}), 0))
	check(alone["title"] == "Find someone to talk to" and alone["detail"] == "Walk up to anyone and press Enter"
			and alone["target"].is_empty(), "alone at the plaza: %s" % alone)
	_seen(alone)


func _test_header_and_clicks() -> void:
	fresh()
	d.update_from_snap(snap("farmer", {}, [contract(500, 40, 5, 0, {"coin": 6})]), 0)
	# a row's click asks for its waypoint; another button doesn't; a task pointing nowhere asks nothing
	click(1)
	click(0)
	check(focused == [{"place": "field"}, {"agent_id": 5}], "a row's click: %s" % [focused])
	click(2, MOUSE_BUTTON_RIGHT)
	check(focused.size() == 2, "a right click asked for a waypoint")
	d.update_from_snap(snap("farmer", {"tick": 70}, [contract(500, 40, 5, 0, {"coin": 6})]), 0,
			[ev(502, 70, "kept", 5, {"contract": 500, "clause": 0, "to": 0})])
	later()
	check(task("stake")["target"].is_empty() and not d.request_focus(0) and focused.size() == 2, "a task pointing nowhere: %s" % [focused])
	check(not d.request_focus(7) and not d.request_focus(-1), "a row that isn't there")
	# collapse from the header button (and O, through toggle_collapsed): only the header, the count with it
	var head := d.find_child("ObjectivesHeader", true, false) as Button
	head.pressed.emit()
	check(d.is_collapsed() and collapsed == [true] and header() == "OBJECTIVES · 1/3 >", "collapsed: %s %s" % [collapsed, header()])
	check(not (d.find_child("Tasks", true, false) as Control).visible and not (d.find_child("Toast", true, false) as Control).visible,
			"the tasks showed while collapsed")
	# the tasks follow the world underneath
	d.update_from_snap(snap("farmer", {"tick": 72, "place": "field", "activity": "work", "work": {"source": 3, "progress": 1, "of": 4}}), 0,
			[ev(504, 72, "produce", 0, {"food": 2, "source": 3})])
	check(completed.size() == 2 and header() == "OBJECTIVES · 2/3 >", "collapsed, a completion: %s %s" % [completed, header()])
	d.toggle_collapsed()
	check(not d.is_collapsed() and collapsed == [true, false] and header() == "OBJECTIVES · 2/3 v", "opened: %s" % header())
	d.set_collapsed(false)
	check(collapsed.size() == 2, "set_collapsed to the same state emitted")


func _test_unseen() -> void:
	# P0-3: a task completed while the deck is out of sight (under the stall's page; the Journal, the maps, the menu,
	# the vignette) is ticked and said at once (task_completed: the chime and the map's celebrate), but its moment
	# waits for the deck to be seen: however long it is away, the slot holds its ticked task and no toast runs
	# unseen; seen again, "Completed: ..." and the hold runs from then. A new day drops what was never seen.
	fresh()
	var ask := {"from": 6, "name": "Saro Talenba", "action": "give_food", "until": 90, "says": "Could you spare a loaf?"}
	var at := {"tick": 70, "place": "market", "asks": [ask], "present": [person(6)]}
	d.update_from_snap(snap("crafter", at, [ev(610, 30, "produce", 0, {"coin": 2})]), 0)
	check(task("work")["title"] == "Trade or use your craft" and task("social")["title"] == "Answer Saro",
			"the tasks to complete: %s / %s" % [task("work"), task("social")])
	d.visible = false
	var sale := ev(620, 71, "receipt", 0, {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"axe": 1}, "coin": 3})
	d.update_from_snap(snap("crafter", at.merged({"tick": 71}, true), [ev(610, 30, "produce", 0, {"coin": 2})]), 0, [sale])
	var wk := task("work")
	check(wk["done"] and completed == [["work:trade:crafter", "Trade or use your craft"]], "a sale out of sight: %s %s" % [wk, completed])
	check(wk["detail"] == "Trade made", "a sale out of sight, its detail: %s" % wk)
	check(d.unseen().size() == 1 and foot() == Deck.HINT, "the sale's moment ran unseen: %s / %s" % [d.unseen(), foot()])
	later(10.0)
	check(task("work")["done"] and task("work")["title"] == "Trade or use your craft", "the slot moved on unseen: %s" % task("work"))
	var yes := ev(621, 72, "receipt", 0, {"action": "agree", "ok": true, "to": 6})
	d.update_from_snap(snap("crafter", at.merged({"tick": 72}, true), [ev(610, 30, "produce", 0, {"coin": 2})]), 0, [yes])
	check(task("work")["done"] and task("work")["title"] == "Trade or use your craft" and task("social")["done"]
			and d.unseen().size() == 2 and completed.size() == 2, "a view moved an unseen slot on: %s / %s" % [task("work"), d.unseen()])
	later(30.0)
	check(foot() == Deck.HINT and task("social")["done"], "an unseen toast or slot moved: %s / %s" % [foot(), task("social")])
	d.visible = true
	check(d.unseen().is_empty() and foot().begins_with("Completed: ") and foot().ends_with(" · +1 more"),
			"seen again: %s / %s" % [d.unseen(), foot()])
	check(foot() == "Completed: Trade or use your craft · +1 more", "the first seen: %s" % foot())
	later(Deck.HOLD_S - 0.5)
	check(task("work")["done"] and task("work")["title"] == "Trade or use your craft", "the hold ran from before it was seen: %s" % task("work"))
	later(1.0)
	check(not task("work")["done"] and task("work")["title"] != "Trade or use your craft" and not task("social")["done"],
			"the seen tasks never moved on: %s / %s" % [task("work"), task("social")])
	check(completed.size() == 2, "completed twice: %s" % [completed])
	# out of sight past midnight: what was never seen goes with the day, and the new day's tasks are dealt
	fresh()
	d.update_from_snap(snap("crafter", at, [ev(610, 30, "produce", 0, {"coin": 2})]), 0)
	d.visible = false
	d.update_from_snap(snap("crafter", at.merged({"tick": 71}, true), [ev(610, 30, "produce", 0, {"coin": 2})]), 0, [sale])
	check(d.unseen().size() == 1, "the sale wasn't held: %s" % [d.unseen()])
	d.update_from_snap(snap("crafter", {"tick": PER_DAY + 50, "place": "market"}), 0)
	check(d.unseen().is_empty() and not task("work")["done"], "a new day kept yesterday's unseen task: %s / %s" % [d.unseen(), task("work")])
	d.visible = true
	check(foot() == Deck.HINT, "a new day's deck said yesterday's completion: %s" % foot())
	# a deck nobody parented (no tree) is never out of sight: its moment runs as it always did
	var loose = Deck.new()
	loose.now_fn = func(): return clock[0]
	loose.visible = false
	loose.update_from_snap(snap("crafter", at, [ev(610, 30, "produce", 0, {"coin": 2})]), 0)
	loose.update_from_snap(snap("crafter", at.merged({"tick": 71}, true), [ev(610, 30, "produce", 0, {"coin": 2})]), 0, [sale])
	check(loose.unseen().is_empty() and task("work", loose)["done"], "a loose deck held its completion: %s" % [loose.unseen()])
	loose.free()
	for x in details.duplicate():
		if str(x).begins_with("Saro Talenba ") and str(x).ends_with(" · Y or N"):
			details.erase(x)  # an ask's own words may run past the row; the tooltip holds them whole


func _test_ask_dodge() -> void:
	# §1.5 #7: the ask's banner (top centre, up to 548 px wide) and the deck (276 px at the right) meet below about
	# 1152 px for a long ask (ASK_GAP kept between them): there the deck starts ASK_GAP below the banner, which keeps
	# the top. A short ask, a wide screen or no ask leaves the deck at the top.
	var long_at := func(w: float) -> Rect2: return Rect2(Vector2((w - 548.0) / 2.0, 14.0), Vector2(548.0, 92.0))
	check(Deck.top_for(1024.0, long_at.call(1024.0)) == 14.0 + 92.0 + Deck.ASK_GAP, "a long ask at 1024: %s"
			% Deck.top_for(1024.0, long_at.call(1024.0)))
	check(Deck.top_for(1151.0, long_at.call(1151.0)) > Deck.MARGIN and Deck.top_for(1152.0, long_at.call(1152.0)) == Deck.MARGIN,
			"the boundary: %s %s" % [Deck.top_for(1151.0, long_at.call(1151.0)), Deck.top_for(1152.0, long_at.call(1152.0))])
	check(Deck.top_for(1600.0, long_at.call(1600.0)) == Deck.MARGIN, "a long ask at 1600 moved the deck")
	check(Deck.top_for(1024.0, Rect2(Vector2(412, 14), Vector2(200, 66))) == Deck.MARGIN, "a short ask moved the deck")
	check(Deck.top_for(1024.0, Rect2()) == Deck.MARGIN, "no ask moved the deck")
	for size in [Vector2(1024, 640), Vector2(1600, 900)]:
		ui.size = size
		fresh()
		d.update_from_snap(snap("farmer"), 0)
		var banner: Rect2 = long_at.call(size.x)
		d.dodge(banner)
		await process_frame
		var r: Rect2 = d.get_global_rect()
		check(not r.intersects(banner), "%s: the deck %s under the ask %s" % [size, r, banner])
		check(is_equal_approx(r.position.y, Deck.MARGIN) == (size.x >= 1152.0), "%s: the deck's top %s" % [size, r.position.y])
		d.dodge(Rect2())
		await process_frame
		check(is_equal_approx(d.get_global_rect().position.y, Deck.MARGIN), "%s: the ask went and the deck stayed down" % size)
	ui.size = Vector2(1280, 800)


func _test_layout() -> void:
	# a busy deck: a debt part paid, a shift under way, an ask waiting
	var owed := contract(500, 40, 5, 0, {"coin": 6})
	var part := ev(501, 41, "receipt", 5, {"action": "give_coin", "ok": true, "to": 0, "coin": 2, "toward": [500, 0], "pays": 2})
	var busy := snap("farmer", {"place": "field", "activity": "work", "work": {"source": 3, "progress": 1, "of": 4, "kind": "plot"},
			"asks": [{"from": 6, "name": "Saro Talenba", "action": "give_food", "until": 90, "says": "Could you spare a loaf of bread for my family tonight?"}]},
			[owed, part])
	for size in [Vector2(1280, 800), Vector2(1024, 640)]:
		ui.size = size
		fresh()
		d.update_from_snap(busy, 0)
		await process_frame
		await process_frame
		var r: Rect2 = d.get_global_rect()
		var w: float = size.x
		var h: float = size.y
		check(r.position.x >= w - 300.0 - 0.5 and r.end.x <= w - 14.0 + 0.5, "%s: the deck's x %s" % [size, r])
		check(r.position.y >= 14.0 - 0.5 and r.end.y <= 260.0, "%s: the deck's y %s" % [size, r])
		check(absf(r.size.x - 276.0) <= 1.0, "%s: the deck is %s wide" % [size, r.size.x])
		for region in [Rect2(24, 24, 176, 60), Rect2(20, h - 46, 140, 30), Rect2(w - 330, h - 290, 316, 230)]:
			check(not r.intersects(region), "%s: the deck %s covers check_frame's %s" % [size, r, region])
		# words: every title and detail the deck said fits its row; 7:1 and 4.5:1 on the plate, through the flash
		var title := d.find_child("Task0", true, false).find_child("Title", true, false) as Label
		var detail := d.find_child("Task0", true, false).find_child("Detail", true, false) as Label
		var room := title.size.x
		check(room >= 200.0, "%s: the rows are %s wide" % [size, room])
		for s in titles:
			check(Look.width(s, Look.FS_SMALL + 1, Look.bold()) <= room + 0.5, "a title is cut short: %s" % s)
		for s in details:
			check(Look.width(s, Look.FS_SMALL) <= room + 0.5, "a detail is cut short: %s" % s)
		var plate := Look.plate_under(Color.WHITE)
		check(Look.contrast(title.get_theme_color("font_color"), plate) >= 7.0, "a title's contrast")
		check(Look.contrast(detail.get_theme_color("font_color"), plate) >= 4.5, "a detail's contrast")
		var peak := plate.blend(Deck.flash_fill(0.0))
		check(Deck.flash_fill(0.0).a > 0.0 and Deck.flash_fill(1.0).a == 0.0, "the flash")
		check(Look.contrast(Look.TEXT, peak) >= 7.0 and Look.contrast(Look.GOOD, peak) >= 7.0 and Look.contrast(Look.MUTED, peak) >= 4.5,
				"the words through the flash: %.2f %.2f %.2f" % [Look.contrast(Look.TEXT, peak), Look.contrast(Look.GOOD, peak),
				Look.contrast(Look.MUTED, peak)])
		var lit := plate.blend(Deck.HOVER_FILL)
		check(Look.contrast(Look.TEXT, lit) >= 7.0 and Look.contrast(Look.MUTED, lit) >= 4.5, "the words under the pointer")
		check(Look.contrast(Look.DOCK_BRACKET, plate) >= 7.0, "the header's gold")
		var panel := d.get_theme_stylebox("panel") as StyleBoxFlat
		check(panel != null and panel.bg_color.a >= Look.PLATE_ALPHA - 0.001 and panel.bg_color.r == Look.INK.r, "the deck's plate")
		# nothing in it takes the keys
		var all: Array = d.find_children("*", "Control", true, false)
		all.append(d)
		check(all.size() > 10 and all.all(func(c): return c.focus_mode == Control.FOCUS_NONE), "a Control in the deck takes the keys")
		check(d.find_children("*", "BaseButton", true, false).size() == 1, "the deck's buttons")
		# Wave B (03 §2.5): the stakes line, the village's custom as winter nears at its longest, over the tasks and in
		# the foot's stead: the deck still ends above MAX_BOTTOM (and clear of check_frame's regions); a completion's
		# toast takes the stakes line's room at its height (the rows stay put, the card no taller), then the line is
		# back; 4.5:1 on the plate, the toast's green too; never a key-taker or a button
		var toast_l := d.find_child("Toast", true, false) as Control
		var sl := d.find_child("StakesLine", true, false) as Label
		check(sl != null and not sl.visible and d.stakes_line() == "", "%s: a stakes line before any was set" % size)
		var stake := Almanac.custom_line(100, 100, 2)
		check(stake == "Winter in 2 days · neighbours lay in 100 food on harvest day · you hold 100", "the longest stake: %s" % stake)
		d.set_stakes(stake)
		await process_frame
		await process_frame
		r = d.get_global_rect()
		check(sl.visible and sl.text == stake and d.stakes_line() == stake and not toast_l.visible, "%s: the stakes line in the foot's stead" % size)
		check(r.end.y <= Deck.MAX_BOTTOM and absf(r.size.x - 276.0) <= 1.0, "%s: the deck with its stakes line: %s" % [size, r])
		var sr: Rect2 = sl.get_global_rect()
		var row0: Rect2 = (d.find_child("Task0", true, false) as Control).get_global_rect()
		check(r.encloses(sr) and sr.end.y <= row0.position.y and sl.get_line_count() <= 2,
				"%s: the stakes line %s (%d lines) in the deck %s" % [size, sr, sl.get_line_count(), r])
		check(Look.contrast(sl.get_theme_color("font_color"), plate) >= 4.5, "the stakes line's contrast")
		var kept := ev(502, 70, "kept", 5, {"contract": 500, "clause": 0, "to": 0, "gives": {"coin": 6}})
		var busy_later := snap("farmer", {"tick": 70, "place": "field", "activity": "work", "work": {"source": 3, "progress": 1, "of": 4, "kind": "plot"},
				"asks": [{"from": 6, "name": "Saro Talenba", "action": "give_food", "until": 90, "says": "Could you spare a loaf of bread for my family tonight?"}]},
				[owed, part])
		d.update_from_snap(busy_later, 0, [kept])
		await process_frame
		await process_frame
		var rt: Rect2 = d.get_global_rect()
		check(completed.size() == 1 and sl.visible and sl.text == "Completed: Collect 4 coin from Nebane" and foot() == sl.text and not toast_l.visible,
				"%s: a completion's toast in the stakes line's room: %s / %s" % [size, sl.text, completed])
		check(rt.end.y <= Deck.MAX_BOTTOM and is_equal_approx(sl.get_global_rect().size.y, sr.size.y)
				and is_equal_approx((d.find_child("Task0", true, false) as Control).get_global_rect().position.y, row0.position.y),
				"%s: the toast moved the rows or ran the deck to %s (stakes %s, then %s)" % [size, rt, sr, sl.get_global_rect()])
		check(Look.contrast(sl.get_theme_color("font_color"), plate) >= 4.5 and sl.get_theme_color("font_color") == Look.GOOD, "the toast's green")
		for region in [Rect2(24, 24, 176, 60), Rect2(20, h - 46, 140, 30), Rect2(w - 330, h - 290, 316, 230)]:
			check(not rt.intersects(region), "%s: the deck and its stakes line %s cover check_frame's %s" % [size, rt, region])
		check(sl.focus_mode == Control.FOCUS_NONE and sl.mouse_filter == Control.MOUSE_FILTER_IGNORE
				and d.find_children("*", "BaseButton", true, false).size() == 1, "%s: the stakes line takes the keys or the pointer" % size)
		d.toggle_collapsed()
		check(d.is_collapsed() and not sl.visible and not toast_l.visible, "%s: a collapsed deck's stakes line" % size)
		d.toggle_collapsed()
		check(sl.visible and not toast_l.visible, "%s: the stakes line back with the tasks" % size)
		later(Deck.TOAST_S + 0.2)
		await process_frame
		check(sl.visible and sl.text == stake and sl.get_theme_color("font_color") == Look.WARM and is_equal_approx(sl.modulate.a, 1.0)
				and sl.custom_minimum_size.y == 0.0 and not toast_l.visible and foot() == Deck.HINT, "%s: the stakes line after the toast: %s" % [size, sl.text])
		d.set_stakes("")
		check(not sl.visible and d.stakes_line() == "" and toast_l.visible and foot() == Deck.HINT, "%s: no stakes line, the hint back" % size)
		d.set_stakes(stake)
		d.reset()
		check(d.stakes_line() == "" and not sl.visible and toast_l.visible, "%s: a reset kept the stakes line" % size)


func _test_parents() -> void:
	# no parent at all: it still reads and follows
	var loose = Deck.new()
	loose.now_fn = func(): return clock[0]
	loose.update_from_snap(snap("crafter"), 0)
	check(loose.tasks_snapshot().size() == 3 and task("work", loose)["title"] == "Work at the workshop bench", "a deck with no parent")
	loose.toggle_collapsed()
	check(loose.is_collapsed(), "a deck with no parent doesn't collapse")
	loose.free()
	# under a CanvasLayer: the screen's top right
	var layer := CanvasLayer.new()
	root.add_child(layer)
	var under = Deck.new()
	under.now_fn = func(): return clock[0]
	layer.add_child(under)
	under.update_from_snap(snap("trader"), 0)
	await process_frame
	await process_frame
	var vw: float = root.get_visible_rect().size.x
	var r: Rect2 = under.get_global_rect()
	check(absf(r.end.x - (vw - 14.0)) <= 1.0 and absf(r.position.y - 14.0) <= 1.0, "under a CanvasLayer: %s in %s" % [r, vw])
	layer.free()
	d.free()
	d = null
