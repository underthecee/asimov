# The client's look (V-pass, joon 2026-11-16): ground tiles, buildings and villagers drawn from the original
# pixel art in res://art (client/godot/tools/make_art.py). Drawing only: where a villager stands comes from the
# engine's events and views, never from here. Images load at runtime, so they need no editor import; when one
# is missing, the plain shapes it replaces are drawn instead.
extends RefCounted

const WorldFX := preload("res://scripts/world_fx.gd")

const ROLE_TINT := {"farmer": Color(0.55, 0.78, 0.35), "woodcutter": Color(0.35, 0.65, 0.42), "guard": Color(0.4, 0.55, 0.9), "trader": Color(0.72, 0.5, 0.85),
		"crafter": Color(0.95, 0.62, 0.3), "child": Color(0.98, 0.85, 0.4), "elder": Color(0.75, 0.75, 0.8),
		"healer": Color(0.45, 0.85, 0.8)}
const LABEL := Color(1, 1, 1)
const SHADOW := Color(0.08, 0.07, 0.1, 0.85)

static var _tex := {}
static var day := 0  # the world's day number, set by the controller: the crops ripen a little through it


static func tex(name: String) -> Texture2D:
	if not _tex.has(name):
		var path := "res://art/%s.png" % name
		if ResourceLoader.exists(path):  # an export (or a project the editor has opened) holds the imported image
			_tex[name] = load(path)
		else:  # a plain checkout: straight from the file
			var img := Image.load_from_file(ProjectSettings.globalize_path(path))
			_tex[name] = ImageTexture.create_from_image(img) if img != null else null
	return _tex[name]


static func roof_tint(name: String) -> Color:
	## A family's roof colour, steady per home: a hue from its name.
	var h := absi(hash(name + "~roof") * 2654435761) % 12  # 12 well-spread hues: neighbours rarely match
	return Color.from_hsv(float(h) / 12.0, 0.45, 0.92)


static func _cells(area: Rect2, tile_px: float, clip: Rect2) -> Rect2i:
	## The tiles of `area` to draw, as [first, one past last) along x and y: all of them, or with a `clip` (a
	## rect with a size) only those that touch it, so a close-up doesn't draw the whole map each frame.
	var n := Vector2i(ceili(area.size.x / tile_px), ceili(area.size.y / tile_px))
	if clip.size == Vector2.ZERO:
		return Rect2i(Vector2i.ZERO, n)
	var a := Vector2i(((clip.position - area.position) / tile_px).floor()).clamp(Vector2i.ZERO, n)
	var b := Vector2i(((clip.end - area.position) / tile_px).ceil()).clamp(Vector2i.ZERO, n)
	return Rect2i(a, b - a)


static func ground(ci: CanvasItem, area: Rect2, tile_px: float, clip := Rect2()) -> void:
	var g := tex("grass")
	if g == null:
		ci.draw_rect(area, Color(0.2, 0.26, 0.2))
		return
	var c := _cells(area, tile_px, clip)
	var soft := clip.size != Vector2.ZERO and tex("soft_grass_0") != null
	for y in range(c.position.y, c.end.y):
		for x in range(c.position.x, c.end.x):
			var t := tex("soft_grass_%d" % grass_kind(x, y)) if soft else g
			ci.draw_texture_rect(t, Rect2(area.position + Vector2(x, y) * tile_px, Vector2.ONE * tile_px), false)


static func grass_kind(x: int, y: int) -> int:
	## Which of the close-up's five grass tiles lies at a tile: steady by its place on the map, mostly the two
	## plain ones, a few with tufts, fewer with flowers, so the ground has no pattern that repeats tile after tile.
	var h := absi(hash(Vector2i(x, y))) % 24
	return 3 if h == 0 else (4 if h == 1 else (2 if h <= 4 else (1 if h <= 13 else 0)))


static func path(ci: CanvasItem, a: Vector2, b: Vector2, width: float, clip := Rect2()) -> void:
	## A village footpath from `a` to `b`: close up, worn grass either side and path_tile's sandy pebbles and
	## stepping stones laid along it (stamped under a turn, so it needs no texture repeat), only the stamps that
	## touch `clip` given one; from afar, two lines.
	var t := tex("path_tile")
	var d := b - a
	if t == null or width < 8.0 or d.length() < 1.0:
		ci.draw_line(a, b, Color(0.77, 0.63, 0.43), width)
		ci.draw_line(a, b, Color(0.66, 0.52, 0.35), maxf(width * 0.35, 1.0))
		return
	ci.draw_line(a, b, Color(0.36, 0.5, 0.22, 0.22), width * 1.45)  # the grass worn thin beside it
	var n := ceili(d.length() / width)
	var along := d / d.length()
	var near := clip.grow(width) if clip.size != Vector2.ZERO else Rect2()
	ci.draw_set_transform(a, d.angle(), Vector2.ONE)
	for i in n:
		if near.size != Vector2.ZERO and not near.has_point(a + along * width * (i + 0.5)):
			continue
		var w := minf(width, d.length() - i * width)
		ci.draw_texture_rect_region(t, Rect2(i * width, -width / 2.0, w, width), Rect2(0, 0, 32.0 * w / width, 32))
	ci.draw_set_transform(Vector2.ZERO)


