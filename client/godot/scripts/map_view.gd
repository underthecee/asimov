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
const Look := preload("res://scripts/game_look.gd")
const WorldFX := preload("res://scripts/world_fx.gd")
const VillageMap := preload("res://scripts/village_map.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const LedgerCue := preload("res://scripts/ledger_cue.gd")
const WorkUI := preload("res://scripts/work_ui.gd")
const COLORS := {"sleep": Color(0.35, 0.35, 0.5), "home": Color(0.6, 0.6, 0.7), "work": Color(0.85, 0.6, 0.2),
		"shop": Color(0.3, 0.7, 0.4), "socialize": Color(0.8, 0.4, 0.7), "rest": Color(0.5, 0.7, 0.9),
		"explore": Color(0.9, 0.9, 0.5)}  # sim.py ACTIVITIES plus sleep; anything newer is drawn white
const BRIEF_FOOT := 120.0   # the arrival card ends this far above the screen's foot at least (the chat line and its keys)
const CROWD_MAX := 12        # polish: at most this many people drawn at your place; the rest are "+N more here"
const BUBBLE_S := 6.0       # a bubble shows this long, then fades; the line stays in "Said near you"
const FACING_ROW := {"down": 0, "left": 1, "right": 2, "up": 3}  # face_toward's way -> Art.facing_of's row
const FACING_WAY := ["down", "left", "right", "up"]
const TURN_S := 10.0         # Lane 9: someone who spoke to you unprompted stays turned to you this long
const CALL_S := 12.0         # ... and is marked as the one who called out to you this long
const ORIENT_S := 3.5        # first-minute orientation pulse on the opening thread's compass/target
const HUNGRY_MOOD := 700     # Lane 10A: a villager this hungry (the engine's 0-1000 meter, hunger_word's "hungry") looks worried
const MOODS := {"happy": "happy", "glad": "happy", "warm": "happy", "grateful": "happy", "worried": "worried",
		"anxious": "worried", "upset": "worried", "tense": "worried", "angry": "worried", "tired": "tired", "weary": "tired"}

var model: WorldModel
var client: LiveClient = null
var ui := {}                # main.gd's widgets by name
var ctl: Ctl                # the controller in charge: the tick to show
var playback: Playback = null  # recorded mode: the place picked, and where a click lands
var player: Inhabitant = null  # inhabitant mode: what the player's body knows and holds
var drawn_at := {}          # inhabitant: id -> where that villager was drawn this frame (for bubbles)


var _game_t := 0.0          # clean view: when the last frame was drawn, in seconds
var _glide := {}            # clean view: id -> where someone at your place is drawn, in tiles, on their way to the engine's tile
var _me_last := Vector2.ZERO  # clean view: where your body was drawn last frame: it steps while it moves
var _cam_pos := Vector2.ZERO  # clean view: smoothly damped camera focus in tiles
var _cam_set := false
var _e_at := -1.0           # clean view: when the E list opened, for its ease
var _ask_from := -1         # clean view: whose ask is on the screen, and since when
var _ask_at := 0.0
var _ask_line := ""          # clean view: the ask's words as shaped in _ask_para
var _ask_para: TextParagraph = null
var _ask_bottom := -1.0  # clean view: where the ask's plate ends once eased in (the arrival card sits below)
var _ask_rect := Rect2()  # §1.5 #7: the ask's plate once eased in, Rect2() with none (the task deck dodges it)
var _e_rect := Rect2()    # §1.5 #7: the E list's plate once slid up, Rect2() with none (the task deck gives way)
var _brief_key := ""         # clean view: the arrival card's lines and width as shaped in _brief_paras
var _brief_paras := []
var _facing := {}            # clean view: id -> the way someone last walked (Art.facing_of), for drawing only
var _walk_phase := {}        # clean view: id -> how far along a stride they are, in strides; 0 standing
var _last_tile := {}         # clean view: id -> where they were drawn last frame, in tiles
var _wait_since := {}        # Lane 9: id -> since when you wait on their answer (a bubble born after it ends the wait)
var _hud_bottom := 0.0       # Lane 9: where the top left plate ends this frame (the story line sits under it)
var _hints_rect := Rect2()   # Lane 9: the keys' plate at the bottom left (the call-out whisper sits beside it)
var _tag_rects := []         # §3.7 (Wave E C-EI): [label, rect] of each place tag drawn last frame, kept off the plates
var _hud_rect := Rect2()     # Lane 10A: the top left plate this frame (the edge compass keeps off it)
var fx := WorldFX.new()      # Track 1+3: work bursts, flying transfers, celebrations
var _meadow_key := ""        # cached meadow dressing key so static props don't regenerate every frame
var _meadow_dressing: Array = []

# The clean view's frame for what draws over the map (the village map, the journal): where the map was drawn this
# frame (lo, pixels a tile k, origin), where each person's feet are and each thing lies, on screen, and (slice B)
# the goods stall's rect on screen in a world that has one.
var frame := {"lo": Vector2.ZERO, "k": 1.0, "origin": Vector2.ZERO, "feet": {}, "things": {}}
# Drawn after the hour's light and before the HUD, each called with this node: overlays.append(func(ci): ...)
var overlays: Array[Callable] = []
# Lane 7 slice B: more that stands on the map, sorted in with the people and the buildings (layer 2). Each is
# called with (view, places, things, to_screen, k, screen size) and returns stand entries {y, rect, draw}.
var props: Array[Callable] = []


func _ready() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST  # pixel art stays crisp when scaled (V-pass)


static func ambient_weight(hour: float) -> float:
	## Track 3: dusk/night weight (0 full day .. 1 night) driving pollen vs fireflies in WorldFX.draw_ambient.
	var g := WorldFX.grade(hour)
	return maxf(float(g["dark"]), float(g["glow"]) * 0.6)


func spawn_work_burst(source_id: int, kind: String) -> void:
	var srcs: Dictionary = frame.get("sources", {})
	var feet: Dictionary = frame.get("feet", {})
	var me_id := int(client.me.get("id", -1)) if client != null and not client.me.is_empty() else -1
	var pos: Vector2 = srcs[source_id] if srcs.has(source_id) else (feet[me_id] if feet.has(me_id) else Vector2(-9999.0, -9999.0))
	if pos.x > -9000.0:
		fx.add_work_burst(pos, kind, float(frame.get("k", 32.0)) / 32.0)


func spawn_transfer(from_id: int, to_id: int, kind: String, label: String = "") -> void:
	var feet: Dictionary = frame.get("feet", {})
	if not (feet.has(from_id) and feet.has(to_id)):
		return
	var k := float(frame.get("k", 32.0))
	var lift := Vector2(0.0, -k * 0.45)
	fx.add_transfer(feet[from_id] + lift, feet[to_id] + lift, kind, label, k / 32.0)


func spawn_celebrate(agent_id: int, col: Color = Color(0.95, 0.78, 0.32)) -> void:
	var feet: Dictionary = frame.get("feet", {})
	if feet.has(agent_id):
		fx.add_celebrate(feet[agent_id], col, float(frame.get("k", 32.0)) / 32.0)


func reset_fx() -> void:
	fx.clear()
	_meadow_key = ""
	_meadow_dressing = []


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
			Art.path(self, hub, to_screen.call(Vector2(a[0], a[1])), maxf(k * 1.2, 3.0), clip)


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
	var tiles: bool = v.has("seen")  # space-1: the engine says which tile each one stands on
	var crowd: Array = v["present"].filter(func(p):
		return p is Dictionary and p.get("id") != null and (not tiles or (p.get("pos") is Array and p["pos"].size() >= 2)))
	crowd.sort_custom(func(x, y): return [int(x["id"]) != talking, not speaking.has(int(x["id"])), not x.get("kin", false), int(x["id"])] \
			< [int(y["id"]) != talking, not speaking.has(int(y["id"])), not y.get("kin", false), int(y["id"])])
	var extra := maxi(0, crowd.size() - CROWD_MAX)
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
		if not (p is Dictionary) or p.get("id") == null or not (p.get("pos") is Array) or p["pos"].size() < 2:
			continue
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
	## nearest one who can hear you has a ring at their feet and their full name: a typed line goes to them unless
	## it names someone else. Everything on it is drawn with game_look.gd's kit, which says why it looks as it does.
	if client.places.is_empty() or client.view.is_empty():
		return
	var now := Time.get_ticks_msec() / 1000.0
	var dt := clampf(now - _game_t, 0.0, 0.1)
	_game_t = now
	fx.update(dt)
	var size := get_viewport_rect().size
	var screen := Rect2(Vector2.ZERO, size)
	var v: Dictionary = client.view
	var ext: Array = Keys.span(client.places, client.welcome.get("verbs", {}).get("act", {}).get("to"))
	var lo: Vector2 = ext[0]
	var hi: Vector2 = ext[1]
	var k := size.y / Game.VIEW_TILES * player.zoom  # pixels a tile
	var me := player.me_tiles()
	if not _cam_set or _cam_pos.distance_to(me) > 8.0 or dt <= 0.0:
		_cam_pos = me
		_cam_set = true
	else:
		_cam_pos = _cam_pos.lerp(me, 1.0 - exp(-16.0 * dt))
	var origin: Vector2 = Keys.origin(_cam_pos + Vector2(0.5, 0.5), lo, hi, k, size, 2.0, 0.0)  # follows you smoothly; stops at map edges
	var to_screen := func(p: Vector2) -> Vector2: return (p - lo) * k + origin
	_draw_ground(client.places, to_screen, lo, hi, k, k, screen)
	var kin_homes := {}
	for m in client.view.get("kin", []):
		kin_homes[str(m["home"])] = true
	var tags := []  # [label, rect]: drawn over the people
	var lit := []   # [name, rect]: the places on screen, for their own light after the hour's tint
	# Pass 2 (Lane 6): the map is drawn in three layers. 1: the ground (grass, paths, each place's fill, its organic
	# border and the shadows on it). 2: everything that stands, buildings, stalls, the well, lamps, props, trees,
	# things and people, back to front by where its foot is, so nobody stands on a roof and a body behind a house
	# is behind it. 3: what is over everything: the hour's light, windows, smoke, then the words and the HUD.
	var stand := []  # layer 2: {y, rect, draw: func(ci, alpha)[, occludes]} or {y, person: [...]}
	var mkey := "%d|%s|%s" % [client.places.size(), str(lo), str(hi)]
	if mkey != _meadow_key:
		_meadow_key = mkey
		_meadow_dressing = Art.meadow_dressing(client.places, Rect2(lo - Vector2(4, 4), hi - lo + Vector2(8, 8)), 1.0)
	stand += Art.meadow_sprites(_meadow_dressing, to_screen, k, screen)
	for name in client.places:
		var r = client.places[name]["rect"]
		var rect := Rect2(to_screen.call(Vector2(r[0], r[1])), Vector2(r[2], r[3]) * k)
		if not rect.grow(k * 3.0).intersects(screen):  # a chimney's smoke rises past its place's edge
			continue
		lit.append([name, rect])
		if not rect.grow(k * 2.0).intersects(screen):  # a roof rises past its yard's back edge
			continue
		if Art.place_ground(self, name, rect, k, screen):
			stand += Art.place_sprites(name, rect, k, screen)
		else:
			draw_rect(rect, Color(0.25, 0.3, 0.25) if name.begins_with("home") else Color(0.3, 0.35, 0.45))
		var mine: bool = name == str(client.me.get("home", ""))
		var label: String = "your home" if mine else ("family" if kin_homes.has(name) else ("" if name.begins_with("home") else name.replace("_", " ")))
		if label != "":
			tags.append([label, rect])
	var px := k * 0.9  # a villager stands about a tile tall, so two on neighbouring tiles stand apart
	var at: Vector2 = to_screen.call(me + Vector2(0.5, 0.5))  # a whole coordinate is a tile's centre
	var thing_at := {}
	for t in v.get("things", []):
		var tat: Vector2 = to_screen.call(Vector2(t["pos"][0], t["pos"][1]) + Vector2(0.5, 0.5))
		thing_at[t.get("id", thing_at.size())] = tat
		var kind := str(t["kind"])
		var reach := bool(t.get("reach", false))
		var yours := bool(t.get("yours", false))
		stand.append({"y": tat.y + px * 0.3, "rect": Rect2(), "draw": func(ci: CanvasItem, _a: float):
			Art.thing(ci, tat, kind, px * 1.4, reach, yours)})
	for pr in props:
		if pr.is_valid():
			stand += pr.call(v, client.places, v.get("things", []), to_screen, k, size)
	var stall_rect := Rect2()  # slice B: the goods stall on screen, for a click and the pointer
	if bool(player.get("has_goods_stall")):
		stall_rect = StallUI.screen_rect(client.places, v.get("things", []), to_screen, k)
	var over: Dictionary = player.get("hover") if player.get("hover") is Dictionary else {}
	var hover_src := int(over.get("id", -1)) if str(over.get("kind", "")) == "source" else -1
	var src_tbl: Dictionary = player.get("source_tbl") if player.get("source_tbl") is Dictionary else {}
	var work_ids: Array = WorkUI.work_at_ids(v)
	var work_info := WorkUI.work_progress(v, src_tbl)
	var src_sprites := WorkUI.source_sprites(v.get("sources", []), src_tbl, work_ids,
			int(work_info.get("source", -1)), to_screen, k, now, hover_src)
	var source_at := {}
	for sp in src_sprites:
		source_at[int(sp["id"])] = sp["at"]
	stand += src_sprites
	# Who stands where. Someone at your place is on the engine's tile; when the engine moves them, the drawing
	# walks there within a moment instead of jumping (as your own body does: ctl_inhabitant._glide).
	drawn_at = {}
	var feet := {}    # id -> where they stand on screen
	var tiles := {}   # id -> the engine's tile
	var people := []  # [feet, id, role, asleep, how far off the ground mid-step, what they carry, walking]: back to front
	var named := []   # those near enough to be named over their heads
	var shared := {}  # tile -> how many are drawn on it: two on one tile fan out, for drawing only
	var glides := {}
	for p in v["present"]:
		if not (p is Dictionary) or p.get("id") == null or not (p.get("pos") is Array) or p["pos"].size() < 2:
			continue
		var id := int(p["id"])
		var tile := Vector2(p["pos"][0], p["pos"][1])
		var g: Vector2 = _glide.get(id, tile)
		var d := g.distance_to(tile)
		g = tile if d > 8.0 else g.move_toward(tile, maxf(4.0, d * 5.0) * dt)
		glides[id] = g
		var spot: Vector2 = to_screen.call(g + Vector2(0.5, 0.5)) + Vector2(px * 0.35, 0) * int(shared.get(tile, 0))
		shared[tile] = int(shared.get(tile, 0)) + 1
		feet[id] = spot
		tiles[id] = tile
		people.append([spot, id, str(p.get("role", "")), bool(p.get("asleep", false)), _step(now, id, px) if d > 0.02 else 0.0,
				_carrying(p.get("carries", "")), d > 0.02])
		if tile.distance_to(me) <= Game.NAME_TILES:
			named.append(id)
	_glide = glides
	# Those in sight across open ground, as _draw_inhabitant draws them: a walker along the tiles the server says
	# it is seen on, for as long as it is in sight this tick.
	var f := (client.display_tick() - float(v["tick"])) * 600.0
	var hail := player.hailable()
	var stopped := Words.waiting(v, player.halts)
	var moving := {}
	for p in v.get("seen", []):
		if not (p is Dictionary) or p.get("id") == null or not (p.get("pos") is Array) or p["pos"].size() < 2:
			continue
		var id := int(p["id"])
		var tile = Vector2(p["pos"][0], p["pos"][1])
		if p.has("track"):
			tile = Keys.track_tile(p, f)
			if tile == null:
				continue  # not in sight yet, or already past
			if not stopped.has(id):
				moving[id] = true
		var spot: Vector2 = to_screen.call(tile + Vector2(0.5, 0.5))
		feet[id] = spot
		tiles[id] = tile
		people.append([spot, id, str(p.get("role", "")), bool(p.get("asleep", false)),
				_step(now, id, px) if p.has("track") and not stopped.has(id) else 0.0, _carrying(p.get("carries", "")), moving.has(id)])
		if p.get("reach", false) or hail.has(id) or stopped.has(id):
			named.append(id)
	var me_id := int(client.me["id"])
	var me_walks := me.distance_to(_me_last) > 0.0005
	people.append([at, me_id, str(client.me.get("role", "")), bool(v["asleep"]), _step(now, me_id, px) if me_walks else 0.0,
			_carrying(v.get("carried", [])), me_walks])
	tiles[me_id] = me
	_me_last = me
	var walk_at := tiles.duplicate()
	walk_at.merge(glides, true)  # someone at your place is drawn gliding to the engine's tile: they face that way
	_track_walks(walk_at, dt)
	# On the ground, under everyone: you (a steady pale ring), whom Enter's line would go to (a ring that
	# breathes, in your colour) and whoever is speaking to you (a warm one). Three shapes of motion, not three hues.
	var to: int = int(player.aim_now.get("to", -1)) if player.chat_open else player.near_to
	if not player.e_items.is_empty() and player.e_head != "" and player.deal.has("to"):
		to = int(player.deal["to"])  # while a deal's terms are picked, the ring stays on whom it is with
	Look.ring(self, at, px * 0.36, Color(1, 1, 1, 0.75), 2.0, 0.22)
	if feet.has(to):
		var beat := 0.5 + 0.5 * sin(now * 3.2)
		Look.ring(self, feet[to], px * (0.4 + 0.04 * beat), Color(Look.YOU, 0.7 + 0.3 * beat), 2.5, 0.18)
	var to_me := {}
	for b in player.bubbles:
		if b["to_me"] and now >= b["born"] and feet.has(int(b["who"])):
			to_me[int(b["who"])] = true
			if int(b["who"]) != to:
				Look.ring(self, feet[int(b["who"])], px * 0.4, Color(Look.WARM, 0.9), 2.5, 0.15)
	var called := _called_by(now, CALL_S)
	if called >= 0 and feet.has(called) and not _convo_on(called) and not player.chat_open:  # who called out to you: a soft warm ring, pulsing
		var pulse := 0.5 + 0.5 * sin(now * 4.0)
		Look.ring(self, feet[called], px * (0.46 + 0.08 * pulse), Color(Look.WARM, 0.45 + 0.4 * pulse), 2.0, 0.12 * pulse)
	# Living-world: NPCs in an overheard exchange turn to face each other; direct player facers override below.
	var npc_pairs_raw = player.get("npc_pairs")
	var turned := overheard_facings(npc_pairs_raw if npc_pairs_raw is Dictionary else {}, walk_at, moving, _facing, me_id, now)
	# Lane 9: whoever you wait on, and whoever just spoke to you unprompted (while standing), turns to face you.
	var facers := waiting_on(player.pending, player.offer_out, _awaiting())
	var turner := _called_by(now, TURN_S)
	if turner >= 0 and not facers.has(turner):
		facers.append(turner)
	for id in facers:
		if id != me_id and walk_at.has(id) and not moving.has(id):
			var was: String = FACING_WAY[clampi(int(_facing.get(id, 0)), 0, 3)]
			turned[id] = int(FACING_ROW[face_toward(walk_at[id], me, was)])
	var hover := int(player.get("hover_id")) if player.get("hover_id") != null else -1
	if feet.has(hover) or (hover == me_id):  # whoever the pointer is over: a warm ring at their feet
		Look.ring(self, at if hover == me_id else feet[hover], px * 0.44, Color(1.0, 0.86, 0.55, 0.8), 1.5, 0.1)
	match str(over.get("kind", "")):  # slice B: a thing or the goods stall under the pointer has its ring too
		"thing":
			if thing_at.has(int(over.get("id", -1))):
				Look.ring(self, thing_at[int(over["id"])] + Vector2(0, px * 0.3), px * 0.5, Color(1.0, 0.86, 0.55, 0.8), 1.5, 0.1)
		"goods_stall":
			if stall_rect.size.x > 0.0:
				Look.ring(self, Vector2(stall_rect.get_center().x, stall_rect.position.y + stall_rect.size.y * Art.STALL_FOOT),
						stall_rect.size.x * 0.55, Color(1.0, 0.86, 0.55, 0.8), 1.5, 0.1)
	var nav = player.get("nav")
	if nav != null and nav.active():  # where a click is walking you: a soft ring breathing on that tile
		var goal: Vector2 = to_screen.call(Vector2(nav.goal["tile"]) + Vector2(0.5, 0.5))
		var breath := 0.5 + 0.5 * sin(now * 4.0)
		Look.ring(self, goal, px * (0.3 + 0.06 * breath), Color(1.0, 0.92, 0.7, 0.5 + 0.3 * breath), 2.0, 0.08)
	# Layer 2, back to front. A house, a stall or a tree with someone standing behind it is drawn see-through, so
	# no one is ever lost behind a roof (and E, T and a click still find them).
	for q in people:
		stand.append({"y": q[0].y, "person": q})
	for i in stand.size():
		stand[i]["i"] = i
	stand.sort_custom(func(a, b): return a["y"] < b["y"] or (a["y"] == b["y"] and a["i"] < b["i"]))
	for e in stand:
		if e.has("person"):
			var q: Array = e["person"]
			var tall: float = px * (1.05 if q[1] == me_id else 1.0)
			var lift: float = q[4] + idle_bob(now, q[1], tall, q[3], q[6] or float(_walk_phase.get(q[1], 0.0)) > 0.0)  # Lane 10A: standing, they breathe
			Art.person(self, q[0], q[2], tall, q[1], q[3], lift, int(turned.get(q[1], _facing.get(q[1], 0))), float(_walk_phase.get(q[1], 0.0)), q[5])
			drawn_at[q[1]] = q[0] - Vector2(0, tall * 0.94 + lift)  # the top of their head
			continue
		var alpha := 1.0
		if e.get("occludes", false):
			var box: Rect2 = e["rect"]
			for q in people:
				if q[0].y < e["y"] and box.has_point(q[0] - Vector2(0, px * 0.45)):
					alpha = 0.5
					break
		e["draw"].call(self, alpha)
	_draw_mood_cues(now, v, px, me_id, _draw_emotes(now, v, px, me_id))
	# Past what your body can see the map dims (a soft warm shade by day, deeper by night); then the night, over the
	# ground and the people, under every word.
	var hour := fmod(client.display_tick(), float(client.ticks_per_day())) * 24.0 / client.ticks_per_day()
	var night := night_shade(hour)
	_draw_fog(at, Game.clear_tiles(v, client.places, me) * k * 1.08, 1.8 * k, fog_alpha(night), size, night / 0.42)
	if night > 0.0:
		draw_rect(screen, Color(0.04, 0.06, 0.2, night))
	WorldFX.overlay(self, size, hour)
	for l in lit:  # lit windows, chimney smoke and lanterns, over the hour's tint: the hour and the home's name only
		Art.place_night(self, l[0], l[1], k, hour, now, screen)
	WorldFX.lantern_pool(self, at, k * 1.6, float(WorldFX.grade(hour)["glow"]) * 0.6)  # a little light to walk by
	WorldFX.draw_ambient(self, screen, now, ambient_weight(hour))
	fx.draw(self, Look.bold())
	frame = {"lo": lo, "k": k, "origin": origin, "feet": feet.merged({me_id: at}), "things": thing_at, "sources": source_at}
	if stall_rect.size.x > 0.0:
		frame["goods_stall"] = stall_rect
	var keep_out := _tag_keep_out()
	_tag_rects = []
	for t in tags:  # a place's name on its top edge, kept on the screen and off the plates at its foot (§3.7)
		var tw := Look.width(t[0], Look.FS_SMALL) + 14.0
		var top := tag_top(t[1].get_center().x, t[1].position.y - Look.FS_SMALL - 12.0, tw, Look.FS_SMALL + 8.0, size, keep_out)
		if top.y >= 0.0:
			_tag_rects.append([t[0], Look.tag(self, top, t[0], Look.FS_SMALL, Look.MUTED)])
	# Names, over heads: a first name for those beside you, the full name of whom your line goes to. A bubble
	# hangs from the top of the name, so words and names never share a spot.
	var tips := {}    # id -> where a bubble's tail ends: over the name if they have one, else over the head
	var placed := []  # name plates already drawn: a new one that would cover one moves up
	var marker: Vector2 = drawn_at[me_id] - Vector2(0, px * 0.34 + 2.0 * sin(now * 3.0))
	Art._sprite(self, "marker", marker, px * 0.5)  # the small arrow over your own head, bobbing
	if not work_info.is_empty():
		WorkUI.draw_work_bar(self, marker, work_info, px, now)
	tips[me_id] = marker - Vector2(0, px * 0.16)
	var mine := Rect2(marker - Vector2(px * 0.2, px * 0.2), Vector2(px * 0.4, px * 0.4))  # no name covers your arrow
	for id in drawn_at:
		if id != me_id:
			tips[id] = drawn_at[id] - Vector2(0, 3)
	named.sort_custom(func(a, b): return drawn_at[a].y > drawn_at[b].y)
	for id in named + ([to] if drawn_at.has(to) and not named.has(to) else []) + to_me.keys().filter(func(x): return not named.has(x) and x != to):
		if not drawn_at.has(id) or id == me_id:
			continue
		var full: bool = id == to
		var nm := str(player.names.get(id, "")) if full else str(player.names.get(id, "")).split(" ")[0]  # the first name: what you would call them by
		nm += "  (walking by)" if hail.has(id) and not player.hearers().has(id) else ("  waits for you" if stopped.has(id) else "")
		var fs := Look.FS_SMALL + (1 if full else 0)
		var top: Vector2 = drawn_at[id] - Vector2(0, fs + 12)
		var box := Rect2(top - Vector2(Look.width(nm, fs, Look.bold() if full else null) / 2.0 + 7, 0), Vector2(Look.width(nm, fs, Look.bold() if full else null) + 14, fs + 8))
		if box.intersects(mine):  # beside your arrow, on their own side of it
			box.position.x = mine.position.x - box.size.x - 2.0 if drawn_at[id].x < marker.x else mine.end.x + 2.0
		for i in 6:
			var hit := placed.filter(func(o): return o.grow(1).intersects(box))
			if hit.is_empty():
				break
			box.position.y = hit[0].position.y - box.size.y - 2
		placed.append(box)
		Look.tag(self, Vector2(box.get_center().x, box.position.y), nm, fs, Look.TEXT, Look.YOU if full else (Look.WARM if to_me.has(id) else Look.EDGE),
				1.0, Look.bold() if full else null)
		tips[id] = Vector2(drawn_at[id].x, box.position.y - 2)
	# No bubble but their own covers you or whom you are talking to: other people's words stack above the two.
	var keep := {me_id: Rect2(marker - Vector2(px * 0.4, px * 0.2), Vector2(px * 0.8, px * 1.5))}
	if drawn_at.has(to):
		keep[to] = Rect2(Vector2(drawn_at[to].x - px * 0.4, tips[to].y), Vector2(px * 0.8, drawn_at[to].y - tips[to].y + px))
	_draw_game_bubbles(now, tips, tiles, me, size, keep)
	_draw_thinking_bubbles(now, tips, me_id)
	for i in player.floaters.size():  # what you just got or gave rises beside your body and fades, one over another
		var fl: Dictionary = player.floaters[i]
		var age: float = now - float(fl["born"])
		var kind := str(fl.get("kind", "good" if fl.get("good", true) else "bad"))
		WorldFX.callout(self, Look.bold(), at + Vector2(px * 0.95, -px * 0.6 - i * 24.0), str(fl["text"]), kind, age, Look.FS)
	player.floaters = player.floaters.filter(func(x): return now - float(x["born"]) < 1.8)
	_draw_game_e_list(now, size)
	for o in overlays:
		if o.is_valid():
			o.call(self)
	_draw_game_hud(now, v, size)
	_draw_story_thread(now, size, feet)
	_draw_unprompted_cue(now, size, feet)
	_draw_ledger_cue(now, size, feet)
	_draw_game_brief(now, size, v)
	_draw_hover_tip(over, size)


func _draw_hover_tip(over: Dictionary, size: Vector2) -> void:
	## Slice B: what a click would do, in a small plate by the pointer. Only while the pointer is still where the
	## map last saw it (over a panel, the map hears no motion, so the plate goes) and nothing covers the world.
	var text := str(over.get("label", ""))
	if text == "" or not over.get("pos") is Vector2 or player._overlay_open():
		return
	var pos: Vector2 = over["pos"]
	if get_viewport().get_mouse_position().distance_to(pos) > 3.0:
		return
	var w := Look.width(text, Look.FS_SMALL) + 14.0
	var top := pos + Vector2(w / 2.0 + 14.0, 18.0)
	top.x = clampf(top.x, w / 2.0 + 6.0, size.x - w / 2.0 - 6.0)
	top.y = clampf(top.y, 6.0, size.y - 80.0)
	Look.tag(self, top, text, Look.FS_SMALL, Look.TEXT, Look.WARM)


static func _carrying(c) -> String:
	## The kind of the first thing someone holds: a view's `carried` / `carries` list of {id, kind}, or a kind.
	if c is Array:
		return str(c[0].get("kind", "")) if not c.is_empty() and c[0] is Dictionary else ""
	return str(c) if c != null else ""


func _track_walks(tiles: Dictionary, dt: float) -> void:
	## Which way each one faces and how far along a stride: from how they moved since the last frame (drawing only).
	var phase := {}
	var facing := {}
	for id in tiles:
		var was: Vector2 = _last_tile.get(id, tiles[id])
		var d: Vector2 = tiles[id] - was
		facing[id] = Art.facing_of(d) if d.length_squared() > 0.000001 else int(_facing.get(id, 0))
		phase[id] = float(_walk_phase.get(id, 0.0)) + dt * 2.2 if d.length_squared() > 0.000001 else 0.0
	_last_tile = tiles.duplicate()
	_facing = facing
	_walk_phase = phase


func _draw_emotes(now: float, v: Dictionary, px: float, me_id: int) -> Dictionary:
	## Little bubbles over heads, from what the view already says: asleep (zzz), asking you for something (!),
	## and any a controller sets on player.emotes {id: name} (the one whose answer you wait on has a thinking
	## bubble of its own, _draw_thinking_bubbles). Under them
	## all, someone the view says is sick (economy-1 step 2: `sick` on present or seen) looks it.
	var marks := {}
	for p in v.get("present", []) + v.get("seen", []):
		if not (p is Dictionary) or p.get("id") == null:
			continue
		if bool(p.get("sick", false)) and drawn_at.has(int(p["id"])):
			marks[int(p["id"])] = "sick"
	if typeof(v.get("sick", 0)) in [TYPE_INT, TYPE_FLOAT] and int(v.get("sick", 0)) > 0 and not bool(v.get("asleep", false)):
		marks[me_id] = "sick"  # slice B: your own body too, under every other mark
	for id in drawn_at:
		if id != me_id and _is_asleep(v, id):
			marks[id] = "zzz"
	if bool(v.get("asleep", false)):
		marks[me_id] = "zzz"
	var ask := Game.ask_prompt(v)
	if not ask.is_empty():
		marks[int(ask["from"])] = "exclaim"
	var extra = player.get("emotes")
	if extra is Dictionary:
		for id in extra:
			marks[int(id)] = str(extra[id])
	for id in marks:
		if drawn_at.has(id):
			var bob := 1.5 * sin(now * 2.4 + float(id))
			Art.emote(self, drawn_at[id] + Vector2(px * 0.3, -2.0 + bob), marks[id], px * 0.42, 0.95)
	return marks


static func mood_of(p: Dictionary) -> String:
	## Lane 10A: how someone in the view looks to be feeling, one of happy, worried, tired, sick or "" (nothing to
	## show). A `mood` or `feeling` word the server sends wins (MOODS folds its synonyms; the first word it knows,
	## so "a little anxious" is worried); else what the view already says: sick, or hungry past HUNGRY_MOOD.
	for key in ["mood", "feeling"]:
		var said = p.get(key, "")
		if said is String:
			for word in said.to_lower().replace(",", " ").replace(".", " ").replace("-", " ").split(" ", false):
				if MOODS.has(word):
					return MOODS[word]
	var sick = p.get("sick", false)
	if (sick is bool and sick) or ((sick is int or sick is float) and sick > 0):
		return "sick"
	var hunger = p.get("hunger", 0)
	if (hunger is int or hunger is float) and int(hunger) >= HUNGRY_MOOD:
		return "worried"
	return ""


func _draw_mood_cues(now: float, v: Dictionary, px: float, me_id: int, marks: Dictionary) -> void:
	## Lane 10A: a light cue by someone's head for how they feel (mood_of), no panel and no words: a warm glint
	## twinkling for happy, a cool bead of sweat for worried (greener for sick), a slow sagging line for tired. None
	## on you (the top left plate says how you are), on a sleeper, on one with a mark over them (_draw_emotes), or
	## on one with a bubble over them, theirs or the thinking one.
	var busy := {}
	for b in player.bubbles:
		if now >= float(b["born"]) and now - float(b["born"]) < float(b.get("life", BUBBLE_S)):
			busy[int(b["who"])] = true
	for id in waiting_on(player.pending, player.offer_out, _awaiting()):
		busy[id] = true
	for p in v.get("present", []) + v.get("seen", []):
		if not (p is Dictionary) or p.get("id") == null:
			continue
		var id := int(p["id"])
		if id == me_id or not drawn_at.has(id) or marks.has(id) or busy.has(id) or bool(p.get("asleep", false)):
			continue
		var mood := mood_of(p)
		if mood == "":
			continue
		var c: Vector2 = drawn_at[id] + Vector2(px * 0.27, px * 0.1)  # beside the head, on its upper right
		var s := px * 0.06
		match mood:
			"happy":
				var tw := 0.5 + 0.5 * sin(now * 2.6 + float(id) * 1.3)
				var r := s * (0.8 + 0.5 * tw)
				var gold := Color(1.0, 0.88, 0.45, 0.55 + 0.35 * tw)
				draw_line(c - Vector2(r, 0), c + Vector2(r, 0), gold, 1.2, true)
				draw_line(c - Vector2(0, r * 1.4), c + Vector2(0, r * 1.4), gold, 1.2, true)
				draw_circle(c, s * 0.35, Color(1.0, 0.97, 0.8, 0.8 * gold.a))
			"worried", "sick":
				var drop := c + Vector2(0, 1.2 * sin(now * 1.7 + float(id)))  # it trembles a little, never falls
				var tint := Color(0.62, 0.8, 0.95, 0.8) if mood == "worried" else Color(0.66, 0.86, 0.62, 0.8)
				draw_colored_polygon(PackedVector2Array([drop - Vector2(0, s * 1.6), drop + Vector2(s * 0.8, -s * 0.1),
						drop - Vector2(s * 0.8, s * 0.1)]), tint)
				draw_circle(drop, s * 0.85, tint)
				draw_circle(drop - Vector2(s * 0.3, s * 0.3), s * 0.25, Color(1, 1, 1, 0.7))
			"tired":
				var sag := 0.5 + 0.5 * sin(now * 1.1 + float(id))
				var col := Color(0.78, 0.76, 0.9, 0.45 + 0.25 * sag)
				draw_polyline(PackedVector2Array([c + Vector2(-s * 1.2, -s * 0.4), c + Vector2(0, s * (0.3 + 0.5 * sag)),
						c + Vector2(s * 1.2, -s * 0.4)]), col, 1.3, true)


func _awaiting() -> Dictionary:
	## Slice 3's multi-tick reply tracking on the player (awaiting_reply: id -> since), or none yet.
	var a = player.get("awaiting_reply")
	return a if a is Dictionary else {}


static func idle_bob(now: float, id: int, px: float, asleep: bool, moving: bool) -> float:
	## Lane 10A: how far off the ground someone standing awake is drawn this instant: a slow breath, 0.6 to 1px and
	## never more than px * 0.025, each on its own beat. A sleeper or a walker (whose step lifts them: _step) is 0.
	if asleep or moving:
		return 0.0
	var amp := minf(clampf(px * 0.02, 0.6, 1.0), px * 0.025)
	return amp * (0.5 + 0.5 * sin(now * 2.1 + float(id) * 1.9))


func _is_asleep(v: Dictionary, id: int) -> bool:
	for p in v.get("present", []) + v.get("seen", []):
		if p is Dictionary and p.get("id") != null and int(p["id"]) == id:
			return bool(p.get("asleep", false))
	return false


static func _step(now: float, id: int, px: float) -> float:
	## How far off the ground a walker is drawn this instant: a small hop a step, each walker on its own beat.
	return absf(sin(now * 11.0 + id * 1.7)) * px * 0.07


func _draw_game_bubbles(now: float, tips: Dictionary, tiles: Dictionary, me: Vector2, size: Vector2, keep: Dictionary) -> void:
	## What is being said, over whoever says it: paper with a tail down to the speaker, their first name on it, a
	## line to you warm with a heavier edge, your own in your colour, talk between others quieter (bubble_style)
	## and sorted after the lines to you, so it never crowds one out. At most BUBBLE_LINES lines of other people's
	## talk (the chat has every word) and four bubbles at once; talk further off than you could follow is a
	## small mark over the speaker. A bubble pops in and fades out (Juice it or lose it: ease, never cut).
	player.bubbles = player.bubbles.filter(func(b): return now - b["born"] < float(b.get("life", BUBBLE_S)))
	var screen := Rect2(Vector2.ZERO, size)
	var shown := player.bubbles.filter(func(b): return now >= b["born"] and tips.has(b["who"]) and screen.has_point(tips[b["who"]]))
	shown.sort_custom(func(x, y): return [int(x["to_me"]), int(x["mine"]), x["born"]] > [int(y["to_me"]), int(y["mine"]), y["born"]])
	var font := ThemeDB.fallback_font
	var placed := []
	var whole := 0
	for b in shown:
		var who := int(b["who"])
		var age: float = now - b["born"]
		var alpha := clampf((float(b.get("life", BUBBLE_S)) - age) / 0.6, 0.0, 1.0) * Look.ease_out(age / 0.12)
		var tip: Vector2 = tips[who]
		if whole >= 4 or not Game.bubble_whole(b["mine"], b["to_me"], me.distance_to(tiles.get(who, me))):
			_draw_talk_mark(tip, now + who, alpha)
			continue
		whole += 1
		if not b.has("para"):  # shaped once: wrapped at BUBBLE_W, cut with an ellipsis past its lines
			var tp := TextParagraph.new()
			tp.width = Game.BUBBLE_W
			tp.max_lines_visible = Game.BUBBLE_LINES_YOURS if b["mine"] or b["to_me"] else Game.BUBBLE_LINES
			tp.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
			tp.add_string(str(b["text"]), font, Look.FS)
			b["para"] = tp
		var para: TextParagraph = b["para"]
		var ts := para.get_size()
		var who_name := "" if b["mine"] else str(player.names.get(who, "")).split(" ")[0]
		var head := 15.0 if who_name != "" else 0.0
		var box := Rect2(Vector2.ZERO, Vector2(maxf(ts.x, Look.width(who_name, 12, Look.bold())) + 20.0, ts.y + head + 12.0))
		box.position = Vector2(clampf(tip.x - box.size.x / 2.0, 6.0, maxf(6.0, size.x - box.size.x - 6.0)), tip.y - 9.0 - box.size.y)
		var y0 := box.position.y
		for i in 6:  # stack upward past any bubble already drawn and past the two in `keep`, never over them
			var hit := placed.filter(func(o): return o.grow(3).intersects(box))
			for id in keep:
				if id != who and keep[id].intersects(box):
					hit.append(keep[id])
			if hit.is_empty():
				break
			box.position.y = hit[0].position.y - box.size.y - 5
		box.position.y = maxf(box.position.y, 6.0)
		placed.append(box)
		var st := bubble_style(b["mine"], b["to_me"])
		var fill := Color(st["fill"], st["fill"].a * alpha)
		var edge := Color(Look.PAPER_INK, float(st["edge_alpha"]) * alpha)
		var ink := float(st["text_alpha"]) * alpha
		var s := 0.75 + 0.25 * Look.ease_back(age / 0.22)
		draw_set_transform(tip, 0.0, Vector2(s, s))  # it grows out of the speaker
		var rel := Rect2(box.position - tip, box.size)
		draw_style_box(Look.box(fill, edge, 9, int(st["border"]), int(st["shadow"])), rel)
		if box.position.y == y0:  # a stacked bubble's tail would cross the ones below it
			var tx := clampf(0.0, rel.position.x + 14.0, rel.end.x - 14.0)
			var foot := rel.end.y - float(st["border"])
			draw_colored_polygon(PackedVector2Array([Vector2(tx - 6, foot), Vector2(tx + 6, foot), Vector2(tx, foot + 9)]), fill)
			draw_polyline(PackedVector2Array([Vector2(tx - 6, foot + 0.5), Vector2(tx, foot + 9), Vector2(tx + 6, foot + 0.5)]), edge, 1.2, true)
		if who_name != "":
			draw_string(Look.bold(), rel.position + Vector2(10, 17), who_name, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color(Look.PAPER_NAME, ink))
		para.draw(get_canvas_item(), rel.position + Vector2(10, 6 + head), Color(Look.PAPER_INK, ink))
		draw_set_transform(Vector2.ZERO)


func _draw_talk_mark(tip: Vector2, t: float, alpha: float) -> void:
	## Someone talking too far off to follow: a scrap of paper over them with three dots, one after another dark.
	var box := Rect2(tip - Vector2(13, 20), Vector2(26, 14))
	draw_style_box(Look.box(Color(Look.PAPER, 0.92 * alpha), Color(Look.PAPER_INK, 0.6 * alpha), 7, 1, 0), box)
	for i in 3:
		var on := int(t * 3.0) % 3 == i
		draw_circle(box.position + Vector2(7 + i * 6, 7), 1.8, Color(Look.PAPER_INK, (0.85 if on else 0.35) * alpha))



static func bubble_style(mine: bool, to_me: bool) -> Dictionary:
	## How a bubble looks (Lane 9): a line to you warm, opaque and edged 2px, your own in your colour, both with a
	## shadow; talk between others is quieter, cool translucent paper with a light edge, softer ink and no shadow,
	## so the village is heard talking without its words shouting over the ones meant for you.
	if to_me:
		return {"fill": Color(Look.PAPER_WARM, 0.97), "edge_alpha": 0.8, "text_alpha": 1.0, "border": 2, "shadow": 3}
	if mine:
		return {"fill": Color(Look.PAPER_YOU, 0.97), "edge_alpha": 0.8, "text_alpha": 1.0, "border": 1, "shadow": 3}
	return {"fill": Color(0.95, 0.96, 0.98, 0.78), "edge_alpha": 0.42, "text_alpha": 0.82, "border": 1, "shadow": 0}


static func waiting_on(pending: Dictionary, offer_out: Dictionary, awaiting: Dictionary = {}) -> Array[int]:
	## Whom you wait on for an answer, each once and in order: whom your last line went to (pending say_to),
	## whoever has an offer of yours to answer (offer_out) and whoever the player still awaits a reply from
	## (awaiting: id -> anything, slice 3's awaiting_reply).
	var ids := {}
	if pending.has("say_to") and pending["say_to"] != null and int(pending["say_to"]) >= 0:
		ids[int(pending["say_to"])] = true
	for k in offer_out:
		if int(k) >= 0:
			ids[int(k)] = true
	for k in awaiting:
		if int(k) >= 0:
			ids[int(k)] = true
	var out: Array[int] = []
	for k in ids:
		out.append(int(k))
	out.sort()
	return out


static func face_toward(from_tile: Vector2, to_tile: Vector2, fallback: String) -> String:
	## The way one at `from_tile` turns to look at `to_tile` (left, right, up or down; y down), or `fallback` when
	## the two stand on one spot.
	var d := to_tile - from_tile
	if d.length() < 0.01:
		return fallback
	if absf(d.x) > absf(d.y):
		return "left" if d.x < 0.0 else "right"
	return "down" if d.y > 0.0 else "up"


static func overheard_facings(npc_pairs: Dictionary, walk_at: Dictionary, moving: Dictionary, facing: Dictionary,
		me_id: int, now: float, window_s: float = 8.0) -> Dictionary:
	## Living-world: standing NPC pairs who recently spoke to each other turn to face each other (id -> FACING_ROW).
	var out := {}
	for raw_a in npc_pairs:
		var a := int(raw_a)
		var entry = npc_pairs[raw_a]
		if not (entry is Dictionary):
			continue
		var b := int(entry.get("with", -1))
		if a < 0 or b < 0 or a == b or a == me_id or b == me_id:
			continue
		if now - float(entry.get("at", -99.0)) > window_s:
			continue
		if not (walk_at.has(a) and walk_at.has(b)):
			continue
		if not moving.has(a):
			var fa: String = FACING_WAY[clampi(int(facing.get(a, 0)), 0, 3)]
			out[a] = int(FACING_ROW[face_toward(walk_at[a], walk_at[b], fa)])
		if not moving.has(b):
			var fb: String = FACING_WAY[clampi(int(facing.get(b, 0)), 0, 3)]
			out[b] = int(FACING_ROW[face_toward(walk_at[b], walk_at[a], fb)])
	return out


static func bubble_delay(bubbles: Array, who: int, to_me: bool, mine: bool, now: float, requested_delay: float) -> float:
	## Living-world pacing: direct lines stay snappy at `requested_delay`; rapid overheard NPC lines by the same
	## speaker queue cleanly past a fresh (< 1.4s) unread bubble so multi-turn NPC exchanges stay readable.
	if mine or to_me:
		return requested_delay
	var out := requested_delay
	for b in bubbles:
		if not (b is Dictionary) or int(b.get("who", -1)) != who:
			continue
		var born := float(b.get("born", -99.0))
		if now - born < 1.4:
			out = maxf(out, (born + 1.8) - now)
	return out


static func apart_line(speaker_name: String, words: String = "") -> String:
	## Quiet one-line whisper when a villager answered after you walked out of reach (`inhabitant.scrub` strips `says`).
	var first := speaker_name.strip_edges().split(" ")[0]
	var who := first if first != "" else "Someone"
	var clean := words.strip_edges().replace("\n", " ")
	if clean == "":
		return "%s answered, too far off to hear" % who
	if clean.length() > 54:
		clean = clean.substr(0, 53) + "\u2026"
	return "%s called after you: \u201c%s\u201d" % [who, clean]


static func compass_point(target_screen: Vector2, view_size: Vector2, margin: float = 28.0) -> Dictionary:
	## Where an edge mark for `target_screen` goes: on_screen if it is inside the view less 20px each side; else
	## `pos` is where the line from the view's centre toward it crosses the view less `margin`, and `angle` is that
	## line's angle (radians, 0 right, y down).
	var centre := view_size / 2.0
	var d := target_screen - centre
	var on := Rect2(Vector2.ZERO, view_size).grow(-20.0).has_point(target_screen)
	if on or d.length() < 0.001:
		return {"on_screen": true, "pos": target_screen, "angle": d.angle()}
	var half := (view_size / 2.0 - Vector2(margin, margin)).max(Vector2.ZERO)
	var t := minf(half.x / absf(d.x) if absf(d.x) > 0.0001 else INF, half.y / absf(d.y) if absf(d.y) > 0.0001 else INF)
	return {"on_screen": false, "pos": centre + d * minf(t, 1.0), "angle": d.angle()}


static func clamp_compass(pt: Vector2, view_size: Vector2, hud_rect: Rect2, right_inset: float, margin: float = 28.0) -> Vector2:
	## Lane 10A: an edge mark at `pt` kept clear of what covers the edges: short of the right side by `right_inset`
	## (an open conversation stage), and below the top left plate `hud_rect` if it would sit on it.
	var out := Vector2(clampf(pt.x, margin, maxf(margin, view_size.x - margin - right_inset)), pt.y)
	if hud_rect.size.x > 0.0 and hud_rect.grow(10.0).has_point(out):
		out.y = maxf(out.y, hud_rect.end.y + 18.0)
	return out


func _called_by(now: float, within: float) -> int:
	## Whoever spoke to you unprompted in the last `within` seconds and can still hear you, or -1.
	var who = player.get("unprompted_by")
	var at = player.get("unprompted_at")
	if who == null or at == null or int(who) < 0 or now - float(at) >= within:
		return -1
	if player.has_method("hearers") and not player.hearers().has(int(who)):
		return -1
	return int(who)


func _convo_on(id: int) -> bool:
	## Whether the conversation stage is open on `id`.
	var convo = player.get("convo")
	return convo != null and convo.visible and convo.get("target_id") != null and int(convo.get("target_id")) == id


func _draw_thinking_bubbles(now: float, tips: Dictionary, me_id: int) -> void:
	## Lane 9: a model takes some seconds to answer. Over whoever you wait on, until a bubble of theirs comes, a
	## small warm bubble of three dots breathing one after another, its tail down to them, stage open or not.
	var waits := waiting_on(player.pending, player.offer_out, _awaiting())
	var since := {}
	for id in waits:
		since[id] = float(_wait_since.get(id, now))
	_wait_since = since
	for id in waits:
		if id == me_id or not tips.has(id):
			continue
		var t0: float = since[id]
		if player.bubbles.any(func(b): return int(b["who"]) == id and not b["mine"] and float(b["born"]) >= t0 - 0.05 and now >= float(b["born"])):
			continue  # they have answered: their words are over them now
		var a := Look.ease_out((now - t0) / 0.18)
		var tip: Vector2 = tips[id]
		var box := Rect2(tip - Vector2(19, 27), Vector2(38, 18))
		var fill := Color(Look.PAPER_WARM, 0.96 * a)
		var edge := Color(Look.PAPER_INK, 0.55 * a)
		draw_style_box(Look.box(fill, edge, 9, 1, 2), box)
		var foot := box.end.y - 1.0
		draw_colored_polygon(PackedVector2Array([Vector2(tip.x - 4, foot), Vector2(tip.x + 4, foot), Vector2(tip.x, tip.y - 2.0)]), fill)
		draw_polyline(PackedVector2Array([Vector2(tip.x - 4, foot + 0.5), Vector2(tip.x, tip.y - 2.0), Vector2(tip.x + 4, foot + 0.5)]), edge, 1.0, true)
		for i in 3:
			var pulse := 0.5 + 0.5 * sin(now * 5.0 - i * 0.9)
			draw_circle(box.position + Vector2(11.0 + i * 8.0, 9.0 - 1.2 * pulse), 1.9 + 0.5 * pulse, Color(Look.PAPER_INK, (0.3 + 0.6 * pulse) * a))


func _shadowed(at: Vector2, s: String, fs: int, col: Color, font: Font = null) -> float:
	## One line with no plate: the words in `col` over a soft dark shadow, so they read over grass and night alike.
	Look.text(self, at + Vector2(1, 1.5), s, fs, Color(0, 0, 0, 0.6 * col.a), font)
	return Look.text(self, at, s, fs, col, font)


static func _fit(s: String, fs: int, w: float) -> String:
	## `s` cut with an ellipsis to fit `w` pixels.
	if Look.width(s, fs) <= w:
		return s
	while s.length() > 1 and Look.width(s + "\u2026", fs) > w:
		s = s.left(-1)
	return s.strip_edges() + "\u2026"


static func unprompted_cue_pos(size: Vector2, hints_rect: Rect2, convo_rect: Rect2, hud_bottom: float = 0.0) -> Dictionary:
	## Where the "X spoke to you · Enter to reply" whisper sits: above an open bottom-docked stage (clear of its
	## 40px portrait popup), or right of the portrait above the dock rail when a tight screen leaves no room above
	## the portrait; else beside the bottom-left keys plate (or over it on narrow screens).
	if convo_rect.size.x > 0.0:
		var above_portrait := convo_rect.position.y - 56.0
		if above_portrait >= hud_bottom + Look.FS + 28.0:
			var x := maxf(16.0, convo_rect.position.x)
			return {"pos": Vector2(x, above_portrait), "room": maxf(40.0, size.x - x - 16.0)}
		var pad_x := 18.0 if size.x < 720.0 else 34.0
		var left_w := 104.0 if size.x < 720.0 else 132.0
		var rx := minf(size.x - 56.0, convo_rect.position.x + pad_x + left_w + 16.0)
		var ry := maxf(Look.FS + 8.0, convo_rect.position.y - 12.0)
		return {"pos": Vector2(rx, ry), "room": maxf(40.0, size.x - rx - 16.0)}
	var x := hints_rect.end.x + 14.0 if hints_rect.size.x > 0.0 else 16.0
	var y := hints_rect.position.y + 21.0 if hints_rect.size.x > 0.0 else size.y - 21.0
	var room := size.x * 0.46 - x
	if room < 140.0:
		x = 16.0
		y = hints_rect.position.y - 8.0 if hints_rect.size.x > 0.0 else size.y - 50.0
		room = size.x - 32.0
	return {"pos": Vector2(x, y), "room": maxf(40.0, room)}


func _draw_unprompted_cue(now: float, size: Vector2, feet: Dictionary) -> void:
	## Lane 9: someone called out to you of their own accord: a whisper says who, and that Enter answers, fading
	## out over its last 2 seconds (the ring at their feet is drawn with the others, under people).
	var who := _called_by(now, CALL_S)
	if who < 0 or not feet.has(who) or _convo_on(who) or player.chat_open:
		return
	var left: float = CALL_S - (now - float(player.get("unprompted_at")))
	var a := clampf(left / 2.0, 0.0, 1.0) * Look.ease_out((CALL_S - left) / 0.25)
	var nm := str(player.names.get(who, "Someone")).split(" ")[0]
	var line := "%s spoke to you  \u00b7  Enter to reply" % nm
	var convo = player.get("convo")
	var convo_rect := Rect2(convo.position, convo.size) if convo != null and convo.visible else Rect2()
	var at := unprompted_cue_pos(size, _hints_rect, convo_rect, _hud_bottom)
	_shadowed(at["pos"], _fit(line, Look.FS, float(at["room"])), Look.FS, Color(1, 1, 1, 0.95 * a))


func _draw_ledger_cue(now: float, size: Vector2, feet: Dictionary) -> void:
	## P2: quiet plate-less confirmation when words or acts create, update or settle a promise or gift on the ledger.
	var cue = player.get("ledger_cue")
	if not (cue is Dictionary) or str(cue.get("text", "")) == "" or player.brief_open:
		return
	var a := LedgerCue.alpha_at(now - float(cue.get("born", -99.0)))
	if a <= 0.01:
		return
	var called := _called_by(now, CALL_S)
	var unprompted_up := called >= 0 and feet.has(called) and not _convo_on(called) and not player.chat_open
	var convo = player.get("convo")
	var convo_rect := Rect2(convo.position, convo.size) if convo != null and convo.visible else Rect2()
	var at := LedgerCue.cue_pos(size, _hints_rect, convo_rect, _hud_bottom, unprompted_up)
	var col := Color(LedgerCue.tone_color(str(cue.get("tone", ""))), 0.95 * a)
	var pos: Vector2 = at["pos"]
	var dot := pos + Vector2(3.0, -float(Look.FS_SMALL) * 0.35)
	draw_circle(dot + Vector2(1.0, 1.5), 3.0, Color(0, 0, 0, 0.55 * a))
	draw_circle(dot, 3.0, col)
	_shadowed(pos + Vector2(11.0, 0.0), _fit(str(cue["text"]), Look.FS_SMALL + 1, maxf(40.0, float(at["room"]) - 11.0)),
			Look.FS_SMALL + 1, col)


static func orient_pulse(now: float, since: float) -> float:
	## Smooth 0..1 pulse over ORIENT_S seconds after arrival (or closing the arrival card), 0 outside.
	if since < 0.0:
		return 0.0
	var age := now - since
	if age < 0.0 or age >= ORIENT_S:
		return 0.0
	var env := clampf(age / 0.25, 0.0, 1.0) * clampf((ORIENT_S - age) / 1.0, 0.0, 1.0)
	return env * (0.45 + 0.55 * (0.5 + 0.5 * sin(age * 5.0)))


static func ask_cues(words_only: bool, typed_answers: bool, sayback := false) -> Array:
	## Keys under the top-centre ask banner: teaches answering in words in typed-acts worlds, hides Y/N in words-only.
	## C-E1b N1 (Wave E C-EI): a say-back asks whether it heard you right, not for something of yours, so its Y and N
	## confirm or say not that ("[Y] confirm", "[N] not that"); every other ask's keys are as they were.
	var yes := ["Y", "confirm"] if sayback else ["Y", "give"]
	var no := ["N", "not that"] if sayback else ["N", "not now"]
	if words_only and typed_answers:
		return [["Enter", "answer in words"]]
	if typed_answers:
		return [["Enter", "say yes/no"], yes, no]
	return [yes, no]


static func tag_top(centre_x: float, natural_y: float, tw: float, th: float, size: Vector2, keep_out: Array) -> Vector2:
	## Where a place's name tag goes (its top centre): over its place, kept on the screen as ever (6 from each edge, no
	## lower than 70 from the bottom), and, since the 1024x640 playtest (§3.7), off what is drawn over the map at the
	## foot of the screen (`keep_out`, rects in the map's coordinates: the keys' plate, the chat's, the conversation
	## stage): a tag that would sit on one rises to just above it. Vector2(-1, -1) when no room is left above: it is
	## left off rather than drawn cut, under a plate or over the keys.
	var x := clampf(centre_x, tw / 2.0 + 6.0, size.x - tw / 2.0 - 6.0)
	var y := clampf(natural_y, 6.0, size.y - 70.0)
	for _pass in range(keep_out.size() + 1):  # a rise can bring it onto another plate: at most once each
		var moved := false
		var box := Rect2(Vector2(x - tw / 2.0, y), Vector2(tw, th))
		for r in keep_out:
			if r is Rect2 and (r as Rect2).size.x > 0.0 and (r as Rect2).size.y > 0.0 and box.intersects((r as Rect2).grow(2.0)):
				y = minf(y, (r as Rect2).position.y - th - 4.0)
				moved = true
				break
		if not moved:
			break
	return Vector2(x, y) if y >= 6.0 else Vector2(-1.0, -1.0)


func _tag_keep_out() -> Array:
	## Playtest §3.7: what is drawn over the map at the screen's foot that a place's tag must stay off, in the map's
	## coordinates: the keys' plate (as drawn last frame), the chat's plate while its lines show and its typed line
	## while open, and the conversation stage while it is up.
	var out := []
	if _hints_rect.size.x > 0.0:
		out.append(_hints_rect)
	var to_map := get_global_transform_with_canvas().affine_inverse()
	for k in ["chat_back", "chat_row"]:
		var c = ui.get(k)
		if c is Control and (c as Control).is_visible_in_tree() and (c as Control).modulate.a > 0.0 and (c as Control).size.y > 0.0:
			out.append(to_map * (c as Control).get_global_transform_with_canvas() * Rect2(Vector2.ZERO, (c as Control).size))
	var convo = player.get("convo") if player != null else null
	if convo is Control and (convo as Control).visible and (convo as Control).size.y > 0.0:
		out.append(to_map * (convo as Control).get_global_transform_with_canvas() * Rect2(Vector2.ZERO, (convo as Control).size))
	return out


func _draw_story_thread(now: float, size: Vector2, feet: Dictionary) -> void:
	## Lane 9: the story you are in, one line with no plate under the top left plate (its headline and where it
	## stands), and, when whom or where it points at is off the screen, a small chevron on the screen's edge toward
	## it with its name. A thread that is done reads in a muted gold green.
	var th = player.get("thread_now")
	if not th is Dictionary or str(th.get("headline", "")) == "" or player.brief_open:
		return
	var head := str(th["headline"])
	var beat := str(th.get("beat_text", ""))
	var line := "%s  \u00b7  %s" % [head, beat] if beat != "" else head
	var done := bool(th.get("done", false))
	var col := Color(0.82, 0.86, 0.6, 0.9) if done else Color(1, 1, 1, 0.95)
	var arc = player.get("arc")
	if not (arc != null and arc.has_method("beat_alpha") and arc.beat_alpha(now) > 0.05):  # no line under an arrival's title
		_shadowed(Vector2(16.0, _hud_bottom + 10.0 + Look.FS_SMALL), _fit(line, Look.FS_SMALL + 1, minf(560.0, size.x - 32.0)), Look.FS_SMALL + 1, col)
	if done:
		return
	var target := Vector2(INF, INF)
	var label := ""
	var tid := int(th.get("target_id", -1)) if th.get("target_id") != null else -1
	var place := str(th.get("target_place", ""))
	if tid >= 0 and feet.has(tid):
		target = feet[tid]
		label = str(player.names.get(tid, "")).split(" ")[0]
	elif place != "" and client.places.has(place):
		var r = client.places[place]["rect"]
		target = (Vector2(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0) - frame["lo"]) * float(frame["k"]) + frame["origin"]
		label = place.replace("_", " ")
	if target.x == INF:
		return
	var orient := orient_pulse(now, float(player.get("orient_at")) if player.get("orient_at") != null else -99.0)
	var cp := compass_point(target, size)
	if cp["on_screen"]:
		if orient > 0.01:
			Look.ring(self, target, 18.0 + 10.0 * orient, Color(Look.WARM, 0.65 * orient), 2.0, 0.12 * orient)
		return
	var convo = player.get("convo")
	var mark := clamp_compass(cp["pos"], size, _hud_rect, 0.0)  # never on the top left plate
	var max_y := size.y - 6.0
	if convo != null and convo.visible:
		# Bottom-docked stage + 3B portrait popup: keep compass mark & label cleanly above the dock's portrait rail
		var dock_top: float = convo.position.y - 46.0
		if mark.y > dock_top - 16.0:
			mark.y = maxf(_hud_rect.end.y + 18.0, dock_top - 16.0)
		max_y = maxf(Look.FS_SMALL + 8.0, dock_top - 6.0)
	var d := Vector2.from_angle(float(cp["angle"]))
	var n := d.orthogonal()
	var pos: Vector2 = mark + d * (1.5 * sin(now * 3.0))
	if orient > 0.01:
		draw_arc(pos, 11.0 + 7.0 * orient, 0.0, TAU, 24, Color(Look.WARM, 0.7 * orient), 2.0, true)
	var pts := PackedVector2Array([pos - d * 5.0 + n * 7.0, pos + d * 4.0, pos - d * 5.0 - n * 7.0])
	var under := PackedVector2Array()
	for q in pts:
		under.append(q + Vector2(1, 1.5))
	draw_polyline(under, Color(0, 0, 0, 0.5), 3.5, true)
	draw_polyline(pts, Color(1, 1, 1, 0.95), 2.5, true)
	if label != "":
		var w := Look.width(label, Look.FS_SMALL)
		var at: Vector2 = mark - d * (16.0 + absf(d.x) * w / 2.0) - Vector2(w / 2.0, -Look.FS_SMALL / 2.0 + 2.0)  # inward of it
		at.x = clampf(at.x, 6.0, maxf(6.0, size.x - w - 6.0))
		at.y = clampf(at.y, Look.FS_SMALL + 4.0, max_y)
		_shadowed(at, label, Look.FS_SMALL, Color(1, 1, 1, 0.92))

func _draw_game_e_list(now: float, size: Vector2) -> void:
	## The E list at the lower right (the chat has the lower left): what the server offers here, a key each. It
	## slides up into place when E opens it.
	if player.e_items.is_empty():
		_e_at = -1.0
		_e_rect = Rect2()
		return
	var convo = player.get("convo")
	if convo != null and convo.visible:
		_e_at = -1.0
		_e_rect = Rect2()
		return  # the conversation stage shows the list itself (convo_stage._build_chips): none peeks out under it
	if _e_at < 0.0:
		_e_at = now
	var a := Look.ease_out((now - _e_at) / 0.16)
	var head := "With %s" % str(player.names.get(player.reach, "")) if player.reach >= 0 and int(player.e_items[0]["target"]) == player.reach else "Here"
	if player.e_head != "":  # a deal's terms, a pick at a time: the heading asks what this pick is
		head = player.e_head
	var sofar: String = player.e_sofar if player.e_head != "" else ""  # what is picked already, over the question
	var top := 20.0 if sofar != "" else 0.0
	var w := maxf(Look.width(head, Look.FS_SMALL), Look.width(sofar, Look.FS_SMALL))
	for it in player.e_items:
		w = maxf(w, 30.0 + Look.width(str(it["label"]), Look.FS))
	var box := Rect2(Vector2.ZERO, Vector2(w + 28.0, top + 34.0 + player.e_items.size() * 27.0 + 8.0))
	box.position = size - box.size - Vector2(14, 50 - 12.0 * (1.0 - a))
	_e_rect = Rect2(size - box.size - Vector2(14, 50), box.size)
	Look.plate(self, box, Look.EDGE, a)
	if sofar != "":
		Look.text(self, box.position + Vector2(14, 22), sofar, Look.FS_SMALL, Color(Look.YOU, a))
	Look.text(self, box.position + Vector2(14, 22 + top), head, Look.FS_SMALL, Color(Look.MUTED if player.e_head == "" else Look.TEXT, a))
	for i in player.e_items.size():
		var y := box.position.y + top + 34.0 + i * 27.0
		Look.keycap(self, Vector2(box.position.x + 14, y), str(i + 1), a)
		Look.text(self, Vector2(box.position.x + 44, y + 15), str(player.e_items[i]["label"]), Look.FS, Color(Look.TEXT, a))


func _draw_game_hud(now: float, v: Dictionary, size: Vector2) -> void:
	## What stays on the screen's edges, each on a plate: who you are, the hour and what you carry (top left),
	## whoever waits on your yes or no (top centre), and the keys that work right now (bottom left).
	var st := Game.status_parts(v, client.me, client.ticks_per_day())
	var need := Words.needs(v, player.goods_tbl)
	var due := VillageMap.due_line(player.promises, int(client.me.get("id", -1)), player.names, int(v.get("tick", 0)))
	var alm: Array = player.almanac_rows()  # Aorangi Wave B (03 §2.1): the season's clause, the tithe at midnight; [] in E155
	Art.day = int(v.get("tick", 0)) / maxi(1, client.ticks_per_day())  # slice C's crops ripen with the world's day
	var day: bool = float(st["hour"]) >= 6.0 and float(st["hour"]) < 19.0
	var counts := [["icon_food", "food", int(st["food"])], ["icon_coin", "coin", int(st["coin"])]]
	var name_w := Look.width(st["name"], Look.FS + 1, Look.bold())
	var row2 := 0.0
	for c in counts:
		row2 += 21.0 + Look.width(str(c[2]), Look.FS, Look.bold()) + 16.0
	var tail: String = "  ·  ".join([st["held"], st["hunger"]].filter(func(x): return x != ""))
	row2 += Look.width(tail, Look.FS_SMALL)
	var w := maxf(name_w + 16.0 + 18.0 + Look.width(st["clock"], Look.FS_SMALL + 1), row2)
	for extra in [st["note"], need, due]:
		w = maxf(w, Look.width(extra, Look.FS_SMALL))
	for r in alm:
		w = maxf(w, Look.width(str(r[0]), Look.FS_SMALL))
	var rows := 2 + int(st["note"] != "") + int(need != "") + int(due != "") + alm.size()
	var box := Rect2(Vector2(12, 12.0 if str(ui["status"].text) == "" else 38.0), Vector2(w + 28.0, 14.0 + rows * 24.0 + 6.0))
	Look.plate(self, box)
	_hud_bottom = box.end.y
	_hud_rect = box
	var x := box.position.x + 14.0
	var y := box.position.y + 28.0
	Look.text(self, Vector2(x, y), st["name"], Look.FS + 1, Look.TEXT, Look.bold())
	Look.icon(self, "icon_sun" if day else "icon_moon", Vector2(box.end.x - 14.0 - Look.width(st["clock"], Look.FS_SMALL + 1) - 19.0, y - 13.0), 14.0)
	Look.text(self, Vector2(box.end.x - 14.0 - Look.width(st["clock"], Look.FS_SMALL + 1), y - 1.0), st["clock"], Look.FS_SMALL + 1, Look.MUTED)
	y += 24.0
	var cx := x
	for c in counts:
		Look.icon(self, c[0], Vector2(cx, y - 14.0), 16.0)
		# a count that just changed shows it: green or red, and a little larger, for a moment (player.goods_at)
		var since: float = now - float(player.goods_at.get(c[1], [-9.0, 0])[0])
		var up: bool = int(player.goods_at.get(c[1], [-9.0, 1])[1]) > 0
		var hot := since < 1.2
		cx += 21.0 + Look.text(self, Vector2(cx + 21.0, y), str(c[2]), Look.FS + (2 if since < 0.25 else 0),
				(Look.GOOD if up else Look.BAD) if hot else Look.TEXT, Look.bold()) + 16.0
	if tail != "":
		Look.text(self, Vector2(cx, y - 1.0), tail, Look.FS_SMALL, Look.WARM if st["hunger"] != "" else Look.MUTED)
	if st["note"] != "":
		y += 24.0
		Look.text(self, Vector2(x, y - 1.0), st["note"], Look.FS_SMALL, Look.MUTED)
	if need != "":
		y += 24.0
		Look.text(self, Vector2(x, y - 1.0), need, Look.FS_SMALL, Look.WARM)
	if due != "":
		y += 24.0
		Look.text(self, Vector2(x, y - 1.0), due, Look.FS_SMALL, Look.WARM)
	for r in alm:
		y += 24.0
		Look.text(self, Vector2(x, y - 1.0), str(r[0]), Look.FS_SMALL, r[1])
	# Whoever asked you for something: their ask and the two keys that answer it, top centre, its edge breathing.
	var ask := Game.ask_prompt(v)
	if ask.is_empty():
		_ask_from = -1
		_ask_bottom = -1.0
		_ask_rect = Rect2()
	else:
		if int(ask["from"]) != _ask_from:
			_ask_from = int(ask["from"])
			_ask_at = now
		var a := Look.ease_out((now - _ask_at) / 0.2)
		var wide := minf(520.0, size.x - 80.0)
		if _ask_para == null or _ask_line != str(ask["line"]) or _ask_para.width != wide:  # shaped once a line, not each frame
			_ask_line = str(ask["line"])
			_ask_para = TextParagraph.new()
			_ask_para.width = wide
			_ask_para.max_lines_visible = 3
			_ask_para.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
			_ask_para.add_string(_ask_line, ThemeDB.fallback_font, Look.FS)
		var tp := _ask_para
		var ts := tp.get_size()
		_ask_bottom = 14.0 + ts.y + 52.0
		var pairs := ask_cues(bool(player.get("words_only")), player.has_method("typed_answers") and player.typed_answers(),
				str(ask.get("action", "")) == "sayback")
		var aw := maxf(ts.x, Look.keys_width(pairs)) + 28.0
		var abox := Rect2(Vector2((size.x - aw) / 2.0, 14.0 - 14.0 * (1.0 - a)), Vector2(aw, ts.y + 52.0))
		_ask_rect = Rect2(Vector2(abox.position.x, 14.0), abox.size)
		Look.plate(self, abox, Color(Look.WARM, 0.6 + 0.4 * (0.5 + 0.5 * sin(now * 3.2))), a)
		tp.draw(get_canvas_item(), abox.position + Vector2(14, 10), Color(Look.TEXT, a))
		Look.keys(self, abox.position + Vector2(14, ts.y + 20.0), pairs, a)
	# The keys that do something now, bottom left under the chat (hidden while the bottom-docked convo stage is open).
	var convo = player.get("convo")
	if convo != null and convo.visible:
		_hints_rect = Rect2()
		return
	var kept := str(ui["talk_line"].text).strip_edges() != ""
	var hints := [["Enter", "talk"], ["WASD", "walk"], ["E", Game.e_label(v)], ["M", "map"], ["J", "journal"]]  # §1.5 #4
	if player.chat_open:
		hints = [["Enter", "say it"], ["Esc", "back"]]
	elif not player.e_items.is_empty():
		hints = [["1-%d" % player.e_items.size() if player.e_items.size() > 1 else "1", "pick"], ["E", "close"]]
		if player.e_head != "":
			hints.insert(1, ["Backspace", "back"])
	elif kept:
		hints[0][1] = "say your kept line"
	var hbox := Rect2(Vector2(12, size.y - 42.0), Vector2(Look.keys_width(hints) + 24.0, 32.0))
	Look.plate(self, hbox, Look.EDGE, 0.9)
	Look.keys(self, hbox.position + Vector2(12, 5), hints)
	if bool(player.get("journal_unread")) and hints.size() >= 5 and str(hints[-1][0]) == "J":
		var jx := hbox.end.x - 12.0 - Look.keys_width([hints[-1]]) + 18.0
		draw_circle(Vector2(jx, hbox.position.y + 7.0), 3.5, Look.WARM)
	_hints_rect = hbox


func _draw_game_brief(now: float, size: Vector2, _v: Dictionary) -> void:
	## The arrival card (onboard_card.gd), top right on a plate edged in your colour: it eases down as it opens and
	## fades as it goes. Only drawn, never a Control, so a click on it lands on the map.
	if player == null or not player.brief_on or player.brief_lines.is_empty():
		return
	var el := now - player.brief_at
	var a := Look.ease_out(el / 0.25)
	if not player.brief_open:
		if el >= 0.15:
			return
		a = 1.0 - el / 0.15
	var w := minf(440.0, size.x * 0.42)
	var inner := w - 28.0
	var key := "%d|%d" % [int(inner), player.brief_ver]
	if key != _brief_key:  # shaped once a change, not each frame
		_brief_key = key
		_brief_paras = []
		for l in player.brief_lines:
			var tp := TextParagraph.new()
			tp.width = inner
			# a word longer than the card (a name with no space) breaks between letters, never past the plate
			tp.break_flags = TextServer.BREAK_MANDATORY | TextServer.BREAK_WORD_BOUND | TextServer.BREAK_ADAPTIVE
			tp.add_string(str(l[0]), Look.bold() if l[2] else ThemeDB.fallback_font, Look.FS)
			_brief_paras.append(tp)
	var top := _ask_bottom + 12.0 if _ask_bottom >= 0.0 else 16.0
	var tall := []
	for tp in _brief_paras:
		tall.append(tp.get_size().y + 4.0)
	var room := size.y - top - BRIEF_FOOT
	var rows := brief_rows(player.brief_cues, inner, float(tall[0]) if not tall.is_empty() else 0.0, room)
	var cue_h := (8.0 + rows.size() * 28.0) if not rows.is_empty() else 0.0
	# a short screen: the lines that fit above the chat's foot, the first (who you are, what waits) kept first
	var n := brief_fit(tall, 14.0 + cue_h + 6.0, room)
	var h := 14.0
	for i in n:
		h += float(tall[i])
	h += cue_h + 6.0
	var box := Rect2(Vector2(size.x - w - 16.0, top - 10.0 * (1.0 - a)), Vector2(w, h))
	Look.plate(self, box, Color(Look.YOU, 0.55), a)
	var y := box.position.y + 14.0
	for i in n:
		var tp: TextParagraph = _brief_paras[i]
		var col: Color = player.brief_lines[i][1]
		tp.draw(get_canvas_item(), Vector2(box.position.x + 14.0, y), Color(col, col.a * a))
		y += tp.get_size().y + 4.0
	if not rows.is_empty():
		y += 8.0
		for r in rows:
			Look.keys(self, Vector2(box.position.x + 14.0, y), r, a)
			y += 28.0


static func fit_cue(c: Array, inner: float) -> Array:
	## Keep one [key, label] cue inside `inner` px on narrow screens: try first name before clipping with an ellipsis.
	if c.size() < 2 or Look.keys_width([c]) <= inner:
		return c
	var key := str(c[0])
	var lbl := str(c[1])
	if lbl.begins_with("talk to "):
		var first := lbl.trim_prefix("talk to ").strip_edges().split(" ")[0]
		if first != "":
			var short := "talk to " + first
			if Look.keys_width([[key, short]]) <= inner:
				return [key, short]
			lbl = short
	var cut := lbl
	while cut.length() > 0:
		var cand := cut + ("…" if cut.length() < lbl.length() else "")
		if Look.keys_width([[key, cand]]) <= inner:
			return [key, cand]
		cut = cut.substr(0, cut.length() - 1).strip_edges()
	return [key, ""]


static func brief_rows(cues: Array, inner: float, first_h: float, room: float) -> Array:
	## Wrap cues inside `inner` px, and drop trailing cue rows if a short viewport cannot fit them beneath line 1.
	var rows := []
	for raw in cues:
		var c := fit_cue(raw, inner)
		if rows.is_empty() or (not rows[-1].is_empty() and Look.keys_width(rows[-1] + [c]) > inner):
			rows.append([])
		rows[-1].append(c)
	while not rows.is_empty() and 14.0 + first_h + 8.0 + rows.size() * 28.0 + 6.0 > room:
		rows.pop_back()
	return rows


static func brief_fit(heights: Array, chrome: float, room: float) -> int:
	## How many of the arrival card's lines (each `heights[i]` tall, top first: most pressing first) fit in `room`
	## with the card's own `chrome` (its edges and its keys); at least one, the card's first line, always.
	var used := chrome
	var n := 0
	for hh in heights:
		if n > 0 and used + float(hh) > room:
			break
		used += float(hh)
		n += 1
	return n


static func fog_alpha(night: float) -> float:
	## How far past sight the map dims: a soft 0.28 by day, so the neighbourhood around you stays airy and warm,
	## deepening to 0.45 with the night (night_shade's 0 to 0.42).
	return lerpf(0.28, 0.45, clampf(night / 0.42, 0.0, 1.0))


func _draw_fog(centre: Vector2, clear: float, fade: float, alpha: float, size: Vector2, dark := 1.0) -> void:
	## The map in full light to `clear` pixels from `centre`, dimming to `alpha` over the next `fade` and beyond:
	## a warm forest shade by day (`dark` 0), night blue by night (1).
	var far := size.length() + clear + fade  # past every corner of the screen
	var shade := Color(0.09, 0.11, 0.05).lerp(Color(0.03, 0.04, 0.08), clampf(dark, 0.0, 1.0))
	var c0 := Color(shade, 0.0)
	var c1 := Color(shade, alpha)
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


func _draw_tags(tags: Array) -> void:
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
		draw_string(font, box.position + Vector2(5, fs + 1), t[0], HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(1, 0.97, 0.88))


func _map_view() -> Rect2:
	return Rect2(0, 0, player.map_w, get_viewport_rect().size.y - 30)  # the map's column above its hint line


func _draw_bubbles() -> void:
	## V3: each line over its speaker for BUBBLE_S seconds, fading out; a line to you is warm yellow. (The panels'
	## bubbles; the clean view draws its own, _draw_game_bubbles.)
	var now := Time.get_ticks_msec() / 1000.0
	player.bubbles = player.bubbles.filter(func(b): return now - b["born"] < float(b.get("life", BUBBLE_S)))
	var font := ThemeDB.fallback_font
	var fs := 13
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
		if text.length() > 90:
			text = text.substr(0, 88) + "\u2026"
		var w := minf(font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x, 200.0)
		var lines := font.get_multiline_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, w, fs)
		var box := Rect2(drawn_at[b["who"]] - Vector2(w / 2.0 + 6, lines.y + 14), Vector2(w + 12, lines.y + 8))
		box.position.x = clampf(box.position.x, 4.0, player.map_w - box.size.x - 4.0)
		var y0 := box.position.y
		for other in placed:  # stack upward past any bubble already drawn, never over it
			if box.grow(2).intersects(other):
				box.position.y = other.position.y - box.size.y - 4
		placed.append(box)
		var stacked := box.position.y != y0  # a stacked bubble's tail would cross the ones below it
		var fill := Color(1.0, 0.93, 0.62, 0.95 * alpha) if b["to_me"] else (Color(0.86, 0.93, 1.0, 0.95 * alpha) if b["mine"] else Color(1, 1, 1, 0.95 * alpha))
		var tip: Vector2 = drawn_at[b["who"]] - Vector2(0, 4)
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
