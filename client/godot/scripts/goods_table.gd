# economy-1 (step 1): the goods a --goods world names in its welcome (welcome.world.goods), as a table every screen
# reads, and the words for the events that move them (made, spent, a supply buy's receipt, "none to sell"). A good
# is a row: a new one needs no code here, only a picture in art.gd's GOODS (else it is drawn as a labelled badge).
# A world without goods has an empty table and none of this shows. Only this body's own stream is read: the welcome,
# its view and its events; nobody else's stock.
# Step 2 and 3 (engine 91-94): what a good is for (`use`: "work" or "sick") and who uses it, the body's note when its
# work goes at half pace, the goods stall's rows (its stock is the view's only at the market), what the stall pays
# (the view's sell_prices, estimated on older frames), and the words, floats and sounds for
# each goods event. A screen that has no table to hand reads `current`, the table ctl_inhabitant.gd last `use`d.
extends RefCounted

const TAKEN := ["remedy"]   # goods the body takes rather than uses: "Took 1 remedy."
const STALL_STEPS := 3      # goods.STALL_STEPS: the most a good's price stands above its posted price
const STALL_ACTS := ["buy_at_stall", "sell_at_stall", "stall_buy"]
const RECEIPT_ACTS := ["buy_good", "take_remedy", "buy_at_stall", "sell_at_stall", "stall_buy"]
const FAILED := {"none to sell": "None to sell", "no coin": "No coin", "stall full": "Stall full",
		"nothing to sell": "None to sell", "not at market": "Not at market"}  # a failed goods receipt's float

static var current: RefCounted = null  # the table in play, for callers that pass none

var rows: Dictionary = {}   # id -> {id, label, plural, price, maker_role, use, user_roles}
var order: Array[String] = []


static func use(tbl) -> void:
	## Make `tbl` the table in play (none: a world without goods).
	current = tbl if tbl != null and not tbl.is_empty() else null


static func _t(tbl) -> RefCounted:
	## The table to read: the one passed, else the one in play, else null.
	return tbl if tbl != null else current


static func from_welcome(welcome: Dictionary) -> RefCounted:
	## The welcome's goods, as a list of rows [{id (or name), label?, plural?, price?, maker_role?}] or as
	## {id: row}; an empty table when the world has none.
	var t := new()
	var world = welcome.get("world", {})
	var goods = world.get("goods", null) if world is Dictionary else null
	if goods is Array:
		for r in goods:
			if r is Dictionary:
				t._add(str(r.get("id", r.get("name", ""))), r)
	elif goods is Dictionary:
		for id in goods:
			t._add(str(id), goods[id] if goods[id] is Dictionary else {})
	return t


func _add(id: String, r: Dictionary) -> void:
	if id == "" or rows.has(id):
		return
	var price = r.get("price", 0)
	var users := []
	if r.get("user_roles") is Array:
		for u in r["user_roles"]:
			users.append(str(u))
	rows[id] = {"id": id, "label": str(r.get("label", "")), "plural": str(r.get("plural", "")),
			"price": int(price) if typeof(price) in [TYPE_INT, TYPE_FLOAT] else 0, "maker_role": str(r.get("maker_role", "")),
			"use": str(r.get("use", "")), "user_roles": users}
	order.append(id)


func posted(id: String) -> int:
	## A good's posted price: what it costs with the stall holding a day's use or more.
	return int(rows.get(id, {}).get("price", 0))


func use_of(id: String) -> String:
	## What uses a unit up: "work", "sick", or "" for a good the table doesn't say.
	return str(rows.get(id, {}).get("use", ""))


func maker_good(role: String) -> String:
	## The good a trade makes, or "" for a trade that makes none.
	for id in order:
		if role != "" and str(rows[id]["maker_role"]) == role:
			return id
	return ""


func users(id: String) -> Array:
	## The trades that use a good.
	return rows.get(id, {}).get("user_roles", []).duplicate()


