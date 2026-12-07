# Against a running live server started paused and stepped to a waking hour, in a world that gives on typed words:
#   godot --headless --path client/godot --script res://tests/test_game_live.gd -- --url ws://127.0.0.1:8765/ --inhabit AGENT
#   xvfb-run -a godot --path client/godot --script res://tests/test_game_live.gd -- --url URL --inhabit AGENT --shots DIR
# The clean view in the real client (main.tscn, ctl_inhabitant.gd with game on; joon 2026-12-07), on the server's own
# view. The panels are off the screen. A plain line goes to whoever stands nearest among those who can hear, the
# engine takes it as said to them, and their answer is in the chat and over their head. A line that opens with
# another hearer's name goes to that one. A line to someone out of earshot is not sent and is kept. E lists
# nothing but handing over, things and the two acts with no other way. --shots saves a frame at each step (needs
# a display). Exits 1 on any failure or timeout.
extends SceneTree

const LiveClient := preload("res://scripts/live_client.gd")
const Game := preload("res://scripts/game_rules.gd")

var main: Node
var ctl
var god := LiveClient.new()
var phase := 0
var started := 0
var first := -1
var second := -1
var waited := 0
var last_tick := -1
var shots := ""
var summary := ""


func _init() -> void:
	started = Time.get_ticks_msec()
	var a := OS.get_cmdline_user_args()
	for i in a.size() - 1:
		if a[i] == "--url":
			god.connect_to(a[i + 1])
		elif a[i] == "--shots":
			shots = a[i + 1]
	main = load("res://main.tscn").instantiate()
	root.add_child.call_deferred(main)


func _fail(why: String) -> void:
	printerr("FAIL: ", why)
	quit(1)
	phase = -1


func _shot(name: String) -> void:
	if shots != "":
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png("%s/%s.png" % [shots, name])


func _said_to(t: int) -> bool:
	## The engine's own word that a line of ours was said to `t`.
	for e in ctl.client.seen_events:
		if e["kind"] == "receipt" and int(e["actor"]) == int(ctl.client.me["id"]) and str(e["data"].get("action", "")) == "say" \
				and e["data"].get("ok", false) and int(e["data"].get("to", -1)) == t:
			return true
	return false


func _chat_has(text: String) -> bool:
	return ctl.chat_lines.any(func(l): return text in str(l))


func _step_once() -> bool:
	## One step of the paused world per view tick; true once the view has moved on since the last call.
	var t := int(ctl.client.view["tick"])
	if t == last_tick:
		return false
	last_tick = t
	god.control("step")
	return true


