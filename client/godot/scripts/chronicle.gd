# Aorangi Wave B (01-progression-architecture.md §7.4 and §7.1; 03-client-ux-spec.md §2.5): the session chronicle.
# Built client side from the events the client already holds (and, for the purse, the views it was sent), so it
# changes nothing in the log. build() reads one body's span of ticks; every line is a fact, and every turning point
# and beat cites the real event it rests on:
#   turning_points  at most MAX_TURNING, by RANKS: a promise kept, broken or made good that you were party to; aid you
#                   gave someone who asked for it; a household's first sign (the view's standing signs, ctx.signs); a
#                   promise made; sick kin recovered; a granary draw by your household; a trade with someone. Ties go
#                   by tick, then event id: the same events give the same pick, in any order and with repeats;
#   chapters        each village day of the span in the clock's chapters (almanac.chapters_of_day), with the ranked
#                   events in each as its beats (a night piece only when something happened in it);
#   open_threads    what stands at the span's end: promises open each way, broken words not made good, sick kin, and
#                   the household's winter gap by the village's custom (almanac.coming_order);
#   day_rows        a row a village day: what you made and sold, your purse's change, promises kept and broken (as
#                   session_arc counts them), the tasks you finished and what you heard said of you.
# The purse is read, never summed: a sale at the market or a meal bought names no coin (its price is the market's in
# force), so coin_delta comes from purse readings, ctx.purse {view tick: view.coin}. A view's tick is one past the
# last tick it has seen, so a row's change is purse[its last tick + 1] - purse[its first tick]; coin_exact says the
# readings bracket the row's ticks exactly, and with fewer than two readings in it coin_delta is null, never a guess.
# Wave E C-E3 (Engine 157): chest_day reads a day of the village chest's as the notice board posts it (view.chest's
# last_day), and civic_recap says it in one line with no number in it, for the dawn card the morning after you read the
# board ("The chest paid the watch and stocked the granary."). The board's spend line reads the day through chest_day
# too, so the recap never names a part the board didn't post. Engine 156 sends no last_day: nothing is said.
# Pure and static: tests/test_chronicle.gd reads it headless against the engine's own days (fixtures/days.json).
extends RefCounted

