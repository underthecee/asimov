# Headless, no server (the frames are handed to the real client by hand):
#   godot --headless --path client/godot --script res://tests/test_arrival_backlog.gd -- --url ws://127.0.0.1:9/ --inhabit 0
# The welcome's backlog in the real client (main.tscn, ctl_inhabitant.gd, live_client.gd) as it comes in: a paused world
# sends no tick, so each "events" chunk, however late (past the 1 s catch-up timer), feeds what it brings then, and the
# promises follow it (the list the journal and the conversation's strip read), each event taken in once. Nothing pops
# up over the world as it lands: the clean view has no arrival card or story line (2026-12-19), and H is no key. A
# second welcome starts it all over. Enter names one villager (ctl_inhabitant.listener): whoever just spoke to you
# unprompted, else the nearest who can hear you. The welcome is the engine's own (tests/fixtures/arrival-welcome.json,
# make_arrival_fixture.py): villager 0 at the plaza with 3, 6 and 7 awake, 3 the nearest. Exits 1 on any failure.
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
	if not "--inhabit" in a:
		printerr("usage: ... --script res://tests/test_arrival_backlog.gd -- --url ws://127.0.0.1:9/ --inhabit 0")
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


func _said() -> String:
	## The promises as the controller lists them (promise_list.lines, with the place and the hour named).
	return str(ctl.ui["promises"].text)


func _key(code: Key) -> void:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.pressed = true
	ctl._game_input(ev)


func _nothing_up() -> bool:
	## Nothing over the world that the player didn't open: no conversation, page, journal, map, menu or recap.
	return not ctl.convo.visible and not ctl._modal() and not ctl.journal.visible and not ctl.vmap.visible \
			and (ctl.board == null or not ctl.board.is_open()) and (ctl.stall == null or not ctl.stall.is_open())


