# "Rest until morning" (P2-A, Wave D 02 §3.1.6). First with no server: when a click on your bed rests until morning
# (the world's welcome.rest, at your own home, on no route, 21:00 to 06:00, no ask waiting; else the bed is only used,
# and a thing is never handed: ctl_inhabitant.thing_act, 2026-12-19), the words for its start, end and refusals (never
# "slept": a held body stays awake at home), the keys that end it, and how the client reads the welcome, the status
# and cant_rest (a refusal, not a drop). Then, against a live server started with a fresh world held until the hello:
#   python -m asiimov.live --out OUT --agents 25 --core-v2 --tps 1 --rest-tps 8 --hold-until-inhabit --port 8781
#   godot --headless --path client/godot --script res://tests/test_rest.gd -- --url ws://127.0.0.1:8781/ --inhabit 3
# the real client (main.tscn) at home past midnight: a click on your bed (no list, no menu) starts the rest (the clock
# at the night's pace, the map dimmed, the night's line), a key gets you up; again, and dawn ends it; by day the bed
# is only used and the server's refusal is a line in the chat with the connection still open. Exits 1 on any failure
# or timeout.
extends SceneTree

const LiveClient := preload("res://scripts/live_client.gd")
const Game := preload("res://scripts/game_rules.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const OFFER := {"from": 126, "to": 36, "tps": 8.0}

var bad := []
var main: Node
var ctl
var phase := 0
var started := 0
var live := false
var fails := []       # the client's failed() reasons, which a refusal must not add to
var refused := []     # rest_refused() whys
var refused_at := -1  # the view tick the server's refusal came at


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	started = Time.get_ticks_msec()
	_test_rules()
	_test_words()
	_test_keys()
	_test_client()
	var a := OS.get_cmdline_user_args()
	live = "--url" in a and "--inhabit" in a
	if not live:
		_finish()
		return
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)


func _finish() -> void:
	if bad.is_empty():
		print("rest: ok (when a click on the bed rests, the words, the keys, the client's reading%s)"
				% (", and the real client resting against the server: a click on the bed, the night's pace, the dim, a key, dawn, a refusal by day" if live else ""))
	else:
		for x in bad.slice(0, 40):
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)
	phase = -1


func _test_rules() -> void:
	var me := {"id": 3, "home": "home_1"}
	var v := {"tick": 126, "place": "home_1", "route": null, "asks": []}
	check(Game.rest_ok(v, me, OFFER), "no rest at home at 21:00")
	check(Game.rest_ok(v.merged({"tick": 143}, true), me, OFFER) and Game.rest_ok(v.merged({"tick": 144}, true), me, OFFER)
			and Game.rest_ok(v.merged({"tick": 144 + 35}, true), me, OFFER), "no rest from 23:50 through 05:50")
	check(not Game.rest_ok(v.merged({"tick": 125}, true), me, OFFER) and not Game.rest_ok(v.merged({"tick": 144 + 36}, true), me, OFFER)
			and not Game.rest_ok(v.merged({"tick": 60}, true), me, OFFER), "a rest offered by day (20:50, 06:00, 10:00)")
	check(not Game.rest_ok(v.merged({"place": "plaza"}, true), me, OFFER) and not Game.rest_ok(v.merged({"place": null}, true), me, OFFER),
			"a rest offered away from home")
	check(not Game.rest_ok(v.merged({"route": {"from": [0, 0], "to": "plaza", "depart": 120, "arrive": 130}}, true), me, OFFER),
			"a rest offered on the way somewhere")
	check(not Game.rest_ok(v.merged({"asks": [{"from": 4, "action": "ask_food"}]}, true), me, OFFER), "a rest offered with an ask waiting")
	check(not Game.rest_ok(v, me, {}), "a rest offered where the world offers none (an older server: no dead pick)")
	check(not Game.rest_ok({}, me, OFFER) and not Game.rest_ok(v, {}, OFFER), "a rest offered with no view or no welcome")
	check(Game.rest_ok(v.merged({"tick": 100}, true), me, {"from": 96, "to": 30, "tps": 8.0}), "the window isn't the offer's own")
	# what a click on a thing does (ctl_inhabitant.thing_act): your bed by night, where the world offers it, rests until
	# morning; else what the server offers for it, picked up before used; never a hand-over, which is said in words
	var bed := {"id": 12, "kind": "bed", "pos": [3, 4], "reach": true}
	var flower := {"id": 13, "kind": "flower", "pos": [4, 4], "reach": true}
	var night := v.merged({"things": [bed, flower], "carried": [{"id": 14, "kind": "flower"}],
			"offer": {"use": [12], "take": [13], "hand": [4]}}, true)
	check(Inhabitant.thing_act(night, me, 12, OFFER, 144) == "rest_night", "a click on the bed by night: %s" % Inhabitant.thing_act(night, me, 12, OFFER, 144))
	check(Inhabitant.thing_act(night, me, 12, {}, 144) == "use", "the bed where the world offers no rest: %s" % Inhabitant.thing_act(night, me, 12, {}, 144))
	check(Inhabitant.thing_act(night.merged({"tick": 60}, true), me, 12, OFFER, 144) == "use", "the bed by day")
	check(Inhabitant.thing_act(night.merged({"asks": [{"from": 4, "action": "ask_food"}]}, true), me, 12, OFFER, 144) == "use",
			"the bed rested with an ask waiting")
	check(Inhabitant.thing_act(night.merged({"offer": {}}, true), me, 12, {}, 144) == "", "the bed with nothing offered")
	check(Inhabitant.thing_act(night, me, 13, OFFER, 144) == "take", "a flower on the ground isn't picked up")
	check(Inhabitant.thing_act(night.merged({"offer": {"take": [13.0], "use": [13.0]}}, true), me, 13, OFFER, 144) == "take",
			"picked up before used (JSON's floats)")
	check(Inhabitant.thing_act(night, me, 14, OFFER, 144) == "" and Inhabitant.thing_act(night.merged({"offer": {"hand": [14]}}, true), me, 14, OFFER, 144) == "",
			"a thing only handed did something")
	check(Inhabitant.thing_act(night, me, 99, OFFER, 144) == "", "a thing the view doesn't have did something")


