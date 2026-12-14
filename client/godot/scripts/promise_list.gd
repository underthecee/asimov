# contract-1: the "later" part of the Trade panel and the list of promises that stand, apart from the widgets
# (ctl_inhabitant.gd builds them). The engine holds every promise as a record, checks every offer itself, and
# says what happened to each in events (contract, kept, breach, missed, mended); this only follows those events
# for the body's own promises, and words a due time as the engine does.
extends RefCounted

const Offer := preload("res://scripts/offer_box.gd")

const COUNTS := ["food", "coin"]            # contracts.COUNTS: a promise names counts only
const SLOTS := {72: "noon", 108: "dusk"}    # contracts.SLOTS: the ticks of a day a promise may fall due at
const DAY := 144                            # sim.TICKS_PER_DAY
const DUE_MIN := 6                          # contracts.DUE_MIN: a due time is at least an hour off as the offer lands
const MAX_DAYS := 2                         # contracts.DEFAULTS: max_days, max_food, max_coin
const MAX := {"food": 3, "coin": 30}
const SOON := 12                            # contract-1b: two hours, in ticks; a clause you owe this near its due time is said once
const VISIT := "a visit"                    # contracts.VOW_WHAT: G2's promise to come, where goods would be named
# plans-1 (engine 83): a promise to come may hold a place and a time (contracts.PLAN_PLACES, PLAN_TIMES)
const PLACES := {"market": "at the market", "plaza": "at the plaza", "woods": "in the woods", "field": "at the field",
		"workshop": "at the workshop"}
const TIMES := {"morning": "in the morning", "noon": "at noon", "afternoon": "in the afternoon", "dusk": "at dusk", "night": "at night"}  # contracts.PLAN_SAID, by the clause's `time` (plan-hours, engine 85)


static func held(act: Dictionary) -> bool:
	## Whether this world holds promises: the welcome's verbs.act then lists `later`.
	return act.has("later")


static func dues(tick: int) -> Array:
	## The due times an offer sent at `tick` may name, soonest first. The engine judges it as the offer lands,
	## so one exactly an hour off is left out.
	var out := []
	var at: Array = SLOTS.keys()
	at.sort()
	for d in range(MAX_DAYS + 1):
		for s in at:
			var due: int = tick - tick % DAY + d * DAY + int(s)
			if due - tick > DUE_MIN and due - tick <= MAX_DAYS * DAY:
				out.append(due)
	return out


static func when(due, tick: int) -> String:
	## A due time said at `tick`, as the engine says it (contracts.due_said): "by dusk today", "by noon tomorrow",
	## "by noon on Day 4", the day numbered from 1, as the client's clock and (since contract-1b) every word the
	## engine writes number it. A promise that kept missing has no due time left: "when you next meet".
	if due == null:
		return "when you next meet"
	var days: int = int(due) / DAY - tick / DAY
	var slot := str(SLOTS.get(int(due) % DAY, "bedtime"))  # G2: a promise to come falls due at a bedtime
	if days == 0:
		return "by %s today" % slot
	if days == 1:
		return "by %s tomorrow" % slot
	return "by %s on Day %d" % [slot, int(due) / DAY + 1]


static func place_words(c: Dictionary, names: Dictionary = {}, me: Dictionary = {}) -> String:
	## Where a clause's meeting or delivery sits in words ("in the woods", "at Ismi Anan's home"), matching tw_x.
	if c.get("place") == null:
		return ""
	var pl := str(c["place"])
	if PLACES.has(pl):
		return PLACES[pl]
	if pl.begins_with("home_"):
		var owner_id := -1
		if c.get("owner") != null:
			owner_id = int(c["owner"])
		elif not me.is_empty():
			var my_id := int(me.get("id", -1))
			if str(me.get("home", "")) == pl:
				owner_id = my_id
			elif int(c.get("by", -1)) == my_id:
				owner_id = int(c.get("to", -1))
			elif int(c.get("to", -1)) == my_id:
				owner_id = int(c.get("by", -1))
		if owner_id >= 0 and names.has(owner_id):
			return "at %s's home" % str(names[owner_id])
		if not me.is_empty() and str(me.get("home", "")) == pl:
			return "at home"
		return "at their home"
	return "at the %s" % pl


