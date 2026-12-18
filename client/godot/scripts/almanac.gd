# Aorangi Wave B (client progression; 03-client-ux-spec.md §2.1, 01-progression-architecture.md §7.1): the village's
# year and clock as a villager would read them, for the status plate's season clause, the village map's almanac
# strip, the tithe forecast and harvest day's custom. Pure static helpers that mirror the engine's own integer
# arithmetic line for line, so no number here is the client's guess:
#   season()        asiimov/narrate.py season(): its words, verbatim
#   is_winter()     sim_economy.py Economy._winter: yields[day % n] == 0
#   tithe()         Economy._tithe: max(0, coin - free) * rate_pct // 100; children and elders none
#   winter_order()  Economy._stock_for_winter's order: 3 meals x the coming winter's days x Economy._stock_share
# A `day`, wherever one is taken, is the engine's own: tick // ticks_per_day, 0 for Day 1 (day_index). Only
# day_of_year counts from 1, as the villagers count ("Day 3 of 7"). A year is welcome.world.year {yields, prices}
# and a tithe welcome.world.tithe {rate_pct, free} (03 §3.2); when either is absent every reader gives its empty
# answer (no clause, no tithe, no order), never a fallback guess. tests/test_almanac.gd holds each one against
# tests/fixtures/almanac.json, which make_almanac_fixture.py writes from the engine itself.
# draw_strip draws the almanac strip in shapes only (discs, hatching, a sheaf, a ring), so no glyph can go missing.
extends RefCounted

const Look := preload("res://scripts/game_look.gd")

const DAY := 144                       # asiimov.sim_base.TICKS_PER_DAY, where a caller has none
const NO_TITHE := ["child", "elder"]   # Economy._tithe: they give the chest nothing
const DEPENDANTS := ["child", "elder"] # Economy._stock_share: the family members a worker stocks for
const MEALS_A_DAY := 3                 # Economy._stock_for_winter: 3 a day, over the winter
const FORECAST_MIN := 1080             # the tithe forecast shows from 18:00 (03 §2.1: tick % 144 >= 108)

# narrate.season()'s words
const WINTER := "winter"
const HARVEST := "harvest day, the last before winter"
const GROWING := "the growing season"

# The hosted day's five clock chapters (01-progression-architecture.md §7.1) by minute of the day, as the engine
# counts minutes ((tick % per_day) * 1440 // per_day): [key, label, first minute, minute after the last]. At 144
# ticks a day: morning 08:00-11:50 (48-71), noon 12:00-13:00 (72-78), afternoon 13:10-17:50 (79-107), dusk
# 18:00-19:00 (108-114), evening 19:10-22:50 (115-137). Every other tick is the night.
const CHAPTERS := [
	["morning", "Morning", 480, 720],
	["noon", "Noon reckoning", 720, 790],
	["afternoon", "Afternoon", 790, 1080],
	["dusk", "Dusk reckoning", 1080, 1150],
	["evening", "Evening", 1150, 1380],
]
const NIGHT := ["night", "Night"]

# The almanac strip (on the village map's parchment)
const STRIP_MARK_MAX := 22.0   # a day's disc at most this wide
const STRIP_MARK_MIN := 6.0    # ... and no less
const STRIP_GAP := 8.0         # between two discs
const STRIP_PAD := 6.0         # room kept round the discs for today's ring
const STRIP_CAPTION_GAP := 4.0 # between the discs' ring room and the caption's top
const GROWING_FILL := Color(0.78, 0.85, 0.62)   # a growing day's disc: young green on paper
const HARVEST_FILL := Color(0.99, 0.85, 0.55)   # harvest day's: ripe gold (game_look CHIP)
const WINTER_FILL := Color(0.84, 0.87, 0.91)    # winter's: pale frost
const MARK_EDGE := Color(0.47, 0.32, 0.18, 0.7) # game_look PARCHMENT_EDGE, softened
const SHEAF := Color(0.55, 0.34, 0.04)          # game_look PARCHMENT_WARM: the stalks and their band
const HATCH := Color(0.42, 0.33, 0.25)          # game_look PARCHMENT_MUTED: winter's hatching


