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


# ---------------------------------------------------------------------------------------------------------------------
# Client Track 1: game feel. Short effects that answer a change at once and leave quickly (Jonasson and Purho, "Juice
# it or lose it", 2012; Swink, "Game Feel", 2008): a burst of chaff, chips or embers off a body at work, a coin or a
# good flying from one hand to another and landing with a sparkle, a brass ring and rising stars when a promise is
# kept or a task is done. They live in an object (one per view: `var fx := WorldFX.new()`), age in update(dt) and are
# drawn by draw(canvas), every particle a function of its effect's spawn and age: nothing is allocated per frame and
# nothing random is drawn. The static functions above need no object, as before.
const BURST_S := 0.55        # a work burst's life
const TRANSFER_S := 0.6      # a transfer's flight
const LAND_S := 0.3          # ... and its sparkle ring after it lands
const CELEBRATE_S := 0.85
const FX_MAX := 48           # live effects at most: a flood of events drops its oldest, never piles up
const GRAVITY := 260.0       # px/s² at scale 1: light, so the bits arc instead of dropping
const BURST_COLS := {"farm": [Color(0.96, 0.84, 0.42), Color(0.64, 0.84, 0.36), Color(0.88, 0.72, 0.3)],
		"woods": [Color(0.74, 0.52, 0.3), Color(0.9, 0.72, 0.48), Color(0.56, 0.37, 0.22)],
		"workshop": [Color(1.0, 0.74, 0.3), Color(1.0, 0.52, 0.18), Color(1.0, 0.9, 0.56)],
		"brass": [Color(0.95, 0.8, 0.42), Color(1.0, 0.93, 0.64), Color(0.82, 0.64, 0.3)]}
const AMBIENT_MOTES := 22    # pollen by day
const AMBIENT_FLIES := 14    # fireflies by night
const _FAMILIES := [["farm", ["field", "farm", "crop", "plot", "wheat", "grain", "garden", "orchard", "harvest", "food"]],
		["woods", ["wood", "tree", "timber", "lumber", "log", "forest"]],
		["workshop", ["workshop", "craft", "forge", "anvil", "smith", "bench", "tool"]]]
const _CROSS := [Vector2(-1, 0), Vector2(1, 0), Vector2(0, -1), Vector2(0, 1)]  # const: iterated, never rebuilt per frame

var _fx: Array = []          # live effects: {type: 0 burst, 1 transfer, 2 celebrate, age, life, a, b, col, seed, scale, kind, label}
var _seq := 0                # effects spawned so far: each its own seed


static func _hash(a: int, b: int) -> int:
	## A steady 31-bit hash of two integers (as art.gd's _mix): integer arithmetic only, the same everywhere.
	var h: int = ((a * 73856093) ^ (b * 19349663) ^ 83492791) & 0x7FFFFFFF
	h = ((h ^ (h >> 15)) * 0x2C1B3C6D) & 0x7FFFFFFF
	h = ((h ^ (h >> 12)) * 0x297A2D39) & 0x7FFFFFFF
	return h ^ (h >> 15)


static func _unit(i: int, salt: int) -> float:
	## A steady number in 0..1 for an index and a salt.
	return float(_hash(i, salt) % 10007) / 10007.0


static func burst_family(kind: String) -> String:
	## Which bits a kind of work throws (BURST_COLS): "farm" (a field, crops, a plot), "woods" (timber, a tree),
	## "workshop" (a forge, a craft bench) or "brass" for anything else, as art.gd source_frame reads a kind.
	var k := kind.to_lower()
	for row in _FAMILIES:
		for w in row[1]:
			if k.find(w) != -1:
				return row[0]
	return "brass"


func add_work_burst(pos: Vector2, kind: String, scale := 1.0) -> void:
	## 5 to 7 crisp pixel bits flung up off `pos` and arcing back down over BURST_S: gold and green chaff off a
	## field, warm chips off timber, amber embers off a workshop, brass sparks off anything else. `scale`: the
	## map's pixels against the art's (1 at 32 px a tile).
	_push({"type": 0, "age": 0.0, "life": BURST_S, "a": pos, "b": pos, "col": Color.WHITE, "seed": _next_seed(),
			"scale": maxf(scale, 0.25), "kind": burst_family(kind), "label": ""})