static func by(c: Dictionary, tick: int, names: Dictionary = {}, me: Dictionary = {}) -> String:
	## A clause's due time in words (matching contracts.plan_x and sim_twoway.tw_x). come-2 (engine 68): a one-way
	## legacy promise to come without a slot uses "at the latest" + when(); a missed delivery with due == null is
	## owed when you next meet.
	if c.get("due") == null and str(c.get("kind", "hand")) != "come":
		return when(null, tick)
	var p := place_words(c, names, me)
	var tw := str(c.get("tw", ""))
	if tw == "soon":
		var w := when(c.get("due"), tick)
		return ("%s %s" % [p, w]).strip_edges()
	if tw in ["hour", "day"] and c.get("at") != null:
		var at := int(c["at"])
		var days: int = at / DAY - tick / DAY
		var day := "today" if days == 0 else ("tomorrow" if days == 1 else "on Day %d" % [at / DAY + 1])
		var hour_ticks := maxi(1, DAY / 24)
		var w := ("at %02d:00 %s" % [(at % DAY) / hour_ticks, day]) if tw == "hour" else day
		return ("%s %s" % [p, w]).strip_edges()
	if c.get("at") != null and (c.get("due") != null or str(c.get("kind", "hand")) == "come"):
		# plans-1: the place and the time the words named: "in the woods at dusk today" (plans-2b: not once a
		# promise to bring was waited for alone: it is then owed when you next meet)
		var at := int(c["at"])
		var days: int = at / DAY - tick / DAY
		var day := "today" if days == 0 else ("tomorrow" if days == 1 else "on Day %d" % [at / DAY + 1])
		var parts := []
		if p != "":
			parts.append(p)
		parts.append("%s %s" % [TIMES[str(c["time"])], day] if TIMES.has(str(c.get("time", ""))) else day)
		return " ".join(parts)
	return ("at the latest " if str(c.get("kind", "hand")) == "come" else "") + when(c.get("due"), tick)


static func hhmm(tick: int) -> String:
	## The time of day of `tick`, as the client's clock says it (inhabit_ui.clock): "13:40".
	var m := (tick % DAY) * 1440 / DAY
	return "%02d:%02d" % [m / 60, m % 60]


static func side(picked: Dictionary) -> Dictionary:
	## One promised side as the act carries it: counts of food and coin, each only when it holds something.
	var out := {}
	for k in COUNTS:
		var n := clampi(int(picked.get(k, 0)), 0, int(MAX[k]))
		if n > 0:
			out[k] = n
	return out


static func goods(c: Dictionary) -> String:
	## A clause's goods in words, or G2's "a visit" for a promise to come.
	return VISIT if str(c.get("kind", "hand")) == "come" else Offer.words(c.get("what", {}), {})


static func later(give: Dictionary, want: Dictionary, due: int):
	## The act's `later`, or null when nothing is promised either way.
	if give.is_empty() and want.is_empty():
		return null
	return {"give": give, "want": want, "due": due}


static func _side_words(now: Dictionary, then: Dictionary, due, tick: int, kinds: Dictionary, promised: bool) -> String:
	var parts := []
	if not Offer.empty(now):
		parts.append(Offer.words(now, kinds) + (" now" if promised else ""))
	if not then.is_empty():
		parts.append("%s %s" % [Offer.words(then, kinds), when(due, tick)])
	return " and ".join(parts)


static func terms(give: Dictionary, want: Dictionary, l, tick: int, kinds: Dictionary) -> Array:
	## [what you hand over, what you get], each in words with its time: "4 coin now", "1 food by dusk today".
	var lg: Dictionary = {} if l == null else l.get("give", {})
	var lw: Dictionary = {} if l == null else l.get("want", {})
	var due = null if l == null else l.get("due")
	return [_side_words(give, lg, due, tick, kinds, l != null), _side_words(want, lw, due, tick, kinds, l != null)]


static func summary(give: Dictionary, want: Dictionary, l, who: String, tick: int, kinds: Dictionary) -> String:
	## What the Offer button will send, in a line. With nothing promised it is the Trade panel's own line.
	if l == null:
		return Offer.summary(give, want, who, kinds)
	var t := terms(give, want, l, tick, kinds)
	if t[1] == "":
		return "Offer %s %s, asking nothing back." % [who, t[0]]
	if t[0] == "":
		return "Ask %s for %s, offering nothing." % [who, t[1]]
	return "Offer %s %s for %s." % [who, t[0], t[1]]


static func _paid_good(d: Dictionary, owed = {}) -> String:
	var act := str(d.get("action", ""))
	if act == "give_food":
		return "food"
	if act == "give_coin":
		return "coin"
	var gives = d.get("gives")
	if gives is Dictionary:
		var ks := []
		for k in gives:
			if str(k) != "things" and int(gives[k]) > 0 and (not (owed is Dictionary) or owed.is_empty() or owed.has(k)):
				ks.append(str(k))
		if ks.size() == 1:
			return ks[0]
	if owed is Dictionary and not owed.is_empty():
		var hits := []
		for k in owed:
			if str(k) != "things" and d.has(k):
				hits.append(str(k))
		if hits.size() == 1:
			return hits[0]
	if d.has("food") != d.has("coin"):
		return "food" if d.has("food") else "coin"
	return ""


