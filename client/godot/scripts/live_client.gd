# Protocol 3 client (plan/client-protocol.md): hello, then welcome, backlog and ticks.
# God scope rebuilds every villager into a WorldModel. Inhabitant scope (agent >= 0) keeps only what the
# server sends its villager: the latest whitelisted view and the events it witnessed. Its action menu is the
# server's offer, never computed here. Sends intents and controls only; never state.
extends RefCounted

const VerbWords := preload("res://scripts/verb_words.gd")

const PROTOCOL := 3
const GOOD_ACTS := ["buy_at_stall", "sell_at_stall"]  # economy-1 step 3a: these name a good, never a person
# make-work-real: source ids; split goods: {maker_id: [goods]}. Engine 157: whom a field's work may be for (ids, but an
# arg of work_at's, not an act on them), the food you can spare at the market ([N], a count), a gift to the village ([])
const NON_PERSON_OFFER := ["work_at", "buy_goods", "work_for", "sell_food", "give_chest"]
const WorldModel := preload("res://scripts/world_model.gd")

signal welcomed(msg: Dictionary)
signal ticked(msg: Dictionary)
signal early(msg: Dictionary)  # E4: an act's own events, sent as it applies mid-tick; its tick message leaves them out
signal acked(msg: Dictionary)
signal status_changed(msg: Dictionary)
signal failed(reason: String)
signal events_received(evs: Array)  # an "events" frame (the welcome's backlog, in chunks), once its events are in seen_events
signal heard(msg: Dictionary)  # inhabitant: words spoken near it (readable-world E2), after the tick
signal sent(what: String)  # inhabitant: the player's own "act" or "step" (a walk) just went out (the dawn card fades at it)
signal rest_changed(msg: Dictionary)  # P2-A: a status that starts a rest ("rest": {"until"}) or ends it ("rest": null, "why")
signal rest_refused(why: String)  # P2-A: the server's cant_rest and why; a refusal, not a drop (the connection stays open)

var model := WorldModel.new()
var ws := WebSocketPeer.new()
var url := ""
var scope := "god"
var agent := -1         # inhabitant scope: the villager this client is
var token := ""         # the server's --token, when it has one
var me := {}            # inhabitant scope: welcome.world.me
var places := {}        # inhabitant scope: the map's places
var seen_events := []   # inhabitant scope: every event the server sent it, in order
var welcome := {}
var view := {}          # the latest engine view: {tick, agents: [{id, place, activity, asleep, pos, route}]}
var view_tick := 0
var tick_wall := 0.0    # Time.get_ticks_msec() when the latest view arrived, for interpolation only
var tps := 1.0
var paused := false
var acks := {}          # intent id -> ack
var walk_want = null    # inhabitant, walk-1: the tile the player has walked to on screen and not yet sent (Vector2i)
var walk_sent = null    # the last tile sent
var walks := {}         # walk intents sent and not yet acked: id -> tile
var rest_offer := {}    # P2-A: welcome.rest ({from, to, tps}) where the world offers "Rest until morning"; {}: it doesn't
var resting := false    # a rest is under way, as the server's last status said (only it starts or ends one)
var rest_until := -1    # the view tick (06:00) that rest runs to, while resting
var _hello_sent := false
var _closed := false
var _reload := false   # the server refused our since (the world reopened shorter after a crash)
var _seq := 0
var _seen_ids := {}       # inhabitant scope: event ids already appended to seen_events


func connect_to(u: String) -> int:
	url = u
	ws.inbound_buffer_size = 64 << 20  # backlog chunks and the welcome can be several MB
	ws.outbound_buffer_size = 1 << 20
	return ws.connect_to_url(url)


func poll() -> void:
	ws.poll()
	var state := ws.get_ready_state()
	if state == WebSocketPeer.STATE_OPEN and not _hello_sent:
		_hello_sent = true
		var hello := {"type": "hello", "protocol": PROTOCOL, "scope": scope, "since": model.events.size()}
		if token != "":
			hello["token"] = token
		if scope == "inhabitant":
			hello["agent"] = agent
			hello["since"] = 0
		_send(hello)
	while ws.get_available_packet_count() > 0:  # also while closing: an error arrives just before the close
		_handle(ws.get_packet().get_string_from_utf8())
	if state != WebSocketPeer.STATE_CLOSED:
		return
	resting = false  # a rest ends with its connection: a reopened world never resumes one
	if ws.get_close_reason() == "bad_since" and not model.events.is_empty():
		_reload = true  # Godot can drop the error message that came just before the close; the close repeats it
	if _reload:  # start over from event 0, as the protocol asks after bad_since
		_reload = false
		_hello_sent = false
		model.events.clear()
		model.last_tick = -1
		connect_to(url)
	elif not _closed:
		_closed = true
		failed.emit("closed %d %s" % [ws.get_close_code(), ws.get_close_reason()])


