# Headless, no server:  godot --headless --path client/godot --script res://tests/test_game.gd
# The clean view's rules (game_rules.gd; joon 2026-12-07): a typed line goes to whoever stands nearest among those
# who can hear, unless it speaks to someone by name; the chat takes the lines worth reading; E lists only what has
# no other way to be done.
extends SceneTree

const Game := preload("res://scripts/game_rules.gd")
const Look := preload("res://scripts/game_look.gd")
const OnboardCard := preload("res://scripts/onboard_card.gd")
const Keys := preload("res://scripts/walk_keys.gd")
const MapView := preload("res://scripts/map_view.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const LiveClient := preload("res://scripts/live_client.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota", 7: "Ari Deka", 9: "Dena Roelmi"}
	# who stands nearest: by tiles, ties to the lower id, and the last pick stays unless someone is clearly nearer
	var spots := {4: Vector2(3, 0), 5: Vector2(0, 2), 6: Vector2(0, -2)}
	check(Game.nearest(spots, Vector2.ZERO) == 5, "nearest isn't the nearer of two at one distance by id: %d" % Game.nearest(spots, Vector2.ZERO))
	check(Game.nearest(spots, Vector2.ZERO, 6) == 6, "the listener swapped with someone no nearer")
	check(Game.nearest(spots, Vector2.ZERO, 4) == 4, "the listener swapped for someone a tile nearer")
	check(Game.nearest(spots, Vector2(-2, 2), 4) == 5, "the listener stayed with someone much further off")
	check(Game.nearest(spots, Vector2.ZERO, 8) == 5, "a listener who left was kept")
	check(Game.nearest({}, Vector2.ZERO, 4) == -1, "nobody there, and someone was picked")

	# whom a line is for
	var hear := [4, 5, 6]
	var a := Game.aim("Good morning.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a plain line didn't go to the nearest: %s" % [a])
	a = Game.aim("Cal, do you have a moment?", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 6, "a line that names a hearer didn't go to them: %s" % [a])
	a = Game.aim("hey cal! over here", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 6, "a greeting and a name in small letters didn't reach them: %s" % [a])
	a = Game.aim("Is that you, Bo?", hear, [], names, 1, 4, -1)
	check(a["how"] == "say" and a["to"] == 5, "a name closing the line didn't reach them: %s" % [a])
	# two share a first name: the one who can hear is meant
	a = Game.aim("Ari, a word?", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 4, "of two of one name, the one out of earshot was picked: %s" % [a])
	# talk about someone is not talk to them: gossip goes to the nearest, though the one named stands by
	a = Game.aim("Cal stole my bread yesterday.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a line about someone went to them: %s" % [a])
	a = Game.aim("Tell Cal to come find me", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a message for someone went to them: %s" % [a])
	# named, and out of earshot: nobody else gets the line (62's and 67's AI playtests: lines to the wrong villager)
	a = Game.aim("Dena, are you there?", hear, [], names, 1, 5, -1)
	check(a["how"] == "" and "Dena Roelmi isn't close enough" in a["why"], "a line to someone out of earshot went on: %s" % [a])
	# named, walking by in sight: called out to
	a = Game.aim("Dena, wait!", hear, [9], names, 1, 5, 9)
	check(a["how"] == "hail" and a["to"] == 9, "someone walking by wasn't called to by name: %s" % [a])
	# nobody can hear: the nearest passer is called to, else nobody
	a = Game.aim("Hello there", [], [9], names, 1, -1, 9)
	check(a["how"] == "hail" and a["to"] == 9, "with nobody in earshot the passer wasn't called to: %s" % [a])
	a = Game.aim("Hello there", [], [], names, 1, -1, -1)
	check(a["how"] == "" and a["why"] == "Nobody is close enough to hear you.", "a line to nobody: %s" % [a])
	# your own name names nobody
	a = Game.aim("Mimi, that's me.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "the player's own name took the line: %s" % [a])
	# two in earshot share a first name (review of #163): the line goes to the nearer, the one ringed, whatever
	# their ids; a full name still picks its one; with neither the nearest of all, the nearer of the two
	var twins := {1: "Mimi Sasa", 14: "Riri Vota", 40: "Bo Deka", 89: "Riri Roelmi"}
	var at := {14: Vector2(10, 0), 40: Vector2(3, 0), 89: Vector2(1, 0)}
	a = Game.aim("Riri, could you spare some food?", [14, 40, 89], [], twins, 1, 89, -1, at, Vector2.ZERO)
	check(a["how"] == "say" and a["to"] == 89, "a shared first name didn't go to the nearest one: %s" % [a])
	a = Game.aim("Riri Vota, a word?", [14, 40, 89], [], twins, 1, 89, -1, at, Vector2.ZERO)
	check(a["to"] == 14, "a full name didn't pick its one: %s" % [a])
	at[89] = Vector2(6, 0)
	a = Game.aim("Riri, a word?", [14, 40, 89], [], twins, 1, 40, -1, at, Vector2.ZERO)
	check(a["to"] == 89, "of two named, neither the nearest of all, the farther one got the line: %s" % [a])
	a = Game.aim("Riri, wait!", [40], [14, 89], twins, 1, 40, 14, at, Vector2.ZERO)
	check(a["how"] == "hail" and a["to"] == 14, "of two named passers the one already nearest wasn't called: %s" % [a])
	check(Game.aim_label({"how": "say", "to": 6}, names) == "To Cal Vota:", "the chat line doesn't say whom it is for")
	check(Game.aim_label({"how": "hail", "to": 9}, names) == "Call out to Dena Roelmi:", "the chat line doesn't say it calls out")
	check(Game.aim_label({"how": "", "to": -1}, names) == "Nobody hears:", "the chat line doesn't say nobody hears")

	# what the chat shows
	var ev := func(kind: String, actor: int, data: Dictionary) -> Dictionary: return {"kind": kind, "actor": actor, "data": data}
	for k in ["said", "reply", "voiced", "deal", "contract", "kept", "breach", "came", "handback", "halt"]:
		check(Game.in_chat(ev.call(k, 4, {}), 1), "%s isn't in the chat" % k)
	for k in ["wake", "arrive", "eat", "talk", "sell", "sleep", "moved", "meet", "plan_receipt"]:
		check(not Game.in_chat(ev.call(k, 4, {}), 1), "%s is in the chat" % k)
	check(not Game.in_chat(ev.call("activity", 4, {"activity": "work"}), 1), "someone going to work is in the chat")
	check(not Game.in_chat(ev.call("activity", 1, {"activity": "work"}), 1), "your own walk to work is in the chat")
	check(Game.in_chat(ev.call("activity", 1, {"activity": "home", "bedtime": true}), 1), "bedtime taking your body isn't said")
	check(Game.in_chat(ev.call("activity", 1, {"activity": "work", "idle": true}), 1), "your body going on with its day isn't said")
	check(Game.in_chat(ev.call("receipt", 1, {"action": "say", "ok": false, "why": "target asleep"}), 1), "a line that failed isn't said")
	check(not Game.in_chat(ev.call("receipt", 1, {"action": "say", "ok": true, "why": "said"}), 1), "a line that went through is said twice")
	check(Game.in_chat(ev.call("receipt", 4, {"action": "give_food", "ok": true, "why": "gave", "to": 1}), 1), "a gift to you isn't said")

	# your own lines and what names you are always in the chat; other people's talk only from close by
	check(Game.yours(ev.call("said", 1, {"with": 4}), 1) and Game.yours(ev.call("reply", 4, {"with": 1}), 1)
			and Game.yours(ev.call("contract", 4, {"parties": [4, 1]}), 1) and Game.yours(ev.call("deal", 4, {"from": 4, "to": 1.0}), 1),
			"an event of yours isn't yours")
	check(Game.yours({"kind": "fire", "actor": null, "data": {"family": 3}}, 1), "a fire isn't everyone's")
	check(not Game.yours(ev.call("voiced", 4, {"to": 5}), 1) and not Game.yours(ev.call("moved", 4, {"to": [1, 2]}), 1),
			"someone else's talk is yours")
	var talk := [{"who": 4, "to": 5, "text": "Hello."}, {"who": 5, "to": 4, "text": "Not bad."}]
	check(Game.overheard(talk, {4: Vector2(3, 0), 5: Vector2(9, 0)}, Vector2.ZERO, 1), "talk three tiles off isn't overheard")
	check(not Game.overheard(talk, {4: Vector2(8, 0), 5: Vector2(9, 0)}, Vector2.ZERO, 1), "talk across the plaza fills the chat")
	check(not Game.overheard(talk, {}, Vector2.ZERO, 1), "talk by people out of sight fills the chat")
	check(Game.overheard([{"who": 4, "to": 1.0, "text": "You there."}], {4: Vector2(9, 0)}, Vector2.ZERO, 1), "a line to you isn't in the chat")
	check(not Game.overheard([{"who": 4, "to": "self", "text": "Hm."}], {4: Vector2(9, 0)}, Vector2.ZERO, 1), "someone far off thinking aloud is in the chat")

	# E: only handing over, things, and the acts with no other way; never asking or taking
	var view := {"present": [{"id": 4, "name": "Ari Kaor", "kin": false}], "kin": [], "seen": [], "food_price": 3, "things": [],
			"carried": [], "offer": {"ask_food": [4], "buy_from": [4], "steal": [4], "give_food": [4], "give_coin": [4],
			"seek": [4], "avoid": [4], "offer": [4], "settle": [4], "buy_food": [], "go_market": [], "work": [], "home": [],
			"rest": [], "socialize": []}}
	var acts := Game.items(view, 4, names).map(func(x): return x["action"])
	check(acts == ["give_food", "give_coin", "settle", "buy_food", "work"], "the E list holds %s" % [acts])
	var labels := Game.items(view, 4, names).map(func(x): return x["label"])
	check(labels.has("Give Ari Kaor 3 coin"), "give coin doesn't name the count it gives: %s" % [labels])
	check(Game.items(view, -1, names).map(func(x): return x["action"]) == ["buy_food", "work"], "with nobody near, E lists a person's acts")
	check(Game.items(view, 9, names).map(func(x): return x["action"]) == ["buy_food", "work"], "E lists acts on someone who isn't here")

	# "Offer a deal": on the E list for whoever a line would go to, where the server lets you trade with them
	acts = Game.items(view, 4, names, 4).map(func(x): return x["action"])
	check(acts == ["give_food", "give_coin", "settle", "offer", "buy_food", "work"], "with a deal the E list holds %s" % [acts])
	check(Game.items(view, 4, names, 4)[3]["label"] == "Offer Ari Kaor a deal", "the deal's entry doesn't name them")
	check(not Game.items(view, 4, names, 9).map(func(x): return x["action"]).has("offer"), "a deal is offered to someone the server doesn't list")
	# Wave B (03 §2.2): at the plaza's chest the notice board joins the place's picks: after a person's, ahead of the
	# rest (so it keeps to the list's nine), once
	var boarded := Game.with_board(Game.items(view, 4, names, 4))
	check(boarded.map(func(x): return x["action"]) == ["give_food", "give_coin", "settle", "offer", "notice_board", "buy_food", "work"]
			and boarded[4]["label"] == "Read the notice board" and int(boarded[4]["target"]) == -1, "the board on the E list: %s" % [boarded.map(func(x): return x["action"])])
	check(Game.with_board(boarded) == boarded, "the board twice on the E list")
	check(Game.with_board([]).map(func(x): return x["action"]) == ["notice_board"]
			and Game.with_board(Game.items(view, -1, names)).map(func(x): return x["action"]) == ["notice_board", "buy_food", "work"],
			"the board with nobody near: %s" % [Game.with_board(Game.items(view, -1, names)).map(func(x): return x["action"])])
	var full := []
	for i in 9:
		full.append({"label": "Give %d" % i, "action": "give_food", "target": 4} if i < 5 else {"label": "Do %d" % i, "action": "work", "target": -1})
	var full_b := Game.with_board(full)
	check(full_b.size() == 9 and full_b[5]["action"] == "notice_board" and full_b[8]["label"] == "Do 7", "the board on a full list: %s" % [full_b.map(func(x): return x["label"])])
	check(Game.with_board(full.slice(0, 5)).map(func(x): return x["action"])[-1] == "notice_board", "the board after a person's picks only")
	# the terms, a pick at a time. No promises held: buy and sell only, hand to hand, and no time to pick
	var dv := {"tick": 60, "food": 2, "coin": 7, "food_price": 3}
	var dm := Game.deal_menu({"to": 4}, dv, false, "Ari Kaor")
	check(dm["head"] == "A deal with Ari Kaor" and dm["items"].map(func(x): return x["set"]["shape"]) == ["buy", "sell"], "the shapes without promises: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "buy"}, dv, false, "Ari Kaor")
	check(dm["head"] == "How much food do you want?" and dm["items"].size() == 9 and dm["items"][1]["set"] == {"a": 2}, "buying skips the time without promises: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "buy", "a": 2}, dv, false, "Ari Kaor")
	var picks: Array = dm["items"].map(func(x): return x["set"]["b"])
	check(picks == [3, 5, 6], "2 food at 3 coin each with 7 coin in hand offers %s" % [picks])
	check(dm["items"][2]["label"] == "6 coin  (the market's price)", "the market's price isn't marked: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "buy", "a": 2, "b": 5}, dv, false, "Ari Kaor")
	check(dm["head"] == "Offer Ari Kaor 5 coin for 2 food." and dm["items"].size() == 1 and dm["items"][0].has("send"), "the last pick: %s" % [dm])
	check(Game.deal_act(dm["items"][0]["send"]) == [{"coin": 5}, {"food": 2}, null], "buying sends %s" % [Game.deal_act(dm["items"][0]["send"])])
	dm = Game.deal_menu({"to": 4, "shape": "sell"}, dv, false, "Ari Kaor")
	check(dm["items"].size() == 2, "you sell more food than the 2 you hold: %s" % [dm["items"]])
	check(Game.deal_act({"shape": "sell", "due": 0, "a": 2, "b": 6}) == [{"food": 2}, {"coin": 6}, null], "selling sends the wrong sides")
	dm = Game.deal_menu({"to": 4, "shape": "sell"}, {"tick": 60, "food": 0, "coin": 7, "food_price": 3}, false, "Ari Kaor")
	check(dm["items"].is_empty() and dm["note"] == "You have no food to sell.", "selling with no food: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "buy"}, {"tick": 60, "food": 0, "coin": 0, "food_price": 3}, false, "Ari Kaor")
	check(dm["items"].is_empty() and dm["note"] == "You have no coin to pay with now.", "buying now with no coin: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "buy", "a": 1}, {"tick": 60, "food": 0, "coin": 1, "food_price": 3}, false, "Ari Kaor")
	check(dm["items"].map(func(x): return x["set"]["b"]) == [1], "one coin in hand can't be offered: %s" % [dm["items"]])
	# where promises are held: your side now, by dusk today or by dusk tomorrow; a loan only there
	check(Game.deal_dues(60, true) == [108, 252] and Game.deal_dues(60, false) == [], "the dusks at 10:00: %s" % [Game.deal_dues(60, true)])
	check(Game.deal_dues(103, true) == [252], "a dusk under an hour off can still be promised: %s" % [Game.deal_dues(103, true)])
	dm = Game.deal_menu({"to": 4}, dv, true, "Ari Kaor")
	check(dm["items"].map(func(x): return x["set"]["shape"]) == ["buy", "sell", "loan"], "the shapes with promises: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "buy"}, dv, true, "Ari Kaor")
	check(dm["items"].map(func(x): return x["label"]) == ["Now, hand to hand", "Pay by dusk today", "Pay by dusk tomorrow"], "when a buyer pays: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "loan"}, dv, true, "Ari Kaor")
	check(dm["items"].map(func(x): return x["set"]["due"]) == [108, 252], "a loan is paid back at once: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "buy", "due": 108, "a": 9}, {"tick": 60, "food": 0, "coin": 0, "food_price": 3}, true, "Ari Kaor")
	check(dm["items"].map(func(x): return x["set"]["b"]) == [14, 21, 27], "coin promised for 9 food, 30 at most: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "sell", "due": 252}, dv, true, "Ari Kaor")
	check(dm["items"].size() == 3, "food promised for later, 3 at most: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "loan", "due": 108, "a": 20}, dv, true, "Ari Kaor")
	check(dm["items"].map(func(x): return x["set"]["b"]) == [20, 25, 30] and dm["items"][0]["label"] == "20 coin  (the same back)", "paying back 20: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "buy", "due": 108, "a": 2, "b": 6}, dv, true, "Ari Kaor")
	check(dm["head"] == "Offer Ari Kaor 6 coin by dusk today for 2 food now.", "a buy paid later reads: %s" % [dm["head"]])
	check(Game.deal_act(dm["items"][0]["send"]) == [{}, {"food": 2}, {"give": {"coin": 6}, "want": {}, "due": 108}], "a buy paid later sends %s" % [Game.deal_act(dm["items"][0]["send"])])
	check(Game.deal_act({"shape": "sell", "due": 252, "a": 2, "b": 6}) == [{}, {"coin": 6}, {"give": {"food": 2}, "want": {}, "due": 252}], "food brought later sends the wrong sides")
	check(Game.deal_act({"shape": "loan", "due": 108, "a": 10, "b": 13}) == [{}, {"coin": 10}, {"give": {"coin": 13}, "want": {}, "due": 108}], "a loan sends the wrong sides")
	check(Game.deal_sofar({"shape": "buy", "a": 2}, 108, "Ari Kaor", 60) == "Buying 2 food from Ari Kaor, paying by dusk today", "what is picked so far reads: %s" % Game.deal_sofar({"shape": "buy", "a": 2}, 108, "Ari Kaor", 60))
	check(Game.deal_menu({"to": 4, "shape": "loan", "due": 252, "a": 10}, dv, true, "Ari Kaor")["sofar"] == "Borrowing 10 coin from Ari Kaor, paid back by dusk tomorrow", "a loan so far reads wrongly")
	check(Game.deal_menu({"to": 4, "shape": "sell"}, dv, false, "Ari Kaor")["sofar"] == "Selling food to Ari Kaor", "a sale so far reads wrongly")
	# a dusk that came too near while the terms were picked is asked again; Backspace forgets the last pick
	dm = Game.deal_menu({"to": 4, "shape": "buy", "due": 108, "a": 2}, {"tick": 104, "food": 2, "coin": 7, "food_price": 3}, true, "Ari Kaor")
	check(dm["head"] == "When do you hand yours over?" and dm["items"].size() == 2, "a lapsed dusk isn't picked again: %s" % [dm])
	# "Offer it" held across that lapse isn't sent as it was (review of #172): the whole deal is judged again
	var whole := {"to": 4, "shape": "buy", "due": 108, "a": 2, "b": 6}
	var soon := {"tick": 104, "food": 2, "coin": 7, "food_price": 3}
	check(Game.deal_ready(whole, {"tick": 101, "food": 2, "coin": 7, "food_price": 3}, true, "Ari Kaor"), "a deal due at dusk, 7 ticks off, can't be sent")
	check(not Game.deal_ready(whole, soon, true, "Ari Kaor") and Game.deal_lapsed(whole, 104, true), "a deal whose dusk is 4 ticks off is still sent")
	check(not Game.deal_ready(whole, {"tick": 110, "food": 2, "coin": 7, "food_price": 3}, true, "Ari Kaor"), "a deal due at a dusk already past is still sent")
	check(Game.deal_ready({"to": 4, "shape": "buy", "due": 0, "a": 2, "b": 6}, soon, true, "Ari Kaor") and not Game.deal_lapsed({"due": 0}, 104, true), "a deal hand to hand lapses with the dusk")
	check(Game.deal_ready({"to": 4, "shape": "buy", "due": 252, "a": 2, "b": 6}, soon, true, "Ari Kaor"), "tomorrow's dusk lapses with today's")
	check(not Game.deal_ready({"to": 4, "shape": "buy", "a": 2, "b": 6}, soon, true, "Ari Kaor"), "a deal with no time picked is sent")
	check(not Game.deal_ready(whole, {"tick": 60, "food": 2, "coin": 7, "food_price": 3}, false, "Ari Kaor"), "a promise is sent to a world that holds none")
	var dd := {"to": 4, "shape": "buy", "a": 2, "b": 6}
	check(Game.deal_back(dd) and dd == {"to": 4, "shape": "buy", "a": 2} and Game.deal_back(dd) and Game.deal_back(dd) and dd == {"to": 4} and not Game.deal_back(dd), "Backspace walks back wrongly: %s" % [dd])

	# economy-1: a world without goods lists and deals as before, whatever table is in play
	var gtab = GoodsTable.from_welcome({"world": {"goods": [{"id": "wood", "label": "wood", "plural": "wood", "price": 1, "maker_role": "farmer", "use": "work", "user_roles": ["crafter"]},
			{"id": "tools", "label": "tool", "plural": "tools", "price": 1, "maker_role": "crafter", "use": "work", "user_roles": ["farmer"]},
			{"id": "remedy", "label": "remedy", "plural": "remedies", "price": 3, "maker_role": "healer", "use": "sick", "user_roles": ["farmer"]}]}})
	var plain_e := JSON.stringify(Game.items(view, 4, names, 4))
	var plain_d := JSON.stringify([Game.deal_menu({"to": 4}, dv, true, "Ari Kaor"), Game.deal_menu({"to": 4, "shape": "buy", "a": 2}, dv, false, "Ari Kaor")])
	GoodsTable.use(gtab)
	check(JSON.stringify(Game.items(view, 4, names, 4)) == plain_e and JSON.stringify(Game.items(view, 4, names, 4, {4: "crafter"}, gtab)) == plain_e,
			"a table in play changed a world without goods' E list")
	check(JSON.stringify([Game.deal_menu({"to": 4}, dv, true, "Ari Kaor"), Game.deal_menu({"to": 4, "shape": "buy", "a": 2}, dv, false, "Ari Kaor")]) == plain_d,
			"a table in play changed a world without goods' deal")
	GoodsTable.use(null)
	# the goods E list: buy from the maker beside you at today's price, take a remedy, the stall at the market
	var gv := view.duplicate(true)
	gv["present"] = [{"id": 4, "name": "Ari Kaor", "kin": false, "role": "crafter"}, {"id": 5, "name": "Bo Lumi", "kin": false, "role": "guard"}]
	gv.merge({"goods": {"wood": 2, "tools": 0, "remedy": 1}, "prices": {"wood": 1, "tools": 2, "remedy": 3}, "stall": {"wood": 4, "tools": 0, "remedy": 1}, "sick": 1}, true)
	gv["offer"].merge({"buy_good": [4, 5], "take_remedy": [], "buy_at_stall": ["wood"], "sell_at_stall": ["wood"]}, true)
	for th in range(8):  # things enough to fill the list: the goods rows come before them
		gv["things"].append({"id": 20 + th, "kind": "flower", "pos": [0, 0], "beside": true})
	var ge := Game.items(gv, 4, names, 4, {4: "crafter", 5: "guard"}, gtab)
	var gl: Array = ge.map(func(x): return x["label"])
	check(gl.has("Buy 1 tool from Ari Kaor · 2 coin") and gl.has("Take a remedy (1 day left)") and gl.has("Goods stall: buy or sell"), "the goods E list: %s" % [gl])
	check(ge.size() <= 9 and ge.filter(func(x): return x["action"] == "stall")[0]["target"] == -1, "the stall fell off the E list: %s" % [gl])
	check(Game.items(gv, 4, names, 4, {}, gtab).map(func(x): return x["label"]).has("Buy 1 tool from Ari Kaor · 2 coin"), "the maker's trade from the view")
	check(Game.items(gv, 5, names, -1, {5: "guard"}, gtab).map(func(x): return x["label"]).has("Buy goods from Bo Lumi"), "a maker of nothing")
	gv["sick"] = 2
	check(Game.items(gv, -1, names, -1, {}, gtab).map(func(x): return x["label"]).has("Take a remedy (2 days left)"), "days left")
	# a goods deal: the good, how many, the coin, hand to hand; selling needs one in hand
	var gd := {"tick": 60, "food": 2, "coin": 7, "food_price": 3, "goods": {"wood": 2, "tools": 0, "remedy": 0}, "prices": {"wood": 1, "tools": 2, "remedy": 3}}
	dm = Game.deal_menu({"to": 4}, gd, false, "Ari Kaor", gtab)
	check(dm["items"].map(func(x): return x["set"]["shape"]) == ["buy", "sell", "goods_buy", "goods_sell"] and dm["items"][2]["label"] == "Buy goods from Ari Kaor"
			and dm["items"][3]["label"] == "Sell goods to Ari Kaor", "the goods shapes: %s" % [dm["items"]])
	gd["goods"]["wood"] = 0
	check(Game.deal_menu({"to": 4}, gd, false, "Ari Kaor", gtab)["items"].map(func(x): return x["set"]["shape"]) == ["buy", "sell", "goods_buy"], "selling goods with none in hand")
	gd["goods"]["wood"] = 2
	dm = Game.deal_menu({"to": 4, "shape": "goods_buy"}, gd, false, "Ari Kaor", gtab)
	check(dm["head"] == "Which good?" and dm["items"].map(func(x): return x["set"]["g"]) == ["wood", "tools", "remedy"] and dm["items"][1]["label"] == "tools  (2 coin each)", "which good: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "goods_sell"}, gd, false, "Ari Kaor", gtab)
	check(dm["items"].map(func(x): return x["set"]["g"]) == ["wood"], "which good to sell: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "goods_sell", "g": "wood"}, gd, false, "Ari Kaor", gtab)
	check(dm["items"].size() == 2 and dm["head"] == "How many wood do you sell?", "how many to sell: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "goods_buy", "g": "tools"}, gd, false, "Ari Kaor", gtab)
	check(dm["items"].size() == 9 and dm["items"][0]["label"] == "1 tool" and dm["sofar"] == "Buying tools from Ari Kaor", "how many to buy: %s" % [dm])
	dm = Game.deal_menu({"to": 4, "shape": "goods_buy", "g": "tools", "a": 2}, gd, false, "Ari Kaor", gtab)
	check(dm["items"].map(func(x): return x["set"]["b"]) == [2, 3, 4, 5, 6] and dm["items"][2]["label"] == "4 coin  (today's price)", "the coin for 2 tools: %s" % [dm["items"]])
	dm = Game.deal_menu({"to": 4, "shape": "goods_buy", "g": "tools", "a": 2, "b": 4}, gd, false, "Ari Kaor", gtab)
	var gsend: Dictionary = dm["items"][0]["send"]
	check(gsend["due"] == 0 and Game.deal_act(gsend) == [{"coin": 4}, {"tools": 2}, null], "a goods buy sends %s" % [Game.deal_act(gsend)])
	GoodsTable.use(gtab)
	check(dm["head"] == "Offer Ari Kaor 4 coin for 2 tools." and Game.deal_ready(gsend, gd, true, "Ari Kaor", gtab), "the goods deal's line: %s" % dm["head"])
	GoodsTable.use(null)
	check(Game.deal_act({"shape": "goods_sell", "g": "wood", "a": 1, "b": 2, "due": 0}) == [{"wood": 1}, {"coin": 2}, null], "a goods sale's sides")
	var gb := {"to": 4, "shape": "goods_buy", "g": "tools", "a": 2, "b": 4}
	check(Game.deal_back(gb) and Game.deal_back(gb) and gb == {"to": 4, "shape": "goods_buy", "g": "tools"} and Game.deal_back(gb) and gb == {"to": 4, "shape": "goods_buy"}, "Backspace in a goods deal: %s" % [gb])
	check(Game.deal_menu({"to": 4, "shape": "goods_buy"}, dv, false, "Ari Kaor", gtab)["items"].is_empty(), "a goods deal in a view without goods")

	# the status line and the ask waiting on you
	var me := {"id": 1, "name": "Mimi Sasa", "home": "home3"}
	var st := Game.status({"tick": 60, "food": 2, "coin": 17, "hunger": 170, "asleep": false, "route": null}, me, 144)
	check(st == ["Mimi Sasa  ·  Day 1, 10:00", "2 food  ·  17 coin"], "the status line reads %s" % [st])
	st = Game.status({"tick": 60, "food": 0, "coin": 1, "hunger": 800, "asleep": true, "route": null,
			"carried": [{"id": 3, "kind": "flower"}]}, me, 144)
	check(st.size() == 3 and "holding" in st[1] and st[2] == "Asleep.", "the status line of a hungry sleeper reads %s" % [st])
	var ask := Game.ask_prompt({"asks": [{"from": 5, "name": "Bo Lumi", "action": "ask_food", "until": 70, "says": null},
			{"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 64, "says": "I've had nothing today."}]})
	check(ask.get("from") == 4 and "Ari Kaor asked you for food." in ask["text"] and "Y: give   N: not now" in ask["text"]
			and "nothing today" in ask["text"], "the ask waiting on you reads %s" % [ask])
	var trade_ask := Game.ask_prompt({"asks": [{"from": 6, "name": "Cor Deka", "action": "trade", "what": "cloth", "price": 3, "until": 65, "says": "Need cloth today."}]})
	check(trade_ask.get("from") == 6 and "Cor Deka wants to buy 1 cloth from you for 3 coin." in trade_ask["text"]
			and "Y: sell   N: not now" in trade_ask["text"], "trade ask prompt reads %s" % [trade_ask])
	check(Game.ask_prompt({"asks": []}).is_empty(), "an ask with nobody asking")
	check(ask.get("line") == "Ari Kaor asked you for food. “I've had nothing today.”", "the ask's own line reads %s" % [ask.get("line")])
	var parts := Game.status_parts({"tick": 60, "food": 0, "coin": 1, "hunger": 800, "asleep": false, "route": {"to": "market"},
			"carried": [{"id": 3, "kind": "flower"}]}, me, 144)
	check(parts["name"] == "Mimi Sasa" and parts["clock"] == "Day 1, 10:00" and is_equal_approx(parts["hour"], 10.0)
			and parts["food"] == 0 and parts["coin"] == 1 and parts["held"].begins_with("holding ") and parts["hunger"] != ""
			and parts["note"].begins_with("Walking to "), "the status plate's parts read %s" % [parts])
	check(Game.status_parts({"tick": 0, "food": 2, "coin": 3, "hunger": 100, "asleep": false, "route": null}, me, 144)["hunger"] == "",
			"a fed body is called hungry")

	# words over heads: yours and those to you are whole wherever they are said; other people's only from close by
	check(Game.bubble_whole(true, false, 99.0) and Game.bubble_whole(false, true, 99.0), "your own line or one to you is only a mark")
	check(Game.bubble_whole(false, false, Game.HEAR_TILES) and not Game.bubble_whole(false, false, Game.HEAR_TILES + 0.5),
			"other people's talk isn't whole within HEAR_TILES and a mark beyond")
	check(Game.NAME_TILES <= Game.HEAR_TILES and Game.BUBBLE_LINES < Game.BUBBLE_LINES_YOURS, "names or bubbles reach further than talk does")

	# the look (game_look.gd): words clear the surface they sit on, 4.5 to 1 at least and 7 to 1 for the body text
	# (Xbox Accessibility Guideline 102; WCAG's ratio), a plate taken at its worst, over white
	check(is_equal_approx(Look.contrast(Color.WHITE, Color.BLACK), 21.0) and is_equal_approx(Look.contrast(Color.RED, Color.RED), 1.0),
			"the contrast ratio is off")
	var plate := Look.plate_under(Color.WHITE)
	for c in [["words", Look.TEXT, 7.0], ["quiet words", Look.MUTED, 4.5], ["your colour", Look.YOU, 4.5], ["the warm colour", Look.WARM, 4.5],
			["the good colour", Look.GOOD, 4.5], ["the bad colour", Look.BAD, 4.5]]:
		check(Look.contrast(c[1], plate) >= c[2], "%s on a plate: %.1f to 1, under %.1f" % [c[0], Look.contrast(c[1], plate), c[2]])
	for paper in [Look.PAPER, Look.PAPER_WARM, Look.PAPER_YOU]:
		check(Look.contrast(Look.PAPER_INK, paper) >= 7.0, "a bubble's words: %.1f to 1" % Look.contrast(Look.PAPER_INK, paper))
		check(Look.contrast(Look.PAPER_NAME, paper) >= 4.5, "a bubble's speaker name: %.1f to 1" % Look.contrast(Look.PAPER_NAME, paper))
	check(Look.contrast(Look.KEY_INK, Look.KEY) >= 7.0, "a keycap's letter: %.1f to 1" % Look.contrast(Look.KEY_INK, Look.KEY))
	# ... and so does every line that reaches the chat, in whatever colour the feed wrote it (Review of #164: the
	# feed's red and grey were 3.8 to 1 on a plate). Every colour the client's scripts write is tried, and a new one.
	var tag := RegEx.create_from_string("color=(#[0-9a-fA-F]{6})")
	var feed := {"#123456": true}
	for f in ["inhabit_ui", "ctl_inhabitant", "talk_box", "promise_list", "offer_box", "verb_words"]:
		for m in tag.search_all(FileAccess.get_file_as_string("res://scripts/%s.gd" % f)):
			feed[m.get_string(1)] = true
	check(feed.size() >= 5, "the feed's colours weren't found: %s" % [feed.keys()])
	for hex in feed:
		var shown := Look.chat_line("[color=%s]X is asleep and didn't hear you.[/color]" % hex)
		var got := tag.search(shown)
		check(got != null and "X is asleep and didn't hear you." in shown and Look.contrast(Color.html(got.get_string(1)), plate) >= 4.5,
				"a chat line that came in %s is shown as %s" % [hex, shown])
	check(Look.chat_line("[color=#e07070]no[/color]") == "[color=#%s]no[/color]" % Look.BAD.to_html(false)
			and Look.chat_line("plain [b]words[/b]") == "plain [b]words[/b]", "a chat line's colour isn't the kit's of the same meaning")
	check(Look.FS >= 15 and Look.FS_SMALL >= 13, "the clean view's text got smaller")
	check(is_equal_approx(Look.ease_back(0.0), 0.0) and is_equal_approx(Look.ease_back(1.0), 1.0) and Look.ease_back(0.7) > 1.0
			and is_equal_approx(Look.ease_out(1.0), 1.0), "the eases don't start at 0, end at 1 and overshoot on the way")

	# how far the map is lit: what a body sees in the open, and to the far corner of the place it stands in
	var places := {"plaza": {"rect": [-5, -5, 10, 10]}}
	check(is_equal_approx(Game.clear_tiles({"place": null}, places, Vector2.ZERO), Game.SEE + 0.5), "in the open the light isn't SEE tiles")
	check(Game.clear_tiles({"place": "plaza"}, places, Vector2(-5, -5)) > 12.0, "at a corner of the plaza its far corner is dim")
	check(Game.bubble_s("Hi.") == 5.0 and Game.bubble_s("x".repeat(140)) == 13.0, "a bubble's time doesn't follow its length")

	# the arrival card (onboard_card.gd; tests/test_onboard_card.gd has the rest): on in a browser's clean view only,
	# never in a launch that saves a frame, and its lines start with who you are
	check(OnboardCard.enabled({"inhabit": "3"}, true, true) and not OnboardCard.enabled({"inhabit": "3"}, false, true)
			and not OnboardCard.enabled({"inhabit": "3", "screenshot": "x.png"}, true, true), "the arrival card shows where it shouldn't")
	var card := OnboardCard.lines({"id": 1, "name": "Mimi Sasa", "role": "farmer"}, [], {"tick": 0, "place": "market"}, [], names, 144)
	check(card[0][0] == "You are Mimi Sasa, a farmer." and card[-1][1] == Look.MUTED, "the arrival card's lines: %s" % [card])

	# the art's frozen looks and the hour's light (art.gd, world_fx.gd; tests/test_art.gd has the rest)
	var Art = load("res://scripts/art.gd")
	var WorldFX = load("res://scripts/world_fx.gd")
	var looks := {0: [1, 0, 4], 1: [0, 2, 1], 2: [3, 0, 3], 3: [2, 0, 0], 4: [1, 1, 2], 5: [0, 0, 4], 29: [0, 0, 1], 99: [2, 1, 0]}
	for id in looks:
		var lk: Dictionary = Art.look(id)
		check([lk["skin"], lk["style"], lk["hair"]] == looks[id], "look(%d) is %s, not %s" % [id, lk, looks[id]])
	check(Art.facing_of(Vector2.ZERO) == 0 and Art.facing_of(Vector2(-1, 0)) == 1 and Art.facing_of(Vector2(1, 0)) == 2
			and Art.facing_of(Vector2(0, -1)) == 3, "facing_of picks the wrong row")
	check((WorldFX.grade(10.0)["tint"] as Color).a == 0.0, "10:00 has a tint over the map")

	# Lane 4 slice C (tests/test_convo.gd, test_journal.gd, test_village_map.gd, test_pockets.gd, test_click_nav.gd
	# and test_session_arc.gd have the rest): the stage's chips are only what the server offers, the pockets keep out
	# of the E list's corner, a click walks x first, the map pins a meeting with its hour, the title is the start page's
	var ConvoStage = load("res://scripts/convo_stage.gd")
	var Pockets = load("res://scripts/pockets_bar.gd")
	var ClickNav = load("res://scripts/click_nav.gd")
	var VillageMap = load("res://scripts/village_map.gd")
	var Arc = load("res://scripts/session_arc.gd")
	var chips: Array = ConvoStage.chips_for({"give_food": [4], "offer": [5]}, [], [], {}, 4, 1)
	check(chips.map(func(c): return c["act"]) == ["give_food", "suggest"], "the stage's chips for Ari: %s" % [chips])
	check(ConvoStage.sub_book({1: [{"by": 4, "to": 1}], 2: [{"by": 5, "to": 1}]}, 4).keys() == [1], "the promises between you and Ari")
	for vp in [Vector2(1280, 800), Vector2(1024, 640), Vector2(800, 600)]:
		var pr: Rect2 = Pockets.layout_rect(vp)
		check(pr.position.y >= vp.y - 52 and pr.position.x >= 180 and not pr.intersects(Rect2(vp - Vector2(330, 290), Vector2(316, 230))),
				"the pockets strip at %s: %s" % [vp, pr])
	check(ClickNav.dir(Vector2i(0, 0), Vector2i(2, 3)) == Vector2i(1, 0) and ClickNav.dir(Vector2i(2, 0), Vector2i(2, 3)) == Vector2i(0, 1),
			"a click's walk isn't x first, then y")
	var pins: Array = VillageMap.meeting_pins({9: [{"by": 4, "to": 1, "kind": "come", "state": "open", "place": "plaza", "at": 108,
			"time": "dusk", "due": 143}]}, {"plaza": {"anchor": [1, 1], "rect": [0, 0, 3, 3]}}, 60)
	check(pins.size() == 1 and pins[0]["label"] == "Plaza · at dusk today", "the map's pin: %s" % [pins])
	check(Arc.GAME_TITLE == "AORANGI" and not Arc.beat_enabled({"inhabit": "3", "screenshot": "x.png"}, true), "the arrival beat")
	# economy-1 (tests/test_goods_ui.gd has the rest): the welcome's goods as a table, their words, the strip on a narrow screen
	var GoodsTable = load("res://scripts/goods_table.gd")
	var gt = GoodsTable.from_welcome({"world": {"goods": {"wood": {"price": 1}, "tools": {"price": 1}, "remedy": {"price": 2}}}})
	check(gt.order == ["wood", "tools", "remedy"] and GoodsTable.from_welcome({"world": {}}).is_empty(), "the goods table: %s" % [gt.order])
	check(GoodsTable.describe_event({"kind": "receipt", "actor": 1, "data": {"ok": false, "why": "none to sell", "target": 4}}, 1, names, gt)
			== "Ari Kaor had none to sell." and GoodsTable.format_goods({"tools": 1, "wool": 2}, gt, "+") == "+1 tools, +2 wool", "the goods' words")
	var nr: Rect2 = Pockets.layout_rect(Vector2(640, 360), 220.0, 555.0)
	check(nr.end.x <= 630.0 and nr.position.x >= 180.0 and nr.position.y >= 308.0, "the pockets strip runs off a narrow screen: %s" % nr)

	# Pass 2 (Lane 6): walking keeps a person's pace in a slow world, and the HUD is walnut with ivory keys
	check(Keys.live_speed(8, 0.1, 1.0) >= 5.0 and Keys.live_speed(40, 0.1) >= Game.WALK_TILES_S, "the keys crawl in a slow world: %.2f tiles a second"
			% Keys.live_speed(8, 0.1, 1.0))
	check(is_equal_approx(Keys.live_speed(8, 2.0), 12.0) and is_equal_approx(Keys.live_speed(8, 0.1, 0.0), 0.8), "live_speed past its pace: %s %s"
			% [Keys.live_speed(8, 2.0), Keys.live_speed(8, 0.1, 0.0)])
	check(is_equal_approx(Keys.speed(40, 0.05), 2.0) and Keys.PULL_SEND_S < Keys.SEND_S, "speed() changed, or the clean view sends no sooner")
	# stride-1 (engine 99): welcome.world.stride governs walk speed without outrunning the engine
	check(Keys.world_stride({}) == 0.0 and is_equal_approx(Keys.world_stride({"world": {"stride": 12}}), 12.0), "world_stride read")
	check(is_equal_approx(Keys.walk_speed(40, 0.1, 12.0, true, 7.0), 7.0)
			and is_equal_approx(Keys.walk_speed(40, 0.1, 5.0, true, 7.0), 5.0)
			and is_equal_approx(Keys.walk_speed(40, 0.1, 12.0, false, 7.0), 12.0)
			and is_equal_approx(Keys.walk_speed(40, 0.05, 0.0, false, 7.0), 2.0), "walk_speed stride vs legacy")
	# Lane 8: quick tap moves one crisp tile instead of snapping back; long walk settles on its tile; bounds clamped
	check(Keys.stop_tile(Vector2(2.2, 3.0), Vector2i(2, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(3, 3), "quick tap snapped back")
	check(Keys.stop_tile(Vector2(3.6, 3.0), Vector2i(2, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(4, 3), "walk stop tile")
	check(Keys.stop_tile(Vector2(10.0, 3.0), Vector2i(10, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(10, 3), "stop tile left map bounds")
	var p8 := Color8(roundi(Look.PLATE.r * 255), roundi(Look.PLATE.g * 255), roundi(Look.PLATE.b * 255))
	check((p8.r8 + p8.g8 + p8.b8) / 3.0 < 80.0 and Look.PLATE.a >= 0.9, "the plate isn't dark enough for check_frame.py: %s" % Look.PLATE)
	var over_grass := Look.INK.lerp(Color8(150, 220, 110), 1.0 - Look.PLATE_ALPHA)  # over the brightest grass
	check((over_grass.r8 + over_grass.g8 + over_grass.b8) / 3.0 < 80.0, "the plate over grass isn't dark: %s" % over_grass)
	for cap in [Look.CAP_BG, Look.KEY]:
		check(cap.r8 > 225 and cap.g8 > 220 and cap.b8 > 200 and cap.b8 < 235, "a keycap isn't check_frame.py's ivory: %s" % cap)
	check(Look.EDGE.r > Look.EDGE.g and Look.EDGE.g > Look.EDGE.b and Look.INK.b > Look.INK.r,
			"the plate isn't alpine twilight slate with a pale-gold rim")
	check(Look.contrast(Look.DOCK_TEXT, Look.DOCK_INK) >= 7.0 and Look.contrast(Look.DOCK_MUTED, Look.DOCK_INK) >= 4.5,
			"twilight dock contrast fell short")
	check(MapView.fog_alpha(0.0) <= 0.3 and MapView.fog_alpha(0.42) >= 0.44, "the fog isn't light by day and deep by night: %s %s"
			% [MapView.fog_alpha(0.0), MapView.fog_alpha(0.42)])

	# --words-only 1 switch: strips person-directed items (E_PERSON, buy_good, offer, hand) while keeping world items
	var wv := gv.duplicate(true)
	wv["things"] = [{"id": 20, "kind": "flower", "pos": [0, 0], "beside": true}, {"id": 22, "kind": "berries", "pos": [0, 0], "beside": true}]
	wv["carried"] = [{"id": 21, "kind": "flower"}]
	wv["offer"].merge({"take": [20], "drop": [21], "use": [22], "hand": [4]}, true)
	var wo_acts := Game.items(wv, 4, names, 4, {4: "crafter"}, gtab, false).map(func(x): return x["action"])
	check(not wo_acts.has("give_food") and not wo_acts.has("give_coin") and not wo_acts.has("settle")
			and not wo_acts.has("buy_good") and not wo_acts.has("offer") and not wo_acts.has("hand"),
			"words-only kept person items in E list: %s" % [wo_acts])
	check(wo_acts.has("take_remedy") and wo_acts.has("stall") and wo_acts.has("use") and wo_acts.has("take")
			and wo_acts.has("drop") and wo_acts.has("buy_food") and wo_acts.has("work"),
			"words-only dropped world items from E list: %s" % [wo_acts])
	# free-body (engine 96): "Today's plan" panel notes the earlier plan does not run
	var Words = load("res://scripts/inhabit_ui.gd")
	var Inhabitant = load("res://scripts/ctl_inhabitant.gd")
	check(not Inhabitant.is_free_body({}, [], 1), "plain world marked free-body")
	check(Inhabitant.is_free_body({"world": {"free": true}}, [], 1), "welcome world.free not detected")
	check(Inhabitant.is_free_body({"stakes": {"hold": {"free": true}}}, [], 1), "welcome stakes.hold.free not detected")
	check(Inhabitant.is_free_body({}, [{"kind": "wake", "actor": 1, "data": {"free": 1}}], 1), "wake free event not detected")
	check(not Inhabitant.is_free_body({}, [{"kind": "wake", "actor": 2, "data": {"free": 1}}], 1), "another villager's wake marked free")
	var fp_empty: String = Words.plan({"tick": 60, "plan": []}, 144, names, true)
	var fp_old: String = Words.plan({"tick": 60, "plan": [{"start_h": 8, "end_h": 12, "activity": "work"}]}, 144, names, true)
	check("Your body is yours" in fp_empty and "does not run" in fp_old and "work" in fp_old,
			"free-body plan wording: %s | %s" % [fp_empty, fp_old])
	check(Inhabitant.talk_placeholder(false, false) == "say something"
			and "yes/no" in Inhabitant.talk_placeholder(true, false)
			and "food/coin" in Inhabitant.talk_placeholder(false, true)
			and "yes/no" in Inhabitant.talk_placeholder(true, true) and "food/coin" in Inhabitant.talk_placeholder(true, true),
			"talk_placeholder for typed-acts")

	# §1.5 #4: the keys' plate names what E does here, by what the server offers: work a source in reach, the goods
	# stall at the market, take a thing in reach, else use; the order when several are on offer at once
	check(Game.e_label({}) == "use" and Game.e_label({"offer": {}}) == "use", "E with nothing on offer: %s" % Game.e_label({}))
	check(Game.e_label({"offer": {"work_at": [4]}}) == "work", "E beside a source: %s" % Game.e_label({"offer": {"work_at": [4]}}))
	check(Game.e_label({"offer": {"work_at": []}}) == "use", "E with no source to start on")
	check(Game.e_label({"stall": {"axe": 2}, "offer": {}}) == "stall", "E at the goods stall")
	check(Game.e_label({"offer": {"take": [31]}}) == "take" and Game.e_label({"offer": {"take": [], "use": [30]}}) == "use",
			"E beside a thing: %s" % Game.e_label({"offer": {"take": [31]}}))
	check(Game.e_label({"stall": {"axe": 2}, "offer": {"work_at": [4], "take": [31]}}) == "work"
			and Game.e_label({"stall": {"axe": 2}, "offer": {"take": [31]}}) == "stall", "E's order with several on offer")
	check(Game.e_label({"offer": "not a dictionary", "stall": "nor this"}) == "use", "E with a malformed view")
	# whatever it says, the plate is never wider than the widest the pockets strip leaves room for
	var widest: float = Look.keys_width(Pockets.KEY_HINTS)
	for el in Game.E_LABELS:
		var hints := [["Enter", "say your kept line"], ["WASD", "walk"], ["E", el], ["M", "map"], ["J", "journal"]]
		check(Look.keys_width(hints) <= widest + 0.01, "the keys' plate with E %s (%s) is wider than the strip allows (%s)"
				% [el, Look.keys_width(hints), widest])

	# Wave E C-EI: no "Give food" with none (playtest §3.2), one rest at home by night (§3.3), the field's work-for
	# picks only where the server takes work_at's `for` and last, Engine 157's offers off the person buttons, the act
	# fields read off the welcome, and the controller's words and gates for Engine 157 (test_e157_integration.gd too)
	var ci_names := {3: "Roellen Kaorri"}
	var ci_v := {"tick": 70, "food": 0, "food_price": 3, "pos": [0, 0], "offer": {"give_food": [3], "give_coin": [3]},
			"present": [{"id": 3, "name": "Roellen Kaorri", "pos": [0, 1], "asleep": false}]}
	var ci_l: Array = Game.items(ci_v, 3, ci_names).map(func(x): return str(x["label"]))
	check(not ci_l.has("Give food to Roellen Kaorri") and ci_l.has("Give Roellen Kaorri 3 coin"), "Give food with no food (§3.2): %s" % [ci_l])
	ci_v["food"] = 2
	check((Game.items(ci_v, 3, ci_names).map(func(x): return str(x["label"])) as Array).has("Give food to Roellen Kaorri"), "no Give food with food")
	var ci_bed := {"label": "Rest in your bed", "action": "use", "target": -1, "thing": 5}
	check(Game.with_rest([ci_bed]).map(func(x): return str(x["label"])) == [Game.REST_ITEM], "two rests side by side (§3.3)")
	var ci_w := {"tick": 70, "pos": [0, 0], "kin": [{"id": 3, "name": "Roellen Kaorri"}], "present": [],
			"sources": [{"id": 30, "kind": "plot", "pos": [0, 1], "room": 2, "working": 0}], "offer": {"work_at": [30], "work_for": [3]}}
	var ci_tbl := {"plot": {"kind": "plot", "name": "field plot", "label": "work the plot", "room": 2}}
	check(not Game.items(ci_w, -1, {}, -1, {}, null, true, ci_tbl).any(func(x): return x.has("for")), "a work-for pick without `for`")
	var ci_wf: Array = Game.items(ci_w, -1, {}, -1, {}, null, true, ci_tbl, true)
	check(ci_wf.size() == 2 and str(ci_wf[-1]["label"]) == "Work the field for Roellen Kaorri" and int(ci_wf[-1]["for"]) == 3,
			"the work-for pick: %s" % [ci_wf])
	check(LiveClient.menu({"offer": {"work_for": [3], "sell_food": [5], "give_chest": []}}).is_empty(), "Engine 157's offers as person buttons")
	var ci_lc := LiveClient.new()
	check(not ci_lc.supports_act_field("for"), "an act field before a welcome")
	ci_lc.welcome = {"verbs": {"act": {"action": [], "for": [0, 9]}}}
	check(ci_lc.supports_act_field("for") and not ci_lc.supports_act_field("count"), "supports_act_field")
	var ci_e := {"id": 1, "kind": "produce", "tick": 80, "origin": "rule", "actor": 0, "parents": [], "data": {"food": 3, "source": 30, "for": 3}}
	check(str(Inhabitant.own_e157_words(ci_e, 0, ci_names).get("line", "")) == "Worked the field for Roellen Kaorri: 3 food"
			and Inhabitant.own_e157_words(ci_e, 3, ci_names).is_empty(), "the work-for yield's words")
	var ci_g := ci_e.merged({"kind": "receipt", "data": {"action": "give_chest", "ok": true, "why": "gave to the village", "what": "food", "count": 1}}, true)
	check(str(Inhabitant.own_e157_words(ci_g, 0, ci_names).get("line", "")) == "You gave 1 food to the granary.", "a gift's words")
	check(Inhabitant.market_nudge({"stall": {}, "offer": {"sell_food": [5]}}, GoodsTable.from_welcome({"world": {"goods": [
			{"id": "axe", "label": "axe", "plural": "axes", "price": 4}]}}), false, false) == "", "the market nudge without `count`")
	check(not (Inhabitant.board_view({"offer": {"give_chest": []}}, false)["offer"] as Dictionary).has("give_chest"), "gift chips without `what`")
	check(Inhabitant.full_source_reason({"room": 2, "working": 2}) == "no room"
			and Inhabitant.full_source_reason({"kind": "plot", "room": 2, "working": 2}, {"plot": {"job": "farmer"}}, "crafter") == "no room"
			and Inhabitant.full_source_reason({"kind": "plot", "room": 2, "working": 2}, {"plot": {"job": "farmer"}}, "farmer") == ""
			and Inhabitant.full_source_reason({"kind": "tree", "stock": 0, "room": 2, "working": 2}, {"tree": {"job": "woodcutter"}}, "woodcutter") == "nothing left"
			and Inhabitant.full_source_reason({"room": 2, "working": 1}) == "",
			"a full source's reason (§3.6)")
	check(Inhabitant.works_at({"work": {"source": 4, "progress": 0}}, 4) and not Inhabitant.works_at({"work": {"source": 4}}, 5)
			and not Inhabitant.works_at({"work": "busy"}, 4) and not Inhabitant.works_at({}, 4), "your own work's source (§3.6)")

	if bad.is_empty():
		print("game rules: ok (nearest listener, a name directs the line, the chat's lines, the E list, a deal's terms, the status line, the look's contrast,"
				+ " what E does here)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
