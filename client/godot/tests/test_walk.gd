# Headless, against a running live server started paused, stepped to a waking hour (python -m asiimov.live --paused):
#   godot --headless --path client/godot --script res://tests/test_walk.gd -- ws://127.0.0.1:8765/ AGENT
# walk-1: the keys' arithmetic and the E list (walk_keys.gd), a walked body in the world model, and a live
# walk: an inhabitant sends `walk`, a god client steps the world, and the test checks the engine's `moved`
# answer, the view's tile and place, that a step and an act share a tick with the step first, and that the E
# list holds only what the server offers. Exits 1 on any failure or timeout.
extends SceneTree

const LiveClient := preload("res://scripts/live_client.gd")
const WorldModel := preload("res://scripts/world_model.gd")
const Keys := preload("res://scripts/walk_keys.gd")
const Words := preload("res://scripts/inhabit_ui.gd")

var god := LiveClient.new()
var me := LiveClient.new()
var started := 0
var done := false
var phase := 0
var open_tile := Vector2i(0, 8)   # beside the plaza, in no place's rectangle
var market_tile := Vector2i.ZERO
var rest_id := ""
var walk_id := ""
var ticks := 0


func _init() -> void:
	_start()


func _start() -> void:
	# The keys: a diagonal splits its tiles between x and y, the map's edge stops it, a fast world is capped.
	var b := [-10, -10, 10, 10]
	if Keys.step(Vector2(0, 0), Vector2i(1, 0), 3.0, b) != Vector2(3, 0) \
			or Keys.step(Vector2(0, 0), Vector2i(1, -1), 3.0, b) != Vector2(1.5, -1.5) \
			or Keys.step(Vector2(9, 0), Vector2i(1, 0), 3.0, b) != Vector2(10, 0) \
			or Keys.step(Vector2(2, 2), Vector2i.ZERO, 3.0, b) != Vector2(2, 2) \
			or Keys.tile(Vector2(1.6, -1.4)) != Vector2i(2, -1) \
			or not is_equal_approx(Keys.speed(40, 0.05), 2.0) or Keys.speed(40, 2.0) != Keys.MAX_TILES_S:
		return _fail("the keys' arithmetic is off")
	var drawn := {4: Vector2(100, 100), 7: Vector2(130, 100), 3: Vector2(0, 0)}
	if Keys.nearest(drawn, 3, Vector2(104, 100), 40.0) != 4 or Keys.nearest(drawn, 3, Vector2(126, 100), 40.0) != 7 \
			or Keys.nearest(drawn, 3, Vector2(300, 300), 40.0) != -1 or Keys.nearest({3: Vector2.ZERO}, 3, Vector2.ZERO, 40.0) != -1:
		return _fail("the villager in reach is not the nearest one drawn")
	# The E list: talk first for someone who can hear, then what the server offers naming them (but not going
	# to find them: they're beside you), then the rest.
	var v := {"present": [{"id": 4, "name": "Ari", "kin": false}], "kin": [{"id": 9, "name": "Bel"}],
			"offer": {"work": [], "ask_food": [4, 9], "ask_kin": [9], "give_food": [4, 9], "seek": [4, 9], "rest": []}}
	var labels := []
	for it in Keys.items(v, 4, {4: "Ari"}, true):
		labels.append("%s/%s/%d" % [it["label"], it["action"], it["target"]])
	if labels.size() != 5 or labels[0] != "Talk to Ari/talk/4" or not labels[1].ends_with("/ask_food/4") \
			or not labels[2].ends_with("/give_food/4") or not labels[3].ends_with("/work/-1") or not labels[4].ends_with("/rest/-1"):
		return _fail("the E list for a villager reads %s" % [labels])
	var alone := Keys.items(v, -1, {}, false)
	if alone.size() != 2 or alone[0]["action"] != "work" or alone[1]["action"] != "rest":
		return _fail("the E list with nobody in reach reads %s" % [alone])
	# hold-2: the map is fitted to every tile a body may stand on (the places' box and the open ground around
	# it), so a body on any of them is drawn inside the map's column, zoomed or not. Fitted to the places alone,
	# as before, a body north of the topmost place is above the column's top edge.
	var pl := {"woods": {"rect": [-10, -50, 20, 8]}, "field": {"rect": [-8, 30, 16, 12]}, "plaza": {"rect": [-5, -5, 10, 10]}}
	var walkable := [-14, -54, 13, 45]
	var ext: Array = Keys.span(pl, walkable)
	if ext != [Vector2(-15, -55), Vector2(15, 47)] or Keys.span(pl) != [Vector2(-10, -50), Vector2(10, 42)]:
		return _fail("the map's extent is %s" % [ext])
	var col := Vector2(460, 780)
	for zoom in [1.0, 1.8, 4.0]:
		var k: float = minf((col.x - 40.0) / (ext[1].x - ext[0].x), (col.y - 30.0) / (ext[1].y - ext[0].y)) * zoom
		for at in [Vector2(-14, -54), Vector2(13, -54), Vector2(-14, 45), Vector2(13, 45), Vector2(0, -54), Vector2(0, 0), Vector2(3, -47)]:
			var px: Vector2 = (at + Vector2(0.5, 0.5) - ext[0]) * k + Keys.origin(at, ext[0], ext[1], k, col, zoom)
			if not Rect2(Vector2.ZERO, col).grow(-(k * 0.5 + 8.0)).has_point(px):  # its whole tile, with room to spare
				return _fail("a body on tile %s is drawn at %s, off the map's column, at zoom %.1f" % [at, px, zoom])
	var old: Array = Keys.span(pl)
	var k_old: float = minf((col.x - 40.0) / (old[1].x - old[0].x), (col.y - 30.0) / (old[1].y - old[0].y))
	if ((Vector2(0, -54) + Vector2(0.5, 0.5) - old[0]) * k_old + Keys.origin(Vector2(0, -54), old[0], old[1], k_old, col, 1.0)).y >= 0.0:
		return _fail("not a real check: fitted to the places alone, a body north of the woods would still be on screen")
	# hold-2: rows and lists keep their order as people come and go: who stays keeps their place, who arrives
	# goes to the end, and each person's own buttons stay together in the order the server gave them.
	if Keys.stable([], [7, 3, 9]) != [7, 3, 9] or Keys.stable([7, 3, 9], [2, 3, 9, 7]) != [7, 3, 9, 2] \
			or Keys.stable([7, 3, 9, 2], [9, 2]) != [9, 2] or Keys.stable([9, 2], [2, 3, 9]) != [9, 2, 3]:
		return _fail("a list's order jumps as people come and go")
	# relay playtest (fault A): an action that names nobody keeps its row for good. The engine's list comes first,
	# an action first offered later goes to the end, and one no longer offered keeps its row (it is greyed).
	var known := ["buy_food", "go_market", "work", "home"]
	if Keys.slots([], ["go_market", "work", "wait"], known) != ["buy_food", "go_market", "work", "home", "wait"] \
			or Keys.slots(["buy_food", "go_market", "work", "home", "wait"], ["buy_food", "work"], known) != ["buy_food", "go_market", "work", "home", "wait"] \
			or Keys.slots(["work", "wait"], ["buy_food", "wait", "rest"], known) != ["work", "wait", "buy_food", "rest"] \
			or Keys.slots([], ["work", "wait"]) != ["work", "wait"] or Keys.slots(["work"], []) != ["work"]:
		return _fail("an action's row moves as the offer changes")
	if known != ["buy_food", "go_market", "work", "home"]:
		return _fail("slots changed the list it was given")
	var rows := []
	for it in Keys.by_order([{"action": "work", "target": -1}, {"action": "ask_food", "target": 3}, {"action": "ask_food", "target": 7},
			{"action": "give_food", "target": 3}, {"action": "give_food", "target": 7}], [7, 3]):
		rows.append("%s/%d" % [it["action"], it["target"]])
	if rows != ["work/-1", "ask_food/7", "give_food/7", "ask_food/3", "give_food/3"]:
		return _fail("the menu's rows read %s" % [rows])
	# The world model: a walked body stands on its tile, keeps it while it stays at the place, and loses it
	# when a walk sets out.
	var wm := WorldModel.new()
	wm.load_world({"map": {"walk": 40, "places": {"home_0": {"anchor": [20, 20], "rect": [17, 17, 6, 6]},
			"plaza": {"anchor": [0, 0], "rect": [-5, -5, 10, 10]}}},
			"population": {"families": [{"home": "home_0"}], "agents": [{"id": 0, "family": 0}]}})
	wm.add_event({"tick": 5, "kind": "moved", "actor": 0, "data": {"from": [20, 20], "pos": [3, 4], "place": "plaza"}})
	wm.add_event({"tick": 6, "kind": "activity", "actor": 0, "data": {"activity": "rest", "place": "plaza", "arrive": 6}})
	wm.add_event({"tick": 8, "kind": "moved", "actor": 0, "data": {"from": [3, 4], "pos": [0, 8], "place": null}})
	wm.add_event({"tick": 9, "kind": "activity", "actor": 0, "data": {"activity": "home", "place": "home_0", "arrive": 10, "from": [0, 8]}})
	wm.add_event({"tick": 10, "kind": "arrive", "actor": 0, "data": {"place": "home_0"}})
	var home: Vector2i = wm.slot("home_0", 0)  # space-1: at home it stands on its slot, a tile of the home
	if wm.place_at(home) != "home_0" or wm.position(0, 5) != home or wm.position(0, 6) != Vector2i(3, 4) or wm.position(0, 8) != Vector2i(3, 4) \
			or wm.state_at(0, 7)[1] != "plaza" or wm.position(0, 9) != Vector2i(0, 8) or wm.state_at(0, 9)[1] != null \
			or wm.present("plaza", 9) != [] or wm.state_at(0, 10)[2]["from"] != [0, 8] or wm.position(0, 11) != home:
		return _fail("the world model doesn't place a walked body: %s" % [wm.moves[0]])
	# reach-1: a walker stopped on its way stands on the halt's tile until it leaves, then walks on; a body is
	# drawn one tick behind its route (Sim.pos).
	var hw := WorldModel.new()
	hw.load_world({"map": {"walk": 10, "places": {"home_0": {"anchor": [20, 20], "rect": [17, 17, 6, 6]},
			"plaza": {"anchor": [0, 0], "rect": [-5, -5, 10, 10]}}},
			"population": {"families": [{"home": "home_0"}], "agents": [{"id": 0, "family": 0}]}})
	hw.add_event({"tick": 5, "kind": "activity", "actor": 0, "data": {"activity": "home", "place": "home_0", "arrive": 9, "from": [0, 0]}})
	if hw.position(0, 6) != Vector2i(0, 0) or hw.pos_at(0, 6.5) != Vector2(5, 0):
		return _fail("a walk isn't drawn from its start: %s at 6, %s at 6.5" % [hw.position(0, 6), hw.pos_at(0, 6.5)])
	hw.add_event({"tick": 6, "kind": "halt", "actor": 0, "data": {"pos": [5, 0], "place": "home_0", "depart": 8, "arrive": 12}})
	if hw.position(0, 7) != Vector2i(5, 0) or hw.position(0, 9) != Vector2i(5, 0) or hw.pos_at(0, 9.5) != Vector2(10, 0) \
			or hw.position(0, 13) != Vector2i(20, 20) or hw.state_at(0, 7)[3] != "home":
		return _fail("the world model doesn't stand a stopped walker: %s" % [hw.moves[0]])
	# reach-1, the view: a walker is drawn along the tiles the server lists, only while it is in sight; one in
	# reach is acted on like someone here; one walking by can be called to.
	var by := {"present": [], "kin": [{"id": 6, "name": "Cal"}], "offer": {"ask_food": [6], "ask_kin": [6], "hail": [8], "rest": []},
			"seen": [{"id": 6, "name": "Cal", "reach": true}, {"id": 8, "name": "Dov", "in": [100, 300], "track": [[100, 6, 0], [200, 2, 0], [300, -2, 0]]}]}
	var passer: Dictionary = by["seen"][1]
	if Keys.track_tile(passer, 50.0) != null or Keys.track_tile(passer, 150.0) != Vector2(4, 0) \
			or Keys.track_tile(passer, 300.5) != Vector2(-2, 0) or Keys.track_tile(passer, 302.0) != null:
		return _fail("a passer isn't drawn along its track: %s" % [[Keys.track_tile(passer, 50.0), Keys.track_tile(passer, 150.0), Keys.track_tile(passer, 300.5)]])
	labels = []
	for it in Keys.items(by, 6, {6: "Cal", 8: "Dov"}, true) + Keys.items(by, 8, {6: "Cal", 8: "Dov"}, false):
		labels.append("%s/%s/%d" % [it["label"], it["action"], it["target"]])
	if labels != ["Talk to Cal/talk/6", "Ask Cal for food/ask_food/6", "Ask Cal (family) for food/ask_kin/6", "Rest/rest/-1",
			"Call out to Dov/hail/8", "Rest/rest/-1"] or Words.in_reach(by).size() != 1 or not Words.near(by).get(6, false):
		return _fail("the E list for someone in reach and someone walking by reads %s" % [labels])
	var a := OS.get_cmdline_user_args()
	me.scope = "inhabitant"
	me.agent = int(a[1])
	god.failed.connect(func(r): _fail("god client failed: " + r))
	me.failed.connect(func(r): _fail("inhabitant client failed: " + r))
	me.welcomed.connect(_on_welcome)
	me.ticked.connect(_on_tick)
	started = Time.get_ticks_msec()
	if god.connect_to(a[0]) != OK or me.connect_to(a[0]) != OK:
		_fail("cannot connect to " + a[0])


