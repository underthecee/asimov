# Lane 4 slice C: the village map (M), as a villager would draw it on paper: the valley's places from the map the
# welcome sent (client.places), the paths between them, your home and your family's, where you stand, and the
# meetings you promised (a pin at the place, with its hour). Nobody else's whereabouts: a body knows where it is
# itself, not where the others are. And over the clean view, a chevron at the screen's edge toward a meeting that
# is near in time and somewhere else, so a promise to meet can be kept without opening the map.
# Lane 7 slice B: what you owe soonest, said on the status plate (due_line), and a warm ring pulsing on the ground
# at a meeting's place as its hour comes near, the place you stand at too (draw_place_pulse).
# Aorangi Wave B (03-client-ux-spec.md §2.1): in a world whose welcome sends the year (E156), the almanac strip in the
# parchment's margin under the title (almanac.draw_strip: the year's days, today ringed, and narrate's words); with
# none (E155), no strip, and the meadow keeps the whole page.
extends Control

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const Promises := preload("res://scripts/promise_list.gd")
const Almanac := preload("res://scripts/almanac.gd")

const LANDMARKS := ["plaza", "market", "workshop", "field", "woods"]
const HINT_TICKS := 24   # a meeting within four hours gets a chevron at the edge of the clean view
const EDGE := 46.0       # how far in from the screen's edge the chevron sits
const STRIP_H := 52.0    # the almanac strip's band over the meadow

var ctl = null           # ctl_inhabitant
var _opened := 0.0
var pinned_place := ""   # optional memory-only pin (where this body last saw someone, from Journal)
var pinned_label := ""


static func title(place: String) -> String:
	## A place's name as a label: "Plaza", "Market".
	return place.replace("_", " ").capitalize()


static func bounds(places: Dictionary) -> Rect2:
	## The tiles the places cover, all together.
	var r := Rect2()
	var first := true
	for p in places.values():
		var x: Array = p["rect"]
		var one := Rect2(float(x[0]), float(x[1]), float(x[2]), float(x[3]))
		r = one if first else r.merge(one)
		first = false
	return r


static func fit(places: Dictionary, area: Rect2) -> Dictionary:
	## How the places fill `area` (screen pixels): {lo, k, origin}, tile t drawn at (t - lo) * k + origin, centred.
	var b := bounds(places).grow(2.0)
	if b.size.x <= 0.0 or b.size.y <= 0.0:
		return {"lo": Vector2.ZERO, "k": 1.0, "origin": area.position}
	var k := minf(area.size.x / b.size.x, area.size.y / b.size.y)
	return {"lo": b.position, "k": k, "origin": area.position + (area.size - b.size * k) / 2.0}


static func at(f: Dictionary, tile: Vector2) -> Vector2:
	return (tile - (f["lo"] as Vector2)) * float(f["k"]) + (f["origin"] as Vector2)


static func meeting_pins(promises: Dictionary, places: Dictionary, now: int) -> Array:
	## The meetings in your promises that still stand: a clause to come, with a place this map has and an hour.
	## Each {place, at, anchor (tiles), label, when, with}: one a place and hour, soonest first.
	var out := []
	var had := {}
	for cid in promises:
		for c in promises[cid]:
			if str(c.get("kind", "")) != "come" or str(c.get("state", "")) != "open" or c.get("place") == null or c.get("at") == null:
				continue
			var place := str(c["place"])
			if not places.has(place) or had.has([place, int(c["at"])]):
				continue
			had[[place, int(c["at"])]] = true
			var a: Array = places[place].get("anchor", places[place]["rect"])
			var bare: Dictionary = c.duplicate()
			bare.erase("place")
			var when := Promises.by(bare, now)  # "at dusk today", "tomorrow"
			out.append({"place": place, "at": int(c["at"]), "anchor": Vector2(float(a[0]), float(a[1])),
					"label": "%s · %s" % [title(place), when], "when": when,
					"with": int(c["to"]) if c.get("mine") != null else int(c["by"])})
	out.sort_custom(func(x, y): return int(x["at"]) < int(y["at"]))
	return out


