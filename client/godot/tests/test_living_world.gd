# Headless, no server:  godot --headless --path client/godot --script res://tests/test_living_world.gd
# Lane 9 slice B, the living world on the map (map_view.gd): talk between villagers is drawn quieter than a line
# to you or your own, whom you wait on for an answer (a line or an offer) is known once each and in order, and one
# turns to face you along the larger axis. Lane 10A: one standing awake breathes (idle_bob), how someone feels is
# read from the view (mood_of, Art.face), and slice 3's awaiting_reply counts as waiting on someone. 2026-12-19: the
# keys at the bottom left are Enter, WASD, M and J only (no E, no ask keys: talk is typed, the world clicked).
extends SceneTree

const MapView := preload("res://scripts/map_view.gd")
const Look := preload("res://scripts/game_look.gd")
const Art := preload("res://scripts/art.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


static func _has_static(script: Script, name: String) -> bool:
	for m in script.get_script_method_list():
		if str(m.get("name", "")) == name:
			return true
	return false


func _init() -> void:
	# 1. Bubbles: a line to you and your own are crisp, overheard talk is quiet.
	var to_me := MapView.bubble_style(false, true)
	var mine := MapView.bubble_style(true, false)
	var heard := MapView.bubble_style(false, false)
	for k in ["fill", "edge_alpha", "text_alpha", "border", "shadow"]:
		check(to_me.has(k) and mine.has(k) and heard.has(k), "bubble_style has no %s" % k)
	check(to_me["fill"] is Color and heard["fill"] is Color, "fill isn't a Color")
	check(Color(to_me["fill"], 1.0) == Look.PAPER_WARM and Color(mine["fill"], 1.0) == Look.PAPER_YOU, "a direct bubble lost its paper")
	check(to_me["fill"].a >= 0.95 and mine["fill"].a >= 0.95, "a direct bubble isn't opaque: %s %s" % [to_me["fill"], mine["fill"]])
	check(to_me["border"] == 2 and mine["border"] == 1, "a line to you hasn't the heavier edge")
	check(to_me["text_alpha"] == 1.0 and mine["text_alpha"] == 1.0, "direct words aren't full ink")
	check(to_me["shadow"] > 0 and mine["shadow"] > 0, "a direct bubble has no shadow")
	check(heard["shadow"] == 0, "overheard talk has a shadow")
	check(is_equal_approx(heard["fill"].a, 0.78) and heard["fill"].a < to_me["fill"].a, "overheard paper isn't translucent: %s" % heard["fill"])
	check(heard["fill"].b > heard["fill"].r, "overheard paper isn't cool: %s" % heard["fill"])
	check(is_equal_approx(heard["edge_alpha"], 0.42) and heard["edge_alpha"] < to_me["edge_alpha"], "overheard edge isn't light")
	check(is_equal_approx(heard["text_alpha"], 0.82) and heard["text_alpha"] < 1.0, "overheard ink isn't softer")
	check(MapView.bubble_style(true, true)["border"] == 2, "a line of yours to you isn't warm")

	# 2. Whom you wait on.
	check(MapView.waiting_on({}, {}).is_empty(), "waiting on someone with nothing out")
	var w := MapView.waiting_on({"say_to": 7, "tick": 3}, {4: true, 7: true, 2: true})
	check(Array(w) == [2, 4, 7], "not sorted and unique: %s" % [w])
	check(MapView.waiting_on({"say_to": -1}, {}).is_empty(), "say_to -1 is someone")
	check(MapView.waiting_on({"label": "eat"}, {}).is_empty(), "an act with no say_to is someone")
	check(Array(MapView.waiting_on({}, {-3: true, 5: true})) == [5], "a negative offer id is someone")
	check(Array(MapView.waiting_on({"say_to": 9}, {})) == [9], "say_to alone isn't waited on")
	check(w is Array and (w.is_empty() or w[0] is int), "not ints")

	# 3. Turning to face you: along the larger axis, y down; on one spot, as they were.
	check(MapView.face_toward(Vector2(5, 5), Vector2(2, 5), "down") == "left", "left")
	check(MapView.face_toward(Vector2(5, 5), Vector2(9, 6), "down") == "right", "right")
	check(MapView.face_toward(Vector2(5, 5), Vector2(5, 1), "down") == "up", "up")
	check(MapView.face_toward(Vector2(5, 5), Vector2(4, 9), "left") == "down", "down")
	check(MapView.face_toward(Vector2(5, 5), Vector2(5.005, 5), "right") == "right", "one spot: not the fallback")
	for way in ["left", "right", "up", "down"]:
		check(MapView.FACING_WAY[MapView.FACING_ROW[way]] == way, "FACING_ROW and FACING_WAY disagree on %s" % way)
	check(MapView.FACING_ROW["left"] == 1 and MapView.FACING_ROW["right"] == 2 and MapView.FACING_ROW["up"] == 3
			and MapView.FACING_ROW["down"] == 0, "FACING_ROW isn't Art.facing_of's rows")

	var view := Vector2(1280, 720)

	# 5. Breathing: none asleep or walking; small, smooth, never under the ground, each on their own beat.
	for px in [12.0, 30.0, 50.0, 90.0]:
		var top := 0.0
		var lo := INF
		for i in 400:
			var t := i * 0.013
			var b := MapView.idle_bob(t, 7, px, false, false)
			check(b >= 0.0 and b <= px * 0.025 + 0.0001 and b <= 1.0 + 0.0001, "bob out of range at px %s: %s" % [px, b])
			check(absf(MapView.idle_bob(t + 0.016, 7, px, false, false) - b) < 0.05, "bob jumps at px %s t %s" % [px, t])
			top = maxf(top, b)
			lo = minf(lo, b)
			check(MapView.idle_bob(t, 7, px, true, false) == 0.0, "a sleeper breathes")
			check(MapView.idle_bob(t, 7, px, false, true) == 0.0, "a walker breathes on top of its step")
			check(MapView.idle_bob(t, 7, px, true, true) == 0.0, "a sleepwalker breathes")
		check(top - lo > 0.2, "no breath at px %s: %s..%s" % [px, lo, top])
		if px >= 40.0:
			check(top >= 0.55 and top <= 1.0 + 0.0001, "breath isn't 0.6 to 1px at px %s: %s" % [px, top])
	check(not is_equal_approx(MapView.idle_bob(1.0, 3, 50.0, false, false), MapView.idle_bob(1.0, 4, 50.0, false, false)),
			"two villagers breathe in step")

	# 6. How someone looks to feel.
	check(MapView.mood_of({}) == "", "a plain villager has a mood")
	check(MapView.mood_of({"id": 3, "role": "farmer", "pos": [1, 2]}) == "", "a view entry with no cue has a mood")
	for word in ["happy", "glad", "warm", "grateful", "Grateful", " glad "]:
		check(MapView.mood_of({"mood": word}) == "happy", "%s isn't happy" % word)
	for word in ["worried", "anxious", "upset", "tense", "angry", "ANXIOUS"]:
		check(MapView.mood_of({"mood": word}) == "worried", "%s isn't worried" % word)
	for word in ["tired", "weary"]:
		check(MapView.mood_of({"feeling": word}) == "tired", "%s isn't tired" % word)
	check(MapView.mood_of({"mood": "a little anxious, today"}) == "worried", "a mood phrase isn't read")
	check(MapView.mood_of({"mood": "glad", "sick": true}) == "happy", "a said mood doesn't win")
	check(MapView.mood_of({"mood": "", "feeling": "weary"}) == "tired", "feeling isn't read when mood is empty")
	check(MapView.mood_of({"mood": "pensive", "sick": true}) == "sick", "an unknown word hides sickness")
	check(MapView.mood_of({"mood": 5}) == "", "a number for a mood is a mood")
	check(MapView.mood_of({"sick": true}) == "sick" and MapView.mood_of({"sick": 2}) == "sick", "sick isn't read")
	check(MapView.mood_of({"sick": false}) == "" and MapView.mood_of({"sick": 0}) == "", "not sick reads sick")
	check(MapView.mood_of({"hunger": MapView.HUNGRY_MOOD}) == "worried", "hungry isn't worried")
	check(MapView.mood_of({"hunger": MapView.HUNGRY_MOOD - 1}) == "", "a little hungry is worried")
	check(MapView.mood_of({"hunger": 70}) == "", "a full villager (the engine's 0-1000 meter) is worried")
	check(MapView.mood_of({"hunger": 950.0}) == "worried", "a float hunger isn't read")
	check(MapView.mood_of({"hunger": "lots"}) == "", "a word for hunger is read")
	check(MapView.mood_of({"sick": true, "hunger": 900}) == "sick", "sick doesn't come before hungry")
	check(Art.face("happy") == Art.EXPR["happy"] and Art.face("worried") == Art.EXPR["worried"], "a face isn't its EXPR")
	check(Art.face("sick") == Art.EXPR["worried"], "sick doesn't look worried")
	check(Art.face("tired") == Art.EXPR["neutral"] and Art.face("") == Art.EXPR["neutral"] and Art.face("?") == 0, "no face isn't neutral")
	for mood in ["happy", "worried", "tired", "sick", ""]:
		check(Art.face(mood) >= 0 and Art.face(mood) < Art.EXPR.size(), "%s's face isn't on the sheet" % mood)

	# 8. Slice 3's awaiting_reply counts as waiting, and two arguments still work.
	check(Array(MapView.waiting_on({}, {}, {})) == [], "an empty awaiting waits")
	check(Array(MapView.waiting_on({}, {}, {6: 120})) == [6], "awaiting alone isn't waited on")
	check(Array(MapView.waiting_on({"say_to": 6}, {3: true}, {6: 1, 11: 2, -1: 0})) == [3, 6, 11], "awaiting isn't merged once and in order")
	check(Array(MapView.waiting_on({"say_to": 4}, {}, {})) == Array(MapView.waiting_on({"say_to": 4}, {})), "two and three arguments differ")
	var w3 := MapView.waiting_on({}, {}, {9: true})
	check(w3[0] is int, "awaiting's ids aren't ints")

	# 9. Unprompted whisper clears the bottom-docked conversation stage (and its 40px portrait popup).
	var hints := Rect2(12, 758, 360, 32)
	var closed := MapView.unprompted_cue_pos(view, hints, Rect2(), 110.0)
	check(closed["pos"].x > hints.end.x and is_equal_approx(closed["pos"].y, hints.position.y + 21.0), "whisper without convo: %s" % [closed])
	var dock := Rect2(124, 550, 1032, 224)
	var open_c := MapView.unprompted_cue_pos(view, Rect2(), dock, 110.0)
	check(open_c["pos"].y <= dock.position.y - 50.0 and open_c["pos"].y > 110.0, "whisper didn't clear bottom dock + portrait popup: %s" % [open_c])
	check(open_c["pos"].x >= 16.0 and float(open_c["room"]) >= 200.0, "whisper width over dock: %s" % [open_c])
	var tight := MapView.unprompted_cue_pos(Vector2(640, 480), Rect2(), Rect2(20, 260, 600, 194), 100.0)
	check(tight["pos"].y <= 260.0 - 50.0 and tight["pos"].y >= 100.0, "whisper on narrow screen with dock: %s" % [tight])
	# 640x480 with tall deal dock open: never lands inside the 40px portrait popup (x 78.8..182.8, y 111..215) or dock
	var deal_dock := Rect2(60.8, 151.0, 518.4, 303.0)
	for hb in [80.0, 130.0]:
		var dp := MapView.unprompted_cue_pos(Vector2(640, 480), Rect2(), deal_dock, hb)
		check(dp["pos"].y < deal_dock.position.y - 8.0 and dp["pos"].x > 183.0 and float(dp["room"]) >= 200.0,
				"whisper at 640x480 deal (hud_bottom=%.0f) collided with portrait or dock: %s" % [hb, dp])

	# 10. The keys at the bottom left (map_view.game_hints): Enter talks, WASD walks, M the map, J the journal; no E
	# and no ask keys (2026-12-19). While the line is open, Enter says it and Esc leaves; a kept line, Enter says it.
	var keys := MapView.game_hints(false, false)
	check(keys == [["Enter", "talk"], ["WASD", "walk"], ["M", "map"], ["J", "journal"]], "the clean view's keys: %s" % [keys])
	check(MapView.game_hints(false, true)[0] == ["Enter", "say your kept line"] and MapView.game_hints(false, true).size() == 4,
			"a kept line's keys: %s" % [MapView.game_hints(false, true)])
	check(MapView.game_hints(true, false) == [["Enter", "say it"], ["Esc", "back"]], "the open line's keys: %s" % [MapView.game_hints(true, false)])
	for set in [MapView.game_hints(false, false), MapView.game_hints(false, true), MapView.game_hints(true, false)]:
		for k in set:
			check(not str(k[0]) in ["E", "Y", "N", "H", "1", "1-3"], "a key the clean view no longer has: %s" % [k])
	check(_has_static(MapView, "game_hints") and _has_static(MapView, "tag_top"), "the method list can't see map_view's own")
	for gone in ["ask_cues", "orient_pulse", "compass_point", "clamp_compass", "fit_cue", "brief_rows", "brief_fit"]:
		check(not _has_static(MapView, gone), "map_view still has %s" % gone)

	# 11. Living-world conversation feel: NPC-to-NPC overheard facing, bubble pacing, and apart reply cue.
	var pairs := {4: {"with": 5, "at": 10.0}, 6: {"with": 7, "at": 0.5}}
	var spots := {4: Vector2(2, 5), 5: Vector2(6, 5), 6: Vector2(1, 1), 7: Vector2(1, 4)}
	var of := MapView.overheard_facings(pairs, spots, {}, {}, 1, 12.0, 8.0)
	check(of.get(4) == MapView.FACING_ROW["right"] and of.get(5) == MapView.FACING_ROW["left"],
			"overheard NPC pair didn't face each other: %s" % [of])
	check(not of.has(6) and not of.has(7), "stale overheard pair still faced each other: %s" % [of])
	var of_mov := MapView.overheard_facings(pairs, spots, {5: true}, {}, 1, 12.0, 8.0)
	check(of_mov.has(4) and not of_mov.has(5), "moving NPC got turned mid-walk: %s" % [of_mov])
	var cur_b := [{"who": 4, "born": 10.0}]
	check(MapView.bubble_delay(cur_b, 4, true, false, 10.5, 0.0) == 0.0, "direct bubble got delayed")
	check(MapView.bubble_delay(cur_b, 4, false, false, 10.5, 0.0) >= 1.2, "rapid overheard bubble wasn't paced")
	check(MapView.bubble_delay(cur_b, 4, false, false, 12.0, 0.0) == 0.0, "old overheard bubble delayed next line")
	check(MapView.apart_line("Ari Kaor") == "Ari answered, too far off to hear", "scrubbed apart_line")
	var al := MapView.apart_line("Ari Kaor", "Wait, come back tomorrow!")
	check(al.begins_with("Ari called after you:") and "come back tomorrow!" in al, "apart_line: " + al)
	var al_long := MapView.apart_line("Ari Kaor", "x".repeat(80))
	check(al_long.ends_with("\u2026\u201d"), "long apart_line wasn't trimmed: " + al_long)

	# 12. Track 3 WorldFX wiring: ambient_weight and spawn helpers on MapView.
	check(is_equal_approx(MapView.ambient_weight(12.0), 0.0), "day ambient_weight should be 0: %s" % MapView.ambient_weight(12.0))
	var dusk_w := MapView.ambient_weight(18.0)
	var night_w := MapView.ambient_weight(22.0)
	check(dusk_w > 0.25 and night_w >= 0.6 and night_w >= dusk_w, "dusk/night ambient_weight: %s %s" % [dusk_w, night_w])
	var mv := MapView.new()
	mv.frame = {"lo": Vector2.ZERO, "k": 32.0, "origin": Vector2.ZERO,
			"feet": {1: Vector2(100, 100), 2: Vector2(200, 120)}, "sources": {5: Vector2(150, 90)}, "things": {}}
	mv.spawn_work_burst(5, "field")
	mv.spawn_transfer(1, 2, "coin", "3 coin")
	mv.spawn_celebrate(1)
	check(mv.fx.active_count() == 3, "spawn helpers didn't push 3 fx: %d" % mv.fx.active_count())
	mv.reset_fx()
	check(mv.fx.active_count() == 0, "reset_fx didn't clear fx")
	mv.free()

	# Wave E C-EI: a place's tag keeps off the chat's and the keys' plates at 1024x640 (819 x 512 of the layout's units
	# at --ui-scale 1.25; playtest §3.7), and is where it was with none
	var lw_size := Vector2(819.2, 512.0)
	var lw_th := Look.FS_SMALL + 8.0
	var lw_chat := Rect2(12, 330, 368, 132)
	var lw_hints := Rect2(12, 470, 400, 32)
	check(MapView.tag_top(120.0, 600.0, 60.0, lw_th, lw_size, []) == Vector2(120.0, lw_size.y - 70.0), "a tag with no plates moved")
	var lw_at := MapView.tag_top(120.0, 600.0, 60.0, lw_th, lw_size, [lw_hints, lw_chat])
	check(lw_at.y >= 6.0 and lw_at.y + lw_th <= lw_chat.position.y, "a place tag on the chat's plate (§3.7): %s" % [lw_at])
	check(MapView.tag_top(700.0, 600.0, 60.0, lw_th, lw_size, [lw_hints, lw_chat]) == Vector2(700.0, lw_size.y - 70.0), "a tag clear of the plates moved")
	check(MapView.tag_top(120.0, 600.0, 60.0, lw_th, lw_size, [Rect2(0, 4, 500, 500)]) == Vector2(-1, -1), "a tag with no room was drawn")

	if bad.is_empty():
		print("test_living_world: OK")
		quit(0)
	else:
		for b in bad:
			printerr("FAIL: ", b)
		quit(1)