static func crop_tint(x: int, y: int, day_num: int) -> Color:
	## The tint of the field's crop tile at (x, y) on a given day: each plot has its own leaf (a little more or less
	## golden) and the whole field ripens and fades back over an eight-day cycle, plots a few days apart. Green stays
	## full and always leads (g 1.0, r 0.9 to 1.2, b 0.78 to 0.98), so a field never reads as anything but grass.
	var h: int = ((x * 73856093) ^ (y * 19349663) ^ 83492791) & 0x7FFFFFFF
	h = (h ^ (h >> 13)) * 1274126177 & 0x7FFFFFFF
	var c := posmod(day_num + (h >> 8) % 8, 8)
	var ripe := float(c if c <= 4 else 8 - c) / 4.0  # 0 .. 1 .. 0 over the cycle
	var r := 0.90 + 0.02 * float(h % 6) + 0.18 * ripe * 0.9
	var b := 0.96 - 0.01 * float((h >> 4) % 3) - 0.12 * ripe
	return Color(minf(r, 1.2), 1.0, clampf(b, 0.78, 0.98), 1.0)


static func _fill(ci: CanvasItem, rect: Rect2, name: String, tile_px: float, clip := Rect2()) -> void:
	var t := tex(name)
	if clip.size != Vector2.ZERO and tex("soft_" + name) != null:
		t = tex("soft_" + name)  # the close-up's calmer ground (make_art.py soft_tile): people and words read over it
	if t == null:
		return
	var c := _cells(rect, tile_px, clip)
	for y in range(c.position.y, c.end.y):
		for x in range(c.position.x, c.end.x):
			var cell := Rect2(rect.position + Vector2(x, y) * tile_px, Vector2.ONE * tile_px).intersection(rect)
			if cell.size.x > 0 and cell.size.y > 0:
				var mod := crop_tint(x, y, day) if name == "crops" else Color.WHITE
				ci.draw_texture_rect_region(t, cell, Rect2(Vector2.ZERO, cell.size / tile_px * Vector2(float(t.get_width()), float(t.get_height()))), mod)


static func _sprite(ci: CanvasItem, name: String, centre: Vector2, px: float, mod := Color.WHITE) -> void:
	var t := tex(name)
	if t != null:
		ci.draw_texture_rect(t, Rect2(centre - Vector2(px, px) / 2.0, Vector2(px, px)), false, mod)


static var _oval := PackedVector2Array()


static func shadow(ci: CanvasItem, at: Vector2, rx: float, ry: float, alpha := 0.24) -> void:
	## A soft oval contact shadow on the ground centred at `at`: what makes a house, a tree or a crate sit on it.
	## Two plain polygons, no transform, so a screen of them batches.
	if _oval.is_empty():
		for i in 16:
			_oval.append(Vector2.from_angle(TAU * i / 16.0))
	for ring in [[1.0, 0.55], [0.8, 0.45]]:
		var pts := PackedVector2Array()
		pts.resize(16)
		for i in 16:
			pts[i] = at + _oval[i] * Vector2(rx, ry) * float(ring[0])
		ci.draw_colored_polygon(pts, Color(0.1, 0.12, 0.05, alpha * float(ring[1])))


static func _edge(ci: CanvasItem, sheet: String, rect: Rect2, tile_px: float, sides := [true, true, true, true]) -> void:
	## An organic border round `rect` from a 64x32 sheet (edge_dirt: grass tufts over a yard's edge; curb_cobble:
	## a plaza's curb stones): its left cell laid along each side, straddling it with the inside below its middle
	## row, turned for each side; its right cell on each corner. `sides`: top, bottom, left, right.
	var t := tex(sheet)
	if t == null or tile_px < 6.0:
		return
	var runs := [[rect.position, 0.0, Vector2.ONE, rect.size.x], [Vector2(rect.position.x, rect.end.y), 0.0, Vector2(1, -1), rect.size.x],
			[Vector2(rect.position.x, rect.end.y), -PI / 2.0, Vector2.ONE, rect.size.y], [Vector2(rect.end.x, rect.position.y), PI / 2.0, Vector2.ONE, rect.size.y]]
	for i in 4:
		if not sides[i]:
			continue
		var r: Array = runs[i]
		ci.draw_set_transform(r[0], r[1], r[2])
		var x := 0.0
		while x < float(r[3]) - 0.5:
			var w := minf(tile_px, float(r[3]) - x)
			ci.draw_texture_rect_region(t, Rect2(x, -tile_px / 2.0, w, tile_px), Rect2(0, 0, 32.0 * w / tile_px, 32))
			x += tile_px
	ci.draw_set_transform(Vector2.ZERO)
	for c in [rect.position, Vector2(rect.end.x, rect.position.y), Vector2(rect.position.x, rect.end.y), rect.end]:
		ci.draw_texture_rect_region(t, Rect2(c - Vector2(tile_px, tile_px) / 2.0, Vector2(tile_px, tile_px)), Rect2(32, 0, 32, 32))


