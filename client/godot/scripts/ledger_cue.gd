# P2 words-only ledger cues: quiet, plate-less confirmations when a line or act creates, updates or settles a
# promise or gift on the ledger. Reads the engine's own contract, deal and receipt events (`contract`, `kept`,
# `breach`, `mended`, `missed`, `deal`, and give/settle/ask receipts — including Engine 98 typed-act receipts,
# which arrive as the body's own `agree`, `decline`, `give_food`, `give_coin` and `settle` receipts), and the village
# chest's own two (Aorangi Wave B, 03-client-ux-spec.md §2.2): the midnight `tithe` the body paid in, neutral, and the
# `alms` the chest paid toward its food, good. A line of yours that held nothing (`unheld`, Wave E C-E1) is never a cue
# or a sound here: it is honesty, not a debt or a breach (nothing was booked, moved or broken); the conversation stage
# tags the line itself (convo_stage.unheld_cues).
# Pure functions so tests/test_ledger_cue.gd runs headless with no server.
extends RefCounted

const Look := preload("res://scripts/game_look.gd")
const Offer := preload("res://scripts/offer_box.gd")
const Promises := preload("res://scripts/promise_list.gd")
const Words := preload("res://scripts/inhabit_ui.gd")

const LIFE_S := 4.2        # how long a ledger cue lingers before fading away
const FADE_IN_S := 0.18
const FADE_OUT_S := 1.2
const MAX_LEN := 72        # one quiet line at a glance
const LEDGER_RECEIPTS := ["give_food", "give_coin", "hand", "agree", "decline", "settle"]
const REFUSED_GIVE_WHY := ["no food to give", "no coin to give", "nothing to give"]
const ASK_SETTLE_ACTS := ["ask_food", "ask_kin", "buy_from", "trade"]
const NOT_LEDGER := ["unheld"]  # what passes between you that the ledger never cues: a line that held nothing


static func from_events(evs: Array, me_id: int, names: Dictionary, kinds: Dictionary = {}, per_day: int = 144) -> Array:
	## Quiet ledger confirmations for a batch of fresh events involving `me_id`: [{text, tone, who}].
	## `tone`: "promise" (created/moved), "good" (kept/mended/gift/agreed), "bad" (broken/refused give), "muted" (declined).
	## Suppresses a redundant `settle` receipt when a `kept` or `mended` event for the same pair is in the same batch,
	## and reports a failed ask-settlement instead of "Agreed" if `_settle_ask` failed in the same batch.
	var settled_with := {}
	var failed_agree := {}  # agree receipt id or asker id -> failure reason
	for e in evs:
		if not (e is Dictionary):
			continue
		var kind := str(e.get("kind", ""))
		if kind in ["kept", "mended"] and _involves(e, me_id):
			var other := _other(e, me_id)
			if other >= 0:
				settled_with[other] = true
		elif kind == "receipt":
			var d = e.get("data", {})
			if d is Dictionary and not d.get("ok", false) and str(d.get("action", "")) in ASK_SETTLE_ACTS:
				var actor := int(e["actor"]) if e.get("actor") != null else -1
				var why := str(d.get("why", ""))
				if actor >= 0 and actor != me_id and why != "":
					var to_me := typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(d["to"]) == me_id
					var parents = e.get("parents", [])
					if to_me or (parents is Array and not parents.is_empty()):
						failed_agree[actor] = why
						if parents is Array:
							for pid in parents:
								failed_agree["id:%d" % int(pid)] = why
	var out := []
	var seen_text := {}
	for e in evs:
		if not (e is Dictionary):
			continue
		var cue := from_event(e, me_id, names, kinds, per_day, settled_with, failed_agree)
		if cue.is_empty():
			continue
		var key := "%s|%s" % [str(cue["tone"]), str(cue["text"])]
		if not seen_text.has(key):
			seen_text[key] = true
			out.append(cue)
	return out


