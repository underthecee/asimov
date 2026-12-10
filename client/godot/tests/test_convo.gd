# Headless, no server:  godot --headless --path client/godot --script res://tests/test_convo.gd
# The conversation stage (convo_stage.gd; Lane 4 slice C): the promises between you and them, the thread of what
# passed between you, the face's expression, the chips (only what the server offers with them now), the meeting a
# chip suggests; and the stage itself on a stand-in controller: it opens and closes with its console lines, moves
# the chat line into its foot and back, and no button on it ever takes the keys.
extends SceneTree

const ConvoStage := preload("res://scripts/convo_stage.gd")
const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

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
	# the meeting a chip suggests: at the landmark nearest you
	var places := FakeClient.new().places
	check(ConvoStage.suggest_line(places, Vector2(38, 21)) == "Meet me at the market at dusk?", ConvoStage.suggest_line(places, Vector2(38, 21)))
	check(ConvoStage.suggest_line(places, Vector2(4, 39)) == "Meet me in the woods at dusk?", ConvoStage.suggest_line(places, Vector2(4, 39)))
	check(ConvoStage.suggest_line({}, Vector2.ZERO) == "Meet me at the plaza at dusk?", "no places: %s" % ConvoStage.suggest_line({}, Vector2.ZERO))
	# its width: 46% of the screen, 420 to 620
	check(ConvoStage.width_for(1000.0) == 460.0 and ConvoStage.width_for(2000.0) == 620.0 and ConvoStage.width_for(800.0) == 420.0,
			"the stage's width: %s %s %s" % [ConvoStage.width_for(1000.0), ConvoStage.width_for(2000.0), ConvoStage.width_for(800.0)])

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
	stage.free()
	layer.free()
	ctl.free()

	if bad.is_empty():
		print("convo: ok (the promises between you, the thread, the face, the chips the server offers, the stage opens and closes and never takes the keys)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _buttons(n: Node) -> Array:
	var out := []
	for c in n.get_children():
		if c is BaseButton:
			out.append(c)
		out.append_array(_buttons(c))
	return out
