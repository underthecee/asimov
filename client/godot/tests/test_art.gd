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
}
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
	if bad.is_empty():
		print("art: ok (%d pictures at their sizes, looks, facing, the hour's light, night_shade, unknown things)" % SIZES.size())
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
