# Headless, no server:  godot --headless --path client/godot --script res://tests/test_convo.gd
# The conversation stage (convo_stage.gd; Lane 4 slice C): the promises between you and them, the thread of what
# passed between you, the face's expression, the chips (only what the server offers with them now), the meeting a
# chip suggests; and the stage itself on a stand-in controller: it opens and closes with its console lines, moves
# the chat line into its foot and back, and no button on it ever takes the keys. Lane 9 slice C: the starters over
# the chat line (their own, or a provider's), 1 to 3 saying them (an E list's picks first), whom Enter opens on
# after someone spoke to you first, and whom you have talked with. Wave E C-E1 (_c_e1): a say-back's chips and the
# question over them, and the tag on a line of yours that held nothing (every reason, your own unheld, G2's marked
# reply, one a turn, never on any other line), picked up by the stage as its events come. C-E1b (_c_e1b): unheld turns
# take none of the thread's THREAD_MAX rows, a new welcome's reset narrows the column a say-back's question widened,
# the stage's own starters ask nothing of a say-back, and the reasons are the feed's.
extends SceneTree

const ConvoStage := preload("res://scripts/convo_stage.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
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
	await _c_e1()
	await _c_e1b()
	# Wave E C-EI (playtest §3.5): a thread row from an earlier day says its day, today's only its time
	check(ConvoStage.row_stamp(219, 219, 144) == "12:30" and ConvoStage.row_stamp(86, 219, 144) == "Yesterday 14:20"
			and ConvoStage.row_stamp(86, 298, 144) == "Day 1 14:20" and ConvoStage.row_stamp(143, 144, 144) == "Yesterday 23:50",
			"row_stamp: %s / %s" % [ConvoStage.row_stamp(86, 219, 144), ConvoStage.row_stamp(86, 298, 144)])

	if bad.is_empty():
		print("convo: ok (the promises between you, the thread, the face, the chips the server offers, the stage opens and closes and never takes the keys,"
				+ " the starters and their keys, whom Enter opens on, a say-back's chips and question, the unheld tag,"
				+ " unheld turns keep the thread's rows, a reset narrows the column, no starter asks about a say-back)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func _c_e1() -> void:
	## Wave E C-E1 (Aorangi Wave D 02 §0 C5-C7, §2.2): say-back chips, and the unheld cue in the thread.
	var me := {"id": 1, "name": "Mimi Sasa"}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}
	var label_of := func(xs: Array) -> Array: return xs.map(func(x): return x["label"])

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

	# -- the say-back's chips: worded, still agree and decline; every other ask keeps Yes and No
	var q := "Do you mean you'll bring me 2 food by noon tomorrow?"
	var sb := [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 90, "question": q}]
	var sb_chips := ConvoStage.chips_for({"agree": [4], "decline": [4]}, [], sb, {}, 4, 1)
	check(sb_chips == [{"label": "Yes, that's it", "act": "agree"}, {"label": "No, not that", "act": "decline"}, {"label": "Suggest meeting", "act": "suggest"}],
			"a say-back's chips: %s" % [sb_chips])
	for act in ["ask_food", "ask_kin", "trade", "sell_to", "deal_quote", "buy_from"]:
		check(label_of.call(ConvoStage.chips_for({}, [], [{"from": 4, "action": act}], {}, 4, 1)).slice(0, 2) == ["Yes", "No"]
				and ConvoStage.asked_line([{"from": 4, "action": act, "question": q}], 4) == "", "a %s ask lost its plain Yes and No" % act)
	var both := [{"from": 4, "action": "ask_food"}, {"from": 4, "action": "sayback", "question": q}]
	check(label_of.call(ConvoStage.chips_for({}, [], both, {}, 4, 1)).slice(0, 2) == ["Yes", "No"] and ConvoStage.asked_line(both, 4) == "",
			"the chips didn't follow the first ask from them (the one a yes answers)")
	var others := [{"from": 5, "action": "sayback", "question": q}, {"from": 4, "action": "trade"}]
	check(label_of.call(ConvoStage.chips_for({}, [], others, {}, 4, 1)).slice(0, 2) == ["Yes", "No"]
			and label_of.call(ConvoStage.chips_for({}, [], others, {}, 5, 1)).slice(0, 2) == ["Yes, that's it", "No, not that"]
			and ConvoStage.asked_line(others, 4) == "" and ConvoStage.asked_line(others, 5) != "", "someone else's say-back worded Ari's chips")
	check(ConvoStage.chips_for({}, [], sb, {}, 4, 1, true, "", false).is_empty(), "words-only kept a say-back's chips")
	check(ConvoStage.chips_for({}, [], sb, {}, 5, 1) == [{"label": "Suggest meeting", "act": "suggest"}], "Ari's say-back gave Bo chips")
	# the question over them: Asked: “…”, whole while it fits; none on Engine 156 (no say-back), nor for an empty one
	check(ConvoStage.asked_line(sb, 4) == "Asked: \u201c%s\u201d" % q and ConvoStage.asked_line(sb, 4, 2000.0) == "Asked: \u201c%s\u201d" % q,
			"the question line: %s" % ConvoStage.asked_line(sb, 4))
	check(ConvoStage.asked_line([{"from": 4}], 4) == "" and ConvoStage.asked_line([], 4) == "", "a question line with no say-back")
	for blank in [{"question": ""}, {"question": "   \n "}, {}, {"question": null}, {"question": 7}]:
		var e := {"from": 4, "action": "sayback", "until": 90}
		e.merge(blank, true)
		check(ConvoStage.asked_line([e], 4) == "" and ConvoStage.asked_question([e], 4) == ""
				and label_of.call(ConvoStage.chips_for({}, [], [e], {}, 4, 1)).slice(0, 2) == ["Yes, that's it", "No, not that"],
				"an empty say-back: %s" % [e])
	check(ConvoStage.asked_question([{"from": 4, "action": "sayback", "question": "  Do you mean\nwe should   meet at the well?  "}], 4)
			== "Do you mean we should meet at the well?", "the question isn't one line")
	# a long one is cut between words, its … inside the closing quote, to two rows of the column, or ASKED_MAX characters
	var long_q := "Do you mean we should meet at the well by the old oak, at 14:00 tomorrow, and you'll bring me 2 food?"
	var sb_long := [{"from": 4, "action": "sayback", "question": long_q}]
	var cut := ConvoStage.asked_line(sb_long, 4)
	check(cut.begins_with("Asked: \u201cDo you mean") and cut.ends_with("\u2026\u201d") and cut.length() <= ConvoStage.ASKED_MAX
			and long_q.begins_with(cut.trim_prefix("Asked: \u201c").trim_suffix("\u2026\u201d")), "the long question, by characters: %s" % cut)
	for room in range(60, 420, 15):
		var at := ConvoStage.asked_line(sb_long, 4, float(room))
		var inner := at.trim_prefix("Asked: \u201c").trim_suffix("\u201d").trim_suffix("\u2026")
		check(at.begins_with("Asked: \u201c") and at.ends_with("\u201d") and long_q.begins_with(inner) and not ",\u2026" in at and drawable(at)
				and (at.ends_with("\u2026\u201d") or at == "Asked: \u201c%s\u201d" % long_q), "the long question at %d: %s" % [room, at])
		check(room < 90 or ConvoStage.wrap_rows(at, float(room), ConvoStage.ASKED_FS).size() <= ConvoStage.ASKED_LINES,
				"the long question takes more than two rows at %d: %s" % [room, ConvoStage.wrap_rows(at, float(room), ConvoStage.ASKED_FS)])
	check(ConvoStage.asked_line(sb_long, 4, 4000.0) == "Asked: \u201c%s\u201d" % long_q, "a wide column cut the question")
	check(ConvoStage.wrap_rows("one two three", 4000.0, 13) == ["one two three"] and ConvoStage.wrap_rows("", 100.0, 13).is_empty()
			and ConvoStage.wrap_rows("a b", 1.0, 13) == ["a", "b"], "wrap_rows")
	# the verbs column: as before without a say-back's question; with one, a quarter of the dock, 250 at most, never less
	for vp in [Vector2(1280, 800), Vector2(1024, 640), Vector2(800, 600), Vector2(640, 480)]:
		var dw: float = ConvoStage.dock_rect(vp).size.x
		var small: bool = vp.x < 720.0
		var plain: float = ConvoStage.verbs_width(dw, small)
		var wide: float = ConvoStage.verbs_width(dw, small, false, true)
		check(plain == (116.0 if small else 152.0) and wide >= plain and wide <= ConvoStage.ASKED_COL and ConvoStage.verbs_width(dw, small, true, true) == 36.0
				and (small or dw - wide - 132.0 - 56.0 - 68.0 >= 200.0), "the verbs column at %s: %s / %s" % [vp, plain, wide])
	check(ConvoStage.verbs_width(1036.8, false, false, true) == ConvoStage.ASKED_COL and ConvoStage.verbs_width(300.0, false, false, true) == 152.0,
			"the verbs column's bounds")
	# at the widths the stage gives it, a usual say-back's question reads whole on a wide screen
	var r1280 := ConvoStage.verbs_width(ConvoStage.dock_rect(Vector2(1280, 800)).size.x, false, false, true) - ConvoStage.ASKED_PAD
	check(ConvoStage.asked_line(sb, 4, r1280) == "Asked: \u201c%s\u201d" % q, "a usual question was cut at 1280: %s" % ConvoStage.asked_line(sb, 4, r1280))

	# -- on the stage (a 1280x800 screen): the cue comes in with its event; the say-back's question and chips, its
	# answer, its close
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
	# the say-back stands: its question, muted, over "Yes, that's it" and "No, not that"
	var q_plaza := "Do you mean you'll bring me 2 food by noon tomorrow at the plaza?"
	ctl.client.view = {"tick": 73, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 85, "question": q_plaza}]}
	stage._refresh()
	var head = stage._chips.get_child(0)
	check(head is Label and head.name == "Asked" and not (head is BaseButton), "no question over the say-back's chips: %s" % [head])
	if head is Label:
		var shown: String = head.text.replace("\n", " ")
		check(shown == ConvoStage.asked_line(ctl.client.view["asks"], 4, stage._asked_room()) and shown.begins_with("Asked: \u201cDo you mean you'll bring me 2 food")
				and shown.ends_with("\u201d") and head.text.split("\n").size() <= ConvoStage.ASKED_LINES, "the question over the chips: %s" % head.text)
		check(head.tooltip_text == q_plaza and head.get_theme_color("font_color") == Look.DOCK_MUTED and head.max_lines_visible == ConvoStage.ASKED_LINES,
				"the question's tooltip, colour or rows: %s" % head.tooltip_text)
	# the verbs column widens for the question (two rows of 152 hold only "Do you mean you'll…") and keeps to the dock
	check(stage._asked_wide and stage._right.custom_minimum_size.x > 152.0 and stage._right.custom_minimum_size.x <= ConvoStage.ASKED_COL
			and is_equal_approx(stage._asked_room(), stage._right.custom_minimum_size.x - ConvoStage.ASKED_PAD),
			"the verbs column while the question shows: %s, room %s" % [stage._right.custom_minimum_size, stage._asked_room()])
	await process_frame
	await process_frame
	var laid = stage._chips.get_node_or_null("Asked")  # laid out: inside its column, two rows, the dock on the screen
	check(laid is Label, "the question went in a frame")
	if laid is Label:
		var col: Rect2 = stage._right.get_global_rect()
		var hr: Rect2 = laid.get_global_rect()
		var dock: Rect2 = stage.get_global_rect()
		check(hr.size.x <= col.size.x + 0.5 and hr.position.x >= col.position.x - 0.5 and hr.end.x <= col.end.x + 0.5
				and laid.get_line_count() <= ConvoStage.ASKED_LINES and dock.end.x <= 1280.5 and dock.end.y <= 800.5 and dock.position.y >= 40.0,
				"the question ran out of its column or the dock off the screen: %s in %s, dock %s, %d rows" % [hr, col, dock, laid.get_line_count()])
	check(_texts(stage._chips).slice(1, 3) == ["Yes, that's it", "No, not that"], "the say-back's chips on the stage: %s" % [_texts(stage._chips)])
	check(_buttons(stage).all(func(b): return b.focus_mode == Control.FOCUS_NONE), "a say-back chip takes the keys")
	ctl.answered = []
	stage._chips.get_child(1).pressed.emit()
	stage._chips.get_child(2).pressed.emit()
	check(ctl.answered == [[true, 4], [false, 4]], "the say-back's chips didn't answer Ari: %s" % [ctl.answered])
	ctl.pending = {"id": "a1", "action": "agree", "target": 4}  # on its way: both wait for the ack
	stage._refresh()
	check(stage._chips.get_child(1).disabled and stage._chips.get_child(2).disabled and stage._chips.get_node_or_null("Asked") != null,
			"the say-back's chips stayed live while its answer was on its way")
	ctl.pending = {}
	stage._refresh()
	check(not stage._chips.get_child(1).disabled and not stage._chips.get_child(2).disabled, "the say-back's chips stayed off after the ack")
	# C7: its entry leaves view.asks (answered, timed out, or the two parted): the prompt goes on the next view
	ctl.client.view = {"tick": 74, "asleep": false, "offer": {}, "carried": [], "asks": [], "present": []}
	stage._process(0.016)
	check(stage._chips.get_node_or_null("Asked") == null and not _texts(stage._chips).has("Yes, that's it") and not _texts(stage._chips).has("No, not that")
			and not _texts(stage._chips).has("Yes"), "the say-back's prompt outlived its ask: %s" % [_texts(stage._chips)])
	check(not stage._asked_wide and stage._right.custom_minimum_size.x == 152.0, "the verbs column stayed wide: %s" % [stage._right.custom_minimum_size])
	# an empty question: the worded chips, and no quotes at all
	ctl.client.view = {"tick": 75, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "action": "sayback", "until": 90, "question": ""}]}
	stage._refresh()
	check(stage._chips.get_node_or_null("Asked") == null and _texts(stage._chips).slice(0, 2) == ["Yes, that's it", "No, not that"]
			and not _texts(stage._chips).any(func(t): return "Asked" in t or "\u201c" in t), "an empty say-back's prompt: %s" % [_texts(stage._chips)])
	# any other ask (and Engine 156's view, which has no say-back): Yes and No, nothing over them
	ctl.client.view = {"tick": 76, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "action": "ask_food", "until": 90, "says": "Spare some food?"}]}
	stage._refresh()
	check(stage._chips.get_node_or_null("Asked") == null and _texts(stage._chips).slice(0, 2) == ["Yes", "No"], "a plain ask's chips: %s" % [_texts(stage._chips)])
	# words-only: no chips, so no question over them either
	ctl.words_only = true
	ctl.client.view = {"tick": 77, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [], "asks": sb}
	stage._refresh()
	check(stage._chips.get_child_count() == 0, "words-only showed a say-back's question or chips: %d" % stage._chips.get_child_count())
	ctl.words_only = false
	stage.close()
	sv.free()


