# Headless, no server:  godot --headless --path client/godot --script res://tests/test_art.gd
# The art's contract (Lane 4 slice B): every picture make_art.py writes loads at its size, a villager's looks are
# the frozen formula the entry page shares, and the hour's light leaves full day untouched.
extends SceneTree

const Art := preload("res://scripts/art.gd")
const WorldFX := preload("res://scripts/world_fx.gd")
const MapView := preload("res://scripts/map_view.gd")

const SIZES := {
	"char_base": Vector2i(256, 160), "char_skin": Vector2i(256, 160), "char_tunic": Vector2i(256, 160),
	"char_hair_0": Vector2i(256, 160), "char_hair_1": Vector2i(256, 160), "char_hair_2": Vector2i(256, 160),
	"person_base": Vector2i(32, 32), "person_skin": Vector2i(32, 32), "person_tunic": Vector2i(32, 32),
	"person_hair_0": Vector2i(32, 32), "person_hair_1": Vector2i(32, 32), "person_hair_2": Vector2i(32, 32),
	"villager_base": Vector2i(32, 32), "villager_tint": Vector2i(32, 32),
	"portrait_base": Vector2i(320, 64), "portrait_skin": Vector2i(320, 64), "portrait_tunic": Vector2i(320, 64),
	"portrait_hair_0": Vector2i(320, 64), "portrait_hair_1": Vector2i(320, 64), "portrait_hair_2": Vector2i(320, 64),
	"emote": Vector2i(176, 16), "things": Vector2i(80, 16), "goods": Vector2i(48, 16), "map_icons": Vector2i(112, 16),
	"cottage_base": Vector2i(96, 96), "cottage_roof": Vector2i(96, 96), "cottage_glow": Vector2i(96, 96),
	"stall": Vector2i(64, 64), "well": Vector2i(48, 48), "workshop": Vector2i(96, 96), "fence": Vector2i(32, 32),
	"tree_trunk": Vector2i(64, 80), "tree_crown": Vector2i(64, 80), "lantern": Vector2i(16, 32),
	"things_hd": Vector2i(160, 32), "props": Vector2i(96, 32), "edge_dirt": Vector2i(64, 32), "curb_cobble": Vector2i(64, 32),
	"path_tile": Vector2i(32, 32),
	"grass": Vector2i(32, 32), "soft_grass_0": Vector2i(32, 32), "soft_grass_1": Vector2i(32, 32),
	"soft_grass_2": Vector2i(32, 32), "soft_grass_3": Vector2i(32, 32), "soft_grass_4": Vector2i(32, 32),
	"dirt": Vector2i(32, 32), "soft_dirt": Vector2i(32, 32), "cobble": Vector2i(32, 32), "soft_cobble": Vector2i(32, 32),
	"woodsfloor": Vector2i(32, 32), "soft_woods": Vector2i(32, 32), "crops": Vector2i(32, 32),
	"parchment": Vector2i(48, 48), "map_pin": Vector2i(16, 24),
	"icon_food": Vector2i(16, 16), "icon_coin": Vector2i(16, 16), "icon_sun": Vector2i(16, 16), "icon_moon": Vector2i(16, 16),
	"sources": Vector2i(128, 32), "meadow_props": Vector2i(160, 32),  # Client Track 1: work sources, the meadow's dressing
}
# Client Track 1: the arrival fixture's map (tests/fixtures/arrival-welcome.json, world.map), in tiles, for the meadow
const PLACES := {"field": {"anchor": [0, 40], "rect": [-15, 32, 30, 16]}, "home_0": {"anchor": [-20, -20], "rect": [-23, -23, 6, 6]},
		"home_1": {"anchor": [-12, -20], "rect": [-15, -23, 6, 6]}, "market": {"anchor": [14, 0], "rect": [10, -3, 8, 6]},
		"plaza": {"anchor": [0, 0], "rect": [-5, -5, 10, 10]}, "woods": {"anchor": [0, -40], "rect": [-20, -48, 40, 16]},
		"workshop": {"anchor": [-14, 0], "rect": [-18, -3, 8, 6]}}
