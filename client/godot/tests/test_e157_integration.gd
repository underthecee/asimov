# Headless, no server (the frames are handed to the real client by hand):
#   godot --headless --path client/godot --script res://tests/test_e157_integration.gd -- --url ws://127.0.0.1:9/ --inhabit 0
# Wave E C-EI: the client's Engine 157 wiring and the main live playtest's P2 fixes (scratch/aorangi-wave-e
# 03-main-live-playtest.md §3.2-§3.9), over the engine's own welcome (tests/fixtures/arrival-welcome.json: villager 0
# at the plaza) with what each engine adds put on it here. The real client (main.tscn, ctl_inhabitant.gd) runs over its
# own live_client, whose script is swapped for Spy's (every variable kept), so what would go out is kept to read.
# 2026-12-19: talk is typed and the world is clicked (no E list), so what a pick on the list did is a click on the map
# here, through the controller's own input: the notice board, the goods stall, a plot, your bed. What only the list
# offered (a field worked for someone, the market's nudge, "Give food") went with it.
# A. Pure: live_client.act_args (act()'s path: the walk first, the args as given, `sent`) and supports_act_field;
#    menu() leaving work_for, sell_food and give_chest out of the person buttons; the controller's own words for
#    Engine 157's events, the board's view and a full source's reason; a conversation row's day; a say-back's ask; a
#    place tag kept off the plates at 1024x640; missing art; the Journal's work-for line and gifts; the board's chips
#    named by what they give, their tooltips and keys line naming no key (2026-12-20: no number is a key).
# B. Against an Engine 156 welcome: no act field, so no gift chip and no food row, and nothing of Engine 157's goes
#    out even where a view offered it; a click on the board reads it, its 1 to 4 no keys.
# C. Against an Engine 157 welcome (verbs.act's `for`, `count`, `what`): a click on the field's plot sends plain
#    work_at, never `for`, and so does Space there (Stardew's action button, 2026-12-20); work done for someone in
#    their words (never "gave"), the Journal's line; at the market a click on the stall opens it with the food row,
#    real clicks on its chips sending sell_food, one at a time (greyed while one is on its way), its foot; Space there
#    opens the page too, and a click on the map off the page puts it away and walks in the same motion; at the plaza a
#    click on the board opens it, real clicks on its chips sending give_chest, its foot and the chat, the board and the
#    stage one at a time, Space opening the board before the talk with whoever is near, a click off it putting it
#    away, the kept reading with its granary in the Journal and for the next dawn card, the gift in the day-book; a new
#    session forgets the reading.
# D. The playtest's P2s in the real client: a click on your bed at home by night rests, once (§3.3), and so does Space
#    beside it; Space with nobody's work, thing or page in reach opens the talk with the nearest who can hear you, and
#    with nothing in reach does nothing; a day on yesterday's rows (§3.5), a click on a full plot refused at once with
#    no walk, but never on the plot your own work holds (§3.6), the chat's plate kept off by the place tags (§3.7).
# E. The live playtest's P1-1 (2026-12-19): sick, with a remedy in your pockets and the server offering take_remedy,
#    the status plate says to click it, and your remedy and the sick badge at the foot are chips; a real click on
#    either sends the engine's own {"action": "take_remedy"}, one at a time (a second press says to wait and sends
#    nothing), with the click's sound; the engine's spent says it was taken (its float and sound); without the offer
#    both are plain badges again and the status plate says nothing to click. PR #317 note 3: while the talk is up
#    (the strip put away) the status plate says to close the talk to take the remedy, never to click it. At the
#    playtest's 819x512 the keys' plate is two rows (WASD, Space, Enter over M, J), the chat raised over it and the
#    pockets strip beside it, never over it.
# Exits 1 on any failure.
extends SceneTree

