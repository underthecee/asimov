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


static func take(book: Dictionary, e: Dictionary, me_id: int) -> void:
	## Follow one event into `book`: {contract's event id: [{by, to, what, due, state}]}, a clause each, for the
	## contracts this body is part of. A clause's state: "open", "done", "broken" (and never made good).
	var d: Dictionary = e.get("data", {})
	match str(e.get("kind", "")):
		"contract":
			if not d.has("clauses") or not d.get("parties", []).any(func(p): return int(p) == me_id):
				return
			var clauses := []
			for c in d["clauses"]:
				clauses.append({"by": int(c["by"]), "to": int(c["to"]), "what": c.get("what", {}), "due": c.get("due"),
						"state": str(c.get("state", "open")), "kind": str(c.get("kind", "hand"))})
			book[int(e["id"])] = clauses
		"kept", "breach", "missed", "mended":
			var cid := int(d.get("contract", -1))
			var i := int(d.get("clause", -1))
			if not book.has(cid) or i < 0 or i >= book[cid].size():
				return
			var c: Dictionary = book[cid][i]
			match str(e["kind"]):
				"kept", "mended":
					c["state"] = "done"
				"breach":
					c["state"] = "broken"
				"missed":
					c["due"] = d.get("due")  # it falls due again, or is handed over when the two next meet
			if book[cid].all(func(x): return x["state"] == "done"):
				book.erase(cid)


static func lines(book: Dictionary, me_id: int, names: Dictionary, tick: int) -> Array:
	## The promises that stand, one line a clause: what you owe first, then what you are owed, soonest due first;
	## then words broken and not made good.
	var mine := []
	var theirs := []
	var broken := []
	for cid in book:
		for c in book[cid]:
			var other := int(c["to"]) if int(c["by"]) == me_id else int(c["by"])
			var who := str(names.get(other, "someone"))
			var first := str(names.get(other, "Someone"))  # where the name opens the line
			var what := goods(c)
			var come: bool = c["kind"] == "come"
			var key := int(c["due"]) if c["due"] != null else 1 << 30
			if c["state"] == "open" and int(c["by"]) == me_id:
				mine.append([key, "You owe %s %s %s." % [who, what, when(c["due"], tick)]])
			elif c["state"] == "open":
				theirs.append([key, "%s owes you %s %s." % [first, what, when(c["due"], tick)]])
			elif c["state"] == "broken" and come and int(c["by"]) == me_id:
				broken.append([key, "[color=#e07070]You broke your word to %s: you never came. Go to them and settle to make good.[/color]" % who])
			elif c["state"] == "broken" and come:
				broken.append([key, "[color=#e07070]%s broke their word to you: they never came.[/color]" % first])
			elif c["state"] == "broken" and int(c["by"]) == me_id:
				broken.append([key, "[color=#e07070]You broke your word to %s: %s is still owed. Hand it over to make good.[/color]" % [who, what]])
			elif c["state"] == "broken":
				broken.append([key, "[color=#e07070]%s broke their word to you: %s is still owed.[/color]" % [first, what]])
	var out := []
	for group in [mine, theirs, broken]:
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
