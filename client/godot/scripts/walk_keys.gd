# Walking with the keys and the E key's list (walk-1), apart from the widgets: ctl_inhabitant.gd reads the keys and map_view.gd draws.
# The engine holds where the body stands. Between its ticks this moves the body on screen at the engine's own
# walking speed, for drawing only; the tile is sent as a `walk` intent and the engine's answer is the truth.
extends RefCounted

const Words := preload("res://scripts/inhabit_ui.gd")
const LiveClient := preload("res://scripts/live_client.gd")

const MAX_TILES_S := 12.0  # a fast local world (stub minds at 2 ticks a second) would otherwise fling the body
const SEND_S := 1.0        # while walking, the tile is sent at most this often; the engine takes WALK tiles a tick
const PULL_SEND_S := 0.15  # the clean view sends it this often: a walk lands at once (time-1a), so place/earshot stay crisp
const MAX_ITEMS := 9       # the E list is picked with the keys 1 to 9
const AFAR := ["seek", "avoid"]  # going to find someone, or keeping away: not for someone you are standing beside


static func speed(walk_per_tick: int, tps: float) -> float:
	## Tiles a second on screen: the engine's WALK tiles a tick at the world's pace, so the engine can always
	## follow what the screen showed.
	return minf(float(walk_per_tick) * tps, MAX_TILES_S)


static func live_speed(walk_per_tick: int, tps: float, pull_min := 1.0) -> float:
	## Tiles a second on screen in a live world: speed() at the pace the world keeps while you act, at least one
	## tick every `pull_min` seconds (the server's E3), so a slow world (0.1 tps) doesn't crawl at 0.8 tiles a second.
	var eff_tps := maxf(tps, 1.0 / pull_min) if pull_min > 0.0 else tps
	return minf(float(walk_per_tick) * eff_tps, MAX_TILES_S)


static func world_stride(welcome: Dictionary) -> float:
	## stride-1 (engine 99): real-clock tiles/s from `welcome.world.stride`, or 0.0 in a world without stride.
	var w = welcome.get("world", {})
	if w is Dictionary and typeof(w.get("stride")) in [TYPE_INT, TYPE_FLOAT]:
		return maxf(0.0, float(w["stride"]))
	return 0.0


static func walk_speed(walk_per_tick: int, tps: float, stride: float, clean: bool, clean_cap := 7.0) -> float:
	## Tiles a second to draw a held walk at: in a stride-1 world, never faster than `stride` (and capped at
	## `clean_cap` in the clean view or MAX_TILES_S in panels); elsewhere, live_speed / speed as before.
	if stride > 0.0:
		return minf(stride, clean_cap if clean else MAX_TILES_S)
	return minf(live_speed(walk_per_tick, tps), clean_cap) if clean else speed(walk_per_tick, tps)


static func step(pos: Vector2, dir: Vector2i, tiles: float, bounds: Array) -> Vector2:
	## `pos` moved `tiles` along `dir` (each of x and y is -1, 0 or 1). The engine counts tiles along x plus
	## tiles along y, so a diagonal splits the distance between them. Kept on the map (`bounds`: x0, y0, x1, y1).
	if dir == Vector2i.ZERO:
		return pos
	var each := tiles / float(absi(dir.x) + absi(dir.y))
	var out := pos + Vector2(dir) * each
	return Vector2(clampf(out.x, float(bounds[0]), float(bounds[2])), clampf(out.y, float(bounds[1]), float(bounds[3])))


static func span(places: Dictionary, bounds = null) -> Array:
	## The map's extent in tiles, [lo, hi]: the places' rectangles and, given the engine's `bounds` (x0, y0, x1, y1:
	## the tiles a body may stand on), the open ground around them too. The AI playtest walked north of the woods,
	## past the places' own box, and its body left the map's top edge; fitted to this, it never can.
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for p in places.values():
		var r = p["rect"]
		lo = lo.min(Vector2(r[0], r[1]))
		hi = hi.max(Vector2(r[0] + r[2], r[1] + r[3]))
	if bounds is Array and bounds.size() == 4:  # and a tile more all round, so a body on the last tile is drawn whole
		lo = lo.min(Vector2(float(bounds[0]) - 1.0, float(bounds[1]) - 1.0))
		hi = hi.max(Vector2(float(bounds[2]) + 2.0, float(bounds[3]) + 2.0))
	return [lo, hi]


static func origin(me: Vector2, lo: Vector2, hi: Vector2, k: float, col: Vector2, zoom: float, inset := 20.0) -> Vector2:
	## Where tile `lo` is drawn in the map's column (`col`, in pixels) at `k` pixels a tile. At zoom 1 the whole
	## map fits from the inset. Past 1 the map follows your body (`me`, in tiles), centred, and stops at the map's
	## edges (aipt2), so with `lo` and `hi` from span() a body on the map is always inside the column.
	var out := Vector2(inset, inset)
	if zoom <= 1.0:
		return out
	out = col / 2.0 - (me - lo) * k
	var world := (hi - lo) * k
	for i in 2:
		if world[i] + 2.0 * inset <= col[i]:
			out[i] = (col[i] - world[i]) / 2.0
		else:
			out[i] = clampf(out[i], col[i] - inset - world[i], inset)
	return out