const LOOKS := {0: [1, 0, 4], 1: [0, 2, 1], 2: [3, 0, 3], 3: [2, 0, 0], 4: [1, 1, 2], 5: [0, 0, 4], 29: [0, 0, 1], 99: [2, 1, 0]}

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	for name in SIZES:
		var t := Art.tex(name)
		check(t != null, "%s.png doesn't load" % name)
		if t != null:
			check(Vector2i(t.get_width(), t.get_height()) == SIZES[name], "%s.png is %dx%d, not %s" % [name, t.get_width(), t.get_height(), SIZES[name]])
	for id in LOOKS:
		var lk := Art.look(id)
		check([lk["skin"], lk["style"], lk["hair"]] == LOOKS[id], "look(%d) is %s, not %s" % [id, lk, LOOKS[id]])
	check(Art.facing_of(Vector2.ZERO) == 0 and Art.facing_of(Vector2(0, 1)) == 0 and Art.facing_of(Vector2(-1, 0.2)) == 1
			and Art.facing_of(Vector2(2, -1)) == 2 and Art.facing_of(Vector2(0.1, -1)) == 3, "facing_of picks the wrong row")
	check(Art.EXPR.size() == 5 and Art.EMOTES.size() == 11 and Art.EMOTES["sick"] == 10 and Art.GOODS.size() == 3 and Art.THINGS.size() == 5 and Art.MAP_ICONS.size() == 7, "a sheet's names changed")
	var g := WorldFX.grade(10.0)
	check((g["tint"] as Color).a == 0.0 and g["dark"] == 0.0 and g["glow"] == 0.0, "10:00 isn't plain daylight: %s" % [g])
	for h in [5.6, 7.0, 8.4]:
		check((WorldFX.grade(h)["tint"] as Color).a <= 0.14 + 1e-5, "the morning's tint at %s is too strong" % h)
	for h in [16.6, 18.0, 19.4]:
		check((WorldFX.grade(h)["tint"] as Color).a <= 0.18 + 1e-5, "the dusk's tint at %s is too strong" % h)
	for h in [19.6, 23.0, 2.0, 5.4]:
		check((WorldFX.grade(h)["tint"] as Color).a <= 0.34 + 1e-5 and WorldFX.grade(h)["glow"] == 1.0, "the night at %s is wrong" % h)
	check(WorldFX.grade(17.0)["glow"] < WorldFX.grade(19.0)["glow"], "the lamps don't come on through dusk")
	check(WorldFX.lamp("home_3") == WorldFX.lamp("home_3") and WorldFX.lamp("home_3") >= 0.75 and WorldFX.lamp("home_3") <= 1.0, "a home's lamp isn't steady")
	var shades := {0.0: 0.42, 6.0: 0.28, 7.0: 0.0, 12.0: 0.0, 19.75: 0.21, 22.0: 0.42}
	for h in shades:
		check(is_equal_approx(MapView.night_shade(h), shades[h]), "night_shade(%s) is %s, not %s" % [h, MapView.night_shade(h), shades[h]])
	# Lane 7 slice C: the field's crops ripen in place, and green always leads
	check(Art.crop_tint(3, 4, 5) == Art.crop_tint(3, 4, 5), "crop_tint isn't steady")
	var seen := {}
	var by_day := {}
	var crop_img := Art.tex("crops").get_image()
	var leaf := Color.BLACK  # the greenest pixel of the crops tile
	for py in crop_img.get_height():
		for px in crop_img.get_width():
			var p := crop_img.get_pixel(px, py)
			if p.g - p.r > leaf.g - leaf.r:
				leaf = p
	check((leaf.g - leaf.r) * 255.0 > 40.0, "no clearly green pixel in the crops tile")
	var worst := 999.0
	for y in 12:
		for x in 12:
			for d in 16:
				var c := Art.crop_tint(x, y, d)
				check(c.g == 1.0 and c.a == 1.0 and c.r >= 0.85 and c.r <= 1.20 and c.b >= 0.78 and c.b <= 0.98, "crop_tint(%d, %d, %d) is %s" % [x, y, d, c])
				seen[Vector2i(x, y)] = seen.get(Vector2i(x, y), {})
				seen[Vector2i(x, y)][c] = true
				by_day[d] = by_day.get(d, {})
				by_day[d][c] = true
				worst = minf(worst, (leaf.g * c.g - leaf.r * c.r) * 255.0)
				worst = minf(worst, (leaf.g * c.g - leaf.b * c.b) * 255.0)
	check(by_day.size() == 16 and by_day.values().all(func(v): return v.size() > 3), "the plots look alike on a day")
	check(seen.values().filter(func(v): return v.size() > 2).size() > 100, "a plot never ripens")
	check(Art.crop_tint(2, 2, 0) == Art.crop_tint(2, 2, 8) and Art.crop_tint(2, 2, -8) == Art.crop_tint(2, 2, 0), "the cycle isn't 8 days")
	check(worst > 30.0, "a tinted leaf of the crops tile isn't green enough for the clean-frame grass check: margin %s" % worst)
	var ci := Node2D.new()
	check(not Art.thing_icon(ci, "dragon", Rect2(0, 0, 16, 16)), "an unknown thing got a picture")
	# Pass 2: the buildings stand back to front among the people, each with its foot where its picture's is
	var yard := Rect2(0, 0, 192, 192)  # a home's 6 x 6 lot at 32 px a tile, close up
	var home := Art.home_rect("home_1", yard, Rect2(0, 0, 400, 400))
	var foot := home.position.y + home.size.y * Art.COTTAGE_FOOT
	check(foot > yard.position.y and foot < yard.get_center().y and home.position.y < yard.position.y,
			"the cottage isn't at the back of its yard, its roof over the lot's back edge: %s, foot %s" % [home, foot])
	check(home.size.y / (32.0 * 0.9) >= 2.5 and home.size.y / (32.0 * 0.9) <= 4.0, "the cottage isn't 2.5 to 4 villagers tall: %s" % home)
	var sp := Art.place_sprites("home_1", yard, 32.0, Rect2(0, 0, 400, 400))
	check(sp.size() == 3 and sp.all(func(e): return e.has("y") and e.has("rect") and e["draw"] is Callable), "a home's sprites: %s" % [sp])
	check(Art.place_sprites("market", Rect2(0, 0, 256, 192), 32.0, Rect2(0, 0, 400, 400)).size() == 3 + 1 + 4, "the market's stalls, barrels and lamps")
	check(Art.place_sprites("field", Rect2(0, 0, 256, 192), 32.0).is_empty(), "a field from afar has something standing on it")
	check(not Art.map_icon(ci, "moon", Rect2(0, 0, 16, 16)), "an unknown place got a mark")
	check(not Art.good_icon(ci, "unknown_good", Rect2(0, 0, 16, 16)), "an unknown good got a picture (it should get a badge)")
	var sb := Art.parchment_box()
	check(sb.texture != null and sb.get_texture_margin(SIDE_LEFT) == 16.0, "the parchment box has no 16 px edges")
	ci.free()
	check(SIZES.size() == 60, "the contract lists %d pictures, not 60" % SIZES.size())
	_check_sheets()
	_check_sources()
	var md := _check_meadow()
	_check_fx_steps()
	# economy-1: each good's picture draws (inside a draw, where drawing is allowed)
	var drawn := {}
	var canvas := Node2D.new()
	canvas.draw.connect(func():
		for good in ["wood", "tools", "remedy", "unknown_good"]:
			drawn[good] = Art.good_icon(canvas, good, Rect2(0, 0, 16, 16)))
	root.add_child(canvas)
	await process_frame
	await process_frame
	check(drawn == {"wood": true, "tools": true, "remedy": true, "unknown_good": false}, "the goods' pictures: %s" % [drawn])
	# Client Track 1: the sources, the well's water, the meadow, the air and the effects draw (inside a draw)
	var fx := WorldFX.new()
	fx.add_work_burst(Vector2(200, 200), "plot", 2.0)
	fx.add_transfer(Vector2(100, 300), Vector2(400, 300), "coin", "+2 coin", 2.0)
	fx.add_transfer(Vector2(100, 300), Vector2(140, 280), "wood", "", 2.0)
	fx.add_celebrate(Vector2(300, 300), Color(0.95, 0.78, 0.32), 2.0)
	var done := {}
	var to_screen := func(p: Vector2) -> Vector2: return (p - Vector2(-27, -52)) * 40.0
	var fx_canvas := Node2D.new()
	fx_canvas.draw.connect(func():
		done["sources"] = [Art.draw_source_sprite(fx_canvas, "woods", Vector2(64, 64), 0.5, 1.2, true),
				Art.draw_source_sprite(fx_canvas, "plot", Vector2(128, 64), 0.0, 1.2, false, true, 61.5, 9),
				Art.draw_source_sprite(fx_canvas, "dragon", Vector2(192, 64), 1.0, 0.0, false, false, 4.0)]
		Art.draw_well_shimmer(fx_canvas, Art.well_water(Rect2(0, 0, 96, 96)), 2.5, 96.0)
		Art.draw_well_shimmer(fx_canvas, Vector2(10, 10), 2.5, 8.0)  # too small to show: nothing
		Art.draw_meadow(fx_canvas, md, to_screen, 40.0, Rect2(0, 0, 1280, 800))
		for i in 5:  # every effect at every stage of its life (0, 0.25 .. 1 s), then gone
			fx.draw(fx_canvas)
			fx.update(0.25)
		for nw in [0.0, 0.3, 0.5, 1.0]:
			WorldFX.draw_ambient(fx_canvas, Rect2(0, 0, 1280, 800), 12.5 + nw * 30.0, nw)
		WorldFX.draw_ambient(fx_canvas, Rect2(), 1.0, 1.0)  # no view: nothing
		done["fx"] = true)
	root.add_child(fx_canvas)
	await process_frame
	await process_frame
	check(done.get("sources") == [true, true, true], "the sources' pictures didn't draw: %s" % [done.get("sources")])
	check(done.get("fx", false), "the effects, the meadow or the well's water didn't draw")
	check(fx.active_count() == 0, "effects outlived their time in the draw: %d left" % fx.active_count())
	# Wave E C-EI (playtest §3.9): a picture with no file is null (its plain shapes are drawn) and loads no error
	check(Art.tex("woods") == null and Art.tex("soft_crops") == null and Art.tex("crops") != null, "missing art")
	if bad.is_empty():
		print("art: ok (%d pictures at their sizes, looks, facing, the hour's light, night_shade, unknown things, " % SIZES.size()
				+ "the sources' and meadow's sheets, %d meadow pieces steady and clear of places and paths, the effects)" % md.size())
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)