# Where make_art.py's buildings stand in their pictures: the row of the front threshold (a body south of it is
# drawn in front, north of it behind), and the chimney's top, as fractions of the picture.
const COTTAGE_FOOT := 93.0 / 96.0
const COTTAGE_CHIMNEY := Vector2(69.5 / 96.0, 2.0 / 96.0)
const WORKSHOP_FOOT := 88.0 / 96.0
const WORKSHOP_CHIMNEY := Vector2(14.5 / 96.0, 3.0 / 96.0)
const STALL_FOOT := 61.0 / 64.0
const WELL_FOOT := 45.0 / 48.0
const TREE_FOOT := 77.0 / 80.0
const PROPS := {"bush": 0, "barrels": 1, "planter": 2}


static func place(ci: CanvasItem, name: String, rect: Rect2, tile_px: float, clip := Rect2()) -> bool:
	## Draws one place, its ground and then what stands on it back to front; false if the art is missing (the
	## caller draws its plain rect). `clip`: see _cells; given one, the place is drawn for a close-up. The clean
	## view draws place_ground and sorts place_sprites in with the people instead (map_view._draw_game).
	if not place_ground(ci, name, rect, tile_px, clip):
		return false
	var sprites := place_sprites(name, rect, tile_px, clip)
	sprites.sort_custom(func(a, b): return a["y"] < b["y"])
	for sp in sprites:
		sp["draw"].call(ci, 1.0)
	return true


static func place_ground(ci: CanvasItem, name: String, rect: Rect2, tile_px: float, clip := Rect2()) -> bool:
	## A place's ground: its fill, close up its organic border (grass tufts over a yard's edge, curb stones round
	## the plaza, a split-rail fence round the field) and the soft shadows its buildings cast. False with no art.
	if tex("grass") == null:
		return false
	var close := clip.size != Vector2.ZERO
	if name.begins_with("home"):
		if close:  # close up, a home is its yard with the cottage at the back, so the family stands before it
			_fill(ci, rect, "dirt", tile_px, clip)
			_edge(ci, "edge_dirt", rect, tile_px)
			var home := home_rect(name, rect, clip)
			shadow(ci, Vector2(home.get_center().x, home.position.y + home.size.y * COTTAGE_FOOT), home.size.x * 0.52, tile_px * 0.42, 0.3)
	elif name == "plaza":
		_fill(ci, rect, "cobble", tile_px, clip)
		if close:
			_edge(ci, "curb_cobble", rect, tile_px)
	elif name == "field":
		_fill(ci, rect, "crops", tile_px, clip)
		if close:
			_field_fence(ci, rect, tile_px, true)
	elif name == "woods":
		_fill(ci, rect, "woods" if close and tex("soft_woods") != null else "woodsfloor", tile_px, clip)
		if close:
			_edge(ci, "edge_dirt", rect, tile_px)
	else:
		_fill(ci, rect, "dirt", tile_px, clip)
		if close:
			_edge(ci, "edge_dirt", rect, tile_px)
	return true