static func from_event(e: Dictionary, me_id: int, names: Dictionary, kinds: Dictionary = {}, per_day: int = 144,
		settled_with: Dictionary = {}, failed_agree: Dictionary = {}) -> Dictionary:
	## One quiet confirmation {text, tone, who} for a single event involving `me_id`, or {} if not a ledger cue.
	if me_id < 0 or not (e is Dictionary):
		return {}
	var d = e.get("data", {})
	if not (d is Dictionary):
		d = {}
	var kind := str(e.get("kind", ""))
	if kind in NOT_LEDGER:
		return {}  # honesty, not a debt: nothing was booked, moved or broken
	var tick := int(e.get("tick", 0))
	var actor := int(e["actor"]) if e.get("actor") != null else -1
	var mine := actor == me_id
	match kind:
		"tithe":  # the midnight tithe off your purse (actor: who paid)
			var coin := int(d.get("coin", 0)) if typeof(d.get("coin")) in [TYPE_INT, TYPE_FLOAT] else 0
			if not mine or coin <= 0:
				return {}
			return _cue("Paid %d coin to the village chest" % coin, "muted", -1)
		"alms":  # the chest's coin toward a meal you couldn't pay for whole (actor: who it fed)
			var coin := int(d.get("coin", 0)) if typeof(d.get("coin")) in [TYPE_INT, TYPE_FLOAT] else 0
			if not mine or coin <= 0:
				return {}
			return _cue("The chest paid %d coin toward your food" % coin, "good", -1)
		"contract":
			var parties = d.get("parties", [])
			if not (parties is Array and parties.any(func(p): return int(p) == me_id)):
				return {}
			var other := _other(e, me_id)
			var clause := _first_open_clause(d.get("clauses", []), me_id)
			if clause.is_empty():
				return _cue("Promise recorded · with %s" % _first(names, other), "promise", other)
			var by := int(clause.get("by", -1))
			var to := int(clause.get("to", -1))
			var who_id := to if by == me_id else by
			var who := _first(names, who_id)
			var what := _clause_goods(clause)
			var lead := ("Promise recorded · you owe %s %s" % [who, what]) if by == me_id else ("Promise recorded · %s owes you %s" % [who, what])
			var due := _due_short(clause, tick, per_day)
			var full := lead + (" " + due if due != "" and (lead + " " + due).length() <= MAX_LEN else "")
			return _cue(full, "promise", who_id)
		"missed":
			if not _involves(e, me_id):
				return {}
			var other := _other(e, me_id)
			var when := Promises.when(d.get("due"), tick)
			if mine and str(d.get("why", "")) == "alone" and d.get("come", 0) != 1:
				# plans-2b: you stood at the place with the goods and they didn't come: owed, not moved (inhabit_ui.missed_line)
				return _cue("Waited for %s · owed when you next meet" % _first(names, other), "promise", other)
			var text := ("Promise with %s moved · %s" % [_first(names, other), when]) if other >= 0 else ("Promise moved · %s" % when)
			return _cue(text, "promise", other)
		"kept":
			if not _involves(e, me_id):
				return {}
			var other := _other(e, me_id)
			var who := _first(names, other)
			var gives = d.get("gives")
			var goods := _goods(gives)
			if goods == "":
				var line := ("Promise kept · met %s" % who) if (mine or d.get("place") != null) else ("Promise kept · %s came" % who)
				return _cue(line, "good", other)
			var line := ("Promise kept · handed %s %s" % [who, goods]) if mine else ("Promise kept · %s handed you %s" % [who, goods])
			return _cue(line, "good", other)
		"mended":
			if not _involves(e, me_id):
				return {}
			var other := _other(e, me_id)
			var who := _first(names, other)
			var goods := _goods(d.get("gives"))
			if goods == "":
				return _cue("Word made good · with %s" % who, "good", other)
			var line := ("Word made good · handed %s %s" % [who, goods]) if mine else ("Word made good · %s handed you %s" % [who, goods])
			return _cue(line, "good", other)
		"breach":
			if not _involves(e, me_id):
				return {}
			var other := _other(e, me_id)
			var who := _first(names, other)
			var owed := _goods(d.get("owed"))
			if owed == "":
				var line := ("Promise broken · missed %s" % who) if mine else ("Promise broken · %s never came" % who)
				return _cue(line, "bad", other)
			var line := ("Promise broken · %s owed to %s" % [owed, who]) if mine else ("Promise broken · %s broke their word" % who)
			return _cue(line, "bad", other)
		"deal":
			if not d.get("ok", false):
				return {}
			var from_id := int(d["from"]) if typeof(d.get("from")) in [TYPE_INT, TYPE_FLOAT] else -1
			var to_id := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
			if from_id != me_id and to_id != me_id:
				return {}
			var other := to_id if from_id == me_id else from_id
			var who := _first(names, other)
			if str(d.get("move", "")) == "offer":
				var g: Dictionary = d.get("gives", {}) if d.get("gives") is Dictionary else {}
				var w: Dictionary = d.get("gets", {}) if d.get("gets") is Dictionary else {}
				if Offer.empty(g) and Offer.empty(w):
					return {}  # bare promise: contract event carries the cue
				var g_words := Offer.words(g, kinds)
				var w_words := Offer.words(w, kinds)
				if Offer.empty(w):
					return _cue(("Gave %s %s" % [who, g_words]) if from_id == me_id else ("%s gave you %s" % [who, g_words]), "good", other)
				if Offer.empty(g):
					return _cue(("%s gave you %s" % [who, w_words]) if from_id == me_id else ("Gave %s %s" % [who, w_words]), "good", other)
				return _cue("Traded with %s · %s for %s" % [who, g_words if from_id == me_id else w_words,
						w_words if from_id == me_id else g_words], "good", other)
			var buy := str(d.get("move", "")) == "wants_to_buy_food"
			var n := maxi(1, int(d.get("food", 1)))
			if buy:
				var coin := int(d.get("coin", 0))
				return _cue(("Bought %d food from %s · %d coin" % [n, who, coin]) if to_id == me_id
						else ("Sold %d food to %s · %d coin" % [n, who, coin]), "good", other)
			return _cue(("%s gave you %d food" % [who, n]) if to_id == me_id else ("Gave %s %d food" % [who, n]), "good", other)
		"receipt":
			var act := str(d.get("action", ""))
			if not (act in LEDGER_RECEIPTS):
				return {}
			var to_id := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
			var to_me := to_id == me_id
			if not mine and not to_me:
				return {}
			var other := to_id if mine else actor
			var who := _first(names, other)
			var why := str(d.get("why", ""))
			if not d.get("ok", false):
				if mine and act in ["give_food", "give_coin", "settle"] and why in REFUSED_GIVE_WHY:
					return _cue("Nothing moved · %s" % why, "bad", other)
				return {}
			match act:
				"give_food":
					if why != "gave":
						return {}
					if mine:
						return _cue("Gave %s %d food" % [who, maxi(1, int(d.get("food", 1)))], "good", other)
					return _cue(("%s gave you %d food" % [who, int(d["food"])]) if d.has("food")
							else ("%s gave you food" % who), "good", other)
				"give_coin":
					if why != "gave":
						return {}
					if mine:
						return _cue("Gave %s %d coin" % [who, maxi(1, int(d.get("coin", 1)))], "good", other)
					return _cue(("%s gave you %d coin" % [who, int(d["coin"])]) if d.has("coin")
							else ("%s gave you coin" % who), "good", other)
				"hand":
					if why != "handed":
						return {}
					var thing_kind := str(d.get("kind", ""))
					if thing_kind == "" and d.get("thing") != null:
						thing_kind = str(kinds.get(int(d["thing"]), ""))
					var item := _thing_label(thing_kind)
					return _cue(("Handed %s %s" % [who, item]) if mine else ("%s handed you %s" % [who, item]), "good", other)
				"agree":
					if mine and why == "said yes":
						var fail_why := str(failed_agree.get("id:%d" % int(e.get("id", -1)), failed_agree.get(other, "")))
						if fail_why != "":
							return _cue("Nothing moved · %s" % fail_why, "bad", other)
						return _cue("Agreed · %s's ask" % who, "good", other)
				"decline":
					if mine and why == "said no":
						return _cue("Declined · %s's ask" % who, "muted", other)
				"settle":
					if mine and why in ["settled", "made good"] and not settled_with.has(other):
						return _cue("Settled with %s" % who, "good", other)
	return {}


