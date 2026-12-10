# Headless, no server:  godot --headless --path client/godot --script res://tests/test_sfx.gd
# The client's sounds (sfx.gd): every one is synthesised, the same length every run, and none plays before the
# player's first input or while muted.
extends SceneTree

const Sfx := preload("res://scripts/sfx.gd")
const NAMES := ["step", "talk_open", "talk_close", "say", "reply", "coin", "food", "promise", "kept", "broken", "click",
		"page", "map_open", "pin", "chime_morning", "chime_dusk",
		"step_grass", "step_stone", "remedy", "stall_bell"]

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
	check(NAMES.size() == 20 and Sfx.SOUNDS.size() == 20, "not 20 sounds")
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
	b.free()
	if bad.is_empty():
		print("sfx: ok (%d sounds, steady lengths, silent before unlock and while muted, step grounds, ambience beds and gains)" % NAMES.size())
	else:
		for x in bad:
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)
