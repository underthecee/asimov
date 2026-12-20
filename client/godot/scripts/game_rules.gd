# The clean view's rules, apart from its widgets (joon 2026-12-07: "a clean, gamelike experience ... the nearest
# person is the one who listens by default, people in proximity can also hear their name"). ctl_inhabitant.gd holds
# the state and map_view.gd draws; this decides whom a typed line is for, which lines the chat shows, when a night's
# rest is offered and what the status line says. It reads what the server sent and decides nothing about the world:
# the engine still checks every act, and a line still has one listener (sim_talk.py `_say`). The clean view lists
# nothing to pick (2026-12-19): talk is typed, and the world is clicked (ctl_inhabitant._click).
extends RefCounted

const Words := preload("res://scripts/inhabit_ui.gd")
const TalkBox := preload("res://scripts/talk_box.gd")
const WorkUI := preload("res://scripts/work_ui.gd")

const VIEW_TILES := 13.0   # tiles from the top of the screen to its foot at zoom 1: worldmap.SEE each way and your own
const SEE := 6.0           # worldmap.SEE: how far a body in the open sees
const WALK_TILES_S := 7.0  # the keys walk the body this fast at most (the engine allows more; walk_keys.speed)
const NAME_TILES := 2.5    # those this near are named over their heads; a whole plaza of names is noise, and
						   # whoever speaks to you or listens to you is named wherever they stand
const BUBBLE_W := 300.0    # a speech bubble's widest line, about 40 letters: what subtitles keep a line to
const BUBBLE_LINES := 3    # ... and its lines when it is other people's talk (the chat has the whole line)
const BUBBLE_LINES_YOURS := 6  # a line of yours or to you is read where it is said: almost always whole
const HEAR_TILES := 4.0    # the chat takes other people's talk from this near; further off it is a bubble on the map
const KEEP_TILES := 1.0    # the listener changes only for someone nearer by more than this
const ZOOM := [0.75, 1.6]  # the wheel's range: never out to the whole map

# The events whose line the chat shows: words said, what an ask or an offer came to, promises, and the few things
# the world does to your body. People coming and going, meals and work are on the map or in the status line.
const CHAT := ["said", "reply", "voiced", "ask", "offered", "deal", "contract", "kept", "breach", "missed", "mended",
		"came", "handback", "halt", "fire", "sick", "recover"]


static func nearest(spots: Dictionary, me: Vector2, keep := -1) -> int:
	## The villager standing nearest `me` among `spots` (id -> its tile), or -1. `keep`, the one picked last, stays
	## the pick while still among them unless another stands nearer by more than KEEP_TILES, so two people at
	## about the same distance don't swap places as listener from frame to frame. Ties go to the lower id.
	var best := -1
	var best_d := INF
	for id in spots:
		var d: float = me.distance_to(spots[id])
		if d < best_d or (d == best_d and int(id) < best):
			best = int(id)
			best_d = d
	if spots.has(keep) and best != keep and me.distance_to(spots[keep]) - best_d <= KEEP_TILES:
		return keep
	return best


static func _of(named: Array, among: Array, pref: int, spots: Dictionary, me: Vector2) -> int:
	## Which of those `named` and `among` a line is for: `pref` (the nearest of all, the one ringed) if it is one
	## of them, else the nearest of them (`spots`: id -> tile; without a tile, the lowest id). -1 for none.
	var ids := named.filter(func(id): return among.has(id))
	if ids.is_empty():
		return -1
	if ids.has(pref):
		return pref
	var at := {}
	for id in ids:
		if spots.has(id):
			at[id] = spots[id]
	ids.sort()
	return nearest(at, me) if not at.is_empty() else int(ids[0])


static func aim(text: String, hearers: Array, passers: Array, names: Dictionary, me_id: int, near: int, near_passer: int,
		spots := {}, me := Vector2.ZERO) -> Dictionary:
	## Whom a typed line is for: {how, to, why}. `how` is "say" (the line goes to `to`), "hail" (`to` is walking by,
	## too far for a line: call out, they stop and wait) or "" (nobody: `why` says so, and the line is kept).
	## A line that speaks to someone by name (talk_box.addressed: the name opening or closing it) goes to them if
	## they can hear, wherever they stand among the hearers. Any other line goes to `near`, the nearest hearer.
	## First names repeat, and the map shows first names: of two in earshot who share the name said, the line
	## goes to the nearer one (`spots`: id -> tile, `me`: your tile), who is the one ringed (review of #163).
	## `hearers`: who can hear a line now; `passers`: whom the server lets you call out to.
	var named := TalkBox.addressed(text, names, me_id)
	var to := _of(named, hearers, near, spots, me)
	if to >= 0:
		return {"how": "say", "to": to, "why": ""}
	to = _of(named, passers, near_passer, spots, me)
	if to >= 0:
		return {"how": "hail", "to": to, "why": ""}
	if not named.is_empty():
		return {"how": "", "to": -1, "why": "%s isn't close enough to hear you." % str(names.get(named[0], "They"))}
	if near >= 0 and hearers.has(near):
		return {"how": "say", "to": near, "why": ""}
	if near_passer >= 0 and passers.has(near_passer):
		return {"how": "hail", "to": near_passer, "why": ""}
	return {"how": "", "to": -1, "why": "Nobody is close enough to hear you."}


