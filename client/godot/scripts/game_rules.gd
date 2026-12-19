# The clean view's rules, apart from its widgets (joon 2026-12-07: "a clean, gamelike experience ... the nearest
# person is the one who listens by default, people in proximity can also hear their name"). ctl_inhabitant.gd holds
# the state and map_view.gd draws; this decides whom a typed line is for, which lines the chat shows, what E lists
# and what the status line says. It reads what the server sent and decides nothing about the world: the engine
# still checks every act, and a line still has one listener (sim_talk.py `_say`).
extends RefCounted

const Words := preload("res://scripts/inhabit_ui.gd")
const TalkBox := preload("res://scripts/talk_box.gd")
const LiveClient := preload("res://scripts/live_client.gd")
const Offer := preload("res://scripts/offer_box.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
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

# What E lists in the clean view: handing something over to the one beside you, what lies in reach, and the two
# acts that have no other way to be done. Asking, buying from someone and promising are said in words; walking is
# the keys'. Everything else the server offers stays off the screen for now.
const E_PERSON := ["give_food", "give_coin", "settle"]
const E_HERE := ["buy_food", "work"]
const E_LABELS := ["use", "take", "work", "stall"]  # §1.5 #4: what the keys' plate says E does here (e_label)

# "Offer a deal" on the E list (joon's card 2026-12-08 01:10Z, with typed deals off on 32B): the terms are picked
# a key at a time and sent as the engine's `offer` act, the one the Trade panel sends (offer_box.gd, and
# promise_list.gd for a part handed over later). Only shapes the engine takes: their side is handed over now, yours
# now or by a dusk. The engine checks every offer, the villager's nature decides, and its mind says the outcome.
const DEAL_SHAPES := ["buy", "sell", "loan"]
const DEAL_SHAPE := {"buy": "Buy food with your coin", "sell": "Sell your food for coin", "loan": "Borrow coin and pay it back"}
const DEAL_MINE := {"buy": "Pay", "sell": "Bring the food", "loan": "Pay it back"}  # your side, before its time
const DEAL_FOOD := 9       # the most food one deal names here: a key each, 1 to 9
const DEAL_LOAN := [2, 5, 10, 15, 20, 30]  # the coin a loan may be for; a promise holds 30 at most (contracts.DEFAULTS)
# economy-1: in a world with goods, a deal for a good, hand to hand (a promise holds food and coin only): pick the
# good, how many, then the coin. Selling needs a good in hand.
const GOODS_SHAPES := ["goods_buy", "goods_sell"]
const GOODS_SHAPE := {"goods_buy": "Buy goods from %s", "goods_sell": "Sell goods to %s"}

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


static func items(v: Dictionary, target: int, names: Dictionary, deal_to := -1, roles := {}, tbl = null,
		person_buttons := true, source_tbl := {}, with_work_for := false) -> Array:
	## The E list: the server's offer, cut to E_PERSON for the one beside you, the things in reach or in your
	## hands, and E_HERE. Each {label, action, target[, thing]}. Nothing is added to the offer here. `deal_to`:
	## whom a typed line would go to now (aim), offered a deal where the server lets you trade with them.
	## economy-1 (`roles`: id -> trade; `tbl`: the goods table): buying a unit from the maker beside you at
	## today's price, a remedy to take while sick, and the goods stall at the market, ahead of things in reach.
	## When `person_buttons` is false (--words-only 1), person-directed acts (E_PERSON, buy_good, offer, hand) are
	## omitted while world interactions (remedy, goods stall, take/drop/use things, buy_food, work) stay.
	## Wave E C-EI: "Give food" isn't listed while the view says you hold none (the engine refuses it, "no food to
	## give", verbs.py's `needs`). `with_work_for` (the server takes work_at's `for`: live_client.supports_act_field):
	## the view's "Work the field for NAME" (work_ui.work_for_items) go last, so the things in reach keep their places
	## on the nine.
	var t = tbl if tbl != null else GoodsTable.current
	var offer: Dictionary = v.get("offer", {}) if v.get("offer") is Dictionary else {}
	var out := []
	var menu := LiveClient.menu(v)
	var present := Words.near(v)
	var no_food: bool = typeof(v.get("food")) in [TYPE_INT, TYPE_FLOAT] and int(v["food"]) <= 0
	if person_buttons and target >= 0 and present.has(target):
		var who := str(names.get(target, "them"))
		for it in menu:
			if int(it["target"]) == target and it["action"] in E_PERSON:
				if it["action"] == "give_food" and no_food:
					continue  # playtest §3.2: nothing to hand over
				var label := Words.action_label(it["action"], who)
				if it["action"] == "give_coin":
					label = "Give %s %d coin" % [who, int(v.get("food_price", 0))]
				out.append({"label": label, "action": it["action"], "target": target})
		if WorkUI.has_id(offer.get("buy_good", []), target):
			var split_map = offer.get("buy_goods", {})
			var split_list = split_map.get(str(target), []) if split_map is Dictionary else []
			if split_list is Array and not split_list.is_empty():
				for raw_g in split_list:
					var gid := str(raw_g)
					var lbl: String = t.label(gid, 1) if t != null else gid.replace("_", " ")
					out.append({"label": "Buy 1 %s from %s · %d coin" % [lbl, who, GoodsTable.price(v, gid, t)],
							"action": "buy_good", "target": target, "good": gid})
			else:
				var role := str(roles.get(target, _role_here(v, target)))
				var gid: String = t.maker_good(role) if t != null else ""
				if gid == "":
					out.append({"label": "Buy goods from %s" % who, "action": "buy_good", "target": target})
				else:
					out.append({"label": "Buy 1 %s from %s · %d coin" % [t.label(gid, 1), who, GoodsTable.price(v, gid, t)],
							"action": "buy_good", "target": target})
	if person_buttons and deal_to >= 0 and Offer.can(v, deal_to):
		out.append({"label": "Offer %s a deal" % str(names.get(deal_to, "them")), "action": "offer", "target": deal_to})
	if offer.has("take_remedy"):
		var days := int(v.get("sick", 0))
		out.append({"label": "Take a remedy (%d %s left)" % [days, "day" if days == 1 else "days"], "action": "take_remedy", "target": -1})
	if t != null and not t.is_empty() and v.get("stall") is Dictionary:
		out.append({"label": "Goods stall: buy or sell", "action": "stall", "target": -1})
	var work_items := WorkUI.offer_items(v, source_tbl, with_work_for)
	var work_for := work_items.filter(func(w): return w.has("for"))  # Engine 157: [] unless with_work_for
	work_items = work_items.filter(func(w): return not w.has("for"))
	for wit in work_items:
		out.append(wit)
	for it in Words.thing_items(v, names):
		if not person_buttons and str(it.get("action", "")) == "hand":
			continue
		if int(it["target"]) < 0 or int(it["target"]) == target:
			out.append(it)
	for it in menu:
		if int(it["target"]) < 0 and it["action"] in E_HERE:
			if str(it["action"]) == "work" and not work_items.is_empty():
				continue
			out.append({"label": Words.action_label(it["action"], ""), "action": it["action"], "target": -1})
	out.append_array(work_for)
	return out.slice(0, 9)


const BOARD_ITEM := "Read the notice board"  # Aorangi Wave B (03-client-ux-spec.md §2.2)


static func with_board(items: Array) -> Array:
	## The E list with the plaza's notice board among the place's own picks: after what names a person (a give, a
	## deal), ahead of the rest, so it stays on the list's nine. ctl_inhabitant adds it where the view carries the
	## chest's reading (notice_board.civic_of), which the engine sends only at the plaza; once at most.
	if items.any(func(it): return str(it.get("action", "")) == "notice_board"):
		return items.slice(0, 9)
	var at := items.size()
	for i in items.size():
		if int(items[i].get("target", -1)) < 0:
			at = i
			break
	var out := items.duplicate()
	out.insert(at, {"label": BOARD_ITEM, "action": "notice_board", "target": -1})
	return out.slice(0, 9)


const REST_ITEM := "Rest until morning"  # P2-A (Wave D 02 §3.1.6): pace only; a held body stays awake at home through it
const REST_LINE := "The night passes… (any key to stop)"
const REST_DIM := 0.4  # the map drawn at 60% while the night passes


static func rest_ok(v: Dictionary, me: Dictionary, offer: Dictionary, tpd := 144) -> bool:
	## Whether E offers "Rest until morning": the world offers it (`offer`, welcome.rest; an older server sends none, so
	## there is never a dead pick) and the body stands at its own home, on its way nowhere, between rest.from and rest.to
	## (21:00 to 06:00), with no ask waiting on it. The server checks again, an act of yours still to land too, and says
	## why not (cant_rest).
	if offer.is_empty() or v.is_empty() or me.is_empty():
		return false
	if v.get("route") != null or str(v.get("place", "")) != str(me.get("home", "")):
		return false
	if v.get("asks") is Array and not (v["asks"] as Array).is_empty():
		return false
	var t := int(v.get("tick", 0)) % tpd
	return t >= int(offer.get("from", 126)) or t < int(offer.get("to", 36))


static func with_rest(items: Array) -> Array:
	## The E list with "Rest until morning" last, out of the way of the place's own picks; once at most, on the nine.
	## Playtest §3.3: while it is offered, the bed's own "Rest in your bed" (the `use` of a bed, an hour's rest) is left
	## off, so two rests never sit side by side with nothing to say which one passes the night.
	var kept := items.filter(func(it): return not is_bed_rest(it))
	if kept.any(func(it): return str(it.get("action", "")) == "rest_night"):
		return kept.slice(0, 9)
	var out := kept.slice(0, 8)
	out.append({"label": REST_ITEM, "action": "rest_night", "target": -1})
	return out


static func is_bed_rest(it: Dictionary) -> bool:
	## Whether an E item is the bed's "Rest in your bed" (inhabit_ui.thing_items: a `use` of a thing, worded by its kind).
	return str(it.get("action", "")) == "use" and str(it.get("label", "")) == str(Words.THING_USE.get("bed", ""))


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


static func e_label(v: Dictionary) -> String:
	## §1.5 #4: the keys' plate's word for E, by what the server offers here: "work" with a source in reach to work
	## (offer.work_at), "stall" at the goods stall (view.stall), "take" with a thing in reach to pick up
	## (offer.take), else "use". One of E_LABELS.
	var offer = v.get("offer", {})
	if offer is Dictionary and offer.get("work_at") is Array and not (offer["work_at"] as Array).is_empty():
		return "work"
	if v.get("stall") is Dictionary:
		return "stall"
	if offer is Dictionary and offer.get("take") is Array and not (offer["take"] as Array).is_empty():
		return "take"
	return "use"


static func _role_here(v: Dictionary, id: int) -> String:
	## A villager's trade as the view shows it for someone here or seen, or "".
	for p in v.get("present", []) + v.get("seen", []):
		if p is Dictionary and int(p.get("id", -1)) == id:
			return str(p.get("role", ""))
	return ""


static func deal_dues(tick: int, held: bool) -> Array:
	## When your side of a deal may fall due, apart from now: dusk today and dusk tomorrow, each only while the
	## engine would still take it (promise_list.dues), soonest first. [] in a world that holds no promises.
	var out := []
	if held:
		for due in Promises.dues(tick):
			if str(Promises.SLOTS.get(int(due) % Promises.DAY, "")) == "dusk" and int(due) / Promises.DAY - tick / Promises.DAY <= 1:
				out.append(int(due))
	return out


static func deal_coins(base: int, cap: int, least := 1) -> Array:
	## The coin counts to pick from, least first: from half of `base` to twice it (`base`: the market's price
	## for the food, or the coin borrowed), none under `least` or over `cap`. Without a price, a plain ladder.
	var picks := [1, 2, 3, 5, 8, 10, 15, 20, 30]
	if base > 0:
		picks = [(base + 1) / 2, (base * 3 + 3) / 4, base, (base * 5 + 3) / 4, (base * 3 + 1) / 2, base * 2]
	var out := []
	for n in picks:
		if n >= least and n <= cap and not out.has(n):
			out.append(n)
	return out


static func deal_sofar(d: Dictionary, due: int, who: String, tick: int) -> String:
	## What has been picked so far, in a line over the next pick: "Buying 2 food from Ari Kaor, paying by dusk today".
	if not d.has("shape"):
		return ""
	var shape := str(d["shape"])
	if shape in GOODS_SHAPES:
		var t = GoodsTable.current
		var g := str(d.get("g", ""))
		var what := "goods"
		if g != "":
			what = ("%d " % int(d["a"]) if d.has("a") else "") + (t.label(g, int(d.get("a", 2))) if t != null else g.replace("_", " "))
		return ("Buying %s from %s" if shape == "goods_buy" else "Selling %s to %s") % [what, who]
	var n := "%d " % int(d["a"]) if d.has("a") else ""
	var out: String = {"buy": "Buying %sfood from %s", "sell": "Selling %sfood to %s", "loan": "Borrowing %scoin from %s"}[shape] % [n, who]
	if due > 0:
		out += ", %s %s" % [{"buy": "paying", "sell": "bringing it", "loan": "paid back"}[shape], Promises.when(due, tick)]
	return out


static func deal_menu(d: Dictionary, v: Dictionary, held: bool, who: String, tbl = null) -> Dictionary:
	## The next thing to pick for the deal `d` ({to, shape, due, a, b}, filled a key at a time): {head, items, note}
	## and, from the second pick on, `sofar`: what is picked already, in a line.
	## Each item is {label, set: what picking it adds to `d`}, the last one {label, send: the deal, whole}. No items and a
	## `note`: this deal can't be made as things stand (nothing of yours to hand over). `due` is 0 for now, or a
	## tick from deal_dues; `a` is the food (the coin borrowed, in a loan) and `b` the coin.
	var tick := int(v["tick"])
	var dues := deal_dues(tick, held)
	var items := []
	if not d.has("shape"):
		for s in DEAL_SHAPES:
			if s != "loan" or not dues.is_empty():
				items.append({"label": DEAL_SHAPE[s], "set": {"shape": s}})
		var t = _goods_on(v, tbl)
		if t != null:
			items.append({"label": GOODS_SHAPE["goods_buy"] % who, "set": {"shape": "goods_buy"}})
			if not t.sorted_ids(v["goods"]).is_empty():
				items.append({"label": GOODS_SHAPE["goods_sell"] % who, "set": {"shape": "goods_sell"}})
		return {"head": "A deal with %s" % who, "items": items, "note": ""}
	var shape := str(d["shape"])
	if shape in GOODS_SHAPES:
		return _goods_menu(d, v, who, tbl)
	var due := int(d.get("due", 0 if shape != "loan" and dues.is_empty() else -1))
	if due > 0 and not dues.has(due):
		due = -1  # that dusk has come too near while you picked: pick the time again
	if due < 0:
		if shape != "loan":
			items.append({"label": "Now, hand to hand", "set": {"due": 0}})
		for t in dues:
			items.append({"label": "%s %s" % [DEAL_MINE[shape], Promises.when(t, tick)], "set": {"due": t}})
		return {"head": "When do you hand yours over?", "sofar": deal_sofar(d, 0, who, tick), "items": items,
				"note": "" if not items.is_empty() else "It is too late in the day to promise that."}
	var later := due > 0
	var price := int(v.get("food_price", 0))
	if not d.has("a"):
		var head: String = {"buy": "How much food do you want?", "sell": "How much food do you sell?", "loan": "How much coin do you borrow?"}[shape]
		if shape == "loan":
			for n in DEAL_LOAN:
				items.append({"label": "%d coin" % n, "set": {"a": n}})
			return {"head": head, "sofar": deal_sofar(d, due, who, tick), "items": items, "note": ""}
		var most := DEAL_FOOD
		if shape == "sell":
			most = mini(most, int(Promises.MAX["food"]) if later else int(v.get("food", 0)))
		elif not later and int(v.get("coin", 0)) <= 0:
			most = 0
		for n in range(1, most + 1):
			items.append({"label": "%d food" % n, "set": {"a": n}})
		return {"head": head, "sofar": deal_sofar(d, due, who, tick), "items": items, "note": "" if most > 0 else ("You have no food to sell." if shape == "sell" else "You have no coin to pay with now.")}
	var a := int(d["a"])
	if not d.has("b"):
		var coins := []
		if shape == "loan":
			coins = deal_coins(a, int(Promises.MAX["coin"]), a)
		elif shape == "buy":
			coins = deal_coins(price * a, int(Promises.MAX["coin"]) if later else int(v.get("coin", 0)))
			if coins.is_empty() and not later:  # too poor for even half the price: what you have is what you can offer
				coins = [int(v.get("coin", 0))]
		else:
			coins = deal_coins(price * a, Offer.MAX)
		for n in coins:
			var tail: String = "  (the same back)" if shape == "loan" and n == a else ("  (the market's price)" if shape != "loan" and n == price * a else "")
			items.append({"label": "%d coin%s" % [n, tail], "set": {"b": n}})
		return {"head": "How much do you pay back?" if shape == "loan" else "For how much coin?",
				"sofar": deal_sofar(d, due, who, tick), "items": items, "note": ""}
	var full := d.duplicate()
	full["due"] = due
	return {"head": deal_line(full, who, tick), "items": [{"label": "Offer it", "send": full}], "note": ""}


static func _goods_on(v: Dictionary, tbl) -> RefCounted:
	## The goods table when this view has goods to deal in, else null.
	var t = tbl if tbl != null else GoodsTable.current
	return t if t != null and not t.is_empty() and v.get("goods") is Dictionary else null


static func _goods_menu(d: Dictionary, v: Dictionary, who: String, tbl) -> Dictionary:
	## A goods deal's next pick: the good, how many (no more than you hold, selling; 1 to DEAL_FOOD), the coin
	## (around today's price for them), then the deal, hand to hand.
	var t = _goods_on(v, tbl)
	var shape := str(d["shape"])
	var buy := shape == "goods_buy"
	var items := []
	var tick := int(v["tick"])
	if t == null:
		return {"head": "A deal with %s" % who, "items": [], "note": "There are no goods to deal in here."}
	var mine: Dictionary = v["goods"]
	if not d.has("g"):
		for id in t.order:
			var n := int(mine.get(id, 0))
			if buy:
				items.append({"label": "%s  (%d coin each)" % [t.label(id, 2), GoodsTable.price(v, id, t)], "set": {"g": id}})
			elif n > 0:
				items.append({"label": "%s  (you have %d)" % [t.label(id, n), n], "set": {"g": id}})
		return {"head": "Which good?", "sofar": deal_sofar(d, 0, who, tick), "items": items,
				"note": "" if not items.is_empty() else "You have no goods to sell."}
	var g := str(d["g"])
	var price := GoodsTable.price(v, g, t)
	if not d.has("a"):
		var most := DEAL_FOOD
		if not buy:
			most = mini(most, int(mine.get(g, 0)))
		elif int(v.get("coin", 0)) <= 0:
			most = 0
		for n in range(1, most + 1):
			items.append({"label": "%d %s" % [n, t.label(g, n)], "set": {"a": n}})
		var note := "" if most > 0 else ("You have no coin to pay with now." if buy else "You have none to sell.")
		return {"head": "How many %s do you %s?" % [t.label(g, 2), "want" if buy else "sell"], "sofar": deal_sofar(d, 0, who, tick),
				"items": items, "note": note}
	var a := int(d["a"])
	if not d.has("b"):
		var coins := deal_coins(price * a, int(v.get("coin", 0)) if buy else Offer.MAX)
		if coins.is_empty() and buy:  # too poor for even half the price: what you have is what you can offer
			coins = [int(v.get("coin", 0))]
		for n in coins:
			items.append({"label": "%d coin%s" % [n, "  (today's price)" if n == price * a else ""], "set": {"b": n}})
		return {"head": "For how much coin?", "sofar": deal_sofar(d, 0, who, tick), "items": items, "note": ""}
	var full := d.duplicate()
	full["due"] = 0
	return {"head": deal_line(full, who, tick), "items": [{"label": "Offer it", "send": full}], "note": ""}


static func deal_ready(d: Dictionary, v: Dictionary, held: bool, who: String, tbl = null) -> bool:
	## Whether the whole deal `d` may still be sent as it stands in this view: the menu, asked again now, ends in
	## the same deal. False when its dusk has come too near since it was picked (review of #172: "Offer it" sent
	## the due time of an earlier tick, and the engine refused it as due too soon).
	for k in ["to", "shape", "due", "a", "b"]:
		if not d.has(k):
			return false
	if str(d.get("shape", "")) in GOODS_SHAPES and not d.has("g"):
		return false
	var m := deal_menu(d, v, held, who, tbl)
	return m["items"].size() == 1 and m["items"][0].has("send") and m["items"][0]["send"] == d


static func deal_lapsed(d: Dictionary, tick: int, held: bool) -> bool:
	## Whether the dusk picked for `d` can no longer be promised at `tick`.
	return int(d.get("due", 0)) > 0 and not deal_dues(tick, held).has(int(d["due"]))


static func deal_act(d: Dictionary) -> Array:
	## [give, want, later] as the `offer` act carries them (offer_box.side, promise_list.later) for a deal with
	## its shape, due, a and b picked. Their side is always handed over now; yours now, or promised by `due`.
	var shape := str(d["shape"])
	if shape in GOODS_SHAPES:  # a good by its id, as the act carries it; hand to hand
		var good := {str(d["g"]): clampi(int(d["a"]), 0, Offer.MAX)}
		var coin := Offer.side({"coin": int(d["b"])}, {})
		return [coin, good, null] if shape == "goods_buy" else [good, coin, null]
	var mine: Dictionary = {"food": int(d["a"])} if shape == "sell" else {"coin": int(d["b"])}
	var theirs: Dictionary = {"food": int(d["a"])} if shape == "buy" else {"coin": int(d["b"] if shape == "sell" else d["a"])}
	if int(d["due"]) > 0:
		return [{}, Offer.side(theirs, {}), Promises.later(Promises.side(mine), {}, int(d["due"]))]
	return [Offer.side(mine, {}), Offer.side(theirs, {}), null]


static func deal_line(d: Dictionary, who: String, tick: int) -> String:
	## The deal in a line, in the Trade panel's own words: "Offer Ari Kaor 4 coin for 2 food."
	var act := deal_act(d)
	return Promises.summary(act[0], act[1], act[2], who, tick, {})


static func deal_back(d: Dictionary) -> bool:
	## One step back: the last thing picked is forgotten. False when nothing but the listener is left.
	for k in ["b", "a", "g", "due", "shape"]:
		if d.has(k):
			d.erase(k)
			return true
	return false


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
	## The ask waiting on your yes or no, soonest first: {from, line, text, action}, or {} with none. Y gives, N doesn't.
	## `line` is who asked what and their words; `text` is the same with its two keys, in one line; `action` is the ask's
	## (a say-back's "sayback": Y confirms what you meant, map_view.ask_cues).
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
