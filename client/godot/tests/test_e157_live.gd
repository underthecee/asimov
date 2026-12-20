# Against a running live server, a new world held until the inhabitant comes and started at a waking hour:
#   Engine 157:  python -m asiimov.live --out OUT --agents 25 --core-v2 --civic --start-tick 50 --tps 3 --hold-until-inhabit --port P
#     godot --headless --path client/godot --script res://tests/test_e157_live.gd -- --url ws://127.0.0.1:P/ --inhabit 15 --e157
#   Engine 156:  the same server with no --civic (an engine before 157 has none), and the client with no --e157
# Seed 1's villager 15 is a farmer with a hoe: a unit of the field's work is done well inside the 18 ticks a work_at
# holds the body (a weak body, villager 3, leaves its unit half done when the step ends, and nothing is made).
# Wave E C-EI in the real client (main.tscn, ctl_inhabitant.gd) on the real engine's own welcome, views and events,
# the body walked by the client's own go_to and click walk. What goes out is read from the client as it sends it.
#  - Engine 157 (welcome.verbs.act's `for`, `count`, `what`): at a field plot the work-for picks send work_at with
#    `for`, its start in the chat and its yield in the feed's words (never "gave"); at the market food_sell is there,
#    the nudge leads E while there is food to spare and its food row's key 0 sends sell_food (count 1), the stall's
#    foot and the chat say the sale (a refusal in plain words where there is none to sell); at the plaza the board's
#    first chip and key 1 send give_chest (coin 1), the engine gives it and the foot and the chat say so; the board
#    and the stage are one at a time.
#  - Engine 156: no act field; nothing of Engine 157's offered or on E, no food row, a board with no chips that takes
#    no digit key, no work-for pick.
#  - Both: no act rejected (a field the world doesn't take is "bad_args"), no drop.
# Exits 1 on any failure or timeout.
extends SceneTree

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
	check(ctl.game, "no clean view")
	for f in ["for", "count", "what"]:
		check(ctl.client.supports_act_field(f) == e157, "act field %s: %s in %s" % [f, ctl.client.supports_act_field(f),
				"Engine 157" if e157 else "Engine 156"])
	check(ctl.board != null and ctl.board.digit_keys and ctl.stall != null and ctl.convo != null, "no board, stall or stage")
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
		var what := "no act field, nothing of Engine 157's offered, on E, on the board or the stall; nothing rejected"
		if e157:
			what = ("work_at for, its start and its yield; food_sell, the nudge, the food row's sale and its foot; the"
					+ " board's gift by chip and key, its foot and the chat; board and stage one at a time; nothing rejected")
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
	if not e157:
		check(not _offer().has("give_chest"), "Engine 156 offers give_chest: %s" % [_offer()])
		ctl._read_board()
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
	ctl._read_board()
	check(ctl.board.is_open(), "the board didn't open at the plaza")
	var chips: Array = ctl.board.chips_now()
	if coin < 1:
		notes.append("no coin to give at the plaza (chips %s)" % [chips.map(func(c): return c["label"])])
	else:
		check(not chips.is_empty() and str(chips[0]["label"]) == "Give 1 coin", "the board's first chip: %s" % [chips])
		var n0: int = ctl.client.seen_events.size()
		var out0: int = ctl.client.out_log.size()
		var c0: int = ctl.chat_lines.size()
		ctl._game_input(_key(KEY_1))
		check(_same(_acts(out0), [{"action": "give_chest", "count": 1, "what": "coin"}]), "key 1 sent %s" % [_acts(out0)])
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
	# the board and the stage, one at a time, on whoever is in earshot
	var hear: Array = ctl.hearers()
	if hear.is_empty():
		notes.append("nobody in earshot at the plaza: the stage's exclusion is left to test_e157_integration")
	else:
		if not ctl.board.is_open():
			ctl._read_board()
		ctl.convo.open(int(hear[0]), false)
		check(ctl.convo.is_open() and not ctl.board.is_open(), "the stage over the board: stage %s, board %s"
				% [ctl.convo.is_open(), ctl.board.is_open()])
		ctl._read_board()
		check(ctl.board.is_open() and not ctl.convo.visible, "the board over the stage: board %s, stage %s"
				% [ctl.board.is_open(), ctl.convo.visible])
	ctl.board.close()


