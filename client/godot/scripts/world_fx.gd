# The clean view's light and small effects (Lane 4 slice B): the colour of the hour over the map, lit windows and
# chimney smoke at dusk, pools of lantern light, and the words that rise off a body when something changes hands.
# Drawing only, and each a function of the hour, the time and a place's name: a lit window or a smoking chimney
# says nothing about who is home or asleep (that would show the player what its body cannot see).
extends RefCounted

const MORNING := Color(1.0, 0.8, 0.46)
const DUSK := Color(1.0, 0.58, 0.26)
const NIGHT := Color(0.16, 0.2, 0.52)
const LAMP := Color(1.0, 0.78, 0.42)
const CALLOUT := {"food": Color(0.55, 0.9, 0.45), "coin": Color(1.0, 0.84, 0.36), "promise": Color(0.56, 0.8, 1.0),
		"broken": Color(1.0, 0.5, 0.45), "good": Color(0.55, 0.9, 0.45), "bad": Color(1.0, 0.5, 0.45),
		"goods": Color(0.95, 0.82, 0.42),  # economy-1: goods made or used, a warm sunlit amber
		"remedy": Color(0.52, 0.92, 0.78), "stall": Color(1.0, 0.84, 0.36), "price": Color(1.0, 0.94, 0.76)}  # Lane 7 slice C
const CREAM := Color(1.0, 0.96, 0.86)

static var _tex := {}


static func _art(name: String) -> Texture2D:
	## As Art.tex (art.gd preloads this file, so it can't be preloaded back): an imported image, or the file.
	if not _tex.has(name):
		var path := "res://art/%s.png" % name
		if ResourceLoader.exists(path):
			_tex[name] = load(path)
		else:
			var img := Image.load_from_file(ProjectSettings.globalize_path(path))
			_tex[name] = ImageTexture.create_from_image(img) if img != null else null
	return _tex[name]


static func _smooth(a: float, b: float, x: float) -> float:
	return smoothstep(a, b, x)


static func grade(hour: float) -> Dictionary:
	## The hour's light: {tint: a colour laid over the map, dark: how far into the night 0..1, glow: how lit the
	## windows and lanterns are 0..1}. Full day (8:30 to 16:30) is exactly no tint at all.
	hour = fposmod(hour, 24.0)
	if hour >= 8.5 and hour <= 16.5:
		return {"tint": Color(0, 0, 0, 0), "dark": 0.0, "glow": 0.0}
	if hour > 5.5 and hour < 8.5:  # morning: a soft gold that thins to nothing
		var t := (hour - 5.5) / 3.0
		return {"tint": Color(MORNING, 0.14 * (1.0 - _smooth(0.0, 1.0, t))), "dark": 0.0, "glow": 1.0 - _smooth(5.5, 7.0, hour)}
	if hour > 16.5 and hour < 19.5:  # dusk: amber deepening, the lamps coming on
		var t := (hour - 16.5) / 3.0
		return {"tint": Color(DUSK, 0.18 * _smooth(0.0, 1.0, t)), "dark": 0.0, "glow": _smooth(16.5, 19.5, hour)}
	# night, 19:30 to 5:30: from the dusk's amber into indigo, and back toward the morning's gold before dawn
	var into := _smooth(19.5, 21.0, hour) if hour >= 19.5 else 1.0
	var out := 1.0 - _smooth(4.5, 5.5, hour) if hour <= 5.5 else 1.0
	var k := minf(into, out)
	var from: Color = DUSK if hour >= 19.5 else MORNING
	var a: float = lerpf(0.18 if hour >= 19.5 else 0.14, 0.34, k)
	return {"tint": Color(from.lerp(NIGHT, k), a), "dark": k, "glow": 1.0}


static func overlay(ci: CanvasItem, screen: Vector2, hour: float) -> void:
	## The hour's tint over everything under the words: nothing at all by full day.
	var g := grade(hour)
	var tint: Color = g["tint"]
	if tint.a > 0.0:
		ci.draw_rect(Rect2(Vector2.ZERO, screen), tint)


static func lamp(home_name: String) -> float:
	## How warm a home's lamp burns, steady by its name: 0.75 to 1.0.
	return 0.75 + float(absi(hash(home_name + "~lamp")) % 26) / 100.0


static func window_glow(ci: CanvasItem, rect: Rect2, home_name: String, hour: float) -> void:
	## A home's lit windows over its cottage drawn in `rect`, from the hour and the home's name only.
	var a: float = float(grade(hour)["glow"]) * lamp(home_name)
	if a <= 0.01:
		return
	var t := _art("cottage_glow")
	if t != null:
		ci.draw_texture_rect(t, rect, false, Color(1, 1, 1, a))
		return
	var at := rect.position + rect.size * Vector2(0.33, 0.64)
	for i in 4:
		ci.draw_circle(at, rect.size.x * (0.22 - i * 0.05), Color(LAMP, a * 0.12 * (i + 1)))


static func smoke(ci: CanvasItem, at: Vector2, t: float, seed_val: int, scale := 1.0, alpha := 1.0) -> void:
	## Four soft puffs rising from a chimney's top at `at`, drifting up and a little right, a function of the time
	## and a seed only. `scale`: the size of the map's pixels.
	for i in 4:
		var age := fposmod(t * 0.28 + float(i) * 0.25 + float(absi(seed_val) % 100) / 100.0, 1.0)
		var sway := sin(t * 1.3 + float(i) * 1.9 + float(seed_val % 17)) * 2.0
		var p := at + Vector2(age * 9.0 + sway * age, -age * 30.0) * scale
		var r := (2.0 + age * 5.0) * scale
		var fade := minf(age / 0.15, 1.0) * (1.0 - age)
		ci.draw_circle(p + Vector2(0.6, 0.6) * scale, r, Color(0.55, 0.52, 0.5, 0.18 * fade * alpha))
		ci.draw_circle(p, r, Color(0.96, 0.93, 0.86, 0.42 * fade * alpha))


static func lantern_pool(ci: CanvasItem, at: Vector2, radius: float, alpha: float) -> void:
	## Warm light around a lantern (or your own body by night): soft rings, brightest at the middle.
	if alpha <= 0.01:
		return
	ci.draw_set_transform(at, 0.0, Vector2(1.0, 0.6))  # on the ground, seen from above and ahead
	for i in 5:
		var f := 1.0 - float(i) / 5.0
		ci.draw_circle(Vector2.ZERO, radius * f, Color(LAMP, alpha * 0.06 * (1.0 + float(i) * 0.4)))
	ci.draw_set_transform(Vector2.ZERO)


static func callout(ci: CanvasItem, font: Font, at: Vector2, text: String, kind: String, age: float, size := 16) -> void:
	## A word rising from `at` and fading, coloured by what it is about: food green, coin gold, a promise sky blue,
	## a broken one coral, goods amber, anything else cream. `age` in seconds; gone after 1.8.
	if age < 0.0 or age >= 1.8 or font == null:
		return
	var rise := 1.0 - pow(1.0 - clampf(age / 1.8, 0.0, 1.0), 3.0)
	var a := clampf((1.8 - age) / 0.4, 0.0, 1.0) * clampf(age / 0.1, 0.0, 1.0)
	var col: Color = CALLOUT.get(kind, CREAM)
	var p := at - Vector2(font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x / 2.0, 26.0 * rise)
	for d in [Vector2(-1, 0), Vector2(1, 0), Vector2(0, -1), Vector2(0, 1), Vector2(1, 2)]:
		ci.draw_string(font, p + d, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, Color(0.12, 0.08, 0.1, 0.85 * a))
	ci.draw_string(font, p, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, Color(col, a))