func add_transfer(from_pos: Vector2, to_pos: Vector2, kind: String, label: String = "", scale := 1.0) -> void:
	## A coin (kind "coin"), an apple ("food") or a good's gem (anything else, in its CALLOUT colour) flying from
	## `from_pos` to `to_pos` along a smooth arc over TRANSFER_S, two fading ghosts behind it and `label` over it,
	## then a soft sparkle ring where it lands.
	var col: Color = CALLOUT.get(kind, CALLOUT["goods"])
	_push({"type": 1, "age": 0.0, "life": TRANSFER_S + LAND_S, "a": from_pos, "b": to_pos, "col": col, "seed": _next_seed(),
			"scale": maxf(scale, 0.25), "kind": kind, "label": label})


func add_celebrate(pos: Vector2, color: Color = Color(0.95, 0.78, 0.32), scale := 1.0) -> void:
	## A warm brass ring spreading on the ground round `pos` and six pixel stars rising off it over CELEBRATE_S:
	## a promise kept, a task done.
	_push({"type": 2, "age": 0.0, "life": CELEBRATE_S, "a": pos, "b": pos, "col": color, "seed": _next_seed(),
			"scale": maxf(scale, 0.25), "kind": "", "label": ""})


func _push(e: Dictionary) -> void:
	if _fx.size() >= FX_MAX:
		_fx.pop_front()
	_fx.append(e)


func _next_seed() -> int:
	_seq += 1
	return _hash(_seq, 0x0B57)


func update(dt: float) -> void:
	## Ages every live effect by `dt` seconds and lets go of those that are done, in place.
	var keep := 0
	for i in _fx.size():
		var e: Dictionary = _fx[i]
		e["age"] = float(e["age"]) + maxf(dt, 0.0)
		if float(e["age"]) < float(e["life"]):
			_fx[keep] = e
			keep += 1
	_fx.resize(keep)


func active_count() -> int:
	return _fx.size()


func clear() -> void:
	_fx.clear()


func draw(canvas: CanvasItem, font: Font = null) -> void:
	## Every live effect at its age, in the order they came: over the map, under the words.
	for e in _fx:
		match int(e["type"]):
			0:
				_draw_burst(canvas, e)
			1:
				_draw_transfer(canvas, e, font)
			2:
				_draw_celebrate(canvas, e)


static func _px(ci: CanvasItem, at: Vector2, side: float, col: Color) -> void:
	## One crisp square pixel of the effects, `side` across, centred on the screen pixel nearest `at`.
	ci.draw_rect(Rect2((at - Vector2(side, side) * 0.5).round(), Vector2(side, side)), col)


static func _draw_burst(ci: CanvasItem, e: Dictionary) -> void:
	var age: float = e["age"]
	var sc: float = e["scale"]
	var seed_val: int = e["seed"]
	var cols: Array = BURST_COLS.get(e["kind"], BURST_COLS["brass"])
	var a: Vector2 = e["a"]
	var fade := 1.0 - smoothstep(BURST_S * 0.55, BURST_S, age)
	for i in 5 + seed_val % 3:
		var h := _hash(seed_val, i)
		var ang := deg_to_rad(-150.0 + float(h % 120))  # up and out, never straight down
		var speed := (52.0 + float((h >> 7) % 46)) * sc
		var p := a + Vector2(cos(ang), sin(ang)) * speed * age + Vector2(0.0, 0.5 * GRAVITY * sc * age * age)
		var side := maxf(1.0, roundf((2.0 + float((h >> 13) % 2)) * sc))
		var col: Color = cols[(h >> 17) % cols.size()]
		_px(ci, p, side, Color(col, fade))


static func _arc_at(a: Vector2, b: Vector2, f: float, sc: float) -> Vector2:
	## Where a transfer is at `f` (0..1) of its flight: eased along the line, lifted on a parabola over it.
	var e := f * f * (3.0 - 2.0 * f)
	var lift := clampf(a.distance_to(b) * 0.35, 18.0 * sc, 80.0 * sc)
	return a.lerp(b, e) + Vector2(0.0, -lift * 4.0 * e * (1.0 - e))