static func aim_label(a: Dictionary, names: Dictionary) -> String:
	## The words beside the chat line: whom Enter sends it to.
	match str(a.get("how", "")):
		"say":
			return "To %s:" % str(names.get(int(a["to"]), "them"))
		"hail":
			return "Call out to %s:" % str(names.get(int(a["to"]), "them"))
	return "Nobody hears:"


static func in_chat(e: Dictionary, me_id: int) -> bool:
	## Whether the chat shows this event's line (the feed's own words, inhabit_ui.describe).
	var kind := str(e.get("kind", ""))
	var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
	var d: Dictionary = e.get("data", {})
	if kind == "receipt":  # an act of yours that didn't work, or someone's act on you
		return (mine and not d.get("ok", false)) or not mine
	if kind == "activity":  # only the world taking your body: bedtime, or its own day after an hour still
		return mine and (d.get("bedtime", false) or d.get("idle", false))
	if kind in ["sick", "recover"]:
		return mine
	return kind in CHAT


static func yours(e: Dictionary, me_id: int) -> bool:
	## Whether an event is your own or names you: said by you, to you, about a deal or a promise of yours. And what
	## the whole village sees (a fire), wherever it is.
	if (e.get("actor") != null and int(e["actor"]) == me_id) or str(e.get("kind", "")) == "fire":
		return true
	var d: Dictionary = e.get("data", {})
	for k in ["with", "to", "target", "from"]:
		if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and int(d[k]) == me_id:
			return true
	return d.get("parties", []).any(func(x): return int(x) == me_id)


static func overheard(lines: Array, spots: Dictionary, me: Vector2, me_id: int) -> bool:
	## Whether a conversation near you (the server's `heard`: lines of {who, to, text}) belongs in the chat: one
	## that is to you, or whose speakers stand within HEAR_TILES of you (`spots`: id -> tile). The rest of a busy
	## plaza is seen talking on the map, and not read line by line.
	for x in lines:
		if typeof(x.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(x["to"]) == me_id:
			return true
		var who = x.get("who")
		if who != null and spots.has(int(who)) and me.distance_to(spots[int(who)]) <= HEAR_TILES:
			return true
	return false


# P2-A (Wave D 02 §3.1.6): what a click on your bed at home by night does; pace only, a held body stays awake through it
const REST_ITEM := "Rest until morning"
const REST_LINE := "The night passes… (any key to stop)"
const REST_DIM := 0.4  # the map drawn at 60% while the night passes


static func rest_ok(v: Dictionary, me: Dictionary, offer: Dictionary, tpd := 144) -> bool:
	## Whether a click on your bed rests until morning (REST_ITEM; ctl_inhabitant.thing_act): the world offers it
	## (`offer`, welcome.rest; an older server sends none, so a bed is only used) and the body stands at its own home, on
	## its way nowhere, between rest.from and rest.to (21:00 to 06:00), with no ask waiting on it. The server checks
	## again, an act of yours still to land too, and says why not (cant_rest).
	if offer.is_empty() or v.is_empty() or me.is_empty():
		return false
	if v.get("route") != null or str(v.get("place", "")) != str(me.get("home", "")):
		return false
	if v.get("asks") is Array and not (v["asks"] as Array).is_empty():
		return false
	var t := int(v.get("tick", 0)) % tpd
	return t >= int(offer.get("from", 126)) or t < int(offer.get("to", 36))


static func rest_end_line(why: String, evs: Array, me_id: int) -> String:
	## The one line a rest's end gets (`evs`: the tick that ended it). Never "slept": the body was awake at home.
	## Someone at the door when what came named you; a fire or your own sickness says itself in the chat already.
	match why:
		"dawn":
			return "You rest until morning."
		"disturbed":
			for e in evs:
				if str(e.get("kind", "")) == "fire" or (str(e.get("kind", "")) == "sick" and e.get("actor") != null and int(e["actor"]) == me_id):
					return "You get up."
			return "Someone is at your door."
		"paused":
			return "The world is paused."
		"left":
			return ""
	return "You get up."  # woken (a key), act (something you did)


static func rest_refusal_line(why: String) -> String:
	## The server's cant_rest, in words.
	match why:
		"day":
			return "You can rest from 21:00 until 06:00."
		"away":
			return "You can rest only at home."
		"route":
			return "Not while you're on your way somewhere."
		"ask":
			return "Someone is waiting on your answer."
		"pending":
			return "Wait for what you just did first."
		"paused":
			return "The world is paused."
	return "You can't rest now."


static func rest_key(ev: InputEvent) -> bool:
	## A press that ends a rest: any key but a modifier alone (Cmd+Tab away is not getting up), or a click.
	if ev is InputEventKey:
		return ev.pressed and not ev.echo and not (ev.keycode in [KEY_SHIFT, KEY_CTRL, KEY_ALT, KEY_META, KEY_CAPSLOCK])
	return ev is InputEventMouseButton and ev.pressed and ev.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]


