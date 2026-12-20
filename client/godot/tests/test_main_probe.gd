# Headless, no server (the frames are handed to the real client by hand):
#   godot --headless --path client/godot --script res://tests/test_main_probe.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --intro 1
# The real client's first minute by hand (main.tscn, ctl_inhabitant.gd, live_client.gd), for Client PR A's P0-1 to
# P0-4, over the engine's own welcome (tests/fixtures/arrival-welcome.json: villager 0, a crafter, at the plaza),
# given goods and a goods stall here. Talk is typed and the world is clicked (2026-12-19), and every click here goes
# through the controller's own input (_game_input, then _click) at a point the map drew:
# 1. the welcome and its backlog: caught up, the opening vignette open; no objectives deck, arrival card or story line
#    in the clean view, and none of the E list's, the deal's or the ask banner's parts;
# 2. Enter puts the vignette away: the page already has the keys (so in a browser the first map click after it walks,
#    P0-1); E, Y, N, H and the digits do nothing; the keys at the foot are Enter, WASD, M and J; a click on someone in
#    earshot opens the conversation on them, its line taking the keys, no button on it; a click on a thing in reach
#    picks it up at once;
# 3. at the market, a click on the goods stall opens its page; a sale there: the page's foot says it from its receipt,
#    one sound for the beat;
# 4. a drop within the catch-up's second after a second welcome: the recap is up, no vignette opens over it then
#    or once the recap is put away, and a rejoin on the same page lands on the map (P0-2);
# 5. one tick's mixed batch (a deal of yours and a yes): one sound for the beat, the loudest of those asked (P0-4b);
# 6. a woodcutter in the woods: a click on the tree walks you to it and starts it on arrival, and leaves it be while
#    you work it (§1.5 #3); a full tree says why in plain words on arrival, and so does the engine's refusal (§1.5 #2);
#    an arrival while the last step is on its way waits for its view.
# Throughout 1 to 6 the fixture is an E155 world (no year, no tithe's terms, no chest, no standing): no almanac row, no
# forecast, no notice board drawn, and across a day no dawn card with nothing to say.
# 7. Aorangi Wave B in an E156 world (welcome.world.year and .tithe, view.chest, view.standing): the status plate's
#    season clause and the tithe's forecast from 18:00; past midnight the dawn card, an act or a step putting it away,
#    a page over its slot holding it; the notice board drawn at the plaza, opened by a click on it and put away by Esc
#    or walking off (E is no key, 2026-12-20); the journal's tallies and signs (no tier word, no count) and day-book;
#    the recap's chronicle; the tithe's and the alms' ledger cues; a drop putting the card and the board away at once.
# 8. The menu up as the backlog comes in: the vignette waits and comes as the menu goes; a step out, no vignette.
# 9. Esc mid-walk with real keys (through main.gd): a click on someone in earshot opens the talk, its way out shown while
#    its line has the keys, and walks you up; one Esc closes it and stops the walk, so arriving opens nothing and takes
#    no keys; after a line sent on the way, arriving leaves the keys with your feet; Esc on the chat line alone, no menu.
#    Playtest P2-6: that Esc stops the talk's own walk up: still with the stage turned to whom a line on the way named,
#    and a call after the one it was with as they walk off (PR #317 note 1: arriving opens nothing), but never a walk
#    up to someone else (a hail to someone walking by).
# Exits 1 on any failure.
extends SceneTree