static func convo_receipt_line(e: Dictionary, me_id: int, names: Dictionary, kinds: Dictionary = {},
		failed_agree: Dictionary = {}) -> String:
	## Quiet ledger note for the conversation stage thread on give/ask-answer/settle receipts (which `filter_events`
	## leaves out), or "" when not a ledger receipt. Keeps `inhabit_ui.describe` untouched for panel tests.
	if str(e.get("kind", "")) != "receipt":
		return ""
	var cue := from_event(e, me_id, names, kinds, 144, {}, failed_agree)
	return str(cue.get("text", ""))


static func tone_color(tone: String) -> Color:
	## Subtle, readable tint for the plate-less ledger cue over grass, cobbles and night.
	match tone:
		"good":
			return Look.GOOD
		"promise":
			return Color(0.68, 0.86, 1.0)
		"bad":
			return Look.BAD
	return Look.MUTED


static func cue_pos(size: Vector2, hints_rect: Rect2, convo_rect: Rect2, hud_bottom: float = 0.0,
		unprompted_up: bool = false) -> Dictionary:
	## Where the quiet plate-less ledger confirmation sits: above an open bottom-docked conversation stage (clear of
	## the 40px portrait popup, and shifted one line above an active unprompted-speech whisper), or above the
	## bottom-left keys plate when the stage is closed.
	var step := float(Look.FS + 8)
	if convo_rect.size.x > 0.0:
		var above_portrait := convo_rect.position.y - 56.0 - (step if unprompted_up else 0.0)
		if above_portrait >= hud_bottom + Look.FS + 28.0:
			var x := maxf(16.0, convo_rect.position.x)
			return {"pos": Vector2(x, above_portrait), "room": maxf(40.0, size.x - x - 16.0)}
		var pad_x := 18.0 if size.x < 720.0 else 34.0
		var left_w := 104.0 if size.x < 720.0 else 132.0
		var rx := minf(size.x - 56.0, convo_rect.position.x + pad_x + left_w + 16.0)
		var ry := maxf(Look.FS + 8.0, convo_rect.position.y - 12.0 - (step if unprompted_up else 0.0))
		return {"pos": Vector2(rx, ry), "room": maxf(40.0, size.x - rx - 16.0)}
	var x := 16.0
	var base_y := hints_rect.position.y - 10.0 if hints_rect.size.x > 0.0 else size.y - 50.0
	var y := maxf(hud_bottom + Look.FS + 16.0, base_y - (step if unprompted_up else 0.0))
	return {"pos": Vector2(x, y), "room": maxf(40.0, size.x - 32.0)}


