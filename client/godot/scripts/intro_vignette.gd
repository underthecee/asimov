# Client Track 2 (game feel): the opening vignette, a chapter card over the clean view the moment the player steps
# into a body. Top to bottom: the village day ("DAY 1 · AORANGI"), who you are (a pixel portrait, your name, your
# trade and its place, the hour and where you stand), what your trade is, the one stake pressing on you right now,
# a three-beat strip of how to play (Move & Click · Speak Freely · Keep Your Word), and one brass button,
# "Step into Aorangi →". Every word about you is read from the snapshot (task_deck.gd reads the same one; its
# make_snap() builds it from what ctl_inhabitant holds), never invented. The opening hook, most pressing first:
#   1. a promise open between you and someone (owed to you, then by you, the soonest due), a word broken and not
#      made good, an ask waiting on you;
#   2. a fever (yours, your kin's, a neighbour's beside you), else the latest line of your own notes, memory or
#      records (`me.notes` / `me.memory` / `me.records`);
#   3. hunger, a good your trade needs today and lacks (with its price), the stall out of what you need;
#   4. your trade's work at its place, and what you carry.
# Below the hook, the last thing your body remembers doing (`view.recent`), quietly, and said to you: the note's
# first person turned ("said to me" is "said to you"), the words said aloud in it kept as they were said.
# Whether it opens is enabled(). The button, Enter, Space or Esc put it away: `dismissed` at once (a controller
# plays sfx "intro_begin" and gives the keys back), then a FADE_S fade. Nothing in it ever takes the keys: every
# Control is FOCUS_NONE, keys reach it through _unhandled_input (or handle_key(), for a controller that routes them
# itself), and while it is open no other plain key walks the body under it. Drawn with game_look.gd's Twilight
# Brackets kit: the plate over a dark scrim, pale-gold brackets and accents, cream words at 7:1 and sky-slate at
# 4.5:1, the arrow drawn as a shape (the web export's font has no arrow glyph). tests/test_intro_vignette.gd.
extends Control

signal dismissed