func _check_sheets() -> void:
	## Client Track 1: every frame of sources.png and meadow_props.png holds a picture standing on its foot row.
	for sheet in [["sources", Art.SOURCES, Art.SOURCE_FOOT], ["meadow_props", Art.MEADOW_PROPS, Art.MEADOW_FOOT]]:
		var t := Art.tex(sheet[0])
		if t == null:
			continue
		var img := t.get_image()
		var frames: Dictionary = sheet[1]
		check(frames.size() * 32 == img.get_width() and frames.values() == range(frames.size()), "%s's frames don't fill it: %s" % [sheet[0], frames])
		for kind in frames:
			var f := int(frames[kind])
			var opaque := 0
			var low := -1
			for y in 32:
				for x in 32:
					if img.get_pixel(f * 32 + x, y).a > 0.0:
						opaque += 1
						low = y
			check(opaque > 150, "%s's %s frame is nearly empty: %d pixels" % [sheet[0], kind, opaque])
			check(low >= int(float(sheet[2]) * 32.0) - 1, "%s's %s doesn't stand on its foot row: its lowest pixel is row %d" % [sheet[0], kind, low])


func _check_sources() -> void:
	## Client Track 1: which picture each kind of work gets, and how it's lit.
	var frames := {"field": 0, "plot": 0, "crops": 0, "Farm": 0, "tree": 1, "woods": 1, "timber": 1, "lumber": 1,
			"workshop": 2, "craft": 2, "forge": 2, "market": 3, "plaza": 3, "dragon": 3, "": 3}
	for kind in frames:
		check(Art.source_frame(kind) == frames[kind], "source_frame(%s) is %d, not %d" % [kind, Art.source_frame(kind), frames[kind]])
	check(Art.source_frame("quarry", "woods") == 1 and Art.source_frame("tree", "market") == 1 and Art.source_frame("quarry", "") == 3,
			"source_frame doesn't fall back on the place, or lets the place override a known kind")
	var spent := Art.source_look(0.0, 3.0, false)
	check(spent["spent"] and spent["breath"] == 0.0 and (spent["tint"] as Color).r < 0.8 and spent["ring"] == 0.0 and spent["halo"] == 0.0,
			"a spent source isn't still and dim: %s" % [spent])
	var breaths := {}
	for i in 20:
		var lk := Art.source_look(0.6, float(i) * 0.37, true, false, 7)
		check(lk["tint"] == Color.WHITE and lk["breath"] >= 0.0 and lk["breath"] <= 1.0 and lk["ring"] >= 0.68 and lk["ring"] <= 1.0
				and lk["halo"] > 0.0, "a source that can be worked isn't ringed: %s" % [lk])
		breaths[snappedf(lk["breath"], 0.01)] = true
	check(breaths.size() > 5, "a source holding something doesn't breathe")
	var hov := Art.source_look(0.6, 1.0, false, true)
	check(hov["ring"] == 1.0 and hov["halo"] > 0.8 and Art.source_look(0.6, 1.0, false)["ring"] == 0.0, "hovering doesn't light the ring: %s" % [hov])
	check(Art.source_look(0.6, 1.0, true, false, 3)["breath"] != Art.source_look(0.6, 1.0, true, false, 4)["breath"], "every source breathes together")
	check(Art.well_water(Rect2(0, 0, 48, 48)).is_equal_approx(Vector2(24, 31.5)) and Art.well_water(Rect2(10, 20, 96, 96)).is_equal_approx(Vector2(58, 83)),
			"the well's water isn't where well.png has it")