# ---------------------------------------------------------------- the year

static func yields_of(year) -> Array:
	## The year's yields as whole numbers (JSON gives floats), or [] for no year or one that isn't a list of numbers.
	if not year is Dictionary:
		return []
	var y = year.get("yields")
	if not y is Array or y.is_empty():
		return []
	var out := []
	for x in y:
		if not typeof(x) in [TYPE_INT, TYPE_FLOAT]:
			return []
		out.append(int(x))
	return out


static func year_length(year) -> int:
	## Days in a year (7 in every world so far); 0 with no year.
	return yields_of(year).size()


static func day_index(tick: int, per_day: int = DAY) -> int:
	## The engine's day for a tick: tick // ticks_per_day, 0 for Day 1. What every `day` argument here is.
	return _fdiv(tick, maxi(1, per_day))


static func day_of_year(tick: int, per_day: int, year: Dictionary) -> int:
	## The day of its year a tick falls on, counted from 1 as the villagers count it: Day 1 to Day 7 of a seven-day
	## year (the engine's day % len(yields), plus 1). 0 with no year. Not a `day` for the other readers: those take
	## day_index(tick), and season(day_index(t)) == season(day_of_year(t) - 1).
	var n := year_length(year)
	if n == 0:
		return 0
	return posmod(day_index(tick, per_day), n) + 1


static func is_winter(day: int, year: Dictionary) -> bool:
	## Economy._winter: the day's yield is 0. False with no year.
	var y := yields_of(year)
	return not y.is_empty() and int(y[posmod(day, y.size())]) == 0


static func is_harvest(day: int, year: Dictionary) -> bool:
	## The harvest day: the last day with a yield before winter (when _stock_for_winter lays in).
	return not yields_of(year).is_empty() and not is_winter(day, year) and is_winter(day + 1, year)


static func season(day: int, year: Dictionary) -> String:
	## narrate.season(), word for word: "winter", "harvest day, the last before winter" or "the growing season";
	## "" in a world with no year.
	var y := yields_of(year)
	if y.is_empty():
		return ""
	var n := y.size()
	if int(y[posmod(day, n)]) == 0:
		return WINTER
	return HARVEST if int(y[posmod(day + 1, n)]) == 0 else GROWING


static func days_to_winter(day: int, year: Dictionary) -> int:
	## Days from `day` to the next winter day: 0 in winter, 1 on harvest day, 2 the day before it. -1 in a year with
	## no winter, and with no year.
	var y := yields_of(year)
	for k in y.size():
		if int(y[posmod(day + k, y.size())]) == 0:
			return k
	return -1


static func winter_days_left(day: int, year: Dictionary) -> int:
	## In winter, its days left counting today: 2 on the first of two, 1 on the last. 0 outside winter. A year that
	## is all winter has no last day: its length.
	var y := yields_of(year)
	if y.is_empty() or int(y[posmod(day, y.size())]) != 0:
		return 0
	var k := 0
	while k < y.size() and int(y[posmod(day + k, y.size())]) == 0:
		k += 1
	return k


static func winter_length(day: int, year: Dictionary) -> int:
	## _stock_for_winter's `winter`, next(k for k in range(1, n + 1) if not _winter(day + k)) - 1: the winter days
	## that follow `day` (on harvest day, the coming winter's length). 0 with no year; a year all winter, its length.
	var n := year_length(year)
	if n == 0:
		return 0
	for k in range(1, n + 1):
		if not is_winter(day + k, year):
			return k - 1
	return n