static func _draw_pip(ci: CanvasItem, p: Vector2, kind: String, col: Color, sc: float, alpha: float, whole: bool) -> void:
	## What a transfer carries: the coin or apple icon, or a little faceted gem of the good's colour; a ghost
	## (`whole` false) is a plain pixel of its colour.
	var u := maxf(1.0, roundf(sc * 1.5))
	if not whole:
		_px(ci, p, u * 2.0, Color(col, alpha * 0.6))
		return
	var icon: Texture2D = _art("icon_" + kind) if kind == "coin" or kind == "food" else null
	if icon != null:
		var side := roundf(12.0 * sc)
		ci.draw_texture_rect(icon, Rect2((p - Vector2(side, side) * 0.5).round(), Vector2(side, side)), false, Color(1, 1, 1, alpha))
		return
	var q := p.round()
	ci.draw_rect(Rect2(q + Vector2(-u, -u * 2.0), Vector2(u * 2.0, u * 4.0)), Color(col.darkened(0.35), alpha))
	ci.draw_rect(Rect2(q + Vector2(-u * 2.0, -u), Vector2(u * 4.0, u * 2.0)), Color(col.darkened(0.35), alpha))
	ci.draw_rect(Rect2(q + Vector2(-u, -u), Vector2(u * 2.0, u * 2.0)), Color(col, alpha))
	ci.draw_rect(Rect2(q + Vector2(-u, -u), Vector2(u, u)), Color(col.lightened(0.5), alpha))


static func _draw_transfer(ci: CanvasItem, e: Dictionary, font: Font) -> void:
	var age: float = e["age"]
	var sc: float = e["scale"]
	var a: Vector2 = e["a"]
	var b: Vector2 = e["b"]
	var col: Color = e["col"]
	if age < TRANSFER_S:
		for k in range(2, -1, -1):  # two fading ghosts a moment behind, then the pip itself: a trail without a list
			var tk := age - float(k) * 0.04
			if tk >= 0.0:
				_draw_pip(ci, _arc_at(a, b, tk / TRANSFER_S, sc), str(e["kind"]), col, sc, 1.0 - float(k) * 0.35, k == 0)
		var label := str(e["label"])
		if label != "":
			var f: Font = font if font != null else ThemeDB.fallback_font
			var fs := int(roundf(12.0 * clampf(sc, 0.75, 2.0)))
			var la := clampf(age / 0.08, 0.0, 1.0) * clampf((TRANSFER_S - age) / 0.15, 0.0, 1.0)
			var at := _arc_at(a, b, age / TRANSFER_S, sc) - Vector2(f.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x / 2.0, 9.0 * sc)
			for d in _CROSS:
				ci.draw_string(f, at + d, label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(0.12, 0.08, 0.1, 0.85 * la))
			ci.draw_string(f, at, label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(CREAM, la))
		return
	var g := clampf((age - TRANSFER_S) / LAND_S, 0.0, 1.0)  # landed: a sparkle ring opening and fading
	var r := (3.0 + 12.0 * (1.0 - pow(1.0 - g, 3.0))) * sc
	var fade := 1.0 - g
	ci.draw_arc(b, r, 0.0, TAU, 20, Color(col.lightened(0.3), 0.8 * fade), maxf(1.0, 1.6 * sc), true)
	for i in 4:
		var d := Vector2.from_angle(PI * 0.25 + PI * 0.5 * float(i))
		_px(ci, b + d * r * 1.2, maxf(1.0, roundf(1.5 * sc)), Color(1.0, 0.97, 0.84, fade))