func _meadow_boxes(md: Array, tile: float) -> Array:
	var out := []
	for e in md:
		var tree: bool = e["tex"] == "tree"
		var size: Vector2 = (Vector2(2.0, 2.5) if tree else Vector2.ONE) * tile * (e["scale"] as Vector2)
		out.append(Rect2(e["pos"] - Vector2(size.x / 2.0, size.y * (Art.TREE_FOOT if tree else Art.MEADOW_FOOT)), size))
	return out


func _check_meadow() -> Array:
	## Client Track 1: the meadow's dressing is steady, varied, clear of every place by 22 px at 32 a tile and of
	## every path from the plaza, and the same spots whatever the units.
	var bounds := Rect2(-27, -52, 49, 104)  # the places' span, padded 4 tiles (map_view._draw_ground)
	var md := Art.meadow_dressing(PLACES, bounds, 1.0)
	check(md.size() >= 40, "the meadow is nearly bare: %d pieces" % md.size())
	check(md == Art.meadow_dressing(PLACES, bounds, 1.0) and var_to_str(md) == var_to_str(Art.meadow_dressing(PLACES.duplicate(true), bounds, 1.0)),
			"the meadow isn't steady")
	check(Art.meadow_dressing({}, Rect2(), 1.0).is_empty() and Art.meadow_dressing(PLACES, bounds, 0.0).is_empty(), "nothing to dress, yet dressed")
	var kinds := {}
	for e in md:
		kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
		check(bounds.has_point(e["pos"]) and e["scale"] is Vector2 and e["flip"] is bool, "a meadow piece is off the map or malformed: %s" % [e])
		if e["tex"] == "tree":
			check(e["kind"] == "tree" and e["frame"] == 0, "a meadow tree is malformed: %s" % [e])
		else:
			check(e["tex"] == "meadow_props" and Art.MEADOW_PROPS.get(e["kind"], -1) == e["frame"], "a meadow piece has the wrong frame: %s" % [e])
	check(kinds.size() >= 5 and kinds.has("tree") and kinds.has("flowers") and kinds.has("fern"), "the meadow isn't varied: %s" % [kinds])
	# the same map in the art's pixels (32 a tile), each place's rect and anchor given as a Rect2 and a Vector2
	var places_px := {}
	for name in PLACES:
		var r: Array = PLACES[name]["rect"]
		var a: Array = PLACES[name]["anchor"]
		places_px[name] = {"rect": Rect2(r[0] * 32.0, r[1] * 32.0, r[2] * 32.0, r[3] * 32.0), "anchor": Vector2(a[0], a[1]) * 32.0}
	var md_px := Art.meadow_dressing(places_px, Rect2(bounds.position * 32.0, bounds.size * 32.0), 32.0)
	var same := md_px.size() == md.size()
	for i in mini(md.size(), md_px.size()):
		same = same and (md_px[i]["pos"] as Vector2).is_equal_approx(md[i]["pos"] * 32.0) and md_px[i]["kind"] == md[i]["kind"]
	check(same, "the meadow moves with its units: %d pieces at 1 a tile, %d at 32" % [md.size(), md_px.size()])
	var hub := Vector2(PLACES["plaza"]["anchor"][0], PLACES["plaza"]["anchor"][1]) * 32.0
	var boxes := _meadow_boxes(md_px, 32.0)
	for i in md_px.size():
		for name in places_px:
			check(not (places_px[name]["rect"] as Rect2).grow(22.0).intersects(boxes[i]), "a meadow %s at %s is within 22 px of %s" % [md_px[i]["kind"], md_px[i]["pos"], name])
			if name != "plaza" and not name.begins_with("home"):
				var to: Vector2 = places_px[name]["anchor"]
				check(Geometry2D.get_closest_point_to_segment(md_px[i]["pos"], hub, to).distance_to(md_px[i]["pos"]) >= (Art.MEADOW_ROAD * 32.0 + 22.0),
						"a meadow %s at %s stands on the path to %s" % [md_px[i]["kind"], md_px[i]["pos"], name])
	var sp := Art.meadow_sprites(md, func(p: Vector2) -> Vector2: return (p - bounds.position) * 40.0, 40.0, Rect2(0, 0, 1280, 800))
	check(not sp.is_empty() and sp.size() < md.size() and sp.all(func(e): return e.has("y") and e.has("rect") and e["draw"] is Callable),
			"the meadow's sprites aren't clipped to the screen: %d of %d" % [sp.size(), md.size()])
	check(sp.filter(func(e): return e.get("occludes", false)).size() == sp.filter(func(e): return (e["rect"] as Rect2).size.y > 60.0).size(),
			"a meadow tree doesn't let whoever is behind it show through")
	return md