const Look := preload("res://scripts/game_look.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Deck := preload("res://scripts/task_deck.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Game := preload("res://scripts/game_rules.gd")
const Art := preload("res://scripts/art.gd")

const TITLE := "AORANGI"   # scripts/web_play.py GAME_TITLE, session_arc.GAME_TITLE
const CTA := "Step into Aorangi"
const CTA_HINT := "Enter or Space to begin"
const BEATS := [["Move & Click", "WASD, or click to walk"],   # each hint one line in its third of the card
		["Speak Freely", "Walk up, press Enter, talk"],
		["Keep Your Word", "The village remembers"]]
const FADE_IN_S := 0.35
const FADE_S := 0.28
const CARD_W := 600.0      # at most; a narrow screen gets a narrower card, a short one a smaller
const PAD_X := 30.0
const PAD_Y := 24.0
const FACE := 72.0         # the portrait's side, in the client's units
const SCRIM := Color(0.02, 0.035, 0.06, 0.56)
const LINE_MAX := 170      # a hook or a memory line is read at a glance
const OFF_FLAGS := ["no-intro", "clean", "off"]   # with Card.OFF: launches that keep their first frame as it was
const YES := ["1", "true", "yes", "on"]
const NO := ["0", "false", "no", "off"]
# What each trade is, said to you, in the engine's own terms: where its day is spent (sim_base.WORKPLACE) and what
# it makes or keeps (sim.py produce, goods.GOODS makers and users). Each one line on the full card.
const ROLE_LINES := {
	"farmer": "You work the plots in the field, growing the food families eat.",
	"woodcutter": "You cut wood in the woods: the wood the workshop's crafters work with.",
	"crafter": "You work the bench at the workshop, making the tools others work with.",
	"trader": "You keep to the market, where food and goods change hands for coin.",
	"guard": "You keep watch over the plaza, where the whole village passes and talks.",
	"healer": "You make remedies at the plaza for anyone down with a fever.",
	"child": "Too young for a trade, you spend your days at the plaza and at home.",
	"elder": "Past working age, you spend your days at the plaza with neighbours.",
}
const ROLE_LINE_ELSE := "You live in Aorangi, among neighbours who each keep their own day."

var _built := false
var _state := "closed"     # closed, opening, open, closing
var _t := 0.0              # seconds into the current fade
var _ever := false         # it has opened once: a later populate() only brings its words up to date
var _my_id := -1
var _role := ""
var _content := {}

var _scrim: ColorRect
var _card: PanelContainer
var _col: VBoxContainer
var _header: Label
var _frame: Control
var _portrait: TextureRect
var _name: Label
var _role_tag: Label
var _where: Label
var _role_line: Label
var _hook_box: PanelContainer
var _hook_label: Label
var _hook_text: Label
var _memory: Label
var _beat_cols: Array = []
var _cta: Button
var _cta_hint: Label

static var _caps: FontVariation = null
static var _well: StyleBoxFlat = null


# ---------------------------------------------------------------- when it shows

static func enabled(args, web: bool, game: bool) -> bool:
	## Whether the vignette opens in this launch. `args` is the launch's arguments, either the raw command line
	## (OS.get_cmdline_user_args(): "--intro 1", "--intro=1", a bare "--no-intro") or main.gd's parsed Dictionary
	## (with web_args' page query merged in). Never outside the clean view, never in a launch the arrival card is
	## kept off for (onboard_card.OFF: a saved frame, a deal, the panels, a say, a trade), nor with --no-intro,
	## --clean, --off or --intro 0. On by default in a browser; on the desktop only with --intro 1, and never with
	## --brief 1 there (that launch is the arrival card's own: tests/test_arrival_backlog.gd).
	if not game:
		return false
	var a := flags(args)
	for k in Card.OFF:
		if a.has(k):
			return false
	for k in OFF_FLAGS:
		if a.has(k) and not str(a[k]).to_lower() in NO:
			return false
	var intro := str(a.get("intro", "")).to_lower()
	if intro in NO:
		return false
	if not web and a.has("brief") and str(a["brief"]) != "0":
		return false
	if intro in YES:
		return true
	return web


static func flags(args) -> Dictionary:
	## The arguments as {name: value}: a Dictionary as it is (a key main.gd kept whole as "intro=1" split at its
	## "="); a list of words read as "--name value", "--name=value", or a bare "--name" (value "1").
	var out := {}
	if args is Dictionary:
		for k in args:
			var key := str(k).trim_prefix("--")
			if key.contains("="):
				out[key.get_slice("=", 0)] = key.substr(key.find("=") + 1)
			else:
				out[key] = args[k]
		return out
	var words := []
	if args is PackedStringArray or args is Array:
		for x in args:
			words.append(str(x))
	var i := 0
	while i < words.size():
		var w: String = words[i]
		if w.begins_with("--") and w.length() > 2:
			var body := w.substr(2)
			if body.contains("="):
				out[body.get_slice("=", 0)] = body.substr(body.find("=") + 1)
			elif i + 1 < words.size() and not str(words[i + 1]).begins_with("--"):
				out[body] = words[i + 1]
				i += 1
			else:
				out[body] = "1"
		i += 1
	return out


# ---------------------------------------------------------------- what it says (pure)

static func content(snap: Dictionary, my_id: int) -> Dictionary:
	## Everything the card says, read from `snap`: {header, name, role, role_tag, role_line, where, hook: {kind,
	## label, text, target}, memory, beats, cta}.
	var cx := Deck.context(snap, my_id)
	var me: Dictionary = cx["me"]
	var role := str(me.get("role", ""))
	var nm := str(me.get("name", "")).strip_edges()
	return {"header": day_header(int(cx["tick"]), int(cx["per_day"])), "name": nm if nm != "" else "A villager",
			"role": role, "role_tag": role_tag(role), "role_line": role_line(role),
			"where": where_line(cx["v"], me, int(cx["tick"]), int(cx["per_day"])),
			"hook": opening_hook(snap, my_id, cx), "memory": recent_line(cx["v"]), "beats": BEATS, "cta": CTA}


static func day_header(tick: int, per_day: int) -> String:
	return "DAY %d · %s" % [maxi(0, tick) / maxi(1, per_day) + 1, TITLE]


static func role_tag(role: String) -> String:
	## "CRAFTER · THE WORKSHOP": the trade and where its day is spent.
	if role == "":
		return "VILLAGER · %s" % TITLE
	return "%s · %s" % [role.to_upper(), Deck.place_words(Deck.role_place(role)).to_upper()]


static func role_line(role: String) -> String:
	return str(ROLE_LINES.get(role, ROLE_LINE_ELSE))


static func where_line(v: Dictionary, me: Dictionary, tick: int, per_day: int) -> String:
	## The hour and where your body is: "10:00 · at the plaza", "21:40 · asleep at your home".
	var clk := Words.clock(tick, per_day).get_slice(", ", 1)
	if v.get("asleep", false):
		return "%s · asleep at %s" % [clk, Words.place(v.get("place"), me)]
	var r = v.get("route")
	if v.get("place") == null and r is Dictionary:
		return "%s · walking to %s" % [clk, Words.place(r.get("to"), me)]
	if v.get("place") == null:
		return "%s · out in the open" % clk
	return "%s · at %s" % [clk, Words.place(v.get("place"), me)]


static func opening_hook(snap: Dictionary, my_id: int, cx: Dictionary = {}) -> Dictionary:
	## The one stake that opens the story: {kind, label, text, target ({"agent_id"} and/or {"place"}, or {})}.
	## kind is promise, word, ask (1), sick, memory (2), food, need (3) or trade (4), in that order of priority.
	if cx.is_empty():
		cx = Deck.context(snap, my_id)
	var v: Dictionary = cx["v"]
	var me: Dictionary = cx["me"]
	var st: Dictionary = cx["stakes"]
	# 1. a promise, a word, an ask
	for side in ["owed", "owe"]:
		var c := Deck._soonest(st.get(side, []))
		if not c.is_empty():
			return _hook("promise", "A PROMISE OWED TO YOU" if side == "owed" else "A PROMISE YOU MADE",
					_promise_text(cx, side, c), Deck.debt_task(cx, side, c)["target"])
	for them in st.get("broke_to", []):
		return _hook("word", "A WORD YOU BROKE", "You broke your word to %s, and it hasn't been made good." % _full(cx, int(them)),
				{"agent_id": int(them)})
	for them in st.get("broken_by", []):
		return _hook("word", "A WORD BROKEN TO YOU", "%s broke their word to you, and hasn't made it good." % _full(cx, int(them)),
				{"agent_id": int(them)})
	var ap := Game.ask_prompt(v)
	if not ap.is_empty():
		return _hook("ask", "SOMEONE IS ASKING", str(ap.get("line", "")), {"agent_id": int(ap.get("from", -1))})
	# 2. a fever, else what is on your mind
	if Deck._ill(v.get("sick")):
		var days := int(v["sick"]) if not v["sick"] is bool else 1
		var goods = v.get("goods")
		var has := goods is Dictionary and Deck._int(goods.get("remedy"), 0) > 0
		return _hook("sick", "FEVER", "You have a fever, %d %s left of it. %s" % [days, "day" if days == 1 else "days",
				"You carry a remedy." if has else "A remedy would help; the market may have one."],
				{} if has else {"place": "market"})
	for id in cx["people"]:
		var p: Dictionary = cx["people"][id]
		if p.get("sick", false) and Deck._awake(p) and (cx["kin"].has(id) or cx["near"].has(id)):
			return _hook("sick", "KIN IN NEED" if cx["kin"].has(id) else "A NEIGHBOUR IN NEED",
					("%s, your kin, is feverish." if cx["kin"].has(id) else "%s is feverish, here beside you.") % _full(cx, id),
					{"agent_id": id})
	var mind := memory_of(snap, me)
	if mind != "":
		return _hook("memory", "ON YOUR MIND", mind, {})
	# 3. hunger, a good your trade lacks, the stall
	if Deck.hungry(v):
		var food := Deck._int(v.get("food"), 0)
		var price := Deck._int(v.get("food_price"), 0)
		var text := "You're hungry, and carry %d food." % food if food > 0 else "You're hungry, and you carry no food."
		if food <= 0 and price > 0:
			text += " Food sells for %d coin at the market." % price
		return _hook("food", "HUNGER", text, {} if food > 0 else {"place": "market"})
	var need = v.get("need")
	if need is Array and not need.is_empty() and str(need[0]).strip_edges() != "":
		var g := str(need[0]).strip_edges()
		var text := "Your work needs %s today, and you have none." % g.replace("_", " ")
		var prices = v.get("prices")
		if prices is Dictionary and Deck._int(prices.get(g), 0) > 0:
			text += " It sells for %d coin at the market." % Deck._int(prices[g])
		var stall = v.get("stall")
		if stall is Dictionary and stall.has(g) and Deck._int(stall[g], 0) <= 0:
			text += " The stall here has none left."
		return _hook("need", "SHORT OF %s" % g.replace("_", " ").to_upper(), text, {"place": "market"})
	# 4. your trade
	var role := str(me.get("role", ""))
	var work := Deck.work_title(role, v) if not role in Deck.NO_TRADE else "Spend the day at the plaza"
	return _hook("trade", "YOUR TRADE", "%s. %s" % [work, carry_line(v)], {"place": Deck.role_place(role)})


static func carry_line(v: Dictionary) -> String:
	## What you carry, in words: "You carry 3 food and 9 coin.", "You carry no food, 4 coin, 1 hoe and 3 wood."
	var items := []
	for k in ["food", "coin"]:
		var n := Deck._int(v.get(k), 0)
		items.append(("%d %s" % [n, k]) if n > 0 else "no " + k)
	var goods = v.get("goods")
	if goods is Dictionary:
		var keys: Array = goods.keys()
		keys.sort()
		for g in keys:
			var n := Deck._int(goods[g], 0)
			if n > 0:
				items.append("%d %s" % [n, str(g).replace("_", " ")])
	return "You carry %s and %s." % [", ".join(items.slice(0, items.size() - 1)), items[-1]]


static func memory_of(snap: Dictionary, me: Dictionary) -> String:
	## The latest line of your own notes, memory or records (on `me`, else the snapshot): a string's last line, a
	## list's last entry (or its text); a bullet or heading mark stripped. "" with none.
	for src in [me, snap]:
		for k in ["notes", "memory", "records"]:
			var m = src.get(k)
			var line := ""
			if m is String:
				var rows := (m as String).split("\n", false)
				for j in range(rows.size() - 1, -1, -1):
					if rows[j].strip_edges() != "":
						line = rows[j]
						break
			elif m is Array and not m.is_empty():
				for j in range(m.size() - 1, -1, -1):
					var x = m[j]
					if x is Dictionary:
						x = x.get("text", x.get("line", x.get("note", "")))
					if x != null and str(x).strip_edges() != "":
						line = str(x)
						break
			line = line.strip_edges().trim_prefix("- ").trim_prefix("* ").lstrip("#").strip_edges()
			if line != "":
				return _fit(Card._no_ids(line))
	return ""


static func recent_line(v: Dictionary) -> String:
	## The last thing your body remembers doing (view.recent: "09:50 talked with Tariel Talenba at the plaza"), as
	## "Last you remember: talked with Tariel Talenba at the plaza, 09:50.", said to you (said_to_you: the engine keeps
	## a villager's notes in its own first person, '21:40 Islende Lenlenlu said to me: "Good to see you."', and the
	## card reads 'Last you remember: Islende Lenlenlu said to you: "Good to see you.", 21:40.'). "" with none.
	var r = v.get("recent")
	if not r is Array or r.is_empty():
		return ""
	var s := str(r[-1]).strip_edges()
	if s == "":
		return ""
	var at := ""
	if s.length() > 6 and s[2] == ":" and s.left(2).is_valid_int() and s.substr(3, 2).is_valid_int() and s[5] == " ":
		at = s.left(5)
		s = s.substr(6)
	return _fit("Last you remember: %s%s." % [said_to_you(Card._no_ids(s)).rstrip("."), (", " + at) if at != "" else ""])


const THOUGHT := "I thought:"   # sim_choose: "I thought: " and a mind's thought, noted in its own words
# The first person of a villager's notes (sim._note and its callers) as said to you, by recent_line. Only these
# words, whole and in lower case but for I: a villager's name is a capitalised run of syllables (params._name), so
# "Mine Talenba" is never "mine".
const YOU_WORDS := {"I": "you", "I'm": "you're", "I'll": "you'll", "I'd": "you'd", "I've": "you've", "I am": "you are",
		"I was": "you were", "me": "you", "my": "your", "mine": "yours", "myself": "yourself", "we": "you",
		"we're": "you're", "we'll": "you'll", "we'd": "you'd", "we've": "you've", "us": "you", "our": "your",
		"ours": "yours", "ourselves": "yourselves"}
const YOU_RE := "\\b(?:I am|I was|I['’](?:m|ll|d|ve)|I|me|my|mine|myself|we['’](?:re|ll|d|ve)|we|us|our|ours|ourselves)\\b"


static func said_to_you(note: String) -> String:
	## One of your own notes, kept by the engine in the first person ('Saro Talenba said to me: "Good to see you."',
	## "I owe Saro nothing now; I no longer mean to: check on my family", "my hoe wore out while working"), as the
	## card says it to you: 'Saro Talenba said to you: "Good to see you."', "you owe Saro nothing now; you no longer
	## mean to: check on your family", "your hoe wore out while working". What was said aloud, from the first double
	## quote to the last (to the end, where a cut left it open), is kept word for word, and a thought is quoted as
	## one ("I thought: I'll buy." is 'you thought: "I'll buy."'). A note with no first person in it ("talked with
	## Tariel Talenba at the plaza", "woke up") reads as it was.
	var s := note.strip_edges()
	if s.begins_with(THOUGHT):
		var t := s.substr(THOUGHT.length()).strip_edges()
		return "you thought: \"%s\"" % t if t != "" else "you thought"
	var a := s.find("\"")
	if a < 0:
		return _you(s)
	var b := s.rfind("\"")
	var past := b + 1 if b > a else s.length()  # just after the words said
	return _you(s.left(a)) + s.substr(a, past - a) + _you(s.substr(past))


static func _you(text: String) -> String:
	## `text`, with no words said aloud in it, its first person said to you word by word (YOU_WORDS), "You" where it
	## begins a sentence; a curly apostrophe stays curly.
	if text == "":
		return text
	var re := RegEx.new()
	re.compile(YOU_RE)
	var out := ""
	var at := 0
	for m: RegExMatch in re.search_all(text):
		var w: String = m.get_string()
		var to := str(YOU_WORDS.get(w.replace("’", "'"), w))
		if w.contains("’"):
			to = to.replace("'", "’")
		var start: int = m.get_start()
		var before := text.left(start).strip_edges(false, true)
		if before.ends_with(".") or before.ends_with("!") or before.ends_with("?"):
			to = to.left(1).to_upper() + to.substr(1)
		out += text.substr(at, start - at) + to
		at = m.get_end()
	return out + text.substr(at)


static func _promise_text(cx: Dictionary, side: String, c: Dictionary) -> String:
	## The promise in a sentence, as the arrival card says one: "Nebane Kaorri owes you 6 coin by dusk today."
	var owed := side == "owed"
	var them := Deck._int(c.get("by") if owed else c.get("to"))
	var who := _full(cx, them)
	var when := Card.when(c, int(cx["tick"]), cx["names"], cx["me"])
	if str(c.get("kind", "")) == "come":
		var verb := "meet" if (c.get("at") != null and str(c.get("tw", "")) != "soon") else "visit"
		return ("%s promised to %s you %s." % [who, verb, when]) if owed else ("You promised to %s %s %s." % [verb, who, when])
	var what := Deck.goods_words(c.get("what", {}))
	return ("%s owes you %s %s." % [who, what, when]) if owed else ("You owe %s %s %s." % [who, what, when])


static func _hook(kind: String, label: String, text: String, target: Dictionary) -> Dictionary:
	return {"kind": kind, "label": label, "text": _fit(text), "target": target}


static func _full(cx: Dictionary, id: int) -> String:
	var n := str(cx["names"].get(id, ""))
	if n == "" and cx["people"].has(id):
		n = str(cx["people"][id].get("name", ""))
	return n if n.strip_edges() != "" else "Someone"


static func _fit(s: String) -> String:
	return s if s.length() <= LINE_MAX else s.substr(0, LINE_MAX - 1) + "…"


# ---------------------------------------------------------------- the card

func _ready() -> void:
	build()


func build() -> void:
	## The card's controls, once (also from _ready), hidden until open(). Safe headless and under a CanvasLayer, a
	## Control or nothing: it fills its parent (or the screen) and centres the card in it.
	if _built:
		return
	_built = true
	name = "IntroVignette"
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	focus_mode = Control.FOCUS_NONE
	mouse_filter = Control.MOUSE_FILTER_STOP  # while open, a click around the card never walks the body under it
	visible = false
	_scrim = ColorRect.new()
	_scrim.name = "Scrim"
	_scrim.color = SCRIM
	_scrim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_quiet(_scrim)
	add_child(_scrim)
	_card = PanelContainer.new()
	_card.name = "Card"
	_card.focus_mode = Control.FOCUS_NONE
	_card.mouse_filter = Control.MOUSE_FILTER_STOP
	var plate := Look.box(Color(Look.INK, Look.PLATE_ALPHA), Color(Look.DOCK_BRACKET, 0.45), 2, 1, 18)
	plate.content_margin_left = PAD_X
	plate.content_margin_right = PAD_X
	plate.content_margin_top = PAD_Y
	plate.content_margin_bottom = PAD_Y
	_card.add_theme_stylebox_override("panel", plate)
	_card.draw.connect(_draw_card)
	add_child(_card)
	_col = VBoxContainer.new()
	_col.add_theme_constant_override("separation", 12)
	_quiet(_col)
	_card.add_child(_col)
	_header = _label(Look.FS_SMALL, Look.DOCK_BRACKET, _caps_font())
	_header.name = "Header"
	_header.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_col.add_child(_header)
	var rule := Control.new()
	rule.custom_minimum_size = Vector2(0, 4)
	_quiet(rule)
	rule.draw.connect(func():
		var mid := rule.size.x / 2.0
		rule.draw_line(Vector2(mid - 40.0, 1.0), Vector2(mid + 40.0, 1.0), Color(Look.DOCK_BRACKET, 0.85), 1.5))
	_col.add_child(rule)
	var who := HBoxContainer.new()
	who.add_theme_constant_override("separation", 18)
	_quiet(who)
	_col.add_child(who)
	_frame = Control.new()
	_frame.name = "Portrait"
	_frame.custom_minimum_size = Vector2(FACE + 12.0, FACE + 12.0)
	_frame.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_quiet(_frame)
	_frame.draw.connect(_draw_portrait)
	who.add_child(_frame)
	_portrait = TextureRect.new()
	_portrait.name = "RoleTexture"
	_portrait.position = Vector2(6, 6)
	_portrait.size = Vector2(FACE, FACE)
	_portrait.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_portrait.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	_portrait.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_portrait.visible = false
	_quiet(_portrait)
	_frame.add_child(_portrait)
	var who_col := VBoxContainer.new()
	who_col.add_theme_constant_override("separation", 3)
	who_col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	who_col.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_quiet(who_col)
	who.add_child(who_col)
	_name = _label(Look.FS + 9, Look.TEXT, Look.bold())
	_name.name = "Name"
	_name.clip_text = true
	_name.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	who_col.add_child(_name)
	_role_tag = _label(Look.FS_SMALL, Look.DOCK_BRACKET, _caps_font())
	_role_tag.name = "RoleTag"
	who_col.add_child(_role_tag)
	_where = _label(Look.FS_SMALL, Look.MUTED)
	_where.name = "Where"
	who_col.add_child(_where)
	_role_line = _label(Look.FS, Look.TEXT, null, true)
	_role_line.name = "RoleLine"
	_col.add_child(_role_line)
	_hook_box = PanelContainer.new()
	_hook_box.name = "Hook"
	_quiet(_hook_box)
	var inset := StyleBoxFlat.new()
	inset.bg_color = Color(1, 1, 1, 0.04)
	inset.border_color = Look.DOCK_BRACKET
	inset.border_width_left = 3
	inset.content_margin_left = 15
	inset.content_margin_right = 12
	inset.content_margin_top = 10
	inset.content_margin_bottom = 11
	_hook_box.add_theme_stylebox_override("panel", inset)
	_col.add_child(_hook_box)
	var hook_col := VBoxContainer.new()
	hook_col.add_theme_constant_override("separation", 4)
	_quiet(hook_col)
	_hook_box.add_child(hook_col)
	_hook_label = _label(Look.FS_SMALL, Look.DOCK_BRACKET, _caps_font())
	_hook_label.name = "HookLabel"
	hook_col.add_child(_hook_label)
	_hook_text = _label(Look.FS + 1, Look.WARM, null, true)
	_hook_text.name = "HookText"
	hook_col.add_child(_hook_text)
	_memory = _label(Look.FS_SMALL, Look.MUTED, null, true)
	_memory.name = "Memory"
	hook_col.add_child(_memory)
	var beats := HBoxContainer.new()
	beats.name = "HowToPlay"
	beats.add_theme_constant_override("separation", 14)
	_quiet(beats)
	_col.add_child(beats)
	for i in BEATS.size():
		var bc := VBoxContainer.new()
		bc.add_theme_constant_override("separation", 2)
		bc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		bc.size_flags_stretch_ratio = 1.0
		_quiet(bc)
		beats.add_child(bc)
		var top := HBoxContainer.new()
		top.add_theme_constant_override("separation", 7)
		_quiet(top)
		bc.add_child(top)
		var num := _label(Look.FS_SMALL + 1, Look.DOCK_BRACKET, Look.bold())
		num.text = str(i + 1)
		top.add_child(num)
		var bt := _label(Look.FS_SMALL + 1, Look.TEXT, Look.bold())
		bt.name = "Beat%d" % i
		bt.text = str(BEATS[i][0])
		top.add_child(bt)
		var bh := _label(Look.FS_SMALL, Look.MUTED, null, true)
		bh.name = "BeatHint%d" % i
		bh.text = str(BEATS[i][1])
		bc.add_child(bh)
		_beat_cols.append(bc)
	var cta_row := HBoxContainer.new()
	cta_row.alignment = BoxContainer.ALIGNMENT_CENTER
	_quiet(cta_row)
	_col.add_child(cta_row)
	_cta = Button.new()
	_cta.name = "StepInBtn"
	_cta.text = CTA
	_cta.focus_mode = Control.FOCUS_NONE
	_cta.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	_cta.add_theme_font_override("font", Look.bold())
	_cta.add_theme_font_size_override("font_size", Look.FS + 1)
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color", "font_hover_pressed_color",
			"font_disabled_color"]:
		_cta.add_theme_color_override(k, Color(0, 0, 0, 0))  # drawn by _draw_cta: the arrow is a shape, not a glyph
	_cta.add_theme_stylebox_override("normal", cta_box(Look.DOCK_BRACKET))
	_cta.add_theme_stylebox_override("hover", cta_box(CTA_HOVER))
	_cta.add_theme_stylebox_override("hover_pressed", cta_box(CTA_PRESSED))
	_cta.add_theme_stylebox_override("pressed", cta_box(CTA_PRESSED))
	_cta.add_theme_stylebox_override("disabled", cta_box(Look.DOCK_BRACKET))
	_cta.add_theme_stylebox_override("focus", StyleBoxEmpty.new())
	_cta.custom_minimum_size = Vector2(Look.width(CTA, Look.FS + 1, Look.bold()) + 92.0, 44.0)
	_cta.pressed.connect(dismiss)
	_cta.draw.connect(_draw_cta)
	cta_row.add_child(_cta)
	_cta_hint = _label(Look.FS_SMALL, Look.MUTED)
	_cta_hint.name = "Hint"
	_cta_hint.text = CTA_HINT
	_cta_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_col.add_child(_cta_hint)
	resized.connect(_relayout)