static func place_sprites(name: String, rect: Rect2, tile_px: float, clip := Rect2()) -> Array:
	## What stands on a place, each {y: where its foot is on screen, rect: what it covers, draw: func(ci, alpha)}
	## for the caller to draw back to front among the people: cottages, the workshop, the stalls, the well, the
	## lantern posts, a few props, the trees. Only those that touch `clip`, given one.
	var out := []
	var c := rect.get_center()
	var s := minf(rect.size.x, rect.size.y)
	var close := clip.size != Vector2.ZERO
	if name.begins_with("home"):
		var home := home_rect(name, rect, clip)
		var base := "cottage_base" if tex("cottage_base") != null else "house_base"
		var roof := "cottage_roof" if tex("cottage_roof") != null else "house_roof"
		var tint := roof_tint(name)
		out.append({"y": home.position.y + home.size.y * COTTAGE_FOOT, "rect": home, "occludes": true, "draw": func(ci: CanvasItem, a: float):
			if tex(base) != null:
				ci.draw_texture_rect(tex(base), home, false, Color(1, 1, 1, a))
			if tex(roof) != null:
				ci.draw_texture_rect(tex(roof), home, false, Color(tint, a))})
		if close:  # a flowering bush by the cottage and a planter or barrels on the other side, steady per home
			var h := absi(hash(name + "~props"))
			var foot := home.position.y + home.size.y * COTTAGE_FOOT
			out.append(_prop("bush" if h % 3 != 2 else "planter", Vector2(home.position.x - tile_px * 0.35, foot - tile_px * 0.15), tile_px))
			out.append(_prop("barrels" if h % 2 == 0 else "planter", Vector2(home.end.x + tile_px * 0.4, foot - tile_px * 0.1), tile_px))
	elif name == "plaza":
		var wpx := minf(s * 0.5, tile_px * 2.5)  # a close-up's tiles are large: the well stays a well
		var wr := Rect2(c - Vector2(wpx, wpx) / 2.0, Vector2(wpx, wpx))
		out.append({"y": wr.position.y + wpx * WELL_FOOT, "rect": wr, "occludes": true, "draw": func(ci: CanvasItem, a: float):
			shadow(ci, Vector2(wr.get_center().x, wr.position.y + wpx * WELL_FOOT - wpx * 0.04), wpx * 0.46, wpx * 0.14)
			if tex("well") != null:
				ci.draw_texture_rect(tex("well"), wr, false, Color(1, 1, 1, a))})
		if close:
			out.append(_prop("planter", rect.position + Vector2(tile_px * 2.2, tile_px * 0.8), tile_px))
			out.append(_prop("planter", Vector2(rect.end.x - tile_px * 2.2, rect.position.y + tile_px * 0.8), tile_px))
		out += _lantern_posts(name, rect, tile_px)
	elif name == "market":
		var spx := minf(rect.size.x / 3.0, rect.size.y) * 0.95
		for i in 3:
			var at := rect.position + Vector2(rect.size.x * (i + 0.5) / 3.0, rect.size.y * 0.5)
			var sr := Rect2(at - Vector2(spx, spx) / 2.0, Vector2(spx, spx))
			out.append({"y": sr.position.y + spx * STALL_FOOT, "rect": sr, "occludes": true, "draw": func(ci: CanvasItem, a: float):
				shadow(ci, Vector2(sr.get_center().x, sr.position.y + spx * STALL_FOOT), spx * 0.48, spx * 0.1)
				if tex("stall") != null:
					ci.draw_texture_rect(tex("stall"), sr, false, Color(1, 1, 1, a))})
		if close:
			out.append(_prop("barrels", Vector2(rect.end.x - tile_px * 0.7, rect.end.y - tile_px * 0.6), tile_px))
		out += _lantern_posts(name, rect, tile_px)
	elif name == "workshop":
		var wr := workshop_rect(rect, clip)
		out.append({"y": wr.position.y + wr.size.y * WORKSHOP_FOOT, "rect": wr, "occludes": true, "draw": func(ci: CanvasItem, a: float):
			shadow(ci, Vector2(wr.get_center().x, wr.position.y + wr.size.y * WORKSHOP_FOOT), wr.size.x * 0.5, wr.size.y * 0.09)
			if tex("workshop") != null:
				ci.draw_texture_rect(tex("workshop"), wr, false, Color(1, 1, 1, a))})
	elif name == "field":
		if close:  # the fence along the field's foot stands in front of whoever works the last row
			var foot := rect.end.y
			out.append({"y": foot + tile_px * 0.45, "rect": Rect2(rect.position.x, foot - tile_px * 0.55, rect.size.x, tile_px),
					"draw": func(ci: CanvasItem, _a: float): _field_fence(ci, rect, tile_px, false)})
	elif name == "woods":
		var rng := RandomNumberGenerator.new()
		rng.seed = 7  # the same trees every frame
		var tp := tile_px * 1.2
		for i in int(rect.size.x * rect.size.y / (tp * tp) * 0.6):
			var at := rect.position + Vector2(rng.randf_range(tp / 2, rect.size.x - tp / 2), rng.randf_range(tp / 2, rect.size.y - tp / 2))
			var tr := tree_rect(at, tp)
			if close and not tr.intersects(clip):
				continue
			out.append({"y": tr.position.y + tr.size.y * TREE_FOOT, "rect": tr, "occludes": true, "draw": func(ci: CanvasItem, a: float):
				_tree(ci, tr, a)})
	return out


static func _prop(kind: String, foot: Vector2, tile_px: float) -> Dictionary:
	## One of props.png's cosy things (PROPS), a tile across, standing at `foot`.
	var r := Rect2(foot - Vector2(tile_px * 0.5, tile_px * 0.92), Vector2(tile_px, tile_px))
	return {"y": foot.y, "rect": r, "draw": func(ci: CanvasItem, a: float):
		var t := tex("props")
		if t == null:
			return
		shadow(ci, foot, tile_px * 0.4, tile_px * 0.12, 0.2)
		ci.draw_texture_rect_region(t, r, Rect2(int(PROPS[kind]) * 32, 0, 32, 32), Color(1, 1, 1, a))}


static func _field_fence(ci: CanvasItem, rect: Rect2, tile_px: float, top: bool) -> void:
	## A split-rail fence round the field: rails along its top (`top`) or its foot, posts and two rails down its sides.
	var f := tex("fence")
	if f == null:
		return
	var wood := Color(0.65, 0.45, 0.28)
	var wood_d := Color(0.46, 0.3, 0.2)
	if top:
		for side in [rect.position.x, rect.end.x]:
			for r in [0.3, 0.62]:
				ci.draw_line(Vector2(side, rect.position.y), Vector2(side, rect.end.y), wood_d, maxf(2.0, tile_px * 0.12))
				ci.draw_line(Vector2(side - tile_px * 0.05, rect.position.y + tile_px * r), Vector2(side - tile_px * 0.05, rect.end.y), wood, maxf(1.0, tile_px * 0.06))
			var y := rect.position.y
			while y < rect.end.y:
				ci.draw_rect(Rect2(side - tile_px * 0.09, y - tile_px * 0.3, tile_px * 0.18, tile_px * 0.42), wood)
				ci.draw_rect(Rect2(side + tile_px * 0.03, y - tile_px * 0.3, tile_px * 0.06, tile_px * 0.42), wood_d)
				y += tile_px
	var y0 := rect.position.y - tile_px * 0.55 if top else rect.end.y - tile_px * 0.45
	for x in int(ceilf(rect.size.x / tile_px)):
		var w := minf(tile_px, rect.size.x - x * tile_px)
		ci.draw_texture_rect_region(f, Rect2(Vector2(rect.position.x + x * tile_px, y0), Vector2(w, tile_px)), Rect2(0, 0, 32.0 * w / tile_px, 32))


