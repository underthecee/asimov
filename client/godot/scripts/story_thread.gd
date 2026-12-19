# Lane 9 slice A: the one thread the player's villager is living right now, in three beats (find them, hear them,
# settle it), read off the engine's own view and the events this body was sent: an ask waiting on you, a promise
# owed you or by you, a fire today, a fever, else a quiet day. Nothing here decides what a villager does; it only
# says which of the body's open stakes to follow and what the next step toward it is. A thread the caller hands
# back as `prior` is followed until it closes, then shows as settled for an hour of the clock before the next one
# is picked, so the line never jumps away mid-errand. Pure functions, so tests/test_story_thread.gd runs headless.
# `starters` gives the conversation stage two or three things to open with, from the same stakes.
extends RefCounted

const Words := preload("res://scripts/inhabit_ui.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Promises := preload("res://scripts/promise_list.gd")

const HEADLINE_MAX := 52   # a thread's headline is read at a glance
const LABEL_MAX := 28
const TEXT_MAX := 90
const STARTERS_MAX := 3
const KINDS := ["ask", "debt_owed", "debt_owe", "broken_word", "fire", "sick", "shortage", "quiet_morning"]  # most pressing first
const HELP_ACTS := ["give_food", "give_coin", "hand"]  # receipts of yours that lent a hand after a fire


static func active_thread(me: Dictionary, v: Dictionary, events: Array, names: Dictionary, per_day: int,
		talked_to: Dictionary, prior: Dictionary = {}, listener := -1) -> Dictionary:
	## The thread to show: {id, kind, headline, beat (1-3), beat_text, target_id (-1: nobody), target_place
	## ("" : nowhere), done, since (the tick it was settled, -1 while open)}. {} without a body, or asleep.
	## `listener` is whom Enter would talk to now (ctl_inhabitant.listener): a quiet day's hello names them, as the
	## arrival card's does (onboard_card.greet).
	if me.is_empty() or v.is_empty() or v.get("asleep", false):
		return {}
	var cx := _context(me, v, events, names, per_day, talked_to)
	cx["listener"] = listener
	if not prior.is_empty() and prior.has("id"):
		if prior.get("done", false):
			# settled, it holds for the hour, unless someone asked you something since: the ask comes first
			var since := int(prior.get("since", -1))
			if int(cx["tick"]) - since < _hold(per_day) and not _asked_since(cx, since):
				return prior.duplicate()
		elif str(prior.get("kind", "")) != "quiet_morning":  # a quiet day gives way to anything that comes up
			var again := _follow(str(prior.get("kind", "")), str(prior["id"]), cx)
			if not again.is_empty():
				return again
	return _fresh(cx)


static func starters(thread: Dictionary, them_id: int, them_name: String, sub_promises: Dictionary, asks: Array,
		offer: Dictionary, view: Dictionary, me_id: int,
		words_only := false, typed_answers := false, typed_hands := false) -> Array:
	## Two or three things to open a talk with `them_id`: [{label, text}], most to the point first. `sub_promises`
	## is the book between the two of you (convo_stage.sub_book); `offer` the view's. In typed-acts / words-only
	## worlds, surfaces natural typed answers ("Yes, you can have it.") and exact-count gifts ("Here, take 3 coin.").
	## C-E1b: while their say-back is the ask that stands (the first from them, the one the engine reads any line to them
	## as answering: sim_typed._typed_file), nothing asks them about it ("Ask for details" would answer it), and a typed
	## answer says yes or no to what they read back, never "you can have it".
	var out := []
	var first_ask := {}
	for q in asks:
		if q is Dictionary and int(q.get("from", -1)) == them_id:
			first_ask = q
			break
	var has_ask := not first_ask.is_empty()
	if has_ask and str(first_ask.get("action", "")) == Words.SAYBACK:
		if typed_answers:
			_add(out, "Say yes", "Yes, that's what I meant.")
			_add(out, "Say no", "No, that's not what I meant.")
	elif has_ask:
		if typed_answers and words_only:
			_add(out, "Say yes", "Yes, you can have it.")
			_add(out, "Not now", "Sorry, I can't spare any right now.")
			_add(out, "Ask for details", "Tell me more about what you need.")
		else:
			_add(out, "Ask for details", "Tell me more about what you need.")
			if typed_answers:
				_add(out, "Say yes", "Yes, you can have it.")
				_add(out, "Not now", "Sorry, I can't spare any right now.")
	var owed := false
	var owe := false
	var broken := false
	for cid in sub_promises:
		for c in sub_promises[cid]:
			if not c is Dictionary:
				continue
			var by := int(c.get("by", -1))
			var to := int(c.get("to", -1))
			if not ((by == them_id and to == me_id) or (by == me_id and to == them_id)):
				continue
			match str(c.get("state", "open")):
				"open":
					owed = owed or by == them_id
					owe = owe or by == me_id
				"broken":
					broken = true
	var owe_what := _settle_gift_words(sub_promises, me_id, them_id) if (owe and typed_hands) else ""
	if owed:
		_add(out, "About the debt", "About what you owe me — how are things looking?")
	if owe:
		if words_only and owe_what != "":
			_add(out, "Give %s" % owe_what, "Here, take %s." % owe_what)
		_add(out, "About what I owe", "About what I owe you — can we work it out?")
		if not words_only and owe_what != "":
			_add(out, "Give %s" % owe_what, "Here, take %s." % owe_what)
	if broken:
		_add(out, "Make it right", "I want to clear the air between us.")
	var kind := str(thread.get("kind", ""))
	if kind == "fire":
		_add(out, "About the fire", "Did the fire reach your place? Need anything?")
	var them_sick := false
	for p in view.get("present", []) + view.get("seen", []):
		if p is Dictionary and int(p.get("id", -1)) == them_id and p.get("sick", false):
			them_sick = true
	if them_sick:
		_add(out, "Check on them", "How are you holding up? Do you need remedy?")
	elif kind == "sick":
		_add(out, "Ask about remedy", "I could use some remedy. Do you know who has any?")
	elif kind == "shortage":
		var short_what := str(thread.get("id", "")).get_slice(":", 1) if str(thread.get("id", "")).contains(":") else ""
		if short_what == "food":
			_add(out, "Ask for food", "Do you have any food to spare today?")
		elif short_what != "":
			_add(out, "Ask about %s" % short_what, "Do you know where I can find %s?" % short_what)
	var can_offer = offer.get("offer", [])
	if can_offer is Array and can_offer.any(func(x): return int(x) == them_id):
		_add(out, "Offer a trade", "Are you looking to trade anything today?")
	var first := them_name.strip_edges().split(" ")[0] if them_name.strip_edges() != "" else ""
	_add(out, "Check in", "How is your day going so far%s?" % ((", " + first) if first != "" else ""))
	_add(out, "What's new?", "Heard anything around Aorangi today?")
	return out


# ---------------------------------------------------------------- the threads

static func _context(me: Dictionary, v: Dictionary, events: Array, names: Dictionary, per_day: int,
		talked_to: Dictionary) -> Dictionary:
	## What every thread reads, worked out once: who is awake within reach, what stands between you and others.
	var me_id := int(me.get("id", -1))
	var near := []      # awake and within reach: at your place, or a walker beside you
	var people := {}    # id -> its entry in present or seen
	for p in v.get("present", []):
		if p is Dictionary and p.get("id") != null:  # (an entry without an id names nobody)
			people[int(p.get("id", -1))] = p
			if not p.get("asleep", false):
				near.append(int(p.get("id", -1)))
	for p in v.get("seen", []):
		if p is Dictionary and p.get("id") != null:
			if not people.has(int(p.get("id", -1))):
				people[int(p.get("id", -1))] = p
			if p.get("reach", false) and not p.get("asleep", false) and not near.has(int(p.get("id", -1))):
				near.append(int(p.get("id", -1)))
	var talked := {}
	for k in talked_to:
		talked[int(k)] = true
	return {"me": me, "me_id": me_id, "v": v, "events": events, "names": names, "per_day": maxi(1, per_day),
			"tick": int(v.get("tick", 0)), "near": near, "people": people, "talked": talked,
			"stakes": Card.stakes(events, me_id, int(me.get("family", -1)))}


static func _fresh(cx: Dictionary) -> Dictionary:
	## The most pressing real ledger stake open now; a quiet day only when nothing real stands.
	var q := _soonest_ask(cx["v"])
	if not q.is_empty():
		return _ask(cx, q)
	for side in ["owed", "owe"]:
		var c := _soonest(cx["stakes"][side])
		if not c.is_empty():
			return _debt(cx, side, c)
	if not cx["stakes"]["broke_to"].is_empty():
		return _broken_word(cx, "owe", int(cx["stakes"]["broke_to"][0]))
	if not cx["stakes"]["broken_by"].is_empty():
		return _broken_word(cx, "owed", int(cx["stakes"]["broken_by"][0]))
	var ft := _last_fire(cx)
	if ft >= 0 and not _helped_since(cx, ft):
		return _fire(cx, ft)
	var sid := _sick_one(cx)
	if sid >= 0:
		return _sick(cx, sid)
	var sh := _shortage(cx)
	if not sh.is_empty():
		return sh
	return _quiet(cx)


static func _follow(kind: String, id: String, cx: Dictionary) -> Dictionary:
	## The thread `id` again as it stands now: its next beat while open, settled once closed; {} when it has
	## faded without being settled (a fire a day old, a sick neighbour gone from sight).
	var key := int(id.get_slice(":", 1)) if id.contains(":") else -1
	match kind:
		"ask":
			for q in cx["v"].get("asks", []):
				if q is Dictionary and int(q.get("from", -1)) == key:
					return _ask(cx, q)
			if _answered_ask(cx, key):
				return _settled(cx, kind, id, "%s asked you" % _first(cx, key), "Answered %s" % _first(cx, key), key)
			return {}
		"debt_owed", "debt_owe":
			var side := "owed" if kind == "debt_owed" else "owe"
			var c := _soonest(cx["stakes"][side].filter(func(x): return int(x["by" if side == "owed" else "to"]) == key))
			if not c.is_empty():
				return _debt(cx, side, c)
			if _debt_settled(cx, side, key):
				return _settled(cx, kind, id, "Square with %s" % _first(cx, key), "Settled with %s" % _first(cx, key), key)
			return {}
		"broken_word":
			var side := "owe" if id.begins_with("broke:") else "owed"
			var list_key := "broke_to" if side == "owe" else "broken_by"
			if cx["stakes"][list_key].has(key):
				return _broken_word(cx, side, key)
			if _debt_settled(cx, side, key):
				var who := _first(cx, key)
				return _settled(cx, kind, id, "Square with %s" % who,
						("Made good with %s" if side == "owe" else "%s made good") % who, key)
			return {}
		"fire":
			if _helped_since(cx, key):
				return _settled(cx, kind, id, _fire_head(cx, key), "A hand lent", -1)
			if int(cx["tick"]) - key < int(cx["per_day"]):
				return _fire(cx, key)
		"sick":
			if key == int(cx["me_id"]):
				if _ill(cx["v"].get("sick", 0)):
					return _sick(cx, key)
				return _settled(cx, kind, id, "Fever", "Fever easing", -1)
			if cx["people"].has(key) and _seen_awake(cx["people"][key]):
				if cx["people"][key].get("sick", false):
					return _sick(cx, key)
				return _settled(cx, kind, id, "%s was feverish" % _first(cx, key), "Fever easing", key)
		"shortage":
			var what := id.get_slice(":", 1) if id.contains(":") else ""
			if what == "food":
				if cx["v"].has("food") and int(cx["v"]["food"]) <= 0:
					return _shortage_food(cx)
				return _settled(cx, kind, id, "Ran out of food", "Food in hand", -1)
			if what != "":
				var need = cx["v"].get("need", [])
				if need is Array and need.any(func(x): return str(x) == what):
					return _shortage_good(cx, what)
				return _settled(cx, kind, id, "Ran short of %s" % what, "Stocked up", -1)
	return {}


static func _answered_ask(cx: Dictionary, from_id: int) -> bool:
	## True only when your own agree/decline receipt for `from_id` landed recently (not when an ask lapsed unanswered).
	var me_id := int(cx["me_id"])
	var since := int(cx["tick"]) - int(cx["per_day"])
	for e in cx["events"]:
		if not e is Dictionary or str(e.get("kind", "")) != "receipt":
			continue
		if e.get("actor") == null or int(e["actor"]) != me_id or int(e.get("tick", -1)) < since:
			continue
		var d = e.get("data", {})
		if d is Dictionary and d.get("ok", false) and str(d.get("action", "")) in ["agree", "decline"] \
				and int(d.get("to", d.get("target", -1))) == from_id:
			return true
	return false


static func _debt_settled(cx: Dictionary, side: String, them: int) -> bool:
	## True only when a contract between you and `them` on `side` ended in `kept` or `mended`, never on a `breach`.
	var me_id := int(cx["me_id"])
	var want_by := them if side == "owed" else me_id
	var want_to := me_id if side == "owed" else them
	var clauses := {}  # contract id -> {clause index -> [by, to]}
	var breaches := {}  # breach id -> [by, to]
	var resolved := ""  # latest resolution for (want_by, want_to): "kept" | "mended" | "breach"
	for e in cx["events"]:
		if not e is Dictionary:
			continue
		var d = e.get("data", {})
		if not d is Dictionary:
			continue
		match str(e.get("kind", "")):
			"contract":
				var cs = d.get("clauses", [])
				if cs is Array:
					var cid := int(e.get("id", -1))
					if not clauses.has(cid):
						clauses[cid] = {}
					for i in cs.size():
						if cs[i] is Dictionary:
							clauses[cid][i] = [int(cs[i].get("by", -1)), int(cs[i].get("to", -1))]
			"kept", "breach":
				var pair = clauses.get(int(d.get("contract", -1)), {}).get(int(d.get("clause", -1)))
				var by := int(pair[0]) if pair != null else (int(e["actor"]) if e.get("actor") != null else -1)
				var to := int(pair[1]) if pair != null else int(d.get("to", -1))
				if str(e.get("kind", "")) == "breach":
					breaches[int(e.get("id", -1))] = [by, to]
				if by == want_by and to == want_to:
					resolved = str(e.get("kind", ""))
			"mended":
				var b = breaches.get(int(d.get("breach", -1)))
				if b != null and int(b[0]) == want_by and int(b[1]) == want_to:
					resolved = "mended"
	return resolved in ["kept", "mended"]


static func _ask(cx: Dictionary, q: Dictionary) -> Dictionary:
	var from := int(q.get("from", -1))
	var who := _first(cx, from, str(q.get("name", "")))
	if cx["near"].has(from):
		return _thread("ask:%d" % from, "ask", "%s is waiting on you" % who, 2, "Give %s an answer" % who, from, "")
	var at := _last_place(cx, from)
	return _thread("ask:%d" % from, "ask", "%s is waiting on you" % who, 1, _find(cx, who, at), from, at)


static func _debt(cx: Dictionary, side: String, c: Dictionary) -> Dictionary:
	## A promise open between you and someone: find them, talk it over, then settle it.
	var owed := side == "owed"
	var them := int(c["by"] if owed else c["to"])
	var who := _first(cx, them)
	var what := "a visit" if str(c.get("kind", "")) == "come" else _goods(c.get("what", {}))
	var head := ("%s owes you %s" % [who, what]) if owed else ("You owe %s %s" % [who, what])
	var by := _by(c.get("due"), int(cx["tick"]), int(cx["per_day"]))
	var scheduled := c.get("at") != null or c.get("tw") != null
	var short_names := {}
	if scheduled:  # plans-1 / two-way: a meeting at its place and hour, never its grace deadline
		for k in cx["names"]:
			short_names[int(k)] = _first(cx, int(k))
		by = Card.when(c, int(cx["tick"]), short_names, cx["me"])
		if str(c.get("kind", "")) == "come" and str(c.get("tw", "")) != "soon":
			head = "Meet %s" % who
	if by != "" and (head + " " + by).length() <= HEADLINE_MAX:
		head += " " + by
	elif by != "" and scheduled:
		var compact := by.replace("at %s's home" % who, "at their home")
		if (head + " " + compact).length() <= HEADLINE_MAX:
			head += " " + compact
		else:
			var place_txt := Promises.place_words(c, short_names, cx["me"])
			var time_only := by.substr(place_txt.length()).strip_edges() if place_txt != "" and by.begins_with(place_txt) else ""
			if time_only != "" and (head + " " + time_only).length() <= HEADLINE_MAX:
				head += " " + time_only
	var id := ("owed:%d" if owed else "owe:%d") % them
	var kind := "debt_owed" if owed else "debt_owe"
	if cx["talked"].has(them):
		return _thread(id, kind, head, 3, "Settle, trade, or let it slide" if owed else "Pay, trade, or ask for time",
				them, "")
	if cx["near"].has(them):
		return _thread(id, kind, head, 2, ("Hear %s out" if owed else "Talk with %s") % who, them, "")
	var at := _last_place(cx, them)
	return _thread(id, kind, head, 1, _find(cx, who, at), them, at)


static func _broken_word(cx: Dictionary, side: String, them: int) -> Dictionary:
	## An unmended broken promise: find them, talk it over, and make it right.
	var owe := side == "owe"
	var who := _first(cx, them)
	var id := ("broke:%d" if owe else "broken_by:%d") % them
	var head := ("Make good with %s" if owe else "%s broke their word") % who
	if cx["talked"].has(them):
		return _thread(id, "broken_word", head, 3, "Settle or clear the air" if owe else "Ask them to make good", them, "")
	if cx["near"].has(them):
		return _thread(id, "broken_word", head, 2, ("Talk with %s" if owe else "Hear %s out") % who, them, "")
	var at := _last_place(cx, them)
	return _thread(id, "broken_word", head, 1, _find(cx, who, at), them, at)


static func _fire(cx: Dictionary, ft: int) -> Dictionary:
	if cx["talked"].is_empty():
		return _thread("fire:%d" % ft, "fire", _fire_head(cx, ft), 1, "Check on a neighbour", -1, "plaza")
	return _thread("fire:%d" % ft, "fire", _fire_head(cx, ft), 2, "Share food or strike a deal", -1, "")


static func _fire_head(cx: Dictionary, ft: int) -> String:
	return "Your home saw fire" if cx["stakes"]["fire_mine"].has(ft) else "Smoke in Aorangi"


static func _sick(cx: Dictionary, sid: int) -> Dictionary:
	var me_ill := sid == int(cx["me_id"])
	var head := "Fever" if me_ill else "%s is feverish" % _first(cx, sid)
	var goods = cx["v"].get("goods", {})
	if not (goods is Dictionary and int(goods.get("remedy", 0)) > 0):
		return _thread("sick:%d" % sid, "sick", head, 1, "Find remedy at the market", -1, "market")
	if me_ill:
		return _thread("sick:%d" % sid, "sick", head, 2, "Take remedy", -1, "")
	var at := "" if cx["near"].has(sid) else _last_place(cx, sid)
	return _thread("sick:%d" % sid, "sick", head, 2, "Bring remedy to %s" % _first(cx, sid), sid, at)


static func _shortage(cx: Dictionary) -> Dictionary:
	## A real supply shortage: out of food, or short of a good your trade needs today.
	var v: Dictionary = cx["v"]
	if v.has("food") and int(v["food"]) <= 0:
		return _shortage_food(cx)
	var need = v.get("need", [])
	if need is Array and not need.is_empty():
		var g := str(need[0]).strip_edges()
		if g != "":
			return _shortage_good(cx, g)
	return {}


static func _shortage_food(cx: Dictionary) -> Dictionary:
	var v: Dictionary = cx["v"]
	var price := int(v.get("food_price", 0))
	var can_buy := price > 0 and int(v.get("coin", 0)) >= price
	if can_buy:
		if str(v.get("place", "")) == "market":
			return _thread("shortage:food", "shortage", "Out of food", 2, "Buy food at the stall", -1, "")
		return _thread("shortage:food", "shortage", "Out of food", 1, "Buy food at the market", -1, "market")
	if not cx["talked"].is_empty():
		return _thread("shortage:food", "shortage", "Out of food", 2, "Trade or ask around for food", -1, "market")
	for id in cx["near"]:
		if int(id) != int(cx["me_id"]):
			return _thread("shortage:food", "shortage", "Out of food", 1, "Ask a neighbour for food", int(id), "")
	return _thread("shortage:food", "shortage", "Out of food", 1, "Ask a neighbour for food", -1, "plaza")


static func _shortage_good(cx: Dictionary, good: String) -> Dictionary:
	var head := "Short of %s" % good
	if str(cx["v"].get("place", "")) == "market":
		return _thread("shortage:%s" % good, "shortage", head, 2, "Buy or trade for %s" % good, -1, "")
	return _thread("shortage:%s" % good, "shortage", head, 1, "Find %s at the market" % good, -1, "market")


static func _quiet(cx: Dictionary) -> Dictionary:
	## Nothing pressing: say hello to whoever is awake beside you (by name), then go where the day's trade is.
	## Named for the hour, not the dawn.
	var mins := (int(cx["tick"]) % int(cx["per_day"])) * 1440 / int(cx["per_day"])
	var head := "Morning in Aorangi" if mins < 720 else ("Afternoon in Aorangi" if mins < 1080 else "Evening in Aorangi")
	if not cx["talked"].is_empty():
		return _thread("morning", "quiet_morning", head, 2, "Visit the market or strike a deal", -1, "market")
	var hi := Card.greet(cx["v"], cx["names"], int(cx.get("listener", -1)), int(cx["me_id"]))
	if not hi.is_empty():
		return _thread("morning", "quiet_morning", head, 1, "Say hello to %s" % _first(cx, int(hi["id"]), str(hi["name"])),
				int(hi["id"]), "")
	return _thread("morning", "quiet_morning", head, 1, "Greet someone nearby", -1, "plaza")


static func _settled(cx: Dictionary, kind: String, id: String, head: String, text: String, target: int) -> Dictionary:
	## A thread closed now, held for the hour. Its headline says what it was in words that still hold once it is
	## over ("Ran out of food", "Bo was feverish", "Ari asked you"), never the stake as standing: the line reads
	## "headline · beat", so "Out of food · Food in hand" said both at once (the Wave E playtest, §3.8).
	var t := _thread(id, kind, head, 3, text, target, "")
	t["done"] = true
	t["since"] = int(cx["tick"])
	return t


static func _thread(id: String, kind: String, head: String, beat: int, text: String, target: int, place: String) -> Dictionary:
	return {"id": id, "kind": kind, "headline": _fit(head, HEADLINE_MAX), "beat": beat, "beat_text": text,
			"target_id": target, "target_place": place, "done": false, "since": -1}


# ---------------------------------------------------------------- what the view and the events say

static func _soonest_ask(v: Dictionary) -> Dictionary:
	## The ask waiting on you that lapses first (as game_rules.ask_prompt picks it).
	var best := {}
	for q in v.get("asks", []):
		if q is Dictionary and (best.is_empty() or int(q.get("until", 0)) < int(best.get("until", 0))):
			best = q
	return best


static func _asked_since(cx: Dictionary, since: int) -> bool:
	## Whether an ask waiting on you now arrived after tick `since` (its `ask` event, by the asker to you), not
	## one that was already waiting when the last thread settled.
	if _soonest_ask(cx["v"]).is_empty():
		return false
	var me_id := int(cx["me_id"])
	for q in cx["v"].get("asks", []):
		if not q is Dictionary:
			continue
		var from := int(q.get("from", -1))
		for e in cx["events"]:
			if e is Dictionary and str(e.get("kind", "")) == "ask" and e.get("actor") != null and int(e["actor"]) == from \
					and int(e.get("tick", -1)) > since and e.get("data", {}) is Dictionary \
					and int(e.get("data", {}).get("to", -1)) == me_id:
				return true
	return false


static func _soonest(cs: Array) -> Dictionary:
	## The promise that falls due first; one with no due time left (it kept missing) after those that have one.
	var best := {}
	for c in cs:
		if best.is_empty() or (c.get("due") != null and (best.get("due") == null or int(c["due"]) < int(best["due"]))):
			best = c
	return best


static func _last_fire(cx: Dictionary) -> int:
	## The tick of the latest fire within the last day, or -1.
	var best := -1
	for t in cx["stakes"]["fire_any"]:
		if int(t) <= int(cx["tick"]) and int(cx["tick"]) - int(t) < int(cx["per_day"]):
			best = maxi(best, int(t))
	return best


static func _helped_since(cx: Dictionary, ft: int) -> bool:
	## Whether you have given, dealt or kept your word since the fire at `ft`.
	var me_id := int(cx["me_id"])
	for e in cx["events"]:
		if not e is Dictionary or int(e.get("tick", -1)) < ft:
			continue
		var d: Dictionary = e.get("data", {}) if e.get("data") is Dictionary else {}
		var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
		match str(e.get("kind", "")):
			"kept", "mended":
				if mine:
					return true
			"deal":
				var party := mine or int(d.get("from", -1)) == me_id or int(d.get("to", -1)) == me_id
				if party and d.get("ok", false):
					return true
			"receipt":
				if mine and d.get("ok", false) and str(d.get("action", "")) in HELP_ACTS:
					return true
	return false


static func _sick_one(cx: Dictionary) -> int:
	## Who has the fever: you first, else the first one awake within reach, else the first awake in sight.
	if _ill(cx["v"].get("sick", 0)):
		return int(cx["me_id"])
	for id in cx["near"]:
		if cx["people"][id].get("sick", false):
			return id
	for p in cx["v"].get("seen", []):
		if p is Dictionary and p.get("sick", false) and _seen_awake(p):
			return int(p.get("id", -1))
	return -1


static func _seen_awake(p: Dictionary) -> bool:
	## Entries in `present` and within-reach `seen` carry `asleep`; distant `seen` omits it (inhabitant.py), so
	## someone standing still inside a house_* from afar is not assumed awake (walkers and outdoor places are).
	if p.has("asleep"):
		return not bool(p["asleep"])
	if p.get("route") != null or p.has("track"):
		return true
	return not str(p.get("place", "")).begins_with("house_")


static func _ill(s) -> bool:
	## The view's `sick` is the days the sickness has left; a bare true reads as ill too.
	if s is bool:
		return s
	return typeof(s) in [TYPE_INT, TYPE_FLOAT] and int(s) > 0


static func _last_place(cx: Dictionary, id: int) -> String:
	## Where `id` was last seen to be: their entry in sight, else the last arrival, waking or talk of theirs.
	var p = cx["people"].get(id, {}).get("place")
	if p != null and str(p) != "":
		return str(p)
	for i in range(cx["events"].size() - 1, -1, -1):
		var e = cx["events"][i]
		if e is Dictionary and e.get("actor") != null and int(e["actor"]) == id \
				and str(e.get("kind", "")) in ["arrive", "wake", "talk", "meet"]:
			var d = e.get("data", {})
			if d is Dictionary and d.get("place") != null:
				return str(d["place"])
	return ""


static func _find(cx: Dictionary, who: String, at: String) -> String:
	return "Find %s" % who if at == "" else "Find %s at %s" % [who, Words.place(at, cx["me"])]


static func _by(due, tick: int, per_day: int) -> String:
	## A due time in a few words: "by noon", "by dusk tomorrow", "by 21:00 on Day 4"; "" with none left.
	if due == null:
		return ""
	var mins := (int(due) % per_day) * 1440 / per_day
	var at := "noon" if mins == 720 else ("dusk" if mins == 1080 else Words.clock(int(due), per_day).get_slice(", ", 1))
	var days := int(due) / per_day - tick / per_day
	if days == 1:
		return "by %s tomorrow" % at
	if days > 1:
		return "by %s on Day %d" % [at, int(due) / per_day + 1]
	return "by %s" % at


static func _goods(what) -> String:
	## A promise's counts in words: "2 food", "1 food and 3 coin", "1 food, 2 wood and 3 coin".
	var parts := []
	if what is Dictionary:
		var keys: Array = what.keys().filter(func(k): return not str(k) in ["food", "coin"])
		keys.sort()
		for k in ["food", "coin"] + keys:
			if int(what.get(k, 0)) > 0:
				parts.append("%d %s" % [int(what[k]), str(k)])
	if parts.is_empty():
		return "something"
	if parts.size() == 1:
		return parts[0]
	return "%s and %s" % [", ".join(parts.slice(0, parts.size() - 1)), parts[-1]]


static func _first(cx: Dictionary, id: int, fallback: String = "") -> String:
	## A villager's first name: from the names you know, their entry in sight, or the ask they made.
	var full := str(cx["names"].get(id, ""))
	if full == "":
		full = str(cx["people"].get(id, {}).get("name", fallback))
	full = full.strip_edges()
	return full.split(" ")[0] if full != "" else "Someone"


static func _hold(per_day: int) -> int:
	## How long a settled thread stays up: an hour of the clock.
	return maxi(1, per_day / 24)


static func _settle_gift_words(sub_promises: Dictionary, me_id: int, them_id: int) -> String:
	## Exact single-good gift ("3 coin", "2 food") that matches `contracts._settle_what` for `me_id -> them_id`,
	## or "" when a typed gift cannot settle the soonest-due open debt (two goods, non-food/coin, count > 9, or come).
	## Mirrors `contracts._owed` order: lowest due, then contract id, then clause index.
	var best_key := []
	var best_clause := {}
	for cid in sub_promises:
		var clauses = sub_promises[cid]
		if not (clauses is Array):
			continue
		for i in clauses.size():
			var c = clauses[i]
			if not (c is Dictionary):
				continue
			if str(c.get("state", "open")) != "open" or str(c.get("kind", "hand")) == "come":
				continue
			if int(c.get("by", -1)) != me_id or int(c.get("to", -1)) != them_id:
				continue
			var due_key := int(c["due"]) if c.get("due") != null else (1 << 30)
			var key := [due_key, int(cid), i]
			if best_key.is_empty() or key < best_key:
				best_key = key
				best_clause = c
	if best_clause.is_empty():
		return ""
	var what = best_clause.get("what", {})
	if not (what is Dictionary):
		return ""
	var good := ""
	var count := 0
	for k in what:
		var n := int(what[k])
		if n <= 0:
			continue
		var ks := str(k)
		if ks != "food" and ks != "coin":
			return ""  # typed hands reads food and coin only
		if good != "":
			return ""  # two goods: a single hands reading never settles both
		good = ks
		count = n
	if good == "" or count < 1 or count > 9:
		return ""  # hands reads counts 1..9 (or "all")
	return "%d %s" % [count, good]


static func _add(out: Array, label: String, text: String) -> void:
	if out.size() >= STARTERS_MAX or out.any(func(s): return s["label"] == label or s["text"] == text):
		return
	out.append({"label": _fit(label, LABEL_MAX), "text": _fit(text, TEXT_MAX)})


static func _fit(s: String, n: int) -> String:
	return s if s.length() <= n else s.substr(0, n - 1) + "…"