func _check_fx_steps() -> void:
	## Client Track 1: the game-feel effects come, age and go; a flood of them drops the oldest.
	var fx := WorldFX.new()
	check(fx.active_count() == 0, "a new effects layer isn't empty")
	fx.add_work_burst(Vector2(10, 10), "tree")
	fx.add_transfer(Vector2(10, 10), Vector2(90, 10), "food", "+1 food")
	fx.add_celebrate(Vector2(50, 50))
	check(fx.active_count() == 3, "the effects weren't added: %d" % fx.active_count())
	fx.update(0.3)
	check(fx.active_count() == 3, "an effect ended early: %d" % fx.active_count())
	fx.update(0.3)
	check(fx.active_count() == 2, "the work burst outlived %ss: %d live" % [WorldFX.BURST_S, fx.active_count()])
	fx.update(-5.0)
	check(fx.active_count() == 2, "time ran backwards for the effects")
	fx.update(1.0)
	check(fx.active_count() == 0, "the transfer or the celebration didn't end: %d live" % fx.active_count())
	for i in WorldFX.FX_MAX + 12:
		fx.add_work_burst(Vector2(i, 0), "forge")
	check(fx.active_count() == WorldFX.FX_MAX, "a flood of effects piled up: %d" % fx.active_count())
	fx.clear()
	check(fx.active_count() == 0, "clear left effects")
	var fams := {"plot": "farm", "Field plot": "farm", "tree": "woods", "timber": "woods", "forge": "workshop", "craft bench": "workshop", "quarry": "brass", "": "brass"}
	for k in fams:
		check(WorldFX.burst_family(k) == fams[k], "burst_family(%s) is %s, not %s" % [k, WorldFX.burst_family(k), fams[k]])
	var a := WorldFX.new()
	var b := WorldFX.new()
	for f in [a, b]:
		f.add_work_burst(Vector2(5, 5), "plot")
		f.add_celebrate(Vector2(6, 6))
	check(var_to_str(a._fx) == var_to_str(b._fx), "the same effects came out different: they must not draw from a random generator")
