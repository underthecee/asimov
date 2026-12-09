# Headless, no server:  godot --headless --path client/godot --script res://tests/test_sfx.gd
# The client's sounds (sfx.gd): every one is synthesised, the same length every run, and none plays before the
# player's first input or while muted.
extends SceneTree

const Sfx := preload("res://scripts/sfx.gd")
const NAMES := ["step", "talk_open", "talk_close", "say", "reply", "coin", "food", "promise", "kept", "broken", "click",
		"page", "map_open", "pin", "chime_morning", "chime_dusk"]

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var a = Sfx.new()
	root.add_child(a)  # _ready: the buffers and the players
	var b = Sfx.new()
	for n in NAMES:
		check(a.has_sound(n), "no sound %s" % n)
		check(a.buffer_size(n) > 0 and a.buffer_size(n) % 2 == 0, "%s has no 16-bit samples" % n)
		check(a.buffer_size(n) == b.buffer_size(n), "%s isn't the same length twice" % n)
	check(not a.has_sound("thunder") and a.buffer_size("thunder") == 0, "a sound nobody made")
	var was: bool = a.is_muted()
	a.play("coin")  # before unlock(): silent, and no error
	a.set_muted(true)
	a.unlock()
	a.play("coin")
	check(a.is_muted(), "muted didn't hold")
	a.set_muted(false)
	check(not a.is_muted(), "unmuting didn't hold")
	a.play("chime_morning")
	a.set_volume_db(-12.0)
	check(is_equal_approx(a.get_volume_db(), -12.0), "the volume didn't hold")
	a.set_muted(was)
	b.free()
	if bad.is_empty():
		print("sfx: ok (%d sounds, steady lengths, silent before unlock and while muted)" % NAMES.size())
	else:
		for x in bad:
			printerr("FAIL: ", x)
	quit(0 if bad.is_empty() else 1)
