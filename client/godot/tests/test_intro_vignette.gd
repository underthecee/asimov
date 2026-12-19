# Headless, no server:  godot --headless --path client/godot --script res://tests/test_intro_vignette.gd
# The opening vignette (intro_vignette.gd; Client Track 2): when it opens (on in a browser, on the desktop only with
# --intro 1, never beside --brief 1 there, never with --no-intro, --intro 0, --clean, --off or a launch the arrival
# card is kept off for), what it says from the snapshot alone (the day, who you are, your trade, the hook most
# pressing first, the last thing remembered said to you with the words said aloud in it kept as they were said), the
# three beats and the button; putting it away by the button, Enter, Space or Esc (dismissed
# once, the fade, keys held back while it is open, a click on the card stopped while it is open and the map's once it
# is put away, through the fade), a backlog chunk after it never opening it again; centred and
# whole at 1280x800 and 1024x640, its words at 7:1 and 4.5:1 on the plate, and no Control in it that takes the keys.
extends SceneTree

const Intro := preload("res://scripts/intro_vignette.gd")
const Deck := preload("res://scripts/task_deck.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Game := preload("res://scripts/game_rules.gd")
const Look := preload("res://scripts/game_look.gd")
const PER_DAY := 144
const NAMES := {3: "Roellen Kaorri", 5: "Nebane Kaorri", 6: "Saro Talenba", 8: "Mianro Talenba", 9: "Rodelu Kaorri"}

var bad := []
var gone := []   # one per dismissed
var ui: Control
var welcome := {}


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func fixture() -> Dictionary:
	## The arrival fixture (tests/fixtures/arrival-welcome.json) as the snapshot ctl_inhabitant builds.
	var w: Dictionary = welcome
	return Deck.make_snap(w["world"]["me"], w["view"], [], {}, int(w["world"]["ticks_per_day"]), w["world"]["family"])


func snap(role := "farmer", extra := {}, events := [], me_extra := {}) -> Dictionary:
	var me := {"id": 0, "name": "Anis Kaorri", "role": role, "family": 0, "home": "home_0"}
	me.merge(me_extra, true)
	var v := {"tick": 60, "place": "plaza", "route": null, "asleep": false, "hunger": 100, "food": 3, "coin": 9,
			"food_price": 5, "present": [], "seen": [], "kin": [], "asks": [], "offer": {}}
	v.merge(extra, true)
	return Deck.make_snap(me, v, events, NAMES, PER_DAY, [])


func key(code: Key, echo := false, ctrl := false) -> InputEventKey:
	var k := InputEventKey.new()
	k.keycode = code
	k.physical_keycode = code
	k.pressed = true
	k.echo = echo
	k.ctrl_pressed = ctrl
	return k


func label(iv, n: String) -> Label:
	return iv.find_child(n, true, false) as Label


func click_at(at: Vector2) -> void:
	## A left click at `at` (screen pixels) as the window would send it: down, then up (so no Control keeps the pointer).
	for down in [true, false]:
		var e := InputEventMouseButton.new()
		e.button_index = MOUSE_BUTTON_LEFT
		e.pressed = down
		e.position = at
		e.global_position = at
		root.push_input(e)


func _init() -> void:
	var f := FileAccess.open("res://tests/fixtures/arrival-welcome.json", FileAccess.READ)
	welcome = JSON.parse_string(f.get_as_text())
	_test_enabled()
	_test_content()
	_test_recent()
	_test_hooks()
	ui = Control.new()
	ui.size = Vector2(1280, 800)
	root.add_child(ui)
	await process_frame
	await _test_card()
	await _test_dismiss()
	await _test_parents()
	if bad.is_empty():
		print("intro vignette: ok (when it opens, the words from the snapshot, the hook ladder, the beats and the button, " +
				"Enter/Space/Esc/click and the fade, centred at 1280x800 and 1024x640, 7:1 and 4.5:1, no key-takers)")
	else:
		for x in bad:
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)