static func sound_for(evs: Array, me_id: int) -> String:
	## Subtle tactile SFX for ledger events not already sounded by contract/kept/breach or food/coin inventory diffs
	## (e.g., missed promise moved, thing handed, typed yes/no, or refused typed gift). "" for none.
	for e in evs:
		if not (e is Dictionary):
			continue
		var kind := str(e.get("kind", ""))
		var d = e.get("data", {})
		if not (d is Dictionary) or kind in NOT_LEDGER:
			continue
		if kind == "missed" and _involves(e, me_id):
			return "promise"
		if kind == "receipt":
			var actor := int(e["actor"]) if e.get("actor") != null else -1
			var mine := actor == me_id
			var act := str(d.get("action", ""))
			var why := str(d.get("why", ""))
			if not d.get("ok", false) and mine and act in ["give_food", "give_coin", "settle"] and why in REFUSED_GIVE_WHY:
				return "broken"
			if d.get("ok", false):
				if act == "hand" and why == "handed" and (mine or (typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(d["to"]) == me_id)):
					return "click"
				if mine and ((act == "agree" and why == "said yes") or (act == "decline" and why == "said no")):
					return "click"
	return ""


static func alpha_at(age: float) -> float:
	## Smooth fade in and out over LIFE_S seconds; 0 outside.
	if age < 0.0 or age >= LIFE_S:
		return 0.0
	return clampf((LIFE_S - age) / FADE_OUT_S, 0.0, 1.0) * Look.ease_out(age / FADE_IN_S)


