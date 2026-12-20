# Make-work-real client UI (Engines 96, 98, 104): table-driven work sources on the map, timed work progress
# bar (`view.work`), `offer.work_at` E-menu items, and tool durability (`view.wear`, 0..100%). Reads only
# `welcome.world.sources` / `wear` and per-tick `view.sources` / `work` / `wear` / `offer.work_at` — zero
# hardcoded source kinds or tool names. Pure functions so tests/test_work_ui.gd runs headless.
# Client Track 1: each source is drawn as its sources.png picture (Art.draw_source_sprite, picked by the words in
# its kind, name or place), its stock as pixel pips at its foot.
# Engine 157 (P1-1, work_at `for`): where the view offers whom a field's work may be for (`offer.work_for`), the E list
# gets "Work the field for NAME" items after its own (work_for_items); the feed's words for that work's `produce` and
# for its receipt are produce_for_feed_line and work_for_start_line. The food stays in your pack: nothing says "gave".
extends RefCounted

const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Art := preload("res://scripts/art.gd")

const LOW_WEAR := 25       # durability % at or below which a tool warns red
const MID_WEAR := 50       # durability % at or below which a tool turns amber
const WORK_FOR_MAX := 3    # Engine 157 (P1-1): the most "Work the field for NAME" items the E list gets

static var current: Dictionary = {}  # the welcome's source table in play, for words that have none passed (a receipt)


static func from_welcome(m: Dictionary) -> Dictionary:
	## Table of source kinds from `welcome.world.sources`: kind -> row dict ({kind, name, label, doing, room, ...}).
	var out := {}
	var w = m.get("world", {})
	if not (w is Dictionary):
		return out
	var rows = w.get("sources", [])
	if rows is Array:
		for r in rows:
			if r is Dictionary and str(r.get("kind", "")) != "":
				out[str(r["kind"])] = r.duplicate(true)
	return out


static func source_name(s: Dictionary, table: Dictionary) -> String:
	## Plain noun for a source: "Timber tree", "Field plot", else its kind capitalised.
	var kind := str(s.get("kind", ""))
	var row = table.get(kind, {})
	var nm := str(row.get("name", "")) if row is Dictionary else ""
	if nm == "":
		nm = kind.replace("_", " ")
	return nm.left(1).to_upper() + nm.substr(1) if nm != "" else "Source"


static func source_verb(s: Dictionary, table: Dictionary) -> String:
	## Action label for working a source: "Cut wood", "Work the plot", else "Work here".
	var kind := str(s.get("kind", ""))
	var row = table.get(kind, {})
	var lb := str(row.get("label", "")) if row is Dictionary else ""
	if lb != "":
		return lb.left(1).to_upper() + lb.substr(1)
	return "Work %s" % source_name(s, table).to_lower()


static func source_doing(kind: String, table: Dictionary) -> String:
	## Gerund while working a source: "Cutting wood", "Working the plot", else "Working".
	var row = table.get(kind, {})
	var d := str(row.get("doing", "")) if row is Dictionary else ""
	if d != "":
		return d.left(1).to_upper() + d.substr(1)
	return "Working"


static func has_id(ids, sid: int) -> bool:
	## Type-safe membership check for integer IDs inside JSON-parsed arrays (JSON.parse_string yields floats).
	if not (ids is Array):
		return false
	for x in ids:
		if typeof(x) in [TYPE_INT, TYPE_FLOAT] and int(x) == sid:
			return true
	return false


static func work_at_ids(v: Dictionary) -> Array:
	## Normalized integer source IDs from `view.offer.work_at` (safe against JSON-parsed floats).
	var offer = v.get("offer", {})
	if not (offer is Dictionary):
		return []
	var raw = offer.get("work_at", [])
	if not (raw is Array):
		return []
	var out := []
	for x in raw:
		if typeof(x) in [TYPE_INT, TYPE_FLOAT]:
			out.append(int(x))
	return out