const FIXTURE := "res://tests/fixtures/arrival-welcome.json"
const LiveClient := preload("res://scripts/live_client.gd")
const Sfx := preload("res://scripts/sfx.gd")
const TaskDeck := preload("res://scripts/task_deck.gd")
const Almanac := preload("res://scripts/almanac.gd")
const Look := preload("res://scripts/game_look.gd")
const ClickNav := preload("res://scripts/click_nav.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const MapView := preload("res://scripts/map_view.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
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


func _frames(n := 3) -> void:
	## A few frames, so the map draws the view just taken (map_view.frame: what a click finds).
	for _i in n:
		await process_frame


func _drawn(what: String) -> Rect2:
	## Where the map drew the goods stall or the notice board this frame (map_view.frame), or Rect2().
	return main.get("map").frame.get(what, Rect2())


func _box(spots: Dictionary, id: int) -> Rect2:
	## A few pixels round where the map drew thing or source `id` (its ids may have come through JSON), or Rect2().
	for k in spots:
		if typeof(k) in [TYPE_INT, TYPE_FLOAT] and int(k) == id:
			return Rect2((spots[k] as Vector2) - Vector2(2, 2), Vector2(4, 4))
	return Rect2()


func _body(id: int) -> Rect2:
	## Villager `id`'s body as the map drew it (ClickNav's BODY_W either side of the feet, BODY_H up), or Rect2().
	var frame: Dictionary = main.get("map").frame
	var k := float(frame.get("k", 1.0))
	var feet: Dictionary = frame.get("feet", {})
	for f in feet:
		if int(f) == id:
			var at: Vector2 = feet[f]
			return Rect2(at - Vector2(ClickNav.BODY_W * k, ClickNav.BODY_H * k), Vector2(2.0 * ClickNav.BODY_W * k, ClickNav.BODY_H * k))
	return Rect2()


func _click_on(kind: String, box: Rect2, id := -1) -> bool:
	## A left click on the map, through the controller's own input, at the first point of a grid over `box` where
	## ClickNav.pick finds `kind` (and `id`, if given): false with none.
	var map = main.get("map")
	if box.size.x <= 0.0:
		return false
	for fy in [0.5, 0.3, 0.7, 0.15, 0.85]:
		for fx in [0.5, 0.3, 0.7, 0.15, 0.85]:
			var at: Vector2 = box.position + box.size * Vector2(fx, fy)
			var p: Dictionary = ClickNav.pick(at, map.frame, int(ctl.client.me["id"]), ctl.hearers(), ctl.client.view.get("things", []),
					map.frame.get("goods_stall", Rect2()), ctl.client.view.get("sources", []), map.frame.get("notice_board", Rect2()))
			if str(p["kind"]) == kind and (id < 0 or int(p["id"]) == id):
				var ev := InputEventMouseButton.new()
				ev.button_index = MOUSE_BUTTON_LEFT
				ev.pressed = true
				ev.position = at
				ctl._game_input(ev)
				return true
	return false


func _mounted(script: Script) -> int:
	## How many nodes in the tree run `script`.
	var n := 0
	var stack: Array = [root]
	while not stack.is_empty():
		var x: Node = stack.pop_back()
		if x.get_script() == script:
			n += 1
		stack.append_array(x.get_children())
	return n


func _enter() -> InputEventKey:
	return _key(KEY_ENTER)


func _key(code: Key, down := true) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.pressed = down
	return ev


func _at(base: Dictionary, tick: int, extra := {}) -> Dictionary:
	## A welcome's view `base` at `tick`, with `extra` over it.
	var v: Dictionary = base.duplicate(true)
	v["tick"] = tick
	v.merge(extra, true)
	return v


func _run() -> void:
	await process_frame
	await process_frame
	ctl = main.get("ctl")
	if ctl == null or ctl.client == null or not ctl.intro_on or ctl.stall == null or ctl.convo == null:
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

	# 1. The welcome and its backlog: caught up, the vignette open over the map; no deck, card or story line, and none
	# of the list's, the deal's or the ask banner's parts.
	_frame(welcome)
	check(not ctl.arc.recap_open(), "the dead socket's recap outlived the welcome")
	_chunk(backlog)
	check(ctl._caught_up, "the backlog didn't catch up")
	check(ctl.intro.is_open() and ctl.intro.visible, "the vignette didn't open on arrival")
	check(_mounted(TaskDeck) == 0 and _mounted(ConvoStage) == 1 and _mounted(Pockets) == 1, "the clean view's pages: deck %d, stage %d, pockets %d"
			% [_mounted(TaskDeck), _mounted(ConvoStage), _mounted(Pockets)])
	for gone in ["deck", "card", "brief_on", "thread_now", "talked_to", "orient_at", "e_head", "deal", "words_only"]:
		check(ctl.get(gone) == null, "the controller still keeps %s" % gone)
	for gone in ["_answer_ask", "_e_for_thing", "_deal_pick", "_deal_show", "_deal_back", "_deal_send", "_sync_deck_and_intro", "_on_task_focus"]:
		check(not ctl.has_method(gone), "the controller still has %s()" % gone)
	for gone in ["_ask_rect", "_e_rect", "_brief_rect", "_e_at", "_hud_rect"]:
		check(main.get("map").get(gone) == null, "the map still keeps %s" % gone)
	check(ctl.has_method("_click") and main.get("map").get("_hints_rect") != null, "has_method or get finds nothing")
	for gone in ["_chips", "_starter_row", "_deal_chips", "starters"]:
		check(ctl.convo.get(gone) == null, "the stage still has %s" % gone)
	# E155 (this world sends no year, no tithe's terms, no chest and no standing): no almanac row, no forecast, no
	# dawn card or board, nothing guessed
	check(ctl.almanac_rows().is_empty() and ctl.tithe_text() == "", "an E155 world's almanac: %s, '%s'" % [ctl.almanac_rows(), ctl.tithe_text()])
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and not ctl.board.is_open() and ctl.chest_read.is_empty()
			and ctl.signs_seen.is_empty() and ctl.purse == {tick: int(welcome["view"]["coin"])},
			"an E155 arrival: dawn %s, board %s, chest %s, signs %s, purse %s" % [ctl.dawn.is_open(), ctl.board.is_open(), ctl.chest_read,
			ctl.signs_seen, ctl.purse])

	# 2. Enter puts it away: the page has the keys; the keys that were a list's, an ask's or a card's do nothing; the
	# foot's keys; a click on someone opens the talk, a click on a thing in reach does what it is for.
	check(ctl.intro.handle_key(_enter()), "Enter wasn't the vignette's")
	check(not ctl.intro.is_open(), "Enter didn't put the vignette away")
	check(ctl.nav._web_focused, "putting the vignette away didn't give the page the keys (P0-1)")
	check(not ctl.nav.consume_web_focus(true), "the first map click after the vignette would be swallowed in a browser (P0-1)")
	await create_timer(0.5).timeout  # the vignette's fade
	for code in [KEY_E, KEY_Y, KEY_N, KEY_H, KEY_1, KEY_2]:
		ctl._game_input(_key(code))
	check(ctl.e_items.is_empty() and ctl.pending.is_empty() and not ctl.board.is_open() and not ctl.stall.is_open() and not ctl.convo.visible
			and not ctl.journal.visible and not ctl.vmap.visible and not ctl.arc.menu_open(),
			"a key with nothing to do did something: list %s, pending %s" % [ctl.e_items, ctl.pending])
	check(MapView.game_hints(false) == [["WASD", "walk"], ["Space", "act"], ["Enter", "talk"], ["M", "map"], ["J", "journal"]],
			"the foot's keys: %s" % [MapView.game_hints(false)])
	await _frames()
	check(_drawn("notice_board").size.x == 0.0 and _drawn("goods_stall").size.x > 0.0, "an E155 plaza: board %s, stall %s"
			% [_drawn("notice_board"), _drawn("goods_stall")])
	var hear: Array = ctl.hearers()
	var talk_to := int(hear[0]) if not hear.is_empty() else -1
	check(talk_to >= 0 and _click_on("person", _body(talk_to), talk_to), "nobody in earshot to click at the plaza: %s" % [hear])
	if talk_to >= 0:
		var stage_buttons: Array = ctl.convo.find_children("*", "BaseButton", true, false)
		check(ctl.convo.is_open() and int(ctl.convo.target_id) == talk_to and ctl.chat_open and ctl.ui["talk_line"].has_focus()
				and stage_buttons.is_empty(), "a click on %s: stage %s on %s, chat %s, line focused %s, %d buttons" % [ctl.names.get(talk_to),
				ctl.convo.is_open(), ctl.convo.target_id, ctl.chat_open, ctl.ui["talk_line"].has_focus(), stage_buttons.size()])
		ctl._escape()
		check(not ctl.convo.visible, "Esc didn't put the stage away")
	ctl.nav.cancel()
	var flower := {"id": 77, "kind": "flower", "pos": [-5, 1], "reach": true}
	_tick(tick, [], _view(tick, {"things": [flower], "offer": (welcome["view"]["offer"] as Dictionary).merged({"take": [77]}, true)}))
	await _frames()
	check(_click_on("thing", _box(main.get("map").frame.get("things", {}), 77), 77)
			and str(ctl.pending.get("label", "")) == "Pick up the flower" and ctl.e_items.is_empty(),
			"a click on the flower in reach: pending %s, list %s" % [ctl.pending, ctl.e_items])
	ctl.pending = {}

	# 3. At the market, a click on the goods stall opens its page; a sale there: its foot, one sound for the beat.
	var market := {"place": "market", "pos": [14, 0], "present": [], "activity": "shop",
			"stall": {"axe": 2, "hoe": 1}, "prices": {"axe": 4, "hoe": 4}, "sell_prices": {"axe": 3, "hoe": 3},
			"offer": {"buy_at_stall": ["axe", "hoe"], "sell_at_stall": ["axe"]}}
	_tick(tick + 1, [], _view(tick + 1, market))
	await _frames()
	check(_click_on("goods_stall", _drawn("goods_stall")) and ctl.stall.is_open(), "a click on the goods stall didn't open its page: %s" % [_drawn("goods_stall")])
	await process_frame
	ctl.sfx.history.clear()
	var sale := {"id": 900, "kind": "receipt", "tick": tick + 2, "origin": "player", "actor": me,
			"data": {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"axe": 1}, "coin": 3}}
	_tick(tick + 2, [sale], _view(tick + 2, market.merged({"goods": {}, "coin": 12, "stall": {"axe": 3, "hoe": 1}}, true)))
	var asked: Array = ctl._wanted_sounds.duplicate()
	await process_frame
	check(ctl.stall.foot_text() == "Sold 1 axe · +3 coin", "the stall's foot after the sale: '%s'" % ctl.stall.foot_text())
	check(asked.has("stall_bell") and not asked.has("task_done") and ctl.sfx.history == [Sfx.loudest(asked)],
			"the sale's beat: asked %s, heard %s" % [asked, ctl.sfx.history])
	ctl.stall.close()
	check(not ctl.stall.is_open() and ctl.stall.foot_text() == "", "after the page went: '%s'" % ctl.stall.foot_text())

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
	ctl._sync_intro()
	check(not ctl.intro.is_open(), "the vignette opened once the recap was put away")
	# a rejoin on this page is no arrival: the map, no vignette
	_frame(welcome)
	_chunk(backlog)
	check(ctl._caught_up and not ctl.intro.is_open() and _mounted(TaskDeck) == 0, "a rejoin: caught up %s, vignette %s"
			% [ctl._caught_up, ctl.intro.is_open()])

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

	# 6. A woodcutter in the woods, the world running: a click on the tree walks you up beside it and starts it as you
	# get there, and a click on it while you're at it leaves it be; a tree that can't be worked says why in plain
	# words, on arrival and in the engine's refusal.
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
	await _frames()
	check(_click_on("source", _box(main.get("map").frame.get("sources", {}), 21), 21) and str(ctl.nav.goal.get("kind", "")) == "source"
			and int(ctl.nav.goal.get("id", -1)) == 21 and ctl.pending.is_empty(), "a click on the tree didn't walk there: %s" % ctl.nav.goal)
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
	await _frames()
	check(_click_on("source", _box(main.get("map").frame.get("sources", {}), 21), 21) and ctl.pending.is_empty() and ctl.nav.goal.is_empty(),
			"a click on the tree while at it: pending %s, goal %s" % [ctl.pending, ctl.nav.goal])
	# the tree full of others: your own trade's, where the engine may let you take an unheld side worker's place, so a
	# click a step off it still walks there and says nothing yet (§3.6); beside it, with no work there offered, the
	# client says why
	_tick(t6 + 3, [], wv.merged({"tick": t6 + 3, "pos": [-10, -38], "offer": {"work_at": []},
			"sources": [tree.merged({"working": 2}, true), wv["sources"][1]]}, true))
	await _frames()
	var c6: int = ctl.chat_lines.size()
	var full_line := "Can't cut wood: it's full, with no room for another worker."
	check(_click_on("source", _box(main.get("map").frame.get("sources", {}), 21), 21) and int(ctl.nav.goal.get("id", -1)) == 21
			and ctl.chat_lines.size() == c6, "a click on your own trade's full tree: goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(c6)])
	_tick(t6 + 4, [], wv.merged({"tick": t6 + 4, "pos": [-10, -37], "offer": {"work_at": []},
			"sources": [tree.merged({"working": 2}, true), wv["sources"][1]]}, true))
	await process_frame
	await process_frame
	check(ctl.nav.goal.is_empty() and ctl.chat_lines.slice(c6).any(func(l): return str(l).contains(full_line)),
			"a full tree on arrival: goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(-3)])
	# the engine's refusal says it the same way
	var no := {"id": 930, "kind": "receipt", "tick": t6 + 5, "origin": "player", "actor": me,
			"data": {"action": "work_at", "ok": false, "why": "nothing left", "source": 21, "kind": "tree"}}
	_tick(t6 + 5, [no], wv.merged({"tick": t6 + 5, "pos": [-10, -37], "offer": {"work_at": []}}, true))
	var feed: String = ctl.ui["feed"].get_parsed_text()
	check(feed.contains("Can't cut wood: it's empty, with nothing left to work."), "the engine's refusal: '%s'" % feed.right(240))
	# Arrival race: arriving at a tree while the final walk step is still in flight waits for the confirming view
	# instead of refusing locally with "it's too far".
	_tick(t6 + 6, [], wv.merged({"tick": t6 + 6, "pos": [-10, -39], "offer": {"work_at": []}}, true))
	var chats_before: int = ctl.chat_lines.size()
	ctl.walking = true
	ctl.client.walks["w-race-1"] = Vector2i(-10, -37)
	ctl._nav_arrived({"kind": "source", "id": 21})
	check(int(ctl._source_walk.get("id", -1)) == 21 and ctl.pending.is_empty(),
			"stale-view arrival didn't wait: _source_walk %s, pending %s" % [ctl._source_walk, ctl.pending])
	check(not ctl.chat_lines.slice(chats_before).any(func(l): return str(l).contains("too far")),
			"stale-view arrival refused early: %s" % [ctl.chat_lines.slice(chats_before)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 6, "pos": [-10, -38], "offer": {"work_at": []}}, true)})
	check(int(ctl._source_walk.get("id", -1)) == 21 and ctl.pending.is_empty(),
			"intermediate walk view shouldn't trigger work_at yet: _source_walk %s, pending %s" % [ctl._source_walk, ctl.pending])
	check(not ctl.chat_lines.slice(chats_before).any(func(l): return str(l).contains("too far")),
			"intermediate walk view refused early: %s" % [ctl.chat_lines.slice(chats_before)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 6, "pos": [-10, -37], "offer": {"work_at": [21]}}, true)})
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
	_tick(t6 + 7, [], wv.merged({"tick": t6 + 7, "pos": [-10, -39], "offer": {"work_at": []}, "sources": full_src}, true))
	var chats_full: int = ctl.chat_lines.size()
	ctl.walking = true
	ctl.client.walks["w-race-2"] = Vector2i(-10, -37)
	ctl._nav_arrived({"kind": "source", "id": 21})
	check(int(ctl._source_walk.get("id", -1)) == 21, "full-tree stale arrival didn't wait: %s" % ctl._source_walk)
	check(not ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains("too far")),
			"full-tree stale arrival refused early: %s" % [ctl.chat_lines.slice(chats_full)])
	_frame({"type": "early", "events": [], "view": wv.merged({"tick": t6 + 7, "pos": [-10, -37], "offer": {"work_at": []}, "sources": full_src}, true)})
	_frame({"type": "ack", "id": "w-race-2", "status": "applied"})
	check(ctl._source_walk.is_empty() and ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains(full_line)),
			"full-tree confirming view didn't report full: _source_walk %s, chat %s" % [ctl._source_walk, ctl.chat_lines.slice(chats_full)])
	check(not ctl.chat_lines.slice(chats_full).any(func(l): return str(l).contains("too far")),
			"full-tree confirming view said too far: %s" % [ctl.chat_lines.slice(chats_full)])
	ctl.walking = false
	ctl.client.walks.clear()
	ctl.pending = {}
	# E155 across a day: no year, no tithe and nothing else to say, so no dawn card and no almanac row
	_tick(PD + 2, [], wv.merged({"tick": PD + 2, "pos": [-10, -37], "offer": {"work_at": []}}, true))
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and ctl.almanac_rows().is_empty(),
			"an E155 dawn: open %s, cards %s, almanac %s" % [ctl.dawn.is_open(), ctl.dawn.cards, ctl.almanac_rows()])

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
	check(ctl._caught_up and not ctl.intro.is_open() and not ctl.dawn.is_open() and _mounted(TaskDeck) == 0,
			"an E156 arrival on Day 4: caught up %s, vignette %s, dawn %s" % [ctl._caught_up, ctl.intro.is_open(), ctl.dawn.is_open()])
	var muted: Color = Almanac.tone_color("muted")
	check(ctl.almanac_rows() == [["Winter in 2 days", muted]], "the status plate's almanac on Day 4: %s" % [ctl.almanac_rows()])
	# the tithe's forecast from 18:00: the view's own (view.tithe) where it sends one, else the terms on your coin
	_tick(d4 + 100, [], _at(v7, d4 + 100, {"tithe": {"at": 4 * PD, "coin": 4}}))
	check(ctl.tithe_text() == "" and ctl.almanac_rows().size() == 1, "a forecast before 18:00: '%s'" % ctl.tithe_text())
	_tick(d4 + 108, [], _at(v7, d4 + 108))
	check(ctl.almanac_rows() == [["Winter in 2 days", muted], ["Tithe at midnight: 3 coin", Look.MUTED]],
			"18:00's forecast on 30 coin: %s" % [ctl.almanac_rows()])
	_tick(d4 + 109, [], _at(v7, d4 + 109, {"tithe": {"at": 4 * PD, "coin": 4}}))
	check(ctl.tithe_text() == "Tithe at midnight: 4 coin", "the view's own forecast: '%s'" % ctl.tithe_text())
	# midnight: its own tick's view comes before the tithe is stepped (the card waits a tick for it); then the dawn
	# card at the top right, its lines from what this body holds; the tithe's ledger cue
	var d5 := 4 * PD
	_tick(d5, [], _at(v7, d5))
	check(not ctl.dawn.is_open(), "the dawn card came up before midnight's tithe")
	var tithe5 := {"id": 1001, "kind": "tithe", "tick": d5, "origin": "rule", "actor": me, "data": {"coin": 3}}
	_tick(d5 + 1, [tithe5], _at(v7, d5 + 1, {"coin": 27}))
	var said: Array = ctl.dawn.lines_now().map(func(l): return str(l["text"]))
	check(ctl.dawn.is_open() and ctl.dawn.visible and ctl.dawn.day_shown() == 4, "Day 5's dawn card: open %s" % ctl.dawn.is_open())
	check(said == ["Overnight you paid 3 coin to the village chest.", "Harvest day · neighbours lay in 12 food for winter · you hold 3."],
			"Day 5's dawn lines: %s" % [said])
	check(str(ctl.ledger_cue.get("text", "")) == "Paid 3 coin to the village chest" and str(ctl.ledger_cue.get("tone", "")) == "muted",
			"the tithe's ledger cue: %s" % [ctl.ledger_cue])
	check(ctl.almanac_rows() == [["Harvest day · winter tomorrow", Almanac.tone_color("warm")]],
			"harvest day's almanac: %s" % [ctl.almanac_rows()])
	# an act under way as it came up leaves it; your next act puts it away
	ctl.client.act("rest")
	check(ctl.dawn._state == "open", "an act in the card's first half second put it away")
	clock[0] += 1.0
	ctl.client.act("rest")
	check(ctl.dawn._state == "fading" and ctl.dawn.is_open(), "your act and the card: %s" % ctl.dawn._state)
	clock[0] += 0.3
	ctl.dawn._process(0.0)
	check(not ctl.dawn.is_open(), "the card didn't go: %s" % ctl.dawn._state)
	check(ctl.dawn.cards.keys() == [4] and (ctl.dawn.cards[4] as Array).size() == 2, "the card kept for Day 5: %s" % [ctl.dawn.cards])
	# the plaza's chest (view.chest): the notice board drawn at the plaza, its page opened by a click on it, in the stall's
	# slot; E puts it away (and opens no list); walking off with it open puts it away; the reading kept for the journal;
	# real E156 signs ({event, tick, kind, word, with, family} with no `line` or `house`)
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
	await _frames()
	check(_click_on("notice_board", _drawn("notice_board")), "no notice board drawn where a click finds it: %s" % [_drawn("notice_board")])
	check(ctl.board.is_open() and ctl.e_items.is_empty(), "a click on the board: open %s" % ctl.board.is_open())
	check(ctl.board.lines_now() == ["Village chest: 312 coin", "Tithes last night: 41 coin", "Your tithes this year: 3 coin"],
			"the board's lines: %s" % [ctl.board.lines_now()])
	ctl._game_input(_key(KEY_E))  # Stardew's grammar (2026-12-20): E is no key, over the board too; Esc puts it away
	check(ctl.board.is_open() and ctl.e_items.is_empty(), "E over the board: board %s, E list %s" % [ctl.board.is_open(), ctl.e_items.size()])
	ctl._game_input(_key(KEY_ESCAPE))
	check(not ctl.board.is_open() and not ctl.arc.menu_open(), "Esc over the board: board %s, menu %s" % [ctl.board.is_open(), ctl.arc.menu_open()])
	check(_click_on("notice_board", _drawn("notice_board")) and ctl.board.is_open(), "the board didn't open again")
	_tick(d5 + 21, [], _at(v7, d5 + 21, {"coin": 25, "place": "market"}))
	check(not ctl.board.is_open() and ctl.chest_read == {"chest": 312, "tick": d5 + 20},
			"walking off with the board open: board %s, reading %s" % [ctl.board.is_open(), ctl.chest_read])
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
	# step puts it away; the alms' ledger cue
	var d6 := 5 * PD
	var tithe6 := {"id": 1010, "kind": "tithe", "tick": d6, "origin": "rule", "actor": me, "data": {"coin": 2}}
	_tick(d6 + 1, [tithe6], _at(v7, d6 + 1, {"coin": 23, "chest": {"coin": 300}}))
	said = ctl.dawn.lines_now().map(func(l): return str(l["text"]))
	check(ctl.dawn.is_open() and ctl.dawn.day_shown() == 5 and said.has("Overnight you paid 2 coin to the village chest.") and said.has("Winter · 2 days left."),
			"Day 6's dawn card: open %s, %s" % [ctl.dawn.is_open(), said])
	check(ctl.almanac_rows() == [["Winter · 2 days left", Almanac.tone_color("dim")]], "winter's almanac: %s" % [ctl.almanac_rows()])
	await _frames()
	check(_click_on("notice_board", _drawn("notice_board")) and ctl.board.is_open() and ctl.dawn.is_waiting() and not ctl.dawn.visible,
			"the board over the dawn card: board %s, card %s (visible %s)" % [ctl.board.is_open(), ctl.dawn._state, ctl.dawn.visible])
	ctl._escape()
	check(not ctl.board.is_open() and ctl.dawn.is_open() and ctl.dawn.visible, "the board put away: card %s" % ctl.dawn._state)
	clock[0] += 1.0
	ctl.client.walk(Vector2i(-4, 0))
	clock[0] += 0.3
	ctl.dawn._process(0.0)
	check(not ctl.dawn.is_open(), "a step didn't put the card away: %s" % ctl.dawn._state)
	var alms6 := {"id": 1011, "kind": "alms", "tick": d6 + 2, "origin": "rule", "actor": me, "data": {"coin": 1, "chest": 299}}
	_tick(d6 + 2, [alms6], _at(v7, d6 + 2, {"coin": 24}))
	check(str(ctl.ledger_cue.get("text", "")) == "The chest paid 1 coin toward your food" and str(ctl.ledger_cue.get("tone", "")) == "good",
			"the alms' ledger cue: %s" % [ctl.ledger_cue])
	# Day 7: the card up and the board open over it when the connection ends: both put away at once
	var d7 := 6 * PD
	_tick(d7 + 1, [{"id": 1020, "kind": "tithe", "tick": d7, "origin": "rule", "actor": me, "data": {"coin": 2}}],
			_at(v7, d7 + 1, {"coin": 22, "chest": {"coin": 290}}))
	await _frames()
	check(_click_on("notice_board", _drawn("notice_board")) and ctl.board.is_open() and ctl.dawn.is_waiting(),
			"Day 7: board %s, card %s" % [ctl.board.is_open(), ctl.dawn._state])
	ctl.client.failed.emit("closed 1006 ")
	check(not ctl.board.is_open() and ctl.dawn._state == "closed" and not ctl.dawn.visible, "the drop: board %s, card %s" % [ctl.board.is_open(), ctl.dawn._state])
	ctl.arc.hide_recap()
	ctl.dawn.now_fn = Callable()

	# 8. The menu up as the welcome's backlog comes in: the vignette waits for it and comes as the menu goes (not on a
	# next tick, which a paused world never sends); a menu pick that steps out has the recap up first, and no vignette
	ctl.intro_on = true
	_frame(welcome)
	check(not ctl.dawn.is_open() and ctl.dawn.cards.is_empty() and ctl.almanac_rows().is_empty()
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
	check(ctl.intro.is_open() and ctl.intro.visible and not ctl._intro_held,
			"the vignette didn't come as the menu went: open %s, held %s" % [ctl.intro.is_open(), ctl._intro_held])
	check(ctl.intro.handle_key(_enter()) and not ctl.intro.is_open() and _mounted(TaskDeck) == 0, "Enter after the menu: vignette %s"
			% ctl.intro.is_open())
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

	# 9. Esc mid-walk, the world running, with real keys (root.push_input: main.gd's _input first, as a player's): a
	# click on 3, in earshot five tiles off, opens the talk with its line taking the keys and its way out shown, and
	# walks you up; one Esc closes it, gives the keys back, opens no menu and stops the walk, so arriving opens nothing
	# and takes no keys. A line sent on the way gives the keys back to your feet, and arriving leaves them there.
	ctl.intro_on = false
	ctl._intro_held = false
	ctl.intro.close_now()
	var w9: Dictionary = welcome.duplicate(true)
	w9["paused"] = false  # a paused world walks you nowhere (ctl_inhabitant._walk_keys)
	_frame(w9)
	_chunk(backlog)
	await _frames()
	var talk_line: LineEdit = ctl.ui["talk_line"]
	var c9: int = ctl.chat_lines.size()
	check(ctl._caught_up and not ctl.client.paused and not ctl._overlay_open() and ctl.hearers().has(3)
			and _click_on("person", _body(3), 3), "no running world to walk in, or 3 not clickable: hearers %s" % [ctl.hearers()])
	check(ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and ctl.chat_open and talk_line.has_focus()
			and str(ctl.nav.goal.get("kind", "")) == "person" and int(ctl.nav.goal.get("id", -1)) == 3,
			"the click on 3: stage %s on %d, line focused %s, walk %s" % [ctl.convo.is_open(), ctl.convo.target_id, talk_line.has_focus(), ctl.nav.goal])
	check(ctl.convo._typing_hint.is_visible_in_tree() and "Esc to close" in ctl.convo._typing_hint.text and not ctl.convo._hint.visible,
			"no way out shown while the line has the keys: '%s' shown %s" % [ctl.convo._typing_hint.text, ctl.convo._typing_hint.is_visible_in_tree()])
	root.push_input(_key(KEY_ESCAPE))
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.convo.visible and not ctl.chat_open and not talk_line.has_focus() and not ctl.nav.active() and not ctl.arc.menu_open(),
			"one Esc mid-walk: stage %s, line focused %s, walk %s, menu %s" % [ctl.convo.visible, talk_line.has_focus(), ctl.nav.goal,
			ctl.arc.menu_open()])
	_tick(tick + 1, [], _view(tick + 1, {"pos": [-3, -2]}))  # beside 3 now: where the walk up to them would have arrived
	await _frames(6)
	check(not ctl.convo.visible and not talk_line.has_focus() and not ctl.chat_open,
			"arriving after Esc opened the talk again: stage %s on %d, line focused %s" % [ctl.convo.visible, ctl.convo.target_id, talk_line.has_focus()])
	# a line sent on the way (its Enter gives the line's keys back, ctl_inhabitant._say_game): arriving leaves them so
	_tick(tick + 2, [], _view(tick + 2, {"pos": [-5, 0]}))
	await _frames()
	check(_click_on("person", _body(3), 3) and ctl.convo.is_open() and talk_line.has_focus() and int(ctl.nav.goal.get("id", -1)) == 3,
			"the second click on 3: stage %s, line focused %s, walk %s" % [ctl.convo.is_open(), talk_line.has_focus(), ctl.nav.goal])
	talk_line.release_focus()
	check(not ctl.chat_open and ctl.convo.is_open(), "the keys given back: chat %s, stage %s" % [ctl.chat_open, ctl.convo.is_open()])
	_tick(tick + 3, [], _view(tick + 3, {"pos": [-3, -2]}))
	await _frames(6)
	check(not ctl.nav.active() and ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and not talk_line.has_focus() and not ctl.chat_open,
			"arriving with the talk up took the keys back: walk %s, stage %s on %d, line focused %s" % [ctl.nav.goal, ctl.convo.is_open(),
			ctl.convo.target_id, talk_line.has_focus()])
	check(ctl.convo._hint.is_visible_in_tree() and not ctl.convo._typing_hint.visible, "the line put away: hint %s, typing hint %s"
			% [ctl.convo._hint.is_visible_in_tree(), ctl.convo._typing_hint.visible])
	root.push_input(_key(KEY_ESCAPE))  # with the line put away, one Esc closes it too
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.convo.visible and not ctl.arc.menu_open(), "Esc with the line put away: stage %s, menu %s" % [ctl.convo.visible, ctl.arc.menu_open()])
	# the chat line on its own (no stage): Esc closes the line and nothing more (no menu)
	ctl._chat_focus()
	check(ctl.chat_open and talk_line.has_focus() and not ctl.convo.visible, "the chat line alone didn't open")
	root.push_input(_key(KEY_ESCAPE))
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.chat_open and not talk_line.has_focus() and not ctl.arc.menu_open() and not ctl.convo.visible,
			"Esc on the chat line alone: chat %s, menu %s, stage %s" % [ctl.chat_open, ctl.arc.menu_open(), ctl.convo.visible])
	check(not ctl.chat_lines.slice(c9).any(func(l): return str(l).contains("lost them")), "a walk was lost: %s" % [ctl.chat_lines.slice(c9)])
	# P2-6: Esc stops the walk the talk's own click set off, and no other. A line naming someone else turns the stage to
	# them (_send_line) while the walk up to 3 goes on: Esc still stops that walk, so arriving opens nothing.
	_tick(tick + 4, [], _view(tick + 4, {"pos": [-5, 0]}))
	await _frames()
	ctl.pending = {}
	check(_click_on("person", _body(3), 3) and ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and talk_line.has_focus()
			and int(ctl.nav.goal.get("id", -1)) == 3, "the talk's click on 3 again: stage %s on %d, line focused %s, walk %s"
			% [ctl.convo.is_open(), ctl.convo.target_id, talk_line.has_focus(), ctl.nav.goal])
	talk_line.text = "Saro, good morning."
	root.push_input(_key(KEY_ENTER))  # the line's own Enter (text_submitted, _say_game)
	root.push_input(_key(KEY_ENTER, false))
	check(ctl.convo.is_open() and int(ctl.convo.target_id) == 6 and int(ctl.pending.get("say_to", -1)) == 6 and not talk_line.has_focus()
			and str(ctl.nav.goal.get("kind", "")) == "person" and int(ctl.nav.goal.get("id", -1)) == 3,
			"a line to Saro on the way to 3: stage on %d, pending %s, line focused %s, walk %s" % [ctl.convo.target_id, ctl.pending,
			talk_line.has_focus(), ctl.nav.goal])
	root.push_input(_key(KEY_ESCAPE))
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.convo.visible and not ctl.nav.active() and not ctl.arc.menu_open(),
			"Esc with the stage turned to Saro: stage %s, walk %s (the talk's walk up to 3 goes on), menu %s" % [ctl.convo.visible,
			ctl.nav.goal, ctl.arc.menu_open()])
	_tick(tick + 5, [], _view(tick + 5, {"pos": [-3, -2]}))
	await _frames(6)
	check(not ctl.convo.visible and not talk_line.has_focus() and not ctl.chat_open,
			"arriving beside 3 after that Esc opened the talk again: stage %s on %d, line focused %s" % [ctl.convo.visible,
			ctl.convo.target_id, talk_line.has_focus()])
	# a click on someone walking by (5, called to: the server's `hail`) after the talk's click on 3: Esc closes the talk
	# with 3, and the walk up to 5 goes on
	ctl.pending = {}
	ctl.awaiting_reply.clear()
	var hail_off: Dictionary = (welcome["view"]["offer"] as Dictionary).duplicate(true)
	hail_off["hail"] = [5]
	var by := {"id": 5, "pos": [-8, -1], "role": "farmer"}
	_tick(tick + 6, [], _view(tick + 6, {"pos": [-5, 0], "seen": [by], "offer": hail_off}))
	await _frames()
	check(ctl.hailable() == [5] and not ctl.hearers().has(5) and ctl.hearers().has(3), "5 walking by: hail %s, hearers %s"
			% [ctl.hailable(), ctl.hearers()])
	check(_click_on("person", _body(3), 3) and ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and talk_line.has_focus()
			and int(ctl.nav.goal.get("id", -1)) == 3, "the talk's click on 3, 5 walking by: stage %s on %d, walk %s"
			% [ctl.convo.is_open(), ctl.convo.target_id, ctl.nav.goal])
	check(_click_on("person", _body(5), 5) and str(ctl.nav.goal.get("kind", "")) == "person" and int(ctl.nav.goal.get("id", -1)) == 5
			and ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and str(ctl.pending.get("label", "")).contains("Nean Talenba"),
			"the click on 5 walking by: walk %s, stage %s on %d, pending %s" % [ctl.nav.goal, ctl.convo.is_open(), ctl.convo.target_id,
			ctl.pending])
	root.push_input(_key(KEY_ESCAPE))  # the talk's line still has the keys: main.gd's _input, then left_typing
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.convo.visible and not talk_line.has_focus() and not ctl.arc.menu_open() and str(ctl.nav.goal.get("kind", "")) == "person"
			and int(ctl.nav.goal.get("id", -1)) == 5, "Esc closing the talk with 3 stopped the walk up to 5 too: stage %s, walk %s, menu %s"
			% [ctl.convo.visible, ctl.nav.goal, ctl.arc.menu_open()])
	ctl.nav.cancel()
	ctl.pending = {}
	# and a walk up to 3 that a later click set off (3 walked off from the talk, and you called after them): Esc closing
	# the talk with 3 stops that walk too (PR #317 note 1, 2026-12-20): it was the call's, but arriving beside 3 would
	# open the talk with 3 again and its line take the keys, the talk Esc had just closed
	_tick(tick + 7, [], _view(tick + 7, {"pos": [-5, 0]}))
	await _frames()
	check(_click_on("person", _body(3), 3) and ctl.convo.is_open() and int(ctl.convo.target_id) == 3 and int(ctl.nav.goal.get("id", -1)) == 3,
			"the talk's click on 3 once more: stage %s on %d, walk %s" % [ctl.convo.is_open(), ctl.convo.target_id, ctl.nav.goal])
	var here_now: Array = (welcome["view"]["present"] as Array).filter(func(q): return int(q["id"]) != 3)
	var three: Dictionary = ((welcome["view"]["present"] as Array).filter(func(q): return int(q["id"]) == 3)[0] as Dictionary).duplicate(true)
	three["pos"] = [-2, -5]
	var call_3: Dictionary = (welcome["view"]["offer"] as Dictionary).duplicate(true)
	call_3["hail"] = [3]
	_tick(tick + 8, [], _view(tick + 8, {"pos": [-5, 0], "present": here_now, "seen": [three], "offer": call_3}))
	await _frames()
	check(ctl.hailable() == [3] and not ctl.hearers().has(3) and ctl.convo.is_open() and int(ctl.convo.target_id) == 3,
			"3 walked off from the talk: hail %s, hearers %s, stage %s on %d" % [ctl.hailable(), ctl.hearers(), ctl.convo.is_open(),
			ctl.convo.target_id])
	check(_click_on("person", _body(3), 3) and str(ctl.nav.goal.get("kind", "")) == "person" and int(ctl.nav.goal.get("id", -1)) == 3
			and str(ctl.pending.get("label", "")).contains("Roellen Kaorri"), "calling after 3: walk %s, pending %s" % [ctl.nav.goal, ctl.pending])
	root.push_input(_key(KEY_ESCAPE))
	root.push_input(_key(KEY_ESCAPE, false))
	check(not ctl.convo.visible and not ctl.arc.menu_open() and not ctl.nav.active() and not talk_line.has_focus(),
			"Esc closing the talk with 3 left the walk your call after them set off: stage %s, walk %s, menu %s"
			% [ctl.convo.visible, ctl.nav.goal, ctl.arc.menu_open()])
	three["pos"] = [-3, -2]
	_tick(tick + 9, [], _view(tick + 9, {"pos": [-3, -1], "present": here_now + [three], "offer": welcome["view"]["offer"]}))
	await _frames(6)
	check(ctl.hearers().has(3) and not ctl.convo.visible and not talk_line.has_focus() and not ctl.chat_open,
			"beside 3 after that Esc, the talk opened again: hearers %s, stage %s on %d, line focused %s" % [ctl.hearers(),
			ctl.convo.visible, ctl.convo.target_id, talk_line.has_focus()])
	ctl.nav.cancel()
	ctl.pending = {}

	if bad.is_empty():
		print("main probe: ok (the vignette on arrival, no deck, card, story line, list, deal or ask banner; Enter, the keys;"
				+ " E, Y, N, H and digits do nothing; a click on someone opens the talk, its line ready and no button; a click on a"
				+ " thing in reach picks it up; a click on the stall opens it, a sale's foot and one sound; a drop: the recap, no"
				+ " vignette; one sound a beat; a click on the tree: walked to, started on arrival, left be while at it, why not in"
				+ " plain words; E155: no almanac, no board, no dawn card; E156: the season and the forecast, the dawn card and its"
				+ " dismissal, the board drawn, opened by a click and put away by Esc (E is no key), the journal's tallies and signs without a"
				+ " tier or a count, the day-book, the recap's chronicle, a drop; the menu holds the vignette and lets it come as it goes;"
				+ " Esc mid-walk closes the talk at once and stops the walk, arriving takes no keys; that walk, with the stage"
				+ " turned by a line to someone else, or a call after the one it was with, and never a walk up to someone walking by)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