func _test_enabled() -> void:
	# main.gd's parsed arguments (with web_args' query merged in)
	check(Intro.enabled({}, true, true), "a browser's clean view")
	check(not Intro.enabled({}, false, true), "the desktop by default")
	check(not Intro.enabled({}, true, false) and not Intro.enabled({"intro": "1"}, false, false), "outside the clean view")
	check(Intro.enabled({"intro": "1"}, false, true) and Intro.enabled({"inhabit": "3", "intro": "1"}, false, true), "--intro 1")
	check(Intro.enabled({"intro=1": "--inhabit", "inhabit": "3"}, false, true), "--intro=1 as main.gd keeps it")
	check(not Intro.enabled({"inhabit": "0", "brief": "1"}, false, true), "beside --brief 1 (test_arrival_backlog's launch)")
	check(not Intro.enabled({"inhabit": "0", "brief": "1", "intro": "1"}, false, true), "--intro 1 beside --brief 1 on the desktop")
	check(Intro.enabled({"inhabit": "0", "brief": "0", "intro": "1"}, false, true), "--brief 0 isn't the arrival card's launch")
	for off in [{"intro": "0"}, {"intro": "false"}, {"no-intro": "1"}, {"no-intro": "--inhabit"}, {"clean": "1"}, {"off": "1"}]:
		check(not Intro.enabled(off, true, true), "on with %s" % off)
	for k in Card.OFF:
		check(not Intro.enabled({k: "1"}, true, true) and not Intro.enabled({k: "x", "intro": "1"}, false, true), "on with --%s" % k)
	# the raw command line
	var cl := func(words: Array) -> PackedStringArray: return PackedStringArray(words)
	check(not Intro.enabled(cl.call(["--inhabit", "0", "--brief", "1"]), false, true), "the arrival backlog's command line")
	check(Intro.enabled(cl.call(["--inhabit", "3", "--intro", "1"]), false, true), "--intro 1 on the command line")
	check(Intro.enabled(cl.call(["--intro=1"]), false, true) and Intro.enabled(cl.call(["--inhabit", "3", "--intro=yes"]), false, true),
			"--intro=1 on the command line")
	check(Intro.enabled(cl.call([]), true, true) and Intro.enabled(cl.call(["--inhabit", "3"]), true, true), "a browser, no flags")
	for words in [["--no-intro"], ["--inhabit", "3", "--no-intro"], ["--intro", "0"], ["--intro=0"], ["--clean"], ["--off"],
			["--screenshot", "x.png"], ["--deal", "4"], ["--panels"]]:
		check(not Intro.enabled(cl.call(words), true, true), "on with %s" % [words])
	check(not Intro.enabled(cl.call(["--intro", "1"]), true, false), "a command line outside the clean view")
	check(Intro.flags(cl.call(["--a", "1", "--b", "--c=x", "--d"])) == {"a": "1", "b": "1", "c": "x", "d": "1"},
			"flags: %s" % Intro.flags(cl.call(["--a", "1", "--b", "--c=x", "--d"])))
	check(Intro.flags(["--intro", "1", "stray"]) == {"intro": "1"}, "flags from an Array")


func _test_content() -> void:
	var c := Intro.content(fixture(), 0)
	check(c["header"] == "DAY 1 · AORANGI" and c["name"] == "Anis Kaorri" and c["role"] == "crafter", "who: %s" % c)
	check(c["role_tag"] == "CRAFTER · THE WORKSHOP" and c["role_line"] == Intro.ROLE_LINES["crafter"], "the trade: %s" % c)
	check(c["where"] == "10:00 · at the plaza", "where: %s" % c["where"])
	check(c["hook"] == {"kind": "trade", "label": "YOUR TRADE", "text": "Work at the workshop bench. You carry 3 food and 9 coin.",
			"target": {"place": "workshop"}}, "the fixture's hook: %s" % c["hook"])
	check(c["memory"] == "Last you remember: talked with Tariel Talenba at the plaza, 09:50.", "the last thing remembered: %s" % c["memory"])
	check(c["beats"] == Intro.BEATS and c["cta"] == "Step into Aorangi", "the beats and the button")
	check(Intro.BEATS.map(func(b): return b[0]) == ["Move & Click", "Speak Freely", "Keep Your Word"], "the three beats")
	# every trade said its own way, at its own place; anyone else still somebody
	var tags := {}
	for role in ["farmer", "trader", "woodcutter", "guard", "crafter", "healer", "child", "elder"]:
		var line := Intro.role_line(role)
		check(line != Intro.ROLE_LINE_ELSE and line.length() > 30 and not tags.has(line), "%s's line: %s" % [role, line])
		tags[line] = true
		check(Intro.role_tag(role) == "%s · THE %s" % [role.to_upper(), Deck.role_place(role).to_upper()], "%s's tag" % role)
	check(Intro.role_line("smith") == Intro.ROLE_LINE_ELSE and Intro.role_tag("") == "VILLAGER · AORANGI", "an unknown trade")
	var nobody := Intro.content(snap("farmer", {}, [], {"name": ""}), 0)
	check(nobody["name"] == "A villager", "no name: %s" % nobody["name"])
	# the day, asleep, on the road
	check(Intro.day_header(150, PER_DAY) == "DAY 2 · AORANGI" and Intro.day_header(0, PER_DAY) == "DAY 1 · AORANGI", "the day")
	var me := {"home": "home_0"}
	check(Intro.where_line({"asleep": true, "place": "home_0"}, me, 0, PER_DAY) == "00:00 · asleep at your home", "asleep")
	check(Intro.where_line({"place": null, "route": {"to": "market"}}, me, 72, PER_DAY) == "12:00 · walking to the market", "walking")
	check(Intro.carry_line({"food": 2, "coin": 5, "goods": {"wood": 3, "remedy": 0, "hoe": 1}}) == "You carry 2 food, 5 coin, 1 hoe and 3 wood.",
			"what you carry: %s" % Intro.carry_line({"food": 2, "coin": 5, "goods": {"wood": 3, "remedy": 0, "hoe": 1}}))
	check(Intro.carry_line({"food": 0, "coin": 4}) == "You carry no food and 4 coin." and Intro.carry_line({}) == "You carry no food and no coin.",
			"carrying nothing: %s" % Intro.carry_line({"food": 0, "coin": 4}))
	check(Intro.recent_line({"recent": []}) == "" and Intro.recent_line({}) == "", "nothing remembered")
	check(Intro.recent_line({"recent": ["woke up"]}) == "Last you remember: woke up.", "a line with no time")