static func home_rect(name: String, rect: Rect2, clip := Rect2()) -> Rect2:
	## Where a home's cottage is drawn in its place's `rect`: close up at the back of its yard, its threshold a
	## tile and a half in, so most of the yard lies before its door and the roof rises over the lot's back edge;
	## from afar, filling it.
	var s := minf(rect.size.x, rect.size.y)
	if clip.size != Vector2.ZERO:
		var w := s * 0.5
		var foot := rect.position.y + s * 0.3
		return Rect2(Vector2(rect.get_center().x - w / 2.0, foot - w * COTTAGE_FOOT), Vector2(w, w))
	return Rect2(rect.get_center() - Vector2(s, s) * 0.575, Vector2(s, s) * 1.15)


static func workshop_rect(rect: Rect2, clip := Rect2()) -> Rect2:
	## Where the workshop is drawn in its place: close up at the back, its door on the yard; from afar, filling it.
	var s := minf(rect.size.x, rect.size.y)
	if clip.size != Vector2.ZERO:
		var w := s * 0.8
		var foot := rect.position.y + s * 0.5
		return Rect2(Vector2(rect.get_center().x - w / 2.0, foot - w * WORKSHOP_FOOT), Vector2(w, w))
	return Rect2(rect.get_center() - Vector2(s, s) * 0.55, Vector2(s, s) * 1.1)


static func tree_rect(at: Vector2, px: float) -> Rect2:
	## A tree near `at`, `px` across its crown: its picture's rect (64x80), the trunk's foot a little below `at`.
	var w := px * 1.3
	var h := w * 80.0 / 64.0
	return Rect2(at - Vector2(w / 2.0, h * 0.7), Vector2(w, h))


static func _tree(ci: CanvasItem, r: Rect2, alpha := 1.0) -> void:
	var trunk := tex("tree_trunk")
	var crown := tex("tree_crown")
	if trunk == null or crown == null:
		_sprite(ci, "tree", r.get_center(), r.size.x)
		return
	shadow(ci, Vector2(r.get_center().x, r.position.y + r.size.y * TREE_FOOT), r.size.x * 0.34, r.size.x * 0.1)
	ci.draw_texture_rect(trunk, r, false, Color(1, 1, 1, alpha))
	ci.draw_texture_rect(crown, r, false, Color(1, 1, 1, alpha))


static func tree(ci: CanvasItem, at: Vector2, px: float) -> void:
	## One tree centred near `at`, `px` across its crown: a trunk, then its crown over it.
	_tree(ci, tree_rect(at, px))


static func lanterns(name: String, rect: Rect2, tile_px: float) -> Array:
	## The feet of the lantern posts at a place's corners (the plaza and the market), on screen.
	if name != "plaza" and name != "market":
		return []
	var inset := Vector2(tile_px * 0.5, tile_px * 0.5)
	return [rect.position + inset, Vector2(rect.end.x, rect.position.y) + Vector2(-inset.x, inset.y),
			Vector2(rect.position.x, rect.end.y) + Vector2(inset.x, -inset.y), rect.end - inset]


static func _lantern_posts(name: String, rect: Rect2, tile_px: float) -> Array:
	var out := []
	for at in lanterns(name, rect, tile_px):
		var h := tile_px * 1.3
		var r := Rect2(at - Vector2(h * 0.25, h), Vector2(h * 0.5, h))
		out.append({"y": at.y, "rect": r, "draw": func(ci: CanvasItem, a: float):
			var t := tex("lantern")
			if t != null:
				shadow(ci, at, h * 0.16, h * 0.05, 0.2)
				ci.draw_texture_rect(t, r, false, Color(1, 1, 1, a))})
	return out


static func place_night(ci: CanvasItem, name: String, rect: Rect2, tile_px: float, hour: float, now: float, clip := Rect2()) -> void:
	## A place's own light, over the hour's tint: lit windows and chimney smoke on homes, smoke over the workshop,
	## warm pools under the lanterns. Only the hour, the time and the place's name decide it (world_fx.gd).
	var g := WorldFX.grade(hour)
	var glow: float = g["glow"]
	if name.begins_with("home"):
		var home := home_rect(name, rect, clip)
		WorldFX.window_glow(ci, home, name, hour)
		var cook := 1.0 if (hour >= 5.5 and hour < 9.5) or (hour >= 16.5 and hour < 22.5) else 0.35
		cook *= 1.0 - 0.45 * float(g["dark"])  # smoke drawn over the night's tint stays a faint grey
		WorldFX.smoke(ci, home.position + home.size * COTTAGE_CHIMNEY, now, hash(name), home.size.x / 64.0, cook)
	elif name == "workshop":
		var r := workshop_rect(rect, clip)
		WorldFX.smoke(ci, r.position + r.size * WORKSHOP_CHIMNEY, now, hash(name), r.size.x / 64.0, 0.8)
	for at in lanterns(name, rect, tile_px):
		var head: Vector2 = at - Vector2(-tile_px * 0.2, tile_px * 1.3 * 0.62)
		WorldFX.lantern_pool(ci, at, tile_px * 1.8, glow)
		if glow > 0.01:
			ci.draw_circle(head, tile_px * 0.12, Color(1.0, 0.86, 0.5, glow))


