# Headless, no server:  godot --headless --path client/godot --script res://tests/test_chronicle.gd
# The session chronicle (chronicle.gd; 01-progression-architecture.md §7.4, 03-client-ux-spec.md §2.5). Over four
# village days as the engine ran them (tests/fixtures/days.json): each day's row has the food the villager made and
# sold as its own events say, and its purse's change as the views read it, equal to the change in the coin the
# engine held, exact where the readings bracket the day and null where there are none; the winter thread names the
# order the engine wrote. Over events shaped as the protocol sends them: every rank (kept, broken, made good; aid to
# someone who asked; a household's first sign; a promise made; kin recovered; a granary draw; a trade) with its
# words, at most five turning points by rank then tick then id, each citing a real event; the chapters and their
# beats; the open threads (owed each way, a broken word, sick kin, the winter gap); the rows' counts and what was
# heard; the same chronicle from the same events in any order and with repeats; coin paid ahead for food bought by
# hand (buy x hands), its hand-back and a debt paid never counted as aid; a sign of a kind with no words (and no line
# of its own) left out, one with no kind (an older fixture's) still worded; a day row in words; and every word in the
# font's glyphs.
# Wave E C-E3 (Engine 157): a day of the village chest's (view.chest.last_day) read as whole counts, and its dawn
# recap: what the chest paid out, then the gifts it took in, its tithes only when it did nothing else; no number ever;
# nothing said for Engine 156 (no last_day) or a day with nothing in it; and over every day there could be, a part
# named only when the notice board's spend line posts it, each recap short enough for a dawn card's line.
extends SceneTree

