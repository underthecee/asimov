# The clean view's arrival card (Lane 2 Slice B): what the body knows the moment the player arrives, in a few
# plain lines over the map's top right, as that villager would know it: who you are, then up to three things
# waiting on you (an ask, a word broken, a promise open, a fire today, what is on your mind) or, with none, who is
# awake beside you; then the hour and where you stand, who is awake here, your family, what you carry, how to
# begin, and the keys that work now. It opens once the welcome's backlog is in (ctl_inhabitant._catch_up), so what
# waits on you is on it from the first look. Pure functions over
# the view and the events the client has seen, so tests/test_onboard_card.gd runs headless; ctl_inhabitant.gd
# holds whether it shows, map_view.gd draws it. It follows promises on its own walk over the events, not
# promise_list.gd's book.
extends RefCounted

const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Promises := preload("res://scripts/promise_list.gd")
const Game := preload("res://scripts/game_rules.gd")

const MAX_LEN := 160    # a line's most letters: the card is read at a glance
const WARM_MAX := 3     # the most lines of what waits on you
const OCCASION_MAX := 120
const OFF := ["screenshot", "deal", "panels", "say", "trade"]  # a dev or test launch keeps its frame as it was
const BEGIN := "Walk up to anyone and press Enter to say anything, in your own words."


static func enabled(args: Dictionary, web: bool, game: bool) -> bool:
	## On in a browser's clean view; on the desktop only with --brief 1. ?brief=0 or --brief 0 turns it off, and a
	## launch that saves a frame, opens a deal or the panels, or says or trades once never shows it.
	if not game:
		return false
	for k in OFF:
		if args.has(k):
			return false
	if args.has("brief"):
		return str(args["brief"]) != "0"
	return web


static func stakes(events: Array, me_id: int, my_family: int = -1) -> Dictionary:
	## What stands between this body and others, from the events: the promises open each way, the words broken
	## each way and not made good (whom), and the ticks of fires (all, and this family's).
	var clauses := {}   # contract event id -> {clause index -> {by, to, kind, what, due, state}}
	var breaches := {}  # breach event id -> {by, to, mended}
	var fire_mine := []
	var fire_any := []
	for e in events:
		var d: Dictionary = e.get("data", {}) if e.get("data") is Dictionary else {}
		match str(e.get("kind", "")):
			"contract":
				var cs = d.get("clauses", [])
				if not cs is Array:
					continue
				for i in cs.size():
					var c: Dictionary = cs[i]
					if int(c.get("by", -1)) == me_id or int(c.get("to", -1)) == me_id:
						if not clauses.has(int(e.get("id", -1))):
							clauses[int(e.get("id", -1))] = {}
						clauses[int(e.get("id", -1))][i] = {"by": int(c.get("by", -1)), "to": int(c.get("to", -1)),
								"kind": str(c.get("kind", "hand")), "what": c.get("what", {}), "due": c.get("due"),
								"state": str(c.get("state", "open"))}
			"kept", "breach", "missed":
				var c = clauses.get(int(d.get("contract", -1)), {}).get(int(d.get("clause", -1)))
				var kind := str(e.get("kind", ""))
				if c != null:
					if kind == "kept":
						c["state"] = "done"
					elif kind == "breach":
						c["state"] = "broken"
					else:
						c["due"] = d.get("due")
				if kind == "breach":
					var by := int(c["by"]) if c != null else (int(e["actor"]) if e.get("actor") != null else -1)
					var to := int(c["to"]) if c != null else int(d.get("to", -1))
					if by == me_id or to == me_id:
						breaches[int(e.get("id", -1))] = {"by": by, "to": to, "mended": false}
			"mended":
				if d.get("breach") != null and breaches.has(int(d["breach"])):
					breaches[int(d["breach"])]["mended"] = true
			"fire":
				fire_any.append(int(e.get("tick", 0)))
				if my_family >= 0 and int(d.get("family", -2)) == my_family:
					fire_mine.append(int(e.get("tick", 0)))
	var out := {"owe": [], "owed": [], "broke_to": [], "broken_by": [], "fire_mine": fire_mine, "fire_any": fire_any}
	for cid in clauses:
		for i in clauses[cid]:
			var c: Dictionary = clauses[cid][i]
			if c["state"] != "open":
				continue
			if c["by"] == me_id:
				out["owe"].append(c)
			elif c["to"] == me_id:
				out["owed"].append(c)
	for bid in breaches:
		var b: Dictionary = breaches[bid]
		if b["mended"]:
			continue
		if b["by"] == me_id and not out["broke_to"].has(b["to"]):
			out["broke_to"].append(b["to"])
		elif b["to"] == me_id and not out["broken_by"].has(b["by"]):
			out["broken_by"].append(b["by"])
	return out