static func spot_in(rect: Rect2, id: int, px: float) -> Vector2:
	## Where to draw villager `id` standing somewhere in a place: a steady spot by id, inside the rect, so a
	## crowd spreads over the place instead of stacking (drawing only; the engine says only "at this place").
	var inner := rect.grow(-minf(px * 0.5, minf(rect.size.x, rect.size.y) * 0.3))
	var h := hash(id * 7919 + 13)
	return inner.position + Vector2(float(h % 997) / 997.0 * inner.size.x, float((h / 997) % 991) / 991.0 * inner.size.y) + Vector2(0, px * 0.4)


static func villager(ci: CanvasItem, at: Vector2, role: String, px: float, mine := false, asleep := false) -> void:
	## One villager standing at `at` (its feet). The player's own gets a marker above it.
	if tex("villager_base") == null:
		ci.draw_circle(at, px / 4.0, ROLE_TINT.get(role, Color.WHITE))
		return
	var c := at - Vector2(0, px * 0.4)
	ci.draw_circle(at, px * 0.22, Color(0, 0, 0, 0.25))  # a soft shadow
	var dim := Color(0.7, 0.7, 0.85) if asleep else Color.WHITE
	_sprite(ci, "villager_tint", c, px, ROLE_TINT.get(role, Color(0.9, 0.9, 0.9)) * dim)
	_sprite(ci, "villager_base", c, px, dim)
	if mine:
		_sprite(ci, "marker", c - Vector2(0, px * 0.75), px * 0.6)
	if asleep:
		label(ci, c + Vector2(px * 0.3, -px * 0.45), "z", 10)


# The clean view's people (joon 2026-12-07 "polish"): the engine gives a villager no looks, so each gets a skin
# tone, a hair colour and a hair style from its id, steady for the whole world, under the tunic of its role.
# Nintendo's CEDEC 2020 talk on Animal Crossing's villagers: give each a look that tells them apart at a distance.
const SKIN := [Color8(247, 205, 168), Color8(232, 184, 146), Color8(198, 146, 108), Color8(150, 104, 76)]
const HAIR := [Color8(74, 50, 42), Color8(40, 34, 44), Color8(150, 84, 48), Color8(226, 186, 96), Color8(112, 74, 52)]
const HAIR_OLD := Color8(200, 200, 208)


static func look(id: int) -> Dictionary:
	## A villager's looks, steady for the whole world: a skin tone, a hair style and a hair colour (indices into
	## SKIN, the char_hair_N sheets and HAIR). Shared with the entry page's cards: frozen.
	var h: int = ((id * 7919 + 101) * 2654435761) & 0xFFFFFFFF
	return {"skin": h % 4, "style": (h >> 8) % 3, "hair": (h >> 16) % 5}


const EXPR := {"neutral": 0, "happy": 1, "thinking": 2, "worried": 3, "surprised": 4}
const EMOTES := {"talk": 0, "heart": 1, "exclaim": 2, "question": 3, "zzz": 4, "coin": 5, "food": 6, "promise": 7, "broken": 8, "thinking": 9, "sick": 10}
const THINGS := {"berries": 0, "flower": 1, "stall": 2, "bench": 3, "bed": 4}
const GOODS := {"wood": 0, "tools": 1, "remedy": 2}  # economy-1: the goods with a picture; a new good row draws a badge
const MAP_ICONS := {"plaza": 0, "market": 1, "workshop": 2, "field": 3, "woods": 4, "home": 5, "you": 6}


static func face(mood: String) -> int:
	## The EXPR face for a mood word (map_view.mood_of's, or EXPR's own names): sick looks worried, and one the
	## sheet has no face for (tired, or a word it doesn't know) is the soft neutral face.
	if EXPR.has(mood):
		return int(EXPR[mood])
	return int(EXPR["worried"]) if mood == "sick" else int(EXPR["neutral"])


static func facing_of(delta: Vector2) -> int:
	## The sheet's row for a step along `delta` (screen axes, y down): 0 south, 1 west, 2 east, 3 north.
	if delta.length_squared() < 0.0001:
		return 0
	if absf(delta.x) > absf(delta.y):
		return 1 if delta.x < 0.0 else 2
	return 0 if delta.y > 0.0 else 3


static func _hair_col(role: String, lk: Dictionary) -> Color:
	return HAIR_OLD if role == "elder" else HAIR[int(lk["hair"]) % HAIR.size()]