const CTA_HOVER := Color(0.93, 0.85, 0.66)    # the brass, lit under the pointer
const CTA_PRESSED := Color(0.75, 0.67, 0.5)   # ... and pressed


static func cta_box(fill: Color) -> StyleBoxFlat:
	## The button: a brass bar with a darker foot, so it reads as one to press.
	var sb := StyleBoxFlat.new()
	sb.bg_color = fill
	sb.border_color = Look.KEY_FOOT
	sb.border_width_bottom = 3
	sb.set_corner_radius_all(2)
	sb.content_margin_left = 26
	sb.content_margin_right = 26
	sb.content_margin_top = 9
	sb.content_margin_bottom = 11
	sb.shadow_color = Color(0.03, 0.05, 0.09, 0.4)
	sb.shadow_size = 6
	sb.shadow_offset = Vector2(0, 3)
	return sb


func populate(snap: Dictionary, my_id: int, role_tex: Texture2D = null) -> void:
	## Fills the card from `snap` (content()) and, the first time, opens it; later calls (a backlog chunk landing)
	## only bring its words up to date, open or put away. `role_tex`: a portrait to show; without one the
	## villager's own looks are drawn (art.gd portrait), as the conversation stage draws them.
	build()
	_my_id = my_id
	_content = content(snap, my_id)
	_role = str(_content["role"])
	_header.text = str(_content["header"])
	_name.text = str(_content["name"])
	_role_tag.text = str(_content["role_tag"])
	_where.text = str(_content["where"])
	_role_line.text = str(_content["role_line"])
	var hook: Dictionary = _content["hook"]
	_hook_label.text = str(hook["label"])
	_hook_text.text = str(hook["text"])
	_memory.text = str(_content["memory"]) if str(hook["kind"]) != "memory" else ""
	_memory.visible = _memory.text != ""
	_portrait.texture = role_tex
	_portrait.visible = role_tex != null
	_frame.queue_redraw()
	if not _ever:
		open()
	else:
		_relayout()


