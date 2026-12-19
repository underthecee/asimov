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
# Throughout 1 to 6 the fixture is an E155 world (no year, no tithe's terms, no chest, no standing): no almanac row, no
# forecast, no stakes line, no notice board on E, and across a day no dawn card with nothing to say.
# 7. Aorangi Wave B in an E156 world (welcome.world.year and .tithe, view.chest, view.standing): the status plate's
#    season clause and the tithe's forecast from 18:00, the deck's stakes line within MAX_BOTTOM; past midnight the dawn
#    card (the deck under it), an act or a step putting it away, a page over its slot holding it; the notice board on
#    E's list, put away by E or walking off; the journal's tallies and signs (no tier word, no count) and day-book; the
#    recap's chronicle; the tithe's and the alms' ledger cues; a drop putting the card and the board away at once.
# 8. The menu up as the backlog comes in: the vignette waits and comes as the menu goes; a step out, no vignette.
# Exits 1 on any failure.
extends SceneTree

const FIXTURE := "res://tests/fixtures/arrival-welcome.json"
const LiveClient := preload("res://scripts/live_client.gd")
const Sfx := preload("res://scripts/sfx.gd")
const TaskDeck := preload("res://scripts/task_deck.gd")
const Almanac := preload("res://scripts/almanac.gd")
const Look := preload("res://scripts/game_look.gd")
const PD := 144  # the fixture's ticks_per_day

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
	return _key(KEY_ENTER)


func _key(code: Key) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.pressed = true
	return ev


func _at(base: Dictionary, tick: int, extra := {}) -> Dictionary:
	## A welcome's view `base` at `tick`, with `extra` over it.
	var v: Dictionary = base.duplicate(true)
	v["tick"] = tick
	v.merge(extra, true)
	return v