func is_empty() -> bool:
	return rows.is_empty()


func label(id: String, qty := 1) -> String:
	## A good's name for `qty` of it: its plural, its label, or its id in words.
	var r: Dictionary = rows.get(id, {})
	if qty != 1 and str(r.get("plural", "")) != "":
		return str(r["plural"])
	if str(r.get("label", "")) != "":
		return str(r["label"])
	return id.replace("_", " ")


func sorted_ids(counts: Dictionary) -> Array[String]:
	## The goods in `counts` with more than none: the table's order first, then any it doesn't name, a to z.
	var out: Array[String] = []
	for id in order:
		if _n(counts.get(id, 0)) > 0:
			out.append(id)
	var extra: Array[String] = []
	for k in counts:
		if not rows.has(str(k)) and _n(counts[k]) > 0:
			extra.append(str(k))
	extra.sort()
	out.append_array(extra)
	return out


static func _n(x) -> int:
	return int(x) if typeof(x) in [TYPE_INT, TYPE_FLOAT] else 0


static func goods_of(ev: Dictionary) -> Dictionary:
	## An event's goods ({good: n}), or {}.
	var d = ev.get("data", {})
	var g = d.get("goods", {}) if d is Dictionary else {}
	return g if g is Dictionary else {}


static func format_goods(goods: Dictionary, tbl, prefix := "") -> String:
	## "+1 wood, +2 tools": each good with its count, in the table's order (`tbl` may be null).
	var t = tbl if tbl != null else new()
	var parts := []
	for id in t.sorted_ids(goods):
		var n := _n(goods[id])
		parts.append("%s%d %s" % [prefix, n, t.label(id, n)])
	return ", ".join(parts)


static func is_none_to_sell(ev: Dictionary) -> bool:
	## A buy that found the seller with none: a failed receipt, why "none to sell" (there is no event of its own).
	var d = ev.get("data", {})
	return str(ev.get("kind", "")) == "receipt" and d is Dictionary and not bool(d.get("ok", true)) \
			and str(d.get("why", "")).to_lower() == "none to sell"


static func has_stall(welcome: Dictionary) -> bool:
	## Whether the world's goods have a stall: its acts name a good.
	var verbs = welcome.get("verbs", {})
	var act = verbs.get("act", {}) if verbs is Dictionary else {}
	return act is Dictionary and act.has("good")


static func price(v: Dictionary, id: String, tbl = null) -> int:
	## What a unit of `id` costs today: the view's price, or its posted one in a world without a stall.
	var p = v.get("prices", {})
	if p is Dictionary and p.has(id):
		return _n(p[id])
	var t = _t(tbl)
	return t.posted(id) if t != null else 0


static func _ladder(p0: int, stock: int, day: int) -> int:
	## goods.stall_price: posted with a day's use or more, one coin more at each halving, STALL_STEPS at most.
	if stock >= day:
		return p0
	if 2 * stock >= day:
		return p0 + 1
	if 4 * stock >= day:
		return p0 + 2
	return p0 + STALL_STEPS


static func stall_pays(v: Dictionary, id: String, people: Array, tbl = null) -> Dictionary:
	## What the stall pays for one unit: {coin, exact}. Older frames omit the quote, so reconstruct the price
	## ladder from the good's users. For remedies the view lacks sick_per, leaving only an upper bound.
	var quotes = v.get("sell_prices")
	if quotes is Dictionary and typeof(quotes.get(id)) in [TYPE_INT, TYPE_FLOAT]:
		return {"coin": int(quotes[id]), "exact": true}
	var t = _t(tbl)
	var p := price(v, id, t)
	var p0: int = t.posted(id) if t != null else p
	if p <= p0 or p <= 2:
		return {"coin": maxi(1, p - 1), "exact": true}
	if t == null or t.use_of(id) != "work":
		return {"coin": maxi(1, p - 1), "exact": false}
	var users: Array = t.users(id)
	var n := 0
	for o in people:
		if o is Dictionary and str(o.get("role", "")) in users:
			n += 1
	var stall = v.get("stall", {})
	var s := _n(stall.get(id, 0)) if stall is Dictionary else 0
	return {"coin": maxi(1, mini(p, _ladder(p0, s + 1, maxi(1, n))) - 1), "exact": true}