static func status_clause(day: int, year: Dictionary) -> Dictionary:
	## The status plate's season clause (03 §2.1, D8): only once winter is two days off or nearer, so in a
	## seven-day year the plate is quiet three days in seven. {text, tone}, tone one of "muted", "warm", "dim" (see
	## tone_color): Day 4 "Winter in 2 days", Day 5 "Harvest day · winter tomorrow", Day 6 "Winter · 2 days left",
	## Day 7 "Winter · last day". {"text": "", "tone": ""} on every other day, in a year with no winter, with no year.
	var to := days_to_winter(day, year)
	if to == 0:
		var left := winter_days_left(day, year)
		if left >= year_length(year):
			return {"text": "Winter", "tone": "dim"}  # a year all winter has no last day to count to
		return {"text": "Winter · last day" if left == 1 else "Winter · %d days left" % left, "tone": "dim"}
	if to == 1:
		return {"text": "Harvest day · winter tomorrow", "tone": "warm"}
	if to == 2:
		return {"text": "Winter in 2 days", "tone": "muted"}
	return {"text": "", "tone": ""}


static func tone_color(tone: String, on_paper := false) -> Color:
	## A clause's tone as a colour: on a plate (status) MUTED, WARM and DOCK_DIM, as 03 §2.1's table has them; on
	## parchment (the village map) their ink. Cream (or ink) for any other.
	match tone:
		"muted":
			return Look.PARCHMENT_MUTED if on_paper else Look.MUTED
		"warm":
			return Look.PARCHMENT_WARM if on_paper else Look.WARM
		"dim":
			return Look.PARCHMENT_MUTED if on_paper else Look.DOCK_DIM
	return Look.PARCHMENT_INK if on_paper else Look.TEXT


# ---------------------------------------------------------------- the tithe

static func tithe(coin: int, role: String, tithe_cfg: Dictionary) -> int:
	## Economy._tithe for one villager: what the chest takes at midnight of `coin` carried, max(0, coin - free) *
	## rate_pct // 100 in the engine's integers. 0 for a child or an elder, and 0 with no tithe or one missing a term.
	if role in NO_TITHE or not _num(tithe_cfg.get("rate_pct")) or not _num(tithe_cfg.get("free")):
		return 0
	return _fdiv(maxi(0, coin - int(tithe_cfg["free"])) * int(tithe_cfg["rate_pct"]), 100)


static func tithe_line(coin: int, role: String, tithe_cfg: Dictionary, tick: int, per_day: int = DAY) -> String:
	## The status plate's forecast (03 §2.1), from 18:00 to midnight: "Tithe at midnight: 7 coin" for the coin you
	## carry now. "" earlier in the day, when it would take nothing, and for a child or an elder.
	var pd := maxi(1, per_day)
	if _fdiv(posmod(tick, pd) * 1440, pd) < FORECAST_MIN:
		return ""
	var k := tithe(coin, role, tithe_cfg)
	return "Tithe at midnight: %d coin" % k if k > 0 else ""


# ---------------------------------------------------------------- harvest day's custom

static func household(me_id: int, family: Array, me_role: String = "") -> Array:
	## The whole household as [{id, role}], by id, each once: `family`'s entries (welcome.world.family, which leaves
	## you out, or a list that has you in it), with you added as `me_role` where the list doesn't name you. An entry
	## without a whole-number id is left out; one without a role keeps "".
	var by_id := {}
	for m in family:
		if m is Dictionary and _num(m.get("id")) and not by_id.has(int(m["id"])):
			by_id[int(m["id"])] = {"id": int(m["id"]), "role": str(m.get("role", "")) if m.get("role") != null else ""}
	if not by_id.has(me_id) and me_role != "":
		by_id[me_id] = {"id": me_id, "role": me_role}
	var ids := by_id.keys()
	ids.sort()
	var out := []
	for id in ids:
		out.append(by_id[id])
	return out