static func hover_label(s: Dictionary, table: Dictionary, can_work: bool, role := "", mine := false) -> String:
	## Hover pill for a map source: the act a click does, "Click to cut wood · 3 left", from beside it (`can_work`: the
	## view offers it) or from afar alike, since the click walks up and starts (2026-12-20); else why a click is refused
	## (ctl_inhabitant._click, full_reason): "Timber tree · empty", or "Field plot · full" unless it is your own trade's
	## (`role`: you may displace a side worker, so the click walks and the engine decides) or the one your own work
	## holds (`mine`: its count holds you).
	var nm := source_name(s, table)
	var has_stock := s.has("stock")
	var stock := int(s.get("stock", 1))
	if has_stock and stock <= 0:
		return "%s · empty" % nm
	if not can_work and not mine and full_reason(s, table, role) == "no room":
		return "%s · full" % nm
	var verb := source_verb(s, table)
	var lead := "Click to %s" % (verb.left(1).to_lower() + verb.substr(1))
	if has_stock:
		return "%s · %d left" % [lead, stock]
	return lead


static func full_reason(s: Dictionary, table: Dictionary = {}, role: String = "") -> String:
	## Playtest §3.6: why a source in sight can't be worked from any tile you walk to, by what the view shows now:
	## "nothing left" (its stock is 0) or "no room" (all its room is worked), in cant_reason's words and order. When
	## `table` or `role` is passed, a full source returns "" for its own trade (where sim_work._source_available may let
	## you displace an unheld rule-based side worker) or when the role or job is unknown. "" otherwise, where a walk up
	## to it may still let you work it. The click refuses on it at once (ctl_inhabitant._click), the hover says it.
	if s.is_empty():
		return ""
	if s.has("stock") and typeof(s.get("stock")) in [TYPE_INT, TYPE_FLOAT] and int(s["stock"]) <= 0:
		return "nothing left"
	if int(s.get("working", 0)) >= maxi(1, int(s.get("room", 1))):
		if not table.is_empty() or role != "":
			var row = table.get(str(s.get("kind", "")), {})
			var job := str(row.get("job", "")) if row is Dictionary else ""
			if role == "" or job == "" or job == role:
				return ""
		return "no room"
	return ""


static func held_source(v: Dictionary) -> int:
	## The source your body's work holds now (view.work's `source`, while its work_at holds the body), else -1. You are
	## one of those that source's `working` counts, so it is never full to you.
	var w = v.get("work")
	return int(w["source"]) if w is Dictionary and typeof((w as Dictionary).get("source")) in [TYPE_INT, TYPE_FLOAT] else -1


static func cant_reason(s: Dictionary, v: Dictionary) -> String:
	## §1.5 #2: why `offer.work_at` leaves source `s` out, by what the view shows, in the engine's own reasons
	## and order (sim_work._do_work_at): gone, asleep, out of reach (worldmap.REACH: a tile, diagonals too),
	## empty, full (hover_label's two), else all you can carry of what it gives.
	if s.is_empty():
		return "nothing there"
	if v.get("asleep", false):
		return "asleep"
	var at = v.get("pos")
	var sp = s.get("pos")
	if at is Array and sp is Array and at.size() >= 2 and sp.size() >= 2 \
			and maxi(absi(int(sp[0]) - int(at[0])), absi(int(sp[1]) - int(at[1]))) > 1:
		return "not in reach"
	if s.has("stock") and int(s["stock"]) <= 0:
		return "nothing left"
	if int(s.get("working", 0)) >= maxi(1, int(s.get("room", 1))):
		return "no room"
	return "all you can carry"


static func refusal_line(s: Dictionary, table: Dictionary, why: String) -> String:
	## §1.5 #2: a work_at that can't go, in plain words: what you tried, then why (a work_at receipt's reason, or
	## cant_reason's), e.g. "Can't cut wood: it's full, with no room for another worker."
	var what := "work there"
	if not s.is_empty() and str(s.get("kind", "")) != "":
		var verb := source_verb(s, table)
		what = verb.left(1).to_lower() + verb.substr(1)
	var reason := "it can't be worked right now"
	match why:
		"nothing there":
			reason = "it isn't there any more"
		"asleep":
			reason = "you're asleep"
		"not in reach":
			reason = "it's too far, so walk up beside it first"
		"nothing left":
			reason = "it's empty, with nothing left to work"
		"no room":
			reason = "it's full, with no room for another worker"
		"all you can carry":
			reason = "you already carry all you can of what it gives"
	return "Can't %s: %s." % [what, reason]