static func person(ci: CanvasItem, at: Vector2, role: String, px: float, id: int, asleep := false, lift := 0.0, facing := 0,
		phase := 0.0, carrying := "") -> void:
	## One villager of the clean view standing at `at` (its feet), `lift` pixels off the ground mid-step, turned
	## `facing` (facing_of), `phase` walk cycles along a stride (0: standing), holding `carrying` (a thing's kind).
	## A child is drawn smaller and an elder grey: both are the server's own `role`. Drawing only.
	var sheet := tex("char_base") != null
	if not sheet and tex("person_base") == null:
		villager(ci, at, role, px, false, asleep)
		return
	if role == "child":
		px *= 0.82
	var lk := look(id)
	var c := at - Vector2(0, px * 0.44 + lift)
	ci.draw_set_transform(at, 0.0, Vector2(1.0, 0.45))  # a soft shadow: an ellipse on the ground, smaller mid-step
	ci.draw_circle(Vector2.ZERO, px * (0.26 - minf(lift, 4.0) * 0.008) * (1.3 if asleep else 1.0), Color(0.05, 0.06, 0.1, 0.28))
	ci.draw_set_transform(Vector2.ZERO)
	var dim := Color(0.72, 0.72, 0.86) if asleep else Color.WHITE
	var dst := Rect2(c - Vector2(px, px) / 2.0, Vector2(px, px))
	var mods := [["skin", SKIN[int(lk["skin"]) % SKIN.size()] * dim], ["tunic", ROLE_TINT.get(role, Color(0.9, 0.9, 0.9)) * dim],
			["base", dim], ["hair_%d" % int(lk["style"]), _hair_col(role, lk) * dim]]
	var row := 4 if asleep else clampi(facing, 0, 3)
	if not sheet:
		for m in mods:
			_sprite(ci, "person_" + m[0], c, px, m[1])
	else:
		var col := 0
		if asleep:
			col = 0
		elif phase > 0.0:
			var step := int(floorf(phase * 4.0)) % 4
			col = (7 if step % 2 == 0 else 6) if carrying != "" else 2 + step
		else:
			col = 6 if carrying != "" else int(Time.get_ticks_msec() / 700 + id) % 2  # breathing, each on its own beat
		var src := Rect2(col * 32, row * 32, 32, 32)
		for m in mods:
			var t := tex("char_" + m[0])
			if t != null:
				ci.draw_texture_rect_region(t, dst, src, m[1])
	if carrying != "" and not asleep:
		var held := c - Vector2(0, px * 0.5) if row == 0 or row == 3 else c + Vector2(px * (-0.3 if row == 1 else 0.3), px * 0.12)
		var r := Rect2(held - Vector2(px, px) * 0.17, Vector2(px, px) * 0.34)
		if not thing_icon(ci, carrying, r):
			var icon := tex("icon_food" if carrying != "coin" else "icon_coin")
			if icon != null:
				ci.draw_texture_rect(icon, r, false)


static func portrait(ci: CanvasItem, rect: Rect2, role: String, id: int, expr := 0) -> void:
	## A villager's head and shoulders in `rect`, for a talk or a card: its looks (look), its role's tunic and one
	## of EXPR's faces.
	var lk := look(id)
	var src := Rect2(clampi(expr, 0, 4) * 64, 0, 64, 64)
	for m in [["skin", SKIN[int(lk["skin"]) % SKIN.size()]], ["tunic", ROLE_TINT.get(role, Color(0.9, 0.9, 0.9))], ["base", Color.WHITE],
			["hair_%d" % int(lk["style"]), _hair_col(role, lk)]]:
		var t := tex("portrait_" + m[0])
		if t != null:
			ci.draw_texture_rect_region(t, rect, src, m[1])


static func _cell(ci: CanvasItem, sheet: String, i: int, rect: Rect2, mod := Color.WHITE) -> bool:
	var t := tex(sheet)
	if t == null or i < 0:
		return false
	ci.draw_texture_rect_region(t, rect, Rect2(i * 16, 0, 16, 16), mod)
	return true


static func emote(ci: CanvasItem, at: Vector2, name: String, px: float, alpha := 1.0) -> void:
	## One of EMOTES in a little bubble, its tail at `at` (over a head), `px` across.
	_cell(ci, "emote", int(EMOTES.get(name, -1)), Rect2(at - Vector2(px * 0.35, px), Vector2(px, px)), Color(1, 1, 1, alpha))


static func thing_icon(ci: CanvasItem, kind: String, rect: Rect2) -> bool:
	## A thing's picture (THINGS) in `rect`, from things_hd.png's 32 px cells (its height is the cell), else the
	## 16 px sheet the pockets strip also cuts; false for a kind with none.
	if not THINGS.has(kind):
		return false
	var hd := tex("things_hd")
	if hd != null:
		var n := float(hd.get_height())
		ci.draw_texture_rect_region(hd, rect, Rect2(int(THINGS[kind]) * n, 0, n, n))
		return true
	return _cell(ci, "things", int(THINGS[kind]), rect)


static func good_icon(ci: CanvasItem, kind: String, rect: Rect2) -> bool:
	## A good's picture (GOODS) in `rect`; false for a good with none yet, for the caller's own badge.
	return GOODS.has(kind) and _cell(ci, "goods", int(GOODS[kind]), rect)