func _on_welcome(m: Dictionary) -> void:
	var act: Dictionary = m["verbs"]["act"]
	if not act.has("to") or act["to"].size() != 4 or not "walk" in act["action"]:
		return _fail("the welcome doesn't offer walk with its tiles: %s" % [act.keys()])
	var stall = m["world"]["map"]["places"]["market"]["anchor"]
	market_tile = Vector2i(int(stall[0]) + 1, int(stall[1]) + 1)
	god.control("step")


func _moved(id: String) -> Dictionary:
	## The engine's `moved` for a walk intent, by the act event its ack names; {} if there is none.
	var ack: Dictionary = me.acks.get(id, {})
	if ack.get("status") != "applied":
		return {}
	for e in me.seen_events:
		if e["kind"] == "moved" and not e["parents"].is_empty() and int(e["parents"][0]) == int(ack["event"]):
			return e
	return {}


func _tile(p) -> Vector2i:
	return Vector2i(int(p[0]), int(p[1]))


func _on_tick(m: Dictionary) -> void:
	var v: Dictionary = m["view"]
	ticks += 1
	if v["asleep"]:
		return _fail("villager %d is asleep at tick %d: start the test at a waking hour" % [me.agent, int(v["tick"])])
	match phase:
		0:  # out into the open, a tick at a time: the engine walks at most `walk` tiles a tick
			if _tile(v["pos"]) == open_tile:
				if v["place"] != null or v["route"] != null or not v["present"].is_empty():
					return _fail("in the open it should be at no place, with nobody: %s" % [v["place"]])
				var mv := _moved(walk_id)
				if mv.is_empty() or _tile(mv["data"]["pos"]) != open_tile or mv["data"]["place"] != null:
					return _fail("the last walk has no `moved` answer at the tile: %s" % [mv])
				phase = 1
			else:
				walk_id = me.walk(open_tile)
		1:  # a step shown on screen and not yet sent goes out before the act, and both land in one tick
			me.walk_want = market_tile
			rest_id = me.act("rest")
			if me.walk_sent != market_tile or me.walk_want != null or me.walks.size() != 1:
				return _fail("the act didn't send the waiting step first")
			walk_id = me.walks.keys()[0]
			phase = 2
		2:
			var mv := _moved(walk_id)
			var ack: Dictionary = me.acks.get(rest_id, {})
			if mv.is_empty() or ack.get("status") != "applied":
				return _fail("the step and the act weren't both applied: %s, %s" % [mv, ack])
			if int(mv["tick"]) != int(ack["tick"]) or int(mv["parents"][0]) >= int(ack["event"]):
				return _fail("the step should land in the act's tick, before it")
			var receipt := {}
			for e in me.seen_events:
				if e["kind"] == "receipt" and not e["parents"].is_empty() and int(e["parents"][0]) == int(ack["event"]):
					receipt = e
			if receipt.is_empty() or receipt["data"].get("why") == "one act per tick":
				return _fail("a walk must not use up the tick's one act: %s" % [receipt])
			phase = 3
			walk_id = me.walk(market_tile)
		3:  # into the market: the engine says so, and the E list is the server's offer for where it stands
			if _tile(v["pos"]) != market_tile:
				walk_id = me.walk(market_tile)
			elif v["place"] != "market" or not v.has("market_food"):
				return _fail("on a market tile the engine should say it is at the market: %s" % [v["place"]])
			else:
				var offered := 0
				for it in Keys.items(v, -1, {}, false):
					if not v["offer"].has(it["action"]) or it["target"] != -1:
						return _fail("the E list holds %s, which the server didn't offer" % [it])
					offered += 1
				if offered == 0:
					return _fail("the E list is empty at the market")
				for p in v["present"]:
					var list := Keys.items(v, int(p["id"]), {int(p["id"]): p["name"]}, not p.get("asleep", false))
					for it in list:
						if it["action"] != "talk" and not (v["offer"].has(it["action"])):
							return _fail("the E list for %s holds %s, which the server didn't offer" % [p["name"], it])
				print("walk ok: %d ticks, out to %s, in to the market at %s, a step and an act in one tick" % [ticks, open_tile, market_tile])
				done = true
				quit(0)
				return
	if ticks > 40:
		return _fail("still in phase %d after %d ticks" % [phase, ticks])
	god.control("step")


func _process(_delta: float) -> bool:
	if done:
		return true
	god.poll()
	me.poll()
	if Time.get_ticks_msec() - started > 60000:
		_fail("timed out in phase %d after %d ticks" % [phase, ticks])
	return done


func _fail(why: String) -> void:
	if done:
		return
	done = true
	printerr("FAIL: " + why)
	quit(1)
