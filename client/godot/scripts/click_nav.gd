# Lane 4 slice C: click-to-play in the clean view. A click on someone walks your body up to them and opens the
# conversation; on a thing, walks to it and does what it is for (ctl_inhabitant._act_on_thing: picks it up or uses
# it; your bed by night rests); on open ground, walks there. The walk goes out as the keys' own `walk` intents
# (ctl_inhabitant._walk_keys), one tile at a time, along x first and then y as the engine's route_pos walks; the
# engine holds the tile, and any key a player presses takes the body back.
# What can be clicked is what the map drew this frame (map_view.frame): the people and things the server sent.
# In a browser the first press of a session only gives the page the keys (and the sound leave to play).
# Lane 7 slice B: in a world whose goods have a stall, a click on the goods stall walks to the market and opens its
# page (stall_ui.gd), and the pointer over someone or something says what a click would do (hover_label).
# 2026-12-19: the notice board at the plaza (map_view.notice_board_rect, drawn while the view reads the chest) is
# clicked the same way and opens its page (notice_board.gd). There is no list to pick from: the click is the act.
# 2026-12-20, Stardew's grammar: Space is the click's twin for what is already in reach (nearby_target: work, a thing
# beside you, the stall's or the board's page, else whoever can hear you), and the pointer's pill always says the
# act a click does, from afar too ("Click to cut wood", "Click to walk & talk · Ari").
extends RefCounted

const VerbWords := preload("res://scripts/verb_words.gd")
const WorkUI := preload("res://scripts/work_ui.gd")

const BODY_W := 0.45   # half a person's width, in tiles: a click this near their feet's x is on them
const BODY_H := 1.05   # a person's height, in tiles, up from their feet
const THING_R := 0.55  # a click this many tiles from a thing is on it
const MAX_S := 40.0    # a click's walk gives up after this long (someone walked off faster than you)

var goal := {}         # {kind, id, tile} while walking, {} otherwise
var started := 0.0
var _web_focused := false


static func tile_at(pos: Vector2, frame: Dictionary) -> Vector2i:
	## The map tile under a screen point, as map_view drew this frame: (tile - lo) * k + origin, a whole number at
	## a tile's corner.
	var k := maxf(float(frame.get("k", 1.0)), 0.001)
	var t: Vector2 = (pos - (frame.get("origin", Vector2.ZERO) as Vector2)) / k + (frame.get("lo", Vector2.ZERO) as Vector2)
	return Vector2i(floori(t.x), floori(t.y))


static func pick(pos: Vector2, frame: Dictionary, me_id: int, hearers: Array, things: Array, stall_rect := Rect2(),
		sources: Array = [], board_rect := Rect2()) -> Dictionary:
	## What a click at `pos` is on: {"kind": "self"|"person"|"thing"|"source"|"goods_stall"|"notice_board"|"ground",
	## "id", "tile"}. A person is their body as drawn (feet up BODY_H tiles); of two under the click, the one in front
	## (lower on the screen), then one who can hear you, then the lower id. A thing or work source is within THING_R of
	## where it lies. The goods stall is `stall_rect` as drawn (map_view's frame.goods_stall; none in a world without
	## one), the notice board `board_rect` (frame.notice_board; none away from the plaza). Else ground.
	var k := maxf(float(frame.get("k", 1.0)), 0.001)
	var feet: Dictionary = frame.get("feet", {})
	var best := -1
	var best_key := []
	for id in feet:
		var f: Vector2 = feet[id]
		var body := Rect2(f - Vector2(BODY_W * k, BODY_H * k), Vector2(2.0 * BODY_W * k, (BODY_H + 0.15) * k))
		if not body.has_point(pos):
			continue
		var key := [-f.y, 0 if int(id) == me_id else 1, 0 if hearers.has(int(id)) else 1, int(id)]
		if best < 0 or key < best_key:
			best = int(id)
			best_key = key
	if best >= 0:
		return {"kind": "self" if best == me_id else "person", "id": best, "tile": tile_at(feet[best], frame)}
	var spots: Dictionary = frame.get("things", {})
	for t in things:
		var tid = t.get("id")
		if tid == null or not spots.has(tid):
			continue
		if (spots[tid] as Vector2).distance_to(pos) <= THING_R * k:
			return {"kind": "thing", "id": int(tid), "tile": Vector2i(int(t["pos"][0]), int(t["pos"][1]))}
	var src_spots: Dictionary = frame.get("sources", {})
	for s in sources:
		if not (s is Dictionary) or not s.has("id"):
			continue
		var sid := int(s["id"])
		if not src_spots.has(sid):
			continue
		if (src_spots[sid] as Vector2).distance_to(pos) <= THING_R * k:
			return {"kind": "source", "id": sid, "tile": Vector2i(int(s["pos"][0]), int(s["pos"][1]))}
	if stall_rect.size.x > 0.0 and stall_rect.has_point(pos):
		return {"kind": "goods_stall", "id": -1, "tile": tile_at(stall_rect.get_center(), frame)}
	if board_rect.size.x > 0.0 and board_rect.has_point(pos):
		return {"kind": "notice_board", "id": -1, "tile": tile_at(board_rect.get_center(), frame)}
	return {"kind": "ground", "id": -1, "tile": tile_at(pos, frame)}