static func task_source(v: Dictionary, table: Dictionary, role: String, place: String, me: Vector2) -> Dictionary:
	## §1.5 #3: the source in sight (`v.sources`) that a work task at `place` means: of the kind your trade works
	## there (the table's row whose job is `role` and whose place is `place`; none for the market's trade task).
	## One you can start on now first, then one with stock and room, then the nearest to `me` (then the lower id).
	var offered := work_at_ids(v)
	var best := {}
	var best_key := []
	for s in v.get("sources", []):
		if not (s is Dictionary) or not s.has("id") or not (s.get("pos") is Array) or (s["pos"] as Array).size() < 2:
			continue
		var row = table.get(str(s.get("kind", "")), {})
		if not (row is Dictionary) or str(row.get("job", "")) != role or str(row.get("place", "")) != place:
			continue
		var open: bool = (not s.has("stock") or int(s["stock"]) > 0) and int(s.get("working", 0)) < maxi(1, int(s.get("room", 1)))
		var key := [0 if has_id(offered, int(s["id"])) else 1, 0 if open else 1,
				me.distance_squared_to(Vector2(float(s["pos"][0]), float(s["pos"][1]))), int(s["id"])]
		if best.is_empty() or key < best_key:
			best = s
			best_key = key
	return best


static func offer_items(v: Dictionary, table: Dictionary, include_for: bool = false) -> Array:
	## Items for `view.offer.work_at`: [{label, action: "work_at", target: -1, source: sid}], in offer order (the E
	## list's, before the clean view stopped listing, 2026-12-19: a click on a source works it). `include_for` defaults
	## to false so work-for items stay off until `for` is routed through `act_args("work_at", ...)`.
	var offer = v.get("offer", {})
	if not (offer is Dictionary):
		return []
	var can = offer.get("work_at", [])
	if not (can is Array) or can.is_empty():
		return []
	var by_id := {}
	for s in v.get("sources", []):
		if s is Dictionary and s.has("id"):
			by_id[int(s["id"])] = s
	var out := []
	for sid_raw in can:
		var sid := int(sid_raw)
		var s: Dictionary = by_id.get(sid, {})
		var label := source_verb(s, table) if not s.is_empty() else "Work here"
		if s.has("stock"):
			label += " (%d left)" % int(s["stock"])
		out.append({"label": label, "action": "work_at", "target": -1, "source": sid})
	if include_for:
		out.append_array(work_for_items(v, table))  # Engine 157 (P1-1): after these, so none of them moves; [] on E156
	return out


# ---------------------------------------------------------------- Engine 157 (P1-1): work the field for someone

static func _id_of(x) -> int:
	## An id as the view gives it (an int, or a float after JSON.parse_string), else -1.
	return int(x) if typeof(x) in [TYPE_INT, TYPE_FLOAT] and int(x) >= 0 else -1


static func _name_in(d: Dictionary) -> String:
	## The name a view's `kin` or `present` entry carries, else "".
	var n = d.get("name")
	return str(n) if (n is String or n is StringName) else ""


static func _named(id: int, names: Dictionary) -> String:
	## A villager's name from `names` (id -> name, as the controller keeps them; string ids too), else "someone",
	## inhabit_ui._who's word for one it can't name.
	if names.has(id):
		return str(names[id])
	if names.has(str(id)):
		return str(names[str(id)])
	return "someone"


static func _tiles_sq(at, pos) -> float:
	## The squared distance between two tiles as the view gives them ([x, y]); INF when either isn't one.
	if not (at is Array and pos is Array) or (at as Array).size() < 2 or (pos as Array).size() < 2:
		return INF
	for x in [at[0], at[1], pos[0], pos[1]]:
		if not (typeof(x) in [TYPE_INT, TYPE_FLOAT]):
			return INF
	return Vector2(float(pos[0]) - float(at[0]), float(pos[1]) - float(at[1])).length_squared()


