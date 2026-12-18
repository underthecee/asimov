# Headless, no server:  godot --headless --path client/godot --script res://tests/test_sfx.gd
# The client's sounds (sfx.gd): every one is synthesised, the same length every run, and none plays before the
# player's first input or while muted.
extends SceneTree

const Sfx := preload("res://scripts/sfx.gd")
const NAMES := ["step", "talk_open", "talk_close", "say", "reply", "coin", "food", "promise", "kept", "broken", "click",
		"page", "map_open", "pin", "chime_morning", "chime_dusk",
		"step_grass", "step_stone", "remedy", "stall_bell",
		"intro_begin", "task_done", "work_hit", "sparkle"]
const TRACK2 := ["intro_begin", "task_done", "work_hit", "sparkle"]  # Client Track 2's game-feel sounds

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a = Sfx.new()
	root.add_child(a)  # _ready: the buffers and the players
	await process_frame
	var b = Sfx.new()
	for n in NAMES:
		check(a.has_sound(n), "no sound %s" % n)
		check(a.buffer_size(n) > 0 and a.buffer_size(n) % 2 == 0, "%s has no 16-bit samples" % n)
		check(a.buffer_size(n) == b.buffer_size(n), "%s isn't the same length twice" % n)
	check(not a.has_sound("thunder") and a.buffer_size("thunder") == 0, "a sound nobody made")
	check(NAMES.size() == 24 and Sfx.SOUNDS.size() == 24, "not 24 sounds")
	var listed := {}
	for n in NAMES:
		listed[n] = true
	for n in Sfx.SOUNDS:
		check(listed.has(n), "a sound the test doesn't list: %s" % n)
	# Client Track 2's sounds are heard, never clip, and are as long as their moment: a stroke of work is a tap, a
	# task done a short chime, the step into the village the longest
	for n in TRACK2:
		var data: PackedByteArray = (a._streams[n] as AudioStreamWAV).data
		var peak := 0
		for i in range(0, data.size(), 2):
			peak = maxi(peak, absi(data.decode_s16(i)))
		check(peak > 1500 and peak < 32000, "%s's peak is %d" % [n, peak])
		check(absi(data.decode_s16(0)) < 400, "%s starts with a click" % n)
		check(absi(data.decode_s16(data.size() - 2)) < 50, "%s doesn't end in silence" % n)
		for note in Sfx.SOUNDS[n]:
			check(note[0] in ["bell", "pluck", "tick", "soft"] and float(note[4]) > 0.0 and float(note[4]) <= 0.35,
					"%s has an odd note %s" % [n, note])
	check(a.buffer_size("work_hit") < a.buffer_size("task_done") and a.buffer_size("task_done") < a.buffer_size("intro_begin"),
			"work_hit, task_done and intro_begin aren't short to long")
	check(a.buffer_size("intro_begin") < Sfx.RATE * 2 * 2, "intro_begin runs past 2 s")
	check(a._streams["sparkle"].data != a._streams["task_done"].data, "sparkle and task_done are the same")
	# a step's sound follows the ground under it
	check(a.resolve_step_sound() == "step", "no ground_at: %s" % a.resolve_step_sound())
	var ground := ["dirt"]
	a.ground_at = func(): return ground[0]
	for pair in [["grass", "step_grass"], ["stone", "step_stone"], ["dirt", "step"], ["", "step"], ["lava", "step"]]:
		ground[0] = pair[0]
		check(a.resolve_step_sound() == pair[1], "ground %s gives %s" % [pair[0], a.resolve_step_sound()])
	a.ground_at = Callable()
	check(a.resolve_step_sound() == "step", "an unset ground_at")
	# the beds' loudness follows the hour
	check(Sfx.ambience_gains(12.0) == Vector2(1, 0), "noon: %s" % Sfx.ambience_gains(12.0))
	check(Sfx.ambience_gains(0.0) == Vector2(0, 1) and Sfx.ambience_gains(24.0) == Vector2(0, 1), "midnight: %s" % Sfx.ambience_gains(0.0))
	var dawn := Sfx.ambience_gains(6.0)
	check(is_equal_approx(dawn.x, 0.5) and is_equal_approx(dawn.y, 0.5), "dawn: %s" % dawn)
	check(Sfx.ambience_gains(-1.0) == Vector2.ZERO, "no hour should give no ambience")
	for h in [0.0, 4.0, 5.5, 6.0, 6.9, 12.0, 19.5, 20.5, 23.9, 36.0]:
		var gn := Sfx.ambience_gains(h)
		check(is_equal_approx(gn.x + gn.y, 1.0) and gn.x >= 0.0 and gn.y >= 0.0, "gains at %s: %s" % [h, gn])
	# the beds: nothing is built, and nothing plays, before unlock()
	var was_on: bool = a.is_ambience_on()
	var was_db: float = a.get_ambience_db()
	var hour := [12.0]
	a.hour_at = func(): return hour[0]
	a._process(0.0)
	check(not a.ambience_ready() and a._amb_day == null and not a._amb_day_player.playing and not a._amb_night_player.playing,
			"the ambience stirred before unlock()")
	a.ensure_ambience_ready()
	check(a.ambience_ready(), "the beds weren't built")
	for bed in [a._amb_day, a._amb_night]:
		check(bed.loop_mode == AudioStreamWAV.LOOP_FORWARD and bed.loop_begin == 0 and bed.loop_end == Sfx.RATE * 8, "a bed doesn't loop its 8 s")
		check(bed.format == AudioStreamWAV.FORMAT_16_BITS and not bed.stereo and bed.mix_rate == Sfx.RATE, "a bed isn't 16-bit mono")
		check(bed.data.size() == Sfx.RATE * 8 * 2, "a bed is %d bytes" % bed.data.size())
		var peak := 0
		for i in range(0, bed.data.size(), 2):
			peak = maxi(peak, absi(bed.data.decode_s16(i)))
		check(peak > 800 and peak < 30000, "a bed's peak is %d" % peak)
		var seam := absi(bed.data.decode_s16(0) - bed.data.decode_s16(bed.data.size() - 2))
		check(seam < 300, "a bed's seam jumps %d" % seam)
	check(a._amb_day.data != a._amb_night.data, "the two beds are the same")
	var again = Sfx.new()
	again.ensure_ambience_ready()
	check(again._amb_day.data == a._amb_day.data and again._amb_night.data == a._amb_night.data, "a bed isn't the same twice")
	again.free()
	check(not a._amb_day_player.playing, "the ambience played before unlock()")
	var was: bool = a.is_muted()
	a.play("coin")  # before unlock(): silent, and no error
	a.set_muted(true)
	a.unlock()
	a.play("coin")
	check(a.is_muted(), "muted didn't hold")
	a.set_muted(false)
	check(not a.is_muted(), "unmuting didn't hold")
	a.play("chime_morning")
	# unlocked, the hour decides which bed plays; muting or switching off silences both
	a.set_muted(false)
	a._process(0.0)
	check(a._amb_day_player.playing and not a._amb_night_player.playing, "noon: the day bed alone should play")
	hour[0] = 6.0
	a._process(0.0)
	check(a._amb_day_player.playing and a._amb_night_player.playing, "dawn: both beds should play")
	hour[0] = 1.0
	a._process(0.0)
	check(not a._amb_day_player.playing and a._amb_night_player.playing, "night: the night bed alone should play")
	a.set_muted(true)
	check(not a._amb_night_player.playing, "muting left the night bed playing")
	a._process(0.0)
	check(not a._amb_night_player.playing, "a muted bed came back")
	a.set_muted(false)
	a._process(0.0)
	check(a._amb_night_player.playing, "unmuting didn't bring the bed back")
	a.set_ambience_on(false)
	check(not a.is_ambience_on() and not a._amb_night_player.playing, "ambience off left a bed playing")
	a._process(0.0)
	check(not a._amb_night_player.playing, "an ambience that is off came back")
	a.set_ambience_on(true)
	a.set_ambience_db(-20.0)
	a.set_ambience_db(-99.0)
	check(is_equal_approx(a.get_ambience_db(), -60.0), "the ambience volume isn't clamped: %s" % a.get_ambience_db())
	a.set_ambience_db(0.5)
	check(is_equal_approx(a.get_ambience_db(), 0.0), "the ambience volume isn't clamped above: %s" % a.get_ambience_db())
	a.set_ambience_db(-20.0)
	a.set_ambience_on(false)
	var reloaded = Sfx.new()
	root.add_child(reloaded)  # _ready reads user://settings.cfg
	await process_frame
	check(not reloaded.is_ambience_on() and is_equal_approx(reloaded.get_ambience_db(), -20.0), "the ambience settings didn't persist")
	reloaded.free()
	a.set_ambience_on(was_on)
	a.set_ambience_db(was_db)
	a.set_volume_db(-12.0)
	check(is_equal_approx(a.get_volume_db(), -12.0), "the volume didn't hold")
	a.set_muted(was)
	# one sound a beat (P0-4b): of a batch's sounds the loudest by rank plays; a name off the rank comes last
	check(Sfx.loudest(["sparkle", "click"]) == "sparkle", "sparkle over click: %s" % Sfx.loudest(["sparkle", "click"]))
	check(Sfx.loudest(["coin", "stall_bell", "task_done"]) == "task_done", "a sale that completes a task: %s"
			% Sfx.loudest(["coin", "stall_bell", "task_done"]))
	check(Sfx.loudest(["kept", "broken"]) == "broken" and Sfx.loudest(["promise", "kept", "coin"]) == "kept", "promise outcomes first")
	check(Sfx.loudest(["thunder", "click"]) == "click" and Sfx.loudest(["say", "food"]) == "food", "an unranked name came first")
	check(Sfx.loudest(["say", "reply"]) == "say" and Sfx.loudest(["thunder"]) == "thunder", "unranked alone: the first asked for")
	check(Sfx.loudest([]) == "" and Sfx.loudest(["", ""]) == "", "nothing asked for")
	for n in Sfx.RANK:
		check(Sfx.SOUNDS.has(n), "the rank names a sound nobody made: %s" % n)
	# the names play() was asked for, the last HISTORY of them, muted or before unlock() too
	var h = Sfx.new()
	root.add_child(h)
	await process_frame
	check(h.history.is_empty(), "a new player remembers sounds: %s" % [h.history])
	h.play("coin")  # locked: silent, still remembered
	h.unlock()
	h.set("_muted", true)  # muted for this test only (set_muted would save the setting)
	h.play("step")
	check(h.history == ["coin", "step"], "history: %s" % [h.history])
	for i in 10:
		h.play("click" if i % 2 == 0 else "page")
	check(h.history.size() == Sfx.HISTORY and h.history[-1] == "page" and h.history[0] == "click",
			"history keeps the last %d: %s" % [Sfx.HISTORY, h.history])
	h.free()
	b.free()
	if bad.is_empty():
		print("sfx: ok (%d sounds, steady lengths, silent before unlock and while muted, step grounds, ambience beds and gains,"
				% NAMES.size() + " one sound a beat by rank, the names asked for)")
	else:
		for x in bad:
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)
