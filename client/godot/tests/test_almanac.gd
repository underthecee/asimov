# Headless, no server:  godot --headless --path client/godot --script res://tests/test_almanac.gd
# The almanac (almanac.gd; 03-client-ux-spec.md §2.1): every number it shows is the engine's own. Against
# tests/fixtures/almanac.json, which make_almanac_fixture.py writes by running the engine: narrate.season()'s words,
# Economy._winter and each day's yield over two years of five year shapes; Economy._tithe's take for coin 0 to 120
# for two trades, a child and an elder under three tithes; Economy._stock_for_winter's order for every member of the
# households of seeds 1 to 3 on every day of two years (and seed 1's under a three-day winter), given the family
# as the welcome gives it (you left out) and as a list with you in it. Then the season clause's days and words
# (D8), the tithe forecast's hours, the five clock chapters' bounds, the almanac strip's discs and strokes (winter
# hatched, a sheaf on harvest day, today ringed in YOU, the caption), its drawing headless, the tones' contrast on
# a plate and on paper, and every word in the fallback font's glyphs.
extends SceneTree

const Almanac := preload("res://scripts/almanac.gd")
const Look := preload("res://scripts/game_look.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const PER_DAY := 144

var bad := []
var fx := {}
var words := []   # every string the almanac said, glyph-checked at the end
var drawn := 0


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func said(s: String) -> String:
	if s != "" and not words.has(s):
		words.append(s)
	return s


func _init() -> void:
	var f := FileAccess.open("res://tests/fixtures/almanac.json", FileAccess.READ)
	check(f != null, "no fixture: run client/godot/tests/make_almanac_fixture.py")
	if f == null:
		_finish()
		return
	fx = JSON.parse_string(f.get_as_text())
	check(int(fx.get("ticks_per_day", 0)) == PER_DAY, "the fixture's day")
	_test_years()
	_test_tithe()
	_test_winter_order()
	_test_clause()
	_test_chapters()
	_test_strip()
	await _test_draw()
	_test_colours()
	_test_glyphs()
	_finish()


func _finish() -> void:
	if bad.is_empty():
		print("almanac: ok (season, winter and yields over 2 years of 5 years, tithe for coin 0-120 x 4 roles x 3 tithes, " +
				"winter orders for every member of 33 households x 14 days, the clause, the forecast, 5 chapters, the strip, " +
				"its drawing, contrast, glyphs)")
	else:
		for x in bad.slice(0, 40):
			printerr("FAIL: ", x)
		if bad.size() > 40:
			printerr("... and %d more" % (bad.size() - 40))
	quit(0 if bad.is_empty() else 1)


func _test_years() -> void:
	var years: Array = fx["years"]
	check(years.size() == 5, "the fixture's years: %d" % years.size())
	for y in years:
		var year: Dictionary = y["year"]
		var n := Almanac.year_length(year)
		check(n == (year["yields"] as Array).size() and n > 0, "a year's length: %s" % [year])
		var days: Array = y["days"]
		check(days.size() == 2 * n, "two years of days: %d" % days.size())
		for row in days:
			var day := int(row["day"])
			var s := Almanac.season(day, year)
			said(s)
			check(s == str(row["season"]), "%s day %d: season %s, the engine says %s" % [year["yields"], day, s, row["season"]])
			check(Almanac.is_winter(day, year) == bool(row["winter"]), "%s day %d: winter" % [year["yields"], day])
			# the day of the year, from a tick in that day, picks the yield the engine's work made that day
			for t in [day * PER_DAY, day * PER_DAY + 60, day * PER_DAY + PER_DAY - 1]:
				var doy := Almanac.day_of_year(t, PER_DAY, year)
				check(doy >= 1 and doy <= n and int(Almanac.yields_of(year)[doy - 1]) == int(row["yield"]),
						"%s tick %d: day of year %d, yield %d" % [year["yields"], t, doy, int(row["yield"])])
				check(Almanac.day_index(t, PER_DAY) == day, "tick %d is day %d" % [t, day])
				check(Almanac.season(doy - 1, year) == s, "season by day of year at tick %d" % t)
			# days to winter and the winter's days left, read off the engine's own winter flags
			var to := -1
			for k in n:
				if bool(days[(day + k) % days.size()]["winter"]):
					to = k
					break
			check(Almanac.days_to_winter(day, year) == to, "%s day %d: %d days to winter, want %d" % [year["yields"], day,
					Almanac.days_to_winter(day, year), to])
			var left := 0
			while left < n and bool(days[(day + left) % days.size()]["winter"]):
				left += 1
			check(Almanac.winter_days_left(day, year) == left, "%s day %d: winter days left %d, want %d" % [year["yields"], day,
					Almanac.winter_days_left(day, year), left])
			var harvest := not bool(row["winter"]) and bool(days[(day + 1) % days.size()]["winter"])
			check(Almanac.is_harvest(day, year) == harvest, "%s day %d: harvest" % [year["yields"], day])
	# the default year as the spec reads it: Days 1-4 growing, Day 5 the harvest, Days 6-7 winter
	var dy: Dictionary = fx["default_year"]
	check(range(7).map(func(d): return Almanac.days_to_winter(d, dy)) == [5, 4, 3, 2, 1, 0, 0], "the default year's days to winter")
	check(range(7).map(func(d): return Almanac.winter_days_left(d, dy)) == [0, 0, 0, 0, 0, 2, 1], "the default year's winter")
	check(Almanac.winter_length(4, dy) == 2 and Almanac.winter_length(11, dy) == 2, "the coming winter from harvest day")
	check(Almanac.day_of_year(48, PER_DAY, dy) == 1 and Almanac.day_of_year(576, PER_DAY, dy) == 5
			and Almanac.day_of_year(1008, PER_DAY, dy) == 1, "the day of the year at 08:00 Day 1, harvest day, Day 8")
	# no year: nothing
	for empty in [{}, {"yields": []}, {"yields": "4,4,0"}, {"yields": [4, "x", 0]}, {"prices": [3]}]:
		check(Almanac.season(3, empty) == "" and Almanac.days_to_winter(3, empty) == -1 and not Almanac.is_winter(3, empty)
				and Almanac.day_of_year(400, PER_DAY, empty) == 0 and Almanac.year_length(empty) == 0
				and Almanac.winter_days_left(3, empty) == 0 and not Almanac.is_harvest(3, empty)
				and Almanac.winter_length(3, empty) == 0, "a world with no year: %s" % [empty])
	check(Almanac.yields_of(null).is_empty() and Almanac.yields_of([4, 0]).is_empty(), "a year that isn't a dictionary")
	# JSON's floats, and days before the first or past a year, as the engine's day % n reads them
	var fy := {"yields": [4.0, 4.0, 4.0, 4.0, 5.0, 0.0, 0.0]}
	check(Almanac.season(4, fy) == Almanac.HARVEST and Almanac.season(-2, fy) == Almanac.WINTER and Almanac.season(704, fy) == Almanac.HARVEST,
			"floats and far days")
	check(Almanac.day_index(-1, PER_DAY) == -1 and Almanac.day_index(143, PER_DAY) == 0 and Almanac.day_index(144, 0) == 144,
			"day_index floors as // does")


func _test_tithe() -> void:
	var rows: Array = fx["tithe"]
	check(rows.size() == 3, "the fixture's tithes")
	var n := 0
	for r in rows:
		var cfg: Dictionary = r["tithe"]
		for role in r["roles"]:
			var ks: Array = r["roles"][role]
			check(ks.size() == 121, "coin 0 to 120 for %s" % role)
			for coin in ks.size():
				n += 1
				var k := Almanac.tithe(coin, role, cfg)
				check(k == int(ks[coin]), "%s with %d coin under %s: %d, the engine took %d" % [role, coin, cfg, k, int(ks[coin])])
	check(n == 3 * 4 * 121, "tithe cases: %d" % n)
	var dt: Dictionary = fx["default_tithe"]
	check(Almanac.tithe(57, "farmer", dt) == 7 and Almanac.tithe(57, "child", dt) == 0 and Almanac.tithe(57, "elder", dt) == 0,
			"the default tithe on 57 coin")
	check(Almanac.tithe(57, "farmer", {}) == 0 and Almanac.tithe(57, "farmer", {"rate_pct": 15}) == 0
			and Almanac.tithe(57, "farmer", {"free": 10}) == 0 and Almanac.tithe(57, "farmer", {"rate_pct": "15", "free": 10}) == 0,
			"no tithe, or one missing a term")
	check(Almanac.tithe(-5, "farmer", dt) == 0 and Almanac.tithe(10, "farmer", dt) == 0 and Almanac.tithe(17, "guard", dt) == 1,
			"no coin over the free amount")
	# the forecast: from 18:00 only, for what you carry now; nothing when it would take nothing
	check(Almanac.tithe_line(57, "farmer", dt, 107) == "" and said(Almanac.tithe_line(57, "farmer", dt, 108)) == "Tithe at midnight: 7 coin"
			and Almanac.tithe_line(57, "farmer", dt, 143) == "Tithe at midnight: 7 coin"
			and Almanac.tithe_line(57, "farmer", dt, PER_DAY + 107) == "" and Almanac.tithe_line(57, "farmer", dt, PER_DAY + 120) != "",
			"the forecast's hours: %s" % Almanac.tithe_line(57, "farmer", dt, 108))
	check(Almanac.tithe_line(57, "child", dt, 120) == "" and Almanac.tithe_line(16, "farmer", dt, 120) == ""
			and Almanac.tithe_line(57, "farmer", {}, 120) == "", "no forecast for a child, for 0, or with no tithe")
	check(Almanac.tithe_line(57, "farmer", dt, 216, 288) == "Tithe at midnight: 7 coin" and Almanac.tithe_line(57, "farmer", dt, 215, 288) == "",
			"the forecast at 5-minute ticks")


func _test_winter_order() -> void:
	var fams: Array = fx["families"]
	check(fams.size() >= 30, "the fixture's households: %d" % fams.size())
	var cases := 0
	var harvests := 0
	for fam in fams:
		var year: Dictionary = fam["year"]
		var members: Array = fam["members"]
		var shares := 0
		var workers := 0
		for row in fam["orders"]:
			var me := int(row["id"])
			var role := ""
			var others := []
			for m in members:
				if int(m["id"]) == me:
					role = str(m["role"])
				else:
					others.append(m)
			if not role in Almanac.DEPENDANTS:
				workers += 1
				shares += Almanac.stock_share(me, others, role)
			var orders: Array = row["order"]
			for day in orders.size():
				cases += 1
				var want := int(orders[day])
				var as_welcome := Almanac.winter_order(me, others, year, day, role)   # welcome.world.family + me.role
				var with_me := Almanac.winter_order(me, members, year, day)           # the household with you in it
				check(as_welcome == want and with_me == want, "seed %d family %d villager %d (%s) day %d: %d / %d, the engine ordered %d" % [
						int(fam["seed"]), int(fam["family"]), me, role, day, as_welcome, with_me, want])
				if want > 0:
					harvests += 1
					check(Almanac.is_harvest(day, year) and int(row["winter_days"][day]) == Almanac.winter_length(day, year),
							"the winter's days on harvest day %d" % day)
					check(Almanac.winter_order(me, others, year, day) == 0, "an order with your role unknown")
				# the custom ahead: from any day, the order the engine writes on the next harvest day (none in winter)
				var ahead := Almanac.coming_order(me, others, year, day, role)
				var next := -1
				for k in range(day, orders.size()):
					if Almanac.is_harvest(k, year):
						next = k
						break
				var engine_next := int(orders[next]) if next >= 0 else -1
				if Almanac.is_winter(day, year) or engine_next <= 0:
					check(ahead.is_empty() or next < 0, "seed %d villager %d day %d: a custom ahead %s, the engine orders none" % [
							int(fam["seed"]), me, day, ahead])
				else:
					check(int(ahead.get("order", -1)) == engine_next and int(ahead.get("harvest", -1)) == next
							and int(ahead.get("to_winter", -1)) == next - day + 1,
							"seed %d villager %d day %d: custom ahead %s, the engine orders %d on day %d" % [
							int(fam["seed"]), me, day, ahead, engine_next, next])
		# every member's meals once (_stock_share's docstring): the workers' shares add up to the household
		check(workers == 0 or shares == members.size(), "seed %d family %d: shares %d for %d people" % [int(fam["seed"]),
				int(fam["family"]), shares, members.size()])
	check(cases > 1000 and harvests > 100, "winter order cases: %d (%d orders)" % [cases, harvests])
	# a household of three workers (2, 5, 9) and two elders: the remainder to the lowest ids; 2 winter days
	var fam := [{"id": 9, "role": "trader"}, {"id": 4, "role": "elder"}, {"id": 2, "role": "farmer"}, {"id": 7, "role": "elder"}]
	var whole := fam + [{"id": 5, "role": "crafter"}]
	var dy: Dictionary = fx["default_year"]
	check(Almanac.stock_share(2, whole) == 2 and Almanac.stock_share(5, whole) == 2 and Almanac.stock_share(9, whole) == 1
			and Almanac.stock_share(5, fam, "crafter") == 2 and Almanac.stock_share(4, whole) == 0 and Almanac.stock_share(5, fam) == 0,
			"shares by id: %d %d %d" % [Almanac.stock_share(2, whole), Almanac.stock_share(5, whole), Almanac.stock_share(9, whole)])
	check(Almanac.winter_order(5, fam, dy, 4, "crafter") == 12 and Almanac.winter_order(9, whole, dy, 4) == 6
			and Almanac.winter_order(4, whole, dy, 4) == 0 and Almanac.winter_order(5, fam, dy, 3, "crafter") == 0
			and Almanac.winter_order(5, fam, {}, 4, "crafter") == 0 and Almanac.winter_order(5, [], dy, 4, "farmer") == 6
			and Almanac.winter_order(5, fam, dy, 11, "crafter") == 12,
			"orders: %d %d" % [Almanac.winter_order(5, fam, dy, 4, "crafter"), Almanac.winter_order(9, whole, dy, 4)])
	# the custom's words (03 §2.1), and the order ahead of harvest day
	check(said(Almanac.custom_line(6, 4)) == "Harvest day · neighbours lay in 6 food for winter · you hold 4"
			and said(Almanac.custom_line(12, 0, 2)) == "Winter in 2 days · neighbours lay in 12 food on harvest day · you hold 0"
			and Almanac.custom_line(0, 4) == "" and Almanac.custom_line(6, -3) == Almanac.custom_line(6, 0)
			and Almanac.custom_line(6, 4, 0) == "", "the custom's words: %s" % Almanac.custom_line(6, 4))
	check(Almanac.coming_order(5, fam, dy, 2, "crafter") == {"order": 12, "harvest": 4, "to_winter": 3}
			and Almanac.coming_order(5, fam, dy, 4, "crafter") == {"order": 12, "harvest": 4, "to_winter": 1}
			and Almanac.coming_order(5, fam, dy, 5, "crafter").is_empty() and Almanac.coming_order(5, fam, dy, 7, "crafter")["harvest"] == 11
			and Almanac.coming_order(4, whole, dy, 2).is_empty() and Almanac.coming_order(5, fam, {}, 2, "crafter").is_empty()
			and Almanac.coming_order(5, fam, {"yields": [4, 4, 4]}, 2, "crafter").is_empty(),
			"the order ahead: %s" % [Almanac.coming_order(5, fam, dy, 2, "crafter")])
	check(Almanac.household(5, fam + [{"id": 2.0, "role": "x"}, {"name": "no id"}, "junk"], "crafter").map(func(m): return m["id"]) == [2, 4, 5, 7, 9],
			"the household, by id, each once")


func _test_clause() -> void:
	var dy: Dictionary = fx["default_year"]
	var want := ["", "", "", "Winter in 2 days", "Harvest day · winter tomorrow", "Winter · 2 days left", "Winter · last day"]
	var tones := ["", "", "", "muted", "warm", "dim", "dim"]
	for day in 14:
		var c := Almanac.status_clause(day, dy)
		said(str(c["text"]))
		check(c.keys().size() == 2 and str(c["text"]) == want[day % 7] and str(c["tone"]) == tones[day % 7],
				"Day %d's clause: %s" % [day + 1, c])
	# the plate is quiet three days in seven (D8)
	check(range(7).filter(func(d): return Almanac.status_clause(d, dy)["text"] == "").size() == 3, "quiet days")
	check(Almanac.status_clause(2, {}) == {"text": "", "tone": ""} and Almanac.status_clause(2, {"yields": [4, 4, 4]})["text"] == "",
			"no year, no winter: no clause")
	var one := {"yields": [4, 5, 0]}
	check(Almanac.status_clause(0, one)["text"] == "Winter in 2 days" and Almanac.status_clause(1, one)["text"] == "Harvest day · winter tomorrow"
			and Almanac.status_clause(2, one)["text"] == "Winter · last day", "a one-day winter's clauses")
	var long := {"yields": [3, 3, 3, 5, 0, 0, 0]}
	check(said(Almanac.status_clause(4, long)["text"]) == "Winter · 3 days left" and Almanac.status_clause(1, long)["text"] == ""
			and Almanac.status_clause(2, long)["text"] == "Winter in 2 days", "a three-day winter's clauses")
	check(said(Almanac.status_clause(1, {"yields": [0, 0]})["text"]) == "Winter", "a year all winter")


func at(t: int) -> Array:
	var c := Almanac.chapter_of(t, PER_DAY)
	said(str(c["label"]))
	return [c["key"], int(c["n"]), int(c["from"]), int(c["to"])]


func _test_chapters() -> void:
	check(at(0) == ["night", 0, 0, 47] and at(47) == ["night", 0, 0, 47], "before morning: %s" % [at(47)])
	check(at(48) == ["morning", 1, 48, 71] and at(71) == ["morning", 1, 48, 71], "morning: %s" % [at(48)])
	check(at(72) == ["noon", 2, 72, 78] and at(78) == ["noon", 2, 72, 78], "noon: %s" % [at(72)])
	check(at(79) == ["afternoon", 3, 79, 107] and at(107) == ["afternoon", 3, 79, 107], "afternoon: %s" % [at(79)])
	check(at(108) == ["dusk", 4, 108, 114] and at(114) == ["dusk", 4, 108, 114], "dusk: %s" % [at(108)])
	check(at(115) == ["evening", 5, 115, 137] and at(137) == ["evening", 5, 115, 137], "evening: %s" % [at(115)])
	check(at(138) == ["night", 0, 138, 143] and at(143) == ["night", 0, 138, 143], "after evening: %s" % [at(138)])
	check(at(PER_DAY + 60) == ["morning", 1, 192, 215] and at(5 * PER_DAY + 110) == ["dusk", 4, 828, 834], "a later day")
	# every tick of a day in exactly one chapter, the five in order, back to back
	var seen := []
	for t in PER_DAY:
		var c := Almanac.chapter_of(t, PER_DAY)
		check(int(c["from"]) <= t and t <= int(c["to"]), "tick %d outside its chapter %s" % [t, c])
		if seen.is_empty() or seen[-1] != c["key"]:
			seen.append(c["key"])
	check(seen == ["night", "morning", "noon", "afternoon", "dusk", "evening", "night"], "the day's chapters: %s" % [seen])
	# a day's chapters as a list: in order, back to back, each tick once, each as chapter_of() says it
	for pd in [PER_DAY, 288, 24, 1]:
		for day in [0, 3]:
			var cs := Almanac.chapters_of_day(day, pd)
			var t: int = day * pd
			for c in cs:
				check(int(c["from"]) == t and int(c["to"]) >= t and Almanac.chapter_of(t, pd) == c,
						"%d ticks a day, day %d: chapter %s from tick %d" % [pd, day, c, t])
				t = int(c["to"]) + 1
			check(t == (day + 1) * pd, "%d ticks a day, day %d: the chapters end at %d" % [pd, day, t])
	check(Almanac.chapters_of_day(2).map(func(c): return [c["key"], c["from"], c["to"]]) == [["night", 288, 335],
			["morning", 336, 359], ["noon", 360, 366], ["afternoon", 367, 395], ["dusk", 396, 402], ["evening", 403, 425],
			["night", 426, 431]], "Day 3's chapters: %s" % [Almanac.chapters_of_day(2)])
	check(Almanac.chapter_of(96, 288)["key"] == "morning" and Almanac.chapter_of(95, 288)["key"] == "night"
			and Almanac.chapter_of(157, 288)["key"] == "noon" and Almanac.chapter_of(158, 288)["key"] == "afternoon", "5-minute ticks")
	check(Almanac.chapter_of(144, 288) == {"key": "noon", "label": "Noon reckoning", "n": 2, "from": 144, "to": 157},
			"noon at 5-minute ticks: %s" % [Almanac.chapter_of(144, 288)])


func _test_strip() -> void:
	var dy: Dictionary = fx["default_year"]
	var rect := Rect2(20, 300, 360, 64)
	for day in 7:
		var marks := Almanac.strip_marks(rect, day, dy)
		check(marks.size() == 7, "seven discs: %d" % marks.size())
		check(marks.map(func(m): return m["kind"]) == ["growing", "growing", "growing", "growing", "harvest", "winter", "winter"],
				"the discs' kinds: %s" % [marks.map(func(m): return m["kind"])])
		check(marks.filter(func(m): return m["today"]).map(func(m): return m["i"]) == [day], "today's disc on Day %d" % (day + 1))
		var r: float = marks[0]["r"]
		check(r * 2.0 <= Almanac.STRIP_MARK_MAX + 0.01 and r * 2.0 >= Almanac.STRIP_MARK_MIN, "a disc's size: %s" % r)
		for i in marks.size():
			var c: Vector2 = marks[i]["center"]
			var ring := r + 5.0 + 0.5  # today's ink rim, its half width
			check(rect.grow(0.01).encloses(Rect2(c - Vector2(ring, ring), Vector2(ring, ring) * 2.0)), "disc %d's ring leaves the strip" % i)
			if i > 0:
				check(c.x > (marks[i - 1]["center"] as Vector2).x and absf(c.y - (marks[0]["center"] as Vector2).y) < 0.01, "the row's order")
				check(c.x - (marks[i - 1]["center"] as Vector2).x >= 2.0 * r + Almanac.STRIP_GAP - 0.01, "two discs touch")
		var mid := ((marks[0]["center"] as Vector2).x + (marks[-1]["center"] as Vector2).x) / 2.0
		check(absf(mid - rect.get_center().x) < 0.01, "the row is centred")
		# the strokes: winter's hatching only in winter, the sheaf only on harvest day, one ring in YOU, the caption
		var ops := Almanac.strip_ops(rect, day, dy)
		var rings := ops.filter(func(o): return o[0] == "arc" and o[3] == Look.YOU)
		check(rings.size() == 1 and (rings[0][1] as Vector2) == marks[day]["center"], "Day %d: one ring in YOU, on today" % (day + 1))
		for kind in ["winter", "harvest", "growing"]:
			var discs: Array = marks.filter(func(m): return m["kind"] == kind)
			var inside := func(o) -> bool:
				return o[0] == "line" and discs.any(func(m): return (((o[1] as Vector2) + (o[2] as Vector2)) / 2.0).distance_to(m["center"]) < float(m["r"]))
			var lines := ops.filter(inside)
			match kind:
				"winter":
					check(lines.size() >= 6 and lines.all(func(o): return o[3] == Almanac.HATCH), "winter's hatching: %d" % lines.size())
					for o in lines:
						var m = discs.filter(func(x): return (((o[1] as Vector2) + (o[2] as Vector2)) / 2.0).distance_to(x["center"]) < float(x["r"]))[0]
						check((o[1] as Vector2).distance_to(m["center"]) <= float(m["r"]) + 0.01 and (o[2] as Vector2).distance_to(m["center"]) <= float(m["r"]) + 0.01,
								"a hatch line leaves its disc")
						var d: Vector2 = (o[2] as Vector2) - (o[1] as Vector2)
						check(absf(absf(d.x) - absf(d.y)) < 0.01, "a hatch line not at 45 degrees")
				"harvest":
					check(lines.size() == 6 and lines.all(func(o): return o[3] == Almanac.SHEAF), "the sheaf's stalks and band: %d" % lines.size())
				"growing":
					check(lines.is_empty(), "lines on a growing day")
		var texts := ops.filter(func(o): return o[0] == "text")
		var cap := Almanac.strip_caption(day, dy)
		check(texts.size() == 1 and str(texts[0][2]) == Almanac.strip_caption_fit(day, dy, rect.size.x)
				and cap.begins_with(str(texts[0][2]).get_slice(" · ", 0)) and cap.begins_with(str(texts[0][2])), "the caption: %s" % [texts])
		said(cap)
		said(Almanac.strip_caption_fit(day, dy, 200.0))
		if texts.size() == 1:
			var base: Vector2 = texts[0][1]
			check(base.y + 3.0 <= rect.end.y and base.x >= rect.position.x and base.x + Look.width(str(texts[0][2]), Look.FS_SMALL) <= rect.end.x,
					"the caption leaves the strip: %s" % [base])
			check(base.y - float(Look.FS_SMALL) >= (marks[day]["center"] as Vector2).y + r + 5.0, "the caption runs into the ring")
	check(Almanac.strip_caption(2, dy) == "Day 3 of 7 · the growing season" and Almanac.strip_caption(11, dy) == "Day 5 of 7 · harvest day, the last before winter"
			and Almanac.strip_caption(6, dy) == "Day 7 of 7 · winter" and Almanac.strip_caption(3, {}) == "", "captions")
	# wide: narrate's words whole; narrower: cut at the season's comma, then the day alone; too small or no year: nothing
	var wide := Almanac.strip_ops(Rect2(0, 0, 600, 64), 4, dy).filter(func(o): return o[0] == "text")
	check(wide.size() == 1 and str(wide[0][2]) == "Day 5 of 7 · harvest day, the last before winter", "a wide strip's caption: %s" % [wide])
	var cut := Almanac.strip_caption_fit(4, dy, Look.width("Day 5 of 7 · harvest day", Look.FS_SMALL) + 1.0)
	check(said(cut) == "Day 5 of 7 · harvest day", "cut at the comma: %s" % cut)
	var narrow := Almanac.strip_ops(Rect2(0, 0, 110, 48), 4, dy)
	var nt := narrow.filter(func(o): return o[0] == "text")
	check(nt.size() == 1 and str(nt[0][2]) == "Day 5 of 7", "a narrow strip's caption: %s" % [nt])
	check(Almanac.strip_caption_fit(4, dy, 10.0) == "" and Almanac.strip_caption_fit(4, {}, 600.0) == "", "no room for words")
	check(Almanac.strip_marks(Rect2(0, 0, 40, 40), 1, dy).is_empty() and Almanac.strip_ops(Rect2(0, 0, 40, 40), 1, dy).is_empty(), "no room")
	check(Almanac.strip_marks(rect, 1, {}).is_empty() and Almanac.strip_ops(rect, 1, {}).is_empty(), "no year: no strip")
	var bare := Almanac.strip_ops(Rect2(0, 0, 260, 34), 1, dy, false)
	check(bare.filter(func(o): return o[0] == "text").is_empty() and not bare.is_empty(), "the strip without its caption")
	var three := Almanac.strip_marks(rect, 5, {"yields": [4, 5, 0]})
	check(three.size() == 3 and three.map(func(m): return m["kind"]) == ["growing", "harvest", "winter"] and three[2]["today"],
			"a three-day year: %s" % [three])


func _test_draw() -> void:
	## draw_strip runs in a real draw, headless, with nothing to complain of.
	var dy: Dictionary = fx["default_year"]
	var c := Control.new()
	c.size = Vector2(300, 80)
	c.draw.connect(func():
		Almanac.draw_strip(c, Rect2(Vector2.ZERO, c.size), 4, dy)
		Almanac.draw_strip(c, Rect2(Vector2.ZERO, c.size), 4, {})
		drawn += 1)
	root.add_child(c)
	c.queue_redraw()
	await process_frame
	await process_frame
	check(drawn >= 1, "the strip was never drawn")
	c.free()


func _test_colours() -> void:
	var plate := Look.plate_under(Color.WHITE)
	for tone in ["muted", "warm", "dim", ""]:
		var on_plate := Almanac.tone_color(tone)
		var on_paper := Almanac.tone_color(tone, true)
		check(Look.contrast(on_plate, plate) >= 4.5, "%s on the plate: %.2f" % [tone, Look.contrast(on_plate, plate)])
		check(Look.contrast(on_paper, Look.PARCHMENT) >= 4.5, "%s on paper: %.2f" % [tone, Look.contrast(on_paper, Look.PARCHMENT)])
	check(Almanac.tone_color("muted") == Look.MUTED and Almanac.tone_color("warm") == Look.WARM and Almanac.tone_color("dim") == Look.DOCK_DIM,
			"03 §2.1's colours")
	check(Look.contrast(Look.PARCHMENT_INK, Look.PARCHMENT) >= 7.0, "the caption's ink")
	# today's ring stands out from every disc it is drawn round, and the strokes from their discs
	for fill in [Almanac.GROWING_FILL, Almanac.HARVEST_FILL, Almanac.WINTER_FILL]:
		check(Look.contrast(Look.PARCHMENT_INK, fill) >= 4.5, "the ink rim by a disc: %.2f" % Look.contrast(Look.PARCHMENT_INK, fill))
	check(Look.contrast(Almanac.SHEAF, Almanac.HARVEST_FILL) >= 3.0 and Look.contrast(Almanac.HATCH, Almanac.WINTER_FILL) >= 3.0,
			"the sheaf and the hatching on their discs")


func _test_glyphs() -> void:
	check(words.size() >= 15, "words said: %d" % words.size())
	for w in words:
		var s := str(w)
		for i in s.length():
			var cp: int = s.unicode_at(i)
			if cp > 127:
				check(FONT_HAS.contains(s[i]), "%s uses U+%04X, outside test_client_glyphs' set" % [s, cp])
			check(ThemeDB.fallback_font.has_char(cp), "the fallback font lacks U+%04X in %s" % [cp, s])
