# Headless, no server:  godot --headless --path client/godot --script res://tests/test_convo.gd
# The conversation stage (convo_stage.gd; Lane 4 slice C): the promises between you and them, the thread of what
# passed between you, the face's expression, the chips (only what the server offers with them now), the meeting a
# chip suggests; and the stage itself on a stand-in controller: it opens and closes with its console lines, moves
# the chat line into its foot and back, and no button on it ever takes the keys. Lane 9 slice C: the starters over
# the chat line (their own, or a provider's), 1 to 3 saying them (an E list's picks first), whom Enter opens on
# after someone spoke to you first, and whom you have talked with.
extends SceneTree

const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")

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
	## What the stage reads of ctl_inhabitant.gd, and what its chips call.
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
	var e_items := []
	var e_head := ""
	var e_sofar := ""
	var deal := {}
	var armed := {}
	var kinds := {}
	var chat_open := false
	var focused := 0
	var chosen := []
	var answered := []
	var unprompted_by := -1
	var words_only := false
	var said := []
	func hearers() -> Array:
		return [4, 5]
	func me_tiles() -> Vector2:
		return Vector2(38, 21)
	func _chat_focus() -> void:
		focused += 1
	func _choose(action: String, target: int, place: String, label: String, thing: int = -1) -> void:
		chosen.append([action, target, label, thing])
	func _answer_ask(yes: bool, from := -1) -> void:
		answered.append([yes, from])
	func say_to_target(t: int, text: String) -> bool:
		said.append([t, text])
		pending = {"id": "s%d" % said.size(), "say_to": t}
		return true
	func _deal_show() -> void:
		e_head = "A deal with Ari Kaor"
		e_items = [{"label": "Buy food with your coin", "action": "deal", "target": 4}]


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

	# the chips: only what the server offers with them now
	var carried := [{"id": 30, "kind": "flower"}, {"id": 31, "kind": "flower"}, {"id": 32, "kind": "berries"}]
	var all_offer := {"hand": [4], "give_food": [4, 5], "give_coin": [4], "settle": [4], "offer": [4, 5], "agree": [4], "decline": [4]}
	var chips := ConvoStage.chips_for(all_offer, carried, [{"from": 4}], sub, 4, 1)
	var labels: Array = chips.map(func(c): return c["label"])
	check(labels == ["Yes", "No", "Hand flower", "Hand berries", "Give food", "Give coin", "Make good", "Trade…", "Suggest meeting"],
			"every chip for Ari: %s" % [labels])
	check(chips[2]["act"] == "hand" and chips[2]["thing"] == 30, "the flower chip hands the first flower: %s" % [chips[2]])
	var bo := ConvoStage.chips_for(all_offer, carried, [{"from": 4}], ConvoStage.sub_book(book, 5), 5, 1)
	check(bo.map(func(c): return c["label"]) == ["Give food", "Trade…", "Suggest meeting"], "Bo's chips: %s" % [bo.map(func(c): return c["label"])])
	check(ConvoStage.chips_for({}, carried, [], {}, 4, 1, false).is_empty(), "chips with nothing offered and nobody hearing")
	# economy-1 (slice B): buying a unit of what they make, only where the server offers it, in the words given
	var buy := ConvoStage.chips_for({"buy_good": [4]}, [], [], {}, 4, 1, true, "Buy 1 tools · 3 coin")
	check(buy.map(func(c): return c["act"]) == ["buy_good", "suggest"] and buy[0]["label"] == "Buy 1 tools · 3 coin", "the buy chip: %s" % [buy])
	check(ConvoStage.chips_for({"buy_good": [5]}, [], [], {}, 4, 1, true, "Buy 1 tools · 3 coin").map(func(c): return c["act"]) == ["suggest"],
			"a buy chip for someone the server didn't offer")
	check(ConvoStage.chips_for({"buy_good": [4]}, [], [], {}, 4, 1).map(func(c): return c["act"]) == ["suggest"], "a buy chip with no words")
	var tbl := GoodsTable.from_welcome({"world": {"goods": [{"id": "tools", "price": 3, "maker_role": "crafter"}]}})
	check(ConvoStage.buy_label_for({"prices": {"tools": 5}}, "crafter", tbl) == "Buy 1 tools · 5 coin"
			and ConvoStage.buy_label_for({}, "crafter", tbl) == "Buy 1 tools · 3 coin", "the buy chip's price: %s" % ConvoStage.buy_label_for({}, "crafter", tbl))
	check(ConvoStage.buy_label_for({}, "guard", tbl) == "Buy goods" and ConvoStage.buy_label_for({}, "crafter", GoodsTable.new()) == "",
			"the buy chip's words for a trade without a good, or a world without goods")
	check(ConvoStage.chips_for({"settle": [4]}, [], [], {}, 4, 1).map(func(c): return c["act"]) == ["suggest"],
			"make good with no broken word of yours")
	check(ConvoStage.chips_for({"hand": [4]}, [], [], {}, 4, 1).map(func(c): return c["act"]) == ["suggest"], "a hand chip with nothing in your hands")
	check(ConvoStage.chips_for({"future_act": [4], "offer": "odd"}, [], [], {}, 4, 1).map(func(c): return c["act"]) == ["suggest"],
			"an act this client doesn't know became a chip")
	check(ConvoStage.chips_for(all_offer, carried, [{"from": 4}], sub, 4, 1, true, "Buy 1 tools · 3 coin", false).is_empty(),
			"words-only kept conversation chips")
	# the meeting a chip suggests: at the landmark nearest you
	var places := FakeClient.new().places
	check(ConvoStage.suggest_line(places, Vector2(38, 21)) == "Meet me at the market at dusk?", ConvoStage.suggest_line(places, Vector2(38, 21)))
	check(ConvoStage.suggest_line(places, Vector2(4, 39)) == "Meet me in the woods at dusk?", ConvoStage.suggest_line(places, Vector2(4, 39)))
	check(ConvoStage.suggest_line({}, Vector2.ZERO) == "Meet me at the plaza at dusk?", "no places: %s" % ConvoStage.suggest_line({}, Vector2.ZERO))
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
	check(stage.visible and stage.target_id == 4 and ctl.focused == 0, "a click's open took the keys or didn't open")
	check(not back.visible, "the chat's log still shows under the stage")
	check(stage._name.text == "Ari Kaor" and stage._role.text == "farmer" and stage._doing.text == "Came to work", "the header: %s / %s / %s"
			% [stage._name.text, stage._role.text, stage._doing.text])
	check("Good morning, Ari." in stage._thread.text and "Morning to you." in stage._thread.text and not "Not you." in stage._thread.text,
			"the thread: %s" % stage._thread.text)
	check(stage._chips.get_child_count() == 9, "chips on the stage: %d" % stage._chips.get_child_count())
	stage.open(4, true)
	check(ctl.focused == 1, "Enter's open didn't give the line the keys")
	# every button on the stage leaves the keys alone
	var buttons := _buttons(stage)
	check(buttons.size() >= 10 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE),
			"a button on the stage takes the keys: %d buttons" % buttons.size())
	# the chips go through the controller's own paths
	stage._chip({"act": "agree", "label": "Yes"})
	stage._chip({"act": "give_food", "label": "Give food"})
	stage._chip({"act": "hand", "label": "Hand flower", "thing": 30})
	stage._chip({"act": "settle", "label": "Make good"})
	check(ctl.answered == [[true, 4]], "Yes didn't answer Ari's ask: %s" % [ctl.answered])
	check(ctl.chosen.map(func(c): return [c[0], c[1], c[3]]) == [["give_food", 4, -1], ["hand", 4, 30], ["settle", 4, -1]],
			"the chips' acts: %s" % [ctl.chosen])
	stage._chip({"act": "suggest", "label": "Suggest meeting"})
	check(line.text == "Meet me at the market at dusk?" and ctl.focused == 2 and ctl.chosen.size() == 3, "suggesting a meeting sent something or filled nothing")
	stage._chip({"act": "buy_good", "label": "Buy 1 tools · 3 coin"})
	check(ctl.chosen.size() == 4 and ctl.chosen[3][0] == "buy_good" and ctl.chosen[3][1] == 4 and ctl.chosen[3][3] == -1,
			"the buy chip didn't send buy_good to Ari: %s" % [ctl.chosen])
	stage._chip({"act": "offer", "label": "Trade…"})
	check(ctl.deal == {"to": 4} and ctl.e_head != "", "Trade didn't start a deal with Ari")
	stage._refresh()
	check(stage._deal_head.visible and stage._deal_chips.get_child_count() == 2, "the deal's picks aren't chips on the stage")
	check(_buttons(stage).all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a deal chip takes the keys")
	# plain E list (e_head == "") also renders inside the stage so it is never hidden behind it
	ctl.deal = {}
	ctl.e_head = ""
	ctl.e_sofar = ""
	ctl.e_items = [{"label": "Go to work"}, {"label": "Pick up flower"}]
	stage._refresh()
	check(stage._deal_head.visible and stage._deal_chips.get_child_count() == 3, "plain E list not rendered in stage: %d" % stage._deal_chips.get_child_count())
	check("Go to work" in stage._deal_chips.get_child(0).text, "plain E list chip text wrong: %s" % stage._deal_chips.get_child(0).text)
	check(_buttons(stage).all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a plain E chip takes the keys")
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

	# Lane 9 slice C: the starters, what stands between you first, then small talk; three at most, none twice
	var labels_of := func(xs: Array) -> Array: return xs.map(func(x): return x["label"])
	check(labels_of.call(ConvoStage.default_starters({}, [], {}, 4, 1)) == ["Check in", "What's new?"],
			"starters with nothing between you: %s" % [labels_of.call(ConvoStage.default_starters({}, [], {}, 4, 1))])
	check(labels_of.call(ConvoStage.default_starters({}, [{"from": 4}], {}, 4, 1)) == ["Ask for details", "Check in", "What's new?"],
			"starters after their ask: %s" % [labels_of.call(ConvoStage.default_starters({}, [{"from": 4}], {}, 4, 1))])
	check(not "Ask for details" in labels_of.call(ConvoStage.default_starters({}, [{"from": 5}], {}, 4, 1)), "someone else's ask became a starter")
	var between := ConvoStage.default_starters(sub, [{"from": 4}], all_offer, 4, 1)
	check(labels_of.call(between) == ["Ask for details", "About the debt", "About what I owe"], "starters with Ari: %s" % [labels_of.call(between)])
	check(between[1]["text"] == "About what you owe me \u2014 how are things looking?", "the debt's words: %s" % between[1]["text"])
	var broke_only := {12: [{"by": 1, "to": 4, "state": "broken", "kind": "come"}]}
	check(labels_of.call(ConvoStage.default_starters(broke_only, [], {}, 4, 1)) == ["Make it right", "Check in", "What's new?"],
			"starters after a broken word: %s" % [labels_of.call(ConvoStage.default_starters(broke_only, [], {}, 4, 1))])
	check(labels_of.call(ConvoStage.default_starters({}, [], {"offer": [4]}, 4, 1)) == ["Offer a trade", "Check in", "What's new?"]
			and labels_of.call(ConvoStage.default_starters({}, [], {"offer": [5]}, 4, 1)) == ["Check in", "What's new?"],
			"a trade starter where the server offers none")
	var owe_me := {20: [{"by": 4, "to": 1, "state": "kept"}, {"by": 1, "to": 4, "state": "open"}]}
	check(labels_of.call(ConvoStage.default_starters(owe_me, [], {}, 4, 1)) == ["About what I owe", "Check in", "What's new?"],
			"a kept clause read as a debt: %s" % [labels_of.call(ConvoStage.default_starters(owe_me, [], {}, 4, 1))])
	# one source for the starters' words: the stage's own are StoryThread.starters' with no thread and no name
	for args in [[{}, [], {}], [{}, [{"from": 4}], {}], [sub, [{"from": 4}], all_offer], [broke_only, [], {}],
			[{}, [], {"offer": [4]}], [owe_me, [], {}]]:
		var ours := ConvoStage.default_starters(args[0], args[1], args[2], 4, 1)
		var story: Array = ConvoStage.StoryThread.starters({}, 4, "", args[0], args[1], args[2], {}, 1)
		check(ours == story, "the stage's starters drifted from StoryThread's: %s vs %s" % [ours, story])
	check(ConvoStage.default_starters({}, [], {}, 4, 1)[1]["text"] == "Heard anything around Aorangi today?", "small talk's words")
	# the row on the stage: over the chat line, numbered, quieter than the acts, its buttons never taking the keys
	ctl.pending = {}
	ctl.offer_out = {}
	ctl.e_items = []
	ctl.e_head = ""
	ctl.deal = {}
	line.text = ""
	stage.open(4, false)
	check(stage._starter_row.visible and stage._starter_row.get_child_count() == 3, "the starters aren't shown: %d" % stage._starter_row.get_child_count())
	check(stage._starter_row.get_index() == stage._slot.get_index() - 1, "the starters aren't just over the chat line")
	check(stage._starter_row.get_child(0).text == "1  Ask for details" and stage._starter_row.get_child(2).text == "3  About what I owe",
			"the starters' words: %s" % stage._starter_row.get_child(0).text)
	check("1\u20133 to start" in stage._hint.text, "the hint doesn't say 1 to 3: %s" % stage._hint.text)
	check(_buttons(stage._starter_row).all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a starter takes the keys")
	var quiet_b := ConvoStage.starter_chip(0, "x")
	var loud_b := Look.chip("x")
	var quiet: StyleBoxFlat = quiet_b.get_theme_stylebox("normal")
	var loud: StyleBoxFlat = loud_b.get_theme_stylebox("normal")
	check(quiet.bg_color.a < loud.bg_color.a and quiet.border_width_bottom < loud.border_width_bottom, "a starter is as loud as an act")
	quiet_b.free()
	loud_b.free()
	# 1 says the first at once; while it waits on them the row goes and the keys say nothing
	check(stage.starter_key(_key(KEY_1), "") and ctl.said == [[4, "Tell me more about what you need."]], "1 didn't say the first starter: %s" % [ctl.said])
	stage._refresh()
	check(not stage._starter_row.visible and not stage.starter_key(_key(KEY_2), "") and ctl.said.size() == 1, "a starter while your line waits on them")
	ctl.pending = {}
	stage._refresh()
	# an E list's 1 to 9 come first; a line being typed keeps its digits; 4, Shift 1 and an echo are nothing
	ctl.e_items = [{"label": "Go to work"}, {"label": "Pick up flower"}]
	stage._refresh()
	check(not stage._starter_row.visible and not stage.starter_key(_key(KEY_1), "") and ctl.said.size() == 1, "a starter took an E list's 1")
	ctl.e_items = []
	stage._refresh()
	check(not stage.starter_key(_key(KEY_1), "3 loaves") and not stage.starter_key(_key(KEY_4), "") and not stage.starter_key(_key(KEY_1, true), "")
			and not stage.starter_key(_key(KEY_1, false, true), "") and ctl.said.size() == 1, "a starter on a typed line, 4, Shift 1 or an echo")
	stage._starter_row.get_child(1).pressed.emit()
	check(ctl.said.size() == 2 and ctl.said[1] == [4, "About what you owe me \u2014 how are things looking?"], "a click on a starter: %s" % [ctl.said])
	ctl.pending = {}
	check(stage.starter_key(_key(KEY_KP_3), "") and ctl.said[2][1] == "About what I owe you \u2014 can we work it out?", "the keypad's 3")
	ctl.pending = {}
	# a provider's starters, when one is set: three at most, each with words, a label or its words
	var asked_with := []
	stage.starter_provider = func(t, them_name, s, asks, offer, v, me_id):
		asked_with.append([t, them_name, s.keys(), asks.size(), offer.has("offer"), v.has("tick"), me_id])
		return [{"label": "Hi", "text": "Hello, %s." % them_name}, {"text": "Rain later?"}, "odd", {"label": "Empty", "text": " "},
				{"label": "Third", "text": "Three."}, {"label": "Fourth", "text": "Four."}]
	stage._refresh()
	check(not asked_with.is_empty() and asked_with[0] == [4, "Ari Kaor", [10, 12], 1, true, true, 1], "the provider's arguments: %s" % [asked_with])
	check(labels_of.call(stage.starters) == ["Hi", "Rain later?", "Third"] and stage._starter_row.get_child(0).text == "1  Hi",
			"the provider's starters: %s" % [stage.starters])
	check(stage.starter_key(_key(KEY_1), "") and ctl.said[3] == [4, "Hello, Ari Kaor."], "a provider's starter wasn't said: %s" % [ctl.said])
	ctl.pending = {}
	stage.starter_provider = func(_a, _b, _c, _d, _e, _f, _g): return "not a list"
	stage._refresh()
	check(stage.starters.is_empty() and not stage._starter_row.visible and stage._hint.text == "Enter to talk  ·  Esc to leave", "a provider's nonsense became starters")
	stage.starter_provider = Callable()
	stage._refresh()
	check(stage.starters.size() == 3, "no provider: the built-in starters didn't come back")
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
	# a line to you: talk between you when you spoke to them or are with them; else they spoke first
	var ci = Inhabitant.new()
	ci._spoken_to(5)
	check(ci.unprompted_by == 5 and ci.unprompted_at > -99.0 and ci.talked_to.is_empty(), "a stranger's first word: %s %s" % [ci.unprompted_by, ci.talked_to])
	ci.talked_to[4] = true
	ci._spoken_to(4)
	check(ci.unprompted_by == 4 and ci.talked_to.has(4), "someone you spoke to before, now first")
	ci.pending = {"id": "i1", "say_to": 6}
	ci._spoken_to(6)
	check(ci.unprompted_by == 4 and ci.talked_to.has(6), "an answer to your line was taken as them speaking first")
	ci.pending = {}
	ci.convo = stage
	ci.ui = {"talk_line": line}
	stage.open(4, false)
	ci.unprompted_by = -1
	ci._spoken_to(4)
	check(ci.unprompted_by == -1 and ci.talked_to.has(4), "a word on the stage's own person was taken as them speaking first")
	ci._spoken_to(5)
	check(ci.unprompted_by == 5 and not ci.talked_to.has(5), "someone else speaking first while the stage is open")
	# the chat line's keys while focused: digits always type into it (never fire a starter); an arrow while empty lets you walk
	ctl.pending = {}
	line.text = ""
	var n_said: int = ctl.said.size()
	ci._talk_line_key(_key(KEY_2))
	check(ctl.said.size() == n_said, "2 in a focused chat line fired a starter instead of typing: %s" % [ctl.said])
	check(stage.starter_key(_key(KEY_2), "") and ctl.said.size() == n_said + 1
			and ctl.said[-1] == [4, "About what you owe me \u2014 how are things looking?"], "unfocused 2 starter: %s" % [ctl.said])
	ctl.pending = {}
	line.text = "w"
	ci._talk_line_key(_key(KEY_1))
	ci._talk_line_key(_key(KEY_UP))
	check(ctl.said.size() == n_said + 1 and stage.is_open(), "a key in a line being typed was taken")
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
	check(not cw.awaiting_reply.has(4) and cw.unprompted_by == -1 and cw.talked_to.has(4),
			"an answer to a line still awaited: %s, unprompted %d" % [cw.awaiting_reply, cw.unprompted_by])
	cw._answers([{"id": 30, "tick": 70, "kind": "reply", "actor": 5, "data": {"with": 9, "says": "Not you."}},
			{"id": 31, "tick": 70, "kind": "said", "actor": 6, "data": {"with": 1, "text": "Hm."}}])
	check(cw.awaiting_reply.has(5) and cw.awaiting_reply.has(6), "a reply to someone else, or a said, ended your wait: %s" % [cw.awaiting_reply])
	cw._answers([{"id": 32, "tick": 71, "kind": "reply", "actor": 5, "data": {"with": 1, "says": "Yes!"}}])
	check(not cw.awaiting_reply.has(5) and cw.awaiting_reply.has(6), "a reply event didn't end the wait: %s" % [cw.awaiting_reply])
	cw._return_line(6)  # the line was lost: no answer is coming
	check(cw.awaiting_reply.is_empty(), "a lost line still awaited: %s" % [cw.awaiting_reply])
	# talked_to is today's: a new morning starts it anew
	cw.client.view = {"tick": 30, "place": "plaza", "asleep": false, "present": []}
	cw.talked_to = {4: true}
	cw._update_thread()
	check(cw.talked_to.has(4) and cw._talked_day == 0, "today's talk was forgotten: %s" % [cw.talked_to])
	cw.client.view["tick"] = 143
	cw._update_thread()
	check(cw.talked_to.has(4), "talk forgotten before the day was out")
	cw.client.view["tick"] = 150
	cw._update_thread()
	check(cw.talked_to.is_empty() and cw._talked_day == 1, "yesterday's talk kept on a new morning: %s" % [cw.talked_to])
	# Lane 10A layout regression: with a realistic 6-pick + Back deal open, the bottom dock grows upward from its
	# foot and stays inside the viewport at 1024x640, 800x600 and 640x480 (including its chat line slot).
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
	sv_ctl.deal = {"to": 4, "shape": "buy", "due": 0}
	sv_ctl.e_sofar = "Buying food from Ari Kaor, hand to hand"
	sv_ctl.e_head = "How much food do you want?"
	for k in range(1, 7):
		sv_ctl.e_items.append({"label": "%d food" % k, "action": "deal", "target": 4})
	sv.add_child(sv_ctl)
	var sv_stage = ConvoStage.new()
	sv_stage.ctl = sv_ctl
	sv_stage.build()
	sv_layer.add_child(sv_stage)
	sv_stage.open(4, false)
	var deal_h_800 := 0.0
	for vp in [Vector2i(1024, 640), Vector2i(800, 600), Vector2i(640, 480)]:
		sv.size = vp
		await process_frame
		sv_stage.relayout()
		sv_stage._refresh()
		await process_frame
		await process_frame
		var foot: float = sv_stage.position.y + sv_stage.size.y
		var right_e: float = sv_stage.position.x + sv_stage.size.x
		var slot_r: Rect2 = sv_stage._slot.get_global_rect()
		if vp.x == 800:
			deal_h_800 = sv_stage.size.y
		check(foot <= float(vp.y) + 0.5, "deal stage ran off bottom at %s: y=%.1f h=%.1f foot=%.1f" % [vp, sv_stage.position.y, sv_stage.size.y, foot])
		check(sv_stage.position.x >= 0.0 and right_e <= float(vp.x) + 0.5, "deal stage ran off side at %s: x=%.1f w=%.1f" % [vp, sv_stage.position.x, sv_stage.size.x])
		check(sv_stage.position.y >= 40.0, "deal stage grew over the top of the screen at %s: y=%.1f" % [vp, sv_stage.position.y])
		check(slot_r.end.y <= float(vp.y) + 0.5, "chat slot ran off bottom at %s: %s" % [vp, slot_r])
	# closing the deal restores the compact dock height without leaving stale growth behind
	sv.size = Vector2i(800, 600)
	await process_frame
	sv_ctl.e_items = []
	sv_ctl.e_head = ""
	sv_ctl.deal = {}
	sv_stage._refresh()
	await process_frame
	check(sv_stage.position.y + sv_stage.size.y <= 600.5 and sv_stage.size.y < deal_h_800 - 40.0,
			"stage stayed overgrown after deal closed: %s vs deal %.1f" % [sv_stage.size, deal_h_800])
	# words-only mode on the live stage: zero person chips, while quiet starter lines stay and work
	sv_ctl.words_only = true
	sv_stage.open(4, false)
	sv_stage._refresh()
	check(sv_stage._chips.get_child_count() == 0 and sv_stage._starter_row.visible and sv_stage._starter_row.get_child_count() == 3,
			"words-only stage chips/starters: %d chips, %d starters" % [sv_stage._chips.get_child_count(), sv_stage._starter_row.get_child_count()])
	sv_stage.close()
	sv.free()
	cw.free()
	stage.free()
	layer.free()
	ctl.free()

	if bad.is_empty():
		print("convo: ok (the promises between you, the thread, the face, the chips the server offers, the stage opens and closes and never takes the keys,"
				+ " the starters and their keys, whom Enter opens on)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _key(code: int, shift := false, echo := false) -> InputEventKey:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.pressed = true
	ev.shift_pressed = shift
	ev.echo = echo
	return ev


func _buttons(n: Node) -> Array:
	var out := []
	for c in n.get_children():
		if c is BaseButton:
			out.append(c)
		out.append_array(_buttons(c))
	return out
