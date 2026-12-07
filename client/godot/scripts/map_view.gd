# The map, drawn each frame under the panels: the whole village for playback and god mode, and for an inhabitant
# only what the server sent that villager (its place, the people there and in sight, things, words over their
# speakers, the E list). Interpolation between ticks is for drawing only. Nothing drawn here is sent to the engine.
# It reads the controllers' state and writes back two things as it draws: where each place is on screen
# (map_rects, for clicks) and, for an inhabitant, whom E and T reach.
extends Node2D

const Ctl := preload("res://scripts/ctl.gd")
const Playback := preload("res://scripts/ctl_playback.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const WorldModel := preload("res://scripts/world_model.gd")
const LiveClient := preload("res://scripts/live_client.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Art := preload("res://scripts/art.gd")
const Keys := preload("res://scripts/walk_keys.gd")
const Game := preload("res://scripts/game_rules.gd")
const COLORS := {"sleep": Color(0.35, 0.35, 0.5), "home": Color(0.6, 0.6, 0.7), "work": Color(0.85, 0.6, 0.2),
		"shop": Color(0.3, 0.7, 0.4), "socialize": Color(0.8, 0.4, 0.7), "rest": Color(0.5, 0.7, 0.9),
		"explore": Color(0.9, 0.9, 0.5)}  # sim.py ACTIVITIES plus sleep; anything newer is drawn white
const CROWD_MAX := 12        # polish: at most this many people drawn at your place; the rest are "+N more here"
const BUBBLE_S := 6.0       # a bubble shows this long, then fades; the line stays in "Said near you"

var model: WorldModel
var client: LiveClient = null
var ui := {}                # main.gd's widgets by name
var ctl: Ctl                # the controller in charge: the tick to show
var playback: Playback = null  # recorded mode: the place picked, and where a click lands
var player: Inhabitant = null  # inhabitant mode: what the player's body knows and holds
var drawn_at := {}          # inhabitant: id -> where that villager was drawn this frame (for bubbles)


func _ready() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST  # pixel art stays crisp when scaled (V-pass)


func _draw() -> void:
	if client and client.scope == "inhabitant":
		if player.game:
			_draw_game()
		else:
			_draw_inhabitant()
		return
	if model == null or model.places.is_empty():
		return
	var size := get_viewport_rect().size
	var map_rects: Dictionary = playback.map_rects if playback != null else {}  # for the clicks of recorded mode
	var picked: String = playback.picked if playback != null else ""
	if ui.has("picked"):
		size.x -= Playback.PICKED_W
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for p in model.places.values():
		var r = p["rect"]
		lo = lo.min(Vector2(r[0], r[1]))
		hi = hi.max(Vector2(r[0] + r[2], r[1] + r[3]))
	var k := minf((size.x - 40) / (hi.x - lo.x), (size.y - 100) / (hi.y - lo.y))
	var origin := (size - Vector2(0, 60) - (hi - lo) * k) / 2.0  # centred above the bar
	var to_screen := func(v: Vector2) -> Vector2: return (v - lo) * k + origin
	_draw_ground(model.places, to_screen, lo, hi, k)
	for name in model.places:
		var r = model.places[name]["rect"]
		var rect := Rect2(to_screen.call(Vector2(r[0], r[1])), Vector2(r[2], r[3]) * k)
		if not Art.place(self, name, rect, _tile_px(k)):
			draw_rect(rect, Color(0.25, 0.3, 0.25) if name.begins_with("home") else Color(0.3, 0.35, 0.45))
		if not name.begins_with("home"):
			Art.label(self, rect.position + Vector2(2, 12), name, 10)
	var t := ctl.tick_shown()
	for name in model.places:
		var r = model.places[name]["rect"]
		map_rects[name] = Rect2(to_screen.call(Vector2(r[0], r[1])), Vector2(r[2], r[3]) * k)
	if map_rects.has(picked):
		draw_rect(map_rects[picked].grow(2), Color(1, 0.9, 0.4), false, 2.0)
	var vpx := maxf(k * 1.6, 9.0)
	for a in model.agents:
		var aid := int(a["id"])
		var spot: Vector2 = to_screen.call(model.display_position(aid, t) + Vector2(0.5, 0.5))  # space-1: its own tile
		var st = model.state_at(aid, int(t))
		Art.villager(self, spot, str(a.get("role", "")), vpx, false, st[3] == "sleep")


func _tile_px(k: float) -> float:
	return maxf(k * 2.5, 8.0)  # one 16 px ground tile covers 2.5 m


func _draw_ground(places: Dictionary, to_screen: Callable, lo: Vector2, hi: Vector2, k: float, tile_px := -1.0,
		clip := Rect2()) -> void:
	## Grass under the whole map, and dirt paths from the plaza to every place (drawing only). `clip`: the part
	## of the screen to fill, for a close-up that shows a corner of the map.
	var pad := Vector2(4, 4)
	Art.ground(self, Rect2(to_screen.call(lo - pad), (hi - lo + pad * 2) * k), tile_px if tile_px > 0.0 else _tile_px(k), clip)
	if not places.has("plaza"):
		return
	var hub: Vector2 = to_screen.call(Vector2(places["plaza"]["anchor"][0], places["plaza"]["anchor"][1]))
	for name in places:
		if name != "plaza" and not name.begins_with("home"):  # homes sit on the grass: their paths were a web
			var a = places[name]["anchor"]
			Art.path(self, hub, to_screen.call(Vector2(a[0], a[1])), maxf(k * 1.2, 3.0))


func _draw_inhabitant() -> void:
	## Only what the server sent this villager: the map, itself and the people at its place.
	if client.places.is_empty() or client.view.is_empty():
		return
	var size := get_viewport_rect().size
	if ui.has("picked"):
		size.x -= Playback.PICKED_W
	# hold-2 (the AI playtest's body left the map's top edge north of the woods): the map is fitted to every tile
	# a body may stand on, the open ground around the places included, so your body is always on screen
	var ext: Array = Keys.span(client.places, client.welcome.get("verbs", {}).get("act", {}).get("to"))
	var lo: Vector2 = ext[0]
	var hi: Vector2 = ext[1]
	var k0 := minf((player.map_w - 40.0) / (hi.x - lo.x), (size.y - 60) / (hi.y - lo.y))  # the whole map fits at zoom 1
	var k := k0 * player.zoom
	# V4: past zoom 1 the map follows you, centred in its column. Polish (aipt2: "the map is cropped at the
	# left"): the camera stops at the map's edges, so near an edge its border shows whole.
	var origin: Vector2 = Keys.origin(player.me_tiles(), lo, hi, k, Vector2(player.map_w, size.y - 30), player.zoom)
	var font := ThemeDB.fallback_font
	var kin_homes := {}
	for m in client.view.get("kin", []):
		kin_homes[str(m["home"])] = true
	var going := ""  # where the plan's walk, or the walk under way, is headed
	if not player.plan_q.is_empty() and player.plan_q[0]["action"] == "go_to":
		going = str(player.plan_q[0]["place"])
	elif client.view.get("route") != null:
		going = str(client.view["route"]["to"])
	var map_rects := {}  # where each place is drawn, for the player's clicks
	player.map_rects = map_rects
	var tags := []  # [label, rect]: drawn last, over the people (P-pass)
	var to_screen := func(p: Vector2) -> Vector2: return (p - lo) * k + origin
	_draw_ground(client.places, to_screen, lo, hi, k)
	for name in client.places:
		var r = client.places[name]["rect"]
		var rect := Rect2((Vector2(r[0], r[1]) - lo) * k + origin, Vector2(r[2], r[3]) * k)
		map_rects[name] = rect.grow(2)
		if not Art.place(self, name, rect, _tile_px(k)):
			draw_rect(rect, Color(0.25, 0.3, 0.25) if name.begins_with("home") else Color(0.3, 0.35, 0.45))
		if name == going:
			draw_rect(rect, Color(0.5, 0.85, 0.6), false, 2.0)
		var mine: bool = name == str(client.me.get("home", ""))
		if mine or name == str(client.view.get("place")):
			draw_rect(rect, Color(0.95, 0.85, 0.4), false, 2.0)
		# Only the homes that are yours to know get a label (yours, your family's): at 100 villagers the
		# others' labels overlap into noise. Public places keep their names.
		var label: String = "your home" if mine else ("family" if kin_homes.has(name) else ("" if name.begins_with("home") else name.replace("_", " ")))
		if label != "":
			tags.append([label, rect])
	var v: Dictionary = client.view
	var at := (player.me_tiles() + Vector2(0.5, 0.5) - lo) * k + origin  # a whole coordinate is a tile's centre
	var px := maxf(k * 2.2, 12.0)
	for t in v.get("things", []):  # things-1: each thing on its tile, under the people; a ring on one in reach
		var tat: Vector2 = (Vector2(t["pos"][0], t["pos"][1]) + Vector2(0.5, 0.5) - lo) * k + origin
		Art.thing(self, tat, str(t["kind"]), px, bool(t.get("reach", false)), bool(t.get("yours", false)))
	var here: Rect2 = map_rects.get(str(v.get("place")), Rect2(at - Vector2(px, px), Vector2(px, px) * 2)).grow(-2)
	var seen := _map_view().grow(-px)
	# Zoomed in, a big place runs off the column: spread the people over what shows. Not where the keys walk
	# the body (walk-1): there each one keeps a steady spot in the place, so you can walk up to them.
	if here.intersects(seen) and not player.can_walk():  # an older engine: no tiles, so people spread over what shows
		here = here.intersection(seen)
	drawn_at = {}
	# Polish (aipt2: "the villagers cluster so I can't tell who is who"): a crowd draws at most CROWD_MAX people,
	# whoever you're talking with and whoever is speaking first, then family, then by id; the rest are a "+N" tag.
	var talking := -1
	if ui.has("talk_who"):
		talking = player.talk_to
	var now := Time.get_ticks_msec() / 1000.0
	var speaking := {}
	for b in player.bubbles:
		if now - b["born"] < BUBBLE_S:
			speaking[int(b["who"])] = true
	var crowd: Array = v["present"].duplicate()
	crowd.sort_custom(func(x, y): return [int(x["id"]) != talking, not speaking.has(int(x["id"])), not x["kin"], int(x["id"])] \
			< [int(y["id"]) != talking, not speaking.has(int(y["id"])), not y["kin"], int(y["id"])])
	var extra := maxi(0, crowd.size() - CROWD_MAX)
	var tiles: bool = v.has("seen")  # space-1: the engine says which tile each one stands on
	var shared := {}  # tile -> how many are drawn on it: two on one tile fan out, for drawing only
	for p in crowd.slice(0, CROWD_MAX):
		var spot := Art.spot_in(here, int(p["id"]), px * 0.85)
		if tiles:
			var tile := Vector2(p["pos"][0], p["pos"][1])
			spot = (tile + Vector2(0.5, 0.5) - lo) * k + origin + Vector2(px * 0.3, 0) * int(shared.get(tile, 0))
			shared[tile] = int(shared.get(tile, 0)) + 1
		drawn_at[int(p["id"])] = spot - Vector2(0, px * 0.85)
		Art.villager(self, spot, str(p.get("role", "")), px * 0.85, false, bool(p.get("asleep", false)))
	# Those in sight across open ground (space-1): drawn where the engine says. reach-1: a walker is drawn along
	# the tiles the server says it is seen on, for as long as it is in sight this tick, and no longer. One in
	# reach, or one walking by that can be called to, can be picked with E and T like someone here; the rest
	# get no ring and no name.
	var f := (client.display_tick() - float(v["tick"])) * 600.0
	var hail := player.hailable()
	var stopped := Words.waiting(v, player.halts)  # those who stopped for you and stand out of reach: named on the map
	for p in v.get("seen", []):
		var tile = Vector2(p["pos"][0], p["pos"][1])
		if p.has("track"):
			tile = Keys.track_tile(p, f)
			if tile == null:
				continue  # not in sight yet, or already past
		elif p.get("route") != null and client.places.has(str(p["route"]["to"])):  # an engine before reach-1
			var an = client.places[str(p["route"]["to"])]["anchor"]
			tile = WorldModel.route_pos(p["route"], Vector2i(int(an[0]), int(an[1])), int(client.welcome["world"]["map"]["walk"]), client.display_tick() - 1.0)  # one tick behind its route, as Sim.pos
		var spot: Vector2 = (tile + Vector2(0.5, 0.5) - lo) * k + origin
		if p.get("reach", false) or hail.has(int(p["id"])) or stopped.has(int(p["id"])):
			drawn_at[int(p["id"])] = spot - Vector2(0, px * 0.85)
		Art.villager(self, spot, str(p.get("role", "")), px * 0.85, false, bool(p.get("asleep", false)))
	if extra > 0:
		tags.append(["+%d more here" % extra, Rect2(here.position + Vector2(0, here.size.y + 22), Vector2(here.size.x, 0))])
	if drawn_at.has(talking):  # the one you're talking with, named over their head
		var who: String = str(player.names.get(talking, ""))
		if who != "":
			tags.append([who, Rect2(drawn_at[talking] - Vector2(0, 4), Vector2.ZERO)])
	Art.villager(self, at, str(client.me.get("role", "")), px, true, bool(v["asleep"]))
	var reach: int = Keys.nearest(drawn_at, int(client.me["id"]), at - Vector2(0, px * 0.85), px * 3.5) if player.can_walk() else -1
	player.reach = reach  # whom E and T reach: the player's keys read it
	if reach >= 0:  # who E and T reach: a ring at their feet and their name
		draw_arc(drawn_at[reach] + Vector2(0, px * 0.85), px * 0.55, 0.0, TAU, 28, Color(0.55, 0.9, 1.0, 0.95), 2.0)
		if reach != talking:  # someone walking by, too far for a line: T calls out, and they stop and wait
			tags.append([str(player.names.get(reach, "")) + ("  (T: call out)" if hail.has(reach) and not player.hearers().has(reach) else
					("  waits for you" if stopped.has(reach) else "")),
					Rect2(drawn_at[reach] - Vector2(0, 4), Vector2.ZERO)])
	for id in stopped:
		if drawn_at.has(id) and id != talking:  # found at a glance: a ring of their own and what they are doing
			draw_arc(drawn_at[id] + Vector2(0, px * 0.85), px * 0.55, 0.0, TAU, 28, Color(0.55, 0.9, 1.0, 0.95), 2.0)
			if id != reach:
				tags.append(["%s waits for you" % str(player.names.get(id, "Someone")), Rect2(drawn_at[id] - Vector2(0, 4), Vector2.ZERO)])
	drawn_at[int(client.me["id"])] = at - Vector2(0, px * 1.1)
	# The body says "you" over its marker, so it is never taken for the ringed villager E and T would reach
	# (the dry run's tester did), and the home says "your home".
	tags.append(["you", Rect2(at - Vector2(0, px * 1.25), Vector2.ZERO)])
	var night := night_shade(fmod(client.display_tick(), float(client.ticks_per_day())) * 24.0 / client.ticks_per_day())
	if night > 0.0:  # day and night (V-pass, left from #76): over the ground and people, under every word
		draw_rect(_map_view(), Color(0.04, 0.06, 0.2, night))
	_draw_tags(tags)
	_draw_bubbles()
	_draw_e_list()
	# The map's column ends at map_w: cover what a zoomed map draws beyond it, under the panels, and its foot.
	draw_rect(Rect2(player.map_w, 0, size.x - player.map_w, size.y), RenderingServer.get_default_clear_color())
	draw_rect(Rect2(0, size.y - 30, player.map_w, 30), RenderingServer.get_default_clear_color())
	Art.label(self, Vector2(12, size.y - 10), "WASD: walk   E: do   T: talk   wheel: zoom"
			if player.can_walk() else "Click a place to walk there; scroll to zoom.", 14, Color(0.75, 0.82, 0.95))


func _draw_game() -> void:
	## The clean view (joon 2026-12-07): the map fills the screen, centred on your body and drawn close up, a
	## little further each way than a body sees (worldmap.SEE). Only what the server sent this villager is on it:
	## the people at its place and in sight, each on the engine's tile. Past what it can see the map dims. The
	## nearest one who can hear you is ringed and named: a typed line goes to them unless it names someone else.
	if client.places.is_empty() or client.view.is_empty():
		return
	var size := get_viewport_rect().size
	var screen := Rect2(Vector2.ZERO, size)
	var v: Dictionary = client.view
	var ext: Array = Keys.span(client.places, client.welcome.get("verbs", {}).get("act", {}).get("to"))
	var lo: Vector2 = ext[0]
	var hi: Vector2 = ext[1]
	var k := size.y / Game.VIEW_TILES * player.zoom  # pixels a tile
	var me := player.me_tiles()
	var origin: Vector2 = Keys.origin(me + Vector2(0.5, 0.5), lo, hi, k, size, 2.0, 0.0)  # follows you; stops at the map's edges
	var to_screen := func(p: Vector2) -> Vector2: return (p - lo) * k + origin
	var font := ThemeDB.fallback_font
	_draw_ground(client.places, to_screen, lo, hi, k, k, screen)
	var kin_homes := {}
	for m in client.view.get("kin", []):
		kin_homes[str(m["home"])] = true
	var tags := []  # [label, rect]: drawn last, over the people
	for name in client.places:
		var r = client.places[name]["rect"]
		var rect := Rect2(to_screen.call(Vector2(r[0], r[1])), Vector2(r[2], r[3]) * k)
		if not rect.grow(k).intersects(screen):
			continue
		if not Art.place(self, name, rect, k, screen):
			draw_rect(rect, Color(0.25, 0.3, 0.25) if name.begins_with("home") else Color(0.3, 0.35, 0.45))
		var mine: bool = name == str(client.me.get("home", ""))
		var label: String = "your home" if mine else ("family" if kin_homes.has(name) else ("" if name.begins_with("home") else name.replace("_", " ")))
		if label != "":
			tags.append([label, rect])
	var px := k * 0.9  # a villager stands about a tile tall, so two on neighbouring tiles stand apart
	var at: Vector2 = to_screen.call(me + Vector2(0.5, 0.5))  # a whole coordinate is a tile's centre
	for t in v.get("things", []):
		Art.thing(self, to_screen.call(Vector2(t["pos"][0], t["pos"][1]) + Vector2(0.5, 0.5)), str(t["kind"]), px * 1.4,
				bool(t.get("reach", false)), bool(t.get("yours", false)))
	drawn_at = {}
	var feet := {}    # id -> where they stand on screen
	var named := []   # those near enough to be named over their heads
	var shared := {}  # tile -> how many are drawn on it: two on one tile fan out, for drawing only
	for p in v["present"]:
		var tile := Vector2(p["pos"][0], p["pos"][1])
		var spot: Vector2 = to_screen.call(tile + Vector2(0.5, 0.5)) + Vector2(px * 0.35, 0) * int(shared.get(tile, 0))
		shared[tile] = int(shared.get(tile, 0)) + 1
		feet[int(p["id"])] = spot
		drawn_at[int(p["id"])] = spot - Vector2(0, px * 0.92)
		Art.villager(self, spot, str(p.get("role", "")), px, false, bool(p.get("asleep", false)))
		if tile.distance_to(me) <= Game.NAME_TILES:
			named.append(int(p["id"]))
	# Those in sight across open ground, as _draw_inhabitant draws them: a walker along the tiles the server says
	# it is seen on, for as long as it is in sight this tick.
	var f := (client.display_tick() - float(v["tick"])) * 600.0
	var hail := player.hailable()
	var stopped := Words.waiting(v, player.halts)
	for p in v.get("seen", []):
		var tile = Vector2(p["pos"][0], p["pos"][1])
		if p.has("track"):
			tile = Keys.track_tile(p, f)
			if tile == null:
				continue  # not in sight yet, or already past
		var spot: Vector2 = to_screen.call(tile + Vector2(0.5, 0.5))
		feet[int(p["id"])] = spot
		drawn_at[int(p["id"])] = spot - Vector2(0, px * 0.92)
		Art.villager(self, spot, str(p.get("role", "")), px, false, bool(p.get("asleep", false)))
		if p.get("reach", false) or hail.has(int(p["id"])) or stopped.has(int(p["id"])):
			named.append(int(p["id"]))
	Art.villager(self, at, str(client.me.get("role", "")), px * 1.05, true, bool(v["asleep"]))
	drawn_at[int(client.me["id"])] = at - Vector2(0, px * 1.15)
	# Past what your body can see the map dims; then the night, over the ground and the people, under every word.
	_draw_fog(at, Game.clear_tiles(v, client.places, me) * k, 1.5 * k, 0.45, size)
	var night := night_shade(fmod(client.display_tick(), float(client.ticks_per_day())) * 24.0 / client.ticks_per_day())
	if night > 0.0:
		draw_rect(screen, Color(0.04, 0.06, 0.2, night))
	# Whom Enter's line would go to: ringed at their feet and named in a tag. Everyone else near you has a name.
	var to: int = int(player.aim_now.get("to", -1)) if player.chat_open else player.near_to
	for id in named:
		if id != to and drawn_at.has(id):
			var nm := str(player.names.get(id, "")).split(" ")[0]  # the first name: what you would call them by
			var extra := "  (walking by)" if hail.has(id) and not player.hearers().has(id) else ("  waits for you" if stopped.has(id) else "")
			var w := font.get_string_size(nm + extra, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x
			Art.label(self, drawn_at[id] + Vector2(-w / 2.0, -4), nm + extra, 13, Color(1, 0.97, 0.88, 0.92))
	if feet.has(to):
		draw_arc(feet[to], px * 0.42, 0.0, TAU, 28, Color(0.55, 0.9, 1.0, 0.95), 2.0)
		tags.append([str(player.names.get(to, "")), Rect2(drawn_at[to] - Vector2(0, 4), Vector2.ZERO)])
	_draw_tags(tags)
	_draw_bubbles()
	_draw_e_list()
	# The status line, top left; whoever waits on your yes or no, top centre; the keys, bottom left.
	var y := 26.0 if str(ui["status"].text) == "" else 52.0
	for line in Game.status(v, client.me, client.ticks_per_day()):
		Art.label(self, Vector2(14, y), line, 16)
		y += 23.0
	var need := Words.needs(v)
	if need != "":
		Art.label(self, Vector2(14, y), need, 15, Color(0.94, 0.75, 0.38))
	var ask := Game.ask_prompt(v)
	if not ask.is_empty():
		_draw_tags([[ask["text"], Rect2(Vector2(size.x / 2.0, 64), Vector2.ZERO)]], Color(0.94, 0.75, 0.38))
	if not player.chat_open:
		var kept := str(ui["talk_line"].text).strip_edges() != ""
		Art.label(self, Vector2(14, size.y - 12), "Enter: your line is kept" if kept else "Enter: talk    WASD: walk    E: use",
				13, Color(0.8, 0.86, 0.95, 0.8))


func _draw_fog(centre: Vector2, clear: float, fade: float, alpha: float, size: Vector2) -> void:
	## The map in full light to `clear` pixels from `centre`, dimming to `alpha` over the next `fade` and beyond.
	var far := size.length() + clear + fade  # past every corner of the screen
	var c0 := Color(0.03, 0.04, 0.08, 0.0)
	var c1 := Color(0.03, 0.04, 0.08, alpha)
	const N := 48
	for i in N:
		var d0 := Vector2.from_angle(TAU * i / N)
		var d1 := Vector2.from_angle(TAU * (i + 1) / N)
		draw_polygon(PackedVector2Array([centre + d0 * clear, centre + d1 * clear, centre + d1 * (clear + fade), centre + d0 * (clear + fade)]),
				PackedColorArray([c0, c0, c1, c1]))
		draw_polygon(PackedVector2Array([centre + d0 * (clear + fade), centre + d1 * (clear + fade), centre + d1 * far, centre + d0 * far]),
				PackedColorArray([c1, c1, c1, c1]))


func _draw_e_list() -> void:
	## The E list beside your body: what the server offers here, one key each.
	if player.e_items.is_empty():
		return
	var font := ThemeDB.fallback_font
	var fs := 15
	var head := "With %s" % str(player.names.get(player.reach, "")) if player.reach >= 0 and int(player.e_items[0]["target"]) == player.reach else "Here"
	var w := font.get_string_size(head, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	for i in player.e_items.size():
		w = maxf(w, font.get_string_size("%d  %s" % [i + 1, player.e_items[i]["label"]], HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x)
	# Docked at the foot of the map's column, so it never covers you or whoever you're with.
	var view := _map_view()
	var box := Rect2(Vector2(6, 0), Vector2(minf(w + 20, player.map_w - 12.0), (player.e_items.size() + 1) * (fs + 6) + 10))
	box.position.y = maxf(4.0, view.end.y - box.size.y - 4.0)
	if player.game:  # the chat has the lower left: the list sits at the lower right
		box.position = view.end - box.size - Vector2(12, 12)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.08, 0.09, 0.13, 0.94)
	sb.border_color = Color(0.55, 0.9, 1.0, 0.9)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(5)
	draw_style_box(sb, box)
	draw_string(font, box.position + Vector2(10, fs + 4), head, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(0.65, 0.75, 0.9))
	for i in player.e_items.size():
		draw_string(font, box.position + Vector2(10, (i + 2) * (fs + 6) + 2), "%d  %s" % [i + 1, player.e_items[i]["label"]],
				HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(1, 0.97, 0.88))


static func night_shade(hour: float) -> float:
	## How dark the map is at this hour, 0 by day to 0.42 at night, with an hour and a half of dusk and dawn.
	## The names on the map and the speech bubbles are drawn over it, so the dark never hides a word (Steering
	## 2026-11-16 08:53Z: the tint must never hurt readability).
	const DARK := 0.42
	if hour >= 7.0 and hour <= 19.0:
		return 0.0
	if hour > 19.0 and hour < 20.5:
		return DARK * (hour - 19.0) / 1.5
	if hour > 5.5 and hour < 7.0:
		return DARK * (7.0 - hour) / 1.5
	return DARK


func _draw_tags(tags: Array, colour := Color(1, 0.97, 0.88)) -> void:
	## P-pass (aipt2: "label map places in full"): a place's name in full on a dark tag over its top edge, kept
	## inside the map's column, never cut to the place's width or hidden under the crowd.
	var font := ThemeDB.fallback_font
	var fs := 15
	var view := _map_view()
	for t in tags:
		var rect: Rect2 = t[1]
		if not view.intersects(rect):
			continue
		var tw := font.get_string_size(t[0], HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		var box := Rect2(Vector2(rect.get_center().x - tw / 2.0 - 5, rect.position.y - fs - 6), Vector2(tw + 10, fs + 6))
		box.position.x = clampf(box.position.x, 2.0, player.map_w - box.size.x - 2.0)
		box.position.y = clampf(box.position.y, 2.0, view.end.y - box.size.y - 2.0)
		var sb := StyleBoxFlat.new()
		sb.bg_color = Color(0.1, 0.1, 0.14, 0.78)
		sb.set_corner_radius_all(4)
		draw_style_box(sb, box)
		draw_string(font, box.position + Vector2(5, fs + 1), t[0], HORIZONTAL_ALIGNMENT_LEFT, -1, fs, colour)


func _map_view() -> Rect2:
	if player.game:
		return get_viewport_rect()  # the clean view: the map is the screen
	return Rect2(0, 0, player.map_w, get_viewport_rect().size.y - 30)  # the map's column above its hint line


func _draw_bubbles() -> void:
	## V3: each line over its speaker for BUBBLE_S seconds, fading out; a line to you is warm yellow.
	var now := Time.get_ticks_msec() / 1000.0
	player.bubbles = player.bubbles.filter(func(b): return now - b["born"] < float(b.get("life", BUBBLE_S)))
	var font := ThemeDB.fallback_font
	var fs := 15 if player.game else 13
	var wide := 300.0 if player.game else 200.0
	# At most 4 at once, so a busy plaza stays readable: lines to you first, then yours, then the newest.
	var seen := _map_view()
	# Only over a speaker drawn inside the map's column (review of #76): the line is in "Said near you" anyway.
	var shown := player.bubbles.filter(func(b): return now >= b["born"] and drawn_at.has(b["who"]) and seen.has_point(drawn_at[b["who"]]))
	shown.sort_custom(func(x, y): return [int(x["to_me"]), int(x["mine"]), x["born"]] > [int(y["to_me"]), int(y["mine"]), y["born"]])
	var placed := []
	for b in shown:  # P-pass (aipt2): a warm ring on whoever is talking to you, so you can find them in a crowd
		if b["to_me"]:
			var a := clampf((float(b.get("life", BUBBLE_S)) - (now - b["born"])) / 1.0, 0.0, 1.0)
			draw_arc(drawn_at[b["who"]] + Vector2(0, 10), 13.0, 0.0, TAU, 28, Color(1.0, 0.82, 0.3, a), 2.5)
	for b in shown.slice(0, 4):
		var age: float = now - b["born"]
		var alpha := clampf((float(b.get("life", BUBBLE_S)) - age) / 1.0, 0.0, 1.0)
		var text: String = b["text"]
		if text.length() > 90 and not player.game:  # the clean view shows a line whole: it is where talk is read
			text = text.substr(0, 88) + "\u2026"
		var w := minf(font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x, wide)
		var lines := font.get_multiline_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, w, fs)
		var lift := 22.0 if player.game else 0.0  # the clean view names people over their heads: the words go above the name
		var box := Rect2(drawn_at[b["who"]] - Vector2(w / 2.0 + 6, lines.y + 14 + lift), Vector2(w + 12, lines.y + 8))
		box.position.x = clampf(box.position.x, 4.0, player.map_w - box.size.x - 4.0)
		var y0 := box.position.y
		for other in placed:  # stack upward past any bubble already drawn, never over it
			if box.grow(2).intersects(other):
				box.position.y = other.position.y - box.size.y - 4
		placed.append(box)
		var stacked := box.position.y != y0  # a stacked bubble's tail would cross the ones below it
		var fill := Color(1.0, 0.93, 0.62, 0.95 * alpha) if b["to_me"] else (Color(0.86, 0.93, 1.0, 0.95 * alpha) if b["mine"] else Color(1, 1, 1, 0.95 * alpha))
		var tip: Vector2 = drawn_at[b["who"]] - Vector2(0, 4 + lift)
		if not stacked:
			draw_colored_polygon(PackedVector2Array([Vector2(tip.x - 5, box.end.y - 1), Vector2(tip.x + 5, box.end.y - 1), tip]), fill)
		draw_style_box(_bubble_box(fill, alpha), box)
		draw_multiline_string(font, box.position + Vector2(6, fs + 2), text, HORIZONTAL_ALIGNMENT_LEFT, w, fs, -1,
				Color(0.12, 0.1, 0.14, alpha))


func _bubble_box(fill: Color, alpha: float) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = fill
	sb.set_corner_radius_all(6)
	sb.border_color = Color(0.15, 0.12, 0.18, 0.8 * alpha)
	sb.set_border_width_all(1)
	return sb
