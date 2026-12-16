# Make-work-real client UI (Engines 96, 98, 104): table-driven work sources on the map, timed work progress
# bar (`view.work`), `offer.work_at` E-menu items, and tool durability (`view.wear`, 0..100%). Reads only
# `welcome.world.sources` / `wear` and per-tick `view.sources` / `work` / `wear` / `offer.work_at` — zero
# hardcoded source kinds or tool names. Pure functions so tests/test_work_ui.gd runs headless.
extends RefCounted

const Look := preload("res://scripts/game_look.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")

const LOW_WEAR := 25       # durability % at or below which a tool warns red
const MID_WEAR := 50       # durability % at or below which a tool turns amber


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


static func hover_label(s: Dictionary, table: Dictionary, can_work: bool) -> String:
	## Hover pill for a map source: "Click to cut wood · 3 left", or why it can't be worked now.
	var nm := source_name(s, table)
	var has_stock := s.has("stock")
	var stock := int(s.get("stock", 1))
	var room := maxi(1, int(s.get("room", 1)))
	var working := int(s.get("working", 0))
	if has_stock and stock <= 0:
		return "%s · empty" % nm
	if not can_work and working >= room:
		return "%s · full" % nm
	var verb := source_verb(s, table)
	var lead := ("Click to %s" % (verb.left(1).to_lower() + verb.substr(1))) if can_work else ("Click to walk · %s" % nm)
	if has_stock:
		return "%s · %d left" % [lead, stock]
	return lead


static func offer_items(v: Dictionary, table: Dictionary) -> Array:
	## E-list items for `view.offer.work_at`: [{label, action: "work_at", target: -1, source: sid}], in offer order.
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
	return out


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


static func draw_sources(ci: CanvasItem, sources: Array, table: Dictionary, can_ids: Array, active_source: int,
		to_screen: Callable, k: float, px: float, now: float) -> Dictionary:
	## Draw visible work sources on the map with stock pips and active-work glow; returns {source_id: screen_pos}.
	var at_map := {}
	for raw_s in sources:
		if not (raw_s is Dictionary):
			continue
		var s: Dictionary = raw_s
		if not s.has("id") or not (s.get("pos") is Array) or s["pos"].size() < 2:
			continue
		var sid := int(s["id"])
		var pos: Vector2 = to_screen.call(Vector2(float(s["pos"][0]), float(s["pos"][1])) + Vector2(0.5, 0.5))
		at_map[sid] = pos
		var has_stock := s.has("stock")
		var stock := int(s.get("stock", 1))
		var empty := has_stock and stock <= 0
		var active := sid == active_source
		var ready := has_id(can_ids, sid) and not empty
		var kind := str(s.get("kind", ""))
		var r := clampf(px * 0.34, 8.0, 22.0)
		if active:
			var pulse := 0.5 + 0.5 * sin(now * 4.2)
			Look.ring(ci, pos, r + 4.0 + 3.0 * pulse, Color(Look.WARM, 0.55 + 0.35 * pulse), 2.5, 0.14 * pulse)
		elif ready:
			Look.ring(ci, pos, r + 2.5, Color(Look.GOOD, 0.5), 1.6, 0.08)
		# quiet natural ground mark: green/bark for tree-like, tilled ochre for plot-like, warm slate for bench/other
		var fill := Color(0.28, 0.48, 0.24, 0.72) if "tree" in kind or "wood" in kind else (
				Color(0.56, 0.42, 0.22, 0.72) if "plot" in kind or "field" in kind else Color(0.42, 0.46, 0.56, 0.72))
		if empty:
			fill = Color(fill, 0.28)
		ci.draw_circle(pos, r * 0.72, fill)
		ci.draw_arc(pos, r * 0.72, 0.0, TAU, 20, Color(Look.DOCK_BRACKET if not empty else Look.MUTED, 0.65 if not empty else 0.35), 1.5, true)
		if has_stock:
			var cap := clampi(int(table.get(kind, {}).get("stock", maxi(stock, 1))), 1, 6)
			var shown := mini(cap, 6)
			var pip_w := 5.0
			var x0 := pos.x - (shown - 1) * pip_w * 0.5
			var py := pos.y + r * 0.85
			for i in shown:
				var col := Color(Look.GOOD, 0.9) if i < stock else Color(0.15, 0.14, 0.16, 0.55)
				ci.draw_circle(Vector2(x0 + i * pip_w, py), 1.8, col)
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