func _process(_delta: float) -> bool:
	if phase < 0:
		return true
	god.poll()
	if Time.get_ticks_msec() - started > 90000:
		_fail("timed out in phase %d (pending %s, chat %s)" % [phase, ctl.pending if ctl != null else null,
				ctl.chat_lines.slice(-4) if ctl != null else null])
		return true
	if ctl == null:
		ctl = main.get("ctl") if main.is_inside_tree() else null
		return false
	var v: Dictionary = ctl.client.view
	if v.is_empty() or v.get("asleep", true) or not ctl.ui.has("chat"):
		return false
	var me_id := int(ctl.client.me["id"])
	match phase:
		0:  # the clean view is what a plain launch shows, and someone stands nearest
			if not ctl.game or ctl.ui["side"].visible or ctl.ui["feed_box"].visible:
				_fail("a plain launch shows the panels: game %s, side %s, feed %s" % [ctl.game, ctl.ui["side"].visible, ctl.ui["feed_box"].visible])
				return true
			if DisplayServer.get_name() != "headless" and ctl.map_w != main.get_viewport_rect().size.x:  # headless lays nothing out
				_fail("the map isn't the whole screen: %s of %s" % [ctl.map_w, main.get_viewport_rect().size.x])
				return true
			var hear: Array = ctl.hearers()
			if hear.size() < 2 or ctl.near_to < 0:
				return false
			# the nearest is the nearest: nobody who can hear stands more than the keep margin nearer
			var spots: Dictionary = ctl._spots(hear)
			var me: Vector2 = ctl.me_tiles()
			for id in spots:
				if me.distance_to(spots[id]) < me.distance_to(spots[ctl.near_to]) - Game.KEEP_TILES:
					_fail("%s stands nearer than the listener %s" % [ctl.names[id], ctl.names[ctl.near_to]])
					return true
			first = ctl.near_to
			_shot("1-clean-view")
			ctl._chat_show()
			ctl.ui["talk_line"].text = "Good morning to you."
			ctl._aim()
			if ctl.ui["chat_to"].text != "" and not ctl.chat_open:
				_fail("Enter didn't open the chat line")
				return true
			_shot("2-typing")
			ctl._say()
			if int(ctl.pending.get("say_to", -1)) != first or str(ctl.ui["talk_line"].text) != "":
				_fail("a plain line didn't go to the nearest, %s: pending %s, line %s" % [ctl.names[first], ctl.pending, ctl.ui["talk_line"].text])
				return true
			phase = 1
		1:  # the engine took it as said to them, and they answer in the chat and over their head
			if _step_once():
				waited += 1
			if waited > 8:
				_fail("no answer from %s in 8 ticks: chat %s" % [ctl.names[first], ctl.chat_lines])
				return true
			if not _said_to(first):
				return false
			var answered: bool = ctl.client.seen_events.any(func(e): return e["kind"] == "reply" and int(e["actor"]) == first \
					and e["data"].get("with") != null and int(e["data"]["with"]) == me_id and str(e["data"].get("says", "")) != "")
			if not answered or not ctl.pending.is_empty():
				return false
			if not _chat_has("You say to %s" % ctl.names[first]) or not _chat_has("%s answers" % ctl.names[first]):
				_fail("the chat doesn't hold the line and its answer: %s" % [ctl.chat_lines])
				return true
			if not ctl.bubbles.any(func(b): return int(b["who"]) == first):
				_fail("no words over %s's head" % ctl.names[first])
				return true
			_shot("3-answered")
			# a line that opens with another hearer's name goes to that one, wherever they stand
			var hear: Array = ctl.hearers()
			var firsts := {}
			for id in ctl.names:
				var own := str(ctl.names[id]).split(" ")[0]
				firsts[own] = int(firsts.get(own, 0)) + 1
			for id in hear:
				if int(id) != ctl.near_to and firsts[str(ctl.names[id]).split(" ")[0]] == 1:
					second = int(id)
					break
			if second < 0:
				_fail("no second hearer with a first name of their own among %s" % [hear])
				return true
			ctl._chat_show()
			ctl.ui["talk_line"].text = "%s, do you have a moment?" % str(ctl.names[second]).split(" ")[0]
			ctl._aim()
			if ctl.ui["chat_to"].text == "":
				ctl._chat_draw()
			if ctl.ui["chat_to"].text != "To %s:" % ctl.names[second]:
				_fail("the chat line doesn't say the line is for %s: %s" % [ctl.names[second], ctl.ui["chat_to"].text])
				return true
			ctl._say()
			if int(ctl.pending.get("say_to", -1)) != second:
				_fail("a line that names %s went elsewhere: pending %s (nearest %s)" % [ctl.names[second], ctl.pending, ctl.names.get(ctl.near_to)])
				return true
			waited = 0
			phase = 2
		2:
			if _step_once():
				waited += 1
			if waited > 8:
				_fail("the engine never said the line reached %s" % ctl.names[second])
				return true
			if not _said_to(second) or not ctl.pending.is_empty():
				return false
			# someone known and out of earshot: the line is kept and nobody else gets it
			var hear: Array = ctl.hearers()
			var near_firsts: Array = (hear + ctl.hailable()).map(func(id): return str(ctl.names[id]).split(" ")[0])
			var far := ""
			for id in ctl.names:
				var own := str(ctl.names[id]).split(" ")[0]
				if int(id) != me_id and not near_firsts.has(own) and own != str(ctl.client.me["name"]).split(" ")[0]:
					far = own
					break
			if far == "":
				_fail("everyone in the village is in earshot")
				return true
			var line := "%s, are you there?" % far
			ctl._chat_show()
			ctl.ui["talk_line"].text = line
			ctl._say()
			if not ctl.pending.is_empty() or str(ctl.ui["talk_line"].text) != line:
				_fail("a line to %s, out of earshot, was sent: pending %s" % [far, ctl.pending])
				return true
			if not _chat_has("isn't close enough to hear you. Your line is kept."):
				_fail("nothing said why the line wasn't said: %s" % [ctl.chat_lines.slice(-2)])
				return true
			ctl.ui["talk_line"].text = ""
			ctl.ui["talk_line"].release_focus()
			# E: handing over, things, and the two acts with no other way
			ctl._e_key()
			var acts: Array = ctl.e_items.map(func(x): return str(x["action"]))
			for act in acts:
				if not (act in Game.E_PERSON or act in Game.E_HERE or act in ["take", "use", "drop", "hand"]):
					_fail("E lists %s" % [acts])
					return true
			_shot("4-e-list")
			summary = "a plain line went to %s, the nearest, who answered in the chat; \"%s, ...\" went to %s; a line to %s, out of earshot, was kept; E lists %s" \
					% [ctl.names[first], str(ctl.names[second]).split(" ")[0], ctl.names[second], far, acts]
			ctl.e_items = []
			# out of the plaza onto open ground, where a body sees SEE tiles and nobody is in earshot
			var r: Array = ctl.client.places[str(v["place"])]["rect"]
			ctl.client.walk(Vector2i(int(r[0]) + int(r[2]) + 2, int(v["pos"][1])))
			phase = 3
			waited = 0
		3:
			if _step_once():
				waited += 1
			if waited > 8:
				_fail("the walk into the open never landed: place %s, pos %s" % [v.get("place"), v.get("pos")])
				return true
			if v.get("place") != null:
				return false
			var lit := Game.clear_tiles(v, ctl.client.places, ctl.me_tiles())
			if not is_equal_approx(lit, Game.SEE + 0.5):
				_fail("in the open the map is lit %s tiles out" % lit)
				return true
			if not ctl.hearers().is_empty():
				return false  # someone walked up: wait for a tick with nobody in earshot
			ctl._chat_show()
			ctl.ui["talk_line"].text = "Is anyone out here?"
			ctl._say()
			var called: bool = str(ctl.aim_now.get("how", "")) == "hail"
			if called != (str(ctl.pending.get("label", "")).begins_with("Call out")) or str(ctl.ui["talk_line"].text) != "Is anyone out here?":
				_fail("with nobody in earshot the line wasn't kept: aim %s, pending %s" % [ctl.aim_now, ctl.pending])
				return true
			if not called and not _chat_has("Nobody is close enough to hear you. Your line is kept."):
				_fail("nothing said that nobody hears: %s" % [ctl.chat_lines.slice(-2)])
				return true
			_shot("5-open-ground")
			print("game live: ok (%s; out in the open the map is lit %d tiles and a line with nobody near is kept)" % [summary, int(Game.SEE)])
			phase = 4
			waited = 0
		4:  # a few frames for the last shot to be written
			waited += 1
			if waited > 10:
				quit(0)
				phase = -1
	return false