static func gives_food(s: Dictionary, table: Dictionary) -> bool:
	## Whether working source `s` yields food (a field plot) and not a good (a tree's wood): its kind's row in the
	## welcome's table names no `good`, the engine's own test for offering `offer.work_for` (inhabitant.view). False for
	## a kind the table doesn't know.
	var row = table.get(str(s.get("kind", "")), null)
	return row is Dictionary and not (row as Dictionary).is_empty() and not (row as Dictionary).has("good")


static func work_for_ids(v: Dictionary) -> Array:
	## Whom the view says a field's work may be for (`view.offer.work_for`: your family and those you have met face to
	## face), as integer ids in the offer's order, each once. [] without it (E156), or with anything but a list.
	var offer = v.get("offer", {})
	if not (offer is Dictionary) or not (offer as Dictionary).has("work_for"):
		return []
	var raw = offer["work_for"]
	if not (raw is Array):
		return []
	var out := []
	for x in raw:
		var id := _id_of(x)
		if id >= 0 and not out.has(id):
			out.append(id)
	return out


static func work_for_people(v: Dictionary) -> Array:
	## Whom the E list offers to work the field for: [{id, name}], of `offer.work_for` only those the view names (in
	## `kin` or `present`; an id it gives no name for is left out), your kin first in `view.kin`'s order, then those
	## here nearest you first (then the lower id), each once, at most WORK_FOR_MAX.
	var want := work_for_ids(v)
	if want.is_empty():
		return []
	var out := []
	var taken := {}
	var kin = v.get("kin", [])
	for m in (kin if kin is Array else []):
		var id := _id_of(m.get("id")) if m is Dictionary else -1
		var nm := _name_in(m) if m is Dictionary else ""
		if id < 0 or nm == "" or taken.has(id) or not want.has(id):
			continue
		taken[id] = true
		out.append({"id": id, "name": nm})
	var here := []
	var present = v.get("present", [])
	for p in (present if present is Array else []):
		var id := _id_of(p.get("id")) if p is Dictionary else -1
		var nm := _name_in(p) if p is Dictionary else ""
		if id < 0 or nm == "" or taken.has(id) or not want.has(id):
			continue
		taken[id] = true
		here.append({"id": id, "name": nm, "d": _tiles_sq(v.get("pos"), p.get("pos"))})
	here.sort_custom(func(a, b): return a["d"] < b["d"] or (a["d"] == b["d"] and a["id"] < b["id"]))
	for h in here:
		out.append({"id": h["id"], "name": h["name"]})
	return out.slice(0, WORK_FOR_MAX)


static func work_for_items(v: Dictionary, table: Dictionary) -> Array:
	## The E list's "Work the field for NAME" items, which offer_items puts after its own: [{label, action: "work_at",
	## target: -1, source: sid, for: id}], one for each of work_for_people, on the first source in `offer.work_at`
	## whose work yields food (gives_food). [] without `offer.work_for` (E156) or without such a source.
	var people := work_for_people(v)
	if people.is_empty():
		return []
	var by_id := {}
	var srcs = v.get("sources", [])
	for s in (srcs if srcs is Array else []):
		if s is Dictionary and _id_of(s.get("id")) >= 0:
			by_id[_id_of(s["id"])] = s
	for sid in work_at_ids(v):
		if gives_food(by_id.get(sid, {}), table):
			return people.map(func(p): return {"label": "Work the field for %s" % p["name"], "action": "work_at",
					"target": -1, "source": sid, "for": p["id"]})
	return []


