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

	# 6c. Id-less present entry causes zero script errors in listener / card / thread.
	ctl.client.view["present"].append({"name": "Ghost"})
	check(ctl.listener() == 3, "id-less present entry changed listener")
	ctl._brief_build()
	ctl._update_thread()
	ctl.client.view["present"].pop_back()

	# 7. Chunk-boundary invariance & clean second welcome:
	# [contract A, kept A, contract B (9 coin)] split across 3 chunks ends on contract B (never "Settled"),
	# and a second welcome after an open card & settled/active thread starts completely clean.
	if not ctl.brief_open:
		ctl.brief_toggle()
	check(ctl.brief_open, "card wasn't open before second welcome")
	_frame(welcome)
	check(not ctl.brief_open, "second welcome left previous card open")
	check(not ctl.thread_now.get("done", false) and ctl.promises.is_empty(),
			"second welcome kept old thread or promises: %s / %s" % [ctl.thread_now, ctl.promises])
	var c700 := {"id": 700, "kind": "contract", "tick": tick - 10, "origin": "rule", "actor": 3, "data": {
		"parties": [3, me], "with": me,
		"clauses": [{"by": 3, "to": me, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"}]}}
	var k701 := {"id": 701, "kind": "kept", "tick": tick - 5, "origin": "rule", "actor": 3, "data": {
		"contract": 700, "clause": 0, "to": me, "gives": {"coin": 5}}}
	var c702 := {"id": 702, "kind": "contract", "tick": tick - 2, "origin": "rule", "actor": 3, "data": {
		"parties": [3, me], "with": me,
		"clauses": [{"by": 3, "to": me, "kind": "hand", "what": {"coin": 9}, "due": 108, "state": "open"}]}}
	_chunk([c700])
	_chunk([k701])
	_chunk([c702])
	var three_chunk_thread: Dictionary = ctl.thread_now.duplicate(true)
	check(str(three_chunk_thread.get("headline", "")).begins_with("Roellen owes you 9 coin")
			and not three_chunk_thread.get("done", false),
			"3-chunk backlog got stuck on settled or wrong debt: " + str(three_chunk_thread))
	_frame(welcome)
	_chunk([c700, k701, c702])
	check(ctl.thread_now == three_chunk_thread,
			"1-chunk vs 3-chunk mismatch: %s vs %s" % [ctl.thread_now, three_chunk_thread])

	if bad.is_empty():
		print("arrival backlog: ok (late chunks feed the card and thread, H keeps it away, a second welcome starts over, one listener)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