static func edge_point(size: Vector2, from: Vector2, to: Vector2, inset := EDGE) -> Vector2:
	## Where the line from `from` (on screen) toward `to` leaves the screen, `inset` pixels in from its edge.
	var box := Rect2(Vector2(inset, inset), size - Vector2(inset, inset) * 2.0)
	var d := to - from
	if d.length() < 0.001:
		return from
	var t := INF
	for i in 2:
		if d[i] > 0.0:
			t = minf(t, (box.end[i] - from[i]) / d[i])
		elif d[i] < 0.0:
			t = minf(t, (box.position[i] - from[i]) / d[i])
	return from + d * clampf(t, 0.0, 1.0)


static func chevron(ci: CanvasItem, p: Vector2, d: Vector2, col: Color, s := 13.0) -> void:
	## A chevron at `p` pointing along `d`: a filled polygon with a dark edge (no arrow glyph: it would be a box).
	var u := d.normalized()
	var n := Vector2(-u.y, u.x)
	var pts := PackedVector2Array([p + u * s, p - u * s * 0.6 + n * s * 0.9, p - u * s * 0.15, p - u * s * 0.6 - n * s * 0.9])
	ci.draw_colored_polygon(pts, col)
	var ring := pts.duplicate()
	ring.append(pts[0])
	ci.draw_polyline(ring, Color(0.12, 0.08, 0.06, 0.9), 1.5, true)


static func draw_edge_hint(ci: CanvasItem, size: Vector2, frame: Dictionary, me_pos: Vector2, me_place: String, pins: Array, now: int) -> void:
	## Over the clean view (map_view.overlays): for each meeting within HINT_TICKS somewhere you aren't, a warm
	## chevron at the screen's edge toward its place, with the place and the hour. `frame` is how map_view drew
	## the map this frame; `me_pos` is your body, in tiles.
	if frame.is_empty() or size.x <= 0.0:
		return
	var k := float(frame.get("k", 1.0))
	var lo: Vector2 = frame.get("lo", Vector2.ZERO)
	var origin: Vector2 = frame.get("origin", Vector2.ZERO)
	var me: Vector2 = (me_pos + Vector2(0.5, 0.5) - lo) * k + origin
	var shown := 0
	for pin in pins:
		if int(pin["at"]) - now > HINT_TICKS or str(pin["place"]) == me_place or shown >= 2:
			continue
		var there: Vector2 = ((pin["anchor"] as Vector2) + Vector2(0.5, 0.5) - lo) * k + origin
		var inside := Rect2(Vector2(EDGE, EDGE), size - Vector2(EDGE, EDGE) * 2.0).has_point(there)
		var p := there - Vector2(0, 30) if inside else edge_point(size, me, there)
		var d := Vector2(0, 1) if inside else there - me
		var beat := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 1000.0 * 3.0)
		chevron(ci, p + d.normalized() * 3.0 * beat, d, Color(Look.WARM, 0.85 + 0.15 * beat))
		var text := str(pin["label"])
		var w := Look.width(text, Look.FS_SMALL) + 14.0
		var tag := p - d.normalized() * 30.0
		tag.x = clampf(tag.x, w / 2.0 + 6.0, size.x - w / 2.0 - 6.0)
		tag.y = clampf(tag.y - 10.0, 6.0, size.y - 80.0)
		Look.tag(ci, tag, text, Look.FS_SMALL, Look.WARM, Color(Look.WARM, 0.6))
		shown += 1


static func _when_due(at: int) -> String:
	## A deadline within the next hours, in a word: "by dusk", "by noon", else its time, "by 14:20".
	var slot = Promises.SLOTS.get(at % Promises.DAY)
	return "by %s" % str(slot) if slot != null else "by %s" % Promises.hhmm(at)