func open() -> void:
	## Shows the card, fading in. The keys are let go by whatever held them (a chat line), so Enter is the card's.
	build()
	if is_open():
		return
	_ever = true
	_state = "opening"
	_t = 0.0
	visible = true
	modulate.a = 0.0
	mouse_filter = Control.MOUSE_FILTER_STOP
	_card.mouse_filter = Control.MOUSE_FILTER_STOP
	_cta.mouse_filter = Control.MOUSE_FILTER_STOP
	if is_inside_tree() and get_viewport() != null:
		get_viewport().gui_release_focus()
	_relayout()


func dismiss() -> void:
	## Puts the card away: `dismissed` at once, the pointer and the keys back to the game at once, then the fade.
	if not is_open():
		return
	_state = "closing"
	_t = 0.0
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE  # a click on the fading card is the map's, not swallowed
	_cta.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dismissed.emit()
	if not is_inside_tree():
		_closed()


func close_now() -> void:
	## Closes immediately without emitting `dismissed` (e.g., on disconnect when showing the recap).
	if _state != "closed":
		_closed()


func is_open() -> bool:
	return _state == "opening" or _state == "open"


func content_now() -> Dictionary:
	## What the card says now (content() of the last populate()), {} before one.
	return _content.duplicate(true)


func handle_key(ev: InputEvent) -> bool:
	## A key while the card is open: Enter, Space or Esc puts it away; any other plain key is held back so the body
	## doesn't walk under the card. F-keys and Ctrl, Cmd or Alt chords pass (full screen, the UI's scale). True when
	## the key was the card's.
	if not is_open() or not ev is InputEventKey or not ev.pressed:
		return false
	if ev.ctrl_pressed or ev.meta_pressed or ev.alt_pressed or (ev.keycode >= KEY_F1 and ev.keycode <= KEY_F35):
		return false
	if not ev.echo and ev.keycode in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE, KEY_ESCAPE]:
		dismiss()
	return true