static func stock_share(me_id: int, family: Array, me_role: String = "") -> int:
	## Economy._stock_share: the people a worker lays in for, itself and its share of the family's children and
	## elders, split among the family's workers with any remainder to the lowest ids. 0 for a child or an elder, and
	## 0 when your role isn't known (in neither `family` nor `me_role`).
	var hh := household(me_id, family, me_role)
	var workers := []
	var deps := 0
	var mine := ""
	for m in hh:
		if int(m["id"]) == me_id:
			mine = str(m["role"])
		if str(m["role"]) in DEPENDANTS:
			deps += 1
		else:
			workers.append(int(m["id"]))
	if mine == "" or mine in DEPENDANTS:
		return 0
	var i := workers.find(me_id)  # workers are in id order: household() sorts
	return 1 + _fdiv(deps, workers.size()) + (1 if i < posmod(deps, workers.size()) else 0)


static func winter_order(me_id: int, family: Array, year: Dictionary, day: int, me_role: String = "") -> int:
	## The order Economy._stock_for_winter writes for this body on `day` were it the village's to move: on harvest
	## day, 3 meals x the coming winter's days x stock_share ("neighbours lay in 6 food for winter"); 0 on every
	## other day, for a child or an elder, with no year, or with your role unknown. The engine gives a body a player
	## holds no such order (sim_economy.py:930-933), so this is the village's custom, shown as such.
	if not is_harvest(day, year):
		return 0
	return MEALS_A_DAY * winter_length(day, year) * stock_share(me_id, family, me_role)


# ---------------------------------------------------------------- the clock's chapters

static func chapter_of(tick: int, per_day: int = DAY) -> Dictionary:
	## The hosted day's clock chapter a tick falls in (01 §7.1): {key, label, n, from, to}, `n` 1 to 5 in order
	## (morning, noon, afternoon, dusk, evening) and 0 for the night; `from` and `to` the chapter's first and last
	## tick that village day. The night is two spans, before morning and after evening; each is its own.
	var pd := maxi(1, per_day)
	var day0 := day_index(tick, pd) * pd
	var mins := _fdiv(posmod(tick, pd) * 1440, pd)
	for i in CHAPTERS.size():
		var c: Array = CHAPTERS[i]
		if mins >= int(c[2]) and mins < int(c[3]):
			return {"key": c[0], "label": c[1], "n": i + 1, "from": day0 + _first_tick(int(c[2]), pd),
					"to": day0 + _first_tick(int(c[3]), pd) - 1}
	if mins < int(CHAPTERS[0][2]):
		return {"key": NIGHT[0], "label": NIGHT[1], "n": 0, "from": day0, "to": day0 + _first_tick(int(CHAPTERS[0][2]), pd) - 1}
	return {"key": NIGHT[0], "label": NIGHT[1], "n": 0, "from": day0 + _first_tick(int(CHAPTERS[-1][3]), pd), "to": day0 + pd - 1}


static func chapters_of_day(day: int, per_day: int = DAY) -> Array:
	## A village day's chapters in order, each as chapter_of() gives it: the night before morning, the five waking
	## chapters, then the night after evening. Together they hold each of the day's ticks once.
	var pd := maxi(1, per_day)
	var out := []
	var t := day * pd
	while t < (day + 1) * pd:
		var c := chapter_of(t, pd)
		out.append(c)
		t = int(c["to"]) + 1
	return out


static func _first_tick(minute: int, per_day: int) -> int:
	## The first tick of a day whose minute ((t * 1440) // per_day) is at least `minute`.
	return _fdiv(minute * per_day + 1439, 1440)


static func custom_line(order: int, food: int, to_winter: int = 1) -> String:
	## The village's custom (03 §2.1), as the deck's stake task, the dawn card and the chronicle say it. On harvest day
	## (`to_winter` 1): "Harvest day · neighbours lay in 6 food for winter · you hold 4"; earlier: "Winter in 2 days ·
	## neighbours lay in 6 food on harvest day · you hold 4". `order` is winter_order()'s for that harvest day; ""
	## when it is 0 (a child or an elder, no year, or no winter coming).
	if order <= 0 or to_winter < 1:
		return ""
	if to_winter == 1:
		return "Harvest day · neighbours lay in %d food for winter · you hold %d" % [order, maxi(0, food)]
	return "Winter in %d days · neighbours lay in %d food on harvest day · you hold %d" % [to_winter, order, maxi(0, food)]


