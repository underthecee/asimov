# Against a running live server, a new world held until the inhabitant comes and started at a waking hour:
#   Engine 157:  python -m asiimov.live --out OUT --agents 25 --core-v2 --civic --start-tick 50 --tps 3 --hold-until-inhabit --port P
#     godot --headless --path client/godot --script res://tests/test_e157_live.gd -- --url ws://127.0.0.1:P/ --inhabit 15 --e157
#   Engine 156:  the same server run from an Engine 156 checkout (main before #310, e.g. e2abcd03: today's engine is 157
#     with or without --civic), with no --hold-until-inhabit (it has none), and the client with no --e157
# Seed 1's villager 15 is a farmer with a hoe: a unit of the field's work is done well inside the 18 ticks a work_at
# holds the body (a weak body, villager 3, leaves its unit half done when the step ends, and nothing is made).
# Wave E C-EI in the real client (main.tscn, ctl_inhabitant.gd) on the real engine's own welcome, views and events,
# the body walked by the client's own go_to and click walk, and the world done by a click on what the map drew
# (2026-12-19: the clean view has no E list or chips: talk is typed, the world is clicked). What goes out is read
# from the client as it sends it.
#  - Engine 157 (welcome.verbs.act's `for`, `count`, `what`): at a field plot a click walks up beside it and sends
#    work_at on it (its source alone: working for someone is no click), the body at work by its view and its yield in
#    the feed, and a second click on it sends nothing; at the market food_sell is there, a click on the goods stall
#    opens its page with the food row while there is food to spare, whose "Sell 1" chip, clicked for real, sends
#    sell_food (count 1) (no number is a key, 2026-12-20: its 0 sends nothing), the stall's foot and the chat say the
#    sale (a refusal in plain words where there is none to sell); at the plaza a click on the notice board opens it,
#    a real click on its first chip sends give_chest (coin 1) (its 1 sends nothing), the engine gives it and the foot
#    and the chat say so; the board and the stage are one at a time, each opened by a click.
#  - Engine 156: no act field; nothing of Engine 157's offered, no food row on the stall, a board with no chips that
#    takes no number key (where the plaza's view reads a chest), the plot's work with no `for`.
#  - Both: E is no key (no list, nothing sent), no act rejected (a field the world doesn't take is "bad_args"), no drop.
# Exits 1 on any failure or timeout.
extends SceneTree

const ClickNav := preload("res://scripts/click_nav.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const NoticeBoard := preload("res://scripts/notice_board.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const WorkUI := preload("res://scripts/work_ui.gd")


class Tap extends "res://scripts/live_client.gd":
	## live_client as it is, and what it sends is kept too.
	var out_log := []

	func _send(m: Dictionary) -> void:
		out_log.append(m.duplicate(true))
		super._send(m)


var main: Node
var ctl
var bad := []
var notes := []
var e157 := false
var acks := []
var fails := []
var started := 0


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a := OS.get_cmdline_user_args()
	if not ("--inhabit" in a and "--url" in a):
		printerr("usage: ... --script res://tests/test_e157_live.gd -- --url ws://127.0.0.1:PORT/ --inhabit AGENT [--e157]")
		quit(1)
		return
	e157 = "--e157" in a
	started = Time.get_ticks_msec()
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)
	_run.call_deferred()


# ---------------------------------------------------------------- helpers