func _test_words() -> void:
	var lines := [Game.REST_ITEM, Game.REST_LINE]
	var fire := [{"id": 9, "kind": "fire", "actor": null, "data": {"family": 1}, "tick": 150}]
	var sick := [{"id": 9, "kind": "sick", "actor": 3, "data": {}, "tick": 150}]
	var someone := [{"id": 9, "kind": "said", "actor": 5, "data": {"to": 3}, "tick": 150}]
	check(Game.rest_end_line("dawn", [], 3) == "You rest until morning.", "dawn: %s" % Game.rest_end_line("dawn", [], 3))
	check(Game.rest_end_line("disturbed", someone, 3) == "Someone is at your door.", "someone came: %s" % Game.rest_end_line("disturbed", someone, 3))
	check(Game.rest_end_line("disturbed", fire, 3) == "You get up." and Game.rest_end_line("disturbed", sick, 3) == "You get up.",
			"a fire or your sickness is someone at the door")
	check(Game.rest_end_line("disturbed", [sick[0].merged({"actor": 5}, true)], 3) == "Someone is at your door.", "someone else's sickness")
	check(Game.rest_end_line("woken", [], 3) == "You get up." and Game.rest_end_line("act", [], 3) == "You get up.", "a key or an act")
	check(Game.rest_end_line("paused", [], 3) == "The world is paused." and Game.rest_end_line("left", [], 3) == "", "paused or left")
	for why in ["dawn", "disturbed", "woken", "act", "paused"]:
		lines.append(Game.rest_end_line(why, someone, 3))
	for why in ["day", "away", "route", "ask", "pending", "paused", "no_body", ""]:
		var l := Game.rest_refusal_line(why)
		check(l != "", "no words for cant_rest %s" % why)
		lines.append(l)
	check(Game.rest_refusal_line("day") == "You can rest from 21:00 until 06:00." and Game.rest_refusal_line("away") == "You can rest only at home.",
			"the refusals' words: %s, %s" % [Game.rest_refusal_line("day"), Game.rest_refusal_line("away")])
	for l in lines:
		check(not ("slept" in str(l).to_lower() or "sleep" in str(l).to_lower() or "asleep" in str(l).to_lower()),
				"a rest's words say the body slept: %s" % l)
		for ch in str(l):
			check(ch.unicode_at(0) < 128 or FONT_HAS.contains(ch), "%s isn't in the font (%s)" % [ch, l])
	check(Game.REST_DIM == 0.4, "the map isn't drawn at 60%% while resting: %s" % Game.REST_DIM)