static func coming_order(me_id: int, family: Array, year: Dictionary, day: int, me_role: String = "") -> Dictionary:
	## The custom's order for the next harvest day from `day` on (today, if it is harvest day): {order, harvest (its
	## day), to_winter (days until winter: 1 on harvest day)}; {} in winter, in a year without one, or with no order.
	var to := days_to_winter(day, year)
	if to < 1:
		return {}
	var harvest := day + to - 1
	var order := winter_order(me_id, family, year, harvest, me_role)
	return {} if order <= 0 else {"order": order, "harvest": harvest, "to_winter": to}


# ---------------------------------------------------------------- the almanac strip

static func strip_caption(day: int, year: Dictionary) -> String:
	## The words under the strip, narrate's own: "Day 3 of 7 · the growing season". "" with no year.
	var n := year_length(year)
	if n == 0:
		return ""
	return "Day %d of %d · %s" % [posmod(day, n) + 1, n, season(day, year)]


static func strip_marks(rect: Rect2, day: int, year: Dictionary, caption := true) -> Array:
	## The strip's day discs laid out in `rect`, one a day of the year from left to right, centred across it, with
	## room round them for today's ring and, with `caption`, a line under them for strip_caption: [{i (0 for Day 1),
	## center, r, kind ("growing", "harvest" or "winter"), today}]. [] with no year or no room.
	var n := year_length(year)
	if n == 0 or rect.size.x <= 0.0 or rect.size.y <= 0.0:
		return []
	var cap_h := float(Look.FS_SMALL) + STRIP_CAPTION_GAP + 3.0 if caption else 0.0  # (3: the letters' descent)
	var s := minf(STRIP_MARK_MAX, minf(rect.size.y - 2.0 * STRIP_PAD - cap_h,
			(rect.size.x - 2.0 * STRIP_PAD - STRIP_GAP * float(n - 1)) / float(n)))
	if s < STRIP_MARK_MIN:
		return []
	var row_w := s * float(n) + STRIP_GAP * float(n - 1)
	var x0 := rect.position.x + (rect.size.x - row_w) / 2.0
	var cy := rect.position.y + STRIP_PAD + s / 2.0
	var today := posmod(day, n)
	var out := []
	for i in n:
		var kind := "winter" if is_winter(i, year) else ("harvest" if is_harvest(i, year) else "growing")
		out.append({"i": i, "center": Vector2(x0 + s / 2.0 + float(i) * (s + STRIP_GAP), cy), "r": s / 2.0,
				"kind": kind, "today": i == today})
	return out


static func strip_ops(rect: Rect2, day: int, year: Dictionary, caption := true) -> Array:
	## Every stroke draw_strip makes, in order, so a test can read the picture without a renderer:
	## ["circle", center, r, colour] (a filled disc), ["arc", center, r, colour, width] (a ring),
	## ["line", from, to, colour, width], ["text", baseline_left, words, font_size, colour].
	var marks := strip_marks(rect, day, year, caption)
	if marks.is_empty():
		return []
	var ops := []
	for m in marks:
		var c: Vector2 = m["center"]
		var r: float = m["r"]
		match str(m["kind"]):
			"winter":
				ops.append(["circle", c, r, WINTER_FILL])
				ops.append_array(_hatch(c, r))
			"harvest":
				ops.append(["circle", c, r, HARVEST_FILL])
				ops.append_array(_sheaf(c, r))
			_:
				ops.append(["circle", c, r, GROWING_FILL])
		ops.append(["arc", c, r, MARK_EDGE, 1.0])
		if m["today"]:
			ops.append(["arc", c, r + 3.0, Look.YOU, 2.5])           # today, ringed in your colour
			ops.append(["arc", c, r + 5.0, Look.PARCHMENT_INK, 1.0]) # ... with an ink rim, so it reads on paper
	if caption:
		var words := strip_caption_fit(day, year, rect.size.x)
		if words != "":
			var top: float = (marks[0]["center"] as Vector2).y + float(marks[0]["r"]) + STRIP_PAD + STRIP_CAPTION_GAP
			ops.append(["text", Vector2(rect.position.x, top + float(Look.FS_SMALL) - 2.0), words, Look.FS_SMALL, Look.PARCHMENT_INK])
	return ops


