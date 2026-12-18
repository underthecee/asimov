# The client's small sounds (Lane 4 slice B): soft chimes and clicks for steps, talk, goods, promises, the map and
# the hour, synthesised here into 16-bit PCM when the node is ready. No audio files and no AudioStreamGenerator
# (a Web export plays a WAV stream without threads). Silent until unlock() (a browser lets a page play sound
# only after the player's first input); muted and volume_db persist in user://settings.cfg.
# Lane 7 slice C: four more sounds (grass and stone steps, a remedy, the stall's bell) and two looping ambience
# beds, a day's breeze and birds and a night's crickets, each an 8 s mono AudioStreamWAV built a chunk a frame
# after unlock() (a Web export has no threads: a browser frame never waits on a whole bed). Their loudness follows
# the world's hour through the hour_at hook; the ground under a step through ground_at (the controller sets both).
# Client Track 2 (game feel): four more, each the controller's to play: stepping in from the opening vignette (a
# warm lute chord climbing a fifth to a chime), an objective done (two bright notes a fifth apart), a stroke of
# work landing (a soft low thud) and a thing passing hands (a faint high shimmer).
extends Node

const RATE := 22050
const POOL := 4
const CFG := "user://settings.cfg"
const AMB_FRAMES := RATE * 8       # a bed is exactly 8 s, so every periodic wave in it is a whole number of cycles
const AMB_FADE := 5512             # 0.25 s: the bed's tail folds into its head over this many samples
const AMB_EDGE := 64               # the seam's own ramp, samples
const AMB_CHUNK := 4096            # samples synthesised (or encoded) per frame (~5 ms native, smooth in WebGL)
# Bird chirps of the day bed: [start s, length s, from Hz, to Hz]; all well inside 0.5 s .. 7.2 s, none near the seam.
const CHIRPS := [[0.9, 0.11, 3100.0, 3900.0], [2.4, 0.09, 2700.0, 3500.0], [4.6, 0.14, 3700.0, 2900.0], [6.3, 0.10, 3200.0, 3800.0]]
# Cricket groups of the night bed: [carrier Hz, loudness, [[start s, length s], ...]]; each gated at 30 Hz.
const CRICKETS := [[4500.0, 0.07, [[0.8, 0.36], [1.9, 0.36], [3.3, 0.36], [4.2, 0.36], [5.6, 0.36], [6.7, 0.36]]],
		[4200.0, 0.05, [[1.3, 0.3], [2.7, 0.3], [5.0, 0.3], [6.2, 0.3]]]]