static func stall_rows(v: Dictionary, people: Array, tbl = null) -> Array:
	## The goods stall as the body sees it at the market, a row a good in the table's order: {id, label, plural,
	## stock, price, pays, pays_exact, held, can_buy, can_sell}. [] away from the market or without goods.
	var t = _t(tbl)
	if t == null or t.is_empty() or not v.get("stall") is Dictionary:
		return []
	var stall: Dictionary = v["stall"]
	var goods = v.get("goods", {})
	if not goods is Dictionary:
		goods = {}
	var offer = v.get("offer", {})
	var buy_list = offer.get("buy_at_stall", []) if offer is Dictionary else []
	var sell_list = offer.get("sell_at_stall", []) if offer is Dictionary else []
	var out := []
	for id in t.order:
		var sp := stall_pays(v, id, people, t)
		out.append({"id": id, "label": t.label(id, 1), "plural": t.label(id, 2), "stock": _n(stall.get(id, 0)),
				"price": price(v, id, t), "pays": int(sp["coin"]), "pays_exact": bool(sp["exact"]),
				"held": _n(goods.get(id, 0)), "can_buy": buy_list.has(id), "can_sell": sell_list.has(id)})
	return out


static func price_shifts(was: Dictionary, now: Dictionary, tbl = null) -> Array:
	## The goods whose price moved between two views' `prices`: [{id, was, now}], the table's order then a to z.
	## [] the first time (nothing to compare).
	var out := []
	if was.is_empty():
		return out
	var t = _t(tbl)
	var ids: Array = []
	if t != null:
		for id in t.order:
			if now.has(id):
				ids.append(id)
	var extra := []
	for k in now:
		if not ids.has(str(k)):
			extra.append(str(k))
	extra.sort()
	ids.append_array(extra)
	for id in ids:
		if was.has(id) and _n(was[id]) != _n(now[id]):
			out.append({"id": id, "was": _n(was[id]), "now": _n(now[id])})
	return out


static func body_note(v: Dictionary, tbl = null, pockets := true) -> String:
	## Why the body's work goes at half pace, from its own view: sick (and whether a remedy is to hand), or short
	## of a good its trade uses (and who makes it). "" when neither, or without goods. `pockets`: whether the pockets
	## strip is on the screen, where a remedy offered is clicked; while the talk has put it away (PR #317 note 3) the
	## note says to close the talk first, never to click a strip that isn't there.
	var t = _t(tbl)
	if t == null or t.is_empty() or not v.has("goods"):
		return ""
	var sick := _n(v.get("sick", 0))
	if sick > 0:
		var days := "1 day left" if sick == 1 else "%d days left" % sick
		var offer = v.get("offer", {})
		if offer is Dictionary and offer.has("take_remedy"):  # P1-1: the clean view has no E: the remedy in your pockets is the click
			return ("Sick: %s. Click your remedy to take it." if pockets else "Sick: %s. Close the talk to take your remedy.") % days
		return "Sick: %s; your work goes at half pace." % days
	var need = v.get("need", [])
	if need is Array and not need.is_empty():
		var gid := str(need[0])
		var mr := str(t.rows.get(gid, {}).get("maker_role", ""))
		return "No %s today: your work goes at half pace.%s" % [t.label(gid, 2), (" A %s sells them." % mr) if mr != "" else ""]
	return ""


static func _other(d: Dictionary, names: Dictionary) -> String:
	## The name of whom a receipt was with, if the body knows it. A supply buy's receipt names its seller `to`.
	for k in ["to", "target", "with", "from"]:
		if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and names.has(int(d[k])):
			return str(names[int(d[k])])
	return ""


