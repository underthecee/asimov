# Headless, no server:  godot --headless --path client/godot --script res://tests/test_hold_menu.gd
# C1 and C3 (62's AI playtest, results/s16b/aipt-contract-2/read.md section C; Steering 2026-12-05 11:12Z): the list
# of what you can do doesn't move under the pointer, and a give goes only on a second press.
#  - C1: the tester reached for "ask for food" on Kaluan Vota; the server stopped offering it, "give a coin" slid into
#    its place and 3 coin went; 2 of 7 asks reached the wrong villager. While the pointer is on the list a row or a
#    button that went keeps its slot (greyed) and anything new goes to the end; off the list, the list closes up.
#  - C3: a give (food, coin, a thing handed over) is armed by the first press and sent by the second press of the
#    same give, to the same villager, within Words.CONFIRM_MS.
extends SceneTree

const Words := preload("res://scripts/inhabit_ui.gd")
const Keys := preload("res://scripts/walk_keys.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# C1, the playtest's case: Kaluan Vota's row loses its first three buttons as the pointer heads for one of them.
	var row := ["ask_food", "buy_from", "steal", "give_food", "give_coin", "go_to", "avoid", "offer"]
	var now := ["give_food", "give_coin", "go_to", "avoid", "offer"]
	var held := Keys.held(row, now, true)
	check(held == row, "a held row dropped or moved a slot: %s" % [held])
	check(held.find("give_coin") == row.find("give_coin"), "give coin moved under the pointer")
	check(Keys.held(row, now, false) == now, "off the list the row doesn't close up")
	# a button that comes back takes its old slot; a new one goes to the end, never in front
	check(Keys.held(held, ["ask_food", "give_food", "hail"], true) == row + ["hail"], "a new button went in front")
	check(Keys.held(["ask_food", "give_food"], ["hail", "give_food", "ask_food"], false) == ["ask_food", "give_food", "hail"],
			"off the list the order jumped")
	# the rows of people: Bane Deka leaves while the pointer is on the list, and Bata Luro arrives
	var people := [11, 12, 13]
	check(Keys.held(people, [12, 13, 14], true) == [11, 12, 13, 14], "a row moved when someone left under the pointer")
	check(Keys.held(people, [12, 13, 14], false) == [12, 13, 14], "a row of someone gone stayed off the list")
	check(Keys.held([], [5, 3], true) == [5, 3], "a first list isn't the server's order")

	# C3: a give is pressed twice
	var t0 := 100000
	check(Words.needs_confirm({}, "give_coin", 7, -1, t0), "a coin went on the first press")
	check(Words.needs_confirm({}, "give_food", 7, -1, t0), "food went on the first press")
	check(Words.needs_confirm({}, "hand", 7, 42, t0), "a thing was handed over on the first press")
	var armed := {"action": "give_coin", "target": 7, "thing": -1, "at": t0}
	check(not Words.needs_confirm(armed, "give_coin", 7, -1, t0 + 1500), "the second press didn't give")
	check(not Words.needs_confirm(armed, "give_coin", 7, -1, t0 + Words.CONFIRM_MS), "the second press at the edge didn't give")
	check(Words.needs_confirm(armed, "give_coin", 7, -1, t0 + Words.CONFIRM_MS + 1), "a press after the armed time gave")
	check(Words.needs_confirm(armed, "give_coin", 8, -1, t0 + 100), "a press on someone else's give gave")
	check(Words.needs_confirm(armed, "give_food", 7, -1, t0 + 100), "food went on a press armed for coin")
	check(Words.needs_confirm({"action": "hand", "target": 7, "thing": 42, "at": t0}, "hand", 7, 43, t0 + 100),
			"another thing was handed over on a press armed for the first")
	for act in ["ask_food", "buy_from", "go_to", "avoid", "hail", "agree", "decline", "steal"]:
		check(not Words.needs_confirm({}, act, 7, -1, t0), "%s waits for a second press" % act)
	# what the first press says
	var coin := Words.confirm_line("give_coin", Words.short_for("give_coin", 3), "Kaluan Vota", 3)
	check(coin == "Give Kaluan Vota 3 coin, a meal's price? Press \"give 3 coin\" again to give it.", coin)
	# C3 after 67's AI playtest: "give a coin" gave 3. The gift is a meal's price (Sim._gift_coin), so the button
	# names the count, and no word of the table says "a coin"
	check(Words.short_for("give_coin", 3) == "give 3 coin", "the coin button doesn't name its count: " + Words.short_for("give_coin", 3))
	check(Words.short_for("give_coin", 5) == "give 5 coin", "the coin button doesn't follow the price")
	check(Words.short_for("give_food", 3) == "give food" and Words.short_for("ask_food", 3) == "ask for food",
			"short_for changed another button")
	for table in [Words.ACTION, Words.SHORT, Words.DOING, Words.DOING_WHOM, Words.ASKING, Words.ASKED]:
		check(not str(table.get("give_coin", "")).contains("a coin"), "a word says one coin: " + str(table.get("give_coin", "")))
	var food := Words.confirm_line("give_food", "give food", "Kaluan Vota", 3)
	check(food == "Give Kaluan Vota 1 food? Press \"give food\" again to give it.", food)
	var gift := {"from": 4, "to": 3, "move": "asks_food", "ok": true, "food": 2}
	check("Ari gave you 2 food." in Words.deal_line(gift, 3, {4: "Ari"}), "the deal lost its count")
	gift.merge({"ok": false, "why": "short"}, true)
	check("no longer have enough" in Words.deal_line(gift, 3, {4: "Ari"}), "unworded gift refusal")
	var thing := Words.confirm_line("hand", "Hand the basket to Ari", "Ari Vota", 3)
	check(thing == "Hand the basket to Ari? Press it again to do it.", thing)
	check(Words.GIVES.all(func(a): return Words.SHORT.has(a) or a == "hand"), "a give has no button words")

	# Engine 147: dialogue_deal deals and deal_quote / sell_to standing asks format cleanly without corrupting "your".
	var dd_ok := {"from": 3, "to": 4, "move": "dialogue_deal", "gives": {"coin": 4}, "gets": {"wood": 2}, "ok": true}
	var dd_line := Words.deal_line(dd_ok, 3, {3: "You", 4: "Roel"})
	check("Roel" in dd_line and "4 coin" in dd_line and "2 wood" in dd_line, "dialogue_deal ok line: " + dd_line)
	var dd_bad := {"from": 3, "to": 4, "move": "dialogue_deal", "gives": {"coin": 4}, "gets": {"wood": 2}, "ok": false, "why": "nothing to spare"}
	var dd_bad_line := Words.deal_line(dd_bad, 3, {3: "You", 4: "Roel"})
	check("You said yes, but nothing changed hands" in dd_bad_line and "they have nothing to spare" in dd_bad_line, "dialogue_deal failed line: " + dd_bad_line)
	var dq_buy := {"action": "deal_quote", "gives": {"coin": 4}, "gets": {"tools": 1}}
	check(Words.ask_phrase(dq_buy) == "offered to sell you 1 tools for 4 coin" and Words.ask_verb(dq_buy) == "Buy", "deal_quote buy: " + Words.ask_phrase(dq_buy))
	var dq_sell := {"action": "deal_quote", "gives": {"wood": 2}, "gets": {"coin": 4}}
	check(Words.ask_phrase(dq_sell) == "offered to buy 2 wood from you for 4 coin" and Words.ask_verb(dq_sell) == "Sell", "deal_quote sell: " + Words.ask_phrase(dq_sell))
	var dq_swap := {"action": "deal_quote", "gives": {"wood": 2}, "gets": {"tools": 1}}
	var dq_swap_phrase := Words.ask_phrase(dq_swap)
	check(dq_swap_phrase == "offered to trade 1 tools with you for 2 wood" and Words.ask_verb(dq_swap) == "Trade", "deal_quote swap: " + dq_swap_phrase)
	check(not dq_swap_phrase.contains("your"), "deal_quote swap contains 'your': " + dq_swap_phrase)
	var st_ask := {"action": "sell_to", "price": 5, "paid": 2}
	check(Words.ask_phrase(st_ask) == "offered to sell you 1 food for 3 coin" and Words.ask_verb(st_ask) == "Buy", "sell_to paid: " + Words.ask_phrase(st_ask))

	if bad.is_empty():
		print("hold menu: ok")
		quit(0)
	else:
		for b in bad:
			printerr("FAIL: ", b)
		quit(1)