# Each sound is notes: [wave, frequency Hz, start s, length s, loudness 0..1]. "bell": a sine with a soft octave,
# "pluck": a quickly fading triangle, "tick": a short filtered noise, "soft": a sine that swells and fades.
const SOUNDS := {
	"step": [["tick", 900.0, 0.0, 0.05, 0.18]],
	"talk_open": [["bell", 659.3, 0.0, 0.18, 0.32], ["bell", 987.8, 0.07, 0.22, 0.28]],
	"talk_close": [["bell", 987.8, 0.0, 0.16, 0.26], ["bell", 659.3, 0.07, 0.2, 0.24]],
	"say": [["pluck", 784.0, 0.0, 0.09, 0.26], ["pluck", 1046.5, 0.05, 0.1, 0.2]],
	"reply": [["pluck", 587.3, 0.0, 0.1, 0.26], ["pluck", 880.0, 0.06, 0.12, 0.22]],
	"coin": [["bell", 1318.5, 0.0, 0.12, 0.3], ["bell", 1975.5, 0.06, 0.25, 0.26]],
	"food": [["pluck", 523.3, 0.0, 0.12, 0.3], ["pluck", 659.3, 0.06, 0.12, 0.26], ["pluck", 784.0, 0.12, 0.18, 0.24]],
	"promise": [["soft", 523.3, 0.0, 0.5, 0.22], ["soft", 784.0, 0.0, 0.5, 0.16], ["bell", 1046.5, 0.12, 0.4, 0.18]],
	"kept": [["bell", 784.0, 0.0, 0.2, 0.26], ["bell", 987.8, 0.08, 0.2, 0.24], ["bell", 1174.7, 0.16, 0.2, 0.24],
			["bell", 1568.0, 0.24, 0.45, 0.24]],
	"broken": [["soft", 392.0, 0.0, 0.32, 0.26], ["soft", 349.2, 0.16, 0.42, 0.24]],
	"click": [["tick", 2200.0, 0.0, 0.025, 0.2]],
	"page": [["tick", 500.0, 0.0, 0.12, 0.14], ["tick", 1400.0, 0.04, 0.08, 0.08]],
	"map_open": [["tick", 600.0, 0.0, 0.14, 0.12], ["bell", 880.0, 0.06, 0.28, 0.2]],
	"pin": [["pluck", 1567.9, 0.0, 0.06, 0.26], ["tick", 3000.0, 0.0, 0.02, 0.1]],
	"chime_morning": [["bell", 784.0, 0.0, 0.5, 0.2], ["bell", 987.8, 0.18, 0.5, 0.2], ["bell", 1174.7, 0.36, 0.8, 0.2]],
	"chime_dusk": [["bell", 1174.7, 0.0, 0.5, 0.2], ["bell", 987.8, 0.2, 0.5, 0.2], ["bell", 784.0, 0.4, 0.9, 0.2]],
	# Lane 7 slice C
	"step_grass": [["tick", 600.0, 0.0, 0.07, 0.16]],
	"step_stone": [["tick", 1800.0, 0.0, 0.04, 0.2], ["pluck", 1400.0, 0.0, 0.05, 0.07]],
	"remedy": [["soft", 392.0, 0.0, 0.45, 0.2], ["soft", 587.3, 0.0, 0.45, 0.14], ["soft", 523.3, 0.14, 0.55, 0.2],
			["soft", 784.0, 0.14, 0.55, 0.14]],
	"stall_bell": [["tick", 500.0, 0.0, 0.04, 0.22], ["bell", 1046.5, 0.03, 0.22, 0.26], ["bell", 1568.0, 0.12, 0.3, 0.22]],
	# Client Track 2: the vignette's "Step into Aorangi" (D, A, D plucked and held under, then a high A), an objective
	# done (G then the D above), a stroke of work (a low pluck under a muffled tap), a transfer (G, D, G high, fading)
	"intro_begin": [["pluck", 293.7, 0.0, 0.55, 0.24], ["soft", 293.7, 0.0, 0.95, 0.12], ["pluck", 440.0, 0.1, 0.55, 0.22],
			["soft", 440.0, 0.1, 0.85, 0.1], ["pluck", 587.3, 0.2, 0.65, 0.2], ["bell", 880.0, 0.32, 0.7, 0.14]],
	"task_done": [["pluck", 784.0, 0.0, 0.14, 0.26], ["bell", 784.0, 0.0, 0.18, 0.16], ["pluck", 1174.7, 0.09, 0.2, 0.24],
			["bell", 1174.7, 0.09, 0.34, 0.18]],
	"work_hit": [["pluck", 130.8, 0.0, 0.12, 0.3], ["tick", 220.0, 0.0, 0.07, 0.3]],
	"sparkle": [["bell", 1568.0, 0.0, 0.32, 0.13], ["bell", 2349.3, 0.06, 0.34, 0.11], ["bell", 3136.0, 0.13, 0.38, 0.08],
			["bell", 2349.3, 0.22, 0.3, 0.05]],
}
# One sound a beat (Client PR A, P0-4b): a frame's batch of news (a tick's events, its view's counts, the deck's
# completion) plays only the loudest of the sounds it asks for, by this rank, most important first. A promise's
# outcome is the game's spine and outranks all; a task done chimes as progress over the goods sounds it came with.
# A name not listed ranks after every listed one. The controller's _want_sound and _flush_sound use loudest().
const RANK := ["broken", "kept", "promise", "task_done", "stall_bell", "remedy", "coin", "food", "work_hit", "sparkle", "click"]
const HISTORY := 8   # play() keeps the names it was last asked for, for tests and the AI playtest harness

var _streams := {}
var _players: Array[AudioStreamPlayer] = []
var _next := 0
var _muted := false
var _saved_muted := false
var _volume_db := -6.0
var _unlocked := false
var _ambience_on := true
var _ambience_db := -14.0
var _amb_day: AudioStreamWAV = null      # null until built (after unlock())
var _amb_night: AudioStreamWAV = null
var _amb_day_player: AudioStreamPlayer = null
var _amb_night_player: AudioStreamPlayer = null
var _bed_day: Bed = null
var _bed_night: Bed = null
var history: Array = []   # the last HISTORY names play() was asked for, oldest first (muted or locked too)