static func due_line(promises: Dictionary, me_id: int, names: Dictionary, now: int) -> String:
	## The soonest thing you owe that falls due within Promises.SOON ticks, as one line for the status plate:
	## "Due by dusk: 2 food to Ari", "Due by 18:00: meet Ari at the plaza". From your own book only; "" for none.
	var best := {}
	var best_at := 1 << 30
	for cid in promises:
		for c in promises[cid]:
			if typeof(c) != TYPE_DICTIONARY or str(c.get("state", "")) != "open" or int(c.get("by", -1)) != me_id:
				continue
			var kind := str(c.get("kind", "hand"))
			if not kind in ["hand", "come"]:
				continue
			var at = c.get("at") if c.get("at") != null else c.get("due")
			if at == null:
				continue
			var left := int(at) - now
			if left < 0 or left > Promises.SOON or int(at) >= best_at:
				continue
			best = c
			best_at = int(at)
	if best.is_empty():
		return ""
	var who := str(names.get(int(best.get("to", -1)), "someone")).split(" ")[0]
	if str(best.get("kind", "hand")) == "come":
		var where := ""
		if best.get("place") != null:
			where = " " + str(Promises.PLACES.get(str(best["place"]), "at the %s" % str(best["place"]).replace("_", " ")))
		return "Due %s: meet %s%s" % [_when_due(best_at), who, where]
	return "Due %s: %s to %s" % [_when_due(best_at), Promises.goods(best), who]


static func pulse_pins(pins: Array, now: int) -> Array:
	## The meeting pins whose hour is within Promises.SOON ticks (not past): those whose place pulses.
	return pins.filter(func(p): return int(p["at"]) - now >= 0 and int(p["at"]) - now <= Promises.SOON)


static func draw_place_pulse(ci: CanvasItem, frame: Dictionary, pins: Array, me_place: String, now: int, t := 0.0) -> void:
	## Over the clean view (map_view.overlays): a soft amber ring breathing on the ground at the place of each
	## meeting due within Promises.SOON ticks, the place you already stand at included (the edge's chevron leaves
	## that one out: here, it says this is the spot). `t` is the time in seconds, for the breath.
	if frame.is_empty():
		return
	var k := float(frame.get("k", 1.0))
	var lo: Vector2 = frame.get("lo", Vector2.ZERO)
	var origin: Vector2 = frame.get("origin", Vector2.ZERO)
	var beat := 0.5 + 0.5 * sin(t * 2.6)
	for pin in pulse_pins(pins, now):
		var c: Vector2 = ((pin["anchor"] as Vector2) + Vector2(0.5, 0.5) - lo) * k + origin
		var here := str(pin["place"]) == me_place
		var r := k * (1.5 + 0.25 * beat)
		var col := Color(1.0, 0.78, 0.36, (0.55 if here else 0.4) + 0.3 * beat)
		Look.ring(ci, c, r, col, 3.0, 0.12 + 0.08 * beat)
		Look.ring(ci, c, r * 0.72, Color(col, col.a * 0.6), 2.0)


func build() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	visible = false


func open() -> void:
	if visible:
		return
	pinned_place = ""
	pinned_label = ""
	visible = true
	_opened = Time.get_ticks_msec() / 1000.0
	print("map: open")
	_sound("map_open")


func open_pin(place: String, label: String) -> void:
	## Open the village map highlighting `place` (a place from the welcome's map, e.g. from this body's journal).
	pinned_place = place
	pinned_label = label
	if not visible:
		visible = true
		_opened = Time.get_ticks_msec() / 1000.0
		print("map: open")
	_sound("pin")
	queue_redraw()


func close() -> void:
	if visible:
		visible = false
		pinned_place = ""
		pinned_label = ""
		_sound("page")


func toggle() -> void:
	if visible:
		close()
	else:
		open()


func _sound(name: String) -> void:
	if ctl != null and ctl.get("sfx") != null:
		ctl.sfx.play(name)


func _gui_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		close()  # a click anywhere puts the map away
		accept_event()


func _process(_delta: float) -> void:
	if visible:
		queue_redraw()


