# Opening exposition and warming-up first-quest rules (client-only, pure functions over welcome, view and events).
# Frames Aorangi in a short, skippable arrival beat grounded strictly in what this body knows right now (no
# fabricated lore, no omniscient tracking, no #id leaks), and defines which authoritative ledger events complete
# the quiet-morning warm-up quest once the player has greeted a neighbour and taken one real village act.
extends RefCounted

const Words := preload("res://scripts/inhabit_ui.gd")
const Card := preload("res://scripts/onboard_card.gd")

const GAME_TITLE := "AORANGI"
const PREMISE := "Everyone here keeps their own day, their own word, and their own memory. Words propose — the ledger holds what's real."
const MAX_LINE := 160
const EXTRA_OFF := ["convo", "stall"]  # dev/screenshot launches that frame another screen immediately
const COMPLETED_RECEIPT_WHY := ["gave", "handed", "bought", "bought good", "sold", "settled", "made good"]


static func enabled(args: Dictionary, web: bool, game: bool) -> bool:
	## On in a browser's clean view; on the desktop only with --brief 1 or --intro 1.
	## Off for --intro 0, --brief 0, outside clean view, or any screenshot/dev launch.
	if not game:
		return false
	for k in Card.OFF + EXTRA_OFF:
		if args.has(k):
			return false
	if args.has("intro"):
		return str(args["intro"]) != "0"
	if args.has("brief"):
		return str(args["brief"]) != "0"
	return web


static func exposition(me: Dictionary, family: Array, v: Dictionary, per_day: int,
		thread: Dictionary = {}, words_only: bool = false, typed_answers: bool = false, typed_hands: bool = false) -> Dictionary:
	## Short, body-grounded arrival exposition: {title, subtitle, premise, body_lines, hook_label, hook_line,
	## quest_steps, controls, button}. Every string is ASCII + FONT_HAS drawable and free of #id tags.
	var me_id := int(me.get("id", -1))
	var me_name := str(me.get("name", "Villager")).strip_edges()
	if me_name == "":
		me_name = "Villager"
	var role := str(me.get("role", "villager")).strip_edges()
	if role == "":
		role = "villager"
	var pd := maxi(1, per_day)
	var tick := int(v.get("tick", 0))
	var day_num := tick / pd + 1
	var mins := (tick % pd) * 1440 / pd
	var tod := "Morning" if mins < 720 else ("Afternoon" if mins < 1080 else "Evening")
	var subtitle := "Day %d · %s" % [day_num, tod]

	# 1. Where and who you wake as
	var where: String
	if v.get("asleep", false):
		where = "asleep at %s" % Words.place(v.get("place"), me)
	elif v.get("place") == null and v.get("route") is Dictionary:
		where = "on the road to %s" % Words.place(v["route"].get("to"), me)
	elif v.get("place") == null:
		where = "out on the paths"
	else:
		where = "at %s" % Words.place(v.get("place"), me)
	var body_lines := [_fit("You wake as %s, %s %s, %s." % [me_name, _article(role), role, where])]

	# 2. Household and who is awake nearby
	var fam := []
	for raw_f in family:
		if raw_f is Dictionary and int(raw_f.get("id", -2)) != me_id:
			var fn := _first_name(str(raw_f.get("name", "")))
			if fn != "":
				fam.append(fn)
	var awake := []
	for raw_p in v.get("present", []):
		if raw_p is Dictionary and not raw_p.get("asleep", false) and int(raw_p.get("id", -2)) != me_id:
			var pn := _first_name(str(raw_p.get("name", "")))
			if pn != "":
				awake.append(pn)
	var company_parts := []
	if fam.is_empty():
		company_parts.append("You keep your own hearth.")
	elif fam.size() <= 3:
		company_parts.append("Your household: %s." % _join_list(fam))
	else:
		company_parts.append("Your household: %s and %d more." % [", ".join(fam.slice(0, 3)), fam.size() - 3])
	if awake.size() == 1:
		company_parts.append("%s is awake nearby." % awake[0])
	elif awake.size() == 2:
		company_parts.append("%s and %s are awake nearby." % [awake[0], awake[1]])
	elif awake.size() > 2:
		company_parts.append("%s, %s and %d more are awake nearby." % [awake[0], awake[1], awake.size() - 2])
	body_lines.append(_fit(" ".join(company_parts)))

	# 3. What you carry
	var food := int(v.get("food", 0))
	var coin := int(v.get("coin", 0))
	var price := int(v.get("food_price", 0))
	var hold := "You carry %d food and %d coin." % [food, coin]
	if price > 0:
		hold += " Food is %d coin at the market." % price
	body_lines.append(_fit(hold))

	# 4. Opening hook: real ledger stake first, else the warming-up 3-beat first quest
	var hook_label := ""
	var hook_line := ""
	var quest_steps := []
	var th_kind := str(thread.get("kind", ""))
	if th_kind != "" and th_kind != "quiet_morning" and not bool(thread.get("done", false)):
		hook_label = "Already in motion"
		var head := _clean(str(thread.get("headline", "")))
		var beat := _clean(str(thread.get("beat_text", "")))
		hook_line = _fit("%s — %s." % [head, beat] if (head != "" and beat != "") else (head if head != "" else beat))
	else:
		hook_label = "First %s" % tod.to_lower()
		hook_line = "The village moves at its own pace. Three small steps to find your footing:"
		var greet_step := ("Greet %s nearby" % awake[0]) if not awake.is_empty() else "Greet a neighbour in the plaza"
		var act_step := "Visit the market, or share a gift or promise" if (words_only and typed_hands) \
				else "Visit the market — trade, buy, give, or work"
		quest_steps = [
			_fit(greet_step),
			_fit(act_step),
			"Settle into the rhythm of Aorangi",
		]

	# 5. Concise controls line matching this world's rules
	var controls: String
	if v.get("asleep", false):
		controls = "You'll wake on your own. Press H anytime to review what you know."
	elif words_only and (typed_answers or typed_hands):
		controls = "WASD or click to walk · Enter to speak freely (yes, no, or a gift) · H for details"
	elif typed_answers or typed_hands:
		controls = "WASD or click to walk · Enter to speak freely · E to act · H for details"
	else:
		controls = "WASD or click to walk · Enter to speak · E to trade or use · H for details"

	return {
		"title": GAME_TITLE,
		"subtitle": subtitle,
		"premise": PREMISE,
		"body_lines": body_lines,
		"hook_label": hook_label,
		"hook_line": hook_line,
		"quest_steps": quest_steps,
		"controls": _fit(controls),
		"button": "Step into Aorangi",
	}