static func lines(me: Dictionary, family: Array, v: Dictionary, events: Array, names: Dictionary, per_day: int,
		near_name := "") -> Array:
	## The card's lines, top to bottom: [text, colour, bold]. Who you are, then what is alive for you right now
	## (what waits on you, else whoever is awake beside you), then where and with whom, your family, what you
	## carry, and how to begin. `near_name` is whom Enter would talk to now (the hello names them, so the card and
	## the key agree); else the first awake here. Each is a sentence of its own, never empty, at most MAX_LEN letters; the colours
	## read on a plate over the brightest map.
	var out := []
	var me_id := int(me.get("id", -1))
	var role := str(me.get("role", "villager"))
	out.append([_fit("You are %s, %s %s." % [me.get("name", "Villager"), "an" if role.left(1).to_lower() in ["a", "e", "i", "o", "u"] else "a", role]),
			Look.TEXT, true])
	var awake := []
	for p in v.get("present", []):
		if p is Dictionary and not p.get("asleep", false):
			awake.append(str(p.get("name", "someone")))
	var tick := int(v.get("tick", 0))
	var waiting := _waiting(v, events, names, me_id, int(me.get("family", -1)), tick, per_day).slice(0, WARM_MAX)
	for w in waiting:
		out.append([_fit(w), Look.WARM, false])
	if waiting.is_empty() and not awake.is_empty() and not v.get("asleep", false):
		var hi := near_name if near_name != "" else str(awake[0])
		out.append([_fit("%s is right here. Say hello." % hi), Look.WARM, false])
	var clk := Words.clock(tick, per_day)
	var where: String
	if v.get("asleep", false):
		where = "%s. You are asleep at %s; you'll wake on your own." % [clk, Words.place(v.get("place"), me)]
	elif v.get("place") == null and v.get("route") is Dictionary:
		where = "%s. You are walking to %s." % [clk, Words.place(v["route"].get("to"), me)]
	elif v.get("place") == null:
		where = "%s. You are walking outside." % clk
	else:
		where = "%s. You are at %s." % [clk, Words.place(v.get("place"), me)]
	out.append([_fit(where), Look.TEXT, false])
	var n := awake.size()
	var here := "Nobody is awake here with you."
	if n == 1:
		here = "1 person here: %s." % awake[0]
	elif n > 3:
		here = "%d people here: %s and %d more." % [n, ", ".join(awake.slice(0, 3)), n - 3]
	elif n > 1:
		here = "%d people here: %s." % [n, ", ".join(awake)]
	out.append([_fit(here), Look.TEXT, false])
	var fam := []
	for f in family:
		if f is Dictionary and int(f.get("id", -2)) != me_id:
			fam.append(str(f.get("name", "someone")))
	var fam_line := "You live alone."
	if fam.size() > 4:
		fam_line = "Your family: %s and %d more." % [", ".join(fam.slice(0, 4)), fam.size() - 4]
	elif not fam.is_empty():
		fam_line = "Your family: %s." % ", ".join(fam)
	out.append([_fit(fam_line), Look.TEXT, false])
	out.append([_fit("You carry %d food and %d coin. Food sells for %d coin." % [int(v.get("food", 0)), int(v.get("coin", 0)),
			int(v.get("food_price", 0))]), Look.TEXT, false])
	if v.get("asleep", false):
		out.append(["The keys work once you wake.", Look.MUTED, false])
	else:
		out.append([BEGIN, Look.MUTED, false])
	return out


static func cues(v: Dictionary, near_name: String, words_only := false, typed_acts := false) -> Array:
	## The keys under the card: [key, what it does]. Asleep, only H works.
	if v.get("asleep", false):
		return [["H", "hide · bring back"]]
	var enter := ("talk to " + near_name) if near_name != "" else ("talk · give · answer" if typed_acts else "talk")
	var e_act := "use · work" if words_only else "deal · give · work"
	return [["WASD", "walk"], ["Enter", enter], ["E", e_act], ["H", "hide · bring back"]]


static func _waiting(v: Dictionary, events: Array, names: Dictionary, me_id: int, my_family: int, tick: int, per_day: int) -> Array:
	## What waits on you, most pressing first: an ask, words broken, promises open, a fire today, what is on your mind.
	var out := []
	var ap := Game.ask_prompt(v)
	if not ap.is_empty():
		out.append(str(ap["line"]) + " Y gives, N doesn't.")
	var st := stakes(events, me_id, my_family)
	for tid in st["broke_to"]:
		out.append("You broke your word to %s." % _name(names, tid))
	for bid in st["broken_by"]:
		out.append("%s broke their word to you." % _name(names, bid))
	for c in st["owe"]:
		if c["kind"] == "come":
			out.append("You promised to visit %s %s." % [_name(names, c["to"]), Promises.when(c["due"], tick)])
		else:
			out.append("You owe %s %s %s." % [_name(names, c["to"]), _goods(c["what"]), Promises.when(c["due"], tick)])
	for c in st["owed"]:
		if c["kind"] == "come":
			out.append("%s promised to visit you %s." % [_name(names, c["by"]), Promises.when(c["due"], tick)])
		else:
			out.append("%s owes you %s %s." % [_name(names, c["by"]), _goods(c["what"]), Promises.when(c["due"], tick)])
	var today := tick / per_day
	if st["fire_mine"].any(func(t): return int(t) / per_day == today):
		out.append("A fire burned your family's food today.")
	elif st["fire_any"].any(func(t): return int(t) / per_day == today):
		out.append("There was a fire in the village today.")
	var occ = v.get("occasion")
	if occ is Dictionary and occ.get("text") != null:
		var t := _no_ids(str(occ["text"])).strip_edges()
		if t != "" and t.length() <= OCCASION_MAX:
			out.append(t if t.ends_with(".") or t.ends_with("!") or t.ends_with("?") else t + ".")
	return out


static func _name(names: Dictionary, id) -> String:
	return str(names.get(int(id), "someone"))


static func _goods(what) -> String:
	## A clause's counts in words: "5 coin", "2 food", "1 food and 3 coin".
	var parts := []
	if what is Dictionary:
		for k in ["food", "coin"]:
			if int(what.get(k, 0)) > 0:
				parts.append("%d %s" % [int(what[k]), k])
	return " and ".join(parts) if not parts.is_empty() else "something"


static func _no_ids(text: String) -> String:
	## The engine's " (#12)" after a name is for minds, not for the player (as inhabit_ui.no_ids).
	var re := RegEx.new()
	re.compile(" ?\\(#\\d+\\)")
	return re.sub(text, "", true)


static func _fit(s: String) -> String:
	if s.length() <= MAX_LEN:
		return s
	return s.substr(0, MAX_LEN - 1) + "…"