static func take(book: Dictionary, e: Dictionary, me_id: int) -> void:
	## Follow one event into `book`: {contract's event id: [{by, to, what, due, state}]}, a clause each, for the
	## contracts this body is part of. A clause's state: "open", "done", "broken" (and never made good). come-2: a
	## clause kept or made good stays, with its `ended` tick and `end` ("kept" or "mended"), for the rest of that day,
	## so the list says how it ended; a contract all done by an earlier day leaves the book.
	var d: Dictionary = e.get("data", {})
	var day := int(e.get("tick", 0)) / DAY
	for cid in book.keys():
		if book[cid].all(func(x): return x["state"] == "done" and int(x.get("ended", 0)) / DAY < day):
			book.erase(cid)
	match str(e.get("kind", "")):
		"contract":
			if not d.has("clauses") or not d.get("parties", []).any(func(p): return int(p) == me_id):
				return
			var clauses := []
			for c in d["clauses"]:
				var w = c.get("what", {})
				var orig: Dictionary = w.duplicate() if w is Dictionary else {}
				clauses.append({"by": int(c["by"]), "to": int(c["to"]), "what": orig.duplicate(), "orig_what": orig,
						"_paid_ids": {}, "due": c.get("due"),
						"state": str(c.get("state", "open")), "kind": str(c.get("kind", "hand")),
						"said": str(d.get("said", ""))})  # come-2: a vow's words, as the villager said them
				for k in ["at", "place", "time", "mine", "tw", "owner"]:  # plans-1, two-way; plans-2a: `mine`
					if c.get(k) != null:
						clauses[-1][k] = c[k]
			book[int(e["id"])] = clauses
		"receipt", "deal":  # part B: a give paid toward a clause owes that much less (contracts._left)
			var tw = d.get("toward")
			if tw is Array and tw.size() == 2 and d.get("pays") != null and book.has(int(tw[0])) \
					and int(tw[1]) >= 0 and int(tw[1]) < book[int(tw[0])].size():
				var c: Dictionary = book[int(tw[0])][int(tw[1])]
				var paid_ids: Dictionary = c.get("_paid_ids", {})
				var eid = e.get("id")
				if eid != null and paid_ids.has(int(eid)):
					return
				var g := _paid_good(d, c.get("what", {}))
				if g != "" and c["what"] is Dictionary:
					if eid != null:
						paid_ids[int(eid)] = true
						c["_paid_ids"] = paid_ids
					var left := int(c["what"].get(g, 0)) - int(d["pays"])
					if left > 0:
						c["what"][g] = left
					else:
						c["what"].erase(g)
		"kept", "breach", "missed", "mended":
			var cid := int(d.get("contract", -1))
			var i := int(d.get("clause", -1))
			if not book.has(cid) or i < 0 or i >= book[cid].size():
				return
			var c: Dictionary = book[cid][i]
			match str(e["kind"]):
				"kept", "mended":
					c["state"] = "done"
					c["ended"] = int(e.get("tick", 0))
					c["end"] = str(e["kind"])
					if c.get("orig_what", {}).is_empty() and d.get("gives") is Dictionary:
						c["orig_what"] = d["gives"].duplicate()
					if int(d.get("alone", 0)) == 1:  # plans-1: it waited its hour at the place and nobody came
						c["alone"] = 1
				"breach":
					c["state"] = "broken"
					c["broke"] = int(e.get("tick", 0))
					for x in book[cid]:  # plans-2a: the villager never came, so the player's half is void, unless a
						if x != c and x.get("mine") != null and x["state"] == "open":  # `kept` (alone) follows
							x["state"] = "done"
							x["ended"] = int(e.get("tick", 0))
							x["end"] = "void"
				"missed":
					if c.get("at") != null and d.get("due") != null:  # plans-1: the same hour, a day on
						c["at"] = int(c["at"]) + int(d["due"]) - int(c["due"])
					for x in book[cid]:  # plans-2a: the player's half follows the villager's hour
						if x != c and x.get("mine") != null and x["state"] == "open":
							x["at"] = c.get("at")
							x["due"] = d.get("due")
					c["due"] = d.get("due")  # it falls due again, or is handed over when the two next meet