func _key(code: Key, pressed := true, echo := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.pressed = pressed
	ev.echo = echo
	return ev


func _test_keys() -> void:
	check(Game.rest_key(_key(KEY_SPACE)) and Game.rest_key(_key(KEY_E)) and Game.rest_key(_key(KEY_ESCAPE)) and Game.rest_key(_key(KEY_UP)),
			"a key doesn't end a rest")
	check(not Game.rest_key(_key(KEY_SPACE, false)) and not Game.rest_key(_key(KEY_SPACE, true, true)), "a release or a held key's repeat ends it")
	for k in [KEY_SHIFT, KEY_CTRL, KEY_ALT, KEY_META]:
		check(not Game.rest_key(_key(k)), "a modifier alone ends a rest: %d" % k)
	var click := InputEventMouseButton.new()
	click.button_index = MOUSE_BUTTON_LEFT
	click.pressed = true
	check(Game.rest_key(click), "a click doesn't end a rest")
	var wheel := InputEventMouseButton.new()
	wheel.button_index = MOUSE_BUTTON_WHEEL_UP
	wheel.pressed = true
	check(not Game.rest_key(wheel) and not Game.rest_key(InputEventMouseMotion.new()), "the wheel or a move ends a rest")


func _test_client() -> void:
	var c := LiveClient.new()
	c.scope = "inhabitant"
	var got := {"rest": [], "refused": [], "failed": [], "status": 0}
	c.rest_changed.connect(func(m): got["rest"].append(m))
	c.rest_refused.connect(func(w): got["refused"].append(w))
	c.failed.connect(func(r): got["failed"].append(r))
	c.status_changed.connect(func(_m): got["status"] += 1)
	var welcome := {"type": "welcome", "protocol": LiveClient.PROTOCOL, "view_tick": 130, "tps": 1.0, "paused": false,
			"world": {"me": {"id": 3, "home": "home_1"}, "map": {"places": {}}, "ticks_per_day": 144}, "view": {"tick": 130}}
	c._handle(JSON.stringify(welcome))
	check(c.rest_offer.is_empty() and not c.resting, "a welcome with no rest offered one: %s" % [c.rest_offer])
	c._handle(JSON.stringify(welcome.merged({"rest": OFFER}, true)))
	check(c.rest_offer.get("to") == 36.0 and float(c.rest_offer.get("tps")) == 8.0, "the welcome's rest: %s" % [c.rest_offer])
	c._handle(JSON.stringify({"type": "status", "protocol": LiveClient.PROTOCOL, "paused": false, "tps": 8.0, "view_tick": 131,
			"rest": {"until": 180}}))
	check(c.resting and c.rest_until == 180 and c.tps == 8.0 and got["rest"].size() == 1 and got["status"] == 1,
			"a rest's start: resting %s until %d at %s" % [c.resting, c.rest_until, c.tps])
	c._handle(JSON.stringify({"type": "status", "protocol": LiveClient.PROTOCOL, "paused": false, "tps": 8.0, "view_tick": 131}))
	check(c.resting and got["rest"].size() == 1, "a plain status ended the rest")
	c._handle(JSON.stringify({"type": "status", "protocol": LiveClient.PROTOCOL, "paused": false, "tps": 1.0, "view_tick": 180,
			"rest": null, "why": "dawn"}))
	check(not c.resting and c.rest_until == -1 and c.tps == 1.0 and got["rest"].size() == 2 and str(got["rest"][1]["why"]) == "dawn",
			"a rest's end: resting %s at %s, %s" % [c.resting, c.tps, got["rest"]])
	c._handle(JSON.stringify({"type": "error", "protocol": LiveClient.PROTOCOL, "reason": "cant_rest", "why": "day"}))
	check(got["refused"] == ["day"] and got["failed"].is_empty(), "cant_rest: refused %s, failed %s" % [got["refused"], got["failed"]])
	c._handle(JSON.stringify({"type": "error", "protocol": LiveClient.PROTOCOL, "reason": "body_taken"}))
	check(got["failed"] == ["body_taken"], "another error isn't a failure any more: %s" % [got["failed"]])
	c._handle(JSON.stringify({"type": "status", "protocol": LiveClient.PROTOCOL, "paused": false, "tps": 8.0, "view_tick": 131,
			"rest": {"until": 180}}))
	c._handle(JSON.stringify(welcome))
	check(not c.resting and c.rest_offer.is_empty(), "a new welcome kept the rest")


func _chat_has(text: String) -> bool:
	return ctl.chat_lines.any(func(l): return text in str(l))


func _bed() -> int:
	## Your bed, as the view has it at home ({kind: "bed"} among view.things), or -1.
	for t in ctl.client.view.get("things", []):
		if t is Dictionary and str(t.get("kind", "")) == "bed":
			return int(t["id"])
	return -1


func _click_bed(bed: int) -> bool:
	## A click where the map drew your bed (map_view.frame.things), as a player's: the clean view's own input. False when
	## the map hasn't drawn it.
	var map = main.get("map")
	if map == null or not (map.frame.get("things") is Dictionary):
		return false
	for k in map.frame["things"]:
		if int(k) == bed:
			var click := InputEventMouseButton.new()
			click.button_index = MOUSE_BUTTON_LEFT
			click.pressed = true
			click.position = map.frame["things"][k]
			ctl.unhandled_input(click)
			return true
	return false


func _process(_delta: float) -> bool:
	if phase < 0 or not live:
		return phase < 0
	if Time.get_ticks_msec() - started > 90000:
		check(false, "timed out in phase %d (resting %s, view %s, chat %s)" % [phase, ctl.client.resting if ctl != null else null,
				ctl.client.view.get("tick") if ctl != null else null, ctl.chat_lines.slice(-4) if ctl != null else null])
		_finish()
		return true
	if ctl == null:
		ctl = main.get("ctl") if main.is_inside_tree() else null
		if ctl != null:
			ctl.client.failed.connect(func(r): fails.append(r))
			ctl.client.rest_refused.connect(func(w): refused.append(w))
		return false
	var v: Dictionary = ctl.client.view
	if v.is_empty() or v.get("asleep", true) or not ctl.ui.has("chat") or ctl.client.me.is_empty():
		return false
	var tick := int(v["tick"])
	match phase:
		0:  # past midnight at home, in a world that offers it: a click on your bed starts it, with no list or menu
			if not ctl.game or ctl.client.rest_offer.is_empty():
				check(false, "no clean view, or no rest offered: game %s, offer %s" % [ctl.game, ctl.client.rest_offer])
				_finish()
				return true
			if tick % 144 >= 36 or str(v.get("place", "")) != str(ctl.client.me["home"]):
				check(false, "not at home by night: tick %d at %s" % [tick, v.get("place")])
				_finish()
				return true
			var bed := _bed()
			var tpd: int = ctl.client.ticks_per_day()
			if bed < 0 or Inhabitant.thing_act(v, ctl.client.me, bed, ctl.client.rest_offer, tpd) != "rest_night":
				check(false, "no bed to rest in at home at night: %s, %s" % [v.get("things"), v.get("offer")])
				_finish()
				return true
			check(Inhabitant.thing_act(v, ctl.client.me, bed, {}, tpd) != "rest_night", "the bed rests where the world offers none")
			if not _click_bed(bed):
				return false  # the map hasn't drawn the bed yet
			check(ctl.e_items.is_empty() and not ctl.convo.visible, "a click on the bed opened a list or a conversation")
			phase = 1
		1:  # the night passes: the clock at the night's pace, the map dimmed, the night's line; a key gets you up
			if not ctl.client.resting:
				return false
			check(ctl.client.rest_until == 36 and ctl.client.tps == float(ctl.client.rest_offer["tps"]),
					"the rest's status: until %d at %s" % [ctl.client.rest_until, ctl.client.tps])
			check(ctl.rest_shade() == Game.REST_DIM and ctl.rest_line() == Game.REST_LINE, "the night isn't shown passing")
			ctl.unhandled_input(_key(KEY_SPACE))
			phase = 2
		2:
			if ctl.client.resting:
				return false
			check(_chat_has("You get up.") and ctl.rest_shade() == 0.0 and ctl.rest_line() == "",
					"a key's end: %s, shade %s" % [ctl.chat_lines.slice(-3), ctl.rest_shade()])
			check(ctl.client.tps == 1.0, "the clock kept the night's pace: %s" % ctl.client.tps)
			if tick % 144 >= 36:
				check(false, "dawn came before the second rest could start: tick %d" % tick)
				_finish()
				return true
			if not _click_bed(_bed()):
				check(false, "no bed to click again: %s" % [v.get("things")])
				_finish()
				return true
			phase = 3
		3:  # again, and dawn ends it
			if ctl.client.resting or not _chat_has("You rest until morning."):
				return false
			check(tick % 144 == 36, "dawn's end at tick %d" % tick)
			check(not ctl.chat_lines.any(func(l): return "slept" in str(l)), "the chat says you slept: %s" % [ctl.chat_lines])
			check(Inhabitant.thing_act(v, ctl.client.me, _bed(), ctl.client.rest_offer, ctl.client.ticks_per_day()) != "rest_night",
					"a click on the bed rests by day")
			ctl.client.rest()  # by day the server refuses it: a line, and the connection stays open
			phase = 4
		4:
			if refused.is_empty():
				return false
			check(refused == ["day"] and fails.is_empty() and _chat_has(Game.rest_refusal_line("day")),
					"a refusal by day: %s, failed %s, chat %s" % [refused, fails, ctl.chat_lines.slice(-3)])
			refused_at = tick
			phase = 5
		5:  # and the world goes on, the connection open
			if tick <= refused_at:
				return false
			check(fails.is_empty() and ctl.client.ws.get_ready_state() == WebSocketPeer.STATE_OPEN, "the refusal closed the connection: %s" % [fails])
			_finish()
			return true
	return false