const Almanac := preload("res://scripts/almanac.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Offer := preload("res://scripts/offer_box.gd")

const DAY := 144               # asiimov.sim_base.TICKS_PER_DAY, where a caller says none
const MAX_TURNING := 5
const MAX_BEATS := 6           # a chapter holds 3 to 6 lines (01 §7.1)
const RANKS := {"word": 1, "aid": 2, "sign": 3, "promise": 4, "recovered": 5, "granary": 6, "trade": 7}
const ASKS := ["ask_food", "ask_kin"]       # what someone in need asks you for
const GIFTS := ["give_food", "give_coin"]   # a gift of yours (your receipt)
const PERSON_TRADES := ["buy_from", "trade"]  # someone's ask to buy of you that you said yes to (their receipt; trade-1's
                                              # "trade" is a supply buy)
const STALL_SELLS := ["sell_at_stall"]      # your sale to the goods stall (invariants.STALL_SELLS)
const QUOTE_MAX := 72


static func build(evs: Array, me_id: int, start_tick: int, end_tick: int, names: Dictionary, roles: Dictionary,
		goods_tbl, year: Dictionary = {}, per_day: int = DAY, tasks_done: Dictionary = {}, ctx: Dictionary = {}) -> Dictionary:
	## The chronicle of body `me_id` over ticks [start_tick, end_tick]: {who, span {from, to}, turning_points [{event,
	## tick, when, kind, rank, line}], chapters [{day, key, label, n, from, to, beats}], open_threads [{kind, line,
	## event?, ...}], day_rows [{day, from, to, made, sold, coin_delta, coin_exact, kept, broken, tasks_done, tasks_n,
	## heard}]}. `names` and `roles` by id (welcome.world.people); `goods_tbl` a goods table (or null: goods_table's
	## table in play); `year` welcome.world.year; `tasks_done` {day: [titles] or a count}. `ctx` (all optional):
	## purse {view tick: coin}, me (welcome.world.me, for place words), family (welcome.world.family), food (view.food
	## at the end), signs (view.standing.signs as each first came into view: Engine 156's [{event, tick, kind, word,
	## with, family}], worded by sign_line; one with its own `line` says that; one with no `kind`, as older fixtures
	## have, {family, house, word, event, tick}, says its house and word; one of a kind sign_line has no words for is
	## left out, as the Journal leaves it), sick_kin ([ids]). Events before start_tick still count toward what stands
	## open at its end; none after end_tick is read.
	var pd := maxi(1, per_day)
	var lo := start_tick
	var hi := maxi(start_tick, end_tick)
	var tbl = goods_tbl if goods_tbl != null else GoodsTable.current
	var all := events_upto(evs, hi)
	var span := all.filter(func(e): return _int(e.get("tick"), -1) >= lo)
	var ranked := ranked_events(all, me_id, names, tbl, ctx, lo, hi, pd)
	var by_rank := ranked.duplicate()
	by_rank.sort_custom(func(a, b): return _rank_key(a) < _rank_key(b))
	return {"who": {"id": me_id, "name": _full(names, me_id), "role": str(_by_id(roles, me_id, ""))},
			"span": {"from": lo, "to": hi},
			"turning_points": by_rank.slice(0, MAX_TURNING),
			"chapters": chapters(ranked, lo, hi, pd),
			"open_threads": open_threads(all, me_id, names, hi, pd, year, ctx, tbl),
			"day_rows": day_rows(span, me_id, names, lo, hi, pd, tasks_done, ctx, tbl)}


static func events_upto(evs: Array, hi: int) -> Array:
	## The events at or before tick `hi`, each once (by id: a backlog and a live tick may both carry one), in
	## (tick, id) order.
	var seen := {}
	var out := []
	for e in evs:
		if not e is Dictionary or _int(e.get("tick"), -1) < 0 or _int(e.get("tick"), -1) > hi:
			continue
		var eid := _int(e.get("id"))
		if eid >= 0:
			if seen.has(eid):
				continue
			seen[eid] = true
		out.append(e)
	out.sort_custom(func(a, b): return [_int(a.get("tick")), _int(a.get("id"))] < [_int(b.get("tick")), _int(b.get("id"))])
	return out


# ---------------------------------------------------------------- what turned

static func sign_house(s: Dictionary, names: Dictionary) -> String:
	## Household label for a view.standing.signs entry: explicit `house` if present, else the surname of `with`
	## ("the Mika house"), else "a household" if `family` is numeric.
	var house := str(s.get("house", "")).strip_edges()
	if house != "":
		return house
	var who_id := _int(s.get("with"))
	if who_id >= 0:
		var full := _full(names, who_id)
		if full != "":
			var parts := full.split(" ", false)
			return ("the %s house" % parts[-1]) if parts.size() >= 2 else ("%s's house" % parts[0])
	return "a household" if typeof(s.get("family")) in [TYPE_INT, TYPE_FLOAT] else ""


static func sign_line(s: Dictionary, names: Dictionary = {}, ev_by_id: Dictionary = {}, me_id: int = -1, pd: int = DAY, with_when: bool = false) -> String:
	## Plain-English wording for a view.standing.signs item: explicit `line` if present, else built from Engine 156's
	## real shape {event, tick, kind, word, with, family} (never reading standing's tier, cloud, or counts).
	var explicit := str(s.get("line", "")).strip_edges()
	if explicit != "":
		return explicit
	var kind := str(s.get("kind", ""))
	if kind == "":
		return ""
	var who_id := _int(s.get("with"))
	var full := _full(names, who_id) if who_id >= 0 else ""
	var who := _first(names, who_id) if full != "" else "someone"
	var who_open := _first(names, who_id) if full != "" else "Someone"
	var ev = ev_by_id.get(_int(s.get("event")))
	var ev_actor := _int(ev.get("actor")) if ev is Dictionary else -1
	var ev_data: Dictionary = ev.get("data") if (ev is Dictionary and ev.get("data") is Dictionary) else {}
	var body := ""
	match kind:
		"kept":
			body = "You kept your word to %s" % who
		"breach":
			body = "You broke your word to %s" % who
		"mended":
			body = "You made good your word to %s" % who
		"give_food":
			var n := maxi(1, _int(ev_data.get("food"), 1))
			var what := "%d food" % n if n > 1 else "food"
			if ev is Dictionary and me_id >= 0 and ev_actor == me_id:
				body = "You gave %s %s" % [who, what]
			elif ev is Dictionary and who_id >= 0 and ev_actor == who_id:
				body = "%s gave you %s" % [who_open, what]
			else:
				body = "Food shared with %s" % who
		"give_coin":
			var c := _int(ev_data.get("coin"), 0)
			var what := "%d coin" % c if c > 0 else "coin"
			if ev is Dictionary and me_id >= 0 and ev_actor == me_id:
				body = "You gave %s %s" % [who, what]
			elif ev is Dictionary and who_id >= 0 and ev_actor == who_id:
				body = "%s gave you %s" % [who_open, what]
			else:
				body = "Coin shared with %s" % who
		_:
			return ""
	if with_when and typeof(s.get("tick")) in [TYPE_INT, TYPE_FLOAT]:
		return "%s (%s)." % [body, when_words(int(s["tick"]), pd)]
	return "%s." % body


static func ranked_events(evs: Array, me_id: int, names: Dictionary, tbl, ctx: Dictionary, lo: int, hi: int, pd: int) -> Array:
	## Every event of ticks [lo, hi] that RANKS counts, as {event, tick, when, kind, rank, line}, in (tick, id) order.
	## `evs` in (tick, id) order (events_upto); earlier ones are read for what they explain (a promise's clauses, an
	## ask a gift answered).
	var kin := _kin(ctx, me_id)
	var clauses := {}  # contract event id -> its clauses
	var asked := {}    # someone in need -> the tick of their latest ask of you
	var ev_ids := {}   # real event id -> event dict present in evs
	var prepaid := _prepaid(evs)  # gift receipts of a "buy x hands" purchase (paid ahead, or handed back): not aid
	var out := []
	for e in evs:
		var tick := _int(e.get("tick"), -1)
		var eid := _int(e.get("id"))
		if eid >= 0:
			ev_ids[eid] = e
		var kind := str(e.get("kind", ""))
		var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
		var actor := _int(e.get("actor"))
		var to := _int(d.get("to"))
		var inside := tick >= lo and tick <= hi and eid >= 0
		var item := {}
		if kind == "contract":
			var cs = d.get("clauses")
			if cs is Array:
				clauses[eid] = cs
			var parties = d.get("parties")
			if inside and parties is Array and parties.any(func(p): return _int(p) == me_id):
				var line := _promise_line(cs if cs is Array else [], me_id, names, tbl, pd)
				if line != "":
					item = _item(e, "promise", line, pd)
		elif kind in ["kept", "mended", "breach"]:
			if inside and actor >= 0 and (actor == me_id or to == me_id):
				item = _item(e, "word", _word_line(kind, actor, d, clauses, me_id, names, tbl), pd)
				item["kind"] = kind
		elif kind == "ask":
			if actor >= 0 and actor != me_id and to == me_id and str(d.get("action", "")) in ASKS:
				asked[actor] = tick
		elif kind == "receipt" and inside and bool(d.get("ok", false)):
			var action := str(d.get("action", ""))
			if actor != me_id and to == me_id and action in ASKS:
				item = _item(e, "aid", "You gave %s food when they asked." % _who(names, actor), pd)
			elif actor == me_id and action in GIFTS and asked.has(to) and Almanac.day_index(int(asked[to]), pd) == Almanac.day_index(tick, pd) \
					and str(d.get("why", "")) != "paid" and not prepaid.has(eid):
				# a debt paid ("paid", toward a promise), or coin paid ahead for food bought by hand (or handed back), isn't aid
				var gave := {}
				for k in ["food", "coin"]:
					if _int(d.get(k), 0) > 0:
						gave[k] = _int(d[k])
				var what := side_words(gave, tbl)
				item = _item(e, "aid", "You gave %s %s when they asked." % [_who(names, to), what if what != "" else "something"], pd)
			elif actor != me_id and to == me_id and action in PERSON_TRADES:
				var coin := _int(d.get("coin"), 0)
				var what := "supplies" if action == "trade" else "food"  # trade-1's supply buy; else a sale of food asked of you
				item = _item(e, "trade", ("%s bought %s from you for %d coin." % [_who(names, actor, true), what, coin]) if coin > 0
						else "%s bought %s from you." % [_who(names, actor, true), what], pd)
		elif kind == "deal" and inside and bool(d.get("ok", false)):
			var line := _deal_line(d, me_id, names, tbl)
			if line.size() == 2:
				item = _item(e, line[0], line[1], pd)
		elif kind == "recover":
			var who := _int(d.get("agent"), actor)
			if inside and kin.has(who):
				item = _item(e, "recovered", "%s got well." % _who(names, who, true), pd)
		elif kind == "store_out":
			if inside and (actor == me_id or kin.has(actor)):
				# Engine 158 (F-C): the village shelf's wood for a household's hearth (why "hearth") and its remedy for
				# the sick (why "sick") leave the village store by the same event as the granary's food
				var who := "You" if actor == me_id else _who(names, actor, true)
				if _int(d.get("wood"), 0) > 0:
					item = _item(e, "granary", "%s took %d wood from the village shelf for the hearth." % [who, _int(d["wood"])], pd)
				elif _int(d.get("remedy"), 0) > 0:
					item = _item(e, "granary", "%s took a remedy from the village shelf." % who, pd)
				else:
					var n := maxi(1, _int(d.get("food"), 1))
					item = _item(e, "granary", ("You drew %d food from the village granary." % n) if actor == me_id
							else "%s drew %d food from the village granary." % [_who(names, actor, true), n], pd)
		if not item.is_empty():
			out.append(item)
	# a household's first sign: the earliest of each household's in the span (signs are the view's, each citing its event)
	var first := {}
	var signs = ctx.get("signs")
	if signs is Array:
		for s in signs:
			if not s is Dictionary or not ev_ids.has(_int(s.get("event"))):
				continue
			if s.get("kind") != null and str(s["kind"]) != "" and sign_line(s, names, ev_ids, me_id, pd, false) == "":
				continue  # a kind with no words here and no `line` of its own: left out, as the Journal leaves it
			var t := _int(s.get("tick"), -1)
			if t < lo or t > hi:
				continue
			var fam := _int(s.get("family"))
			if not first.has(fam) or [t, _int(s["event"])] < [_int(first[fam].get("tick")), _int(first[fam]["event"])]:
				first[fam] = s
	for fam in first:
		var s: Dictionary = first[fam]
		var line := sign_line(s, names, ev_ids, me_id, pd, false)
		if line == "":  # a sign with no `kind` (an older fixture's): its house and its word
			var house := sign_house(s, names)
			line = "A first sign from %s: %s." % [house if house != "" else "a household", str(s.get("word", "noted"))]
		out.append({"event": _int(s["event"]), "tick": _int(s["tick"]), "when": when_words(_int(s["tick"]), pd),
				"kind": "sign", "rank": RANKS["sign"], "line": line})
	# one line an event: where a sign cites an event ranked already (a kept word, a gift asked for), the better rank
	var best := {}
	for x in out:
		var id := int(x["event"])
		if not best.has(id) or int(x["rank"]) < int(best[id]["rank"]):
			best[id] = x
	out = best.values()
	out.sort_custom(func(a, b): return [int(a["tick"]), int(a["event"])] < [int(b["tick"]), int(b["event"])])
	return out


static func _prepaid(evs: Array) -> Dictionary:
	## The gift receipts of a "buy x hands" purchase (asiimov.sim_talk: the buyer's give_coin first, then the sale):
	## coin paid ahead, which the seller's sell_to ask names as its gift or a deal that carries `paid` cites among its
	## parents; and the seller's hand-back of it where the line bought nothing (Talk._buy_back: a give of the seller's
	## that cites the buyer's gift to them).
	var out := {}
	var gifts := {}  # an ok gift receipt's id -> [giver, receiver]
	for e in evs:
		if not e is Dictionary:
			continue
		var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
		var parents: Array = e.get("parents") if e.get("parents") is Array else []
		match str(e.get("kind", "")):
			"ask":
				if str(d.get("action", "")) == "sell_to" and _int(d.get("gift")) >= 0:
					out[_int(d.get("gift"))] = true
			"deal":
				if _int(d.get("paid"), 0) > 0:
					for p in parents:
						if _int(p) >= 0:
							out[_int(p)] = true
			"receipt":
				if bool(d.get("ok", false)) and str(d.get("action", "")) in GIFTS and _int(e.get("id")) >= 0:
					var giver := _int(e.get("actor"))
					var to := _int(d.get("to"))
					if parents.any(func(p): return gifts.has(_int(p)) and gifts[_int(p)] == [to, giver]):
						out[_int(e["id"])] = true  # handed back: their own coin, not a gift
					gifts[_int(e["id"])] = [giver, to]
	return out


static func _item(e: Dictionary, rank_key: String, line: String, pd: int) -> Dictionary:
	var tick := _int(e.get("tick"))
	return {"event": _int(e.get("id")), "tick": tick, "when": when_words(tick, pd), "kind": rank_key,
			"rank": int(RANKS[rank_key]), "line": line}


static func _rank_key(x: Dictionary) -> Array:
	return [int(x["rank"]), int(x["tick"]), int(x["event"])]


static func _word_line(kind: String, actor: int, d: Dictionary, clauses: Dictionary, me_id: int, names: Dictionary, tbl) -> String:
	## A promise kept, made good or broken, in words, yours or theirs.
	var mine := actor == me_id
	var other := _int(d.get("to")) if mine else actor
	var c := {}
	var cs = clauses.get(_int(d.get("contract")))
	var i := _int(d.get("clause"))
	if cs is Array and i >= 0 and i < cs.size() and cs[i] is Dictionary:
		c = cs[i]
	var come := str(c.get("kind", "hand")) == "come"
	var who := _who(names, other)
	var them := _who(names, other, true)
	match kind:
		"kept":
			var what := side_words(d.get("gives") if d.get("gives") is Dictionary else c.get("what", {}), tbl)
			if come:
				return ("You came to %s, as promised." % who) if mine else ("%s came to you, as promised." % them)
			if what == "":
				return ("You kept your word to %s." % who) if mine else ("%s kept their word to you." % them)
			return ("You handed %s %s, as promised." % [who, what]) if mine else ("%s handed you %s, as promised." % [them, what])
		"mended":
			return ("You made it good to %s." % who) if mine else ("%s made it good to you." % them)
	if come:
		return ("You never came to %s." % who) if mine else ("%s never came." % them)
	var owed := side_words(d.get("owed") if d.get("owed") is Dictionary else c.get("what", {}), tbl)
	var head := ("You broke your word to %s" % who) if mine else ("%s broke their word to you" % them)
	return head + (": %s still owed." % owed if owed != "" else ".")


static func _promise_line(cs: Array, me_id: int, names: Dictionary, tbl, pd: int) -> String:
	## A promise made, in words: yours if you promised anything in it, else theirs to you.
	var pick := {}
	for c in cs:
		if c is Dictionary and _int(c.get("by")) == me_id:
			pick = c
			break
	if pick.is_empty():
		for c in cs:
			if c is Dictionary and _int(c.get("to")) == me_id:
				pick = c
				break
	if pick.is_empty():
		return ""
	var what := "a visit" if str(pick.get("kind", "hand")) == "come" else side_words(pick.get("what", {}), tbl)
	if what == "":
		what = "something"
	var due := _due_words(pick.get("due"), pd)
	if _int(pick.get("by")) == me_id:
		return "You promised %s %s%s." % [_who(names, _int(pick.get("to"))), what, due]
	return "%s promised you %s%s." % [_who(names, _int(pick.get("by")), true), what, due]


static func _due_words(due, pd: int) -> String:
	## " by dusk on Day 3": a due time said once for good (the chronicle is read later, so never "today").
	if not (typeof(due) in [TYPE_INT, TYPE_FLOAT]):
		return ""
	var t := int(due)
	var day := Almanac.day_index(t, pd) + 1
	if pd != DAY:
		return " by Day %d" % day
	return " by %s on Day %d" % [str(Promises.SLOTS.get(posmod(t, DAY), "bedtime")), day]


static func _deal_line(d: Dictionary, me_id: int, names: Dictionary, tbl) -> Array:
	## A deal you were party to: ["trade" or "aid", its words], or [] (an ask of yours someone answered, a gift to you).
	var from := _int(d.get("from"))
	var to := _int(d.get("to"))
	if from != me_id and to != me_id:
		return []
	var other := to if from == me_id else from
	var move := str(d.get("move", ""))
	if move == "asks_food":
		if from == me_id:
			return ["aid", "You gave %s %d food when they asked." % [_who(names, other), maxi(1, _int(d.get("food"), 1))]]
		return []  # food you asked for and were given: their aid, not yours
	if move == "wants_to_buy_food":
		var n := maxi(1, _int(d.get("food"), 1))
		var coin := _int(d.get("coin"), 0) + _int(d.get("paid"), 0)
		if to == me_id:
			return ["trade", "You bought %d food from %s for %d coin." % [n, _who(names, other), coin]]
		return ["trade", "You sold %s %d food for %d coin." % [_who(names, other), n, coin]]
	var gives = d.get("gives") if d.get("gives") is Dictionary else {}   # from -> to
	var gets = d.get("gets") if d.get("gets") is Dictionary else {}      # to -> from
	var g := side_words(gives, tbl)
	var w := side_words(gets, tbl)
	if g == "" and w != "":  # an ask: `from` asked `to` for what it gets, and had it
		return ["aid", "You gave %s %s when they asked." % [_who(names, from), w]] if to == me_id else []
	if g == "" or w == "":
		return []  # a gift one way, not a trade
	var mine_give := g if from == me_id else w
	var mine_get := w if from == me_id else g
	return ["trade", "You traded with %s: gave %s, got %s." % [_who(names, other), mine_give, mine_get]]


# ---------------------------------------------------------------- the day's chapters

static func chapters(ranked: Array, lo: int, hi: int, pd: int) -> Array:
	## The span's chapters (each clipped to it), day by day in the clock's order, each with its beats: the ranked
	## events in it, the MAX_BEATS best by rank, said in tick order. A night piece only when it has beats.
	var out := []
	for day in range(Almanac.day_index(lo, pd), Almanac.day_index(hi, pd) + 1):
		for c in Almanac.chapters_of_day(day, pd):
			var a := maxi(lo, int(c["from"]))
			var b := mini(hi, int(c["to"]))
			if a > b:
				continue
			var beats := ranked.filter(func(x): return int(x["tick"]) >= a and int(x["tick"]) <= b)
			beats.sort_custom(func(x, y): return _rank_key(x) < _rank_key(y))
			beats = beats.slice(0, MAX_BEATS)
			beats.sort_custom(func(x, y): return [int(x["tick"]), int(x["event"])] < [int(y["tick"]), int(y["event"])])
			if c["key"] == "night" and beats.is_empty():
				continue
			out.append({"day": day, "key": c["key"], "label": c["label"], "n": c["n"], "from": a, "to": b, "beats": beats})
	return out


# ---------------------------------------------------------------- what stands open

static func open_threads(evs: Array, me_id: int, names: Dictionary, hi: int, pd: int, year: Dictionary, ctx: Dictionary, tbl) -> Array:
	## What stands at tick `hi` (01 §7.4, "the reason to return"), each {kind, line, event?}: promises you owe, then
	## those owed you (soonest due first, each citing its contract), then broken words not made good (citing the
	## breach), then sick kin (ctx.sick_kin), then the winter gap: two days or less before winter, the custom's
	## order for the coming harvest day (almanac.coming_order) above the food you hold (ctx.food).
	var book := {}
	var breaches := {}  # "contract:clause" -> the breach's event id
	for e in evs:
		if not e.get("data") is Dictionary:
			continue
		Promises.take(book, e, me_id)
		if str(e.get("kind", "")) == "breach":
			breaches["%d:%d" % [_int(e["data"].get("contract")), _int(e["data"].get("clause"))]] = _int(e.get("id"))
	var me_d: Dictionary = ctx.get("me") if ctx.get("me") is Dictionary else {"id": me_id}
	var owe := []
	var owed := []
	var broken := []
	var ids := book.keys()
	ids.sort()
	for cid in ids:
		for i in book[cid].size():
			var c: Dictionary = book[cid][i]
			var mine := int(c["by"]) == me_id
			var other := int(c["to"]) if mine else int(c["by"])
			var due_key := int(c["due"]) if c.get("due") != null else 1 << 30
			var come := str(c.get("kind", "hand")) == "come"
			var what := Promises.goods(c)
			if c["state"] == "open":
				if mine:
					owe.append([due_key, int(cid), {"kind": "promise", "event": int(cid), "line": "You owe %s %s %s." % [
							_who(names, other), what, Promises.by(c, hi, names, me_d)]}])
				elif int(c["to"]) == me_id:
					owed.append([due_key, int(cid), {"kind": "promise", "event": int(cid), "line": "%s owes you %s %s." % [
							_who(names, other, true), what, Promises.by(c, hi, names, me_d)]}])
			elif c["state"] == "broken":
				var bid := int(breaches.get("%d:%d" % [int(cid), i], int(cid)))
				var line := ""
				if mine:
					line = ("You broke your word to %s: you never came. Go to them and settle to make good." % _who(names, other)) if come \
							else "You broke your word to %s: %s is still owed. Hand it over to make good." % [_who(names, other), what]
				else:
					line = ("%s broke their word to you: they never came." % _who(names, other, true)) if come \
							else "%s broke their word to you: %s is still owed. They may make it good." % [_who(names, other, true), what]
				broken.append([int(c.get("broke", 0)), bid, {"kind": "mend", "event": bid, "line": line}])
	var out := []
	for group in [owe, owed, broken]:
		group.sort_custom(func(a, b): return [a[0], a[1]] < [b[0], b[1]])
		for x in group:
			out.append(x[2])
	var sick = ctx.get("sick_kin")
	if sick is Array:
		var kin := _kin(ctx, me_id)
		for id in sick:
			if kin.has(_int(id)):
				out.append({"kind": "sick", "who": _int(id), "line": "%s is sick." % _who(names, _int(id), true)})
	if ctx.get("family") is Array and typeof(ctx.get("food")) in [TYPE_INT, TYPE_FLOAT]:
		var role := str(me_d.get("role", ctx.get("me_role", "")))
		var co := Almanac.coming_order(me_id, ctx["family"], year, Almanac.day_index(hi, pd), role)
		var food := int(ctx["food"])
		if not co.is_empty() and int(co["to_winter"]) <= 2 and food < int(co["order"]):
			out.append({"kind": "winter", "need": int(co["order"]), "food": food,
					"line": Almanac.custom_line(int(co["order"]), food, int(co["to_winter"])) + "."})
	return out


# ---------------------------------------------------------------- a row a day

static func day_rows(span: Array, me_id: int, names: Dictionary, lo: int, hi: int, pd: int, tasks_done: Dictionary,
		ctx: Dictionary, tbl) -> Array:
	## A row a village day the span touches, each over its own ticks [from, to]: made {food, <good>: n} (your
	## `produce` and `made`), sold {food, <good>: n} (your `sell`, `sell_good`, sales at the goods stall, and food you
	## sold someone in a `wants_to_buy_food` deal or `buy_from` receipt), coin_delta and coin_exact (from ctx.purse; see the head of this file), kept and broken
	## (as session_arc counts them: `kept` or `mended`, and `breach`, by you or to you), tasks_done (titles, from
	## `tasks_done[day]`) and tasks_n, and heard (heard(): what was said of you).
	var purse := {}
	var p = ctx.get("purse")
	if p is Dictionary:
		for k in p:
			if typeof(p[k]) in [TYPE_INT, TYPE_FLOAT]:
				purse[_int(k)] = int(p[k])
	var reads := purse.keys()
	reads.sort()
	var rows := []
	for day in range(Almanac.day_index(lo, pd), Almanac.day_index(hi, pd) + 1):
		var a := maxi(lo, day * pd)
		var b := mini(hi, (day + 1) * pd - 1)
		var row := {"day": day, "from": a, "to": b, "made": {}, "sold": {}, "coin_delta": null, "coin_exact": false,
				"kept": 0, "broken": 0, "tasks_done": [], "tasks_n": 0, "heard": []}
		var evs := span.filter(func(e): return _int(e.get("tick"), -1) >= a and _int(e.get("tick"), -1) <= b)
		for e in evs:
			var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
			var actor := _int(e.get("actor"))
			var kind := str(e.get("kind", ""))
			if actor == me_id:
				match kind:
					"produce":
						_add(row["made"], "food", _int(d.get("food"), 0))
					"made":
						_add_all(row["made"], d.get("goods"))
					"sell":
						_add(row["sold"], "food", _int(d.get("food"), 0))
					"sell_good":
						_add_all(row["sold"], d.get("goods"))
					"receipt":
						if bool(d.get("ok", false)) and str(d.get("action", "")) in STALL_SELLS:
							_add_all(row["sold"], d.get("goods"))
			if kind == "deal" and bool(d.get("ok", false)) and str(d.get("move", "")) == "wants_to_buy_food" and _int(d.get("from")) == me_id:
				_add(row["sold"], "food", _int(d.get("food"), 0))
			elif kind == "receipt" and bool(d.get("ok", false)) and actor != me_id and _int(d.get("to")) == me_id and str(d.get("action", "")) == "buy_from":
				_add(row["sold"], "food", maxi(1, _int(d.get("food"), 1)))
			if kind in ["kept", "mended", "breach"] and actor >= 0 and (actor == me_id or _int(d.get("to")) == me_id):
				row["broken" if kind == "breach" else "kept"] += 1
		var first := -1
		var last := -1
		for t in reads:
			if t >= a and t <= b + 1:
				if first < 0:
					first = t
				last = t
		if first >= 0 and last > first:
			row["coin_delta"] = int(purse[last]) - int(purse[first])
			row["coin_exact"] = first == a and last == b + 1
		var td = tasks_done.get(day, tasks_done.get(str(day)))
		if td is Array:
			row["tasks_done"] = td.map(func(x): return str(x))
			row["tasks_n"] = td.size()
		elif typeof(td) in [TYPE_INT, TYPE_FLOAT]:
			row["tasks_n"] = maxi(0, int(td))
		row["heard"] = heard(evs, me_id, names, a, b)
		rows.append(row)
	return rows


static func day_line(row: Dictionary, tbl = null) -> String:
	## A day row (day_rows) in words, facts only, as the recap and the Journal's day-book say it: "made 3 food · sold 2
	## axes · coin +6 · 1 promise kept · 1 broken · 2 tasks done". A part with nothing in it is left out, and so is the
	## purse when no two readings bracket the day's change (coin_delta null); "" when the row holds none of these.
	var parts := []
	var made := side_words(row.get("made", {}), tbl)
	if made != "":
		parts.append("made " + made)
	var sold := side_words(row.get("sold", {}), tbl)
	if sold != "":
		parts.append("sold " + sold)
	var cd = row.get("coin_delta")
	if typeof(cd) in [TYPE_INT, TYPE_FLOAT] and int(cd) != 0:
		parts.append(("coin +%d" % int(cd)) if int(cd) > 0 else ("coin −%d" % -int(cd)))
	var kept := _int(row.get("kept"), 0)
	if kept > 0:
		parts.append("%d %s kept" % [kept, "promise" if kept == 1 else "promises"])
	var broken := _int(row.get("broken"), 0)
	if broken > 0:
		parts.append("%d broken" % broken)
	var tasks := _int(row.get("tasks_n"), 0)
	if tasks > 0:
		parts.append("%d %s done" % [tasks, "task" if tasks == 1 else "tasks"])
	return " · ".join(parts)


static func _add(bag: Dictionary, k: String, n: int) -> void:
	if n > 0:
		bag[k] = int(bag.get(k, 0)) + n


static func _add_all(bag: Dictionary, goods) -> void:
	if goods is Dictionary:
		for k in goods:
			_add(bag, str(k), _int(goods[k], 0))


# ---------------------------------------------------------------- the village chest's day (Engine 157)

static func chest_day(last) -> Dictionary:
	## A day of the village chest's as the engine summed it (view.chest.last_day, Engine 157 G6: {day, tithed, watch,
	## granary {food, coin}, alms {coin, food}, upkeep, gifts {coin, food}}), each part a whole count of zero or more:
	## {tithed, watch, granary_food, granary_coin, alms_coin, alms_food, upkeep, gift_coin, gift_food}. A part it
	## lacks, or one that isn't a count, is 0; so is every part of no day at all (Engine 156 sends none).
	var d: Dictionary = last if last is Dictionary else {}
	var g: Dictionary = d.get("granary") if d.get("granary") is Dictionary else {}
	var a: Dictionary = d.get("alms") if d.get("alms") is Dictionary else {}
	var f: Dictionary = d.get("gifts") if d.get("gifts") is Dictionary else {}
	return {"tithed": _count0(d.get("tithed")), "watch": _count0(d.get("watch")),
			"granary_food": _count0(g.get("food")), "granary_coin": _count0(g.get("coin")),
			"alms_coin": _count0(a.get("coin")), "alms_food": _count0(a.get("food")), "upkeep": _count0(d.get("upkeep")),
			"gift_coin": _count0(f.get("coin")), "gift_food": _count0(f.get("food"))}


static func civic_recap(last) -> String:
	## A day of the village chest's (chest_day) in one line with no number in it, as the dawn card says what the board
	## posted: "The chest paid the watch and stocked the granary." What it paid out, in the board's order (the watch,
	## the granary, alms, upkeep), then the gifts it took in; the tithes it took in only when it did nothing else, as
	## it takes them every night. "" when no part is above zero, or with no day at all (Engine 156).
	var c := chest_day(last)
	var parts := []
	if c["watch"] > 0:
		parts.append("paid the watch")
	if c["granary_food"] > 0:
		parts.append("stocked the granary")
	elif c["granary_coin"] > 0:
		parts.append("spent on the granary")
	if c["alms_coin"] > 0 or c["alms_food"] > 0:
		parts.append("gave alms")
	if c["upkeep"] > 0:
		parts.append("paid for upkeep")
	var took := []
	if c["tithed"] > 0 and parts.is_empty():
		took.append("tithes")
	if c["gift_coin"] > 0 or c["gift_food"] > 0:
		took.append("gifts")
	if not took.is_empty():
		parts.append("took in " + _and(took))
	return ("The chest %s." % _and(parts)) if not parts.is_empty() else ""


static func _and(parts: Array) -> String:
	## "a", "a and b", "a, b and c".
	if parts.size() <= 1:
		return str(parts[0]) if not parts.is_empty() else ""
	return ", ".join(parts.slice(0, parts.size() - 1)) + " and " + str(parts[-1])


static func _count0(x) -> int:
	## A whole count from JSON (its numbers are floats), else 0: never a string's number, never below zero.
	return maxi(0, int(x)) if typeof(x) in [TYPE_INT, TYPE_FLOAT] else 0


# ---------------------------------------------------------------- what was said of you

static func heard(evs: Array, me_id: int, names: Dictionary, lo: int, hi: int) -> Array:
	## What you heard said of you in ticks [lo, hi], in (tick, id) order, each {event, tick, line}: a line said aloud
	## by someone else (not one said out of your reach, `apart`) that names you, quoted ("Ande said “…”"); and a talk
	## you overheard in which someone took up that you are a thief.
	var out := []
	for e in evs:
		if not e is Dictionary:
			continue
		var tick := _int(e.get("tick"), -1)
		var actor := _int(e.get("actor"))
		if tick < lo or tick > hi or actor < 0 or actor == me_id or _int(e.get("id")) < 0:
			continue
		var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
		var line := ""
		match str(e.get("kind", "")):
			"voiced":
				var says := " ".join(str(d.get("says", "")).split("\n", false)).strip_edges()
				if not d.get("apart", false) and says != "" and names_you(says, me_id, names):
					line = "%s said “%s”" % [_first(names, actor), clip(says, QUOTE_MAX)]
			"talk":
				var gossip = d.get("gossip")
				if gossip is Array:
					for g in gossip:
						if g is Array and g.size() == 2 and str(g[1]) == "thief:%d" % me_id:
							line = "%s was told you are a thief." % _first(names, _int(g[0]))
							break
		if line != "":
			out.append({"event": _int(e["id"]), "tick": tick, "line": line})
	out.sort_custom(func(a, b): return [int(a["tick"]), int(a["event"])] < [int(b["tick"]), int(b["event"])])
	return out


static func names_you(text: String, me_id: int, names: Dictionary) -> bool:
	## Whether a line names you: your full name as words (any case), or your first name alone where nobody else in
	## `names` shares it.
	var full := _full(names, me_id).to_lower()
	if full == "":
		return false
	if _has_words(text.to_lower(), full):
		return true
	var first := full.split(" ")[0]
	for k in names:
		if _int(k) != me_id and str(names[k]).strip_edges().to_lower().split(" ")[0] == first:
			return false
	return first != full and _has_words(text.to_lower(), first)


static func _has_words(low: String, w: String) -> bool:
	var at := low.find(w)
	while at >= 0:
		var before := low[at - 1] if at > 0 else " "
		var after := low[at + w.length()] if at + w.length() < low.length() else " "
		if not _wordy(before) and not _wordy(after):
			return true
		at = low.find(w, at + 1)
	return false


static func _wordy(ch: String) -> bool:
	return ch == "_" or ch.is_valid_int() or ch.to_lower() != ch.to_upper()


# ---------------------------------------------------------------- words

static func side_words(what, tbl = null) -> String:
	## One side of a promise or a deal in words, as the engine words it (offer_box.words, sim.offer_side): "2 food",
	## "5 coin", "2 food and 3 coin", "2 axes" (the goods table's names), "something"; "" for nothing.
	return Offer.words(what, {}, tbl if tbl != null else GoodsTable.current) if what is Dictionary else ""


static func when_words(tick: int, pd: int = DAY) -> String:
	## "Day 3, 14:20": a tick's village day (from 1) and time.
	var p := maxi(1, pd)
	var m := Almanac._fdiv(posmod(tick, p) * 1440, p)
	return "Day %d, %02d:%02d" % [Almanac.day_index(tick, p) + 1, m / 60, m % 60]


static func clip(s: String, n: int) -> String:
	return s if s.length() <= n else s.substr(0, n - 1).strip_edges() + "…"


static func _kin(ctx: Dictionary, me_id: int) -> Dictionary:
	var out := {}
	var fam = ctx.get("family")
	if fam is Array:
		for m in fam:
			var id := _int(m.get("id")) if m is Dictionary else _int(m)
			if id >= 0 and id != me_id:
				out[id] = true
	return out


static func _by_id(d: Dictionary, id: int, default = null):
	return d.get(id, d.get(str(id), default))


static func _full(names: Dictionary, id: int) -> String:
	return str(_by_id(names, id, "")).strip_edges()


static func _first(names: Dictionary, id: int) -> String:
	var full := _full(names, id)
	return full.split(" ")[0] if full != "" else "Someone"


static func _who(names: Dictionary, id: int, opens := false) -> String:
	## Someone by their full name; unknown, "someone" ("Someone" where the name opens the line).
	var full := _full(names, id)
	return full if full != "" else ("Someone" if opens else "someone")


static func _int(x, d := -1) -> int:
	if typeof(x) in [TYPE_INT, TYPE_FLOAT]:
		return int(x)
	if typeof(x) == TYPE_STRING and str(x).is_valid_int():
		return str(x).to_int()
	return d