func _test_recent() -> void:
	# Wave E playtest §3.8: the resume card printed a first-person note into its second-person line ("Last you remember:
	# Islende Lenlenlu said to me: ..."). The note's first person is said to you, what was said aloud is kept word for
	# word, and a note with no first person in it reads as it was. The notes as the engine words them (sim._note's
	# callers), each with the line the card shows.
	var cases := [
		["21:40 Islende Lenlenlu said to me: \"Good to see you.\"",
				"Last you remember: Islende Lenlenlu said to you: \"Good to see you.\", 21:40."],
		# the words said aloud hold I, me, my, we and our, and stay as they were said
		["21:40 Islende Lenlenlu said to me: \"I told my sister to meet me here. We'll bring our bread.\"",
				"Last you remember: Islende Lenlenlu said to you: \"I told my sister to meet me here. We'll bring our bread.\", 21:40."],
		["09:10 I said to Saro Talenba: \"Can you spare me a loaf? My family is hungry.\"",
				"Last you remember: you said to Saro Talenba: \"Can you spare me a loaf? My family is hungry.\", 09:10."],
		["09:20 I told Saro Talenba: \"I'll pay you back, I promise.\"",
				"Last you remember: you told Saro Talenba: \"I'll pay you back, I promise.\", 09:20."],
		["10:30 Saro Talenba came to me and said: \"Do you have any food to spare me?\"",
				"Last you remember: Saro Talenba came to you and said: \"Do you have any food to spare me?\", 10:30."],
		["19:00 Saro Talenba (#6) told me: Roellen Kaorri said to Saro Talenba: \"Mind the well, I beg you.\", but nothing changed hands",
				"Last you remember: Saro Talenba told you: Roellen Kaorri said to Saro Talenba: \"Mind the well, I beg you.\", but nothing changed hands, 19:00."],
		# a thought, in the mind's own words, is quoted as one
		["09:50 I thought: I'll buy.", "Last you remember: you thought: \"I'll buy.\", 09:50."],
		# deeds and what came of them
		["10:00 Saro Talenba gave me 2 food", "Last you remember: Saro Talenba gave you 2 food, 10:00."],
		["10:00 gave 2 food to Saro Talenba", "Last you remember: gave 2 food to Saro Talenba, 10:00."],
		["11:00 Saro Talenba gave me 1 food when I asked", "Last you remember: Saro Talenba gave you 1 food when you asked, 11:00."],
		["11:10 Saro Talenba asked me for food, and I said no", "Last you remember: Saro Talenba asked you for food, and you said no, 11:10."],
		["11:20 I asked Saro Talenba for 1 wood", "Last you remember: you asked Saro Talenba for 1 wood, 11:20."],
		["11:30 Saro Talenba turned down my offer of 2 coin for 1 food",
				"Last you remember: Saro Talenba turned down your offer of 2 coin for 1 food, 11:30."],
		["12:00 I owe Saro Talenba nothing now; I no longer mean to: check on my family",
				"Last you remember: you owe Saro Talenba nothing now; you no longer mean to: check on your family, 12:00."],
		["12:10 couldn't find Saro Talenba to hand over the 2 food I owe; I'll try again by noon",
				"Last you remember: couldn't find Saro Talenba to hand over the 2 food you owe; you'll try again by noon, 12:10."],
		["12:20 borrowed 1 food from Saro Talenba; I owe them 3 coin by dusk",
				"Last you remember: borrowed 1 food from Saro Talenba; you owe them 3 coin by dusk, 12:20."],
		["12:30 Saro Talenba paid me 2 coin toward the 5 coin they owe me; they still owe me 3 coin",
				"Last you remember: Saro Talenba paid you 2 coin toward the 5 coin they owe you; they still owe you 3 coin, 12:30."],
		["13:00 Saro Talenba promised to come and find me by dusk and didn't come",
				"Last you remember: Saro Talenba promised to come and find you by dusk and didn't come, 13:00."],
		["13:10 didn't hand Saro the 2 food I promised by dusk because I was hungry and had no food and no way to buy any",
				"Last you remember: didn't hand Saro the 2 food you promised by dusk because you were hungry and had no food and no way to buy any, 13:10."],
		["13:20 waited for Saro at dusk with the 2 food I promised, and Saro didn't come; I'll hand it over when we next meet",
				"Last you remember: waited for Saro at dusk with the 2 food you promised, and Saro didn't come; you'll hand it over when you next meet, 13:20."],
		["14:00 my hoe wore out while working", "Last you remember: your hoe wore out while working, 14:00."],
		["14:10 a fire burned our food stores", "Last you remember: a fire burned your food stores, 14:10."],
		["14:20 Saro Talenba ate from my food", "Last you remember: Saro Talenba ate from your food, 14:20."],
		["15:00 Saro Talenba came to see me at home", "Last you remember: Saro Talenba came to see you at home, 15:00."],
		["15:10 gave Saro Talenba my remedy for the sickness", "Last you remember: gave Saro Talenba your remedy for the sickness, 15:10."],
		["16:00 I left before Saro Talenba answered my offer", "Last you remember: you left before Saro Talenba answered your offer, 16:00."],
		["17:00 heard people say about Saro Talenba, whom I've never met: Saro Talenba stole food from Roellen Kaorri",
				"Last you remember: heard people say about Saro Talenba, whom you've never met: Saro Talenba stole food from Roellen Kaorri, 17:00."],
		["18:00 Saro Talenba offered me 2 food, but I had left before it was handed over. Nothing changed hands.",
				"Last you remember: Saro Talenba offered you 2 food, but you had left before it was handed over. Nothing changed hands, 18:00."],
		["18:10 said I would pass Saro Talenba's words on to Roellen Kaorri",
				"Last you remember: said you would pass Saro Talenba's words on to Roellen Kaorri, 18:10."],
		["18:20 Saro Talenba worked in the field for me", "Last you remember: Saro Talenba worked in the field for you, 18:20."],
		# a villager may be named Mine (params._name: "mi" + "ne"); a name is never a pronoun
		["15:30 Mine Kaorri paid 2 coin toward my hoe", "Last you remember: Mine Kaorri paid 2 coin toward your hoe, 15:30."],
		# no first person: as it was, never a word inside a word ("home", "meet", "Islende")
		["07:20 went to see Roellen Kaorri at home", "Last you remember: went to see Roellen Kaorri at home, 07:20."],
		["08:10 talked with Islende Lenlenlu at the plaza", "Last you remember: talked with Islende Lenlenlu at the plaza, 08:10."],
	]
	var mine := RegEx.new()
	mine.compile("\\b(?:I|I'm|I'll|I'd|I've|me|my|mine|myself|we|us|our|ours|ourselves)\\b")
	for c in cases:
		var got := Intro.recent_line({"recent": ["07:00 woke up", c[0]]})
		check(got == c[1], "the card's line for \"%s\":\n      %s\n want %s" % [c[0], got, c[1]])
		check(got.length() <= Intro.LINE_MAX and not got.ends_with("…"), "a test line cut short: %s" % got)
		var note := str(c[0]).substr(6)
		var q := note.find("\"")
		if q >= 0:  # what was said aloud, word for word
			var said := note.substr(q, note.rfind("\"") - q + 1)
			check(got.contains(said), "the words said were changed: %s in %s" % [said, got])
		var a := got.find("\"")
		var outside := got if a < 0 else got.left(a) + got.substr(got.rfind("\"") + 1)
		check(mine.search(outside) == null, "a first person left outside what was said: %s" % got)
	# what was said is found from the first quote to the last, so a quote inside it is never taken for its end; a cut
	# that left it open keeps all of it after the quote
	check(Intro.said_to_you("Saro Talenba said to me: \"He said \"me\" to me, my friend.\"")
			== "Saro Talenba said to you: \"He said \"me\" to me, my friend.\"", "a quote in a quote")
	check(Intro.said_to_you("Saro Talenba said to me: \"I need my") == "Saro Talenba said to you: \"I need my", "an open quote")
	check(Intro.said_to_you("Saro Talenba said to me: \"I'm off.\", but nothing changed hands")
			== "Saro Talenba said to you: \"I'm off.\", but nothing changed hands", "words after the quote")
	# a sentence it begins starts with a capital; a curly apostrophe stays curly; an empty thought
	check(Intro.said_to_you("I left early. I'll be back by dusk") == "you left early. You'll be back by dusk",
			"a sentence begun: %s" % Intro.said_to_you("I left early. I'll be back by dusk"))
	check(Intro.said_to_you("I’ll hand it over") == "you’ll hand it over" and Intro.said_to_you("I thought: ") == "you thought",
			"a curly apostrophe, an empty thought")
	check(Intro.said_to_you("I am late and I was hungry") == "you are late and you were hungry", "I am, I was")
	# the card itself: its memory line, from a resumed body's notes
	var resumed := snap("farmer", {"recent": ["21:30 woke up", "21:40 Islende Lenlenlu said to me: \"Good to see you.\""]})
	check(Intro.content(resumed, 0)["memory"] == "Last you remember: Islende Lenlenlu said to you: \"Good to see you.\", 21:40.",
			"the resumed card's memory: %s" % Intro.content(resumed, 0)["memory"])
	var iv = Intro.new()
	iv.populate(resumed, 0)
	check(label(iv, "Memory").visible and label(iv, "Memory").text == "Last you remember: Islende Lenlenlu said to you: \"Good to see you.\", 21:40.",
			"the card's memory label: %s" % label(iv, "Memory").text)
	iv.free()