static func produce_for_feed_line(ev: Dictionary, names: Dictionary) -> String:
	## A `produce` that names whom the field was worked for ({food, source, for}), in the feed's words: "Worked the
	## field for Rodelu: 3 food", or "Worked the field for Rodelu" with no food. The food lands in your own pack (the
	## engine hands nothing on), so the line never says you gave it. "" for any other event, or one without `for`.
	## The caller passes your own: the one it was for keeps a note of its own.
	if str(ev.get("kind", "")) != "produce":
		return ""
	var d = ev.get("data", {})
	if not (d is Dictionary):
		return ""
	var fr := _id_of(d.get("for"))
	if fr < 0:
		return ""
	var food := int(d["food"]) if typeof(d.get("food")) in [TYPE_INT, TYPE_FLOAT] else 0
	var who := _named(fr, names)
	return ("Worked the field for %s: %d food" % [who, food]) if food > 0 else ("Worked the field for %s" % who)


static func work_for_start_line(receipt: Dictionary, names: Dictionary) -> String:
	## A work_at receipt that went through and names whom the work is for ("started", with `for`), in the feed's words:
	## "Started on the field for Rodelu." "" for a refusal, another act's receipt, or one without `for`.
	if str(receipt.get("kind", "")) != "receipt":
		return ""
	var d = receipt.get("data", {})
	if not (d is Dictionary) or str(d.get("action", "")) != "work_at" or not bool(d.get("ok", false)):
		return ""
	var fr := _id_of(d.get("for"))
	return ("Started on the field for %s." % _named(fr, names)) if fr >= 0 else ""


static func _at_work(v: Dictionary) -> bool:
	## A walk can leave progress on the old source. A manual step changes activity without setting a route.
	return not v.get("asleep", false) and v.get("route") == null and v.get("activity", "work") == "work"


static func waiting_note(v: Dictionary) -> String:
	if not _at_work(v):
		return ""
	match v.get("work_waiting"):
		"busy":
			return "Work paused · all sources occupied"
		"empty":
			return "Work paused · sources depleted"
		"full":
			return "Work paused · carry limit reached"
	return ""


static func work_progress(v: Dictionary, table: Dictionary) -> Dictionary:
	## Active timed work only. Waiting has a status note instead of a bar or source highlight.
	var w = v.get("work")
	if not _at_work(v) or v.has("work_waiting") or not w is Dictionary or not w.has_all(["source", "progress", "of"]):
		return {}
	var of := maxi(1, int(w["of"]))
	var prog := clampi(int(w["progress"]), 0, of)
	var kind := str(w.get("kind", ""))
	return {
		"source": int(w["source"]),
		"kind": kind,
		"progress": prog,
		"of": of,
		"ratio": clampf(float(prog) / float(of), 0.0, 1.0),
		"label": source_doing(kind, table),
	}


static func wear_items(v: Dictionary, tbl) -> Array:
	## Tool durability entries from `view.wear` ({good: 0..100}): [{id, pct, low, label, tip}], in table order.
	var wear = v.get("wear")
	if not (wear is Dictionary) or wear.is_empty():
		return []
	var t = tbl if tbl != null else GoodsTable.new()
	var ids: Array = t.sorted_ids(wear) if not t.is_empty() else wear.keys()
	if t.is_empty():
		ids.sort()
	var out := []
	for id in ids:
		var k := str(id)
		if not wear.has(k):
			continue
		var pct := clampi(int(wear[k]), 0, 100)
		var lb: String = t.label(k, 1) if not t.is_empty() else k.replace("_", " ")
		var tip := "%s: %d%% life left%s" % [lb.left(1).to_upper() + lb.substr(1), pct, " (worn!)" if pct <= LOW_WEAR else ""]
		out.append({"id": k, "pct": pct, "low": pct <= LOW_WEAR, "label": lb, "tip": tip})
	return out


static func wear_color(pct: int) -> Color:
	if pct <= LOW_WEAR:
		return Look.BAD
	if pct <= MID_WEAR:
		return Look.WARM
	return Look.GOOD