func _handle(text: String) -> void:
	var m = JSON.parse_string(text)
	if typeof(m) != TYPE_DICTIONARY:
		failed.emit("not a JSON object")
		return
	if int(m.get("protocol", -1)) != PROTOCOL:
		failed.emit("unknown protocol %s" % m.get("protocol"))
		ws.close()
		return
	match m["type"]:
		"welcome":
			welcome = m
			view_tick = int(m["view_tick"])
			tps = float(m["tps"])
			paused = m["paused"]
			rest_offer = m["rest"] if m.get("rest") is Dictionary else {}
			resting = false
			rest_until = -1
			if scope == "inhabitant":
				me = m["world"]["me"]
				places = m["world"]["map"]["places"]
				seen_events.clear()
				_seen_ids.clear()
				view = m["view"]
			elif model.events.is_empty():
				model.load_world(m["world"])
			welcomed.emit(m)
		"events":
			for e in m["events"]:
				_add(e)
			events_received.emit(m["events"])
		"early":
			for e in m["events"]:
				_add(e)
			if m.has("view") and scope == "inhabitant":
				view = m["view"]  # protocol 3: a walk's answer carries where the body now stands and who is there
			early.emit(m)
		"tick":
			for e in m["events"]:
				_add(e)
			view = m["view"]
			view_tick = int(view["tick"])
			tick_wall = Time.get_ticks_msec()
			ticked.emit(m)
		"ack":
			acks[str(m["id"])] = m
			walks.erase(str(m["id"]))
			acked.emit(m)
		"heard":
			heard.emit(m)
		"status":
			paused = m["paused"]
			tps = float(m["tps"])  # a rest's night pace too: the clock runs at it until the rest's end says otherwise
			if m.has("rest"):
				resting = m["rest"] is Dictionary
				rest_until = int(m["rest"]["until"]) if resting else -1
				rest_changed.emit(m)
			status_changed.emit(m)
		"error":
			if m["reason"] == "bad_since" and not model.events.is_empty():
				_reload = true
				return
			if m["reason"] == "cant_rest":
				rest_refused.emit(str(m.get("why", "")))
				return
			failed.emit(str(m["reason"]))


func _add(e: Dictionary) -> void:
	if scope == "inhabitant":
		var id = e.get("id")
		if id != null:
			if _seen_ids.has(int(id)):
				return
			_seen_ids[int(id)] = true
		seen_events.append(e)
	else:
		model.add_event(e)


func _send(m: Dictionary) -> void:
	ws.send_text(JSON.stringify(m))


func fire(family: int) -> String:
	## Sends the fire intent; the ack arrives once the engine has applied it and the log is on disk.
	_seq += 1
	var id := "g%x%x-%d" % [Time.get_ticks_usec(), randi(), _seq]  # unique per world, as the protocol asks
	_send({"type": "intent", "id": id, "verb": "fire", "args": {"family": family}, "seen_tick": view_tick})
	return id


func act(action: String, target: int = -1, place: String = "", text: String = "", move: String = "",
		price: int = -1, thing: int = -1, give = null, want = null, later = null, good := "", source: int = -1) -> String:
	## economy-1 step 3a: `good` is the good a buy or sale at the goods stall names, and only theirs (no target).
	## things-1: `thing` is the id of the thing a take, drop, use or hand names, and only theirs.
	## deal-1: `give` and `want` are an offer's two sides (offer_box.side), and only an offer's: it carries both.
	## contract-1: `later` is the promise in an offer (promise_list.later), in a world that holds them.
	## Inhabitant scope: the body's act. Its ack names the act event; the receipt follows in a tick's events.
	## `place` is go_to's (engine 24), and only go_to's; `text` is say's (say-1), and only say's. `move` (talk-1) is
	## a say's chip, "asks_food" or "wants_to_buy_food"; a buy carries the `price` shown.
	flush_walk()  # the engine judges an act where the body stands: the step taken on screen goes first
	_seq += 1
	var id := "i%x%x-%d" % [Time.get_ticks_usec(), randi(), _seq]
	var args := {"action": action}
	if target >= 0:
		args["target"] = target
	if place != "":
		args["place"] = place
	if text != "":
		args["text"] = text
	if move != "":
		args["move"] = move
	if price >= 0:
		args["price"] = price
	if thing >= 0:
		args["thing"] = thing
	if give != null or want != null:
		args["give"] = give if give != null else {}
		args["want"] = want if want != null else {}
	if good != "":
		args["good"] = good
	if source >= 0:
		args["source"] = source
	if later != null:
		args["give"] = args.get("give", {})
		args["want"] = args.get("want", {})
		args["later"] = later
	_send({"type": "intent", "id": id, "verb": "act", "args": args, "seen_tick": view_tick})
	sent.emit("act")
	return id