# ---------------------------------------------------------------- helpers

static func _cue(text: String, tone: String, who: int) -> Dictionary:
	return {"text": _fit(text, MAX_LEN), "tone": tone, "who": who}


static func _involves(e: Dictionary, me_id: int) -> bool:
	if e.get("actor") != null and int(e["actor"]) == me_id:
		return true
	var d = e.get("data", {})
	if d is Dictionary:
		for k in ["to", "from", "with"]:
			if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and int(d[k]) == me_id:
				return true
		var parties = d.get("parties", [])
		if parties is Array and parties.any(func(p): return int(p) == me_id):
			return true
	return false


static func _other(e: Dictionary, me_id: int) -> int:
	var actor := int(e["actor"]) if e.get("actor") != null else -1
	if actor >= 0 and actor != me_id:
		return actor
	var d = e.get("data", {})
	if d is Dictionary:
		for k in ["to", "with", "from"]:
			if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and int(d[k]) != me_id:
				return int(d[k])
		var parties = d.get("parties", [])
		if parties is Array:
			for p in parties:
				if int(p) != me_id:
					return int(p)
	return -1


static func _first_open_clause(clauses, me_id: int) -> Dictionary:
	if not (clauses is Array):
		return {}
	for c in clauses:
		if c is Dictionary and str(c.get("state", "open")) == "open" \
				and (int(c.get("by", -1)) == me_id or int(c.get("to", -1)) == me_id):
			return c
	return {}


static func _clause_goods(c: Dictionary) -> String:
	if str(c.get("kind", "hand")) == "come":
		return "a visit"
	var g := _goods(c.get("what", {}))
	return g if g != "" else "something"


static func _goods(what) -> String:
	if not (what is Dictionary):
		return ""
	var parts := []
	var keys: Array = what.keys().filter(func(k): return not str(k) in ["food", "coin"])
	keys.sort()
	for k in ["food", "coin"] + keys:
		if int(what.get(k, 0)) > 0:
			parts.append("%d %s" % [int(what[k]), str(k)])
	if parts.is_empty():
		return ""
	if parts.size() == 1:
		return parts[0]
	return "%s and %s" % [", ".join(parts.slice(0, parts.size() - 1)), parts[-1]]


static func _due_short(c: Dictionary, tick: int, per_day: int) -> String:
	var due = c.get("due")
	if due == null:
		return ""
	var mins := (int(due) % maxi(1, per_day)) * 1440 / maxi(1, per_day)
	var at := "noon" if mins == 720 else ("dusk" if mins == 1080 else "%02d:%02d" % [mins / 60, mins % 60])
	var days := int(due) / maxi(1, per_day) - tick / maxi(1, per_day)
	if days == 1:
		return "by %s tomorrow" % at
	if days > 1:
		return "by %s on Day %d" % [at, int(due) / maxi(1, per_day) + 1]
	return "by %s" % at


static func _thing_label(kind: String) -> String:
	if kind == "":
		return "it"
	if Words.THING_GIFT.has(kind):
		return str(Words.THING_GIFT[kind])
	return ("an " if kind.left(1).to_lower() in ["a", "e", "i", "o", "u"] else "a ") + kind


static func _first(names: Dictionary, id: int) -> String:
	var full := str(names.get(id, "")).strip_edges()
	return full.split(" ")[0] if full != "" else "someone"


static func _fit(s: String, n: int) -> String:
	return s if s.length() <= n else s.substr(0, n - 1) + "…"
