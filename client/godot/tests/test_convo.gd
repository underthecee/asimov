# Headless, no server:  godot --headless --path client/godot --script res://tests/test_convo.gd
# The conversation stage (convo_stage.gd; Lane 4 slice C): the promises between you and them, the thread of what
# passed between you, the face's expression; and the stage itself on a stand-in controller: it opens and closes with
# its console lines, moves the chat line into its foot and back, gives the line the keys as a click or Enter opens it,
# and holds no button at all. Talk is typed (2026-12-19): no chips, no starters, no deal's picks, no say-back's chips or
# question over them, with everything offered and an ask standing; an ask shows in the thread, in the feed's words,
# and a line typed answers it; the thread and the line take the dock's whole width beside the face, and the dock stays
# on the screen at 1024x640, 800x600 and 640x480. The way out always shows: while the line has the keys its end says
# "Enter to send · Esc to close" (Esc's alone on a narrow dock), the line stopping short of it, and with the keys given
# back HINT says "Enter to talk · Esc to close" in its place. Lane 9 slice C: whom Enter opens on after someone spoke to you
# first. Wave E C-E1 (_c_e1): the tag on a line of yours that held nothing (every reason, your own unheld, G2's marked
# reply, one a turn, never on any other line), picked up by the stage as its events come. C-E1b (_c_e1b): unheld turns
# take none of the thread's THREAD_MAX rows, a new welcome's reset starts the thread over, and the reasons are the feed's.
extends SceneTree

const ConvoStage := preload("res://scripts/convo_stage.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Look := preload("res://scripts/game_look.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")

const FONT_HAS := "·…—–“”−’›×•"  # tests/test_client_glyphs.py: what the fallback font draws beyond ASCII
# sim_twoway.UNHELD_SAY's keys (sim_twoway.py:200-219), and "released" (TW_WHY's, logged and never said)
const UNHELD_KEYS := ["", "unsure", "terms", "shape", "mixed", "request", "busy", "duplicate", "repayment", "goods", "place",
		"day", "past", "late", "asleep", "away", "count", "bring", "released"]

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


class FakeClient:
	extends RefCounted
	var view := {}
	var me := {"id": 1, "name": "Mimi Sasa", "home": "home_1"}
	var seen_events := []
	var places := {"plaza": {"anchor": [20, 20], "rect": [15, 15, 10, 10]}, "market": {"anchor": [40, 20], "rect": [36, 16, 8, 8]},
			"woods": {"anchor": [5, 40], "rect": [0, 35, 10, 10]}}
	func ticks_per_day() -> int:
		return 144


class FakeCtl:
	## What the stage reads of ctl_inhabitant.gd.
	extends Node
	var client := FakeClient.new()
	var ui := {}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}
	var roles := {4: "farmer", 5: "trader"}
	var doing := {4: "came to work"}
	var promises := {}
	var promises_at := 0
	var pending := {}
	var offer_out := {}
	var kinds := {}
	var chat_open := false
	var focused := 0
	var unprompted_by := -1
	func hearers() -> Array:
		return [4, 5]
	func me_tiles() -> Vector2:
		return Vector2(38, 21)
	func _chat_focus() -> void:
		## As ctl_inhabitant's: the chat line opens and takes the keys.
		focused += 1
		chat_open = true
		if ui["talk_line"].is_inside_tree():
			ui["talk_line"].grab_focus()