static func _draw_celebrate(ci: CanvasItem, e: Dictionary) -> void:
	var age: float = e["age"]
	var f := clampf(age / CELEBRATE_S, 0.0, 1.0)
	var sc: float = e["scale"]
	var col: Color = e["col"]
	var a: Vector2 = e["a"]
	var seed_val: int = e["seed"]
	var grow := 1.0 - pow(1.0 - f, 3.0)
	var fade := pow(1.0 - f, 1.4)
	ci.draw_set_transform(a, 0.0, Vector2(1.0, 0.5))  # on the ground, as the rings at people's feet
	ci.draw_circle(Vector2.ZERO, (6.0 + 26.0 * grow) * sc, Color(col, 0.1 * fade))
	ci.draw_arc(Vector2.ZERO, (6.0 + 28.0 * grow) * sc, 0.0, TAU, 36, Color(col, 0.9 * fade), maxf(2.0, (6.0 - 4.0 * f) * sc), true)
	ci.draw_set_transform(Vector2.ZERO)
	var u := maxf(1.0, roundf(sc * 1.5))
	for i in 6:  # six pixel stars rising off the ring, twinkling as they go
		var h := _hash(seed_val, i)
		var ang := TAU * float(i) / 6.0 + float(h % 60 - 30) / 100.0
		var out := (8.0 + 16.0 * grow) * sc
		var rise := (10.0 + float((h >> 6) % 14)) * sc * grow * 2.2
		var p := a + Vector2(cos(ang) * out, sin(ang) * out * 0.5 - rise)
		var tw := 0.6 + 0.4 * sin(age * 26.0 + float(i) * 1.7)
		var c := Color(col.lightened(0.35), fade * tw)
		_px(ci, p, u, Color(1.0, 0.98, 0.88, fade))
		for d in _CROSS:
			_px(ci, p + d * u * (1.0 + roundf(tw)), u, c)


static func draw_ambient(canvas: CanvasItem, view_rect: Rect2, t: float, night_weight: float) -> void:
	## The air over the meadow at time `t` (seconds), over the ground and under the words: by day a few warm motes of
	## pollen drifting on the breeze, from dusk (`night_weight`, 0 day .. 1 deep night, past 0.35) soft golden
	## fireflies pulsing low over the grass. Faint on purpose: atmosphere, never a signal. Every mote a function of
	## its index and `t` only: nothing allocated, nothing random. `view_rect`: the part of the canvas to fill (the
	## screen, for motes that keep to the view; one moved with the camera, for motes that keep to the world).
	if view_rect.size.x <= 0.0 or view_rect.size.y <= 0.0:
		return
	var w := view_rect.size.x
	var h := view_rect.size.y
	var o := view_rect.position
	var u := maxf(1.0, roundf(h / 400.0))  # a mote's pixel: 2 on an 800 px screen
	var edge := maxf(24.0, w * 0.04)
	var by_day := 1.0 - smoothstep(0.2, 0.5, night_weight)
	if by_day > 0.01:
		for i in AMBIENT_MOTES:
			var hs := _unit(i, 3)
			var x := fposmod(_unit(i, 1) * w + t * (5.0 + 9.0 * hs) * u + sin(t * 0.6 + float(i) * 1.3) * 7.0 * u, w)
			var y := fposmod(_unit(i, 2) * h - t * (2.0 + 3.0 * _unit(i, 4)) * u + sin(t * 0.9 + float(i) * 2.1) * 5.0 * u, h)
			var near_edge := clampf(minf(minf(x, w - x), minf(y, h - y)) / edge, 0.0, 1.0)  # no pop where it wraps
			var a := by_day * near_edge * (0.16 + 0.14 * (0.5 + 0.5 * sin(t * (1.1 + hs) + float(i) * 2.3)))
			_px(canvas, o + Vector2(x, y), u * (2.0 if i % 5 == 0 else 1.0), Color(1.0, 0.96, 0.78, a))
	var by_night := smoothstep(0.35, 0.6, night_weight)
	if by_night > 0.01:
		for i in AMBIENT_FLIES:
			var hs := _unit(i, 7)
			var x := fposmod(_unit(i, 5) * w + sin(t * 0.23 * (1.0 + hs) + float(i)) * w * 0.05 + sin(t * 0.9 + float(i) * 2.3) * 12.0 * u, w)
			var y := fposmod(h * (0.3 + 0.65 * _unit(i, 6)) + cos(t * 0.19 * (1.0 + hs) + float(i) * 1.7) * h * 0.04 + sin(t * 1.3 + float(i)) * 7.0 * u, h)
			var a := by_night * pow(maxf(0.0, sin(t * (0.8 + 0.9 * hs) + float(i) * 1.9)), 3.0)
			if a < 0.02:
				continue
			var p := o + Vector2(x, y)
			canvas.draw_circle(p, 7.0 * u, Color(1.0, 0.88, 0.42, 0.1 * a))
			canvas.draw_circle(p, 3.5 * u, Color(1.0, 0.92, 0.5, 0.22 * a))
			_px(canvas, p, u, Color(1.0, 0.98, 0.72, 0.95 * a))