## Where a step falls: returns "grass", "stone" or "dirt" (or ""); the controller sets it, play("step") reads it.
var ground_at: Callable = Callable()
## The world's hour 0..24 for the ambience, or < 0 for none; the controller sets it.
var hour_at: Callable = Callable()


class Bed:
	## One ambience bed's synthesis in progress: noise (phase 0), its seam folded (1), then mixed with the periodic
	## waves and encoded (2), then done (3). Each step of a phase is one chunk.
	var night := false
	var phase := 0
	var i := 0
	var rnd := 0
	var lp := 0.0
	var noise := PackedFloat32Array()
	var data := PackedByteArray()


func _ready() -> void:
	_build()
	_load()
	for i in POOL:
		var p := AudioStreamPlayer.new()
		p.volume_db = _volume_db
		add_child(p)
		_players.append(p)
	_amb_day_player = _amb_player()
	_amb_night_player = _amb_player()


func _amb_player() -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.volume_db = -80.0
	add_child(p)  # outside the pool: a bed never gives way to a step
	return p


func _build() -> void:
	if _streams.is_empty():
		for name in SOUNDS:
			_streams[name] = _synth(SOUNDS[name])


static func _synth(notes: Array) -> AudioStreamWAV:
	var length := 0.0
	for n in notes:
		length = maxf(length, float(n[2]) + float(n[3]))
	var count := int(ceilf((length + 0.03) * RATE))
	var mixbuf := PackedFloat32Array()
	mixbuf.resize(count)
	for n in notes:
		var wave: String = n[0]
		var f: float = n[1]
		var start := int(float(n[2]) * RATE)
		var dur := int(float(n[3]) * RATE)
		var amp: float = n[4]
		var rnd := 12345 + int(f)  # noise from a fixed integer sequence: the same buffer every run
		var lp := 0.0
		for i in dur:
			var t := float(i) / RATE
			var x := float(i) / float(dur)
			var env := minf(1.0, t / 0.004) * pow(1.0 - x, 2.0)  # a click-free start, a soft fall
			var v := 0.0
			match wave:
				"bell":
					v = sin(TAU * f * t) + 0.3 * sin(TAU * f * 2.0 * t) * (1.0 - x)
					v *= 0.8
				"pluck":
					var ph := fposmod(f * t, 1.0)
					v = (4.0 * absf(ph - 0.5) - 1.0) * exp(-x * 4.0)
				"soft":
					env = sin(PI * x) * minf(1.0, t / 0.02)
					v = sin(TAU * f * t)
				"tick":
					rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF
					var white := float(rnd % 2000) / 1000.0 - 1.0
					var k := clampf(f / RATE * 6.0, 0.05, 0.9)
					lp += (white - lp) * k  # a one-pole low-pass: a soft tap, not a hiss
					v = lp * 1.6
			if start + i < count:
				mixbuf[start + i] += v * env * amp
	var data := PackedByteArray()
	data.resize(count * 2)
	for i in count:
		data.encode_s16(i * 2, int(clampf(mixbuf[i], -1.0, 1.0) * 32000.0))
	var s := AudioStreamWAV.new()
	s.format = AudioStreamWAV.FORMAT_16_BITS
	s.mix_rate = RATE
	s.stereo = false
	s.data = data
	return s


func has_sound(name: String) -> bool:
	_build()
	return _streams.has(name)


func buffer_size(name: String) -> int:
	## The sound's PCM bytes (two a sample), or 0 for a name with none.
	_build()
	return (_streams[name] as AudioStreamWAV).data.size() if _streams.has(name) else 0


func unlock() -> void:
	## The player's first input: from now on sounds play.
	_unlocked = true


func resolve_step_sound() -> String:
	## The sound for a step on the ground under the body: ground_at says "grass" or "stone"; dirt, nothing or no hook
	## is the plain step.
	if ground_at.is_valid():
		match str(ground_at.call()):
			"grass":
				return "step_grass"
			"stone":
				return "step_stone"
	return "step"


static func loudest(names: Array) -> String:
	## Of the sounds a beat asks for, the one it plays: the first by RANK; a name RANK doesn't list ranks after all
	## that it does (the first such one asked for wins among them). "" for none.
	var best := ""
	var best_rank := RANK.size() + 1
	for n in names:
		var s := str(n)
		if s == "":
			continue
		var r := RANK.find(s)
		if r < 0:
			r = RANK.size()
		if r < best_rank:
			best = s
			best_rank = r
	return best