static func strip_rect(paper: Rect2, day: int, year) -> Rect2:
	## The almanac strip's band on the page (03 §2.1): in the margin under the title, centred, as wide as its caption
	## needs (220 px at least). Rect2() with no year: nothing is drawn, and the meadow keeps its room.
	if Almanac.year_length(year) == 0:
		return Rect2()
	var w := clampf(Look.width(Almanac.strip_caption(day, year), Look.FS_SMALL) + 8.0, 220.0, maxf(220.0, paper.size.x - 56.0))
	return Rect2(Vector2(paper.position.x + (paper.size.x - w) / 2.0, paper.position.y + 50.0), Vector2(w, STRIP_H))


static func area_rect(paper: Rect2, strip: Rect2 = Rect2()) -> Rect2:
	## The meadow the places are drawn on: the page less its margins, and less the strip's band where there is one.
	var top := 58.0 + maxf(0.0, strip.size.y)
	return Rect2(paper.position + Vector2(28, top), paper.size - Vector2(56, 28.0 + top))


func paper_rect(view: Vector2) -> Rect2:
	var w := minf(view.x - 48.0, 980.0)
	var h := minf(view.y - 80.0, 680.0)
	return Rect2((view - Vector2(w, h)) / 2.0 - Vector2(0, 14), Vector2(w, h))


