# Plain words for an inhabitant: what each event it witnessed means, its status, its plan, who is here and
# what each button does. Only reads what the server sent (the view, the witnessed events and the names in
# them); it never decides anything, and an act is still the server's offer, sent as it is.
# Wave E C-E1b (Aorangi Wave D 02 §2.2): a line of yours that held nothing (your own `unheld`) has its feed line, in
# the reasons the conversation stage tags it with (UNHELD_WHY, kept here so both say the same words); and their
# say-back (G1: their ask that reads your own line back to you) is worded as asking you to confirm, never as a give.
extends RefCounted

# verbs-1: the words for each verb and for each reason a receipt can carry are the verb table's
# (asiimov/verbs.py), written out as verb_words.gd by `python -m asiimov.verbs`. Change them there.
const VerbWords := preload("res://scripts/verb_words.gd")
const Offer := preload("res://scripts/offer_box.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const WorkUI := preload("res://scripts/work_ui.gd")
const VERB := VerbWords.VERB
const ACTION := VerbWords.ACTION
const NOW := VerbWords.NOW
const SHORT := VerbWords.SHORT
const DOING := VerbWords.DOING
const DOING_WHOM := VerbWords.DOING_WHOM
const WHY := VerbWords.WHY
const TO_YOU := VerbWords.TO_YOU
const ANSWERS := ["gave", "sold", "supplied", "refused", "kin gave food", "kin refused"]  # an ask's yes or no
const ASKS_OF_YOU := ["ask_food", "ask_kin", "buy_from", "trade"]  # the acts aimed at you that your yes or no answers
# What a villager did with your own act aimed at them, by name (%s): the outcome first, then the why.
const BY_THEM := VerbWords.BY_THEM
const ASKING := VerbWords.ASKING
const ASKED := VerbWords.ASKED
# C-E1b: their say-back (G1 puts it in view.asks; Engine 156 never does) is no act of theirs on you, so it isn't in the
# verb table's ASKED: it asks you to confirm what you meant. A yes (agree) books exactly what it read back; a no, or no
# answer by its hour, sets nothing (sim_twoway.TwoWay._tw_finish).
const SAYBACK := "sayback"
const SAYBACK_ASKED := "asked you to confirm what you meant"
const SAYBACK_VERB := "Confirm"
const HERE_ONLY := VerbWords.HERE_ONLY  # sim.INSTANT_STEPS: refused with the target elsewhere
const RATED := VerbWords.RATED  # held to the cooldown (sim.RATED_ACTS)
# things-1: the verbs that name a thing, and by kind a thing's name and the label of each verb it allows
# (asiimov/things.py). A kind with no label for a verb doesn't take it.
const THING_ACTS := VerbWords.THING_ACTS
const OFFER_ACTS := VerbWords.OFFER_ACTS
const THING_NAME := VerbWords.THING_NAME
const THING_USE := VerbWords.THING_USE
const THING_TAKE := VerbWords.THING_TAKE
const THING_DROP := VerbWords.THING_DROP
const THING_HAND := VerbWords.THING_HAND
const THING_GIFT := VerbWords.THING_GIFT


static func thing_items(v: Dictionary, names: Dictionary) -> Array:
	## things-1: what the server offers to do with a thing, each {label, action, target, thing}: use, take and
	## put down name the things; hand names who is in reach, once for each kind of thing carried. Straight
	## from the offer: nothing is added, and two of a kind show once.
	var kinds := {}
	for t in v.get("things", []) + v.get("carried", []):
		kinds[int(t["id"])] = str(t["kind"])
	var out := []
	var had := {}
	var offer: Dictionary = v.get("offer", {})
	for pair in [["use", THING_USE], ["take", THING_TAKE], ["drop", THING_DROP]]:
		for id in offer.get(pair[0], []):
			var kind: String = kinds.get(int(id), "")
			if pair[1].has(kind) and not had.has([pair[0], kind]):
				had[[pair[0], kind]] = true
				out.append({"label": pair[1][kind], "action": pair[0], "target": -1, "thing": int(id)})
	for c in v.get("carried", []):
		var kind := str(c["kind"])
		for t in offer.get("hand", []):
			if THING_HAND.has(kind) and not had.has(["hand", kind, int(t)]):
				had[["hand", kind, int(t)]] = true
				out.append({"label": THING_HAND[kind] % str(names.get(int(t), "them")), "action": "hand",
						"target": int(t), "thing": int(c["id"])})
	return out


static func _thing_receipt(d: Dictionary, me_id: int, names: Dictionary) -> String:
	## things-1: your own act on a thing, in words: what you did, or why it didn't work.
	var thing: String = THING_NAME.get(str(d.get("kind", "")), "it")
	var why := str(d.get("why", ""))
	if d.get("ok", false):
		match why:
			"took":
				return "You pick up %s." % thing
			"dropped":
				return "You put down %s." % thing
			"handed":
				return "[color=#80d080]You give %s to %s.[/color]" % [thing, _who(d.get("to"), me_id, names)]
			"picked":
				return "[color=#80d080]You pick from %s: %d more food.[/color]" % [thing, int(d.get("food", 0))]
	var said: String = WHY.get(why, why)
	return "Didn't work with %s: %s." % [thing, said]


# hold-2: the engine's reasons on a receipt that went through and moved food, coin or a thing.
const GOODS_WHY := ["gave", "sold", "kin gave food", "bought", "supplied", "took", "dropped", "handed", "picked", "stolen",
		"bought good", "sold good"]  # economy-1: a good bought from its maker or at the stall, or sold to the stall


static func goods_line(e: Dictionary, me: Dictionary, names: Dictionary, kinds := {}) -> String:
	## hold-2: the line for an event that changed what you carry (food, coin or a thing), without its colours,
	## or "" for any other event. The words are describe()'s own: a deal that went through, a receipt that
	## moved something (yours, or someone's act on you), a meal from your own food, your pay, the chest's coin.
	var me_id := int(me.get("id", -1))
	var d: Dictionary = e.get("data", {})
	var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
	var to_me := false
	for k in ["to", "with", "target", "from"]:  # a walk's `to` and a step's `from` are tiles, not people
		if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and int(d[k]) == me_id:
			to_me = true
	var moved := false
	match str(e.get("kind", "")):
		"deal":
			moved = bool(d.get("ok", false)) and (mine or to_me)
		"receipt":
			moved = bool(d.get("ok", false)) and str(d.get("why", "")) in GOODS_WHY and (mine or to_me)
		"eat":
			moved = mine and (d.get("household") == null or int(d["household"]) == me_id)
		"produce", "tithe", "sell", "stock", "sell_good", "purse":
			moved = mine
	if not moved:
		return ""
	var tags := RegEx.create_from_string("\\[/?color[^\\]]*\\]")
	return tags.sub(describe(e, me, names, kinds), "", true)


static func goods_sign(e: Dictionary, me: Dictionary) -> int:
	## §1.5 #1: which way a change goods_line words went for you: -1 when it only took from you (the tithe, a meal,
	## a household's coin toward a good, what you gave, handed or put down, what your answer gave away, a good your
	## kin asked of you, a theft from you), else 1 (something came to you, or a trade: something for something).
	var me_id := int(me.get("id", -1))
	var d: Dictionary = e.get("data", {})
	var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
	match str(e.get("kind", "")):
		"tithe", "eat", "purse":
			return -1
		"deal":  # the actor gives `gives` and gets `gets`: nothing coming your way is a gift of yours
			var comes = d.get("gets") if mine else d.get("gives")
			return 1 if comes is Dictionary and not comes.is_empty() else -1
		"receipt":
			var action := str(d.get("action", ""))
			var why := str(d.get("why", ""))
			if mine:
				return -1 if action in ["give", "give_food", "give_coin", "hand", "drop"] else 1
			if why == "stolen" or (action in ASKS_OF_YOU and why in ["gave", "kin gave food"]) \
					or (action == "kin_good" and why == "supplied"):  # kin asked you for a good: it left your hands
				return -1
	return 1


static func carry_sign(was: Dictionary, now: Dictionary) -> int:
	## §1.5 #1: which way a change in the view's counts went (food, coin, things, each good): 1 when anything
	## grew, -1 when something only shrank, 0 for no change.
	var grew := false
	var shrank := false
	for k in ["food", "coin", "things"]:
		var dk := int(now.get(k, 0)) - int(was.get(k, 0))
		grew = grew or dk > 0
		shrank = shrank or dk < 0
	var wg = was.get("goods", {})
	var ng = now.get("goods", {})
	if wg is Dictionary and ng is Dictionary:
		for g in wg.keys() + ng.keys():
			var dg := int(ng.get(g, 0)) - int(wg.get(g, 0))
			grew = grew or dg > 0
			shrank = shrank or dg < 0
	return 1 if grew else (-1 if shrank else 0)


static func goods_diff(was: Dictionary, now: Dictionary, tbl = null) -> String:
	## hold-2: what changed between two counts of what you carry ({food, coin, things}), in words, or "".
	## economy-1: and each good, when the counts carry `goods` ({good: n}), after food and coin.
	var parts := []
	for k in [["food", "food"], ["coin", "coin"], ["things", "thing"]]:
		var n := int(now.get(k[0], 0)) - int(was.get(k[0], 0))
		if n != 0:
			parts.append("%s%d %s%s" % ["+" if n > 0 else "\u2212", absi(n), k[1], "s" if k[0] == "things" and absi(n) != 1 else ""])
	if now.get("goods") is Dictionary:
		var t = tbl if tbl != null else GoodsTable.current
		var g0: Dictionary = was.get("goods", {}) if was.get("goods") is Dictionary else {}
		var g1: Dictionary = now["goods"]
		var both := g1.duplicate()
		both.merge(g0)
		var ids: Array = t.sorted_ids(both) if t != null else GoodsTable.new().sorted_ids(both)
		for id in ids:
			var n := int(g1.get(id, 0)) - int(g0.get(id, 0))
			if n != 0:
				parts.append("%s%d %s" % ["+" if n > 0 else "\u2212", absi(n), t.label(id, absi(n)) if t != null else id.replace("_", " ")])
	return ", ".join(parts)


static func shown(item: Dictionary, present: Dictionary) -> bool:
	## Whether a menu item gets a button. Asks and theft need the target here ("target not here"), and
	## asking as kin needs family here ("not kin"): those can only be refused, so they're left off. Seek,
	## avoid and the gifts work from anywhere (a gift walks to the target first). `present`: id -> kin.
	var t := int(item["target"])
	if t >= 0 and item["action"] in HERE_ONLY and not present.has(t):
		return false
	return item["action"] != "ask_kin" or present.get(t, false)


static func clock(tick: int, per_day: int) -> String:
	var m := (tick % per_day) * 1440 / per_day
	return "Day %d, %02d:%02d" % [tick / per_day + 1, m / 60, m % 60]


static func place(p, me: Dictionary) -> String:
	if p == null:
		return "on the road"
	if str(p) == str(me.get("home", "")):
		return "your home"
	return "the " + str(p).replace("_", " ")


static func hunger_word(h: int) -> String:
	if h < 300:
		return "full"
	if h < 550:
		return "a little hungry"
	if h < 800:
		return "hungry"
	return "starving"


static func _who(id, me_id: int, names: Dictionary, cap := false) -> String:
	if id == null:
		return "Someone" if cap else "someone"
	if int(id) == me_id:
		return "You" if cap else "you"
	return names.get(int(id), "Someone" if cap else "someone")


const GIVES := ["give_food", "give_coin", "hand"]  # C3: what leaves your hands for nothing back
const CONFIRM_MS := 6000  # how long a first press on a give stays armed


static func needs_confirm(armed: Dictionary, action: String, target: int, thing: int, now_ms: int) -> bool:
	## C3 (62's AI playtest: a misclick gave 3 coin away with no confirm): a give goes on the second press of the
	## same give, to the same villager, within CONFIRM_MS of the first. The first press arms it and says what it
	## would give; anything else is sent as before.
	if not action in GIVES:
		return false
	return not (str(armed.get("action", "")) == action and int(armed.get("target", -2)) == target
			and int(armed.get("thing", -1)) == thing and now_ms - int(armed.get("at", 0)) <= CONFIRM_MS)


static func confirm_line(action: String, label: String, who: String, price: int, how := "") -> String:
	## What the first press of a give says: what would go, to whom, and how to send it (`how`: the clean view's
	## own words for that, where there is no button to press again).
	var what := "%s %d coin, a meal's price" % [who, price] if action == "give_coin" else \
			("%s 1 food" % who if action == "give_food" else "")
	if what == "":
		return "%s? %s" % [label, how if how != "" else "Press it again to do it."]
	return "Give %s? %s" % [what, how if how != "" else "Press \"%s\" again to give it." % label]


static func short_for(action: String, price: int) -> String:
	## A button's words. "give coin" hands over a meal's price (Sim._gift_coin, the stall's live price), so its
	## button names that count (67's AI playtest, C3: "give a coin" gave 3).
	if action == "give_coin" and price > 0:
		return "give %d coin" % price
	return SHORT.get(action, action)


static func action_label(action: String, target_name: String) -> String:
	var s: String = ACTION.get(action, action.replace("_", " "))
	return s % target_name if "%s" in s else s


static func describe(e: Dictionary, me: Dictionary, names: Dictionary, kinds := {}) -> String:
	## One line for an event the villager witnessed, or "" for bookkeeping it needn't read. Another's act aimed
	## at this villager adds what that villager said of it, its own mind's words (the server's `says`).
	## deal-1: `kinds` names a thing's kind by id (offer_box.learn), for an offer or a deal that names things.
	var line := _line(e, me, names, kinds)
	if line == "" or e.get("kind") in ["reply", "voiced"]:  # a reply's `says` is its line already (relay-2b: a line said aloud too)
		return line
	return line + said(e.get("data", {}))


static func said(d: Dictionary) -> String:
	## The quoted line a villager says with its act aimed at you, or "".
	var w = d.get("says")
	return "\n    [i]\"%s\"[/i]" % str(w).replace("[", "[lb]") if w is String and w != "" else ""


## A stretch of village time in words, from its ticks (ten minutes each): "an hour", "3 hours", "50 minutes".
static func _span(ticks: int) -> String:
	var h := ticks / 6
	var m := ticks % 6 * 10
	var hours := "" if h == 0 else ("an hour" if h == 1 else "%d hours" % h)
	if m == 0 and h > 0:
		return hours
	return "%d minutes" % m if h == 0 else "%s and %d minutes" % [hours, m]


static func _line(e: Dictionary, me: Dictionary, names: Dictionary, kinds := {}) -> String:
	var me_id := int(me.get("id", -1))
	var d: Dictionary = e.get("data", {})
	var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
	var a := _who(e.get("actor"), me_id, names, true)
	match e["kind"]:
		"possess":
			return "You take over %s." % me.get("name", "your villager")
		"release":
			return "You let go. %s's own habits take over." % me.get("name", "Your villager")
		"wake":
			return "%s wake%s up." % [a, "" if mine else "s"]
		"sleep":
			return "%s go%s to sleep." % [a, "" if mine else "es"]
		"activity":
			if mine and d.get("bedtime", false):  # hold-1: the world walks a held body home to sleep, and says so
				return "[color=#f0c060]It's your bedtime, so your body heads home to sleep.[/color]"
			var went := ""
			if str(d.get("activity", "")) == "home":
				went = "%s head%s home." % [a, "" if mine else "s"]
			elif not d.has("activity"):  # seen from afar (reach-1's sight): where they go, not what for
				went = "%s set%s off for %s." % [a, "" if mine else "s", place(d.get("place"), me)]
			else:
				var v: String = VERB.get(str(d.get("activity", "")), str(d.get("activity", "")))
				went = "%s head%s off to %s at %s." % [a, "" if mine else "s", v, place(d.get("place"), me)]
			if mine and d.get("idle", false):  # hold-1: its own day took it back. hold-2: `handback` has just said why
				return "[color=#f0c060]Your body goes on with its day: %s[/color]" % (
						went.left(1).to_lower() + went.substr(1))
			return went
		"handback":  # hold-2: said once, wherever the body stands, with how long it truly stood
			var still := int(d.get("still", 6))
			if still > 18:  # longer than any stand: a night's sleep lay in between, so "still" isn't the word
				return "[color=#f0c060]It's been %s since you last did anything, so your body is its own again. Do anything to take it back.[/color]" % _span(still)
			return "[color=#f0c060]You've been still for %s, so your body is its own again. Do anything to take it back.[/color]" % _span(still)
		"arrive":
			return "%s arrive%s at %s." % [a, "" if mine else "s", place(d.get("place"), me)]
		"halt":  # reach-1: a walker called to, or spoken to, stops where it is and waits a little
			return "%s stop%s and wait%s." % [a, "" if mine else "s", "" if mine else "s"]
		"eat":
			if d.get("household") != null and mine:
				return "You eat from %s's food." % _who(d["household"], me_id, names)
			if mine:  # hold-1: the body eats by itself when it is hungry; said as what happened, what it cost, and
				return "You were hungry and ate 1 food." + (" %d left." % int(d["left"]) if d.get("left") != null else "")  # what the event says it left
			return "%s eats." % a
		"produce":
			if d.has("coin"):
				return "You earn %d coin for your work." % int(d["coin"])
			return "You harvest %d food." % int(d.get("food", 0))
		"sell":
			return "%s sell%s %d food at the market." % [a, "" if mine else "s", int(d.get("food", 0))]
		"sell_good":  # economy-1: a maker's unit past its hold goes to the goods stall (what anyone sees: the goods)
			if mine:
				return GoodsTable.describe_event(e, me_id, names)
			var sold := GoodsTable.format_goods(GoodsTable.goods_of(e), GoodsTable.current)
			return "%s sells %s to the goods stall." % [a, sold] if sold != "" else ""
		"purse":  # economy-1 step 3b: coin your household put toward a good you bought
			return GoodsTable.describe_event(e, me_id, names) if mine else ""
		"tithe":
			return "You pay %d coin to the village chest." % int(d.get("coin", 0))
		"stock":
			return "You stock up for the winter."
		"sick":
			return "You fall sick." if mine else ""
		"recover":
			return "You get over the sickness." if mine else ""
		"talk":
			var line := "%s talk%s with %s." % [a, "" if mine else "s", _who(d.get("with"), me_id, names)]
			if not d.has("gossip"):  # reach-1: seen from too far to hear
				return line
			for g in d.get("gossip", []):
				var k := str(g[1])
				if k.begins_with("thief:"):
					line += " %s hears that %s is a thief." % [_who(g[0], me_id, names, true),
							_who(int(k.split(":")[1]), me_id, names)]
			return line
		"meet":
			return "%s come%s to see %s." % [a, "" if mine else "s", _who(d.get("with"), me_id, names)]
		"came":  # relay-3: the one you asked for, through someone else, has come to find you
			if d.get("to") != null and int(d["to"]) == me_id:
				if d.get("via") == null:
					return "[color=#f0c060]%s has come, as you asked.[/color]" % a
				# relay-3b (D): and through whom you asked, which the comer itself doesn't say
				return "[color=#f0c060]%s has come, as you asked %s to tell them.[/color]" % [a, _who(d["via"], me_id, names)]
			return ""
		"snub":
			return "%s turn%s away from %s." % [a, "" if mine else "s", _who(d.get("with"), me_id, names)]
		"fire":
			return "Fire! A family's food stores burn."
		"ask":
			if str(d.get("action", "")) == SAYBACK:  # C-E1b: never witnessed (the reply says its question); worded if one comes
				if d.get("to") == null or int(d["to"]) != me_id:
					return ""
				var question := sayback_question(d)
				return "%s %s%s" % [a, ask_phrase(d), ": “%s”" % question.replace("[", "[lb]") if question != "" else "."]
			if str(d.get("action", "")) == "trade" and d.has("what") and d.has("price"):
				if d.get("to") != null and int(d["to"]) == me_id:
					return "%s %s. %s, or not now?" % [a, ask_phrase(d), ask_verb(d)]
				return "%s wanted to buy 1 %s from %s." % [a, str(d["what"]), _who(d.get("to"), me_id, names)]
			var what: String = ask_phrase(d)
			if d.get("to") != null and int(d["to"]) == me_id:
				return "%s %s. %s, or not now?" % [a, what, ask_verb(d)]
			return "%s %s." % [a, what.replace("you", _who(d.get("to"), me_id, names))]
		"said":  # say-1: words spoken aloud, the player's own included; talk-1: and the chip it was said with
			if not d.has("text"):  # reach-1: seen speaking, from too far to hear the words
				return "%s say%s something to %s, too far off to hear." % [a, "" if mine else "s", _who(d.get("with"), me_id, names)]
			var ask := ""
			match str(d.get("move", "")):
				"asks_food":
					ask = " (asking for 1 food)"
				"wants_to_buy_food":
					ask = " (offering %d coin for 1 food)" % int(d.get("price", 0))
			return "%s say%s to %s: \u201c%s\u201d%s" % [a, "" if mine else "s", _who(d.get("with"), me_id, names),
					str(d.get("text", "")).replace("[", "[lb]"), ask]
		"offered":  # deal-1: an offer put to a villager; they answer in their own words, and a yes makes the deal
			var to := _who(d.get("with"), me_id, names)
			if not d.has("gives"):  # seen from too far to hear the terms
				return "%s offer%s %s a trade." % [a, "" if mine else "s", to]
			if d.has("later"):  # contract-1: an offer with a promise in it, each part with its time
				var t := Promises.terms(d["gives"], d.get("gets", {}), d["later"], int(e.get("tick", 0)), kinds)
				if t[0] == "":
					return "%s ask%s %s for %s." % [a, "" if mine else "s", to, t[1]]
				if t[1] == "":
					return "%s offer%s %s %s, asking nothing back." % [a, "" if mine else "s", to, t[0]]
				return "%s offer%s %s %s for %s." % [a, "" if mine else "s", to, t[0], t[1]]
			if Offer.empty(d["gives"]):
				return "%s ask%s %s for %s." % [a, "" if mine else "s", to, Offer.words(d["gets"], kinds)]
			return "%s offer%s %s %s for %s." % [a, "" if mine else "s", to, Offer.words(d["gives"], kinds),
					Offer.words(d["gets"], kinds)]
		"deal":  # talk-1: what a yes moved, or why it moved nothing
			return deal_line(d, me_id, names, kinds)
		"contract", "kept", "breach", "missed", "mended":  # contract-1: a promise made, kept, broken, late, made good
			return promise_line(e, me_id, names)
		"unheld":  # C-E1b: a line of yours that held nothing, quiet, with why (honesty: no ledger change)
			var held_not := unheld_line(e, me_id, names)
			return "[color=#8a93a6]%s[/color]" % held_not if held_not != "" else ""
		"reply":  # say-1: a villager's answer to what was said to it (your own body's too, said as "You answer", P2-1)
			if not d.has("says"):  # reach-1: seen answering, from too far to hear
				return "%s answer%s %s, too far off to hear." % [a, "" if mine else "s", _who(d.get("with"), me_id, names)]
			var w := str(d.get("says", ""))
			if w == "":
				return "%s %s answer." % [a, "don't" if mine else "doesn't"]
			var to_you: bool = d.get("with") != null and int(d["with"]) == me_id
			var line := "%s answer%s%s: \u201c%s\u201d" % [a, "" if mine else "s", "" if to_you else " " + _who(d.get("with"), me_id, names),
					w.replace("[", "[lb]")]
			if to_you and str(d.get("next", "")) == "leave":  # pt11: 5 of 7 lost lines went to someone who had just left
				line += " %s walks away." % a
			var cant := why_not(d, a) if to_you else ""
			if cant != "":  # aipt3: 22 of 46 typed asks went to someone with nothing to spare, and no reply said so
				return "[color=#f0c060]%s[/color]\n    [color=#8a93a6]%s[/color]" % [line, cant]
			return "[color=#f0c060]%s[/color]" % line if to_you else line
		"voiced":  # relay-2b: what one villager says aloud to another as it passes something on, and the answer; your own
			# body's before you took it over too (the backlog's), said as "You answer Voor: “…”" or "You tell Voor: “…”" (P2-1)
			var other := _who(d.get("to"), me_id, names)
			if not d.has("says"):  # seen speaking, from too far to hear
				return "%s say%s something to %s, too far off to hear." % [a, "" if mine else "s", other]
			var heard := str(d.get("says", ""))
			if heard == "":
				return ""
			var verb := "answer" if str(d.get("turn", "")) == "heard" else "tell"
			return "%s %s%s %s: \u201c%s\u201d" % [a, verb, "" if mine else "s", other, heard.replace("[", "[lb]")]
		"plan_receipt":
			return "You plan your day." if d.get("ok", false) else ""
		"receipt":
			return _receipt(e, d, mine, a, me, names)
	return ""  # act (the button press itself), day_rhythm, intent_* bookkeeping


static func _receipt(e: Dictionary, d: Dictionary, mine: bool, a: String, me: Dictionary, names: Dictionary) -> String:
	var me_id := int(me.get("id", -1))
	var why := str(d.get("why", ""))
	var said: String = WHY.get(why, why)
	if "%d" in said:
		said = said % int(d.get("food", 0))
	var doing: String = DOING.get(str(d.get("action", "")), str(d.get("action", "")).replace("_", " "))
	if not mine:  # someone's act aimed at this villager; its mind decided the ask, and your villager's nature the answer
		var line := "%s %s" % [a, ASKED.get(str(d.get("action", "")), "tried to " + doing + " with you")]
		if str(d.get("action", "")) == "give_coin" and why == "gave" and d.has("coin"):  # C3: how much came
			line = "%s gave you %d coin" % [a, int(d["coin"])]
		if str(d.get("action", "")) == "give_food" and why == "gave" and int(d.get("food", 1)) > 1:
			line = "%s gave you %d food" % [a, int(d["food"])]
		if str(d.get("action", "")) == "kin_good":
			line = "%s got supplies from you" % a if why == "supplied" else "%s asked you for supplies" % a
		# C2 (62's AI playtest): a gift to you is no ask, and nothing of yours answered it. Its "gave" read as an
		# ask's answer: "Ankade Sasa gave you food: you didn't answer, so your habits did: you gave them 1 food."
		var ask := str(d.get("action", "")) in ASKS_OF_YOU
		var answer: String = TO_YOU.get(why, "") if ask or not why in ANSWERS else ""
		if ask and why in ANSWERS and not d.has("answered"):  # nobody pressed yes or no: the villager's habits answered
			answer = "you didn't answer, so your habits did: " + answer
		return line + (": " + answer + "." if answer != "" else ".")
	if str(d.get("action", "")) in THING_ACTS:
		return _thing_receipt(d, me_id, names)
	if str(d.get("action", "")) in GoodsTable.RECEIPT_ACTS:  # economy-1: your goods acts, in the goods' own words
		var gl := GoodsTable.receipt_line(e, me_id, names)
		if gl != "":
			return gl if d.get("ok", false) else "[color=#e07070]%s[/color]" % gl
	if str(d.get("action", "")) in OFFER_ACTS:  # deal-1
		if d.get("ok", false):
			return ""  # the offer's own line says it, or the gift's deal
		return "[color=#e07070]Your offer to %s wasn't made: %s.[/color]" % [
				_who(d["to"], me_id, names) if d.get("to") != null else "them", said]
	if str(d.get("action", "")) == "work_at" and not d.get("ok", false):  # §1.5 #2: why the work didn't start, plainly
		var src := {"kind": str(d["kind"])} if d.get("kind") != null else {}
		return "[color=#e07070]%s[/color]" % WorkUI.refusal_line(src, WorkUI.current, why)
	if e.get("origin") == "rule" and why in ["heading to market", "started", "waited"] and d.get("ok", false):
		return ""  # the activity line that follows says it
	if str(d.get("action", "")) == "say" and not d.get("ok", false):  # aipt1: a lost line is said in the log
		var gone := _who(d.get("to"), me_id, names) if d.get("to") != null else "them"
		match why:
			"target not here":
				return "[color=#e07070]%s has gone; your words didn't reach them.[/color]" % gone.capitalize()
			"target asleep":
				return "[color=#e07070]%s is asleep and didn't hear you.[/color]" % gone.capitalize()
	if str(d.get("action", "")) == "walk" and not d.get("ok", false) and why == "bedtime":  # hold-2: said once (ctl_inhabitant.gd)
		return "[color=#f0c060]It's bedtime: your body is heading home to sleep, and the keys won't move it until it wakes.[/color]"
	if str(d.get("action", "")) == "go_to":  # go-to-1: where you're walking, and when you'll be there
		var where := place(d.get("place"), me)
		if why == "arrived":
			return ""  # the arrive event says it
		if why == "already here":
			return "You're already at %s, so you stay." % where
		var mins := (int(d.get("arrive", e["tick"])) - int(e["tick"])) * 10
		return "You set off for %s; you'll be there in about %d minutes." % [where, mins]
	var whom = d.get("to", d.get("victim"))  # a theft's receipt names its victim
	if whom != null and int(whom) != me_id and why in ["gave", "sold"]:
		var who := _who(whom, me_id, names)
		match str(d.get("action", "")):
			"give_food":
				return "You gave %d food to %s." % [int(d.get("food", 1)), who]
			"give_coin":
				return "You gave %d coin to %s." % [int(d.get("coin", 1)), who]
			"buy_from":
				return "%s sold you food." % who
			"ask_food", "ask_kin":
				return "You asked %s for food. %s gave you some." % [who, who]
	if whom != null and int(whom) != me_id and why in BY_THEM:
		var them := _who(whom, me_id, names)
		var lead: String = ASKING.get(str(d.get("action", "")), "")
		return ((lead % them + ". ") if lead != "" and why not in ["stolen", "caught"] else "") + BY_THEM[why] % them
	if d.get("to") != null and int(d["to"]) != me_id:  # whom it named, in the line's own words
		var whom_w := _who(d["to"], me_id, names)
		var with_whom: String = DOING_WHOM.get(str(d.get("action", "")), "")
		doing = with_whom % whom_w if with_whom != "" else "%s with %s" % [doing, whom_w]
	return ("Done: %s, %s." if d.get("ok", false) else "Didn't work: %s, because %s.") % [doing, said]


# aipt3 (Steering 2026-11-20 09:07Z): why a villager could give nothing, as the engine told that villager's own
# prompt (sim.TALK_WHY), with the persons turned round for the one who asked. The keys are TALK_WHY's and
# tests/test_text1.py pins each line beside the engine's. A villager's own no has no line here: its words say it.
const WHY_NOT := {"food": "%s has no food to spare", "coin": "you don't have %d coin",
		"terms": "%s is on bad terms with you", "said_yes": "%s already said yes to you today",
		"wait": "%s turned you down not long ago", "apart": "%s is not with you any more"}


static func why_not(d: Dictionary, name: String) -> String:
	## The line under a villager's answer to you when the engine ruled a yes out, or "".
	var why := str(d.get("why", ""))
	if not WHY_NOT.has(why):
		return ""
	var s: String = WHY_NOT[why]
	s = s % int(d.get("price", 0)) if "%d" in s else s % name
	return s[0].to_upper() + s.substr(1) + "."


const DEAL_WHY := {"not together": "you're no longer together", "asleep": "they fell asleep",
		"count": "they can't give that amount", "short": "they no longer have enough to spare",
		"off_menu": "they couldn't offer that", "apart": "you're no longer together",
		"nothing to spare": "they have nothing to spare now", "no coin": "you don't have the coin now"}


static func _offer_deal(d: Dictionary, me_id: int, names: Dictionary, kinds: Dictionary) -> String:
	## deal-1: an offer's deal. `from` made the offer and `to` answered it; both sides moved at once, or the
	## yes could no longer be had and nothing moved (`why`, a reason of the offer verb's own).
	var mine: bool = d.get("from") != null and int(d["from"]) == me_id
	var a := _who(d.get("from"), me_id, names, true)
	var b := _who(d.get("to"), me_id, names)
	var g: Dictionary = d.get("gives", {})
	var w: Dictionary = d.get("gets", {})
	if str(d.get("why", "")) == "gone":  # the offerer left before the answer: none was given
		return "[color=#e07070]%s didn't answer %s offer: %s.[/color]" % [_who(d.get("to"), me_id, names, true),
				"your" if mine else _who(d.get("from"), me_id, names) + "'s", WHY.get("gone", "gone") if mine else "they had gone"]
	if not d.get("ok", false):
		var why: String = WHY.get(str(d.get("why", "")), str(d.get("why", "")))
		var who_yes := _who(d.get("from"), me_id, names, true) if str(d.get("move", "")) == "dialogue_deal" else _who(d.get("to"), me_id, names, true)
		return "[color=#e07070]%s said yes, but nothing changed hands: %s.[/color]" % [who_yes, why]
	if Offer.empty(g) and Offer.empty(w):
		return ""  # contract-1: a yes to a bare promise moves nothing now; the promise has its own line
	var line := "%s and %s make a trade." % [a, b]
	if Offer.empty(w) and not Offer.empty(g):  # a gift: nothing asked back
		line = "%s gave %s %s." % [a, b, Offer.words(g, kinds)]
	elif Offer.empty(g) and not Offer.empty(w):  # an ask: nothing offered
		line = "%s gave %s %s." % [_who(d.get("to"), me_id, names, true), _who(d.get("from"), me_id, names), Offer.words(w, kinds)]
	elif not Offer.empty(g):
		line = "%s traded with %s: %s gave %s and got %s." % [a, b, "you" if mine else "they", Offer.words(g, kinds), Offer.words(w, kinds)]
	return "[color=#80d080]%s[/color]" % line if mine else line


static func promise_line(e: Dictionary, me_id: int, names: Dictionary) -> String:
	## contract-1: what happened to a promise, as the one who made it, the one it was made to, or a bystander.
	## Never why a word was broken: the engine keeps that with the one who broke it.
	var d: Dictionary = e.get("data", {})
	var tick := int(e.get("tick", 0))
	var by_me: bool = e.get("actor") != null and int(e["actor"]) == me_id
	var a := _who(e.get("actor"), me_id, names, true)
	if e["kind"] == "contract":
		var b := _who(d.get("with"), me_id, names)
		var said := []
		for c in d.get("clauses", []):
			if str(c.get("state", "")) != "open":
				continue
			var owes := "%s owe%s %s %s %s" % [_who(c["by"], me_id, names), "" if int(c["by"]) == me_id else "s",
					_who(c["to"], me_id, names), Promises.goods(c), Promises.by(c, tick)]
			said.append(owes)
		var line := "%s and %s make a promise%s." % [a, b, "" if said.is_empty() else ": " + "; ".join(said)]
		var mine: bool = d.get("parties", []).any(func(p): return int(p) == me_id)
		return "[color=#80d080]%s[/color]" % line if mine else line
	var to := _who(d.get("to"), me_id, names)
	var to_me: bool = d.get("to") != null and int(d["to"]) == me_id
	# G2: a promise to come hands nothing over (its `kept`, `mended` and `breach` name an empty side; its `missed` says so)
	var side = d.get("owed", {}) if e["kind"] == "breach" else d.get("gives")
	var come: bool = d.get("come", 0) == 1 if e["kind"] == "missed" else side is Dictionary and Offer.empty(side)
	if come:
		var mine := by_me or to_me
		match e["kind"]:
			"kept":
				var line := "%s came to find %s, as promised." % [a, to]
				if d.get("place") != null:  # plans-1: kept at the place the words named, met or after an hour alone
					var at_place := str(Promises.PLACES.get(str(d["place"]), "at the %s" % str(d["place"])))
					line = ("%s waited for %s %s for an hour, as promised." if int(d.get("alone", 0)) == 1
							else "%s met %s %s, as promised.") % [a, to, at_place]
				return "[color=#80d080]%s[/color]" % line if mine else line
			"mended":
				var line := "%s came to find %s late and made good a broken word." % [a, to]
				return "[color=#80d080]%s[/color]" % line if mine else line
			"breach":
				var line := "%s broke %s word to %s: %s never came." % [a, "your" if by_me else "their", to, "you" if by_me else "they"]
				return "[color=#e07070]%s[/color]" % line if mine else line
			"missed":
				return missed_line(d, a, to, by_me, to_me, true, tick)
	match e["kind"]:
		"kept":
			var line := "%s handed %s %s, as promised." % [a, to, Offer.words(d.get("gives", {}), {})]
			return "[color=#80d080]%s[/color]" % line if by_me or to_me else line
		"mended":
			var line := "%s handed %s %s and made good a broken word." % [a, to, Offer.words(d.get("gives", {}), {})]
			return "[color=#80d080]%s[/color]" % line if by_me or to_me else line
		"breach":
			var line := "%s broke %s word to %s: %s was owed." % [a, "your" if by_me else "their", to, Offer.words(d.get("owed", {}), {})]
			return "[color=#e07070]%s[/color]" % line if by_me or to_me else line
		"missed":
			return missed_line(d, a, to, by_me, to_me, false, tick)
	return ""


static func missed_line(d: Dictionary, a: String, to: String, by_me: bool, to_me: bool, come: bool, tick: int) -> String:
	## A promise that fell due unkept and unbroken (the engine's `missed`), its due time moved on or gone. Its `why`
	## is worded only on your own (the view keeps it only there, inhabitant.SEEN): "alone", you stood at the place with
	## the goods and they didn't come, so it is owed when you next meet (plans-2b); "held", you were holding the body
	## when it fell due; "sick", you were too sick to keep it (both moved a day or a slot on). With no `why` and no due
	## time left, the one who owes couldn't find the other to hand it over (contracts._deliver_ended, or a wait
	## alone, seen by the other side) and will hand it over when the two next meet. Never a place: the event has none.
	var they := "you" if by_me else "they"
	var meet := "when you next meet" if by_me or to_me else "when they next meet"
	var then := Promises.when(d.get("due"), tick)
	var why := str(d.get("why", "")) if by_me and d.get("why") != null else ""
	if why == "alone" and not come:
		return "You waited for %s with what you promised, and %s didn't come: you'll hand it over %s." % [to, to, meet]
	if why == "held":
		return "Your promise to %s%s moved, as you were holding the body when it fell due: it is now %s %s." % [
				"come to " if come else "", to, "due" if come else "owed", then]
	if why == "sick":
		return ("You were too sick to come to %s as you promised: it is now due %s." if come
				else "You were too sick to hand %s what you promised: it is now owed %s.") % [to, then]
	if come:
		return "%s couldn't come to %s as %s promised: it is now due %s." % [a, to, they, then]
	if d.get("due") == null:
		return "%s couldn't find %s to hand over what %s promised: %s'll hand it over %s." % [a, to, they, they, meet]
	return "%s couldn't hand %s what %s promised: it is now owed %s." % [a, to, they, then]


# Wave E C-E1 (Aorangi Wave D 02 §2.2): why a line of yours held nothing, by its `unheld` event's `why`: every key of
# sim_twoway.UNHELD_SAY and "released", each true for every cause the engine has for it (sim_twoway.py, the reviews of
# rounds 3 to 5): "asleep" and "away" never say anyone is asleep; "mixed" and "repayment" say nothing changed hands;
# "" is UNHELD_SAY's own fallback, "unsure"'s. The stage's tag (convo_stage.unheld_tag) and the feed's line
# (unheld_line) say these words; C-E1b keeps them here, so the stage (which preloads this script) and the feed share them.
const UNHELD_WHY := {
	"": "they couldn't tell what you meant",
	"unsure": "they couldn't tell what you meant",
	"terms": "it needs a plain day, hour and place",
	"shape": "say what you'll bring or where you'll meet, and when",
	"mixed": "two things at once, so neither counts",
	"request": "words alone can't settle a request or trade",
	"busy": "they couldn't settle anything new just then",
	"duplicate": "that's already promised between you",
	"repayment": "heard as repaying what's owed; nothing changed hands",
	"goods": "that isn't something anyone can be held to",
	"place": "it needs a place in the village you both know",
	"day": "it can't be set for that day",
	"past": "that hour has already passed",
	"late": "it's too late in the day for it",
	"asleep": "it can't be set for that time",
	"away": "it can't be set for that time",
	"count": "it needs a plain number, no more than can be promised",
	"bring": "they didn't promise to bring anything",
	"released": "you had let go before they took it in",
}
const UNHELD_ELSE := "nothing was set from it"  # a reason this client doesn't know yet


static func unheld_reason(why) -> String:
	## Why a line of yours held nothing, in a few words, by its `unheld` event's `why` (UNHELD_WHY): a why that isn't a
	## word (missing, null) is UNHELD_SAY's fallback, ""; UNHELD_ELSE for a reason this client doesn't know.
	return str(UNHELD_WHY.get(why if why is String else "", UNHELD_ELSE))


static func unheld_line(e: Dictionary, me_id: int, names: Dictionary) -> String:
	## C-E1b: your own `unheld {to, why, line}` (Engine 156 sends it), in words and uncoloured, for the feed and the
	## journal: "Ari Kaor didn't take that as a promise: it needs a plain day, hour and place." "" for anyone else's, or
	## one naming nobody else. Never your line's words: the event names only its id (the stage tags the line itself,
	## convo_stage.unheld_cues), so it says "that".
	var d = e.get("data")
	var actor = e.get("actor")
	if me_id < 0 or not (d is Dictionary) or not (typeof(actor) in [TYPE_INT, TYPE_FLOAT]) or int(actor) != me_id:
		return ""
	var to = d.get("to")
	if not (typeof(to) in [TYPE_INT, TYPE_FLOAT]) or int(to) == me_id:
		return ""
	return "%s didn't take that as a promise: %s." % [_who(to, me_id, names, true), unheld_reason(d.get("why"))]


static func deal_line(d: Dictionary, me_id: int, names: Dictionary, kinds := {}) -> String:
	## talk-1: "Vone gave you 1 food", "You bought 1 food from Vone for 6 coin", or why a yes didn't settle.
	if str(d.get("move", "")) in ["offer", "dialogue_deal"]:
		return _offer_deal(d, me_id, names, kinds)
	var giver := _who(d.get("from"), me_id, names, true)
	var to := _who(d.get("to"), me_id, names)
	var buy: bool = str(d.get("move", "")) == "wants_to_buy_food"
	if not d.get("ok", false):
		var why: String = DEAL_WHY.get(str(d.get("why", "")), str(d.get("why", "")))
		return "[color=#e07070]%s said yes, but nothing changed hands: %s.[/color]" % [giver, why]
	var n := maxi(1, int(d.get("food", 1)))
	if d.get("to") != null and int(d["to"]) == me_id:
		if buy:
			return "[color=#80d080]You bought %d food from %s for %d coin.[/color]" % [n, giver, int(d.get("coin", 0))]
		return "[color=#80d080]%s gave you %d food.[/color]" % [giver, n]
	if buy:
		return "%s sold %d food to %s for %d coin." % [giver, n, to, int(d.get("coin", 0))]
	return "%s gave %d food to %s." % [giver, n, to]


# talk-1's chip hint (Steering 2026-11-19 02:22Z): 32B replies to chipless asks claimed a handover in .27 of samples
# (bar .10), so the say box suggests the chip when a typed line reads like an ask. A client hint only: the line is
# sent as typed, and the engine never reads the words for consent.
const HINT_FOOD := "\\b(food|eat|eaten|eating|meal|meals|bite|loaf|loaves|bread|crust|supper|breakfast|dinner|hungry|famished|starving|starve|snack|feed me)\\b"
const HINT_BUY := "\\b(buy|sell|pay|paid|coin|coins|trade|price)\\b"
const HINT_ASK := "\\?|\\b(can|could|would|will|give|spare|share|hand|let|need|please|any chance|have)\\b"
const HINT_ASK_TEXT := "Asking for food? Pick \"Ask for food\" above. Without it this line only talks, and nothing changes hands."
const HINT_BUY_TEXT := "Buying food? Pick \"Buy food\" above. Without it this line only talks, and nothing changes hands."


static func _has(pattern: String, text: String) -> bool:
	return RegEx.create_from_string("(?i)" + pattern).search(text) != null


static func ask_hint(text: String, chip: int, typed := false) -> String:
	## The hint under the chip row while "Nothing, just talk" is picked and the typed line reads like an ask.
	## Quiet in a typed world (text-1; aipt3: there it was false, plain words had just been given food).
	if typed or chip != 0 or not _has(HINT_FOOD, text):
		return ""
	if _has(HINT_BUY, text):
		return HINT_BUY_TEXT
	return HINT_ASK_TEXT if _has(HINT_ASK, text) else ""


static func reads_like_ask(text: String) -> bool:
	## Whether a typed line reads like asking for food or to buy it: the chip hint's own reading. For display only
	## (whether "they have no food to spare" is worth a line under the answer); the engine never sees it.
	return _has(HINT_FOOD, text) and (_has(HINT_ASK, text) or _has(HINT_BUY, text))


static func status(v: Dictionary, me: Dictionary, per_day: int, got_past: bool = false) -> String:
	## `got_past`: an act of yours has gone through since the last one that failed, so a "could not" still on the
	## body's mind is old news and isn't shown.
	var lines := ["[b]%s[/b], %s" % [me.get("name", "?"), me.get("role", "")], clock(int(v["tick"]), per_day)]
	if v["asleep"]:
		lines.append("Asleep at %s." % place(v["place"], me))
	elif v.get("route") != null:
		lines.append("Walking to %s, there at %s." % [place(v["route"]["to"], me),
				clock(int(v["route"]["arrive"]), per_day).split(", ")[1]])
	elif v["place"] == null:  # walk-1: you walked out of every place
		lines.append("Out in the open, between places.")
	else:
		lines.append("%s at %s." % [NOW.get(str(v["activity"]), str(v["activity"])), place(v["place"], me)])
	lines.append("Hunger %d/1000, %s." % [int(v["hunger"]), hunger_word(int(v["hunger"]))])
	lines.append("You carry %d food and %d coin." % [int(v["food"]), int(v["coin"])])
	if not v.get("carried", []).is_empty():  # things-1: what is in your hands
		var held := []
		for c in v["carried"]:
			held.append(str(THING_GIFT.get(str(c["kind"]), c["kind"])))
		lines.append("In your hands: %s." % ", ".join(held))
	var price := int(v.get("food_price", 0))
	if price > 0:
		lines.append("Food costs %d coin at the market; your coin buys %d." % [price, int(v["coin"]) / price])
	var need := needs(v)
	if need != "":
		lines.append("[color=#f0c060]%s[/color]" % need)
	if v.has("market_food"):
		lines.append("The market has %d food." % int(v["market_food"]))
	lines.append_array(goods_status(v))
	if v.get("occasion") != null and not (got_past and str(v["occasion"].get("why", "")) == "failed"):
		lines.append("[color=#f0c060]On your mind: %s.[/color]" % no_ids(str(v["occasion"]["text"])))
	return "\n".join(lines)


static func no_ids(text: String) -> String:
	## The engine's own " (#12)" after a name is for minds, not for the player (aipt1 0060).
	var re := RegEx.new()
	re.compile(" ?\\(#\\d+\\)")
	return re.sub(text, "", true)


static func goods_status(v: Dictionary, tbl = null) -> Array:
	## economy-1: the status panel's goods lines, from this body's own view: what it holds, what each good costs
	## today, and the goods stall's stock while it stands at the market. [] without goods.
	var t = tbl if tbl != null else GoodsTable.current
	var out := []
	if not v.get("goods") is Dictionary:
		return out
	var held := GoodsTable.format_goods(v["goods"], t)
	out.append("Your goods: %s." % (held if held != "" else "none"))
	if t != null and v.get("prices") is Dictionary:
		var costs := []
		for id in t.order:
			if v["prices"].has(id):
				costs.append("%s %d" % [t.label(id, 2), int(v["prices"][id])])
		if not costs.is_empty():
			out.append("Goods cost (coin each): %s." % ", ".join(costs))
	if t != null and v.get("stall") is Dictionary:
		var stock := []
		for id in t.order:
			var n := int(v["stall"].get(id, 0))
			stock.append("%d %s" % [n, t.label(id, n)])
		out.append("The goods stall has %s." % ", ".join(stock))
	return out


static func needs(v: Dictionary, tbl = null, pockets := true) -> String:
	## What this body needs now, from its own numbers: food first, as its mind would see it; then, with goods, why
	## its work goes at half pace (goods_table.body_note; `pockets`: whether the pockets strip is on the screen).
	var price := int(v.get("food_price", 0))
	var h := int(v["hunger"])
	if int(v["food"]) == 0 and h >= 550:
		if price > 0 and int(v["coin"]) >= price:
			return "You need food: buy some at the market, or ask someone."
		return "You need food and can't pay for it: ask family or someone here, or work for coin."
	if int(v["food"]) == 0:
		return "You have no food left for later."
	return GoodsTable.body_note(v, tbl, pockets)


static func intent(v: Dictionary, names: Dictionary) -> String:
	## Its own mind's current intent: what this body meant to do, with the step it is on marked.
	var it = v.get("intent")
	if it == null:
		return ""
	var steps := []
	for i in it["steps"].size():
		var st: Dictionary = it["steps"][i]
		var who: String = "" if st.get("target") == null else names.get(int(st["target"]), "someone")
		var txt := str(VERB.get(str(st["do"]), st["do"]))
		if str(st["do"]) in ACTION:
			txt = action_label(str(st["do"]), who)
			txt = txt[0].to_lower() + txt.substr(1)
		steps.append("[b]%s[/b]" % txt if i == int(it["i"]) else txt)
	return "You meant to %s: %s." % [str(it["goal"]).trim_suffix("."), ", then ".join(steps)]


static func plan(v: Dictionary, per_day: int, names := {}, free_body := false) -> String:
	if free_body:
		if v["plan"].is_empty():
			return "[color=#8a93a6]Your body is yours. No plan runs while you hold it.[/color]"
		var old := ["[color=#8a93a6]Your body is yours \u2014 this earlier plan does not run.[/color]"]
		for b in v["plan"]:
			old.append("[color=#8a93a6]   %02d\u2013%02d  %s[/color]" % [int(b["start_h"]), int(b["end_h"]),
					VERB.get(str(b["activity"]), b["activity"])])
		return "\n".join(old)
	var meant := intent(v, names)
	if v["plan"].is_empty():
		return (meant + "\n" if meant != "" else "") + "No plan for today yet."
	var hour := float(int(v["tick"]) % per_day) * 24.0 / per_day
	var out := []
	for b in v["plan"]:
		var line := "%02d–%02d  %s" % [int(b["start_h"]), int(b["end_h"]), VERB.get(str(b["activity"]), b["activity"])]
		out.append("[b]> %s[/b]" % line if hour >= float(b["start_h"]) and hour < float(b["end_h"]) else "   " + line)
	if meant != "":
		out.push_front(meant)
	return "\n".join(out)


static func ask_phrase(d: Dictionary) -> String:
	## Exact phrasing for a pending or logged ask aimed at you (shared by _line, asks, and Game.ask_prompt).
	var action := str(d.get("action", ""))
	if action == "trade" and d.has("what") and d.has("price"):
		return "wants to buy 1 %s from you for %d coin" % [str(d["what"]), int(d["price"])]
	if action == "deal_quote" and d.get("gives") is Dictionary and d.get("gets") is Dictionary:
		var g: Dictionary = d["gives"]
		var w: Dictionary = d["gets"]
		if g.size() == 1 and g.has("coin"):
			return "offered to sell you %s for %d coin" % [Offer.words(w, {}), int(g["coin"])]
		if w.size() == 1 and w.has("coin"):
			return "offered to buy %s from you for %d coin" % [Offer.words(g, {}), int(w["coin"])]
		return "offered to trade %s with you for %s" % [Offer.words(w, {}), Offer.words(g, {})]
	if action == "sell_to" and d.has("price"):
		var due := maxi(0, int(d["price"]) - int(d.get("paid", 0)))
		return "offered to sell you 1 food for %d coin" % due
	if action == SAYBACK:  # C-E1b: your own line read back to you, never "asked you something"
		return SAYBACK_ASKED
	return ASKED.get(action, "asked you something")


static func sayback_question(q: Dictionary) -> String:
	## C-E1b: the question a say-back asks (G1's `question`, as the engine's ask holds it), on one line: "" for none,
	## an empty one, or an ask that isn't a say-back.
	if str(q.get("action", "")) != SAYBACK or not (q.get("question") is String):
		return ""
	return RegEx.create_from_string("\\s+").sub(str(q["question"]), " ", true).strip_edges()


static func ask_verb(d: Dictionary) -> String:
	## Action verb for answering a pending ask (`Sell`/`Buy`/`Trade` for deals, `Confirm` for a say-back, `Give` for
	## food asks).
	var action := str(d.get("action", ""))
	if action == SAYBACK:
		return SAYBACK_VERB
	if action == "trade":
		return "Sell"
	if action == "sell_to":
		return "Buy"
	if action == "deal_quote":
		var g = d.get("gives", {})
		var w = d.get("gets", {})
		if g is Dictionary and g.size() == 1 and g.has("coin"):
			return "Buy"
		if w is Dictionary and w.size() == 1 and w.has("coin"):
			return "Sell"
		return "Trade"
	return "Give"


static func asks(v: Dictionary, names: Dictionary, secs_per_tick: float) -> String:
	## Asks waiting on this villager's answer (player-ask-1), with how long is left. talk-1 (design §2.4): left
	## unanswered while you play, it's a no; only a body you've left idle answers by its habits.
	var out := []
	for q in v.get("asks", []):
		var left := int(q["until"]) - int(v["tick"])
		if str(q.get("action", "")) == SAYBACK:  # C-E1b: what they read back to you, and that no answer sets nothing
			var question := sayback_question(q)
			out.append("[color=#f0c060][b]%s %s.[/b]%s\nYes, that's it, or no, not that? You have %d tick%s (about %ds); with no answer, nothing is set.[/color]"
					% [str(q.get("name", "Someone")), ask_phrase(q), "\n    [i]“%s”[/i]" % question.replace("[", "[lb]") if question != "" else "",
					left, "" if left == 1 else "s", int(left * secs_per_tick)])
			continue
		out.append("[color=#f0c060][b]%s %s.[/b]%s\n%s, or not now? You have %d tick%s (about %ds); no answer counts as not now.[/color]"
				% [q["name"], ask_phrase(q), said(q), ask_verb(q), left, "" if left == 1 else "s",
				int(left * secs_per_tick)])
	return "\n".join(out)


static func in_reach(v: Dictionary) -> Array:
	## reach-1: those the body can speak to and act on though they share no place with it: within a tile of it,
	## across open ground. The server marks them (`reach`) in `seen`.
	return v.get("seen", []).filter(func(p): return p is Dictionary and p.get("reach", false))


static func near(v: Dictionary) -> Dictionary:
	## id -> kin, for everyone at the body's place or in reach of it: whom an act that needs its target here may name.
	var kin := {}
	for m in v.get("kin", []):
		if m is Dictionary and m.get("id") != null:
			kin[int(m["id"])] = true
	var out := {}
	for p in v.get("present", []):
		if p is Dictionary and p.get("id") != null:
			out[int(p["id"])] = bool(p.get("kin", false))
	for p in in_reach(v):
		if p.get("id") != null:
			out[int(p["id"])] = kin.has(int(p["id"]))
	return out


static func waiting(v: Dictionary, halts: Dictionary) -> Array:
	## Those who stopped for you and still stand out of reach: `halts` is id -> the tick they walk on (from the
	## `halt` events). Each is in sight, not at your place and not within a tile of you. Ids, in the view's order.
	var out := []
	for p in v.get("seen", []):
		if p is Dictionary and p.get("id") != null and halts.has(int(p["id"])) and int(v["tick"]) < int(halts[int(p["id"])]) and not p.get("reach", false):
			out.append(int(p["id"]))
	return out


static func way(from, to) -> String:
	## Which way `to` lies from `from` and how many steps, with the key that walks each way: "3 steps east (D)
	## and 1 north (W)". Tiles [x, y]: x grows east and y grows south, as the map is drawn. "" when the two are
	## within a tile of each other, diagonals counting as one: that is the engine's reach (worldmap.REACH).
	var dx := int(to[0]) - int(from[0])
	var dy := int(to[1]) - int(from[1])
	if maxi(absi(dx), absi(dy)) <= 1:
		return ""
	var parts := []
	for leg in [[dx, "east", "D", "west", "A"], [dy, "south", "S", "north", "W"]]:
		if leg[0] != 0:
			var n := absi(leg[0])
			parts.append("%d%s %s (%s)" % [n, "" if not parts.is_empty() else " step" if n == 1 else " steps",
					leg[1] if leg[0] > 0 else leg[3], leg[2] if leg[0] > 0 else leg[4]])
	return " and ".join(parts)


static func here(v: Dictionary, doing: Dictionary, halts: Dictionary = {}, names: Dictionary = {}, per_day: int = 144, at = null) -> String:
	## `at`: the tile your body is drawn on while the keys walk it (ahead of the engine's next tick), else the view's.
	var close := in_reach(v)
	var out := []
	var me = at if at != null else v.get("pos")
	var pos := {}
	for p in v.get("seen", []):
		if p is Dictionary and p.get("id") != null:
			pos[int(p["id"])] = p.get("pos")
	for id in waiting(v, halts):  # the one you called to: named, and where to go, above everyone else
		# relay playtest (fault B): "Walk up to them" didn't say which way. The tester stood three tiles south of
		# the one who waited, four times over, and gave up. The line now counts the steps and names the keys.
		var where := "Walk up to them."
		if me != null and pos.get(id) != null:
			var steps := way(me, pos[id])
			where = "They stand %s of you: walk up to them." % steps if steps != "" else "You are beside them now."
		out.append("[color=#8ce6ff]%s has stopped and waits for you until %s. %s[/color]" % [
				str(names.get(id, "Someone")).replace("[", "[lb]"), clock(int(halts[id]), per_day).split(", ")[1], where])
	if v["present"].is_empty() and close.is_empty():
		if not out.is_empty():
			return "\n".join(out)
		if v["place"] != null:
			return "Nobody else is here."
		if not v.get("offer", {}).get("hail", []).is_empty():
			return "Someone is walking by. Press T to call out to them."
		return "You're on the road." if v.get("route") != null else "Nobody: you're out in the open. Walk into a place to meet people."
	var kin := near(v)
	for p in v["present"] + close:
		if not (p is Dictionary) or p.get("id") == null:
			continue
		var tags := []
		if kin.get(int(p["id"]), false):
			tags.append("family")
		if p.get("spare", p.get("has_food", false)):  # food beyond the one they keep: what an ask or a trade can reach
			tags.append("has food")
		if p.get("reach", false):
			tags.append("beside you")
		if halts.has(int(p["id"])) and int(v["tick"]) < int(halts[int(p["id"])]):
			tags.append("waiting for you")
		var line := "%s, %s" % [str(p.get("name", "someone")), str(p.get("role", ""))]
		if not tags.is_empty():
			line += " (" + ", ".join(tags) + ")"
		if doing.has(int(p["id"])):
			line += ": " + doing[int(p["id"])]
		out.append(line)
	return "\n".join(out)



static func heard(m: Dictionary, per_day: int) -> String:
	## Words spoken near you (readable-world E2): who said what, quoted; what was said to you in the ask colour.
	## A villager's words are text, never markup.
	var t := clock(int(m["tick"]), per_day).split(", ")[1]
	var out := []
	for x in m.get("lines", []):
		var who := str(x["name"]).replace("[", "[lb]")
		var text := str(x["text"]).replace("[", "[lb]")
		if str(x.get("to", "")) == "self":  # pt8: thinking aloud, set apart: grey, in italics, no quotes
			out.append("[color=#8a93a6][i]%s, to themself: %s[/i][/color]" % [who, text])
			continue
		var to := ""
		if x.get("to_name") != null and str(x.get("to_name", "")) != "":  # pt8: every line says whom it is to
			to = " to " + ("you" if bool(x.get("to_me", false)) else str(x["to_name"]).replace("[", "[lb]"))
		var line := "[b]%s[/b]%s: \u201c%s\u201d" % [who, to, text]
		out.append("[color=#f0c060]%s[/color]" % line if m.get("to_player", false) else line)
	if out.is_empty():
		return ""
	return "[color=#8a93a6]%s[/color]  %s" % [t, "\n         ".join(out)]
