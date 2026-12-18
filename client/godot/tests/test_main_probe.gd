# Headless, no server (the frames are handed to the real client by hand):
#   godot --headless --path client/godot --script res://tests/test_main_probe.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --intro 1
# The real client's first minute by hand (main.tscn, ctl_inhabitant.gd, live_client.gd), for Client PR A's P0-1 to
# P0-4, over the engine's own welcome (tests/fixtures/arrival-welcome.json: villager 0, a crafter, at the plaza),
# given goods and a goods stall here:
# 1. the welcome and its backlog: caught up, the opening vignette open, the objectives deck hidden under it;
# 2. Enter puts the vignette away: the deck shows, the page already has the keys (so in a browser the first map
#    click after it walks, P0-1) and the first minute's pulse starts;
# 3. at the market, the stall's page hides the deck; a sale there completes the deck's trade task out of sight: the
#    page's foot says the sale from its receipt, the beat has one sound (the task's chime), and the task waits
#    ticked and unseen past its hold; the page put away, the deck says it (P0-3);
# 4. a drop within the catch-up's second after a second welcome: the recap is up, no vignette opens over it then
#    or once the recap is put away, and a rejoin on the same page lands on the map (P0-2);
# 5. one tick's mixed batch (a deal of yours and a yes): one sound for the beat, the loudest of those asked (P0-4b);
# 6. a woodcutter in the woods: the deck's work row walks to the tree it means and starts it on arrival, leaves it be
#    while you work it (§1.5 #3); a full tree says why in plain words on arrival, and so does the engine's refusal
#    (§1.5 #2).
# Exits 1 on any failure.
extends SceneTree

const FIXTURE := "res://tests/fixtures/arrival-welcome.json"
const LiveClient := preload("res://scripts/live_client.gd")
const Sfx := preload("res://scripts/sfx.gd")
const TaskDeck := preload("res://scripts/task_deck.gd")

