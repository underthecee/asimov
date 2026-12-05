# Headless, against a running live server started paused and stepped to a waking hour:
#   godot --headless --path client/godot --script res://tests/test_gives_live.gd -- --url ws://127.0.0.1:8765/ --inhabit AGENT
# C1 and C3 in the real client (main.tscn and ctl_inhabitant.gd), on the server's own view; the rules alone are in
# test_hold_menu.gd. C1: with the pointer on "What you can do", a person's row keeps every button in its slot when
# the server stops offering one (that one greyed), and closes up once the pointer leaves. C3: the first press of
# "give coin" sends nothing and says what it would give; the second sends it, and the coin goes. C3 after 67's AI
# playtest: the button names the count it gives ("give 3 coin", a meal's price), and so does its confirm; the
# receipt's coin is that count. C1 after 67's AI playtest: a line that opens with the name of someone other than the
# picked listener waits, with the mismatch said; Say again sends it to the one picked. Exits 1 on any failure or timeout.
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
		0:  # someone the server lets us give coin to, with a row of three or more buttons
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
				_fail("nobody to give coin to in the server's offer: %s" % [v["offer"]])
				return true
			name_of = str(ctl.names.get(to, ""))
			coin0 = int(v["coin"])
			# Review of #150: with Plan ahead on, the first press arms the give too, and neither queues nor sends it
			ctl.ui["ahead"].set_pressed_no_signal(true)
			ctl._choose("give_coin", to, "", "Give coin to " + name_of)
			if not ctl.plan_q.is_empty() or not ctl.pending.is_empty() or str(ctl.armed.get("action", "")) != "give_coin":
				_fail("with Plan ahead on, the first press of give coin went: plan %s, pending %s, armed %s"
						% [ctl.plan_q, ctl.pending, ctl.armed])
				return true
			ctl.ui["ahead"].set_pressed_no_signal(false)
			ctl.armed = {}
			ctl._choose("give_coin", to, "", "Give coin to " + name_of)
			if not ctl.pending.is_empty() or str(ctl.armed.get("action", "")) != "give_coin":
				_fail("the first press of give coin sent it: pending %s, armed %s" % [ctl.pending, ctl.armed])
				return true
			var said := str(ctl.ui["feed"].get_parsed_text())
			var price := int(v["food_price"])
			if not said.contains("Give %s %d coin, a meal's price? Press \"give %d coin\" again to give it." % [name_of, price, price]):
				_fail("the first press said nothing of what it would give")
				return true
			ctl._choose("give_coin", to, "", "Give coin to " + name_of)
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
					# C3: what the button said is what went (a "started" gift sets off and gives on arrival)
					if str(e["data"].get("why", "")) == "gave" and int(e["data"].get("coin", -1)) != int(v["food_price"]):
						_fail("the button said give %d coin, and %s went" % [int(v["food_price"]), e["data"].get("coin")])
						return true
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
			var coin_b := row_was.filter(func(x): return x[0].contains("coin"))
			if coin_b.is_empty() or coin_b[0][0] != "give %d coin" % int(v["food_price"]):
				_fail("the coin button doesn't name what it gives: %s (a meal's price is %d)" % [row_was, int(v["food_price"])])
				return true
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
			phase = 5
		5:  # C1 after 67's AI playtest: a line addressed by name to someone other than the picked listener waits
			if not ctl.pending.is_empty():
				return false
			var ids: Array = ctl.hearers()
			if ids.is_empty():
				return false
			var listener := int(ids[0])
			var own := str(ctl.names.get(listener, "")).split(" ")[0]
			var other := -1
			for id in ctl.names:
				var nm := str(ctl.names[id])
				if int(id) != listener and int(id) != int(ctl.client.me["id"]) and nm.split(" ")[0] != own:
					other = int(id)
					break
			if other < 0:
				_fail("nobody else's name to address a line to")
				return true
			var line := "%s, are you there?" % str(ctl.names[other]).split(" ")[0]
			ctl.talk.pick(listener)
			ctl.ui["talk_line"].text = line
			ctl._refresh_talk()
			ctl._say()
			var said := str(ctl.ui["feed"].get_parsed_text())
			if not ctl.pending.is_empty() or str(ctl.ui["talk_line"].text) != line:
				_fail("a line addressed to %s went to %s on the first Say: pending %s" % [ctl.names[other], ctl.names[listener], ctl.pending])
				return true
			if not said.contains("Not said yet: your line speaks to %s but would go to %s." % [ctl.names[other], ctl.names[listener]]):
				_fail("the mismatch wasn't said")
				return true
			ctl._say()
			if int(ctl.pending.get("say_to", -1)) != listener:
				_fail("Say again didn't send the line to the one picked: pending %s" % [ctl.pending])
				return true
			print("gives live: ok (the second press sent %s a meal's price in coin; their row held %d buttons under the pointer, then closed up; a line addressed to %s waited, then went to %s on Say again)"
					% [name_of, row_was.size(), ctl.names[other], ctl.names[listener]])
			quit(0)
			phase = -1
	return false