static func lines(book: Dictionary, me_id: int, names: Dictionary, tick: int, me: Dictionary = {}) -> Array:
	## The promises that stand, one line a clause: what you owe first, then what you are owed, soonest due first;
	## then words broken and not made good; then (come-2) words kept or made good today, with their time.
	var mine := []
	var theirs := []
	var broken := []
	var ended := []
	for cid in book:
		for c in book[cid]:
			var other := int(c["to"]) if int(c["by"]) == me_id else int(c["by"])
			var who := str(names.get(other, "someone"))
			var first := str(names.get(other, "Someone"))  # where the name opens the line
			var what := goods(c)
			var come: bool = c["kind"] == "come"
			var key := int(c["due"]) if c["due"] != null else 1 << 30
			var said := str(c.get("said", "")).replace("[", "[lb]")  # a villager's words, never BBCode (as inhabit_ui's)
			if c["state"] == "open" and int(c["by"]) == me_id:
				mine.append([key, "You owe %s %s %s." % [who, what, by(c, tick, names, me)]])
			elif c["state"] == "open" and come and said != "":  # come-2: the time they named, in their words
				theirs.append([key, "%s owes you %s, %s. They said: \"%s\"" % [first, what, by(c, tick, names, me), said]])
			elif c["state"] == "open":
				theirs.append([key, "%s owes you %s %s." % [first, what, by(c, tick, names, me)]])
			elif c["state"] == "done" and c.get("end", "kept") == "void":
				pass  # plans-2a: they never came and nobody saw whether you did: nothing to say
			elif c["state"] == "done" and int(c.get("ended", -DAY)) / DAY == tick / DAY:
				var at := hhmm(int(c["ended"]))
				var late: bool = c.get("end", "kept") == "mended"
				var kept_what := VISIT if come else Offer.words(c.get("orig_what", c.get("what", {})), {})
				if kept_what == "":
					kept_what = what if what != "" else "what you promised"
				var line := ""
				if int(c["by"]) == me_id:
					line = ("You went to find %s" % who) if come else ("You handed %s %s" % [who, kept_what])
					if come and c.get("place") != null and not late:  # plans-2a: your half of a meeting
						line = ("You waited for %s %s" if c.get("alone") != null else "You met %s %s") % [
								who, place_words(c, names, me)]
				else:
					line = ("%s came to find you" % first) if come else ("%s handed you %s" % [first, kept_what])
					if come and c.get("place") != null:  # plans-1
						line = ("%s waited for you %s" if c.get("alone") != null else "%s met you %s") % [
								first, place_words(c, names, me)]
				line += (" late at %s and made good %s word." % [at, "your" if int(c["by"]) == me_id else "their"]) if late \
						else " at %s, as promised." % at
				ended.append([int(c["ended"]), "[color=#80d080]%s[/color]" % line])
			elif c["state"] == "broken" and come and int(c["by"]) == me_id and c.get("mine") != null:
				# plans-2a: made good by meeting them face to face before the end of the day after
				var left: int = int(c.get("broke", 0)) / DAY + 1 - tick / DAY
				var fix := "" if left < 0 else " Make good: find %s by %s." % [who, "tomorrow's bedtime" if left > 0 else "bedtime today"]
				broken.append([key, "[color=#e07070]You broke your word to %s: you never came.%s[/color]" % [who, fix]])
			elif c["state"] == "broken" and come and int(c["by"]) == me_id:
				broken.append([key, "[color=#e07070]You broke your word to %s: you never came. Go to them and settle to make good.[/color]" % who])
			elif c["state"] == "broken" and come:
				broken.append([key, "[color=#e07070]%s broke their word to you: they never came.[/color]" % first])
			elif c["state"] == "broken" and int(c["by"]) == me_id:
				broken.append([key, "[color=#e07070]You broke your word to %s: %s is still owed. Hand it over to make good.[/color]" % [who, what]])
			elif c["state"] == "broken":
				broken.append([key, "[color=#e07070]%s broke their word to you: %s is still owed.[/color]" % [first, what]])
	var out := []
	for group in [mine, theirs, broken, ended]:
		group.sort_custom(func(a, b): return a[0] < b[0] or (a[0] == b[0] and a[1] < b[1]))
		for x in group:
			out.append(x[1])
	return out


static func due_soon(book: Dictionary, me_id: int, names: Dictionary, tick: int, said: Dictionary) -> Array:
	## contract-1b (Steering 2026-12-04 05:22Z): what you owe that falls due within SOON ticks, a line each, said once
	## per clause and due time (`said` remembers them; a missed clause due again is said again). Read off the same
	## events as the list, with no event of its own: the engine's log is untouched. Yours whether you promised it or
	## the body owed it before you took it.
	var out := []
	for cid in book:
		for i in book[cid].size():
			var c: Dictionary = book[cid][i]
			if c["state"] != "open" or int(c["by"]) != me_id or c["due"] == null:
				continue
			var left := int(c["due"]) - tick
			var key := "%d:%d:%d" % [int(cid), i, int(c["due"])]
			if left < 0 or left > SOON or said.has(key):
				continue
			said[key] = true
			out.append([int(c["due"]), "[color=#e0b050]Due soon: you owe %s %s %s.[/color]" % [
					str(names.get(int(c["to"]), "someone")), goods(c), when(c["due"], tick)]])
	out.sort_custom(func(a, b): return a[0] < b[0] or (a[0] == b[0] and a[1] < b[1]))
	return out.map(func(x): return x[1])
