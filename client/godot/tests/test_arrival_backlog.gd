# Headless, no server (the frames are handed to the real client by hand):
#   godot --headless --path client/godot --script res://tests/test_arrival_backlog.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --brief 1
# The arrival card and the story thread in the real client (main.tscn, ctl_inhabitant.gd, live_client.gd) as the
# welcome's backlog comes in: a paused world sends no tick, so each "events" chunk, however late (past the 1 s
# catch-up timer), feeds what it brings and the card and thread follow it then, open or not. Put away with H, the
# card stays away whatever chunk or catch-up comes after; a second welcome starts it all over. The card's hello,
# the story thread's "Say hello to" and the Enter key name the same villager (ctl_inhabitant.listener). The welcome
# is the engine's own (tests/fixtures/arrival-welcome.json, make_arrival_fixture.py): villager 0 at the plaza with
# 3, 6 and 7 awake, 3 the nearest. Exits 1 on any failure.
extends SceneTree

const FIXTURE := "res://tests/fixtures/arrival-welcome.json"
const LiveClient := preload("res://scripts/live_client.gd")

var main: Node
var ctl
var bad := []
var welcome := {}


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a := OS.get_cmdline_user_args()
	if not ("--inhabit" in a and "--brief" in a):
		printerr("usage: ... --script res://tests/test_arrival_backlog.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --brief 1")
		quit(1)
		return
	welcome = JSON.parse_string(FileAccess.get_file_as_string(FIXTURE))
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


func _warm() -> Array:
	var out := []
	for l in ctl.brief_lines:
		out.append(str(l[0]))
	return out


func _press_h() -> void:
	var ev := InputEventKey.new()
	ev.keycode = KEY_H
	ev.physical_keycode = KEY_H
	ev.pressed = true
	ctl._game_input(ev)