static func map_icon(ci: CanvasItem, name: String, rect: Rect2) -> bool:
	## A place's mark on the village map (MAP_ICONS; any home is "home"); false for one with none.
	var key := "home" if name.begins_with("home") else name
	return MAP_ICONS.has(key) and _cell(ci, "map_icons", int(MAP_ICONS[key]), rect)


static func parchment_box() -> StyleBoxTexture:
	## The journal's and the village map's paper: parchment.png as a nine-slice with 16 px edges.
	var sb := StyleBoxTexture.new()
	sb.texture = tex("parchment")
	sb.axis_stretch_horizontal = StyleBoxTexture.AXIS_STRETCH_MODE_TILE
	sb.axis_stretch_vertical = StyleBoxTexture.AXIS_STRETCH_MODE_TILE
	for side in [SIDE_LEFT, SIDE_TOP, SIDE_RIGHT, SIDE_BOTTOM]:
		sb.set_texture_margin(side, 16.0)
		sb.set_content_margin(side, 18.0)
	return sb


static func thing(ci: CanvasItem, at: Vector2, kind: String, px: float, reach := false, yours := false) -> void:
	## things-1: one thing on its tile (`at`, the tile's centre), its picture standing on a soft shadow. One in
	## reach gets a warm golden halo at its foot, as E and T ring a villager; one that is yours, a thin gold ring.
	var size := px * 0.62
	var foot := at + Vector2(0, px * 0.22)
	shadow(ci, foot, size * 0.42, size * 0.13, 0.28)
	if yours:
		_ground_ring(ci, foot, size * 0.5, Color(0.95, 0.8, 0.4, 0.85), 1.5)
	if reach:
		_ground_ring(ci, foot, size * 0.62, Color(1.0, 0.84, 0.42, 0.3), 5.0)
		_ground_ring(ci, foot, size * 0.58, Color(1.0, 0.88, 0.5, 0.95), 2.0)
	if thing_icon(ci, kind, Rect2(foot - Vector2(size / 2.0, size * 0.9), Vector2(size, size))):
		return
	var r := px * 0.28  # no picture: a plain shape, small and round for what grows, a block for a fixture
	match kind:
		"berries":
			ci.draw_circle(at, r, Color(0.2, 0.45, 0.22))
			for d in [Vector2(-0.4, -0.2), Vector2(0.35, -0.3), Vector2(0.0, 0.35)]:
				ci.draw_circle(at + d * r, r * 0.28, Color(0.85, 0.2, 0.3))
		"flower":
			ci.draw_line(at + Vector2(0, r), at, Color(0.3, 0.6, 0.3), maxf(1.0, r * 0.2))
			for i in 5:
				ci.draw_circle(at + Vector2(cos(i * TAU / 5.0), sin(i * TAU / 5.0)) * r * 0.45, r * 0.3, Color(0.95, 0.6, 0.8))
			ci.draw_circle(at, r * 0.25, Color(0.98, 0.85, 0.3))
		"stall":
			ci.draw_rect(Rect2(at - Vector2(r * 1.3, r * 0.6), Vector2(r * 2.6, r * 1.3)), Color(0.55, 0.38, 0.22))
			ci.draw_rect(Rect2(at - Vector2(r * 1.5, r * 1.1), Vector2(r * 3.0, r * 0.55)), Color(0.85, 0.3, 0.25))
		"bench":
			ci.draw_rect(Rect2(at - Vector2(r * 1.1, r * 0.35), Vector2(r * 2.2, r * 0.7)), Color(0.6, 0.45, 0.28))
		"bed":
			ci.draw_rect(Rect2(at - Vector2(r * 1.1, r * 0.6), Vector2(r * 2.2, r * 1.2)), Color(0.75, 0.78, 0.9))
			ci.draw_rect(Rect2(at - Vector2(r * 1.1, r * 0.6), Vector2(r * 0.6, r * 1.2)), Color(0.95, 0.95, 1.0))
		_:
			ci.draw_circle(at, r * 0.6, Color(0.8, 0.8, 0.8))


static func _ground_ring(ci: CanvasItem, at: Vector2, r: float, col: Color, thick: float) -> void:
	## A ring lying on the ground round `at` (an ellipse: the ground is seen from above and ahead).
	ci.draw_set_transform(at, 0.0, Vector2(1.0, 0.45))
	ci.draw_arc(Vector2.ZERO, r, 0.0, TAU, 32, col, thick, true)
	ci.draw_set_transform(Vector2.ZERO)


static func label(ci: CanvasItem, at: Vector2, text: String, size := 11, col := LABEL, width := -1.0) -> void:
	## Text with a dark edge, readable on any ground and under the night tint.
	var font := ThemeDB.fallback_font
	for d in [Vector2(-1, 0), Vector2(1, 0), Vector2(0, -1), Vector2(0, 1)]:
		ci.draw_string(font, at + d, text, HORIZONTAL_ALIGNMENT_LEFT, width, size, SHADOW)
	ci.draw_string(font, at, text, HORIZONTAL_ALIGNMENT_LEFT, width, size, col)