func _key(code: Key, shift := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.shift_pressed = shift
	ev.pressed = true
	return ev


func _same(a, b) -> bool:
	return JSON.stringify(a) == JSON.stringify(b)


func _chat_has(s: String, since := 0) -> bool:
	return ctl.chat_lines.slice(since).any(func(l): return str(l).contains(s))


func _where() -> String:
	var v: Dictionary = ctl.client.view if ctl != null and ctl.client != null else {}
	return "tick %s, place %s, pos %s, pending %s, chat %s" % [v.get("tick"), v.get("place"), v.get("pos"),
			ctl.pending if ctl != null else null, ctl.chat_lines.slice(-3) if ctl != null else null]


func _until(cond: Callable, ms: int, what: String) -> bool:
	var t0 := Time.get_ticks_msec()
	while not cond.call():
		if Time.get_ticks_msec() - t0 > ms or not fails.is_empty():
			check(false, "timed out waiting for %s (%s; failed %s)" % [what, _where(), fails])
			return false
		await process_frame
	return true


func _ready_view() -> bool:
	if ctl == null:
		ctl = main.get("ctl") if main.is_inside_tree() else null
	if ctl == null or ctl.client == null:
		return false
	var v: Dictionary = ctl.client.view
	return not v.is_empty() and not v.get("asleep", true) and ctl.ui.has("chat") and not ctl.client.me.is_empty()


func _tap(c) -> void:
	## The client's script becomes Tap's, every variable kept (the socket too): the controller and main.gd keep the
	## same object, and its signals keep their connections.
	var keep := {}
	for p in c.get_property_list():
		if int(p["usage"]) & PROPERTY_USAGE_SCRIPT_VARIABLE:
			keep[str(p["name"])] = c.get(str(p["name"]))
	c.set_script(Tap)
	for k in keep:
		c.set(k, keep[k])


func _acts(since: int) -> Array:
	return ctl.client.out_log.slice(since).filter(func(m): return str(m.get("verb", "")) == "act").map(func(m): return m["args"])


func _offer() -> Dictionary:
	var o = ctl.client.view.get("offer", {})
	return o if o is Dictionary else {}


func _mine(since: int, pred: Callable) -> Dictionary:
	## The first event of yours since `since` (an index into seen_events) that `pred` takes, or {}.
	var me_id := int(ctl.client.me["id"])
	var evs: Array = ctl.client.seen_events
	for i in range(since, evs.size()):
		var e = evs[i]
		if e is Dictionary and e.get("actor") != null and int(e["actor"]) == me_id and pred.call(e):
			return e
	return {}


func _receipt_of(action: String, since: int) -> Dictionary:
	return _mine(since, func(e): return str(e.get("kind", "")) == "receipt" and str(e["data"].get("action", "")) == action)


func _settled() -> bool:
	return await _until(func(): return ctl.pending.is_empty(), 20000, "the last act landing")


func _click_at(pos: Vector2) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = true
	ev.position = pos
	ctl._game_input(ev)


func _spot(kind: String, id := -1):
	## A point on the screen where a click is on `kind` (and `id`), as the map drew its last frame (click_nav.pick on
	## map_view.frame), or null where nothing of it is drawn there. `off`: the point may be off the screen.
	return _spot_any(kind, id, false)


func _spot_any(kind: String, id: int, off: bool):
	var map = main.get("map")
	if map == null or not (map.frame is Dictionary):
		return null
	var f: Dictionary = map.frame
	var k := float(f.get("k", 1.0))
	var box := Rect2()
	if kind == "source" and (f.get("sources", {}) as Dictionary).has(id):
		box = Rect2(f["sources"][id] - Vector2(0.4, 0.4) * k, Vector2(0.8, 0.8) * k)
	elif kind == "person":
		for fid in f.get("feet", {}):
			if int(fid) == id:
				var at: Vector2 = f["feet"][fid]
				box = Rect2(at - Vector2(0.4 * k, 1.0 * k), Vector2(0.8 * k, 1.1 * k))
	elif kind in ["goods_stall", "notice_board"]:
		box = f.get(kind, Rect2())
	if box.size.x <= 0.0:
		return null
	var screen := Rect2(Vector2(8, 8), Vector2(root.size) - Vector2(16, 16))
	var v: Dictionary = ctl.client.view
	for fx in [0.5, 0.3, 0.7, 0.15, 0.85]:
		for fy in [0.5, 0.3, 0.7, 0.15, 0.85]:
			var p := box.position + box.size * Vector2(fx, fy)
			if not off and not screen.has_point(p):
				continue
			var got := ClickNav.pick(p, f, int(ctl.client.me["id"]), ctl.hearers(), v.get("things", []),
					f.get("goods_stall", Rect2()), v.get("sources", []), f.get("notice_board", Rect2()))
			if str(got["kind"]) == kind and (id < 0 or int(got["id"]) == id):
				return p
	return null


func _press(c) -> bool:
	## A real left click on `c` where it is drawn (root.push_input: the GUI first, as a player's click); false where `c`
	## isn't a drawn control.
	if not (c is Control) or (c as Control).get_global_rect().size.x <= 0.0:
		return false
	var at := (c as Control).get_global_rect().get_center()
	var mv := InputEventMouseMotion.new()
	mv.position = at
	mv.global_position = at
	root.push_input(mv)
	for down in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_LEFT
		ev.pressed = down
		ev.position = at
		ev.global_position = at
		root.push_input(ev)
	return true


func _click_on(kind: String, id := -1) -> bool:
	## A click where the map draws `kind` (and `id`) on the screen this frame; false (and no click) where it doesn't.
	var p = _spot(kind, id)
	if p == null:
		return false
	_click_at(p)
	return true


func _seen_spot(kind: String, id := -1):
	## _spot once the map has drawn the view as it is now (a few frames). Where it is drawn off the screen (the map
	## follows your body), the body walks toward it first, as a player walks until they see it (30 s at most); null
	## where it is never drawn, or never comes on screen.
	for i in 6:
		await process_frame
	var p = _spot(kind, id)
	if p != null:
		return p
	var far = _spot_any(kind, id, true)
	if far == null:
		return null
	ctl.nav.set_goal({"kind": "ground", "id": -1, "tile": ClickNav.tile_at(far, main.get("map").frame)})
	var t0 := Time.get_ticks_msec()
	while p == null and Time.get_ticks_msec() - t0 < 30000 and ctl.nav.active():
		await process_frame
		p = _spot(kind, id)
	ctl.nav.cancel()
	if not await _settled():
		return null
	for i in 6:
		await process_frame
	return _spot(kind, id)


func _e_does_nothing(where: String) -> void:
	## E is no key in the clean view: no list, nothing sent, no page.
	var out0: int = ctl.client.out_log.size()
	var board_was: bool = ctl.board.is_open()
	ctl._game_input(_key(KEY_E))
	check(ctl.e_items.is_empty() and _acts(out0).is_empty() and not ctl.stall.is_open() and ctl.board.is_open() == board_was,
			"E did something %s: list %s, sent %s" % [where, ctl.e_items, _acts(out0)])


func _go(place: String) -> bool:
	## Walk the body to `place` as a click on its name on the map does (go_to), and wait for it there.
	if str(ctl.client.view.get("place", "")) == place:
		return true
	if not await _settled():
		return false
	var out0: int = ctl.client.out_log.size()
	ctl._choose("go_to", -1, place, "Go to " + place)
	check(_same(_acts(out0), [{"action": "go_to", "place": place}]), "the walk to %s went out as %s" % [place, _acts(out0)])
	return await _until(func(): return str(ctl.client.view.get("place", "")) == place, 90000, "arriving at " + place)


# ---------------------------------------------------------------- the run

func _run() -> void:
	if not await _until(_ready_view, 30000, "a welcome and a waking view"):
		return _done()
	ctl.client.acked.connect(func(m): acks.append(m))
	ctl.client.failed.connect(func(r): fails.append(r))
	_tap(ctl.client)
	# the playtest's 1024x640 window at the default --ui-scale 1.25 (819 x 512 of the layout's units): a headless run
	# has no screen, and the map must draw what is clicked
	root.size = Vector2i(819, 512)
	main._layout()
	await process_frame
	check(ctl.game, "no clean view")
	for f in ["for", "count", "what"]:
		check(ctl.client.supports_act_field(f) == e157, "act field %s: %s in %s" % [f, ctl.client.supports_act_field(f),
				"Engine 157" if e157 else "Engine 156"])
	check(ctl.board != null and ctl.board.get("digit_keys") == null and ctl.stall != null and ctl.convo != null, "no board, stall or stage")
	await _field()
	await _market()
	await _plaza()
	var rejected := acks.filter(func(m): return str(m.get("status", "")) == "rejected")
	check(rejected.is_empty(), "acts the world rejected: %s" % [rejected])
	check(fails.is_empty(), "the connection failed: %s" % [fails])
	if not e157:
		check(not _acts(0).any(_is_e157_act), "an Engine 157 act went to Engine 156: %s" % [_acts(0)])
	_done()


static func _is_e157_act(a: Dictionary) -> bool:
	return str(a.get("action", "")) in ["sell_food", "give_chest"] or a.has("for") or a.has("count") or a.has("what")


func _done() -> void:
	if bad.is_empty():
		var what := ("no act field, nothing of Engine 157's offered on the board or the stall; the plot's click works it"
				+ " with no for; E no key; nothing rejected")
		if e157:
			what = ("the plot's click, its work_at, the body at work and its yield, a second click sending nothing; food_sell,"
					+ " the stall's click, the food row's sale by a real click on its chip (0 no key) and its foot; the board's"
					+ " click, its gift by a real click on its chip (1 no key), its foot and the chat; board and stage one at a"
					+ " time by clicks; E no key; nothing rejected")
		var said := (" -- notes: " + "; ".join(notes)) if not notes.is_empty() else ""
		print("e157 live: ok on %s (%s)%s" % ["Engine 157" if e157 else "Engine 156", what, said])
	else:
		for b in bad:
			printerr("FAIL: ", b)
		if not notes.is_empty():
			printerr("notes: ", "; ".join(notes))
	quit(0 if bad.is_empty() else 1)


func _plaza() -> void:
	if not await _go("plaza"):
		return
	var v: Dictionary = ctl.client.view
	_e_does_nothing("at the plaza")
	var read := not NoticeBoard.civic_of(v).is_empty()
	var spot = await _seen_spot("notice_board")
	check((spot != null) == read, "the board drawn %s with the plaza's reading %s" % [spot != null, NoticeBoard.civic_of(v)])
	if not e157:
		check(not _offer().has("give_chest"), "Engine 156 offers give_chest: %s" % [_offer()])
		if spot == null:
			notes.append("no chest read at the Engine 156 plaza: no board to click")
			return
		_click_on("notice_board")
		check(ctl.board.is_open() and ctl.board.chips_now().is_empty(), "an Engine 156 board: open %s, chips %s"
				% [ctl.board.is_open(), ctl.board.chips_now()])
		check(not ctl.board.key(_key(KEY_1)), "an Engine 156 board took key 1")
		ctl.board.close()
		return
	var chest = v.get("chest")
	check(chest is Dictionary and (chest as Dictionary).get("granary") is Dictionary, "the plaza's chest has no granary: %s" % [chest])
	var coin := int(v.get("coin", 0))
	check(_offer().has("give_chest") == (coin > 0 or int(v.get("food", 0)) > 0), "give_chest offered %s with %d coin, %s food"
			% [_offer().has("give_chest"), coin, v.get("food")])
	if not await _settled():
		return
	if spot == null:
		return
	var out_open: int = ctl.client.out_log.size()
	_click_on("notice_board")
	check(ctl.board.is_open() and _acts(out_open).is_empty(), "a click on the board: open %s, sent %s" % [ctl.board.is_open(), _acts(out_open)])
	var chips: Array = ctl.board.chips_now()
	if coin < 1:
		notes.append("no coin to give at the plaza (chips %s)" % [chips.map(func(c): return c["label"])])
	else:
		check(not chips.is_empty() and str(chips[0]["label"]) == "Give 1 coin", "the board's first chip: %s" % [chips])
		var n0: int = ctl.client.seen_events.size()
		var out0: int = ctl.client.out_log.size()
		var c0: int = ctl.chat_lines.size()
		ctl._game_input(_key(KEY_1))
		check(_acts(out0).is_empty() and ctl.board.is_open(), "key 1 on the board sent %s" % [_acts(out0)])
		for _i in 3:
			await process_frame
		check(_press(ctl.board.find_child("GiveCoin1", true, false)), "the board's Give 1 coin chip isn't drawn")
		await process_frame
		check(_same(_acts(out0), [{"action": "give_chest", "count": 1, "what": "coin"}]), "a click on Give 1 coin sent %s" % [_acts(out0)])
		if await _until(func(): return not _receipt_of("give_chest", n0).is_empty(), 20000, "the gift's receipt"):
			var r := _receipt_of("give_chest", n0)
			var d: Dictionary = r["data"]
			check(d.get("ok", false) and str(d.get("why", "")) == "gave to the village" and str(d.get("what", "")) == "coin"
					and int(d.get("count", 0)) == 1, "the gift's receipt: %s" % [d])
			var g := _mine(n0, func(e): return str(e.get("kind", "")) == "chest_gift")
			check(not g.is_empty() and int(g["data"].get("coin", 0)) == 1, "the chest_gift: %s" % [g])
			if await _settled():
				var line := "You gave 1 coin to the village chest."
				check(ctl.board.foot_text() == line and _chat_has(line, c0) and not _chat_has("What you carry changed", c0),
						"the gift's foot '%s', chat %s" % [ctl.board.foot_text(), ctl.chat_lines.slice(c0)])
				await _until(func(): return int(ctl.client.view.get("tick", 0)) > int(r["tick"]), 10000, "a view after the gift")
				var cv = ctl.client.view.get("chest")
				notes.append("chest %s -> %s after the gift (gift event says %s)" % [(chest as Dictionary).get("coin") if chest is Dictionary
						else null, cv.get("coin") if cv is Dictionary else null, g["data"].get("chest") if not g.is_empty() else null])
	# the board and the stage, one at a time, each opened by a click: on whoever is in earshot, then on the board
	var hear: Array = ctl.hearers()
	if hear.is_empty():
		notes.append("nobody in earshot at the plaza: the stage's exclusion is left to test_e157_integration")
	else:
		if not ctl.board.is_open() and await _seen_spot("notice_board") != null:  # (a view's redraw may have put it away)
			_click_on("notice_board")
		var who := int(hear[0])
		var them = await _seen_spot("person", who)
		if them == null:
			notes.append("villager %d in earshot is not drawn clear of the others: the stage's exclusion is left to test_e157_integration" % who)
		else:
			_click_on("person", who)
			check(ctl.convo.is_open() and int(ctl.convo.target_id) == who and not ctl.board.is_open(),
					"a click on %d over the board: stage %s, board %s" % [who, ctl.convo.is_open(), ctl.board.is_open()])
			var b = await _seen_spot("notice_board")
			if b != null:
				_click_on("notice_board")
			check(b != null and ctl.board.is_open() and not ctl.convo.visible, "a click on the board over the stage: board %s, stage %s"
					% [ctl.board.is_open(), ctl.convo.visible])
	ctl.nav.cancel()
	ctl.board.close()


func _market() -> void:
	if not await _go("market"):
		return
	var v: Dictionary = ctl.client.view
	_e_does_nothing("at the market")
	var spot = await _seen_spot("goods_stall")
	check((spot != null) == v.has("stall"), "the goods stall drawn %s, the view's stall %s" % [spot != null, v.has("stall")])
	if not e157:
		check(not v.has("food_sell") and not _offer().has("sell_food"), "Engine 156 sends food_sell or sell_food: %s / %s"
				% [v.get("food_sell"), _offer()])
		if spot != null:
			_click_on("goods_stall")
			check(ctl.stall.is_open() and ctl.stall.find_child("FoodRow", true, false) == null, "an Engine 156 stall's click: open %s, food row %s"
					% [ctl.stall.is_open(), ctl.stall.find_child("FoodRow", true, false) != null])
			ctl.stall.close()
		return
	var fs = v.get("food_sell")
	check(fs is Dictionary, "no food_sell at the market for a held body: %s" % [v.keys()])
	if not fs is Dictionary:
		return
	var surplus := int(fs.get("surplus", 0))
	check(_offer().has("sell_food") == (surplus > 0), "sell_food offered %s with %d to spare" % [_offer().has("sell_food"), surplus])
	if not await _settled():
		return
	if spot == null:
		return
	var n0: int = ctl.client.seen_events.size()
	var out0: int = ctl.client.out_log.size()
	var c0: int = ctl.chat_lines.size()
	_click_on("goods_stall")
	var row = ctl.stall.find_child("FoodRow", true, false)
	check(ctl.stall.is_open() and (row != null) == (surplus > 0) and _acts(out0).is_empty(),
			"the stall's click with %d to spare: page %s, food row %s, sent %s" % [surplus, ctl.stall.is_open(), row != null, _acts(out0)])
	if surplus > 0:
		ctl._game_input(_key(KEY_0))
		check(_acts(out0).is_empty() and ctl.stall.is_open(), "0 at the food row sent %s" % [_acts(out0)])
		for _i in 3:
			await process_frame
		check(_press(ctl.stall.find_child("SellFood1", true, false)), "the food row's Sell 1 chip isn't drawn")
		await process_frame
	else:
		notes.append("no food to spare at the market (keep %s, food %s): the act sent as the food row would" % [fs.get("keep"), v.get("food")])
		ctl._sell_food(1)
	check(_same(_acts(out0), [{"action": "sell_food", "count": 1}]), "the sale went out as %s" % [_acts(out0)])
	if not await _until(func(): return not _receipt_of("sell_food", n0).is_empty(), 20000, "the sale's receipt"):
		return
	var r := _receipt_of("sell_food", n0)
	var d: Dictionary = r["data"]
	var held := int(v.get("food", 0))
	if held >= 1:  # the engine sells what you hold, spare or not (Economy: refused only with none, or too few)
		check(d.get("ok", false) and str(d.get("why", "")) == "sold food" and int(d.get("food", 0)) == 1, "the sale's receipt: %s" % [d])
	else:
		check(not d.get("ok", true) and str(d.get("why", "")) == "nothing to sell", "the refused sale's receipt: %s" % [d])
	var words := StallUI.food_receipt_words(r)
	if await _settled():
		if d.get("ok", false):  # a sale that went: its `sell` line in the chat (what you carry), its numbers in the foot
			check(_chat_has("sell 1 food", c0) and not _chat_has("What you carry changed", c0), "the sale in the chat: %s" % [ctl.chat_lines.slice(c0)])
			if surplus > 0:
				check(ctl.stall.foot_text() == words and words.begins_with("Sold 1 food"), "the stall's foot '%s' (want '%s')" % [ctl.stall.foot_text(), words])
		else:
			check(words != "" and _chat_has(words, c0), "the refusal's words '%s' not in the chat %s" % [words, ctl.chat_lines.slice(c0)])
	ctl.stall.close()


static func _plot_with_room(s) -> bool:
	return s is Dictionary and str(s.get("kind", "")) == "plot" and int(s.get("working", 0)) < max(1, int(s.get("room", 1)))


func _not_walk(a: Dictionary) -> bool:
	return str(a.get("action", "")) != "walk"


func _field() -> void:
	if not await _go("field"):
		return
	_e_does_nothing("at the field")
	var plots: Array = (ctl.client.view.get("sources", []) as Array).filter(_plot_with_room)
	if plots.is_empty():
		check(false, "no plot with room at the field: %s" % [ctl.client.view.get("sources")])
		return
	if not await _settled():
		return
	var p: Dictionary = {}
	var spot = null
	for pl in plots:  # the first plot drawn clear of anyone standing on it
		spot = await _seen_spot("source", int(pl["id"]))
		if spot != null:
			p = pl
			break
	if p.is_empty():
		check(false, "no plot with room drawn where a click finds it: %s" % [plots])
		return
	var sid := int(p["id"])
	if not e157:
		check(not _offer().has("work_for"), "Engine 156 offers work_for: %s" % [_offer()])
	elif _offer().has("work_for"):
		notes.append("the field offers work_for %s: no click sends it" % [_offer()["work_for"]])
	var n0: int = ctl.client.seen_events.size()
	var out0: int = ctl.client.out_log.size()
	_click_on("source", sid)  # walk up beside it, and work it on arriving
	if not await _until(func(): return not _acts(out0).filter(_not_walk).is_empty(), 60000, "the click's work on plot %d" % sid):
		return
	check(_same(_acts(out0).filter(_not_walk), [{"action": "work_at", "source": sid}]), "the plot's click sent %s" % [_acts(out0)])
	if not await _until(func(): return not _receipt_of("work_at", n0).is_empty(), 20000, "the work's receipt"):
		return
	var r := _receipt_of("work_at", n0)
	var d: Dictionary = r["data"]
	check(d.get("ok", false) and str(d.get("why", "")) == "started" and d.get("for") == null, "the work's receipt: %s" % [d])
	if not await _until(func(): return Inhabitant.works_at(ctl.client.view, sid), 20000, "the body at work on plot %d" % sid):
		return
	# at work on it, a click on it again sends nothing (its bar is the progress)
	var out1: int = ctl.client.out_log.size()
	var again = await _seen_spot("source", sid)
	if again != null:
		_click_on("source", sid)
		await process_frame
		check(_acts(out1).is_empty(), "a click on the plot it works sent %s" % [_acts(out1)])
	# the yield, in the feed's words, the food in your own pack
	if await _until(func(): return not _mine(n0, func(e): return str(e.get("kind", "")) == "produce").is_empty(), 120000, "the work's yield"):
		var pr := _mine(n0, func(e): return str(e.get("kind", "")) == "produce")
		check(pr["data"].get("for") == null, "the yield was for someone: %s" % [pr["data"]])
		await process_frame
		var feed := str(ctl.ui["feed"].get_parsed_text())
		check(feed.contains("You harvest") or feed.contains("You earn"), "the yield's line isn't in the feed: %s" % feed.right(300))