static func hover_label(p: Dictionary, names: Dictionary, hearers: Array, hail: Array, things: Array,
		sources: Array = [], source_tbl: Dictionary = {}, work_at_ids: Array = [], role := "", working := -1) -> String:
	## What a click on what the pointer is over would do, for the pill beside it: talk to someone who can hear you,
	## call to someone walking by, walk up to anyone else and talk, pick up or use a thing, work a source (from afar
	## too: the click walks there and starts; `role` and `working`, your trade and the source your work holds, say
	## whether a full one is full to you, as the click does: work_ui.hover_label), trade at the goods stall, read the
	## notice board.
	var id := int(p.get("id", -1))
	match str(p.get("kind", "")):
		"person":
			var who := str(names.get(id, "them"))
			if hearers.has(id):
				return "Click to talk · %s" % who
			if hail.has(id):
				return "Click to call · %s" % who
			return "Click to walk & talk · %s" % who  # the click walks up to them, and the talk opens as you arrive
		"thing":
			var kind := ""
			for t in things:
				if t is Dictionary and t.get("id") != null and int(t["id"]) == id:
					kind = str(t.get("kind", ""))
			var name := str(VerbWords.THING_NAME.get(kind, kind.replace("_", " "))).trim_prefix("the ")
			var verb := "pick up" if VerbWords.THING_TAKE.has(kind) and not VerbWords.THING_USE.has(kind) else "use"
			if kind == "bed":
				verb = "rest"  # playtest P2-5: a click on your bed rests you (until morning, by night), not a vague "use"
			return "Click to %s · %s" % [verb, name.left(1).to_upper() + name.substr(1)] if name != "" else "Click to %s" % verb
		"source":
			for s in sources:
				if s is Dictionary and s.has("id") and int(s["id"]) == id:
					return WorkUI.hover_label(s, source_tbl, WorkUI.has_id(work_at_ids, id), role, id == working)
			return "Click to work"
		"goods_stall":
			return "Click to trade · Goods stall"
		"notice_board":
			return "Click to read · Notice board"
	return ""


static func nearby_target(v: Dictionary, hearers: Array, things: Array, sources: Array, work_ids: Array,
		has_stall: bool, has_board: bool) -> Dictionary:
	## Space, Stardew's action button (2026-12-20): the one best thing in reach to act on now, {kind, id} in pick's
	## kinds, or {} with nothing in reach. In order: a work source the server offers to work from here (`work_ids`:
	## view.offer.work_at, only ever in reach), never the one your body works already (view.work); a thing on the
	## ground in reach (its `reach`: within a tile) of `things`, those the caller has an act for; the goods stall's page
	## while the view holds its stock (`has_stall`: at the market); the notice board's while it reads the chest
	## (`has_board`: at the plaza); else whoever can hear you (`hearers`). Of several, the nearest to the view's `pos`
	## by its tiles (present and seen, for people), ties to the lower id.
	var me = _at(v.get("pos"))
	var busy := WorkUI.held_source(v)
	var spots := {}
	for s in sources:
		if s is Dictionary and typeof(s.get("id")) in [TYPE_INT, TYPE_FLOAT]:
			spots[int(s["id"])] = _at(s.get("pos"))
	var id := _nearest(work_ids.filter(func(x): return typeof(x) in [TYPE_INT, TYPE_FLOAT] and int(x) != busy), spots, me)
	if id >= 0:
		return {"kind": "source", "id": id}
	spots = {}
	for t in things:
		if t is Dictionary and typeof(t.get("id")) in [TYPE_INT, TYPE_FLOAT] and t.get("reach", false):
			spots[int(t["id"])] = _at(t.get("pos"))
	id = _nearest(spots.keys(), spots, me)
	if id >= 0:
		return {"kind": "thing", "id": id}
	if has_stall:
		return {"kind": "goods_stall", "id": -1}
	if has_board:
		return {"kind": "notice_board", "id": -1}
	spots = {}
	for q in v.get("present", []) + v.get("seen", []):
		if q is Dictionary and typeof(q.get("id")) in [TYPE_INT, TYPE_FLOAT] and not spots.has(int(q["id"])) and q.get("pos") is Array:
			spots[int(q["id"])] = _at(q["pos"])
	id = _nearest(hearers, spots, me)
	return {"kind": "person", "id": id} if id >= 0 else {}