func _test_hooks() -> void:
	# every tier present, then each taken away in turn: the hook is always the most pressing left
	var owed := {"id": 500, "tick": 40, "kind": "contract", "actor": 5, "data": {"clauses": [
			{"by": 5, "to": 0, "kind": "hand", "what": {"coin": 6}, "due": 108, "state": "open"}]}}
	var owe := {"id": 510, "tick": 41, "kind": "contract", "actor": 0, "data": {"clauses": [
			{"by": 0, "to": 8, "kind": "hand", "what": {"coin": 3}, "due": 216, "state": "open"}]}}
	var c2 := {"id": 520, "tick": 42, "kind": "contract", "actor": 0, "data": {"clauses": [
			{"by": 0, "to": 9, "kind": "hand", "what": {"food": 1}, "due": 50, "state": "open"}]}}
	var breach := {"id": 521, "tick": 50, "kind": "breach", "actor": 0, "data": {"contract": 520, "clause": 0, "to": 9}}
	var ask := {"from": 6, "name": "Saro Talenba", "action": "give_food", "until": 90, "says": "Could you spare a loaf?"}
	var events := [owed, owe, c2, breach]
	var v := {"asks": [ask], "sick": 2, "present": [{"id": 9, "name": "Rodelu Kaorri", "kin": true, "asleep": false, "sick": true}],
			"hunger": 700, "food": 0, "need": ["wood"], "prices": {"wood": 4}, "stall": {"wood": 0}}
	var notes := {"notes": "# Anis\n- Roellen (#3) asked after the harvest.\n- Promised Saro two loaves by dusk.\n\n"}
	var h := Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "promise" and h["label"] == "A PROMISE OWED TO YOU" and h["text"] == "Nebane Kaorri owes you 6 coin by dusk today."
			and h["target"] == {"agent_id": 5}, "1, owed to you: %s" % h)
	events.erase(owed)
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "promise" and h["label"] == "A PROMISE YOU MADE" and h["text"] == "You owe Mianro Talenba 3 coin by noon tomorrow."
			and h["target"] == {"agent_id": 8}, "1, owed by you: %s" % h)
	events.erase(owe)
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "word" and h["label"] == "A WORD YOU BROKE" and h["text"].begins_with("You broke your word to Rodelu Kaorri")
			and h["target"] == {"agent_id": 9}, "1, a word broken: %s" % h)
	events.erase(breach)
	events.erase(c2)
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "ask" and h["label"] == "SOMEONE IS ASKING" and h["text"] == Game.ask_prompt({"asks": [ask]})["line"]
			and h["target"] == {"agent_id": 6}, "1, an ask: %s" % h)
	v.erase("asks")
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "sick" and h["label"] == "FEVER" and h["text"] == "You have a fever, 2 days left of it. A remedy would help; the market may have one."
			and h["target"] == {"place": "market"}, "2, your fever: %s" % h)
	v.erase("sick")
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "sick" and h["label"] == "KIN IN NEED" and h["text"] == "Rodelu Kaorri, your kin, is feverish."
			and h["target"] == {"agent_id": 9}, "2, kin feverish: %s" % h)
	v.erase("present")
	h = Intro.opening_hook(snap("crafter", v, events, notes), 0)
	check(h["kind"] == "memory" and h["label"] == "ON YOUR MIND" and h["text"] == "Promised Saro two loaves by dusk." and h["target"].is_empty(),
			"2, your notes: %s" % h)
	h = Intro.opening_hook(snap("crafter", v, events, {"records": [{"text": "Saro Talenba (#6) still owes me a loaf."}, {"text": ""}]}), 0)
	check(h["kind"] == "memory" and h["text"] == "Saro Talenba still owes me a loaf.", "2, your records, ids left out: %s" % h)
	h = Intro.opening_hook(snap("crafter", v, events, {"memory": ["The well froze.", "  "]}), 0)
	check(h["text"] == "The well froze.", "2, your memory: %s" % h)
	h = Intro.opening_hook(snap("crafter", v, events), 0)
	check(h["kind"] == "food" and h["label"] == "HUNGER"
			and h["text"] == "You're hungry, and you carry no food. Food sells for 5 coin at the market." and h["target"] == {"place": "market"},
			"3, hunger: %s" % h)
	v.erase("hunger")
	v["food"] = 2
	h = Intro.opening_hook(snap("crafter", v, events), 0)
	check(h["kind"] == "need" and h["label"] == "SHORT OF WOOD"
			and h["text"] == "Your work needs wood today, and you have none. It sells for 4 coin at the market. The stall here has none left."
			and h["target"] == {"place": "market"}, "3, a good your trade lacks: %s" % h)
	v.erase("need")
	h = Intro.opening_hook(snap("crafter", v, events), 0)
	check(h["kind"] == "trade" and h["text"] == "Work at the workshop bench. You carry 2 food and 9 coin.", "4, your trade: %s" % h)
	h = Intro.opening_hook(snap("child", v, events), 0)
	check(h["kind"] == "trade" and h["text"].begins_with("Spend the day at the plaza.") and h["target"] == {"place": "plaza"}, "4, a child: %s" % h)
	# a neighbour's fever beside you counts; a sleeper's or a stranger's out of sight doesn't
	h = Intro.opening_hook(snap("farmer", {"present": [{"id": 6, "name": "Saro Talenba", "kin": false, "asleep": false, "sick": true}]}), 0)
	check(h["label"] == "A NEIGHBOUR IN NEED" and h["text"] == "Saro Talenba is feverish, here beside you.", "a neighbour's fever: %s" % h)
	h = Intro.opening_hook(snap("farmer", {"present": [{"id": 6, "name": "Saro Talenba", "kin": false, "asleep": true, "sick": true}]}), 0)
	check(h["kind"] == "trade", "a sleeping neighbour's fever: %s" % h)
	# long words are cut to a glance
	h = Intro.opening_hook(snap("farmer", {}, [], {"notes": "x".repeat(400)}), 0)
	check(h["text"].length() == Intro.LINE_MAX and h["text"].ends_with("…"), "a long note: %d" % h["text"].length())