func _unhandled_input(ev: InputEvent) -> void:
	if handle_key(ev) and is_inside_tree():
		get_viewport().set_input_as_handled()


func _process(delta: float) -> void:
	if _state == "closed":
		return
	if _state == "open":  # still: lay out again only when its words changed its size (a resize calls _relayout)
		if _card.size != _card.get_combined_minimum_size():
			_relayout()
		return
	_t += delta
	if _state == "opening" and _t >= FADE_IN_S:
		_state = "open"
	elif _state == "closing" and _t >= FADE_S:
		_closed()
		return
	_relayout()


func _closed() -> void:
	_state = "closed"
	visible = false
	modulate.a = 1.0
	mouse_filter = Control.MOUSE_FILTER_IGNORE  # P0-2: put away, it takes no click (open() takes them again)
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cta.mouse_filter = Control.MOUSE_FILTER_IGNORE


func fade_alpha() -> float:
	## The card's opacity now: easing in as it opens, out as it goes.
	match _state:
		"opening":
			return Look.ease_out(_t / FADE_IN_S)
		"open":
			return 1.0
		"closing":
			return 1.0 - Look.ease_out(_t / FADE_S)
	return 0.0


func _relayout() -> void:
	## The card centred in the screen: at most CARD_W wide with 16 to spare each side, scaled down to fit a short
	## screen, easing up a little as it opens and drifting up as it goes.
	if not _built:
		return
	var view := size
	if view.x <= 1.0 or view.y <= 1.0:  # a parent with no size of its own: the screen
		view = get_viewport_rect().size if is_inside_tree() else Vector2(1280, 800)
	var w := minf(CARD_W, maxf(300.0, view.x - 32.0))
	if not is_equal_approx(_col.custom_minimum_size.x, w - 2.0 * PAD_X):
		_col.custom_minimum_size = Vector2(w - 2.0 * PAD_X, 0)
	var s := _card.get_combined_minimum_size()
	_card.size = s
	var a := fade_alpha()
	var k := minf(1.0, minf((view.x - 16.0) / maxf(1.0, s.x), (view.y - 24.0) / maxf(1.0, s.y)))
	var lift := 10.0 * (1.0 - a) if _state == "opening" else (-8.0 * (1.0 - a) if _state == "closing" else 0.0)
	_card.pivot_offset = s / 2.0
	_card.scale = Vector2(k, k) * (0.985 + 0.015 * a)
	_card.position = ((view - s) / 2.0 + Vector2(0, lift)).round()
	modulate.a = a if _state != "closed" else 1.0