func _e_at(action: String) -> int:
	## E's list, opened now: the index of its pick for `action`, or -1 (the list left open).
	ctl._e_key()
	for i in ctl.e_items.size():
		if str(ctl.e_items[i].get("action", "")) == action:
			return i
	return -1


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
	# E155 (this world sends no year, no tithe's terms, no chest and no standing): no almanac row, no forecast, no
	# stakes line, no dawn card or board, nothing guessed
	check(ctl.almanac_rows().is_empty() and ctl.tithe_text() == "" and ctl.stakes_text() == "" and ctl.deck.stakes_line() == "",
			"an E155 world's almanac: %s, '%s', '%s'" % [ctl.almanac_rows(), ctl.tithe_text(), ctl.deck.stakes_line()])
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and not ctl.board.is_open() and ctl.chest_read.is_empty()
			and ctl.signs_seen.is_empty() and ctl.purse == {tick: int(welcome["view"]["coin"])},
			"an E155 arrival: dawn %s, board %s, chest %s, signs %s, purse %s" % [ctl.dawn.is_open(), ctl.board.is_open(), ctl.chest_read,
			ctl.signs_seen, ctl.purse])

	# 2. Enter puts it away: the deck shows, the page has the keys, the first minute's pulse starts.
	check(ctl.intro.handle_key(_enter()), "Enter wasn't the vignette's")
	check(not ctl.intro.is_open(), "Enter didn't put the vignette away")
	check(ctl.deck.visible, "the deck didn't show once the vignette went")
	check(ctl.nav._web_focused, "putting the vignette away didn't give the page the keys (P0-1)")
	check(not ctl.nav.consume_web_focus(true), "the first map click after the vignette would be swallowed in a browser (P0-1)")
	check(ctl.orient_at >= 0.0, "the first minute's pulse didn't start")
	await create_timer(0.5).timeout  # the vignette's fade
	# E155: E's list at the plaza holds no notice board (the view sends no chest's reading)
	var bi := _e_at("notice_board")
	check(bi < 0 and not ctl.e_items.is_empty(), "an E155 E list: %s" % [ctl.e_items.map(func(x): return x["label"])])
	ctl._e_key()
	check(ctl.e_items.is_empty(), "E again left the list up")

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
	# Arrival race: arriving at a tree while the final walk step is still in flight waits for the confirming view
	# instead of refusing locally with "it's too far".
	_tick(t6 + 5, [], wv.merged({"tick": t6 + 5, "pos": [-10, -39], "offer": {"work_at": []}}, true))
	var chats_before: int = ctl.chat_lines.size()
	ctl.walking = true
	ctl.client.walks["w-race-1"] = Vector2i(-10, -37)
	ctl._nav_arrived({"kind": "source", "id": 21})
	check(int(ctl._source_walk.get("id", -1)) == 21 and ctl.pending.is_empty(),
			"stale-view arrival didn't wait: _source_walk %s, pending %s" % [ctl._source_walk, ctl.pending])
	check(not ctl.chat_lines.slice(chats_before).any(func(l): return str(l).contains("too far")),
			"stale-view arrival refused early: %s" % [ctl.chat_lines.slice(chats_before)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 5, "pos": [-10, -38], "offer": {"work_at": []}}, true)})
	check(int(ctl._source_walk.get("id", -1)) == 21 and ctl.pending.is_empty(),
			"intermediate walk view shouldn't trigger work_at yet: _source_walk %s, pending %s" % [ctl._source_walk, ctl.pending])
	check(not ctl.chat_lines.slice(chats_before).any(func(l): return str(l).contains("too far")),
			"intermediate walk view refused early: %s" % [ctl.chat_lines.slice(chats_before)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 5, "pos": [-10, -37], "offer": {"work_at": [21]}}, true)})
	_frame({"type": "ack", "id": "w-race-1", "status": "applied"})
	check(ctl._source_walk.is_empty() and str(ctl.pending.get("label", "")) == "Cut wood",
			"confirming walk view didn't start tree: _source_walk %s, pending %s" % [ctl._source_walk, ctl.pending])
	check(not ctl.chat_lines.slice(chats_before).any(func(l): return str(l).contains("too far")),
			"stale-view workable arrival said too far: %s" % [ctl.chat_lines.slice(chats_before)])
	ctl.walking = false
	ctl.client.walks.clear()
	ctl.pending = {}
	# Full tree, stale view on arrival: waits for the confirming view, then prints the full reason (not "too far").
	var full_src: Array = [tree.merged({"working": 2}, true), wv["sources"][1]]
	_tick(t6 + 6, [], wv.merged({"tick": t6 + 6, "pos": [-10, -39], "offer": {"work_at": []}, "sources": full_src}, true))
	var chats_full: int = ctl.chat_lines.size()
	ctl.walking = true
	ctl.client.walks["w-race-2"] = Vector2i(-10, -37)
	ctl._nav_arrived({"kind": "source", "id": 21})
	check(int(ctl._source_walk.get("id", -1)) == 21, "full-tree stale arrival didn't wait: %s" % ctl._source_walk)
	check(not ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains("too far")),
			"full-tree stale arrival refused early: %s" % [ctl.chat_lines.slice(chats_full)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 6, "pos": [-10, -37], "offer": {"work_at": []}, "sources": full_src}, true)})
	_frame({"type": "ack", "id": "w-race-2", "status": "applied"})
	check(ctl._source_walk.is_empty() and ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains(full_line)),
			"full-tree confirming view didn't report full: _source_walk %s, chat %s" % [ctl._source_walk, ctl.chat_lines.slice(chats_full)])
	check(not ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains("too far")),
			"full-tree confirming view said too far: %s" % [ctl.chat_lines.slice(chats_full)])
	ctl.walking = false
	ctl.client.walks.clear()
	ctl.pending = {}
	# E155 across a day: no year, no tithe and nothing else to say, so no dawn card; no almanac row, no stakes line
	_tick(PD + 2, [], wv.merged({"tick": PD + 2, "pos": [-10, -37], "offer": {"work_at": []}}, true))
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and ctl.almanac_rows().is_empty() and ctl.deck.stakes_line() == "",
			"an E155 dawn: open %s, cards %s, almanac %s, stakes '%s'" % [ctl.dawn.is_open(), ctl.dawn.cards, ctl.almanac_rows(), ctl.deck.stakes_line()])

	# 7. E156: a world that sends the year and the tithe's terms (welcome.world.year and .tithe), the chest's reading at
	# the plaza (view.chest) and the households' signs (view.standing). Day 4, winter two days off.
	var w7: Dictionary = welcome.duplicate(true)
	w7["world"]["year"] = {"yields": [4, 4, 4, 4, 5, 0, 0], "prices": [3, 4, 5, 6]}
	w7["world"]["tithe"] = {"rate_pct": 15, "free": 10}
	var d4 := 3 * PD
	w7["view"].merge({"tick": d4 + 60, "coin": 30, "food": 3}, true)
	var v7: Dictionary = w7["view"]
	var clock := [500.0]
	ctl.dawn.now_fn = func(): return clock[0]
	_frame(w7)
	_chunk([{"id": 1000, "kind": "produce", "tick": d4 + 40, "origin": "rule", "actor": me, "data": {"coin": 2}}])
	await process_frame
	await process_frame
	check(ctl._caught_up and not ctl.intro.is_open() and not ctl.dawn.is_open() and ctl.deck.visible,
			"an E156 arrival on Day 4: caught up %s, vignette %s, dawn %s, deck %s" % [ctl._caught_up, ctl.intro.is_open(), ctl.dawn.is_open(), ctl.deck.visible])
	var muted: Color = Almanac.tone_color("muted")
	check(ctl.almanac_rows() == [["Winter in 2 days", muted]], "the status plate's almanac on Day 4: %s" % [ctl.almanac_rows()])
	var stake4 := "Winter in 2 days · neighbours lay in 12 food on harvest day · you hold 3"
	check(ctl.deck.stakes_line() == stake4 and (ctl.deck.find_child("StakesLine", true, false) as Control).visible,
			"the deck's stakes line on Day 4: '%s'" % ctl.deck.stakes_line())
	check(ctl.deck.get_global_rect().end.y <= TaskDeck.MAX_BOTTOM, "the deck with its stakes line ends at %s" % ctl.deck.get_global_rect().end.y)
	# the tithe's forecast from 18:00: the view's own (view.tithe) where it sends one, else the terms on your coin
	_tick(d4 + 100, [], _at(v7, d4 + 100, {"tithe": {"at": 4 * PD, "coin": 4}}))
	check(ctl.tithe_text() == "" and ctl.almanac_rows().size() == 1, "a forecast before 18:00: '%s'" % ctl.tithe_text())
	_tick(d4 + 108, [], _at(v7, d4 + 108))
	check(ctl.almanac_rows() == [["Winter in 2 days", muted], ["Tithe at midnight: 3 coin", Look.MUTED]],
			"18:00's forecast on 30 coin: %s" % [ctl.almanac_rows()])
	_tick(d4 + 109, [], _at(v7, d4 + 109, {"tithe": {"at": 4 * PD, "coin": 4}}))
	check(ctl.tithe_text() == "Tithe at midnight: 4 coin", "the view's own forecast: '%s'" % ctl.tithe_text())
	# midnight: its own tick's view comes before the tithe is stepped (the card waits a tick for it); then the dawn
	# card in the deck's slot, the deck hidden, its lines from what this body holds; the tithe's ledger cue
	var d5 := 4 * PD
	_tick(d5, [], _at(v7, d5))
	check(not ctl.dawn.is_open(), "the dawn card came up before midnight's tithe")
	var tithe5 := {"id": 1001, "kind": "tithe", "tick": d5, "origin": "rule", "actor": me, "data": {"coin": 3}}
	_tick(d5 + 1, [tithe5], _at(v7, d5 + 1, {"coin": 27}))
	var said: Array = ctl.dawn.lines_now().map(func(l): return str(l["text"]))
	check(ctl.dawn.is_open() and ctl.dawn.visible and ctl.dawn.day_shown() == 4 and not ctl.deck.visible,
			"Day 5's dawn card: open %s, deck %s" % [ctl.dawn.is_open(), ctl.deck.visible])
	check(said == ["Overnight you paid 3 coin to the village chest.", "Harvest day · neighbours lay in 12 food for winter · you hold 3."],
			"Day 5's dawn lines: %s" % [said])
	check(str(ctl.ledger_cue.get("text", "")) == "Paid 3 coin to the village chest" and str(ctl.ledger_cue.get("tone", "")) == "muted",
			"the tithe's ledger cue: %s" % [ctl.ledger_cue])
	check(ctl.almanac_rows() == [["Harvest day · winter tomorrow", Almanac.tone_color("warm")]]
			and ctl.deck.stakes_line() == "Harvest day · neighbours lay in 12 food for winter · you hold 3",
			"harvest day's almanac and stakes: %s / '%s'" % [ctl.almanac_rows(), ctl.deck.stakes_line()])
	# an act under way as it came up leaves it; your next act puts it away, and the deck comes back as it goes
	ctl.client.act("rest")
	check(ctl.dawn._state == "open", "an act in the card's first half second put it away")
	clock[0] += 1.0
	ctl.client.act("rest")
	check(ctl.dawn._state == "fading" and ctl.dawn.is_open() and not ctl.deck.visible, "your act and the card: %s, deck %s" % [ctl.dawn._state, ctl.deck.visible])
	clock[0] += 0.3
	ctl.dawn._process(0.0)
	check(not ctl.dawn.is_open() and ctl.deck.visible, "the deck didn't come back as the card went: card %s, deck %s" % [ctl.dawn._state, ctl.deck.visible])
	check(ctl.dawn.cards.keys() == [4] and (ctl.dawn.cards[4] as Array).size() == 2, "the card kept for Day 5: %s" % [ctl.dawn.cards])
	# the plaza's chest (view.chest): the notice board on E's list; its page in the stall's slot, the deck hidden; E puts
	# it away (and opens no list); walking off with it open puts it away; the reading kept for the journal; real E156
	# signs ({event, tick, kind, word, with, family} with no `line` or `house`)
	var signs := [
		{"family": 2, "word": "well", "event": 1003, "tick": d5 + 19, "kind": "kept", "with": 6},
		{"family": 1, "word": "well", "event": 1004, "tick": d5 + 20, "kind": "give_food", "with": 3}]
	var standing := {"tier": "trusted", "cloud": "warm", "households_other": 8317, "spoken_of": 6143, "signs": signs}
	var owed5 := {"id": 1002, "kind": "contract", "tick": d5 + 10, "origin": "mind", "actor": me, "data": {"parties": [me, 6],
			"clauses": [{"by": me, "to": 6, "kind": "hand", "what": {"coin": 2}, "due": d5 + 108, "state": "open"}]}}
	var kept5 := {"id": 1003, "kind": "kept", "tick": d5 + 19, "origin": "rule", "actor": me,
			"data": {"contract": 1002, "clause": 0, "to": 6, "gives": {"coin": 2}}}
	var gift5 := {"id": 1004, "kind": "receipt", "tick": d5 + 20, "origin": "player", "actor": me,
			"data": {"action": "give_food", "ok": true, "why": "gave", "to": 3, "food": 1}}
	_tick(d5 + 20, [owed5, kept5, gift5], _at(v7, d5 + 20, {"coin": 25, "chest": {"coin": 312, "tithe_last": 41}, "standing": standing}))
	check(ctl.chest_read == {"chest": 312, "tick": d5 + 20} and ctl.signs_seen.size() == 2, "the chest's reading and the signs: %s / %s"
			% [ctl.chest_read, ctl.signs_seen])
	bi = _e_at("notice_board")
	check(bi >= 0 and str(ctl.e_items[bi]["label"]) == "Read the notice board", "no notice board on the plaza's E list: %s"
			% [ctl.e_items.map(func(x): return x["label"])])
	if bi >= 0:
		ctl._e_pick(bi)
	check(ctl.board.is_open() and ctl.e_items.is_empty() and not ctl.deck.visible, "the board: open %s, deck %s" % [ctl.board.is_open(), ctl.deck.visible])
	check(ctl.board.lines_now() == ["Village chest: 312 coin", "Tithes last night: 41 coin", "Your tithes this year: 3 coin"],
			"the board's lines: %s" % [ctl.board.lines_now()])
	ctl._game_input(_key(KEY_E))
	check(not ctl.board.is_open() and ctl.e_items.is_empty() and ctl.deck.visible, "E over the board: board %s, E list %s, deck %s"
			% [ctl.board.is_open(), ctl.e_items.size(), ctl.deck.visible])
	bi = _e_at("notice_board")
	if bi >= 0:
		ctl._e_pick(bi)
	check(ctl.board.is_open(), "the board didn't open again")
	_tick(d5 + 21, [], _at(v7, d5 + 21, {"coin": 25, "place": "market"}))
	check(not ctl.board.is_open() and ctl.deck.visible and ctl.chest_read == {"chest": 312, "tick": d5 + 20},
			"walking off with the board open: board %s, deck %s, reading %s" % [ctl.board.is_open(), ctl.deck.visible, ctl.chest_read])
	# the journal: your word's tallies and the households' signs, never a tier or a count; the Household tab's day with
	# its dawn card, and the chest's last reading away from the plaza
	ctl.journal.open_page("promises")
	var pt: String = ctl.journal._body.text
	check("Your word: 1 kept · 0 late · 0 broken · 0 made good" in pt
			and "The Kaorri house: You gave Roellen food (Day 5, 03:20)." in pt
			and "The Talenba house: You kept your word to Saro (Day 5, 03:10)." in pt,
			"the Promises tab: %s" % pt.left(500))
	for w in ["trusted", "8317", "6143", "tier", "standing"]:
		check(not w in pt.to_lower(), "the Promises tab says %s" % w)
	ctl.journal.open_page("household")
	var ht: String = ctl.journal._body.text
	check("Chest 312 coin · read Day 5, 03:20" in ht and "[b]Day 5[/b]" in ht and "Overnight you paid 3 coin to the village chest." in ht,
			"the Household tab: %s" % ht.left(600))
	ctl.journal.close_page()
	# the recap's chronicle under its counts: what turned, your days; no standing in it
	ctl.arc.show_recap(false)
	var recap: String = ctl.arc._recap_text.text
	check("[b]What turned[/b]" in recap and "[b]Your days[/b]" in recap and "Day 5 · " in recap
			and "You gave Roellen food." in recap and not "A first sign from a household" in recap
			and not "8317" in recap and not "trusted" in recap,
			"the recap's chronicle: %s" % recap.right(600))
	ctl.arc.hide_recap()
	# Day 6, winter: the card; the notice board over its slot holds it unseen, and it comes back as the board goes; a
	# step puts it away; no stakes line in winter; the alms' ledger cue
	var d6 := 5 * PD
	var tithe6 := {"id": 1010, "kind": "tithe", "tick": d6, "origin": "rule", "actor": me, "data": {"coin": 2}}
	_tick(d6 + 1, [tithe6], _at(v7, d6 + 1, {"coin": 23, "chest": {"coin": 300}}))
	said = ctl.dawn.lines_now().map(func(l): return str(l["text"]))
	check(ctl.dawn.is_open() and ctl.dawn.day_shown() == 5 and said.has("Overnight you paid 2 coin to the village chest.") and said.has("Winter · 2 days left."),
			"Day 6's dawn card: open %s, %s" % [ctl.dawn.is_open(), said])
	check(ctl.deck.stakes_line() == "" and ctl.almanac_rows() == [["Winter · 2 days left", Almanac.tone_color("dim")]],
			"winter's stakes line and almanac: '%s' %s" % [ctl.deck.stakes_line(), ctl.almanac_rows()])
	bi = _e_at("notice_board")
	if bi >= 0:
		ctl._e_pick(bi)
	check(ctl.board.is_open() and ctl.dawn.is_waiting() and not ctl.dawn.visible and not ctl.deck.visible,
			"the board over the dawn card: board %s, card %s (visible %s), deck %s" % [ctl.board.is_open(), ctl.dawn._state, ctl.dawn.visible, ctl.deck.visible])
	var deck_flips := [0]
	var watch_flip := func():
		if ctl.deck.visible:
			deck_flips[0] += 1
	ctl.deck.visibility_changed.connect(watch_flip)
	ctl._escape()
	ctl.deck.visibility_changed.disconnect(watch_flip)
	check(deck_flips[0] == 0 and not ctl.board.is_open() and ctl.dawn.is_open() and ctl.dawn.visible and not ctl.deck.visible,
			"the board put away: flips %d, card %s, deck %s" % [deck_flips[0], ctl.dawn._state, ctl.deck.visible])
	clock[0] += 1.0
	ctl.client.walk(Vector2i(-4, 0))
	clock[0] += 0.3
	ctl.dawn._process(0.0)
	check(not ctl.dawn.is_open() and ctl.deck.visible, "a step didn't put the card away: %s, deck %s" % [ctl.dawn._state, ctl.deck.visible])
	var alms6 := {"id": 1011, "kind": "alms", "tick": d6 + 2, "origin": "rule", "actor": me, "data": {"coin": 1, "chest": 299}}
	_tick(d6 + 2, [alms6], _at(v7, d6 + 2, {"coin": 24}))
	check(str(ctl.ledger_cue.get("text", "")) == "The chest paid 1 coin toward your food" and str(ctl.ledger_cue.get("tone", "")) == "good",
			"the alms' ledger cue: %s" % [ctl.ledger_cue])
	# Day 7: the card up and the board open over it when the connection ends: both put away at once
	var d7 := 6 * PD
	_tick(d7 + 1, [{"id": 1020, "kind": "tithe", "tick": d7, "origin": "rule", "actor": me, "data": {"coin": 2}}],
			_at(v7, d7 + 1, {"coin": 22, "chest": {"coin": 290}}))
	bi = _e_at("notice_board")
	if bi >= 0:
		ctl._e_pick(bi)
	check(ctl.board.is_open() and ctl.dawn.is_waiting(), "Day 7: board %s, card %s" % [ctl.board.is_open(), ctl.dawn._state])
	ctl.client.failed.emit("closed 1006 ")
	check(not ctl.board.is_open() and ctl.dawn._state == "closed" and not ctl.dawn.visible, "the drop: board %s, card %s" % [ctl.board.is_open(), ctl.dawn._state])
	ctl.arc.hide_recap()
	ctl.dawn.now_fn = Callable()

	# 8. The menu up as the welcome's backlog comes in: the vignette waits for it and comes as the menu goes (not on a
	# next tick, which a paused world never sends); a menu pick that steps out has the recap up first, and no vignette
	ctl.intro_on = true
	_frame(welcome)
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and ctl.almanac_rows().is_empty() and ctl.deck.stakes_line() == ""
			and ctl.signs_seen.is_empty() and ctl.chest_read.is_empty() and ctl.purse.size() == 1 and ctl.tasks_by_day.is_empty(),
			"an E155 welcome after an E156 one kept something: cards %s, almanac %s, signs %s, chest %s, purse %s" % [ctl.dawn.cards,
			ctl.almanac_rows(), ctl.signs_seen, ctl.chest_read, ctl.purse])
	ctl.arc.toggle_menu()
	_chunk(backlog)
	check(ctl._caught_up and ctl.arc.menu_open() and not ctl.intro.is_open() and ctl._intro_held,
			"the vignette and the menu: menu %s, vignette %s, held %s" % [ctl.arc.menu_open(), ctl.intro.is_open(), ctl._intro_held])
	ctl._escape()
	check(not ctl.arc.menu_open() and not ctl.intro.is_open(), "the vignette came before the menu's close was done")
	await process_frame
	check(ctl.intro.is_open() and ctl.intro.visible and not ctl._intro_held and not ctl.deck.visible,
			"the vignette didn't come as the menu went: open %s, held %s, deck %s" % [ctl.intro.is_open(), ctl._intro_held, ctl.deck.visible])
	check(ctl.intro.handle_key(_enter()) and not ctl.intro.is_open() and ctl.deck.visible, "Enter after the menu: vignette %s, deck %s"
			% [ctl.intro.is_open(), ctl.deck.visible])
	await create_timer(0.5).timeout  # the vignette's fade
	ctl.intro_on = true
	_frame(welcome)
	ctl.arc.toggle_menu()
	_chunk(backlog)
	ctl.arc._menu_pick("out")
	await process_frame
	await process_frame
	check(ctl.arc.recap_open() and not ctl.intro.is_open() and not ctl.intro.visible, "a step out from the menu: recap %s, vignette %s"
			% [ctl.arc.recap_open(), ctl.intro.is_open()])
	ctl.arc.hide_recap()

	if bad.is_empty():
		print("main probe: ok (the vignette on arrival and the deck under it; Enter, the deck, the keys; the stall's sale"
				+ " ticked out of sight, its foot, one chime, said once seen; a drop: the recap, no vignette; one sound a beat;"
				+ " the work row: to the tree, started on arrival, left be while at it, why not in plain words; E155: no almanac,"
				+ " no stakes, no board, no dawn card; E156: the season and the forecast, the stakes line, the dawn card and its"
				+ " dismissal, the board on E and off on E, the journal's tallies and signs without a tier or a count, the day-book,"
				+ " the recap's chronicle, a drop; the menu holds the vignette and lets it come as it goes)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