func _market() -> void:
	if not await _go("market"):
		return
	var v: Dictionary = ctl.client.view
	if not e157:
		check(not v.has("food_sell") and not _offer().has("sell_food"), "Engine 156 sends food_sell or sell_food: %s / %s"
				% [v.get("food_sell"), _offer()])
		ctl._e_key()
		check(not ctl.e_items.any(func(x): return x.get("nudge", false)), "a nudge on an Engine 156 market: %s"
				% [ctl.e_items.map(func(x): return x["label"])])
		ctl.e_items = []
		if v.has("stall"):
			ctl.stall.open()
			check(ctl.stall.is_open() and ctl.stall.find_child("FoodRow", true, false) == null, "a food row on an Engine 156 stall")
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
	var n0: int = ctl.client.seen_events.size()
	var out0: int = ctl.client.out_log.size()
	var c0: int = ctl.chat_lines.size()
	ctl._e_key()
	var nudge: int = ctl.e_items.map(func(x): return x.get("nudge", false)).find(true)
	if surplus > 0:
		check(nudge == 0, "the nudge doesn't lead E with %d to spare: %s" % [surplus, ctl.e_items.map(func(x): return x["label"])])
		if nudge != 0:
			ctl.e_items = []
			return
		ctl._e_pick(0)
		check(ctl.stall.is_open() and ctl.stall.find_child("FoodRow", true, false) != null and _acts(out0).is_empty(),
				"the nudge's pick: page %s, sent %s" % [ctl.stall.is_open(), _acts(out0)])
		ctl._game_input(_key(KEY_0))
	else:
		check(nudge < 0, "a nudge with none to spare: %s" % [ctl.e_items.map(func(x): return x["label"])])
		ctl.e_items = []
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


func _field() -> void:
	if not await _go("field"):
		return
	var plots: Array = (ctl.client.view.get("sources", []) as Array).filter(_plot_with_room)
	if plots.is_empty():
		check(false, "no plot with room at the field: %s" % [ctl.client.view.get("sources")])
		return
	var p: Dictionary = plots[0]
	var sid := int(p["id"])
	ctl.nav.set_goal({"kind": "ground", "id": -1, "tile": Vector2i(int(p["pos"][0]), int(p["pos"][1]))})
	if not await _until(func(): return WorkUI.work_at_ids(ctl.client.view).has(sid), 60000, "plot %d in reach" % sid):
		return
	ctl.nav.cancel()
	if not await _settled():
		return
	ctl._e_key()
	var labels: Array = ctl.e_items.map(func(x): return str(x["label"]))
	var at := -1
	for i in ctl.e_items.size():
		if str(ctl.e_items[i].get("action", "")) == "work_at" and ctl.e_items[i].get("for") != null:
			at = i
			break
	if not e157:
		check(at < 0 and not _offer().has("work_for"), "a work-for pick on Engine 156: %s / %s" % [labels, _offer()])
		ctl.e_items = []
		return
	check(_offer().has("work_for") and at >= 0, "no work-for pick at plot %d: offer %s, E %s" % [sid, _offer(), labels])
	if at < 0:
		ctl.e_items = []
		return
	var for_id := int(ctl.e_items[at]["for"])
	var picked_sid := int(ctl.e_items[at]["source"])
	var n0: int = ctl.client.seen_events.size()
	var out0: int = ctl.client.out_log.size()
	var c0: int = ctl.chat_lines.size()
	ctl._e_pick(at)
	check(_same(_acts(out0), [{"action": "work_at", "for": for_id, "source": picked_sid}]), "the work-for pick sent %s" % [_acts(out0)])
	if not await _until(func(): return not _receipt_of("work_at", n0).is_empty(), 20000, "the work's receipt"):
		return
	var r := _receipt_of("work_at", n0)
	var d: Dictionary = r["data"]
	check(d.get("ok", false) and str(d.get("why", "")) == "started" and d.get("for") != null and int(d["for"]) == for_id,
			"the work's receipt: %s" % [d])
	var start := WorkUI.work_for_start_line(r, ctl.names)
	if await _settled():
		check(start != "" and _chat_has(start, c0), "the start '%s' not in the chat %s" % [start, ctl.chat_lines.slice(c0)])
	# the yield, in the feed's words: the field worked for them, the food in your own pack, never "gave"
	if await _until(func(): return not _mine(n0, func(e): return str(e.get("kind", "")) == "produce" and e["data"].get("for") != null).is_empty(),
			120000, "the work-for's yield"):
		var pr := _mine(n0, func(e): return str(e.get("kind", "")) == "produce" and e["data"].get("for") != null)
		check(int(pr["data"]["for"]) == for_id, "the yield's for: %s" % [pr["data"]])
		var line := WorkUI.produce_for_feed_line(pr, ctl.names)
		await process_frame
		check(line != "" and not line.to_lower().contains("gave") and _chat_has(line, c0) and not _chat_has("You gave", c0)
				and not _chat_has("What you carry changed", c0), "the yield's line '%s' in the chat %s" % [line, ctl.chat_lines.slice(c0)])