func play(name: String) -> void:
	history.append(name)  # what was asked for, before the mute and the browser's unlock decide whether it is heard
	if history.size() > HISTORY:
		history = history.slice(history.size() - HISTORY)
	if name == "step":
		name = resolve_step_sound()
	if _muted or not _unlocked or not _streams.has(name) or _players.is_empty():
		return
	var p: AudioStreamPlayer = null
	for q in _players:
		if not q.playing:
			p = q
			break
	if p == null:  # all busy: the oldest gives way
		p = _players[_next % _players.size()]
		_next += 1
	p.stream = _streams[name]
	p.volume_db = _volume_db
	p.play()


func set_muted(b: bool) -> void:
	_muted = b
	_saved_muted = b
	if b:
		for p in _players:
			p.stop()
		for p in [_amb_day_player, _amb_night_player]:
			if p != null:
				p.stop()
	_save()


func is_muted() -> bool:
	return _muted


func set_volume_db(v: float) -> void:
	_volume_db = clampf(v, -60.0, 6.0)
	for p in _players:
		p.volume_db = _volume_db
	_save()


func get_volume_db() -> float:
	return _volume_db


func set_ambience_on(b: bool) -> void:
	_ambience_on = b
	if not b:
		for p in [_amb_day_player, _amb_night_player]:
			if p != null:
				p.stop()
	_save()


func is_ambience_on() -> bool:
	return _ambience_on


func set_ambience_db(v: float) -> void:
	_ambience_db = clampf(v, -60.0, 0.0)
	_save()


func get_ambience_db() -> float:
	return _ambience_db


static func ambience_gains(hour: float) -> Vector2:
	## (day, night) weights of the two beds for the world's hour: the day's from dawn at 5 to 7 until dusk at 19 to 21.
	## Below 0 (no hour known): neither.
	if hour < 0.0:
		return Vector2.ZERO
	var h := fposmod(hour, 24.0)
	var day := smoothstep(5.0, 7.0, h) * (1.0 - smoothstep(19.0, 21.0, h))
	return Vector2(day, 1.0 - day)


func ambience_ready() -> bool:
	return _amb_day != null and _amb_night != null


func ensure_ambience_ready() -> void:
	## Builds both beds now, all the chunks at once: for a headless test (the game's own _process does a chunk a frame).
	while not ambience_ready():
		_amb_advance()


func _amb_advance() -> void:
	## One chunk of the next unfinished bed.
	if _bed_day == null:
		_bed_day = _bed_new(false)
	if _bed_night == null:
		_bed_night = _bed_new(true)
	var b: Bed = _bed_day if _amb_day == null else _bed_night
	if _bed_step(b):
		var s := _bed_stream(b)
		if b.night:
			_amb_night = s
		else:
			_amb_day = s


static func _bed_new(night: bool) -> Bed:
	var b := Bed.new()
	b.night = night
	b.rnd = 4242 if night else 777  # a fixed integer seed: the same bed every run
	b.noise.resize(AMB_FRAMES + AMB_FADE)
	return b


static func _bed_step(b: Bed) -> bool:
	## Advances a bed by one chunk; true once it is finished.
	match b.phase:
		0:
			var end := mini(b.i + AMB_CHUNK, AMB_FRAMES + AMB_FADE)
			var k := 0.03 if b.night else 0.08  # a one-pole low-pass: a breeze, not a hiss
			for i in range(b.i, end):
				b.rnd = (b.rnd * 1103515245 + 12345) & 0x7FFFFFFF
				b.lp += (float((b.rnd >> 8) % 2000) / 1000.0 - 1.0 - b.lp) * k
				b.noise[i] = b.lp
			b.i = end
			if end >= AMB_FRAMES + AMB_FADE:
				b.phase = 1
		1:
			b.noise = _crossfade_loop(b.noise, AMB_FRAMES, AMB_FADE)
			b.data.resize(AMB_FRAMES * 2)
			b.i = 0
			b.phase = 2
		2:
			var end := mini(b.i + AMB_CHUNK, AMB_FRAMES)
			for i in range(b.i, end):
				var v := _bed_sample(b.night, i, b.noise[i])
				v *= minf(1.0, float(mini(i, AMB_FRAMES - 1 - i)) / float(AMB_EDGE))  # 3 ms to silence at the seam: no tick
				b.data.encode_s16(i * 2, int(clampf(v, -1.0, 1.0) * 32000.0))
			b.i = end
			if end >= AMB_FRAMES:
				b.phase = 3
	return b.phase == 3