func _run() -> void:
	await process_frame
	await process_frame
	ctl = main.get("ctl")
	if ctl == null or ctl.client == null or not ctl.brief_on:
		printerr("FAIL: no inhabitant controller with the arrival card on")
		quit(1)
		return
	var me := int(welcome["world"]["me"]["id"])
	var tick := int(welcome["view"]["tick"])

	# 1. The welcome alone: the card waits for the backlog.
	_frame(welcome)
	check(not ctl.brief_open and not ctl.brief_shown, "the card opened before any backlog")

	# 2. The first chunk: it catches up and opens the card with what it brought (3 owes you 5 coin by dusk).
	_chunk([{"id": 500, "kind": "contract", "tick": tick - 10, "origin": "rule", "actor": 3, "data": {"parties": [3, me],
		"with": me, "clauses": [{"by": 3, "to": me, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"}]}}])
	check(ctl.brief_open and ctl.brief_shown, "the first chunk didn't open the card")
	check(_warm().has("Roellen Kaorri owes you 5 coin by dusk today."), "the first chunk's promise: " + str(_warm()))
	check(str(ctl.thread_now.get("headline", "")).begins_with("Roellen owes you 5 coin"), "thread: " + str(ctl.thread_now))

	# 3. A chunk well past the catch-up timer, the world still paused (no tick): fed then, the card rebuilt in
	# place, the thread with it. 2 of the 5 coin paid (receipt toward the clause): 3 left.
	await create_timer(1.4).timeout
	var ver: int = ctl.brief_ver
	_chunk([{"id": 501, "kind": "receipt", "tick": tick - 5, "origin": "rule", "actor": 3, "data": {"action": "give_coin",
		"ok": true, "why": "paid", "to": me, "coin": 2, "toward": [500, 0], "pays": 2}}])
	check(ctl.brief_ver > ver and ctl.brief_open, "a late chunk didn't rebuild the open card")
	check(_warm().has("Roellen Kaorri owes you 3 coin by dusk today.") and not _warm().has("Roellen Kaorri owes you 5 coin by dusk today."),
			"a partial payment in a late chunk: " + str(_warm()))
	check(str(ctl.thread_now.get("headline", "")).begins_with("Roellen owes you 3 coin"), "late thread: " + str(ctl.thread_now))
	check(ctl._fed.has(500) and ctl._fed.has(501), "a chunk's events weren't fed")

	# 3b. Replaying receipt 501 never subtracts 2 coin twice across card, thread or promises.
	_chunk([{"id": 501, "kind": "receipt", "tick": tick - 5, "origin": "rule", "actor": 3, "data": {"action": "give_coin",
		"ok": true, "why": "paid", "to": me, "coin": 2, "toward": [500, 0], "pays": 2}}])
	check(_warm().has("Roellen Kaorri owes you 3 coin by dusk today."), "duplicate receipt on card: " + str(_warm()))
	check(str(ctl.thread_now.get("headline", "")).begins_with("Roellen owes you 3 coin"), "duplicate receipt on thread: " + str(ctl.thread_now))
	check(ctl.promises.get(500, [{}])[0].get("what", {}) == {"coin": 3}, "duplicate receipt in promises: " + str(ctl.promises))

	# 4. H puts it away: no later chunk, catch-up or tick opens it again; the lines still follow.
	ctl.brief_toggle()
	check(not ctl.brief_open and ctl.brief_dismissed, "H didn't put the card away")
	await create_timer(1.2).timeout
	_chunk([{"id": 502, "kind": "contract", "tick": tick - 2, "origin": "rule", "actor": me, "data": {"parties": [me, 6],
		"with": 6, "clauses": [{"by": me, "to": 6, "kind": "hand", "what": {"food": 1}, "due": 108, "state": "open"}]}}])
	ctl._catch_up()
	ctl._brief_first()
	check(not ctl.brief_open, "a late chunk reopened a card the player put away")
	check(_warm().has("You owe Saro Talenba 1 food by dusk today."), "the put-away card stopped following: " + str(_warm()))
	ctl.brief_toggle()
	check(ctl.brief_open, "H didn't bring the card back")
	ctl.brief_toggle()

	# 5. A second welcome on this controller starts over: fed anew, the card may open once again.
	_frame(welcome)
	check(not ctl._caught_up and not ctl.brief_shown and not ctl.brief_dismissed and ctl._fed.is_empty(),
			"a second welcome kept the last session's state")
	_chunk([{"id": 600, "kind": "talk", "tick": tick - 30, "origin": "rule", "actor": 6, "data": {"with": 7, "place": "plaza"}}])
	check(ctl.brief_open and ctl._fed.has(600), "the second welcome's backlog didn't open the card")

	# 6. One listener: Enter's (the nearest who can hear: 3), the card's hello and the thread's greeting.
	var who: int = ctl.listener()
	check(who == 3, "the nearest hearer isn't 3: %d" % who)
	ctl._brief_build()
	ctl._update_thread()
	check(_warm().has("Roellen Kaorri is right here. Say hello."), "the card's hello: " + str(_warm()))
	check(int(ctl.thread_now.get("target_id", -1)) == 3 and ctl.thread_now.get("beat_text") == "Say hello to Roellen",
			"the thread's hello: " + str(ctl.thread_now))
	check(ctl.brief_cues.has(["Enter", "talk to Roellen Kaorri"]), "Enter's cue: " + str(ctl.brief_cues))
	# someone who just spoke to you unprompted comes first, on all three at once
	ctl.unprompted_by = 7
	ctl.unprompted_at = Time.get_ticks_msec() / 1000.0
	ctl._brief_build()
	ctl._update_thread()
	check(ctl.listener() == 7, "Enter doesn't go to whoever just spoke to you")
	check(_warm().has("Tariel Talenba is right here. Say hello."), "the card's hello after 7 spoke: " + str(_warm()))
	check(int(ctl.thread_now.get("target_id", -1)) == 7 and ctl.thread_now.get("beat_text") == "Say hello to Tariel",
			"the thread's hello after 7 spoke: " + str(ctl.thread_now))
	check(ctl.brief_cues.has(["Enter", "talk to Tariel Talenba"]), "Enter's cue after 7 spoke: " + str(ctl.brief_cues))
	# a stale aim is never used: near_to set wrong is worked out afresh before the card is built
	ctl.unprompted_by = -1
	ctl.near_to = 6
	ctl._brief_build()
	ctl._update_thread()
	check(_warm().has("Roellen Kaorri is right here. Say hello.") and ctl.near_to == 3, "a stale near_to named: " + str(_warm()))

	# 6b. Live `heard` frame from villager 7 while paused immediately syncs card, cue and thread without manual calls;
	# expiring unprompted_at and calling process() immediately reverts all three back to Roellen (3).
	_frame({"type": "heard", "tick": tick, "lines": [{"who": 7, "name": "Tariel Talenba", "to": me, "text": "Hey there."}]})
	check(ctl.listener() == 7, "heard frame didn't switch Enter to 7")
	check(_warm().has("Tariel Talenba is right here. Say hello."), "heard frame left card stale: " + str(_warm()))
	check(int(ctl.thread_now.get("target_id", -1)) == 7 and ctl.thread_now.get("beat_text") == "Say hello to Tariel",
			"heard frame left thread stale: " + str(ctl.thread_now))
	check(ctl.brief_cues.has(["Enter", "talk to Tariel Talenba"]), "heard frame left Enter cue stale: " + str(ctl.brief_cues))
	ctl.unprompted_at = Time.get_ticks_msec() / 1000.0 - ctl.UNPROMPTED_S - 1.0
	ctl.process(0.016)
	check(ctl.listener() == 3, "expiry didn't revert Enter to 3")
	check(_warm().has("Roellen Kaorri is right here. Say hello."), "expiry left card stale: " + str(_warm()))
	check(int(ctl.thread_now.get("target_id", -1)) == 3 and ctl.thread_now.get("beat_text") == "Say hello to Roellen",
			"expiry left thread stale: " + str(ctl.thread_now))
	check(ctl.brief_cues.has(["Enter", "talk to Roellen Kaorri"]), "expiry left Enter cue stale: " + str(ctl.brief_cues))

	# 6c. Id-less present entry causes zero script errors across view/tick/2 rendered frames + say_once.
	var ghost_view: Dictionary = welcome["view"].duplicate(true)
	ghost_view["tick"] = tick + 1
	ghost_view["present"].insert(0, {"name": "Ghost"})
	ctl.say_once = "Hello."
	_frame({"type": "tick", "tick": tick + 1, "events": [], "view": ghost_view})
	check(ctl.say_once == "", "say_once didn't skip Ghost and pick a valid villager")
	if main.get("map") != null:
		main.map.queue_redraw()
	await process_frame
	await process_frame
	check(ctl.listener() == 3, "id-less present entry changed listener")
	check(not ctl.journal.people.values().any(func(p): return str(p.get("name", "")) == "Ghost"),
			"Ghost entered journal people: " + str(ctl.journal.people))
	check(not _warm().any(func(l): return str(l).contains("Ghost")),
			"Ghost appeared in arrival card: " + str(_warm()))

	# 7. Chunk-boundary invariance, zero false debt reminders & clean second welcome:
	# Repro at tick 60: player-owed 5-coin due 72 + kept at 55 + 9-coin due 108 in 3 chunks vs 1 chunk.
	var t60_welcome: Dictionary = welcome.duplicate(true)
	t60_welcome["view_tick"] = 60
	t60_welcome["view"]["tick"] = 60
	_frame(t60_welcome)
	var c710 := {"id": 710, "kind": "contract", "tick": 50, "origin": "rule", "actor": me, "data": {
		"parties": [me, 3], "with": 3,
		"clauses": [{"by": me, "to": 3, "kind": "hand", "what": {"coin": 5}, "due": 72, "state": "open"}]}}
	var k711 := {"id": 711, "kind": "kept", "tick": 55, "origin": "rule", "actor": me, "data": {
		"contract": 710, "clause": 0, "to": 3, "gives": {"coin": 5}}}
	var c712 := {"id": 712, "kind": "contract", "tick": 56, "origin": "rule", "actor": me, "data": {
		"parties": [me, 3], "with": 3,
		"clauses": [{"by": me, "to": 3, "kind": "hand", "what": {"coin": 9}, "due": 108, "state": "open"}]}}
	_chunk([c710])
	_chunk([k711])
	_chunk([c712])
	_frame({"type": "tick", "tick": 60, "events": [], "view": t60_welcome["view"]})
	var three_chunk_thread: Dictionary = ctl.thread_now.duplicate(true)
	check(str(three_chunk_thread.get("headline", "")).begins_with("You owe Roellen 9 coin")
			and not three_chunk_thread.get("done", false),
			"3-chunk backlog got stuck on settled or wrong debt: " + str(three_chunk_thread))
	check(not ctl.chat_lines.any(func(l): return str(l).contains("Due soon:")),
			"3-chunk backlog emitted false Due soon chat reminder: " + str(ctl.chat_lines))
	check(not ctl.ui["feed"].get_parsed_text().contains("Due soon:"),
			"3-chunk backlog emitted false Due soon feed reminder")

	# Second welcome wipes previous card, promises, feed, and chat clean; 1-chunk matches 3-chunk.
	ctl._chat_add("Due soon: stale test line.")
	ctl._chat_draw()
	check(ctl.brief_open, "card wasn't open before second welcome")
	_frame(t60_welcome)
	check(not ctl.brief_open, "second welcome left previous card open")
	check(ctl.chat_lines.is_empty() and ctl.ui["chat_log"].text == "" and ctl.ui["feed"].get_parsed_text() == "",
			"second welcome kept chat or feed: %s / %s / %s" % [ctl.chat_lines, ctl.ui["chat_log"].text, ctl.ui["feed"].get_parsed_text()])
	check(not ctl.thread_now.get("done", false) and ctl.promises.is_empty(),
			"second welcome kept old thread or promises: %s / %s" % [ctl.thread_now, ctl.promises])
	_chunk([c710, k711, c712])
	_frame({"type": "tick", "tick": 60, "events": [], "view": t60_welcome["view"]})
	check(ctl.thread_now == three_chunk_thread,
			"1-chunk vs 3-chunk mismatch: %s vs %s" % [ctl.thread_now, three_chunk_thread])
	check(not ctl.chat_lines.any(func(l): return str(l).contains("Due soon:")),
			"1-chunk backlog emitted false Due soon chat reminder: " + str(ctl.chat_lines))

	# 8. Home appointment headline preserves place and 10:00 tomorrow (both home_3 and shared home_0 with owner=3).
	for appt in [{"id": 800, "place": "home_3", "extras": {}}, {"id": 801, "place": "home_0", "extras": {"owner": 3}}]:
		_frame(t60_welcome)
		var clause := {"by": 3, "to": me, "kind": "come", "what": {}, "due": 210, "state": "open",
				"at": 204, "tw": "hour", "place": appt["place"]}
		for ek in appt["extras"]:
			clause[ek] = appt["extras"][ek]
		_chunk([{"id": int(appt["id"]), "kind": "contract", "tick": 58, "origin": "rule", "actor": 3,
				"data": {"parties": [3, me], "with": me, "clauses": [clause]}}])
		check(ctl.thread_now.get("headline", "") == "Meet Roellen at Roellen's home at 10:00 tomorrow",
				"home appointment headline (%s): %s" % [appt["place"], str(ctl.thread_now)])

	# 9. Open conversation, HUD ledger_cue, journal_unread and recap reset across a second welcome (Astra tick-59/60 repro).
	var c712_fresh := c712.duplicate(true)
	c712_fresh["tick"] = 59
	_frame(t60_welcome)
	_chunk([c710, k711, c712_fresh])
	ctl.convo.open(3, false)
	_frame({"type": "heard", "tick": 60, "lines": [{"who": 3, "name": "Roellen Kaorri", "to": me, "text": "Previous session only."}]})
	await process_frame
	await process_frame
	check(ctl.convo.visible and ctl.convo._thread.text.contains("Previous session only.")
			and ctl.convo._strip.text.contains("9 coin"),
			"pre-reset convo didn't show prior session or 9 coin: %s / %s" % [ctl.convo._thread.text, ctl.convo._strip.text])
	check(str(ctl.ledger_cue.get("text", "")).contains("9 coin") and ctl.journal_unread,
			"fresh tick-59 contract didn't populate ledger_cue and journal_unread: %s / %s" % [ctl.ledger_cue, ctl.journal_unread])

	var c720 := {"id": 720, "kind": "contract", "tick": 50, "origin": "rule", "actor": me, "data": {
		"parties": [me, 3], "with": 3,
		"clauses": [{"by": me, "to": 3, "kind": "hand", "what": {"coin": 5}, "due": 72, "state": "open"}]}}
	var k721 := {"id": 721, "kind": "kept", "tick": 55, "origin": "rule", "actor": me, "data": {
		"contract": 720, "clause": 0, "to": 3, "gives": {"coin": 5}}}
	var c722 := {"id": 722, "kind": "contract", "tick": 56, "origin": "rule", "actor": me, "data": {
		"parties": [me, 3], "with": 3,
		"clauses": [{"by": me, "to": 3, "kind": "hand", "what": {"coin": 2}, "due": 108, "state": "open"}]}}
	_frame(t60_welcome)
	_chunk([c720, k721, c722])
	await process_frame
	await process_frame
	await create_timer(1.2).timeout
	check(ctl.brief_open, "card wasn't open before H dismiss")
	_press_h()
	check(not ctl.brief_open, "real H press did not dismiss arrival card")
	check(ctl.convo.visible, "open convo closed on second welcome")
	check(ctl.convo._strip.text.contains("2 coin") and not ctl.convo._strip.text.contains("9 coin"),
			"open convo kept stale 9 coin strip: %s" % ctl.convo._strip.text)
	check(not ctl.convo._thread.text.contains("Previous session only."),
			"open convo kept stale dialogue: %s" % ctl.convo._thread.text)
	check(ctl.ledger_cue.is_empty() and not ctl.journal_unread,
			"second welcome leaked ledger_cue or journal_unread: %s / %s" % [ctl.ledger_cue, ctl.journal_unread])

	var c730 := {"id": 730, "kind": "contract", "tick": 60, "origin": "rule", "actor": me, "data": {
		"parties": [me, 3], "with": 3,
		"clauses": [{"by": me, "to": 3, "kind": "hand", "what": {"coin": 4}, "due": 108, "state": "open"}]}}
	_chunk([c730])
	check(int(ctl.arc.stats.get("promises_made", 0)) == 1,
			"tick-60 contract didn't increment promises_made: %s" % ctl.arc.stats)
	ctl.arc.show_recap(false)
	check(ctl.arc._recap.visible and ctl.arc._recap_text.text.contains("Promises made: 1"),
			"recap didn't show Promises made: 1: %s / %s" % [ctl.arc._recap.visible, ctl.arc._recap_text.text])

	_frame(t60_welcome)
	ctl.convo.close()
	ctl.convo.open(3, false)
	await process_frame
	await process_frame
	await create_timer(1.2).timeout
	check(not ctl.arc._recap.visible and not ctl.arc._menu.visible and ctl.arc._recap_text.text == "",
			"empty second welcome left recap or menu visible: %s / %s / %s" % [
				ctl.arc._recap.visible, ctl.arc._menu.visible, ctl.arc._recap_text.text])
	check(ctl.brief_open, "empty second welcome didn't reopen arrival card after 1.2s")
	_press_h()
	check(not ctl.brief_open, "stale modal intercepted H after second welcome")
	check(not ctl.convo._thread.text.contains("Previous session only."),
			"reopened convo after empty welcome kept stale dialogue: %s" % ctl.convo._thread.text)
	check(ctl.convo._strip.text == "", "reopened convo after empty welcome kept strip: %s" % ctl.convo._strip.text)
	check(int(ctl.arc.stats.get("promises_made", -1)) == 0 and ctl.ledger_cue.is_empty()
			and not ctl.journal_unread and ctl.floaters.is_empty(),
			"empty second welcome leaked recap/cue/unread/floaters: %s / %s / %s / %s" % [
				ctl.arc.stats, ctl.ledger_cue, ctl.journal_unread, ctl.floaters])

	if bad.is_empty():
		print("arrival backlog: ok (late chunks feed the card and thread, H keeps it away, a second welcome starts over, one listener)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