func act_args(action: String, args: Dictionary) -> String:
	## Engine 157 (Wave E C-EI): the body's act with its args as given (`for`, `count`, `what`: the ones act() names no
	## parameter for), along act()'s own path: the step taken on screen first, an id, the intent and `sent`. `action` is
	## set over any in `args`, and the caller's dictionary is left as it was. Send an arg only where supports_act_field
	## says the server takes it: an older server refuses the whole intent (bad_args).
	flush_walk()
	_seq += 1
	var id := "i%x%x-%d" % [Time.get_ticks_usec(), randi(), _seq]
	var a := args.duplicate(true)
	a["action"] = action
	_send({"type": "intent", "id": id, "verb": "act", "args": a, "seen_tick": view_tick})
	sent.emit("act")
	return id


func supports_act_field(field: String) -> bool:
	## Engine 157 (Wave D G12, plan/client-protocol.md): whether the welcome lists `field` among the args an act may carry
	## (welcome.verbs.act: Engine 157 adds `for`, `count` and `what`). Wave E's controls that need one show and send only
	## where it is listed, never by the engine's number. False before a welcome, and against Engine 156.
	var verbs = welcome.get("verbs")
	var a = verbs.get("act") if verbs is Dictionary else null
	return a is Dictionary and (a as Dictionary).has(field)


func walk(tile: Vector2i) -> String:
	## Inhabitant scope, walk-1: step the body toward `tile`. The engine moves it as far as walking speed allows
	## since its last walk (time-1a), the moment the walk arrives, and answers at once with a `moved` event
	## carrying where it stands and which place that is, and with its new view. Not the tick's one act.
	_seq += 1
	var id := "w%x%x-%d" % [Time.get_ticks_usec(), randi(), _seq]
	walk_sent = tile
	walk_want = null
	walks[id] = tile
	_send({"type": "intent", "id": id, "verb": "act", "args": {"action": "walk", "to": [tile.x, tile.y]},
			"seen_tick": view_tick})
	sent.emit("step")
	return id


func flush_walk() -> void:
	if walk_want != null and walk_want != walk_sent:
		walk(walk_want)
	walk_want = null


static func menu(v: Dictionary) -> Array:
	## The buttons for a view: one per offered action, or per action and person it may name. Straight from
	## the server's offer; the client adds nothing and drops nothing.
	var names := {}
	for p in v.get("present", []) + v.get("kin", []) + v.get("seen", []):  # seen: in reach, or walking by (reach-1)
		if p is Dictionary and p.get("id") != null:
			names[int(p["id"])] = str(p.get("name", ""))
	var out := []
	var offer: Dictionary = v.get("offer", {})
	for action in offer:
		if action in VerbWords.THING_ACTS:
			continue  # things-1: these name things, and have their own list (inhabit_ui.thing_items)
		if action in GOOD_ACTS or action in NON_PERSON_OFFER:
			continue  # economy-1 / make-work-real: these name goods, sources, or per-maker metadata, not villagers
		if not (offer[action] is Array):
			continue  # defensive: a non-list offer entry (like split's buy_goods dict) must never abort menu()
		var people: Array = offer[action]
		if people.is_empty():
			out.append({"label": action.replace("_", " "), "action": action, "target": -1})
		for t in people:
			out.append({"label": "%s %s" % [action.replace("_", " "), names.get(int(t), "#%d" % int(t))],
					"action": action, "target": int(t)})
	return out


func control(op: String, rate: float = 0.0) -> void:
	var m := {"type": "control", "op": op}
	if op == "speed":
		m["tps"] = rate
	_send(m)


func rest() -> void:
	## Inhabitant scope, P2-A: ask for the night to pass at welcome.rest.tps while the body stays at home. The answer
	## is a status with "rest" (rest_changed) or cant_rest with why (rest_refused). Pace only: nothing of it is logged,
	## and a server whose welcome has no `rest` is never asked.
	if not rest_offer.is_empty():
		_send({"type": "control", "op": "rest"})


func wake() -> void:
	## P2-A: end the rest now (a key). The server's status says it ended, why "woken".
	if resting:
		_send({"type": "control", "op": "wake"})


func display_tick() -> float:
	## The view tick plus how far into the next tick the wall clock is, for drawing only.
	if paused or view.is_empty():
		return float(view_tick)
	return view_tick + clampf((Time.get_ticks_msec() - tick_wall) / 1000.0 * tps, 0.0, 1.0)


func ticks_per_day() -> int:
	if scope == "inhabitant":
		return int(welcome.get("world", {}).get("ticks_per_day", 144))
	return model.ticks_per_day