var main: Node
var ctl
var bad := []
var welcome := {}
var backlog := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a := OS.get_cmdline_user_args()
	if not ("--inhabit" in a and "--intro" in a):
		printerr("usage: ... --script res://tests/test_main_probe.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --intro 1")
		quit(1)
		return
	welcome = JSON.parse_string(FileAccess.get_file_as_string(FIXTURE))
	# goods and a goods stall (its acts name a good): an axe in the crafter's hands, which the stall at the market buys
	welcome["world"]["goods"] = [
		{"id": "axe", "label": "axe", "plural": "axes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["woodcutter"]},
		{"id": "hoe", "label": "hoe", "plural": "hoes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]}]
	welcome["verbs"]["act"]["good"] = ["axe", "hoe"]
	welcome["view"]["goods"] = {"axe": 1}
	var me := int(welcome["world"]["me"]["id"])
	# today's backlog: a shift already worked this morning, so the deck's work task is the market's (trade or use
	# your craft), which a sale at the stall completes
	backlog = [{"id": 400, "kind": "produce", "tick": 40, "origin": "rule", "actor": me, "data": {"coin": 2}}]
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)
	_run.call_deferred()


func _frame(m: Dictionary) -> void:
	## A frame as the server would send it, through the client's own reading of it.
	var out := m.duplicate(true)
	out["protocol"] = LiveClient.PROTOCOL
	ctl.client._handle(JSON.stringify(out))


func _chunk(evs: Array) -> void:
	_frame({"type": "events", "events": evs})


func _view(tick: int, extra := {}) -> Dictionary:
	var v: Dictionary = welcome["view"].duplicate(true)
	v["tick"] = tick
	v.merge(extra, true)
	return v


func _tick(tick: int, evs: Array, v: Dictionary) -> void:
	_frame({"type": "tick", "tick": tick, "events": evs, "view": v})


func _task(slot: String) -> Dictionary:
	for t in ctl.deck.tasks_snapshot():
		if t["slot"] == slot:
			return t
	return {}


func _focus(slot: String) -> bool:
	## A click on the deck's row for `slot`, as the deck answers one.
	for i in ctl.deck._tasks.size():
		if str((ctl.deck._tasks[i] as Dictionary).get("slot", "")) == slot:
			return ctl.deck.request_focus(i)
	return false


func _toast() -> String:
	return str(ctl.deck.find_child("Toast", true, false).text)


func _enter() -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = KEY_ENTER
	ev.physical_keycode = KEY_ENTER
	ev.pressed = true
	return ev


func _run() -> void:
	await process_frame
	await process_frame
	ctl = main.get("ctl")
	if ctl == null or ctl.client == null or not ctl.intro_on or ctl.deck == null or ctl.stall == null:
		printerr("FAIL: no inhabitant controller in the clean view with the opening vignette on")
		quit(1)
		return
	# the dead socket (port 9) fails before any welcome: wait for it, so that no drop lands mid-run
	var waited := 0.0
	while not ctl.client._closed and waited < 5.0:
		await create_timer(0.1).timeout
		waited += 0.1
	ctl.client._closed = true
	var me := int(welcome["world"]["me"]["id"])
	var tick := int(welcome["view"]["tick"])

	# 1. The welcome and its backlog: caught up, the vignette open over the map, the deck hidden under it.
	_frame(welcome)
	check(not ctl.arc.recap_open(), "the dead socket's recap outlived the welcome")
	_chunk(backlog)
	check(ctl._caught_up, "the backlog didn't catch up")
	check(ctl.intro.is_open() and ctl.intro.visible, "the vignette didn't open on arrival")
	check(not ctl.deck.visible, "the deck shows over the vignette")
	check(_task("work").get("title", "") == "Trade or use your craft", "the deck's work task: %s" % _task("work"))

	# 2. Enter puts it away: the deck shows, the page has the keys, the first minute's pulse starts.
	check(ctl.intro.handle_key(_enter()), "Enter wasn't the vignette's")
	check(not ctl.intro.is_open(), "Enter didn't put the vignette away")
	check(ctl.deck.visible, "the deck didn't show once the vignette went")
	check(ctl.nav._web_focused, "putting the vignette away didn't give the page the keys (P0-1)")
	check(not ctl.nav.consume_web_focus(true), "the first map click after the vignette would be swallowed in a browser (P0-1)")
	check(ctl.orient_at >= 0.0, "the first minute's pulse didn't start")
	await create_timer(0.5).timeout  # the vignette's fade

	# 3. At the market, the stall's page: the deck hides; a sale completes the deck's trade task out of sight.
	var market := {"place": "market", "pos": [14, 0], "present": [], "activity": "shop",
			"stall": {"axe": 2, "hoe": 1}, "prices": {"axe": 4, "hoe": 4}, "sell_prices": {"axe": 3, "hoe": 3},
			"offer": {"buy_at_stall": ["axe", "hoe"], "sell_at_stall": ["axe"]}}
	_tick(tick + 1, [], _view(tick + 1, market))
	await process_frame
	ctl.stall.open()
	check(ctl.stall.is_open(), "the stall's page didn't open at the market")
	check(not ctl.deck.visible, "the deck shows under the stall's page")
	await process_frame
	ctl.sfx.history.clear()
	var sale := {"id": 900, "kind": "receipt", "tick": tick + 2, "origin": "player", "actor": me,
			"data": {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"axe": 1}, "coin": 3}}
	_tick(tick + 2, [sale], _view(tick + 2, market.merged({"goods": {}, "coin": 12, "stall": {"axe": 3, "hoe": 1}}, true)))
	var asked: Array = ctl._wanted_sounds.duplicate()
	await process_frame
	check(ctl.stall.foot_text() == "Sold 1 axe · +3 coin", "the stall's foot after the sale: '%s'" % ctl.stall.foot_text())
	var wk := _task("work")
	check(wk.get("done", false) and str(wk.get("title", "")) == "Trade or use your craft", "the sale didn't tick the trade task: %s" % wk)
	check(ctl.deck.unseen().size() == 1, "the trade task isn't waiting to be seen: %s" % [ctl.deck.unseen()])
	check(_toast() != "Completed: Trade or use your craft", "the deck's toast ran under the stall's page")
	check(asked.has("task_done") and asked.has("stall_bell") and ctl.sfx.history == ["task_done"],
			"the sale's beat: asked %s, heard %s" % [asked, ctl.sfx.history])
	await create_timer(TaskDeck.HOLD_S + 0.7).timeout
	wk = _task("work")
	check(wk.get("done", false) and str(wk.get("title", "")) == "Trade or use your craft" and ctl.deck.unseen().size() == 1,
			"the unseen task moved on under the stall's page: %s" % wk)
	ctl.stall.close()
	check(ctl.deck.visible, "the deck didn't come back with the stall's page put away")
	check(_toast() == "Completed: Trade or use your craft", "the deck didn't say the sale's task once seen: '%s'" % _toast())
	check(ctl.deck.unseen().is_empty() and ctl.stall.foot_text() == "", "after the page went: %s / '%s'" % [ctl.deck.unseen(), ctl.stall.foot_text()])

	# 4. A drop within the catch-up's second after a second welcome: the recap, and no vignette over it.
	_frame(welcome)
	ctl.client.failed.emit("closed 1006 ")
	await create_timer(1.3).timeout
	check(ctl._caught_up, "the catch-up timer didn't run")
	check(ctl.arc.recap_open(), "no recap after the drop")
	check(not ctl.intro.is_open() and not ctl.intro.visible, "the vignette opened over the recap (P0-2)")
	check(ctl.intro.mouse_filter == Control.MOUSE_FILTER_IGNORE, "the put-away vignette takes clicks: %d" % ctl.intro.mouse_filter)
	check(not ctl.intro_on, "a drop left the vignette to come")
	ctl.arc.hide_recap()
	ctl._sync_deck_and_intro([])
	check(not ctl.intro.is_open(), "the vignette opened once the recap was put away")
	# a rejoin on this page is no arrival: the map, the deck, no vignette
	_frame(welcome)
	_chunk(backlog)
	check(ctl._caught_up and not ctl.intro.is_open() and ctl.deck.visible, "a rejoin: caught up %s, vignette %s, deck %s"
			% [ctl._caught_up, ctl.intro.is_open(), ctl.deck.visible])

	# 5. One tick's mixed batch: a deal of yours and your yes; one sound for the beat, the loudest asked.
	await process_frame
	ctl.sfx.history.clear()
	check(ctl._wanted_sounds.is_empty() and not ctl._sound_queued, "a sound still waits: %s" % [ctl._wanted_sounds])
	var deal := {"id": 910, "kind": "deal", "tick": tick + 1, "origin": "player", "actor": me,
			"data": {"move": "offer", "ok": true, "from": me, "to": 3, "gives": {"coin": 2}, "gets": {"food": 1}}}
	var yes := {"id": 911, "kind": "receipt", "tick": tick + 1, "origin": "player", "actor": me,
			"data": {"action": "agree", "ok": true, "why": "said yes", "to": 6}}
	_tick(tick + 1, [deal, yes], _view(tick + 1))
	asked = ctl._wanted_sounds.duplicate()
	check(asked.has("sparkle") and asked.has("click") and asked.size() >= 2, "the batch's sounds: %s" % [asked])
	check(ctl.sfx.history.is_empty(), "a batch sound played before its beat was over: %s" % [ctl.sfx.history])
	await process_frame
	check(ctl.sfx.history.size() == 1 and ctl.sfx.history[0] == Sfx.loudest(asked),
			"the beat's sound: asked %s, heard %s" % [asked, ctl.sfx.history])
	check(ctl._wanted_sounds.is_empty() and not ctl._sound_queued, "the beat's sounds weren't let go")

	# 6. A woodcutter in the woods, the world running: the deck's work row walks you to the tree it means (not the
	# empty one) and starts it as you get there, and leaves it be while you're at it; a tree that can't be worked
	# says why in plain words, on arrival and in the engine's refusal.
	var wc: Dictionary = welcome.duplicate(true)
	wc["paused"] = false  # the fixture's world is paused, and a paused world doesn't walk you anywhere
	wc["world"]["me"]["role"] = "woodcutter"
	wc["world"]["sources"] = [
		{"kind": "tree", "name": "timber tree", "label": "cut wood", "doing": "cutting wood", "job": "woodcutter",
				"place": "woods", "room": 2, "stock": 4, "effort": 300},
		{"kind": "plot", "name": "field plot", "label": "work the plot", "doing": "working the plot", "job": "farmer",
				"place": "field", "room": 2, "effort": 300}]
	var t6 := tick + 40
	var tree := {"id": 21, "kind": "tree", "pos": [-10, -36], "stock": 3, "room": 2, "working": 0}
	wc["view"].merge({"tick": t6, "place": "woods", "pos": [-10, -40], "present": [], "activity": "work", "sources": [tree,
			{"id": 22, "kind": "tree", "pos": [-18, -46], "stock": 0, "room": 2, "working": 0}]}, true)
	var wv: Dictionary = wc["view"]
	_frame(wc)
	_tick(t6, [], wv)
	await process_frame
	check(_task("work").get("target", {}) == {"place": "woods"}, "a woodcutter's work task: %s" % _task("work"))
	check(_focus("work") and str(ctl.nav.goal.get("kind", "")) == "source" and int(ctl.nav.goal.get("id", -1)) == 21,
			"the work row didn't walk to the tree: %s" % ctl.nav.goal)
	# beside it now, and it's yours to work (same frame: the walk itself isn't under test)
	_tick(t6 + 1, [], wv.merged({"tick": t6 + 1, "pos": [-10, -37], "offer": {"work_at": [21]}}, true))
	await process_frame
	await process_frame
	check(ctl.nav.goal.is_empty() and str(ctl.pending.get("label", "")) == "Cut wood",
			"arriving didn't start the tree: goal %s, pending %s" % [ctl.nav.goal, ctl.pending])
	# at it: the row leaves the work be (no second work_at)
	_tick(t6 + 2, [], wv.merged({"tick": t6 + 2, "pos": [-10, -37], "offer": {"work_at": [21]},
			"work": {"source": 21, "kind": "tree", "progress": 30, "of": 300}}, true))
	check(ctl.pending.is_empty(), "the start's receipt didn't land: %s" % ctl.pending)
	check(_focus("work") and ctl.pending.is_empty() and ctl.nav.goal.is_empty(),
			"a click on the row while at the tree: pending %s, goal %s" % [ctl.pending, ctl.nav.goal])
	# the tree full: the row still walks there, and on arrival the client says why
	_tick(t6 + 3, [], wv.merged({"tick": t6 + 3, "pos": [-10, -37], "offer": {"work_at": []},
			"sources": [tree.merged({"working": 2}, true), wv["sources"][1]]}, true))
	check(_focus("work") and int(ctl.nav.goal.get("id", -1)) == 21, "the row's walk to a full tree: %s" % ctl.nav.goal)
	await process_frame
	await process_frame
	var full_line := "Can't cut wood: it's full, with no room for another worker."
	check(ctl.nav.goal.is_empty() and ctl.chat_lines.any(func(l): return str(l).contains(full_line)),
			"a full tree on arrival: goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(-3)])
	# the engine's refusal says it the same way
	var no := {"id": 930, "kind": "receipt", "tick": t6 + 4, "origin": "player", "actor": me,
			"data": {"action": "work_at", "ok": false, "why": "nothing left", "source": 21, "kind": "tree"}}
	_tick(t6 + 4, [no], wv.merged({"tick": t6 + 4, "pos": [-10, -37], "offer": {"work_at": []}}, true))
	var feed: String = ctl.ui["feed"].get_parsed_text()
	check(feed.contains("Can't cut wood: it's empty, with nothing left to work."), "the engine's refusal: '%s'" % feed.right(240))

	if bad.is_empty():
		print("main probe: ok (the vignette on arrival and the deck under it; Enter, the deck, the keys; the stall's sale"
				+ " ticked out of sight, its foot, one chime, said once seen; a drop: the recap, no vignette; one sound a beat;"
				+ " the work row: to the tree, started on arrival, left be while at it, why not in plain words)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