static func strip_caption_fit(day: int, year: Dictionary, room: float) -> String:
	## strip_caption as it fits `room` at FS_SMALL: whole, else up to the season's first comma ("Day 5 of 7 · harvest
	## day"), else the day alone ("Day 5 of 7"), else "". Narrate's words are cut, never reworded.
	var n := year_length(year)
	if n == 0:
		return ""
	var head := "Day %d of %d" % [posmod(day, n) + 1, n]
	for words in [strip_caption(day, year), "%s · %s" % [head, season(day, year).get_slice(",", 0)], head]:
		if Look.width(words, Look.FS_SMALL) <= room:
			return words
	return ""


static func draw_strip(ci: CanvasItem, rect: Rect2, day: int, year: Dictionary) -> void:
	## The village map's almanac strip (03 §2.1): the year's days as discs across `rect`, winter's hatched, harvest
	## day's with a small sheaf, today's ringed in Look.YOU, and narrate's words under them. Shapes only, so no glyph
	## can be missing; nothing with no year. Call it from `ci`'s draw.
	for op in strip_ops(rect, day, year):
		match str(op[0]):
			"circle":
				ci.draw_circle(op[1], op[2], op[3])
			"arc":
				ci.draw_arc(op[1], op[2], 0.0, TAU, 32, op[3], op[4], true)
			"line":
				ci.draw_line(op[1], op[2], op[3], op[4], true)
			"text":
				ci.draw_string(ThemeDB.fallback_font, op[1], op[2], HORIZONTAL_ALIGNMENT_LEFT, -1, op[3], op[4])


static func _hatch(c: Vector2, r: float) -> Array:
	## Winter's hatching: lines at 45 degrees across the disc, each clipped to it (a chord), about every r / 2.5.
	var out := []
	var step := maxf(2.0, r / 2.5)
	var along := Vector2(1.0, -1.0).normalized()
	var across := Vector2(1.0, 1.0).normalized()
	var t := -r + step / 2.0
	while t < r:
		var half := sqrt(maxf(0.0, r * r - t * t)) * 0.86  # kept off the rim
		if half > 0.5:
			out.append(["line", c + across * t - along * half, c + across * t + along * half, HATCH, 1.0])
		t += step
	return out


static func _sheaf(c: Vector2, r: float) -> Array:
	## Harvest day's sheaf: five stalks fanned up from a band, a grain head on each.
	var out := []
	var foot := c + Vector2(0.0, r * 0.55)
	var band := c + Vector2(0.0, r * 0.15)
	for k in [-2, -1, 0, 1, 2]:
		var top := c + Vector2(float(k) * r * 0.22, -r * 0.55 + absf(float(k)) * r * 0.08)
		out.append(["line", foot + Vector2(float(k) * r * 0.06, 0.0), top, SHEAF, maxf(1.0, r * 0.1)])
		out.append(["circle", top, maxf(1.0, r * 0.11), SHEAF])
	out.append(["line", band - Vector2(r * 0.3, 0.0), band + Vector2(r * 0.3, 0.0), SHEAF, maxf(1.0, r * 0.14)])
	return out


# ---------------------------------------------------------------- small readers

static func _num(x) -> bool:
	return typeof(x) in [TYPE_INT, TYPE_FLOAT]


static func _fdiv(a: int, b: int) -> int:
	## Python's a // b (floor division) for any signs; GDScript's / truncates toward zero.
	var q := a / b
	if (a % b != 0) and ((a < 0) != (b < 0)):
		q -= 1
	return q
