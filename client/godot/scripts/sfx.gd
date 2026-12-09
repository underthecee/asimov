# The client's small sounds (Lane 4 slice B): soft chimes and clicks for steps, talk, goods, promises, the map and
# the hour, synthesised here into 16-bit PCM when the node is ready. No audio files and no AudioStreamGenerator
# (a Web export plays a WAV stream without threads). Silent until unlock() (a browser lets a page play sound
# only after the player's first input); muted and volume_db persist in user://settings.cfg.
extends Node

const RATE := 22050
const POOL := 4
const CFG := "user://settings.cfg"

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
}

var _streams := {}
var _players: Array[AudioStreamPlayer] = []
var _next := 0
var _muted := false
var _volume_db := -6.0
var _unlocked := false


func _ready() -> void:
	_build()
	_load()
	for i in POOL:
		var p := AudioStreamPlayer.new()
		p.volume_db = _volume_db
		add_child(p)
		_players.append(p)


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


func play(name: String) -> void:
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
	if b:
		for p in _players:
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


func _load() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(CFG) == OK:
		_muted = bool(cfg.get_value("audio", "muted", _muted))
		_volume_db = clampf(float(cfg.get_value("audio", "volume_db", _volume_db)), -60.0, 6.0)


func _save() -> void:
	var cfg := ConfigFile.new()
	cfg.load(CFG)  # keep whatever else is there; a missing file is fine
	cfg.set_value("audio", "muted", _muted)
	cfg.set_value("audio", "volume_db", _volume_db)
	cfg.save(CFG)  # a page with no storage just doesn't remember