static func _taken(g: Dictionary) -> bool:
	return g.keys().any(func(k): return str(k) in TAKEN)


static func _mine(ev: Dictionary, me_id: int) -> bool:
	return ev.get("actor") != null and typeof(ev["actor"]) in [TYPE_INT, TYPE_FLOAT] and int(ev["actor"]) == me_id


static func receipt_line(e: Dictionary, me_id: int, names: Dictionary, tbl = null) -> String:
	## Your own goods act's receipt in words: a buy from a maker or at the goods stall, a sale to it, a remedy taken,
	## or why it didn't happen. "" for anyone else's, any other act, or a reason with no words here (the caller's
	## own then say it).
	if not _mine(e, me_id) or str(e.get("kind", "")) != "receipt":
		return ""
	var d = e.get("data", {})
	if not d is Dictionary:
		return ""
	var action := str(d.get("action", ""))
	if not action in RECEIPT_ACTS:
		return ""
	var t = _t(tbl)
	var what := format_goods(goods_of(e), t)
	var coin := _n(d.get("coin", 0))
	var why := str(d.get("why", "")).to_lower()
	var who := _other(d, names)
	if bool(d.get("ok", false)):
		match action:
			"buy_good":
				if what == "":
					return ""
				if who == "":
					return "Bought %s." % what
				return "Bought %s from %s for %d coin." % [what, who, coin] if coin > 0 else "Bought %s from %s." % [what, who]
			"buy_at_stall", "stall_buy":
				if what == "":
					return ""
				return "Bought %s at the goods stall for %d coin." % [what, coin] if coin > 0 else "Bought %s at the goods stall." % what
			"sell_at_stall":
				if what == "":
					return ""
				return "Sold %s to the goods stall for %d coin." % [what, coin] if coin > 0 else "Sold %s to the goods stall." % what
			"take_remedy":
				return "You take a remedy."
		return ""
	match why:
		"none to sell":
			if action == "buy_good":
				return "%s had none to sell." % who if who != "" else "None to sell."
			return "The goods stall has none left."
		"no coin":
			return "You don't have the coin for that."
		"nothing to sell":
			return "You have none to sell."
		"stall full":
			return "The goods stall has all it can hold."
		"not at market":
			return "The goods stall is at the market."
		"makes nothing":
			return "%s makes nothing to sell." % who if who != "" else "They make nothing to sell."
		"not sick":
			return "You aren't sick, so you keep your remedy."
		"no remedy":
			return "You have no remedy to take."
		"already taken":
			return "You already took a remedy for this sickness."
		"not offered":
			return "That isn't on offer here."
	return ""


static func describe_event(ev: Dictionary, me_id: int, names: Dictionary, tbl = null) -> String:
	## Your goods in words: "Made 1 tools.", "Used 1 wood.", "Took 1 remedy.", "Bought 1 tools from Ari Kaor.",
	## "Ari Kaor had none to sell.", a sale to the goods stall, a buy there, and coin your household put toward a
	## good; "" for anything else or anyone else's.
	if not _mine(ev, me_id):
		return ""
	var d = ev.get("data", {})
	if not d is Dictionary:
		return ""
	var t = _t(tbl)
	var g := goods_of(ev)
	var what := format_goods(g, t)
	match str(ev.get("kind", "")):
		"made":
			return "Made %s." % what if what != "" else ""
		"spent":
			if what == "":
				return ""
			if str(d.get("on", "")) == "worn":
				return "Wore out %s." % what
			if typeof(d.get("from")) in [TYPE_INT, TYPE_FLOAT] and int(d["from"]) != me_id:  # a housemate's remedy
				var giver := str(names.get(int(d["from"]), ""))
				return "%s gave you %s." % [giver, what] if giver != "" else "Took %s from your household." % what
			return ("Took %s." if _taken(g) else "Used %s.") % what
		"sell_good":
			if what == "":
				return ""
			var coin := _n(d.get("coin", 0))
			return "Sold %s to the goods stall for %d coin." % [what, coin] if coin > 0 else "Sold %s to the goods stall." % what
		"purse":
			var giver := str(names.get(_n(d.get("from", -1)), ""))
			var good := str(d.get("good", ""))
			if giver == "" or good == "":
				return ""
			return "%s paid %d coin toward your %s." % [giver, _n(d.get("coin", 0)), t.label(good, 2) if t != null else good.replace("_", " ")]
		"receipt":
			var action := str(d.get("action", ""))
			if action == "take_remedy":
				return ""  # the `spent` it cites says it: "Took 1 remedy."
			if action in STALL_ACTS:
				return receipt_line(ev, me_id, names, t)
			var who := _other(d, names)
			if is_none_to_sell(ev):
				return "%s had none to sell." % who if who != "" else "None to sell."
			if bool(d.get("ok", false)) and what != "":
				return "Bought %s from %s." % [what, who] if who != "" else "Bought %s." % what
	return ""