static func stock_of(s: Dictionary, table: Dictionary) -> Dictionary:
	## A source's stock as drawn: {has: whether it holds a stock at all, left: what's left, cap: the most it holds (its
	## table row's `stock`, never under what's left), frac: left / cap, 0..1 (1 for a source with no stock: a plot)}.
	if not s.has("stock"):
		return {"has": false, "left": 0, "cap": 0, "frac": 1.0}
	var left := maxi(int(s.get("stock", 0)), 0)
	var row = table.get(str(s.get("kind", "")), {})
	var cap := maxi(maxi(int(row.get("stock", 0)) if row is Dictionary else 0, left), 1)
	return {"has": true, "left": left, "cap": cap, "frac": clampf(float(left) / float(cap), 0.0, 1.0)}


static func source_art(s: Dictionary, table: Dictionary) -> String:
	## Which picture of sources.png a source is drawn with (a key of Art.SOURCES: field, woods, workshop or market),
	## read off its kind and its table row's name, else the place its row says it's worked at: no kind is known here.
	var kind := str(s.get("kind", ""))
	var row = table.get(kind, {})
	var nm := str(row.get("name", "")) if row is Dictionary else ""
	var place := str(row.get("place", "")) if row is Dictionary else ""
	if place == "":
		place = str(s.get("place", ""))
	return str(Art.SOURCES.find_key(Art.source_frame(kind + " " + nm, place)))


static func source_state(s: Dictionary, table: Dictionary, can_ids: Array, active_source: int, hover_id := -1) -> Dictionary:
	## How a source is drawn, as data (draw_sources draws it, tests read it): {id, art (source_art), stock (stock_of),
	## frac, empty: its stock is spent, active: you are working it, ready: you can work it from here, hovered: the
	## pointer is over it, highlighted: ready or active (its golden ring), lit: hovered or active (the ring steady)}.
	var sid := int(s.get("id", -1))
	var st := stock_of(s, table)
	var empty: bool = st["has"] and int(st["left"]) <= 0
	var active := sid == active_source
	var ready := has_id(can_ids, sid) and not empty
	var hovered := hover_id >= 0 and sid == hover_id
	return {"id": sid, "art": source_art(s, table), "stock": st, "frac": 0.0 if empty else float(st["frac"]),
			"empty": empty, "active": active, "ready": ready, "hovered": hovered,
			"highlighted": ready or active, "lit": hovered or active}


static func pip_fill(st: Dictionary) -> Vector2i:
	## Stock pips: (filled, shown). One a unit up to 6; past that, 6 pips filled in proportion, rounded up, so a
	## source with anything left never shows none.
	if not st.get("has", false):
		return Vector2i.ZERO
	var cap := maxi(int(st["cap"]), 1)
	var left := clampi(int(st["left"]), 0, cap)
	if cap <= 6:
		return Vector2i(left, cap)
	return Vector2i(ceili(float(left * 6) / float(cap)), 6)


static func draw_stock(ci: CanvasItem, at: Vector2, st: Dictionary, k: float) -> void:
	## A source's stock as a row of crisp pixel pips centred under `at`: filled ones green and lit on top, spent
	## ones dark hollows, each on a dark outline so it reads on grass, dirt or cobble. `k`: a tile on screen.
	var f := pip_fill(st)
	if f.y <= 0:
		return
	var u := maxf(1.0, roundf(k / 32.0))  # the art's pixel on screen
	var side := u * 3.0
	var gap := u * 2.0
	var x0 := roundf(at.x - (float(f.y) * side + float(f.y - 1) * gap) * 0.5)
	var y := roundf(at.y)
	ci.draw_rect(Rect2(x0 - u, y - u, float(f.y) * side + float(f.y - 1) * gap + u * 2.0, side + u * 2.0), Color(0.1, 0.09, 0.1, 0.55))
	for i in f.y:
		var r := Rect2(x0 + float(i) * (side + gap), y, side, side)
		if i < f.x:
			ci.draw_rect(r, Color(Look.GOOD.darkened(0.25), 0.95))
			ci.draw_rect(Rect2(r.position, Vector2(side, u)), Color(Look.GOOD.lightened(0.35), 0.95))
		else:
			ci.draw_rect(r, Color(0.2, 0.19, 0.22, 0.85))
			ci.draw_rect(r.grow(-u * 0.5), Color(0.08, 0.07, 0.09, 0.9), false, 1.0)