func _run() -> void:
	await process_frame
	await process_frame
	ctl = main.get("ctl")
	if ctl == null or ctl.client == null or not ctl.game:
		printerr("FAIL: no clean-view inhabitant controller")
		quit(1)
		return
	var me := int(welcome["world"]["me"]["id"])
	var tick := int(welcome["view"]["tick"])

	# 1. The welcome alone: nothing fed yet, nothing over the world, and no card or story line to wait on it.
	_frame(welcome)
	check(not ctl._caught_up and ctl._fed.is_empty(), "the welcome alone fed something")
	for gone in ["brief_on", "brief_open", "brief_lines", "brief_cues", "thread_now", "card", "deck"]:
		check(ctl.get(gone) == null, "the controller still keeps the arrival card's or story's " + gone)
	check(_nothing_up(), "something opened over the world on the welcome")

	# 2. The first chunk: it catches up and feeds what it brought (3 owes you 5 coin by dusk), and nothing pops up.
	_chunk([{"id": 500, "kind": "contract", "tick": tick - 10, "origin": "rule", "actor": 3, "data": {"parties": [3, me],
		"with": me, "clauses": [{"by": 3, "to": me, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"}]}}])
	check(ctl._caught_up and ctl._fed.has(500), "the first chunk wasn't fed")
	check(_said().contains("Roellen Kaorri owes you 5 coin by dusk today."), "the first chunk's promise: " + _said())
	check(_nothing_up(), "the first chunk opened something over the world")

	# 3. A chunk well past the catch-up timer, the world still paused (no tick): fed then, the list with it. 2 of the
	# 5 coin paid (receipt toward the clause): 3 left.
	await create_timer(1.4).timeout
	_chunk([{"id": 501, "kind": "receipt", "tick": tick - 5, "origin": "rule", "actor": 3, "data": {"action": "give_coin",
		"ok": true, "why": "paid", "to": me, "coin": 2, "toward": [500, 0], "pays": 2}}])
	check(ctl._fed.has(500) and ctl._fed.has(501), "a chunk's events weren't fed")
	check(_said().contains("Roellen Kaorri owes you 3 coin by dusk today.") and not _said().contains("owes you 5 coin"),
			"a partial payment in a late chunk: " + _said())

	# 3b. Replaying receipt 501 never subtracts 2 coin twice, in the list or the promises.
	_chunk([{"id": 501, "kind": "receipt", "tick": tick - 5, "origin": "rule", "actor": 3, "data": {"action": "give_coin",
		"ok": true, "why": "paid", "to": me, "coin": 2, "toward": [500, 0], "pays": 2}}])
	check(_said().contains("Roellen Kaorri owes you 3 coin by dusk today."), "duplicate receipt in the list: " + _said())
	check(ctl.promises.get(500, [{}])[0].get("what", {}) == {"coin": 3}, "duplicate receipt in promises: " + str(ctl.promises))

	# 4. H is no key, and a later chunk or catch-up opens nothing: the list still follows.
	_key(KEY_H)
	check(_nothing_up(), "H opened something over the world")
	await create_timer(1.2).timeout
	_chunk([{"id": 502, "kind": "contract", "tick": tick - 2, "origin": "rule", "actor": me, "data": {"parties": [me, 6],
		"with": 6, "clauses": [{"by": me, "to": 6, "kind": "hand", "what": {"food": 1}, "due": 108, "state": "open"}]}}])
	ctl._catch_up()
	check(_nothing_up(), "a late chunk opened something over the world")
	check(_said().contains("You owe Saro Talenba 1 food by dusk today."), "the list stopped following: " + _said())

	# 5. A second welcome on this controller starts over: fed anew, the list empty until its backlog comes.
	_frame(welcome)
	check(not ctl._caught_up and ctl._fed.is_empty() and ctl.promises.is_empty() and _said() == "",
			"a second welcome kept the last session's state")
	_chunk([{"id": 600, "kind": "talk", "tick": tick - 30, "origin": "rule", "actor": 6, "data": {"with": 7, "place": "plaza"}}])
	check(ctl._caught_up and ctl._fed.has(600), "the second welcome's backlog wasn't fed")

	# 6. One listener: Enter opens the conversation on the nearest who can hear you (3), its line ready to type.
	var who: int = ctl.listener()
	check(who == 3, "the nearest hearer isn't 3: %d" % who)
	_key(KEY_ENTER)
	check(ctl.convo.visible and int(ctl.convo.target_id) == 3 and ctl.chat_open, "Enter didn't open the conversation on 3")
	_key(KEY_ESCAPE)
	check(not ctl.convo.visible, "Esc didn't put the conversation away")
	# someone who just spoke to you unprompted comes first
	ctl.unprompted_by = 7
	ctl.unprompted_at = Time.get_ticks_msec() / 1000.0
	check(ctl.listener() == 7, "Enter doesn't go to whoever just spoke to you")
	_key(KEY_ENTER)
	check(ctl.convo.visible and int(ctl.convo.target_id) == 7, "Enter didn't open on 7, who just spoke to you")
	_key(KEY_ESCAPE)
	# a stale aim is never used: near_to set wrong is worked out afresh
	ctl.unprompted_by = -1
	ctl.near_to = 6
	check(ctl.listener() == 3 and ctl.near_to == 3, "a stale near_to named: %d" % ctl.near_to)

	# 6b. A live `heard` frame from villager 7 while paused turns Enter to them at once; once it is old (process()
	# past UNPROMPTED_S), Enter is the nearest's (3) again.
	_frame({"type": "heard", "tick": tick, "lines": [{"who": 7, "name": "Tariel Talenba", "to": me, "text": "Hey there."}]})
	check(ctl.listener() == 7, "heard frame didn't switch Enter to 7")
	ctl.unprompted_at = Time.get_ticks_msec() / 1000.0 - ctl.UNPROMPTED_S - 1.0
	ctl.process(0.016)
	check(ctl.listener() == 3 and ctl.unprompted_by == -1, "expiry didn't revert Enter to 3")
	check(_nothing_up(), "a heard line opened something over the world")

	# 6c. An id-less present entry causes no script error across view, tick, 2 rendered frames and say_once.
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
	check(not _said().contains("Ghost"), "Ghost appeared in the promises: " + _said())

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
	var three_said := _said()
	var three_book: Dictionary = ctl.promises.duplicate(true)
	check(three_said.contains("You owe Roellen Kaorri 9 coin") and not three_said.contains("You owe Roellen Kaorri 5 coin"),
			"3-chunk backlog listed a settled or wrong debt: " + three_said)
	check(not ctl.chat_lines.any(func(l): return str(l).contains("Due soon:")),
			"3-chunk backlog emitted false Due soon chat reminder: " + str(ctl.chat_lines))
	check(not ctl.ui["feed"].get_parsed_text().contains("Due soon:"),
			"3-chunk backlog emitted false Due soon feed reminder")

	# Second welcome wipes previous promises, feed, and chat clean; 1-chunk matches 3-chunk.
	ctl._chat_add("Due soon: stale test line.")
	ctl._chat_draw()
	_frame(t60_welcome)
	check(ctl.chat_lines.is_empty() and ctl.ui["chat_log"].text == "" and ctl.ui["feed"].get_parsed_text() == "",
			"second welcome kept chat or feed: %s / %s / %s" % [ctl.chat_lines, ctl.ui["chat_log"].text, ctl.ui["feed"].get_parsed_text()])
	check(ctl.promises.is_empty() and _said() == "", "second welcome kept old promises: %s / %s" % [ctl.promises, _said()])
	_chunk([c710, k711, c712])
	_frame({"type": "tick", "tick": 60, "events": [], "view": t60_welcome["view"]})
	check(ctl.promises == three_book and _said() == three_said,
			"1-chunk vs 3-chunk mismatch: %s vs %s" % [_said(), three_said])
	check(not ctl.chat_lines.any(func(l): return str(l).contains("Due soon:")),
			"1-chunk backlog emitted false Due soon chat reminder: " + str(ctl.chat_lines))

	# 8. A meeting at a home keeps its place and 10:00 tomorrow (home_3, and the shared home_0 with owner=3), in the
	# list and on the conversation's strip.
	for appt in [{"id": 800, "place": "home_3", "extras": {}}, {"id": 801, "place": "home_0", "extras": {"owner": 3}}]:
		_frame(t60_welcome)
		var clause := {"by": 3, "to": me, "kind": "come", "what": {}, "due": 210, "state": "open",
				"at": 204, "tw": "hour", "place": appt["place"]}
		for ek in appt["extras"]:
			clause[ek] = appt["extras"][ek]
		_chunk([{"id": int(appt["id"]), "kind": "contract", "tick": 58, "origin": "rule", "actor": 3,
				"data": {"parties": [3, me], "with": me, "clauses": [clause]}}])
		check(_said().contains("Roellen Kaorri owes you a visit at Roellen Kaorri's home at 10:00 tomorrow."),
				"home appointment (%s): %s" % [appt["place"], _said()])
		ctl.convo.open(3, false)
		await process_frame
		await process_frame
		check(ctl.convo._strip_box.visible and ctl.convo._strip.text.contains("a visit") and ctl.convo._strip.text.contains("10:00 tomorrow"),
				"home appointment on the strip (%s): %s" % [appt["place"], ctl.convo._strip.text])
		ctl.convo.close()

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
	await process_frame
	await process_frame
	await create_timer(1.2).timeout
	check(not ctl.arc._recap.visible and not ctl.arc._menu.visible and ctl.arc._recap_text.text == "",
			"empty second welcome left recap or menu visible: %s / %s / %s" % [
				ctl.arc._recap.visible, ctl.arc._menu.visible, ctl.arc._recap_text.text])
	_key(KEY_ENTER)  # no stale recap or menu holds the keys: Enter opens on the nearest
	check(ctl.convo.visible and int(ctl.convo.target_id) == 3, "a stale modal held Enter after the second welcome")
	await process_frame
	await process_frame
	check(not ctl.convo._thread.text.contains("Previous session only."),
			"reopened convo after empty welcome kept stale dialogue: %s" % ctl.convo._thread.text)
	check(ctl.convo._strip.text == "" and not ctl.convo._strip_box.visible,
			"reopened convo after empty welcome kept strip: %s" % ctl.convo._strip.text)
	check(int(ctl.arc.stats.get("promises_made", -1)) == 0 and ctl.ledger_cue.is_empty()
			and not ctl.journal_unread and ctl.floaters.is_empty(),
			"empty second welcome leaked recap/cue/unread/floaters: %s / %s / %s / %s" % [
				ctl.arc.stats, ctl.ledger_cue, ctl.journal_unread, ctl.floaters])

	if bad.is_empty():
		print("arrival backlog: ok (late chunks feed the promises with nothing popping up, H is no key, a second welcome starts over, one listener)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