static func is_first_quest_act(e: Dictionary, me_id: int) -> bool:
	## True when `e` is an authoritative, completed village act by or involving `me_id` that settles the
	## warming-up first quest (a completed deal, gift, purchase, sale, promise, craft/work, or settlement).
	## Never counts a "started" or refused receipt, nor small talk alone.
	if me_id < 0 or not (e is Dictionary):
		return false
	var kind := str(e.get("kind", ""))
	var d: Dictionary = e.get("data", {}) if e.get("data") is Dictionary else {}
	var actor := int(e["actor"]) if e.get("actor") != null else -1
	var mine := actor == me_id
	match kind:
		"deal":
			if not d.get("ok", false):
				return false
			var from_id := int(d["from"]) if typeof(d.get("from")) in [TYPE_INT, TYPE_FLOAT] else -1
			var to_id := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
			return mine or from_id == me_id or to_id == me_id
		"contract":
			var parties = d.get("parties", [])
			return parties is Array and parties.any(func(p): return int(p) == me_id)
		"kept", "mended":
			return mine
		"made", "sell_good", "produce":
			return mine
		"receipt":
			return mine and bool(d.get("ok", false)) and str(d.get("why", "")) in COMPLETED_RECEIPT_WHY
	return false


static func _article(word: String) -> String:
	return "an" if word.left(1).to_lower() in ["a", "e", "i", "o", "u"] else "a"


static func _first_name(full: String) -> String:
	var s := _clean(full)
	return s.split(" ")[0] if s != "" else ""


static func _join_list(items: Array) -> String:
	if items.size() <= 1:
		return str(items[0]) if not items.is_empty() else ""
	if items.size() == 2:
		return "%s and %s" % [items[0], items[1]]
	return "%s and %s" % [", ".join(items.slice(0, items.size() - 1)), items[-1]]


static func _clean(text: String) -> String:
	return Card._no_ids(text).strip_edges()


static func _fit(s: String) -> String:
	return s if s.length() <= MAX_LINE else s.substr(0, MAX_LINE - 1) + "…"