# ---------------------------------------------------------------- drawing

func _draw_card() -> void:
	Look.brackets(_card, Rect2(Vector2.ZERO, _card.size), Look.DOCK_BRACKET, 9.0, 18.0, 2.0)


func _draw_portrait() -> void:
	## The portrait in a warm stone well with a pale-gold hairline (the conversation stage's 3B frame): the given
	## texture, else the villager's own looks in their trade's tunic.
	var outer := Rect2(Vector2.ZERO, _frame.size)
	if _well == null:
		_well = StyleBoxFlat.new()
		_well.bg_color = Look.PORTRAIT_BG
		_well.border_color = Look.DOCK_INK
		_well.set_border_width_all(3)
		_well.shadow_color = Color(0.03, 0.05, 0.09, 0.4)
		_well.shadow_size = 8
		_well.shadow_offset = Vector2(0, 4)
	_frame.draw_style_box(_well, outer)
	_frame.draw_rect(outer.grow(1.0), Color(Look.DOCK_BRACKET, 0.85), false, 1.5)
	if _portrait.texture == null and _my_id >= 0:
		Art.portrait(_frame, Rect2(Vector2(6, 6), Vector2(FACE, FACE)), _role, _my_id)


func _draw_cta() -> void:
	## "Step into Aorangi" in dark ink on the brass, and the arrow after it drawn as a shape.
	var fs := Look.FS + 1
	var label := CTA
	var tw := Look.width(label, fs, Look.bold())
	var aw := 16.0
	var x := (_cta.size.x - (tw + 10.0 + aw)) / 2.0
	var press := 1.0 if _cta.button_pressed or _cta.get_draw_mode() == BaseButton.DRAW_PRESSED else 0.0
	var base := (_cta.size.y + fs) / 2.0 - 3.0 + press
	Look.text(_cta, Vector2(x, base), label, fs, Look.INK, Look.bold())
	var ay := base - fs * 0.33
	var ax := x + tw + 10.0
	var nudge := 2.0 if _cta.is_hovered() else 0.0
	_cta.draw_line(Vector2(ax + nudge, ay), Vector2(ax + aw + nudge, ay), Look.INK, 2.0, true)
	_cta.draw_polyline(PackedVector2Array([Vector2(ax + aw - 5.0 + nudge, ay - 5.0), Vector2(ax + aw + nudge, ay),
			Vector2(ax + aw - 5.0 + nudge, ay + 5.0)]), Look.INK, 2.0, true)


func _label(fs: int, col: Color, font: Font = null, wrap := false) -> Label:
	var l := Label.new()
	_quiet(l)
	l.add_theme_font_size_override("font_size", fs)
	l.add_theme_color_override("font_color", col)
	if font != null:
		l.add_theme_font_override("font", font)
	if wrap:
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return l


static func _quiet(c: Control) -> void:
	## Never takes the keys (Enter is the card's, then the chat's; WASD your feet's), and lets the pointer through.
	c.focus_mode = Control.FOCUS_NONE
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE


static func _caps_font() -> FontVariation:
	## Letter-spaced bold capitals for the day, the trade and the hook's label.
	if _caps == null:
		_caps = FontVariation.new()
		_caps.base_font = ThemeDB.fallback_font
		_caps.variation_embolden = 0.6
		_caps.spacing_glyph = 2
	return _caps
