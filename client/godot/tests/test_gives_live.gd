# Headless, against a running live server started paused and stepped to a waking hour:
#   godot --headless --path client/godot --script res://tests/test_gives_live.gd -- --url ws://127.0.0.1:8765/ --inhabit AGENT
# C1 and C3 in the real client (main.tscn and ctl_inhabitant.gd), on the server's own view; the rules alone are in
# test_hold_menu.gd. C1: with the pointer on "What you can do", a person's row keeps every button in its slot when
# the server stops offering one (that one greyed), and closes up once the pointer leaves. C3: the first press of
# "give a coin" sends nothing and says what it would give; the second sends it, and the coin goes. Exits 1 on any
# failure or timeout.
extends SceneTree

var main: Node
var ctl
var phase := 0
var started := 0
var to := -1
var coin0 := -1
var name_of := ""
var row_was := []
var gone := ""


func _init() -> void:
	started = Time.get_ticks_msec()
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)


func _fail(why: String) -> void:
	printerr("FAIL: ", why)
	quit(1)
	phase = -1


func _row(t: int) -> HFlowContainer:
	## The live row of villager t in "What you can do" (rows already queued to be freed are skipped).
	for c in ctl.ui["menu"].get_children():
		if not c is HFlowContainer or c.is_queued_for_deletion() or c.get_child_count() == 0 or not c.get_child(0) is Label:
			continue
		var head := str(c.get_child(0).text)
		if head == name_of + ":" or head.begins_with(name_of + " ("):
			return c
	return null


func _buttons(r: HFlowContainer) -> Array:
	return r.get_children().filter(func(b): return b is Button).map(func(b): return [str(b.text), b.disabled])


func _process(_delta: float) -> bool:
	if phase < 0:
		return true
	if Time.get_ticks_msec() - started > 60000:
		_fail("timed out in phase %d (to %d, coin %d, pending %s, last events %s)" % [phase, to, coin0, ctl.pending,
				ctl.client.seen_events.slice(-3)])
		return true
	if ctl == null:
		ctl = main.get("ctl") if main.is_inside_tree() else null
		return false
	var v: Dictionary = ctl.client.view
	if v.is_empty() or v.get("asleep", true) or ctl._menu_key == "":
		return false
	match phase:
		0:  # someone the server lets us give a coin to, with a row of three or more buttons
			ctl.hover_forced = 0
			var here: Array = v.get("present", []).map(func(p): return int(p["id"]))
			var gives: Array = v["offer"].get("give_coin", []).map(func(x): return int(x))
			gives.sort_custom(func(x, y): return int(here.has(x)) > int(here.has(y)))  # one here takes it at once
			for t in gives:
				var acts: Array = v["offer"].keys().filter(func(a): return int(t) in v["offer"][a].map(func(x): return int(x)))
				if acts.size() >= 3 and int(v["coin"]) >= int(v["food_price"]):
					to = int(t)
					break
			if to < 0:
				_fail("nobody to give a coin to in the server's offer: %s" % [v["offer"]])
				return true
			name_of = str(ctl.names.get(to, ""))
			coin0 = int(v["coin"])
			# Review of #150: with Plan ahead on, the first press arms the give too, and neither queues nor sends it
			ctl.ui["ahead"].set_pressed_no_signal(true)
			ctl._choose("give_coin", to, "", "Give a coin to " + name_of)
			if not ctl.plan_q.is_empty() or not ctl.pending.is_empty() or str(ctl.armed.get("action", "")) != "give_coin":
				_fail("with Plan ahead on, the first press of give a coin went: plan %s, pending %s, armed %s"
						% [ctl.plan_q, ctl.pending, ctl.armed])
				return true
			ctl.ui["ahead"].set_pressed_no_signal(false)
			ctl.armed = {}
			ctl._choose("give_coin", to, "", "Give a coin to " + name_of)
			if not ctl.pending.is_empty() or str(ctl.armed.get("action", "")) != "give_coin":
				_fail("the first press of give a coin sent it: pending %s, armed %s" % [ctl.pending, ctl.armed])
				return true
			var said := str(ctl.ui["feed"].get_parsed_text())
			if not said.contains("Give %s %d coin, a meal's price? Press \"give a coin\" again to give it." % [name_of, int(v["food_price"])]):
				_fail("the first press said nothing of what it would give")
				return true
			ctl._choose("give_coin", to, "", "Give a coin to " + name_of)
			if ctl.pending.is_empty() or not ctl.armed.is_empty():
				_fail("the second press didn't send the coin: pending %s, armed %s" % [ctl.pending, ctl.armed])
				return true
			phase = 1
		1:  # the server took it: the coin went, or (to someone not here) the gift set off to them
			if not ctl.pending.is_empty() and not ctl.pending.has("event"):
				return false
			# the server took the act and said so: the coin went ("gave"), or the gift set off to them ("started")
			var got := false
			for e in ctl.client.seen_events:
				if e["kind"] == "receipt" and str(e["data"].get("action", "")) == "give_coin" and e["data"].get("ok", false):
					got = true
			if not got:
				return false
			# C1: the pointer on the list, and the server stops offering the first button of their row
			ctl.hover_forced = 1
			ctl._hold_menu()
			phase = 2
		2:
			var r := _row(to)
			if r == null:
				_fail("no row for %s" % name_of)
				return true
			row_was = _buttons(r)
			var first: String = ctl.row_slots[to][0]
			gone = first
			var w: Dictionary = v.duplicate(true)
			w["offer"][first] = w["offer"][first].filter(func(x): return int(x) != to)
			ctl.client.view = w
			ctl._rebuild_menu()
			phase = 3
		3:
			var r := _row(to)
			var now := _buttons(r) if r != null else []
			if now.size() != row_was.size() or now.map(func(x): return x[0]) != row_was.map(func(x): return x[0]):
				_fail("the row moved under the pointer: %s, was %s" % [now, row_was])
				return true
			if not now[0][1]:
				_fail("the button the server stopped offering isn't greyed: %s" % [now])
				return true
			ctl.hover_forced = 0  # the pointer leaves: the row closes up
			ctl._hold_menu()
			phase = 4
		4:
			var r := _row(to)
			var now := _buttons(r) if r != null else []
			if now.size() != row_was.size() - 1 or now.map(func(x): return x[0]) != row_was.slice(1).map(func(x): return x[0]):
				_fail("off the list the row didn't close up: %s, was %s" % [now, row_was])
				return true
			print("gives live: ok (the second press sent %s a coin; their row held %d buttons under the pointer, then closed up)"
					% [name_of, row_was.size()])
			quit(0)
			phase = -1
	return false