const FIXTURE := "res://tests/fixtures/arrival-welcome.json"
const LiveClient := preload("res://scripts/live_client.gd")
const Game := preload("res://scripts/game_rules.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const MapView := preload("res://scripts/map_view.gd")
const ClickNav := preload("res://scripts/click_nav.gd")
const Journal := preload("res://scripts/journal_ui.gd")
const Art := preload("res://scripts/art.gd")
const NoticeBoard := preload("res://scripts/notice_board.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const WorkUI := preload("res://scripts/work_ui.gd")
const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const PD := 144  # the fixture's ticks_per_day
const ME := 0

# the work sources' table (welcome.world.sources): a field plot gives food (no `good`), a tree wood
const SOURCES := [
	{"kind": "plot", "name": "field plot", "label": "work the plot", "doing": "working the plot", "job": "farmer",
			"place": "field", "room": 2, "effort": 300},
	{"kind": "tree", "name": "timber tree", "label": "cut wood", "doing": "cutting wood", "job": "woodcutter",
			"place": "woods", "room": 2, "stock": 4, "effort": 300, "good": "wood"}]
const GOODS := [
	{"id": "axe", "label": "axe", "plural": "axes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["woodcutter"]},
	{"id": "hoe", "label": "hoe", "plural": "hoes", "price": 4, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]}]


class Spy extends "res://scripts/live_client.gd":
	## live_client as it is, but what it would send is kept (not `sent`: that is live_client's signal).
	var out_log := []

	func _send(m: Dictionary) -> void:
		out_log.append(m.duplicate(true))


var main: Node
var ctl
var bad := []
var base := {}
var _eid := 5000


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a := OS.get_cmdline_user_args()
	if not ("--inhabit" in a and "--url" in a):
		printerr("usage: ... --script res://tests/test_e157_integration.gd -- --url ws://127.0.0.1:9/ --inhabit 0")
		quit(1)
		return
	base = JSON.parse_string(FileAccess.get_file_as_string(FIXTURE))
	_pure()
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)
	_run.call_deferred()


# ---------------------------------------------------------------- frames

func _welcome(e157: bool) -> Dictionary:
	## The fixture's welcome with goods, a goods stall, work sources and the night's rest; with Engine 157's act fields
	## (verbs.act's `for`, `count`, `what`, and its two acts) where `e157`.
	var w: Dictionary = base.duplicate(true)
	w["world"]["goods"] = GOODS.duplicate(true)
	w["world"]["sources"] = SOURCES.duplicate(true)
	w["verbs"]["act"]["good"] = ["axe", "hoe"]
	w["verbs"]["act"]["source"] = [0, 40]
	w["rest"] = {"from": 126, "to": 36, "tps": 8}
	if e157:
		w["verbs"]["act"]["for"] = [0, 7]
		w["verbs"]["act"]["count"] = [1, 999]
		w["verbs"]["act"]["what"] = ["coin", "food"]
		w["verbs"]["act"]["action"] = (w["verbs"]["act"]["action"] as Array) + ["sell_food", "give_chest"]
	return w


func _frame(m: Dictionary) -> void:
	## A frame as the server would send it, through the client's own reading of it.
	var out := m.duplicate(true)
	out["protocol"] = LiveClient.PROTOCOL
	ctl.client._handle(JSON.stringify(out))


func _view(w: Dictionary, tick: int, extra := {}) -> Dictionary:
	var v: Dictionary = (w["view"] as Dictionary).duplicate(true)
	v["tick"] = tick
	v.merge(extra.duplicate(true), true)
	return v


func _tick(tick: int, evs: Array, v: Dictionary) -> void:
	_frame({"type": "tick", "tick": tick, "events": evs, "view": v})


func _ev(kind: String, tick: int, data: Dictionary, actor := ME, origin := "rule") -> Dictionary:
	_eid += 1
	return {"id": _eid, "kind": kind, "tick": tick, "origin": origin, "actor": actor, "parents": [], "data": data}


func _key(code: Key, shift := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.shift_pressed = shift
	ev.pressed = true
	return ev


func _frames(n := 3) -> void:
	## A few frames, so the map draws the view just taken (map_view.frame: what a click finds).
	for _i in n:
		await process_frame


func _drawn(what: String) -> Rect2:
	## Where the map drew the goods stall or the notice board this frame (map_view.frame), or Rect2().
	var map = main.get("map")
	return map.frame.get(what, Rect2()) if map != null else Rect2()


func _box(spots: Dictionary, id: int) -> Rect2:
	## A few pixels round where the map drew thing or source `id` (map_view.frame's things or sources; a thing's ids
	## came through JSON, as floats), or Rect2().
	for k in spots:
		if typeof(k) in [TYPE_INT, TYPE_FLOAT] and int(k) == id:
			return Rect2((spots[k] as Vector2) - Vector2(2, 2), Vector2(4, 4))
	return Rect2()


func _click_on(kind: String, box: Rect2) -> bool:
	## A left click on the map, through the controller's own input (_game_input, then _click), at the first point of a
	## grid over `box` where ClickNav.pick finds `kind` (a body drawn over part of it keeps that part): false with none.
	var map = main.get("map")
	if map == null or box.size.x <= 0.0:
		return false
	for fy in [0.5, 0.3, 0.7, 0.15, 0.85]:
		for fx in [0.5, 0.3, 0.7, 0.15, 0.85]:
			var at: Vector2 = box.position + box.size * Vector2(fx, fy)
			var p: Dictionary = ClickNav.pick(at, map.frame, ME, ctl.hearers(), ctl.client.view.get("things", []),
					map.frame.get("goods_stall", Rect2()), ctl.client.view.get("sources", []), map.frame.get("notice_board", Rect2()))
			if str(p["kind"]) == kind:
				var ev := InputEventMouseButton.new()
				ev.button_index = MOUSE_BUTTON_LEFT
				ev.pressed = true
				ev.position = at
				ctl._game_input(ev)
				return true
	return false


func _intents() -> Array:
	## The acts the client sent, oldest first: each its args.
	return ctl.client.out_log.filter(func(m): return str(m.get("verb", "")) == "act").map(func(m): return m["args"])


func _same(a, b) -> bool:
	## Equal as JSON says them (sorted keys; an int stays an int, which Engine 157's act checks ask for).
	return JSON.stringify(a) == JSON.stringify(b)


func _chat_has(s: String, since := 0) -> bool:
	return ctl.chat_lines.slice(since).any(func(l): return str(l).contains(s))


func _spy_on(c) -> void:
	## The client's script becomes Spy's, every variable kept (the model, the socket, the welcome): the controller, the
	## map and main.gd keep the same object, and its signals keep their connections.
	var keep := {}
	for p in c.get_property_list():
		if int(p["usage"]) & PROPERTY_USAGE_SCRIPT_VARIABLE:
			keep[str(p["name"])] = c.get(str(p["name"]))
	c.set_script(Spy)
	for k in keep:
		c.set(k, keep[k])


# ---------------------------------------------------------------- A. pure

func _pure() -> void:
	var names := {3: "Roellen Kaorri", 6: "Saro Talenba"}
	# live_client.act_args: act()'s path, with the args as given
	var sp = Spy.new()
	var said := []
	sp.sent.connect(func(w): said.append(w))
	sp.view_tick = 70
	sp.walk_want = Vector2i(4, 2)
	var id: String = sp.act_args("work_at", {"source": 30, "for": 3})
	check(sp.out_log.size() == 2 and str(sp.out_log[0].get("args", {}).get("action", "")) == "walk",
			"act_args didn't send the walk taken on screen first: %s" % [sp.out_log])
	var m: Dictionary = sp.out_log[-1]
	check(str(m.get("type")) == "intent" and str(m.get("verb")) == "act" and str(m.get("id")) == id and int(m.get("seen_tick", -1)) == 70
			and _same(m.get("args"), {"action": "work_at", "source": 30, "for": 3}), "act_args' intent: %s" % [m])
	check(said == ["step", "act"], "act_args' `sent` (the walk's, then the act's): %s" % [said])
	var mine := {"count": 2, "action": "not this"}
	sp.act_args("sell_food", mine)
	check(_same(mine, {"count": 2, "action": "not this"}) and _same(sp.out_log[-1]["args"], {"action": "sell_food", "count": 2}),
			"act_args and the caller's args: %s / %s" % [mine, sp.out_log[-1]["args"]])
	check(str(sp.out_log[-1]["id"]) != id, "act_args reused an id")
	# supports_act_field: the welcome's verbs.act, never the engine's number
	check(not sp.supports_act_field("for"), "a field supported before any welcome")
	sp.welcome = _welcome(false)
	check(not sp.supports_act_field("for") and not sp.supports_act_field("count") and not sp.supports_act_field("what")
			and sp.supports_act_field("source"), "an Engine 156 welcome's act fields")
	sp.welcome = _welcome(true)
	check(sp.supports_act_field("for") and sp.supports_act_field("count") and sp.supports_act_field("what"),
			"an Engine 157 welcome's act fields")
	sp.welcome = {"verbs": {"act": ["for"]}}
	check(not sp.supports_act_field("for"), "a malformed verbs.act read as a field")
	# menu(): Engine 157's offers name no villager to act on
	var v157 := {"present": [{"id": 3, "name": "Roellen Kaorri"}], "offer": {"work_at": [30], "work_for": [3, 6],
			"sell_food": [5], "give_chest": [], "give_food": [3]}}
	var menu := LiveClient.menu(v157)
	check(menu.size() == 1 and str(menu[0]["action"]) == "give_food", "menu() with Engine 157's offers: %s" % [menu])

	# the controller's own words for Engine 157's events (verb_words names none of them yet)
	var produce := _ev("produce", 80, {"food": 3, "source": 30, "for": 3})
	var w1 := Inhabitant.own_e157_words(produce, ME, names)
	check(str(w1.get("line", "")) == "Worked the field for Roellen Kaorri: 3 food" and bool(w1.get("pin", false))
			and int(w1.get("sign", 0)) == 1 and not "gave" in str(w1.get("line", "")).to_lower(), "a field worked for someone: %s" % [w1])
	var start := _ev("receipt", 70, {"action": "work_at", "ok": true, "why": "started", "source": 30, "kind": "plot", "effort": 300, "for": 3})
	var w2 := Inhabitant.own_e157_words(start, ME, names)
	check(str(w2.get("line", "")) == "Started on the field for Roellen Kaorri." and bool(w2.get("chat", false)) and not bool(w2.get("pin", false)),
			"its start: %s" % [w2])
	check(Inhabitant.own_e157_words(_ev("produce", 80, {"food": 3}), ME, names).is_empty()
			and Inhabitant.own_e157_words(_ev("receipt", 70, {"action": "work_at", "ok": true, "why": "started", "source": 30}), ME, names).is_empty()
			and Inhabitant.own_e157_words(_ev("produce", 80, {"food": 3, "source": 30, "for": 3}, 6), ME, names).is_empty()
			and Inhabitant.own_e157_words(_ev("receipt", 70, {"action": "give_food", "ok": true, "why": "gave", "to": 3}), ME, names).is_empty()
			and Inhabitant.own_e157_words(_ev("receipt", 70, {"action": "sell_at_stall", "ok": true, "why": "sold good", "goods": {"axe": 1}}), ME, names).is_empty(),
			"own_e157_words took an Engine 156 event, or another's")
	var sold := Inhabitant.own_e157_words(_ev("receipt", 90, {"action": "sell_food", "ok": true, "why": "sold food", "food": 5, "coin": 10}, ME, "player"), ME, names)
	check(str(sold.get("line", "")) == "Sold 5 food · +10 coin" and not bool(sold.get("pin", false)), "a food sale's receipt: %s" % [sold])
	var gone := Inhabitant.own_e157_words(_ev("receipt", 90, {"action": "sell_food", "ok": false, "why": "not at market"}, ME, "player"), ME, names)
	check(str(gone.get("line", "")).contains("You're no longer at the market.") and str(gone.get("line", "")).begins_with("[color=#e07070]"),
			"a food sale refused: %s" % [gone])
	var gift := Inhabitant.own_e157_words(_ev("receipt", 90, {"action": "give_chest", "ok": true, "why": "gave to the village", "what": "coin", "count": 5}, ME, "player"), ME, names)
	check(str(gift.get("line", "")) == "You gave 5 coin to the village chest." and bool(gift.get("pin", false)) and int(gift.get("sign", 0)) == -1,
			"a gift's receipt: %s" % [gift])
	var poor := Inhabitant.own_e157_words(_ev("receipt", 90, {"action": "give_chest", "ok": false, "why": "no coin to give"}, ME, "player"), ME, names)
	check(str(poor.get("line", "")).contains("You don't have enough coin for that gift.") and not bool(poor.get("pin", true)),
			"a gift refused: %s" % [poor])
	# the board's view: no give_chest offered where the server takes no gift's args
	var pz := {"tick": 80, "coin": 25, "offer": {"give_chest": [], "offer": [3]}, "chest": {"coin": 312}}
	var stripped := Inhabitant.board_view(pz, false)
	check(not (stripped["offer"] as Dictionary).has("give_chest") and _same(stripped["offer"], {"offer": [3]}) and NoticeBoard.give_chips(stripped).is_empty()
			and (pz["offer"] as Dictionary).has("give_chest") and Inhabitant.board_view(pz, true) == pz and not NoticeBoard.give_chips(pz).is_empty(),
			"board_view: %s" % [stripped])
	# a source that no walk would let you work (§3.6); own-trade full sources wait for the engine (side-worker displacement)
	var src_tbl := WorkUI.from_welcome({"world": {"sources": SOURCES}})
	check(Inhabitant.full_source_reason({}) == "" and Inhabitant.full_source_reason({"id": 1, "room": 2, "working": 2}) == "no room"
			and Inhabitant.full_source_reason({"id": 1, "kind": "plot", "room": 2, "working": 2}, src_tbl, "crafter") == "no room"
			and Inhabitant.full_source_reason({"id": 1, "kind": "plot", "room": 2, "working": 2}, src_tbl, "farmer") == ""
			and Inhabitant.full_source_reason({"id": 1, "kind": "plot", "room": 2, "working": 2}, src_tbl, "") == ""
			and Inhabitant.full_source_reason({"id": 1, "kind": "other", "room": 2, "working": 2}, src_tbl, "farmer") == ""
			and Inhabitant.full_source_reason({"id": 1, "kind": "plot", "room": 2, "working": 2}, {}, "farmer") == ""
			and Inhabitant.full_source_reason({"id": 1, "stock": 0, "room": 2, "working": 0}) == "nothing left"
			and Inhabitant.full_source_reason({"id": 1, "stock": 0, "room": 1, "working": 1}) == "nothing left"
			and Inhabitant.full_source_reason({"id": 1, "kind": "tree", "stock": 0, "room": 2, "working": 2}, src_tbl, "woodcutter") == "nothing left"
			and Inhabitant.full_source_reason({"id": 1, "room": 2, "working": 1}) == "" and Inhabitant.full_source_reason({"id": 1}) == "",
			"full_source_reason")
	check(Inhabitant.works_at({"work": {"source": 1, "kind": "plot", "progress": 0, "of": 300}}, 1)
			and not Inhabitant.works_at({"work": {"source": 1}}, 2) and not Inhabitant.works_at({"work": "busy"}, 1)
			and not Inhabitant.works_at({"work": {"source": null}}, 1) and not Inhabitant.works_at({}, 1), "works_at")

	# a conversation row's time says its day when it isn't today's (§3.5)
	check(ConvoStage.row_stamp(PD + 75, PD + 75, PD) == "12:30" and ConvoStage.row_stamp(PD, PD + 75, PD) == "00:00"
			and ConvoStage.row_stamp(86, PD + 75, PD) == "Yesterday 14:20" and ConvoStage.row_stamp(86, 2 * PD + 10, PD) == "Day 1 14:20"
			and ConvoStage.row_stamp(PD - 1, PD, PD) == "Yesterday 23:50", "row_stamp: %s, %s, %s"
			% [ConvoStage.row_stamp(86, PD + 75, PD), ConvoStage.row_stamp(86, 2 * PD + 10, PD), ConvoStage.row_stamp(PD - 1, PD, PD)])

	# a say-back is an ask as game_rules.ask_prompt reads it (the "!" over the asker; it is answered in words, typed)
	var sb := {"from": 4, "name": "Barovo Kaorri", "action": "sayback", "until": 90, "question": "Do you mean 2 food by noon?"}
	var ask_v: Dictionary = base["view"].duplicate(true)
	ask_v["asks"] = [sb]
	check(Game.ask_prompt(ask_v).get("action") == "sayback", "ask_prompt's action: %s" % [Game.ask_prompt(ask_v)])

	# §3.7: a place's tag at 1024x640 (the map in its own units at the default --ui-scale 1.25: 819.2 x 512) stays off
	# the chat's plate and the keys' plate; with none it is where it was
	var size := Vector2(819.2, 512.0)
	var th := Look.FS_SMALL + 8.0
	var hints := Rect2(12, 470, 400, 32)
	var chat := Rect2(12, 330, 368, 132)
	var tw := Look.width("market", Look.FS_SMALL) + 14.0
	var old := Vector2(clampf(120.0, tw / 2.0 + 6.0, size.x - tw / 2.0 - 6.0), clampf(600.0, 6.0, size.y - 70.0))
	check(MapView.tag_top(120.0, 600.0, tw, th, size, []) == old, "a tag with no plates moved: %s" % [MapView.tag_top(120.0, 600.0, tw, th, size, [])])
	var at := MapView.tag_top(120.0, 600.0, tw, th, size, [hints, chat])
	var box := Rect2(Vector2(at.x - tw / 2.0, at.y), Vector2(tw, th))
	check(at.y >= 6.0 and not box.intersects(chat) and not box.intersects(hints) and at.y + th <= chat.position.y,
			"the market's tag over the chat (§3.7): %s" % [at])
	check(MapView.tag_top(700.0, 600.0, tw, th, size, [hints, chat]) == Vector2(700.0, size.y - 70.0),
			"a tag clear of the plates moved: %s" % [MapView.tag_top(700.0, 600.0, tw, th, size, [hints, chat])])
	check(MapView.tag_top(120.0, 200.0, tw, th, size, [hints, chat]) == Vector2(120.0, 200.0), "a tag above the plates moved")
	check(MapView.tag_top(120.0, 600.0, tw, th, size, [Rect2(0, 4, 500, 500)]) == Vector2(-1, -1), "a tag with no room left was drawn")
	var stack := MapView.tag_top(120.0, 600.0, tw, th, size, [chat, Rect2(12, 300, 300, 40)])
	check(stack.y >= 6.0 and stack.y + th <= 300.0, "a tag rising onto a second plate: %s" % [stack])

	# §3.9: art with no file is the plain shapes, with no error (the run's log counts USER ERROR lines)
	check(Art.tex("woods") == null and Art.tex("soft_crops") == null and Art.tex("crops") != null, "missing art")

	# the Journal: a field worked for someone is work, in the feed's words; gifts to the village by day
	var j = Journal.new()
	j.take_events([produce, _ev("produce", 81, {"food": 2})], ME, names)
	var logged: Array = j.heard_log.map(func(r): return str(r[1]))
	check(logged.size() == 1 and logged[0].contains("Worked the field for Roellen Kaorri: 3 food") and not logged[0].to_lower().contains("gave"),
			"the Journal's work-for line: %s" % [logged])
	j.free()
	var gifts := [_ev("chest_gift", 90, {"coin": 5, "chest": 317}), _ev("chest_gift", PD + 20, {"food": 1, "store": 55}),
			_ev("chest_gift", PD + 21, {"coin": 2, "chest": 319}, 6)]
	gifts.append(gifts[0].duplicate(true))
	var by_day := Journal.gift_lines(gifts, ME, PD)
	check(_same(by_day, {0: ["Gave 5 coin to the village chest"], 1: ["Gave 1 food to the granary"]}), "gift_lines: %s" % [by_day])
	var rows := [{"day": 0, "made": {"food": 3}}, {"day": 1, "made": {}}]
	var page := Journal.household_lines(rows, {}, "", [], null, by_day)
	check(page == ["[b]Day 2[/b]", "Gave 1 food to the granary", "", "[b]Day 1[/b]", "Made 3 food", "Gave 5 coin to the village chest"],
			"the day-book with gifts: %s" % [page])
	check(Journal.household_lines(rows, {}, "", []) == ["[b]Day 1[/b]", "Made 3 food"], "the day-book without gifts changed")

	# the notice board's chips, named by what they give, their tooltips and the keys line naming no key (2026-12-20)
	var nb = NoticeBoard.new()
	root.add_child(nb)
	var gv := {"tick": 80, "coin": 25, "food": 3, "offer": {"give_chest": []}, "chest": {"coin": 312, "granary": {"food": 54, "target": 66}}}
	nb.open(NoticeBoard.civic_of(gv), 0, "", gv)
	var tip0 := str((nb.find_child("GiveCoin1", true, false) as Control).tooltip_text)
	var tip1 := str((nb.find_child("GiveFood1", true, false) as Control).tooltip_text)
	check(tip0 == "Give 1 coin to the village chest" and tip1 == "Give 1 food to the village granary" and nb.get("digit_keys") == null
			and (nb.find_child("Hint", true, false) as Label).text == "Click to give · Esc to close",
			"the chips' tooltips and keys line: '%s' / '%s' / '%s'" % [tip0, tip1, (nb.find_child("Hint", true, false) as Label).text])
	nb.queue_free()


# ---------------------------------------------------------------- the real client

func _run() -> void:
	await process_frame
	await process_frame
	ctl = main.get("ctl")
	if ctl == null or ctl.client == null or ctl.board == null or ctl.stall == null or ctl.convo == null:
		printerr("FAIL: no inhabitant controller in the clean view")
		quit(1)
		return
	var waited := 0.0  # the dead socket (port 9) fails before any welcome: wait for it, so that no drop lands mid-run
	while not ctl.client._closed and waited < 5.0:
		await create_timer(0.1).timeout
		waited += 0.1
	ctl.client._closed = true
	# the playtest's 1024x640 window at the default --ui-scale 1.25: 819 x 512 of the layout's units (§3.7; a headless
	# run has no screen to scale for, so its window is sized in those units)
	root.size = Vector2i(819, 512)
	main._layout()
	await process_frame
	_spy_on(ctl.client)
	check(ctl.client.get("out_log") is Array and ctl.client.sent.is_connected(ctl._on_sent),
			"the client's spy: %s, `sent` connected %s" % [ctl.client.get_script(), ctl.client.sent.is_connected(ctl._on_sent)])
	check(ctl.board.get("digit_keys") == null, "the board still has number keys")
	# the keys' plate at 819 wide: two rows of it (Look.KEYS_WRAP), and the chat raised over it to match
	var plate: Vector2 = Look.keys_plate(Look.key_rows(Pockets.KEY_HINTS, 819.0))
	check(Look.key_rows(Pockets.KEY_HINTS, 819.0).size() == 2 and is_equal_approx(ctl.ui["chat"].offset_bottom, -(10.0 + plate.y + 8.0))
			and is_equal_approx(plate.y, 58.0), "the chat over a two-row keys' plate: bottom %s, plate %s" % [ctl.ui["chat"].offset_bottom, plate])
	await _e156()
	await _e157()
	await _p2()
	await _remedy()
	if bad.is_empty():
		print("e157 integration: ok (act_args and the act fields; Engine 156: no gift, sale or food row, nothing of Engine"
				+ " 157's sent, the board read by a click; Engine 157: a plot's click and Space send no `for`, work for someone in"
				+ " their words, the stall by a click or Space and its food row's sales by real clicks and foot, a click off it"
				+ " putting it away, the board by a click or Space and its gifts by real clicks (no number a key) and their foot,"
				+ " board and stage one at a time, the reading's granary and the dawn's, the day-book's gift, forgotten by a new"
				+ " session; P2: one rest by a click on the bed or Space, Space's talk with the nearest and nothing with nothing"
				+ " near, yesterday's rows, a full plot refused at the click, tags off the chat; P1-1: a sick body's remedy and"
				+ " sick badge take_remedy by a click while it is offered, one at a time, its float and sound, plain badges again"
				+ " once taken, the status plate honest while the talk hides the strip; the two-row keys' plate at 819 wide)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _e156() -> void:
	## B. An Engine 156 welcome: nothing of Engine 157's shows or goes out, even where a view offers it.
	var w := _welcome(false)
	var t := int(w["view"]["tick"])
	_frame(w)
	_frame({"type": "events", "events": []})
	await process_frame
	check(ctl._caught_up, "the E156 welcome didn't catch up")
	check(not ctl.client.supports_act_field("for") and not ctl.client.supports_act_field("count") and not ctl.client.supports_act_field("what"),
			"an E156 welcome's act fields")
	# the plaza's chest: a click on the board reads it, as PR #299's: no chips, its 1 to 4 no keys
	var chest := {"coin": 312, "tithe_last": 41}
	_tick(t + 1, [], _view(w, t + 1, {"chest": chest}))
	await _frames()
	check(_click_on("notice_board", _drawn("notice_board")), "no notice board drawn where a click finds it: %s" % [_drawn("notice_board")])
	check(ctl.board.is_open() and ctl.board.chips_now().is_empty() and ctl.board.lines_now()[0] == "Village chest: 312 coin"
			and ctl.chest_read == {"chest": 312, "tick": t + 1}, "the E156 board: %s / %s / %s" % [ctl.board.lines_now(), ctl.board.chips_now(), ctl.chest_read])
	check(not ctl.board.key(_key(KEY_1)), "an E156 board took key 1")
	var sent0: int = _intents().size()
	# a view offering Engine 157's acts to a client whose server takes none of their args: no chip, nothing sent
	var odd := {"chest": chest, "coin": 25, "offer": {"give_chest": [], "sell_food": [5], "work_at": [30], "work_for": [3]},
			"sources": [{"id": 30, "kind": "plot", "pos": [-5, 1], "room": 2, "working": 0}]}
	_tick(t + 2, [], _view(w, t + 2, odd))
	check(ctl.board.is_open() and ctl.board.chips_now().is_empty(), "gift chips on an E156 board: %s" % [ctl.board.chips_now()])
	ctl.board.close()
	ctl._give_chest("coin", 1)
	ctl._sell_food(1)
	var notes: int = ctl.chat_lines.size()
	ctl._choose_work_at(30, "Work the field for Roellen Kaorri", 3)
	check(_intents().size() == sent0 and ctl.pending.is_empty() and _chat_has("can't be done in this world", notes),
			"Engine 157's acts went out to an E156 server: %s" % [_intents().slice(sent0)])
	# its market: a click on the goods stall opens its page, with no food row
	var market := {"place": "market", "pos": [14, 0], "present": [], "activity": "shop", "stall": {"axe": 2, "hoe": 1},
			"prices": {"axe": 4, "hoe": 4}, "sell_prices": {"axe": 3, "hoe": 3}, "offer": {"buy_at_stall": ["axe", "hoe"]}}
	_tick(t + 3, [], _view(w, t + 3, market))
	await _frames()
	check(_click_on("goods_stall", _drawn("goods_stall")), "no goods stall drawn where a click finds it: %s" % [_drawn("goods_stall")])
	await process_frame
	check(ctl.stall.is_open() and ctl.stall.food.is_empty() and ctl.stall.find_child("FoodRow", true, false) == null, "a food row on an E156 stall")
	ctl.stall.close()

func _e157() -> void:
	## C. An Engine 157 welcome.
	var w := _welcome(true)
	var t := int(w["view"]["tick"])
	_frame(w)
	_frame({"type": "events", "events": []})
	await process_frame
	check(ctl.client.supports_act_field("for") and ctl.client.supports_act_field("count") and ctl.client.supports_act_field("what"),
			"an E157 welcome's act fields")
	check(ctl.board.last_read().is_empty(), "a new session kept the board's reading")

	# C1. the field: a click on its plot works it, plain work_at even where the view offers whom the work may be for (a
	# field worked for someone is no click's; the engine's events for it, an earlier client's acts in the backlog, still
	# read in their words, never "gave")
	var plot := {"id": 30, "kind": "plot", "pos": [-3, 32], "room": 2, "working": 0}
	var field := {"place": "field", "pos": [-3, 31], "activity": "work", "food": 2,
			"present": [{"id": 6, "name": "Saro Talenba", "pos": [-8, 29], "asleep": false, "role": "guard", "kin": false}],
			"sources": [plot], "offer": {"work_at": [30], "work_for": [3, 6]}}
	_tick(t + 1, [], _view(w, t + 1, field))
	await _frames()
	var sent0: int = _intents().size()
	var plot_at := _box(main.get("map").frame.get("sources", {}), 30)
	check(_click_on("source", plot_at), "the field's plot wasn't drawn where a click finds it: %s" % [plot_at])
	check(_intents().size() == sent0 + 1 and _same(_intents()[-1], {"action": "work_at", "source": 30}) and not ctl.pending.is_empty(),
			"a click on the field's plot sent %s, pending %s" % [_intents().slice(sent0), ctl.pending])
	ctl.pending = {}
	# Space (Stardew's action button, 2026-12-20): the work in reach from where you stand, before Saro beside you; the
	# same plain work_at, and no walk
	ctl._game_input(_key(KEY_SPACE))
	check(_intents().size() == sent0 + 2 and _same(_intents()[-1], {"action": "work_at", "source": 30}) and not ctl.pending.is_empty()
			and ctl.nav.goal.is_empty() and not ctl.convo.visible, "Space at the field's plot sent %s, pending %s, stage %s"
			% [_intents().slice(sent0), ctl.pending, ctl.convo.visible])
	ctl.pending = {}
	var c0: int = ctl.chat_lines.size()
	var start := _ev("receipt", t + 2, {"action": "work_at", "ok": true, "why": "started", "source": 30, "kind": "plot", "effort": 300, "for": 3})
	_tick(t + 2, [start], _view(w, t + 2, field.merged({"work": {"source": 30, "kind": "plot", "progress": 0, "of": 300}}, true)))
	check(_chat_has("Started on the field for Roellen Kaorri.", c0), "its start: chat %s" % [ctl.chat_lines.slice(c0)])
	var yield_ev := _ev("produce", t + 7, {"food": 3, "source": 30, "for": 3})
	_tick(t + 7, [yield_ev], _view(w, t + 7, field.merged({"food": 5}, true)))
	check(_chat_has("Worked the field for Roellen Kaorri: 3 food", c0) and not _chat_has("gave Roellen", c0) and not _chat_has("What you carry changed", c0)
			and not _chat_has("You harvest", c0), "its yield in the chat: %s" % [ctl.chat_lines.slice(c0)])
	check(ctl.journal.heard_log.any(func(r): return str(r[1]).contains("Worked the field for Roellen Kaorri: 3 food")),
			"the Journal's work-for line: %s" % [ctl.journal.heard_log.slice(-3)])

	# C2. the market: a click on the goods stall opens its page with the food row; real clicks on its chips send
	# sell_food, one act at a time (no key is the page's but Esc, 2026-12-20)
	var market := {"place": "market", "pos": [14, 0], "present": [], "activity": "shop", "food": 9, "coin": 9,
			"stall": {"axe": 2, "hoe": 1}, "prices": {"axe": 4, "hoe": 4}, "sell_prices": {"axe": 3, "hoe": 3},
			"offer": {"buy_at_stall": ["axe", "hoe"], "sell_food": [5]}, "food_sell": {"keep": 4, "surplus": 5, "price": 2}}
	var t2 := t + 10
	_tick(t2, [], _view(w, t2, market))
	await _frames()
	sent0 = _intents().size()
	check(_click_on("goods_stall", _drawn("goods_stall")), "no goods stall drawn where a click finds it: %s" % [_drawn("goods_stall")])
	await process_frame
	await process_frame
	check(ctl.stall.is_open() and not ctl.stall.food.is_empty() and ctl.stall.find_child("FoodRow", true, false) != null
			and _intents().size() == sent0, "the stall's click: page %s, row %s, sent %s" % [ctl.stall.is_open(), ctl.stall.food, _intents().slice(sent0)])
	for k in [_key(KEY_0), _key(KEY_0, true), _key(KEY_1), _key(KEY_E)]:
		ctl._game_input(k)
	check(_intents().size() == sent0 and ctl.stall.is_open(), "a key at the food row: %s" % [_intents().slice(sent0)])
	var one = ctl.stall.find_child("SellFood1", true, false)
	check(one is Button and (one as Button).tooltip_text == "Sell 1 food to the market for 2 coin", "the Sell 1 chip: %s" % [one])
	_press(one)
	await process_frame
	check(_intents().size() == sent0 + 1 and _same(_intents()[-1], {"action": "sell_food", "count": 1})
			and str(ctl.pending.get("label", "")) == "Sell 1 food at the market", "a click on Sell 1: %s / %s" % [_intents().slice(sent0), ctl.pending])
	var c1: int = ctl.chat_lines.size()
	await process_frame
	var all_chip = ctl.stall.find_child("SellFoodAll", true, false)
	check(all_chip is Button and (all_chip as Button).disabled, "the food row's chips aren't greyed while a sale is on its way")
	_press(all_chip)
	await process_frame
	check(_intents().size() == sent0 + 1, "a second sale while the first is pending: %s" % [_intents().slice(sent0)])
	var sale := _ev("receipt", t2 + 3, {"action": "sell_food", "ok": true, "why": "sold food", "food": 1, "coin": 2}, ME, "player")
	var sell := _ev("sell", t2 + 3, {"food": 1})
	var after := market.merged({"food": 8, "coin": 11, "offer": {"buy_at_stall": ["axe", "hoe"], "sell_food": [4]},
			"food_sell": {"keep": 4, "surplus": 4, "price": 2}}, true)
	_tick(t2 + 3, [sell, sale], _view(w, t2 + 3, after))
	await process_frame
	check(ctl.stall.foot_text() == "Sold 1 food · +2 coin" and ctl.pending.is_empty() and not _chat_has("What you carry changed", c1),
			"the sale's foot: '%s', chat %s" % [ctl.stall.foot_text(), ctl.chat_lines.slice(c1)])
	await process_frame
	_press(ctl.stall.find_child("SellFoodAll", true, false))
	await process_frame
	check(_same(_intents()[-1], {"action": "sell_food", "count": 4}) and str(ctl.pending.get("label", "")) == "Sell 4 food at the market",
			"a click on Sell 4: %s" % [_intents()[-1]])
	var nope := _ev("receipt", t2 + 4, {"action": "sell_food", "ok": false, "why": "not that much", "food": 3}, ME, "player")
	_tick(t2 + 4, [nope], _view(w, t2 + 4, after))
	await process_frame
	check(ctl.stall.foot_text() == "You only have 3 food to sell." and _chat_has("You only have 3 food to sell.", c1),
			"a refused sale: '%s'" % ctl.stall.foot_text())
	ctl.stall.close()
	# Space at the market, nothing nearer in reach: the stall's page, and nothing sent; Space again over it does
	# nothing; a click on the map off the page puts it away and walks there in the same motion (a Stardew shop)
	sent0 = _intents().size()
	ctl._game_input(_key(KEY_SPACE))
	await process_frame
	check(ctl.stall.is_open() and _intents().size() == sent0, "Space at the market: page %s, sent %s" % [ctl.stall.is_open(), _intents().slice(sent0)])
	ctl._game_input(_key(KEY_SPACE))
	check(ctl.stall.is_open() and _intents().size() == sent0 and not ctl.convo.visible, "Space over the stall's page did something")
	check(_click_on("ground", Rect2(Vector2(40, 150), Vector2(240, 200))), "no ground drawn where a click finds it")
	check(not ctl.stall.is_open() and (not ctl.can_walk() or str(ctl.nav.goal.get("kind", "")) == "ground"),
			"a click off the stall's page: page %s, walk %s" % [ctl.stall.is_open(), ctl.nav.goal])
	ctl.nav.cancel()

	# C3. the plaza: a click on the board opens it; real clicks on its chips give to the village (no number is a key);
	# its foot; one page at a time with the stage
	var d := 2
	var t3 := d * PD + 60
	var last_day := {"day": d - 1, "tithed": 41, "watch": 30, "granary": {"food": 12, "coin": 36}, "alms": {"coin": 3, "food": 0}, "upkeep": 58}
	var chest := {"coin": 312, "tithe_last": 41, "granary": {"food": 54, "target": 66}, "float": 60, "last_day": last_day}
	var plaza := {"place": "plaza", "pos": [-5, 0], "coin": 25, "food": 3, "chest": chest,
			"offer": (w["view"]["offer"] as Dictionary).merged({"give_chest": []}, true)}
	_tick(t3, [], _view(w, t3, plaza))
	check(_same(ctl.chest_read, NoticeBoard.reading_of(chest, t3)) and (ctl.chest_read.get("granary", {}) as Dictionary).get("food") == 54,
			"the kept reading: %s" % [ctl.chest_read])
	await _frames()
	ctl.convo.open(3, false)
	check(ctl.convo.is_open(), "the stage didn't open on Roellen")
	check(_click_on("notice_board", _drawn("notice_board")), "no notice board drawn where a click finds it: %s" % [_drawn("notice_board")])
	await process_frame
	check(ctl.board.is_open() and not ctl.convo.visible, "a click on the board with the stage open: board %s, stage %s" % [ctl.board.is_open(), ctl.convo.visible])
	var chips: Array = ctl.board.chips_now().map(func(c): return str(c["label"]))
	check(chips == ["Give 1 coin", "Give 5 coin", "Give 10 coin", "Give 1 food to the granary"], "the board's chips: %s" % [chips])
	var tip: Control = ctl.board.find_child("GiveCoin5", true, false)
	check(tip != null and tip.tooltip_text == "Give 5 coin to the village chest" and ctl.board._hint.text == "Click to give · Esc to close",
			"the chips as said: '%s' / '%s'" % [tip.tooltip_text if tip != null else "", ctl.board._hint.text])
	sent0 = _intents().size()
	for k in [KEY_1, KEY_2, KEY_3, KEY_4]:
		ctl._game_input(_key(k))
	check(_intents().size() == sent0 and ctl.board.is_open(), "a number key on the board gave: %s" % [_intents().slice(sent0)])
	_press(tip)
	await process_frame
	check(_intents().size() == sent0 + 1 and _same(_intents()[-1], {"action": "give_chest", "what": "coin", "count": 5})
			and str(ctl.pending.get("label", "")) == "Give 5 coin to the village chest", "a click on Give 5 coin: %s / %s" % [_intents().slice(sent0), ctl.pending])
	var cw: int = ctl.chat_lines.size()
	_press(ctl.board.find_child("GiveCoin1", true, false))
	await process_frame
	check(_intents().size() == sent0 + 1 and _chat_has("Your last act hasn't landed yet.", cw), "a second gift while the first is pending")
	var c2: int = ctl.chat_lines.size()
	var gave := _ev("chest_gift", t3 + 1, {"coin": 5, "chest": 317})
	var got := _ev("receipt", t3 + 1, {"action": "give_chest", "ok": true, "why": "gave to the village", "what": "coin", "count": 5}, ME, "player")
	var given := plaza.merged({"coin": 20, "chest": chest.merged({"coin": 317}, true)}, true)
	_tick(t3 + 1, [gave, got], _view(w, t3 + 1, given))
	await process_frame
	check(ctl.board.is_open() and ctl.board.foot_text() == "You gave 5 coin to the village chest." and _chat_has("You gave 5 coin to the village chest.", c2)
			and not _chat_has("What you carry changed", c2) and ctl.board.lines_now()[0] == "Village chest: 317 coin",
			"the gift's foot: '%s', chat %s, lines %s" % [ctl.board.foot_text(), ctl.chat_lines.slice(c2), ctl.board.lines_now()])
	_press(ctl.board.find_child("GiveFood1", true, false))
	await process_frame
	check(_same(_intents()[-1], {"action": "give_chest", "what": "food", "count": 1}), "a click on Give 1 food: %s" % [_intents()[-1]])
	var refused := _ev("receipt", t3 + 2, {"action": "give_chest", "ok": false, "why": "no food to give"}, ME, "player")
	_tick(t3 + 2, [refused], _view(w, t3 + 2, given))
	check(ctl.board.foot_text() == "You don't have enough food for that gift." and _chat_has("You don't have enough food for that gift.", c2),
			"a refused gift: '%s'" % ctl.board.foot_text())
	# the stage and the board: one at a time, whichever comes last
	ctl.convo.open(3, false)
	check(ctl.convo.is_open() and not ctl.board.is_open(), "the stage over the board: stage %s, board %s" % [ctl.convo.is_open(), ctl.board.is_open()])
	check(_click_on("notice_board", _drawn("notice_board")) and ctl.board.is_open() and not ctl.convo.visible, "the board over the stage")
	# Space at the plaza, the chest's reading in the view: the board's page before the talk with whoever is near; a
	# click on the map off it puts it away
	ctl.board.close()
	ctl._game_input(_key(KEY_SPACE))
	await process_frame
	check(ctl.board.is_open() and not ctl.convo.visible, "Space at the plaza: board %s, stage %s" % [ctl.board.is_open(), ctl.convo.visible])
	check(_click_on("ground", Rect2(Vector2(40, 150), Vector2(240, 200))) and not ctl.board.is_open(), "a click off the board's page left it up")
	ctl.nav.cancel()
	check(_click_on("notice_board", _drawn("notice_board")) and ctl.board.is_open(), "the board again by a click")
	# what you read, kept for the dawn card the next morning (Engine 157's last_day) and the Journal away from the plaza
	var read: Dictionary = ctl.board.last_read()
	check(int(read.get("tick", -1)) == t3 + 2 and _same(read.get("last_day"), last_day) and int(read.get("chest", -1)) == 317,
			"the board's last reading: %s" % [read])
	var dawn: Array = ctl.dawn_lines(d + 1, _view(w, (d + 1) * PD + 1, plaza))
	check(dawn.any(func(l): return l is Dictionary and str(l.get("key", "")) == "civic"), "no civic line at the next dawn: %s" % [dawn])
	check(not ctl.dawn_lines(d + 2, _view(w, (d + 2) * PD + 1, plaza)).any(func(l): return l is Dictionary and str(l.get("key", "")) == "civic"),
			"a civic line two dawns after the reading")
	ctl.board.close()
	_tick(t3 + 3, [], _view(w, t3 + 3, {"place": "market", "pos": [14, 0], "coin": 20, "food": 3}))
	ctl.journal.open_page("household")
	var ht: String = ctl.journal._body.text
	check(ht.contains("Chest 317 coin · granary 54/66 · read Day 3, ") and ht.contains("Gave 5 coin to the village chest"),
			"the Household tab: %s" % ht.left(500))
	ctl.journal.close_page()
	# another session: no reading of the board is this one's
	_frame(w)
	check(ctl.board.last_read().is_empty() and ctl.chest_read.is_empty() and not ctl.board.is_open(), "a new session kept the board's reading")
	_frame({"type": "events", "events": []})
	await process_frame


func _p2() -> void:
	## D. The playtest's P2s in the real client (an Engine 156 welcome: none of these needs Engine 157).
	var w := _welcome(false)
	var t := int(w["view"]["tick"])
	_frame(w)
	_frame({"type": "events", "events": []})
	await process_frame
	# §3.3: at home by night, a click on your bed rests until morning: the night's one rest, never the bed's use too
	var night := PD + 130
	var home := {"place": "home_0", "pos": [-20, -21], "present": [], "activity": "home", "route": null,
			"things": [{"id": 5, "kind": "bed", "pos": [-20, -20], "reach": true}], "offer": {"use": [5], "work": []}}
	_tick(night, [], _view(w, night, home))
	await _frames()
	check(not ctl.client.rest_offer.is_empty(), "the welcome's rest offer")
	var out0: int = ctl.client.out_log.size()
	var bed_at := _box(main.get("map").frame.get("things", {}), 5)
	check(_click_on("thing", bed_at), "the bed wasn't drawn where a click finds it: %s" % [bed_at])
	var went: Array = ctl.client.out_log.slice(out0)
	check(went.size() == 1 and str(went[0].get("type", "")) == "control" and str(went[0].get("op", "")) == "rest" and ctl.pending.is_empty(),
			"a click on the bed at home by night (§3.3): %s, pending %s" % [went, ctl.pending])
	# Space beside it by night: the same one rest, no walk
	out0 = ctl.client.out_log.size()
	ctl._game_input(_key(KEY_SPACE))
	went = ctl.client.out_log.slice(out0)
	check(went.size() == 1 and str(went[0].get("op", "")) == "rest" and ctl.pending.is_empty() and ctl.nav.goal.is_empty(),
			"Space beside the bed by night: %s" % [went])
	var by_day := Inhabitant.thing_act(_view(w, PD + 70, home), ctl.client.me, 5, ctl.client.rest_offer, PD)
	check(by_day == "use", "a click on the bed by day: '%s'" % by_day)
	# §3.5: yesterday's line on the stage says its day
	var day2 := 2 * PD + 75
	var line := _ev("said", PD + 86, {"with": 3, "text": "Good morning, Roellen."}, ME, "player")
	_tick(PD + 86, [line], _view(w, PD + 86))
	_tick(day2, [], _view(w, day2))
	# Space with no work, thing, page or board in reach: the talk with the nearest who can hear you (Roellen, 3.6 tiles
	# off, before Saro and Tariel)
	if ctl.convo.visible:
		ctl.convo.close()
	ctl._game_input(_key(KEY_SPACE))
	check(ctl.convo.is_open() and ctl.convo.target_id == 3, "Space at the plaza with no board: stage %s on %s" % [ctl.convo.is_open(), ctl.convo.target_id])
	ctl.convo.close()
	root.gui_release_focus()
	ctl.convo.open(3, false)
	await process_frame
	var thread: String = ctl.convo._thread.get_parsed_text()
	check(thread.contains("Yesterday 14:20") and thread.contains("Good morning, Roellen."), "yesterday's row on the stage (§3.5): %s" % thread.right(300))
	ctl.convo.close()
	# §3.6: a click on a full plot says why at once and walks nowhere; one with room is walked to as before
	var full := {"id": 31, "kind": "plot", "pos": [-1, 3], "room": 2, "working": 2}
	var free := {"id": 32, "kind": "plot", "pos": [-9, 3], "room": 2, "working": 0}
	_tick(day2 + 1, [], _view(w, day2 + 1, {"present": [], "sources": [full, free], "offer": {"work": []}}))
	for _i in 3:
		await process_frame
	# nothing in reach (no one here, plots the view doesn't offer to work): Space does nothing, and says nothing
	var quiet0: int = ctl.client.out_log.size()
	var quiet_c: int = ctl.chat_lines.size()
	ctl._game_input(_key(KEY_SPACE))
	check(ctl.client.out_log.size() == quiet0 and ctl.chat_lines.size() == quiet_c and not ctl.convo.visible and not ctl.stall.is_open()
			and not ctl.board.is_open(), "Space with nothing in reach: sent %s, said %s" % [ctl.client.out_log.slice(quiet0), ctl.chat_lines.slice(quiet_c)])
	var map = main.get("map")
	var spots: Dictionary = map.frame.get("sources", {})
	check(spots.has(31) and spots.has(32), "the plots weren't drawn: %s" % [spots])
	if spots.has(31) and spots.has(32):
		ctl.nav.cancel()
		var c3: int = ctl.chat_lines.size()
		ctl._click(spots[31])
		check(ctl.nav.goal.is_empty() and _chat_has("Can't work the plot: it's full, with no room for another worker.", c3),
				"a click on a full plot (§3.6): goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(c3)])
		if ctl.can_walk():
			ctl._click(spots[32])
			check(str(ctl.nav.goal.get("kind", "")) == "source" and int(ctl.nav.goal.get("id", -1)) == 32,
					"a click on a plot with room didn't walk there: %s" % [ctl.nav.goal])
			# your own work's plot, stepped off: its count still holds you, so it isn't full to you; the click walks back
			ctl.nav.cancel()
			_tick(day2 + 2, [], _view(w, day2 + 2, {"present": [], "sources": [full, free], "offer": {"work": []},
					"work": {"source": 31, "kind": "plot", "progress": 900, "of": 3000}}))
			await process_frame
			var c4: int = ctl.chat_lines.size()
			ctl._click(spots[31])
			check(str(ctl.nav.goal.get("kind", "")) == "source" and int(ctl.nav.goal.get("id", -1)) == 31 and not _chat_has("it's full", c4),
					"a click on the plot your work holds: goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(c4)])
			# own-trade full plot: a farmer may displace an unheld side worker, so the click walks and lets the engine decide
			ctl.nav.cancel()
			ctl.client.me["role"] = "farmer"
			_tick(day2 + 3, [], _view(w, day2 + 3, {"present": [], "sources": [full, free], "offer": {"work": []}}))
			await process_frame
			var c5: int = ctl.chat_lines.size()
			ctl._click(spots[31])
			check(str(ctl.nav.goal.get("kind", "")) == "source" and int(ctl.nav.goal.get("id", -1)) == 31 and not _chat_has("it's full", c5),
					"a farmer's click on a full plot (§3.6): goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(c5)])
			# own-trade empty tree: stock 0 is still refused at the click
			ctl.nav.cancel()
			var empty_tree := {"id": 33, "kind": "tree", "pos": [-5, 3], "stock": 0, "room": 2, "working": 2}
			ctl.client.me["role"] = "woodcutter"
			_tick(day2 + 4, [], _view(w, day2 + 4, {"present": [], "sources": [full, free, empty_tree], "offer": {"work": []}}))
			for _i in 3:
				await process_frame
			var spots2: Dictionary = map.frame.get("sources", {})
			check(spots2.has(33), "the empty tree wasn't drawn: %s" % [spots2])
			if spots2.has(33):
				var c6: int = ctl.chat_lines.size()
				ctl._click(spots2[33])
				check(ctl.nav.goal.is_empty() and _chat_has("Can't cut wood: it's empty, with nothing left to work.", c6),
						"a woodcutter's click on an empty tree (§3.6): goal %s, chat %s" % [ctl.nav.goal, ctl.chat_lines.slice(c6)])
			ctl.client.me["role"] = "crafter"
		ctl.nav.cancel()
	# §3.7: while the chat's plate shows, the place tags keep off it
	for n in 5:  # a plate some lines tall, as a minute's play leaves it
		ctl._chat_note("Line %d in the chat." % n)
	for _i in 3:
		await process_frame
	var keep: Array = map._tag_keep_out()
	var plate: Control = ctl.ui["chat_back"]
	var want: Rect2 = map.get_global_transform_with_canvas().affine_inverse() * plate.get_global_transform_with_canvas() * Rect2(Vector2.ZERO, plate.size)
	check(plate.modulate.a > 0.0 and keep.any(func(r): return r is Rect2 and (r as Rect2).is_equal_approx(want))
			and keep.any(func(r): return r is Rect2 and (r as Rect2).is_equal_approx(map._hints_rect)),
			"the tags' keep-out (§3.7): %s, plate %s, hints %s" % [keep, want, map._hints_rect])
	# a place whose name would sit on the chat's plate (its top edge just inside the plate's foot): its tag is drawn
	# above the plate, clear of the keys' plate too
	var fr: Dictionary = map.frame
	var k := float(fr["k"])
	var lo: Vector2 = fr["lo"]
	var origin: Vector2 = fr["origin"]
	var under: Vector2 = (Vector2(want.position.x + 80.0, want.end.y - 6.0) - origin) / k + lo
	var top_y := floori(under.y)
	ctl.client.places["test_yard"] = {"anchor": [int(floor(under.x)) + 1, top_y + 1], "rect": [int(floor(under.x)), top_y, 3, 2]}
	for _i in 3:
		await process_frame
	var natural: float = (Vector2(0, top_y) - lo).y * k + origin.y - Look.FS_SMALL - 12.0
	var drawn: Array = map._tag_rects.filter(func(x): return str(x[0]) == "test yard")
	check(Rect2(Vector2(want.position.x, natural), Vector2(40, Look.FS_SMALL + 8.0)).intersects(want), "the test place's tag wouldn't meet the plate: %s / %s" % [natural, want])
	check(drawn.size() == 1 and not (drawn[0][1] as Rect2).intersects(want) and not (drawn[0][1] as Rect2).intersects(map._hints_rect)
			and (drawn[0][1] as Rect2).end.y <= want.position.y, "a place tag over the chat's plate (§3.7): %s, plate %s" % [drawn, want])
	ctl.client.places.erase("test_yard")


# ---------------------------------------------------------------- E. P1-1: a remedy by a click

func _press(c: Control) -> void:
	## A real left click on `c` where it is drawn (root.push_input: the GUI first, as a player's click).
	var at := c.get_global_rect().get_center()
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


func _chips(bar: Control) -> Array:
	return bar.find_children("*", "Button", true, false).filter(func(b): return str(b.name) in ["Remedy", "Sick"])


func _remedy() -> void:
	## E. The live playtest's P1-1: sick in the clean view, the remedy in your pockets is clicked to take it.
	var w := _welcome(false)
	(w["world"]["goods"] as Array).append({"id": "remedy", "label": "remedy", "plural": "remedies", "price": 5,
			"maker_role": "healer", "use": "sick"})
	w["verbs"]["act"]["good"] = ["axe", "hoe", "remedy"]
	_frame(w)
	_frame({"type": "events", "events": []})
	await process_frame
	if ctl.convo.visible:
		ctl.convo.close()
	ctl.nav.cancel()
	ctl.pending = {}
	var t := int(w["view"]["tick"]) + 3 * PD
	var sick := {"present": [], "sick": 2, "goods": {"remedy": 1}, "offer": {"take_remedy": []}}
	_tick(t, [], _view(w, t, sick))
	await _frames(4)
	var bar: Control = ctl.pockets
	check(bar != null and bar.is_visible_in_tree(), "the pockets strip isn't shown: %s" % [bar])
	check(Words.needs(ctl.client.view, ctl.goods_tbl) == "Sick: 2 days left. Click your remedy to take it.",
			"the status plate's line while a remedy is offered: '%s'" % Words.needs(ctl.client.view, ctl.goods_tbl))
	var chips := _chips(bar)
	check(chips.map(func(b): return str(b.name)) == ["Remedy", "Sick"], "the remedy's chips: %s" % [chips.map(func(b): return str(b.name))])
	if chips.size() != 2:
		return
	var rem: Button = chips[0]
	var badge: Button = chips[1]
	check(rem.tooltip_text == "1 remedy · Click to take a remedy" and badge.tooltip_text == "Sick, 2 days left · Click to take a remedy"
			and rem.icon != null and badge.icon != null, "the chips' tooltips and pictures: '%s', '%s'" % [rem.tooltip_text, badge.tooltip_text])
	for b in chips:
		check(b.focus_mode == Control.FOCUS_NONE and b.mouse_filter == Control.MOUSE_FILTER_STOP and not b.disabled and b.is_visible_in_tree(),
				"%s takes the keys or no click" % b.name)
	# a real click on the sick badge: the engine's own act, its label in hand, the click's sound; it walks nowhere
	var out0: int = ctl.client.out_log.size()
	ctl.sfx.history = []  # the last Sfx.HISTORY names asked for: from here on
	var c0: int = ctl.chat_lines.size()
	_press(badge)
	await process_frame
	var went: Array = ctl.client.out_log.slice(out0).filter(func(m): return str(m.get("verb", "")) == "act")
	check(went.size() == 1 and _same(went[0]["args"], {"action": "take_remedy"}), "a click on the sick badge sent %s" % [went])
	check(str(ctl.pending.get("label", "")) == "Take a remedy" and ctl.sfx.history == ["click"] and not ctl.nav.active(),
			"the act in hand: pending %s, sounds %s, walk %s" % [ctl.pending, ctl.sfx.history, ctl.nav.goal])
	# a second press while it is on its way: says to wait, sends nothing
	_press(rem)
	await process_frame
	check(ctl.client.out_log.slice(out0).filter(func(m): return str(m.get("verb", "")) == "act").size() == 1
			and _chat_has("Your last act hasn't landed yet. Try again in a moment.", c0),
			"a press while the remedy is on its way: sent %s, chat %s" % [ctl.client.out_log.slice(out0), ctl.chat_lines.slice(c0)])
	# the engine takes it: the receipt (ok, not in the chat), the remedy spent on the sickness, the offer gone
	var t2 := t + 1
	var act_id := int(ctl.pending.get("id", 0))
	var rcpt := _ev("receipt", t2, {"action": "take_remedy", "ok": true, "why": "took remedy"})
	rcpt["parents"] = [act_id]
	var spent := _ev("spent", t2, {"goods": {"remedy": 1}, "on": "sick"}, ME, "player")
	spent["parents"] = [rcpt["id"]]
	ctl.sfx.history = []
	_tick(t2, [rcpt, spent], _view(w, t2, {"present": [], "sick": 2, "goods": {"remedy": 0}, "offer": {}}))
	await _frames(4)
	check(ctl.pending.is_empty(), "the remedy taken, still pending: %s" % [ctl.pending])
	check(ctl.floaters.any(func(f): return str(f.get("text", "")) == "Took 1 remedy") and ctl.sfx.history.has("remedy"),
			"the remedy's float and sound: %s, %s" % [ctl.floaters, ctl.sfx.history])
	check(not _chat_has("you take a remedy", c0) and not _chat_has("Not sent", c0), "the chat after the remedy: %s" % [ctl.chat_lines.slice(c0)])
	# the offer gone: no chip, the sick badge a plain badge again, and the status plate says nothing to click
	check(_chips(bar).is_empty() and bar.find_children("*", "PanelContainer", true, false).any(func(c): return (c as Control).tooltip_text == "Sick, 2 days left"),
			"the strip once the remedy is taken: chips %s" % [_chips(bar).map(func(b): return str(b.name))])
	check(Words.needs(ctl.client.view, ctl.goods_tbl) == "Sick: 2 days left; your work goes at half pace.",
			"the status plate's line once taken: '%s'" % Words.needs(ctl.client.view, ctl.goods_tbl))
	# PR #317 note 3: the talk up puts the pockets strip away, so the status plate doesn't say to click a remedy it hid:
	# it says to close the talk first, and to click again once the talk is put away
	var t3 := t2 + 1
	var roellen: Array = (w["view"]["present"] as Array).filter(func(p): return int(p["id"]) == 3)
	_tick(t3, [], _view(w, t3, {"present": roellen, "sick": 2, "goods": {"remedy": 1}, "offer": {"take_remedy": []}}))
	await _frames(3)
	var map = main.get("map")
	check(bar.is_visible_in_tree() and map.status_need(ctl.client.view) == "Sick: 2 days left. Click your remedy to take it." and _chips(bar).size() == 2,
			"the status plate with the strip up: '%s'" % map.status_need(ctl.client.view))
	# the strip beside the two-row keys' plate at 819 wide, never over it
	var hr: Rect2 = map.get_global_transform_with_canvas() * map._hints_rect
	var pr: Rect2 = bar.get_global_transform_with_canvas() * Rect2(Vector2.ZERO, bar.size)
	check(hr.size.is_equal_approx(Look.keys_plate(Look.key_rows(Pockets.KEY_HINTS, 819.0))) and pr.size.x > 100.0 and not pr.intersects(hr)
			and pr.end.x <= 819.0 - 10.0, "the strip and the keys' plate at 819x512: %s / %s" % [pr, hr])
	ctl.convo.open(3, false)
	await _frames(3)
	check(ctl.convo.is_open() and not bar.is_visible_in_tree() and map.status_need(ctl.client.view) == "Sick: 2 days left. Close the talk to take your remedy.",
			"the status plate with the talk over the strip: shown %s, '%s'" % [bar.is_visible_in_tree(), map.status_need(ctl.client.view)])
	ctl.convo.close()
	await _frames(3)
	check(bar.is_visible_in_tree() and map.status_need(ctl.client.view) == "Sick: 2 days left. Click your remedy to take it." and _chips(bar).size() == 2,
			"the status plate once the talk is put away: '%s'" % map.status_need(ctl.client.view))
	# a remedy in hand but none offered (taken already for this sickness): a plain badge, which no click acts on
	_tick(t2 + 1, [], _view(w, t2 + 1, {"present": [], "sick": 2, "goods": {"remedy": 1}, "offer": {}}))
	await _frames(4)
	var out1: int = ctl.client.out_log.size()
	var plain: Array = bar.find_children("*", "TextureRect", true, false).filter(func(c): return (c as Control).tooltip_text == "1 remedy")
	check(_chips(bar).is_empty() and plain.size() == 1, "a remedy with none offered: chips %s, badge %s" % [_chips(bar), plain])
	if plain.size() == 1:
		_press(plain[0])
		await process_frame
	check(ctl.client.out_log.slice(out1).filter(func(m): return str(m.get("verb", "")) == "act").is_empty() and ctl.pending.is_empty(),
			"a click on a remedy not offered sent %s" % [ctl.client.out_log.slice(out1)])