func _init() -> void:
	# the promises between the two of you, and nobody else's
	var book := {10: [{"by": 1, "to": 4, "what": {"coin": 3}, "due": 108, "state": "open", "kind": "hand"}],
			11: [{"by": 5, "to": 1, "what": {"food": 1}, "due": 108, "state": "open", "kind": "hand"}],
			12: [{"by": 1, "to": 4, "state": "broken", "kind": "come", "due": 140, "broke": 140, "what": {}},
				{"by": 4, "to": 1, "state": "open", "kind": "a_kind_from_tomorrow", "due": null}]}
	var sub := ConvoStage.sub_book(book, 4)
	check(sub.keys() == [10, 12], "sub_book for Ari: %s" % [sub.keys()])
	check(ConvoStage.sub_book(book, 9).is_empty(), "a stranger has promises with you")
	check(ConvoStage.sub_book({}, 4).is_empty(), "an empty book has promises")
	# the strip: at most three lines, then a pointer to the journal; a quiet line for none
	var none := ConvoStage.strip_lines([])
	check(none.size() == 1 and "No open promises between you." in none[0], "no promises: %s" % [none])
	var five := ConvoStage.strip_lines(["a", "b", "c", "d", "e"])
	check(five.size() == 4 and five[0] == "a" and "+2 more in Journal (J)" in five[3], "five promises: %s" % [five])
	check(ConvoStage.strip_lines(["[color=#80d080]kept[/color]"])[0] == "[color=#%s]kept[/color]" % Look.PARCHMENT_GOOD.to_html(false),
			"a kept line keeps its pale green on paper")

	# the thread: what passed between you and them, of what your body witnessed
	var evs := [
		{"id": 1, "tick": 50, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Good morning, Ari."}},
		{"id": 2, "tick": 51, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Morning to you."}},
		{"id": 3, "tick": 51, "kind": "said", "actor": 1, "data": {"with": 5, "text": "Hello Bo."}},
		{"id": 4, "tick": 52, "kind": "talk", "actor": 4, "data": {"with": 1}},
		{"id": 5, "tick": 53, "kind": "contract", "actor": 4, "data": {"with": 1, "parties": [4, 1], "clauses": []}},
		{"id": 6, "tick": 54, "kind": "kept", "actor": 4, "data": {"contract": 5, "clause": 0, "to": 1}},
		{"id": 7, "tick": 55, "kind": "reply", "actor": 5, "data": {"with": 4, "says": "Not you."}},
	]
	var mine := ConvoStage.filter_events(evs, 1, 4)
	check(mine.map(func(e): return int(e["id"])) == [1, 2, 5, 6], "the thread with Ari: %s" % [mine.map(func(e): return e["id"])])
	var me := {"id": 1, "name": "Mimi Sasa"}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}
	var l0 := ConvoStage.thread_line(evs[0], me, names)
	var l1 := ConvoStage.thread_line(evs[1], me, names)
	check("[b]You[/b]" in l0 and "Good morning, Ari." in l0, "your line in the thread: %s" % l0)
	check("[b]Ari Kaor[/b]" in l1 and "Morning to you." in l1, "their answer in the thread: %s" % l1)
	var hack := ConvoStage.thread_line({"tick": 1, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "[color=red]x[/color]"}}, me, names)
	check("[lb]color=red]" in hack, "a villager's words became markup: %s" % hack)

	# thinking while a line or an offer waits on them; their face follows what stands between you
	check(ConvoStage.thinking({"say_to": 4}, {}, 4) and ConvoStage.thinking({}, {4: true}, 4), "nothing waits on them")
	check(not ConvoStage.thinking({"say_to": 5}, {}, 4) and not ConvoStage.thinking({}, {}, 4), "thinking with nothing waiting")
	# Lane 10A: a line they haven't answered yet keeps them thinking after its tick has passed (pending gone)
	check(ConvoStage.thinking({}, {}, 4, {4: 10.0}), "a line awaiting their answer wasn't thinking")
	check(not ConvoStage.thinking({}, {}, 4, {5: 10.0}) and not ConvoStage.thinking({}, {}, 4, {}), "thinking on someone else's wait")
	check(ConvoStage.thinking({"say_to": 4}, {}, 4, {}) and ConvoStage.thinking({}, {4: true}, 4, {5: 1.0}), "the fourth argument hid a wait")
	var spoke := [{"id": 1, "kind": "said", "actor": 3, "tick": 5, "data": {"with": 4, "text": "Hi"}},
			{"id": 2, "kind": "reply", "actor": 4, "tick": 6, "data": {"with": 3, "says": "Hello"}},
			{"id": 3, "kind": "said", "actor": 4, "tick": 7, "data": {"with": 9, "text": "Not to you"}}]
	var heard_l := [[6, 4, 3, "Hello"], [8, 4, 3, "And you?"], [8, 4, 9, "Aside"], [8, 9, 3, "Someone else"]]
	check(ConvoStage.words_to(spoke, heard_l, 4, 3) == 2, "their words to you: the reply, and one heard line no event carries")
	check(ConvoStage.words_to(spoke, [], 9, 3) == 0, "words counted from someone who never spoke to you")
	check(ConvoStage.expr_for(true, {}, [], [], 4, 1, 60) == "thinking", "waiting isn't thinking")
	check(ConvoStage.expr_for(false, {}, [], evs, 4, 1, 60) == "happy", "a word kept just now isn't happy")
	check(ConvoStage.expr_for(false, {}, [], evs, 4, 1, 200) == "neutral", "a word kept long ago is still happy")
	check(ConvoStage.expr_for(false, sub, [], [], 4, 1, 200) == "worried", "a broken word between you isn't worried")
	check(ConvoStage.expr_for(false, {}, [{"from": 4}], [], 4, 1, 200) == "worried", "an ask from them isn't worried")
	check(ConvoStage.expr_for(false, {}, [{"from": 5}], [], 4, 1, 200) == "neutral", "someone else's ask worried them")

	# what the server offers with them, what you carry and their ask: the stage has no button for any of it (talk is
	# typed, 2026-12-19), and none of the chips', starters' or say-back question's makers
	var carried := [{"id": 30, "kind": "flower"}, {"id": 31, "kind": "flower"}, {"id": 32, "kind": "berries"}]
	var all_offer := {"hand": [4], "give_food": [4, 5], "give_coin": [4], "settle": [4], "offer": [4, 5], "agree": [4], "decline": [4],
			"buy_good": [4]}
	for gone in ["chips_for", "buy_label_for", "suggest_line", "default_starters", "starter_chip", "asked_line", "asked_question",
			"verbs_width", "wrap_rows"]:
		check(not _has_fn(ConvoStage, gone), "the stage still has %s()" % gone)
	check(_has_fn(ConvoStage, "row_stamp") and _has_fn(ConvoStage, "thread_line"), "_has_fn finds nothing")
	# its width: 46% of the screen, 420 to 620; and its bottom dock keeps generous margins at every viewport
	check(ConvoStage.width_for(1000.0) == 460.0 and ConvoStage.width_for(2000.0) == 620.0 and ConvoStage.width_for(800.0) == 420.0,
			"the stage's width: %s %s %s" % [ConvoStage.width_for(1000.0), ConvoStage.width_for(2000.0), ConvoStage.width_for(800.0)])
	for vp in [Vector2(1280, 800), Vector2(1024, 640), Vector2(640, 480)]:
		var dr := ConvoStage.dock_rect(vp)
		check(dr.position.x >= 8.0 and dr.end.x <= vp.x - 8.0 and dr.end.y <= vp.y - 20.0 and dr.position.y >= 80.0,
				"the bottom dock at %s: %s" % [vp, dr])

	# the stage on a stand-in controller
	var ctl := FakeCtl.new()
	root.add_child(ctl)
	var layer := CanvasLayer.new()
	root.add_child(layer)
	var chat := VBoxContainer.new()
	chat.set_anchors_and_offsets_preset(Control.PRESET_LEFT_WIDE)
	chat.offset_left = 12
	chat.offset_right = 520
	chat.offset_top = 120
	chat.offset_bottom = -50
	var back := PanelContainer.new()
	chat.add_child(back)
	var line := LineEdit.new()
	chat.add_child(line)
	layer.add_child(chat)
	ctl.ui = {"chat": chat, "chat_back": back, "talk_line": line}
	ctl.client.view = {"tick": 60, "asleep": false, "offer": all_offer, "carried": carried, "asks": [{"from": 4}], "present": []}
	ctl.client.seen_events = evs
	ctl.promises = book
	var stage = ConvoStage.new()
	stage.ctl = ctl
	stage.build()
	layer.add_child(stage)
	layer.move_child(stage, 0)
	stage.open(4, false)
	check(stage.visible and stage.target_id == 4 and ctl.focused == 0 and not ctl.chat_open, "an open that leaves the keys where they are took them, or didn't open")
	check(not back.visible, "the chat's log still shows under the stage")
	check(stage._name.text == "Ari Kaor" and stage._role.text == "farmer" and stage._doing.text == "Came to work", "the header: %s / %s / %s"
			% [stage._name.text, stage._role.text, stage._doing.text])
	# playtest P2-4: their last talk with someone else ("talking with Bo Lumi", ctl_inhabitant's ctl.doing) isn't what
	# they do while you talk with them in earshot: "Here with you"; their talk with you, or anything else, as it was
	for d in [["talking with Bo Lumi", "Here with you"], ["talking with you", "Talking with you"], ["eating", "Eating"],
			["", "Here with you"], ["came to work", "Came to work"]]:
		ctl.doing[4] = d[0]
		stage._refresh()
		check(stage._doing.text == d[1], "the header while '%s' with them in earshot: %s" % [d[0], stage._doing.text])
	check(ConvoStage.doing_line("talking with Bo Lumi", false) == "Talking with Bo Lumi" and ConvoStage.doing_line("Talking with Bo Lumi", true) == "Here with you"
			and ConvoStage.doing_line("talking with you", false) == "Talking with you" and ConvoStage.doing_line("", false) == "Out of earshot"
			and ConvoStage.doing_line("asleep", true) == "Asleep", "doing_line: %s / %s" % [ConvoStage.doing_line("talking with Bo Lumi", false),
			ConvoStage.doing_line("Talking with Bo Lumi", true)])
	check("Good morning, Ari." in stage._thread.text and "Morning to you." in stage._thread.text and not "Not you." in stage._thread.text,
			"the thread: %s" % stage._thread.text)
	# no button on it: everything offered, things in hand and an ask from them, and still nothing to press (no chip, no
	# starter, no deal's picks, and none of their nodes); the hint says the two keys
	check(_buttons(stage).is_empty(), "buttons on the stage: %s" % [_buttons(stage).map(func(b): return str(b.name))])
	for gone in ["_chips", "_right", "_starter_row", "_deal_head", "_deal_scroll", "_deal_chips", "starters", "starter_provider", "_asked_wide"]:
		check(stage.get(gone) == null, "the stage still has %s" % gone)
	check(stage.get("_thread") != null, "stage.get finds nothing")
	check(stage._hint.text == "Enter to talk  \u00b7  Esc to close" and stage._hint.text == ConvoStage.HINT, "the hint: %s" % stage._hint.text)
	check(stage._hint.visible and not stage._typing_hint.visible, "the line without the keys: hint %s, typing hint %s"
			% [stage._hint.visible, stage._typing_hint.visible])
	# the promises strip: read only, while there are promises between you, and gone with none
	check(stage._strip_box.visible and stage._strip.text != "" and _buttons(stage._strip_box).is_empty(), "the promises strip with Ari: %s" % stage._strip.text)
	ctl.promises = {}
	ctl.promises_at += 1
	stage._refresh()
	check(not stage._strip_box.visible, "a promises strip with no promises between you")
	ctl.promises = book
	ctl.promises_at += 1
	stage._refresh()
	# a click on them, or Enter, opens it with the line taking the keys at once (on a screen that runs: below)
	stage.open(4, true)
	check(ctl.focused == 1 and ctl.chat_open, "the open didn't give the line the keys: %d, chat %s" % [ctl.focused, ctl.chat_open])
	# while the line has the keys the way out still shows, at its end (no button): Enter sends, Esc closes
	check(stage._typing_hint.visible and not stage._hint.visible and stage._typing_hint.text == ConvoStage.TYPING_HINT
			and ConvoStage.TYPING_HINT == "Enter to send  ·  Esc to close" and ConvoStage.TYPING_HINT_SHORT == "Esc to close"
			and _buttons(stage).is_empty(), "no exit hint while typing: typing hint %s '%s', hint %s"
			% [stage._typing_hint.visible, stage._typing_hint.text, stage._hint.visible])
	ctl.chat_open = false  # the line gives the keys back (a line sent): its place says HINT again
	stage._sync_hints()
	check(stage._hint.visible and not stage._typing_hint.visible, "the keys back: hint %s, typing hint %s"
			% [stage._hint.visible, stage._typing_hint.visible])
	# a dock too narrow for both keys says Esc's alone, and the line always keeps LINE_MIN beside the whole hint
	var wide := ConvoStage.LINE_MIN + ConvoStage.HINT_GAP + Look.width(ConvoStage.TYPING_HINT, Look.FS_SMALL) + 0.5
	check(ConvoStage.typing_hint_for(wide) == ConvoStage.TYPING_HINT and ConvoStage.typing_hint_for(wide - 1.5) == ConvoStage.TYPING_HINT_SHORT
			and absf(ConvoStage.line_room(wide) - ConvoStage.LINE_MIN - 0.5) < 0.01 and ConvoStage.line_room(0.0) == 0.0
			and absf(ConvoStage.line_room(300.0) - (300.0 - ConvoStage.HINT_GAP - Look.width(ConvoStage.TYPING_HINT_SHORT, Look.FS_SMALL))) < 0.01,
			"the typing hint's room: %s at %s, %s at 300" % [ConvoStage.typing_hint_for(wide), wide, ConvoStage.line_room(300.0)])
	stage.close()
	check(not stage.visible and stage.target_id == -1 and back.visible, "close left the stage up")
	check(chat.anchor_left == 0.0 and chat.anchor_bottom == 1.0 and chat.offset_left == 12 and chat.offset_right == 520
			and chat.offset_top == 120 and chat.offset_bottom == -50, "the chat didn't go back where it was")
	stage.close()  # twice is nothing
	# Pass 2 (Lane 6): your line shows on the stage the moment it is sent, and once, when its said event comes
	stage.open(4, false)
	ctl.pending = {"id": "i9", "say_to": 4}
	stage.note_sent(4, "Fine weather today.", 60)
	check(stage._thread.text.count("Fine weather today.") == 1 and stage._thinking.visible, "your line isn't on the stage at once: %s" % stage._thread.text)
	stage.note_sent(5, "Not for Ari.", 60)
	check(not "Not for Ari." in stage._thread.text, "a line to someone else showed on Ari's stage")
	ctl.client.seen_events = evs + [{"id": 9, "tick": 61, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Fine weather today."}}]
	ctl.client.view["tick"] = 61
	ctl.pending = {}
	stage._refresh()
	check(stage._thread.text.count("Fine weather today.") == 1 and not stage._thinking.visible, "the said line shows twice, or not: %s" % stage._thread.text)
	check(ConvoStage.echoes(stage.sent, ctl.client.seen_events, [], 1, 4, 61).is_empty(), "a line that was said is still an echo")
	check(ConvoStage.echoes([[60, 4, "Lost words"]], [], [], 1, 4, 61).size() == 1
			and ConvoStage.echoes([[60, 4, "Lost words"]], [], [], 1, 4, 60 + ConvoStage.ECHO_TICKS + 1).is_empty(), "an echo doesn't wait, or never goes")
	stage.note_sent(4, "Did you hear me?", 61)
	stage.drop_sent(4)
	check(not "Did you hear me?" in stage._thread.text, "a line not said stayed on the stage")
	# a frame where nothing changed rebuilds nothing; a new event does
	stage._sig = stage._signature()
	stage._sig_view = ctl.client.view
	stage._sig_at = Time.get_ticks_msec() / 1000.0
	stage._thread.text = "untouched"
	stage._thread_key = ""  # so a _refresh would write the thread anew
	stage._process(0.016)
	check(stage._thread.text == "untouched", "an idle frame rebuilt the thread")
	ctl.client.seen_events = ctl.client.seen_events + [{"id": 10, "tick": 61, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "It is!"}}]
	stage._process(0.016)
	check("It is!" in stage._thread.text, "a new event didn't reach the thread: %s" % stage._thread.text)
	stage.close()

	# opening on whoever spoke to you first: Enter is theirs no longer
	ctl.unprompted_by = 5
	stage.open(5, false)
	check(ctl.unprompted_by == -1 and stage.target_id == 5, "opening on who spoke first left them first")
	ctl.unprompted_by = 4
	stage.open(5, false)
	check(ctl.unprompted_by == 4, "opening on someone else forgot who spoke first")

	# whom Enter opens on: who spoke to you first, for twelve seconds, while they can hear you; else the nearest
	check(Inhabitant.enter_target(4, 5, 3.0, [4, 5]) == 5, "Enter didn't turn to who spoke first")
	check(Inhabitant.enter_target(4, 5, 12.5, [4, 5]) == 4 and Inhabitant.enter_target(4, 5, 12.0, [4, 5]) == 4, "who spoke first kept Enter past twelve seconds")
	check(Inhabitant.enter_target(4, 9, 1.0, [4, 5]) == 4, "Enter turned to someone out of earshot")
	check(Inhabitant.enter_target(7, -1, 0.0, [4, 5]) == -1 and Inhabitant.enter_target(7, 9, 0.0, [4, 5]) == -1, "Enter opened on nobody's stage")
	check(Inhabitant.enter_target(4, -1, 0.0, [4]) == 4, "Enter's nearest")
	# a line to you: an answer when you spoke to them or the stage is on them; else they spoke first
	var ci = Inhabitant.new()
	ci._spoken_to(5)
	check(ci.unprompted_by == 5 and ci.unprompted_at > -99.0, "a stranger's first word: %s" % ci.unprompted_by)
	ci.pending = {"id": "i1", "say_to": 6}
	ci._spoken_to(6)
	check(ci.unprompted_by == 5, "an answer to your line was taken as them speaking first")
	ci.pending = {}
	ci.convo = stage
	ci.ui = {"talk_line": line}
	stage.open(4, false)
	ci.unprompted_by = -1
	ci._spoken_to(4)
	check(ci.unprompted_by == -1, "a word on the stage's own person was taken as them speaking first")
	ci._spoken_to(5)
	check(ci.unprompted_by == 5, "someone else speaking first while the stage is open")
	# the chat line's keys while focused: digits type into it and say nothing of their own (no canned line is a key); an
	# arrow while it is empty lets you walk
	line.text = ""
	for code in [KEY_1, KEY_2, KEY_3]:
		ci._talk_line_key(_key(code))
	check(ci.pending.is_empty() and ctl.pending.is_empty() and stage.is_open(), "a digit in the chat line said something or closed the stage")
	line.text = "w"
	ci._talk_line_key(_key(KEY_UP))
	check(stage.is_open(), "a key in a line being typed was taken")
	line.text = ""
	ci._talk_line_key(_key(KEY_W))
	check(stage.is_open(), "a letter in the empty chat line closed the stage")
	ci._talk_line_key(_key(KEY_UP))
	check(not stage.is_open(), "an arrow in the empty chat line didn't let you walk")
	ci.convo = null
	ci.free()

	# Lane 10A: a line's wait on its answer, across ticks: pruned once they can't hear you or it is old, kept otherwise
	var aw := {4: 100.0, 5: 90.0, 6: 110.0}
	var kept := Inhabitant.prune_awaiting(aw, 112.0, [4, 5, 6])
	check(kept == aw and kept.size() == 3, "a fresh wait was pruned: %s" % [kept])
	kept = Inhabitant.prune_awaiting(aw, 115.0, [4, 5, 6])
	check(kept.has(4) and not kept.has(5) and kept.has(6), "a wait of 25 s wasn't let go: %s" % [kept])
	check(Inhabitant.prune_awaiting(aw, 124.9, [4, 6]).keys() == [4, 6] and Inhabitant.prune_awaiting(aw, 125.0, [4, 6]).keys() == [6],
			"the wait's edge: %s" % [Inhabitant.prune_awaiting(aw, 125.0, [4, 6])])
	kept = Inhabitant.prune_awaiting(aw, 101.0, [4])
	check(kept.keys() == [4], "someone out of earshot still awaited: %s" % [kept])
	check(Inhabitant.prune_awaiting(aw, 101.0, []).is_empty() and Inhabitant.prune_awaiting({}, 101.0, [4]).is_empty(), "nobody to hear you")
	check(Inhabitant.prune_awaiting(aw, 200.0, [4, 5, 6], 200.0).size() == 3, "max_s ignored")
	check(aw.size() == 3, "prune_awaiting changed what it was handed")
	var cw = Inhabitant.new()
	cw.client = Inhabitant.LiveClient.new()
	cw.client.scope = "inhabitant"
	cw.client.me = {"id": 1, "name": "Mimi Sasa"}
	cw.awaiting_reply = {4: 1.0, 5: 1.0, 6: 1.0}
	cw._spoken_to(4)  # their answer, heard
	check(not cw.awaiting_reply.has(4) and cw.unprompted_by == -1,
			"an answer to a line still awaited: %s, unprompted %d" % [cw.awaiting_reply, cw.unprompted_by])
	cw._answers([{"id": 30, "tick": 70, "kind": "reply", "actor": 5, "data": {"with": 9, "says": "Not you."}},
			{"id": 31, "tick": 70, "kind": "said", "actor": 6, "data": {"with": 1, "text": "Hm."}}])
	check(cw.awaiting_reply.has(5) and cw.awaiting_reply.has(6), "a reply to someone else, or a said, ended your wait: %s" % [cw.awaiting_reply])
	cw._answers([{"id": 32, "tick": 71, "kind": "reply", "actor": 5, "data": {"with": 1, "says": "Yes!"}}])
	check(not cw.awaiting_reply.has(5) and cw.awaiting_reply.has(6), "a reply event didn't end the wait: %s" % [cw.awaiting_reply])
	cw._return_line(6)  # the line was lost: no answer is coming
	check(cw.awaiting_reply.is_empty(), "a lost line still awaited: %s" % [cw.awaiting_reply])
	# the bottom dock on a real screen: with everything offered, things in hand and an ask standing, it stays inside the
	# viewport at 1024x640, 800x600 and 640x480 (its chat line's slot too), holds no button, and the thread and the line
	# take all the width beside the face (no column of buttons stands to their right)
	var sv := SubViewport.new()
	sv.size = Vector2i(1024, 640)
	root.add_child(sv)
	var sv_layer := CanvasLayer.new()
	sv.add_child(sv_layer)
	var sv_chat := VBoxContainer.new()
	var sv_back := PanelContainer.new()
	sv_chat.add_child(sv_back)
	var sv_line := LineEdit.new()
	sv_chat.add_child(sv_line)
	sv_layer.add_child(sv_chat)
	var sv_ctl := FakeCtl.new()
	sv_ctl.ui = {"chat": sv_chat, "chat_back": sv_back, "talk_line": sv_line}
	sv_ctl.client.view = ctl.client.view
	sv_ctl.client.seen_events = evs
	sv_ctl.promises = book
	sv.add_child(sv_ctl)
	var sv_stage = ConvoStage.new()
	sv_stage.ctl = sv_ctl
	sv_stage.build()
	sv_layer.add_child(sv_stage)
	await process_frame  # the tree runs: a line can take the keys
	sv_stage.open(4)
	check(sv_line.has_focus() and sv_ctl.chat_open and sv_ctl.focused == 1, "open() didn't give the line the keys: focus %s" % sv_line.has_focus())
	check(sv_stage._typing_hint.is_visible_in_tree() and not sv_stage._hint.visible and "Esc to close" in sv_stage._typing_hint.text,
			"the focused line shows no way out: typing hint %s '%s'" % [sv_stage._typing_hint.is_visible_in_tree(), sv_stage._typing_hint.text])
	for vp in [Vector2i(1024, 640), Vector2i(800, 600), Vector2i(640, 480)]:
		sv.size = vp
		await process_frame
		sv_stage.relayout()
		sv_stage._refresh()
		await process_frame
		await process_frame
		var dock: Rect2 = sv_stage.get_global_rect()
		var slot_r: Rect2 = sv_stage._slot.get_global_rect()
		var thread_r: Rect2 = sv_stage._thread.get_global_rect()
		var compact: bool = vp.x < 720
		var pad := 18.0 if compact else 34.0
		var beside := (104.0 + 14.0) if compact else (132.0 + 28.0)  # the face's column and the gap after it
		check(dock.end.y <= float(vp.y) + 0.5 and dock.position.x >= 0.0 and dock.end.x <= float(vp.x) + 0.5 and dock.position.y >= 40.0,
				"the dock ran off the screen at %s: %s" % [vp, dock])
		check(slot_r.end.y <= float(vp.y) + 0.5 and slot_r.end.y <= dock.end.y + 0.5, "the chat slot ran off at %s: %s in %s" % [vp, slot_r, dock])
		check(absf(dock.end.x - pad - thread_r.end.x) <= 1.0 and absf(dock.end.x - pad - slot_r.end.x) <= 1.0
				and thread_r.size.x >= dock.size.x - 2.0 * pad - beside - 1.0 and slot_r.size.x >= thread_r.size.x - 1.0,
				"the thread and the line don't take the dock's width at %s: thread %s, slot %s, dock %s" % [vp, thread_r, slot_r, dock])
		check(_buttons(sv_stage).is_empty(), "buttons on the dock at %s" % vp)
		# the line still has the keys, and its end says them: both on a wide dock, Esc's alone on a narrow one; typing
		# never runs under the hint (the line stops short of it), and the hint stays inside the dock
		var keys: String = sv_stage._typing_hint.text
		var keys_x: float = slot_r.end.x - 2.0 - Look.width(keys, Look.FS_SMALL)  # where its right-aligned words begin
		var line_r: Rect2 = sv_chat.get_global_rect()
		check(sv_line.has_focus() and sv_stage._typing_hint.is_visible_in_tree() and not sv_stage._hint.visible
				and keys == ConvoStage.typing_hint_for(slot_r.size.x) and keys == (ConvoStage.TYPING_HINT if vp.x == 1024 else ConvoStage.TYPING_HINT_SHORT),
				"the typing hint at %s: shown %s, '%s' on a slot %.0f wide" % [vp, sv_stage._typing_hint.is_visible_in_tree(), keys, slot_r.size.x])
		check(absf(line_r.position.x - slot_r.position.x) <= 1.0 and absf(line_r.end.x - (slot_r.position.x + ConvoStage.line_room(slot_r.size.x))) <= 1.0
				and line_r.end.x + 8.0 <= keys_x and keys_x >= slot_r.position.x and slot_r.end.x <= dock.end.x + 0.5,
				"the line runs under the typing hint at %s: line %s, hint from %.1f, slot %s" % [vp, line_r, keys_x, slot_r])
	sv_line.release_focus()  # the keys back (a line sent, or Esc): the typing hint goes, HINT is in the line's place
	sv_ctl.chat_open = false
	await process_frame
	check(sv_stage._hint.is_visible_in_tree() and not sv_stage._typing_hint.visible, "the keys back: hint %s, typing hint %s"
			% [sv_stage._hint.is_visible_in_tree(), sv_stage._typing_hint.visible])
	sv_stage.close()
	sv.free()
	cw.free()
	stage.free()
	layer.free()
	ctl.free()
	await _c_e1()
	await _c_e1b()
	# Wave E C-EI (playtest §3.5): a thread row from an earlier day says its day, today's only its time
	check(ConvoStage.row_stamp(219, 219, 144) == "12:30" and ConvoStage.row_stamp(86, 219, 144) == "Yesterday 14:20"
			and ConvoStage.row_stamp(86, 298, 144) == "Day 1 14:20" and ConvoStage.row_stamp(143, 144, 144) == "Yesterday 23:50",
			"row_stamp: %s / %s" % [ConvoStage.row_stamp(86, 219, 144), ConvoStage.row_stamp(86, 298, 144)])

	if bad.is_empty():
		print("convo: ok (the promises between you, the thread, the face, the stage opens and closes, gives the line the keys"
				+ " and holds no button with everything offered, the way out shown while typing and after, whom Enter opens on,"
				+ " the dock on the screen with the thread and the line its whole width, asks in the thread, the unheld tag,"
				+ " unheld turns keep the thread's rows, a reset starts it over; 'Here with you' over their talk with another)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _c_e1() -> void:
	## Wave E C-E1 (Aorangi Wave D 02 §0 C5-C7, §2.2): the unheld cue in the thread; a say-back is asked in words.
	var me := {"id": 1, "name": "Mimi Sasa"}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}

	# -- the reasons: one for every key of UNHELD_SAY and "released", true, brief and drawable; a fallback for the rest
	var have: Array = ConvoStage.UNHELD_WHY.keys()
	have.sort()
	var want: Array = UNHELD_KEYS.duplicate()
	want.sort()
	check(have == want, "the unheld reasons drifted from UNHELD_SAY's keys and released: %s" % [have])
	for k in UNHELD_KEYS:
		var r := ConvoStage.unheld_reason(k)
		check(r != "" and r != ConvoStage.UNHELD_ELSE and r == r.strip_edges() and r.length() <= 56 and r.left(1) == r.left(1).to_lower()
				and not r.ends_with(".") and not "[" in r and drawable(r), "the reason for %s: %s" % [k, r])
		check(ConvoStage.unheld_tag(k) == "not taken as a promise: " + r and drawable(ConvoStage.unheld_tag(k)),
				"the tag for %s: %s" % [k, ConvoStage.unheld_tag(k)])
	check(ConvoStage.unheld_reason("") == ConvoStage.unheld_reason("unsure"), "UNHELD_SAY's fallback isn't unsure's words")
	check(ConvoStage.unheld_reason("asleep") == ConvoStage.unheld_reason("away") and not "asleep" in ConvoStage.unheld_reason("asleep"),
			"asleep or away claims someone is asleep: %s" % ConvoStage.unheld_reason("asleep"))
	check("nothing changed hands" in ConvoStage.unheld_reason("repayment") and "neither" in ConvoStage.unheld_reason("mixed"),
			"repayment or mixed implies something moved: %s / %s" % [ConvoStage.unheld_reason("repayment"), ConvoStage.unheld_reason("mixed")])
	check(ConvoStage.unheld_reason("busy") == "they couldn't settle anything new just then"
			and ConvoStage.unheld_reason("duplicate") == "that's already promised between you"
			and ConvoStage.unheld_reason("released") == "you had let go before they took it in", "the reasons' words")
	check(ConvoStage.unheld_reason("a_future_reason") == ConvoStage.UNHELD_ELSE
			and ConvoStage.unheld_tag("a_future_reason") == "not taken as a promise: nothing was set from it", "an unknown reason's words")

	# -- the cue: your own unheld (Engine 156 sends it) tags the said line it names, and nothing else
	var said_wood := {"id": 100, "tick": 70, "kind": "said", "origin": "player", "actor": 1,
			"data": {"with": 4, "text": "I'll bring you 2 wood sometime."}, "parents": []}
	var unheld_wood := {"id": 101, "tick": 71, "kind": "unheld", "origin": "rule", "actor": 1,
			"data": {"to": 4, "why": "terms", "line": 100}, "parents": [100, 99]}
	var reply_wood := {"id": 102, "tick": 71, "kind": "reply", "origin": "rule", "actor": 4,
			"data": {"with": 1, "says": "Nothing's set between us from that. Name the day, the hour and the place plainly."}, "parents": [98]}
	var said_ok := {"id": 103, "tick": 72, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Lovely weather."}}
	var reply_ok := {"id": 104, "tick": 72, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "It is."}}
	var talk := [said_wood, unheld_wood, reply_wood, said_ok, reply_ok]
	check(ConvoStage.filter_events(talk, 1, 4).map(func(e): return int(e["id"])) == [100, 101, 102, 103, 104],
			"the thread's events left out your unheld: %s" % [ConvoStage.filter_events(talk, 1, 4).map(func(e): return e["id"])])
	var cues := ConvoStage.unheld_cues(talk, 1, 4)
	var terms := "not taken as a promise: it needs a plain day, hour and place"
	check(cues == {100: terms}, "your own unheld's cue: %s" % [cues])
	var l_wood := ConvoStage.thread_line(said_wood, me, names, {}, cues)
	check("I'll bring you 2 wood sometime." in l_wood and terms in l_wood and l_wood.find(terms) > l_wood.find("sometime.")
			and "[i]\u00b7 " + terms + "[/i]" in l_wood, "the tag on your line: %s" % l_wood)
	check("#%s" % Look.DOCK_MUTED.to_html(false) in l_wood.substr(l_wood.find("sometime.")), "the tag isn't muted: %s" % l_wood)
	for e in [reply_wood, said_ok, reply_ok]:
		var l := ConvoStage.thread_line(e, me, names, {}, cues)
		check(l != "" and not "not taken" in l and not ConvoStage.UNHELD_REPLY_TAG in l, "an untagged line got a tag: %s" % l)
	check(ConvoStage.thread_line(unheld_wood, me, names, {}, cues) == "" and ConvoStage.thread_line(unheld_wood, me, names) == "",
			"an unheld became a line of its own")
	check(not "not taken" in ConvoStage.thread_line(said_wood, me, names) and not "not taken" in ConvoStage.thread_line(said_wood, me, names, {}, {}),
			"a line was tagged with no cues")
	check(ConvoStage.unheld_cues([said_ok, reply_ok, {"id": 105, "tick": 73, "kind": "voiced", "actor": 4, "data": {"to": 1, "says": "Hm."}}], 1, 4).is_empty(),
			"an ordinary turn got a cue")
	for k in UNHELD_KEYS + ["a_future_reason"]:  # every reason (released too) on the line it names, in its own words
		var c := ConvoStage.unheld_cues([said_wood, {"id": 101, "tick": 71, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": k, "line": 100}}], 1, 4)
		check(c.keys() == [100] and str(c[100]) == ConvoStage.unheld_tag(k)
				and ConvoStage.unheld_tag(k) in ConvoStage.thread_line(said_wood, me, names, {}, c), "the cue for %s: %s" % [k, c])
	var no_why := ConvoStage.unheld_cues([said_wood, {"id": 101, "kind": "unheld", "actor": 1, "data": {"to": 4, "line": 100}}], 1, 4)
	var null_why := ConvoStage.unheld_cues([said_wood, {"id": 101, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": null, "line": 100}}], 1, 4)
	check(no_why == {100: ConvoStage.unheld_tag("")} and null_why == {100: ConvoStage.unheld_tag("")}, "an unheld with no why: %s %s" % [no_why, null_why])
	# a turn has one cue: a second unheld naming the same line adds none, and the first one's reason stands
	var twice := ConvoStage.unheld_cues([said_wood, unheld_wood, {"id": 106, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": "mixed", "line": 100}}], 1, 4)
	check(twice == {100: terms}, "two unheld on one line: %s" % [twice])
	# the live client's numbers are floats (JSON): the same cue on the same line
	var f_said := {"id": 200.0, "tick": 80.0, "kind": "said", "actor": 1.0, "data": {"with": 4.0, "text": "Two food by noon."}}
	var f_unheld := {"id": 201.0, "tick": 81.0, "kind": "unheld", "actor": 1.0, "data": {"to": 4.0, "why": "busy", "line": 200.0}}
	var fc := ConvoStage.unheld_cues([f_said, f_unheld], 1, 4)
	check(fc == {200: ConvoStage.unheld_tag("busy")} and "they couldn't settle anything new just then" in ConvoStage.thread_line(f_said, me, names, {}, fc),
			"a JSON log's unheld: %s" % [fc])
	# never: another's unheld, yours to someone else, a line that is no event id, a reply to someone else or not marked
	# unheld, someone else's reply on Ari's stage, words said aloud, or nothing like an event
	var noise := [said_wood,
			{"id": 401, "kind": "unheld", "actor": 5, "data": {"to": 4, "why": "busy", "line": 100}},
			{"id": 402, "kind": "unheld", "actor": 1, "data": {"to": 5, "why": "busy", "line": 100}},
			{"id": 403, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": "busy", "line": "100"}},
			{"id": 404, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": "busy"}},
			{"id": 405, "kind": "reply", "actor": 4, "data": {"with": 5, "says": "Not you.", "held": "unheld"}},
			{"id": 406, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Fine.", "held": "yes"}},
			{"id": 407, "kind": "reply", "actor": 5, "data": {"with": 1, "says": "Bo here.", "held": "unheld"}},
			{"id": 408, "kind": "voiced", "actor": 4, "data": {"to": 1, "says": "Hm.", "held": "unheld"}},
			"not an event", {"id": 409, "kind": "unheld", "actor": 1, "data": null}]
	check(ConvoStage.unheld_cues(noise, 1, 4).is_empty(), "a cue from what tags nothing: %s" % [ConvoStage.unheld_cues(noise, 1, 4)])
	check(ConvoStage.unheld_cues(talk, -1, 4).is_empty() and ConvoStage.unheld_cues(talk, 1, 5).is_empty(), "a cue with no body, or on Bo's stage")

	# -- G2: their reply marked held "unheld" adds no second cue to a tagged turn (one a turn, by its line)
	var g2_reply := {"id": 102, "tick": 71, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Let's sort it out first.", "held": "unheld"}}
	check(ConvoStage.unheld_cues([said_wood, unheld_wood, g2_reply, said_ok, reply_ok], 1, 4) == {100: terms},
			"a G2 reply on a tagged turn was tagged again: %s" % [ConvoStage.unheld_cues([said_wood, unheld_wood, g2_reply, said_ok, reply_ok], 1, 4)])
	var slow := {"id": 107, "tick": 73, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Hm, maybe.", "held": "unheld"}}
	check(ConvoStage.unheld_cues([said_wood, unheld_wood, said_ok, slow], 1, 4) == {100: terms},
			"a slow G2 answer tagged your next line or itself: %s" % [ConvoStage.unheld_cues([said_wood, unheld_wood, said_ok, slow], 1, 4)])
	# G2 alone (the turn's unheld not in sight): the marked reply is tagged, once a turn, and never your line
	var s3 := {"id": 300, "tick": 89, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Deal?"}}
	var r1 := {"id": 301, "tick": 90, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Sure, sounds good.", "held": "unheld"}}
	var r2 := {"id": 302, "tick": 90, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Anyway.", "held": "unheld"}}
	var alone := ConvoStage.unheld_cues([s3, r1, r2], 1, 4)
	check(alone == {301: ConvoStage.UNHELD_REPLY_TAG}, "G2 alone: %s" % [alone])
	check(ConvoStage.UNHELD_REPLY_TAG in ConvoStage.thread_line(r1, me, names, {}, alone) and not ConvoStage.UNHELD_REPLY_TAG in ConvoStage.thread_line(r2, me, names, {}, alone)
			and not "not taken" in ConvoStage.thread_line(s3, me, names, {}, alone), "G2's tag on the wrong line")
	check(ConvoStage.unheld_cues([r1], 1, 4) == {301: ConvoStage.UNHELD_REPLY_TAG}, "a G2 reply with no line of yours in sight")

	# -- on the stage (a 1280x800 screen): the cue comes in with its event; an ask, a say-back's too, is the thread's
	var sv := SubViewport.new()
	sv.size = Vector2i(1280, 800)
	root.add_child(sv)
	var ctl := FakeCtl.new()
	sv.add_child(ctl)
	var layer := CanvasLayer.new()
	sv.add_child(layer)
	var chat := VBoxContainer.new()
	var back := PanelContainer.new()
	chat.add_child(back)
	var line := LineEdit.new()
	chat.add_child(line)
	layer.add_child(chat)
	ctl.ui = {"chat": chat, "chat_back": back, "talk_line": line}
	ctl.client.view = {"tick": 72, "asleep": false, "offer": {}, "carried": [], "asks": [], "present": []}
	ctl.client.seen_events = [said_wood, reply_wood, said_ok, reply_ok]  # the line's unheld not in yet
	var stage = ConvoStage.new()
	stage.ctl = ctl
	stage.build()
	layer.add_child(stage)
	stage.open(4, false)
	check("I'll bring you 2 wood sometime." in stage._thread.text and not "not taken" in stage._thread.text, "a tag before its unheld: %s" % stage._thread.text)
	stage._sig = stage._signature()  # a frame where only the events moved on: the unheld reaches the thread
	stage._sig_view = ctl.client.view
	stage._sig_at = Time.get_ticks_msec() / 1000.0
	ctl.client.seen_events = ctl.client.seen_events + [unheld_wood]
	stage._process(0.016)
	var rows: Array = Array(stage._thread.text.split("\n"))
	var tagged := rows.filter(func(r): return "not taken as a promise" in r)
	check(rows.size() == 4 and tagged.size() == 1 and "I'll bring you 2 wood sometime." in tagged[0] and terms in tagged[0],
			"the unheld didn't tag your line on the stage, once: %s" % stage._thread.text)
	ctl.client.seen_events = [said_wood, unheld_wood, g2_reply, said_ok, reply_ok]  # G2: the same turn's marked reply
	stage._thread_key = ""
	stage._refresh()
	check(stage._thread.text.count("not taken as a promise") == 1 and not ConvoStage.UNHELD_REPLY_TAG in stage._thread.text
			and "Let's sort it out first." in stage._thread.text, "G2 on the stage: %s" % stage._thread.text)
	ctl.client.seen_events = [s3, r1, said_ok, reply_ok]
	stage._thread_key = ""
	stage._refresh()
	check(stage._thread.text.count(ConvoStage.UNHELD_REPLY_TAG) == 1 and not "not taken" in stage._thread.text, "G2 alone on the stage: %s" % stage._thread.text)
	ctl.client.seen_events = [said_ok, reply_ok]
	stage._thread_key = ""
	stage._refresh()
	check(not "not taken" in stage._thread.text and not ConvoStage.UNHELD_REPLY_TAG in stage._thread.text, "an ordinary talk got a tag: %s" % stage._thread.text)
	# an ask from them stands on the view (a say-back's too): no chip and no question over any, nothing to press; the
	# ask is in the thread, in the feed's words, and a line typed answers it
	var q_plaza := "Do you mean you'll bring me 2 food by noon tomorrow at the plaza?"
	var sb_ev := {"id": 110, "tick": 73, "kind": "ask", "actor": 4, "data": {"to": 1, "action": "sayback", "question": q_plaza}}
	ctl.client.view = {"tick": 73, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 85, "question": q_plaza}]}
	ctl.client.seen_events = [said_ok, reply_ok, sb_ev]
	stage._refresh()
	var said_back: String = stage._thread.get_parsed_text()
	check(_buttons(stage).is_empty() and q_plaza in said_back and "Ari Kaor" in said_back,
			"a say-back on the stage: %d buttons, thread %s" % [_buttons(stage).size(), said_back])
	var ask_ev := {"id": 111, "tick": 74, "kind": "ask", "actor": 4, "data": {"to": 1, "action": "ask_food"}}
	ctl.client.view = {"tick": 74, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 90}]}
	ctl.client.seen_events = [said_ok, reply_ok, ask_ev]
	stage._refresh()
	var asked: String = stage._thread.get_parsed_text()
	check(_buttons(stage).is_empty() and Words.ask_phrase(ask_ev["data"]) in asked and "Ari Kaor" in asked,
			"an ask on the stage: %d buttons, thread %s" % [_buttons(stage).size(), asked])
	ctl.client.seen_events = [said_ok, reply_ok, ask_ev, {"id": 112, "tick": 75, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Yes, take two."}}]
	stage._refresh()
	check("Yes, take two." in stage._thread.get_parsed_text(), "a typed answer to their ask isn't in the thread: %s" % stage._thread.get_parsed_text())
	stage.close()
	sv.free()


func _c_e1b() -> void:
	## Wave E C-E1b (Aorangi Wave D 02 §2.2), the polish on C-E1: the thread's rows are lines that show, so unheld turns
	## never crowd them out; a new welcome's reset starts the thread over and brings no button; the reasons are
	## inhabit_ui.gd's, the feed's.
	var me := {"id": 1, "name": "Mimi Sasa"}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}

	# -- one table of reasons: the stage's are the feed's, key for key
	check(ConvoStage.UNHELD_WHY == Words.UNHELD_WHY and ConvoStage.UNHELD_ELSE == Words.UNHELD_ELSE, "the stage's reasons aren't the feed's")
	for k in UNHELD_KEYS + ["a_future_reason"]:
		check(ConvoStage.unheld_reason(k) == Words.unheld_reason(k) and ConvoStage.unheld_tag(k) == "not taken as a promise: " + Words.unheld_reason(k),
				"the stage and the feed word %s apart" % k)

	# -- THREAD_MAX rows of lines: an unheld only tags the line it names, so it takes none of them
	var turns := func(n: int) -> Array:  # n turns with Ari: your line, its unheld, their answer
		var out := []
		for i in n:
			var sid := 2000 + i * 3
			out.append({"id": sid, "tick": 40 + i, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Turn %d: I'll bring you wood." % i}})
			out.append({"id": sid + 1, "tick": 40 + i, "kind": "unheld", "actor": 1, "data": {"to": 4, "why": "terms", "line": sid}})
			out.append({"id": sid + 2, "tick": 40 + i, "kind": "reply", "actor": 4, "data": {"with": 1, "says": "Answer %d." % i}})
		return out
	var forty: Array = turns.call(40)
	var evs40 := ConvoStage.filter_events(forty, 1, 4)
	var shown40 := ConvoStage.shown_events(evs40, me, names, {}, ConvoStage.unheld_cues(evs40, 1, 4))
	check(evs40.size() == 120 and ConvoStage.THREAD_MAX == 80, "the 40 turns' events: %d" % evs40.size())
	check(shown40.size() == ConvoStage.THREAD_MAX and shown40.all(func(x): return str(x[0]["kind"]) != "unheld" and str(x[1]) != ""),
			"40 unheld turns left %d of the thread's %d rows" % [shown40.size(), ConvoStage.THREAD_MAX])
	if shown40.size() == ConvoStage.THREAD_MAX:
		check(int(shown40[0][0]["id"]) == 2000 and int(shown40[-1][0]["id"]) == 2000 + 39 * 3 + 2,
				"the window isn't the 40 turns, oldest first: %s .. %s" % [shown40[0][0]["id"], shown40[-1][0]["id"]])
	check(shown40.filter(func(x): return "not taken as a promise" in str(x[1])).size() == 40, "a turn in the window lost its tag")
	var evs41 := ConvoStage.filter_events(turns.call(41), 1, 4)
	var shown41 := ConvoStage.shown_events(evs41, me, names, {}, ConvoStage.unheld_cues(evs41, 1, 4))
	check(shown41.size() == ConvoStage.THREAD_MAX and int(shown41[0][0]["id"]) == 2003 and int(shown41[-1][0]["id"]) == 2000 + 40 * 3 + 2
			and shown41.filter(func(x): return "not taken as a promise" in str(x[1])).size() == 40,
			"41 turns: the oldest didn't make way: %d rows" % shown41.size())
	# a yes to a bare promise moved nothing and draws no line: it takes no row either
	var bare := []
	for i in 90:
		bare.append({"id": 3000 + i * 2, "tick": 50 + i, "kind": "said", "actor": 1, "data": {"with": 4, "text": "Line %d." % i}})
		bare.append({"id": 3001 + i * 2, "tick": 50 + i, "kind": "deal", "actor": 4,
				"data": {"move": "offer", "from": 4, "to": 1, "gives": {}, "gets": {}, "ok": true}})
	var shown_bare := ConvoStage.shown_events(ConvoStage.filter_events(bare, 1, 4), me, names, {}, {})
	check(ConvoStage.thread_line(bare[1], me, names) == "" and shown_bare.size() == ConvoStage.THREAD_MAX
			and shown_bare.all(func(x): return str(x[0]["kind"]) == "said") and int(shown_bare[-1][0]["id"]) == 3000 + 89 * 2,
			"lines that draw nothing took the thread's rows: %d" % shown_bare.size())
	check(ConvoStage.shown_events([], me, names, {}, {}).is_empty() and ConvoStage.shown_events(forty.slice(0, 3), me, names, {}, {}).size() == 2,
			"a short thread's rows")

	# -- on the stage (a 1280x800 screen): the 40 turns fill the thread, a line a row, each of yours tagged once
	var sv := SubViewport.new()
	sv.size = Vector2i(1280, 800)
	root.add_child(sv)
	var ctl := FakeCtl.new()
	sv.add_child(ctl)
	var layer := CanvasLayer.new()
	sv.add_child(layer)
	var chat := VBoxContainer.new()
	var back := PanelContainer.new()
	chat.add_child(back)
	var line := LineEdit.new()
	chat.add_child(line)
	layer.add_child(chat)
	ctl.ui = {"chat": chat, "chat_back": back, "talk_line": line}
	ctl.client.view = {"tick": 80, "asleep": false, "offer": {}, "carried": [], "asks": [], "present": []}
	ctl.client.seen_events = forty
	var stage = ConvoStage.new()
	stage.ctl = ctl
	stage.build()
	layer.add_child(stage)
	stage.open(4, false)
	var rows: Array = Array(stage._thread.text.split("\n"))
	check(rows.size() == ConvoStage.THREAD_MAX and stage._thread.text.count("not taken as a promise") == 40
			and "Turn 0: I'll bring you wood." in str(rows[0]) and "Answer 39." in str(rows[-1]), "40 unheld turns on the stage: %d rows" % rows.size())

	# -- a new welcome's reset: the thread starts over and the stage stays on them with the new view, with no button
	# for a say-back that still stands; before the new view it waits; open on your own body (the new body's id) it closes
	var q := "Do you mean you'll bring me 2 food by noon tomorrow?"
	var sb_view := {"tick": 81, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 90, "question": q}]}
	ctl.client.seen_events = []
	ctl.client.view = sb_view
	stage.reset()
	var fresh: String = stage._thread.get_parsed_text()
	check(stage.is_open() and stage.target_id == 4 and not "Turn " in fresh and "Nothing has passed between you yet." in fresh
			and _buttons(stage).is_empty(), "a new welcome's reset: open %s, thread '%s', %d buttons" % [stage.is_open(), fresh.left(80), _buttons(stage).size()])
	ctl.client.view = {}
	stage.reset()
	check(stage.is_open() and stage._thread.text == "", "a reset before the new welcome's first view")
	ctl.client.view = sb_view
	ctl.client.me = {"id": 4, "name": "Ari Kaor"}
	stage.reset()
	check(not stage.is_open(), "a reset left the stage open on your own body")
	ctl.client.me = {"id": 1, "name": "Mimi Sasa", "home": "home_1"}
	stage.close()
	sv.free()


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true


func _key(code: int, shift := false, echo := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.pressed = true
	ev.shift_pressed = shift
	ev.echo = echo
	return ev


func _has_fn(script: Script, name: String) -> bool:
	## Whether `script` defines a function `name`, a static one too.
	return script.get_script_method_list().any(func(m): return str(m["name"]) == name)


func _buttons(n: Node) -> Array:
	var out := []
	for c in n.get_children():
		if c is BaseButton:
			out.append(c)
		out.append_array(_buttons(c))
	return out