const Chron := preload("res://scripts/chronicle.gd")
const Almanac := preload("res://scripts/almanac.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Board := preload("res://scripts/notice_board.gd")
const Dawn := preload("res://scripts/dawn_card.gd")
const FONT_HAS := "·…—–“”−’›×•"   # tests/test_client_glyphs.py
const PD := 144
const ME := 0
const NAMES := {0: "Bane Deka", 1: "Ari Tane", 2: "Ande Moss", 3: "Ismi Anan", 4: "Kalu Oran"}
const ROLES := {0: "farmer", 1: "farmer", 2: "trader", 3: "farmer", 4: "guard"}
const YEAR := {"yields": [4, 4, 4, 4, 5, 0, 0], "prices": [3, 4, 5, 6]}
const FAMILY := [{"id": 3, "name": "Ismi Anan", "role": "farmer"}]

var bad := []
var words := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func say(s: String) -> String:
	if s != "" and not words.has(s):
		words.append(s)
	return s


func lines_of(items: Array) -> Array:
	return items.map(func(x): return say(str(x["line"])))


func ev(id: int, tick: int, kind: String, actor, data: Dictionary) -> Dictionary:
	return {"id": id, "tick": tick, "kind": kind, "origin": "rule", "actor": actor, "data": data, "parents": []}


func _init() -> void:
	_test_engine_days()
	_test_ranks()
	_test_civic()
	_test_shelf()
	_test_glyphs()
	_finish()


func _finish() -> void:
	if bad.is_empty():
		print("chronicle: ok (four engine days: made, sold and the purse's change equal the engine's, exact, sparse and " +
				"unread; the winter thread's order; every rank and its words, five turning points by rank, tick and id, each " +
				"citing its event; chapters and beats; open threads; rows; order and repeats; glyphs; E157: the chest's day " +
				"as counts, its recap's words, no number, nothing for E156, every day's recap naming only what the board posts; " +
				"E158: the village shelf's wood and remedy draws, never as granary food)")
	else:
		for x in bad.slice(0, 40):
			printerr("FAIL: ", x)
		if bad.size() > 40:
			printerr("... and %d more" % (bad.size() - 40))
	quit(0 if bad.is_empty() else 1)


# ---------------------------------------------------------------- the engine's days

func _test_engine_days() -> void:
	var f := FileAccess.open("res://tests/fixtures/days.json", FileAccess.READ)
	check(f != null, "no fixture: run client/godot/tests/make_days_fixture.py")
	if f == null:
		return
	var fx: Dictionary = JSON.parse_string(f.get_as_text())
	var me := int(fx["me"])
	var world: Dictionary = fx["world"]
	var names := {}
	var roles := {}
	for p in world["people"]:
		names[int(p["id"])] = str(p["name"])
		roles[int(p["id"])] = str(p["role"])
	var truth: Dictionary = fx["truth"]
	var views: Array = fx["views"]
	var purse := {}
	for row in views:
		purse[int(row[0])] = int(row[3])
	var end := int(fx["end"]) - 1  # the last tick stepped
	var last_food := int(views[-1][4])
	var ctx := {"purse": purse, "family": world["family"], "me": world["me"], "food": last_food}
	var c := Chron.build(fx["events"], me, 0, end, names, roles, null, world["year"], PD, {0: ["Work the field", "Sell at the market"], 1: 2}, ctx)
	check(c["who"] == {"id": me, "name": names[me], "role": "farmer"} and c["span"] == {"from": 0, "to": end}, "who and when: %s" % [c["who"]])
	var rows: Array = c["day_rows"]
	check(rows.map(func(r): return int(r["day"])) == [0, 1, 2, 3, 4], "a row a day: %s" % [rows.map(func(r): return r["day"])])
	for r in rows:
		var d := str(int(r["day"]))
		check(int(r["made"].get("food", 0)) == int(truth["made"][d]) and r["made"].size() == 1,
				"day %s made %s, the engine's produce says %s food" % [d, r["made"], truth["made"][d]])
		check(int(r["sold"].get("food", 0)) == int(truth["sold"][d]) and r["sold"].size() == 1,
				"day %s sold %s, the engine's sells say %s food" % [d, r["sold"], truth["sold"][d]])
		var want := int(truth["purse"][d]["end"]) - int(truth["purse"][d]["start"])
		check(r["coin_delta"] != null and int(r["coin_delta"]) == want and r["coin_exact"],
				"day %s's purse: %s (exact %s), the engine's coin moved %d" % [d, r["coin_delta"], r["coin_exact"], want])
		check(int(r["kept"]) == 0 and int(r["broken"]) == 0 and r["heard"].is_empty(), "day %s: no promises, nothing heard" % d)
		check(int(r["from"]) == int(r["day"]) * PD and int(r["to"]) == mini(end, (int(r["day"]) + 1) * PD - 1), "day %s's ticks" % d)
	check(rows[0]["tasks_done"] == ["Work the field", "Sell at the market"] and int(rows[0]["tasks_n"]) == 2
			and rows[1]["tasks_done"].is_empty() and int(rows[1]["tasks_n"]) == 2 and int(rows[2]["tasks_n"]) == 0, "the tasks done")
	# a stub world's days turn on trades: a crafter buying the farmer's supplies, each its own receipt naming you
	var supplies := []
	for e in fx["events"]:
		if e["kind"] == "receipt" and int(e["actor"]) != me and e["data"].get("to") != null and int(e["data"]["to"]) == me \
				and e["data"].get("action") == "trade" and e["data"].get("ok"):
			supplies.append(e)
	check(supplies.size() >= 5, "the fixture's supply buys: %d" % supplies.size())
	var tps: Array = c["turning_points"]
	check(tps.size() == 5 and tps.map(func(x): return int(x["event"])) == supplies.slice(0, 5).map(func(e): return int(e["id"])),
			"turning points in a stub world: %s" % [tps.map(func(x): return x["event"])])
	for i in tps.size():
		var e: Dictionary = supplies[i]
		check(int(tps[i]["rank"]) == 7 and tps[i]["kind"] == "trade" and int(tps[i]["tick"]) == int(e["tick"])
				and say(str(tps[i]["line"])) == "%s bought supplies from you for %d coin." % [names[int(e["actor"])], int(e["data"]["coin"])],
				"a supply buy's words: %s" % [tps[i]])
	# the chapters: every waking chapter of the span, clipped to it, a night piece only with a beat, each beat once
	var chs: Array = c["chapters"]
	var waking := 0
	var beat_ids := []
	var at := 0
	for x in chs:
		var whole := Almanac.chapter_of(int(x["from"]), PD)
		check(whole["key"] == x["key"] and int(x["from"]) >= int(whole["from"]) and int(x["to"]) <= int(whole["to"])
				and int(x["from"]) >= at, "a chapter out of place: %s" % [x])
		at = int(x["to"]) + 1
		if x["key"] == "night":
			check(not x["beats"].is_empty(), "a night piece without a beat")
		else:
			waking += 1
		for b in x["beats"]:
			check(int(b["tick"]) >= int(x["from"]) and int(b["tick"]) <= int(x["to"]), "a beat outside its chapter")
			beat_ids.append(int(b["event"]))
	check(waking == 4 * 5 + 3 and chs[-1]["key"] == "afternoon" and int(chs[-1]["to"]) == end, "the span's waking chapters: %d" % waking)
	check(beat_ids == supplies.map(func(e): return int(e["id"])), "the beats: %s" % [beat_ids])
	# the winter thread on harvest day: the order the engine wrote, above the food held
	var order := int(truth["stock"]["4"]["order"])
	var threads: Array = c["open_threads"]
	if last_food < order:
		check(threads.size() == 1 and threads[0]["kind"] == "winter" and int(threads[0]["need"]) == order
				and say(str(threads[0]["line"])) == "Harvest day · neighbours lay in %d food for winter · you hold %d." % [order, last_food],
				"the winter thread: %s, the engine ordered %d" % [threads, order])
	else:
		check(threads.is_empty(), "a winter thread with food enough: %s" % [threads])
	# no readings: no change said; sparse readings: the change between them, not exact
	var none := Chron.build(fx["events"], me, 0, end, names, roles, null, world["year"], PD, {}, {})
	check(none["day_rows"].all(func(r): return r["coin_delta"] == null and not r["coin_exact"]), "a purse never read")
	var sparse := {}
	for t in purse:
		if t % 10 == 3:
			sparse[t] = purse[t]
	var sp := Chron.build(fx["events"], me, 0, end, names, roles, null, world["year"], PD, {}, {"purse": sparse})
	for r in sp["day_rows"]:
		var a := -1
		var b := -1
		for t in range(int(r["from"]), int(r["to"]) + 2):
			if sparse.has(t):
				if a < 0:
					a = t
				b = t
		check(not r["coin_exact"] and r["coin_delta"] != null and int(r["coin_delta"]) == int(purse[b]) - int(purse[a]),
				"day %d's sparse purse: %s" % [r["day"], r["coin_delta"]])
	# a session that began mid-day: its first row from its first tick
	var mid := Chron.build(fx["events"], me, 200, 300, names, roles, null, world["year"], PD, {}, {"purse": purse})
	check(mid["day_rows"].size() == 2 and int(mid["day_rows"][0]["from"]) == 200 and int(mid["day_rows"][1]["to"]) == 300
			and int(mid["day_rows"][0]["coin_delta"]) == purse[288] - purse[200] and int(mid["day_rows"][1]["coin_delta"]) == purse[301] - purse[288],
			"a session from tick 200: %s" % [mid["day_rows"].map(func(r): return [r["from"], r["to"], r["coin_delta"]])])


# ---------------------------------------------------------------- what turned

func _hand_events() -> Array:
	var d1 := PD
	return [
		ev(100, d1 + 6, "contract", 1, {"parties": [ME, 1], "with": 1, "clauses": [
				{"by": ME, "to": 1, "kind": "hand", "what": {"food": 2}, "due": d1 + 108, "state": "open"}]}),
		ev(101, d1 + 16, "ask", 2, {"action": "ask_food", "to": ME}),
		ev(102, d1 + 17, "receipt", ME, {"action": "give_food", "ok": true, "why": "gave", "to": 2, "food": 1}),
		ev(103, d1 + 26, "receipt", 4, {"action": "ask_food", "ok": true, "why": "given", "to": ME}),
		ev(104, d1 + 31, "receipt", ME, {"action": "give_coin", "ok": true, "why": "gave", "to": 1, "coin": 3}),
		ev(106, d1 + 36, "contract", 4, {"parties": [ME, 4], "with": ME, "clauses": [
				{"by": 4, "to": ME, "kind": "come", "what": {}, "due": d1 + 72, "at": d1 + 72, "place": "plaza", "time": "noon", "state": "open"}]}),
		ev(109, d1 + 56, "deal", 1, {"move": "wants_to_buy_food", "from": 1, "to": ME, "food": 2, "coin": 6, "ok": true}),
		ev(110, d1 + 61, "deal", 2, {"move": "offer", "from": 2, "to": ME, "gives": {}, "gets": {"coin": 2}, "ok": true}),
		ev(111, d1 + 62, "deal", ME, {"move": "offer", "from": ME, "to": 2, "gives": {"food": 1}, "gets": {"coin": 3}, "ok": true}),
		ev(112, d1 + 63, "deal", ME, {"move": "offer", "from": ME, "to": 2, "gives": {"food": 1}, "gets": {"coin": 9}, "ok": false, "why": "declined"}),
		ev(113, d1 + 64, "deal", 1, {"move": "asks_food", "from": 1, "to": ME, "food": 1, "ok": true}),
		ev(121, d1 + 66, "sell", ME, {"food": 3}),
		ev(122, d1 + 67, "sell_good", ME, {"goods": {"axe": 1}, "coin": 4}),
		ev(123, d1 + 68, "receipt", ME, {"action": "sell_at_stall", "ok": true, "goods": {"rope": 2}, "coin": 4}),
		ev(124, d1 + 69, "deal", 2, {"move": "wants_to_buy_food", "from": ME, "to": 2, "food": 2, "coin": 6, "ok": true}),
		ev(107, d1 + 73, "breach", 4, {"contract": 106, "clause": 0, "to": ME, "owed": {}}),
		ev(125, d1 + 76, "produce", ME, {"food": 4}),
		ev(126, d1 + 77, "produce", ME, {"coin": 3}),
		ev(127, d1 + 78, "made", ME, {"goods": {"axe": 2}}),
		ev(114, d1 + 86, "recover", 3, {"agent": 3}),
		ev(115, d1 + 87, "recover", 1, {"agent": 1}),
		ev(116, d1 + 96, "store_out", 3, {"food": 1, "why": "kin", "store": 65}),
		ev(117, d1 + 97, "store_out", 2, {"food": 1, "why": "alms", "store": 64}),
		ev(118, d1 + 101, "receipt", 1, {"action": "buy_from", "ok": true, "why": "sold", "answered": 1, "to": ME}),
		ev(119, d1 + 106, "voiced", 2, {"to": 1, "says": "Bane Deka handed Ari the food.", "turn": "pass"}),
		ev(105, d1 + 108, "kept", ME, {"contract": 100, "clause": 0, "to": 1, "gives": {"food": 2}}),
		ev(120, d1 + 116, "contract", 2, {"parties": [ME, 2], "with": ME, "clauses": [
				{"by": ME, "to": 2, "kind": "hand", "what": {"coin": 4}, "due": 2 * PD + 72, "state": "open"},
				{"by": 2, "to": ME, "kind": "hand", "what": {"food": 1}, "due": 2 * PD + 108, "state": "open"}]}),
		ev(128, d1 + 120, "talk", 1, {"with": 2, "place": "plaza", "gossip": [[2, "thief:0"]]}),
		ev(108, 2 * PD + 12, "mended", 4, {"contract": 106, "clause": 0, "to": ME, "breach": 107}),
	]


func _test_shelf() -> void:
	## Engine 158 (F-C): a draw from the village shelf is a store_out as the granary's is, of wood for a household's hearth
	## (why "hearth") or a remedy for the sick (why "sick"): told as the shelf's good, never as 1 food from the granary
	var d1 := PD
	var evs := [ev(400, d1 + 105, "store_out", ME, {"wood": 1, "why": "hearth", "household": 1, "store": 4}),
			ev(401, d1 + 106, "store_out", 3, {"remedy": 1, "why": "sick", "to": 3, "store": 2}),
			ev(402, d1 + 107, "store_out", ME, {"food": 1, "why": "alms", "store": 30}),
			ev(403, d1 + 108, "store_out", 2, {"wood": 1, "why": "hearth", "household": 2, "store": 3})]  # not kin
	var ctx := {"family": FAMILY, "me": {"id": ME, "role": "farmer"}, "signs": [], "sick_kin": [], "food": 2}
	var all := Chron.ranked_events(Chron.events_upto(evs, 10 * PD), ME, NAMES, null, ctx, 0, 10 * PD, PD)
	var want := {400: [6, "granary", "You took 1 wood from the village shelf for the hearth."],
			401: [6, "granary", "Ismi Anan took a remedy from the village shelf."],
			402: [6, "granary", "You drew 1 food from the village granary."]}
	var got := {}
	for x in all:
		got[int(x["event"])] = [int(x["rank"]), str(x["kind"]), say(str(x["line"]))]
	check(got == want, "the shelf's draws: %s, want %s" % [got, want])


func _test_ranks() -> void:
	var evs := _hand_events()
	var signs := [{"family": 2, "house": "the Moss house", "word": "well", "event": 119, "tick": PD + 106, "line": "Ande told Ari you kept your word."},
			{"family": 2, "house": "the Moss house", "word": "well", "event": 105, "tick": PD + 108},
			{"family": 5, "house": "the Oran house", "word": "well", "event": 104, "tick": PD + 31},
			{"family": 6, "house": "the Tane house", "word": "ill", "event": 107, "tick": PD + 73}]  # a breach ranks better
	var ctx := {"family": FAMILY, "me": {"id": ME, "role": "farmer"}, "signs": signs, "sick_kin": [3, 1], "food": 2}
	var tbl := GoodsTable.from_welcome({"world": {"goods": [{"id": "axe", "label": "axe", "plural": "axes"}, {"id": "rope", "label": "rope", "plural": "ropes"}]}})
	var all := Chron.ranked_events(Chron.events_upto(evs, 10 * PD), ME, NAMES, tbl, ctx, 0, 10 * PD, PD)
	var want := {100: [4, "promise", "You promised Ari Tane 2 food by dusk on Day 2."],
			102: [2, "aid", "You gave Ande Moss 1 food when they asked."],
			103: [2, "aid", "You gave Kalu Oran food when they asked."],
			104: [3, "sign", "A first sign from the Oran house: well."],
			106: [4, "promise", "Kalu Oran promised you a visit by noon on Day 2."],
			109: [7, "trade", "You bought 2 food from Ari Tane for 6 coin."],
			110: [2, "aid", "You gave Ande Moss 2 coin when they asked."],
			111: [7, "trade", "You traded with Ande Moss: gave 1 food, got 3 coin."],
			124: [7, "trade", "You sold Ande Moss 2 food for 6 coin."],
			107: [1, "breach", "Kalu Oran never came."],
			114: [5, "recovered", "Ismi Anan got well."],
			116: [6, "granary", "Ismi Anan drew 1 food from the village granary."],
			118: [7, "trade", "Ari Tane bought food from you."],
			119: [3, "sign", "Ande told Ari you kept your word."],
			105: [1, "kept", "You handed Ari Tane 2 food, as promised."],
			120: [4, "promise", "You promised Ande Moss 4 coin by noon on Day 3."],
			108: [1, "mended", "Kalu Oran made it good to you."]}
	var got := {}
	for x in all:
		got[int(x["event"])] = [int(x["rank"]), str(x["kind"]), say(str(x["line"]))]
	check(got.size() == want.size() and all.size() == want.size(), "ranked: %d events (%d items), want %d" % [got.size(), all.size(), want.size()])
	for id in want:
		check(got.get(id) == want[id], "event %d: %s, want %s" % [id, got.get(id), want[id]])
	check(all.all(func(x): return str(x["when"]) == Chron.when_words(int(x["tick"]))), "each item's time")
	var ids := evs.map(func(e): return int(e["id"]))
	check(all.all(func(x): return ids.has(int(x["event"]))), "every item cites a real event")
	# the turning points: five, by rank, then tick, then id
	var c := Chron.build(evs, ME, 0, 10 * PD, NAMES, ROLES, tbl, YEAR, PD, {}, ctx)
	check(c["turning_points"].map(func(x): return int(x["event"])) == [107, 105, 108, 102, 103],
			"the turning points: %s" % [c["turning_points"].map(func(x): return [x["event"], x["rank"]])])
	check(c["turning_points"].map(func(x): return x["kind"]) == ["breach", "kept", "mended", "aid", "aid"], "their kinds")
	var day1 := Chron.build(evs, ME, PD, 2 * PD - 1, NAMES, ROLES, tbl, YEAR, PD, {}, ctx)
	check(day1["turning_points"].map(func(x): return int(x["event"])) == [107, 105, 102, 103, 110], "Day 2's turning points: %s" % [
			day1["turning_points"].map(func(x): return x["event"])])
	# ties at one tick and rank: by id
	var tie := [ev(301, 50, "kept", ME, {"contract": 1, "clause": 0, "to": 1}), ev(300, 50, "breach", 2, {"contract": 2, "clause": 0, "to": ME})]
	check(Chron.build(tie, ME, 0, 100, NAMES, ROLES, null)["turning_points"].map(func(x): return int(x["event"])) == [300, 301], "a tie by id")
	# the same events, any order, with repeats: the same chronicle
	var shuffled := evs.duplicate()
	shuffled.reverse()
	shuffled.append_array(evs.slice(3, 12))
	var again := Chron.build(shuffled, ME, 0, 10 * PD, NAMES, ROLES, tbl, YEAR, PD, {}, ctx)
	check(JSON.stringify(again) == JSON.stringify(c), "the same chronicle from shuffled, repeated events")
	# the chapters of Day 2: the night before morning has beats, the evening none, the night after it is left out
	var chs: Array = day1["chapters"]
	check(chs.map(func(x): return x["key"]) == ["night", "morning", "noon", "afternoon", "dusk", "evening"], "Day 2's chapters: %s" % [chs.map(func(x): return x["key"])])
	var beats := {}
	for x in chs:
		beats[x["key"]] = x["beats"].map(func(b): return int(b["event"]))
	check(beats["night"] == [100, 102, 103, 104, 106] and beats["morning"] == [109, 110, 111, 124] and beats["noon"] == [107]
			and beats["afternoon"] == [114, 116, 118, 119] and beats["dusk"] == [105] and beats["evening"] == [120],
			"the beats: %s" % [beats])
	var crowd := []
	for i in 8:
		crowd.append(ev(400 + i, 60 + i, "deal", 1, {"move": "wants_to_buy_food", "from": 1, "to": ME, "food": 1, "coin": 3, "ok": true}))
	crowd.append(ev(420, 70, "breach", 1, {"contract": 9, "clause": 0, "to": ME}))
	var cc: Array = Chron.build(crowd, ME, 48, 71, NAMES, ROLES, null)["chapters"]
	check(cc.size() == 1 and cc[0]["beats"].size() == Chron.MAX_BEATS and cc[0]["beats"].map(func(b): return int(b["event"])) == [400, 401, 402, 403, 404, 420],
			"a crowded chapter keeps its best six, in tick order: %s" % [cc[0]["beats"].map(func(b): return b["event"]) if not cc.is_empty() else []])
	# what stands open at Day 2's end: owed each way (soonest first), the broken word, sick kin; no winter yet
	check(lines_of(day1["open_threads"]) == ["You owe Ande Moss 4 coin by noon tomorrow.", "Ande Moss owes you 1 food by dusk tomorrow.",
			"Kalu Oran broke their word to you: they never came.", "Ismi Anan is sick."], "Day 2's open threads: %s" % [lines_of(day1["open_threads"])])
	check(day1["open_threads"].map(func(x): return [x["kind"], x.get("event", -1)]) == [["promise", 120], ["promise", 120], ["mend", 107], ["sick", -1]],
			"the threads' kinds and events")
	# made good on Day 3: no longer open; two days before winter, the custom's gap
	var day3 := Chron.build(evs, ME, 3 * PD, 3 * PD + 60, NAMES, ROLES, tbl, YEAR, PD, {}, ctx)
	check(lines_of(day3["open_threads"]) == ["You owe Ande Moss 4 coin by noon on Day 3.", "Ande Moss owes you 1 food by dusk on Day 3.",
			"Ismi Anan is sick.", "Winter in 2 days · neighbours lay in 6 food on harvest day · you hold 2."],
			"Day 4's open threads: %s" % [lines_of(day3["open_threads"])])
	# real Engine 156 sign shape (no `line`, no `house`): worded from kind, with, names, and event dict
	var r_evs := [
		ev(600, PD + 20, "receipt", ME, {"action": "give_food", "ok": true, "why": "gave", "to": 1, "food": 2}),
		ev(601, PD + 25, "receipt", 2, {"action": "give_coin", "ok": true, "why": "gave", "to": ME, "coin": 5}),
	]
	var r_signs := [
		{"event": 600, "tick": PD + 20, "kind": "give_food", "word": "well", "with": 1, "family": 6},
		{"event": 601, "tick": PD + 25, "kind": "give_coin", "word": "well", "with": 2, "family": 2},
	]
	var r_ctx := {"family": FAMILY, "me": {"id": ME, "role": "farmer"}, "signs": r_signs, "sick_kin": [], "food": 2}
	var r_ranked := Chron.ranked_events(r_evs, ME, NAMES, tbl, r_ctx, 0, 2 * PD, PD)
	check(r_ranked.map(func(x): return [int(x["event"]), str(x["kind"]), str(x["line"])]) == [
		[600, "sign", "You gave Ari 2 food."],
		[601, "sign", "Ande gave you 5 coin."],
	], "real E156 sign chronicle lines: %s" % [r_ranked])
	for x in r_ranked:
		check(not "A first sign from a household" in str(x["line"]), "chronicle fell back on real sign: %s" % [x])
	# PR #299's note 1: a sign of a kind sign_line has no words for and no `line` of its own is left out, as the Journal
	# leaves it, and the household's next sign stands in; one with its own `line` says it; one with no `kind` (an
	# older fixture's) still says its house and its word
	var u_evs := r_evs + [ev(602, PD + 30, "receipt", ME, {"action": "lend", "ok": true, "to": 3, "coin": 2}),
			ev(603, PD + 40, "receipt", ME, {"action": "give_coin", "ok": true, "why": "gave", "to": 3, "coin": 1}),
			ev(604, PD + 50, "receipt", 4, {"action": "lend", "ok": true, "to": ME, "coin": 2}),
			ev(605, PD + 60, "receipt", 2, {"action": "lend", "ok": true, "to": ME, "coin": 1})]
	var u_signs := [
		{"event": 602, "tick": PD + 30, "kind": "lent", "word": "well", "with": 3, "family": 7},
		{"event": 603, "tick": PD + 40, "kind": "give_coin", "word": "well", "with": 3, "family": 7},
		{"event": 604, "tick": PD + 50, "kind": "lent", "word": "well", "with": 4, "family": 5},
		{"event": 605, "tick": PD + 60, "kind": "lent", "word": "well", "with": 2, "family": 8, "line": "Ande lent you a coin."},
		{"event": 601, "tick": PD + 25, "house": "the Moss house", "word": "well", "family": 2},
	]
	var u_ctx := {"family": FAMILY, "me": {"id": ME, "role": "farmer"}, "signs": u_signs, "sick_kin": [], "food": 2}
	var u_ranked := Chron.ranked_events(u_evs, ME, NAMES, tbl, u_ctx, 0, 2 * PD, PD)
	check(u_ranked.map(func(x): return [int(x["event"]), str(x["kind"]), say(str(x["line"]))]) == [
		[601, "sign", "A first sign from the Moss house: well."],
		[603, "sign", "You gave Ismi 1 coin."],
		[605, "sign", "Ande lent you a coin."],
	], "signs of a kind with no words: %s" % [u_ranked])
	var u_tp: Array = Chron.build(u_evs, ME, 0, 2 * PD, NAMES, ROLES, tbl, YEAR, PD, {}, u_ctx)["turning_points"]
	check(not u_tp.any(func(x): return int(x["event"]) in [602, 604] or ": well." in str(x["line"]) and int(x["event"]) != 601),
			"a sign of a kind with no words turned a point: %s" % [u_tp])
	var mine_broken := [ev(500, 10, "contract", ME, {"parties": [ME, 1], "clauses": [{"by": ME, "to": 1, "kind": "hand", "what": {"food": 2}, "due": 72, "state": "open"}]}),
			ev(501, 73, "breach", ME, {"contract": 500, "clause": 0, "to": 1, "owed": {"food": 2}})]
	var mb := Chron.build(mine_broken, ME, 0, 100, NAMES, ROLES, null)
	check(lines_of(mb["open_threads"]) == ["You broke your word to Ari Tane: 2 food is still owed. Hand it over to make good."]
			and int(mb["open_threads"][0]["event"]) == 501, "your broken word: %s" % [mb["open_threads"]])
	check(lines_of(mb["turning_points"]) == ["You broke your word to Ari Tane: 2 food still owed.", "You promised Ari Tane 2 food by noon on Day 1."],
			"your breach's words: %s" % [lines_of(mb["turning_points"])])
	# Day 2's row
	var r: Dictionary = day1["day_rows"][0]
	check(r["made"] == {"food": 4, "axe": 2} and r["sold"] == {"food": 6, "axe": 1, "rope": 2}, "made %s, sold %s" % [r["made"], r["sold"]])
	check(int(r["kept"]) == 1 and int(r["broken"]) == 1, "kept %d, broken %d" % [r["kept"], r["broken"]])
	check(r["heard"].map(func(h): return say(str(h["line"]))) == ["Ande said “Bane Deka handed Ari the food.”", "Ande was told you are a thief."]
			and r["heard"].map(func(h): return int(h["event"])) == [119, 128], "heard: %s" % [r["heard"]])
	check(int(c["day_rows"][2]["kept"]) == 1 and int(c["day_rows"][2]["broken"]) == 0, "a word made good counts kept, as session_arc counts it")
	# names: yours whole, a shared first name not yours alone
	check(Chron.names_you("I saw bane deka today", ME, NAMES) and Chron.names_you("Bane's cart", ME, NAMES) and not Chron.names_you("Banes", ME, NAMES)
			and not Chron.names_you("Deka", ME, NAMES) and not Chron.names_you("Bane", ME, {0: "Bane Deka", 9: "Bane Oru"})
			and Chron.names_you("Bane Deka", ME, {0: "Bane Deka", 9: "Bane Oru"}) and not Chron.names_you("anyone", ME, {}), "names_you")
	check(say(Chron.when_words(2 * PD + 84)) == "Day 3, 14:00" and Chron.when_words(0) == "Day 1, 00:00", "when_words")
	check(Chron.side_words({"food": 2, "coin": 3}) == "2 food and 3 coin" and Chron.side_words({}) == "" and Chron.side_words(null) == "", "side_words")
	# real engine deal edge cases: buy x hands (`paid`), `asks_food` given by you, and ghost sign citations
	var paid_deal := [ev(601, 50, "deal", 1, {"move": "wants_to_buy_food", "from": 1, "to": ME, "food": 1, "coin": 2, "paid": 3, "ok": true})]
	var paid_c := Chron.build(paid_deal, ME, 0, 100, NAMES, ROLES, null)
	check(lines_of(paid_c["turning_points"]) == ["You bought 1 food from Ari Tane for 5 coin."],
			"buy x hands paid+coin: %s" % [lines_of(paid_c["turning_points"])])
	var gave_deal := [ev(602, 51, "deal", ME, {"move": "asks_food", "from": ME, "to": 1, "food": 1, "ok": true})]
	var gave_c := Chron.build(gave_deal, ME, 0, 100, NAMES, ROLES, null)
	check(gave_c["turning_points"].size() == 1 and int(gave_c["turning_points"][0]["rank"]) == 2
			and gave_c["turning_points"][0]["kind"] == "aid"
			and lines_of(gave_c["turning_points"]) == ["You gave Ari Tane 1 food when they asked."],
			"asks_food given by me: %s" % [gave_c["turning_points"]])
	var ghost := Chron.build([], ME, 0, 100, NAMES, ROLES, null, {}, PD, {},
			{"signs": [{"family": 2, "house": "the Moss house", "word": "well", "event": 99999, "tick": 20}]})
	check(ghost["turning_points"].is_empty(), "ghost sign citing absent event dropped: %s" % [ghost["turning_points"]])
	# buy x hands as the engine runs it (sim_talk: the buyer's coin handed first, then the seller's quote and the sale):
	# coin paid ahead is a purchase, not aid, though the seller asked the buyer for food that same day; whether the
	# quote (sell_to, its `gift`) or only the deal (its `paid`, citing the gift) reached the client
	var hands := [ev(610, 40, "ask", 1, {"action": "ask_food", "to": ME}),
			ev(611, 45, "receipt", ME, {"action": "give_coin", "ok": true, "why": "gave", "to": 1, "coin": 3}),
			ev(612, 46, "ask", 1, {"action": "sell_to", "to": ME, "price": 5, "paid": 3, "gift": 611})]
	var sale := ev(613, 47, "deal", 1, {"move": "wants_to_buy_food", "from": 1, "to": ME, "food": 1, "coin": 2, "paid": 3, "ok": true})
	sale["parents"] = [612, 611]
	hands.append(sale)
	var hc := Chron.build(hands, ME, 0, 100, NAMES, ROLES, null)
	check(lines_of(hc["turning_points"]) == ["You bought 1 food from Ari Tane for 5 coin."] and int(hc["turning_points"][0]["event"]) == 613,
			"coin paid ahead for food, after an ask for food that day: %s" % [lines_of(hc["turning_points"])])
	var cited := [hands[0], hands[1], sale]
	check(lines_of(Chron.build(cited, ME, 0, 100, NAMES, ROLES, null)["turning_points"]) == ["You bought 1 food from Ari Tane for 5 coin."],
			"coin paid ahead, the deal alone citing it: %s" % [lines_of(Chron.build(cited, ME, 0, 100, NAMES, ROLES, null)["turning_points"])])
	# ...and the seller's hand-back of it where the line bought nothing (Talk._buy_back: a give citing the buyer's gift)
	var handed := ev(633, 46, "receipt", ME, {"action": "give_coin", "ok": true, "why": "gave", "to": 2, "coin": 3})
	handed["parents"] = [632, 631]
	var back := [ev(630, 40, "ask", 2, {"action": "ask_food", "to": ME}),
			ev(631, 45, "receipt", 2, {"action": "give_coin", "ok": true, "why": "gave", "to": ME, "coin": 3}),
			ev(632, 46, "mind_answer", ME, {"answer": "no"}), handed]
	check(Chron.build(back, ME, 0, 100, NAMES, ROLES, null)["turning_points"].is_empty(),
			"a gift handed back counted as aid: %s" % [Chron.build(back, ME, 0, 100, NAMES, ROLES, null)["turning_points"]])
	# a debt paid ("paid", toward a promise) to someone who asked for food that day isn't aid either; a gift beside it is
	var debt := [ev(640, 60, "ask", 2, {"action": "ask_food", "to": ME}),
			ev(641, 62, "receipt", ME, {"action": "give_food", "ok": true, "why": "paid", "to": 2, "food": 2, "toward": [600, 0], "pays": 2}),
			ev(642, 63, "receipt", ME, {"action": "give_coin", "ok": true, "why": "paid", "to": 2, "coin": 4, "toward": [601, 0], "pays": 4})]
	check(Chron.build(debt, ME, 0, 100, NAMES, ROLES, null)["turning_points"].is_empty(),
			"a debt paid counted as aid: %s" % [Chron.build(debt, ME, 0, 100, NAMES, ROLES, null)["turning_points"]])
	var mixed := hands + debt + [ev(643, 64, "receipt", ME, {"action": "give_coin", "ok": true, "why": "gave", "to": 2, "coin": 2})]
	var mc := Chron.build(mixed, ME, 0, 100, NAMES, ROLES, null)
	check(lines_of(mc["turning_points"]) == ["You gave Ande Moss 2 coin when they asked.", "You bought 1 food from Ari Tane for 5 coin."]
			and mc["turning_points"].map(func(x): return int(x["event"])) == [643, 613],
			"a gift beside a purchase and a debt paid: %s" % [lines_of(mc["turning_points"])])
	# a day row in words, facts only (the recap's and the day-book's)
	check(say(Chron.day_line({"made": {"food": 3}, "sold": {"food": 2}, "coin_delta": 6, "kept": 1, "broken": 1, "tasks_n": 2}))
			== "made 3 food · sold 2 food · coin +6 · 1 promise kept · 1 broken · 2 tasks done", "a day's line")
	check(say(Chron.day_line({"made": {}, "sold": {}, "coin_delta": -3, "kept": 2, "broken": 0, "tasks_n": 1})) == "coin −3 · 2 promises kept · 1 task done",
			"a day's line, the purse down: %s" % Chron.day_line({"made": {}, "sold": {}, "coin_delta": -3, "kept": 2, "broken": 0, "tasks_n": 1}))
	check(Chron.day_line({"made": {}, "sold": {}, "coin_delta": null, "kept": 0, "broken": 0, "tasks_n": 0}) == "" and Chron.day_line({"coin_delta": 0}) == ""
			and Chron.day_line({}) == "", "a day with nothing in it has a line")
	var dl := say(Chron.day_line(day1["day_rows"][0], tbl))
	check(day1["day_rows"].size() == 1 and dl.begins_with("made 4 food and 2 axes · sold 6 food") and dl.ends_with(" · 1 promise kept · 1 broken")
			and not "coin" in dl, "Day 2's row in words (no purse read, no coin said): %s" % dl)


# ---------------------------------------------------------------- the village chest's day (Engine 157)

func _has_digit(s: String) -> bool:
	for i in s.length():
		if s[i] >= "0" and s[i] <= "9":
			return true
	return false


func _test_civic() -> void:
	var full := {"day": 1, "tithed": 41, "watch": 30, "granary": {"food": 12, "coin": 36}, "alms": {"coin": 3, "food": 2},
			"upkeep": 58, "gifts": {"coin": 5, "food": 1}}
	var zeros := {"tithed": 0, "watch": 0, "granary_food": 0, "granary_coin": 0, "alms_coin": 0, "alms_food": 0, "upkeep": 0,
			"gift_coin": 0, "gift_food": 0}
	check(Chron.chest_day(full) == {"tithed": 41, "watch": 30, "granary_food": 12, "granary_coin": 36, "alms_coin": 3,
			"alms_food": 2, "upkeep": 58, "gift_coin": 5, "gift_food": 1}, "the chest's day: %s" % [Chron.chest_day(full)])
	check(Chron.chest_day({}) == zeros and Chron.chest_day(null) == zeros and Chron.chest_day("41") == zeros and Chron.chest_day([41]) == zeros,
			"no day: %s" % [Chron.chest_day(null)])
	var odd := Chron.chest_day({"tithed": 41.0, "watch": -3, "granary": {"food": "12", "coin": 36.0}, "alms": 3, "upkeep": null,
			"gifts": {"coin": 5.0}})
	check(odd == {"tithed": 41, "watch": 0, "granary_food": 0, "granary_coin": 36, "alms_coin": 0, "alms_food": 0, "upkeep": 0,
			"gift_coin": 5, "gift_food": 0} and typeof(odd["tithed"]) == TYPE_INT, "JSON's floats, and parts that aren't counts: %s" % [odd])
	# the recap: what the chest paid out, in the board's order, then the gifts it took in; never a number
	var cases := [
		[{"watch": 30}, "The chest paid the watch."],
		[{"tithed": 41, "watch": 30, "granary": {"food": 12, "coin": 36}}, "The chest paid the watch and stocked the granary."],
		[full, "The chest paid the watch, stocked the granary, gave alms, paid for upkeep and took in gifts."],
		[{"tithed": 41}, "The chest took in tithes."],
		[{"tithed": 41, "gifts": {"coin": 0, "food": 1}}, "The chest took in tithes and gifts."],
		[{"gifts": {"coin": 5}}, "The chest took in gifts."],
		[{"alms": {"coin": 0, "food": 2}}, "The chest gave alms."],
		[{"granary": {"food": 4, "coin": 0}}, "The chest stocked the granary."],
		[{"granary": {"food": 0, "coin": 9}}, "The chest spent on the granary."],
		[{"upkeep": 58, "gifts": {"coin": 5, "food": 0}}, "The chest paid for upkeep and took in gifts."],
		[{"tithed": 41, "alms": {"coin": 3}, "upkeep": 58}, "The chest gave alms and paid for upkeep."],
	]
	for c in cases:
		check(say(Chron.civic_recap(c[0])) == c[1], "%s: '%s'" % [c[0], Chron.civic_recap(c[0])])
	# Engine 156 sends no last_day; a day with nothing in it says nothing
	check(Chron.civic_recap({}) == "" and Chron.civic_recap(null) == "" and Chron.civic_recap({"day": 4}) == ""
			and Chron.civic_recap({"day": 1, "tithed": 0, "watch": 0, "granary": {"food": 0, "coin": 0}, "alms": {"coin": 0, "food": 0},
			"upkeep": 0, "gifts": {"coin": 0, "food": 0}}) == "" and Chron.civic_recap({"tithed": "41", "watch": -2}) == "", "nothing to say")
	# every day there could be: a part above zero or not, nine of them. The recap names a part exactly when the board's
	# spend line posts it (the tithes only beside nothing else), says no number, and fits a dawn card's line
	var fields := [["tithed"], ["watch"], ["granary", "food"], ["granary", "coin"], ["alms", "coin"], ["alms", "food"], ["upkeep"],
			["gifts", "coin"], ["gifts", "food"]]
	var longest := 0
	for mask in range(1 << fields.size()):
		var last := {}
		for i in fields.size():
			var n: int = (i + 2) * 7 if (mask & (1 << i)) != 0 else 0
			var f: Array = fields[i]
			if f.size() == 1:
				last[f[0]] = n
			else:
				if not last.has(f[0]):
					last[f[0]] = {}
				last[f[0]][f[1]] = n
		var recap := Chron.civic_recap(last)
		var posted := Board.spent_line_for(last)
		longest = maxi(longest, recap.length())
		var why := "day %s: '%s' / '%s'" % [last, recap, posted]
		check((recap == "") == (posted == ""), "said or posted alone, " + why)
		check(not _has_digit(recap) and recap.length() <= Dawn.LINE_MAX, "a number, or too long, " + why)
		check(("paid the watch" in recap) == ("paid the watch " in posted) and ("granary" in recap) == ("granary" in posted)
				and ("alms" in recap) == ("alms " in posted) and ("upkeep" in recap) == ("upkeep " in posted)
				and ("gifts" in recap) == ("gifts " in posted), "a part named that the board didn't post, " + why)
		check(not "tithes" in recap or " in tithes" in posted, "tithes named that the board didn't post, " + why)
	check(longest > 0 and longest <= Dawn.LINE_MAX, "the longest recap: %d letters" % longest)


func _test_glyphs() -> void:
	check(words.size() >= 25, "words said: %d" % words.size())
	for w in words:
		var s := str(w)
		for i in s.length():
			var cp: int = s.unicode_at(i)
			if cp > 127:
				check(FONT_HAS.contains(s[i]), "%s uses U+%04X, outside test_client_glyphs' set" % [s, cp])
			check(ThemeDB.fallback_font.has_char(cp), "the fallback font lacks U+%04X in %s" % [cp, s])