static func source_sprites(sources: Array, table: Dictionary, can_ids: Array, active_source: int, to_screen: Callable,
		k: float, now: float, hover_id := -1) -> Array:
	## The work sources as what stands on the map, for a caller that sorts them in with the people and buildings
	## (as Art.place_sprites): [{id, at: its tile's middle on screen (where a click finds it), y: its foot,
	## rect: what it covers, draw: func(ci, alpha)}], each its sources.png picture (Art.draw_source_sprite) a tile
	## across, breathing while it holds anything, dimmed when spent, a golden ring when you can work it, steady when
	## the pointer is over it or you are working it, and its stock as pips at its foot.
	var out := []
	for raw_s in sources:
		if not (raw_s is Dictionary):
			continue
		var s: Dictionary = raw_s
		if not s.has("id") or not (s.get("pos") is Array) or s["pos"].size() < 2:
			continue
		var sid := int(s["id"])
		var at: Vector2 = to_screen.call(Vector2(float(s["pos"][0]), float(s["pos"][1])) + Vector2(0.5, 0.5))
		var st := source_state(s, table, can_ids, active_source, hover_id)
		var foot := at + Vector2(0.0, k * 0.3)
		out.append({"id": sid, "at": at, "y": foot.y, "rect": Rect2(at.x - k * 0.5, foot.y - k * Art.SOURCE_FOOT, k, k),
				"draw": func(ci: CanvasItem, _a: float):
					Art.draw_source_sprite(ci, st["art"], at, float(st["frac"]), now, bool(st["highlighted"]), bool(st["lit"]), k, sid)
					draw_stock(ci, foot + Vector2(0.0, k * 0.14), st["stock"], k)})
	return out


static func draw_sources(ci: CanvasItem, sources: Array, table: Dictionary, can_ids: Array, active_source: int,
		to_screen: Callable, k: float, _px: float, now: float, hover_id := -1) -> Dictionary:
	## Draw visible work sources on the map (source_sprites, back to front), each its picture with its stock as pips,
	## a golden ring when it can be worked from here and lit while it's worked or under the pointer (`hover_id`);
	## returns {source_id: screen_pos}, its tile's middle, where ClickNav finds it. `_px`: kept for callers (unused).
	var at_map := {}
	var sp := source_sprites(sources, table, can_ids, active_source, to_screen, k, now, hover_id)
	sp.sort_custom(func(a, b): return a["y"] < b["y"])
	for e in sp:
		at_map[int(e["id"])] = e["at"]
		e["draw"].call(ci, 1.0)
	return at_map


static func draw_work_bar(ci: CanvasItem, head: Vector2, work_info: Dictionary, px: float, now: float) -> void:
	## Compact timed work progress bar over the player's body while `view.work` is active.
	if work_info.is_empty():
		return
	var ratio := clampf(float(work_info.get("ratio", 0.0)), 0.0, 1.0)
	var label := str(work_info.get("label", "Working"))
	var w := clampf(px * 1.45, 56.0, 96.0)
	var h := 6.0
	var bar := Rect2(head - Vector2(w * 0.5, 22.0), Vector2(w, h))
	ci.draw_rect(bar.grow(1.5), Color(0.06, 0.07, 0.10, 0.82))
	ci.draw_rect(bar, Color(0.18, 0.20, 0.26, 0.9))
	var pulse := 0.88 + 0.12 * sin(now * 5.0)
	if ratio > 0.0:
		ci.draw_rect(Rect2(bar.position, Vector2(w * ratio, h)), Color(Look.WARM, pulse))
	ci.draw_rect(bar.grow(1.0), Color(Look.DOCK_BRACKET, 0.65), false, 1.0)
	var tw := Look.width(label, Look.FS_SMALL - 1)
	var tp := Vector2(head.x - tw * 0.5, bar.position.y - 4.0)
	Look.text(ci, tp + Vector2(1.0, 1.0), label, Look.FS_SMALL - 1, Color(0, 0, 0, 0.65))
	Look.text(ci, tp, label, Look.FS_SMALL - 1, Color(Look.TEXT, 0.95))