func _test_card() -> void:
	var iv = Intro.new()
	iv.dismissed.connect(func(): gone.append(true))
	ui.add_child(iv)
	check(not iv.is_open() and not iv.visible and iv.content_now().is_empty(), "open before populate")
	var face := ImageTexture.create_from_image(Image.create(16, 16, false, Image.FORMAT_RGBA8))
	iv.populate(fixture(), 0, face)
	check(iv.is_open() and iv.visible and iv.fade_alpha() == 0.0, "populate didn't open it, fading in")
	iv._process(Intro.FADE_IN_S / 2.0)
	check(iv.fade_alpha() > 0.0 and iv.fade_alpha() < 1.0 and iv.is_open(), "half way in: %s" % iv.fade_alpha())
	iv._process(Intro.FADE_IN_S)
	check(iv.fade_alpha() == 1.0 and iv.modulate.a == 1.0, "faded in: %s" % iv.fade_alpha())
	# the words, from the snapshot
	var c: Dictionary = iv.content_now()
	check(label(iv, "Header").text == "DAY 1 · AORANGI" and label(iv, "Name").text == "Anis Kaorri", "the card's header and name")
	check(label(iv, "RoleTag").text == "CRAFTER · THE WORKSHOP" and label(iv, "Where").text == "10:00 · at the plaza", "the trade's tag")
	check(label(iv, "RoleLine").text == c["role_line"] and label(iv, "HookLabel").text == "YOUR TRADE"
			and label(iv, "HookText").text == c["hook"]["text"], "the trade and the hook")
	check(label(iv, "Memory").visible and label(iv, "Memory").text == c["memory"], "the last thing remembered")
	for i in 3:
		check(label(iv, "Beat%d" % i).text == Intro.BEATS[i][0], "beat %d" % i)
	var btn := iv.find_child("StepInBtn", true, false) as Button
	check(btn != null and btn.text == "Step into Aorangi" and btn.focus_mode == Control.FOCUS_NONE, "the button")
	var tex := iv.find_child("RoleTexture", true, false) as TextureRect
	check(tex.visible and tex.texture == face and tex.texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST, "the portrait texture")
	check((iv.find_child("Portrait", true, false) as Control).texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST, "the portrait's frame")
	# nothing in it takes the keys; the pointer stops at it while it is open
	var all: Array = iv.find_children("*", "Control", true, false)
	all.append(iv)
	check(all.size() > 20 and all.all(func(x): return x.focus_mode == Control.FOCUS_NONE), "a Control in the vignette takes the keys")
	check(iv.find_children("*", "BaseButton", true, false).size() == 1, "one button")
	check(iv.mouse_filter == Control.MOUSE_FILTER_STOP, "a click around the card walks the body under it")
	# the colours: on the plate at its most see-through, over white; the hook's inset; the button
	var plate := Look.plate_under(Color.WHITE)
	var card := iv.find_child("Card", true, false) as PanelContainer
	var sb := card.get_theme_stylebox("panel") as StyleBoxFlat
	check(sb.bg_color.a >= Look.PLATE_ALPHA - 0.001 and sb.bg_color.r == Look.INK.r, "the card's plate")
	for n in ["Name", "RoleLine", "Beat0", "Beat1", "Beat2"]:
		check(Look.contrast(label(iv, n).get_theme_color("font_color"), plate) >= 7.0, "%s under 7:1" % n)
	for n in ["Header", "RoleTag", "HookLabel"]:
		check(Look.contrast(label(iv, n).get_theme_color("font_color"), plate) >= 7.0, "%s's gold under 7:1" % n)
	for n in ["Where", "Hint"]:
		check(Look.contrast(label(iv, n).get_theme_color("font_color"), plate) >= 4.5, "%s under 4.5:1" % n)
	var inset := plate.blend((iv.find_child("Hook", true, false) as PanelContainer).get_theme_stylebox("panel").bg_color)
	check(Look.contrast(label(iv, "HookText").get_theme_color("font_color"), inset) >= 7.0, "the hook under 7:1")
	check(Look.contrast(label(iv, "Memory").get_theme_color("font_color"), inset) >= 4.5, "the memory under 4.5:1")
	for fill in [Look.DOCK_BRACKET, Intro.CTA_HOVER, Intro.CTA_PRESSED]:
		check(Look.contrast(Look.INK, fill) >= 7.0, "the button's words on %s" % fill)
	# centred and whole on both screens, over a scrim that covers it all
	for size in [Vector2(1280, 800), Vector2(1024, 640)]:
		ui.size = size
		await process_frame
		await process_frame
		iv._process(0.0)
		await process_frame
		iv._process(0.0)
		var r: Rect2 = card.get_global_rect()
		var mid := r.get_center()
		check(absf(mid.x - size.x / 2.0) <= 2.0 and absf(mid.y - size.y / 2.0) <= 2.0, "%s: the card isn't centred: %s" % [size, r])
		check(r.position.x >= 8.0 and r.position.y >= 8.0 and r.end.x <= size.x - 8.0 and r.end.y <= size.y - 8.0, "%s: the card %s spills" % [size, r])
		check(r.size.x <= Intro.CARD_W + 0.5 and r.size.x >= 400.0, "%s: the card is %s wide" % [size, r.size.x])
		check((iv.find_child("Scrim", true, false) as Control).get_global_rect() == Rect2(Vector2.ZERO, size), "%s: the scrim" % size)
		var bt: Rect2 = btn.get_global_rect()
		check(r.encloses(bt) and bt.size.y >= 30.0 and bt.size.x >= 180.0, "%s: the button %s" % [size, bt])
		# a trade's line is one line on the card, and each beat's hint one line in its third
		var room: float = label(iv, "RoleLine").size.x
		check(room >= 500.0, "%s: the card's text is %s wide" % [size, room])
		for line in Intro.ROLE_LINES.values() + [Intro.ROLE_LINE_ELSE]:
			check(Look.width(line, Look.FS) <= room, "%s: a trade's line wraps: %s" % [size, line])
		for i in 3:
			var hint := label(iv, "BeatHint%d" % i)
			check(hint.text == Intro.BEATS[i][1] and Look.width(hint.text, Look.FS_SMALL) <= hint.size.x,
					"%s: beat %d's hint wraps in %s" % [size, i, hint.size.x])
	ui.size = Vector2(1280, 800)
	iv.free()