static func stable(order: Array, ids: Array) -> Array:
	## `ids` in an order that doesn't jump: those already in `order` keep their order, and newcomers follow, in
	## the order given. The AI playtest clicked the wrong villager three times when a row or a list entry moved
	## under the pointer as people came and went; someone arriving now goes to the end.
	var out := order.filter(func(x): return ids.has(x))
	for x in ids:
		if not out.has(x):
			out.append(x)
	return out


static func slots(rows: Array, offered: Array, known: Array = []) -> Array:
	## The rows of the actions that name nobody, which never move: `rows` as they stand, or `known` (those the
	## engine lists, in its order) the first time, and after them any offered action that has no row yet. A row
	## is never dropped or moved: an action the server doesn't offer now keeps its row, greyed. In the relay AI
	## playtest "Buy food at the market" came in above "Go to the market" on arriving, and was pressed twice.
	var out := (known if rows.is_empty() else rows).duplicate()
	for a in offered:
		if not out.has(a):
			out.append(a)
	return out


static func held(order: Array, ids: Array, hold: bool) -> Array:
	## C1 (62's AI playtest: 2 of 7 asks reached the wrong villager, and a misclick gave 3 coin away): while the
	## pointer is on the list (`hold`), nothing in it moves or goes. What is no longer there keeps its place (the
	## caller greys it) and anything new goes to the end. Off the list it is `stable`: what left is dropped.
	if not hold:
		return stable(order, ids)
	var out := order.duplicate()
	for x in ids:
		if not out.has(x):
			out.append(x)
	return out


static func by_order(items: Array, order: Array) -> Array:
	## Menu items ({target, ...}) with those that name nobody first, then each person's in `order`, every person's
	## own items in the order they came.
	var out := items.filter(func(x): return int(x["target"]) < 0)
	for id in order:
		out += items.filter(func(x): return int(x["target"]) == int(id))
	return out


static func tile(pos: Vector2) -> Vector2i:
	return Vector2i(roundi(pos.x), roundi(pos.y))


static func stop_tile(pos: Vector2, start: Vector2i, tap_dir: Vector2i, bounds: Array) -> Vector2i:
	## Where a walk settles on key release: the nearest tile, or one step along `tap_dir` when a quick tap never
	## crossed half a tile, so short taps move one crisp tile instead of snapping backwards.
	var t := tile(pos)
	if t == start and tap_dir != Vector2i.ZERO and bounds.size() >= 4:
		return Vector2i(clampi(start.x + tap_dir.x, int(bounds[0]), int(bounds[2])),
				clampi(start.y + tap_dir.y, int(bounds[1]), int(bounds[3])))
	return t


static func nearest(drawn_at: Dictionary, me_id: int, at: Vector2, radius: float) -> int:
	## The villager drawn nearest the body on screen, within `radius`, or -1. Drawing only: the engine knows
	## who is at the place, not where in it they stand, and checks every act itself.
	var best := -1
	var best_d := radius
	for id in drawn_at:
		if int(id) == me_id:
			continue
		var d: float = at.distance_to(drawn_at[id])
		if d < best_d or (d == best_d and (best < 0 or int(id) < best)):
			best = int(id)
			best_d = d
	return best


static func track_tile(p: Dictionary, f: float):
	## reach-1: where a walker the server lists in `seen` is, `f` 600ths into the tick, along the tiles it is
	## seen on (`track`: [f, x, y] each), or null outside the span it is in sight for (`in`). Drawing only.
	var span: Array = p["in"]
	if f < float(span[0]) or f > float(span[1]) + 1.0:
		return null
	var a: Array = p["track"][0]
	for b in p["track"]:
		if float(b[0]) >= f:
			var w := 0.0 if b[0] == a[0] else (f - float(a[0])) / (float(b[0]) - float(a[0]))
			return Vector2(a[1], a[2]).lerp(Vector2(b[1], b[2]), clampf(w, 0.0, 1.0))
		a = b
	return Vector2(a[1], a[2])


static func items(v: Dictionary, target: int, names: Dictionary, can_hear: bool) -> Array:
	## things-1: then what can be done with a thing in reach or in your hands (each also carries `thing`).
	## The E list: what can be done with the villager in reach (talk, then whatever the server offers that names
	## them: for someone walking by in sight, calling out to them), then what the server offers that names nobody. Each {label, action, target}; "talk" is the client's
	## own (it puts the Talk box on them). The offer is the server's: nothing is added to it here.
	var present := Words.near(v)  # at the body's place, or in reach of it (reach-1)
	var out := []
	var menu := LiveClient.menu(v)
	if target >= 0:
		var who := str(names.get(target, "them"))
		if can_hear:
			out.append({"label": "Talk to %s" % who, "action": "talk", "target": target})
		for it in menu:
			if int(it["target"]) == target and Words.shown(it, present) and not it["action"] in AFAR:
				out.append({"label": Words.action_label(it["action"], who), "action": it["action"], "target": target})
	for it in Words.thing_items(v, names):  # things-1: what lies in reach or is in your hands
		if int(it["target"]) < 0 or int(it["target"]) == target:
			out.append(it)
	for it in menu:
		if int(it["target"]) < 0:
			out.append({"label": Words.action_label(it["action"], ""), "action": it["action"], "target": -1})
	return out.slice(0, MAX_ITEMS)