static func _crossfade_loop(buf: PackedFloat32Array, frames: int, fade: int) -> PackedFloat32Array:
	## `buf` holds frames + fade samples of one unbroken signal. The loop is its first `frames`, with the extra
	## samples (which carry on from the last) folded equal-power into the head, so the last sample runs straight on
	## into the first and the seam has no click.
	var out := buf.slice(0, frames)
	for j in fade:
		var u := (float(j) + 0.5) / float(fade)
		out[j] = buf[j] * sin(u * PI / 2.0) + buf[frames + j] * cos(u * PI / 2.0)
	return out


static func _bed_sample(night: bool, i: int, noise: float) -> float:
	## Sample i of a bed: its looped noise plus the periodic waves, each a whole number of cycles in 8 s.
	var t := float(i) / RATE
	var slow := sin(TAU * 0.25 * t)  # 0.25 Hz: two cycles in the loop
	var v := 0.0
	if not night:
		v = noise * 2.0 * (0.55 + 0.45 * slow)
		for c in CHIRPS:
			var x := (t - float(c[0])) / float(c[1])
			if x >= 0.0 and x < 1.0:
				var dt := t - float(c[0])
				var ph := float(c[2]) * dt + 0.5 * (float(c[3]) - float(c[2])) * dt * dt / float(c[1])
				v += sin(TAU * ph) * pow(sin(PI * x), 2.0) * 0.12
	else:
		v = noise * 1.2
		for grp in CRICKETS:
			for g in grp[2]:
				var x := (t - float(g[0])) / float(g[1])
				if x >= 0.0 and x < 1.0:
					var gate := maxf(0.0, sin(TAU * 30.0 * t))
					v += sin(TAU * float(grp[0]) * t) * gate * pow(sin(PI * x), 2.0) * float(grp[1])
		v += (0.022 * sin(TAU * 110.0 * t) + 0.012 * sin(TAU * 165.0 * t)) * (0.8 + 0.2 * slow)
	return v


static func _bed_stream(b: Bed) -> AudioStreamWAV:
	var s := AudioStreamWAV.new()
	s.format = AudioStreamWAV.FORMAT_16_BITS
	s.mix_rate = RATE
	s.stereo = false
	s.data = b.data
	s.loop_mode = AudioStreamWAV.LOOP_FORWARD
	s.loop_begin = 0
	s.loop_end = AMB_FRAMES
	return s


func _process(_delta: float) -> void:
	if not _unlocked:
		return  # a browser plays nothing before the first input: nothing is built either
	if not ambience_ready():
		_amb_advance()
	var gains := Vector2.ZERO
	if _ambience_on and not _muted and hour_at.is_valid():
		gains = ambience_gains(float(hour_at.call()))
	_amb_set(_amb_day_player, _amb_day, gains.x)
	_amb_set(_amb_night_player, _amb_night, gains.y)


func _amb_set(p: AudioStreamPlayer, s: AudioStreamWAV, w: float) -> void:
	if p == null:
		return
	if s == null or w < 0.005:
		if p.playing:
			p.stop()
		return
	if p.stream != s:
		p.stream = s
	p.volume_db = _ambience_db + linear_to_db(w)
	if not p.playing:
		p.play()


func _load() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(CFG) == OK:
		_muted = bool(cfg.get_value("audio", "muted", _muted))
		_saved_muted = _muted
		_volume_db = clampf(float(cfg.get_value("audio", "volume_db", _volume_db)), -60.0, 6.0)
		_ambience_on = bool(cfg.get_value("audio", "ambience_on", _ambience_on))
		_ambience_db = clampf(float(cfg.get_value("audio", "ambience_db", _ambience_db)), -60.0, 0.0)


func _save() -> void:
	var cfg := ConfigFile.new()
	cfg.load(CFG)  # keep whatever else is there; a missing file is fine
	cfg.set_value("audio", "muted", _saved_muted)
	cfg.set_value("audio", "volume_db", _volume_db)
	cfg.set_value("audio", "ambience_on", _ambience_on)
	cfg.set_value("audio", "ambience_db", _ambience_db)
	cfg.save(CFG)  # a page with no storage just doesn't remember
