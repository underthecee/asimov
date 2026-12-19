# Headless, no server:  godot --headless --path client/godot --script res://tests/test_onboard_card.gd
# The clean view's arrival card (onboard_card.gd): when it shows (on in a browser, off on the desktop unless
# --brief 1, never in a launch that saves a frame or opens a deal, the panels, a say or a trade), what stands
# between this body and others (promises open, words broken and not made good, fires), and its lines: who, at most
# three things waiting on you with an ask first (else a hello to whoever is awake beside you), where, who is awake
# here, family, what you carry, how to begin, and colours that read.
extends SceneTree

const Card := preload("res://scripts/onboard_card.gd")
const Look := preload("res://scripts/game_look.gd")
const Promises := preload("res://scripts/promise_list.gd")
const MapView := preload("res://scripts/map_view.gd")

const DAY := 144

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# 1. When it shows.
	check(Card.enabled({"inhabit": "3"}, true, true), "web clean view: off by default")
	check(not Card.enabled({"inhabit": "3"}, false, true), "desktop clean view: on by default")
	check(Card.enabled({"inhabit": "3", "brief": "1"}, false, true), "desktop --brief 1: off")
	check(not Card.enabled({"inhabit": "3", "brief": "0"}, true, true), "web brief=0: on")
	check(Card.enabled({"inhabit": "3", "brief": "yes"}, false, true), "--brief other than 0: off")
	for k in ["screenshot", "deal", "panels", "say", "trade"]:
		check(not Card.enabled({"inhabit": "3", k: "1"}, true, true), "web with %s: on" % k)
		check(not Card.enabled({"inhabit": "3", k: "1", "brief": "1"}, false, true), "--brief 1 with %s: on" % k)
	check(not Card.enabled({"inhabit": "3"}, true, false), "the panels' look: on")
	check(not Card.enabled({"inhabit": "3", "brief": "1"}, false, false), "the panels' look with --brief 1: on")

	# 2. What stands: me is 1, family 2.
	var evs := [
		{"id": 10, "kind": "contract", "tick": 5, "data": {"parties": [1, 4], "clauses": [
			{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"},
			{"by": 4, "to": 1, "kind": "hand", "what": {"food": 2}, "due": 72, "state": "open"}]}},
		{"id": 11, "kind": "contract", "tick": 6, "data": {"parties": [6, 7], "clauses": [
			{"by": 6, "to": 7, "kind": "hand", "what": {"coin": 9}, "due": 108, "state": "open"}]}},  # not mine
		{"id": 12, "kind": "kept", "tick": 70, "actor": 4, "data": {"contract": 10, "clause": 1}},
		{"id": 13, "kind": "contract", "tick": 7, "data": {"parties": [1, 5], "clauses": [
			{"by": 5, "to": 1, "kind": "come", "what": {}, "due": 252, "state": "open"},
			{"by": 1, "to": 5, "kind": "hand", "what": {"food": 1, "coin": 3}, "due": 108, "state": "open"}]}},
		{"id": 14, "kind": "missed", "tick": 108, "actor": 1, "data": {"contract": 13, "clause": 1, "due": null}},
		{"id": 15, "kind": "contract", "tick": 8, "data": {"parties": [1, 9], "clauses": [
			{"by": 9, "to": 1, "kind": "hand", "what": {"coin": 2}, "due": 72, "state": "open"},
			{"by": 1, "to": 9, "kind": "hand", "what": {"coin": 4}, "due": 72, "state": "open"}]}},
		{"id": 16, "kind": "breach", "tick": 72, "actor": 9, "data": {"contract": 15, "clause": 0, "to": 1}},
		{"id": 17, "kind": "breach", "tick": 72, "actor": 1, "data": {"contract": 15, "clause": 1, "to": 9}},
		{"id": 18, "kind": "mended", "tick": 80, "actor": 1, "data": {"contract": 15, "clause": 1, "to": 9, "breach": 17}},
		{"id": 19, "kind": "breach", "tick": 72, "actor": 6, "data": {"contract": 11, "clause": 0, "to": 7}},  # not mine
		{"id": 20, "kind": "fire", "tick": 60, "actor": null, "data": {"family": 3}},
	]
	var st := Card.stakes(evs, 1, 2)
	check(st["owe"].size() == 2 and st["owe"].all(func(c): return c["by"] == 1), "owe: " + str(st["owe"]))
	check(st["owed"].size() == 1 and st["owed"][0]["by"] == 5 and st["owed"][0]["kind"] == "come",
			"kept closes what 4 owed, and 5's visit is owed: " + str(st["owed"]))
	check(st["owe"].any(func(c): return c["to"] == 5 and c["due"] == null), "missed{due:null} didn't clear the due")
	check(not st["owe"].any(func(c): return c["to"] == 7) and not st["owed"].any(func(c): return c["by"] == 6),
			"someone else's promise is yours")
	check(st["broken_by"] == [9] and st["broke_to"] == [], "mended clears your breach, 9's stands: %s %s" % [st["broken_by"], st["broke_to"]])
	check(st["fire_any"] == [60] and st["fire_mine"] == [], "another family's fire is yours: " + str(st))
	evs.append({"id": 21, "kind": "fire", "tick": 61, "actor": null, "data": {"family": 2}})
	st = Card.stakes(evs, 1, 2)
	check(st["fire_mine"] == [61] and st["fire_any"] == [60, 61], "your family's fire: " + str(st))
	check(Card.stakes(evs, 1)["fire_mine"].is_empty(), "no family, yet a fire of yours")

	# 3. The lines.
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota", 7: "Ari Deka", 9: "Dena Roelmi"}
	var me := {"id": 1, "name": "Mimi Sasa", "role": "farmer", "family": 2, "home": "house_3"}
	var fam := [{"id": 2, "name": "Kiri Sasa"}, {"id": 3, "name": "Oti Sasa"}]
	var present := [{"id": 4, "name": "Ari Kaor"}, {"id": 5, "name": "Bo Lumi", "asleep": true}, {"id": 6, "name": "Cal Vota"},
			{"id": 7, "name": "Ari Deka", "asleep": true}, {"id": 9, "name": "Dena Roelmi"}]
	var v := {"tick": 75, "place": "market", "asleep": false, "present": present, "food": 3, "coin": 12, "food_price": 4}
	# who you are, then what is alive for you (nothing waits: whoever is awake beside you), where, who is here,
	# family, what you carry, and how to begin
	var ls := Card.lines(me, fam, v, [], names, DAY, 4)
	var t := ls.map(func(l): return l[0])
	check(t[0] == "You are Mimi Sasa, a farmer." and ls[0][2], "who: " + str(t[0]))
	check(t[1] == "Ari Kaor is right here. Say hello." and ls[1][1] == Look.WARM, "nothing waits, someone here: " + str(t[1]))
	check(t[2] == "Day 1, 12:30. You are at the market.", "where: " + str(t[2]))
	check(t[3] == "3 people here: Ari Kaor, Cal Vota, Dena Roelmi.", "who is here: " + str(t[3]))
	check(t[4] == "Your family: Kiri Sasa, Oti Sasa.", "family: " + str(t[4]))
	check(t[5] == "You carry 3 food and 12 coin. Food sells for 4 coin.", "holdings: " + str(t[5]))
	check(t[-1] == Card.BEGIN and ls[-1][1] == Look.MUTED and Card.BEGIN.contains("Enter"), "how to begin: " + str(t[-1]))
	check(ls.size() == 7, "nothing waits, yet: " + str(t))
	check(Card.lines(me, fam, v, [], names, DAY, 6)[1][0] == "Cal Vota is right here. Say hello.",
			"the hello isn't whom Enter talks to")
	# nobody in earshot (Enter talks to nobody): the first awake here, to walk up to, never "right here"
	check(Card.lines(me, fam, v, [], names, DAY)[1][0] == "Ari Kaor is here. Walk up and say hello.",
			"a hello to someone Enter can't reach: " + str(Card.lines(me, fam, v, [], names, DAY)[1][0]))
	# a listener asleep or gone from the view is never greeted as if beside you
	check(Card.lines(me, fam, v, [], names, DAY, 5)[1][0] == "Ari Kaor is here. Walk up and say hello.", "a sleeper greeted")
	var elder := me.duplicate()
	elder["role"] = "elder"
	check(Card.lines(elder, fam, v, [], names, DAY)[0][0] == "You are Mimi Sasa, an elder.", "an elder")
	check("You live alone." in Card.lines(me, [], v, [], names, DAY).map(func(l): return l[0]), "alone")
	var many := []
	for i in 6:
		many.append({"id": 30 + i, "name": "N%d" % i})
	check(Card.lines(me, many, v, [], names, DAY)[4][0] == "Your family: N0, N1, N2, N3 and 2 more.", "a big family")
	var four := present.duplicate()
	four.append({"id": 8, "name": "Eli Moro"})
	v["present"] = four
	check(Card.lines(me, fam, v, [], names, DAY)[3][0] == "4 people here: Ari Kaor, Cal Vota, Dena Roelmi and 1 more.", "more than three")
	v["present"] = [{"id": 4, "name": "Ari Kaor"}]
	check(Card.lines(me, fam, v, [], names, DAY)[3][0] == "1 person here: Ari Kaor.", "one here")
	v["present"] = []
	ls = Card.lines(me, fam, v, [], names, DAY)
	check(ls[2][0] == "Nobody is awake here with you.", "nobody")
	check(not ls.any(func(l): return l[1] == Look.WARM), "nobody here, yet a hello: " + str(ls))
	v["present"] = present
	var walk := v.duplicate()
	walk["place"] = null
	walk["route"] = {"to": "house_3"}
	check(Card.lines(me, fam, walk, [], names, DAY)[2][0] == "Day 1, 12:30. You are walking to your home.", "walking to")
	walk.erase("route")
	check(Card.lines(me, fam, walk, [], names, DAY)[2][0] == "Day 1, 12:30. You are walking outside.", "walking")

	# asleep: the sentence, the keys' line, and H alone
	var sl := v.duplicate()
	sl["asleep"] = true
	sl["place"] = "house_3"
	ls = Card.lines(me, fam, sl, [], names, DAY)
	t = ls.map(func(l): return l[0])
	check(t[1] == "Day 1, 12:30. You are asleep at your home; you'll wake on your own.", "asleep: " + str(t[1]))
	check(not ls.any(func(l): return l[1] == Look.WARM), "asleep, yet a hello: " + str(t))
	check(t[-1] == "The keys work once you wake." and ls[-1][1] == Look.MUTED, "asleep keys line: " + str(t))
	check(Card.cues(sl, "Ari Kaor") == [["H", "hide · bring back"]], "asleep cues")
	check(Card.cues(v, "Ari Kaor")[1] == ["Enter", "talk to Ari Kaor"] and Card.cues(v, "")[1] == ["Enter", "talk"]
			and Card.cues(v, "")[-1] == ["H", "hide · bring back"] and Card.cues(v, "").size() == 4, "awake cues")
	check(Card.cues(v, "", true, true)[1] == ["Enter", "talk · give · answer"]
			and Card.cues(v, "", true, true)[2] == ["E", "use · work"], "words-only + typed-acts arrival cues")
	check(not "The keys work once you wake." in Card.lines(me, fam, v, [], names, DAY).map(func(l): return l[0]), "awake keys line")

	# what waits: an ask first, at most three, in order
	var asked := v.duplicate()
	asked["asks"] = [{"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 90, "says": "I'm hungry"}]
	asked["occasion"] = {"text": "Ari Kaor (#4) owes you a visit"}
	ls = Card.lines(me, fam, asked, evs, names, DAY)
	var warm := ls.filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm.size() == 3, "not three warm lines: " + str(warm))
	check(ls[1][1] == Look.WARM and ls[3][1] == Look.WARM and ls[4][1] == Look.TEXT, "what waits isn't right under who: " + str(ls))
	check(str(warm[0]).ends_with(" Y gives, N doesn't.") and str(warm[0]).begins_with("Ari Kaor"), "the ask isn't first: " + str(warm))
	check(warm[1] == "Dena Roelmi broke their word to you.", "a breach second: " + str(warm))
	check(str(warm[2]).begins_with("You owe Ari Kaor 5 coin by dusk today."), "a promise third: " + str(warm))
	ls = Card.lines(me, fam, v, evs, names, DAY)
	warm = ls.filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["Dena Roelmi broke their word to you.", "You owe Ari Kaor 5 coin by dusk today.",
			"You owe Bo Lumi 1 food and 3 coin when you next meet."], "without an ask: " + str(warm))
	# a fire today and what is on your mind, when nothing else waits
	var quiet := v.duplicate()
	quiet["occasion"] = {"text": "Ari Kaor (#4) owes you a visit"}
	var fires := [{"id": 1, "kind": "fire", "tick": 60, "data": {"family": 2}}, {"id": 2, "kind": "fire", "tick": 61, "data": {"family": 3}}]
	warm = Card.lines(me, fam, quiet, fires, names, DAY).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["A fire burned your family's food today.", "Ari Kaor owes you a visit."], "fire and occasion: " + str(warm))
	warm = Card.lines(me, fam, quiet, fires.slice(1), names, DAY).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm[0] == "There was a fire in the village today.", "another family's fire: " + str(warm))
	var late := quiet.duplicate()
	late["tick"] = 75 + DAY
	warm = Card.lines(me, fam, late, fires, names, DAY).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["Ari Kaor owes you a visit."], "yesterday's fire is today's: " + str(warm))
	quiet["occasion"] = {"text": "x".repeat(121)}
	check(Card.lines(me, fam, quiet, [], names, DAY, 4)[1][0] == "Ari Kaor is right here. Say hello.", "a long occasion was shown")

	# 5. What the engine says of a debt and a meeting (real event shapes: test_player_pays, test_plans).
	# A partial payment: the body (1) owes Ari (4) 5 coin by dusk and hands 2 toward it (receipt `toward`, `pays`):
	# 3 coin is left, as contracts._left reduces it; a give of food toward the coin pays nothing of it.
	var pay := [
		{"id": 692, "kind": "contract", "tick": 73, "actor": 1, "data": {"parties": [1, 4], "with": 4, "clauses": [
			{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open", "event": null},
			{"by": 4, "to": 1, "kind": "hand", "what": {"food": 1}, "due": null, "state": "done", "event": 691}]}},
		{"id": 706, "kind": "receipt", "tick": 74, "actor": 1, "data": {"action": "give_coin", "ok": true, "why": "paid",
			"to": 4, "coin": 2, "toward": [692, 0], "pays": 2}},
		{"id": 707, "kind": "receipt", "tick": 74, "actor": 1, "data": {"action": "give_food", "ok": true, "why": "gift",
			"to": 4, "food": 1}}]
	st = Card.stakes(pay, 1, 2)
	check(st["owe"].size() == 1 and st["owe"][0]["what"] == {"coin": 3}, "a partial payment isn't counted: " + str(st["owe"]))
	check(pay[0]["data"]["clauses"][0]["what"] == {"coin": 5}, "the stakes changed the event they read")
	warm = Card.lines(me, fam, v, pay, names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["You owe Ari Kaor 3 coin by dusk today."], "the card after paying 2 of 5: " + str(warm))
	check(Card.stakes(pay, 4, 9)["owed"][0]["what"] == {"coin": 3}, "the one owed sees 5")
	pay.append({"id": 708, "kind": "receipt", "tick": 75, "actor": 1, "data": {"action": "give_coin", "ok": true,
			"why": "paid", "to": 4, "coin": 4, "toward": [692, 0], "pays": 3}})
	pay.append({"id": 709, "kind": "kept", "tick": 75, "actor": 1, "data": {"contract": 692, "clause": 0, "to": 4,
			"gives": {"coin": 5}, "payments": [706, 708]}})
	check(Card.stakes(pay, 1, 2)["owe"].is_empty(), "paid in full, still owed")
	# A meeting (test_plans.planning(mine=1)): "Meet me in the woods at dusk", at 108, held to 114. Said at its
	# place and hour, never its grace deadline ("by bedtime today").
	var meet := [{"id": 723, "kind": "contract", "tick": 76, "actor": 4, "data": {"parties": [4, 1], "with": 1, "clauses": [
		{"by": 4, "to": 1, "kind": "come", "what": {}, "due": 114, "state": "open", "event": null, "at": 108,
			"place": "woods", "time": "dusk"},
		{"by": 1, "to": 4, "kind": "come", "what": {}, "due": 114, "state": "open", "event": null, "at": 108,
			"place": "woods", "time": "dusk", "mine": 1}], "proposed": 1}}]
	warm = Card.lines(me, fam, v, meet, names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["You promised to meet Ari Kaor in the woods at dusk today.",
			"Ari Kaor promised to meet you in the woods at dusk today."], "a meeting's place and hour: " + str(warm))
	check(not " ".join(warm).contains("bedtime"), "a meeting said by its grace deadline")
	# a missed meeting falls on the same hour a day on, both halves
	var moved := meet.duplicate(true)
	moved.append({"id": 724, "kind": "missed", "tick": 115, "actor": 4, "data": {"contract": 723, "clause": 0, "to": 1,
			"due": 114 + DAY}})
	warm = Card.lines(me, fam, v, moved, names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["You promised to meet Ari Kaor in the woods at dusk tomorrow.",
			"Ari Kaor promised to meet you in the woods at dusk tomorrow."], "a missed meeting: " + str(warm))
	# the villager never came: its breach names the player's half void (`voids`), and that promise is gone
	meet.append({"id": 1137, "kind": "breach", "tick": 115, "actor": 4, "data": {"contract": 723, "clause": 0, "to": 1,
			"owed": {}, "voids": 1}})
	st = Card.stakes(meet, 1, 2)
	check(st["owe"].is_empty() and st["owed"].is_empty() and st["broken_by"] == [4] and st["broke_to"].is_empty(),
			"a voided half still stands: " + str(st))
	warm = Card.lines(me, fam, v, meet, names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(warm == ["Ari Kaor broke their word to you."], "after the breach: " + str(warm))
	# a breach that voids nothing (the body stood there; kept alone follows) leaves the half to its own event
	meet[-1]["data"].erase("voids")
	check(Card.stakes(meet, 1, 2)["owe"].size() == 1, "a half voided that the breach didn't name")
	# whom to greet: the listener (Enter's), else the first awake here; never an entry without an id
	check(Card.greet(v, names, 6, 1) == {"id": 6, "name": "Cal Vota", "hears": true}, "greet the listener")
	check(Card.greet(v, names, -1, 1) == {"id": 4, "name": "Ari Kaor", "hears": false}, "greet without a listener")
	var odd := v.duplicate()
	odd["present"] = [{"name": "No Id"}, {"id": 6, "name": "Cal Vota"}]
	check(Card.greet(odd, names, -1, 1)["id"] == 6, "an entry without an id greeted")
	check(Card.greet(sl, names, 4, 1).is_empty(), "greeting while asleep")

	# 4. Every line: words, short enough, and colours that read on the plate over the brightest map.
	var long_me := me.duplicate()
	long_me["name"] = "M".repeat(200)
	var all := [Card.lines(me, fam, asked, evs, names, DAY), Card.lines(me, fam, sl, evs, names, DAY),
			Card.lines(long_me, many, v, evs, names, DAY), Card.lines({}, [], {}, [], {}, DAY)]
	var under := Look.plate_under()
	for set in all:
		for l in set:
			check(str(l[0]).strip_edges() != "", "an empty line in " + str(set))
			check(str(l[0]).length() <= 160, "a line over 160: " + str(l[0]).left(40))
			check(l[1] is Color and Look.contrast(l[1], under) >= 4.5, "a colour that doesn't read: " + str(l[1]))
			check(l[2] is bool, "bold isn't a bool")
	check(Look.contrast(Look.TEXT, under) >= 7.0, "the card's text under 7:1")
	check(Card.lines({}, [], {}, [], {}, DAY)[0][0] == "You are Villager, a villager.", "an empty welcome")

	# 6. Re-review blockers: idempotent replayed receipts, overpayment kept line, real two-way contract shapes
	# (woods at 15:00, villager home at 10:00 tomorrow, tw="soon", non-food/coin goods, missed due=null), and
	# narrow/short cue fitting.
	var pay_dup := pay.slice(0, 3) + [pay[1]]
	check(Card.stakes(pay_dup, 1, 2)["owe"][0]["what"] == {"coin": 3}, "replayed receipt subtracted twice in stakes")
	var over_book := {}
	for e in pay:
		Promises.take(over_book, e, 1)
	Promises.take(over_book, pay[1], 1)  # replayed receipt in Promises.take too
	var kept_lines := Promises.lines(over_book, 1, names, 75, me)
	check(kept_lines.has("[color=#80d080]You handed Ari Kaor 5 coin at 12:30, as promised.[/color]"),
			"overpayment kept line reads %s" % [kept_lines])

	var me_home := {"id": 1, "name": "Mimi Sasa", "role": "farmer", "family": 2, "home": "home_1"}
	var tw_evs := [{"id": 900, "kind": "contract", "tick": 48, "actor": 4, "data": {"parties": [4, 1], "with": 1, "clauses": [
		{"by": 4, "to": 1, "kind": "come", "what": {}, "at": 90, "due": 96, "place": "woods", "tw": "hour", "state": "open"},
		{"by": 4, "to": 1, "kind": "come", "what": {}, "at": DAY + 60, "due": DAY + 66, "place": "home_4", "tw": "hour", "state": "open"},
		{"by": 4, "to": 1, "kind": "come", "what": {}, "at": 48, "due": DAY + 132, "tw": "soon", "state": "open"},
		{"by": 4, "to": 1, "kind": "hand", "what": {"wood": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
		{"by": 4, "to": 1, "kind": "hand", "what": {"remedy": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
		{"by": 4, "to": 1, "kind": "hand", "what": {"tools": 1}, "at": 108, "due": 114, "tw": "hour", "state": "open"},
		{"by": 1, "to": 4, "kind": "hand", "what": {"wood": 1}, "at": 108, "due": 114, "place": "plaza", "tw": "hour", "state": "open"},
	]}}, {"id": 901, "kind": "missed", "tick": 115, "actor": 1, "data": {"contract": 900, "clause": 6, "to": 4, "due": null, "why": "alone"}}]
	var v48 := v.duplicate()
	v48["tick"] = 48
	var tw_st := Card.stakes(tw_evs, 1, 2)
	var all_tw_owe := ["You owe Ari Kaor 1 wood when you next meet."]
	var tw_book := {}
	for e in tw_evs:
		Promises.take(tw_book, e, 1)
	var tw_plines := Promises.lines(tw_book, 1, names, 48, me_home)
	check(tw_plines.has("You owe Ari Kaor 1 wood when you next meet."), "missed wood delivery in Promises: " + str(tw_plines))
	check(tw_plines.has("Ari Kaor owes you a visit in the woods at 15:00 today."), "woods 15:00 in Promises: " + str(tw_plines))
	check(tw_plines.has("Ari Kaor owes you a visit at Ari Kaor's home at 10:00 tomorrow."), "home 10:00 in Promises: " + str(tw_plines))
	check(tw_plines.has("Ari Kaor owes you a visit by bedtime tomorrow."), "tw soon in Promises: " + str(tw_plines))
	check(tw_plines.has("Ari Kaor owes you 1 wood at 18:00 today."), "wood 18:00 in Promises: " + str(tw_plines))
	check(Card.when(tw_st["owe"][0], 48, names, me_home) == all_tw_owe[0].trim_prefix("You owe Ari Kaor 1 wood ").trim_suffix("."),
			"missed Card.when: " + Card.when(tw_st["owe"][0], 48, names, me_home))
	check(Card.when(tw_st["owed"][0], 48, names, me_home) == "in the woods at 15:00 today", "woods 15:00 Card.when")
	check(Card.when(tw_st["owed"][1], 48, names, me_home) == "at Ari Kaor's home at 10:00 tomorrow", "home 10:00 Card.when")
	check(Card.when(tw_st["owed"][2], 48, names, me_home) == "by bedtime tomorrow", "tw soon Card.when")
	var rem_card := Card.lines(me_home, fam, v48, [{"id": 902, "kind": "contract", "tick": 48, "data": {"parties": [4, 1], "clauses": [
		tw_evs[0]["data"]["clauses"][4], tw_evs[0]["data"]["clauses"][5], tw_evs[0]["data"]["clauses"][1]
	]}}], names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(rem_card == [
		"Ari Kaor owes you 1 remedy at 18:00 today.",
		"Ari Kaor owes you 1 tools at 18:00 today.",
		"Ari Kaor promised to meet you at Ari Kaor's home at 10:00 tomorrow.",
	], "card lines for two-way goods & home: " + str(rem_card))
	var soon_card := Card.lines(me_home, fam, v48, [{"id": 903, "kind": "contract", "tick": 48, "data": {"parties": [4, 1], "clauses": [
		tw_evs[0]["data"]["clauses"][2], tw_evs[0]["data"]["clauses"][6],
	]}, "actor": 4}], names, DAY, 4)
	var missed_card := Card.lines(me_home, fam, v48, tw_evs.slice(0, 1).map(func(e):
		return {"id": 904, "kind": "contract", "tick": 48, "data": {"parties": [4, 1], "clauses": [tw_evs[0]["data"]["clauses"][6]]}}) + [
		{"id": 905, "kind": "missed", "tick": 115, "actor": 1, "data": {"contract": 904, "clause": 0, "to": 4, "due": null}}
	], names, DAY, 4).filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(missed_card == ["You owe Ari Kaor 1 wood when you next meet."], "card missed delivery: " + str(missed_card))
	var soon_warm := soon_card.filter(func(l): return l[1] == Look.WARM).map(func(l): return l[0])
	check(soon_warm.has("Ari Kaor promised to visit you by bedtime tomorrow."), "card tw soon: " + str(soon_warm))

	var fitted := MapView.fit_cue(["Enter", "talk to Roellen Kaorri"], 135.8)
	check(Look.keys_width([fitted]) <= 135.8, "fitted cue exceeds 135.8px: %s (%f)" % [fitted, Look.keys_width([fitted])])
	var rows320 := MapView.brief_rows(Card.cues(v48, "Roellen Kaorri"), 135.8, 36.0, 184.0)
	var cue_h := (8.0 + rows320.size() * 28.0) if not rows320.is_empty() else 0.0
	check(14.0 + 36.0 + cue_h + 6.0 <= 184.0, "320x320 brief card overflows room: rows=%d" % rows320.size())

	# Wave E C-EI (C-E1b N1): a say-back asks whether it heard you right: Y confirms it, N says not that
	var sayback := v.duplicate()
	sayback["asks"] = [{"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 90, "question": "Do you mean 2 food by noon?"}]
	var sb_warm: Array = Card.lines(me, fam, sayback, [], names, DAY).filter(func(l): return l[1] == Look.WARM).map(func(l): return str(l[0]))
	check(not sb_warm.is_empty() and sb_warm[0].ends_with(" Y confirms, N says not that.") and not "gives" in sb_warm[0],
			"the say-back on the card: %s" % [sb_warm])

	if bad.is_empty():
		print("onboard card: ok (when it shows, promises and words broken, fires, the lines, their colours)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