func _c_e1b() -> void:
	## Wave E C-E1b (Aorangi Wave D 02 §2.2), the polish on C-E1: the thread's rows are lines that show, so unheld turns
	## never crowd them out; a new welcome's reset narrows the verbs column a say-back's question widened; the stage's
	## own starters say nothing a standing say-back would take as its answer; the reasons are inhabit_ui.gd's, the feed's.
	var me := {"id": 1, "name": "Mimi Sasa"}
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi"}
	var label_of := func(xs: Array) -> Array: return xs.map(func(x): return x["label"])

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

	# -- a new welcome's reset: the column a say-back's question widened goes back to 152
	var q := "Do you mean you'll bring me 2 food by noon tomorrow?"
	var sb_view := {"tick": 81, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 90, "question": q}]}
	var plain_view := {"tick": 3, "asleep": false, "offer": {}, "carried": [], "asks": [], "present": []}  # the new welcome's
	ctl.client.seen_events = []
	ctl.client.view = sb_view
	stage._refresh()
	var wide: float = stage._right.custom_minimum_size.x
	check(stage._asked_wide and wide > 152.0 and stage._chips.get_node_or_null("Asked") != null, "the say-back didn't widen the column: %s" % wide)
	ctl.client.view = plain_view
	stage.reset()
	check(stage.is_open() and not stage._asked_wide and stage._right.custom_minimum_size.x == 152.0 and stage._chips.get_node_or_null("Asked") == null,
			"a new welcome left the verbs column at %s" % stage._right.custom_minimum_size.x)
	await process_frame
	await process_frame
	check(stage._right.size.x <= 152.5, "the verbs column laid out at %s after the reset" % stage._right.size.x)
	# a new welcome whose view still holds their say-back: wide again, with its question over its chips
	ctl.client.view = sb_view
	stage._refresh()
	stage.reset()
	check(stage._asked_wide and stage._right.custom_minimum_size.x == wide and stage._chips.get_node_or_null("Asked") != null,
			"a reset hid a say-back that still stands: %s" % stage._right.custom_minimum_size.x)
	# a reset before the new welcome's first view, with nothing to refresh: narrowed all the same
	ctl.client.view = {}
	stage.reset()
	check(not stage._asked_wide and stage._right.custom_minimum_size.x == 152.0, "a reset with no view left the column at %s" % stage._right.custom_minimum_size.x)
	# hidden, a reset has nothing to lay out, and the next open lays the column out narrow
	ctl.client.view = sb_view
	stage._refresh()
	stage.close()
	ctl.client.view = plain_view
	stage.reset()
	stage.open(4, false)
	check(not stage._asked_wide and stage._right.custom_minimum_size.x == 152.0, "a reset while hidden left the column at %s" % stage._right.custom_minimum_size.x)

	# -- the stage's own starters (no provider): their say-back standing, nothing asks about it (any line answers it)
	var sb_asks: Array = sb_view["asks"]
	var ds := ConvoStage.default_starters({}, sb_asks, {}, 4, 1)
	check(label_of.call(ds) == ["Check in", "What's new?"] and not ds.any(func(s): return "what you need" in str(s["text"])),
			"the default starters with a say-back: %s" % [ds])
	check(label_of.call(ConvoStage.default_starters({}, [{"from": 4, "action": "ask_food"}], {}, 4, 1)).has("Ask for details"),
			"a plain ask lost its default starter")
	ctl.client.view = sb_view
	stage._refresh()
	check(not stage.starters.is_empty() and not label_of.call(stage.starters).has("Ask for details") and _texts(stage._chips).has("Yes, that's it"),
			"the stage's starters with a say-back standing: %s" % [stage.starters])
	ctl.client.view = {"tick": 82, "asleep": false, "offer": {"agree": [4], "decline": [4]}, "carried": [], "present": [],
			"asks": [{"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 90}]}
	stage._refresh()
	check(label_of.call(stage.starters).has("Ask for details"), "a plain ask lost its starter on the stage: %s" % [stage.starters])
	stage.close()
	sv.free()


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true


func _texts(n: Node) -> Array:
	## The words on `n`'s own children, labels and buttons, in order.
	var out := []
	for c in n.get_children():
		if c is Label or c is Button:
			out.append(c.text)
	return out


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
