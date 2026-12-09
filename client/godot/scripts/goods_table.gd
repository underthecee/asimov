# economy-1 (step 1): the goods a --goods world names in its welcome (welcome.world.goods), as a table every screen
# reads, and the words for the events that move them (made, spent, a supply buy's receipt, "none to sell"). A good
# is a row: a new one needs no code here, only a picture in art.gd's GOODS (else it is drawn as a labelled badge).
# A world without goods has an empty table and none of this shows. Only this body's own stream is read: the welcome,
# its view and its events; nobody else's stock.
extends RefCounted

const TAKEN := ["remedy"]   # goods the body takes rather than uses: "Took 1 remedy."

var rows: Dictionary = {}   # id -> {id, label, plural, price, maker_role}
var order: Array[String] = []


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
	rows[id] = {"id": id, "label": str(r.get("label", "")), "plural": str(r.get("plural", "")),
			"price": int(price) if typeof(price) in [TYPE_INT, TYPE_FLOAT] else 0, "maker_role": str(r.get("maker_role", ""))}
	order.append(id)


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


static func _other(d: Dictionary, names: Dictionary) -> String:
	## The name of whom a receipt was with, if the body knows it. A supply buy's receipt names its seller `to`.
	for k in ["to", "target", "with", "from"]:
		if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and names.has(int(d[k])):
			return str(names[int(d[k])])
	return ""


static func describe_event(ev: Dictionary, me_id: int, names: Dictionary, tbl) -> String:
	## Your goods in words: "Made 1 tools.", "Used 1 wood.", "Took 1 remedy.", "Bought 1 tools from Ari Kaor.",
	## "Ari Kaor had none to sell."; "" for anything else or anyone else's.
	if ev.get("actor") == null or int(ev["actor"]) != me_id:
		return ""
	var d = ev.get("data", {})
	if not d is Dictionary:
		return ""
	var g := goods_of(ev)
	var what := format_goods(g, tbl)
	match str(ev.get("kind", "")):
		"made":
			return "Made %s." % what if what != "" else ""
		"spent":
			if what == "":
				return ""
			return ("Took %s." if g.keys().any(func(k): return str(k) in TAKEN) else "Used %s.") % what
		"receipt":
			var who := _other(d, names)
			if is_none_to_sell(ev):
				return "%s had none to sell." % who if who != "" else "None to sell."
			if bool(d.get("ok", false)) and what != "":
				return "Bought %s from %s." % [what, who] if who != "" else "Bought %s." % what
	return ""