static func status_parts(v: Dictionary, me: Dictionary, per_day: int) -> Dictionary:
	## What the status plate at the top left shows, piece by piece: {name, clock, hour, food, coin, held, hunger,
	## note}. `held`: what is in your hands, in words, or ""; `hunger`: a word once your body is hungry, else "";
	## `note`: what your body is doing when that isn't standing here awake, else "".
	var held := []
	for c in v.get("carried", []):
		held.append(str(Words.THING_GIFT.get(str(c["kind"]), c["kind"])))
	var note := ""
	if v.get("asleep", false):
		note = "Asleep."
	elif v.get("route") != null:
		note = "Walking to %s." % Words.place(v["route"]["to"], me)
	else:
		note = WorkUI.waiting_note(v)
	return {"name": str(me.get("name", "")), "clock": Words.clock(int(v["tick"]), per_day),
			"hour": (int(v["tick"]) % per_day) * 24.0 / per_day, "food": int(v.get("food", 0)), "coin": int(v.get("coin", 0)),
			"held": "holding " + ", ".join(held) if not held.is_empty() else "",
			"hunger": Words.hunger_word(int(v["hunger"])) if int(v.get("hunger", 0)) >= 550 else "", "note": note}


static func status(v: Dictionary, me: Dictionary, per_day: int) -> Array:
	## The same in plain lines: who and when, what you carry, and what your body is doing.
	var p := status_parts(v, me, per_day)
	var carry := "%d food  ·  %d coin" % [p["food"], p["coin"]]
	for k in ["held", "hunger"]:
		if p[k] != "":
			carry += "  ·  " + p[k]
	var out := ["%s  ·  %s" % [p["name"], p["clock"]], carry]
	if p["note"] != "":
		out.append(p["note"])
	return out


static func ask_prompt(v: Dictionary) -> Dictionary:
	## The ask waiting on your yes or no, soonest first: {from, line, text, action}, or {} with none. `line` is who asked
	## what and their words (the clean view's answer is typed: the line is in the chat and the conversation, and the
	## asker has a "!" over their head); `text` is the same with the panels' two answers, in one line; `action` is the
	## ask's (a say-back's "sayback": yes confirms what you meant).
	var best := {}
	for q in v.get("asks", []):
		if best.is_empty() or int(q["until"]) < int(best["until"]):
			best = q
	if best.is_empty():
		return {}
	var said := str(best.get("says", "")) if best.get("says") != null else ""
	var line := "%s %s.%s" % [str(best["name"]), Words.ask_phrase(best), " “%s”" % said if said != "" else ""]
	return {"from": int(best["from"]), "line": line, "text": "%s   Y: %s   N: not now" % [line, Words.ask_verb(best).to_lower()],
			"action": str(best.get("action", ""))}


static func clear_tiles(v: Dictionary, places: Dictionary, me: Vector2) -> float:
	## How far from your body the map is drawn in full light, in tiles: what the engine lets a body see
	## (inhabitant.sight_ids). Out in the open that is SEE tiles; at a place, everyone at it, so the light reaches
	## its far corner too.
	var r := SEE + 0.5
	var p = v.get("place")
	if p != null and places.has(str(p)):
		var rect: Array = places[str(p)]["rect"]
		for c in [Vector2(rect[0], rect[1]), Vector2(rect[0] + rect[2], rect[1]), Vector2(rect[0], rect[1] + rect[3]),
				Vector2(rect[0] + rect[2], rect[1] + rect[3])]:
			r = maxf(r, me.distance_to(c - Vector2(0.5, 0.5)) + 0.5)
	return r


static func bubble_whole(mine: bool, to_me: bool, tiles: float) -> bool:
	## Whether a line said on the map is shown in words over its speaker: yours, one to you, and talk within
	## HEAR_TILES. Further off a speaker gets a small mark that they are talking, so a busy plaza's chatter
	## doesn't cover the people in it.
	return mine or to_me or tiles <= HEAR_TILES


static func bubble_s(text: String) -> float:
	## How long a line stays over its speaker: long enough to read it.
	return clampf(3.0 + text.length() / 14.0, 5.0, 13.0)
