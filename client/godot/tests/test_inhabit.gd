# Headless, against a running live server started paused (python -m asiimov.live --paused):
#   godot --headless --path client/godot --script res://tests/test_inhabit.gd -- ws://127.0.0.1:8765/ AGENT [ticks]
# Bar 6 (plan/player-body-spec.md): one client inhabits villager AGENT, a god client steps the world. Every few
# ticks the inhabitant presses a button from its menu, which comes from the server's offer, and the test
# checks each applied act's receipt arrives in the inhabitant's own stream, citing the act event the ack
# named. It also checks the view's keys against the spec's whitelist, and that what it witnessed reads as words. Exits 1 on any failure or timeout.
extends SceneTree

const LiveClient := preload("res://scripts/live_client.gd")
const WorldModel := preload("res://scripts/world_model.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Plan := preload("res://scripts/plan_queue.gd")
const VIEW_KEYS := ["tick", "place", "route", "pos", "activity", "asleep", "hunger", "food", "coin", "plan",
		"recent", "present", "kin", "market_food", "occasion", "offer", "cooldown_until", "food_price", "intent", "asks", "seen",
		"tithe", "chest", "civic", "household", "standing", "food_sell"]

var god := LiveClient.new()
var me := LiveClient.new()
var want_ticks := 200
var seen := 0
var pressed := []       # intent ids sent
var buttons := 0
var started := 0
var done := false
var heard_n := 0        # `heard` messages: words spoken near the villager (readable-world E2/C3)


func _init() -> void:
	# Which buttons are left off: only the ones the engine can only refuse (sim.INSTANT_STEPS elsewhere,
	# ask_kin of non-family). Family elsewhere keeps the gifts, seek and avoid: a gift walks there.
	var elsewhere := {}
	var here_kin := {7: true}
	var here_other := {8: false}
	for c in [["give_food", 5, elsewhere, true], ["give_coin", 5, elsewhere, true], ["avoid", 5, elsewhere, true],
			["seek", 5, elsewhere, true], ["ask_food", 5, elsewhere, false], ["buy_from", 5, elsewhere, false],
			["steal", 5, elsewhere, false], ["ask_kin", 5, elsewhere, false], ["ask_kin", 7, here_kin, true],
			["ask_kin", 8, here_other, false], ["ask_food", 8, here_other, true], ["work", -1, elsewhere, true]]:
		if Words.shown({"action": c[0], "target": c[1]}, c[2]) != c[3]:
			printerr("button %s for %d shown should be %s" % [c[0], c[1], c[3]])
			quit(1)
			return
	# An ask waiting on the villager's answer (player-ask-1) reads as one, with the time left, and the
	# answer buttons are shown wherever the asker is.
	var waiting := Words.asks({"tick": 100, "asks": [{"from": 4, "name": "Ari", "action": "ask_food", "until": 104}]}, {}, 20.0)
	var said := Words.describe({"kind": "ask", "actor": 4, "origin": "rule", "data": {"action": "buy_from", "to": 3}},
			{"id": 3, "name": "Me"}, {4: "Ari"})
	var trade_wait := Words.asks({"tick": 100, "asks": [{"from": 5, "name": "Bo", "action": "trade", "what": "cloth", "price": 3, "until": 104}]}, {}, 20.0)
	var trade_said := Words.describe({"kind": "ask", "actor": 5, "origin": "rule", "data": {"action": "trade", "to": 3, "what": "cloth", "price": 3}},
			{"id": 3, "name": "Me"}, {5: "Bo"})
	if not ("Ari asked you for food" in waiting and "4 ticks" in waiting and "80s" in waiting) \
			or said != "Ari wanted to buy food from you. Give, or not now?" \
			or not ("Bo wants to buy 1 cloth from you for 3 coin" in trade_wait and "\nSell, or not now?" in trade_wait) \
			or trade_said != "Bo wants to buy 1 cloth from you for 3 coin. Sell, or not now?" \
			or not Words.shown({"action": "agree", "target": 4}, {}) or not Words.shown({"action": "decline", "target": 4}, {}):
		printerr("an ask doesn't read right: %s | %s | %s | %s" % [waiting, said, trade_wait, trade_said])
		quit(1)
		return
	# Someone setting off: up close you see what for; from afar (reach-1's sight) only where, and the line
	# has no hole where the purpose would be.
	var near_off := Words.describe({"kind": "activity", "actor": 4, "origin": "rule",
			"data": {"activity": "visit", "place": "plaza", "arrive": 61, "from": [0, 0]}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var far_off := Words.describe({"kind": "activity", "actor": 4, "origin": "rule",
			"data": {"place": "home_1", "arrive": 61, "from": [0, 0]}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if not near_off.begins_with("Ari heads off to ") or "  " in near_off or far_off != "Ari sets off for the home 1.":
		printerr("someone setting off doesn't read right: %s | %s" % [near_off, far_off])
		quit(1)
		return
	# The dry run's small faults (2026-11-26). A receipt names whom it was for with no brackets.
	var called := Words.describe({"kind": "receipt", "actor": 3, "origin": "rule", "tick": 50,
			"data": {"action": "hail", "ok": true, "why": "hailed", "to": 4}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var sought := Words.describe({"kind": "receipt", "actor": 3, "origin": "rule", "tick": 50,
			"data": {"action": "seek", "ok": false, "why": "time ran out", "to": 4}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if not called.begins_with("Done: call out to Ari, ") or not sought.begins_with("Didn't work: find Ari, ") or "(" in called + sought:
		printerr("a receipt doesn't name its villager plainly: %s | %s" % [called, sought])
		quit(1)
		return
	# Whoever stopped for you is named above everyone else, with how long they wait; beside you, they are tagged.
	var seen_far := {"tick": 60, "place": null, "route": null, "present": [], "offer": {"hail": [9]},
			"seen": [{"id": 4, "name": "Ari", "role": "guard", "pos": [3, 0]}, {"id": 9, "name": "Bo", "role": "farmer", "pos": [5, 0]}]}
	var far_wait := Words.here(seen_far, {}, {4: 63}, {4: "Ari"}, 144)
	var seen_near: Dictionary = seen_far.duplicate(true)
	seen_near["seen"][0]["reach"] = true
	var near_wait := Words.here(seen_near, {}, {4: 63}, {4: "Ari"}, 144)
	var gone_on := Words.here(seen_far, {}, {4: 60}, {4: "Ari"}, 144)
	# relay playtest (fault B): the line says which way they stand and how many steps, with the keys that walk
	# there, counted from where the body is drawn; within a tile (the engine's reach) it says you are beside them.
	var placed: Dictionary = seen_far.duplicate(true)
	placed["pos"] = [3, 4]  # the playtest's own case: the body four tiles south of the one who waited
	var north := Words.here(placed, {}, {4: 63}, {4: "Ari"}, 144)
	var walked := Words.here(placed, {}, {4: 63}, {4: "Ari"}, 144, Vector2i(6, -1))
	var beside := Words.here(placed, {}, {4: 63}, {4: "Ari"}, 144, Vector2i(4, 1))
	if not "Ari has stopped and waits for you until 10:30. They stand 4 steps north (W) of you: walk up to them." in north \
			or not "They stand 3 steps west (A) and 1 south (S) of you: walk up to them." in walked \
			or not "until 10:30. You are beside them now." in beside or "They stand" in beside \
			or Words.way([0, 0], [1, 0]) != "" or Words.way([0, 0], [-1, 1]) != "" or Words.way([2, 2], [2, 2]) != "" \
			or Words.way([0, 0], [2, 0]) != "2 steps east (D)" or Words.way([5, 5], [5, 3]) != "2 steps north (W)" \
			or Words.way([0, 0], [1, 7]) != "1 step east (D) and 7 south (S)" or Words.way(Vector2i(9, 0), [0, 1]) != "9 steps west (A) and 1 south (S)":
		printerr("the one who stopped for you isn't given a way to walk: %s | %s | %s | %s" % [north, walked, beside, Words.way([0, 0], [1, 7])])
		quit(1)
		return
	if not "Ari has stopped and waits for you until 10:30. Walk up to them." in far_wait \
			or Words.waiting(seen_far, {4: 63}) != [4] or Words.waiting(seen_near, {4: 63}) != [] \
			or not "Ari, guard (beside you, waiting for you)" in near_wait or "has stopped" in near_wait \
			or gone_on != "Someone is walking by. Press T to call out to them.":
		printerr("the one who stopped for you isn't pointed to: %s | %s | %s" % [far_wait, near_wait, gone_on])
		quit(1)
		return
	# "(has food)" means food to spare, where the server says (an older server's has_food still reads).
	var crowd := {"tick": 60, "place": "plaza", "route": null, "kin": [], "present": [
			{"id": 4, "name": "Ari", "role": "guard", "has_food": true, "spare": false},
			{"id": 5, "name": "Bo", "role": "farmer", "has_food": true, "spare": true},
			{"id": 6, "name": "Cy", "role": "trader", "has_food": true}]}
	var tags := Words.here(crowd, {})
	if tags != "Ari, guard\nBo, farmer (has food)\nCy, trader (has food)":
		printerr("(has food) doesn't mean food to spare: %s" % tags)
		quit(1)
		return
	# A "could not" on your mind is old news once a later act of yours went through; anything else stays.
	var stale := {"tick": 50, "place": "plaza", "route": null, "activity": "work", "asleep": false, "hunger": 100,
			"food": 1, "coin": 3, "occasion": {"why": "failed", "who": null, "text": "you could not offer (nothing to spare)"}}
	var asked_of: Dictionary = stale.duplicate(true)
	asked_of["occasion"] = {"why": "asked", "who": 4, "text": "Ari asked you for food"}
	if not "On your mind: you could not offer" in Words.status(stale, {"id": 3, "name": "Me"}, 144) \
			or "On your mind" in Words.status(stale, {"id": 3, "name": "Me"}, 144, true) \
			or not "On your mind: Ari asked you for food" in Words.status(asked_of, {"id": 3, "name": "Me"}, 144, true):
		printerr("a stale note on your mind isn't cleared, or a live one is")
		quit(1)
		return
	# hold-1: what the world does with the body you hold is said as the world's doing: its day taking it back
	# after a still hour, bedtime's walk home, and a meal with what it left. Your own go_to reads as before.
	var mine_ev := func(data: Dictionary, kind := "activity") -> String:
		return Words.describe({"kind": kind, "actor": 3, "origin": "rule", "tick": 50, "data": data}, {"id": 3, "name": "Me", "home": "home_2"}, {})
	var idle_off: String = mine_ev.call({"activity": "work", "place": "plaza", "arrive": 52, "from": [0, 0], "idle": true})
	var bed_off: String = mine_ev.call({"activity": "home", "place": "home_2", "arrive": 52, "from": [0, 0], "bedtime": true})
	var own_off: String = mine_ev.call({"activity": "work", "place": "plaza", "arrive": 52, "from": [0, 0]})
	var meal: String = mine_ev.call({}, "eat")
	# hold-2: the hand-back is its own line, said once wherever the body stands, with the time it truly stood (an
	# hour after a walk or any act, three after a go_to), and the day's first step no longer repeats it
	var back := "so your body is its own again. Do anything to take it back."
	if not "You've been still for an hour, %s" % back in mine_ev.call({"still": 6}, "handback") \
			or not "You've been still for 3 hours, %s" % back in mine_ev.call({"still": 18}, "handback") \
			or not "still for an hour and 10 minutes," in mine_ev.call({"still": 7}, "handback") \
			or not "still for 50 minutes," in mine_ev.call({"still": 5}, "handback") or "still for" in idle_off \
			or not "It's been 5 hours and 20 minutes since you last did anything, %s" % back in mine_ev.call({"still": 32}, "handback"):
		printerr("the hand-back doesn't read right: %s | %s" % [mine_ev.call({"still": 6}, "handback"), idle_off])
		quit(1)
		return
	# hold-2: every change to what you carry has one plain line for the pinned spot, in describe()'s own words and
	# without colours: a deal that went through, a gift, berries picked, a meal, pay, the chest. A refusal, a
	# deal that moved nothing, someone else's meal and a line said have none. A change no event told is said
	# from the view's own counts.
	var who_me := {"id": 3, "name": "Me", "home": "home_2"}
	var goods := func(kind: String, actor: int, data: Dictionary) -> String:
		return Words.goods_line({"kind": kind, "actor": actor, "origin": "rule", "tick": 50, "data": data}, who_me, {4: "Ari"})
	var took: String = goods.call("deal", 3, {"move": "offer", "from": 3, "to": 4, "gives": {"coin": 3}, "gets": {"food": 1}, "ok": true})
	var gave: String = goods.call("receipt", 3, {"action": "give_food", "ok": true, "why": "gave", "to": 4, "food": 1})
	var picked: String = goods.call("receipt", 3, {"action": "use", "ok": true, "why": "picked", "kind": "berries", "thing": 9, "food": 1})
	if took == "" or "[" in took or not "Ari" in took or gave != "You gave 1 food to Ari." \
			or not "1 more food" in picked or "[" in picked \
			or goods.call("eat", 3, {"left": 2}) != "You were hungry and ate 1 food. 2 left." \
			or goods.call("produce", 3, {"coin": 6}) != "You earn 6 coin for your work." \
			or goods.call("tithe", 3, {"coin": 1}) != "You pay 1 coin to the village chest." \
			or goods.call("receipt", 4, {"action": "give_food", "ok": true, "why": "gave", "to": 3, "food": 1}) == "" \
			or goods.call("deal", 3, {"move": "offer", "from": 3, "to": 4, "gives": {"food": 1}, "gets": {"coin": 5}, "ok": false, "why": "gone"}) != "" \
			or goods.call("receipt", 3, {"action": "buy_from", "ok": false, "why": "nothing to spare", "to": 4}) != "" \
			or goods.call("receipt", 3, {"action": "say", "ok": true, "why": "said", "to": 4}) != "" \
			or goods.call("eat", 4, {}) != "" or goods.call("produce", 4, {"coin": 6}) != "" \
			or goods.call("act", 3, {"action": "walk", "to": [3, 4]}) != "" \
			or goods.call("moved", 3, {"from": [3, 4], "pos": [3, 5], "place": null}) != "":
		printerr("a goods change doesn't get its one line: %s | %s | %s" % [took, gave, picked])
		quit(1)
		return
	if Words.goods_diff({"food": 2, "coin": 22, "things": 0}, {"food": 3, "coin": 19, "things": 2}) != "+1 food, \u22123 coin, +2 things" \
			or Words.goods_diff({"food": 2, "coin": 5, "things": 1}, {"food": 2, "coin": 5, "things": 1}) != "" \
			or Words.goods_diff({"food": 2, "coin": 5, "things": 1}, {"food": 2, "coin": 5, "things": 0}) != "\u22121 thing":
		printerr("a change in the view's counts doesn't read right")
		quit(1)
		return
	# hold-2: bedtime's refusal of a walk says what is happening, in the world's colour (ctl_inhabitant.gd says it once)
	var bed_no: String = mine_ev.call({"action": "walk", "ok": false, "why": "bedtime"}, "receipt")
	if not "It's bedtime: your body is heading home to sleep" in bed_no or "Didn't work" in bed_no:
		printerr("bedtime's refusal of a walk reads: %s" % bed_no)
		quit(1)
		return
	# hold-2: an answer spoken once you had walked out of reach comes without its words (the engine's `apart`
	# reply, scrubbed by the server), and reads as seen from too far to hear
	var unheard: String = Words.describe({"kind": "reply", "actor": 4, "origin": "rule", "tick": 50, "data": {"with": 3}},
			{"id": 3, "name": "Me", "home": "home_2"}, {4: "Ari"})
	if unheard != "Ari answers you, too far off to hear.":
		printerr("an answer from out of reach doesn't read right: %s" % unheard)
		quit(1)
		return
	if not "Your body goes on with its day: you head off to work at the plaza." in idle_off \
			or not "It's your bedtime, so your body heads home to sleep." in bed_off \
			or own_off != "You head off to work at the plaza." \
			or meal != "You were hungry and ate 1 food." or mine_ev.call({"left": 0}, "eat") != "You were hungry and ate 1 food. 0 left." \
			or mine_ev.call({"household": 5, "left": 2}, "eat") != "You eat from someone's food.":
		printerr("the body's own doings don't read right: %s | %s | %s | %s" % [idle_off, bed_off, own_off, meal])
		quit(1)
		return
	# Reasons as words (Steering, 2026-11-10): an act aimed at you carries what its villager said, quoted
	# under the line and above the yes and no; a bracket in a mind's words is text, never markup.
	var why := "I need food and my family [b]should[/b] support me"
	var w2 := Words.asks({"tick": 100, "asks": [{"from": 4, "name": "Ari", "action": "ask_kin", "until": 104, "says": why}]}, {}, 20.0)
	var g := Words.describe({"kind": "receipt", "actor": 4, "origin": "rule",
			"data": {"action": "give_food", "ok": true, "why": "gave", "to": 3, "says": "return the favour"}},
			{"id": 3, "name": "Me"}, {4: "Ari"})
	var plain := Words.describe({"kind": "meet", "actor": 4, "origin": "rule", "data": {"with": 3}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if not ("[i]\"I need food and my family [lb]b]should[lb]/b] support me\"[/i]\nGive, or not now? You have" in w2) \
			or not g.ends_with("\n    [i]\"return the favour\"[/i]") or "\"" in plain:
		printerr("a villager's words don't read right: %s | %s | %s" % [w2, g, plain])
		quit(1)
		return
	# An ask nobody answered says the villager's habits answered it; one the player answered doesn't.
	var rolled := Words.describe({"kind": "receipt", "actor": 4, "origin": "chance",
			"data": {"action": "ask_kin", "ok": true, "why": "kin gave food", "to": 3}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var pressed := Words.describe({"kind": "receipt", "actor": 4, "origin": "rule",
			"data": {"action": "ask_kin", "ok": true, "why": "kin gave food", "to": 3, "answered": 1}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if rolled != "Ari asked you for food: you didn't answer, so your habits did: you gave them food." \
			or pressed != "Ari asked you for food: you gave them food.":
		printerr("an answer doesn't read right: %s | %s" % [rolled, pressed])
		quit(1)
		return
	# C2: a gift to you is no ask: nothing of yours answered it, and you gave nothing (62's AI playtest read
	# "Ankade Sasa gave you food: you didn't answer, so your habits did: you gave them 1 food.")
	var gift := Words.describe({"kind": "receipt", "actor": 4, "origin": "rule",
			"data": {"action": "give_food", "food": 1, "ok": true, "why": "gave", "to": 3}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var coin := Words.describe({"kind": "receipt", "actor": 4, "origin": "rule",
			"data": {"action": "give_coin", "coin": 3, "ok": true, "why": "gave", "to": 3}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var sold := Words.describe({"kind": "receipt", "actor": 4, "origin": "chance",
			"data": {"action": "buy_from", "ok": true, "why": "sold", "to": 3}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if gift != "Ari gave you food." or coin != "Ari gave you 3 coin." \
			or sold != "Ari wanted to buy food from you: you didn't answer, so your habits did: you sold them 1 food.":
		printerr("a gift to you reads as an answer of yours: %s | %s | %s" % [gift, coin, sold])
		quit(1)
		return
	# Your own act's outcome reads by name, refusals included (readable-world C1), and a walk says when.
	var me3 := {"id": 3, "name": "Me", "home": "home_1"}
	var mine := func(d: Dictionary) -> String:
		return Words.describe({"kind": "receipt", "actor": 3, "origin": "rule", "tick": 50, "data": d}, me3, {4: "Ari"})
	var lines := [mine.call({"action": "ask_food", "ok": false, "why": "refused", "to": 4}),
			mine.call({"action": "ask_kin", "ok": false, "why": "kin has nothing to spare", "to": 4}),
			mine.call({"action": "ask_food", "ok": true, "why": "gave", "to": 4}),
			mine.call({"action": "steal", "ok": false, "why": "caught", "victim": 4}),
			mine.call({"action": "give_coin", "ok": true, "why": "gave", "to": 4, "coin": 3}),
			mine.call({"action": "go_to", "ok": true, "why": "heading there", "place": "woods", "arrive": 53}),
			mine.call({"action": "go_to", "ok": true, "why": "already here", "place": "home_1", "arrive": 50}),
			mine.call({"action": "go_to", "ok": true, "why": "arrived", "place": "woods"}),
			mine.call({"action": "ask_food", "ok": false, "why": "asleep"}),
			mine.call({"action": "steal", "ok": true, "why": "stolen", "victim": 4}),
			mine.call({"action": "give_coin", "ok": false, "why": "no coin to give", "to": 4})]
	var want := ["You asked Ari for food. Ari said no.", "You asked Ari for food. Ari had nothing to spare.",
			"You asked Ari for food. Ari gave you some.", "Ari caught you stealing.", "You gave 3 coin to Ari.",
			"You set off for the woods; you'll be there in about 30 minutes.", "You're already at your home, so you stay.",
			"", "Didn't work: ask for food, because you were asleep.", "You stole food from Ari and got away with it.",
			"Didn't work: give coin to Ari, because you have no coin to give."]
	if lines != want:
		printerr("your own outcomes don't read right:\n%s" % "\n".join(lines))
		quit(1)
		return
	# Words spoken near you (C3): quoted, named, markup-safe, and what's said to you in the ask colour.
	var h1 := Words.heard({"tick": 61, "kind": "talk", "to_player": false, "lines": [{"who": 4, "name": "Ari", "text": "Rain [b]soon[/b]?"},
			{"who": 5, "name": "Bo", "text": "Hope so."}]}, 144)
	var h2 := Words.heard({"tick": 61, "kind": "refusal", "to_player": true, "lines": [{"who": 4, "name": "Ari", "text": "Not today."}]}, 144)
	if not ("10:10" in h1 and "[b]Ari[/b]: \u201cRain [lb]b]soon[lb]/b]?\u201d" in h1 and "[b]Bo[/b]" in h1) \
			or not ("#f0c060" in h2 and "Not today." in h2) or "#f0c060" in h1:
		printerr("words said near you don't read right: %s | %s" % [h1, h2])
		quit(1)
		return
	# pt8: every line says whom it is to, and thinking aloud is set apart, in grey.
	var h3 := Words.heard({"tick": 61, "kind": "talk", "to_player": false, "lines": [
			{"who": 4, "name": "Ari", "text": "Morning.", "to": 5, "to_name": "Bo", "to_me": false},
			{"who": 5, "name": "Bo", "text": "Long day.", "to": "self", "to_name": null, "to_me": false},
			{"who": 4, "name": "Ari", "text": "You too?", "to": 3, "to_name": "Mimi", "to_me": true}]}, 144)
	if not ("[b]Ari[/b] to Bo: \u201cMorning.\u201d" in h3 and "[i]Bo, to themself: Long day.[/i]" in h3
			and "[b]Ari[/b] to you:" in h3):
		printerr("addressees don't read right: %s" % h3)
		quit(1)
		return
	# An arrow isn't in Godot 4.3's bundled font: it drew as a box on Web/Linux. The glyphs the scripts may use are
	# (tests/test_client_glyphs.py keeps the scripts to them).
	if "\u2192" in h3:
		printerr("an arrow is back in the words heard: %s" % h3)
		quit(1)
		return
	for c in "·…—–“”−’›×•":
		if not ThemeDB.fallback_font.has_char(c.unicode_at(0)):
			printerr("the fallback font lacks %s (U+%04X)" % [c, c.unicode_at(0)])
			quit(1)
			return
	# AI playtest 1: no ids in the player's mind line; a lost line says so; a market trip that bought ends a queued buy.
	var mind := Words.status({"tick": 50, "place": "plaza", "route": null, "activity": "work", "asleep": false, "hunger": 100,
			"food": 1, "coin": 3, "role": "guard", "occasion": {"text": "Bane Deka (#0) asked you for food"}}, {"id": 3, "name": "Me"}, 144)
	var lost := Words.describe({"kind": "receipt", "actor": 3, "origin": "rule", "tick": 50,
			"data": {"action": "say", "ok": false, "why": "target not here", "to": 4}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var trip := [{"kind": "receipt", "data": {"ok": true, "why": "bought", "action": "buy_food"}}]
	# pt11: an answer that walks off says so, before the player types to someone who's leaving.
	var off := Words.describe({"kind": "reply", "actor": 4, "origin": "rule", "tick": 50,
			"data": {"with": 3, "says": "Goodbye.", "next": "leave"}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	var stays := Words.describe({"kind": "reply", "actor": 4, "origin": "rule", "tick": 50,
			"data": {"with": 3, "says": "Sure.", "next": "stay"}}, {"id": 3, "name": "Me"}, {4: "Ari"})
	if not "Ari walks away." in off or "walks away" in stays or not "Ari has gone" in lost:
		printerr("pt11 words: %s | %s | %s" % [off, stays, lost])
		quit(1)
		return
	if "(#0)" in mind or not "Bane Deka asked you for food" in mind or not "didn't reach" in lost \
			or not Plan.bought(Plan.step("go_market"), trip) or Plan.bought(Plan.step("buy_food"), trip) \
			or Plan.bought(Plan.step("go_market"), [{"kind": "receipt", "data": {"ok": true, "why": "no stock"}}]):
		printerr("aipt1 words: %s | %s" % [mind, lost])
		quit(1)
		return
	me.heard.connect(func(m): heard_n += 1)
	var a := OS.get_cmdline_user_args()
	if a.size() > 2:
		want_ticks = int(a[2])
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
	if int(m["world"]["me"]["id"]) != me.agent or m["verbs"].keys() != ["act"]:
		_fail("welcome is not for villager %d in inhabitant scope: %s" % [me.agent, m["world"]["me"]])
	_check_view(m["view"])
	god.control("step")


func _on_tick(m: Dictionary) -> void:
	var v: Dictionary = m["view"]
	_check_view(v)
	var menu := LiveClient.menu(v)
	var want := 0
	for action in v["offer"]:
		want += maxi(1, v["offer"][action].size())
	if menu.size() != want:
		_fail("menu has %d buttons for an offer of %d" % [menu.size(), want])
	buttons += menu.size()
	seen += 1
	if not menu.is_empty() and seen % 3 == 0:
		var b: Dictionary = menu[(seen / 3) % menu.size()]
		var named := []  # JSON numbers arrive as floats
		for t in v["offer"].get(b["action"], []):
			named.append(int(t))
		if not v["offer"].has(b["action"]) or (b["target"] >= 0 and not b["target"] in named):
			_fail("button %s is not in the offer" % b)
		pressed.append(me.act(b["action"], b["target"]))
	if seen < want_ticks:
		god.control("step")


func _check_view(v: Dictionary) -> void:
	for k in v:
		if not k in VIEW_KEYS:
			_fail("view field %s is not in the spec's whitelist" % k)
	for p in v["present"]:  # space-1: each stands on a tile of the place it shares with the body
		var r = me.places[str(v["place"])]["rect"]
		if p["pos"][0] < r[0] or p["pos"][0] >= r[0] + r[2] or p["pos"][1] < r[1] or p["pos"][1] >= r[1] + r[3]:
			_fail("a present villager's pos %s is not in its place %s" % [p["pos"], v["place"]])
	for p in v["seen"]:  # and the only other positions are of those in sight across open ground
		# reach-1: a walker's tiles are told for the span of the tick it is in sight for (`track`), each within
		# sight of where the body is at that moment, which moves too if it is walking.
		var pts: Array = p.get("track", []).duplicate()
		if not p.has("track") or int(p["in"][0]) == 0:
			pts.append([0, p["pos"][0], p["pos"][1]])
		for q in pts:
			var mine := Vector2(v["pos"][0], v["pos"][1])
			if v["route"] != null:
				var an = me.places[str(v["route"]["to"])]["anchor"]
				mine = WorldModel.route_pos(v["route"], Vector2i(int(an[0]), int(an[1])), int(me.welcome["world"]["map"]["walk"]),
						float(v["tick"]) + float(q[0]) / 600.0 - 1.0).floor()
			if (v["place"] != null and p["place"] != null) or maxf(absf(q[1] - mine.x), absf(q[2] - mine.y)) > 6:
				_fail("a seen villager at %s (%s) is out of sight of %s (%s)" % [q, p["place"], mine, v["place"]])


func _process(_delta: float) -> bool:
	if done:
		return true
	god.poll()
	me.poll()
	if Time.get_ticks_msec() - started > 60000:
		_fail("timed out after %d ticks" % seen)
	if seen >= want_ticks and not done:
		var receipts := {}
		for e in me.seen_events:
			if e["kind"] == "receipt" and int(e["actor"]) == me.agent and not e["parents"].is_empty():
				receipts[int(e["parents"][0])] = e["data"]["why"]
		var applied := 0
		var receipted := 0
		for id in pressed:
			var ack: Dictionary = me.acks.get(id, {})
			if ack.get("status") == "applied":
				applied += 1
				receipted += int(receipts.has(int(ack["event"])))
			elif ack.get("status") == "rejected":
				_fail("act %s was rejected: %s" % [id, ack])
		if done:
			return true
		var names := {}  # every witnessed event reads as words, and every one of its own receipts says something
		var worded := 0
		for e in me.seen_events:
			var line := Words.describe(e, me.me, names)
			worded += int(line != "")
			if e["kind"] == "receipt" and int(e["actor"]) == me.agent and line == "" and not e["data"]["ok"]:
				_fail("a refused act has no words: %s" % e)
		if done:
			return true
		if worded == 0:
			_fail("no witnessed event read as words")
			return true
		if applied < 20 or receipted != applied or buttons == 0:  # an ack follows the tick that carries its receipt
			_fail("%d acts sent, %d applied, %d with receipts, %d buttons shown" % [pressed.size(), applied, receipted, buttons])
			return true
		if heard_n == 0:  # the runner's default narrator (a template with no model) speaks for what it witnessed
			_fail("heard nothing said near villager %d in %d ticks" % [me.agent, seen])
			return true
		print("inhabited villager %d for %d ticks: %d buttons shown, %d acts applied, %d with receipts, %d heard"
				% [me.agent, seen, buttons, applied, receipted, heard_n])
		done = true
		quit(0)
	return false


func _fail(why: String) -> void:
	if done:
		return
	printerr(why)
	done = true
	quit(1)