static func floater(e: Dictionary, me_id: int, tbl = null) -> Dictionary:
	## What rises off your body for a goods event of yours: {text, kind} (kind: goods, coin, stall, remedy, bad),
	## or {} for none. Coin a housemate put toward a good is the journal's alone.
	if not _mine(e, me_id):
		return {}
	var d = e.get("data", {})
	if not d is Dictionary:
		return {}
	var t = _t(tbl)
	var g := goods_of(e)
	match str(e.get("kind", "")):
		"made":
			return {"text": format_goods(g, t, "+"), "kind": "goods"} if not g.is_empty() else {}
		"spent":
			if g.is_empty():
				return {}
			if str(d.get("on", "")) == "worn":
				var first_id := str(g.keys()[0])
				var lb: String = t.label(first_id, 1) if t != null else first_id.replace("_", " ")
				return {"text": "%s worn out" % (lb.left(1).to_upper() + lb.substr(1)), "kind": "bad"}
			if _taken(g):
				return {"text": "Took %s" % format_goods(g, t), "kind": "remedy"}
			return {"text": format_goods(g, t, "-"), "kind": "goods"}
		"sell_good":
			return {"text": "+%d coin" % _n(d.get("coin", 0)), "kind": "stall"} if _n(d.get("coin", 0)) > 0 else {}
		"receipt":
			var action := str(d.get("action", ""))
			if not bool(d.get("ok", false)):
				var why := str(d.get("why", "")).to_lower()
				if (action in RECEIPT_ACTS or is_none_to_sell(e)) and FAILED.has(why):
					return {"text": FAILED[why], "kind": "bad"}
				return {}
			match action:
				"sell_at_stall":
					return {"text": "+%d coin" % _n(d.get("coin", 0)), "kind": "stall"}
				"buy_at_stall", "stall_buy":
					return {"text": format_goods(g, t, "+"), "kind": "stall"} if not g.is_empty() else {}
				"take_remedy":
					return {}
			return {"text": format_goods(g, t, "+"), "kind": "goods"} if not g.is_empty() else {}
	return {}


static func sound_for(e: Dictionary, me_id: int) -> String:
	## The sound for a goods event of yours: "coin", "stall_bell", "remedy", "food", or "" for none.
	if not _mine(e, me_id):
		return ""
	var d = e.get("data", {})
	if not d is Dictionary:
		return ""
	var g := goods_of(e)
	match str(e.get("kind", "")):
		"made":
			return "food" if not g.is_empty() else ""
		"spent":
			if str(d.get("on", "")) == "worn":
				return "broken"
			return "remedy" if _taken(g) else ""
		"sell_good":
			return "stall_bell"
		"receipt":
			if not bool(d.get("ok", false)):
				return ""
			var action := str(d.get("action", ""))
			if action in STALL_ACTS:
				return "stall_bell"
			if action == "take_remedy":
				return ""
			return "coin" if not g.is_empty() else ""
	return ""
