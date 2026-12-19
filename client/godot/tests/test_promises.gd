# Headless, against a running live server started paused with --sandbox (which holds --contracts) and stepped to a waking hour:
#   godot --headless --path client/godot --script res://tests/test_promises.gd -- ws://127.0.0.1:8775/ AGENT
# contract-1: the Trade panel's "later" part and the list of promises (promise_list.gd), the words for an offer
# with a promise in it and for what happens to a promise (inhabit_ui.gd), with no server; then a live round with
# whoever the server says is in reach: an offer that pays now for food later is put to the villager with its
# `later`, and a yes makes a contract the list shows. Exits 1 on any failure or timeout.
extends SceneTree

const LiveClient := preload("res://scripts/live_client.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Promises := preload("res://scripts/promise_list.gd")

var god := LiveClient.new()
var me := LiveClient.new()
var started := 0
var done := false
var phase := 0
var ticks := 0
var to := -1
var act_id := ""
var sent := -1
var due := -1
var who := ""


func _init() -> void:
	_start()


func _start() -> void:
	var why := _words()
	if why != "":
		return _fail(why)
	var a := OS.get_cmdline_user_args()
	me.scope = "inhabitant"
	me.agent = int(a[1])
	god.failed.connect(func(r): _fail("god client failed: " + r))
	me.failed.connect(func(r): _fail("inhabitant client failed: " + r))
	me.welcomed.connect(_on_welcome)
	me.ticked.connect(_on_tick)
	started = Time.get_ticks_msec()
	if god.connect_to(a[0]) != OK or me.connect_to(a[0]) != OK:
		_fail("cannot connect to " + a[0])


func _words() -> String:
	## The rules and every line, with no server; "" or what reads wrong.
	# tick 80 is 13:20 on Day 1: noon has passed, dusk (108) is over an hour off
	if Promises.dues(80) != [108, 216, 252, 360] or Promises.dues(103) != [216, 252, 360] or Promises.dues(60) != [72, 108, 216, 252]:
		return "the due times read %s, %s, %s" % [Promises.dues(80), Promises.dues(103), Promises.dues(60)]
	var said := [Promises.when(108, 80), Promises.when(216, 80), Promises.when(360, 80), Promises.when(null, 80)]
	if said != ["by dusk today", "by noon tomorrow", "by noon on Day 3", "when you next meet"]:
		return "a due time reads %s" % [said]
	if JSON.stringify(Promises.side({"food": 9, "coin": 0})) != "{\"food\":3}" or Promises.later({}, {}, 108) != null:
		return "a promised side isn't capped, or an empty promise isn't nothing"
	var l = Promises.later({}, {"food": 1}, 108)
	if JSON.stringify(l) != "{\"due\":108,\"give\":{},\"want\":{\"food\":1}}":
		return "the act's later reads %s" % JSON.stringify(l)
	var sums := [Promises.summary({"coin": 4}, {}, l, "Ari", 80, {}),
			Promises.summary({}, {}, l, "Ari", 80, {}),
			Promises.summary({}, {}, Promises.later({"coin": 3}, {}, 216), "Ari", 80, {}),
			Promises.summary({"coin": 2}, {"food": 1}, Promises.later({"coin": 2}, {}, 108), "Ari", 80, {}),
			Promises.summary({"coin": 2}, {"food": 1}, null, "Ari", 80, {}), Promises.summary({}, {}, null, "Ari", 80, {})]
	var sums_should := ["Offer Ari 4 coin now for 1 food by dusk today.", "Ask Ari for 1 food by dusk today, offering nothing.",
			"Offer Ari 3 coin by noon tomorrow, asking nothing back.",
			"Offer Ari 2 coin now and 2 coin by dusk today for 1 food now.", "Offer Ari 2 coin for 1 food.", ""]
	if sums != sums_should:
		return "the panel's line reads %s" % [sums]
	var who := {"id": 3, "name": "Me", "home": "home_0"}
	var names := {4: "Ari", 7: "Bo"}
	var ev := func(id: int, kind: String, actor: int, tick: int, d: Dictionary) -> Dictionary:
		return {"id": id, "kind": kind, "actor": actor, "origin": "rule", "tick": tick, "parents": [1], "data": d}
	var clauses := [{"by": 3, "to": 4, "kind": "hand", "what": {"coin": 4}, "due": null, "state": "done", "event": 9},
			{"by": 4, "to": 3, "kind": "hand", "what": {"food": 1}, "due": 108, "state": "open", "event": null}]
	var evs := [
		ev.call(8, "offered", 3, 80, {"with": 4, "gives": {"coin": 4}, "gets": {}, "place": "woods", "later": l}),
		ev.call(9, "deal", 3, 81, {"move": "offer", "from": 3, "to": 4, "gives": {}, "gets": {}, "ok": true}),
		ev.call(10, "contract", 3, 81, {"parties": [3, 4], "with": 4, "clauses": clauses}),
		ev.call(11, "missed", 4, 108, {"contract": 10, "clause": 1, "to": 3, "due": 216}),
		ev.call(12, "kept", 4, 200, {"contract": 10, "clause": 1, "to": 3, "gives": {"food": 1}}),
		ev.call(13, "breach", 4, 217, {"contract": 10, "clause": 1, "to": 3, "owed": {"food": 1}}),
		ev.call(14, "mended", 4, 230, {"contract": 10, "clause": 1, "to": 3, "gives": {"food": 1}, "breach": 13}),
		ev.call(15, "contract", 4, 81, {"parties": [4, 7], "with": 7, "clauses": [
				{"by": 7, "to": 4, "kind": "hand", "what": {"coin": 2}, "due": 252, "state": "open", "event": null}]}),
		ev.call(16, "breach", 3, 217, {"contract": 20, "clause": 0, "to": 4, "owed": {"coin": 2}, "why": "late"})]
	var got := evs.map(func(e): return Words.describe(e, who, names))
	var should := [
		"You offer Ari 4 coin now for 1 food by dusk today.",
		"",
		"[color=#80d080]You and Ari make a promise: Ari owes you 1 food by dusk today.[/color]",
		"Ari couldn't hand you what they promised: it is now owed by noon tomorrow.",
		"[color=#80d080]Ari handed you 1 food, as promised.[/color]",
		"[color=#e07070]Ari broke their word to you: 1 food was owed.[/color]",
		"[color=#80d080]Ari handed you 1 food and made good a broken word.[/color]",
		"Ari and Bo make a promise: Bo owes Ari 2 coin by dusk tomorrow.",
		"[color=#e07070]You broke your word to Ari: 2 coin was owed.[/color]"]
	for i in should.size():
		if got[i] != should[i]:
			return "line %d reads \"%s\", not \"%s\"" % [i, got[i], should[i]]
	# the list: it follows only your own contracts, a miss moves the due time, a kept word closes the contract
	var book := {}
	for e in evs.slice(0, 3) + [evs[7]]:
		Promises.take(book, e, 3)
	if Promises.lines(book, 3, names, 81) != ["Ari owes you 1 food by dusk today."]:
		return "the list reads %s after the yes" % [Promises.lines(book, 3, names, 81)]
	if Promises.lines(book, 3, {}, 81) != ["Someone owes you 1 food by dusk today."]:
		return "the list reads %s for a villager whose name isn't known" % [Promises.lines(book, 3, {}, 81)]
	Promises.take(book, evs[3], 3)
	if Promises.lines(book, 3, names, 110) != ["Ari owes you 1 food by noon tomorrow."]:
		return "the list reads %s after the miss" % [Promises.lines(book, 3, names, 110)]
	var broke := book.duplicate(true)
	Promises.take(broke, evs[5], 3)
	if Promises.lines(broke, 3, names, 217) != ["[color=#e07070]Ari broke their word to you: 1 food is still owed.[/color]"]:
		return "the list reads %s after the breach" % [Promises.lines(broke, 3, names, 217)]
	Promises.take(broke, evs[6], 3)
	Promises.take(book, evs[4], 3)
	# come-2: a kept or mended word says so, with its time, for the rest of that day, then leaves the list
	if Promises.lines(book, 3, names, 210) != ["[color=#80d080]Ari handed you 1 food at 09:20, as promised.[/color]"] \
			or Promises.lines(broke, 3, names, 230) != ["[color=#80d080]Ari handed you 1 food late at 14:20 and made good their word.[/color]"]:
		return "a kept or mended word reads %s, %s that day" % [Promises.lines(book, 3, names, 210), Promises.lines(broke, 3, names, 230)]
	if Promises.lines(book, 3, names, 290) != []:
		return "a word kept the day before still reads %s" % [Promises.lines(book, 3, names, 290)]
	Promises.take(book, ev.call(17, "arrive", 4, 290, {"place": "woods"}), 3)
	Promises.take(broke, ev.call(17, "arrive", 4, 290, {"place": "woods"}), 3)
	if not book.is_empty() or not broke.is_empty():
		return "a kept or mended word leaves its contract in the list the next day: %s, %s" % [book, broke]
	var two := {}
	Promises.take(two, ev.call(30, "contract", 3, 81, {"parties": [3, 4], "with": 4, "clauses": [
			{"by": 3, "to": 4, "what": {"coin": 4}, "due": 252, "state": "open"},
			{"by": 4, "to": 3, "what": {"food": 1}, "due": 108, "state": "open"}]}), 3)
	if Promises.lines(two, 3, names, 81) != ["You owe Ari 4 coin by dusk tomorrow.", "Ari owes you 1 food by dusk today."]:
		return "the list reads %s with a clause each way" % [Promises.lines(two, 3, names, 81)]
	# due soon: only what you owe, once per clause and due time, from two hours before it falls due
	var told := {}
	var soon := [Promises.due_soon(two, 3, names, 239, told), Promises.due_soon(two, 3, names, 240, told),
			Promises.due_soon(two, 3, names, 241, told)]
	if soon != [[], ["[color=#e0b050]Due soon: you owe Ari 4 coin by dusk today.[/color]"], []]:
		return "due soon reads %s" % [soon]
	if Promises.due_soon(two, 3, names, 96, told) != [] or Promises.due_soon(two, 4, names, 96, {}) != \
			["[color=#e0b050]Due soon: you owe someone 1 food by dusk today.[/color]"]:
		return "due soon reads %s for what you are owed, or for the other side" % [Promises.due_soon(two, 4, names, 96, {})]
	Promises.take(two, ev.call(31, "missed", 3, 252, {"contract": 30, "clause": 0, "to": 4, "due": 360}), 3)
	if Promises.due_soon(two, 3, names, 350, told) != ["[color=#e0b050]Due soon: you owe Ari 4 coin by noon today.[/color]"]:
		return "a missed clause due again reads %s" % [Promises.due_soon(two, 3, names, 350, told)]
	if Promises.due_soon(two, 3, names, 361, told) != []:
		return "a clause past its due time is still said to be due soon"
	# G2: a villager's spoken promise to come: no goods, due at its bedtime, kept or broken by coming
	var come := [{"by": 4, "to": 3, "kind": "come", "what": {}, "due": 274, "state": "open", "event": null}]
	var vow := [
		ev.call(40, "contract", 4, 81, {"parties": [4, 3], "with": 3, "clauses": come, "proposed": 1, "vow": 39}),
		ev.call(41, "kept", 4, 250, {"contract": 40, "clause": 0, "to": 3, "gives": {}}),
		ev.call(42, "breach", 4, 275, {"contract": 40, "clause": 0, "to": 3, "owed": {}, "why": "late"}),
		ev.call(43, "mended", 4, 300, {"contract": 40, "clause": 0, "to": 3, "gives": {}, "breach": 42}),
		ev.call(44, "missed", 4, 274, {"contract": 40, "clause": 0, "to": 3, "due": 418, "why": "sick", "come": 1})]
	var vsaid: Array = vow.map(func(e): return Words.describe(e, who, names))
	var vshould := [
		"[color=#80d080]Ari and you make a promise: Ari owes you a visit at the latest by bedtime tomorrow.[/color]",
		"[color=#80d080]Ari came to find you, as promised.[/color]",
		"[color=#e07070]Ari broke their word to you: they never came.[/color]",
		"[color=#80d080]Ari came to find you late and made good a broken word.[/color]",
		"Ari couldn't come to you as they promised: it is now due by bedtime tomorrow."]
	for i in vshould.size():
		if vsaid[i] != vshould[i]:
			return "promise to come line %d reads \"%s\", not \"%s\"" % [i, vsaid[i], vshould[i]]
	var vb := {}
	Promises.take(vb, vow[0], 3)
	if Promises.lines(vb, 3, names, 81) != ["Ari owes you a visit at the latest by bedtime tomorrow."]:
		return "the list reads %s for a promise to come" % [Promises.lines(vb, 3, names, 81)]
	# plans-1 (engine 83): a promise to come with a place and a time says them, kept by meeting there or by waiting
	var meet := [{"by": 4, "to": 3, "kind": "come", "what": {}, "due": 111, "state": "open", "event": null,
			"at": 105, "place": "woods", "time": "dusk"}]  # plan-hours: the word is the clause's, its hour the villager's own
	var plan := [
		ev.call(50, "contract", 4, 81, {"parties": [4, 3], "with": 3, "clauses": meet, "proposed": 1, "vow": 49}),
		ev.call(51, "kept", 4, 108, {"contract": 50, "clause": 0, "to": 3, "gives": {}, "place": "woods"}),
		ev.call(52, "kept", 4, 115, {"contract": 50, "clause": 0, "to": 3, "gives": {}, "place": "woods", "alone": 1})]
	var psaid: Array = plan.map(func(e): return Words.describe(e, who, names))
	var pshould := [
		"[color=#80d080]Ari and you make a promise: Ari owes you a visit in the woods at dusk today.[/color]",
		"[color=#80d080]Ari met you in the woods, as promised.[/color]",
		"[color=#80d080]Ari waited for you in the woods for an hour, as promised.[/color]"]
	for i in pshould.size():
		if psaid[i] != pshould[i]:
			return "planned promise line %d reads \"%s\", not \"%s\"" % [i, psaid[i], pshould[i]]
	var pb := {}
	Promises.take(pb, plan[0], 3)
	if Promises.lines(pb, 3, names, 81) != ["Ari owes you a visit in the woods at dusk today."]:
		return "the list reads %s for a promise to meet" % [Promises.lines(pb, 3, names, 81)]
	Promises.take(pb, plan[2], 3)
	if Promises.lines(pb, 3, names, 116) != ["[color=#80d080]Ari waited for you in the woods at 19:10, as promised.[/color]"]:
		return "the list reads %s for a promise kept alone" % [Promises.lines(pb, 3, names, 116)]
	# plans-2a (engine 86): a meeting at a place your own line names is your word too
	var half: Dictionary = meet[0].duplicate(true)
	half.merge({"by": 3, "to": 4, "mine": 1}, true)
	var both: Dictionary = ev.call(60, "contract", 4, 81, {"parties": [4, 3], "with": 3, "clauses": [meet[0], half], "proposed": 1, "vow": 49})
	if Words.describe(both, who, names) != "[color=#80d080]Ari and you make a promise: Ari owes you a visit in the woods at dusk today; you owe Ari a visit in the woods at dusk today.[/color]":
		return "a meeting with your half reads \"%s\"" % Words.describe(both, who, names)
	var hb := {}
	Promises.take(hb, both, 3)
	if Promises.lines(hb, 3, names, 81) != ["You owe Ari a visit in the woods at dusk today.", "Ari owes you a visit in the woods at dusk today."]:
		return "the list reads %s for a meeting with your half" % [Promises.lines(hb, 3, names, 81)]
	var met := hb.duplicate(true)
	Promises.take(met, ev.call(61, "kept", 4, 108, {"contract": 60, "clause": 0, "to": 3, "gives": {}, "place": "woods"}), 3)
	Promises.take(met, ev.call(62, "kept", 3, 108, {"contract": 60, "clause": 1, "to": 4, "gives": {}, "place": "woods"}), 3)
	if Promises.lines(met, 3, names, 109) != ["[color=#80d080]Ari met you in the woods at 18:00, as promised.[/color]",
			"[color=#80d080]You met Ari in the woods at 18:00, as promised.[/color]"]:
		return "the list reads %s for a meeting kept by both" % [Promises.lines(met, 3, names, 109)]
	var stood := hb.duplicate(true)
	Promises.take(stood, ev.call(63, "kept", 4, 112, {"contract": 60, "clause": 0, "to": 3, "gives": {}, "place": "woods", "alone": 1}), 3)
	var mybreach: Dictionary = ev.call(64, "breach", 3, 112, {"contract": 60, "clause": 1, "to": 4, "owed": {}, "why": "wouldn't", "cost": 100, "mend": 1})
	Promises.take(stood, mybreach, 3)
	if Words.describe(mybreach, who, names) != "[color=#e07070]You broke your word to Ari: you never came.[/color]":
		return "standing Ari up reads \"%s\"" % Words.describe(mybreach, who, names)
	var red := "[color=#e07070]You broke your word to Ari: you never came.%s[/color]"
	for want in [[113, red % " Make good: find Ari by tomorrow's bedtime."], [150, red % " Make good: find Ari by bedtime today."], [290, red % ""]]:
		var seen: Array = Promises.lines(stood, 3, names, want[0])
		if not seen.has(want[1]):
			return "the list reads %s at tick %d after standing Ari up" % [seen, want[0]]
	var never := hb.duplicate(true)
	Promises.take(never, ev.call(65, "breach", 4, 112, {"contract": 60, "clause": 0, "to": 3, "owed": {}, "why": "wouldn't", "cost": 100}), 3)
	if Promises.lines(never, 3, names, 113) != ["[color=#e07070]Ari broke their word to you: they never came.[/color]"]:
		return "the list reads %s where Ari never came and you didn't either" % [Promises.lines(never, 3, names, 113)]
	Promises.take(never, ev.call(66, "kept", 3, 112, {"contract": 60, "clause": 1, "to": 4, "gives": {}, "place": "woods", "alone": 1}), 3)
	if Promises.lines(never, 3, names, 113) != ["[color=#e07070]Ari broke their word to you: they never came.[/color]",
			"[color=#80d080]You waited for Ari in the woods at 18:40, as promised.[/color]"]:
		return "the list reads %s where Ari never came and you waited" % [Promises.lines(never, 3, names, 113)]
	# plans-2b (engine 87): a promise to bring food to a place at a time, waited for alone, then handed over
	var bring := [{"by": 4, "to": 3, "kind": "hand", "what": {"food": 1}, "due": 114, "state": "open", "event": null,
			"at": 108, "place": "plaza", "time": "dusk"}]
	var bb2 := {}
	var brought: Dictionary = ev.call(70, "contract", 4, 81, {"parties": [4, 3], "with": 3, "clauses": bring, "proposed": 1, "bring": 69, "said": "Aye, I'll bring you a loaf."})
	Promises.take(bb2, brought, 3)
	if Promises.lines(bb2, 3, names, 81) != ["Ari owes you 1 food at the plaza at dusk today."]:
		return "the list reads %s for a promise to bring" % [Promises.lines(bb2, 3, names, 81)]
	Promises.take(bb2, ev.call(71, "missed", 4, 115, {"contract": 70, "clause": 0, "to": 3, "due": null, "why": "alone"}), 3)
	if Promises.lines(bb2, 3, names, 116) != ["Ari owes you 1 food when you next meet."]:
		return "the list reads %s for food brought and not collected" % [Promises.lines(bb2, 3, names, 116)]
	# E156-now (Wave D blueprint §2.2, catch C12): a missed word in the feed by its `why`, worded on your own events only
	# (the view keeps `why` only there): waited for alone, the body held, too sick; with no `why` and no due time
	# left, the one who owes couldn't find the other, and hands it over when the two next meet
	var miss := [
		ev.call(80, "missed", 3, 115, {"contract": 70, "clause": 0, "to": 4, "due": null, "why": "alone"}),
		ev.call(81, "missed", 3, 108, {"contract": 70, "clause": 0, "to": 4, "due": 252, "why": "held"}),
		ev.call(82, "missed", 3, 130, {"contract": 40, "clause": 0, "to": 4, "due": 274, "why": "held", "come": 1}),
		ev.call(83, "missed", 3, 72, {"contract": 70, "clause": 0, "to": 4, "due": 216, "why": "sick"}),
		ev.call(84, "missed", 3, 130, {"contract": 40, "clause": 0, "to": 4, "due": 274, "why": "sick", "come": 1}),
		ev.call(85, "missed", 3, 115, {"contract": 70, "clause": 0, "to": 4, "due": null}),
		ev.call(86, "missed", 4, 115, {"contract": 70, "clause": 0, "to": 3, "due": null}),
		ev.call(87, "missed", 4, 115, {"contract": 70, "clause": 0, "to": 3, "due": null, "why": "alone"}),
		ev.call(88, "missed", 4, 115, {"contract": 70, "clause": 0, "to": 7, "due": null}),
		ev.call(89, "missed", 4, 72, {"contract": 70, "clause": 0, "to": 3, "due": 216, "why": "sick"})]
	var msaid: Array = miss.map(func(e): return Words.describe(e, who, names))
	var mshould := [
		"You waited for Ari with what you promised, and Ari didn't come: you'll hand it over when you next meet.",
		"Your promise to Ari moved, as you were holding the body when it fell due: it is now owed by dusk tomorrow.",
		"Your promise to come to Ari moved, as you were holding the body when it fell due: it is now due by bedtime tomorrow.",
		"You were too sick to hand Ari what you promised: it is now owed by noon tomorrow.",
		"You were too sick to come to Ari as you promised: it is now due by bedtime tomorrow.",
		"You couldn't find Ari to hand over what you promised: you'll hand it over when you next meet.",
		"Ari couldn't find you to hand over what they promised: they'll hand it over when you next meet.",
		"Ari couldn't find you to hand over what they promised: they'll hand it over when you next meet.",
		"Ari couldn't find Bo to hand over what they promised: they'll hand it over when they next meet.",
		"Ari couldn't hand you what they promised: it is now owed by noon tomorrow."]
	for i in mshould.size():
		if msaid[i] != mshould[i]:
			return "missed line %d reads \"%s\", not \"%s\"" % [i, msaid[i], mshould[i]]
	Promises.take(bb2, ev.call(72, "kept", 4, 120, {"contract": 70, "clause": 0, "to": 3, "gives": {"food": 1}, "place": "plaza"}), 3)
	if Promises.lines(bb2, 3, names, 121) != ["[color=#80d080]Ari handed you 1 food at 20:00, as promised.[/color]"]:
		return "the list reads %s for food handed over at the next meeting" % [Promises.lines(bb2, 3, names, 121)]
	# come-2: the list quotes the time the villager named beside the world's deadline, and says when it was kept
	var vq := {}
	var told_vow: Dictionary = vow[0].duplicate(true)
	told_vow["data"]["said"] = "I'll come by this evening, Me."
	Promises.take(vq, told_vow, 3)
	if Promises.lines(vq, 3, names, 81) != ["Ari owes you a visit, at the latest by bedtime tomorrow. They said: \"I'll come by this evening, Me.\""]:
		return "the list reads %s for a promise to come with its words" % [Promises.lines(vq, 3, names, 81)]
	var bb := {}
	var tagged: Dictionary = vow[0].duplicate(true)
	tagged["data"]["said"] = "I'll come by [b]after work[/b][/color]."
	Promises.take(bb, tagged, 3)
	if Promises.lines(bb, 3, names, 81) != ["Ari owes you a visit, at the latest by bedtime tomorrow. They said: \"I'll come by [lb]b]after work[lb]/b][lb]/color].\""]:
		return "a villager's words in brackets read %s, not as said" % [Promises.lines(bb, 3, names, 81)]
	Promises.take(vq, vow[1], 3)
	if Promises.lines(vq, 3, names, 250) != ["[color=#80d080]Ari came to find you at 17:40, as promised.[/color]"]:
		return "the list reads %s for a promise to come kept" % [Promises.lines(vq, 3, names, 250)]
	Promises.take(vb, vow[2], 3)
	if Promises.lines(vb, 3, names, 275) != ["[color=#e07070]Ari broke their word to you: they never came.[/color]"]:
		return "the list reads %s for a broken promise to come" % [Promises.lines(vb, 3, names, 275)]
	if Promises.due_soon(vb, 4, names, 264, {}) != []:
		return "a broken promise to come is still said to be due soon"
	return ""


func _on_welcome(m: Dictionary) -> void:
	var act: Dictionary = m["verbs"]["act"]
	if not Promises.held(act) or not "settle" in act["action"]:
		return _fail("the welcome doesn't offer `later` and `settle`: start the server with --contracts (%s)" % [act.keys()])
	var slots := {}
	for k in act["later"]["due"]:
		slots[int(k)] = str(act["later"]["due"][k])
	if slots != Promises.SLOTS or me.ticks_per_day() != Promises.DAY:
		return _fail("the engine's due times are %s in a day of %d ticks, not the client's" % [slots, me.ticks_per_day()])
	god.control("step")


func _receipt(id: String) -> Dictionary:
	var ack: Dictionary = me.acks.get(id, {})
	if ack.get("status") != "applied":
		return {}
	for e in me.seen_events:
		if e["kind"] == "receipt" and not e["parents"].is_empty() and int(e["parents"][0]) == int(ack["event"]):
			return e
	return {}


func _on_tick(m: Dictionary) -> void:
	var v: Dictionary = m["view"]
	ticks += 1
	if v["asleep"]:
		return _fail("villager %d is asleep at tick %d: start the test at a waking hour" % [me.agent, int(v["tick"])])
	var near: Array = v.get("offer", {}).get("offer", [])
	match phase:
		0:  # someone awake in reach; walk up to whoever is at this place if nobody is
			if near.is_empty():
				var awake: Array = v["present"].filter(func(p): return not p["asleep"])
				if not awake.is_empty():
					me.walk(Vector2i(int(awake[0]["pos"][0]), int(awake[0]["pos"][1])))
			else:
				to = int(near[0])
				who = ""  # the list and every line name the villager as the server names them, never a pronoun
				for p in v["present"] + v.get("seen", []):
					if int(p["id"]) == to:
						who = str(p["name"])
				if who == "":
					return _fail("the view doesn't name villager %d, who is in reach" % to)
				if int(v["coin"]) < 5:
					return _fail("the body has under 5 coin to pay ahead with: %s" % [v])
				var dues := Promises.dues(int(v["tick"]))
				due = int(dues[0])
				sent = int(v["tick"])
				act_id = me.act("offer", to, "", "", "", -1, -1, {"coin": 5}, {}, Promises.later({}, {"food": 1}, due))
				phase = 1
		1:  # put to the villager with its promise; a yes comes with a contract, and the list shows what is owed
			var r := _receipt(act_id)
			if r.is_empty():
				if int(v["tick"]) - sent > 2:
					return _fail("no receipt for the offer")
			elif not r["data"].get("ok", false):
				if r["data"].get("why") in ["target not here", "target asleep"]:
					phase = 0
					return god.control("step")
				if not Words.WHY.has(str(r["data"].get("why", ""))):
					return _fail("the offer was refused with a reason the client has no words for: %s" % [r["data"]])
				print("offer refused by a limit: %s" % Words.describe(r, me.me, {to: who}))
				return _pass()
			else:
				var offered: Array = me.seen_events.filter(func(e): return e["kind"] == "offered" and int(e["actor"]) == me.agent \
						and int(e["tick"]) >= sent)
				if offered.is_empty() or not offered[0]["data"].has("later") or int(offered[0]["data"]["later"]["due"]) != due:
					return _fail("the offer wasn't put with its promise: %s" % [offered])
				var line := Words.describe(offered[0], me.me, {to: who})
				if not line.begins_with("You offer %s 5 coin now for 1 food by " % who):
					return _fail("the offer reads \"%s\"" % line)
				var reply: Array = me.seen_events.filter(func(e): return e["kind"] == "reply" and int(e["actor"]) == to \
						and int(e["tick"]) >= sent and int(e["data"]["with"]) == me.agent and e["data"].has("answer"))
				if reply.is_empty():
					if int(v["tick"]) - sent > 4:
						return _fail("no answer to the offer within 4 ticks")
				else:
					var book := {}
					for e in me.seen_events:
						Promises.take(book, e, me.agent)
					var list := Promises.lines(book, me.agent, {to: who}, int(v["tick"]))
					var yes := str(reply[0]["data"]["answer"]) == "yes"
					var made: Array = me.seen_events.filter(func(e): return e["kind"] == "contract" and int(e["tick"]) >= sent)
					if yes != (not made.is_empty()) or yes != (list == ["%s owes you 1 food %s." % [who, Promises.when(due, int(v["tick"]))]]):
						return _fail("answer %s, contract %s, and the list reads %s" % [reply[0]["data"]["answer"], made, list])
					print("offered %d 5 coin now for 1 food later at tick %d, answered %s; the list: %s" % [to, sent,
							reply[0]["data"]["answer"], list])
					if yes:
						print(Words.describe(made[0], me.me, {to: who}))
					return _pass()
	if ticks > 200:
		return _fail("nobody awake in reach to trade with in 200 ticks (phase %d)" % phase)
	god.control("step")


func _pass() -> void:
	done = true
	quit(0)


func _fail(why: String) -> void:
	if done:
		return
	done = true
	printerr(why)
	quit(1)


func _process(_delta: float) -> bool:
	if done:
		return true
	god.poll()
	me.poll()
	if Time.get_ticks_msec() - started > 60000:
		_fail("timed out after %d ticks" % ticks)
	return false