func _test_dismiss() -> void:
	var iv = Intro.new()
	iv.dismissed.connect(func(): gone.append(true))
	ui.add_child(iv)
	gone.clear()
	iv.populate(fixture(), 0)
	check(not (iv.find_child("RoleTexture", true, false) as Control).visible, "a portrait texture that wasn't given")
	iv._process(1.0)
	# other keys are held back while it is open: no walking under the card; a chord or an F-key passes
	check(iv.handle_key(key(KEY_W)) and iv.is_open() and gone.is_empty(), "W while open")
	check(not iv.handle_key(key(KEY_EQUAL, false, true)) and not iv.handle_key(key(KEY_F11)), "a chord or an F-key was taken")
	check(iv.handle_key(key(KEY_ENTER, true)) and iv.is_open(), "a held Enter's echo put it away")
	# the pointer: a click on the open card stops at it (the map under it never hears it)
	var caught := []
	var catcher := func(ev: InputEvent) -> void:
		if ev is InputEventMouseButton and ev.pressed:
			caught.append(ev.position)
	ui.gui_input.connect(catcher)
	await process_frame
	iv._process(0.0)
	var mid: Vector2 = (iv.find_child("Card", true, false) as Control).get_global_rect().get_center()
	check(Rect2(Vector2.ZERO, ui.size).has_point(mid) and iv.is_open(), "the open card at %s" % mid)
	click_at(mid)
	check(caught.is_empty() and iv.is_open() and gone.is_empty(), "a click on the open card went through it: %s" % [caught])
	# Enter: dismissed once, the pointer back at once, the fade, then gone
	check(iv.handle_key(key(KEY_ENTER)) and not iv.is_open() and gone.size() == 1, "Enter")
	check(iv.visible and iv.mouse_filter == Control.MOUSE_FILTER_IGNORE, "the fade, the pointer let go")
	# ...and none of it holds the pointer through the fade: a click on the fading card is the map's
	var takers: Array = iv.find_children("*", "Control", true, false).filter(func(x): return x.mouse_filter != Control.MOUSE_FILTER_IGNORE)
	check(takers.is_empty(), "a Control in the fading vignette takes the pointer: %s" % [takers.map(func(x): return str(x.name))])
	click_at(mid)
	check(caught.size() == 1 and (caught[0] as Vector2).distance_to(mid) < 1.0 and iv.visible,
			"a click on the fading card didn't reach the map under it: %s" % [caught])
	ui.gui_input.disconnect(catcher)
	iv._process(Intro.FADE_S / 2.0)
	check(iv.visible and iv.fade_alpha() > 0.0 and iv.fade_alpha() < 1.0, "half faded: %s" % iv.fade_alpha())
	iv._process(Intro.FADE_S)
	check(not iv.visible and not iv.is_open() and iv.modulate.a == 1.0, "faded out")
	check(not iv.handle_key(key(KEY_W)), "a key taken after it went")
	iv.dismiss()
	check(gone.size() == 1, "dismissed twice")
	# a backlog chunk landing later only brings the words up to date
	iv.populate(snap("farmer", {"tick": 200}), 0)
	check(not iv.is_open() and not iv.visible and label(iv, "Header").text == "DAY 2 · AORANGI", "populate opened it again")
	# Space, Esc and the button, each once
	for how in ["space", "esc", "button", "pushed"]:
		iv.open()
		iv._process(1.0)
		check(iv.is_open() and iv.visible, "%s: open() didn't open it" % how)
		match how:
			"space":
				iv.handle_key(key(KEY_SPACE))
			"esc":
				iv.handle_key(key(KEY_ESCAPE))
			"button":
				(iv.find_child("StepInBtn", true, false) as Button).pressed.emit()
			"pushed":
				root.push_input(key(KEY_KP_ENTER))
		check(not iv.is_open() and gone.size() == 2, "%s didn't put it away once: %d" % [how, gone.size()])
		iv._process(1.0)
		gone.clear()
		gone.append(true)
	iv.free()


func _test_parents() -> void:
	# no parent: it reads, opens and goes at once
	var loose = Intro.new()
	var lost := []
	loose.dismissed.connect(func(): lost.append(true))
	loose.populate(fixture(), 0)
	check(loose.is_open() and loose.visible, "no parent: not open")
	loose.dismiss()
	check(not loose.is_open() and not loose.visible and lost.size() == 1, "no parent: dismiss")
	loose.free()
	# under a CanvasLayer: the whole screen
	var layer := CanvasLayer.new()
	root.add_child(layer)
	var iv = Intro.new()
	layer.add_child(iv)
	iv.populate(fixture(), 0)
	iv._process(1.0)
	await process_frame
	await process_frame
	var vr: Rect2 = root.get_visible_rect()
	check(iv.get_global_rect().size == vr.size, "under a CanvasLayer: %s in %s" % [iv.get_global_rect(), vr])
	var r: Rect2 = (iv.find_child("Card", true, false) as Control).get_global_rect()
	check(vr.encloses(r), "under a CanvasLayer the card %s spills from %s" % [r, vr])
	layer.free()