static func _at(pos):
	## A tile as the view gives it ([x, y], JSON's floats too) as a Vector2, else null: where isn't known.
	if pos is Array and (pos as Array).size() >= 2 and typeof(pos[0]) in [TYPE_INT, TYPE_FLOAT] and typeof(pos[1]) in [TYPE_INT, TYPE_FLOAT]:
		return Vector2(float(pos[0]), float(pos[1]))
	return null


static func _nearest(ids: Array, spots: Dictionary, me) -> int:
	## Of `ids`, the one whose tile in `spots` is nearest `me` (one with no tile known, or no `me`, after all that have
	## one), ties to the lower id; -1 for none.
	var best := -1
	var best_d := INF
	for x in ids:
		var i := int(x)
		var at = spots.get(i)
		var d: float = (me as Vector2).distance_to(at) if me is Vector2 and at is Vector2 else INF
		if best < 0 or d < best_d or (d == best_d and i < best):
			best = i
			best_d = d
	return best


static func dir(from: Vector2i, to: Vector2i) -> Vector2i:
	## One step of the way from `from` to `to`: along x first, then y (the engine's route_pos walks so).
	if from.x != to.x:
		return Vector2i(signi(to.x - from.x), 0)
	if from.y != to.y:
		return Vector2i(0, signi(to.y - from.y))
	return Vector2i.ZERO


func set_goal(p: Dictionary, now := -1.0) -> void:
	## Walk toward what `pick` found; the self is no goal.
	if p.is_empty() or str(p.get("kind", "")) == "self":
		cancel()
		return
	goal = p.duplicate()
	started = now if now >= 0.0 else Time.get_ticks_msec() / 1000.0
	if str(goal["kind"]) == "ground":
		print("nav: to %d,%d" % [int(goal["tile"].x), int(goal["tile"].y)])
	elif str(goal["kind"]) == "goods_stall":
		print("nav: to the goods stall")
	elif str(goal["kind"]) == "notice_board":
		print("nav: to the notice board")
	else:
		print("nav: to %d" % int(goal["id"]))


func active() -> bool:
	return not goal.is_empty()


func cancel() -> void:
	goal = {}


func follow(spots: Dictionary) -> void:
	## Someone walked on: their goal tile is where the view has them now (`spots`: id -> tile).
	if str(goal.get("kind", "")) == "person" and spots.has(int(goal["id"])):
		var at: Vector2 = spots[int(goal["id"])]
		goal["tile"] = Vector2i(roundi(at.x), roundi(at.y))


func step_dir(me_tile: Vector2i) -> Vector2i:
	## Which way to walk now: toward the goal tile, or a tile short of a person or a thing (you stand beside them).
	if goal.is_empty():
		return Vector2i.ZERO
	var to: Vector2i = goal["tile"]
	if str(goal["kind"]) != "ground" and absi(to.x - me_tile.x) + absi(to.y - me_tile.y) <= 1:
		return Vector2i.ZERO
	return dir(me_tile, to)


func arrived(me_tile: Vector2i, hearers: Array, things: Array, at_market := false, at_board := false) -> Dictionary:
	## The goal, once reached ({} before): a person beside you or who can hear you, a thing in reach or beside
	## you, the goods stall once you stand at the market (or beside it), the notice board once the view reads the
	## chest (`at_board`: at the plaza) or beside it, the ground's own tile. Long walks give up after MAX_S, as
	## {"kind": "lost"}.
	if goal.is_empty():
		return {}
	var to: Vector2i = goal["tile"]
	var near := absi(to.x - me_tile.x) + absi(to.y - me_tile.y)
	match str(goal["kind"]):
		"person":
			if hearers.has(int(goal["id"])) and near <= 2 or near <= 1:
				return goal.duplicate()
		"thing":
			for t in things:
				if t.get("id") != null and int(t["id"]) == int(goal["id"]) and t.get("reach", false):
					return goal.duplicate()
			if near <= 1:
				return goal.duplicate()
		"source":
			if near <= 1:
				return goal.duplicate()
		"goods_stall":
			if at_market or near <= 1:
				return goal.duplicate()
		"notice_board":
			if at_board or near <= 1:
				return goal.duplicate()
		_:
			if near == 0:
				return goal.duplicate()
	if Time.get_ticks_msec() / 1000.0 - started > MAX_S:
		return {"kind": "lost", "id": int(goal.get("id", -1)), "tile": to}
	return {}


func consume_web_focus(is_web: bool) -> bool:
	## In a browser the first press of a session gives the page the keys and the sound; it walks nowhere. True
	## for that press (swallow it), false for every other press and anywhere but a browser.
	if not is_web or _web_focused:
		return false
	_web_focused = true
	return true


func mark_web_focused() -> void:
	## The page already has the keys and a gesture (the opening vignette was put away, by a key or its button): no
	## later press is swallowed. A no-op in effect on the desktop, where consume_web_focus(false) never swallows.
	_web_focused = true