func _draw() -> void:
	if ctl == null or ctl.client == null or ctl.client.places.is_empty():
		return
	var view := get_viewport_rect().size
	var places: Dictionary = ctl.client.places
	var me_info: Dictionary = ctl.client.me
	var v: Dictionary = ctl.client.view
	var now := int(v.get("tick", 0))
	var a := Look.ease_out((Time.get_ticks_msec() / 1000.0 - _opened) / 0.2)
	draw_rect(Rect2(Vector2.ZERO, view), Color(0.03, 0.03, 0.06, 0.5 * a))
	var paper := paper_rect(view)
	paper.position.y += 12.0 * (1.0 - a)
	draw_style_box(Look.parchment_panel(), paper)
	var ink := Look.PARCHMENT_INK
	draw_string(Look.bold(), paper.position + Vector2(24, 40), "Aorangi", HORIZONTAL_ALIGNMENT_LEFT, -1, Look.FS + 5, ink)
	var hint := "M or Esc to close"
	draw_string(ThemeDB.fallback_font, Vector2(paper.end.x - 24 - Look.width(hint, Look.FS_SMALL), paper.position.y + 38), hint,
			HORIZONTAL_ALIGNMENT_LEFT, -1, Look.FS_SMALL, Look.PARCHMENT_MUTED)
	var wd = ctl.client.welcome.get("world")
	var year = wd.get("year") if wd is Dictionary else null
	var day := Almanac.day_index(now, ctl.client.ticks_per_day())
	var strip := strip_rect(paper, day, year)
	if strip.size.x > 0.0:
		Almanac.draw_strip(self, strip, day, year)
	var area := area_rect(paper, strip)
	draw_rect(area, Color(0.62, 0.74, 0.46, 0.35))  # the meadow
	draw_rect(area, Color(Look.PARCHMENT_EDGE, 0.35), false, 2.0)
	var f := fit(places, area.grow(-12.0))
	var k := float(f["k"])
	var anchor := func(name: String) -> Vector2:
		var x: Array = places[name].get("anchor", places[name]["rect"])
		return at(f, Vector2(float(x[0]), float(x[1])) + Vector2(0.5, 0.5))
	if places.has("plaza"):  # the paths: from the plaza out to every other landmark
		for name in LANDMARKS:
			if name != "plaza" and places.has(name):
				draw_line(anchor.call("plaza"), anchor.call(name), Color(0.55, 0.4, 0.24, 0.55), maxf(3.0, k * 0.8), true)
	var kin_homes := {}
	for m in v.get("kin", []):
		kin_homes[str(m.get("home", ""))] = true
	var home := str(me_info.get("home", ""))
	var labels := []
	for name in places:
		var r: Array = places[name]["rect"]
		var rect := Rect2(at(f, Vector2(float(r[0]), float(r[1]))), Vector2(float(r[2]), float(r[3])) * k)
		var c: Vector2 = anchor.call(name)
		if name.begins_with("home"):
			var px := 14.0 if name != home and not kin_homes.has(name) else 22.0
			if not Art.map_icon(self, name, Rect2(c - Vector2(px, px) / 2.0, Vector2(px, px))):
				draw_rect(Rect2(c - Vector2(px, px) / 4.0, Vector2(px, px) / 2.0), Color(0.55, 0.35, 0.25))
			if name == home:
				labels.append(["Your home", c + Vector2(0, px * 0.5 + 14), true])
			elif kin_homes.has(name):
				labels.append(["Family", c + Vector2(0, px * 0.5 + 14), false])
			continue
		draw_rect(rect, Color(0.85, 0.78, 0.6, 0.45))
		draw_rect(rect, Color(Look.PARCHMENT_EDGE, 0.45), false, 1.5)
		var px2 := clampf(k * 4.0, 24.0, 40.0)
		if not Art.map_icon(self, name, Rect2(c - Vector2(px2, px2) / 2.0, Vector2(px2, px2))):
			draw_circle(c, px2 * 0.3, Color(0.5, 0.4, 0.3))
		labels.append([title(name), c + Vector2(0, px2 * 0.5 + 16), true])
	# the meetings you promised: a pin at the place, and its hour
	var pin_tex := Art.tex("map_pin")
	for pin in meeting_pins(ctl.promises, places, now):
		var c2: Vector2 = at(f, (pin["anchor"] as Vector2) + Vector2(0.5, 0.5)) + Vector2(14, -6)
		var pr := Rect2(c2 - Vector2(16, 48), Vector2(32, 48))
		if pin_tex != null:
			draw_texture_rect(pin_tex, pr, false)
		else:
			draw_circle(c2 - Vector2(0, 30), 9.0, Look.PARCHMENT_BAD)
		var who := str(ctl.names.get(int(pin["with"]), ""))
		labels.append(["Meet %s · %s" % [who, str(pin["when"])] if who != "" else str(pin["label"]), c2 - Vector2(0, 54), false])
	if pinned_place != "" and places.has(pinned_place):  # journal memory pin on a place from the welcome's map
		var pc: Vector2 = anchor.call(pinned_place)
		var pulse := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 1000.0 * 3.5)
		draw_arc(pc, 18.0 + 5.0 * pulse, 0.0, TAU, 28, Color(Look.WARM, 0.7 + 0.25 * pulse), 2.5, true)
		if pinned_label != "":
			labels.append([pinned_label, pc + Vector2(0, -24.0), true])
	# you: the one person on this map
	var me_t: Vector2 = ctl.me_tiles()
	var you := at(f, me_t + Vector2(0.5, 0.5))
	var bob := 2.0 * sin(Time.get_ticks_msec() / 1000.0 * 3.0)
	if not Art.map_icon(self, "you", Rect2(you - Vector2(14, 28 - bob), Vector2(28, 28))):
		draw_circle(you, 7.0, Look.YOU)
	draw_arc(you, 9.0, 0.0, TAU, 24, Color(Look.YOU, 0.9), 2.0, true)
	labels.append(["You", you + Vector2(0, -32.0 + bob), true])
	for l in labels:
		var font: Font = Look.bold() if l[2] else ThemeDB.fallback_font
		var w := Look.width(l[0], Look.FS_SMALL, font)
		var p: Vector2 = l[1] - Vector2(w / 2.0, 0)
		for d in [Vector2(-1, 0), Vector2(1, 0), Vector2(0, -1), Vector2(0, 1)]:
			draw_string(font, p + d, l[0], HORIZONTAL_ALIGNMENT_LEFT, -1, Look.FS_SMALL, Color(Look.PARCHMENT, 0.85))
		draw_string(font, p, l[0], HORIZONTAL_ALIGNMENT_LEFT, -1, Look.FS_SMALL, ink)
